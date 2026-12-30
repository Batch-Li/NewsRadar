"""Asynchronous completion adapters for the NewsRadar analysis pipeline."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any

import aiohttp
import httpx
from anthropic import (
    APIConnectionError as AnthropicConnectionError,
    AsyncAnthropic,
    BadRequestError as AnthropicBadRequestError,
)
from google import genai
from google.genai import types
from openai import (
    APIConnectionError as OpenAIConnectionError,
    APIStatusError as OpenAIStatusError,
    AsyncAzureOpenAI,
    AsyncOpenAI,
)

from ..models import AI_PROVIDER_DEFAULTS, AIConfig, AIModelList, AIProvider
from .errors import AIProviderUnavailableError
from .tokens import record_usage

logger = logging.getLogger(__name__)

# The desktop ledger reserves one request, then accepts the SDK usage object.
chat_request_meter: ContextVar[Callable[[dict], Callable[[Any], None]] | None] = ContextVar(
    "chat_request_meter", default=None
)

_GEMINI_TIMEOUT_SECONDS = 600
_ENV_VAR_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]*")
_SECRET_PREFIXES = ("sk-", "sk_", "AIza", "xai-", "gsk_", "hf_")
_DEFAULT_API_KEY_ENVS = {
    provider: options["api_key_env"]
    for provider, options in AI_PROVIDER_DEFAULTS.items()
    if options["api_key_env"] and provider != AIProvider.LITELLM
}


def _looks_like_api_key_value(value: str) -> bool:
    return value.startswith(_SECRET_PREFIXES) or not _ENV_VAR_RE.fullmatch(value)


def _missing_api_key_message(config: AIConfig) -> str:
    # Never print the setting itself. A pasted secret can look like a valid identifier.
    hint = _DEFAULT_API_KEY_ENVS.get(config.provider)
    issue = (
        "Check the format of ai.api_key_env."
        if _looks_like_api_key_value(config.api_key_env)
        else "Check that the variable is set in the environment."
    )
    example = f" For {config.provider.value}, try {hint}." if hint else ""
    return f"Missing API key. {issue} Supply an environment variable name in ai.api_key_env.{example}"


def _resolve_api_key(config: AIConfig, *, fallback: str | None = None) -> str:
    key = os.getenv(config.api_key_env) if config.api_key_env else None
    if key:
        return key
    if fallback is not None:
        return fallback
    raise ValueError(_missing_api_key_message(config))


def _normalize_ollama_base_url(base_url: str) -> str:
    endpoint = base_url.strip().rstrip("/")
    if "://" not in endpoint:
        endpoint = "http://" + endpoint
    return endpoint if endpoint.endswith("/v1") else endpoint + "/v1"


_LIMIT_NAMES = ("max_tokens", "max_completion_tokens")
_REJECTION = re.compile(r"\b(?:unsupported|not\s+support(?:ed)?)\b")
_FIXED_TEMPERATURE = re.compile(
    r"\b(?:deprecated|only the default|only 1 is allowed|may only be set to 1|"
    r"extra inputs are not permitted)\b"
)


def _is_temperature_unsupported(message: str) -> bool:
    # An unrelated validation error can be followed by the current temperature.
    for part in re.split(r"[.;\n]", message.casefold()):
        if "temperature" in part and (_REJECTION.search(part) or _FIXED_TEMPERATURE.search(part)):
            return True
    return False


def _is_token_limit_unsupported(message: str, use_max_completion_tokens: bool) -> bool:
    text = message.casefold()
    name = _LIMIT_NAMES[use_max_completion_tokens]
    return bool(
        re.search(rf"\b{name}\b", text)
        and (_REJECTION.search(text) or "unknown parameter" in text)
    )


def _chat_extra_body(
    extra_body: dict, include_temperature: bool, use_max_completion_tokens: bool
) -> dict:
    overrides = dict(extra_body)
    if not include_temperature:
        overrides.pop("temperature", None)
    active = _LIMIT_NAMES[use_max_completion_tokens]
    alternate = _LIMIT_NAMES[not use_max_completion_tokens]
    if alternate in overrides:
        overrides.setdefault(active, overrides.pop(alternate))
    return overrides


def _warn_if_cut_off(stop_reason: Any, model: str, max_tokens: int) -> None:
    if stop_reason in ("max_tokens", "MAX_TOKENS", "length"):
        logger.warning(
            "The answer from %s reached the %s token limit. Consider increasing ai.max_tokens.",
            model, max_tokens,
        )


def _chat_response_text(response: Any, model: str, max_tokens: int) -> str:
    choices = getattr(response, "choices", None)
    if not choices:
        return ""
    first = choices[0]
    _warn_if_cut_off(getattr(first, "finish_reason", None), model, max_tokens)
    return getattr(getattr(first, "message", None), "content", None) or ""


def _messages(system: str, user: str) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class AIClient(ABC):
    @abstractmethod
    async def complete(
        self, system: str, user: str, temperature: float | None = None, max_tokens: int | None = None
    ) -> str:
        """Return the text of one answer, or an empty string for a missing answer."""


class _ModelClient(AIClient):
    def __init__(self, config: AIConfig):
        self.config = config
        self.model = config.model
        self.temperature = config.temperature
        self.max_tokens = config.max_tokens

    def _parameters(self, temperature: float | None, max_tokens: int | None) -> tuple[float, int]:
        return (
            self.temperature if temperature is None else temperature,
            self.max_tokens if max_tokens is None else max_tokens,
        )

    def _record(self, incoming: int | None, outgoing: int | None) -> None:
        record_usage(self.config.provider.value, input_tokens=incoming or 0, output_tokens=outgoing or 0)

    def _read_chat(self, answer: Any, limit: int) -> str:
        usage = getattr(answer, "usage", None)
        if usage is not None:
            self._record(getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None))
        return _chat_response_text(answer, self.model, limit)


class _AdaptiveClient(_ModelClient):
    """Learn vendor restrictions per instance, with a separate retry budget per call."""

    _supports_temperature = True
    _use_max_completion_tokens = False

    async def _invoke(
        self,
        send: Callable[[], Awaitable[Any]],
        invalid_request: type[Exception],
        *,
        switch_limit: bool = False,
    ) -> Any:
        # Record what this request actually sent. Other requests can finish while it awaits.
        try_temperature = self._supports_temperature
        while True:
            sent_temp = self._supports_temperature
            sent_limit = self._use_max_completion_tokens
            try:
                return await send()
            except invalid_request as error:
                if isinstance(error, OpenAIStatusError) and error.status_code not in (400, 422):
                    raise
                details = str(error)
                if try_temperature and sent_temp and _is_temperature_unsupported(details):
                    try_temperature = self._supports_temperature = False
                    logger.info("Retrying %s without temperature", self.model)
                elif switch_limit and _is_token_limit_unsupported(details, sent_limit):
                    switch_limit = False
                    self._use_max_completion_tokens = not sent_limit
                    logger.info("Retrying %s with %s", self.model, _LIMIT_NAMES[not sent_limit])
                else:
                    raise


class AnthropicClient(_AdaptiveClient):
    def __init__(self, config: AIConfig):
        super().__init__(config)
        options = {"base_url": config.base_url} if config.base_url else {}
        # Give non-streaming calls with large output limits an explicit read timeout.
        self.client = AsyncAnthropic(
            api_key=_resolve_api_key(config), timeout=httpx.Timeout(600, connect=10), **options
        )

    async def complete(
        self, system: str, user: str, temperature: float | None = None, max_tokens: int | None = None
    ) -> str:
        temp, limit = self._parameters(temperature, max_tokens)

        async def send():
            fields = {"temperature": temp, **(self.config.extra_body or {})}
            if not self._supports_temperature:
                fields.pop("temperature", None)
            return await self.client.messages.create(
                model=self.model,
                system=system,
                messages=[{"role": "user", "content": user}],
                max_tokens=limit,
                extra_body=fields,
            )

        answer = await self._invoke(send, AnthropicBadRequestError)
        usage = getattr(answer, "usage", None)
        if usage is not None:
            self._record(getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None))
        _warn_if_cut_off(getattr(answer, "stop_reason", None), self.model, limit)
        return "".join(
            part.text for part in answer.content or [] if getattr(part, "type", None) == "text"
        )


class _OpenAIChatClient(_AdaptiveClient):
    _NO_RESPONSE_FORMAT = {"minimax"}
    _TEMP_CLAMP = {"minimax"}
    _MODELS_REQUIRING_MAX_COMPLETION_TOKENS = ("o1", "o3", "o4", "gpt-5")

    def __init__(self, config: AIConfig, client: AsyncOpenAI):
        super().__init__(config)
        self.client = client
        self.provider = config.provider.value
        self._use_max_completion_tokens = self.model.startswith(
            self._MODELS_REQUIRING_MAX_COMPLETION_TOKENS
        )

    async def complete(
        self, system: str, user: str, temperature: float | None = None, max_tokens: int | None = None
    ) -> str:
        temp, limit = self._parameters(temperature, max_tokens)
        if self.provider in self._TEMP_CLAMP and temp <= 0:
            temp = 0.01

        def send():
            return self._do_request(
                system=system, user=user, temperature=temp, max_tokens=limit,
                include_temperature=self._supports_temperature,
                use_max_completion_tokens=self._use_max_completion_tokens,
            )

        answer = await self._invoke(send, OpenAIStatusError, switch_limit=True)
        return self._read_chat(answer, limit)

    async def _do_request(
        self, *, system: str, user: str, temperature: float, max_tokens: int,
        include_temperature: bool, use_max_completion_tokens: bool,
    ):
        request: dict[str, Any] = {
            "model": self.model,
            "messages": _messages(system, user),
            _LIMIT_NAMES[use_max_completion_tokens]: max_tokens,
        }
        if include_temperature:
            request["temperature"] = temperature
        if self.provider not in self._NO_RESPONSE_FORMAT:
            request["response_format"] = {"type": "json_object"}
        if self.config.extra_body:
            request["extra_body"] = _chat_extra_body(
                self.config.extra_body, include_temperature, use_max_completion_tokens
            )

        sdk = self.client
        meter = chat_request_meter.get()
        if meter is None:
            return await sdk.chat.completions.create(**request)

        # Each retry needs its own reservation, even for a client created outside track().
        if getattr(sdk, "max_retries", 0):
            sdk = sdk.with_options(max_retries=0)
        settle = meter(request)
        answer = await sdk.chat.completions.create(**request)
        settle(getattr(answer, "usage", None))
        return answer


class OpenAIClient(_OpenAIChatClient):
    _BASE_URL_ENVS = {"ollama": ("NEWSRADAR_OLLAMA_BASE_URL", "OLLAMA_BASE_URL", "OLLAMA_HOST")}

    def __init__(self, config: AIConfig, *, api_key: str | None = None):
        placeholder = "no_key" if config.provider == AIProvider.OLLAMA else None
        options: dict[str, Any] = {"api_key": api_key or _resolve_api_key(config, fallback=placeholder)}
        if url := self._resolve_base_url(config):
            options["base_url"] = url
        if chat_request_meter.get() is not None:
            options["max_retries"] = 0
        super().__init__(config, AsyncOpenAI(**options))

    @classmethod
    def _resolve_base_url(cls, config: AIConfig) -> str | None:
        provider = config.provider
        url = (config.base_url or "").strip()
        for name in cls._BASE_URL_ENVS.get(provider.value, ()):
            if url:
                break
            url = os.getenv(name, "").strip()
        url = url or AI_PROVIDER_DEFAULTS[provider]["base_url"]
        if provider == AIProvider.OLLAMA and url:
            return _normalize_ollama_base_url(url)
        return url


class AzureOpenAIClient(_OpenAIChatClient):
    def __init__(self, config: AIConfig):
        key = _resolve_api_key(config)
        if not config.azure_endpoint_env:
            raise ValueError("azure_endpoint_env is required for azure provider")
        if not config.api_version:
            raise ValueError("api_version is required for azure provider")
        endpoint = os.getenv(config.azure_endpoint_env)
        if not endpoint:
            raise ValueError("Missing Azure endpoint. Check the environment variable in azure_endpoint_env.")
        sdk = AsyncAzureOpenAI(api_key=key, azure_endpoint=endpoint, api_version=config.api_version)
        super().__init__(config, sdk)


class GeminiClient(_ModelClient):
    def __init__(self, config: AIConfig):
        super().__init__(config)
        if config.extra_body:
            raise ValueError("extra_body is not supported by Gemini")
        base = (config.base_url or "").strip() or None
        self.client = genai.Client(
            api_key=_resolve_api_key(config), http_options=types.HttpOptions(base_url=base)
        )

    async def complete(
        self, system: str, user: str, temperature: float | None = None, max_tokens: int | None = None
    ) -> str:
        temp, limit = self._parameters(temperature, max_tokens)
        options = types.GenerateContentConfig(
            system_instruction=system, temperature=temp, max_output_tokens=limit,
            response_mime_type="application/json",
        )
        try:
            async with asyncio.timeout(_GEMINI_TIMEOUT_SECONDS):
                answer = await self.client.aio.models.generate_content(
                    model=self.model, contents=user, config=options
                )
        except TimeoutError as exc:
            raise httpx.ReadTimeout(
                f"Gemini did not answer within {_GEMINI_TIMEOUT_SECONDS} seconds"
            ) from exc

        usage = getattr(answer, "usage_metadata", None)
        if usage is not None:
            prompt = getattr(usage, "prompt_token_count", None) or 0
            total = getattr(usage, "total_token_count", None) or 0
            self._record(prompt, max(0, total - prompt))
        if choices := getattr(answer, "candidates", None):
            _warn_if_cut_off(getattr(choices[0], "finish_reason", None), self.model, limit)
        return getattr(answer, "text", None) or ""


class LiteLLMClient(_AdaptiveClient):
    _PROXY_PREFIX = "litellm_proxy/"

    def __init__(self, config: AIConfig):
        super().__init__(config)
        try:
            import litellm
        except ImportError as exc:
            raise ValueError("Install the optional LiteLLM client with uv sync --extra litellm") from exc
        self._litellm = litellm
        self.api_key = os.getenv(config.api_key_env) if config.api_key_env else None
        self.api_base = (config.base_url or "").strip().rstrip("/") or None
        if self.api_base and not self.model.startswith(self._PROXY_PREFIX):
            self.model = self._PROXY_PREFIX + self.model

    async def complete(
        self, system: str, user: str, temperature: float | None = None, max_tokens: int | None = None
    ) -> str:
        temp, limit = self._parameters(temperature, max_tokens)
        answer = await self._invoke(
            lambda: self._do_request(system, user, temp, limit), self._litellm.BadRequestError
        )
        return self._read_chat(answer, limit)

    async def _do_request(self, system: str, user: str, temperature: float, max_tokens: int):
        request: dict[str, Any] = {
            "model": self.model, "messages": _messages(system, user), "max_tokens": max_tokens,
            "response_format": {"type": "json_object"}, "drop_params": True,
        }
        if self.api_key:
            request["api_key"] = self.api_key
        if self.api_base:
            request["api_base"] = self.api_base
        if self._supports_temperature:
            request["temperature"] = temperature
        request.update(_chat_extra_body(self.config.extra_body or {}, self._supports_temperature, False))
        return await self._litellm.acompletion(**request)


def _uses_anthropic_compatible_api(config: AIConfig) -> bool:
    return (
        config.provider == AIProvider.MINIMAX
        and (config.base_url or "").rstrip("/").endswith("/anthropic")
    )


def _create_single_client(config: AIConfig) -> AIClient:
    if config.provider == AIProvider.OPENAI_CHATGPT:
        from .chatgpt import ChatGPTClient

        return ChatGPTClient(config)
    if config.provider == AIProvider.ANTHROPIC or _uses_anthropic_compatible_api(config):
        return AnthropicClient(config)
    if config.provider == AIProvider.AZURE:
        return AzureOpenAIClient(config)
    if config.provider == AIProvider.GEMINI:
        return GeminiClient(config)
    if config.provider == AIProvider.LITELLM:
        return LiteLLMClient(config)
    return OpenAIClient(config)


class ChainedAIClient(AIClient):
    """Attempt configured routes in order. Each slot owns its own learned settings."""

    def __init__(
        self, configs: list[AIConfig], clients: list[AIClient] | None = None,
        client_factory: Callable[[AIConfig], AIClient] | None = None,
    ):
        self.configs = configs
        self._client_cache = dict(enumerate(clients or ()))
        self._client_factory = client_factory or _create_single_client

    def _get_client(self, index: int) -> AIClient:
        try:
            return self._client_cache[index]
        except KeyError:
            created = self._client_factory(self.configs[index])
            self._client_cache[index] = created
            return created

    async def complete(
        self, system: str, user: str, temperature: float | None = None, max_tokens: int | None = None
    ) -> str:
        last_error = None
        for position, config in enumerate(self.configs):
            try:
                client = self._get_client(position)
                answer = await client.complete(system, user, temperature, max_tokens)
                if answer and answer.strip():
                    return answer
                raise RuntimeError("Empty response from provider")
            except Exception as exc:
                if not self._should_fallback(exc):
                    raise
                last_error = exc
                if position + 1 < len(self.configs):
                    logger.warning(
                        "Switching from %s to %s after %s",
                        config.provider.value, self.configs[position + 1].provider.value,
                        type(exc).__name__,
                    )
        if last_error is None:
            raise RuntimeError("All providers failed")
        # SDK exception bodies can include request URLs, headers and credentials.
        # Only expose short, plain HTTP status lines or the exception type.
        detail = str(last_error).strip()
        if (
            not re.fullmatch(r"[45]\d{2}(?: [A-Za-z]{1,24}){1,10}", detail)
            or re.search(r"\b(authorization|bearer|key|secret|token|password)\b", detail, re.I)
            or any(
                (key := os.getenv(route.api_key_env)) and key in detail
                for route in self.configs if route.api_key_env
            )
        ):
            detail = type(last_error).__name__
        raise RuntimeError(f"All providers failed. Last error: {detail}") from None

    @staticmethod
    def _should_fallback(exc: Exception) -> bool:
        # Account and local usage restrictions apply to the entire operation.
        if isinstance(exc, AIProviderUnavailableError):
            return False
        if isinstance(exc, (
            OpenAIConnectionError, AnthropicConnectionError, httpx.TransportError,
            aiohttp.ClientConnectionError,
        )):
            return True
        if isinstance(exc, aiohttp.ClientResponseError):
            return False
        for field in ("status_code", "code"):
            status = getattr(exc, field, None)
            if isinstance(status, int) and 100 <= status < 600:
                return status in (401, 402, 403, 429) or status >= 500
        text = str(exc).casefold()
        return any(marker in text for marker in (
            "401", "403", "429", "502", "503", "rate limit", "quota", "exceeded",
            "empty response", "service unavailable",
        ))


def _create_chained_client(config: AIConfig) -> ChainedAIClient:
    """Expand legacy provider names without carrying connection options across providers."""
    shared = config.model_dump(include={
        "temperature", "max_tokens", "analysis_concurrency", "enrichment_concurrency",
        "throttle_sec", "languages",
    })
    routes = []
    for name in (config.provider_chain or "").split(","):
        name = name.strip()
        if not name:
            continue
        try:
            provider = AIProvider(name)
        except ValueError as exc:
            raise ValueError(f"Unsupported AI provider in chain: {name}") from exc

        settings = AI_PROVIDER_DEFAULTS[provider].copy()
        if provider == config.provider:
            settings.update(base_url=config.base_url, extra_body=config.extra_body)
            if provider in (AIProvider.MINIMAX, AIProvider.OPENAI_CHATGPT):
                settings["model"] = config.model
            if provider == AIProvider.OPENAI_CHATGPT:
                settings["chatgpt_account"] = config.chatgpt_account
            if provider == AIProvider.AZURE:
                for field in ("azure_endpoint_env", "api_version"):
                    settings[field] = getattr(config, field) or settings[field]
        routes.append(AIConfig(provider=provider, **shared, **settings))
    if not routes:
        raise ValueError("provider_chain is empty")
    return ChainedAIClient(routes)


def create_ai_client(config: AIConfig | AIModelList) -> AIClient:
    if isinstance(config, AIModelList):
        routes = config.client_configs()
        if len(routes) == 1:
            return _create_single_client(routes[0])
        return ChainedAIClient(routes)
    if config.provider_chain:
        return _create_chained_client(config)
    return _create_single_client(config)

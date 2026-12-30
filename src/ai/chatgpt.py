"""Responses API client for a single selected ChatGPT plan registration."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from openai import APIConnectionError, APIError, AsyncOpenAI

from ..models import AIConfig
from .chatgpt_auth import RESOURCE, ChatGPTAuth, api_error
from .client import AIClient
from .errors import AIProviderUnavailableError
from .tokens import record_usage


def _completed_text(response: Any) -> str:
    usage = response.usage
    if usage is not None:
        record_usage(
            "openai-chatgpt",
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
        )
    text = response.output_text
    if not text or not text.strip():
        raise RuntimeError("The completed ChatGPT response contained no text.")
    return text


class ChatGPTClient(AIClient):
    def __init__(self, config: AIConfig, *, auth: ChatGPTAuth | None = None):
        self.config = config
        self.auth = ChatGPTAuth() if auth is None else auth
        access = self.auth.status(config.chatgpt_account)
        if not access.get("connected"):
            raise AIProviderUnavailableError("ChatGPT is not connected. Run newsradar-chatgpt login.")
        if not access.get("plan_usage"):
            raise AIProviderUnavailableError(
                "ChatGPT plan usage is disabled. Run newsradar-chatgpt login --enable-plan."
            )
        self.account = access["client_id"]
        self._blocked: str | None = None
        # Supply credentials per request. An API billing key in the environment
        # must never be used as the default credential for this provider.
        self.client = AsyncOpenAI(
            api_key="chatgpt-plan",
            base_url=RESOURCE,
            max_retries=0,
            timeout=httpx.Timeout(120, connect=20),
        )

    async def _request(self, system: str, user: str) -> str:
        token = await asyncio.to_thread(self.auth.access_token, self.account)
        if self._blocked:
            raise AIProviderUnavailableError(self._blocked)
        session = self.client.with_options(api_key=token)
        request_id = None
        try:
            stream = await session.responses.create(
                instructions=system,
                model=self.config.model,
                input=[{"role": "user", "content": user}],
                store=False,
                stream=True,
            )
            async with stream:
                request_id = stream.response.headers.get("x-request-id")
                async for event in stream:
                    if event.type == "error":
                        raise api_error({"code": event.code}, request_id=request_id)
                    if event.type not in {"response.completed", "response.failed", "response.incomplete"}:
                        continue
                    result = getattr(event, "response", None)
                    error = getattr(result, "error", None)
                    if (
                        event.type == "response.completed"
                        and getattr(result, "status", None) == "completed"
                        and error is None
                        and getattr(result, "output", None)
                    ):
                        return _completed_text(result)
                    raise api_error({"code": getattr(error, "code", None)}, request_id=request_id)
        except (httpx.HTTPError, APIConnectionError, ValueError):
            raise RuntimeError("ChatGPT stream interrupted. All partial output was discarded.") from None
        except APIError as exc:
            # An SSE error may be raised by the SDK before it yields an event.
            raise api_error(
                exc.body, getattr(exc, "status_code", None), getattr(exc, "request_id", None) or request_id
            ) from None
        raise RuntimeError("ChatGPT stream ended without completion. All partial output was discarded.")

    async def complete(
        self,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """The plan endpoint does not accept sampling or output length overrides."""
        if self._blocked:
            raise AIProviderUnavailableError(self._blocked)
        try:
            return await self._request(system, user)
        except AIProviderUnavailableError as error:
            self._blocked = str(error)
            raise

"""Translate MCP workspace choices and serialized items to NewsRadar types."""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import ValidationError

from ..models import SOURCE_REGISTRY, Config, ContentItem
from ..storage.manager import StorageManager, _expand_env_vars
from .errors import NewsRadarMcpError

VALID_SOURCES = frozenset(SOURCE_REGISTRY)
ENV_KEY_RE = re.compile(r"^[A-Z_][A-Z0-9_]*$")


def _is_newsradar_repo(path: Path) -> bool:
    return all((path / marker).exists() for marker in ("src/main.py", "pyproject.toml"))


def resolve_newsradar_path(explicit: str | None = None) -> Path:
    """Explicit paths select data directories. Only auto-discovery needs repo markers."""
    workspace = explicit or os.environ.get("NEWSRADAR_PATH")
    if workspace:
        resolved = Path(workspace).expanduser().resolve()
        if resolved.is_dir():
            return resolved
        raise NewsRadarMcpError(
            "HZ_INVALID_NEWSRADAR_PATH",
            "newsradar_path must be an existing workspace directory.",
            {"newsradar_path": str(resolved)},
        )

    cwd = Path.cwd()
    search = (Path(__file__).resolve().parents[2], cwd, cwd / "NewsRadar", cwd.parent / "NewsRadar")
    for directory in dict.fromkeys(search):
        if _is_newsradar_repo(directory):
            return directory.resolve()
    raise NewsRadarMcpError(
        "HZ_NEWSRADAR_NOT_FOUND",
        "NewsRadar repository was not found. Pass newsradar_path or set NEWSRADAR_PATH.",
        {"checked": ", ".join(map(str, search))},
    )


def resolve_config_path(newsradar_path: Path, config_path: str | None = None) -> Path:
    relative = Path(config_path or "data/config.json").expanduser()
    target = (newsradar_path / relative).resolve()
    if config_path and not relative.is_absolute() and not target.exists():
        target = relative.resolve()
    if target.exists():
        return target
    raise NewsRadarMcpError(
        "HZ_CONFIG_NOT_FOUND", "Config file does not exist.", {"config_path": str(target)}
    )


def _resolve_secrets_path(newsradar_path: Path) -> Path | None:
    designated = os.environ.get("NEWSRADAR_MCP_SECRETS_PATH")
    if designated:
        location = Path(designated).expanduser().resolve()
        if location.is_file():
            return location
        raise NewsRadarMcpError(
            "HZ_SECRETS_NOT_FOUND",
            "NEWSRADAR_MCP_SECRETS_PATH points to a missing file.",
            {"secrets_path": str(location)},
        )

    cwd = Path.cwd()
    names = ("mcp.secrets.json", "mcp.secrets.local.json")
    for folder, filenames in (
        (cwd / ".cursor", names),
        (cwd / "config", names),
        (newsradar_path / "data", ("mcp.secrets.json", "mcp-secrets.json")),
    ):
        for filename in filenames:
            candidate = folder / filename
            if candidate.is_file():
                return candidate.resolve()
    return None


def _load_mcp_secrets(newsradar_path: Path, override: bool = False) -> None:
    location = _resolve_secrets_path(newsradar_path)
    if location is None:
        return

    def invalid(message: str, **context: Any) -> NewsRadarMcpError:
        context["secrets_path"] = str(location)
        return NewsRadarMcpError("HZ_SECRETS_INVALID", message, context)

    try:
        document = json.loads(location.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise invalid("Failed to parse MCP secrets file.", error=str(exc)) from exc

    if not isinstance(document, dict):
        raise invalid("MCP secrets file must be a JSON object.")
    variables = document.get("env", document)
    if not isinstance(variables, dict):
        raise invalid("The env field in MCP secrets must be a JSON object.")

    # Validate before mutating the process environment.
    pending = {}
    for name, value in variables.items():
        if ENV_KEY_RE.fullmatch(name) is None:
            continue
        if not isinstance(value, str):
            raise invalid(f"MCP secret {name} must be a string.", key=name)
        if "\0" in value:
            raise invalid(f"MCP secret {name} contains a null character.", key=name)
        if value.strip() and (override or not os.getenv(name)):
            pending[name] = value
    os.environ.update(pending)


def load_environment(newsradar_path: Path) -> None:
    load_dotenv(newsradar_path / ".env", override=False)
    _load_mcp_secrets(newsradar_path, override=False)


def load_config(config_path: Path) -> Config:
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        return Config.model_validate(_expand_env_vars(raw))
    except (OSError, ValueError, TypeError) as exc:
        # Pydantic's default error text includes the post-expansion input.
        reason = str(exc)
        if isinstance(exc, ValidationError):
            reason = "\n".join(
                f"{'.'.join(map(str, issue['loc']))}: {issue['msg']}"
                for issue in exc.errors(include_input=False, include_url=False)
            )
        raise NewsRadarMcpError(
            "HZ_CONFIG_INVALID",
            "Failed to parse config file.",
            {"config_path": str(config_path), "error": reason},
        ) from exc


def make_storage(config_path: Path) -> StorageManager:
    return StorageManager(data_dir=str(config_path.resolve().parent), config_path=str(config_path))


def get_enabled_sources(config: Config) -> list[str]:
    counts = config.sources.enabled_target_counts()
    return [source for source in SOURCE_REGISTRY if counts.get(source, 0) > 0]


def apply_source_filter(
    config: Config, sources: list[str] | None
) -> tuple[Config, list[str], list[str]]:
    """Narrow existing configuration without activating disabled targets."""
    if not sources:
        return config, get_enabled_sources(config), []

    requested = {name.strip().lower() for name in sources if name.strip()}
    chosen = requested.intersection(VALID_SOURCES)
    result = config.model_copy(deep=True)
    for name, spec in SOURCE_REGISTRY.items():
        if name in chosen:
            continue
        settings = getattr(result.sources, spec.config_field)
        if spec.config_is_list:
            settings.clear()
        elif settings is not None:
            settings.enabled = False
            for field in spec.item_fields:
                getattr(settings, field).clear()
    return result, sorted(chosen), sorted(requested - chosen)


def items_to_dicts(items: list[ContentItem]) -> list[dict[str, Any]]:
    return [item.model_dump(mode="json") for item in items]


def dicts_to_items(payload: list[dict[str, Any]]) -> list[ContentItem]:
    return list(map(ContentItem.model_validate, payload))


def get_source_counts(items: list[ContentItem]) -> dict[str, int]:
    return dict(Counter(item.source_type.value for item in items))

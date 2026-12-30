"""Read validated NewsRadar settings and publish complete files under the data directory."""

import json
import os
import re
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import ValidationError

from ..common.files import atomic_write_text
from ..models import Config


_ENV_VAR_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z_0-9]*)\}")


class ConfigError(ValueError):
    """A saved document could not be read as a valid application record."""


def safe_output_path(root: Path, filename: str) -> Path:
    """Resolve links and require the resulting file to be a direct child of root."""
    folder = root.resolve()
    target = (folder / filename).resolve()
    if target.parent == folder and target != folder:
        return target
    raise ValueError(f"Output path escapes intended root: {target}")


def _expand_env_vars(value: Any) -> Any:
    """Expand each reference once, retaining unknown variables and object keys."""
    if isinstance(value, str):
        return _ENV_VAR_PATTERN.sub(lambda m: os.environ.get(m[1], m[0]), value)
    if isinstance(value, list):
        return list(map(_expand_env_vars, value))
    if isinstance(value, dict):
        return {key: _expand_env_vars(child) for key, child in value.items()}
    return value


def _uses_environment(value: Any) -> bool:
    """Look for expressions in decoded JSON, including JSON-escaped dollar signs."""
    if isinstance(value, dict):
        return any(map(_uses_environment, value.values()))
    if isinstance(value, list):
        return any(map(_uses_environment, value))
    return isinstance(value, str) and _ENV_VAR_PATTERN.search(value) is not None


def _restore_env_refs(new: Any, loaded: Any, raw: Any) -> Any:
    """Compare normalized values, recovering the source expression for unchanged fields."""
    if isinstance(raw, str):
        if _ENV_VAR_PATTERN.search(raw) and type(new) is type(loaded) and new == loaded:
            return raw
    elif isinstance(raw, dict) and isinstance(loaded, dict) and isinstance(new, dict):
        return {
            key: _restore_env_refs(value, loaded[key], raw[key])
            if key in loaded and key in raw else value
            for key, value in new.items()
        }
    elif isinstance(raw, list) and isinstance(loaded, list) and isinstance(new, list):
        return [_restore_list_item(item, loaded, raw) for item in new]
    return new


def _restore_list_item(item: Any, loaded: list, raw: list) -> Any:
    """An edited list may contain moved entries, new entries, and renamed feeds."""
    for previous, document in zip(loaded, raw):
        if item == previous:
            return _restore_env_refs(item, previous, document)

    # Without an exact match, only restore fields that still match at the
    # same relative key. Never assume the old list index identifies a feed.
    if isinstance(item, dict):
        for previous, document in zip(loaded, raw):
            if isinstance(document, dict):
                item = _restore_env_refs(item, previous, document)
    return item


class _Settings(NamedTuple):
    text: str
    document: dict
    model: Config


def _read_settings(path: Path) -> _Settings:
    try:
        text = path.read_bytes().decode("utf-8")
        document = json.loads(text)
    except FileNotFoundError:
        raise FileNotFoundError(f"Configuration file not found: {path}") from None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Invalid JSON in configuration file {path}: {exc}") from None

    try:
        model = Config.model_validate(_expand_env_vars(document))
    except ValidationError as exc:
        # Validation inputs can include expanded API credentials.
        errors = exc.errors(include_input=False, include_url=False, include_context=False)
        fields = [
            f"{'.'.join(map(str, error['loc'])) or 'config'}: {error['type']}"
            for error in errors
        ]
        raise ConfigError(
            f"Configuration validation failed for {path}\n" + "\n".join(fields)
        ) from None
    return _Settings(text, document, model)


class StorageManager:
    """Keep the selected configuration path separate from generated state."""

    def __init__(self, data_dir: str = "data", config_path: str | None = None):
        self.data_dir = Path(data_dir)
        self.config_path = Path(config_path) if config_path else self.data_dir / "config.json"
        self.summaries_dir = self.data_dir / "summaries"
        self.summaries_dir.mkdir(parents=True, exist_ok=True)
        self._loaded: tuple[str, dict] | None = None

    def load_config(self) -> Config:
        settings = _read_settings(self.config_path)
        # Preserve a separate comparison value even if the caller mutates the model
        # or an environment variable changes before the next save.
        self._loaded = (settings.text, settings.model.model_dump(mode="json"))
        return settings.model

    def save_config(self, config: Config, backup: bool = True) -> Path:
        path = self.config_path
        path.parent.mkdir(parents=True, exist_ok=True)
        values = config.model_dump(mode="json")
        output = values
        try:
            previous = _read_settings(path)
        except FileNotFoundError:
            previous = None

        if previous is not None and _uses_environment(previous.document):
            if self._loaded is not None and self._loaded[0] == previous.text:
                baseline = self._loaded[1]
            else:
                baseline = previous.model.model_dump(mode="json")
            output = _restore_env_refs(values, baseline, previous.document)

        text = json.dumps(output, indent=2, ensure_ascii=False) + "\n"
        if backup and previous is not None:
            atomic_write_text(path.with_suffix(".json.bak"), previous.text)
        atomic_write_text(path, text)
        self._loaded = (text, values)
        return path

    def save_daily_summary(self, date: str, markdown: str, language: str = "en") -> Path:
        filename = f"newsradar-{date}-{language}.md"
        destination = safe_output_path(self.summaries_dir, filename)
        atomic_write_text(destination, markdown)
        return destination

    @property
    def _subscriber_path(self) -> Path:
        return self.data_dir / "subscribers.json"

    def load_subscribers(self) -> list:
        path = self._subscriber_path
        try:
            addresses = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ConfigError(f"Cannot read subscriber list from {path}") from None
        if isinstance(addresses, list) and all(isinstance(addr, str) for addr in addresses):
            return addresses
        raise ConfigError(f"Expected a list of subscriber addresses in {path}")

    def add_subscriber(self, email_addr: str):
        addresses = self.load_subscribers()
        if email_addr not in addresses:
            self._save_subscribers([*addresses, email_addr])

    def remove_subscriber(self, email_addr: str):
        addresses = self.load_subscribers()
        if email_addr in addresses:
            addresses.remove(email_addr)
            self._save_subscribers(addresses)

    def _save_subscribers(self, subscribers: list):
        atomic_write_text(self._subscriber_path, json.dumps(subscribers, indent=2))

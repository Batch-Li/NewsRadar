"""File-backed MCP runs, with invalidation following pipeline dependencies."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from heapq import nlargest
from operator import itemgetter
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..common.files import atomic_write_text

logger = logging.getLogger(__name__)

STAGE_ORDER = ("raw", "scored", "filtered", "enriched")
STAGES = {name: f"{name}_items.json" for name in STAGE_ORDER}
_META_PREFIXES = {
    "raw": ("raw_", "fetch_"),
    "scored": ("scored_", "selected_count"),
    "filtered": ("filtered_", "filter_", "topic_", "reanalysis_", "balanced_"),
    "enriched": ("enrichment_", "enriched_", "citation_count"),
    "summary": ("summary_",),
}
RUN_ID_RE = re.compile(r"(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._-]*")
LANGUAGE_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_METADATA = "meta.json"


class InvalidStageError(ValueError):
    """The requested stage has no item artifact in this pipeline."""


def _artifact(directory: Path, filename: str) -> Path:
    """Restrict public artifact access to immediate, non-link children."""
    path = directory / filename
    if not filename or path.name != filename or filename == ".." or path.is_symlink():
        raise ValueError("Invalid artifact filename")
    return path


def _describe_run(directory: Path) -> dict[str, Any] | None:
    """Read each index entry independently so an interrupted run can be skipped."""
    if directory.is_symlink() or not directory.is_dir() or not RUN_ID_RE.fullmatch(directory.name):
        return None
    try:
        marker = _artifact(directory, _METADATA)
        if not marker.is_file():
            return None
        metadata = json.loads(marker.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict):
            raise ValueError("expected a metadata object")
        identity = metadata.get("run_id") or directory.name
        created = metadata.get("created_at", "")
        modified = metadata.get("updated_at", created)
        if not all(isinstance(value, str) for value in (identity, created, modified)):
            raise ValueError("invalid run identifier or timestamp")
        return {
            "run_id": identity,
            "created_at": created,
            "updated_at": modified,
            "meta": metadata,
            "stages": {
                key: _artifact(directory, name).is_file() for key, name in STAGES.items()
            },
        }
    except (OSError, ValueError) as exc:
        logger.warning("Could not read run metadata %s: %s", directory.name, exc)
        return None


@dataclass
class RunStore:
    root: Path

    def __post_init__(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _make_run_id() -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        return f"run-{stamp}-{uuid4().hex[:8]}"

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _run_path(self, run_id: str) -> Path:
        if not RUN_ID_RE.fullmatch(run_id):
            raise ValueError("Invalid run_id")
        folder = self.root.resolve() / run_id
        if folder.is_symlink():
            raise ValueError("Invalid run_id")
        return folder

    def create_run(self, run_id: str | None = None) -> str:
        identifier = run_id or self._make_run_id()
        # mkdir reserves the identifier even if two clients request it concurrently.
        self._run_path(identifier).mkdir(parents=True, exist_ok=False)
        header = {"run_id": identifier, "created_at": self._utc_now()}
        self.write_json(identifier, _METADATA, header)
        return identifier

    def run_dir(self, run_id: str) -> Path:
        folder = self._run_path(run_id)
        if folder.is_dir():
            return folder
        raise FileNotFoundError(f"Run not found: {run_id}")

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        entries = filter(None, map(_describe_run, self.root.iterdir()))
        return nlargest(limit, entries, key=itemgetter("updated_at"))

    def write_json(self, run_id: str, filename: str, payload: Any) -> Path:
        output = _artifact(self.run_dir(run_id), filename)
        atomic_write_text(output, json.dumps(payload, ensure_ascii=False, indent=2))
        return output

    def read_json(self, run_id: str, filename: str) -> Any:
        source = _artifact(self.run_dir(run_id), filename)
        try:
            return json.loads(source.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"Artifact not found: run={run_id} file={filename}") from exc

    def load_meta(self, run_id: str) -> dict[str, Any]:
        return self.read_json(run_id, _METADATA)

    def update_meta(self, run_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        revised = self.load_meta(run_id) | updates | {"updated_at": self._utc_now()}
        self.write_json(run_id, _METADATA, revised)
        return revised

    @staticmethod
    def _stage_file(stage: str) -> str:
        if stage in STAGES:
            return STAGES[stage]
        choices = ", ".join(sorted(STAGES))
        raise InvalidStageError(f"Unsupported stage '{stage}', expected one of: {choices}")

    def has_stage(self, run_id: str, stage: str) -> bool:
        return _artifact(self.run_dir(run_id), self._stage_file(stage)).is_file()

    def latest_stage(self, run_id: str) -> str | None:
        folder = self.run_dir(run_id)
        for stage in reversed(STAGE_ORDER):
            if _artifact(folder, STAGES[stage]).is_file():
                return stage
        return None

    def load_items(self, run_id: str, stage: str) -> list[dict[str, Any]]:
        return self.read_json(run_id, self._stage_file(stage))

    def save_items(self, run_id: str, stage: str, items: list[dict[str, Any]]) -> Path:
        # Preserve dependent results if the upstream replacement fails.
        output = self.write_json(run_id, self._stage_file(stage), items)
        self.invalidate_after(run_id, stage)
        return output

    def invalidate_after(self, run_id: str, stage: str) -> None:
        self._invalidate(run_id, stage, include_stage=False)

    def invalidate_from(self, run_id: str, stage: str) -> None:
        self._invalidate(run_id, stage, include_stage=True)

    def _invalidate(self, run_id: str, stage: str, *, include_stage: bool) -> None:
        if stage not in STAGES:
            raise InvalidStageError(f"Unsupported stage: {stage}")
        first = STAGE_ORDER.index(stage)
        if not include_stage:
            first += 1
        affected = STAGE_ORDER[first:]
        directory = self.run_dir(run_id)
        for key in affected:
            (directory / STAGES[key]).unlink(missing_ok=True)
        for summary in directory.glob("summary-*.md"):
            summary.unlink(missing_ok=True)
        self._invalidate_meta(run_id, (*affected, "summary"))

    def _invalidate_meta(self, run_id: str, stages: tuple[str, ...]) -> None:
        prefixes = tuple(prefix for key in stages for prefix in _META_PREFIXES[key])
        metadata = self.load_meta(run_id)
        stale = [key for key in metadata if key.startswith(prefixes)]
        if stale:
            for key in stale:
                del metadata[key]
            self.write_json(run_id, _METADATA, metadata)

    @staticmethod
    def _summary_file(language: str) -> str:
        if LANGUAGE_RE.fullmatch(language):
            return f"summary-{language}.md"
        raise ValueError("Invalid summary language")

    def save_summary(self, run_id: str, language: str, markdown: str) -> Path:
        path = _artifact(self.run_dir(run_id), self._summary_file(language))
        atomic_write_text(path, markdown)
        return path

    def load_summary(self, run_id: str, language: str) -> str:
        source = _artifact(self.run_dir(run_id), self._summary_file(language))
        try:
            return source.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"Summary not found: run={run_id} lang={language}") from exc

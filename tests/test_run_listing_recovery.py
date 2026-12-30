from pathlib import Path

import pytest

from src.mcp.run_store import RunStore


@pytest.fixture
def journal(tmp_path):
    logs = RunStore(tmp_path / "logs")
    for name in ("previous", "current", "broken"):
        logs.create_run(name)
    logs.save_items("current", "filtered", [])
    return logs


@pytest.mark.parametrize("broken", [
    b'"interrupted', b'\xff', b'false', b'[]', b'{"created_at": []}', b'{"updated_at": 2}',
])
def test_corrupt_run_metadata_does_not_hide_healthy_runs(journal, broken):
    target = journal.run_dir("broken") / "meta.json"
    target.write_bytes(broken)
    entries = journal.list_runs(limit=2)
    assert {e["run_id"] for e in entries} == {"previous", "current"}
    assert [e["run_id"] for e in entries if e["stages"]["filtered"]] == ["current"]
    assert target.read_bytes() == broken


def test_unreadable_run_metadata_does_not_hide_healthy_runs(journal, monkeypatch):
    target = journal.run_dir("broken") / "meta.json"
    original_open = Path.open

    def restricted(path, *args, **kwargs):
        if path == target:
            raise PermissionError("access denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", restricted)
    assert {row["run_id"] for row in journal.list_runs()} == {"previous", "current"}

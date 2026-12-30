"""Command-line behavior of the portable NewsRadar operations helper."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from skills.newsradar.scripts import newsradar_ops
from src.mcp import service
from src.mcp.run_store import RunStore
from src.models import ContentItem


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def config_file(tmp_path):
    file = tmp_path / "reader.json"
    config = {
        "ai": {"provider": "openai", "model": "test", "api_key_env": "NR_MISSING_MODEL"},
        "sources": {"hackernews": {"enabled": True}},
        "processing": {"profiles_dir": str(ROOT / "profiles")},
        "digest": {"max_items": 1},
    }
    file.write_text(json.dumps(config))
    return file


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("NEWSRADAR_PATH", str(ROOT))
    monkeypatch.setattr(service, "load_environment", lambda *args, **kwargs: None)
    monkeypatch.setattr(sys, "path", sys.path.copy())

    def execute(name, *flags):
        status = newsradar_ops.main([name, "--runs-root", str(tmp_path / "store"), *flags])
        streams = capsys.readouterr()
        result = json.loads(streams.out)
        assert result["operation"] == name
        assert status == (0 if result["ok"] else 1)
        return result, streams.err

    return execute


def invoke_copy(folder, *args):
    copied = folder / "installed" / "scripts" / "newsradar_ops.py"
    copied.parent.mkdir(parents=True)
    shutil.copyfile(newsradar_ops.__file__, copied)
    result = subprocess.run(
        [sys.executable, "-I", str(copied), "--runs-root", str(folder / "store"), *args],
        cwd=folder, env={"NEWSRADAR_PATH": str(ROOT), "HOME": str(folder), "PYTHONUTF8": "1"},
        text=True, capture_output=True, timeout=20, check=True,
    )
    data = json.loads(result.stdout)
    assert data["ok"]
    return data["data"]


def test_copied_helper_discovers_service_without_config(tmp_path):
    description = invoke_copy(tmp_path, "run_pipeline", "--describe")
    for key in ("hours", "languages", "threshold", "save_to_newsradar_data"):
        assert key in description["signature"]
    assert not (tmp_path / "store" / "config.json").exists()


def test_explicit_missing_checkout_does_not_fall_back(tmp_path, cli):
    response, _ = cli("list_runs", "--newsradar-path", str(tmp_path / "missing"))
    assert not response["ok"]
    assert response["error"]["code"] == "FileNotFoundError"


def test_validation_reports_missing_environment_as_native_result(tmp_path, cli, config_file, monkeypatch):
    monkeypatch.delenv("NR_MISSING_MODEL", raising=False)
    args_file = tmp_path / "parameters.json"
    args_file.write_text(json.dumps({"config_path": str(config_file)}))
    response, _ = cli("validate_config", "--params-file", str(args_file))
    assert response["ok"]
    assert response["data"]["missing_env"] == ["NR_MISSING_MODEL"]


def test_invalid_config_error_does_not_echo_secret_input(cli, config_file):
    raw = json.loads(config_file.read_text())
    raw["ai"]["provider"] = "do-not-display-test-value"
    config_file.write_text(json.dumps(raw))
    reply, diagnostic = cli("validate_config", "--params", json.dumps({"config_path": str(config_file)}))
    assert reply["error"]["code"] == "HZ_CONFIG_INVALID"
    assert "do-not-display-test-value" not in json.dumps(reply) + diagnostic
    assert any(field["location"] == ["ai", "provider"] for field in reply["error"]["fields"])


def test_filter_recovers_run_config_and_invalidates_only_downstream(tmp_path, config_file, cli):
    store = RunStore(tmp_path / "store")
    name = store.create_run("issue-7")
    store.update_meta(name, {"newsradar_path": str(ROOT), "config_path": str(config_file)})
    records = [
        ContentItem(
            id=key, source_type="hackernews", title=key, url=f"https://example.org/{key}",
            published_at="2026-01-13T12:00:00Z",
            processing={
                "classification": {"profile": "tech-news", "method": "source_override"},
                "analysis": {"score": grade, "reason": "local", "summary": key},
            },
        ).model_dump(mode="json")
        for key, grade in (("brief", 6), ("feature", 9))
    ]
    for stage in ("raw", "scored", "filtered", "enriched"):
        store.save_items(name, stage, records)
    store.save_summary(name, "en", "previous issue")
    params = {"run_id": name, "topic_dedup": False, "threshold": 5}
    report, _ = cli("filter_items", "--params", json.dumps(params))
    assert report["data"]["kept"] == 1
    assert store.load_items(name, "raw") == store.load_items(name, "scored") == records
    assert store.load_items(name, "filtered") == [records[1]]
    assert not store.has_stage(name, "enriched")
    with pytest.raises(FileNotFoundError):
        store.load_summary(name, "en")


def test_read_stage_from_copied_helper_needs_no_active_config(tmp_path):
    store = RunStore(tmp_path / "store")
    name = store.create_run()
    store.update_meta(name, {"config_path": str(tmp_path / "missing.json")})
    store.save_items(name, "raw", [{"id": "front"}, {"id": "back"}])
    params = {"run_id": name, "stage": "raw", "max_items": 1}
    data = invoke_copy(tmp_path, "get_run_stage", "--params", json.dumps(params))
    assert data["items"] == [{"id": "front"}]
    assert data["truncated"] and data["count"] == 2


def test_native_partial_result_and_stdout_are_preserved(cli, monkeypatch):
    original = {"status": "partial_failure", "failed_ids": ["source-7"], "failed": 1}

    async def enrich(self, run_id, newsradar_path=None, config_path=None):
        print(f"Working on {run_id}")
        return original

    monkeypatch.setattr(service.NewsRadarPipelineService, "enrich_items", enrich)
    # A native stage normally recovers metadata, so supply both paths explicitly.
    args = {"run_id": "example", "config_path": "unused.json"}
    reply, stderr = cli("enrich_items", "--params", json.dumps(args))
    assert reply["ok"] and reply["data"] == original
    assert "Working on example" in stderr


@pytest.mark.parametrize("params", ["{invalid", "null", "5", "[]", '{"unsupported":true}', '{}'])
def test_bad_parameters_do_not_execute_service(cli, monkeypatch, params):
    def reader(self, run_id):
        pytest.fail("invalid parameters reached the reader")

    monkeypatch.setattr(service.NewsRadarPipelineService, "get_run_meta", reader)
    result, _ = cli("get_run_meta", "--params", params)
    assert not result["ok"]
    assert result["error"]["code"] in {"TypeError", "ValueError", "JSONDecodeError"}

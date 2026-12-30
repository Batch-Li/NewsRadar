"""Persistent stage transitions, recovery, and identifier isolation."""

import json
import os
from datetime import datetime

import pytest

from src.mcp.run_store import InvalidStageError, RunStore


STAGES = ("raw", "scored", "filtered", "enriched")
FILTER_STATS = {"filtered_count": 1, "topic_removed": 2, "reanalysis_removed": 1, "balanced_removed": 3}
LATER_STATS = {"enrichment_status": "success", "enriched_count": 1, "citation_count": 2,
               "summary_path": "last", "summary_language": "fr"}


@pytest.fixture
def store(tmp_path):
    return RunStore(tmp_path / "journal")


@pytest.fixture
def completed(store):
    run = store.create_run("evening")
    for stage in STAGES:
        store.save_items(run, stage, [{"id": "initial", "at": stage}])
    for lang in ("fr", "en"):
        store.save_summary(run, lang, "old")
    store.update_meta(run, {
        "config_path": "reader.json", "raw_count": 8, "fetch_status": "success",
        "scored_count": 7, "selected_count": 6, **FILTER_STATS, **LATER_STATS,
    })
    return run


def test_create_run_writes_meta(store):
    name = store.create_run()
    path = store.run_dir(name) / "meta.json"
    record = json.loads(path.read_text())
    assert record == store.load_meta(name)
    assert record["run_id"] == name
    assert datetime.fromisoformat(record["created_at"]).tzinfo
    assert store.latest_stage(name) is None


def test_create_run_rejects_existing_id_without_changing_artifacts(store, completed):
    before = {p.name: p.read_bytes() for p in store.run_dir(completed).iterdir()}
    with pytest.raises(FileExistsError):
        store.create_run(completed)
    assert before == {p.name: p.read_bytes() for p in store.run_dir(completed).iterdir()}


@pytest.mark.parametrize("stage", STAGES)
def test_save_and_load_stage_items(store, stage):
    run = store.create_run("Morning.1")
    records = [{"id": "海", "stats": {"score": 0.32}}, {"id": "night", "title": None}]
    file = store.save_items(run, stage, records)
    assert file == store.run_dir(run) / f"{stage}_items.json"
    assert json.loads(file.read_text()) == store.load_items(run, stage) == records
    assert store.has_stage(run, stage)
    assert store.latest_stage(run) == stage


def test_update_meta_sets_updated_at(store):
    run = store.create_run()
    store.update_meta(run, {"hours": 9})
    meta = store.update_meta(run, {"raw_count": 2})
    assert datetime.fromisoformat(meta["updated_at"]) >= datetime.fromisoformat(meta["created_at"])
    assert (meta["hours"], meta["raw_count"]) == (9, 2)
    assert store.load_meta(run) == meta


def test_save_and_load_summary(store):
    run = store.create_run()
    markdown = "## Report\n\n☕\n"
    path = store.save_summary(run, "pt-BR", markdown)
    assert path.name == "summary-pt-BR.md"
    assert store.load_summary(run, "pt-BR") == markdown


@pytest.mark.parametrize("stage", STAGES)
def test_saving_upstream_stage_invalidates_downstream_artifacts(store, completed, stage):
    store.save_items(completed, stage, [])
    assert store.latest_stage(completed) == stage
    assert store.load_items(completed, stage) == []
    for previous in STAGES[:STAGES.index(stage)]:
        assert store.load_items(completed, previous)[0]["at"] == previous
    for later in STAGES[STAGES.index(stage) + 1:]:
        assert not store.has_stage(completed, later)
    for lang in ("fr", "en"):
        with pytest.raises(FileNotFoundError):
            store.load_summary(completed, lang)
    meta = store.load_meta(completed)
    assert "summary_language" not in meta
    if stage in ("raw", "scored"):
        assert set(meta).isdisjoint(FILTER_STATS)
    if stage != "enriched":
        assert set(meta).isdisjoint(LATER_STATS)


def test_failed_enrichment_discards_old_results_but_keeps_filter_stats(store, completed):
    store.invalidate_from(completed, "enriched")
    assert store.latest_stage(completed) == "filtered"
    meta = store.load_meta(completed)
    assert FILTER_STATS.items() <= meta.items()
    assert set(meta).isdisjoint(LATER_STATS)
    assert not list(store.run_dir(completed).glob("summary-*.md"))


def test_invalidating_raw_clears_stage_results_but_keeps_run_context(store, completed):
    store.invalidate_from(completed, "raw")
    assert store.latest_stage(completed) is None
    assert {f.name for f in store.run_dir(completed).iterdir()} == {"meta.json"}
    meta = store.load_meta(completed)
    assert meta["config_path"] == "reader.json"
    assert meta["run_id"] == completed
    assert set(meta).isdisjoint({"raw_count", "fetch_status", "scored_count", "selected_count",
                                *FILTER_STATS, *LATER_STATS})


def test_unsupported_stage_raises(store, completed):
    for method in (store.load_items, store.has_stage, store.invalidate_after):
        with pytest.raises(InvalidStageError):
            method(completed, "draft")
    assert store.latest_stage(completed) == "enriched"


def test_missing_run_raises(store):
    with pytest.raises(FileNotFoundError):
        store.load_meta("unknown")
    assert store.list_runs() == []


@pytest.mark.parametrize("name", ["../../escape", "day/01", "/root", "a..b", "a\\b", ".", "-file"])
def test_rejects_path_traversal_run_id(store, name):
    with pytest.raises(ValueError):
        store.create_run(name)
    with pytest.raises(ValueError):
        store.run_dir(name)


@pytest.mark.parametrize("locale", ["../zh", "en/fr", "en.md", "", "fr\\file"])
def test_rejects_unsafe_summary_language(store, locale):
    name = store.create_run()
    with pytest.raises(ValueError):
        store.save_summary(name, locale, "unsafe")
    with pytest.raises(ValueError):
        store.load_summary(name, locale)


def test_missing_artifact_raises(store):
    name = store.create_run()
    with pytest.raises(FileNotFoundError):
        store.load_items(name, "scored")
    with pytest.raises(FileNotFoundError):
        store.load_summary(name, "es")


def test_list_runs_returns_desc_order(store):
    for number, name in enumerate(("winter", "summer", "autumn"), 1):
        store.create_run(name)
        store.update_meta(name, {"created_at": f"2025-0{number}-01T00:00:00Z"})
    store.save_items("autumn", "raw", [])
    listing = store.list_runs(limit=2)
    assert [entry["run_id"] for entry in listing] == ["autumn", "summer"]
    assert listing[0]["stages"]["raw"]
    assert not listing[1]["stages"]["raw"]


@pytest.mark.parametrize("output", ["meta", "items", "markdown"])
def test_replace_failure_preserves_destination_and_cleans_temp(store, completed, monkeypatch, output):
    directory = store.run_dir(completed)
    writes = {
        "meta": lambda: store.update_meta(completed, {"raw_count": 100}),
        "items": lambda: store.save_items(completed, "enriched", [{"id": "new"}]),
        "markdown": lambda: store.save_summary(completed, "fr", "new"),
    }
    before = {file.name: file.read_bytes() for file in directory.iterdir()}

    def blocked(src, dst):
        raise PermissionError("read-only archive")

    monkeypatch.setattr(os, "replace", blocked)
    with pytest.raises(PermissionError):
        writes[output]()
    assert {file.name: file.read_bytes() for file in directory.iterdir()} == before

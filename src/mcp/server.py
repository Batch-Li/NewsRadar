"""NewsRadar's stdio MCP entry point and protocol envelopes."""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
from functools import wraps
from threading import Lock
from time import perf_counter
from typing import Any, Awaitable, Callable, ParamSpec

from mcp.server.fastmcp import FastMCP
from rich.console import Console

from ..cli.arguments import add_log_level_argument
from ..cli.logging import configure_logging
from .errors import NewsRadarMcpError
from .service import NewsRadarPipelineService

console = Console(stderr=True)
mcp = FastMCP("newsradar-mcp")
service = NewsRadarPipelineService(console=console)

SERVER_STARTED_AT = datetime.now(timezone.utc).isoformat()
METRICS: dict[str, Any] = {
    "started_at": SERVER_STARTED_AT,
    "tool_calls_total": 0,
    "tool_calls_success": 0,
    "tool_calls_failed": 0,
    "tool_calls_by_name": {},
    "tool_errors_by_code": {},
    "tool_last_duration_ms": {},
    "last_error": None,
}
_metrics_lock = Lock()


def _response_meta(duration_ms: float | None) -> dict[str, Any]:
    metadata: dict[str, Any] = {"timestamp": datetime.now(timezone.utc).isoformat()}
    if duration_ms is not None:
        metadata["duration_ms"] = round(duration_ms, 2)
    return metadata


def _ok(tool: str, data: dict[str, Any], duration_ms: float | None = None) -> dict[str, Any]:
    return {"ok": True, "tool": tool, "data": data, "meta": _response_meta(duration_ms)}


def _err(tool: str, error: Exception, duration_ms: float | None = None) -> dict[str, Any]:
    failure = error if isinstance(error, NewsRadarMcpError) else NewsRadarMcpError(
        "HZ_INTERNAL_ERROR", str(error)
    )
    return {
        "ok": False,
        "tool": tool,
        "error": {
            "code": failure.code,
            "message": failure.message,
            "details": failure.details,
        },
        "meta": _response_meta(duration_ms),
    }


def _record_metrics(
    tool: str, ok: bool, duration_ms: float, error_code: str | None = None
) -> None:
    with _metrics_lock:
        METRICS["tool_calls_total"] += 1
        METRICS["tool_calls_success" if ok else "tool_calls_failed"] += 1
        calls = METRICS["tool_calls_by_name"]
        calls[tool] = calls.get(tool, 0) + 1
        METRICS["tool_last_duration_ms"][tool] = round(duration_ms, 2)
        if not ok and error_code:
            errors = METRICS["tool_errors_by_code"]
            errors[error_code] = errors.get(error_code, 0) + 1
            METRICS["last_error"] = {
                "tool": tool,
                "code": error_code,
                "at": datetime.now(timezone.utc).isoformat(),
            }


def _metrics_snapshot() -> dict[str, Any]:
    with _metrics_lock:
        snapshot = deepcopy(METRICS)
    elapsed = datetime.now(timezone.utc) - datetime.fromisoformat(SERVER_STARTED_AT)
    snapshot["uptime_seconds"] = round(elapsed.total_seconds(), 2)
    return snapshot


def _finish(tool: str, started: float, result: dict[str, Any] | Exception) -> dict[str, Any]:
    elapsed = (perf_counter() - started) * 1000
    if isinstance(result, Exception):
        response = _err(tool, result, elapsed)
        _record_metrics(tool, False, elapsed, response["error"]["code"])
    else:
        response = _ok(tool, result, elapsed)
        _record_metrics(tool, True, elapsed)
    return response


async def _run_tool(
    tool: str, runner: Callable[[], Awaitable[dict[str, Any]]]
) -> dict[str, Any]:
    start = perf_counter()
    try:
        payload = await runner()
    except Exception as exc:
        return _finish(tool, start, exc)
    return _finish(tool, start, payload)


def _run_sync_tool(tool: str, runner: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    start = perf_counter()
    try:
        payload = runner()
    except Exception as exc:
        return _finish(tool, start, exc)
    return _finish(tool, start, payload)


def _resource_result(resource: str, loader: Callable[[], Any]) -> dict[str, Any]:
    try:
        return {"ok": True, "resource": resource, "data": loader()}
    except Exception as exc:
        return _err(resource, exc)


_Params = ParamSpec("_Params")


def _pipeline_tool(
    function: Callable[_Params, Awaitable[dict[str, Any]]],
) -> Callable[_Params, Awaitable[dict[str, Any]]]:
    """Keep MCP's typed schema on each endpoint while sharing call accounting."""
    @wraps(function)
    async def invoke(*args: _Params.args, **kwargs: _Params.kwargs) -> dict[str, Any]:
        return await _run_tool(function.__name__, lambda: function(*args, **kwargs))

    mcp.tool()(invoke)
    return invoke


def _query_tool(
    function: Callable[_Params, dict[str, Any]],
) -> Callable[_Params, dict[str, Any]]:
    @wraps(function)
    def invoke(*args: _Params.args, **kwargs: _Params.kwargs) -> dict[str, Any]:
        return _run_sync_tool(function.__name__, lambda: function(*args, **kwargs))

    mcp.tool()(invoke)
    return invoke


@_pipeline_tool
async def hz_validate_config(
    newsradar_path: str | None = None,
    config_path: str | None = None,
    sources: list[str] | None = None,
    check_env: bool = True,
) -> dict[str, Any]:
    """Check the workspace configuration, source selection and required variables."""
    return await service.validate_config(
        newsradar_path=newsradar_path, config_path=config_path, sources=sources, check_env=check_env
    )


@_pipeline_tool
async def hz_fetch_items(
    hours: int | None = None,
    run_id: str | None = None,
    newsradar_path: str | None = None,
    config_path: str | None = None,
    sources: list[str] | None = None,
) -> dict[str, Any]:
    """Start a new run and save merged raw items. An explicit run ID must be unused."""
    return await service.fetch_items(
        hours=hours, run_id=run_id, newsradar_path=newsradar_path,
        config_path=config_path, sources=sources,
    )


@_pipeline_tool
async def hz_score_items(
    run_id: str,
    source_stage: str = "raw",
    newsradar_path: str | None = None,
    config_path: str | None = None,
) -> dict[str, Any]:
    """Score a saved stage and invalidate any results derived from older scores."""
    return await service.score_items(
        run_id=run_id, source_stage=source_stage,
        newsradar_path=newsradar_path, config_path=config_path,
    )


@_pipeline_tool
async def hz_filter_items(
    run_id: str,
    threshold: float | None = None,
    source_stage: str = "scored",
    topic_dedup: bool = True,
    newsradar_path: str | None = None,
    config_path: str | None = None,
) -> dict[str, Any]:
    """Select digest candidates using the score threshold and optional topic deduplication."""
    return await service.filter_items(
        run_id=run_id, threshold=threshold, source_stage=source_stage,
        topic_dedup=topic_dedup, newsradar_path=newsradar_path, config_path=config_path,
    )


@_pipeline_tool
async def hz_enrich_items(
    run_id: str,
    source_stage: str = "filtered",
    newsradar_path: str | None = None,
    config_path: str | None = None,
) -> dict[str, Any]:
    """Enrich the chosen stage and store the results for localized summaries."""
    return await service.enrich_items(
        run_id=run_id, source_stage=source_stage,
        newsradar_path=newsradar_path, config_path=config_path,
    )


@_pipeline_tool
async def hz_generate_summary(
    run_id: str,
    language: str | None = None,
    source_stage: str | None = None,
    newsradar_path: str | None = None,
    config_path: str | None = None,
    save_to_newsradar_data: bool = False,
) -> dict[str, Any]:
    """Render a Markdown summary, using the latest available stage by default."""
    return await service.generate_summary(
        run_id=run_id, language=language, source_stage=source_stage,
        newsradar_path=newsradar_path, config_path=config_path,
        save_to_newsradar_data=save_to_newsradar_data,
    )


@_pipeline_tool
async def hz_run_pipeline(
    hours: int | None = None,
    languages: list[str] | None = None,
    threshold: float | None = None,
    newsradar_path: str | None = None,
    config_path: str | None = None,
    sources: list[str] | None = None,
    enrich: bool = True,
    topic_dedup: bool = True,
    save_to_newsradar_data: bool = False,
) -> dict[str, Any]:
    """Collect, score and select items, optionally enrich them, then build summaries."""
    return await service.run_pipeline(
        hours=hours, languages=languages, threshold=threshold,
        newsradar_path=newsradar_path, config_path=config_path, sources=sources,
        enrich=enrich, topic_dedup=topic_dedup, save_to_newsradar_data=save_to_newsradar_data,
    )


@_query_tool
def hz_list_runs(limit: int = 20) -> dict[str, Any]:
    """List runs by most recent update with available stages."""
    return service.list_runs(limit=limit)


@_query_tool
def hz_get_run_meta(run_id: str) -> dict[str, Any]:
    """Read recorded workspace details, stage counts and run status."""
    return service.get_run_meta(run_id)


@_query_tool
def hz_get_run_stage(run_id: str, stage: str, max_items: int = 200) -> dict[str, Any]:
    """Read up to max_items from a raw, scored, filtered or enriched artifact."""
    return service.get_run_stage(run_id=run_id, stage=stage, max_items=max_items)


@_query_tool
def hz_get_run_summary(run_id: str, language: str | None = None) -> dict[str, Any]:
    """Return saved Markdown in the requested or last generated language."""
    return service.get_run_summary(run_id=run_id, language=language)


@_query_tool
def hz_get_metrics() -> dict[str, Any]:
    """Inspect tool calls, durations and error counts for this server process."""
    return _metrics_snapshot()


@_pipeline_tool
async def hz_send_webhook(
    date: str,
    language: str | None = None,
    important_items: int = 0,
    all_items: int = 0,
    result: str = "success",
    summary: str = "",
    newsradar_path: str | None = None,
    config_path: str | None = None,
) -> dict[str, Any]:
    """Send the supplied digest status and summary to the configured webhook."""
    return await service.send_webhook(
        date=date, language=language, important_items=important_items,
        all_items=all_items, result=result, summary=summary,
        newsradar_path=newsradar_path, config_path=config_path,
    )


@mcp.resource("newsradar://server/info")
def r_server_info() -> dict[str, Any]:
    """Identify the server and its artifact directory."""
    return {
        "name": mcp.name,
        "started_at": SERVER_STARTED_AT,
        "runs_root": str(service.runs_root.resolve()),
    }


@mcp.resource("newsradar://metrics")
def r_metrics() -> dict[str, Any]:
    return _resource_result("newsradar://metrics", _metrics_snapshot)


@mcp.resource("newsradar://runs")
def r_runs() -> dict[str, Any]:
    return _resource_result("newsradar://runs", lambda: service.list_runs(limit=30))


@mcp.resource("newsradar://runs/{run_id}/meta")
def r_run_meta(run_id: str) -> dict[str, Any]:
    uri = f"newsradar://runs/{run_id}/meta"
    return _resource_result(uri, lambda: service.get_run_meta(run_id))


@mcp.resource("newsradar://runs/{run_id}/items/{stage}")
def r_run_items(run_id: str, stage: str) -> dict[str, Any]:
    uri = f"newsradar://runs/{run_id}/items/{stage}"
    return _resource_result(
        uri, lambda: service.get_run_stage(run_id=run_id, stage=stage, max_items=200)
    )


@mcp.resource("newsradar://runs/{run_id}/summary/{language}")
def r_run_summary(run_id: str, language: str) -> dict[str, Any]:
    uri = f"newsradar://runs/{run_id}/summary/{language}"
    return _resource_result(
        uri, lambda: service.get_run_summary(run_id=run_id, language=language)
    )


@mcp.resource("newsradar://config/effective")
def r_effective_config() -> dict[str, Any]:
    return _resource_result("newsradar://config/effective", service.get_effective_config)


def main() -> None:
    parser = argparse.ArgumentParser(prog="newsradar-mcp", description="NewsRadar MCP over stdio")
    add_log_level_argument(parser, default="INFO")
    options = parser.parse_args()
    configure_logging(console, level=options.log_level)
    mcp.run()


if __name__ == "__main__":
    main()

"""JSON interface to the installed checkout's staged digest operations."""

from __future__ import annotations

import argparse
import asyncio
from contextlib import redirect_stdout
import inspect
import json
import os
from pathlib import Path
import sys
from typing import Any

OPERATIONS = (
    "validate_config",
    "fetch_items", "score_items", "filter_items", "enrich_items",
    "generate_summary", "run_pipeline",
    "list_runs", "get_run_meta", "get_run_stage", "get_run_summary",
)


def find_checkout(explicit: str | None) -> Path:
    selection = explicit or os.getenv("NEWSRADAR_PATH")
    if selection:
        options = [Path(selection).expanduser().resolve()]
    else:
        here = Path.cwd()
        options = [here, *here.parents, *Path(__file__).resolve().parents]
    for root in options:
        if (root / "src/mcp/service.py").is_file() and (root / "pyproject.toml").is_file():
            return root
    raise FileNotFoundError("Select a NewsRadar checkout with --newsradar-path or NEWSRADAR_PATH.")


def repo_path(repo: Path, value: str) -> Path:
    return (repo / Path(value).expanduser()).resolve()


def _parameters(args: argparse.Namespace, signature: inspect.Signature, repo: Path) -> dict:
    if args.params_file is not None:
        raw = Path(args.params_file).expanduser().read_text(encoding="utf-8")
    else:
        raw = args.params if args.params is not None else "{}"
    values = json.loads(raw)
    if not isinstance(values, dict):
        raise ValueError("Parameters must be a JSON object.")
    if "newsradar_path" in signature.parameters:
        requested = values.get("newsradar_path")
        if requested is not None and repo_path(repo, requested) != repo:
            raise ValueError("newsradar_path must match the selected checkout.")
        values["newsradar_path"] = str(repo)
    if "config_path" in signature.parameters and values.get("config_path") is not None:
        values["config_path"] = str(repo_path(repo, values["config_path"]))
    signature.bind(**values)
    return values


async def call_service(args: argparse.Namespace, repo: Path) -> Any:
    if args.operation not in OPERATIONS:
        raise ValueError("Unknown operation.")
    sys.path.insert(0, str(repo))
    try:
        from src.mcp.service import NewsRadarPipelineService

        runs = repo_path(repo, args.runs_root or "data/mcp-runs")
        target = getattr(NewsRadarPipelineService(runs_root=runs), args.operation)
        signature = inspect.signature(target)
        if args.describe:
            return dict(signature=str(signature), description=inspect.getdoc(target) or "")
        result = target(**_parameters(args, signature, repo))
        if inspect.isawaitable(result):
            return await result
        return result
    finally:
        sys.path.remove(str(repo))


def error_result(exc: Exception) -> dict[str, Any]:
    """Keep diagnostic categories while omitting validation inputs and provider details."""
    kind = type(exc).__name__
    reason = exc
    problem = dict(code=kind, message="Check local run diagnostics. Omit credentials when sharing errors.")
    if kind == "NewsRadarMcpError":
        problem.update(code=exc.code, message=exc.message)
        reason = exc.__cause__ or exc.__context__
    elif isinstance(exc, (FileNotFoundError, TypeError, ValueError, ModuleNotFoundError)):
        if kind != "ValidationError":
            problem["message"] = str(exc)
    if type(reason).__name__ == "ValidationError":
        problem["fields"] = [
            dict(location=list(issue["loc"]), type=issue["type"])
            for issue in reason.errors(include_input=False, include_context=False, include_url=False)
        ]
    return problem


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=OPERATIONS)
    cli.add_argument("--newsradar-path", help="Checkout containing src/mcp/service.py")
    cli.add_argument("--runs-root", help="Run store relative to checkout (default data/mcp-runs)")
    cli.add_argument("--describe", action="store_true", help="Inspect parameters without running")
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--params", help="JSON keyword arguments")
    source.add_argument("--params-file", help="UTF-8 JSON file relative to the current directory")
    args = cli.parse_args(argv)
    try:
        with redirect_stdout(sys.stderr):
            data = asyncio.run(call_service(args, find_checkout(args.newsradar_path)))
        result = dict(ok=True, operation=args.operation, data=data)
    except Exception as exc:
        result = dict(ok=False, operation=args.operation, error=error_result(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return int(not result["ok"])


if __name__ == "__main__":
    raise SystemExit(main())

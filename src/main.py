"""Command-line entry point for a single NewsRadar briefing."""

import argparse
import asyncio
import shlex
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console

from . import __version__
from .cli.arguments import add_data_dir_arguments, add_log_level_argument
from .cli.icons import get_icons
from .cli.logging import configure_logging
from .models import AIProvider, Config, configured_models
from .orchestrator import NewsRadarOrchestrator
from .processing.collection_window import collection_hours
from .storage.manager import ConfigError, StorageManager

console = Console()


def print_banner() -> None:
    console.print("NewsRadar · Personal news and social briefings", style="bold cyan")


def _hours_argument(value: str) -> int:
    try:
        hours = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from exc
    try:
        return collection_hours(hours)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect news, generate a briefing and deliver it to configured channels."
    )
    parser.add_argument("--version", action="version", version=f"NewsRadar {__version__}")
    parser.add_argument("--hours", type=_hours_argument, help="Override the collection window in hours")
    parser.add_argument(
        "--export-pages", action="store_true",
        help="Write an additional Jekyll copy under docs/_posts",
    )
    add_data_dir_arguments(parser)
    add_log_level_argument(parser)
    return parser


def _missing_config(target: Path, options: argparse.Namespace) -> None:
    console.print(f"{get_icons()['error']} Configuration file not found!", style="bold red")
    console.print(f"Expected config: {target}", markup=False)
    for root in (Path(options.data_dir), Path("data")):
        template = root / "config.example.json"
        if template.is_file():
            console.print("To create a configuration, run the following and edit the copy.")
            if target.parent != Path("."):
                console.print("  " + shlex.join(["mkdir", "-p", str(target.parent)]), markup=False)
            console.print("  " + shlex.join(["cp", str(template), str(target)]), markup=False)
            break
    if options.config is None and options.data_dir == "data":
        console.print("For interactive setup, run uv run newsradar-wizard.")


def _settings(storage: StorageManager, options: argparse.Namespace) -> Config:
    try:
        return storage.load_config()
    except FileNotFoundError:
        _missing_config(Path(storage.config_path), options)
    except ConfigError as error:
        console.print(
            f"{get_icons()['error']} Error loading configuration: {error}",
            style="red", markup=False,
        )
    raise SystemExit(1)


def main() -> None:
    parser = _parser()
    options = parser.parse_args(sys.argv[1:])
    icons = get_icons()
    try:
        configure_logging(console, level=options.log_level)
        load_dotenv()
        print_banner()
        storage = StorageManager(data_dir=options.data_dir, config_path=options.config)
        config = _settings(storage, options)
        try:
            hours = collection_hours(config.collection.time_window_hours, options.hours)
        except ValueError as error:
            parser.error(str(error))

        icons = get_icons(config.display.icon_style)
        if AIProvider.OPENAI_CHATGPT in {model.provider for model in configured_models(config.ai)}:
            from .ai.chatgpt_auth import MANAGE_USAGE_URL

            console.print(f"Using ChatGPT plan. Manage usage: {MANAGE_USAGE_URL}", markup=False)
        job = NewsRadarOrchestrator(config, storage, console=console)
        asyncio.run(job.run(force_hours=hours, export_pages=options.export_pages))
    except KeyboardInterrupt:
        console.print(f"{icons['warning']} Interrupted by user", style="yellow")
        raise SystemExit(0) from None
    except Exception as error:
        console.print(f"{icons['error']} Fatal error: {error}", style="bold red", markup=False)
        if options.log_level == "DEBUG":
            console.print_exception(show_locals=False)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()

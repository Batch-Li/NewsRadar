"""Options shared by NewsRadar's terminal entry points."""

import argparse


def add_log_level_argument(parser: argparse.ArgumentParser, default: str = "WARNING") -> None:
    parser.add_argument(
        "-l", "--log-level",
        metavar="LEVEL",
        type=str.upper,
        choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        help="Show messages at LEVEL and above (default %(default)s)",
        default=default,
    )


def add_data_dir_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-d", "--data-dir", metavar="PATH", default="data",
        help="Store summaries and subscriber lists here (default %(default)s)",
    )
    parser.add_argument(
        "-c", "--config", metavar="PATH",
        help="Read settings from PATH (default <data-dir>/config.json)",
    )

"""Command parsers shared by the wizard and the daily run."""

import argparse

import pytest

from src.cli.arguments import add_data_dir_arguments, add_log_level_argument


@pytest.fixture
def parser():
    command = argparse.ArgumentParser()
    add_log_level_argument(command)
    add_data_dir_arguments(command)
    return command


def test_default_destination_has_no_explicit_config(parser):
    opts = parser.parse_args([])
    assert (opts.config, opts.data_dir, opts.log_level) == (None, "data", "WARNING")


@pytest.mark.parametrize("flags", [("-l", "-d", "-c"), ("--log-level", "--data-dir", "--config")])
def test_paths_remain_literal_and_level_is_normalized(parser, flags):
    log, data, config = flags
    opts = parser.parse_args([data, "run [archive]", log, "dEbUg", config, "./reports/一.json"])
    assert opts.data_dir == "run [archive]"
    assert opts.config == "./reports/一.json"
    assert opts.log_level == "DEBUG"


def test_caller_can_choose_a_quieter_default():
    command = argparse.ArgumentParser()
    add_log_level_argument(command, default="ERROR")
    assert command.parse_args([]).log_level == "ERROR"
    assert command.parse_args(["-l", "info"]).log_level == "INFO"


def test_bad_level_is_a_usage_error(parser, capsys):
    with pytest.raises(SystemExit) as stopped:
        parser.parse_args(["--log-level", "NOT-A-LEVEL"])
    assert stopped.value.code == 2
    assert "NOT-A-LEVEL" in capsys.readouterr().err

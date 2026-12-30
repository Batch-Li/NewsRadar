"""A usage report must be independent from both the meter and other reports."""

import pytest

from src.ai.tokens import get_usage_snapshot, record_usage, reset_usage


@pytest.fixture
def bill():
    reset_usage()
    try:
        record_usage("east", input_tokens=13, output_tokens=5)
        record_usage("west", input_tokens=7)
        record_usage("west", output_tokens=4)
        yield get_usage_snapshot()
    finally:
        reset_usage()


def test_closed_interval_remains_balanced_after_another_call_and_reset(bill):
    record_usage("east", 1, 2)
    record_usage("north", 3, 6)
    assert get_usage_snapshot().total_tokens == 41
    reset_usage()
    assert get_usage_snapshot().total_tokens == 0
    assert (bill.total_input_tokens, bill.total_output_tokens) == (20, 9)
    assert {name: usage.total for name, usage in bill.per_provider.items()} == {
        "east": 18,
        "west": 11,
    }
    assert sum(entry.total for entry in bill.per_provider.values()) == bill.total_tokens


def test_report_consumers_can_edit_their_own_breakdown(bill):
    other = get_usage_snapshot()
    bill.per_provider["west"].input_tokens = 400
    bill.per_provider["east"].output_tokens = 100
    bill.per_provider.pop("east")
    for report in (other, get_usage_snapshot()):
        assert report.total_tokens == 29
        assert report.per_provider["east"].output_tokens == 5
        assert report.per_provider["west"].input_tokens == 7

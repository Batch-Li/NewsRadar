from datetime import UTC, datetime

import pytest

from src.common.retry import retry_after_seconds, retry_delay_within_budget


@pytest.mark.parametrize(("header", "seconds"), [
    (None, 9), ("", 9), ("5 seconds", 9), ("NaN", 9), ("+inf", 9),
    ("-inf", 9), ("-0.25", 0), ("0", 0), (" 4.75 ", 4.75), ("75", 75),
    ("Thu, 01 Feb 2024 10:00:31 GMT", 31),
    ("Thu, 01 Feb 2024 12:01:00 +0200", 60),
    ("Thu, 01 Feb 2024 10:00:02", 2),
    ("Wed, 31 Jan 2024 23:59:59 GMT", 0),
])
def test_delay_is_finite_and_never_negative(header, seconds):
    now = datetime(2024, 2, 1, 10, tzinfo=UTC)
    assert retry_after_seconds(header, now=now, default=9) == seconds


@pytest.mark.parametrize(("header", "budget", "delay"), [
    (None, 5, 5), (None, 4, None), ("0", 0, 0), ("60", 60, 60),
    ("60.01", 60, None), ("17", 3, None),
])
def test_excess_delay_cancels_retry_instead_of_shortening_wait(header, budget, delay):
    assert retry_delay_within_budget(header, budget=budget) == delay

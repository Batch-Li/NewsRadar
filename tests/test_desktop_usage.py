"""Desktop budget accounting with in-memory completions and a temporary local ledger."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from openai import APIStatusError

from desktop.preferences import Notice, Preferences, Settings
from desktop.usage import Usage, UsageLimit
from src.ai.client import OpenAIClient
from src.ai.errors import AIProviderUnavailableError


def answer(incoming=12, outgoing=8):
    return SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=incoming, completion_tokens=outgoing),
        choices=[SimpleNamespace(message=SimpleNamespace(content="OK"))],
    )


@pytest.fixture
def sdk(monkeypatch):
    create = AsyncMock(return_value=answer())
    options = []

    def make_client(**kwargs):
        options.append(kwargs)
        return SimpleNamespace(
            close=AsyncMock(),
            chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
            max_retries=kwargs.get("max_retries", 2),
        )

    monkeypatch.setattr("src.ai.client.AsyncOpenAI", make_client)
    return create, options


def client(prefs):
    return OpenAIClient(prefs.pipeline().ai, api_key="offline-placeholder")


def test_bridge_connection_and_translations_share_one_local_quota(tmp_path, sdk):
    from desktop.app import Desktop

    create, _ = sdk
    bridge = Desktop(tmp_path, SimpleNamespace(get_password=lambda *_: "offline-placeholder"))
    prefs = Preferences(dailyCalls=2, autoTranslate="on")
    assert bridge.invoke("save", {"prefs": prefs.model_dump()})["ok"]
    request = {"model": prefs.model, "endpoint": prefs.endpoint,
               "instruction": "Translate", "items": [{"text": "Offline"}]}
    assert bridge.invoke("test", {"prefs": prefs.model_dump()})["ok"]
    assert bridge.invoke("autoTranslate", request)["ok"]
    assert "上限" in bridge.invoke("translate", request)["error"]
    assert create.await_count == 2 and bridge.invoke("usage")["value"]["calls"] == 2


def test_schedule_defaults_and_budget_validation(tmp_path):
    prefs = Preferences()
    assert (prefs.morningTime, prefs.eveningTime) == ("08:00", "18:00")
    assert not any([prefs.morning, prefs.evening, prefs.alerts, prefs.includeDetails, prefs.dailyCalls,
                    prefs.dailyBudget, prefs.inputPrice, prefs.outputPrice])
    for args in ({"dailyCalls": -1}, {"dailyCalls": 1.5}, {"morningTime": "24:00"}, {"eveningTime": "4:15"},
                 {"inputPrice": float("inf")}, {"outputPrice": -1}, {"dailyBudget": float("nan")}):
        with pytest.raises(ValueError):
            Preferences(**args)
    with pytest.raises(Notice, match="价格"):
        Settings(tmp_path, None).save({"dailyBudget": 1}, {})


def test_budget_is_desktop_only_survives_restart_and_stores_no_content(tmp_path, sdk):
    create, options = sdk
    prefs = Preferences(dailyCalls=1, inputPrice=1.5, outputPrice=6)
    meter = Usage(tmp_path)
    with meter.track(prefs):
        model = client(prefs)
        assert asyncio.run(model.complete("PRIVATE SYSTEM", "PRIVATE INPUT")) == "OK"
        with pytest.raises(UsageLimit, match="次数") as err:
            asyncio.run(model.complete("s", "u"))
        assert isinstance(err.value, Notice) and isinstance(err.value, AIProviderUnavailableError)
    assert options[0]["max_retries"] == 0
    assert create.await_count == 1
    assert asyncio.run(client(prefs).complete("cli", "unmetered")) == "OK"
    assert "max_retries" not in options[1]
    stats = Usage(tmp_path).summary()
    assert stats == dict(date=stats["date"], calls=1, input=12, output=8, cost=0.000066, estimated=False)
    for path in tmp_path.iterdir():
        for marker in [b"PRIVATE", b"offline-placeholder", prefs.endpoint.encode()]:
            assert marker not in path.read_bytes()


def test_concurrent_calls_reserve_before_http_and_settle_using_actual_tokens(tmp_path, sdk):
    create, _ = sdk
    meter = Usage(tmp_path)
    prefs = Preferences(dailyBudget=0.0015, inputPrice=0.001, outputPrice=1)

    async def run():
        start, finish = asyncio.Event(), asyncio.Event()

        async def delayed(**kwargs):
            start.set()
            await finish.wait()
            return answer()

        create.side_effect = delayed
        with meter.track(prefs):
            model = client(prefs)
            pending = asyncio.create_task(model.complete("s", "u", max_tokens=1000))
            await asyncio.wait_for(start.wait(), 2)
            assert meter.summary()["estimated"]
            with pytest.raises(UsageLimit, match="预算"):
                await model.complete("s", "u", max_tokens=1000)
            assert create.await_count == 1
            finish.set()
            assert await pending == "OK"
            assert await model.complete("s", "u", max_tokens=1000) == "OK"

    asyncio.run(run())
    totals = meter.summary()
    assert totals["calls"] == 2 and totals["cost"] == pytest.approx(0.000016024)
    assert not totals["estimated"]


@pytest.mark.parametrize("failure", [asyncio.CancelledError(), TimeoutError(), None])
def test_unknown_outcome_keeps_estimate_and_blocks_overspending(tmp_path, sdk, failure):
    create, _ = sdk
    prefs = Preferences(dailyBudget=0.0015, inputPrice=0.001, outputPrice=1)
    meter = Usage(tmp_path)
    with meter.track(prefs):
        model = client(prefs)
        if failure is None:
            create.return_value = SimpleNamespace(choices=[], usage=None)
            assert asyncio.run(model.complete("s", "u", max_tokens=1000)) == ""
        else:
            create.side_effect = failure
            with pytest.raises(type(failure)):
                asyncio.run(model.complete("s", "u", max_tokens=1000))
        with pytest.raises(UsageLimit):
            asyncio.run(model.complete("s", "u", max_tokens=1000))
    totals = Usage(tmp_path).summary()
    assert totals["estimated"] and totals["calls"] == 1 and totals["output"] == 1000
    assert totals["cost"] >= 0.001


def test_compatibility_retries_also_require_quota(tmp_path, sdk):
    create, _ = sdk
    response = httpx.Response(400, request=httpx.Request("POST", "https://example.org/"))
    create.side_effect = [APIStatusError("unsupported parameter temperature", response=response, body={}), answer()]
    meter, prefs = Usage(tmp_path), Preferences(dailyCalls=1)
    with meter.track(prefs), pytest.raises(UsageLimit, match="次数"):
        asyncio.run(client(prefs).complete("s", "u"))
    assert create.await_count == 1 and meter.summary()["calls"] == 1


def test_partial_usage_keeps_only_missing_tokens_estimated(tmp_path, sdk):
    create, _ = sdk
    create.return_value = answer(13, None)
    meter, prefs = Usage(tmp_path), Preferences(inputPrice=2, outputPrice=3)
    with meter.track(prefs):
        assert asyncio.run(client(prefs).complete("s", "u", max_tokens=100)) == "OK"
    totals = meter.summary()
    assert totals["estimated"] and (totals["input"], totals["output"]) == (13, 100)
    assert totals["cost"] == pytest.approx(0.000326)


def test_two_windows_share_one_atomic_call_limit(tmp_path):
    prefs = Preferences(dailyCalls=2)

    def reserve(_):
        try:
            Usage(tmp_path)._reserve(prefs, {"max_tokens": 1})(answer().usage)
            return True
        except UsageLimit:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(reserve, range(8))) == 2
    totals = Usage(tmp_path).summary()
    assert totals["calls"] == 2 and totals["output"] == 16 and not totals["estimated"]


def test_midnight_accounts_on_the_original_day_at_original_prices(tmp_path, monkeypatch):
    day = "2026-12-29"
    monkeypatch.setattr("desktop.usage._today", lambda: day)
    prefs = Preferences(dailyCalls=1, inputPrice=2, outputPrice=3)
    meter = Usage(tmp_path)
    settle = meter._reserve(prefs, {"max_completion_tokens": 50})
    day = "2026-12-30"
    prefs.inputPrice = 200
    assert meter.summary()["calls"] == 0
    settle(answer(10, 1).usage)
    meter._reserve(prefs, {"max_tokens": 50})(answer(1, 1).usage)
    assert meter.summary()["cost"] == 0.000203
    day = "2026-12-29"
    assert meter.summary()["cost"] == 0.000023


def test_invalid_accounting_fails_closed_before_http(tmp_path, sdk):
    create, _ = sdk
    meter = Usage(tmp_path)
    prefs = Preferences()
    meter.path.write_bytes(b"broken")
    with meter.track(prefs), pytest.raises(UsageLimit, match="用量"):
        asyncio.run(client(prefs).complete("s", "u"))
    create.assert_not_awaited()

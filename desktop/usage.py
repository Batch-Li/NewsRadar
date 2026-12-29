"""Transactional desktop model usage totals. No titles, endpoints or credentials are stored."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path

from desktop.preferences import Notice, Preferences
from src.ai.client import chat_request_meter
from src.ai.errors import AIProviderUnavailableError


class UsageLimit(Notice, AIProviderUnavailableError):
    """Stop analysis retries and forward a safe, actionable message to the reader."""


def _today() -> str:
    return date.today().isoformat()


def _count(value, fallback: int) -> int:
    return value if type(value) is int and 0 <= value < 2**63 else fallback


class Usage:
    def __init__(self, directory: Path):
        self.path = directory / "usage.sqlite3"

    @contextmanager
    def track(self, prefs: Preferences):
        """Meter only calls made in this desktop task and its async children."""
        token = chat_request_meter.set(partial(self._reserve, prefs))
        try:
            yield
        finally:
            chat_request_meter.reset(token)

    @contextmanager
    def _totals(self, day: str, *, write: bool):
        # An immediate transaction makes the check and reservation atomic across
        # multiple windows and the scheduler. Never hold it while awaiting HTTP.
        try:
            with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, calls INTEGER NOT NULL, "
                    "input INTEGER NOT NULL, output INTEGER NOT NULL, cost TEXT NOT NULL, estimates INTEGER NOT NULL)"
                )
                db.row_factory = sqlite3.Row
                entry = db.execute("SELECT * FROM usage WHERE day=?", (day,)).fetchone()
                row = dict(entry) if entry else dict(day=day, calls=0, input=0, output=0, cost="0", estimates=0)
                row["cost"] = Decimal(row["cost"])
                if not row["cost"].is_finite() or row["cost"] < 0 or any(
                    _count(row[name], -1) < 0 for name in ("calls", "input", "output", "estimates")
                ):
                    raise ValueError
                yield row
                if write:
                    db.execute(
                        "INSERT OR REPLACE INTO usage(day, calls, input, output, cost, estimates) "
                        "VALUES(:day, :calls, :input, :output, :cost, :estimates)",
                        {**row, "cost": str(row["cost"])},
                    )
        except (sqlite3.Error, ArithmeticError, ValueError, TypeError) as exc:
            raise UsageLimit("无法核对今日用量，已暂停模型请求。") from exc

    def summary(self) -> dict:
        day = _today()
        with self._totals(day, write=False) as row:
            return {
                "date": day, "calls": row["calls"], "input": row["input"], "output": row["output"],
                "cost": float(row["cost"]), "estimated": bool(row["estimates"]),
            }

    def _reserve(self, prefs: Preferences, request: dict):
        day = _today()
        price_in, price_out, budget = map(Decimal, map(str, (prefs.inputPrice, prefs.outputPrice, prefs.dailyBudget)))
        if budget and not (price_in and price_out):
            raise UsageLimit("请先填写输入和输出 Token 的价格。")

        def cost(incoming: int, outgoing: int) -> Decimal:
            return (price_in * incoming + price_out * outgoing) / 1_000_000

        # The serialized request provides a conservative estimate for byte-based
        # tokenizers. Include room for chat framing and reserve the full output cap.
        body = {**request, **(request.get("extra_body") or {})}
        prompt = len(json.dumps(body, ensure_ascii=False).encode("utf-8")) + 64
        output = _count(body.get("max_completion_tokens", body.get("max_tokens")), 0)
        output *= _count(body.get("n", 1), 0)
        if not output:
            raise UsageLimit("请先设置模型的最大输出长度。")
        reserve = cost(prompt, output)
        with self._totals(day, write=True) as row:
            if prefs.dailyCalls and row["calls"] >= prefs.dailyCalls:
                raise UsageLimit("已达今日模型调用次数上限。")
            if budget and row["cost"] + reserve > budget:
                raise UsageLimit("今日剩余预算不足以发起本次模型请求。")
            row["calls"] += 1
            row["input"] += prompt
            row["output"] += output
            row["cost"] += reserve
            row["estimates"] += 1

        # If the process exits, the request fails, or no usage is returned,
        # the reservation remains visible as an estimate. Settle on the original
        # date and prices even if the request spans midnight or a model change.
        def settle(usage) -> None:
            incoming = _count(getattr(usage, "prompt_tokens", None), -1)
            outgoing = _count(getattr(usage, "completion_tokens", None), -1)
            if incoming < 0 and outgoing < 0:
                return
            complete = incoming >= 0 and outgoing >= 0
            incoming = prompt if incoming < 0 else incoming
            outgoing = output if outgoing < 0 else outgoing
            with self._totals(day, write=True) as row:
                if row["estimates"] < 1 or row["input"] < prompt or row["output"] < output:
                    raise UsageLimit("用量记录不完整，请检查本地数据。")
                row["input"] += incoming - prompt
                row["output"] += outgoing - output
                row["cost"] += cost(incoming, outgoing) - reserve
                if complete:
                    row["estimates"] -= 1

        return settle

"""Shared response decoding and lifecycle management for AI batches."""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable, Sequence
from typing import TypeVar

from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn
from tenacity import (
    retry, retry_if_exception_type, retry_if_not_exception_type, stop_after_attempt,
    wait_exponential,
)

from .errors import AIProviderUnavailableError


T = TypeVar("T")
retry_ai_call = retry(
    retry=retry_if_exception_type(Exception) & retry_if_not_exception_type(AIProviderUnavailableError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(min=2, max=8),
    reraise=True,
)


async def gather_ai_tasks(coros):
    """Propagate the original exception only after all peers have stopped."""
    pending = []
    try:
        for coro in coros:
            pending.append(asyncio.ensure_future(coro))
        return await asyncio.gather(*pending)
    except BaseException:
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        raise


async def run_ai_batch(
    items: Sequence[T],
    process: Callable[[T], Awaitable[None]],
    *,
    concurrency: int,
    console: Console,
    label: str,
    throttle: float = 0,
) -> list[Exception | None]:
    """Give each worker one item at a time, retaining errors in input order."""
    errors: list[Exception | None] = [None] * len(items)
    if not items:
        return errors
    queue = iter(enumerate(items))
    stopped = False
    with Progress(
        SpinnerColumn(), TextColumn("{task.description}"), BarColumn(), MofNCompleteColumn(),
        console=console, transient=True,
    ) as progress:
        task_id = progress.add_task(label, total=len(items))

        async def worker() -> None:
            nonlocal stopped
            while not stopped:
                entry = next(queue, None)
                if entry is None:
                    return
                index, item = entry
                try:
                    await process(item)
                except AIProviderUnavailableError:
                    stopped = True
                    raise
                except Exception as exc:
                    errors[index] = exc
                finally:
                    progress.advance(task_id)
                if throttle and index + 1 < len(items):
                    await asyncio.sleep(throttle)

        await gather_ai_tasks(worker() for _ in range(min(concurrency, len(items))))
    return errors


_decoder = json.JSONDecoder()
_fence = re.compile(r"```[ \t]*(?:json)?\s*(?=[{\[])", re.IGNORECASE)
_end_of_reasoning = re.compile(r"(?m)^[ \t]*</think>")


def _answer_text(text: str) -> str:
    # Some providers omit the opening tag when streaming their reasoning.
    text = text.strip()
    if text.startswith("<think>"):
        while text.startswith("<think>"):
            _, end, remainder = text.partition("</think>")
            if not end:
                return ""
            text = remainder.lstrip()
    elif marker := _end_of_reasoning.search(text):
        text = text[marker.end():].lstrip()
    return text


def parse_json_response(response: str) -> dict | None:
    """Extract an object, giving explicit JSON fences precedence over prose."""
    answer = _answer_text(response)
    try:
        value = _decoder.decode(answer)
    except (ValueError, RecursionError):
        pass
    else:
        return value if isinstance(value, dict) else None

    # raw_decode respects string escaping and gives each candidate its own end.
    for match in _fence.finditer(answer):
        try:
            value, _ = _decoder.raw_decode(answer, match.end())
        except (ValueError, RecursionError):
            continue
        return value if isinstance(value, dict) else None

    for start in re.finditer("{", answer):
        try:
            value, _ = _decoder.raw_decode(answer, start.start())
        except (ValueError, RecursionError):
            continue
        return value
    return None

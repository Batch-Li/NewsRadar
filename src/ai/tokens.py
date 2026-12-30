"""Process-wide usage counters with isolated, mutable snapshots."""

from dataclasses import dataclass, field
from threading import Lock


@dataclass
class ProviderUsage:
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class TokenUsageSnapshot:
    total_input_tokens: int
    total_output_tokens: int
    per_provider: dict[str, ProviderUsage] = field(default_factory=dict)

    @property
    def total_tokens(self) -> int:
        return self.total_input_tokens + self.total_output_tokens


_lock = Lock()
_provider_usage: dict[str, ProviderUsage] = {}


def record_usage(provider: str, input_tokens: int = 0, output_tokens: int = 0) -> None:
    incoming = max(input_tokens, 0)
    outgoing = max(output_tokens, 0)
    if incoming or outgoing:
        with _lock:
            counter = _provider_usage.setdefault(provider, ProviderUsage())
            counter.input_tokens += incoming
            counter.output_tokens += outgoing


def get_usage_snapshot() -> TokenUsageSnapshot:
    with _lock:
        totals = TokenUsageSnapshot(0, 0)
        for name, usage in _provider_usage.items():
            totals.per_provider[name] = ProviderUsage(usage.input_tokens, usage.output_tokens)
            totals.total_input_tokens += usage.input_tokens
            totals.total_output_tokens += usage.output_tokens
        return totals


def reset_usage() -> None:
    with _lock:
        _provider_usage.clear()

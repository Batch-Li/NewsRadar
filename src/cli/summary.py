"""End-of-run report for the terminal."""

from __future__ import annotations

from time import monotonic
from typing import TYPE_CHECKING

from rich.console import Console
from rich.table import Table
from rich.text import Text

from ..ai.tokens import get_usage_snapshot

if TYPE_CHECKING:
    from ..scrapers.collector import FetchReport
    from ..services.publisher import PublishedDigest


def _usage(inputs: int, outputs: int) -> str:
    return f"{inputs + outputs:,} (in: {inputs:,}, out: {outputs:,})"


class RunSummary:
    """Accumulate stage outcomes independently from the live progress display."""

    def __init__(self, console: Console, icons: dict[str, str]):
        self.console = console
        self.icons = icons
        self.started = monotonic()
        self.has_warnings = False
        self.rows = Table.grid(padding=(0, 2))
        self.rows.add_column(style="bold", no_wrap=True)
        self.rows.add_column()

    def add(self, stage: str, detail: str, *, warning: bool = False) -> None:
        self.has_warnings |= warning
        self.rows.add_row(Text(stage), Text(detail, style="yellow" if warning else ""))

    def collection(self, report: FetchReport, merged_count: int) -> None:
        errors = report.sources_with_errors
        if report.status == "not_attempted":
            self.add("Collection", "No active sources", warning=True)
        elif not errors and not report.total_fetched:
            self.add("Collection", "No new content found")
        else:
            counts = f"{report.total_fetched} fetched, {merged_count} after merging"
            if errors:
                counts += f"; errors: {', '.join(errors)}"
            self.add("Collection", counts, warning=bool(errors))

    def batch(self, stage: str, succeeded: int, total: int) -> None:
        if total:
            missing = total - succeeded
            self.add(stage, f"{succeeded} succeeded, {missing} failed", warning=missing > 0)
        else:
            self.add(stage, "Skipped")

    def publication(self, digests: list[PublishedDigest]) -> None:
        if not digests:
            self.add("Publication", "No output languages configured", warning=True)
            return

        saved = ", ".join(d.language.upper() for d in digests)
        failed = ", ".join(d.language.upper() for d in digests if d.pages_saved is False)
        archive = f"Saved locally: {saved}"
        if failed:
            archive += f"; Pages copy failed: {failed}"
        self.add("Publication", archive, warning=bool(failed))

        for digest in digests:
            counts = digest.deliveries
            if not counts:
                continue
            deliveries = []
            for name, count in counts.items():
                result = f"{count.sent}/{count.expected}" if count.expected else "skipped"
                deliveries.append(f"{name} {result}")
            self.add(
                f"Delivery {digest.language.upper()}",
                ", ".join(deliveries),
                warning=any(count.sent < count.expected for count in counts.values()),
            )

    def finish(self, error: Exception | None = None) -> None:
        if error is not None:
            status, message, color = "error", "failed", "red"
            self.add("Error", str(error), warning=True)
        elif self.has_warnings:
            status, message, color = "warning", "completed with warnings", "yellow"
        else:
            status, message, color = "success", "completed successfully", "green"

        self._add_tokens()
        elapsed = monotonic() - self.started
        self.console.print(
            Text(f"\n{self.icons[status]} NewsRadar {message} ({elapsed:.1f}s)", style=f"bold {color}")
        )
        self.console.print(self.rows)

    def _add_tokens(self) -> None:
        usage = get_usage_snapshot()
        if not usage.total_tokens:
            return
        total = _usage(usage.total_input_tokens, usage.total_output_tokens)
        providers = usage.per_provider
        if len(providers) == 1:
            self.add("Tokens", f"{total} via {next(iter(providers))}")
            return
        self.add("Tokens", total)
        for name, counts in sorted(providers.items()):
            self.add(f"  {name}", _usage(counts.input_tokens, counts.output_tokens))

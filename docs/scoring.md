# Scoring System

A score estimates an article's value to the reader described by its [profile](profiles.md). Platform rank, likes and comment counts can supply evidence. The model also considers the text and the profile's criteria. A highly ranked post can fall below the editorial threshold.

## Pipeline

| Stage | What changes | What to inspect |
| --- | --- | --- |
| Collection | Sources apply their own time, popularity and count limits. Compatible items pointing to the same article can merge. | Fetch report, URL and comments |
| Classification | A fixed source route or the classifier selects one profile. | `processing.classification` |
| Analysis | The model returns a reason, summary, tags and a score when available. | `processing.analysis` |
| Selection | Thresholds, topic merging, discussion updates and quotas reduce the candidate set. | `filtered` items and counts |
| Enrichment | Selected articles gain sections and references per output language. | `processing.artifacts` |

A numeric score ranges from 0 to 10. An absent score carries no numeric judgment. Read the reason alongside it. Classification confidence, when present, concerns the profile choice and ranges from 0 to 1.

## Profile Rubrics

Each profile has an `analysis.md` rubric. For example, a benchmark may be relevant to [technology news](../profiles/tech-news/analysis.md) for the capability it introduces and to [technical writing](../profiles/tech-blog/analysis.md) for the reproducibility of its method. Use separate thresholds for these audiences. For a chart briefing, consult [social trends](../profiles/social-trends/analysis.md).

When a result looks surprising, check the selected profile, the available text and `content.analysis_max_chars`. A short RSS teaser may conceal the evidence the rubric needs. Compare a handful of borderline examples before adjusting a cutoff.

## Filtering

1. A scored article qualifies when its score meets or exceeds the resolved profile's `threshold`. A missing or `null` threshold bypasses the numeric filter. A run-level override takes precedence.
2. Topic merging operates within a profile when enabled. The highest-scoring representative keeps supporting information from the group, including distinct comments.
3. If X reply expansion adds material, the affected items can be analyzed again. Selection checks eligibility after this update.
4. The digest applies group limits in score order, then `digest.max_items`. Unused capacity in one group does not increase another group's cap.

For example, suppose three independent stories score 9, 8 and 7. A threshold of 7 admits all three. If the first two share a group limited to one, the 9 and 7 remain. A global cap of one then keeps only the 9. Lowering the threshold would have no effect on this result.

In [MCP](../src/mcp/README.md), compare the fetch count before URL merging, the number scored, the number above threshold and the final selection. This locates losses caused by source failures, merges or quotas before you change the rubric.

## Enrichment And Output

Enrichment runs on selected items. It uses the profile's longer text budget and any permitted search tools to build sections. Sections can cite sources and summarize discussion separately from article claims. Language and display order come from `ai.languages` and `digest.profile_order`. Use `ai.analysis_concurrency` and `ai.enrichment_concurrency` to tune throughput independently. See [configuration](configuration.md#ai-concurrency).

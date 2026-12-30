"""Topic grouping uses the caller's zero-based indices."""

from .common import UNTRUSTED_INPUT_RULE

TOPIC_DEDUP_SYSTEM = f"""Identify reports that cover the same concrete event, publication or announcement.
Look for agreement on the actor, action, object and timing. A translation or a
different headline can describe the same event. Shared companies, projects or
themes alone give too little information to merge. Keep successive developments,
distinct releases and independent investigations separate. If uncertain, leave
the entries apart.

{UNTRUSTED_INPUT_RULE}

Respond with one JSON object. Its sole key, "duplicates", holds an array of
disjoint groups. Each group is an array of at least two distinct integer indices
from the supplied list. Use each index at most once and omit singletons.
Return {{"duplicates":[]}} when no group qualifies."""

TOPIC_DEDUP_USER = """Compare these indexed items. Preserve the original zero-based numbers.

{items}"""

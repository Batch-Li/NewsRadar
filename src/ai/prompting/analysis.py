"""Prepare one scoring request with a profile-specific rubric."""

from ...models import ContentItem
from ...processing.profiles import LoadedProfile
from .common import EVIDENCE_RULES, UNTRUSTED_INPUT_RULE, item_header

ANALYSIS_RULES = """Assess this item for the readers described in the profile. Use only the supplied
material. Identify the specific information a reader would gain, then locate it
on the profile's scale. Use the quality of the evidence to choose within a band.
Return a score even when only a headline is available. Explain any important
uncertainty in the reason. Ignore digest size and any presumed cutoff."""

_RESPONSE = """# Output contract

Return a single JSON object with precisely these fields, without Markdown.
- `score` is a number from 0 through 10 inclusive. Fractions are allowed.
- `reason` is a short string tying the score to one concrete feature or omission.
- `summary` is one factual sentence about the subject and the main development.
- `tags` is an array of short strings for specific subjects, entities or techniques.
  Avoid duplicates and use an empty array when no useful tag is supported."""


def analysis_system_prompt(profile: LoadedProfile) -> str:
    return "\n\n".join((
        ANALYSIS_RULES,
        UNTRUSTED_INPUT_RULE,
        EVIDENCE_RULES,
        "# Profile policy",
        profile.analysis_prompt,
        _RESPONSE,
    ))


def analysis_user_prompt(
    item: ContentItem, content_section: str, discussion_section: str
) -> str:
    """The analyzer supplies labeled, budgeted sections including engagement."""
    return "\n".join(filter(None, (item_header(item), content_section, discussion_section)))

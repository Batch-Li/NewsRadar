"""Choose the editorial profile and manage the lifetime of derived item data."""

import logging

from pydantic import BaseModel, Field, ValidationError

from ..models import ClassificationResult, ContentItem, ProcessingResult
from ..processing.profiles import LoadedProfile, ProfileRegistry
from .client import AIClient
from .errors import AIProviderUnavailableError
from .prompting.classification import classification_system_prompt, classification_user_prompt
from .utils import parse_json_response

logger = logging.getLogger(__name__)


class ClassificationResponse(BaseModel):
    profile: str
    confidence: float = Field(ge=0, le=1)
    reason: str


class ContentClassifier:
    def __init__(self, client: AIClient, profiles: ProfileRegistry):
        self.client = client
        self.profiles = profiles

    async def resolve(self, item: ContentItem) -> LoadedProfile:
        route = item.profile
        candidates = self.profiles.candidate_ids(route) if isinstance(route, list) else None
        explicit = route.strip() if isinstance(route, str) else ""
        previous = item.processing
        cached = previous.classification if previous is not None else None

        if explicit and explicit != "auto":
            profile = self.profiles.get(explicit)
            override = ClassificationResult(profile=profile.id, method="source_override")
            if cached is None or cached.profile != profile.id:
                item.processing = ProcessingResult(classification=override)
            elif cached.method == "source_override":
                previous.classification = override
            return profile

        if cached and cached.method == "ai_match":
            if candidates is None or cached.profile in candidates:
                return self.profiles.get(cached.profile)

        try:
            answer = await self._classify(item, candidates)
        except AIProviderUnavailableError:
            raise
        except Exception as exc:
            fallback = self.profiles.default_profile
            if candidates is not None and fallback not in candidates:
                fallback = candidates[0]
            logger.warning("Classification failed for %s, selecting %s (%s)",
                           item.id, fallback, type(exc).__name__)
            answer = ClassificationResponse(
                profile=fallback,
                confidence=0,
                reason=f"Classification failed. Used fallback profile {fallback} ({exc}).",
            )

        profile = self.profiles.get(answer.profile)
        item.processing = ProcessingResult(
            classification=ClassificationResult(method="ai_match", **answer.model_dump())
        )
        return profile

    async def _classify(
        self, item: ContentItem, candidate_ids: tuple[str, ...] | None = None
    ) -> ClassificationResponse:
        raw = await self.client.complete(
            system=classification_system_prompt(),
            user=classification_user_prompt(item, self.profiles, candidate_ids),
        )
        payload = parse_json_response(raw)
        if payload is None:
            raise ValueError("classifier did not return an object")
        try:
            choice = ClassificationResponse.model_validate(payload)
        except ValidationError as exc:
            raise ValueError("invalid classifier response") from exc
        allowed = self.profiles.ids if candidate_ids is None else candidate_ids
        if choice.profile not in allowed:
            raise ValueError(
                f"classifier selected profile outside the allowed catalog: {choice.profile}"
            )
        return choice

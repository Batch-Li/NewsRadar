"""Load editorial contracts and resolve their references in a runtime config."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from ..models import Config, DigestConfig


BUILTIN_PROFILES_DIR = Path(__file__).resolve().parents[1] / "_builtin_profiles"
_Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
_CharLimit = Annotated[int, Field(ge=500, le=100_000)]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileContent(_Contract):
    analysis_max_chars: _CharLimit = 1000
    enrichment_max_chars: _CharLimit = 8000
    sampling: Literal["prefix", "head-middle-tail"] = "prefix"


class ProfileBlock(_Contract):
    id: _Identifier
    type: Literal["section"] = "section"
    tools: list[str] = Field(default_factory=list)
    optional: bool = False
    primary: bool = False


class ProfileEnrichment(_Contract):
    prompt: str
    blocks: list[ProfileBlock] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_block_ids(self) -> "ProfileEnrichment":
        if len({block.id for block in self.blocks}) < len(self.blocks):
            raise ValueError("enrichment block IDs must be unique")
        primary = [block for block in self.blocks if block.primary]
        if len(primary) > 1:
            raise ValueError("enrichment may define at most one primary block")
        if any(block.optional for block in primary):
            raise ValueError("the primary enrichment block must be required")
        return self


class ProfileDefinition(_Contract):
    id: _Identifier
    name: str
    display_names: dict[str, str] = Field(default_factory=dict)
    match: str
    analysis: str
    content: ProfileContent = Field(default_factory=ProfileContent)
    enrichment: ProfileEnrichment


@dataclass(frozen=True)
class LoadedProfile:
    definition: ProfileDefinition
    match_prompt: str
    analysis_prompt: str
    enrichment_prompt: str

    @property
    def id(self) -> str:
        return self.definition.id


class ProfileRegistry:
    """Keep profile discovery order for both AI routing and digest headings."""

    def __init__(self, profiles: dict[str, LoadedProfile], default_profile: str):
        self._profiles = dict(profiles)
        self.default_profile = default_profile

    @classmethod
    def from_config(cls, config: "Config", *, base_dir: Path | None = None) -> "ProfileRegistry":
        settings = config.processing
        registry = cls.load(Path(settings.profiles_dir), settings.default_profile, base_dir=base_dir)
        registry.validate_config(config)
        return registry

    @classmethod
    def load(
        cls,
        profiles_dir: Path,
        default_profile: str,
        *,
        base_dir: Optional[Path] = None,
    ) -> "ProfileRegistry":
        directory = ((base_dir or Path.cwd()) / profiles_dir).resolve()
        if profiles_dir == Path("profiles") and not directory.is_dir():
            # The wheel bundles these under src/, while a source checkout
            # keeps the same directory beside src/.
            bundled = BUILTIN_PROFILES_DIR.resolve()
            directory = bundled if bundled.is_dir() else Path(__file__).resolve().parents[2] / "profiles"

        catalog: dict[str, LoadedProfile] = {}
        for manifest in sorted(directory.glob("*/profile.json")):
            definition = ProfileDefinition.model_validate_json(manifest.read_bytes())
            if definition.id in catalog:
                raise ValueError(f"Duplicate profile ID: {definition.id}")
            prompts = (
                definition.match,
                definition.analysis,
                definition.enrichment.prompt,
            )
            catalog[definition.id] = LoadedProfile(
                definition, *(cls._read_prompt(manifest.parent, name) for name in prompts)
            )
        if not catalog:
            raise ValueError(f"No profiles found under {directory}")
        if default_profile not in catalog:
            raise ValueError(f"Default profile does not exist: {default_profile}")
        return cls(catalog, default_profile)

    @staticmethod
    def _read_prompt(profile_dir: Path, relative_path: str) -> str:
        root = profile_dir.resolve()
        file = (root / relative_path).resolve()
        if not file.is_relative_to(root):
            raise ValueError(f"Prompt path escapes profile directory: {relative_path}")
        return file.read_text(encoding="utf-8").strip()

    def get(self, profile_id: str) -> LoadedProfile:
        if profile_id not in self._profiles:
            raise ValueError(f"Unknown processing profile: {profile_id}")
        return self._profiles[profile_id]

    def validate_config(self, config: "Config") -> None:
        self.validate_source_references(config.sources.model_dump())
        for profile_id in config.processing.profile_settings:
            self.get(profile_id)
        self.validate_digest_references(config.digest)

    def candidate_ids(self, requested: list[str]) -> tuple[str, ...]:
        if not requested:
            raise ValueError("profile candidate list cannot be empty")
        if any(not isinstance(value, str) or not value.strip() for value in requested):
            raise ValueError("profile candidates must be non-empty strings")
        candidates = tuple(value.strip() for value in requested)
        if "auto" in candidates:
            raise ValueError("profile candidate list cannot contain 'auto'")
        if len(set(candidates)) != len(candidates):
            raise ValueError("profile candidates must be unique")
        for candidate in candidates:
            self.get(candidate)
        return candidates

    def validate_source_references(self, value: object) -> None:
        """Check overrides at every level, including nested feed and account lists."""
        if isinstance(value, list):
            for child in value:
                self.validate_source_references(child)
        elif isinstance(value, dict):
            route = value.get("profile")
            if isinstance(route, list):
                self.candidate_ids(route)
            elif isinstance(route, str) and route.strip() not in ("auto", ""):
                self.get(route.strip())
            for child in value.values():
                if isinstance(child, (dict, list)):
                    self.validate_source_references(child)

    def validate_digest_references(self, digest: "DigestConfig") -> None:
        unknown = set(digest.profile_order) - self.ids
        if unknown:
            raise ValueError(
                f"digest.profile_order contains unknown profiles ({', '.join(sorted(unknown))})"
            )
        if digest.group_by == "profile":
            referenced = {
                profile for group in digest.category_groups.values() for profile in group.categories
            }
            missing = referenced - self.ids
            if missing:
                raise ValueError(
                    'digest.category_groups contains unknown profiles for group_by "profile" '
                    f"({', '.join(sorted(missing))})"
                )

    def digest_order(self, digest: "DigestConfig") -> list[str]:
        if not digest.profile_order:
            return []
        return list(dict.fromkeys([*digest.profile_order, *self._profiles]))

    @property
    def ids(self) -> set[str]:
        return set(self._profiles)

    @property
    def profiles(self) -> tuple[LoadedProfile, ...]:
        return tuple(self._profiles.values())

    @property
    def names(self) -> dict[str, dict[str, str]]:
        return {
            profile.id: {"default": profile.definition.name, **profile.definition.display_names}
            for profile in self.profiles
        }

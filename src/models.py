"""Public data contracts for news items, processing results and application settings."""

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, Any, Literal, NamedTuple, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


ProfileRoute = str | list[str] | None


def profile_route_key(profile: ProfileRoute) -> str | tuple[str, ...]:
    """Keep explicit profile sequences ordered and distinct from single routes."""
    if isinstance(profile, list):
        return tuple(map(str.strip, profile))
    return (profile or "").strip() or "auto"


class SourceType(str, Enum):
    WEIBO = "weibo"
    ZHIHU = "zhihu"
    BILIBILI = "bilibili"
    DOUYIN = "douyin"
    BAIDU = "baidu"
    TOUTIAO = "toutiao"
    GITHUB = "github"
    HACKERNEWS = "hackernews"
    RSS = "rss"
    REDDIT = "reddit"
    TELEGRAM = "telegram"
    TWITTER = "twitter"
    BLUESKY = "bluesky"
    MASTODON = "mastodon"
    OPENBB = "openbb"
    OSSINSIGHT = "ossinsight"
    GDELT = "gdelt"
    GOOGLE_NEWS = "google_news"


class SourceDefinition(NamedTuple):
    config_field: str
    config_is_list: bool = False
    item_fields: tuple[str, ...] = ()


# Historical IDs remain valid in stored items even after collection stops.
RETIRED_SOURCE_TYPES = frozenset({SourceType.OSSINSIGHT.value})
_NESTED_TARGETS = {
    SourceType.REDDIT: ("subreddits", "users"),
    SourceType.TELEGRAM: ("channels",),
    SourceType.TWITTER: ("users", "keywords"),
    SourceType.BLUESKY: ("users", "keywords"),
    SourceType.MASTODON: ("accounts", "hashtags"),
    SourceType.OPENBB: ("watchlists",),
}
SOURCE_REGISTRY = {
    source.value: SourceDefinition(
        config_field=source.value,
        config_is_list=source in (SourceType.GITHUB, SourceType.RSS),
        item_fields=_NESTED_TARGETS.get(source, ()),
    )
    for source in SourceType
    if source.value not in RETIRED_SOURCE_TYPES
}


class ClassificationResult(BaseModel):
    profile: str
    method: Literal["source_override", "ai_match"]
    confidence: float | None = Field(default=None, ge=0, le=1)
    reason: str | None = None


class ContentAnalysis(BaseModel):
    score: float | None = Field(default=None, ge=0, le=10, allow_inf_nan=False)
    reason: str
    summary: str
    tags: list[str] = Field(default_factory=list)


class ArtifactSource(BaseModel):
    id: str
    title: str
    url: str


class ContentBlock(BaseModel):
    id: str
    type: Literal["section"] = "section"
    title: str
    content: str
    source_refs: list[str] = Field(default_factory=list)
    primary: bool = False


class ContentArtifact(BaseModel):
    language: str
    title: str
    blocks: list[ContentBlock] = Field(default_factory=list)
    sources: list[ArtifactSource] = Field(default_factory=list)


class ProcessingResult(BaseModel):
    classification: ClassificationResult
    analysis: ContentAnalysis | None = None
    artifacts: dict[str, ContentArtifact] = Field(default_factory=dict)


class Comment(_ClosedModel):
    text: str
    author: str | None = None
    score: int | None = None
    replies: int | None = None
    source_type: SourceType | None = None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ContentItem(_ClosedModel):
    id: str
    source_type: SourceType
    title: str
    url: HttpUrl
    content: str | None = None
    comments: list[Comment] = Field(default_factory=list)
    author: str | None = None
    published_at: datetime
    fetched_at: datetime = Field(default_factory=_utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)
    profile: ProfileRoute = None
    processing: ProcessingResult | None = None


class AIProvider(str, Enum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    OPENAI_CHATGPT = "openai-chatgpt"
    AZURE = "azure"
    ALI = "ali"
    GEMINI = "gemini"
    DOUBAO = "doubao"
    MINIMAX = "minimax"
    DEEPSEEK = "deepseek"
    ATLASCLOUD = "atlascloud"
    OLLAMA = "ollama"
    LITELLM = "litellm"


def _provider_options(
    model: str, key: str, url: str | None = None, **extra: str
) -> dict[str, str | None]:
    return dict(model=model, api_key_env=key, base_url=url, **extra)


AI_PROVIDER_DEFAULTS = {
    AIProvider.ANTHROPIC: _provider_options("claude-sonnet-5-5", "ANTHROPIC_API_KEY"),
    AIProvider.OPENAI: _provider_options("gpt-5.6-sol", "OPENAI_API_KEY"),
    AIProvider.OPENAI_CHATGPT: _provider_options("", ""),
    AIProvider.AZURE: _provider_options(
        "gpt-4",
        "AZURE_OPENAI_API_KEY",
        azure_endpoint_env="AZURE_OPENAI_ENDPOINT",
        api_version="2024-10-21",
    ),
    AIProvider.ALI: _provider_options(
        "qwen-plus", "DASHSCOPE_API_KEY", "https://dashscope.aliyuncs.com/compatible-mode/v1"
    ),
    AIProvider.GEMINI: _provider_options("gemini-3.6-flash", "GOOGLE_API_KEY"),
    AIProvider.DOUBAO: _provider_options(
        "doubao-pro-32k", "DOUBAO_API_KEY", "https://ark.cn-beijing.volces.com/api/v3"
    ),
    AIProvider.MINIMAX: _provider_options(
        "MiniMax-M3.1-Flash", "MINIMAX_API_KEY", "https://api.minimax.io/v1"
    ),
    AIProvider.DEEPSEEK: _provider_options(
        "deepseek-chat", "DEEPSEEK_API_KEY", "https://api.deepseek.com"
    ),
    AIProvider.ATLASCLOUD: _provider_options(
        "deepseek-ai/deepseek-v4-flash", "ATLASCLOUD_API_KEY", "https://api.atlascloud.ai/v1"
    ),
    AIProvider.OLLAMA: _provider_options("llama3.1", "", "http://localhost:11434/v1"),
    AIProvider.LITELLM: _provider_options("openai/gpt-4.1-mini", "LITELLM_API_KEY"),
}


class AIModelConfig(_ClosedModel):
    """Credentials and request parameters scoped to one model."""

    provider: AIProvider
    model: str
    base_url: str | None = None
    api_key_env: str
    chatgpt_account: str | None = None
    extra_body: dict[str, Any] | None = None
    azure_endpoint_env: str | None = None
    api_version: str | None = None

    @model_validator(mode="before")
    @classmethod
    def default_chatgpt_credentials(cls, value: Any) -> Any:
        if isinstance(value, dict) and value.get("provider") == AIProvider.OPENAI_CHATGPT:
            return {"api_key_env": "", **value}
        return value

    @model_validator(mode="after")
    def validate_chatgpt_settings(self) -> Self:
        if self.provider == AIProvider.OPENAI_CHATGPT:
            if not self.model.strip():
                raise ValueError("Choose a ChatGPT model using newsradar-chatgpt models")
            if self.base_url and self.base_url.rstrip("/") != "https://api.openai.com/v1":
                raise ValueError(
                    "openai-chatgpt uses https://api.openai.com/v1; custom base_url is not supported"
                )
            if self.extra_body:
                raise ValueError("ai.extra_body is not supported for openai-chatgpt preview requests")
            if self.api_key_env:
                raise ValueError("openai-chatgpt uses OAuth; leave api_key_env empty")
        return self


_LANGUAGE_CODE = re.compile(r"[A-Za-z]{2,8}(?:[-_][0-9A-Za-z]{1,8})*")


class AISettings(BaseModel):
    """Settings shared by all clients used for one run."""

    temperature: float = 0.3
    max_tokens: int = 4096
    throttle_sec: float = 0.0
    analysis_concurrency: int = 1
    enrichment_concurrency: int = 1
    languages: list[str] = Field(default_factory=lambda: ["en"])

    @field_validator("languages")
    @classmethod
    def validate_languages(cls, languages: list[str]) -> list[str]:
        codes = set()
        for language in languages:
            if not _LANGUAGE_CODE.fullmatch(language):
                raise ValueError(f"invalid language code: {language!r}")
            codes.add(language.lower().replace("_", "-"))
        if len(codes) < len(languages):
            raise ValueError("output languages must be unique")
        return languages


class AIConfig(AISettings, AIModelConfig):
    model_config = ConfigDict(extra="ignore")
    provider_chain: str | None = None

    @model_validator(mode="after")
    def validate_chatgpt_chain(self) -> Self:
        if self.provider != AIProvider.OPENAI_CHATGPT and self.provider_chain:
            members = map(str.strip, self.provider_chain.split(","))
            if AIProvider.OPENAI_CHATGPT.value in members:
                raise ValueError(
                    "ChatGPT in provider_chain requires ai.provider=openai-chatgpt "
                    "and its account-specific model"
                )
        return self


class AIModelList(AISettings):
    model_config = ConfigDict(extra="forbid")
    models: list[AIModelConfig] = Field(min_length=1)

    @field_validator("models")
    @classmethod
    def validate_models(cls, models: list[AIModelConfig]) -> list[AIModelConfig]:
        if not all(entry.model.strip() for entry in models):
            raise ValueError("Each ai.models entry needs a non-empty model name")
        return models

    def client_configs(self) -> list[AIConfig]:
        shared = self.model_dump(exclude={"models"})
        return [AIConfig.model_validate(entry.model_dump() | shared) for entry in self.models]


def configured_models(ai: AIConfig | AIModelList) -> list[AIModelConfig]:
    return ai.models if isinstance(ai, AIModelList) else [ai]


class ExtractorType(str, Enum):
    TRAFILATURA = "trafilatura"
    FIRECRAWL = "firecrawl"
    OUTCRAWL = "outcrawl"
    SPECSTREAM = "specstream"


class TrafilaturaExtractorConfig(BaseModel):
    type: Literal[ExtractorType.TRAFILATURA] = ExtractorType.TRAFILATURA
    favor_precision: bool = False
    favor_recall: bool = False


class FirecrawlExtractorConfig(BaseModel):
    type: Literal[ExtractorType.FIRECRAWL] = ExtractorType.FIRECRAWL
    api_key_env: str = "FIRECRAWL_API_KEY"
    only_main_content: bool = True


class OutcrawlExtractorConfig(BaseModel):
    type: Literal[ExtractorType.OUTCRAWL] = ExtractorType.OUTCRAWL
    api_key_env: str = "OUTCRAWL_API_KEY"
    only_main_content: bool = True


class SpecStreamExtractorConfig(BaseModel):
    type: Literal[ExtractorType.SPECSTREAM] = ExtractorType.SPECSTREAM
    api_key_env: str = "SPECSTREAM_API_KEY"


ExtractorConfig = Annotated[
    TrafilaturaExtractorConfig
    | FirecrawlExtractorConfig
    | OutcrawlExtractorConfig
    | SpecStreamExtractorConfig,
    Field(discriminator="type"),
]


CHART_FETCH_LIMIT = 30
CHART_DIGEST_LIMIT = 6


class TrendConfig(BaseModel):
    enabled: bool = False
    fetch_limit: int = Field(default=10, strict=True, ge=1, le=100)
    fetch_comments: int = Field(default=0, strict=True, ge=0, le=20)
    comment_item_limit: int = Field(default=3, strict=True, ge=1, le=10)
    comment_provider: Literal["public", "opencli"] = "public"
    category: str | None = None
    profile: ProfileRoute = None


class GitHubSourceConfig(BaseModel):
    type: str
    username: str | None = None
    owner: str | None = None
    repo: str | None = None
    since: str | None = None
    language: str | None = None
    spoken_language: str | None = None
    enabled: bool = True
    category: str | None = None
    profile: ProfileRoute = None

    def trending_filters(self) -> tuple[str, str, str]:
        interval, code, spoken = (
            (option or "").strip().lower()
            for option in (self.since, self.language, self.spoken_language)
        )
        period = interval if interval in {"weekly", "monthly"} else "daily"
        return period, code.replace(" ", "-"), spoken


class HackerNewsConfig(BaseModel):
    enabled: bool = True
    front_page: bool = False
    fetch_top_stories: int = Field(default=30, ge=0)
    min_score: int = 100
    category: str | None = None
    profile: ProfileRoute = None


class RSSSourceConfig(BaseModel):
    name: str
    url: HttpUrl
    enabled: bool = True
    category: str | None = None
    content_extractor: str | None = None
    profile: ProfileRoute = None


class RedditSubredditConfig(BaseModel):
    subreddit: str
    enabled: bool = True
    sort: str = "hot"
    time_filter: str = "day"
    fetch_limit: int = 25
    min_score: int = 10
    category: str | None = None
    profile: ProfileRoute = None


class RedditUserConfig(BaseModel):
    username: str
    enabled: bool = True
    sort: str = "new"
    fetch_limit: int = 10
    category: str | None = None
    profile: ProfileRoute = None


class RedditConfig(BaseModel):
    enabled: bool = True
    public_hot: bool = False
    subreddits: list[RedditSubredditConfig] = Field(default_factory=list)
    users: list[RedditUserConfig] = Field(default_factory=list)
    fetch_comments: int = 5


class TelegramChannelConfig(BaseModel):
    channel: str
    enabled: bool = True
    fetch_limit: int = Field(default=20, gt=0)
    category: str | None = None
    profile: ProfileRoute = None


class TelegramConfig(BaseModel):
    enabled: bool = True
    channels: list[TelegramChannelConfig] = Field(default_factory=list)


class TwitterConfig(BaseModel):
    enabled: bool = True
    mode: Literal["apify", "playwright", "trends"] = "apify"
    users: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    fetch_limit: int = 10
    category: str | None = None
    profile: ProfileRoute = None
    fetch_reply_text: bool = False
    max_replies_per_tweet: int = 3
    max_tweets_to_expand: int = 10
    reply_min_likes: int = 0
    apify_token_env: str = "APIFY_TOKEN"
    actor_id: str = "altimis~scweet"
    cookie_dir: str = "data"
    cookie_file_pattern: str = "x_cookies_*.json"


class BlueskyUserConfig(BaseModel):
    handle: str
    enabled: bool = True
    fetch_limit: int = 30
    min_likes: int = 0
    exclude_replies: bool = True
    exclude_reposts: bool = True
    profile: ProfileRoute = None

    @field_validator("handle")
    @classmethod
    def normalize_handle(cls, value: str) -> str:
        return value.strip().lstrip("@")


class BlueskyKeywordConfig(BaseModel):
    query: str
    enabled: bool = True
    fetch_limit: int = 30
    min_likes: int = 0
    lang: str | None = None
    sort: Literal["latest", "top"] = "latest"
    profile: ProfileRoute = None


class BlueskyConfig(BaseModel):
    enabled: bool = False
    api_base: str = "https://public.api.bsky.app"
    users: list[BlueskyUserConfig] = Field(default_factory=list)
    keywords: list[BlueskyKeywordConfig] = Field(default_factory=list)
    profile: ProfileRoute = None


_MASTODON_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_MASTODON_HOST = re.compile(rf"^{_MASTODON_LABEL}(?:\.{_MASTODON_LABEL})*$")


def normalize_mastodon_instance(value: str) -> str:
    """Return a DNS name and optional port suitable for the API authority."""
    authority = re.sub(r"^https?://", "", value.strip().lower())
    authority = authority.strip().strip("/").rstrip(".")
    domain, separator, port = authority.partition(":")
    domain = domain.rstrip(".")
    if len(domain) > 253 or not _MASTODON_HOST.fullmatch(domain):
        raise ValueError("invalid Mastodon instance hostname")
    if not separator:
        return domain
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise ValueError("invalid Mastodon instance hostname")
    return f"{domain}:{int(port)}"


class MastodonTargetConfig(BaseModel):
    instance: str | None = None
    fetch_limit: int = Field(default=40, ge=1, le=40)
    min_favourites: int = Field(default=0, ge=0)
    exclude_replies: bool = True
    language: str | None = None
    category: str | None = None
    profile: ProfileRoute = None
    enabled: bool = True

    @field_validator("instance")
    @classmethod
    def normalize_instance(cls, value: str | None) -> str | None:
        return None if value is None else normalize_mastodon_instance(value)


class MastodonAccountConfig(MastodonTargetConfig):
    acct: str
    exclude_reblogs: bool = True

    @field_validator("acct")
    @classmethod
    def normalize_acct(cls, value: str) -> str:
        return value.strip().lstrip("@")

    @model_validator(mode="after")
    def split_embedded_instance(self) -> Self:
        name, delimiter, host = self.acct.rpartition("@")
        if delimiter:
            self.acct = name.replace("@", "").strip()
            if self.acct and host:
                origin = normalize_mastodon_instance(host)
                # A lookup on a different server requires the fully qualified account.
                if self.instance is None:
                    self.instance = origin
                elif self.instance != origin:
                    self.acct = f"{self.acct}@{origin}"
        return self

    def resolve(self, default_instance: str) -> tuple[str, str]:
        return self.acct, self.instance or default_instance


class MastodonHashtagConfig(MastodonTargetConfig):
    tag: str
    local: bool = False

    @field_validator("tag")
    @classmethod
    def normalize_tag(cls, value: str) -> str:
        return value.strip().lstrip("#")


class MastodonConfig(BaseModel):
    enabled: bool = False
    default_instance: str = "mastodon.social"
    accounts: list[MastodonAccountConfig] = Field(default_factory=list)
    hashtags: list[MastodonHashtagConfig] = Field(default_factory=list)

    @field_validator("default_instance")
    @classmethod
    def normalize_default_instance(cls, value: str) -> str:
        return normalize_mastodon_instance(value)


class OpenBBWatchlist(BaseModel):
    name: str
    symbols: list[str] = Field(default_factory=list)
    enabled: bool = True
    provider: str = "yfinance"
    fetch_limit: int = 20
    category: str | None = None
    profile: ProfileRoute = None


class OpenBBConfig(BaseModel):
    enabled: bool = True
    watchlists: list[OpenBBWatchlist] = Field(default_factory=list)
    fetch_filings: bool = False
    filings_provider: str = "sec"


class OSSInsightConfig(BaseModel):
    enabled: bool = False
    period: str = "past_24_hours"
    languages: list[str] = Field(default_factory=lambda: ["All", "Python", "TypeScript"])
    keywords: list[str] = Field(default_factory=list)
    min_stars: int = 5
    max_items: int = 30
    category: str | None = None
    profile: ProfileRoute = None


class GDELTConfig(BaseModel):
    enabled: bool = False
    query: str = "artificial intelligence"
    mode: str = "ArtList"
    max_records: int = 75
    timespan: str | None = None
    language: str | None = None
    country: str | None = None
    category: str | None = None
    profile: ProfileRoute = None


class GoogleNewsConfig(BaseModel):
    enabled: bool = False
    query: str = "artificial intelligence"
    language: str = "en"
    country: str = "US"
    ceid: str | None = None
    max_results: int = 100
    category: str | None = None
    profile: ProfileRoute = None


def _active_target(target: Any) -> bool:
    if isinstance(target, str):
        return bool(target.strip())
    if isinstance(target, OpenBBWatchlist) and not target.symbols:
        return False
    return target.enabled


def _target_count(definition: SourceDefinition, settings: Any) -> int:
    if definition.config_is_list:
        return sum(map(_active_target, settings))
    if settings is None or not settings.enabled:
        return 0
    if isinstance(settings, TwitterConfig) and settings.mode == "trends":
        return 1
    if isinstance(settings, (GDELTConfig, GoogleNewsConfig)):
        return int(bool(settings.query.strip()))
    if not definition.item_fields:
        return 1
    return sum(
        _active_target(target)
        for field in definition.item_fields
        for target in getattr(settings, field)
    )


class SourcesConfig(BaseModel):
    weibo: TrendConfig = Field(default_factory=TrendConfig)
    zhihu: TrendConfig = Field(default_factory=TrendConfig)
    bilibili: TrendConfig = Field(default_factory=TrendConfig)
    douyin: TrendConfig = Field(default_factory=TrendConfig)
    baidu: TrendConfig = Field(default_factory=TrendConfig)
    toutiao: TrendConfig = Field(default_factory=TrendConfig)
    github: list[GitHubSourceConfig] = Field(default_factory=list)
    hackernews: HackerNewsConfig = Field(default_factory=HackerNewsConfig)
    rss: list[RSSSourceConfig] = Field(default_factory=list)
    reddit: RedditConfig = Field(default_factory=RedditConfig)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    twitter: TwitterConfig | None = None
    bluesky: BlueskyConfig = Field(default_factory=BlueskyConfig)
    mastodon: MastodonConfig = Field(default_factory=MastodonConfig)
    openbb: OpenBBConfig | None = None
    ossinsight: OSSInsightConfig = Field(default_factory=OSSInsightConfig)
    gdelt: GDELTConfig | None = None
    google_news: GoogleNewsConfig | None = None

    def enabled_target_counts(self) -> dict[str, int]:
        counts = {}
        for key, definition in SOURCE_REGISTRY.items():
            size = _target_count(definition, getattr(self, definition.config_field))
            if size:
                counts[key] = size
        return counts


class WebhookConfig(BaseModel):
    url_env: str | None = None
    request_body: str | dict | list | None = None
    headers: str | None = None
    delivery: Literal["summary", "summary_and_items"] = "summary"
    overview_position: Literal["first", "last"] = "first"
    platform: Literal[
        "generic", "feishu", "lark", "dingtalk", "slack", "discord", "wecom"
    ] = "generic"
    layout: Literal["markdown", "collapsible"] = "markdown"
    fallback_layout: Literal["markdown", "collapsible"] = "markdown"
    languages: list[str] | None = None
    published_url: str | None = None
    enabled: bool = False


class WeChatConfig(BaseModel):
    enabled: bool = False
    languages: list[str] | None = None
    chunk_size: int = Field(default=4000, gt=0, le=4000)


class EmailConfig(BaseModel):
    imap_server: str
    imap_port: int = 993
    imap_enabled: bool = True
    smtp_server: str
    smtp_port: int = 465
    smtp_username: str | None = None
    email_address: str
    password_env: str = "EMAIL_PASSWORD"
    sender_name: str = "NewsRadar Daily"
    subscribe_keyword: str = "SUBSCRIBE"
    unsubscribe_keyword: str = "UNSUBSCRIBE"
    enabled: bool = False


class ProfileSettingsConfig(_ClosedModel):
    threshold: float | None = Field(default=None, ge=0, le=10)
    topic_dedup: bool = True


class ProcessingConfig(_ClosedModel):
    profiles_dir: str = "profiles"
    default_profile: str = "tech-news"
    profile_settings: dict[str, ProfileSettingsConfig] = Field(default_factory=dict)


class DisplayConfig(_ClosedModel):
    icon_style: Literal["emoji", "nerd", "ascii"] = "emoji"


class CollectionConfig(_ClosedModel):
    time_window_hours: int = 24

    @field_validator("time_window_hours", mode="before")
    @classmethod
    def reject_boolean_time_window(cls, value: Any) -> Any:
        if type(value) is bool:
            raise ValueError("time_window_hours must be an integer, not a boolean")
        return value


class CategoryGroupConfig(BaseModel):
    name: str | None = None
    limit: int = Field(gt=0)
    categories: list[str] = Field(min_length=1)


class DigestConfig(_ClosedModel):
    max_items: int | None = Field(default=None, gt=0)
    category_groups: dict[str, CategoryGroupConfig] = Field(default_factory=dict)
    group_by: Literal["category", "profile"] = "category"
    default_group: str = "other"
    default_group_limit: int | None = Field(default=None, gt=0)
    profile_order: list[str] = Field(default_factory=list)

    @field_validator("profile_order")
    @classmethod
    def validate_profile_order(cls, value: list[str]) -> list[str]:
        if not all(map(str.strip, value)):
            raise ValueError("digest.profile_order entries must be non-empty strings")
        if len(set(value)) < len(value):
            raise ValueError("digest.profile_order entries must be unique")
        return value


class Config(_ClosedModel):
    ai: AIConfig | AIModelList
    sources: SourcesConfig
    collection: CollectionConfig = Field(default_factory=CollectionConfig)
    digest: DigestConfig = Field(default_factory=DigestConfig)
    processing: ProcessingConfig = Field(default_factory=ProcessingConfig)
    display: DisplayConfig = Field(default_factory=DisplayConfig)
    extractors: dict[str, ExtractorConfig] = Field(default_factory=dict)
    email: EmailConfig | None = None
    webhook: WebhookConfig | None = None
    wechat: WeChatConfig | None = None

    @field_validator("ai", mode="before")
    @classmethod
    def parse_ai(cls, value: Any) -> Any:
        # A list declaration must not fall back to permissive single-model parsing.
        if not isinstance(value, dict):
            return value
        if "models" in value:
            return AIModelList.model_validate(value)
        return AIConfig.model_validate(value)

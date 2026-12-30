"""Interactive CLI for choosing an AI provider and managing subscriptions."""

import argparse
import os
import shlex
from copy import deepcopy
from operator import attrgetter
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from ..cli.arguments import add_data_dir_arguments, add_log_level_argument
from ..cli.logging import configure_logging
from ..models import (
    AI_PROVIDER_DEFAULTS,
    CHART_DIGEST_LIMIT,
    CHART_FETCH_LIMIT,
    AIConfig,
    AIProvider,
    CategoryGroupConfig,
    CollectionConfig,
    Config,
    DigestConfig,
    GitHubSourceConfig,
    HackerNewsConfig,
    ProcessingConfig,
    ProfileSettingsConfig,
    RSSSourceConfig,
    RedditConfig,
    RedditSubredditConfig,
    RedditUserConfig,
    SourcesConfig,
    SourceType,
    TelegramChannelConfig,
    TelegramConfig,
    TrendConfig,
)
from ..scrapers.china_trends import CHART_NAMES
from ..storage.manager import ConfigError, StorageManager
from .presets import load_presets, match_sources

console = Console(stderr=True)


def print_banner():
    console.print("NewsRadar", style="bold cyan")
    console.print("Choose a model and build your subscription list.\n")


def _ask(label: str, default: str, **options) -> str:
    return Prompt.ask(label, console=console, default=default, **options)


def _chatgpt_options() -> dict:
    from ..ai.chatgpt_auth import ChatGPTAuth

    auth = ChatGPTAuth()
    account = auth.status()
    if not account.get("plan_usage"):
        console.print("Sign in through the browser to grant access to your ChatGPT plan.")
        account = auth.sign_in(
            enable_plan=bool(account.get("connected")),
            show_url=lambda url: console.print(Text(url)),
        )

    account_id = account["client_id"]
    catalog = auth.models(account_id)
    if not catalog:
        raise ValueError("No models are available for this ChatGPT account.")

    slugs = [model["slug"] for model in catalog]
    model = _ask("ChatGPT model", slugs[0], choices=slugs)
    return {"model": model, "chatgpt_account": account_id, "api_key_env": ""}


def _provider_options(provider: AIProvider) -> dict:
    defaults = AI_PROVIDER_DEFAULTS[provider]
    options = {"model": _ask("Model name", defaults["model"])}
    if provider != AIProvider.AZURE:
        labels = {
            AIProvider.OLLAMA: "Ollama base URL (leave empty for http://localhost:11434)",
            AIProvider.LITELLM: "LiteLLM proxy URL (leave empty to call the provider directly)",
        }
        prompt = labels.get(provider, "Base URL (leave empty for default)")
        options["base_url"] = _ask(prompt, "") or None

    console.print("Enter the name of the environment variable. Keep the key itself private.")
    env = _ask("API key environment variable name", defaults["api_key_env"])
    options["api_key_env"] = env
    if env and not os.getenv(env):
        console.print("The API key variable is not set in this environment.", style="yellow")

    if provider == AIProvider.AZURE:
        endpoint = _ask("Azure endpoint environment variable name", defaults["azure_endpoint_env"])
        options["azure_endpoint_env"] = endpoint
        options["api_version"] = _ask("Azure API version", defaults["api_version"])
        if not os.getenv(endpoint):
            console.print(Text(f"{endpoint} is not set. Configure it before running NewsRadar.", "yellow"))
    return options


def configure_ai() -> AIConfig | None:
    console.print("AI settings", style="bold")
    choice = _ask("AI provider", "openai", choices=[p.value for p in AIProvider])
    provider = AIProvider(choice)
    if provider == AIProvider.OPENAI_CHATGPT:
        options = _chatgpt_options()
    else:
        options = _provider_options(provider)

    locales = _ask("Output languages (comma-separated)", "zh,en")
    return AIConfig(
        provider=provider,
        languages=[code.strip() for code in locales.split(",") if code.strip()],
        max_tokens=8192,
        temperature=0.3,
        **options,
    )


def _ai_recommendations_available(ai_config: AIConfig) -> bool:
    match ai_config.provider:
        case AIProvider.OLLAMA:
            return True
        case AIProvider.LITELLM if not ai_config.api_key_env:
            return True
        case AIProvider.OPENAI_CHATGPT:
            from ..ai.chatgpt_auth import ChatGPTAuth

            status = ChatGPTAuth().status(ai_config.chatgpt_account)
            return bool(status.get("plan_usage"))
        case _:
            return bool(os.getenv(ai_config.api_key_env))


def get_interests() -> str:
    console.print("\nTopics", style="bold")
    console.print("Describe your interests in English or Chinese, for example “Linux 开源 国内热榜”.")
    return Prompt.ask("Your interests", console=console)


def select_sources(preset_sources: list[dict], ai_sources: list[dict]) -> list[dict]:
    choices = [*preset_sources, *ai_sources]
    if not choices:
        console.print("No subscriptions matched these interests.", style="yellow")
        return []

    table = Table(title="Suggested subscriptions")
    table.add_column("#", justify="right", style="cyan")
    table.add_column("Type")
    table.add_column("Description", ratio=3)
    table.add_column("Origin")
    for number, item in enumerate(choices, start=1):
        fields = [Text(str(item.get(name, ""))) for name in ("type", "description", "origin")]
        table.add_row(str(number), *fields)
    console.print(table)
    console.print("All rows are selected. Type row numbers separated by spaces to toggle them.")
    disabled = set()
    for token in _ask("Toggle", "").split():
        try:
            index = int(token) - 1
        except ValueError:
            continue
        if 0 <= index < len(choices):
            disabled.symmetric_difference_update({index})
    return [item for i, item in enumerate(choices) if i not in disabled]


def _add_subscription(sources: SourcesConfig, kind: str, params: dict) -> None:
    # Only import fields supported by the wizard. Recommendations cannot select
    # a local extractor, command provider, or processing profile.
    match kind:
        case "github_user":
            sources.github.append(GitHubSourceConfig(
                type="user_events", username=params.get("username", "")
            ))
        case "github_repo":
            sources.github.append(GitHubSourceConfig(
                type="repo_releases", owner=params.get("owner", ""), repo=params.get("repo", "")
            ))
        case "github_trending":
            sources.github.append(GitHubSourceConfig(
                type="trending",
                since=params.get("since"),
                language=params.get("language"),
                spoken_language=params.get("spoken_language"),
                category=params.get("category", ""),
            ))
        case "rss":
            sources.rss.append(RSSSourceConfig(
                name=params.get("name", ""), url=params.get("url", ""), category=params.get("category", "")
            ))
        case "hackernews":
            sources.hackernews.enabled = True
        case "reddit_user":
            sources.reddit.users.append(RedditUserConfig(username=params.get("username", "")))
            sources.reddit.enabled = True
        case "reddit_subreddit":
            sources.reddit.subreddits.append(RedditSubredditConfig(
                subreddit=params.get("subreddit", ""),
                sort=params.get("sort", "hot"),
                min_score=params.get("min_score", 50),
                fetch_limit=params.get("fetch_limit", 15),
            ))
            sources.reddit.enabled = True
        case "telegram":
            sources.telegram.channels.append(TelegramChannelConfig(
                channel=params.get("channel", ""), fetch_limit=params.get("fetch_limit", 20)
            ))
            sources.telegram.enabled = True


def _profile_settings() -> dict[str, ProfileSettingsConfig]:
    thresholds = {
        "social-trends": 5,
        "tech-news": 7,
        "tech-blog": 4,
        "finance-news": 7,
        "ai-creator": 7,
        "flightsim-news": 7,
        "science-news": 7,
    }
    return {
        name: ProfileSettingsConfig(threshold=value, topic_dedup=name != "tech-blog")
        for name, value in thresholds.items()
    }


def build_config(ai_config: AIConfig, selected_sources: list[dict]) -> Config:
    sources = SourcesConfig(
        hackernews=HackerNewsConfig(enabled=False),
        reddit=RedditConfig(enabled=False, fetch_comments=10),
        telegram=TelegramConfig(enabled=False),
    )
    digest = DigestConfig(profile_order=["social-trends", "tech-news", "tech-blog", "finance-news"])
    for choice in selected_sources:
        kind = choice.get("type", "")
        if kind in CHART_NAMES:
            chart = TrendConfig(
                enabled=True,
                profile="social-trends",
                fetch_limit=CHART_FETCH_LIMIT,
                fetch_comments=3 if kind == SourceType.BILIBILI else 0,
                comment_provider="public",
            )
            setattr(sources, kind, chart)
            digest.category_groups[kind] = CategoryGroupConfig(
                limit=CHART_DIGEST_LIMIT, categories=[kind]
            )
        else:
            _add_subscription(sources, kind, choice.get("config", {}))

    return Config(
        ai=ai_config,
        sources=sources,
        processing=ProcessingConfig(profile_settings=_profile_settings()),
        collection=CollectionConfig(time_window_hours=24),
        digest=digest,
    )


def _gh_key(src: GitHubSourceConfig) -> tuple[str | None, ...]:
    if src.type == "trending":
        return (src.type, *src.trending_filters())
    if src.type == "user_events":
        return src.type, src.username
    return src.type, src.owner, src.repo


def _append_new(existing, additions, key) -> bool:
    """Append independent copies, leaving all pre-existing routes untouched."""
    identities = {key(row) for row in existing}
    before = len(existing)
    for row in additions:
        identity = key(row)
        if identity not in identities:
            existing.append(deepcopy(row))
            identities.add(identity)
    return len(existing) > before


def merge_configs(new_config: Config, existing_config: Config) -> Config:
    result = existing_config.model_copy(deep=True)
    result.ai = new_config.ai.model_copy(deep=True)
    saved, incoming = result.sources, new_config.sources

    _append_new(saved.github, incoming.github, _gh_key)
    _append_new(saved.rss, incoming.rss, attrgetter("url"))
    for group, field, identity in (
        ("reddit", "users", "username"),
        ("reddit", "subreddits", "subreddit"),
        ("telegram", "channels", "channel"),
    ):
        target = getattr(saved, group)
        additions = getattr(getattr(incoming, group), field)
        if _append_new(getattr(target, field), additions, attrgetter(identity)):
            target.enabled = True

    if incoming.hackernews.enabled:
        saved.hackernews.enabled = True
    for platform in CHART_NAMES:
        name = platform.value
        chart = getattr(incoming, name)
        if chart.enabled and not getattr(saved, name).enabled:
            setattr(saved, name, chart.model_copy(deep=True))
    return result


def _count_sources(config: Config) -> int:
    return sum(config.sources.enabled_target_counts().values())


def _suggestions(ai: AIConfig, interests: str, data_dir: str) -> list[dict]:
    path = Path(data_dir) / "presets.json"
    if not path.is_file():
        path = Path("data/presets.json")
        packaged = Path(__file__).resolve().parents[1] / "_defaults" / "presets.json"
        if not path.is_file() and packaged.is_file():
            path = packaged
    try:
        catalog = load_presets(presets_path=str(path), prefer_api=True)
    except FileNotFoundError:
        console.print("No preset catalog is available. Skipping local suggestions.", style="yellow")
        catalog = {"domains": []}

    matches = [item for item, _ in match_sources(interests, catalog)]
    console.print(f"Found {len(matches)} matching subscriptions.")
    extra = []
    if _ai_recommendations_available(ai) and Confirm.ask(
        "Ask AI for additional source recommendations?", console=console, default=True
    ):
        from .ai_recommend import get_ai_recommendations_sync

        extra = get_ai_recommendations_sync(ai, interests, matches)
        console.print(f"AI suggested {len(extra)} additional subscriptions.")
    return select_sources(matches, extra)


def _fail(message: str):
    console.print(Text(message, "red"))
    raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description="Set up NewsRadar subscriptions")
    add_data_dir_arguments(parser)
    add_log_level_argument(parser)
    args = parser.parse_args()
    configure_logging(console, level=args.log_level)

    try:
        load_dotenv()
    except (UnicodeError, OSError):
        _fail("Cannot read .env. Check its permissions and UTF-8 encoding.")

    storage = StorageManager(data_dir=args.data_dir, config_path=args.config)
    try:
        previous = storage.load_config()
    except FileNotFoundError:
        previous = None
    except (ConfigError, OSError, UnicodeError):
        _fail(f"Fix or move the existing configuration before setup. File: {storage.config_path}")

    print_banner()
    try:
        ai = configure_ai()
    except (ValueError, RuntimeError, OSError):
        _fail("AI configuration failed. Check your provider, model, account and language settings.")
    if ai is None:
        console.print("Setup cancelled.")
        raise SystemExit(0)

    selected = _suggestions(ai, get_interests(), args.data_dir)
    merge = previous is not None and Confirm.ask(
        "Keep the existing settings and add these subscriptions? Choose no to replace the file.",
        default=True,
        console=console,
    )
    if not selected and not merge:
        console.print("No subscriptions selected. Starting with Hacker News.", style="yellow")
        selected = [{"type": "hackernews"}]

    try:
        config = build_config(ai, selected)
        if merge:
            config = merge_configs(config, previous)
        destination = storage.save_config(config, backup=True)
    except (ConfigError, ValueError):
        _fail("Could not validate the selected subscriptions. Check their addresses and settings.")
    except OSError:
        _fail(f"Could not write the configuration at {storage.config_path}.")

    command = ["newsradar"]
    if args.data_dir != "data":
        command.extend(["--data-dir", args.data_dir])
    if args.config:
        command.extend(["--config", args.config])
    summary = Text(f"Saved {destination}\nActive subscriptions: {_count_sources(config)}\n")
    summary.append(f"Run {shlex.join(command)} to create your first digest.")
    console.print(Panel(summary, title="NewsRadar", border_style="green"))


if __name__ == "__main__":
    main()

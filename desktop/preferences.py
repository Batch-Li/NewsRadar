"""Local settings, separated from endpoint-specific system credentials."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from src.common.files import atomic_write_text
from src.models import (
    CHART_DIGEST_LIMIT, CHART_FETCH_LIMIT, AIProvider, Config, EmailConfig, WebhookConfig, WeChatConfig,
)
from desktop.sources import APIFY_ENV, CHARTS, PLATFORMS, PUBLIC_FEEDS, add_feeds

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "NewsRadar"
ENV = {"key": "NEWSRADAR_DESKTOP_KEY", "hook": "NEWSRADAR_DESKTOP_HOOK", "password": "NEWSRADAR_DESKTOP_MAIL"}


class Notice(Exception):
    """A message safe to display in the desktop UI."""


def data_directory() -> Path:
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / APP_NAME
    return Path.home() / "Library" / "Application Support" / APP_NAME


def system_vault():
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring
        return WinVaultKeyring()
    from keyring.backends.macOS import Keyring
    return Keyring()


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    endpoint: str = "https://api.deepseek.com"
    model: str = Field("deepseek-flash", min_length=1, max_length=200)
    autoTranslate: Literal["ask", "on", "off"] = "ask"
    morning: bool = False
    evening: bool = False
    alerts: bool = False
    includeDetails: bool = False
    morningTime: str = Field("08:00", pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    eveningTime: str = Field("18:00", pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    dailyCalls: int = Field(0, ge=0)
    dailyBudget: float = Field(0.0, ge=0, allow_inf_nan=False)
    inputPrice: float = Field(0.0, ge=0, allow_inf_nan=False)
    outputPrice: float = Field(0.0, ge=0, allow_inf_nan=False)
    sources: list[str] = Field(default_factory=lambda: CHARTS + PUBLIC_FEEDS)
    sourceRevision: int = Field(1, ge=1)
    publicFeeds: list[Literal["twitter","reddit","github","hackernews"]] | None = None
    xUsers: str = ""
    xKeywords: str = ""
    xReplies: bool = False
    reddit: str = ""
    redditUsers: str = ""
    github: str = ""
    rss: str = "https://feeds.bbci.co.uk/news/world/rss.xml"
    telegram: str = "telegram"
    bluesky: str = "bsky.app"
    mastodon: str = "mastodon@mastodon.social"
    google: str = "AI"
    gdelt: str = "artificial intelligence"
    take: int = Field(CHART_FETCH_LIMIT, ge=1, le=50)
    limit: int = Field(CHART_DIGEST_LIMIT, ge=1, le=20)
    threshold: int = Field(5, ge=0, le=10)
    comments: bool = True
    webhook: bool = False
    platform: Literal["feishu", "lark", "dingtalk", "wecom", "slack", "discord", "generic"] = "feishu"
    email: bool = False
    smtp: str = "smtp.qq.com"
    port: int = Field(465, ge=1, le=65535)
    sender: str = ""
    recipient: str = ""
    wechat: bool = False

    @field_validator("endpoint")
    @classmethod
    def normalize_endpoint(cls, value: str) -> str:
        value = value.rstrip("/").removesuffix("/chat/completions").rstrip("/")
        url = urlsplit(value)
        local = url.hostname in {"127.0.0.1", "::1", "localhost"}
        if (not url.hostname or url.username is not None or url.password is not None
                or url.query or url.fragment or re.search(r"[\s\\]", value)
                or not (url.scheme == "https" or (local and url.scheme == "http"))):
            raise ValueError("Expected HTTPS or local endpoint")
        _ = url.port  # Validate the port before any credentials are bound.
        return value

    @field_validator("sources")
    @classmethod
    def validate_sources(cls, value: list[str], info: ValidationInfo) -> list[str]:
        stored = (info.context or {}).get("stored")
        if not stored and (not value or set(value) - set(PLATFORMS)):
            raise ValueError("Invalid sources")
        return [name for name in PLATFORMS if name in value]

    def account(self, field: str) -> str:
        # A saved secret may only be reused with its original destination.
        scope = {"apify": "https://api.apify.com", "key": self.endpoint, "hook": self.platform,
                 "password": f"{self.smtp}:{self.port}/{self.sender}"}[field]
        return field + "-" + hashlib.sha256(scope.encode()).hexdigest()[:32]

    def public_feed(self, name: str) -> bool:
        if self.publicFeeds is not None:
            return name in self.publicFeeds
        return not {"twitter": self.xUsers or self.xKeywords, "reddit": self.reddit or self.redditUsers,
                    "github": self.github, "hackernews": ""}[name]

    def pipeline(self, *, deliver: bool = False) -> Config:
        cfg = Config.model_validate_json((ROOT / "data/config.cn.json").read_text(encoding="utf-8"))
        cfg.ai.provider = AIProvider.OPENAI
        cfg.ai.model, cfg.ai.base_url, cfg.ai.api_key_env = self.model, self.endpoint, ENV["key"]
        cfg.ai.analysis_concurrency = 4
        cfg.ai.enrichment_concurrency = 3
        cfg.processing.profile_settings["social-trends"].threshold = self.threshold
        for name in CHARTS:
            chart = getattr(cfg.sources, name)
            chart.enabled = name in self.sources
            chart.fetch_limit = self.take
            cfg.digest.category_groups[name].limit = self.limit
        add_feeds(cfg, self)
        if not self.comments:
            cfg.sources.bilibili.fetch_comments = 0
        if deliver and self.webhook:
            msg = "#{message_title}\n\n#{summary}"
            body = {
                "wecom": None,
                "feishu": {"msg_type": "text", "content": {"text": msg}},
                "lark": {"msg_type": "text", "content": {"text": msg}},
                "dingtalk": {"msgtype": "markdown", "markdown": {"title": "#{message_title}", "text": msg}},
                "discord": {"content": msg, "allowed_mentions": {"parse": []}},
            }.get(self.platform, {"text": msg})
            cfg.webhook = WebhookConfig(
                enabled=True, url_env=ENV["hook"], platform=self.platform, request_body=body,
                delivery="summary_and_items" if self.platform in {"discord", "wecom", "dingtalk"} else "summary",
                layout="collapsible" if self.platform in {"feishu", "lark"} else "markdown",
            )
        if deliver and self.email:
            cfg.email = EmailConfig(
                enabled=True, imap_enabled=False, imap_server="", email_address=self.sender,
                smtp_server=self.smtp, smtp_port=self.port, password_env=ENV["password"],
            )
        if deliver and self.wechat:
            cfg.wechat = WeChatConfig(enabled=True)
        return cfg


class Settings:
    def __init__(self, directory: Path, vault):
        self.path = directory / "settings.json"
        self.vault = vault
        self.prefs = Preferences()
        self.warning = ""
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                saved = Preferences.model_validate(data, context={"stored": True})
                previous = ["weibo", "zhihu", "bilibili", "douyin", *PUBLIC_FEEDS]
                if ("sourceRevision" not in data and saved.sources == previous
                        and len(set(data.get("sources", []))) == len(previous) + 1):
                    saved.sources = CHARTS + PUBLIC_FEEDS
                if not saved.sources:
                    self.warning = "原有信息源已停用，请重新选择信息源。"
                self.prefs = saved
            except (OSError, ValueError):
                self.warning = "无法读取上次的设置，请检查后重新保存。"

    def read(self, prefs: Preferences, field: str) -> str:
        try:
            return self.vault.get_password(APP_NAME, prefs.account(field)) or ""
        except Exception:
            raise Notice("无法访问系统凭据库，请允许 NewsRadar 访问后重试。") from None

    def save(self, data: dict, credentials: dict) -> None:
        prefs = Preferences.model_validate(data)
        if prefs.dailyBudget and not (prefs.inputPrice and prefs.outputPrice):
            raise Notice("请填写每百万输入和输出 Token 的价格后再设置每日预算。")
        if prefs.email:
            if not re.fullmatch(r"[\w.-]+", prefs.smtp) or not all(
                re.fullmatch(r"[^\s,@<>]+@[^\s,@<>]+", addr) for addr in (prefs.sender, prefs.recipient)
            ):
                raise Notice("请填写 SMTP 服务器、发件人和收件人邮箱。")
        try:
            counts = prefs.pipeline().sources.enabled_target_counts()
        except ValueError:
            raise Notice("请检查仓库名、账号和订阅地址。") from None
        if set(prefs.sources) - counts.keys():
            raise Notice("请为已开启的来源填写订阅目标。")
        pending = {}
        for field in [*ENV, "apify"]:
            value = credentials.get(field, "").strip()
            if value and ("\n" in value or "\r" in value or "\0" in value):
                raise Notice("凭据不能包含换行，请重新粘贴。")
            if value:
                pending[field] = value
        if "hook" in pending:
            url = urlsplit(pending["hook"])
            if url.scheme != "https" or not url.hostname or url.username is not None:
                raise Notice("请填写完整的 HTTPS Webhook 地址。")
        for field, enabled, label in [("hook", prefs.webhook, "Webhook 地址"), ("password", prefs.email, "邮箱授权码")]:
            if enabled and not (pending.get(field) or self.read(prefs, field)):
                raise Notice("请填写" + label + "。")
        if "twitter" in prefs.sources and not prefs.public_feed("twitter") and not (pending.get("apify") or self.read(prefs, "apify")):
            raise Notice("请填写 X 采集使用的 Apify Token。")
        for field, value in pending.items():
            try:
                self.vault.set_password(APP_NAME, prefs.account(field), value)
            except Exception:
                raise Notice("凭据未保存，请检查系统凭据库权限。") from None
        atomic_write_text(self.path, prefs.model_dump_json(indent=2))
        self.prefs, self.warning = prefs, ""

    @contextmanager
    def feed_credentials(self, config: Config):
        if "twitter" not in self.prefs.sources or not config.sources.twitter.enabled or config.sources.twitter.mode != "apify":
            yield
            return
        try:
            token = self.read(self.prefs, "apify")
            if not token:
                raise Notice("请在信息源中填写 Apify Token。")
        except Notice:
            if len(self.prefs.sources) == 1:
                raise
            # Keep public subscriptions available without changing saved preferences.
            config.sources.twitter.enabled = False
            yield
            return
        previous = os.environ.get(APIFY_ENV)
        try:
            os.environ[APIFY_ENV] = token
            yield
        finally:
            if previous is None:
                os.environ.pop(APIFY_ENV, None)
            else:
                os.environ[APIFY_ENV] = previous

    @contextmanager
    def credentials(self, *, deliver: bool, model: bool = True):
        prefs = self.prefs
        required = ["key"] if model else []
        if deliver and prefs.webhook:
            required.append("hook")
        if deliver and prefs.email:
            required.append("password")
        values = {ENV[k]: self.read(prefs, k) for k in required}
        if model and not values[ENV["key"]]:
            raise Notice("请先为当前接口填写 API Key。")
        if not all(values.values()):
            raise Notice("请先补全推送设置中的凭据。")
        previous = {name: os.getenv(name) for name in values}
        try:
            os.environ.update(values)
            yield
        finally:
            for name, value in previous.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

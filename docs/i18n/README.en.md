# 追闻 · NewsRadar · A personal news digest

[**Public charts**](https://batch-li.github.io/NewsRadar/) · [Interactive demo](https://batch-li.github.io/NewsRadar/demo/) · [Downloads](https://github.com/Batch-Li/NewsRadar/releases/tag/v0.5.0) · [Configuration](../configuration.md)

[简体中文](../../README.md) · **English** · [日本語](README.ja.md) · [Français](README.fr.md)

追闻 (NewsRadar) is a personal news reader for Windows, macOS and Android. It collects trending topics, community discussions and subscription updates, selects stories according to your preferences and delivers a daily digest.

[![An engineer reading a morning digest across the lake from a mountain observatory](../assets/readme/observatory.png)](https://batch-li.github.io/NewsRadar/)

## Following and reading

Today groups related reports and shows their original headlines, translations and sources on a timeline. Follow keywords in groups, mute alerts, filter topics and split unrelated stories. A star saves an item to your library.

Build a digest from unread, unprocessed, followed or selected stories. Edit the message before sending. The Me tab includes daily spending limits, usage, backups and scheduled local editions. Morning and evening editions use public charts while the desktop app is open or through the Android system scheduler.

Today, charts and local overviews show excerpts from each source. Followed words match headlines, translations and excerpts on your device.

On desktop and Android, open Following → Manage → Edit and choose Weibo, Zhihu, Bilibili, Douyin, Baidu, Toutiao or CCTV for each keyword. Saving or refreshing sends the keyword to the selected sites. Select a site to filter results or sign in when prompted. Muting pauses the search. The web reader matches locally.

## Event tracking

Open Event tracking from Today or Following. Choose a focus for each topic. The timeline keeps the original links, article dates and reading position on your device.

On Android, select text in another app to look up earlier coverage, or use Share to save an article. Lookups start on your device. You choose the platform and confirm the keywords before an online search. Read recent developments alongside earlier reports and review updates before sharing an older article.

## Public charts

The web reader shows six charts by default. It checks Weibo, Zhihu, Bilibili, Douyin, Baidu Hot Searches and Toutiao on a 30-minute schedule. Search across charts, compare rankings and open the source of each story. Each entry shows when the chart was collected or when its snapshot was taken, in Beijing time.

The desktop app fetches enabled sources on startup and on refresh. Story details include engagement figures, excerpts and selected comments. The [interactive demo](https://batch-li.github.io/NewsRadar/demo/) uses sample data for subscriptions, digest settings and delivery.

<details>
<summary>Story details and comments</summary>

![Story details and comments](../assets/readme/discussion.png)

</details>

## Two ranking views

**Platform order** (平台原榜) groups entries by source and keeps the original rank, view count and engagement figures. **Relative popularity** (相对热度) compares each entry with its peers. Open an entry to see the figures behind its position.

![Chart ranks and engagement among peers determine relative popularity. Dated feeds appear under latest updates.](../assets/readme/ranking-en.png)

For public charts, NewsRadar uses the first 50 positions or the full chart if shorter. For posts on X, Bluesky and Mastodon, it compares engagement on the same account. Reddit uses scores within a subreddit. The desktop app keeps 30 days of local observations and groups posts by age. Once a group has at least ten distinct posts with varying engagement, it can supply a ranking. Time-based feeds appear under **Latest updates** (最新动态).

## Downloads

| Platform | File | Installation |
| --- | --- | --- |
| Windows x64 | [EXE](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-Windows-x64-Setup.exe) | Run the installer. |
| Mac with Apple silicon | [DMG](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-macOS-arm64.dmg) | Drag NewsRadar to Applications. |
| Intel Mac | [DMG](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-macOS-Intel.dmg) | Drag NewsRadar to Applications. |
| Android 8.0 or later | [APK](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-Android.apk) · [Alternate APK](https://batch-li.github.io/NewsRadar/downloads/NewsRadar-Android.apk?v=0.5.0) | Open the APK to install. |

[Source](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-0.5.0-Source.zip) · [Checksums](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/SHA256SUMS.txt) · [Copyright](../../COPYRIGHT.md)

On Android, open **Me → Check for updates** (我的 → 检查更新). The app also checks once a day when opened. Tap **Download and install** (下载并安装), allow installs from NewsRadar when prompted, then confirm the update. Your subscriptions, keys and saved digests stay on the device.

## Local overview

Open **Local overview** (本地速览) to read headlines grouped by source and copy the links as Markdown. The overview runs on your device without a model key. Desktop and Android users can save it and search the archive by date, text or type.

Select a platform and tap the refresh button in the upper right to update that platform alone. Select **All** (全部) to refresh all enabled sources. **Source status** (来源状态) shows the collection time and a refresh button for each platform.

The web reader keeps recent public charts for failed refreshes. Android first checks each of the six default platforms directly. It also supports RSS, GitHub releases, Reddit, Hacker News and RSS feeds for X. Send a digest through the system share menu or a chat webhook.

[![The home view with source filters, search and both ranking options](../assets/readme/today.png)](https://batch-li.github.io/NewsRadar/demo/)

1. Open **Preferences** (偏好设置). Choose DeepSeek, OpenAI or Qwen and paste your API key. For another OpenAI-compatible Chat Completions endpoint, choose **Custom** (自定义) and enter the base URL, model ID and key.
2. Click **Test connection** (测试连接), then **Save settings** (保存设置). macOS Keychain or Windows Credential Manager stores the key for that endpoint. Android encrypts the key using Android Keystore.
3. On desktop, choose **AI digest** (AI 简报) in **Today** (今日热榜). On Android, tap **Digest** (简报) and **Analyze in background** (后台分析). You can switch apps and open the finished digest from its notification. **History** (历史记录) includes saved overviews and digests.

### Personalization

In **Preferences** (偏好设置), open **Personalization** (个性化) to set how much to read. Each preset sets two caps per source. Adjust either slider to fine-tune the selection. The minimum score stays the same when you switch presets.

| Volume | Entries fetched | Entries selected |
| --- | ---: | ---: |
| Brief (精简) | 10 | 3 |
| Standard (标准, default) | 30 | 6 |
| Extended (扩展) | 50 | 12 |

<details>
<summary>Model and personalization settings</summary>

![Model presets, API key field, entry limits and score threshold](../assets/readme/settings.png)

</details>

## Sources

By default, the desktop and Android apps and the China CLI preset use the same six charts as the web reader. On upgrade, the apps replace the previous default list and keep custom lists intact.

| Chinese platform | Chart | Discussion |
| --- | --- | --- |
| Weibo | Trending searches, positions and popularity | A post containing the complete search term |
| Zhihu | Popular questions, excerpts and popularity | Comments on the first answer in the default order |
| Bilibili | Ranked videos, creators, descriptions and views | Public comments on the video |
| Douyin | Trending topics, positions and popularity | A video whose caption matches the topic |
| Baidu Hot Searches | Ranked search terms with links to Baidu search results | No comments collected |
| Toutiao | Ranked headlines with links to topic pages or original articles | No comments collected |

The [China preset](../../data/config.cn.json) samples up to three comments on each of the first three Bilibili videos. For Weibo, Zhihu and Douyin, connect [OpenCLI](https://github.com/jackwener/opencli) to a signed-in browser and [enable comments in the CLI configuration](../configuration.md#chinese-social-charts). [China Trends](https://github.com/okdataapi/china-trends) supplies backup charts for Weibo, Zhihu, Bilibili and Douyin.

Desktop and Android start with X worldwide trends, Reddit Popular, GitHub Trending and Hacker News enabled. Choose **开启四个热榜** in Sources and save to enable all four international charts.

After you opt in, NewsRadar translates new international public chart headlines into Chinese on each refresh. Your configured model handles translation and may charge for usage. Custom subscriptions stay manual. Use the translation button to show the originals or open Google Translate from a story.

| International sources | Subscriptions |
| --- | --- |
| X | Worldwide trends from [Trends24](https://trends24.in/). Android supports custom RSS. Desktop account and keyword searches use a paid Apify token. |
| Reddit | Popular posts and custom communities. Desktop also supports users and comments. |
| GitHub | Trending repositories and releases |
| Hacker News | Top stories and discussions |
| RSS and Atom | Blogs and publications, one public feed URL per line |
| Telegram | Public channels |
| Bluesky and Mastodon | Public accounts |
| Google News and GDELT | News by keyword |

The [multi-source configuration](../../data/config.example.json) also covers GitHub user activity and Mastodon hashtags. Follow companies and markets with an [OpenBB watchlist](../configuration.md#openbb-financial-news).

## Daily digest

NewsRadar scores each story against its editorial profile, merges coverage of the same event and writes a summary for each selection. Digests are organized by section and saved locally. You can search the archive and copy the text as Markdown.

![NewsRadar scores stories and comments by profile, merges related coverage and saves or delivers the digest.](../assets/readme/digest-flow-en.png)

The China preset reads up to 30 entries per chart. It keeps candidates that score at least 5 out of 10 on the [editorial rubric](../../profiles/social-trends/analysis.md). Within each profile, NewsRadar merges duplicate coverage and comments into the highest-scoring item. Each platform contributes up to six stories.

<details>
<summary>Digest view</summary>

![Digest view](../assets/readme/digest.png)

</details>

### Editorial profiles

| Profile | Reading focus |
| --- | --- |
| [Social trends](../../profiles/social-trends/) | The topic, original material and points of disagreement |
| [Technology news](../../profiles/tech-news/) | Changes, context and impact |
| [Engineering blogs](../../profiles/tech-blog/) | The problem, the solution and lessons for other teams |
| [Science](../../profiles/science-news/) | Findings and strength of evidence |
| [Finance](../../profiles/finance-news/) | Market and company developments |
| [AI story ideas](../../profiles/ai-creator/) | Details worth developing into a story |
| [Flight simulation](../../profiles/flightsim-news/) | How software and hardware updates affect flying |

Each folder in [profiles](../../profiles/) defines the scoring criteria in `analysis.md` and the summary format in `enrichment.md`.

### Delivery

Under **Notifications** (消息推送), connect WeChat by scanning the iLink QR code and messaging the bot. For [email](../configuration.md#email-subscription), enter the SMTP server, sender, app password and recipient. For a group chat, select Feishu, WeCom, DingTalk, Lark, Slack, Discord or a [custom webhook](../configuration.md#webhook-notification) and paste the webhook URL.

When generating a digest, choose **Save locally** (仅保存到本地) or **Generate and send** (生成并推送).

## Command line

Install Python 3.11.5 or later and [uv](https://github.com/astral-sh/uv). Run the following commands to preview the charts in Markdown.

```bash
git clone https://github.com/Batch-Li/NewsRadar.git
cd NewsRadar
uv run newsradar-trends
```

To save the preview, run `uv run newsradar-trends > trends.md`. For an English digest, copy [the preset](../../data/config.cn.json) to `data/config.json` and set `ai.languages` to `["en"]`. You can select multiple output languages.

Set `DEEPSEEK_API_KEY` in the project’s `.env` file and run the command below. The preset sends candidate material and comments to DeepSeek Flash, which bills by usage. You can also [configure another provider](../configuration.md#ai-providers).

```bash
uv run newsradar
```

The English edition is saved to `data/summaries/newsradar-YYYY-MM-DD-en.md`. Run `uv run newsradar-wizard` to choose subscriptions by interest.

## Further reading

[Profiles](../profiles.md) · [Full-text extraction](../extractors.md) · [Archive search](../profiles.md#historical-news-search) · [Agent Skill](../agent-skill.md) · [MCP](../../src/mcp/README.md) · [Contributing](../../CONTRIBUTING.md)

## Changelog

<!-- whats-new:start -->
- **[v0.5.0 — Event tracking and individual refresh](../../CHANGELOG.md)**
- **[v0.4.0 — Baidu and Toutiao charts](../../CHANGELOG.md)**
- **[v0.3.3 — Chart refreshes and collection times](../../CHANGELOG.md)**
- **[v0.3.2 — Search across social platforms](../../CHANGELOG.md)**
- **[v0.3.1 — Keyword search and excerpts](../../CHANGELOG.md)**
- **[v0.3.0 — Following and reading](../../CHANGELOG.md)**
- **[v0.2.3 — New entries and Android update downloads](../../CHANGELOG.md)**
- **[v0.2.2 — Global charts and Chinese translation](../../CHANGELOG.md)**
- **[v0.2.1 — In-app updates, background analysis and source refresh](../../CHANGELOG.md)**
- **[v0.2.0 — Installers and local overview](../../CHANGELOG.md)**
- **[v0.1.0 — Social charts and comment previews](../../CHANGELOG.md)**
<!-- whats-new:end -->

© 2026 [Batch-Li](https://github.com/Batch-Li/NewsRadar)

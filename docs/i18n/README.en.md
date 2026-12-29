# NewsRadar · A personal news digest

[**Interactive preview**](https://batch-li.github.io/NewsRadar/) · [Windows and macOS beta](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml) · [Configuration](../configuration.md)

[简体中文](../../README.md) · **English** · [日本語](README.ja.md) · [Français](README.fr.md)

Read the charts from Weibo, Zhihu, Bilibili, Douyin and Xiaohongshu alongside discussions on X and Reddit. Add the repositories and blogs you follow, then choose what earns a place in your daily digest.

[![An engineer reading a morning digest across the lake from a mountain observatory](../assets/readme/observatory.png)](https://batch-li.github.io/NewsRadar/)

## Five charts

NewsRadar started with four charts on one page. Xiaohongshu soon joined Weibo, Zhihu, Bilibili and Douyin. Ten entries from each gave readers a quick way to scan fifty headlines. For some stories, the most useful detail was a few comments further down.

Take the 8 GB graphics card in the preview. A discussion on Zhihu covers running an open model at home. On Bilibili, a creator records the installation and the first exchange with the model. The replies come back quickly. Six minutes into the video, a settings table shows how the creator did it.

The model uses 4-bit quantization, and the CPU handles part of the workload. Viewers ask for memory readings during longer conversations. On Reddit, another user shares a week of measurements. NewsRadar keeps these comments alongside the video so readers can find the test conditions before watching.

![A Bilibili video with its test conditions and selected comments](../assets/readme/discussion.png)

## Two ranking views

**Platform order** (平台原榜) groups entries by source and keeps the original rank, view count and engagement figures. **Relative popularity** (相对热度) compares each entry with its peers. Open an entry to see the figures behind its position.

```mermaid
flowchart LR
    A["Public charts"]
    B["Community posts"]
    C["Rank ÷ chart size"]
    D["Peer percentile"]
    E["Relative popularity"]
    F["Dated feeds"]
    G["Latest updates"]
    A --> C
    B --> D
    C --> E
    D --> E
    F --> G
    classDef accent fill:#e3f0ff,stroke:#5389cb,color:#103867
    class E accent
```

A Weibo search ranked third out of 50 falls in the top 6%. A Reddit post ranked fourth among 100 posts of similar age in the same subreddit falls in the top 4%. The Reddit post appears first in the relative view.

For public charts, NewsRadar uses the first 50 positions or the full chart if shorter. For posts on X, Bluesky and Mastodon, it compares engagement on the same account. Reddit uses scores within a subreddit. The desktop app keeps 30 days of local observations and groups posts by age. Once a group has at least ten distinct posts with varying engagement, it can supply a ranking. Time-based feeds appear under **Latest updates** (最新动态).

## Desktop app

Open [Desktop beta](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml), select the latest successful run and download the matching package under **Artifacts**.

| System | Package | Launch |
| --- | --- | --- |
| Windows x64 | `NewsRadar-Windows-x64-beta` | Extract the archive and open `NewsRadar.exe`. |
| Mac with Apple silicon | `NewsRadar-macOS-arm64-beta` | Unzip `NewsRadar.app.zip` and drag the app to Applications. |
| Intel Mac | `NewsRadar-macOS-Intel-beta` | Unzip `NewsRadar.app.zip` and drag the app to Applications. |

[![The home view with source filters, search and both ranking options](../assets/readme/today.png)](https://batch-li.github.io/NewsRadar/)

1. Open **Preferences** (偏好设置). Choose DeepSeek, OpenAI or Qwen and paste your API key. For another OpenAI-compatible Chat Completions endpoint, choose **Custom** (自定义) and enter the base URL, model ID and key.
2. Click **Test connection** (测试连接), then **Save settings** (保存设置). macOS Keychain or Windows Credential Manager stores the key for that endpoint.
3. In **Today** (今日热榜), select **Generate digest** (生成简报). Open **My digest** (我的简报) for the latest edition or **History** (历史记录) for earlier ones.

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

Choose **Sources** (信息源) in the sidebar to manage subscriptions. Select a platform to read its feed on its own.

| Chinese platform | Chart | Discussion |
| --- | --- | --- |
| Weibo | Trending searches, positions and popularity | A post containing the complete search term |
| Zhihu | Popular questions, excerpts and popularity | Comments on the first answer in the default order |
| Bilibili | Ranked videos, creators, descriptions and views | Public comments on the video |
| Douyin | Trending topics, positions and popularity | A video whose caption matches the topic |
| Xiaohongshu | Daily topics, positions and popularity | A note whose title matches the topic |

The [China preset](../../data/config.cn.json) samples up to three comments on each of the first three Bilibili videos. For the other four platforms, connect [OpenCLI](https://github.com/jackwener/opencli) to a signed-in browser and [enable comments in the CLI configuration](../configuration.md#chinese-social-charts). [China Trends](https://github.com/okdataapi/china-trends) supplies the daily Xiaohongshu chart and backup charts for the other platforms.

| International sources | Subscriptions |
| --- | --- |
| X | Accounts, keywords and popular replies. Collection uses a separate Apify token and is billed by Apify. |
| Reddit | Subreddits, users and comments |
| GitHub | Trending repositories and releases, such as `astral-sh/uv` |
| Hacker News | Top stories and discussions |
| RSS and Atom | Blogs and publications, one public feed URL per line |
| Telegram | Public channels |
| Bluesky and Mastodon | Public accounts |
| Google News and GDELT | News by keyword |

The [multi-source example](../../data/config.example.json) also covers GitHub user activity and Mastodon hashtags. Follow companies and markets with an [OpenBB watchlist](../configuration.md#openbb-financial-news).

## Daily digest

The graphics card story makes a useful example of how to organize a digest. Route the video and discussion to one profile to bring the test conditions and results together. Give the developer’s performance write-up its own place in the engineering section.

```mermaid
flowchart LR
    A["Charts and feeds"]
    B["Comments"]
    C["Score by profile"]
    D["Filter and merge"]
    E["Write digest"]
    F["Local archive"]
    G["Delivery"]
    A --> C
    B --> C
    C --> D
    D --> E
    E --> F
    E --> G
    classDef accent fill:#e3f0ff,stroke:#5389cb,color:#103867
    class E accent
```

The China preset reads up to 30 entries per chart. It keeps candidates that score at least 5 out of 10 on the [editorial rubric](../../profiles/social-trends/analysis.md). Within each profile, NewsRadar merges duplicate coverage and comments into the highest-scoring item. Each platform contributes up to six stories, for a total of up to 30 across the five charts.

![A sample digest covering local inference and community observations](../assets/readme/digest.png)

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

For incident reports, you might give extra weight to a detailed investigation in [analysis.md](../../profiles/tech-blog/analysis.md). In [enrichment.md](../../profiles/tech-blog/enrichment.md), ask the summary to preserve the log entry that changed the direction of the investigation. The next run from source picks up both edits.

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

To save the preview, run `uv run newsradar-trends > trends.md`. For an English digest, copy [the preset](../../data/config.cn.json) to `data/config.json` and set `ai.languages` to `["en"]`. Use `["en", "zh"]` for both editions.

Set `DEEPSEEK_API_KEY` in the project’s `.env` file and run the command below. The preset sends candidate material and comments to DeepSeek Flash, which bills by usage. You can also [configure another provider](../configuration.md#ai-providers).

```bash
uv run newsradar
```

The English edition is saved to `data/summaries/newsradar-YYYY-MM-DD-en.md`. Run `uv run newsradar-wizard` to choose subscriptions by interest.

## Further reading

[Profiles](../profiles.md) · [Full-text extraction](../extractors.md) · [Archive search](../profiles.md#historical-news-search) · [Agent Skill](../agent-skill.md) · [MCP](../../src/mcp/README.md) · [Contributing](../../CONTRIBUTING.md) · [Third-party licenses](../../third_party/licenses/)

## Changelog

<!-- whats-new:start -->
- **[v0.1.0 — Five social charts and comment previews](../../CHANGELOG.md)**
<!-- whats-new:end -->

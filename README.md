# NewsRadar · 全网热点观察站

把微博、知乎、B 站、抖音和小红书的热榜放到一起看。想了解一件事在不同平台上的讨论，可以打开原帖、查看评论，也可以让模型合并重复报道，整理成一份中文简报。

[中文使用指南](docs/i18n/README.zh.md) · [配置参考](docs/configuration.md) · [处理规则](docs/profiles.md) · [日本語](docs/i18n/README.ja.md) · [Français](docs/i18n/README.fr.md)

## 先看热榜

准备 Python 3.11.5 或更高版本和 [uv](https://github.com/astral-sh/uv)，在终端运行以下命令。

```bash
git clone https://github.com/Batch-Li/NewsRadar.git
cd NewsRadar
uv run newsradar-trends
```

默认配置无需登录或模型密钥。命令把 Markdown 写到标准输出，运行日志单独写到标准错误。需要留档时可用 `uv run newsradar-trends > trends.md`。

| 平台 | 采集内容 | 评论来源 |
| --- | --- | --- |
| 微博 | 热搜词、排名、热度，跳过标记为广告的条目 | 匹配热词的微博，需 OpenCLI |
| 知乎 | 热榜问题、问题摘录、热度 | 默认排序下首个回答的评论区，需 OpenCLI |
| B 站 | 全站视频榜、UP 主、简介、播放量 | 默认读取公开视频评论 |
| 抖音 | 热榜话题、排名、热度 | 匹配话题的视频，需 OpenCLI |
| 小红书 | 每日热点话题、排名、热度 | 匹配话题的笔记，需 OpenCLI |

小红书使用 [China Trends](https://github.com/okdataapi/china-trends) 的公开日榜。其余四个平台优先直连，失败时从同一项目补取。B 站备用榜列出热搜词。每个榜单都标明北京时间，采集失败的项目会在日志中说明。

## 生成中文简报

[国内平台配置](data/config.cn.json)每个平台最多读取 10 条，按话题合并重复信息，再从每个平台选出最多 3 条。评分规则见 [social-trends](profiles/social-trends/analysis.md)。只有热搜词时，简报保留话题原意，不把未经核实的说法写成事实。

在本地环境或项目根目录的 `.env` 中设置 `DEEPSEEK_API_KEY`，然后运行以下命令。

```bash
uv run newsradar -c data/config.cn.json
```

该配置会将采集到的内容和评论提交给 DeepSeek，按模型用量计费。中文简报保存在 `data/summaries/`。默认关闭邮件、微信和 Webhook 推送。

## 按需配置

- [平台开关和评论采集](docs/i18n/README.zh.md#评论采集)可限制每个平台读取的作品数和评论数。使用浏览器登录状态的功能默认关闭。
- 运行 `uv run newsradar-wizard`，在兴趣栏输入“国内热榜”可选这五个平台。[多来源配置](data/config.example.json)还支持 RSS、GitHub、Hacker News、Reddit、Telegram、X、Bluesky、Mastodon 和财经资讯。
- [投递设置](docs/configuration.md#webhook-notification)支持邮件、微信、企业微信、飞书、钉钉等渠道。也可以通过 [MCP](src/mcp/README.md) 或 [Agent Skill](docs/agent-skill.md) 分步运行。
- [开发指南](CONTRIBUTING.md)介绍本地测试和扩展方式。[第三方许可](third_party/licenses/)随代码保留。

<!-- whats-new:start -->
- **[v0.1.0 — 五平台热榜与评论采集](CHANGELOG.md)**
<!-- whats-new:end -->

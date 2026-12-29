# NewsRadar 中文使用指南

在[项目根目录](../../README.md)运行 `uv run newsradar-trends` 可预览各平台热榜。运行 `uv run newsradar -c data/config.cn.json` 生成中文 AI 简报，默认使用付费的 DeepSeek 模型，需在本地设置 `DEEPSEEK_API_KEY`。

## 支持的信息源

| 信息源 | 抓取内容 | 评论收集 |
| --- | --- | --- |
| **微博** `weibo` | 热搜词、排名和热度，链接到相关微博。过滤标记为广告的条目 | OpenCLI 选取一条含完整热词的微博，读取一级评论 |
| **知乎** `zhihu` | 热榜问题、问题摘录和热度，链接到问题页 | OpenCLI 读取默认排序下首个回答的一级评论，答文本身不算评论 |
| **哔哩哔哩（B 站）** `bilibili` | 全站热门视频、UP 主、简介和播放量，链接到视频页 | 默认从榜单前三个视频各取最多 3 条公开评论。备用热搜榜不直接附带视频评论 |
| **抖音** `douyin` | 热榜话题、排名和热度，优先链接到话题页 | OpenCLI 搜索相关视频，核对文案后读取一级评论 |
| **小红书** `xiaohongshu` | 热点日榜的话题、排名和热度，链接到相关笔记搜索页 | OpenCLI 搜索相关笔记，核对标题后读取一级评论 |
| Hacker News | 热门文章及讨论链接 | 支持按条数限制 |
| RSS / Atom | 订阅更新，可选全文提取 | — |
| Reddit | 版块帖子和用户动态 | 支持按条数限制 |
| Telegram | 公开频道消息 | — |
| X / Twitter | 用户动态和关键词搜索 | Apify 模式可选热门回复 |
| Bluesky / Mastodon | 公开账号、关键词或话题标签 | — |
| GitHub | 用户动态、仓库发布和热门项目 | — |
| OpenBB / GDELT / Google News | 自选股资讯和关键词新闻 | — |

## 评论采集

先复制[国内配置](../../data/config.cn.json)到 `data/config.json`，已有个人配置时直接编辑相应平台。在 `sources` 下修改目标平台。以下示例从微博热搜的前两条中各尝试读取最多 3 条评论。

```json
{
  "weibo": {
    "enabled": true,
    "profile": "social-trends",
    "fetch_limit": 10,
    "comment_provider": "opencli",
    "comment_item_limit": 2,
    "fetch_comments": 3
  }
}
```

- `fetch_limit` 限制每个平台读取的榜单条数，范围为 1 至 100。实际条数取决于数据源。
- `fetch_comments` 限制每条作品的评论数，范围为 0 至 20，设为 0 即关闭。启用后，`comment_item_limit` 指定从榜首开始处理的条目数，范围为 1 至 10。
- `public` 仅用于 B 站公开视频。其他平台需先安装 [OpenCLI](https://github.com/jackwener/opencli)，连接已登录的浏览器，确认允许访问相应平台后，再为该平台设置 `opencli`。配置文件无需保存 Cookie。
- 用 `uv run newsradar-trends -c data/config.json` 检查结果。每个热词最多关联一条作品，未匹配或访问受限时保留热榜。摘选的评论仅反映该作品下的部分观点。AI 简报会把评论交给所配置的模型处理。

## 榜单时间与简报筛选

小红书采用 [okdata.online 的每日榜单](https://github.com/okdataapi/china-trends)。其余平台直连失败时读取同一项目的公开快照，B 站此时显示热搜词。超过 48 小时的小红书日榜和超过 12 小时的其他备用榜单会被跳过。榜单按北京时间标记采集时刻，`--hours` 不回溯历史排名。

[国内配置](../../data/config.cn.json)将评分门槛设为 5 分，同一事件跨平台合并，单个平台最多入选 3 条。调整 `processing.profile_settings.social-trends.threshold` 可改变门槛，调整 `digest.category_groups` 可改变平台配额。

[完整配置参考](../configuration.md) · [自定义处理规则](../profiles.md) · [消息投递](../configuration.md#webhook-notification) · [第三方许可](../../third_party/licenses/)

<!-- whats-new:start -->
- **[v0.1.0 — 五平台热榜与评论采集](../../CHANGELOG.md)**
<!-- whats-new:end -->

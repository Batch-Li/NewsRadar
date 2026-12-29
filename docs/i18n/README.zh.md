# NewsRadar 中文指南

[在线预览](https://batch-li.github.io/NewsRadar/) · [桌面测试版](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml) · [项目首页](../../README.md)

**简体中文** · [English](README.en.md) · [日本語](README.ja.md) · [Français](README.fr.md)

## 桌面阅读

「今日热榜」汇集全部订阅。通过侧栏按平台浏览，或在右上角搜索关键词。点击标题可查看正文和评论。

[![今日热榜与国内外平台侧栏](../assets/readme/today.png)](https://batch-li.github.io/NewsRadar/)

首次生成简报前，在「偏好设置」中选择模型服务并填写 API Key，测试连接后保存。返回首页，点击「生成简报」。往期简报按时间保存在「历史记录」中，可通过「复制 Markdown」导出全文。

| 功能 | 入口 |
| --- | --- |
| 切换模型、设定评分门槛与入选条数 | 偏好设置 |
| 添加社区、账号、频道和 RSS | 信息源 |
| 配置微信、邮件和群机器人 | 消息推送 |
| 打开本地简报文件夹 | 历史记录 |

## 个性化

打开「偏好设置」中的「个性化」，选择内容量并保存。读取上限决定每个来源提供多少候选，入选上限决定其中最多有多少条进入简报。

| 内容量 | 每个来源读取上限 | 每个来源入选上限 |
| --- | ---: | ---: |
| 精简 | 10 条 | 3 条 |
| 标准（默认） | 30 条 | 6 条 |
| 扩展 | 50 条 | 12 条 |

两个滑块可分别调整，读取上限为 50 条，入选上限为 20 条。最低评分默认为 5 分，切换档位时保留当前评分设置。

```mermaid
flowchart LR
    A["热榜与订阅"]
    B["评论摘选"]
    C["按栏目评分"]
    D["筛选与去重"]
    E["生成简报"]
    F["本地归档"]
    G["消息推送"]
    A --> C
    B --> C
    C --> D
    D --> E
    E --> F
    E --> G
    classDef accent fill:#e3f0ff,stroke:#5389cb,color:#103867
    class E accent
```

## 信息源

| 平台 | 内容 | 评论采集 |
| --- | --- | --- |
| 微博 `weibo` | 热搜词、名次、热度 | OpenCLI 读取含完整热词的微博评论 |
| 知乎 `zhihu` | 热榜问题、摘录、热度 | OpenCLI 读取首个回答的一级评论 |
| B 站 `bilibili` | 全站视频、作者、简介和播放量 | 默认从前三个视频各取三条公开评论 |
| 抖音 `douyin` | 热点话题、名次和热度 | OpenCLI 按文案匹配视频，读取一级评论 |
| 小红书 `xiaohongshu` | 日榜话题、名次和热度 | OpenCLI 按标题匹配笔记，读取一级评论 |

榜单使用北京时间。小红书日榜来自 [China Trends](https://github.com/okdataapi/china-trends)，其余四个平台优先读取公开接口。

### 海外与订阅

以开源项目为例，GitHub 提供版本更新，X 记录开发者动态，Reddit 汇集用户反馈。订阅维护者的博客后，简报还可收录技术复盘和实现细节。

| 平台 | 桌面端填写示例 |
| --- | --- |
| X | 账号和关键词可分别填写，多项用逗号分隔。填入 Apify Token 后可开启热门回复，采集按 Apify 用量计费 |
| Reddit | 版块填 `technology, LocalLLaMA`，也可以另填用户名称 |
| GitHub | 仓库填 `astral-sh/uv`，留空读取 Trending |
| Hacker News | 打开开关，读取热门文章和评论 |
| RSS / Atom | 每行填一个公开订阅地址，例如 `https://simonwillison.net/atom/everything/` |
| Telegram | 填公开频道的用户名 |
| Bluesky | 填账号标识，例如 `bsky.app` |
| Mastodon | 填完整账号，例如 `mastodon@mastodon.social` |
| Google News、GDELT | 填新闻关键词，例如 `artificial intelligence` |

## 热度计算

「平台原榜」按来源分组，保留公开榜单的名次。账号和社区动态按发布时间排列。

「相对热度」按条目在各自参照组中的位置排序。比例越小，排名越靠前。点击条目可查看原始数值和参照组大小。

```mermaid
flowchart LR
    A["公开榜单"]
    B["社区帖子"]
    C["名次占比"]
    D["同组互动排名"]
    E["相对热度"]
    F["按时间发布的订阅"]
    G["最新动态"]
    A --> C
    B --> D
    C --> E
    D --> E
    F --> G
    classDef accent fill:#e3f0ff,stroke:#5389cb,color:#103867
    class E accent
```

| 来源 | 参照组 | 排序依据 |
| --- | --- | --- |
| 国内五张榜、GitHub Trending、Hacker News | 当前榜单前 50 位，短榜取实际榜长 | 原榜名次 ÷ 参照榜长 |
| X、Bluesky、Mastodon | 同账号、发布时长相近的动态 | 获赞或收藏数达到当前值的动态占比 |
| Reddit | 同版块、发布时长相近的帖子 | 得分达到当前值的帖子占比 |

桌面端用最近 30 天在本机观察到的帖子作比较，按发布后 1 小时以内、1 至 3 小时、3 至 6 小时、6 至 12 小时、12 至 24 小时分组。每组积累 10 条不同的帖子且互动数有差异时开始排名。同一帖子在同一时段重复出现时，更新原记录。并列项使用相同的比例，显示时向上取整。

「最新动态」按发布时间排列 RSS、频道消息、仓库发布以及样本仍在积累的帖子。简报的 0 至 10 分由各栏目的选稿规则决定。

## 通用接口

桌面端的「自定义」支持 OpenAI 兼容的 Chat Completions 接口。填写服务商给出的 Base URL、模型名和 API Key。系统凭据库按接口地址分别保存密钥。

![服务预设与简报规则](../assets/readme/settings.png)

在命令行中，将[国内配置](../../data/config.cn.json)复制为 `data/config.json`，将其中的 `ai` 替换为以下内容。已有个人配置时，直接编辑对应字段。

```json
{
  "ai": {
    "provider": "openai",
    "base_url": "https://api.example.com/v1",
    "model": "your-model-id",
    "api_key_env": "NEWSRADAR_API_KEY",
    "languages": ["zh"]
  }
}
```

将示例中的地址和模型名替换为服务商提供的值。在项目根目录的 `.env` 中设置 `NEWSRADAR_API_KEY`，运行 `uv run newsradar`。候选内容和评论交给选定的模型处理。将 `languages` 改为 `["zh", "en"]` 可同时生成中英文简报。

## 评论采集

「偏好设置」中可开启或关闭 B 站和 Reddit 的评论采集。X 的热门回复开关位于「信息源」的 X 账号设置中。

命令行用户安装 [OpenCLI](https://github.com/jackwener/opencli)，连接已登录的浏览器后，可在个人配置的 `sources` 中为各平台分别开启评论。下面的配置从微博热搜前两条中各选一条相关微博，摘选三条评论。

```json
{
  "weibo": {
    "enabled": true,
    "profile": "social-trends",
    "fetch_limit": 30,
    "comment_provider": "opencli",
    "comment_item_limit": 2,
    "fetch_comments": 3
  }
}
```

| 字段 | 用途 |
| --- | --- |
| `fetch_limit` | 每个平台读取的榜单条数，1 至 100 |
| `comment_provider` | `public` 读取 B 站公开评论，`opencli` 通过浏览器访问所选平台 |
| `comment_item_limit` | 从榜首开始读取评论的条目数，1 至 10 |
| `fetch_comments` | 每条作品的评论数，0 至 20，填 0 关闭 |

运行 `uv run newsradar-trends -c data/config.json` 可 预览新的榜单与评论。

<a id="八条简报"></a>

## 摄影旅行

准备摄影旅行时，可以优先关注实拍视频与旅行笔记。以下配置将 B 站和小红书的入选上限分别设为三条和两条，整份简报最多八条。将其应用到 `data/config.json` 的 `digest` 字段。

```json
{
  "digest": {
    "max_items": 8,
    "profile_order": ["social-trends"],
    "category_groups": {
      "weibo": {"categories": ["weibo"], "limit": 1},
      "zhihu": {"categories": ["zhihu"], "limit": 1},
      "bilibili": {"categories": ["bilibili"], "limit": 3},
      "douyin": {"categories": ["douyin"], "limit": 1},
      "xiaohongshu": {"categories": ["xiaohongshu"], "limit": 2}
    }
  }
}
```

`fetch_limit` 决定采集条数，`limit` 决定各组的入选上限。以 B 站为例，默认读取前 30 条，按评分筛选并合并重复话题后，这份配置保留得分最高的三条。评分门槛由 `processing.profile_settings.social-trends.threshold` 指定。

## 消息推送

在桌面端的「消息推送」中保存常用渠道。生成简报时可选「仅保存到本地」或「生成并推送」。

- **微信**　点击「扫码连接」，在手机上确认登录，再给机器人发送一条消息。打开微信推送并保存。
- **邮箱**　填写 SMTP 服务器、端口、发件邮箱、授权码和收件邮箱。QQ 邮箱可使用 `smtp.qq.com` 和端口 `465`。
- **群机器人**　选择飞书、企业微信、钉钉、Slack、Discord、Lark 或通用 Webhook，粘贴机器人地址并保存。

[完整配置](../configuration.md) · [自定义栏目](../profiles.md) · [投递模板](../configuration.md#webhook-notification) · [第三方许可](../../third_party/licenses/)

<!-- whats-new:start -->
- **[v0.1.0 — 五平台热榜与评论采集](../../CHANGELOG.md)**
<!-- whats-new:end -->

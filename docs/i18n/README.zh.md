# NewsRadar 中文指南

[**公开热榜**](https://batch-li.github.io/NewsRadar/) · [功能演示](https://batch-li.github.io/NewsRadar/demo/) · [桌面测试版](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml) · [项目首页](../../README.md)

**简体中文** · [English](README.en.md) · [日本語](README.ja.md) · [Français](README.fr.md)

## 网页热榜

网页每 30 分钟定时采集国内五个平台的公开榜单。点击标题可查看原榜名次、排名占比、采集或快照时间，以及来源链接。网页刷新读取已发布的最新榜单。「功能演示」单独展示示例简报和个性化选项。

## 桌面阅读

「今日热榜」汇集全部订阅。通过侧栏按平台浏览，或在右上角搜索关键词。点击标题可查看正文和评论。

[![今日热榜与国内外平台侧栏](../assets/readme/today.png)](https://batch-li.github.io/NewsRadar/demo/)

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

![热榜、订阅和评论按栏目评分，合并同一话题后生成简报，保存到本地并按设置推送](../assets/readme/digest-flow-zh.png)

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

在「信息源」中管理海外平台、社区和订阅。各平台可单独启用。

| 平台 | 订阅设置 |
| --- | --- |
| X | 按账号或关键词订阅，支持热门回复。使用独立的 Apify Token，按用量计费 |
| Reddit | 按版块或用户名订阅，支持评论采集 |
| GitHub | 指定仓库可跟踪版本发布，留空时读取 Trending |
| Hacker News | 热门文章和评论 |
| RSS / Atom | 每行填写一个公开订阅地址 |
| Telegram | 公开频道用户名 |
| Bluesky | 账号标识 |
| Mastodon | 包含实例域名的完整账号 |
| Google News、GDELT | 新闻关键词 |

## 热度计算

「平台原榜」按来源分组，保留公开榜单的名次。账号和社区动态按发布时间排列。

「相对热度」按条目在各自参照组中的位置排序。比例越小，排名越靠前。点击条目可查看原始数值和参照组大小。

![榜单名次和同组互动排名用于计算相对热度，订阅更新按时间排列](../assets/readme/ranking-zh.png)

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

命令行版在 `data/config.json` 的 `ai` 字段下配置模型，密钥由 `api_key_env` 指定的环境变量提供。`languages` 支持同时选择多种简报语言。

[模型配置](../configuration.md#ai-providers) · [国内平台配置](../../data/config.cn.json)

## 评论采集

「偏好设置」中可开启或关闭 B 站和 Reddit 的评论采集。X 的热门回复开关位于「信息源」的 X 账号设置中。

命令行版支持按平台配置评论来源和采集数量。[OpenCLI](https://github.com/jackwener/opencli) 通过已登录的浏览器读取评论。

| 字段 | 用途 |
| --- | --- |
| `fetch_limit` | 每个平台读取的榜单条数，1 至 100 |
| `comment_provider` | `public` 读取 B 站公开评论，`opencli` 通过浏览器访问所选平台 |
| `comment_item_limit` | 从榜首开始读取评论的条目数，1 至 10 |
| `fetch_comments` | 每条作品的评论数，0 至 20，填 0 关闭 |

## 简报选稿

`processing.profile_settings` 按栏目设定评分门槛和话题合并规则。`digest` 控制简报篇幅和栏目顺序。

| 字段 | 用途 |
| --- | --- |
| `threshold` | 栏目最低评分，范围为 0 至 10 分 |
| `topic_dedup` | 合并同一栏目内的重复话题 |
| `category_groups` | 将来源归入选稿组，分别设置入选上限 `limit` |
| `max_items` | 限制整份简报的总条数 |
| `profile_order` | 指定栏目排列顺序 |

## 消息推送

在桌面端的「消息推送」中保存常用渠道。生成简报时可选「仅保存到本地」或「生成并推送」。

- **微信**　点击「扫码连接」，在手机上确认登录，再给机器人发送一条消息。打开微信推送并保存。
- **邮箱**　填写 SMTP 服务器、端口、发件邮箱、授权码和收件邮箱。
- **群机器人**　选择飞书、企业微信、钉钉、Slack、Discord、Lark 或通用 Webhook，粘贴机器人地址并保存。

[完整配置](../configuration.md) · [自定义栏目](../profiles.md) · [投递模板](../configuration.md#webhook-notification) · [第三方许可](../../third_party/licenses/)

<!-- whats-new:start -->
- **[v0.1.0 — 五平台热榜与评论采集](../../CHANGELOG.md)**
<!-- whats-new:end -->

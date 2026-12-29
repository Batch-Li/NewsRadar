# NewsRadar · 全网热点观察站

[**在线预览**](https://batch-li.github.io/NewsRadar/)　·　[Windows 与 macOS 测试版](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml)　·　[中文指南](docs/i18n/README.zh.md)　·　[日本語](docs/i18n/README.ja.md)　·　[Français](docs/i18n/README.fr.md)

把微博、知乎、B 站、抖音和小红书的热榜放到一起，接着读 X、Reddit 和开发者社区里的讨论。选中感兴趣的来源，NewsRadar 就能把今天的热点和你长期追踪的订阅整理成一份中文简报。

[![NewsRadar 在线预览，左侧选择国内外信息源，右侧浏览热点和评论](docs/assets/readme/today.png)](https://batch-li.github.io/NewsRadar/)

## 从五张榜开始

最初想做的事情很简单。把微博、知乎、B 站和抖音的热榜排在一页上，省去来回切换应用的工夫。很快，清单里又添上了小红书。

每张榜取前十条，正好五十条。等这五十个标题真的排在眼前，才发现有些消息，看到标题就够了。有些得一直翻到评论区。

拿预览里的那张 8 GB 显卡来说。知乎上有人讨论家用电脑跑开源模型的实际表现，B 站有位 UP 主干脆录了整套安装过程。视频里第一轮对话很流畅。手边恰好也有这样一张卡的人，可能会把进度条拖回第六分钟，停在那张参数表上。

那几行小字里有个关键细节。作者用了 4 位量化版本，还把一部分计算交给了 CPU。评论里有人想看长对话时的显存占用，Reddit 上又有人贴出了一周的测试记录。

这也是 NewsRadar 把评论放在标题下面的缘由。下次刷到一段演示，可以先看看大家追着问了哪些细节，再决定要不要花二十分钟看完。

![B 站视频详情，正文下方展示评论摘选和赞数](docs/assets/readme/discussion.png)

## 两种排序

「平台原榜」把每个平台的内容放在一起，保留原来的名次、播放量、热度和赞数。「相对热度」则把在各自社区里表现突出的内容排到前面。

例如，微博一条热搜在 50 条里排第 3，显示为前 6%。Reddit 一篇帖子在同版块、发布时长相近的 100 篇帖子里排第 4，显示为前 4%。切到相对热度，这篇帖子就会排在那条热搜前面。点开任意一条，可以看到比较范围和原始数据。

[热度计算](docs/i18n/README.zh.md#热度计算) · [简报选稿](#每日简报)

## 桌面版

打开 [Desktop beta](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml)，进入最近一次成功的构建，在页面底部的 **Artifacts** 下载对应版本。

| 系统 | 测试包 | 启动方式 |
| --- | --- | --- |
| Windows x64 | `NewsRadar-Windows-x64-beta` | 解压后打开 `NewsRadar.exe` |
| macOS · Apple 芯片 | `NewsRadar-macOS-arm64-beta` | 展开 `NewsRadar.app.zip`，将应用拖到“应用程序” |
| macOS · Intel | `NewsRadar-macOS-Intel-beta` | 展开 `NewsRadar.app.zip`，将应用拖到“应用程序” |

打开应用就能看热榜。生成第一份简报只需三步。

1. 进入「偏好设置」，选择模型服务。DeepSeek、OpenAI 和通义千问已填好地址和模型名，粘贴 API Key 即可。接入其他 OpenAI 兼容服务时，选「自定义」，填写 Base URL、模型名和密钥。
2. 点击「测试连接」，保存设置。密钥由 macOS 钥匙串或 Windows 凭据管理器保管。
3. 回到「今日热榜」，点击「生成简报」。当天的内容在「我的简报」里，之前生成的版本可以从「历史记录」打开。

![偏好设置中的通用模型接口、采集条数和评分门槛](docs/assets/readme/settings.png)

## 信息源

在侧栏选择平台可以单独浏览。想订阅新账号、换一个社区或者添加博客，在「信息源」里编辑即可。

| 国内平台 | 热榜 | 评论 |
| --- | --- | --- |
| 微博 | 热搜词、排名和热度 | 搜索命中热词的微博，读取原帖讨论 |
| 知乎 | 热榜问题、问题摘录和热度 | 读取默认排序下首个回答的评论 |
| B 站 | 全站视频排行、UP 主、简介和播放量 | 直接读取上榜视频的公开评论 |
| 抖音 | 热点话题、排名和热度 | 根据话题匹配视频，读取视频评论 |
| 小红书 | 热点日榜、排名和热度 | 根据笔记标题匹配话题，读取笔记评论 |

国内配置默认取 B 站前三个视频的评论，每个视频摘选三条。其余四个平台可在[命令行配置](docs/i18n/README.zh.md#评论采集)中启用 [OpenCLI](https://github.com/jackwener/opencli)。小红书日榜和其他平台的备用榜单来自 [China Trends](https://github.com/okdataapi/china-trends)。

| 海外平台与订阅 | 可以追踪的内容 |
| --- | --- |
| X | 账号动态、关键词、热门回复。采集使用独立的 Apify Token |
| Reddit | 版块热帖、用户发帖和评论 |
| GitHub | Trending 热门项目、指定仓库的新版本 |
| Hacker News | 热门文章和开发者讨论 |
| RSS / Atom | 博客、专栏和网站更新 |
| Telegram | 公开频道消息 |
| Bluesky、Mastodon | 公开账号动态 |
| Google News、GDELT | 关键词新闻和事件报道 |

[更多来源配置](data/config.example.json)里还有 GitHub 用户动态、Mastodon 话题标签等用法。关注股票和公司动态时，可以在命令行配置 [OpenBB 自选股](docs/configuration.md#openbb-financial-news)。

## 每日简报

回到那张显卡。看热榜时，视频、提问和讨论各有一个位置。读简报时，可以把同一话题交给同一套规则处理，集中看测试条件和结果。开发者写的性能复盘则放进技术博客栏，留到有空时细读。

![示例简报里的本地推理实测和社区讨论](docs/assets/readme/digest.png)

[国内平台配置](data/config.cn.json)从每张榜读取 10 条，按[热点评分规则](profiles/social-trends/analysis.md)留下 5 分及以上的候选。同一栏目里有多条内容在讲同一件事时，NewsRadar 保留得分最高的一条，把其余材料和评论合进来。最后，每个平台最多入选 3 条。

如果这几天在挑相机，想多看一些实拍视频和出行笔记，可以把八个位置里的三个给 B 站，两个给小红书，另外三个平台各留一个。[八条简报](docs/i18n/README.zh.md#八条简报)里有对应的配置。

### 栏目与选稿

每个栏目都有一套独立的选稿标准和写作规则，项目里叫作 Profile。

| 栏目 | 阅读重点 | 规则 |
| --- | --- | --- |
| 社交平台热点 | 上榜话题、原帖内容与评论分歧 | [social-trends](profiles/social-trends/) |
| 科技新闻 | 本次进展、前因后果和影响 | [tech-news](profiles/tech-news/) |
| 技术博客 | 作者遇到的难题、解决过程和可借鉴的做法 | [tech-blog](profiles/tech-blog/) |
| 科学研究 | 研究结论与证据强度 | [science-news](profiles/science-news/) |
| 财经新闻 | 公司与市场的变化、直接影响 | [finance-news](profiles/finance-news/) |
| AI 创作选题 | 新进展里值得展开讲的细节 | [ai-creator](profiles/ai-creator/) |
| 模拟飞行 | 软硬件更新对实际飞行体验的影响 | [flightsim-news](profiles/flightsim-news/) |

比如你喜欢读故障复盘，可以在 [analysis.md](profiles/tech-blog/analysis.md) 里给带有排查过程的文章更高的分数，再到 [enrichment.md](profiles/tech-blog/enrichment.md) 里写下希望保留的细节。作者试过哪些办法、哪一行日志让他改变了排查方向，都可以写进去。下次从源码运行时，新规则就会生效。

### 消息推送

在桌面侧栏打开「消息推送」，配置收件地址或连接机器人。生成简报时，选择「仅保存到本地」或「生成并推送」。

| 渠道 | 设置 |
| --- | --- |
| 微信 | 扫码连接 iLink 机器人，发送一条消息完成绑定 |
| 邮箱 | 填入 SMTP 服务器、发件邮箱、授权码和收件人 |
| 飞书、企业微信、钉钉 | 选择群机器人平台，粘贴 Webhook 地址 |
| Slack、Discord、Lark 和通用 Webhook | 选择对应的平台与接收地址 |

[投递设置](docs/configuration.md#webhook-notification) · [邮件订阅](docs/configuration.md#email-subscription) · [微信推送](docs/configuration.md#wechat-notification)

## 命令行

准备 Python 3.11.5 或更高版本和 [uv](https://github.com/astral-sh/uv)。运行下面的命令，终端会按平台列出热榜、原文链接和评论摘选。

```bash
git clone https://github.com/Batch-Li/NewsRadar.git
cd NewsRadar
uv run newsradar-trends
```

用 `uv run newsradar-trends > trends.md` 可以直接保存这份榜单。生成 AI 简报时，在项目根目录的 `.env` 里设置 `DEEPSEEK_API_KEY`，运行国内版示例。

```bash
uv run newsradar -c data/config.cn.json
```

该示例使用 DeepSeek Flash 处理候选内容和评论，按模型用量计费。文件保存在 `data/summaries/newsradar-YYYY-MM-DD-zh.md`。换用其他模型可参考[通用接口](docs/i18n/README.zh.md#通用接口)。

想自己搭配信息源，运行配置向导，输入“国内热榜”“机器学习”等兴趣关键词，逐项选择订阅。向导会把设置写到 `data/config.json`。

```bash
uv run newsradar-wizard
uv run newsradar
```

## 扩展

- [自定义栏目](docs/profiles.md) · [全文提取](docs/extractors.md) · [往期检索](docs/profiles.md#historical-news-search)
- [Agent Skill](docs/agent-skill.md) 让助手配置订阅和投递。[MCP 服务](src/mcp/README.md) 支持分步采集、筛选和生成简报。
- [配置手册](docs/configuration.md) · [开发指南](CONTRIBUTING.md) · [第三方许可](third_party/licenses/)

## 版本记录

<!-- whats-new:start -->
- **[v0.1.0 — 五平台热榜与评论采集](CHANGELOG.md)**
<!-- whats-new:end -->

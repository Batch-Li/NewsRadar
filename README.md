# 追闻 · NewsRadar · 全网热点观察站

[**公开热榜**](https://batch-li.github.io/NewsRadar/) · [功能演示](https://batch-li.github.io/NewsRadar/demo/)　·　[下载](https://github.com/Batch-Li/NewsRadar/releases/tag/v0.5.0)　·　[中文指南](docs/i18n/README.zh.md)

**简体中文** · [English](docs/i18n/README.en.md) · [日本語](docs/i18n/README.ja.md) · [Français](docs/i18n/README.fr.md)

追闻是一款适用于 Windows、macOS 和 Android 的个人新闻阅读器。它汇集国内外热榜、社区讨论与订阅更新，按自定义规则筛选内容，生成每日简报并推送到指定渠道。

[![清晨，工程师在临湖的工作室阅读简报，远处是山间天文台](docs/assets/readme/observatory.png)](https://batch-li.github.io/NewsRadar/)

## 关注与阅读

「今日」按事件整理各平台的报道，点开可查看原始标题、译文、时间线和出处。「热榜」保留各平台的原始排名。「新增」跟随榜单变化，「未读」跟随阅读记录。

在「关注」中添加关键词，按人物、产品或话题分组。可以暂停提醒、减少推荐、屏蔽关键词，也可以拆分误合并的报道。星标内容保存在「我的 → 收藏」。

生成简报前可选择未分析、未读、关注、当前筛选或手选条目。推送前可编辑正文并核对接收渠道。在「我的」中查看模型调用次数和用量，设置每日预算、晨晚报和关注提醒。晨晚报按本地时间整理公开榜单，桌面端在应用运行时执行，Android 由系统调度。

「今日」、热榜和本地速览会显示来源提供的短摘要。关注词默认在本机匹配原题、译文和摘要。

在「关注 → 管理 → 编辑」中，可为每个词分别勾选微博、知乎、B 站、抖音、百度、今日头条和央视网。保存和刷新时，桌面版与 Android 版向所选平台检索相关内容。轻点平台名可筛选结果。平台要求登录或验证时，点对应按钮完成操作。静音后暂停检索，网页版在本地匹配。

## 事件追踪

从「今日」或「关注」进入「事件追踪」，为同一主题设置优先词。后续报道按关注方向和阅读进度排列，原文、日期和已读位置保存在本机。

Android 支持从其他应用选中文字补读前情，也可通过系统分享收录报道。先在本机查阅，补查公开报道时再确认平台和关键词。打开「续读简报」即可对照进展与此前报道，分享前可核对已经读过的后续。

在「事件追踪 → 报道回放」体验离线阅读。回放使用公开报道转述，与个人记录分开。

## 公开热榜

[网页版](https://batch-li.github.io/NewsRadar/)默认展示微博、知乎、B 站、抖音、百度热搜和今日头条六张榜单。GitHub Actions 计划每 30 分钟采集一次。首页显示标题、来源摘要、排名和榜单时间，支持跨平台搜索和跳转来源。各平台分别标明采集时间或快照时间，统一使用北京时间。

桌面版启动或刷新时直接采集所选来源。条目详情包含内容摘要、互动数据和评论摘选。独立的[功能演示](https://batch-li.github.io/NewsRadar/demo/)使用示例数据，可体验订阅、简报和推送设置。

<details>
<summary>详情界面</summary>

![详情界面](docs/assets/readme/discussion.png)

</details>

## 热度排序

「平台原榜」按来源分组，保留各平台的名次、播放量、热度和赞数。「相对热度」按条目在各自参照组中的位置排序。

![榜单名次和同组互动排名用于计算相对热度，订阅更新按时间排列](docs/assets/readme/ranking-zh.png)

公开榜单按原始名次和参照榜长计算排名占比。社区帖子按账号或版块分组，比较发布时长相近的帖子。占比越小，排序越靠前。按时间发布的订阅列入「最新动态」。

[热度计算](docs/i18n/README.zh.md#热度计算) · [简报选稿](#每日简报)

## 下载

| 平台 | 安装包 | 安装方式 |
| --- | --- | --- |
| Windows x64 | [EXE](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-Windows-x64-Setup.exe) | 运行安装程序 |
| Mac · Apple 芯片 | [DMG](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-macOS-arm64.dmg) | 将 NewsRadar 拖入「应用程序」 |
| Mac · Intel | [DMG](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-macOS-Intel.dmg) | 将 NewsRadar 拖入「应用程序」 |
| Android 8.0 及以上 | [APK](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-Android.apk) · [备用下载](https://batch-li.github.io/NewsRadar/downloads/NewsRadar-Android.apk?v=0.5.0) | 打开 APK 安装 |

[源码](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-0.5.0-Source.zip) · [校验文件](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/SHA256SUMS.txt) · [版权说明](COPYRIGHT.md)

Android 版可在「我的 → 检查更新」下载新版。打开应用时每天自动检查一次。首次更新时，按系统提示允许追闻安装应用，再确认安装。原有订阅、密钥和简报保留在手机上。下载中断时自动切换线路，也可从同一面板打开浏览器下载。

## 本地速览

打开「本地速览」可按来源阅读标题、摘要和原文，复制为 Markdown。桌面和 Android 版还可保存速览，在历史记录中按日期、正文或类型检索。速览在本机生成，无需模型密钥。

「新增」按平台筛选最近一次换榜时新进入榜单的条目。切换到「平台原榜」可查看名次变化。刷新后继续从当前条目阅读。

选中平台后，点击热榜右上角的刷新按钮即可单独更新。也可以在「来源状态」中逐个刷新，查看各平台的采集时间。切回「全部」可刷新所有已启用的来源。

Android 版优先从各平台直接获取六张默认榜单。海外平台支持公开热榜和自定义订阅。

[![NewsRadar 在线预览，左侧选择国内外信息源，右侧浏览热点和评论](docs/assets/readme/today.png)](https://batch-li.github.io/NewsRadar/demo/)

## AI 简报

首次生成 AI 简报时，按以下步骤配置模型。

1. 在「偏好设置」中选择模型服务。DeepSeek、OpenAI 和通义千问已预设接口地址和模型名，填写 API Key 即可。接入其他 OpenAI 兼容服务时，选择「自定义」，填写 Base URL、模型名和密钥。
2. 点击「测试连接」，保存设置。密钥由 macOS 钥匙串或 Windows 凭据管理器保管，Android 版使用系统密钥库加密保存。
3. 桌面版在「今日」中点击「生成简报」。Android 版从底部进入「简报」，点击「后台分析」。分析期间可继续阅读或切换应用，完成后可从通知打开简报。在「历史记录」中可检索每日简报与本地速览。

### 个性化

在「偏好设置」中选择内容量，也可分别调整读取上限和入选上限。最低评分独立设置，切换档位时保持不变。

| 内容量 | 每个来源读取上限 | 每个来源入选上限 |
| --- | ---: | ---: |
| 精简 | 10 条 | 3 条 |
| 标准（默认） | 30 条 | 6 条 |
| 扩展 | 50 条 | 12 条 |

<details>
<summary>模型与个性化设置</summary>

![偏好设置中的通用模型接口、采集条数和评分门槛](docs/assets/readme/settings.png)

</details>

## 信息源

桌面版在侧栏切换平台，Android 版在热榜上方横滑选择。两端默认开启与网页版相同的六张国内榜单。应用升级时只替换旧版默认列表，保留自定义列表。

| 国内平台 | 热榜 | 评论 |
| --- | --- | --- |
| 微博 | 热搜词、排名和热度 | 搜索命中热词的微博，读取原帖讨论 |
| 知乎 | 热榜问题、问题摘录和热度 | 读取默认排序下首个回答的评论 |
| B 站 | 全站视频排行、UP 主、简介和播放量 | 直接读取上榜视频的公开评论 |
| 抖音 | 热点话题、排名和热度 | 根据话题匹配视频，读取视频评论 |
| 百度热搜 | 热搜词和排名，点击查看百度搜索结果 | 不采集 |
| 今日头条 | 热点标题和排名，点击打开话题页或原文 | 不采集 |

国内配置默认从 B 站排名前三的视频各摘选最多三条评论。微博、知乎和抖音可在[命令行配置](docs/i18n/README.zh.md#评论采集)中启用 [OpenCLI](https://github.com/jackwener/opencli)。[China Trends](https://github.com/okdataapi/china-trends) 提供微博、知乎、B 站和抖音的备用榜单。

桌面版和 Android 版首次启动时，默认开启 X 全球趋势、Reddit 热门帖子、GitHub Trending 和 Hacker News。如需重新开启这四张海外榜单，在「信息源」中点击「开启四个热榜」并保存。

首次开启自动翻译后，每次刷新都会将海外公开热榜的新标题译为中文。顶部翻译按钮可切回原文。自定义订阅保留手动翻译，单条详情也可打开 Google 翻译。

在「偏好设置 → 海外翻译」切换翻译方式。自动翻译使用已连接的模型，按接口用量计费。

| 海外平台与订阅 | 订阅内容 |
| --- | --- |
| X | [Trends24](https://trends24.in/) 全球趋势。Android 可订阅 RSS，桌面版可用 Apify 按账号或关键词采集，按用量计费 |
| Reddit | 热门帖子。自定义版块，桌面版支持用户动态和评论 |
| GitHub | Trending 热门项目、指定仓库的新版本 |
| Hacker News | 热门文章和开发者讨论 |
| RSS / Atom | 博客、专栏和网站更新 |
| Telegram | 公开频道消息 |
| Bluesky、Mastodon | 公开账号动态 |
| Google News、GDELT | 关键词新闻和事件报道 |

[多来源配置](data/config.example.json)涵盖 GitHub 用户动态、Mastodon 话题标签等订阅方式。命令行还支持通过 [OpenBB 自选股](docs/configuration.md#openbb-financial-news)追踪股票和公司动态。

## 每日简报

追闻按栏目为候选内容评分，过滤低于门槛的条目。同一栏目中，涉及同一事件的材料和评论合并至得分最高的条目。入选内容按栏目生成摘要，支持本地归档、历史检索和 Markdown 导出。

![热榜、订阅和评论按栏目评分，合并同一话题后生成简报，保存到本地并按设置推送](docs/assets/readme/digest-flow-zh.png)

[国内平台配置](data/config.cn.json)默认从每张榜单读取最多 30 条，按[热点评分规则](profiles/social-trends/analysis.md)保留 5 分及以上的内容。每个平台最多入选 6 条。命令行支持设置[分组上限和简报总量](docs/i18n/README.zh.md#简报选稿)。

<details>
<summary>简报界面</summary>

![简报界面](docs/assets/readme/digest.png)

</details>

### 栏目与选稿

每个栏目使用一套独立的选稿标准和写作规则（Profile）。

| 栏目 | 阅读重点 | 规则 |
| --- | --- | --- |
| 社交平台热点 | 上榜话题、原帖内容与评论分歧 | [social-trends](profiles/social-trends/) |
| 科技新闻 | 本次进展、前因后果和影响 | [tech-news](profiles/tech-news/) |
| 技术博客 | 作者遇到的难题、解决过程和可借鉴的做法 | [tech-blog](profiles/tech-blog/) |
| 科学研究 | 研究结论与证据强度 | [science-news](profiles/science-news/) |
| 财经新闻 | 公司与市场的变化、直接影响 | [finance-news](profiles/finance-news/) |
| AI 创作选题 | 适合深入报道的新进展 | [ai-creator](profiles/ai-creator/) |
| 模拟飞行 | 软硬件更新对实际飞行体验的影响 | [flightsim-news](profiles/flightsim-news/) |

每个栏目的 `analysis.md` 定义评分标准，`enrichment.md` 指定摘要的结构和内容。相关文件位于 [profiles](profiles/) 目录。

### 消息推送

在桌面侧栏打开「消息推送」，配置收件地址或连接机器人。Android 版从「我的」进入「消息推送」配置群机器人。生成简报时，选择「生成并保存」或「生成并推送」。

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

命令默认按 `data/config.cn.json` 读取六张国内榜单。运行 `uv run newsradar-trends > trends.md` 可将榜单保存为 Markdown 文件。

生成 AI 简报时，在项目根目录的 `.env` 中设置 `DEEPSEEK_API_KEY`，加载国内平台配置。

```bash
uv run newsradar -c data/config.cn.json
```

默认模型为 DeepSeek Flash，按用量计费。文件保存在 `data/summaries/newsradar-YYYY-MM-DD-zh.md`。换用其他模型可参考[通用接口](docs/i18n/README.zh.md#通用接口)。

配置向导支持按关键词查找信息源，将订阅和模型设置保存到 `data/config.json`。

```bash
uv run newsradar-wizard
uv run newsradar
```

[每日任务](scripts/daily-run.sh)读取最近 24 小时的内容，生成本地简报并按设置投递。导出 Jekyll 文章时可加 `--export-pages`，文件写入 `docs/_posts/`。

## 扩展

- [自定义栏目](docs/profiles.md) · [全文提取](docs/extractors.md) · [往期检索](docs/profiles.md#historical-news-search)
- [Agent Skill](docs/agent-skill.md) 让助手配置订阅和投递。[MCP 服务](src/mcp/README.md) 支持分步采集、筛选和生成简报。
- [数据与隐私](docs/i18n/README.zh.md#数据与隐私) · [配置手册](docs/configuration.md) · [开发指南](CONTRIBUTING.md)

## 版本记录

<!-- whats-new:start -->
- **[v0.5.0 — 事件追踪与单独刷新](CHANGELOG.md)**
- **[v0.4.0 — 百度热搜与今日头条](CHANGELOG.md)**
- **[v0.3.3 — 热榜刷新与采集时间](CHANGELOG.md)**
- **[v0.3.2 — 多平台关键词检索](CHANGELOG.md)**
- **[v0.3.1 — 关注检索与来源摘要](CHANGELOG.md)**
- **[v0.3.0 — 关注与阅读](CHANGELOG.md)**
- **[v0.2.3 — 新增筛选与 Android 备用下载](CHANGELOG.md)**
- **[v0.2.2 — 海外热榜与中文翻译](CHANGELOG.md)**
- **[v0.2.1 — 应用内更新、后台分析与来源刷新](CHANGELOG.md)**
- **[v0.2.0 — 四端安装包与本地速览](CHANGELOG.md)**
- **[v0.1.0 — 热榜与评论采集](CHANGELOG.md)**
<!-- whats-new:end -->

© 2026 [Batch-Li](https://github.com/Batch-Li/NewsRadar)

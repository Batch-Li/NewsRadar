# 信息源预设与数据流

配置向导根据兴趣词匹配领域、标签及别名，合并重复候选。用户选定后，向导把订阅写入本地配置。后续采集直接读取这份配置，预设更新不会自动改变已有订阅。

向导可从 `NEWSRADAR_API_URL` 指定的服务请求 `/api/presets`，也能读取仓库内的 [预设目录](../data/presets.json)。设置 `NEWSRADAR_OFFLINE=1` 可跳过远程预设查询。这个开关只针对预设，采集新闻和调用远程模型仍需联网。

## 国内热榜

用 `uv run newsradar-trends -c data/config.cn.json` 查看榜单，输出为 Markdown。若需要按主题选稿并生成简报，使用同一份配置执行 `uv run newsradar -c data/config.cn.json`。后者需配置模型，并会执行已启用的投递任务。榜单来源、备用数据及评论设置见[采集说明](configuration.md#chinese-social-charts)。

# 信息源预设与数据流

[配置向导](../src/setup/wizard.py)读取 [本地预设](../data/presets.json)，用中英文关键词匹配感兴趣的主题。使用自建预设服务时，可通过环境变量 `NEWSRADAR_API_URL` 指定服务地址。向导会读取该地址的 `/api/presets`，服务不可用时回到本地预设。设置 `NEWSRADAR_OFFLINE=1` 可跳过远程预设请求。

## 国内热榜

运行 `uv run newsradar-trends` 直接使用[国内平台配置](../data/config.cn.json)。平台采集器并行读取公开榜单，备用数据在一次运行内共享。评论读取范围由各平台的配置单独控制。

预览命令将 Markdown 写到标准输出。运行 AI 简报时，模型会收到候选条目的内容与采集到的评论。投递渠道单独配置，详情见[配置说明](configuration.md)。

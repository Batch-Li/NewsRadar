# 参与 NewsRadar 开发

遇到故障时，请先记录版本、系统、入口和复现步骤。例如，说明某个订阅源在命令行有结果，桌面端却为空，并附上两端采用的时间范围。一般问题可在 [Issues](https://github.com/Batch-Li/NewsRadar/issues) 中检索或新建。涉及隐私泄露或安全风险时，请走[私下报告流程](SECURITY.md)。

## 准备环境

在仓库根目录使用 Python 3.11.5 或更高版本及 uv。以下命令安装开发依赖，并离线测试配置向导的预设匹配。

```sh
uv sync --locked --extra dev
uv run --locked --offline pytest -q tests/test_presets.py
```

根据改动选择对应测试。涉及多个模块时，可用 `uv run --locked --offline pytest -q` 运行 Python 测试集。`--offline` 只限制 uv 获取依赖。测试中的网络请求应使用本地样本和模拟响应，配置、订阅名单及输出都写入临时目录。

## 选择验证方式

- **信息源**　用公开数据构造最小样本，检查正常条目、缺失字段和空结果。时间窗口边界需要固定时间和时区。
- **分析与日报**　用同一批样本比较分类、评分和最终入选结果。调整规则时说明会影响哪些[处理主题](docs/profiles.md)。
- **设置与推送**　保持已有配置可读，同步更新[配置示例](data/config.example.json)和[配置说明](docs/configuration.md)。检查关闭推送时不会对外发送消息。

## 发起合并请求

一个请求集中解决一个问题。标题示例为 `fix(rss): 保留没有作者信息的文章`。不兼容改动在范围后加 `!`，正文写明受影响的配置和迁移方法。

按[合并请求模板](.github/pull_request_template.md)说明用户看到的变化、实际执行的检查及未验证的部分。若借助 AI，请注明工具和人工核实范围。提交前检查差异和附件，移除个人配置、登录信息与真实收件人。引入第三方材料时核实使用条件并保留归属信息，参见[版权说明](COPYRIGHT.md)。

参与讨论和评审时请遵守[社区行为准则](CODE_OF_CONDUCT.md)。

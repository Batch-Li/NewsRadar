# 开发指南

NewsRadar 使用 Python 3.11.5 及以上版本和 uv。在仓库根目录运行以下命令。

```bash
uv sync --locked --extra dev
uv run --locked --extra dev pytest
```

- 新增信息源时，在 `src/models.py` 中定义配置和注册项，在 `src/scrapers/` 实现采集，再接入 `SourceCollector`。用离线样例覆盖正常返回、空结果和单源失败。
- 加工规则放在 [profiles](profiles/) 中。每个目录包含匹配条件、评分规则和摘要格式，筛选阈值及条数上限由运行配置决定。
- 修改命令或配置时同步更新文档和相应测试。保留各语言 README 中的版本标记，供发布脚本使用。
- 不提交个人配置、浏览器状态、抓取记录、访问凭证或模型密钥。涉及隐私的问题按 [安全说明](SECURITY.md) 私下报告。

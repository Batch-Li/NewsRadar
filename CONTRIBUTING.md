# 开发指南

NewsRadar 使用 Python 3.11.5 及以上版本和 uv。在仓库根目录运行以下命令。

```bash
uv sync --locked --extra dev
uv run --locked --extra dev pytest
node --test tests/reader.test.cjs
```

- 新增信息源时，在 `src/models.py` 中定义配置和注册项，在 `src/scrapers/` 实现采集，再接入 `SourceCollector`。用离线样例覆盖正常返回、空结果和单源失败。
- 加工规则放在 [profiles](profiles/) 中。每个目录包含匹配条件、评分规则和摘要格式，筛选阈值及条数上限由运行配置决定。
- 修改命令或配置时同步更新文档和相应测试。保留各语言 README 中的版本标记，供发布脚本使用。
- 不提交个人配置、浏览器状态、抓取记录、访问凭证或模型密钥。涉及隐私的问题按 [安全说明](SECURITY.md) 私下报告。

## 桌面端与预览

在 Windows 或 macOS 上运行 `uv sync --locked --extra dev`，再安装桌面依赖。

```bash
uv pip install -r desktop/requirements.txt
uv run --no-sync python -m desktop.launch
```

运行 `uv run --no-sync python desktop/build.py` 构建当前系统的安装包。Windows 需安装 Inno Setup 6，macOS 使用系统自带的磁盘映像工具。Desktop installers 工作流可选择单个平台或全部构建。

`uv run python -m desktop.build --site` 从公开接口生成榜单，在 `dist/preview/demo/` 单独生成演示页面。

## Android

使用 JDK 17 和 Android SDK 35。在 `android/` 目录运行 `./gradlew assembleRelease`，Windows 使用 `gradlew.bat assembleRelease`。未签名 APK 位于 `android/build/outputs/apk/release/`。使用本机专用密钥签名，私钥和密码保留在仓库外。


## 发布

版本号取自 `pyproject.toml`。合并发布 PR 后，工作流创建草稿。将同一提交构建的三个桌面安装包、已签名的 APK、`git archive` 导出的源码 ZIP 和 `SHA256SUMS.txt` 上传到草稿。使用 `python3 scripts/release.py verify-assets <安装包目录>` 核对文件、提交号与 SHA-256，完成安装验收后再发布。

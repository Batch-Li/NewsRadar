# Twitter / X Cookie 配置指南（Playwright 模式）

仅在需要读取自己有权访问的账号时间线时使用此模式。查看公开趋势可直接设 `sources.twitter.mode` 为 `trends`。关键词检索和热门回复扩展使用 [Apify 模式](configuration.md#twitter)。

## 1. 安装依赖

在仓库根目录执行以下命令。第二条会下载 Playwright 使用的 Chromium。

```sh
uv sync --extra twitter
uv run --extra twitter playwright install chromium
```

## 2. 获取 Cookie

登录 [X](https://x.com) 后，确认同一浏览器能打开目标用户的时间线。仅使用自己的已授权会话。Cookie 具有登录凭证的权限，请勿粘贴到对话、工单、代码仓库或在线转换工具。

### 方法一：浏览器扩展（推荐）

如果浏览器已有可信、获准使用的导出工具，选择当前站点，按 JSON 数组导出。限制工具的站点权限，只保留 X 所需的 Cookie。不要导出其他网站的登录数据。

### 方法二：开发者工具

在浏览器开发者工具的「应用」或「存储」面板中选择当前站点的 Cookie。按浏览器显示的名称、域名、路径和安全属性在本机整理 JSON。检查登录相关项是否齐全，常见名称包括 `auth_token`、`ct0` 和 `twid`。下例仅展示单项结构，不能直接登录。

```json
[
  {
    "name": "auth_token",
    "value": "<仅在本地填写>",
    "domain": ".x.com",
    "path": "/",
    "secure": true,
    "httpOnly": true
  }
]
```

## 3. 配置文件

将会话文件存入仅本人可读的目录。默认目录为 `data`，默认匹配 `x_cookies_*.json`，例如 `data/x_cookies_1.json`。运行目录会影响相对路径，定时任务建议填写绝对路径。在 `data/config.json` 的 `sources` 中加入以下配置，替换示例用户名。

```json
{
  "twitter": {
    "enabled": true,
    "mode": "playwright",
    "users": ["example_user"],
    "fetch_limit": 8,
    "cookie_dir": "data",
    "cookie_file_pattern": "x_cookies_*.json",
    "profile": "tech-news"
  }
}
```

从仓库根目录运行 `uv run --extra twitter newsradar -c data/config.json`。这个命令会执行完整采集和分析，并触发已启用的投递。首次检查前先关闭投递，只保留一个测试目标。

## 4. 多账号轮询（防封策略）

一个 JSON 文件只存一个会话。配置多个已获授权的会话时，程序会读取匹配的文件，记录格式异常的文件，并继续尝试可用会话。文件编号用于定位错误。轮换会话无法保证账号可用，遇到访问限制应暂停采集，按平台提示处理。

## 5. 代理配置（可选）

如所在网络要求代理，可在启动进程的环境中配置 `PROXY`、`https_proxy`、`http_proxy` 或 `all_proxy`。保持浏览器和采集任务的网络设置一致。避免在共享命令或日志中记录代理凭证。

## 6. 注意事项

- 只在受信任的设备保存会话文件，并限制目录和文件权限。自定义路径还需检查版本控制和云同步范围。
- 登录状态可能因退出、验证或安全设置变化而失效。发现泄露时，应先在平台撤销相应会话。
- 采集结果可能包含账号内容。运行前检查模型服务和简报接收人。

## 7. 故障排除

| 现象 | 检查方法 |
| --- | --- |
| 找不到 Chromium | 在运行任务的同一系统账号下执行安装命令。 |
| 找不到会话文件 | 检查当前目录、文件权限和通配符。 |
| 报告 `cookie_file_1` 等错误 | 检查对应文件是否为合法 JSON 数组，字段值是否为字符串。 |
| 浏览器跳转至登录页 | 在自己的浏览器中确认登录状态，再更新本地会话。 |
| 时间线可见但没有新条目 | 检查 `users`、时间窗口及用户近期发文。仅填写 `keywords` 不会启动账号采集。 |

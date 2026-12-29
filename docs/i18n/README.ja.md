# NewsRadar 日本語ガイド

微博、知乎、Bilibili、抖音、小紅書のランキングをまとめて確認できます。Python 3.11.5 以上と uv を用意し、リポジトリのルートで `uv run newsradar-trends` を実行すると、API キーなしで一覧を表示できます。

[設定例](../../data/config.cn.json)の `ai.languages` を `["ja"]` に変更すると、日本語で要約を生成できます。既定の DeepSeek を使用する場合は、環境変数 `DEEPSEEK_API_KEY` を設定して `uv run newsradar -c data/config.cn.json` を実行してください。モデルの利用には料金がかかります。

[プロジェクト概要](../../README.md) · [設定](../configuration.md) · [第三者ライセンス](../../third_party/licenses/)

<!-- whats-new:start -->
- **[v0.1.0 — ランキングとコメント](../../CHANGELOG.md)**
<!-- whats-new:end -->

# NewsRadar · 毎日のニュースダイジェスト

[**オンラインデモ**](https://batch-li.github.io/NewsRadar/) · [Windows・macOS ベータ版](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml) · [設定リファレンス](../configuration.md)

[简体中文](../../README.md) · [English](README.en.md) · **日本語** · [Français](README.fr.md)

NewsRadar では、微博、知乎、Bilibili、抖音、小紅書のランキングと、X や Reddit での議論をまとめて読めます。普段から読んでいるブログや開発を追っているリポジトリを登録すると、その日の話題と一緒にダイジェストに掲載されます。

[![山あいの湖と天文台を望む部屋で、朝のダイジェストを読むエンジニア](../assets/readme/observatory.png)](https://batch-li.github.io/NewsRadar/)

## 5 つのランキング

NewsRadar の出発点は、微博、知乎、Bilibili、抖音のランキングを 1 ページに並べることでした。そこに小紅書が加わり、各サイトの上位 10 件、合わせて 50 件の見出しを一覧できるようになりました。

見出しを追うだけで、その日の話題はひと通りつかめます。一方、記事や動画をじっくり見るかどうかを決めるときは、コメント欄の一言が参考になることもあります。

デモに登場するのは、ビデオメモリが 8 GB のグラフィックボードです。知乎では家庭用 PC でオープンモデルを動かしたときの性能が話題になり、Bilibili には導入手順の動画が投稿されました。最初のやり取りは軽快です。動作条件が分かるのは、再生開始から 6 分後に映る設定表です。

投稿者が選んだのは 4 ビット量子化モデルで、計算の一部を CPU に振り分けていました。コメント欄には、会話が長くなったときのメモリ使用量も見たいという声が寄せられます。Reddit には、別の利用者が 1 週間分の測定記録を公開しています。

NewsRadar が見出しの下にコメントを添えるのは、こうした手がかりを動画の再生前に読めるようにするためです。

![Bilibili の動画の概要とコメントの抜粋](../assets/readme/discussion.png)

## 2 つの表示順

**サービス別**（平台原榜）では、元の順位や再生回数、いいね数をサービスごとに確認できます。**相対人気度**（相对热度）では、それぞれの比較対象の中で上位に入る投稿から順に表示します。項目を開くと、比較対象の件数と元の数値が分かります。

```mermaid
flowchart LR
    A["公開ランキング"]
    B["コミュニティの投稿"]
    C["順位 ÷ 集計件数"]
    D["同じ条件の投稿と比較"]
    E["相対人気度"]
    F["時系列のフィード"]
    G["新着情報"]
    A --> C
    B --> D
    C --> E
    D --> E
    F --> G
    classDef accent fill:#e3f0ff,stroke:#5389cb,color:#103867
    class E accent
```

例えば、微博で 50 件中 3 位の検索語は上位 6% です。Reddit の同じコミュニティで、投稿後の経過時間が近い 100 件のうち 4 位に入った投稿は上位 4% です。相対人気度順では、Reddit の投稿が先に表示されます。

公開ランキングの集計対象は上位 50 件です。50 件に満たない場合は全件を使います。X、Bluesky、Mastodon は同一アカウントの反応数、Reddit は同一コミュニティのスコアを比較します。デスクトップ版では直近 30 日間の記録を投稿後の経過時間で分類し、異なる投稿が 10 件以上集まり、反応数に差があるグループから順位を付けます。時系列のフィードは「新着情報」（最新动态）に並びます。

## デスクトップ版

[Desktop beta](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml) で直近の成功したビルドを開き、ページ下部の **Artifacts** からお使いの環境に合うファイルをダウンロードします。

| 環境 | パッケージ | 起動方法 |
| --- | --- | --- |
| Windows x64 | `NewsRadar-Windows-x64-beta` | 展開して `NewsRadar.exe` を開きます。 |
| Mac（Apple シリコン） | `NewsRadar-macOS-arm64-beta` | `NewsRadar.app.zip` を展開し、アプリを「アプリケーション」に移動します。 |
| Mac（Intel） | `NewsRadar-macOS-Intel-beta` | `NewsRadar.app.zip` を展開し、アプリを「アプリケーション」に移動します。 |

[![今日のランキングとサービス別のサイドバー](../assets/readme/today.png)](https://batch-li.github.io/NewsRadar/)

1. 「環境設定」（偏好设置）で DeepSeek、OpenAI、Qwen のいずれかを選び、API キーを入力します。ほかの OpenAI 互換サービスを使う場合は「カスタム」（自定义）を選び、Base URL、モデル ID、キーを入力します。
2. 「接続テスト」（测试连接）を実行し、「設定を保存」（保存设置）を選びます。キーは接続先ごとに macOS のキーチェーンまたは Windows の資格情報マネージャーに保存されます。
3. 「今日のランキング」（今日热榜）で「ダイジェストを作成」（生成简报）を選びます。最新版は「我的简报」、過去のダイジェストは「历史记录」から開けます。

### 表示件数

「環境設定」（偏好设置）の「パーソナライズ」（个性化）で、サービスごとの取得件数と掲載件数の上限を選べます。各スライダーで個別に調整しても、選定の最低点は変わりません。

| 設定 | 取得上限 | 掲載上限 |
| --- | ---: | ---: |
| コンパクト（精简） | 10 件 | 3 件 |
| 標準（标准、初期設定） | 30 件 | 6 件 |
| 詳細（扩展） | 50 件 | 12 件 |

<details>
<summary>モデルと選定条件の設定画面</summary>

![モデルの接続先、取得件数、採用件数、最低スコアの設定](../assets/readme/settings.png)

</details>

## 情報源

サイドバーの「情報源」（信息源）で購読先を管理します。サービス名を選ぶと、そのサービスの投稿だけを読めます。

| 中国のサービス | ランキングの内容 | コメントの取得先 |
| --- | --- | --- |
| 微博（Weibo） | 検索語、順位、注目度 | 検索語全体を含む投稿 |
| 知乎（Zhihu） | 注目の質問、抜粋、注目度 | 標準の並び順で最初に表示される回答 |
| Bilibili | 人気動画、投稿者、概要、再生回数 | ランクインした動画の公開コメント欄 |
| 抖音（Douyin） | 話題、順位、注目度 | 説明文が話題に合う動画 |
| 小紅書（Xiaohongshu） | その日の話題、順位、注目度 | タイトルが話題に合う投稿 |

[中国向けの設定例](../../data/config.cn.json)では、Bilibili の上位 3 本の動画からコメントを各 3 件まで取得します。ほかの 4 サービスでは、ログイン済みのブラウザに [OpenCLI](https://github.com/jackwener/opencli) を接続し、[コマンドライン版の設定](../configuration.md#chinese-social-charts)でコメント取得を有効にします。小紅書の日次ランキングと各サービスの予備データは [China Trends](https://github.com/okdataapi/china-trends) が提供しています。

| 海外サービスと購読先 | 取得できる内容 |
| --- | --- |
| X | アカウントの投稿、キーワード検索、反応の多い返信。取得には別途 Apify トークンを使い、利用量に応じて課金されます。 |
| Reddit | コミュニティの人気投稿、ユーザーの投稿、コメント |
| GitHub | Trending と指定リポジトリのリリース。入力例は `astral-sh/uv` |
| Hacker News | 人気記事と議論 |
| RSS / Atom | ブログやニュースサイト。公開フィードの URL を 1 行に 1 件ずつ入力します。 |
| Telegram | 公開チャンネルのメッセージ |
| Bluesky、Mastodon | 公開アカウントの投稿 |
| Google News、GDELT | キーワードに関連する記事 |

[複数の情報源を組み合わせた設定例](../../data/config.example.json)には、GitHub のユーザー活動や Mastodon のハッシュタグも含まれています。企業や市場の動向は [OpenBB のウォッチリスト](../configuration.md#openbb-financial-news)で追えます。

## 毎日のダイジェスト

先ほどのグラフィックボードの例では、動画と関連する議論を同じ欄にまとめると、テスト条件と結果を照らし合わせやすくなります。開発者による性能改善の記録は、技術ブログ欄に分けて調査の過程を残せます。

```mermaid
flowchart LR
    A["ランキングと購読先"]
    B["コメント抜粋"]
    C["分野別に採点"]
    D["選定・重複整理"]
    E["ダイジェスト作成"]
    F["ローカル保存"]
    G["配信"]
    A --> C
    B --> C
    C --> D
    D --> E
    E --> F
    E --> G
    classDef accent fill:#e3f0ff,stroke:#5389cb,color:#103867
    class E accent
```

中国向けの設定例では、各ランキングから最大 30 件を取得し、[選定基準](../../profiles/social-trends/analysis.md)に沿って 10 点満点で 5 点以上の候補を残します。同じ欄で話題が重複した場合は、最高点の記事にほかの資料やコメントをまとめます。掲載数は各サービスで最大 6 件、5 つのサービスで合計 30 件までです。

![ローカル推論のテスト結果とコメントをまとめたダイジェスト](../assets/readme/digest.png)

### 編集プロファイル

| プロファイル | 読みどころ |
| --- | --- |
| [SNS の話題](../../profiles/social-trends/) | 元の投稿の内容と意見が分かれた点 |
| [技術ニュース](../../profiles/tech-news/) | 変更点、背景、影響 |
| [技術ブログ](../../profiles/tech-blog/) | 課題、解決までの手順、応用できる知見 |
| [科学研究](../../profiles/science-news/) | 研究結果と根拠の強さ |
| [金融ニュース](../../profiles/finance-news/) | 企業や市場の変化 |
| [AI 関連の企画](../../profiles/ai-creator/) | 記事や動画で掘り下げる題材 |
| [フライトシミュレーション](../../profiles/flightsim-news/) | 機材やソフトの更新による操縦体験の変化 |

障害調査の記事を重視する場合は、[analysis.md](../../profiles/tech-blog/analysis.md) で調査手順が詳しい記事の評価を上げます。[enrichment.md](../../profiles/tech-blog/enrichment.md) には、調査の方向を変えたログの一行を要約に残すよう指定できます。次にソースから実行したときに反映されます。

### 配信

「通知」（消息推送）で配信先を設定します。WeChat は iLink の QR コードを読み取り、ボットにメッセージを送って連携します。[メール](../configuration.md#email-subscription)は SMTP サーバー、送信元、アプリパスワード、宛先を入力します。

グループへの配信は Feishu、WeCom、DingTalk、Lark、Slack、Discord、[汎用 Webhook](../configuration.md#webhook-notification) から選び、送信先の URL を貼り付けます。作成時に「ローカルに保存」（仅保存到本地）か「作成して送信」（生成并推送）を選べます。

## コマンドライン

Python 3.11.5 以降と [uv](https://github.com/astral-sh/uv) を用意し、次のコマンドでランキングを Markdown 形式で表示します。

```bash
git clone https://github.com/Batch-Li/NewsRadar.git
cd NewsRadar
uv run newsradar-trends
```

`uv run newsradar-trends > trends.md` で一覧を保存できます。日本語のダイジェストを作るには、[設定例](../../data/config.cn.json)を `data/config.json` にコピーし、`ai.languages` に `["ja"]` を指定します。日本語と中国語の両方を作る場合は `["ja", "zh"]` を指定します。

プロジェクト直下の `.env` に `DEEPSEEK_API_KEY` を設定して、次のコマンドを実行します。設定例では候補記事とコメントを DeepSeek Flash に送り、利用量に応じて料金が発生します。[モデルの設定](../configuration.md#ai-providers)で接続先を変更できます。

```bash
uv run newsradar
```

日本語版は `data/summaries/newsradar-YYYY-MM-DD-ja.md` に保存されます。興味のある分野から購読先を選ぶ場合は `uv run newsradar-wizard` を実行します。

## 関連資料

[プロファイル](../profiles.md) · [本文抽出](../extractors.md) · [過去の記事の検索](../profiles.md#historical-news-search) · [Agent Skill](../agent-skill.md) · [MCP](../../src/mcp/README.md) · [開発ガイド](../../CONTRIBUTING.md) · [第三者ライセンス](../../third_party/licenses/)

## 更新履歴

<!-- whats-new:start -->
- **[v0.1.0 — ランキングとコメント](../../CHANGELOG.md)**
<!-- whats-new:end -->

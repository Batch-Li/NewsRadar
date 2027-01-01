# 追闻 · NewsRadar · 毎日のニュースダイジェスト

[**公開ランキング**](https://batch-li.github.io/NewsRadar/) · [機能デモ](https://batch-li.github.io/NewsRadar/demo/) · [ダウンロード](https://github.com/Batch-Li/NewsRadar/releases/tag/v0.5.0) · [設定リファレンス](../configuration.md)

[简体中文](../../README.md) · [English](README.en.md) · **日本語** · [Français](README.fr.md)

追闻 (NewsRadar) は Windows、macOS、Android で使えるニュースリーダーです。各サービスのランキングやコミュニティの投稿、購読先の更新を集め、設定した基準に沿って記事を選び、毎日のダイジェストを配信します。

[![山あいの湖と天文台を望む部屋で、朝のダイジェストを読むエンジニア](../assets/readme/observatory.png)](https://batch-li.github.io/NewsRadar/)

## フォローと閲覧

「今日」では関連する記事をまとめ、原題、訳文、出典を時系列で確認できます。キーワードをグループ別にフォローし、通知の一時停止や表示の絞り込み、記事の分割ができます。星をタップすると記事を保存できます。

未読、未分析、フォロー中の記事や手動で選んだ記事からダイジェストを作成し、配信前に本文を編集できます。「我的」では利用量、1 日の予算、バックアップ、朝刊と夕刊を管理します。朝刊と夕刊は公開ランキングを使い、デスクトップ版では起動中に、Android 版ではシステムのスケジュールに従って作成します。

「今日」、ランキング、ローカル版の一覧で配信元の抜粋を読めます。フォローした語は端末内で原題、訳文、抜粋と照合します。

デスクトップ版と Android 版の「フォロー → 管理 → 編集」では、キーワードごとに微博、知乎、Bilibili、抖音、百度、今日頭条、央視網を選べます。保存時と更新時に、選んだサイトにキーワードを送ります。サービス名を選ぶと検索結果を絞り込めます。ログインや認証は各サイトの画面で行います。ミュート中は検索を休止します。ウェブ版では端末内で照合します。

## 出来事の追跡

「今日」または「フォロー」から「出来事の追跡」を開き、テーマごとに優先するキーワードを指定します。記事のリンク、日付、既読位置は端末に保存されます。

Android では他のアプリで文章を選択して過去の報道を調べたり、共有メニューから記事を保存したりできます。まず端末内を検索し、オンラインで追加検索する場合は送信先とキーワードを確認します。続報と過去の記事を並べて読み、古い記事を共有する前にも最新の経緯を確かめられます。

## 公開ランキング

ウェブ版の初期設定では、微博、知乎、Bilibili、抖音、百度の検索トレンド、今日頭条の 6 つのランキングを 30 分間隔で取得します。サービスを横断して検索し、順位と取得日時を確認して掲載元を開けます。保存済みのランキングには記録時刻を表示します。時刻は北京時間です。

デスクトップ版は起動時と更新時に購読先から情報を取得します。詳細画面には元の順位、反応数、本文とコメントの抜粋を表示します。[機能デモ](https://batch-li.github.io/NewsRadar/demo/)ではサンプルデータを使って購読や配信を設定できます。

<details>
<summary>記事の詳細とコメント</summary>

![記事の詳細とコメント](../assets/readme/discussion.png)

</details>

## 2 つの表示順

**サービス別**（平台原榜）では、元の順位や再生回数、いいね数をサービスごとに確認できます。**相対人気度**（相对热度）では、それぞれの比較対象の中で上位に入る投稿から順に表示します。項目を開くと、比較対象の件数と元の数値が分かります。

![ランキングとグループ内の反応から相対人気度を算出し、時系列フィードは新着順に表示](../assets/readme/ranking-ja.png)

公開ランキングの集計対象は上位 50 件です。50 件に満たない場合は全件を使います。X、Bluesky、Mastodon は同一アカウントの反応数、Reddit は同一コミュニティのスコアを比較します。デスクトップ版では直近 30 日間の記録を投稿後の経過時間で分類し、異なる投稿が 10 件以上集まり、反応数に差があるグループから順位を付けます。時系列のフィードは「新着情報」（最新动态）に並びます。

## ダウンロード

| 環境 | ファイル | インストール方法 |
| --- | --- | --- |
| Windows x64 | [EXE](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-Windows-x64-Setup.exe) | インストーラーを実行します。 |
| Mac（Apple シリコン） | [DMG](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-macOS-arm64.dmg) | NewsRadar を「アプリケーション」に移動します。 |
| Mac（Intel） | [DMG](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-macOS-Intel.dmg) | NewsRadar を「アプリケーション」に移動します。 |
| Android 8.0 以降 | [APK](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-Android.apk) · [予備リンク](https://batch-li.github.io/NewsRadar/downloads/NewsRadar-Android.apk?v=0.5.0) | APK を開いてインストールします。 |

[ソースコード](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-0.5.0-Source.zip) · [チェックサム](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/SHA256SUMS.txt) · [著作権](../../COPYRIGHT.md)

Android 版では「マイページ → 更新を確認」（我的 → 检查更新）から最新版を取得できます。起動時にも 1 日 1 回確認します。「下载并安装」をタップし、初回は NewsRadar からのインストールを許可して更新します。購読設定、キー、保存済みのダイジェストは端末に残ります。

## ローカル一覧

「本地速览」では、モデルの API キーを使わずに見出しとリンクを情報源別に整理し、Markdown 形式でコピーできます。デスクトップ版と Android 版は端末への保存と、日付、本文、種類による履歴検索に対応しています。

ランキングでサービスを選び、右上の更新ボタンを押すと、そのサービスだけを更新できます。「全部」を選ぶと、有効な情報源をまとめて更新できます。「来源状态」では、サービスごとに取得時刻を確認し、個別に更新できます。

ウェブ版では更新に失敗した場合も、保存期間内のランキングを読めます。Android 版では、標準の 6 つのランキングを各サービスから直接取得します。RSS、GitHub リリース、Reddit、Hacker News、X の RSS 購読に対応し、共有メニューと Webhook で配信できます。

[![今日のランキングとサービス別のサイドバー](../assets/readme/today.png)](https://batch-li.github.io/NewsRadar/demo/)

1. 「環境設定」（偏好设置）で DeepSeek、OpenAI、Qwen のいずれかを選び、API キーを入力します。ほかの OpenAI 互換サービスを使う場合は「カスタム」（自定义）を選び、Base URL、モデル ID、キーを入力します。
2. 「接続テスト」（测试连接）を実行し、「設定を保存」（保存设置）を選びます。キーは接続先ごとに macOS のキーチェーンまたは Windows の資格情報マネージャーに保存されます。Android 版は Android Keystore の鍵で認証情報を暗号化します。
3. デスクトップ版は「今日热榜」で「AI 简报」を選びます。Android 版は画面下部の「简报」から「后台分析」をタップします。ほかのアプリを使用中も分析が続き、完了通知からダイジェストを開けます。「历史记录」では、保存した一覧とダイジェストを検索できます。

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

デスクトップ版、Android 版、コマンドライン版の中国向け設定では、ウェブ版と同じ 6 つのランキングが標準で有効です。アプリの更新時には旧版の初期設定だけを新しい一覧に切り替え、カスタマイズした一覧はそのまま残します。

| 中国のサービス | ランキングの内容 | コメントの取得先 |
| --- | --- | --- |
| 微博（Weibo） | 検索語、順位、注目度 | 検索語全体を含む投稿 |
| 知乎（Zhihu） | 注目の質問、抜粋、注目度 | 標準の並び順で最初に表示される回答 |
| Bilibili | 人気動画、投稿者、概要、再生回数 | ランクインした動画の公開コメント欄 |
| 抖音（Douyin） | 話題、順位、注目度 | 説明文が話題に合う動画 |
| 百度（Baidu） | 人気検索語、順位、百度の検索結果へのリンク | 取得なし |
| 今日頭条（Toutiao） | 見出し、順位、話題のページや元記事へのリンク | 取得なし |

[中国向けの設定](../../data/config.cn.json)では、Bilibili の上位 3 本の動画からコメントを各 3 件まで取得します。微博、知乎、抖音では、ログイン済みのブラウザに [OpenCLI](https://github.com/jackwener/opencli) を接続し、[コマンドライン版の設定](../configuration.md#chinese-social-charts)でコメント取得を有効にします。微博、知乎、Bilibili、抖音の予備データは [China Trends](https://github.com/okdataapi/china-trends) が提供しています。

デスクトップ版と Android 版では、初回起動時から X の世界トレンド、Reddit の人気投稿、GitHub Trending、Hacker News を読めます。海外の 4 つのランキングを再度有効にするには、「信息源」で「开启四个热榜」を選び、保存します。

初回に自動翻訳を有効にすると、更新時に海外の公開ランキングの新しい見出しを中国語に翻訳します。設定したモデルの利用料がかかる場合があります。個別の購読は手動で翻訳します。翻訳ボタンで原文に戻せます。記事の詳細から Google 翻訳も開けます。

| 海外サービスと購読先 | 取得できる内容 |
| --- | --- |
| X | [Trends24](https://trends24.in/) の世界トレンド。Android は RSS に対応。デスクトップ版のアカウントとキーワード検索は Apify の従量課金制です。 |
| Reddit | 人気投稿、指定したコミュニティ。デスクトップ版ではユーザーの投稿とコメントにも対応。 |
| GitHub | Trending と指定リポジトリのリリース |
| Hacker News | 人気記事と議論 |
| RSS / Atom | ブログやニュースサイト。公開フィードの URL を 1 行に 1 件ずつ入力します。 |
| Telegram | 公開チャンネルのメッセージ |
| Bluesky、Mastodon | 公開アカウントの投稿 |
| Google News、GDELT | キーワードに関連する記事 |

[複数の情報源を組み合わせた設定](../../data/config.example.json)には、GitHub のユーザー活動や Mastodon のハッシュタグも含まれています。企業や市場の動向は [OpenBB のウォッチリスト](../configuration.md#openbb-financial-news)で追えます。

## 毎日のダイジェスト

分野ごとの基準で記事を採点し、重複する話題をまとめて要約を作成します。ダイジェストは分野別に整理され、端末に保存されます。過去の記事の検索や Markdown 形式でのコピーにも対応しています。

![記事とコメントの収集、分野ごとの採点、話題の統合と要約、端末への保存と配信](../assets/readme/digest-flow-ja.png)

中国向けの設定では、各ランキングから最大 30 件を取得し、[選定基準](../../profiles/social-trends/analysis.md)に沿って 10 点満点で 5 点以上の候補を残します。同じ欄で話題が重複した場合は、最高点の記事にほかの資料やコメントをまとめます。掲載数は 1 サービスにつき最大 6 件です。

<details>
<summary>ダイジェストの画面</summary>

![ダイジェストの画面](../assets/readme/digest.png)

</details>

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

[profiles](../../profiles/) の各フォルダーで、`analysis.md` に採点基準を、`enrichment.md` に要約の構成を指定します。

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

`uv run newsradar-trends > trends.md` で一覧を保存できます。日本語のダイジェストを作るには、[設定](../../data/config.cn.json)を `data/config.json` にコピーし、`ai.languages` に `["ja"]` を指定します。複数の言語も指定できます。

プロジェクト直下の `.env` に `DEEPSEEK_API_KEY` を設定して、次のコマンドを実行します。設定では候補記事とコメントを DeepSeek Flash に送り、利用量に応じて料金が発生します。[モデルの設定](../configuration.md#ai-providers)で接続先を変更できます。

```bash
uv run newsradar
```

日本語版は `data/summaries/newsradar-YYYY-MM-DD-ja.md` に保存されます。興味のある分野から購読先を選ぶ場合は `uv run newsradar-wizard` を実行します。

## 関連資料

[プロファイル](../profiles.md) · [本文抽出](../extractors.md) · [過去の記事の検索](../profiles.md#historical-news-search) · [Agent Skill](../agent-skill.md) · [MCP](../../src/mcp/README.md) · [開発ガイド](../../CONTRIBUTING.md)

## 更新履歴

<!-- whats-new:start -->
- **[v0.5.0 — 出来事の追跡と情報源ごとの更新](../../CHANGELOG.md)**
- **[v0.4.0 — 百度と今日頭条のランキング](../../CHANGELOG.md)**
- **[v0.3.3 — ランキングの更新と取得日時](../../CHANGELOG.md)**
- **[v0.3.2 — 複数のサービスでキーワード検索](../../CHANGELOG.md)**
- **[v0.3.1 — キーワード検索と記事の抜粋](../../CHANGELOG.md)**
- **[v0.3.0 — フォローと閲覧](../../CHANGELOG.md)**
- **[v0.2.3 — 新着の絞り込みと Android の更新](../../CHANGELOG.md)**
- **[v0.2.2 — 海外ランキングと中国語翻訳](../../CHANGELOG.md)**
- **[v0.2.1 — アプリ内更新、バックグラウンド分析、情報源の更新](../../CHANGELOG.md)**
- **[v0.2.0 — インストーラーとローカル一覧](../../CHANGELOG.md)**
- **[v0.1.0 — ランキングとコメント](../../CHANGELOG.md)**
<!-- whats-new:end -->

© 2026 [Batch-Li](https://github.com/Batch-Li/NewsRadar)

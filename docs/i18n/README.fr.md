# NewsRadar · Votre revue de presse quotidienne

[**Démo interactive**](https://batch-li.github.io/NewsRadar/) · [Version bêta pour Windows et macOS](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml) · [Configuration](../configuration.md)

[简体中文](../../README.md) · [English](README.en.md) · [日本語](README.ja.md) · **Français**

NewsRadar réunit les tendances de Weibo, Zhihu, Bilibili, Douyin et Xiaohongshu avec les discussions sur X et Reddit. Abonnez-vous aux blogs et aux dépôts de code que vous suivez pour retrouver leurs dernières publications dans votre revue de presse.

[![Au bord du lac, un ingénieur lit la revue du matin face à un observatoire de montagne](../assets/readme/observatory.png)](https://batch-li.github.io/NewsRadar/)

## Cinq classements

À ses débuts, NewsRadar affichait sur une même page les classements de Weibo, Zhihu, Bilibili et Douyin. Avec l’arrivée de Xiaohongshu, les dix premiers titres de chaque plateforme donnaient un aperçu de la journée en cinquante titres. Certains détails décisifs se trouvaient pourtant dans les commentaires.

Dans la démo, une discussion sur Zhihu porte sur les performances d’un modèle ouvert sur un ordinateur familial. Sur Bilibili, un vidéaste filme l’installation sur une machine équipée d’une carte graphique de 8 Go. Les premières réponses du modèle sont rapides. À la sixième minute, un tableau à l’écran révèle les paramètres du test.

Le vidéaste utilise une version quantifiée sur 4 bits et confie une partie des calculs au processeur central. Dans les commentaires, des spectateurs demandent combien de mémoire vidéo consomme une conversation plus longue. Sur Reddit, un autre utilisateur publie une semaine de relevés. NewsRadar affiche des extraits de ces échanges sous le titre de la vidéo.

![La vidéo sur Bilibili, les conditions du test et les commentaires des spectateurs](../assets/readme/discussion.png)

## Deux modes de tri

**Classement d’origine** (平台原榜) regroupe les publications par source et conserve leur rang, le nombre de vues et les indicateurs de la plateforme. **Popularité relative** (相对热度) situe chaque publication dans son groupe de référence. Ouvrez une fiche pour consulter les chiffres du calcul.

```mermaid
flowchart LR
    A["Palmarès publics"]
    B["Publications"]
    C["Rang ÷ effectif"]
    D["Comparaison par groupe"]
    E["Popularité relative"]
    F["Flux par date"]
    G["Dernières nouvelles"]
    A --> C
    B --> D
    C --> E
    D --> E
    F --> G
    classDef accent fill:#e3f0ff,stroke:#5389cb,color:#103867
    class E accent
```

Un sujet classé 3ᵉ sur 50 sur Weibo figure parmi les 6 % les mieux classés. Sur Reddit, une publication arrive 4ᵉ sur 100 parmi les messages du même forum publiés depuis une durée comparable. Elle fait partie des 4 % de tête et apparaît donc avant le sujet de Weibo.

Pour un classement public, NewsRadar retient les 50 premières places ou la totalité du classement s’il est plus court. Sur X, Bluesky et Mastodon, les réactions se comparent à celles des autres publications du même compte. Sur Reddit, le score se compare à celui des autres messages du même forum.

L’application conserve 30 jours de relevés locaux et regroupe les publications selon le temps écoulé depuis leur parution. Un groupe entre dans le calcul dès qu’il réunit au moins dix publications distinctes avec des niveaux d’engagement différents. Les flux chronologiques figurent dans **Dernières nouvelles** (最新动态).

## Application de bureau

Ouvrez [Desktop beta](https://github.com/Batch-Li/NewsRadar/actions/workflows/desktop.yml), sélectionnez la dernière compilation réussie et téléchargez le fichier correspondant à votre ordinateur sous **Artifacts**.

| Système | Archive | Installation |
| --- | --- | --- |
| Windows x64 | `NewsRadar-Windows-x64-beta` | Décompressez l’archive et ouvrez `NewsRadar.exe`. |
| Mac avec puce Apple | `NewsRadar-macOS-arm64-beta` | Décompressez `NewsRadar.app.zip` et déplacez l’application dans Applications. |
| Mac avec processeur Intel | `NewsRadar-macOS-Intel-beta` | Décompressez `NewsRadar.app.zip` et déplacez l’application dans Applications. |

[![Les tendances du jour, les filtres par source et la recherche](../assets/readme/today.png)](https://batch-li.github.io/NewsRadar/)

1. Dans **Préférences** (偏好设置), choisissez DeepSeek, OpenAI ou Qwen et saisissez votre clé API. Pour un autre service compatible avec l’API Chat Completions d’OpenAI, choisissez **Personnalisé** (自定义) et indiquez l’URL de base, le nom du modèle et la clé.
2. Cliquez sur **Tester la connexion** (测试连接), puis sur **Enregistrer** (保存设置). Le trousseau de macOS ou le gestionnaire d’informations d’identification de Windows conserve la clé associée à cette adresse.
3. Dans **Tendances du jour** (今日热榜), cliquez sur **Générer la revue** (生成简报). La dernière édition se trouve dans **Ma revue** (我的简报) et les précédentes dans **Historique** (历史记录).

### Personnalisation

Dans **Préférences** (偏好设置), ouvrez **Personnalisation** (个性化). Choisissez un volume ou réglez les deux curseurs séparément. Les plafonds s’appliquent à chaque source. La note minimale reste inchangée lorsque vous passez d’un réglage à l’autre.

| Volume | Publications collectées au maximum | Sujets retenus au maximum |
| --- | ---: | ---: |
| Bref (精简) | 10 | 3 |
| Standard (标准, par défaut) | 30 | 6 |
| Étendu (扩展) | 50 | 12 |

<details>
<summary>Modèle et personnalisation</summary>

![Service, clé API, nombre de publications et note minimale](../assets/readme/settings.png)

</details>

## Sources

Gérez vos abonnements dans **Sources** (信息源). Cliquez sur le nom d’une plateforme dans la barre latérale pour consulter ses publications.

| Plateforme chinoise | Classement | Origine des commentaires |
| --- | --- | --- |
| Weibo | Recherches populaires, rang et popularité | Message contenant le terme recherché en entier |
| Zhihu | Questions, extraits et popularité | Première réponse dans l’ordre proposé par défaut |
| Bilibili | Vidéos, auteurs, descriptions et vues | Commentaires publics de la vidéo |
| Douyin | Sujets populaires, rang et popularité | Vidéo dont la légende correspond au sujet |
| Xiaohongshu | Sujets du jour, rang et popularité | Publication dont le titre correspond au sujet |

La [configuration pour la Chine](../../data/config.cn.json) reprend jusqu’à trois commentaires pour chacune des trois premières vidéos de Bilibili. Pour les quatre autres plateformes, reliez [OpenCLI](https://github.com/jackwener/opencli) à un navigateur où votre session est ouverte et [activez les commentaires](../configuration.md#chinese-social-charts). [China Trends](https://github.com/okdataapi/china-trends) fournit le classement quotidien de Xiaohongshu et les classements de secours des autres plateformes.

| Autres sources | Abonnements |
| --- | --- |
| X | Comptes, mots-clés et réponses populaires. La collecte utilise un jeton Apify distinct et la facturation dépend du volume traité. |
| Reddit | Forums, comptes et commentaires |
| GitHub | Dépôts populaires et nouvelles versions, par exemple `astral-sh/uv` |
| Hacker News | Articles populaires et discussions |
| RSS et Atom | Blogs et publications, une adresse de flux public par ligne |
| Telegram | Chaînes publiques |
| Bluesky et Mastodon | Comptes publics |
| Google News et GDELT | Actualités par mot-clé |

L’[exemple de configuration](../../data/config.example.json) présente aussi le suivi des comptes GitHub et des mots-dièses sur Mastodon. Une [liste de suivi OpenBB](../configuration.md#openbb-financial-news) permet de suivre l’actualité des entreprises et des marchés.

## Revue quotidienne

Dans l’exemple de la carte graphique, un même profil éditorial peut regrouper la vidéo, les mesures et les commentaires. Une rubrique consacrée aux blogs techniques peut ensuite présenter la démarche du développeur pour améliorer les performances.

```mermaid
flowchart LR
    A["Palmarès et flux"]
    B["Commentaires"]
    C["Note par profil"]
    D["Tri et fusion"]
    E["Rédaction"]
    F["Archives locales"]
    G["Envoi"]
    A --> C
    B --> C
    C --> D
    D --> E
    E --> F
    E --> G
    classDef accent fill:#e3f0ff,stroke:#5389cb,color:#103867
    class E accent
```

La configuration pour la Chine collecte jusqu’à 30 publications par classement. Elle retient celles qui obtiennent au moins 5 sur 10 selon la [grille de sélection](../../profiles/social-trends/analysis.md). Dans chaque rubrique, NewsRadar rattache les sources et les commentaires sur un même événement à la publication la mieux notée. Chaque plateforme fournit jusqu’à six sujets, soit 30 au maximum pour les cinq classements.

![Une revue consacrée aux essais du modèle en local et aux observations de la communauté](../assets/readme/digest.png)

### Profils éditoriaux

| Profil | Angle de lecture |
| --- | --- |
| [Tendances](../../profiles/social-trends/) | Sujet, publication d’origine et points de désaccord |
| [Technologies](../../profiles/tech-news/) | Nouveautés, contexte et conséquences |
| [Blogs techniques](../../profiles/tech-blog/) | Problème rencontré, solution et enseignements |
| [Sciences](../../profiles/science-news/) | Résultats et solidité des preuves |
| [Finance](../../profiles/finance-news/) | Évolution des marchés et actualité des entreprises |
| [Idées de sujets sur l’IA](../../profiles/ai-creator/) | Pistes à approfondir dans un article |
| [Simulation de vol](../../profiles/flightsim-news/) | Effet des mises à jour sur le pilotage |

Pour privilégier les comptes rendus d’incidents, accordez davantage de points aux enquêtes détaillées dans [analysis.md](../../profiles/tech-blog/analysis.md). Dans [enrichment.md](../../profiles/tech-blog/enrichment.md), demandez au modèle de citer la ligne du journal qui a orienté le diagnostic. Les modifications prennent effet à la prochaine exécution depuis les sources.

### Envoi

Dans **Notifications** (消息推送), scannez le code QR iLink puis envoyez un message au robot pour associer WeChat. Pour l’[envoi par courriel](../configuration.md#email-subscription), indiquez le serveur SMTP, l’adresse d’expédition, le mot de passe d’application et le destinataire. Pour un groupe, sélectionnez Feishu, WeCom, DingTalk, Lark, Slack, Discord ou un [webhook personnalisé](../configuration.md#webhook-notification), puis collez son adresse.

Au moment de la génération, choisissez **Enregistrer sur cet appareil** (仅保存到本地) ou **Générer et envoyer** (生成并推送).

## Ligne de commande

Installez Python 3.11.5 ou une version ultérieure ainsi que [uv](https://github.com/astral-sh/uv). Les commandes suivantes affichent les classements au format Markdown.

```bash
git clone https://github.com/Batch-Li/NewsRadar.git
cd NewsRadar
uv run newsradar-trends
```

Pour enregistrer cet aperçu, lancez `uv run newsradar-trends > trends.md`. Copiez la [configuration pour la Chine](../../data/config.cn.json) dans `data/config.json` et réglez `ai.languages` sur `["fr"]` pour une revue en français, ou `["fr", "zh"]` pour les deux éditions.

Définissez `DEEPSEEK_API_KEY` dans le fichier `.env` à la racine du projet, puis lancez la commande suivante. Le modèle choisi par défaut, DeepSeek Flash, traite les publications et leurs commentaires avec une facturation à l’usage. Vous pouvez aussi [choisir un autre fournisseur](../configuration.md#ai-providers).

```bash
uv run newsradar
```

Vous trouverez l’édition française dans `data/summaries/newsradar-YYYY-MM-DD-fr.md`. Pour choisir vos abonnements par centre d’intérêt, lancez `uv run newsradar-wizard`.

## Ressources

[Profils](../profiles.md) · [Extraction du texte intégral](../extractors.md) · [Recherche dans les archives](../profiles.md#historical-news-search) · [Agent Skill](../agent-skill.md) · [MCP](../../src/mcp/README.md) · [Contribution](../../CONTRIBUTING.md) · [Licences tierces](../../third_party/licenses/)

## Historique

<!-- whats-new:start -->
- **[v0.1.0 — Tendances et commentaires](../../CHANGELOG.md)**
<!-- whats-new:end -->

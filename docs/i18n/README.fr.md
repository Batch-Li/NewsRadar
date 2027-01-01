# 追闻 · NewsRadar · Votre revue de presse quotidienne

[**Classements publics**](https://batch-li.github.io/NewsRadar/) · [Démo interactive](https://batch-li.github.io/NewsRadar/demo/) · [Téléchargements](https://github.com/Batch-Li/NewsRadar/releases/tag/v0.5.0) · [Configuration](../configuration.md)

[简体中文](../../README.md) · [English](README.en.md) · [日本語](README.ja.md) · **Français**

追闻 (NewsRadar) est un lecteur d’actualités pour Windows, macOS et Android. Il rassemble les tendances, les discussions et les publications de vos abonnements, sélectionne les sujets selon vos critères et vous envoie une revue de presse quotidienne.

[![Au bord du lac, un ingénieur lit la revue du matin face à un observatoire de montagne](../assets/readme/observatory.png)](https://batch-li.github.io/NewsRadar/)

## Suivi et lecture

La vue du jour réunit les articles par événement et présente les titres originaux, les traductions et les sources dans l’ordre chronologique. Regroupez vos mots-clés, suspendez les alertes ou séparez les articles associés par erreur. L’étoile ajoute un article aux favoris.

Créez une revue à partir des articles non lus, à analyser, suivis ou sélectionnés. Modifiez le texte avant l’envoi. L’onglet « 我的 » donne accès à la consommation, au budget quotidien, aux sauvegardes et aux éditions du matin et du soir. Ces éditions locales utilisent les classements publics. Elles sont préparées quand l’application est ouverte sur ordinateur, ou par le planificateur système sur Android.

La vue du jour, les classements et la revue locale affichent des extraits. Le suivi porte sur les titres, leurs traductions et les extraits.

Sur ordinateur et Android, ouvrez Suivi → Gérer → Modifier. Choisissez Weibo, Zhihu, Bilibili, Douyin, Baidu, Toutiao ou CCTV pour chaque mot-clé. L’application envoie le mot-clé aux sites sélectionnés à l’enregistrement et à chaque actualisation. Sélectionnez une plateforme pour filtrer les résultats ou vous connecter à sa demande. Le mode silencieux suspend la recherche. La version web effectue la recherche sur votre appareil.

## Suivi des événements

Dans Aujourd’hui ou Suivi, ouvrez le suivi des événements et choisissez un angle pour chaque sujet. Les liens, les dates et votre position de lecture restent sur l’appareil.

Sur Android, sélectionnez du texte dans une autre application pour retrouver les articles précédents. Utilisez le partage pour enregistrer un article. La recherche commence sur l’appareil. Confirmez les mots et la plateforme avant une recherche en ligne. La synthèse présente les nouveautés avec leur contexte et permet de vérifier les suites avant de partager un article.

## Classements publics

La version web affiche par défaut les classements de Weibo, Zhihu, Bilibili, Douyin, Baidu et Toutiao. La collecte est programmée toutes les 30 minutes. Vous pouvez rechercher un sujet dans les six classements, consulter les rangs et ouvrir les liens d’origine. Chaque fiche indique l’heure de collecte ou celle du relevé utilisé, à l’heure de Pékin.

L’application de bureau interroge les sources sélectionnées au démarrage et à chaque actualisation. Les fiches affichent les réactions, des extraits et les commentaires. La [démo interactive](https://batch-li.github.io/NewsRadar/demo/) propose des données fictives pour découvrir les abonnements, la sélection et l’envoi.

<details>
<summary>Détail et commentaires</summary>

![Détail et commentaires](../assets/readme/discussion.png)

</details>

## Deux modes de tri

**Classement d’origine** (平台原榜) regroupe les publications par source et conserve leur rang, le nombre de vues et les indicateurs de la plateforme. **Popularité relative** (相对热度) situe chaque publication dans son groupe de référence. Ouvrez une fiche pour consulter les chiffres du calcul.

![Le rang et les réactions au sein du groupe déterminent la popularité relative. Les flux datés sont classés par date.](../assets/readme/ranking-fr.png)

Pour un classement public, NewsRadar retient les 50 premières places ou la totalité du classement s’il est plus court. Sur X, Bluesky et Mastodon, les réactions se comparent à celles des autres publications du même compte. Sur Reddit, le score se compare à celui des autres messages du même forum.

L’application conserve 30 jours de relevés locaux et regroupe les publications selon le temps écoulé depuis leur parution. Un groupe entre dans le calcul dès qu’il réunit au moins dix publications distinctes avec des niveaux d’engagement différents. Les flux chronologiques figurent dans **Dernières nouvelles** (最新动态).

## Téléchargements

| Plateforme | Fichier | Installation |
| --- | --- | --- |
| Windows x64 | [EXE](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-Windows-x64-Setup.exe) | Lancez le programme d’installation. |
| Mac avec puce Apple | [DMG](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-macOS-arm64.dmg) | Faites glisser NewsRadar dans Applications. |
| Mac Intel | [DMG](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-macOS-Intel.dmg) | Faites glisser NewsRadar dans Applications. |
| Android 8.0 ou version ultérieure | [APK](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-Android.apk) · [Lien de secours](https://batch-li.github.io/NewsRadar/downloads/NewsRadar-Android.apk?v=0.5.0) | Ouvrez le fichier APK. |

[Code source](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/NewsRadar-0.5.0-Source.zip) · [Sommes de contrôle](https://github.com/Batch-Li/NewsRadar/releases/download/v0.5.0/SHA256SUMS.txt) · [Droits d’auteur](../../COPYRIGHT.md)

Sur Android, ouvrez **Mon espace → Rechercher une mise à jour** (我的 → 检查更新). L’application vérifie aussi les nouveautés une fois par jour à l’ouverture. Touchez **Télécharger et installer** (下载并安装), autorisez les installations depuis NewsRadar à la première demande, puis confirmez. Vos abonnements, clés et revues restent sur le téléphone.

## Aperçu local

L’**aperçu local** (本地速览) regroupe les titres et les liens par source sur votre appareil, sans clé API. Copiez les liens au format Markdown. Sur ordinateur et sur Android, enregistrez les éditions et recherchez-les par date, texte ou type.

Sélectionnez une plateforme, puis appuyez sur le bouton en haut à droite pour actualiser son classement. Choisissez **Toutes** (全部) pour actualiser toutes les sources actives. L’**état des sources** (来源状态) affiche l’heure de collecte et un bouton d’actualisation pour chaque plateforme.

La version web conserve les classements récents en cas d’échec de l’actualisation. Sur Android, l’application interroge d’abord les six plateformes par défaut. Elle prend aussi en charge RSS, les versions GitHub, Reddit, Hacker News et les flux RSS pour X. Le menu de partage et les webhooks permettent d’envoyer la revue.

[![Les tendances du jour, les filtres par source et la recherche](../assets/readme/today.png)](https://batch-li.github.io/NewsRadar/demo/)

1. Dans **Préférences** (偏好设置), choisissez DeepSeek, OpenAI ou Qwen et saisissez votre clé API. Pour un autre service compatible avec l’API Chat Completions d’OpenAI, choisissez **Personnalisé** (自定义) et indiquez l’URL de base, le nom du modèle et la clé.
2. Cliquez sur **Tester la connexion** (测试连接), puis sur **Enregistrer** (保存设置). Le trousseau de macOS ou le gestionnaire d’informations d’identification de Windows conserve la clé associée à cette adresse. Sur Android, la clé est chiffrée à l’aide d’Android Keystore.
3. Sur ordinateur, choisissez **Revue IA** (AI 简报) dans **Tendances du jour** (今日热榜). Sur Android, touchez **Revue** (简报), puis **Analyser en arrière-plan** (后台分析). Vous pouvez changer d’application et ouvrir la revue depuis la notification de fin d’analyse. L’**historique** (历史记录) regroupe les aperçus et les revues enregistrés.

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

Sur ordinateur, sur Android et en ligne de commande avec la configuration pour la Chine, les six classements par défaut sont les mêmes que sur le web. La mise à jour des applications remplace l’ancienne liste par défaut et conserve les listes personnalisées.

| Plateforme chinoise | Classement | Origine des commentaires |
| --- | --- | --- |
| Weibo | Recherches populaires, rang et popularité | Message contenant le terme recherché en entier |
| Zhihu | Questions, extraits et popularité | Première réponse dans l’ordre proposé par défaut |
| Bilibili | Vidéos, auteurs, descriptions et vues | Commentaires publics de la vidéo |
| Douyin | Sujets populaires, rang et popularité | Vidéo dont la légende correspond au sujet |
| Baidu | Recherches populaires, rang et liens vers les résultats de recherche Baidu | Aucun commentaire collecté |
| Toutiao | Titres, rang et liens vers les pages thématiques ou les articles d’origine | Aucun commentaire collecté |

La [configuration pour la Chine](../../data/config.cn.json) reprend jusqu’à trois commentaires pour chacune des trois premières vidéos de Bilibili. Pour Weibo, Zhihu et Douyin, reliez [OpenCLI](https://github.com/jackwener/opencli) à un navigateur où votre session est ouverte et [activez les commentaires](../configuration.md#chinese-social-charts). [China Trends](https://github.com/okdataapi/china-trends) fournit les classements de secours de Weibo, Zhihu, Bilibili et Douyin.

Sur ordinateur et Android, les tendances mondiales de X, Reddit Popular, GitHub Trending et Hacker News sont activés dès la première ouverture. Pour activer les quatre classements internationaux, sélectionnez **开启四个热榜** dans les sources et enregistrez.

Après votre accord, NewsRadar traduit en chinois les nouveaux titres des classements publics internationaux à chaque actualisation. Le modèle choisi peut facturer cet usage. Les abonnements personnalisés gardent la traduction manuelle. Le bouton de traduction affiche les originaux. Google Traduction reste accessible depuis chaque article.

| Autres sources | Abonnements |
| --- | --- |
| X | Tendances mondiales via [Trends24](https://trends24.in/). Flux RSS sur Android. Sur ordinateur, les recherches par compte et par mot-clé sont facturées par Apify. |
| Reddit | Publications populaires et communautés. Sur ordinateur, comptes et commentaires. |
| GitHub | Dépôts populaires et nouvelles versions |
| Hacker News | Articles populaires et discussions |
| RSS et Atom | Blogs et publications, une adresse de flux public par ligne |
| Telegram | Chaînes publiques |
| Bluesky et Mastodon | Comptes publics |
| Google News et GDELT | Actualités par mot-clé |

La [configuration multisource](../../data/config.example.json) présente aussi le suivi des comptes GitHub et des mots-dièses sur Mastodon. Une [liste de suivi OpenBB](../configuration.md#openbb-financial-news) permet de suivre l’actualité des entreprises et des marchés.

## Revue quotidienne

NewsRadar évalue les publications selon les critères de chaque rubrique, regroupe les articles qui traitent du même événement et rédige une synthèse par sujet. Les revues sont classées par rubrique et conservées sur votre appareil. Vous pouvez consulter les archives et copier le texte au format Markdown.

![Les publications et les commentaires sont notés par profil et regroupés par sujet avant la rédaction, l’archivage et l’envoi.](../assets/readme/digest-flow-fr.png)

La configuration pour la Chine collecte jusqu’à 30 publications par classement. Elle retient celles qui obtiennent au moins 5 sur 10 selon la [grille de sélection](../../profiles/social-trends/analysis.md). Dans chaque rubrique, NewsRadar rattache les sources et les commentaires sur un même événement à la publication la mieux notée. Chaque plateforme fournit jusqu’à six sujets.

<details>
<summary>Lecture de la revue</summary>

![Lecture de la revue](../assets/readme/digest.png)

</details>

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

Chaque dossier de [profils](../../profiles/) contient une grille de notation dans `analysis.md` et des consignes de rédaction dans `enrichment.md`.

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

Pour enregistrer cet aperçu, lancez `uv run newsradar-trends > trends.md`. Copiez la [configuration pour la Chine](../../data/config.cn.json) dans `data/config.json` et réglez `ai.languages` sur `["fr"]` pour une revue en français. Vous pouvez sélectionner plusieurs langues.

Définissez `DEEPSEEK_API_KEY` dans le fichier `.env` à la racine du projet, puis lancez la commande suivante. Le modèle choisi par défaut, DeepSeek Flash, traite les publications et leurs commentaires avec une facturation à l’usage. Vous pouvez aussi [choisir un autre fournisseur](../configuration.md#ai-providers).

```bash
uv run newsradar
```

Vous trouverez l’édition française dans `data/summaries/newsradar-YYYY-MM-DD-fr.md`. Pour choisir vos abonnements par centre d’intérêt, lancez `uv run newsradar-wizard`.

## Ressources

[Profils](../profiles.md) · [Extraction du texte intégral](../extractors.md) · [Recherche dans les archives](../profiles.md#historical-news-search) · [Agent Skill](../agent-skill.md) · [MCP](../../src/mcp/README.md) · [Contribution](../../CONTRIBUTING.md)

## Historique

<!-- whats-new:start -->
- **[v0.5.0 — Suivi des événements et actualisation par source](../../CHANGELOG.md)**
- **[v0.4.0 — Classements de Baidu et de Toutiao](../../CHANGELOG.md)**
- **[v0.3.3 — Actualisation des classements et heures de collecte](../../CHANGELOG.md)**
- **[v0.3.2 — Recherche sur les plateformes sociales](../../CHANGELOG.md)**
- **[v0.3.1 — Recherche par mot-clé et extraits](../../CHANGELOG.md)**
- **[v0.3.0 — Suivi et lecture](../../CHANGELOG.md)**
- **[v0.2.3 — Nouveautés des classements et téléchargement Android](../../CHANGELOG.md)**
- **[v0.2.2 — Classements internationaux et traduction en chinois](../../CHANGELOG.md)**
- **[v0.2.1 — Mise à jour intégrée, analyse en arrière-plan et actualisation des sources](../../CHANGELOG.md)**
- **[v0.2.0 — Programmes d’installation et aperçu local](../../CHANGELOG.md)**
- **[v0.1.0 — Tendances et commentaires](../../CHANGELOG.md)**
<!-- whats-new:end -->

© 2026 [Batch-Li](https://github.com/Batch-Li/NewsRadar)

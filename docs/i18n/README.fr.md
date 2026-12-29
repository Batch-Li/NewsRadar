# NewsRadar en français

NewsRadar regroupe les tendances de Weibo, Zhihu, Bilibili, Douyin et Xiaohongshu. Avec Python 3.11.5 ou une version ultérieure et uv, lancez `uv run newsradar-trends` depuis la racine du projet. Cet aperçu ne nécessite aucune clé API.

Pour obtenir une synthèse en français, définissez `ai.languages` sur `["fr"]` dans [la configuration](../../data/config.cn.json). Le modèle DeepSeek proposé par défaut est payant. Définissez la variable d’environnement `DEEPSEEK_API_KEY` puis lancez `uv run newsradar -c data/config.cn.json`.

[Présentation](../../README.md) · [Configuration](../configuration.md) · [Licences tierces](../../third_party/licenses/)

<!-- whats-new:start -->
- **[v0.1.0 — Tendances et commentaires](../../CHANGELOG.md)**
<!-- whats-new:end -->

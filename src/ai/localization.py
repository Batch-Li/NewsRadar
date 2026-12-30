"""Language conventions shared by digest, mail and messaging renderers."""

import re
import unicodedata

from opencc import OpenCC


_TRADITIONAL_TO_SIMPLIFIED = OpenCC("t2s")
_RTL_LANGUAGES = frozenset({"ar", "fa", "he", "ur"})
_LTR_ISOLATE = "\N{LEFT-TO-RIGHT ISOLATE}"
_AUTO_ISOLATE = "\N{FIRST STRONG ISOLATE}"
_END_ISOLATE = "\N{POP DIRECTIONAL ISOLATE}"
_ISOLATE_MARKS = str.maketrans("", "", "\u2066\u2067\u2068\u2069")
_PARAGRAPH_BREAK = re.compile(r"(\n(?:[^\S\n]*\n)+)")


def is_rtl(language: str) -> bool:
    base = language.partition("-")[0].partition("_")[0]
    return base.lower() in _RTL_LANGUAGES


def _wrap(text: str, start: str) -> str:
    return start + text.translate(_ISOLATE_MARKS) + _END_ISOLATE


def isolate(text: str, language: str) -> str:
    """Give an inline object such as a tag its own bidi context."""
    return _wrap(text, _AUTO_ISOLATE) if is_rtl(language) else text


def _is_left_to_right(text: str) -> bool:
    return bool(text.strip()) and all(
        unicodedata.bidirectional(char) not in ("AL", "R") for char in text
    )


def isolate_ltr(text: str, language: str) -> str:
    """Keep punctuation with untranslated paragraphs in an RTL document."""
    if not is_rtl(language):
        return text
    return "".join(
        _wrap(part, _LTR_ISOLATE) if _is_left_to_right(part) else part
        for part in _PARAGRAPH_BREAK.split(text)
    )


def normalize_language(text: str, language: str) -> str:
    if language.lower() == "zh":
        return _TRADITIONAL_TO_SIMPLIFIED.convert(text)
    return text


def _catalog(**entries: str) -> dict[str, str]:
    """Share identical wording across channels while retaining their public keys."""
    entries.setdefault("block_title", "**「{title}」**")
    entries.setdefault("tag_separator", ", ")
    entries.setdefault("overview_selected", entries["selected_items"])
    entries.setdefault("collapsible_empty", entries["empty_analyzed"])
    return entries


LABELS = {
    "en": _catalog(
        header="NewsRadar Daily",
        source="Source",
        background="Background",
        discussion="Discussion",
        references="References",
        tags="Tags",
        published_at="{dt:%b} {dt.day}, {dt:%H:%M}",
        selected_items="From {total} items, {selected} important content pieces were selected",
        empty_analyzed="Analyzed {total} items, but none met the importance threshold.",
        empty_body=(
            "No significant developments today. This might indicate:\n"
            "- A quiet day in your tracked sources\n"
            "- The AI score threshold is too high\n"
            "- Your information sources need expansion\n\n"
            "Consider:\n"
            "1. Lowering the configured profile threshold\n"
            "2. Adding more diverse information sources\n"
            "3. Checking if the AI model is working correctly\n"
        ),
        title_daily="NewsRadar {date} Daily",
        title_overview="NewsRadar {date} Overview",
        title_collapsible="NewsRadar {date} Collapsible Daily",
        overview_selected="Selected {selected} important items from {total} fetched items.",
        overview_details="Details will be sent item by item so you can read only the topics you care about.",
        item_position="Item {index}/{total}",
        card_digest_label="Digest",
        card_read_text="Read full digest",
        collapsible_details="Expand the panels below to read the full briefing inside Feishu/Lark.",
        wechat_budget_footer="Reply to the bot to renew the WeChat reply budget.",
        wechat_test_message="# NewsRadar WeChat test\n\nThis is a test message.",
    ),
    "zh": _catalog(
        header="NewsRadar 每日速递",
        source="来源",
        background="背景",
        discussion="社区讨论",
        references="参考链接",
        tags="标签",
        published_at="{dt.month}月{dt.day}日 {dt:%H:%M}",
        selected_items="从 {total} 条内容中筛选出 {selected} 条重要资讯。",
        empty_analyzed="已分析 {total} 条内容，但没有达到重要性阈值的条目。",
        empty_body=(
            "今日暂无重要动态，可能原因：\n"
            "- 今天关注的信息源较平静\n"
            "- AI 评分阈值设置过高\n"
            "- 信息源种类有待扩充\n\n"
            "建议：\n"
            "1. 降低当前 Profile 的过滤阈值\n"
            "2. 添加更多多样化的信息源\n"
            "3. 检查 AI 模型是否正常工作\n"
        ),
        title_daily="NewsRadar {date} 日报",
        title_overview="NewsRadar {date} 总览",
        title_collapsible="NewsRadar {date} 折叠日报",
        overview_details="下面会按内容逐条发送详情，你可以只看感兴趣的标题。",
        item_position="第 {index}/{total} 条",
        card_digest_label="完整日报",
        card_read_text="阅读全文",
        collapsible_empty="已分析 {total} 条内容，暂无达到重要性阈值的资讯。",
        collapsible_details="点击下方新闻面板即可在飞书内展开阅读全文。",
        wechat_budget_footer="回复任意消息，以补充微信推送额度。",
        wechat_test_message="# NewsRadar 微信推送测试\n\n这是一条测试消息。",
    ),
    "ru": _catalog(
        header="Ежедневный дайджест NewsRadar",
        source="Источник",
        background="Контекст",
        discussion="Обсуждение",
        references="Ссылки",
        tags="Теги",
        published_at="{dt:%d.%m.%Y %H:%M}",
        selected_items="Отобрано {selected} из {total} материалов.",
        empty_analyzed="Среди проанализированных материалов ({total}) ни один не достиг порога значимости.",
        empty_body=(
            "Сегодня нет важных новостей. Возможно, в источниках мало новых материалов "
            "или задан слишком высокий порог значимости.\n\n"
            "1. Снизьте порог значимости в настройках профиля.\n"
            "2. Добавьте другие источники.\n"
            "3. Проверьте, работает ли модель.\n"
        ),
        title_daily="NewsRadar {date}: ежедневный дайджест",
        title_overview="NewsRadar {date}: обзор",
        title_collapsible="NewsRadar {date}: дайджест с панелями",
        overview_details="Подробности будут отправлены отдельными сообщениями.",
        item_position="Материал {index}/{total}",
        card_digest_label="Дайджест",
        card_read_text="Читать полностью",
        collapsible_details="Разверните панели ниже, чтобы прочитать полный обзор в Feishu/Lark.",
        wechat_budget_footer="Ответьте боту любым сообщением, чтобы продлить лимит ответов WeChat.",
        wechat_test_message="# Тест WeChat NewsRadar\n\nЭто тестовое сообщение.",
    ),
    "ar": _catalog(
        header="نشرة NewsRadar اليومية",
        source="المصدر",
        background="الخلفية",
        discussion="النقاش",
        references="المراجع",
        tags="الوسوم",
        tag_separator="، ",
        block_title="**{title}:**",
        published_at="{dt:%d/%m/%Y %H:%M}",
        selected_items="المواد المهمة المختارة: {selected} من أصل {total}.",
        empty_analyzed="عدد المواد المحلَّلة: {total}، ولم تبلغ أيٌّ منها حدّ الأهمية.",
        empty_body=(
            "لا توجد تطورات مهمة اليوم. قد يدل ذلك على:\n\n"
            "- يوم هادئ في المصادر التي تتابعها\n"
            "- حدّ تقييم أعلى من اللازم\n"
            "- حاجة مصادرك إلى التوسيع\n\n"
            "يمكنك:\n\n"
            "1. خفض حدّ الأهمية المضبوط في ملف المعالجة (profile)\n"
            "2. إضافة مصادر أكثر تنوعًا\n"
            "3. التحقق من أن نموذج الذكاء الاصطناعي يعمل كما ينبغي\n"
        ),
        title_daily="نشرة NewsRadar اليومية {date}",
        title_overview="ملخص NewsRadar {date}",
        title_collapsible="نشرة NewsRadar القابلة للطي {date}",
        overview_details="تصلك التفاصيل مادةً مادةً، لتقرأ ما يهمك فقط.",
        item_position="المادة {index} من {total}",
        card_digest_label="النشرة",
        card_read_text="اقرأ النشرة كاملة",
        collapsible_details="افتح اللوحات أدناه لقراءة النشرة كاملة داخل Feishu/Lark.",
        wechat_budget_footer="أرسل ردًّا إلى الروبوت لتجديد حصة الردود في WeChat.",
        wechat_test_message="# اختبار NewsRadar عبر WeChat\n\nهذه رسالة اختبار.",
    ),
    "fr": _catalog(
        header="Briefing quotidien NewsRadar",
        source="Source",
        background="Contexte",
        discussion="Discussion",
        references="Références",
        tags="Étiquettes",
        published_at="{dt:%d/%m/%Y %H:%M}",
        selected_items="Contenus importants sélectionnés : {selected} sur {total} éléments.",
        empty_analyzed="{total} éléments analysés, mais aucun n'a atteint le seuil d'importance.",
        empty_body=(
            "Aucune évolution importante aujourd'hui. Cela peut indiquer :\n"
            "- Une journée calme dans les sources que vous suivez\n"
            "- Le seuil de score de l'IA est trop élevé\n"
            "- Vos sources d'information ont besoin d'être élargies\n\n"
            "Envisagez de :\n"
            "1. Abaisser le seuil configuré pour le profil\n"
            "2. Ajouter des sources d'information plus variées\n"
            "3. Vérifier que le modèle d'IA fonctionne correctement\n"
        ),
        title_daily="Briefing quotidien NewsRadar {date}",
        title_overview="NewsRadar {date} : aperçu",
        title_collapsible="Briefing NewsRadar {date} à panneaux dépliables",
        overview_selected="Éléments importants sélectionnés : {selected} sur {total} éléments récupérés.",
        overview_details=(
            "Les détails vous seront envoyés élément par élément, afin que vous puissiez "
            "ne lire que les sujets qui vous intéressent."
        ),
        item_position="Élément {index}/{total}",
        card_digest_label="Briefing",
        card_read_text="Lire le briefing complet",
        collapsible_details="Dépliez les panneaux ci-dessous pour lire le briefing complet dans Feishu/Lark.",
        wechat_budget_footer="Répondez au robot pour renouveler le quota de réponses WeChat.",
        wechat_test_message="# Test WeChat NewsRadar\n\nCeci est un message de test.",
    ),
}


def get_labels(language: str) -> dict[str, str]:
    return LABELS.get(language.lower(), LABELS["en"])


def block_lead(title: str, language: str) -> str:
    template = get_labels(language)["block_title"]
    if language.lower() == "ar":
        title = title.strip()
        if title.endswith(tuple("!?.:…؟؛")):
            template = "**{title}**"
    return template.format(title=isolate_ltr(title, language))

"""AI topic analysis engine.

Per item: topic category, hook type, engagement score, replicability,
why-it-works and how-to-adapt. Cross items: creator portrait, hook patterns,
best topics, viral-vs-normal comparison. LLM when configured, rule fallback.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from ..llm.client import LLMClient, get_client
from ..schemas.topics import (
    ComparisonRow,
    ContentItem,
    CreatorProfile,
    TopicAnalysis,
    TopicLibraryReport,
)

ITEM_SYSTEM = """你是短视频选题分析师。分析一条内容的结构，输出严格 JSON（不要代码块）：
{
 "topic_category":"知识分享|情感共鸣|热点追踪|生活方式|观点输出|带货种草|剧情搞笑|其他",
 "subtopic":"细分主题，8字内",
 "hook_type":"反常识|痛点共鸣|悬念提问|结果前置|情绪渲染|身份认同|利益驱动|其他",
 "hook_excerpt":"开头钩子原文片段，20字内",
 "emotional_tone":"情绪基调",
 "audience":"目标受众",
 "replicability":1-10整数,
 "keywords":["关键词1","关键词2"],
 "why_it_works":"为什么这样设计能吸引人，60字内",
 "how_to_adapt":"如何借鉴到自己的内容，60字内"
}
只依据提供的元数据，不要编造具体数字。"""

PROFILE_SYSTEM = """你是内容策略顾问。下面是某创作者/某赛道的N条内容分析结果。
输出严格 JSON（不要代码块）：
{
 "niche":"核心领域定位，15字内",
 "tone_summary":"整体语气与表达风格，60字内",
 "signature_hooks":[{"type":"Hook类型","count":数字,"why":"为什么反复使用"}],
 "best_topics":[{"topic":"选题方向","evidence":"数据/分析依据"}],
 "ai_portrait":"创作者画像，120字内，说明擅长什么、内容策略是什么",
 "suggestions":["可执行建议1","建议2","建议3"]
}
只使用输入数据，不要编造新事实。"""


def _tier(item: ContentItem) -> str:
    e = item.engagement
    if e >= 8:
        return "爆款"
    if e >= 4:
        return "潜力"
    if e >= 1:
        return "普通"
    return "数据不足" if item.views is None else "低迷"


def _rule_item(item: ContentItem) -> TopicAnalysis:
    text = f"{item.title} {' '.join(item.tags)} {item.description[:100]}"
    hooks = [
        ("反常识", ("反常识", "别再", "其实", "错了", "真相", "误区", "不是", "居然", "90%")),
        ("痛点共鸣", ("痛点共鸣", "焦虑", "拖延", "累", "穷", "怎么办", "为什么", "总是", "失败")),
        ("悬念提问", ("悬念提问", "?", "？", "吗", "如何", "凭什么", "到底")),
        ("结果前置", ("结果前置", "3分钟", "一眼", "看完", "秒懂", "学会", "搞定", "省下")),
        ("身份认同", ("身份认同", "打工人", "程序员", "宝妈", "大学生", "创业者", "i人", "e人")),
        ("利益驱动", ("利益驱动", "赚钱", "免费", "攻略", "教程", "清单", "收藏", "薅")),
    ]
    hook = "其他"
    for name, kws in hooks:
        if any(k in text for k in kws):
            hook = name
            break
    cats = [
        ("知识分享", ("教程", "科普", "学会", "原理", "攻略", " taught", "知识", "get", "技巧")),
        ("观点输出", ("观点", "认为", "其实", "为什么", "真相", "思维", "认知")),
        ("生活方式", ("vlog", "日常", "生活", "改造", "收纳", "穿搭", "桌面")),
        ("带货种草", ("测评", "推荐", "好物", "入手", "性价比", "开箱")),
        ("热点追踪", ("新规", "热搜", "刚刚", "官宣", "爆了")),
        ("情感共鸣", ("治愈", "孤独", "情绪", "心里话", "深夜")),
    ]
    cat = "其他"
    for name, kws in cats:
        if any(k in text.lower() for k in kws):
            cat = name
            break
    keywords = [t for t in item.tags[:5]] or [item.title[:6]] if item.title else []
    tier = _tier(item)
    score = min(10, max(1, int(item.engagement / 1.5) + (3 if tier == "爆款" else 0)))
    return TopicAnalysis(
        item_id=item.item_id,
        topic_category=cat,
        subtopic=item.title[:8],
        hook_type=hook,
        hook_excerpt=item.title[:20],
        emotional_tone="理性" if cat in ("知识分享", "观点输出") else "轻松",
        audience="泛受众",
        engagement_score=round(item.engagement, 2),
        virality_tier=tier,
        replicability=score,
        keywords=keywords,
        why_it_works=f"以「{hook}」切入，配合{cat}的内容形态，在{item.platform or '平台'}上获得{item.likes or 0}次点赞。",
        how_to_adapt=f"可借鉴其「{hook}」钩子与{cat}结构，换成自己的案例和表达。",
        analyzed_at=None,
        mode="rule",
    )


def _llm_item(item: ContentItem, client: LLMClient) -> TopicAnalysis:
    data = {
        "title": item.title, "platform": item.platform, "author": item.author,
        "tags": item.tags, "description": item.description,
        "transcript_excerpt": item.transcript[:800],
        "views": item.views, "likes": item.likes, "comments": item.comments,
        "shares": item.shares, "collects": item.collects,
    }
    raw = client.chat_json([
        {"role": "system", "content": ITEM_SYSTEM},
        {"role": "user", "content": json.dumps(data, ensure_ascii=False)[:6000]},
    ], temperature=0.3)
    analysis = TopicAnalysis(**{k: raw[k] for k in TopicAnalysis.model_fields if k in raw})
    analysis.item_id = item.item_id
    analysis.engagement_score = round(item.engagement, 2)
    analysis.virality_tier = _tier(item)
    analysis.mode = "llm"
    return analysis


def _compare(items: list[ContentItem], analyses: list[TopicAnalysis]) -> list[ComparisonRow]:
    viral = [a for a in analyses if a.virality_tier == "爆款"]
    normal = [a for a in analyses if a.virality_tier == "普通"]
    if not viral or not normal:
        return []
    by_id = {i.item_id: i for i in items}
    v_hooks = Counter(a.hook_type for a in viral)
    n_hooks = Counter(a.hook_type for a in normal)
    v_topics = Counter(a.topic_category for a in viral)
    n_topics = Counter(a.topic_category for a in normal)
    v_rep = sum(a.replicability for a in viral) / len(viral)
    n_rep = sum(a.replicability for a in normal) / len(normal)
    v_len = sum(len(by_id[a.item_id].title) for a in viral if a.item_id in by_id) / max(len(viral), 1)
    n_len = sum(len(by_id[a.item_id].title) for a in normal if a.item_id in by_id) / max(len(normal), 1)
    v_tags = sum(len(by_id[a.item_id].tags) for a in viral if a.item_id in by_id) / max(len(viral), 1)
    n_tags = sum(len(by_id[a.item_id].tags) for a in normal if a.item_id in by_id) / max(len(normal), 1)
    return [
        ComparisonRow(dimension="主导 Hook", viral_value=v_hooks.most_common(1)[0][0], normal_value=n_hooks.most_common(1)[0][0], delta="—", insight="爆款与普通内容在开头钩子类型上存在差异，优先复用爆款钩子。"),
        ComparisonRow(dimension="主导选题", viral_value=v_topics.most_common(1)[0][0], normal_value=n_topics.most_common(1)[0][0], delta="—", insight="选题品类是爆款的第一分水岭。"),
        ComparisonRow(dimension="可复制性", viral_value=f"{v_rep:.1f}/10", normal_value=f"{n_rep:.1f}/10", delta=f"{v_rep-n_rep:+.1f}", insight="可复制性高的爆款更值得拆解复用。"),
        ComparisonRow(dimension="标题长度", viral_value=f"{v_len:.0f}字", normal_value=f"{n_len:.0f}字", delta=f"{v_len-n_len:+.0f}字", insight="标题长度差异反映信息密度偏好。"),
        ComparisonRow(dimension="标签数量", viral_value=f"{v_tags:.1f}个", normal_value=f"{n_tags:.1f}个", delta=f"{v_tags-n_tags:+.1f}", insight="标签数量影响分发覆盖面。"),
    ]


def _rule_profile(name: str, items: list[ContentItem], analyses: list[TopicAnalysis]) -> CreatorProfile:
    hooks = Counter(a.hook_type for a in analyses)
    topics = Counter(a.topic_category for a in analyses)
    tiers = Counter(a.virality_tier for a in analyses)
    return CreatorProfile(
        name=name,
        n_items=len(items),
        niche=topics.most_common(1)[0][0] if topics else "未识别",
        signature_hooks=[{"type": k, "count": v, "why": "在样本中反复出现的开头策略"} for k, v in hooks.most_common(3)],
        best_topics=[{"topic": a.subtopic, "evidence": f"互动评分 {a.engagement_score}，{a.virality_tier}"} for a in sorted(analyses, key=lambda x: -x.engagement_score)[:4]],
        tone_summary=f"样本中{tiers.get('爆款',0)}条爆款、{tiers.get('潜力',0)}条潜力内容，主导钩子为{hooks.most_common(1)[0][0] if hooks else '未识别'}。",
        consistency_score=round(max(hooks.values()) / len(analyses) * 100, 1) if hooks and analyses else 0,
        ai_portrait="",
    )


def _llm_profile(name: str, items: list[ContentItem], analyses: list[TopicAnalysis], client: LLMClient) -> CreatorProfile:
    payload = {
        "creator_or_cohort": name,
        "n_items": len(items),
        "items": [
            {"title": i.title, "platform": i.platform, "views": i.views, "likes": i.likes,
             "engagement": round(i.engagement, 2), "tags": i.tags,
             "analysis": {"topic": a.topic_category, "hook": a.hook_type, "tone": a.emotional_tone,
                          "replicability": a.replicability, "why": a.why_it_works}}
            for i, a in zip(items, analyses)
        ][:60],
    }
    raw = client.chat_json([
        {"role": "system", "content": PROFILE_SYSTEM},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)[:18000]},
    ], temperature=0.35)
    base = _rule_profile(name, items, analyses)
    if raw.get("niche"):
        base.niche = raw["niche"]
    if raw.get("tone_summary"):
        base.tone_summary = raw["tone_summary"]
    if raw.get("signature_hooks"):
        base.signature_hooks = raw["signature_hooks"]
    if raw.get("best_topics"):
        base.best_topics = raw["best_topics"]
    base.ai_portrait = raw.get("ai_portrait", "")
    return base


def analyze_library(
    name: str,
    creator: str,
    items: list[ContentItem],
    client: LLMClient | None = None,
    use_llm: bool = True,
) -> TopicLibraryReport:
    cli = client if client is not None else get_client()
    use_llm = use_llm and cli.configured
    analyses: list[TopicAnalysis] = []
    errors: list[str] = []
    for item in items:
        try:
            analyses.append(_llm_item(item, cli) if use_llm else _rule_item(item))
        except Exception as exc:
            errors.append(f"{item.item_id}: {type(exc).__name__}")
            analyses.append(_rule_item(item))

    # Re-tier by relative percentile so viral-vs-normal comparison is meaningful
    # regardless of platform-specific engagement scales.
    engs = sorted(a.engagement_score for a in analyses)
    if len(engs) >= 4:
        q1, q3 = engs[len(engs)//4], engs[len(engs)*3//4]
        for a in analyses:
            if a.engagement_score >= q3:
                a.virality_tier = "爆款"
            elif a.engagement_score >= q1:
                a.virality_tier = "潜力"
            else:
                a.virality_tier = "普通" if a.engagement_score > 0 else "数据不足"

    profile_name = creator or name
    if use_llm:
        try:
            profile = _llm_profile(profile_name, items, analyses, cli)
        except Exception as exc:
            errors.append(f"profile: {type(exc).__name__}")
            profile = _rule_profile(profile_name, items, analyses)
    else:
        profile = _rule_profile(profile_name, items, analyses)

    comparison = _compare(items, analyses)
    topic_dist = dict(Counter(a.topic_category for a in analyses))
    hook_dist = dict(Counter(a.hook_type for a in analyses))
    tier_dist = dict(Counter(a.virality_tier for a in analyses))
    ranked = sorted(zip(items, analyses), key=lambda x: -x[0].engagement)[:10]
    scatter = [{"title": i.title[:24], "views": i.views or 0, "engagement": round(i.engagement, 2),
                "tier": a.virality_tier, "hook": a.hook_type} for i, a in zip(items, analyses)]
    top_items = [{"title": i.title, "url": i.url, "platform": i.platform,
                  "views": i.views, "likes": i.likes, "engagement": round(i.engagement, 2),
                  "hook": a.hook_type, "topic": a.topic_category, "why": a.why_it_works}
                 for i, a in ranked]
    suggestions = [
        f"样本中主导 Hook 为「{max(hook_dist, key=hook_dist.get)}」，占 {round(max(hook_dist.values())/len(analyses)*100)}%，可作为默认开头策略。",
        f"最佳选题方向是「{max(topic_dist, key=topic_dist.get)}」，建议围绕该方向做系列化。",
    ]
    if comparison:
        suggestions.append(f"爆款与普通内容的主要差异在「{comparison[0].dimension}」，优先复用爆款的这一要素。")
    suggestions.append("只借鉴结构与选题角度，不要复制原作者文案、素材和人设。")
    if errors:
        suggestions.append(f"部分条目分析降级为规则版（{len(errors)} 条），可检查接口配置后重新分析。")

    return TopicLibraryReport(
        library_id="",
        name=name,
        mode="llm" if use_llm else "rule",
        model=cli.model if use_llm else "",
        n_items=len(items),
        analyses=analyses,
        profile=profile,
        comparison=comparison,
        topic_distribution=topic_dist,
        hook_distribution=hook_dist,
        tier_distribution=tier_dist,
        scatter=scatter,
        top_items=top_items,
        suggestions=suggestions,
    )

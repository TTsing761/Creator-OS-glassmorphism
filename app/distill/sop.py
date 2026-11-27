"""Workflow distillation: turn variance + clusters into a usable SOP.

Two layers:
  1. Rule-based (always available, deterministic) - builds a concrete
     "template" from invariant features and a "variable slots" list.
  2. Optional LLM refinement - asks a model to write a natural-language
     creator playbook from the structured facts. Never invents numbers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
from ..schemas import StyleSpec
from .cluster import ClusterReport
from .features import FeatureRow
from .variance import VarianceReport


@dataclass
class WorkflowReport:
    creator: str
    n_videos: int
    invariant_template: dict[str, Any]
    variable_slots: list[dict[str, Any]]
    cluster_notes: dict[str, Any]
    sop_markdown: str
    llm_playbook: str | None = None
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "creator": self.creator,
            "n_videos": self.n_videos,
            "invariant_template": self.invariant_template,
            "variable_slots": self.variable_slots,
            "cluster_notes": self.cluster_notes,
            "sop_markdown": self.sop_markdown,
            "llm_playbook": self.llm_playbook,
            "warnings": self.warnings,
        }


_GROUP_ORDER = ["选题策略", "内容结构", "脚本结构", "叙事语气", "画面色调", "镜头语言", "剪辑节奏", "字幕风格", "配乐与人声"]


def _template_table(variance: VarianceReport) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for group in _GROUP_ORDER:
        items = [
            {
                "feature": f.label,
                "value": f.typical_value,
                "dispersion": round(f.dispersion, 4),
                "classification": f.classification,
            }
            for f in variance.features
            if f.group == group and f.classification in ("invariant", "semi-stable")
        ]
        if items:
            out[group] = items
    return out


def _variable_slots(variance: VarianceReport) -> list[dict[str, Any]]:
    return [
        {
            "group": f.group,
            "feature": f.label,
            "observed_range": f.details,
            "typical_or_mode": f.typical_value,
        }
        for f in variance.features
        if f.classification == "variable"
    ]


def _render_markdown(
    creator: str,
    n_videos: int,
    template: dict[str, Any],
    slots: list[dict[str, Any]],
    clusters: ClusterReport,
    specs: list[StyleSpec],
) -> str:
    lines = [
        f"# 创作者工作流手册：{creator or '未命名创作者'}",
        "",
        f"> 基于 {n_videos} 条视频的自动归纳。稳定特征来自跨视频低方差项，"
        f"变量项是需要每期重新决策的槽位。",
        "",
        "## 一、已蒸馏的稳定模板（不要每期重想）",
        "",
    ]
    for group, items in template.items():
        lines.append(f"### {group}")
        lines.append("")
        for it in items:
            lines.append(f"- **{it['feature']}**：{it['value']}（离散度 {it['dispersion']}，{it['classification']}）")
        lines.append("")

    lines += ["## 二、变量槽位（每期需要填写）", ""]
    if slots:
        for s in slots:
            lines.append(f"- **{s['feature']}**（{s['group']}）：观察值 {s['observed_range']}")
    else:
        lines.append("- 本次样本未发现明显变量，建议增加视频数量。")
    lines.append("")

    lines += ["## 三、脚本骨架（从样本归纳）", ""]
    structures: dict[str, int] = {}
    hooks: list[str] = []
    for s in specs:
        pattern = s.narrative.storytelling_pattern or "未识别"
        structures[pattern] = structures.get(pattern, 0) + 1
        if s.content.hook:
            hooks.append(s.content.hook)
    for pattern, count in sorted(structures.items(), key=lambda x: -x[1]):
        lines.append(f"- 叙事结构：{pattern}（{count}/{n_videos} 条）")
    if hooks:
        lines.append("- 高频钩子开头：")
        for h in hooks[:5]:
            lines.append(f"  - 「{h}」")
    lines.append("")

    lines += ["## 四、拍摄与剪辑执行清单", ""]
    for group in ("画面色调", "镜头语言", "剪辑节奏", "字幕风格", "配乐与人声"):
        items = template.get(group, [])
        if items:
            lines.append(f"### {group}")
            for it in items:
                lines.append(f"- [ ] {it['feature']} = {it['value']}")
            lines.append("")

    lines += [
        "## 五、聚类结果",
        "",
        f"- 算法：{clusters.algorithm}，识别出 {clusters.n_clusters} 个簇",
        f"- 各簇规模：{clusters.sizes}",
    ]
    if clusters.noise:
        lines.append(f"- 离群视频：{', '.join(clusters.noise)}")
    lines.append("")
    lines.append("> 版权边界：以上为风格与结构抽象，不包含原片素材、文案原句、音乐或人物形象，请勿直接复制。")
    return "\n".join(lines)


LLM_PROMPT = """你是一位资深短视频制作人。下面是系统从一位创作者的多条视频中自动测量的风格特征与归纳结果。
请把它改写成一份可执行的"创作者工作流手册"，语气专业、具体、可直接照着做。

硬性要求：
1. 只能使用下面提供的数字和类别，禁止编造任何新数值。
2. 区分"稳定风格"（每期保持）和"变量槽位"（每期重填）。
3. 输出 Markdown，包含：选题策略、脚本骨架、拍摄清单、剪辑与字幕规范、配乐规范、复用流程。
4. 结尾提醒：只抽象风格，不复制他人素材与文案。

数据：
{data}
"""


def _call_llm(payload: dict[str, Any]) -> str:
    if not LLM_BASE_URL:
        return ""
    url = LLM_BASE_URL.rstrip("/") + "/chat/completions"
    body = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "user", "content": LLM_PROMPT.format(data=json.dumps(payload, ensure_ascii=False)[:12000])}
        ],
        "temperature": 0.3,
    }
    with httpx.Client(timeout=120) as client:
        r = client.post(url, json=body, headers={"Authorization": f"Bearer {LLM_API_KEY}"})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


def build_workflow(
    specs: list[StyleSpec],
    rows: list[FeatureRow],
    variance: VarianceReport,
    clusters: ClusterReport,
    use_llm: bool = False,
) -> WorkflowReport:
    creator = next((s.video.creator for s in specs if s.video.creator), "")
    template = _template_table(variance)
    slots = _variable_slots(variance)
    md = _render_markdown(creator, len(specs), template, slots, clusters, specs)

    playbook = None
    warnings: list[str] = []
    if use_llm:
        try:
            playbook = _call_llm({
                "invariant_template": template,
                "variable_slots": slots,
                "clusters": clusters.as_dict(),
            })
        except Exception as exc:
            warnings.append(f"LLM 归纳失败，已保留规则版手册：{type(exc).__name__}: {exc}")
    elif not LLM_BASE_URL:
        warnings.append("未配置 LLM_BASE_URL，使用规则版手册（可离线运行）")

    if len(specs) < 3:
        warnings.append("建议至少 3 条视频再做工作流蒸馏，2 条的统计稳定性不足")

    return WorkflowReport(
        creator=creator,
        n_videos=len(specs),
        invariant_template=template,
        variable_slots=slots,
        cluster_notes=clusters.as_dict(),
        sop_markdown=md,
        llm_playbook=playbook,
        warnings=warnings,
    )

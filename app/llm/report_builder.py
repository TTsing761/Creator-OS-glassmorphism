"""Build an AIReport from a StyleSpec.

LLM mode: send the full structured measurements to the model, ask for JSON in
the exact shape of AIReport; validate and merge with deterministic numbers
(rhythm curve, palette, cut distribution) so charts are never hallucinated.

Rule mode: deterministic fallback so the UI is fully functional offline.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import DATA_DIR
from ..schemas import StyleSpec
from ..schemas.report import (
    AIReport,
    ContentAnalysis,
    Dimensions,
    EditingAnalysis,
    Overview,
    StyleAnalysis,
    Suggestions,
)
from .client import LLMClient, get_client

REPORT_DIR = DATA_DIR / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


SYSTEM_PROMPT = """你是一位资深的短视频内容分析师与剪辑指导。你会收到一段视频的机器测量数据（JSON），请用中文写一份专业、具体、有洞察的分析报告。

要求：
1. 严格只输出 JSON，不要 markdown 代码块，不要任何解释文字。
2. 所有 JSON 字符串字段必须是中文，语气专业但可读。
3. 数字与事实只引用输入数据中出现的值，禁止编造新数值。
4. 分析要有观点：解释「为什么这样设计」「对观众产生什么效果」「哪里可以改进」。
5. 每个 *_reading 字段 80-160 字，insights/improvements/strengths 每条 30-60 字。

JSON 结构（字段名必须完全一致）：
{
  "overview": {"title": "标题", "one_line": "一句话总结", "tags": ["标签1","标签2"], "overall_score": 0-100},
  "content": {
    "topic_reading": "...", "core_message_reading": "...", "structure_evaluation": "...",
    "audience_fit": "...", "insights": ["..."], "key_moments": [{"time":"0-3s","label":"...","why":"..."}]
  },
  "editing": {
    "pacing_evaluation": "...", "cut_reading": "...", "camera_reading": "...",
    "transition_reading": "...", "score": 0-100
  },
  "style": {
    "color_reading": "...", "composition_reading": "...", "caption_reading": "...",
    "audio_reading": "...", "narrative_reading": "...", "style_tags": ["..."], "summary": "..."
  },
  "dimensions": {
    "content_depth": 0-100, "pacing": 0-100, "visual_style": 0-100,
    "audio_design": 0-100, "narrative": 0-100
  },
  "suggestions": {"strengths": ["..."], "improvements": ["..."]}
}
"""


def _compact_spec(spec: StyleSpec) -> dict[str, Any]:
    """Only fields worth sending to the model (drops empty/null noise)."""
    v = spec.video.model_dump(mode="json")
    return {
        "video": {
            "duration_sec": v.get("duration_sec"),
            "resolution": v.get("resolution"),
            "aspect_ratio": v.get("aspect_ratio"),
        },
        "content": json.loads(spec.content.model_dump_json(exclude_none=True)),
        "visual": json.loads(spec.visual.model_dump_json(exclude_none=True)),
        "editing": json.loads(spec.editing.model_dump_json(exclude_none=True)),
        "captions": json.loads(spec.captions.model_dump_json(exclude_none=True)),
        "audio": json.loads(spec.audio.model_dump_json(exclude_none=True)),
        "narrative": json.loads(spec.narrative.model_dump_json(exclude_none=True)),
        "limitations": spec.meta.limitations,
    }


def _deterministic_payload(spec: StyleSpec) -> dict[str, Any]:
    """Charts read these directly - never taken from LLM output."""
    return {
        "rhythm_curve": spec.editing.pacing.curve,
        "rhythm_labels": spec.editing.pacing.curve_labels,
        "palette": spec.visual.color.palette_hex,
        "cut_distribution": spec.editing.cuts.cut_types,
        "emotion_curve": spec.narrative.emotion_curve,
    }


def _clamp(v: Any, lo: float = 0, hi: float = 100) -> float:
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return 0.0


def build_report(spec: StyleSpec, client: LLMClient | None = None) -> AIReport:
    """Generate a full AIReport. Uses LLM when configured, else rule fallback."""
    cli = client if client is not None else get_client()
    det = _deterministic_payload(spec)

    if cli.configured:
        try:
            data = cli.chat_json([
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "视频测量数据：\n" + json.dumps(_compact_spec(spec), ensure_ascii=False)[:16000]},
            ], temperature=0.35)
            return _from_llm(spec, data, det, cli.model)
        except Exception as exc:
            report = _from_rules(spec, det)
            report.disclaimer = f"LLM 调用失败（{type(exc).__name__}: {exc}），已降级为规则版报告。"
            return report

    report = _from_rules(spec, det)
    report.disclaimer = "未配置大模型接口，当前为规则版报告。配置 REELDISTILL_LLM_BASE_URL 后可生成 AI 深度分析。"
    return report


def _from_llm(spec: StyleSpec, data: dict[str, Any], det: dict[str, Any], model: str) -> AIReport:
    ov = data.get("overview", {})
    ct = data.get("content", {})
    ed = data.get("editing", {})
    st = data.get("style", {})
    dm = data.get("dimensions", {})
    sg = data.get("suggestions", {})

    # Charts are overwritten with measured values, never LLM guesses.
    ed["rhythm_curve"] = det["rhythm_curve"]
    ed["cut_distribution"] = det["cut_distribution"]
    st["palette"] = det["palette"]

    return AIReport(
        video_id=spec.video.video_id,
        mode="llm",
        model=model,
        overview=Overview(
            title=ov.get("title") or spec.content.topic or "未命名视频",
            one_line=ov.get("one_line") or "",
            tags=ov.get("tags") or [],
            overall_score=_clamp(ov.get("overall_score")),
        ),
        content=ContentAnalysis(**{k: ct[k] for k in ContentAnalysis.model_fields if k in ct}),
        editing=EditingAnalysis(**{k: ed[k] for k in EditingAnalysis.model_fields if k in ed}),
        style=StyleAnalysis(**{k: st[k] for k in StyleAnalysis.model_fields if k in st}),
        dimensions=Dimensions(**{k: _clamp(dm.get(k)) for k in Dimensions.model_fields}),
        suggestions=Suggestions(**{k: sg[k] for k in Suggestions.model_fields if k in sg}),
    )


def _score_from_features(spec: StyleSpec) -> Dimensions:
    """Simple normalized scoring used by rule mode."""
    e, a, v, n, c = spec.editing, spec.audio, spec.visual, spec.narrative, spec.content
    cpm = e.cuts.cuts_per_minute or 0
    chars = len((c.transcript_excerpt or "").replace(" ", ""))
    # 有转写才谈内容深度；没有输入就给中性分，不假装评价过
    depth = _clamp(52 + min(chars / 40, 30)) if chars else 50
    return Dimensions(
        content_depth=depth,
        pacing=_clamp(min(cpm * 12, 100)),
        visual_style=_clamp(50 + (v.color.saturation_mean or 0) * 60),
        audio_design=_clamp(40 + (1 if a.music.has_music else 0) * 25 + (1 if a.sfx.sfx_count else 0) * 5),
        narrative=_clamp(50 + len(n.tone_words) * 8),
    )


def _from_rules(spec: StyleSpec, det: dict[str, Any]) -> AIReport:
    c, e, v, cap, a, n = (
        spec.content, spec.editing, spec.visual, spec.captions, spec.audio, spec.narrative
    )
    dims = _score_from_features(spec)
    cpm = e.cuts.cuts_per_minute or 0
    tags = [x for x in [c.content_category, v.color.grade_name, n.tone] if x][:5]
    style_tags = [x for x in [v.color.grade_name, cap.font_style_guess, a.music.genre, n.persona] if x]

    excerpt = (c.transcript_excerpt or "").strip()
    has_text = bool(excerpt)
    if has_text:
        head = excerpt[:110].replace("\n", " ")
        topic_reading = (
            f"已转写口播文本（约 {len(excerpt)} 字，摘要如下），但规则模式不做语义归纳；"
            f"具体选题与核心信息的判断请配置大模型后重新生成。原文开头：「{head}」"
        )
        core_message_reading = (
            f"开篇钩子为「{c.hook or excerpt[:40]}」，随后按 {len(c.structure)} 段推进。"
            f"语义层面的核心表达需大模型解读，此处不臆测。"
        )
        structure_evaluation = (
            f"按检测到的剪辑点，口播被切成 {len(c.structure)} 段："
            + " → ".join(x.label for x in c.structure[:6])
            + "。每段文本见上方时间轴，均为转写原文。"
        )
    else:
        topic_reading = "本条视频没有可用的口播文本（无语音轨，或未加载 ASR 模型），选题与核心信息不做推断。"
        core_message_reading = "缺少口播/字幕文本，规则模式无法判断核心表达；接入大模型并完成语音转写后可自动补全。"
        structure_evaluation = (
            f"未能按文本切分内容结构，仅检测到 {e.cuts.total_cuts or 0} 个剪辑点。"
            "视觉与剪辑维度为实测值，仍可参考。"
        )

    content = ContentAnalysis(
        topic_reading=topic_reading,
        core_message_reading=core_message_reading,
        structure_evaluation=structure_evaluation,
        audience_fit=f"语速{a.voice.words_per_minute or '-'} 字/分、{cap.words_per_caption_mean or '-'} 字/条字幕的组合，{('信息密度较高，适合注意力集中的受众' if (a.voice.words_per_minute or 0) > 240 else '节奏适中，对普通观众友好')}。",
        insights=(
            ([f"关键词锚点：{'、'.join(c.keywords[:4])}"] if c.keywords else [])
            + [f"叙事人设：{n.persona or '未识别'}，语气{n.tone or '未识别'}"]
            + (["口播原文见 transcript_excerpt，可逐字核对"] if has_text else [])
        ),
        key_moments=[
            {"time": f"{x.start:.0f}-{x.end:.0f}s", "label": x.label, "why": "转写文本按剪辑点切段"}
            for x in c.structure[:4]
        ],
    )
    editing = EditingAnalysis(
        pacing_evaluation=f"全片每分钟{cpm}次剪辑，平均镜头{e.cuts.avg_shot_length_sec or '-'}秒。节奏曲线显示开头{e.pacing.opening_cuts_per_min or '-'}、中段{e.pacing.middle_cuts_per_min or '-'}、结尾{e.pacing.ending_cuts_per_min or '-'} 次/分钟。",
        cut_reading=f"共检测到{e.cuts.total_cuts or 0}个剪辑点，主导转场为{e.transitions.dominant or '硬切'}。卡点比例{e.pacing.cut_on_beat_ratio or 0}。",
        camera_reading=f"主导景别{dominant_key(v.camera.shot_scales)}，固定机位占比{dominant_key(v.camera.movements)}。人脸出镜{v.composition.face_onscreen_ratio or 0}，构图偏{v.composition.face_position or '居中'}。",
        transition_reading=f"转场类型：{json.dumps(e.transitions.types, ensure_ascii=False)}。",
        rhythm_curve=det["rhythm_curve"],
        cut_distribution=det["cut_distribution"],
        score=dims.pacing,
    )
    style = StyleAnalysis(
        color_reading=f"调色风格为{v.color.grade_name or '未识别'}，主色板{det['palette'] or '未提取'}，亮度{v.color.brightness_mean or '-'}、饱和度{v.color.saturation_mean or '-'}。",
        composition_reading=f"三分构图占比{v.composition.rule_of_thirds_ratio or 0}，人脸平均大小占比{v.composition.face_avg_size_ratio or 0}。",
        caption_reading=f"字幕位于{cap.position or '未识别'}，字体{cap.font_style_guess or '未识别'}，平均{cap.words_per_caption_mean or '-'}字/条、停留{cap.avg_hold_sec or '-'}秒，强调方式为{cap.emphasis_style or '未识别'}。",
        audio_reading=f"人声{a.voice.tone_description or n.tone or '未识别'}，语速{a.voice.words_per_minute or '-'}wpm。配乐{('有，' + (a.music.genre or '') + ' ' + str(a.music.bpm or '') + ' BPM') if a.music.has_music else '未检测'}，音效{a.sfx.sfx_count or 0}个。",
        narrative_reading=f"叙事语气{n.tone or '未识别'}，人设{n.persona or '未识别'}，句式{n.sentence_style or '未识别'}。",
        palette=det["palette"],
        style_tags=style_tags,
        summary=(
            f"整体呈现{', '.join(style_tags)}的风格特征。"
            if style_tags else
            f"实测：{len(det['palette'])} 个主色、亮度 {v.color.brightness_mean or '-'}、"
            f"饱和度 {v.color.saturation_mean or '-'}、每分钟 {cpm} 次剪辑。"
            f"风格命名需大模型结合内容判断。"
        ),
    )
    overall = round(sum(dims.model_dump().values()) / 5)

    measured = []
    if e.cuts.total_cuts:
        measured.append(f"实测 {e.cuts.total_cuts} 个剪辑点（{cpm} 次/分钟）")
    if det["palette"]:
        measured.append(f"实测 {len(det['palette'])} 个主色")
    if a.music.bpm:
        measured.append(f"实测配乐 {a.music.bpm} BPM")
    if excerpt:
        measured.append(f"转写 {len(excerpt)} 字口播")

    improvements = ["补上开头 3 秒的视觉钩子强度测试", "在节奏曲线中段制造一次变化"]
    if not excerpt:
        improvements.insert(0, "接入 ASR + 大模型，补全选题与核心表达的语义分析")
    if not cap.font_style_guess:
        improvements.append("字幕/花字样式未识别，可加 OCR 检测字重与描边")

    return AIReport(
        video_id=spec.video.video_id,
        mode="rule",
        overview=Overview(title=c.topic or spec.video.filename or "", one_line=style.summary, tags=tags, overall_score=overall),
        content=content,
        editing=editing,
        style=style,
        dimensions=dims,
        suggestions=Suggestions(
            strengths=measured or ["已完成基础测量，但可用证据较少"],
            improvements=improvements,
        ),
    )


def dominant_key(mapping: dict[str, Any]) -> str:
    if not mapping:
        return "未识别"
    return max(mapping, key=lambda k: mapping[k] if isinstance(mapping[k], (int, float)) else 0)


def save_report(report: AIReport) -> Path:
    path = REPORT_DIR / f"{report.video_id}.report.json"
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_report(video_id: str) -> AIReport | None:
    path = REPORT_DIR / f"{video_id}.report.json"
    if not path.exists():
        return None
    return AIReport.model_validate_json(path.read_text(encoding="utf-8"))

"""Flatten a StyleSpec into a fixed feature vector for cross-video comparison.

Design principle: separate NUMERIC features (distance-based clustering) from
CATEGORICAL features (mode / distribution analysis). Each feature carries a
human-readable label and a group, so the workflow report can say "色调" instead
of "color.brightness_mean".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..schemas import StyleSpec


@dataclass
class FeatureRow:
    video_id: str
    creator: str
    numeric: dict[str, float] = field(default_factory=dict)
    categorical: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    def as_vector(self, columns: list[str]) -> list[float]:
        return [self.numeric.get(c, 0.0) for c in columns]


# (path, label, group, kind) - single source of truth for feature catalog
CATALOG: list[tuple[str, str, str, str]] = [
    # content
    ("duration_sec", "视频时长", "内容结构", "num"),
    ("hook_len", "钩子字数", "内容结构", "num"),
    ("key_point_count", "要点数量", "内容结构", "num"),
    ("structure_stage_count", "结构段落数", "内容结构", "num"),
    ("topic_category", "内容品类", "选题策略", "cat"),
    ("audience", "目标受众", "选题策略", "cat"),
    ("story_pattern", "叙事结构", "脚本结构", "cat"),
    # visual
    ("brightness", "平均亮度", "画面色调", "num"),
    ("saturation", "平均饱和度", "画面色调", "num"),
    ("contrast", "对比度", "画面色调", "num"),
    ("temp_cold", "冷色调倾向", "画面色调", "num"),
    ("thirds_ratio", "三分构图占比", "镜头语言", "num"),
    ("face_ratio", "人脸出镜占比", "镜头语言", "num"),
    ("face_size", "人脸平均大小", "镜头语言", "num"),
    ("push_in_count", "推近次数", "镜头语言", "num"),
    ("movement_fixed_ratio", "固定机位占比", "镜头语言", "num"),
    ("grade_name", "调色风格", "画面色调", "cat"),
    ("face_position", "人脸位置", "镜头语言", "cat"),
    ("dominant_scale", "主导景别", "镜头语言", "cat"),
    # editing
    ("cuts_total", "剪辑点总数", "剪辑节奏", "num"),
    ("cuts_per_min", "每分钟剪辑", "剪辑节奏", "num"),
    ("avg_shot_sec", "平均镜头时长", "剪辑节奏", "num"),
    ("pacing_open", "开头剪辑密度", "剪辑节奏", "num"),
    ("pacing_mid", "中段剪辑密度", "剪辑节奏", "num"),
    ("pacing_end", "结尾剪辑密度", "剪辑节奏", "num"),
    ("cut_on_beat", "卡点比例", "剪辑节奏", "num"),
    ("transition_dominant", "主导转场", "剪辑节奏", "cat"),
    # captions
    ("caption_words", "单条字幕词数", "字幕风格", "num"),
    ("caption_hold", "字幕停留秒数", "字幕风格", "num"),
    ("caption_font", "字体风格", "字幕风格", "cat"),
    ("caption_position", "字幕位置", "字幕风格", "cat"),
    ("caption_emphasis", "强调方式", "字幕风格", "cat"),
    # audio
    ("wpm", "语速", "配乐与人声", "num"),
    ("pause_count", "停顿次数", "配乐与人声", "num"),
    ("lufs", "人声响度", "配乐与人声", "num"),
    ("bpm", "配乐 BPM", "配乐与人声", "num"),
    ("bed_lufs", "配乐响度", "配乐与人声", "num"),
    ("sfx_count", "音效数量", "配乐与人声", "num"),
    ("silence_ratio", "静音占比", "配乐与人声", "num"),
    ("music_genre", "音乐流派", "配乐与人声", "cat"),
    ("music_mood", "音乐情绪", "配乐与人声", "cat"),
    # narrative
    ("tone_arousal", "语气强度", "叙事语气", "num"),
    ("persona", "人设", "叙事语气", "cat"),
    ("tone", "语气", "叙事语气", "cat"),
]


def feature_catalog() -> list[dict[str, str]]:
    return [
        {"key": k, "label": label, "group": group, "kind": kind}
        for k, label, group, kind in CATALOG
    ]


NUM_COLUMNS = [k for k, _, _, kind in CATALOG if kind == "num"]
CAT_COLUMNS = [k for k, _, _, kind in CATALOG if kind == "cat"]
LABELS = {k: label for k, label, _, _ in CATALOG}
GROUPS = {k: group for k, _, group, _ in CATALOG}


def _num(x: Any) -> float | None:
    if x is None:
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _dominant(mapping: dict[str, Any]) -> tuple[str, float]:
    if not mapping:
        return "", 0.0
    k = max(mapping, key=lambda x: mapping[x] if isinstance(mapping[x], (int, float)) else 0)
    v = mapping[k]
    return k, float(v) if isinstance(v, (int, float)) else 0.0


def flatten_style(spec: StyleSpec) -> FeatureRow:
    n: dict[str, float] = {}
    c: dict[str, Any] = {}
    v, e, cap, a, nar = spec.visual, spec.editing, spec.captions, spec.audio, spec.narrative
    content = spec.content

    def put(key: str, value: Any) -> None:
        f = _num(value)
        if f is not None:
            n[key] = f

    put("duration_sec", spec.video.duration_sec)
    put("hook_len", len(content.hook))
    put("key_point_count", len(content.key_points))
    put("structure_stage_count", len(content.structure))
    c["topic_category"] = content.content_category
    c["audience"] = content.target_audience
    c["story_pattern"] = nar.storytelling_pattern

    put("brightness", v.color.brightness_mean)
    put("saturation", v.color.saturation_mean)
    put("contrast", v.color.contrast)
    put("temp_cold", 1.0 if "冷" in v.color.dominant_temperature else 0.0)
    put("thirds_ratio", v.composition.rule_of_thirds_ratio)
    put("face_ratio", v.composition.face_onscreen_ratio)
    put("face_size", v.composition.face_avg_size_ratio)
    put("push_in_count", v.camera.push_in_count)
    scale, _ = _dominant(v.camera.shot_scales)
    movement, movement_value = _dominant(v.camera.movements)
    put("movement_fixed_ratio", movement_value if movement == "固定" else 0.0)
    c["grade_name"] = v.color.grade_name
    c["face_position"] = v.composition.face_position
    c["dominant_scale"] = scale

    put("cuts_total", e.cuts.total_cuts)
    put("cuts_per_min", e.cuts.cuts_per_minute)
    put("avg_shot_sec", e.cuts.avg_shot_length_sec)
    curve = e.pacing.curve
    if curve:
        put("pacing_open", sum(curve[:2]) / 2)
        put("pacing_mid", sum(curve[2:6]) / 4)
        put("pacing_end", sum(curve[6:]) / len(curve[6:]))
    put("cut_on_beat", e.pacing.cut_on_beat_ratio)
    c["transition_dominant"] = e.transitions.dominant

    put("caption_words", cap.words_per_caption_mean)
    put("caption_hold", cap.avg_hold_sec)
    c["caption_font"] = cap.font_style_guess
    c["caption_position"] = cap.position
    c["caption_emphasis"] = cap.emphasis_style

    put("wpm", a.voice.words_per_minute)
    put("pause_count", a.voice.pause_count)
    put("lufs", a.voice.loudness_lufs)
    put("bpm", a.music.bpm)
    put("bed_lufs", a.music.bed_loudness_lufs)
    put("sfx_count", a.sfx.sfx_count)
    put("silence_ratio", a.silence_ratio)
    c["music_genre"] = a.music.genre
    c["music_mood"] = a.music.mood

    curve = nar.emotion_curve
    put("tone_arousal", (sum(curve) / len(curve)) if curve else None)
    c["persona"] = nar.persona
    c["tone"] = nar.tone

    return FeatureRow(
        video_id=spec.video.video_id,
        creator=spec.video.creator or "",
        numeric=n,
        categorical=c,
        meta={
            "topic": content.topic,
            "duration": spec.video.duration_sec,
            "analyzer": spec.meta.analyzer,
        },
    )

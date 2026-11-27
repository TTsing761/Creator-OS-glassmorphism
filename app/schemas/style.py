"""Unified style specification.

Every analyzer (mock, reverse-video, openvideo, built-in) normalizes its output
into this schema, so downstream distillation never cares which backend produced
the data. Confidence tags follow reverse-video's convention:
measured (instrument reading), heard (audio model), seen (human/VLM read),
inferred (LLM reasoning).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Confidence = Literal["measured", "heard", "seen", "inferred", "unknown"]


class _Tagged(BaseModel):
    """Base for values that carry a confidence tag."""

    confidence: Confidence = "unknown"


class VideoIdentity(BaseModel):
    video_id: str
    filename: str | None = None
    source_url: str | None = None
    creator: str | None = None
    duration_sec: float = 0.0
    resolution: tuple[int, int] | None = None
    fps: float | None = None
    aspect_ratio: str | None = None
    uploaded_at: datetime | None = None
    file_size_bytes: int | None = None
    sha256: str | None = None


class TimedSpan(BaseModel):
    start: float
    end: float
    label: str
    confidence: Confidence = "inferred"


class ContentProfile(BaseModel):
    """选题与内容结构。"""

    topic: str = ""
    subtopic: str = ""
    core_message: str = ""
    content_category: str = ""
    target_audience: str = ""
    keywords: list[str] = Field(default_factory=list)
    key_points: list[str] = Field(default_factory=list)
    structure: list[TimedSpan] = Field(default_factory=list)
    hook: str = ""
    hook_words: list[str] = Field(default_factory=list)
    cta: str = ""
    transcript_excerpt: str = ""
    topic_confidence: Confidence = "inferred"


class ColorStats(BaseModel):
    palette_hex: list[str] = Field(default_factory=list)
    dominant_temperature: str = ""
    brightness_mean: float | None = None
    contrast: float | None = None
    saturation_mean: float | None = None
    grade_name: str = ""
    light_vs_dark: str = ""


class CompositionStats(BaseModel):
    rule_of_thirds_ratio: float | None = None
    face_onscreen_ratio: float | None = None
    face_avg_size_ratio: float | None = None
    face_position: str = ""
    subject_count_mean: float | None = None


class CameraStats(BaseModel):
    shot_scales: dict[str, float] = Field(default_factory=dict)
    movements: dict[str, float] = Field(default_factory=dict)
    push_in_count: int | None = None
    zoom_count: int | None = None
    handheld_ratio: float | None = None


class VisualStyle(BaseModel):
    color: ColorStats = Field(default_factory=ColorStats)
    composition: CompositionStats = Field(default_factory=CompositionStats)
    camera: CameraStats = Field(default_factory=CameraStats)
    visual_motif: list[str] = Field(default_factory=list)
    confidence: Confidence = "unknown"


class CutStats(BaseModel):
    total_cuts: int | None = None
    cuts_per_minute: float | None = None
    cut_types: dict[str, int] = Field(default_factory=dict)
    avg_shot_length_sec: float | None = None
    median_shot_length_sec: float | None = None
    shortest_shot_sec: float | None = None
    longest_shot_sec: float | None = None


class PacingStats(BaseModel):
    """节奏曲线：把视频等分成 N 段，记录每段剪辑密度。"""

    curve: list[float] = Field(default_factory=list)
    curve_labels: list[str] = Field(default_factory=list)
    opening_cuts_per_min: float | None = None
    middle_cuts_per_min: float | None = None
    ending_cuts_per_min: float | None = None
    cut_on_beat_ratio: float | None = None


class TransitionStats(BaseModel):
    types: dict[str, int] = Field(default_factory=dict)
    dominant: str = ""


class EditingStyle(BaseModel):
    cuts: CutStats = Field(default_factory=CutStats)
    pacing: PacingStats = Field(default_factory=PacingStats)
    transitions: TransitionStats = Field(default_factory=TransitionStats)
    confidence: Confidence = "unknown"


class CaptionStyle(BaseModel):
    has_captions: bool = False
    position: str = ""
    font_style_guess: str = ""
    font_color: str = ""
    background_style: str = ""
    words_per_caption_mean: float | None = None
    avg_hold_sec: float | None = None
    emphasis_style: str = ""
    language: str = ""
    confidence: Confidence = "unknown"


class VoiceStats(BaseModel):
    words_per_minute: float | None = None
    pause_count: int | None = None
    avg_pause_sec: float | None = None
    loudness_lufs: float | None = None
    tone_description: str = ""
    voice_type: str = ""


class MusicStats(BaseModel):
    has_music: bool = False
    bpm: float | None = None
    genre: str = ""
    mood: str = ""
    instruments: list[str] = Field(default_factory=list)
    bed_loudness_lufs: float | None = None
    music_start_sec: float | None = None
    cue_timings: list[float] = Field(default_factory=list)


class SfxStats(BaseModel):
    sfx_count: int | None = None
    sfx_types: list[str] = Field(default_factory=list)
    sfx_positions: list[float] = Field(default_factory=list)


class AudioStyle(BaseModel):
    voice: VoiceStats = Field(default_factory=VoiceStats)
    music: MusicStats = Field(default_factory=MusicStats)
    sfx: SfxStats = Field(default_factory=SfxStats)
    silence_ratio: float | None = None
    confidence: Confidence = "unknown"


class NarrativeStyle(BaseModel):
    tone: str = ""
    tone_words: list[str] = Field(default_factory=list)
    emotion_curve: list[float] = Field(default_factory=list)
    emotion_labels: list[str] = Field(default_factory=list)
    storytelling_pattern: str = ""
    sentence_style: str = ""
    persona: str = ""
    confidence: Confidence = "inferred"


class Evidence(BaseModel):
    """每个结论的证据出处，避免 LLM 幻觉变成确定性断言。"""

    claims: list[dict[str, Any]] = Field(default_factory=list)
    keyframe_paths: list[str] = Field(default_factory=list)
    timing_map_path: str | None = None


class AnalyzerMeta(BaseModel):
    analyzer: str = "unknown"
    analyzer_version: str = ""
    generated_at: datetime | None = None
    model_notes: str = ""
    limitations: list[str] = Field(default_factory=list)
    confidence_summary: dict[str, int] = Field(default_factory=dict)


class StyleSpec(BaseModel):
    """统一风格规范 —— 整个系统的数据契约。"""

    schema_version: str = "0.1"
    video: VideoIdentity
    content: ContentProfile = Field(default_factory=ContentProfile)
    visual: VisualStyle = Field(default_factory=VisualStyle)
    editing: EditingStyle = Field(default_factory=EditingStyle)
    captions: CaptionStyle = Field(default_factory=CaptionStyle)
    audio: AudioStyle = Field(default_factory=AudioStyle)
    narrative: NarrativeStyle = Field(default_factory=NarrativeStyle)
    evidence: Evidence = Field(default_factory=Evidence)
    meta: AnalyzerMeta = Field(default_factory=AnalyzerMeta)

    def to_feature_dict(self) -> dict[str, Any]:
        """展平为蒸馏用的特征字典（由 distill.features 实现细节）。"""
        from ..distill.features import flatten_style

        return flatten_style(self)

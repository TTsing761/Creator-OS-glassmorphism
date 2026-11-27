"""AI-generated analysis report schema.

Structured so the UI can render both charts (numeric fields) and prose (LLM text)
from a single JSON payload.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class Overview(BaseModel):
    title: str = ""
    one_line: str = ""
    tags: list[str] = Field(default_factory=list)
    overall_score: float = 0.0


class ContentAnalysis(BaseModel):
    topic_reading: str = ""
    core_message_reading: str = ""
    structure_evaluation: str = ""
    audience_fit: str = ""
    insights: list[str] = Field(default_factory=list)
    key_moments: list[dict[str, Any]] = Field(default_factory=list)


class EditingAnalysis(BaseModel):
    pacing_evaluation: str = ""
    cut_reading: str = ""
    camera_reading: str = ""
    transition_reading: str = ""
    rhythm_curve: list[float] = Field(default_factory=list)
    cut_distribution: dict[str, int] = Field(default_factory=dict)
    score: float = 0.0


class StyleAnalysis(BaseModel):
    color_reading: str = ""
    composition_reading: str = ""
    caption_reading: str = ""
    audio_reading: str = ""
    narrative_reading: str = ""
    palette: list[str] = Field(default_factory=list)
    style_tags: list[str] = Field(default_factory=list)
    summary: str = ""


class Dimensions(BaseModel):
    content_depth: float = 0.0
    pacing: float = 0.0
    visual_style: float = 0.0
    audio_design: float = 0.0
    narrative: float = 0.0


class Suggestions(BaseModel):
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)


class AIReport(BaseModel):
    video_id: str
    created_at: datetime = Field(default_factory=datetime.now)
    mode: str = "rule"  # "llm" | "rule"
    model: str = ""
    overview: Overview = Field(default_factory=Overview)
    content: ContentAnalysis = Field(default_factory=ContentAnalysis)
    editing: EditingAnalysis = Field(default_factory=EditingAnalysis)
    style: StyleAnalysis = Field(default_factory=StyleAnalysis)
    dimensions: Dimensions = Field(default_factory=Dimensions)
    suggestions: Suggestions = Field(default_factory=Suggestions)
    disclaimer: str = "本报告由 AI 基于视频测量结果生成，结论仅供参考。"

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

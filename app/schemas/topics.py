"""Topic library schema.

.import adapter -> ContentItem -> TopicAnalysis -> CreatorProfile / comparison
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ContentItem(BaseModel):
    """Imported content metadata. Platform-agnostic by design."""

    item_id: str
    platform: str = ""
    title: str = ""
    url: str = ""
    author: str = ""
    cover_path: str = ""
    publish_date: str = ""
    duration_sec: float | None = None
    views: int | None = None
    likes: int | None = None
    comments: int | None = None
    shares: int | None = None
    collects: int | None = None
    tags: list[str] = Field(default_factory=list)
    description: str = ""
    transcript: str = ""

    @property
    def engagement(self) -> float:
        """Normalized engagement score in 0-100 when views are available."""
        if not self.views:
            return 0.0
        total = (self.likes or 0) + (self.comments or 0) * 2 + (self.shares or 0) * 2 + (self.collects or 0)
        return min(100.0, total / self.views * 100)


class TopicAnalysis(BaseModel):
    """Per-item AI analysis."""

    item_id: str
    topic_category: str = ""
    subtopic: str = ""
    hook_type: str = ""
    hook_excerpt: str = ""
    emotional_tone: str = ""
    audience: str = ""
    engagement_score: float = 0.0
    virality_tier: str = ""  # 爆款 / 潜力 / 普通 / 低迷
    replicability: int = 0  # 1-10
    why_it_works: str = ""
    how_to_adapt: str = ""
    keywords: list[str] = Field(default_factory=list)
    analyzed_at: datetime | None = None
    mode: str = "rule"  # llm / rule


class CreatorProfile(BaseModel):
    """Cross-item synthesis for one creator or one keyword cohort."""

    name: str
    n_items: int = 0
    niche: str = ""
    signature_hooks: list[dict[str, Any]] = Field(default_factory=list)
    best_topics: list[dict[str, Any]] = Field(default_factory=list)
    tone_summary: str = ""
    consistency_score: float = 0.0
    ai_portrait: str = ""


class ComparisonRow(BaseModel):
    """One row in viral-vs-average comparison."""

    dimension: str
    viral_value: str
    normal_value: str
    delta: str
    insight: str


class TopicLibraryReport(BaseModel):
    library_id: str
    name: str
    created_at: datetime = Field(default_factory=datetime.now)
    mode: str = "rule"
    model: str = ""
    n_items: int = 0
    analyses: list[TopicAnalysis] = Field(default_factory=list)
    profile: CreatorProfile | None = None
    comparison: list[ComparisonRow] = Field(default_factory=list)
    topic_distribution: dict[str, int] = Field(default_factory=dict)
    hook_distribution: dict[str, int] = Field(default_factory=dict)
    tier_distribution: dict[str, int] = Field(default_factory=dict)
    scatter: list[dict[str, Any]] = Field(default_factory=list)
    top_items: list[dict[str, Any]] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    disclaimer: str = "本报告基于导入的公开元数据与 AI 分析生成，结论仅供选题参考。请尊重原作者版权，不要直接复制他人文案或素材。"

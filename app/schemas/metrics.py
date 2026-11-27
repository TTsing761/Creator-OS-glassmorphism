"""Cross-platform traffic metrics schema (imported, never scraped)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, computed_field


class MetricEntry(BaseModel):
    entry_id: str
    platform: str  # 抖音 | 小红书 | B站
    title: str = ""
    author: str = ""
    url: str = ""
    publish_date: str = ""
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    collects: int = 0
    followers_gained: int = 0
    tags: list[str] = Field(default_factory=list)

    # computed_field (not bare @property) so the value survives model_dump /
    # model_dump_json — otherwise the frontend receives undefined and crashes.
    @computed_field  # type: ignore[prop-decorator]
    @property
    def engagement_rate(self) -> float:
        if not self.views:
            return 0.0
        return min(100.0, (self.likes + self.comments + self.shares + self.collects) / self.views * 100)


class PlatformSummary(BaseModel):
    platform: str
    n_posts: int = 0
    total_views: int = 0
    total_likes: int = 0
    total_comments: int = 0
    avg_engagement: float = 0.0
    followers_gained: int = 0


class MetricsDataset(BaseModel):
    dataset_id: str
    name: str = "我的账号数据"
    created_at: datetime = Field(default_factory=datetime.now)
    entries: list[MetricEntry] = Field(default_factory=list)
    summaries: list[PlatformSummary] = Field(default_factory=list)
    daily_trend: list[dict[str, Any]] = Field(default_factory=list)
    top_entries: list[dict[str, Any]] = Field(default_factory=list)

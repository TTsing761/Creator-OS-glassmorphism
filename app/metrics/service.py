"""Traffic metrics service. Import-only; no platform scraping."""

from __future__ import annotations

import csv
import io
import json
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from ..config import DATA_DIR
from ..schemas.metrics import MetricEntry, MetricsDataset, PlatformSummary

METRICS_DIR = DATA_DIR / "metrics"
METRICS_DIR.mkdir(parents=True, exist_ok=True)

PLATFORM_ALIASES = {
    "抖音": "抖音", "douyin": "抖音", "dy": "抖音", "tiktok": "抖音",
    "小红书": "小红书", "xhs": "小红书", "rednote": "小红书", "xiaohongshu": "小红书",
    "b站": "B站", "bilibili": "B站", "bili": "B站", "哔哩哔哩": "B站",
}


def _path(ds_id: str) -> Path:
    return METRICS_DIR / f"{ds_id}.json"


def _num(v: Any) -> int:
    if v in (None, "", "-"):
        return 0
    s = str(v).strip().replace(",", "")
    try:
        if s.endswith(("w", "万")):
            return int(float(s[:-1]) * 10000)
        if s.endswith("k"):
            return int(float(s[:-1]) * 1000)
        return int(float(s))
    except ValueError:
        return 0


def _csv_rows(text: str) -> list[dict[str, Any]]:
    try:
        dialect = csv.Sniffer().sniff(text[:4096])
    except csv.Error:
        dialect = csv.excel
    return list(csv.DictReader(io.StringIO(text), dialect=dialect))


def _parse_rows(rows: list[dict[str, Any]]) -> list[MetricEntry]:
    out = []
    for r in rows:
        low = {str(k).strip().lower(): v for k, v in r.items()}
        def pick(*keys: str) -> Any:
            for k in keys:
                if k in low and low[k] not in (None, ""):
                    return low[k]
            return None
        plat_raw = str(pick("platform", "平台", "source") or "")
        plat = PLATFORM_ALIASES.get(plat_raw.lower(), plat_raw or "其他")
        out.append(MetricEntry(
            entry_id=uuid.uuid4().hex[:10],
            platform=plat,
            title=str(pick("title", "标题", "作品标题", "视频标题", "笔记标题") or ""),
            author=str(pick("author", "作者", "账号", "昵称") or ""),
            url=str(pick("url", "链接", "作品链接") or ""),
            publish_date=str(pick("publish_date", "date", "日期", "发布时间") or ""),
            views=_num(pick("views", "播放", "播放量", "view_count")),
            likes=_num(pick("likes", "点赞", "点赞数", "like_count")),
            comments=_num(pick("comments", "评论", "评论数")),
            shares=_num(pick("shares", "分享", "转发", "分享数")),
            collects=_num(pick("collects", "收藏", "收藏数")),
            followers_gained=_num(pick("followers_gained", "涨粉", "新增粉丝")),
        ))
    return out


def _summarize(entries: list[MetricEntry]) -> tuple[list[PlatformSummary], list[dict[str, Any]], list[dict[str, Any]]]:
    by_platform: dict[str, list[MetricEntry]] = defaultdict(list)
    for e in entries:
        by_platform[e.platform].append(e)
    summaries = []
    for plat, items in by_platform.items():
        summaries.append(PlatformSummary(
            platform=plat,
            n_posts=len(items),
            total_views=sum(i.views for i in items),
            total_likes=sum(i.likes for i in items),
            total_comments=sum(i.comments for i in items),
            avg_engagement=round(sum(i.engagement_rate for i in items) / len(items), 2),
            followers_gained=sum(i.followers_gained for i in items),
        ))
    # Daily trend by publish_date (fallback: synthetic even spread over last 14 days)
    by_day: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    dated = False
    for e in entries:
        day = e.publish_date[:10] if e.publish_date else ""
        if day:
            dated = True
            by_day[day][e.platform] += e.views
    if not dated:
        today = datetime.now().date()
        for idx, e in enumerate(entries):
            day = (today - timedelta(days=len(entries) - idx)).isoformat()
            by_day[day][e.platform] += e.views
    trend = [
        {"date": day, **dict(vals)}
        for day, vals in sorted(by_day.items())
    ][-30:]
    top = [
        {"title": e.title, "platform": e.platform, "views": e.views,
         "likes": e.likes, "engagement": round(e.engagement_rate, 2), "url": e.url}
        for e in sorted(entries, key=lambda x: -x.views)[:10]
    ]
    return summaries, trend, top


def import_metrics(payload: dict[str, Any]) -> MetricsDataset:
    fmt = payload.get("format", "csv")
    if fmt == "csv":
        entries = _parse_rows(_csv_rows(payload.get("content", "")))
    elif fmt == "json":
        data = json.loads(payload.get("content", "[]"))
        if isinstance(data, dict):
            data = data.get("items", data.get("data", []))
        entries = _parse_rows([{k: v for k, v in row.items()} for row in data])
    elif fmt == "items":
        entries = [e if isinstance(e, MetricEntry) else MetricEntry.model_validate(e) for e in payload.get("items", [])]
    else:
        raise ValueError(f"unknown format: {fmt}")
    if not entries:
        raise ValueError("没有解析出任何数据")
    ds_id = payload.get("dataset_id") or uuid.uuid4().hex[:12]
    summaries, trend, top = _summarize(entries)
    ds = MetricsDataset(
        dataset_id=ds_id,
        name=payload.get("name") or f"流量数据 {ds_id[:6]}",
        entries=entries,
        summaries=summaries,
        daily_trend=trend,
        top_entries=top,
    )
    save_dataset(ds)
    return ds


def save_dataset(ds: MetricsDataset) -> None:
    _path(ds.dataset_id).write_text(ds.model_dump_json(indent=2), encoding="utf-8")


def load_dataset(ds_id: str) -> MetricsDataset | None:
    p = _path(ds_id)
    if not p.exists():
        return None
    return MetricsDataset.model_validate_json(p.read_text(encoding="utf-8"))


def list_datasets() -> list[dict[str, Any]]:
    out = []
    for p in sorted(METRICS_DIR.glob("*.json")):
        try:
            d = MetricsDataset.model_validate_json(p.read_text(encoding="utf-8"))
            out.append({"dataset_id": d.dataset_id, "name": d.name, "n_entries": len(d.entries),
                        "created_at": d.created_at.isoformat()})
        except Exception:
            continue
    return out


def seed_metrics() -> MetricsDataset:
    """Demo data for three platforms, clearly synthetic."""
    today = datetime.now().date()
    items = []
    demo = [
        ("抖音", "上班上多了反而赚不到钱", 1280000, 96000, 8200, 12000, 18000, 3200),
        ("抖音", "3分钟讲清楚大模型", 890000, 72000, 5100, 8800, 11000, 2400),
        ("抖音", "我的桌面工作流", 430000, 32000, 2100, 3800, 5200, 900),
        ("抖音", "为什么你总是拖延", 760000, 61000, 4300, 7500, 9800, 1800),
        ("小红书", "出租屋改造｜500块搞定", 260000, 28000, 1600, 4200, 19000, 2800),
        ("小红书", "打工人效率工具清单", 180000, 21000, 1200, 3600, 15000, 1900),
        ("小红书", "我的书桌布置分享", 95000, 12000, 680, 2100, 8800, 1100),
        ("B站", "从零实现一个推荐系统", 340000, 42000, 3800, 5600, 21000, 3600),
        ("B站", "AI 工具横评 2026", 520000, 58000, 6200, 9100, 26000, 4800),
        ("B站", "程序员的一天 vlog", 120000, 14000, 1100, 1900, 7200, 800),
    ]
    for i, (plat, title, views, likes, comments, shares, collects, fans) in enumerate(demo):
        day = (today - timedelta(days=len(demo) - i * 2)).isoformat()
        items.append(MetricEntry(
            entry_id=f"seed-m-{i:03d}", platform=plat, title=title, author="我的账号",
            publish_date=day, views=views, likes=likes, comments=comments,
            shares=shares, collects=collects, followers_gained=fans,
        ))
    # Fixed id: re-seeding replaces the demo rather than accumulating datasets.
    ds = MetricsDataset(dataset_id="demo-metrics", name="演示流量数据 · 三平台",
                        entries=items)
    ds.summaries, ds.daily_trend, ds.top_entries = _summarize(items)
    save_dataset(ds)
    return ds

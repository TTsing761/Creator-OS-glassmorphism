"""Import adapters for content metadata.

We NEVER scrape platforms ourselves. Users bring data exported from
MediaCrawler / CreatorHub / their own spreadsheets, or paste rows manually.
Supported inputs:
  - MediaCrawler-style CSV/JSON (Chinese or English headers)
  - Generic CSV with any subset of known columns
  - Pasted text: one item per line, "title | url | author | likes"
  - Raw list of dicts from the API
"""

from __future__ import annotations

import csv
import io
import json
import uuid
from pathlib import Path
from typing import Any

from ..schemas.topics import ContentItem

# Alias table maps many exporter conventions onto our neutral fields.
ALIASES: dict[str, list[str]] = {
    "title": ["title", "标题", "视频标题", "笔记标题", "作品标题", "name"],
    "url": ["url", "链接", "视频链接", "作品链接", "share_url", "note_url", "aweme_url"],
    "author": ["author", "作者", "博主", "昵称", "nickname", "account", "账号", "创作者"],
    "platform": ["platform", "平台", "source", "来源"],
    "publish_date": ["publish_date", "发布时间", "日期", "date", "create_time", "time"],
    "views": ["views", "播放", "播放量", "view_count", "play_count", "播放数", "观看数"],
    "likes": ["likes", "点赞", "点赞数", "like_count", "digg_count", "赞"],
    "comments": ["comments", "评论", "评论数", "comment_count", "评论量"],
    "shares": ["shares", "分享", "分享数", "share_count", "转发", "转发数"],
    "collects": ["collects", "收藏", "收藏数", "collect_count", "favorite_count"],
    "tags": ["tags", "标签", "话题", "hashtags", "keywords"],
    "duration_sec": ["duration", "duration_sec", "时长", "视频时长"],
    "transcript": ["transcript", "逐字稿", "字幕", "文案", "文字稿"],
    "description": ["description", "desc", "content", "正文", "笔记内容", "视频描述"],
}

REVERSE = {alias: canonical for canonical, aliases in ALIASES.items() for alias in aliases}


def _norm_key(k: str) -> str:
    return k.strip().lower().replace("_", "").replace(" ", "")


_NORM_REVERSE = {_norm_key(alias): canonical for alias, canonical in REVERSE.items()}


def _map_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in row.items():
        canonical = _NORM_REVERSE.get(_norm_key(str(k)))
        if canonical and v not in (None, ""):
            out[canonical] = v
    return out


def _to_int(v: Any) -> int | None:
    if v in (None, ""):
        return None
    s = str(v).strip().replace(",", "")
    try:
        if s.endswith("w") or s.endswith("万"):
            return int(float(s[:-1]) * 10000)
        if s.endswith("k"):
            return int(float(s[:-1]) * 1000)
        return int(float(s))
    except ValueError:
        return None


def _to_tags(v: Any) -> list[str]:
    if not v:
        return []
    if isinstance(v, list):
        return [str(x).strip().lstrip("#") for x in v if str(x).strip()][:12]
    return [t.strip().lstrip("#") for t in str(v).replace("，", ",").replace("、", ",").split(",") if t.strip()][:12]


def _make_item(mapped: dict[str, Any], index: int) -> ContentItem:
    return ContentItem(
        item_id=mapped.get("item_id") or mapped.get("id") or uuid.uuid4().hex[:10],
        platform=str(mapped.get("platform", "")),
        title=str(mapped.get("title", ""))[:300],
        url=str(mapped.get("url", "")),
        author=str(mapped.get("author", "")),
        publish_date=str(mapped.get("publish_date", "")),
        duration_sec=float(mapped["duration_sec"]) if mapped.get("duration_sec") else None,
        views=_to_int(mapped.get("views")),
        likes=_to_int(mapped.get("likes")),
        comments=_to_int(mapped.get("comments")),
        shares=_to_int(mapped.get("shares")),
        collects=_to_int(mapped.get("collects")),
        tags=_to_tags(mapped.get("tags")),
        description=str(mapped.get("description", ""))[:2000],
        transcript=str(mapped.get("transcript", ""))[:6000],
    )


def parse_csv(text: str) -> list[ContentItem]:
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample)
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    rows = [_map_row(r) for r in reader]
    return [_make_item(r, i) for i, r in enumerate(rows) if any(r.values())]


def parse_json(text: str) -> list[ContentItem]:
    data = json.loads(text)
    if isinstance(data, dict):
        for key in ("items", "data", "contents", "videos", "notes", "results"):
            if key in data and isinstance(data[key], list):
                data = data[key]
                break
        else:
            data = [data]
    if not isinstance(data, list):
        raise ValueError("JSON 应为数组或含 items/data/videos 等数组字段的对象")
    return [_make_item(_map_row(r) if isinstance(r, dict) else {"title": str(r)}, i) for i, r in enumerate(data)]


def parse_pasted(text: str) -> list[ContentItem]:
    """One item per line: title | url | author | likes."""
    items = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        items.append(ContentItem(
            item_id=uuid.uuid4().hex[:10],
            title=parts[0][:300],
            url=parts[1] if len(parts) > 1 else "",
            author=parts[2] if len(parts) > 2 else "",
            likes=_to_int(parts[3]) if len(parts) > 3 else None,
        ))
    return items


def import_items(payload: dict[str, Any]) -> dict[str, Any]:
    """Unified entry. payload has: name, format(csv|json|pasted|items), content, creator."""
    fmt = (payload.get("format") or "csv").lower()
    content = payload.get("content", "")
    if fmt == "csv":
        items = parse_csv(content)
    elif fmt == "json":
        items = parse_json(content)
    elif fmt == "pasted":
        items = parse_pasted(content)
    elif fmt == "items":
        items = [_make_item(_map_row(r), i) for i, r in enumerate(payload.get("items", []))]
    else:
        raise ValueError(f"unknown format: {fmt}")
    if not items:
        raise ValueError("没有解析出任何内容，请检查数据格式")
    creator = payload.get("creator", "") or next((i.author for i in items if i.author), "")
    for item in items:
        if not item.author and creator:
            item.author = creator
    library_id = payload.get("library_id") or uuid.uuid4().hex[:12]
    return {
        "library_id": library_id,
        "name": payload.get("name") or f"选题库 {library_id[:6]}",
        "creator": creator,
        "items": items,
    }

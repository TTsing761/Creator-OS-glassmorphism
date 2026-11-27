"""Storage + high-level service for topic libraries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import DATA_DIR
from ..schemas.topics import ContentItem, TopicLibraryReport
from .analyzer import analyze_library

LIB_DIR = DATA_DIR / "libraries"
LIB_DIR.mkdir(parents=True, exist_ok=True)


def path_for(library_id: str) -> Path:
    return LIB_DIR / f"{library_id}.json"


def save_library(data: dict[str, Any]) -> Path:
    p = path_for(data["library_id"])
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return p


def load_library(library_id: str) -> dict[str, Any] | None:
    p = path_for(library_id)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def list_libraries() -> list[dict[str, Any]]:
    out = []
    for p in sorted(LIB_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            out.append({
                "library_id": data.get("library_id"),
                "name": data.get("name"),
                "creator": data.get("creator"),
                "n_items": data.get("n_items"),
                "mode": data.get("mode"),
            })
        except Exception:
            continue
    return out


def create_and_analyze(payload: dict[str, Any], use_llm: bool = True) -> dict[str, Any]:
    from .importer import import_items

    imported = import_items(payload)
    items = [i if isinstance(i, ContentItem) else ContentItem.model_validate(i) for i in imported["items"]]
    report = analyze_library(imported["name"], imported["creator"], items, use_llm=use_llm)
    report.library_id = imported["library_id"]
    data = {
        "library_id": imported["library_id"],
        "name": imported["name"],
        "creator": imported["creator"],
        "n_items": len(items),
        "mode": report.mode,
        "items": [i.model_dump(mode="json") for i in items],
        "report": report.model_dump(mode="json"),
    }
    save_library(data)
    return data

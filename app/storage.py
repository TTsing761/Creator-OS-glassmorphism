from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from .config import COLLECTION_DIR, RESULT_DIR, UPLOAD_DIR
from .schemas import StyleSpec


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def save_upload(src_path: Path, filename: str) -> tuple[Path, str]:
    """Copy an uploaded file into the managed upload dir, return (path, sha256)."""
    dest = UPLOAD_DIR / filename
    if dest.exists():
        stem, suffix = dest.stem, dest.suffix
        i = 1
        while (candidate := UPLOAD_DIR / f"{stem}_{i}{suffix}").exists():
            i += 1
        dest = candidate
    shutil.copy2(src_path, dest)
    return dest, sha256_file(dest)


def result_path(video_id: str) -> Path:
    return RESULT_DIR / f"{video_id}.style.json"


def save_style(spec: StyleSpec) -> Path:
    path = result_path(spec.video.video_id)
    path.write_text(
        json.dumps(spec.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def load_style(video_id: str) -> StyleSpec | None:
    path = result_path(video_id)
    if not path.exists():
        return None
    return StyleSpec.model_validate_json(path.read_text(encoding="utf-8"))


def list_styles() -> list[StyleSpec]:
    out = []
    for path in sorted(RESULT_DIR.glob("*.style.json")):
        try:
            out.append(StyleSpec.model_validate_json(path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out


def delete_video(video_id: str) -> bool:
    r = result_path(video_id)
    if r.exists():
        r.unlink()
        return True
    return False


def collection_path(collection_id: str) -> Path:
    return COLLECTION_DIR / f"{collection_id}.json"


def save_collection(data: dict[str, Any]) -> Path:
    path = collection_path(data["id"])
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_collection(collection_id: str) -> dict[str, Any] | None:
    path = collection_path(collection_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def list_collections() -> list[dict[str, Any]]:
    """List collection summaries.

    Distill outputs live beside collections as ``<id>.workflow.json``; a plain
    ``*.json`` glob would treat them as collections and hand the UI entries
    without id/name/video_ids.
    """
    out: list[dict[str, Any]] = []
    for p in sorted(COLLECTION_DIR.glob("*.json")):
        if p.name.endswith(".workflow.json"):
            continue
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out

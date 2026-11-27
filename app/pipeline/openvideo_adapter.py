"""Adapter for JackLee992/openvideo (MIT, Node 24+, Douyin-first).

openvideo analyze <file> produces a run dir with:
    VIDEO_STYLE.md, shot-breakdown.json, edit-rhythm.json,
    storyboard.json, motion-analysis.json, captions.json,
    transcript.json, sound-notes.json, transition-analysis.json

Two modes:
  1. import: parse an existing run dir (no Node needed)
  2. subprocess: invoke `openvideo analyze` if the CLI is on PATH
"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from ..schemas import AnalyzerMeta, Evidence, StyleSpec, VideoIdentity
from .base import AnalyzerResult, BaseAnalyzer


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _first(d: dict, *keys: str, default: Any = None) -> Any:
    for k in keys:
        if k in d:
            return d[k]
    return default


class OpenVideoAdapter(BaseAnalyzer):
    name = "openvideo"
    version = "0.2"

    def analyze(self, video_path: Path, hints: dict | None = None) -> None | AnalyzerResult:
        hints = hints or {}
        run_dir = self._ensure_run_dir(video_path, hints)
        if run_dir is None:
            return None

        shots = _load(run_dir / "shot-breakdown.json")
        rhythm = _load(run_dir / "edit-rhythm.json")
        motion = _load(run_dir / "motion-analysis.json")
        captions = _load(run_dir / "captions.json")
        transcript = _load(run_dir / "transcript.json")
        sound = _load(run_dir / "sound-notes.json")
        style_md = (run_dir / "VIDEO_STYLE.md")
        report = _load(run_dir / "analysis" / "report.json")

        spec = StyleSpec(
            video=VideoIdentity(
                video_id=hints.get("video_id") or video_path.stem,
                filename=video_path.name,
                creator=hints.get("creator"),
                duration_sec=float(_first(shots, "duration_sec", "duration", default=0) or 0),
                uploaded_at=datetime.now(),
            ),
            content={
                "topic": _first(report, "topic", default=""),
                "hook": _first(rhythm, "hook", default=""),
                "transcript_excerpt": str(_first(transcript, "text", default=""))[:500],
            },
            visual={
                "camera": {
                    "movements": _first(motion, "camera_movement_hints", "movements", default={}) or {},
                },
            },
            editing={
                "cuts": {
                    "total_cuts": _first(shots, "shot_count", "cut_count", default=None),
                    "cut_types": _first(rhythm, "cut_types", default={}) or {},
                },
                "pacing": {
                    "curve": _first(rhythm, "pacing_curve", "curve", default=[]) or [],
                },
            },
            captions={
                "has_captions": bool(captions),
                "position": _first(captions, "position", default=""),
                "font_color": _first(captions, "color", default=""),
                "font_style_guess": _first(captions, "font", default=""),
            },
            audio={
                "music": {
                    "cue_timings": _first(sound, "sound_starts", "cues", default=[]) or [],
                },
            },
            evidence=Evidence(claims=[], keyframe_paths=[]),
            meta=AnalyzerMeta(
                analyzer=self.name,
                analyzer_version=self.version,
                generated_at=datetime.now(),
                model_notes=f"imported from openvideo run dir: {run_dir}",
                limitations=[
                    "Chinese OCR / ASR segmentation is a first pass; human review recommended",
                    "Douyin login state may expire; source project enforces platform boundaries",
                ],
            ),
        )
        return AnalyzerResult(
            spec=spec,
            raw_artifacts={
                "run_dir": str(run_dir),
                "video_style_md": str(style_md) if style_md.exists() else "",
            },
            notes=f"Imported openvideo artifacts from {run_dir}",
        )

    def _ensure_run_dir(self, video_path: Path, hints: dict) -> Path | None:
        if hints.get("import_dir"):
            p = Path(hints["import_dir"])
            return p if p.exists() else None
        # Try to invoke the real CLI
        try:
            subprocess.run(
                ["openvideo", "analyze", str(video_path)],
                check=True,
                capture_output=True,
                timeout=int(hints.get("timeout_sec", 1800)),
            )
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(f"openvideo CLI failed: {exc}. Install openvideo or use import_dir.") from exc
        candidates = sorted(
            Path("runs").glob("*"), key=lambda p: p.stat().st_mtime, reverse=True
        ) if Path("runs").exists() else []
        return candidates[0] if candidates else None

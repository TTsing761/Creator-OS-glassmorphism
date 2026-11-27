"""Adapter for travishshaikh/reverse-video (MIT).

reverse-video is a local Claude Code skill that runs ffmpeg/OpenCV/Whisper/RapidOCR/
Demucs/AST/CLAP and writes teardown.md + style.json + evidence images.
It is not a Python CLI, so the practical integration is *import mode*: run the
skill on the video, then point this adapter at its style.json.

    skill output dir/
        teardown.md
        style.json          <-- this adapter reads it
        img/...
        work/...

Usage:
    adapter = ReverseVideoAdapter()
    result = adapter.analyze(video_path, hints={"import_dir": "/path/to/teardown"})
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from ..schemas import AnalyzerMeta, Evidence, StyleSpec, VideoIdentity
from .base import AnalyzerResult, BaseAnalyzer


def _dig(data: dict, *paths: str, default: Any = None) -> Any:
    """Try several key paths in a loose JSON blob."""
    for p in paths:
        node: Any = data
        for part in p.split("."):
            if isinstance(node, dict):
                node = node.get(part)
            else:
                node = None
                break
        if node is not None:
            return node
    return default


class ReverseVideoAdapter(BaseAnalyzer):
    name = "reverse-video"
    version = "0.1"

    def analyze(self, video_path: Path, hints: dict | None = None) -> AnalyzerResult:
        hints = hints or {}
        import_dir = Path(hints["import_dir"]) if hints.get("import_dir") else None
        if import_dir is None:
            cand = video_path.parent / f"{video_path.stem}-style"
            import_dir = cand if cand.exists() else video_path.parent
        style_file = import_dir / "style.json"
        if not style_file.exists():
            raise FileNotFoundError(
                f"reverse-video style.json not found at {style_file}. "
                "Run the skill first (see README) or use analyzer=mock."
            )
        raw = json.loads(style_file.read_text(encoding="utf-8"))

        spec = StyleSpec(
            video=VideoIdentity(
                video_id=hints.get("video_id") or video_path.stem,
                filename=video_path.name,
                creator=hints.get("creator"),
                source_url=hints.get("source_url"),
                duration_sec=float(_dig(raw, "duration_sec", "duration", default=0) or 0),
                uploaded_at=datetime.now(),
            ),
            content={
                "topic": _dig(raw, "content.topic", "script.topic", default=""),
                "core_message": _dig(raw, "content.core_message", "script.core_message", default=""),
                "hook": _dig(raw, "hook.text", "script.hook", default=""),
                "keywords": _dig(raw, "content.keywords", "script.keywords", default=[]) or [],
                "key_points": _dig(raw, "content.key_points", "script.points", default=[]) or [],
            },
            visual={
                "color": {
                    "palette_hex": _dig(raw, "color.palette", "colour.palette", default=[]) or [],
                    "grade_name": _dig(raw, "color.grade", "colour.grade", default=""),
                    "brightness_mean": _dig(raw, "color.brightness", default=None),
                },
                "camera": {
                    "movements": _dig(raw, "camera.movements", default={}) or {},
                    "push_in_count": _dig(raw, "camera.push_ins", default=None),
                },
            },
            editing={
                "cuts": {
                    "total_cuts": _dig(raw, "editing.cut_count", "cuts.total", default=None),
                    "cuts_per_minute": _dig(raw, "editing.cuts_per_minute", default=None),
                    "cut_types": _dig(raw, "editing.cut_types", default={}) or {},
                    "avg_shot_length_sec": _dig(raw, "editing.avg_shot_length", default=None),
                },
                "pacing": {
                    "curve": _dig(raw, "pacing.curve", default=[]) or [],
                    "cut_on_beat_ratio": _dig(raw, "audio.cut_on_beat_ratio", default=None),
                },
            },
            captions={
                "has_captions": bool(_dig(raw, "captions.present", default=True)),
                "position": _dig(raw, "captions.position", default=""),
                "font_style_guess": _dig(raw, "captions.font", default=""),
                "words_per_caption_mean": _dig(raw, "captions.words_per_caption", default=None),
                "avg_hold_sec": _dig(raw, "captions.hold_sec", default=None),
            },
            audio={
                "voice": {
                    "words_per_minute": _dig(raw, "voice.wpm", "speech.wpm", default=None),
                    "loudness_lufs": _dig(raw, "voice.lufs", default=None),
                },
                "music": {
                    "bpm": _dig(raw, "music.bpm", "audio.bpm", default=None),
                    "genre": _dig(raw, "music.genre", default=""),
                    "mood": _dig(raw, "music.mood", default=""),
                    "instruments": _dig(raw, "music.instruments", default=[]) or [],
                },
                "sfx": {
                    "sfx_types": _dig(raw, "sfx.types", default=[]) or [],
                    "sfx_positions": _dig(raw, "sfx.timings", default=[]) or [],
                },
            },
            narrative={
                "tone": _dig(raw, "narrative.tone", default=""),
                "tone_words": _dig(raw, "narrative.tone_words", default=[]) or [],
                "storytelling_pattern": _dig(raw, "narrative.pattern", default=""),
            },
            evidence=Evidence(
                claims=_dig(raw, "claims", default=[]) or [],
                keyframe_paths=[str(p) for p in (import_dir / "img").glob("*")] if (import_dir / "img").exists() else [],
            ),
            meta=AnalyzerMeta(
                analyzer=self.name,
                analyzer_version=self.version,
                generated_at=datetime.now(),
                model_notes="imported from reverse-video style.json; unmapped fields are left at defaults",
                limitations=[
                    "dissolve / slow wipe not detected by source analyzer",
                    "shot count is an upper bound when the video films a screen",
                    "font matching is by eye, not confirmed",
                    "audio models describe what a sound is like, not whether it was added in edit",
                ],
            ),
        )
        return AnalyzerResult(
            spec=spec,
            raw_artifacts={"style_json": str(style_file)},
            notes="Imported reverse-video teardown. Fields not present in source keep safe defaults.",
        )

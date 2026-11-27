"""Locate the external ffmpeg / ffprobe binaries and probe what is available.

The repo ships its own copies under ``tools/bin`` so the real analyzer works on
a machine that has neither ffmpeg on PATH nor admin rights to install one.

Resolution order (first hit wins):
    1. ``FFMPEG_BIN`` / ``FFPROBE_BIN`` environment variables
    2. ``<repo>/tools/bin`` (checked into the project, populated by tools setup)
    3. system PATH
"""

from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS_BIN = ROOT / "tools" / "bin"


def _resolve(env_var: str, stem: str) -> str | None:
    override = os.getenv(env_var)
    if override and Path(override).exists():
        return override
    for name in (f"{stem}.exe", stem):
        candidate = TOOLS_BIN / name
        if candidate.exists():
            return str(candidate)
    return shutil.which(stem)


@lru_cache(maxsize=4)
def ffmpeg_exe() -> str | None:
    return _resolve("FFMPEG_BIN", "ffmpeg")


@lru_cache(maxsize=4)
def ffprobe_exe() -> str | None:
    return _resolve("FFPROBE_BIN", "ffprobe")


def _has_module(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:
        return False


@lru_cache(maxsize=1)
def capabilities() -> dict[str, bool]:
    """What real analysis can actually do on this machine."""
    return {
        "ffmpeg": ffmpeg_exe() is not None,
        "ffprobe": ffprobe_exe() is not None,
        "opencv": _has_module("cv2"),
        "scenedetect": _has_module("scenedetect"),
        "librosa": _has_module("librosa"),
    }


def builtin_ready() -> bool:
    """Enough parts for a genuine measurement pass (not a mock)."""
    caps = capabilities()
    return caps["ffprobe"] and caps["opencv"] and caps["scenedetect"]


def describe() -> dict[str, object]:
    return {
        **capabilities(),
        "ffmpeg_path": ffmpeg_exe(),
        "ffprobe_path": ffprobe_exe(),
        "builtin_ready": builtin_ready(),
    }

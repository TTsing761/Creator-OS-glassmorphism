"""Smoke-test the ASR path on a local file: python scripts/test_asr.py <media>."""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.pipeline.builtin_analyzer import _transcribe  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python scripts/test_asr.py <audio-or-video>")
        return 2
    path = Path(sys.argv[1])
    if not path.exists():
        print(f"not found: {path}")
        return 2
    t0 = time.time()
    result = _transcribe(path)
    print(f"elapsed: {time.time() - t0:.1f}s")
    print(f"language: {result.get('language') or '(none)'}")
    print(f"segments: {len(result.get('segments') or [])}")
    print(f"text: {result.get('text') or '(empty)'}")
    for seg in (result.get("segments") or [])[:8]:
        print(f"  {seg['start']:>6.2f}-{seg['end']:<6.2f} {seg['text']}")
    return 0 if result.get("text") else 1


if __name__ == "__main__":
    sys.exit(main())

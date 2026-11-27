"""Analyze a local video with the builtin analyzer and print what was measured.

    python scripts/analyze_file.py <video> [--no-asr]

Useful for checking whether a machine really measures (or silently degrades to
empty values). Prints the StyleSpec fields that the report and charts read.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--no-asr", action="store_true", help="skip transcription (faster)")
    args = ap.parse_args()

    if args.no_asr:
        os.environ["REELDISTILL_ASR"] = "0"

    from app.pipeline.binaries import describe
    from app.pipeline.orchestrator import analyze_video

    caps = describe()
    print("capabilities:", json.dumps({k: v for k, v in caps.items() if isinstance(v, bool)}, ensure_ascii=False))

    path = Path(args.video)
    if not path.exists():
        print(f"not found: {path}")
        return 2

    t0 = time.time()
    spec = analyze_video(path, "builtin", {"video_id": "cli-probe", "creator": "cli"})
    print(f"elapsed: {time.time() - t0:.1f}s   analyzer: {spec.meta.analyzer}")

    v, c, e, vis, a = spec.video, spec.content, spec.editing, spec.visual, spec.audio
    print(f"\n[视频] {v.duration_sec}s  {v.resolution}  fps={v.fps}")
    print(f"[剪辑] cuts={e.cuts.total_cuts}  per_min={e.cuts.cuts_per_minute}  avg_shot={e.cuts.avg_shot_length_sec}s")
    print(f"       节奏曲线={e.pacing.curve}")
    print(f"[画面] 亮度={vis.color.brightness_mean}  饱和={vis.color.saturation_mean}  三分法={vis.composition.rule_of_thirds_ratio}")
    print(f"       色板={vis.color.palette_hex[:6]}")
    print(f"[音频] bpm={a.music.bpm}  silence={a.silence_ratio}  dBFS={a.voice.loudness_lufs}")
    print(f"       语速={a.voice.words_per_minute} 字/分  停顿={a.voice.pause_count} 次")
    print(f"[内容] 钩子={c.hook[:50] or '(无)'}")
    print(f"       转写={len(c.transcript_excerpt)} 字  结构段={len(c.structure)}")
    if c.transcript_excerpt:
        print(f"       原文：{c.transcript_excerpt[:160]}")
    for span in c.structure[:6]:
        print(f"       {span.start:>6.1f}-{span.end:<6.1f} {span.label}")
    print("\n[限制]")
    for note in spec.meta.limitations:
        print(f"  - {note}")
    print(f"\n结果已写入 data/results/cli-probe.style.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())

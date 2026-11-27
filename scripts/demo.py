"""End-to-end demo: generate 6 mock videos -> distill a workflow -> print report.

Run:
    python scripts/demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.distill.service import distill
from app.pipeline.mock_analyzer import MockAnalyzer
from app.schemas import StyleSpec

DUMMY = Path("samples/mock/demo.mp4")


def main() -> None:
    # MockAnalyzer handles a non-existent path (file_size=None), no file writes needed.
    analyzer = MockAnalyzer()
    specs: list[StyleSpec] = []
    for i in range(6):
        hints = {
            "video_id": f"demo-{i+1:03d}",
            "creator": "演示创作者",
            "duration_sec": 48 + i * 21,
        }
        result = analyzer.analyze(DUMMY, hints)
        specs.append(result.spec)
        c = result.spec
        print(
            f"[{i+1}/6] {c.content.topic:<12} | 剪辑 {c.editing.cuts.cuts_per_minute:>5}/min "
            f"| 语速 {c.audio.voice.words_per_minute:>6} wpm | 调色 {c.visual.color.grade_name}"
        )

    print("\n" + "=" * 60 + "\n")
    report = distill(specs, use_llm=False)
    print(report.sop_markdown[:4000])
    if len(report.sop_markdown) > 4000:
        print("\n... (truncated, full version in API response)")
    print("\nWarnings:")
    for w in report.warnings:
        print(" -", w)


if __name__ == "__main__":
    main()

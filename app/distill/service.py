"""High-level distill entry point used by API and CLI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..schemas import StyleSpec
from .cluster import cluster_videos
from .features import flatten_style
from .sop import build_workflow, WorkflowReport
from .variance import analyze_variance


def distill(specs: list[StyleSpec], use_llm: bool = False) -> WorkflowReport:
    if not specs:
        raise ValueError("no videos to distill")
    rows = [flatten_style(s) for s in specs]
    variance = analyze_variance(rows)
    clusters = cluster_videos(rows)
    return build_workflow(specs, rows, variance, clusters, use_llm=use_llm)


def save_report(report: WorkflowReport, collection_id: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{collection_id}.workflow.json"
    path.write_text(json.dumps(report.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / f"{collection_id}.workflow.md").write_text(
        report.sop_markdown + ("\n\n" + report.llm_playbook if report.llm_playbook else ""),
        encoding="utf-8",
    )
    return path

from __future__ import annotations

from pathlib import Path

from ..config import RESULT_DIR
from ..jobs import Job, update_job
from ..schemas import StyleSpec
from ..storage import save_style
from .base import BaseAnalyzer
from .mock_analyzer import MockAnalyzer

_REGISTRY: dict[str, BaseAnalyzer] = {}
_REGISTRY[MockAnalyzer.name] = MockAnalyzer()


def register_analyzer(analyzer: BaseAnalyzer) -> None:
    _REGISTRY[analyzer.name] = analyzer


def get_analyzer(name: str) -> BaseAnalyzer:
    if name not in _REGISTRY:
        if name == "reverse-video":
            from .reverse_video_adapter import ReverseVideoAdapter

            register_analyzer(ReverseVideoAdapter())
        elif name == "openvideo":
            from .openvideo_adapter import OpenVideoAdapter

            register_analyzer(OpenVideoAdapter())
        elif name == "builtin":
            from .builtin_analyzer import BuiltinAnalyzer

            register_analyzer(BuiltinAnalyzer())
    if name not in _REGISTRY:
        raise ValueError(f"Unknown analyzer: {name}. Available: {available_analyzers()}")
    return _REGISTRY[name]


def available_analyzers() -> list[str]:
    return sorted(_REGISTRY | {"reverse-video": None, "openvideo": None, "builtin": None})


def default_analyzer() -> str:
    """Pick a real analyzer when this machine can actually measure things."""
    from ..config import DEFAULT_ANALYZER

    if DEFAULT_ANALYZER and DEFAULT_ANALYZER != "auto":
        return DEFAULT_ANALYZER
    from .binaries import builtin_ready

    return "builtin" if builtin_ready() else "mock"


def analyze_video(video_path: Path, analyzer_name: str | None = None, hints: dict | None = None) -> StyleSpec:
    analyzer_name = analyzer_name or default_analyzer()
    analyzer = get_analyzer(analyzer_name)
    result = analyzer.analyze(video_path, hints)
    if result is None:
        raise RuntimeError(f"Analyzer {analyzer_name} returned no result")
    save_style(result.spec)
    return result.spec


def analyze_video_job(job: Job) -> dict:
    """Background-job wrapper used by the API."""
    from ..storage import load_style

    p = job.payload
    video_path = Path(p["video_path"])
    analyzer_name = p.get("analyzer") or default_analyzer()
    hints = p.get("hints") or {}

    update_job(job, progress=f"running {analyzer_name}")
    spec = analyze_video(video_path, analyzer_name, hints)
    return {
        "video_id": spec.video.video_id,
        "result_path": str(RESULT_DIR / f"{spec.video.video_id}.style.json"),
        "analyzer": analyzer_name,
        "content": {
            "topic": spec.content.topic,
            "core_message": spec.content.core_message,
        },
    }

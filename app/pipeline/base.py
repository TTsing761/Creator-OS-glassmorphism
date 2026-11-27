from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from ..schemas import StyleSpec


@dataclass
class AnalyzerResult:
    spec: StyleSpec
    raw_artifacts: dict[str, str]
    notes: str = ""


class BaseAnalyzer(ABC):
    """所有分析后端必须实现这个接口。"""

    name: str = "base"
    version: str = "0.0"

    @abstractmethod
    def analyze(self, video_path: Path, hints: dict | None = None) -> AnalyzerResult:
        """把视频转换成统一的 StyleSpec。"""
        raise NotImplementedError

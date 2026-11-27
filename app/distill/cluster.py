"""Cross-video clustering.

Numeric features are standardized (z-score per column) before clustering so
that e.g. cut count does not dominate colour features. Missing values are
imputed with the column mean. HDBSCAN is preferred (handles outliers and does
not need k), with KMeans as a dependency-light fallback.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.preprocessing import StandardScaler

from .features import NUM_COLUMNS, FeatureRow


@dataclass
class ClusterReport:
    algorithm: str
    n_clusters: int
    assignments: dict[str, int] = field(default_factory=dict)
    sizes: dict[str, int] = field(default_factory=dict)
    profiles: dict[str, dict[str, float]] = field(default_factory=dict)
    noise: list[str] = field(default_factory=list)
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "algorithm": self.algorithm,
            "n_clusters": self.n_clusters,
            "assignments": self.assignments,
            "sizes": self.sizes,
            "profiles": self.profiles,
            "noise": self.noise,
            "note": self.note,
        }


def _matrix(rows: list[FeatureRow]) -> tuple[np.ndarray, list[str]]:
    cols = [c for c in NUM_COLUMNS if any(c in r.numeric for r in rows)]
    raw = np.array([[r.numeric.get(c, np.nan) for c in cols] for r in rows], dtype=float)
    col_mean = np.nanmean(raw, axis=0)
    col_mean = np.nan_to_num(col_mean, nan=0.0)
    inds = np.where(np.isnan(raw))
    raw[inds] = np.take(col_mean, inds[1])
    return StandardScaler().fit_transform(raw), cols


def cluster_videos(
    rows: list[FeatureRow],
    algorithm: str = "auto",
    min_cluster_size: int = 2,
) -> ClusterReport:
    if len(rows) < 2:
        return ClusterReport(algorithm="none", n_clusters=0, note="至少需要 2 条视频")
    X, cols = _matrix(rows)
    ids = [r.video_id for r in rows]

    use_hdbscan = algorithm in ("auto", "hdbscan")
    if use_hdbscan:
        try:
            from sklearn.cluster import HDBSCAN

            labels = HDBSCAN(min_cluster_size=min_cluster_size, copy=True).fit_predict(X)
            algo = "hdbscan"
        except (ImportError, Exception):
            if algorithm == "hdbscan":
                raise
            labels = None
            algo = "kmeans"
    else:
        labels = None
        algo = "kmeans"

    # HDBSCAN tends to mark everything as noise on small high-dimensional sets.
    # Fall back to KMeans so the report always has actionable clusters.
    if labels is None or all(int(l) == -1 for l in labels):
        from sklearn.cluster import KMeans

        k = min(max(2, len(rows) // 2), len(rows))
        labels = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(X)
        algo = "kmeans" if algo == "hdbscan" else algo + "+fallback"

    assignments = {vid: int(l) for vid, l in zip(ids, labels)}
    sizes: dict[str, int] = {}
    noise: list[str] = []
    for vid, label in assignments.items():
        if label == -1:
            noise.append(vid)
        sizes[str(label)] = sizes.get(str(label), 0) + 1

    profiles: dict[str, dict[str, float]] = {}
    for label in set(labels):
        if label == -1:
            continue
        idx = [i for i, l in enumerate(labels) if l == label]
        profiles[str(label)] = {
            col: round(float(X[idx, j].mean()), 3)
            for j, col in enumerate(cols)
        }

    return ClusterReport(
        algorithm=algo,
        n_clusters=len([k for k in sizes if k != "-1"]),
        assignments=assignments,
        sizes=sizes,
        profiles=profiles,
        noise=noise,
        note="特征已按列做 z-score 标准化；负值表示低于该组视频均值",
    )

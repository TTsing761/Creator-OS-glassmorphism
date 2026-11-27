"""Invariant/variable separation - the heart of 'creator style vs. content'.

For every feature we compute dispersion across the video set:
  - coefficient of variation for numeric features
  - entropy / mode frequency for categorical features

Low dispersion  => stable style signature (part of the workflow/template)
High dispersion => per-video variable (topic, hook, specific footage)
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Any

from .features import CAT_COLUMNS, GROUPS, LABELS, NUM_COLUMNS, FeatureRow


@dataclass
class FeatureVariance:
    key: str
    label: str
    group: str
    kind: str
    dispersion: float
    classification: str  # "invariant" | "variable" | "semi-stable"
    typical_value: Any
    details: dict[str, Any]


@dataclass
class VarianceReport:
    features: list[FeatureVariance]
    invariants: list[FeatureVariance]
    variables: list[FeatureVariance]
    summary: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "invariant_count": len(self.invariants),
            "variable_count": len(self.variables),
            "features": [
                {
                    "key": f.key, "label": f.label, "group": f.group,
                    "kind": f.kind, "dispersion": round(f.dispersion, 4),
                    "classification": f.classification,
                    "typical_value": f.typical_value,
                    "details": f.details,
                }
                for f in self.features
            ],
        }


INVARIANT_THRESHOLD = 0.25
VARIABLE_THRESHOLD = 0.6


def _numeric_dispersion(values: list[float]) -> tuple[float, float, float, float]:
    n = len(values)
    mean = sum(values) / n
    var = sum((x - mean) ** 2 for x in values) / n
    std = math.sqrt(var)
    cv = std / abs(mean) if abs(mean) > 1e-9 else (0.0 if std < 1e-9 else 1.0)
    return cv, mean, std, min(values)


def _categorical_dispersion(values: list[str]) -> tuple[float, str, float]:
    present = [v for v in values if v]
    if not present:
        return 0.0, "", 0.0
    counts = Counter(present)
    mode, mode_count = counts.most_common(1)[0]
    dominance = mode_count / len(present)
    probs = [c / len(present) for c in counts.values()]
    entropy = -sum(p * math.log(p) for p in probs)
    max_entropy = math.log(len(probs)) if len(probs) > 1 else 1.0
    norm_entropy = entropy / max_entropy if max_entropy else 0.0
    return norm_entropy, mode, dominance


def analyze_variance(rows: list[FeatureRow]) -> VarianceReport:
    if len(rows) < 2:
        return VarianceReport([], [], [], "至少需要 2 条视频才能做风格/内容分离")

    features: list[FeatureVariance] = []

    for key in NUM_COLUMNS:
        vals = [r.numeric[key] for r in rows if key in r.numeric]
        if not vals:
            continue
        cv, mean, std, minimum = _numeric_dispersion(vals)
        cls = "invariant" if cv < INVARIANT_THRESHOLD else ("variable" if cv > VARIABLE_THRESHOLD else "semi-stable")
        features.append(FeatureVariance(
            key=key, label=LABELS[key], group=GROUPS[key], kind="num",
            dispersion=cv, classification=cls,
            typical_value=round(mean, 4),
            details={"std": round(std, 4), "min": round(minimum, 4), "samples": len(vals)},
        ))

    for key in CAT_COLUMNS:
        vals = [str(r.categorical.get(key, "")) for r in rows]
        ent, mode, dominance = _categorical_dispersion(vals)
        cls = "invariant" if dominance >= 0.8 else ("variable" if dominance < 0.5 else "semi-stable")
        features.append(FeatureVariance(
            key=key, label=LABELS[key], group=GROUPS[key], kind="cat",
            dispersion=round(ent, 4), classification=cls,
            typical_value=mode,
            details={"dominance": round(dominance, 3), "samples": len(vals)},
        ))

    features.sort(key=lambda f: (f.group, f.dispersion))
    invariants = [f for f in features if f.classification == "invariant"]
    variables = [f for f in features if f.classification == "variable"]
    summary = (
        f"分析 {len(rows)} 条视频，识别 {len(invariants)} 个稳定风格特征、"
        f"{len(variables)} 个高变内容变量。"
    )
    return VarianceReport(features, invariants, variables, summary)

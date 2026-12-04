# -*- coding: utf-8 -*-
"""Finding 契约：评估器的输出，报告的最小单元。

每条 finding 必须能追到：规则 → 阈值 → 几何 → 见证。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Finding:
    rule: str
    feature_id: str
    severity: str
    message: str
    measured: dict[str, Any] = field(default_factory=dict)
    threshold: dict[str, Any] = field(default_factory=dict)
    location: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"rule": self.rule, "feature_id": self.feature_id,
                "severity": self.severity, "message": self.message,
                "measured": self.measured, "threshold": self.threshold,
                "location": self.location, "evidence": self.evidence}

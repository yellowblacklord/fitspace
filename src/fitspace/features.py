# -*- coding: utf-8 -*-
"""Feature 契约：检测器的统一输出。

铁律：测不到就返回 None + reason，绝不猜。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Feature:
    type: str                               # face / hole / fillet / wall / ...
    id: str
    source_faces: list[int] = field(default_factory=list)
    measurements: dict[str, Any] = field(default_factory=dict)
    location: dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    reason: str | None = None               # 检测失败/不可判时的原因

    def to_dict(self) -> dict:
        d = {"type": self.type, "id": self.id,
             "source_faces": self.source_faces,
             "measurements": self.measurements,
             "location": self.location,
             "confidence": self.confidence}
        if self.reason:
            d["reason"] = self.reason
        return d

# -*- coding: utf-8 -*-
"""shaft.slender：细长轴长径比与中心孔。

回转体 L/D ≥ 12 且无中心孔（无同轴小孔）时，车削会因让刀导致弯曲。
"""
from __future__ import annotations

from ..features import Feature
from .base import register
from .dims import bbox_dimensions
from .holes import detect_holes


def _parallel(a, b) -> bool:
    import math
    na = math.sqrt(sum(c * c for c in a)) or 1.0
    nb = math.sqrt(sum(c * c for c in b)) or 1.0
    return abs(sum(a[i] * b[i] for i in range(3)) / (na * nb)) > 0.99


@register("shaft.slender")
def shaft_slender(shape, params: dict) -> list[Feature]:
    bb = bbox_dimensions(shape, {})
    m = bb[0].measurements
    if not m.get("is_cylinder"):
        return [Feature(type="shaft", id="shaft_0",
                        measurements={"is_cylinder": False}, confidence=1.0)]

    # 长轴方向：三边里最大的那条
    dims = [("x", m["dim_x"]), ("y", m["dim_y"]), ("z", m["dim_z"])]
    axis_name, L = max(dims, key=lambda kv: kv[1])
    D = min(v for _, v in dims)
    ratio = L / D if D else 0.0
    long_dir = {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}[axis_name]

    holes = [f for f in detect_holes(shape, {}) if f.type == "hole"]
    coaxial = [h for h in holes if _parallel(h.measurements["axis_dir"], long_dir)]

    return [Feature(type="shaft", id="shaft_0",
                    measurements={"is_cylinder": True, "length_mm": round(L, 3),
                                  "diameter_mm": round(D, 3), "ld_ratio": round(ratio, 2),
                                  "axis": long_dir, "coaxial_holes": len(coaxial)},
                    confidence=0.9)]

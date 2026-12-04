# -*- coding: utf-8 -*-
"""shaft.crossholes：回转面上的横孔（断续切削、二次装夹）。

轴件轴 = 包围盒最长方向；孔轴与零件轴不平行（点积 <0.99）即视为横孔。
"""
from __future__ import annotations

from ..features import Feature
from .base import register
from .holes import detect_holes
from .slender import shaft_slender


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


@register("shaft.crossholes")
def shaft_crossholes(shape, params: dict) -> list[Feature]:
    shafts = shaft_slender(shape, {})
    s = shafts[0].measurements if shafts else {}
    if not s.get("is_cylinder"):
        return [Feature(type="crosshole.summary", id="crosshole_summary",
                        measurements={"is_turned": False, "cross_holes": 0},
                        confidence=1.0)]
    axis = s.get("axis") or [0, 0, 1]
    holes = [f for f in detect_holes(shape, params) if f.type == "hole"]
    out: list[Feature] = []
    for h in holes:
        d = h.measurements.get("axis_dir")
        if not d:
            continue
        if abs(_dot(d, axis)) < 0.99:
            out.append(Feature(type="cross_hole", id=f"cross_{len(out)}",
                               source_faces=h.source_faces,
                               measurements={"diameter_mm": h.measurements.get("diameter_mm"),
                                             "axis_dir": d, "shaft_axis": axis},
                               confidence=0.85))
    return out + [Feature(type="crosshole.summary", id="crosshole_summary",
                          measurements={"is_turned": True, "cross_holes": len(out),
                                        "shaft_axis": axis},
                          confidence=1.0)]

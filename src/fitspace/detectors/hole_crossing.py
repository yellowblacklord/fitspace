# -*- coding: utf-8 -*-
"""hole.crossing：相交孔（交叉孔）。

两条孔轴线的最短距离 < 两孔半径之和，且最近点落在两个孔的实际长度内
→ 两孔相交，交线处毛刺无法从孔口去除。
"""
from __future__ import annotations

import math

from ..features import Feature
from .base import register
from .holes import detect_holes


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


@register("hole.crossing")
def hole_crossing(shape, params: dict) -> list[Feature]:
    feats = detect_holes(shape, params)
    holes = [f for f in feats if f.type == "hole"]
    out: list[Feature] = []
    for i in range(len(holes)):
        for j in range(i + 1, len(holes)):
            a, b = holes[i], holes[j]
            d1 = a.measurements["axis_dir"]
            d2 = b.measurements["axis_dir"]
            p1 = a.location.get("axis_point")
            p2 = b.location.get("axis_point")
            if not p1 or not p2:
                continue
            l1 = float(a.measurements.get("depth_mm") or a.measurements.get("length_mm") or 0.0)
            l2 = float(b.measurements.get("depth_mm") or b.measurements.get("length_mm") or 0.0)
            r1 = float(a.measurements["diameter_mm"]) / 2.0
            r2 = float(b.measurements["diameter_mm"]) / 2.0
            w = _sub(p1, p2)   # 标准公式：w0 = P1 - P2
            bb = _dot(d1, d2)
            den = 1.0 - bb * bb
            if abs(den) < 1e-9:
                continue                      # 平行孔
            d = _dot(d1, w)
            e = _dot(d2, w)
            s = (bb * e - d) / den
            t = (e - bb * d) / den
            # 最近点需落在两个孔段内
            if not (-1e-6 <= s <= l1 + 1e-6 and -1e-6 <= t <= l2 + 1e-6):
                continue
            cp1 = [p1[k] + s * d1[k] for k in range(3)]
            cp2 = [p2[k] + t * d2[k] for k in range(3)]
            dist = math.sqrt(sum((cp1[k] - cp2[k]) ** 2 for k in range(3)))
            if dist >= r1 + r2 - 1e-6:
                continue
            out.append(Feature(type="hole_crossing", id=f"cross_{len(out)}",
                               source_faces=a.source_faces + b.source_faces,
                               measurements={"hole_a": a.id, "hole_b": b.id,
                                             "axis_distance_mm": round(dist, 3),
                                             "radii_sum_mm": round(r1 + r2, 3)},
                               confidence=0.8))

    out.append(Feature(type="crossing.summary", id="crossing_summary",
                       measurements={"holes": len(holes), "crossings": len(out)},
                       confidence=1.0))
    return out

# -*- coding: utf-8 -*-
"""draft.angle：成型面相对开模方向的拔模角。

draft = 90° − angle(面法向, 开模方向)
- 垂直壁（法向 ⊥ 开模方向）→ draft = 0°
- 1.5° 拔模 → draft = 1.5°
只统计"侧壁/斜面"（夹角 45°~135°），顶/底端面（夹角≈0）不计。
"""
from __future__ import annotations

import math

from ..features import Feature
from .base import register
from .faces import classify_faces


def _angle_deg(n, d):
    nn = math.sqrt(sum(c * c for c in n)) or 1.0
    dn = math.sqrt(sum(c * c for c in d)) or 1.0
    c = abs(sum(n[i] * d[i] for i in range(3)) / (nn * dn))
    c = max(-1.0, min(1.0, c))
    return math.degrees(math.acos(c))


@register("draft.angle")
def draft_angle(shape, params: dict) -> list[Feature]:
    pull = params.get("pull_dir") or params.get("parting_dir") or [0.0, 0.0, 1.0]
    min_area = float(params.get("min_area_mm2", 1.0))

    feats = classify_faces(shape, {})
    out: list[Feature] = []
    for f in feats:
        if f.type != "face":
            continue
        m = f.measurements
        if m.get("surface") != "plane" or "normal" not in m:
            continue
        area = float(m.get("area_mm2", 0.0))
        if area < min_area:
            continue
        a = _angle_deg(m["normal"], pull)      # 0..90（0=垂直开模方向）
        if a < 45.0:                            # 端面/分型面，不是拔模面
            continue
        draft = round(90.0 - a, 2)
        out.append(Feature(type="draft_face", id=f"draft_{len(out)}",
                           source_faces=f.source_faces,
                           measurements={"draft_deg": draft, "area_mm2": area,
                                         "bbox": (f.location or {}).get("bbox")},
                           confidence=1.0))
    drafts = [f.measurements["draft_deg"] for f in out]
    try:
        from .topo import shape_bbox
        part_bbox = shape_bbox(shape)
    except Exception:
        part_bbox = None
    out.append(Feature(type="drafts.summary", id="drafts_summary",
                       measurements={"count": len(drafts), "min_draft_deg": min(drafts) if drafts else None,
                                     "zero_draft_faces": sum(1 for d in drafts if d < 1.0),
                                     "bbox": [round(x, 3) for x in part_bbox] if part_bbox else None},
                       confidence=1.0))
    return out

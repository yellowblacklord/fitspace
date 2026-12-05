# -*- coding: utf-8 -*-
"""assembly.interference：装配体零件干涉（静态重叠体积）。

对零件两两求布尔交集，交集体积 > 阈值 → 干涉。

上下文声明（可选）：
- interference_allow_mm3：允许的建模重叠体积（默认 0.5mm³）
- interference_allow_pairs：声明为压配合/有意过盈的零件对，如 [[0,6],[1,4]]
  这些对即使有重叠也不判缺陷，但会以 interference_allowed 特征**显式列出**，
  报告里可见（不静默吞掉）。
"""
from __future__ import annotations

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register
from .topo import shape_bbox


def _volume(shape) -> float:
    props = GProp_GProps()
    try:
        BRepGProp.VolumeProperties_s(shape, props)
        return abs(props.Mass())
    except Exception:
        return 0.0


def _bbox_overlap(a, b, margin=0.0) -> bool:
    if not a or not b:
        return True
    return not (a[3] + margin < b[0] or b[3] + margin < a[0] or
                a[4] + margin < b[1] or b[4] + margin < a[1] or
                a[5] + margin < b[2] or b[5] < a[2] - margin)


@register("assembly.interference")
def interference(shape, params: dict) -> list[Feature]:
    min_vol = float(params.get("min_volume_mm3", 0.5))
    allow_vol = float(params.get("interference_allow_mm3", min_vol))
    max_pairs = int(params.get("max_pairs", 400))
    allow_pairs = set()
    for p in (params.get("interference_allow_pairs") or []):
        if isinstance(p, (list, tuple)) and len(p) == 2:
            allow_pairs.add(tuple(sorted((int(p[0]), int(p[1])))))

    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        s = cast(exp.Current())
        solids.append((s, shape_bbox(s)))
        exp.Next()

    out: list[Feature] = []
    pairs = 0
    for i in range(len(solids)):
        for j in range(i + 1, len(solids)):
            if pairs >= max_pairs:
                break
            pairs += 1
            si, bi = solids[i]
            sj, bj = solids[j]
            if not _bbox_overlap(bi, bj, margin=0.01):
                continue
            try:
                common = BRepAlgoAPI_Common(si, sj).Shape()
                vol = _volume(common)
            except Exception:
                continue
            if vol <= 0:
                continue
            declared = tuple(sorted((i, j))) in allow_pairs
            if declared:
                out.append(Feature(type="interference_allowed", id=f"allowed_{i}_{j}",
                                   measurements={"solid_a": i, "solid_b": j,
                                                 "overlap_volume_mm3": round(vol, 2),
                                                 "reason": "声明为压配合/有意过盈"},
                                   confidence=0.95))
                continue
            if vol <= allow_vol:
                continue
            out.append(Feature(type="interference", id=f"interf_{i}_{j}",
                               measurements={"solid_a": i, "solid_b": j,
                                             "overlap_volume_mm3": round(vol, 2)},
                               confidence=0.95))

    hits = [f for f in out if f.type == "interference"]
    allowed = [f for f in out if f.type == "interference_allowed"]
    out.append(Feature(type="interference.summary", id="interference_summary",
                       measurements={"solids": len(solids), "pairs_checked": pairs,
                                     "interferences": len(hits),
                                     "declared_allowed": len(allowed),
                                     "allow_mm3": allow_vol,
                                     "total_volume_mm3": round(sum(
                                         float(f.measurements["overlap_volume_mm3"]) for f in hits), 2)},
                       confidence=1.0))
    return out

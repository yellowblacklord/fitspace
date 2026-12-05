# -*- coding: utf-8 -*-
"""assembly.gap：声明零件对之间的最小间隙。

用于焊接件配合（如封板与方通架）：SOP 要求缝隙不得超过 1mm，
超过则需修配或加垫。检查哪些零件对由上下文声明：

    "gap_pairs": [[0, 1], [0, 2]], "max_gap_mm": 1.0
"""
from __future__ import annotations

from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register


@register("assembly.gap")
def assembly_gap(shape, params: dict) -> list[Feature]:
    pairs = params.get("gap_pairs") or params.get("door_pairs") or []
    max_pairs = int(params.get("max_pairs", 200))
    if not pairs:
        return [Feature(type="gap.summary", id="gap_summary",
                        measurements={"error": "未声明检查的零件对"}, confidence=0.0)]

    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        solids.append(cast(exp.Current()))
        exp.Next()

    out: list[Feature] = []
    used = 0
    for p in pairs[:max_pairs]:
        try:
            i, j = int(p[0]), int(p[1])
        except Exception:
            continue
        if not (0 <= i < len(solids) and 0 <= j < len(solids)) or i == j:
            continue
        try:
            d = BRepExtrema_DistShapeShape(solids[i], solids[j])
            d.Perform()
            if not d.IsDone():
                continue
            dist = d.Value()
        except Exception:
            continue
        used += 1
        out.append(Feature(type="gap_pair", id=f"gap_{i}_{j}",
                           measurements={"solid_a": i, "solid_b": j,
                                         "gap_mm": round(dist, 3)},
                           confidence=0.9))

    return out + [Feature(type="gap.summary", id="gap_summary",
                          measurements={"pairs_declared": len(pairs),
                                        "pairs_checked": used,
                                        "solids": len(solids)},
                          confidence=1.0)]

@register("assembly.axis_gap")
def assembly_axis_gap(shape, params: dict) -> list[Feature]:
    """声明零件对的三向包围盒分离量（不相交方向记 0）。

    用于"风琴罩/导轨三向间距"这类要求：取三个方向中**正的分离量**，
    最小者不得小于限值。对互相嵌套的零件（三向都 0）不适用。
    """
    pairs = params.get("axis_gap_pairs") or []
    if not pairs:
        return [Feature(type="axis_gap.summary", id="axis_gap_summary",
                        measurements={"error": "未声明检查的零件对"}, confidence=0.0)]
    from .topo import shape_bbox

    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        solids.append(cast(exp.Current()))
        exp.Next()

    out: list[Feature] = []
    for pr in pairs:
        try:
            i, j = int(pr[0]), int(pr[1])
        except Exception:
            continue
        if not (0 <= i < len(solids) and 0 <= j < len(solids)) or i == j:
            continue
        bi, bj = shape_bbox(solids[i]), shape_bbox(solids[j])
        if not bi or not bj:
            continue
        gaps = []
        for k in range(3):
            lo_i, hi_i = bi[k], bi[k + 3]
            lo_j, hi_j = bj[k], bj[k + 3]
            g = max(lo_i - hi_j, lo_j - hi_i, 0.0)
            gaps.append(round(g, 3))
        positive = [g for g in gaps if g > 0]
        out.append(Feature(type="axis_gap", id=f"axgap_{i}_{j}",
                           measurements={"solid_a": i, "solid_b": j,
                                         "dx_mm": gaps[0], "dy_mm": gaps[1],
                                         "dz_mm": gaps[2],
                                         "min_positive_mm": round(min(positive), 3) if positive else 0.0},
                           confidence=0.85))
    return out + [Feature(type="axis_gap.summary", id="axis_gap_summary",
                          measurements={"pairs_declared": len(pairs),
                                        "pairs_checked": len(out),
                                        "solids": len(solids)},
                          confidence=1.0)]

# -*- coding: utf-8 -*-
"""assembly.sequence：先定位后松手。

需要声明装配顺序（ctx.assembly_order = 实体索引列表）。
逐步放置：第 k 步的零件只与**已放置**的零件求阻挡；
释放方向默认 +Z，其余方向（±X/±Y/−Z）若还能自由移动 → 未被约束。
"""
from __future__ import annotations

import math

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Trsf, gp_Vec

from ..features import Feature
from .base import register
from .topo import shape_bbox

DIRS = [[0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]]
RELEASE = [0, 0, 1]


def _volume(shape) -> float:
    props = GProp_GProps()
    try:
        BRepGProp.VolumeProperties_s(shape, props)
        return abs(props.Mass())
    except Exception:
        return 0.0


def _overlap(a, b, m=0.01):
    if not a or not b:
        return True
    return not (a[3] + m < b[0] or b[3] + m < a[0] or
                a[4] + m < b[1] or b[4] + m < a[1] or
                a[5] + m < b[2] or b[5] < a[2] - m)


def _blocked(part, placed, dirv, dist_max, steps, min_vol):
    bbs = [shape_bbox(s) for s in placed]
    for k in range(1, steps + 1):
        dist = dist_max * k / steps
        trsf = gp_Trsf()
        trsf.SetTranslation(gp_Vec(dirv[0] * dist, dirv[1] * dist, dirv[2] * dist))
        try:
            moved = BRepBuilderAPI_Transform(part, trsf, True).Shape()
        except Exception:
            continue
        mb = shape_bbox(moved)
        for j, other in enumerate(placed):
            if not _overlap(mb, bbs[j]):
                continue
            try:
                if _volume(BRepAlgoAPI_Common(moved, other).Shape()) > min_vol:
                    return True
            except Exception:
                continue
    return False


@register("assembly.sequence")
def assembly_sequence(shape, params: dict) -> list[Feature]:
    order = params.get("assembly_order") or []
    steps = max(3, min(int(params.get("steps", 8)), 24))
    min_vol = float(params.get("min_volume_mm3", 0.5))

    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        solids.append(cast(exp.Current()))
        exp.Next()

    if not order or len(order) < 2:
        return [Feature(type="sequence.summary", id="sequence_summary",
                        measurements={"error": "未声明装配顺序"}, confidence=0.0)]

    bb = shape_bbox(shape)
    diag = math.sqrt(sum((bb[i + 3] - bb[i]) ** 2 for i in range(3))) if bb else 100.0
    dist_max = diag * 1.2

    out: list[Feature] = []
    for k in range(1, len(order)):
        p = int(order[k])
        if p < 0 or p >= len(solids):
            continue
        placed = [solids[i] for i in order[:k] if 0 <= i < len(solids)]
        # 自适应步长：不能超过零件最小尺寸的一半，否则会“瞬移”穿过薄壁
        pb = shape_bbox(solids[p])
        pmin = min(pb[i + 3] - pb[i] for i in range(3)) if pb else 5.0
        local_steps = max(steps, min(64, int(math.ceil(dist_max / max(0.5, 0.5 * pmin)))))
        free = []
        for d in DIRS:
            if not _blocked(solids[p], placed, d, dist_max, local_steps, min_vol):
                free.append(d)
        # 释放方向 +Z 允许自由；其余方向自由 → 未被约束
        located = all(d == RELEASE for d in free)
        out.append(Feature(type="sequence_step", id=f"step_{k}",
                           measurements={"part": p, "step": k,
                                         "free_dirs": free, "located": located},
                           confidence=0.85))

    return out + [Feature(type="sequence.summary", id="sequence_summary",
                          measurements={"parts": len(solids), "ordered": len(order),
                                        "steps": len(out),
                                        "unlocated": sum(1 for f in out if not f.measurements["located"])},
                          confidence=1.0)]

# -*- coding: utf-8 -*-
"""assembly.extractability：零件能否沿装配方向直接装入/取出（支持多方向）。

对每个非底座零件，沿声明的每个方向平移若干步；
若有**至少一个方向**全程无碰撞 → 该零件可装入；全部方向都被挡 → 不可装入。

底座默认取体积最大的零件（先装，不需要取出性检查）。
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

DEFAULT_DIRS = [[0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]]


def _volume(shape) -> float:
    props = GProp_GProps()
    try:
        BRepGProp.VolumeProperties_s(shape, props)
        return abs(props.Mass())
    except Exception:
        return 0.0


def _overlap_bbox(a, b, margin=0.0):
    if not a or not b:
        return True
    return not (a[3] + margin < b[0] or b[3] + margin < a[0] or
                a[4] + margin < b[1] or b[4] + margin < a[1] or
                a[5] + margin < b[2] or b[5] < a[2] - margin)


def _try_direction(solid, bbs, solids, i, dirv, dist_max, steps, min_vol):
    for k in range(1, steps + 1):
        dist = dist_max * k / steps
        trsf = gp_Trsf()
        trsf.SetTranslation(gp_Vec(dirv[0] * dist, dirv[1] * dist, dirv[2] * dist))
        try:
            moved = BRepBuilderAPI_Transform(solid, trsf, True).Shape()
        except Exception:
            continue
        mb = shape_bbox(moved)
        for j, other in enumerate(solids):
            if j == i or not _overlap_bbox(mb, bbs[j], margin=0.01):
                continue
            try:
                vol = _volume(BRepAlgoAPI_Common(moved, other).Shape())
            except Exception:
                continue
            if vol > min_vol:
                return False, {"at_mm": round(dist, 1), "by": j}
    return True, None


@register("assembly.extractability")
def extractability(shape, params: dict) -> list[Feature]:
    dirs = params.get("insert_dirs") or ([params["insert_dir"]] if params.get("insert_dir") else DEFAULT_DIRS)
    min_vol = float(params.get("min_volume_mm3", 0.5))
    steps = max(3, min(int(params.get("steps", 8)), 24))

    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids, bbs, vols = [], [], []
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        s = cast(exp.Current())
        solids.append(s)
        bbs.append(shape_bbox(s))
        vols.append(_volume(s))
        exp.Next()

    base_idx = params.get("base_solid")
    if base_idx is None and vols:
        base_idx = max(range(len(vols)), key=lambda k: vols[k])
    base_idx = int(base_idx) if base_idx is not None else None

    bb = shape_bbox(shape)
    diag = math.sqrt(sum((bb[i + 3] - bb[i]) ** 2 for i in range(3))) if bb else 100.0
    dist_max = diag * 1.2

    out: list[Feature] = []
    for i, solid in enumerate(solids):
        if i == base_idx:
            out.append(Feature(type="part_extract", id=f"part_{i}",
                               measurements={"solid": i, "blocked": False, "role": "base",
                                             "free_dirs": [], "blocked_dirs": []},
                               confidence=1.0))
            continue
        free, blocked = [], []
        for d in dirs:
            ok, hit = _try_direction(solid, bbs, solids, i, d, dist_max, steps, min_vol)
            (free if ok else blocked).append({"dir": list(d), "hit": hit})

        out.append(Feature(type="part_extract", id=f"part_{i}",
                           measurements={"solid": i,
                                         "blocked": len(free) == 0,
                                         "free_dirs": [x["dir"] for x in free],
                                         "blocked_dirs": [x["dir"] for x in blocked],
                                         "first_block": blocked[0]["hit"] if blocked else None},
                           confidence=0.9))

    blocked_n = sum(1 for f in out if f.measurements["blocked"])
    out.append(Feature(type="extract.summary", id="extract_summary",
                       measurements={"solids": len(solids), "blocked": blocked_n,
                                     "base_solid": base_idx, "directions": len(dirs),
                                     "steps": steps},
                       confidence=1.0))
    return out

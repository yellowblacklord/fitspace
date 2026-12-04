# -*- coding: utf-8 -*-
"""motion.interference：运动干涉（离散姿态扫掠）。

运动不是几何自带的——必须在上下文里声明：

  "motion": {"part_center": [45,20,11], "type": "revolute",
             "axis_point": [20,20,0], "axis_dir": [0,0,1],
             "range_deg": [-90, 90], "steps": 24}

做法：按角度离散采样，把运动件变换到每个姿态，与其余零件求交；
有重叠即记录（角度、对方零件、体积）。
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
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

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


def _solids(shape):
    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    out, exp = [], TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _center(solid):
    bb = shape_bbox(solid)
    if not bb:
        return (0.0, 0.0, 0.0)
    return ((bb[0] + bb[3]) / 2.0, (bb[1] + bb[4]) / 2.0, (bb[2] + bb[5]) / 2.0)


def _bbox(solid):
    return shape_bbox(solid)


def _overlap_bbox(a, b, margin=0.0):
    if not a or not b:
        return True
    return not (a[3] + margin < b[0] or b[3] + margin < a[0] or
                a[4] + margin < b[1] or b[4] + margin < a[1] or
                a[5] + margin < b[2] or b[5] + margin < a[2])


def _poses(motion):
    """返回 [(值, 单位)]；旋转用度，直线用毫米。"""
    mtype = motion.get("type", "revolute")
    steps = max(3, min(int(motion.get("steps", 24)), 72))
    if mtype == "prismatic":
        rng = motion.get("range_mm") or [-10.0, 10.0]
        a, b = float(rng[0]), float(rng[1])
        return [(a + (b - a) * i / (steps - 1), "mm") for i in range(steps)]
    rng = motion.get("range_deg") or [-90.0, 90.0]
    a, b = float(rng[0]), float(rng[1])
    return [(a + (b - a) * i / (steps - 1), "deg") for i in range(steps)]


@register("motion.interference")
def motion_interference(shape, params: dict) -> list[Feature]:
    motion = params.get("motion") or {}
    min_vol = float(params.get("min_volume_mm3", 0.5))
    if not motion:
        return [Feature(type="motion.summary", id="motion_summary",
                        measurements={"error": "未声明运动"}, confidence=0.0)]

    solids = _solids(shape)
    if len(solids) < 2:
        return [Feature(type="motion.summary", id="motion_summary",
                        measurements={"error": "装配体零件数不足", "solids": len(solids)},
                        confidence=0.0)]

    centers = [_center(s) for s in solids]
    if motion.get("part_center"):
        c = motion["part_center"]
        idx = min(range(len(solids)),
                  key=lambda i: sum((centers[i][k] - c[k]) ** 2 for k in range(3)))
    else:
        idx = int(motion.get("part", 0))

    axis_p = [float(x) for x in (motion.get("axis_point") or [0, 0, 0])]
    axis_d = [float(x) for x in (motion.get("axis_dir") or [0, 0, 1])]
    axis = gp_Ax1(gp_Pnt(*axis_p), gp_Dir(*axis_d))
    mover = solids[idx]
    others = [(j, s, _bbox(s)) for j, s in enumerate(solids) if j != idx]

    hits = []
    mtype = motion.get("type", "revolute")
    poses = _poses(motion)
    for val, unit in poses:
        trsf = gp_Trsf()
        if mtype == "prismatic":
            trsf.SetTranslation(gp_Vec(axis_d[0] * val, axis_d[1] * val, axis_d[2] * val))
        else:
            trsf.SetRotation(axis, math.radians(val))
        try:
            moved = BRepBuilderAPI_Transform(mover, trsf, True).Shape()
        except Exception:
            continue
        mb = _bbox(moved)
        for j, other, ob in others:
            if not _overlap_bbox(mb, ob, margin=0.01):
                continue
            try:
                common = BRepAlgoAPI_Common(moved, other).Shape()
                vol = _volume(common)
            except Exception:
                continue
            if vol <= min_vol:
                continue
            hits.append(Feature(type="motion_hit", id=f"hit_{len(hits)}",
                                measurements={"pose": round(val, 1), "unit": unit,
                                              "other_solid": j,
                                              "overlap_volume_mm3": round(vol, 2)},
                                confidence=0.9))

    worst = max(hits, key=lambda f: f.measurements["overlap_volume_mm3"]) if hits else None
    return hits + [Feature(type="motion.summary", id="motion_summary",
                           measurements={"solids": len(solids), "mover": idx,
                                         "motion_type": mtype,
                                         "poses": len(poses),
                                         "hits": len(hits),
                                         "worst_pose": worst.measurements["pose"] if worst else None,
                                         "worst_unit": worst.measurements["unit"] if worst else None,
                                         "worst_volume_mm3": worst.measurements["overlap_volume_mm3"] if worst else 0.0},
                           confidence=1.0)]

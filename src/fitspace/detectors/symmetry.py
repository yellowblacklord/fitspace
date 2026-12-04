# -*- coding: utf-8 -*-
"""symmetry.test：零件对称性。

两种对称：
- 端-端镜像对称：绕质心、法向为某坐标轴的平面做镜像，自身重叠率 → 1
- 绕轴旋转对称：绕质心轴向旋转 360/n，自身重叠率 → 1

重叠率 = 交集体积 / 零件体积。
"""
from __future__ import annotations

import math

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf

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


def _overlap(shape, transformed, vol) -> float:
    try:
        c = BRepAlgoAPI_Common(shape, transformed).Shape()
        return _volume(c) / vol if vol > 0 else 0.0
    except Exception:
        return 0.0


@register("symmetry.test")
def symmetry_test(shape, params: dict) -> list[Feature]:
    # 装配体（多实体）不适用零件对称性：早退，避免在复合体上做大量布尔运算
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    _n = 0
    _exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while _exp.More():
        _n += 1
        _exp.Next()
    if _n > 1:
        return [Feature(type="symmetry", id="symmetry",
                        measurements={"n_solids": _n, "symmetric": True},
                        confidence=1.0)]

    vol = _volume(shape)
    bb = shape_bbox(shape)
    if not bb or vol <= 0:
        return [Feature(type="symmetry.summary", id="symmetry", measurements={}, confidence=0.0)]
    center = gp_Pnt((bb[0] + bb[3]) / 2.0, (bb[1] + bb[4]) / 2.0, (bb[2] + bb[5]) / 2.0)
    axes = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]

    mirror = []
    for a in axes:
        try:
            trsf = gp_Trsf()
            trsf.SetMirror(gp_Ax2(center, gp_Dir(*a)))
            t = BRepBuilderAPI_Transform(shape, trsf, True).Shape()
            mirror.append(round(_overlap(shape, t, vol), 3))
        except Exception:
            mirror.append(0.0)

    rot = {}
    for a in axes:
        best = 0.0
        for n in (2, 3, 4, 5, 6):
            try:
                trsf = gp_Trsf()
                trsf.SetRotation(gp_Ax1(center, gp_Dir(*a)), math.radians(360.0 / n))
                t = BRepBuilderAPI_Transform(shape, trsf, True).Shape()
                best = max(best, _overlap(shape, t, vol))
            except Exception:
                continue
        rot["".join(map(str, a))] = round(best, 3)

    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    n_solids = 0
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        n_solids += 1
        exp.Next()

    sym_mirror = max(mirror)
    sym_rot = max(rot.values()) if rot else 0.0
    return [Feature(type="symmetry", id="symmetry",
                    measurements={"n_solids": n_solids,
                                  "mirror_ratios": mirror,
                                  "rot_ratios": rot,
                                  "best_mirror": sym_mirror,
                                  "best_rot": sym_rot,
                                  "symmetric": bool(max(sym_mirror, sym_rot) >= 0.98)},
                    confidence=0.85)]

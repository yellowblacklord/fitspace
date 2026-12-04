# -*- coding: utf-8 -*-
"""clearance.tool_access：紧固孔周围的工具/操作空间。

从孔轴线在「开口端」稍外侧的一点，向径向 72 个方向发射射线，
第一个交点就是障碍面。孔心到障碍面的距离 = 射线距离。
"""
from __future__ import annotations

import math

from OCP.BRep import BRep_Tool
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_FACE, TopAbs_VERTEX
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

from ..features import Feature
from .base import register
from .holes import detect_holes

N_RAYS = 72


def _faces_in_order(shape):
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out, exp = [], TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _span(face, d):
    from .topo import span_along
    return span_along(face, d)


def _basis(d):
    ax = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = [d[1] * ax[2] - d[2] * ax[1], d[2] * ax[0] - d[0] * ax[2], d[0] * ax[1] - d[1] * ax[0]]
    n = math.sqrt(sum(c * c for c in u)) or 1.0
    u = [c / n for c in u]
    v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
    return u, v


@register("clearance.tool_access")
def tool_access(shape, params: dict) -> list[Feature]:
    feats = list(detect_holes(shape, {}))
    holes = [f for f in feats if f.type == "hole"]
    if not holes:
        return feats
    faces = _faces_in_order(shape)
    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(shape, 1e-6)

    for h in holes:
        m = h.measurements
        d = m["axis_dir"]
        base = (h.location or {}).get("axis_point") or [0.0, 0.0, 0.0]
        spans = [s for s in (_span(faces[fi], d) for fi in h.source_faces) if s]
        if not spans:
            continue
        t1 = max(s[1] for s in spans)          # 开口端（较大的 t）
        bt = base[0] * d[0] + base[1] * d[1] + base[2] * d[2]
        p = [base[i] + d[i] * (t1 - bt + 2.0) for i in range(3)]

        u, v = _basis(d)
        best = math.inf
        for k in range(N_RAYS):
            th = 2.0 * math.pi * k / N_RAYS
            dirv = [u[i] * math.cos(th) + v[i] * math.sin(th) for i in range(3)]
            inter.Perform(gp_Lin(gp_Pnt(*p), gp_Dir(*dirv)), 1e-6, 1e6)
            if not inter.IsDone() or inter.NbPnt() == 0:
                continue
            t = min(inter.WParameter(i) for i in range(1, inter.NbPnt() + 1))
            if t < best:
                best = t
        if best == math.inf:
            continue                     # 四周开阔
        feats.append(Feature(type="tool_clearance", id=f"access_{h.id}",
                             source_faces=h.source_faces,
                             measurements={"hole_id": h.id,
                                           "diameter_mm": m["diameter_mm"],
                                           "clearance_mm": round(best, 2)},
                             location=h.location, confidence=0.8))
    return feats

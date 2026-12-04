# -*- coding: utf-8 -*-
"""boundary.distance：孔壁到外表面的最小距离（韧带）。

做法：从孔轴线中点沿径向发射 N 条射线，取第一个「非孔面」交点，韧带 = 距离 - R。
这样对任意外形都成立，不依赖包围盒。
"""
from __future__ import annotations

import math

from OCP.BRep import BRep_Tool
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_VERTEX
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

from ..features import Feature
from .base import register
from .faces import classify_faces
from .holes import detect_holes

N_RAYS = 72


def _faces_in_order(shape):
    from OCP.TopAbs import TopAbs_FACE
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out, exp = [], TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _span_along(face, d):
    from .topo import span_along
    return span_along(face, d)


def _basis(d):
    # 与 d 垂直的两个正交向量
    ax = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = [d[1] * ax[2] - d[2] * ax[1], d[2] * ax[0] - d[0] * ax[2], d[0] * ax[1] - d[1] * ax[0]]
    n = math.sqrt(sum(c * c for c in u)) or 1.0
    u = [c / n for c in u]
    v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
    return u, v


@register("boundary.distance")
def hole_edge_distance(shape: TopoDS_Shape, params: dict) -> list[Feature]:
    feats = list(detect_holes(shape, {}))
    holes = [f for f in feats if f.type == "hole"]
    if not holes:
        return feats + [Feature(type="hole_edges.summary", id="hole_edges_summary",
                                measurements={"count": 0}, confidence=1.0)]

    faces = _faces_in_order(shape)
    # 孔面集合（用于跳过「打到另一个孔」的交点）
    hole_face_ids = {fi for h in holes for fi in h.source_faces}
    hole_faces = [faces[fi] for fi in sorted(hole_face_ids)]

    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(shape, 1e-6)

    out: list[Feature] = []
    for h in holes:
        m = h.measurements
        d = tuple(m["axis_dir"])
        r = m["diameter_mm"] / 2.0

        # 轴线中点
        spans = [_span_along(faces[fi], d) for fi in h.source_faces]
        spans = [s for s in spans if s]
        if not spans:
            continue
        t0 = min(s[0] for s in spans); t1 = max(s[1] for s in spans)
        tm = 0.5 * (t0 + t1)
        base = (h.location or {}).get("axis_point") or [0.0, 0.0, 0.0]
        # 把 base 投到轴向位置 tm
        bt = base[0] * d[0] + base[1] * d[1] + base[2] * d[2]
        p = [base[i] + d[i] * (tm - bt) for i in range(3)]

        u, v = _basis(d)
        best = None
        for k in range(N_RAYS):
            th = 2.0 * math.pi * k / N_RAYS
            dirv = [u[i] * math.cos(th) + v[i] * math.sin(th) for i in range(3)]
            line = gp_Lin(gp_Pnt(*p), gp_Dir(*dirv))
            inter.Perform(line, 1e-6, 1e6)
            if not inter.IsDone():
                continue
            for i in range(1, inter.NbPnt() + 1):
                t = inter.WParameter(i)
                if t <= r + 1e-3:
                    continue          # 打到自身孔壁
                hit = inter.Face(i)
                if any(hit.IsSame(hf) for hf in hole_faces):
                    continue          # 打到另一个孔 → 不算外表面
                e = t - r
                if best is None or e < best:
                    best = e
                break
        if best is None:
            continue
        out.append(Feature(type="hole_edge", id=f"edge_{h.id}",
                           source_faces=h.source_faces,
                           measurements={"hole_id": h.id,
                                         "diameter_mm": m["diameter_mm"],
                                         "edge_distance_mm": round(best, 3)},
                           location=h.location, confidence=0.8))

    out.append(Feature(type="hole_edges.summary", id="hole_edges_summary",
                       measurements={"count": len(out)}, confidence=1.0))
    return feats + out

# -*- coding: utf-8 -*-
"""wall.thickness：局部壁厚（射线测厚）。

对每个三角面片，从质心沿 -法向 打射线，第一个交点距离即局部壁厚。
输出 5% 分位数（抗边缘噪声）与绝对值最小值。
"""
from __future__ import annotations

import math

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.GeomAbs import GeomAbs_Plane
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

from ..features import Feature
from .base import register


def _pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    k = max(0, min(len(s) - 1, int(q * (len(s) - 1))))
    return s[k]


@register("wall.thickness")
def wall_thickness(shape, params: dict) -> list[Feature]:
    lin = float(params.get("deflection", 0.05))
    ang = float(params.get("angular", 0.3))
    BRepMesh_IncrementalMesh(shape, lin, False, ang, True)

    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(shape, 1e-6)

    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    samples: list[float] = []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = cast(exp.Current())
        rev = exp.Current().Orientation() == TopAbs_REVERSED
        # 只对平面采样：圆柱/曲面的三角面片数量压倒性多，会把分位数带偏
        try:
            if BRepAdaptor_Surface(face).GetType() != GeomAbs_Plane:
                exp.Next()
                continue
        except Exception:
            exp.Next()
            continue
        try:
            from OCP.TopLoc import TopLoc_Location
            loc = TopLoc_Location()
            tri = BRep_Tool.Triangulation_s(face, loc)
        except Exception:
            tri = None
        if tri is None:
            exp.Next()
            continue
        trsf = loc.Transformation()
        for i in range(1, tri.NbTriangles() + 1):
            t = tri.Triangle(i)
            p = []
            for k in range(1, 4):
                pt = tri.Node(t.Value(k)).Transformed(trsf)
                p.append((pt.X(), pt.Y(), pt.Z()))
            # 法向
            u = [p[1][j] - p[0][j] for j in range(3)]
            v = [p[2][j] - p[0][j] for j in range(3)]
            n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            m = math.sqrt(sum(c * c for c in n)) or 1.0
            n = [c / m for c in n]
            if rev:
                n = [-c for c in n]
            c = [(p[0][j] + p[1][j] + p[2][j]) / 3.0 for j in range(3)]
            start = [c[j] - n[j] * 1e-3 for j in range(3)]
            inter.Perform(gp_Lin(gp_Pnt(*start), gp_Dir(*[-x for x in n])), 1e-6, 1e5)
            if not inter.IsDone() or inter.NbPnt() == 0:
                continue
            hits = [inter.WParameter(k) for k in range(1, inter.NbPnt() + 1)]
            d = min(hits) + 1e-3
            if d < 0.05:          # 自交/擦边噪声
                continue
            samples.append(d)
        exp.Next()

    if not samples:
        return [Feature(type="wall", id="wall_0", measurements={"samples": 0},
                        confidence=0.0, reason="无有效测厚采样")]
    return [Feature(type="wall", id="wall_0",
                    measurements={"samples": len(samples),
                                  "min_mm": round(min(samples), 3),
                                  "p05_mm": round(_pct(samples, 0.05), 3),
                                  "median_mm": round(_pct(samples, 0.5), 3)},
                    confidence=0.8)]

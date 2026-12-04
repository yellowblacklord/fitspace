# -*- coding: utf-8 -*-
"""wall.thickness：局部壁厚（射线测厚，按面积加权统计）。

对每个三角面片，从质心沿 −法向打射线，第一个交点距离即局部壁厚。
统计量按**三角面片面积加权**——否则大平面和窄侧面权重相同，分位数会被侧面污染。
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
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

from ..features import Feature
from .base import register


def _wq(pairs, q):
    """面积加权分位数；pairs = [(value, weight)]。"""
    if not pairs:
        return None
    s = sorted(pairs, key=lambda x: x[0])
    total = sum(w for _, w in s) or 1.0
    target = q * total
    acc = 0.0
    for v, w in s:
        acc += w
        if acc >= target:
            return v
    return s[-1][0]


def _mode(pairs, step=0.1):
    """面积加权众数（壁厚基准值）。"""
    hist = {}
    for v, w in pairs:
        k = round(v / step) * step
        hist[k] = hist.get(k, 0.0) + w
    return max(hist.items(), key=lambda kv: kv[1])[0] if hist else None


@register("wall.thickness")
def wall_thickness(shape, params: dict) -> list[Feature]:
    lin = float(params.get("deflection", 0.05))
    ang = float(params.get("angular", 0.3))
    # 在副本上网格化：直接网格化会让包围盒被撑大，影响后续尺寸判定
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    try:
        shape = BRepBuilderAPI_Copy(shape, True).Shape()
    except Exception:
        pass
    BRepMesh_IncrementalMesh(shape, lin, False, ang, True)

    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(shape, 1e-6)

    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    pairs: list[tuple[float, float]] = []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = cast(exp.Current())
        rev = exp.Current().Orientation() == TopAbs_REVERSED
        try:
            if BRepAdaptor_Surface(face).GetType() != GeomAbs_Plane:
                exp.Next()
                continue
        except Exception:
            exp.Next()
            continue
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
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
            u = [p[1][j] - p[0][j] for j in range(3)]
            v = [p[2][j] - p[0][j] for j in range(3)]
            n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            m = math.sqrt(sum(c * c for c in n)) or 1.0
            area = m / 2.0
            n = [c / m for c in n]
            if rev:
                n = [-c for c in n]
            c = [(p[0][j] + p[1][j] + p[2][j]) / 3.0 for j in range(3)]
            start = [c[j] - n[j] * 1e-3 for j in range(3)]
            inter.Perform(gp_Lin(gp_Pnt(*start), gp_Dir(*[-x for x in n])), 1e-6, 1e5)
            if not inter.IsDone() or inter.NbPnt() == 0:
                continue
            d = min(inter.WParameter(k) for k in range(1, inter.NbPnt() + 1)) + 1e-3
            if d < 0.05:
                continue
            pairs.append((d, area))
        exp.Next()

    if not pairs:
        return [Feature(type="wall", id="wall_0", measurements={"samples": 0},
                        confidence=0.0, reason="无有效测厚采样")]

    # 先用众数定基准壁厚，剔除“跨长度”的长射线（侧面的 60mm 之类）
    mode = _mode(pairs)
    used = [(v, w) for v, w in pairs if v <= 3.0 * mode] if mode else pairs
    if not used:
        used = pairs

    # 次峰：明显薄于主壁厚的采样簇（加强筋/薄壁的厚度特征）
    total_w = sum(w for _, w in used) or 1.0
    thin = [(v, w) for v, w in used if v < 0.8 * mode] if mode else []
    thin_frac = sum(w for _, w in thin) / total_w
    thin_mm = (_wq(thin, 0.5) if thin_frac >= 0.05 and thin else None)

    return [Feature(type="wall", id="wall_0",
                    measurements={"samples": len(pairs), "used": len(used),
                                  "mode_mm": round(mode, 3) if mode else None,
                                  "min_mm": round(min(v for v, _ in used), 3),
                                  "p05_mm": round(_wq(used, 0.05), 3),
                                  "p10_mm": round(_wq(used, 0.10), 3),
                                  "median_mm": round(_wq(used, 0.50), 3),
                                  "p90_mm": round(_wq(used, 0.90), 3),
                                  "p95_mm": round(_wq(used, 0.95), 3),
                                  "max_mm": round(max(v for v, _ in used), 3),
                                  "thin_mm": round(thin_mm, 3) if thin_mm else None,
                                  "thin_area_frac": round(thin_frac, 3)},
                    confidence=0.8)]

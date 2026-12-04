# -*- coding: utf-8 -*-
"""bend.detect：识别折弯面。

判据：圆柱面 + 相邻平面与之**相切**（轴心到平面的距离 ≈ 半径）。
孔/轴也会是圆柱面，但它们相邻的平面是垂直的（轴心穿过去，距离≈0），不是相切。
"""
from __future__ import annotations

import math

from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register

TOL = 0.15  # mm，相切判定容差


def _faces_in_order(shape):
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out, exp = [], TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _edge_key(e):
    try:
        c = BRepAdaptor_Curve(e)
        a, b = c.FirstParameter(), c.LastParameter()
        pts = [c.Value(a), c.Value(b), c.Value(0.5 * (a + b))]
        return tuple(sorted((round(p.X(), 3), round(p.Y(), 3), round(p.Z(), 3)) for p in pts))
    except Exception:
        return None


@register("bend.detect")
def detect_bends(shape, params: dict) -> list[Feature]:
    faces = _faces_in_order(shape)
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    emap: dict[tuple, list[int]] = {}
    for i, f in enumerate(faces):
        exp = TopExp_Explorer(f, TopAbs_EDGE)
        while exp.More():
            k = _edge_key(ecast(exp.Current()))
            if k:
                emap.setdefault(k, []).append(i)
            exp.Next()

    def adj(fi):
        out = set()
        exp = TopExp_Explorer(faces[fi], TopAbs_EDGE)
        while exp.More():
            k = _edge_key(ecast(exp.Current()))
            if k:
                out |= {j for j in emap.get(k, []) if j != fi}
            exp.Next()
        return out

    out: list[Feature] = []
    for i, f in enumerate(faces):
        try:
            s = BRepAdaptor_Surface(f)
        except Exception:
            continue
        if s.GetType() != GeomAbs_Cylinder:
            continue
        cyl = s.Cylinder()
        r = cyl.Radius()
        ax = cyl.Axis()
        p0 = ax.Location()
        d = ax.Direction()
        pnt = (p0.X(), p0.Y(), p0.Z())
        dv = (d.X(), d.Y(), d.Z())

        tangent = False
        for j in adj(i):
            try:
                sp = BRepAdaptor_Surface(faces[j])
            except Exception:
                continue
            if sp.GetType() != GeomAbs_Plane:
                continue
            pl = sp.Plane()
            loc = pl.Location()
            n = pl.Axis().Direction()
            # 相切只在「轴线平行于该平面」时有意义；
            # 孔轴线垂直于端面时，点到平面的距离随取点变化，不能用来判相切。
            nd = abs(n.X() * dv[0] + n.Y() * dv[1] + n.Z() * dv[2])
            if nd > 0.1:
                continue
            dist = abs((pnt[0] - loc.X()) * n.X() + (pnt[1] - loc.Y()) * n.Y()
                       + (pnt[2] - loc.Z()) * n.Z())
            if abs(dist - r) < TOL:
                tangent = True
                break
        if tangent:
            out.append(Feature(type="bend", id=f"bend_{len(out)}", source_faces=[i],
                               measurements={"radius_mm": round(r, 3),
                                             "axis_dir": [round(c, 4) for c in dv],
                                             "axis_point": [round(c, 3) for c in pnt]},
                               confidence=0.9))
    out.append(Feature(type="bends.summary", id="bends_summary",
                       measurements={"count": sum(1 for f in out if f.type == "bend")},
                       confidence=1.0))
    return out

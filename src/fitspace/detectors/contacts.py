# -*- coding: utf-8 -*-
"""assembly.contacts：装配接触面对计数。

对每对零件的平面面片，法向近似相反且面距 ≈0 → 记为一对接触面。
同一对零件接触面 >2 → 过约束（不止两个基准面贴合）。
"""
from __future__ import annotations

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.GeomAbs import GeomAbs_Plane
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register
from .topo import face_bbox, shape_bbox


def _solids(shape):
    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    out, exp = [], TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _plane_faces(solid):
    fcast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out = []
    exp = TopExp_Explorer(solid, TopAbs_FACE)
    while exp.More():
        f = fcast(exp.Current())
        try:
            s = BRepAdaptor_Surface(f)
            if s.GetType() != GeomAbs_Plane:
                exp.Next()
                continue
            d = s.Plane().Axis().Direction()
            n = [d.X(), d.Y(), d.Z()]
            if f.Orientation() == TopAbs_REVERSED:
                n = [-c for c in n]
        except Exception:
            exp.Next()
            continue
        out.append((f, n, face_bbox(f)))
        exp.Next()
    return out


def _bbox_overlap(a, b, margin=0.05):
    if not a or not b:
        return False
    return not (a[3] + margin < b[0] or b[3] + margin < a[0] or
                a[4] + margin < b[1] or b[4] + margin < a[1] or
                a[5] + margin < b[2] or b[5] < a[2] - margin)


@register("assembly.contacts")
def assembly_contacts(shape, params: dict) -> list[Feature]:
    tol = float(params.get("tolerance_mm", 0.05))
    solids = _solids(shape)
    out: list[Feature] = []
    for i in range(len(solids)):
        fa = _plane_faces(solids[i])
        for j in range(i + 1, len(solids)):
            fb = _plane_faces(solids[j])
            groups = set()
            plane_cache = {}
            for (f1, n1, b1) in fa:
                for (f2, n2, b2) in fb:
                    if sum(n1[k] * n2[k] for k in range(3)) > -0.98:
                        continue                     # 法向不相反
                    if not _bbox_overlap(b1, b2):
                        continue
                    try:
                        d = BRepExtrema_DistShapeShape(f1, f2).Value()
                    except Exception:
                        continue
                    if d > tol:
                        continue
                    # 同一平面上的碎片接触算一组（孔把大片面切碎时不重复计数）
                    if id(f1) not in plane_cache:
                        try:
                            pl = BRepAdaptor_Surface(f1).Plane()
                            ax = pl.Axis()
                            n = ax.Direction()
                            p0 = ax.Location()
                            dd = n.X() * p0.X() + n.Y() * p0.Y() + n.Z() * p0.Z()
                            plane_cache[id(f1)] = (round(n.X(), 2), round(n.Y(), 2),
                                                   round(n.Z(), 2), round(dd, 1))
                        except Exception:
                            plane_cache[id(f1)] = (id(f1),)
                    groups.add(plane_cache[id(f1)])
            contacts = len(groups)
            if contacts:
                out.append(Feature(type="contact_pair", id=f"contact_{i}_{j}",
                                   measurements={"solid_a": i, "solid_b": j,
                                                 "contact_faces": contacts},
                                   confidence=0.85))
    out.append(Feature(type="contact.summary", id="contact_summary",
                       measurements={"solids": len(solids), "pairs": len(out)},
                       confidence=1.0))
    return out

# -*- coding: utf-8 -*-
"""chamfer.lead_in：孔口倒角识别（锥面 + 邻接）。

宽度 w ≈ 锥面沿径向的跨度；半锥角取 Geom_Cone.SemiAngle()。
"""
from __future__ import annotations

import math

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cone
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register
from .holes import detect_holes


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


def _verts(face):
    vcast = (getattr(TopoDS, "Vertex_s", None) or TopoDS.Vertex)
    out, exp = [], TopExp_Explorer(face, TopAbs_VERTEX)
    while exp.More():
        p = BRep_Tool.Pnt_s(vcast(exp.Current()))
        out.append((p.X(), p.Y(), p.Z()))
        exp.Next()
    return out


@register("chamfer.lead_in")
def chamfer_lead_in(shape, params: dict) -> list[Feature]:
    feats = list(detect_holes(shape, {}))
    holes = [f for f in feats if f.type == "hole"]
    if not holes:
        return feats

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

    for h in holes:
        m = h.measurements
        d = m["axis_dir"]
        base = (h.location or {}).get("axis_point") or [0.0, 0.0, 0.0]
        found = False
        for fi in h.source_faces:
            for j in adj(fi):
                s = BRepAdaptor_Surface(faces[j])
                if s.GetType() != GeomAbs_Cone:
                    continue
                cone = s.Cone()
                half = abs(math.degrees(cone.SemiAngle()))
                # 宽度 = 锥面沿轴向的跨度（Boothroyd 的 chamfer width 指这个）
                ts = []
                for p in _verts(faces[j]):
                    v = [p[0] - base[0], p[1] - base[1], p[2] - base[2]]
                    ts.append(sum(v[i] * d[i] for i in range(3)))
                w = (max(ts) - min(ts)) if ts else 0.0
                feats.append(Feature(type="chamfer", id=f"chamfer_{h.id}",
                                     source_faces=[fi, j],
                                     measurements={"hole_id": h.id,
                                                   "diameter_mm": m["diameter_mm"],
                                                   "width_mm": round(w, 3),
                                                   "half_angle_deg": round(half, 1)},
                                     location=h.location, confidence=0.85))
                found = True
        if not found:
            feats.append(Feature(type="chamfer_missing", id=f"nochamfer_{h.id}",
                                 source_faces=h.source_faces,
                                 measurements={"hole_id": h.id,
                                               "diameter_mm": m["diameter_mm"]},
                                 location=h.location, confidence=0.9))
    return feats

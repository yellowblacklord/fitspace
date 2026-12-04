# -*- coding: utf-8 -*-
"""hole.opening：孔口所在平面与孔轴线的夹角。

做法：
1. 用 hole.detect 找孔
2. 建立「边 → 相邻面」映射
3. 孔的圆柱面相邻的平面，就是孔口/孔底面所在的平面
4. 夹角 = 平面法向与孔轴线的夹角（取 0~90°）
5. 取最大值（垂直孔口=0°，斜面孔口=斜面倾角）
"""
from __future__ import annotations

import math

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Plane
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register
from .holes import detect_holes

_TOL = 1e-6


def _edge_key(e):
    """用端点+中点做几何键（TopoDS_Edge 无 HashCode）。"""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    try:
        c = BRepAdaptor_Curve(e)
        a, b = c.FirstParameter(), c.LastParameter()
        pts = [c.Value(a), c.Value(b), c.Value(0.5 * (a + b))]
        return tuple(sorted((round(p.X(), 3), round(p.Y(), 3), round(p.Z(), 3)) for p in pts))
    except Exception:
        return None


def _faces_in_order(shape):
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out, exp = [], TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _angle_deg(n, d):
    nn = math.sqrt(sum(c * c for c in n)) or 1.0
    dn = math.sqrt(sum(c * c for c in d)) or 1.0
    c = abs(sum(n[i] * d[i] for i in range(3)) / (nn * dn))
    c = max(-1.0, min(1.0, c))
    return math.degrees(math.acos(c))


@register("hole.opening")
def hole_opening(shape, params: dict) -> list[Feature]:
    feats = list(detect_holes(shape, {}))
    holes = [f for f in feats if f.type == "hole"]
    if not holes:
        return feats

    faces = _faces_in_order(shape)
    idx_of = {}
    emap: dict[int, list[int]] = {}
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    for i, f in enumerate(faces):
        idx_of[f] = i
        exp = TopExp_Explorer(f, TopAbs_EDGE)
        while exp.More():
            k = _edge_key(ecast(exp.Current()))
            if k is not None:
                emap.setdefault(k, []).append(i)
            exp.Next()

    def adjacent_faces(face_index: int):
        out = set()
        exp = TopExp_Explorer(faces[face_index], TopAbs_EDGE)
        while exp.More():
            k = _edge_key(ecast(exp.Current()))
            if k is not None:
                for j in emap.get(k, []):
                    if j != face_index:
                        out.add(j)
            exp.Next()
        return out

    for h in holes:
        d = h.measurements["axis_dir"]
        best = None
        for fi in h.source_faces:
            for adj_i in adjacent_faces(fi):
                adj = faces[adj_i]
                try:
                    s = BRepAdaptor_Surface(adj)
                except Exception:
                    continue
                if s.GetType() != GeomAbs_Plane:
                    continue
                ax = s.Plane().Axis().Direction()
                ang = _angle_deg([ax.X(), ax.Y(), ax.Z()], d)
                if best is None or ang > best[0]:
                    best = (ang, adj_i)
        if best is None:
            continue
        ang, out_fi = best
        feats.append(Feature(type="hole_opening", id=f"opening_{h.id}",
                             source_faces=sorted(set(h.source_faces) | {out_fi}),
                             measurements={"hole_id": h.id,
                                           "diameter_mm": h.measurements["diameter_mm"],
                                           "max_angle_deg": round(ang, 2)},
                             location=h.location, confidence=0.85))
    return feats

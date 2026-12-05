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


@register("bend.radius")
def bend_radius(shape, params: dict) -> list[Feature]:
    """折弯面 + 板厚（材料折弯半径下限需要 T）。"""
    from .topo import face_solid_map
    from .walls import solid_modes, wall_default, wall_thickness
    out = detect_bends(shape, params)
    fmap = face_solid_map(shape)
    modes = solid_modes(shape)
    for b in out:
        if b.type == "bend" and b.source_faces:
            k = fmap.get(b.source_faces[0])
            if k is not None and k in modes:
                b.measurements["thickness_mm"] = round(modes[k], 3)
    t = params.get("thickness_mm")
    if t is None:
        mm, conf = wall_default(wall_thickness(shape, {}))
        if conf > 0:
            t = mm.get("p05_mm") or mm.get("median_mm")
    out.append(Feature(type="bend_context", id="bend_context",
                       measurements={"thickness_mm": round(float(t), 3) if t else None},
                       confidence=0.9 if t else 0.0))
    return out


@register("bend.height")
def bend_height(shape, params: dict) -> list[Feature]:
    """每个折弯相邻平直翻边的高度 H（从折弯轴线到翻边最远点的距离 − R）。"""
    from .topo import face_bbox
    from .walls import wall_default, wall_thickness

    bends = detect_bends(shape, params)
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

    def adjacent(fi):
        out = set()
        exp = TopExp_Explorer(faces[fi], TopAbs_EDGE)
        while exp.More():
            k = _edge_key(ecast(exp.Current()))
            if k:
                out |= {j for j in emap.get(k, []) if j != fi}
            exp.Next()
        return out

    out: list[Feature] = []
    for b in bends:
        if b.type != "bend":
            continue
        m = b.measurements
        r = float(m["radius_mm"])
        d = m.get("axis_dir") or [0, 0, 1]
        p0 = m.get("axis_point") or [0, 0, 0]
        fi = b.source_faces[0] if b.source_faces else None
        if fi is None:
            continue
        for j in adjacent(fi):
            try:
                s = BRepAdaptor_Surface(faces[j])
            except Exception:
                continue
            if s.GetType() != GeomAbs_Plane:
                continue
            # 只把法向垂直于折弯轴的面当作翻边（端面法向平行于轴，排除）
            nrm = s.Plane().Axis().Direction()
            nv = [nrm.X(), nrm.Y(), nrm.Z()]
            dot = abs(sum(nv[k] * d[k] for k in range(3)))
            if dot > 0.15:
                continue
            bb = face_bbox(faces[j])
            if not bb:
                continue
            corners = [(bb[0], bb[1], bb[2]), (bb[3], bb[4], bb[5]),
                       (bb[0], bb[1], bb[5]), (bb[3], bb[4], bb[2]),
                       (bb[0], bb[4], bb[2]), (bb[3], bb[1], bb[5]),
                       (bb[0], bb[4], bb[5]), (bb[3], bb[1], bb[2])]
            # 翻边方向 w = n × axis（面内、垂直于折弯轴）
            w = [nv[1] * d[2] - nv[2] * d[1],
                 nv[2] * d[0] - nv[0] * d[2],
                 nv[0] * d[1] - nv[1] * d[0]]
            wn = math.sqrt(sum(x * x for x in w)) or 1.0
            w = [x / wn for x in w]
            proj = [sum(c[k] * w[k] for k in range(3)) for c in corners]
            h = max(proj) - min(proj)
            out.append(Feature(type="bend_flange", id=f"flange_{len(out)}",
                               source_faces=[fi, j],
                               measurements={"bend": b.id, "radius_mm": round(r, 3),
                                             "height_mm": round(h, 2)},
                               confidence=0.8))

    from .topo import face_solid_map
    from .walls import solid_modes

    fmap = face_solid_map(shape)
    modes = solid_modes(shape)
    for b in out:
        if b.type == "bend_flange" and b.source_faces:
            k = fmap.get(b.source_faces[0])
            if k is not None and k in modes:
                b.measurements["thickness_mm"] = round(modes[k], 3)

    t = None
    mm, conf = wall_default(wall_thickness(shape, {}))
    if conf > 0:
        t = mm.get("p05_mm") or mm.get("median_mm")
    out.append(Feature(type="bend_context", id="bend_context",
                       measurements={"thickness_mm": round(float(t), 3) if t else None},
                       confidence=0.9 if t else 0.0))
    return out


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

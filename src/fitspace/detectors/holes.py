# -*- coding: utf-8 -*-
"""hole.detect：从圆柱面聚类识别孔。

规则：
1. 圆柱面按「轴线共线」聚类（方向平行 + 点位到轴线距离 < tol）
2. 孔 = 圆柱面朝向材料内侧（reversed）；朝外的是轴/凸台
3. 直径 = 2R（多段半径时保留列表，如沉头孔）
4. 深度 = 该组圆柱面沿轴向的跨度
5. 盲/通：跨度是否到达零件在该轴上的两端
"""
from __future__ import annotations

import math

from OCP.BRep import BRep_Tool
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_VERTEX
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape

from ..features import Feature
from .base import register
from .faces import classify_faces

_TOL = 1e-3      # mm
_ANG_TOL = 0.999  # 方向点积阈值（约 2.6°）


def _faces_in_order(shape):
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out, exp = [], TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _vertices(face):
    vcast = (getattr(TopoDS, "Vertex_s", None) or TopoDS.Vertex)
    pts, exp = [], TopExp_Explorer(face, TopAbs_VERTEX)
    while exp.More():
        pts.append(BRep_Tool.Pnt_s(vcast(exp.Current())))
        exp.Next()
    return pts


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _norm(a):
    return math.sqrt(_dot(a, a))


def _point_line_dist(p, q, d):
    v = _sub(p, q)
    c = _cross(v, d)
    return _norm(c) / (_norm(d) or 1.0)


def _parallel(a, b):
    na, nb = _norm(a), _norm(b)
    if na == 0 or nb == 0:
        return False
    return abs(_dot(a, b) / (na * nb)) > _ANG_TOL


def m_span_ok(f: Feature) -> bool:
    """只接受完整回转的圆柱（孔/轴）；部分回转是折弯或圆角。"""
    span = f.measurements.get("u_span_deg")
    return span is None or span >= 355.0


@register("hole.detect")
def detect_holes(shape: TopoDS_Shape, params: dict) -> list[Feature]:
    tol = float(params.get("tol", _TOL))
    min_d = float(params.get("min_diameter", 0.5))

    feats = classify_faces(shape, {})
    cyls = [f for f in feats if f.type == "face"
            and f.measurements.get("surface") == "cylinder"
            and m_span_ok(f)]
    if not cyls:
        return [Feature(type="holes.summary", id="holes_summary",
                        measurements={"count": 0}, confidence=1.0)]

    faces = _faces_in_order(shape)

    # 1) 按轴线聚类
    groups: list[dict] = []
    for f in cyls:
        m = f.measurements
        d = m["axis_dir"]; q = m["axis_point"]
        for g in groups:
            if _parallel(d, g["dir"]) and _point_line_dist(q, g["point"], g["dir"]) < 0.05:
                g["faces"].append(f)
                break
        else:
            groups.append({"dir": d, "point": q, "faces": [f]})

    # 2) 零件沿各轴的跨度（用于判通孔）——用整体包围盒，不用顶点
    from .topo import span_along, span_along_shape

    out: list[Feature] = []
    idx = 0
    for g in groups:
        d = g["dir"]
        radii = sorted({round(f.measurements["radius_mm"], 4) for f in g["faces"]})
        reversed_n = sum(1 for f in g["faces"] if f.measurements.get("reversed"))
        inner = reversed_n * 2 >= len(g["faces"])

        # 沿轴向的跨度（用面 bbox，曲面顶点会退化成接缝）
        spans = [span_along(faces[fi], d) for fi in
                 (fi for f in g["faces"] for fi in f.source_faces)]
        spans = [s for s in spans if s]
        if not spans:
            continue
        t0 = min(s[0] for s in spans)
        t1 = max(s[1] for s in spans)

        # 零件整体在该轴上的跨度
        ext = span_along_shape(shape, d)
        if not ext:
            continue
        part0, part1 = ext
        through = (abs(t0 - part0) < 1.0) and (abs(t1 - part1) < 1.0)

        if not inner:
            out.append(Feature(type="boss", id=f"boss_{idx}",
                               source_faces=[fi for f in g["faces"] for fi in f.source_faces],
                               measurements={"diameter_mm": round(2 * max(radii), 4),
                                             "radii_mm": radii, "length_mm": round(t1 - t0, 4)},
                               confidence=0.9))
            idx += 1
            continue

        if 2 * max(radii) < min_d:
            continue

        out.append(Feature(type="hole", id=f"hole_{idx}",
                           source_faces=[fi for f in g["faces"] for fi in f.source_faces],
                           measurements={
                               "diameter_mm": round(2 * max(radii), 4),
                               "radii_mm": radii,
                               "depth_mm": round(t1 - t0, 4),
                               "blind": not through,
                               "axis_dir": d,
                               "steps": len(radii),
                           },
                           location={"axis_point": [round(x, 3) for x in g["point"]]},
                           confidence=0.95))
        idx += 1

    holes = [f for f in out if f.type == "hole"]
    out.append(Feature(type="holes.summary", id="holes_summary",
                       measurements={"count": len(holes),
                                     "blind": sum(1 for h in holes if h.measurements["blind"]),
                                     "through": sum(1 for h in holes if not h.measurements["blind"])},
                       confidence=1.0))
    return out

@register("pierce.holes")
def pierce_holes(shape, params: dict) -> list[Feature]:
    """孔 + 壁厚摘要（冲裁最小孔判定用）。"""
    from .walls import wall_thickness
    out = list(detect_holes(shape, params))
    out.extend(wall_thickness(shape, {}))
    return out

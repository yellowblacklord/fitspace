# -*- coding: utf-8 -*-
"""edge.sharp：凹边尖角（应力集中点）。

凹/凸判定用几何采样：在边的中点上、垂直边切向的平面里取一圈点，
用**该边所属实体**的分类器数“在材料内”的比例：
- 凸边（如盒子的棱）：材料只占约 90° 楔形 → 比例 < 0.5
- 凹边（如槽的内角）：材料占约 270° → 比例 > 0.5

多实体装配时必须按实体分别分类：邻件贴合会让整体分类器把凸边误判为凹边。
"""
from __future__ import annotations

import math

from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepGProp import BRepGProp
from OCP.GeomAbs import GeomAbs_Plane
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_IN, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

from ..features import Feature
from .base import register
from .bends import _edge_key


def _faces_in_order(shape):
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out, exp = [], TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _plane_normal(face):
    try:
        s = BRepAdaptor_Surface(face)
        if s.GetType() != GeomAbs_Plane:
            return None
        d = s.Plane().Axis().Direction()
        n = [d.X(), d.Y(), d.Z()]
        if face.Orientation() == TopAbs_REVERSED:
            n = [-c for c in n]
        return n
    except Exception:
        return None


def _edge_use(face, edge):
    """边在 face 中出现的走向：+1 正向 / -1 反向 / None 不属于。"""
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    exp = TopExp_Explorer(face, TopAbs_EDGE)
    while exp.More():
        e = ecast(exp.Current())
        if e.IsSame(edge):
            return -1.0 if e.Orientation() == TopAbs_REVERSED else 1.0
        exp.Next()
    return None


def _is_concave(clf, mid, t, eps=0.05, n_dir=24):
    tn = math.sqrt(sum(c * c for c in t)) or 1.0
    t = [c / tn for c in t]
    ref = [0.0, 0.0, 1.0] if abs(t[2]) < 0.9 else [1.0, 0.0, 0.0]
    u = [t[1] * ref[2] - t[2] * ref[1], t[2] * ref[0] - t[0] * ref[2], t[0] * ref[1] - t[1] * ref[0]]
    un = math.sqrt(sum(c * c for c in u)) or 1.0
    u = [c / un for c in u]
    v = [t[1] * u[2] - t[2] * u[1], t[2] * u[0] - t[0] * u[2], t[0] * u[1] - t[1] * u[0]]
    inside = 0
    for k in range(n_dir):
        a = 2.0 * math.pi * k / n_dir
        p = gp_Pnt(mid[0] + eps * (math.cos(a) * u[0] + math.sin(a) * v[0]),
                   mid[1] + eps * (math.cos(a) * u[1] + math.sin(a) * v[1]),
                   mid[2] + eps * (math.cos(a) * u[2] + math.sin(a) * v[2]))
        clf.Perform(p, 1e-6)
        if clf.State() == TopAbs_IN:
            inside += 1
    return inside / float(n_dir) > 0.5


def _sharp_of_solid(solid, faces, min_angle, min_len, min_concave, out):
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    # 该实体的面集
    fcast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    solid_faces = []
    fexp = TopExp_Explorer(solid, TopAbs_FACE)
    while fexp.More():
        solid_faces.append(fcast(fexp.Current()))
        fexp.Next()
    fset = {f.__hash__() if hasattr(f, "__hash__") else id(f) for f in solid_faces}

    emap: dict[tuple, list[int]] = {}
    for i, f in enumerate(solid_faces):
        exp = TopExp_Explorer(f, TopAbs_EDGE)
        while exp.More():
            k = _edge_key(ecast(exp.Current()))
            if k:
                emap.setdefault(k, []).append(i)
            exp.Next()

    clf = BRepClass3d_SolidClassifier(solid)
    seen = set()
    exp = TopExp_Explorer(solid, TopAbs_EDGE)
    while exp.More():
        e = ecast(exp.Current())
        k = _edge_key(e)
        if not k or k in seen:
            exp.Next()
            continue
        seen.add(k)
        adj = emap.get(k, [])
        if len(adj) != 2:
            exp.Next()
            continue
        n1, n2 = _plane_normal(solid_faces[adj[0]]), _plane_normal(solid_faces[adj[1]])
        if not n1 or not n2:
            exp.Next()
            continue
        dot = max(-1.0, min(1.0, sum(n1[i] * n2[i] for i in range(3))))
        ang = math.degrees(math.acos(dot))
        if ang < min_angle:
            exp.Next()
            continue
        try:
            c = BRepAdaptor_Curve(e)
            mid = 0.5 * (c.FirstParameter() + c.LastParameter())
            p = c.Value(mid)
            dp = c.DN(mid, 1)
            t = [dp.X(), dp.Y(), dp.Z()]
            props = GProp_GProps()
            BRepGProp.LinearProperties_s(e, props)
            length = abs(props.Mass())
        except Exception:
            exp.Next()
            continue
        if length < min_len:
            exp.Next()
            continue
        # O(1) 解析判据：S = dot(cross(n1,n2), t_face1) < 0 → 凹
        o1 = _edge_use(solid_faces[adj[0]], e)
        if o1 is not None:
            t2 = [c * o1 for c in t]
            cr = [n1[1] * n2[2] - n1[2] * n2[1],
                  n1[2] * n2[0] - n1[0] * n2[2],
                  n1[0] * n2[1] - n1[1] * n2[0]]
            s_val = sum(cr[i] * t2[i] for i in range(3))
            concave = s_val < 0
        else:
            concave = _is_concave(clf, (p.X(), p.Y(), p.Z()), t)
        if min_concave and not concave:
            exp.Next()
            continue
        out.append(Feature(type="sharp_edge", id=f"sharp_{len(out)}",
                           measurements={"angle_deg": round(ang, 1),
                                         "length_mm": round(length, 2),
                                         "concave": concave,
                                         "p": [round(p.X(), 2), round(p.Y(), 2), round(p.Z(), 2)]},
                           confidence=0.85))
        exp.Next()


@register("edge.sharp")
def edge_sharp(shape, params: dict) -> list[Feature]:
    min_angle = float(params.get("min_angle_deg", 60.0))
    min_len = float(params.get("min_length_mm", 2.0))
    min_concave = params.get("concave_only", True)

    scast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    se = TopExp_Explorer(shape, TopAbs_SOLID)
    while se.More():
        solids.append(scast(se.Current()))
        se.Next()
    units = solids if len(solids) > 1 else [shape]

    out: list[Feature] = []
    for unit in units:
        _sharp_of_solid(unit, None, min_angle, min_len, min_concave, out)

    out.append(Feature(type="sharp.summary", id="sharp_summary",
                       measurements={"count": len(out),
                                     "total_length_mm": round(sum(
                                         float(f.measurements["length_mm"]) for f in out), 2)},
                       confidence=1.0))
    return out

@register("edge.convex_sharp")
def convex_sharp(shape, params: dict) -> list[Feature]:
    """锐边（未倒钝）：两平面成约 90° 的**凸**边。

    与 edge.sharp 的区别：这里找凸边（S>0），对应 SOP 的"未注倒角锐边"。
    倒角后原 90° 边消失，新出现的 45°/60° 边不在角度带内，不会被误报。
    """
    from .topo import shape_bbox

    min_len = float(params.get("min_length_mm", 2.0))
    lo, hi = float(params.get("angle_min", 80.0)), float(params.get("angle_max", 100.0))

    scast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    se = TopExp_Explorer(shape, TopAbs_SOLID)
    while se.More():
        solids.append(scast(se.Current()))
        se.Next()
    units = solids if len(solids) > 1 else [shape]

    out: list[Feature] = []
    for unit in units:
        _convex_of_solid(unit, min_len, lo, hi, out)

    bb = shape_bbox(shape)
    out.append(Feature(type="convex.summary", id="convex_summary",
                       measurements={"count": len(out),
                                     "bbox": [round(x, 1) for x in bb] if bb else None,
                                     "total_length_mm": round(sum(
                                         float(f.measurements["length_mm"]) for f in out), 2)},
                       confidence=1.0))
    return out


def _convex_of_solid(solid, min_len, lo, hi, out):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    fcast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    faces = []
    fexp = TopExp_Explorer(solid, TopAbs_FACE)
    while fexp.More():
        faces.append(fcast(fexp.Current()))
        fexp.Next()

    emap: dict[tuple, list[int]] = {}
    for i, f in enumerate(faces):
        exp = TopExp_Explorer(f, TopAbs_EDGE)
        while exp.More():
            k = _edge_key(ecast(exp.Current()))
            if k:
                emap.setdefault(k, []).append(i)
            exp.Next()

    seen = set()
    exp = TopExp_Explorer(solid, TopAbs_EDGE)
    while exp.More():
        e = ecast(exp.Current())
        k = _edge_key(e)
        if not k or k in seen:
            exp.Next()
            continue
        seen.add(k)
        adj = emap.get(k, [])
        if len(adj) != 2:
            exp.Next()
            continue
        n1, n2 = _plane_normal(faces[adj[0]]), _plane_normal(faces[adj[1]])
        if not n1 or not n2:
            exp.Next()
            continue
        dot = max(-1.0, min(1.0, sum(n1[i] * n2[i] for i in range(3))))
        ang = math.degrees(math.acos(dot))
        if not (lo <= ang <= hi):
            exp.Next()
            continue
        o1 = _edge_use(faces[adj[0]], e)
        if o1 is None:
            exp.Next()
            continue
        try:
            c = BRepAdaptor_Curve(e)
            mid = 0.5 * (c.FirstParameter() + c.LastParameter())
            p = c.Value(mid)
            dp = c.DN(mid, 1)
            t = [dp.X(), dp.Y(), dp.Z()]
            props = GProp_GProps()
            BRepGProp.LinearProperties_s(e, props)
            length = abs(props.Mass())
        except Exception:
            exp.Next()
            continue
        if length < min_len:
            exp.Next()
            continue
        t2 = [v * o1 for v in t]
        cr = [n1[1] * n2[2] - n1[2] * n2[1],
              n1[2] * n2[0] - n1[0] * n2[2],
              n1[0] * n2[1] - n1[1] * n2[0]]
        s_val = sum(cr[i] * t2[i] for i in range(3))
        if s_val <= 0:
            exp.Next()
            continue
        out.append(Feature(type="convex_edge", id=f"convex_{len(out)}",
                           measurements={"angle_deg": round(ang, 1),
                                         "length_mm": round(length, 2),
                                         "p": [round(p.X(), 2), round(p.Y(), 2), round(p.Z(), 2)]},
                           confidence=0.85))
        exp.Next()

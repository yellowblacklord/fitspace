# -*- coding: utf-8 -*-
"""wall.thickness：局部壁厚（射线测厚，按面积加权统计，**按实体分别统计**）。

对每个实体的每个平面三角面片，从质心沿 −法向打射线，第一个交点距离即局部壁厚。
统计量按三角面片面积加权；每实体单独输出一条 wall 特征，末尾给全局 wall.summary。

装配体必须按实体分别统计：否则不同零件的厚度会混进同一个众数。
"""
from __future__ import annotations

import math

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.GeomAbs import GeomAbs_Plane
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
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


def _stats(pairs):
    if not pairs:
        return None
    mode = _mode(pairs)
    used = [(v, w) for v, w in pairs if v <= 5.0 * mode] if mode else pairs
    if not used:
        used = pairs
    total_w = sum(w for _, w in used) or 1.0
    thin = [(v, w) for v, w in used if mode and v < 0.8 * mode]
    thin_frac = sum(w for _, w in thin) / total_w
    thin_mm = (_wq(thin, 0.5) if thin_frac >= 0.05 and thin else None)
    return {
        "samples": len(pairs), "used": len(used),
        "p95_raw_mm": round(_wq(pairs, 0.95), 3),
        "max_raw_mm": round(max(v for v, _ in pairs), 3),
        "mode_mm": round(mode, 3) if mode else None,
        "min_mm": round(min(v for v, _ in used), 3),
        "p05_mm": round(_wq(used, 0.05), 3),
        "p10_mm": round(_wq(used, 0.10), 3),
        "median_mm": round(_wq(used, 0.50), 3),
        "p90_mm": round(_wq(used, 0.90), 3),
        "p95_mm": round(_wq(used, 0.95), 3),
        "max_mm": round(max(v for v, _ in used), 3),
        "thin_mm": round(thin_mm, 3) if thin_mm else None,
        "thin_area_frac": round(thin_frac, 3),
    }


def _tri_list(tri, trsf, rev):
    """三角面片列表：[{c: 质心, n: 法向, a: 面积}]。"""
    out = []
    for i in range(1, tri.NbTriangles() + 1):
        t = tri.Triangle(i)
        p = []
        for k in range(1, 4):
            pt = tri.Node(t.Value(k)).Transformed(trsf)
            p.append((pt.X(), pt.Y(), pt.Z()))
        u = [p[1][j] - p[0][j] for j in range(3)]
        v = [p[2][j] - p[0][j] for j in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
             u[0] * v[1] - u[1] * v[0]]
        m = math.sqrt(sum(c * c for c in n)) or 1.0
        area = m / 2.0
        nn = [c / m for c in n]
        if rev:
            nn = [-c for c in nn]
        c = [(p[0][j] + p[1][j] + p[2][j]) / 3.0 for j in range(3)]
        out.append({"c": c, "n": nn, "a": area})
    return out


def _pick_spread(tris, k):
    """按面积挑最大的 k 个面片（保持面积加权不受影响）。"""
    if len(tris) <= k:
        return tris
    return sorted(tris, key=lambda t: t["a"], reverse=True)[:k]


def _unused_pick_spread(tris, k):
    if len(tris) <= k:
        return tris
    idx = [max(range(len(tris)), key=lambda i: tris[i]["a"])]
    dist = []
    for i in range(len(tris)):
        d = sum((tris[i]["c"][j] - tris[idx[0]]["c"][j]) ** 2 for j in range(3))
        dist.append(d)
    while len(idx) < k:
        nxt = max(range(len(tris)), key=lambda i: dist[i])
        idx.append(nxt)
        for i in range(len(tris)):
            d = sum((tris[i]["c"][j] - tris[nxt]["c"][j]) ** 2 for j in range(3))
            if d < dist[i]:
                dist[i] = d
    return [tris[i] for i in idx]


def _samples_of(shape, lin, ang, rays_per_face=6):
    """返回 [(厚度, 三角面积)]；shape 会被网格化（调用方负责传副本）。

    rays_per_face > 0 时按“面”采样：每个平面最多打这么多射线，权重 = 面面积/K；
    0 表示旧行为（逐三角全采样，慢但最细）。
    """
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
            surf = BRepAdaptor_Surface(face)
            if surf.GetType() != GeomAbs_Plane:
                exp.Next()
                continue
            # 用平面法向（而非三角绕向）作为外法向，再按面朝向翻转：
            # 三角面片绕向不一定与面朝向一致，逐三角取法向会打反射线方向。
            pn = surf.Plane().Axis().Direction()
        except Exception:
            exp.Next()
            continue
        nx, ny, nz = pn.X(), pn.Y(), pn.Z()
        if rev:
            nx, ny, nz = -nx, -ny, -nz
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is None:
            exp.Next()
            continue
        trsf = loc.Transformation()
        tris = _tri_list(tri, trsf, rev)
        if not tris:
            exp.Next()
            continue
        face_area = sum(t["a"] for t in tris)
        sel = _pick_spread(tris, rays_per_face) if rays_per_face else tris
        w_scale = face_area / max(1e-12, sum(t["a"] for t in sel))
        for t in sel:
            c = t["c"]
            start = [c[0] - nx * 1e-3, c[1] - ny * 1e-3, c[2] - nz * 1e-3]
            inter.Perform(gp_Lin(gp_Pnt(*start), gp_Dir(-nx, -ny, -nz)), 1e-6, 1e5)
            if not inter.IsDone() or inter.NbPnt() == 0:
                continue
            d = min(inter.WParameter(k) for k in range(1, inter.NbPnt() + 1)) + 1e-3
            if d < 0.05:
                continue
            pairs.append((d, t["a"] * w_scale))
        exp.Next()
    return pairs


_MEMO: dict = {}


@register("wall.thickness")
def wall_thickness(shape, params: dict) -> list[Feature]:
    lin = float(params.get("deflection", 0.05))
    ang = float(params.get("angular", 0.3))
    rpf = int(params.get("rays_per_face", 6))
    # 进程内缓存：同一 shape 被多个检测器内部调用时只算一次
    key = (id(shape), lin, ang, rpf)
    if key in _MEMO:
        return _MEMO[key]
    _MEMO[key] = _compute(shape, lin, ang, rpf)
    return _MEMO[key]


def _compute(shape, lin, ang, rpf=6) -> list[Feature]:

    # 在副本上网格化，避免撑大包围盒
    try:
        work = BRepBuilderAPI_Copy(shape, True).Shape()
    except Exception:
        work = shape

    scast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    se = TopExp_Explorer(work, TopAbs_SOLID)
    while se.More():
        solids.append(scast(se.Current()))
        se.Next()
    units = solids if len(solids) > 1 else [work]

    out: list[Feature] = []
    all_pairs: list[tuple[float, float]] = []
    for i, unit in enumerate(units):
        pairs = _samples_of(unit, lin, ang, rpf)
        all_pairs.extend(pairs)
        st = _stats(pairs)
        if st is None:
            out.append(Feature(type="wall", id=f"wall_{i}",
                               measurements={"solid": i, "samples": 0,
                                             "reason": "无有效测厚采样"},
                               confidence=0.0))
            continue
        st["solid"] = i
        out.append(Feature(type="wall", id=f"wall_{i}", measurements=st, confidence=0.8))

    st = _stats(all_pairs)
    if st is None:
        out.append(Feature(type="wall", id="wall.summary",
                           measurements={"samples": 0, "solids": len(units)},
                           confidence=0.0))
        return out
    st["solids"] = len(units)
    st["solid_modes"] = [f.measurements.get("mode_mm") for f in out if f.type == "wall"]
    out.append(Feature(type="wall", id="wall.summary", measurements=st, confidence=0.8))
    return out


def wall_default(feats):
    """给需要"一个代表板厚"的调用方：优先取全局 summary。

    返回 (measurements, confidence)。
    """
    for f in feats:
        if f.type == "wall" and f.id == "wall.summary":
            return f.measurements, f.confidence
    for f in feats:
        if f.type == "wall":
            return f.measurements, f.confidence
    return {}, 0.0


def solid_modes(shape) -> dict:
    """{实体序号: 板厚众数}（装配体里每个零件各自的板厚）。"""
    out = {}
    for f in wall_thickness(shape, {}):
        if f.type != "wall" or not f.id.startswith("wall_") or f.id == "wall.summary":
            continue
        try:
            i = int(f.id.split("_")[1])
        except Exception:
            continue
        v = f.measurements.get("mode_mm") or f.measurements.get("p05_mm")
        if v:
            out[i] = float(v)
    return out

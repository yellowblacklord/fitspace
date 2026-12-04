# -*- coding: utf-8 -*-
"""overhang.angle：悬垂面识别（增材制造）。

两条通路：
- **平面**：直接用面法向（faces.classify）
- **曲面**：三角化后逐片统计法向（圆柱/球/自由曲面）

判据：面法向与构建方向（默认 +Z）的夹角。
n·build < -cos(支撑角)（默认 45°）→ 悬垂。
贴在基板上的底面不算。
"""
from __future__ import annotations

import math

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.GeomAbs import GeomAbs_Plane
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register
from .faces import classify_faces
from .topo import shape_bbox


def _planar_pass(shape, build, cos_lim, min_area, zmin):
    out = []
    for f in classify_faces(shape, {}):
        if f.type != "face":
            continue
        m = f.measurements
        if m.get("surface") != "plane" or "normal" not in m:
            continue
        n = m["normal"]
        if m.get("reversed"):
            n = [-c for c in n]
        nz = sum(n[i] * build[i] for i in range(3))
        if nz >= -cos_lim:
            continue
        area = float(m.get("area_mm2", 0.0))
        if area < min_area:
            continue
        fbb = f.location.get("bbox")
        if zmin is not None and fbb and abs(fbb[2] - zmin) < 1.0 and nz < -0.9:
            continue                      # 基板上的底面
        out.append(Feature(type="overhang_face", id=f"overhang_{len(out)}",
                           source_faces=f.source_faces,
                           measurements={"area_mm2": round(area, 2), "form": "plane",
                                         "normal_dot_build": round(nz, 3)},
                           confidence=0.85))
    return out


def _curved_pass(shape, build, cos_lim, min_area, zmin, deflection, ang_tol):
    BRepMesh_IncrementalMesh(shape, deflection, False, ang_tol, True)
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out = []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = cast(exp.Current())
        rev = exp.Current().Orientation() == TopAbs_REVERSED
        try:
            surf = BRepAdaptor_Surface(face)
            curved = surf.GetType() != GeomAbs_Plane
        except Exception:
            curved = False
        if not curved:
            exp.Next()
            continue
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is None:
            exp.Next()
            continue
        trsf = loc.Transformation()
        area, nt = 0.0, 0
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
            a = m / 2.0
            n = [c / m for c in n]
            if rev:
                n = [-c for c in n]
            nz = sum(n[j] * build[j] for j in range(3))
            if nz >= -cos_lim:
                continue
            cz = (p[0][2] + p[1][2] + p[2][2]) / 3.0
            if zmin is not None and abs(cz - zmin) < 1.0 and nz < -0.9:
                continue
            area += a
            nt += 1
        if area >= min_area:
            out.append(Feature(type="overhang_face", id=f"overhang_c{len(out)}",
                               source_faces=[],
                               measurements={"area_mm2": round(area, 2), "form": "curved",
                                             "triangles": nt},
                               confidence=0.75))
        exp.Next()
    return out


def _support_volume(shape, build, cos_lim, zmin, max_rays=2000):
    """估算支撑体积：每个悬垂三角面片向下打射线，体积 ≈ 面积 × 到下方支撑面的距离。"""
    try:
        from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
        from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
        inter = IntCurvesFace_ShapeIntersector()
        inter.Load(shape, 1e-6)
    except Exception:
        return None, 0

    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    tris = []          # (area, centroid)
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = cast(exp.Current())
        rev = exp.Current().Orientation() == TopAbs_REVERSED
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None:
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
                n = [c / m for c in n]
                if rev:
                    n = [-c for c in n]
                nz = sum(n[j] * build[j] for j in range(3))
                if nz >= -cos_lim:
                    continue
                cz = (p[0][2] + p[1][2] + p[2][2]) / 3.0
                if zmin is not None and abs(cz - zmin) < 1.0 and nz < -0.9:
                    continue
                c = ((p[0][0] + p[1][0] + p[2][0]) / 3.0,
                     (p[0][1] + p[1][1] + p[2][1]) / 3.0,
                     (p[0][2] + p[1][2] + p[2][2]) / 3.0)
                tris.append((m / 2.0, c, n))
        exp.Next()

    if not tris:
        return 0.0, 0

    stride = max(1, len(tris) // max_rays)
    down = [-c for c in build]
    vol = 0.0
    used = 0
    for idx in range(0, len(tris), stride):
        area, (cx, cy, cz), n = tris[idx]
        # 关键：沿外法向挪出材料 0.05mm。曲面的三角弦在实体内部，
        # 直接向下打射线会立刻穿出同一面，得到接近 0 的高度。
        start = gp_Pnt(cx + n[0] * 0.05, cy + n[1] * 0.05, cz + n[2] * 0.05)
        inter.Perform(gp_Lin(start, gp_Dir(*down)), 1e-6, 1e4)
        if inter.IsDone() and inter.NbPnt() > 0:
            h = min(inter.WParameter(k) for k in range(1, inter.NbPnt() + 1))
            vol += area * h * stride
            used += 1
        elif zmin is not None and build[2] > 0:
            # 射线打空 → 支撑从基板（零件最低处）长起
            h = cz - zmin
            if h > 1e-6:
                vol += area * h * stride
                used += 1
    return vol, used


@register("overhang.angle")
def overhang_angle(shape, params: dict) -> list[Feature]:
    build = params.get("build_dir") or [0.0, 0.0, 1.0]
    min_area = float(params.get("min_area_mm2", 5.0))
    angle = float(params.get("support_angle_deg", 45.0))
    deflection = float(params.get("deflection", 0.2))
    ang_tol = float(params.get("angular", 0.3))
    cos_lim = math.cos(math.radians(angle))

    bb = shape_bbox(shape)
    zmin = None
    if bb:
        zmin = bb[2] if build[2] >= 0 else bb[5]

    out = _planar_pass(shape, build, cos_lim, min_area, zmin)
    out += _curved_pass(shape, build, cos_lim, min_area, zmin, deflection, ang_tol)

    total = sum(float(f.measurements["area_mm2"]) for f in out)
    vol, rays = _support_volume(shape, build, cos_lim, zmin)
    m = {"count": len(out), "total_area_mm2": round(total, 1)}
    if vol is not None:
        m["support_volume_mm3"] = round(vol, 1)
        m["support_rays"] = rays
    out.append(Feature(type="overhang.summary", id="overhang_summary",
                       measurements=m, confidence=1.0))
    return out

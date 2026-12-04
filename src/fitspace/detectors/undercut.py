# -*- coding: utf-8 -*-
"""visibility.undercut：倒扣面（从 +Z 与 -Z 都看不到的侧壁）。

对每个接近垂直的平面（|n·pull| < 0.3），从面心向上、向下各打一条射线：
两个方向都命中材料 → 该面从上下都不可达 → 倒扣，三轴无法加工。
"""
from __future__ import annotations

import math

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.GeomAbs import GeomAbs_Plane
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

from ..features import Feature
from .base import register


@register("visibility.undercut")
def undercut(shape, params: dict) -> list[Feature]:
    pull = params.get("pull_dir") or [0.0, 0.0, 1.0]
    min_area = float(params.get("min_area_mm2", 5.0))
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    scast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)

    solids = []
    se = TopExp_Explorer(shape, TopAbs_SOLID)
    while se.More():
        solids.append(scast(se.Current()))
        se.Next()
    units = solids if len(solids) > 1 else [shape]

    out: list[Feature] = []
    for unit in units:
        # 每个实体单独求交：邻件遮挡不算倒扣（装配体尤其重要）
        inter = IntCurvesFace_ShapeIntersector()
        inter.Load(unit, 1e-6)
        exp = TopExp_Explorer(unit, TopAbs_FACE)
        idx = 0
        while exp.More():
            face = cast(exp.Current())
            idx += 1
            ok = False
            area = 0.0
            try:
                s = BRepAdaptor_Surface(face)
                if s.GetType() != GeomAbs_Plane:
                    exp.Next(); continue
                n = s.Plane().Axis().Direction()
                nv = [n.X(), n.Y(), n.Z()]
                if exp.Current().Orientation() == TopAbs_REVERSED:
                    nv = [-c for c in nv]
                if abs(sum(nv[i] * pull[i] for i in range(3))) >= 0.3:
                    exp.Next(); continue
                props = GProp_GProps()
                BRepGProp.SurfaceProperties_s(face, props)
                area = props.Mass()
                if area < min_area:
                    exp.Next(); continue
                c = props.CentreOfMass()
                p = [c.X() + nv[0] * 0.05, c.Y() + nv[1] * 0.05, c.Z() + nv[2] * 0.05]
                hidden = 0
                for sign in (1.0, -1.0):
                    d = [sign * pull[0], sign * pull[1], sign * pull[2]]
                    start = [p[i] + d[i] * 1e-2 for i in range(3)]
                    inter.Perform(gp_Lin(gp_Pnt(*start), gp_Dir(*d)), 1e-6, 1e5)
                    if inter.IsDone() and inter.NbPnt() > 0:
                        hidden += 1
                ok = hidden == 2
            except Exception:
                pass
            if ok:
                out.append(Feature(type="undercut_face", id=f"undercut_{len(out)}",
                                   source_faces=[idx - 1],
                                   measurements={"area_mm2": round(area, 2)},
                                   confidence=0.8))
            exp.Next()

    out.append(Feature(type="undercut.summary", id="undercut_summary",
                       measurements={"count": len(out)}, confidence=1.0))
    return out

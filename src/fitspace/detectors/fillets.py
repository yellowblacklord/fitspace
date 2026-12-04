# -*- coding: utf-8 -*-
"""fillet.radius_set：识别圆角并给出半径集合。

判据：
- 圆柱面：U 参数跨度 < 2π（部分回转）→ 圆角；完整 2π → 孔/轴
- 环面：一律视为圆角，半径取 minor radius
- 球面：暂不处理（角落圆角常为球，v1 再说）
"""
from __future__ import annotations

import math

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Torus
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape

from ..features import Feature
from .base import register

TWO_PI = 2.0 * math.pi


@register("fillet.radius_set")
def fillet_radii(shape: TopoDS_Shape, params: dict) -> list[Feature]:
    tol = float(params.get("span_tol", 0.2))
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out: list[Feature] = []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    idx = 0
    while exp.More():
        face = cast(exp.Current())
        try:
            surf = BRepAdaptor_Surface(face)
            t = surf.GetType()
            r = None
            why = None
            if t == GeomAbs_Cylinder:
                span = surf.LastUParameter() - surf.FirstUParameter()
                if span < TWO_PI - tol:
                    r = surf.Cylinder().Radius()
                    why = "partial_cylinder"
            elif t == GeomAbs_Torus:
                r = surf.Torus().MinorRadius()
                why = "torus"
            if r is not None:
                out.append(Feature(type="fillet", id=f"fillet_{len(out)}",
                                   source_faces=[idx],
                                   measurements={"radius_mm": round(r, 4), "form": why},
                                   confidence=0.9))
        except Exception as e:
            out.append(Feature(type="fillet", id=f"fillet_{len(out)}", source_faces=[idx],
                               measurements={"_error": str(e)[:60]}, confidence=0.0,
                               reason="圆角识别失败"))
        idx += 1
        exp.Next()

    radii = sorted({f.measurements.get("radius_mm") for f in out if f.confidence > 0})
    out.append(Feature(type="fillets.summary", id="fillets_summary",
                       measurements={"count": len(radii), "radii_mm": radii},
                       confidence=1.0))
    return out

# -*- coding: utf-8 -*-
"""boss.detect：凸台/螺柱识别。

判据：圆柱面 + 轴线点在**材料内部** → 凸台（向外凸的圆柱）；
轴线点在材料外 → 孔/凹槽，不在此规则范围。

输出每个凸台的直径、高度与轴向。
"""
from __future__ import annotations

import math

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.TopAbs import TopAbs_FACE, TopAbs_IN
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

from ..features import Feature
from .base import register
from .topo import face_bbox, shape_bbox
from .walls import wall_thickness


@register("boss.detect")
def boss_detect(shape, params: dict) -> list[Feature]:
    min_d = float(params.get("min_diameter_mm", 2.0))
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    clf = BRepClass3d_SolidClassifier(shape)

    out: list[Feature] = []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = cast(exp.Current())
        try:
            surf = BRepAdaptor_Surface(face)
            if surf.GetType() != GeomAbs_Cylinder:
                exp.Next()
                continue
            cyl = surf.Cylinder()
            r = cyl.Radius()
            d = 2.0 * r
            if d < min_d:
                exp.Next()
                continue
            loc = cyl.Axis().Location()
            clf.Perform(gp_Pnt(loc.X(), loc.Y(), loc.Z()), 1e-6)
            if clf.State() != TopAbs_IN:
                exp.Next()
                continue
            ax = cyl.Axis().Direction()
            axv = [ax.X(), ax.Y(), ax.Z()]
            bb = face_bbox(face)
            h = 0.0
            if bb:
                ext = [bb[i + 3] - bb[i] for i in range(3)]
                k = max(range(3), key=lambda i: abs(axv[i]))
                h = ext[k]
            out.append(Feature(type="boss", id=f"boss_{len(out)}",
                               source_faces=[len(out)],
                               measurements={"diameter_mm": round(d, 2),
                                             "radius_mm": round(r, 2),
                                             "height_mm": round(h, 2),
                                             "axis_dir": [round(x, 3) for x in axv]},
                               confidence=0.8))
        except Exception:
            pass
        exp.Next()

    t = None
    wf = wall_thickness(shape, {})
    if wf and wf[0].confidence > 0:
        mm = wf[0].measurements
        t = mm.get("mode_mm") or mm.get("p05_mm")
    out.append(Feature(type="boss_context", id="boss_context",
                       measurements={"thickness_mm": round(float(t), 3) if t else None},
                       confidence=0.9 if t else 0.0))
    return out

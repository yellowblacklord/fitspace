# -*- coding: utf-8 -*-
"""shaft.step_undercut：阶梯轴肩退刀槽。

判据：
- 回转件（轴）上存在两个及以上的主圆柱半径 → 阶梯轴
- 若没有比最小主半径更小的圆柱段（<90%）→ 轴肩处无退刀槽
"""
from __future__ import annotations

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register
from .slender import shaft_slender


@register("shaft.step_undercut")
def shaft_step_undercut(shape, params: dict) -> list[Feature]:
    from .topo import shape_bbox
    bb = shape_bbox(shape)
    if not bb:
        return [Feature(type="step.summary", id="step_summary",
                        measurements={"is_turned": False}, confidence=1.0)]
    dx, dy, dz = bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]
    axisymmetric = abs(dx - dy) <= 0.05 * max(dx, dy, 1e-9) and dz > dx

    fcast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    radii = []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        f = fcast(exp.Current())
        try:
            surf = BRepAdaptor_Surface(f)
            if surf.GetType() == GeomAbs_Cylinder:
                radii.append(round(surf.Cylinder().Radius(), 3))
        except Exception:
            pass
        exp.Next()

    # 排除孔（圆柱）半径：孔的材料在外侧，不是轴段
    from .holes import detect_holes
    hole_radii = [round(float(h.measurements.get("diameter_mm") or 0) / 2.0, 3)
                  for h in detect_holes(shape, {}) if h.type == "hole"]
    radii = [r for r in radii if not any(abs(r - hr) < 0.01 for hr in hole_radii)]
    uniq = sorted(set(radii), reverse=True)
    if not axisymmetric or not uniq:
        return [Feature(type="step.summary", id="step_summary",
                        measurements={"is_turned": False}, confidence=1.0)]
    # 主半径：最大的两个（阶梯轴的两段）
    main = uniq[:2]
    has_step = len(main) == 2 and uniq[0] > 1.15 * uniq[1]
    groove = bool(uniq) and has_step and min(uniq) < 0.9 * min(main)
    return [Feature(type="step_summary", id="step_summary",
                    measurements={"is_turned": True, "radii": uniq,
                                  "main_radii": main, "has_step": has_step,
                                  "has_undercut": groove},
                    confidence=0.85)]

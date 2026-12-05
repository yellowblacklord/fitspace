# -*- coding: utf-8 -*-
"""frame.tube：机架方通规格式检查。

对上下文声明的方通零件（frame_tubes），读取：
- 外形尺寸（包围盒）
- 该零件的板厚众数（wall.thickness 逐实体结果）

再在评估器里与允许的规格系列比对。
"""
from __future__ import annotations

from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register
from .topo import shape_bbox
from .walls import wall_thickness


@register("frame.tube")
def frame_tube(shape, params: dict) -> list[Feature]:
    idxs = params.get("frame_tubes") or []
    if not idxs:
        return [Feature(type="tube.summary", id="tube_summary",
                        measurements={"error": "未声明方通零件"}, confidence=0.0)]

    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        solids.append(cast(exp.Current()))
        exp.Next()

    # 逐实体板厚（wall_<i> 与实体遍历顺序一致）
    wall = {}
    for f in wall_thickness(shape, {}):
        if f.type == "wall" and f.id.startswith("wall_") and f.id != "wall.summary":
            try:
                wall[int(f.id.split("_")[1])] = f.measurements
            except Exception:
                pass

    out: list[Feature] = []
    for i in idxs[:200]:
        try:
            i = int(i)
        except Exception:
            continue
        if not (0 <= i < len(solids)):
            continue
        bb = shape_bbox(solids[i])
        if not bb:
            continue
        dims = sorted([bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]], reverse=True)
        m = wall.get(i) or {}
        out.append(Feature(type="frame_tube", id=f"tube_{i}",
                           measurements={"solid": i,
                                         "dims_mm": [round(d, 1) for d in dims],
                                         "thickness_mm": m.get("mode_mm") or m.get("p05_mm")},
                           confidence=0.8))
    return out + [Feature(type="tube.summary", id="tube_summary",
                          measurements={"solids": len(solids),
                                        "declared": len(idxs),
                                        "checked": len(out)},
                          confidence=1.0)]

@register("column.check")
def column_check(shape, params: dict) -> list[Feature]:
    """对声明的立柱零件读取长度与最小截面。"""
    idxs = params.get("columns") or []
    if not idxs:
        return [Feature(type="col.summary", id="col_summary",
                        measurements={"error": "未声明立柱零件"}, confidence=0.0)]
    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        solids.append(cast(exp.Current()))
        exp.Next()
    out: list[Feature] = []
    for i in idxs[:200]:
        try:
            i = int(i)
        except Exception:
            continue
        if not (0 <= i < len(solids)):
            continue
        bb = shape_bbox(solids[i])
        if not bb:
            continue
        dims = sorted([bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]], reverse=True)
        out.append(Feature(type="column", id=f"col_{i}",
                           measurements={"solid": i,
                                         "length_mm": round(dims[0], 1),
                                         "section_mm": round(min(dims[1], dims[2]), 1),
                                         "dims_mm": [round(d, 1) for d in dims]},
                           confidence=0.85))
    return out + [Feature(type="col.summary", id="col_summary",
                          measurements={"solids": len(solids), "declared": len(idxs),
                                        "checked": len(out)}, confidence=1.0)]

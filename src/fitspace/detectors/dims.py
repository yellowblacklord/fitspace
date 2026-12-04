# -*- coding: utf-8 -*-
"""dims.bbox：零件级尺寸特征（厚度 / 外形尺寸 / 是否回转体）。

Boothroyd 定义：
- thickness = 最小包围盒的最短边；**圆柱件取半径**
- size      = 最大外形尺寸
"""
from __future__ import annotations

from OCP.BRep import BRep_Tool
from OCP.TopAbs import TopAbs_VERTEX
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape

from ..features import Feature
from .base import register
from .faces import classify_faces


def _bbox(shape):
    """用 BRepBndLib 求整体包围盒（圆柱顶点只有接缝点，用顶点会退化）。"""
    from .topo import shape_bbox
    return shape_bbox(shape)


@register("dims.bbox")
def bbox_dimensions(shape: TopoDS_Shape, params: dict) -> list[Feature]:
    bb = _bbox(shape)
    if bb is None:
        return [Feature(type="part", id="part_0", measurements={}, confidence=0.0,
                        reason="无顶点，无法求包围盒")]
    dx, dy, dz = bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]
    dims = sorted([dx, dy, dz])
    thickness, mid, size = dims[0], dims[1], dims[2]

    # 圆柱件：一个圆柱面 + 两个平面，且截面接近正方形 → 厚度取半径
    feats = classify_faces(shape, {})
    surf = [f for f in feats if f.type == "faces.summary"][0].measurements["by_surface"]
    is_cylinder = surf.get("cylinder", 0) == 1 and surf.get("plane", 0) == 2 \
        and abs(dx - dy) < 1e-2 and dz > dx
    if is_cylinder:
        thickness = dx / 2.0

    return [Feature(type="part", id="part_0",
                    measurements={"bbox": [round(v, 3) for v in bb],
                                  "dim_x": round(dx, 3), "dim_y": round(dy, 3),
                                  "dim_z": round(dz, 3),
                                  "thickness_mm": round(thickness, 3),
                                  "size_mm": round(size, 3),
                                  "is_cylinder": is_cylinder},
                    confidence=1.0)]

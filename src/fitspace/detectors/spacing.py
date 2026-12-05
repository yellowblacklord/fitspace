# -*- coding: utf-8 -*-
"""hole.spacing：冲孔直径与孔间距（相对板厚 T）。

输出两类特征：
- hole_size：单个孔的直径 vs 板厚
- hole_pair：两孔壁之间的最小距离
"""
from __future__ import annotations

from OCP.BRep import BRep_Builder
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.TopoDS import TopoDS_Compound

from ..features import Feature
from .base import register
from .faces import _face_cast  # noqa: F401  (保持导入习惯)
from .holes import detect_holes
from .bends import _faces_in_order
from .walls import wall_default, wall_thickness


def _compound(faces, idxs):
    bld = BRep_Builder()
    comp = TopoDS_Compound()
    bld.MakeCompound(comp)
    for i in idxs:
        bld.Add(comp, faces[i])
    return comp


@register("hole.spacing")
def hole_spacing(shape, params: dict) -> list[Feature]:
    feats = list(detect_holes(shape, {}))
    holes = [f for f in feats if f.type == "hole"]
    if not holes:
        return feats

    t = params.get("thickness_mm")
    if t is None:
        mm, conf = wall_default(wall_thickness(shape, {}))
        if conf > 0:
            t = mm.get("p05_mm") or mm.get("median_mm")
    if not t:
        return feats

    from .topo import face_solid_map
    from .walls import solid_modes

    fmap = face_solid_map(shape)
    modes = solid_modes(shape)
    faces = _faces_in_order(shape)

    def _t_of(h):
        k = fmap.get(h.source_faces[0]) if h.source_faces else None
        return modes.get(k) or float(t)

    for h in holes:
        feats.append(Feature(type="hole_size", id=f"size_{h.id}",
                             source_faces=h.source_faces,
                             measurements={"hole_id": h.id,
                                           "diameter_mm": h.measurements["diameter_mm"],
                                           "thickness_mm": round(_t_of(h), 3)},
                             location=h.location, confidence=0.9))

    for i in range(len(holes)):
        for j in range(i + 1, len(holes)):
            a, b = holes[i], holes[j]
            ca = _compound(faces, a.source_faces)
            cb = _compound(faces, b.source_faces)
            d = BRepExtrema_DistShapeShape(ca, cb)
            d.Perform()
            if not d.IsDone():
                continue
            feats.append(Feature(type="hole_pair", id=f"pair_{a.id}_{b.id}",
                                 source_faces=a.source_faces + b.source_faces,
                                 measurements={"hole_a": a.id, "hole_b": b.id,
                                               "gap_mm": round(d.Value(), 3),
                                               "thickness_mm": round(_t_of(a), 3)},
                                 location=a.location, confidence=0.8))
    return feats

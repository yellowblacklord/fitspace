# -*- coding: utf-8 -*-
"""hole.to_bend：钣金冲孔到折弯面的距离。

E = 孔壁到折弯面的最小距离；T = 板厚；R = 折弯半径。
规则要求 E ≥ 1.5T + R。
"""
from __future__ import annotations

from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRep import BRep_Builder
from OCP.TopoDS import TopoDS, TopoDS_Compound

from ..features import Feature
from .base import register
from .bends import _faces_in_order, detect_bends
from .holes import detect_holes
from .walls import wall_default, wall_thickness

TOL = 0.15


@register("hole.to_bend")
def hole_to_bend(shape, params: dict) -> list[Feature]:
    feats = list(detect_holes(shape, {})) + list(detect_bends(shape, {}))
    holes = [f for f in feats if f.type == "hole"]
    bends = [f for f in feats if f.type == "bend"]
    if not holes or not bends:
        return feats

    faces = _faces_in_order(shape)

    # 板厚：优先参数，其次测厚
    t = params.get("thickness_mm")
    if t is None:
        mm, conf = wall_default(wall_thickness(shape, {}))
        if conf > 0:
            t = mm.get("p05_mm") or mm.get("median_mm") or mm.get("min_mm")
    if not t:
        return feats

    from .topo import face_solid_map
    from .walls import solid_modes

    fmap = face_solid_map(shape)
    modes = solid_modes(shape)

    # 把孔面合成一个 compound，便于一次求距
    bld = BRep_Builder()

    for h in holes:
        comp = TopoDS_Compound()
        bld.MakeCompound(comp)
        for fi in h.source_faces:
            bld.Add(comp, faces[fi])

        best = None
        for b in bends:
            for bi in b.source_faces:
                d = BRepExtrema_DistShapeShape(comp, faces[bi])
                d.Perform()
                if d.IsDone():
                    v = d.Value()
                    if best is None or v < best[0]:
                        best = (v, b)
        if best is None:
            continue
        e, b = best
        r = float(b.measurements["radius_mm"])
        k = fmap.get(h.source_faces[0]) if h.source_faces else None
        t_h = modes.get(k) or float(t)
        need = 1.5 * t_h + r
        feats.append(Feature(type="hole_bend", id=f"hb_{h.id}",
                             source_faces=h.source_faces + b.source_faces,
                             measurements={"hole_id": h.id,
                                           "diameter_mm": h.measurements["diameter_mm"],
                                           "edge_to_bend_mm": round(e, 3),
                                           "thickness_mm": round(float(t_h), 3),
                                           "bend_radius_mm": r,
                                           "required_mm": round(need, 3)},
                             location=h.location, confidence=0.8))
    return feats

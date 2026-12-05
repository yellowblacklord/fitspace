# -*- coding: utf-8 -*-
"""fillet.kind：区分内圆角（凹）与外圆角（凸）。

判据：圆角面的**轴线位置**在实体内部还是外部。
- 轴线在材料内 → 凸圆角（外圆角）
- 轴线在材料外 → 凹圆角（内圆角）
"""
from __future__ import annotations

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Torus
from OCP.TopAbs import TopAbs_FACE, TopAbs_IN, TopAbs_OUT
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

from ..features import Feature
from .base import register
from .fillets import fillet_radii
from .walls import wall_default, wall_thickness


def _faces_in_order(shape):
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out, exp = [], TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


@register("fillet.kind")
def fillet_kind(shape, params: dict) -> list[Feature]:
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from .topo import shape_bbox
    from .walls import wall_thickness

    feats = list(fillet_radii(shape, {}))
    faces = _faces_in_order(shape)
    clf = BRepClass3d_SolidClassifier(shape)

    # 每个实体单独分类：邻件会被整体分类器误判；同时拿到每个实体的板厚
    scast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    se = TopExp_Explorer(shape, TopAbs_SOLID)
    while se.More():
        solids.append(scast(se.Current()))
        se.Next()
    units = solids if len(solids) > 1 else [shape]

    # 面 → 实体索引（按 IsSame 匹配）
    face_index = {id(f): i for i, f in enumerate(faces)}
    face_solid = {}
    for k, unit in enumerate(units):
        fexp = TopExp_Explorer(unit, TopAbs_FACE)
        while fexp.More():
            fk = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)(fexp.Current())
            for i, f in enumerate(faces):
                if f.IsSame(fk):
                    face_solid[i] = k
                    break
            fexp.Next()

    # 每个实体的板厚
    wall_feats = wall_thickness(shape, {})
    solid_t = {}
    for wf in wall_feats:
        if wf.type == "wall" and wf.id.startswith("wall_") and wf.id != "wall.summary":
            solid_t[int(wf.id.split("_")[1])] = wf.measurements.get("mode_mm") or wf.measurements.get("p05_mm")

    out: list[Feature] = []
    for f in feats:
        if f.type != "fillet" or f.confidence <= 0:
            continue
        fi = f.source_faces[0] if f.source_faces else None
        if fi is None:
            continue
        unit_idx = face_solid.get(fi)
        unit_clf = BRepClass3d_SolidClassifier(units[unit_idx]) if unit_idx is not None else clf
        try:
            surf = BRepAdaptor_Surface(faces[fi])
            if surf.GetType() == GeomAbs_Cylinder:
                p = surf.Cylinder().Axis().Location()
            elif surf.GetType() == GeomAbs_Torus:
                p = surf.Torus().Axis().Location()
            else:
                continue
            # 轴线定位点可能落在边界上；取面中心在轴线上的投影点再分类
            try:
                from .topo import face_bbox
                bb = face_bbox(faces[fi])
                if bb:
                    cx = (bb[0] + bb[3]) / 2.0
                    cy = (bb[1] + bb[4]) / 2.0
                    cz = (bb[2] + bb[5]) / 2.0
                    dx = (surf.Cylinder().Axis().Direction().X() if surf.GetType() == GeomAbs_Cylinder
                          else surf.Torus().Axis().Direction().X())
                    dy = (surf.Cylinder().Axis().Direction().Y() if surf.GetType() == GeomAbs_Cylinder
                          else surf.Torus().Axis().Direction().Y())
                    dz = (surf.Cylinder().Axis().Direction().Z() if surf.GetType() == GeomAbs_Cylinder
                          else surf.Torus().Axis().Direction().Z())
                    t = (cx - p.X()) * dx + (cy - p.Y()) * dy + (cz - p.Z()) * dz
                    p = gp_Pnt(p.X() + t * dx, p.Y() + t * dy, p.Z() + t * dz)
            except Exception:
                pass
            unit_clf.Perform(gp_Pnt(p.X(), p.Y(), p.Z()), 1e-6)
            st = unit_clf.State()
        except Exception:
            continue
        kind = "convex" if st == TopAbs_IN else ("concave" if st == TopAbs_OUT else "on")
        h = None
        try:
            from .topo import face_bbox
            bb = face_bbox(faces[fi])
            if bb:
                ax = surf.Cylinder().Axis().Direction() if surf.GetType() == GeomAbs_Cylinder else None
                ext = [bb[i + 3] - bb[i] for i in range(3)]
                if ax is not None:
                    axv = [ax.X(), ax.Y(), ax.Z()]
                    k = max(range(3), key=lambda i: abs(axv[i]))
                    h = round(ext[k], 2)
                else:
                    h = round(max(ext), 2)
        except Exception:
            h = None
        out.append(Feature(type="fillet_kind", id=f"fk_{len(out)}",
                           source_faces=[fi],
                           measurements={"radius_mm": float(f.measurements["radius_mm"]),
                                         "kind": kind, "height_mm": h,
                                         "thickness_mm": solid_t.get(unit_idx)},
                           confidence=0.8))

    t = None
    mm, conf = wall_default(wall_thickness(shape, {}))
    if conf > 0:
        t = mm.get("mode_mm") or mm.get("p05_mm")
    out.append(Feature(type="fillet_context", id="fillet_context",
                       measurements={"thickness_mm": round(float(t), 3) if t else None},
                       confidence=0.9 if t else 0.0))
    return out

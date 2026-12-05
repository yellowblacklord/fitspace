# -*- coding: utf-8 -*-
"""fillet.kind：区分内圆角（凹）与外圆角（凸）。

判据：圆角面的**轴线位置**在实体内部还是外部。
- 轴线在材料内 → 凸圆角（外圆角）
- 轴线在材料外 → 凹圆角（内圆角）

性能：分类点按 (实体, 坐标) 去重（同一轴线的多个面片只算一次），
且先做实体包围盒快速判外。
"""
from __future__ import annotations

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Torus
from OCP.TopAbs import TopAbs_FACE, TopAbs_IN
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

from ..features import Feature
from .base import register
from .fillets import fillet_radii


def _faces_in_order(shape):
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out, exp = [], TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _axis_of(surf):
    if surf.GetType() == GeomAbs_Cylinder:
        return surf.Cylinder().Axis()
    if surf.GetType() == GeomAbs_Torus:
        return surf.Torus().Axis()
    return None


def _kind_point(surf, bb):
    """轴线定位点在面中心投影处；返回 gp_Pnt 或 None。"""
    ax = _axis_of(surf)
    if ax is None or not bb:
        return None
    p = ax.Location()
    d = ax.Direction()
    cx = (bb[0] + bb[3]) / 2.0
    cy = (bb[1] + bb[4]) / 2.0
    cz = (bb[2] + bb[5]) / 2.0
    t = (cx - p.X()) * d.X() + (cy - p.Y()) * d.Y() + (cz - p.Z()) * d.Z()
    return gp_Pnt(p.X() + t * d.X(), p.Y() + t * d.Y(), p.Z() + t * d.Z())


def _in_bbox(bb, p, margin=1e-6):
    if not bb:
        return True
    return (bb[0] - margin <= p.X() <= bb[3] + margin
            and bb[1] - margin <= p.Y() <= bb[4] + margin
            and bb[2] - margin <= p.Z() <= bb[5] + margin)


@register("fillet.kind")
def fillet_kind(shape, params: dict) -> list[Feature]:
    from OCP.TopAbs import TopAbs_SOLID

    from .topo import face_bbox, face_solid_map, shape_bbox
    from .walls import wall_default, wall_thickness

    feats = list(fillet_radii(shape, {}))
    faces = _faces_in_order(shape)

    scast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    solids = []
    se = TopExp_Explorer(shape, TopAbs_SOLID)
    while se.More():
        solids.append(scast(se.Current()))
        se.Next()
    units = solids if len(solids) > 1 else [shape]

    face_solid = face_solid_map(shape)
    clfs = [BRepClass3d_SolidClassifier(u) for u in units]
    unit_bb = [shape_bbox(u) for u in units]
    _bbox_cache = {}

    def _bb(fi):
        if fi not in _bbox_cache:
            _bbox_cache[fi] = face_bbox(faces[fi])
        return _bbox_cache[fi]

    # ---- 第一遍：收集分类点（按 实体+坐标 去重） ----
    cand = []          # [(fi, unit_idx, kind_point, surf, bb)]
    uniq = {}          # key -> True（待分类）
    for f in feats:
        if f.type != "fillet" or f.confidence <= 0:
            continue
        fi = f.source_faces[0] if f.source_faces else None
        if fi is None:
            continue
        k = face_solid.get(fi)
        if k is None:
            continue
        try:
            surf = BRepAdaptor_Surface(faces[fi])
        except Exception:
            continue
        bb = _bb(fi)
        p = _kind_point(surf, bb)
        cand.append((fi, k, p, surf, bb))
        if p is not None:
            key = (k, round(p.X(), 4), round(p.Y(), 4), round(p.Z(), 4))
            uniq[key] = p

    # ---- 第二遍：只分类去重后的点 ----
    kind_of = {}
    for (k, rx, ry, rz), p in uniq.items():
        if not _in_bbox(unit_bb[k], p):
            kind_of[(k, rx, ry, rz)] = "concave"   # 在实体包围盒外 → 材料外部
            continue
        try:
            clfs[k].Perform(p, 1e-6)
            st = clfs[k].State()
        except Exception:
            continue
        kind_of[(k, rx, ry, rz)] = "convex" if st == TopAbs_IN else "concave"

    # ---- 第三遍：组装特征 ----
    wall_feats = wall_thickness(shape, {})
    solid_t = {}
    for wf in wall_feats:
        if wf.type == "wall" and wf.id.startswith("wall_") and wf.id != "wall.summary":
            try:
                solid_t[int(wf.id.split("_")[1])] = (
                    wf.measurements.get("mode_mm") or wf.measurements.get("p05_mm"))
            except Exception:
                pass

    out: list[Feature] = []
    for fi, k, p, surf, bb in cand:
        if p is None:
            continue
        key = (k, round(p.X(), 4), round(p.Y(), 4), round(p.Z(), 4))
        kind = kind_of.get(key)
        if kind is None:
            continue
        h = None
        try:
            ext = [bb[i + 3] - bb[i] for i in range(3)] if bb else None
            if ext:
                if surf.GetType() == GeomAbs_Cylinder:
                    ax = surf.Cylinder().Axis().Direction()
                    axv = [ax.X(), ax.Y(), ax.Z()]
                    h = round(ext[max(range(3), key=lambda i: abs(axv[i]))], 2)
                else:
                    h = round(max(ext), 2)
        except Exception:
            h = None
        out.append(Feature(type="fillet_kind", id=f"fk_{len(out)}",
                           source_faces=[fi],
                           measurements={"radius_mm": float(
                               next((x.measurements["radius_mm"] for x in feats
                                     if x.type == "fillet" and x.source_faces
                                     and x.source_faces[0] == fi), 0.0)),
                               "kind": kind, "height_mm": h,
                               "thickness_mm": solid_t.get(k)},
                           confidence=0.8))

    t = None
    mm, conf = wall_default(wall_thickness(shape, {}))
    if conf > 0:
        t = mm.get("mode_mm") or mm.get("p05_mm")
    out.append(Feature(type="fillet_context", id="fillet_context",
                       measurements={"thickness_mm": round(float(t), 3) if t else None},
                       confidence=0.9 if t else 0.0))
    return out

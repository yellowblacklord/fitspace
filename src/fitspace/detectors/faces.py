# -*- coding: utf-8 -*-
"""faces.classify：把 B-rep 的面按曲面类型分类，并给出几何参数。

这是所有检测器的地基：孔=圆柱、倒角=锥、圆角=环面或小圆柱。
"""
from __future__ import annotations

import math

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepGProp import BRepGProp
from OCP.GeomAbs import (GeomAbs_BSplineSurface, GeomAbs_BezierSurface,
                         GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_OffsetSurface,
                         GeomAbs_OtherSurface, GeomAbs_Plane, GeomAbs_Sphere,
                         GeomAbs_SurfaceOfExtrusion, GeomAbs_SurfaceOfRevolution,
                         GeomAbs_Torus)
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_VERTEX
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape

from ..features import Feature
from .base import register

SURF_TYPES = {
    GeomAbs_Plane: "plane", GeomAbs_Cylinder: "cylinder", GeomAbs_Cone: "cone",
    GeomAbs_Sphere: "sphere", GeomAbs_Torus: "torus",
    GeomAbs_BezierSurface: "bezier", GeomAbs_BSplineSurface: "bspline",
    GeomAbs_SurfaceOfRevolution: "revolution", GeomAbs_SurfaceOfExtrusion: "extrusion",
    GeomAbs_OffsetSurface: "offset", GeomAbs_OtherSurface: "other",
}


def _face_cast(shape):
    return (getattr(TopoDS, "Face_s", None) or TopoDS.Face)(shape)


def _pt(p) -> list[float]:
    return [round(p.X(), 4), round(p.Y(), 4), round(p.Z(), 4)]


def _dir(d) -> list[float]:
    return [round(d.X(), 6), round(d.Y(), 6), round(d.Z(), 6)]


def _face_bbox(face):
    """用 BRepBndLib 求面包围盒（曲面顶点可能只有接缝点）。"""
    from .topo import face_bbox as _bbox
    return _bbox(face)


@register("faces.classify")
def classify_faces(shape: TopoDS_Shape, params: dict) -> list[Feature]:
    """每个面一条 Feature；另加一条 summary。"""
    feats: list[Feature] = []
    counts: dict[str, int] = {}
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    idx = 0
    while exp.More():
        face = _face_cast(exp.Current())
        try:
            surf = BRepAdaptor_Surface(face)
            stype = SURF_TYPES.get(surf.GetType(), "other")
            counts[stype] = counts.get(stype, 0) + 1

            props = GProp_GProps()
            BRepGProp.SurfaceProperties_s(face, props)
            m: dict = {"surface": stype, "area_mm2": round(props.Mass(), 3),
                       "reversed": exp.Current().Orientation() == TopAbs_REVERSED}

            if stype == "cylinder":
                cyl = surf.Cylinder()
                m["radius_mm"] = round(cyl.Radius(), 4)
                m["axis_point"] = _pt(cyl.Axis().Location())
                m["axis_dir"] = _dir(cyl.Axis().Direction())
                m["u_span_deg"] = round(math.degrees(surf.LastUParameter() - surf.FirstUParameter()), 2)
            elif stype == "cone":
                cone = surf.Cone()
                m["semi_angle_deg"] = round(math.degrees(cone.SemiAngle()), 2)
                m["radius_mm"] = round(cone.RefRadius(), 4)
                m["axis_dir"] = _dir(cone.Axis().Direction())
            elif stype == "sphere":
                m["radius_mm"] = round(surf.Sphere().Radius(), 4)
            elif stype == "torus":
                tor = surf.Torus()
                m["major_radius_mm"] = round(tor.MajorRadius(), 4)
                m["minor_radius_mm"] = round(tor.MinorRadius(), 4)
            elif stype == "plane":
                m["normal"] = _dir(surf.Plane().Axis().Direction())
                m["origin"] = _pt(surf.Plane().Location())

            feats.append(Feature(type="face", id=f"face_{idx}", source_faces=[idx],
                                 measurements=m,
                                 location={"bbox": _face_bbox(face)},
                                 confidence=1.0))
        except Exception as e:
            feats.append(Feature(type="face", id=f"face_{idx}", source_faces=[idx],
                                 measurements={"_error": f"{type(e).__name__}: {e}"},
                                 confidence=0.0, reason="分类失败"))
        idx += 1
        exp.Next()

    feats.append(Feature(type="faces.summary", id="faces_summary",
                         measurements={"count": idx, "by_surface": counts},
                         confidence=1.0))
    return feats

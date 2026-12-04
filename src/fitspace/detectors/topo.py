# -*- coding: utf-8 -*-
"""拓扑/几何小工具：包围盒、沿轴跨度。

注意：曲面的顶点可能只有接缝两点，用顶点求包围盒会退化；
必须用 BRepBndLib（它会考虑曲面参数范围）。
"""
from __future__ import annotations

from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib


def _corners(bb):
    xs = [bb[0], bb[0], bb[0], bb[0], bb[3], bb[3], bb[3], bb[3]]
    ys = [bb[1], bb[1], bb[4], bb[4], bb[1], bb[1], bb[4], bb[4]]
    zs = [bb[2], bb[5], bb[2], bb[5], bb[2], bb[5], bb[2], bb[5]]
    return list(zip(xs, ys, zs))


def face_bbox(face):
    """返回 [xmin,ymin,zmin,xmax,ymax,zmax]，失败返回 None。"""
    try:
        b = Bnd_Box()
        BRepBndLib.Add_s(face, b)
        if b.IsVoid():
            return None
        p0, p1 = b.CornerMin(), b.CornerMax()
        return [round(p0.X(), 3), round(p0.Y(), 3), round(p0.Z(), 3),
                round(p1.X(), 3), round(p1.Y(), 3), round(p1.Z(), 3)]
    except Exception:
        return None


def shape_bbox(shape):
    try:
        b = Bnd_Box()
        BRepBndLib.Add_s(shape, b)
        if b.IsVoid():
            return None
        p0, p1 = b.CornerMin(), b.CornerMax()
        return [p0.X(), p0.Y(), p0.Z(), p1.X(), p1.Y(), p1.Z()]
    except Exception:
        return None


def span_along(face, d):
    """面沿方向 d 的跨度（bbox 八角点投影，保守）。"""
    bb = face_bbox(face)
    if not bb:
        return None
    ts = [c[0] * d[0] + c[1] * d[1] + c[2] * d[2] for c in _corners(bb)]
    return min(ts), max(ts)


def span_along_shape(shape, d):
    bb = shape_bbox(shape)
    if not bb:
        return None
    ts = [c[0] * d[0] + c[1] * d[1] + c[2] * d[2] for c in _corners(bb)]
    return min(ts), max(ts)

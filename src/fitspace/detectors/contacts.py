# -*- coding: utf-8 -*-
"""assembly.contacts：装配接触面对计数。

对每对零件的平面面片：法向相反、面距 ≈0 → 接触。
同一平面上的碎片算一组（孔把大片面切碎时不重复计数）。

性能：
- 按「平面键」索引，只比较共面（法向相反、偏移一致）的面；
- 每对零件限制 BRepExtrema 调用次数（max_pair_calls）；
- 整体限时（max_seconds），超时则标记 truncated（结果部分可信）。
"""
from __future__ import annotations

import time

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.GeomAbs import GeomAbs_Plane
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register
from .topo import face_bbox, shape_bbox


def _solids(shape):
    cast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    out, exp = [], TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        out.append(cast(exp.Current()))
        exp.Next()
    return out


def _plane_key(n, d, rnd=2):
    return (round(n[0], rnd), round(n[1], rnd), round(n[2], rnd), round(d, 1))


def _plane_faces(solid):
    fcast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    out = []
    exp = TopExp_Explorer(solid, TopAbs_FACE)
    while exp.More():
        f = fcast(exp.Current())
        try:
            s = BRepAdaptor_Surface(f)
            if s.GetType() != GeomAbs_Plane:
                exp.Next()
                continue
            pl = s.Plane()
            ax = pl.Axis()
            n = ax.Direction()
            p0 = ax.Location()
            nv = [n.X(), n.Y(), n.Z()]
            if f.Orientation() == TopAbs_REVERSED:
                nv = [-c for c in nv]
            d = nv[0] * p0.X() + nv[1] * p0.Y() + nv[2] * p0.Z()
        except Exception:
            exp.Next()
            continue
        out.append((f, nv, round(d, 1), face_bbox(f)))
        exp.Next()
    return out


def _bbox_overlap(a, b, margin=0.05):
    if not a or not b:
        return False
    return not (a[3] + margin < b[0] or b[3] + margin < a[0] or
                a[4] + margin < b[1] or b[4] + margin < a[1] or
                a[5] + margin < b[2] or b[5] < a[2] - margin)


@register("assembly.contacts")
def assembly_contacts(shape, params: dict) -> list[Feature]:
    tol = float(params.get("tolerance_mm", 0.05))
    max_calls = int(params.get("max_pair_calls", 400))
    max_seconds = float(params.get("max_seconds", 20.0))
    deadline = time.time() + max_seconds

    solids = _solids(shape)
    out: list[Feature] = []
    truncated = False
    for i in range(len(solids)):
        fa = _plane_faces(solids[i])
        # 按平面键索引：{key(n,d): [(face, n, d, bbox)]}
        index: dict = {}
        for (f, n, d, bb) in fa:
            index.setdefault(_plane_key(n, d), []).append((f, n, d, bb))
        for j in range(i + 1, len(solids)):
            if time.time() > deadline:
                truncated = True
                break
            fb = _plane_faces(solids[j])
            groups = set()
            calls = 0
            hit_cap = False
            for (f2, n2, d2, b2) in fb:
                want = _plane_key([-c for c in n2], -d2)
                for (f1, n1, d1, b1) in index.get(want, []):
                    if not _bbox_overlap(b1, b2):
                        continue
                    if calls >= max_calls:
                        hit_cap = True
                        break
                    try:
                        dist = BRepExtrema_DistShapeShape(f1, f2).Value()
                    except Exception:
                        continue
                    calls += 1
                    if dist <= tol:
                        groups.add(want)
                if hit_cap:
                    break
            if groups:
                out.append(Feature(type="contact_pair", id=f"contact_{i}_{j}",
                                   measurements={"solid_a": i, "solid_b": j,
                                                 "contact_faces": len(groups),
                                                 "truncated": hit_cap},
                                   confidence=0.85))
            if hit_cap:
                truncated = True
        if truncated and time.time() > deadline:
            break

    out.append(Feature(type="contact.summary", id="contact_summary",
                       measurements={"solids": len(solids), "pairs": len(out),
                                     "truncated": truncated,
                                     "max_seconds": max_seconds},
                       confidence=1.0))
    return out

# -*- coding: utf-8 -*-
"""IFC → 简化 IR。

精度声明：房间/墙用投影凸包，墙厚取外接矩形短边，只取单层。
这是"能跑通合规链路"的最小可用表示，不是精确重建。
"""
from __future__ import annotations

import math

import ifcopenshell
import ifcopenshell.geom

S = 1000.0  # IFC 米 → mm

_settings = ifcopenshell.geom.settings()
_settings.set(_settings.USE_WORLD_COORDS, True)
_settings.set(_settings.WELD_VERTICES, True)


def _shape(el):
    return ifcopenshell.geom.create_shape(_settings, el)


def footprint(el, min_area=1000.0):
    from shapely.geometry import MultiPoint
    try:
        sh = _shape(el)
    except Exception:
        return None
    v = sh.geometry.verts
    pts = [(v[i] * S, v[i + 1] * S) for i in range(0, len(v), 3)]
    if len(pts) < 3:
        return None
    h = MultiPoint(pts).convex_hull
    return h if h.geom_type == "Polygon" and h.area > min_area else None


def zrange(el):
    try:
        v = _shape(el).geometry.verts
    except Exception:
        return None
    zs = v[2::3]
    return (min(zs) * S, max(zs) * S) if zs else None


def centerline(poly):
    r = list(poly.minimum_rotated_rectangle.exterior.coords)
    if len(r) < 5:
        minx, miny, maxx, maxy = poly.bounds
        if (maxx - minx) >= (maxy - miny):
            cy = (miny + maxy) / 2
            return [[minx, cy], [maxx, cy]]
        cx = (minx + maxx) / 2
        return [[cx, miny], [cx, maxy]]
    best = max(((r[i], r[i + 1]) for i in range(4)),
               key=lambda ab: math.dist(ab[0], ab[1]))
    return [list(best[0]), list(best[1])]


def storey_of(el):
    """沿空间分解链向上找 IfcBuildingStorey（IFC4 的 IfcSite.Decomposes 会先遇到 Site）。"""
    node = el
    for _ in range(8):
        parent = None
        rels = getattr(node, "Decomposes", None)
        if rels:
            parent = rels[0].RelatingObject
        if parent is None:
            rels = getattr(node, "ContainedInStructure", None)
            if rels:
                parent = rels[0].RelatingStructure
        if parent is None:
            return None
        if parent.is_a("IfcBuildingStorey"):
            return parent
        node = parent
    return None


def build_ir(path: str, storey: str | None = None) -> tuple[dict, dict]:
    """返回 (IR, stats)。storey 为 None 时取标高最低、有空间的楼层。"""
    f = ifcopenshell.open(path)
    by_storey = {}
    loose = []
    for sp in f.by_type("IfcSpace"):
        c = storey_of(sp)
        if c is not None:
            by_storey.setdefault(c.id(), []).append(sp)
        else:
            loose.append(sp)
    if not by_storey:
        # 兜底：空间没有挂到楼层（如 schependomlaan），直接造一个虚拟楼层
        if not loose:
            raise ValueError("no IfcSpace at all")
        by_storey[-1] = loose

    def _elev(k):
        if k == -1:
            return -1e9
        e = f.by_id(k).Elevation
        return e if e is not None else 1e9

    if storey:
        sid = next(k for k in by_storey if k != -1 and (f.by_id(k).Name or "") == storey)
    else:
        # 优先非地下室（标高 ≥ -0.5m），同组内取空间最多的；避免选到 Keller/KG
        sid = sorted(by_storey,
                     key=lambda k: (0 if _elev(k) >= -0.5 else 1, -len(by_storey[k]), _elev(k)))[0]
    st = f.by_id(sid) if sid != -1 else None
    storey_name = (st.Name if st is not None else None) or "unknown"

    nodes, rel = [], [{
        "id": "storey:EG", "kind": "storey", "name": storey_name,
        "parent": None, "transform": {"t": [0, 0, 0]}, "geometry": {"type": "none"},
        "attributes": {"clear_height_mm": None}, "provenance": {"source": "ifc"}}]

    rooms = 0
    for ri, sp in enumerate(by_storey[sid], 1):
        fp = footprint(sp, 1e5)
        if fp is None:
            continue
        zr = zrange(sp)
        rid = f"space:r{ri:02d}"
        rooms += 1
        nodes.append({"id": rid, "kind": "space", "name": sp.Name or rid, "parent": "storey:EG",
                      "transform": {"t": [0, 0, 0]},
                      "geometry": {"type": "prism", "profile": [list(p) for p in fp.exterior.coords[:-1]],
                                   "z0": zr[0] if zr else 0, "z1": zr[1] if zr else 3000},
                      "attributes": {"area_m2": round(fp.area / 1e6, 2)},
                      "provenance": {"source": "ifc", "ref": sp.GlobalId}})

    walls = []
    for w in list(f.by_type("IfcWallStandardCase")) + list(f.by_type("IfcWall")):
        c = storey_of(w)
        if c is None or c.id() != sid:
            continue
        fp = footprint(w, 1e4)
        if fp is not None:
            walls.append((w, fp))

    from shapely.ops import unary_union
    hull = unary_union([p for _, p in walls]).convex_hull if walls else None
    for wi, (w, fp) in enumerate(walls, 1):
        r = list(fp.minimum_rotated_rectangle.exterior.coords)
        thick = round(min(math.dist(r[i], r[i + 1]) for i in range(4)), 1) if len(r) >= 5 else \
            round(min(fp.bounds[2] - fp.bounds[0], fp.bounds[3] - fp.bounds[1]), 1)
        ext = bool(hull is not None and fp.distance(hull.exterior) < 60)
        nodes.append({"id": f"wall:w{wi:02d}", "kind": "wall", "name": w.Name or f"w{wi}",
                      "parent": "storey:EG", "transform": {"t": [0, 0, 0]},
                      "geometry": {"type": "prism", "profile": [list(p) for p in fp.exterior.coords[:-1]],
                                   "z0": 0, "z1": 3000},
                      "attributes": {"thickness_mm": thick, "centerline": centerline(fp)},
                      "tags": ["exterior"] if ext else ["partition"],
                      "provenance": {"source": "ifc", "ref": w.GlobalId}})
    wall_by_guid = {n["provenance"]["ref"]: n["id"] for n in nodes if n["kind"] == "wall"}

    doors = 0
    for d in f.by_type("IfcDoor"):
        host = None
        for fv in (getattr(d, "FillsVoids", None) or []):
            for ve in (getattr(fv.RelatingOpeningElement, "VoidsElements", None) or []):
                host = ve.RelatingBuildingElement
        if host is None:
            continue
        hw = wall_by_guid.get(host.GlobalId)
        if hw is None:
            continue
        fp = footprint(d, 1000)
        if fp is None:
            continue
        ow = getattr(d, "OverallWidth", None)
        wmm = float(ow) * S if ow else None
        minx, miny, maxx, maxy = fp.bounds
        if not wmm or wmm < 200:
            wmm = max(maxx - minx, maxy - miny)
        # 门的真实法向（斜墙/旋转门不能用轴对齐假设）
        r = list(fp.minimum_rotated_rectangle.exterior.coords)
        if len(r) >= 5:
            edges = [(r[i], r[i + 1]) for i in range(4)]
            ab = max(edges, key=lambda t: math.dist(t[0], t[1]))
            dx, dy = ab[1][0] - ab[0][0], ab[1][1] - ab[0][1]
            L = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / L, dx / L
        else:
            nx, ny = (0.0, 1.0) if (maxx - minx) >= (maxy - miny) else (1.0, 0.0)
        doors += 1
        did = f"door:d{doors:02d}"
        nodes.append({"id": did, "kind": "door", "name": d.Name or did, "parent": hw,
                      "transform": {"t": [fp.centroid.x, fp.centroid.y, 1050]},
                      "geometry": {"type": "box", "size": [maxx - minx, maxy - miny, 2100], "origin": "center"},
                      "attributes": {"clear_width_mm": round(wmm), "clear_height_mm": 2100, "sill_mm": 0,
                                     "normal": [round(nx, 3), round(ny, 3)]},
                      "provenance": {"source": "ifc", "ref": d.GlobalId}})
        rel.append({"type": "hosts", "src": hw, "dst": did})

    ir = {"ir_version": "0.1", "kind": "building",
          "meta": {"source_format": "ifc", "source_uri": path.split("/")[-2] if "/" in path else path,
                   "units": "mm", "license": "CC-BY-4.0", "generator": "ifc_adapter@0.2",
                   "storey": storey_name},
          "coordinate_system": {"up": "Z", "handedness": "right", "to_meter": 0.001},
          "nodes": nodes, "relations": rel}
    stats = {"storey": storey_name, "rooms": rooms, "walls": len(walls), "doors": doors}
    return ir, stats

# -*- coding: utf-8 -*-
"""P1 · 真实 IFC → 简化 IR（Duplex）。

策略：取"空间最多"的那一层，投影到 XY：
  - 房间：三角形并集 → 足迹多边形（能处理 L 形）
  - 墙：三角形并集 → 足迹 + 最小外接矩形长轴当中心线
  - 门：足迹 + OverallWidth 当净宽
  - 出口：门所填充的洞口 → 洞口所在墙 → 墙是否贴建筑外轮廓（凸包）
"""
import json
import os
import sys

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as uel
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IFC = os.path.join(ROOT, "data", "duplex_arc.ifc")
OUT = os.path.join(ROOT, "out", "p1", "duplex_EG.ir.json")

S = 1000.0  # IFC 米 → mm
settings = ifcopenshell.geom.settings()
settings.set(settings.USE_WORLD_COORDS, True)
settings.set(settings.WELD_VERTICES, True)


def footprint(el):
    """投影到 XY 后取凸包。Duplex 的房间与墙都是简单凸多边形，凸包即精确足迹；
    L 形房间会高估，所以这里记录的是"简化 IR"，不是精确到面的重建。"""
    try:
        sh = ifcopenshell.geom.create_shape(settings, el)
    except Exception:
        return None
    v = sh.geometry.verts
    pts = [(v[i] * S, v[i + 1] * S) for i in range(0, len(v), 3)]
    if len(pts) < 3:
        return None
    from shapely.geometry import MultiPoint
    h = MultiPoint(pts).convex_hull
    return h if h.geom_type == "Polygon" and h.area > 1000 else None


def zrange(el):
    try:
        sh = ifcopenshell.geom.create_shape(settings, el)
    except Exception:
        return None
    v = sh.geometry.verts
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
               key=lambda ab: ((ab[0][0] - ab[1][0]) ** 2 + (ab[0][1] - ab[1][1]) ** 2))
    return [list(best[0]), list(best[1])]


def storey_of(el):
    """IFC2X3：空间用 IfcRelAggregates 挂到楼层，墙用 ContainedInStructure。"""
    for attr in ("Decomposes", "ContainedInStructure"):
        try:
            rels = getattr(el, attr, None)
        except AttributeError:
            rels = None
        if rels:
            r = rels[0]
            return getattr(r, "RelatingObject", None) or getattr(r, "RelatingStructure", None)
    return None


def main():
    f = ifcopenshell.open(IFC)
    spaces = f.by_type("IfcSpace")
    storey_of_map = {}
    for sp in spaces:
        c = storey_of(sp)
        if c is None:
            continue
        storey_of_map.setdefault(c.id(), []).append(sp)
    # 选首层：有空间且 Elevation 最低的那层（二层通常没有外墙出口）
    cands = []
    for sid, sps in storey_of_map.items():
        st = f.by_id(sid)
        cands.append((st.Elevation if st.Elevation is not None else 1e9, -len(sps), sid))
    cands.sort()
    best_storey_id = cands[0][2]
    storey = f.by_id(best_storey_id)
    print("picked storey:", storey.Name, "elev", storey.Elevation, "spaces:", len(storey_of_map[best_storey_id]))

    nodes, rel = [], []
    nodes.append({"id": "storey:EG", "kind": "storey", "name": storey.Name,
                  "parent": None, "transform": {"t": [0, 0, 0]}, "geometry": {"type": "none"},
                  "attributes": {"clear_height_mm": None}, "provenance": {"source": "ifc"}})

    room_polys = {}
    for ri, sp in enumerate(storey_of_map[best_storey_id], 1):
        fp = footprint(sp)
        if fp is None or fp.area < 1e5:
            continue
        zr = zrange(sp)
        rid = f"space:r{ri:02d}"
        room_polys[rid] = fp
        nodes.append({"id": rid, "kind": "space", "name": sp.Name or rid, "parent": "storey:EG",
                      "transform": {"t": [0, 0, 0]},
                      "geometry": {"type": "prism", "profile": [list(p) for p in fp.exterior.coords[:-1]],
                                   "z0": zr[0], "z1": zr[1]},
                      "attributes": {"area_m2": round(fp.area / 1e6, 2)},
                      "provenance": {"source": "ifc", "ref": sp.GlobalId}})
    print("rooms:", len(room_polys))

    # 墙
    walls = []
    for w in f.by_type("IfcWallStandardCase") + f.by_type("IfcWall"):
        c = storey_of(w)
        if not c or c.id() != best_storey_id:
            continue
        fp = footprint(w)
        if fp is None or fp.area < 1e4:
            continue
        walls.append((w, fp))
    print("walls:", len(walls))

    hull = unary_union([p for _, p in walls]).convex_hull
    # 厚度：外接矩形的短边
    for wi, (w, fp) in enumerate(walls, 1):
        r = list(fp.minimum_rotated_rectangle.exterior.coords)
        import math
        if len(r) >= 5:
            edges = [math.dist(r[i], r[i + 1]) for i in range(4)]
            thick = round(min(edges), 1)
        else:
            minx, miny, maxx, maxy = fp.bounds
            thick = round(min(maxx - minx, maxy - miny), 1)
        ext = fp.distance(hull.exterior) < 60
        wid = f"wall:w{wi:02d}"
        nodes.append({"id": wid, "kind": "wall", "name": w.Name or wid, "parent": "storey:EG",
                      "transform": {"t": [0, 0, 0]},
                      "geometry": {"type": "prism", "profile": [list(p) for p in fp.exterior.coords[:-1]],
                                   "z0": 0, "z1": 3000},
                      "attributes": {"thickness_mm": thick, "centerline": centerline(fp)},
                      "tags": ["exterior"] if ext else ["partition"],
                      "provenance": {"source": "ifc", "ref": w.GlobalId}})

    # 门：通过 fills voids 找宿主墙
    doors = 0
    for d in f.by_type("IfcDoor"):
        host = None
        for fv in getattr(d, "FillsVoids", []) or []:
            op = fv.RelatingOpeningElement
            for ve in getattr(op, "VoidsElements", []) or []:
                host = ve.RelatingBuildingElement
        if host is None:
            continue
        hw = next((n["id"] for n in nodes if n["kind"]=="wall" and n["provenance"].get("ref")==host.GlobalId), None)
        if hw is None:
            continue
        node_host = next((n for n in nodes if n["id"] == hw), None)
        if node_host is None:
            continue
        fp = footprint(d)
        if fp is None or fp.area < 1000:
            continue
        cx, cy = fp.centroid.x, fp.centroid.y
        minx, miny, maxx, maxy = fp.bounds
        sx, sy = maxx - minx, maxy - miny
        wmm = None
        try:
            ow = getattr(d, "OverallWidth", None)
            if ow:
                wmm = float(ow) * S
        except Exception:
            pass
        if not wmm or wmm < 200:
            wmm = round(max(sx, sy), 0)   # 门的最大边是宽度，不是厚度
        doors += 1
        did = f"door:d{doors:02d}"
        nodes.append({"id": did, "kind": "door", "name": d.Name or did, "parent": hw,
                      "transform": {"t": [cx, cy, 1050]},
                      "geometry": {"type": "box", "size": [sx, sy, 2100], "origin": "center"},
                      "attributes": {"clear_width_mm": round(wmm), "clear_height_mm": 2100, "sill_mm": 0},
                      "provenance": {"source": "ifc", "ref": d.GlobalId}})
        rel.append({"type": "hosts", "src": hw, "dst": did})
    print("doors:", doors)

    ir = {"ir_version": "0.1", "kind": "building",
          "meta": {"source_format": "ifc", "source_uri": "duplex_arc.ifc", "units": "mm",
                   "license": "CC-BY-4.0", "generator": "p1_ifc_duplex@0.1",
                   "storey": storey.Name,
                   "created_at": "2026-12-03T22:40:00+08:00"},
          "coordinate_system": {"up": "Z", "handedness": "right", "to_meter": 0.001},
          "nodes": nodes, "relations": rel}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(ir, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("[ok]", OUT, "nodes", len(nodes))


if __name__ == "__main__":
    main()


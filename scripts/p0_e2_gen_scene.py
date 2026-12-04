# -*- coding: utf-8 -*-
"""P0 / E2 · 合成场景生成器 v0.3（6 种拓扑）。

用法：
    python scripts/p0_e2_gen_scene.py --variant 3 --out out/e2v3

变体：
 1 rect4 A   12×9   墙240/120  门900×3   窗1200×3
 2 rect4 B   14×8   墙300/150  门1000/850/900  窗1500/900/1350   （盲测）
 3 L 形      12×6+6×4  墙240/120
 4 走廊      16×8   三房+走廊+三房
 5 3×2 网格  15×9   六房
 6 厚墙      10×7   墙350/175  门1200  窗1800
"""
import argparse
import json
import os

from shapely.geometry import LineString, Polygon

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Scene:
    def __init__(self, H, license="CC0-1.0"):
        self.H = H
        self.nodes, self.rel = [], []

    def container(self):
        for nid, kind, name, parent in [
            ("site:S", "site", "Synthetic site", None),
            ("building:B", "building", "Test block", "site:S"),
            ("storey:1F", "storey", "Ground floor", "building:B"),
        ]:
            self.nodes.append({"id": nid, "kind": kind, "name": name, "parent": parent,
                               "transform": {"t": [0, 0, 0]}, "geometry": {"type": "none"},
                               "provenance": {"source": "synthetic"}})

    def wall(self, wid, p0, p1, t, ext=False):
        body = LineString([p0, p1]).buffer(t / 2, cap_style=2)
        prof = [[round(x, 2), round(y, 2)] for x, y in list(body.exterior.coords)[:-1]]
        self.nodes.append({
            "id": wid, "kind": "wall", "name": wid, "parent": "storey:1F",
            "transform": {"t": [0, 0, 0]},
            "geometry": {"type": "prism", "profile": prof, "z0": 0, "z1": self.H},
            "attributes": {"thickness_mm": t, "height_mm": self.H,
                           "material": "concrete" if ext else "brick",
                           "load_bearing": ext, "centerline": [list(p0), list(p1)]},
            "tags": ["exterior"] if ext else ["partition"],
            "provenance": {"source": "synthetic", "rule": "p0_gen", "confidence": 1.0},
        })

    def opening(self, oid, kind, host, p0, p1, t, at, width, height, sill):
        (x0, y0), (x1, y1) = p0, p1
        L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        cx, cy = x0 + ux * at, y0 + uy * at
        # horiz = 墙沿 X 方向；洞口宽沿墙方向，厚度沿法向
        horiz = abs(ux) > 0.5
        sx, sy = (width, t + 40) if horiz else (t + 40, width)
        self.nodes.append({
            "id": oid, "kind": kind, "name": oid, "parent": host,
            "transform": {"t": [cx, cy, sill + height / 2]},
            "geometry": {"type": "box", "size": [sx, sy, height], "origin": "center"},
            "attributes": {"clear_width_mm": width, "clear_height_mm": height, "sill_mm": sill},
            "provenance": {"source": "synthetic"},
        })
        self.rel.append({"type": "hosts", "src": host, "dst": oid})

    def space(self, sid, name, ring):
        poly = Polygon(ring)
        self.nodes.append({
            "id": sid, "kind": "space", "name": name, "parent": "storey:1F",
            "transform": {"t": [0, 0, 0]},
            "geometry": {"type": "prism", "profile": [list(p) for p in poly.exterior.coords[:-1]],
                         "z0": 0, "z1": self.H},
            "attributes": {"area_m2": round(poly.area / 1e6, 2)},
            "provenance": {"source": "synthetic"},
        })

    def to_ir(self):
        return {"ir_version": "0.1", "kind": "building",
                "meta": {"source_format": "synthetic", "source_uri": "p0_e2_gen_scene",
                         "units": "mm", "license": "CC0-1.0",
                         "generator": "p0_e2_gen_scene@0.3",
                         "created_at": "2026-12-03T22:00:00+08:00"},
                "coordinate_system": {"up": "Z", "handedness": "right", "to_meter": 0.001},
                "nodes": self.nodes, "relations": self.rel}


def ring(x0, y0, x1, y1, t):
    """矩形房间的内表面环（内缩 t）。"""
    return [(x0 + t, y0 + t), (x1 - t, y0 + t), (x1 - t, y1 - t), (x0 + t, y1 - t)]


# ---------------- 变体 ----------------
def v_rect4(W, D, sx, sy, EXT, INT, H, doors, windows):
    s = Scene(H)
    s.container()
    s.wall("wall:S", (0, EXT / 2), (W, EXT / 2), EXT, True)
    s.wall("wall:N", (0, D - EXT / 2), (W, D - EXT / 2), EXT, True)
    s.wall("wall:W", (EXT / 2, EXT), (EXT / 2, D - EXT), EXT, True)
    s.wall("wall:E", (W - EXT / 2, EXT), (W - EXT / 2, D - EXT), EXT, True)
    s.wall("wall:V", (sx, EXT), (sx, D - EXT), INT)
    s.wall("wall:H", (EXT, sy), (W - EXT, sy), INT)
    s.space("space:R1", "Living", ring(0, 0, sx, sy, 60))
    s.space("space:R2", "Kitchen", ring(sx, 0, W, sy, 60))
    s.space("space:R3", "Bedroom", ring(0, sy, sx, D, 60))
    s.space("space:R4", "Study", ring(sx, sy, W, D, 60))
    for i, (w, orient, coord) in enumerate(doors, 1):
        if orient == "V":
            s.opening(f"door:D{i}", "door", "wall:V", (sx, EXT), (sx, D - EXT), INT, coord - EXT, w, 2100, 0)
        else:
            s.opening(f"door:D{i}", "door", "wall:H", (EXT, sy), (W - EXT, sy), INT, coord - EXT, w, 2100, 0)
    # 外墙出口（疏散距离需要）
    s.opening("door:EXIT1", "door", "wall:S", (0, EXT / 2), (W, EXT / 2), EXT, W - 1500, 1200, 2100, 0)
    for i, (w, orient, coord) in enumerate(windows, 1):
        if orient == "S":
            s.opening(f"window:WIN{i}", "window", "wall:S", (0, EXT / 2), (W, EXT / 2), EXT, coord, w, 1500, 900)
        elif orient == "N":
            s.opening(f"window:WIN{i}", "window", "wall:N", (0, D - EXT / 2), (W, D - EXT / 2), EXT, coord, w, 1500, 900)
        else:
            s.opening(f"window:WIN{i}", "window", "wall:E", (W - EXT / 2, EXT), (W - EXT / 2, D - EXT),
                      EXT, coord - EXT, w, 1500, 900)
    return s


def v_lshape():
    s = Scene(3000)
    s.container()
    EXT, INT = 240, 120
    ring_pts = [(0, 0), (12000, 0), (12000, 6000), (6000, 6000), (6000, 10000), (0, 10000), (0, 0)]
    for i in range(len(ring_pts) - 1):
        p0, p1 = ring_pts[i], ring_pts[i + 1]
        # 中心线沿内法向内缩 EXT/2 太复杂，这里直接用边线当中线（厚墙会略微外扩，不影响 E2 指标）
        s.wall(f"wall:O{i}", p0, p1, EXT, True)
    s.wall("wall:V", (6000, 0), (6000, 6000), INT)
    s.wall("wall:H", (0, 6000), (6000, 6000), INT)
    s.space("space:R1", "Living", [(240, 240), (5940, 240), (5940, 5940), (240, 5940)])
    s.space("space:R2", "Kitchen", [(6060, 240), (11760, 240), (11760, 5940), (6060, 5940)])
    s.space("space:R3", "Bedroom", [(240, 6060), (5940, 6060), (5940, 9760), (240, 9760)])
    s.opening("door:D1", "door", "wall:V", (6000, 0), (6000, 6000), INT, 3000, 800, 2100, 0)
    s.opening("door:D2", "door", "wall:H", (0, 6000), (6000, 6000), INT, 3000, 1000, 2100, 0)
    s.opening("door:EXIT1", "door", "wall:O0", (0, 0), (12000, 0), EXT, 4800, 1200, 2100, 0)
    s.opening("window:WIN1", "window", "wall:O0", (0, 0), (12000, 0), EXT, 2000, 1200, 1500, 900)
    s.opening("window:WIN2", "window", "wall:O1", (12000, 0), (12000, 6000), EXT, 3000, 1200, 1500, 900)
    s.opening("window:WIN3", "window", "wall:O4", (6000, 10000), (0, 10000), EXT, 3000, 1200, 1500, 900)
    return s


def v_corridor():
    s = Scene(3200)
    s.container()
    EXT, INT = 240, 150
    W, D = 16000, 8000
    s.wall("wall:S", (0, EXT / 2), (W, EXT / 2), EXT, True)
    s.wall("wall:N", (0, D - EXT / 2), (W, D - EXT / 2), EXT, True)
    s.wall("wall:W", (EXT / 2, EXT), (EXT / 2, D - EXT), EXT, True)
    s.wall("wall:E", (W - EXT / 2, EXT), (W - EXT / 2, D - EXT), EXT, True)
    s.wall("wall:CA", (2000, 3400), (W - EXT, 3400), INT)
    s.wall("wall:CB", (2000, 4600), (W - EXT, 4600), INT)
    s.wall("wall:CW", (2000, 3400), (2000, 4600), INT)
    for x in (7000, 11000):
        s.wall(f"wall:VB{x}", (x, 240), (x, 3400), INT)
        s.wall(f"wall:VT{x}", (x, 4600), (x, 7760), INT)
    # 房间内表面（离墙中心线 t/2）
    names = [("R1", 240, 240, 6925, 3325), ("R2", 7075, 240, 10925, 3325), ("R3", 11075, 240, 15760, 3325),
             ("R4", 240, 4675, 6925, 7760), ("R5", 7075, 4675, 10925, 7760), ("R6", 11075, 4675, 15760, 7760)]
    for nm, x0, y0, x1, y1 in names:
        s.space(f"space:{nm}", nm, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    s.space("space:C", "Corridor", [(2075, 3475), (15760, 3475), (15760, 4525), (2075, 4525)])
    for i, (x, w) in enumerate(((4000, 800), (9000, 1050), (12500, 950)), 1):
        s.opening(f"door:DS{i}", "door", "wall:CA", (2000, 3400), (W - EXT, 3400), INT, x - 2000, w, 2100, 0)
        s.opening(f"door:DN{i}", "door", "wall:CB", (2000, 4600), (W - EXT, 4600), INT, x - 2000, w + 100, 2100, 0)
    s.opening("door:EXIT1", "door", "wall:E", (W - EXT / 2, EXT), (W - EXT / 2, D - EXT), EXT, 4000 - EXT, 1200, 2100, 0)
    s.opening("window:WIN1", "window", "wall:S", (0, EXT / 2), (W, EXT / 2), EXT, 3500, 1400, 1500, 900)
    s.opening("window:WIN2", "window", "wall:S", (0, EXT / 2), (W, EXT / 2), EXT, 12000, 1400, 1500, 900)
    s.opening("window:WIN3", "window", "wall:N", (0, D - EXT / 2), (W, D - EXT / 2), EXT, 8000, 1400, 1500, 900)
    return s


def v_grid():
    s = Scene(3000)
    s.container()
    EXT, INT = 240, 120
    W, D = 15000, 9000
    s.wall("wall:S", (0, EXT / 2), (W, EXT / 2), EXT, True)
    s.wall("wall:N", (0, D - EXT / 2), (W, D - EXT / 2), EXT, True)
    s.wall("wall:W", (EXT / 2, EXT), (EXT / 2, D - EXT), EXT, True)
    s.wall("wall:E", (W - EXT / 2, EXT), (W - EXT / 2, D - EXT), EXT, True)
    for i, x in enumerate((5000, 10000)):
        s.wall(f"wall:V{i}", (x, EXT), (x, D - EXT), INT)
    s.wall("wall:H", (EXT, 4500), (W - EXT, 4500), INT)
    for r in range(2):
        for c in range(3):
            x0, x1 = c * 5000, (c + 1) * 5000
            y0, y1 = r * 4500, (r + 1) * 4500
            s.space(f"space:R{r}{c}", f"R{r}{c}", ring(x0, y0, x1, y1, 60))
    s.opening("door:D1", "door", "wall:V0", (5000, EXT), (5000, D - EXT), INT, 2000, 850, 2100, 0)
    s.opening("door:D2", "door", "wall:V1", (10000, EXT), (10000, D - EXT), INT, 6500, 1000, 2100, 0)
    s.opening("door:D3", "door", "wall:H", (EXT, 4500), (W - EXT, 4500), INT, 3000, 950, 2100, 0)
    s.opening("door:D4", "door", "wall:V1", (10000, EXT), (10000, D - EXT), INT, 2000, 900, 2100, 0)
    s.opening("door:D5", "door", "wall:H", (EXT, 4500), (W - EXT, 4500), INT, 12500 - EXT, 900, 2100, 0)
    s.opening("door:EXIT1", "door", "wall:S", (0, EXT / 2), (W, EXT / 2), EXT, W - 1500, 1200, 2100, 0)
    s.opening("window:WIN1", "window", "wall:S", (0, EXT / 2), (W, EXT / 2), EXT, 2500, 1200, 1500, 900)
    s.opening("window:WIN2", "window", "wall:N", (0, D - EXT / 2), (W, D - EXT / 2), EXT, 11000, 1200, 1500, 900)
    s.opening("window:WIN3", "window", "wall:E", (W - EXT / 2, EXT), (W - EXT / 2, D - EXT), EXT, 3000, 1200, 1500, 900)
    return s


def v_thick():
    return v_rect4(10000, 7000, 5000, 3500, 350, 175, 3400,
                   [(1200, "V", 2000), (1200, "H", 2000), (1200, "V", 5200)],
                   [(1800, "S", 2000), (1800, "N", 7000)])


VARIANTS = {
    1: lambda: v_rect4(12000, 9000, 6000, 4500, 240, 120, 3000,
                       [(850, "V", 2000), (950, "H", 2000), (1050, "H", 9000)],
                       [(1100, "S", 2100), (1300, "E", 2100), (1200, "N", 8100)]),
    2: lambda: v_rect4(14000, 8000, 5000, 3600, 300, 150, 2800,
                       [(1000, "V", 1800), (850, "H", 1500), (900, "H", 9800)],
                       [(1500, "S", 2600), (900, "E", 1600), (1350, "N", 11200)]),
    3: v_lshape,
    4: v_corridor,
    5: v_grid,
    6: v_thick,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", type=int, default=1)
    ap.add_argument("--out", default="out/e2")
    a = ap.parse_args()
    outdir = os.path.join(ROOT, a.out)
    os.makedirs(outdir, exist_ok=True)
    ir = VARIANTS[a.variant]().to_ir()
    path = os.path.join(outdir, "scene.ir.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(ir, f, ensure_ascii=False, indent=2)
    nw = sum(1 for n in ir["nodes"] if n["kind"] == "wall")
    no = sum(1 for n in ir["nodes"] if n["kind"] in ("door", "window"))
    ns = sum(1 for n in ir["nodes"] if n["kind"] == "space")
    print(f"[ok] {path}  walls={nw} openings={no} spaces={ns}")


if __name__ == "__main__":
    main()

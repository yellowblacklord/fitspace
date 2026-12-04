# -*- coding: utf-8 -*-
"""P0 / E2 · 第一步：Semantic IR → 建筑平面图（剖切 + 门窗 + 标注）。

这是"图纸可以是输出"的最小验证：
  如果一份 IR 画不出符合制图习惯的平面图，说明 IR 不够用，要改 schema 而不是改下游。

输出：
  out/plan/plan.svg    矢量（mm 坐标系，可直接进 CAD）
  out/plan/plan.png    位图（模拟"别人给的图纸"，后续 E2 的输入）
  out/plan/section.json 剖切派生几何（供后续回比与验证器复用）
"""
import json
import math
import os
import sys

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IR_PATH = os.path.join(ROOT, "spec", "semantic_ir.example.json")
OUT = os.path.join(ROOT, "out", "plan")
os.makedirs(OUT, exist_ok=True)

CUT_Z = 1200.0  # 剖切高度（mm），常规 1.2m

KIND_FILL = {"wall": (60, 60, 60), "slab": (200, 200, 200)}
KIND_EDGE = {"wall": (0, 0, 0), "slab": (120, 120, 120)}


def load_ir(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def node_xy_polygon(node):
    """把节点投影到 XY；只处理本示例用到的 prism / box。"""
    g = node["geometry"]
    t = node.get("transform", {})
    dx, dy = (t.get("t") or [0, 0, 0])[:2]
    if g["type"] == "prism":
        return Polygon([(x + dx, y + dy) for x, y in g["profile"]])
    if g["type"] == "box":
        sx, sy = g["size"][:2]
        return box(dx - sx / 2, dy - sy / 2, dx + sx / 2, dy + sy / 2)
    return None


def node_z_range(node, default=(0, 3000)):
    g = node["geometry"]
    tz = (node.get("transform", {}).get("t") or [0, 0, 0])[2]
    if g["type"] == "prism":
        return g["z0"] + tz, g["z1"] + tz
    if g["type"] == "box":
        h = g["size"][2]
        return tz - h / 2, tz + h / 2
    return default


def main():
    ir = load_ir(IR_PATH)
    nodes = {n["id"]: n for n in ir["nodes"]}
    relations = ir["relations"]

    # 1. 找出剖切面穿过的实体构件，并按 hosts 关系扣掉洞口
    solids = {}
    for n in ir["nodes"]:
        if n["kind"] not in ("wall", "slab"):
            continue
        z0, z1 = node_z_range(n)
        if not (z0 <= CUT_Z <= z1):
            continue
        poly = node_xy_polygon(n)
        if poly is not None and poly.area > 0:
            solids[n["id"]] = poly

    openings = {}
    for rel in relations:
        if rel["type"] != "hosts":
            continue
        host, op = rel["src"], rel["dst"]
        if host not in solids:
            continue
        opn = nodes[op]
        z0, z1 = node_z_range(opn)
        if not (z0 <= CUT_Z <= z1):
            continue  # 窗台高于剖切面时不扣
        rect = node_xy_polygon(opn)
        if rect is None:
            continue
        solids[host] = solids[host].difference(rect)
        openings[op] = {"host": host, "rect": rect, "kind": opn["kind"], "node": opn}

    # 2. 派生量（验证器将来直接复用）
    spaces = []
    for n in ir["nodes"]:
        if n["kind"] != "space":
            continue
        poly = node_xy_polygon(n)
        if poly:
            spaces.append({"id": n["id"], "name": n.get("name"), "area_m2": round(poly.area / 1e6, 3)})

    wall_lengths = {}
    for n in ir["nodes"]:
        if n["kind"] != "wall":
            continue
        cl = (n.get("attributes") or {}).get("centerline")
        if cl and len(cl) == 2:
            L = math.dist(cl[0], cl[1])
        else:
            # 兜底：最小外接矩形的长边。L 形墙会不准，所以正式数据必须给 centerline
            poly = node_xy_polygon(n)
            rect = list(poly.minimum_rotated_rectangle.exterior.coords)
            L = max(math.dist(rect[i], rect[i + 1]) for i in range(4))
        wall_lengths[n["id"]] = round(L / 1000, 3)

    section = {
        "scene": ir["meta"].get("source_uri"),
        "cut_z_mm": CUT_Z,
        "solids": {k: round(v.area / 1e6, 4) for k, v in solids.items()},
        "openings": {
            k: {
                "host": v["host"],
                "kind": v["kind"],
                "clear_width_mm": v["node"]["attributes"].get("clear_width_mm"),
                "clear_height_mm": v["node"]["attributes"].get("clear_height_mm"),
            }
            for k, v in openings.items()
        },
        "spaces": spaces,
        "wall_lengths_m": wall_lengths,
    }
    with open(os.path.join(OUT, "section.json"), "w", encoding="utf-8") as f:
        json.dump(section, f, ensure_ascii=False, indent=2)
    print(json.dumps(section, ensure_ascii=False, indent=2)[:1200])

    # 3. 画图
    bounds = unary_union(list(solids.values())).bounds
    minx, miny, maxx, maxy = bounds
    pad_mm = 900.0
    minx, miny, maxx, maxy = minx - pad_mm, miny - pad_mm, maxx + pad_mm, maxy + pad_mm

    draw_png(solids, openings, spaces, (minx, miny, maxx, maxy), pad_mm)
    write_svg(solids, openings, spaces, (minx, miny, maxx, maxy))
    print("[ok] out/plan/plan.svg + out/plan/plan.png + out/plan/section.json")
    return 0


# ---------------- PNG ----------------
def draw_png(solids, openings, spaces, bounds, pad_mm=0.0):
    from PIL import Image, ImageDraw, ImageFont

    minx, miny, maxx, maxy = bounds
    scale = 0.11  # px per mm
    W = int((maxx - minx) * scale) + 120
    H = int((maxy - miny) * scale) + 160
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    def T(x, y):
        return ((x - minx) * scale + 60, (maxy - y) * scale + 60)

    try:
        font = ImageFont.truetype("arial.ttf", 15)
        font_s = ImageFont.truetype("arial.ttf", 12)
        font_t = ImageFont.truetype("arialbd.ttf", 18)
    except OSError:
        font = font_s = font_t = ImageFont.load_default()

    # 墙体
    geoms = solids.values()
    for g in geoms:
        polys = getattr(g, "geoms", [g])
        for p in polys:
            if p.geom_type != "Polygon" or p.is_empty:
                continue
            pts = [T(x, y) for x, y in p.exterior.coords]
            d.polygon(pts, fill=KIND_FILL["wall"], outline=KIND_EDGE["wall"])
            d.line(pts + [pts[0]], fill=KIND_EDGE["wall"], width=2)

    # 窗：在洞口画三线
    for op in openings.values():
        if op["kind"] != "window":
            continue
        r = op["rect"].bounds
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        w = max(r[2] - r[0], r[3] - r[1])
        if (r[2] - r[0]) >= (r[3] - r[1]):  # 横向洞
            for k in (-0.33, 0, 0.33):
                d.line([T(r[0], cy + k * 200), T(r[2], cy + k * 200)], fill=(30, 30, 30), width=2)
        else:
            for k in (-0.33, 0, 0.33):
                d.line([T(cx + k * 200, r[1]), T(cx + k * 200, r[3])], fill=(30, 30, 30), width=2)

    # 门：洞口留白 + 门扇 + 90° 开启弧
    for op in openings.values():
        if op["kind"] != "door":
            continue
        r = op["rect"]
        b = r.bounds
        wmm = op["node"]["attributes"].get("clear_width_mm", 900)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        vertical_wall = (b[3] - b[1]) > (b[2] - b[0])
        if vertical_wall:
            hinge = (cx, b[1])
            leaf_end = (cx + wmm, b[1])
            angles = [90 - i * 4.5 for i in range(21)]
            arc = [(hinge[0] + wmm * math.cos(math.radians(a)),
                    hinge[1] + wmm * math.sin(math.radians(a))) for a in angles]
        else:
            hinge = (b[0], cy)
            leaf_end = (b[0], cy + wmm)
            angles = [0 + i * 4.5 for i in range(21)]
            arc = [(hinge[0] + wmm * math.cos(math.radians(a)),
                    hinge[1] + wmm * math.sin(math.radians(a))) for a in angles]
        d.line([T(*hinge), T(*leaf_end)], fill=(20, 20, 20), width=3)
        d.line([T(*p) for p in arc], fill=(90, 90, 90), width=1)

    # 房间名
    for sp in spaces:
        poly = node_xy_polygon(next(n for n in SRC_NODES if n["id"] == sp["id"]))
        c = poly.centroid
        txt = f'{sp["name"]}  {sp["area_m2"]} m2'
        tw = d.textlength(txt, font=font)
        d.text((T(c.x, c.y)[0] - tw / 2, T(c.x, c.y)[1] - 8), txt, fill=(20, 20, 20), font=font)

    # 尺寸线（总宽 / 总高）
    x0, y0 = T(minx + pad_mm, miny + pad_mm)
    x1, y1 = T(maxx - pad_mm, maxy - pad_mm)
    d.line([(x0, y1 - 46), (x1, y1 - 46)], fill=(60, 60, 60), width=1)
    d.line([(x0, y1 - 54), (x0, y1 - 38)], fill=(60, 60, 60), width=1)
    d.line([(x1, y1 - 54), (x1, y1 - 38)], fill=(60, 60, 60), width=1)
    w_txt = f"{int(maxx - minx - 2 * pad_mm)} mm"
    d.text(((x0 + x1) / 2 - 28, y1 - 72), w_txt, fill=(40, 40, 40), font=font_s)
    d.line([(x0 - 40, y0), (x0 - 40, y1)], fill=(60, 60, 60), width=1)
    d.line([(x0 - 48, y0), (x0 - 32, y0)], fill=(60, 60, 60), width=1)
    d.line([(x0 - 48, y1), (x0 - 32, y1)], fill=(60, 60, 60), width=1)
    h_txt = f"{int(maxy - miny - 2 * pad_mm)} mm"
    d.text((x0 - 95, (y0 + y1) / 2), h_txt, fill=(40, 40, 40), font=font_s)

    # 图签
    d.text((60, 20), "FITS_0P1 · GROUND FLOOR · SCALE 1:100 · CUT @ +1200", fill=(0, 0, 0), font=font_t)

    img.save(os.path.join(OUT, "plan.png"))
    print("[png]", W, "x", H, "->", os.path.join(OUT, "plan.png"))


# ---------------- SVG ----------------
def write_svg(solids, openings, spaces, bounds):
    minx, miny, maxx, maxy = bounds
    W, H = maxx - minx, maxy - miny
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.1f} {H:.1f}" '
        f'width="{W/3.78:.0f}" height="{H/3.78:.0f}">',
        '<g transform="translate(0,%.1f) scale(1,-1)">' % H,
        '<rect x="0" y="0" width="%.1f" height="%.1f" fill="#fff"/>' % (W, H),
    ]
    for g in solids.values():
        for p in getattr(g, "geoms", [g]):
            if p.geom_type != "Polygon" or p.is_empty:
                continue
            pts = " ".join(f"{x - minx:.2f},{y - miny:.2f}" for x, y in p.exterior.coords)
            parts.append(f'<polygon points="{pts}" fill="#3c3c3c" stroke="#000" stroke-width="8"/>')
    for op in openings.values():
        b = op["rect"].bounds
        if op["kind"] == "window":
            cy = (b[1] + b[3]) / 2
            for k in (-100, 0, 100):
                parts.append(
                    f'<line x1="{b[0]-minx:.1f}" y1="{cy-miny+k:.1f}" x2="{b[2]-minx:.1f}" '
                    f'y2="{cy-miny+k:.1f}" stroke="#222" stroke-width="8"/>')
        else:
            w = op["node"]["attributes"].get("clear_width_mm", 900)
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            parts.append(
                f'<path d="M {cx-minx:.1f} {b[1]-miny:.1f} A {w:.1f} {w:.1f} 0 0 0 '
                f'{cx-minx+w:.1f} {b[1]-miny:.1f}" fill="none" stroke="#888" stroke-width="4"/>')
            parts.append(
                f'<line x1="{cx-minx:.1f}" y1="{b[1]-miny:.1f}" x2="{cx-minx+w:.1f}" '
                f'y2="{b[1]-miny:.1f}" stroke="#111" stroke-width="10"/>')
    parts.append("</g>")
    for sp in spaces:
        parts.append(f'<text x="10" y="{20}" font-size="120">{sp["name"]} {sp["area_m2"]} m2</text>')
    parts.append("</svg>")
    with open(os.path.join(OUT, "plan.svg"), "w", encoding="utf-8") as f:
        f.write("\n".join(parts))


SRC_NODES = []

if __name__ == "__main__":
    SRC_NODES = load_ir(IR_PATH)["nodes"]
    sys.exit(main())

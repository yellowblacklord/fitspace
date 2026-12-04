# -*- coding: utf-8 -*-
"""P0 / E2 · 把 IR 画成"别人给的图纸"：A4 横 / 1:100 / 300 DPI。

与 p0_e2_plan.py 的区别：那个是"我们能画出来"，这个是"画得像真实图纸"——
带图框、轴网、尺寸链、图签、墙体填充与斜线，供恢复算法去啃。

输出：out/e2/drawing.png（300 DPI）
"""
import json
import math
import os

from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Polygon

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IR = os.path.join(ROOT, "out", "e2", "scene.ir.json")
OUT = os.path.join(ROOT, "out", "e2")

DPI = 300
MM2PX = DPI / 25.4          # 1 图纸毫米 = 11.811 px
SCALE = 1 / 100.0           # 1:100
S = MM2PX * SCALE           # 1 实际毫米 = 0.1181 px
PAPER = (int(297 * MM2PX), int(210 * MM2PX))   # A4 横

X0, Y0 = 520, 1500          # 世界 (0,0) 的像素位置（Y 轴向上）


def T(x, y):
    return (X0 + x * S, Y0 - y * S)


def font(mm, bold=False):
    px = max(10, int(mm * MM2PX))
    for name in (("arialbd.ttf" if bold else "arial.ttf"), "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            continue
    return ImageFont.load_default()


F_LABEL = font(3.2)
F_SMALL = font(2.4)
F_TITLE = font(5.0, bold=True)
F_DIM = font(2.3)


def dashed(d, p0, p1, dash=26, gap=14, fill=(150, 150, 150), width=2):
    x0, y0 = p0
    x1, y1 = p1
    L = math.hypot(x1 - x0, y1 - y0)
    if L == 0:
        return
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    t = 0
    while t < L:
        a = (x0 + ux * t, y0 + uy * t)
        b = (x0 + ux * min(t + dash, L), y0 + uy * min(t + dash, L))
        d.line([a, b], fill=fill, width=width)
        t += dash + gap


def dim_chain(d, pts_world, offset_px, horizontal=True, label_fmt="{}"):
    """尺寸链：pts_world 是沿墙的一系列点，offset_px 是偏移像素（正=向下/向右）。"""
    if horizontal:
        pxs = [T(x, 0)[0] for x, _ in pts_world]
        base_y = T(0, pts_world[0][1])[1] + offset_px
        d.line([(min(pxs), base_y), (max(pxs), base_y)], fill=(40, 40, 40), width=2)
        for px in pxs:
            d.line([(px - 12, base_y + 12), (px + 12, base_y - 12)], fill=(40, 40, 40), width=3)
        for i in range(len(pxs) - 1):
            xa, xb = pxs[i], pxs[i + 1]
            if xb - xa < 40:
                continue
            txt = label_fmt.format(abs(pts_world[i + 1][0] - pts_world[i][0]))
            tw = d.textlength(txt, font=F_DIM)
            d.text(((xa + xb) / 2 - tw / 2, base_y - 42), txt, fill=(30, 30, 30), font=F_DIM)
    else:
        pys = [T(0, y)[1] for _, y in pts_world]
        base_x = T(pts_world[0][0], 0)[0] - offset_px
        d.line([(base_x, min(pys)), (base_x, max(pys))], fill=(40, 40, 40), width=2)
        for py in pys:
            d.line([(base_x - 12, py + 12), (base_x + 12, py - 12)], fill=(40, 40, 40), width=3)
        for i in range(len(pys) - 1):
            ya, yb = pys[i], pys[i + 1]
            if abs(yb - ya) < 40:
                continue
            txt = label_fmt.format(abs(pts_world[i + 1][1] - pts_world[i][1]))
            tw = d.textlength(txt, font=F_DIM)
            d.text((base_x - tw / 2, (ya + yb) / 2 - 14), txt, fill=(30, 30, 30), font=F_DIM)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="out/e2")
    args = ap.parse_args()
    outdir = os.path.join(ROOT, args.dir)
    ir = json.load(open(os.path.join(outdir, "scene.ir.json"), encoding="utf-8"))
    nodes = {n["id"]: n for n in ir["nodes"]}

    def cl_of(wid):
        n = nodes.get(wid)
        return n["attributes"]["centerline"] if n and n.get("attributes", {}).get("centerline") else None

    # 外包尺寸取墙轮廓（不是中心线），否则总尺寸会少一个墙厚
    prof = [pt for n in ir["nodes"] if n["kind"] == "wall"
            for pt in n.get("geometry", {}).get("profile", [])]
    WW = max(p[0] for p in prof) if prof else 12000
    DD = max(p[1] for p in prof) if prof else 9000
    split_x = (cl_of("wall:V") or [[WW / 2, 0]])[0][0] if cl_of("wall:V") else WW / 2
    split_y = (cl_of("wall:H") or [[0, DD / 2]])[0][1] if cl_of("wall:H") else DD / 2

    img = Image.new("RGB", PAPER, "white")
    d = ImageDraw.Draw(img)

    # ---------- 图框 ----------
    m = int(10 * MM2PX)
    d.rectangle([m, m, PAPER[0] - m, PAPER[1] - m], outline=(0, 0, 0), width=4)

    # ---------- 轴网 ----------
    for x in (0, split_x, WW):
        p0, p1 = T(x, -1400), T(x, DD + 1400)
        dashed(d, p0, p1)
        c = T(x, DD + 1700)
        r = int(4 * MM2PX)
        d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], outline=(0, 0, 0), width=2)
        lab = {0: "1", split_x: "2", WW: "3"}.get(x, "")
        tw = d.textlength(lab, font=F_LABEL)
        d.text((c[0] - tw / 2, c[1] - 24), lab, fill=(0, 0, 0), font=F_LABEL)
    for y in (0, split_y, DD):
        p0, p1 = T(-1400, y), T(WW + 1400, y)
        dashed(d, p0, p1)
        c = T(WW + 1700, y)
        r = int(4 * MM2PX)
        d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], outline=(0, 0, 0), width=2)
        lab = {0: "A", split_y: "B", DD: "C"}.get(y, "")
        tw = d.textlength(lab, font=F_LABEL)
        d.text((c[0] - tw / 2, c[1] - 24), lab, fill=(0, 0, 0), font=F_LABEL)

    # ---------- 墙体（先扣洞，与出图逻辑一致） ----------
    walls = {}
    for n in ir["nodes"]:
        if n["kind"] != "wall":
            continue
        walls[n["id"]] = Polygon(n["geometry"]["profile"])

    openings = []
    for rel in ir["relations"]:
        if rel["type"] != "hosts":
            continue
        op = nodes[rel["dst"]]
        g = op["geometry"]
        cx, cy = op["transform"]["t"][:2]
        ow, oh = g["size"][:2]
        rect = Polygon([(cx - ow / 2, cy - oh / 2), (cx + ow / 2, cy - oh / 2),
                        (cx + ow / 2, cy + oh / 2), (cx - ow / 2, cy + oh / 2)])
        walls[rel["src"]] = walls[rel["src"]].difference(rect)
        openings.append((op, rect))

    # 填充 + 斜线
    for wid, geom in walls.items():
        for poly in getattr(geom, "geoms", [geom]):
            if poly.geom_type != "Polygon" or poly.is_empty:
                continue
            pts = [T(x, y) for x, y in poly.exterior.coords]
            d.polygon(pts, fill=(70, 70, 70), outline=(0, 0, 0))
            d.line(pts + [pts[0]], fill=(0, 0, 0), width=3)
            # 45° 斜线
            minx, miny, maxx, maxy = poly.bounds
            step = 260
            x = minx - (maxy - miny)
            while x < maxx:
                ln = LineString([(x, miny), (x + (maxy - miny), maxy)])
                inter = ln.intersection(poly)
                if not inter.is_empty:
                    for seg in getattr(inter, "geoms", [inter]):
                        if seg.geom_type != "LineString":
                            continue
                        (ax, ay), (bx, by) = seg.coords[0], seg.coords[-1]
                        d.line([T(ax, ay), T(bx, by)], fill=(115, 115, 115), width=1)
                x += step

    # ---------- 门窗 ----------
    for op, rect in openings:
        b = rect.bounds
        if op["kind"] == "window":
            if (b[2] - b[0]) > (b[3] - b[1]):
                cy = (b[1] + b[3]) / 2
                for k in (-0.30, 0, 0.30):
                    y = cy + k * (b[3] - b[1])
                    d.line([T(b[0], y), T(b[2], y)], fill=(0, 0, 0), width=2)
            else:
                cx = (b[0] + b[2]) / 2
                for k in (-0.30, 0, 0.30):
                    x = cx + k * (b[2] - b[0])
                    d.line([T(x, b[1]), T(x, b[3])], fill=(0, 0, 0), width=2)
        else:
            # 门扇 + 90° 弧（细线，供恢复算法识别为"门窗"而非墙）
            wmm = op["attributes"]["clear_width_mm"]
            if (b[3] - b[1]) > (b[2] - b[0]):      # 竖墙上的门
                hx, hy = (b[0] + b[2]) / 2, b[1]
                leaf = (hx + wmm, hy)
                arc = [(hx + wmm * math.cos(math.radians(a)),
                        hy + wmm * math.sin(math.radians(a))) for a in range(90, -1, -5)]
            else:                                   # 横墙上的门
                hx, hy = b[0], (b[1] + b[3]) / 2
                leaf = (hx, hy + wmm)
                arc = [(hx + wmm * math.cos(math.radians(a)),
                        hy + wmm * math.sin(math.radians(a))) for a in range(0, 91, 5)]
            d.line([T(hx, hy), T(*leaf)], fill=(0, 0, 0), width=2)
            d.line([T(*p) for p in arc], fill=(0, 0, 0), width=1)

    # ---------- 尺寸链 ----------
    dim_chain(d, [(0, 0), (split_x, 0), (WW, 0)], 110, horizontal=True)
    dim_chain(d, [(0, 0), (0, split_y), (0, DD)], 110, horizontal=False)
    dim_chain(d, [(0, 0), (WW, 0)], 210, horizontal=True)
    dim_chain(d, [(0, 0), (0, DD)], 210, horizontal=False)

    # ---------- 房间标注 ----------
    for n in ir["nodes"]:
        if n["kind"] != "space":
            continue
        poly = Polygon(n["geometry"]["profile"])
        c = poly.centroid
        txt = f'{n["name"]}  {n["attributes"]["area_m2"]:.1f} m2'
        tw = d.textlength(txt, font=F_LABEL)
        px, py = T(c.x, c.y)
        d.text((px - tw / 2, py - 18), txt, fill=(20, 20, 20), font=F_LABEL)

    # ---------- 指北针 ----------
    nx, ny = PAPER[0] - 600, 380
    d.polygon([(nx, ny - 90), (nx - 42, ny + 40), (nx, ny + 12), (nx + 42, ny + 40)],
              outline=(0, 0, 0), fill=(0, 0, 0))
    tw = d.textlength("N", font=F_LABEL)
    d.text((nx - tw / 2, ny + 60), "N", fill=(0, 0, 0), font=F_LABEL)

    # ---------- 图签 ----------
    tb = [PAPER[0] - 3000, PAPER[1] - 700, PAPER[0] - m, PAPER[1] - m]
    d.rectangle(tb, outline=(0, 0, 0), width=4)
    d.line([(tb[0], tb[1] + 150), (tb[2], tb[1] + 150)], fill=(0, 0, 0), width=2)
    d.text((tb[0] + 30, tb[1] + 30), "FITS · SYNTHETIC BLOCK · GROUND FLOOR", fill=(0, 0, 0), font=F_TITLE)
    d.text((tb[0] + 30, tb[1] + 185), "SCALE 1:100    DWG P0-E2    CUT +1200    A4", fill=(0, 0, 0), font=F_SMALL)
    d.text((tb[0] + 30, tb[1] + 270), "GENERATED FROM SEMANTIC IR · NOT FOR CONSTRUCTION",
           fill=(90, 90, 90), font=F_SMALL)

    path = os.path.join(outdir, "drawing.png")
    img.save(path, dpi=(DPI, DPI))
    print("[ok]", path, img.size)

    # 真值：把 IR 的墙中心线/门窗位置落到像素，供恢复后对比
    truth = {
        "walls": [
            {"id": n["id"], "centerline": n["attributes"]["centerline"],
             "thickness_mm": n["attributes"]["thickness_mm"]}
            for n in ir["nodes"] if n["kind"] == "wall"
        ],
        "openings": [
            {"id": n["id"], "kind": n["kind"], "host": n["parent"],
             "center": n["transform"]["t"][:2],
             "clear_width_mm": n["attributes"]["clear_width_mm"]}
            for n in ir["nodes"] if n["kind"] in ("door", "window")
        ],
        "px_per_mm": S, "origin_px": [X0, Y0],
    }
    with open(os.path.join(outdir, "truth.json"), "w", encoding="utf-8") as f:
        json.dump(truth, f, ensure_ascii=False, indent=2)
    print("[ok] truth.json")


if __name__ == "__main__":
    main()

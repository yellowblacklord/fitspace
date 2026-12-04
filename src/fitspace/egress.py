# -*- coding: utf-8 -*-
"""栅格疏散距离：房间 → 最近出口的测地距离（Dijkstra，100mm）。"""
from __future__ import annotations

import heapq
import math

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Point

from .ir import Scene, door_rect, exits

RES = 50.0  # mm per cell（100mm 会让 75mm 的缝隙消失，斜向误差也偏大）


def _grid(sc: Scene, res: float = RES):
    pts = [p for poly in sc.rooms.values() for p in poly.exterior.coords]
    for w in sc.walls.values():
        pts += [tuple(p) for p in (w.get("geometry") or {}).get("profile", [])]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    pad = 500.0
    x0, y0 = min(xs) - pad, min(ys) - pad
    x1, y1 = max(xs) + pad, max(ys) + pad
    w = int(math.ceil((x1 - x0) / res))
    h = int(math.ceil((y1 - y0) / res))
    return x0, y0, x1, y1, w, h


def _to_cell(x, y, x0, y0, res):
    return int((x - x0) / res), int((y - y0) / res)


def build_free_mask(sc: Scene, res: float = RES):
    """可通行区 = 房间 − 墙体 + 门洞。

    顺序很重要：先画房间，再把墙刷成障碍，最后用门把墙打穿。
    如果只画"房间+门"，120mm 的墙在 100mm 栅格上会消失，8 邻接会直接穿墙——
    这个 bug 会让"拆掉一扇门"看起来毫无影响。
    """
    x0, y0, x1, y1, w, h = _grid(sc, res)
    img = Image.new("1", (w, h), 0)
    d = ImageDraw.Draw(img)

    def poly_pts(coords):
        return [((x - x0) / res, (y - y0) / res) for x, y in coords]

    for poly in sc.rooms.values():
        d.polygon(poly_pts(poly.exterior.coords), fill=1)
    for wall in sc.walls.values():
        prof = (wall.get("geometry") or {}).get("profile") or []
        if len(prof) >= 3:
            d.polygon(poly_pts(prof), fill=0)
    for door in sc.doors:
        d.polygon(poly_pts(door_rect(door).exterior.coords), fill=1)
    return np.array(img, dtype=bool), x0, y0, w, h


def distance_field(sc: Scene, res: float = RES):
    """多源 Dijkstra：出口门格子为源。返回 (dist_mm, mask, x0, y0, w, h)。"""
    mask, x0, y0, w, h = build_free_mask(sc, res)
    dist = np.full((h, w), np.inf)
    pq = []
    for door in exits(sc):
        rect = door_rect(door)
        minx, miny, maxx, maxy = rect.bounds
        for i in range(int((minx - x0) / res), int((maxx - x0) / res) + 1):
            for j in range(int((miny - y0) / res), int((maxy - y0) / res) + 1):
                if 0 <= i < w and 0 <= j < h and mask[j, i]:
                    dist[j, i] = 0.0
                    pq.append((0.0, i, j))
    heapq.heapify(pq)
    nbrs = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
            (-1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)),
            (1, -1, math.sqrt(2)), (1, 1, math.sqrt(2))]
    while pq:
        dcur, i, j = heapq.heappop(pq)
        if dcur > dist[j, i]:
            continue
        for dx, dy, cost in nbrs:
            ni, nj = i + dx, j + dy
            if not (0 <= ni < w and 0 <= nj < h) or not mask[nj, ni]:
                continue
            nd = dcur + cost * res
            if nd < dist[nj, ni]:
                dist[nj, ni] = nd
                heapq.heappush(pq, (nd, ni, nj))
    return dist, mask, x0, y0, w, h


def room_egress(sc: Scene, res: float = RES):
    """每个房间的"最远点"疏散距离（m）与该点坐标；不可达返回 None。"""
    dist, mask, x0, y0, w, h = distance_field(sc, res)
    out = {}
    for rid, poly in sc.rooms.items():
        img = Image.new("1", (w, h), 0)
        ImageDraw.Draw(img).polygon(
            [((x - x0) / res, (y - y0) / res) for x, y in poly.exterior.coords], fill=1)
        rm = np.array(img, dtype=bool) & mask
        vals = np.where(rm, dist, np.inf)
        if not np.isfinite(vals).any():
            out[rid] = {"egress_m": None, "from": None}
            continue
        idx = np.nanargmin(np.where(np.isfinite(vals), -vals, np.inf))
        j, i = np.unravel_index(idx, vals.shape)
        out[rid] = {"egress_m": round(float(vals[j, i]) / 1000, 3),
                    "from": [round(x0 + (i + 0.5) * res, 1), round(y0 + (j + 0.5) * res, 1)]}
    return out

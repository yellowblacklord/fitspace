# -*- coding: utf-8 -*-
"""Semantic IR 加载与基础几何访问。"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

from shapely.geometry import Point, Polygon, box


@dataclass
class Scene:
    ir: dict
    rooms: dict[str, Polygon] = field(default_factory=dict)
    doors: list[dict] = field(default_factory=list)
    walls: dict[str, dict] = field(default_factory=dict)
    storeys: list[dict] = field(default_factory=list)
    source: str = ""

    @property
    def nodes(self) -> dict[str, dict]:
        return {n["id"]: n for n in self.ir["nodes"]}


def from_ir(ir: dict, source: str = "") -> Scene:
    sc = Scene(ir=ir, source=source)
    for n in ir["nodes"]:
        if n["kind"] == "space":
            sc.rooms[n["id"]] = Polygon(n["geometry"]["profile"])
        elif n["kind"] == "door":
            sc.doors.append(n)
        elif n["kind"] == "wall":
            sc.walls[n["id"]] = n
        elif n["kind"] == "storey":
            sc.storeys.append(n)
    return sc


def load(path: str) -> Scene:
    ir = json.load(open(path, encoding="utf-8"))
    return from_ir(ir, os.path.basename(path))


def door_rect(d: dict, extend: float = 400.0) -> Polygon:
    """门的通行矩形：沿墙厚方向向两侧延伸，跨进房间。"""
    g = d["geometry"]
    cx, cy = d["transform"]["t"][:2]
    sx, sy = g["size"][:2]
    t = min(sx, sy)
    ext = t / 2 + extend
    if sx >= sy:                      # 门在横墙上
        return box(cx - sx / 2, cy - ext, cx + sx / 2, cy + ext)
    return box(cx - ext, cy - sy / 2, cx + ext, cy + sy / 2)


def is_exit(sc: Scene, d: dict) -> bool:
    """出口判定：墙被标 exterior，**或** 门的法向两侧探测点有一侧落在所有房间之外。

    第二个条件是主判据——不规则平面上"外墙贴凸包边界"会全部失效（实测 5 个模型 0 出口）。
    """
    w = sc.walls.get(d.get("parent"))
    if w and "exterior" in (w.get("tags") or []):
        return True
    try:
        sx, sy = d["geometry"]["size"][:2]
        cx, cy = d["transform"]["t"][:2]
    except (KeyError, TypeError):
        return False
    nrm = (d.get("attributes") or {}).get("normal")
    half = min(sx, sy) / 2
    if nrm:
        nx, ny = nrm[0], nrm[1]
    elif sx < sy:                    # 墙沿 Y → 法向 X
        nx, ny = 1.0, 0.0
    else:                            # 墙沿 X → 法向 Y
        nx, ny = 0.0, 1.0
    probe = half + 800.0
    for s in (1, -1):
        p = Point(cx + nx * probe * s, cy + ny * probe * s)
        if not any(poly.buffer(50).contains(p) for poly in sc.rooms.values()):
            return True
    return False


def room_doors(sc: Scene, room_id: str) -> list[dict]:
    poly = sc.rooms[room_id]
    return [d for d in sc.doors if poly.intersects(door_rect(d).buffer(2))]


def exits(sc: Scene) -> list[dict]:
    return [d for d in sc.doors if is_exit(sc, d)]


def with_door_removed(sc: Scene, door_id: str) -> Scene:
    """反事实：删掉一扇门（连同 hosts 关系）。纯内存，不落盘。"""
    ir = json.loads(json.dumps(sc.ir))
    ir["nodes"] = [n for n in ir["nodes"] if n["id"] != door_id]
    ir["relations"] = [r for r in ir["relations"] if r.get("dst") != door_id and r.get("src") != door_id]
    return from_ir(ir, sc.source + f"~-{door_id}")


def with_door_width(sc: Scene, door_id: str, new_w: float) -> Scene:
    """反事实：改一扇门的净宽（同时改几何尺寸，保证图纸与属性一致）。"""
    ir = json.loads(json.dumps(sc.ir))
    for n in ir["nodes"]:
        if n["id"] != door_id:
            continue
        old = n["attributes"].get("clear_width_mm")
        n["attributes"]["clear_width_mm"] = new_w
        g = n.get("geometry") or {}
        if g.get("type") == "box" and isinstance(g.get("size"), list):
            s = g["size"]
            # 长边是门宽，短边是墙厚
            if s[0] >= s[1]:
                s[0] = new_w + 40
            else:
                s[1] = new_w + 40
    return from_ir(ir, sc.source + f"~dw:{door_id}:{new_w}")


def with_storey_height(sc: Scene, h_mm: float) -> Scene:
    ir = json.loads(json.dumps(sc.ir))
    for n in ir["nodes"]:
        if n["kind"] == "storey":
            n.setdefault("attributes", {})["clear_height_mm"] = h_mm
    return from_ir(ir, sc.source + f"~h:{h_mm}")

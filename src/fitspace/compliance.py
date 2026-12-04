# -*- coding: utf-8 -*-
"""规则引擎：条文集 → 违例列表；以及反事实差集。"""
from __future__ import annotations

import json
from typing import Any

from .egress import room_egress
from .ir import Scene, is_exit, room_doors, with_door_removed


def load_code(path: str) -> dict:
    return json.load(open(path, encoding="utf-8"))


def in_scope(sc: Scene, rule: dict, elem: dict) -> bool:
    """规则作用域。没有 scope 视为全量；predicate=exit 只作用于出口门。"""
    scope = rule.get("scope") or {"all": True}
    if scope.get("all"):
        return True
    if scope.get("predicate") == "exit":
        return is_exit(sc, elem)
    tags_any = scope.get("tags_any")
    if tags_any:
        return bool(set(elem.get("tags") or []) & set(tags_any))
    return True


def _viol(rule: dict, elem: str, field: str, value: Any, over: Any) -> dict:
    return {
        "rule": rule["id"], "name": rule["name"], "elem": elem, "field": field,
        "value": value, "threshold": rule["value"], "unit": rule.get("unit"),
        "over": over, "source": rule.get("source", ""), "confidence": rule.get("confidence", "?"),
    }


def evaluate(sc: Scene, code: dict, egress: dict | None = None) -> list[dict]:
    """跑一遍条文集，返回违例列表（可定位、可复算）。"""
    if egress is None:
        egress = room_egress(sc)
    out = []
    for rule in code["rules"]:
        target, field, op, thr = rule["target"], rule["field"], rule["op"], rule["value"]

        if target == "door":
            for d in sc.doors:
                if not in_scope(sc, rule, d):
                    continue
                v = d["attributes"].get(field)
                if v is None:
                    continue
                if (op == ">=" and v < thr) or (op == "<=" and v > thr):
                    out.append(_viol(rule, d["id"], field, v, abs(thr - v)))

        elif target == "room":
            for rid, poly in sc.rooms.items():
                if field == "egress_m":
                    v = egress[rid]["egress_m"]
                    if v is None:
                        out.append(_viol(rule, rid, "egress_m", None, None))
                    elif v > thr:
                        out.append(_viol(rule, rid, field, v, round(v - thr, 3)))
                elif field == "area_m2":
                    doors = room_doors(sc, rid)
                    if len(doors) <= 1:
                        v = round(poly.area / 1e6, 2)
                        if v > thr:
                            out.append(_viol(rule, rid, field, v, round(v - thr, 2)))

        elif target == "storey":
            for s in sc.storeys:
                v = (s.get("attributes") or {}).get(field)
                if v is None:
                    continue
                if (op == ">=" and v < thr) or (op == "<=" and v > thr):
                    out.append(_viol(rule, s["id"], field, v, abs(thr - v)))
    return out


def key(v: dict) -> str:
    return f'{v["rule"]}:{v["elem"]}'


def counterfactual_remove_door(sc: Scene, code: dict, door_id: str) -> dict:
    """反事实：去掉一扇门后，违例集合怎么变。"""
    before = {key(v) for v in evaluate(sc, code)}
    after_sc = with_door_removed(sc, door_id)
    after_v = evaluate(after_sc, code)
    after = {key(v) for v in after_v}
    return {
        "delta": {"op": "remove_door", "door": door_id},
        "added": sorted(after - before),
        "removed": sorted(before - after),
        "added_detail": [v for v in after_v if key(v) in after - before],
    }

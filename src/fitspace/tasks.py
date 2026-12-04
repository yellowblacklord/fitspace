# -*- coding: utf-8 -*-
"""题目生成：变体注入 + 三族任务。"""
from __future__ import annotations

from .compliance import evaluate, key
from .egress import room_egress
from .ir import Scene, exits, with_door_removed, with_door_width


def eval_scene(sc: Scene, code: dict):
    eg = room_egress(sc)
    return sorted(key(v) for v in evaluate(sc, code, eg)), eg


def variants(sc: Scene):
    """(variant_id, 描述, 场景)。三种制造违例 + 两种保持合规。"""
    out = [("base", "原样", sc)]
    ex = exits(sc)
    interior = [d for d in sc.doors if d not in ex]
    if ex:
        d = ex[0]
        w = d["attributes"]["clear_width_mm"]
        nw = min(w, 900) - 50          # 保证跨过 900 阈值
        out.append(("narrow_exit", f'{d["id"]} 净宽 {w} → {nw}', with_door_width(sc, d["id"], nw)))
        out.append(("widen_exit", f'{d["id"]} 净宽 {w} → {w + 100}', with_door_width(sc, d["id"], w + 100)))
        out.append(("block_exit", f'封掉出口 {d["id"]}', with_door_removed(sc, d["id"])))
    if interior:
        d = interior[0]
        w = d["attributes"]["clear_width_mm"]
        nw = min(w, 800) - 50
        out.append(("narrow_door", f'{d["id"]} 净宽 {w} → {nw}', with_door_width(sc, d["id"], nw)))
        out.append(("widen_door", f'{d["id"]} 净宽 {w} → {w + 100}', with_door_width(sc, d["id"], w + 100)))
    return out


def build_tasks(sc: Scene, code: dict, sid: str) -> list[dict]:
    base_v, _ = eval_scene(sc, code)
    tasks = []
    for vid, desc, vsc in variants(sc):
        viol, _ = eval_scene(vsc, code)
        compliant = len(viol) == 0
        tasks.append({
            "task_id": f"{sid}-{vid}-C1a", "scene": sid, "variant": vid, "family": "C1a",
            "question": f"场景 {sid}（{desc}）是否符合条文集 {code['id']}？只需回答是或否。",
            "answer": {"compliant": compliant},
            "verifier": {"op": "compliance.evaluate", "code": code["id"], "variant": vid},
            "difficulty": {"tier": 1},
        })
        if not compliant:
            tasks.append({
                "task_id": f"{sid}-{vid}-C1b", "scene": sid, "variant": vid, "family": "C1b",
                "question": f"场景 {sid}（{desc}）违反了哪些条款？给出 rule:element 列表。",
                "answer": {"violations": viol},
                "verifier": {"op": "compliance.evaluate", "code": code["id"], "variant": vid},
                "difficulty": {"tier": 2},
            })
        if vid != "base":
            added = sorted(set(viol) - set(base_v))
            removed = sorted(set(base_v) - set(viol))
            tasks.append({
                "task_id": f"{sid}-{vid}-X1", "scene": sid, "variant": vid, "family": "X1",
                "question": f"场景 {sid} 做如下改动：{desc}。合规结论会新增与消除哪些违例？",
                "answer": {"added": added, "removed": removed},
                "verifier": {"op": "cf.diff", "code": code["id"], "variant": vid},
                "difficulty": {"tier": 3},
            })
    return tasks

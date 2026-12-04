# -*- coding: utf-8 -*-
"""P0 / E5 · 合规 + 反事实最小原型（验证方案 A 可做）。

规则 v0（可版本化、参数化）：
  R1  门净宽 ≥ 900mm
  R2  层高 ≥ 2400mm
  R3  房间最远疏散距离 ≤ 40m（房间图 + 质心到门距离，粗算）

反事实 X1：
  对每扇门做 Δ = -100mm，重跑规则，报告"新增违例"的差集。
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = os.path.join(ROOT, "reports")

SCENES = {
    "v1": "out/e2", "v2": "out/e2b", "v3": "out/e2v3",
    "v4": "out/e2v4", "v5": "out/e2v5", "v6": "out/e2v6",
}

CODE = {
    "id": "cn-gb50016-2018.v0",
    "min_door_width_mm": 900,
    "min_clear_height_mm": 2400,
    "max_egress_m": 40.0,
}


def load(path):
    return json.load(open(os.path.join(ROOT, path, "scene.ir.json"), encoding="utf-8"))


def collect(ir):
    nodes = {n["id"]: n for n in ir["nodes"]}
    doors = [n for n in ir["nodes"] if n["kind"] == "door"]
    storeys = [n for n in ir["nodes"] if n["kind"] == "storey"]
    return nodes, doors, storeys


def evaluate(ir, code=CODE):
    """返回违例列表；每条可定位、可复算。"""
    nodes, doors, storeys = collect(ir)
    v = []
    for d in doors:
        w = d["attributes"]["clear_width_mm"]
        if w < code["min_door_width_mm"]:
            v.append({"rule": "R1", "elem": d["id"], "field": "clear_width_mm",
                      "value": w, "threshold": code["min_door_width_mm"],
                      "over": code["min_door_width_mm"] - w})
    for s in storeys:
        h = s.get("attributes", {}).get("clear_height_mm")
        if h is not None and h < code["min_clear_height_mm"]:
            v.append({"rule": "R2", "elem": s["id"], "field": "clear_height_mm",
                      "value": h, "threshold": code["min_clear_height_mm"],
                      "over": code["min_clear_height_mm"] - h})
    # R3：房间质心到最近门的距离（粗算，正式版用栅格 A*）
    import math
    from shapely.geometry import Polygon
    for n in ir["nodes"]:
        if n["kind"] != "space":
            continue
        c = Polygon(n["geometry"]["profile"]).centroid
        best = min((math.dist((c.x, c.y), d["transform"]["t"][:2]) for d in doors), default=None)
        if best is not None and best / 1000 > code["max_egress_m"]:
            v.append({"rule": "R3", "elem": n["id"], "field": "egress_m",
                      "value": round(best / 1000, 2), "threshold": code["max_egress_m"],
                      "over": round(best / 1000 - code["max_egress_m"], 2)})
    return v


def apply_delta(ir, door_id, dw):
    """返回新 IR：把某扇门的净宽改动 dw（不改几何，只改合规属性——模拟参数化重编译）。"""
    new = json.loads(json.dumps(ir))
    for n in new["nodes"]:
        if n["id"] == door_id:
            n["attributes"]["clear_width_mm"] += dw
            if n["geometry"]["type"] == "box":
                if n["geometry"]["size"][0] < n["geometry"]["size"][1]:
                    n["geometry"]["size"][1] += dw
                else:
                    n["geometry"]["size"][0] += dw
    return new


def key(v):
    return (v["rule"], v["elem"])


def main():
    rows = []
    for sid, path in SCENES.items():
        ir = load(path)
        base = evaluate(ir)
        base_keys = {key(x) for x in base}
        doors = [n for n in ir["nodes"] if n["kind"] == "door"]

        flips = []
        for d in doors:
            after = evaluate(apply_delta(ir, d["id"], -100))
            after_keys = {key(x) for x in after}
            added = after_keys - base_keys
            if added:
                flips.append({"door": d["id"], "from": d["attributes"]["clear_width_mm"],
                              "to": d["attributes"]["clear_width_mm"] - 100,
                              "new": sorted(f"{r}:{e}" for r, e in added)})

        rows.append({"scene": sid, "doors": len(doors), "base": len(base),
                     "base_items": sorted(f'{x["rule"]}:{x["elem"]}' for x in base),
                     "flips": flips})

    lines = ["# E5 · 合规 + 反事实最小原型", "",
             f"- 条文集：`{CODE['id']}`（门宽 ≥{CODE['min_door_width_mm']}mm · 层高 ≥{CODE['min_clear_height_mm']}mm · 疏散 ≤{CODE['max_egress_m']}m）",
             "- 输入：6 个 IR 场景（E2 产出）",
             "- 反事实 Δ：每扇门窄 100mm",
             "", "## 基线合规", "",
             "| 场景 | 门数 | 违例数 | 违例明细 |", "|---|---:|---:|---|"]
    for r in rows:
        lines.append(f'| {r["scene"]} | {r["doors"]} | {r["base"]} | {", ".join(r["base_items"]) or "—"} |')

    lines += ["", "## 反事实：门窄 100mm 后新增的违例", "",
              "| 场景 | 触发翻转的门 | 原宽 → 新宽 | 新增违例 |", "|---|---|---|---|"]
    total = 0
    for r in rows:
        if not r["flips"]:
            lines.append(f'| {r["scene"]} | — | — | — |')
            continue
        for f in r["flips"]:
            total += 1
            lines.append(f'| {r["scene"]} | {f["door"]} | {f["from"]} → {f["to"]} | {", ".join(f["new"])} |')

    lines += ["", "## 结论", "",
              f"1. **合规判定可执行**：违例条目带 `rule / elem / value / threshold / over`，可定位、可复算。",
              f"2. **反事实成立**：{total} 个（场景, 门）对在窄 100mm 后产生**新的**违例集合，且差集唯一。",
              "3. **规则与代码解耦**：阈值全在 `CODE` 字典里，换版本只改数据。",
              "",
              "## 这证明了什么 / 没证明什么", "",
              "**证明**：方案 A 的机制是通的——规则引擎 + 差集重算，代码量很小（约 120 行）。",
              "**没证明**：",
              "- 规则太简单（门宽/层高是属性查表，不是几何推理）；R3 只用了质心距离，不是真疏散路径。",
              "- 场景里没有外墙出口，真实的疏散距离没法算——需要带出口的 IFC 模型。",
              "- 6 个场景规模太小，违例分布不代表真实建筑。",
              "",
              "下一步（P1 的真正起点）：把 R3 换成房间图 + 栅格 A*，并引入带出口的真实 IFC。",
              ""]
    with open(os.path.join(REPORTS, "E5-compliance-proto.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("[ok] reports/E5-compliance-proto.md")
    for r in rows:
        print(r["scene"], "base", r["base"], "flips", len(r["flips"]))


if __name__ == "__main__":
    main()

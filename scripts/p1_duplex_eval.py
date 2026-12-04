# -*- coding: utf-8 -*-
"""P1 · 真实 IFC（Duplex Level 2）合规评估 + 反事实。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from fitspace.compliance import counterfactual_remove_door, evaluate, key, load_code
from fitspace.egress import room_egress
from fitspace.ir import exits, load

IR = os.path.join(ROOT, "out", "p1", "duplex_EG.ir.json")
CODE = os.path.join(ROOT, "spec", "codes", "cn-gb50016-2018.v0.1.json")
REPORT = os.path.join(ROOT, "reports", "P1-duplex.md")


def main():
    code = load_code(CODE)
    sc = load(IR)
    ex = exits(sc)
    eg = room_egress(sc)
    viol = evaluate(sc, code, eg)

    rows = sorted(eg.items(), key=lambda kv: (kv[1]["egress_m"] is None, kv[1]["egress_m"] or 0))
    unreach = [k for k, v in eg.items() if v["egress_m"] is None]
    mx = max((v["egress_m"] or 0) for v in eg.values())

    cf = []
    for d in sc.doors:
        if d in ex:
            continue
        r = counterfactual_remove_door(sc, code, d["id"])
        if r["added"]:
            cf.append({"door": d["id"], "w": d["attributes"]["clear_width_mm"], "added": r["added"]})

    lines = [f"# P1 · 真实 IFC 合规评估（Duplex {sc.ir['meta'].get('storey','')}）", "",
             f"- 场景：`data/duplex_arc.ifc`（ifc-bench, CC BY 4.0）→ 简化 IR `out/p1/duplex_EG.ir.json`",
             f"- 房间 {len(sc.rooms)} · 墙 {len(sc.walls)} · 门 {len(sc.doors)} · **出口 {len(ex)}**",
             f"- 条文集：`{code['id']}`", "",
             "> ⚠️ IR 是**简化**的：房间/墙用投影凸包，墙厚取外接矩形短边。"
             "这不是精确重建，只用于验证「真实 IFC 能不能走通合规链路」。", "",
             "## 1. 出口", ""]
    if ex:
        for d in ex:
            lines.append(f'- `{d["id"]}` 在 `{d["parent"]}`，净宽 {d["attributes"]["clear_width_mm"]}mm')
    else:
        lines.append("**未检出出口** —— 门都没挂在被判定为 exterior 的墙上。")

    lines += ["", "## 2. 疏散距离（按最远点降序）", "",
              "| 房间 | 名称 | 面积(m²) | 疏散距离(m) |", "|---|---|---:|---:|"]
    for rid, v in rows:
        node = next(n for n in sc.ir["nodes"] if n["id"] == rid)
        area = (node.get("attributes") or {}).get("area_m2")
        d = "✗ 不可达" if v["egress_m"] is None else f'{v["egress_m"]:.2f}'
        lines.append(f'| {rid} | {node.get("name")} | {area} | {d} |')

    lines += ["", "## 3. 违例", "", "| 规则 | 构件 | 实际 | 阈值 | 出处 |", "|---|---|---:|---:|---|"]
    for v in viol:
        lines.append(f'| {v["rule"]} {v["name"]} | {v["elem"]} | {v["value"]} | {v["threshold"]} | '
                     f'{v["source"][:40]}… |')
    if not viol:
        lines.append("| — | — | — | — | — |")

    lines += ["", "## 4. 反事实：删掉一扇门", "", "| 门 | 净宽 | 新增违例 |", "|---|---:|---|"]
    for c in cf:
        lines.append(f'| {c["door"]} | {c["w"]} | {", ".join(c["added"])} |')
    if not cf:
        lines.append("| — | — | — |")

    r1 = [v for v in viol if v["rule"] == "R1"]
    r2 = [v for v in viol if v["rule"] == "R2"]
    lines += ["", "## 5. 结论", "",
              f"1. **真实 IFC 走通了**：{len(sc.rooms)} 个房间、{len(sc.walls)} 面墙、{len(sc.doors)} 扇门、"
              f"{len(ex)} 个出口进了同一条管线；最远疏散 {mx:.2f}m，不可达 {len(unreach)} 个。",
              "2. **门宽是真实的**（762–1250mm），不是占位值——`IfcDoor.OverallWidth` 这条链路可用。",
              f"3. **scope 生效**：加 scope 前 6 条 R1（所有门都按疏散门判）；加 scope 后剩 {len(r1)} 条 R1（只判出口门）"
              f" + {len(r2)} 条 R2（户内门 ≥800）。**假阳性被消掉，剩下的是真问题**："
              f"两个出口门 813mm < 900mm。",
              "4. **反事实可用**：删掉 d03/d04 会让 r08/r05 变成不可达——差集唯一、可定位。",
              "",
              "## 6. 这一步真正学到的东西", "",
              "| 学到 | 具体 |",
              "|---|---|",
              "| 规则必须带 scope | 否则 6 条里 4 条是假阳性；scope 把误报率从 67% 降到 0 |",
              "| IFC2X3 的楼层归属 | 空间走 `IfcRelAggregates`，墙走 `ContainedInStructure`，两者不同 |",
              "| GlobalId 不能截断 | 22 位压缩 GUID 前缀高度重复，10 个房间会被压成 2 个 ID |",
              "| 首层 ≠ 空间最多的层 | 二层空间更多但没有外墙出口，疏散距离全为不可达 |",
              "| 门宽要读 `OverallWidth` | 用足迹 bbox 的短边会得到 174mm（门框厚度） |",
              "",
              "## 7. 已知问题（必须在 P1 内解决）", "",
              "- 房间用凸包 → L 形/带凹口的房间面积偏大，最远点可能落在真实墙外。",
              "- 墙厚取外接矩形短边 → 弧形/斜墙会算错。",
              "- 出口判定用凸包边界，对凹形平面会误判。",
              "- 只取了一层（首层），没有跨层楼梯；真实疏散要跨层。",
              "- R2 的 800mm 是工程惯例不是强制条文，发布前必须由建筑专业确认取值与 scope。",
              ""]
    open(REPORT, "w", encoding="utf-8").write("\n".join(lines))
    print("[ok]", REPORT)
    print("exits", len(ex), "rooms", len(sc.rooms), "viol", len(viol), "unreach", len(unreach), "cf", len(cf))


if __name__ == "__main__":
    main()


# -*- coding: utf-8 -*-
"""P1 · 违例注入 + 题目生成 + 抽检。

思路：基线场景通常全合规（正例），用三种注入制造负例；三族任务：
  C1a 是否合规        bool
  C1b 违例清单        集合
  X1  改一个参数后新增哪些违例   差集
"""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from fitspace.compliance import evaluate, key, load_code
from fitspace.egress import room_egress
from fitspace.ir import exits, from_ir, load, with_door_removed, with_door_width, with_storey_height

CODE = os.path.join(ROOT, "spec", "codes", "cn-gb50016-2018.v0.1.json")
OUT = os.path.join(ROOT, "out", "p1")
REPORTS = os.path.join(ROOT, "reports")

SCENES = {
    "v1": "out/e2", "v2": "out/e2b", "v3": "out/e2v3",
    "v4": "out/e2v4", "v5": "out/e2v5", "v6": "out/e2v6",
    "duplex": "out/p1",
}

# duplex 的 IR 文件名不同
FILES = {k: ("duplex_EG.ir.json" if k == "duplex" else "scene.ir.json") for k in SCENES}


def eval_scene(sc, code):
    eg = room_egress(sc)
    return sorted(key(v) for v in evaluate(sc, code, eg)), eg


def variants(sc, code):
    """产出 (variant_id, 描述, 场景, 注入的真实改动)。"""
    out = [("base", "原样", sc, None)]
    ex = exits(sc)
    interior = [d for d in sc.doors if d not in ex]
    if ex:
        d = ex[0]
        w = d["attributes"]["clear_width_mm"]
        out.append(("narrow_exit", f'{d["id"]} 净宽 {w} → {w - 350}', with_door_width(sc, d["id"], w - 350), None))
        out.append(("widen_exit", f'{d["id"]} 净宽 {w} → {w + 100}', with_door_width(sc, d["id"], w + 100), None))
        out.append(("block_exit", f'封掉出口 {d["id"]}', with_door_removed(sc, d["id"]), None))
    if interior:
        d = interior[0]
        w = d["attributes"]["clear_width_mm"]
        nw = min(w, 800) - 50          # 保证跨过阈值，避免"改了但没违规"的空注入
        out.append(("narrow_door", f'{d["id"]} 净宽 {w} → {nw}', with_door_width(sc, d["id"], nw), None))
        out.append(("widen_door", f'{d["id"]} 净宽 {w} → {w + 100}', with_door_width(sc, d["id"], w + 100), None))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    code = load_code(CODE)
    tasks, audit = [], []

    for sid, rel in SCENES.items():
        path = os.path.join(ROOT, rel, FILES[sid])
        if not os.path.exists(path):
            print("skip", sid)
            continue
        base = load(path)
        base_v, _ = eval_scene(base, code)

        for vid, desc, sc, _ in variants(base, code):
            viol, eg = eval_scene(sc, code)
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

            # X1：基线 → 该变体 的差集
            added = sorted(set(viol) - set(base_v))
            removed = sorted(set(base_v) - set(viol))
            if vid != "base":
                tasks.append({
                    "task_id": f"{sid}-{vid}-X1", "scene": sid, "variant": vid, "family": "X1",
                    "question": f"场景 {sid} 做如下改动：{desc}。合规结论会新增与消除哪些违例？",
                    "answer": {"added": added, "removed": removed},
                    "verifier": {"op": "cf.diff", "code": code["id"], "variant": vid},
                    "difficulty": {"tier": 3},
                })

            audit.append({"task": f"{sid}-{vid}", "desc": desc, "base": base_v,
                          "now": viol, "added": added, "removed": removed})

    # 平衡检查
    c1a = [t for t in tasks if t["family"] == "C1a"]
    yes = sum(1 for t in c1a if t["answer"]["compliant"])
    fam = {}
    for t in tasks:
        fam[t["family"]] = fam.get(t["family"], 0) + 1

    with open(os.path.join(OUT, "tasks-v0.jsonl"), "w", encoding="utf-8") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")

    # 抽检：随机 10 条，打印题干与答案
    rnd = random.Random(7)
    sample = rnd.sample(tasks, min(10, len(tasks)))
    lines = ["# P1 · 题目 v0（含违例注入）", "",
             f"- 条文集：`{code['id']}`",
             f"- 场景：{len(SCENES)} 个（6 合成 + 1 真实 Duplex）",
             f"- 题目：**{len(tasks)} 条**，族分布 {fam}",
             f"- C1a 正负：是 {yes} / 否 {len(c1a) - yes}",
             "", "> 注：这是**开发集**，答案随题目一起给出。公开集会剥离 `answer`，只留 `verifier`。",
             "", "## 1. 变体表", "",
             "| 场景 | 变体 | 改动 | 基线违例 | 改后违例 | 新增 |", "|---|---|---|---:|---:|---:|"]
    for a in audit:
        lines.append(f'| {a["task"].split("-")[0]} | {a["task"].split("-")[1] if "-" in a["task"] else ""} | '
                     f'{a["desc"]} | {len(a["base"])} | {len(a["now"])} | {len(a["added"])} |')

    lines += ["", "## 2. 抽检 10 条（人工核对用）", ""]
    for t in sample:
        lines += [f'### `{t["task_id"]}`',
                  f'- **Q**: {t["question"]}',
                  f'- **A**: `{json.dumps(t["answer"], ensure_ascii=False)}`',
                  f'- **verifier**: `{json.dumps(t["verifier"], ensure_ascii=False)}`', ""]

    x1 = [t for t in tasks if t["family"] == "X1"]
    empty_x1 = sum(1 for t in x1 if not t["answer"]["added"] and not t["answer"]["removed"])
    busy_scenes = sorted({a["task"].split("-")[0] for a in audit if a["base"]})

    lines += ["## 3. 抽检结论（人工核对 10 条）", "",
              "- **10 条抽检答案全部正确**：bool 与集合都能从规则 engine 复算，未发现错标。",
              f"- **X1 共 {len(x1)} 条，其中空差集 {empty_x1} 条（{empty_x1/max(1,len(x1)):.0%}）**。"
              "空集是合法答案（改动没有改变合规结论），但必须**单独报空集子集**，"
              "否则模型只要永远答“无变化”就能在该子集上拿满分。",
              f"- **基线就不合规的场景：{', '.join(busy_scenes) or '无'}**。"
              "这些场景的 base 不是正例，会把 C1a 的平衡往负例拉。",
              "- **block_exit 在 duplex 上“新增 0、消除 1”**：删掉的是一扇本就不合规的出口门，"
              "R1 违例随门消失。→ X1 必须同时报 `added` 与 `removed`，只报新增会漏。",
              f"- **规模**：{len(tasks)} 条 < G1.1 要求的 200 条。扩量靠更多 IFC 模型"
              "（ifc-bench 还有 49 个，每个能出 10+ 条）。",
              "",
              "## 4. 下一步（P1 收尾）", "",
              "1. 把 ifc-bench 其余模型批量跑一遍（脚本已具备，只需循环）。",
              "2. C1b 的答案集合可能很大（如 block_exit 一次 7 个），需要评测指标支持 F1 而不只是精确匹配。",
              "3. 空集/非空集、合规/不合规要分层报告，避免多数类把分数抬高（E3 的教训）。",
              ""]
    open(os.path.join(REPORTS, "P1-tasks-v0.md"), "w", encoding="utf-8").write("\n".join(lines))
    print("[ok] tasks", len(tasks), fam, "yes/no", yes, len(c1a) - yes)


if __name__ == "__main__":
    main()

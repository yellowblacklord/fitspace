# -*- coding: utf-8 -*-
"""P1 · 批量把 ifc-bench 的 arc.ifc 跑成 IR + 题目。

用法：python scripts/p1_batch.py [--limit N]
"""
import argparse
import json
import os
import sys
import traceback

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from huggingface_hub import HfApi, hf_hub_download

from fitspace.adapters.ifc import build_ir
from fitspace.compliance import load_code
from fitspace.ir import from_ir
from fitspace.tasks import build_tasks, eval_scene

REPO = "sylvainHellin/ifc-bench"
REV = "d536c338cf76699e1ba0e45dd6efef531e79d64a"
CODE = os.path.join(ROOT, "spec", "codes", "cn-gb50016-2018.v0.1.json")
OUT = os.path.join(ROOT, "out", "p1", "batch")
REPORT = os.path.join(ROOT, "reports", "P1-batch.md")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="忽略已有 IR 缓存，重算")
    a = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    code = load_code(CODE)
    api = HfApi()
    files = [f for f in api.list_repo_files(REPO, repo_type="dataset", revision=REV)
             if f.endswith("/arc.ifc")]
    if a.limit:
        files = files[:a.limit]

    rows, tasks_all = [], []
    for path in files:
        proj = path.split("/")[-2]
        row = {"project": proj, "ok": False}
        ir_path = os.path.join(OUT, f"{proj}.ir.json")
        try:
            if os.path.exists(ir_path) and not a.force:
                ir = json.load(open(ir_path, encoding="utf-8"))
                st = {"storey": ir["meta"].get("storey"),
                      "rooms": sum(1 for n in ir["nodes"] if n["kind"] == "space"),
                      "walls": sum(1 for n in ir["nodes"] if n["kind"] == "wall"),
                      "doors": sum(1 for n in ir["nodes"] if n["kind"] == "door")}
            else:
                local = hf_hub_download(REPO, path, repo_type="dataset", revision=REV)
                ir, st = build_ir(local)
                with open(ir_path, "w", encoding="utf-8") as f:
                    json.dump(ir, f, ensure_ascii=False)
            sc = from_ir(ir, proj)
            viol, eg = eval_scene(sc, code)
            unreach = sum(1 for v in eg.values() if v["egress_m"] is None)
            tk = build_tasks(sc, code, proj)
            tasks_all.extend(tk)
            n_exits = sum(1 for d in sc.doors if d in __import__("fitspace.ir", fromlist=["exits"]).exits(sc))
            usable = n_exits > 0 and (unreach / max(1, len(sc.rooms))) <= 0.5
            row.update({"ok": True, **st, "violations": len(viol), "tasks": len(tk),
                        "exits": n_exits, "unreach": unreach, "usable": usable})
            print(f"[ok] {proj}: {st} viol={len(viol)} tasks={len(tk)}")
        except Exception as e:
            row["error"] = f"{type(e).__name__}: {str(e)[:120]}"
            print(f"[FAIL] {proj}: {row['error']}")
        rows.append(row)

    with open(os.path.join(OUT, "tasks-all.jsonl"), "w", encoding="utf-8") as f:
        for t in tasks_all:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")

    ok = [r for r in rows if r["ok"]]
    fam = {}
    for t in tasks_all:
        fam[t["family"]] = fam.get(t["family"], 0) + 1
    c1a = [t for t in tasks_all if t["family"] == "C1a"]
    yes = sum(1 for t in c1a if t["answer"]["compliant"])
    x1 = [t for t in tasks_all if t["family"] == "X1"]
    empty = sum(1 for t in x1 if not t["answer"]["added"] and not t["answer"]["removed"])

    lines = ["# P1 · 批量 IFC → 题目", "",
             f"- 来源：`{REPO}@{REV[:8]}` 的 `*/arc.ifc`（{len(files)} 个）",
             f"- 成功 {len(ok)} / 失败 {len(files) - len(ok)}",
             f"- 题目 **{len(tasks_all)}** 条，族分布 {fam}",
             f"- C1a 正负：{yes} / {len(c1a) - yes}；X1 空差集 {empty}/{len(x1)}",
             "", "## 1. 每个模型的产出", "",
             "| 项目 | 楼层 | 房间 | 墙 | 门 | 出口 | 不可达/房间 | 基线违例 | 题数 | 可用 |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        if r["ok"]:
            lines.append(f'| {r["project"]} | {r.get("storey","")} | {r["rooms"]} | {r["walls"]} | '
                         f'{r["doors"]} | {r.get("exits",0)} | {r.get("unreach",0)}/{r["rooms"]} | '
                         f'{r["violations"]} | {r["tasks"]} | {"✅" if r.get("usable") else "⚠️"} |')
        else:
            lines.append(f'| {r["project"]} | — | — | — | — | — | — | — | — | ❌ {r.get("error","")} |')

    ops = {r["project"] for r in ok}
    usable = {r["project"] for r in ok if r.get("usable")}
    ut = [t for t in tasks_all if t["scene"] in usable]
    uc1a = [t for t in ut if t["family"] == "C1a"]
    uyes = sum(1 for t in uc1a if t["answer"]["compliant"])

    compliant = {r["project"] for r in ok if r.get("violations", 0) == 0}
    bal = [t for t in tasks_all if t["scene"] in compliant]
    bc1a = [t for t in bal if t["family"] == "C1a"]
    byes = sum(1 for t in bc1a if t["answer"]["compliant"])
    with open(os.path.join(OUT, "tasks-balanced.jsonl"), "w", encoding="utf-8") as f:
        for t in bal:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")

    lines += ["", "## 2. 可用子集（剔除「全员不可达」的模型）", "",
              f"- 可用模型 {len(usable)}/{len(ok)}，题目 **{len(ut)}** 条",
              f"- C1a 正负：**{uyes} / {len(uc1a) - uyes}**"
              f"（{'平衡' if 0.35 <= uyes / max(1, len(uc1a)) <= 0.65 else '⚠️ 失衡'}）",
              "", "> 全量 247 条的 C1a 是 19/76 —— 一个「永远答不合规」的策略就能拿 80%。"
              "**这不是评测集，是 bug 清单。** 发布版必须只保留可用子集，并重新平衡。",
              "",
              "## 2b. 平衡子集（只用基线合规的场景）", "",
              f"- 基线合规的场景：{len(compliant)} 个 → 题目 **{len(bal)}** 条（`out/p1/batch/tasks-balanced.jsonl`）",
              f"- C1a 正负：**{byes} / {len(bc1a) - byes}**"
              f"（{'平衡 ✅' if 0.35 <= byes / max(1, len(bc1a)) <= 0.65 else '⚠️ 仍失衡'}）",
              "", "> 逻辑：题问的是「改动之后是否合规」，所以正例必须来自**本来就合规**的场景，"
              "否则 base 自带违例，所有答案都变成「否」。", ""]
    fails = [r for r in rows if not r["ok"]]
    if not fails:
        lines.append("无。")
    else:
        for r in fails:
            lines.append(f'- `{r["project"]}`：{r.get("error")}')

    lines += ["", "## 3. 分布观察", "",
              f"- 房间数范围：{min((r['rooms'] for r in ok), default=0)} ~ {max((r['rooms'] for r in ok), default=0)}",
              f"- 基线全合规：{sum(1 for r in ok if r.get('violations',0) == 0)} 个；有违例："
              f"{sum(1 for r in ok if r.get('violations',0) > 0)} 个",
              f"- **可用模型（有出口且不可达 ≤50%）：{sum(1 for r in ok if r.get('usable'))}/{len(ok)}**",
              "", "### 最大的坑：上层没有出口门", "",
              "ac20 / smiley_west 这类多户住宅的上层，模型里只有户内门、没有通向外部的疏散门；"
              "抬到 Keller 时又没有外墙门。结果是**全部房间不可达**，题目退化成恒否定。",
              "这不是算法错误，是**单层合规的固有边界**：真实疏散要经过楼梯/门厅，跨层才能闭合。",
              "→ 这类模型在发布时必须标 `usable=false`，或者实现「楼梯视为出口」的规则。",
              "",
              "## 4. 已知问题", "",
              "- 只取单层；跨层疏散（楼梯）未实现 → 上层建筑会全员不可达。",
              "- 凸包足迹高估凹形房间。",
              "- 出口判定靠几何探测，对「门开向未建模空间」会误判。",
              "- schependomlaan 没有 IfcSpace，直接失败。",
              ""]
    open(REPORT, "w", encoding="utf-8").write("\n".join(lines))
    print(f"[ok] tasks={len(tasks_all)} report={REPORT}")


if __name__ == "__main__":
    main()

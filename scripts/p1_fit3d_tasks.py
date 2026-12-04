# -*- coding: utf-8 -*-
"""P1 · F1（3D 通过性）题目生成。

每扇门配 4 个物体：
  yes_upright  明显能过（直立即可）
  yes_tilt     只有转身才能过（2D 会判错的类型）
  no_cube      全维超限，任何姿态都过不去
  no_wide      两个最小维都大于门宽
→ 正负各半。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from fitspace.fit3d import box, disc, fits_through, rotations
from fitspace.ir import from_ir

SCENES = {
    "v1": "out/e2", "v2": "out/e2b", "v3": "out/e2v3",
    "v4": "out/e2v4", "v5": "out/e2v5", "v6": "out/e2v6", "duplex": "out/p1",
}
FILES = {k: ("duplex_EG.ir.json" if k == "duplex" else "scene.ir.json") for k in SCENES}
OUT = os.path.join(ROOT, "out", "p1", "tasks-fit3d.jsonl")
REPORT = os.path.join(ROOT, "reports", "P1-fit3d-tasks.md")


def movers_for(w, h):
    return [
        ("yes_upright", "能过（直立即可）", box(0.8 * w, 0.5 * w, 0.6 * h)),
        ("yes_tilt", "只能转身过", box(1.3 * w, 1.3 * w, 20)),
        ("no_cube", "过不去（立方超限）", box(1.2 * w, 1.2 * w, 1.2 * w)),
        ("no_wide", "过不去（两最小维超宽）", box(1.1 * w, 1.1 * w, 1.1 * h)),
    ]


def main():
    Rw = rotations(720, seed=11)
    tasks, stats = [], []
    for sid, rel in SCENES.items():
        path = os.path.join(ROOT, rel, FILES[sid])
        if not os.path.exists(path):
            continue
        sc = from_ir(json.load(open(path, encoding="utf-8")), sid)
        for d in sc.doors:
            sx, sy, sz = d["geometry"]["size"]
            w = d["attributes"]["clear_width_mm"]
            h = d["attributes"].get("clear_height_mm", 2100)
            axes = (1, 2) if sx < sy else (0, 2)
            plane = "yz" if axes == (1, 2) else "xz"
            for key, desc, pts in movers_for(w, h):
                r = fits_through(pts, w, h, axes, Rw)
                answer = {"fits": r["fits"]}
                if r["fits"] and r["warrant"]:
                    answer["witness"] = {
                        "projection_mm": r["warrant"]["proj"],
                        "rotation": [[round(v, 4) for v in row] for row in r["warrant"]["R"].tolist()],
                    }
                size = [round(x, 1) for x in pts.max(axis=0) - pts.min(axis=0)]
                tasks.append({
                    "task_id": f"{sid}-{d['id']}-{key}",
                    "scene": sid, "door": d["id"], "family": "F1",
                    "question": f"一个 {size[0]:.0f}×{size[1]:.0f}×{size[2]:.0f} mm 的刚体能通过 "
                                f"{d['id']}（净宽 {w} mm × 净高 {h} mm）吗？",
                    "answer": answer,
                    "verifier": {"op": "fit3d.projection", "opening": [w, h],
                                 "mover": {"type": "box" if key != "disc" else "disc", "size": size},
                                 "plane": plane, "n_rot": 720},
                    "meta": {"case": key, "desc": desc, "orientation_matters": r["orientation_matters"]},
                })
                stats.append({"scene": sid, "door": d["id"], "case": key,
                              "fits": r["fits"], "matters": r["orientation_matters"]})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")

    n_yes = sum(1 for t in tasks if t["answer"]["fits"])
    tilt = [t for t in tasks if t["meta"]["orientation_matters"]]
    lines = ["# P1 · F1（3D 通过性）题目", "",
             f"- 题目 **{len(tasks)}** 条，正负 {n_yes} / {len(tasks) - n_yes}",
             f"- 其中 **只有转身能过 {len(tilt)} 条**（这类题 2D 一定判错）",
             f"- 输出：`{os.path.relpath(OUT, ROOT)}`",
             "", "## 1. 题型", "",
             "| case | 说明 | 期望答案 |", "|---|---|---|",
             "| yes_upright | 明显能过 | 是 |",
             "| yes_tilt | 只有转身能过 | 是（2D 会答否） |",
             "| no_cube | 全维超限 | 否 |",
             "| no_wide | 两最小维超宽 | 否 |",
             "", "## 2. 只有转身能过的题（节选）", "",
             "| task | 题干 | 见证投影 |", "|---|---|---|"]
    for t in tilt[:8]:
        lines.append(f'| `{t["task_id"]}` | {t["question"]} | '
                     f'{t["answer"]["witness"]["projection_mm"]} |')
    if not tilt:
        lines.append("| — | — | — |")

    lines += ["", "## 3. 逐场景", "", "| 场景 | 题数 | 是 | 只有转身 |", "|---|---:|---:|---:|"]
    for sid in SCENES:
        rs = [t for t in tasks if t["scene"] == sid]
        if not rs:
            continue
        lines.append(f'| {sid} | {len(rs)} | {sum(1 for t in rs if t["answer"]["fits"])} | '
                     f'{sum(1 for t in rs if t["meta"]["orientation_matters"])} |')

    lines += ["", "## 4. 说明与局限", "",
              "- 答案含**见证旋转**：任何模型给出的姿态都能被独立复算（投影 ≤ 开口即通过）。",
              "- 判据是静态可行性，不是搬运路径（piano mover）。",
              "- 假设墙是等截面直洞；未考虑门框厚度、把手、门槛。",
              "- 「转身能过」的题是重点：它把**三维旋转推理**变成可判定命题，",
              "  而现有基准（FloorplanQA 等）都在 2D 上做，覆盖不到。",
              ""]
    open(REPORT, "w", encoding="utf-8").write("\n".join(lines))
    print(f"[ok] tasks={len(tasks)} yes={n_yes} tilt={len(tilt)}")


if __name__ == "__main__":
    main()

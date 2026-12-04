# -*- coding: utf-8 -*-
"""P1 · 3D 通过性：同一扇门，直立 vs 任意姿态。

回答一个具体问题：2D（只允许绕 Z 转）会漏掉多少"转一下就能过"的情形？
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from fitspace.fit3d import box, disc, fits_through, min_aperture, rotations, yaw_only
from fitspace.ir import from_ir, load

OUT = os.path.join(ROOT, "reports", "P1-fit3d.md")
SCENES = {
    "v1": "out/e2", "v2": "out/e2b", "v3": "out/e2v3",
    "v4": "out/e2v4", "v5": "out/e2v5", "v6": "out/e2v6", "duplex": "out/p1",
}
FILES = {k: ("duplex_EG.ir.json" if k == "duplex" else "scene.ir.json") for k in SCENES}

MOVERS = {
    "圆盘 D700×100": disc(700, 100),
    "方板 1200×1200×20": box(1200, 1200, 20),
    "板材 1200×800×20": box(1200, 800, 20),
    "沙发 2000×800×700": box(2000, 800, 700),
    "梯子 3000×400×80": box(3000, 400, 80),
}


def main():
    Rw = rotations(720, seed=11)
    rows, ttl = [], 0
    for sid, rel in SCENES.items():
        path = os.path.join(ROOT, rel, FILES[sid])
        if not os.path.exists(path):
            continue
        sc = from_ir(json.load(open(path, encoding="utf-8")), sid)
        for d in sc.doors:
            sx, sy, sz = d["geometry"]["size"]
            w = d["attributes"]["clear_width_mm"]
            h = d["attributes"].get("clear_height_mm", 2100)
            axes = (1, 2) if sx < sy else (0, 2)      # 竖墙→(Y,Z)，横墙→(X,Z)
            for name, pts in MOVERS.items():
                r = fits_through(pts, w, h, axes, Rw)
                y = yaw_only(pts, w, h, axes)
                ttl += 1
                rows.append({"scene": sid, "door": d["id"], "mover": name,
                             "open": [w, h], "fits3d": r["fits"], "yaw": y,
                             "proj": r["warrant"]["proj"] if r["warrant"] else r["upright_proj"],
                             "matters": (r["fits"] and not y)})

    matters = [r for r in rows if r["matters"]]
    fails3d = [r for r in rows if not r["fits3d"]]
    both = sum(1 for r in rows if r["fits3d"] and r["yaw"])

    lines = ["# P1 · 3D 通过性 vs 直立（2D）", "",
             "- 判据：存在 R∈SO(3)，使刚体在开口平面上的投影 ≤ (净宽, 净高)。",
             "- `yaw` 列：只允许绕 Z 转（即 2D 平面前提）时的答案。",
             "- 姿态采样：720 个随机姿态 + 24 个轴对齐姿态（保证\"立起来\"被覆盖）。",
             f"- 共测 {ttl} 组（门 × 物），其中 **只有转身能过 {len(matters)} 组**，3D 也过不了 {len(fails3d)} 组。",
             "",
             "> 结论先行：**直立假设会漏掉 "
             f"{len(matters)}/{ttl}（{len(matters)/max(1,ttl):.0%}）的真解**。"
             "这就是为什么 F1 必须是 3D。",
             "",
             "## 1. 物体能力（最小可通过开口）", "",
             "| 物体 | 最小开口 (mm) |", "|---|---|"]
    for name, pts in MOVERS.items():
        a, b = min_aperture(pts, (0, 2), Rw)
        lines.append(f"| {name} | {a} × {b} |")

    lines += ["", "## 2. 只有转身才能过的例子", "",
              "| 场景 | 门 | 开口 | 物体 | 最优投影 |", "|---|---|---|---|---|"]
    for r in matters[:15]:
        lines.append(f'| {r["scene"]} | {r["door"]} | {r["open"][0]}×{r["open"][1]} | {r["mover"]} | '
                     f'{r["proj"][0]}×{r["proj"][1]} |')
    if not matters:
        lines.append("| — | — | — | — | — |")

    lines += ["", "## 3. 逐场景统计", "", "| 场景 | 组合数 | 3D 通过 | 直立通过 | 只有转身 |",
              "|---|---:|---:|---:|---:|"]
    for sid in SCENES:
        rs = [r for r in rows if r["scene"] == sid]
        if not rs:
            continue
        lines.append(f'| {sid} | {len(rs)} | {sum(1 for r in rs if r["fits3d"])} | '
                     f'{sum(1 for r in rs if r["yaw"])} | {sum(1 for r in rs if r["matters"])} |')

    lines += ["", "## 4. 这改了什么", "",
              "- **F1 的定义**：从「平面圆盘能否通过」改成「是否存在姿态能穿过开口」，"
              "答案是 `bool + 见证旋转`，可复算。",
              "- **答案不再只取决于门宽**：它同时取决于物体的三维尺寸，"
              "例如 1200×800 板过 900 门，正面不行、侧过来就行。",
              "- **这正好是 VLM 的弱项**：旋转物体在脑内做投影，PureSpace 一类基准测过，"
              "但没人把它接到真实构件的开口上。",
              "- 仍未做的是**运动过程**（piano mover）：当前只判\"存在一个可行姿态\"，"
              "不判\"能否沿路径搬过去\"。那是 F1b，需要 C-space 采样。",
              ""]
    open(OUT, "w", encoding="utf-8").write("\n".join(lines))
    print(f"[ok] {OUT} combos={ttl} matters={len(matters)} fails3d={len(fails3d)}")


if __name__ == "__main__":
    main()

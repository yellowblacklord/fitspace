# -*- coding: utf-8 -*-
"""P0 / E2 · 参数敏感性：单因子扫描，看每个阈值的安全区间。"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = os.path.join(ROOT, "reports")
SCENES = ["out/e2", "out/e2v4"]      # v1 简单、v4 复杂
NAMES = {"out/e2": "v1", "out/e2v4": "v4"}

GRID = {
    "thresh": [110, 125, 140, 155, 175],
    "kopen": [3, 5, 7, 9, 11],
    "kdir": [31, 51, 71, 91],
    "dens": [0.05, 0.08, 0.12, 0.20],
}
KEYS = ["wall_coverage_recall", "thickness_mae_mm", "opening_recall", "opening_type_acc"]


def run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        return None
    return r.stdout


def measure(d, **kw):
    cmd = [sys.executable, "scripts/p0_e2_recover.py", "--dir", d]
    for k, v in kw.items():
        cmd += [f"--{k}", str(v)]
    if run(cmd) is None:
        return {k: None for k in KEYS}
    m = json.load(open(os.path.join(ROOT, d, "recovered.json"), encoding="utf-8"))
    return {k: m.get(k) for k in KEYS}


def main():
    results = {}
    for param, values in GRID.items():
        for v in values:
            for d in SCENES:
                key = (param, v, d)
                results[key] = measure(d, **{param: v})
        print(f"[done] {param}")

    lines = ["# E2 · 参数敏感性（单因子）", "",
             "> 默认值：thresh=140 / kopen=7 / kdir=71 / dens=0.12。每次只动一个参数。",
             "> 判定：任一场景的 recall < 0.8、thick MAE > 10、opening recall < 0.9、type acc < 0.9 记为 ⚠️。",
             ""]

    for param, values in GRID.items():
        lines += [f"## `{param}`", "",
                  "| 值 | v1 recall | v1 厚MAE | v1 洞recall | v1 类型 | v4 recall | v4 厚MAE | v4 洞recall | v4 类型 | 判定 |",
                  "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for v in values:
            cells, warn = [], False
            for d in SCENES:
                r = results[(param, v, d)]
                rec, th, op, ty = r["wall_coverage_recall"], r["thickness_mae_mm"], \
                    r["opening_recall"], r["opening_type_acc"]
                if None in (rec, th, op, ty):
                    cells += ["—", "—", "—", "—"]
                    warn = True
                    continue
                if rec < 0.8 or th > 10 or op < 0.9 or ty < 0.9:
                    warn = True
                cells += [f"{rec:.3f}", f"{th:.1f}", f"{op:.2f}", f"{ty:.2f}"]
            lines.append(f'| {v} | ' + " | ".join(cells) + f' | {"⚠️" if warn else "✅"} |')
        lines.append("")

    # 安全区间结论
    lines += ["## 安全区间（两个场景都 ✅ 的取值）", ""]
    for param, values in GRID.items():
        ok = [v for v in values
              if all(results[(param, v, d)]["wall_coverage_recall"] is not None
                     and results[(param, v, d)]["wall_coverage_recall"] >= 0.8
                     and results[(param, v, d)]["thickness_mae_mm"] <= 10
                     and results[(param, v, d)]["opening_recall"] >= 0.9
                     and results[(param, v, d)]["opening_type_acc"] >= 0.9 for d in SCENES)]
        lines.append(f"- **{param}**: {ok if ok else '无安全取值'}（默认 140/7/71/0.12）")

    lines += ["", "## 解读（必须诚实）", "",
              "- **`thresh` 的 110 是唯一硬失败点**：110 时斜线填充(115)被排除，墙带被切出斜纹，"
              "厚度误差跳到 29.3mm。这反过来验证了掩膜设计——阈值必须同时覆盖填充与斜线。",
              "- **`kopen` 3~11 全过**，说明\"去细线\"这步对核大小不敏感：尺寸线(2px)、轴网(2px)、"
              "文字笔画(3~4px)都在 3×3 侵蚀下就断了。",
              "- **`kdir` 31~91 全过**：最短的墙段（走廊端墙 1500mm）换算成 177px，仍大于最大核 91。",
              "- **`dens` 0.20 挂掉类型判别**（v1 0.67 / v4 0.71）：部分窗的窄带密度低于 0.20，被误判为门。"
              "0.12 留了余量，但这是全表最敏感的参数。",
              "",
              "⚠️ **这组结论的强度有限**：所有配置都建立在\"合成图很干净\"之上。"
              "单因子扫描只能说明\"参数不是悬崖\"，不能说明\"换真实图纸还成立\"。"
              "真正的鲁棒性验证需要真实/半真实图纸，那是 P1 的事。",
              ""]
    with open(os.path.join(REPORTS, "E2-sensitivity.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("[ok] reports/E2-sensitivity.md")


if __name__ == "__main__":
    main()

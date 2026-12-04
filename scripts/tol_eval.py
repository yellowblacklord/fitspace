# -*- coding: utf-8 -*-
"""公差链 L0 引擎：对样例链求 WC / RSS / 修正 RSS / MC，并与手算对照。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from fitspace.tolerance import evaluate, load_chain

SAMPLES = [
    {"chain_id": "gear_gap_ok", "model": "wc", "TASM": {"value": 0.6, "rule": "min_gap"},
     "components": [
         {"id": "A", "nominal": 40.0, "tol": 0.10, "sign": 1, "dist": "normal"},
         {"id": "B", "nominal": 12.0, "tol": 0.05, "sign": 1, "dist": "normal"},
         {"id": "C", "nominal": 25.0, "tol": 0.08, "sign": -1, "dist": "normal"}]},

    {"chain_id": "gear_gap_tight", "model": "wc", "TASM": {"value": 0.12, "rule": "min_gap"},
     "components": [
         {"id": "A", "nominal": 40.0, "tol": 0.10, "sign": 1},
         {"id": "B", "nominal": 12.0, "tol": 0.05, "sign": 1},
         {"id": "C", "nominal": 25.0, "tol": 0.08, "sign": -1}]},

    {"chain_id": "gear_gap_rss", "model": "rss", "TASM": {"value": 0.15, "rule": "min_gap"},
     "components": [
         {"id": "A", "nominal": 40.0, "tol": 0.10, "sign": 1},
         {"id": "B", "nominal": 12.0, "tol": 0.05, "sign": 1},
         {"id": "C", "nominal": 25.0, "tol": 0.08, "sign": -1}]},

    {"chain_id": "gear_gap_rss_cf", "model": "rss_corrected",
     "correction": {"Cf": 1.5, "Zi": 1.732}, "TASM": {"value": 0.15, "rule": "min_gap"},
     "components": [
         {"id": "A", "nominal": 40.0, "tol": 0.10, "sign": 1},
         {"id": "B", "nominal": 12.0, "tol": 0.05, "sign": 1},
         {"id": "C", "nominal": 25.0, "tol": 0.08, "sign": -1}]},

    {"chain_id": "mix_dist_mc", "model": "monte_carlo", "TASM": {"value": 0.25, "rule": "min_gap"},
     "components": [
         {"id": "A", "nominal": 40.0, "tol": 0.10, "sign": 1, "dist": "normal"},
         {"id": "B", "nominal": 12.0, "tol": 0.05, "sign": 1, "dist": "uniform"},
         {"id": "C", "nominal": 25.0, "tol": 0.08, "sign": -1, "dist": "normal"}]},
]


def main():
    rows = []
    for d in SAMPLES:
        r = evaluate(load_chain(d))
        rows.append(r)
        print(f'{r["chain_id"]:18} model={r["model"]:12} nominal={r["nominal"]:>7} '
              f'dev={r["deviation"]:>7} tasm={r["tasm"]:>5} pass={r["pass"]} slack={r["slack"]:>7}')
        if "mc" in r:
            print(f'{"":18} MC: over_rate={r["mc"]["over_rate"]} p50={r["mc"]["p50"]} p99={r["mc"]["p99"]}')

    # 手算对照
    print("\n手算对照：")
    print("  WC  = 0.10+0.05+0.08 = 0.23")
    print(f"  RSS = √(0.10²+0.05²+0.08²) = {round((0.1**2+0.05**2+0.08**2)**0.5,4)}")
    print(f"  修正RSS = 1.5×RSS/1.732 = {round(1.5*((0.1**2+0.05**2+0.08**2)**0.5)/1.732,4)}")

    out = os.path.join(ROOT, "reports", "tolerance-L0.md")
    lines = ["# 公差链 L0 引擎（Chase 方法论）", "",
             "> 只做「给定链条算结果」，不做装配函数自动生成。",
             "", "| 链 | 模型 | 名义 | 偏差 | TASM | 判定 | 余量 |",
             "|---|---|---:|---:|---:|---|---:|"]
    for r in rows:
        lines.append(f'| {r["chain_id"]} | {r["model"]} | {r["nominal"]} | {r["deviation"]} | '
                     f'{r["tasm"]} | {"✅" if r["pass"] else "❌"} | {r["slack"]} |')

    lines += ["", "## 各模型对比（同一条链）", "", "| 模型 | 值 |", "|---|---:|"]
    for k, v in rows[0]["all_models"].items():
        lines.append(f"| {k} | {v} |")

    lines += ["", "## 贡献度（RSS 口径）", "", "| 环 | 公差 | 占比 |", "|---|---:|---:|"]
    for c in rows[0]["contribution"]:
        lines.append(f'| {c["id"]} | {c["tol"]} | {c["share"]:.1%} |')

    lines += ["", "## Monte Carlo（固定种子）", ""]
    for r in rows:
        if "mc" in r:
            m = r["mc"]
            lines.append(f'- `{r["chain_id"]}`: n={m["n"]} seed={m["seed"]} '
                         f'超差率={m["over_rate"]} p50={m["p50"]} p95={m["p95"]} p99={m["p99"]}')

    lines += ["", "## 复算", "", "```powershell", "python scripts/tol_eval.py", "```",
              "", "> 所有数都能手算复核：WC/RSS 是闭式公式，MC 用固定种子。"]
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    print(f"\n[ok] {out}")


if __name__ == "__main__":
    main()

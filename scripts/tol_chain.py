# -*- coding: utf-8 -*-
"""公差链入口：读链文件 → WC / RSS / 修正 RSS / MC 对比 + 贡献排序 + 判定。

用法：
  python scripts\\tol_chain.py spec\\chains\\example.json
  python scripts\\tol_chain.py spec\\chains\\example.json --out reports\\tol-xxx.md
  python scripts\\tol_chain.py spec\\chains\\example.json --mc 200000

链格式（与 fitspace.tolerance.load_chain 一致）：
  {
    "chain_id": "gear_gap",
    "model": "wc | rss | rss_corrected | monte_carlo",
    "TASM": {"value": 0.2},
    "correction": {"Cf": 1.5, "Zi": 1.732},
    "components": [
      {"id": "A", "nominal": 40.0, "tol": 0.1, "sign": 1, "dist": "normal"},
      ...
    ]
  }
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from fitspace.tolerance import (  # noqa: E402
    contribution, evaluate, load_chain, monte_carlo, rss, rss_corrected, wc,
)


def fmt(v):
    return f"{v:.4f}"


def build_report(d: dict, chain, res: dict, mc: dict | None) -> str:
    lines = []
    lines.append(f"# 公差链报告：{res['chain_id']}")
    lines.append("")
    lines.append(f"- 模型：**{res['model']}**")
    lines.append(f"- TASM（装配要求）：{fmt(res['tasm'])}")
    lines.append(f"- 名义尺寸：{fmt(res['nominal'])}")
    lines.append(f"- 当前模型偏差：{fmt(res['deviation'])}（余量 {fmt(res['slack'])}）")
    lines.append(f"- 结论：{'**通过**' if res['pass'] else '**不通过**'}")
    lines.append("")
    lines.append("## 各模型对比")
    lines.append("")
    lines.append("| 模型 | 偏差 | 相对 TASM |")
    lines.append("|---|---:|---:|")
    for k, v in res["all_models"].items():
        lines.append(f"| {k} | {fmt(v)} | {'✅' if v <= res['tasm'] else '❌'} |")
    lines.append("")
    lines.append("## 贡献排序（灵敏度²·T² 占比）")
    lines.append("")
    lines.append("| 贡献 | 占比 |")
    lines.append("|---|---:|")
    contrib = res.get("contribution") or []
    for item in contrib[:8]:
        lines.append(f"| {item.get('id')}（T={item.get('tol')}） | {item.get('share', 0):.1%} |")
    lines.append("")
    if mc:
        lines.append("## Monte Carlo")
        lines.append("")
        lines.append(f"- 采样 {mc.get('n', '?')} 次（seed={mc.get('seed', 0)}），超差率 **{mc.get('over_rate', 0):.4%}**")
        lines.append(f"- 分位：p50={mc.get('p50')}, p95={mc.get('p95')}, p99={mc.get('p99')}")
        lines.append("")
    lines.append("## 口径提醒")
    lines.append("")
    lines.append("- RSS 报合格率必须带修正系数 Cf 与 Zi，否则结论偏乐观；")
    lines.append("- 均值漂移 mi 未声明时，结果落在 WC 与 RSS 之间；")
    lines.append("- 形位公差需按配合面转角（arctan(t/h)）进链，不能按零处理。")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain", help="链 JSON 文件")
    ap.add_argument("--out", default=None, help="输出 Markdown 报告路径")
    ap.add_argument("--mc", type=int, default=0, help="Monte Carlo 采样数（0=不算）")
    a = ap.parse_args()

    path = a.chain if os.path.isabs(a.chain) else os.path.join(os.getcwd(), a.chain)
    if not os.path.exists(path):
        raise SystemExit(f"找不到链文件 {a.chain}")
    d = json.load(open(path, encoding="utf-8"))
    chain = load_chain(d)
    res = evaluate(chain)
    mc = monte_carlo(chain, n=a.mc) if a.mc else None

    print(f"链 {res['chain_id']}  模型 {res['model']}  TASM {fmt(res['tasm'])}")
    print(f"  偏差 {fmt(res['deviation'])}  余量 {fmt(res['slack'])}  -> {'PASS' if res['pass'] else 'FAIL'}")
    print(f"  WC {fmt(res['all_models']['wc'])}  RSS {fmt(res['all_models']['rss'])}  "
          f"修正 RSS {fmt(res['all_models']['rss_corrected'])}")
    if mc:
        print(f"  MC: {mc.get('n')} 次，超差率 {mc.get('over_rate', 0):.4%}")

    if a.out:
        out = a.out if os.path.isabs(a.out) else os.path.join(ROOT, a.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "w", encoding="utf-8").write(build_report(d, chain, res, mc))
        print(f"[ok] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

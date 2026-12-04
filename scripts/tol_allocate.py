# -*- coding: utf-8 -*-
"""L1 公差分配：比例 vs 最小成本（WC / RSS），并回代验证。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from fitspace.allocation import (allocate_min_cost_rss, allocate_min_cost_wc,
                                 allocate_proportional, cost, verify)
from fitspace.tolerance import load_chain

CHAIN = {
    "chain_id": "gearbox_endplay", "model": "wc", "TASM": {"value": 0.30, "rule": "clearance"},
    "components": [
        {"id": "A_housing", "nominal": 40.0, "tol": 0.10, "sign": 1},
        {"id": "B_spacer", "nominal": 12.0, "tol": 0.05, "sign": 1},
        {"id": "C_gear", "nominal": 25.0, "tol": 0.08, "sign": -1},
        {"id": "D_washer", "nominal": 8.0, "tol": 0.06, "sign": -1},
        {"id": "E_cover", "nominal": 15.0, "tol": 0.04, "sign": 1},
    ],
}
# 难度系数：越大 = 越难收紧（成本越高）
B = [1.0, 3.0, 2.0, 1.5, 4.0]
K = 2.0


def main():
    ch = load_chain(CHAIN)
    tasm = ch.tasm
    original = [c.tol for c in ch.components]
    prop = allocate_proportional(ch, tasm)
    mw = allocate_min_cost_wc(ch, tasm, B, K)
    mr = allocate_min_cost_rss(ch, tasm, B, K)

    v0 = verify(ch, tasm, original, "wc")
    vp = verify(ch, tasm, prop, "wc")
    vw = verify(ch, tasm, mw, "wc")
    vr = verify(ch, tasm, mr, "rss")

    c0 = cost(original, ch, None, B, K)
    cp = cost(prop, ch, None, B, K)
    cw = cost(mw, ch, None, B, K)
    cr = cost(mr, ch, None, B, K)

    print(f"TASM = {tasm}  原始 WC = {v0['total']}（{'超差' if not v0['pass'] else '合格'}）")
    print(f"{'环':12} {'原始':>8} {'比例':>8} {'最小成本WC':>12} {'最小成本RSS':>13} {'难度B':>6}")
    for i, c in enumerate(ch.components):
        print(f"{c.id:12} {original[i]:8.4f} {prop[i]:8.4f} {mw[i]:12.4f} {mr[i]:13.4f} {B[i]:6.1f}")
    print(f"{'合计':12} {v0['total']:8.4f} {vp['total']:8.4f} {vw['total']:12.4f} {vr['total']:13.4f}")
    print(f"{'成本':12} {c0:8.3f} {cp:8.3f} {cw:12.3f} {cr:13.3f}")

    out = os.path.join(ROOT, "reports", "tolerance-L1.md")
    lines = ["# 公差分配 L1（比例 vs 最小成本）", "",
             f"- 链：`{ch.chain_id}`，TASM = {tasm}（WC 口径）",
             f"- 原始 WC = {v0['total']} → {'超差' if not v0['pass'] else '合格'}，必须重新分配",
             f"- 成本模型：Ci = Bi / Ti^{K}（Bi 越大越难收紧）",
             "",
             "| 环 | 原始公差 | 比例分配 | 最小成本(WC) | 最小成本(RSS) | 难度 Bi |",
             "|---|---:|---:|---:|---:|---:|"]
    for i, c in enumerate(ch.components):
        lines.append(f"| {c.id} | {original[i]:.4f} | {prop[i]:.4f} | {mw[i]:.4f} | {mr[i]:.4f} | {B[i]:.1f} |")

    lines += ["", f"| 合计 | {v0['total']:.4f} | {vp['total']:.4f} | {vw['total']:.4f} | {vr['total']:.4f} | |",
              f"| 总成本 | {c0:.3f} | {cp:.3f} | {cw:.3f} | {cr:.3f} | |",
              "", "## 验证", "",
              f"- 比例分配回代 WC = {vp['total']}（残差 {vp['residual']}）",
              f"- 最小成本 WC 回代 = {vw['total']}（残差 {vw['residual']}）",
              f"- 最小成本 RSS 回代 = {vr['total']}（残差 {vr['residual']}，RSS 口径）",
              f"- 成本对比（**同为 WC 口径**）：最小成本比比例分配低 **{(1 - cw / cp) * 100:.1f}%**",
              f"- RSS 列不能与 WC 列直接比成本：它允许最坏情况超差（该分配下 WC 合计 = "
              f"{sum(mr):.4f} > TASM {tasm}），是**用统计换成本**，必须声明口径。",
              "", "## 读法", "",
              "- 难度大的环（B 大）被分到**更宽**的公差，难度小的环被收紧；",
              "- 比例分配不看难度，平均收紧，所以总成本更高；",
              "- 所有结果都能用 L0 引擎回代复核（残差为 0）。",
              ""]
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    print(f"\n[ok] {out}")


if __name__ == "__main__":
    main()

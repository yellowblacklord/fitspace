# -*- coding: utf-8 -*-
"""生成候选落地状态表：reports/candidate-status.md。"""
from __future__ import annotations

import glob
import io
import json
import os
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 候选 → 规则
IMPLEMENTED = {
    "CAND-001": "DFM-112", "CAND-009": "ASM-706", "CAND-017": "DFM-113",
    "CAND-101": "ASM-707", "CAND-104": "ASM-708",
    "CAND-201": "DFM-120", "CAND-205": "DFM-121", "CAND-207": "DFM-129",
    "CAND-211": "DFM-130", "CAND-212": "DFM-122", "CAND-216": "DFM-131",
    "CAND-301": "DFM-123", "CAND-302": "DFM-124", "CAND-303": "DFM-125",
    "CAND-304": "DFM-126", "CAND-308": "DFM-127", "CAND-309": "DFM-128",
    "CAND-109": "TOL-312", "CAND-110": "TOL-313",
    "CAND-305": "ASM-709", "CAND-306": "ASM-710", "CAND-307": "ASM-711",
    "CAND-111": "ASM-712", "CAND-210": "DFM-132",
}
REJECTED = {
    "CAND-203": "铸件圆角查表缺表数据",
    "CAND-204": "同上",
}
BATCH = {"CAND-0": "SOP 批次 2", "CAND-1": "OCR 批次", "CAND-2": "手册-工艺批", "CAND-3": "手册-装配批"}


def main():
    rows = []
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "sops", "_candidates", "CAND-*.json"))):
        cid = os.path.basename(f)[:-5]
        try:
            d = json.load(io.open(f, encoding="utf-8"))
        except Exception:
            continue
        status = "✅ 已落地 " + IMPLEMENTED[cid] if cid in IMPLEMENTED else (
            "⏸ 暂缓：" + REJECTED[cid] if cid in REJECTED else "📋 待落地")
        rows.append((cid, d.get("aspect", ""), (d.get("title") or "")[:52], status))
    lines = [
        "# 候选落地状态", "",
        f"> 自动生成 {date.today().isoformat()}；候选共 {len(rows)} 条，"
        f"已落地 {sum(1 for r in rows if r[3].startswith('✅'))} 条。", "",
        "| 候选 | 方面 | 标题 | 状态 |", "|---|---|---|---|",
    ]
    for cid, asp, title, st in rows:
        lines.append(f"| {cid} | {asp} | {title} | {st} |")
    io.open(os.path.join(ROOT, "reports", "candidate-status.md"), "w", encoding="utf-8").write(
        "\n".join(lines))
    print(f"候选 {len(rows)} 条，已落地 {sum(1 for r in rows if r[3].startswith('✅'))} 条")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())

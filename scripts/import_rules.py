# -*- coding: utf-8 -*-
"""把子 agent 的原始产出规范化为 spec/checks 格式，并拆成单条文件。

用法：
  python scripts/import_rules.py spec/checks/draft/_raw-machining.json
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VALID_CAT = {"fit", "manufacturability", "assembly", "clearance", "tolerance"}
VALID_AUTO = {"full", "partial", "manual"}
VALID_CONF = {"high", "medium", "low"}
VALID_SRC = {"video", "handbook", "standard", "expert", "inferred"}


def normalize(r: dict) -> dict:
    out = dict(r)
    # category：工艺名 → manufacturability，原值保留到 process
    orig = str(out.get("category", "")).strip()
    out["process"] = orig
    out["category"] = orig if orig in VALID_CAT else "manufacturability"
    # evidence_required：字符串 → 数组
    ev = out.get("evidence_required")
    if isinstance(ev, str):
        out["evidence_required"] = [s.strip() for s in re.split(r"[；;]", ev) if s.strip()]
    # applies_to：数组 → 主特征 + 全量
    at = out.get("applies_to")
    if isinstance(at, list):
        if not at:
            at = ["unspecified"]
        out["applies_to"] = at[0]
        out["applies_to_all"] = at
    # 枚举兜底
    auto = out.get("automatable")
    if isinstance(auto, bool):
        auto = "partial" if auto else "manual"
    out["automatable"] = auto if auto in VALID_AUTO else "manual"
    out["confidence"] = out.get("confidence") if out.get("confidence") in VALID_CONF else "low"
    s = out.get("source") or {}
    if s.get("type") not in VALID_SRC:
        s["type"] = "inferred"
    out["source"] = s
    return out


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "spec/checks/draft/_raw-machining.json")
    raw = json.load(open(src, encoding="utf-8"))
    if isinstance(raw, dict):
        raw = [raw]
    outdir = os.path.join(os.path.dirname(src))
    n = 0
    for r in raw:
        r = normalize(r)
        p = os.path.join(outdir, f'{r["id"]}.json')
        json.dump(r, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        n += 1
    print(f"[ok] 规范化 {n} 条 → {os.path.relpath(outdir, ROOT)}")


if __name__ == "__main__":
    main()

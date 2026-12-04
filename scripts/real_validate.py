# -*- coding: utf-8 -*-
"""真实零件复验：对每个零件跑全部方面，收集 findings 供人工判断。

用法：
  python scripts\\real_validate.py
输出：
  out/real-validate/results.json  逐条 finding
  reports/real-part-revalidation.md  摘要
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PARTS = [
    "samples/real/AMB2022-01-AMMT-PartCAD.STEP",
    "samples/real/AMB2022-01-AMMT-RecoaterGuideCAD.STEP",
    "samples/real/AMB2022-01-AMMT-PlateLayoutAssy.STEP",
]
ASPECTS = ["general", "cnc", "injection", "sheetmetal", "assembly", "am"]


def run_aspect(part: str, aspect: str) -> dict:
    ctx = {"process": "injection_molding_abs" if aspect == "general" else aspect}
    out = os.path.join(ROOT, "out", "real-validate", f"{os.path.basename(part)}-{aspect}")
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "fitspace_check.py"), part,
           "--aspects", aspect, "--ctx", json.dumps(ctx), "--out", out]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=240)
    except subprocess.TimeoutExpired:
        return {"aspect": aspect, "status": "timeout", "findings": []}
    text = (p.stdout or "") + "\n" + (p.stderr or "")
    findings = []
    for line in text.splitlines():
        m = re.match(r"\s*\[(\w+)\]\s+(\S+)\s+(\S+)\s+(.*)", line)
        if m:
            findings.append({"severity": m.group(1), "rule": m.group(2),
                             "feature": m.group(3), "message": m.group(4).strip()})
    return {"aspect": aspect, "status": "ok" if p.returncode == 0 else f"exit {p.returncode}",
            "findings": findings}


def main():
    results = []
    for part in PARTS:
        for aspect in ASPECTS:
            r = run_aspect(part, aspect)
            r["part"] = part
            results.append(r)
            print(f"{os.path.basename(part):40} {aspect:11} {len(r['findings']):2} 条  {r['status']}")

    out = os.path.join(ROOT, "out", "real-validate", "results.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(results, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[ok] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

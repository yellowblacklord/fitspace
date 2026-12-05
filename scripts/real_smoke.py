# -*- coding: utf-8 -*-
"""真实零件冒烟测试（golden）：固定用例 + 规则命中数基线。

改动检测器后，如果真实零件上的命中规则/数量发生变化 → 失败并给出差异。
这让"真实零件上的行为"变成可回归的契约。

用法：
  python scripts\\real_smoke.py            # 校验
  python scripts\\real_smoke.py --update   # 更新基线
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

GOLDEN = os.path.join(ROOT, "spec", "real-parts.golden.json")

# 固定用例：覆盖 LPBF 单件、导轨、板件装配体；方面选最有代表性的
CASES = [
    ("samples/real/AMB2022-01-AMMT-PartCAD.STEP", "am"),
    ("samples/real/AMB2022-01-AMMT-PartCAD.STEP", "cnc"),
    ("samples/real/AMB2022-01-AMMT-RecoaterGuideCAD.STEP", "am"),
    ("samples/real/AMB2022-01-AMMT-PlateLayoutAssy.STEP", "general"),
    ("samples/real/AMB2022-01-AMMT-PlateLayoutAssy.STEP", "am"),
]


def case_key(part, aspect):
    return f"{os.path.basename(part)}::{aspect}"


def run_case(part, aspect):
    out = os.path.join(ROOT, "out", "real_smoke")
    os.makedirs(out, exist_ok=True)
    ctx = {"process": "injection_molding_abs" if aspect == "general" else aspect}
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "fitspace_check.py"),
           part, "--aspects", aspect, "--ctx", json.dumps(ctx), "--out", out]
    try:
        subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=180)
    except subprocess.TimeoutExpired:
        return {"timeout": True}
    stem = os.path.splitext(os.path.basename(part))[0]
    bundle = os.path.join(out, f"{stem}.bundle.json")
    if not os.path.exists(bundle):
        return {"error": "无 bundle"}
    b = json.load(open(bundle, encoding="utf-8"))
    counts = {}
    for f in b.get("findings", []):
        counts[f["rule"]] = counts.get(f["rule"], 0) + 1
    return {"rules": counts}


def main():
    os.chdir(ROOT)
    update = "--update" in sys.argv
    actual = {}
    for part, aspect in CASES:
        k = case_key(part, aspect)
        actual[k] = run_case(part, aspect)
        print(f"{k:58} {actual[k]}")

    if update:
        json.dump(actual, open(GOLDEN, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"[ok] 基线已写入 {GOLDEN}")
        return 0

    if not os.path.exists(GOLDEN):
        print("缺少基线 spec/real-parts.golden.json（先跑 --update）")
        return 1
    golden = json.load(open(GOLDEN, encoding="utf-8"))
    bad = 0
    for k, want in golden.items():
        got = actual.get(k)
        if got is None:
            print(f"FAIL {k}: 用例缺失")
            bad += 1
            continue
        if got != want:
            print(f"FAIL {k}\n  期望 {want}\n  实际 {got}")
            bad += 1
    print(f"{len(golden)} 个真实零件用例，{bad} 个不一致")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

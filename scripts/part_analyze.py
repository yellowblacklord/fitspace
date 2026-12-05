# -*- coding: utf-8 -*-
"""对任意 STEP/STP 做规模探测 + 指定方面检查。

用法：
  python scripts\\part_analyze.py <file.step> [--aspects general,cnc,assembly] [--timeout 300]

规模规则：
  - 实体数 > 50 时，装配级方面（assembly）默认跳过（会在输出里说明）
  - 实体数 > 300 时，建议只跑 part 级方面（general/cnc/am 等），并提示耗时风险
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from OCP.STEPControl import STEPControl_Reader  # noqa: E402
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID  # noqa: E402
from OCP.TopExp import TopExp_Explorer  # noqa: E402

from fitspace.detectors.topo import shape_bbox  # noqa: E402

MAX_SOLIDS_ASSEMBLY = 50


def probe(path):
    r = STEPControl_Reader()
    if r.ReadFile(path) != 1:  # IFSelect_RetDone == 1
        raise RuntimeError("STEP 读取失败")
    r.TransferRoots()
    s = r.OneShape()
    n = f = 0
    exp = TopExp_Explorer(s, TopAbs_SOLID)
    while exp.More():
        n += 1
        exp.Next()
    exp = TopExp_Explorer(s, TopAbs_FACE)
    while exp.More():
        f += 1
        exp.Next()
    bb = shape_bbox(s)
    return {"solids": n, "faces": f, "bbox": [round(x, 1) for x in bb] if bb else None}


def run_aspect(path, aspect, timeout):
    ctx = {"process": "injection_molding_abs" if aspect == "general" else aspect}
    out = os.path.join(ROOT, "out", "part_analyze", aspect)
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "fitspace_check.py"),
           os.path.abspath(path), "--aspects", aspect, "--ctx", json.dumps(ctx), "--out", out]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"aspect": aspect, "status": "timeout", "findings": []}
    text = (p.stdout or "")
    findings = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and "] " in line:
            try:
                sev, rest = line[1:].split("] ", 1)
                rule, msg = rest.split(" ", 1)
                findings.append({"severity": sev, "rule": rule, "message": msg})
            except ValueError:
                continue
    return {"aspect": aspect, "status": "ok" if p.returncode == 0 else f"exit {p.returncode}",
            "findings": findings}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--aspects", default="general,cnc,assembly,am")
    ap.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args()

    info = probe(a.step)
    print(f"文件 {os.path.basename(a.step)}")
    print(f"  实体 {info['solids']}  面 {info['faces']}  bbox {info['bbox']}")

    aspects = [x.strip() for x in a.aspects.split(",") if x.strip()]
    results = []
    for asp in aspects:
        if asp == "assembly" and info["solids"] > MAX_SOLIDS_ASSEMBLY:
            print(f"  [skip] assembly：{info['solids']} 个实体超过装配级上限 {MAX_SOLIDS_ASSEMBLY}")
            results.append({"aspect": asp, "status": "skipped (too many solids)", "findings": []})
            continue
        r = run_aspect(a.step, asp, a.timeout)
        results.append(r)
        print(f"  {asp:12} {len(r['findings']):2} 条  {r['status']}")
        for f in r["findings"][:6]:
            print(f"    [{f['severity']}] {f['rule']:9} {f['message'][:100]}")

    out = os.path.join(ROOT, "out", "part_analyze",
                       f"{os.path.splitext(os.path.basename(a.step))[0]}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({"file": os.path.basename(a.step), "info": info, "results": results},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[ok] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

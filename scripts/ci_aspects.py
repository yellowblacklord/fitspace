# -*- coding: utf-8 -*-
"""方面级 CI：整个方面一起跑，验证
  1) 违规样例能被本方面命中
  2) 合格样例不被本方面误报
  3) 同方面其他规则的额外命中（作为告警输出）
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def load_json(p):
    return json.load(open(p, encoding="utf-8"))


CTX = {
    "general": '{"process":"injection_molding_abs"}',
    "cnc": '{"process":"cnc"}',
    "injection": '{"process":"injection"}',
    "sheetmetal": '{"process":"sheetmetal"}',
    "assembly": '{"process":"assembly"}',
    "tolerance": '{"process":"tolerance"}',
    "am": '{"process":"am"}',
}


def run_check(step, aspect, ctx="{}"):
    out = os.path.join(ROOT, "out", "ci_aspects")
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "fitspace_check.py"),
           step, "--aspects", aspect, "--out", out, "--ctx", ctx]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    stem = os.path.splitext(os.path.basename(step))[0]
    bundle = os.path.join(out, f"{stem}.bundle.json")
    if not os.path.exists(bundle):
        return None
    return load_json(bundle)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="把「额外命中」也视为失败（样例隔离）")
    args = ap.parse_args()
    spec = load_json(os.path.join(ROOT, "spec", "checks", "aspects.json"))
    total = 0
    bad = 0
    warn = 0

    for asp in spec["aspects"]:
        aid = asp["id"]
        rows = []
        for rid in asp["rules"]:
            rule = None
            for d in ("spec/checks", "spec/checks/draft"):
                p = os.path.join(ROOT, d, f"{rid}.json")
                if os.path.exists(p):
                    rule = load_json(p)
                    break
            if not rule or not rule.get("samples"):
                continue
            for kind, expect in (("violating", True), ("passing", False)):
                step = os.path.join(ROOT, rule["samples"][kind])
                if not os.path.exists(step):
                    rows.append((rid, kind, "SKIP", "样例缺失"))
                    continue
                b = run_check(step, aid, CTX.get(aid, "{}"))
                if b is None:
                    rows.append((rid, kind, "FAIL", "无 bundle"))
                    bad += 1
                    total += 1
                    continue
                ids = [f["rule"] for f in b["findings"]]
                hit = rid in ids
                ok = hit == expect
                extras = sorted(set(ids) - {rid})
                total += 1
                if not ok:
                    bad += 1
                if extras:
                    warn += 1
                rows.append((rid, kind, "PASS" if ok else "FAIL",
                             f"额外: {','.join(extras)}" if extras else ""))
        if rows:
            print(f"== {aid} ({asp['name']}) ==")
            for rid, kind, st, note in rows:
                print(f"  {st:4} {rid:10} {kind:10} {note}")
    print(f"\n{total} 次方面级检查，{bad} 失败，{warn} 次有额外命中（告警）")
    if args.strict and warn:
        print("strict 模式：额外命中视为失败")
        return 1
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

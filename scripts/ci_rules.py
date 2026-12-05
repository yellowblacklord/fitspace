# -*- coding: utf-8 -*-
"""规则 CI：对所有带 samples 的规则跑「违规必中 / 合格为零」。

用法：python scripts/ci_rules.py
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


import check_rule as _cr  # noqa: E402


def main():
    rules = []
    for d in ("spec/checks", "spec/checks/draft"):
        for f in glob.glob(os.path.join(ROOT, d, "*.json")):
            if os.path.basename(f).startswith("_"):
                continue
            try:
                r = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            if isinstance(r, dict) and r.get("id") and r.get("samples"):
                rules.append(r)

    if not rules:
        print("没有带样例的规则")
        return 0

    bad = 0
    for r in rules:
        rid = r["id"]
        # 按规则声明的 scope 传工艺上下文，否则阈值会走默认值
        proc = (r.get("scope") or {}).get("process") or r.get("aspect")
        ctx = json.dumps({"process": proc} if proc else {})
        for kind, expect in (("violating", "1"), ("passing", "0")):
            p = r["samples"].get(kind)
            if not p:
                continue
            step = os.path.join(ROOT, p)
            if not os.path.exists(step):
                print(f"SKIP {rid:10} {kind:10} 样例缺失 {p}")
                bad += 1
                continue
            try:
                findings = _cr.run_one(r, step, json.loads(ctx), write_outputs=False)
            except Exception as e:
                print(f"FAIL {rid:10} {kind:10} 异常 {type(e).__name__}: {e}")
                bad += 1
                continue
            n = len(findings or [])
            want = int(expect)
            ok = n == want
            print(f"{'PASS' if ok else 'FAIL'} {rid:10} {kind:10} expect={expect}")
            if not ok:
                bad += 1
                print(f"  实际 {n} 条")

    print(f"\n{len(rules)} 条规则 × 2 个样例，{bad} 个失败")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

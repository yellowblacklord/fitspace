# -*- coding: utf-8 -*-
"""统一 CI 入口：规则格式 + 逐规则 + 方面级（严格）。

用法：python scripts/ci.py [--skip-aspects]
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def run(label, args):
    print(f"\n=== {label} ===")
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    tail = (r.stdout or "").strip().splitlines()[-6:]
    for line in tail:
        print("  " + line)
    if r.returncode != 0:
        print(f"  [FAIL] {label}（exit {r.returncode}）")
        err = (r.stderr or "").strip().splitlines()[-5:]
        for line in err:
            print("  ! " + line)
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-aspects", action="store_true")
    a = ap.parse_args()

    steps = [
        ("规则格式（核心）", [os.path.join(ROOT, "scripts", "check_spec_validate.py")]),
        ("规则格式（草稿）", [os.path.join(ROOT, "scripts", "check_spec_validate.py"),
                              "--dir", "spec/checks/draft"]),
        ("逐规则 CI", [os.path.join(ROOT, "scripts", "ci_rules.py")]),
    ]
    steps.append(("真实零件冒烟（golden）",
                  [os.path.join(ROOT, "scripts", "real_smoke.py")]))
    steps.append(("MCP 服务冒烟",
                  [os.path.join(ROOT, "scripts", "test_mcp.py")]))
    if not a.skip_aspects:
        steps.append(("方面级 CI（严格）", [os.path.join(ROOT, "scripts", "ci_aspects.py"), "--strict"]))

    results = [(label, run(label, args)) for label, args in steps]
    print("\n=== 汇总 ===")
    for label, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    bad = sum(1 for _, ok in results if not ok)
    print(f"\n{len(results)} 项，{bad} 失败")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

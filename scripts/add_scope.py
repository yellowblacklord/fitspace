# -*- coding: utf-8 -*-
"""给规则加 scope（工艺域），防止跨工艺误用。

scope.process: cnc / injection / sheetmetal / assembly / tolerance
"""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROC = {"cnc": "cnc", "injection": "injection", "sheetmetal": "sheetmetal",
        "assembly": "assembly", "tolerance": "tolerance"}


def main():
    n = 0
    for d in ("spec/checks", "spec/checks/draft"):
        for f in glob.glob(os.path.join(ROOT, d, "*.json")):
            b = os.path.basename(f)
            if b.startswith("_") or b in ("packs.json", "aspects.json"):
                continue
            r = json.load(open(f, encoding="utf-8"))
            if not isinstance(r, dict) or "id" not in r:
                continue
            asp = r.get("aspect")
            if asp in PROC:
                r["scope"] = {"process": PROC[asp]}
            else:
                r.pop("scope", None)   # general：不限工艺
            json.dump(r, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            n += 1
    print(f"[ok] scope 已写入 {n} 条规则")


if __name__ == "__main__":
    main()

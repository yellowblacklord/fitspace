# -*- coding: utf-8 -*-
"""fits 模块自测：解析、IT 值、配合性质。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from fitspace import fits


def main():
    ok = True
    cases = [
        ("H7/g6", "H", 7, "g", 6),
        ("Φ20H7/g6", "H", 7, "g", 6),
        ("H8/f7", "H", 8, "f", 7),
        ("H7", "H", 7, None, None),
        ("h6", None, None, None, None),  # 只有轴：本解析器要求孔在前，见下
    ]
    for text, hl, hg, sl, sg in cases:
        try:
            p = fits.parse_fit(text)
        except ValueError:
            p = None
        if p is None:
            if text == "h6":
                continue  # 允许失败：只有轴时请写成 "H?/h6" 形式或直接用 letter_family
            print("FAIL parse", text)
            ok = False
            continue
        if (p["hole_letter"], p["hole_grade"]) != (hl, hg):
            print("FAIL hole", text, p)
            ok = False

    checks = [
        (20, 7, 21.0),
        (50, 6, 16.0),
        (3, 7, 10.0),
        (500, 11, 400.0),
        (0.5, 5, 4.0),
    ]
    for dia, g, want in checks:
        got = fits.it_um(dia, g)
        if abs(got - want) > 1e-9:
            print(f"FAIL it_um D={dia} IT{g}: {got} != {want}")
            ok = False

    nat = {
        "H7/g6": "clearance",
        "H7/p6": "interference",
        "H7/k6": "transition",
        "H8/f7": "clearance",
        "H6/r5": "interference",
    }
    for spec, want in nat.items():
        got = fits.nature(spec)
        if got != want:
            print(f"FAIL nature {spec}: {got} != {want}")
            ok = False

    print("fits 自测:", "全部通过" if ok else "有失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

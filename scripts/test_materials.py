# -*- coding: utf-8 -*-
"""材料库自测：同一几何，不同材料得到不同判定。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from fitspace import evaluators
from fitspace.detectors import run as run_det


def load_rule(rid):
    for d in ("spec/checks", "spec/checks/draft"):
        p = os.path.join(ROOT, d, f"{rid}.json")
        if os.path.exists(p):
            return json.load(open(p, encoding="utf-8"))
    raise FileNotFoundError(rid)


def main():
    ok = True

    # 1) 最小壁厚：1.3mm 板，ABS 下限 1.2（通过）vs PC 下限 1.5（不通过）
    rule = load_rule("DFM-003")
    plate = BRepPrimAPI_MakeBox(60, 60, 1.3).Shape()
    feats = run_det("wall.thickness", plate, {})
    for mat, expect in (("abs", 0), ("pc", 1)):
        fs = evaluators.run("min_wall_thickness", feats, rule,
                            {"process": "injection", "material": mat})
        print(f"wall 1.3mm / {mat:4} -> findings={len(fs)}")
        ok &= len(fs) == expect

    # 2) 最小孔径：D0.55 孔，316L 下限 0.5（通过）vs Ti64 下限 0.6（不通过）
    rule = load_rule("AM-603")
    plate = BRepPrimAPI_MakeBox(40, 40, 5).Shape()
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 20, -1), gp_Dir(0, 0, 1)), 0.275, 7).Shape()
    shape = BRepAlgoAPI_Cut(plate, hole).Shape()
    feats = run_det("hole.detect", shape, {"min_diameter": 0.1})
    for mat, expect in (("ss316l", 0), ("ti64", 1)):
        fs = evaluators.run("min_hole_diameter", feats, rule,
                            {"process": "am", "material": mat})
        print(f"hole D0.55 / {mat:6} -> findings={len(fs)}")
        ok &= len(fs) == expect

    print("\n结果:", "全部通过" if ok else "有失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

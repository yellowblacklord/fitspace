# -*- coding: utf-8 -*-
"""motion.interference 自测：旋转 / 直线，各一组通过/不通过。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from OCP.BRep import BRep_Builder
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.TopoDS import TopoDS_Compound
from OCP.gp import gp_Pnt

from fitspace.detectors import run


def comp(items):
    c = TopoDS_Compound()
    b = BRep_Builder()
    b.MakeCompound(c)
    for s in items:
        b.Add(c, s)
    return c


def check(shape, motion):
    feats = run("motion.interference", shape, {"motion": motion})
    s = [f for f in feats if f.type == "motion.summary"][0].measurements
    return s


def main():
    ok = True

    # ---- 旋转：翻转板撞凸台 / 不撞 ----
    base = BRepPrimAPI_MakeBox(40, 40, 10).Shape()
    flap = BRepPrimAPI_MakeBox(gp_Pnt(20, 18, 10), 50, 4, 2).Shape()
    rev = {"part_center": [45, 20, 11], "type": "revolute",
           "axis_point": [20, 20, 0], "axis_dir": [0, 0, 1],
           "range_deg": [0, 90], "steps": 19}
    s = check(comp([base, flap, BRepPrimAPI_MakeBox(gp_Pnt(35, 35, 10), 10, 10, 10).Shape()]), rev)
    print(f"rev-blocked  type={s.get('motion_type')} hits={s.get('hits')} worst={s.get('worst_pose')}{s.get('worst_unit')}")
    ok &= s.get("hits", 0) > 0
    s = check(comp([base, flap, BRepPrimAPI_MakeBox(gp_Pnt(75, 10, 10), 10, 10, 10).Shape()]), rev)
    print(f"rev-ok       hits={s.get('hits')}")
    ok &= s.get("hits", 0) == 0

    # ---- 直线：滑块撞挡块 / 不撞 ----
    rail = BRepPrimAPI_MakeBox(100, 40, 10).Shape()
    slider = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 10), 20, 20, 20).Shape()
    lin = {"part_center": [20, 20, 20], "type": "prismatic",
           "axis_point": [0, 0, 0], "axis_dir": [1, 0, 0],
           "range_mm": [0, 50], "steps": 11}
    s = check(comp([rail, slider, BRepPrimAPI_MakeBox(gp_Pnt(60, 10, 10), 10, 20, 20).Shape()]), lin)
    print(f"lin-blocked  type={s.get('motion_type')} hits={s.get('hits')} worst={s.get('worst_pose')}{s.get('worst_unit')}")
    ok &= s.get("hits", 0) > 0
    s = check(comp([rail, slider, BRepPrimAPI_MakeBox(gp_Pnt(100, 10, 10), 10, 20, 20).Shape()]), lin)
    print(f"lin-ok       hits={s.get('hits')}")
    ok &= s.get("hits", 0) == 0

    print("\n结果:", "全部通过" if ok else "有失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

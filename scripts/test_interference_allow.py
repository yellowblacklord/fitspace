# -*- coding: utf-8 -*-
"""interference 容差/压配合声明自测。"""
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


def summary(shape, params):
    feats = run("assembly.interference", shape, params)
    s = [f for f in feats if f.type == "interference.summary"][0].measurements
    allowed = [f for f in feats if f.type == "interference_allowed"]
    return s, len(allowed)


def main():
    ok = True
    a = BRepPrimAPI_MakeBox(40, 40, 40).Shape()
    # B 与 A 重叠 1mm（约 400mm³）
    b = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 39), 20, 20, 20).Shape()
    shape = comp([a, b])

    s, n_allowed = summary(shape, {})
    print(f"默认          干涉 {s['interferences']} 允许 {n_allowed}")
    ok &= s["interferences"] == 1 and n_allowed == 0

    s, n_allowed = summary(shape, {"interference_allow_pairs": [[0, 1]]})
    print(f"声明压配合    干涉 {s['interferences']} 允许 {n_allowed}")
    ok &= s["interferences"] == 0 and n_allowed == 1

    s, n_allowed = summary(shape, {"interference_allow_mm3": 1000})
    print(f"容差 1000mm³  干涉 {s['interferences']} 允许 {n_allowed}")
    ok &= s["interferences"] == 0

    s, n_allowed = summary(shape, {"interference_allow_mm3": 100})
    print(f"容差 100mm³   干涉 {s['interferences']} 允许 {n_allowed}")
    ok &= s["interferences"] == 1

    print("\n结果:", "全部通过" if ok else "有失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

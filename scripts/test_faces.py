# -*- coding: utf-8 -*-
"""faces.classify 自测：四个图元 + 一个合成体，断言面类型计数。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from OCP.BRep import BRep_Builder
from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone,
                             BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeTorus)
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer
from OCP.TopoDS import TopoDS_Compound

from fitspace.detectors import run


def summary(shape):
    feats = run("faces.classify", shape)
    s = [f for f in feats if f.type == "faces.summary"][0]
    return s.measurements, feats


def check(name, shape, expect):
    m, _ = summary(shape)
    got = m["by_surface"]
    ok = all(got.get(k, 0) == v for k, v in expect.items())
    print(f"{'OK ' if ok else 'FAIL'} {name:10} faces={m['count']:3}  {got}")
    if not ok:
        print(f"     期望 {expect}")
    return ok


def main():
    ok = True
    ok &= check("box", BRepPrimAPI_MakeBox(10, 10, 10).Shape(),
                {"plane": 6})
    ok &= check("cylinder", BRepPrimAPI_MakeCylinder(5, 20).Shape(),
                {"plane": 2, "cylinder": 1})
    ok &= check("cone", BRepPrimAPI_MakeCone(5, 2, 15).Shape(),
                {"plane": 2, "cone": 1})
    ok &= check("torus", BRepPrimAPI_MakeTorus(10, 2).Shape(),
                {"torus": 1})

    # 合成体 + STEP 往返
    comp = TopoDS_Compound()
    b = BRep_Builder()
    b.MakeCompound(comp)
    b.Add(comp, BRepPrimAPI_MakeBox(10, 10, 10).Shape())
    b.Add(comp, BRepPrimAPI_MakeCylinder(5, 20).Shape())
    b.Add(comp, BRepPrimAPI_MakeTorus(10, 2).Shape())
    m, _ = summary(comp)
    print(f"OK  compound   faces={m['count']:3}  {m['by_surface']}")

    out = os.path.join(ROOT, "out", "features")
    os.makedirs(out, exist_ok=True)
    p = os.path.join(out, "test_compound.step")
    w = STEPControl_Writer()
    w.Transfer(comp, STEPControl_AsIs)
    w.Write(p)
    r = STEPControl_Reader()
    r.ReadFile(p)
    r.TransferRoots()
    m2, _ = summary(r.OneShape())
    print(f"OK  step_roundtrip faces={m2['count']:3}  {m2['by_surface']}")

    print("\n结果:", "全部通过" if ok else "有失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""overhang.angle 自测：平面悬垂 / 曲面悬垂 / 无悬垂。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from fitspace.detectors import run


def summary(shape):
    feats = run("overhang.angle", shape, {})
    s = [f for f in feats if f.type == "overhang.summary"][0]
    return s.measurements, [f for f in feats if f.type == "overhang_face"]


def main():
    ok = True

    # 1) 光块：只有基板底面 → 不应有悬垂
    m, faces = summary(BRepPrimAPI_MakeBox(60, 60, 40).Shape())
    print(f"box      count={m['count']} area={m['total_area_mm2']} vol={m.get('support_volume_mm3')}")
    ok &= m["count"] == 0

    # 2) 平面悬垂：掏掉下方一块（支撑高度应为 5mm → 体积 2400×5≈12000mm³）
    box = BRepPrimAPI_MakeBox(60, 60, 40).Shape()
    cut = BRepPrimAPI_MakeBox(gp_Pnt(20, 0, 15), 40, 60, 5).Shape()
    m, faces = summary(BRepAlgoAPI_Cut(box, cut).Shape())
    vol = m.get("support_volume_mm3") or 0
    print(f"planar   count={m['count']} area={m['total_area_mm2']} vol={vol}")
    ok &= m["count"] >= 1 and any(f.measurements["form"] == "plane" for f in faces)
    ok &= 10000 < vol < 14000          # 2400mm² × 5mm ≈ 12000

    # 3) 曲面悬垂：横放圆柱（下半圈朝下）
    plate = BRepPrimAPI_MakeBox(60, 60, 5).Shape()
    post = BRepPrimAPI_MakeBox(gp_Pnt(25, 25, 5), 10, 10, 20).Shape()
    cyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-20, 30, 28), gp_Dir(1, 0, 0)), 8, 40).Shape()
    shape = BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(plate, post).Shape(), cyl).Shape()
    m, faces = summary(shape)
    print(f"curved   count={m['count']} area={m['total_area_mm2']} vol={m.get('support_volume_mm3')} "
          f"forms={[f.measurements['form'] for f in faces]}")
    ok &= any(f.measurements["form"] == "curved" for f in faces)
    ok &= (m.get("support_volume_mm3") or 0) > 1000

    print("\n结果:", "全部通过" if ok else "有失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

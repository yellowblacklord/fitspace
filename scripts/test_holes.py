# -*- coding: utf-8 -*-
"""hole.detect 自测：通孔 / 盲孔 / 轴（不应识别为孔）。"""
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

from fitspace.detectors import run


def cut(box, ax, r, h):
    return BRepAlgoAPI_Cut(box, BRepPrimAPI_MakeCylinder(ax, r, h).Shape()).Shape()


def show(tag, feats):
    holes = [f for f in feats if f.type == "hole"]
    bosses = [f for f in feats if f.type == "boss"]
    print(f"{tag}: holes={len(holes)} bosses={len(bosses)}")
    for h in holes:
        m = h.measurements
        print(f"   {h.id} D={m['diameter_mm']} depth={m['depth_mm']} blind={m['blind']} steps={m['steps']}")
    return holes, bosses


def main():
    ok = True
    box = BRepPrimAPI_MakeBox(50, 50, 10).Shape()

    # 通孔 D8
    th = cut(box, gp_Ax2(gp_Pnt(25, 25, -5), gp_Dir(0, 0, 1)), 4, 20)
    holes, _ = show("through", run("hole.detect", th))
    cond = len(holes) == 1 and abs(holes[0].measurements["diameter_mm"] - 8) < 1e-3 \
        and not holes[0].measurements["blind"]
    print("   PASS" if cond else "   FAIL"); ok &= cond

    # 盲孔 D8 深8（从顶面往下 8）
    bl = cut(box, gp_Ax2(gp_Pnt(25, 25, 2), gp_Dir(0, 0, 1)), 4, 8.01)
    holes, _ = show("blind", run("hole.detect", bl))
    cond = len(holes) == 1 and holes[0].measurements["blind"] \
        and abs(holes[0].measurements["depth_mm"] - 8) < 0.2
    print("   PASS" if cond else "   FAIL"); ok &= cond

    # 实心圆柱：应是 boss 不是 hole
    shaft = BRepPrimAPI_MakeCylinder(5, 20).Shape()
    holes, bosses = show("shaft", run("hole.detect", shaft))
    cond = len(holes) == 0 and len(bosses) == 1
    print("   PASS" if cond else "   FAIL"); ok &= cond

    print("\n结果:", "全部通过" if ok else "有失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

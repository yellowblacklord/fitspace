# -*- coding: utf-8 -*-
"""生成规则的正反样例（参数化，不手搓）。

用法：python scripts/make_sample.py --rule DFM-101
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone,
                             BRepPrimAPI_MakeCylinder)
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt


def blind_hole(diameter: float, depth: float, block_h: float | None = None,
               block_xy: float = 60.0):
    """一块板，从顶面钻一个盲孔（底部留料）。"""
    h = block_h or (depth + 20.0)
    box = BRepPrimAPI_MakeBox(block_xy, block_xy, h).Shape()
    ax = gp_Ax2(gp_Pnt(block_xy / 2, block_xy / 2, h - depth), gp_Dir(0, 0, 1))
    cyl = BRepPrimAPI_MakeCylinder(ax, diameter / 2.0, depth + 5.0).Shape()
    return BRepAlgoAPI_Cut(box, cyl).Shape()


def write_step(shape, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    w = STEPControl_Writer()
    w.Transfer(shape, STEPControl_AsIs)
    w.Write(path)


def make_dfm_101():
    base = os.path.join(ROOT, "samples", "DFM-101")
    # 违规：D8 × 90mm 盲孔，L/D = 11.25 > 8
    write_step(blind_hole(8.0, 90.0, 100.0), os.path.join(base, "bad.step"))
    # 合格：D8 × 30mm，L/D = 3.75
    write_step(blind_hole(8.0, 30.0, 40.0), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfa_209():
    base = os.path.join(ROOT, "samples", "DFA-209")
    # 违规：1.9mm 薄板（厚度 ≤2）
    write_step(BRepPrimAPI_MakeBox(60, 60, 1.9).Shape(), os.path.join(base, "bad.step"))
    # 合格：3mm 板
    write_step(BRepPrimAPI_MakeBox(60, 60, 3.0).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def _vertical_edges(shape):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    cast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    out, exp = [], TopExp_Explorer(shape, TopAbs_EDGE)
    while exp.More():
        e = cast(exp.Current())
        c = BRepAdaptor_Curve(e)
        p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if abs(p0.X() - p1.X()) < 1e-6 and abs(p0.Y() - p1.Y()) < 1e-6 \
                and abs(p0.Z() - p1.Z()) > 1e-6:
            out.append(e)
        exp.Next()
    return out


def _filleted_box(radius: float):
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    box = BRepPrimAPI_MakeBox(40, 40, 20).Shape()
    mk = BRepFilletAPI_MakeFillet(box)
    for e in _vertical_edges(box):
        mk.Add(radius, e)
    mk.Build()
    return mk.Shape()


def make_dfm_110():
    base = os.path.join(ROOT, "samples", "DFM-110")
    # 违规：R1.7（不在标准系列）
    write_step(_filleted_box(1.7), os.path.join(base, "bad.step"))
    # 合格：R2.0（标准）
    write_step(_filleted_box(2.0), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_103():
    base = os.path.join(ROOT, "samples", "DFM-103")
    # 违规：D6 孔中心距边 5mm → 韧带 2mm < 1.0D
    b = BRepPrimAPI_MakeBox(60, 60, 6).Shape()
    c = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(5, 30, -1), gp_Dir(0, 0, 1)), 3, 10).Shape()
    write_step(BRepAlgoAPI_Cut(b, c).Shape(), os.path.join(base, "bad.step"))
    # 合格：孔在中心 → 韧带 27mm ≥ 1.5D
    c2 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(30, 30, -1), gp_Dir(0, 0, 1)), 3, 10).Shape()
    write_step(BRepAlgoAPI_Cut(b, c2).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_102():
    base = os.path.join(ROOT, "samples", "DFM-102")
    # 违规：30° 斜面 + 竖直孔（孔口与轴线夹角 30°）
    import math
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax1, gp_Trsf, gp_Vec

    box = BRepPrimAPI_MakeBox(60, 60, 30).Shape()
    # 切割体取「平面上方」：绕 Y 转 30° 后整体在 z>0 一侧
    cutter = BRepPrimAPI_MakeBox(gp_Pnt(-100, -100, 0), 200, 200, 100).Shape()
    tr = gp_Trsf(); tr.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), math.radians(30))
    cutter = BRepBuilderAPI_Transform(cutter, tr, True).Shape()
    tr2 = gp_Trsf(); tr2.SetTranslation(gp_Vec(30, 0, 30))
    cutter = BRepBuilderAPI_Transform(cutter, tr2, True).Shape()
    wedge = BRepAlgoAPI_Cut(box, cutter).Shape()
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(45, 30, -1), gp_Dir(0, 0, 1)), 3, 50).Shape()
    write_step(BRepAlgoAPI_Cut(wedge, hole).Shape(), os.path.join(base, "bad.step"))

    # 合格：平板 + 竖直孔（孔口垂直于轴线）
    plate = BRepPrimAPI_MakeBox(60, 60, 20).Shape()
    hole2 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(30, 30, -1), gp_Dir(0, 0, 1)), 3, 30).Shape()
    write_step(BRepAlgoAPI_Cut(plate, hole2).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfa_210():
    import math
    base = os.path.join(ROOT, "samples", "DFA-210")
    for name, pocket in (("bad", 30.0), ("ok", 50.0)):
        block = BRepPrimAPI_MakeBox(80, 80, 40).Shape()
        p = BRepPrimAPI_MakeBox(gp_Pnt(40 - pocket / 2, 40 - pocket / 2, 25),
                                pocket, pocket, 15).Shape()
        s = BRepAlgoAPI_Cut(block, p).Shape()
        hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(40, 40, 0), gp_Dir(0, 0, 1)), 3, 25).Shape()
        s = BRepAlgoAPI_Cut(s, hole).Shape()
        # 合规倒角（宽 0.8 ≥ 0.1D，30° < 45°），避免触发 DFA-204
        r2 = 3.0 + 0.8 * math.tan(math.radians(30))
        cone = BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(40, 40, 24.2), gp_Dir(0, 0, 1)), 3.0, r2, 0.8).Shape()
        s = BRepAlgoAPI_Cut(s, cone).Shape()
        write_step(s, os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfa_204():
    import math
    base = os.path.join(ROOT, "samples", "DFA-204")
    for name, w, ang in (("bad", 0.5, 45.0), ("ok", 1.0, 30.0)):
        block = BRepPrimAPI_MakeBox(40, 40, 10).Shape()
        hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 20, -1), gp_Dir(0, 0, 1)), 4, 12).Shape()
        s = BRepAlgoAPI_Cut(block, hole).Shape()
        r2 = 4.0 + w * math.tan(math.radians(ang))
        cone = BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(20, 20, 10 - w), gp_Dir(0, 0, 1)), 4.0, r2, w).Shape()
        write_step(BRepAlgoAPI_Cut(s, cone).Shape(), os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_003():
    base = os.path.join(ROOT, "samples", "DFM-003")
    # 违规：0.8mm 薄板（注塑 ABS 下限 1.2）
    write_step(BRepPrimAPI_MakeBox(60, 60, 0.8).Shape(), os.path.join(base, "bad.step"))
    # 合格：2.0mm 板
    write_step(BRepPrimAPI_MakeBox(60, 60, 2.0).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def _rect_wire(w, h, z):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
    poly = BRepBuilderAPI_MakePolygon()
    for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        poly.Add(gp_Pnt(x, y, z))
    poly.Close()
    return poly.Wire()


def make_pla_403():
    import math
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    base = os.path.join(ROOT, "samples", "PLA-403")
    # 违规：直壁盒子（拔模 0°）
    write_step(BRepPrimAPI_MakeBox(40, 40, 20).Shape(), os.path.join(base, "bad.step"))
    # 合格：1.5° 拔模的锥台
    grow = 2.0 * math.tan(math.radians(1.5)) * 20.0
    loft = BRepOffsetAPI_ThruSections(True)
    loft.AddWire(_rect_wire(40, 40, 0))
    loft.AddWire(_rect_wire(40 + grow, 40 + grow, 20))
    loft.Build()
    write_step(loft.Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_shm_502():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    base = os.path.join(ROOT, "samples", "SHM-502")

    for name, hx in (("bad", 6.0), ("ok", 18.0)):
        b1 = BRepPrimAPI_MakeBox(60, 30, 1.5).Shape()
        b2 = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), 1.5, 30, 30).Shape()
        s = BRepAlgoAPI_Fuse(b1, b2).Shape()

        mk = BRepFilletAPI_MakeFillet(s)
        exp = TopExp_Explorer(s, TopAbs_EDGE)
        done = False
        while exp.More():
            e = ecast(exp.Current())
            c = BRepAdaptor_Curve(e)
            p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
            if (abs(p0.X() - 1.5) < 1e-6 and abs(p1.X() - 1.5) < 1e-6
                    and abs(p0.Z() - 1.5) < 1e-6 and abs(p1.Z() - 1.5) < 1e-6):
                mk.Add(1.5, e)
                done = True
                break
            exp.Next()
        if done:
            mk.Build()
            s = mk.Shape()

        hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(hx, 15, -1), gp_Dir(0, 0, 1)), 2, 5).Shape()
        s = BRepAlgoAPI_Cut(s, hole).Shape()
        write_step(s, os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_shm_503():
    base = os.path.join(ROOT, "samples", "SHM-503")
    for name, d in (("bad", 2.0), ("ok", 4.0)):
        plate = BRepPrimAPI_MakeBox(60, 60, 2.0).Shape()
        hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(30, 30, -1), gp_Dir(0, 0, 1)),
                                        d / 2, 4).Shape()
        write_step(BRepAlgoAPI_Cut(plate, hole).Shape(), os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_107():
    base = os.path.join(ROOT, "samples", "DFM-107")
    # 违规：D10 × 300（L/D=30，无中心孔）
    write_step(BRepPrimAPI_MakeCylinder(5, 300).Shape(), os.path.join(base, "bad.step"))
    # 合格：D10 × 50（L/D=5）
    write_step(BRepPrimAPI_MakeCylinder(5, 50).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_105():
    base = os.path.join(ROOT, "samples", "DFM-105")
    box = BRepPrimAPI_MakeBox(60, 60, 30).Shape()
    # 侧面横向槽：x -1..10, y 20..30, z 10..15 → 槽顶/槽壁从上下都不可达
    slot = BRepPrimAPI_MakeBox(gp_Pnt(-1, 20, 10), 11, 10, 5).Shape()
    write_step(BRepAlgoAPI_Cut(box, slot).Shape(), os.path.join(base, "bad.step"))
    write_step(box, os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rule", default="DFM-101")
    a = ap.parse_args()
    builders = {"DFM-101": make_dfm_101, "DFA-209": make_dfa_209,
                "DFM-110": make_dfm_110, "DFM-103": make_dfm_103,
                "DFM-102": make_dfm_102, "DFA-210": make_dfa_210,
                "DFA-204": make_dfa_204, "DFM-003": make_dfm_003,
                "PLA-403": make_pla_403, "SHM-502": make_shm_502,
                "SHM-503": make_shm_503, "DFM-107": make_dfm_107,
                "DFM-105": make_dfm_105}
    fn = builders.get(a.rule)
    if not fn:
        print("暂不支持该规则"); return 1
    fn()
    return 0


if __name__ == "__main__":
    sys.exit(main())

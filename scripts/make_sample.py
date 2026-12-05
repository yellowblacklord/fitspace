# -*- coding: utf-8 -*-
"""生成规则的正反样例（参数化，不手搓）。

用法：python scripts/make_sample.py --rule DFM-101
"""
import argparse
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


def make_am_601():
    base = os.path.join(ROOT, "samples", "AM-601")
    box = BRepPrimAPI_MakeBox(60, 60, 40).Shape()
    # 掏掉下方一块，形成朝下悬垂面（z=20，x 20..60）
    cut = BRepPrimAPI_MakeBox(gp_Pnt(20, 0, 15), 40, 60, 5).Shape()
    write_step(BRepAlgoAPI_Cut(box, cut).Shape(), os.path.join(base, "bad.step"))
    write_step(box, os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_am_602():
    base = os.path.join(ROOT, "samples", "AM-602")
    write_step(BRepPrimAPI_MakeBox(60, 60, 0.3).Shape(), os.path.join(base, "bad.step"))
    write_step(BRepPrimAPI_MakeBox(60, 60, 1.0).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_am_603():
    base = os.path.join(ROOT, "samples", "AM-603")
    for name, d in (("bad", 0.3), ("ok", 1.5)):
        plate = BRepPrimAPI_MakeBox(40, 40, 5).Shape()
        hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 20, -1), gp_Dir(0, 0, 1)), d / 2, 7).Shape()
        write_step(BRepAlgoAPI_Cut(plate, hole).Shape(), os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_am_604():
    base = os.path.join(ROOT, "samples", "AM-604")
    outer = BRepPrimAPI_MakeBox(40, 40, 40).Shape()
    # 锥形内腔：侧壁与水平成 60°（自支撑），顶面小圆盘仅 12.6mm²，不会触发 AM-601
    cavity = BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(20, 20, 10), gp_Dir(0, 0, 1)), 12, 2, 20).Shape()
    closed = BRepAlgoAPI_Cut(outer, cavity).Shape()
    write_step(closed, os.path.join(base, "bad.step"))
    # 合格：加一个 φ3 竖直排粉孔（从腔体内部 z=25 打到 z=45，穿出顶面）
    drain = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 20, 25), gp_Dir(0, 0, 1)), 1.5, 20).Shape()
    write_step(BRepAlgoAPI_Cut(closed, drain).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_asm_701():
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound

    base = os.path.join(ROOT, "samples", "ASM-701")

    def comp(boxes):
        c = TopoDS_Compound()
        b = BRep_Builder()
        b.MakeCompound(c)
        for s in boxes:
            b.Add(c, s)
        return c

    a = BRepPrimAPI_MakeBox(40, 40, 40).Shape()
    # 违规：B 只在 A 顶面重叠 1mm（400mm³）；上移一步即可分离，不触发 ASM-703
    b_bad = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 39), 20, 20, 20).Shape()
    write_step(comp([a, b_bad]), os.path.join(base, "bad.step"))
    # 合格：B 挪到旁边，完全分开
    b_ok = BRepPrimAPI_MakeBox(gp_Pnt(60, 10, 10), 20, 20, 20).Shape()
    write_step(comp([a, b_ok]), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_asm_702():
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound

    base = os.path.join(ROOT, "samples", "ASM-702")

    def comp(items):
        c = TopoDS_Compound()
        b = BRep_Builder()
        b.MakeCompound(c)
        for s in items:
            b.Add(c, s)
        return c

    base_box = BRepPrimAPI_MakeBox(40, 40, 10).Shape()          # 固定底板
    flap = BRepPrimAPI_MakeBox(gp_Pnt(20, 18, 10), 50, 4, 2).Shape()  # 绕 z 轴翻转的板
    motion = {"motion": {"part_center": [45, 20, 11], "type": "revolute",
                         "axis_point": [20, 20, 0], "axis_dir": [0, 0, 1],
                         "range_deg": [0, 90], "steps": 19}}
    for name, obst in (("bad", BRepPrimAPI_MakeBox(gp_Pnt(35, 35, 10), 10, 10, 10).Shape()),
                       ("ok", BRepPrimAPI_MakeBox(gp_Pnt(75, 10, 10), 10, 10, 10).Shape())):
        write_step(comp([base_box, flap, obst]), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(motion, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_asm_703():
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound

    base = os.path.join(ROOT, "samples", "ASM-703")

    def comp(items):
        c = TopoDS_Compound()
        b = BRep_Builder()
        b.MakeCompound(c)
        for s in items:
            b.Add(c, s)
        return c

    plate = BRepPrimAPI_MakeBox(40, 40, 40).Shape()
    cavity = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 10), 20, 20, 20).Shape()
    trapped = BRepPrimAPI_MakeBox(gp_Pnt(15, 15, 15), 10, 10, 10).Shape()
    write_step(comp([BRepAlgoAPI_Cut(plate, cavity).Shape(), trapped]),
               os.path.join(base, "bad.step"))
    # 合格：腔体顶部开口（外框高 30），小方块可沿 +Z 取出
    open_box = BRepPrimAPI_MakeBox(40, 40, 30).Shape()
    cavity2 = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 10), 20, 20, 20).Shape()
    free_cube = BRepPrimAPI_MakeBox(gp_Pnt(15, 15, 10), 10, 10, 10).Shape()
    write_step(comp([BRepAlgoAPI_Cut(open_box, cavity2).Shape(), free_cube]),
               os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def _l_bracket(t, r, flange_h=30.0):
    """L 型折弯件：水平板 + 立板，内侧倒圆角 r。"""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    b1 = BRepPrimAPI_MakeBox(60, 30, t).Shape()
    b2 = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), t, 30, flange_h).Shape()
    s = BRepAlgoAPI_Fuse(b1, b2).Shape()
    mk = BRepFilletAPI_MakeFillet(s)
    exp = TopExp_Explorer(s, TopAbs_EDGE)
    while exp.More():
        e = ecast(exp.Current())
        c = BRepAdaptor_Curve(e)
        p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if (abs(p0.X() - t) < 1e-6 and abs(p1.X() - t) < 1e-6
                and abs(p0.Z() - t) < 1e-6 and abs(p1.Z() - t) < 1e-6):
            mk.Add(r, e)
            mk.Build()
            return mk.Shape()
        exp.Next()
    return s


def make_shm_504():
    base = os.path.join(ROOT, "samples", "SHM-504")
    ctx = {"process": "sheetmetal", "material": "al_5052"}
    for name, fh in (("bad", 4.0), ("ok", 12.0)):
        write_step(_l_bracket(2.0, 1.0, fh), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_shm_501():
    base = os.path.join(ROOT, "samples", "SHM-501")
    ctx = {"process": "sheetmetal", "material": "al_5052"}   # ratio 0.5 → Rmin = 1.0mm (T=2)
    for name, r in (("bad", 0.6), ("ok", 1.2)):
        write_step(_l_bracket(2.0, r), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_004():
    base = os.path.join(ROOT, "samples", "DFM-004")
    ctx_bad = {"process": "general", "keepout_box": [15, 15, 5, 45, 45, 35]}
    ctx_ok = {"process": "general", "keepout_box": [40, 40, 5, 60, 60, 35]}
    blk = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 10), 20, 20, 20).Shape()
    write_step(blk, os.path.join(base, "bad.step"))
    write_step(blk, os.path.join(base, "ok.step"))
    for n, ctx in (("bad", ctx_bad), ("ok", ctx_ok)):
        with open(os.path.join(base, f"{n}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfa_207():
    from OCP.BRep import BRep_Builder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.TopoDS import TopoDS_Compound
    base = os.path.join(ROOT, "samples", "DFA-207")
    ctx = {"process": "assembly", "assembly_order": [0, 1]}
    def comp(items):
        c = TopoDS_Compound(); b = BRep_Builder(); b.MakeCompound(c)
        for it in items: b.Add(c, it)
        return c
    plate = BRepPrimAPI_MakeBox(60, 60, 10).Shape()
    pocket = BRepPrimAPI_MakeBox(gp_Pnt(20, 20, 5), 20, 20, 5).Shape()
    plate_pocket = BRepAlgoAPI_Cut(plate, pocket).Shape()
    loose = BRepPrimAPI_MakeBox(gp_Pnt(20, 20, 10), 19, 19, 5).Shape()
    seated = BRepPrimAPI_MakeBox(gp_Pnt(20.5, 20.5, 5), 19, 19, 5).Shape()
    write_step(comp([plate, loose]), os.path.join(base, "bad.step"))
    write_step(comp([plate_pocket, seated]), os.path.join(base, "ok.step"))
    for n in ("bad", "ok"):
        with open(os.path.join(base, f"{n}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_002():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    base = os.path.join(ROOT, "samples", "DFM-002")
    def step(groove):
        a = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 10, 30).Shape()
        b = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 30), gp_Dir(0, 0, 1)), 15, 30).Shape()
        body = BRepAlgoAPI_Fuse(a, b).Shape()
        if not groove:
            return body
        g = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 27), gp_Dir(0, 0, 1)), 8, 4).Shape()
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        return BRepAlgoAPI_Cut(body, g).Shape()
    write_step(step(False), os.path.join(base, "bad.step"))
    write_step(step(True), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfa_206():
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    base = os.path.join(ROOT, "samples", "DFA-206")
    ctx = {"process": "assembly", "assembly_axis": [0, 0, 1]}
    def comp(items):
        c = TopoDS_Compound(); b = BRep_Builder(); b.MakeCompound(c)
        for it in items: b.Add(c, it)
        return c
    plate = BRepPrimAPI_MakeBox(60, 60, 10).Shape()
    a = BRepPrimAPI_MakeBox(gp_Pnt(20, 20, 10), 20, 20, 20).Shape()
    shelf = BRepPrimAPI_MakeBox(gp_Pnt(15, 15, 30), 30, 30, 5).Shape()
    write_step(comp([plate, a]), os.path.join(base, "ok.step"))
    write_step(comp([plate, a, shelf]), os.path.join(base, "bad.step"))
    for n in ("bad", "ok"):
        with open(os.path.join(base, f"{n}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_108():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    base = os.path.join(ROOT, "samples", "DFM-108")
    cyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 10, 60).Shape()
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-15, 0, 30), gp_Dir(1, 0, 0)), 2.5, 30).Shape()
    write_step(BRepAlgoAPI_Cut(cyl, hole).Shape(), os.path.join(base, "bad.step"))
    write_step(cyl, os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_001():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer
    from OCP.BRep import BRep_Builder
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS, TopoDS_Compound
    base = os.path.join(ROOT, "samples", "DFM-001")
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    plate = BRepPrimAPI_MakeBox(60, 60, 10).Shape()
    w1 = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 10), 40, 5, 20).Shape()
    w2 = BRepPrimAPI_MakeBox(gp_Pnt(10, 35, 10), 40, 5, 20).Shape()
    a = BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(plate, w1).Shape(), w2).Shape()
    # 槽底与侧壁的交线倒 45° 斜角，避免被 DFM-005（凹边尖角）牵连
    mk = BRepFilletAPI_MakeChamfer(a)
    exp = TopExp_Explorer(a, TopAbs_EDGE)
    while exp.More():
        e = ecast(exp.Current())
        c = BRepAdaptor_Curve(e)
        p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if abs(p0.Z() - 10) < 1e-6 and abs(p1.Z() - 10) < 1e-6:
            mx = (p0.X() + p1.X()) / 2.0
            my = (p0.Y() + p1.Y()) / 2.0
            if 9.0 < mx < 51.0 and 9.0 < my < 41.0:
                mk.Add(1.0, e)
        exp.Next()
    mk.Build()
    a2 = mk.Shape()
    def comp(items):
        c = TopoDS_Compound(); b = BRep_Builder(); b.MakeCompound(c)
        for it in items: b.Add(c, it)
        return c
    bad_b = BRepPrimAPI_MakeBox(gp_Pnt(20, 15, 10), 20, 20, 20).Shape()
    ok_b = BRepPrimAPI_MakeBox(gp_Pnt(20, 17, 10), 20, 16, 20).Shape()
    write_step(comp([a2, bad_b]), os.path.join(base, "bad.step"))
    write_step(comp([a2, ok_b]), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_104():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    base = os.path.join(ROOT, "samples", "DFM-104")
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    plate = BRepPrimAPI_MakeBox(60, 60, 10).Shape()
    pocket = BRepPrimAPI_MakeBox(gp_Pnt(15, 15, 2), 30, 30, 8).Shape()
    shape = BRepAlgoAPI_Cut(plate, pocket).Shape()
    corners = {(15, 15), (45, 15), (15, 45), (45, 45)}
    for name, r in (("bad", 0.5), ("ok", 1.5)):
        mk = BRepFilletAPI_MakeFillet(shape)
        exp = TopExp_Explorer(shape, TopAbs_EDGE)
        while exp.More():
            e = ecast(exp.Current())
            c = BRepAdaptor_Curve(e)
            p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
            if (abs(p0.X() - p1.X()) < 1e-6 and abs(p0.Y() - p1.Y()) < 1e-6
                    and abs(p0.Z() - 2) < 1e-6 and abs(p1.Z() - 10) < 1e-6):
                if (round(p0.X()), round(p0.Y())) in corners:
                    mk.Add(r, e)
            exp.Next()
        mk.Build()
        write_step(mk.Shape(), os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfa_205():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    base = os.path.join(ROOT, "samples", "DFA-205")
    ctx = {"process": "assembly", "friction_mu": 0.6, "clearance_c": 0.05}
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    fcast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    for name, t in (("bad", 2.1), ("ok", 10.0)):
        plate = BRepPrimAPI_MakeBox(60, 60, t).Shape()
        hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(30, 30, -1), gp_Dir(0, 0, 1)), 3, t + 2).Shape()
        shape = BRepAlgoAPI_Cut(plate, hole).Shape()
        faces = []
        fexp = TopExp_Explorer(shape, TopAbs_FACE)
        while fexp.More():
            faces.append(fcast(fexp.Current()))
            fexp.Next()
        mk = BRepFilletAPI_MakeChamfer(shape)
        exp = TopExp_Explorer(shape, TopAbs_EDGE)
        while exp.More():
            e = ecast(exp.Current())
            c = BRepAdaptor_Curve(e)
            if c.GetType() != GeomAbs_Circle:
                exp.Next(); continue
            circ = c.Circle()
            z = circ.Location().Z()
            if not (abs(circ.Radius() - 3) < 1e-6 and (abs(z) < 1e-6 or abs(z - t) < 1e-6)):
                exp.Next(); continue
            cylface = None
            for f in faces:
                e2 = TopExp_Explorer(f, TopAbs_EDGE)
                while e2.More():
                    if ecast(e2.Current()).IsSame(e):
                        try:
                            if BRepAdaptor_Surface(f).GetType() == GeomAbs_Cylinder:
                                cylface = f
                        except Exception:
                            pass
                    e2.Next()
                if cylface is not None:
                    break
            if cylface is not None:
                mk.Add(0.65, 0.64, e, cylface)   # 轴向 0.65，径向 0.64 → 半锥角 44.6°
            else:
                mk.Add(0.6, e)
            exp.Next()
        mk.Build()
        write_step(mk.Shape(), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_109():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Ax2
    base = os.path.join(ROOT, "samples", "DFM-109")
    plate = BRepPrimAPI_MakeBox(40, 40, 40).Shape()
    v = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 20, -1), gp_Dir(0, 0, 1)), 3, 42).Shape()
    h = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-1, 20, 20), gp_Dir(1, 0, 0)), 3, 42).Shape()
    bad = BRepAlgoAPI_Cut(BRepAlgoAPI_Cut(plate, v).Shape(), h).Shape()
    write_step(bad, os.path.join(base, "bad.step"))
    v1 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(12, 20, -1), gp_Dir(0, 0, 1)), 3, 42).Shape()
    v2 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(28, 20, -1), gp_Dir(0, 0, 1)), 3, 42).Shape()
    ok = BRepAlgoAPI_Cut(BRepAlgoAPI_Cut(plate, v1).Shape(), v2).Shape()
    write_step(ok, os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_005():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    base = os.path.join(ROOT, "samples", "DFM-005")
    plate = BRepPrimAPI_MakeBox(60, 60, 10).Shape()
    notch = BRepPrimAPI_MakeBox(gp_Pnt(20, 30, 0), 20, 30, 10).Shape()
    cut = BRepAlgoAPI_Cut(plate, notch).Shape()
    write_step(cut, os.path.join(base, "bad.step"))
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    mk = BRepFilletAPI_MakeFillet(cut)
    exp = TopExp_Explorer(cut, TopAbs_EDGE)
    while exp.More():
        e = ecast(exp.Current())
        c = BRepAdaptor_Curve(e)
        p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if abs(p0.X() - p1.X()) < 1e-6 and abs(p0.Y() - p1.Y()) < 1e-6:
            if abs(p0.X() - 20) < 1e-6 and abs(p0.Y() - 30) < 1e-6:
                mk.Add(2.0, e)
            elif abs(p0.X() - 40) < 1e-6 and abs(p0.Y() - 30) < 1e-6:
                mk.Add(2.0, e)
        exp.Next()
    mk.Build()
    write_step(mk.Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfa_203():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    base = os.path.join(ROOT, "samples", "DFA-203")
    shaft = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 10, 60).Shape()
    f1 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 16, 5).Shape()
    f2 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 55), gp_Dir(0, 0, 1)), 16, 5).Shape()
    sym = BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(shaft, f1).Shape(), f2).Shape()
    write_step(sym, os.path.join(base, "ok.step"))
    br = _l_bracket(2.0, 1.0)
    blk = BRepPrimAPI_MakeBox(gp_Pnt(48, 4, 2), 8, 8, 10).Shape()
    write_step(BRepAlgoAPI_Fuse(br, blk).Shape(), os.path.join(base, "bad.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_pla_404():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    base = os.path.join(ROOT, "samples", "PLA-404")
    plate = BRepPrimAPI_MakeBox(60, 60, 4).Shape()
    for name, w in (("bad", 3.0), ("ok", 2.0)):
        rib = BRepPrimAPI_MakeBox(gp_Pnt(0, 28, 4), 60, w, 10).Shape()
        write_step(BRepAlgoAPI_Fuse(plate, rib).Shape(), os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_pla_406():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    base = os.path.join(ROOT, "samples", "PLA-406")
    plate = BRepPrimAPI_MakeBox(60, 60, 4).Shape()
    for name, r in (("bad", 8.0), ("ok", 4.0)):
        boss = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(30, 30, 4), gp_Dir(0, 0, 1)), r, 10).Shape()
        write_step(BRepAlgoAPI_Fuse(plate, boss).Shape(), os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_pla_405():
    base = os.path.join(ROOT, "samples", "PLA-405")
    for name, r in (("bad", 0.3), ("ok", 1.0)):
        write_step(_l_bracket(2.0, r), os.path.join(base, f"{name}.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_pla_401():
    base = os.path.join(ROOT, "samples", "PLA-401")
    # 违规：2mm 板上加 1.5mm 台（厚 3.5，比值 1.75 > 1.5）
    plate = BRepPrimAPI_MakeBox(60, 60, 2).Shape()
    boss = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 2), 40, 40, 1.5).Shape()
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    write_step(BRepAlgoAPI_Fuse(plate, boss).Shape(), os.path.join(base, "bad.step"))
    write_step(BRepPrimAPI_MakeBox(60, 60, 2).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_pla_402():
    base = os.path.join(ROOT, "samples", "PLA-402")
    # 违规：6mm 厚实心块（ABS 上限 4.5）
    write_step(BRepPrimAPI_MakeBox(60, 60, 6).Shape(), os.path.join(base, "bad.step"))
    write_step(BRepPrimAPI_MakeBox(60, 60, 2).Shape(), os.path.join(base, "ok.step"))
    print(f"[ok] {base}/{{bad,ok}}.step")


def make_dfm_111():
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    base = os.path.join(ROOT, "samples", "DFM-111")
    box = BRepPrimAPI_MakeBox(100, 100, 10).Shape()
    write_step(box, os.path.join(base, "bad.step"))
    ecast = (getattr(TopoDS, "Edge_s", None) or TopoDS.Edge)
    mk = BRepFilletAPI_MakeChamfer(box)
    exp = TopExp_Explorer(box, TopAbs_EDGE)
    while exp.More():
        mk.Add(0.3, ecast(exp.Current()))
        exp.Next()
    mk.Build()
    write_step(mk.Shape(), os.path.join(base, "ok.step"))
    ctx = {"process": "cnc", "unnoted_chamfer": True}
    with open(os.path.join(base, "bad.step.ctx.json"), "w", encoding="utf-8") as f:
        json.dump(ctx, f, ensure_ascii=False, indent=1)
    with open(os.path.join(base, "ok.step.ctx.json"), "w", encoding="utf-8") as f:
        json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_asm_704():
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    base = os.path.join(ROOT, "samples", "ASM-704")
    def comp(items):
        c = TopoDS_Compound(); b = BRep_Builder(); b.MakeCompound(c)
        for it in items: b.Add(c, it)
        return c
    plate = BRepPrimAPI_MakeBox(100, 100, 10).Shape()
    panel = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 13), 100, 100, 5).Shape()      # 缝隙 3mm
    panel_ok = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 10.5), 100, 100, 5).Shape()  # 缝隙 0.5mm
    ctx = {"process": "assembly", "gap_pairs": [[0, 1]], "max_gap_mm": 1.0}
    for name, pn in (("bad", panel), ("ok", panel_ok)):
        write_step(comp([plate, pn]), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_asm_705():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    base = os.path.join(ROOT, "samples", "ASM-705")
    ctx = {"process": "assembly", "frame_tubes": [0]}
    for name, outer, inner in (
        ("bad", (80, 80), (70, 70)),   # 80x80 壁厚 5，不在允许系列
        ("ok", (100, 100), (90, 90)),  # 100x100 壁厚 5，允许
    ):
        box = BRepPrimAPI_MakeBox(outer[0], outer[1], 60).Shape()
        hole = BRepPrimAPI_MakeBox(gp_Pnt(5, 5, 0), inner[0], inner[1], 60).Shape()
        tube = BRepAlgoAPI_Cut(box, hole).Shape()
        write_step(tube, os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_112():
    base = os.path.join(ROOT, "samples", "DFM-112")
    write_step(BRepPrimAPI_MakeBox(2000, 900, 600).Shape(), os.path.join(base, "bad.step"))
    write_step(BRepPrimAPI_MakeBox(600, 400, 300).Shape(), os.path.join(base, "ok.step"))
    ctx = {"process": "cnc", "machine_model": "vm1890"}
    for n in ("bad", "ok"):
        with open(os.path.join(base, f"{n}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_asm_706():
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    base = os.path.join(ROOT, "samples", "ASM-706")
    def comp(items):
        c = TopoDS_Compound(); b = BRep_Builder(); b.MakeCompound(c)
        for it in items: b.Add(c, it)
        return c
    plate = BRepPrimAPI_MakeBox(100, 100, 10).Shape()
    panel_bad = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 11), 100, 100, 3).Shape()   # 1mm
    panel_ok = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 12), 100, 100, 3).Shape()    # 2mm
    ctx = {"process": "assembly", "door_pairs": [[0, 1]]}
    for name, pn in (("bad", panel_bad), ("ok", panel_ok)):
        write_step(comp([plate, pn]), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_113():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    base = os.path.join(ROOT, "samples", "DFM-113")
    for name, d in (("bad", 6.0), ("ok", 6.6)):
        plate = BRepPrimAPI_MakeBox(40, 40, 5).Shape()
        hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 20, -1), gp_Dir(0, 0, 1)), d / 2, 7).Shape()
        write_step(BRepAlgoAPI_Cut(plate, hole).Shape(), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump({"process": "cnc", "iso273_check": True}, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_asm_707():
    base = os.path.join(ROOT, "samples", "ASM-707")
    ctx = {"process": "assembly", "rotary_table": True}
    for name, h in (("bad", 4.0), ("ok", 6.0)):   # Φ200：4mm=1/50 过薄，6mm=1/33 合格
        disc = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 100, h).Shape()
        write_step(disc, os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_asm_708():
    base = os.path.join(ROOT, "samples", "ASM-708")
    ctx = {"process": "assembly", "columns": [0]}
    for name, d in (("bad", 30.0), ("ok", 50.0)):   # L=600：500<L≤750 → 需 Φ50
        col = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), d / 2, 600).Shape()
        write_step(col, os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_120():
    base = os.path.join(ROOT, "samples", "DFM-120")
    ctx = {"process": "casting", "casting_method": "gray_iron", "material_grade": "HT200"}
    for name, t in (("bad", 4.0), ("ok", 8.0)):
        write_step(BRepPrimAPI_MakeBox(100, 100, t).Shape(), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def _frustum(outer, inset, h):
    from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace,
                                    BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid)
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt as P
    half, half_t, hh = outer / 2.0, outer / 2.0 - inset, float(h)
    bot = [(-half, -half, 0.0), (half, -half, 0.0), (half, half, 0.0), (-half, half, 0.0)]
    top = [(-half_t, -half_t, hh), (half_t, -half_t, hh), (half_t, half_t, hh), (-half_t, half_t, hh)]
    def quad(pts):
        poly = BRepBuilderAPI_MakePolygon()
        for q in pts:
            poly.Add(P(*q))
        poly.Close()
        return BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    faces = [quad(list(reversed(bot))), quad(top)]
    for k in range(4):
        j = (k + 1) % 4
        faces.append(quad([bot[k], bot[j], top[j], top[k]]))
    sew = BRepBuilderAPI_Sewing(1e-6)
    for f in faces:
        sew.Add(f)
    sew.Perform()
    shell = None
    exp = TopExp_Explorer(sew.SewedShape(), TopAbs_SHELL)
    while exp.More():
        shell = (getattr(TopoDS, "Shell_s", None) or TopoDS.Shell)(exp.Current())
        break
    return BRepBuilderAPI_MakeSolid(shell).Solid()


def make_dfm_121():
    base = os.path.join(ROOT, "samples", "DFM-121")
    ctx = {"process": "casting", "casting_method": "gray_iron", "pull_dir": [0, 0, 1]}
    # h=100：两侧内收 2.6mm≈1.5°（bad，需 ≥3°）；6.1mm≈3.5°（ok）
    for name, top in (("bad", 2.6), ("ok", 6.1)):
        write_step(_frustum(100.0, top, 100.0), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_122():
    base = os.path.join(ROOT, "samples", "DFM-122")
    for name, c in (("bad", 0.5), ("ok", 3.0)):     # D=300 → 表值 C3
        write_step(BRepPrimAPI_MakeBox(50, 50, 50).Shape(), os.path.join(base, f"{name}.step"))
        ctx = {"chamfer_elements": [{"diameter_mm": 300, "chamfer_mm": c}]}
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_123():
    base = os.path.join(ROOT, "samples", "DFM-123")
    for name, spec in (("bad", "H7/f7"), ("ok", "H7/f6")):
        write_step(BRepPrimAPI_MakeBox(30, 30, 30).Shape(), os.path.join(base, f"{name}.step"))
        ctx = {"fits_declared": [{"fit": spec, "D_mm": 20}]}
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def _fit_sample(rule, pairs_key, items_bad, items_ok):
    base = os.path.join(ROOT, "samples", rule)
    for name, items in (("bad", items_bad), ("ok", items_ok)):
        write_step(BRepPrimAPI_MakeBox(30, 30, 30).Shape(), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump({pairs_key: items}, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_124():
    _fit_sample("DFM-124", "fit_pairs_base",
                [{"fit": "G7/f6", "D_mm": 20}], [{"fit": "H7/f6", "D_mm": 20}])


def make_dfm_125():
    _fit_sample("DFM-125", "fit_pairs_grades",
                [{"fit": "H7/f9", "D_mm": 20}], [{"fit": "H7/f7", "D_mm": 20}])


def make_dfm_126():
    _fit_sample("DFM-126", "fit_pairs_disassembly",
                [{"fit": "H7/f7", "freq": "never"}], [{"fit": "H7/m6", "freq": "never"}])


def make_dfm_127():
    _fit_sample("DFM-127", "fit_pairs_precision",
                [{"fit": "H7/g6", "form": "II", "D_mm": 10}],
                [{"fit": "H7/e8", "form": "II", "D_mm": 10}])


def make_dfm_128():
    _fit_sample("DFM-128", "fit_pairs_nature",
                [{"fit": "H8/p6", "D_mm": 50, "nature": "interference"}],
                [{"fit": "H8/p6", "D_mm": 50, "nature": "transition"}])


def _fuse(items):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    out = items[0]
    for b in items[1:]:
        out = BRepAlgoAPI_Fuse(out, b).Shape()
    return out


def _prism_xz(points, depth):
    """XZ 平面多边形沿 Y 挤出（面朝向规整，适合壁厚/射线测试）。"""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt as P, gp_Vec as V
    poly = BRepBuilderAPI_MakePolygon()
    for x, z in points:
        poly.Add(P(float(x), 0.0, float(z)))
    poly.Close()
    face = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, V(0, float(depth), 0)).Shape()


def make_dfm_129():
    base = os.path.join(ROOT, "samples", "DFM-129")
    # 楔形棱柱：厚度 3→10 连续变化（无凹边），厚薄比约 3.3
    bad = _prism_xz([(0, 0), (60, 0), (60, 10), (0, 3)], 40)
    # 均匀 5mm 等厚板 → 厚薄比 1.0
    ok = BRepPrimAPI_MakeBox(60, 40, 5).Shape()
    ctx = {"casting_method": "gray_iron"}
    for name, shp in (("bad", bad), ("ok", ok)):
        write_step(shp, os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_130():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    base = os.path.join(ROOT, "samples", "DFM-130")
    ctx = {"pierce_factor": 0.8, "process": "sheetmetal"}
    for name, d in (("bad", 1.2), ("ok", 2.0)):   # T=2：需 ≥1.6
        plate = BRepPrimAPI_MakeBox(40, 40, 2).Shape()
        hole = BRepPrimAPI_MakeCylinder(
            gp_Ax2(gp_Pnt(20, 20, -1), gp_Dir(0, 0, 1)), d / 2, 4).Shape()
        write_step(BRepAlgoAPI_Cut(plate, hole).Shape(), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_dfm_131():
    base = os.path.join(ROOT, "samples", "DFM-131")
    ctx = {"bores_mm": [40.0]}
    for name, items in (("bad", [40.0]), ("ok", [80.0])):
        write_step(BRepPrimAPI_MakeBox(120, 120, 40).Shape(), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump({"bores_mm": items}, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def _decl_sample(rule, ctx, key, bad_items, ok_items):
    base = os.path.join(ROOT, "samples", rule)
    for name, items in (("bad", bad_items), ("ok", ok_items)):
        write_step(BRepPrimAPI_MakeBox(30, 30, 30).Shape(), os.path.join(base, f"{name}.step"))
        d = dict(ctx)
        d[key] = items
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_asm_709():
    _decl_sample("ASM-709", {"process": "assembly"}, "hole_patterns_chain",
                 [{"id": "P1", "n": 6, "SM_mm": 0.3, "method": "chain"}],
                 [{"id": "P1", "n": 6, "SM_mm": 0.3, "method": "step"}])


def make_asm_710():
    _decl_sample("ASM-710", {"process": "assembly"}, "hole_patterns_form",
                 [{"form": "II", "fastener": "bolt", "SM_mm": 0.3, "declared_tol_mm": 0.25}],
                 [{"form": "II", "fastener": "bolt", "SM_mm": 0.3, "declared_tol_mm": 0.2}])


def make_asm_711():
    _decl_sample("ASM-711", {"process": "assembly"}, "hole_patterns_csk",
                 [{"type": "csk", "base_dl_mm": 0.2, "declared_tol_mm": 0.15}],
                 [{"type": "csk", "base_dl_mm": 0.2, "declared_tol_mm": 0.12}])


def _two_box(rule, ax, ay, az):
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    base = os.path.join(ROOT, "samples", rule)
    ctx = {"process": "assembly", "axis_gap_pairs": [[0, 1]]}
    for name, x in (("bad", ax), ("ok", ax + 2.0)):
        a = BRepPrimAPI_MakeBox(20, 20, 20).Shape()
        b = BRepPrimAPI_MakeBox(gp_Pnt(x, ay, az), 20, 20, 20).Shape()
        c = TopoDS_Compound(); bb = BRep_Builder(); bb.MakeCompound(c)
        bb.Add(c, a); bb.Add(c, b)
        write_step(c, os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


def make_asm_712():
    _two_box("ASM-712", 21.0, 0.0, 0.0)


def make_dfm_132():
    base = os.path.join(ROOT, "samples", "DFM-132")
    ctx = {"process": "forging", "parting_dir": [0, 0, 1]}
    # H/B=1：表值 5°。内收 2.6/100≈1.5°（bad），12/100≈6.8°（ok）
    for name, inset in (("bad", 2.6), ("ok", 12.0)):
        write_step(_frustum(100.0, inset, 100.0), os.path.join(base, f"{name}.step"))
        with open(os.path.join(base, f"{name}.step.ctx.json"), "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=1)
    print(f"[ok] {base}/{{bad,ok}}.step (+ .ctx.json)")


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
                "DFM-105": make_dfm_105, "AM-601": make_am_601,
                "AM-602": make_am_602, "AM-603": make_am_603,
                "AM-604": make_am_604, "ASM-701": make_asm_701,
                "ASM-702": make_asm_702, "ASM-703": make_asm_703,
                "SHM-501": make_shm_501, "SHM-504": make_shm_504,
                "PLA-401": make_pla_401, "PLA-402": make_pla_402, "PLA-405": make_pla_405, "PLA-406": make_pla_406, "PLA-404": make_pla_404, "DFA-203": make_dfa_203, "DFM-005": make_dfm_005, "DFM-109": make_dfm_109, "DFA-205": make_dfa_205, "DFM-104": make_dfm_104, "DFM-001": make_dfm_001, "DFM-108": make_dfm_108, "DFA-206": make_dfa_206, "DFM-002": make_dfm_002, "DFA-207": make_dfa_207, "DFM-004": make_dfm_004, "DFM-111": make_dfm_111, "ASM-704": make_asm_704, "ASM-705": make_asm_705, "DFM-112": make_dfm_112, "ASM-706": make_asm_706, "DFM-113": make_dfm_113, "ASM-707": make_asm_707, "ASM-708": make_asm_708, "DFM-120": make_dfm_120, "DFM-121": make_dfm_121, "DFM-122": make_dfm_122, "DFM-123": make_dfm_123, "DFM-124": make_dfm_124, "DFM-125": make_dfm_125, "DFM-126": make_dfm_126, "DFM-127": make_dfm_127, "DFM-128": make_dfm_128, "DFM-129": make_dfm_129, "DFM-130": make_dfm_130, "DFM-131": make_dfm_131, "ASM-709": make_asm_709, "ASM-710": make_asm_710, "ASM-711": make_asm_711, "ASM-712": make_asm_712, "DFM-132": make_dfm_132}
    fn = builders.get(a.rule)
    if not fn:
        print("暂不支持该规则"); return 1
    fn()
    return 0


if __name__ == "__main__":
    sys.exit(main())

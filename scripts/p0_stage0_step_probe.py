# -*- coding: utf-8 -*-
"""阶段 0 探针：STEP 里到底有什么？

要回答三个问题：
  Q1 装配结构在不在？（产品结构 vs 约束/配合）
  Q2 零件之间能不能算接触？（几何相邻 = 配合的原材料）
  Q3 接触的类型（平面/圆柱）能不能支撑配合推断？

用法：
  python scripts/p0_stage0_step_probe.py --selftest
  python scripts/p0_stage0_step_probe.py --step path/to/file.step [--max-parts 30]
"""
import argparse
import json
import os
import sys
import time

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.GeomAbs import (GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane,
                         GeomAbs_Sphere, GeomAbs_Torus)
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer

SURF = {GeomAbs_Plane: "plane", GeomAbs_Cylinder: "cylinder", GeomAbs_Cone: "cone",
        GeomAbs_Sphere: "sphere", GeomAbs_Torus: "torus"}


def read_step(path):
    r = STEPControl_Reader()
    if r.ReadFile(path) != IFSelect_RetDone:
        raise RuntimeError("STEP read failed")
    r.TransferRoots()
    return r.OneShape()


def solids(shape, limit=200):
    out, exp = [], TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More() and len(out) < limit:
        out.append(exp.Current())
        exp.Next()
    return out


def face_stats(solid):
    from OCP.TopoDS import TopoDS
    cast = getattr(TopoDS, "Face_s", None) or TopoDS.Face
    stats = {}
    exp = TopExp_Explorer(solid, TopAbs_FACE)
    while exp.More():
        s = BRepAdaptor_Surface(cast(exp.Current()))
        name = SURF.get(s.GetType(), "other")
        stats[name] = stats.get(name, 0) + 1
        exp.Next()
    return stats


def bbox_of(solid):
    """用顶点求包围盒（OCP 的 Bnd_Box.Get 不能直接转 Python）。"""
    from OCP.BRep import BRep_Tool
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopoDS import TopoDS
    cast = getattr(TopoDS, "Vertex_s", None) or TopoDS.Vertex
    xs, ys, zs = [], [], []
    exp = TopExp_Explorer(solid, TopAbs_VERTEX)
    while exp.More():
        p = BRep_Tool.Pnt_s(cast(exp.Current()))
        xs.append(p.X()); ys.append(p.Y()); zs.append(p.Z())
        exp.Next()
    if not xs:
        return [0, 0, 0, 0, 0, 0]
    return [round(min(xs), 2), round(min(ys), 2), round(min(zs), 2),
            round(max(xs), 2), round(max(ys), 2), round(max(zs), 2)]


def dist(a, b):
    d = BRepExtrema_DistShapeShape(a, b)
    d.Perform()
    return d.Value() if d.IsDone() else None


def probe_step(path, max_parts=30):
    t0 = time.time()
    shape = read_step(path)
    parts = solids(shape)[:max_parts]
    boxes = [bbox_of(p) for p in parts]
    stats = [face_stats(p) for p in parts]

    # 包围盒预筛 + 精确距离
    contacts = []
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            bi, bj = boxes[i], boxes[j]
            gap = max(max(bi[0] - bj[3], bj[0] - bi[3]),
                      max(bi[1] - bj[4], bj[1] - bi[4]),
                      max(bi[2] - bj[5], bj[2] - bi[5]))
            if gap > 50:          # 50mm 之外不可能接触
                continue
            d = dist(parts[i], parts[j])
            if d is not None and d < 1.0:
                contacts.append({"i": i, "j": j, "d": round(d, 4)})

    raw = open(path, "rb").read()
    text = raw.decode("latin-1", errors="ignore")
    keys = {k: text.count(k) for k in
            ("NEXT_ASSEMBLY_USAGE_OCCURRENCE", "CONTEXT_DEPENDENT_SHAPE_REPRESENTATION",
             "ITEM_DEFINED_TRANSFORMATION", "MECHANICAL_DESIGN")}

    return {
        "file": os.path.basename(path), "mb": round(len(raw) / 1e6, 2),
        "parts": len(parts), "contacts": contacts,
        "face_types": stats, "step_keys": keys,
        "secs": round(time.time() - t0, 1),
    }


def selftest():
    """用 OCP 造两个面贴面的盒子，写 STEP，再读回来——验证 探针 本身没问题。"""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TopoDS import TopoDS_Compound
    from OCP.BRep import BRep_Builder

    os.makedirs("out/stage0", exist_ok=True)
    a = BRepPrimAPI_MakeBox(100, 100, 20).Shape()
    b = BRepPrimAPI_MakeBox(100, 100, 20).Shape()
    from OCP.gp import gp_Trsf, gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(0, 0, 20))
    b = BRepBuilderAPI_Transform(b, tr, True).Shape()

    comp = TopoDS_Compound()
    BRep_Builder().MakeCompound(comp)
    BRep_Builder().Add(comp, a)
    BRep_Builder().Add(comp, b)
    p = os.path.join("out", "stage0", "selftest.step")
    w = STEPControl_Writer()
    w.Transfer(comp, STEPControl_AsIs)
    w.Write(p)
    r = probe_step(p)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    print("\n自检：期望 parts=2、contacts=1（d≈0）")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--step")
    ap.add_argument("--max-parts", type=int, default=30)
    a = ap.parse_args()
    if a.selftest:
        selftest()
    elif a.step:
        print(json.dumps(probe_step(a.step, a.max_parts), ensure_ascii=False, indent=1))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()

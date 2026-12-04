# -*- coding: utf-8 -*-
"""faces.classify CLI：对 STEP 做面分类，打印摘要并输出 JSON。

用法：python scripts/faces_classify.py <file.step> [--out out/features]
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

from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader

from fitspace.detectors import run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "features"))
    a = ap.parse_args()

    r = STEPControl_Reader()
    if r.ReadFile(a.step) != IFSelect_RetDone:
        print("STEP 读取失败"); return 1
    r.TransferRoots()
    shape = r.OneShape()

    feats = run("faces.classify", shape)
    summary = [f for f in feats if f.type == "faces.summary"][0].measurements
    print(f"文件: {os.path.basename(a.step)}")
    print(f"面数: {summary['count']}  分布: {summary['by_surface']}")

    print("\n非平面特征面：")
    print(f"{'id':10} {'类型':10} {'面积mm²':>10}  参数")
    for f in feats:
        if f.type != "face":
            continue
        m = f.measurements
        if m.get("surface") == "plane":
            continue
        extra = ""
        if "radius_mm" in m:
            extra += f"R={m['radius_mm']} "
        if "semi_angle_deg" in m:
            extra += f"θ={m['semi_angle_deg']}° "
        if "axis_dir" in m:
            extra += f"axis={m['axis_dir']}"
        print(f"{f.id:10} {m.get('surface'):10} {m.get('area_mm2', 0):10.2f}  {extra}")

    os.makedirs(a.out, exist_ok=True)
    dst = os.path.join(a.out, os.path.splitext(os.path.basename(a.step))[0] + ".faces.json")
    json.dump([f.to_dict() for f in feats], open(dst, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\n[ok] {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

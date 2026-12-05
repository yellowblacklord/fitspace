# -*- coding: utf-8 -*-
"""原型：用网格三角 + numpy 射线奇偶判定替代 BRepClass3d 实体分类。

在舵轮上对 777 个圆角特征点对比：
- 与 BRepClass3d_SolidClassifier 的一致率
- 耗时
"""
import sys
import time

sys.path.insert(0, "src")

import numpy as np

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Torus
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_IN, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

from fitspace.detectors.fillets import fillet_radii
from fitspace.detectors.topo import face_bbox, face_solid_map


def mesh_tris(shape, lin=0.2):
    BRepMesh_IncrementalMesh(shape, lin, False, 0.5, True)
    cast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    P0, E1, E2 = [], [], []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = cast(exp.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is None:
            exp.Next()
            continue
        trsf = loc.Transformation()
        nodes = {}
        def node(i):
            if i not in nodes:
                p = tri.Node(i).Transformed(trsf)
                nodes[i] = (p.X(), p.Y(), p.Z())
            return nodes[i]
        for k in range(1, tri.NbTriangles() + 1):
            t = tri.Triangle(k)
            a = np.array(node(t.Value(1)))
            b = np.array(node(t.Value(2)))
            c = np.array(node(t.Value(3)))
            P0.append(a)
            E1.append(b - a)
            E2.append(c - a)
        exp.Next()
    return (np.array(P0), np.array(E1), np.array(E2)) if P0 else (None, None, None)


def inside_batch(points, P0, E1, E2, batch=32):
    out = np.zeros(len(points), dtype=bool)
    tmax = P0[:, 0] + np.maximum(E1[:, 0], E2[:, 0])
    for i in range(0, len(points), batch):
        pts = np.asarray(points[i:i + batch], dtype=float)
        d = np.array([0.9999, 0.0101, 0.0071])
        d = d / np.linalg.norm(d)
        for j, O in enumerate(pts):
            mask = tmax >= O[0] - 1e-6
            if not mask.any():
                continue
            a0, a1, a2 = P0[mask], E1[mask], E2[mask]
            h = np.cross(np.broadcast_to(d, a1.shape), a2)
            det = np.einsum("ij,ij->i", a1, h)
            ok = np.abs(det) > 1e-12
            f = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
            s = O - a0
            u = f * np.einsum("ij,ij->i", s, h)
            q = np.cross(s, a1)
            v = f * (q @ d)
            t = f * np.einsum("ij,ij->i", a2, q)
            hit = ok & (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1) & (t > 1e-6)
            out[i + j] = (int(hit.sum()) % 2) == 1
    return out


def main():
    import os
    path = os.path.expanduser(r"~/Downloads/舵轮总成装配体step格式模型3D step格式零件图纸.STEP")
    r = STEPControl_Reader()
    r.ReadFile(path)
    r.TransferRoots()
    shape = r.OneShape()

    scast = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    fcast = (getattr(TopoDS, "Face_s", None) or TopoDS.Face)
    solids = []
    e = TopExp_Explorer(shape, TopAbs_SOLID)
    while e.More():
        solids.append(scast(e.Current()))
        e.Next()
    faces = []
    e = TopExp_Explorer(shape, TopAbs_FACE)
    while e.More():
        faces.append(fcast(e.Current()))
        e.Next()
    fmap = face_solid_map(shape)
    clfs = [BRepClass3d_SolidClassifier(u) for u in solids]

    feats = [f for f in fillet_radii(shape, {}) if f.type == "fillet"]
    pts, kinds_truth, solid_idx = [], [], []
    for f in feats:
        fi = f.source_faces[0]
        k = fmap.get(fi)
        surf = BRepAdaptor_Surface(faces[fi])
        if k is None or surf.GetType() not in (GeomAbs_Cylinder, GeomAbs_Torus):
            continue
        p = (surf.Cylinder() if surf.GetType() == GeomAbs_Cylinder else surf.Torus()).Axis().Location()
        bb = face_bbox(faces[fi])
        if not bb:
            continue
        # 投影到轴线上（与检测器一致）
        d = (surf.Cylinder() if surf.GetType() == GeomAbs_Cylinder else surf.Torus()).Axis().Direction()
        c = [(bb[j] + bb[j + 3]) / 2 for j in range(3)]
        t = (c[0] - p.X()) * d.X() + (c[1] - p.Y()) * d.Y() + (c[2] - p.Z()) * d.Z()
        q = (p.X() + t * d.X(), p.Y() + t * d.Y(), p.Z() + t * d.Z())
        clfs[k].Perform(gp_Pnt(*q), 1e-6)
        pts.append(q)
        kinds_truth.append(clfs[k].State() == TopAbs_IN)
        solid_idx.append(k)

    t0 = time.time()
    tris = {}
    for k in set(solid_idx):
        tris[k] = mesh_tris(solids[k])
    t_mesh = time.time() - t0

    t0 = time.time()
    pred = np.zeros(len(pts), dtype=bool)
    for k in set(solid_idx):
        idx = [i for i, kk in enumerate(solid_idx) if kk == k]
        P0, E1, E2 = tris[k]
        sub = inside_batch([pts[i] for i in idx], P0, E1, E2)
        for j, i in enumerate(idx):
            pred[i] = sub[j]
    t_cast = time.time() - t0

    truth = np.array(kinds_truth)
    agree = int((pred == truth).sum())
    print(f"points {len(pts)} agree {agree} mismatch {len(pts)-agree} "
          f"mesh {t_mesh:.2f}s cast {t_cast:.2f}s")
    idx = np.where(pred != truth)[0][:5]
    for i in idx:
        print("  mismatch", i, "truth", bool(truth[i]), "pred", bool(pred[i]))


if __name__ == "__main__":
    main()

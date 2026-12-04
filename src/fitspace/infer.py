# -*- coding: utf-8 -*-
"""工艺推断（弱）：按几何特征给"方面"建议，不强制。

输出若干 (aspect, score, reason)，score 只是启发式置信度，不是结论。
"""
from __future__ import annotations


def infer_aspects(shape) -> list[dict]:
    from .detectors import run

    bb = run("dims.bbox", shape, {})
    walls = run("wall.thickness", shape, {})
    bends = run("bend.detect", shape, {})
    drafts = run("draft.angle", shape, {})

    t = None
    if walls and walls[0].confidence > 0:
        m = walls[0].measurements
        t = m.get("median_mm") or m.get("p05_mm") or m.get("min_mm")
    nb = sum(1 for f in bends if f.type == "bend")
    nd = sum(1 for f in drafts if f.type == "draft_face" and float(f.measurements.get("draft_deg", 0)) >= 0.5)
    is_cyl = bool(bb and bb[0].measurements.get("is_cylinder"))

    out: list[dict] = []
    if nb > 0 and t and t <= 3.0:
        out.append({"aspect": "sheetmetal", "score": 0.9,
                    "reason": f"检测到 {nb} 个折弯面，板厚约 {t}mm"})
    if is_cyl:
        out.append({"aspect": "cnc", "score": 0.8,
                    "reason": "单圆柱 + 两端平面，判断为回转体（车削）"})
    if nd > 0 and nb == 0:
        out.append({"aspect": "injection", "score": 0.7,
                    "reason": f"检测到 {nd} 个带拔模的成型面（无折弯）"})
    if t and t <= 3.0 and nb == 0:
        out.append({"aspect": "sheetmetal", "score": 0.5,
                    "reason": f"板厚约 {t}mm，可能是薄板件（无折弯特征，倾向钣金）"})
    if t and t > 3.0 and nb == 0 and not is_cyl:
        out.append({"aspect": "cnc", "score": 0.6,
                    "reason": f"壁厚约 {t}mm、无折弯、非回转体，倾向机加工"})
    if not out:
        out.append({"aspect": "general", "score": 0.4,
                    "reason": "特征不足以判断工艺"})
    out.sort(key=lambda x: -x["score"])
    return out

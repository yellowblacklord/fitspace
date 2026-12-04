# -*- coding: utf-8 -*-
"""评估器注册表：特征 + 规则 → findings。

评估器是纯函数：(features, rule, context) -> list[Finding]
context 放"图上有没有工艺标注"这类外部信息，检测器拿不到。
"""
from __future__ import annotations

from typing import Callable

from .features import Feature
from .findings import Finding

_REGISTRY: dict[str, Callable[[list[Feature], dict, dict], list[Finding]]] = {}


def evaluator(name: str):
    def deco(fn):
        _REGISTRY[name] = fn
        return fn
    return deco


def list_evaluators() -> list[str]:
    return sorted(_REGISTRY)


def run(name: str, features: list[Feature], rule: dict, context: dict | None = None) -> list[Finding]:
    fn = _REGISTRY.get(name)
    if fn is None:
        raise KeyError(f"未注册的评估器 {name}")
    return fn(features, rule, context or {})


@evaluator("slender_shaft")
def slender_shaft(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-107：细长轴 L/D ≥12 且无中心孔。"""
    limit = float(ctx.get("ld_limit", 12.0))
    note = bool(ctx.get("sequence_note", False))
    out: list[Finding] = []
    for f in features:
        if f.type != "shaft" or not f.measurements.get("is_cylinder"):
            continue
        m = f.measurements
        r = float(m["ld_ratio"])
        if r >= limit and int(m["coaxial_holes"]) == 0 and not note:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"细长轴 L/D={r}（≥{limit}）且无中心孔：车削让刀、"
                         f"圆度与直线度易超差（D={m['diameter_mm']}, L={m['length_mm']}）"),
                measured={"length_mm": m["length_mm"], "diameter_mm": m["diameter_mm"],
                          "ld_ratio": r, "coaxial_holes": m["coaxial_holes"]},
                threshold={"ld_limit": limit, "rule_text": rule["verdict"]["fail_if"]},
                location=f.location,
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("undercut_faces")
def undercut_faces(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-105：倒扣面（上下都不可达），三轴无法加工。"""
    if ctx.get("allow_undercut"):
        return []
    faces = [f for f in features if f.type == "undercut_face"]
    if not faces:
        return []
    total = sum(float(f.measurements["area_mm2"]) for f in faces)
    return [Finding(
        rule=rule["id"], feature_id="undercut_faces", severity=rule.get("severity", "major"),
        message=f"存在 {len(faces)} 个倒扣面（合计 {total:.0f}mm²），三轴从上下都不可达",
        measured={"faces": len(faces), "total_area_mm2": round(total, 1)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={"source_faces": [fi for f in faces for fi in f.source_faces]},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("hole_spacing")
def hole_spacing(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """SHM-503：冲孔直径 ≥1.5T；孔间距 ≥1T（平行时 1.5T，v0 统一取 1T）。"""
    ratio_d = float(ctx.get("min_diameter_ratio", 1.5))
    ratio_gap = float(ctx.get("min_gap_ratio", 1.0))
    out: list[Finding] = []
    for f in features:
        if f.type == "hole_size":
            m = f.measurements
            d, t = float(m["diameter_mm"]), float(m["thickness_mm"])
            need = ratio_d * t
            if d < need:
                out.append(Finding(
                    rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                    message=f"冲孔 D{d}mm 小于 1.5T（T={t}mm，需 ≥{need:.2f}mm），凸模易折断",
                    measured={"diameter_mm": d, "thickness_mm": t},
                    threshold={"required_diameter_mm": round(need, 3),
                               "rule_text": rule["verdict"]["fail_if"]},
                    location=f.location,
                    evidence={"source": rule.get("source", {}),
                              "counterexample": rule.get("counterexample")},
                ))
        elif f.type == "hole_pair":
            m = f.measurements
            gap, t = float(m["gap_mm"]), float(m["thickness_mm"])
            need = ratio_gap * t
            if gap < need:
                out.append(Finding(
                    rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                    message=f"孔间距 {gap}mm 小于 1T（T={t}mm，需 ≥{need:.2f}mm）",
                    measured={"gap_mm": gap, "thickness_mm": t},
                    threshold={"required_gap_mm": round(need, 3),
                               "rule_text": rule["verdict"]["fail_if"]},
                    location=f.location,
                    evidence={"source": rule.get("source", {}),
                              "counterexample": rule.get("counterexample")},
                ))
    return out


@evaluator("hole_bend")
def hole_bend(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """SHM-502：冲孔到折弯面距离 ≥ 1.5T + R。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "hole_bend":
            continue
        m = f.measurements
        e = float(m["edge_to_bend_mm"])
        need = float(m["required_mm"])
        if e >= need:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"孔壁到折弯仅 {e}mm（需 ≥{need}mm = 1.5T+R，"
                     f"T={m['thickness_mm']}, R={m['bend_radius_mm']}）"),
            measured={"edge_to_bend_mm": e, "thickness_mm": m["thickness_mm"],
                      "bend_radius_mm": m["bend_radius_mm"], "diameter_mm": m["diameter_mm"]},
            threshold={"required_mm": need, "rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("draft_angle")
def draft_angle(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """PLA-403：拔模角应 ≥1°（常规 1°~2°，纹理面更大）。"""
    min_draft = float(ctx.get("min_draft_deg", 1.0))
    min_area = float(ctx.get("min_area_mm2", 5.0))
    bad = [f for f in features
           if f.type == "draft_face"
           and float(f.measurements["draft_deg"]) < min_draft
           and float(f.measurements["area_mm2"]) >= min_area]
    if not bad:
        return []
    faces = sorted({fi for f in bad for fi in f.source_faces})
    return [Finding(
        rule=rule["id"], feature_id="draft_faces",
        severity=rule.get("severity", "major"),
        message=f"存在 {len(bad)} 个无拔模（<{min_draft}°）成型面，共 {len(faces)} 个面",
        measured={"zero_draft_faces": len(bad),
                  "max_area_mm2": max(float(f.measurements["area_mm2"]) for f in bad)},
        threshold={"min_draft_deg": min_draft, "rule_text": rule["verdict"]["fail_if"]},
        location={"source_faces": faces},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("min_wall_thickness")
def min_wall_thickness(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-003：局部壁厚不得小于该工艺的最小值。

    阈值优先级：ctx.min_wall_mm > ctx.process 对应规则表 > 默认注塑 ABS。
    """
    process = ctx.get("process")
    thr = ctx.get("min_wall_mm")
    if thr is None and process:
        thr = ((rule.get("thresholds") or {}).get(process) or {}).get("min_wall_mm")
    if thr is None:
        thr = ((rule.get("thresholds") or {}).get("injection_molding_abs") or {}).get("min_wall_mm", 1.2)
    out: list[Finding] = []
    for f in features:
        if f.type != "wall" or f.confidence <= 0:
            continue
        m = f.measurements
        wall = float(m.get("p05_mm") or m.get("min_mm"))
        if wall >= float(thr):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=f"局部壁厚 {wall}mm 小于工艺下限 {thr}mm（工艺 {process or '默认'}）",
            measured={"wall_p05_mm": wall, "wall_min_mm": m.get("min_mm"),
                      "samples": m.get("samples")},
            threshold={"min_wall_mm": thr, "process": process,
                       "rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("tool_clearance")
def tool_clearance(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFA-210：紧固孔心到障碍面 ≥16mm。"""
    limit = float(ctx.get("min_clearance_mm", 16.0))
    out: list[Finding] = []
    for f in features:
        if f.type != "tool_clearance":
            continue
        c = float(f.measurements["clearance_mm"])
        if c >= limit:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=f"紧固孔周围操作空间仅 {c}mm（需 ≥{limit}mm）",
            measured={"clearance_mm": c, "diameter_mm": f.measurements.get("diameter_mm")},
            threshold={"min_clearance_mm": limit, "rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("chamfer_lead_in")
def chamfer_lead_in(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFA-204：销/孔导入倒角（宽 ≈0.1D，半锥角 <45°）。"""
    ratio = float(ctx.get("width_ratio", 0.1))
    max_angle = float(ctx.get("max_half_angle_deg", 45.0))
    chamfers = {f.measurements["hole_id"]: f for f in features if f.type == "chamfer"}
    missing = [f for f in features if f.type == "chamfer_missing"]

    out: list[Finding] = []
    for f in missing:
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=f"孔口无倒角（D={f.measurements['diameter_mm']}）：插入易在孔口卡住",
            measured={"diameter_mm": f.measurements["diameter_mm"]},
            threshold={"width_ratio": ratio, "rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    for hid, f in chamfers.items():
        m = f.measurements
        d, w, ang = float(m["diameter_mm"]), float(m["width_mm"]), float(m["half_angle_deg"])
        need = ratio * d
        if w >= need and ang < max_angle:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=f"孔口倒角不足：宽 {w}mm（需 ≥{need:.2f}）或半锥角 {ang}°（需 <{max_angle}°）",
            measured={"diameter_mm": d, "width_mm": w, "half_angle_deg": ang},
            threshold={"required_width_mm": round(need, 3), "max_half_angle_deg": max_angle,
                       "rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("opening_angle")
def opening_angle(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-102：孔口面与孔轴线夹角。

    ≥15° 硬失败；5~15° 灰区软提示；≤5° 通过。
    """
    out: list[Finding] = []
    for f in features:
        if f.type != "hole_opening":
            continue
        m = f.measurements
        ang = float(m["max_angle_deg"])
        if ang <= 5.0:
            continue
        hard = ang >= 15.0
        out.append(Finding(
            rule=rule["id"], feature_id=f.id,
            severity=rule.get("severity", "major") if hard else "minor",
            message=(f"孔口面与轴线夹角 {ang}°（≥15°，钻头易偏斜破边）" if hard
                     else f"孔口夹角 {ang}° 处于灰区（5~15°，建议铣平台）"),
            measured={"max_angle_deg": ang, "diameter_mm": m.get("diameter_mm")},
            threshold={"fail_deg": 15.0, "pass_deg": 5.0,
                       "rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("hole_edge")
def hole_edge(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-103：孔壁到外表面距离（韧带）。

    硬失败：e < 1.0D 或 e < 1.5mm
    软提示：e < 1.5D 或 e < 2mm（灰区，需工艺确认）
    """
    out: list[Finding] = []
    for f in features:
        if f.type != "hole_edge":
            continue
        m = f.measurements
        d, e = float(m["diameter_mm"]), float(m["edge_distance_mm"])
        hard = e < 1.0 * d or e < 1.5
        gray = (not hard) and (e < 1.5 * d or e < 2.0)
        if not (hard or gray):
            continue
        limit = 1.0 * d
        out.append(Finding(
            rule=rule["id"], feature_id=f.id,
            severity=rule.get("severity", "major") if hard else "minor",
            message=(f"孔壁到外表面仅 {e}mm（D={d}，需 ≥{limit:.1f}）" if hard
                     else f"孔边距 {e}mm 处于灰区（D={d}，建议 ≥{1.5*d:.1f}）"),
            measured={"diameter_mm": d, "edge_distance_mm": e},
            threshold={"min_edge": limit, "recommended": 1.5 * d,
                       "rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("fillet_standard")
def fillet_standard(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-110：内圆角半径必须在标准立铣刀半径系列内。

    同一半径的多个圆角聚合为一条 finding（避免同一条设计意图刷屏）。
    """
    std = ctx.get("standard_radii") or [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0,
                                        6.0, 8.0, 10.0, 12.0, 16.0]
    tol = float(ctx.get("radius_tol", 0.01))
    allow = bool(ctx.get("allow_custom_tool", False))
    if allow:
        return []

    groups: dict[float, list[Feature]] = {}
    for f in features:
        if f.type != "fillet" or f.confidence <= 0:
            continue
        groups.setdefault(round(float(f.measurements["radius_mm"]), 3), []).append(f)

    out: list[Finding] = []
    for r, fs in sorted(groups.items()):
        if any(abs(r - s) <= tol for s in std):
            continue
        nearest = min(std, key=lambda s: abs(r - s))
        faces = sorted({fi for f in fs for fi in f.source_faces})
        out.append(Finding(
            rule=rule["id"], feature_id=f"fillet_R{r}",
            severity=rule.get("severity", "major"),
            message=f"圆角 R{r} 不在标准刀具系列（最近 R{nearest}），共 {len(fs)} 处",
            measured={"radius_mm": r, "occurrences": len(fs)},
            threshold={"standard_radii": std, "nearest": nearest,
                       "rule_text": rule["verdict"]["fail_if"]},
            location={"source_faces": faces},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("min_graspable")
def min_graspable(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFA-209：可抓取最小尺寸。

    硬失败：厚度 ≤2mm，或外形 <2mm（必须镊子）
    软失败：外形 ≤15mm 且无处理辅助（手取困难）
    """
    out: list[Finding] = []
    aid = bool(ctx.get("has_handling_aid", False))
    for f in features:
        if f.type != "part":
            continue
        m = f.measurements
        t, s = float(m["thickness_mm"]), float(m["size_mm"])
        if t <= 2.0 or s < 2.0:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=f"可抓取尺寸不足：厚度 {t}mm（需 >2），外形 {s}mm（需 >15）",
                measured={"thickness_mm": t, "size_mm": s},
                threshold={"min_thickness_mm": 2.0, "min_size_mm": 15.0,
                           "rule_text": rule["verdict"]["fail_if"]},
                location=f.location,
                evidence={"source": rule.get("source", {}), "counterexample": rule.get("counterexample")},
            ))
        elif s <= 15.0 and not aid:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity="minor",
                message=f"外形 {s}mm（≤15）：手工抓取困难，建议用托盘/编带或加处理辅助",
                measured={"thickness_mm": t, "size_mm": s},
                threshold={"min_size_mm": 15.0, "rule_text": rule["verdict"]["fail_if"]},
                location=f.location,
                evidence={"source": rule.get("source", {}), "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("deep_hole_ratio")
def deep_hole_ratio(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-101：盲孔长径比超限（小孔 D≤6 取 5，其余取 8）。"""
    out: list[Finding] = []
    note = bool(ctx.get("has_deep_hole_note", False))
    for f in features:
        if f.type != "hole":
            continue
        m = f.measurements
        if not m.get("blind"):
            continue
        d, depth = float(m["diameter_mm"]), float(m["depth_mm"])
        if d <= 0:
            continue
        limit = 5.0 if d <= 6 else 8.0
        ratio = depth / d
        if ratio >= limit and not note:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=f"盲孔长径比 {ratio:.2f} 超限（D={d}mm, L={depth}mm, 限 {limit}）",
                measured={"diameter_mm": d, "depth_mm": depth, "ld_ratio": round(ratio, 3)},
                threshold={"ld_limit": limit, "rule_text": rule["verdict"]["fail_if"]},
                location=f.location,
                evidence={"source": rule.get("source", {}), "counterexample": rule.get("counterexample")},
            ))
    return out

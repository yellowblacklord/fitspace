# -*- coding: utf-8 -*-
"""评估器注册表：特征 + 规则 → findings。

评估器是纯函数：(features, rule, context) -> list[Finding]
context 放"图上有没有工艺标注"这类外部信息，检测器拿不到。
"""
from __future__ import annotations

from typing import Callable

from .features import Feature
from .findings import Finding
from . import materials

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


@evaluator("extractability")
def extractability(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-703：零件能否沿任一装配方向直接装入。"""
    blocked = [f for f in features if f.type == "part_extract" and f.measurements.get("blocked")]
    if not blocked:
        return []
    summ = next((f for f in features if f.type == "extract.summary"), None)
    ndirs = (summ.measurements.get("directions") if summ else None) or 1
    detail = "、".join(f"#{f.measurements['solid']}" for f in blocked[:6])
    return [Finding(
        rule=rule["id"], feature_id="extractability",
        severity=rule.get("severity", "major"),
        message=(f"{len(blocked)} 个零件在全部 {ndirs} 个方向上都装不进去：{detail}"
                 f"；需拆件、改结构或增加工艺开口"),
        measured={"blocked": len(blocked),
                  "parts": [f.measurements["solid"] for f in blocked],
                  "directions": ndirs},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={"directions": ndirs},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("motion_interference")
def motion_interference(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-702：运动过程中与其余零件碰撞。"""
    hits = [f for f in features if f.type == "motion_hit"]
    if not hits:
        return []
    worst = max(hits, key=lambda f: f.measurements["overlap_volume_mm3"])
    total = sum(float(f.measurements["overlap_volume_mm3"]) for f in hits)
    unit = {"deg": "°", "mm": "mm"}.get(worst.measurements.get("unit"), "")
    pose = worst.measurements.get("pose")
    return [Finding(
        rule=rule["id"], feature_id="motion", severity=rule.get("severity", "blocker"),
        message=(f"运动过程中发生干涉：最大重叠 {worst.measurements['overlap_volume_mm3']/1000:.2f} cm³"
                 f"（约 {pose}{unit} 处，零件 {worst.measurements['other_solid']}）；"
                 f"共 {len(hits)} 个姿态碰撞"),
        measured={"hits": len(hits), "total_volume_mm3": round(total, 2),
                  "worst_pose": pose, "worst_unit": worst.measurements.get("unit"),
                  "worst_volume_mm3": worst.measurements["overlap_volume_mm3"]},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={"worst_pose": pose, "unit": worst.measurements.get("unit")},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("interference")
def interference(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-701：装配体静态干涉。"""
    hits = [f for f in features if f.type == "interference"]
    allowed = [f for f in features if f.type == "interference_allowed"]
    if not hits:
        return []
    total = sum(float(f.measurements["overlap_volume_mm3"]) for f in hits)
    pairs = ", ".join(f"{f.measurements['solid_a']}×{f.measurements['solid_b']}" for f in hits[:5])
    more = "" if len(hits) <= 5 else f" 等 {len(hits)} 对"
    return [Finding(
        rule=rule["id"], feature_id="interference",
        severity=rule.get("severity", "blocker"),
        message=(f"发现 {len(hits)} 对零件干涉（合计 {total/1000:.2f} cm³）：{pairs}{more}"),
        measured={"pairs": len(hits), "total_volume_mm3": round(total, 2),
                  "declared_allowed": len(allowed)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={"pairs": [[f.measurements["solid_a"], f.measurements["solid_b"]] for f in hits]},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("trapped_powder")
def trapped_powder(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """AM-604：封闭内腔无法排粉。"""
    if ctx.get("allow_trapped_powder"):
        return []
    cavities = [f for f in features if f.type == "cavity"]
    if not cavities:
        return []
    total = sum(float(f.measurements.get("volume_mm3") or 0) for f in cavities)
    return [Finding(
        rule=rule["id"], feature_id="cavities", severity=rule.get("severity", "major"),
        message=(f"存在 {len(cavities)} 个封闭内腔（约 {total/1000:.1f} cm³），"
                 f"粉末无法排出，需加排粉孔或改为开放结构"),
        measured={"cavities": len(cavities), "total_volume_mm3": round(total, 1)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={"source_faces": []},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("overhang_support")
def overhang_support(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """AM-601：悬垂面超过阈值角度且面积可观，需要支撑。"""
    if ctx.get("allow_support"):
        return []
    min_total = float(ctx.get("min_overhang_area_mm2", 20.0))
    faces = [f for f in features if f.type == "overhang_face"]
    if not faces:
        return []
    total = sum(float(f.measurements["area_mm2"]) for f in faces)
    if total < min_total:
        return []
    summ = next((f for f in features if f.type == "overhang.summary"), None)
    sv = (summ.measurements.get("support_volume_mm3") if summ else None)
    msg = (f"存在 {len(faces)} 个悬垂面（合计 {total:.0f}mm²，超过自支撑角），"
           f"打印需支撑或改朝向")
    if sv:
        msg += f"；预估支撑体积 ≈ {sv/1000:.1f} cm³"
    return [Finding(
        rule=rule["id"], feature_id="overhang_faces", severity=rule.get("severity", "minor"),
        message=msg,
        measured={"faces": len(faces), "total_area_mm2": round(total, 1),
                  "support_volume_mm3": sv},
        threshold={"support_angle_deg": 45.0, "min_total_area_mm2": min_total,
                   "rule_text": rule["verdict"]["fail_if"]},
        location={"source_faces": [fi for f in faces for fi in f.source_faces]},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("min_hole_diameter")
def min_hole_diameter(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """AM-603：小于工艺下限的孔（打印会堵孔/变形）。"""
    process = ctx.get("process")
    thr = ctx.get("min_hole_mm")
    if thr is None and ctx.get("material"):
        thr = materials.threshold(ctx["material"], "min_hole_mm", process)
    if thr is None and process:
        thr = ((rule.get("thresholds") or {}).get(process) or {}).get("min_hole_mm")
    if thr is None:
        thr = 0.5
    out: list[Finding] = []
    for f in features:
        if f.type != "hole":
            continue
        d = float(f.measurements["diameter_mm"])
        if d >= float(thr):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "minor"),
            message=f"孔径 D{d}mm 小于工艺下限 {thr}mm（打印易堵孔或椭圆化）",
            measured={"diameter_mm": d},
            threshold={"min_hole_mm": thr, "rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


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


@evaluator("wall_uniformity")
def wall_uniformity(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """PLA-401：壁厚均匀性（p95/p05 超过比例阈值 → 厚薄差明显）。"""
    limit = ctx.get("max_wall_ratio")
    if limit is None:
        limit = ((rule.get("thresholds") or {}).get("default") or {}).get("max_ratio", 1.5)
    limit = float(limit)
    out: list[Finding] = []
    for f in features:
        if f.type != "wall" or f.id == "wall.summary" or f.confidence <= 0:
            continue
        m = f.measurements
        lo, hi = m.get("p10_mm") or m.get("p05_mm"), m.get("p90_mm") or m.get("p95_mm")
        if not lo or not hi or lo <= 0:
            continue
        ratio = hi / lo
        if ratio <= limit:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"壁厚不均：薄处 {lo}mm、厚处 {hi}mm（比值 {ratio:.2f} > {limit}），"
                     f"厚薄处易缩水/翘曲，需以 ≥3T 过渡或掏空"),
            measured={"p10_mm": lo, "p90_mm": hi, "max_mm": m.get("max_mm"), "ratio": round(ratio, 2)},
            threshold={"max_ratio": limit, "rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("wall_range")
def wall_range(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """PLA-402：壁厚必须落在材料合适区间（下限/上限）。"""
    process = ctx.get("process", "injection")
    lo = ctx.get("min_wall_mm")
    hi = ctx.get("max_wall_mm")
    if ctx.get("material"):
        if lo is None:
            lo = materials.threshold(ctx["material"], "min_wall_mm", process)
        if hi is None:
            hi = materials.threshold(ctx["material"], "max_wall_mm", process)
    out: list[Finding] = []
    for f in features:
        if f.type != "wall" or f.id == "wall.summary" or f.confidence <= 0:
            continue
        m = f.measurements
        thin, thick = m.get("p05_mm"), (m.get("p90_mm") or m.get("p95_mm"))
        bad = []
        if lo and thin and thin < float(lo):
            bad.append(f"薄处 {thin}mm < 下限 {lo}mm")
        if hi and thick and thick > float(hi):
            bad.append(f"厚处 {thick}mm > 上限 {hi}mm")
        if not bad:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message="壁厚超出材料区间：" + "；".join(bad),
            measured={"p05_mm": thin, "p90_mm": thick},
            threshold={"min_wall_mm": lo, "max_wall_mm": hi,
                       "rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("model_declared")
def model_declared(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-303：累积模型必须显式声明。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error"):
            continue
        if m.get("model_declared") and m.get("model_valid"):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"链 {m.get('chain_id')} 的累积模型未显式声明或非法"
                     f"（model={m.get('model')}）；必须写明 wc / rss / rss_corrected / monte_carlo"),
            measured={"model": m.get("model"), "declared": m.get("model_declared")},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("signed_sum")
def signed_sum(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-302：名义尺寸必须带符号叠加，不得取绝对值相加。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        rep = m.get("reported_nominal")
        if m.get("error") or rep is None:
            continue
        signed = float(m["signed_nominal"])
        absn = float(m["abs_nominal"])
        if abs(rep - absn) < 1e-6 and abs(rep - signed) > 1e-6:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"链 {m.get('chain_id')} 的名义尺寸用了绝对值相加："
                         f"报告 {rep} = Σ|nominal|（应为带符号 Σ sign·nominal = {signed}）"),
                measured={"reported": rep, "abs_sum": absn, "signed_sum": signed},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={},
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("rss_correction")
def rss_correction(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-304：RSS 报合格率必须带修正系数 Cf 与 Zi。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error"):
            continue
        if not m.get("claim_yield"):
            continue
        corr = m.get("correction") or {}
        ok = m.get("model") == "rss_corrected" and corr.get("Cf") and corr.get("Zi")
        if ok:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"链 {m.get('chain_id')} 用 {m.get('model')} 报合格率 "
                     f"{m.get('claim_yield')}，但缺修正系数 Cf/Zi；"
                     f"未修正的 RSS 结论偏乐观"),
            measured={"model": m.get("model"), "correction": corr,
                      "claim_yield": m.get("claim_yield")},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("dependent_links")
def dependent_links(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-307：装配小运动学调整必须作为依赖变量求解。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        ka = m.get("kinematic_adjustment") or {}
        if m.get("error") or not ka.get("present") or ka.get("modeled_as_dependent"):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"链 {m.get('chain_id')} 存在装配小运动学调整，但未作为依赖变量求解；"
                     f"按独立环处理会高估累积"),
            measured={"kinematic_adjustment": ka},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                    "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("linearized_validity")
def linearized_validity(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-308：线性化只在小变异附近成立。"""
    limit = float(ctx.get("max_variation_ratio", 0.1))
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error") or not m.get("linearized"):
            continue
        r = m.get("variation_ratio")
        if r is None or float(r) <= limit:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"链 {m.get('chain_id')} 的变异比 {r} 超过线性化上限 {limit}；"
                     f"应改用非线性或 Monte Carlo"),
            measured={"variation_ratio": r, "limit": limit},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                    "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("nonlinear_extremes")
def nonlinear_extremes(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-310：非线性装配函数必须在极值处求解。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error") or not m.get("nonlinear_function") or m.get("extremes_solved"):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"链 {m.get('chain_id')} 是非线性装配函数，但未在公差极值处求解；"
                     f"极值可能不对称，线性叠加会失真"),
            measured={"nonlinear_function": True, "extremes_solved": False},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                    "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("form_in_chain")
def form_in_chain(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-306：形位公差必须进链；MMC 不能宣称统计合格率。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error"):
            continue
        if m.get("form_tolerances") and not m.get("form_included"):
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"链 {m.get('chain_id')} 声明了形位公差却未计入累积模型；"
                         f"形位偏差与尺寸公差一样传播"),
                measured={"form_tolerances": m.get("form_tolerances")},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                        "counterexample": rule.get("counterexample")},
            ))
        elif m.get("mmc") is True and m.get("claim_yield"):
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"链 {m.get('chain_id')} 用 MMC 边界法结果宣称统计合格率 "
                         f"{m.get('claim_yield')}；MMC 本质是 WC 口径"),
                measured={"mmc": True, "claim_yield": m.get("claim_yield")},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                        "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("flatness_angle")
def flatness_angle(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-309：平面度必须转成转角 arctan(t/h)，不能按 0 处理。"""
    import math as _m
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error"):
            continue
        fl = m.get("flatness")
        if not fl:
            continue
        t, h = fl.get("t"), fl.get("h")
        if not m.get("flatness_angle_converted"):
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"链 {m.get('chain_id')} 的平面度 {t}mm 未转换为转角变异 "
                         f"arctan(t/h)（h={h}）"),
                measured={"flatness_t": t, "contact_h": h},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                        "counterexample": rule.get("counterexample")},
            ))
        elif t and h:
            need = _m.degrees(_m.atan(float(t) / float(h)))
            got = fl.get("angle_deg")
            if got is not None and abs(float(got) - need) > 0.05:
                out.append(Finding(
                    rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                    message=(f"链 {m.get('chain_id')} 的平面度转角算错：{got}° vs "
                             f"arctan({t}/{h})={need:.3f}°"),
                    measured={"given_deg": got, "expected_deg": round(need, 3)},
                    threshold={"rule_text": rule["verdict"]["fail_if"]},
                    location={}, evidence={"source": rule.get("source", {}),
                                            "counterexample": rule.get("counterexample")},
                ))
    return out


@evaluator("tol_mode")
def tol_mode(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-301：先分清分配还是分析；分配结果必须回代校验。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error"):
            continue
        mode = m.get("mode")
        if mode not in ("allocation", "analysis"):
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"链 {m.get('chain_id')} 未声明是分配还是分析（mode={mode}）；"
                         f"两种任务不能混谈"),
                measured={"mode": mode},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={},
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
        elif mode == "allocation" and not m.get("back_substitution"):
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"链 {m.get('chain_id')} 是分配任务，但分配结果未回代与 TASM 比较"),
                measured={"mode": mode},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={},
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("mean_shift_declared")
def mean_shift_declared(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-305：工序有单向漂移时 mi 必须显式给定。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error") or not m.get("process_drift"):
            continue
        if m.get("mean_shift"):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"链 {m.get('chain_id')} 声明了工序漂移，但未给均值漂移 mi；"
                     f"结果只能落在 WC 与 RSS 之间，不能按对称正态下结论"),
            measured={"process_drift": True, "mean_shift": None},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("flexible_rigid")
def flexible_rigid(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-311：柔性/薄壁件不能用刚体公差模型判定。"""
    RIGID = {"wc", "rss", "rss_corrected"}
    out: list[Finding] = []
    for f in features:
        if f.type != "tol_chain":
            continue
        m = f.measurements
        if m.get("error") or not m.get("flexible"):
            continue
        if m.get("model") in RIGID and not m.get("assembly_stress_checked"):
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"链 {m.get('chain_id')} 是可变形薄壁件，却只用刚体模型 {m.get('model')} "
                         f"下结论；未评估装配应力/连接过载"),
                measured={"flexible": True, "model": m.get("model")},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={},
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("tube_spec")
def tube_spec(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-705：机架方通规格与壁厚应在允许系列内。"""
    allowed = ctx.get("allowed_tube_specs") or [
        [100, 100, 5], [100, 50, 5], [50, 50, 3], [120, 100, 5], [120, 50, 3]
    ]
    tol = float(ctx.get("tube_tol_mm") or 1.0)
    bad = []
    for f in features:
        if f.type != "frame_tube":
            continue
        m = f.measurements
        dims = m.get("dims_mm") or []
        if len(dims) < 2:
            continue
        cross = (dims[0], dims[1])
        t = m.get("thickness_mm")
        ok = False
        for spec in allowed:
            a, b, wt = spec[0], spec[1], spec[2]
            lo, hi = sorted((a, b))
            if abs(cross[0] - hi) <= tol and abs(cross[1] - lo) <= tol \
                    and (t is None or abs(float(t) - wt) <= max(0.5, 0.2 * wt)):
                ok = True
                break
        if not ok:
            bad.append((m.get("solid"), cross, t))
    if not bad:
        return []
    detail = "、".join(f"#{s} {a}×{b} t={t}" for s, (a, b), t in bad[:6])
    return [Finding(
        rule=rule["id"], feature_id="tubes",
        severity=rule.get("severity", "minor"),
        message=(f"{len(bad)} 根方通不在允许系列内：{detail}；" 
                 f"允许 {allowed}"),
        measured={"tubes": len(bad), "allowed": allowed},
        threshold={"allowed_specs": allowed, "rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("max_gap")
def max_gap(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-704：声明的配合对之间缝隙不得超过上限（焊接件封板 ≤1mm）。"""
    limit = float(ctx.get("max_gap_mm") or rule.get("thresholds", {}).get("default", {}).get("max_gap_mm") or 1.0)
    bad = [f for f in features if f.type == "gap_pair" and float(f.measurements["gap_mm"]) > limit]
    if not bad:
        return []
    detail = "、".join(f"#{f.measurements['solid_a']}×{f.measurements['solid_b']} {f.measurements['gap_mm']}mm"
                       for f in bad[:6])
    return [Finding(
        rule=rule["id"], feature_id="gap_pairs",
        severity=rule.get("severity", "major"),
        message=(f"{len(bad)} 对配合零件缝隙超过 {limit}mm：{detail}；"
                 f"焊接/装配前需修配或加垫"),
        measured={"pairs": len(bad),
                  "max_gap_mm": max(float(f.measurements["gap_mm"]) for f in bad)},
        threshold={"max_gap_mm": limit, "rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


def _fit_side(p):
    """配合判定侧：孔 H → 轴；轴 h → 孔；返回 (letter, grade) 或 None。"""
    if p["hole_letter"] == "H" and p["shaft_letter"]:
        return p["shaft_letter"], p["shaft_grade"]
    if (p["shaft_letter"] or "").lower() == "h":
        return p["hole_letter"], p["hole_grade"]
    return None


@evaluator("fit_base_system")
def fit_base_system(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-124：D≤500 优先基孔制（孔的基本偏差应为 H）。"""
    from . import fits

    out: list[Finding] = []
    for it in ctx.get("fit_pairs_base") or []:
        spec = it.get("fit")
        if not spec:
            continue
        try:
            p = fits.parse_fit(spec)
        except Exception:
            continue
        D = it.get("D_mm")
        if D is not None and float(D) > 500:
            continue
        if p["hole_letter"] in ("H", "JS"):
            continue
        if it.get("base_shaft_reason"):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f"base_{spec}", severity=rule.get("severity", "minor"),
            message=(f"配合 {spec} 的孔基本偏差为 {p['hole_letter']}，不是基孔制；"
                     f"D≤500 一般应优先基孔制（除非与标准件/轴承配合并声明原因）"),
            measured={"fit": spec, "hole_letter": p["hole_letter"]},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                   "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("fit_grade_range")
def fit_grade_range(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-125：基本偏差代号应落在推荐等级区间。"""
    from . import fits

    thr = (rule.get("thresholds") or {}).get("default", {})
    ranges = {k: list(v) for k, v in (thr.get("grade_ranges") or {}).items()}
    no_rec = set(thr.get("not_recommended") or [])
    out: list[Finding] = []
    for it in ctx.get("fit_pairs_grades") or []:
        spec = it.get("fit")
        if not spec:
            continue
        try:
            p = fits.parse_fit(spec)
        except Exception:
            continue
        side = _fit_side(p)
        if not side:
            continue
        letter, grade = side
        key = letter.lower()
        if key in no_rec and not it.get("exception"):
            out.append(Finding(
                rule=rule["id"], feature_id=f"grade_{spec}",
                severity=rule.get("severity", "minor"),
                message=f"配合 {spec} 使用了不推荐的基本偏差 {letter}（需显式声明例外）",
                measured={"fit": spec, "letter": letter},
                threshold={"not_recommended": sorted(no_rec),
                           "rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                       "counterexample": rule.get("counterexample")},
            ))
            continue
        rng = ranges.get(key)
        if rng and not (rng[0] <= int(grade) <= rng[1]):
            out.append(Finding(
                rule=rule["id"], feature_id=f"grade_{spec}",
                severity=rule.get("severity", "minor"),
                message=(f"配合 {spec}：{letter} 的等级 IT{grade} 不在推荐区间 "
                         f"IT{rng[0]}~IT{rng[1]}"),
                measured={"fit": spec, "letter": letter, "grade": grade,
                          "recommended": rng},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                       "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("fit_disassembly")
def fit_disassembly(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-126：按装拆频次选基本偏差集合。"""
    from . import fits

    thr = (rule.get("thresholds") or {}).get("default", {})
    sets = {k: set(v) for k, v in (thr.get("sets") or {}).items()}
    out: list[Finding] = []
    for it in ctx.get("fit_pairs_disassembly") or []:
        spec = it.get("fit")
        freq = it.get("freq")
        if not spec or freq not in sets:
            continue
        try:
            p = fits.parse_fit(spec)
        except Exception:
            continue
        side = _fit_side(p)
        if not side:
            continue
        letter = side[0]
        if letter in sets[freq] or letter.lower() in sets[freq]:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f"freq_{spec}", severity=rule.get("severity", "major"),
            message=(f"配合 {spec}（装拆频次 {freq}）用了 {letter}，"
                     f"该频次宜用 {sorted(sets[freq])}"),
            measured={"fit": spec, "freq": freq, "letter": letter,
                      "allowed": sorted(sets[freq])},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                   "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("fit_precision_form")
def fit_precision_form(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-127：精确用孔的连接形式 Ⅰ~Ⅴ 应配对应配合。"""
    thr = (rule.get("thresholds") or {}).get("default", {})
    mapping = {str(k): str(v) for k, v in (thr.get("fit_by_form") or {}).items()}
    lo, hi = (thr.get("diameter_range_mm") or [2, 18])[:2]
    out: list[Finding] = []
    for it in ctx.get("fit_pairs_precision") or []:
        spec = it.get("fit")
        form = str(it.get("form") or "").upper()
        D = it.get("D_mm")
        if not spec or form not in mapping:
            continue
        if D is not None and not (float(lo) <= float(D) <= float(hi)):
            continue
        want = mapping[form]
        norm = spec.replace(" ", "").upper()
        if norm == want.upper():
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f"form_{form}", severity=rule.get("severity", "minor"),
            message=f"连接形式 {form} 声明配合 {spec}，表值应为 {want}",
            measured={"fit": spec, "form": form, "expected": want},
            threshold={"fit_by_form": mapping, "rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                   "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("fit_nature")
def fit_nature(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-128：p/r/s 的配合性质随孔等级与直径翻转。"""
    from . import fits

    thr = (rule.get("thresholds") or {}).get("default", {})
    out: list[Finding] = []
    for it in ctx.get("fit_pairs_nature") or []:
        spec = it.get("fit")
        declared = (it.get("nature") or "").lower()
        D = it.get("D_mm")
        if not spec:
            continue
        try:
            p = fits.parse_fit(spec)
        except Exception:
            continue
        letter = (p["shaft_letter"] or "").lower()
        hole = f"{p['hole_letter']}{p['hole_grade']}"
        expected = None
        if letter == "p":
            if hole in ("H6", "H7"):
                expected = "interference"
            elif hole == "H8":
                expected = "transition"
        elif letter == "r":
            if hole == "H8" and D is not None and float(D) > float(thr.get("r_over_if_d_gt_mm", 100)):
                expected = "interference"
            elif hole in ("H6", "H7", "H8"):
                expected = "transition"
        elif letter == "s":
            if it.get("assembly_method") not in (thr.get("s_methods") or ["press", "thermal"]):
                out.append(Finding(
                    rule=rule["id"], feature_id=f"s_{spec}", severity=rule.get("severity", "major"),
                    message=f"配合 {spec} 用了 s（永久/半永久），需声明装配方法 press/thermal",
                    measured={"fit": spec, "assembly_method": it.get("assembly_method")},
                    threshold={"rule_text": rule["verdict"]["fail_if"]},
                    location={}, evidence={"source": rule.get("source", {}),
                                           "counterexample": rule.get("counterexample")},
                ))
            continue
        elif letter in ("t", "v", "x", "y", "z"):
            if not it.get("exception"):
                out.append(Finding(
                    rule=rule["id"], feature_id=f"nr_{spec}", severity=rule.get("severity", "minor"),
                    message=f"配合 {spec} 的基本偏差 {letter} 不推荐使用（需声明例外）",
                    measured={"fit": spec, "letter": letter},
                    threshold={"rule_text": rule["verdict"]["fail_if"]},
                    location={}, evidence={"source": rule.get("source", {}),
                                           "counterexample": rule.get("counterexample")},
                ))
            continue
        if expected and declared and declared != expected:
            out.append(Finding(
                rule=rule["id"], feature_id=f"nat_{spec}", severity=rule.get("severity", "major"),
                message=(f"配合 {spec}（D={D}）按孔等级应为 {expected}，"
                         f"声明为 {declared}"),
                measured={"fit": spec, "declared": declared, "expected": expected,
                          "diameter_mm": D},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                       "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("forging_draft")
def forging_draft(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-132：模锻外斜度按 H/B、L/B 查表；内斜度需额外 +2°。"""
    thr = (rule.get("thresholds") or {}).get("default", {})
    bins = list(thr.get("HR_ratio_bins") or [1.0, 3.0, 4.5, 6.5])
    tab_le = list(thr.get("outer_draft_deg_LB_le_1_5") or [5, 7, 10, 12, 15])
    tab_gt = list(thr.get("outer_draft_deg_LB_gt_1_5") or [5, 5, 7, 10, 12])
    inner_extra = float((thr.get("inner_extra_deg") or [2, 3])[0])
    min_draft = float(thr.get("min_draft_deg", 3.0))
    pull = ctx.get("parting_dir") or ctx.get("pull_dir") or [0.0, 0.0, 1.0]
    bbox = None
    for f in features:
        if f.type == "drafts.summary":
            bbox = f.measurements.get("bbox")
            break
    if not bbox:
        return []
    ext = [bbox[i + 3] - bbox[i] for i in range(3)]
    k = max(range(3), key=lambda i: abs(pull[i]))
    H = ext[k]
    others = sorted(ext[i] for i in range(3) if i != k)
    B, L = others[0], others[1]
    if B <= 0:
        return []
    HB, LB = H / B, L / B
    table = tab_gt if LB > 1.5 else tab_le
    need = table[-1]
    for i, lim in enumerate(bins):
        if HB <= lim:
            need = table[i]
            break
    need = max(float(need), min_draft)
    bad = []
    for f in features:
        if f.type != "draft_face":
            continue
        d = float(f.measurements["draft_deg"])
        if d + 1e-6 < need:
            bad.append((d, float(f.measurements.get("area_mm2") or 0)))
    if not bad:
        return []
    worst = min(bad, key=lambda x: x[0])
    return [Finding(
        rule=rule["id"], feature_id="forging_draft_faces",
        severity=rule.get("severity", "major"),
        message=(f"模锻斜度不足：{len(bad)} 个成型面低于表值 {need:.0f}°"
                 f"（H/B={HB:.2f}，L/B={LB:.2f}；最差 {worst[0]:.1f}°）"),
        measured={"H": round(H, 1), "B": round(B, 1), "L": round(L, 1),
                  "HB": round(HB, 2), "LB": round(LB, 2),
                  "required_deg": need, "bad_faces": len(bad),
                  "worst_deg": round(worst[0], 2)},
        threshold={"HR_ratio_bins": bins, "outer_deg": table,
                   "inner_extra_deg": inner_extra, "rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("axis_gap")
def axis_gap(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-712：声明的零件对三向最小正间隙 ≥ 限值。"""
    limit = float(ctx.get("axis_gap_min_mm")
                  or (rule.get("thresholds") or {}).get("default", {}).get("min_mm", 2.0))
    bad = []
    for f in features:
        if f.type != "axis_gap":
            continue
        m = f.measurements
        if m.get("min_positive_mm", 0) <= 0:
            continue
        if float(m["min_positive_mm"]) + 1e-6 >= limit:
            continue
        bad.append(m)
    if not bad:
        return []
    detail = "、".join(
        f"#{m['solid_a']}×{m['solid_b']} dx={m['dx_mm']} dy={m['dy_mm']} dz={m['dz_mm']}"
        for m in bad[:6])
    return [Finding(
        rule=rule["id"], feature_id="axis_gap_pairs",
        severity=rule.get("severity", "major"),
        message=f"{len(bad)} 对零件三向最小正间隙小于 {limit}mm：{detail}",
        measured={"pairs": len(bad),
                  "min_positive_mm": min(float(m["min_positive_mm"]) for m in bad)},
        threshold={"min_mm": limit, "rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("hole_pattern_chain")
def hole_pattern_chain(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-709：孔间距偏差按标注法——链式 SM/(n−1)、阶梯 SM/2，n>3 不用链式。"""
    thr = (rule.get("thresholds") or {}).get("default", {})
    max_chain_n = int(thr.get("max_chain_n", 3))
    out: list[Finding] = []
    for it in ctx.get("hole_patterns_chain") or []:
        try:
            n = int(it.get("n"))
            sm = float(it.get("SM_mm"))
        except Exception:
            continue
        method = str(it.get("method") or "").lower()
        declared = it.get("declared_tol_mm")
        if method == "chain":
            if n > max_chain_n:
                out.append(Finding(
                    rule=rule["id"], feature_id=f"pattern_{it.get('id', n)}",
                    severity=rule.get("severity", "major"),
                    message=(f"链式标注 {n} 孔（n>{max_chain_n}）：偏差累积到 SM/(n−1)="
                             f"{sm/(n-1):.3f}mm，应改阶梯式或分段标注"),
                    measured={"n": n, "method": method, "SM_mm": sm,
                              "allowed_mm": round(sm / max(n - 1, 1), 3)},
                    threshold={"rule_text": rule["verdict"]["fail_if"]},
                    location={}, evidence={"source": rule.get("source", {}),
                                           "counterexample": rule.get("counterexample")},
                ))
                continue
            allowed = sm / max(n - 1, 1)
        elif method in ("step", "stepped", "ladder"):
            allowed = sm / 2.0
        else:
            continue
        if declared is not None and float(declared) > allowed + 1e-9:
            out.append(Finding(
                rule=rule["id"], feature_id=f"pattern_{it.get('id', n)}",
                severity=rule.get("severity", "major"),
                message=(f"孔间距声明偏差 ±{float(declared):.3f}mm 超过 {method} 标注允许的 "
                         f"±{allowed:.3f}mm（SM={sm}mm）"),
                measured={"n": n, "method": method, "SM_mm": sm,
                          "declared_mm": float(declared), "allowed_mm": round(allowed, 3)},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                       "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("hole_pattern_form")
def hole_pattern_form(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-710：直接排列孔间距偏差按连接形式 Ⅰ~Ⅴ 折减。"""
    thr = (rule.get("thresholds") or {}).get("default", {})
    k_bolt = list(thr.get("k_bolt") or [1.0, 0.7, 0.5, 0.45, 0.35])
    k_screw = list(thr.get("k_screw") or [0.5, 0.35, 0.25, 0.225, 0.175])
    forms = ["I", "II", "III", "IV", "V"]
    out: list[Finding] = []
    for it in ctx.get("hole_patterns_form") or []:
        form = str(it.get("form") or "").upper()
        fast = str(it.get("fastener") or "bolt").lower()
        if form not in forms:
            continue
        idx = forms.index(form)
        k = k_screw[idx] if fast in ("screw", "pin", "dowel") else k_bolt[idx]
        try:
            sm = float(it.get("SM_mm"))
        except Exception:
            continue
        allowed = k * sm
        declared = it.get("declared_tol_mm")
        if declared is not None and float(declared) > allowed + 1e-9:
            out.append(Finding(
                rule=rule["id"], feature_id=f"form_{form}",
                severity=rule.get("severity", "major"),
                message=(f"连接形式 {form}（{fast}）允许 ±{allowed:.3f}mm"
                         f"（k={k}×SM={sm}mm），声明 ±{float(declared):.3f}mm 超限"),
                measured={"form": form, "fastener": fast, "k": k, "SM_mm": sm,
                          "declared_mm": float(declared), "allowed_mm": round(allowed, 3)},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                       "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("hole_pattern_csk")
def hole_pattern_csk(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-711：沉头/鱼眼孔的孔间距偏差须折减。"""
    thr = (rule.get("thresholds") or {}).get("default", {})
    factor = {"csk": float(thr.get("csk_factor", 0.6)),
              "fisheye": float(thr.get("fisheye_factor", 0.8))}
    out: list[Finding] = []
    for it in ctx.get("hole_patterns_csk") or []:
        kind = str(it.get("type") or "").lower()
        if kind not in factor:
            continue
        try:
            base = float(it.get("base_dl_mm"))
        except Exception:
            continue
        allowed = factor[kind] * base
        declared = it.get("declared_tol_mm")
        if declared is not None and float(declared) > allowed + 1e-9:
            out.append(Finding(
                rule=rule["id"], feature_id=f"{kind}",
                severity=rule.get("severity", "major"),
                message=(f"{'沉头孔' if kind == 'csk' else '鱼眼孔'}间距偏差应折减为 "
                         f"{factor[kind]}×ΔL={allowed:.3f}mm，声明 ±{float(declared):.3f}mm 超限"),
                measured={"type": kind, "base_dl_mm": base, "factor": factor[kind],
                          "declared_mm": float(declared), "allowed_mm": round(allowed, 3)},
                threshold={"rule_text": rule["verdict"]["fail_if"]},
                location={}, evidence={"source": rule.get("source", {}),
                                       "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("tol_statistical")
def tol_statistical(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-312：统计法必须声明分布系数/置信水平，且结果落在 [T0Q, T0L]。"""
    import math

    f = next((x for x in features if x.type == "tol_chain"), None)
    if not f or f.confidence <= 0:
        return []
    m = f.measurements
    raw = m.get("raw") or {}
    if not raw.get("statistical"):
        return []          # 未声明统计法意图 → 不适用
    model = str(raw.get("model") or m.get("model") or "").lower()
    if model not in ("rss", "rss_corrected", "statistical", "monte_carlo"):
        return []
    thr = (rule.get("thresholds") or {}).get("default", {})
    k_by_dist = thr.get("k_by_dist") or {
        "normal": 1.0, "triangular": 1.22, "uniform": 1.73, "rayleigh": 1.14, "skew": 1.17}
    k_by_conf = thr.get("k_by_confidence_pct") or {
        "99.73": 1.0, "99.5": 1.06, "99": 1.16, "98": 1.29, "95": 1.52, "90": 1.82}
    comps = raw.get("components") or m.get("components") or []
    problems = []
    missing = [c.get("id") for c in comps
               if not isinstance(c.get("k"), (int, float)) and not c.get("dist")]
    if missing:
        problems.append(f"未声明分布/系数：{','.join(str(x) for x in missing)}")
    conf = raw.get("confidence")
    k0 = raw.get("k0")
    if conf is not None:
        want = k_by_conf.get(str(conf).rstrip("0").rstrip(".")) or k_by_conf.get(str(conf))
        if want is not None and k0 is not None and abs(float(k0) - float(want)) > 1e-6:
            problems.append(f"k0={k0} 与置信水平 {conf}% 的表值 {want} 不符")
    if k0 is None and conf is not None:
        want = k_by_conf.get(str(conf)) or k_by_conf.get(str(conf).rstrip("0").rstrip("."))
        k0 = want if want is not None else 1.0
    k0 = float(k0 if k0 is not None else 1.0)
    t0q = math.sqrt(sum((float(c["tol"])) ** 2 for c in comps))
    k_i = []
    for c in comps:
        k = c.get("k")
        if not isinstance(k, (int, float)):
            k = k_by_dist.get(str(c.get("dist") or "").lower(), 1.0)
        k_i.append(float(k))
    t0s = (1.0 / max(k0, 1e-9)) * math.sqrt(sum((k_i[i] * float(comps[i]["tol"])) ** 2
                                                  for i in range(len(comps))))
    t0l = float(m.get("wc") or 0)
    if t0l > 0 and not (t0q - 1e-9 <= t0s <= t0l + 1e-9):
        problems.append(f"T0S={t0s:.4f} 越出 [{t0q:.4f}, {t0l:.4f}]")
    if not problems:
        return []
    return [Finding(
        rule=rule["id"], feature_id="tol_chain", severity=rule.get("severity", "minor"),
        message="；".join(problems),
        measured={"model": model, "T0Q": round(t0q, 4), "T0S": round(t0s, 4),
                  "T0L": round(t0l, 4), "k0": k0, "confidence": conf},
        threshold={"k_by_dist": k_by_dist, "rule_text": rule["verdict"]["fail_if"]},
        location={}, evidence={"source": rule.get("source", {}),
                               "counterexample": rule.get("counterexample")},
    )]


@evaluator("tol_equal_allocation")
def tol_equal_allocation(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """TOL-313：等公差分配——各环公差 ≤ 平均公差，且回代不超 T0。"""
    import math

    f = next((x for x in features if x.type == "tol_chain"), None)
    if not f or f.confidence <= 0:
        return []
    m = f.measurements
    raw = m.get("raw") or {}
    comps = raw.get("components") or m.get("components") or []
    if not comps:
        return []
    thr = (rule.get("thresholds") or {}).get("default", {})
    rel = float(thr.get("rel_tol", 0.01))
    alloc = raw.get("allocation") or raw.get("allocation_method")
    if not alloc:
        return []          # 未声明按等公差分配 → 不适用
    method = str(alloc).lower()
    t0 = m.get("tasm") or (raw.get("TASM") or {}).get("value")
    if not t0 or float(t0) <= 0:
        return []
    t0 = float(t0)
    sum_abs = sum(abs(float(c.get("sign", 1))) for c in comps)
    n = len(comps)
    if method in ("wc", "equal", "equal_wc"):
        tav = t0 / max(sum_abs, 1e-9)
    elif method in ("statistical", "rss"):
        tav = t0 / math.sqrt(n)
    else:
        k = float(raw.get("k") or 1.0)
        tav = t0 / max(k * math.sqrt(n), 1e-9)
    bad = [c for c in comps if float(c["tol"]) > tav * (1 + rel)]
    back = sum(abs(float(c.get("sign", 1))) * float(c["tol"]) for c in comps)
    probs = []
    if bad:
        probs.append("超平均公差： " + "、".join(
            f"{c.get('id')}({c['tol']}>{tav:.4f})" for c in bad))
    if back > t0 * (1 + rel):
        probs.append(f"回代 Σ|ξ|T={back:.4f} > T0={t0:.4f}")
    if not probs:
        return []
    return [Finding(
        rule=rule["id"], feature_id="tol_chain", severity=rule.get("severity", "minor"),
        message="；".join(probs),
        measured={"method": method, "T0": t0, "Tav": round(tav, 4),
                  "m": n, "back_substitution": round(back, 4)},
        threshold={"rel_tol": rel, "rule_text": rule["verdict"]["fail_if"]},
        location={}, evidence={"source": rule.get("source", {}),
                               "counterexample": rule.get("counterexample")},
    )]


@evaluator("cast_wall_uniformity")
def cast_wall_uniformity(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-129：铸件壁厚均匀性——厚薄比不超过上限。"""
    limit = float(ctx.get("max_wall_ratio")
                  or (rule.get("thresholds") or {}).get("default", {}).get("max_ratio", 2.0))
    out: list[Finding] = []
    for f in features:
        if f.type != "wall" or f.id == "wall.summary" or f.confidence <= 0:
            continue
        m = f.measurements
        lo = float(m.get("p05_mm") or 0)
        hi = float(m.get("max_mm") or 0)
        if lo <= 0 or hi <= 0:
            continue
        ratio = hi / lo
        if ratio <= limit + 1e-6:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"壁厚比 {ratio:.1f}（最薄 {lo}mm / 最厚 {hi}mm）超过上限 {limit}；"
                     f"厚薄突变易缩孔、热裂"),
            measured={"p05_mm": lo, "max_mm": hi, "ratio": round(ratio, 2),
                      "limit": limit},
            threshold={"max_ratio": limit, "rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                   "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("pierce_min_hole")
def pierce_min_hole(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-130：冲裁最小孔径 ≥ 系数 × 板厚。"""
    factor = float(ctx.get("pierce_factor")
                   or (rule.get("thresholds") or {}).get("default", {}).get("factor", 0.8))
    t = None
    for f in features:
        if f.type == "wall" and f.id == "wall.summary":
            m = f.measurements
            t = m.get("p05_mm") or m.get("median_mm")
            break
    if not t:
        return []
    need = factor * float(t)
    out: list[Finding] = []
    for f in features:
        if f.type != "hole":
            continue
        d = float(f.measurements.get("diameter_mm") or 0)
        if d <= 0 or d + 1e-6 >= need:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "minor"),
            message=(f"孔径 {d}mm 小于最小冲裁孔径 {need:.2f}mm（{factor}×T，T={t}mm）；"
                     f"冲头易断、孔口毛刺大"),
            measured={"diameter_mm": d, "thickness_mm": float(t),
                      "required_mm": round(need, 2)},
            threshold={"factor": factor, "rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                   "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("bore_min_diameter")
def bore_min_diameter(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-131：箱体镗孔最小直径。"""
    dmin = float(ctx.get("min_bore_mm")
                 or (rule.get("thresholds") or {}).get("default", {}).get("min_bore_mm", 70.0))
    out: list[Finding] = []
    for it in ctx.get("bores_mm") or []:
        try:
            d = float(it if not isinstance(it, dict) else it.get("diameter_mm"))
        except Exception:
            continue
        if d + 1e-6 >= dmin:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f"bore_D{d:g}", severity=rule.get("severity", "major"),
            message=f"镗孔 φ{d:g} 小于最小镗孔直径 φ{dmin:g}；小孔只能钻/铰，镗杆进不去",
            measured={"diameter_mm": d, "required_mm": dmin},
            threshold={"min_bore_mm": dmin, "rule_text": rule["verdict"]["fail_if"]},
            location={}, evidence={"source": rule.get("source", {}),
                                   "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("chamfer_by_d")
def chamfer_by_d(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-122：未注倒角 C 按被倒角要素公称直径 D(d) 分档（手册表1-5-24）。"""
    bins = (rule.get("thresholds") or {}).get("default", {}).get(
        "D_bins_mm", [5, 30, 100, 250, 500, 1000])
    cs = (rule.get("thresholds") or {}).get("default", {}).get(
        "C_mm", [0.2, 0.5, 1, 2, 3, 4, 5])
    tol = float(ctx.get("chamfer_tol_mm") or 0.05)
    elems = ctx.get("chamfer_elements") or []
    out: list[Finding] = []
    for e in elems:
        try:
            d = float(e.get("diameter_mm"))
            c = float(e.get("chamfer_mm"))
        except Exception:
            continue
        need = cs[-1]
        for i, lim in enumerate(bins):
            if d <= float(lim):
                need = float(cs[i])
                break
        if c + tol >= need:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f"chamfer_D{int(d)}",
            severity=rule.get("severity", "minor"),
            message=(f"要素 D{d:g}mm 的倒角 C{c:g} 小于手册表值 C{need:g}"),
            measured={"diameter_mm": d, "chamfer_mm": c, "required_mm": need},
            threshold={"D_bins_mm": bins, "C_mm": cs, "rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("fit_grade_step")
def fit_grade_step(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-123：D≤500 且达 IT8 及更精时，孔比轴低一级（孔号=轴号+1）。"""
    from . import fits

    items = ctx.get("fits_declared") or []
    out: list[Finding] = []
    for it in items:
        spec = it.get("fit")
        if not spec:
            continue
        try:
            p = fits.parse_fit(spec)
        except Exception:
            continue
        if p["shaft_letter"] is None or p["shaft_grade"] is None:
            continue
        D = it.get("D_mm")
        if D is not None and float(D) > 500:
            continue
        hg, sg = p["hole_grade"], p["shaft_grade"]
        if sg > 8:
            continue
        if hg == sg + 1:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f"fit_{spec}",
            severity=rule.get("severity", "major"),
            message=(f"配合 {spec}：孔 IT{hg} / 轴 IT{sg}，同级或级差不对；"
                     f"D≤500 且 ≤IT8 时应孔比轴低一级（如 H{sg+1}/{p['shaft_letter']}{sg}）"),
            measured={"fit": spec, "hole_grade": hg, "shaft_grade": sg,
                      "diameter_mm": D},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("casting_min_wall")
def casting_min_wall(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-120：铸件最小可浇铸壁厚按铸造方法/牌号取值。"""
    method = (ctx.get("casting_method") or "sand").lower()
    grade = (ctx.get("material_grade") or "").upper()
    table = (rule.get("thresholds") or {}).get("default", {})
    need = None
    if method in ("steel", "casting_steel", "sand_steel"):
        need = float(table.get("casting_steel_sand", 8.0))
    elif method in ("gray_iron", "ht", "casting_gray_iron"):
        by = table.get("casting_gray_iron_by_grade") or {
            "HT100": 4, "HT150": 4, "HT200": 6, "HT250": 8, "HT300": 15, "HT350": 15}
        need = float(by.get(grade) or table.get("casting_gray_iron", 5.0))
    elif method in ("ductile_iron", "qt"):
        need = float(table.get("casting_ductile_iron", 5.0))
    elif method in ("malleable_iron", "kt"):
        need = float(table.get("casting_malleable_iron", 3.0))
    if need is None:
        need = float(ctx.get("min_wall_mm") or table.get("casting", 5.0))
    out: list[Finding] = []
    for f in features:
        if f.type != "wall" or f.id == "wall.summary" or f.confidence <= 0:
            continue
        m = f.measurements
        wall = float(m.get("p05_mm") or m.get("min_mm") or 0)
        if wall <= 0 or wall + 1e-6 >= need:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"局部壁厚 {wall}mm 小于 {method}/{grade or '默认'} 的最小可浇铸壁厚 {need}mm"),
            measured={"wall_p05_mm": wall, "wall_min_mm": m.get("min_mm"),
                      "casting_method": method, "material_grade": grade},
            threshold={"min_wall_mm": need, "rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("casting_draft")
def casting_draft(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-121：铸件结构斜度按拔模高度分档（h<25→11.5°，25~500→3°，>500→1°）。"""
    pull = ctx.get("pull_dir") or [0.0, 0.0, 1.0]
    table = (rule.get("thresholds") or {}).get("by_height_mm") or {
        "lt25": 11.5, "25_500": 3.0, "gt500": 1.0}
    min_area = float(ctx.get("min_area_mm2") or 5.0)
    bad = []
    for f in features:
        if f.type != "draft_face":
            continue
        m = f.measurements
        area = float(m.get("area_mm2") or 0)
        if area < min_area:
            continue
        bb = m.get("bbox")
        h = None
        if bb and len(bb) == 6:
            ext = [bb[i + 3] - bb[i] for i in range(3)]
            k = max(range(3), key=lambda i: abs(pull[i]))
            h = ext[k]
        if h is None:
            continue
        need = float(table["lt25"]) if h < 25 else (float(table["25_500"]) if h <= 500 else float(table["gt500"]))
        draft = float(m["draft_deg"])
        if draft + 1e-6 >= need:
            continue
        bad.append((draft, h, need, f))
    if not bad:
        return []
    worst = min(bad, key=lambda x: x[0] - x[2])
    faces = sorted({fi for _, _, _, f in bad for fi in f.source_faces})
    return [Finding(
        rule=rule["id"], feature_id="casting_draft_faces",
        severity=rule.get("severity", "major"),
        message=(f"存在 {len(bad)} 个成型面斜度不足（最差 {worst[0]:.1f}°，"
                 f"高 {worst[1]:.0f}mm 需 ≥{worst[2]:.1f}°），共 {len(faces)} 个面"),
        measured={"bad_faces": len(bad), "worst_draft_deg": round(worst[0], 2),
                  "worst_height_mm": round(worst[1], 1), "required_deg": worst[2]},
        threshold={"by_height_mm": table, "rule_text": rule["verdict"]["fail_if"]},
        location={"source_faces": faces},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("column_bracket")
def column_bracket(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-708：立柱最小截面应按长度分档。"""
    brackets = ctx.get("column_brackets") or \
        (rule.get("thresholds") or {}).get("default", {}).get("brackets") or \
        [[500, 35], [750, 50], [1200, 75], [100000, 100]]
    brackets = sorted([[float(a), float(b)] for a, b in brackets])
    out: list[Finding] = []
    for f in features:
        if f.type != "column":
            continue
        m = f.measurements
        L = float(m.get("length_mm") or 0)
        D = float(m.get("section_mm") or 0)
        if L <= 0 or D <= 0:
            continue
        need = None
        for lim, dmin in brackets:
            if L <= lim:
                need = dmin
                break
        if need is None or D + 1e-6 >= need:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"立柱长 {L:.0f}mm、截面 {D:.0f}mm 小于档位要求 Φ{need:.0f}mm"),
            measured={"length_mm": L, "section_mm": D, "required_mm": need},
            threshold={"brackets": brackets, "rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("rotary_disc_ratio")
def rotary_disc_ratio(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-707：转盘厚度/直径比 d/D 应在 1/40~1/30。"""
    d_thr = (rule.get("thresholds") or {}).get("default", {})
    lo = float(ctx.get("rotary_ratio_min") or d_thr.get("ratio_min", 0.025))
    hi = float(ctx.get("rotary_ratio_max") or d_thr.get("ratio_max", 0.0333))
    pref = float(ctx.get("rotary_ratio_pref") or d_thr.get("ratio_pref", 0.0286))
    out: list[Finding] = []
    for f in features:
        if f.type != "part" or f.confidence <= 0:
            continue
        m = f.measurements
        dims = [float(m.get(k) or 0) for k in ("dim_x", "dim_y", "dim_z")]
        if min(dims) <= 0:
            continue
        d = min(dims)
        D = max(m.get("dim_x") or 0, m.get("dim_y") or 0, m.get("dim_z") or 0)
        if D <= 0:
            continue
        ratio = d / D
        if lo - 1e-6 <= ratio <= hi + 1e-6:
            continue
        hint = "过薄，压装/定位易挠曲" if ratio < lo else "过厚，惯量与材料浪费"
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "minor"),
            message=(f"转盘 d/D={ratio:.4f}（d={d:.1f}, D={D:.1f}）不在 {lo:.4f}~{hi:.4f}："
                     f"{hint}；推荐 {pref:.4f}"),
            measured={"d_mm": round(d, 1), "D_mm": round(D, 1), "ratio": round(ratio, 4)},
            threshold={"ratio_min": lo, "ratio_max": hi, "ratio_pref": pref,
                       "rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("iso273_clearance")
def iso273_clearance(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-113：紧固过孔应取 ISO 273 正常间隙（中系列）。"""
    ISO_MEDIUM = [3.4, 4.5, 5.5, 6.6, 9.0, 11.0, 13.5, 17.5,
                  22.0, 26.0, 30.0, 33.0, 39.0, 42.0, 45.0, 48.0]
    tol = float(ctx.get("iso273_tol_mm")
                or (rule.get("thresholds") or {}).get("default", {}).get("tol_mm", 0.1))
    excl = [float(x) for x in (ctx.get("iso273_exclude_mm") or [])]
    bad = []
    for f in features:
        if f.type != "hole":
            continue
        d = f.measurements.get("diameter_mm")
        if d is None:
            continue
        d = float(d)
        if any(abs(d - x) <= tol for x in excl):
            continue
        if any(abs(d - x) <= tol for x in ISO_MEDIUM):
            continue
        bigger = [x for x in ISO_MEDIUM if x >= d]
        nearest = min(bigger) if bigger else max(ISO_MEDIUM)
        bad.append((d, nearest, f.id))
    if not bad:
        return []
    detail = "、".join(f"{h} D{d}(建议 {n})" for d, n, h in bad[:6])
    return [Finding(
        rule=rule["id"], feature_id="holes",
        severity=rule.get("severity", "minor"),
        message=(f"{len(bad)} 个孔不在 ISO 273 中系列：{detail}；"
                 f"标准紧固过孔应按中系列取值"),
        measured={"holes": len(bad),
                  "diameters": [round(d, 2) for d, _, _ in bad],
                  "suggested": [n for _, n, _ in bad]},
        threshold={"tol_mm": tol, "series": ISO_MEDIUM,
                   "rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("machine_envelope")
def machine_envelope(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-112：零件外形（含装夹余量）必须落在所声明机床的行程内。"""
    MACHINES = {
        "gantry_8036": [8000, 3600, 2000],
        "vm1890": [1800, 900, None],
        "ck6150d": [520, 520, 1000],
        "x4022": [4000, 2200, None],
        "tylm4022": [4200, 2000, None],
    }
    model = ctx.get("machine_model")
    env = ctx.get("machine_envelope_mm") or MACHINES.get(model)
    if not env:
        return []
    margin = float(ctx.get("clamp_margin_mm")
                   or (rule.get("thresholds") or {}).get("default", {}).get("clamp_margin_mm", 50))
    usable = sorted([float(e) for e in env if e])
    out: list[Finding] = []
    for f in features:
        if f.type != "part" or f.confidence <= 0:
            continue
        m = f.measurements
        dims = sorted([float(m.get(k) or 0) for k in ("dim_x", "dim_y", "dim_z")])
        if min(dims) <= 0:
            continue
        need = sorted([d + 2 * margin for d in dims], reverse=True)
        cap = sorted(usable, reverse=True)
        if all(n <= u + 1e-6 for n, u in zip(need, cap)):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"零件外形 {[round(d) for d in dims]}mm（含装夹余量 {2*margin:.0f}mm）"
                     f"超出机床 {model or env} 行程 {usable}"),
            measured={"dims_mm": [round(d, 1) for d in dims],
                      "need_mm": [round(n, 1) for n in need],
                      "machine": model, "envelope_mm": usable, "clamp_margin_mm": margin},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("door_clearance")
def door_clearance(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """ASM-706：门板与门框单边间隙应为 2mm ± 0.5。"""
    target = float(ctx.get("door_gap_mm")
                   or (rule.get("thresholds") or {}).get("default", {}).get("gap_mm", 2.0))
    tol = float(ctx.get("door_gap_tol_mm")
                or (rule.get("thresholds") or {}).get("default", {}).get("tol_mm", 0.5))
    bad = [f for f in features if f.type == "gap_pair"
           and abs(float(f.measurements["gap_mm"]) - target) > tol + 1e-6]
    if not bad:
        return []
    detail = "、".join(f"#{f.measurements['solid_a']}×{f.measurements['solid_b']} "
                      f"{f.measurements['gap_mm']}mm" for f in bad[:6])
    return [Finding(
        rule=rule["id"], feature_id="door_pairs",
        severity=rule.get("severity", "major"),
        message=(f"{len(bad)} 对门配合间隙不在 {target - tol:.1f}~{target + tol:.1f}mm："
                 f"{detail}；过小蹭漆，过大漏光/密封差"),
        measured={"pairs": len(bad), "target_mm": target, "tol_mm": tol},
        threshold={"gap_mm": target, "tol_mm": tol,
                   "rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("unnoted_chamfer")
def unnoted_chamfer(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-111：机加件未注锐边应倒钝（SOP 尺寸分档）。"""
    edges = [f for f in features if f.type == "convex_edge"]
    if not edges:
        return []
    summ = next((f for f in features if f.type == "convex.summary"), None)
    bb = (summ.measurements.get("bbox") if summ else None) or None
    if bb:
        size = max(bb[3] - bb[0], bb[4] - bb[1])
        c_req = "C0.2~0.3" if size < 150.0 else "C0.5"
    else:
        size = None
        c_req = "C0.2~0.3 / C0.5（按外形分档）"
    total = sum(float(f.measurements["length_mm"]) for f in edges)
    return [Finding(
        rule=rule["id"], feature_id="convex_edges",
        severity=rule.get("severity", "minor"),
        message=(f"发现 {len(edges)} 处未倒钝锐边（总长 {total:.0f}mm，外形 {size:.0f}mm）；"
                 f"按未注倒角要求应 {c_req}"),
        measured={"edges": len(edges), "total_length_mm": round(total, 1),
                  "part_size_mm": round(size, 1) if size else None},
        threshold={"required": c_req, "rule_text": rule["verdict"]["fail_if"]},
        location={"edges": [f.measurements.get("p") for f in edges[:8]]},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("keepout_violation")
def keepout_violation(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-004：零件侵入显式声明的禁入区。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "keepout" or not f.measurements.get("violated"):
            continue
        m = f.measurements
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "blocker"),
            message=(f"零件侵入禁入区 {m['box']}：交集体积 {m['intrusion_mm3']}mm³，"
                     f"需调整几何或重新确认禁用区域"),
            measured={"intrusion_mm3": m["intrusion_mm3"], "box": m["box"]},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={"box": m["box"]},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("fixture_before_release")
def fixture_before_release(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFA-207：零件释放前必须已被约束（除释放方向外不能自由移动）。"""
    bad = [f for f in features if f.type == "sequence_step" and not f.measurements["located"]]
    if not bad:
        return []
    detail = "、".join(f"#{f.measurements['part']}（自由方向 {f.measurements['free_dirs']}）"
                      for f in bad[:5])
    return [Finding(
        rule=rule["id"], feature_id="sequence",
        severity=rule.get("severity", "major"),
        message=(f"{len(bad)} 个零件释放时仍可自由移动：{detail}；"
                 f"需调整装配顺序（先装定位件）或增加夹具"),
        measured={"unlocated": len(bad)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("step_undercut")
def step_undercut(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-002：阶梯轴肩应有退刀槽。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "step_summary":
            continue
        m = f.measurements
        if not m.get("is_turned") or not m.get("has_step") or m.get("has_undercut"):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "minor"),
            message=(f"阶梯轴肩无退刀槽（主半径 {m.get('main_radii')}，"
                     f"圆柱半径集合 {m.get('radii')}）：砂轮/车刀无法贴根，轴肩根部留台阶"),
            measured={"main_radii": m.get("main_radii"), "radii": m.get("radii")},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("single_axis_stack")
def single_axis_stack(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFA-206：全部零件应能沿同一基准轴自上方层叠装入。"""
    blocked = [f for f in features if f.type == "part_extract" and f.measurements.get("blocked")]
    if not blocked:
        return []
    axes = ctx.get("assembly_axis") or [0, 0, 1]
    parts = "、".join(f"#{f.measurements['solid']}" for f in blocked[:6])
    return [Finding(
        rule=rule["id"], feature_id="single_axis",
        severity=rule.get("severity", "major"),
        message=(f"{len(blocked)} 个零件无法沿单轴 {axes} 自上方装入（{parts}）："
                 f"需要翻转半成品或换方向，违背单轴金字塔装配"),
        measured={"blocked": len(blocked)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={"axis": axes},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("cross_holes")
def cross_holes(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-108：回转面上的横孔 → 断续切削与二次装夹。"""
    hits = [f for f in features if f.type == "cross_hole"]
    if not hits:
        return []
    detail = "、".join(f"D{f.measurements.get('diameter_mm')}" for f in hits[:6])
    return [Finding(
        rule=rule["id"], feature_id="cross_holes",
        severity=rule.get("severity", "minor"),
        message=(f"回转面上有 {len(hits)} 个横孔（{detail}）：车削后还需二次装夹钻孔，"
                 f"断续切削易崩刃，孔口毛刺难清"),
        measured={"cross_holes": len(hits)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("contact_overconstraint")
def contact_overconstraint(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-001：同一对零件只允许两个基准面贴合。"""
    max_faces = int(ctx.get("max_contact_faces", 2))
    bad = [f for f in features if f.type == "contact_pair"
           and int(f.measurements["contact_faces"]) > max_faces]
    if not bad:
        return []
    detail = "、".join(f"零件{f.measurements['solid_a']}×{f.measurements['solid_b']}"
                       f"（{f.measurements['contact_faces']} 面）" for f in bad[:5])
    return [Finding(
        rule=rule["id"], feature_id="contact_pair",
        severity=rule.get("severity", "major"),
        message=(f"{len(bad)} 对零件接触面超过 {max_faces} 个：{detail}；"
                 f"多面同时贴合会过约束，建议只保留两个基准面，其余留间隙"),
        measured={"pairs": len(bad),
                  "max_contact_faces": max(int(f.measurements["contact_faces"]) for f in bad)},
        threshold={"max_contact_faces": max_faces,
                   "rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("pocket_corner_radius")
def pocket_corner_radius(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-104：型腔清角半径 R ≥ max(0.5mm, H/8)（聚合成一条）。"""
    bad = []
    for f in features:
        if f.type != "fillet_kind":
            continue
        m = f.measurements
        if m.get("kind") != "concave":
            continue
        r = float(m["radius_mm"])
        h = m.get("height_mm")
        if not h:
            continue
        need = max(0.5, float(h) / 8.0)
        if r + 1e-9 >= need:
            continue
        bad.append((r, h, need))
    if not bad:
        return []
    worst = min(bad, key=lambda x: x[0])
    return [Finding(
        rule=rule["id"], feature_id="pocket_corner",
        severity=rule.get("severity", "major"),
        message=(f"{len(bad)} 处型腔清角半径不足：最小 R{worst[0]}mm < {worst[2]:.2f}mm"
                 f"（H={worst[1]}mm 的 1/8 与 0.5mm 取大），角落需 EDM 或改大刀"),
        measured={"count": len(bad), "min_radius_mm": worst[0],
                  "depth_mm": worst[1], "needed_mm": round(worst[2], 3)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("jam_condition")
def jam_condition(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFA-205：孔轴插入防卡滞 1+L² > (1−c)²(μ²+1)。"""
    mu = ctx.get("friction_mu")
    c = ctx.get("clearance_c")
    if mu is None or c is None:
        return []                          # 未声明摩擦/间隙 → 未验证
    mu, c = float(mu), float(c)
    out: list[Finding] = []
    for f in features:
        if f.type != "hole":
            continue
        d = f.measurements.get("diameter_mm")
        depth = f.measurements.get("depth_mm")
        if not d or not depth:
            continue
        L = float(depth) / float(d)
        lhs = 1.0 + L * L
        rhs = (1.0 - c) ** 2 * (mu * mu + 1.0)
        if lhs > rhs:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "minor"),
            message=(f"孔轴插入易卡滞：1+L²={lhs:.3f} ≤ (1−c)²(μ²+1)={rhs:.3f}"
                     f"（L={L:.2f}, c={c}, μ={mu}），孔口楔紧且松手不自解脱"),
            measured={"L": round(L, 3), "c": c, "mu": mu,
                      "lhs": round(lhs, 3), "rhs": round(rhs, 3)},
            threshold={"rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("hole_crossing")
def hole_crossing(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-109：相交孔交线处毛刺不可达。"""
    hits = [f for f in features if f.type == "hole_crossing"]
    if not hits:
        return []
    detail = "、".join(
        f"{f.measurements['hole_a']}×{f.measurements['hole_b']}"
        f"（轴距 {f.measurements['axis_distance_mm']}mm < {f.measurements['radii_sum_mm']}mm）"
        for f in hits[:4])
    return [Finding(
        rule=rule["id"], feature_id="hole_crossing",
        severity=rule.get("severity", "major"),
        message=(f"发现 {len(hits)} 处相交孔：{detail}；交线位于孔内，毛刺无法从孔口去除"),
        measured={"crossings": len(hits)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={"pairs": [[f.measurements["hole_a"], f.measurements["hole_b"]] for f in hits]},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("sharp_edges")
def sharp_edges(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFM-005：凹边尖角 → 应力集中。"""
    edges = [f for f in features if f.type == "sharp_edge"]
    if not edges:
        return []
    total = sum(float(f.measurements["length_mm"]) for f in edges)
    angles = sorted(float(f.measurements["angle_deg"]) for f in edges)
    return [Finding(
        rule=rule["id"], feature_id="sharp_edges",
        severity=rule.get("severity", "major"),
        message=(f"发现 {len(edges)} 处凹边尖角（总长 {total:.0f}mm，最小夹角 "
                 f"{angles[0]:.0f}°），应力集中源，应加过渡圆角"),
        measured={"edges": len(edges), "total_length_mm": round(total, 1)},
        threshold={"rule_text": rule["verdict"]["fail_if"]},
        location={"edges": [f.measurements.get("p") for f in edges[:8]]},
        evidence={"source": rule.get("source", {}),
                  "counterexample": rule.get("counterexample")},
    )]


@evaluator("part_symmetry")
def part_symmetry(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """DFA-203：零件是否有端-端对称或绕轴旋转对称（否则需定向特征）。"""
    out: list[Finding] = []
    for f in features:
        if f.type != "symmetry":
            continue
        m = f.measurements
        if m.get("n_solids", 1) > 1:
            continue                      # 装配体不适用零件对称性
        if m.get("symmetric"):
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "minor"),
            message=(f"零件无端-端对称也无绕轴旋转对称（最佳镜像重叠 "
                     f"{m.get('best_mirror')}, 最佳旋转重叠 {m.get('best_rot')}），"
                     f"上料需定向特征，易装反"),
            measured={"best_mirror": m.get("best_mirror"), "best_rot": m.get("best_rot")},
            threshold={"symmetry_ratio": 0.98, "rule_text": rule["verdict"]["fail_if"]},
            location={},
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("rib_rule")
def rib_rule(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """PLA-404：加强筋厚度应在 50%~60%T（过厚缩水，过薄难充填）。"""
    lo = float(ctx.get("rib_ratio_min") or 0.5)
    hi = float(ctx.get("rib_ratio_max") or 0.6)
    out: list[Finding] = []
    for f in features:
        if f.type != "wall" or f.id == "wall.summary" or f.confidence <= 0:
            continue
        m = f.measurements
        t = m.get("mode_mm")
        rib = m.get("thin_mm")
        if not t or not rib:
            continue
        ratio = rib / t
        if ratio > hi + 1e-9:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"加强筋厚 {rib}mm 为壁厚 T={t}mm 的 {ratio:.0%}，超过 {hi:.0%}T，"
                         f"背面易出现缩水痕"),
                measured={"rib_mm": rib, "thickness_mm": t, "ratio": round(ratio, 3),
                          "rib_area_frac": m.get("thin_area_frac")},
                threshold={"rib_ratio_max": hi, "rule_text": rule["verdict"]["fail_if"]},
                location={},
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
        elif ratio < lo - 1e-9:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity="minor",
                message=(f"加强筋厚 {rib}mm 为壁厚 T={t}mm 的 {ratio:.0%}，低于 {lo:.0%}T，"
                         f"充填与强度偏弱"),
                measured={"rib_mm": rib, "thickness_mm": t, "ratio": round(ratio, 3)},
                threshold={"rib_ratio_min": lo, "rule_text": rule["verdict"]["fail_if"]},
                location={},
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("boss_rule")
def boss_rule(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """PLA-406：凸台过粗（OD > 2.5T 易缩水）或过高（H/D > 5 难充填）。"""
    ctx_feat = next((f for f in features if f.type == "boss_context"), None)
    t = ctx_feat.measurements.get("thickness_mm") if ctx_feat else None
    if not t:
        return []
    t = float(t)
    od_ratio = float(ctx.get("max_boss_od_ratio") or 2.5)
    hd_ratio = float(ctx.get("max_boss_hd_ratio") or 5.0)
    out: list[Finding] = []
    for f in features:
        if f.type != "boss":
            continue
        m = f.measurements
        d, h = float(m["diameter_mm"]), float(m["height_mm"])
        t_f = float(m.get("thickness_mm") or t)
        if d / t_f > od_ratio:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                message=(f"凸台直径 D{d}mm 超过 {od_ratio}T={od_ratio*t:.2f}mm（T={t}mm），"
                         f"根厚料易缩水，建议减小或掏空"),
                measured={"diameter_mm": d, "thickness_mm": t, "od_ratio": round(d / t, 2)},
                threshold={"max_diameter_mm": round(od_ratio * t, 2),
                           "rule_text": rule["verdict"]["fail_if"]},
                location=f.location,
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
        if h > 0 and d > 0 and h / d > hd_ratio:
            out.append(Finding(
                rule=rule["id"], feature_id=f.id, severity="minor",
                message=(f"凸台高径比 H/D={h/d:.1f} 超过 {hd_ratio}，"
                         f"远离浇口的细高凸台难以充填"),
                measured={"diameter_mm": d, "height_mm": h, "hd_ratio": round(h / d, 2)},
                threshold={"max_hd_ratio": hd_ratio,
                           "rule_text": rule["verdict"]["fail_if"]},
                location=f.location,
                evidence={"source": rule.get("source", {}),
                          "counterexample": rule.get("counterexample")},
            ))
    return out


@evaluator("corner_fillet")
def corner_fillet(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """PLA-405：内圆角不得小于 0.3T（推荐 0.5T）；外圆角过大导致局部厚料。"""
    ctx_feat = next((f for f in features if f.type == "fillet_context"), None)
    t = ctx_feat.measurements.get("thickness_mm") if ctx_feat else None
    if not t:
        return []
    t = float(t)
    ratio_min = float(ctx.get("min_fillet_ratio", 0.3))
    ratio_max = float(ctx.get("max_outer_fillet_ratio", 2.0))
    out: list[Finding] = []
    for f in features:
        if f.type != "fillet_kind":
            continue
        m = f.measurements
        r, kind = float(m["radius_mm"]), m.get("kind")
        t_f = float(m.get("thickness_mm") or t)
        if kind == "concave":
            need = ratio_min * t_f
            if r + 1e-6 < need:
                out.append(Finding(
                    rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
                    message=(f"内圆角 R{r}mm 小于 {ratio_min}T={need:.2f}mm（T={t_f}mm），"
                             f"连接处应力集中，易开裂"),
                    measured={"radius_mm": r, "kind": kind, "thickness_mm": t_f},
                    threshold={"required_radius_mm": round(need, 3),
                               "rule_text": rule["verdict"]["fail_if"]},
                    location=f.location,
                    evidence={"source": rule.get("source", {}),
                              "counterexample": rule.get("counterexample")},
                ))
        elif kind == "convex":
            need = ratio_max * t_f
            if r > need:
                out.append(Finding(
                    rule=rule["id"], feature_id=f.id, severity="minor",
                    message=(f"外圆角 R{r}mm 超过 {ratio_max}T={need:.2f}mm（T={t_f}mm），"
                             f"外侧易形成局部厚料缩水"),
                    measured={"radius_mm": r, "kind": kind, "thickness_mm": t_f},
                    threshold={"max_radius_mm": round(need, 3),
                               "rule_text": rule["verdict"]["fail_if"]},
                    location=f.location,
                    evidence={"source": rule.get("source", {}),
                              "counterexample": rule.get("counterexample")},
                ))
    return out


@evaluator("bend_height")
def bend_height(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """SHM-504：折弯翻边高度 ≥ 2T + R。"""
    ctx_feat = next((f for f in features if f.type == "bend_context"), None)
    t = ctx_feat.measurements.get("thickness_mm") if ctx_feat else None
    if not t:
        return []
    out: list[Finding] = []
    for f in features:
        if f.type != "bend_flange":
            continue
        m = f.measurements
        h, r = float(m["height_mm"]), float(m["radius_mm"])
        t_f = float(m.get("thickness_mm") or t)
        need = 2.0 * t_f + r
        if h + 1e-6 >= need:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"翻边高度 H{h}mm 小于 2T+R={need:.2f}mm（T={t_f}mm, R={r}mm），"
                     f"折弯时翻边易扭曲"),
            measured={"height_mm": h, "radius_mm": r, "thickness_mm": t_f},
            threshold={"required_height_mm": round(need, 3),
                       "rule_text": rule["verdict"]["fail_if"]},
            location=f.location,
            evidence={"source": rule.get("source", {}),
                      "counterexample": rule.get("counterexample")},
        ))
    return out


@evaluator("bend_radius_min")
def bend_radius_min(features: list[Feature], rule: dict, ctx: dict) -> list[Finding]:
    """SHM-501：折弯内半径 ≥ 材料最小折弯半径（ratio×T）。"""
    process = ctx.get("process", "sheetmetal")
    ratio = ctx.get("min_bend_ratio")
    if ratio is None and ctx.get("material"):
        ratio = materials.threshold(ctx["material"], "min_bend_radius_ratio", process)
    if ratio is None:
        ratio = ((rule.get("thresholds") or {}).get(process) or {}).get("min_bend_radius_ratio", 1.0)
    ratio = float(ratio)

    t = None
    ctx_feat = next((f for f in features if f.type == "bend_context"), None)
    if ctx_feat:
        t = ctx_feat.measurements.get("thickness_mm")
    if not t:
        return []
    out: list[Finding] = []
    for f in features:
        if f.type != "bend":
            continue
        m = f.measurements
        r = float(m["radius_mm"])
        t_f = float(m.get("thickness_mm") or t)
        need = ratio * t_f
        if r + 1e-6 >= need:
            continue
        out.append(Finding(
            rule=rule["id"], feature_id=f.id, severity=rule.get("severity", "major"),
            message=(f"折弯半径 R{r}mm 小于材料下限 {need:.2f}mm（{ratio}×T，T={t_f}mm）"),
            measured={"radius_mm": r, "thickness_mm": t_f, "ratio": ratio},
            threshold={"required_radius_mm": round(need, 3),
                       "rule_text": rule["verdict"]["fail_if"]},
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
    if thr is None and ctx.get("material"):
        thr = materials.threshold(ctx["material"], "min_wall_mm", process)
    if thr is None and process:
        thr = ((rule.get("thresholds") or {}).get(process) or {}).get("min_wall_mm")
    if thr is None:
        thr = ((rule.get("thresholds") or {}).get("injection_molding_abs") or {}).get("min_wall_mm", 1.2)
    out: list[Finding] = []
    for f in features:
        if f.type != "wall" or f.id == "wall.summary" or f.confidence <= 0:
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

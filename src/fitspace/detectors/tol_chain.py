# -*- coding: utf-8 -*-
"""tolerance.chain：公差链输入（JSON 链文件）。

链不是几何：输入是链文件，输出是一条 tol_chain 特征，
包含各模型结果与原始声明（供 TOL 规则判定口径）。
"""
from __future__ import annotations

import json
import os

from ..features import Feature
from ..tolerance import evaluate, load_chain
from .base import register

VALID_MODELS = {"wc", "rss", "rss_corrected", "monte_carlo"}


@register("tolerance.chain")
def tolerance_chain(shape, params: dict) -> list[Feature]:
    path = params.get("chain_path")
    if not path or not os.path.exists(path):
        return [Feature(type="tol_chain", id="tol_chain",
                        measurements={"error": "缺少链文件"}, confidence=0.0)]
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        return [Feature(type="tol_chain", id="tol_chain",
                        measurements={"error": f"链文件解析失败 {type(e).__name__}"},
                        confidence=0.0)]

    try:
        chain = load_chain(d)
        res = evaluate(chain)
    except Exception as e:
        return [Feature(type="tol_chain", id="tol_chain",
                        measurements={"error": f"链求值失败 {type(e).__name__}: {e}"},
                        confidence=0.0)]

    raw_model = d.get("model")
    comps = [{"id": c.id, "nominal": c.nominal, "tol": c.tol, "sign": c.sign}
             for c in chain.components]
    signed_nom = sum(c["sign"] * c["nominal"] for c in comps)
    abs_nom = sum(abs(c["nominal"]) for c in comps)
    return [Feature(type="tol_chain", id="tol_chain",
                    measurements={
                        "raw": d,
                        "chain_id": chain.chain_id,
                        "model": raw_model,
                        "model_declared": "model" in d,
                        "model_valid": raw_model in VALID_MODELS,
                        "correction": d.get("correction") or {},
                        "tasm": res["tasm"],
                        "nominal": res["nominal"],
                        "wc": res["all_models"]["wc"],
                        "rss": res["all_models"]["rss"],
                        "rss_corrected": res["all_models"]["rss_corrected"],
                        "deviation": res["deviation"],
                        "pass": res["pass"],
                        "signed_nominal": round(signed_nom, 4),
                        "abs_nominal": round(abs_nom, 4),
                        "mode": d.get("mode"),
                        "back_substitution": d.get("back_substitution"),
                        "process_drift": d.get("process_drift"),
                        "mean_shift": d.get("mean_shift"),
                        "flexible": d.get("flexible"),
                        "assembly_stress_checked": d.get("assembly_stress_checked"),
                        "kinematic_adjustment": d.get("kinematic_adjustment"),
                        "variation_ratio": d.get("variation_ratio"),
                        "linearized": d.get("linearized"),
                        "nonlinear_function": d.get("nonlinear_function"),
                        "extremes_solved": d.get("extremes_solved"),
                        "form_tolerances": d.get("form_tolerances"),
                        "form_included": d.get("form_included"),
                        "mmc": d.get("mmc"),
                        "flatness": d.get("flatness"),
                        "flatness_angle_converted": d.get("flatness_angle_converted"),
                        "reported_nominal": d.get("reported_nominal"),
                        "reported_wc": d.get("reported_wc"),
                        "claim_yield": d.get("claim_yield"),
                        "components": comps,
                    },
                    confidence=0.95)]

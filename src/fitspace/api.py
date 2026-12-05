# -*- coding: utf-8 -*-
"""Fitspace 编程接口（供 MCP server / 其它集成使用）。

只依赖 fitspace 包本身，不依赖 scripts/ 下的脚本。
"""
from __future__ import annotations

import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from . import evaluators  # noqa: E402
from .detectors import run as run_detector  # noqa: E402

try:
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
except Exception:  # pragma: no cover
    IFSelect_RetDone = 1
    STEPControl_Reader = None


def _spec_dir():
    return os.path.join(ROOT, "spec", "checks")


def load_aspects(names):
    spec = json.load(open(os.path.join(_spec_dir(), "aspects.json"), encoding="utf-8"))
    by_id = {a["id"]: a for a in spec["aspects"]}
    if isinstance(names, str):
        names = [x.strip() for x in names.split(",") if x.strip()]
    if not names or names == ["all"]:
        return spec["aspects"]
    return [by_id[n] for n in names if n in by_id]


def load_rule(rid):
    for d in (os.path.join(_spec_dir()), os.path.join(_spec_dir(), "draft")):
        p = os.path.join(d, f"{rid}.json")
        if os.path.exists(p):
            try:
                r = json.load(open(p, encoding="utf-8"))
                if isinstance(r, dict) and r.get("id"):
                    return r
            except Exception:
                return None
    return None


def all_rules():
    out = {}
    for d in (os.path.join(_spec_dir()), os.path.join(_spec_dir(), "draft")):
        for p in glob.glob(os.path.join(d, "*.json")):
            b = os.path.basename(p)
            if b in ("packs.json", "aspects.json") or b.startswith("_"):
                continue
            try:
                r = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            if isinstance(r, dict) and r.get("id"):
                out[r["id"]] = r
    return out


def read_step(path):
    if STEPControl_Reader is None:
        raise RuntimeError("OCP 不可用")
    r = STEPControl_Reader()
    if r.ReadFile(path) != IFSelect_RetDone:
        raise RuntimeError(f"STEP 读取失败: {path}")
    r.TransferRoots()
    return r.OneShape()


def count_solids(shape):
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    n = 0
    e = TopExp_Explorer(shape, TopAbs_SOLID)
    while e.More():
        n += 1
        e.Next()
    return n


def run_check(step, aspects="general", ctx=None, profile=None,
              max_assembly_solids=50, max_total_solids=300):
    """对 STEP 跑指定方面，返回 {findings, skipped, file, aspects, solids}。"""
    ctx = dict(ctx or {})
    if profile:
        if isinstance(profile, str):
            p = profile if os.path.isabs(profile) else os.path.join(ROOT, profile)
            ctx.update(json.load(open(p, encoding="utf-8")))
        elif isinstance(profile, dict):
            ctx.update(profile)
    sample_ctx = step + ".ctx.json"
    if os.path.exists(sample_ctx):
        ctx.update(json.load(open(sample_ctx, encoding="utf-8")))

    try:
        from .detectors import walls as _walls
        _walls._MEMO.clear()
    except Exception:
        pass
    is_chain = step.lower().endswith(".json")
    shape = None if is_chain else read_step(step)
    n_solids = count_solids(shape) if shape is not None else 0

    asp_list = load_aspects(aspects)
    cache = {}
    findings = []
    skipped = []
    for asp in asp_list:
        for rid in asp.get("rules", []):
            rule = load_rule(rid)
            if not rule:
                skipped.append({"rule": rid, "aspect": asp["id"], "reason": "规则文件缺失"})
                continue
            det = rule.get("detector") or {}
            ev = rule.get("evaluator") or {}
            if not det.get("name") or not ev.get("id"):
                skipped.append({"rule": rid, "aspect": asp["id"], "reason": "未可执行"})
                continue
            if n_solids > max_total_solids:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"实体数 {n_solids} 超过安全上限 {max_total_solids}"})
                continue
            if asp["id"] == "assembly" and n_solids > max_assembly_solids:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"装配级检查跳过：实体数 {n_solids} > {max_assembly_solids}"})
                continue
            scope = rule.get("scope") or {}
            rp, cp = scope.get("process"), ctx.get("process")
            if rp and cp and rp != cp:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"scope 不匹配（规则 {rp} ≠ 上下文 {cp}）"})
                continue
            if rp and not cp and len(asp_list) > 1:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"未声明工艺（规则仅适用于 {rp}）"})
                continue
            missing = [k for k in (rule.get("requires") or []) if k not in ctx]
            if missing:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": "缺上下文：" + ",".join(missing)})
                continue
            dparams = dict(det.get("params") or {})
            for k in (rule.get("detector_ctx") or []):
                if k in ctx:
                    dparams[k] = ctx[k]
            if is_chain:
                dparams["chain_path"] = step
            key = det["name"] + "|" + json.dumps(dparams, sort_keys=True, ensure_ascii=False)
            if key not in cache:
                try:
                    cache[key] = run_detector(det["name"], shape, dparams)
                except Exception as e:
                    skipped.append({"rule": rid, "aspect": asp["id"],
                                    "reason": f"检测器异常 {type(e).__name__}: {e}"})
                    continue
            try:
                fs = evaluators.run(ev["id"], cache[key], rule, ctx)
            except Exception as e:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"评估器异常 {type(e).__name__}: {e}"})
                continue
            for f in fs:
                d = f.to_dict()
                d["aspect"] = asp["id"]
                findings.append(d)

    return {"file": os.path.basename(step), "solids": n_solids,
            "aspects": [a["id"] for a in asp_list],
            "findings": findings, "skipped": skipped}


def suggest_process(step):
    from . import infer
    shape = read_step(step)
    return infer.infer_aspects(shape)


def list_rules():
    out = []
    for rid, r in sorted(all_rules().items()):
        out.append({"id": rid, "title": r.get("title"), "aspect": r.get("aspect"),
                    "severity": r.get("severity"),
                    "automatable": r.get("automatable"),
                    "executable": bool((r.get("evaluator") or {}).get("id")),
                    "source": (r.get("source") or {}).get("title")})
    return out


def list_aspects():
    spec = json.load(open(os.path.join(_spec_dir(), "aspects.json"), encoding="utf-8"))
    return [{"id": a["id"], "name": a.get("name"), "rules": a.get("rules")}
            for a in spec["aspects"]]


def tolerance_chain(path):
    from .tolerance import evaluate, load_chain
    d = json.load(open(path, encoding="utf-8"))
    return evaluate(load_chain(d))

# -*- coding: utf-8 -*-
"""fitspace check：按「方面」跑规则。

用法：
  python scripts/fitspace_check.py part.step                       # 全部方面
  python scripts/fitspace_check.py part.step --aspects cnc        # 只跑机加工
  python scripts/fitspace_check.py part.step --aspects cnc,sheetmetal
"""
import argparse
import hashlib
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader

from fitspace import evaluators, infer
from fitspace.detectors import run as run_detector

SEV_ORDER = {"blocker": 0, "major": 1, "minor": 2, "info": 3}


def load_aspects(names):
    p = json.load(open(os.path.join(ROOT, "spec", "checks", "aspects.json"), encoding="utf-8"))
    by_id = {x["id"]: x for x in p["aspects"]}
    if not names or names == ["all"]:
        return list(p["aspects"])
    out = []
    for n in names:
        if n not in by_id:
            raise SystemExit(f"未知方面 {n}；可用：{', '.join(by_id)}")
        out.append(by_id[n])
    return out


def load_rule(rid):
    for d in ("spec/checks", "spec/checks/draft"):
        p = os.path.join(ROOT, d, f"{rid}.json")
        if os.path.exists(p):
            return json.load(open(p, encoding="utf-8"))
    return None


MAX_ASSEMBLY_SOLIDS = 50   # 装配级检查的实体数上限
MAX_TOTAL_SOLIDS = 300     # 任何检查的实体数安全上限


def read_step(path):
    r = STEPControl_Reader()
    if r.ReadFile(path) != IFSelect_RetDone:
        raise SystemExit("STEP 读取失败")
    r.TransferRoots()
    return r.OneShape()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--aspects", default="general",
                    help="方面，逗号分隔（general/cnc/injection/sheetmetal/assembly/tolerance/all/auto）")
    ap.add_argument("--packs", default=None, help="（兼容旧参数，等价于 --aspects）")
    ap.add_argument("--suggest", action="store_true", help="只输出工艺推断建议")
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "check"))
    ap.add_argument("--ctx", default="{}")
    ap.add_argument("--profile", default=None, help="上下文档案 JSON（spec/profiles/*.json）")
    ap.add_argument("--fail-on", choices=["none", "major", "blocker"], default="none")
    a = ap.parse_args()

    ctx = {}
    if a.profile:
        p = a.profile if os.path.isabs(a.profile) else os.path.join(ROOT, a.profile)
        if not os.path.exists(p):
            raise SystemExit(f"找不到档案 {a.profile}")
        ctx.update(json.load(open(p, encoding="utf-8")))
    cf = a.step + ".ctx.json"          # 样例旁的上下文（如运动声明）
    if os.path.exists(cf):
        ctx.update(json.load(open(cf, encoding="utf-8")))
    ctx.update(json.loads(a.ctx))          # 命令行覆盖优先
    names = [x.strip() for x in (a.packs or a.aspects).split(",") if x.strip()]
    is_chain = a.step.lower().endswith(".json")
    shape = None if is_chain else read_step(a.step)
    digest = hashlib.sha256(open(a.step, "rb").read()).hexdigest()[:12]

    n_solids = 0
    if shape is not None:
        from OCP.TopAbs import TopAbs_SOLID
        from OCP.TopExp import TopExp_Explorer
        _e = TopExp_Explorer(shape, TopAbs_SOLID)
        while _e.More():
            n_solids += 1
            _e.Next()

    if a.suggest or names == ["auto"]:
        if shape is None:
            raise SystemExit("--suggest/--aspects auto 需要 STEP 文件")
        sug = infer.infer_aspects(shape)
        print(f"文件 {os.path.basename(a.step)}  工艺推断（弱）:")
        for s in sug:
            print(f"  {s['aspect']:12} score={s['score']:.1f}  {s['reason']}")
        if a.suggest:
            return 0
        names = [sug[0]["aspect"]]
        print(f"  → 使用方面 {names[0]}（可用 --aspects 覆盖）")

    aspects = load_aspects(names)

    cache: dict[str, list] = {}
    findings = []
    skipped = []
    rules_used = {}

    for asp in aspects:
        for rid in asp["rules"]:
            rule = load_rule(rid)
            if not rule:
                skipped.append({"rule": rid, "aspect": asp["id"], "reason": "规则文件缺失"})
                continue
            if n_solids > MAX_TOTAL_SOLIDS:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"模型实体数 {n_solids} 超过安全上限 {MAX_TOTAL_SOLIDS}，跳过"})
                continue
            if asp["id"] == "assembly" and n_solids > MAX_ASSEMBLY_SOLIDS:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"装配级检查跳过：实体数 {n_solids} > {MAX_ASSEMBLY_SOLIDS}"})
                continue
            det = rule.get("detector") or {}
            ev = rule.get("evaluator") or {}
            if not det.get("name") or not ev.get("id"):
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": "缺 detector/evaluator（未可执行）"})
                continue
            scope = rule.get("scope") or {}
            rp, cp = scope.get("process"), ctx.get("process")
            if rp and cp and rp != cp:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"scope 不匹配（规则 {rp} ≠ 上下文 {cp}）"})
                continue
            if rp and not cp and len(aspects) > 1:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"未声明工艺（规则仅适用于 {rp}），多方面的运行不猜工艺"})
                continue
            missing = [k for k in (rule.get("requires") or []) if k not in ctx]
            if missing:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"缺上下文：{','.join(missing)}"})
                continue
            key = det["name"] + "|" + json.dumps(
                {**(det.get("params") or {}), **{k: ctx[k] for k in (rule.get("detector_ctx") or []) if k in ctx}},
                sort_keys=True, ensure_ascii=False)
            if key not in cache:
                dparams = dict(det.get("params") or {})
                for k in (rule.get("detector_ctx") or []):
                    if k in ctx:
                        dparams[k] = ctx[k]
                try:
                    if is_chain:
                        dparams["chain_path"] = a.step if os.path.isabs(a.step) else os.path.join(ROOT, a.step)
                    cache[key] = run_detector(det["name"], shape, dparams)
                except Exception as e:
                    skipped.append({"rule": rid, "aspect": asp["id"],
                                    "reason": f"检测器异常 {type(e).__name__}"})
                    continue
            try:
                fs = evaluators.run(ev["id"], cache[key], rule, ctx)
            except Exception as e:
                skipped.append({"rule": rid, "aspect": asp["id"],
                                "reason": f"评估器异常 {type(e).__name__}"})
                continue
            for f in fs:
                f._aspect = asp["id"]
            findings += fs
            rules_used[rid] = {"version": rule.get("version"), "severity": rule.get("severity"),
                               "aspect": asp["id"]}

    findings.sort(key=lambda f: (SEV_ORDER.get(f.severity, 9), f.rule))
    summary = {}
    for f in findings:
        summary[f.severity] = summary.get(f.severity, 0) + 1

    os.makedirs(a.out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(a.step))[0]
    bundle = {"model": {"file": a.step, "sha256_12": digest},
              "aspects": [x["id"] for x in aspects], "context": ctx,
              "rules": rules_used, "summary": summary,
              "findings": [f.to_dict() for f in findings],
              "skipped": skipped,
              "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    json.dump(bundle, open(os.path.join(a.out, f"{stem}.bundle.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    lines = [f"# 设计审查报告 · {os.path.basename(a.step)}", "",
             f"- 模型指纹：`{digest}`",
             f"- 方面：{', '.join(x['name'] + '（' + x['id'] + '）' for x in aspects)}",
             f"- 上下文：`{json.dumps(ctx, ensure_ascii=False)}`",
             f"- 生成时间：{bundle['generated_at']}", ""]
    if findings:
        lines.append(f"**发现 {len(findings)} 条**："
                     + "，".join(f"{k} {v}" for k, v in
                                 sorted(summary.items(), key=lambda kv: SEV_ORDER.get(kv[0], 9))))
    else:
        lines.append("**未发现问题**")
    if skipped:
        lines.append("")
        lines.append(f"> ⚠️ **本次有 {len(skipped)} 条规则未执行**，结论只覆盖已执行的检查。"
                     f"详见文末「未验证」一节。")
    lines.append("")

    asp_name = {x["id"]: x["name"] for x in aspects}
    by_aspect: dict[str, list] = {}
    for f in findings:
        by_aspect.setdefault(getattr(f, "_aspect", "?"), []).append(f)
    for aid in [x["id"] for x in aspects]:
        if aid not in by_aspect:
            continue
        lines.append(f"## {asp_name.get(aid, aid)}（{aid}，{len(by_aspect[aid])} 条）")
        lines.append("")
        for sev in sorted({f.severity for f in by_aspect[aid]}, key=lambda s: SEV_ORDER.get(s, 9)):
            lines.append(f"### {sev}")
            lines.append("")
            for f in [x for x in by_aspect[aid] if x.severity == sev]:
                src = (f.evidence or {}).get("source") or {}
                lines.append(f"- **{f.rule} · {f.feature_id}**：{f.message}")
                lines.append(f"  - 测量：`{json.dumps(f.measured, ensure_ascii=False)}`")
                lines.append(f"  - 阈值：`{json.dumps(f.threshold, ensure_ascii=False)}`")
                if src:
                    lines.append(f"  - 依据：{src.get('title', '')} {src.get('locator', '')}")
                ce = (f.evidence or {}).get("counterexample")
                if ce:
                    lines.append(f"  - 反例：{ce}")
        lines.append("")

    if skipped:
        lines.append("## 未验证（未执行的检查）")
        lines.append("")
        lines.append("> 这些检查**没有运行**，不代表通过。报告结论不得覆盖它们。")
        lines.append("")
        for s in skipped:
            lines.append(f"- `{s['rule']}`（{s['aspect']}）：{s['reason']}")
        lines.append("")

    report = os.path.join(a.out, f"{stem}.report.md")
    open(report, "w", encoding="utf-8").write("\n".join(lines))

    print(f"文件 {os.path.basename(a.step)}  方面 {','.join(x['id'] for x in aspects)}")
    print(f"发现 {len(findings)} 条  {summary}")
    for f in findings:
        print(f"  [{f.severity}] {f.rule} {f.feature_id}  {f.message}")
    if skipped:
        print(f"未执行/未归类 {len(skipped)} 条")
    print(f"[ok] {report}")

    if a.fail_on == "major" and summary.get("major", 0) + summary.get("blocker", 0) > 0:
        return 1
    if a.fail_on == "blocker" and summary.get("blocker", 0) > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

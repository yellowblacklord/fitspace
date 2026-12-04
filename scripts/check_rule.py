# -*- coding: utf-8 -*-
"""单规则执行器：STEP → 检测器 → 评估器 → findings（+ Markdown）。

用法：
  python scripts/check_rule.py --rule DFM-101 --step samples/DFM-101/bad.step
  python scripts/check_rule.py --rule DFM-101 --step ... --expect 1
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

from fitspace import evaluators
from fitspace.detectors import run as run_detector


def load_rule(rid: str) -> tuple[dict, str]:
    for d in ("spec/checks", "spec/checks/draft"):
        p = os.path.join(ROOT, d, f"{rid}.json")
        if os.path.exists(p):
            return json.load(open(p, encoding="utf-8")), p
    raise FileNotFoundError(rid)


def read_step(path: str):
    r = STEPControl_Reader()
    if r.ReadFile(path) != IFSelect_RetDone:
        raise RuntimeError("STEP 读取失败")
    r.TransferRoots()
    return r.OneShape()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rule", required=True)
    ap.add_argument("--step", required=True)
    ap.add_argument("--expect", type=int, default=None, help="CI：期望发现条数")
    ap.add_argument("--ctx", default="{}", help="上下文 JSON，如 {\"has_deep_hole_note\": true}")
    a = ap.parse_args()

    rule, rule_path = load_rule(a.rule)
    det = rule.get("detector") or {}
    ev = rule.get("evaluator") or {}
    if not det.get("name") or not ev.get("id"):
        print(f"规则 {a.rule} 缺 detector/evaluator，无法执行")
        return 2

    is_chain = a.step.lower().endswith(".json")
    shape = None if is_chain else read_step(a.step)
    # 样例旁若有 <step>.ctx.json，自动作为上下文（例如运动声明）
    ctx = {}
    cf = a.step + ".ctx.json"
    if os.path.exists(cf):
        ctx.update(json.load(open(cf, encoding="utf-8")))
    ctx.update(json.loads(a.ctx))
    dparams = dict(det.get("params") or {})
    for k in (rule.get("detector_ctx") or []):
        if k in ctx:
            dparams[k] = ctx[k]
    if is_chain:
        dparams["chain_path"] = a.step if os.path.isabs(a.step) else os.path.join(ROOT, a.step)
    feats = run_detector(det["name"], shape, dparams)
    findings = evaluators.run(ev["id"], feats, rule, ctx)

    print(f"规则 {rule['id']} {rule['title']}  [{rule.get('severity')}]")
    print(f"文件 {os.path.basename(a.step)}  检测器 {det['name']}  评估器 {ev['id']}")
    print(f"发现 {len(findings)} 条")
    for f in findings:
        m = f.measured
        print(f"  [FAIL] {f.feature_id}  {f.message}")

    outdir = os.path.join(ROOT, "out", "findings", rule["id"])
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(a.step))[0]
    payload = {"rule": rule["id"], "file": a.step, "count": len(findings),
               "findings": [f.to_dict() for f in findings]}
    json.dump(payload, open(os.path.join(outdir, f"{stem}.findings.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    md = [f"# {rule['id']} {rule['title']}", "",
          f"- 文件：`{os.path.basename(a.step)}`",
          f"- 严重度：{rule.get('severity')}",
          f"- 发现：**{len(findings)}** 条", ""]
    if findings:
        md += ["| 特征 | 测量 | 阈值 | 说明 |", "|---|---|---|---|"]
        for f in findings:
            md.append(f"| {f.feature_id} | {json.dumps(f.measured, ensure_ascii=False)} | "
                      f"{json.dumps(f.threshold, ensure_ascii=False)[:80]} | {f.message} |")
    else:
        md.append("未发现违规。")
    src = rule.get("source") or {}
    md += ["", "## 依据", "", f"- 《{src.get('title','')}》{src.get('locator','')}",
           f"- 反例：{rule.get('counterexample','')}"]
    open(os.path.join(outdir, f"{stem}.report.md"), "w", encoding="utf-8").write("\n".join(md))

    if a.expect is not None:
        ok = len(findings) == a.expect
        print("CI:", "PASS" if ok else f"FAIL（期望 {a.expect}）")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

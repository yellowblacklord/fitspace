# -*- coding: utf-8 -*-
"""校验 spec/checks 下的规则格式。

一条规则必须能被"人"和"程序"同时读懂：
人读 predicate / counterexample，程序读 applies_to / evidence_required / verdict。
"""
import glob
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKS = os.path.join(ROOT, "spec", "checks")

REQUIRED = ["id", "title", "category", "applies_to", "evidence_required",
            "predicate", "verdict", "counterexample", "source", "confidence", "automatable"]
CATS = {"fit", "manufacturability", "assembly", "clearance", "tolerance"}
CONF = {"high", "medium", "low"}
AUTO = {"full", "partial", "manual"}
SRC = {"video", "handbook", "standard", "expert", "inferred"}
SEV = {"blocker", "major", "minor", "info"}


def validate(rule):
    errs = []
    for k in REQUIRED:
        if k not in rule or rule[k] in (None, "", [], {}):
            errs.append(f"missing {k}")
    if rule.get("category") not in CATS:
        errs.append(f"bad category {rule.get('category')}")
    if rule.get("confidence") not in CONF:
        errs.append(f"bad confidence {rule.get('confidence')}")
    if rule.get("automatable") not in AUTO:
        errs.append(f"bad automatable {rule.get('automatable')}")
    if rule.get("severity") is not None and rule["severity"] not in SEV:
        errs.append(f"bad severity {rule['severity']}")
    v = rule.get("verdict") or {}
    for k in ("fail_if", "pass_if", "na_if"):
        if not v.get(k):
            errs.append(f"verdict missing {k}（三态缺一不可）")
    s = rule.get("source") or {}
    if s.get("type") not in SRC:
        errs.append(f"bad source.type {s.get('type')}")
    if not s.get("title"):
        errs.append("source.title 为空")
    if s.get("type") == "video" and not s.get("note"):
        errs.append("video 来源必须写明是否人工核对")
    if not rule.get("counterexample") or len(str(rule["counterexample"])) < 20:
        errs.append("counterexample 太短——没有反例的规则多半是抄定义")
    return errs


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="spec/checks", help="规则目录（草稿用 spec/checks/draft）")
    a = ap.parse_args()
    target = a.dir if os.path.isabs(a.dir) else os.path.join(ROOT, a.dir)
    files = sorted(f for f in glob.glob(os.path.join(target, "*.json"))
                   if not os.path.basename(f).startswith("_"))
    if not files:
        print("no rules")
        return 1
    bad = 0
    print(f"{'id':10} {'category':18} {'auto':8} {'conf':7} title")
    print("-" * 88)
    for f in files:
        try:
            r = json.load(open(f, encoding="utf-8"))
        except Exception as e:
            print(f"{os.path.basename(f):10} PARSE ERROR {e}")
            bad += 1
            continue
        if not isinstance(r, dict) or "id" not in r:
            continue          # 规则包清单等非规则文件，跳过
        errs = validate(r)
        flag = "OK " if not errs else "ERR"
        print(f"{r.get('id','?'):10} {r.get('category','?'):18} {r.get('automatable','?'):8} "
              f"{r.get('confidence','?'):7} {r.get('title','')[:40]}")
        for e in errs:
            print(f"{'':10}   ↳ {e}")
            bad += 1
    print("-" * 88)
    print(f"{len(files)} 条规则，{bad} 个问题")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

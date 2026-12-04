# -*- coding: utf-8 -*-
"""把 v0 规则升级到 v1 字段（severity / detector / evidence_spec / samples / version）。

不猜的内容一律留空并标 needs_review，不伪造检测器名。
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 已实现的检测器才能填；未实现的留 unknown，等检测器落地再补
DETECTORS = {
    "DFM-003": {"name": "wall_thickness", "params": {"probe_mm": 50}},
    "DFM-101": {"name": "hole.long_ratio", "params": {}},
    "DFM-102": {"name": "hole.inclined_entry", "params": {}},
    "DFM-103": {"name": "hole.edge_distance", "params": {}},
    "DFM-110": {"name": "fillet.radius_set", "params": {}},
    "DFA-204": {"name": "chamfer.lead_in", "params": {}},
    "DFA-209": {"name": "dims.graspable", "params": {}},
    "DFA-210": {"name": "clearance.tool_access", "params": {}},
}

SEV = {"assembly": "major", "manufacturability": "major", "fit": "major",
       "clearance": "major", "tolerance": "minor"}


def upgrade(rule: dict) -> dict:
    r = dict(rule)
    r.setdefault("severity", SEV.get(r.get("category"), "minor"))
    r.setdefault("evidence_spec", r.get("evidence_required") or [])
    if r.get("automatable") in ("full", "partial"):
        r.setdefault("detector", DETECTORS.get(r["id"], {"name": "unknown", "params": {}}))
    r.setdefault("samples", None)
    r.setdefault("precision_target", 0.95)
    r.setdefault("version", "1.0.0-beta")
    r.setdefault("supersedes", None)
    if r.get("samples") is None:
        r["needs_review"] = "缺正反样例，未达上线门禁"
    return r


def is_rule(d: dict) -> bool:
    return isinstance(d, dict) and "id" in d and "packs" not in d


def main():
    files = []
    for d in ("spec/checks", "spec/checks/draft"):
        files += [f for f in glob.glob(os.path.join(ROOT, d, "*.json"))
                  if not os.path.basename(f).startswith("_")]
    n = 0
    for f in files:
        r = json.load(open(f, encoding="utf-8"))
        if not is_rule(r):
            continue
        json.dump(upgrade(r), open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        n += 1
    print(f"[ok] upgraded {n} rules")


if __name__ == "__main__":
    main()

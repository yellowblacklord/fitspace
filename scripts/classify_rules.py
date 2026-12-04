# -*- coding: utf-8 -*-
"""给所有规则加 aspect（方面）字段，并生成 spec/checks/aspects.json。

方面：general / cnc / injection / sheetmetal / assembly / tolerance
"""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASPECTS = {
    "general": ("通用结构", "跨工艺的结构性规则（壁厚、配合、越界、应力集中）"),
    "cnc": ("机加工工艺性", "钻孔/铣削/车削的工艺约束"),
    "injection": ("注塑件设计", "壁厚均匀、拔模、筋、螺柱、圆角"),
    "sheetmetal": ("钣金件设计", "折弯半径、孔到折弯、孔间距"),
    "assembly": ("装配设计", "可抓取、倒角、紧固空间、零件数"),
    "tolerance": ("公差分析", "尺寸链、形位公差、非线性、柔性件"),
}

RULES = {
    "general": ["DFM-001", "DFM-003", "DFM-004", "DFM-005"],
    "cnc": ["DFM-002"] + [f"DFM-{i}" for i in range(101, 111)],
    "injection": [f"PLA-{i}" for i in range(401, 407)],
    "sheetmetal": [f"SHM-{i}" for i in range(501, 505)],
    "assembly": [f"DFA-{i}" for i in range(201, 211)],
    "tolerance": [f"TOL-{i}" for i in range(301, 312)],
}

DETECTORS = {
    "general": ["wall.thickness", "faces.classify", "boundary.distance"],
    "cnc": ["hole.detect", "hole.opening", "boundary.distance", "fillet.radius_set"],
    "injection": ["draft.angle", "wall.thickness", "faces.classify"],
    "sheetmetal": ["bend.detect", "hole.to_bend", "hole.spacing"],
    "assembly": ["dims.bbox", "chamfer.lead_in", "clearance.tool_access"],
    "tolerance": ["tolerance.chain_model"],
}


def main():
    rule_to_aspect = {rid: asp for asp, ids in RULES.items() for rid in ids}

    n = 0
    missing = []
    for d in ("spec/checks", "spec/checks/draft"):
        for f in glob.glob(os.path.join(ROOT, d, "*.json")):
            b = os.path.basename(f)
            if b.startswith("_") or b in ("packs.json", "aspects.json"):
                continue
            r = json.load(open(f, encoding="utf-8"))
            if not isinstance(r, dict) or "id" not in r:
                continue
            asp = rule_to_aspect.get(r["id"])
            if not asp:
                missing.append(r["id"])
                continue
            r["aspect"] = asp
            r["aspect_name"] = ASPECTS[asp][0]
            json.dump(r, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            n += 1

    aspects = []
    for aid, (name, desc) in ASPECTS.items():
        aspects.append({"id": aid, "name": name, "description": desc,
                        "rules": RULES[aid], "required_detectors": DETECTORS[aid]})
    json.dump({"version": "1.0", "aspects": aspects},
              open(os.path.join(ROOT, "spec/checks/aspects.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print(f"[ok] {n} 条规则标注 aspect；aspects.json 已生成")
    if missing:
        print("未归类：", missing)


if __name__ == "__main__":
    main()

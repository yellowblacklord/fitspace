# -*- coding: utf-8 -*-
"""P0 / E1 · 第三步：把 cat3（112 题）按"问的是什么"切成子类。

粗分，用于判断量级，不用于给单题打标。分完必须人工过一遍 other 桶。
"""
import os
import re

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, "data", "ifc-bench-v2-dedup.csv")
REPORTS = os.path.join(ROOT, "reports")

df = pd.read_csv(CSV)
c3 = df[df["category"] == 3].copy()
print("cat3:", len(c3))

# 顺序即优先级：越"空间"越靠前，度量放最后
BUCKETS = [
    ("visibility", r"\b(visible|visibility|sight|line of sight|overlook|see from|views?)\b"),
    ("connectivity", r"\b(adjacent|adjoining|connect(ed|ivity|s)?|borders?|shares? (a )?(wall|boundary)|access(ible)? (to|from)|linked|entrances?)\b"),
    ("path_egress", r"\b(routes?|paths?|escape|egress|evacuat|travel distance|reach(able)?|walk(ing)?|exits?)\b"),
    ("proximity", r"\b(closest|nearest|furthest|farthest|next to|between)\b"),
    ("orientation", r"\b(orient(ation|ed)?|facing|direction|north|south|east|west|azimuth|rotat)\b"),
    ("containment", r"\b(inside|within|enclose|contain(s|ed)?|belongs? to|hosted)\b"),
    ("position", r"\b(located|location|coordinates?|elevations?|where is|position of|at which)\b"),
    ("semantic", r"\b(what (type|types)|system names|which (elements|roof|system)|structural system|materials? used|grid determined)\b"),
    ("metric_ratio", r"\b(percentages?|percent|ratio|proportion|fraction)\b"),
    ("metric_volume", r"\b(volumes?|volumetric|cu m|cubic|m3|m³)\b"),
    ("metric_area", r"\b(areas?|sqm|sq m|m2|m²|square meters?|gross|footprint|size of|space breakdown|GFA|UFA|largest)\b"),
    ("metric_length", r"\b(lengths?|perimeters?|heights?|widths?|thickness(es)?|depths?|spacing|distances?)\b"),
    ("metric_count", r"\b(how many|number of|count|quantity)\b"),
]
COMPILED = [(n, re.compile(p, re.I)) for n, p in BUCKETS]

# 人工修正（可审计）：正则判错但读题明显属于另一桶的
OVERRIDES = {
    257: "path_egress",   # furthest point -> nearest emergency exit
    325: "proximity",     # which gate is closest to the hospital
    27: "connectivity",   # rooms with direct access to outdoor spaces
    672: "metric_area",   # which room is the largest
    913: "metric_area",   # which rooms are the largest
    7: "metric_length",   # floor-to-floor heights（"between" 误判为 proximity）
    715: "metric_length", # turbine height & spacing（同上）
    978: "metric_area",   # circulation vs usable areas + ratio（同上）
    1027: "semantic",     # structural load paths（"paths" 误判）
    250: "semantic",      # steel beams spanning living room（结构语义）
    287: "metric_area",   # tiling amount by bathroom（面积）
    478: "semantic",      # typical room configuration
}


def classify(q: str) -> str:
    for name, rx in COMPILED:
        if rx.search(q):
            return name
    return "other"


c3["bucket"] = [OVERRIDES.get(r.id, classify(r.question)) for r in c3.itertuples()]
counts = c3["bucket"].value_counts()
print(counts.to_string())

METRIC = ["metric_area", "metric_volume", "metric_length", "metric_count", "metric_ratio"]
SPATIAL = ["visibility", "connectivity", "path_egress", "proximity"]
metric = sum(counts.get(b, 0) for b in METRIC)
spatial = sum(counts.get(b, 0) for b in SPATIAL)

LABEL = {
    "visibility": "可见性 / 视线", "connectivity": "邻接 / 连通 / 进出",
    "path_egress": "路径 / 疏散 / 出口", "proximity": "远近 / 邻近",
    "orientation": "朝向 / 方向", "containment": "包含 / 围合",
    "position": "位置 / 坐标 / 标高", "semantic": "语义问答（非空间）",
    "metric_ratio": "比例 / 百分比", "metric_volume": "体积",
    "metric_area": "面积 / 空间清单", "metric_length": "长度 / 高度 / 距离",
    "metric_count": "计数 / 数量", "other": "其他（待人工归类）",
}

lines = ["# E1 · cat3（几何/空间，112 题）内部构成", "",
         "> 关键词分桶，一条题只进一个桶（按优先级）。粗分，用于判断量级。", "",
         "| 桶 | 含义 | 题数 | 占比 |", "|---|---|---:|---:|"]
for b, n in counts.items():
    lines.append(f"| `{b}` | {LABEL.get(b, b)} | {n} | {n/len(c3):.1%} |")

lines += ["", "## 汇总", "",
          f"- **度量类（面积/体积/长度/计数/比例）：{metric} / {len(c3)} = {metric/len(c3):.1%}**",
          f"- **空间类（可见性/连通/路径/邻近）：{spatial} / {len(c3)} = {spatial/len(c3):.1%}**",
          f"- 语义问答（非空间）：{counts.get('semantic', 0)}",
          f"- 其他：{counts.get('other', 0)}", ""]

for b in ["visibility", "connectivity", "path_egress", "proximity", "orientation", "containment", "position", "semantic", "other"]:
    sub = c3[c3["bucket"] == b]
    if len(sub) == 0:
        continue
    lines += [f"## `{b}`（{len(sub)}）", ""]
    for _, r in sub.iterrows():
        q = str(r["question"]).replace("\n", " ")[:190]
        lines.append(f"- `#{r['id']}` {q}")
    lines.append("")

with open(os.path.join(REPORTS, "E1-cat3-taxonomy.md"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines))
print("report -> reports/E1-cat3-taxonomy.md")
print(f"metric={metric} spatial={spatial} other={counts.get('other',0)}")

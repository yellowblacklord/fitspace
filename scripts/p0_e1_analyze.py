# -*- coding: utf-8 -*-
"""P0 / E1 · 第二步：去重、交叉表、样例，产出准确的数据集画像。"""
import json
import os
import re

import pandas as pd
from huggingface_hub import hf_hub_download

REPO = "sylvainHellin/ifc-bench"
SHA = "d536c338cf76699e1ba0e45dd6efef531e79d64a"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = os.path.join(ROOT, "reports")
DATA = os.path.join(ROOT, "data")
os.makedirs(REPORTS, exist_ok=True)
os.makedirs(DATA, exist_ok=True)


def load(f):
    return pd.read_csv(hf_hub_download(REPO, f, repo_type="dataset", revision=SHA))


v1 = load("questions/ifc-bench-v1.csv")
v2 = load("questions/ifc-bench-v2.csv")
ev = load("questions/eval-split-hellin2026.csv")

q1, q2 = set(v1["question"]), set(v2["question"])
print(f"v1={len(v1)} v2={len(v2)} split={len(ev)}  v1∩v2={len(q1 & q2)}  v1_only={len(q1 - q2)}")

base = v2.rename(columns={"ground_truth": "answer"}).copy()
base["category"] = base["category"].astype(int)
base = base.merge(ev, on="id", how="left")
print("rows", len(base), "unique ids", base["id"].nunique(), "dup", len(base) - base["id"].nunique())

cat_names = {1: "直接检索", 2: "计算聚合", 3: "几何/空间", 4: "信息不完整"}
cat_counts = base["category"].value_counts().sort_index()


def ans_type(x):
    s = str(x).strip()
    low = s.lower()
    if low in ("yes", "no", "true", "false") or low.startswith(("yes,", "yes.", "no,", "no.")):
        return "bool"
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return "number"
    if re.search(r"\d", s):
        return "number_in_text"
    if ";" in s or ("," in s and len(s) < 80):
        return "list"
    return "text"


base["ans_type"] = base["answer"].map(ans_type)
by_cat_type = pd.crosstab(base["category"], base["ans_type"])
by_cat_proj = pd.crosstab(base["category"], base["project"])
split_counts = base["split"].value_counts(dropna=False).to_dict()

cat3 = base[base["category"] == 3]
samples = cat3[["id", "question", "answer", "ifc_model", "project"]].head(8).to_dict("records")

lines = [
    "# E1 · ifc-bench 数据集画像（事实采集）",
    "",
    f"- repo: `{REPO}`",
    f"- **revision: `{SHA}`** ← 所有实验必须固定这个 sha",
    "",
    "## 1. 版本与重复",
    "",
    "| 文件 | 行数 | 说明 |",
    "|---|---:|---|",
    f"| `ifc-bench-v1.csv` | {len(v1)} | 旧版，其中 {len(q1 - q2)} 题不在 v2 |",
    f"| `ifc-bench-v2.csv` | {len(v2)} | **当前主集**（含 category） |",
    f"| `eval-split-hellin2026.csv` | {len(ev)} | 只有 id + split，需按 id 合并 |",
    "",
    f"**有效题量：{base['id'].nunique()} 题**（Qwen 交接文档写 1027，实测 1026，差 1 题）。",
    f"划分：{split_counts}",
    "",
    "## 2. 四类分布（v2）",
    "",
    "| cat | 名称 | 数量 | 占比 |",
    "|---|---|---:|---:|",
]
for c, n in cat_counts.items():
    lines.append(f"| {c} | {cat_names.get(c, '?')} | {n} | {n / len(base):.1%} |")
lines += ["", f"合计 {int(cat_counts.sum())} 题。", "", "## 3. 答案类型 × 类别", "", "```",
          by_cat_type.to_string(), "```", "",
          "> 决定 E1 评分方式：数值题可用相对误差，文本题只能精确匹配或人工判。", "",
          "## 4. 类别 × 项目", "", "```", by_cat_proj.to_string(), "```", "",
          "## 5. category=3（几何/空间）样例", ""]
for s in samples:
    q = str(s["question"]).replace("\n", " ")[:240]
    a = str(s["answer"]).replace("\n", " ")[:140]
    lines += [f"- `#{s['id']}` **{s['project']}/{s['ifc_model']}**  ",
              f"  Q: {q}  ", f"  A: {a}", ""]

lines += ["## 6. 对 E1 的直接影响", "",
          "1. 主集固定 v2（1026 题），v1 只用于观察演化。",
          "2. **cat3 只有 112 题（10.9%）**：单模型 95% 置信区间约 ±9pp，"
          "所以 E1 至少跑 2 个模型，结论按方向表述，不报小数点后两位的差值。",
          "3. 若 cat3 数值题占比低，说明它更接近\"空间判断\"而非\"算数\"，与我们的假设一致。",
          "4. `split` 列必须用上：只在 test 上报数，避免我们无意中在 train 上调 prompt。",
          ""]

with open(os.path.join(REPORTS, "E1-dataset-stats.md"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines))
print("report -> reports/E1-dataset-stats.md")

out = os.path.join(DATA, "ifc-bench-v2-dedup.csv")
base[["id", "question", "answer", "ifc_model", "project", "category", "ans_type", "split"]].to_csv(
    out, index=False, encoding="utf-8")
print("data ->", out, len(base))
print(by_cat_type.to_string())
print(split_counts)

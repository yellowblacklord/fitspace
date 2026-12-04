# -*- coding: utf-8 -*-
"""P0 / E1 · 第一步：把 ifc-bench 拉下来、pin revision、数清楚题目分布。

只做事实采集，不跑模型。输出：
  data/ifc-bench-manifest.json   版本指纹 + 文件清单
  reports/E1-dataset-stats.md    人读的统计
"""
import json
import os
import sys
import hashlib
from collections import Counter

from huggingface_hub import HfApi, hf_hub_download

REPO = "sylvainHellin/ifc-bench"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
REPORTS = os.path.join(ROOT, "reports")
os.makedirs(DATA, exist_ok=True)
os.makedirs(REPORTS, exist_ok=True)


def main():
    api = HfApi()
    info = api.dataset_info(REPO)
    sha = info.sha
    print(f"[pin] {REPO}@{sha}")

    files = api.list_repo_files(REPO, repo_type="dataset")
    csvs = [f for f in files if f.lower().endswith(".csv")]
    ifcs = [f for f in files if f.lower().endswith(".ifc")]
    print(f"[files] total={len(files)} csv={len(csvs)} ifc={len(ifcs)}")

    rows = []
    per_file = []
    import pandas as pd

    for f in csvs:
        try:
            p = hf_hub_download(REPO, f, repo_type="dataset", revision=sha)
            df = pd.read_csv(p)
            df["__file__"] = f
            rows.append(df)
            per_file.append({"file": f, "rows": int(len(df)), "cols": list(df.columns)[:12]})
            print(f"  {f}: {len(df)} rows")
        except Exception as e:  # noqa: BLE001
            per_file.append({"file": f, "error": str(e)[:300]})
            print(f"  {f}: ERROR {e}")

    if not rows:
        print("[fatal] no csv parsed")
        return 2

    df = pd.concat(rows, ignore_index=True)
    print(f"[rows] {len(df)}")
    print(f"[cols] {list(df.columns)}")

    # 自动识别 category 列
    cat_col = None
    for c in df.columns:
        if "categor" in c.lower():
            cat_col = c
            break
    stats = {}
    if cat_col:
        vc = df[cat_col].astype(str).value_counts().to_dict()
        stats["by_category"] = vc
        print(f"[category] {vc}")

    # 常见列名探测
    for cand in ["question", "q", "Question", "answer", "a", "Answer", "project", "model"]:
        if cand in df.columns:
            stats.setdefault("columns_found", []).append(cand)

    manifest = {
        "repo": REPO,
        "revision": sha,
        "last_modified": str(info.last_modified),
        "downloads": getattr(info, "downloads", None),
        "files_total": len(files),
        "csv_count": len(csvs),
        "ifc_count": len(ifcs),
        "rows_total": int(len(df)),
        "columns": [str(c) for c in df.columns],
        "per_file": per_file,
        "stats": stats,
        "sample": json.loads(df.head(3).to_json(orient="records", force_ascii=False)),
    }
    with open(os.path.join(DATA, "ifc-bench-manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    print("[ok] manifest -> data/ifc-bench-manifest.json")

    # 人读报告
    lines = [
        "# E1 · ifc-bench 数据集统计（事实采集）",
        "",
        f"- repo: `{REPO}`",
        f"- **revision: `{sha}`**（所有后续实验必须用这个 sha）",
        f"- last_modified: {info.last_modified}",
        f"- 文件总数: {len(files)}（csv {len(csvs)} / ifc {len(ifcs)}）",
        f"- 题目总行数: **{len(df)}**",
        "",
        "## 列",
        "",
        "```",
        ", ".join(str(c) for c in df.columns),
        "```",
        "",
        "## 分类统计",
        "",
    ]
    if "by_category" in stats:
        lines += ["| category | 数量 | 占比 |", "|---|---:|---:|"]
        total = sum(stats["by_category"].values())
        for k, v in sorted(stats["by_category"].items()):
            lines.append(f"| {k} | {v} | {v/total:.1%} |")
    else:
        lines.append("⚠️ 未找到 category 列，需人工确认列名。")
    lines += ["", "## 各文件行数", "", "| file | rows |", "|---|---:|"]
    for p in per_file:
        if "rows" in p:
            lines.append(f"| `{p['file']}` | {p['rows']} |")
        else:
            lines.append(f"| `{p['file']}` | ❌ {p.get('error','')[:80]} |")
    lines += ["", "## 样例行（前 3 条）", "", "```json",
              json.dumps(manifest["sample"], ensure_ascii=False, indent=2)[:3000],
              "```", ""]
    with open(os.path.join(REPORTS, "E1-dataset-stats.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print("[ok] report -> reports/E1-dataset-stats.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

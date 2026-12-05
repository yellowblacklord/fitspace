# -*- coding: utf-8 -*-
"""生成规则目录与整体回执（Markdown + HTML + PNG 图）。

用法：python scripts\\gen_rules_catalog.py
产物：reports/rules-catalog.md / .html / .png、reports/status-receipt.md
"""
from __future__ import annotations

import glob
import json
import os
from collections import Counter, OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "spec", "checks")
REPORTS = os.path.join(ROOT, "reports")

ASPECT_NAMES = {
    "general": "通用结构", "cnc": "机加工工艺性", "injection": "注塑件设计",
    "sheetmetal": "钣金件设计", "assembly": "装配设计", "tolerance": "公差分析",
    "am": "增材制造",
}
SEV_ORDER = {"blocker": 0, "major": 1, "minor": 2, "info": 3}


def load_rules():
    rules = {}
    for d in (SPEC, os.path.join(SPEC, "draft")):
        for p in glob.glob(os.path.join(d, "*.json")):
            b = os.path.basename(p)
            if b in ("packs.json", "aspects.json") or b.startswith("_"):
                continue
            try:
                r = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            if isinstance(r, dict) and r.get("id"):
                r["_path"] = p
                rules[r["id"]] = r
    return rules


def load_aspects():
    d = json.load(open(os.path.join(SPEC, "aspects.json"), encoding="utf-8"))
    return d["aspects"]


def is_exec(r):
    return bool((r.get("detector") or {}).get("name") and (r.get("evaluator") or {}).get("id"))


def has_samples(r):
    s = r.get("samples") or {}
    out = {}
    for k in ("violating", "passing"):
        rel = s.get(k)
        out[k] = bool(rel) and os.path.exists(os.path.join(ROOT, *rel.split("/")))
    return out


def short_source(src):
    t = (src or {}).get("type", "")
    title = (src or {}).get("title", "")[:40]
    return f"{t} · {title}" if title else t


def fmt_thr(r):
    thr = r.get("thresholds") or {}
    if not thr:
        return ""
    k, v = next(iter(thr.items()))
    if k == "default":
        s = json.dumps(v, ensure_ascii=False)
        return s if len(s) <= 60 else s[:57] + "…"
    return f"{k}: {json.dumps(v, ensure_ascii=False)[:50]}"


def collect():
    rules = load_rules()
    aspects = load_aspects()
    rows = []
    for a in aspects:
        for rid in a["rules"]:
            r = rules.get(rid)
            if not r:
                continue
            rows.append({
                "id": rid, "title": r.get("title", ""), "aspect": a["id"],
                "aspect_name": a.get("name") or ASPECT_NAMES.get(a["id"], ""),
                "severity": r.get("severity", ""),
                "category": r.get("category", ""),
                "exec": is_exec(r),
                "detector": (r.get("detector") or {}).get("name", ""),
                "evaluator": (r.get("evaluator") or {}).get("id", ""),
                "source": short_source(r.get("source")),
                "source_type": (r.get("source") or {}).get("type", ""),
                "thr": fmt_thr(r),
                "req": ",".join(r.get("requires") or []),
                "samples": has_samples(r),
                "verdict": (r.get("verdict") or {}).get("fail_if", ""),
            })
    return rules, aspects, rows


def gen_md(rows, stats):
    out = ["# 规则目录", "",
           f"> 自动生成于 {stats['date']}；共 **{stats['total']} 条规则**，"
           f"其中可执行 **{stats['exec']} 条**；检测器 **{stats['detectors']} 个**。", "",
           "## 总览", "",
           "| 方面 | 规则数 | 可执行 |", "|---|---:|---:|"]
    for k, v in stats["by_aspect"].items():
        out.append(f"| {ASPECT_NAMES.get(k, k)} | {v['total']} | {v['exec']} |")
    out += ["", "## 全部规则", ""]
    for a in stats["aspect_order"]:
        rs = [r for r in rows if r["aspect"] == a]
        if not rs:
            continue
        out += [f"### {ASPECT_NAMES.get(a, a)}（{len(rs)} 条）", "",
                "| 规则 | 标题 | 严重度 | 可执行 | 检测器 | 出处 | 样例 |",
                "|---|---|---|---|---|---|---|"]
        for r in sorted(rs, key=lambda x: (SEV_ORDER.get(x["severity"], 9), x["id"])):
            ex = "✅" if r["exec"] else "—"
            sm = "✓" if r["samples"]["violating"] and r["samples"]["passing"] else "—"
            out.append(f"| `{r['id']}` | {r['title']} | {r['severity']} | {ex} | "
                       f"`{r['detector']}` | {r['source']} | {sm} |")
        out.append("")
    open(os.path.join(REPORTS, "rules-catalog.md"), "w", encoding="utf-8").write("\n".join(out))
    return "\n".join(out)


def gen_png(stats):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    for name in ("Microsoft YaHei", "SimHei"):
        try:
            font_manager.findfont(name, fallback_to_default=False)
            plt.rcParams["font.sans-serif"] = [name]
            break
        except Exception:
            continue
    plt.rcParams["axes.unicode_minus"] = False

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6), dpi=160,
                                   gridspec_kw={"width_ratios": [1.6, 1]})
    keys = list(stats["by_aspect"].keys())
    labels = [ASPECT_NAMES.get(k, k) for k in keys]
    totals = [stats["by_aspect"][k]["total"] for k in keys]
    execs = [stats["by_aspect"][k]["exec"] for k in keys]
    y = range(len(keys))
    ax1.barh(list(y), totals, color="#dbeafe", edgecolor="#93c5fd", label="规则总数")
    ax1.barh(list(y), execs, color="#2563eb", label="可执行")
    ax1.set_yticks(list(y))
    ax1.set_yticklabels(labels, fontsize=9)
    ax1.invert_yaxis()
    ax1.set_title(f"按方面：{stats['total']} 条 / 可执行 {stats['exec']}", fontsize=11)
    ax1.legend(loc="lower right", fontsize=8)
    for i, (t, e) in enumerate(zip(totals, execs)):
        ax1.text(t + 0.2, i, f"{e}/{t}", va="center", fontsize=8, color="#1e3a8a")
    ax1.set_xlim(0, max(totals) * 1.25)

    src = stats["by_source"]
    total_n = sum(src.values()) or 1
    ax2.pie(list(src.values()), labels=list(src.keys()),
            autopct=lambda p: f"{round(p * total_n / 100)}",
            colors=["#93c5fd", "#60a5fa", "#3b82f6", "#1d4ed8", "#bfdbfe"][:len(src)],
            textprops={"fontsize": 9})
    ax2.set_title("规则来源构成", fontsize=11)
    fig.tight_layout()
    path = os.path.join(REPORTS, "rules-catalog.png")
    fig.savefig(path)
    plt.close(fig)
    return path


def gen_html(rows, stats, png_name):
    import base64
    b64 = base64.b64encode(open(os.path.join(REPORTS, png_name), "rb").read()).decode()
    cards = "".join(
        f'<div class="card"><div class="num">{v}</div><div class="lbl">{k}</div></div>'
        for k, v in (("规则总数", stats["total"]), ("可执行", stats["exec"]),
                     ("检测器", stats["detectors"]), ("正反样例", stats["samples"]))
    )
    sections = []
    for a in stats["aspect_order"]:
        rs = [r for r in rows if r["aspect"] == a]
        if not rs:
            continue
        trs = []
        for r in sorted(rs, key=lambda x: (SEV_ORDER.get(x["severity"], 9), x["id"])):
            cls = {"blocker": "sev-b", "major": "sev-m", "minor": "sev-n", "info": "sev-i"}.get(r["severity"], "")
            ex = '<span class="ok">✅</span>' if r["exec"] else '<span class="no">—</span>'
            smp = "✓" if r["samples"]["violating"] and r["samples"]["passing"] else "—"
            trs.append(
                f"<tr><td class=mono>{r['id']}</td><td>{r['title']}</td>"
                f"<td class='{cls}'>{r['severity']}</td><td>{ex}</td>"
                f"<td class=mono>{r['detector']}</td><td>{r['source']}</td>"
                f"<td>{smp}</td><td class=thr>{r['thr']}</td></tr>")
        sections.append(
            f"<h2>{ASPECT_NAMES.get(a, a)} <span class=sub>{len(rs)} 条</span></h2>"
            f"<table><thead><tr><th>规则</th><th>标题</th><th>严重度</th><th>可执行</th>"
            f"<th>检测器</th><th>出处</th><th>样例</th><th>阈值要点</th></tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table>")
    html = f"""<!doctype html><html lang="zh"><meta charset="utf-8">
<title>Fitspace 规则目录</title>
<style>
body{{font-family:"Microsoft YaHei",system-ui,sans-serif;margin:24px;color:#0f172a;background:#f8fafc}}
h1{{margin:0 0 4px}} .sub{{color:#64748b;font-size:13px;font-weight:400}}
.cards{{display:flex;gap:12px;margin:16px 0}}
.card{{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:12px 18px;min-width:110px}}
.card .num{{font-size:26px;font-weight:700;color:#1d4ed8}} .card .lbl{{color:#64748b;font-size:12px}}
img{{max-width:100%;border:1px solid #e2e8f0;border-radius:10px;background:#fff}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:13px;margin:8px 0 20px}}
th,td{{border:1px solid #e2e8f0;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#eff6ff;position:sticky;top:0}} tr:hover td{{background:#f1f5f9}}
.mono{{font-family:Consolas,monospace;font-size:12px}}
.sev-b{{color:#b91c1c;font-weight:700}} .sev-m{{color:#c2410c;font-weight:600}}
.sev-n{{color:#0369a1}} .sev-i{{color:#64748b}}
.ok{{color:#15803d}} .no{{color:#94a3b8}}
.thr{{color:#475569;font-size:12px;max-width:280px}}
</style>
<h1>Fitspace 规则目录</h1>
<div class="sub">自动生成于 {stats['date']} · 共 {stats['total']} 条规则 · 可执行 {stats['exec']} 条</div>
<div class="cards">{cards}</div>
<img src="data:image/png;base64,{b64}" alt="规则分布">
{''.join(sections)}
</html>"""
    open(os.path.join(REPORTS, "rules-catalog.html"), "w", encoding="utf-8").write(html)


def gen_receipt(stats, rows):
    src = stats["by_source"]
    lines = [
        "# 整体回执（2026-12-05）", "",
        "## 一、规则库", "",
        f"- 规则总数 **{stats['total']} 条**，可执行 **{stats['exec']} 条**"
        f"（{stats['exec'] * 100 // max(1, stats['total'])}%），检测器 **{stats['detectors']} 个**",
        f"- 正反样例覆盖 **{stats['samples']} 组**（每条可执行规则一对）",
        "- 未可执行 4 条：DFM-106（螺纹信息）、DFA-201/202/208（功能/BOM/仿真），均缺非几何输入", "",
        "| 方面 | 合计 | 可执行 |", "|---|---:|---:|",
    ]
    for k, v in stats["by_aspect"].items():
        lines.append(f"| {ASPECT_NAMES.get(k, k)} | {v['total']} | {v['exec']} |")
    lines += ["", "## 二、来源构成", "", "| 来源类型 | 条数 |", "|---|---:|"]
    for k, v in src.items():
        lines.append(f"| {k} | {v} |")
    lines += [
        "", "来源类型说明：handbook=机械设计手册；standard=标准/厂内 SOP；"
        "expert=工程经验值；inferred=推理/占位。", "",
        "## 三、本轮新增（2026-12-05）", "",
        "| 批次 | 内容 | 规则数 |", "|---|---|---:|",
        "| SOP 第一批 | 未注倒角、焊接缝隙、方通规格 | 3 |",
        "| SOP 候选批 | 机床行程、门板间隙、ISO 273 过孔 | 3 |",
        "| 手册批 | 铸造壁厚/斜度、倒角分档、孔轴级差、基准制、等级区间、装拆频次、精确用孔、性质翻转 | 9 |",
        "", "## 四、缺口（按优先级）", "",
        "1. **`fits` 数值偏差带**：现只有等级/性质，没有 d/e/f/g 等基本偏差数值；需从手册表格人工转录一次",
        "2. **检测器缺口**：沉头孔/鱼眼孔、箱体镗孔、壁厚过渡、销孔槽（约 6 条候选）",
        "3. **口径待裁决**：CAND-003 圆角上限 vs 表 1-2-10；CAND-004 斜度上限 vs 表 1-2-12",
        "4. **非几何规则**：螺纹信息（DFM-106）、功能/BOM/仿真（DFA-201/202/208）",
        "5. **大模型场景**：AGV（880 实体）/ 龙门（2945 实体）仍需 BOM 拆分与装配级分析",
        "", "## 五、产物", "",
        "- `reports/rules-catalog.md` — 分方面规则清单",
        "- `reports/rules-catalog.html` — 可视化目录（含分布图，浏览器打开）",
        "- `reports/rules-catalog.png` — 分布图",
        "- `reports/status-receipt.md` — 本回执", "",
        "## 六、性能（2026-12-05）", "",
        "- CI 改为进程内批量执行：ci_rules 137.7s → 6.7s，ci_aspects 2~3min → 23.2s，全量 CI ~5 分钟 → 52.8s",
        "- 瓶颈是 python 启动 + OCP 导入（1.02s/次 × 254 次），不是几何计算；换语言不解决，进程内执行才是杠杆",
        "- 真实零件热点仍是 OCC 算法（壁厚 23s/舵轮），后续可批处理或按方面并行", "",
        "## 七、壁厚检测优化（2026-12-05）", "",
        "- 原实现逐三角全采样（舵轮 56k 面片）：冷启动 **62s**",
        "- 改为按面采样（每平面最多 6 条射线、面积加权）：**5s**，p05/min 与全采样一致（7.2 / 0.592）",
        "- 保真开关：`rays_per_face=0` 恢复逐三角全采样；复杂零件上 mode/median 可能略有差异",
        "- 全量 CI 进一步降到 **27s**（此前后 53s）", "",
        "## 八、圆角分类优化（2026-12-05）", "",
        "- 原实现面→实体用 O(F²) IsSame 扫描（1805² ≈ 320 万次），且每特征新建实体分类器",
        "- 改为 `face_solid_map`（O(F)）+ 每实体一个分类器 + bbox 缓存：**65s → 23s**（负载波动 23~60s）",
        "- 剩余开销是 `BRepClass3d_SolidClassifier.Perform`（777 次 ≈ 17s，单次 22ms）",
        "- 试过用面朝向解析判凸凹，与实体分类只有 86% 一致（108/777 不符），故保留分类器",
        "- 分类点按 (实体, 坐标) **去重**：777 → **276 次**分类（2.8×），逐面与直接分类 **0 差异**",
        "- 另试网格射线奇偶（单方向 36/60、多方向 43/60 一致）与法向解析，真实导入模型上均不可靠，放弃",
        "- CI 再降到 **18.5s**（负载高时 50s）",
    ]
    open(os.path.join(REPORTS, "status-receipt.md"), "w", encoding="utf-8").write("\n".join(lines))


def main():
    import datetime
    rules, aspects, rows = collect()
    by_aspect = OrderedDict()
    for r in rows:
        v = by_aspect.setdefault(r["aspect"], {"total": 0, "exec": 0})
        v["total"] += 1
        v["exec"] += 1 if r["exec"] else 0
    src = Counter(r["source_type"] for r in rows)
    dets = {(r.get("detector") or "")}
    stats = {
        "total": len(rows), "exec": sum(1 for r in rows if r["exec"]),
        "detectors": len({r["detector"] for r in rows if r["detector"]}),
        "samples": sum(1 for r in rows if r["samples"]["violating"] and r["samples"]["passing"]),
        "by_aspect": by_aspect, "by_source": dict(src.most_common()),
        "aspect_order": [a["id"] for a in aspects],
        "date": datetime.date.today().isoformat(),
    }
    gen_md(rows, stats)
    png = gen_png(stats)
    gen_html(rows, stats, os.path.basename(png))
    gen_receipt(stats, rows)
    print(f"规则 {stats['total']} / 可执行 {stats['exec']} / 检测器 {stats['detectors']} / 样例 {stats['samples']}")
    print("产物：reports/rules-catalog.{md,html,png}、reports/status-receipt.md")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())

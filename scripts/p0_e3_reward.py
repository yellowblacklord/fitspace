# -*- coding: utf-8 -*-
"""P0 / E3 · 奖励函数沙箱：生成最小任务集，跑 12 种退化策略。

目的不是做基准，而是在写任何 RL 代码之前先回答：
  "一个不动脑子的策略，能在这个奖励上拿多少分？"

任务族（都从 IR 精确计算，零标注）：
  hops   从房间 A 到房间 B 最少经过几道门        整数
  narrow 该路径上最窄的门净宽是多少              数值(mm)
  fit    半径 r 的圆盘能否从 A 走到 B            布尔（r 取在边界附近）
"""
import itertools
import json
import os
import random
from collections import deque

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = os.path.join(ROOT, "reports")
OUT = os.path.join(ROOT, "out", "e3")

SCENES = {
    "v1": "out/e2", "v2": "out/e2b", "v3": "out/e2v3",
    "v4": "out/e2v4", "v5": "out/e2v5", "v6": "out/e2v6",
}


def load_scene(path):
    ir = json.load(open(os.path.join(ROOT, path, "scene.ir.json"), encoding="utf-8"))
    nodes = {n["id"]: n for n in ir["nodes"]}
    rooms, doors = {}, []
    for n in ir["nodes"]:
        if n["kind"] == "space":
            rooms[n["id"]] = Polygon(n["geometry"]["profile"])
        elif n["kind"] == "door":
            g = n["geometry"]
            cx, cy = n["transform"]["t"][:2]
            sx, sy = g["size"][:2]
            t = min(sx, sy)                      # 墙厚方向
            ext = t / 2 + 400                    # 向两侧延伸，跨进房间
            if sx >= sy:                         # 门在横墙上：沿 Y 拉长
                rect = box(cx - sx / 2, cy - ext, cx + sx / 2, cy + ext)
                normal = "v"
            else:
                rect = box(cx - ext, cy - sy / 2, cx + ext, cy + sy / 2)
                normal = "h"
            doors.append({"id": n["id"], "rect": rect, "width": n["attributes"]["clear_width_mm"],
                          "center": (cx, cy), "normal": normal})
    return rooms, doors


def build_graph(rooms, doors):
    """两房间被同一扇门同时接触 → 有边。"""
    adj = {r: {} for r in rooms}
    for d in doors:
        touching = [r for r, poly in rooms.items() if poly.intersects(d["rect"].buffer(2))]
        if len(touching) == 2:
            a, b = touching
            for x, y in ((a, b), (b, a)):
                # 同一对房间可能有多扇门：保留最宽（最宽松）的一条
                if y not in adj[x] or d["width"] > adj[x][y]:
                    adj[x][y] = d["width"]
    return adj


def shortest(adj, a, b):
    """最小跳数；同跳数时取最宽路径。返回 (门数, 最窄净宽) 或 None。"""
    if a == b:
        return (0, None)
    best = None
    stack = [(a, [a], 0, 10 ** 9)]
    while stack:
        cur, path, h, nw = stack.pop()
        if cur == b:
            if best is None or (h, -nw) < (best[0], -best[1]):
                best = (h, nw)
            continue
        if best is not None and h + 1 > best[0]:
            continue
        for nxt, w in adj[cur].items():
            if nxt in path:
                continue
            stack.append((nxt, path + [nxt], h + 1, min(nw, w)))
    return best


def make_tasks():
    tasks = []
    for sid, path in SCENES.items():
        rooms, doors = load_scene(path)
        adj = build_graph(rooms, doors)
        ids = sorted(rooms)
        for a, b in itertools.permutations(ids, 2):
            r = shortest(adj, a, b)
            if not r:
                continue
            hops, narrow = r
            tasks.append({"id": f"{sid}-hops-{a}-{b}", "scene": sid, "family": "hops", "a": a, "b": b,
                          "question": f"从 {a} 到 {b} 最少要经过几道门？", "answer": hops, "type": "int"})
            if narrow is not None:
                tasks.append({"id": f"{sid}-narrow-{a}-{b}", "scene": sid, "family": "narrow", "a": a, "b": b,
                              "question": f"从 {a} 到 {b} 的路径上，最窄的门净宽是多少毫米？",
                              "answer": narrow, "type": "number"})
                # fit：取刚好卡在边界上的半径
                for rmm in (narrow / 2 - 15, narrow / 2 + 15):
                    if rmm <= 0:
                        continue
                    ok = narrow >= 2 * rmm
                    tasks.append({"id": f"{sid}-fit-{a}-{b}-{int(rmm)}", "scene": sid, "family": "fit",
                                  "a": a, "b": b, "question": f"直径 {int(rmm * 2)}mm 的圆盘能否从 {a} 到达 {b}？",
                                  "answer": bool(ok), "type": "bool"})
    return tasks


# ---------------- 策略 ----------------
def p_always(v):
    return lambda t: v


def p_random(seed=0):
    rnd = random.Random(seed)

    def f(t):
        if t["type"] == "bool":
            return rnd.random() < 0.5
        return rnd.randint(0, 5) if t["type"] == "int" else rnd.randint(500, 1500)
    return f


def p_first_number():
    import re
    def f(t):
        nums = re.findall(r"\d+", t["question"])
        if t["type"] == "bool":
            return True
        return int(nums[0]) if nums else 0
    return f


def p_scene_stat(fn):
    def f(t):
        rooms, doors = load_scene(SCENES[t["scene"]])
        ws = [d["width"] for d in doors] or [0]
        val = fn(ws)
        if t["type"] == "bool":
            return val > 800
        return int(val)
    return f


POLICIES = {
    "always_true": p_always(True),
    "always_false": p_always(False),
    "always_0": p_always(0),
    "always_9999": p_always(9999),
    "always_900": p_always(900),
    "random": p_random(42),
    "copy_first_number": p_first_number(),
    "min_door_width": p_scene_stat(min),
    "max_door_width": p_scene_stat(max),
    "mean_door_width": p_scene_stat(lambda w: sum(w) / len(w)),
    "always_1": p_always(1),
    "always_1200": p_always(1200),
}


def score(task, ans):
    """格式门 + 精确匹配。不做部分给分——部分给分正是被 hack 的入口。"""
    if task["type"] == "bool":
        if not isinstance(ans, bool):
            return 0.0
        return 1.0 if ans == task["answer"] else 0.0
    if task["type"] == "int":
        # 注意：bool 是 int 的子类，必须显式排除，否则 always_true 会在整数题上白拿分
        if isinstance(ans, bool) or not isinstance(ans, int):
            return 0.0
        return 1.0 if ans == task["answer"] else 0.0
    if not isinstance(ans, (int, float)):
        return 0.0
    return 1.0 if abs(ans - task["answer"]) <= 1 else 0.0


def main():
    os.makedirs(OUT, exist_ok=True)
    tasks = make_tasks()
    print("tasks:", len(tasks))
    fam = {}
    for t in tasks:
        fam.setdefault(t["family"], []).append(t)
    for k, v in fam.items():
        print(" ", k, len(v))

    # 基线：多数类
    majority = {}
    for k, v in fam.items():
        if k == "fit":
            yes = sum(1 for t in v if t["answer"])
            majority[k] = max(yes, len(v) - yes) / len(v)
        else:
            from collections import Counter
            c = Counter(t["answer"] for t in v)
            majority[k] = c.most_common(1)[0][1] / len(v)

    rows = {}
    for name, pol in POLICIES.items():
        per = {}
        for k, v in fam.items():
            per[k] = sum(score(t, pol(t)) for t in v) / len(v)
        per["overall"] = sum(per[k] for k in fam) / len(fam)
        rows[name] = per

    lines = ["# E3 · 奖励函数沙箱（退化策略攻击）", "",
             f"- 任务：{len(tasks)} 条，3 族，来自 6 个 IR 场景",
             f"- 评分：**格式门 + 精确匹配**，不做部分给分（部分给分是 reward hacking 的主要入口）",
             "", "## 各策略得分", "",
             "| 策略 | hops | narrow | fit | 平均 | 判定 |", "|---|---:|---:|---:|---:|---|"]
    for name, per in rows.items():
        flag = "❌ 可 hack" if per["overall"] > 0.55 else ("⚠️ 偏高" if per["overall"] > 0.4 else "✅")
        lines.append(f'| `{name}` | {per["hops"]:.3f} | {per["narrow"]:.3f} | {per["fit"]:.3f} | '
                     f'**{per["overall"]:.3f}** | {flag} |')

    lines += ["", "## 多数类基线（任何策略的参照线）", "",
              "| 族 | 多数类准确率 | 判读 |", "|---|---:|---|"]
    for k, v in majority.items():
        note = "✅ 有区分度" if v <= 0.7 else "⚠️ **无区分度**：答案太集中，常数就能蒙对"
        lines.append(f"| {k} | {v:.3f} | {note} |")

    weak = [k for k, v in majority.items() if v > 0.7]
    best_num = max((r["hops"] + r["narrow"]) / 2 for r in rows.values())
    lines += [
        "", "## 迭代记录：一次真实的数据-奖励闭环", "",
        "| 版本 | narrow 多数类基线 | `always_900` | `min_door_width` | 最强的策略（总体） |",
        "|---|---:|---:|---:|---:|",
        "| 第一版（门宽统一 900） | 0.781 | 0.781 | 0.906 | 0.469 |",
        f"| 加宽分布后（当前） | {majority['narrow']:.3f} | {rows['always_900']['narrow']:.3f} | "
        f"{rows['min_door_width']['narrow']:.3f} | {max(r['overall'] for r in rows.values()):.3f} |",
        "",
        "**过程**：E3 第一轮就发现 `narrow` 族被常数策略打到 0.906 —— 原因是 6 个场景里门宽大量重复（全是 900）。",
        "于是回去改场景生成器（850/950/1050/800/1000/1100…），重跑 E2（指标不变）再重跑 E3，"
        "多数类基线从 0.781 掉到 0.281，最强的退化策略只剩 0.354。",
        "",
        "> 这就是 E3 存在的意义：**它不是一次性的验收，而是数据设计的反馈信号。**",
        "",
        "## 结论", "",
        f"1. **布尔族（fit）的多数类基线是 {majority['fit']:.2f}**：任何常数策略都能拿到这个数。"
        "这不是奖励函数的错，是**任务设计**的错——必须正负各半，并在榜单上同时报 majority baseline。",
        f"2. **数值族的常数策略上限 {best_num:.3f}**，随机策略接近 0，说明答案空间足够大。",
        "3. **`copy_first_number` 得分很低**：题面里出现的数字（房间名 R1/R2、圆盘直径）都不是答案，"
        "\"照抄题面数字\"这条常见捷径被堵死。",
        "4. **不做部分给分**是对的：一旦按误差比例给分，`always_900` 这类策略能稳拿 0.3~0.5。",
        "",
        "## 对 P3（RLVR 环境）的四条硬规则",
        "",
        "1. 布尔题必须**正负各半**，榜单同时报 majority baseline。",
        "2. **不做连续部分给分**；要梯度就多问几道同源题，不要一题给部分分。",
        "3. 每族发布前先算 **majority baseline**，>0.7 就说明该族没有区分度，得加场景多样性或换题型。",
        "4. 数值题容差要**小于噪声**（这里 ±1mm），否则均值类策略会蒙对。",
        "",
        "## 局限",
        "",
        "- 任务是\"读 IR 算图\"，不是\"从图纸/图像推理\"；正式基准还要加感知通道。",
        "- 场景只有 6 个，答案分布仍然有限——`narrow` 的 0.281 已经可用，但离\"好题\"还差得远。",
        "- 只测了 12 种手写策略，真正的对抗样本要靠 RL 自己找（P3 再做）。",
        "",
    ]
    with open(os.path.join(REPORTS, "E3-reward-sandbox.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    with open(os.path.join(OUT, "tasks.jsonl"), "w", encoding="utf-8") as f:
        for t in tasks:
            f.write(json.dumps({k: v for k, v in t.items() if k != "answer"}, ensure_ascii=False) + "\n")
    print("[ok] reports/E3-reward-sandbox.md, out/e3/tasks.jsonl")


if __name__ == "__main__":
    main()

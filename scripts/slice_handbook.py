# -*- coding: utf-8 -*-
"""从手册全文本中切出章节片段，便于子 agent 定向提炼。"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "books", "mech_handbook_6e.txt")
OUT = os.path.join(ROOT, "data", "books", "handbook_slices")
SLICES = {
    "A_cast_weld": (228, 340),
    "B_cold_machining": (440, 575),
    "C_assembly": (795, 880),
    "D_tolerance_hole": (940, 1140),
}
os.makedirs(OUT, exist_ok=True)
pat = re.compile(r"^===== p\.(\d+) =====$")
cur = 0
buf = []
heads = {k: [] for k in SLICES}
start_page = {k: v[0] for k, v in SLICES.items()}
end_page = {k: v[1] for k, v in SLICES.items()}

with open(SRC, encoding="utf-8", errors="replace") as f:
    for ln in f:
        m = pat.match(ln.strip())
        if m:
            page = int(m.group(1))
            # 关闭上一页
            if cur:
                for k, (s, e) in SLICES.items():
                    if s <= cur <= e:
                        heads[k].append(f"\n===== p.{cur} =====\n" + "".join(buf))
            cur = page
            buf = []
        else:
            buf.append(ln)
    if cur:
        for k, (s, e) in SLICES.items():
            if s <= cur <= e:
                heads[k].append(f"\n===== p.{cur} =====\n" + "".join(buf))

for k, text in heads.items():
    path = os.path.join(OUT, k + ".txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(text))
    print(f"[ok] {path}  {os.path.getsize(path)/1e6:.2f} MB")

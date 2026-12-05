# -*- coding: utf-8 -*-
"""fits：ISO 286 配合符号的解析与 IT 等级查表。

只做两件事（够用且不猜数）：
1. 解析 "H7/g6"、"Φ20 H7/g6"、"H8/f7" 这类写法 → 孔/轴的字母与等级
2. 按直径查 IT 公差值（IT4~IT11，单位 μm），并给出配合性质（间隙/过渡/过盈）

**不做**：具体上下偏差带（d/e/f/g 等的基本偏差需要完整表，数值易错；
需要时按规则里的显式表给，或后续从手册表格人工转录）。
"""
from __future__ import annotations

import re

# ISO 286-1 标准公差 IT 值（μm），直径分段：(下界, 上界] mm
_RANGES = [
    (0, 3), (3, 6), (6, 10), (10, 18), (18, 30), (30, 50), (50, 80),
    (80, 120), (120, 180), (180, 250), (250, 315), (315, 400), (400, 500),
]
_IT = {
    4: [3, 4, 5, 6, 7, 8, 10, 12, 15, 18, 20, 23, 25],
    5: [4, 5, 6, 8, 9, 11, 13, 15, 18, 20, 23, 25, 27],
    6: [6, 8, 9, 11, 13, 16, 19, 22, 25, 29, 32, 36, 40],
    7: [10, 12, 15, 18, 21, 25, 30, 35, 40, 46, 52, 57, 63],
    8: [14, 18, 22, 27, 33, 39, 46, 54, 63, 72, 81, 89, 97],
    9: [25, 30, 36, 43, 52, 62, 74, 87, 100, 115, 130, 140, 155],
    10: [40, 48, 58, 70, 84, 100, 120, 140, 160, 185, 210, 230, 250],
    11: [60, 75, 90, 110, 130, 160, 190, 220, 250, 290, 320, 360, 400],
}

_CLEARANCE_LETTERS_HOLE = set("ABCDEFGH")
_CLEARANCE_LETTERS_SHAFT = set("abcdefgh")
_TRANSITION = set("jsjkMNJK")
_INTERF_LETTERS_HOLE = set("PQRSTUVXYZ")
_INTERF_LETTERS_SHAFT = set("pqrstuvxyz")

_FIT_RE = re.compile(
    r"(?:[Φφφ∅]\s*)?(?P<diam>\d+(?:\.\d+)?)?\s*"
    r"(?P<hole>[A-Z]{1,2})\s*(?P<hg>\d{1,2})"
    r"(?:\s*[/\- ]\s*(?P<shaft>[a-z]{1,2})\s*(?P<sg>\d{1,2}))?"
)


def parse_fit(text: str) -> dict:
    """解析配合写法。

    返回 {"hole_letter","hole_grade","shaft_letter","shaft_grade","diameter_mm"}；
    只有孔（如 "H7"）时 shaft_letter 为 None。
    """
    s = str(text).strip().replace("Φ", "Φ")
    m = _FIT_RE.search(s)
    if not m:
        raise ValueError(f"无法解析配合符号: {text!r}")
    return {
        "hole_letter": m.group("hole"),
        "hole_grade": int(m.group("hg")),
        "shaft_letter": m.group("shaft"),
        "shaft_grade": int(m.group("sg")) if m.group("sg") else None,
        "diameter_mm": float(m.group("diam")) if m.group("diam") else None,
    }


def it_um(diameter_mm: float, grade: int) -> float:
    """标准公差值（μm）。grade 支持 4~11；超出范围抛 ValueError。"""
    if grade not in _IT:
        raise ValueError(f"IT{grade} 未收录（支持 IT4~IT11）")
    d = float(diameter_mm)
    for i, (lo, hi) in enumerate(_RANGES):
        if lo < d <= hi:
            return float(_IT[grade][i])
    if d <= 0:
        raise ValueError("直径必须 > 0")
    raise ValueError(f"直径 {d}mm 超出 500mm（本表只到 500）")


def letter_family(letter: str) -> str:
    """字母族：clearance / transition / interference。"""
    if not letter:
        return "unknown"
    if letter in _CLEARANCE_LETTERS_HOLE or letter in _CLEARANCE_LETTERS_SHAFT:
        return "clearance"
    if letter.lower() in ("js", "j", "k", "m", "n"):
        return "transition"
    if letter.lower() in ("p", "r", "s", "t", "u", "v", "x", "y", "z"):
        return "interference"
    return "unknown"


def nature(fit_text: str) -> str:
    """配合性质：clearance / transition / interference。

    判据（ISO 286 字母族，粗判）：
    - 孔 A~H + 轴 a~h → 间隙
    - 孔 H + 轴 js/k/m/n → 过渡（H + k/m/n 通常过渡或过盈，取决于等级）
    - 孔 H + 轴 p~z → 过盈
    其它组合取两族中更紧的一侧。
    """
    p = parse_fit(fit_text)
    hf = letter_family(p["hole_letter"])
    sf = letter_family(p["shaft_letter"]) if p["shaft_letter"] else "unknown"
    order = {"clearance": 0, "transition": 1, "interference": 2, "unknown": 1}
    if sf == "unknown":
        return hf
    return hf if order[hf] >= order[sf] else sf

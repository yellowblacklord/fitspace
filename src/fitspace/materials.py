# -*- coding: utf-8 -*-
"""材料库：按 material + process 查询阈值。

优先级（在评估器里体现）：
  1. ctx 里显式给的阈值（如 min_wall_mm）
  2. 材料库：material[id][key][process]
  3. 规则自带的 thresholds[process]
  4. 代码默认值
"""
from __future__ import annotations

import json
import os

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_PATH = os.path.join(_ROOT, "spec", "materials", "materials.json")
_CACHE = None


def _load():
    global _CACHE
    if _CACHE is None:
        try:
            _CACHE = json.load(open(_PATH, encoding="utf-8"))
        except Exception:
            _CACHE = {"materials": []}
    return _CACHE


def get(material_id: str | None):
    if not material_id:
        return None
    for m in _load().get("materials", []):
        if m.get("id") == material_id or m.get("name") == material_id:
            return m
    return None


def threshold(material_id, key: str, process: str | None):
    """返回 material[key][process]；查不到返回 None。"""
    m = get(material_id)
    if not m:
        return None
    d = m.get(key) or {}
    if process and process in d:
        return d[process]
    return None


def list_ids():
    return [m.get("id") for m in _load().get("materials", [])]

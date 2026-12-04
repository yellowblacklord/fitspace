# -*- coding: utf-8 -*-
"""检测器注册表。

检测器是纯函数：(TopoDS_Shape, params) -> list[Feature]
- 不读全局状态
- 不写文件
- 失败返回空列表 + reason，不抛异常
"""
from __future__ import annotations

from typing import Callable

from OCP.TopoDS import TopoDS_Shape

from ..features import Feature

Registry = dict[str, Callable[[TopoDS_Shape, dict], list[Feature]]]
_REGISTRY: Registry = {}


def register(name: str):
    def deco(fn):
        _REGISTRY[name] = fn
        return fn
    return deco


def get(name: str):
    return _REGISTRY.get(name)


def list_detectors() -> list[str]:
    return sorted(_REGISTRY)


def run(name: str, shape: TopoDS_Shape, params: dict | None = None) -> list[Feature]:
    fn = _REGISTRY.get(name)
    if fn is None:
        return [Feature(type="error", id=f"detector_missing:{name}", reason=f"未注册的检测器 {name}",
                        confidence=0.0)]
    return fn(shape, params or {})

# -*- coding: utf-8 -*-
"""检测器包：导入即注册。"""
from . import (bends, bends_distance, boundary, chamfers, clearance, dims,
               drafts, faces, fillets, holes, openings, slender, spacing,
               undercut, walls)  # noqa: F401
from .base import get, list_detectors, register, run

__all__ = ["get", "list_detectors", "register", "run"]

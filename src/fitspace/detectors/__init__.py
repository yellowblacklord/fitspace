# -*- coding: utf-8 -*-
"""检测器包：导入即注册。"""
from . import (bends, bends_distance, boss, boundary, cavity, chamfers,
               clearance, contacts, dims, drafts, edge_sharp, extract, faces,
               fillet_kind, fillets, frame, gap, holes, hole_crossing, interference,
               keepout, tol_chain,
               motion, openings, overhang, sequence, shaft_crossholes, shaft_step, slender, spacing, symmetry,
               undercut, walls)  # noqa: F401
from .base import get, list_detectors, register, run

__all__ = ["get", "list_detectors", "register", "run"]

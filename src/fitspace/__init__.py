# -*- coding: utf-8 -*-
"""fitspace · CAD/BIM 合规推理（P1 起步）。"""

__all__ = ["ir", "egress", "compliance"]

# OCCT 并行布尔模式在部分输入上会死锁（低 CPU 卡住）。默认关闭，牺牲一点速度换稳定。
try:
    from OCP.BOPAlgo import BOPAlgo_Options
    BOPAlgo_Options.SetParallelMode(False)
except Exception:
    pass

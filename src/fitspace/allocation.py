# -*- coding: utf-8 -*-
"""公差分配（Chase 方法论的 L1 层）。

两种方法：
  1. 比例分配：Ti = TASM × (Ti0 / Σ ci·Ti0)
  2. 最小成本：min Σ (Ai + Bi/Ti^k)  s.t.  Σ ci·Ti ≤ TASM（WC）或 √Σ(ci·Ti)² ≤ TASM（RSS）

WC 用拉格朗日闭式解；RSS 用二分求 λ。两者都可复算。
"""
from __future__ import annotations

import math

from .tolerance import Chain


def weights(chain: Chain) -> list[float]:
    """灵敏度系数 ci = |sign|（一维链恒为 1）。"""
    return [abs(c.sign) for c in chain.components]


def allocate_proportional(chain: Chain, tasm: float) -> list[float]:
    ci = weights(chain)
    base = sum(c * c_comp.tol for c, c_comp in zip(ci, chain.components)) or 1.0
    k = tasm / base
    return [round(c_comp.tol * k, 6) for c_comp in chain.components]


def cost(tols: list[float], chain: Chain, A: list[float] | None, B: list[float], k: float) -> float:
    A = A or [0.0] * len(tols)
    return sum(A[i] + B[i] / (tols[i] ** k) for i in range(len(tols)))


def allocate_min_cost_wc(chain: Chain, tasm: float, B: list[float] | None = None,
                         k: float = 2.0) -> list[float]:
    """WC 约束下的闭式解：T_i = (k·B_i/(λ·c_i))^(1/(k+1))。"""
    n = len(chain.components)
    ci = weights(chain)
    B = B or [1.0] * n
    p = 1.0 / (k + 1.0)
    # Σ c_i · T_i = TASM  →  解 λ
    s = sum((ci[i] ** (1 - p)) * ((k * B[i]) ** p) for i in range(n))
    lam = (s / tasm) ** (1.0 / p)
    return [round((k * B[i] / (lam * ci[i])) ** p, 6) for i in range(n)]


def allocate_min_cost_rss(chain: Chain, tasm: float, B: list[float] | None = None,
                          k: float = 2.0) -> list[float]:
    """RSS 约束：T_i = (k·B_i/(2λ·c_i²))^(1/(k+2))，λ 用二分求。"""
    n = len(chain.components)
    ci = weights(chain)
    B = B or [1.0] * n
    p = 1.0 / (k + 2.0)

    def tols(lam: float) -> list[float]:
        return [((k * B[i]) / (2 * lam * ci[i] ** 2)) ** p for i in range(n)]

    def f(lam: float) -> float:
        t = tols(lam)
        return math.sqrt(sum((ci[i] * t[i]) ** 2 for i in range(n))) - tasm

    lo, hi = 1e-9, 1e9
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        if f(mid) > 0:      # 还太宽 → 需要更大 λ 收紧
            lo = mid
        else:
            hi = mid
    return [round(v, 6) for v in tols(hi)]


def verify(chain: Chain, tasm: float, tols: list[float], model: str = "wc") -> dict:
    ci = weights(chain)
    if model == "wc":
        total = sum(ci[i] * tols[i] for i in range(len(tols)))
    else:
        total = math.sqrt(sum((ci[i] * tols[i]) ** 2 for i in range(len(tols))))
    return {"total": round(total, 6), "tasm": tasm,
            "pass": total <= tasm + 1e-6, "residual": round(tasm - total, 9)}

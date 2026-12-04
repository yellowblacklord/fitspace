# -*- coding: utf-8 -*-
"""公差链算术引擎（Chase 方法论的 L0 层）。

输入一条**显式声明**的尺寸链，输出 WC / RSS / 贡献度。
不做装配函数的自动生成——那是原文自己承认做不到的事。

链的格式：
{
  "chain_id": "...",
  "components": [{"id","nominal","tol","sign","dist"}],
  "TASM": {"value": 0.6, "rule": "min_gap"},
  "model": "wc" | "rss" | "rss_corrected" | "monte_carlo",
  "correction": {"Cf": 1.5, "Zi": 1.732, "Z": 3.0}
}
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


@dataclass
class Component:
    id: str
    nominal: float
    tol: float
    sign: int = 1
    dist: str = "normal"


@dataclass
class Chain:
    chain_id: str
    components: list[Component]
    tasm: float
    model: str = "wc"
    correction: dict = field(default_factory=dict)

    @property
    def nominal(self) -> float:
        return sum(c.sign * c.nominal for c in self.components)


def load_chain(d: dict) -> Chain:
    comps = [Component(**{k: v for k, v in c.items() if k in
                          ("id", "nominal", "tol", "sign", "dist")})
             for c in d["components"]]
    return Chain(chain_id=d.get("chain_id", "?"), components=comps,
                 tasm=float(d["TASM"]["value"]), model=d.get("model", "wc"),
                 correction=d.get("correction") or {})


def wc(chain: Chain) -> float:
    """最坏情况：Σ |sign|·T"""
    return sum(abs(c.sign) * c.tol for c in chain.components)


def rss(chain: Chain) -> float:
    """统计平方和：√Σ(sign·T)²（默认 ±3σ 口径）"""
    return math.sqrt(sum((c.sign * c.tol) ** 2 for c in chain.components))


def rss_corrected(chain: Chain) -> float:
    """带 Cf 与 Zi 的广义 RSS（survey Eq.3）：Cf·√Σ((∂f/∂xi)·Ti/Zi)²"""
    Cf = float(chain.correction.get("Cf", 1.5))
    Zi_default = float(chain.correction.get("Zi", math.sqrt(3)))
    s = sum(((c.sign * c.tol) / Zi_default) ** 2 for c in chain.components)
    return Cf * math.sqrt(s)


def contribution(chain: Chain) -> list[dict]:
    """各环对总变异的贡献（RSS 口径的平方占比）。"""
    sq = [(c, (c.sign * c.tol) ** 2) for c in chain.components]
    total = sum(v for _, v in sq) or 1.0
    out = [{"id": c.id, "tol": c.tol, "share": round(v / total, 4)} for c, v in sq]
    out.sort(key=lambda x: -x["share"])
    return out


def monte_carlo(chain: Chain, n: int = 200_000, seed: int = 0) -> dict:
    """固定种子的 MC。比较的是**相对名义值的偏差**，不是绝对值。"""
    rng = random.Random(seed)
    nominal = chain.nominal
    lows, sds = [], []
    for c in chain.components:
        if c.dist == "uniform":
            lows.append(c.nominal - c.tol)
            sds.append(None)
        else:
            lows.append(None)
            sds.append(c.tol / 3.0)   # T 解释为 ±3σ
    over = 0
    samples = []
    for _ in range(n):
        v = 0.0
        for c, lo, sd in zip(chain.components, lows, sds):
            x = rng.uniform(lo, c.nominal + c.tol) if lo is not None else rng.gauss(c.nominal, sd)
            v += c.sign * x
        d = abs(v - nominal)
        samples.append(d)
        if d > chain.tasm:
            over += 1
    samples.sort()
    return {"n": n, "seed": seed, "over_rate": round(over / n, 6),
            "p50": round(samples[n // 2], 4), "p95": round(samples[int(n * 0.95)], 4),
            "p99": round(samples[int(n * 0.99)], 4)}


def evaluate(chain: Chain) -> dict:
    dev = {"wc": wc(chain), "rss": rss(chain), "rss_corrected": rss_corrected(chain)}
    used = {"wc": dev["wc"], "rss": dev["rss"],
            "rss_corrected": dev["rss_corrected"],
            "monte_carlo": dev["rss"]}[chain.model]
    res = {
        "chain_id": chain.chain_id, "model": chain.model,
        "nominal": round(chain.nominal, 4), "tasm": chain.tasm,
        "deviation": round(used, 4),
        "pass": used <= chain.tasm,
        "slack": round(chain.tasm - used, 4),
        "all_models": {k: round(v, 4) for k, v in dev.items()},
        "contribution": contribution(chain),
    }
    if chain.model == "monte_carlo":
        res["mc"] = monte_carlo(chain)
        res["pass"] = res["mc"]["over_rate"] < 1e-4
    return res

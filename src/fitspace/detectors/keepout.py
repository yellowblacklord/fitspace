# -*- coding: utf-8 -*-
"""keepout.check：禁入区（keep-out zone）检查。

禁入区由上下文显式声明：
  "keepout_box": [x1, y1, z1, x2, y2, z2]
零件与禁入区的交集体积 > 阈值 → 侵入禁用区域。
"""
from __future__ import annotations

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Pnt

from ..features import Feature
from .base import register


def _volume(shape) -> float:
    props = GProp_GProps()
    try:
        BRepGProp.VolumeProperties_s(shape, props)
        return abs(props.Mass())
    except Exception:
        return 0.0


@register("keepout.check")
def keepout_check(shape, params: dict) -> list[Feature]:
    box = params.get("keepout_box")
    if not box or len(box) != 6:
        return [Feature(type="keepout.summary", id="keepout_summary",
                        measurements={"error": "未声明禁入区"}, confidence=0.0)]
    min_vol = float(params.get("min_volume_mm3", 0.5))
    x1, y1, z1, x2, y2, z2 = [float(v) for v in box]
    try:
        zone = BRepPrimAPI_MakeBox(gp_Pnt(x1, y1, z1), max(1e-6, x2 - x1),
                                   max(1e-6, y2 - y1), max(1e-6, z2 - z1)).Shape()
    except Exception:
        return [Feature(type="keepout.summary", id="keepout_summary",
                        measurements={"error": "禁入区无效"}, confidence=0.0)]
    try:
        vol = _volume(BRepAlgoAPI_Common(shape, zone).Shape())
    except Exception:
        vol = 0.0
    hit = vol > min_vol
    return [Feature(type="keepout", id="keepout",
                    measurements={"box": [round(x1, 2), round(y1, 2), round(z1, 2),
                                          round(x2, 2), round(y2, 2), round(z2, 2)],
                                  "intrusion_mm3": round(vol, 2), "violated": hit},
                    confidence=0.95)]

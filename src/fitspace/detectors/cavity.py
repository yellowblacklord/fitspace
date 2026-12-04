# -*- coding: utf-8 -*-
"""cavity.detect：封闭内腔（增材制造的粉末陷阱）。

判据：一个实体如果只有一个外壳，内腔必然与外部连通（有排粉孔）；
如果存在**内壳**（REVERSED shell），说明里面是封闭空腔——粉末排不出来。
"""
from __future__ import annotations

from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_REVERSED, TopAbs_SHELL, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from ..features import Feature
from .base import register


def _shell_volume(shell):
    try:
        mk = BRepBuilderAPI_MakeSolid(shell)
        if not mk.IsDone():
            return None
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(mk.Solid(), props)
        return abs(props.Mass())
    except Exception:
        return None


@register("cavity.detect")
def cavity_detect(shape, params: dict) -> list[Feature]:
    min_vol = float(params.get("min_volume_mm3", 100.0))
    scol = (getattr(TopoDS, "Solid_s", None) or TopoDS.Solid)
    shc = (getattr(TopoDS, "Shell_s", None) or TopoDS.Shell)

    out: list[Feature] = []
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while exp.More():
        solid = scol(exp.Current())
        shells = []
        e2 = TopExp_Explorer(solid, TopAbs_SHELL)
        while e2.More():
            shells.append(shc(e2.Current()))
            e2.Next()
        for s in shells:
            if s.Orientation() != TopAbs_REVERSED:
                continue
            vol = _shell_volume(s)
            if vol is not None and vol < min_vol:
                continue
            out.append(Feature(type="cavity", id=f"cavity_{len(out)}",
                               measurements={"volume_mm3": round(vol, 1) if vol else None,
                                             "shells_in_solid": len(shells)},
                               confidence=0.9 if vol else 0.7))
        exp.Next()

    out.append(Feature(type="cavity.summary", id="cavity_summary",
                       measurements={"count": len(out),
                                     "total_volume_mm3": round(sum(
                                         float(f.measurements["volume_mm3"] or 0) for f in out), 1)},
                       confidence=1.0))
    return out

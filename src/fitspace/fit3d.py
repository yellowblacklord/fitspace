# -*- coding: utf-8 -*-
"""3D 通过性：给定刚体与矩形开口，判断是否存在某个姿态能穿过。

判据（保守且可复算）：
    存在 R ∈ SO(3)，使刚体在开口平面上的正交投影的包围盒 ≤ (开口宽, 开口高)。

为什么这比 2D 对：2D 只在"物体保持直立"时成立。圆盘直径 700、厚 100，
平面朝向过不了 500 宽的门，立起来（edge-on）投影变成 700×100，就过得去。
姿态必须是搜索变量，不是假设。

不含碰撞库：纯线性代数 + 姿态采样，可给出见证旋转，便于复算。
"""
from __future__ import annotations

import numpy as np

# ---------- 物体采样 ----------


def disc(diameter: float, thickness: float, n: int = 64) -> np.ndarray:
    """圆盘（圆柱）：法向沿 Z。"""
    r = diameter / 2
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = np.stack([r * np.cos(a), r * np.sin(a)], axis=1)
    top = np.column_stack([ring, np.full(n, thickness / 2)])
    bot = np.column_stack([ring, np.full(n, -thickness / 2)])
    return np.vstack([top, bot])


def box(sx: float, sy: float, sz: float) -> np.ndarray:
    x, y, z = sx / 2, sy / 2, sz / 2
    return np.array([[i * x, j * y, k * z] for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)])


# ---------- 姿态 ----------


def _quat_to_R(q: np.ndarray) -> np.ndarray:
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def rotations(n: int = 512, seed: int = 0) -> np.ndarray:
    """n 个随机姿态 + 24 个轴对齐姿态（保证"立起来"这种解一定被覆盖）。"""
    rng = np.random.default_rng(seed)
    qs = rng.normal(size=(n, 4))
    Rs = [_quat_to_R(q) for q in qs]
    for ax in range(3):
        for ang in (0, np.pi / 2, np.pi, 3 * np.pi / 2):
            c, s = np.cos(ang), np.sin(ang)
            R = np.eye(3)
            i, j = [k for k in range(3) if k != ax]
            R[i, i], R[i, j] = c, -s
            R[j, i], R[j, j] = s, c
            Rs.append(R)
    return np.array(Rs)


# ---------- 核心判据 ----------


def projected_extents(points: np.ndarray, R: np.ndarray, axes=(0, 2)) -> tuple[float, float]:
    """旋转后，在开口平面上的投影包围盒。axes 指定开口平面由哪两个坐标轴张成。"""
    p = points @ R.T
    a, b = p[:, axes[0]], p[:, axes[1]]
    return float(a.max() - a.min()), float(b.max() - b.min())


def _rot_about_axis(axis: int, ang: float) -> np.ndarray:
    c, s = np.cos(ang), np.sin(ang)
    R = np.eye(3)
    i, j = [k for k in range(3) if k != axis]
    R[i, i], R[i, j] = c, -s
    R[j, i], R[j, j] = s, c
    return R


def fits_through(points: np.ndarray, width: float, height: float,
                 axes=(0, 2), Rw: np.ndarray | None = None) -> dict:
    """是否存在姿态使投影 ≤ (width, height)。axes 为开口平面的两个坐标轴。

    若只有"宽高互换"后成立，则把旋转再绕开口法向转 90°，使见证姿态本身就可复算
    （否则存下来的 R 投影出来仍然超限，等于见证无效）。
    """
    Rw = Rw if Rw is not None else rotations()
    normal = ({0, 2} and next(k for k in range(3) if k not in axes))
    best = None
    for R in Rw:
        a, b = projected_extents(points, R, axes)
        if a <= width and b <= height:
            cand = (R, a, b)
        elif b <= width and a <= height:
            R2 = _rot_about_axis(normal, np.pi / 2) @ R
            a2, b2 = projected_extents(points, R2, axes)
            if not (a2 <= width and b2 <= height):
                continue
            cand = (R2, a2, b2)
        else:
            continue
        slack = min(width - cand[1], height - cand[2])
        if best is None or slack > best["slack"]:
            best = {"R": cand[0], "proj": [round(cand[1], 1), round(cand[2], 1)],
                    "slack": round(slack, 1)}
    upright = projected_extents(points, np.eye(3), axes)
    upright_ok = (upright[0] <= width and upright[1] <= height)
    return {
        "fits": best is not None,
        "warrant": best,
        "upright_fits": bool(upright_ok),
        "upright_proj": [round(upright[0], 1), round(upright[1], 1)],
        "orientation_matters": bool(upright_ok != (best is not None)),
    }


def yaw_only(points: np.ndarray, width: float, height: float, axes=(0, 2), n: int = 180) -> bool:
    """只允许绕 Z 转（保持直立）时能否通过——这就是"2D 平面前提"的答案。

    注意：**不允许宽高互换**。互换等于把物体侧翻，那就已经不是直立了。
    """
    for ang in np.linspace(0, 2 * np.pi, n, endpoint=False):
        c, s = np.cos(ang), np.sin(ang)
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        a, b = projected_extents(points, R, axes)
        if a <= width and b <= height:
            return True
    return False


def min_aperture(points: np.ndarray, axes=(0, 2), Rw: np.ndarray | None = None) -> tuple[float, float]:
    """该物体能通过的最小开口（所有姿态里最小的包围盒）。"""
    Rw = Rw if Rw is not None else rotations()
    best = (1e9, 1e9)
    for R in Rw:
        a, b = projected_extents(points, R, axes)
        if a * b < best[0] * best[1]:
            best = (a, b)
    return round(best[0], 1), round(best[1], 1)

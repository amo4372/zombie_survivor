# -*- coding: utf-8 -*-
"""扫掠碰撞（swept collision）小工具 —— v2.20.2

为什么需要它
------------
这游戏里"快"的东西很多：弑星者 96px/帧、加特林弹幕、游隼无人机 520px/s、
猎隼巡航弹 620px/s、Boss 追踪弹。如果命中判定只看**当前这一帧的位置点**，
一帧就能跨过一个小目标（追踪弹半径 10、无人机 34、玩家 16），表现为
"明明打中了却没反应"——用户这次报的"追踪弹打不爆"就是这个原因。

统一口径：判定一律用**上一帧位置 → 这一帧位置的线段**去和目标圆/矩形求交，
这样无论帧率多低、速度多快都不会穿过去。
"""
import math

__all__ = ["segment_point_dist", "segment_circle_hit", "segment_aabb_hit",
           "swept_hit_circle"]


def segment_point_dist(x1, y1, x2, y2, px, py):
    """点到线段的最近距离（0 表示点在线段上）"""
    dx = float(x2) - float(x1)
    dy = float(y2) - float(y1)
    _len2 = dx * dx + dy * dy
    if _len2 <= 1e-12:
        return math.hypot(float(px) - float(x1), float(py) - float(y1))
    t = ((float(px) - float(x1)) * dx + (float(py) - float(y1)) * dy) / _len2
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return math.hypot(float(px) - (float(x1) + dx * t),
                      float(py) - (float(y1) + dy * t))


def segment_circle_hit(x1, y1, x2, y2, cx, cy, r):
    """线段与圆是否相交（r 含目标半径 + 弹丸半径 + 容差，调用方自己加）"""
    try:
        return segment_point_dist(x1, y1, x2, y2, cx, cy) <= max(0.0, float(r))
    except Exception:
        return False


def segment_aabb_hit(x1, y1, x2, y2, rect):
    """线段与矩形是否相交（Liang-Barsky 裁剪；与 weapons 里同名实现等价）"""
    try:
        _minx, _miny = float(rect.left), float(rect.top)
        _maxx, _maxy = float(rect.right), float(rect.bottom)
    except Exception:
        return False
    x1, y1, x2, y2 = float(x1), float(y1), float(x2), float(y2)
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for _p, _q in ((-dx, x1 - _minx), (dx, _maxx - x1),
                   (-dy, y1 - _miny), (dy, _maxy - y1)):
        if abs(_p) < 1e-12:
            if _q < 0:
                return False
            continue
        _r = _q / _p
        if _p < 0:
            if _r > t1:
                return False
            if _r > t0:
                t0 = _r
        else:
            if _r < t0:
                return False
            if _r < t1:
                t1 = _r
    return t0 <= t1


def swept_hit_circle(px, py, nx, ny, cx, cy, radius, pad=0.0):
    """通用入口：目标动/不动都行，判定"本帧移动线段"是否扫到圆

    px/py  —— 上一帧位置
    nx/ny  —— 这一帧位置
    cx/cy  —— 目标位置
    radius —— 目标半径（调用方把弹丸/自身体型加进去）
    """
    return segment_circle_hit(px, py, nx, ny, cx, cy, float(radius) + float(pad))

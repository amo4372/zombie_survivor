# -*- coding: utf-8 -*-
"""投掷物飞行统一数学（v2.9.39）

背景：v2.9.23 把「飞行时间」从 1.2s 改到 0.42s 时只改了一半入口，
而 P2 的技能手雷又写着 speed = dist/0.26 + timer 1.1，
于是同一个手雷在不同入口里实际飞行距离天差地别：

    _throw_grenade            speed=400 固定, timer=0.42  -> 永远只飞 168 单位
    _throw_grenade_aimed      speed=dist/0.42, timer=1.2  -> 实飞 2.86 x dist
    _throw_skill_grenade      speed=dist/0.22, timer=0.22  -> 正确
    _throw_skill_grenade_p2   speed=dist/0.26, timer=1.1  -> 实飞 4.23 x dist
    _throw_p2                 speed=dist/1.2,  timer=1.2   -> 正确（但比 P1 慢 3 倍）

落点既然由 vx/vy * timer 决定，就必须让两者来自同一个飞行时间。
本模块提供唯一入口 flight_velocity()：给定「玩家实体世界坐标」和
「目标世界坐标」，返回精确落到目标点的速度向量与飞行时间。
"""
import math

# 投掷物（含技能手雷）统一飞行时间，单位秒
GRENADE_FLIGHT_TIME = 0.42
# 贴脸投掷时的最小飞行时间，避免速度大到穿过墙体判定
_MIN_FLIGHT_TIME = 0.06


def flight_velocity(x0, y0, x1, y1, flight_time=None):
    """从 (x0,y0) 精确落到 (x1,y1) 的速度向量（世界单位/秒）。

    Returns:
        (vx, vy, timer) —— timer 必须原样写进 grenades_in_flight，
        否则落点 = 目标点 * (timer / 反推速度用的时间)。
    """
    try:
        _t = float(GRENADE_FLIGHT_TIME if flight_time is None else flight_time)
    except (TypeError, ValueError):
        _t = GRENADE_FLIGHT_TIME
    if _t < _MIN_FLIGHT_TIME:
        _t = _MIN_FLIGHT_TIME
    try:
        dx = float(x1) - float(x0)
        dy = float(y1) - float(y0)
    except (TypeError, ValueError):
        return 0.0, -300.0, _t
    dist = math.hypot(dx, dy)
    if dist <= 1e-6:
        # 原地投掷：给一个极小速度，避免 0 向量
        return 0.0, -1.0 / _t, _t
    spd = dist / _t
    return dx / dist * spd, dy / dist * spd, _t


def clamp_to_range(x0, y0, x1, y1, max_dist):
    """把目标点沿「玩家 → 目标」方向夹到最大投掷距离内（世界单位）。"""
    try:
        _md = float(max_dist)
    except (TypeError, ValueError):
        return float(x1), float(y1)
    dx = float(x1) - float(x0)
    dy = float(y1) - float(y0)
    dist = math.hypot(dx, dy)
    if dist <= _md or dist <= 1e-6 or _md <= 0:
        return float(x1), float(y1)
    k = _md / dist
    return float(x0) + dx * k, float(y0) + dy * k
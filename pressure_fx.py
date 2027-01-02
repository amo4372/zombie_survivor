# -*- coding: utf-8 -*-
"""v2.22.13 争分夺秒倒计时 / Boss 出场压迫感的纯逻辑阈值。

渲染层（draw_play.py）只负责按这里算出的等级与强度画红暗角、
脉冲数字和 Boss 血条；单独抽出来方便无头测试，避免 import pygame。
"""

# 倒计时紧迫档位（剩余秒数）
TIMER_WARN_SECS = 30.0   # <=30s 进入红色压迫
TIMER_CRITICAL_SECS = 10.0  # <=10s 最强压迫 + 中央警告


def timer_urgency(time_left):
    """返回 (level, base_alpha)。

    level: 0 无压迫；1 紧张（<=30s）；2 危急（<=10s）。
    base_alpha: 0~1 的红暗角基础强度（绘制时再乘脉冲）。
    time_left 为 None / 非法 / <=0 时返回 (0, 0.0)。
    """
    try:
        left = float(time_left)
    except (TypeError, ValueError):
        return 0, 0.0
    if left <= 0:
        return 0, 0.0
    if left <= TIMER_CRITICAL_SECS:
        return 2, 0.62
    if left <= TIMER_WARN_SECS:
        return 1, 0.34
    return 0, 0.0


def pulse_factor(now_seconds, level):
    """随时间正弦呼吸的脉冲系数 0.35~1.0；档位越高节奏越快。"""
    import math
    speed = 7.5 if level >= 2 else 3.6
    wave = 0.5 + 0.5 * math.sin(float(now_seconds) * speed)
    return 0.35 + 0.65 * wave


def boss_pressure(hp_ratio, dist, ref_dist=560.0):
    """Boss 在场时的压迫强度 0~1。

    hp_ratio: Boss 当前血量比例（0~1），血量越低越狂暴；
    dist: Boss 到当前视口主人的像素距离；
    ref_dist: 距离衰减参考值，越近越强。
    """
    try:
        hp = max(0.0, min(1.0, float(hp_ratio)))
    except (TypeError, ValueError):
        hp = 1.0
    try:
        d = max(0.0, float(dist))
    except (TypeError, ValueError):
        d = ref_dist
    prox = max(0.0, min(1.0, 1.0 - d / max(1.0, ref_dist)))
    enrage = 1.0 - hp
    val = 0.30 + 0.38 * prox + 0.32 * enrage
    return max(0.0, min(1.0, val))


def boss_intro_should_show(seen_ids, boss_id, now_ms, intro_until_ms):
    """首次见到某个 Boss 时触发出场横幅。

    返回 (should_show, new_seen_set, intro_until_ms)。
    用 id(boss) 作为单次生成的唯一键；新一局生成新对象，会再次触发。
    """
    seen = set(seen_ids or ())
    if boss_id is None or boss_id in seen:
        return False, seen, intro_until_ms
    seen.add(boss_id)
    return True, seen, int(now_ms) + 2400

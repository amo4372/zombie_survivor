#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.9.30 平衡上限表（唯一数值出口）

背景：被动技能（生命/攻速/暴击/减伤…）的 max_level 是 99，且每级线性叠加。
玩家 30 级就能把护甲堆到 240%、闪避堆到 150%、冷却缩减堆到 -300%——
等于按帧无敌 + 技能无限放。这个模块把所有"可无限叠加"的属性收敛到明确上限，
并给角色词条留一层独立的持久加成（此前角色加成每帧被 _update_stats 重置）。

所有上限都是**最终值**（技能 + 角色 + buff 之后仍会被 clamp），单位见注释。
"""

# ---- 上限（最终值）----
CAP_MAX_HP_MULT = 3.0      # 生命上限倍率（100% → 300%，即 +200%）
CAP_SPEED_MULT = 1.8       # 移速倍率（+80%）
CAP_DAMAGE_MULT = 3.0      # 伤害倍率（+200%）
CAP_FIRE_RATE_MULT = 2.0   # 攻速倍率（射速 +100%）
CAP_RELOAD_MULT = 2.5      # 换弹速度倍率（+150%）
CAP_CRIT_CHANCE = 0.90     # 暴击率 90%
CAP_CRIT_DAMAGE = 3.5      # 暴击伤害 350%
CAP_LIFE_STEAL = 0.15      # 生命偷取 15%
CAP_COOLDOWN_REDUCTION = 0.75   # 冷却缩减最多 75%（乘区下限 0.25）
CAP_ARMOR = 0.75           # 护甲减伤 75%
CAP_DODGE = 0.60           # 闪避 60%
CAP_DMG_REDUCE = 0.60      # 角色/装备直减免伤 60%（与护甲分乘）
CAP_REGEN_RATE = 0.05      # 每秒回血 5% 最大生命
CAP_PICKUP_RANGE = 300     # 拾取范围 300
CAP_EXP_MULT = 2.0         # 经验倍率 +100%


def clamp(value, cap):
    """把 value 收到 [0, cap]（上限都为正数）"""
    try:
        v = float(value)
    except Exception:
        return 0.0
    if v < 0:
        return 0.0
    return cap if v > cap else v


__all__ = [n for n in dir() if n.startswith("CAP_")] + ["clamp"]

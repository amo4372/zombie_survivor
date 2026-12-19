# -*- coding: utf-8 -*-
"""v2.17.0 潜行与听觉（StealthMixin）——草丛躲藏 + 僵尸噪音感知

世界观：丧尸没有视力优势，它们靠声音活着。归民的老规矩是
「草里能蹲，但别在草里开枪」——开火、放技能、跑动都会把自己喊出来。

机制口径（与用户需求对齐）：
* 草丛：一种不挡路、不挡弹的植被。站进去 = 对僵尸「隐身」，
  效果和烟雾里一致（敌人失去目标、原地丢掉仇恨），移速略降。
* 听觉：僵尸有噪音感知。开火 / 放技能 / 冲刺都会在自己身上挂一段噪音，
  这段时间内即使躲在草丛里也会被范围内的僵尸重新锁定。
* 噪音半径按动作区分：狙击/机枪最响，手枪/近战最轻，技能居中，跑动最小。
"""

import math
import random

from config import WHITE
from ui import FloatingText


class StealthMixin:

    # 噪音半径（世界单位）：越大越"吵"
    NOISE_SHOT_DEFAULT = 560.0
    NOISE_SHOT_HEAVY = 720.0
    NOISE_SHOT_LIGHT = 430.0
    NOISE_MELEE = 170.0
    NOISE_THROW = 240.0
    NOISE_SKILL = 520.0
    NOISE_SPRINT = 330.0

    BUSH_SLOW = 0.90          # 草丛里挪速（0.9 = 慢 10%）

    # ==================== 初始化 ====================
    def _init_stealth(self):
        self.noise_rings = []
        self._bush_state = {}

    # ==================== 噪音 ====================
    def _mark_noise(self, p, radius, duration=1.2, kind="gun"):
        """给某个玩家挂一段噪音：范围内的僵尸会发现他（草丛失效）。"""
        if p is None:
            return
        try:
            p.noise_r = max(float(getattr(p, "noise_r", 0.0) or 0.0), float(radius))
            p.noise_t = max(float(getattr(p, "noise_t", 0.0) or 0.0), float(duration))
            p.noise_kind = kind
            if not isinstance(getattr(self, "noise_rings", None), list):
                self.noise_rings = []
            if len(self.noise_rings) < 8:
                self.noise_rings.append({
                    "x": float(p.x), "y": float(p.y),
                    "r": float(radius), "t": 0.0, "dur": 0.55,
                })
        except Exception:
            pass

    def _weapon_noise_radius(self, weapon):
        """按武器类型给一个「有多响」的半径。"""
        try:
            if getattr(weapon, "is_melee", False) or getattr(weapon, "is_scythe", False):
                return self.NOISE_MELEE
            if getattr(weapon, "is_throwable", False):
                return self.NOISE_THROW
            _wt = str(getattr(getattr(weapon, "weapon_type", None), "name", "") or "")
            if _wt in ("SNIPER", "AWM", "RAILGUN", "MINIGUN", "LMG", "HEAVY_MG",
                       "ROCKET_LAUNCHER", "GRENADE_LAUNCHER", "SHOTGUN"):
                return self.NOISE_SHOT_HEAVY
            if _wt in ("PISTOL", "SMG", "KNIFE", "CHAINSAW"):
                return self.NOISE_SHOT_LIGHT
        except Exception:
            pass
        return self.NOISE_SHOT_DEFAULT

    def _player_noisy(self, p, enemy=None):
        """这名玩家此刻是否「被听见」。enemy 为空表示只问状态。"""
        if p is None:
            return False
        _t = float(getattr(p, "noise_t", 0.0) or 0.0)
        if _t <= 0.0:
            return False
        if enemy is None:
            return True
        _r = float(getattr(p, "noise_r", 0.0) or 0.0)
        try:
            return math.hypot(float(p.x) - enemy.x, float(p.y) - enemy.y) <= _r
        except Exception:
            return False

    # ==================== 草丛 ====================
    def is_in_bush(self, x, y, pad=0.0):
        try:
            _w = getattr(self, "world", None)
            if _w is None:
                return False
            return bool(_w.bush_at(x, y, pad))
        except Exception:
            return False

    def _player_hidden(self, p, enemy=None):
        """是否对这只僵尸隐身：烟雾 / 草丛（草丛里制造噪音则不隐身）"""
        if p is None:
            return False
        try:
            if self.is_in_smoke(p.x, p.y):
                return True
        except Exception:
            pass
        try:
            if self.is_in_bush(p.x, p.y) and not self._player_noisy(p, enemy):
                return True
        except Exception:
            pass
        return False

    # ==================== 主循环 ====================
    def _update_stealth(self, dt):
        # 噪音衰减
        for p in self._alive_players():
            _t = float(getattr(p, "noise_t", 0.0) or 0.0)
            if _t > 0.0:
                _t -= float(dt)
                p.noise_t = _t if _t > 0.0 else 0.0
                if p.noise_t <= 0.0:
                    p.noise_r = 0.0
            # 冲刺：脚步本身就是噪音（持续挂短噪音，让附近僵尸咬住你）
            try:
                if getattr(p, "sprinting", False):
                    p._step_noise_cd = float(getattr(p, "_step_noise_cd", 0.0) or 0.0) - float(dt)
                    if p._step_noise_cd <= 0.0:
                        p._step_noise_cd = 0.5
                        self._mark_noise(p, self.NOISE_SPRINT, 0.55, kind="step")
            except Exception:
                pass
            # 进出草丛的提示（每种玩家各记一份）
            try:
                _key = id(p)
                _now = self.is_in_bush(p.x, p.y)
                _prev = self._bush_state.get(_key, False)
                if _now != _prev:
                    self._bush_state[_key] = _now
                    if _now:
                        self.floating_texts.append(FloatingText(
                            p.x, p.y - 46, "隐蔽", color=(150, 225, 150), lifetime=1.1))
            except Exception:
                pass
        # 噪音视觉环
        _rings = getattr(self, "noise_rings", None)
        if _rings:
            _keep = []
            for nr in _rings:
                nr["t"] = float(nr.get("t", 0.0)) + float(dt)
                if nr["t"] < float(nr.get("dur", 0.55)):
                    _keep.append(nr)
            self.noise_rings = _keep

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

from config import WHITE, SkillType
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

    # v2.18.0 草丛缺氧（用户要的恶搞机制）：蹲太久会被自己的呼吸闷死
    BUSH_HOLD_WARN = 6.0      # 秒：开始视野发黑
    BUSH_HOLD_DEATH = 17.0    # 秒：窒息倒地（比倒地救援时间短，救不回来）
    BUSH_HOLD_DECAY = 2.6     # 离开草丛后，缺氧值按这个倍率回退

    # v2.18.0 折光迷彩（仅光学隐身）
    CLOAK_BASE_TIME = 6.0     # v2.19.0 1 级隐身时长（4 → 6 秒，用户要求"可以延长"）
    CLOAK_TIME_STEP = 1.5     # v2.19.0 每级 +1.5 秒 → 6 / 7.5 / 9 / 10.5 / 12
    CLOAK_NOISE_CUT = 0.15    # 每级额外削掉的噪音比例（Lv5 累计 45%）

    # ==================== 初始化 ====================
    def _init_stealth(self):
        self.noise_rings = []
        self._bush_state = {}
        self._bush_hold = {}
        self._bush_hint_cd = {}

    # ==================== 噪音 ====================
    def _mark_noise(self, p, radius, duration=1.2, kind="gun"):
        """给某个玩家挂一段噪音：范围内的僵尸会发现他（草丛失效）。"""
        if p is None:
            return
        try:
            # v2.18.0：折光迷彩只折光不消音，但高等级会把「声音」压小一点
            # （Lv2~Lv5 每级 -10%，最高 -45%），这是它唯一的实战收益。
            _cut = self.optical_noise_cut(p)
            if _cut > 0:
                radius = float(radius) * max(0.2, 1.0 - _cut)
            p.noise_r = max(float(getattr(p, "noise_r", 0.0) or 0.0), float(radius))
            p.noise_t = max(float(getattr(p, "noise_t", 0.0) or 0.0), float(duration))
            p.noise_kind = kind
            if not isinstance(getattr(self, "noise_rings", None), list):
                self.noise_rings = []
            if len(self.noise_rings) < 8:
                # v2.18.0：只有「在草里发声」才记录波纹，开阔地不刷这层提示
                _in_bush = bool(self.is_in_bush(p.x, p.y))
                if _in_bush:
                    self.noise_rings.append({
                        "x": float(p.x), "y": float(p.y),
                        "r": float(radius), "t": 0.0, "dur": 0.55,
                        "in_bush": True,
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
        """v2.19.2 是否对这只敌人「真的隐身」——口径与烟雾完全一致。

        草丛 / 折光迷彩 / 烟雾三者在感知层是等价的：敌人**看不到**、
        不会锁定、不会追击、不会开火。声音不再夺回视野（以前开一枪
        就把草丛里的自己「点亮」给全图僵尸，这是用户连续feedback里
        「还是没有完全隐身」的根因）。听觉仍然存在，但只表现为
        「循声过来看」——见 `_player_heard` 与 `_enemy_investigate`。
        """
        if p is None:
            return False
        try:
            if self.is_in_smoke(p.x, p.y):
                return True
        except Exception:
            pass
        try:
            if self.is_in_bush(p.x, p.y):
                return True
        except Exception:
            pass
        try:
            if self._player_cloaked(p):
                return True
        except Exception:
            pass
        return False

    def _player_heard(self, p, enemy=None):
        """v2.19.2 这名玩家此刻是否「被听见」（只引导寻声，不授予视野）。"""
        return bool(self._player_noisy(p, enemy))

    def _player_visible_to(self, p, viewer):
        """v2.19.4 某个视口能不能「看见」某名玩家 —— 渲染层的唯一口径。

        用户口径（第 4 次强调）：隐身就是**像在烟里一样**，敌方视口里连
        玩家本体都不该存在。所以这里返回 False 的时候，渲染层要把
        本体、名字、血条、倒地标记**整块跳过**，不是调低透明度。
        """
        if p is None:
            return False
        if viewer is None or p is viewer:
            return True
        try:
            _same = int(getattr(p, "team_id", 0) or 0) == int(getattr(viewer, "team_id", 0) or 0)
        except Exception:
            _same = True
        if _same:
            return True
        try:
            return not self._player_hidden(p)
        except Exception:
            return True

    # ==================== v2.19.2 寻声（听得见、看不见） ====================
    def _enemy_investigate(self, enemy, pt, dt, speed_scale=0.55):
        """让敌人朝「声音来源」慢慢摸过去：不锁定、不攻击、不获得视野。

        这是「僵尸有听觉」在真隐身时代的唯一表现：你在草里开枪，
        它们会朝枪声围过来，但看不见你、也打不到你 —— 直到你自己
        走出草丛 / 解除折光，或者被这帮家伙挤得没处躲。
        """
        if enemy is None or pt is None:
            return False
        try:
            _tx, _ty = float(pt[0]), float(pt[1])
        except Exception:
            return False
        _dx, _dy = _tx - float(enemy.x), _ty - float(enemy.y)
        _d = math.hypot(_dx, _dy)
        if _d <= 26.0:
            enemy._invest_pt = None
            return False
        # enemy.speed 的口径是「每帧像素 @60fps」，与 Enemy.update 内部一致
        _sp = float(getattr(enemy, "speed", 1.8) or 1.8) * float(speed_scale)
        _step = _sp * float(dt) * 60.0
        if _step <= 0:
            return False
        _nx, _ny = _dx / _d, _dy / _d
        _x = float(enemy.x) + _nx * _step
        _y = float(enemy.y) + _ny * _step
        try:
            _x, _y = self.world.clamp_position(_x, _y, 18)
        except Exception:
            pass
        enemy.x, enemy.y = _x, _y
        try:
            enemy.angle = math.atan2(_ny, _nx)
            enemy.gait = getattr(enemy, "gait", 0.0) + _step * 0.05
        except Exception:
            pass
        _t = float(getattr(enemy, "_invest_t", 0.0) or 0.0) + float(dt)
        enemy._invest_t = _t
        if _t > 8.0:
            enemy._invest_pt = None
            enemy._invest_t = 0.0
            return False
        return True

    # ==================== v2.18.0 折光迷彩（仅光学隐身） ====================
    def _player_cloaked(self, p):
        """是否处于光学隐身：只影响「被看见」，不影响被听见/被打中。"""
        try:
            return float(getattr(p, "optical_cloak_timer", 0.0) or 0.0) > 0.0
        except Exception:
            return False

    def optical_noise_cut(self, p):
        """隐身等级带来的噪音衰减比例（0 表示没有）。"""
        try:
            if not self._player_cloaked(p):
                return 0.0
            _lv = max(1, min(5, int(getattr(p, "optical_cloak_level", 1) or 1)))
            return max(0.0, (float(_lv) - 1.0) * self.CLOAK_NOISE_CUT)
        except Exception:
            return 0.0

    def _skill_optical_cloak(self):
        """折光迷彩：只折光。开火照旧有枪声、技能照旧有声响、子弹照旧能打中。"""
        pl = getattr(self, "player", None)
        if pl is None:
            return False
        try:
            sk = pl.skill_tree.get_skill(SkillType.OPTICAL_CLOAK)
        except Exception:
            sk = None
        if not sk or int(getattr(sk, "current_level", 0) or 0) <= 0:
            return False
        lv = max(1, min(5, int(sk.current_level)))
        _dur = self.CLOAK_BASE_TIME + self.CLOAK_TIME_STEP * (lv - 1)
        try:
            pl.optical_cloak_timer = float(_dur)
            pl.optical_cloak_level = int(lv)
            pl.optical_cloak_total = float(_dur)
        except Exception:
            return False
        # 视觉：身上一层折光膜 + 手机外屏可读的说明文字
        try:
            self.particles.spawn_explosion(pl.x, pl.y, (140, 240, 210), 18)
        except Exception:
            pass
        try:
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 58, f"折光迷彩 {_dur:0.0f}s · 只折光不消音",
                color=(150, 235, 210), lifetime=1.8))
            self._bark("林昭", "光绕开了，声音没有。")
        except Exception:
            pass
        return True

    # ==================== v2.18.0 草丛缺氧 ====================
    def bush_hold_of(self, p):
        """当前缺氧程度 0~1（1 = 已经闷死）。渲染层读它做黑屏。"""
        if p is None:
            return 0.0
        try:
            _t = float(self._bush_hold.get(id(p), 0.0) or 0.0)
        except Exception:
            _t = 0.0
        if _t <= self.BUSH_HOLD_WARN:
            return 0.0
        _span = max(0.1, self.BUSH_HOLD_DEATH - self.BUSH_HOLD_WARN)
        return max(0.0, min(1.0, (_t - self.BUSH_HOLD_WARN) / _span))

    def _update_bush_hold(self, dt, p):
        """草丛里待着 → 缺氧累积；离开 → 慢慢缓回来。超时直接闷死。"""
        _key = id(p)
        _inside = False
        try:
            _inside = bool(self.is_in_bush(p.x, p.y))
        except Exception:
            _inside = False
        _t = float(self._bush_hold.get(_key, 0.0) or 0.0)
        if _inside:
            _t += float(dt)
        else:
            _t = max(0.0, _t - float(dt) * self.BUSH_HOLD_DECAY)
        self._bush_hold[_key] = _t
        # 提示节奏：4 秒开始给「呼吸发闷」，6 秒起每 2.4 秒催一次
        _cd = float(self._bush_hint_cd.get(_key, 0.0) or 0.0) - float(dt)
        self._bush_hint_cd[_key] = _cd
        if _inside and _cd <= 0.0:
            if _t >= self.BUSH_HOLD_WARN:
                self._bush_hint_cd[_key] = 2.4
                try:
                    self.floating_texts.append(FloatingText(
                        p.x, p.y - 54, "缺氧！离开草丛", color=(235, 120, 110), lifetime=1.2))
                except Exception:
                    pass
            elif _t >= self.BUSH_HOLD_WARN * 0.6:
                self._bush_hint_cd[_key] = 3.0
                try:
                    self.floating_texts.append(FloatingText(
                        p.x, p.y - 50, "草里有股闷味…", color=(200, 210, 160), lifetime=1.2))
                except Exception:
                    pass
        if _inside and _t >= self.BUSH_HOLD_DEATH:
            # 闷死：走正常受伤链路（开发者无敌仍然拦得住）
            self._bush_hold[_key] = 0.0
            try:
                self.floating_texts.append(FloatingText(
                    p.x, p.y - 60, "憋死在草丛里了", color=(190, 60, 60), lifetime=3.0))
            except Exception:
                pass
            # 注意：这条链路**不走**普通伤害结算（护甲/减伤/伤害上限会把它削成半血），
            # 缺氧就是直接躺下：不进入"等救援"的倒地态，队友也拉不回来。
            try:
                if getattr(p, "dev_god", False):
                    return
                p.hp = 0
                p.downed = False
                p.alive = False
                p.permanently_dead = True
                p.rescue_progress = 0.0
                self._spawn_player_death_fx(p, downed=False)
                try:
                    self._reset_weapons_reload(p)
                except Exception:
                    pass
                try:
                    self.assets.play_sound_random(["player_hurt", "hurt"])
                except Exception:
                    pass
            except Exception:
                pass

    # ==================== 主循环 ====================
    def _update_stealth(self, dt):
        # 噪音衰减
        for p in self._alive_players():
            # v2.18.0 折光迷彩倒计时
            try:
                _ct = float(getattr(p, "optical_cloak_timer", 0.0) or 0.0)
                if _ct > 0.0:
                    _ct -= float(dt)
                    p.optical_cloak_timer = _ct if _ct > 0.0 else 0.0
                    if p.optical_cloak_timer <= 0.0:
                        _ft = FloatingText(
                            p.x, p.y - 46, "折光解除", color=(150, 220, 200), lifetime=1.0)
                        _ft.owner = p
                        self.floating_texts.append(_ft)
            except Exception:
                pass
            # v2.18.0 草丛缺氧
            try:
                self._update_bush_hold(dt, p)
            except Exception:
                pass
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
                        _ft = FloatingText(
                            p.x, p.y - 46, "隐蔽", color=(150, 225, 150), lifetime=1.1)
                        _ft.owner = p
                        self.floating_texts.append(_ft)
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

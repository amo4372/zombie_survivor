# -*- coding: utf-8 -*-
"""v2.16.0 铁砧公约正规军（SoldierMixin）

世界观：边境对面是「铁砧公约」。他们不是被感染的怪物，是穿着制式装备、
会喊口令、会找掩体、会掩护队友的**人**。所以他们的行为刻意和僵尸区分：

* 僵尸往前压、贴脸咬；士兵**保持交战距离**、横向走位、成组点射。
* 僵尸投石头；士兵打的是**子弹**——速度快、伤害高、有曳光弹道。
* 士兵有编制：列兵（步枪）、狙击手、重机枪手、工兵、特种兵、军官。

本模块只负责「士兵的战术 AI 与生成逻辑」，渲染与伤害结算仍复用 Enemy /
Projectile / 现有的敌人投射物链路，避免另起一套体系。
"""

import math
import random

from config import EnemyType, FIRE_ORANGE, RED, YELLOW, WHITE
try:
    from buff import BuffType
except Exception:      # pragma: no cover
    BuffType = None
from weapons import Projectile


DIFF_LEVEL = {"简单": 0, "普通": 1, "困难": 2, "地狱": 3}


def diff_level(cfg):
    """难度是中文名（config.difficulty），这里统一转 0~3，避免各处 int() 崩"""
    try:
        _d = getattr(cfg, "difficulty", "普通")
    except Exception:
        _d = "普通"
    if isinstance(_d, int):
        return max(0, min(3, _d))
    return DIFF_LEVEL.get(str(_d), 1)


# 兵种档案：交战距离、点射数量、射击间隔、命中散布（弧度）、移速倍率
# v2.17.0：burst=一次扣扳机打出的弹数，burst_gap=同一串点射里两发之间的间隔（秒）。
# 观感从「一次性散射一簇」变成「连续快速连发」：枪声、枪口焰、曳光都跟着一发一发来。
SOLDIER_PROFILES = {
    "ENEMY_SOLDIER": dict(label="公约列兵", ideal=330.0, band=110.0, burst=4,
                          burst_gap=0.085, interval=1.15, spread=0.075,
                          speed_mult=1.0, tracer=(255, 205, 120)),
    "ENEMY_SNIPER": dict(label="公约狙击手", ideal=620.0, band=140.0, burst=1,
                         burst_gap=0.0, interval=3.2, spread=0.012,
                         speed_mult=0.75, tracer=(255, 120, 120)),
    "ENEMY_HEAVY": dict(label="公约重机枪手", ideal=300.0, band=90.0, burst=8,
                        burst_gap=0.072, interval=2.4, spread=0.15,
                        speed_mult=0.62, tracer=(255, 170, 90)),
    "ENEMY_SAPPER": dict(label="公约工兵", ideal=250.0, band=90.0, burst=0,
                         burst_gap=0.0, interval=3.2, spread=0.0,
                         speed_mult=0.95, tracer=(200, 200, 180)),
    "ENEMY_SPECIAL": dict(label="公约特种兵", ideal=240.0, band=110.0, burst=3,
                          burst_gap=0.065, interval=0.8, spread=0.055,
                          speed_mult=1.45, tracer=(140, 240, 220)),
    "ENEMY_OFFICER": dict(label="公约军官", ideal=380.0, band=120.0, burst=2,
                          burst_gap=0.12, interval=1.5, spread=0.09,
                          speed_mult=1.0, tracer=(255, 230, 140)),
}


# v2.17.0：正规军是否允许混进常规尸潮刷新池。
# 用户口径——公约士兵太频繁，默认彻底移出刷新池，只在「巡逻队 / 狙击手伏击 /
# 军官呼叫增援 / 剧情召唤」这类事件里出现（A-150 体系不走这条路径，不受影响）。
SOLDIERS_IN_NORMAL_POOL = False

# v2.19.4：士兵整体手感下调（用户：士兵伤害和移速都太高，一组人两秒清空血条）。
# 伤害 ×0.68、移速 ×0.78，配合下面的控制类 BUFF 才算"人"而不是"移动炮台"。
SOLDIER_DAMAGE_SCALE = 0.68
SOLDIER_SPEED_SCALE = 0.78


class SoldierMixin:

    # ==================== 生成 ====================
    def _soldier_event_active(self):
        """v2.17.0：当前是否处于「正规军事件」窗口（巡逻队/伏击/剧情召唤）。

        窗口期内才允许军官呼叫增援，平时野外不会有军队建制自己长出来。
        """
        try:
            return float(getattr(self, "soldier_event_timer", 0.0) or 0.0) > 0.0
        except Exception:
            return False

    def _soldier_count(self, kind=None):
        n = 0
        for e in getattr(self, "enemies", []) or []:
            if not getattr(e, "is_soldier", False) or not getattr(e, "alive", False):
                continue
            if kind is None or getattr(e, "soldier_role", "") == kind:
                n += 1
        return n

    def _maybe_soldier_type(self):
        """按时间/难度决定这一只怪要不要"换成"公约士兵，返回 EnemyType 或 None

        v2.17.0：默认直接返回 None —— 正规军已移出常规刷新池，改由世界事件生成。
        想临时放开（调试/特殊模式）把 self.soldier_pool_allowed 置 True 即可。
        """
        if not bool(getattr(self, "soldier_pool_allowed", SOLDIERS_IN_NORMAL_POOL)):
            return None
        try:
            _t = float(getattr(self, "play_time", 0.0) or 0.0)
        except Exception:
            _t = 0.0
        if _t < 70.0:
            return None
        _d = diff_level(getattr(self, "config", None))
        _chance = {0: 0.07, 1: 0.13, 2: 0.19, 3: 0.24}.get(_d, 0.13)
        _chance += min(0.14, _t / 1500.0)      # 越到后面正规军越多
        if random.random() > _chance:
            return None
        # 编制限制：狙击手/军官/工兵不能刷太多
        _n_sniper = self._soldier_count("ENEMY_SNIPER")
        _n_officer = self._soldier_count("ENEMY_OFFICER")
        _n_heavy = self._soldier_count("ENEMY_HEAVY")
        _pool = [("ENEMY_SOLDIER", 46), ("ENEMY_SPECIAL", 18), ("ENEMY_SAPPER", 14)]
        if _n_heavy < 2:
            _pool.append(("ENEMY_HEAVY", 12))
        if _n_sniper < 2:
            _pool.append(("ENEMY_SNIPER", 9))
        if _n_officer < 1:
            _pool.append(("ENEMY_OFFICER", 7))
        _tot = sum(w for _, w in _pool)
        _r = random.uniform(0, _tot)
        _cum = 0.0
        for _k, _w in _pool:
            _cum += _w
            if _r <= _cum:
                return getattr(EnemyType, _k, None)
        return EnemyType.ENEMY_SOLDIER

    def _spawn_soldier_squad(self, count=3, center=None, roles=None, announce=True):
        """生成一支公约小队（特殊事件 / 军官呼叫增援都走这里）"""
        from entities_pkg.enemy import Enemy
        _c = center or (getattr(self.player, "x", 0.0), getattr(self.player, "y", 0.0))
        _roles = list(roles or [])
        _made = []
        for _i in range(int(count)):
            _role = _roles[_i] if _i < len(_roles) else random.choice(
                ["ENEMY_SOLDIER", "ENEMY_SOLDIER", "ENEMY_SPECIAL", "ENEMY_HEAVY",
                 "ENEMY_SAPPER", "ENEMY_SNIPER"])
            _et = getattr(EnemyType, _role, EnemyType.ENEMY_SOLDIER)
            _ang = random.uniform(0, math.pi * 2)
            _dist = random.uniform(430, 640)
            _x = _c[0] + math.cos(_ang) * _dist
            _y = _c[1] + math.sin(_ang) * _dist
            # v2.19.3：小队出生点过地形/毒圈校验（原来只 clamp 边界，会站进墙里）
            try:
                _x, _y = self.spawn_ring_point(_c[0], _c[1], _dist, _dist + 40,
                                               size=24.0, min_gap=260.0, tries=1)
            except Exception:
                try:
                    _x, _y = self.world.clamp_position(_x, _y, 22)
                except Exception:
                    pass
            try:
                _e = Enemy(_x, _y, _et, 1, self.config.difficulty)
            except Exception:
                continue
            if getattr(self, "ai_controller", None) is not None:
                _e.ai_rl = self.ai_controller
            self.enemies.append(_e)
            _made.append(_e)
        if announce and _made:
            try:
                self._bark("指挥部", "侦测到铁砧公约武装人员接近，注意交火！", 3.4)
            except Exception:
                pass
        return _made

    # ==================== 主循环 ====================
    def _update_soldier(self, enemy, dt, target_obj, target_x, target_y):
        """单名士兵的一帧：走位 → 找掩体距离 → 开火。返回 True 表示已接管。"""
        if not getattr(enemy, "alive", True):
            try:
                self._on_enemy_death(enemy)
            except Exception:
                pass
            return True

        _role = getattr(enemy, "soldier_role", "") or "ENEMY_SOLDIER"
        _prof = SOLDIER_PROFILES.get(_role, SOLDIER_PROFILES["ENEMY_SOLDIER"])
        _tx = float(getattr(enemy, "_soldier_tx", getattr(target_obj, "x", target_x)))
        _ty = float(getattr(enemy, "_soldier_ty", getattr(target_obj, "y", target_y)))
        if target_obj is not None:
            _tx, _ty = float(getattr(target_obj, "x", target_x)), float(getattr(target_obj, "y", target_y))
        _dx, _dy = _tx - enemy.x, _ty - enemy.y
        _dist = math.hypot(_dx, _dy) or 1.0
        _ux, _uy = _dx / _dist, _dy / _dist

        # ---- 军官光环：给周围士兵加伤害/射速 ----
        enemy.aura_damage_mult = 1.0
        enemy.aura_rate_mult = 1.0
        # v2.16.2 性能：军官列表每帧缓存一次，不再每名士兵都扫全场（原 O(n²)）
        _es = getattr(self, "enemies", []) or []
        _key = (getattr(self, "_frame_id", -1), len(_es),
                id(_es[0]) if _es else 0, id(_es[-1]) if _es else 0)
        if getattr(self, "_officer_cache_key", None) != _key:
            self._officer_cache = [(o.x, o.y) for o in _es
                                   if getattr(o, "is_officer", False) and getattr(o, "alive", False)]
            self._officer_cache_key = _key
        for _ox, _oy in self._officer_cache:
            if math.hypot(_ox - enemy.x, _oy - enemy.y) <= 330.0:
                enemy.aura_damage_mult = 1.22
                enemy.aura_rate_mult = 1.25
                break

        # ---- 走位：保持在理想交战距离，并沿切向横移（躲弹）----
        _ideal = float(_prof["ideal"])
        _band = float(_prof["band"])
        # v2.19.4：士兵要吃控制类 BUFF。旧版只读 _buff_speed_mult，
        # 冻住/眩晕照样边走边开火（用户："BUFF 对士兵完全没用"）。
        _frozen = float(getattr(enemy, "frozen_timer", 0.0) or 0.0) > 0.0
        _stunned = False
        _slow = 1.0
        try:
            _bm = getattr(enemy, "buff_manager", None)
            if _bm is not None:
                _frozen = _frozen or bool(_bm.is_frozen())
                _stunned = bool(_bm.is_stunned())
                try:
                    if _bm.has_buff(BuffType.SLOW):
                        _slow = min(_slow, 0.55)
                except Exception:
                    pass
                try:
                    _slow = min(_slow, max(0.35, float(_bm.get_speed_mult() or 1.0)))
                except Exception:
                    pass
        except Exception:
            pass
        _can_act = not (_frozen or _stunned)
        _spd = float(getattr(enemy, "speed", 2.0)) * 60.0 * float(_prof["speed_mult"])
        _spd *= float(getattr(enemy, "_buff_speed_mult", 1.0) or 1.0) * SOLDIER_SPEED_SCALE * _slow
        if not _can_act:
            _spd = 0.0
        enemy.strafe_timer = float(getattr(enemy, "strafe_timer", 0.0)) - float(dt)
        if enemy.strafe_timer <= 0:
            enemy.strafe_timer = random.uniform(1.1, 2.4)
            enemy.strafe_dir = random.choice([-1.0, 1.0])
        _sdir = float(getattr(enemy, "strafe_dir", 1.0))

        _mvx = _mvy = 0.0
        if _dist > _ideal + _band:
            _mvx += _ux
            _mvy += _uy
        elif _dist < _ideal - _band:
            _mvx -= _ux * 1.15
            _mvy -= _uy * 1.15
        # 横移（近战距离时更贴脸地拉开，别站着挨打）
        _mvx += -_uy * _sdir * 0.72
        _mvy += _ux * _sdir * 0.72
        _ml = math.hypot(_mvx, _mvy)
        if _ml > 1e-6:
            _mvx, _mvy = _mvx / _ml, _mvy / _ml
        enemy.x += _mvx * _spd * float(dt)
        enemy.y += _mvy * _spd * float(dt)
        try:
            if getattr(self, "world", None) is not None and \
                    self.world.check_collision_for_enemy(enemy.get_rect()):
                enemy.x -= _mvx * _spd * float(dt) * 1.4
                enemy.y -= _mvy * _spd * float(dt) * 1.4
            enemy.x, enemy.y = self.world.clamp_position(enemy.x, enemy.y, enemy.size)
        except Exception:
            pass
        enemy.facing_angle = math.degrees(math.atan2(_uy, _ux))

        # ---- 军官：定期呼叫增援 ----
        if getattr(enemy, "is_officer", False):
            enemy.radio_timer = float(getattr(enemy, "radio_timer", 24.0)) - float(dt)
            if enemy.radio_timer <= 0:
                enemy.radio_timer = random.uniform(26.0, 34.0)
                # v2.17.0：增援只属于「事件中的部队」，平时不会有军官在野外叫人
                if self._soldier_count() < 8 and self._soldier_event_active():
                    self._spawn_soldier_squad(
                        2, center=(enemy.x, enemy.y),
                        roles=["ENEMY_SOLDIER", "ENEMY_SPECIAL"], announce=False)
                    try:
                        self._bark("公约军官", "二组，压上去！火力掩护！", 2.8)
                    except Exception:
                        pass

        # ---- 工兵：投掷手雷（受并发上限约束）----
        if getattr(enemy, "is_sapper", False):
            enemy.throw_cd = float(getattr(enemy, "throw_cd", 3.0)) - float(dt)
            if enemy.throw_cd <= 0:
                if 150.0 <= _dist <= 430.0 and self._throw_budget_left() > 0:
                    enemy.throw_cd = float(_prof["interval"]) * random.uniform(0.85, 1.25)
                    self._spawn_enemy_throwable({
                        "type": random.choice(["grenade", "grenade", "fire"]),
                        "x": enemy.x, "y": enemy.y,
                        "target_x": _tx, "target_y": _ty,
                        "damage": max(12, int(getattr(enemy, "damage", 10) * 1.6)),
                        "owner": "enemy_minion",
                    })
                else:
                    enemy.throw_cd = 0.8
            return True

        # ---- 开火 ----
        # v2.19.4：冻结/眩晕期间不能扣扳机（连发队列也停，恢复后继续）
        if not _can_act:
            enemy._burst_left = 0
            enemy._burst_gap = 0.0
            enemy._muzzle_flash = 0.0
            return True
        enemy.fire_timer = float(getattr(enemy, "fire_timer", 0.6)) - float(dt)
        enemy._muzzle_flash = max(0.0, float(getattr(enemy, "_muzzle_flash", 0.0)) - float(dt))
        enemy.aim_timer = float(getattr(enemy, "aim_timer", 0.0)) - float(dt)

        if getattr(enemy, "is_sniper", False):
            # 狙击手：先亮 0.9 秒瞄准线（给玩家反应窗口），再打一发高伤
            if enemy.aim_timer > 0:
                try:
                    from ui import SlashArc
                    self.slash_arcs.append(SlashArc(
                        enemy.x, enemy.y, math.atan2(_uy, _ux), _dist,
                        (255, 80, 80), lifetime=0.08, kind="tracer"))
                except Exception:
                    pass
                if enemy.aim_timer <= 0.0001:
                    self._soldier_shoot(enemy, _ux, _uy, count=1, spread=0.006,
                                        damage_mult=1.75, color=(255, 120, 120), speed=20.0)
                    enemy.fire_timer = float(_prof["interval"]) * random.uniform(0.9, 1.2)
                return True
            if enemy.fire_timer <= 0 and _dist <= _ideal + _band + 140:
                enemy.aim_timer = 0.9
                try:
                    self.assets.play_sound("crossbow")
                except Exception:
                    pass
            return True

        # v2.17.0：先推进「正在打的那一串连发」——每发之间留 burst_gap 的空档，
        # 打完一串才回到 interval 冷却。观感是突突突的连射，而不是一次喷出一簇。
        self._soldier_burst_step(enemy, dt, _ux, _uy, _prof)

        if enemy.fire_timer <= 0 and int(getattr(enemy, "_burst_left", 0) or 0) <= 0 \
                and _dist <= _ideal + _band + 60:
            _burst = max(1, int(_prof["burst"]) or 1)
            _spread = float(_prof["spread"]) * (1.0 if diff_level(getattr(self, "config", None)) >= 2 else 0.8)
            enemy._burst_spread = _spread
            enemy._burst_speed = 12.5 if _burst <= 4 else 11.5
            enemy._burst_left = _burst
            enemy._burst_gap = 0.0
            enemy.fire_timer = float(_prof["interval"]) / max(0.4, float(getattr(enemy, "aura_rate_mult", 1.0)))
            # 第一发立刻出膛，后面的按 gap 排队
            self._soldier_burst_step(enemy, 0.0, _ux, _uy, _prof)
        return True

    def _soldier_burst_step(self, enemy, dt, ux, uy, prof):
        """推进士兵当前这一串连发：倒计时到了就打一发出去。"""
        _left = int(getattr(enemy, "_burst_left", 0) or 0)
        if _left <= 0:
            return
        _gap = float(prof.get("burst_gap", 0.085) or 0.085)
        enemy._burst_gap = float(getattr(enemy, "_burst_gap", 0.0) or 0.0) - float(dt)
        # 正常帧率下**一帧只出一发**（连射该是"突突突"，不是一簇散射）；
        # 只在掉帧（dt 很大）时允许每帧补 3 发把节奏追回来。
        _guard = 0
        _guard_limit = 3 if float(dt) > 0.045 else 1
        while int(getattr(enemy, "_burst_left", 0) or 0) > 0 \
                and float(getattr(enemy, "_burst_gap", 0.0) or 0.0) <= 0.0 \
                and _guard < _guard_limit:
            _guard += 1
            if self._bullet_budget_left() <= 0:
                enemy._burst_left = 0
                break
            self._soldier_shoot(
                enemy, ux, uy, count=1,
                spread=float(getattr(enemy, "_burst_spread", prof["spread"]) or 0.0),
                damage_mult=1.0, color=prof["tracer"],
                speed=float(getattr(enemy, "_burst_speed", 12.5) or 12.5),
                quiet=_guard > 1)
            enemy._burst_left = int(getattr(enemy, "_burst_left", 0)) - 1
            enemy._burst_gap = float(getattr(enemy, "_burst_gap", 0.0)) + _gap
            if enemy._burst_left <= 0:
                enemy._burst_gap = 0.0

    def _soldier_shoot(self, enemy, ux, uy, count=3, spread=0.07, damage_mult=1.0,
                       color=(255, 200, 120), speed=12.5, quiet=False):
        """士兵开火：一组点射（子弹走敌方投射物链路）"""
        _base = math.atan2(uy, ux)
        enemy._muzzle_flash = 0.08
        # 难度伤害系数：简单/普通手下留情，地狱才满额（否则一组列兵两秒清空新手血条）
        _dm = {0: 0.55, 1: 0.75, 2: 0.95, 3: 1.12}.get(
            diff_level(getattr(self, "config", None)), 0.75)
        _dmg = max(3, int(float(getattr(enemy, "damage", 8)) * damage_mult * _dm
                          * SOLDIER_DAMAGE_SCALE
                          * float(getattr(enemy, "aura_damage_mult", 1.0))))
        for _i in range(max(1, int(count))):
            if self._bullet_budget_left() <= 0:
                break
            _ang = _base + random.uniform(-spread, spread)
            _p = Projectile(enemy.x + math.cos(_base) * (enemy.size + 4),
                            enemy.y + math.sin(_base) * (enemy.size + 4),
                            math.cos(_ang) * speed, math.sin(_ang) * speed,
                            _dmg, 900, color, 5)
            _p.is_enemy_bullet = True
            _p.owner = None
            self.enemy_projectiles.append(_p)
            try:
                from ui import SlashArc
                self.slash_arcs.append(SlashArc(
                    enemy.x, enemy.y, _ang, 118, color, lifetime=0.07, kind="tracer"))
            except Exception:
                pass
        if quiet:
            return
        try:
            self.assets.play_sound_random(["shoot_rifle", "shoot_pistol", "crossbow"])
        except Exception:
            pass

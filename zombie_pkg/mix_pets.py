# -*- coding: utf-8 -*-
"""v2.19.0 军犬（PetsMixin）—— 被动召唤物

需求口径：
* 点了「军犬」这个**被动**技能，身边就会多一条黑背；
* 它会扑咬附近的感染者（PvP 里也会咬敌对玩家）；
* 它会用鼻子替你"探路"：定期放一圈感知波，把范围内的目标标出来（信息）；
* 它能被打：僵尸近身会咬它，敌方子弹也能打穿它；
* 血量归零 → 夹着尾巴回到你脚边**休整**，过一段时间重新出动（不回血池、不消耗道具）。

实现注意：
* 跟机动支援一样，**主机侧结算**（房客端只渲染），否则两端各跑一套会分叉；
* 状态就是一个 dict 列表，绘制走预渲染贴图（unit_art_dog），CPU 只做 blit；
* 所有数值按等级查表，不写死在逻辑里，方便以后调平衡。
"""

import math
import random

from ui import FloatingText, DamageNumber

GREEN = (150, 220, 160)


class PetsMixin:

    # 等级表（下标 = 等级 - 1）
    # v2.19.0：被动技能统一 3 级（skills._apply_tuning 会把被动压到 3 级），
    # 所以等级表也只做 3 档：3 级就是"双犬"。
    DOG_HP = (120.0, 190.0, 260.0)
    DOG_DAMAGE = (26.0, 54.0, 82.0)
    DOG_SENSE = (300.0, 380.0, 460.0)
    DOG_REST = (14.0, 10.0, 6.0)
    DOG_SPEED = 215.0
    DOG_BITE_CD = 0.62
    DOG_BITE_RANGE = 34.0
    DOG_SIZE = 13.0
    DOG_FOLLOW_R = 74.0
    DOG_MAX = 2

    # ==================== 初始化 ====================
    def _init_pets(self):
        self.dogs = []
        self.dog_pings = []

    # ==================== 工具 ====================
    def _dog_level(self, p):
        try:
            sk = p.skill_tree.get_skill("COMBAT_DOG")
        except Exception:
            sk = None
        if sk is None:
            try:
                from config import SkillType
                sk = p.skill_tree.get_skill(SkillType.COMBAT_DOG)
            except Exception:
                sk = None
        try:
            return max(0, min(3, int(getattr(sk, "current_level", 0) or 0)))
        except Exception:
            return 0

    def _dog_stats(self, lv):
        _i = max(0, min(4, int(lv) - 1))
        return {
            "hp": self.DOG_HP[_i],
            "damage": self.DOG_DAMAGE[_i],
            "sense": self.DOG_SENSE[_i],
            "rest": self.DOG_REST[_i],
        }

    def _dogs_of(self, owner):
        return [d for d in (getattr(self, "dogs", None) or [])
                if d.get("owner") is owner and d.get("alive", True)]

    # ==================== 生成 / 补员 ====================
    def _ensure_dogs(self, owner):
        """按技能等级补齐这条犬（Lv5 两条）。"""
        if owner is None:
            return
        lv = self._dog_level(owner)
        if lv <= 0:
            return
        if not isinstance(getattr(self, "dogs", None), list):
            self.dogs = []
        _want = 2 if lv >= 3 else 1
        _have = self._dogs_of(owner)
        if len(_have) >= _want:
            return
        st = self._dog_stats(lv)
        for _ in range(_want - len(_have)):
            _idx = len(_have) + _
            _ang = math.pi * (0.75 + 0.25 * _idx)
            d = {
                "owner": owner,
                "team": int(getattr(owner, "team_id", 0) or 0),
                "x": float(owner.x) + math.cos(_ang) * 34.0,
                "y": float(owner.y) + math.sin(_ang) * 34.0,
                "hp": float(st["hp"]), "max_hp": float(st["hp"]),
                "damage": float(st["damage"]), "sense": float(st["sense"]),
                "rest_time": float(st["rest"]),
                "state": "active", "rest_t": 0.0,
                "bite_t": 0.0, "acquire": 0.0, "target": None,
                "angle": _ang, "gait": 0.0, "gait_t": 0.0,
                "ping_t": 0.6, "bark_t": 0.0, "hurt_fx": 0.0,
                "trail_t": 0.0, "size": self.DOG_SIZE, "alive": True,
                "level": lv,
            }
            self.dogs.append(d)
            try:
                self.floating_texts.append(FloatingText(
                    d["x"], d["y"] - 30, "军犬跟上来了", color=GREEN, lifetime=1.8))
                self.assets.play_sound("dog_bark")
            except Exception:
                pass

    def _release_dogs(self):
        """换局 / 换角色时清空（由 game_core 每局重置调用）。"""
        self.dogs = []
        self.dog_pings = []

    # ==================== 每帧推进 ====================
    def _update_dogs(self, dt):
        _ds = getattr(self, "dogs", None)
        if not isinstance(_ds, list):
            self.dogs = _ds = []
        # 感知波计时（绘制用）——
        for _pg in list(getattr(self, "dog_pings", None) or []):
            _pg["t"] = float(_pg.get("t", 0.0)) + float(dt)
            if _pg["t"] >= float(_pg.get("dur", 1.1)):
                try:
                    self.dog_pings.remove(_pg)
                except Exception:
                    pass
        # 犬标记衰减（渲染层画括号用）
        try:
            for _e in list(getattr(self, "enemies", None) or [])[:180]:
                _mk = float(getattr(_e, "dog_marked", 0.0) or 0.0)
                if _mk > 0.0:
                    _e.dog_marked = max(0.0, _mk - float(dt))
            for _pp in self._all_players():
                if _pp is None:
                    continue
                _mk = float(getattr(_pp, "dog_marked", 0.0) or 0.0)
                if _mk > 0.0:
                    _pp.dog_marked = max(0.0, _mk - float(dt))
        except Exception:
            pass
        # v2.15.4 同款：房客端不本地推进
        if getattr(self, "_net_is_client", None) and self._net_is_client():
            return
        # 谁该有狗
        try:
            for _p in self._all_players():
                if _p is None:
                    continue
                self._ensure_dogs(_p)
        except Exception:
            pass
        if not _ds:
            return
        _enemies = [e for e in (getattr(self, "enemies", []) or [])
                    if e is not None and getattr(e, "alive", True)]
        _pvp = bool(getattr(getattr(self, "config", None), "pvp_enabled", False))
        _bullets = list(getattr(self, "enemy_projectiles", []) or [])
        for d in list(_ds):
            if not d.get("alive", True):
                try:
                    _ds.remove(d)
                except Exception:
                    pass
                continue
            owner = d.get("owner")
            if owner is None:
                d["alive"] = False
                continue
            lv = self._dog_level(owner)
            if lv <= 0:
                d["alive"] = False
                continue
            # 主人换了等级 → 同步数值
            st = self._dog_stats(lv)
            d["damage"], d["sense"], d["rest_time"] = st["damage"], st["sense"], st["rest"]
            d["level"] = lv
            d["hurt_fx"] = max(0.0, float(d.get("hurt_fx", 0.0)) - float(dt))
            d["bark_t"] = max(0.0, float(d.get("bark_t", 0.0)) - float(dt))

            # ---------- 休整 ----------
            if d.get("state") == "rest":
                d["rest_t"] = float(d.get("rest_t", 0.0)) - float(dt)
                # 缩在主人脚边
                _ax = float(getattr(owner, "x", d["x"])) - 22.0
                _ay = float(getattr(owner, "y", d["y"])) + 20.0
                d["x"] += (_ax - d["x"]) * min(1.0, 4.0 * dt)
                d["y"] += (_ay - d["y"]) * min(1.0, 4.0 * dt)
                if d["rest_t"] <= 0.0:
                    d["state"] = "active"
                    d["hp"] = float(d.get("max_hp", st["hp"]))
                    d["target"] = None
                    d["bite_t"] = 0.0
                    try:
                        self.floating_texts.append(FloatingText(
                            d["x"], d["y"] - 28, "军犬重新出动", color=GREEN, lifetime=1.6))
                        self.assets.play_sound("dog_bark")
                    except Exception:
                        pass
                continue

            # ---------- 选目标 ----------
            d["acquire"] = float(d.get("acquire", 0.0)) - float(dt)
            _tgt = d.get("target")
            if _tgt is not None and (not getattr(_tgt, "alive", True) or getattr(_tgt, "downed", False)):
                _tgt = None
            if _tgt is None or d["acquire"] <= 0.0:
                _tgt = self._dog_pick_target(d, owner, _enemies, _pvp)
                d["target"] = _tgt
                d["acquire"] = 0.45
                if _tgt is not None and float(d.get("bark_t", 0.0)) <= 0.0:
                    d["bark_t"] = 3.0
                    try:
                        self.floating_texts.append(FloatingText(
                            d["x"], d["y"] - 26, "汪！", color=(255, 236, 180), lifetime=0.8))
                        self.assets.play_sound("dog_bark")
                    except Exception:
                        pass

            # ---------- 移动 ----------
            _spd = self.DOG_SPEED
            if _tgt is not None:
                _dx, _dy = float(_tgt.x) - d["x"], float(_tgt.y) - d["y"]
                _dist = math.hypot(_dx, _dy) or 1.0
                d["angle"] = math.atan2(_dy, _dx)
                if _dist > self.DOG_BITE_RANGE * 0.7:
                    _step = min(_spd * float(dt), _dist - self.DOG_BITE_RANGE * 0.55)
                    if _step > 0:
                        d["x"] += _dx / _dist * _step
                        d["y"] += _dy / _dist * _step
                        d["gait_t"] = float(d.get("gait_t", 0.0)) + float(dt)
                        if d["gait_t"] >= 0.16:
                            d["gait_t"] = 0.0
                            d["gait"] = 1.0 - float(d.get("gait", 0.0))
                else:
                    d["bite_t"] = float(d.get("bite_t", 0.0)) - float(dt)
                    if d["bite_t"] <= 0.0:
                        d["bite_t"] = self.DOG_BITE_CD
                        self._dog_bite(d, _tgt)
            else:
                # 跟随主人，落在侧后方
                _ax = float(getattr(owner, "x", d["x"])) - 34.0
                _ay = float(getattr(owner, "y", d["y"])) + 26.0
                _dx, _dy = _ax - d["x"], _ay - d["y"]
                _dist = math.hypot(_dx, _dy)
                if _dist > 18.0:
                    d["angle"] = math.atan2(_dy, _dx)
                    _step = min(_spd * float(dt) * 0.85, _dist - 14.0)
                    if _step > 0:
                        d["x"] += _dx / _dist * _step
                        d["y"] += _dy / _dist * _step
                        d["gait_t"] = float(d.get("gait_t", 0.0)) + float(dt)
                        if d["gait_t"] >= 0.18:
                            d["gait_t"] = 0.0
                            d["gait"] = 1.0 - float(d.get("gait", 0.0))
                elif float(getattr(owner, "downed", False)):
                    # 主人倒地：守在旁边（不挡救援，也不乱跑）
                    d["angle"] = math.atan2(float(owner.y) - d["y"], float(owner.x) - d["x"])

            # ---------- 感知波（信息） ----------
            d["ping_t"] = float(d.get("ping_t", 0.0)) - float(dt)
            if d["ping_t"] <= 0.0:
                d["ping_t"] = 1.35
                _sense = float(d.get("sense", 300.0))
                if not isinstance(getattr(self, "dog_pings", None), list):
                    self.dog_pings = []
                if len(self.dog_pings) < 6:
                    self.dog_pings.append({
                        "x": d["x"], "y": d["y"], "r": _sense,
                        "t": 0.0, "dur": 1.1, "team": int(d.get("team", 0)),
                    })
                # 把范围内目标标出来（渲染层画括号）
                _n = 0
                for _e in _enemies:
                    try:
                        if math.hypot(_e.x - d["x"], _e.y - d["y"]) <= _sense:
                            _e.dog_marked = 1.3
                            _n += 1
                    except Exception:
                        continue
                if _pvp:
                    for _p in self._all_players():
                        if int(getattr(_p, "team_id", 0) or 0) == int(d.get("team", 0)):
                            continue
                        if math.hypot(_p.x - d["x"], _p.y - d["y"]) <= _sense:
                            try:
                                _p.dog_marked = 1.3
                            except Exception:
                                pass
                if _n and float(d.get("bark_t", 0.0)) <= 0.0:
                    d["bark_t"] = 4.0
                    try:
                        self.floating_texts.append(FloatingText(
                            d["x"], d["y"] - 30, f"嗅到 {_n} 个目标", color=(220, 226, 200),
                            lifetime=1.4))
                    except Exception:
                        pass

            # ---------- 挨打：僵尸近身撕咬 ----------
            d["bite_t2"] = float(d.get("bite_t2", 0.0)) - float(dt)
            if d["bite_t2"] <= 0.0:
                _near = []
                for _e in _enemies[:64]:
                    try:
                        if math.hypot(_e.x - d["x"], _e.y - d["y"]) < float(d.get("size", 13)) + 22:
                            _near.append(_e)
                    except Exception:
                        continue
                if _near:
                    _bite = 0.0
                    for _z in _near[:2]:
                        _bite += min(float(getattr(_z, "damage", 10) or 10) * 0.42, 14.0)
                    d["hp"] = float(d.get("hp", 1.0)) - max(3.0, _bite)
                    d["hurt_fx"] = 0.25
                    d["bite_t2"] = 0.6
            # ---------- 挨打：敌方子弹 ----------
            if float(d.get("hp", 1.0)) > 0.0:
                for _pr in _bullets:
                    try:
                        if not getattr(_pr, "alive", True):
                            continue
                        if math.hypot(_pr.x - d["x"], _pr.y - d["y"]) > float(d.get("size", 13)) + 6:
                            continue
                        d["hp"] = float(d.get("hp", 1.0)) - float(getattr(_pr, "damage", 8) or 8)
                        d["hurt_fx"] = 0.25
                        _pr.alive = False
                        try:
                            self.enemy_projectiles.remove(_pr)
                        except Exception:
                            pass
                        break
                    except Exception:
                        continue
            if float(d.get("hp", 1.0)) <= 0.0:
                self._dog_down(d)

    # ==================== 目标 / 啃咬 / 倒下 ====================
    def _dog_pick_target(self, d, owner, enemies, pvp):
        """优先咬"正在威胁主人"的目标，其次最近的。"""
        _sense = float(d.get("sense", 300.0))
        _best = None
        _best_score = 1e9
        for e in enemies:
            try:
                _dist = math.hypot(e.x - d["x"], e.y - d["y"])
                if _dist > _sense:
                    continue
                _score = _dist
                # 咬主人身边的优先级更高
                try:
                    if math.hypot(e.x - owner.x, e.y - owner.y) < 150:
                        _score -= 90
                except Exception:
                    pass
                if _score < _best_score:
                    _best_score = _score
                    _best = e
            except Exception:
                continue
        if pvp:
            for p in self._all_players():
                try:
                    if p is owner or int(getattr(p, "team_id", 0) or 0) == int(d.get("team", 0)):
                        continue
                    if getattr(p, "downed", False) or not getattr(p, "alive", True):
                        continue
                    _dist = math.hypot(p.x - d["x"], p.y - d["y"])
                    if _dist > _sense:
                        continue
                    if _dist < _best_score:
                        _best_score = _dist
                        _best = p
                except Exception:
                    continue
        return _best

    def _dog_bite(self, d, target):
        _dmg = float(d.get("damage", 26.0))
        try:
            if hasattr(target, "take_damage"):
                _is_player = hasattr(target, "skill_tree")
                if _is_player:
                    target.take_damage(_dmg, damage_type="melee", source="player",
                                       attacker=d.get("owner"))
                else:
                    target.take_damage(_dmg)
                    if not getattr(target, "alive", True):
                        try:
                            self._on_enemy_death(target)
                        except Exception:
                            pass
            try:
                self.damage_numbers.append(DamageNumber(target.x, target.y, _dmg, damage_type="melee"))
            except Exception:
                pass
            d["hurt_fx"] = 0.0
            try:
                d["lunge"] = 0.18
            except Exception:
                pass
        except Exception:
            pass

    def _dog_down(self, d):
        """血量归零：回到主人脚边休整，过一段时间重新出动。"""
        d["state"] = "rest"
        d["hp"] = 0.0
        d["target"] = None
        d["rest_t"] = float(d.get("rest_time", 12.0))
        owner = d.get("owner")
        if owner is not None:
            d["x"] = float(getattr(owner, "x", d["x"])) - 20.0
            d["y"] = float(getattr(owner, "y", d["y"])) + 18.0
        try:
            self.floating_texts.append(FloatingText(
                d["x"], d["y"] - 26, "军犬负伤，撤回休整", color=(240, 170, 140), lifetime=2.0))
            self.particles.spawn(d["x"], d["y"], (200, 120, 100), 10, (1.5, 3), (-1, 1), (0.3, 0.6))
        except Exception:
            pass

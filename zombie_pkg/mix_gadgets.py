# -*- coding: utf-8 -*-
"""v2.17.0 阵地器械（GadgetsMixin）——反步兵地雷

世界观：归民在废墟里翻出来的旧世代军械。铁砧公约把它当标准装备，
归民把它当「不用守夜的哨兵」：埋下去，等脚步声。

设计口径（与用户需求对齐）：
* 布设：拾取地面道具「地雷」→ 进投掷物库存（Q 投掷）→ 落地即自动展开埋设。
* 触发：僵尸、公约士兵、敌方玩家踩上去（半径内）→ 短引信后起爆。
* 反制：
  1) 公约工兵（is_sapper）走到雷区会**排雷**（持续 2.4s，被赶走就打断）；
  2) 敌方子弹打在地雷上直接击毁（曳光打爆，含公约士兵与远程僵尸的弹）；
  3) 雷场有数量上限，布置过量时最早的会失效（避免无限堆雷堵门）。
"""

import math
import random

from config import RED, ORANGE, YELLOW, WHITE
from ui import FloatingText, DamageNumber


class GadgetsMixin:

    MINE_MAX_PER_TEAM = 8
    MINE_ARM_TIME = 1.1          # 落地到可触发的展开时间
    MINE_LIFE = 180.0
    MINE_RADIUS = 152.0          # v2.19.0 爆炸杀伤半径（中幅上调：108 → 152）
    MINE_TRIGGER_RADIUS = 46.0   # v2.19.0 踩发判定半径（30 → 46）
    MINE_FUSE = 0.16             # 踩上到起爆的短引信
    MINE_DAMAGE = 195.0          # v2.19.0 伤害中幅上调：115 → 195
    MINE_DEFUSE_TIME = 2.4

    # ==================== 初始化 ====================
    def _init_gadgets(self):
        self.mines = []
        self._mine_seq = 0

    # ==================== 布设 ====================
    def deploy_mine(self, owner, x, y):
        """在 (x, y) 埋一颗地雷；返回地雷字典。"""
        if not isinstance(getattr(self, "mines", None), list):
            self.mines = []
        _team = int(getattr(owner, "team_id", 0) or 0) if owner is not None else 0
        self._mine_seq = int(getattr(self, "_mine_seq", 0)) + 1
        _m = {
            "id": self._mine_seq,
            "x": float(x), "y": float(y),
            "team": _team, "owner": owner,
            "arm": float(self.MINE_ARM_TIME),
            "life": float(self.MINE_LIFE),
            "fuse": -1.0,
            "defuse": 0.0,
            "beep": 0.0,
            "alive": True,
        }
        self.mines.append(_m)
        # 同阵营雷场上限：超出后最早的一颗失效（防止堵门无限堆）
        _mine_list = [m for m in self.mines if m.get("alive") and int(m.get("team", 0)) == _team]
        while len(_mine_list) > self.MINE_MAX_PER_TEAM:
            _old = _mine_list.pop(0)
            _old["alive"] = False
        try:
            self.particles.spawn(x, y, (150, 150, 150), 8, (3, 6), (-1, 1), (0.3, 0.7))
        except Exception:
            pass
        return _m

    # ==================== 主循环 ====================
    def _update_mines(self, dt):
        _ms = getattr(self, "mines", None)
        if not _ms:
            return
        _enemies = [e for e in (getattr(self, "enemies", []) or [])
                    if e is not None and getattr(e, "alive", False)]
        _enemy_bullets = list(getattr(self, "enemy_projectiles", []) or [])
        _keep = []
        for m in _ms:
            if not m.get("alive", True):
                continue
            m["life"] = float(m.get("life", self.MINE_LIFE)) - float(dt)
            if m["life"] <= 0:
                m["alive"] = False
                continue
            if m.get("arm", 0.0) > 0.0:
                m["arm"] = float(m["arm"]) - float(dt)
                _keep.append(m)
                continue

            # ---- 反制 1：公会工兵排雷 ----
            _sapper = None
            for e in _enemies:
                if not getattr(e, "is_sapper", False):
                    continue
                if math.hypot(e.x - m["x"], e.y - m["y"]) <= 78.0:
                    _sapper = e
                    break
            if _sapper is not None:
                m["defuse"] = float(m.get("defuse", 0.0)) + float(dt)
                m["beep"] = max(0.0, float(m.get("beep", 0.0)) - float(dt))
                if m["defuse"] >= self.MINE_DEFUSE_TIME:
                    m["alive"] = False
                    try:
                        self.floating_texts.append(FloatingText(
                            m["x"], m["y"] - 26, "地雷已被排除", color=(190, 190, 190), lifetime=1.6))
                        self.particles.spawn(m["x"], m["y"], (170, 170, 170), 12,
                                             (2, 5), (-2, 2), (0.3, 0.7))
                    except Exception:
                        pass
                    continue
            else:
                m["defuse"] = max(0.0, float(m.get("defuse", 0.0)) - float(dt) * 1.6)

            # ---- 反制 2：敌方子弹击毁 ----
            _shot = None
            for b in _enemy_bullets:
                if getattr(b, "alive", True) is False:
                    continue
                try:
                    _bx = float(getattr(b, "x", 0.0))
                    _by = float(getattr(b, "y", 0.0))
                    _rect = getattr(b, "rect", None)
                    if _rect is not None:
                        _bx, _by = float(_rect.centerx), float(_rect.centery)
                    if math.hypot(_bx - m["x"], _by - m["y"]) <= 20.0:
                        _shot = b
                        break
                except Exception:
                    continue
            if _shot is not None:
                m["alive"] = False
                try:
                    _shot.alive = False
                except Exception:
                    pass
                try:
                    self.floating_texts.append(FloatingText(
                        m["x"], m["y"] - 24, "地雷被打爆!", color=(255, 150, 90), lifetime=1.2))
                    self.particles.spawn_explosion(m["x"], m["y"], ORANGE, 16)
                    self.assets.play_sound("explosion_small")
                except Exception:
                    pass
                continue

            # ---- 踩发判定 ----
            if m.get("fuse", -1.0) >= 0.0:
                m["fuse"] = float(m["fuse"]) - float(dt)
                if m["fuse"] <= 0.0:
                    self._mine_explode(m, _enemies)
                    continue
                _keep.append(m)
                continue

            _triggered = False
            _tr = self.MINE_TRIGGER_RADIUS
            for e in _enemies:
                _es = float(getattr(e, "size", 16) or 16)
                if math.hypot(e.x - m["x"], e.y - m["y"]) <= _tr + _es:
                    _triggered = True
                    break
            if not _triggered:
                # v2.19.0：不再按阵营豁免 —— 自己埋的雷自己也会踩响、也会被炸
                for p in self._alive_players():
                    if getattr(p, "downed", False) or not getattr(p, "alive", True):
                        continue
                    if math.hypot(p.x - m["x"], p.y - m["y"]) <= _tr + 8.0:
                        _triggered = True
                        try:
                            self.floating_texts.append(FloatingText(
                                p.x, p.y - 34, "自己人的雷！", color=(255, 170, 120), lifetime=1.0))
                        except Exception:
                            pass
                        break
            if _triggered:
                m["fuse"] = float(self.MINE_FUSE)
                try:
                    self.assets.play_sound("ui_click")
                    self.floating_texts.append(FloatingText(
                        m["x"], m["y"] - 26, "触发!", color=YELLOW, lifetime=0.5))
                except Exception:
                    pass
            _keep.append(m)
        self.mines = _keep

    def _mine_explode(self, m, _enemies=None):
        _x, _y = float(m["x"]), float(m["y"])
        m["alive"] = False
        _dmg = float(self.MINE_DAMAGE)
        _r = float(self.MINE_RADIUS)
        try:
            # v2.22.9：地雷补齐火球/扩散环，并放出伤害型冲击波
            self._spawn_explosion_fx(_x, _y, _r, color=ORANGE, scale=0.95,
                                     shake=14.0, sound="explosion", particles=56, big=True)
            self.particles.spawn_explosion(_x, _y, RED, 26)
            self._spawn_damage_shockwave(_x, _y, _r, _dmg,
                                         owner=m.get("owner"), color=(255, 214, 150))
        except Exception:
            pass
        # 对敌人（僵尸/公约士兵）结算：越近越痛，附击退
        _es = _enemies if _enemies is not None else [
            e for e in (getattr(self, "enemies", []) or []) if getattr(e, "alive", False)]
        for e in _es:
            _d = math.hypot(e.x - _x, e.y - _y)
            if _d > _r + float(getattr(e, "size", 16) or 16):
                continue
            _hurt = _dmg * max(0.35, 1.0 - _d / max(1.0, _r))
            try:
                e.take_damage(_hurt)
                if _d > 1:
                    _kx, _ky = (e.x - _x) / _d, (e.y - _y) / _d
                    e.x += _kx * 60
                    e.y += _ky * 60
                e.knockdown(0.4)
                self.damage_numbers.append(DamageNumber(e.x, e.y, _hurt, damage_type="explosion"))
                if not getattr(e, "alive", True):
                    self._on_enemy_death(e)
            except Exception:
                continue
        # 对玩家结算：v2.19.0 起**同阵营也吃**（自己的雷炸自己）
        for p in self._alive_players():
            if getattr(p, "permanently_dead", False):
                continue
            _same = int(getattr(p, "team_id", 0) or 0) == int(m.get("team", 0))
            _d = math.hypot(p.x - _x, p.y - _y)
            if _d > _r:
                continue
            _hurt = _dmg * max(0.3, 1.0 - _d / max(1.0, _r)) * (0.9 if _same else 0.85)
            try:
                p.take_damage(_hurt, damage_type="explosion", from_front=False,
                              attack_x=_x, attack_y=_y, attacker=m.get("owner"),
                              source="player")
            except Exception:
                pass

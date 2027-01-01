# -*- coding: utf-8 -*-
"""v2.16.0 战场短事件（WorldEventMixin）

原来的"特殊事件"每张图只有一次、而且多半只是换个提示文字。这里做的是
**短时战场事件**：十几秒到三十几秒，来去都快，但每一件都会当场改变打法。

设计口径：
* 同时只跑一个事件，结束进入 55~95 秒冷却（难度越高越密）。
* 事件都有播报（指挥部/敌台）+ HUD 顶部横幅 + 倒计时。
* 事件不复用剧情里的 special_event 字段，互不干扰。
"""

import math
import random

from config import EnemyType
from .mix_soldiers import diff_level


class WorldEventMixin:

    # 事件表：key -> (显示名, 最短持续, 最长持续, 最小开局秒数, 权重)
    WORLD_EVENTS = {
        # v2.17.0：正规军移出常规刷新池后，巡逻/伏击/装甲侦察成为唯一出处，
        # 所以三个带兵事件权重上调，保证「军队」这条线仍有存在感。
        "patrol":     ("敌军巡逻队", 26.0, 34.0, 65.0, 20),
        "barrage":    ("敌炮兵压制", 14.0, 20.0, 95.0, 11),
        "supply":     ("补给空投", 18.0, 22.0, 60.0, 10),
        "horde":      ("尸潮涌动", 18.0, 26.0, 80.0, 13),
        "blackout":   ("全城断电", 16.0, 20.0, 110.0, 8),
        "fog":        ("浓雾", 20.0, 26.0, 70.0, 9),
        "bloodmoon":  ("血月", 18.0, 22.0, 150.0, 7),
        "jam":        ("通讯干扰", 10.0, 14.0, 120.0, 7),
        "snipernest": ("狙击手伏击", 22.0, 28.0, 130.0, 11),
        "armored":    ("装甲侦察队", 24.0, 30.0, 210.0, 7),
        "sandstorm":  ("沙尘暴", 16.0, 22.0, 100.0, 6),
    }

    # ==================== 初始化 / 主循环 ====================
    def _init_world_events(self):
        self.world_event = None          # 当前事件 dict
        self.world_event_cd = 88.0       # 距下一次事件的冷却（v2.16.2：降低刷新频率）
        self.world_event_history = []
        # v2.17.0：正规军事件窗口（>0 时允许军官呼叫增援，事件结束自然关闭）
        self.soldier_event_timer = 0.0
        # 事件对全局的临时修正（结束时还原）
        self.ev_vision_mult = 1.0
        self.ev_enemy_speed_mult = 1.0
        self.ev_enemy_damage_mult = 1.0
        self.ev_spawn_mult = 1.0
        self.ev_accuracy_mult = 1.0
        self.ev_cd_freeze = 0.0

    def _update_world_events(self, dt):
        if not hasattr(self, "world_event"):
            self._init_world_events()
        if getattr(self, "_net_is_client", lambda: False)():
            return

        try:
            if float(getattr(self, "soldier_event_timer", 0.0) or 0.0) > 0.0:
                self.soldier_event_timer = max(
                    0.0, float(self.soldier_event_timer) - float(dt))
        except Exception:
            pass

        ev = self.world_event
        if ev:
            ev["t"] = float(ev.get("t", 0.0)) + float(dt)
            try:
                self._world_event_tick(ev, dt)
            except Exception:
                pass
            if ev["t"] >= float(ev.get("dur", 1.0)):
                try:
                    self._world_event_end(ev)
                except Exception:
                    pass
                self.world_event = None
                self.world_event_history.append(ev.get("key"))
                if len(self.world_event_history) > 12:
                    del self.world_event_history[:len(self.world_event_history) - 12]
                self.world_event_cd = random.uniform(85.0, 140.0)
            return

        self.world_event_cd -= float(dt)
        if self.world_event_cd > 0:
            return
        try:
            _t = float(getattr(self, "play_time", 0.0) or 0.0)
        except Exception:
            _t = 0.0
        self._world_event_start(self._pick_world_event(_t))
        if not self.world_event:
            self.world_event_cd = 26.0

    def _pick_world_event(self, game_time):
        pool = []
        for key, (name, _d0, _d1, min_t, w) in self.WORLD_EVENTS.items():
            if game_time < min_t:
                continue
            if key in self.world_event_history[-2:]:
                continue     # 最近两次出现过的不连着来
            pool.append((key, float(w)))
        if not pool:
            return None
        tot = sum(w for _, w in pool)
        r = random.uniform(0, tot)
        cum = 0.0
        for key, w in pool:
            cum += w
            if r <= cum:
                return key
        return pool[-1][0]

    # ==================== 事件实现 ====================
    def _world_event_start(self, key):
        if not key:
            return
        name, d0, d1, _min_t, _w = self.WORLD_EVENTS.get(key, ("未知事件", 10.0, 10.0, 0.0, 1))
        ev = {"key": key, "name": name, "t": 0.0,
              "dur": random.uniform(d0, d1), "data": {}}
        self.world_event = ev
        self._bark("指挥部", self._world_event_line(key), 3.6)
        try:
            self.floating_texts.append
            from ui import FloatingText
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 96, f"【{name}】",
                color=(255, 180, 90), lifetime=2.6))
        except Exception:
            pass
        try:
            self.assets.play_sound_random(["boss_appear", "curse_cast"])
        except Exception:
            pass
        try:
            self._world_event_begin(ev)
        except Exception:
            pass
        try:
            self.replay_event("world_event", name)
        except Exception:
            pass

    def _world_event_line(self, key):
        return {
            "patrol": "铁砧公约的巡逻队进城了，他们见人就开枪。",
            "barrage": "敌炮兵开始压制射击，别停在原地！",
            "supply": "我方空投补给已投放，位置已标出。",
            "horde": "大批感染者被血腥味引来，撑住。",
            "blackout": "全城跳闸，照明全断，注意近身。",
            "fog": "浓雾压下来了，视线会变差。",
            "bloodmoon": "血月升起来了，它们比平时更凶。",
            "jam": "通讯被干扰，装备冷却受影响。",
            "snipernest": "对面架起了狙击位，别暴露在开阔地。",
            "armored": "对面装甲侦察队压进来了，找掩体！",
            "sandstorm": "沙尘暴来了，弹道会飘。",
        }.get(key, "战场态势变化。")

    def _world_event_begin(self, ev):
        key = ev["key"]
        if key == "patrol":
            self.soldier_event_timer = float(ev.get("dur", 30.0)) + 4.0
            n = 3 + (1 if diff_level(getattr(self, "config", None)) >= 2 else 0)
            self._spawn_soldier_squad(n, roles=["ENEMY_SOLDIER", "ENEMY_SOLDIER",
                                                "ENEMY_SPECIAL", "ENEMY_HEAVY"][:n])
        elif key == "snipernest":
            self.soldier_event_timer = float(ev.get("dur", 26.0)) + 4.0
            self._spawn_soldier_squad(2, roles=["ENEMY_SNIPER", "ENEMY_SNIPER"], announce=False)
            self._bark("敌台", "猎手就位，等他们露头。", 2.6)
        elif key == "armored":
            # 装甲侦察：重机枪手 + 工兵 + 特种兵的混编小队，军官随队
            self.soldier_event_timer = float(ev.get("dur", 28.0)) + 4.0
            self._spawn_soldier_squad(
                5, roles=["ENEMY_HEAVY", "ENEMY_SOLDIER", "ENEMY_SAPPER",
                          "ENEMY_SPECIAL", "ENEMY_OFFICER"], announce=False)
            self._bark("指挥部", "对面是装甲侦察队，带工兵——小心雷区与重机枪。", 3.4)
        elif key == "supply":
            self._world_event_supply_drop(ev, 3)
        elif key == "barrage":
            ev["data"]["next"] = 0.6
        elif key == "blackout":
            self.ev_vision_mult = 0.62
        elif key == "fog":
            self.ev_vision_mult = 0.7
        elif key == "sandstorm":
            self.ev_vision_mult = 0.78
            self.ev_accuracy_mult = 0.72
        elif key == "bloodmoon":
            self.ev_enemy_speed_mult *= 1.18
            self.ev_enemy_damage_mult *= 1.20
            for _e in list(getattr(self, "enemies", []) or []):
                self._world_event_apply_enemy(_e)
        elif key == "horde":
            self.ev_spawn_mult = 2.4
        elif key == "jam":
            self.ev_cd_freeze = 6.0

    def _world_event_tick(self, ev, dt):
        key = ev["key"]
        if key == "barrage":
            ev["data"]["next"] = float(ev["data"].get("next", 0.6)) - float(dt)
            if ev["data"]["next"] <= 0:
                ev["data"]["next"] = random.uniform(0.85, 1.7)
                self._world_event_barrage_shell()
        elif key == "supply":
            ev["data"]["next"] = float(ev["data"].get("next", 4.0)) - float(dt)
            if ev["data"]["next"] <= 0 and int(ev["data"].get("drops", 0)) < 3:
                ev["data"]["next"] = 4.0
                self._world_event_supply_drop(ev, 1)
        elif key == "horde":
            ev["data"]["next"] = float(ev["data"].get("next", 1.2)) - float(dt)
            if ev["data"]["next"] <= 0:
                ev["data"]["next"] = random.uniform(1.0, 1.8)
                try:
                    self._world_event_spawn_zombies(3)
                except Exception:
                    pass
        elif key == "jam":
            self.ev_cd_freeze = max(0.0, float(getattr(self, "ev_cd_freeze", 0.0)) - float(dt))

    def _world_event_end(self, ev):
        key = ev["key"]
        # v2.17.0：带兵事件结束 → 正规军事件窗口立即关闭
        if key in ("patrol", "snipernest", "armored"):
            self.soldier_event_timer = 0.0
        if key in ("blackout", "fog", "sandstorm"):
            self.ev_vision_mult = 1.0
            self.ev_accuracy_mult = 1.0
        elif key == "bloodmoon":
            self.ev_enemy_speed_mult = 1.0
            self.ev_enemy_damage_mult = 1.0
            for _e in list(getattr(self, "enemies", []) or []):
                self._world_event_restore_enemy(_e)
        elif key == "horde":
            self.ev_spawn_mult = 1.0
        elif key == "jam":
            self.ev_cd_freeze = 0.0
        self._bark("指挥部", self._world_event_end_line(key), 2.6)

    def _world_event_end_line(self, key):
        return {
            "patrol": "巡逻队清掉了，继续推进。",
            "barrage": "炮击停了，赶紧换位置。",
            "supply": "空投窗口关闭。",
            "horde": "尸潮退了。",
            "blackout": "供电恢复。",
            "fog": "雾散了。",
            "bloodmoon": "血月落下去了。",
            "jam": "通讯恢复。",
            "snipernest": "狙击位安静了。",
            "sandstorm": "沙尘过了。",
            "armored": "装甲侦察队撤了。",
        }.get(key, "战况恢复。")

    # ---- 炮击 ----
    def _world_event_barrage_shell(self):
        ang = random.uniform(0, math.pi * 2)
        dist = random.uniform(60, 460)
        px = float(getattr(self.player, "x", 0.0)) + math.cos(ang) * dist
        py = float(getattr(self.player, "y", 0.0)) + math.sin(ang) * dist
        dmg = 12 + 4 * diff_level(getattr(self, "config", None))   # v2.16.2：敌炮击削弱
        try:
            # v2.22.10：旧字典缺 tx/ty/dur/arc，而 _update_artillery 已改为
            # 二次贝塞尔飞行，每帧读 sh["dur"] 抛 KeyError 被外层吞掉，弹体
            # 永远停在落点、不爆炸不消失（表现为"炮弹悬浮在空中"）。
            if not getattr(self, "artillery_shells", None):
                self.artillery_shells = []
            _sx, _sy = px - 420.0, py - 260.0
            self.artillery_shells.append({
                "x": _sx, "y": _sy, "sx": _sx, "sy": _sy,
                "tx": px, "ty": py,
                "t": 0.0, "dur": 1.15, "arc": 240.0,
                "heavy": False, "done": False,
                "radius": 104.0, "damage": dmg,
                "owner": None, "team": -1,
                "enemy_fired": True,
            })
        except Exception:
            pass
        try:
            self.camera.shake(4, 0.25)
        except Exception:
            pass

    # ---- 补给空投 ----
    def _world_event_supply_drop(self, ev, n=1):
        """在玩家周围落下补给箱（复用世界道具系统，拾取逻辑不变）"""
        from world import SpecialItem
        from config import ItemType
        _rich = [ItemType.GOLDEN_CHEST, ItemType.TREASURE_CHEST, ItemType.WEAPON_BOX,
                 ItemType.ARMOR_4, ItemType.ARMOR_5, ItemType.ARMOR_UPGRADE,
                 ItemType.HEALTH_PACK, ItemType.AMMO_BOX, ItemType.SKILL_SLOT, ItemType.RUNE]
        for _ in range(int(n)):
            ang = random.uniform(0, math.pi * 2)
            dist = random.uniform(150, 300)
            x = float(getattr(self.player, "x", 0.0)) + math.cos(ang) * dist
            y = float(getattr(self.player, "y", 0.0)) + math.sin(ang) * dist
            try:
                x, y = self.world.clamp_position(x, y, 18)
            except Exception:
                pass
            try:
                pick = random.choices(_rich, weights=[4, 8, 12, 10, 10, 6, 16, 16, 10, 6])[0]
                self.world.items.append(SpecialItem(x, y, pick))
            except Exception:
                continue
            try:
                from ui import FloatingText
                self.floating_texts.append(FloatingText(
                    x, y - 34, "补给空投", color=(140, 220, 255), lifetime=2.6))
            except Exception:
                pass
            try:
                self.particles.spawn_explosion(x, y, (140, 200, 255), 14)
            except Exception:
                pass
        ev["data"]["drops"] = int(ev["data"].get("drops", 0)) + int(n)

    # ---- 普通僵尸小爆发 ----
    def _world_event_spawn_zombies(self, n=3):
        from entities_pkg.enemy import Enemy
        pool = [EnemyType.ZOMBIE_NORMAL, EnemyType.ZOMBIE_FAST, EnemyType.ZOMBIE_CRAWLER,
                EnemyType.ZOMBIE_SPITTER, EnemyType.ZOMBIE_BERSERKER]
        for _ in range(int(n)):
            ang = random.uniform(0, math.pi * 2)
            dist = random.uniform(380, 620)
            sc = None
            try:
                sc = self._random_spawn_center()
            except Exception:
                sc = getattr(self, "player", None)
            if sc is None:
                continue
            # v2.19.3：事件刷怪同样走地形/毒圈校验
            try:
                x, y = self.spawn_ring_point(float(sc.x), float(sc.y), dist, dist + 60,
                                             size=26.0, min_gap=280.0, tries=1)
            except Exception:
                x = float(sc.x) + math.cos(ang) * dist
                y = float(sc.y) + math.sin(ang) * dist
                try:
                    x, y = self.world.clamp_position(x, y, 20)
                except Exception:
                    pass
            try:
                e = Enemy(x, y, random.choice(pool), 1, self.config.difficulty)
                if getattr(self, "ai_controller", None) is not None:
                    e.ai_rl = self.ai_controller
                self.enemies.append(e)
            except Exception:
                continue


    # ---- 血月：对敌人做临时增益（可安全还原） ----
    def _world_event_apply_enemy(self, enemy):
        if not enemy or not getattr(enemy, "alive", True):
            return
        if getattr(enemy, "_ev_buffed", False):
            return
        enemy._ev_buffed = True
        enemy._ev_orig_speed = float(getattr(enemy, "speed", 2.0) or 2.0)
        enemy._ev_orig_damage = float(getattr(enemy, "damage", 10) or 10)
        enemy.speed = enemy._ev_orig_speed * 1.18
        enemy.damage = enemy._ev_orig_damage * 1.20

    def _world_event_restore_enemy(self, enemy):
        if not enemy or not getattr(enemy, "_ev_buffed", False):
            return
        enemy.speed = float(getattr(enemy, "_ev_orig_speed", getattr(enemy, "speed", 2.0)))
        enemy.damage = float(getattr(enemy, "_ev_orig_damage", getattr(enemy, "damage", 10)))
        enemy._ev_buffed = False

    # ---- 供 HUD / 其它系统读取 ----
    def world_event_banner(self):
        ev = getattr(self, "world_event", None)
        if not ev:
            return None
        left = max(0.0, float(ev.get("dur", 0.0)) - float(ev.get("t", 0.0)))
        return {"name": ev.get("name", ""), "left": left}

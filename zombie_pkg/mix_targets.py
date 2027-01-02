# -*- coding: utf-8 -*-
"""统一「有伤害技能」的目标结算（v2.9.12）

修复「诸多有伤害技能对敌人玩家无效」：此前每个技能都只遍历
`self.enemies`，PvP 里敌方玩家完全不吃技能伤害。

本模块提供单一入口 `apply_area_damage()`，同时结算
**僵尸 / Boss / 敌方玩家**，并统一处理：
- 抗性系统（走各自 take_damage）
- 状态施加（流血/燃烧/冰冻/中毒，走结构化 EntityStatus）
- 伤害数字 / 击杀回调 / 眩晕
- 扇形方向过滤、距离衰减

技能函数只需调一次，不再各写各的敌人循环。
"""
import math

try:
    from config import SOURCE_RESIST_SCALE
except Exception:
    SOURCE_RESIST_SCALE = {"skill": 0.45, "default": 1.0}


class TargetMixin:
    def pvp_targets(self, owner=None):
        """PvP 下可被 owner 伤害的玩家；合作模式返回空列表"""
        try:
            if not getattr(self.config, "pvp_enabled", False):
                return []
            owner = owner or getattr(self, "player", None)
            if owner is None:
                return []
            out = []
            for p in self._enemy_players_of(owner):
                if p is None or p is owner:
                    continue
                if not getattr(p, "alive", True) or getattr(p, "downed", False):
                    continue
                out.append(p)
            return out
        except Exception:
            return []

    def _in_arc(self, x, y, tx, ty, angle, half_arc):
        if angle is None or half_arc is None:
            return True
        try:
            a = math.degrees(math.atan2(ty - y, tx - x))
            return abs((a - angle + 180.0) % 360.0 - 180.0) <= float(half_arc)
        except Exception:
            return True

    def apply_area_damage(self, x, y, radius, damage, dtype="magic", owner=None,
                          angle=None, half_arc=None, scale_by_dist=False,
                          include_enemies=True, players_only=False,
                          status_kind=None, status_duration=None,
                          freeze=0.0, stun=0.0, damage_numbers=True,
                          cover_scale=None, cover_from=None,
                          include_owner=False, owner_damage=None,
                          player_scale=1.0, skip_players=False,
                          include_support=True, support_scale=1.0,
                          shockwave=None):
        """圆形/扇形范围内统一结算。返回命中目标数。"""
        try:
            radius = float(radius)
            base = float(damage)
        except (TypeError, ValueError):
            return 0
        if radius <= 0:
            return 0
        base = max(0.0, base)   # 允许 0 伤害的纯控制技能（仍施加状态）
        owner = owner or getattr(self, "player", None)
        hits = 0
        try:
            from ui_pkg.fx import DamageNumber
        except Exception:
            try:
                from ui import DamageNumber
            except Exception:
                DamageNumber = None

        targets = []
        if include_enemies and not players_only:
            targets.extend(list(getattr(self, "enemies", []) or []))
        if not skip_players:
            _pv = self.pvp_targets(owner)
            targets.extend(_pv)
        # v2.9.46：爆炸类技能必须**同时**伤害施法者自己。
        # 旧版 pvp_targets(owner) 天然排除 owner → P1 站在自己导弹落点上毫发无损，
        # 而 P2 却被同一发导弹炸死（用户报的"炸不死自己/炸得死自己"就是这个）。
        if include_owner and owner is not None and owner not in targets:
            targets.append(owner)

        for t in targets:
            try:
                if t is None or not getattr(t, "alive", True):
                    continue
                if getattr(t, "downed", False):
                    continue
                dx = float(t.x) - float(x)
                dy = float(t.y) - float(y)
                dist = math.hypot(dx, dy)
                if dist > radius + float(getattr(t, "size", 16) or 16):
                    continue
                if not self._in_arc(x, y, t.x, t.y, angle, half_arc):
                    continue
                # v2.9.32：掩体抵挡爆炸 —— 被墙体/车辆挡住的目标只吃基础伤害的一部分
                _cover_mul = 1.0
                if cover_scale is not None and cover_from is not None:
                    try:
                        _w = getattr(self, "world", None)
                        if _w is not None and not _w.has_line_of_sight(
                                cover_from[0], cover_from[1], t.x, t.y):
                            _cover_mul = float(cover_scale)
                    except Exception:
                        _cover_mul = 1.0
                _base = base
                if owner_damage is not None and t is owner:
                    # 施法者自伤可以用独立基础值（手雷对敌压到 55%，
                    # 但炸自己必须是"真会炸死"的满额）
                    _base = float(owner_damage)
                dmg = (_base * (1.0 - min(0.9, dist / radius)) if scale_by_dist else _base) * _cover_mul
                is_player = hasattr(t, "take_damage") and hasattr(t, "skill_tree")
                _is_owner = (t is owner)
                if dmg > 0 and is_player:
                    if _is_owner:
                        # v2.10.7：爆炸不认人 —— 施法者自己吃**接近满额**的伤害。
                        # 旧版把自己也塞进 PvP 公式（_pvp_dmg_to_player + resist 0.45），
                        # 一颗 300 的手雷炸到自己只剩十几点，永远炸不死自己。
                        # 现在自伤走独立通道：0.85 倍、不吃 PvP 倍率、不吃技能抗性，
                        # 护甲/减伤照常生效 —— 站在自己导弹落点上真的会被炸死。
                        dmg *= 0.85
                        _ret = t.take_damage(dmg, damage_type=dtype, from_front=False,
                                             attack_x=float(x), attack_y=float(y),
                                             bypass_dodge=True, source="self", attacker=owner,
                                             resist_scale=1.0)
                    else:
                        # v2.19.4：个别技能对玩家另有折扣（游隼蜂群连爆会把玩家清空）
                        try:
                            dmg *= float(player_scale)
                        except Exception:
                            pass
                        # v2.9.23：技能 AOE 对玩家走独立倍率 + 独立抗性系数
                        try:
                            dmg = self._pvp_dmg_to_player(dmg, None, kind="skill")
                        except Exception:
                            dmg *= 0.75
                        # 玩家：带攻击来源坐标 + 不可闪避
                        _ret = t.take_damage(dmg, damage_type=dtype, from_front=False,
                                             attack_x=float(x), attack_y=float(y),
                                             bypass_dodge=True, source="player", attacker=None,
                                             resist_scale=SOURCE_RESIST_SCALE.get("skill", 0.45))
                    # v2.9.32：数字改用真实扣血值（护甲/抗性之后）
                    try:
                        if isinstance(_ret, (int, float)):
                            dmg = float(_ret)
                    except Exception:
                        pass
                elif dmg > 0:
                    t.take_damage(dmg, damage_type=dtype)
                # 结构化状态（两者都挂了 EntityStatus）
                st = getattr(t, "status", None)
                if st is not None and status_kind:
                    st.apply(status_kind, duration=status_duration)
                if freeze > 0:
                    if is_player:
                        if st is not None:
                            st.apply("freeze", duration=freeze)
                        try:
                            from buff import BuffType
                            t.buff_manager.add_buff(BuffType.FREEZE, duration=freeze)
                        except Exception:
                            pass
                    else:
                        t.frozen_timer = max(getattr(t, "frozen_timer", 0.0), freeze)
                if stun > 0:
                    try:
                        from buff import BuffType
                        if hasattr(t, "buff_manager"):
                            t.buff_manager.add_buff(BuffType.STUN, duration=stun)
                    except Exception:
                        pass
                if dmg > 0 and damage_numbers and DamageNumber is not None:
                    try:
                        self.damage_numbers.append(DamageNumber(t.x, t.y, int(dmg)))
                    except Exception:
                        pass
                if not is_player and not getattr(t, "alive", True):
                    try:
                        self._on_enemy_death(t)
                    except Exception:
                        pass
                hits += 1
            except Exception:
                continue
        # v2.19.4：机动支援士兵是 dict 单位（self.support_units），旧版完全不在
        # targets 里 —— 所以手雷/空袭/巡航弹/蜂群对他们一点效果都没有。
        if include_support and not players_only:
            try:
                hits += int(self._support_area_hit(
                    x, y, radius, base, owner=owner, angle=angle, half_arc=half_arc,
                    scale_by_dist=scale_by_dist, status_kind=status_kind,
                    status_duration=status_duration, freeze=freeze, stun=stun,
                    damage_numbers=damage_numbers, scale=float(support_scale or 1.0),
                    include_owner=include_owner))
            except Exception:
                pass
        # v2.22.9：所有爆炸类 AoE 额外放出一道伤害型冲击波（波前扫过的实体只受一次固定伤害）。
        # shockwave=None 时按 dtype 自动开启；纯控制/元素技能（ice/magic 等）不放波。
        if shockwave is True or (shockwave is None and str(dtype) == "explosion"):
            try:
                self._spawn_damage_shockwave(
                    x, y, radius, base, owner=owner, include_owner=bool(include_owner))
            except Exception:
                pass
        return hits

    def _damage_parked_vehicles_near(self, x, y, radius, damage, owner=None,
                                     enemy_world=False, damage_type="explosion"):
        """爆炸物波及「停放中的中立载具」（v3.0.0）。

        背景：v2.22.10 司机下车后载具留在 parked_vehicles，但此前没有任何伤害
        入口遍历它——敌方炮击 / 导弹落在车上完全不掉耐久，_update_parked_vehicles
        里的“损毁移除”成为死代码。

        归属规则（避免玩家用自己的爆炸误炸刚停下的车）：
        - enemy_world=True：敌方世界事件炮击（无主），可摧毁任意停放车；
        - 玩家 / PvP owner：只伤「敌对阵营玩家」停放的车；自己 / 同队的车跳过；
          缺少 parked_by 归属信息的旧车保守跳过。
        返回命中的载具数。
        """
        try:
            lst = getattr(self, "parked_vehicles", None)
            if not isinstance(lst, list) or not lst:
                return 0
            radius = float(radius or 0.0)
            damage = float(damage or 0.0)
            if radius <= 0 or damage <= 0:
                return 0
            _my_team = None
            if owner is not None and hasattr(owner, "team_id"):
                _my_team = int(getattr(owner, "team_id", 0) or 0)
            try:
                from ui_pkg.fx import DamageNumber
            except Exception:
                DamageNumber = None
            hits = 0
            for veh in list(lst):
                try:
                    if veh is None or not getattr(veh, "alive", False):
                        continue
                    vx = float(getattr(veh, "x", x))
                    vy = float(getattr(veh, "y", y))
                    d = math.hypot(vx - float(x), vy - float(y))
                    vr = float(getattr(veh, "collision_radius",
                                       getattr(veh, "size", 24)) or 24)
                    if d > radius + vr:
                        continue
                    if not enemy_world:
                        parked_by = getattr(veh, "parked_by", None)
                        if owner is None or parked_by is None:
                            # 无法确认是敌方载具：保守不炸，避免误伤自己的停车
                            continue
                        if _my_team is not None and int(
                                getattr(parked_by, "team_id", 0) or 0) == _my_team:
                            continue  # 自己 / 同队停放的车，不被己方爆炸波及
                    fall = max(0.35, 1.0 - d / max(1.0, radius))
                    applied = veh.take_damage(damage * fall, damage_type=damage_type)
                    hits += 1
                    if DamageNumber is not None:
                        try:
                            self.damage_numbers.append(
                                DamageNumber(vx, vy, int(applied or damage * fall),
                                             damage_type=damage_type))
                        except Exception:
                            pass
                    if not getattr(veh, "alive", False):
                        try:
                            self.particles.spawn_explosion(vx, vy, (255, 120, 40), 42)
                            self.camera.shake(10, 0.4)
                        except Exception:
                            pass
                        try:
                            from ui import FloatingText
                            self.floating_texts.append(FloatingText(
                                vx, vy - 50, "载具被摧毁!", color=(255, 90, 70),
                                lifetime=1.8))
                        except Exception:
                            pass
                except Exception:
                    continue
            return hits
        except Exception:
            return 0

    def _support_area_hit(self, x, y, radius, base, owner=None, angle=None,
                          half_arc=None, scale_by_dist=False, status_kind=None,
                          status_duration=None, freeze=0.0, stun=0.0,
                          damage_numbers=True, scale=1.0, include_owner=False):
        """v2.19.4 爆炸/范围技能对「机动支援士兵」结算。

        口径：敌对阵营一律吃满伤害与状态；自己阵营只在 include_owner
        （自伤类手段，比如自己的地雷）时才吃，且按 0.85 折算 —— 与
        玩家自己的自伤通道保持一致。
        """
        _us = getattr(self, "support_units", None)
        if not isinstance(_us, list) or not _us:
            return 0
        hits = 0
        _oteam = int(getattr(owner, "team_id", 0) or 0)
        _now = float(getattr(self, "play_time", 0.0) or 0.0)
        for u in list(_us):
            try:
                if not isinstance(u, dict) or not u.get("alive", True):
                    continue
                if u.get("role") == "carrier":
                    continue
                _d = math.hypot(float(u.get("x", 0.0)) - float(x), float(u.get("y", 0.0)) - float(y))
                if _d > float(radius) + float(u.get("size", 16) or 16):
                    continue
                if not self._in_arc(x, y, float(u.get("x", 0.0)), float(u.get("y", 0.0)),
                                    angle, half_arc):
                    continue
                _same = int(u.get("team", 0) or 0) == _oteam
                if _same and not include_owner:
                    continue
                _dmg = float(base) * float(scale)
                if scale_by_dist:
                    _dmg *= (1.0 - min(0.9, _d / max(1.0, float(radius))))
                if _same:
                    _dmg *= 0.85
                # v2.22.9：重装持盾兵等带 armor 减伤（0~0.8）
                _armor = max(0.0, min(0.8, float(u.get("armor", 0.0) or 0.0)))
                if _armor > 0.0:
                    _dmg *= (1.0 - _armor)
                u["hp"] = float(u.get("hp", 0.0)) - _dmg
                u["hurt_fx"] = 1.0
                u["last_hit_t"] = _now
                if status_kind:
                    self._support_apply_status(u, status_kind, status_duration)
                if freeze > 0:
                    u["freeze_t"] = max(float(u.get("freeze_t", 0.0) or 0.0), float(freeze))
                if stun > 0:
                    u["stun_t"] = max(float(u.get("stun_t", 0.0) or 0.0), float(stun))
                if damage_numbers and _dmg > 0:
                    try:
                        from ui_pkg.fx import DamageNumber
                        self.damage_numbers.append(
                            DamageNumber(u.get("x", x), u.get("y", y), int(_dmg),
                                         damage_type="explosion"))
                    except Exception:
                        pass
                if u["hp"] <= 0:
                    u["alive"] = False
                    try:
                        self.particles.spawn_explosion(u.get("x", x), u.get("y", y),
                                                      (170, 90, 70), 14)
                    except Exception:
                        pass
                hits += 1
            except Exception:
                continue
        return hits

    def _support_apply_status(self, u, kind, duration):
        """给支援士兵挂结构化状态（燃烧 / 减速 / 眩晕 / 冻结）。"""
        _dur = max(0.1, float(duration or 1.0))
        if kind in ("burn", "fire"):
            u["burn_t"] = max(float(u.get("burn_t", 0.0) or 0.0), _dur)
            u["burn_dps"] = max(float(u.get("burn_dps", 0.0) or 0.0), 12.0)
        elif kind == "slow":
            u["slow_t"] = max(float(u.get("slow_t", 0.0) or 0.0), _dur)
        elif kind in ("stun", "emp"):
            u["stun_t"] = max(float(u.get("stun_t", 0.0) or 0.0), _dur)
        elif kind in ("freeze", "frozen"):
            u["freeze_t"] = max(float(u.get("freeze_t", 0.0) or 0.0), _dur)

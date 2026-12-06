# -*- coding: utf-8 -*-
"""v2.10.6 新技能运行时：能量镜面护盾 + 涅槃残响

为什么单独一个模块：
  * 镜面反伤必须**在真实扣血之后**、用真实伤害值结算（护甲/减伤/格挡之后），
    所以 Player.take_damage 只负责把事件挂到 `player.mirror_pending`；
    真正的"打回攻击者"需要世界上下文（敌人死亡结算、飘字、粒子、PvP 伤害规则），
    统一在这里的每帧 `_update_mirror` 消费。
  * 涅槃残响的 30 秒计时、崩解阶段也按帧推进，放在一起避免技能逻辑散落。

坐标/单位约定：
  * 反射角度统一使用**度**（与 player.facing_angle / incoming_angle 一致）；
  * 生成轨道炮反射弹时再转弧度。
"""
import math

from config import SkillType, GameState
from ui_pkg.fx import FloatingText

MIRROR_RAIL_SPEED = 26.0        # 反射轨道炮的弹速（约等于原轨道炮）
MIRROR_RAIL_RANGE = 1200.0
MIRROR_RAIL_PIERCE = 4
MIRROR_COLOR = (150, 230, 255)


class MirrorMixin:
    """Game mixin：新技能的状态推进与反伤结算。"""

    # ==================== 主动技能：能量镜面护盾 ====================
    def _skill_energy_mirror(self):
        """释放能量镜面护盾（等级来自技能树）。"""
        try:
            pl = self.player
            sk = pl.skill_tree.get_skill(SkillType.ENERGY_MIRROR)
            if sk is None or sk.current_level <= 0:
                return False
            if getattr(pl, "mirror_active", False):
                # 已经开着：不叠盾，提示剩余时间（不进入冷却）
                self.floating_texts.append(FloatingText(
                    pl.x, pl.y - 52, "镜面已在展开（%.0f 点）" % float(pl.mirror_hp),
                    color=MIRROR_COLOR, lifetime=1.2))
                return False
            pl.start_mirror_shield(sk.current_level)
            _name = sk.name
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 56,
                "%s 展开（护盾 %.0f · 返还 %d%%）" % (
                    _name, float(pl.mirror_max_hp), int(pl.mirror_reflect * 100)),
                color=MIRROR_COLOR, lifetime=1.8))
            self.assets.play_sound_random(["shield_block", "ui_click"])
            try:
                self.particles.spawn_explosion(pl.x, pl.y, MIRROR_COLOR, 18)
            except Exception:
                pass
            return True
        except Exception:
            return False

    # ==================== 每帧：护盾计时 / 反伤 / 涅槃 ====================
    def _update_mirror(self, dt):
        try:
            _players = self._all_players()
        except Exception:
            _players = [getattr(self, "player", None)]
        for pl in _players:
            if pl is None:
                continue
            try:
                self._update_mirror_for(pl, dt)
            except Exception:
                try:
                    self.logger.log_exception(__import__("sys").exc_info()[1])
                except Exception:
                    pass
            try:
                self._update_nirvana_for(pl, dt)
            except Exception:
                pass

    def _update_mirror_for(self, pl, dt):
        # 0) 轨道炮光束已中断：把这一段攒下的伤害结算成一发反射弹
        #    （旧版逐帧反射 = 每帧一颗不可见的迷你弹，"完全反射不了"就是这个原因）
        try:
            if float(getattr(pl, "mirror_rail_acc", 0.0) or 0.0) > 0.0:
                pl.mirror_rail_idle -= dt
                if pl.mirror_rail_idle <= 0.0:
                    pl._mirror_flush_rail()
        except Exception:
            pass
        # 1) 护盾计时/破碎
        if getattr(pl, "mirror_active", False):
            pl.mirror_timer = max(0.0, float(pl.mirror_timer) - dt)
            if pl.mirror_timer <= 0 or pl.mirror_hp <= 0:
                # 区分「时间到自然消散」和「被打碎」：旧写法先弹"消散"、
                # 0.35s 后再弹"破碎"，两句文案互相打架。
                _broken = pl.mirror_hp <= 0
                pl.stop_mirror_shield(broken=_broken)
                if not _broken:
                    self.floating_texts.append(FloatingText(
                        pl.x, pl.y - 52, "镜面消散",
                        color=(150, 190, 220), lifetime=1.0))
        # 被击碎时的短暂闪白：计时器归零的那一帧弹一次「破碎」（浮点比较用 <=，别用 ==）
        if getattr(pl, "mirror_break_flash", 0.0) > 0:
            _was = float(pl.mirror_break_flash)
            pl.mirror_break_flash = max(0.0, _was - dt)
            if _was > 0 and pl.mirror_break_flash <= 0.0:
                self.floating_texts.append(FloatingText(
                    pl.x, pl.y - 52, "镜面破碎！",
                    color=(255, 160, 200), lifetime=1.0))
        # 2) 消费反伤事件
        _pending = getattr(pl, "mirror_pending", None)
        if not _pending:
            return
        evs = list(_pending)
        _pending.clear()
        for ev in evs:
            try:
                self._mirror_resolve(pl, ev)
            except Exception:
                pass

    def _mirror_resolve(self, pl, ev):
        amount = float(ev.get("amount", 0) or 0)
        attacker = ev.get("attacker")
        if amount <= 0:
            return
        if attacker is None:
            # 旧调用点没带 attacker：用命中点的攻击源坐标反查最近的敌人/玩家
            attacker = self._mirror_find_attacker(ev.get("ox"), ev.get("oy"))
        if attacker is None:
            return
        # 轨道炮：只打真实弹道，不再额外结算一次即时伤害 ——
        # 旧写法「即时 100% + 弹道 100%」等于双倍伤害，而且无视了弹道飞行/命中判定。
        if ev.get("kind") == "rail":
            self._mirror_spawn_rail(pl, ev)
            return
        if self._mirror_is_enemy(attacker):
            self._mirror_hit_enemy(pl, attacker, amount)
        elif self._mirror_is_player(attacker) and attacker is not pl:
            self._mirror_hit_player(pl, attacker, amount)

    def _mirror_find_attacker(self, ox, oy):
        """没有显式 attacker 时，按攻击源坐标找最近的敌人，其次最近的其它玩家。"""
        try:
            if ox is None or oy is None:
                return None
            _best, _bd = None, 1e9
            for _e in getattr(self, "enemies", []) or []:
                if _e is None or not getattr(_e, "alive", True):
                    continue
                _d = math.hypot(float(getattr(_e, "x", 0)) - float(ox),
                                float(getattr(_e, "y", 0)) - float(oy))
                if _d < _bd:
                    _best, _bd = _e, _d
            if _best is not None and _bd <= 120:
                return _best
            # 其次找最近的「敌对玩家」：PvP 里没显式传 attacker 的 AOE 也能反回去。
            # 只认不同阵营，避免把伤害反弹给同屏队友。
            for _p in self._all_players():
                if _p is None or _p is getattr(self, "player", None):
                    continue
                if int(getattr(_p, "team_id", 0) or 0) == int(getattr(self.player, "team_id", 0) or 0):
                    continue
                _d = math.hypot(float(getattr(_p, "x", 0)) - float(ox),
                                float(getattr(_p, "y", 0)) - float(oy))
                if _d < _bd:
                    _best, _bd = _p, _d
            return _best if _best is not None and _bd <= 120 else None
        except Exception:
            return None

    def _mirror_is_enemy(self, obj):
        try:
            return hasattr(obj, "enemy_type") or (hasattr(obj, "hp") and hasattr(obj, "take_damage")
                                                   and obj in self.enemies)
        except Exception:
            return False

    def _mirror_is_player(self, obj):
        try:
            return obj in self._all_players()
        except Exception:
            return False

    def _mirror_hit_enemy(self, pl, enemy, amount):
        try:
            if not getattr(enemy, "alive", True):
                return
            enemy._last_hit_team = getattr(pl, "team_id", 0)
            enemy._last_hit_player = pl
            dealt = enemy.take_damage(amount, damage_type="mirror")
            self.damage_numbers.append(self._mirror_dmg_number(
                enemy.x, enemy.y, dealt if isinstance(dealt, (int, float)) else amount))
            try:
                self.particles.spawn(enemy.x, enemy.y, MIRROR_COLOR, 6, size_range=(2, 4),
                                     velocity_range=(-40, 40), lifetime_range=(0.2, 0.4))
            except Exception:
                pass
            if not getattr(enemy, "alive", True):
                try:
                    self._on_enemy_death(enemy)
                except Exception:
                    pass
        except Exception:
            pass

    def _mirror_hit_player(self, pl, other, amount):
        try:
            if not getattr(other, "alive", True) or getattr(other, "downed", False):
                return
            dealt = other.take_damage(amount, damage_type="mirror", source="player",
                                      attack_x=pl.x, attack_y=pl.y, bypass_dodge=True)
            self.damage_numbers.append(self._mirror_dmg_number(other.x, other.y, amount))
            try:
                self.floating_texts.append(FloatingText(
                    pl.x, pl.y - 60, "镜面反射!", color=MIRROR_COLOR, lifetime=1.0))
            except Exception:
                pass
            return dealt
        except Exception:
            return None

    def _mirror_dmg_number(self, x, y, amount):
        from ui_pkg.fx import DamageNumber
        try:
            return DamageNumber(x, y, int(max(1, amount)), color=MIRROR_COLOR)
        except Exception:
            return DamageNumber(x, y, int(max(1, amount)))

    def _mirror_spawn_rail(self, pl, ev):
        """沿入射角反射一发真实轨道炮弹（原路打回去）。"""
        try:
            from weapons import Projectile
            _ang = math.radians(float(ev.get("angle", 0) or 0))
            _dmg = float(ev.get("amount", 0) or 0)
            if _dmg <= 0:
                return
            _spd = MIRROR_RAIL_SPEED
            _p = Projectile(pl.x, pl.y,
                            math.cos(_ang) * _spd, math.sin(_ang) * _spd,
                            _dmg, MIRROR_RAIL_RANGE, MIRROR_COLOR, 6,
                            pierce=MIRROR_RAIL_PIERCE, is_rail=True)
            _p.owner = pl
            _p.damage_vs_player = _dmg
            _p.tracer = True
            _p.tracer_color = MIRROR_COLOR
            # v2.10.7：反射弹属于「自己」——满额伤害、按玩家武器结算，
            # 且打到人身上不再二次生成反射（否则两面镜子可以无限对射）。
            _p.from_mirror = True
            _p.from_mirror_owner = pl
            _p.is_reflected_rail = True
            self.projectiles.append(_p)
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 64, "轨道炮·原路反射！", color=MIRROR_COLOR, lifetime=1.4))
            try:
                self.camera.shake(4, 0.18)
            except Exception:
                pass
        except Exception:
            pass

    # ==================== 涅槃残响 ====================
    def _update_nirvana_for(self, pl, dt):
        # 触发瞬间的表现（Player 在伤害结算里触发，这里补画面/音效）
        if getattr(pl, "nirvana_just_activated", False):
            pl.nirvana_just_activated = False
            try:
                self.floating_texts.append(FloatingText(
                    pl.x, pl.y - 70, "涅槃残响 · 强行复活！", color=(255, 226, 140), lifetime=2.6))
            except Exception:
                pass
            try:
                self.particles.spawn_explosion(pl.x, pl.y, (255, 226, 140), 40)
                self.camera.shake(8, 0.35)
                self.assets.play_sound_random(["level_up", "purify"])
            except Exception:
                pass
        # 30 秒神性
        if getattr(pl, "second_wind_timer", 0.0) > 0:
            pl.second_wind_timer = max(0.0, float(pl.second_wind_timer) - dt)
            if pl.second_wind_timer <= 0.0:
                pl.second_wind_fade = pl.NIRVANA_FADE_TIME
                pl.second_wind_collapse_from = max(1.0, float(pl.hp))
                try:
                    pl.buff_manager.clear_positive_buffs()
                except Exception:
                    pass
                try:
                    self.floating_texts.append(FloatingText(
                        pl.x, pl.y - 64, "神性消退 · 生命崩解", color=(240, 130, 130), lifetime=1.6))
                except Exception:
                    pass
        # 崩解：1.4 秒内血条快速降到 1，所有加成消失
        if getattr(pl, "second_wind_fade", 0.0) > 0:
            pl.second_wind_fade = max(0.0, float(pl.second_wind_fade) - dt)
            _from = float(getattr(pl, "second_wind_collapse_from", max(1.0, float(pl.max_hp))))
            _t = 1.0 - (pl.second_wind_fade / max(0.01, pl.NIRVANA_FADE_TIME))
            pl.hp = max(1.0, _from * (1.0 - _t) + 1.0 * _t)
            if pl.second_wind_fade <= 0.0:
                pl.hp = 1.0
                pl.alive = True

    # ==================== 伪神处决接口 ====================
    def mirror_try_block_execution(self, player):
        """满级镜界：格挡一次伪神处决。返回 True=已挡下。"""
        try:
            if player is None or not hasattr(player, "mirror_blocks_execution"):
                return False
            if not player.mirror_blocks_execution():
                return False
            player.execution_locked = False
            self.floating_texts.append(FloatingText(
                player.x, player.y - 66, "镜界·逆神之镜：处决已被反射", color=MIRROR_COLOR, lifetime=2.2))
            try:
                self.particles.spawn_explosion(player.x, player.y, MIRROR_COLOR, 26)
            except Exception:
                pass
            return True
        except Exception:
            return False

    def nirvana_blocks_execution(self, player):
        """涅槃神性期间免疫处决。返回 True=免疫（处决取消）。"""
        try:
            if player is None:
                return False
            if float(getattr(player, "second_wind_timer", 0.0) or 0.0) > 0:
                self.floating_texts.append(FloatingText(
                    player.x, player.y - 66, "涅槃残响：处决免疫", color=(255, 226, 140), lifetime=2.0))
                return True
        except Exception:
            pass
        return False

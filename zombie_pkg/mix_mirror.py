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
        # v2.10.9：反射光线拖尾计时（纯表现层，独立于伤害结算）
        try:
            for _r in list(getattr(self, "mirror_rays", []) or []):
                _r["t"] = float(_r.get("t", 0.0)) + float(dt)
            self.mirror_rays = [r for r in (getattr(self, "mirror_rays", []) or [])
                                if float(r.get("t", 0.0)) < float(r.get("dur", 0.2))]
        except Exception:
            pass
        try:
            _players = self._all_players()
        except Exception:
            _players = [getattr(self, "player", None)]
        try:
            for _rg in list(getattr(self, "nirvana_rings", []) or []):
                _rg["t"] = float(_rg.get("t", 0.0)) + float(dt)
            self.nirvana_rings = [r for r in (getattr(self, "nirvana_rings", []) or [])
                                  if float(r.get("t", 0.0)) < float(r.get("dur", 0.6))]
        except Exception:
            pass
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

    def _mirror_intercept_projectile(self, proj):
        """v2.15.3：镜面护盾改为**实体盾面**拦截。

        用户的验收标准：不是"子弹（能量系）命中玩家之后才算反弹"，
        而是"只要碰到能量盾就立刻反弹"，观感才对。

        处理流程：
          1. 命中判定用「盾面圆 + 弹丸半径」，并且只处理正在接近的弹；
          2. 沿盾面法线做镜面反射 v' = v - 2(v·n)n，把弹推到盾外；
          3. 扣镜盾自身耐久；耐久归零 → 盾碎；
          4. 反射弹改归属为持盾者（伤害按镜面返还比例），从敌方弹列表
             搬到玩家弹列表，于是能正常打回去。

        返回 True = 这发弹已被镜盾处理（调用方不要再让它走原逻辑）。
        """
        try:
            if proj is None or not getattr(proj, "alive", True):
                return False
            _owner = getattr(proj, "owner", None)
            _vx = float(getattr(proj, "vx", 0.0) or 0.0)
            _vy = float(getattr(proj, "vy", 0.0) or 0.0)
            if abs(_vx) < 1e-6 and abs(_vy) < 1e-6:
                return False
            for pl in self._all_players():
                if pl is None or not getattr(pl, "mirror_active", False):
                    continue
                if float(getattr(pl, "mirror_hp", 0.0) or 0.0) <= 0:
                    continue
                if _owner is pl:
                    continue
                if _owner is not None and \
                        int(getattr(_owner, "team_id", 0) or 0) == int(getattr(pl, "team_id", 0) or 0):
                    continue
                try:
                    _r = float(pl.mirror_radius()) + float(getattr(proj, "size", 4) or 4) * 0.5
                except Exception:
                    _r = 46.0
                # v2.18.0：改为**扫掠判定**（上一帧位置 → 本帧位置 的线段与盾圆求交）。
                # 旧版只看"本帧位置是否落在盾内"，近光速弹丸（弑星者等）一帧就能跨过
                # 整个盾面，于是玩家看到的是"穿透之后在第二个弧上才被弹回来"。
                _x0 = float(getattr(proj, "prev_x", getattr(proj, "x", 0.0)))
                _y0 = float(getattr(proj, "prev_y", getattr(proj, "y", 0.0)))
                _x1 = float(getattr(proj, "x", 0.0))
                _y1 = float(getattr(proj, "y", 0.0))
                _fx, _fy = _x0 - float(pl.x), _y0 - float(pl.y)
                _segx, _segy = _x1 - _x0, _y1 - _y0
                _a = _segx * _segx + _segy * _segy
                _hitx, _hity = _x1, _y1
                _ok = False
                if _a > 1e-9:
                    _bq = 2.0 * (_fx * _segx + _fy * _segy)
                    _cq = _fx * _fx + _fy * _fy - _r * _r
                    _disc = _bq * _bq - 4.0 * _a * _cq
                    if _disc >= 0.0:
                        _sq = math.sqrt(_disc)
                        _t0 = (-_bq - _sq) / (2.0 * _a)
                        _t1 = (-_bq + _sq) / (2.0 * _a)
                        if _t0 >= 0.0 and _t0 <= 1.0:
                            _hitx, _hity = _x0 + _segx * _t0, _y0 + _segy * _t0
                            _ok = True
                        elif _cq < 0.0 and _t1 >= 0.0 and _t1 <= 1.0:
                            # 起点已经在盾内（上一帧就贴着盾）→ 用当前点，法线照样从盾心算
                            _ok = True
                else:
                    if _fx * _fx + _fy * _fy <= _r * _r:
                        _ok = True
                if not _ok:
                    continue
                _dx = _hitx - float(pl.x)
                _dy = _hity - float(pl.y)
                _d = math.hypot(_dx, _dy)
                if _d < 1e-4:
                    continue
                # 只弹"正在进来"的弹（离开中的不处理，避免反射弹被自己再弹一次）
                if _vx * (-_dx) + _vy * (-_dy) <= 0.0:
                    continue
                _nx, _ny = _dx / _d, _dy / _d
                _vn = _vx * _nx + _vy * _ny
                _rx = _vx - 2.0 * _vn * _nx
                _ry = _vy - 2.0 * _vn * _ny
                _dmg = float(getattr(proj, "damage", 0.0) or 0.0)
                # 扣盾耐久（盾自己的生命值）
                try:
                    pl.mirror_hp = max(0.0, float(pl.mirror_hp) - _dmg)
                except Exception:
                    pass
                # 反射：位置推到盾外，方向镜像，归属改为持盾者
                _back = max(1.0, _dmg * float(getattr(pl, "mirror_reflect", 0.2) or 0.2))
                proj.x = float(pl.x) + _nx * (_r + 3.0)
                proj.y = float(pl.y) + _ny * (_r + 3.0)
                try:
                    proj.prev_x, proj.prev_y = proj.x, proj.y
                except Exception:
                    pass
                proj.vx, proj.vy = _rx, _ry
                proj.damage = _back
                try:
                    proj.damage_vs_player = _back
                except Exception:
                    pass
                proj.owner = pl
                proj.traveled = 0.0
                try:
                    proj.hits = []
                except Exception:
                    pass
                try:
                    proj.from_mirror = True
                    proj.from_mirror_owner = pl
                except Exception:
                    pass
                # 视觉：镜面折线 + 火花
                try:
                    _hx, _hy = float(proj.x), float(proj.y)
                    self.mirror_rays.append({
                        "x1": _hx - _rx * 24.0, "y1": _hy - _ry * 24.0,
                        "x2": _hx, "y2": _hy,
                        "hx": _hx, "hy": _hy,
                        "dx": _rx / (math.hypot(_rx, _ry) or 1.0),
                        "dy": _ry / (math.hypot(_rx, _ry) or 1.0),
                        "ex": _hx + _rx * 22.0, "ey": _hy + _ry * 22.0,
                        "t": 0.0, "dur": 0.28,
                    })
                    if len(self.mirror_rays) > 12:
                        del self.mirror_rays[:-12]
                except Exception:
                    pass
                try:
                    self.particles.spawn_explosion(proj.x, proj.y, MIRROR_COLOR, 8)
                except Exception:
                    pass
                try:
                    self.floating_texts.append(FloatingText(
                        pl.x, pl.y - 58, "镜面弹反!", color=MIRROR_COLOR, lifetime=0.8))
                except Exception:
                    pass
                # 盾碎
                try:
                    if float(pl.mirror_hp) <= 0.0:
                        pl.stop_mirror_shield(broken=True)
                        self.floating_texts.append(FloatingText(
                            pl.x, pl.y - 52, "镜面破碎！", color=(255, 160, 200), lifetime=1.0))
                except Exception:
                    pass
                # 归属已变：从敌方弹列表搬到玩家弹列表
                try:
                    if proj in getattr(self, "enemy_projectiles", []):
                        self.enemy_projectiles.remove(proj)
                        self.projectiles.append(proj)
                except Exception:
                    pass
                return True
        except Exception:
            return False
        return False

    def _mirror_dmg_number(self, x, y, amount):
        from ui_pkg.fx import DamageNumber
        try:
            return DamageNumber(x, y, int(max(1, amount)), color=MIRROR_COLOR)
        except Exception:
            return DamageNumber(x, y, int(max(1, amount)))

    def _mirror_spawn_rail(self, pl, ev):
        """v2.10.9 几何反射：沿入射弹道与护盾圆的交点，按法线做镜面反弹。

        用户的验收标准：
          1. 反射是一束**光线**，方向由「入射方向 + 护盾圆法线」决定，
             不是简单地把角度取反；
          2. 这束反射光**只**结算发射源（打到别人不掉血，不会误伤队友/路人）；
          3. 轨道炮（以及所有能量系武器/技能）的伤害会正常打进护盾值。
        """
        try:
            from weapons import Projectile
            _dmg = float(ev.get("amount", 0) or 0)
            if _dmg <= 0:
                return
            _cx, _cy = float(pl.x), float(pl.y)
            _r = float(ev.get("radius", 0) or 0) or float(
                pl.mirror_radius() if hasattr(pl, "mirror_radius") else 46.0)
            _sx, _sy = ev.get("ox"), ev.get("oy")
            if _sx is None or _sy is None:
                _ra = math.radians(float(ev.get("angle", 0) or 0))
                _sx = _cx + math.cos(_ra) * _r * 4.0
                _sy = _cy + math.sin(_ra) * _r * 4.0
            _sx, _sy = float(_sx), float(_sy)
            # 入射方向 d：攻击源 → 盾心
            _dx, _dy = _cx - _sx, _cy - _sy
            _dl = math.hypot(_dx, _dy)
            if _dl < 1e-3:
                _ra = math.radians(float(ev.get("angle", 0) or 0))
                _dx, _dy = -math.cos(_ra), -math.sin(_ra)
            else:
                _dx, _dy = _dx / _dl, _dy / _dl
            # 与护盾圆求交（取离攻击源最近的交点）
            _fx, _fy = _sx - _cx, _sy - _cy
            _b = _fx * _dx + _fy * _dy
            _c = _fx * _fx + _fy * _fy - _r * _r
            _disc = _b * _b - _c
            if _disc >= 0.0:
                _t = -_b - math.sqrt(_disc)
            else:
                _t = -_b          # 擦边/源点在盾内：退化为垂足
            if _t < 0.0:
                _t = 0.0
            _hx, _hy = _sx + _dx * _t, _sy + _dy * _t
            # 法线 n（盾心 → 交点）
            _nx, _ny = _hx - _cx, _hy - _cy
            _nl = math.hypot(_nx, _ny)
            if _nl < 1e-3:
                _nx, _ny = -_dx, -_dy
            else:
                _nx, _ny = _nx / _nl, _ny / _nl
            # 镜面反射 r = d - 2(d·n)n
            _dot = _dx * _nx + _dy * _ny
            _rx, _ry = _dx - 2.0 * _dot * _nx, _dy - 2.0 * _dot * _ny
            _rl = math.hypot(_rx, _ry)
            if _rl < 1e-3:
                _rx, _ry = -_dx, -_dy
            else:
                _rx, _ry = _rx / _rl, _ry / _rl
            _spd = MIRROR_RAIL_SPEED
            _p = Projectile(_hx, _hy,
                            _rx * _spd, _ry * _spd,
                            _dmg, MIRROR_RAIL_RANGE, MIRROR_COLOR, 6,
                            pierce=1, is_rail=True)
            _p.owner = pl
            _p.damage_vs_player = _dmg
            _p.tracer = True
            _p.tracer_color = MIRROR_COLOR
            # 反射光同样属于能量弹道：不被掩体吃掉，否则在废墟图里“看不见反射”
            _p.ignore_cover = True
            _p.is_plasma = True
            # v2.10.9：反射光只认发射源 —— 命中判定里 single_target 之外的对象全部跳过
            _p.from_mirror = True
            _p.from_mirror_owner = pl
            _p.is_reflected_rail = True
            _p.single_target = ev.get("attacker")
            _p.energy_reflect = True
            self.projectiles.append(_p)
            # 反射光线的世界层拖尾（画面上要看到「弹进去、折出来」两段）
            try:
                self.mirror_rays.append({
                    "x1": _sx, "y1": _sy, "x2": _hx, "y2": _hy,
                    "hx": _hx, "hy": _hy, "dx": _rx, "dy": _ry,
                    # v2.11.0：反射段严格沿 r = d - 2(d·n)n 画出去（不是强行连回
                    # 发射源）。垂直入射时它自然原路返回；斜入射时能明显看到
                    # 光线在盾面"折了一下"，而不是穿盾直飞。
                    "ex": _hx + _rx * min(2200.0, max(420.0, _dl)),
                    "ey": _hy + _ry * min(2200.0, max(420.0, _dl)),
                    "t": 0.0, "dur": 0.70,
                })
                if len(self.mirror_rays) > 12:
                    del self.mirror_rays[:-12]
            except Exception:
                pass
            try:
                self.particles.spawn_explosion(_hx, _hy, MIRROR_COLOR, 10)
            except Exception:
                pass
            self.floating_texts.append(FloatingText(
                _hx, _hy - 26, "镜面反射！", color=MIRROR_COLOR, lifetime=1.2))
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
            # v2.10.9：神性窗口缩短到 10s，但复活瞬间清算一圈普通僵尸（Boss 除外）
            self._nirvana_judgement(pl)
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
                # v2.10.9：崩解结束只保证「还有一口气」，不能把已判死/已阵亡的
                # 玩家强行拉回 alive —— 旧版会在 PvP 结算后把尸体复活，
                # 表现为"涅槃触发后状态错误/结算被顶掉"。
                if not getattr(pl, "permanently_dead", False) and not getattr(pl, "downed", False):
                    pl.alive = True

    # ==================== v2.10.9 涅槃·范围清算 ====================
    def _nirvana_judgement(self, pl):
        """涅槃触发瞬间：把身边一定范围内的普通僵尸全部处决（Boss 除外）。"""
        try:
            _r = float(getattr(pl, "NIRVANA_EXEC_RADIUS", 460.0) or 460.0)
            _killed = 0
            for _e in list(getattr(self, "enemies", []) or []):
                if _e is None or not getattr(_e, "alive", False):
                    continue
                # Boss / 精英首领不吃这次清算（用户明确要求除 Boss 外）
                if bool(getattr(_e, "is_boss", False)):
                    continue
                try:
                    _d = math.hypot(float(getattr(_e, "x", 0)) - float(pl.x),
                                    float(getattr(_e, "y", 0)) - float(pl.y))
                except Exception:
                    continue
                if _d > _r + float(getattr(_e, "size", 16) or 16):
                    continue
                try:
                    _amt = float(getattr(_e, "hp", 1.0) or 1.0) + 9999.0
                    _e._last_hit_team = getattr(pl, "team_id", 0)
                    _e._last_hit_player = pl
                    _e.take_damage(_amt, damage_type="judgement")
                    self.damage_numbers.append(self._mirror_dmg_number(
                        _e.x, _e.y, max(1, int(_amt - 9999.0))))
                    self.particles.spawn_explosion(_e.x, _e.y, (255, 226, 140), 12)
                    if not getattr(_e, "alive", True):
                        try:
                            self._on_enemy_death(_e)
                        except Exception:
                            pass
                    _killed += 1
                except Exception:
                    continue
            try:
                self.nirvana_rings.append({"x": pl.x, "y": pl.y, "t": 0.0,
                                           "dur": 0.70, "r1": _r})
                if len(self.nirvana_rings) > 6:
                    del self.nirvana_rings[:-6]
            except Exception:
                pass
            try:
                self.particles.spawn_explosion(pl.x, pl.y, (255, 240, 180), 26)
            except Exception:
                pass
            if _killed > 0:
                try:
                    self.floating_texts.append(FloatingText(
                        pl.x, pl.y - 96, "涅槃·清算 %d" % _killed,
                        color=(255, 236, 170), lifetime=2.0))
                except Exception:
                    pass
            return _killed
        except Exception:
            return 0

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

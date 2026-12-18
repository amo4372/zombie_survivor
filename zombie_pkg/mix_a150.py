"""A-150「猎钩」的战斗表现与结算（v2.16.2）

决策在 entities_pkg/a150.py，这里负责：
* 钩爪飞行/拉人（可见钩索 + 被拽回去的体验）
* 贴脸连招（三段斩 + 收招横扫，有 0.16s 间隔，能被打断靠位移躲）
* 点射（实体子弹，走 enemy_projectiles 同一套链路）
* 处决震地（红圈预警 → 高伤 + 击退）
* 世界层绘制（钩索、斩击弧、预警圈都对摄像机/缩放对齐）

状态统一放在 self.a150_state：
    {"hooks": [...], "events": [...], "slashes": [...]}
"""
import math
import random

HOOK_COLOR = (208, 214, 222)
EDGE_COLOR = (255, 96, 84)
A150_ACCENT = (110, 226, 240)


def _state(game):
    st = getattr(game, "a150_state", None)
    if not isinstance(st, dict):
        st = {"hooks": [], "events": [], "slashes": []}
        game.a150_state = st
    for k in ("hooks", "events", "slashes"):
        if not isinstance(st.get(k), list):
            st[k] = []
    return st


class A150Mixin:

    # ==================== 招式入口 ====================
    def _handle_a150_action(self, result, enemy):
        st = _state(self)
        if result == "a150_combo":
            self._a150_combo(enemy)
            return True
        if result == "a150_grapple":
            self._a150_grapple(enemy)
            return True
        if result == "a150_shot":
            self._a150_shot(enemy)
            return True
        if result == "a150_execution":
            self._a150_execution(enemy)
            return True
        return False

    # ---- 贴脸连招 ----
    def _a150_combo(self, enemy):
        st = _state(self)
        _tgt = self._a150_pick_target(enemy)
        if _tgt is None:
            return
        _ang = math.atan2(_tgt.y - enemy.y, _tgt.x - enemy.x)
        _dmg = float(getattr(enemy, "damage", 46) or 46)
        for _i, (_delay, _mult, _arc, _reach) in enumerate((
                (0.10, 0.55, 1.6, 132.0),
                (0.26, 0.60, 1.6, 138.0),
                (0.44, 1.20, 2.5, 178.0))):
            st["events"].append({
                "kind": "combo_hit", "t": float(_delay), "owner": enemy,
                "x": float(enemy.x), "y": float(enemy.y),
                "angle": _ang, "arc": _arc, "reach": _reach,
                "damage": _dmg * _mult, "last": _i == 2,
                "follow": True,
            })
        st["slashes"].append({"x": float(enemy.x), "y": float(enemy.y),
                              "angle": _ang, "reach": 150.0, "arc": 2.5,
                              "t": 0.0, "dur": 0.42, "color": A150_ACCENT})
        try:
            self.assets.play_sound("melee_swing")
        except Exception:
            pass

    # ---- 钩爪牵引 ----
    def _a150_grapple(self, enemy):
        st = _state(self)
        _tgt = self._a150_pick_target(enemy)
        if _tgt is None:
            return
        _ang = math.atan2(_tgt.y - enemy.y, _tgt.x - enemy.x)
        st["hooks"].append({
            "owner": enemy, "x": float(enemy.x), "y": float(enemy.y),
            "vx": math.cos(_ang) * 150.0, "vy": math.sin(_ang) * 150.0,
            "angle": _ang, "life": 1.2, "state": "fly",
            "target": _tgt, "damage": float(getattr(enemy, "damage", 46) or 46) * 0.45,
            "range": 0.0,
        })
        try:
            self.assets.play_sound_random(["hook_throw", "chain", "melee_swing"])
        except Exception:
            pass

    # ---- 点射 ----
    def _a150_shot(self, enemy):
        from weapons import Projectile
        _tgt = self._a150_pick_target(enemy)
        if _tgt is None:
            return
        _base = math.atan2(_tgt.y - enemy.y, _tgt.x - enemy.x)
        _dmg = max(4, int(float(getattr(enemy, "damage", 46) or 46) * 0.34))
        _n = 5
        for _i in range(_n):
            _ang = _base + random.uniform(-0.085, 0.085)
            _p = Projectile(enemy.x + math.cos(_base) * (float(enemy.size) + 6),
                            enemy.y + math.sin(_base) * (float(enemy.size) + 6),
                            math.cos(_ang) * 10.5, math.sin(_ang) * 10.5,
                            _dmg, 700, A150_ACCENT, 4)
            _p.is_enemy_bullet = True
            _p.owner = None
            self.enemy_projectiles.append(_p)
        try:
            from ui import SlashArc
            self.slash_arcs.append(SlashArc(enemy.x, enemy.y, _base, 700,
                                            A150_ACCENT, lifetime=0.10, kind="tracer"))
        except Exception:
            pass
        try:
            self.assets.play_sound_random(["shoot_rifle", "shoot_pistol"])
        except Exception:
            pass

    # ---- 处决震地 ----
    def _a150_execution(self, enemy):
        st = _state(self)
        _tgt = self._a150_pick_target(enemy)
        if _tgt is None:
            return
        st["events"].append({
            "kind": "slam", "t": 0.0, "warn": 0.62, "owner": enemy,
            "x": float(_tgt.x), "y": float(_tgt.y),
            "radius": 205.0, "damage": float(getattr(enemy, "damage", 46) or 46) * 2.3,
        })
        try:
            self._bark("A-150", "别跑。")
        except Exception:
            pass

    # ==================== 每帧推进 ====================
    def _update_a150(self, dt):
        st = getattr(self, "a150_state", None)
        if not isinstance(st, dict):
            return
        dt = float(dt)

        # ---- 钩爪 ----
        for h in list(st["hooks"]):
            _own = h.get("owner")
            if _own is None or not getattr(_own, "alive", True):
                st["hooks"].remove(h)
                continue
            if h["state"] == "fly":
                h["x"] += h["vx"] * dt * 60
                h["y"] += h["vy"] * dt * 60
                h["life"] -= dt
                h["range"] += math.hypot(h["vx"], h["vy"]) * dt * 60
                _tgt = h.get("target")
                _hit = False
                if _tgt is not None and getattr(_tgt, "alive", True) and not getattr(_tgt, "downed", False):
                    if math.hypot(_tgt.x - h["x"], _tgt.y - h["y"]) <= 26.0:
                        _hit = True
                if _hit:
                    h["state"] = "pull"
                    h["pull_t"] = 0.26
                    try:
                        _tgt.take_damage(int(h["damage"]), damage_type="melee",
                                         attack_x=_own.x, attack_y=_own.y, source="boss")
                    except Exception:
                        pass
                    try:
                        _bm = getattr(_tgt, "buff_manager", None)
                        if _bm is not None:
                            from buff import BuffType as _BT
                            _bm.add_buff(_BT.STUN, duration=1.5)
                        else:
                            from combat_pkg import attach_status
                            _s = attach_status(_tgt)
                            if _s is not None:
                                _s.apply("stun", duration=1.5)
                    except Exception:
                        pass
                elif h["life"] <= 0 or h["range"] > 800:
                    st["hooks"].remove(h)
            elif h["state"] == "pull":
                _tgt = h.get("target")
                # v2.16.2：牵引手感与玩家「钩爪」技能完全一致（gear.use_grapple 的 pulling 段）
                #   速度 55px/帧、距离 >200 时 ×1.5、拉到 90px 停下、最短拉 0.2s
                h["pull_t"] = float(h.get("pull_t", 0.2)) + dt
                h["x"], h["y"] = float(_own.x), float(_own.y)
                if _tgt is not None and getattr(_tgt, "alive", True):
                    _dx, _dy = _own.x - _tgt.x, _own.y - _tgt.y
                    _d = math.hypot(_dx, _dy)
                    _spd = 55.0 * dt * 60
                    if _d > 200:
                        _spd *= 1.5
                    if _d > 90 or h["pull_t"] < 0.2:
                        if _d > 0.5:
                            _tgt.x += (_dx / _d) * _spd
                            _tgt.y += (_dy / _d) * _spd
                        try:
                            _tgt.grappled = True
                        except Exception:
                            pass
                    else:
                        h["pull_t"] = -1.0
                if h["pull_t"] < 0:
                    st["hooks"].remove(h)
                    try:
                        if hasattr(_tgt, "knockdown"):
                            _tgt.knockdown(1.0)
                    except Exception:
                        pass
                    st["events"].append({
                        "kind": "hook_follow", "t": 0.05, "owner": _own,
                        "x": float(_own.x), "y": float(_own.y),
                        "damage": float(getattr(_own, "damage", 46) or 46) * 0.55,
                        "reach": 165.0,
                    })
                    self._a150_combo(_own)
                    try:
                        self.camera.shake(8, 0.3)
                    except Exception:
                        pass
            if h.get("state") == "fly":
                # 钩索会被打掉吗？不 —— 但撞墙就断
                try:
                    if self.world is not None and self.world.check_collision(h["x"], h["y"], 6):
                        st["hooks"].remove(h)
                except Exception:
                    pass

        # ---- 延迟事件 ----
        for ev in list(st["events"]):
            _own = ev.get("owner")
            if _own is None or not getattr(_own, "alive", True):
                st["events"].remove(ev)
                continue
            if ev.get("follow") and ev["kind"] == "combo_hit":
                _tgt = self._a150_pick_target(_own)
                if _tgt is not None:
                    ev["x"], ev["y"] = float(_own.x), float(_own.y)
                    ev["angle"] = math.atan2(_tgt.y - _own.y, _tgt.x - _own.x)
            _t = float(ev.get("t", 0.0)) - dt
            ev["t"] = _t
            if _t > 0:
                continue
            if ev["kind"] == "combo_hit":
                self._a150_arc_hit(ev)
                st["events"].remove(ev)
            elif ev["kind"] == "hook_follow":
                self._a150_arc_hit({"x": ev["x"], "y": ev["y"], "angle": 0.0,
                                    "arc": 6.3, "reach": ev["reach"],
                                    "damage": ev["damage"], "owner": _own, "last": True})
                st["events"].remove(ev)
            elif ev["kind"] == "slam":
                _warn = float(ev.get("warn", 0.62))
                if _warn > 0:
                    ev["warn"] = _warn - dt
                    continue
                self._a150_slam(ev)
                st["events"].remove(ev)

        # ---- 斩击余影 ----
        for s in list(st["slashes"]):
            s["t"] = float(s.get("t", 0.0)) + dt
            if s["t"] >= float(s.get("dur", 0.4)):
                st["slashes"].remove(s)

    def _a150_slam(self, ev):
        _x, _y, _r = float(ev["x"]), float(ev["y"]), float(ev.get("radius", 205.0))
        _dmg = float(ev.get("damage", 100))
        _own = ev.get("owner")
        try:
            self.camera.shake(16, 0.5)
            if getattr(self, "camera2", None):
                self.camera2.shake(16, 0.5)
            self.particles.spawn_explosion(_x, _y, (255, 150, 120), 40)
            self.assets.play_sound("explosion")
        except Exception:
            pass
        for p in list(self._alive_players()):
            _d = math.hypot(p.x - _x, p.y - _y)
            if _d > _r:
                continue
            _scale = 1.0 - 0.35 * (_d / max(1.0, _r))
            try:
                p.take_damage(int(_dmg * _scale), damage_type="explosion",
                              attack_x=_x, attack_y=_y, source="boss")
                if _d > 1:
                    p.x += (p.x - _x) / _d * 46
                    p.y += (p.y - _y) / _d * 46
            except Exception:
                pass
        _ = _own

    def _a150_arc_hit(self, ev):
        _x, _y = float(ev["x"]), float(ev["y"])
        _ang = float(ev.get("angle", 0.0))
        _arc = float(ev.get("arc", 1.6))
        _reach = float(ev.get("reach", 120.0))
        _dmg = float(ev.get("damage", 30))
        _own = ev.get("owner")
        _hit = 0
        for p in list(self._alive_players()):
            _dx, _dy = p.x - _x, p.y - _y
            _d = math.hypot(_dx, _dy)
            if _d > _reach + 22:
                continue
            _pa = math.atan2(_dy, _dx)
            _diff = abs(((_pa - _ang + math.pi) % (math.pi * 2)) - math.pi)
            if _diff > _arc / 2:
                continue
            try:
                p.take_damage(int(_dmg), damage_type="melee", attack_x=_x, attack_y=_y, source="boss")
                if ev.get("last") and _d > 1:
                    p.x += _dx / _d * 40
                    p.y += _dy / _d * 40
                _hit += 1
            except Exception:
                pass
        if _hit and ev.get("last"):
            try:
                self.assets.play_sound_random(["hit_flesh", "melee_hit"])
            except Exception:
                pass

    def _a150_pick_target(self, enemy):
        _best = None
        _bd = 1e9
        for p in self._alive_players():
            _d = math.hypot(p.x - enemy.x, p.y - enemy.y)
            if _d < _bd:
                _bd = _d
                _best = p
        return _best

    # ==================== 世界层绘制 ====================
    def draw_a150(self, screen, camera_x, camera_y, scale, viewport_x=0):
        import pygame
        st = getattr(self, "a150_state", None)
        if not isinstance(st, dict):
            return
        _off = int(viewport_x or 0)

        def _sx(wx):
            return int((float(wx) - camera_x) * scale) + _off

        def _sy(wy):
            return int((float(wy) - camera_y) * scale)

        # 预警圈（处决）
        for ev in st["events"]:
            if ev.get("kind") != "slam" or float(ev.get("warn", 0)) <= 0:
                continue
            _r = float(ev.get("radius", 205.0)) * scale
            _cx, _cy = _sx(ev["x"]), _sy(ev["y"])
            _k = 1.0 - max(0.0, min(1.0, float(ev["warn"]) / 0.62))
            try:
                _surf = pygame.Surface((int(_r * 2), int(_r * 2)), pygame.SRCALPHA)
                pygame.draw.circle(_surf, (255, 70, 60, 46), (int(_r), int(_r)), int(_r))
                pygame.draw.circle(_surf, (255, 110, 90, 150), (int(_r), int(_r)), int(_r), max(2, int(3 * scale)))
                pygame.draw.circle(_surf, (255, 240, 230, 110), (int(_r), int(_r)),
                                   max(2, int(_r * _k)), max(2, int(2 * scale)))
                screen.blit(_surf, (_cx - int(_r), _cy - int(_r)))
            except Exception:
                pass

        # 斩击弧
        for s in st["slashes"]:
            _k = max(0.0, 1.0 - float(s.get("t", 0.0)) / max(0.01, float(s.get("dur", 0.4))))
            _cx, _cy = _sx(s["x"]), _sy(s["y"])
            _r = float(s.get("reach", 150.0)) * scale
            _a0 = float(s.get("angle", 0.0)) - float(s.get("arc", 2.4)) / 2
            _a1 = _a0 + float(s.get("arc", 2.4))
            try:
                _pts = [(_cx, _cy)]
                _n = 10
                for _i in range(_n + 1):
                    _a = _a0 + (_a1 - _a0) * _i / _n
                    _pts.append((_cx + math.cos(_a) * _r, _cy + math.sin(_a) * _r))
                _col = tuple(int(c * 0.35 + 160 * _k) for c in s.get("color", (110, 226, 240)))
                pygame.draw.polygon(screen, _col, _pts, max(1, int(2 * scale)))
            except Exception:
                pass

        # 钩索 + 钩头
        for h in st["hooks"]:
            _own = h.get("owner")
            if _own is None:
                continue
            _ax, _ay = _sx(_own.x), _sy(_own.y)
            _bx, _by = _sx(h["x"]), _sy(h["y"])
            _taut = h.get("state") == "pull"
            try:
                pygame.draw.line(screen, (70, 76, 84), (_ax, _ay), (_bx, _by), max(2, int(4 * scale)))
                pygame.draw.line(screen, HOOK_COLOR, (_ax, _ay), (_bx, _by), max(1, int(2 * scale)))
                _hs = max(4, int((9 if _taut else 7) * scale))
                _ang = float(h.get("angle", 0.0))
                _p1 = (_bx + math.cos(_ang) * _hs, _by + math.sin(_ang) * _hs)
                _p2 = (_bx + math.cos(_ang + 2.4) * _hs * 0.8, _by + math.sin(_ang + 2.4) * _hs * 0.8)
                _p3 = (_bx + math.cos(_ang - 2.4) * _hs * 0.8, _by + math.sin(_ang - 2.4) * _hs * 0.8)
                pygame.draw.polygon(screen, HOOK_COLOR, [_p1, _p2, _p3])
                pygame.draw.circle(screen, EDGE_COLOR, (_bx, _by), max(2, int(3 * scale)), max(1, int(1 * scale)))
            except Exception:
                pass

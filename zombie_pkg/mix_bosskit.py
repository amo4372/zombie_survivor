# -*- coding: utf-8 -*-
"""v2.16.0 Boss 新增技能（BossKitMixin）

三套"延迟生效"的战场危险物，配合 Boss 的 Utility 决策使用：

* ring_shock  环形冲击：1.5s 预警后三圈外扩冲击波，必须跑出圈或贴脸卡内圈。
* spike_field 地刺阵：在每名玩家脚下与附近落点，1.6s 预警后刺出，逼走位。
* seeker      追踪弹幕：慢速追踪弹，能绕柱、能拐弯，靠冲刺/绕柱甩开。

危险物统一存在 self.boss_hazards，由 _update_boss_hazards 推进、
由 draw_boss_hazards 在**世界层**绘制（受摄像机/缩放影响，不会错位）。
"""

import math
import random

import pygame

from config import RED, ORANGE, PURPLE, YELLOW, WHITE, CRIMSON, GOLD


class BossKitMixin:

    def _init_boss_hazards(self):
        self.boss_hazards = []

    def _boss_hazard_list(self):
        _l = getattr(self, "boss_hazards", None)
        if _l is None:
            self.boss_hazards = []
            _l = self.boss_hazards
        return _l

    # ==================== 生成 ====================
    def boss_skill_ring_shock(self, enemy, rings=3, gap=0.32):
        """环形冲击：三圈外扩，每圈独立命中判定"""
        L = self._boss_hazard_list()
        dmg = max(8, int(getattr(enemy, "damage", 20) * 1.15))
        for i in range(int(rings)):
            L.append({
                "kind": "ring", "x": float(enemy.x), "y": float(enemy.y),
                "t": 0.0, "delay": 1.5 + i * float(gap),   # v2.20.1：0.7 → 1.5s 充能预警
                "life": 1.15, "r": 60.0 + i * 14.0, "speed": 330.0,
                "max_r": 430.0, "band": 34.0, "dmg": dmg,
                "color": ORANGE, "hit": set(),
            })
        try:
            self.camera.shake(6, 0.25)
        except Exception:
            pass

    def boss_skill_spike_field(self, enemy, points=None, count=5):
        """地刺阵：优先落在玩家脚下与移动预判点"""
        L = self._boss_hazard_list()
        dmg = max(6, int(getattr(enemy, "damage", 20) * 0.85))
        pts = list(points or [])
        if not pts:
            for p in self._alive_players():
                pts.append((p.x, p.y))
                _vx = float(getattr(p, "vx", 0.0) or 0.0)
                _vy = float(getattr(p, "vy", 0.0) or 0.0)
                pts.append((p.x + _vx * 26, p.y + _vy * 26))
        extra = max(0, int(count) - len(pts))
        for _ in range(extra):
            if pts:
                bx, by = random.choice(pts)
            else:
                bx, by = enemy.x, enemy.y
            pts.append((bx + random.uniform(-160, 160), by + random.uniform(-160, 160)))
        for (px, py) in pts[:max(1, int(count))]:
            try:
                px, py = self.world.clamp_position(px, py, 24)
            except Exception:
                pass
            L.append({
                "kind": "spike", "x": float(px), "y": float(py),
                "t": 0.0, "delay": 1.6, "life": 0.55, "r": 54.0,   # v2.20.1：1.0 → 1.6s
                "dmg": dmg, "hit": set(), "color": PURPLE,
            })

    def boss_skill_seeker_barrage(self, enemy, count=4):
        """追踪弹幕：慢速追踪，能被掩体挡住"""
        L = self._boss_hazard_list()
        dmg = max(7, int(getattr(enemy, "damage", 20) * 0.7))
        base = random.uniform(0, math.pi * 2)
        for i in range(int(count)):
            a = base + i * (math.pi * 2 / max(1, int(count)))
            L.append({
                "kind": "seeker", "x": float(enemy.x), "y": float(enemy.y),
                "t": 0.0, "delay": 0.45 + i * 0.08, "life": 7.0,
                "vx": math.cos(a) * 150.0, "vy": math.sin(a) * 150.0,
                "speed": 205.0, "turn": 2.1, "r": 10.0, "dmg": dmg,
                "hit": set(), "color": CRIMSON,
            })

    def boss_skill_combo(self, enemy, kind):
        """统一入口：Boss 返回字符串后由这里起手"""
        try:
            if kind == "boss_ring_shock":
                self.boss_skill_ring_shock(enemy)
            elif kind == "boss_spike_field":
                self.boss_skill_spike_field(enemy)
            elif kind == "boss_seeker_barrage":
                self.boss_skill_seeker_barrage(enemy)
            else:
                return False
        except Exception:
            return False
        try:
            self._bark("指挥部", self._boss_skill_line(kind), 2.4)
        except Exception:
            pass
        return True

    def _boss_skill_line(self, kind):
        return {
            "boss_ring_shock": "它在蓄地面冲击，别站在圈里！",
            "boss_spike_field": "地面有反应，脚下全是刺，动起来！",
            "boss_seeker_barrage": "追踪弹出来了，找掩体或者冲刺甩掉！",
        }.get(kind, "小心。")

    # ==================== 推进 ====================
    def _update_boss_hazards(self, dt):
        L = getattr(self, "boss_hazards", None)
        if not L:
            return
        keep = []
        for h in L:
            h["t"] = float(h.get("t", 0.0)) + float(dt)
            if h["t"] < float(h.get("delay", 0.0)):
                keep.append(h)
                continue
            kind = h.get("kind")
            done = False
            if kind == "ring":
                h["r"] = float(h["r"]) + float(h["speed"]) * float(dt)
                self._boss_hazard_ring_hit(h)
                done = h["t"] > float(h["delay"]) + float(h["life"]) or h["r"] > float(h["max_r"])
            elif kind == "spike":
                if not h.get("spawned"):
                    h["spawned"] = True
                    self._boss_hazard_spike_hit(h)
                    try:
                        self.particles.spawn_explosion(h["x"], h["y"], PURPLE, 12)
                    except Exception:
                        pass
                done = h["t"] > float(h["delay"]) + float(h["life"])
            elif kind == "seeker":
                self._boss_hazard_seeker_step(h, dt)
                done = h["t"] > float(h["delay"]) + float(h["life"]) or h.get("dead", False)
            if not done:
                keep.append(h)
        self.boss_hazards = keep

    def _boss_hazard_ring_hit(self, h):
        r, band = float(h["r"]), float(h["band"])
        for p in self._alive_players():
            key = id(p)
            if key in h["hit"]:
                continue
            d = math.hypot(p.x - h["x"], p.y - h["y"])
            if abs(d - r) <= band:
                h["hit"].add(key)
                try:
                    p.take_damage(h["dmg"], "aoe")
                except Exception:
                    pass

    def _boss_hazard_spike_hit(self, h):
        for p in self._alive_players():
            if math.hypot(p.x - h["x"], p.y - h["y"]) <= float(h["r"]):
                try:
                    p.take_damage(h["dmg"], "aoe")
                except Exception:
                    pass
        try:
            self.camera.shake(4, 0.15)
        except Exception:
            pass

    def _boss_hazard_seeker_step(self, h, dt):
        # 找最近存活玩家 → 转向（有转角上限，冲刺可甩开）
        best = None
        best_d = 1e18
        for p in self._alive_players():
            d = (p.x - h["x"]) ** 2 + (p.y - h["y"]) ** 2
            if d < best_d:
                best_d, best = d, p
        if best is not None:
            want = math.atan2(float(best.y) - h["y"], float(best.x) - h["x"])
            cur = math.atan2(h["vy"], h["vx"])
            diff = (want - cur + math.pi) % (math.pi * 2) - math.pi
            max_turn = float(h["turn"]) * float(dt)
            if diff > max_turn:
                diff = max_turn
            elif diff < -max_turn:
                diff = -max_turn
            ang = cur + diff
            h["vx"] = math.cos(ang) * float(h["speed"])
            h["vy"] = math.sin(ang) * float(h["speed"])
        h["x"] += h["vx"] * float(dt)
        h["y"] += h["vy"] * float(dt)
        # 掩体阻挡（撞墙即失效）
        try:
            if self.world.check_collision_for_enemy(
                    pygame.Rect(int(h["x"] - 6), int(h["y"] - 6), 12, 12)):
                h["dead"] = True
                self.particles.spawn_explosion(h["x"], h["y"], CRIMSON, 14)
                return
        except Exception:
            pass
        for p in self._alive_players():
            key = id(p)
            if key in h["hit"]:
                continue
            if math.hypot(p.x - h["x"], p.y - h["y"]) <= float(h["r"]) + 15:
                h["hit"].add(key)
                try:
                    p.take_damage(h["dmg"], "magic")
                except Exception:
                    pass
                h["dead"] = True

    # ==================== v2.20.1 追踪弹可被击爆 ====================
    SEEKER_HIT_PAD = 8.0    # 命中判定在弹体半径外再放宽 8px，手感更宽容

    def _seeker_intercept_projectile(self, proj):
        """玩家子弹/弹丸打到追踪弹 → 当场打爆（用户口径：追踪弹要能被打掉）

        v2.20.2 修复：旧版只比较**当前帧坐标点**。弑星者一发 96px/帧、
        轨道炮/加特林同样远大于追踪弹半径（10），判定点直接跨过目标，
        于是"怎么打都打不爆"。现在一律用**上一帧位置 → 这一帧位置的线段**
        与追踪弹圆求交（激光/光束类用整条光束线段），高速弹也不会漏判。
        """
        L = getattr(self, "boss_hazards", None)
        if not L:
            return False
        try:
            from .sweep import segment_circle_hit
        except Exception:                                   # pragma: no cover
            from zombie_pkg.sweep import segment_circle_hit
        try:
            nx, ny = float(proj.x), float(proj.y)
        except Exception:
            return False
        # 注意：不能写成 `... or nx` —— 世界坐标 0.0 是合法值，会被 or 当成假值，
        # 于是"贴着地图左边射出的子弹"永远算不出上一帧位置（扫掠退化成点判定）。
        _pvx = getattr(proj, "prev_x", None)
        _pvy = getattr(proj, "prev_y", None)
        px = nx if _pvx is None else float(_pvx)
        py = ny if _pvy is None else float(_pvy)
        _pr = 0.0
        try:
            _pr = float(getattr(proj, "size", 0.0) or 0.0)
        except Exception:
            _pr = 0.0
        # 激光/持续光束：本体不动，判定线段是"枪口 → 光束末端"
        _beams = []
        if getattr(proj, "is_laser", False):
            try:
                _beams.append((float(proj.x), float(proj.y),
                               float(proj.laser_end_x), float(proj.laser_end_y),
                               max(6.0, float(getattr(proj, "laser_width", 6) or 6) * 0.5)))
            except Exception:
                pass
        for h in list(L):
            if h.get("kind") != "seeker" or h.get("dead"):
                continue
            try:
                _hx, _hy = float(h["x"]), float(h["y"])
                _hr = float(h.get("r", 10.0)) + _pr + float(self.SEEKER_HIT_PAD)
                _hit = segment_circle_hit(px, py, nx, ny, _hx, _hy, _hr)
                if not _hit:
                    for _bx1, _by1, _bx2, _by2, _bw in _beams:
                        if segment_circle_hit(_bx1, _by1, _bx2, _by2, _hx, _hy,
                                              _hr + _bw):
                            _hit = True
                            break
                if not _hit:
                    continue
                h["dead"] = True
                try:
                    self.particles.spawn_explosion(_hx, _hy, CRIMSON, 18)
                except Exception:
                    pass
                try:
                    from ui import FloatingText
                    self.floating_texts.append(FloatingText(
                        _hx, _hy - 20, "打爆！", color=(255, 226, 150), lifetime=1.0))
                except Exception:
                    pass
                return True
            except Exception:
                continue
        return False

    # ==================== 绘制（世界层） ====================
    def draw_boss_hazards(self, screen, cam_x, cam_y, scale, viewport_x=0):
        import pygame
        L = getattr(self, "boss_hazards", None)
        if not L:
            return
        for h in L:
            px = int((h["x"] - cam_x) * scale) + int(viewport_x)
            py = int((h["y"] - cam_y) * scale)
            kind = h.get("kind")
            if kind == "ring":
                if h["t"] < h["delay"]:
                    # 预警：淡色预告圈
                    pygame.draw.circle(screen, (255, 150, 60),
                                       (px, py), int(60 * scale), max(1, int(2 * scale)))
                else:
                    progress = min(1.0, (h["t"] - h["delay"]) / max(0.01, float(h["life"])))
                    col = (255, int(210 - 120 * progress), int(120 - 90 * progress))
                    pygame.draw.circle(screen, col, (px, py),
                                       int(float(h["r"]) * scale), max(2, int(5 * scale)))
                    pygame.draw.circle(screen, (255, 240, 200), (px, py),
                                       int(float(h["r"]) * scale), max(1, int(2 * scale)))
            elif kind == "spike":
                if h["t"] < h["delay"]:
                    pulse = 0.5 + 0.5 * abs(math.sin(h["t"] * 12))
                    pygame.draw.circle(screen, (150, 90, 200), (px, py),
                                       int(float(h["r"]) * scale), max(1, int(2 * scale)))
                    pygame.draw.circle(screen, (210, 160, 255), (px, py),
                                       max(2, int(6 * pulse * scale)))
                else:
                    s = float(h["r"]) * 0.92 * scale
                    for i in range(8):
                        a = i * math.pi * 2 / 8 + 0.15
                        tip = (px + int(math.cos(a) * s), py + int(math.sin(a) * s))
                        side = (px + int(math.cos(a + 0.16) * s * 0.42),
                                py + int(math.sin(a + 0.16) * s * 0.42))
                        side2 = (px + int(math.cos(a - 0.16) * s * 0.42),
                                 py + int(math.sin(a - 0.16) * s * 0.42))
                        pygame.draw.polygon(screen, (186, 126, 246), [tip, side, side2])
                        pygame.draw.polygon(screen, (238, 205, 255), [tip, side, side2], 1)
                    pygame.draw.circle(screen, (120, 70, 170), (px, py), max(2, int(8 * scale)))
            elif kind == "seeker":
                r = max(3, int(float(h["r"]) * scale))
                pygame.draw.circle(screen, (60, 10, 10), (px, py), r + 3)
                pygame.draw.circle(screen, CRIMSON, (px, py), r)
                pygame.draw.circle(screen, (255, 190, 190), (px, py), max(1, r - 3))
                # 尾迹
                tail = (px - int(h["vx"] * 0.06 * scale), py - int(h["vy"] * 0.06 * scale))
                pygame.draw.line(screen, (200, 60, 60), (px, py), tail, max(1, int(2 * scale)))

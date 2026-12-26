# -*- coding: utf-8 -*-
"""v2.8.2 渲染：打击反馈 / 死亡反应 / 死亡详情页 / 玩家向回放画面

设计取向（v2.8.2 修订）
----------------------
回放画面此前是"开发者调试视图"：圆点 + 网格 + 满屏数据。
现在改为**玩家向的真实战况重现**：
  - 敌人按类型着色并带幽光/体型差异，玩家带朝向与血条
  - 地面、暗角、电影黑边，观感接近实际游戏
  - 数据面板默认**隐藏**，按 D 或点「数据」按钮才显示

死亡详情从"结算页浮层"改为**独立页面**，带明确退出按钮，触控可滚动。
"""

import math

import pygame

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc




def _to_f(v, default=0.0):
    """强制转 float（任何异常回退默认值）"""
    try:
        return float(v)
    except Exception:
        return float(default)


def _to_i(v, default=0):
    """强制转 int（任何异常回退默认值）"""
    try:
        return int(v)
    except Exception:
        return int(default)


def _unpack_enemy(e):
    """敌人帧 → (id, type_idx, x, y, hp, max_hp, angle, size, flags)

    兼容 v2（9 字段）与 v1（7 字段）两种布局，全部类型安全。
    """
    try:
        _n = len(e)
        if _n >= 9:
            return (_to_i(e[0]), _to_i(e[1]), _to_f(e[2]), _to_f(e[3]), _to_f(e[4]),
                    _to_f(e[5]), _to_f(e[6]), _to_f(e[7], 12.0), _to_i(e[8]))
        if _n >= 7:
            return (_to_i(e[0]), _to_i(e[1]), _to_f(e[2]), _to_f(e[3]), _to_f(e[4]),
                    0.0, _to_f(e[5]), 12.0, _to_i(e[6]))
    except Exception:
        pass
    return (0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 12.0, 0)


def _unpack_player(p):
    """玩家帧 → (x, y, hp, max_hp, angle, flags)，兼容 v2/v1，类型安全"""
    try:
        _n = len(p)
        if _n >= 6:
            return (_to_f(p[0]), _to_f(p[1]), _to_f(p[2]), _to_f(p[3], 100.0), _to_f(p[4]), _to_i(p[5]))
        if _n >= 5:
            return (_to_f(p[0]), _to_f(p[1]), _to_f(p[2]), 100.0, _to_f(p[3]), _to_i(p[4]))
    except Exception:
        pass
    return (0.0, 0.0, 0.0, 100.0, 0.0, 0)


# 敌人类型 → (主体色, 描边色, 幽光色或None, 体型倍率)
def _enemy_style(type_name):
    _n = str(type_name or "").upper()
    if "BOSS" in _n:
        if "TITAN" in _n:
            return (150, 40, 60), (60, 12, 20), (255, 90, 70), 2.6
        if "QUEEN" in _n:
            return (140, 50, 110), (50, 15, 40), (230, 120, 240), 2.2
        if "MUTANT" in _n:
            return (120, 90, 40), (45, 35, 12), (240, 200, 80), 2.2
        if "WANG" in _n:
            return (90, 70, 130), (30, 22, 48), (170, 140, 255), 2.3
        return (170, 50, 45), (60, 15, 12), (255, 100, 70), 2.2
    if "RUNNER" in _n or "SPRINT" in _n:
        return (200, 110, 40), (70, 38, 10), None, 0.9
    if "EXPLOD" in _n:
        return (190, 80, 35), (66, 26, 10), (255, 110, 40), 1.1
    if "HEAL" in _n:
        return (60, 150, 80), (18, 55, 30), (90, 255, 140), 1.0
    if "PHANTOM" in _n:
        return (120, 80, 160), (40, 26, 58), (180, 110, 255), 1.0
    if "SHIELD" in _n:
        return (90, 110, 130), (30, 38, 46), None, 1.15
    if "CRAWL" in _n:
        return (110, 120, 60), (36, 40, 20), None, 0.85
    if "SPLIT" in _n:
        return (130, 130, 55), (44, 44, 18), None, 1.0
    if "POISON" in _n or "TOXIC" in _n:
        return (95, 140, 55), (32, 48, 18), (140, 220, 90), 1.0
    if "ELECT" in _n or "SHOCK" in _n:
        return (70, 120, 160), (22, 42, 58), (120, 220, 255), 1.0
    if "FAT" in _n or "TANK" in _n:
        return (140, 95, 70), (48, 32, 24), None, 1.5
    return (95, 105, 75), (32, 36, 26), None, 1.0


class ReplayRenderMixin:
    """打击反馈 / 死亡 / 死亡详情页 / 回放的绘制"""

    # ==================================================================
    # 命中标记（画在世界层）
    # ==================================================================
    def _draw_hit_markers(self, camera=None, viewport=None):
        """命中标记；camera/viewport 可选，用于分屏时按各自视口绘制"""
        g = self.game
        _ms = getattr(g, 'hit_markers', None)
        if not _ms:
            return
        _cam = camera if camera is not None else getattr(g, 'camera', None)
        if _cam is None:
            return
        _scale = g.scale
        _cx = getattr(_cam, 'x', 0.0)
        _cy = getattr(_cam, 'y', 0.0)
        _vw = getattr(_cam, 'width', g.scaled_width)
        _vh = getattr(_cam, 'height', g.scaled_height)
        _vpx = 0
        if viewport is not None:
            try:
                _vpx = int(viewport.x)
                _vw = int(viewport.width)
                _vh = int(viewport.height)
            except Exception:
                _vpx = 0
        for _m in _ms:
            _x, _y, _life, _maxl, _kind, _dmg = _m
            _sx = int((_x - _cx) * _scale + _vw / 2) + _vpx
            _sy = int((_y - _cy) * _scale + _vh / 2)
            if _sx < -40 or _sy < -40 or _sx > _vw + 40 or _sy > _vh + 40:
                continue
            _k = 1.0 - (_life / _maxl)     # 0→1 进度
            # v2.8.2：标记显著加大（此前太小，实战中根本注意不到）
            if _kind == "kill":
                _col = (255, 95, 70)
                _base = int(30 * _scale)
            elif _kind == "skill":
                _col = (205, 135, 255)
                _base = int(26 * _scale)
            elif _kind == "heavy":
                _col = (255, 195, 85)
                _base = int(22 * _scale)
            else:
                _col = (250, 250, 250)
                _base = int(15 * _scale)
            # 弹出动画：先大后小
            _pop = 1.0 + 0.55 * (1.0 - _k) ** 2
            _off = int(_base * _pop)
            _w = max(2, int(3 * _scale))
            for _dx, _dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                pygame.draw.line(self.screen, _col,
                                 (_sx + _dx * _off, _sy + _dy * _off),
                                 (_sx + _dx * int(_off * 0.42), _sy + _dy * int(_off * 0.42)),
                                 _w)
            # 中心点
            pygame.draw.circle(self.screen, _col, (_sx, _sy), max(1, int(2 * _scale)))
            # 击杀/技能：额外光环
            if _kind in ("kill", "skill", "heavy"):
                _gs = int(_base * 2.2 * _pop)
                _surf = pygame.Surface((_gs * 2, _gs * 2), pygame.SRCALPHA)
                _a = int(110 * (1 - _k))
                pygame.draw.circle(_surf, (*_col[:3], _a), (_gs, _gs), int(_gs * 0.75))
                self.screen.blit(_surf, (_sx - _gs, _sy - _gs))

    # ==================================================================
    # 受伤红晕 + 来袭方向
    # ==================================================================
    def _draw_damage_feedback(self):
        g = self.game
        if not hasattr(self, '_vignette_cache') or not isinstance(self._vignette_cache, _sc.CacheDict):
            self._vignette_cache = _sc.cdict("replay_vig")
        _flash = getattr(g, 'damage_flash', 0.0)
        if _flash <= 0.01:
            return
        sw, sh = g.scaled_width, g.scaled_height
        _a = int(min(140, _flash * 140))
        # v2.16.2 性能：暗角底图按尺寸缓存（原先每帧新建整屏 SRCALPHA + fill + 7 个矩形，
        # 手机上一受伤就掉帧），现在只改 set_alpha。
        _ov = self._vignette_cache.get((sw, sh, 'hurt'))
        if _ov is None:
            _ov = pygame.Surface((sw, sh), pygame.SRCALPHA)
            _ov.fill((190, 20, 20, 42))
            try:
                for _i in range(7):
                    _inset = int(min(sw, sh) * 0.055 * _i)
                    pygame.draw.rect(_ov, (190, 20, 20, 21),
                                     (_inset, _inset, sw - _inset * 2, sh - _inset * 2), 0)
            except Exception:
                pass
            self._vignette_cache[(sw, sh, 'hurt')] = _ov
        try:
            _ov.set_alpha(max(0, min(255, int(255 * min(1.0, _a / 140.0)))))
        except Exception:
            pass
        self.screen.blit(_ov, (0, 0))
        # 来袭方向箭头（加大加粗）
        _hd = getattr(g, 'hurt_dir', None)
        if _hd is not None:
            _ang, _life = _hd
            _cx, _cy = sw / 2, sh / 2
            _rad = min(sw, sh) * 0.36
            _ax = _cx + math.cos(_ang) * _rad
            _ay = _cy + math.sin(_ang) * _rad
            _sz = int(34 * g.scale)
            _col = (255, 70, 60)
            _pts = [
                (_ax + math.cos(_ang) * _sz, _ay + math.sin(_ang) * _sz),
                (_ax + math.cos(_ang + 2.45) * _sz, _ay + math.sin(_ang + 2.45) * _sz),
                (_ax + math.cos(_ang - 2.45) * _sz, _ay + math.sin(_ang - 2.45) * _sz),
            ]
            pygame.draw.polygon(self.screen, _col, _pts)
            pygame.draw.polygon(self.screen, (255, 190, 180), _pts, max(1, int(2 * g.scale)))

    # ==================================================================
    # DYING：死亡反应时间
    # ==================================================================
    def _draw_dying(self):
        g = self.game
        if not isinstance(getattr(self, '_vignette_cache', None), _sc.CacheDict):
            self._vignette_cache = _sc.cdict("replay_vig2")
        sw, sh, _s = g.scaled_width, g.scaled_height, g.scale
        _k = 1.0 - max(0.0, min(1.0, getattr(g, 'death_timer', 0.0) / 2.6))
        # v2.16.2 性能：死亡暗红遮罩 + 黑边暗角同样按尺寸缓存
        _ov = self._vignette_cache.get((sw, sh, 'death'))
        if _ov is None:
            _ov = pygame.Surface((sw, sh), pygame.SRCALPHA)
            _ov.fill((40, 0, 0, 150))
            try:
                for _i in range(8):
                    _inset = int(min(sw, sh) * 0.05 * _i)
                    pygame.draw.rect(_ov, (0, 0, 0, 16),
                                     (_inset, _inset, sw - _inset * 2, sh - _inset * 2), 0)
            except Exception:
                pass
            self._vignette_cache[(sw, sh, 'death')] = _ov
        try:
            _ov.set_alpha(max(0, min(255, int(255 * _k))))
        except Exception:
            pass
        self.screen.blit(_ov, (0, 0))
        # v2.10.9：同屏双人要写清楚是"谁"倒了（旧版永远只显示"你被击倒了"，
        # P2 阵亡时 P1 视角看起来像没播死亡过渡）。
        try:
            _dead = [g.tag_of(_p) for _p in g.registered_players()
                     if not getattr(_p, 'alive', True) and not getattr(_p, 'downed', False)]
        except Exception:
            _dead = []
        _title_txt = ("%s 阵亡" % " / ".join(_dead)) if _dead else "你被击倒了"
        _t = g.font_title.render(_title_txt, True, (255, 90, 70))
        self.screen.blit(_t, _t.get_rect(center=(sw / 2, int(sh * 0.30))))
        _killer = getattr(g, 'death_killer', None)
        if _killer:
            _src = str(_killer.get("source", "") or "未知")
            _map = {"zombie": "僵尸", "player": "敌对玩家", "boss": "Boss",
                    "dot": "持续伤害", "explosion": "爆炸"}
            _line = f"致命一击：{_map.get(_src, _src)} · {_killer.get('amount', 0):.0f} 点伤害"
            _st = g.font_large.render(_line, True, (255, 200, 160))
            self.screen.blit(_st, _st.get_rect(center=(sw / 2, int(sh * 0.30) + int(48 * _s))))
        _hint = g.font.render("轻触屏幕 / 空格 跳过", True, (190, 190, 190))
        self.screen.blit(_hint, _hint.get_rect(center=(sw / 2, int(sh * 0.82))))

    # ==================================================================
    # 死亡详情：独立页面（v2.8.2）
    # ==================================================================
    def _draw_death_detail_page(self):
        g = self.game
        sw, sh, _s = g.scaled_width, g.scaled_height, g.scale
        self.screen.fill((14, 10, 12))
        # 标题
        _t = g.font_title.render("死亡详情", True, (255, 200, 110))
        self.screen.blit(_t, _t.get_rect(center=(sw / 2, int(66 * _s))))

        _sum = g.death_detail_summary() if hasattr(g, 'death_detail_summary') else {}
        _y = int(120 * _s)
        _info = (f"总承伤 {_sum.get('total', 0):.0f}    命中 {_sum.get('hits', 0)} 次    "
                 f"最高单次 {_sum.get('max', 0):.0f}")
        _si = g.font_large.render(_info, True, (225, 225, 230))
        self.screen.blit(_si, _si.get_rect(center=(sw / 2, _y)))
        _y += int(34 * _s)
        _kk = _sum.get('killer')
        if _kk:
            _ki = g.font.render(f"致命来源：{_kk}", True, (255, 120, 100))
            self.screen.blit(_ki, _ki.get_rect(center=(sw / 2, _y)))
        _y += int(30 * _s)

        # 表头
        _px = int(sw * 0.06)
        _pw = sw - _px * 2
        _cols = [("时间", 0.02), ("来源", 0.20), ("类型", 0.44), ("伤害", 0.66), ("剩余HP", 0.83)]
        for _name, _rx in _cols:
            _cx = _px + int(_pw * _rx)
            self.screen.blit(g.font_small.render(_name, True, (150, 190, 230)), (_cx, _y))
        _y += int(20 * _s)
        pygame.draw.line(self.screen, (80, 70, 88), (_px, _y), (_px + _pw, _y), 1)
        _y += int(8 * _s)

        _rows = g.death_detail_rows() if hasattr(g, 'death_detail_rows') else []
        _map = {"zombie": "僵尸", "player": "敌对玩家", "boss": "Boss", "dot": "持续伤害",
                "melee": "近战", "ranged": "远程", "explosion": "爆炸", "aoe": "范围",
                "magic": "法术", "fire": "燃烧", "fall": "坠落"}
        _scroll = getattr(g, 'death_detail_scroll', 0)
        _rows = _rows[_scroll:]
        _bottom = sh - int(120 * _s)
        _row_h = int(24 * _s)
        if not _rows:
            _e = g.font.render("本局没有记录到伤害", True, (150, 150, 150))
            self.screen.blit(_e, _e.get_rect(center=(sw / 2, _y + int(40 * _s))))
        for _r in _rows:
            if _y + _row_h > _bottom:
                break
            _src = _map.get(str(_r.get("source", "")), str(_r.get("source", "")) or "—")
            _ty = _map.get(str(_r.get("type", "")), str(_r.get("type", "")) or "—")
            _amt = _r.get("amount", 0)
            _col = (255, 150, 120) if _amt >= 25 else (225, 225, 225)
            _vals = [(f"-{_r.get('ago', 0):.1f}s", 0.02, (175, 175, 180)),
                     (f"{_r.get('tag', '')} {_src}", 0.20, (255, 210, 130)),
                     (_ty, 0.44, (170, 200, 220)),
                     (f"{_amt:.0f}", 0.66, _col),
                     (f"{_r.get('hp', 0):.0f}", 0.83, (150, 220, 160))]
            for _txt, _rx, _c in _vals:
                self.screen.blit(g.font_small.render(_txt, True, _c), (_px + int(_pw * _rx), _y))
            _y += _row_h

        # 退出按钮（明确、大尺寸、触控友好）
        _btn = g.death_detail_exit_btn
        _btn.visible = True
        _mp = pygame.mouse.get_pos()
        _mpr = pygame.mouse.get_pressed()
        if _btn.update(_mp, _mpr, getattr(g, 'touch_events', []), _s):
            g.show_death_detail = False
            g.death_detail_scroll = 0
            from config import GameState
            g.state = GameState.GAME_OVER
        _btn.draw(self.screen, g.font_large, _s)
        _hint = g.font_small.render("上下滑动可滚动列表", True, (140, 140, 150))
        self.screen.blit(_hint, _hint.get_rect(center=(sw / 2, _bottom + int(18 * _s))))

    # ==================================================================
    # 回放：玩家向真实战况（v2.8.2）
    # ==================================================================
    def _draw_replay(self):
        g = self.game
        _d = getattr(g, 'replay_data', None)
        sw, sh, _s = g.scaled_width, g.scaled_height, g.scale
        if _d is None or not _d.frames:
            self.screen.fill((10, 9, 14))
            _t = g.font_large.render("没有可播放的回放", True, (200, 200, 200))
            self.screen.blit(_t, _t.get_rect(center=(sw / 2, sh / 2)))
            return
        _cam = getattr(g, 'replay_cam', None)
        if _cam is None or not hasattr(_cam, 'x'):
            # v2.9.35：旧存档/异常回放可能把 replay_cam 置成非相机对象（元组等），
            # 直接重建，避免整局回放因 attribute/类型错误崩溃。
            try:
                from replay import FreeCamera
                _cam = FreeCamera(0.0, 0.0, 1.0)
                g.replay_cam = _cam
            except Exception:
                return
        # v2.9.35：摄像机字段强制归一化为 float。Android 某些回放文件/旧版本
        # 会把 zoom 或坐标写成 tuple/list，`sequence * float` 会直接崩掉整帧。
        _camx = _to_f(getattr(_cam, 'x', 0.0))
        _camy = _to_f(getattr(_cam, 'y', 0.0))
        _czoom = max(0.05, min(8.0, _to_f(getattr(_cam, 'zoom', 1.0), 1.0)))
        try:
            _cam.x, _cam.y, _cam.zoom = _camx, _camy, _czoom
        except Exception:
            pass
        _z = _czoom * _to_f(_s, 1.0)

        def w2s(wx, wy):
            return (int((_to_f(wx) - _camx) * _z + sw / 2),
                    int((_to_f(wy) - _camy) * _z + sh / 2))

        # --- 地面（暗色地表，极淡网格：像游戏地面而非调试网格）---
        self.screen.fill((18, 17, 22))
        _step = 160
        _x0 = int((_camx - sw / 2 / _z) / _step) * _step
        _x1 = int((_camx + sw / 2 / _z) / _step) * _step + _step
        _y0 = int((_camy - sh / 2 / _z) / _step) * _step
        _y1 = int((_camy + sh / 2 / _z) / _step) * _step + _step
        for _gx in range(_x0, _x1, _step):
            _a, _b = w2s(_gx, _y0)
            _c2, _d2 = w2s(_gx, _y1)
            pygame.draw.line(self.screen, (26, 25, 32), (_a, _b), (_c2, _d2), 1)
        for _gy in range(_y0, _y1, _step):
            _a, _b = w2s(_x0, _gy)
            _c2, _d2 = w2s(_x1, _gy)
            pygame.draw.line(self.screen, (26, 25, 32), (_a, _b), (_c2, _d2), 1)

        _f = _d.current
        _types = _d.types
        _extra = getattr(_f, 'extra', None) or {}
        # v2.9.34：回放里烟雾同样遮住实体（与实机一致）
        _smoke_now = []
        try:
            # v2.9.38：这里的循环变量绝不能叫 _z —— 外层 _z 是缩放系数，
            # 一旦被覆盖成 zones 的 list/tuple，下面 w2s 的
            # `(_to_f(wx) - _camx) * _z` 就会报
            # TypeError: can't multiply sequence by non-int of type 'float'。
            for _zz in (_extra.get('zones') or []):
                if len(_zz) >= 4 and str(_zz[3]) == 'smoke_zones':
                    _smoke_now.append((float(_zz[0]), float(_zz[1]), float(_zz[2])))
        except Exception:
            _smoke_now = []

        def _in_smoke(_x, _y):
            for _sx0, _sy0, _sr in _smoke_now:
                if (_x - _sx0) ** 2 + (_y - _sy0) ** 2 <= _sr * _sr:
                    return True
            return False

        # --- v2.9.17 画面还原：持续区域（燃烧/烟雾/冰冻/毒雾）---
        try:
            # 注意：循环变量不可叫 _z —— 外层 _z 是缩放系数，
            # 覆盖后会出现 list * float 的 TypeError。
            for _zone in (_extra.get('zones') or [])[:24]:
                if len(_zone) < 4:
                    continue
                _zx, _zy, _zr, _zk = (float(_zone[0]), float(_zone[1]),
                                      float(_zone[2]), str(_zone[3]))
                _sx, _sy = w2s(_zx, _zy)
                _rr = max(3, int(_zr * _z))
                if _sx < -_rr or _sy < -_rr or _sx > sw + _rr or _sy > sh + _rr:
                    continue
                _col = {'frost_zones': (150, 215, 255), 'fire_zones': (255, 120, 50),
                        'smoke_zones': (170, 175, 185), 'poison_zones': (120, 220, 90),
                        'radiation_zones': (150, 240, 90),
                        'fg_gray': (150, 150, 158), 'fg_green': (86, 214, 128),
                        'fg_red': (228, 58, 66), 'fg_exec': (176, 26, 44)}.get(
                            _zk, (200, 200, 200))
                # v2.9.34：烟雾在回放里也画成"实体遮罩"，而不是只描一圈
                if _zk == 'smoke_zones':
                    _sf = pygame.Surface((_rr * 2, _rr * 2), pygame.SRCALPHA)
                    pygame.draw.circle(_sf, (160, 160, 168, 215), (_rr, _rr), _rr)
                    self.screen.blit(_sf, (_sx - _rr, _sy - _rr))
                elif _zk.startswith('fg_'):
                    _sf = pygame.Surface((_rr * 2, _rr * 2), pygame.SRCALPHA)
                    pygame.draw.circle(_sf, (*_col, 48), (_rr, _rr), _rr)
                    self.screen.blit(_sf, (_sx - _rr, _sy - _rr))
                    pygame.draw.circle(self.screen, _col, (_sx, _sy), _rr, max(1, int(2 * _s)))
                else:
                    _sf = pygame.Surface((_rr * 2, _rr * 2), pygame.SRCALPHA)
                    pygame.draw.circle(_sf, (*_col, 40), (_rr, _rr), _rr)
                    self.screen.blit(_sf, (_sx - _rr, _sy - _rr))
                    pygame.draw.circle(self.screen, _col, (_sx, _sy), _rr, max(1, int(2 * _s)))
                    pygame.draw.circle(self.screen, tuple(max(0, c // 3) for c in _col),
                                       (_sx, _sy), max(1, int(_rr * 0.7)), 1)
        except Exception:
            pass

        # --- v2.9.43：制导导弹（弹体 + 下落阶段才画爆炸圈 + 尾迹）---
        try:
            for _ms in (_extra.get('missiles') or [])[:10]:
                if len(_ms) < 7:
                    continue
                _mx2, _my2 = w2s(float(_ms[0]), float(_ms[1]))
                _tx2, _ty2 = w2s(float(_ms[2]), float(_ms[3]))
                _fall = int(_ms[4]) == 1
                _nuke = int(_ms[5]) == 1
                _ir2 = max(0, int(float(_ms[6]) * _z))
                if _fall and _ir2 > 2:
                    _rf = pygame.Surface((_ir2 * 2, _ir2 * 2), pygame.SRCALPHA)
                    pygame.draw.circle(_rf, (255, 60, 60, 46), (_ir2, _ir2), _ir2)
                    self.screen.blit(_rf, (_tx2 - _ir2, _ty2 - _ir2))
                    pygame.draw.circle(self.screen,
                                       (255, 90 if _nuke else 60, 60), (_tx2, _ty2),
                                       _ir2, max(2, int(2 * _s)))
                _ang2 = math.atan2(float(_ms[3]) - float(_ms[1]),
                                   float(_ms[2]) - float(_ms[0])) if not _fall else math.pi / 2
                _L2 = int(18 * _z)
                _p1 = (_mx2 + math.cos(_ang2) * _L2, _my2 + math.sin(_ang2) * _L2)
                _p2 = (_mx2 + math.cos(_ang2 + 2.2) * _L2 * 0.45,
                       _my2 + math.sin(_ang2 + 2.2) * _L2 * 0.45)
                _p3 = (_mx2 + math.cos(_ang2 - 2.2) * _L2 * 0.45,
                       _my2 + math.sin(_ang2 - 2.2) * _L2 * 0.45)
                pygame.draw.polygon(self.screen, (205, 214, 228), [_p1, _p2, _p3])
                pygame.draw.polygon(self.screen, (90, 96, 110), [_p1, _p2, _p3],
                                    max(1, int(2 * _s)))
                pygame.draw.line(self.screen, (255, 90, 90), (_mx2, _my2),
                                 (_tx2, _ty2), max(1, int(_s)))
        except Exception:
            pass

        # --- 敌人（按类型着色 + 幽光 + 体型）---
        for _e in _f.enemies:
            # v2.8.4 类型安全：帧字段一律强制转换，并兼容 v1 的 7 字段布局。
            # 此前直接 & 运算，字段一旦是 float（v2 布局下标错位/异常数据）
            # 就抛 "unsupported operand type(s) for &: 'float' and 'int'"。
            _eid, _ti, _ex, _ey, _ehp, _emax, _ea, _esize, _ef = _unpack_enemy(_e)
            if not (_ef & 1):
                continue
            _sx, _sy = w2s(_ex, _ey)
            if _sx < -80 or _sy < -80 or _sx > sw + 80 or _sy > sh + 80:
                continue
            if _in_smoke(_ex, _ey):
                continue
            _name = _types[_ti] if _ti < len(_types) else ""
            _body, _edge, _glow, _mult = _enemy_style(_name)
            _mult = _to_f(_mult, 1.0)
            _r = max(3, int((_esize if _esize > 0 else 12.0) * 0.55 * _mult * _to_f(_cam.zoom) * _to_f(_s)))
            # 幽光
            if _glow:
                _gs = _r * 3
                _surf = pygame.Surface((_gs * 2, _gs * 2), pygame.SRCALPHA)
                pygame.draw.circle(_surf, (*_glow[:3], 42), (_gs, _gs), _gs)
                self.screen.blit(_surf, (_sx - _gs, _sy - _gs))
            # 影子
            pygame.draw.ellipse(self.screen, (8, 8, 10),
                                (_sx - _r, _sy + int(_r * 0.55), _r * 2, max(2, int(_r * 0.5))))
            pygame.draw.circle(self.screen, _body, (_sx, _sy), _r)
            pygame.draw.circle(self.screen, _edge, (_sx, _sy), _r, max(1, int(2 * _s)))
            # 朝向
            _ang = math.radians(_ea)
            pygame.draw.line(self.screen, _edge, (_sx, _sy),
                             (_sx + math.cos(_ang) * _r * 1.5, _sy + math.sin(_ang) * _r * 1.5),
                             max(1, int(2 * _s)))
            # 血条（仅在受伤时显示，避免画面杂乱）
            if _emax > 0 and _ehp < _emax * 0.999:
                _bw = max(10, int(_r * 2.2))
                _bh = max(2, int(3 * _s))
                _bx = _sx - _bw // 2
                _by = _sy - _r - int(7 * _s)
                pygame.draw.rect(self.screen, (30, 12, 12), (_bx, _by, _bw, _bh))
                pygame.draw.rect(self.screen, (215, 60, 55),
                                 (_bx, _by, int(_bw * max(0.0, _ehp / _emax)), _bh))
            # Boss 名签
            if "BOSS" in str(_name).upper():
                _bt = g.font_small.render("BOSS", True, (255, 190, 110))
                self.screen.blit(_bt, (_sx - _bt.get_width() // 2, _sy - _r - int(22 * _s)))

        # --- 玩家（带朝向、血条、标签）---
        _pcols = [(110, 225, 255), (255, 205, 110), (175, 255, 175), (255, 155, 215)]
        for _pi, _p in enumerate(_f.players):
            _px2, _py2, _php, _pmax, _pa, _pf = _unpack_player(_p)
            if _in_smoke(_px2, _py2):
                continue
            _sx, _sy = w2s(_px2, _py2)
            _alive = bool(_pf & 1)
            _downed = bool(_pf & 2)
            _col = tuple(_pcols[_pi % 4]) if _alive else (115, 115, 120)
            _r = max(5, int(13 * _to_f(_cam.zoom) * _to_f(_s)))
            pygame.draw.ellipse(self.screen, (8, 8, 10),
                                (_sx - _r, _sy + int(_r * 0.6), _r * 2, max(2, int(_r * 0.5))))
            pygame.draw.circle(self.screen, _col, (_sx, _sy), _r)
            pygame.draw.circle(self.screen, (255, 255, 255), (_sx, _sy), _r, max(1, int(2 * _s)))
            _ang = math.radians(_pa)
            pygame.draw.line(self.screen, (255, 255, 255), (_sx, _sy),
                             (_sx + math.cos(_ang) * _r * 1.9, _sy + math.sin(_ang) * _r * 1.9),
                             max(1, int(2 * _s)))
            _tag = f"P{_pi + 1}" + (" 倒地" if _downed else ("" if _alive else " 阵亡"))
            _ts = g.font_small.render(_tag, True, _col)
            self.screen.blit(_ts, (_sx - _ts.get_width() // 2, _sy - _r - int(16 * _s)))
            if _pmax > 0:
                _bw = max(14, int(_r * 2.4))
                _bh = max(2, int(4 * _s))
                _bx = _sx - _bw // 2
                _by = _sy + _r + int(4 * _s)
                pygame.draw.rect(self.screen, (26, 26, 30), (_bx, _by, _bw, _bh))
                _ratio = max(0.0, min(1.0, _php / _pmax))
                _hc = (90, 220, 120) if _ratio > 0.5 else ((240, 200, 70) if _ratio > 0.25 else (235, 70, 60))
                pygame.draw.rect(self.screen, _hc, (_bx, _by, int(_bw * _ratio), _bh))

        # --- v2.9.43：钩爪 / 载具 / 防爆套装（旧回放三样全缺）---
        try:
            for _rg in (_extra.get('rigs') or [])[:12]:
                if not _rg:
                    continue
                _kind = int(_rg[0])
                if _kind == 0:
                    # 钩爪：玩家 → 钩头 的绳 + 钩头
                    _pi = int(_rg[1])
                    if _pi >= len(_f.players):
                        continue
                    _hx, _hy = w2s(float(_rg[3]), float(_rg[4]))
                    _ppx, _ppy = w2s(float(_f.players[_pi][0]), float(_f.players[_pi][1]))
                    _stt = str(_rg[5] if len(_rg) > 5 else '')
                    _rc = (200, 210, 230) if _stt == 'attached' else (150, 160, 180)
                    pygame.draw.line(self.screen, _rc, (_ppx, _ppy), (_hx, _hy),
                                     max(2, int(3 * _s)))
                    pygame.draw.circle(self.screen, (235, 240, 250), (_hx, _hy),
                                       max(2, int(6 * _s)))
                    pygame.draw.circle(self.screen, (120, 130, 150), (_hx, _hy),
                                       max(3, int(9 * _s)), 1)
                elif _kind == 1:
                    # 载具：旋转的圆角矩形 + 血条
                    _vx2, _vy2 = w2s(float(_rg[3]), float(_rg[4]))
                    _vang = math.radians(float(_rg[5]))
                    _vsz = max(8, int(float(_rg[8]) * _z)) if len(_rg) > 8 else int(26 * _z)
                    _corners = []
                    for _dxc, _dyc in ((-_vsz, -_vsz * 0.6), (_vsz, -_vsz * 0.6),
                                       (_vsz, _vsz * 0.6), (-_vsz, _vsz * 0.6)):
                        _corners.append((_vx2 + _dxc * math.cos(_vang) - _dyc * math.sin(_vang),
                                         _vy2 + _dxc * math.sin(_vang) + _dyc * math.cos(_vang)))
                    pygame.draw.polygon(self.screen, (86, 92, 104), _corners)
                    pygame.draw.polygon(self.screen, (170, 180, 196), _corners,
                                        max(1, int(2 * _s)))
                    _hpv = float(_rg[6]) if len(_rg) > 6 else 0.0
                    _mxv = float(_rg[7]) if len(_rg) > 7 else 0.0
                    if _mxv > 0:
                        _bw2 = int(_vsz * 2)
                        _bx2 = int(_vx2 - _bw2 / 2)
                        _by2 = int(_vy2 - _vsz * 0.6 - 10 * _s)
                        pygame.draw.rect(self.screen, (26, 26, 30),
                                         (_bx2, _by2, _bw2, max(2, int(3 * _s))))
                        pygame.draw.rect(self.screen, (110, 220, 255),
                                         (_bx2, _by2,
                                          int(_bw2 * max(0.0, min(1.0, _hpv / _mxv))),
                                          max(2, int(3 * _s))))
                elif _kind == 2:
                    # 防爆套装：按朝向偏移的盾牌矩形 + 观察窗
                    _rx2, _ry2 = w2s(float(_rg[3]), float(_rg[4]))
                    _rfa = math.radians(float(_rg[5]))
                    _brk2 = int(_rg[6]) == 1
                    _offx = math.cos(_rfa) * 24 * _z
                    _offy = math.sin(_rfa) * 24 * _z
                    _cw, _ch = int(34 * _z), int(44 * _z)
                    _rect2 = pygame.Rect(int(_rx2 + _offx - _cw / 2),
                                         int(_ry2 + _offy - _ch / 2), _cw, _ch)
                    _bodyc = (96, 100, 110) if _brk2 else (130, 138, 152)
                    pygame.draw.rect(self.screen, _bodyc, _rect2, border_radius=int(6 * _s))
                    pygame.draw.rect(self.screen, (46, 50, 60), _rect2, max(1, int(2 * _s)),
                                     border_radius=int(6 * _s))
                    _win = pygame.Rect(_rect2.x + int(_cw * 0.18),
                                       _rect2.y + int(_ch * 0.16),
                                       int(_cw * 0.64), int(_ch * 0.3))
                    pygame.draw.rect(self.screen,
                                     (40, 44, 52) if _brk2 else (150, 200, 235), _win,
                                     border_radius=int(3 * _s))
                    _whp2 = float(_rg[7]) if len(_rg) > 7 else 0.0
                    if _whp2 > 0 and not _brk2:
                        pygame.draw.rect(self.screen, (235, 235, 245),
                                         (_win.x, _win.y + _win.h + 4, int(_win.w * 0.5), 2))
        except Exception:
            pass

        # --- 电影感：暗角 + 上下黑边 ---
        try:
            _vg = pygame.Surface((sw, sh), pygame.SRCALPHA)
            for _i in range(9):
                _inset = int(min(sw, sh) * 0.045 * _i)
                pygame.draw.rect(_vg, (0, 0, 0, 13),
                                 (_inset, _inset, sw - _inset * 2, sh - _inset * 2), 0)
            self.screen.blit(_vg, (0, 0))
        except Exception:
            pass
        # --- v2.9.17 画面还原：技能释放光环（取当前帧 ±0.35s 内的事件）---
        try:
            _ct = float(getattr(_f, 't', 0.0) or 0.0)
            for _ev in (_d.events or [])[-40:]:
                if not isinstance(_ev, dict):
                    continue
                _et = float(_ev.get('t', _ev.get('time', -99)) or -99)
                _dt = _ct - _et
                if _dt < 0 or _dt > 0.35:
                    continue
                _kind = str(_ev.get('kind', ''))
                if _kind not in ('skill', 'boss_skill', 'upgrade', 'explosion'):
                    continue
                _ex, _ey = w2s(float(_ev.get('x', 0)), float(_ev.get('y', 0)))
                _prog = min(1.0, _dt / 0.35)
                _rr = int((30 + 150 * _prog) * _z)
                _col = (255, 200, 110) if _kind == 'upgrade' else (170, 140, 255)
                pygame.draw.circle(self.screen, _col, (_ex, _ey), _rr,
                                   max(1, int(3 * _s * (1.0 - _prog))))
                pygame.draw.circle(self.screen, tuple(c // 2 for c in _col),
                                   (_ex, _ey), max(1, int(_rr * 0.55)), 1)
        except Exception:
            pass

        # --- v2.9.17 画面还原：技能释放光环（取当前帧 ±0.35s 内的事件）---
        try:
            _ct = float(getattr(_f, 't', 0.0) or 0.0)
            for _ev in (_d.events or [])[-40:]:
                if not isinstance(_ev, dict):
                    continue
                _et = float(_ev.get('t', _ev.get('time', -99)) or -99)
                _dt = _ct - _et
                if _dt < 0 or _dt > 0.35:
                    continue
                _kind = str(_ev.get('kind', ''))
                if _kind not in ('skill', 'boss_skill', 'upgrade', 'explosion'):
                    continue
                _ex, _ey = w2s(float(_ev.get('x', 0)), float(_ev.get('y', 0)))
                _prog = min(1.0, _dt / 0.35)
                _rr = int((30 + 150 * _prog) * _z)
                _col = (255, 200, 110) if _kind == 'upgrade' else (170, 140, 255)
                pygame.draw.circle(self.screen, _col, (_ex, _ey), _rr,
                                   max(1, int(3 * _s * (1.0 - _prog))))
                pygame.draw.circle(self.screen, tuple(c // 2 for c in _col),
                                   (_ex, _ey), max(1, int(_rr * 0.55)), 1)
        except Exception:
            pass

        # --- v2.9.17 画面还原：技能释放光环（当前帧 ±0.35s 内的事件）---
        try:
            _ct = float(getattr(_f, 't', 0.0) or 0.0)
            for _ev in (_d.events or [])[-40:]:
                if not isinstance(_ev, dict):
                    continue
                _et = float(_ev.get('t', _ev.get('time', -99)) or -99)
                _dt = _ct - _et
                if _dt < 0 or _dt > 0.35:
                    continue
                _kind = str(_ev.get('kind', ''))
                if _kind not in ('skill', 'boss_skill', 'upgrade', 'explosion'):
                    continue
                _ex, _ey = w2s(float(_ev.get('x', 0)), float(_ev.get('y', 0)))
                _prog = min(1.0, _dt / 0.35)
                _rr = int((30 + 150 * _prog) * _z)
                _col = (255, 200, 110) if _kind == 'upgrade' else (170, 140, 255)
                pygame.draw.circle(self.screen, _col, (_ex, _ey), _rr,
                                   max(1, int(3 * _s * (1.0 - _prog))))
                pygame.draw.circle(self.screen, tuple(c // 2 for c in _col),
                                   (_ex, _ey), max(1, int(_rr * 0.55)), 1)
        except Exception:
            pass

        # --- v2.9.17 画面还原：子弹、激光弹道、破空粒子、技能特效 ---
        try:
            for _b in (_extra.get('bullets') or [])[:90]:
                if len(_b) < 6:
                    continue
                _bx, _by = w2s(float(_b[0]), float(_b[1]))
                _vx, _vy = float(_b[2]), float(_b[3])
                _col = tuple(max(0, min(255, int(v))) for v in (_b[4] or [255, 220, 140])[:3])
                _sz = max(1, int(float(_b[5]) * _z))
                if len(_b) >= 9 and int(_b[6]) == 1:
                    # 激光（v2.9.43）：优先用真实终点；旧录像才退回 320px 假长度
                    if len(_b) >= 11:
                        _ex2, _ey2 = w2s(float(_b[9]), float(_b[10]))
                    else:
                        _ang = float(_b[7])
                        _ln = max(60, int(320 * _z))
                        _ex2 = int(_bx + math.cos(_ang) * _ln)
                        _ey2 = int(_by + math.sin(_ang) * _ln)
                    pygame.draw.line(self.screen, (150, 150, 158), (_bx, _by), (_ex2, _ey2),
                                     max(2, int(max(2, float(len(_b) > 8 and _b[8] or 6)) * _z * 0.4)))
                    pygame.draw.line(self.screen, (245, 245, 255), (_bx, _by), (_ex2, _ey2),
                                     max(1, int(2 * _s)))
                else:
                    # 普通弹丸 + 拖尾
                    _tl = max(4, int(18 * _z))
                    _vn = math.hypot(_vx, _vy) or 1.0
                    pygame.draw.line(self.screen, tuple(c // 2 for c in _col),
                                     (_bx, _by),
                                     (int(_bx - _vx / _vn * _tl), int(_by - _vy / _vn * _tl)),
                                     max(1, _sz))
                    pygame.draw.circle(self.screen, _col, (_bx, _by), max(1, _sz))
            for _pt in (_extra.get('fx') or [])[:40]:
                if len(_pt) < 3:
                    continue
                _px, _py = w2s(float(_pt[0]), float(_pt[1]))
                pygame.draw.circle(self.screen, (255, 210, 150), (_px, _py),
                                   max(1, int(float(_pt[2]) * _z)))
        except Exception:
            pass

        _bar = max(6, int(sh * 0.055))
        pygame.draw.rect(self.screen, (0, 0, 0), (0, 0, sw, _bar))
        pygame.draw.rect(self.screen, (0, 0, 0), (0, sh - _bar, sw, _bar))

        # --- 顶部标题（轻量，玩家向）---
        _ttl = g.font.render("死亡回放", True, (225, 205, 175))
        self.screen.blit(_ttl, _ttl.get_rect(center=(sw / 2, int(_bar + 16 * _s))))
        if not g.replay_playing:
            _pz = g.font_small.render("已暂停", True, (255, 210, 130))
            self.screen.blit(_pz, _pz.get_rect(center=(sw / 2, int(_bar + 42 * _s))))

        # --- 数据面板（默认隐藏，按 D 或「数据」按钮切换）---
        if getattr(g, 'replay_show_data', False):
            self._draw_replay_data_panel(_d, sw, sh, _s)

        # --- 底部时间轴 ---
        self._draw_replay_timeline(_d, sw, sh, _s)
        # --- 触控按钮 ---
        self._draw_replay_touch_buttons(_d, sw, sh, _s)
        # --- v2.21.0：保存进度 / 保存结果提示（以前赋值了却从不渲染）---
        self._draw_replay_save_feedback(sw, sh, _s)

    def _draw_replay_save_feedback(self, sw, sh, _s):
        import time as _tm
        g = self.game
        _tip = getattr(g, "replay_save_tip", None)
        if isinstance(_tip, tuple):          # 兼容旧的 (text, secs) 写法
            _tip = {"text": _tip[0], "until": _tm.time() + float(_tip[1] or 3.0)}
            g.replay_save_tip = _tip
        if _tip and _tm.time() >= float(_tip.get("until") or 0):
            g.replay_save_tip = None
            _tip = None
        _prog = getattr(g, "replay_save_progress", None)
        _y = int(sh * 0.90)

        if _prog:
            _pct = max(0.0, min(1.0, float(_prog.get("pct") or 0.0)))
            _bw, _bh = int(sw * 0.44), max(6, int(10 * _s))
            _bx = (sw - _bw) // 2
            pygame.draw.rect(self.screen, (30, 34, 42), (_bx, _y, _bw, _bh), border_radius=int(_bh / 2))
            pygame.draw.rect(self.screen, (90, 200, 230),
                             (_bx, _y, max(2, int(_bw * _pct)), _bh), border_radius=int(_bh / 2))
            _t1 = g.font_small.render(str(_prog.get("text") or "正在保存 ..."), True, (225, 235, 245))
            self.screen.blit(_t1, _t1.get_rect(center=(sw // 2, _y - int(18 * _s))))

        if _tip:
            _txt = str(_tip.get("text") or "")
            _ok = "失败" not in _txt
            _col = (120, 230, 165) if _ok else (250, 130, 130)
            _font = g.font_small
            _sur = _font.render(_txt, True, _col)
            _w, _h = _sur.get_size()
            _pad = int(10 * _s)
            _bx2 = (sw - _w) // 2 - _pad
            _by2 = _y + int(20 * _s)
            _bg = pygame.Surface((_w + _pad * 2, _h + _pad), pygame.SRCALPHA)
            _bg.fill((14, 16, 20, 220))
            self.screen.blit(_bg, (_bx2, _by2))
            pygame.draw.rect(self.screen, _col, (_bx2, _by2, _w + _pad * 2, _h + _pad), 1,
                             border_radius=int(6 * _s))
            self.screen.blit(_sur, (_bx2 + _pad, _by2 + _pad // 2))

    def _draw_replay_data_panel(self, _d, sw, sh, _s):
        g = self.game
        _st = g.replay_stats() if hasattr(g, 'replay_stats') else {}
        _pw = int(min(sw * 0.42, 330 * _s))
        _ph = int(140 * _s)
        _bx = sw - _pw - int(12 * _s)
        _by = int(58 * _s)
        _pn = pygame.Surface((_pw, _ph), pygame.SRCALPHA)
        _pn.fill((12, 11, 15, 226))
        self.screen.blit(_pn, (_bx, _by))
        pygame.draw.rect(self.screen, (120, 200, 240), (_bx, _by, _pw, _ph), 1)
        _ly = _by + int(8 * _s)
        _lines = [
            f"时间 {_st.get('time', 0):.1f}s / {_st.get('duration', 0):.1f}s",
            f"敌人 {_st.get('enemies_alive', 0)}（Boss {_st.get('boss', 0)}）  玩家 {_st.get('players', 0)}",
            f"帧 {_st.get('frame', 0)}/{_st.get('frames', 0)}   倍速 {_d.speed:g}x",
        ]
        for _l in _lines:
            self.screen.blit(g.font_small.render(_l, True, (215, 215, 225)),
                             (_bx + int(10 * _s), _ly))
            _ly += int(17 * _s)
        for _e in _st.get("events", [])[-4:]:
            _txt = f"{_e.get('t', 0):.1f}s {_e.get('text', '')}"
            self.screen.blit(g.font_small.render(_txt, True, (175, 200, 175)),
                             (_bx + int(10 * _s), _ly))
            _ly += int(15 * _s)

    def _draw_replay_timeline(self, _d, sw, sh, _s):
        g = self.game
        _th = int(28 * _s)
        _ty = sh - int(150 * _s)
        _tw = sw - int(40 * _s)
        _tx = int(20 * _s)
        _mp = pygame.mouse.get_pos()
        _mpr = pygame.mouse.get_pressed()
        _rect = pygame.Rect(_tx, _ty, _tw, _th)
        pygame.draw.rect(self.screen, (40, 38, 48), _rect, border_radius=int(5 * _s))
        _ratio = _d.index / max(1, len(_d.frames) - 1)
        pygame.draw.rect(self.screen, (110, 200, 250),
                         (_tx, _ty, int(_tw * _ratio), _th), border_radius=int(5 * _s))
        # 阵亡标记
        try:
            for _e in _d.events:
                if _e.get("tag") == "death":
                    _er = min(1.0, _e.get("t", 0) / max(0.01, _d.duration))
                    _mx = _tx + int(_tw * _er)
                    pygame.draw.line(self.screen, (255, 80, 70),
                                     (_mx, _ty - int(5 * _s)), (_mx, _ty + _th + int(5 * _s)),
                                     max(1, int(3 * _s)))
        except Exception:
            pass
        # 点击/拖动跳转（鼠标 + 触控）
        try:
            _touch = getattr(g, 'touch_events', []) or []
            _hit = False
            if _mpr[0] and _rect.collidepoint(_mp):
                _hit = True
                _vx = _mp[0]
            else:
                for _ev in _touch:
                    _p = getattr(_ev, 'pos', None) or (_ev.x, _ev.y)
                    if _rect.collidepoint(_p[0], _p[1]):
                        _hit = True
                        _vx = _p[0]
                        break
            if _hit:
                g.replay_seek((_vx - _tx) / max(1.0, _tw))
        except Exception:
            pass
        _lb = g.font_small.render(f"{_d.time_now:.1f}s / {_d.duration:.1f}s", True, (200, 200, 210))
        self.screen.blit(_lb, (_tx + int(6 * _s), _ty - int(17 * _s)))

    def _draw_replay_touch_buttons(self, _d, sw, sh, _s):
        """回放页触控控件（手机端主要操作方式）"""
        g = self.game
        _btns = getattr(g, 'replay_touch_btns', None) or {}
        _mp = pygame.mouse.get_pos()
        _mpr = pygame.mouse.get_pressed()
        _touch = getattr(g, 'touch_events', []) or []
        for _k, _b in _btns.items():
            _b.visible = True
            if not _b.update(_mp, _mpr, _touch, _s):
                continue
            if _k == "play":
                g.replay_toggle_play()
            elif _k == "prev":
                g.replay_step(-1)
            elif _k == "next":
                g.replay_step(1)
            elif _k == "zoom_o":
                g.replay_cam.zoom_by(1.25)
            elif _k == "zoom_i":
                g.replay_cam.zoom_by(1 / 1.25)
            elif _k == "follow":
                g.replay_follow = not getattr(g, 'replay_follow', True)
            elif _k == "data":
                g.replay_show_data = not getattr(g, 'replay_show_data', False)
            elif _k == "save":
                try:
                    # 保存自身会写 replay_save_progress 与 replay_save_tip
                    g.save_current_replay()
                except Exception as _e:
                    g._replay_save_tip("保存失败：%s" % _e, 8.0)
            elif _k == "exit":
                g.exit_replay()
                return
        for _b in _btns.values():
            _b.draw(self.screen, g.font_small, _s)

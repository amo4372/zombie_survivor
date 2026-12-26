# -*- coding: utf-8 -*-
"""网络联机 UI（v2.10.1）

坐标约定：所有页面统一用「设计坐标」(1280×720)，只经 `_nrect/_n()` 缩放一次。
上一版在部分控件里把 scaled 值又乘了一次 scale，导致右侧/底部的「返回」被推到屏幕外
（表现为"联机所有页面没有返回按钮"）。

输入框：点击后调用 `pygame.key.start_text_input()` 唤起系统输入法（安卓软键盘），
同时保留一个「⌨」按钮作为无 IME 环境的兜底屏幕键盘。
"""
import math
import time

import pygame

from config import GameState, WHITE, GRAY, GREEN, RED

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc



NET_ACCENT = (90, 200, 255)
NET_PANEL = (22, 26, 34)
NET_PANEL2 = (32, 38, 48)
NET_INPUT = (14, 17, 22)
NET_OK = (86, 200, 130)
NET_WARN = (255, 176, 72)

DW = 1280
DH = 720


class NetUiMixin:

    # ==================================================================
    # 坐标 / 绘制小工具（设计坐标 → 屏幕坐标）
    # ==================================================================
    def _nscale(self):
        return float(getattr(self.game, "scale", 1.0) or 1.0)

    def _n(self, v):
        return int(float(v) * self._nscale())

    def _nrect(self, x, y, w, h):
        s = self._nscale()
        return pygame.Rect(int(x * s), int(y * s), int(w * s), int(h * s))

    def _nfont(self, big=False, title=False):
        g = self.game
        if title:
            return getattr(g, "font_title", g.font_large)
        return g.font_large if big else g.font_small

    def _ntext(self, text, x, y, color=WHITE, big=False, title=False,
               center_x=None, right_x=None):
        f = self._nfont(big=big, title=title)
        surf = f.render(str(text), True, color)
        if center_x is not None:
            pos = (self._n(center_x) - surf.get_width() // 2, self._n(y))
        elif right_x is not None:
            pos = (self._n(right_x) - surf.get_width(), self._n(y))
        else:
            pos = (self._n(x), self._n(y))
        self.screen.blit(surf, pos)
        return surf

    def _nbtn(self, x, y, w, h, label, key, color=NET_PANEL2, text_color=WHITE,
              enabled=True, big=True):
        """v2.10.2：复用项目自带的 ui.Button + _ui_page_click。

        旧版直接读 pygame.mouse.get_pressed()[0] 的**持续按下态**，手指按住
        期间每帧都判定一次点击 —— 表现为"点一下按钮，动作触发好几次"。
        Button/_ui_page_click 走「down 记账、up 配对」的边沿判定，且触控与
        鼠标分账，一次物理点击只放行一次；再加 260ms 去抖兜住 FINGER 与
        MOUSE 合成事件分别抬起的双触发。
        """
        from ui import Button as _Btn
        g = self.game
        cache = getattr(g, "_net_btn_cache", None)
        if cache is None:
            cache = {}
            g._net_btn_cache = cache
        btn = cache.get(key)
        if btn is None:
            btn = _Btn(int(x), int(y), int(w), int(h), str(label),
                       color=color,
                       hover_color=tuple(min(255, c + 22) for c in color),
                       text_color=text_color)
            cache[key] = btn
        else:
            btn.base_x, btn.base_y = int(x), int(y)
            btn.base_w, btn.base_h = int(w), int(h)
        btn.text = str(label)
        btn.color = color if enabled else (44, 48, 54)
        btn.hover_color = tuple(min(255, c + 22) for c in btn.color)
        btn.text_color = text_color if enabled else (120, 124, 132)
        btn.enabled = bool(enabled)
        btn.visible = True
        btn.border_radius = 10
        _f = self._nfont(big=big)
        btn.draw(self.screen, _f, self._nscale())
        # Button.draw 用 text_color 画描边（会是白边），这里补一层细描边
        _r = btn.get_scaled_rect(self._nscale())
        pygame.draw.rect(self.screen, (72, 82, 98) if enabled else (56, 60, 66),
                         _r, 1, border_radius=10)
        if not enabled:
            return False
        if self._ui_page_click({key: btn}, "netb:" + key) != key:
            return False
        _now = pygame.time.get_ticks()
        ts = getattr(g, "_net_btn_ts", None)
        if ts is None:
            ts = {}
            g._net_btn_ts = ts
        if _now - int(ts.get(key, -10 ** 9)) < 260:
            return False
        ts[key] = _now
        return True

    def _npanel(self, x, y, w, h, color=NET_PANEL, border=(52, 62, 78)):
        r = self._nrect(x, y, w, h)
        pygame.draw.rect(self.screen, color, r, border_radius=self._n(14))
        pygame.draw.rect(self.screen, border, r, 1, border_radius=self._n(14))
        return r

    def _npage(self, title, subtitle=""):
        # v2.10.2：每页重置本帧输入框矩形，并收集本帧"抬起"点，
        # 供「点输入框以外的区域 → 失焦」使用（与开发者模式输入框一致）。
        g = self.game
        g._net_field_rects = []
        self._net_collect_taps()
        self.screen.fill((12, 14, 19))
        _h = self._n(96)
        _band = pygame.Surface((self.screen.get_width(), _h), pygame.SRCALPHA)
        for i in range(_h):
            _band.fill((24, 34, 52, max(0, 150 - int(i * 150 / max(1, _h)))),
                       (0, i, self.screen.get_width(), 1))
        self.screen.blit(_band, (0, 0))
        self._ntext(title, 28, 14, WHITE, title=True)
        if subtitle:
            self._ntext(subtitle, 30, 70, (150, 162, 180))

    def _net_blur(self):
        """离开输入框 / 离开页面：收起系统输入法与兜底键盘。"""
        g = self.game
        g.net_field = None
        g.net_kb_open = False
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass

    # ---- v2.10.2：输入框交互（照开发者模式：点框聚焦、点其它区域失焦） ----
    def _net_collect_taps(self):
        """收集本帧"按下又抬起"的位置（手指 / 鼠标统一事件流）。"""
        g = self.game
        pts = []
        for ev in list(getattr(g, "touch_events", []) or []):
            try:
                if ev.get("type") == "up":
                    pts.append(tuple(ev.get("pos") or (0, 0)))
            except Exception:
                continue
        g._net_tap_pts = pts
        g._net_field_rects = []

    def _net_tap_in(self, rect):
        for p in getattr(self.game, "_net_tap_pts", []) or []:
            if rect.collidepoint(p):
                return True
        return False

    def _net_focus(self, fkey):
        g = self.game
        g.net_field = fkey
        try:
            pygame.key.start_text_input()
        except Exception:
            pass

    def _net_blur_if_outside(self):
        """点输入框与兜底键盘以外的任何区域 → 失焦（开发者输入框同款行为）。"""
        g = self.game
        if not getattr(g, "net_field", None):
            return
        _rects = list(getattr(g, "_net_field_rects", []) or [])
        for p in getattr(g, "_net_tap_pts", []) or []:
            if any(r.collidepoint(p) for r in _rects):
                continue
            # 兜底键盘区域不算"外部"，否则点键位会把输入框关掉
            if getattr(g, "net_kb_open", False) and \
                    p[1] >= self.screen.get_height() - self._n(300):
                continue
            self._net_blur()
            return

    def _net_back(self, state, label="返回", key="back"):
        """统一返回按钮：右下角固定位置，任何页面都点得到。"""
        if self._nbtn(DW - 160, DH - 92, 130, 56, label, key, color=(110, 50, 50)):
            self._net_blur()
            self.game.state = state
            return True
        return False

    # ==================================================================
    # 文本输入：系统输入法优先，⌨ 兜底屏幕键盘
    # ==================================================================
    NET_FIELD_LIMITS = {
        "room_name": 18, "player_name": 12, "password": 16,
        "join_ip": 32, "join_password": 16, "chat": 120,
        "port": 5, "join_port": 5, "max_players": 2,
    }

    def _net_field_value(self, fkey):
        g = self.game
        if fkey == "chat":
            return getattr(g, "net_chat_draft", "")
        return str(g.net_cfg.get(fkey, ""))

    def _net_set_field_value(self, fkey, text):
        g = self.game
        if fkey == "chat":
            g.net_chat_draft = text[:120]
        elif fkey in ("port", "join_port", "max_players"):
            g.net_cfg[fkey] = text
        else:
            g.net_cfg[fkey] = text

    def net_text_pump(self):
        """每帧处理输入（系统输入法 TEXTINPUT / 实体键盘 / 屏幕键盘共用）。"""
        g = self.game
        fkey = getattr(g, "net_field", None)
        if not fkey:
            return
        limit = self.NET_FIELD_LIMITS.get(fkey, 24)
        for ev in list(getattr(g, "all_events", []) or []):
            _t = getattr(ev, "type", None)
            if _t == pygame.TEXTINPUT:
                _c = str(getattr(ev, "text", "") or "")
                if _c:
                    self._net_append(fkey, _c, limit)
            elif _t == pygame.KEYDOWN:
                if ev.key == pygame.K_BACKSPACE:
                    self._net_backspace(fkey)
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._net_submit_field(fkey)
                elif ev.key == pygame.K_ESCAPE:
                    self._net_blur()
                # v2.10.2：字符只走 TEXTINPUT（含中文候选），KEYDOWN 不再补字，
                # 否则系统输入法会「TEXTINPUT + KEYDOWN」各来一次 → 双字。
                # 与开发者模式输入框的处理保持一致。

    def _net_append(self, fkey, ch, limit):
        cur = self._net_field_value(fkey)
        if fkey in ("port", "join_port", "max_players"):
            if not str(ch).isdigit():
                return
        if len(cur) >= limit:
            return
        self._net_set_field_value(fkey, cur + str(ch))

    def _net_backspace(self, fkey):
        cur = self._net_field_value(fkey)
        self._net_set_field_value(fkey, cur[:-1])

    def _net_submit_field(self, fkey):
        g = self.game
        if fkey == "chat":
            g.net_send_chat(str(getattr(g, "net_chat_draft", "") or "").strip())
            g.net_chat_draft = ""
            # 回车发送后失焦：否则 net_field 一直挂着，局内 WASD/技能热键全被吃掉
            self._net_blur()
            return
        self._net_blur()
        if fkey in ("join_ip", "join_port", "join_password"):
            g.net_join_room()

    def _nfield(self, x, y, w, label, fkey, hint="", secret=False):
        """设计坐标输入框；点击唤起系统输入法，右侧 KB 键切换兜底键盘。

        v2.10.2：判定改为「抬起点落在框内」的边沿点击（不再读按住态），
        并把框矩形登记到 _net_field_rects，页面结束时由 _net_blur_if_outside
        统一处理"点其它区域失焦"。
        """
        g = self.game
        rect = self._nrect(x, y, w, 52)
        rects = getattr(g, "_net_field_rects", None)
        if rects is None:
            rects = []
            g._net_field_rects = rects
        rects.append(rect)
        pygame.draw.rect(self.screen, NET_INPUT, rect, border_radius=self._n(10))
        _focus = (getattr(g, "net_field", None) == fkey)
        pygame.draw.rect(self.screen, NET_ACCENT if _focus else (58, 68, 84),
                         rect, 2 if _focus else 1, border_radius=self._n(10))
        if label:
            self._ntext(label, x, y - 20, (140, 152, 170))
        val = self._net_field_value(fkey)
        disp = ("*" * len(val)) if secret else val
        if not disp and hint:
            self._ntext(hint, x + 12, y + 14, (92, 100, 114))
        else:
            self._ntext(disp, x + 12, y + 12, WHITE, big=True)
        if _focus and int(time.time() * 2) % 2 == 0:
            _w = self._nfont(big=True).size(disp)[0]
            _cx = rect.x + self._n(14) + _w
            pygame.draw.line(self.screen, NET_ACCENT,
                             (_cx, rect.y + self._n(12)),
                             (_cx, rect.y + rect.height - self._n(12)), 2)
        # KB 兜底键盘切换（也登记为输入区，避免切键盘时误判失焦）
        _kb_r = pygame.Rect(rect.right - self._n(40), rect.y + self._n(8),
                            self._n(32), rect.height - self._n(16))
        rects.append(_kb_r)
        pygame.draw.rect(self.screen, (40, 48, 60) if not g.net_kb_open else (36, 90, 140),
                         _kb_r, border_radius=self._n(6))
        _kb = self._nfont().render("KB", True, WHITE)
        self.screen.blit(_kb, _kb.get_rect(center=_kb_r.center))
        if self._net_tap_in(_kb_r):
            g.net_field = fkey
            g.net_kb_open = not bool(g.net_kb_open)
            if not g.net_kb_open:
                try:
                    pygame.key.start_text_input()
                except Exception:
                    pass
            return val
        if self._net_tap_in(rect):
            if not _focus:
                g.net_kb_open = False
                self._net_focus(fkey)
        return val

    _KB_ROWS = [
        ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
        ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
        ["a", "s", "d", "f", "g", "h", "j", "k", "l", "-"],
        ["Shift", "z", "x", "c", "v", "b", "n", "m", ".", "@"],
        ["空格", ":", "⌫", "完成"],
    ]

    def _net_keyboard(self):
        g = self.game
        if not getattr(g, "net_kb_open", False) or not getattr(g, "net_field", None):
            return
        sw = self.screen.get_width()
        sh = self.screen.get_height()
        _kh = self._n(300)
        _y0 = sh - _kh
        _panel = _sc.overlay("net_kb", (sw, _kh)) or pygame.Surface((sw, _kh), pygame.SRCALPHA)
        _panel.fill((10, 12, 16, 235))
        self.screen.blit(_panel, (0, _y0))
        pygame.draw.line(self.screen, (58, 68, 84), (0, _y0), (sw, _y0), 1)
        _row_h = self._n(52)
        _gap = self._n(6)
        for ri, row in enumerate(self._KB_ROWS):
            _ry = _y0 + self._n(10) + ri * (_row_h + _gap)
            _n = len(row)
            _kw = int((sw - self._n(24) - _gap * (_n - 1)) / _n)
            _xoff = self._n(12)
            for ci, k in enumerate(row):
                if k == "空格":
                    rect = pygame.Rect(_xoff + 4 * (_kw + _gap), _ry, _kw * 3 + _gap * 2, _row_h)
                elif k in ("⌫", "完成"):
                    rect = pygame.Rect(_xoff + ci * (_kw + _gap), _ry, _kw * 2 + _gap, _row_h)
                else:
                    rect = pygame.Rect(_xoff + ci * (_kw + _gap), _ry, _kw, _row_h)
                pygame.draw.rect(self.screen, (38, 44, 56), rect, border_radius=self._n(8))
                pygame.draw.rect(self.screen, (60, 70, 86), rect, 1, border_radius=self._n(8))
                _lab = self._nfont().render(k, True, WHITE)
                self.screen.blit(_lab, _lab.get_rect(center=rect.center))
                if self._net_tap_in(rect):
                    if k == "⌫":
                        self._net_backspace(g.net_field)
                    elif k == "完成":
                        self._net_submit_field(g.net_field)
                        g.net_kb_open = False
                    elif k == "Shift":
                        g.net_kb_shift = not getattr(g, "net_kb_shift", False)
                    elif k == "空格":
                        self._net_append(g.net_field, " ",
                                         self.NET_FIELD_LIMITS.get(g.net_field, 24))
                    else:
                        _c = k.upper() if getattr(g, "net_kb_shift", False) else k
                        self._net_append(g.net_field, _c,
                                         self.NET_FIELD_LIMITS.get(g.net_field, 24))

    # ==================================================================
    # 1) 房间列表
    # ==================================================================
    def _draw_net_room_list(self):
        g = self.game
        g.net_start_browsing()
        g.net_refresh_rooms()
        self.net_text_pump()
        self._npage("网络联机", "同一 Wi-Fi 自动发现；跨网/热点请手动填 IP")
        if self._nbtn(28, 108, 176, 50, "创建房间", "rl_create", color=(36, 96, 150)):
            self._net_blur()
            g.state = GameState.NET_CREATE_ROOM
        if self._nbtn(216, 108, 176, 50, "加入房间", "rl_join"):
            self._net_blur()
            g.state = GameState.NET_JOIN_ROOM
        if self._nbtn(404, 108, 120, 50, "刷新", "rl_refresh"):
            g.net_refresh_rooms()
        if self._nbtn(DW - 250, 108, 120, 50, "返回", "rl_back", color=(110, 50, 50)):
            self._net_blur()
            g.net_leave_session(quiet=True)
            g.state = GameState.MULTIPLAYER_SELECT

        self._npanel(28, 176, DW - 56, 420)
        _rooms = list(getattr(g, "net_rooms", []) or [])
        if not _rooms:
            self._ntext("暂未发现局域网房间", 0, 236, (150, 162, 180), big=True,
                        center_x=DW // 2)
            self._ntext("让房主先创建房间；或点「加入房间」手动输入 IP 与端口",
                        0, 276, (110, 120, 136), center_x=DW // 2)
        else:
            _sel = int(getattr(g, "net_room_sel", 0) or 0)
            for i, r in enumerate(_rooms[:5]):
                _rr = self._nrect(40, 186 + i * 78, DW - 80, 68)
                pygame.draw.rect(self.screen, (40, 66, 92) if i == _sel else (26, 31, 40),
                                 _rr, border_radius=self._n(10))
                self._ntext(r.get("name", "房间"), 52, 194 + i * 78, WHITE, big=True)
                self._ntext("%s:%d · %d/%d 人 · %d 队%s" % (
                    r.get("ip", "?"), int(r.get("port", 0) or 0),
                    int(r.get("players", 0) or 0), int(r.get("max", 8) or 8),
                    int(r.get("teams", 1) or 1),
                    " · 有密码" if r.get("locked") else ""),
                    52, 224 + i * 78, (150, 162, 180))
                if self._nbtn(DW - 190, 194 + i * 78, 96, 50, "加入", "rl_join_%d" % i,
                              color=(36, 96, 150), big=False):
                    g.net_cfg["join_ip"] = str(r.get("ip", ""))
                    g.net_cfg["join_port"] = int(r.get("port", 0) or 0)
                    g.net_room_sel = i
                    if r.get("locked"):
                        self._net_blur()
                        g.state = GameState.NET_JOIN_ROOM
                    else:
                        if not g.net_join_room():
                            g.net_toast(g.net_error or "加入失败", 3)
        self._ntext("本机 IP：%s（建房后把这个地址给队友）" % getattr(g, "net_local_ip", "0.0.0.0"),
                    30, 618, (130, 200, 170))
        if self._nbtn(DW - 226, DH - 92, 190, 56, "手动加入", "rl_manual"):
            self._net_blur()
            g.state = GameState.NET_JOIN_ROOM
        self._net_keyboard()
        self._net_blur_if_outside()
        self._draw_net_toast()

    # ==================================================================
    # 2) 创建房间
    # ==================================================================
    def _draw_net_create_room(self):
        g = self.game
        self.net_text_pump()
        self._npage("创建房间", "房主跑主机；改端口可以同一台设备开多个房间")
        _y = 132
        self._nfield(40, _y, 520, "房间名（会显示在局域网列表）", "room_name", "我的房间")
        self._nfield(40, _y + 72, 240, "监听端口", "port", "47778")
        self._nfield(320, _y + 72, 520, "房间密码（可留空）", "password", "可留空", secret=True)
        self._nfield(40, _y + 144, 520, "你的名字", "player_name", "房主")
        self._nfield(40, _y + 216, 240, "最大人数", "max_players", "8")
        _teams = int(g.net_cfg.get("teams", 2) or 2)
        self._ntext("队伍数", 320, _y + 222, (140, 152, 170))
        if self._nbtn(400, _y + 214, 50, 42, "-", "cr_tm"):
            g.net_cfg["teams"] = max(1, _teams - 1)
        self._ntext("%d 队" % _teams, 462, _y + 224, WHITE, big=True)
        if self._nbtn(520, _y + 214, 50, 42, "+", "cr_tp"):
            g.net_cfg["teams"] = min(4, _teams + 1)
        # v2.10.5：房间可以选模式（故事 / 无尽 / 限时）
        self._ntext("模式", 40, _y + 276, (140, 152, 170))
        try:
            from zombie_pkg.mix_net import NET_MODES as _MODES
        except Exception:
            _MODES = [("timed", "限时"), ("endless", "无尽"), ("story", "故事")]
        _cur_mode = str(g.net_cfg.get("mode", "timed") or "timed")
        for i, (mkey, mlabel) in enumerate(_MODES):
            _sel = (mkey == _cur_mode)
            if self._nbtn(40 + i * 132, _y + 298, 120, 44, mlabel, "cr_mode_%s" % mkey,
                          color=(36, 96, 150) if _sel else NET_PANEL2, big=False):
                g.net_cfg["mode"] = mkey
        self._ntext("地图", 40, _y + 350, (140, 152, 170))
        _map_names = ["岚川大学", "边境城区", "联合指挥区", "白垩走廊", "零号设施"]
        _mi = int(g.net_cfg.get("map", 0) or 0) % len(_map_names)
        for i, nm in enumerate(_map_names):
            _sel = (i == _mi)
            if self._nbtn(40 + i * 104, _y + 372, 96, 44, nm, "cr_map_%d" % i,
                          color=(36, 96, 150) if _sel else NET_PANEL2, big=False):
                g.net_cfg["map"] = i
        self._ntext("提示：单人也能开房自己玩；模式决定本局规则（故事=章节推进 / 无尽=打得越久越好 / 限时=倒计时抢分）",
                    40, _y + 424, (130, 200, 170), big=False)
        if self._nbtn(40, DH - 92, 240, 56, "创建并进入大厅", "cr_ok", color=(36, 116, 160)):
            self._net_blur()
            g.state = GameState.NET_LOBBY
            if not g.net_create_room():
                g.net_toast(g.net_error or "创建失败（端口被占用？）", 4)
                g.state = GameState.NET_CREATE_ROOM
        self._net_back(GameState.NET_ROOM_LIST, key="cr_back")
        self._net_keyboard()
        self._net_blur_if_outside()
        self._draw_net_toast()

    # ==================================================================
    # 3) 加入房间
    # ==================================================================
    def _draw_net_join(self):
        g = self.game
        self.net_text_pump()
        self._npage("加入房间", "向房主索取 IP 与端口；列表点过房间会自动填好")
        _y = 160
        self._nfield(40, _y, 520, "房间 IP（例如 192.168.1.10）", "join_ip", "192.168.1.10")
        self._nfield(40, _y + 84, 240, "端口", "join_port", "47778")
        self._nfield(320, _y + 84, 520, "密码（无密码可留空）", "join_password",
                     "可留空", secret=True)
        self._nfield(40, _y + 168, 520, "你的名字", "player_name", "玩家")
        if self._nbtn(40, _y + 252, 240, 58, "加入", "jn_ok", color=(36, 116, 160)):
            self._net_blur()
            g.state = GameState.NET_LOBBY
            if not g.net_join_room():
                g.net_toast(g.net_error or "加入失败", 4)
                g.state = GameState.NET_JOIN_ROOM
        _rooms = list(getattr(g, "net_rooms", []) or [])
        if _rooms:
            self._ntext("附近的房间（点击填入）", 600, 160, (140, 152, 170))
            for i, r in enumerate(_rooms[:4]):
                _label = "%s · %s:%d%s" % (
                    r.get("name", "房间"), r.get("ip", ""), int(r.get("port", 0) or 0),
                    " · 有密码" if r.get("locked") else "")
                if self._nbtn(600, 190 + i * 56, 440, 48, _label, "jn_pick_%d" % i,
                              color=(28, 40, 54), big=False):
                    g.net_cfg["join_ip"] = str(r.get("ip", ""))
                    g.net_cfg["join_port"] = int(r.get("port", 0) or 0)
        self._net_back(GameState.NET_ROOM_LIST, key="jn_back")
        self._net_keyboard()
        self._net_blur_if_outside()
        self._draw_net_toast()

    # ==================================================================
    # 4) 大厅
    # ==================================================================
    def _net_lobby_players(self):
        _lob = getattr(self.game, "net_lobby", {}) or {}
        return list(_lob.get("players", []) or [])

    def _draw_net_lobby(self):
        g = self.game
        self.net_text_pump()
        _lob = getattr(g, "net_lobby", {}) or {}
        _rmeta = _lob.get("room", {}) or {}
        _rname = str(_rmeta.get("name") or g.net_cfg.get("room_name") or "房间")
        _ip = str(_rmeta.get("ip") or g.net_local_ip)
        _port = int(_rmeta.get("port", g.net_cfg.get("port", 0)) or 0)
        self._npage("大厅 · %s" % _rname,
                    "房主 %s:%d · 跨设备需同网段并放行 TCP" % (_ip, _port))
        _teams = int(_lob.get("teams") or getattr(g, "net_team_count", 0)
                     or g.net_cfg.get("teams", 2) or 2)
        _colors = [(90, 200, 255), (255, 170, 80), (150, 255, 120), (230, 130, 255)]
        self._npanel(28, 108, 620, 400)
        self._ntext("玩家（%d）" % len(self._net_lobby_players()), 44, 118, (150, 162, 180))
        for i, p in enumerate(self._net_lobby_players()[:6]):
            _rr = self._nrect(40, 146 + i * 58, 596, 50)
            _tid = int(p.get("team", 0) or 0) % len(_colors)
            pygame.draw.rect(self.screen, (28, 33, 42), _rr, border_radius=self._n(9))
            pygame.draw.rect(self.screen, _colors[_tid], _rr, 1, border_radius=self._n(9))
            self._ntext(p.get("name", "玩家"), 54, 158 + i * 58, WHITE, big=True)
            _tag = ("房主" if p.get("host") else
                    ("已准备" if p.get("ready") else
                     ("选人中" if p.get("selected") else "未准备")))
            _tc = NET_WARN if p.get("host") else (NET_OK if p.get("ready") else (140, 150, 165))
            self._ntext("队伍 %d · %s" % (_tid + 1, _tag), 0, 160 + i * 58, _tc,
                        right_x=548)
            if not p.get("host") and (g.net_role == "host" or int(p.get("id", -1)) == int(g.net_you)):
                if self._nbtn(556, 150 + i * 58, 34, 42, "<", "lb_tm_%d" % int(p.get("id", 0)),
                              color=(36, 44, 58), big=False):
                    self._net_change_team(int(p.get("id", 0)), -1)
                if self._nbtn(592, 150 + i * 58, 34, 42, ">", "lb_tp_%d" % int(p.get("id", 0)),
                              color=(36, 44, 58), big=False):
                    self._net_change_team(int(p.get("id", 0)), +1)
        if g.net_role == "host":
            if self._nbtn(40, 470, 190, 44, "队伍数：%d" % _teams, "lb_teams", big=False):
                g.net_host_set_teams((_teams % 4) + 1)
        self._npanel(664, 108, 588, 400)
        self._net_chat_panel(664, 108, 588, 400)
        _wn = g.net_cfg.get("weapon") or "步枪"
        _cn = g.net_cfg.get("character") or "幸存者"
        self._ntext("配装：%s / %s" % (_wn, _cn), 30, 556, (160, 200, 220))
        # v2.10.5：大厅把本局模式显示出来（房主可点着切换）
        try:
            from zombie_pkg.mix_net import NET_MODES as _MODES
            _mlabel = dict(_MODES)
        except Exception:
            _mlabel = {"timed": "限时", "endless": "无尽", "story": "故事"}
        _mode_now = str(g.net_cfg.get("mode", "timed") or "timed")
        if g.net_role == "host":
            if self._nbtn(240, 470, 190, 44, "模式：%s" % _mlabel.get(_mode_now, _mode_now),
                          "lb_mode", big=False):
                _keys = ["timed", "endless", "story"]
                _next = _keys[(_keys.index(_mode_now) + 1) % len(_keys)] if _mode_now in _keys else "timed"
                g.net_host_set_mode(_next)
        else:
            self._ntext("模式：%s" % _mlabel.get(_mode_now, _mode_now), 240, 482, (210, 190, 150))
        # v2.10.3：把主机选定的地图明示出来（之前只写进协议，界面上看不到，
        # 玩家选完地图毫无反馈，也分不清到底有没有生效）
        try:
            from zombie_pkg.mix_net import NET_MAPS
            from config import MAP_CONFIGS as _MC
            _mi = int(_rmeta.get("map", _lob.get("map", g.net_cfg.get("map", 0))) or 0)
            _mk = NET_MAPS[min(len(NET_MAPS) - 1, max(0, _mi))]
            _mname = (_MC.get(_mk) or {}).get("name") or str(_mk)
        except Exception:
            _mname = ""
        if _mname:
            self._ntext("地图：%s" % _mname, 30, 528, (210, 190, 150))
        if g.net_role == "host":
            if self._nbtn(DW - 420, DH - 92, 220, 56, "开始游戏", "lb_start",
                          color=(36, 130, 90)):
                if not g.net_host_start():
                    g.net_toast(g.net_error or "还有玩家未准备", 3)
        else:
            _me = next((p for p in self._net_lobby_players()
                        if int(p.get("id", -1)) == int(g.net_you)), {})
            _ready = bool(_me.get("ready"))
            if self._nbtn(DW - 420, DH - 92, 220, 56,
                          "取消准备" if _ready else "准备", "lb_ready",
                          color=(70, 70, 80) if _ready else (36, 130, 90)):
                if g.net_client is not None:
                    g.net_client.send({"cmd": "ready", "ready": not _ready})
        if self._nbtn(DW - 160, DH - 92, 130, 56, "离开", "lb_leave", color=(110, 50, 50)):
            self._net_blur()
            g.net_leave_session()
            g.state = GameState.NET_ROOM_LIST
        self._net_keyboard()
        self._net_blur_if_outside()
        self._draw_net_toast()

    def _net_change_team(self, pid, delta):
        g = self.game
        _teams = max(1, int(getattr(g, "net_team_count", 0) or g.net_cfg.get("teams", 2) or 2))
        if g.net_role == "host" and g.net_server is not None:
            for p in g.net_server.players.values():
                if int(p.get("id", -1)) == pid:
                    p["team"] = (int(p.get("team", 0) or 0) + delta) % _teams
                    g.net_server.broadcast_lobby()
                    g.net_lobby = g.net_server.lobby_payload()
                    return
        elif int(pid) == int(g.net_you) and g.net_client is not None:
            g.net_my_team = (int(getattr(g, "net_my_team", 0) or 0) + delta) % _teams
            g.net_client.send({"cmd": "team", "team": g.net_my_team})

    # ==================================================================
    # 聊天面板（大厅 / 局内共用；设计坐标）
    # ==================================================================
    def _net_chat_panel(self, x, y, w, h, in_game=False):
        g = self.game
        self._ntext("聊天", x + 14, y + 8, (150, 162, 180))
        _area = self._nrect(x + 10, y + 36, w - 20, h - 130)
        pygame.draw.rect(self.screen, (16, 19, 25), _area, border_radius=self._n(8))
        _scroll = int(getattr(g, "net_chat_scroll", 0) or 0)
        _wrapped = []
        _char_w = max(8, self._nfont().size("汉")[0])
        _max_chars = max(6, int((w - 40) / max(1, _char_w)))
        for m in list(getattr(g, "net_chat_log", []) or []):
            _prefix = "" if m.get("system") else ("%s：" % m.get("name", "玩家"))
            _txt = _prefix + str(m.get("text", ""))
            _col = (150, 200, 180) if m.get("system") else WHITE
            while _txt:
                _wrapped.append((_txt[:_max_chars], _col))
                _txt = _txt[_max_chars:]
        _line_h = 26
        _max_lines = max(1, (h - 140) // _line_h)
        _start = max(0, len(_wrapped) - _max_lines + _scroll)
        for i, (txt, col) in enumerate(_wrapped[_start:_start + _max_lines]):
            self._ntext(txt, x + 16, y + 42 + i * _line_h, col)
        for ev in list(getattr(g, "all_events", []) or []):
            if getattr(ev, "type", None) == pygame.MOUSEWHEEL:
                g.net_chat_scroll = max(0, min(max(0, len(_wrapped) - _max_lines),
                                               g.net_chat_scroll - getattr(ev, "y", 0) * 2))
        self._nfield(x + 14, y + h - 92, w - 130, "", "chat", "输入聊天内容…")
        if self._nbtn(x + w - 108, y + h - 88, 88, 44, "发送", "chat_send",
                      color=(36, 110, 150), big=False):
            _txt = str(getattr(g, "net_chat_draft", "") or "").strip()
            g.net_send_chat(_txt)
            g.net_chat_draft = ""
            # 发完收起输入法/键盘并失焦，让 WASD/技能热键立刻恢复
            if in_game:
                self._net_blur()

    # ==================================================================
    # 5) 选武器 / 角色（30 秒）
    # ==================================================================
    def _draw_net_loadout(self):
        """v2.10.2：复用同屏双人的分阶段选择界面（只选自己的）。

        旧版是自绘的 5 武器 + 4 角色小按钮，和项目里的选择列表完全不同
        （武器/角色数量、解锁状态、详情、滚动都对不上）。现在直接走
        `_draw_setup_pages()` 的同一套列表与流程：先武器、再角色，
        "下一步"= 切换步骤，"确定开战"= 提交配装给主机。
        """
        g = self.game
        self.net_text_pump()
        if self._draw_setup_pages():
            self._net_blur_if_outside()
            self._draw_net_toast()
            return
        # 兜底（理论上不会走到）：回大厅
        self._npage("选择武器与角色", "全部玩家选完即开战")
        self._ntext("选择界面不可用，正在返回大厅…", 0, 300, NET_WARN,
                    center_x=DW // 2)
        if self._nbtn(DW - 160, DH - 92, 130, 56, "返回", "lo_back", color=(110, 50, 50)):
            g.state = GameState.NET_LOBBY

    # ==================================================================
    # 6) 局内聊天按钮 + 聊天页
    # ==================================================================
    def _draw_net_hud(self):
        g = self.game
        if getattr(g, "net_role", None) is None:
            return
        # v2.10.4：局内聊天框同样要吃 TEXTINPUT/退格/回车。
        # 旧版只有大厅和选人页调 net_text_pump()，局内键入了半天
        # net_chat_draft 一直是空字符串，点"发送"发出去的是空串 → 表现为
        # "游戏里发不出消息"。
        self.net_text_pump()
        # 局内聊天页：同样需要本帧抬起点来判定失焦
        self._net_field_rects = []
        self._net_collect_taps()
        _recent = [m for m in (g.net_chat_log or []) if not m.get("system")][-4:]
        _ry = 120
        for m in _recent:
            _txt = "%s：%s" % (m.get("name", ""), m.get("text", ""))
            _surf = self._nfont().render(_txt, True, (220, 230, 240))
            _bg = pygame.Surface((_surf.get_width() + self._n(12),
                                  _surf.get_height() + self._n(4)), pygame.SRCALPHA)
            _bg.fill((10, 12, 16, 150))
            self.screen.blit(_bg, (self._n(24), self._n(_ry) - self._n(2)))
            self.screen.blit(_surf, (self._n(30), self._n(_ry)))
            _ry += 24
        if not getattr(g, "net_chat_open", False):
            if self._nbtn(DW - 130, 22, 100, 44, "聊天", "hud_chat",
                          color=(34, 62, 88), big=False):
                g.net_chat_open = True
                self._net_blur()
            return
        _dim = pygame.Surface((self.screen.get_width(), self.screen.get_height()),
                              pygame.SRCALPHA)
        _dim.fill((0, 0, 0, 120))
        self.screen.blit(_dim, (0, 0))
        self._npanel(40, 60, DW - 80, DH - 120, color=(20, 24, 31))
        surf = self._nfont(title=True).render("联机聊天（游戏继续运行）", True, WHITE)
        self.screen.blit(surf, (self._n(58), self._n(72)))
        if self._nbtn(DW - 160, 72, 100, 42, "返回", "hud_chat_back", big=False):
            g.net_chat_open = False
            self._net_blur()
        self._net_chat_panel(56, 124, DW - 112, DH - 200, in_game=True)
        self._net_keyboard()
        self._net_blur_if_outside()

    # ==================================================================
    # 提示条
    # ==================================================================
    def _draw_net_toast(self):
        g = self.game
        if getattr(g, "net_notice_timer", 0) <= 0:
            return
        _txt = self._nfont(big=True).render(str(getattr(g, "net_notice", "")), True, (255, 240, 210))
        _bg = pygame.Surface((_txt.get_width() + self._n(40),
                              _txt.get_height() + self._n(24)), pygame.SRCALPHA)
        _bg.fill((30, 24, 18, 225))
        _pos = (self.screen.get_width() // 2 - _bg.get_width() // 2, self._n(100))
        self.screen.blit(_bg, _pos)
        pygame.draw.rect(self.screen, NET_WARN,
                         pygame.Rect(_pos, _bg.get_size()), 1, border_radius=self._n(6))
        self.screen.blit(_txt, (_pos[0] + self._n(20), _pos[1] + self._n(12)))

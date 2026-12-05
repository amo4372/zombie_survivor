# -*- coding: utf-8 -*-
"""网络联机 UI（v2.10.0）

页面：房间列表 / 创建房间 / 加入房间 / 大厅 / 选武器角色 / 局内聊天浮层。
安卓 Pydroid 没有系统软键盘，所以所有输入框都自带一块屏幕键盘（也可用实体键盘）。
"""
import math
import time

import pygame

from config import (GameState, WHITE, GRAY, BLACK, GREEN, RED, YELLOW,
                    ORANGE, BLUE)

NET_ACCENT = (90, 200, 255)
NET_PANEL = (22, 26, 34)
NET_PANEL2 = (32, 38, 48)
NET_INPUT = (14, 17, 22)
NET_OK = (86, 200, 130)
NET_WARN = (255, 176, 72)


class NetUiMixin:

    # ==================================================================
    # 基础绘制小工具
    # ==================================================================
    def _nscale(self):
        return getattr(self.game, "scale", 1.0)

    def _nsw(self):
        return getattr(self.game, "scaled_width", 1280)

    def _nsh(self):
        return getattr(self.game, "scaled_height", 720)

    def _nfont(self, big=False, title=False):
        g = self.game
        if title:
            return getattr(g, "font_title", g.font_large)
        return g.font_large if big else g.font_small

    def _nrect(self, x, y, w, h):
        s = self._nscale()
        return pygame.Rect(int(x * s), int(y * s), int(w * s), int(h * s))

    def _nbtn(self, rect, label, key, font=None, color=NET_PANEL2, text_color=WHITE,
              enabled=True, radius=10):
        """画按钮并返回本帧是否被点击（鼠标 + 触控统一）。"""
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        hover = rect.collidepoint(mouse_pos)
        _bg = color
        if not enabled:
            _bg = (40, 44, 50)
        elif hover:
            _bg = tuple(min(255, c + 25) for c in _bg)
        pygame.draw.rect(self.screen, _bg, rect, border_radius=radius)
        pygame.draw.rect(self.screen, (70, 80, 96) if enabled else (56, 60, 66),
                         rect, 1, border_radius=radius)
        f = font or self._nfont(big=True)
        txt = f.render(str(label), True, text_color if enabled else (120, 124, 132))
        self.screen.blit(txt, txt.get_rect(center=rect.center))
        if not enabled:
            return False
        return self._clicked(rect, mouse_pos, mouse_pressed,
                             self.game.touch_events, "net_%s" % key)

    def _ntext(self, rect, text, font=None, color=WHITE, center=False, right=False):
        f = font or self._nfont()
        surf = f.render(str(text), True, color)
        if center:
            self.screen.blit(surf, surf.get_rect(center=rect.center))
        elif right:
            self.screen.blit(surf, surf.get_rect(midright=rect.midright))
        else:
            self.screen.blit(surf, (rect.x + int(8 * self._nscale()), rect.centery - surf.get_height() // 2))
        return surf.get_width()

    def _npage(self, title, subtitle=""):
        self.screen.fill((12, 14, 19))
        # 顶部渐层装饰
        _h = int(96 * self._nscale())
        _band = pygame.Surface((self._nsw(), _h), pygame.SRCALPHA)
        for i in range(_h):
            _band.fill((24, 34, 52, max(0, 150 - int(i * 150 / max(1, _h)))),
                       (0, i, self._nsw(), 1))
        self.screen.blit(_band, (0, 0))
        _t = self._nfont(title=True).render(str(title), True, WHITE)
        self.screen.blit(_t, (int(28 * self._nscale()), int(22 * self._nscale())))
        if subtitle:
            _s = self._nfont().render(str(subtitle), True, (150, 162, 180))
            self.screen.blit(_s, (int(30 * self._nscale()),
                                  int((22 * self._nscale()) + _t.get_height() + int(6 * self._nscale()))))

    def _npanel(self, rect, color=NET_PANEL, border=(52, 62, 78)):
        pygame.draw.rect(self.screen, color, rect, border_radius=14)
        pygame.draw.rect(self.screen, border, rect, 1, border_radius=14)

    # ==================================================================
    # 文本输入：字段 + 屏幕键盘
    # ==================================================================
    def _net_field_value(self, fkey):
        g = self.game
        if fkey == "chat":
            return getattr(g, "net_chat_draft", "")
        return str(g.net_cfg.get(fkey, ""))

    def _net_set_field_value(self, fkey, text):
        g = self.game
        if fkey == "chat":
            g.net_chat_draft = text[:120]
        else:
            g.net_cfg[fkey] = text

    NET_FIELD_LIMITS = {
        "room_name": 18, "player_name": 12, "password": 16,
        "join_ip": 32, "join_password": 16, "chat": 120,
    }

    def _net_key_suffix(self, fkey):
        return {"port": "port", "join_port": "join_port"}.get(fkey, fkey)

    def net_text_pump(self):
        """每帧处理键盘输入（物理键盘 + 屏幕键盘共用同一份编辑逻辑）。"""
        g = self.game
        fkey = getattr(g, "net_field", None)
        if not fkey:
            return
        limit = self.NET_FIELD_LIMITS.get(fkey, 24)
        for ev in list(getattr(g, "all_events", []) or []):
            _t = getattr(ev, "type", None)
            if _t == pygame.TEXTINPUT:
                _c = str(getattr(ev, "text", "") or "")
                if _c and _c.isprintable():
                    self._net_append(fkey, _c, limit)
            elif _t == pygame.KEYDOWN:
                if ev.key == pygame.K_BACKSPACE:
                    self._net_backspace(fkey)
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._net_submit_field(fkey)
                elif ev.key == pygame.K_ESCAPE:
                    g.net_field = None
                elif ev.key == pygame.K_TAB:
                    g.net_field = None
                else:
                    _u = getattr(ev, "unicode", "") or ""
                    if _u and _u.isprintable():
                        self._net_append(fkey, _u, limit)

    def _net_append(self, fkey, ch, limit):
        cur = self._net_field_value(fkey)
        if fkey in ("port", "join_port"):
            if not ch.isdigit():
                return
            if len(cur) >= 5:
                return
        if len(cur) >= limit:
            return
        self._net_set_field_value(fkey, cur + ch)

    def _net_backspace(self, fkey):
        cur = self._net_field_value(fkey)
        self._net_set_field_value(fkey, cur[:-1])

    def _net_submit_field(self, fkey):
        g = self.game
        if fkey == "chat":
            g.net_send_chat(g.net_chat_draft)
            g.net_chat_draft = ""
            return
        g.net_field = None
        if fkey == "join_ip" or fkey == "join_port" or fkey == "join_password":
            g.net_join_room()

    def _net_field(self, x, y, w, label, fkey, hint="", secret=False, numeric=False):
        """x/y/w 是已缩放的屏幕坐标；高度按 scale 计算。"""
        g = self.game
        _s = self._nscale()
        rect = pygame.Rect(int(x), int(y), int(w), int(52 * _s))
        pygame.draw.rect(self.screen, NET_INPUT, rect, border_radius=10)
        _focus = (getattr(g, "net_field", None) == fkey)
        pygame.draw.rect(self.screen, NET_ACCENT if _focus else (58, 68, 84),
                         rect, 2 if _focus else 1, border_radius=10)
        _lf = self._nfont()
        _lab = _lf.render(label, True, (140, 152, 170))
        self.screen.blit(_lab, (rect.x + int(10 * self._nscale()),
                                rect.y - _lab.get_height() - int(2 * self._nscale())))
        val = self._net_field_value(fkey)
        disp = ("*" * len(val)) if secret else val
        if not disp and hint:
            _h = self._nfont().render(hint, True, (92, 100, 114))
            self.screen.blit(_h, (rect.x + int(12 * self._nscale()),
                                  rect.centery - _h.get_height() // 2))
        else:
            _v = self._nfont(big=True).render(disp, True, WHITE)
            self.screen.blit(_v, (rect.x + int(12 * self._nscale()),
                                  rect.centery - _v.get_height() // 2))
        # 光标
        if _focus and int(time.time() * 2) % 2 == 0:
            _w = self._nfont(big=True).size(disp)[0]
            _cx = rect.x + int(14 * self._nscale()) + _w
            pygame.draw.line(self.screen, NET_ACCENT,
                             (_cx, rect.y + int(12 * self._nscale())),
                             (_cx, rect.y + rect.height - int(12 * self._nscale())), 2)
        mouse_pos = pygame.mouse.get_pos()
        if self._clicked(rect, mouse_pos, pygame.mouse.get_pressed(),
                         g.touch_events, "netf_%s" % fkey):
            g.net_field = fkey
            g.net_kb_open = True
            try:
                pygame.key.start_text_input()
            except Exception:
                pass
        return val

    _KB_ROWS = [
        ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
        ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
        ["a", "s", "d", "f", "g", "h", "j", "k", "l", "-"],
        ["⇧", "z", "x", "c", "v", "b", "n", "m", ".", "@"],
        ["空格", ":", "⌫", "完成"],
    ]

    def _net_keyboard(self):
        """屏幕键盘：打开时占屏幕下半部分，点空白自动关闭。"""
        g = self.game
        if not getattr(g, "net_kb_open", False) or not getattr(g, "net_field", None):
            return
        s = self._nscale()
        sw, sh = self._nsw(), self._nsh()
        _kh = int(300 * s)
        _y0 = sh - _kh
        _panel = pygame.Surface((sw, _kh), pygame.SRCALPHA)
        _panel.fill((10, 12, 16, 235))
        self.screen.blit(_panel, (0, _y0))
        pygame.draw.line(self.screen, (58, 68, 84), (0, _y0), (sw, _y0), 1)
        _row_h = int(52 * s)
        _gap = int(6 * s)
        for ri, row in enumerate(self._KB_ROWS):
            _ry = _y0 + int(10 * s) + ri * (_row_h + _gap)
            _n = len(row)
            _kw = int((sw - int(24 * s) - _gap * (_n - 1)) / _n)
            for ci, k in enumerate(row):
                _kx = int(12 * s) + ci * (_kw + _gap)
                if k == "空格":
                    _w = _kw * 3 + _gap * 2
                elif k in ("完成",):
                    _w = _kw * 2 + _gap
                elif k == "⌫":
                    _w = _kw * 2 + _gap
                else:
                    _w = _kw
                rect = pygame.Rect(_kx, _ry, _w, _row_h)
                if k == "空格":
                    _nx = int(12 * s) + 4 * (_kw + _gap)
                    rect = pygame.Rect(_nx, _ry, _kw * 3 + _gap * 2, _row_h)
                pygame.draw.rect(self.screen, (38, 44, 56), rect, border_radius=8)
                pygame.draw.rect(self.screen, (60, 70, 86), rect, 1, border_radius=8)
                _f = self._nfont()
                _lab = _f.render(k, True, WHITE)
                self.screen.blit(_lab, _lab.get_rect(center=rect.center))
                if self._clicked(rect, pygame.mouse.get_pos(), pygame.mouse.get_pressed(),
                                 g.touch_events, "netk_%d_%d" % (ri, ci)):
                    if k == "⌫":
                        self._net_backspace(g.net_field)
                    elif k == "完成":
                        self._net_submit_field(g.net_field)
                        g.net_kb_open = False
                    elif k == "⇧":
                        g.net_kb_shift = not getattr(g, "net_kb_shift", False)
                    elif k == "空格":
                        self._net_append(g.net_field, " ", self.NET_FIELD_LIMITS.get(g.net_field, 24))
                    else:
                        _c = k.upper() if getattr(g, "net_kb_shift", False) else k
                        self._net_append(g.net_field, _c, self.NET_FIELD_LIMITS.get(g.net_field, 24))

    # ==================================================================
    # 1) 房间列表
    # ==================================================================
    def _draw_net_room_list(self):
        g = self.game
        g.net_start_browsing()
        g.net_refresh_rooms()
        self.net_text_pump()
        self._npage("网络联机", "同一 Wi-Fi 下自动发现；跨网/热点请手动填 IP")
        s = self._nscale()
        _top = int(112 * s)
        if self._nbtn(self._nrect(28, 112, 180, 52), "创建房间", "rl_create", color=(36, 96, 150)):
            g.state = GameState.NET_CREATE_ROOM
        if self._nbtn(self._nrect(220, 112, 180, 52), "加入房间", "rl_join"):
            g.state = GameState.NET_JOIN_ROOM
        if self._nbtn(self._nrect(412, 112, 140, 52), "刷新", "rl_refresh"):
            g.net_refresh_rooms()
        if self._nbtn(self._nrect(self._nsw() - int(150 * s), 112, 120, 52), "返回", "rl_back"):
            g.net_leave_session(quiet=True)
            g.state = GameState.MULTIPLAYER_SELECT

        _list = pygame.Rect(int(28 * s), int(184 * s),
                            self._nsw() - int(56 * s), self._nsh() - int(280 * s))
        self._npanel(_list)
        _rooms = list(getattr(g, "net_rooms", []) or [])
        _f = self._nfont()
        if not _rooms:
            _tip = self._nfont(big=True).render("暂未发现局域网房间", True, (150, 162, 180))
            self.screen.blit(_tip, _tip.get_rect(center=(_list.centerx, _list.y + int(70 * s))))
            _tip2 = _f.render("可以让房主先创建房间；或点「加入房间」手动输入 IP 与端口", True, (110, 120, 136))
            self.screen.blit(_tip2, _tip2.get_rect(center=(_list.centerx, _list.y + int(112 * s))))
        else:
            _row_h = int(74 * s)
            _max_rows = max(1, (_list.height - int(20 * s)) // _row_h)
            _sel = int(getattr(g, "net_room_sel", 0) or 0)
            for i, r in enumerate(_rooms[:_max_rows]):
                _rr = pygame.Rect(_list.x + int(12 * s), _list.y + int(10 * s) + i * _row_h,
                                  _list.width - int(24 * s), _row_h - int(8 * s))
                _is_sel = (i == _sel)
                pygame.draw.rect(self.screen, (40, 66, 92) if _is_sel else (26, 31, 40),
                                 _rr, border_radius=10)
                _nm = self._nfont(big=True).render(str(r.get("name", "房间")), True, WHITE)
                self.screen.blit(_nm, (_rr.x + int(12 * s), _rr.y + int(8 * s)))
                _sub = "%s:%d · %d/%d 人 · %d 队%s" % (
                    r.get("ip", "?"), int(r.get("port", 0) or 0),
                    int(r.get("players", 0) or 0), int(r.get("max", 8) or 8),
                    int(r.get("teams", 1) or 1),
                    " · 有密码" if r.get("locked") else "")
                _sd = _f.render(_sub, True, (150, 162, 180))
                self.screen.blit(_sd, (_rr.x + int(12 * s), _rr.y + int(36 * s)))
                _join = pygame.Rect(_rr.right - int(110 * s), _rr.y + int(12 * s),
                                    int(96 * s), _rr.height - int(24 * s))
                if self._nbtn(_join, "加入", "rl_join_%d" % i, font=_f, color=(36, 96, 150)):
                    g.net_cfg["join_ip"] = str(r.get("ip", ""))
                    g.net_cfg["join_port"] = int(r.get("port", 0) or 0)
                    g.net_room_sel = i
                    if r.get("locked"):
                        g.state = GameState.NET_JOIN_ROOM
                    else:
                        if not g.net_join_room():
                            g.net_toast(g.net_error or "加入失败", 3)
        # 本机信息
        _ip = getattr(g, "net_local_ip", "0.0.0.0")
        _info = _f.render("本机 IP：%s（创建房间后把这个地址给队友）" % _ip, True, (130, 200, 170))
        self.screen.blit(_info, (int(30 * s), self._nsh() - int(96 * s)))
        if self._nbtn(self._nrect(self._nsw() - int(220 * s), self._nsh() - int(112 * s),
                                  190, 52), "手动加入", "rl_manual"):
            g.state = GameState.NET_JOIN_ROOM
        self._net_keyboard()

    # ==================================================================
    # 2) 创建房间
    # ==================================================================
    def _draw_net_create_room(self):
        g = self.game
        self.net_text_pump()
        self._npage("创建房间", "房主跑主机；改端口留给同一台设备开多个房间用")
        s = self._nscale()
        _x = int(40 * s)
        _w = int(430 * s)
        _y = int(150 * s)
        _gap = int(84 * s)
        self._net_field(40 * s, _y, 430 * s, "房间名（会显示在局域网列表）", "room_name", "我的房间")
        self._net_field(40 * s, _y + _gap, 200 * s, "监听端口", "port", "47778", numeric=True)
        self._net_field(300 * s, _y + _gap, 430 * s, "房间密码（可留空）", "password", "可留空", secret=True)
        self._net_field(40 * s, _y + _gap * 2, 430 * s, "你的名字", "player_name", "房主")
        self._net_field(40 * s, _y + _gap * 3, 200 * s, "最大人数", "max_players", "8", numeric=True)
        # 队伍数
        _ty = _y + _gap * 3 + int(92 * s)
        _lf = self._nfont()
        self.screen.blit(_lf.render("队伍数（N 队，每队可多名玩家）", True, (140, 152, 170)),
                         (int(40 * s), _ty - int(22 * s)))
        if self._nbtn(self._nrect(40, _ty, 60, 48), "-", "cr_tm", font=self._nfont(big=True)):
            g.net_cfg["teams"] = max(1, int(g.net_cfg.get("teams", 2)) - 1)
        _tn = self._nfont(big=True).render("%d 队" % int(g.net_cfg.get("teams", 2)), True, WHITE)
        self.screen.blit(_tn, (int(112 * s), _ty + int(10 * s)))
        if self._nbtn(self._nrect(220, _ty, 60, 48), "+", "cr_tp", font=self._nfont(big=True)):
            g.net_cfg["teams"] = min(4, int(g.net_cfg.get("teams", 2)) + 1)
        # 地图
        _my = _ty + int(76 * s)
        self.screen.blit(_lf.render("地图", True, (140, 152, 170)), (int(40 * s), _my - int(22 * s)))
        from zombie_pkg.mix_net import NET_MAPS
        _map_names = {0: "学校", 1: "街道", 2: "市中心", 3: "郊区", 4: "核电站"}
        _mi = int(g.net_cfg.get("map", 0) or 0) % len(NET_MAPS)
        if self._nbtn(self._nrect(40, _my, 260, 48), "地图：%s" % _map_names.get(_mi, "学校"), "cr_map"):
            g.net_cfg["map"] = (_mi + 1) % len(NET_MAPS)
        for i, nm in enumerate(["学校", "街道", "市中心", "郊区", "核电站"]):
            _mr = self._nrect(320 + i * 100, _my, 92, 48)
            _sel = (i == _mi)
            if self._nbtn(_mr, nm, "cr_map_%d" % i, font=self._nfont(),
                          color=(36, 96, 150) if _sel else NET_PANEL2):
                g.net_cfg["map"] = i
        # 操作
        _by = self._nsh() - int(110 * s)
        if self._nbtn(self._nrect(40, _by, 240, 60), "创建并进入大厅", "cr_ok",
                      color=(36, 116, 160)):
            g.state = GameState.NET_LOBBY
            if not g.net_create_room():
                g.net_toast(g.net_error or "创建失败（端口被占用？）", 4)
                g.state = GameState.NET_CREATE_ROOM
        if self._nbtn(self._nrect(self._nsw() - int(170 * s), _by, 140, 60), "返回", "cr_back"):
            g.state = GameState.NET_ROOM_LIST
        self._tip = None
        _hint = self._nfont().render("提示：单人也能开房自己玩；密码留空就是公开房间", True, (130, 200, 170))
        self.screen.blit(_hint, (int(40 * s), self._nsh() - int(150 * s)))
        self._net_keyboard()

    # ==================================================================
    # 3) 加入房间
    # ==================================================================
    def _draw_net_join(self):
        g = self.game
        self.net_text_pump()
        self._npage("加入房间", "向房主索取 IP 与端口；局域网列表点过房间会自动填好")
        s = self._nscale()
        _y = int(170 * s)
        _gap = int(90 * s)
        self._net_field(40 * s, _y, 430 * s, "房间 IP（例如 192.168.1.10）", "join_ip", "192.168.1.10")
        self._net_field(40 * s, _y + _gap, 200 * s, "端口", "join_port", "47778", numeric=True)
        self._net_field(300 * s, _y + _gap, 430 * s, "密码（无密码可留空）", "join_password", "可留空", secret=True)
        self._net_field(40 * s, _y + _gap * 2, 430 * s, "你的名字", "player_name", "玩家")
        _by = _y + _gap * 3 + int(10 * s)
        if self._nbtn(self._nrect(40, _by, 240, 60), "加入", "jn_ok", color=(36, 116, 160)):
            g.state = GameState.NET_LOBBY
            if not g.net_join_room():
                g.net_toast(g.net_error or "加入失败", 4)
                g.state = GameState.NET_JOIN_ROOM
        if self._nbtn(self._nrect(self._nsw() - int(170 * s), self._nsh() - int(110 * s),
                                  140, 60), "返回", "jn_back"):
            g.state = GameState.NET_ROOM_LIST
        # 最近发现的房间快捷填入
        _rooms = list(getattr(g, "net_rooms", []) or [])
        if _rooms:
            _lf = self._nfont()
            self.screen.blit(_lf.render("附近的房间（点击填入）", True, (140, 152, 170)),
                             (int(40 * s), int(560 * s)))
            for i, r in enumerate(_rooms[:3]):
                _rr = self._nrect(40, 590 + i * 52, 430, 44)
                _label = "%s · %s:%d%s" % (r.get("name", "房间"), r.get("ip", ""),
                                           int(r.get("port", 0) or 0),
                                           " · 有密码" if r.get("locked") else "")
                if self._nbtn(_rr, _label, "jn_pick_%d" % i, font=self._nfont(),
                              color=(28, 40, 54)):
                    g.net_cfg["join_ip"] = str(r.get("ip", ""))
                    g.net_cfg["join_port"] = int(r.get("port", 0) or 0)
        self._net_keyboard()

    # ==================================================================
    # 4) 大厅
    # ==================================================================
    def _net_lobby_players(self):
        g = self.game
        _lob = getattr(g, "net_lobby", {}) or {}
        return list(_lob.get("players", []) or [])

    def _draw_net_lobby(self):
        g = self.game
        self.net_text_pump()
        _lob = getattr(g, "net_lobby", {}) or {}
        _rmeta = _lob.get("room", {}) or {}
        _rname = str(_rmeta.get("name") or g.net_cfg.get("room_name") or "房间")
        _ip = str(_rmeta.get("ip") or g.net_local_ip)
        _port = int(_rmeta.get("port", g.net_cfg.get("port", 0)) or 0)
        self._npage("大厅 · %s" % _rname, "房主 %s:%d · 端口需一致（路由器要放行 TCP）" % (_ip, _port))
        s = self._nscale()
        sw, sh = self._nsw(), self._nsh()
        # 玩家列表
        _pl = pygame.Rect(int(28 * s), int(112 * s), int(sw * 0.52), int(sh * 0.46))
        self._npanel(_pl)
        _f = self._nfont()
        self.screen.blit(_f.render("玩家（%d）" % len(self._net_lobby_players()), True, (150, 162, 180)),
                         (_pl.x + int(14 * s), _pl.y + int(10 * s)))
        _teams = int(_lob.get("teams") or getattr(g, "net_team_count", 0)
                     or g.net_cfg.get("teams", 2) or 2)
        _colors = [(90, 200, 255), (255, 170, 80), (150, 255, 120), (230, 130, 255)]
        _rows = self._net_lobby_players()
        _rh = int(56 * s)
        for i, p in enumerate(_rows[:8]):
            _rr = pygame.Rect(_pl.x + int(12 * s), _pl.y + int(38 * s) + i * _rh,
                              _pl.width - int(24 * s), _rh - int(6 * s))
            _tid = int(p.get("team", 0) or 0) % len(_colors)
            pygame.draw.rect(self.screen, (28, 33, 42), _rr, border_radius=9)
            pygame.draw.rect(self.screen, _colors[_tid], _rr, 1, border_radius=9)
            _nm = self._nfont(big=True).render(str(p.get("name", "玩家")), True, WHITE)
            self.screen.blit(_nm, (_rr.x + int(12 * s), _rr.centery - _nm.get_height() // 2))
            _tag = "房主" if p.get("host") else ("已准备" if p.get("ready") else ("选人中" if p.get("selected") else "未准备"))
            _tc = NET_WARN if p.get("host") else (NET_OK if p.get("ready") else (140, 150, 165))
            _ts = _f.render("队伍 %d · %s" % (_tid + 1, _tag), True, _tc)
            self.screen.blit(_ts, (_rr.right - _ts.get_width() - int(12 * s),
                                   _rr.centery - _ts.get_height() // 2))
            # 房主可改队伍 / 客户端可自己换队
            if not p.get("host"):
                _tl = pygame.Rect(_rr.right - int(194 * s), _rr.y + int(8 * s), int(34 * s), _rr.height - int(16 * s))
                if self.game.net_role == "host" or int(p.get("id", -1)) == int(g.net_you):
                    if self._nbtn(_tl, "◀", "lb_tm_%d" % int(p.get("id", 0)), font=_f, color=(36, 44, 58)):
                        self._net_change_team(int(p.get("id", 0)), -1)
                    _tr = pygame.Rect(_rr.right - int(46 * s), _rr.y + int(8 * s), int(34 * s), _rr.height - int(16 * s))
                    if self._nbtn(_tr, "▶", "lb_tp_%d" % int(p.get("id", 0)), font=_f, color=(36, 44, 58)):
                        self._net_change_team(int(p.get("id", 0)), +1)
        # 房主：队伍数与开始
        if g.net_role == "host":
            if self._nbtn(self._nrect(30, 470, 160, 46), "队伍数：%d" % _teams, "lb_teams"):
                g.net_host_set_teams((_teams % 4) + 1)
        # 右侧聊天
        _cp = pygame.Rect(int(sw * 0.57), int(112 * s), int(sw * 0.41), sh - int(112 * s) - int(120 * s))
        self._npanel(_cp)
        self._net_chat_panel(_cp, lobby=True)
        # 底部：配装 + 准备/开始 + 离开
        _by = sh - int(104 * s)
        _wn = g.net_cfg.get("weapon") or "步枪"
        _cn = g.net_cfg.get("character") or "幸存者"
        self.screen.blit(_f.render("配装：%s / %s" % (_wn, _cn), True, (160, 200, 220)),
                         (int(30 * s), _by + int(16 * s)))
        if g.net_role == "host":
            if self._nbtn(self._nrect(sw - int(360 * s), _by, 200, 56), "开始游戏", "lb_start",
                          color=(36, 130, 90)):
                if not g.net_host_start():
                    g.net_toast(g.net_error or "还有玩家未准备", 3)
        else:
            _me = {}
            for p in self._net_lobby_players():
                if int(p.get("id", -1)) == int(g.net_you):
                    _me = p
            _ready = bool(_me.get("ready"))
            if self._nbtn(self._nrect(sw - int(360 * s), _by, 200, 56),
                          "取消准备" if _ready else "准备", "lb_ready",
                          color=(70, 70, 80) if _ready else (36, 130, 90)):
                if g.net_client is not None:
                    g.net_client.send({"cmd": "ready", "ready": not _ready})
        if self._nbtn(self._nrect(sw - int(148 * s), _by, 120, 56), "离开", "lb_leave",
                      color=(110, 50, 50)):
            g.net_leave_session()
            g.state = GameState.NET_ROOM_LIST
        self._net_keyboard()

    def _net_change_team(self, pid, delta):
        g = self.game
        _teams = max(1, int(g.net_team_count or g.net_cfg.get("teams", 2) or 2))
        if g.net_role == "host" and g.net_server is not None:
            for p in g.net_server.players.values():
                if int(p.get("id", -1)) == pid:
                    p["team"] = (int(p.get("team", 0) or 0) + delta) % _teams
                    g.net_server.broadcast_lobby()
                    g.net_lobby = g.net_server.lobby_payload()
                    return
        elif int(pid) == int(g.net_you) and g.net_client is not None:
            _cur = int(getattr(g, "net_my_team", 0) or 0)
            g.net_my_team = (_cur + delta) % _teams
            if g.net_client is not None:
                g.net_client.send({"cmd": "team", "team": g.net_my_team})

    # ==================================================================
    # 聊天面板（大厅与局内共用）
    # ==================================================================
    def _net_chat_panel(self, rect, lobby=False):
        g = self.game
        s = self._nscale()
        _f = self._nfont()
        _title = _f.render("聊天", True, (150, 162, 180))
        self.screen.blit(_title, (rect.x + int(14 * s), rect.y + int(10 * s)))
        _log = list(getattr(g, "net_chat_log", []) or [])
        _line_h = int(26 * s)
        _area = pygame.Rect(rect.x + int(10 * s), rect.y + int(38 * s),
                            rect.width - int(20 * s), rect.height - int(126 * s))
        pygame.draw.rect(self.screen, (16, 19, 25), _area, border_radius=8)
        _scroll = int(getattr(g, "net_chat_scroll", 0) or 0)
        _lines = []
        for m in _log:
            _prefix = "" if m.get("system") else ("%s：" % m.get("name", "玩家"))
            _lines.append((_prefix + str(m.get("text", "")),
                           (150, 200, 180) if m.get("system") else WHITE))
        # 自动换行（按像素宽度粗切）
        _wrapped = []
        for txt, col in _lines:
            _max = max(8, int(_area.width / max(1, self._nfont().size("汉")[0]))
                       if self._nfont().size("汉")[0] else 26)
            while txt:
                _wrapped.append((txt[:_max], col))
                txt = txt[_max:]
        _max_lines = max(1, _area.height // _line_h)
        _n = len(_wrapped)
        _start = max(0, _n - _max_lines + _scroll)
        _y = _area.y + int(6 * s)
        for txt, col in _wrapped[_start:_start + _max_lines]:
            _surf = _f.render(txt, True, col)
            self.screen.blit(_surf, (_area.x + int(8 * s), _y))
            _y += _line_h
        # 滚轮/拖动
        for ev in list(getattr(g, "all_events", []) or []):
            if getattr(ev, "type", None) == pygame.MOUSEWHEEL:
                g.net_chat_scroll = max(0, min(max(0, _n - _max_lines),
                                               g.net_chat_scroll - getattr(ev, "y", 0) * 2))
        # 输入行
        _iy = rect.bottom - int(96 * s)
        self._net_field(rect.x + int(14 * s), _iy, rect.width - int(28 * s),
                        "", "chat", "输入聊天内容…")
        _sy = rect.bottom - int(42 * s)
        if self._nbtn(pygame.Rect(rect.right - int(96 * s), _sy, int(84 * s), int(36 * s)),
                      "发送", "chat_send", font=_f, color=(36, 110, 150)):
            g.net_send_chat(getattr(g, "net_chat_draft", ""))
            g.net_chat_draft = ""

    # ==================================================================
    # 5) 选武器 / 角色（30 秒）
    # ==================================================================
    def _draw_net_loadout(self):
        g = self.game
        self.net_text_pump()
        _left = max(0, int(getattr(g, "net_select_left", 0) or 0))
        self._npage("选择武器与角色", "全部玩家选择完毕后开战 · 剩余 %d 秒（超时自动默认）" % _left)
        s = self._nscale()
        sw = self._nsw()
        from zombie_pkg.mix_net import NET_DEFAULT_WEAPONS, NET_DEFAULT_CHARS
        _f = self._nfont()
        _wsel = g.net_cfg.get("weapon") or NET_DEFAULT_WEAPONS[0]
        _csel = g.net_cfg.get("character") or NET_DEFAULT_CHARS[0]
        # 武器
        self.screen.blit(self._nfont(big=True).render("武器", True, (150, 162, 180)),
                         (int(34 * s), int(140 * s)))
        _w = 190
        for i, nm in enumerate(NET_DEFAULT_WEAPONS):
            _rr = self._nrect(34 + i * (_w + 16), 174, _w, 66)
            _sel = (nm == _wsel)
            if self._nbtn(_rr, nm, "lo_w_%d" % i, font=self._nfont(),
                          color=(36, 110, 150) if _sel else NET_PANEL2):
                g.net_cfg["weapon"] = nm
        # 角色
        self.screen.blit(self._nfont(big=True).render("角色", True, (150, 162, 180)),
                         (int(34 * s), int(300 * s)))
        for i, nm in enumerate(NET_DEFAULT_CHARS):
            _rr = self._nrect(34 + i * (_w + 16), 334, _w, 66)
            _sel = (nm == _csel)
            if self._nbtn(_rr, nm, "lo_c_%d" % i, font=self._nfont(),
                          color=(36, 110, 150) if _sel else NET_PANEL2):
                g.net_cfg["character"] = nm
        _by = self._nsh() - int(110 * s)
        if self._nbtn(self._nrect(34, _by, 240, 60), "确定（准备好了）", "lo_ok",
                      color=(36, 130, 90), enabled=not getattr(g, "net_selected", False)):
            g.net_confirm_loadout(g.net_cfg.get("weapon"), g.net_cfg.get("character"))
            g.net_toast("配装已确认，等待其他玩家…", 2)
        if getattr(g, "net_selected", False):
            _t = _f.render("已确认：%s / %s" % (g.net_cfg.get("weapon"), g.net_cfg.get("character")),
                           True, NET_OK)
            self.screen.blit(_t, (int(300 * s), _by + int(20 * s)))
        _left_tip = "倒计时 %ds" % _left
        _lt = _f.render(_left_tip, True, NET_WARN if _left <= 8 else (150, 162, 180))
        self.screen.blit(_lt, (sw - _lt.get_width() - int(34 * s), _by + int(20 * s)))

    # ==================================================================
    # 6) 局内聊天按钮 + 聊天页
    # ==================================================================
    def _draw_net_hud(self):
        """画在 _draw_playing 之上：聊天按钮、最近消息、聊天浮层。"""
        g = self.game
        if getattr(g, "net_role", None) is None:
            return
        s = self._nscale()
        sw, sh = self._nsw(), self._nsh()
        _f = self._nfont()
        # 最近消息（不阻塞）
        _recent = [m for m in (g.net_chat_log or []) if not m.get("system")][-4:]
        _ry = int(120 * s)
        for m in _recent:
            _surf = _f.render("%s：%s" % (m.get("name", ""), m.get("text", "")), True, (220, 230, 240))
            _bg = pygame.Surface((_surf.get_width() + int(12 * s), _surf.get_height() + int(4 * s)),
                                 pygame.SRCALPHA)
            _bg.fill((10, 12, 16, 150))
            self.screen.blit(_bg, (int(24 * s), _ry - int(2 * s)))
            self.screen.blit(_surf, (int(30 * s), _ry))
            _ry += _surf.get_height() + int(6 * s)
        # 聊天按钮（右上，避开暂停按钮）
        _btn = pygame.Rect(sw - int(130 * s), int(22 * s), int(106 * s), int(44 * s))
        if not getattr(g, "net_chat_open", False):
            if self._nbtn(_btn, "聊天", "hud_chat", font=_f, color=(34, 62, 88)):
                g.net_chat_open = True
                g.net_field = None
                g.net_kb_open = False
            return
        # 聊天浮层
        _dim = pygame.Surface((sw, sh), pygame.SRCALPHA)
        _dim.fill((0, 0, 0, 120))
        self.screen.blit(_dim, (0, 0))
        _panel = pygame.Rect(int(40 * s), int(60 * s), sw - int(80 * s), sh - int(120 * s))
        self._npanel(_panel, color=(20, 24, 31))
        _ttl = self._nfont(title=True).render("联机聊天（游戏继续运行）", True, WHITE)
        self.screen.blit(_ttl, (_panel.x + int(16 * s), _panel.y + int(10 * s)))
        if self._nbtn(pygame.Rect(_panel.right - int(120 * s), _panel.y + int(12 * s),
                                  int(100 * s), int(42 * s)), "返回", "hud_chat_back", font=_f):
            g.net_chat_open = False
            g.net_kb_open = False
            g.net_field = None
        _chat_rect = pygame.Rect(_panel.x + int(16 * s), _panel.y + int(64 * s),
                                 _panel.width - int(32 * s), _panel.height - int(80 * s))
        self._net_chat_panel(_chat_rect)
        self._net_keyboard()

    # ==================================================================
    # 提示条
    # ==================================================================
    def _draw_net_toast(self):
        g = self.game
        if getattr(g, "net_notice_timer", 0) <= 0:
            return
        s = self._nscale()
        _txt = self._nfont(big=True).render(str(getattr(g, "net_notice", "")), True, (255, 240, 210))
        _bg = pygame.Surface((_txt.get_width() + int(40 * s), _txt.get_height() + int(24 * s)),
                             pygame.SRCALPHA)
        _bg.fill((30, 24, 18, 225))
        _pos = (self._nsw() // 2 - _bg.get_width() // 2, int(self._nsh() * 0.12))
        self.screen.blit(_bg, _pos)
        pygame.draw.rect(self.screen, NET_WARN, pygame.Rect(_pos, _bg.get_size()), 1, border_radius=6)
        self.screen.blit(_txt, (_pos[0] + int(20 * s), _pos[1] + int(12 * s)))


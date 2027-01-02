# -*- coding: utf-8 -*-
"""NetMixin —— 网络联机（v2.10.0）

架构（主机权威）：
  host  : 唯一跑完整模拟的机器。其它玩家的输入（移动/瞄准/开火/技能）
          由 GameServer 收上来，主机把输入套到对应的 Player 对象上，
          再按 12Hz 广播「玩家 + 僵尸 + 子弹」快照。
  client: 本地跑同一张地图、只负责自己的输入采集与画面渲染；
          `enemies / projectiles / 其它玩家` 每帧用主机快照覆盖，
          僵尸不跑本地 AI（否则会出现两套世界）。
"""
import math
import random
import time

from config import GameState, GameMode, SkillType, MapType
from net import (GameServer, GameClient, RoomAnnouncer, RoomBrowser,
                 DEFAULT_TCP_PORT)
from net.protocol import local_ip

NET_MAPS = [MapType.SCHOOL, MapType.STREET, MapType.DOWNTOWN,
            MapType.SUBURB, MapType.NUCLEAR_PLANT]

# v2.10.3：真实显示名是"突击步枪/轻机枪"，旧值"步枪/机枪"解析不到，
# 会静默退回默认武器。
NET_DEFAULT_WEAPONS = ["手枪", "突击步枪", "霰弹枪", "狙击枪", "轻机枪"]
# v2.10.3：旧值是“医生/士兵/工程师”，而 config.CHARACTERS 里根本没有
# 这三个 key（真实为 医护兵/突击手/铁壁/疾行者/死神），选人页兜底写进去
# 时 apply_character 直接拿不到配置 → 角色永远等于没选。
NET_DEFAULT_CHARS = ["幸存者", "医护兵", "突击手", "疾行者", "铁壁"]

# v2.10.5：房间可选的三种对局模式（键 = 网络协议里的 mode 字符串）
NET_MODES = [("timed", "限时"), ("endless", "无尽"), ("story", "故事")]


class _NetProj:
    """客户端用来渲染主机子弹的轻量对象（只带渲染层需要的字段）。"""
    __slots__ = ("x", "y", "prev_x", "prev_y", "vx", "vy", "color", "size",
                 "alive", "tracer", "tracer_color", "is_laser", "is_flame",
                 "pierce", "damage", "max_range", "traveled")

    def __init__(self, x, y, vx, vy, color=(255, 230, 150), size=3):
        self.x, self.y = float(x), float(y)
        self.prev_x, self.prev_y = float(x), float(y)
        self.vx, self.vy = float(vx), float(vy)
        self.color, self.size = color, size
        self.alive = True
        self.tracer = True
        self.tracer_color = (255, 232, 180)
        self.is_laser = False
        self.is_flame = False
        self.pierce = 1
        self.damage = 1
        self.max_range = 10000
        self.traveled = 0

    def draw(self, screen, camera_x, camera_y, scale=1.0):
        """v2.10.4：补上渲染入口。

        旧版这个镜像子弹只带字段、没有 draw()，渲染层照常遍历
        `game.projectiles` 调 `proj.draw(...)` → 客户端一有主机子弹同步过来
        就直接 `AttributeError: '_NetProj' object has no attribute 'draw'`。
        """
        try:
            import pygame
            px = int((self.x - camera_x) * scale)
            py = int((self.y - camera_y) * scale)
            sw, sh = screen.get_width(), screen.get_height()
            if px < -80 or py < -80 or px > sw + 80 or py > sh + 80:
                return
            s = max(1, int(self.size * scale))
            if self.is_laser:
                pygame.draw.circle(screen, self.color[:3], (px, py), s + 2)
                pygame.draw.circle(screen, (255, 255, 255), (px, py), s)
                return
            if self.tracer:
                tx = int((self.x - self.vx * 0.035 - camera_x) * scale)
                ty = int((self.y - self.vy * 0.035 - camera_y) * scale)
                if (tx, ty) != (px, py):
                    pygame.draw.line(screen, self.tracer_color[:3], (tx, ty), (px, py),
                                     max(1, int(2 * scale)))
            pygame.draw.circle(screen, self.color[:3], (px, py), s)
        except Exception:
            pass


class _NetSkillCard:
    """v2.10.7 客户端卡面代理。

    联机升级选卡是「主机权威」：客户端没有真实的技能树/技能对象，主机只下发
    一份卡面数据（名字/等级/词条/lore/前后对比）。SkillCardSelector 需要的是
    一个带 `get_next_level_desc()` / `get_stat_change_text()` 的鸭子类型对象，
    所以这里做一个只读代理，让它能原样渲染出和单机完全一致的卡页。
    """

    __slots__ = ("name", "description", "current_level", "max_level", "is_active",
                 "icon_color", "level_descriptions", "max_level_bonus", "lore",
                 "type_name")

    def __init__(self, d):
        d = d or {}
        self.name = str(d.get("n", "技能"))
        self.description = str(d.get("d", "") or "")
        self.current_level = int(d.get("lv", 0) or 0)
        self.max_level = int(d.get("mx", 5) or 5)
        self.is_active = bool(d.get("a", False))
        try:
            _c = tuple(d.get("c") or (200, 200, 200))
            self.icon_color = (int(_c[0]), int(_c[1]), int(_c[2]))
        except Exception:
            self.icon_color = (200, 200, 200)
        _lds = {}
        try:
            for k, v in dict(d.get("lds") or {}).items():
                _lds[int(k)] = str(v)
        except Exception:
            _lds = {}
        self.level_descriptions = _lds
        self.max_level_bonus = d.get("mb")
        self.lore = d.get("lr")
        self.type_name = str(d.get("t", "") or "")

    def get_next_level_desc(self):
        _next = int(self.current_level) + 1
        try:
            return self.level_descriptions.get(_next) or ""
        except Exception:
            return ""

    def get_stat_change_text(self):
        """客户端拿不到权威数值表，显示词条前后对比即可（None 表示不显示）。"""
        return None


class _NetGhost:
    """其它玩家在客户端上的替身（渲染层只需要位置/朝向/标签）。"""
    __slots__ = ("x", "y", "tx", "ty", "facing_angle", "team_id", "name", "hp",
                 "max_hp", "alive", "downed", "color", "size", "weapon_name",
                 # v2.10.7：队友镜面护盾（客户端也要看得见别人的盾圈）
                 "mirror_hp", "mirror_max_hp", "mirror_timer", "mirror_level",
                 "mirror_flash",
                 # v2.22.8：救援进度 / 永久死亡（房客端显示队友救人条与阵亡态）
                 "rescue_progress", "permanently_dead",
                 # v2.22.8：倒地两阶段（濒死）与整场一次机会
                 "bleedout", "bleedout_timer", "dying_chance_used")

    def __init__(self, pid, name, team, x, y):
        self.x, self.y = float(x), float(y)
        self.facing_angle = 0.0
        self.team_id = int(team or 0)
        self.name = str(name or ("玩家%d" % pid))
        self.hp, self.max_hp = 100, 100
        self.alive = True
        self.downed = False
        self.rescue_progress = 0.0
        self.permanently_dead = False
        self.bleedout = False
        self.bleedout_timer = 0.0
        self.dying_chance_used = False
        self.color = [(90, 200, 255), (255, 170, 80), (150, 255, 120),
                      (230, 130, 255), (255, 220, 90), (150, 200, 255)][pid % 6]
        self.size = 16
        self.weapon_name = ""
        self.mirror_hp = 0.0
        self.mirror_max_hp = 0.0
        self.mirror_timer = 0.0
        self.mirror_level = 0
        self.mirror_flash = 0.0


class NetMixin:
    # v2.10.5：12Hz 的快照让子弹/人物抖动明显（玩家以为"卡住不动"），
    # 提到 20Hz 后客户端外插+插值基本顺滑；输入 30Hz 让开火/转向更跟手。
    # v2.15.3：联机刷新率大幅提高（用户要求"没那么卡"）
    #   快照 20Hz → 40Hz（位置更连续，橡皮筋明显减少）
    #   输入 30Hz → 60Hz（开火/移动手感接近本地）
    NET_TICK_HZ = 40.0
    NET_INPUT_HZ = 60.0

    # ==================================================================
    # 状态初始化
    # ==================================================================
    def _net_ensure(self):
        if getattr(self, "_net_inited", False):
            return
        self._net_inited = True
        self.net_role = None            # None / "host" / "client"
        self.net_server = None
        self.net_client = None
        self.net_announcer = None
        self.net_browser = None
        self.net_error = ""
        self.net_notice = ""
        self.net_notice_timer = 0.0
        self.net_rooms = []
        self.net_room_sel = 0
        self.net_lobby = {}
        self.net_you = 0
        self.net_chat_log = []
        self.net_chat_scroll = 0
        self.net_chat_open = False
        self.net_field = None
        self.net_kb_open = False
        self.net_chat_draft = ""
        self.net_kb_shift = False
        self.net_selected = False
        self.net_select_left = 0.0
        # v2.10.2：联机选人页走同屏双人那套「先武器后角色」的分步流程
        self.net_setup_step = "weapon"
        self.net_sel_weapon = None      # WeaponType
        self.net_sel_char = None        # 角色名
        self.net_player_map = {}
        self.net_mirror = {}
        self.net_ghosts = {}
        self.net_last_snap_t = 0.0
        self.net_last_input_t = 0.0
        self.net_snap = {}
        self.net_cfg = {
            "room_name": "我的房间",
            "port": DEFAULT_TCP_PORT,
            "password": "",
            "player_name": "幸存者",
            "teams": 2,
            "map": 0,
            "mode": "timed",
            "weapon": "步枪",
            "character": "幸存者",
            "join_ip": "",
            "join_port": DEFAULT_TCP_PORT,
            "join_password": "",
            "max_players": 8,
        }
        self.net_local_ip = local_ip()
        self._net_known_enemies = set()
        self.net_force_map = None
        self._net_spawn_scaled = False
        self.net_client_ready = False
        # v2.10.5：客户端输入状态（由 _update_playing 每帧写入，避免两套解析）
        self.net_ax = 0.0
        self.net_ay = 0.0
        self.net_aim = 0.0
        self.net_shoot = False
        self.net_sprint = False
        self.net_cmd_skill = None       # (SkillType 名, 角度, 力度)
        self.net_cmd_throw = None       # (投掷物枚举名, 角度, 力度, 类型)
        self.net_result_timer = 0.0     # 结算页停留计时（到点自动回房间）
        self.net_match_over = False
        self.net_last_result = {}
        # v2.10.5：队友技能事件（客户端用它显示"谁放了什么"）
        self.net_fx = []
        self._net_fx_seq = 0
        self._net_fx_seen = set()
        # v2.10.7：联机升级选卡
        self.net_upgrade_offers = {}    # 主机：pid -> {"cards","t","tag","level"}
        self.net_upgrade_offer = None   # 客户端：自己待选的卡面

    # ==================================================================
    # 通用：提示 / 聊天
    # ==================================================================
    def net_toast(self, text, seconds=2.4):
        self._net_ensure()
        self.net_notice = str(text or "")
        self.net_notice_timer = float(seconds)

    def net_chat_append(self, name, text, system=False):
        self._net_ensure()
        self.net_chat_log.append({"name": str(name or "系统"), "text": str(text or "")[:160],
                                  "t": time.time(), "system": bool(system)})
        if len(self.net_chat_log) > 120:
            del self.net_chat_log[:-120]
        if getattr(self, "net_chat_open", False):
            self.net_chat_scroll = 0

    # ==================================================================
    # 主机：建房 / 开赛
    # ==================================================================
    def net_create_room(self):
        self._net_ensure()
        self.net_leave_session(quiet=True)
        cfg = self.net_cfg
        srv = GameServer(port=cfg.get("port", DEFAULT_TCP_PORT),
                         room_name=cfg.get("room_name", "我的房间"),
                         host_name=cfg.get("player_name", "房主"),
                         password=cfg.get("password", ""),
                         max_players=cfg.get("max_players", 8),
                         map_id=cfg.get("map", 0), mode=cfg.get("mode", "timed"),
                         teams=cfg.get("teams", 2))
        if not srv.start():
            self.net_error = srv.error
            return False
        self.net_server = srv
        self.net_role = "host"
        self.net_you = 0
        self.net_selected = False
        self.net_lobby = srv.lobby_payload()
        self.net_chat_log = []
        self.net_chat_append("系统", "房间已创建：%s（%s:%d）" %
                             (srv.room_name, srv.ip, srv.port), system=True)
        try:
            self.net_announcer = RoomAnnouncer(srv.room_summary)
            self.net_announcer.start()
        except Exception:
            self.net_announcer = None
        self.state = GameState.NET_LOBBY
        return True

    def net_host_set_teams(self, n):
        self._net_ensure()
        n = max(1, min(4, int(n)))
        self.net_cfg["teams"] = n
        if self.net_server:
            self.net_server.teams = n
            for p in self.net_server.players.values():
                p["team"] = int(p.get("team", 0)) % n
            self.net_server.broadcast_lobby()
            self.net_lobby = self.net_server.lobby_payload()

    def net_host_set_mode(self, mode):
        """v2.10.5：房主在大厅切换本局模式（故事/无尽/限时）。"""
        self._net_ensure()
        mode = str(mode or "timed")
        if mode not in dict(NET_MODES):
            return
        self.net_cfg["mode"] = mode
        if self.net_server is not None:
            self.net_server.mode = mode
            try:
                self.net_server.broadcast_lobby()
            except Exception:
                pass
            self.net_lobby = self.net_server.lobby_payload()

    def net_host_start(self):
        self._net_ensure()
        srv = self.net_server
        if not srv:
            return False
        others = [p for p in srv.players.values() if not p.get("host")]
        if others and any(not p.get("ready") for p in others):
            self.net_toast("还有玩家没有准备")
            return False
        srv.set_loadout(0, self.net_cfg.get("weapon"), self.net_cfg.get("character"),
                        weapon_level=self.net_cfg.get("weapon_level"),
                        char_level=self.net_cfg.get("char_level"))
        return srv.begin_select()

    # ==================================================================
    # 客户端：搜索 / 加入 / 离开
    # ==================================================================
    def net_start_browsing(self):
        self._net_ensure()
        if self.net_browser is None:
            try:
                self.net_browser = RoomBrowser()
                self.net_browser.start()
            except Exception:
                self.net_browser = None
        self.net_rooms = []

    def net_refresh_rooms(self):
        self._net_ensure()
        if self.net_browser is not None:
            self.net_rooms = self.net_browser.rooms()
        else:
            self.net_rooms = []

    def net_join_room(self, ip=None, port=None, password=None):
        self._net_ensure()
        cfg = self.net_cfg
        ip = str(ip or cfg.get("join_ip") or "").strip()
        port = int(port or cfg.get("join_port") or DEFAULT_TCP_PORT)
        password = cfg.get("join_password", "") if password is None else password
        if not ip:
            self.net_error = "请先填写房间 IP（局域网列表里点房间会自动填）"
            return False
        if self.net_client is not None:
            try:
                self.net_client.close()
            except Exception:
                pass
        cl = GameClient(ip, port, name=cfg.get("player_name", "玩家"),
                        password=password,
                        weapon=cfg.get("weapon"), character=cfg.get("character"))
        if not cl.connect_now():
            self.net_error = cl.error
            return False
        self.net_client = cl
        self.net_role = "client"
        self.net_you = cl.you
        self.net_lobby = cl.lobby or {}
        self.net_selected = False
        self.net_chat_log = []
        self.net_chat_append("系统", "已加入房间：%s（%s:%d）" %
                             (cl.room.get("name", "房间"), cl.room.get("ip", ip), cl.room.get("port", port)),
                             system=True)
        self.state = GameState.NET_LOBBY
        return True

    def _net_close_ime(self):
        """切页时收起输入法，避免大厅聊天框焦点残留到选人页。"""
        self.net_field = None
        self.net_kb_open = False
        try:
            import pygame
            pygame.key.stop_text_input()
        except Exception:
            pass

    def net_leave_session(self, quiet=False):
        self._net_ensure()
        try:
            if self.net_announcer is not None:
                self.net_announcer.stop()
        except Exception:
            pass
        try:
            if self.net_server is not None:
                self.net_server.stop()
        except Exception:
            pass
        try:
            if self.net_client is not None:
                self.net_client.close()
        except Exception:
            pass
        self.net_announcer = None
        self.net_server = None
        self.net_client = None
        self.net_role = None
        self.net_player_map = {}
        self.net_mirror = {}
        self.net_ghosts = {}
        self.net_upgrade_offers = {}
        self.net_upgrade_offer = None
        # 注意：绝不能在这里把 _net_inited 复位 —— 建房/加入内部会先调
        # leave_session，复位后再 _net_ensure 会把刚建好的房间实例清空。
        if not quiet:
            self.net_chat_log = []

    def net_select_tick(self, dt):
        """选人页倒计时：30 秒没选自动给默认配装。"""
        self._net_ensure()
        if self.state != GameState.NET_LOADOUT:
            return
        self.net_select_left -= float(dt)
        if self.net_select_left <= 0 and not self.net_selected:
            # v2.10.2：优先用玩家在列表里已经点中的武器/角色，没有才回落默认
            _w = None
            try:
                if getattr(self, "net_sel_weapon", None) is not None:
                    from weapons import Weapon as _W
                    _w = _W(self.net_sel_weapon).name
            except Exception:
                _w = None
            _c = (getattr(self, "net_sel_char", None)
                  or self.net_cfg.get("character") or NET_DEFAULT_CHARS[0])
            self.net_confirm_loadout(_w or self.net_cfg.get("weapon") or NET_DEFAULT_WEAPONS[0],
                                     _c)
            self.net_toast("超时，已按当前选择（或默认）锁定配装", 2.5)

    def net_confirm_loadout(self, weapon, character):
        """确认配装：统一转成「显示名 + 等级」，主机与客户端都能正确落地。"""
        self._net_ensure()
        _wt = self._net_resolve_weapon(weapon or self.net_cfg.get("weapon"))
        _wdisp = self.net_cfg.get("weapon")
        _wlvl = 1
        if _wt is not None:
            try:
                from weapons import Weapon as _W
                _wdisp = _W(_wt).name
                _wlvl = max(1, int(self.records.get_weapon_level(_wdisp)))
            except Exception:
                _wdisp = str(getattr(_wt, "name", _wdisp))
        self.net_cfg["weapon"] = str(_wdisp or "")
        self.net_cfg["weapon_key"] = getattr(_wt, "name", None) or ""
        self.net_cfg["weapon_level"] = _wlvl
        _cname = str(character or self.net_cfg.get("character") or "幸存者")
        _clvl = 1
        try:
            _clvl = max(1, int(self.records.get_character_level(_cname)))
        except Exception:
            _clvl = 1
        self.net_cfg["character"] = _cname
        self.net_cfg["char_level"] = _clvl
        self.net_selected = True
        if self.net_role == "host" and self.net_server:
            self.net_server.set_loadout(0, self.net_cfg["weapon"], _cname,
                                        weapon_level=_wlvl, char_level=_clvl)
        elif self.net_role == "client" and self.net_client:
            self.net_client.send({"cmd": "loadout", "weapon": self.net_cfg["weapon"],
                                  "character": _cname,
                                  "weapon_level": _wlvl, "char_level": _clvl})
        # 注意：此时还没开赛，self.player 是上一局残留对象，配装在开赛
        # （_net_host_start_match / _net_client_start_match）时统一应用。

    def net_send_chat(self, text):
        self._net_ensure()
        text = str(text or "").strip()
        if not text:
            return
        if self.net_role == "host" and self.net_server:
            self.net_server.chat(0, text)
        elif self.net_role == "client" and self.net_client:
            self.net_client.send({"cmd": "chat", "text": text})
        else:
            self.net_chat_append(self.net_cfg.get("player_name", "我"), text)

    # ==================================================================
    # 每帧轮询（大厅/选人/局内都走这里）
    # ==================================================================
    def net_poll(self, dt):
        self._net_ensure()
        if self.net_notice_timer > 0:
            self.net_notice_timer -= dt
        if self.net_role == "host":
            self._net_poll_host(dt)
        elif self.net_role == "client":
            self._net_poll_client(dt)
        self.net_select_tick(dt)

    def _net_poll_host(self, dt):
        srv = self.net_server
        if srv is None:
            return
        srv.tick()
        for ev in srv.poll():
            et = ev.get("type")
            if et == "chat":
                self.net_chat_append(ev.get("name"), ev.get("text"))
            elif et == "join":
                self.net_chat_append("系统", "%s 加入了房间" % ev.get("name"), system=True)
            elif et == "leave":
                self.net_chat_append("系统", "%s 离开了房间" % ev.get("name"), system=True)
            elif et == "select_start":
                self.net_selected = False
                self.net_select_left = float(ev.get("seconds", 30.0))
                self.net_setup_step = "weapon"
                self.net_sel_weapon = None
                self.net_sel_char = None
                self._net_close_ime()
                self.state = GameState.NET_LOADOUT
            elif et == "match_start":
                self._net_host_start_match(ev.get("match") or {})
            elif et == "upgrade_pick":
                # v2.10.7：客户端选了卡 → 主机应用到他自己的真实 Player
                self._net_upgrade_apply(ev.get("pid", 0), ev.get("idx", 0))
        self.net_lobby = srv.lobby_payload()

    def _net_poll_client(self, dt):
        cl = self.net_client
        if cl is None:
            return
        for msg in cl.poll():
            mt = msg.get("type")
            if mt == "lobby":
                self.net_lobby = msg
                try:
                    self.net_cfg["mode"] = str((msg.get("room") or {}).get("mode")
                                               or self.net_cfg.get("mode") or "timed")
                except Exception:
                    pass
            elif mt == "chat":
                self.net_chat_append(msg.get("name"), msg.get("text"))
            elif mt == "select_start":
                self.net_selected = False
                self.net_select_left = float(msg.get("seconds", 30.0))
                self.net_setup_step = "weapon"
                self.net_sel_weapon = None
                self.net_sel_char = None
                self._net_close_ime()
                self.state = GameState.NET_LOADOUT
            elif mt == "match_start":
                self._net_client_start_match(msg)
            elif mt == "match_end":
                _res = msg.get("result") or {}
                self.net_last_result = dict(_res)
                self.net_match_over = True
                self.net_toast("对局结束：%s" % _res.get("title", ""), 5)
            elif mt == "to_lobby":
                # 主机已重置房间：客户端一起回大厅（否则卡在结算画面）
                self.net_match_over = False
                self.net_ghosts = {}
                self.net_mirror = {}
                self.net_snap = {}
                self.projectiles = []
                self.enemies = []
                self.state = GameState.NET_LOBBY
                self.net_toast("已回到房间", 3)
            elif mt == "error":
                self.net_error = str(msg.get("text", "网络错误"))
                self.net_toast(self.net_error, 4)
            elif mt == "player_left":
                self.net_chat_append("系统", "%s 掉线了" % msg.get("name"), system=True)
            elif mt == "disconnected":
                if self.state in (GameState.PLAYING, GameState.NET_LOBBY,
                                  GameState.NET_LOADOUT):
                    self.net_toast("与主机断开连接", 4)
                    self.net_leave_session(quiet=True)
                    self.state = GameState.NET_ROOM_LIST
            elif mt == "welcome":
                self.net_you = int(msg.get("you", 0))
                self.net_you_name = msg.get("name")
            elif mt == "snapshot":
                self.net_snap = msg
            elif mt == "upgrade_offer":
                self._net_client_show_upgrade(msg)
            elif mt == "upgrade_ok":
                self._net_client_close_upgrade()
        # 从大厅同步自己的队伍
        try:
            for p in (self.net_lobby or {}).get("players", []) or []:
                if int(p.get("id", -1)) == int(self.net_you):
                    self.net_my_team = int(p.get("team", 0) or 0)
        except Exception:
            pass

    # ==================================================================
    # 开赛（主机）
    # ==================================================================
    def _net_resolve_weapon(self, weapon):
        """武器标识 → WeaponType。

        v2.10.3：旧版 `_net_apply_loadout` 里 `from weapon_pool import
        create_weapon_by_name` —— 这个模块/函数**在项目里根本不存在**，
        ImportError 被 except 静默吃掉，于是联机选的武器从未生效
        （永远是 start_game 给的默认手枪/单机选择）。现在按名字解析枚举，
        同时兼容直接传 WeaponType / 枚举名（"RIFLE"）两种写法。
        """
        if weapon is None:
            return None
        try:
            from config import WeaponType as _WT
            from weapons import Weapon as _W
        except Exception:
            return None
        if isinstance(weapon, _WT):
            return weapon
        _s = str(weapon).strip()
        if not _s:
            return None
        try:
            return _WT[_s.upper()]
        except Exception:
            pass
        for _wt in _WT:
            try:
                if _W(_wt).name == _s:
                    return _wt
            except Exception:
                continue
        # 模糊兜底：老存档/旧版联机默认值里写的是"步枪""机枪"这类简称，
        # 而真实显示名是"突击步枪""轻机枪"，直接找不到就会被静默忽略。
        _cands = []
        for _wt in _WT:
            try:
                _dn = _W(_wt).name
            except Exception:
                continue
            if _s and (_s in _dn or _dn in _s):
                _cands.append((abs(len(_dn) - len(_s)), _wt))
        if _cands:
            _cands.sort(key=lambda x: x[0])
            return _cands[0][1]
        return None

    def _net_apply_loadout(self, player, weapon_name, char_name,
                           weapon_level=None, char_level=None):
        """把联机选好的武器/角色真正套到玩家身上（主机与客户端共用）。"""
        if player is None:
            return
        # ---- 武器：替换武器列表并重置当前槽位 ----
        _wt = self._net_resolve_weapon(weapon_name)
        if _wt is not None:
            try:
                from weapons import Weapon as _W
                from config import WeaponType as _WT
                _lvl = 1
                try:
                    if weapon_level is not None:
                        _lvl = max(1, int(weapon_level))
                    else:
                        _lvl = max(1, int(self.records.get_weapon_level(_W(_wt).name)))
                except Exception:
                    _lvl = 1
                _w = _W(_wt, level=_lvl)
                player.weapons = [_w]
                # 投掷物开局附带手枪备用（与 Player.__init__ 同一规则）
                if getattr(_w, "is_throwable", False):
                    player.weapons.append(_W(_WT.PISTOL))
                player.current_weapon_idx = 0
                # 旧字段名兼容（部分渲染/HUD 代码读 current_weapon_index）
                try:
                    player.current_weapon_index = 0
                except Exception:
                    pass
            except Exception:
                pass
        # ---- 角色：走统一入口 apply_character（词条真正生效）----
        if char_name:
            try:
                from gamedata.models import apply_character
                _cl = 1
                try:
                    if char_level is not None:
                        _cl = max(1, int(char_level))
                    else:
                        _cl = max(1, int(self.records.get_character_level(char_name)))
                except Exception:
                    _cl = 1
                # 名字不认识时回落到幸存者，避免"点了角色但什么都没发生"
                try:
                    from config import CHARACTERS as _CH
                    if _CH and char_name not in _CH:
                        char_name = "幸存者" if "幸存者" in _CH else char_name
                except Exception:
                    pass
                apply_character(player, char_name, _cl)
                player.character_name = char_name
                player._character_key = char_name
                # 立即使血量/速度/暴击等合成属性生效
                if hasattr(player, "_update_stats"):
                    player._update_stats()
                try:
                    player.hp = player.max_hp
                except Exception:
                    pass
            except Exception:
                pass

    def _net_mode_to_gamemode(self, mode):
        """房间模式字符串 → GameMode。未知值一律按限时处理（保守）。"""
        from config import GameMode as _GM
        m = str(mode or "timed").strip().lower()
        if m in ("endless", "endless_mode", "无尽"):
            return _GM.ENDLESS
        if m in ("story", "story_mode", "故事"):
            return _GM.STORY
        return _GM.TIMED

    def _net_apply_room_mode(self, mode, map_idx):
        """双端统一：按房间模式设置 GameMode / 地图 / 故事起点。"""
        self.net_cfg["mode"] = str(mode or "timed")
        try:
            self.config.game_mode = self._net_mode_to_gamemode(self.net_cfg["mode"])
        except Exception:
            pass
        self.net_force_map = NET_MAPS[min(len(NET_MAPS) - 1,
                                          max(0, int(map_idx or 0)))]
        if self.config.game_mode == GameMode.STORY:
            # 故事模式：用房间选的地图当本章起点（否则会退回"第一张未通关地图"，
            # 房主选的地图看起来又没生效）
            try:
                self.selected_map_for_story = self.net_force_map
            except Exception:
                pass

    def net_return_to_lobby(self):
        """对局结束 → 回到房间大厅（双端）。

        v2.10.5：旧版结算后双方都停在结算页，只能退房重开；
        现在主机结算 6 秒后（或按任意键）自动回大厅，并广播 to_lobby 让客户端一起回。
        """
        self._net_ensure()
        if self.net_role == "host" and self.net_server is not None:
            try:
                self.net_server.return_to_lobby()
            except Exception:
                pass
        self.net_match_over = False
        self.net_result_timer = 0.0
        self.net_player_map = {}
        self.net_ghosts = {}
        self.net_mirror = {}
        self.net_snap = {}
        self._net_spawn_scaled = False
        self._net_known_enemies = set()
        self.net_last_snap_t = 0.0
        self.net_selected = False
        try:
            self.human_player_count = 1
        except Exception:
            pass
        if self.net_role in ("host", "client"):
            self.state = GameState.NET_LOBBY

    def _net_host_start_match(self, match):
        self._net_ensure()
        self.multiplayer_mode = "net"
        players = match.get("players") or []
        self.net_cfg["teams"] = int(match.get("teams", 2) or 2)
        self.net_cfg["map"] = int(match.get("map", 0) or 0)
        self.config.pvp_enabled = self.net_cfg["teams"] > 1
        # v2.10.3：先清掉单机装备页的角色，避免联机角色与单机角色叠加两次加成
        self.selected_character = None
        self.human_player_count = max(1, len(players))
        self.net_team_count = self.net_cfg["teams"]
        # v2.10.5：按房间选定的模式开赛（故事/无尽/限时），不再硬设限时；
        # 地图在 start_game 里被强制使用（避免两端地图不一致）。
        self._net_apply_room_mode(match.get("mode", "timed"), self.net_cfg["map"])
        self.start_game()
        self.state = GameState.PLAYING
        self.net_player_map = {0: self.player}
        # v2.10.3：房主自己也要吃联机选好的配装
        # 旧版循环里 `pid == 0` 直接跳过，房主的武器/角色仍然是单机装备页那套
        _me = next((q for q in players if int(q.get("id", -1)) == 0), None)
        if _me:
            try:
                self.player.player_name = _me.get("name", "房主")
            except Exception:
                pass
            try:
                self.player.team_id = int(_me.get("team", 0) or 0) % max(1, self.net_cfg["teams"])
            except Exception:
                pass
            self._net_apply_loadout(self.player, _me.get("weapon"), _me.get("character"),
                                    _me.get("weapon_level"), _me.get("char_level"))
        _slot = 1
        for p in players:
            pid = int(p.get("id", 0))
            if pid == 0 or not p.get("connected", True):
                continue
            _slot += 1
            if _slot > 10:
                break
            tag = "P%d" % _slot
            pl = self.ensure_player(tag, x=self.player.x + 60 * _slot,
                                    y=self.player.y + 30 * _slot)
            if pl is None:
                continue
            _slot_name = p.get("name", tag)
            try:
                pl.player_name = _slot_name
            except Exception:
                pass
            try:
                pl.team_id = int(p.get("team", 0) or 0) % self.net_cfg["teams"]
            except Exception:
                pl.team_id = 0
            self._net_apply_loadout(pl, p.get("weapon"), p.get("character"),
                                    p.get("weapon_level"), p.get("char_level"))
            try:
                pl.net_pid = int(pid)   # v2.15.4：主机侧远端玩家要能找回他的输入包
            except Exception:
                pass
            self.net_player_map[pid] = pl
        self.human_player_count = len(self.net_player_map)
        # 僵尸规模按玩家数放大（每个队附近都会刷，见 _net_host_frame）
        try:
            hm = self.horde_manager
            n = max(1, len(self.net_player_map))
            hm.base_spawn_rate_normal = max(0.10, hm.base_spawn_rate_normal / (0.8 + 0.6 * (n - 1)))
            hm.base_spawn_rate_horde = max(0.06, hm.base_spawn_rate_horde / (0.8 + 0.6 * (n - 1)))
        except Exception:
            pass
        self._net_spawn_scaled = True
        self._net_known_enemies = set(id(e) for e in self.enemies)
        self.net_last_snap_t = 0.0
        self.net_chat_append("系统", "联机对局开始：%d 名玩家 / %d 队" %
                             (len(self.net_player_map), self.net_cfg["teams"]), system=True)

    # ==================================================================
    # 每帧（主机）
    # ==================================================================
    def net_host_frame(self, dt):
        self._net_ensure()
        self.net_poll(dt)
        if self.state != GameState.PLAYING or self.net_role != "host":
            return
        for pid, pl in list(self.net_player_map.items()):
            if pid == 0 or pl is None:
                continue
            inp = self.net_server.get_input(pid) if self.net_server else {}
            if not inp:
                continue
            try:
                self._net_apply_remote_input(pl, inp, dt, pid)
            except Exception as _e:
                try:
                    import logger as _logger
                    _logger.log_exception(_e)
                except Exception:
                    pass
        # 新刷出来的僵尸：往「随机队伍」附近挪，保证每队都有压力
        try:
            if self._net_spawn_scaled and len(self.net_player_map) > 1:
                _new = [e for e in self.enemies if id(e) not in self._net_known_enemies]
                for e in _new:
                    self._net_relocate_spawn(e)
                self._net_known_enemies = set(id(x) for x in self.enemies)
        except Exception:
            pass
        # 快照
        if time.time() - self.net_last_snap_t >= 1.0 / self.NET_TICK_HZ:
            self.net_last_snap_t = time.time()
            try:
                self.net_server.broadcast_snapshot(self.net_build_snapshot())
            except Exception:
                pass

    def _net_relocate_spawn(self, enemy):
        try:
            _teams = {}
            for pid, pl in self.net_player_map.items():
                if pl is None or not getattr(pl, "alive", True):
                    continue
                _teams.setdefault(int(getattr(pl, "team_id", 0) or 0), []).append(pl)
            if not _teams:
                return
            team = random.choice(list(_teams.keys()))
            anchor = random.choice(_teams[team]) if _teams[team] else self.player
            ang = random.uniform(0, math.pi * 2)
            dist = random.uniform(420, 760)
            enemy.x = anchor.x + math.cos(ang) * dist
            enemy.y = anchor.y + math.sin(ang) * dist
        except Exception:
            pass

    def _net_apply_remote_input(self, pl, inp, dt, pid=None):
        aim = math.radians(float(inp.get("aim", 0) or 0))
        mx = float(inp.get("mx", 0) or 0)
        my = float(inp.get("my", 0) or 0)
        _len = math.hypot(mx, my)
        if _len > 1.0:
            mx, my = mx / _len, my / _len
        if getattr(pl, "can_act", lambda: True)():
            pl.update(dt, mx, my, aim, self.world,
                      sprinting=bool(inp.get("sprint")))
            try:
                pl.x, pl.y = self.world.clamp_position(pl.x, pl.y, pl.size)
            except Exception:
                pass
        # 换枪：客户端按 1~5/E 切枪也要在主机生效，否则打出的还是旧枪
        try:
            _wi = int(inp.get("wi", getattr(pl, "current_weapon_idx", 0)) or 0)
            if _wi != int(getattr(pl, "current_weapon_idx", 0) or 0) and \
                    0 <= _wi < len(getattr(pl, "weapons", []) or []):
                pl.current_weapon_idx = _wi
        except Exception:
            pass
        if inp.get("shoot"):
            self._net_player_fire(pl, aim)
        _skill = inp.get("skill")
        if _skill:
            self._net_player_cast(pl, _skill,
                                  math.radians(float(inp.get("skill_angle", 0) or 0)),
                                  float(inp.get("skill_ratio", 1) or 1))
            self._net_consume(pid, "skill")
        if inp.get("throw"):
            self._net_player_throw(pl, inp.get("throw_type"),
                                   math.radians(float(inp.get("throw_angle", 0) or 0)),
                                   float(inp.get("throw_ratio", 1) or 1))
            self._net_consume(pid, "throw", "throw_type")

    def _net_consume(self, pid, *keys):
        if pid is None or self.net_server is None:
            return
        try:
            self.net_server.consume_input(int(pid), *keys)
        except Exception:
            pass

    def _net_player_throw(self, pl, throw_type, angle, ratio):
        """远端玩家投掷：复用单机投掷逻辑（作用于该玩家自己的库存）。

        v2.10.5：之前客户端按 Q 只在本地爆炸，主机完全不知道，
        队友屏幕上看不到手雷、僵尸也不掉血。
        """
        try:
            if pl is None or not pl.can_act():
                return
            _types = list(getattr(self, "throwable_types", []) or [])
            _t = str(throw_type) if throw_type else None
            if _t and _t not in _types:
                _t = None
            _old_sel = getattr(self, "selected_throwable", None)
            if _t:
                self.selected_throwable = _t
            try:
                with self.acting_as(pl):
                    try:
                        self._ensure_throwable_stock(pl)
                    except Exception:
                        pass
                    self._throw_grenade_aimed(angle, ratio)
            finally:
                self.selected_throwable = _old_sel
        except Exception as _e:
            # v2.22.8：旧实现整体吞掉异常，远端投掷失败时主机日志毫无痕迹，
            # 无法判断是 can_act 拦截还是投掷逻辑报错。记录下来便于定位联机问题。
            try:
                import logger as _logger
                _logger.log_exception(_e)
            except Exception:
                pass

    def _net_player_fire(self, pl, angle):
        try:
            if getattr(pl, "riot_gear", None) is not None and pl.riot_gear.equipped:
                return
            w = pl.get_current_weapon() if hasattr(pl, "get_current_weapon") else None
            if w is None or getattr(w, "cooldown_timer", 0) > 0:
                return
            projs = w.fire(pl.x, pl.y, angle, 1.0, getattr(pl, "speed_mult", 1.0),
                           player=pl)
            for p in projs:
                p.owner = pl
            self.projectiles.extend(projs)
            try:
                self.assets.play_sound("shoot")
            except Exception:
                pass
        except Exception:
            pass

    def _net_player_cast(self, pl, skill_name, angle, ratio):
        try:
            skill_type = getattr(SkillType, str(skill_name), None)
            if skill_type is None:
                return
            if skill_type in getattr(pl, "active_skills", {}):
                return
            from config import get_skill_cooldown
            cd = get_skill_cooldown(skill_type, getattr(pl, "cooldown_mult", 1.0))
            _aimed = (skill_type in (SkillType.GRENADE, SkillType.AIRSTRIKE,
                                     SkillType.BLACK_HOLE, SkillType.MEDIC_POD,
                                     SkillType.DASH, SkillType.BLINK,
                                     SkillType.GRAPPLE_PULL, SkillType.BULWARK,
                                     SkillType.ARTILLERY, SkillType.SUICIDE_DRONE,
                                     SkillType.GUIDED_ROCKET))
            with self.acting_as(pl):
                if _aimed:
                    ok = bool(self._use_skill_aimed(skill_type, angle, ratio))
                else:
                    ok = bool(self._execute_skill(skill_type))
            if ok:
                # v2.15.4：持续型技能（战术扫描/无畏冲锋）不在这里写 CD，
                # 效果结束时由 _end_channel 写，否则远端会立刻进冷却。
                if skill_type not in (SkillType.RIOT_GEAR,) and \
                        skill_type not in getattr(self, "SUSTAINED_SKILLS", ()):
                    pl.active_skills[skill_type] = cd
                # 让队友屏幕上也看得到这次施法（否则"技能同步"永远只在主机可见）
                self.net_fx.append({
                    "id": self._net_fx_seq,
                    "x": round(float(getattr(pl, "x", 0.0)), 1),
                    "y": round(float(getattr(pl, "y", 0.0)), 1),
                    "n": str(getattr(skill_type, "name", "技能")),
                    "w": str(getattr(pl, "player_name", "")),
                    "t": time.time(),
                })
                self._net_fx_seq += 1
                self.net_fx = self.net_fx[-12:]
        except Exception:
            pass

    NET_RESULT_HOLD = 6.0

    def _net_after_update(self, dt):
        """对局结束后把结果广播给客户端，并在结算页停留后自动回房间。"""
        if self.net_role != "host" or self.net_server is None:
            return
        if self.state in (GameState.GAME_OVER, GameState.VICTORY):
            if self.net_server.state == "playing":
                self.net_match_over = True
                self.net_result_timer = float(self.NET_RESULT_HOLD)
                self.net_last_result = {
                    "title": str(getattr(self, "result_title", "") or "对局结束"),
                    "victory": self.state == GameState.VICTORY,
                }
                try:
                    self.net_server.end_match(self.net_last_result)
                except Exception:
                    pass
            elif self.net_match_over:
                self.net_result_timer = max(0.0, self.net_result_timer - max(0.0, float(dt)))
                if self.net_result_timer <= 0.0:
                    self.net_return_to_lobby()
                    self.net_toast("已回到房间，可直接再开一局", 3)

    # ==================================================================
    # 快照
    # ==================================================================
    # ==================================================================
    # v2.15.4：技能实体 / 毒圈 / 敌方弹幕 / 空袭 的同步段
    # ==================================================================
    def _net_is_client(self):
        """当前是不是"房客"端：房客只渲染主机世界，不再本地模拟技能实体。"""
        return getattr(self, "net_role", None) == "client"

    def _net_build_world(self):
        """把主机上"看得见但旧快照没传"的世界对象压成一段。

        旧快照只有 players / enemies / bullets / fx。于是房客完全看不到：
        毒圈、超重型机炮、战地生命舱、磐石壁垒、游隼蜂群、机动支援的援军、
        猎隼巡航弹、敌人打出来的弹幕、空袭导弹与远方炮弹。用户反馈的
        "房客端很多都不同步"，根因就是这些对象根本没有过网，而不是预测误差。
        """
        _w = {}
        # ---- PvP 毒圈 ----
        try:
            z = getattr(self, "pvp_zone", None)
            if isinstance(z, dict):
                _w["zone"] = {"cx": round(float(z.get("cx", 0.0)), 1),
                              "cy": round(float(z.get("cy", 0.0)), 1),
                              "r": round(float(z.get("r", 0.0)), 1),
                              "dps": round(float(z.get("dps", 0.0)), 2),
                              "ph": int(z.get("phase", 0) or 0),
                              "warn": bool(z.get("warned", False))}
        except Exception:
            pass
        # ---- 超重型机炮 ----
        try:
            _tur = []
            for t in list(getattr(self, "turrets", []) or [])[:14]:
                _tur.append({"x": round(float(t.get("x", 0.0)), 1),
                             "y": round(float(t.get("y", 0.0)), 1),
                             "timer": round(float(t.get("timer", 0.0)), 2),
                             "max_timer": round(float(t.get("max_timer", 20.0) or 20.0), 2),
                             "level": int(t.get("level", 1) or 1),
                             "aim": round(float(t.get("aim", -1.5708)), 3),
                             "multi": int(t.get("multi", 1) or 1)})
            if _tur:
                _w["tur"] = _tur
        except Exception:
            pass
        # ---- 战地生命舱 ----
        try:
            _pod = []
            for p in list(getattr(self, "medic_pods", []) or [])[:8]:
                _pod.append({"x": round(float(p.get("x", 0.0)), 1),
                             "y": round(float(p.get("y", 0.0)), 1),
                             "timer": round(float(p.get("timer", 0.0)), 2),
                             "timer_max": round(float(p.get("timer_max", 12.0) or 12.0), 2),
                             "radius": int(p.get("radius", 100) or 100),
                             "level": int(p.get("level", 1) or 1),
                             "robot": bool(p.get("robot", True)),
                             "rs": bool(p.get("rescuing", False)),
                             "face": int(p.get("face", 1) or 1)})
            if _pod:
                _w["pod"] = _pod
        except Exception:
            pass
        # ---- 磐石壁垒 ----
        try:
            _bar = []
            for b in list(getattr(self, "arc_barriers", []) or [])[:8]:
                _bar.append({"x": round(float(b.get("x", 0.0)), 1),
                             "y": round(float(b.get("y", 0.0)), 1),
                             "angle": round(float(b.get("angle", 0.0)), 3),
                             "radius": round(float(b.get("radius", 110.0)), 1),
                             "half": round(float(b.get("half", 1.0)), 3),
                             "hp": round(float(b.get("hp", 0.0)), 1),
                             "max_hp": round(float(b.get("max_hp", 1.0) or 1.0), 1),
                             "level": int(b.get("level", 1) or 1)})
            if _bar:
                _w["bar"] = _bar
        except Exception:
            pass
        # ---- 游隼蜂群 ----
        try:
            _drn = []
            for d in list(getattr(self, "drone_swarm", []) or [])[:24]:
                if not d.get("alive", True):
                    continue
                _drn.append({"x": round(float(d.get("x", 0.0)), 1),
                             "y": round(float(d.get("y", 0.0)), 1),
                             "angle": round(float(d.get("angle", 0.0)), 3),
                             "hp": round(float(d.get("hp", 1.0)), 1),
                             "max_hp": round(float(d.get("max_hp", 1.0) or 1.0), 1)})
            if _drn:
                _w["drn"] = _drn
        except Exception:
            pass
        # ---- 机动支援：援军 + 到场特效 ----
        try:
            _sup = []
            for u in list(getattr(self, "support_units", []) or [])[:24]:
                if not u.get("alive", True):
                    continue
                _sup.append({"kind": str(u.get("kind", "rifle")),
                             "name": str(u.get("name", "援军")),
                             "x": round(float(u.get("x", 0.0)), 1),
                             "y": round(float(u.get("y", 0.0)), 1),
                             "angle": round(float(u.get("angle", 0.0)), 3),
                             "hp": round(float(u.get("hp", 1.0)), 1),
                             "max_hp": round(float(u.get("max_hp", 1.0) or 1.0), 1),
                             "size": float(u.get("size", 16) or 16),
                             "role": str(u.get("role", "infantry")),
                             "combat": bool(u.get("combat", True)),
                             "color": tuple(u.get("color", (150, 200, 150)))})
            if _sup:
                _w["sup"] = _sup
            _fx = []
            for f in list(getattr(self, "support_fx", []) or [])[:6]:
                _fx.append({"kind": str(f.get("kind", "heli")),
                            "x": round(float(f.get("x", 0.0)), 1),
                            "y": round(float(f.get("y", 0.0)), 1),
                            "t": round(float(f.get("t", 0.0)), 2),
                            "dur": round(float(f.get("dur", 3.0) or 3.0), 2)})
            if _fx:
                _w["supfx"] = _fx
        except Exception:
            pass
        # ---- 猎隼巡航弹（含雷达接触）----
        # v2.19.4：多人可能同时各飞一发 → 用 grs 列表下发；
        # 同时保留 gr（P1 那发）给旧客户端/老测试兜底。
        try:
            def _pack_missile(gr):
                _own = gr.get("owner")
                _pid = None
                for _k, _v in (self.net_player_map or {}).items():
                    if _v is _own:
                        _pid = int(_k)
                        break
                return {"x": round(float(gr.get("x", 0.0)), 1),
                        "y": round(float(gr.get("y", 0.0)), 1),
                        "angle": round(float(gr.get("angle", 0.0)), 3),
                        "hp": round(float(gr.get("hp", 0.0)), 1),
                        "max_hp": round(float(gr.get("max_hp", 1.0) or 1.0), 1),
                        "timer": round(float(gr.get("timer", 0.0)), 2),
                        "timer_max": round(float(gr.get("timer_max", 12.0) or 12.0), 2),
                        "own": _pid,
                        "contacts": [{"x": round(float(c.get("x", 0.0)), 1),
                                      "y": round(float(c.get("y", 0.0)), 1),
                                      "dist": round(float(c.get("dist", 0.0)), 1),
                                      "player": bool(c.get("player", False)),
                                      "label": str(c.get("label", ""))}
                                     for c in (gr.get("contacts") or [])[:8]]}
            _grs = [_pack_missile(_g) for _g in self.missiles_all()]
            if _grs:
                _w["grs"] = _grs
                _p1 = self.missile_of(getattr(self, "player", None))
                _w["gr"] = _pack_missile(_p1) if _p1 is not None else _grs[0]
        except Exception:
            pass
        # ---- 敌方弹幕（僵尸/敌人投射物，房客要能躲）----
        try:
            _ep = []
            for b in list(getattr(self, "enemy_projectiles", []) or [])[:180]:
                try:
                    _ep.append([round(float(b.x), 1), round(float(b.y), 1),
                                round(float(b.vx), 1), round(float(b.vy), 1)])
                except Exception:
                    continue
            if _ep:
                _w["ep"] = _ep
        except Exception:
            pass
        # ---- 空袭/制导导弹（含来袭横幅）----
        try:
            _mi = []
            for m in list(getattr(self, "missiles", []) or [])[:12]:
                _oid = None
                for _k, _v in (self.net_player_map or {}).items():
                    if _v is m.get("owner"):
                        _oid = int(_k)
                        break
                _tid = -1
                _tg = m.get("target")
                if _tg is not None and m.get("target_kind") == "player":
                    for _k, _v in (self.net_player_map or {}).items():
                        if _v is _tg:
                            _tid = int(_k)
                            break
                _mi.append({"x": round(float(m.get("x", 0.0)), 1),
                            "y": round(float(m.get("y", 0.0)), 1),
                            "tx": round(float(m.get("tx", 0.0)), 1),
                            "ty": round(float(m.get("ty", 0.0)), 1),
                            "lock_x": round(float(m.get("lock_x", m.get("tx", 0.0))), 1),
                            "lock_y": round(float(m.get("lock_y", m.get("ty", 0.0))), 1),
                            "delay": round(float(m.get("delay", 0.0)), 2),
                            "eta": round(float(m.get("eta", m.get("delay", 0.0))), 2),
                            "impact_r": round(float(m.get("impact_r", 200.0)), 1),
                            "acquire_r": round(float(m.get("acquire_r", 0.0)), 1),
                            "lock_player": bool(m.get("lock_player", False)),
                            "target_kind": str(m.get("target_kind", "point")),
                            "phase": str(m.get("phase", "dive")),
                            "ang": round(float(m.get("ang", 0.0)), 3),
                            "chase": round(float(m.get("chase_t", 0.0)), 2),
                            "chase_r": (round(float(m.get("chase_r", 0.0) or 0.0), 1)
                                        if m.get("chase_r") else None),
                            "own_id": _oid, "tgt_id": _tid,
                            "is_nuke": bool(m.get("is_nuke", False))})
            if _mi:
                _w["mis"] = _mi
            _bc = getattr(self, "missile_broadcast", None)
            if isinstance(_bc, dict):
                _w["bc"] = {"text": str(_bc.get("text", "")),
                            "timer": round(float(_bc.get("timer", 0.0)), 1),
                            "nuke": bool(_bc.get("nuke", False))}
        except Exception:
            pass
        # ---- 远火支援的飞行炮弹 ----
        try:
            _sh = []
            for a in list(getattr(self, "artillery_shells", []) or [])[:40]:
                _sh.append({"x": round(float(a.get("x", 0.0)), 1),
                            "y": round(float(a.get("y", 0.0)), 1),
                            "sx": round(float(a.get("sx", 0.0)), 1),
                            "sy": round(float(a.get("sy", 0.0)), 1),
                            "t": round(float(a.get("t", 0.0)), 2),
                            "heavy": bool(a.get("heavy", False))})
            if _sh:
                _w["sh"] = _sh
        except Exception:
            pass
        # ---- v2.20.0：草丛（房客原先自己 random 生成 → 两端草丛布局完全不同）----
        # 草丛数量可达数百，逐帧全量下发太废带宽：只在"布局变了 / 换了世界 /
        # 距上次下发超过 2 秒"时发全量，其余帧只发一个 bushok 心跳。
        try:
            _wd = getattr(self, "world", None)
            _bush = []
            for b in list(getattr(_wd, "bushes", []) or [])[:600]:
                _bush.append([round(float(b.get("x", 0.0)), 1),
                              round(float(b.get("y", 0.0)), 1),
                              int(b.get("r", 70) or 70),
                              round(float(b.get("seed", 0.0)), 3)])
            _sig = (id(_wd), len(_bush),
                    round(_bush[0][0], 1) if _bush else 0.0,
                    round(_bush[-1][1], 1) if _bush else 0.0)
            _now = time.time()
            _last_t = float(getattr(self, "_net_bush_t", 0.0) or 0.0)
            if (getattr(self, "_net_bush_sig", None) != _sig) or (_now - _last_t >= 2.0):
                self._net_bush_sig = _sig
                self._net_bush_t = _now
                _w["bush"] = _bush          # 空列表也发：房客据此清掉自己的随机草
            else:
                _w["bushok"] = 1
        except Exception:
            pass
        # ---- v2.20.0：掉落道具 + 经验球（房客此前一个都看不到）----
        try:
            _it = []
            _wd = getattr(self, "world", None)
            for it in list(getattr(_wd, "items", []) or [])[:60]:
                _ty = getattr(it, "item_type", None)
                if _ty is None or not getattr(it, "alive", True):
                    continue
                _it.append([round(float(it.x), 1), round(float(it.y), 1),
                            str(getattr(_ty, "name", _ty))])
            if _it:
                _w["it"] = _it
            _orbs = []
            for o in list(getattr(self, "exp_orbs", []) or [])[:160]:
                _orbs.append([round(float(o.x), 1), round(float(o.y), 1),
                              int(getattr(o, "value", 10) or 10)])
            if _orbs:
                _w["orb"] = _orbs
        except Exception:
            pass
        # ---- v2.20.0：黑洞 / 飞行中的引力小球 ----
        try:
            _bh = []
            for b in list(getattr(self, "black_holes", []) or [])[:8]:
                _bh.append({"x": round(float(b.get("x", 0.0)), 1),
                            "y": round(float(b.get("y", 0.0)), 1),
                            "r": round(float(b.get("radius", 150.0)), 1),
                            "t": round(float(b.get("timer", 0.0)), 2),
                            "age": round(float(b.get("age", 0.0)), 2),
                            "spin": round(float(b.get("spin", 0.0)), 2)})
            if _bh:
                _w["bh"] = _bh
            _gob = []
            for o in list(getattr(self, "gravity_orbs", []) or [])[:6]:
                _gob.append({"x": round(float(o.get("x", 0.0)), 1),
                             "y": round(float(o.get("y", 0.0)), 1),
                             "vx": round(float(o.get("vx", 0.0)), 1),
                             "vy": round(float(o.get("vy", 0.0)), 1)})
            if _gob:
                _w["gob"] = _gob
        except Exception:
            pass
        # ---- v2.20.0：技能地面区域（火/烟/辐射/冰冻）----
        try:
            def _pack_zone(z):
                return {"x": round(float(z.get("x", 0.0)), 1),
                        "y": round(float(z.get("y", 0.0)), 1),
                        "radius": round(float(z.get("radius", 80.0)), 1),
                        "timer": round(float(z.get("timer", 0.0)), 2),
                        "duration": round(float(z.get("duration", 4.6) or 4.6), 2)}
            for _key, _attr in (("fz", "fire_zones"), ("sz", "smoke_zones"),
                                ("rz", "radiation_zones"), ("izz", "frost_zones")):
                _lst = [_pack_zone(z) for z in list(getattr(self, _attr, []) or [])[:10]
                        if isinstance(z, dict)]
                if _lst:
                    _w[_key] = _lst
        except Exception:
            pass
        # ---- v2.20.0：飞行中的手雷/燃烧瓶 ----
        try:
            _gr = []
            for g in list(getattr(self, "grenades_in_flight", []) or [])[:12]:
                _gr.append({"x": round(float(g.get("x", 0.0)), 1),
                            "y": round(float(g.get("y", 0.0)), 1),
                            "type": str(g.get("type", "frag"))})
            if _gr:
                _w["gren"] = _gr
        except Exception:
            pass
        return _w

    def net_build_snapshot(self):
        try:
            _world = self._net_build_world()
        except Exception:
            _world = {}
        _players = []
        for pid, pl in self.net_player_map.items():
            if pl is None:
                continue
            try:
                _w = pl.get_current_weapon()
            except Exception:
                _w = None
            _players.append({
                "id": int(pid),
                "x": round(float(pl.x), 1), "y": round(float(pl.y), 1),
                "a": round(float(getattr(pl, "facing_angle", 0) or 0), 1),
                "hp": int(getattr(pl, "hp", 0) or 0),
                "mhp": int(getattr(pl, "max_hp", 100) or 100),
                "alive": bool(getattr(pl, "alive", True)),
                "down": bool(getattr(pl, "downed", False)),
                # v2.22.8：永久死亡也要下发，否则客户端把"已阵亡"误显示成"倒地可救"
                "pd": bool(getattr(pl, "permanently_dead", False)),
                "team": int(getattr(pl, "team_id", 0) or 0),
                "name": str(getattr(pl, "player_name", "P%d" % pid)),
                # v2.10.5：同步技能冷却与投掷物库存，否则客户端 HUD 永远显示"技能就绪"，
                # 按了 G 主机说 CD 中，玩家只会觉得"技能没反应"。
                "cd": {str(getattr(k, "name", k)): round(float(v), 2)
                       for k, v in (getattr(pl, "active_skills", {}) or {}).items()
                       if float(v) > 0.05},
                "thr": {str(k): int(v) for k, v in
                        (getattr(pl, "throwables", {}) or {}).items()},
                "rt": round(float(getattr(pl, "rescue_progress", 0.0) or 0.0), 2),
                # v2.22.8：倒地两阶段（bleedout=濒死不可爬）+ 濒死机会是否已用
                "bl": bool(getattr(pl, "bleedout", False)),
                "bt": round(float(getattr(pl, "bleedout_timer", 0.0) or 0.0), 1),
                "dc": bool(getattr(pl, "dying_chance_used", False)),
                # 武器状态：换枪序号 / 弹匣 / 换弹中（客户端 HUD 与服务端一致）
                "wi": int(getattr(pl, "current_weapon_idx", 0) or 0),
                "wa": (str(_w.current_ammo) if _w is not None else ""),
                "wr": bool(getattr(_w, "is_reloading", False)) if _w is not None else False,
                # v2.10.6：镜面护盾 / 涅槃残响（客户端 HUD 与主机一致）
                "mh": round(float(getattr(pl, "mirror_hp", 0) or 0), 1),
                "mm": round(float(getattr(pl, "mirror_max_hp", 0) or 0), 1),
                "mt": round(float(getattr(pl, "mirror_timer", 0) or 0), 2),
                "sw": round(float(getattr(pl, "second_wind_timer", 0) or 0), 2),
                "ml": int(getattr(pl, "mirror_level", 0) or 0),
            })
        _enemies = []
        for e in self.enemies[:400]:
            try:
                # v2.20.0：技能前摇预警（房客此前完全看不到红色危险圈）
                _tg = 0.0
                try:
                    _tg = max(float(getattr(e, "skill_telegraph", 0) or 0),
                              float(getattr(e, "skill_windup", 0) or 0),
                              float(getattr(e, "special_windup_timer", 0) or 0),
                              1.0 if getattr(e, "boss_is_executing", False) else 0.0)
                except Exception:
                    _tg = 0.0
                _enemies.append({
                    "i": id(e),
                    "t": getattr(getattr(e, "enemy_type", None), "name", "ZOMBIE_NORMAL"),
                    "x": round(float(e.x), 1), "y": round(float(e.y), 1),
                    "hp": int(getattr(e, "hp", 0) or 0),
                    "mhp": int(getattr(e, "max_hp", 100) or 100),
                    "s": int(getattr(e, "size", 16) or 16),
                    "w": int(getattr(e, "wave", 1) or 1),
                    "tg": round(min(2.0, _tg), 2),
                    "fz": 1 if float(getattr(e, "frozen_timer", 0) or 0) > 0 else 0,
                })
            except Exception:
                continue
        _bullets = []
        for b in self.projectiles[:220]:
            try:
                _bullets.append([round(float(b.x), 1), round(float(b.y), 1),
                                 round(float(b.vx), 1), round(float(b.vy), 1)])
            except Exception:
                continue
        return {
            "players": _players,
            "enemies": _enemies,
            "bullets": _bullets,
            # v2.22.7-internal5：伪神使徒封印进度 [总数, 沉睡数]
            "as": self._apostle_seal_snapshot() if hasattr(self, "_apostle_seal_snapshot") else None,
            # v2.15.4：技能实体 / 毒圈 / 敌方弹幕 / 空袭
            "world": _world,
            "fx": [dict(f) for f in (self.net_fx or [])
                   if time.time() - float(f.get("t", 0)) <= 2.5],
            "meta": {
                "wave": int(getattr(getattr(self, "horde_manager", None), "horde_count", 0) or 0),
                "horde": bool(getattr(getattr(self, "horde_manager", None), "horde_active", False)),
                "alive": len(self.enemies),
                "time": round(time.time(), 1),
            },
        }

    # ==================================================================
    # 开赛（客户端）
    # ==================================================================
    def _net_client_start_match(self, msg):
        self._net_ensure()
        self.multiplayer_mode = "net"
        players = msg.get("players") or []
        self.net_team_count = int(msg.get("teams", 1) or 1)
        self.config.pvp_enabled = self.net_team_count > 1
        self._net_apply_room_mode(msg.get("mode", "timed"), msg.get("map", 0))
        self.selected_character = None       # 同上：避免角色加成叠加两次
        self.start_game()
        self.state = GameState.PLAYING
        # 自己的配装（武器 + 角色词条，等级由服务端随 match 一并下发）
        for p in players:
            if int(p.get("id", -1)) == int(self.net_you):
                self._net_apply_loadout(self.player, p.get("weapon"), p.get("character"),
                                        p.get("weapon_level"), p.get("char_level"))
                try:
                    self.player.player_name = p.get("name", "玩家")
                except Exception:
                    pass
                try:
                    self.player.team_id = int(p.get("team", 0) or 0)
                except Exception:
                    pass
        self.human_player_count = 1
        self.net_mirror = {}
        self.net_ghosts = {}
        self.net_last_snap_t = 0.0
        self.net_client_ready = True
        self.net_chat_append("系统", "已进入联机对局", system=True)

    # ==================================================================
    # 每帧（客户端）
    # ==================================================================
    def net_client_frame(self, dt):
        """客户端每帧：采输入 → 本地只跑自己的动作 → 用主机快照覆盖世界。"""
        self._net_ensure()
        self.net_poll(dt)
        # 本地 AI/子弹全部清空：客户端不跑第二套世界
        self.enemies = []
        self.projectiles = []
        try:
            self._update_playing(dt)
        except Exception:
            pass
        # v2.15.3：**先解析输入再发包**（旧顺序是先发包，包里的 shoot/aim
        # 永远是上一帧的值，开火手感延迟且掉帧时直接丢输入）。
        self._net_client_capture_input(dt)
        self._net_apply_snapshot(dt)

    def _net_queue_skill(self, angle_rad, ratio=1.0):
        """客户端按下技能：只排队，下一次输入包带给主机执行。

        注意角度单位：网络协议里 skill_angle 是**度**（主机 `_net_player_cast`
        统一 math.radians），而本地 skill_caster.angle 是弧度，这里必须转换，
        否则技能会朝错误方向飞（v2.10.0~v2.10.4 远端施法一直偏 57 倍）。
        """
        sk = getattr(self, "selected_skill", None)
        if sk is None:
            return
        try:
            _deg = math.degrees(float(angle_rad)) % 360.0
        except Exception:
            _deg = 0.0
        self.net_cmd_skill = (getattr(sk, "name", str(sk)), _deg, float(ratio))

    def _net_queue_throw(self, angle_rad, ratio=1.0):
        try:
            _deg = math.degrees(float(angle_rad)) % 360.0
        except Exception:
            _deg = 0.0
        self.net_cmd_throw = (str(getattr(self, "selected_throwable", "incendiary") or "incendiary"),
                              _deg, float(ratio))

    def _net_client_capture_input(self, dt):
        """把「本帧真正生效的输入」打包发给主机。

        v2.10.5 之前的实现有两处致命错误：
        1. 点触摇杆之外，键控分支写成 `pygame.key.get_pressed() if False else None`
           —— 死代码，PC 客户端 WASD/鼠标左键永远发 0，主机看到的人不会动、不开枪。
        2. 技能/投掷只在客户端本地执行，从未进网络。
        现在输入解析只保留 `_update_playing` 一份（结果写进 self.net_ax/ay/aim/...），
        这里只负责按频率发送，避免两套解析打架。
        """
        if self.net_client is None:
            return
        if time.time() - self.net_last_input_t < 1.0 / self.NET_INPUT_HZ:
            return
        self.net_last_input_t = time.time()
        mx = float(getattr(self, "net_ax", 0.0) or 0.0)
        my = float(getattr(self, "net_ay", 0.0) or 0.0)
        aim = float(getattr(self, "net_aim", 0.0) or 0.0)
        shoot = bool(getattr(self, "net_shoot", False))
        sprint = bool(getattr(self, "net_sprint", False))
        _skill = None
        _skill_angle = aim
        _skill_ratio = 1.0
        _q = getattr(self, "net_cmd_skill", None)
        if _q:
            _skill = _q[0]
            _skill_angle = float(_q[1])
            _skill_ratio = float(_q[2])
            self.net_cmd_skill = None
        _throw = None
        _throw_angle = aim
        _throw_ratio = 1.0
        _wi = 0
        try:
            _wi = int(getattr(self.player, "current_weapon_idx", 0) or 0)
        except Exception:
            _wi = 0
        _throw_type = None
        _tq = getattr(self, "net_cmd_throw", None)
        if _tq:
            _throw = True
            _throw_type = _tq[0]
            _throw_angle = float(_tq[1])
            _throw_ratio = float(_tq[2])
            self.net_cmd_throw = None
        try:
            self.net_client.send_input(mx, my, aim, shoot, sprint,
                                       _skill, _skill_angle, _skill_ratio,
                                       throw=_throw, throw_angle=_throw_angle,
                                       throw_ratio=_throw_ratio, throw_type=_throw_type,
                                       weapon_index=_wi)
        except Exception:
            pass

    def _net_apply_snapshot(self, dt):
        snap = self.net_snap
        if not snap:
            return
        # 玩家
        _me = None
        for p in snap.get("players", []):
            pid = int(p.get("id", -1))
            if pid == self.net_you:
                _me = p
                continue
            g = self.net_ghosts.get(pid)
            if g is None:
                g = _NetGhost(pid, p.get("name"), p.get("team"), p.get("x"), p.get("y"))
                self.net_ghosts[pid] = g
            g.tx, g.ty = float(p.get("x", 0)), float(p.get("y", 0))
            g.facing_angle = float(p.get("a", 0) or 0)
            g.team_id = int(p.get("team", 0) or 0)
            g.hp = int(p.get("hp", 0) or 0)
            g.max_hp = int(p.get("mhp", 100) or 100)
            g.alive = bool(p.get("alive", True))
            g.downed = bool(p.get("down", False))
            # v2.22.8：队友救援进度 / 永久死亡
            try:
                g.rescue_progress = float(p.get("rt", 0.0) or 0.0)
                g.permanently_dead = bool(p.get("pd", False))
                g.bleedout = bool(p.get("bl", False))
                g.bleedout_timer = float(p.get("bt", 0.0) or 0.0)
                g.dying_chance_used = bool(p.get("dc", False))
            except Exception:
                pass
            # v2.10.7：队友护盾状态（盾破时本地播一次扩散环）
            try:
                _mh = float(p.get("mh", 0) or 0)
                _mm = float(p.get("mm", 0) or 0)
                if _mm > 0 and _mh <= 0 and g.mirror_max_hp > 0:
                    g.mirror_flash = 0.35
                g.mirror_hp, g.mirror_max_hp = _mh, _mm
                g.mirror_timer = float(p.get("mt", 0) or 0)
                g.mirror_level = int(p.get("ml", 0) or 0)
            except Exception:
                pass
            g.mirror_flash = max(0.0, float(getattr(g, "mirror_flash", 0.0)) - dt)
            # v2.15.3：插值改为**时间基准**（旧版固定 0.35/帧，帧率不同两端
            # 收敛速度不同 → 房主和房客看到的队友位置永远差一截）。
            _dxg, _dyg = g.tx - g.x, g.ty - g.y
            if math.hypot(_dxg, _dyg) > 420.0:
                g.x, g.y = g.tx, g.ty           # 误差过大（传送/复活/瞬移）直接吸附
            else:
                _k = 1.0 - math.exp(-float(dt) * 14.0)
                g.x += _dxg * _k
                g.y += _dyg * _k
        # 队友技能提示（每个事件只显示一次）
        try:
            from ui import FloatingText
            for f in snap.get("fx", []) or []:
                _fid = f.get("id")
                if _fid in self._net_fx_seen:
                    continue
                self._net_fx_seen.add(_fid)
                _who = str(f.get("w") or "队友")
                self.floating_texts.append(FloatingText(
                    float(f.get("x", 0)), float(f.get("y", 0)) - 46,
                    "%s：%s" % (_who, f.get("n", "技能")),
                    color=(150, 220, 255), lifetime=1.3))
            if len(self._net_fx_seen) > 200:
                self._net_fx_seen = set(list(self._net_fx_seen)[-120:])
        except Exception:
            pass
        if _me is not None:
            _tx, _ty = float(_me.get("x", self.player.x)), float(_me.get("y", self.player.y))
            _dxm, _dym = _tx - self.player.x, _ty - self.player.y
            if math.hypot(_dxm, _dym) > 260.0:
                # 与主机偏差过大（被击退/复活/传送）：直接吸附，别慢慢飘
                self.player.x, self.player.y = _tx, _ty
            else:
                _km = 1.0 - math.exp(-float(dt) * 22.0)
                self.player.x += _dxm * _km
                self.player.y += _dym * _km
            # v2.10.5：hp 不再强制下限 1 —— 旧写法让客户端永远"满血不死"，
            # 主机已经判定阵亡了客户端还在跑，倒地/救援状态也永远看不到。
            self.player.hp = max(0, int(_me.get("hp", self.player.hp) or 0))
            self.player.max_hp = int(_me.get("mhp", self.player.max_hp) or 100)
            self.player.alive = bool(_me.get("alive", True))
            self.player.downed = bool(_me.get("down", False))
            # v2.22.8：救援进度由主机权威下发（旧版快照发了 rt 但客户端没读，
            # 房客的救援进度条/倒地状态永远不动）；永久死亡状态同步。
            try:
                self.player.rescue_progress = float(_me.get("rt", 0.0) or 0.0)
            except Exception:
                pass
            try:
                self.player.permanently_dead = bool(_me.get("pd", False))
                self.player.bleedout = bool(_me.get("bl", False))
                self.player.bleedout_timer = float(_me.get("bt", 0.0) or 0.0)
                self.player.dying_chance_used = bool(_me.get("dc", False))
            except Exception:
                pass
            # v2.22.7-internal5：伪神使徒封印进度（主机权威，仅表现+本地拦截）
            try:
                if hasattr(self, "_apostle_apply_seal_snapshot"):
                    self._apostle_apply_seal_snapshot(snap.get("as"))
            except Exception:
                pass
            # 技能冷却 / 投掷物库存（主机权威）
            try:
                _cd = _me.get("cd") or {}
                _sk = {}
                for _k, _v in _cd.items():
                    _st = getattr(SkillType, str(_k), None)
                    if _st is not None and float(_v) > 0.05:
                        _sk[_st] = float(_v)
                self.player.active_skills = _sk
            except Exception:
                pass
            try:
                _thr = _me.get("thr") or {}
                if _thr:
                    self.player.throwables = {str(k): int(v) for k, v in _thr.items()}
            except Exception:
                pass
            # 镜面护盾 / 涅槃残响状态（v2.10.6）
            try:
                self.player.mirror_active = float(_me.get("mt", 0) or 0) > 0 and \
                    float(_me.get("mh", 0) or 0) > 0
                self.player.mirror_hp = float(_me.get("mh", 0) or 0)
                self.player.mirror_max_hp = float(_me.get("mm", 0) or 0)
                self.player.mirror_timer = float(_me.get("mt", 0) or 0)
                self.player.second_wind_timer = float(_me.get("sw", 0) or 0)
            except Exception:
                pass
            # 武器同步：换枪序号 + 弹匣 + 换弹状态（客户端本地不消耗弹药，
            # 不同步就会永远显示满弹、也看不到换弹进度）
            try:
                _wi = int(_me.get("wi", getattr(self.player, "current_weapon_idx", 0)) or 0)
                _wpn_list = getattr(self.player, "weapons", []) or []
                if 0 <= _wi < len(_wpn_list):
                    self.player.current_weapon_idx = _wi
                _w2 = self.player.get_current_weapon()
                _wa = _me.get("wa", "")
                if _w2 is not None and _wa not in ("", None):
                    _w2.current_ammo = _wa if _wa == "∞" else int(float(_wa))
                    _w2.is_reloading = bool(_me.get("wr", False))
            except Exception:
                pass
        # 僵尸
        from entities_pkg.enemy import Enemy
        from config import EnemyType
        _cur = {}
        for e in snap.get("enemies", []):
            try:
                _id = int(e.get("i"))
                obj = self.net_mirror.get(_id)
                if obj is None:
                    _type = getattr(EnemyType, str(e.get("t", "ZOMBIE_NORMAL")), EnemyType.ZOMBIE_NORMAL)
                    obj = Enemy(float(e.get("x", 0)), float(e.get("y", 0)), _type,
                                int(e.get("w", 1) or 1))
                    obj.alive = True
                obj.tx, obj.ty = float(e.get("x", 0)), float(e.get("y", 0))
                _dxe, _dye = obj.tx - obj.x, obj.ty - obj.y
                if math.hypot(_dxe, _dye) > 260.0:
                    obj.x, obj.y = obj.tx, obj.ty
                else:
                    _ke = 1.0 - math.exp(-float(dt) * 16.0)
                    obj.x += _dxe * _ke
                    obj.y += _dye * _ke
                obj.hp = int(e.get("hp", 0) or 0)
                obj.max_hp = int(e.get("mhp", 100) or 100)
                obj.alive = True
                # v2.20.0：体型 / 技能预警 / 冰冻状态 —— 房客视角此前完全没有
                try:
                    _sz = int(e.get("s", getattr(obj, "size", 16)) or 16)
                    if _sz > 0:
                        obj.size = _sz
                except Exception:
                    pass
                try:
                    _tg = float(e.get("tg", 0.0) or 0.0)
                    obj.skill_telegraph = _tg
                    obj.skill_windup = 0.0
                    obj.boss_is_executing = bool(_tg > 0.9)
                except Exception:
                    pass
                try:
                    obj.frozen_timer = 0.25 if int(e.get("fz", 0) or 0) else 0.0
                except Exception:
                    pass
                _cur[_id] = obj
            except Exception:
                continue
        self.net_mirror = _cur
        self.enemies = list(_cur.values())
        # 子弹
        self.projectiles = []
        for b in snap.get("bullets", []):
            try:
                self.projectiles.append(_NetProj(b[0], b[1], b[2], b[3]))
            except Exception:
                continue
        # v2.15.4：技能实体 / 毒圈 / 敌方弹幕 / 空袭
        try:
            self._net_apply_world(snap.get("world") or {})
        except Exception:
            pass

    # ==================================================================
    # v2.15.4：房客端应用主机世界段
    # ==================================================================
    def _net_apply_world(self, w):
        """把主机的技能实体/毒圈/弹幕摆到房客画面上（只显示，不本地模拟）。"""
        if not isinstance(w, dict):
            w = {}
        # ---- 毒圈（主机权威）----
        try:
            _z = w.get("zone")
            if isinstance(_z, dict):
                _pz = getattr(self, "pvp_zone", None)
                if not isinstance(_pz, dict):
                    _pz = {}
                _pz.update({"cx": float(_z.get("cx", 0.0)),
                            "cy": float(_z.get("cy", 0.0)),
                            "r": float(_z.get("r", 0.0)),
                            "r_start": float(_z.get("r", 0.0)),
                            "dps": float(_z.get("dps", 0.0)),
                            "phase": int(_z.get("ph", 0) or 0),
                            "warned": bool(_z.get("warn", False)),
                            "timer": 0.0,
                            "speed_mult": 0.0,      # 房客端自己不再收缩
                            "net_mirror": True})
                self.pvp_zone = _pz
            else:
                self.pvp_zone = None
        except Exception:
            pass
        # ---- 超重型机炮 ----
        try:
            self.turrets = [dict(t) for t in (w.get("tur") or []) if isinstance(t, dict)]
        except Exception:
            pass
        # ---- 战地生命舱 ----
        try:
            self.medic_pods = [dict(x) for x in (w.get("pod") or []) if isinstance(x, dict)]
        except Exception:
            pass
        # ---- 磐石壁垒 ----
        try:
            _bars = []
            for b in (w.get("bar") or []):
                if isinstance(b, dict):
                    _nb = dict(b)
                    _nb.setdefault("flash", 0.0)
                    _nb.setdefault("hit_cd", {})
                    _nb.setdefault("team", 0)
                    _bars.append(_nb)
            self.arc_barriers = _bars
        except Exception:
            pass
        # ---- 游隼蜂群 ----
        try:
            _drn = []
            for d in (w.get("drn") or []):
                if isinstance(d, dict):
                    _nd = dict(d)
                    _nd.setdefault("alive", True)
                    _nd.setdefault("delay", 0.0)
                    _drn.append(_nd)
            self.drone_swarm = _drn
        except Exception:
            pass
        # ---- 机动支援：援军 ----
        try:
            _sup = []
            for u in (w.get("sup") or []):
                if not isinstance(u, dict):
                    continue
                _nu = dict(u)
                _nu.setdefault("alive", True)
                _nu.setdefault("downed", False)
                _nu.setdefault("hurt_fx", 0.0)
                _nu.setdefault("delivered", True)
                _nu.setdefault("target", None)
                _sup.append(_nu)
            self.support_units = _sup
            self.support_fx = [dict(f) for f in (w.get("supfx") or []) if isinstance(f, dict)]
        except Exception:
            pass
        # ---- 猎隼巡航弹（含"自己那发"的导弹视角 HUD）----
        # v2.19.4：grs 列表还原成「按 owner 分槽」，房客只看得到自己的 HUD，
        # 但屏幕上能同时看到所有在飞的弹。
        try:
            def _owner_of(_own_pid):
                try:
                    _pid = int(_own_pid)
                except Exception:
                    return None
                if _pid == int(getattr(self, "net_you", -1)):
                    return getattr(self, "player", None)
                return (self.net_player_map or {}).get(_pid)
            _raw = [dict(_g) for _g in (w.get("grs") or []) if isinstance(_g, dict)]
            if not _raw and isinstance(w.get("gr"), dict):
                _raw = [dict(w.get("gr"))]
            _map = self._missile_map()
            _map.clear()
            for _gr in _raw:
                _gr.setdefault("alive", True)
                _gr.setdefault("armed", 0.0)
                _gr.setdefault("trail_t", 0.0)
                _own = _owner_of(_gr.get("own"))
                _gr["owner"] = _own
                _gr["team"] = int(getattr(_own, "team_id", 0) or 0)
                _key = id(_own) if _own is not None else ("netpid", _gr.get("own"))
                _map[_key] = _gr
            self._sync_missile_alias()
            # "自己那发"严格按 pid 认（net_player_map 里 0 号也可能指向本机对象，
            # 用对象比对会误判成"这是我的弹"）
            _mine = None
            for _gr in _raw:
                try:
                    if int(_gr.get("own", -1)) == int(getattr(self, "net_you", -1)):
                        _mine = _gr
                        break
                except Exception:
                    continue
            self.missile_view = ({"owner": getattr(self, "player", None), "id": id(self.player)}
                                 if _mine is not None else None)
            self.guided_rocket = _mine if _mine is not None else (
                next(iter(_map.values()), None))
        except Exception:
            pass
        # ---- 敌方弹幕（只画不算）----
        try:
            _ep = []
            for b in (w.get("ep") or []):
                try:
                    _ep.append(_NetProj(b[0], b[1], b[2], b[3],
                                        color=(255, 120, 110), size=4))
                except Exception:
                    continue
            self.enemy_projectiles = _ep
        except Exception:
            pass
        # ---- 空袭/制导导弹 + 来袭横幅 ----
        try:
            _mi = []
            for m in (w.get("mis") or []):
                if isinstance(m, dict):
                    _nm = dict(m)
                    _nm.setdefault("done", False)
                    _mi.append(_nm)
            self.missiles = _mi
            self.missile_broadcast = dict(w.get("bc")) if isinstance(w.get("bc"), dict) else None
        except Exception:
            pass
        # ---- 远火支援的飞行炮弹 ----
        try:
            self.artillery_shells = [dict(a) for a in (w.get("sh") or []) if isinstance(a, dict)]
        except Exception:
            pass
        # ---- v2.20.0：草丛（用主机的坐标/半径/随机种子重建，两端完全一致）----
        try:
            if "bush" in w:
                _wd = getattr(self, "world", None)
                if _wd is not None:
                    _wd.bushes = []
                    _wd._bush_grid = {}
                    for _b in (w.get("bush") or []):
                        try:
                            _wd._add_bush(_b[0], _b[1], _b[2], seed=_b[3] if len(_b) > 3 else None)
                        except Exception:
                            continue
        except Exception:
            pass
        # ---- v2.20.0：掉落道具 ----
        try:
            if "it" in w:
                _wd = getattr(self, "world", None)
                if _wd is not None:
                    try:
                        from world import SpecialItem
                        from config import ItemType
                    except Exception:
                        SpecialItem = None
                    _items = []
                    if SpecialItem is not None:
                        for _rec in (w.get("it") or []):
                            try:
                                _ty = getattr(ItemType, str(_rec[2]), None)
                                if _ty is None:
                                    continue
                                _it = SpecialItem(_rec[0], _rec[1], _ty)
                                _items.append(_it)
                            except Exception:
                                continue
                    _wd.items = _items
        except Exception:
            pass
        # ---- v2.20.0：经验球 ----
        try:
            if "orb" in w:
                try:
                    from entities_pkg.pickups import ExpOrb
                except Exception:
                    from pickups import ExpOrb
                _orbs = []
                for _rec in (w.get("orb") or []):
                    try:
                        _orbs.append(ExpOrb(_rec[0], _rec[1], _rec[2]))
                    except Exception:
                        continue
                self.exp_orbs = _orbs
        except Exception:
            pass
        # ---- v2.20.0：黑洞 / 引力小球（房客也要看得见）----
        try:
            if "bh" in w:
                _bh = []
                for _rec in (w.get("bh") or []):
                    if not isinstance(_rec, dict):
                        continue
                    _bh.append({"x": float(_rec.get("x", 0.0)),
                                "y": float(_rec.get("y", 0.0)),
                                "radius": float(_rec.get("r", 150.0)),
                                "timer": float(_rec.get("t", 0.0)),
                                "age": float(_rec.get("age", 1.0)),
                                "spin": float(_rec.get("spin", 0.0)),
                                "damage": 0.0,
                                "owner": None, "net_mirror": True})
                self.black_holes = _bh
            if "gob" in w:
                _gob = []
                for _rec in (w.get("gob") or []):
                    if not isinstance(_rec, dict):
                        continue
                    _gob.append({"x": float(_rec.get("x", 0.0)),
                                 "y": float(_rec.get("y", 0.0)),
                                 "vx": float(_rec.get("vx", 0.0)),
                                 "vy": float(_rec.get("vy", 0.0)),
                                 "owner": None, "net_mirror": True})
                self.gravity_orbs = _gob
        except Exception:
            pass
        # ---- v2.20.0：技能地面区域（火/烟/辐射/冰冻）----
        try:
            for _key, _attr in (("fz", "fire_zones"), ("sz", "smoke_zones"),
                                ("rz", "radiation_zones"), ("izz", "frost_zones")):
                if _key in w:
                    setattr(self, _attr, [dict(z) for z in (w.get(_key) or [])
                                          if isinstance(z, dict)])
        except Exception:
            pass
        # ---- v2.20.0：飞行中的手雷 ----
        try:
            if "gren" in w:
                _gg = []
                for _g in (w.get("gren") or []):
                    if not isinstance(_g, dict):
                        continue
                    _ng = dict(_g)
                    _ng.setdefault("vx", 0.0)
                    _ng.setdefault("vy", 0.0)
                    _ng.setdefault("timer", 99.0)
                    _ng.setdefault("type", "frag")
                    # 渲染层还要画"落点圈"，镜像手雷没有真实落点就用当前位置
                    _ng.setdefault("target_x", _ng.get("x", 0.0))
                    _ng.setdefault("target_y", _ng.get("y", 0.0))
                    _ng.setdefault("radius", 120)
                    _ng["_mirror"] = True
                    _gg.append(_ng)
                self.grenades_in_flight = _gg
        except Exception:
            pass

    # ==================================================================
    # v2.10.7：联机升级选卡（不冻结世界的 per-player 覆盖层）
    # ==================================================================
    NET_UPGRADE_TIME = 10.0   # 与单机 UPGRADE_AUTO_PICK_TIME 一致

    def _net_card_payload(self, sk):
        """把 Skill 压成可过网的卡面数据（客户端没有权威技能树，必须整卡下发）。"""
        try:
            _col = tuple(int(c) for c in list(getattr(sk, "icon_color", (200, 200, 200)))[:3])
        except Exception:
            _col = (200, 200, 200)
        try:
            _lds = {str(int(k)): str(v) for k, v in (getattr(sk, "level_descriptions", None) or {}).items()}
        except Exception:
            _lds = {}
        return {
            "t": getattr(getattr(sk, "skill_type", None), "name", ""),
            "n": str(getattr(sk, "name", "技能")),
            "d": str(getattr(sk, "description", "") or ""),
            "lv": int(getattr(sk, "current_level", 0) or 0),
            "mx": int(getattr(sk, "max_level", 5) or 5),
            "a": bool(getattr(sk, "is_active", False)),
            "c": list(_col),
            "lds": _lds,
            "mb": getattr(sk, "max_level_bonus", None),
            "lr": getattr(sk, "lore", None),
        }

    def _net_send_upgrade_offer(self, pid, cards):
        srv = self.net_server
        if srv is None:
            return
        try:
            srv.send_to(int(pid), {
                "type": "upgrade_offer",
                "lv": int(getattr((self.net_player_map or {}).get(pid), "level", 1) or 1),
                "t": float(self.NET_UPGRADE_TIME),
                "cards": [self._net_card_payload(c) for c in (cards or [])],
            })
        except Exception:
            pass

    def _net_upgrade_tick(self, dt):
        """主机每帧推进：谁升级了 → 给谁开一张选卡覆盖层（自己的开在本地，别人的发过去）。"""
        if self.net_role != "host":
            # 客户端只需要推进本地倒计时（结果由主机定时兜底）
            if self.net_role == "client" and self.net_upgrade_offer:
                self.net_upgrade_offer["t"] = max(0.0, float(self.net_upgrade_offer["t"]) - dt)
                if self.net_upgrade_offer["t"] <= 0:
                    self._net_client_close_upgrade()
            return
        _pm = getattr(self, "net_player_map", None) or {}
        for pid, pl in list(_pm.items()):
            if pl is None:
                continue
            _cards = list(getattr(pl, "skill_cards", None) or [])
            if not _cards or not getattr(pl, "pending_level_up", False):
                continue
            _off = self.net_upgrade_offers.get(pid)
            if _off is None:
                _off = {"cards": _cards, "t": float(self.NET_UPGRADE_TIME),
                        "tag": "N%d" % int(pid), "level": int(getattr(pl, "level", 1) or 1)}
                self.net_upgrade_offers[pid] = _off
                try:
                    pl.upgrade_paused = True
                    pl.upgrade_grace_timer = self.UPGRADE_GRACE_TIME
                    pl.upgrade_auto_timer = float(self.NET_UPGRADE_TIME)
                except Exception:
                    pass
                if int(pid) == 0:
                    # 主机自己：本地 selector（全屏覆盖，但世界照跑）
                    try:
                        self.selector_for(_off["tag"]).show(
                            _cards, region=None, title="升级！选择你的强化",
                            subtitle="等级 %d → 选择技能卡（%.0fs 后自动）"
                                     % (_off["level"], self.NET_UPGRADE_TIME))
                    except Exception:
                        pass
                else:
                    self._net_send_upgrade_offer(pid, _cards)
                try:
                    self.assets.play_sound("level_up")
                except Exception:
                    pass
                continue
            # 连升：卡面换了就更新
            if len(_off["cards"]) != len(_cards):
                _off["cards"] = _cards
            _off["t"] = max(0.0, float(_off["t"]) - dt)
            try:
                pl.upgrade_auto_timer = _off["t"]
            except Exception:
                pass
            if _off["t"] <= 0.0:
                self._net_upgrade_apply(pid, 0)

    def _net_upgrade_apply(self, pid, idx):
        """主机权威应用：按 pid 找到真实 Player，把选中卡加到他的技能树上。"""
        pid = int(pid)
        _off = self.net_upgrade_offers.pop(pid, None)
        _pm = getattr(self, "net_player_map", None) or {}
        pl = _pm.get(pid)
        if pl is None:
            if pid == 0:
                pl = getattr(self, "player", None)
            else:
                self._net_upgrade_clear_local(pid)
                return False
        if pl is None:
            return False
        _cards = list(getattr(pl, "skill_cards", None) or [])
        if not _cards:
            self._net_upgrade_clear_local(pid)
            return False
        _idx = max(0, min(len(_cards) - 1, int(idx or 0)))
        _tag = "N%d" % pid
        try:
            pl.upgrade_paused = False
            pl.upgrade_grace_timer = 0.0
            pl.upgrade_auto_timer = 0.0
        except Exception:
            pass
        try:
            self.selector_for(_tag).hide()
        except Exception:
            pass
        _disp = str(getattr(pl, "player_name", "") or ("玩家%d" % (pid + 1)))
        ok = False
        try:
            self._apply_skill_card(_cards[_idx], player=pl, tag=_tag, display_tag=_disp)
            ok = True
        except Exception:
            ok = False
        # 告诉客户端"这次选完了"（客户端已本地收起，这里只是兜底同步计数）
        if pid != 0 and self.net_server is not None:
            try:
                self.net_server.send_to(pid, {"type": "upgrade_ok", "idx": _idx})
            except Exception:
                pass
        return ok

    def _net_upgrade_clear_local(self, pid):
        try:
            self.selector_for("N%d" % int(pid)).hide()
        except Exception:
            pass

    def _net_client_show_upgrade(self, msg):
        """客户端收到主机的选卡邀请：把卡面数据转成可绘制的代理卡并弹出覆盖层。"""
        try:
            _cards = [_NetSkillCard(d) for d in (msg.get("cards") or [])]
            if not _cards:
                return
            _tag = "N%d" % int(getattr(self, "net_you", 1) or 1)
            self.net_upgrade_offer = {
                "cards": _cards,
                "t": float(msg.get("t", self.NET_UPGRADE_TIME) or self.NET_UPGRADE_TIME),
                "level": int(msg.get("lv", 1) or 1),
                "tag": _tag,
            }
            self.selector_for(_tag).show(
                _cards, region=None, title="升级！选择你的强化",
                subtitle="等级 %d → 选卡后生效（%.0fs 后自动）"
                         % (int(self.net_upgrade_offer["level"]), self.net_upgrade_offer["t"]))
            try:
                self.assets.play_sound("level_up")
            except Exception:
                pass
        except Exception:
            pass

    def _net_client_close_upgrade(self):
        self.net_upgrade_offer = None
        try:
            self.selector_for("N%d" % int(self.net_you)).hide()
        except Exception:
            pass

    def net_upgrade_pick(self, idx):
        """本地确认选择：主机直接应用；客户端把 index 回传主机。"""
        if self.net_role == "host":
            return self._net_upgrade_apply(0, idx)
        if self.net_role == "client" and self.net_upgrade_offer:
            try:
                if self.net_client is not None:
                    self.net_client.send({"cmd": "upgrade", "idx": int(idx)})
            except Exception:
                pass
            self._net_client_close_upgrade()
            try:
                self.assets.play_sound("skill_select")
            except Exception:
                pass
            return True
        return False

    def net_upgrade_local_visible(self):
        """本机是否正开着选卡覆盖层（输入层据此暂停射击/瞄准）。"""
        if self.net_role == "host":
            return 0 in (getattr(self, "net_upgrade_offers", None) or {})
        if self.net_role == "client":
            return bool(getattr(self, "net_upgrade_offer", None))
        return False

    def _net_upgrade_local_state(self):
        """(selector, cards, remain) —— 供渲染/输入共用。"""
        if self.net_role == "host":
            _off = (getattr(self, "net_upgrade_offers", None) or {}).get(0)
            if not _off:
                return None, [], 0.0
            return self.selector_for(_off["tag"]), list(_off["cards"]), float(_off["t"])
        if self.net_role == "client" and getattr(self, "net_upgrade_offer", None):
            _off = self.net_upgrade_offer
            return (self.selector_for("N%d" % int(self.net_you)),
                    list(_off.get("cards") or []), float(_off.get("t", 0.0)))
        return None, [], 0.0

    def draw_net_upgrade_overlay(self, screen):
        _sel, _cards, _remain = self._net_upgrade_local_state()
        if _sel is None or not _cards or not getattr(_sel, "visible", False):
            return
        try:
            _sel.subtitle = "升级！选择你的强化（%d 秒后自动选择）" % max(0, int(_remain))
            _sel.draw(screen, self.font, self.font_large, self.scale)
        except Exception:
            pass

    # ==================================================================
    # 客户端渲染：队友 + 局内聊天
    # ==================================================================
    def draw_net_ghosts(self, screen, cam_x, cam_y, scale):
        if getattr(self, "net_role", None) is None:
            return
        # 主机：远端玩家是真实 Player（net_player_map），客户端：快照替身
        _list = []
        try:
            if self.net_role == "host":
                # v2.10.4：主机端的远端玩家是**真实 Player**，已经由
                # _draw_playing_core 的多人分支连同血条/名字画过了，
                # 这里再画一遍彩色圆点会重叠成"重影"。
                return
            if self.net_role == "host":
                for pid, pl in (self.net_player_map or {}).items():
                    if pid == 0 or pl is None:
                        continue
                    _list.append({
                        "x": pl.x, "y": pl.y, "a": getattr(pl, "facing_angle", 0),
                        "name": getattr(pl, "player_name", "P%d" % pid),
                        "team": getattr(pl, "team_id", 0),
                        "hp": getattr(pl, "hp", 100), "mhp": getattr(pl, "max_hp", 100),
                        "alive": getattr(pl, "alive", True),
                        "down": getattr(pl, "downed", False),
                        "color": [(90, 200, 255), (255, 170, 80), (150, 255, 120),
                                  (230, 130, 255), (255, 220, 90)][pid % 5],
                    })
            else:
                _list = [{"x": g.x, "y": g.y, "a": g.facing_angle, "name": g.name,
                          "team": g.team_id, "hp": g.hp, "mhp": g.max_hp,
                          "alive": g.alive, "down": g.downed, "color": g.color,
                          # v2.10.7：队友护盾
                          "mh": g.mirror_hp, "mm": g.mirror_max_hp,
                          "mt": g.mirror_timer, "ml": g.mirror_level,
                          "mf": g.mirror_flash}
                         for g in (self.net_ghosts or {}).values()]
        except Exception:
            return
        try:
            import pygame
            from config import WHITE, GRAY, RED, GREEN
            for g in _list:
                sx = int((g["x"] - cam_x) * scale)
                sy = int((g["y"] - cam_y) * scale)
                if not (-40 < sx < screen.get_width() + 40 and -40 < sy < screen.get_height() + 40):
                    continue
                # v2.20.0：队友/敌阵营玩家阵亡也要"看得见"——旧版直接 continue，
                # 房客完全不知道对面已经倒下（用户报的"是否阵亡也不渲染"）。
                if not g["alive"] and not g["down"]:
                    try:
                        _cr = max(7, int(13 * scale))
                        pygame.draw.ellipse(screen, (70, 20, 20),
                                            (sx - _cr, sy - _cr // 2, _cr * 2, _cr))
                        pygame.draw.ellipse(screen, (140, 40, 40),
                                            (sx - _cr, sy - _cr // 2, _cr * 2, _cr),
                                            max(1, int(1.5 * scale)))
                        _cx = max(4, int(4 * scale))
                        pygame.draw.line(screen, (200, 90, 90),
                                         (sx - _cx, sy - _cx), (sx + _cx, sy + _cx),
                                         max(1, int(2 * scale)))
                        pygame.draw.line(screen, (200, 90, 90),
                                         (sx - _cx, sy + _cx), (sx + _cx, sy - _cx),
                                         max(1, int(2 * scale)))
                        _nm = self.font_small.render(
                            "%s 阵亡" % (g.get("name") or "队友"), True, (170, 130, 130))
                        screen.blit(_nm, (sx - _nm.get_width() // 2, sy - int(34 * scale)))
                    except Exception:
                        pass
                    continue
                _r = max(6, int(14 * scale))
                # v2.10.7：队友的镜面护盾圈（先画盾、再画人，避免盖住剪影）
                if float(g.get("mm", 0) or 0) > 0:
                    try:
                        from renderer_pkg.draw_shield import draw_mirror_shield
                        draw_mirror_shield(
                            screen, sx, sy, g.get("mh", 0), g.get("mm", 0),
                            g.get("mt", 0), int(g.get("ml", 0) or 0), scale,
                            flash=float(g.get("mf", 0) or 0),
                            font=getattr(self, "font_small", None))
                    except Exception:
                        pass
                pygame.draw.circle(screen, g["color"], (sx, sy), _r)
                pygame.draw.circle(screen, (20, 24, 30), (sx, sy), _r, 2)
                _ang = math.radians(float(g["a"] or 0))
                pygame.draw.line(screen, WHITE, (sx, sy),
                                 (sx + math.cos(_ang) * _r * 1.4,
                                  sy + math.sin(_ang) * _r * 1.4), 2)
                try:
                    _f = self.font_small
                    _txt = _f.render(str(g["name"] or "队友"), True, WHITE)
                    screen.blit(_txt, (sx - _txt.get_width() // 2, sy - _r - 16))
                except Exception:
                    pass
                # 血条
                pygame.draw.rect(screen, (40, 40, 44),
                                 (sx - _r, sy + _r + 4, _r * 2, max(3, int(4 * scale))))
                _hp = max(0.0, min(1.0, (g["hp"] or 0) / max(1, g["mhp"] or 1)))
                pygame.draw.rect(screen, GREEN if _hp > 0.4 else RED,
                                 (sx - _r, sy + _r + 4, int(_r * 2 * _hp), max(3, int(4 * scale))))
        except Exception:
            pass


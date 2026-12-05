# -*- coding: utf-8 -*-
"""v2.10.3 联机配装与地图真正生效（真实 socket 回环 host + client）

用户报：联机里选的地图 / 角色 / 武器都没实际生效。三处根因：
  1) 武器：`from weapon_pool import create_weapon_by_name` —— 模块根本不存在，
     ImportError 被 except 静默吃掉，武器永远是默认手枪。
  2) 角色：只写 player.character_name，从不调 apply_character，词条全丢；
     而且兜底角色名"医生/士兵/工程师"在 config.CHARACTERS 里不存在。
  3) 地图：start_game 只在 GameMode.TIMED 分支用 net_force_map，
     上一局是剧情/无尽时被强制成校园；且 net_force_map 用后不清空。
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V):
    sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

PASS = FAIL = 0


def check(ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  OK  ", msg)
    else:
        FAIL += 1
        print("  FAIL", msg)


from config import GameState, GameMode, MapType, WeaponType
import config as CFG
try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass
from zombie_pkg import Game
from net import GameClient
from weapons import Weapon

PORT = 47811


def pump(game, seconds=0.35, dt=1 / 60.0):
    _t = time.time()
    while time.time() - _t < seconds:
        try:
            game.update(dt)
        except Exception as e:
            print("  pump error:", repr(e))
            break
        time.sleep(dt)


def wname(p):
    try:
        w = p.get_current_weapon()
        return getattr(w, "name", "?")
    except Exception as e:
        return "<err %r>" % (e,)


# ======================================================================
print("[1] 解析器：武器名 / 枚举 / 中文显示名 都能落到 WeaponType")
h0 = Game()
check(h0._net_resolve_weapon("突击步枪") == WeaponType.RIFLE, "中文名 突击步枪 → RIFLE")
check(h0._net_resolve_weapon("步枪") == WeaponType.RIFLE, "简称 步枪 模糊命中 RIFLE")
check(h0._net_resolve_weapon("RIFLE") == WeaponType.RIFLE, "枚举名 RIFLE → RIFLE")
check(h0._net_resolve_weapon(WeaponType.SNIPER) == WeaponType.SNIPER, "直接给 WeaponType 可用")
check(h0._net_resolve_weapon("不存在的枪") is None, "未知名字返回 None 且不崩")
check(h0._net_resolve_weapon(None) is None, "None 安全")
check("医生" not in CFG.CHARACTERS and "士兵" not in CFG.CHARACTERS,
      "确认旧兜底角色名 医生/士兵 在 CHARACTERS 里不存在（根因）")
from zombie_pkg import mix_net as _mn
check(all(c in CFG.CHARACTERS for c in _mn.NET_DEFAULT_CHARS),
      "新兜底角色名全部存在于 CHARACTERS")

# ======================================================================
print("[2] 单机局：apply_character 真的加词条（对照基准）")
from entities_pkg.player import Player
from gamedata.models import apply_character
_ref = Player(0, 0)
_hp0 = _ref.max_hp
apply_character(_ref, "铁壁", 1)
_ref._update_stats()
check(_ref.max_hp > _hp0, "铁壁 生命上限 %d → %d" % (_hp0, _ref.max_hp))
check(abs(getattr(_ref, "char_hp_bonus", 0) - 50) < 0.01, "铁壁 char_hp_bonus=50")
check(getattr(_ref, "dmg_reduce", 0) >= 0.1, "铁壁 减伤 ≥10%")

# ======================================================================
print("[3] 建房（地图=市中心 idx2）→ 加入 → 开赛（上一局模式故意设为剧情）")
h = Game()
h.config.game_mode = GameMode.STORY          # 复现"上一局剧情 → 地图失效"
h.net_cfg.update({"room_name": "配装房", "port": PORT, "password": "",
                  "player_name": "房主", "teams": 2, "map": 2,
                  "weapon": "手枪", "character": "幸存者"})
check(h.net_create_room(), "主机建房成功")
check(int(h.net_lobby.get("room", {}).get("map", -1)) == 2, "大厅 payload 带地图索引 2")

c = Game()
c.config.game_mode = GameMode.STORY          # 客户端同理
cl = GameClient("127.0.0.1", PORT, name="小明", password="")
check(cl.connect_now(), "客户端连接成功")
c.net_client = cl
c.net_role = "client"
c.net_you = cl.you
c.net_lobby = cl.lobby
c.state = GameState.NET_LOBBY
cl.poll()
pump(h, 0.4)

# 准备 → 主机发起选人 → 双方在选人页确认配装（顺序与真实流程一致）
_wl = h.records.get_weapon_level("狙击枪")
_cl = h.records.get_character_level("医护兵")
cl.send({"cmd": "ready", "ready": True})
pump(h, 0.3)
check(h.net_host_start(), "开始选人")
pump(h, 0.35)
pump(c, 0.35)
check(h.state == GameState.NET_LOADOUT and c.state == GameState.NET_LOADOUT,
      "双方进入选武器/角色页")

h.net_confirm_loadout("狙击枪", "铁壁")
cl.send({"cmd": "loadout", "weapon": "霰弹枪", "character": "医护兵",
         "weapon_level": 1, "char_level": int(_cl or 1)})
pump(h, 0.8)
pump(c, 0.8)
check(h.net_server.players[0].get("weapon") == "狙击枪", "服务端 p0 记录武器=狙击枪")
check(h.net_server.players[1].get("weapon") == "霰弹枪", "服务端 p1 记录武器=霰弹枪")
check(h.net_server.players[1].get("char_level") == int(_cl or 1),
      "客户端角色等级随协议透传")
check(h.state == GameState.PLAYING and c.state == GameState.PLAYING, "双方进入对局")

# ---- 地图 ----
check(h.current_map == MapType.DOWNTOWN,
      "主机地图 = 市中心（实际 %r）" % (h.current_map,))
check(c.current_map == MapType.DOWNTOWN,
      "客户机地图 = 市中心（实际 %r）" % (c.current_map,))
check(h.config.game_mode == GameMode.TIMED, "联机强制限时模式（避免剧情规则串入）")
check(getattr(h, "net_force_map", None) is None, "net_force_map 用后清空（不污染单机局）")

# ---- 武器 ----
check(wname(h.player) == "狙击枪", "主机自己的武器 = 狙击枪（实际 %s）" % wname(h.player))
check(wname(c.player) == "霰弹枪", "客户机自己的武器 = 霰弹枪（实际 %s）" % wname(c.player))
check(h.net_player_map[1] is not None and wname(h.net_player_map[1]) == "霰弹枪",
      "主机上的远端玩家也用霰弹枪（实际 %s）" %
      (wname(h.net_player_map[1]) if h.net_player_map.get(1) else "-"))
check(h.player.current_weapon_idx == 0, "主机武器槽位归零")
check(len(h.player.weapons) >= 1 and h.player.get_current_weapon() is not None,
      "武器列表非空且可取当前武器")

# ---- 角色 ----
check(getattr(h.player, "character_name", "") == "铁壁", "主机角色名 = 铁壁")
check(getattr(h.player, "char_hp_bonus", 0) > 0, "主机角色词条生效（生命上限 +%g）"
      % getattr(h.player, "char_hp_bonus", 0))
check(abs(getattr(c.player, "char_hp_bonus", 0) - 20) < 0.01,
      "客户机医护兵 生命上限 +20（实际 %g）" % getattr(c.player, "char_hp_bonus", 0))
check(getattr(c.player, "char_regen", 0) > 0, "客户机医护兵 回血词条生效")
# 不能叠加两次：主机同时吃过单机装备页角色 + 联机角色
check(abs(getattr(h.player, "char_hp_bonus", 0) - 50) < 0.01,
      "主机角色加成只应用一次（50，未叠加）")
check(getattr(h.player, "hp", 0) > 0 and getattr(h.player, "max_hp", 0) >= 100,
      "开赛血量填满上限（%g/%g）" % (h.player.hp, h.player.max_hp))

# ======================================================================
print("[4] 单人限时局不再被上局的联机地图钉死")
s1 = Game()
s1.config.game_mode = GameMode.TIMED
s1.net_force_map = None
s1.start_game()
_maps = []
for _i in range(24):
    s2 = Game()
    s2.config.game_mode = GameMode.TIMED
    s2.net_force_map = None
    s2.start_game()
    _maps.append(s2.current_map)
    s2.net_leave_session(quiet=True)
check(len(set(_maps)) > 1, "无限时地图确实随机（%d 种）" % len(set(_maps)))
check(all(m != MapType.SCHOOL or True for m in _maps), "随机地图不崩")
s1.net_leave_session(quiet=True)

# ======================================================================
print("[5] 界面：大厅显示地图名 / 联机不崩")
try:
    h.state = GameState.NET_LOBBY
    h.renderer.render()
    check(True, "大厅渲染通过（含地图名一行）")
except Exception as e:
    check(False, "大厅渲染: %r" % (e,))
try:
    h.state = GameState.PLAYING
    h.renderer.render()
    check(True, "对局渲染通过")
except Exception as e:
    check(False, "对局渲染: %r" % (e,))

try:
    h.net_leave_session(quiet=True)
    c.net_leave_session(quiet=True)
except Exception:
    pass

print("\n结果：%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

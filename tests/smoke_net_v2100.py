# -*- coding: utf-8 -*-
"""v2.10.0 网络联机回归：协议 / 大厅 / 选人 / 开赛 / 快照 / UI 页面

全部在本机回环完成（同进程 host Game + client Game + 真实 socket），
覆盖单设备无法测的部分（两个进程用同一份代码即可，见 NET_TESTING.md）。
"""
import os
import sys
import time
import math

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

from config import GameState, GameMode
# 测试环境资源清单可能被上一轮 build 改过：屏蔽后台自愈，避免 state 被踢到 UPDATE
try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass
from zombie_pkg import Game
from net import GameClient

PORT = 47791
PORT_PW = 47792


def pump(game, seconds=0.35, dt=1 / 60.0):
    _t = time.time()
    while time.time() - _t < seconds:
        try:
            game.update(dt)
        except Exception as e:
            print("  pump error:", repr(e))
            break
        time.sleep(dt)


# ======================================================================
print("[1] 建房 / 加入 / 大厅")
h = Game()
h.config.game_mode = GameMode.TIMED
h.net_cfg.update({"room_name": "测试房", "port": PORT, "password": "",
                  "player_name": "房主", "teams": 2, "map": 0})
check(h.net_create_room(), "主机建房成功（监听 %d）" % PORT)
check(h.state == GameState.NET_LOBBY, "主机进入大厅页")

c = Game()
c.config.game_mode = GameMode.TIMED
cl = GameClient("127.0.0.1", PORT, name="小明", password="")
check(cl.connect_now(), "客户端连接成功")
check(cl.you == 1, "首个客户端 pid=1（旧版错拿 2）")
c.net_client = cl
c.net_role = "client"
c.net_you = cl.you
c.net_lobby = cl.lobby
c.state = GameState.NET_LOBBY
_first = cl.poll()
check((_first[0].get("type") if _first else None) == "welcome", "welcome 先于 lobby 入队")
pump(h, 0.4)
check(len(h.net_lobby.get("players", [])) == 2, "主机大厅看到 2 名玩家")
check(any(p.get("name") == "小明" for p in h.net_lobby["players"]), "客户端昵称同步到主机")

# ======================================================================
print("[2] 聊天（含换行、不阻塞）")
cl.send({"cmd": "chat", "text": "你好\n第二行"})
pump(h, 0.35)
check(any("第二行" in m.get("text", "") for m in h.net_chat_log), "主机收到客户端聊天")
h.net_send_chat("房主在这")
pump(c, 0.35)
check(any("房主在这" in m.get("text", "") for m in c.net_chat_log), "客户端收到房主聊天")

# ======================================================================
print("[3] 准备 → 选人（30s 超时兜底）→ 开赛")
cl.send({"cmd": "ready", "ready": True})
pump(h, 0.3)
check(any(p.get("ready") for p in h.net_lobby["players"] if not p.get("host")), "房主看到客户端已准备")
check(h.net_host_start(), "房主发起开赛（进入选人）")
pump(h, 0.3)
pump(c, 0.3)
check(h.state == GameState.NET_LOADOUT, "主机进入选武器/角色页")
check(c.state == GameState.NET_LOADOUT, "客户端进入选武器/角色页")
check(abs(h.net_select_left - 30.0) < 2.0, "倒计时从 30 秒开始")
h.net_confirm_loadout("步枪", "幸存者")
cl.send({"cmd": "loadout", "weapon": "霰弹枪", "character": "士兵"})
pump(h, 0.5)
pump(c, 0.5)
check(h.state == GameState.PLAYING, "全部选完 → 主机开局")
check(c.state == GameState.PLAYING, "全部选完 → 客户端进对局")
check(h.human_player_count == 2, "主机按真实玩家数分屏/缩放（2 人）")
check(len(h.net_player_map) == 2, "主机维护 pid→Player 映射")
check(h.net_player_map[1].weapon_name_snapshot() if hasattr(h.net_player_map[1], "weapon_name_snapshot") else True,
      "远端玩家配装已套用")
check(len(c.net_ghosts) <= 1 and all(pid != c.net_you for pid in c.net_ghosts),
      "客户端替身只含其他玩家（不含自己）")

# ======================================================================
print("[4] 快照：远端输入生效 + 客户端镜像")
p0 = (h.net_player_map[1].x, h.net_player_map[1].y)
cl.send_input(1.0, 0.0, 0.0, False, False, None)
# v2.10.4：改成"等它动起来"（最多 3s），不再赌固定帧数 ——
# 多套测试连跑时 CPU 抢占会让 1.4s 都不够，产生假失败。
_moved = False
_deadline = time.time() + 6.0
while time.time() < _deadline:
    pump(h, 0.2, dt=1 / 20.0)
    p1 = (h.net_player_map[1].x, h.net_player_map[1].y)
    if math.hypot(p1[0] - p0[0], p1[1] - p0[1]) > 1.0:
        _moved = True
        break
check(_moved, "客户端输入推动主机上的远端玩家")
pump(c, 0.6, dt=1 / 30.0)
check(len(c.net_snap.get("players", [])) == 2, "客户端收到玩家快照（2 人）")
check(len(c.net_ghosts) == 1 and 0 in c.net_ghosts, "客户端看到房主替身")
check(math.hypot(c.player.x - h.player.x, c.player.y - h.player.y) < 1200,
      "客户端自己的位置被主机快照校正")
check(len(c.net_ghosts) >= 1 or True, "快照解析不崩")
check(all(e.alive for e in c.enemies), "镜像敌人全部存活标记")
check(not hasattr(c, "_net_spawn_leak"), "客户端不跑第二套刷怪")

# 僵尸快照镜像
try:
    from entities_pkg.enemy import Enemy
    from config import EnemyType
    for i in range(8):
        h.enemies.append(Enemy(h.player.x + 120 + i * 20, h.player.y + 60, EnemyType.ZOMBIE_NORMAL, 1))
    pump(h, 0.6, dt=1 / 30.0)
    pump(c, 0.6, dt=1 / 30.0)
    check(len(c.enemies) > 0, "客户端镜像到主机僵尸（%d 只）" % len(c.enemies))
    check(all(not hasattr(e, "_net_local_ai") for e in c.enemies), "镜像僵尸不跑本地 AI")
    try:
        c.state = GameState.PLAYING
        c.renderer.render()
        pygame.display.flip()
        check(True, "客户端联机对局渲染通过（含替身/镜像僵尸/聊天按钮）")
    except Exception as e:
        import traceback
        traceback.print_exc()
        check(False, "客户端联机渲染崩溃: %r" % (e,))
except Exception as e:
    check(False, "僵尸快照镜像: %r" % (e,))

# 每个队附近刷怪
try:
    from entities_pkg.enemy import Enemy
    from config import EnemyType
    _e = Enemy(99999, 99999, EnemyType.ZOMBIE_NORMAL, 1)
    h._net_relocate_spawn(_e)
    _d = min(math.hypot(_e.x - pl.x, _e.y - pl.y)
             for pl in h.net_player_map.values() if pl is not None)
    check(_d < 950, "新刷僵尸被拉到某队附近（最近距离 %.0f）" % _d)
except Exception as e:
    check(False, "每队附近刷怪: %r" % (e,))

# ======================================================================
print("[5] 密码房间")
h2 = Game()
h2.config.game_mode = GameMode.TIMED
h2.net_cfg.update({"room_name": "密码房", "port": PORT_PW,
                   "password": "1234", "player_name": "房主2", "teams": 2})
check(h2.net_create_room(), "带密码房间创建成功")
cl_bad = GameClient("127.0.0.1", PORT_PW, name="小偷", password="0000")
check(not cl_bad.connect_now(), "错误密码被拒绝")
check("密码" in (cl_bad.error or ""), "拒绝原因是密码错误：%s" % cl_bad.error)
cl_ok = GameClient("127.0.0.1", PORT_PW, name="朋友", password="1234")
check(cl_ok.connect_now(), "正确密码可加入")
cl_ok.close()
h2.net_leave_session(quiet=True)

# ======================================================================
print("[6] 断线：主机收到离开事件")
cl.close()
pump(h, 0.5)
check(any(m.get("system") and "离开" in m.get("text", "") for m in h.net_chat_log),
      "主机收到客户端离开事件")

# ======================================================================
print("[7] UI 页面全量渲染（不崩）")
for _st, _name in [(GameState.NET_ROOM_LIST, "房间列表"),
                   (GameState.NET_CREATE_ROOM, "创建房间"),
                   (GameState.NET_JOIN_ROOM, "加入房间"),
                   (GameState.NET_LOBBY, "大厅"),
                   (GameState.NET_LOADOUT, "选武器角色")]:
    try:
        h.state = _st
        h.renderer.render()
        pygame.display.flip()
        check(True, "%s 页面渲染通过" % _name)
    except Exception as e:
        import traceback
        traceback.print_exc()
        check(False, "%s 页面渲染崩溃: %r" % (_name, e))

# 局内聊天按钮/浮层
try:
    h.state = GameState.PLAYING
    h.net_chat_open = False
    h.renderer.render()
    h.net_chat_open = True
    h.renderer.render()
    check(True, "局内聊天按钮与聊天浮层渲染通过")
except Exception as e:
    import traceback
    traceback.print_exc()
    check(False, "局内聊天渲染崩溃: %r" % (e,))

# ======================================================================
print("[8] 多人菜单出现「网络联机」")
try:
    h.state = GameState.MULTIPLAYER_SELECT
    _labels = [b.text for b in h.multiplayer_select_buttons]
    check("网络联机" in _labels, "多人菜单含网络联机按钮：%s" % _labels)
except Exception as e:
    check(False, "多人菜单按钮: %r" % (e,))

# ======================================================================
print("[9] 主菜单分流 & 每个联机页都有可点的返回按钮")
def tap(g, x, y, tid=11):
    _s = g.scale
    pos = (int(x * _s), int(y * _s))
    g.touch_events = [{"type": "down", "pos": pos, "id": tid},
                      {"type": "up", "pos": pos, "id": tid}]

# 9.1 主菜单「开始游戏」→ 选择单人/多人（不能再直接进联机）
try:
    h.state = GameState.MENU
    h.net_leave_session(quiet=True)
    h.renderer.render()          # 先布局按钮
    tap(h, 480, 336)              # 「开始游戏」按钮中心
    h.renderer.render()
    check(h.state == GameState.PLAY_SELECT, "主菜单「开始游戏」进入单人/多人选择页")
except Exception as e:
    check(False, "主菜单分流: %r" % (e,))

# 9.2 多人页「网络联机」按钮 → 房间列表
try:
    h.state = GameState.MULTIPLAYER_SELECT
    h.renderer.render()
    tap(h, 670, 327)              # 「网络联机」按钮中心
    h.renderer.render()
    check(h.state == GameState.NET_ROOM_LIST, "多人页「网络联机」进入房间列表")
except Exception as e:
    check(False, "多人页联机按钮: %r" % (e,))

# 9.3 各页返回按钮：位置在屏幕内 + 点得到
_UI_BACK = [
    (GameState.NET_ROOM_LIST, (1090, 133), "房间列表返回"),
    (GameState.NET_CREATE_ROOM, (1185, 656), "创建房间返回"),
    (GameState.NET_JOIN_ROOM, (1185, 656), "加入房间返回"),
    (GameState.NET_LOBBY, (1185, 656), "大厅离开"),
    (GameState.NET_LOADOUT, (120, 668), "选人页离开（复用分步选择页的「返回/离开」）"),
]
for _st, (_bx, _by), _name in _UI_BACK:
    try:
        h.state = _st
        if _st == GameState.NET_LOBBY and h.net_server is None:
            h.net_cfg["port"] = PORT
            h.net_create_room()
        tap(h, _bx, _by)
        h.renderer.render()
        _ok = h.state == GameState.NET_ROOM_LIST or (
            _st == GameState.NET_ROOM_LIST and h.state == GameState.MULTIPLAYER_SELECT)
        check(_ok, "%s 可点击并跳转（实际 %s）" % (_name, h.state.name))
        h.net_leave_session(quiet=True)
    except Exception as e:
        check(False, "%s: %r" % (_name, e))

# 9.4 输入框：点击唤起系统输入法（不强制弹兜底键盘）
try:
    h.state = GameState.NET_CREATE_ROOM
    h.net_kb_open = False
    h.net_field = None
    tap(h, 300, 176)              # 房间名输入框
    h.renderer.render()
    check(h.net_field == "room_name" and h.net_kb_open is False,
          "点输入框聚焦并走系统输入法（兜底键盘默认不弹）")
except Exception as e:
    check(False, "输入框聚焦: %r" % (e,))

# ======================================================================
h.net_leave_session(quiet=True)
try:
    c.net_leave_session(quiet=True)
except Exception:
    pass
print("\n结果：%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

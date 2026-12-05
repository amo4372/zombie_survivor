# -*- coding: utf-8 -*-
"""v2.10.4 联机：整屏视角 / 镜像子弹渲染 / 局内聊天可发送

用户报三件事：
  A. 客户端一有主机子弹同步过来就崩：
     AttributeError: '_NetProj' object has no attribute 'draw'
  B. 电脑端当房主时被画成同屏双人分屏，且 P2 触控控件不存在：
     TypeError: 'NoneType' object is not subscriptable
  C. 游戏里发不出消息（局内聊天框键入无效）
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


from config import GameState, GameMode
try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass
from zombie_pkg import Game
from net import GameClient

PORT = 47821


def pump(game, seconds=0.35, dt=1 / 60.0):
    _t = time.time()
    while time.time() - _t < seconds:
        try:
            game.update(dt)
        except Exception as e:
            print("  pump error:", repr(e))
            break
        time.sleep(dt)


def render(game):
    try:
        game.renderer.render()
        return True
    except Exception as e:
        print("  render error:", repr(e))
        return False


# ======================================================================
print("[1] 建房 → 加入 → 开赛（2 名人类）")
h = Game()
h.config.game_mode = GameMode.TIMED
h.net_cfg.update({"room_name": "整屏测试", "port": PORT, "password": "",
                  "player_name": "房主", "teams": 1, "map": 1})
check(h.net_create_room(), "主机建房")
c = Game()
c.config.game_mode = GameMode.TIMED
cl = GameClient("127.0.0.1", PORT, name="小明", password="")
check(cl.connect_now(), "客户端连接")
c.net_client = cl
c.net_role = "client"
c.net_you = cl.you
c.net_lobby = cl.lobby
c.state = GameState.NET_LOBBY
cl.poll()
pump(h, 0.4)
cl.send({"cmd": "ready", "ready": True})
pump(h, 0.3)
check(h.net_host_start(), "开赛")
pump(h, 0.35)
pump(c, 0.35)
h.net_confirm_loadout("突击步枪", "突击手")
cl.send({"cmd": "loadout", "weapon": "霰弹枪", "character": "医护兵",
         "weapon_level": 1, "char_level": 1})
pump(h, 0.8)
pump(c, 0.8)
check(h.state == GameState.PLAYING and c.state == GameState.PLAYING, "双方进入对局")
check(h.human_player_count == 2, "主机认为场上有 2 名人类")
check(getattr(h, "player2", None) is not None, "主机为远端玩家建了 player2")

# ======================================================================
print("[2] 主机不能走同屏分屏（旧版崩点）")
check(h.multiplayer_mode == "net", "multiplayer_mode = net")
check(h.uses_split_screen() is False, "uses_split_screen() = False（整屏视角）")
check(getattr(h, "p2_controls", None) is None, "联机主机确实没有 p2_controls")
_split_called = {"n": 0}
_orig_split = h.renderer._draw_playing_split


def _spy_split():
    _split_called["n"] += 1
    return _orig_split()


h.renderer._draw_playing_split = _spy_split
check(render(h), "主机 2 人对局渲染通过（不崩）")
check(_split_called["n"] == 0, "渲染没有走分屏分支")
h.renderer._draw_playing_split = _orig_split
# 直接调分屏触控绘制也不能崩（p2_controls 为 None）
try:
    h.renderer._draw_touch_controls_split(h, left=False)
    check(True, "p2_controls 缺失时 _draw_touch_controls_split 安全返回")
except Exception as e:
    check(False, "_draw_touch_controls_split: %r" % (e,))

# 同屏双人仍必须分屏（不能把原有功能改坏）
solo = Game()
solo.multiplayer_mode = "same_screen"
solo.player2 = object()
check(solo.uses_split_screen() is True, "同屏双人仍走分屏")
solo.player2 = None
solo.net_leave_session(quiet=True) if hasattr(solo, "net_leave_session") else None

# ======================================================================
print("[3] 客户端镜像子弹（_NetProj）能画")
from zombie_pkg.mix_net import _NetProj
_p = _NetProj(100, 100, 600, 300)
h.projectiles = []
h.enemy_projectiles = []
c.projectiles = [_NetProj(200, 200, -400, 120), _NetProj(400, 300, 0, 0)]
c.enemy_projectiles = [_NetProj(300, 260, 100, 40)]
try:
    _p.draw(c.screen, 0, 0, 1.0)
    check(True, "_NetProj.draw() 可直接调用")
except Exception as e:
    check(False, "_NetProj.draw: %r" % (e,))
check(render(c), "客户端带镜像子弹渲染通过（旧版在此 AttributeError）")
# 真机同款：主机打一枪 → 子弹进快照 → 客户端解析出 _NetProj
try:
    c.net_snap = {"bullets": [[500, 300, 900, 100], [480, 320, -200, 50]],
                  "players": [], "enemies": []}
    c._net_apply_snapshot(1 / 60.0)
    check(len(c.projectiles) == 2 and all(isinstance(x, _NetProj) for x in c.projectiles),
          "快照里的子弹解析成 _NetProj")
    check(render(c), "客户端渲染快照子弹通过")
except Exception as e:
    check(False, "快照子弹: %r" % (e,))

# ======================================================================
print("[4] 局内聊天：键入 → 发送 → 双方可见")
# 主机打开聊天面板并聚焦输入框
h.net_chat_open = True
h.net_chat_draft = ""
h.renderer._net_focus("chat")
pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text="你好"))
h.handle_events()          # 真机主循环顺序：先收事件，再 update，再 draw
render(h)
check(h.net_chat_draft == "你好", "局内输入框收到 TEXTINPUT（旧版恒为空，实际 %r）"
      % (h.net_chat_draft,))
_before = len(h.net_chat_log)
h.renderer._net_submit_field("chat")
pump(h, 0.4)               # 主机自己的消息经服务端事件队列回灌
check(any(m.get("text") == "你好" for m in h.net_chat_log),
      "回车发送 → 自己的聊天记录里出现该消息")
check(getattr(h, "net_field", None) is None, "发送后自动失焦（不再吃掉 WASD/热键）")
pump(c, 0.5)
check(any(m.get("text") == "你好" for m in c.net_chat_log), "客户端收到房主消息")

# 客户端发送 → 主机收到
cl.send({"cmd": "chat", "text": "收到"})
pump(h, 0.5)
check(any(m.get("text") == "收到" for m in h.net_chat_log), "房主收到客户端消息")

# 空消息不发（防脏数据）
_n0 = len(h.net_chat_log)
h.net_send_chat("   ")
check(len(h.net_chat_log) == _n0, "空白消息不发送")

# 局内键盘不再被输入框吞掉
h.renderer._net_focus("chat")
h._handle_keydown(pygame.K_t)
check(getattr(h, "net_field", None) == "chat", "输入框聚焦时局内热键不触发（T 没开技能树）")
h.renderer._net_blur()
h.net_chat_open = False
check(render(h), "关掉聊天面板后渲染通过")

# ======================================================================
print("[5] 收尾")
try:
    h.net_leave_session(quiet=True)
    c.net_leave_session(quiet=True)
except Exception:
    pass

print("\n结果：%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

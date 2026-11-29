# -*- coding: utf-8 -*-
"""v2.9.37 回归：伪神固定、使徒单处决、领域圈分散、结算页文字不重叠。"""
import os, sys, math
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V): sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
pygame.init(); _scr = pygame.display.set_mode((1280, 720))

PASS = FAIL = 0
def check(ok, msg):
    global PASS, FAIL
    if ok: PASS += 1; print("  OK  ", msg)
    else: FAIL += 1; print("  FAIL", msg)

from config import GameState, GameMode, ControlMode
from zombie_pkg import Game
from zombie_pkg.mix_falsegod import (summon_falsegod, update_falsegod,
                                     _update_apostle_zones)

_g = Game()
_g.config.game_mode = GameMode.ENDLESS
_g.config.control_mode = ControlMode.TOUCH
_g.start_game(); _g.state = GameState.PLAYING
_st = summon_falsegod(_g)
check(_st is not None, "伪神遭遇可召唤")
def _pv():
    out = []
    for _nm in ("player", "player2"):
        p = getattr(_g, _nm, None)
        if p is not None and getattr(p, "alive", True):
            out.append(p)
    return out

print("[1] 伪神本体固定")
_god = _st["god"]
_home = _st["god_home"]
check(getattr(_god, "speed", 1.0) == 0.0, "伪神速度归零")
_god.x += 800; _god.y -= 600
update_falsegod(_g, 1.0 / 60)
check(abs(_god.x - _home[0]) < 0.01 and abs(_god.y - _home[1]) < 0.01,
      "强制位移后伪神回到出生点")
_aps = _st["apostles"]
check(all(getattr(a, "speed", 0) > 0 for a in _aps), "4 个使徒仍保有移速")

print("[1b] 王车易位允许伪神位移")
from zombie_pkg.mix_falsegod import _update_castling
_ap_old = [(id(a), float(a.x), float(a.y)) for a in _aps]
_god_old = (float(_god.x), float(_god.y))
_st["castling_t"] = 0.0
_update_castling(_g, _st, _god, _aps, 0.0)
check(any(abs(_god.x - x) < 0.01 and abs(_god.y - y) < 0.01 for _, x, y in _ap_old),
      "易位后伪神移动到某个使徒原位置")
check(any(abs(a.x - _god_old[0]) < 0.01 and abs(a.y - _god_old[1]) < 0.01 for a in _aps),
      "被选中的使徒移动到伪神原位置")
check(_st.get("god_moved_by_skill") is True, "易位标记允许本帧位移")
_new_home = (float(_god.x), float(_god.y))
update_falsegod(_g, 1.0 / 60)
check(abs(_god.x - _new_home[0]) < 0.01 and abs(_god.y - _new_home[1]) < 0.01,
      "易位后伪神停留在新位置")
check(abs(_st["god_home"][0] - _new_home[0]) < 0.01 and
      abs(_st["god_home"][1] - _new_home[1]) < 0.01, "新位置登记为锚点")

print("[2] 全局只允许 1 个使徒处决读条")
for a in _aps:
    a._exe_cd = 0.0
_st["zones"] = []
_st["next_exec_t"] = 0.0
_update_apostle_zones(_g, _st, _aps, _pv(), 0.0)
check(len(_st["zones"]) == 1, "4 个使徒 CD 全好时只开 1 个圈")
_active = _st["zones"][0]["e"]
for a in _aps:
    a._exe_cd = 0.0
_update_apostle_zones(_g, _st, _aps, _pv(), 0.05)
check(len(_st["zones"]) == 1 and _st["zones"][0]["e"] is _active, "已有读条时不会开第二个圈")
z = _st["zones"][0]
z["t"] = z["warn"] - 0.01
_update_apostle_zones(_g, _st, _aps, _pv(), 0.02)
check(len(_st["zones"]) == 0, "读条结算后圈被移除")
check(_st["next_exec_t"] > 0, "结算后进入喘息间隔")

print("[3] 伪神领域圈最多 2 个且分居两侧")
_st["circles"] = []; _st["cast_t"] = 0.0
_update_god_circles = __import__("zombie_pkg.mix_falsegod", fromlist=["_update_god_circles"])._update_god_circles
_players = _pv()
_update_god_circles(_g, _st, _god, _aps, _players, 0.0)
check(1 <= len(_st["circles"]) <= 2, "单次最多生成 2 个领域圈")
if len(_st["circles"]) == 2:
    c0, c1 = _st["circles"]
    dx, dy = c1["x"] - c0["x"], c1["y"] - c0["y"]
    check(math.hypot(dx, dy) >= 300, "两个圈中心明显分开（不叠成必死合圈）")

print("[4] 伪神相关文字无不可渲染符号")
_src = open("zombie_pkg/mix_falsegod.py", encoding="utf-8").read()
check("『" not in _src and "』" not in _src, "移除『』符号")
check("使徒-" in _src and "伪神-" in _src, "改用短横线分隔")
_ui = open("renderer_pkg/draw_ui.py", encoding="utf-8").read()
check("你未能逃出祂的领域 ·" not in _ui, "结算副标题移除中点")

print("[5] 伪神结算页不再文字重叠")
_g.falsegod_executed = True
_g.falsegod_exec_reason = "使徒-处决"
_g.result_title = "你已被伪神处决"
try:
    _g.renderer._draw_game_over()
    check(True, "伪神结算页可绘制且不崩溃")
except Exception as ex:
    check(False, "伪神结算页绘制崩溃: %r" % (ex,))
check("cy + _R + int(52" not in _ui and "cy + _R + int(92" not in _ui,
      "旧版与统计行重叠的坐标已移除")
check("if not _falsegod_ui:" in _ui, "伪神页跳过重复标题绘制")

print("\n===== v2.9.37 快速回归: PASS=%d FAIL=%d =====" % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)

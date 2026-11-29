# -*- coding: utf-8 -*-
"""v2.9.38 回归：回放里的 zones 循环覆盖缩放系数 _z，导致 w2s 崩溃。"""
import os, sys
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

from config import GameState
from replay import ReplayData, ReplayFrame, FreeCamera
from zombie_pkg import Game

_d = ReplayData({"types": ["普通僵尸"], "sample_hz": 30.0}, [
    ReplayFrame(0.0,
                players=[(0.0, 0.0, 100.0, 0.0, 1)],
                enemies=[(1, 0, 80.0, 80.0, 50.0, 50.0, 0.0, 12.0, 1)],
                extra={"zones": [[60.0, 60.0, 90.0, "smoke_zones"],
                                 [120.0, 90.0, 60.0, "fire_zones"]],
                       "bullets": [], "fx": []}),
], [])

_g = Game()
_g.state = GameState.REPLAY
_g.replay_data = _d
_g.replay_playing = True
_g.replay_show_data = False
_g.replay_follow = False
_g.replay_touch_btns = {}
_g.replay_cam = FreeCamera(0.0, 0.0, 1.0)

print("[1] 回放 zones + 存活敌人渲染")
try:
    _g.renderer._draw_replay()
    check(True, "含 zones 与存活敌人的回放帧可正常绘制")
except Exception as ex:
    check(False, "回放绘制崩溃: %r" % (ex,))

print("[2] 源码不再用 _z 做 zones 循环变量")
_src = open("renderer_pkg/draw_replay.py", encoding="utf-8").read()
check("for _z in" not in _src, "不存在覆盖 _z 的循环")
check("for _zz in" in _src, "烟雾区扫描改用独立变量 _zz")

print("\n===== v2.9.38 快速回归: PASS=%d FAIL=%d =====" % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)

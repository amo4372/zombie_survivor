# -*- coding: utf-8 -*-
"""v2.19.3 冒烟测试：出生点校验（不刷墙角 / 不刷墙里 / 不刷圈外）+ 发布产物齐全

用户反馈：有时会刷到圈外，还有刷到地图角落。
"""
import math
import os
import subprocess
import sys
import zipfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from config import GameState, ControlMode
from game import Game

PASS = 0
FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok  {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name} {extra}")


def new_game(pvp=False):
    g = Game()
    g.config.control_mode = ControlMode.KEYBOARD
    if pvp:
        g.config.pvp_enabled = True
        g.multiplayer_mode = "same_screen"
    g.start_game()
    g.state = GameState.PLAYING
    return g


# ---------- 1. 玩家出生点 ----------
g = new_game()
ms = float(g.world.map_size)
for i in range(6):
    g = new_game()
    p = g.player
    _d = math.hypot(p.x - ms / 2.0, p.y - ms / 2.0)
    check(f"[{i}] 出生点不在墙角（距中心 {_d:.0f}px）", _d < 3200.0)
    check(f"[{i}] 出生点不在障碍物里", g.world.is_position_safe(p.x, p.y, 14))
    check(f"[{i}] 出生点不在草丛里", g.world.bush_at(p.x, p.y) is None)
    check(f"[{i}] 出生点在地图边界内", 100 < p.x < ms - 100 and 100 < p.y < ms - 100)

# ---------- 2. PvP：所有玩家在毒圈内 ----------
for i in range(3):
    g = new_game(pvp=True)
    z = g.pvp_zone
    check(f"[pvp{i}] 毒圈存在", bool(z))
    for pn in ("player", "player2"):
        p = getattr(g, pn, None)
        if p is None:
            continue
        _d = math.hypot(p.x - z["cx"], p.y - z["cy"])
        check(f"[pvp{i}] {pn} 在毒圈内（{_d:.0f}/{z['r']:.0f}）", _d <= z["r"])
        check(f"[pvp{i}] {pn} 不在障碍物里", g.world.is_position_safe(p.x, p.y, 14))

# ---------- 3. 工具函数本身 ----------
g = new_game()
random_ok = True
for i in range(20):
    x, y = g.safe_spawn_point(7000 + i * 13, 7000 - i * 7, size=36.0, avoid_bush=True)
    if not g.world.is_position_safe(x, y, 30) or g.world.bush_at(x, y):
        random_ok = False
check("safe_spawn_point 20 次都给安全点", random_ok)

_x, _y = g.spawn_ring_point(g.player.x, g.player.y, 420, 480, size=24.0, min_gap=300.0)
_gap = math.hypot(_x - g.player.x, _y - g.player.y)
check("spawn_ring_point 尊重最小间距", _gap >= 280.0, f"gap={_gap:.0f}")
check("spawn_ring_point 落点安全", g.world.is_position_safe(_x, _y, 18))

# 墙里的复活点要被推出来
_obs = None
for o in g.world.obstacles:
    if not o.get("dead") and o["rect"].width > 40 and o["rect"].height > 40:
        _obs = o
        break
if _obs is not None:
    _wx = _obs["rect"].centerx
    _wy = _obs["rect"].centery
    _rx, _ry = g._zone_safe_point(_wx, _wy)
    check("复活点会被推离墙体", g.world.is_position_safe(_rx, _ry, 14),
          f"({_wx},{_wy}) -> ({_rx:.0f},{_ry:.0f})")

# ---------- 4. 刷怪不刷墙里 ----------
g = new_game()
g.player.hp = g.player.max_hp
_bad_frames = 0
for i in range(1200):
    g.update(0.033)
    for e in list(g.enemies)[:40]:
        if not g.world.is_position_safe(e.x, e.y, 8):
            _bad_frames += 1
            break
check("40 秒内没有敌人刷在墙里", _bad_frames == 0, f"bad_frames={_bad_frames}")

# ---------- 5. 发布产物 ----------
check("一键发布脚本存在", os.path.exists(os.path.join(ROOT, "packaging", "release_all.sh")))
check("上传脚本存在", os.path.exists(os.path.join(ROOT, "packaging", "upload_release.py")))
_r = subprocess.run([sys.executable, "-m", "py_compile",
                     os.path.join(ROOT, "packaging", "upload_release.py")],
                    capture_output=True)
check("上传脚本可编译", _r.returncode == 0)
_arc = "/tmp/_src_probe.zip"
_r = subprocess.run(["git", "archive", "--format=zip", "-o", _arc, "HEAD"],
                    cwd=ROOT, capture_output=True)
_ok = _r.returncode == 0 and os.path.exists(_arc)
if _ok:
    with zipfile.ZipFile(_arc) as z:
        _names = z.namelist()
    _ok = any(n.endswith("version.txt") for n in _names) and any(n.endswith("game.py") for n in _names)
check("git archive 可产出源代码包", _ok)

print(f"\nv2.19.3 冒烟：{PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)

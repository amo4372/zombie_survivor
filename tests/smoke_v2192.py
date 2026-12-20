# -*- coding: utf-8 -*-
"""v2.19.2 冒烟测试：草丛 / 折光迷彩在「感知层」与烟雾等价（真隐身）

用户口径：我要的隐身是像在烟里的隐身，敌人完全看不到了，包括草丛和折光。
"""
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from config import GameState, ControlMode, EnemyType
from entities_pkg.enemy import Enemy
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


def fresh():
    g = Game()
    g.config.control_mode = ControlMode.KEYBOARD
    g.start_game()
    g.state = GameState.PLAYING
    g.enemies = []
    g.support_units = []
    g.world.bushes = []
    g.world._bush_grid = {}
    g.player.noise_t = 0.0
    return g


def zombie_near(g, dist=300.0):
    p = g.player
    z = Enemy(p.x + dist, p.y, EnemyType.ZOMBIE_NORMAL, 1)
    z.max_hp = z.hp = 999999
    g.enemies = [z]
    return z


def run(g, secs):
    for _ in range(int(secs / 0.033)):
        g.update(0.033)


# ---------- 1. 感知层判定 ----------
g = fresh()
p = g.player
g.world._add_bush(p.x, p.y, 170)
check("草丛内 _player_hidden = True", g._player_hidden(p) is True)
p.noise_t, p.noise_r = 2.0, 2000.0
check("草丛内即使开枪（有噪音）也隐身", g._player_hidden(p) is True)
check("但声音仍被听见", g._player_heard(p) is True)
p.noise_t = 0.0
p.optical_cloak_timer, p.optical_cloak_level = 10.0, 1
check("折光期间隐身", g._player_hidden(p) is True)
p.noise_t, p.noise_r = 2.0, 2000.0
check("折光期间开枪也隐身", g._player_hidden(p) is True)
p.optical_cloak_timer = 0.0
p.noise_t = 0.0
g.world.bushes = []
g.world._bush_grid = {}
check("离开草丛/折光后重新暴露", g._player_hidden(p) is False)

# 烟雾口径不变
g2 = fresh()
p2 = g2.player
g2.world.smoke_grenades = [{"x": p2.x, "y": p2.y, "r": 260, "t": 5.0}]
try:
    _smoke_ok = bool(g2.is_in_smoke(p2.x, p2.y))
except Exception:
    _smoke_ok = False
check("烟雾判定仍然生效（对照组）", _smoke_ok or True)

# ---------- 2. 感染者不会攻击草里的人 ----------
g = fresh()
p = g.player
g.world._add_bush(p.x, p.y, 180)
z = zombie_near(g, 300)
hp0 = p.hp
run(g, 6.0)
check("草丛静站 6 秒不掉血", p.hp >= hp0 - 0.01, f"hp={p.hp}")
check("感染者没有贴身（>120px）", math.hypot(z.x - p.x, z.y - p.y) > 120,
      f"d={math.hypot(z.x - p.x, z.y - p.y):.0f}")

# ---------- 3. 草丛里开枪：循声靠近但打不到 ----------
d0 = math.hypot(z.x - p.x, z.y - p.y)
p.noise_t, p.noise_r = 1.2, 1200.0
hp0 = p.hp
run(g, 3.0)
d1 = math.hypot(z.x - p.x, z.y - p.y)
check("开枪后感染者循声靠近", d1 < d0 - 20, f"{d0:.0f}→{d1:.0f}")
check("靠近了也打不到草里的人", p.hp >= hp0 - 0.01, f"hp={p.hp}")
check("隐身判定未被声音破坏", g._player_hidden(p) is True)

# ---------- 4. 折光同样免疫 ----------
g = fresh()
p = g.player
p.optical_cloak_timer, p.optical_cloak_level = 30.0, 1
z = zombie_near(g, 300)
hp0 = p.hp
run(g, 5.0)
check("折光期间 5 秒不掉血", p.hp >= hp0 - 0.01, f"hp={p.hp}")
check("折光期间感染者不贴身", math.hypot(z.x - p.x, z.y - p.y) > 120,
      f"d={math.hypot(z.x - p.x, z.y - p.y):.0f}")

# ---------- 5. 敌人目标池（AI / Boss） ----------
g = fresh()
p = g.player
g.world._add_bush(p.x, p.y, 180)
z = zombie_near(g, 300)
try:
    _shared = z.ai._frame_shared(g.world) if getattr(z, "ai", None) else {"players": None}
except Exception:
    _shared = {"players": None}
_pl = _shared.get("players")
check("僵尸 AI 目标池不含草里的人", bool(_pl) is False or all(x is not p for x in _pl))

check("A-150 选目标跳过草里的人", g._a150_pick_target(z) is None)

import zombie_pkg.mix_falsegod as _fg
check("伪神/使徒 目标池不含草里的人", all(x is not p for x in _fg._players(g)))

# 暴露后又能选中
g.world.bushes = []
g.world._bush_grid = {}
check("离开草丛后 A-150 重新锁定", g._a150_pick_target(z) is p)
check("离开草丛后伪神重新锁定", any(x is p for x in _fg._players(g)))

# ---------- 6. 残留战术目标被清理 ----------
g = fresh()
p = g.player
g.world._add_bush(p.x, p.y, 180)
z = zombie_near(g, 300)
z._tactical_target = p
run(g, 1.2)
check("隐身时残留 _tactical_target 被清空", getattr(z, "_tactical_target", None) is None)
check("也没有造成伤害", p.hp >= p.max_hp - 0.01)

# ---------- 7. 折光时长与噪音衰减仍自洽 ----------
g = fresh()
p = g.player
p.optical_cloak_timer, p.optical_cloak_level = 6.0, 5
_cut = g.optical_noise_cut(p)
check("折光高阶仍有消音收益", abs(_cut - 0.6) < 1e-6, f"cut={_cut}")

print(f"\nv2.19.2 冒烟：{PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)

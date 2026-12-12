# -*- coding: utf-8 -*-
"""v2.12.0 回归：瞄准/射击分离、扇形预瞄、散布与热量、狙击视野、
高速弹漏伤、弑星者参数、尸潮性能。

全部使用真实 Game / Player / Enemy / Weapon 与真实帧推进。
"""
import os
import sys
import math
import time
import random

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


from config import GameState, GameMode, ControlMode, WeaponType, EnemyType
try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass

from zombie_pkg import Game
from zombie_pkg.mix_playing import projectile_enemy_order
from entities_pkg.enemy import Enemy
from weapons import Weapon


def new_game(coop=False, touch=True):
    g = Game()
    g.config.control_mode = ControlMode.TOUCH if touch else ControlMode.KEYBOARD
    g.config.game_mode = GameMode.ENDLESS
    g.multiplayer_mode = "same_screen" if coop else "single"
    g.start_game()
    g.state = GameState.PLAYING
    g.enemies = []
    return g


def touch(g, events):
    g.touch_events = list(events)


# --------------------------------------------------------------------------
print("[1] 瞄准摇杆 / 射击按钮分离")
g = new_game()
a, s = g.aim_button, g.touch_buttons["shoot"]
_d = math.hypot(a.base_x - s.base_x, a.base_y - s.base_y)
check(_d > (a.base_radius + s.base_radius), f"单机 aim/shoot 不重叠（距离 {_d:.0f}）")
check(a.is_shooting is False, "瞄准摇杆初始不开火")
check(not hasattr(a, "label"), "瞄准摇杆没有射击按钮语义")

# 点中心不改朝向
g.player.facing_angle = 77.0
touch(g, [{"type": "down", "pos": (a.base_x, a.base_y), "id": 1}])
g.update(1 / 60)
check(abs(g.player.facing_angle - 77.0) < 0.01, "点瞄准摇杆中心不改变朝向")
check(g.player.aiming is True, "按住瞄准摇杆进入瞄准态")

# 拖动改朝向
touch(g, [{"type": "move", "pos": (a.base_x - 100, a.base_y), "id": 1}])
g.update(1 / 60)
check(abs(abs(g.player.facing_angle) - 180.0) < 1.0, "拖动瞄准摇杆改变朝向（左 180°）")

# 瞄准期间不开火
for _ in range(30):
    touch(g, [])
    g.update(1 / 60)
check(len(g.projectiles) == 0, "只按瞄准摇杆不会开火")
touch(g, [{"type": "up", "pos": (a.base_x - 100, a.base_y), "id": 1}])
g.update(1 / 60)

# 点击射击按钮 => 单发（换成有弹药的 SMG，便于数弹药）
g.player.weapons = [Weapon(WeaponType.SMG)]
g.player.current_weapon_index = 0
_w0 = g.player.get_current_weapon().current_ammo
touch(g, [{"type": "down", "pos": (s.base_x, s.base_y), "id": 2}])
g.update(1 / 60)
check(g.player.get_current_weapon().current_ammo == _w0 - 1, "点射击按钮发射单发")
for _ in range(30):
    touch(g, [])
    g.update(1 / 60)
check(g.touch_buttons["shoot"].pressed is True, "射击按钮保持按住态")
# 长按连发（手枪 0.38s 冷却）
for _ in range(50):
    touch(g, [])
    g.update(1 / 60)
check(g.player.get_current_weapon().current_ammo <= _w0 - 5,
      f"长按射击按钮连续发射（剩余弹药 {g.player.get_current_weapon().current_ammo}/{_w0}）")
touch(g, [{"type": "up", "pos": (s.base_x, s.base_y), "id": 2}])
g.update(1 / 60)

# --------------------------------------------------------------------------
print("[2] 扇形预瞄：所有武器都有、随时间收窄、无中心直线")
from renderer_pkg import draw_play as _dp
_src = open(os.path.join(ROOT, "renderer_pkg", "draw_play.py"), encoding="utf-8").read()
check("draw_charge_spread_fan" in _src, "扇形绘制函数存在")
check("_aim_on = bool(getattr(_owner, 'aiming', False))" in _src, "瞄准摇杆驱动所有武器扇形")
# 函数体内不应再有沿 facing_angle 的中心直线
_fan_src = _src[_src.index("def draw_charge_spread_fan"):]
_fan_src = _fan_src[:_fan_src.index("def draw_bullet_tracers")]
check("math.radians(_ang)) * _R" not in _fan_src, "扇形没有中心瞄准直线")

g = new_game()
_fans = {}
for wt in (WeaponType.PISTOL, WeaponType.SMG, WeaponType.RIFLE, WeaponType.AWP,
           WeaponType.RAILGUN, WeaponType.PLASMA_SNIPER):
    g.player.weapons = [Weapon(wt)]
    g.player.current_weapon_index = 0
    g.player.aim_hold_time = 0.0
    g.player.update_aim_state(True, 0.0)
    _f0 = g.player.aim_fan_half
    g.player.aim_hold_time = 2.4
    g.player.update_aim_state(True, 0.0)
    _f1 = g.player.aim_fan_half
    _fans[wt] = (_f0, _f1)
    check(_f0 > 0.08 and _f1 < _f0 * 0.55,
          f"{getattr(g.player.get_current_weapon(), 'name', wt)} 扇形 {_f0:.3f}→{_f1:.3f} 收窄")
check(_fans[WeaponType.PLASMA_SNIPER][1] <= 0.0065,
      f"狙击最终扇形极紧（{_fans[WeaponType.PLASMA_SNIPER][1]:.4f} rad）")
check(_fans[WeaponType.RIFLE][0] >= 0.34,
      f"步枪起手扇形更大（{_fans[WeaponType.RIFLE][0]:.3f} rad）")
check(_fans[WeaponType.RIFLE][0] > _fans[WeaponType.SMG][0] > _fans[WeaponType.PLASMA_SNIPER][0],
      "起手宽度：步枪 > 冲锋枪 > 狙击")
_ps = Weapon(WeaponType.PLASMA_SNIPER)
check(getattr(_ps, "rarity", "") == "传说", f"弑星者品质为传说（{getattr(_ps, 'rarity', '-')}）")
check(float(getattr(_ps, "range", 0) or 0) >= 10000,
      f"弑星者射程极大幅提升（{float(getattr(_ps, 'range', 0)):.0f}）")

# 连续开火：扇形扩大 + 抖动（v2.12.1）
g = new_game()
g.player.weapons = [Weapon(WeaponType.SMG)]
g.player.current_weapon_index = 0
a, sbtn = g.aim_button, g.touch_buttons["shoot"]
touch(g, [{"type": "down", "pos": (a.base_x, a.base_y), "id": 1},
          {"type": "move", "pos": (a.base_x + 90, a.base_y - 60), "id": 1}])
g.update(1 / 60)
touch(g, [{"type": "down", "pos": (sbtn.base_x, sbtn.base_y), "id": 2}])
g.update(1 / 60)
_fans_seq = []
for _ in range(90):
    touch(g, [])
    g.update(1 / 60)
    _fans_seq.append(g.player.aim_fan_half)
_bloom = max(_fans_seq)
check(_bloom > _fans_seq[0] * 1.4,
      f"连续开火扇形明显扩大（{_fans_seq[0]:.3f}→{_bloom:.3f}）")
check(g.player.aim_fan_jitter > 0.02,
      f"连续开火扇形抖动（jitter={g.player.aim_fan_jitter:.3f}）")
check(g.player.aim_fan_jitter <= 0.055,
      f"抖动已削弱（jitter={g.player.aim_fan_jitter:.3f} ≤ 0.055）")
check(g.player.get_current_weapon().heat > 0.3,
      f"连续开火热量累积（heat={g.player.get_current_weapon().heat:.2f}）")

# 不强制 aim/shoot 分离：HUD 里设成同坐标就保持同坐标
g = new_game()
g.config.hud_layout = {"aim": [777, 555], "shoot": [777, 555]}
g._apply_layout_to(g.config.hud_layout)
check(g.aim_button.base_x == 777 and g.touch_buttons["shoot"].base_x == 777,
      "HUD 允许玩家把瞄准/射击放回同一位置")

# 狙击瞄准拉远视野
g.player.weapons = [Weapon(WeaponType.PLASMA_SNIPER)]
g.player.current_weapon_index = 0
g.player.aiming = True
g.player.aim_hold_time = 1.0
g.player.update_aim_state(True, 0.0)
g.update_dynamic_zoom_for(g.camera, g.player, 1 / 60)
check(g.camera.zoom <= 0.65, f"狙击瞄准视野拉远（zoom={g.camera.zoom:.2f}）")
g.player.weapons = [Weapon(WeaponType.PISTOL)]
g.player.current_weapon_index = 0
g.player.update_aim_state(True, 0.0)
for _ in range(40):
    g.update_dynamic_zoom_for(g.camera, g.player, 1 / 60)
check(g.camera.zoom >= 0.95, f"普通武器瞄准不拉远（zoom={g.camera.zoom:.2f}）")

# --------------------------------------------------------------------------
print("[3] 散布：初始小、瞄准收束、连续开火变大、停火衰减")
w = Weapon(WeaponType.SMG)
class _P:
    aiming = False
    aim_settle = 0.0
p = _P()
_hip = w.effective_spread(p)
p.aiming = True
p.aim_settle = 0.0
_s0 = w.effective_spread(p)
p.aim_settle = 1.0
_s1 = w.effective_spread(p)
check(_s0 <= 0.08 and _s1 < _s0 * 0.3, f"瞄准收束 {_s0:.3f}→{_s1:.3f}")
check(_hip <= 0.08, f"腰射初始散布很小（{_hip:.3f}）")
w.heat = 1.0
check(w.effective_spread(p) > _s1 * 3.0, "满热时散布显著变大")
w.update(2.0)
check(w.heat < 0.8, f"停火 2 秒热量衰减（heat={w.heat:.2f}）")

# --------------------------------------------------------------------------
print("[4] 弑星者（等离子狙击）参数与高速弹结算顺序")
pl = Weapon(WeaponType.PLASMA_SNIPER)
check(pl.pierce >= 10, f"弑星者穿透 {pl.pierce}（不再打两三只就停）")
check(pl.speed >= 90 and pl.range >= 3000, f"超高速超远射程 speed={pl.speed} range={pl.range}")
check(pl.ignore_cover and pl.is_plasma and pl.is_sniper, "无视掩体 / 等离子 / 狙击标签齐全")
check(pl.spread > 0, f"弑星者有基础散布（{pl.spread}）")

g = new_game()
ens = [Enemy(300 + i * 300, 1000, EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty) for i in range(3)]
g.enemies = ens
_proj = pl.fire(100, 1000, 0, 1.0, 1.0, player=g.player)[0]
_order = projectile_enemy_order(_proj, list(reversed(ens)))
check([e.x for e in _order] == [300, 600, 900], "高速弹按弹道投影由近到远结算（近处不漏伤）")

# --------------------------------------------------------------------------
print("[5] P2 同屏双人：瞄准/射击分离、只有摇杆改朝向")
g = new_game(coop=True)
p2 = g.player2
p2.weapons = [Weapon(WeaponType.SMG)]
p2.current_weapon_index = 0
a2, s2 = g.p2_controls["aim"], g.p2_controls["shoot"]
check(math.hypot(a2.base_x - s2.base_x, a2.base_y - s2.base_y) > (a2.base_radius + s2.base_radius),
      "P2 aim/shoot 不重叠")
p2.facing_angle = 123.0
touch(g, [{"type": "down", "pos": (a2.base_x, a2.base_y), "id": 11}])
g.update(1 / 60)
check(abs(p2.facing_angle - 123.0) < 0.01, "P2 点瞄准中心不改朝向")
check(p2.aiming is True, "P2 按住瞄准进入瞄准态")
_a0 = p2.get_current_weapon().current_ammo
for _ in range(20):
    touch(g, [])
    g.update(1 / 60)
check(p2.get_current_weapon().current_ammo == _a0, "P2 只瞄准不开火")
touch(g, [{"type": "move", "pos": (a2.base_x - 100, a2.base_y), "id": 11}])
g.update(1 / 60)
check(abs(abs(p2.facing_angle) - 180.0) < 1.0, "P2 拖动瞄准改朝向")
touch(g, [{"type": "up", "pos": (a2.base_x - 100, a2.base_y), "id": 11}])
g.update(1 / 60)
touch(g, [{"type": "down", "pos": (s2.base_x, s2.base_y), "id": 12}])
g.update(1 / 60)
check(p2.get_current_weapon().current_ammo == _a0 - 1, "P2 射击按钮正常开火")
touch(g, [{"type": "up", "pos": (s2.base_x, s2.base_y), "id": 12}])
g.update(1 / 60)

# --------------------------------------------------------------------------
print("[6] 尸潮性能：300 只僵尸 60 帧")
g = new_game()
try:
    g.config.difficulty = 9
except Exception:
    pass
for i in range(300):
    a = random.random() * 6.283
    d = random.uniform(80, 900)
    g.enemies.append(Enemy(g.player.x + math.cos(a) * d, g.player.y + math.sin(a) * d,
                           EnemyType.ZOMBIE_NORMAL, 2, g.config.difficulty))
_t = time.time()
for _ in range(60):
    g.update(1 / 60)
_el = time.time() - _t
check(_el < 8.0, f"300 僵尸 60 帧耗时 {_el:.2f}s（目标 <8s）")

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
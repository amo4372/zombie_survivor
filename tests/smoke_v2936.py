# -*- coding: utf-8 -*-
"""v2.9.36 回归：敌人几何体颜色容错、P2 近战挥砍伤害/PvP。"""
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

from config import GameState, ControlMode, GameMode, EnemyType, WeaponType
from entities_pkg.enemy import Enemy
from weapons import Weapon
from zombie_pkg import Game

print("[1] 敌人几何体颜色容错")
_e = Enemy(300, 300, EnemyType.ZOMBIE_NORMAL, 1, "普通")
_e.color = [300, -5, 100, 0.5]   # 越界 list：旧版 (*color[:3], alpha) 会 invalid color
try:
    _e.draw(_scr, 0, 0, pygame.font.Font(None, 18), 1.0, None)
    check(True, "越界 list 颜色可绘制")
except Exception as ex:
    check(False, "越界 list 颜色绘制崩溃: %r" % (ex,))
_e.color = "red"
try:
    _e.draw(_scr, 0, 0, pygame.font.Font(None, 18), 1.0, None)
    check(True, "字符串颜色可回退绘制")
except Exception as ex:
    check(False, "字符串颜色绘制崩溃: %r" % (ex,))
_e.is_phantom = True; _e.invisible = True
try:
    _e.draw(_scr, 0, 0, pygame.font.Font(None, 18), 1.0, None)
    check(True, "半透明幻影绘制不崩")
except Exception as ex:
    check(False, "半透明幻影绘制崩溃: %r" % (ex,))

print("[2] P2 近战")
_gm = Game(); _gm.multiplayer_mode = "same_screen"
_gm.config.control_mode = ControlMode.TOUCH
_gm.config.game_mode = GameMode.ENDLESS
_gm.config.pvp_enabled = True
_gm.start_game(); _gm.state = GameState.PLAYING
_p1, _p2 = _gm.player, getattr(_gm, "player2", None)
check(_p2 is not None, "双人局 P2 存在")
_w = Weapon(WeaponType.KNIFE)
_p2.weapons = [_w]; _p2.current_weapon_idx = 0
_gm.enemies.clear()
_t = Enemy(_p2.x + 45, _p2.y, EnemyType.ZOMBIE_NORMAL, 1, "普通")
_gm.enemies.append(_t)
_hp0 = _t.hp
_gm._p2_melee_strike(_p2, _w, 0.0)
check(_t.hp < _hp0, "P2 近战对僵尸造成伤害")
check(_w.melee_attack_triggered is False, "挥砍后消耗触发标记")
_p1.team_id = 0; _p2.team_id = 1
_p1.x, _p1.y = _p2.x + 40, _p2.y
_php = _p1.hp
_gm._p2_melee_strike(_p2, _w, 0.0)
check(_p1.hp < _php, "P2 近战可命中敌方玩家")
_p2.x, _p2.y = _p1.x - 40, _p1.y
_self_hp = _p2.hp
_gm._p2_melee_strike(_p2, _w, 0.0)
check(_p2.hp == _self_hp, "P2 近战不误伤自己")
_src = open("zombie_pkg/mix_multi.py", encoding="utf-8").read()
check("melee_attack_triggered" in _src and "_p2_melee_strike" in _src,
      "P2 射击流程已消费近战触发")

print("\n===== v2.9.36 快速回归: PASS=%d FAIL=%d =====" % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)

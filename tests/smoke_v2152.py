# -*- coding: utf-8 -*-
"""v2.15.2 回归：机动支援体积/运兵车定位/僵尸可攻击/减伤、
游隼与猎隼建模、PvP 可击毁援军、士兵跟随。"""
import os, sys, math, types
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
        PASS += 1; print("  OK  ", msg)
    else:
        FAIL += 1; print("  FAIL", msg)

try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass

from config import GameState, GameMode, ControlMode, SkillType
from zombie_pkg import Game
from entities_pkg import Enemy
from weapons import Projectile
from ai_pkg.zombie_ai import SupportTarget

def new_game(mp=False):
    g = Game()
    g.config.control_mode = ControlMode.TOUCH
    g.config.game_mode = GameMode.ENDLESS
    g.multiplayer_mode = "same_screen" if mp else "single"
    g.start_game()
    g.state = GameState.PLAYING
    g.enemies = []
    return g

print("[1] 机动支援：运兵车只运人，士兵与坦克才有战斗力")
g = new_game()
sk = g.player.skill_tree.get_skill(SkillType.MILITARY_SUPPORT)
sk.current_level = 1
g._skill_military_support()
apc = [u for u in g.support_units if u["kind"] == "apc"][0]
inf = [u for u in g.support_units if u["kind"] == "rifle"]
check(apc["combat"] is False and apc["damage"] == 0, "1 级运兵车不参战")
check(all(u["combat"] and u["size"] == 16 for u in inf), "士兵体积与玩家一致（16）")
check(all(u["damage"] <= 30 for u in inf), "士兵伤害已下调")

g.support_units = []
sk.current_level = 3
g._skill_military_support()
tank = [u for u in g.support_units if u["kind"] == "tank"][0]
check(tank["size"] >= 54, "坦克体积明显大于步兵")
check(tank["damage"] <= 220, "坦克伤害已下调")

print("[2] 僵尸 AI 会把援军当目标")
g = new_game()
sk = g.player.skill_tree.get_skill(SkillType.MILITARY_SUPPORT)
sk.current_level = 3
g._skill_military_support()
u = [x for x in g.support_units if x["kind"] == "shield"][0]
e = Enemy(u["x"] + 18, u["y"], "tank", 1, g.config.difficulty)
e.ai_rl = g.ai_controller
e.hp = e.max_hp = 9000
e.damage = 40
g.enemies = [e]
g.ai_controller.decide(e, g.player, g.world, g.enemies)
tt = getattr(e, "_tactical_target", None)
check(isinstance(tt, SupportTarget) and abs(tt.x - u["x"]) < 2, "僵尸战术目标切到士兵")

hp0 = u["hp"]
for _ in range(60):
    g._update_support_units(0.016)
check(u["hp"] < hp0, "僵尸近身可持续消耗士兵生命")

print("[3] 敌方玩家子弹可击毁援军")
g = new_game(mp=True)
g.config.pvp_enabled = True
g.player.team_id = 1
g.player2.team_id = 2
g.player2.x = g.player.x + 300
g.player2.y = g.player.y
sk = g.player.skill_tree.get_skill(SkillType.MILITARY_SUPPORT)
sk.current_level = 1
g._skill_military_support()
u = [x for x in g.support_units if x["kind"] == "rifle"][0]
p = Projectile(u["x"] - 30, u["y"], 1, 0, 50, 600, (255, 0, 0), 4)
p.owner = g.player2
g.projectiles = [p]
for _ in range(45):
    g._update_playing(0.016)
check(u["hp"] < u["max_hp"], "PvP 子弹命中援军并扣血")

print("[4] 士兵跟随召唤者")
g = new_game()
sk = g.player.skill_tree.get_skill(SkillType.MILITARY_SUPPORT)
sk.current_level = 1
g._skill_military_support()
u = [x for x in g.support_units if x["kind"] == "rifle"][0]
d0 = math.hypot(u["x"] - g.player.x, u["y"] - g.player.y)
g.player.x += 320
for _ in range(220):
    g._update_support_units(0.016)
d1 = math.hypot(u["x"] - g.player.x, u["y"] - g.player.y)
check(d1 < 260, "士兵向召唤者靠拢")

print(f"\n结果: {PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)
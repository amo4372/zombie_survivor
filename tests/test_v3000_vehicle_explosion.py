# -*- coding: utf-8 -*-
"""v3.0.0 载具受敌方爆炸物/范围伤害结算专项。

覆盖：
1. 司机在车时，敌炮击 / 爆炸伤害转扣载具耐久，玩家本体不掉血，take_damage 返回实际承伤；
2. 同阵营乘客在车时同样转扣载具；
3. 载具耐久归零 → 报废下车、召唤 CD；车毁后再受爆炸由玩家本体承担；
4. 敌方世界炮击（enemy_fired）落地：扣驾驶载具、可摧毁停放载具并在更新时移除；
5. 停放载具归属规则：自己/同队的爆炸不误伤，PvP 敌方爆炸可摧毁；
6. 玩家导弹/空袭（_explode_airstrike）集成不报错且不炸自己的停放车。
"""
import os
import sys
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


from config import GameState, GameMode, ControlMode, SkillType
try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass

from zombie_pkg import Game
from zombie_pkg.game_core import GameCore
from entities_pkg.vehicles import Vehicle


def new_game(coop=False, pvp=False):
    g = Game()
    g.config.control_mode = ControlMode.KEYBOARD
    g.config.game_mode = GameMode.ENDLESS
    g.multiplayer_mode = "same_screen" if coop else "single"
    g.start_game()
    g.state = GameState.PLAYING
    if coop and pvp:
        g.config.pvp_enabled = True
        g.player.team_id = 0
        g.player2.team_id = 1
        g.player.x, g.player.y = 1500, 1000
        g.player2.x, g.player2.y = 1100, 1000
    return g


def make_vehicle(g, p, vtype="truck", level=1):
    veh = Vehicle(vtype, p.x, p.y, level=level)
    veh.owner = p
    veh.owner_team = int(getattr(p, "team_id", 0) or 0)
    p.vehicle = veh
    return veh


def make_parked(p, x, y):
    veh = Vehicle("truck", x, y, level=1)
    veh.parked = True
    veh.owner = None
    veh.driver = None
    veh.owner_team = -1
    veh.parked_by = p
    return veh


# ============ 1. 司机：敌炮击转扣载具 + 返回实际承伤 ============
print("[1] 司机在车：敌方炮击/爆炸转扣载具，玩家不掉血，返回值>0")
g = new_game()
p = g.player
p.invincible_timer = 0.0
p.downed = False
veh = make_vehicle(g, p)
_hp0 = float(p.hp)
_vh0 = float(veh.hp)
_ret = p.take_damage(500, damage_type="explosion", bypass_dodge=True)
check(isinstance(_ret, (int, float)) and _ret > 0,
      "载具承伤 take_damage 返回实际扣血（%s），不再固定返回 0" % _ret)
check(veh.hp < _vh0, "载具耐久下降（%.0f -> %.0f）" % (_vh0, veh.hp))
check(abs(float(p.hp) - _hp0) < 1e-6, "司机本体不掉血（hp=%.1f）" % p.hp)
check(abs((_vh0 - float(veh.hp)) - float(_ret)) < 1.0,
      "返回值等于载具实际耐久下降（%.1f vs %.1f）" % (_ret, _vh0 - veh.hp))

# 敌方世界炮击入口（_damage_players_near）
_vh1 = float(veh.hp)
g._damage_players_near(p.x, p.y, 140, 300, dtype="explosion", from_front=False)
check(veh.hp < _vh1, "敌炮击 AOE 同样转扣载具（%.0f -> %.0f）" % (_vh1, veh.hp))

# ============ 2. 乘客：同阵营 P2 受击转扣载具 ============
print("[2] 乘客在车：伤害转扣载具，乘客不掉血")
g2 = new_game(coop=True)
p1, p2 = g2.player, g2.player2
p1.team_id = p2.team_id = 0
p1.x = p2.x = 3000.0
p1.y = p2.y = 3000.0
veh2 = make_vehicle(g2, p1)
check(veh2.add_passenger(p2) is True and p2.riding_vehicle is veh2, "P2 成为乘客")
_hp2 = float(p2.hp)
_vh2 = float(veh2.hp)
g2._damage_players_near(p2.x, p2.y, 140, 300, dtype="explosion", from_front=False)
check(veh2.hp < _vh2, "乘客受击扣载具耐久（%.0f -> %.0f）" % (_vh2, veh2.hp))
check(abs(float(p2.hp) - _hp2) < 1e-6, "乘客本体不掉血（hp=%.1f）" % p2.hp)

# ============ 3. 车毁：下车 + CD；车毁后玩家吃伤害 ============
print("[3] 载具报废：全员下车、召唤 CD；车毁后伤害由玩家承担")
g3 = new_game()
p3 = g3.player
p3.invincible_timer = 0.0
p3.downed = False
veh3 = make_vehicle(g3, p3)
veh3.add_passenger(g3.player2) if hasattr(g3, "player2") and g3.player2 else None
veh3.take_damage(99999, "explosion")
check(veh3.dead is True, "载具耐久归零标记报废")
g3._vehicle_destroyed()
check(p3.vehicle is None, "报废后司机脱离载具")
check(SkillType.VEHICLE_SUMMON in p3.active_skills, "报废写入召唤冷却")
if getattr(g3, "player2", None) is not None:
    check(g3.player2.riding_vehicle is None, "报废后乘客全部下车")
_hp3 = float(p3.hp)
p3.take_damage(60, damage_type="explosion", bypass_dodge=True)
check(float(p3.hp) < _hp3, "车毁后再受爆炸由玩家本体扣血（%.1f -> %.1f）"
      % (_hp3, p3.hp))

# ============ 4. 敌方炮击集成：驾驶载具 + 停放载具 ============
print("[4] 敌方世界炮击 _artillery_impact(enemy_fired)")
g4 = new_game()
p4 = g4.player
p4.invincible_timer = 0.0
veh4 = make_vehicle(g4, p4)
_vh4 = float(veh4.hp)
g4._artillery_impact({"tx": p4.x, "ty": p4.y, "radius": 140, "damage": 300,
                      "enemy_fired": True, "team": 99})
check(veh4.hp < _vh4, "敌炮击落地扣驾驶载具耐久（%.0f -> %.0f）" % (_vh4, veh4.hp))

parked4 = make_parked(p4, p4.x + 320, p4.y)
g4.parked_vehicles = [parked4]
_ph4 = float(parked4.hp)
g4._artillery_impact({"tx": parked4.x, "ty": parked4.y, "radius": 150,
                       "damage": 300, "enemy_fired": True, "team": 99})
check(parked4.hp < _ph4, "敌炮击可摧毁落点附近的停放载具（%.0f -> %.0f）"
      % (_ph4, parked4.hp))
parked4.take_damage(99999, "explosion")
g4._update_parked_vehicles(0.016)
check(parked4 not in g4.parked_vehicles, "报废停放车在更新时从 parked_vehicles 移除")

# ============ 5. 停放车归属：自己不炸、敌方炸（轻量 TargetMixin） ============
print("[5] 停放载具爆炸归属规则")


class _FakeP:
    def __init__(self, team):
        self.team_id = team


class _FakeFx:
    def spawn_explosion(self, *a, **k):
        pass


class _FakeCam:
    def shake(self, *a, **k):
        pass


h = Game.__new__(Game)
h.damage_numbers = []
h.particles = _FakeFx()
h.camera = _FakeCam()
h.floating_texts = []
p_me = _FakeP(0)
p_enemy = _FakeP(1)
my_car = Vehicle("truck", 0, 0, level=1)
my_car.parked = True
my_car.owner = None
my_car.owner_team = -1
my_car.parked_by = p_me
h.parked_vehicles = [my_car]

n_self = h._damage_parked_vehicles_near(0, 0, 220, 400, owner=p_me, enemy_world=False)
check(n_self == 0 and my_car.hp == my_car.max_hp,
      "自己/同队玩家的爆炸不伤害自己停放的车（命中 %s，hp %.0f）"
      % (n_self, my_car.hp))
n_enemy = h._damage_parked_vehicles_near(0, 0, 220, 400, owner=p_enemy, enemy_world=False)
check(n_enemy == 1 and my_car.hp < my_car.max_hp,
      "PvP 敌方玩家爆炸可摧毁我方停放车（命中 %s，hp %.0f）"
      % (n_enemy, my_car.hp))
n_world = h._damage_parked_vehicles_near(0, 0, 220, 99999, owner=None, enemy_world=True)
check(my_car.dead, "无主敌方世界伤害可直接摧毁停放车")

# ============ 6. _explode_airstrike 集成：玩家导弹不误伤自己停车 ============
print("[6] 制导导弹/空袭爆炸集成 _explode_airstrike")
g6 = new_game()
p6 = g6.player
g6.enemies.clear()
car6 = make_parked(p6, p6.x + 220, p6.y)
g6.parked_vehicles = [car6]
g6._explode_airstrike(p6.x + 220, p6.y, ["basic"], False,
                      owner=p6, impact_r=200)
check(car6.hp == car6.max_hp, "玩家自己的导弹/空袭不炸自己停放的车（hp=%.0f）" % car6.hp)

# ============ 7. 源码契约 ============
print("[7] 源码契约")
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)


def read(rel):
    with open(os.path.join(root, rel), "r", encoding="utf-8") as f:
        return f.read()


veh_src = read(os.path.join("entities_pkg", "vehicles.py"))
ply_src = read(os.path.join("entities_pkg", "player.py"))
tgt_src = read(os.path.join("zombie_pkg", "mix_targets.py"))
eff_src = read(os.path.join("zombie_pkg", "mix_effects.py"))
skl_src = read(os.path.join("zombie_pkg", "mix_skills.py"))
check("return max(0.0, _before - float(self.hp))" in veh_src, "Vehicle.take_damage 返回实际扣血")
check(ply_src.count("_rv_applied") >= 1 and ply_src.count("_veh_applied") >= 1,
      "玩家两处载具转移都回传实际承伤")
check("def _damage_parked_vehicles_near" in tgt_src, "停放载具范围伤害方法已落地")
check("_damage_parked_vehicles_near" in eff_src, "导弹/空袭爆炸接入停放载具结算")
check(skl_src.count("_damage_parked_vehicles_near") >= 2,
      "敌方炮击与玩家炮击两条落地路径都接入")

print(f"\n结果：通过 {PASS} 项，失败 {FAIL} 项")
sys.exit(1 if FAIL else 0)

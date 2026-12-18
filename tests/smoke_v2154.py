# -*- coding: utf-8 -*-
"""v2.15.4 回归：持续施法只锁自身技能、游隼极低耐久与航时 HUD、
机动支援削弱与环形护卫、联机房客世界段同步。"""
import os, sys, math
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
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

from config import GameState, GameMode, ControlMode, SkillType, WeaponType, EnemyType
from zombie_pkg import Game
from entities_pkg.enemy import Enemy
from weapons import Projectile


def new_game(mp=False):
    g = Game()
    g.config.control_mode = ControlMode.TOUCH
    g.config.game_mode = GameMode.ENDLESS
    g.multiplayer_mode = "same_screen" if mp else "single"
    if mp:
        g.coop_player_count = 2
    g.start_game()
    g.state = GameState.PLAYING
    g.enemies = []
    return g


def unlock(pl, st, lv=1):
    sk = pl.skill_tree.get_skill(st)
    if sk is not None:
        sk.current_level = lv
    return sk


print("[1] 持续施法只阻塞它自己")
g = new_game()
p1 = g.player
p1.x, p1.y = 1000.0, 1000.0
unlock(p1, SkillType.SCAN, 1)
unlock(p1, SkillType.DASH, 1)
unlock(p1, SkillType.GRENADE, 1)
check(g._use_skill(SkillType.SCAN) is True, "战术扫描释放成功")
check(g._use_skill(SkillType.SCAN) is False, "扫描期间不能重复释放扫描")
check(g._use_skill(SkillType.DASH) is True, "扫描期间**冲刺仍可释放**（旧版被一起锁死）")
check(SkillType.DASH in p1.active_skills, "冲刺照常进入自己的冷却")
check(g._use_skill(SkillType.GRENADE) is True, "扫描期间手雷也可以释放")
check(g._is_channeling_scan(p1), "扫描施法状态未被其他技能打断")

g2 = new_game(mp=True)
p2 = g2.player2
unlock(p2, SkillType.SCAN, 1)
unlock(p2, SkillType.DASH, 1)
g2._use_skill_p2(SkillType.SCAN)
check(g2._is_channeling_scan(p2), "P2 战术扫描进入施法状态")
_st2 = g2._scan_states().get(id(p2))
check(isinstance(_st2, dict) and _st2.get("owner") is p2, "扫描状态归属 P2")
_p2cd_before = dict(p2.active_skills)
g2._use_skill_p2(SkillType.DASH)
check(SkillType.DASH in p2.active_skills, "P2 扫描期间仍能释放冲刺（只锁扫描本身）")
check(SkillType.SCAN not in p2.active_skills, "P2 扫描仍在施法中，尚未进冷却")
g2._use_skill_p2(SkillType.SCAN)
check(abs(float(g2._scan_states().get(id(p2), {}).get("t", 0.0))) < 1e-6,
      "P2 重复扫描被拒绝（计时没有被刷新）")

print("[2] 游隼极低耐久：敌方一发即击毁")
g = new_game()
p1 = g.player
p1.x, p1.y = 1000.0, 1000.0
p1.facing_angle = 0.0
unlock(p1, SkillType.SUICIDE_DRONE, 1)
g.drone_swarm = []
g._skill_suicide_drone(angle=0.0, distance_ratio=0.3)
_d0 = g.drone_swarm[0]
check(float(_d0["max_hp"]) <= 10.0, "蜂群耐久极低（≤10）")
_d0["delay"] = 0.0
g.enemy_projectiles = [Projectile(float(_d0["x"]), float(_d0["y"]), 0.0, 0.0,
                                  12, 400, (255, 120, 110), 5)]
g._update_drones(0.016)
check(not _d0.get("alive", True), "一发 12 伤害的子弹就能击落无人机")

g = new_game()
p1 = g.player
unlock(p1, SkillType.GUIDED_ROCKET, 1)
check(g._skill_guided_rocket() is True, "巡航弹发射成功")
_gr = g.guided_rocket
check(float(_gr["max_hp"]) <= 20.0, "巡航弹耐久极低（≤20）")
check(float(_gr.get("timer_max", 0)) > 0, "记录总航时用于进度条")
g.enemy_projectiles = [Projectile(float(_gr["x"]), float(_gr["y"]), 0.0, 0.0,
                                  22, 400, (255, 120, 110), 5)]
g._update_guided_rocket(0.016)
check(g.guided_rocket is None and g.missile_view is None, "一发子弹即打爆巡航弹并退出视角")

print("[3] 巡航弹航时显示")
g = new_game()
p1 = g.player
unlock(p1, SkillType.GUIDED_ROCKET, 2)
g.enemy_projectiles = []
g._skill_guided_rocket()
_t0 = float(g.guided_rocket["timer"])
for _ in range(30):
    g._update_guided_rocket(0.016)
_t1 = float(g.guided_rocket["timer"])
check(_t1 < _t0, "航时随飞行递减（HUD 可显示剩余秒数）")
check(abs((_t0 - _t1) - 30 * 0.016) < 0.08, "递减速度与真实时间一致")

print("[4] 机动支援：伤害下调 + 前压/环形阵位")
g = new_game()
p1 = g.player
p1.x, p1.y = 3000.0, 3000.0
p1.facing_angle = 0.0
unlock(p1, SkillType.MILITARY_SUPPORT, 1)
g.support_units = []
g._skill_military_support()
_inf = [u for u in g.support_units if u.get("combat")]
check(len(_inf) == 3, "一级：3 名持械士兵")
check(all(float(u["damage"]) == 14.0 for u in _inf), "持械士兵伤害 26 → 14")
for _ in range(300):
    g._update_support_units(0.016)
_ok_front = True
for u in _inf:
    _dx, _dy = u["x"] - p1.x, u["y"] - p1.y
    if _dx <= 20.0 or abs(_dy) > 120.0:
        _ok_front = False
check(_ok_front, "平时拦在玩家正前方（不再跟到身后）")

# v2.15.4b：援军不能被十几只僵尸在 0.3 秒内咬没（旧版 damage*dt 连续结算）
g2 = new_game()
p2 = g2.player
p2.x, p2.y = 3000.0, 3000.0
unlock(p2, SkillType.MILITARY_SUPPORT, 1)
g2.support_units = []
g2._skill_military_support()
g2.enemies = [Enemy(p2.x + 20.0, p2.y + 20.0, EnemyType.ZOMBIE_NORMAL, 1) for _ in range(12)]
for _ in range(60):
    g2._update_support_units(0.016)
_alive_after = len([u for u in g2.support_units if u.get("alive") and u.get("combat")])
check(_alive_after >= 1, "被 12 只僵尸贴身围攻 1 秒后士兵仍有存活（不是秒蒸发）")

g.enemies = []
for _k in range(12):
    _a = 2 * math.pi * _k / 12.0
    g.enemies.append(Enemy(p1.x + math.cos(_a) * 300, p1.y + math.sin(_a) * 300,
                           EnemyType.ZOMBIE_NORMAL, 1))
_sur, _cnt = g._support_surrounded(p1)
check(_sur is True and _cnt == 12, "四面来敌被识别为合围")
for _ in range(240):
    g._update_support_units(0.016)
_dists = [math.hypot(u["x"] - p1.x, u["y"] - p1.y) for u in _inf]
_bearings = sorted(math.atan2(u["y"] - p1.y, u["x"] - p1.x) for u in _inf)
_spread = _bearings[-1] - _bearings[0]
check(all(70.0 <= d <= 150.0 for d in _dists), "士兵收缩到玩家周围（环形护卫半径）")
check(_spread > 1.2, "士兵散布在不同方位（把玩家包在中心）")
check(any("环形" in b.get("text", "") for b in (g.barks or [])), "合围时播出护卫台词")

g = new_game()
p1 = g.player
unlock(p1, SkillType.MILITARY_SUPPORT, 3)
g.support_units = []
g._skill_military_support()
_elite = [u for u in g.support_units if u.get("kind") == "elite"]
_tank = [u for u in g.support_units if u.get("kind") == "tank"]
check(bool(_elite) and all(float(u["damage"]) == 26.0 for u in _elite), "特种精英伤害 52 → 26")
check(bool(_tank), "三级仍带 AI 主战坦克")

print("[5] 联机快照：世界段齐全，房客端可还原")
g = new_game()
g.net_role = "host"
g.net_player_map = {0: g.player}
g.player.net_pid = 0
g.turrets = [{"x": 100.0, "y": 200.0, "timer": 12.0, "max_timer": 20.0,
              "level": 2, "aim": 0.0, "multi": 1}]
g.medic_pods = [{"x": 300.0, "y": 300.0, "timer": 8.0, "timer_max": 12.0,
                 "radius": 120, "level": 2}]
g.arc_barriers = [{"x": 400.0, "y": 400.0, "angle": 0.0, "radius": 110.0,
                   "half": 1.0, "hp": 300.0, "max_hp": 300.0, "level": 2}]
g.drone_swarm = [{"x": 500.0, "y": 500.0, "angle": 0.0, "hp": 8.0,
                  "max_hp": 8.0, "alive": True, "delay": 0.0}]
g.support_units = [{"kind": "rifle", "name": "持械士兵", "x": 600.0, "y": 600.0,
                    "angle": 0.0, "hp": 190.0, "max_hp": 190.0, "size": 16,
                    "role": "infantry", "combat": True, "alive": True,
                    "color": (150, 190, 150)}]
g.support_fx = [{"kind": "heli", "x": 1.0, "y": 2.0, "t": 0.5, "dur": 3.0}]
g.pvp_zone = {"cx": 3000.0, "cy": 3000.0, "r": 2000.0, "r_start": 2000.0,
              "phase": 1, "timer": 4.0, "dps": 3.0, "warned": True}
g.enemy_projectiles = [Projectile(700.0, 700.0, 5.0, 0.0, 20, 900, (255, 0, 0), 4)]
g.missiles = [{"x": 0.0, "y": 0.0, "tx": 900.0, "ty": 900.0, "lock_x": 900.0,
               "lock_y": 900.0, "delay": 5.0, "impact_r": 200.0, "acquire_r": 150.0,
               "lock_player": False, "is_nuke": False}]
g.artillery_shells = [{"x": 10.0, "y": 20.0, "sx": 0.0, "sy": 0.0, "t": 0.4}]
_w = g._net_build_world()
for _k, _name in (("zone", "毒圈"), ("tur", "机炮"), ("pod", "医疗舱"), ("bar", "磐石壁垒"),
                  ("drn", "游隼蜂群"), ("sup", "机动支援援军"), ("ep", "敌方弹幕"),
                  ("mis", "空袭导弹"), ("sh", "远火炮弹")):
    check(_k in _w and bool(_w[_k]), "快照包含 %s" % _name)

# 房客端还原
g.net_role = "client"
g.net_you = 1
g.turrets = []
g.medic_pods = []
g.arc_barriers = []
g.drone_swarm = []
g.support_units = []
g.enemy_projectiles = []
g.missiles = []
g.pvp_zone = None
g._net_apply_world(_w)
check(len(g.turrets) == 1 and isinstance(g.turrets[0], dict), "房客端还原机炮")
check(len(g.medic_pods) == 1, "房客端还原战地生命舱")
check(len(g.arc_barriers) == 1, "房客端还原磐石壁垒")
check(len(g.drone_swarm) == 1 and g.drone_swarm[0].get("alive"), "房客端还原游隼蜂群")
check(len(g.support_units) == 1 and g.support_units[0].get("alive"), "房客端还原机动支援援军")
check(len(g.enemy_projectiles) == 1, "房客端还原敌方弹幕")
check(len(g.missiles) == 1, "房客端还原空袭导弹")
check(isinstance(g.pvp_zone, dict) and float(g.pvp_zone["r"]) == 2000.0, "房客端还原毒圈半径")
check(len(g.artillery_shells) == 1, "房客端还原远火炮弹")
# 房客端不再本地推进这些实体
_t_timer = float(g.turrets[0]["timer"])
g._update_turrets(0.5)
check(float(g.turrets[0]["timer"]) == _t_timer, "房客端不本地递减机炮计时")
_r0 = float(g.pvp_zone["r"])
g._update_pvp_zone(1.0)
check(float(g.pvp_zone["r"]) == _r0, "房客端不本地收缩毒圈")
_p_timer = float(g.medic_pods[0]["timer"])
g._update_medic_pods(0.5)
check(float(g.medic_pods[0]["timer"]) == _p_timer, "房客端不本地递减医疗舱计时")

print("[6] 巡航弹：房客那发要进导弹视角，别人的不抢镜头")
_w2 = dict(_w)
_w2["gr"] = {"x": 1200.0, "y": 1200.0, "angle": 0.0, "hp": 20.0, "max_hp": 20.0,
             "timer": 9.0, "timer_max": 12.0, "own": 1, "contacts": []}
g._net_apply_world(_w2)
check(isinstance(g.missile_view, dict) and g.missile_view.get("owner") is g.player,
      "自己那发巡航弹 → 进入导弹视角并显示 HUD")
check(isinstance(g.guided_rocket, dict), "巡航弹弹体镜像存在")
_w3 = dict(_w)
_w3["gr"] = dict(_w2["gr"], own=0)
g._net_apply_world(_w3)
check(g.missile_view is None, "别人的巡航弹不抢占自己的视角")

print("[7] 房客端子弹镜像不会打断整段更新")
from zombie_pkg.mix_net import _NetProj
g.projectiles = [_NetProj(100.0, 100.0, 6.0, 0.0)]
_ok = True
try:
    g._update_playing(0.016)
except Exception as _e:
    _ok = False
    print("   异常:", _e)
check(_ok, "_NetProj 不再触发 AttributeError 打断 _update_playing")

print()
print("结果: %d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

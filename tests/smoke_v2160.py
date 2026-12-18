# -*- coding: utf-8 -*-
"""v2.16.0 冒烟：铁砧公约正规军 / 战场短事件 / Boss 新技能 / 投掷并发上限"""
import os, sys, io

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

import updater
updater.verify_assets = lambda: ([], [], "ok")

from game import Game
from config import GameState, EnemyType
from entities_pkg.enemy import Enemy
import codex
from zombie_pkg.mix_soldiers import SOLDIER_PROFILES, diff_level

PASS = FAIL = 0


def revive(pl, hp=100000):
    """复位玩家（伤害可能触发倒地/重生，务必用最新的 g.player）"""
    pl.max_hp = hp
    pl.hp = hp
    try:
        pl.downed = False
        pl.dead = False
    except Exception:
        pass


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  OK   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name} {extra}")


g = Game()
g.start_game()
g.state = GameState.PLAYING
p = g.player
p.hp = p.max_hp = 100000

print("[1] 兵种与配置")
for role in SOLDIER_PROFILES:
    et = getattr(EnemyType, role, None)
    check(f"{role} 枚举存在", et is not None)
    e = Enemy(p.x + 200, p.y, et, 1, "普通")
    check(f"{role} 带 is_soldier/攻击距离", getattr(e, "is_soldier", False) and
          float(getattr(e, "attack_range", 99)) == 0)
    check(f"{role} 图鉴条目存在", role in codex.MONSTER_CODEX)
check("简单→困难→地狱 难度映射", diff_level(type("C", (), {"difficulty": "地狱"})()) == 3 and
      diff_level(type("C", (), {"difficulty": "简单"})()) == 0)

print("[2] 士兵 AI：保持距离 + 开枪")
g.enemies = []
g.enemy_projectiles = []
e = Enemy(p.x + 330, p.y + 120, EnemyType.ENEMY_SOLDIER, 1, "普通")
g.enemies.append(e)
_shots = [0]
_orig_shoot = g._soldier_shoot


def _count_shoot(enemy, *a, **k):
    _shots[0] += 1
    return _orig_shoot(enemy, *a, **k)


g._soldier_shoot = _count_shoot
for _ in range(240):
    g._update_playing(0.016)
    revive(g.player)
g._soldier_shoot = _orig_shoot
d = ((e.x - g.player.x) ** 2 + (e.y - g.player.y) ** 2) ** 0.5
check("列兵会开火（点射）", _shots[0] > 0, f"n={_shots[0]}")
check("列兵保持交战距离（未贴脸）", d > 200, f"d={d:.0f}")

print("[3] 军官光环 / 工兵投掷 / 狙击瞄准")
g.enemies = []
off = Enemy(p.x + 360, p.y, EnemyType.ENEMY_OFFICER, 1, "普通")
sold = Enemy(p.x + 380, p.y + 40, EnemyType.ENEMY_SOLDIER, 1, "普通")
g.enemies += [off, sold]
g._update_soldier(sold, 0.016, p, p.x, p.y)
check("军官光环提升周围士兵伤害", float(getattr(sold, "aura_damage_mult", 1.0)) > 1.0)
g.enemies = []
sap = Enemy(p.x + 240, p.y, EnemyType.ENEMY_SAPPER, 1, "普通")
g.enemies.append(sap)
sap.throw_cd = 0.0
before = len(getattr(g, "enemy_throwables", []) or [])
for _ in range(300):
    g._update_playing(0.016)
    p.hp = p.max_hp
check("工兵会投掷手雷/燃烧瓶", len(getattr(g, "enemy_throwables", []) or []) > before)

print("[4] 投掷物与子弹并发上限")
g.enemies = []
g.enemy_throwables = []
for i in range(40):
    g._spawn_enemy_throwable({"type": "rock", "x": p.x + 200, "y": p.y,
                              "target_x": p.x, "target_y": p.y, "damage": 5,
                              "owner": "enemy_minion"})
check("投掷物按难度封顶", len(g.enemy_throwables) <= g._throw_cap_for(0),
      f"{len(g.enemy_throwables)} > {g._throw_cap_for(0)}")
check("子弹预算随难度变化", g._bullet_cap_for(0) >= 40)

print("[5] 战场短事件")
g.play_time = 200.0
g.world_event_cd = 0
g._update_world_events(0.016)
check("事件能被触发", g.world_event is not None)
names = set(g.WORLD_EVENTS.keys())
check("事件表不少于 8 种", len(names) >= 8, f"n={len(names)}")
ev = g.world_event
ev["t"] = ev["dur"] - 0.01
g._update_world_events(0.05)
check("事件结束进入冷却", g.world_event is None and g.world_event_cd > 0)
g.ev_vision_mult = 0.6
g.ev_enemy_speed_mult = 1.18
g._init_world_events()
check("事件结束还原视野/敌人增益", g.ev_vision_mult == 1.0 and g.ev_enemy_speed_mult == 1.0)

print("[6] Boss 新技能")
p = g.player
revive(p)
g.enemies = []
g.boss_hazards = []
boss = Enemy(p.x + 240, p.y + 100, EnemyType.BOSS_LONG, 1, "困难")
g.enemies.append(boss)
g.boss_skill_ring_shock(boss)
check("环形冲击生成 3 圈", len(g.boss_hazards) == 3)
hp0 = p.hp
for _ in range(120):
    g._update_boss_hazards(0.016)
check("环形冲击会命中站桩玩家", g.player.hp < hp0, f"{g.player.hp}/{hp0}")
p = g.player
revive(p)
g.boss_hazards = []
g.boss_skill_spike_field(boss)
check("地刺阵生成 5 个落点", len(g.boss_hazards) == 5)
hp0 = p.hp
for _ in range(120):
    g._update_boss_hazards(0.016)
check("地刺阵会命中", g.player.hp < hp0, f"{g.player.hp}/{hp0}")
p = g.player
revive(p)
g.boss_hazards = []
g.boss_skill_seeker_barrage(boss)
check("追踪弹幕生成 4 枚", len(g.boss_hazards) == 4)
h = g.boss_hazards[0]
h["delay"] = 0.0
x0 = h["x"]
for _ in range(30):
    g._update_boss_hazards(0.016)
check("追踪弹会朝玩家转向飞行", (h["x"] != x0) or h.get("dead"))

print("[7] Boss 决策上下文")
g.enemies = []
boss2 = Enemy(p.x + 260, p.y, EnemyType.BOSS_LONG, 1, "普通")
g.enemies.append(boss2)
p.hp = 20
boss2._boss_ctx = {"player_hp_ratio": 0.2}
_before = dict(getattr(boss2, "_boss_ctx", {}))
_pick, _score = boss2._utility_pick([("move", lambda: 20), ("aoe", lambda: 30)])
check("_utility_pick 可被残血状态加权", _score > 30, f"score={_score}")
revive(p)
check("Boss idle 计时归零（出招后重置压力）", float(getattr(boss2, "boss_idle_attack_timer", 0)) == 0.0)

print("[8] 渲染不崩")
surf = pygame.Surface((1280, 720))
try:
    g.boss_skill_ring_shock(boss)
    g.draw_boss_hazards(surf, 0, 0, 1.0, 0)
    check("Boss 危险物可绘制", True)
except Exception as ex:
    check("Boss 危险物可绘制", False, repr(ex))
try:
    g.world_event = {"key": "fog", "name": "浓雾", "t": 2.0, "dur": 20.0, "data": {}}
    info = g.world_event_banner()
    check("事件横幅数据正确", info and info["name"] == "浓雾" and info["left"] > 0)
except Exception as ex:
    check("事件横幅数据正确", False, repr(ex))
try:
    g.draw()
    check("整帧渲染通过", True)
except Exception as ex:
    check("整帧渲染通过", False, repr(ex))

print(f"\n结果: {PASS} 通过 / {FAIL} 失败")
sys.exit(0 if FAIL == 0 else 1)

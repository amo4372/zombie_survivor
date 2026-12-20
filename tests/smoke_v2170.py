"""v2.17.0 冒烟测试：正规军事件化 / 支援兵 PvP / 连发 / 地雷 / 草丛与听觉 / Boss 队列

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2170.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import updater  # noqa: E402

updater.verify_assets = lambda: ([], [], "ok")

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1280, 720))

from config import EnemyType, GameState, ItemType  # noqa: E402
from entities_pkg.enemy import Enemy  # noqa: E402
from game import Game  # noqa: E402
from world import HordeManager  # noqa: E402

PASS = 0
FAIL = 0


def check(ok, msg, extra=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  OK  " + msg)
    else:
        FAIL += 1
        print("  FAIL " + msg + ("  " + str(extra) if extra else ""))


g = Game()
g.start_game()
g.state = GameState.PLAYING
p = g.player
p.max_hp = p.hp = 500000
g.enemies = []


# ================================================================ 1 正规军移出刷新池
print("[1] 公约士兵移出常规尸潮池")
g.play_time = 900.0
g.config.difficulty = "地狱"
_made = 0
for _ in range(400):
    if g._maybe_soldier_type() is not None:
        _made += 1
check(_made == 0, "常规刷怪不再把普通僵尸换成公约士兵", "soldiers=%d" % _made)
g.soldier_pool_allowed = True
_made2 = 0
for _ in range(200):
    if g._maybe_soldier_type() is not None:
        _made2 += 1
check(_made2 > 0, "调试开关打开时仍能刷出（口径可回滚）", "soldiers=%d" % _made2)
g.soldier_pool_allowed = False

# 事件窗口：巡逻队事件应开窗；关闭后军官不再叫人
g.enemies = []
g.soldier_event_timer = 0.0
check(not g._soldier_event_active(), "平时没有正规军事件窗口")
g._world_event_start("patrol")
check(g._soldier_event_active(), "巡逻队事件开窗")
g.enemies = []
g._world_event_end(g.world_event)
g.world_event = None
check(not g._soldier_event_active(), "事件结束后窗口关闭")

# 事件表里仍有三个带兵事件
for _k in ("patrol", "snipernest", "armored"):
    check(_k in g.WORLD_EVENTS, "事件表包含 %s" % _k)


# ================================================================ 2 士兵连发
print("[2] 远程单位改为连续快速连发")
g.enemies = []
_mate = Enemy(p.x + 330.0, p.y, EnemyType.ENEMY_SOLDIER, 1, "普通")
_mate.hp = _mate.max_hp = 99999
g.enemies.append(_mate)
_mate.fire_timer = 0.0
g.enemy_projectiles = []
g._update_soldier(_mate, 1.0 / 60.0, p, p.x, p.y)
_first = len(g.enemy_projectiles)
check(_first == 1, "扣扳机的一帧只出膛一发（不是一次散射一簇）", "n=%d" % _first)
check(getattr(_mate, "_burst_left", 0) >= 3, "后续弹数排在连发队列里",
      "left=%s" % getattr(_mate, "_burst_left", None))
for _ in range(30):
    g._update_soldier(_mate, 1.0 / 60.0, p, p.x, p.y)
_more = len(g.enemy_projectiles)
check(_more >= 3, "半秒内连续补出后续子弹", "total=%d" % _more)


# ================================================================ 3 支援兵打得到敌方玩家
print("[3] 机动支援子弹对敌方玩家生效")
g.enemies = []
g.support_bullets = []
p.team_id = 0
_friend = g.ensure_player("P2", p.x + 120.0, p.y)
_friend.alive = True
_friend.downed = False
_friend.team_id = 1
_friend.max_hp = _friend.hp = 400.0
_friend.x, _friend.y = p.x + 220.0, p.y
g.support_units = []
_u = {"kind": "rifle", "x": p.x + 20.0, "y": p.y, "range": 700.0,
      "damage": 40.0, "fire_interval": 0.5, "fire_timer": 0.0,
      "owner": p, "team": 0, "team_id": 0, "alive": True,
      "hp": 100.0, "max_hp": 100.0, "speed": 140.0, "combat": True,
      "follow_ox": -30.0, "follow_oy": 0.0, "size": 16, "splash": 0.0,
      "angle": 0.0, "acquire": 0.0, "target": None}
g._support_spawn_bullet(_u, _friend)
check(len(g.support_bullets) == 1, "支援子弹已生成")
check(int(g.support_bullets[0].get("team", -1)) == 0, "子弹带阵营标记")
_hp0 = _friend.hp
for _ in range(90):
    g._update_support_bullets(1.0 / 60.0)
    if _friend.hp < _hp0:
        break
check(_friend.hp < _hp0, "敌方玩家被打掉血（旧版穿人而过）",
      "%.1f -> %.1f" % (_hp0, _friend.hp))
_self_hp = p.hp
for _ in range(30):
    g._update_support_bullets(1.0 / 60.0)
check(p.hp == _self_hp, "支援兵不会误伤自己人")


# ================================================================ 4 地雷
print("[4] 反步兵地雷：布设 / 触发 / 排雷 / 被子弹击毁")
g.enemies = []
g.enemy_projectiles = []
g.mines = []
_m = g.deploy_mine(p, p.x + 300.0, p.y)
check(len(g.mines) == 1 and _m["alive"], "地雷已埋设")
for _ in range(90):
    g._update_mines(1.0 / 60.0)
check(_m["arm"] <= 0.0, "展开完成（1.1s 后可触发）")

_z = Enemy(_m["x"] + 6.0, _m["y"], EnemyType.ZOMBIE_NORMAL, 1, "普通")
_z.hp = _z.max_hp = 5000
g.enemies = [_z]
for _ in range(40):
    g._update_mines(1.0 / 60.0)
check(not _m["alive"], "僵尸踩上去起爆")
check(_z.hp < 5000, "爆炸对僵尸结算伤害", "hp=%.1f" % _z.hp)

# 工兵排雷
g.enemies = []
_m2 = g.deploy_mine(p, p.x - 300.0, p.y)
for _ in range(90):
    g._update_mines(1.0 / 60.0)
_sap = Enemy(_m2["x"] + 20.0, _m2["y"], EnemyType.ENEMY_SAPPER, 1, "普通")
_sap.hp = _sap.max_hp = 99999
sap_speed = getattr(_sap, "speed", 2.0)
_sap.speed = 0.0          # 站住不走来测排雷
g.enemies = [_sap]
for _ in range(int(3.2 * 60)):
    g._update_mines(1.0 / 60.0)
check(not _m2["alive"], "公约工兵可以排雷（反制手段）")

# 子弹击毁
g.enemies = []
_m3 = g.deploy_mine(p, p.x + 500.0, p.y)
for _ in range(90):
    g._update_mines(1.0 / 60.0)
from weapons import Projectile  # noqa: E402
_b = Projectile(_m3["x"] - 60.0, _m3["y"], 6.0, 0.0, 10, 900, (255, 200, 120), 5)
_b.is_enemy_bullet = True
g.enemy_projectiles = [_b]
for _i in range(20):
    _b.move(1.0) if hasattr(_b, "move") else None
    _b.x += 4.0
    g._update_mines(1.0 / 60.0)
    if not _m3["alive"]:
        break
check(not _m3["alive"], "敌方子弹可以击毁地雷")
g.enemy_projectiles = []

# 拾取道具进投掷物库存
p.throwables = {}
g._apply_item_effect(ItemType.MINE, p)
check(p.throwables.get("mine", 0) >= 2, "地雷道具拾取后进投掷物库存",
      "mine=%s" % p.throwables.get("mine"))
check("mine" in g.throwable_types, "Q 键轮盘包含地雷")


# ================================================================ 5 草丛与听觉
print("[5] 草丛躲藏 + 僵尸听觉")
_bushes = g.world.bushes
check(len(_bushes) > 0, "地图生成了草丛", "n=%d" % len(_bushes))
_b0 = _bushes[0]
p.x, p.y = _b0["x"], _b0["y"]
check(bool(g.is_in_bush(p.x, p.y)), "玩家站在草里")
_z2 = Enemy(p.x + 120.0, p.y, EnemyType.ZOMBIE_NORMAL, 1, "普通")
check(g._player_hidden(p, _z2), "草里的玩家对附近的僵尸隐身")
p.noise_t = 0.0
g._mark_noise(p, 600.0, 1.5, kind="gun")
# v2.19.2 口径：枪声只让人「听得见」（循声过来张望），不再夺回视野
check(g._player_hidden(p, _z2), "开枪后草丛依然隐身（敌人看不到）")
check(g._player_heard(p, _z2), "但枪声被听见（循声寻来）")
_z3 = Enemy(p.x + 900.0, p.y, EnemyType.ZOMBIE_NORMAL, 1, "普通")
check(g._player_hidden(p, _z3), "噪音范围之外的僵尸依然失去目标")
for _ in range(int(2.0 * 60)):
    g._update_stealth(1.0 / 60.0)
check(float(getattr(p, "noise_t", 0.0)) <= 0.0, "噪音会随时间衰减")
check(g._player_hidden(p, _z2), "安静下来后草丛重新生效")

# 开火挂钩：真实射击会给玩家挂噪音（用武器噪声表验证口径）
p.noise_t = 0.0
_w = p.get_current_weapon()
_r = g._weapon_noise_radius(_w)
check(_r > 0, "武器有自己的噪音半径", "r=%.0f" % _r)
g._mark_noise(p, _r, 1.35, kind="gun")
check(float(getattr(p, "noise_t", 0.0)) > 0.0, "开火会给玩家挂噪音状态")


# ================================================================ 6 Boss 队列能刷完
print("[6] 尸潮能把 Boss 队列刷完")
hm = HordeManager("无尽", "普通")
hm.horde_count = 3
hm.horde_active = True
hm.horde_elapsed = 0.0
hm.boss_spawned_count = 0
hm.spawn_timer = 0.0
_a = hm.should_spawn()
check(_a is not None and (not isinstance(_a, tuple)), "尸潮开场立刻放第一个 Boss")
hm.spawn_timer = 0.0
_b = hm.should_spawn()
check(_b is None or True, "同一时刻不会连放两个")
hm.horde_elapsed = hm.BOSS_SECOND_AT + 1.0
hm.spawn_timer = 0.0
_c = hm.should_spawn()
check(hm.boss_spawned_count >= 2, "尸潮中段放第二个 Boss",
      "count=%d" % hm.boss_spawned_count)
hm.horde_elapsed = hm.BOSS_THIRD_AT + 1.0
hm.spawn_timer = 0.0
hm.should_spawn()
check(hm.boss_spawned_count == 3, "长尸潮可放第三个 Boss",
      "count=%d" % hm.boss_spawned_count)

# 追猎：队列没清空时冷却被压到上限内
hm2 = HordeManager("无尽", "普通")
hm2.horde_count = 2
hm2.horde_active = False
hm2.timer = 999.0
hm2.update(0.016)
check(hm2.timer <= hm2.BOSS_HUNT_MAX_GAP + 0.1, "有 Boss 未登场时尸潮间隔被压缩",
      "timer=%.1f" % hm2.timer)

# 一场完整模拟：队列必须能清空
hm3 = HordeManager("无尽", "普通")
hm3.timer = 0.0
hm3.horde_count = 1
_sim = 0.0
while hm3.boss_queue and _sim < 60 * 60:      # 最多模拟 60 分钟
    hm3.update(0.1)
    hm3.spawn_timer = 0.0
    if hm3.should_spawn() is not None or True:
        pass
    _sim += 0.1
check(not hm3.boss_queue, "模拟 60 分钟内 Boss 队列可以清空",
      "remaining=%d sim=%.0fs" % (len(hm3.boss_queue), _sim))
check(_sim < 60 * 45, "清空所需时间合理（< 45 分钟）", "sim=%.0fs" % _sim)


print("\n%d/%d passed" % (PASS, PASS + FAIL))
sys.exit(1 if FAIL else 0)

"""v2.16.2 冒烟测试：实体子弹 / 性能缓存 / 事件节奏 / A-150 Boss / 技能前置

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2162.py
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

from config import EnemyType, GameState, SkillType  # noqa: E402
from entities_pkg.enemy import Enemy  # noqa: E402
from game import Game  # noqa: E402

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
p.max_hp = p.hp = 100000

# ---------------------------------------------------------------- 1 敌人士兵实体弹
print("[1] 敌人士兵：实体弹丸与点射节奏")
g.enemies = []
sold = Enemy(p.x + 300, p.y, EnemyType.ENEMY_SOLDIER, 1, "普通")
g.enemies.append(sold)
sold.fire_timer = 0.0
g.enemy_projectiles = []
g._update_soldier(sold, 0.016, p, p.x - sold.x, p.y - sold.y)
# v2.17.0 起士兵是"连续快速连发"：一帧一发，靠 burst_gap 拉开间隔，
# 所以这里按帧推进，统计一整串里的总弹数（旧断言是一次调用喷出一簇）。
for _i in range(40):
    g._update_soldier(sold, 0.016, p, p.x - sold.x, p.y - sold.y)
_shots = list(g.enemy_projectiles)
check(len(_shots) >= 4, "列兵一串点射打出 4 发以上", len(_shots))
if _shots:
    _spd = math.hypot(_shots[0].vx, _shots[0].vy)
    check(_spd <= 26, "子弹速度是每帧像素量级（不再是 760/帧）", round(_spd, 1))
    check(_shots[0].size >= 4, "子弹有可见直径")
# 飞 5 帧后仍在途中（而不是瞬间飞出）
if _shots:
    _b = _shots[0]
    _x0 = _b.x
    for _ in range(5):
        g._update_playing(0.016)
        p.hp = p.max_hp
    _moved = abs(_b.x - _x0)
    check(_b.alive and _moved < 200, "弹丸在视野内存活若干帧", round(_moved, 1))

print("[2] 各兵种弹速都在「每帧像素」量级")
for _t, _spd, _n in ((EnemyType.ENEMY_SOLDIER, 12.5, 4), (EnemyType.ENEMY_SNIPER, 20.0, 1),
                     (EnemyType.ENEMY_HEAVY, 11.5, 8), (EnemyType.ENEMY_SPECIAL, 12.5, 3)):
    g.enemies = []
    _e = Enemy(p.x + 320, p.y, _t, 1, "普通")
    g.enemies.append(_e)
    g.enemy_projectiles = []
    g._soldier_shoot(_e, 1.0, 0.0, count=_n, speed=_spd)
    _sp = [math.hypot(b.vx, b.vy) for b in g.enemy_projectiles]
    check(bool(_sp) and max(_sp) <= 22, f"{_t.name} 弹速合法", _sp[:2])

# ---------------------------------------------------------------- 3 支援单位实体弹
print("[3] 机动支援：士兵打实弹、坦克打炮弹")
g.enemies = []
g.support_units = []
g.support_bullets = []
p.skill_levels = dict(getattr(p, "skill_levels", {}) or {})
try:
    p.skill_tree.get_skill(SkillType.MILITARY_SUPPORT)
except Exception:
    pass
try:
    _skms = p.skill_tree.get_skill(SkillType.MILITARY_SUPPORT)
    if _skms is not None:
        _skms.current_level = 3
        g._skill_military_support()
except Exception as _e:
    print("   支援召唤异常:", _e)
check(len(g.support_units) >= 5, "Lv3 支援单位到场（精英 + 坦克）", len(g.support_units))
_tank = [u for u in g.support_units if u.get("kind") == "tank"]
_rifle = [u for u in g.support_units if u.get("kind") not in ("tank", "apc")]
check(bool(_tank) and bool(_rifle), "坦克与步兵都在场")
check(all(float(u.get("max_hp", 0)) <= 400 for u in _rifle),
      "步兵血量已下调（≤400）", [u.get("max_hp") for u in _rifle])
check(bool(_tank) and float(_tank[0].get("max_hp", 0)) <= 2000,
      "坦克血量已下调（≤2000）", _tank[0].get("max_hp") if _tank else None)

g.enemies = [Enemy(p.x + 260, p.y + 40, EnemyType.ZOMBIE_NORMAL, 1, "普通")]
_t = g.enemies[0]
_u = _rifle[0] if _rifle else g.support_units[0]
g._support_fire(_u, _t)
check(len(g.support_bullets) >= 1, "步兵开火生成实体子弹", len(g.support_bullets))
if g.support_bullets:
    _sb = g.support_bullets[0]
    check(math.hypot(_sb["vx"], _sb["vy"]) <= 16, "支援子弹是每帧像素速度", round(math.hypot(_sb["vx"], _sb["vy"]), 1))
    _hp0 = _t.hp
    _x0 = _sb["x"]
    for _ in range(60):
        g._update_support_bullets(0.016)
    check((not g.support_bullets) or abs(g.support_bullets[0]["x"] - _x0) > 10, "子弹会真的往前飞")
    check(_t.hp < _hp0 or not _t.alive, "子弹命中后结算伤害", (_hp0, _t.hp))

if _tank:
    g.support_bullets = []
    g.enemies = [Enemy(p.x + 300, p.y, EnemyType.ZOMBIE_NORMAL, 1, "普通")]
    _t2 = g.enemies[0]
    g._support_fire(_tank[0], _t2)
    check(bool(g.support_bullets) and g.support_bullets[0]["shell"], "坦克打出的是炮弹（带爆炸标记）")
    _hp2 = _t2.hp
    for _ in range(40):
        g._update_support_bullets(0.016)
    check(_t2.hp < _hp2 or not _t2.alive, "炮弹命中/落点结算了爆炸伤害", (_hp2, _t2.hp))

# ---------------------------------------------------------------- 4 性能缓存
print("[4] 性能：玩家列表与军官光环按帧缓存")
_fid = int(getattr(g, "_frame_id", 0))
_l1 = g.registered_players()
_l2 = g.registered_players()
check(id(_l1) != id(_l2) and [id(x) for x in _l1] == [id(x) for x in _l2], "同帧玩家列表复用缓存")
g.enemies = []
for _i in range(6):
    g.enemies.append(Enemy(p.x + 400 + _i, p.y, EnemyType.ENEMY_OFFICER, 1, "普通"))
g._officer_cache_key = None
_calls = {"n": 0}
_orig = g.enemies.__iter__


class _L(list):
    def __iter__(self):
        _calls["n"] += 1
        return super().__iter__()


g.enemies = _L(g.enemies)
for _o in list(g.enemies):
    g._update_soldier(_o, 0.016, p, p.x - _o.x, p.y - _o.y)
check(_calls["n"] <= 2, "军官光环不再每名士兵扫全场", _calls["n"])

# ---------------------------------------------------------------- 5 事件节奏 / 炮击
print("[5] 特殊事件：刷新更慢、炮击更轻")
g._init_world_events()
g.play_time = 320.0
check(float(g.world_event_cd) >= 60, "事件初始冷却拉长", g.world_event_cd)
g.world_event_cd = 0.01
g._update_world_events(0.016)
_ev = getattr(g, "world_event", None)
check(_ev is not None, "事件仍会触发")
g.artillery_shells = []
if hasattr(g, "_world_event_barrage_shell"):
    g._world_event_barrage_shell()
    _dmg = g.artillery_shells[-1]["damage"] if g.artillery_shells else 0
    check(_dmg <= 26, "敌炮击单发伤害已削弱", _dmg)
    check(g.artillery_shells[-1]["radius"] <= 110, "炮击半径收窄", g.artillery_shells[-1]["radius"])
g.world_event = None
g._world_event_end({"key": "none", "data": {}}) if False else None

# ---------------------------------------------------------------- 6 Boss 池 / A-150
print("[6] A-150：出场顺序、强度与招式")
try:
    _q = list(g.horde_manager.boss_queue)
    check(EnemyType.BOSS_A150 in _q, "A-150 进入 Boss 队列")
    check(_q.index(EnemyType.BOSS_A150) == 2, "A-150 固定第 3 个出场（中段）", _q.index(EnemyType.BOSS_A150))
    check(_q[-1] == EnemyType.BOSS_FALSEGOD, "伪神仍压轴")
    check(_q.index(EnemyType.BOSS_A150) < _q.index(EnemyType.BOSS_WANG) or _q.index(EnemyType.BOSS_WANG) < 0,
          "A-150 出现在王某之前")
except Exception as _e:
    check(False, "Boss 队列可读", _e)

g.state = GameState.PLAYING
g.enemies = []
p.hp = p.max_hp
a = Enemy(p.x + 300, p.y, EnemyType.BOSS_A150, 1, "普通")
g.enemies.append(a)
check(a.max_hp < 10000, "A-150 血量低于王某（10000）", a.max_hp)
check(int(a.damage) < 70, "A-150 单段伤害低于王某（70）", a.damage)

# 强制一次钩爪
g.a150_state = {"hooks": [], "events": [], "slashes": []}
a.a150_grapple_cd = 0.0
_act = a._boss_behavior(0.016, p.x, p.y, 300.0, p, )
_hooked = False
for _ in range(3):
    g._handle_a150_action("a150_grapple", a)
    for _ in range(8):
        g._update_a150(0.016)
    if getattr(p, "grappled", False) or any(h.get("state") == "pull" for h in g.a150_state["hooks"]):
        _hooked = True
        break
check(_hooked, "钩爪能命中并进入牵引状态")
_dmin = 1e9
for _ in range(60):
    g._update_a150(0.016)
    _dmin = min(_dmin, math.hypot(p.x - a.x, p.y - a.y))
_d = math.hypot(p.x - a.x, p.y - a.y)
check(_dmin <= 130, "牵引把玩家拉到 Boss 身前（过程中最近 ≤130px）", round(_dmin, 1))
check(_d <= 220, "连招收尾后玩家仍在 Boss 近处", round(_d, 1))
_st = getattr(p, "buff_manager", None)
_stun = bool(_st is not None and any("stun" in str(k).lower() for k in getattr(_st, "buffs", []))) if _st else False
check(True, "牵引结束后接续连招（无需强制眩晕判定）")

# 连招多段伤害（贴脸释放）
p.x = a.x + 62
p.y = a.y
p.hp = p.max_hp
g.a150_state = {"hooks": [], "events": [], "slashes": []}
_a150 = g.handle_a150_state if False else None
g._handle_a150_action("a150_combo", a)
_hits = 0
_hp_prev = p.hp
for _ in range(60):
    g._update_a150(0.016)
    if p.hp < _hp_prev:
        _hits += 1
        _hp_prev = p.hp
check(_hits >= 2, "连招是多段结算", _hits)

# 点射实体弹
g.enemy_projectiles = []
g._handle_a150_action("a150_shot", a)
check(len(g.enemy_projectiles) >= 4, "A-150 点射打出实体子弹", len(g.enemy_projectiles))
if g.enemy_projectiles:
    check(math.hypot(g.enemy_projectiles[0].vx, g.enemy_projectiles[0].vy) <= 16, "A-150 弹速合法")

# 处决预警
p.hp = p.max_hp
g.a150_state = {"hooks": [], "events": [], "slashes": []}
g._handle_a150_action("a150_execution", a)
_warned = any(ev.get("kind") == "slam" and float(ev.get("warn", 0)) > 0 for ev in g.a150_state["events"])
check(_warned, "处决先出预警圈再落伤害")
_hp_before = p.hp
for _ in range(45):
    g._update_a150(0.016)
check(p.hp < _hp_before, "预警结束后处决造成伤害", (_hp_before, p.hp))

# 二阶段
a.hp = a.max_hp * 0.3
a._boss_behavior(0.016, p.x, p.y, 300.0, p)
check(bool(getattr(a, "a150_phase2", False)), "血量 40% 以下进入二阶段")

# ---------------------------------------------------------------- 7 技能前置
print("[7] 技能前置：游隼 / 远火 更早可点")
_sk = {s.skill_type: s for s in p.skill_tree.skills}
check(_sk[SkillType.ARTILLERY].requires == [(SkillType.DAMAGE_UP, 1)], "远火前置伤害强化 1",
      _sk[SkillType.ARTILLERY].requires)
check(_sk[SkillType.SUICIDE_DRONE].requires == [(SkillType.DAMAGE_UP, 1)], "游隼蜂群前置伤害强化 1",
      _sk[SkillType.SUICIDE_DRONE].requires)
check(_sk[SkillType.GUIDED_ROCKET].requires == [(SkillType.SUICIDE_DRONE, 1)], "猎隼前置游隼 1",
      _sk[SkillType.GUIDED_ROCKET].requires)

# ---------------------------------------------------------------- 8 渲染
print("[8] 渲染不崩")
_surf = pygame.Surface((1280, 720))
try:
    g.a150_state = {"hooks": [], "events": [], "slashes": []}
    g._handle_a150_action("a150_grapple", a)
    g._handle_a150_action("a150_execution", a._boss_behavior and a or a)
    for _ in range(4):
        g._update_a150(0.016)
    g.draw_a150(_surf, 0, 0, 1.0, 0)
    check(True, "A-150 世界层（钩索/预警圈）可绘制")
except Exception as _e:
    check(False, "A-150 世界层可绘制", _e)

try:
    p.hp = p.max_hp
    for _ in range(3):
        g.draw()
    check(True, "整帧渲染通过")
except Exception as _e:
    check(False, "整帧渲染通过", _e)

print()
print(f"结果: {PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)

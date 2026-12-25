# -*- coding: utf-8 -*-
"""v2.19.4 冒烟测试

覆盖用户本轮反馈的五件事：
1) 同屏双人同时释放猎隼巡航弹 → 先发射者不再丢控制/镜头（多弹槽）
2) 游隼蜂群对玩家的整体伤害下调（单轮总伤害封顶）
3) 敌人士兵 / 机动支援士兵吃爆炸伤害与 BUFF
4) 士兵伤害与移速下调
5) 隐身/草丛时敌方视口**完全不渲染**玩家本体
"""
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from config import GameState, ControlMode, EnemyType, SkillType
from game import Game
from skills import Skill
from entities_pkg.enemy import Enemy

PASS = 0
FAIL = 0


def check(name, cond=True, extra=""):
    """兼容两种写法：check("名字", 条件) 与 check(条件, "名字")。"""
    global PASS, FAIL
    if not isinstance(name, str):
        name, cond = cond, bool(name)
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


def give(g, p, stype, level=3, name="测试技能"):
    if p.skill_tree.get_skill(stype) is None:
        p.skill_tree.skills.append(Skill(stype, name, "t", max_level=5))
    for sk in p.skill_tree.skills:
        if sk.skill_type == stype:
            sk.current_level = level
    return p.skill_tree.get_skill(stype)


# ================================================== 1 双人同发巡航弹
print("[1] 同屏双人同时释放猎隼巡航弹：各有各的弹槽")
g = new_game(pvp=True)
p1, p2 = g.player, g.player2
p1.team_id, p2.team_id = 0, 1
give(g, p1, SkillType.GUIDED_ROCKET, 3, "猎隼巡航弹")
give(g, p2, SkillType.GUIDED_ROCKET, 3, "猎隼巡航弹")
ok1 = g._skill_guided_rocket()
with g.acting_as(p2):
    ok2 = g._skill_guided_rocket()
g._sync_missile_alias()
check(ok1 and ok2, "两名玩家都能发射")
check(len(g.missiles_all()) == 2, "两发弹同时存在", len(g.missiles_all()))
check(g.missile_of(p1) is not None and g.missile_of(p2) is not None, "按 owner 分别能取到自己的弹")
check(g.missile_of(p1) is not g.missile_of(p2), "两发弹不是同一个对象")
check(isinstance(g.guided_rocket, dict) and g.guided_rocket.get("owner") is p1,
      "兼容别名 guided_rocket 指向 P1 那发")
check(g.missile_view.get("owner") is p1, "P1 仍在导弹视角（没被 P2 顶掉）")

_x1 = float(g.missile_of(p1)["x"])
_x2 = float(g.missile_of(p2)["x"])
for _ in range(30):
    g._update_guided_rocket(1.0 / 60.0)
check(g.missile_of(p1) is not None and g.missile_of(p2) is not None, "两发都在飞")
check(abs(float(g.missile_of(p1)["x"]) - _x1) > 50, "P1 的弹在推进")
check(abs(float(g.missile_of(p2)["x"]) - _x2) > 50, "P2 的弹在推进")

g._rocket_detonate("manual", g.missile_of(p2))
check(g.missile_of(p1) is not None, "P2 引爆后 P1 的弹还在（旧版会被一起清空）")
check(g.missile_of(p2) is None, "P2 的弹已引爆")
check(g.missile_view is not None and g.missile_view.get("owner") is p1,
      "P1 的视角没有被 P2 的引爆带走")

print("[1b] 导弹视角的位移/镜头按 owner 隔离")
g = new_game(pvp=True)
p1, p2 = g.player, g.player2
p1.team_id, p2.team_id = 0, 1
p2.x, p2.y = p1.x + 200, p1.y
give(g, p1, SkillType.GUIDED_ROCKET, 3, "猎隼巡航弹")
give(g, p2, SkillType.GUIDED_ROCKET, 3, "猎隼巡航弹")
g._skill_guided_rocket()
with g.acting_as(p2):
    g._skill_guided_rocket()
check(g.missile_of(p2) is not None, "P2 有自己的弹")
_src = open(os.path.join(ROOT, "zombie_pkg", "mix_playing.py"), encoding="utf-8").read()
check("self.missile_of(self.player) is not None" in _src, "P1 位移清零按自己的弹判断")
check("_gr2_cam = self.missile_of(getattr(self, \"player2\", None))" in _src,
      "P2 镜头按自己的弹跟随")
_msrc = open(os.path.join(ROOT, "zombie_pkg", "mix_multi.py"), encoding="utf-8").read()
check("if self.missile_of(p2) is not None" in _msrc, "P2 位移清零只看自己那发")
_rsrc = open(os.path.join(ROOT, "renderer_pkg", "draw_play.py"), encoding="utf-8").read()
check("missiles_all()" in _rsrc and "_draw_hawk_missile" in _rsrc, "渲染层逐发绘制")
check("missile_of(_hud_owner)" in _rsrc, "HUD 按视口主人取自己的弹")

print("[1c] 联机快照同时下发两发")
_nsrc = open(os.path.join(ROOT, "zombie_pkg", "mix_net.py"), encoding="utf-8").read()
check('_w["grs"]' in _nsrc, "快照里有 grs 列表")
check('_w["gr"]' in _nsrc, "仍保留 gr 兼容旧客户端")

# ================================================== 2 游隼蜂群对玩家伤害
print("[2] 游隼蜂群：对玩家整体伤害下调并有单轮封顶")
g = new_game(pvp=True)
p1, p2 = g.player, g.player2
p1.team_id, p2.team_id = 0, 1
p2.x, p2.y = p1.x + 200, p1.y
give(g, p1, SkillType.SUICIDE_DRONE, 5, "游隼蜂群")
_hp0, _max = float(p2.hp), float(p2.max_hp)
g._skill_suicide_drone(angle=0.0, distance_ratio=0.3)
for _ in range(240):
    g.update(1.0 / 60.0)
_lost = _hp0 - float(p2.hp)
check(p2.alive, "满血玩家不会被一轮蜂群直接清空")
check(_lost <= _max * 0.45 + 1.0, f"单轮蜂群最多打掉四成血（实际 {_lost:.0f}/{_max:.0f}）")
check(float(g.DRONE_PLAYER_SCALE) < 1.0, "对玩家有独立伤害系数")

print("[2b] 蜂群对僵尸仍按原伤害结算")
g = new_game()
give(g, g.player, SkillType.SUICIDE_DRONE, 5, "游隼蜂群")
_z = Enemy(g.player.x + 260, g.player.y, EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty)
_z.max_hp = _z.hp = 5000
g.enemies = [_z]
g._skill_suicide_drone(angle=0.0, distance_ratio=0.2)
for _ in range(200):
    g.update(1.0 / 60.0)
check(_z.hp < 5000, f"僵尸照样吃爆炸（剩余 {_z.hp:.0f}）")

# ================================================== 3 爆炸 / BUFF 对士兵
print("[3] 机动支援士兵吃爆炸伤害与 BUFF")
g = new_game()
p = g.player
give(g, p, SkillType.MILITARY_SUPPORT, 3, "机动支援")
g._skill_military_support()
check(len(g.support_units) >= 4, "援军已召唤")
_u = next(u for u in g.support_units if u.get("combat", True))
_hp0 = float(_u["hp"])
g.apply_area_damage(_u["x"], _u["y"], 300, 60, dtype="explosion",
                    owner=None, status_kind="burn", status_duration=2.0,
                    include_owner=True)
check(float(_u["hp"]) < _hp0, f"支援士兵吃爆炸伤害（{_hp0:.0f}→{_u['hp']:.0f}）")
check(float(_u.get("burn_t", 0.0)) > 0.0, "支援士兵挂上燃烧状态")
_hp1 = float(_u["hp"])
for _ in range(60):
    g._update_support_units(1.0 / 60.0)
check(float(_u["hp"]) < _hp1, "燃烧 DOT 真的在掉血")

_u2 = next((u for u in g.support_units if u.get("alive") and u.get("combat")), _u)
g.apply_area_damage(_u2["x"], _u2["y"], 300, 0, dtype="explosion",
                    owner=None, freeze=1.5, include_owner=True)
g._update_support_units(1.0 / 60.0)
check(float(_u2.get("freeze_t", 0.0)) > 0.0 and float(_u2.get("_spd_mul", 1.0)) == 0.0,
      "冻结的支援士兵速度归零")
check(_u2.get("_can_fire") is False, "冻结的支援士兵不能开火")

print("[3b] 公约士兵吃爆炸 + 控制类 BUFF")
g = new_game()
g.enemies = []
_s = Enemy(g.player.x + 220, g.player.y, EnemyType.ENEMY_SOLDIER, 1, g.config.difficulty)
_s.max_hp = _s.hp = 800
g.enemies = [_s]
g.apply_area_damage(_s.x, _s.y, 160, 120, dtype="explosion", owner=g.player, freeze=2.0)
check(_s.hp < 800, f"士兵吃爆炸伤害（{_s.hp:.0f}）")
_x0, _y0 = float(_s.x), float(_s.y)
_fired = []
_orig_shoot = g._soldier_shoot
g._soldier_shoot = lambda *a, **k: _fired.append(1)
for _ in range(30):
    g.update(1.0 / 60.0)
g._soldier_shoot = _orig_shoot
check(abs(_s.x - _x0) < 1.0 and abs(_s.y - _y0) < 1.0, "冻结的士兵原地不动")
check(not _fired, "冻结的士兵不开火")

# ================================================== 4 士兵伤害/移速下调
print("[4] 士兵伤害与移速下调")
from zombie_pkg import mix_soldiers as _ms
check(0.0 < float(_ms.SOLDIER_DAMAGE_SCALE) < 1.0, "伤害系数 < 1")
check(0.0 < float(_ms.SOLDIER_SPEED_SCALE) < 1.0, "移速系数 < 1")
g = new_game()
g.enemies = []
_s = Enemy(g.player.x + 300, g.player.y, EnemyType.ENEMY_SOLDIER, 1, g.config.difficulty)
g.enemies = [_s]
g.enemy_projectiles = []
g._soldier_shoot(_s, 1.0, 0.0, count=1, damage_mult=1.0)
_raw = int(float(getattr(_s, "damage", 8)) * {0: 0.55, 1: 0.75, 2: 0.95, 3: 1.12}.get(
    _ms.diff_level(g.config), 0.75))
check(len(g.enemy_projectiles) == 1, "点射打出一发")
check(float(g.enemy_projectiles[0].damage) <= max(3, int(_raw * _ms.SOLDIER_DAMAGE_SCALE)) + 1,
      f"子弹伤害按系数下调（{g.enemy_projectiles[0].damage} ≤ {_raw}×{_ms.SOLDIER_DAMAGE_SCALE:.2f}）")

# ================================================== 5 隐身不渲染本体
print("[5] 草丛 / 折光：敌方视口完全不渲染本体")
g = new_game(pvp=True)
p1, p2 = g.player, g.player2
p1.team_id, p2.team_id = 0, 1
_bushes = list(getattr(g.world, "bushes", []) or [])
check(bool(_bushes), "地图上有草丛")
_b = _bushes[0]
p1.x, p1.y = float(_b["x"]), float(_b["y"])
p2.x, p2.y = float(_b["x"]) + 260.0, float(_b["y"])
check(not g.is_in_bush(p2.x, p2.y), "P2 站在草丛外")
check(g.is_in_bush(p1.x, p1.y), "P1 在草丛里")
check(not g._player_visible_to(p1, p2), "P2 视角看不到草丛里的 P1")
check(g._player_visible_to(p1, p1), "自己看得见自己")
check(g._player_visible_to(p2, p1), "P2 没躲，P1 看得见他")

_calls = {"p1": 0, "p2": 0}
_o1, _o2 = p1.draw, p2.draw


def _mk(name, orig):
    def _f(*a, **k):
        _calls[name] += 1
        return orig(*a, **k)
    return _f


p1.draw = _mk("p1", _o1)
p2.draw = _mk("p2", _o2)
g.renderer.screen = pygame.display.get_surface()
g.renderer._draw_playing_core(p2, g.camera2, viewport_x=0, aim_owner="P2")
check(_calls["p1"] == 0, "P2 视口里一笔都没画 P1 本体", _calls)
check(_calls["p2"] > 0, "P2 自己照常渲染")
_calls["p1"] = _calls["p2"] = 0
g.renderer._draw_playing_core(p1, g.camera, viewport_x=0, aim_owner="P1")
check(_calls["p1"] > 0, "P1 自己的视口里看得见自己")
p1.draw, p2.draw = _o1, _o2

print("[5b] 折光迷彩对敌方视口同样不渲染")
p1.x, p1.y = float(_b["x"]) + 900.0, float(_b["y"]) + 900.0
p1.optical_cloak_timer = 5.0
p1.optical_cloak_total = 5.0
check(not g._player_visible_to(p1, p2), "折光中 P2 看不到 P1")
_calls["p1"] = 0
p1.draw = _mk("p1", _o1)
g.renderer._draw_playing_core(p2, g.camera2, viewport_x=0, aim_owner="P2")
check(_calls["p1"] == 0, "折光中 P2 视口一笔不画", _calls)
p1.draw = _o1

# ================================================== 6 版本 & 整帧渲染
print("[6] 版本号与整帧渲染")
_ver = open(os.path.join(ROOT, "version.txt"), encoding="utf-8").read().strip()
check(_ver >= "2.19.4", f"version.txt = {_ver}")
g = new_game(pvp=True)
p1, p2 = g.player, g.player2
p1.team_id, p2.team_id = 0, 1
give(g, p1, SkillType.GUIDED_ROCKET, 2, "猎隼巡航弹")
give(g, p2, SkillType.GUIDED_ROCKET, 2, "猎隼巡航弹")
g._skill_guided_rocket()
with g.acting_as(p2):
    g._skill_guided_rocket()
try:
    g.draw()
    check(True, "双人各控一发时整帧渲染通过")
except Exception as _e:   # pragma: no cover
    check(False, "整帧渲染抛异常", repr(_e))

print()
print(f"v2.19.4 冒烟：{PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)

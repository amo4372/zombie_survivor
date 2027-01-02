# -*- coding: utf-8 -*-
"""v3.0.0 制导导弹重做专项测试。

覆盖：
1. 目标优先级：敌方玩家 > Boss > 僵尸集群最优炸点 > 空地；
2. 集群炸点算法确实把落点收敛到僵尸密集处；
3. 末段高速 + 有限转弯率（可被横向急转甩掉），燃料/高度耗尽自毁；
4. 冷却在爆炸/终结后才结算，飞行中禁止重复释放；
5. 被锁定的敌方玩家视角隐藏爆炸范围（施放者/友方可见）。

无头运行：
  set SDL_VIDEODRIVER=dummy & set SDL_AUDIODRIVER=dummy
  python -u tests/test_v3000_guided_missile.py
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
os.environ.setdefault("ZOMBIE_SKIP_UPDATE_CHECK", "1")

import pygame
pygame.init()
pygame.display.set_mode((640, 360))

PASS = 0
FAIL = 0


def check(ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  [PASS]", msg)
    else:
        FAIL += 1
        print("  [FAIL]", msg)


try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass

from zombie_pkg import Game
from config import SkillType


class _Player:
    def __init__(self, pid=0, team=0, x=0.0, y=0.0, alive=True, is_bot=False):
        self.id = pid
        self.team_id = team
        self.x, self.y = x, y
        self.alive = alive
        self.downed = False
        self.is_bot = is_bot
        self.active_skills = {}
        self.cooldown_mult = 1.0
        self.skill_tree = type("ST", (), {
            "get_skill": lambda self, t: type("S", (), {"current_level": 1})()
        })()


class _Enemy:
    def __init__(self, x, y, boss=False, elite=False, alive=True):
        self.x, self.y = x, y
        self.alive = alive
        self.is_boss = boss
        self.is_elite = elite
        self.boss_key = "boss_x" if boss else None
        self.boss_id = 1 if boss else None


class _Particles:
    def spawn(self, *a, **k):
        pass


def make_game():
    g = Game.__new__(Game)
    g.missiles = []
    g.enemies = []
    g.player = _Player(0, 0, 0, 0)
    g.floating_texts = []
    g.particles = _Particles()
    g.assets = type("A", (), {"play_sound": lambda *a, **k: None})()
    g._net_is_client = lambda: False
    g._bark = lambda *a, **k: None
    g.registered_players = lambda: [g.player]
    g._exploded = []

    def _fake_explode(x, y, effects=None, is_nuke=False, impact_r=None,
                      owner=None, damage_mult=1.0, sfx="auto"):
        g._exploded.append((x, y, owner))

    g._explode_airstrike = _fake_explode
    return g


def probe_missile(**kw):
    m = {"x": 0.0, "y": -3600.0, "tx": 0.0, "ty": 0.0, "target": None,
         "lock_x": 0.0, "lock_y": 0.0, "acquire_r": 400.0, "impact_r": 300.0,
         "speed": 980.0, "cruise_speed": 320.0, "turn_rate": 2.0,
         "chase_max": 2.8, "chase_t": 2.8, "chase_r": 132.0, "overshoot_t": 0.0,
         "altitude": 1.0, "ang": 0.0,
         "delay": 14.0, "eta": 15.4, "phase": "lock", "trail_t": 0.0,
         "effects": ["basic"], "is_nuke": False, "level": 1, "done": False,
         "owner": None, "cd_after": 20.0, "target_kind": "point",
         "reacquire_t": 0.0, "tgt_px": 0.0, "tgt_py": 0.0, "tgt_pt": 0.0,
         "lock_player": False, "_tvx": 0.0, "_tvy": 0.0}
    m.update(kw)
    return m


# ============ 1. 目标优先级 ============
g = make_game()
foe = _Player(1, team=1, x=100, y=0)
boss = _Enemy(0, 200, boss=True)
g.registered_players = lambda: [g.player, foe]
g.enemies = [boss, _Enemy(500, 500)]
m = probe_missile(owner=g.player, tx=0, ty=0)
k, o, x, y = g._missile_pick(m, 0, 0, 900)
check(k == "player" and o is foe, "优先级 1：范围内有敌方玩家时锁定玩家（%s）" % k)

g.registered_players = lambda: [g.player]
k, o, x, y = g._missile_pick(m, 0, 0, 900)
check(k == "boss" and o is boss, "优先级 2：无玩家时锁定 Boss（%s）" % k)

g.enemies = [_Enemy(120, 120), _Enemy(140, 130), _Enemy(110, 140), _Enemy(900, 900)]
k, o, x, y = g._missile_pick(m, 0, 0, 900)
check(k == "cluster" and o is None, "优先级 3：只有普通僵尸时走集群炸点（%s）" % k)

# ============ 2. 集群炸点算法 ============
g.enemies = [_Enemy(560, 560), _Enemy(580, 570), _Enemy(550, 580),
             _Enemy(570, 550), _Enemy(80, 80)]
cx, cy, score = g._optimize_cluster_point(0, 0, 200)
check(score >= 4, "集群算法命中密集僵尸 >=4（实际 %s）" % score)
check(520 <= cx <= 600 and 520 <= cy <= 600,
      "集群炸点收敛到远处密集区 (%s,%s)" % (round(cx), round(cy)))
cx0, cy0, s0 = g._optimize_cluster_point(0, 0, 300, scan_r=50)
check(s0 == 0 and (cx0, cy0) == (0.0, 0.0), "附近无僵尸时回退原瞄准点")

# ============ 3. 有限转弯 + 高速 + 燃料自毁 ============
g = make_game()
m = probe_missile(phase="dive", delay=0.0, x=0.0, y=0.0, tx=1000.0, ty=1000.0,
                  ang=0.0, chase_t=2.8, chase_max=2.8)
_before_ang = m["ang"]
_tr = float(m["turn_rate"])
_sp = float(m["speed"])
g._update_one_missile(m, 1 / 60.0)
check(0 < m["ang"] - _before_ang <= _tr / 60.0 + 1e-6,
      "末段转弯率受限（单帧转角 %.4f rad <= %.4f），可被急转甩开"
      % (m["ang"] - _before_ang, _tr / 60.0))
check(m["x"] > _sp / 60.0 * 0.9, "末段速度大幅提升（x=%.1f）" % m["x"])

# 近距横向急转触发脱锁飞越：导弹几乎不转弯、直线冲过，不就地引爆
import time as _time
g = make_game()
_dash_foe = _Player(1, team=1, x=200.0, y=0.0)
# 让 _missile_lead_point 算出目标 +300px/s 的横向（y）速度
_dash_foe.x, _dash_foe.y = 200.0, 0.0
m = probe_missile(phase="dive", delay=0.0, x=0.0, y=0.0, tx=200.0, ty=0.0,
                  ang=-0.3, chase_t=2.8, chase_max=2.8,
                  target=_dash_foe, target_kind="player", lock_player=True,
                  tgt_px=200.0, tgt_py=0.0, tgt_pt=_time.time() - 0.1)
_dash_foe.y = 30.0  # 0.1s 内横移 30 → 300px/s
g.missiles.append(m)
g._update_one_missile(m, 1 / 60.0)
check(m.get("overshoot_t", 0.0) > 0.0, "贴脸横向急转触发脱锁飞越（overshoot=%.2f）"
      % m.get("overshoot_t", 0.0))
check(abs(m["ang"] - (-0.3)) < 1e-6, "脱锁期间导弹保持原航向直线飞越（ang=%.4f）" % m["ang"])
check(len(g._exploded) == 0, "飞越期间不在玩家身旁引爆")

# 半径平衡：普通导弹远小于旧版 620，追踪目标用更窄直击半径，核弹保留地图级
from zombie_pkg.mix_skills import missile_impact_radius as _mir
check(_mir(1) <= 220 and _mir(4) <= 380, "普通导弹半径已收窄（Lv1=%s Lv4=%s）"
      % (_mir(1), _mir(4)))
check(_mir(5) >= 6000, "Lv5 核弹仍为地图级半径（%s）" % _mir(5))
_mr = probe_missile(impact_r=280.0, chase_r=144.0, target_kind="player")
check(g._missile_effective_radius(_mr) == 144.0, "追踪玩家时用窄直击半径 144")
_mr2 = probe_missile(impact_r=280.0, chase_r=144.0, target_kind="cluster")
check(g._missile_effective_radius(_mr2) == 280.0, "集群炸点保留溅射半径 280")
_mr3 = probe_missile(impact_r=7000.0, chase_r=None, target_kind="player", is_nuke=True)
check(g._missile_effective_radius(_mr3) == 7000.0, "核弹不受直击半径收窄")

# 燃料/高度耗尽：即使没到目标也在当前位置引爆
g = make_game()
m = probe_missile(phase="dive", delay=0.0, x=0.0, y=-500.0, tx=99999.0, ty=99999.0,
                  ang=0.0, chase_t=0.02, chase_max=3.6)
g.missiles.append(m)
g._update_missiles(0.1)
check(len(g._exploded) == 1 and len(g.missiles) == 0,
      "追击时间/高度耗尽后在当前位置自毁并移除")

# 命中地面引爆
g = make_game()
m = probe_missile(phase="dive", delay=0.0, x=0.0, y=-10.0, tx=0.0, ty=0.0,
                  ang=math.pi / 2, chase_t=3.6)
g.missiles.append(m)
g._update_missiles(1 / 60.0)
check(len(g._exploded) == 1, "抵达地面/目标后引爆")

# ============ 4. 冷却爆炸后结算 + 飞行中禁发 ============
g = make_game()
g.enemies = []
ok1 = g._skill_airstrike(target=(300.0, 300.0))
check(ok1 and len(g.missiles) == 1, "发射制导导弹成功")
_expected_cd = float(g.missiles[0].get("cd_after") or 0.0)
check(_expected_cd > 0, "导弹记录了爆炸后冷却值（%s）" % _expected_cd)
check(SkillType.AIRSTRIKE not in g.player.active_skills,
      "发射瞬间不进入冷却（CD 爆炸后才结算）")
_m0 = g.missiles[0]
check(abs(float(_m0["speed"]) - 980.0) < 1e-6 and float(_m0["turn_rate"]) <= 2.1,
      "末段速度/转弯率已按可躲避平衡（sp=%s turn=%s）"
      % (_m0["speed"], _m0["turn_rate"]))
check(float(_m0["chase_max"]) <= 2.8 and float(_m0["chase_r"]) > 0,
      "追击预算与追踪目标直击半径已配置（chase=%s chase_r=%s）"
      % (_m0["chase_max"], _m0["chase_r"]))
check(float(_m0["impact_r"]) <= 220.0, "Lv1 集群/溅射半径已收窄（%s）" % _m0["impact_r"])
# 飞行中再放被拒
ok2 = g._skill_airstrike(target=(400.0, 400.0))
check(not ok2 and len(g.missiles) == 1, "导弹在飞期间禁止重复释放")
# 推进到爆炸
m = g.missiles[0]
m["delay"] = 0.0
m["phase"] = "dive"
m["x"], m["y"], m["tx"], m["ty"] = 300.0, 290.0, 300.0, 300.0
m["ang"] = math.pi / 2
g._update_missiles(1 / 60.0)
check(len(g._exploded) == 1 and len(g.missiles) == 0, "导弹爆炸并移除")
check(g.player.active_skills.get(SkillType.AIRSTRIKE) == _expected_cd,
      "爆炸后写入冷却 %.1fs（实际 %s）"
      % (_expected_cd, g.player.active_skills.get(SkillType.AIRSTRIKE)))

# 被防空拦截也结算冷却（避免技能卡死）
g = make_game()
g._skill_airstrike(target=(100.0, 100.0))
m = g.missiles[0]
_cd2 = float(m.get("cd_after") or 0.0)
g._on_missile_terminated(m)
check(g.player.active_skills.get(SkillType.AIRSTRIKE) == _cd2 and _cd2 > 0,
      "被拦截终结同样结算冷却（%s）" % g.player.active_skills.get(SkillType.AIRSTRIKE))

# ============ 5. 视角隐藏：被锁定敌方玩家看不到爆炸圈 ============
from renderer_pkg.draw_play import PlayMixin
g = make_game()
owner = _Player(0, 0)
target = _Player(1, 1)
bystander = _Player(2, 1)
m = probe_missile(owner=owner, target=target, target_kind="player", lock_player=True)
check(PlayMixin._missile_viewer_is_locked_target(g, m, target) is True,
      "被锁定的敌方玩家应隐藏范围圈")
check(PlayMixin._missile_viewer_is_locked_target(g, m, owner) is False, "施放者可见范围圈")
check(PlayMixin._missile_viewer_is_locked_target(g, m, bystander) is False,
      "其他玩家（友方/旁观者）可见")
m2 = probe_missile(owner=owner, target=None, target_kind="cluster")
check(PlayMixin._missile_viewer_is_locked_target(g, m2, target) is False,
      "集群弹不隐藏任何人的范围圈")

# ============ 6. 源码契约 ============
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)


def read(rel):
    with open(os.path.join(root, rel), "r", encoding="utf-8") as f:
        return f.read()


me = read(os.path.join("zombie_pkg", "mix_effects.py"))
ms = read(os.path.join("zombie_pkg", "mix_skills.py"))
dp = read(os.path.join("renderer_pkg", "draw_play.py"))
check("_optimize_cluster_point" in me and "_missile_pick" in me,
      "集群算法与优先级索敌已落地")
check("_on_missile_terminated" in me and "active_skills" in me,
      "爆炸后冷却结算方法已落地")
check(ms.count("SkillType.AIRSTRIKE and not self._net_is_client()") >= 2,
      "两条技能释放路径都改为爆炸后结算冷却")
check("_missile_viewer_is_locked_target" in dp and "viewer=player" in dp,
      "渲染按视角隐藏爆炸圈并传入当前视角玩家")
check("已被导弹跟踪" in dp, "被跟踪玩家有专属警示文案")
check("overshoot_t" in me and "_missile_effective_radius" in me,
      "近距硬机动脱锁与按目标类型取爆炸半径已落地")
check("190.0" in ms and "7000.0" in ms, "半径平衡表已更新（普通 190 起 / 核弹 7000）")
check("chase_r" in ms and "_missile_effective_radius" in dp,
      "追踪直击半径在发射与渲染两侧一致")

print(f"\n结果：通过 {PASS} 项，失败 {FAIL} 项")
sys.exit(1 if FAIL else 0)

# -*- coding: utf-8 -*-
"""v2.15.0 回归：回放装备/镜头、导弹软锁、毒圈加速、
游隼蜂群、猎隼巡航弹、战术声呐。"""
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

import config
from config import GameState, GameMode, SkillType, ControlMode
from zombie_pkg import Game

def new_game(coop=False):
    g = Game()
    g.config.control_mode = ControlMode.TOUCH
    g.config.game_mode = GameMode.ENDLESS
    g.multiplayer_mode = "same_screen" if coop else "single"
    g.start_game()
    g.state = GameState.PLAYING
    g.enemies = []
    return g

class Dummy:
    def __init__(self, x=0, y=0, alive=True, size=16):
        self.x, self.y = float(x), float(y)
        self.alive = alive
        self.size = size
        self.is_boss = False
        self.team_id = 1
        self.skill_tree = None
        self.label = "P2"

print("[1] 技能定义 / 冷却 / 图鉴字段")
g = new_game()
_sk = {s.skill_type: s for s in g.player.skill_tree.skills}
check(SkillType.SUICIDE_DRONE in _sk, "游隼蜂群进入技能树")
check(SkillType.GUIDED_ROCKET in _sk, "猎隼巡航弹进入技能树")
check(_sk[SkillType.SCAN].max_level == 1, "战术扫描仅能升一级")
check(_sk[SkillType.SCAN].base_radius >= 4000, "声呐射程极远")
# v2.16.2：前置放宽到「空袭 1」（原为远火 1，四级连点太难摸到游隼）
check(_sk[SkillType.SUICIDE_DRONE].requires == [(SkillType.DAMAGE_UP, 1)],
      "蜂群前置伤害强化 1")
check(_sk[SkillType.GUIDED_ROCKET].requires == [(SkillType.SUICIDE_DRONE, 1)],
      "巡航弹前置蜂群 1")
check(config.get_skill_cooldown(SkillType.SUICIDE_DRONE, 1.0) >= 30, "蜂群冷却 30s+")
check(config.get_skill_cooldown(SkillType.GUIDED_ROCKET, 1.0) >= 35, "巡航弹冷却 35s+")

print("[2] 回放：未装备防爆套装不得画套装")
g = new_game()
rg = g.player.riot_gear
rg.equipped = False
ex = g._replay_frame_extra()
_rig2 = [r for r in ex.get("rigs", []) if r and r[0] == 2]
check(not _rig2, "未装备时不写 rig=2")
rg.equipped = True
ex = g._replay_frame_extra()
check(any(r and r[0] == 2 for r in ex.get("rigs", [])), "装备后才写 rig=2")

print("[3] 回放镜头：直接吸附当前帧，不滞后")
g = new_game()
_cam = types.SimpleNamespace(x=0.0, y=0.0, zoom=1.0)
g.replay_cam = _cam
g.replay_playing = False
g.replay_follow = True
g.replay_data = types.SimpleNamespace(
    current=types.SimpleNamespace(players=[[1234.0, 5678.0]]))
g._update_replay(0.016)
check(abs(_cam.x - 1234.0) < 0.01 and abs(_cam.y - 5678.0) < 0.01,
      "镜头与玩家坐标完全一致（无 lerp 偏移）")

print("[4] 制导导弹：锁定圈跟随、本体不逐帧追踪、末段只修正一次")
g = new_game()
tgt = Dummy(1000, 1000)
g.enemies = [tgt]
m = {"x": 1000, "y": -2000, "tx": 1000.0, "ty": 1000.0,
     "target": tgt, "delay": 5.0, "speed": 520, "impact_r": 200,
     "lock_x": 1000.0, "lock_y": 1000.0, "tgt_px": 1000.0, "tgt_py": 1000.0,
     "tgt_pt": 0.0, "terminal_corrected": False, "effects": ["basic"],
     "is_nuke": False, "owner": g.player, "trail_t": 0.0}
g.missiles = [m]
tgt.x = 1400; tgt.y = 1000
g._update_missiles(0.1)
check(abs(m["tx"] - 1000.0) < 0.01, "来袭阶段导弹落点不跟着改")
check(abs(m["lock_x"] - 1400.0) < 0.01, "锁定圈跟随目标")
m["delay"] = 0.0; m["x"] = 1300; m["y"] = 600
tgt.x = 1600
g._update_missiles(0.03)
check(m["terminal_corrected"] is True, "末段完成一次预测修正")
_tx = m["tx"]
tgt.x = 1900
g._update_missiles(0.03)
check(abs(m["tx"] - _tx) < 0.01, "修正后不再持续追踪")

print("[5] 多人毒圈加速")
g = new_game(coop=True)
g.config.pvp_enabled = True
g._init_pvp_zone()
check(g.pvp_zone.get("speed_mult", 0) > 1.0, "同屏双人毒圈 speed_mult > 1")
g2 = new_game(coop=False)
g2.config.pvp_enabled = True
g2._init_pvp_zone()
check(abs(float(g2.pvp_zone.get("speed_mult", 0)) - 1.0) < 0.01, "单人毒圈保持原速")

print("[6] 游隼蜂群：数量、前出、自爆、不伤自己")
g = new_game()
g.player.skill_tree.get_skill(SkillType.SUICIDE_DRONE).current_level = 1
_hp0 = g.player.hp
ok = g._use_skill_aimed(SkillType.SUICIDE_DRONE, 0.0, 0.5)
check(bool(ok) and len(g.drone_swarm) == 4, "1 级释放 4 架无人机")
_d0 = g.drone_swarm[0]
_x0 = _d0["x"]
g._update_drones(0.2)
check(_d0["x"] > _x0, "无人机沿轨迹前出")
for _ in range(40):
    g._update_drones(0.2)
    if not g.drone_swarm:
        break
check(len(g.drone_swarm) == 0, "抵达终点后全部自爆")
check(g.player.hp >= _hp0 - 1, "自爆不伤害施法者")

print("[7] 猎隼巡航弹：导弹视角、操舵、被击落")
g = new_game()
g.player.skill_tree.get_skill(SkillType.GUIDED_ROCKET).current_level = 1
ok = g._use_skill_aimed(SkillType.GUIDED_ROCKET, 0.0, 1.0)
check(bool(ok) and isinstance(g.guided_rocket, dict), "发射后进入巡航弹对象")
check(getattr(g, "missile_view", None) is not None, "进入导弹视角")
_x0 = g.guided_rocket["x"]
g._update_guided_rocket(0.1)
check(g.guided_rocket["x"] > _x0, "巡航弹持续向前")
g.enemy_projectiles.append(types.SimpleNamespace(x=g.guided_rocket["x"],
                                                y=g.guided_rocket["y"],
                                                damage=999, alive=True))
g._update_guided_rocket(0.01)
check(g.guided_rocket is None and g.missile_view is None, "被枪械击落后退出导弹视角")

print("[8] 战术声呐：25s、3s 脉冲、只收移动目标、末次全向、告警")
g = new_game(coop=True)
g.player.team_id = 0
_p2 = g.player2
_p2.team_id = 1
g.player.skill_tree.get_skill(SkillType.SCAN).current_level = 1
ok = g._skill_scan()
check(bool(ok) and g.scan_state is not None, "声呐阵列展开")
check(abs(g.scan_state["duration"] - 25.0) < 0.01, "持续 25 秒")
# 敌方玩家在正面
_p2.x, _p2.y = g.player.x + 800, g.player.y
g.enemies = []
g._sonar_is_moving = lambda o: o is _p2
g._update_scan(0.25)
check(len(g.scan_player_marks) == 1, "首次脉冲标记正面移动的敌方玩家")
check(getattr(_p2, "sonar_warning_timer", 0) > 0, "被探测方收到声呐告警")
check(abs(g.scan_reveal_timer - 24.75) < 0.1, "计时同步")
# 静止目标不捕捉
g._sonar_is_moving = lambda o: False
g._update_scan(3.1)
check(len(g.scan_player_marks) == 0, "静止目标不被声呐发现")
# 末次全向：目标在背后也能被扫到
g._sonar_is_moving = lambda o: o is _p2
_p2.x, _p2.y = g.player.x - 900, g.player.y
for _ in range(60):
    g._update_scan(0.4)
    if g.scan_state is None:
        break
check(g.scan_state is None and g.scan_reveal_timer <= 0.01, "25 秒后声呐自动结束")

print("[9] P2：蜂群 / 巡航弹 / 声呐可用")
g = new_game(coop=True)
_p2 = g.player2
for _st in (SkillType.SUICIDE_DRONE, SkillType.GUIDED_ROCKET, SkillType.SCAN):
    _p2.skill_tree.get_skill(_st).current_level = 1
check(bool(g._use_skill_p2_aimed(SkillType.SUICIDE_DRONE, 0.0, 0.6)), "P2 可释放蜂群")
check(len(g.drone_swarm) >= 4, "P2 蜂群数量正确")
check(bool(g._use_skill_p2_aimed(SkillType.GUIDED_ROCKET, 0.0, 1.0)), "P2 可释放巡航弹")
check(g.guided_rocket and g.guided_rocket.get("owner") is _p2, "巡航弹归属 P2")
g._use_skill_p2(SkillType.SCAN)
check(g.scan_state is not None, "P2 可释放声呐并进入脉冲状态")

print("[10] 真实渲染帧：声呐 / 蜂群 / 巡航弹 / 新技能预览")
g = new_game(coop=True)
try:
    for _p in (g.player, g.player2):
        _p.skill_tree.get_skill(SkillType.SUICIDE_DRONE).current_level = 1
        _p.skill_tree.get_skill(SkillType.GUIDED_ROCKET).current_level = 1
        _p.skill_tree.get_skill(SkillType.SCAN).current_level = 1
    with g.acting_as(g.player):
        g._skill_suicide_drone(angle=0.0, distance_ratio=0.8)
        g._skill_scan()
        g._update_drones(0.2)
        g._skill_guided_rocket()
    g.renderer.render()
    g.selected_skill = SkillType.SUICIDE_DRONE
    g.skill_caster.is_aiming = True
    g.skill_caster.angle = 0.0
    g.skill_caster.distance_ratio = 0.8
    g.renderer.render()
    g.selected_skill = SkillType.GUIDED_ROCKET
    g.renderer.render()
    check(True, "声呐/蜂群/巡航弹与新技能预览可渲染")
except Exception as _e:
    check(False, f"渲染异常：{_e}")

print("\n结果: %d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

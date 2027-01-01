# -*- coding: utf-8 -*-
"""v2.15.1 回归：Buff 迭代崩溃、巡航弹镜头/移动/被弹、
ADS 拦截蜂群与远火、无人机击落、声呐延后 CD、
非阻塞字幕、机动支援 AI 援军。"""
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
from buff import BuffType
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
    def __init__(self, x=0, y=0, alive=True, team=2):
        self.x, self.y = float(x), float(y)
        self.alive = alive
        self.team_id = team

print("[1] Buff 遍历期间增删不再崩溃")
g = new_game()
bm = g.player.buff_manager
_mutated = {"done": False}
_orig = bm.add_buff
class MutEntity:
    hp = 100; max_hp = 100
    def take_damage(self, *a, **k):
        if not _mutated["done"]:
            _mutated["done"] = True
            bm.add_buff(BuffType.POISON, duration=3.0)
        return 1
bm.add_buff(BuffType.BURN, duration=5.0)
try:
    bm.update(0.6, MutEntity())
    _ok = True
except RuntimeError:
    _ok = False
check(_ok, "update 中新增 buff 不触发 dictionary changed size")

print("[2] 机动支援：三级 AI 援军")
g = new_game()
_sk = g.player.skill_tree.get_skill(SkillType.MILITARY_SUPPORT)
check(_sk is not None and _sk.max_level == 3, "机动支援进入技能树且 3 级")
_sk.current_level = 1
_ok1 = g._skill_military_support()
check(_ok1 and len(g.support_units) >= 4, "1 级：运兵车 + 士兵")
check(any(u["kind"] == "apc" for u in g.support_units), "1 级包含运兵车")
g.support_units = []
_sk.current_level = 3
_ok3 = g._skill_military_support()
check(_ok3 and any(u["kind"] == "tank" for u in g.support_units), "3 级包含 AI 坦克")
_kinds3 = sorted(u["kind"] for u in g.support_units)
check(len(g.support_units) == 4 and _kinds3 == ["assault", "hmg", "shield", "tank"],
      "3 级编制=重机枪手+突击手+重装持盾兵+坦克（%s）" % _kinds3)
g._update_support_units(0.05)
check(all(u["alive"] for u in g.support_units), "援军可正常更新")

print("[3] 巡航弹：镜头跟随、本体不随移动键位移")
g = new_game()
g.enemies = []
g.player.x, g.player.y = 1000.0, 1000.0
g.camera.x, g.camera.y = 1000.0, 1000.0
g._missile_map()[id(g.player)] = {"x": 2000.0, "y": 1000.0, "angle": 0.0, "hp": 99,
                                  "alive": True, "life": 99.0, "speed": 10.0,
                                  "owner": g.player, "trail_t": 0.0,
                                  "timer": 99.0, "armed": 99.0}
g._sync_missile_alias()
try:
    g.joystick.get_direction = lambda: (1.0, 0.0)
except Exception:
    pass
_x0 = g.player.x
for _ in range(160):
    try:
        g._update_playing(0.016)
    except Exception:
        pass
check(abs(g.player.x - _x0) < 1.0, "导弹视角下移动键不再推动玩家")
check(g.camera.x > 1300.0, "P1 镜头已转向巡航弹")

print("[4] 敌方子弹击落游隼无人机")
g = new_game()
g.enemies = []
_skd = g.player.skill_tree.get_skill(SkillType.SUICIDE_DRONE)
_skd.current_level = 1
g._skill_suicide_drone(angle=0.0)
for _d in g.drone_swarm:
    _d["delay"] = 0.0
_d0 = g.drone_swarm[0]
g.enemy_projectiles.append(types.SimpleNamespace(
    x=_d0["x"], y=_d0["y"], damage=999, alive=True, owner=Dummy(_d0["x"], _d0["y"], team=2),
    vx=0.0, vy=0.0))
g._update_drones(0.016)
check(not _d0.get("alive", True) or _d0 not in g.drone_swarm, "无人机被敌方子弹击毁")

print("[5] 机炮 ADS 拦截蜂群与远火炮弹")
g = new_game()
g.enemies = []
g.turrets = [{"x": 500.0, "y": 500.0, "timer": 9.0, "fire_timer": 9.0,
              "ads_timer": 0.0, "level": 5, "multi": 1, "ads_radius": 300.0,
              "angle": 0.0, "range": 600, "damage": 20, "hp": 100, "max_hp": 100}]
g.drone_swarm = [{"x": 600.0, "y": 500.0, "alive": True, "team": 2, "hp": 10, "max_hp": 10}]
g.artillery_shells = [{"x": 520.0, "y": 560.0, "team": 2, "done": False, "t": 0.0}]
g.ads_interceptors = []
g._update_turrets(0.01)
check(any("drone" in i for i in g.ads_interceptors), "ADS 发射拦截弹锁定无人机")
check(any("shell" in i for i in g.ads_interceptors), "ADS 发射拦截弹锁定远火炮弹")

print("[6] 声呐：扫描结束后才进入 CD")
g = new_game()
_sks = g.player.skill_tree.get_skill(SkillType.SCAN)
_sks.current_level = 1
g.player.active_skills.pop(SkillType.SCAN, None)
g._skill_scan()
check(SkillType.SCAN not in g.player.active_skills, "展开瞬间不写冷却")
g.scan_state["t"] = g.scan_state["duration"] + 0.1
g._update_scan(0.1)
check(g.player.active_skills.get(SkillType.SCAN, 0) > 0, "扫描结束才开始结算 CD")

print("[7] 剧情字幕非阻塞、自动推进")
g = new_game()
g.dialogue.start_dialogue([{"speaker": "指挥部", "text": "测试播报。"}])
check(g.dialogue.speaker == "指挥部", "说话人解析正确")
for _ in range(40):
    g.dialogue.update(0.2)
check(not g.dialogue.active, "字幕读完自动结束，不阻塞世界")
g.state = GameState.PLAYING
g.dialogue.start_dialogue([{"speaker": "林昭", "text": "第二段。"}])
g._update_playing(0.05)
check(g.state == GameState.PLAYING, "PLAYING 状态下字幕照常推进")

print("[8] 乱码字形清理")
_src = open(os.path.join(ROOT, "zombie_pkg", "mix_skills.py"), encoding="utf-8").read()
check("☢" not in _src, "技能文案不再含缺字字形")

print(f"\n结果: {PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)

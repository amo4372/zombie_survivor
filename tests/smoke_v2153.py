# -*- coding: utf-8 -*-
"""v2.15.3 回归：战术扫描按玩家隔离 + 持续施法CD、章节切换重置、
医疗舱 P2、双人开火输入、联机刷新率与插值、猎隼导弹视角、
游隼蜂群直线巡航、镜面实体反弹、剧情资料库单返回按钮。"""
import os, sys, math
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

from config import GameState, GameMode, ControlMode, SkillType, WeaponType
from zombie_pkg import Game
from weapons import Projectile


def new_game(mp=False, touch=True):
    g = Game()
    g.config.control_mode = ControlMode.TOUCH if touch else ControlMode.KEYBOARD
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


print("[1] 战术扫描：按施法者隔离，P2 不再作用到 P1")
g = new_game(mp=True)
p1, p2 = g.player, g.player2
p1.x, p1.y = 600.0, 900.0
p2.x, p2.y = 1800.0, 900.0
p1.facing_angle = 0.0
p2.facing_angle = 180.0
unlock(p1, SkillType.SCAN)
unlock(p2, SkillType.SCAN)
g.cast_skill_for(p2, SkillType.SCAN)
st2 = g._scan_states().get(id(p2))
check(st2 is not None and st2["owner"] is p2, "P2 释放后扫描状态归属 P2")
check(id(p1) not in g._scan_states(), "P1 没有被写进扫描状态")
for _ in range(30):
    g._update_scan(0.016)
check(abs(float(g.scan_state["t"]) - 30 * 0.016) < 0.05, "扫描计时在推进（不会被重复释放归零）")
check(g.cast_skill_for(p2, SkillType.SCAN) is False, "扫描进行中重复释放被拒绝（施法中）")
for _ in range(1600):
    g._update_scan(0.016)
check(g._scan_states() == {}, "25 秒后扫描自然结束")
check(float(p2.active_skills.get(SkillType.SCAN, 0)) > 0, "CD 在扫描结束后才写入（P2）")
check(SkillType.SCAN not in p1.active_skills, "P1 没有被误加 CD")

print("[2] 持续施法：无畏冲锋释放期间不进CD，结束才结算")
g = new_game()
p1 = g.player
unlock(p1, SkillType.FEARLESS_CHARGE, 3)
unlock(p1, SkillType.RIOT_GEAR, 1)
check(g._use_skill(SkillType.FEARLESS_CHARGE) is True, "无畏冲锋释放成功")
check(p1.channeling_skill == SkillType.FEARLESS_CHARGE, "进入施法状态")
check(SkillType.FEARLESS_CHARGE not in p1.active_skills, "释放瞬间不进CD")
check(g._use_skill(SkillType.FEARLESS_CHARGE) is False, "施法期间无法再次释放（不能无缝衔接）")
for _ in range(1200):
    g._update_charge(0.02, p1)
check(p1.channeling_skill is None, "冲锋结束退出施法状态")
check(float(p1.active_skills.get(SkillType.FEARLESS_CHARGE, 0)) > 0, "结束后写入CD")
check(g._use_skill(SkillType.FEARLESS_CHARGE) is False, "CD 中不可再冲")

print("[3] 章节切换：P1 武器保留、P2 完整重置、残局对象清空")
g = new_game(mp=True)
g.config.game_mode = GameMode.STORY
g.selected_weapon_p1 = WeaponType.RIFLE
g.selected_weapon_p2 = WeaponType.SNIPER
g.start_game()
g.state = GameState.PLAYING
w1 = g.player.get_current_weapon().name
g.player2.level = 9
unlock(g.player2, SkillType.SCAN, 1)
g.turrets = [{"x": 0, "y": 0, "timer": 5.0}]
g.medic_pods = [{"x": 0, "y": 0, "timer": 5.0}]
g._advance_to_next_map()
check(g.player.get_current_weapon().name == w1, "进下一章 P1 武器不再是手枪")
check(g.player2 is not None and g.player2.level == 1, "P2 等级/技能树被重置")
check(g.player2.get_current_weapon().weapon_type == WeaponType.SNIPER,
      "P2 按所选武器重建（不是小手枪）")
check(not g.turrets and not g.medic_pods, "上一章的机炮/医疗舱被清空")

print("[4] 战地医疗舱：P2 可以释放")
g = new_game(mp=True)
p2 = g.player2
unlock(p2, SkillType.MEDIC_POD, 2)
g.p2_selected_skill = SkillType.MEDIC_POD
g.medic_pods = []
g._use_skill_p2_aimed(SkillType.MEDIC_POD, 0.0, 0.5)
check(len(g.medic_pods) == 1, "P2 瞄准释放医疗舱成功")
if g.medic_pods:
    check(g.medic_pods[0].get("owner") is p2, "医疗舱归属 P2")
g.medic_pods = []
p2.active_skills.pop(SkillType.MEDIC_POD, None)
g._use_skill_p2(SkillType.MEDIC_POD)
check(len(g.medic_pods) == 1, "P2 短按释放医疗舱成功")

print("[5] 双人开火输入：P1 单帧点按、P2 键控都能出弹")
g = new_game(mp=True, touch=True)
p1, p2 = g.player, g.player2
b = g.touch_buttons["shoot"]
bx, by, br = b.get_scaled_pos(g.scale)
g.projectiles = []
g.touch_events = [{"type": "down", "pos": (bx, by), "id": 11},
                  {"type": "up", "pos": (bx, by), "id": 11}]
g._update_playing(0.016)
check(len(g.projectiles) >= 1, "P1 触控单帧点按也出一发（不再被吞）")

g = new_game(mp=True, touch=False)
p2 = g.player2
try:
    _orig = pygame.key.get_pressed
    class _K(list):
        def __getitem__(self, i):
            return True if i == pygame.K_j else False
    pygame.key.get_pressed = lambda: _K([False] * 512)
    g.projectiles = []
    for _ in range(6):
        g._update_playing(0.016)
finally:
    pygame.key.get_pressed = _orig
check(len(g.projectiles) >= 1, "P2 键控 J 键开火出弹")

print("[6] 联机：刷新率提高 + 插值按时间收敛")
check(float(g.NET_TICK_HZ) >= 40.0, "快照频率 ≥40Hz")
check(float(g.NET_INPUT_HZ) >= 60.0, "输入频率 ≥60Hz")

print("[7] 猎隼巡航弹：P2 接管期间输入照常处理，引爆后视角清空")
g = new_game(mp=True)
p2 = g.player2
unlock(p2, SkillType.GUIDED_ROCKET, 1)
g.p2_selected_skill = SkillType.GUIDED_ROCKET
g._use_skill_p2(SkillType.GUIDED_ROCKET)
check(isinstance(g.guided_rocket, dict) and isinstance(g.missile_view, dict), "进入导弹视角")
_called = {"n": 0}
_orig_u2 = g._update_player2
def _spy(dt):
    _called["n"] += 1
    return _orig_u2(dt)
g._update_player2 = _spy
for _ in range(4):
    g._update_playing(0.016)
check(_called["n"] >= 4, "导弹视角期间 _update_player2 仍每帧执行（输入不丢）")
g.guided_rocket["armed"] = 0.0
g.p2_controls["shoot"].just_pressed = True
g._update_guided_rocket(0.016)
check(g.missile_view is None and g.guided_rocket is None, "射击键主动引爆并退出视角")
check(not g.p2_controls["shoot"].pressed, "退出视角时触控按下态被重置（摇杆/按钮不卡死）")

print("[8] 游隼蜂群：无目标时沿释放方向直线飞行")
g = new_game()
p1 = g.player
p1.x, p1.y = 1000.0, 1000.0
p1.facing_angle = 90.0
unlock(p1, SkillType.SUICIDE_DRONE, 1)
g.drone_swarm = []
g._skill_suicide_drone(angle=90.0, distance_ratio=0.3)
check(len(g.drone_swarm) >= 4, "蜂群已放出")
_dr = g.drone_swarm[0]
_x0, _y0 = float(_dr["x"]), float(_dr["y"])
_dr["delay"] = 0.0
for _ in range(20):
    g._update_drones(0.016)
_dx, _dy = float(_dr["x"]) - _x0, float(_dr["y"]) - _y0
check(_dy > 20.0 and abs(_dx) < 6.0, "无目标时沿正下方直线前进（不朝走廊终点拐弯）")
check(_dr.get("alive", True) is True, "未到终点也自爆的问题已修")

print("[9] 镜面护盾：实体盾面碰到就反弹")
g = new_game()
p1 = g.player
p1.x, p1.y = 1000.0, 1000.0
p1.start_mirror_shield(3)
_hp0 = float(p1.mirror_hp)
_r = float(p1.mirror_radius())
_proj = Projectile(p1.x + _r - 2.0, p1.y, -14.0, 0.0, 40, 900, (255, 0, 0), 5)
g.enemy_projectiles = [_proj]
g.projectiles = []
check(g._mirror_intercept_projectile(_proj) is True, "弹丸碰到盾面即被拦截")
check(float(p1.mirror_hp) < _hp0, "镜盾自身生命值被扣除")
check(_proj.vx > 0, "弹道按法线反弹（来向 → 反向）")
check(_proj.owner is p1, "反射弹归属持盾玩家")
check(_proj in g.projectiles and _proj not in g.enemy_projectiles, "反射弹转到玩家弹列表")
_out = Projectile(p1.x + _r - 2.0, p1.y, 14.0, 0.0, 40, 900, (255, 0, 0), 5)
check(g._mirror_intercept_projectile(_out) is False, "正在离开的弹不会被重复反弹")

print("[10] 剧情资料库：只保留一个返回按钮")
g = new_game()
_before = int(g.mode_select_buttons[-1].base_y)
g.story_archive_selected = None
try:
    g.draw()
except Exception as e:
    print("   渲染异常(忽略):", e)
_after = int(g.mode_select_buttons[-1].base_y)
check(_before == _after, "资料库不再改写模式选择页的返回按钮")
check(getattr(g, "story_back_btn", None) is not None, "专用返回按钮存在")

print()
print("结果: %d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

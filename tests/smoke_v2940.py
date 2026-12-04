# -*- coding: utf-8 -*-
"""v2.9.40 回归：范围圈的真实半径/性能、钩爪与制导导弹、窗口缩放。

覆盖：
1. 制导导弹各等级爆炸半径不再开超大 SRCALPHA 离屏面（旧版满级 14000x14000 ≈ 784MB）
2. 半径超出屏幕时改画整屏边框，不再"看不到圈"
3. 钩爪预瞄距离 = 装备真实 grapple_max_range（不再是写死的技能射程）
4. 钩爪锁定锚点同样夹在真实射程内
5. 窗口缩小/放大后：玩家仍钉在视口中心、预瞄仍画在玩家附近、渲染器持有当前表面
6. 死亡轮回预瞄圈半径取技能真实 AoE
"""
import os, sys, math, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V): sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
pygame.init(); pygame.display.set_mode((1280, 720))

PASS = FAIL = 0
def check(ok, msg):
    global PASS, FAIL
    if ok: PASS += 1; print("  OK  ", msg)
    else: FAIL += 1; print("  FAIL", msg)

from config import GameState, ControlMode, SkillType
from zombie_pkg import Game
import ui_pkg.skills_ui as _sk_ui

# ======================================================================
print("[1] 范围圈填充：超大半径降级为描边，不再分配巨型 Surface")
_scr = pygame.Surface((1280, 720), pygame.SRCALPHA)
_ok = _sk_ui._ring_fill(_scr, (255, 0, 0), 640, 360, 900, 40)
check(_ok is True, "半径 900（<=2048/2）正常填充")
_t0 = time.time()
for _ in range(3):
    _sk_ui._ring_fill(_scr, (255, 0, 0), 640, 360, 7000, 26)
_dt = (time.time() - _t0) * 1000
check(_dt < 200, f"半径 7000 不分配巨型表面（3 次 {_dt:.1f}ms）")
_sk_ui._ring_fill(_scr, (255, 0, 0), 640, 360, 7000, 26)  # 不应抛异常
check(True, "半径 7000 调用不抛异常")
_sk_ui._ring_outline(_scr, (255, 0, 0), 640, 360, 7000, 3)
check(True, "半径 7000 描边被裁到屏幕对角线后仍可绘制")

# ======================================================================
print("[2] 制导导弹满级预瞄：整屏边框 + 不 OOM")
g = Game(); g.start_game(); g.state = GameState.PLAYING
g.config.control_mode = ControlMode.TOUCH
g.player.x, g.player.y = 1000.0, 1000.0
g.camera.zoom = 1.0
g.camera.x = g.player.x - g.camera.width / 2
g.camera.y = g.player.y - g.camera.height / 2
_sk = g.player.skill_tree.get_skill(SkillType.AIRSTRIKE)
_sk.current_level = 5
g.selected_skill = SkillType.AIRSTRIKE
_c = g.skill_caster
_c.is_aiming = True
_c.angle = 0.0
_c.distance_ratio = 1.0
_c.direct_target = None
_t0 = time.time()
for _ in range(3):
    g.draw()
_dt = (time.time() - _t0) * 1000
check(_dt < 3000, f"满级核弹预瞄 3 帧耗时 {_dt:.0f}ms（未爆内存）")
check(g.skill_effect_radius(SkillType.AIRSTRIKE, g.player) == 7000,
      "满级爆炸半径仍为 7000（数值未被改动）")
_c.is_aiming = False

# 屏幕边框像素：预瞄帧的上边框应被染红
_c.is_aiming = True
g.draw()
_px = g.renderer.screen.get_at((640, 2))
check(_px[0] > 100 and _px[0] > _px[2], f"超屏半径画出整屏边框（像素 {tuple(_px)[:3]}）")

# ======================================================================
print("[3] 钩爪：预瞄距离 = 装备真实射程")
from ui_pkg.skills_ui import SkillCaster
_sc = SkillCaster(100, 100)
_sc.set_max_distance(800)
_sc.angle = 0.0
_sc.distance_ratio = 1.0
_sc.direct_target = None


class _RG:
    def __init__(self, r):
        self.grapple_max_range = r


class _Pl:
    def __init__(self, x, y, r):
        self.x, self.y = x, y
        self.riot_gear = _RG(r)


_pl = _Pl(500.0, 500.0, 320.0)          # 装备射程 320 < 技能最大 800
_shot = pygame.Surface((1280, 720), pygame.SRCALPHA)
_centers = []
_orig_circle = pygame.draw.circle
def _cap(surf, color, center, radius, width=0):
    try:
        _centers.append((int(center[0]), int(center[1]), int(radius)))
    except Exception:
        pass
    return _orig_circle(surf, color, center, radius, width)
pygame.draw.circle = _cap
try:
    _sc._draw_aim_preview(_shot, SkillType.GRAPPLE_PULL, 1.0,
                          cam_x=0.0, cam_y=0.0, player=_pl)
finally:
    pygame.draw.circle = _orig_circle
_end_hit = any(abs(cx - 820) <= 2 and abs(cy - 500) <= 2 for cx, cy, _r in _centers)
check(_end_hit, f"钩爪预瞄终点被夹到装备射程 320（端点 x=820），实测端点 {_centers[:3]}")
check(all(cx <= 821 for cx, _cy, _r in _centers), "钩爪预瞄没有任何部件超出真实射程")

# ======================================================================
print("[4] 钩爪锁定锚点不超过真实射程")
from entities_pkg.gear import RiotGear
rg = RiotGear()
rg.grapple_aiming = True
rg.update_grapple_lock(0.0, 0.0, [], aim_angle=0.0, aim_dist=99999.0)
check(abs(rg.grapple_aim_anchor[0]) <= rg.grapple_max_range + 1e-6,
      f"锚点被夹到 {rg.grapple_max_range}（实际 {rg.grapple_aim_anchor[0]:.1f}）")

# ======================================================================
print("[5] 窗口缩放：玩家居中 + 预瞄跟随 + 渲染器表面同步")
g2 = Game(); g2.start_game(); g2.state = GameState.PLAYING
g2.config.control_mode = ControlMode.TOUCH
g2.player.x, g2.player.y = 1000.0, 1000.0
g2.selected_skill = SkillType.GRENADE
_c2 = g2.skill_caster
for _size in ((640, 480), (1920, 1080), (800, 600), (1280, 720)):
    g2._apply_resize(*_size)
    check(g2.renderer.screen is g2.screen and g2.renderer.screen.get_size() == _size,
          f"{_size} 渲染器持有当前显示表面")
    g2.camera.zoom = 1.0
    g2.camera.x = g2.player.x - g2.camera.width / 2
    g2.camera.y = g2.player.y - g2.camera.height / 2
    _sx, _sy = g2.world_to_screen(g2.player.x, g2.player.y)
    check(abs(_sx - _size[0] / 2) < 2 and abs(_sy - _size[1] / 2) < 2,
          f"{_size} 玩家仍在视口中心（{_sx:.0f},{_sy:.0f}）")

# 缩放后预瞄环仍出现在玩家附近（不是屏幕角落）
g2._apply_resize(800, 600)
g2.camera.zoom = 0.55
g2.camera.x = g2.player.x - g2.camera.width / 2
g2.camera.y = g2.player.y - g2.camera.height / 2
_c2.is_aiming = False
g2.draw()
_a = pygame.surfarray.array3d(g2.renderer.screen).copy()
_sk2 = g2.player.skill_tree.get_skill(SkillType.GRENADE)
if _sk2 is not None:
    _sk2.current_level = 1   # v2.9.42：未拥有技能不再画预瞄
_c2.is_aiming = True
_c2.set_max_distance(g2._get_skill_max_distance(SkillType.GRENADE))
_c2.angle = 90.0
_c2.distance_ratio = 1.0
_c2.direct_target = None
g2.draw()
_b = pygame.surfarray.array3d(g2.renderer.screen)
_d = (_a != _b).any(axis=2)
_xs, _ys = _d.nonzero()
_psx, _psy = g2.world_to_screen(g2.player.x, g2.player.y)
_has = len(_xs) > 0
check(_has and int(_d.sum()) > 1500, "窗口 800x600 + zoom 0.55 时预瞄确实绘制")
if _has:
    _cx = float(_xs.mean())
    check(abs(_cx - int(_psx)) < 90,
          f"预瞄像素重心落在玩家所在列附近（{_cx:.0f} vs 玩家 {int(_psx)}）")

# ======================================================================
print("[6] 死亡轮回预瞄圈半径取真实 AoE（不再是最大射程）")
g3 = Game(); g3.start_game(); g3.state = GameState.PLAYING
_sk3 = g3.player.skill_tree.get_skill(SkillType.SCYTHE_DANCE)
if _sk3 is not None:
    _sk3.current_level = 3
    _r_real = g3.skill_effect_radius(SkillType.SCYTHE_DANCE, g3.player)
    _src = open("ui_pkg/skills_ui.py", encoding="utf-8").read()
    _seg = _src.split("elif skill_type == SkillType.SCYTHE_DANCE:")[1].split("elif skill_type ==")[0]
    check("_sr = _R if _R > 0" in _seg, "死亡轮回圆用 aim_radius（真实 AoE）")
    check("max_skill_distance * scale" not in _seg, "不再拿最大射程当 AoE 半径")
    check(_r_real > 0, f"真实 AoE 半径 {_r_real:.0f}")

print("\n===== v2.9.40 快速回归: PASS=%d FAIL=%d =====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
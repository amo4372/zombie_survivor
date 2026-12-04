# -*- coding: utf-8 -*-
"""v2.9.39 回归：投掷落点/预瞄圈严格基于玩家实体位置，颜色崩溃，配置加载。

覆盖：
1. 颜色任何畸形输入都不再抛 "can't multiply sequence by non-int of type 'float'"
2. 投掷物/技能手雷（P1 键鼠、P1 瞄准、P2、P2 技能）实际落点 == 目标世界点
3. 预瞄不再由按钮层按缓存摄像机绘制；P1 触控预瞄在视口内用本帧 cam/scale 画
4. 摄像机缩放/分屏下，预瞄起点仍然钉在玩家实体位置
5. 王车易位仍能让伪神位移（回归保护）
6. Config 无 hud_bars 时配置加载不再整体失败
"""
import os, sys, math
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V): sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
pygame.init(); _scr = pygame.display.set_mode((1280, 720))

PASS = FAIL = 0
def check(ok, msg):
    global PASS, FAIL
    if ok: PASS += 1; print("  OK  ", msg)
    else: FAIL += 1; print("  FAIL", msg)

from config import GameState, ControlMode, SkillType
from zombie_pkg import Game
from zombie_pkg.grenade_math import flight_velocity, clamp_to_range

# ======================================================================
print("[1] 飞行速度与飞行时间同源（落点 = 目标点）")
for _d in (30.0, 168.0, 400.0, 900.0):
    _vx, _vy, _t = flight_velocity(0.0, 0.0, _d, 0.0)
    _land = 0.0 + _vx * _t
    check(abs(_land - _d) < 1e-6, f"距离 {_d} 精确落点（实到 {_land:.3f}）")
_vx, _vy, _t = flight_velocity(10.0, 10.0, 10.0, 10.0)
check(_t > 0, "原地投掷不产生 0 时间")
_x, _y = clamp_to_range(0, 0, 900, 0, 450)
check(abs(_x - 450) < 1e-6 and abs(_y) < 1e-6, "超出射程的目标点被夹到最大距离")

# ======================================================================
print("[2] 颜色畸形输入不再崩溃（fx.DeathAura / Particle）")
from ui_pkg.fx import DeathAura, Particle, FloatingText, _rgb
check(_rgb("red") == (255, 0, 0), "字符串颜色按命名色解析")
check(_rgb(((10, 20, 30), 255)) == (10, 20, 30), "嵌套序列颜色取内层三元组")
check(_rgb(None) == (200, 200, 200), "None 回退默认色")
check(_rgb((999, -3, 12.7)) == (255, 0, 13), "越界/浮点通道被夹紧取整")
_surf = pygame.Surface((200, 200), pygame.SRCALPHA)
_ok = True
for _bad in ("red", ((1, 2, 3), 255), None, (1, 2), "#00ff00"):
    try:
        _a = DeathAura(100, 100, _bad, max_radius=60)
        _a.draw(_surf, 0, 0, 1.0)
        _p = Particle(100, 100, _bad, 4, (1, 1), 1.0)
        _p.draw(_surf, 0, 0, 1.0)
        _f = FloatingText(10, 10, "x", color=_bad)
    except Exception as e:
        _ok = False
        print("     崩溃:", _bad, e)
check(_ok, "DeathAura / Particle / FloatingText 吃下任意畸形颜色")

# ======================================================================
print("[3] 预瞄绘制归属：按钮层不再画，视口层按本帧 cam/scale 画")
_src_ui = open("ui_pkg/skills_ui.py", encoding="utf-8").read()
_seg = _src_ui.split("    def draw(self, screen, font, skill_type=None")[1].split("\n    def ")[0]
_code = "\n".join(l for l in _seg.split("\n") if not l.strip().startswith("#"))
check("_draw_aim_preview" not in _code, "SkillCaster.draw 不再内部画预瞄（HUD 全屏坐标会串屏）")
_src_dp = open("renderer_pkg/draw_play.py", encoding="utf-8").read()
_core = _src_dp.split("def _draw_playing_core(")[1]
check("_g.skill_caster._draw_aim_preview" in _core, "P1 预瞄在视口内绘制")
check("control_mode == ControlMode.KEYBOARD and _g.skill_caster.is_aiming" not in _core,
      "P1 触控预瞄不再被 KEYBOARD 条件挡掉")

# ======================================================================
print("[4] 摄像机缩放 / 分屏锚点下预瞄起点仍钉在玩家实体位置")
g = Game()
g.start_game()
g.state = GameState.PLAYING
from renderer_pkg.view_transform import world_to_screen, screen_to_world, camera_view
_p = g.player
_p.x, _p.y = 1200.0, 900.0
g.camera.x, g.camera.y = 700.0, 500.0
g.camera.zoom = 0.55
_sc = 1.0
_camx, _camy, _scv = camera_view(g.camera, _p, _sc)
_sx, _sy = world_to_screen(_p.x, _p.y, _camx, _camy, _scv)
_wx, _wy = screen_to_world(_sx, _sy, _camx, _camy, _scv)
check(abs(_wx - _p.x) < 1e-6 and abs(_wy - _p.y) < 1e-6,
      "zoom=0.55 时 world→screen→world 回到玩家实体坐标")
# 锚点应钉在视口中心（半屏中心），玩家缩放后不会跑出屏幕
_vw, _vh = g.camera.width, g.camera.height
check(abs(_sx - _vw / 2.0 * _sc) < 1e-6 and abs(_sy - _vh / 2.0 * _sc) < 1e-6,
      "zoom=0.55 时玩家实体正好落在视口中心")
# 分屏右视口 ox：只做平移，不改变玩家相对视口的锚定
_ox = 640
_sx2, _sy2 = world_to_screen(_p.x, _p.y, _camx, _camy, _scv, _ox, 0)
check(abs((_sx2 - _ox) - _sx) < 1e-6 and abs(_sy2 - _sy) < 1e-6,
      "分屏 ox 只做平移，不改变玩家锚定")

check("_world_scale" in _core, "预瞄使用世界缩放 _world_scale（不被 HUD 的 _ui_scale 覆盖）")
_seg_prev = _core.split("_owner = getattr(self, '_view_owner', None) or player")[1] \
    .split("成就/图鉴解锁 toast")[0]
check("_draw_aim_preview(self.screen, _sk2, _world_scale" in _seg_prev
      and "_draw_aim_preview(self.screen, _g.selected_skill, _world_scale" in _seg_prev,
      "P1/P2 预瞄都按世界缩放绘制")

# 真实渲染：zoom=0.55 时预瞄必须出现在玩家附近，而不是飞到屏幕外
g0 = Game()
g0.start_game()
g0.state = GameState.PLAYING
g0.config.control_mode = ControlMode.TOUCH
g0.player.x, g0.player.y = 1000.0, 1000.0
g0.camera.zoom = 0.55
g0.selected_skill = SkillType.GRENADE
_sk0 = g0.player.skill_tree.get_skill(SkillType.GRENADE)
if _sk0 is not None:
    _sk0.current_level = 1   # v2.9.42：未拥有的技能不再画预瞄
_sc0 = g0.skill_caster
_sc0.is_aiming = False
g0.draw()
_a0 = pygame.surfarray.array3d(g0.renderer.screen).copy()
_sc0.is_aiming = True
_sc0.set_max_distance(g0._get_skill_max_distance(SkillType.GRENADE))
_sc0.angle = 0.0
_sc0.distance_ratio = 1.0
_sc0.direct_target = None
g0.draw()
_b0 = pygame.surfarray.array3d(g0.renderer.screen)
_d0 = (_a0 != _b0).any(axis=2)
_xs0, _ys0 = _d0.nonzero()
_psx, _psy = g0.world_to_screen(g0.player.x, g0.player.y)
_has = len(_xs0) > 0
_near = _has and abs(int(_xs0.min()) - int(_psx)) < 40 and abs(int(_ys0.max()) - int(_psy)) < 200
check(_has and _near and int(_d0.sum()) > 2000,
      "zoom=0.55 时预瞄真的画在玩家附近（而非屏幕角落）")
_sc0.is_aiming = False

# ======================================================================
print("[5] 各投掷入口落点 == 目标点（不再 168 / 2.86x / 4.23x）")
def _simulate(entry, target):
    g.grenades_in_flight = []
    entry(target)
    _gg = g.grenades_in_flight[-1]
    _t = _gg["timer"]
    return _gg["x"] + _gg["vx"] * _t, _gg["y"] + _gg["vy"] * _t, _t

g.config.control_mode = ControlMode.TOUCH
_p.x, _p.y = 500.0, 500.0
_p.throwables = {"incendiary": 5}
g.selected_throwable = "incendiary"
g.throwable_max_dist = 450
_lx, _ly, _lt = _simulate(lambda tg: g._throw_grenade_aimed(math.radians(30), 0.8), None)
_ex, _ey = 500 + math.cos(math.radians(30)) * 450 * 0.8, 500 + math.sin(math.radians(30)) * 450 * 0.8
check(math.hypot(_lx - _ex, _ly - _ey) < 0.01, "P1 瞄准投掷精确落在预瞄点")
check(abs(_lt - 0.42) < 1e-6, "P1 瞄准投掷飞行时间 0.42s")

# P1 技能手雷
_p.x, _p.y = 800.0, 800.0
g._throw_skill_grenade(1200.0, 800.0)
_gg = g.grenades_in_flight[-1]
_lx = _gg["x"] + _gg["vx"] * _gg["timer"]
check(abs(_lx - 1200.0) < 0.01, "P1 技能手雷精确落在目标点")
check(abs((_gg["timer"]) - 0.42) < 1e-6, "P1 技能手雷飞行时间与投掷物一致")

# P2 技能手雷
from entities import Player
g.player2 = Player(g.player.x + 200, g.player.y)
_p2 = g.player2
_p2.x, _p2.y = 200.0, 200.0
g.grenades_in_flight = []
g._throw_skill_grenade_p2(650.0, 200.0, _p2)
_gg = g.grenades_in_flight[-1]
_lx = _gg["x"] + _gg["vx"] * _gg["timer"]
check(abs(_lx - 650.0) < 0.01, "P2 技能手雷精确落在目标点（旧版飞 4.23 倍）")
check(abs(_gg["timer"] - 0.42) < 1e-6, "P2 技能手雷飞行时间与 P1 一致")

# ======================================================================
print("[6] 王车易位仍能让伪神位移（回归保护）")
from zombie_pkg.mix_falsegod import _update_castling
class _E:
    def __init__(self, x, y):
        self.x, self.y, self.alive = x, y, True
_god = _E(1000.0, 1000.0)
_ap = [_E(1400.0, 1200.0), _E(600.0, 1400.0)]
_st = {"fx": [], "castling_t": 0.0, "god_home": (1000.0, 1000.0)}
_update_castling(g, _st, _god, _ap, 0.0)
check((_god.x, _god.y) != (1000.0, 1000.0), "易位后伪神离开原点")
check(_st.get("god_moved_by_skill") is True, "易位登记为允许位移")
check(any(f.get("kind") == "castling" for f in _st["fx"]), "易位特效仍生成")

# ======================================================================
print("[7] Config 缺 hud_bars 也能完整加载后续字段")
from zombie_pkg.game_core import Config
_c = Config()
check(hasattr(_c, "hud_bars") and isinstance(_c.hud_bars, dict), "Config 自带 hud_bars 默认值")
_check_keys = {"hp", "stamina"}
check(_check_keys.issubset(set(_c.hud_bars.keys())), "hud_bars 含 hp/stamina 两段")

print("\n===== v2.9.39 快速回归: PASS=%d FAIL=%d =====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
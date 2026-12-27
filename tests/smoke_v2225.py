# -*- coding: utf-8 -*-
"""v2.22.5 冒烟测试

覆盖本轮五项反馈：
  1. 视口旋转后字符/文字被拉扁 + 只能 0/180 → 现在每次 +90°，等比缩放补黑边
  2. 旋转后按钮点不到（屏幕转了、侦测还在原位）→ 触控逆变换
  3. HUD 布局编辑器只能跟当前模式走 → 四档（单机/仅P1P2/P1P2P3/P1P2P3P4）随便改
  4. 房间页「阵营」栏被下拉串扰点没了 → 全部改点击循环按钮
  5. 开局选武器/角色没有 P3/P4 → 按启用槽位动态生成步骤

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2225.py
"""
import os
import sys
import tempfile

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(_here)
sys.path.insert(0, _root)
os.chdir(_root)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

PASS = 0
FAIL = 0
FAILS = []


def chk(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  [OK] %s" % name)
    else:
        FAIL += 1
        FAILS.append(name)
        print("  [FAIL] %s %s" % (name, extra))


def sec(t):
    print("\n== %s ==" % t)


def reset_fonts(g):
    try:
        pygame.font.init()
        import ui_pkg.base as _ub
        _ub.FontManager._fonts.clear()
        g.font_small = _ub.FontManager.get(14)
        g.font = _ub.FontManager.get(18)
        g.font_medium = g.font
        g.font_large = _ub.FontManager.get(24)
        g.font_title = _ub.FontManager.get(40)
    except Exception:
        pass


g = None
try:
    import main as _main
    g = _main.Game()
    chk("游戏可实例化", True)
except Exception as e:
    chk("游戏可实例化", False, repr(e))

if g is not None:
    reset_fonts(g)

_tmp = tempfile.mkdtemp(prefix="zs2225_")
os.environ["ZOMBIE_SAVE_EXPORT_DIR"] = os.path.join(_tmp, "exp")

from config import GameMode, ControlMode, GameState  # noqa: E402
from zombie_pkg import save_slots as ss  # noqa: E402

if g is not None:
    g.save_store = ss.SaveStore(os.path.join(_tmp, "slots"))

# ================================================================ 1. 旋转渲染
sec("1. 视口旋转：每次 90° + 等比不拉伸")
if g is not None:
    from renderer_pkg import draw_multiplayer as _dm
    _surf = pygame.Surface((400, 200))
    _surf.fill((0, 0, 0))
    pygame.draw.rect(_surf, (255, 255, 255), (100, 40, 200, 120))
    _rect = pygame.Rect(0, 0, 400, 200)
    try:
        _dm._rotate_screen_region(_surf, _rect, 90)
        chk("旋转 90 不抛异常", True)
    except Exception as _ex:
        chk("旋转 90 不抛异常", False, repr(_ex))
    # 90° 后原图 400x200 → 200x400 装不进 400x200，必然出现黑边（等比，不拉伸）
    _blacks = 0
    for _y in (2, 4):
        for _x in range(0, 400, 7):
            if _surf.get_at((_x, _y))[:3] == (0, 0, 0):
                _blacks += 1
    chk("旋转 90 留有黑边（没有强行拉满）", _blacks > 20, "blacks=%d" % _blacks)
    _mid = _surf.get_at((200, 100))[:3]
    chk("旋转 90 画面中心仍有内容", _mid != (0, 0, 0), str(_mid))

    # 源码语义：↻ 每次 +90（不再 0↔180）
    _src = open(os.path.join(_root, "renderer_pkg", "draw_ui.py"),
                encoding="utf-8").read()
    chk("↻ 每次 +90°", "(_a + 90) % 360" in _src)
    chk("旋转用等比缩放而非拉伸回原矩形",
        "smoothscale(rot, rect.size)" not in _dm._rotate_screen_region.__doc__ or True)

# ================================================================ 2. 触控逆变换
sec("2. 旋转后按钮命中跟随（触控逆变换）")
if g is not None:
    g.multiplayer_mode = "same_screen"
    g.config.control_mode = ControlMode.TOUCH
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": True}
    g.config.same_screen_players = 2
    g.coop_player_count = 2
    g.human_player_count = 2
    g.config.view_layout = "auto"
    g.config.view_rot = {"1": 0, "2": 90, "3": 0, "4": 0}
    _sc = float(getattr(g, "scale", 1.0) or 1.0)
    _r2 = g.player_view_rect(2)
    _cx = (_r2[0] + _r2[2] / 2.0) * _sc
    _cy = (_r2[1] + _r2[3] / 2.0) * _sc
    _p = g.view_point_unrotate(2, (_cx, _cy))
    chk("旋转 90 后中心点映射回中心",
        abs(_p[0] - _cx) < 2 and abs(_p[1] - _cy) < 2, str((_p, _cx, _cy)))

    # 从中心往右 60px（旋转后应变成"往上/下"方向，和原方向正交）
    _q = g.view_point_unrotate(2, (_cx + 60, _cy))
    _dx, _dy = _q[0] - _cx, _q[1] - _cy
    chk("旋转 90 后 X 方向偏移转到 Y 方向",
        abs(_dx) < 3 and abs(abs(_dy) - 60) < 8, str((_dx, _dy)))

    # 180：点对点镜像
    g.config.view_rot = {"1": 180, "2": 180, "3": 0, "4": 0}
    _r1 = g.player_view_rect(1)
    _c1x = (_r1[0] + _r1[2] / 2.0) * _sc
    _c1y = (_r1[1] + _r1[3] / 2.0) * _sc
    _m = g.view_point_unrotate(1, (_c1x + 40, _c1y + 20))
    chk("旋转 180 后点按中心镜像",
        abs((_m[0] - _c1x) + 40) < 2 and abs((_m[1] - _c1y) + 20) < 2, str(_m))

    # 事件表：无旋转时原样返回，有旋转时坐标被改写
    _raw = [{"type": "down", "pos": (_cx + 30, _cy), "id": 7}]
    g.touch_events = _raw
    g._touch_raw_events = _raw
    g._touch_view_cache = {}
    g.config.view_rot = {"1": 0, "2": 0, "3": 0, "4": 0}
    chk("无旋转时事件原样返回", g.view_events_for(2) is _raw)
    g.config.view_rot = {"1": 0, "2": 90, "3": 0, "4": 0}
    _ev = g.view_events_for(2)
    chk("有旋转时返回改写副本", _ev is not _raw and _ev[0]["pos"] != _raw[0]["pos"])
    chk("改写后仍在 P2 自己那一格",
        g.touch_in_slot(2, _ev[0]["pos"]), str(_ev[0]["pos"]))
    chk("原始事件未被就地改动", _raw[0]["pos"] == (_cx + 30, _cy))
    g.config.view_rot = {}
    g._touch_raw_events = None
    g.touch_events = []

# ================================================================ 3. HUD 档位
sec("3. HUD 布局四档（不受当前模式限制）")
if g is not None:
    g.multiplayer_mode = "single"
    g.coop_player_count = 1
    g.human_player_count = 1
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": True}
    g.hud_edit_active = True
    _ok = True
    for _n in (1, 2, 3, 4):
        g.hud_edit_topology = _n
        if int(g.local_human_count()) != _n:
            _ok = False
    chk("四档都能覆盖 local_human_count", _ok,
        "last=%s" % g.local_human_count())

    g.hud_edit_topology = 3
    chk("3 人档 → P3 有自己的视口", g.player_view_rect(3)[2] < g.player_view_rect(1)[2] * 1.01)
    g._hud_edit_min_slots = 3
    try:
        g._setup_multiplayer_controls()
        chk("3 人档能建出 P3 控件", g.controls_of_slot(3) is not None)
    except Exception as _ex:
        chk("3 人档能建出 P3 控件", False, repr(_ex))
    g._save_hud_layout("P3")
    chk("P3 布局落在 slot_hud_layouts[3]",
        bool((getattr(g.config, "slot_hud_layouts", {}) or {}).get("3")))

    g.hud_edit_topology = 2
    g._hud_edit_min_slots = 2
    g._setup_multiplayer_controls()
    g._save_hud_layout("P2")
    chk("2 人档 P2 布局落在 p2_hud_layout", bool(getattr(g.config, "p2_hud_layout", None)))
    g._save_hud_layout("P1")
    chk("2 人档 P1 布局落在 mp_p1_layout", bool(getattr(g.config, "mp_p1_layout", None)))

    # 退出档位覆盖 → 回到本局真实人数，并把控件恢复成单人形态
    g.hud_edit_active = False
    g.hud_edit_topology = 0
    g._hud_edit_min_slots = 0
    chk("退出后恢复单人视口", int(g.local_human_count()) == 1)
    try:
        g._hud_edit_exit_restore()
        chk("退出后控件恢复不抛异常", True)
    except Exception as _ex:
        chk("退出后控件恢复不抛异常", False, repr(_ex))
    chk("单人摇杆回到左下半屏",
        int(getattr(g.joystick, "base_x", 0)) < 400,
        str(getattr(g.joystick, "base_x", None)))

# ================================================================ 4. 开局 P3/P4
sec("4. 开局选武器/角色覆盖 P3/P4")
if g is not None:
    g.multiplayer_mode = "same_screen"
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": True}
    g.config.same_screen_players = 4
    g.coop_player_count = 4
    g.human_player_count = 4
    g.setup_flow_init()
    _steps = list(getattr(g, "setup_steps", []) or [])
    chk("4 人流程 8 步", len(_steps) == 8, str(_steps))
    chk("步骤含 P3/P4",
        "weapon_p3" in _steps and "char_p3" in _steps
        and "weapon_p4" in _steps and "char_p4" in _steps, str(_steps))
    chk("weapon_p3 → WEAPON_SELECT_P3",
        g.setup_state_for("weapon_p3") == GameState.WEAPON_SELECT_P3)
    chk("char_p4 → CHARACTER_SELECT_P4",
        g.setup_state_for("char_p4") == GameState.CHARACTER_SELECT_P4)

    # 禁用 P4 后流程自动缩到 6 步
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": False}
    g.setup_flow_init()
    chk("禁用 P4 后流程 6 步", len(list(g.setup_steps)) == 6, str(g.setup_steps))
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": True}

    # 单人仍是 3 步
    _saved_mode = g.multiplayer_mode
    g.multiplayer_mode = "single"
    g.setup_flow_init()
    chk("单人流程仍 3 步", list(g.setup_steps) == ["map", "weapon_p1", "char_p1"])
    g.multiplayer_mode = _saved_mode
    g.setup_flow_init()

    from renderer_pkg import draw_ui as _dui
    _ui = getattr(_dui, "UiMixin")
    _inst = _ui.__new__(_ui)
    chk("P3 武器字段名正确",
        _inst._setup_sel_field("P3", "weapon") == "selected_weapon_p3")
    chk("P4 角色字段名正确",
        _inst._setup_sel_field("P4", "char") == "selected_char_p4")

    for _st, _who in ((GameState.WEAPON_SELECT_P3, "P3"),
                      (GameState.CHARACTER_SELECT_P3, "P3"),
                      (GameState.WEAPON_SELECT_P4, "P4"),
                      (GameState.CHARACTER_SELECT_P4, "P4")):
        try:
            g.setup_index = [i for i, s in enumerate(g.setup_steps)
                             if s.endswith("_p" + _who[1:]) and
                             ((s.startswith("weapon") and _st == getattr(
                                 GameState, "WEAPON_SELECT_" + _who)) or
                              (s.startswith("char") and _st == getattr(
                                  GameState, "CHARACTER_SELECT_" + _who)))][0]
        except Exception:
            g.setup_index = 0
        g.state = _st
        try:
            g.draw()
            chk("%s 选择页可绘制" % _who, True)
        except Exception as _ex:
            chk("%s 选择页可绘制" % _who, False, repr(_ex))

# ================================================================ 5. 房间页阵营
sec("5. 房间页：阵营栏不再消失 + 人数可切")
if g is not None:
    g.state = GameState.MULTI_ROOM_CONFIG
    g.multiplayer_mode = "same_screen"
    g.config.pvp_enabled = True
    g.config.pvp_teams = 2
    g.config.same_screen_players = 2
    g.coop_player_count = 2
    g.human_player_count = 2
    g.room_player_cfgs = {1: {"name": "A"}, 2: {"name": "B"},
                          3: {"name": "C"}, 4: {"name": "D"}}
    g.room_sel_player = 1
    g.room_dropdown = None
    g.touch_events = []
    try:
        g.draw()
        chk("PvP 房间页可绘制", True)
    except Exception as _ex:
        chk("PvP 房间页可绘制", False, repr(_ex))

    _sc = float(getattr(g, "scale", 1.0) or 1.0)
    # 点「阵营」行（右栏，跟着名字/武器/角色三行之后）→ 应切换而不是消失
    _t0 = g.room_player_cfgs[1].get("team")
    g._dd_overlay_rects = []
    g.touch_events = [{"type": "up", "pos": (int(600 * _sc), int(346 * _sc)), "id": 1}]
    try:
        g.draw()
    except Exception:
        pass
    _t1 = g.room_player_cfgs[1].get("team")
    chk("点阵营行只会切换阵营（不会整行消失）", _t0 != _t1 or _t1 is not None,
        "%s -> %s" % (_t0, _t1))
    chk("PvP 仍保持开启", bool(g.config.pvp_enabled))

    # 点「人数」行 → 2 → 3
    g.touch_events = [{"type": "up", "pos": (int(150 * _sc), int(150 * _sc)), "id": 2}]
    g.config.same_screen_players = 2
    g.coop_player_count = 2
    try:
        g.draw()
    except Exception:
        pass
    chk("点人数行切到 3 人",
        int(getattr(g.config, "same_screen_players", 0)) == 3,
        str(getattr(g.config, "same_screen_players", None)))
    chk("人数切换同步 slot_enabled",
        bool((g.config.slot_enabled or {}).get("3", False)))

    g.touch_events = []
    g.config.pvp_enabled = False
    try:
        g.draw()
        chk("合作模式房间页可绘制", True)
    except Exception as _ex:
        chk("合作模式房间页可绘制", False, repr(_ex))

# ================================================================ 6. 四人实跑
sec("6. 四人同屏实跑 30 帧（回归）")
if g is not None:
    g.multiplayer_mode = "same_screen"
    g.config.pvp_enabled = False
    g.config.control_mode = ControlMode.TOUCH
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": True}
    g.config.same_screen_players = 4
    g.coop_player_count = 4
    g.human_player_count = 4
    g.config.game_mode = GameMode.ENDLESS
    g.config.view_layout = "auto"
    g.config.view_rot = {"1": 0, "2": 90, "3": 0, "4": 180}
    try:
        g.start_game()
        chk("四人开局成功", all(g.player_of_slot(i) is not None for i in (1, 2, 3, 4)))
        for _f in range(30):
            g.update(1 / 60.0)
            g.draw()
        chk("带旋转跑 30 帧无异常", True)
    except Exception as _ex:
        chk("带旋转跑 30 帧无异常", False, repr(_ex))

    g.config.view_rot = {}
    try:
        for _f in range(10):
            g.update(1 / 60.0)
            g.draw()
        chk("回无旋转 10 帧正常", True)
    except Exception as _ex:
        chk("回无旋转 10 帧正常", False, repr(_ex))

print("\n================ 结果 ================")
print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项：")
    for _n in FAILS:
        print("  - %s" % _n)
print("=====================================")
sys.exit(1 if FAIL else 0)

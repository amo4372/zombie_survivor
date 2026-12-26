# -*- coding: utf-8 -*-
"""v2.22.0 冒烟测试

覆盖本轮五块需求：
  1. 地图种子（读档后地形一致）
  2. 命名多存档（菜单保存 / 改名 / 可重复 / 列表进入 / 阵亡销毁）
  3. 载具乘坐（board / cancel 入口与按钮）
  4. P2 格挡摇杆残留彻底消失
  5. 同屏 1-4 人（2×2 视口 / 触控分区 / 分阵营 / 别名更新）

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2220.py
"""
import os
import sys
import json
import time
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


def world_sig(world):
    """地形指纹：障碍物 + 草丛（坐标/尺寸/种子）"""
    obs = tuple((o.get("type"), int(o["rect"].x), int(o["rect"].y),
                 int(o["rect"].w), int(o["rect"].h))
                for o in (getattr(world, "obstacles", []) or [])[:120])
    bush = tuple((int(b["x"]), int(b["y"]), int(b["r"])) for b in
                 (getattr(world, "bushes", []) or [])[:80])
    return obs, bush


# ---------------------------------------------------------------- 1. 地图种子
sec("1. 地图种子")
from world import GameWorld  # noqa: E402
from config import MapType  # noqa: E402

_w1 = GameWorld(map_type=MapType.SCHOOL, limited=True, seed=20261226)
_w2 = GameWorld(map_type=MapType.SCHOOL, limited=True, seed=20261226)
_w3 = GameWorld(map_type=MapType.SCHOOL, limited=True, seed=20261227)
chk("同种子地形完全一致", world_sig(_w1) == world_sig(_w2))
chk("不同种子地形不同", world_sig(_w1) != world_sig(_w3))
chk("种子写入 world.seed", getattr(_w1, "seed", None) == 20261226)
chk("草丛也随种子确定", len(_w1.bushes) == len(_w2.bushes) and len(_w1.bushes) > 0)

g = None
try:
    import main as _main
    g = _main.Game()
    chk("游戏可实例化", True)
except Exception as e:
    chk("游戏可实例化", False, repr(e))

if g is not None:
    reset_fonts(g)

_tmp = tempfile.mkdtemp(prefix="zs2220_")
os.environ["ZOMBIE_SAVE_EXPORT_DIR"] = os.path.join(_tmp, "exp")

from zombie_pkg import save_slots as ss  # noqa: E402
from config import GameMode, GameState, ControlMode  # noqa: E402


# ---------------------------------------------------------------- 2. 命名多存档
sec("2. 命名多存档（菜单保存 / 改名 / 重复 / 列表 / 销毁）")
if g is not None:
    g.save_store = ss.SaveStore(os.path.join(_tmp, "slots"))
    g.current_save_slot = None
    g.current_save_name = None
    g.config.control_mode = ControlMode.KEYBOARD
    g.config.game_mode = GameMode.ENDLESS
    g.multiplayer_mode = "single"
    g.coop_player_count = 1
    g.human_player_count = 1
    g.start_game()
    chk("开局有地图种子", isinstance(getattr(g, "map_seed", None), int) and g.map_seed > 0,
        str(getattr(g, "map_seed", None)))

    _sig0 = world_sig(g.world)
    chk("保存面板能打开", bool(g.open_save_dialog()))
    chk("面板默认名非空", bool(str(getattr(g, "save_dialog_text", "") or "").strip()),
        str(getattr(g, "save_dialog_text", None)))
    g.save_dialog_text = "我的第一档"
    chk("确认保存成功", bool(g.confirm_save_dialog(new_slot=False)))
    _s1 = getattr(g, "current_save_slot", None)
    chk("保存后记住当前槽", bool(_s1) and g.save_store.exists(_s1), str(_s1))
    chk("槽名带模式前缀", str(_s1).startswith("endless"), str(_s1))
    _d1 = g.save_store.read(_s1) or {}
    chk("meta 里存了名字", (_d1.get("meta") or {}).get("name") == "我的第一档",
        str((_d1.get("meta") or {}).get("name")))
    chk("state 里存了地图种子", (_d1.get("state") or {}).get("map_seed") == g.map_seed,
        str((_d1.get("state") or {}).get("map_seed")))

    # 另存为新档（同名也允许）
    g.open_save_dialog()
    g.save_dialog_text = "我的第一档"
    chk("另存为新档成功", bool(g.confirm_save_dialog(new_slot=True)))
    _s2 = getattr(g, "current_save_slot", None)
    chk("新槽与旧槽不同", bool(_s2) and _s2 != _s1, "%s vs %s" % (_s2, _s1))
    chk("两份存档都在", g.save_store.exists(_s1) and g.save_store.exists(_s2))

    _lst = g.save_store.list()
    chk("列表里两份同名存档", len(_lst) == 2, str([i.get("slot_id") for i in _lst]))
    chk("列表项带 name", all(i.get("name") == "我的第一档" for i in _lst),
        str([i.get("name") for i in _lst]))
    chk("生效槽 = 最新那份", getattr(g, "current_save_slot", None) == _s2)

    # 覆盖保存（回到旧槽再存，不产生新文件）
    g.current_save_slot = _s1
    g.open_save_dialog()
    g.save_dialog_text = "改名后的档"
    chk("覆盖保存成功", bool(g.confirm_save_dialog(new_slot=False)))
    chk("覆盖不新增文件", len(g.save_store.list()) == 2, str(len(g.save_store.list())))
    _d1b = g.save_store.read(_s1) or {}
    chk("覆盖后名字更新", (_d1b.get("meta") or {}).get("name") == "改名后的档",
        str((_d1b.get("meta") or {}).get("name")))

    # 读档：地形必须一致
    _seed_before = g.map_seed
    chk("读档成功", bool(g.load_game_state(_s1)))
    chk("读档后恢复同一个种子", g.map_seed == _seed_before,
        "%s vs %s" % (g.map_seed, _seed_before))
    chk("读档后地形一致", world_sig(g.world) == _sig0,
        "obstacles %d vs %d" % (len(world_sig(g.world)[0]), len(_sig0[0])))
    chk("读档后槽名恢复", getattr(g, "current_save_slot", None) == _s1,
        str(getattr(g, "current_save_slot", None)))

    # 阵亡销毁
    g.discard_current_save()
    chk("阵亡后销毁本局存档", not g.save_store.exists(_s1))
    chk("销毁后清空当前槽", getattr(g, "current_save_slot", None) is None)
    chk("其它存档不受影响", g.save_store.exists(_s2))

    # 列表页渲染（带名字 + 删除按钮）
    g.state = GameState.SAVE_SLOTS
    g.save_slots_dirty = True
    try:
        g.renderer._draw_save_slots()
        chk("存档列表页可渲染", True)
    except Exception as e:
        chk("存档列表页可渲染", False, repr(e))
    chk("每行 3 个按钮（进入/导出/删除）",
        all(len(row) == 3 for row in g.save_row_btns), str([len(r) for r in g.save_row_btns]))
    chk("行标题优先用存档名", (getattr(g, "save_rows_meta", []) or [{}])[0].get("name"),
        str(getattr(g, "save_rows_meta", None)))

    # 保存面板渲染
    g.state = GameState.PAUSED
    g.open_save_dialog()
    try:
        g.renderer._draw_pause()
        chk("保存面板可渲染", True)
        chk("输入框矩形已记录", getattr(g, "save_dialog_rect", None) is not None)
    except Exception as e:
        chk("保存面板可渲染", False, repr(e))
    g.close_save_dialog()
    chk("面板可关闭", not g.save_dialog_active)

# ---------------------------------------------------------------- 3. 载具乘坐
sec("3. 载具乘坐 / 取消")
if g is not None:
    chk("键位表有 board", "board" in json.dumps(__import__("keybind").ACTIONS, ensure_ascii=False))
    _kb = {a[0] for a in __import__("keybind").ACTIONS}
    chk("键位表有 cancel", "cancel" in _kb)
    chk("键位表不再有 block（格挡已删）", "block" not in _kb, str(_kb))
    g.multiplayer_mode = "same_screen"
    g.coop_player_count = 2
    g.human_player_count = 2
    g.config.control_mode = ControlMode.TOUCH
    g.config.pvp_enabled = False
    g.start_game()
    try:
        chk("P1 有乘坐按钮", g.control_of_slot(1, "board") is not None)
        chk("P1 有取消按钮", g.control_of_slot(1, "cancel") is not None)
        chk("P2 有乘坐按钮", g.control_of_slot(2, "board") is not None)
    except Exception as e:
        chk("槽位控件可取", False, repr(e))
    # 真实乘坐链路（旧版读 self.pvp_enabled 抛异常 → 永远坐不上）
    class _FakeVeh(object):
        def __init__(self, x, y):
            self.x, self.y = x, y
            self.alive = True
            self.owner = None
            self.owner_team = 0
            self.max_passengers = 3
            self.passengers = []

        def add_passenger(self, p):
            self.passengers.append(p)
            p.riding_vehicle = self
            return True

    _p1 = g.player_of_slot(1)
    _veh = _FakeVeh(_p1.x + 40, _p1.y)
    g.player_of_slot(2).vehicle = _veh
    chk("能发现附近同阵营载具", g._board_candidate_for(_p1) is _veh)
    chk("合作模式可上车", bool(g._try_board(_p1)))
    chk("上车后记录乘客", _veh.passengers and _veh.passengers[0] is _p1)
    _p1.riding_vehicle = None
    g.player_of_slot(2).vehicle = None
    chk("附近无车返回 None", g._board_candidate_for(_p1) is None)

    _c = g.controls_of_slot(2)
    chk("P2 控件里没有格挡摇杆", "block" not in _c, str(list(_c.keys())))
    _c["skill_caster"].pressed = True
    _c["skill_caster"].is_aiming = True
    g._cancel_aim_for(g.player_of_slot(2))
    chk("取消按钮清空预瞄", not _c["skill_caster"].is_aiming)

# ---------------------------------------------------------------- 4. 同屏 4 人
sec("4. 同屏 1-4 人")
if g is not None:
    g.multiplayer_mode = "same_screen"
    g.coop_player_count = 4
    g.human_player_count = 4
    g.config.control_mode = ControlMode.TOUCH
    g.config.pvp_enabled = False
    g.start_game()
    chk("人类玩家数 = 4", g.local_human_count() == 4, str(g.local_human_count()))
    chk("四个玩家实体都在", all(g.player_of_slot(i) is not None for i in (1, 2, 3, 4)))
    chk("四台摄像机都在", all(g.camera_of_slot(i) is not None for i in (1, 2, 3, 4)))
    _rects = [g.player_view_rect(i) for i in (1, 2, 3, 4)]
    chk("2×2 四象限视口", len(set(_rects)) == 4 and all(r[2] > 0 and r[3] > 0 for r in _rects),
        str(_rects))
    _camsz = {(round(g.camera_of_slot(i).width), round(g.camera_of_slot(i).height))
              for i in (1, 2, 3, 4)}
    chk("四台摄像机视口一致", len(_camsz) == 1, str(_camsz))
    chk("四个槽位都选好了技能",
        all(g.slot_selected_skill(i) is not None for i in (1, 2, 3, 4)),
        str([g.slot_selected_skill(i) for i in (1, 2, 3, 4)]))
    _s = float(g.scale or 1.0)
    _r4 = g.player_view_rect(4)
    chk("P4 触控区在右下",
        g.touch_in_slot(4, ((_r4[0] + _r4[2] / 2) * _s, (_r4[1] + _r4[3] / 2) * _s)))
    chk("P4 触控区不含左上", not g.touch_in_slot(4, (10, 10)))
    try:
        for _f in range(60):
            g.update(1 / 60.0)
            g.draw()
        chk("4 人局 60 帧 update+draw", True)
    except Exception as e:
        chk("4 人局 60 帧 update+draw", False, repr(e))
    _vp = __import__("renderer_pkg.draw_multiplayer", fromlist=["build_split_viewports"]) \
        .build_split_viewports(g)
    chk("视口构建出 4 个", len(_vp) == 4, str(len(_vp)))
    if not g.is_android:
        # 无头/小屏环境里 native 可能就不到 1280，此时只要求"顶到 native 上限"
        _nw = int(getattr(g, "native_width", 0) or 0)
        _nh = int(getattr(g, "native_height", 0) or 0)
        _want_w = min(1280, _nw) if _nw else 1280
        _want_h = min(720, _nh) if _nh else 720
        _got = g.screen.get_size()
        chk("4 人时窗口顶到可用上限", _got[0] >= _want_w and _got[1] >= _want_h,
            "got=%s want>=%sx%s" % (_got, _want_w, _want_h))

# 3 人（右下空位）
if g is not None:
    g.coop_player_count = 3
    g.human_player_count = 3
    g.start_game()
    chk("3 人：人类数 3", g.local_human_count() == 3)
    chk("3 人：P4 不存在", g.player_of_slot(4) is None)
    _vp3 = __import__("renderer_pkg.draw_multiplayer", fromlist=["build_split_viewports"]) \
        .build_split_viewports(g)
    chk("3 人：视口 3 个", len(_vp3) == 3, str(len(_vp3)))
    try:
        for _f in range(20):
            g.update(1 / 60.0)
            g.draw()
        chk("3 人局可渲染", True)
    except Exception as e:
        chk("3 人局可渲染", False, repr(e))

# 分阵营 1/1/1/1 与 2/2
if g is not None:
    g.coop_player_count = 4
    g.human_player_count = 4
    g.config.pvp_enabled = True
    g.config.pvp_teams = 4
    g.start_game()
    _teams = [getattr(g.player_of_slot(i), "team_id", None) for i in (1, 2, 3, 4)]
    chk("PvP 四人四阵营", len(set(_teams)) == 4, str(_teams))
    g.config.pvp_teams = 2
    g.start_game()
    _teams2 = [getattr(g.player_of_slot(i), "team_id", None) for i in (1, 2, 3, 4)]
    chk("PvP 2v2 两阵营", sorted(set(_teams2)) == [0, 1], str(_teams2))
    try:
        for _f in range(20):
            g.update(1 / 60.0)
            g.draw()
        chk("PvP 4 人局可渲染", True)
    except Exception as e:
        chk("PvP 4 人局可渲染", False, repr(e))

# 回落到单人不应残留 4 人状态
if g is not None:
    g.config.pvp_enabled = False
    g.multiplayer_mode = "single"
    g.coop_player_count = 1
    g.human_player_count = 1
    g.start_game()
    chk("回单人：人类数 1", g.local_human_count() == 1)
    chk("回单人：P2 不在", g.player_of_slot(2) is None)

print("\n== 5. 收尾 ==")
print("\n================ 结果 ================")
print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项：")
    for _f in FAILS:
        print("  - %s" % _f)
print("=====================================")
sys.exit(0 if FAIL == 0 else 1)

# -*- coding: utf-8 -*-
"""v2.22.4 冒烟测试

覆盖本轮五项修复：
  1. 近战僵尸对 P3/P4 无效（能锁定、打不到）
  2. P1-P4 无法任意分阵营（阵营数被死锁成 2）
  3. PvP 2v2 中 P3/P4 救不了 P1/P2（无援军即秒死，不进倒地态）
  4. 载具贴图黑底（着色后 alpha 被冲成 255）
  5. 载具碰撞箱与贴图不符（贴图 300px，碰撞箱只有 ~52px）

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2224.py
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

_tmp = tempfile.mkdtemp(prefix="zs2224_")
os.environ["ZOMBIE_SAVE_EXPORT_DIR"] = os.path.join(_tmp, "exp")

from config import GameMode, ControlMode  # noqa: E402
from zombie_pkg import save_slots as ss  # noqa: E402

if g is not None:
    g.save_store = ss.SaveStore(os.path.join(_tmp, "slots"))

# ---------------------------------------------------------------- 1. 近战打到全部玩家
sec("1. 近战僵尸对 P3/P4 生效")
if g is not None:
    g.multiplayer_mode = "same_screen"
    g.config.pvp_enabled = False
    g.config.control_mode = ControlMode.TOUCH
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": True}
    g.config.same_screen_players = 4
    g.coop_player_count = 4
    g.human_player_count = 4
    g.config.game_mode = GameMode.ENDLESS
    g.start_game()

    chk("四位玩家都在", all(g.player_of_slot(i) is not None for i in (1, 2, 3, 4)))
    chk("存在对所有槽位结算的入口", hasattr(g, "_enemy_hit_all_players"))

    from entities_pkg.enemy import Enemy
    p4 = g.player_of_slot(4)
    p1 = g.player_of_slot(1)
    # 把 P1 挪远，确认不是靠"全体 AOE"误伤
    p1.x, p1.y = p4.x + 900, p4.y + 900
    for _i in (2, 3):
        _p = g.player_of_slot(_i)
        _p.x, _p.y = p4.x + 700, p4.y + 700

    e = Enemy(p4.x - 6, p4.y, "walker", 1, difficulty="normal")
    e.melee_attack_reach = 10.0
    e.begin_melee_windup(id(p4), 0.0, 40.0)   # 面向 +X，P4 在正右
    e.melee_state = "impact"
    e.melee_hit_consumed = False
    _hp4 = p4.hp
    try:
        g._enemy_hit_all_players(e)
        chk("impact 结算跑通", True)
    except Exception as _ex:
        chk("impact 结算跑通", False, repr(_ex))
    chk("P4 吃到了近战伤害", p4.hp < _hp4, "hp %s -> %s" % (_hp4, p4.hp))
    chk("远端的 P1 没被同一击命中", p1.hp == p1.max_hp, str(p1.hp))

    # P3 也给一击
    p3 = g.player_of_slot(3)
    p3.x, p3.y = p4.x, p4.y + 400
    p1.x, p1.y = p3.x + 900, p3.y + 900
    _p2, _p4 = g.player_of_slot(2), g.player_of_slot(4)
    _p2.x, _p2.y = p3.x + 800, p3.y + 800
    _p4.x, _p4.y = p3.x + 800, p3.y - 800
    e2 = Enemy(p3.x - 6, p3.y, "walker", 1, difficulty="normal")
    e2.melee_attack_reach = 10.0
    e2.begin_melee_windup(id(p3), 0.0, 40.0)
    e2.melee_state = "impact"
    e2.melee_hit_consumed = False
    _hp3 = p3.hp
    g._enemy_hit_all_players(e2)
    chk("P3 吃到了近战伤害", p3.hp < _hp3, "hp %s -> %s" % (_hp3, p3.hp))

    # 目标池也要含 P3/P4（远程索敌/射击用）
    _ids = {t.get("id") for t in g._get_all_player_targets()}
    chk("目标池含 P3/P4", {"player3", "player4"} <= _ids, str(_ids))

# ---------------------------------------------------------------- 2. 任意分阵营
sec("2. P1-P4 任意分阵营（最多 4 阵营）")
if g is not None:
    g.multiplayer_mode = "same_screen"
    g.config.control_mode = ControlMode.TOUCH
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": True}
    g.config.same_screen_players = 4
    g.coop_player_count = 4
    g.human_player_count = 4
    g.config.pvp_enabled = True
    g.config.pvp_teams = 4
    g.room_player_cfgs = {
        1: {"name": "A", "team": 1},
        2: {"name": "B", "team": 2},
        3: {"name": "C", "team": 3},
        4: {"name": "D", "team": 4},
    }
    g.start_game()
    _teams = [int(getattr(g.player_of_slot(i), "team_id", -1)) for i in (1, 2, 3, 4)]
    chk("四阵营 1/1/1/1 正确落位", _teams == [0, 1, 2, 3], str(_teams))

    g.room_player_cfgs = {
        1: {"name": "A", "team": 1},
        2: {"name": "B", "team": 1},
        3: {"name": "C", "team": 2},
        4: {"name": "D", "team": 2},
    }
    g.config.pvp_teams = 2
    g.start_game()
    _teams = [int(getattr(g.player_of_slot(i), "team_id", -1)) for i in (1, 2, 3, 4)]
    chk("2v2 分阵营正确", _teams == [0, 0, 1, 1], str(_teams))

    g.room_player_cfgs = {
        1: {"name": "A", "team": 1},
        2: {"name": "B", "team": 1},
        3: {"name": "C", "team": 1},
        4: {"name": "D", "team": 2},
    }
    g.config.pvp_teams = 3
    g.start_game()
    _teams = [int(getattr(g.player_of_slot(i), "team_id", -1)) for i in (1, 2, 3, 4)]
    chk("1/1/1 对 1（3 阵营）正确", _teams == [0, 0, 0, 1], str(_teams))

    # 房间页写阵营数不再被硬写回 2
    _ui = __import__("renderer_pkg.draw_ui", fromlist=["UiMixin"])
    _cls = getattr(_ui, "UiMixin")
    chk("有阵营数设置入口", hasattr(_cls, "_set_pvp_teams"))
    g.config.pvp_teams = 2
    _inst = _cls.__new__(_cls)
    _cls._set_pvp_teams(_inst, g, 4)
    chk("阵营数可设为 4", int(g.config.pvp_teams) == 4, str(g.config.pvp_teams))
    _cls._set_pvp_teams(_inst, g, 9)
    chk("阵营数上限夹到 4", int(g.config.pvp_teams) == 4, str(g.config.pvp_teams))

# ---------------------------------------------------------------- 3. PvP 救援
sec("3. PvP 2v2 中 P3/P4 能救 P1/P2")
if g is not None:
    g.config.pvp_enabled = True
    g.config.pvp_teams = 2
    g.room_player_cfgs = {
        1: {"name": "A", "team": 1},
        2: {"name": "B", "team": 1},
        3: {"name": "C", "team": 1},
        4: {"name": "D", "team": 2},
    }
    g.start_game()
    p1 = g.player_of_slot(1)
    p3 = g.player_of_slot(3)
    # 清掉援军，确保走的是"队友在身边"这条路
    try:
        g.support_units = []
    except Exception:
        pass
    p1.hp = 0
    p1.downed = False
    p1.permanently_dead = False
    p3.x, p3.y = p1.x + 40, p1.y
    try:
        g._update_rescue(1 / 60.0)
        chk("PvP 救援流程跑通", True)
    except Exception as _ex:
        chk("PvP 救援流程跑通", False, repr(_ex))
    chk("队友在侧 → 先倒地而不是直接阵亡",
        bool(getattr(p1, "downed", False)) and not bool(getattr(p1, "permanently_dead", False)),
        "downed=%s dead=%s" % (getattr(p1, "downed", None), getattr(p1, "permanently_dead", None)))

    # 队友贴住 2.5s 的救援进度 → 救起来
    _ok = False
    for _f in range(200):
        p3.x, p3.y = p1.x + 40, p1.y
        g._update_rescue(1 / 60.0)
        if getattr(p1, "alive", False) and not getattr(p1, "downed", False):
            _ok = True
            break
    chk("P3 贴身能救起 P1", _ok, "hp=%s downed=%s" % (p1.hp, getattr(p1, "downed", None)))
    chk("救起后血量恢复到一半左右", p1.hp >= int(p1.max_hp * 0.3), str(p1.hp))

    # 同阵营真的没人了 → 仍然要能判死（不能变成永远躺地）
    for _i in (2, 3):
        _p = g.player_of_slot(_i)
        _p.alive = False
        _p.downed = False
        _p.permanently_dead = True
    p1.hp = 0
    p1.downed = False
    p1.permanently_dead = False
    p1.alive = True
    g._update_rescue(1 / 60.0)
    chk("无队友可救时仍然直接判死",
        bool(getattr(p1, "permanently_dead", False)), str(getattr(p1, "permanently_dead", None)))

# ---------------------------------------------------------------- 4. 载具贴图 alpha
sec("4. 载具贴图黑底（alpha 保留）")
try:
    from entities_pkg import vehicles as _vh
    _vh.load_vehicle_images()
    _img = _vh._VEHICLE_IMAGES.get("truck")
    chk("卡车贴图已加载", _img is not None)
    if _img is not None:
        _t = _vh._tint_vehicle_image(_img, (240, 210, 90), "truck")
        _corner = _t.get_at((0, 0))
        chk("着色后四角仍是透明（无黑底）", _corner.a == 0, str(_corner))
        _mid = _t.get_at((_t.get_width() // 2, _t.get_height() // 2))
        chk("车身本身仍不透明", _mid.a > 200, str(_mid))
        _tank = _vh._VEHICLE_IMAGES.get("tank")
        if _tank is not None:
            _t2 = _vh._tint_vehicle_image(_tank, (240, 210, 90), "tank")
            chk("不同车型不再共用缓存", _t2.get_size() != _t.get_size(),
                "%s vs %s" % (_t2.get_size(), _t.get_size()))
except Exception as _ex:
    chk("载具贴图检查", False, repr(_ex))

# ---------------------------------------------------------------- 5. 碰撞箱贴合贴图
sec("5. 载具碰撞箱与贴图相符")
try:
    _V = _vh.Vehicle
    for _vt in ("truck", "tank", "heli"):
        _v = _V(_vt, 200, 200)
        _len, _wid = _v.visual_dims()
        _img = _vh._VEHICLE_IMAGES.get(_vt)
        if _img is not None:
            _asp = float(_img.get_height()) / float(_img.get_width())
            chk("%s 世界尺寸按贴图长宽比" % _vt,
                abs(_wid / _len - _asp) < 0.05, "%.2f vs %.2f" % (_wid / _len, _asp))
        chk("%s 前沿可命中、图外不命中" % _vt,
            _v.hull_overlap(200 + _len / 2 - 2, 200, 0)
            and not _v.hull_overlap(200 + _len / 2 + 12, 200, 0),
            "len=%.1f" % _len)
        _voc = max(_c for _c, _r in _v.collision_hull_rel) + _v.collision_hull_rel[-1][1]
        chk("%s 碰撞箱不超出贴图长度" % _vt, _voc <= _len / 2 + 2.0, "%.1f vs %.1f" % (_voc, _len / 2))
except Exception as _ex:
    chk("碰撞箱检查", False, repr(_ex))

# ---------------------------------------------------------------- 6. 窗口布局
sec("6. 同屏窗口布局（拖动/预设/旋转）")
if g is not None:
    g.multiplayer_mode = "same_screen"
    g.config.control_mode = ControlMode.TOUCH
    g.config.pvp_enabled = False
    g.config.slot_enabled = {"1": True, "2": True, "3": True, "4": True}
    g.config.same_screen_players = 4
    g.coop_player_count = 4
    g.human_player_count = 4
    g.config.view_layout = "auto"
    g.config.view_slots = {}
    g.config.view_rot = {}
    g.start_game()

    chk("有布局预设入口", hasattr(g, "view_slot_norm_rects") and hasattr(g, "view_rotation_of"))

    def _norm(key):
        g.config.view_layout = key
        return g.view_slot_norm_rects(4)

    _auto = _norm("auto")
    chk("auto = 2×2", [tuple(_auto[i]) for i in (1, 2, 3, 4)] ==
        [(0, 0, .5, .5), (.5, 0, .5, .5), (0, .5, .5, .5), (.5, .5, .5, .5)], str(_auto))

    _row = _norm("row")
    chk("并排：4 条等高横排",
        all(abs(_row[i][2] - 0.25) < 1e-6 and abs(_row[i][1]) < 1e-6 for i in (1, 2, 3, 4)),
        str(_row))
    chk("并排：x 依次 0/0.25/0.5/0.75",
        [round(_row[i][0], 3) for i in (1, 2, 3, 4)] == [0.0, 0.25, 0.5, 0.75], str(_row))

    _t3 = _norm("top3")
    chk("上三下一：下排居中",
        abs(_t3[4][0] - 1 / 3) < 1e-6 and abs(_t3[4][1] - 0.5) < 1e-6, str(_t3))
    chk("上三下一：上排三个各 1/3",
        all(abs(_t3[i][2] - 1 / 3) < 1e-6 and abs(_t3[i][3] - 0.5) < 1e-6 for i in (1, 2, 3)),
        str(_t3))

    _col = _norm("col")
    chk("竖排：4 条等高竖排",
        all(abs(_col[i][3] - 0.25) < 1e-6 and abs(_col[i][0]) < 1e-6 for i in (1, 2, 3, 4)),
        str(_col))

    # 预设真的作用到视口矩形（HUD/触控全靠它）
    g.config.view_layout = "row"
    g.sync_local_viewports()
    _r1, _r4 = g.player_view_rect(1), g.player_view_rect(4)
    chk("并排布局：P1 在左、P4 在右", _r1[0] == 0 and _r4[0] > _r1[0], "%s %s" % (_r1, _r4))
    chk("并排布局：都在同一行", _r1[1] == _r4[1], "%s %s" % (_r1, _r4))
    chk("并排布局：每人视口变窄", _r1[2] < g.scaled_width // 3, str(_r1[2]))

    # 自定义（拖出来的坐标）
    g.config.view_layout = "custom"
    g.config.view_slots = {"1": [0.0, 0.0, 0.6, 0.5], "2": [0.6, 0.0, 0.4, 0.5],
                           "3": [0.0, 0.5, 0.6, 0.5], "4": [0.6, 0.5, 0.4, 0.5]}
    g.sync_local_viewports()
    _c2 = g.player_view_rect(2)
    chk("自定义布局生效（P2 占右 40%）",
        abs(_c2[0] + _c2[2] - g.scaled_width) <= 1, "%s vs %s" % (_c2, g.scaled_width))
    chk("自定义布局 P1 更宽", g.player_view_rect(1)[2] > g.player_view_rect(2)[2])

    # 越界自定义坐标要被夹回屏幕内
    g.config.view_slots = {"1": [0.9, 0.9, 0.6, 0.6]}
    _n1 = g.view_slot_norm_rects(4)[1]
    chk("越界坐标被夹回", _n1[0] + _n1[2] <= 1.0001 and _n1[1] + _n1[3] <= 1.0001, str(_n1))

    # 旋转
    g.config.view_layout = "auto"
    g.config.view_rot = {"2": 180}
    chk("P2 视口 180°", g.view_rotation_of(2) == 180, str(g.view_rotation_of(2)))
    chk("P1 默认不转", g.view_rotation_of(1) == 0)
    try:
        for _f in range(45):
            g.update(1 / 60.0)
            g.draw()
        chk("P2 翻转布局 45 帧 update+draw", True)
    except Exception as _ex:
        chk("P2 翻转布局 45 帧 update+draw", False, repr(_ex))

    # 编辑器页面能画
    try:
        g.layout_editor_open = True
        g.layout_edit_slots = {k: list(v) for k, v in g.view_slot_norm_rects(4).items()}
        g.touch_events = []
        g.draw()
        chk("布局编辑器可渲染", True)
    except Exception as _ex:
        chk("布局编辑器可渲染", False, repr(_ex))
    g.layout_editor_open = False
    g.config.view_rot = {}
    g.config.view_layout = "auto"

# ---------------------------------------------------------------- 收尾
sec("收尾")
if g is not None:
    try:
        g.multiplayer_mode = "single"
        g.coop_player_count = 1
        g.human_player_count = 1
        g.config.pvp_enabled = False
        g.start_game()
        for _f in range(20):
            g.update(1 / 60.0)
            g.draw()
        chk("回单人 20 帧正常", True)
    except Exception as _ex:
        chk("回单人 20 帧正常", False, repr(_ex))

print("\n================ 结果 ================")
print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项：")
    for _n in FAILS:
        print("  - %s" % _n)
print("=====================================")
sys.exit(1 if FAIL else 0)

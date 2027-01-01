# -*- coding: utf-8 -*-
"""v2.22.12 冒烟测试（顺序脚本，非 pytest，默认不实例化完整 Game，秒级）

覆盖本轮修复：
  1. 分屏崩溃 ValueError: subsurface rectangle outside surface area
     （渲染根表面恢复 + 视口矩形钳制 + try/finally）。
  2. 核弹基础伤害固定 66666；所有爆炸物的伤害冲击波都与爆炸基础伤害 1:1
     （默认 ratio=1.0、不封 700）；普通爆炸的直接伤害数值不变。
  3. 伪神/使徒血量保持几万量级且每位数字都是 6（伪神 46000→66666；使徒实战
     几万，统一 66666）。
  4. HUD 改为「每人全屏 1280x720 归一化布局」，与 2/3/4 人拓扑解耦：
     - 在 2 人拓扑里编辑/保存 P3、P4 不再被静默丢弃（"保存后回来重置"根因）；
     - 同一套归一化布局在 2 人半屏 / 4 人象限映射到不同坐标，无需重存；
     - 已保存布局覆盖默认（HUD 最高权威）；重置清键。
  5. config 迁移到 hud_layout_version=4：清空拓扑混用的旧 slot_hud_layouts，
     保留 2 人 mp_p1/p2 旧键作兜底，文件落盘 version=4。

跑法（无头）：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ZOMBIE_SKIP_UPDATE_CHECK=1 \
        python3 tests/smoke_v22212.py
"""
import os
import sys
import json
import math
import tempfile
from types import SimpleNamespace

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(_here)
sys.path.insert(0, _root)
os.chdir(_root)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ZOMBIE_SKIP_UPDATE_CHECK", "1")

import pygame  # noqa: E402
pygame.init()
pygame.display.set_mode((1280, 720))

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


from zombie_pkg.mix_effects import EffectsMixin  # noqa: E402
from zombie_pkg.mix_local4 import LocalFourMixin  # noqa: E402
from zombie_pkg.mix_hud import HudMixin  # noqa: E402
from zombie_pkg import game_core as gc  # noqa: E402
from zombie_pkg import data_io as dio  # noqa: E402


# ============================================================ 1 崩溃防护
sec("1. 分屏 subsurface 越界连锁崩溃防护（源码守卫）")
_src_mp = open(os.path.join(_root, "renderer_pkg", "draw_multiplayer.py"),
               encoding="utf-8").read()
chk("沿 get_parent() 回到根显示表面", "get_parent()" in _src_mp)
chk("每个视口矩形按 root 钳制（w/h 截断、负偏移修正）",
    "root_rect.width - r.x" in _src_mp and "root_rect.height - r.y" in _src_mp)
chk("subsurface 使用钳制后的 r", "root.subsurface(r)" in _src_mp)
chk("每个视口 try/finally 还原 renderer.screen=root",
    _src_mp.count("renderer.screen = root") >= 3)
chk("外层 try/finally 兜底还原", "finally:\n        renderer.screen = root" in _src_mp)

# 真实 pygame 行为：越界矩形确实会抛，钳制后不抛（佐证修复必要且正确）
_root_surf = pygame.Surface((1280, 720))
try:
    _root_surf.subsurface(pygame.Rect(640, 0, 640, 720))
    _ok_normal = True
except ValueError:
    _ok_normal = False
chk("正常半屏子表面可创建", _ok_normal)
try:
    _root_surf.subsurface(pygame.Rect(640, 0, 800, 720))
    _ok_bad = False
except ValueError:
    _ok_bad = True
chk("越界子表面会抛 ValueError（旧崩溃现场）", _ok_bad)
_r = pygame.Rect(640, 0, 800, 720)
_r.w = min(_r.w, _root_surf.get_width() - _r.x)
_r.h = min(_r.h, _root_surf.get_height() - _r.y)
try:
    _root_surf.subsurface(_r)
    _ok_clamp = True
except ValueError:
    _ok_clamp = False
chk("钳制到 640x720 后可创建", _ok_clamp and _r.w == 640 and _r.h == 720,
    (_r.w, _r.h))


# ============================================================ 2 核弹伤害 + 冲击波
sec("2. 核弹 66666 伤害；所有爆炸冲击波与爆炸 1:1；普通直接伤害不变")


class _Any:
    def __getattr__(self, name):
        def _f(*a, **k):
            return None
        return _f


class _FakeEnemy:
    def __init__(self, x=0.0, y=0.0):
        self.x, self.y = float(x), float(y)
        self.alive = True
        self.size = 16
        self.taken = []

    def take_damage(self, d, *a, **k):
        self.taken.append(float(d))

    def knockdown(self, *a, **k):
        pass

    def apply_buff(self, *a, **k):
        pass


class NukeHarness(EffectsMixin):
    def __init__(self):
        self.enemies = []
        self.blast_fx = []
        self.damage_numbers = []
        self.shockwaves = []
        self._shock_recent = {}
        self.radiation_zones = []
        self.floating_texts = []
        self.particles = _Any()
        self.camera = _Any()
        self.assets = _Any()
        self.world = SimpleNamespace(LIMITED_SIZE=14000)
        self.play_time = 0.0
        self.player = SimpleNamespace(
            skill_tree=SimpleNamespace(get_skill=lambda *a, **k: None))
        self.config = SimpleNamespace(pvp_enabled=False)

    def _net_is_client(self):
        return False

    def _alive_players(self):
        return []

    def _spawn_nuke_mushroom(self, x, y):
        pass

    def apply_area_damage(self, *a, **k):
        pass

    def _on_enemy_death(self, e):
        pass


# 2a 伤害数学：v2.22.11 起所有爆炸冲击波默认与爆炸基础伤害 1:1、不封顶
_h = NukeHarness()
chk("默认冲击波对 66666 全额结算（不再 22%/封 700）",
    abs(_h._shockwave_damage_for(66666) - 66666.0) < 1e-6,
    _h._shockwave_damage_for(66666))
chk("默认冲击波对 400 全额=400（不再折算 88）",
    abs(_h._shockwave_damage_for(400) - 400.0) < 1e-6)
chk("默认下限为 0（小伤害不被 16 抬高）",
    abs(_h._shockwave_damage_for(10.0) - 10.0) < 1e-6)
chk("仍可显式传 ratio=0.22 + 封顶（参数化能力保留）",
    abs(_h._shockwave_damage_for(1000, ratio=0.22, dmg_min=16.0,
                                 dmg_max=700.0) - 220.0) < 1e-6)
# 地雷/炮击/通用 AoE 走默认参数：base=600 的爆炸，波伤害也是 600
_w600 = _h._spawn_damage_shockwave(0, 0, 200, 600)
chk("普通爆炸（地雷/炮击/AoE）波伤害=基础 600",
    _w600 is not None and abs(_w600["damage"] - 600.0) < 1e-6,
    _w600 and _w600["damage"])

# 2b 真实爆炸结算：核弹中心敌人吃 66666，并生成 100% 伤害波
_hn = NukeHarness()
_e = _FakeEnemy(0, 0)
_hn.enemies = [_e]
_hn._explode_airstrike(0, 0, effects=["nuke"], is_nuke=True, owner=_hn.player)
chk("核弹中心敌人受到 66666（中心衰减=1.0）",
    bool(_e.taken) and abs(_e.taken[0] - 66666.0) < 1e-6, _e.taken)
chk("核弹生成 1 道伤害冲击波", len(_hn.shockwaves) == 1, len(_hn.shockwaves))
if _hn.shockwaves:
    _w = _hn.shockwaves[0]
    chk("核弹冲击波伤害=66666（与爆炸基本一致）",
        abs(_w["damage"] - 66666.0) < 1e-6, _w["damage"])
    chk("核弹波半径封顶 5250（全图直径 75%）",
        abs(_w["max_r"] - 5250.0) < 1e-6, _w["max_r"])
    chk("核弹波速 3400", abs(_w["speed"] - 3400.0) < 1e-6, _w["speed"])

# 2c 普通爆炸：伤害仍是技能兜底 400，且不额外挂核弹伤害波
_hb = NukeHarness()
_eb = _FakeEnemy(0, 0)
_hb.enemies = [_eb]
_hb._explode_airstrike(0, 0, effects=["basic"], is_nuke=False, owner=_hb.player)
chk("普通爆炸中心伤害=400（未被改成 66666）",
    bool(_eb.taken) and abs(_eb.taken[0] - 400.0) < 1e-6, _eb.taken)
chk("普通空袭不挂 100% 核弹伤害波", len(_hb.shockwaves) == 0, len(_hb.shockwaves))

# 2d 源码锚点：核弹分支固定伤害 + 挂波参数
_src_fx = open(os.path.join(_root, "zombie_pkg", "mix_effects.py"),
               encoding="utf-8").read()
chk("源码：has_nuke 时 base_damage=66666", "base_damage = 66666" in _src_fx)
chk("源码：冲击波默认 ratio=1.0 且不封 700（所有爆炸物一致）",
    "SHOCKWAVE_DMG_RATIO = 1.0" in _src_fx
    and "SHOCKWAVE_DMG_MAX = 10 ** 9" in _src_fx
    and "SHOCKWAVE_DMG_MIN = 0.0" in _src_fx)


# ============================================================ 3 伪神/使徒血量
sec("3. 伪神 66666、使徒 6666（每位数字都是 6，使徒低一档）")
_src_en = open(os.path.join(_root, "entities_pkg", "enemy.py"), encoding="utf-8").read()
chk("敌人表 BOSS_FALSEGOD hp=66666（46000 每位换 6）",
    'EnemyType.BOSS_FALSEGOD: {\n                "hp": 66666,' in _src_en)
chk("敌人表 APOSTLE_FALSEGOD hp=6666（使徒低一档四位 6）",
    'EnemyType.APOSTLE_FALSEGOD: {\n                "hp": 6666,' in _src_en)
chk("敌人表使徒不再是 66666",
    'EnemyType.APOSTLE_FALSEGOD: {\n                "hp": 66666,' not in _src_en)
_src_fg = open(os.path.join(_root, "zombie_pkg", "mix_falsegod.py"),
               encoding="utf-8").read()
chk("生成伪神时强制 max_hp/hp=66666（防难度放大）",
    "_FG_GOD_HP = 66666" in _src_fg and "god.max_hp = _FG_GOD_HP" in _src_fg
    and "god.hp = _FG_GOD_HP" in _src_fg)
chk("每个使徒生成后强制 max_hp/hp=6666",
    "_FG_AP_HP = 6666" in _src_fg and "_FG_AP_HP = 66666" not in _src_fg
    and "a.max_hp = _FG_AP_HP" in _src_fg
    and "a.hp = _FG_AP_HP" in _src_fg)
chk("不再使用个位数 6 的血量覆盖", "_FG_HP = 6" not in _src_fg)


# ============================================================ 4 HUD 归一化布局
sec("4. HUD 每人全屏归一化，拓扑解耦 + 保存不丢键 + 最高权威")


class _Ctrl:
    def __init__(self, x=100, y=100, ss=1.0, alpha=255, r=40):
        self.base_x = float(x)
        self.base_y = float(y)
        self.size_scale = float(ss)
        self.alpha = int(alpha)
        self.base_radius = r


class _Cfg:
    def __init__(self):
        self.slot_hud_layouts = {}
        self.mp_p1_layout = {}
        self.p2_hud_layout = {}
        self.hud_layout = {}
        self.hud_layout_version = 4
        self.save_count = 0

    def save(self):
        self.save_count += 1


class HudHarness(LocalFourMixin, HudMixin):
    def __init__(self, n=2):
        self.config = _Cfg()
        self.multiplayer_mode = "same_screen"
        self.hud_edit_active = False
        self.hud_edit_topology = 0
        self.scaled_width = 1280
        self.scaled_height = 720
        self._n = n
        # P1 控件（属性 + touch_buttons）
        self.joystick = _Ctrl(120, 600, 1.0, r=70)
        self.aim_button = _Ctrl(660, 470, 1.0, r=68)
        self.touch_buttons = {
            "shoot": _Ctrl(780, 575, 1.0, r=52),
            "pause": _Ctrl(60, 55, 1.0, r=38),
            "sprint": _Ctrl(210, 590, 1.0, r=40),
        }
        self.skill_selector = _Ctrl(1060, 400, 1.0, r=42)
        self.skill_caster = _Ctrl(1150, 575, 1.0, r=52)
        self.throwable_switch_btn = _Ctrl(910, 400, 1.0, r=42)
        self.throwable_caster = _Ctrl(970, 575, 1.0, r=48)
        self.board_btn = _Ctrl(300, 500, 1.0, r=44)
        self.cancel_btn = _Ctrl(360, 500, 1.0, r=40)
        # P2-P4 控件字典
        for _i in (2, 3, 4):
            setattr(self, "p%d_controls" % _i,
                    {_k: _Ctrl(100, 100) for _k in LocalFourMixin.CANON_HUD_KEYS})
        self.rebuilt = 0

    def enabled_slots(self):
        return ["1", "2", "3", "4"][:self._n]

    def _setup_multiplayer_controls(self):
        self.rebuilt += 1


# 4a 关键回归：2 人拓扑下在编辑器保存 P3/P4，键不得被静默丢弃
h = HudHarness(n=2)
h.hud_edit_active = True
h.hud_edit_topology = 2  # 当前拓扑档位=2（旧代码据此只写 mp/p2，P3/P4 被丢）
h.p3_controls["joystick"].base_x = 640
h.p3_controls["joystick"].base_y = 360
h.p3_controls["joystick"].size_scale = 1.0
h._save_hud_layout("P3")
chk("2 人拓扑保存 P3 → slot_hud_layouts['3'] 存在（旧 bug 会丢）",
    "3" in h.config.slot_hud_layouts, list(h.config.slot_hud_layouts.keys()))
_st3 = h.config.slot_hud_layouts.get("3", {}).get("joystick")
chk("P3 摇杆归一化 nx≈0.5 / ny≈0.5",
    _st3 is not None and abs(_st3[0] - 0.5) < 1e-3 and abs(_st3[1] - 0.5) < 1e-3,
    _st3)
chk("P3 保存触发落盘", h.config.save_count >= 1)

h._save_hud_layout("P4")
chk("2 人拓扑保存 P4 → slot_hud_layouts['4'] 存在",
    "4" in h.config.slot_hud_layouts)

# 4b 同一套归一化布局，运行时映射进 2 人半屏 / 4 人象限（无需重存）
h2 = HudHarness(n=2)
h2.config.slot_hud_layouts["1"] = {
    "joystick": [0.5, 0.5, 1.0, 255],
}
h2._n = 2
h2.apply_slot_canonical_layout(1)
_j = h2.joystick
chk("2 人左半屏：nx=.5,ny=.5 → 逻辑(320,360)",
    abs(_j.base_x - 320) < 1.5 and abs(_j.base_y - 360) < 1.5,
    (_j.base_x, _j.base_y))
chk("2 人半屏 fit=0.5 × 触控放大1.22 → 尺寸=0.61",
    abs(_j.size_scale - 0.61) < 1e-6, _j.size_scale)
chk("归一化应用后摇杆半径基准统一为全屏设计值 70（防 P3/P4 二次缩小）",
    abs(_j.base_radius - 70) < 1e-6, _j.base_radius)

h2._n = 4
h2.apply_slot_canonical_layout(1)
chk("4 人左上象限：ny=.5 → y=180（同一存档自适应，不重存）",
    abs(h2.joystick.base_x - 320) < 1.5 and abs(h2.joystick.base_y - 180) < 1.5,
    (h2.joystick.base_x, h2.joystick.base_y))
chk("4 人象限 fit=0.5 × 放大1.22 → 尺寸=0.61",
    abs(h2.joystick.size_scale - 0.61) < 1e-6, h2.joystick.size_scale)

# 4c HUD 最高权威：默认/旧坐标被归一化存档完全覆盖
h3 = HudHarness(n=2)
h3.joystick.base_x = 120
h3.joystick.base_y = 600
h3.joystick.size_scale = 1.0
h3.config.mp_p1_layout = {"joystick": [1, 1, 1.0, 255]}  # 旧 2 人绝对坐标
h3.config.slot_hud_layouts["1"] = {"joystick": [0.1, 0.9, 1.0, 255]}
h3.apply_slot_canonical_layout(1)
# nx=.1 → x=64；ny=.9 → y=648；fit=.5
chk("归一化存档覆盖旧默认/旧键位置（HUD 最高权威）",
    abs(h3.joystick.base_x - 64) < 1.5 and abs(h3.joystick.base_y - 648) < 1.5,
    (h3.joystick.base_x, h3.joystick.base_y))

# 4d P1 保存写归一化 "1"，并同步旧 mp 键兜底
h4 = HudHarness(n=2)
h4._save_hud_layout("P1")
chk("P1 保存写 slot_hud_layouts['1']", "1" in h4.config.slot_hud_layouts)
chk("P1 同时写 mp_p1_layout 兜底", bool(h4.config.mp_p1_layout))
chk("P1 归一化含 11 个控件中的摇杆",
    "joystick" in h4.config.slot_hud_layouts["1"])

# 4e 单机保存写 hud_layout，并镜像 P1 归一化
h5 = HudHarness(n=1)
h5._save_hud_layout("单机")
chk("单机保存写 hud_layout", bool(h5.config.hud_layout))
chk("单机布局镜像到 slot_hud_layouts['1']",
    "1" in h5.config.slot_hud_layouts and "joystick" in h5.config.slot_hud_layouts["1"])
_jn = h5.config.slot_hud_layouts["1"]["joystick"]
chk("单机摇杆归一化 x=120/1280≈0.09375",
    abs(_jn[0] - 120 / 1280.0) < 1e-3, _jn)

# 4f 重置清键并重建真实拓扑
h6 = HudHarness(n=2)
h6.config.slot_hud_layouts["3"] = {"joystick": [0.5, 0.5, 1, 255]}
h6._reset_hud_layout("P3")
chk("重置 P3 清除归一化键", "3" not in h6.config.slot_hud_layouts)
chk("重置后重建多人控件", h6.rebuilt == 1)

# 4g 编辑器 P1-P4 页签常驻（不再先切拓扑档位），档位选择行移除
_src_ui = open(os.path.join(_root, "renderer_pkg", "draw_ui.py"),
               encoding="utf-8").read()
chk("HUD 编辑器始终构建 P1-P4 页签",
    "for _i in range(1, 5):" in _src_ui and 'tabs.append(("P%d" % _i' in _src_ui)
chk("旧的拓扑档位选择行已移除（编辑与拓扑解耦）", "_topo_opts" not in _src_ui)


# ============================================================ 5 配置迁移 v4
sec("5. config 迁移 hud_layout_version=4（清拓扑污染、保留 2 人旧键）")
_tmp = tempfile.mkdtemp(prefix="zs_cfg_v4_")
dio.get_base_dir = lambda *a, **k: _tmp
dio.get_data_dir = lambda *a, **k: _tmp
# 测试只验证 v3→v4 字段迁移，屏蔽会把现成 config.json 改名备份的旧格式迁移
dio.migrate_legacy = lambda *a, **k: None
_cfg_path = os.path.join(_tmp, "config.json")
with open(_cfg_path, "w", encoding="utf-8") as f:
    json.dump({
        "hud_layout_version": 3,
        "slot_hud_layouts": {"3": {"joystick": [100, 100, 1.0, 255]},
                            "4": {"shoot": [200, 200, 1.0, 255]}},
        "mp_p1_layout": {"joystick": [130, 600, 1.0, 255]},
        "p2_hud_layout": {"aim": [770, 470, 1.0, 255]},
        "hud_layout": {"shoot": [780, 575, 1.0, 255]},
    }, f, ensure_ascii=False)

_c = gc.Config()
chk("迁移后 hud_layout_version=4", _c.hud_layout_version == 4, _c.hud_layout_version)
chk("旧拓扑 slot_hud_layouts 已清空（绝对坐标不能当归一化）",
    _c.slot_hud_layouts == {}, _c.slot_hud_layouts)
chk("2 人 mp_p1_layout 保留作兜底", bool(_c.mp_p1_layout))
chk("2 人 p2_hud_layout 保留作兜底", bool(_c.p2_hud_layout))
chk("单机 hud_layout 保留", bool(_c.hud_layout))
with open(_c.config_file, "r", encoding="utf-8") as f:
    _disk = json.load(f)
chk("迁移结果已落盘 version=4", _disk.get("hud_layout_version") == 4)
chk("落盘包含 slot_hud_layouts 字段", "slot_hud_layouts" in _disk)


# ============================================================ 6 巡航弹 P3/P4 + 性能 + 按钮 + 教程
sec("6. P3/P4 巡航弹操舵/引爆通用化、四人性能裁剪、按钮放大、实操教程")

# 6a 巡航弹：按发射者槽位取摇杆/射击键（旧版 P3/P4 只回退 P1，无法操舵/引爆）
from zombie_pkg.mix_skills import SkillsMixin  # noqa: E402


class _Joy:
    def __init__(self, d):
        self._d = d

    def get_direction(self):
        return self._d


class _ShootBtn:
    def __init__(self, jp=False):
        self.just_pressed = jp


class _MissileH:
    def __init__(self):
        self.net_server = None
        self.player = object()
        self._slot = {}
        self._ctrl = {}
        self.joystick = _Joy((1.0, 0.0))  # P1 摇杆，若错误回退会读到 (1,0)
        self._prev_space = False

    def slot_of_player(self, p):
        return self._slot.get(id(p), 1)

    def control_of_slot(self, i, k):
        return self._ctrl.get((i, k))


_mh = _MissileH()
_p3 = object()
_p4 = object()
_mh._slot[id(_p3)] = 3
_mh._slot[id(_p4)] = 4
_mh._ctrl[(3, "joystick")] = _Joy((0.5, 0.25))
_mh._ctrl[(4, "joystick")] = _Joy((-0.4, 0.6))
_mh._ctrl[(4, "shoot")] = _ShootBtn(jp=True)
_mh._ctrl[(3, "shoot")] = _ShootBtn(jp=False)

_gr3 = {"owner": _p3}
_mx, _my = SkillsMixin._guided_input(_mh, _gr3)
chk("P3 巡航弹操舵读 P3 摇杆 (0.5,0.25)，不串 P1",
    abs(_mx - 0.5) < 1e-6 and abs(_my - 0.25) < 1e-6, (_mx, _my))
_gr4 = {"owner": _p4}
_mx4, _my4 = SkillsMixin._guided_input(_mh, _gr4)
chk("P4 巡航弹操舵读 P4 摇杆 (-0.4,0.6)",
    abs(_mx4 + 0.4) < 1e-6 and abs(_my4 - 0.6) < 1e-6, (_mx4, _my4))
chk("P4 射击键 just_pressed → 可主动引爆",
    SkillsMixin._guided_fire_pressed(_mh, _gr4) is True)
chk("P3 未按射击键 → 不引爆（不会误爆）",
    SkillsMixin._guided_fire_pressed(_mh, _gr3) is False)

_src_skills = open(os.path.join(_root, "zombie_pkg", "mix_skills.py"), encoding="utf-8").read()
chk("巡航弹引爆按槽位 control_of_slot 通用读取",
    "control_of_slot(_idx, \"shoot\")" in _src_skills)
chk("巡航弹退出视角用 tag_of(owner) 重置对应槽位触控（不再误清 P1）",
    "self.tag_of(_own)" in _src_skills)
_src_multi = open(os.path.join(_root, "zombie_pkg", "mix_multi.py"), encoding="utf-8").read()
chk("P2/P3/P4 导弹在飞时抑制主武器开火（与 P1 一致）",
    "self.missile_of(p2) is not None" in _src_multi and "_p2_shoot_now = False" in _src_multi)

# 6b 性能：粒子/飘字/预警按视口裁剪，粒子更新 O(n)
_src_fx = open(os.path.join(_root, "ui_pkg", "fx.py"), encoding="utf-8").read()
chk("粒子系统 draw 按视口裁剪离屏粒子", "_vw = float(screen.get_width())" in _src_fx
    and "for p in self.particles:" in _src_fx and "_px = (float(getattr(p" in _src_fx)
chk("粒子 update 改为一次遍历重建（去除 O(n²) remove）",
    "self.particles = _alive" in _src_fx)
_src_dp = open(os.path.join(_root, "renderer_pkg", "draw_play.py"), encoding="utf-8").read()
chk("伤害飘字按视口裁剪（四人 ×4 份文字渲染）", "_dn_vw" in _src_dp and "getattr(dn, \"x\"" in _src_dp)
chk("浮动文字按视口裁剪", "_fx = (float(getattr(ft, \"x\"" in _src_dp)
chk("敌人前摇预警离屏不建 Surface", "_wu_vw" in _src_dp)
_src_play = open(os.path.join(_root, "zombie_pkg", "mix_playing.py"), encoding="utf-8").read()
chk("3/4 人收紧粒子上限", "self.particles.MAX_PARTICLES = 1200" in _src_play
    and "850 if _lhc == 3 else 600" in _src_play)

# 6c 按钮放大：运行时 boost 常量 + 半径基准统一 + 象限默认半径上调
_src_l4 = open(os.path.join(_root, "zombie_pkg", "mix_local4.py"), encoding="utf-8").read()
chk("分屏按钮运行时放大系数 1.22（仅运行时，不写存档）",
    "HUD_SPLIT_RADIUS_BOOST = 1.22" in _src_l4
    and "_is_split_runtime = (not force_fullscreen) and fit < 0.999" in _src_l4)
chk("归一化应用统一全屏设计半径，修 P3/P4 二次缩小",
    "CANON_HUD_RADII" in _src_l4 and "ctrl.base_radius = float(_design_r)" in _src_l4)
chk("四象限默认按钮半径已上调（射击 42→47、摇杆 54→61）",
    "TouchButton(ox + 588, oy + 298, 47" in _src_multi
    and "VirtualJoystick(ox + 105, oy + 262, 61)" in _src_multi)

# 6d 可玩教程：Mixin 挂载、步骤机推进、入口与钩子齐全
from zombie_pkg.mix_tutorial import TutorialMixin, TUT_STEPS  # noqa: E402
import zombie_pkg as _zp  # noqa: E402
chk("TutorialMixin 已挂到 Game", TutorialMixin in _zp.Game.__mro__)
chk("教程至少 6 个引导步骤", len(TUT_STEPS) >= 6)


class _TutPlayer:
    def __init__(self, level=1, pending=False, pending_levels=0):
        self.level = level
        self.pending_level_up = pending
        self.pending_levels = pending_levels
        self.x = 0.0
        self.y = 0.0
        self.hp = 100
        self.max_hp = 100
        self.alive = True
        self.throwables = {"incendiary": 0}

    def gain_exp(self, n):
        self.level += 1


class _TutH(TutorialMixin):
    def __init__(self, step=0, kills=0, skill_uses=0, throw_uses=0, level=1,
                 pending=False, pending_levels=0):
        self.tutorial_active = True
        self.tutorial_finished = False
        self.tutorial_step = step
        self.tutorial_kills = kills
        self.tutorial_move_dist = 0.0
        self.tutorial_skill_uses = skill_uses
        self.tutorial_throw_uses = throw_uses
        self._tut_skill_base = 0
        self._tut_throw_base = 0
        self._tut_step_t = 0.0
        self._tut_prev_xy = None
        self._tut_prev_throw_total = 0
        self.player = _TutPlayer(level, pending, pending_levels)
        self.enemies = []


def _tut_step(step, **kw):
    h = _TutH(step=step, **kw)
    h._tut_advance()
    return h


h = _tut_step(0)
h.tutorial_move_dist = 200
h._tut_advance()
chk("教程步骤1：移动足够距离 → 进入射击步", h.tutorial_step == 1, h.tutorial_step)

h = _tut_step(1, kills=1)
chk("教程步骤2：击败 1 只 → 进入升级步", h.tutorial_step == 2, h.tutorial_step)

h = _tut_step(2, level=2, pending=False, pending_levels=0)
chk("教程步骤3：升级并选卡完成 → 进入技能步", h.tutorial_step == 3, h.tutorial_step)

h = _tut_step(3, skill_uses=1)
chk("教程步骤4：释放技能 → 进入投掷步", h.tutorial_step == 4, h.tutorial_step)

h = _tut_step(4, throw_uses=1)
chk("教程步骤5：使用投掷物 → 进入考核步", h.tutorial_step == 5, h.tutorial_step)

h = _tut_step(5, kills=8)
chk("教程步骤6：累计 8 杀 → 教程完成", h.tutorial_finished is True, h.tutorial_step)

# 升级选卡未结束时不得跳到技能步
h = _tut_step(2, level=2, pending=True, pending_levels=1)
chk("升级选卡面板未关闭时停留在升级步", h.tutorial_step == 2, h.tutorial_step)

# 跳过本步
h = _TutH(step=0)
h._tutorial_skip_step()
chk("跳过本步：0→1", h.tutorial_step == 1, h.tutorial_step)

# 教程接线源码守卫
_src_init = open(os.path.join(_root, "zombie_pkg", "__init__.py"), encoding="utf-8").read()
chk("Game 组合 TutorialMixin", "TutorialMixin" in _src_init)
chk("刷怪段教程分支关闭常规刷新并驱动脚本",
    "self._update_tutorial(dt)" in _src_play and "tutorial_active" in _src_play)
_src_fx_e = open(os.path.join(_root, "zombie_pkg", "mix_effects.py"), encoding="utf-8").read()
chk("击杀钩子统计 tutorial_kills", "self.tutorial_kills = int(getattr(self, \"tutorial_kills\"" in _src_fx_e)
_src_core = open(os.path.join(_root, "zombie_pkg", "game_core.py"), encoding="utf-8").read()
chk("技能释放钩子统计 tutorial_skill_uses", "tutorial_skill_uses" in _src_core)
chk("图文教程页有实操入口按钮", "tutorial_play_btn" in _src_ui and "start_tutorial()" in _src_ui)
_src_rc = open(os.path.join(_root, "renderer_pkg", "render_core.py"), encoding="utf-8").read()
chk("对局渲染最上层画教程浮层（render_core 统一入口，分屏也覆盖）",
    "draw_tutorial_overlay" in _src_rc)


# ============================================================ v2.22.12 画质 / 黑屏 / 内部分辨率
sec("v2.22.12 画质三档、质量档黑屏修复与内部分辨率缩放")

# --- 源码守卫：黑屏根因（带 alpha 暗层不得直接 smoothscale 进无 alpha 显示表面）
_src_light = open(os.path.join(_root, "lighting.py"), encoding="utf-8").read()
chk("lighting 含 performance/balanced/quality 三档",
    all(('"%s"' % k) in _src_light for k in ("performance", "balanced", "quality")))
chk("黑屏修复：复用全屏 SRCALPHA 放大目标 _up_surface",
    "_up_surface" in _src_light and "SRCALPHA" in _src_light)
chk("黑屏修复：不存在 smoothscale(暗层,(w,h),screen) 直写显示表面",
    "(vw, vh), screen)" not in _src_light)
chk("性能档关闭光照、均衡/质量启用",
    'quality in ("balanced", "quality")' in _src_light)
chk("均衡档手机 1/3 降采样、质量档 1/2",
    "_render_scale = 3" in _src_light or "== 3" in _src_light)

# --- 内部分辨率缩放模块与接线
import render_scale as _rs  # noqa: E402
chk("render_scale 提供 install/configure/scale_xy",
    all(hasattr(_rs, n) for n in ("install", "configure", "scale_xy", "is_enabled", "_to_target_pos")))
_src_core2 = open(os.path.join(_root, "zombie_pkg", "game_core.py"), encoding="utf-8").read()
chk("GameCore 提供 _quality_internal_scale / _rebuild_render_target",
    "_quality_internal_scale" in _src_core2 and "_rebuild_render_target" in _src_core2)
chk("set_mode 后保存真实显示表面 _display_surface", "_display_surface" in _src_core2)
_src_ui2 = open(os.path.join(_root, "renderer_pkg", "draw_ui.py"), encoding="utf-8").read()
chk("设置切档立即重建渲染目标并保存 config",
    "_rebuild_render_target()" in _src_ui2 and "config.save()" in _src_ui2)
_src_play2 = open(os.path.join(_root, "zombie_pkg", "mix_playing.py"), encoding="utf-8").read()
chk("每帧兜底同步内部分辨率（防其它改档路径漏重建）",
    "_want_rs" in _src_play2 and "_rebuild_render_target()" in _src_play2)

# --- 档位映射（不实例化 Game）
def _fake_game(android, q):
    return SimpleNamespace(is_android=android,
                           config=SimpleNamespace(graphics_quality=q))

chk("PC 各档内部分辨率均为 1.0（不做降采样）",
    all(gc.GameCore._quality_internal_scale(_fake_game(False, q)) == 1.0
        for q in ("performance", "balanced", "quality")))
chk("安卓 performance=0.70 / balanced=0.85 / quality=1.0",
    gc.GameCore._quality_internal_scale(_fake_game(True, "performance")) == 0.70
    and gc.GameCore._quality_internal_scale(_fake_game(True, "balanced")) == 0.85
    and gc.GameCore._quality_internal_scale(_fake_game(True, "quality")) == 1.0)
os.environ["ZOMBIE_RENDER_SCALE"] = "0.6"
try:
    chk("ZOMBIE_RENDER_SCALE 环境变量可强制覆盖（调试/机型适配）",
        gc.GameCore._quality_internal_scale(_fake_game(True, "balanced")) == 0.6)
finally:
    del os.environ["ZOMBIE_RENDER_SCALE"]

# --- 坐标换算 / 事件归一化 / flip 放大（用脚本顶部 1280x720 显示表面）
_real = pygame.display.get_surface()
_tw, _th = int(round(1280 * 0.85)), int(round(720 * 0.85))
_tgt = pygame.Surface((_tw, _th)).convert()
_rs.configure(_real, _tgt, smooth=True)
chk("configure 后缩放启用且 sx=0.85",
    _rs.is_enabled() and abs(_rs.scale_xy()[0] - 0.85) < 1e-6)
chk("物理中心(640,360)->目标(544,306)",
    _rs._to_target_pos((640, 360)) == (544, 306),
    str(_rs._to_target_pos((640, 360))))
pygame.event.clear()
pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION,
                                     pos=(640, 360), rel=(100, 40), buttons=(0, 0, 0)))
pygame.event.post(pygame.event.Event(pygame.FINGERDOWN, x=0.5, y=0.5, finger_id=1))
_evs = pygame.event.get()
_mm = next((e for e in _evs if e.type == pygame.MOUSEMOTION), None)
_fd = next((e for e in _evs if e.type == pygame.FINGERDOWN), None)
chk("鼠标移动 pos/rel 归一化到目标坐标",
    _mm is not None and _mm.pos == (544, 306) and _mm.rel == (85, 34),
    str(None if _mm is None else (_mm.pos, _mm.rel)))
chk("FINGER 归一化坐标保持 0..1（由 scaled_width 线性映射，不二次缩放）",
    _fd is not None and abs(_fd.x - 0.5) < 1e-9 and abs(_fd.y - 0.5) < 1e-9)
_tgt.fill((255, 0, 0))
pygame.display.flip()
_px = _real.get_at((100, 100))
chk("flip 前把离屏目标放大到真实表面（非黑屏）",
    _px[0] > 200 and _px[1] < 60 and _px[2] < 60, str(tuple(_px)))
_rs.configure(_real, None)
chk("scale=1 关闭缩放层并恒等透传", not _rs.is_enabled())

# --- GameCore._rebuild_render_target 尺寸 / renderer 表面 / 缩放尺寸
_g = SimpleNamespace(_display_surface=_real, _render_scale=0.85, _render_target=None,
                     config=SimpleNamespace(graphics_quality="balanced"),
                     renderer=None, lighting=None)
_g._update_scale = __import__("types").MethodType(gc.GameCore._update_scale, _g)
_g._sync_camera_viewports = lambda: None
_t2 = gc.GameCore._rebuild_render_target(_g)
chk("重建后 screen 指向 1088x612 离屏目标",
    _t2 is _g.screen and _t2.get_size() == (1088, 612), str(_t2.get_size()))
chk("scaled_width/height 跟随离屏目标",
    _g.scaled_width == 1088 and _g.scaled_height == 612,
    "%s x %s" % (_g.scaled_width, _g.scaled_height))
_rs.configure(_real, None)

# --- 专项无头套件子进程复跑（画质像素/黑屏 + 缩放坐标/呈现）
import subprocess as _sp  # noqa: E402
for _tf, _label in (("test_quality_tiers.py", "画质三档与黑屏像素"),
                    ("test_render_scale.py", "内部分辨率缩放")):
    _p = os.path.join(_root, "tests", _tf)
    try:
        _env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                    PYTHONIOENCODING="utf-8")
        _r = _sp.run([sys.executable, _p], capture_output=True, text=True,
                     encoding="utf-8", errors="replace", env=_env)
        _lines = (_r.stdout or "").strip().splitlines()
        _line = next((x for x in reversed(_lines) if "项通过" in x), "")
        chk("专项套件：%s" % _label,
            _r.returncode == 0 and ("0 项失败" in _line or "失败 0" in _line),
            _line or (_r.stderr or "")[-300:])
    except Exception as _e:  # noqa: BLE001
        chk("专项套件：%s" % _label, False, str(_e))

try:
    pygame.display.set_mode((1280, 720))
except Exception:
    pass

# ============================================================ 汇总
print("\n" + "=" * 56)
print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项：")
    for _n in FAILS:
        print("  -", _n)
print("SMOKE_V22212_DONE")

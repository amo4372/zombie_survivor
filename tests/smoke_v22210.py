# -*- coding: utf-8 -*-
"""v2.22.10 冒烟测试（顺序脚本，非 pytest，默认不实例化完整 Game，秒级）

注意：tests/smoke_v2210.py 是历史 v2.21.0 测试，本文件对应 v2.22.10（命名 v22210）。

覆盖本轮 7 项修复：
  1. 伪神被击败后使徒（含沉睡残留）从 game.enemies 彻底移除。
  2. 核弹爆炸半径 / 冲击波上限 = 全图直径 75%（14000 图 → 半径 5250），
     超大冲击波提速；其他爆炸物维持旧上限 1150 / 470px/s。
  3. 敌方世界事件炮击使用完整贝塞尔 schema（tx/ty/dur/arc），不再 KeyError 悬浮；
     敌弹只伤玩家、不伤僵尸；玩家炮击补伤害冲击波。
  4. 核辐射区改为空心圆直绘（不再创建近 9000px 的 SRCALPHA 大 Surface）。
  5. 光照更新每帧一次（旧版在每只僵尸循环内 N 次）。
  6. 机动支援阵型目标做指数平滑 + 朝向插值（惰性，减少抖动）。
  7. 载具司机下车变为中立停放车，可重新驾驶；单机也能上车；长按下车有计时兜底。
  8. 回放超出热窗口的旧帧分块压缩留存，整局不丢前半段（格式不变，旧回放可读）。
  9. viewport_rect_for 统一到 2×2 象限（修 P3/P4 世界↔屏幕错位）；分屏分界线/标签。

跑法（无头）：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ZOMBIE_SKIP_UPDATE_CHECK=1 \
        python3 tests/smoke_v22210.py
"""
import os
import sys
import math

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


from types import SimpleNamespace  # noqa: E402
from config import SkillType  # noqa: E402
from zombie_pkg.mix_skills import SkillsMixin  # noqa: E402
from zombie_pkg.mix_effects import EffectsMixin  # noqa: E402
from zombie_pkg.mix_worldevents import WorldEventMixin  # noqa: E402
from zombie_pkg.mix_local4 import LocalFourMixin  # noqa: E402
from zombie_pkg.game_core import GameCore  # noqa: E402
from zombie_pkg.mix_falsegod import _despawn_apostles  # noqa: E402


# ---------------------------------------------------------------- 夹具
class FakeAssets:
    def play_sound_random(self, *a, **k):
        pass

    def play_sound(self, *a, **k):
        pass


class FakeCamera:
    def shake(self, *a, **k):
        pass


class FakeParticles:
    def spawn_explosion(self, *a, **k):
        pass

    def spawn(self, *a, **k):
        pass


class FakePlayer:
    def __init__(self, team=0, x=0.0, y=0.0):
        self.team_id = team
        self.x = float(x)
        self.y = float(y)
        self.alive = True
        self.downed = False
        self.permanently_dead = False
        self.vehicle = None
        self.riding_vehicle = None
        self.active_skills = {}
        self.cooldown_mult = 1.0
        self.facing_angle = 0.0


class FakeEnemy:
    def __init__(self, x=0.0, y=0.0):
        self.x, self.y = float(x), float(y)
        self.alive = True
        self.hits = 0

    def take_damage(self, *a, **k):
        self.hits += 1


class ArtHarness(SkillsMixin, EffectsMixin):
    def __init__(self):
        self.artillery_shells = []
        self.enemies = []
        self.blast_fx = []
        self.damage_numbers = []
        self.shockwaves = []
        self._shock_recent = {}
        self.particles = FakeParticles()
        self.camera = FakeCamera()
        self.assets = FakeAssets()
        self.play_time = 0.0
        self.config = SimpleNamespace(pvp_enabled=False)
        self.player = FakePlayer()
        self.world = SimpleNamespace(LIMITED_SIZE=14000)
        self.player_damage_calls = []

    def _net_is_client(self):
        return False

    def _damage_players_near(self, x, y, radius, damage, dtype="melee", **kw):
        self.player_damage_calls.append((x, y, radius, float(damage), dtype))

    def _on_enemy_death(self, e):
        pass


# ============================================================ 1 使徒移除
sec("1. 伪神死亡后使徒彻底移除（含沉睡残留）")


class _Apostle:
    def __init__(self):
        self.alive = True
        self.apostle_sleeping = True
        self._death_processed = True
        self._atk = object()
        self.skill_windup = 9.0


_ap = _Apostle()
_g = SimpleNamespace(enemies=[_ap])
_st = {"apostles": [_ap]}
_despawn_apostles(_g, _st)
chk("使徒 alive=False", _ap.alive is False)
chk("沉睡标记清除", _ap.apostle_sleeping is False)
chk("从 game.enemies 移除", _ap not in _g.enemies and len(_g.enemies) == 0)
chk("从 st['apostles'] 清空", _st["apostles"] == [])
chk("标记为已处理（不触发掉落/复苏）", _ap._death_processed is True)

# ============================================================ 2 核弹范围/冲击波
sec("2. 核弹 75% 全图上限；普通爆炸维持旧参数")
_h = ArtHarness()
chk("全图半径上限=14000*0.375=5250",
    abs(_h._map_blast_radius_cap() - 5250.0) < 1e-6, _h._map_blast_radius_cap())
chk("覆盖率常量=0.75", EffectsMixin.EXPLOSION_MAP_COVERAGE == 0.75)

_w200 = _h._spawn_damage_shockwave(0, 0, 200, 1000)
chk("普通波 r=200 → max_r=254（旧公式）",
    _w200 is not None and abs(_w200["max_r"] - 254.0) < 1e-6, _w200 and _w200["max_r"])
chk("普通波速=470", _w200 is not None and abs(_w200["speed"] - 470.0) < 1e-6)
chk("普通波伤害=1000（v2.22.11 起与爆炸基础伤害一致；旧版 0.22 且封 700 已废弃）",
    _w200 is not None and abs(_w200["damage"] - 1000.0) < 1e-6,
    _w200 and _w200["damage"])

_h.play_time = 1.0
_w1000 = _h._spawn_damage_shockwave(300, 0, 1000, 1000)
chk("r=1000 仍受旧 1150 上限约束",
    _w1000 is not None and abs(_w1000["max_r"] - 1150.0) < 1e-6, _w1000 and _w1000["max_r"])
chk("r=1000 波速仍为 470", _w1000 is not None and abs(_w1000["speed"] - 470.0) < 1e-6)

_h.play_time = 2.0
_w_nuke = _h._spawn_damage_shockwave(6000, 0, 6000, 1440)
chk("核弹级 r=6000 波半径封顶 5250（75%直径）",
    _w_nuke is not None and abs(_w_nuke["max_r"] - 5250.0) < 1e-6,
    _w_nuke and _w_nuke["max_r"])
chk("核弹波提速到 3400（约1.5s到边，不再跑十几秒）",
    _w_nuke is not None and abs(_w_nuke["speed"] - 3400.0) < 1e-6,
    _w_nuke and _w_nuke["speed"])

_src_fx = open(os.path.join(_root, "zombie_pkg", "mix_effects.py"), encoding="utf-8").read()
chk("核弹半径分支套用 cap", "min(_nuke_r, self._map_blast_radius_cap())" in _src_fx)
chk("手雷分支未被全局封顶（保持原调参）",
    "explosion_radius = int(scaled_radius * 1.5 if has_nuke else scaled_radius)\n"
    "            base_damage" in _src_fx)

# ============================================================ 3 敌炮击
sec("3. 敌方炮击 schema 完整、命中玩家、不伤僵尸")
_prod = SimpleNamespace(
    player=FakePlayer(x=100.0, y=200.0),
    config=SimpleNamespace(difficulty=1, game_mode=None, pvp_enabled=False),
    camera=FakeCamera(),
    artillery_shells=[],
)
WorldEventMixin._world_event_barrage_shell(_prod)
chk("敌炮击生成 1 发", len(_prod.artillery_shells) == 1)
_sh = _prod.artillery_shells[0]
for _k in ("sx", "sy", "tx", "ty", "x", "y", "t", "dur", "arc", "radius", "damage"):
    chk("敌弹含字段 %s" % _k, _k in _sh)
chk("敌弹标记 enemy_fired", _sh.get("enemy_fired") is True)
chk("敌弹落点在玩家附近", math.hypot(_sh["tx"] - 100, _sh["ty"] - 200) <= 460.0 + 1.0)

_h3 = ArtHarness()
_z = FakeEnemy()
_h3.enemies = [_z]
_h3.artillery_shells = [dict(_sh)]
try:
    _h3._update_artillery(1.2)
    _no_exc = True
except Exception as _e:  # noqa
    _no_exc = False
    print("    异常:", repr(_e))
chk("推进/命中不抛异常（不再 KeyError 悬浮）", _no_exc)
chk("命中后弹体移除", len(_h3.artillery_shells) == 0)
chk("敌弹对玩家造成 1 次范围伤害", len(_h3.player_damage_calls) == 1,
    _h3.player_damage_calls)
if _h3.player_damage_calls:
    _px, _py, _pr, _pd, _pt = _h3.player_damage_calls[0]
    chk("敌弹伤害类型=explosion", _pt == "explosion")
    chk("敌弹半径=104", abs(_pr - 104.0) < 1e-6)
    chk("敌弹伤害为削弱值(12+4*diff)", _pd <= 26.0 and _pd > 0, _pd)
chk("敌弹不伤害僵尸", _z.hits == 0)

_h3b = ArtHarness()
_h3b._artillery_impact({
    "tx": 0.0, "ty": 0.0, "radius": 200.0, "damage": 1000.0,
    "owner": _h3b.player, "team": 0, "heavy": False,
})
chk("玩家炮击产生 1 道伤害冲击波", len(_h3b.shockwaves) == 1)

# ============================================================ 4 辐射空心圆
sec("4. 核辐射区空心圆直绘（移除巨型 Surface 缓存）")
_src_draw = open(os.path.join(_root, "renderer_pkg", "draw_play.py"), encoding="utf-8").read()
_i = _src_draw.find("def _draw_radiation_zones")
_j = _src_draw.find("def _draw_airstrike_planes", _i)
_rad_body = _src_draw[_i:_j]
chk("辐射绘制不再调用 self._zone_surface(", "self._zone_surface(" not in _rad_body)
chk("辐射绘制使用 pygame.draw.circle", "pygame.draw.circle" in _rad_body)
chk("辐射绘制不再新建 pygame.Surface 大表面", "pygame.Surface(" not in _rad_body)

# ============================================================ 5 光照每帧一次
sec("5. 光照更新移出敌人循环（每帧一次）")
_src_play = open(os.path.join(_root, "zombie_pkg", "mix_playing.py"), encoding="utf-8").read()
chk("lighting.update(dt) 全文件仅 1 处", _src_play.count("self.lighting.update(dt)") == 1,
    _src_play.count("self.lighting.update(dt)"))
_pos_light = _src_play.find("self.lighting.update(dt)")
_pos_loop = _src_play.find("for enemy in self.enemies[:]:")
chk("光照更新位于敌人循环之前", 0 < _pos_light < _pos_loop)

# ============================================================ 6 阵型平滑
sec("6. 机动支援阵型惰性平滑")
_src_sk = open(os.path.join(_root, "zombie_pkg", "mix_skills.py"), encoding="utf-8").read()
chk("阵位目标平滑缓存 _form_x/_form_y",
    'u["_form_x"]' in _src_sk and 'u["_form_y"]' in _src_sk)
chk("朝向插值缓存 _form_bear", 'u["_form_bear"]' in _src_sk)
chk("使用指数平滑系数 exp(-dt*2.6)", "math.exp(-float(dt) * 2.6)" in _src_sk)
chk("带 6px 死区(36)", "36.0" in _src_sk)

# ============================================================ 7 载具停放/重上
sec("7. 载具下车中立停放、重新驾驶、单机可上车")


class _Veh:
    def __init__(self, owner=None, x=10.0, y=20.0):
        self.alive = True
        self.parked = False
        self.passengers = []
        self.owner = owner
        self.driver = None
        self.owner_team = 0
        self.x, self.y = x, y
        self.max_hp = 100
        self.hp = 100

    def dismount_all(self):
        self.passengers.clear()


class _P:
    def __init__(self):
        self.team_id = 0
        self.x, self.y = 10.0, 20.0
        self.vehicle = None
        self.riding_vehicle = None
        self.active_skills = {}
        self.cooldown_mult = 1.0


_vh = GameCore.__new__(GameCore)   # 不走重型 __init__，但保留类方法绑定
_vh.parked_vehicles = []
_vh.particles = FakeParticles()
_vh.camera = FakeCamera()
_vh.floating_texts = []
_p = _P()
_v = _Veh(owner=_p)

GameCore._park_vehicle(_vh, _p, _v)
chk("下车后 player.vehicle=None", _p.vehicle is None)
chk("车辆 parked=True", _v.parked is True)
chk("车辆 owner=None（中立）", _v.owner is None)
chk("车辆 owner_team=-1", _v.owner_team == -1)
chk("车辆进入 parked_vehicles", _v in _vh.parked_vehicles)
chk("召唤技能进入 60s CD",
    _p.active_skills.get(SkillType.VEHICLE_SUMMON, 0) >= 59.9)

GameCore._drive_parked_vehicle(_vh, _p, _v)
chk("重上后 player.vehicle=车", _p.vehicle is _v)
chk("车辆 parked=False", _v.parked is False)
chk("车主恢复为玩家", _v.owner is _p and _v.owner_team == 0)
chk("车辆从 parked_vehicles 移除", _v not in _vh.parked_vehicles)
chk("玩家坐标对齐车位", abs(_p.x - _v.x) < 1e-6 and abs(_p.y - _v.y) < 1e-6)

GameCore._exit_vehicle(_vh, _p)
chk("退出后再次停放", _p.vehicle is None and _v.parked and _v in _vh.parked_vehicles)

_lv = LocalFourMixin.__new__(LocalFourMixin)
_lv.parked_vehicles = _vh.parked_vehicles
_lv.is_multiplayer_active = lambda: False
_lv._pvp_on = lambda: False
_lv._alive_players = lambda: []
_lv._exit_vehicle = _vh._exit_vehicle
_lv._drive_parked_vehicle = _vh._drive_parked_vehicle
_cand = LocalFourMixin._board_candidate_for(_lv, _p)
chk("单机模式可候选停放车", _cand is _v)
_v.x, _v.y = 9999.0, 9999.0
chk("距离过远不可候选", LocalFourMixin._board_candidate_for(_lv, _p) is None)
_v.x, _v.y = 10.0, 20.0

_p.vehicle = _v
_called_drive = []
_orig_drive = _vh._drive_parked_vehicle


def _rec_drive(pl, vv):
    _called_drive.append(vv)
    return _orig_drive(pl, vv)


_lv._drive_parked_vehicle = _rec_drive
LocalFourMixin._try_board(_lv, _p)
chk("司机点乘坐→下车停放", _p.vehicle is None and _v.parked)
LocalFourMixin._try_board(_lv, _p)
chk("步行点乘坐→重新驾驶",
    _p.vehicle is _v and not _v.parked and len(_called_drive) == 1)

_src_local4 = open(os.path.join(_root, "zombie_pkg", "mix_local4.py"), encoding="utf-8").read()
chk("slot_has_board_target 纳入司机 vehicle",
    'getattr(_pl, "vehicle", None) is not None' in _src_local4)
chk("按钮文案司机/乘客均为下车",
    '_is_in = getattr(_pl0, "riding_vehicle", None) is not None or' in _src_local4
    and 'getattr(_pl0, "vehicle", None) is not None' in _src_local4)
chk("长按下车有 0.4s 时长兜底", "_held >= 0.4" in _src_play)

# ============================================================ 8. 回放整局留存
sec("回放整局分块压缩留存（不再丢前半段）")
import tempfile  # noqa: E402
from replay import ReplayRecorder, load_replay  # noqa: E402


def _run_replay(n, buf_sec=1):
    rec = ReplayRecorder(buffer_seconds=buf_sec, sample_hz=20)
    rec.start(meta={"mode": "test"})
    _pl = SimpleNamespace(x=1.0, y=2.0, hp=100, max_hp=100,
                          facing_angle=0.0, alive=True, downed=False)
    for k in range(n):
        rec.elapsed += 0.05
        rec.force_capture([_pl], [], extra={"i": k})
    _fd, _path = tempfile.mkstemp(suffix=".zsr")
    os.close(_fd)
    try:
        with open(_path, "wb") as _f:
            _f.write(rec.to_bytes())
        rd = load_replay(_path)
    finally:
        os.unlink(_path)
    return rec, rd


_rec700, _rd700 = _run_replay(700)
chk("700帧全量保存（非仅最近热窗口）", len(_rd700.frames) == 700,
    "got %d" % len(_rd700.frames))
chk("meta.frames=700", _rd700.meta.get("frames") == 700,
    str(_rd700.meta.get("frames")))
chk("首帧未丢失 extra.i=0", _rd700.frames[0].extra.get("i") == 0)
chk("末帧保留 extra.i=699", _rd700.frames[-1].extra.get("i") == 699)
chk("中段帧与 extra 对齐 i=333", _rd700.frames[333].extra.get("i") == 333)
chk("首帧时间≈0.05", abs(_rd700.frames[0].t - 0.05) < 1e-6,
    str(_rd700.frames[0].t))
chk("末帧时间≈35.0", abs(_rd700.frames[-1].t - 35.0) < 1e-6,
    str(_rd700.frames[-1].t))
chk("旧帧产生≥2个压缩分块", len(_rec700._frame_chunks) >= 2,
    str(len(_rec700._frame_chunks)))

_rec80, _rd80 = _run_replay(80)
chk("80帧残余批也全量（保存前flush）",
    len(_rd80.frames) == 80 and _rd80.frames[79].extra.get("i") == 79,
    "n=%d" % len(_rd80.frames))

# ============================================================ 9. 视口矩形统一 / 分界线
sec("viewport_rect_for 统一到 2×2 象限（修 P3/P4 坐标错位）")
from zombie_pkg.mix_players import PlayerRegistryMixin  # noqa: E402


class _VRStub(object):
    pass


_vr = _VRStub()
_vr.scaled_width = 1280
_vr.scaled_height = 720
_pvr_calls = []


def _slot_i_stub(pl):
    return {"P1": 0, "P2": 1, "P3": 2, "P4": 3}.get(pl, 0)


def _pvr_stub(idx):
    _pvr_calls.append(idx)
    return {1: (0, 0, 640, 360), 2: (640, 0, 640, 360),
            3: (0, 360, 640, 360), 4: (640, 360, 640, 360)}[idx]


_vr._slot_i = _slot_i_stub
_vr.player_view_rect = _pvr_stub
chk("P1 0-based→槽号1 左上",
    PlayerRegistryMixin.viewport_rect_for(_vr, "P1") == (0, 0, 640, 360))
chk("P3→左下象限",
    PlayerRegistryMixin.viewport_rect_for(_vr, "P3") == (0, 360, 640, 360))
chk("P4→右下象限（槽号+1 不错位）",
    PlayerRegistryMixin.viewport_rect_for(_vr, "P4") == (640, 360, 640, 360)
    and _pvr_calls[-1] == 4)

# 取不到规范矩形时回退全屏，不抛异常
_vr.player_view_rect = lambda idx: (_ for _ in ()).throw(RuntimeError("x"))
_vr.registered_players = lambda: []
chk("规范矩形异常时兜底全屏",
    PlayerRegistryMixin.viewport_rect_for(_vr, "P3") == (0, 0, 1280, 720))

sec("分屏分界线/标签可绘制")
from renderer_pkg.draw_multiplayer import draw_separators  # noqa: E402

_surf = pygame.Surface((1280, 720))
_surf.fill((0, 0, 0))


class _SepGame(object):
    scale = 1
    scaled_width = 1280
    scaled_height = 720
    font_small = pygame.font.Font(None, 20)
    font = pygame.font.Font(None, 20)

    def view_layout_key(self):
        return "auto"


class _VP(object):
    def __init__(self, rect, label):
        self.rect = pygame.Rect(rect)
        self.label = label


class _SepRenderer(object):
    screen = _surf


_vps = [_VP((0, 0, 640, 360), "P1"), _VP((640, 0, 640, 360), "P2"),
        _VP((0, 360, 640, 360), "P3"), _VP((640, 360, 640, 360), "P4")]
draw_separators(_SepRenderer(), _SepGame(), _vps)
_px = _surf.get_at((640, 360))
chk("4人十字分界线中心有颜色",
    abs(_px[0] - 150) <= 35 and abs(_px[1] - 120) <= 35 and abs(_px[2] - 190) <= 35,
    str(tuple(_px)))
# 2 人竖线不异常
_surf2 = pygame.Surface((1280, 720))
_surf2.fill((0, 0, 0))
class _SepRenderer2(object):
    screen = _surf2
draw_separators(_SepRenderer2(), _SepGame(),
                [_VP((0, 0, 640, 720), "P1"), _VP((640, 0, 640, 720), "P2")])
chk("2人竖线绘制不异常", _surf2.get_at((640, 360))[0] > 100)

# ============================================================ 汇总
print("\n==================================================")
print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项:", ", ".join(FAILS))
sys.exit(1 if FAIL else 0)

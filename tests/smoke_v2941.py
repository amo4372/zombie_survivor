# -*- coding: utf-8 -*-
"""v2.9.41 回归：伪神难度/圈规则、乱码框、导弹警示框随视口。

覆盖：
1. 圈外扣血大幅下调（不再 3 秒必死）
2. 每次刷新必有 ≥1 绿色安全圈（灰圈变色遵循刷圈时定好的 plan）
3. 使徒处决圈不落在伪神领域圈内；漂移后也不再重叠（双向）
4. custom.ttf 无字形的字符（☢ ⚠ ✓ 🔒 ▶）已全部替换为可渲染字符
5. 伪神文字用中文字体（FontManager），中文不再豆腐块
6. 制导导弹警示框按当前绘制表面（视口）居中，分屏不再跑物理屏幕中线
7. 导弹落点预警圈不再每帧分配 (2r)^2 巨型 Surface
"""
import os, sys, math, random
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
import zombie_pkg.mix_falsegod as fg
import ui_pkg.skills_ui as _sk_ui

# ======================================================================
print("[1] 圈外帧伤：从 3 秒必死降到约 12.5% 最大生命")
_total = fg.OUTER_PCT * (fg.OUTER_DURATION / fg.OUTER_TICK)
check(fg.OUTER_PCT <= 0.03, f"每跳扣血 {fg.OUTER_PCT:.3f} <= 0.03")
check(_total <= 0.2, f"整段总扣血 {_total:.1%} <= 20%（旧版 180%）")
check(_total > 0.03, f"仍保留存在感 {_total:.1%} > 3%")
g = Game(); g.start_game(); g.state = GameState.PLAYING
g.player.hp = g.player.max_hp
g.falsegod = {"god": None, "apostles": [], "circles": [], "zones": [], "fx": [],
              "executions": [], "outer": {id(g.player): fg.OUTER_DURATION}, "cast_t": 99}
_hp0 = g.player.hp
for _ in range(int(fg.OUTER_DURATION / fg.OUTER_TICK) + 1):
    fg._update_outer_damage(g, g.falsegod, [p for p in g.registered_players() if p.alive], fg.OUTER_TICK)
_lost = (_hp0 - g.player.hp) / max(1.0, g.player.max_hp)
check(_lost < 0.25, f"实跑 {fg.OUTER_DURATION:.1f}s 只掉 {_lost:.1%} 最大生命（不会秒死）")
check(g.player.alive, "圈外罚站 3 秒依然活着")

# ======================================================================
print("[2] 每次刷新必出绿色安全圈")
g2 = Game(); g2.start_game(); g2.state = GameState.PLAYING
_fg = fg.summon_falsegod(g2, x=g2.player.x + 600, y=g2.player.y)
check(_fg is not None, "伪神+4 使徒成功召唤")
_no_green = 0
_samples = 0
for _cast in range(40):
    # 清空后直接走刷圈逻辑（把冷却压到 0）
    for _c in _fg["circles"]:
        _c["dead"] = True
    _fg["circles"] = []
    _fg["cast_t"] = 0.0
    random.seed(1000 + _cast)
    fg._update_god_circles(g2, _fg, _fg["god"], _fg["apostles"],
                          [p for p in g2.registered_players() if p.alive], 0.016)
    _batch = list(_fg["circles"])
    if not _batch:
        continue
    _samples += 1
    if not any(c.get("plan") == "green" for c in _batch):
        _no_green += 1
check(_samples >= 35, f"采样到 {_samples} 次刷圈")
check(_no_green == 0, f"40 次刷新里缺绿圈 {_no_green} 次（要求 0）")

# 灰圈变色必须遵循 plan
_batch = [c for c in _fg["circles"] if not c.get("exec")]
check(bool(_batch), "存在非处决圈可测变色")
if _batch:
    _c0 = _batch[0]
    _c0["plan"] = "green"
    # v2.9.43：灰→变色/结算的时长改为每圈随机（4.6~6.8s 内），
    # 断言要用这个圈自己的 gray 值，不能再写死 GOD_GRAY_TIME。
    _c0["t"] = float(_c0.get("gray", fg.GOD_GRAY_TIME)) + 0.01
    _c0["state"] = "gray"
    random.seed(7)
    _before = _c0["state"]
    fg._update_god_circles(g2, _fg, _fg["god"], _fg["apostles"], [], 0.001)
    check(_c0["state"] == "green", f"plan=green 的灰圈按时变绿（{_before} → {_c0['state']}）")

# ======================================================================
print("[3] 使徒处决圈不得落在伪神领域圈内")
g3 = Game(); g3.start_game(); g3.state = GameState.PLAYING
_fg3 = fg.summon_falsegod(g3, x=g3.player.x + 600, y=g3.player.y)
_pl = [p for p in g3.registered_players() if p.alive]
# 造一个大领域圈正好盖住玩家（处决圈本来就会画在玩家身上）
_fg3["circles"] = [{"x": _pl[0].x, "y": _pl[0].y, "r": 300.0, "t": 0.0,
                    "state": "green", "plan": "green", "vx": 0.0, "vy": 0.0, "exec": False}]
for _a in _fg3["apostles"]:
    _a._exe_cd = 0.0
_fg3["next_exec_t"] = 0.0
_fg3["zones"] = []
fg._update_apostle_zones(g3, _fg3, _fg3["apostles"], _pl, 0.016)
_zs = _fg3.get("zones", [])
check(len(_zs) <= 1, f"同时最多 1 个处决读条（实际 {len(_zs)}）")
for _z in _zs:
    _gd = math.hypot(_z["x"] - _pl[0].x, _z["y"] - _pl[0].y)
    _need = 300.0 + _z["r"] + fg.CIRCLE_CLEARANCE
    check(_gd >= _need - 1.0,
          f"处决圈被推到领域圈外（圈心距 {_gd:.0f} >= 需 {_need:.0f}）")
# 漂移 3 秒后仍不重叠
for _ in range(180):
    fg._update_apostle_zones(g3, _fg3, _fg3["apostles"], _pl, 0.016)
    fg._update_god_circles(g3, _fg3, _fg3["god"], _fg3["apostles"], _pl, 0.016)
_overlap = 0
for _z in _fg3.get("zones", []):
    for _c in _fg3.get("circles", []):
        if math.hypot(_z["x"] - _c["x"], _z["y"] - _c["y"]) < _z["r"] + _c["r"] - 1.0:
            _overlap += 1
check(_overlap == 0, f"漂移 3 秒后处决圈×领域圈重叠 {_overlap} 对（要求 0）")

# ======================================================================
print("[4] custom.ttf 无字形字符全部替换")
_fpath = os.path.join(ROOT, "assets", "fonts", "custom.ttf")
_font = pygame.font.Font(_fpath, 32)
_TOFU = (3, 20, 0, 24, 22)

def _is_tofu(ch):
    m = _font.metrics(ch)
    return bool(m) and m[0] is not None and tuple(m[0]) == _TOFU

_src_files = ["zombie_pkg/mix_skills.py", "zombie_pkg/mix_effects.py",
              "zombie_pkg/mix_falsegod.py", "zombie_pkg/mix_playing.py",
              "renderer_pkg/draw_play.py", "renderer_pkg/draw_ui.py",
              "ui_pkg/skills_ui.py"]
import ast as _ast
# 例外：这些字符只出现在 draw_ui 的 lstrip 去前缀链里（不参与渲染，
# 只是"万一更新日志用方框当项目符号"时的兜底剥离），换成别的字符反而不对。
_STRIP_ONLY = {"▢", "□"}
_bad = []
for _p in _src_files:
    _tree = _ast.parse(open(os.path.join(ROOT, _p), encoding="utf-8").read())
    for _node in _ast.walk(_tree):
        if isinstance(_node, _ast.Constant) and isinstance(_node.value, str):
            for _ch in _node.value:
                if ord(_ch) > 127 and _ch not in _STRIP_ONLY and _is_tofu(_ch):
                    _bad.append((_p, _ch, _node.value[:24]))
check(not _bad, f"源码字符串里无豆腐块字符（发现 {_bad[:3]}）")
check(not _is_tofu("☢") and not _is_tofu("🔒"),
      "自检：☢ / 🔒 在 custom.ttf 中已有真实字形（v2.9.42 起补字）")
check(not _is_tofu("※") and not _is_tofu("√") and not _is_tofu("【"), "替换字符 ※ √ 【 有真实字形")

# ======================================================================
print("[5] 伪神文字改用中文字体")
_tf = fg._font(14)
check(_tf is not None, "伪神 _font() 返回可用字体")
_srf = _tf.render("使徒 4/4（抗性 100%）", True, (255, 255, 255))
check(_srf.get_width() > 40, f"中文可渲染（宽 {_srf.get_width()}px）")
_srf2 = _tf.render("处决", True, (255, 255, 255))
check(_srf2.get_width() > 10, "「处决」不再是豆腐块")
_src = open(os.path.join(ROOT, "zombie_pkg/mix_falsegod.py"), encoding="utf-8").read()
check("from ui_pkg.base import FontManager" in _src,
      "伪神模块优先用 FontManager 加载中文字体")
_seg = _src.split("def _text(")[1][:400]
check("_font(size)" in _seg and "Font(None" not in _seg,
      "_text() 走 _font()（默认西文字体只剩兜底路径，不在主路径上）")
check('"伪 神 降 临"' not in _src and '"处 决"' not in _src, "伪神文字里没有汉字间空格")

# ======================================================================
print("[6] 制导导弹警示框随视口（分屏不跑物理中线）")
g6 = Game(); g6.start_game(); g6.state = GameState.PLAYING
g6.missile_broadcast = {"text": "制导导弹来袭！", "timer": 5.0, "nuke": False}
_full = pygame.Surface((1280, 720))
_renderer = g6.renderer
_orig = _renderer.screen
try:
    # 模拟 P2 视口：右半屏 subsurface（局部 0..640）
    _renderer.screen = _full.subsurface(pygame.Rect(640, 0, 640, 720))
    _renderer._draw_playing_core(g6.player2 or g6.player, g6.camera_for(g6.player2 or g6.player),
                                 viewport_x=640, aim_owner="P2")
    _hit_right = 0
    _hit_left = 0
    for _x in range(0, 1280, 4):
        for _y in range(40, 140, 4):
            _r, _gg, _b, _a = _full.get_at((_x, _y))
            if _r > 90 and _gg < 60 and _b < 60:
                if _x >= 640:
                    _hit_right += 1
                else:
                    _hit_left += 1
    check(_hit_right > 0, f"P2 视口内出现警示框（右半屏命中 {_hit_right}）")
    check(_hit_left == 0, f"警示框没有漏到 P1 半屏（左半屏命中 {_hit_left}）")
finally:
    _renderer.screen = _orig

# ======================================================================
print("[7] 导弹落点预警圈不再分配巨型 Surface")
_scr = pygame.Surface((1280, 720), pygame.SRCALPHA)
_ret = _sk_ui._ring_fill(_scr, (255, 60, 60), 640, 360, 1500, 50)
check(_ret is False, "半径 1500（>2048/2）走描边降级，不分配 Surface")
import time as _time
_t0 = _time.time()
for _ in range(5):
    _sk_ui._ring_fill(_scr, (255, 60, 60), 640, 360, 1500, 50)
_dt = (_time.time() - _t0) * 1000
check(_dt < 60, f"5 次超大落点圈 {_dt:.1f}ms（旧版每帧分配 ~36MB）")

print()
print(f"v2.9.41 结果：{PASS} 通过 / {FAIL} 失败")
sys.exit(0 if FAIL == 0 else 1)
# -*- coding: utf-8 -*-
"""v2.20.2 冒烟测试

覆盖本轮四件事：
A) 设置页版式：8 个选项 + 返回按钮互不重叠、都在 16:9 内容区内、滑块与按钮列对齐
B) 按键映射页：底部按钮是标准 Button（触屏可用）、触屏点「返回设置」能回到设置页、
   安卓返回键（K_AC_BACK）能退出、等待按键状态下返回键=取消
C) 扫掠判定：弑星者级别的高速弹（96px/帧）能打爆向某追踪弹；
   游隼蜂群撞目标 / 被打落、猎隼巡航弹被打落也走线段判定
D) 安卓窗口高度：启动器关闭 decor-fits + 全屏重建（不再出现"多出一条"）
"""
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from config import GameState, WeaponType  # noqa: E402
from game import Game  # noqa: E402
import keybind  # noqa: E402
from weapons import Weapon, Projectile  # noqa: E402
from zombie_pkg.sweep import (segment_point_dist, segment_circle_hit,  # noqa: E402
                              swept_hit_circle)

PASS = 0
FAIL = 0


def check(name, cond=True, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok  " + name)
    else:
        FAIL += 1
        print("  FAIL " + name + (" | " + str(extra) if extra else ""))


# ============ A. 设置页版式 ============
print("\n[A] 设置页版式")
g = Game()
g.state = GameState.SETTINGS
g.draw()
_btns = g.settings_buttons
_rects = [b.get_scaled_rect(g.scale) for b in _btns]
check("仍是 8 个选项（7 项 + 返回）", len(_btns) == 8, len(_btns))
_overlap = []
for _i in range(len(_rects)):
    for _j in range(_i + 1, len(_rects)):
        if _rects[_i].colliderect(_rects[_j]):
            _overlap.append((_btns[_i].text, _btns[_j].text))
check("按钮之间没有重叠（旧版返回压在 HUD布局 上）", not _overlap, _overlap)
_sw, _sh = g.screen.get_size()
check("所有按钮都在屏内", all(0 <= r.top and r.bottom <= _sh and 0 <= r.left
                          and r.right <= _sw for r in _rects),
      [(b.text, r) for b, r in zip(_btns, _rects) if r.bottom > _sh])
_gaps = [round((_rects[i + 1].top - _rects[i].bottom) / max(g.scale, 1e-6)) for i in range(len(_rects) - 1)]
check("相邻按钮有可见间隙（≥4 逻辑像素）", all(gp >= 4 for gp in _gaps), _gaps)
check("返回按钮与上一项间隙更大（单独成块）", _gaps[-1] > max(_gaps[:-1]), _gaps)
_sl = g.settings_sliders
check("两个音量滑块", len(_sl) == 2)
_slr = [s.get_scaled_rect(g.scale) for s in _sl]
check("滑块不压第一个按钮", _slr[1].bottom < _rects[0].top,
      (_slr[1].bottom, _rects[0].top))
check("滑块横向与按钮列大体对齐（中心差 ≤ 20% 按钮宽）",
      abs(_slr[0].centerx - _rects[0].centerx) <= _rects[0].w * 0.2,
      (_slr[0].centerx, _rects[0].centerx))
check("设置页整页可渲染", True)

# ============ B. 按键映射页 ============
print("\n[B] 按键映射页")
g.state = GameState.KEYMAP
g.keymap_await = None
g.draw()
_km = getattr(g, "keymap_btns", [])
check("底部有两个按钮", len(_km) == 2, len(_km))
check("按钮是标准 Button（自带触控 + 去抖）",
      all(hasattr(b, "touch_pressed") and hasattr(b, "update") for b in _km))
_kmr = [b.get_scaled_rect(g.scale) for b in _km]
check("两个按钮不重叠", not _kmr[0].colliderect(_kmr[1]))
check("按钮都在屏内（旧版在部分分辨率下被裁掉）",
      all(r.bottom <= _sh and r.left >= 0 and r.right <= _sw for r in _kmr), _kmr)
check("按钮没有和 12 行动作撞在一起", all(r.top > 12 * 40 * g.scale for r in _kmr))

# 触屏：down + up 点「返回设置」→ 回到 SETTINGS
_center = _kmr[1].center
g.touch_events = [{"type": "down", "pos": _center, "id": 7}]
g.draw()
g.touch_events = [{"type": "up", "pos": _center, "id": 7}]
g.draw()
check("触屏点「返回设置」能回到设置页", g.state == GameState.SETTINGS, g.state)

# 触屏：点「恢复默认」
keybind.set_binding("skill", pygame.K_f)
g.state = GameState.KEYMAP
g.keymap_await = None
g.touch_events = []
g.draw()
_c0 = _km[0].get_scaled_rect(g.scale).center
g.touch_events = [{"type": "down", "pos": _c0, "id": 8}]
g.draw()
g.touch_events = [{"type": "up", "pos": _c0, "id": 8}]
g.draw()
check("触屏点「恢复默认」把键位还原", keybind.get("skill") == pygame.K_g,
      keybind.key_name(keybind.get("skill")))

# 安卓返回键
if hasattr(pygame, "K_AC_BACK"):
    g.state = GameState.KEYMAP
    g.keymap_await = None
    g._handle_keydown(pygame.K_AC_BACK)
    check("安卓返回键：KEYMAP → SETTINGS", g.state == GameState.SETTINGS, g.state)
    g._handle_keydown(pygame.K_AC_BACK)
    check("安卓返回键：SETTINGS → MENU", g.state == GameState.MENU, g.state)
    g.state = GameState.KEYMAP
    g.keymap_await = "skill"
    g._handle_keydown(pygame.K_AC_BACK)
    check("等待按键时返回键=取消（不绑定）",
          g.keymap_await is None and keybind.get("skill") == pygame.K_g)
    g.state = GameState.KEYMAP
    g.keymap_await = None
    g._handle_keydown(pygame.K_f)
    check("返回键不会误绑成技能键", keybind.get("skill") == pygame.K_g)
else:
    print("  --  pygame 无 K_AC_BACK，跳过安卓返回键")

# ============ C. 扫掠判定 ============
print("\n[C] 扫掠判定")
check("点到线段距离", abs(segment_point_dist(0, 0, 100, 0, 50, 10) - 10) < 1e-6)
check("线段穿过圆", segment_circle_hit(0, 0, 100, 0, 50, 5, 8))
check("线段掠过圆外", not segment_circle_hit(0, 0, 100, 0, 50, 30, 8))
check("零长度线段退化为点判定", segment_circle_hit(5, 5, 5, 5, 5, 6, 2))
check("swept_hit_circle 带 pad", swept_hit_circle(0, 0, 100, 0, 50, 12, 4, pad=8))

g2 = Game()
g2.start_game()

# --- 弑星者（96px/帧）打爆向某追踪弹 ---
def make_seeker(x, y):
    return {"kind": "seeker", "x": float(x), "y": float(y), "t": 0.0, "delay": 0.0,
            "life": 7.0, "vx": 0.0, "vy": 0.0, "speed": 0.0, "turn": 0.0,
            "r": 10.0, "dmg": 10, "hit": set(), "color": (200, 60, 60)}


def make_shot(x, y, angle=0.0, speed=96.0, dmg=380):
    p = Projectile(x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                   dmg, 16000, (150, 240, 255), 7, 10)
    return p


_seek = make_seeker(g2.player.x + 300, g2.player.y)
g2.boss_hazards = [_seek]
_shot = make_shot(g2.player.x, g2.player.y)
g2.projectiles = [_shot]
_hit = False
for _ in range(8):
    for _p in list(g2.projectiles):
        _p.update(1 / 60)
        if g2._seeker_intercept_projectile(_p):
            _hit = True
            g2.projectiles.remove(_p)
            break
    if _hit:
        break
check("弑星者一枪穿过追踪弹 → 打爆", _hit and _seek.get("dead"), _seek.get("dead"))
check("打爆会出浮字", any("打爆" in str(getattr(t, "text", ""))
                          for t in getattr(g2, "floating_texts", [])))

# 点判定回归：把 prev 强制等于当前（旧版行为）会漏判 → 反证扫掠有用
# 把追踪弹放在两帧采样点的正中（96/2=48 > 18 判定半径）——旧的点判定必然漏，
# 扫掠必然命中，这条才是对原 bug 的真复现。
_seek2 = make_seeker(g2.player.x + 348, g2.player.y)
g2.boss_hazards = [_seek2]
_p2 = make_shot(g2.player.x, g2.player.y)
_old_style_miss = True
for _ in range(4):
    _p2.update(1 / 60)
    _px, _py = _p2.prev_x, _p2.prev_y
    if math.hypot(_px - _seek2["x"], _py - _seek2["y"]) <= 18:
        _old_style_miss = False
    if math.hypot(_p2.x - _seek2["x"], _p2.y - _seek2["y"]) <= 18:
        _old_style_miss = False
check("旧的点判定确实会整颗穿过去（复现原 bug）", _old_style_miss)

# 打偏了不该爆
_seek3 = make_seeker(g2.player.x + 300, g2.player.y)
g2.boss_hazards = [_seek3]
_p3 = make_shot(g2.player.x, g2.player.y, angle=math.radians(20))
g2.projectiles = [_p3]
for _ in range(8):
    _p3.update(1 / 60)
    g2._seeker_intercept_projectile(_p3)
check("打偏不会误爆", not _seek3.get("dead"))

# 轨道炮激光（本体不动）也能打爆
_seek4 = make_seeker(g2.player.x + 250, g2.player.y)
g2.boss_hazards = [_seek4]
_laser = Projectile(g2.player.x, g2.player.y, 0, 0, 1, 16000, (200, 120, 255),
                    15, 99, is_laser=True, laser_width=25, laser_duration=3.0,
                    laser_angle=0.0)
check("轨道炮激光束扫过追踪弹 → 打爆",
      g2._seeker_intercept_projectile(_laser) and _seek4.get("dead"))

# 世界坐标 0.0 的边界（不能被 `or` 兜底吃掉）
_seek5 = make_seeker(50.0, 0.0)
g2.boss_hazards = [_seek5]
_p5 = Projectile(0.0, 0.0, 96.0, 0.0, 380, 16000, (150, 240, 255), 7, 10)
_p5.prev_x, _p5.prev_y = 0.0, 0.0
g2.projectiles = [_p5]
_ok5 = False
for _ in range(4):
    _p5.update(1 / 60)
    if g2._seeker_intercept_projectile(_p5):
        _ok5 = True
        break
check("坐标 0.0 处不因 or 兜底而漏判", _ok5 and _seek5.get("dead"))

# --- 游隼蜂群：一帧跨过目标也要炸 ---
from zombie_pkg.sweep import swept_hit_circle as _shc
check("无人机 520px/s 单帧 26px 也能扫到 22px 目标",
      _shc(0, 0, 26, 0, 13, 18, 22))

from entities_pkg.enemy import Enemy  # noqa: E402
_e = Enemy(g2.player.x + 400, g2.player.y, "ZOMBIE_NORMAL", 1)
g2.enemies = [_e]
_drones = [{"x": _e.x - 60, "y": _e.y, "angle": 0.0, "speed": 520.0,
            "turn": 5.2, "hp": 12.0, "max_hp": 12.0, "target": _e,
            "acquire_t": 0.0, "trail_t": 0.0, "delay": 0.0, "life": 7.0,
            "seek": 600.0, "alive": True, "radius": 110.0, "damage": 180.0,
            "owner": g2.player, "team": 0, "color": (255, 160, 90)}]
g2.drone_swarm = _drones
g2._update_drones(0.2)   # 低帧率：一帧走 104px，旧点判定会从身侧穿过
_sw = getattr(g2, "drone_swarm", [])
check("游隼蜂群一帧跨过目标也会起爆（扫掠）",
      (not _sw) or (not _sw[0].get("alive", True)), _sw)

# ============ D. 安卓窗口高度 ============
print("\n[D] 安卓窗口高度")
_java = open(os.path.join(os.path.dirname(ROOT), "zombie_launcher",
                          "app", "src", "main", "java", "com", "example",
                          "pythonandroid", "PythonSDLActivity.java"),
             encoding="utf-8").read()
check("Android 11+ 关闭 decor-fits（导航栏收起不再改变窗口尺寸）",
      "setDecorFitsSystemWindows(false)" in _java)
check("刘海屏按短边铺开（不留侧边黑条）", "LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES" in _java)
check("焦点回到前台会重新铺满窗口", "fillWindow()" in _java)
_gc = open(os.path.join(ROOT, "zombie_pkg", "game_core.py"), encoding="utf-8").read()
check("安卓 resize 不带 RESIZABLE 标记",
      'pygame.FULLSCREEN | pygame.DOUBLEBUF) if getattr(self, "is_android", False)'
      in _gc)

print("\nv2.20.2 冒烟：%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)

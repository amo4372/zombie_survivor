#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.12 内部分辨率缩放回归测试（无头 dummy，秒级）。

覆盖：
  * 物理鼠标坐标 -> 目标坐标的统一换算；
  * pygame.event.get/poll 对鼠标事件 pos/rel 的归一化，FINGER 归一化坐标不动；
  * flip 前把离屏目标放大到真实显示表面（不黑屏、尺寸正确）；
  * scale=1 时恒等透传；
  * GameCore._rebuild_render_target / _quality_internal_scale 的档位与尺寸；
  * 触控 FINGER 公式与鼠标换算在目标坐标系下一致（避免点按错位）。

运行：py -3.11 tests/test_render_scale.py
"""
import os
import sys
import types
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ZOMBIE_SKIP_UPDATE_CHECK", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

pygame.init()

import render_scale as rs  # noqa: E402
from zombie_pkg.game_core import GameCore  # noqa: E402

ok = 0
fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [PASS] {name}")
    else:
        fail += 1
        print(f"  [FAIL] {name} {detail}")


PHYS_W, PHYS_H = 960, 540
SCALE = 0.85
TW, TH = int(round(PHYS_W * SCALE)), int(round(PHYS_H * SCALE))  # 816 x 459

real = pygame.display.set_mode((PHYS_W, PHYS_H))
target = pygame.Surface((TW, TH)).convert()

print("== 1. 坐标换算 ==")
rs.configure(real, target, smooth=True)
check("缩放已启用", rs.is_enabled())
sx, sy = rs.scale_xy()
check("sx≈0.85", abs(sx - TW / PHYS_W) < 1e-6, f"{sx}")
check("sy≈0.85", abs(sy - TH / PHYS_H) < 1e-6, f"{sy}")
check("物理中心(480,270)->目标(408,230)",
      rs._to_target_pos((480, 270)) == (408, 230), str(rs._to_target_pos((480, 270))))
check("左上角(0,0)->(0,0)", rs._to_target_pos((0, 0)) == (0, 0))

print("== 2. mouse.get_pos / get_rel 包装 ==")
_orig_get = rs._ORIG["mouse_get_pos"]
_orig_rel = rs._ORIG["mouse_get_rel"]
try:
    rs._ORIG["mouse_get_pos"] = lambda *a, **k: (480, 270)
    check("pygame.mouse.get_pos 已缩放", pygame.mouse.get_pos() == (408, 230),
          str(pygame.mouse.get_pos()))
    rs._ORIG["mouse_get_rel"] = lambda *a, **k: (100, 40)
    check("pygame.mouse.get_rel 已缩放", pygame.mouse.get_rel() == (85, 34),
          str(pygame.mouse.get_rel()))
finally:
    rs._ORIG["mouse_get_pos"] = _orig_get
    rs._ORIG["mouse_get_rel"] = _orig_rel

print("== 3. 事件队列归一化（鼠标换算，FINGER 不动）==")
pygame.event.clear()
pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION,
                                      pos=(480, 270), rel=(100, 40), buttons=(0, 0, 0)))
pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                      pos=(100, 200), button=1))
pygame.event.post(pygame.event.Event(pygame.FINGERDOWN,
                                      x=0.5, y=0.5, finger_id=1))
evs = pygame.event.get()
_mm = next((e for e in evs if e.type == pygame.MOUSEMOTION), None)
_md = next((e for e in evs if e.type == pygame.MOUSEBUTTONDOWN), None)
_fd = next((e for e in evs if e.type == pygame.FINGERDOWN), None)
check("MOUSEMOTION.pos 缩放", _mm is not None and _mm.pos == (408, 230),
      str(None if _mm is None else _mm.pos))
check("MOUSEMOTION.rel 缩放", _mm is not None and _mm.rel == (85, 34),
      str(None if _mm is None else _mm.rel))
check("MOUSEBUTTONDOWN.pos 缩放", _md is not None and _md.pos == (85, 170),
      str(None if _md is None else _md.pos))
check("FINGER.x/y 保持归一化 0.5", _fd is not None and abs(_fd.x - 0.5) < 1e-9 and abs(_fd.y - 0.5) < 1e-9,
      str(None if _fd is None else (_fd.x, _fd.y)))

print("== 4. flip 前放大到真实表面 ==")
target.fill((255, 0, 0))
pygame.display.flip()  # 被包装：target -> real(smoothscale) -> 原 flip
px = real.get_at((120, 120))
check("放大后真实表面为目标的红色", px[0] > 200 and px[1] < 60 and px[2] < 60, str(tuple(px)))

print("== 5. scale=1 恒等透传 ==")
rs.configure(real, None)
check("configure(None) 后关闭缩放", not rs.is_enabled())
rs._ORIG["mouse_get_pos"] = lambda *a, **k: (480, 270)
try:
    check("关闭后 mouse.get_pos 原样返回", pygame.mouse.get_pos() == (480, 270))
finally:
    rs._ORIG["mouse_get_pos"] = _orig_get
# 真实表面尺寸未被破坏
check("真实显示表面尺寸不变", real.get_size() == (PHYS_W, PHYS_H))

print("== 6. GameCore 档位映射 ==")
def _fake(android, q):
    return SimpleNamespace(is_android=android,
                           config=SimpleNamespace(graphics_quality=q))

check("PC 任意档=1.0", GameCore._quality_internal_scale(_fake(False, "quality")) == 1.0)
check("安卓 performance=0.70", GameCore._quality_internal_scale(_fake(True, "performance")) == 0.70)
check("安卓 balanced=0.85", GameCore._quality_internal_scale(_fake(True, "balanced")) == 0.85)
check("安卓 quality=1.0", GameCore._quality_internal_scale(_fake(True, "quality")) == 1.0)
os.environ["ZOMBIE_RENDER_SCALE"] = "0.66"
try:
    check("环境变量强制 0.66", GameCore._quality_internal_scale(_fake(True, "balanced")) == 0.66)
finally:
    del os.environ["ZOMBIE_RENDER_SCALE"]

print("== 7. GameCore._rebuild_render_target 尺寸与坐标 ==")
def _fake_game(scale, q="balanced"):
    g = SimpleNamespace(
        _display_surface=real,
        _render_scale=scale,
        _render_target=None,
        config=SimpleNamespace(graphics_quality=q),
        renderer=None,
        lighting=None,
    )
    g._update_scale = types.MethodType(GameCore._update_scale, g)
    g._sync_camera_viewports = lambda: None
    return g

g = _fake_game(0.85)
t = GameCore._rebuild_render_target(g)
check("重建后 screen=离屏目标", g.screen is t and t is not real)
check("目标尺寸 816x459", t.get_size() == (TW, TH), str(t.get_size()))
check("scaled_width=816", g.scaled_width == TW, str(g.scaled_width))
check("scaled_height=459", g.scaled_height == TH, str(g.scaled_height))
check("缩放层已启用", rs.is_enabled())
# 触控一致性：FINGER x=0.5 乘 scaled_width，应等于物理中心经鼠标换算的目标坐标
finger_x = 0.5 * g.scaled_width
mouse_x = rs._to_target_pos((PHYS_W // 2, PHYS_H // 2))[0]
check("触控中心与鼠标中心目标坐标一致", abs(finger_x - mouse_x) <= 1,
      f"{finger_x} vs {mouse_x}")

# 切回 1.0（质量档/PC）：直接用真实表面，关闭缩放
g2 = _fake_game(1.0, q="quality")
t2 = GameCore._rebuild_render_target(g2)
check("scale=1 时 screen=真实表面", t2 is real and g2.screen is real)
check("scale=1 时关闭缩放层", not rs.is_enabled())
check("scale=1 时 scaled_width=物理宽", g2.scaled_width == PHYS_W)

# 还原全局缩放层，避免污染同进程后续测试
rs.configure(real, None)

print(f"\n== 结果: {ok} 项通过, {fail} 项失败 ==")
pygame.quit()
sys.exit(1 if fail else 0)

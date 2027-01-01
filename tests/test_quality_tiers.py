#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.12 画质档 / 光照黑屏回归测试（无头 dummy，秒级，不启动完整 Game）。

复现并锁死的 bug：quality 档 CPU 回退用
``pygame.transform.smoothscale(dark, size, screen)`` 直接把带 alpha 的黑层
写进无 alpha 的显示表面，alpha 被丢弃、RGB 恒 0 → 整屏不透明黑。

运行：py -3.11 tests/test_quality_tiers.py
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

pygame.init()

from lighting import LightingSystem  # noqa: E402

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


class _Player:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.alive = True
        self.downed = False
        self.aim_angle = 0.0


BG = (40, 180, 60)


def _new_screen(w=960, h=540):
    scr = pygame.display.set_mode((w, h))
    scr.fill(BG)
    return scr


def _render_cpu(ls, scr, w, h, player=None, viewport_x=0):
    """强制走 CPU 回退，确保即使装了 moderngl 也验证黑屏修复。"""
    ls._gl = None
    ls.render(scr, 0, 0, 1.0,
              player=player or _Player(w / 2, h / 2),
              enemies=[], projectiles=[], viewport_x=viewport_x)


print("== 1. 三档开关与降采样 ==")
for q, enabled, rs_pc in [("performance", False, 2),
                          ("balanced", True, 2),
                          ("quality", True, 2)]:
    ls = LightingSystem(960, 540, q, is_android=False)
    check(f"{q}: enabled={enabled}", ls.enabled is enabled, f"got {ls.enabled}")
    check(f"{q}: PC rs={rs_pc}", ls._render_scale == rs_pc, f"got {ls._render_scale}")
    check(f"{q}: 放大算法标志存在", hasattr(ls, "_upscale_smooth"))

ls_a = LightingSystem(960, 540, "balanced", is_android=True)
check("balanced 安卓 rs=3（更激进降采样）", ls_a._render_scale == 3,
      f"got {ls_a._render_scale}")
check("quality 安卓仍 rs=2",
      LightingSystem(960, 540, "quality", is_android=True)._render_scale == 2)
check("performance 安卓关闭光照",
      LightingSystem(960, 540, "performance", is_android=True).enabled is False)

print("== 2. performance 不改动画面 ==")
scr = _new_screen()
ls = LightingSystem(960, 540, "performance")
_render_cpu(ls, scr, 960, 540)
check("performance 渲染后像素保持背景色",
      tuple(scr.get_at((480, 270)))[:3] == BG,
      str(tuple(scr.get_at((480, 270)))))

print("== 3. balanced / quality 不得整屏纯黑，且玩家处更亮 ==")
for q in ("balanced", "quality"):
    scr = _new_screen()
    ls = LightingSystem(960, 540, q)
    _render_cpu(ls, scr, 960, 540)
    center = scr.get_at((480, 270))
    far = scr.get_at((480, 8))
    corner = scr.get_at((8, 8))
    # 关键回归：任何采样点都不能是不透明纯黑（旧 bug 全屏 0,0,0,255）
    check(f"{q}: 中心非纯黑", center[:3] != (0, 0, 0), str(tuple(center)))
    check(f"{q}: 远处非纯黑", far[:3] != (0, 0, 0), str(tuple(far)))
    check(f"{q}: 角落非纯黑", corner[:3] != (0, 0, 0), str(tuple(corner)))
    # 远处仍有背景绿（被压暗但不是黑）
    check(f"{q}: 远处保留绿色分量(g>40)", far[1] > 40, str(tuple(far)))
    # 玩家光源挖洞：中心应比远处亮（绿色通道更大）
    check(f"{q}: 玩家中心比远处亮", center[1] > far[1] + 10,
          f"center={tuple(center)} far={tuple(far)}")
    # 放大目标为 SRCALPHA 且尺寸正确、被复用
    up = getattr(ls, "_up_surface", None)
    check(f"{q}: 全屏放大目标已缓存且尺寸匹配",
          up is not None and up.get_size() == (960, 540) and up.get_flags() & pygame.SRCALPHA,
          str(None if up is None else (up.get_size(), up.get_flags())))
    _up_id = id(up)
    _render_cpu(ls, scr, 960, 540)
    check(f"{q}: 第二帧复用同一放大目标（不每帧分配）",
          getattr(ls, "_up_surface", None) is not None and id(ls._up_surface) == _up_id)

print("== 4. 分屏 subsurface（半屏视口）不黑屏、不越界 ==")
scr = _new_screen(960, 540)
sub = scr.subsurface(pygame.Rect(0, 0, 480, 540))
ls = LightingSystem(960, 540, "quality")
ls.resize(480, 540)
try:
    _render_cpu(ls, sub, 480, 540, player=_Player(240, 270))
    ok_sub = True
except Exception as e:  # noqa: BLE001
    ok_sub = False
    print("    subsurface 异常:", repr(e))
check("半屏 subsurface 渲染不抛异常", ok_sub)
px = sub.get_at((240, 270))
check("半屏中心非纯黑", px[:3] != (0, 0, 0), str(tuple(px)))
check("半屏放大目标尺寸=视口", ls._up_surface.get_size() == (480, 540),
      str(ls._up_surface.get_size()))

print("== 5. 切档即时生效且旧放大缓存失效 ==")
scr = _new_screen()
ls = LightingSystem(960, 540, "quality")
_render_cpu(ls, scr, 960, 540)
check("quality 初始启用", ls.enabled is True)
ls.set_quality("performance")
check("切 performance 后关闭", ls.enabled is False and ls._up_surface is None)
ls.set_quality("balanced", is_android=True)
check("切 balanced(安卓) 启用且 rs=3", ls.enabled is True and ls._render_scale == 3)
_render_cpu(ls, scr, 960, 540)
check("切档后按新尺寸重建放大目标", ls._up_surface.get_size() == (960, 540))

print(f"\n== 结果: {ok} 项通过, {fail} 项失败 ==")
pygame.quit()
sys.exit(1 if fail else 0)

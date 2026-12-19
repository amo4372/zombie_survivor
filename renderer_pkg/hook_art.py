# -*- coding: utf-8 -*-
"""钩爪美术（v2.16.4）

绳索与钩爪头的统一画法。三处共用同一套画法，避免"一样的技能长得不一样"：

* `entities_pkg/gear.py`  —— 玩家的钩爪牵引技能（瞄准/飞行/命中/自我拉拽）
* `zombie_pkg/mix_a150.py` —— A-150 的猎钩（飞行/被勾/牵引）
* `renderer_pkg/draw_play.py` —— 玩家被勾住时的 QTE 绳索（钩爪头挂在玩家身上）

要点：
1. 绳索永远是「双线」：深色底 + 亮色面，任何地面颜色上都看得清。
2. 钩爪头是「三爪钩」而不是一个圆点：钩身圆环 + 三根向前的爪尖 + 爪尖高光。
   玩家一眼就能看出绳子那头有东西，而不是一根凭空出现的线。
3. 钩爪头的朝向永远是「绳子拉紧的方向」，被拉的人和拉的人都看得懂谁在拽谁。
"""

import math

_EDGE_DARK = (26, 30, 36)
_EDGE_MID = (70, 76, 84)
_STEEL = (208, 214, 222)
_STEEL_HI = (246, 250, 255)


def _pts_ok(*pts):
    for p in pts:
        if p is None or len(p) < 2:
            return False
    return True


def draw_rope(screen, ax, ay, bx, by, scale=1.0, taut=False, color=None):
    """画一根绳子：从 (ax, ay) 到 (bx, by)。

    taut=True 表示绳子已经吃劲（命中/牵引中），画得更粗更亮。
    """
    if not _pts_ok((ax, ay), (bx, by)):
        return
    try:
        import pygame
    except Exception:
        return
    base_w = max(2, int((4 if taut else 3) * scale))
    core_w = max(1, int((2 if taut else 1) * scale))
    mid = color or _EDGE_MID
    try:
        pygame.draw.line(screen, _EDGE_DARK, (int(ax), int(ay)), (int(bx), int(by)), base_w + max(1, int(scale)))
        pygame.draw.line(screen, mid, (int(ax), int(ay)), (int(bx), int(by)), base_w)
        pygame.draw.line(screen, _STEEL, (int(ax), int(ay)), (int(bx), int(by)), core_w)
    except Exception:
        pass


def draw_hook_head(screen, x, y, angle, scale=1.0, taut=False, scythe=False,
                   size=None, glow=True, tint=None):
    """画钩爪头：钩身圆环 + 三根爪尖，朝向 angle（弧度）。

    taut    —— 已吃劲（更大、更亮，带一点红色警示环）
    scythe  —— 巨镰钩（红色钩身）
    size    —— 覆盖爪体半径（世界像素，未乘 scale）
    """
    try:
        import pygame
    except Exception:
        return
    try:
        x, y = int(x), int(y)
        r = float(size if size is not None else (13.0 if taut else 11.0)) * scale
        r = max(4.0, r)
        ang = float(angle or 0.0)
        body = tint or (_STEEL if not scythe else (228, 96, 104))
        # 钩身：两层圆环做出金属厚度
        pygame.draw.circle(screen, _EDGE_DARK, (x, y), int(r))
        pygame.draw.circle(screen, body, (x, y), int(r * 0.72))
        if taut and glow:
            pygame.draw.circle(screen, (255, 120, 110), (x, y), int(r), max(1, int(1.5 * scale)))
        # 三根爪尖：一根正前 + 两根左右后掠
        claw = r * (2.0 if taut else 1.75)
        for i, spread in enumerate((0.0, 0.85, -0.85)):
            a = ang + spread
            tipx = x + math.cos(a) * claw
            tipy = y + math.sin(a) * claw
            pygame.draw.line(screen, _EDGE_DARK, (x, y), (tipx, tipy), max(3, int(3.6 * scale)))
            pygame.draw.line(screen, body, (x, y), (tipx, tipy), max(2, int(2.0 * scale)))
            # 爪尖倒钩：往外侧折一点
            hook_dir = a + (0.9 if spread >= 0 else -0.9)
            hx = tipx + math.cos(hook_dir) * r * 0.45
            hy = tipy + math.sin(hook_dir) * r * 0.45
            pygame.draw.line(screen, _STEEL_HI, (tipx, tipy), (hx, hy), max(1, int(1.4 * scale)))
        # 中心高光
        pygame.draw.circle(screen, _STEEL_HI, (x, y), max(1, int(r * 0.28)))
    except Exception:
        pass


def draw_hook(screen, ax, ay, bx, by, scale=1.0, taut=False, scythe=False,
              size=None, color=None, head=True):
    """绳子 + 钩爪头（钩爪头挂 (bx, by) 那一端）。"""
    draw_rope(screen, ax, ay, bx, by, scale=scale, taut=taut, color=color)
    if head:
        try:
            ang = math.atan2(by - ay, bx - ax)
        except Exception:
            ang = 0.0
        draw_hook_head(screen, bx, by, ang, scale=scale, taut=taut,
                       scythe=scythe, size=size)

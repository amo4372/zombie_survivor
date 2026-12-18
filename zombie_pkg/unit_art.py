# -*- coding: utf-8 -*-
"""v2.16.1 统一"圆形单位"画法

游戏里所有单位都是一颗圆：感染者是带图标的圆，玩家是圆，机炮是圆。
新加的士兵如果画成椭圆躯干，会立刻显得像另一个游戏贴进来的。
所以步兵统一走这套画法：**圆 + 盔沿弧 + 步枪线 + 枪口焰**，
轮廓不变，只靠细节区分兵种。
"""

import math

import pygame


def _lum(color, k, add=0):
    try:
        base = tuple(int(v) for v in tuple(color)[:3])
    except Exception:
        base = (120, 140, 120)
    return tuple(max(0, min(255, int(c * k) + add)) for c in base)


def draw_infantry(screen, x, y, r, color, angle, scale=1.0,
                  officer=False, heavy=False, special=False,
                  sniper_aim=False, flash=0.0, outline=True):
    """画一名"圆形"士兵（与僵尸/玩家同一视觉语言）

    x/y: 屏幕坐标圆心；r: 半径（像素）
    color: 阵营基色；angle: 面朝方向（弧度）
    """
    r = max(3, int(r))
    base = _lum(color, 1.0)
    dark = _lum(color, 0.55)
    light = _lum(color, 1.28, 16)
    ux, uy = math.cos(angle), math.sin(angle)

    # 身体：一颗圆（和感染者完全同一轮廓）
    pygame.draw.circle(screen, dark, (x, y), r + max(1, int(1.5 * scale)))
    pygame.draw.circle(screen, base, (x, y), r)

    # 战术背心：一条横带（低对比，远看仍是圆）
    if r >= 7:
        pygame.draw.line(screen, dark, (x - int(r * 0.72), y + int(r * 0.22)),
                         (x + int(r * 0.72), y + int(r * 0.22)), max(1, int(1.6 * scale)))

    # 钢盔：只画上半个弧（不改变圆的外形，像帽檐）
    if r >= 4:
        rect = pygame.Rect(x - r, y - r, r * 2, r * 2)
        pygame.draw.arc(screen, light, rect, math.radians(18), math.radians(162),
                        max(2, int(r * 0.42)))
        pygame.draw.arc(screen, dark, rect, math.radians(12), math.radians(168),
                        max(1, int(r * 0.16)))
    # 军官：盔沿上加一枚小金点
    if officer:
        pygame.draw.circle(screen, (255, 214, 96), (x, y - r), max(1, int(2.2 * scale)))
    # 特种兵：青色的面罩反光
    if special:
        pygame.draw.line(screen, (150, 240, 225),
                         (x - int(r * 0.5), y - int(r * 0.18)),
                         (x + int(r * 0.5), y - int(r * 0.18)), max(1, int(1.8 * scale)))

    # 步枪：从圆心朝面朝方向伸出
    gun_len = r * (2.15 if heavy else 1.85)
    gx = x + int(ux * gun_len)
    gy = y + int(uy * gun_len)
    pygame.draw.line(screen, (36, 38, 44), (x, y), (gx, gy),
                     max(2, int((3.4 if heavy else 2.4) * scale)))
    if heavy:
        # 弹链箱：贴在圆心后侧，仍不破坏圆形轮廓
        bx = x + int(-ux * r * 0.95)
        by = y + int(-uy * r * 0.95)
        pygame.draw.circle(screen, (62, 56, 46), (bx, by), max(2, int(r * 0.42)))

    if sniper_aim:
        blink = int(200 + 55 * math.sin(pygame.time.get_ticks() / 90.0))
        pygame.draw.circle(screen, (blink, 44, 44), (gx, gy), max(1, int(2.2 * scale)))

    if flash > 0:
        fs = max(2, int(r * (0.55 if heavy else 0.45)))
        surf = pygame.Surface((fs * 4, fs * 4), pygame.SRCALPHA)
        pygame.draw.circle(surf, (255, 228, 150, 210), (fs * 2, fs * 2), fs * 2)
        pygame.draw.circle(surf, (255, 150, 60, 150), (fs * 2, fs * 2), fs)
        screen.blit(surf, (gx - fs * 2, gy - fs * 2))

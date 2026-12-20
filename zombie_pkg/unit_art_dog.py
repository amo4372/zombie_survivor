# -*- coding: utf-8 -*-
"""v2.19.0 军犬美术（预渲染 + 缓存）

画风仍然跟感染者/士兵/玩家是同一套「俯视圆润轮廓」语言：
一颗长圆的身子 + 圆脑袋 + 两只三角耳 + 一条会摆的尾巴 + 四条短腿。
不做写实毛发、不做贴图，纯色块 + 一条脊背暗线 —— 手机上体积极小。

**性能**：每条犬每帧只是「一张贴图 blit」。
帧图在第一次用到时按 (朝向档位, 步态, 尺寸档位, 配色) 生成一次，
之后永久复用（见 zombie_pkg/sprite_cache.py）。
"""

import math

import pygame

from zombie_pkg.sprite_cache import SpriteCache

# 8 个朝向档位（0 = 朝右）
ANGLE_STEPS = 8


def _shade(color, k, add=0):
    try:
        base = tuple(int(v) for v in tuple(color)[:3])
    except Exception:
        base = (196, 158, 96)
    return tuple(max(0, min(255, int(c * k) + add)) for c in base)


def _build_frame(size_px, gait, color, wounded=False):
    """在本地坐标（朝右）画一条犬，返回 SRCALPHA 贴图。

    俯视读法（v2.19.0 定稿）：**长圆身子 → 收窄的胸 → 深色脑袋 + 前伸口鼻
    → 向后倒的两只尖耳 → 细而翘的尾巴 → 身子两侧各两只短爪**。
    上一版把耳朵画成了深色大三角，远看像虫子的翅鞘；这一版耳朵缩小、贴在
    脑袋后侧，爪子改成圆钝的短椭圆，远看是一条趴着往前冲的狗。
    """
    r = max(6, int(size_px))
    pad = int(r * 1.0)
    w = int(r * 4.7) + pad * 2
    h = int(r * 3.2) + pad * 2
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    cx, cy = w // 2, h // 2

    base = _shade(color, 1.0)
    dark = _shade(color, 0.58)
    light = _shade(color, 1.28, 12)
    head_col = _shade(color, 0.86)
    if wounded:
        base = _shade(color, 0.84)
        dark = _shade(color, 0.46)
        light = _shade(color, 1.04)
        head_col = _shade(color, 0.68)

    _swing = 1.0 if gait else -1.0
    _hx, _hy = cx + int(r * 1.02), cy

    # ---- 影子（贴地，压在最下面）----
    pygame.draw.ellipse(surf, (0, 0, 0, 62),
                        (cx - int(r * 1.45), cy + int(r * 0.34),
                         int(r * 2.95), int(r * 0.72)))

    # ---- 尾巴：一条细的、向后上方翘的锥（不是粗楔子）----
    for _i in range(6):
        _t = _i / 5.0
        _tx = cx - int(r * (1.10 + 0.58 * _t))
        _ty = cy - int(r * (0.04 + 0.56 * _t)) - int(r * 0.10 * _swing * math.sin(_t * 3.1))
        _rad = max(2, int(r * (0.19 * (1.0 - 0.55 * _t))))
        pygame.draw.circle(surf, dark if _t > 0.30 else base, (_tx, _ty), _rad)

    # ---- 四肢：身子两侧各两只圆钝短爪（步态时前后错开）----
    for _lx, _phase in ((-0.64, True), (0.50, False)):
        for _sgn in (-1, 1):
            _dx = int(r * 0.12) * (1 if _phase else -1) * int(_swing)
            _px = cx + int(r * _lx) + _dx
            _py = cy + _sgn * int(r * 0.50)
            pygame.draw.ellipse(surf, dark, (_px - int(r * 0.17), _py - int(r * 0.20),
                                             int(r * 0.34), int(r * 0.40)))
            pygame.draw.ellipse(surf, light, (_px - int(r * 0.09), _py - int(r * 0.11),
                                              int(r * 0.18), int(r * 0.22)))

    # ---- 耳朵：画在脑袋下面（先画），贴着后脑向外斜的两只小尖耳 ----
    for _sgn in (-1, 1):
        _b = (_hx - int(r * 0.16), _hy + _sgn * int(r * 0.08))
        _tip = (_hx - int(r * 0.54), _hy + _sgn * int(r * 0.44))
        _side = (_hx + int(r * 0.04), _hy + _sgn * int(r * 0.36))
        pygame.draw.polygon(surf, dark, [_b, _tip, _side])
        pygame.draw.polygon(surf, head_col, [_b, _tip, _side], max(1, int(r * 0.06)))

    # ---- 身子：后胯略宽、胸前收窄的长圆 ----
    _body = pygame.Rect(cx - int(r * 1.28), cy - int(r * 0.59),
                        int(r * 2.30), int(r * 1.18))
    pygame.draw.ellipse(surf, base, _body)
    pygame.draw.ellipse(surf, dark, _body, max(1, int(r * 0.09)))
    pygame.draw.ellipse(surf, light, (cx - int(r * 1.02), cy - int(r * 0.40),
                                      int(r * 1.05), int(r * 0.80)))
    # 后胯（屁股比胸口宽：犬的剪影靠这一点区分头尾）
    pygame.draw.ellipse(surf, base, (cx - int(r * 1.30), cy - int(r * 0.70),
                                     int(r * 1.05), int(r * 1.40)))
    pygame.draw.ellipse(surf, dark, (cx - int(r * 1.30), cy - int(r * 0.70),
                                     int(r * 1.05), int(r * 1.40)), max(1, int(r * 0.06)))
    # 胸（脖子根）一节，把身子的前端收窄
    pygame.draw.ellipse(surf, base, (cx + int(r * 0.42), cy - int(r * 0.30),
                                     int(r * 0.82), int(r * 0.60)))
    pygame.draw.ellipse(surf, dark, (cx + int(r * 0.42), cy - int(r * 0.30),
                                     int(r * 0.82), int(r * 0.60)), max(1, int(r * 0.07)))
    # 脊背暗线：一眼看出朝向
    pygame.draw.line(surf, _shade(color, 0.80), (cx - int(r * 0.98), cy),
                     (cx + int(r * 0.62), cy), max(1, int(r * 0.10)))

    # ---- 脑袋 + 前伸口鼻 ----
    pygame.draw.circle(surf, head_col, (_hx, _hy), max(4, int(r * 0.54)))
    pygame.draw.circle(surf, dark, (_hx, _hy), max(4, int(r * 0.54)), max(1, int(r * 0.08)))
    _snout = pygame.Rect(_hx + int(r * 0.34), _hy - int(r * 0.17),
                         int(r * 0.52), int(r * 0.34))
    pygame.draw.ellipse(surf, head_col, _snout)
    pygame.draw.ellipse(surf, dark, _snout, max(1, int(r * 0.05)))
    pygame.draw.circle(surf, (30, 26, 24), (_snout.right - int(r * 0.05), _hy),
                       max(1, int(r * 0.10)))
    # 眼睛（俯视看到的两侧高光）
    for _sgn in (-1, 1):
        pygame.draw.circle(surf, (252, 248, 234),
                           (_hx + int(r * 0.08), _hy + _sgn * int(r * 0.30)),
                           max(1, int(r * 0.09)))

    # ---- 项圈（阵营识别色，系在脖子上）----
    pygame.draw.arc(surf, (58, 132, 92),
                    (cx + int(r * 0.56), cy - int(r * 0.34),
                     int(r * 0.34), int(r * 0.68)),
                    -1.35, 1.35, max(2, int(r * 0.16)))
    pygame.draw.circle(surf, (206, 236, 150), (cx + int(r * 0.60), cy),
                       max(1, int(r * 0.09)))

    return surf


def dog_frame(angle, gait, size_px, color=(196, 158, 96), wounded=False):
    """取一张已旋转好的军犬帧图（缓存）。"""
    try:
        _idx = int(round((float(angle) / (2 * math.pi)) * ANGLE_STEPS)) % ANGLE_STEPS
    except Exception:
        _idx = 0
    _sz = SpriteCache.size_key(size_px if size_px > 0 else 16)
    _col = tuple(int(c) for c in tuple(color)[:3])
    key = ("dog", _idx, 1 if gait else 0, _sz, _col, bool(wounded))

    def _make():
        raw = _build_frame(size_px, gait, color, wounded)
        deg = -_idx * (360.0 / ANGLE_STEPS)
        return pygame.transform.rotozoom(raw, deg, 1.0)

    return SpriteCache.surface(key, _make)


def draw_dog(screen, sx, sy, angle, size_px, color=(196, 158, 96),
             gait=True, wounded=False):
    """把军犬贴到屏幕上（一次 blit）。"""
    fr = dog_frame(angle, gait, size_px, color, wounded)
    if fr is None:
        return
    screen.blit(fr, (int(sx) - fr.get_width() // 2, int(sy) - fr.get_height() // 2))


def dog_hud_icon(size_px=14, color=(196, 158, 96)):
    """HUD 用的犬头小图标（也是缓存的）。"""
    _sz = SpriteCache.size_key(size_px)

    def _make():
        r = max(4, int(size_px))
        s = pygame.Surface((r * 4, r * 4), pygame.SRCALPHA)
        c = r * 2
        pygame.draw.circle(s, _shade(color, 1.0), (c, c + r // 3), r)
        pygame.draw.circle(s, _shade(color, 0.66), (c, c + r // 3), r, max(1, r // 6))
        for _sgn in (-1, 1):
            pygame.draw.polygon(s, (60, 48, 36), [
                (c + _sgn * r // 2, c - r // 3),
                (c + _sgn * r, c - r),
                (c + _sgn * r // 2, c + r // 6)])
        pygame.draw.circle(s, (250, 246, 230), (c, c + r // 3), max(1, r // 3))
        return s

    return SpriteCache.surface(("dog_icon", _sz, tuple(color)), _make)


def mine_sprite(size_px=9, arming=False, fuse=False, blink_on=True):
    """地雷贴图（缓存）：盘体 + 高光 + 指示灯。"""
    _sz = SpriteCache.size_key(size_px)
    key = ("mine", _sz, bool(arming), bool(fuse), bool(blink_on))

    def _make():
        r = max(3, int(size_px))
        w = r * 4
        s = pygame.Surface((w, w), pygame.SRCALPHA)
        cx, cy = w // 2, w // 2
        pygame.draw.ellipse(s, (0, 0, 0, 90), (cx - r, cy + int(r * 0.2), r * 2, max(2, int(r * 0.9))))
        pygame.draw.circle(s, (58, 64, 54), (cx, cy), r)
        pygame.draw.circle(s, (96, 104, 88), (cx, cy), r, max(1, r // 4))
        pygame.draw.circle(s, (140, 150, 120), (cx, cy), max(1, int(r * 0.32)))
        # 三条压线槽（俯视看是雷达状的刻痕）
        for _k in range(3):
            _a = _k * (math.pi / 3)
            pygame.draw.line(s, (78, 86, 70),
                             (cx + int(math.cos(_a) * r * 0.45), cy + int(math.sin(_a) * r * 0.45)),
                             (cx - int(math.cos(_a) * r * 0.45), cy - int(math.sin(_a) * r * 0.45)),
                             max(1, r // 5))
        if fuse:
            _c = (255, 255, 235)
        elif arming:
            _c = (255, 190, 70)
        else:
            _c = (255, 70, 55) if blink_on else (110, 40, 35)
        pygame.draw.circle(s, _c, (cx, cy - max(1, int(r * 0.45))), max(1, int(r * 0.28)))
        return s

    return SpriteCache.surface(key, _make)

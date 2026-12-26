# -*- coding: utf-8 -*-
"""v2.10.7：能量镜面护盾的世界层可视化。

设计目标（对应玩家反馈"护盾只有 UI 小条、场上根本看不见"）：
  * 角色周围画一圈可见的"镜面穹顶"——旋转六段弧 + 内层柔光 + 能量节点；
  * 圈上按剩余护盾比例点亮，数值（当前/上限）与剩余秒数直接画在头顶；
  * 低耐久转粉红并加速闪烁，破碎瞬间白色扩散环；
  * 满级（Lv5）外侧再叠一圈刻度环，表示"可格挡一次处决"。

绘制全部用 SRCALPHA 小画布，避免每帧创建大 Surface；函数保持无状态，
由调用方（draw_play / mix_net）算好屏幕坐标传入。
"""

import math

import pygame

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc



# 镜面配色（青蓝 → 破碎时粉红）
_MIRROR_BASE = (70, 180, 240)
_MIRROR_BRIGHT = (150, 235, 255)
_MIRROR_CORE = (210, 250, 255)
_MIRROR_LOW = (255, 120, 175)
_MIRROR_LOW_HOT = (255, 170, 210)


def _shield_color(ratio):
    """按剩余比例取色：健康青蓝，低于 30% 转粉红。"""
    if ratio > 0.3:
        return _MIRROR_BASE, _MIRROR_BRIGHT
    return _MIRROR_LOW, _MIRROR_LOW_HOT


def draw_mirror_shield(screen, sx, sy, hp, max_hp, timer, level=1, scale=1.0,
                       flash=0.0, font=None, show_value=True):
    """在屏幕坐标 (sx, sy) 上画镜面护盾。

    hp/max_hp：护盾剩余 / 上限；timer：剩余秒数；flash：破碎闪光余量（秒）。
    """
    try:
        hp = float(hp or 0.0)
        max_hp = float(max_hp or 0.0)
        if max_hp <= 0 or (hp <= 0 and flash <= 0):
            return
        ratio = max(0.0, min(1.0, hp / max_hp))
        _base, _bright = _shield_color(ratio if hp > 0 else 0.0)

        # 半径：略大于角色身体，随护盾上限轻微变大（更"厚"的观感）
        r_world = 40.0 + min(12.0, (max_hp / 220.0) * 10.0)
        R = max(16, int(r_world * scale))
        pad = int(10 * scale) + 4
        d = R * 2 + pad * 2
        surf = pygame.Surface((d, d), pygame.SRCALPHA)
        cx = cy = d // 2
        rect = pygame.Rect(cx - R, cy - R, R * 2, R * 2)

        _t = float(timer or 0.0)
        rot = _t * (1.6 if ratio > 0.3 else 3.0)   # 低耐久转得更急
        # 呼吸脉动：护盾快没了会"心跳"
        pulse = 0.5 + 0.5 * math.sin(_t * (4.0 if ratio > 0.3 else 9.0))
        w_thick = max(2, int((2.4 + 1.6 * pulse) * scale))

        # 1) 穹顶填充：中心极淡、边缘略亮（玻璃罩的观感，不遮挡角色剪影）
        pygame.draw.circle(surf, (*_base, int(10 + 6 * pulse)), (cx, cy), R - 2)
        pygame.draw.circle(surf, (*_base, int(14 + 8 * pulse)), (cx, cy),
                           R - 2, max(3, int(5 * scale + 2)))
        pygame.draw.circle(surf, (*_bright, int(6 + 6 * pulse)), (cx, cy), max(2, R - int(11 * scale)))

        # 2) 外圈底环（细、暗）
        pygame.draw.arc(surf, (*_base, 90), rect.inflate(int(6 * scale), int(6 * scale)),
                        0, math.pi * 2, max(1, int(1.5 * scale)))

        # 3) 剩余护盾比例弧（亮、粗，从正上方顺时针）。
        #    pygame 的弧角是逆时针、0 在右侧；这里从 -90° 起顺时针走 ratio 圈。
        if ratio > 0.004:
            _a0 = math.radians(90) - rot
            _a1 = _a0 - math.pi * 2 * ratio
            pygame.draw.arc(surf, (*_bright, 235), rect,
                            min(_a0, _a1), max(_a0, _a1), w_thick)

        # 4) 旋转六段能量弧（每段 42°，间隔 18°）
        for i in range(6):
            _s = rot + i * (math.pi / 3)
            _e = _s + math.radians(42)
            pygame.draw.arc(surf, (*_MIRROR_CORE, 150),
                            rect.inflate(int(3 * scale), int(3 * scale)),
                            _s, _e, max(2, int(2.2 * scale)))

        # 5) 能量节点：比例弧末端的亮点（表示"正在反射"的着力点）
        if ratio > 0.004:
            _na = math.radians(90) - rot - math.pi * 2 * ratio
            _nx = cx + math.cos(_na) * R
            _ny = cy - math.sin(_na) * R
            _nr = max(3, int(3.4 * scale))
            pygame.draw.circle(surf, (*_MIRROR_CORE, 220), (int(_nx), int(_ny)), _nr)
            pygame.draw.circle(surf, (*_bright, 120), (int(_nx), int(_ny)), _nr + 2, max(1, int(scale)))

        # 6) 满级：外侧刻度环 + 一枚"格挡"菱形符印
        if int(level or 0) >= 5:
            _ro = R + int(10 * scale)
            _rect2 = pygame.Rect(cx - _ro, cy - _ro, _ro * 2, _ro * 2)
            for i in range(12):
                _s = -rot * 0.6 + i * (math.pi / 6)
                pygame.draw.arc(surf, (*_MIRROR_BRIGHT, 70), _rect2,
                                _s, _s + math.radians(14), max(1, int(scale)))
            _ry = cy - _ro - int(3 * scale)
            _dx = max(3, int(4 * scale))
            pygame.draw.polygon(surf, (*_MIRROR_CORE, 200),
                                [(cx, _ry - _dx), (cx + _dx, _ry),
                                 (cx, _ry + _dx), (cx - _dx, _ry)], max(1, int(scale)))

        # 7) 破碎闪光：白环向外扩散并淡出
        if flash > 0:
            _k = max(0.0, min(1.0, float(flash) / 0.35))
            _rf = R + int((1.0 - _k) * 26 * scale)
            _rect3 = pygame.Rect(cx - _rf, cy - _rf, _rf * 2, _rf * 2)
            pygame.draw.arc(surf, (255, 255, 255, int(210 * _k)), _rect3,
                            0, math.pi * 2, max(2, int(2.6 * scale)))
            pygame.draw.circle(surf, (255, 255, 255, int(40 * _k)), (cx, cy), _rf, max(1, int(scale)))

        screen.blit(surf, (int(sx) - d // 2, int(sy) - d // 2))

        # 8) 数值：头顶"护盾 448/448 · 6.2s"，随比例变色
        if show_value and hp > 0:
            _txt = "%d/%d" % (int(hp), int(max_hp))
            _tag = "护盾"
            if font is not None:
                try:
                    _num = font.render(_txt, True, _bright)
                    _lab = font.render(_tag, True, _base)
                    _ty = int(sy) - R - int(14 * scale) - _num.get_height()
                    _tw = _num.get_width() + _lab.get_width() + int(4 * scale)
                    _tx = int(sx) - _tw // 2
                    # 暗底衬条，避免亮背景下文字糊掉
                    _bg = pygame.Surface((_tw + int(6 * scale), _num.get_height() + 2), pygame.SRCALPHA)
                    _bg.fill((8, 14, 22, 130))
                    screen.blit(_bg, (_tx - int(3 * scale), _ty - 1))
                    screen.blit(_lab, (_tx, _ty))
                    screen.blit(_num, (_tx + _lab.get_width() + int(4 * scale), _ty))
                except Exception:
                    pass
        return True
    except Exception:
        return False

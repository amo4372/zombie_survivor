#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UI组件模块 - 完整重写版：技能卡选择、触控按钮位置调整、半透明范围圈"""

import pygame
import math
import random
import os
import time
from config import *

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc




class SafeFont:
    """字体渲染兜底：空文本/渲染异常时返回透明 surface，避免 pygame 'Text has zero width' 崩溃。
    用于 changelog 含空行等场景，render('') 不再抛 pygame.error。"""
    def __init__(self, font):
        self._font = font

    def render(self, text, antialias=True, color=(255, 255, 255), bgcolor=None):
        if text is None or (isinstance(text, str) and not text.strip()):
            return pygame.Surface((1, 1), pygame.SRCALPHA)
        try:
            return self._font.render(text, antialias, color, bgcolor)
        except pygame.error:
            return pygame.Surface((1, 1), pygame.SRCALPHA)

    def __getattr__(self, name):
        return getattr(self._font, name)


class FontManager:
    _fonts = {}
    _base_path = None

    @classmethod
    def init(cls, base_path):
        cls._base_path = base_path

    @classmethod
    def get(cls, size):
        key = size
        if key in cls._fonts:
            return cls._fonts[key]
        font = cls._load_font(size)
        cls._fonts[key] = SafeFont(font)
        return cls._fonts[key]

    @classmethod
    def _load_font(cls, size):
        try:
            paths = [
                os.path.join(cls._base_path, "assets/fonts/custom.ttf"),
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
                "/System/Library/Fonts/PingFang.ttc",
                "C:/Windows/Fonts/simhei.ttf",
                "C:/Windows/Fonts/msyh.ttc",
                "C:/Windows/Fonts/simsun.ttc"
            ]
            for p in paths:
                if os.path.exists(p):
                    return pygame.font.Font(p, size)
        except:
            pass
        try:
            return pygame.font.SysFont("simhei", size)
        except:
            try:
                return pygame.font.SysFont("microsoftyahei", size)
            except:
                return pygame.font.SysFont("arial", size)


class Button:
    def __init__(self, x, y, width, height, text,
                 color=DARK_GRAY, hover_color=GRAY, text_color=WHITE,
                 font_size=24, border_radius=8):
        self.base_x = x
        self.base_y = y
        self.base_w = width
        self.base_h = height
        self.text = text
        self.color = color
        self.hover_color = hover_color
        self.text_color = text_color
        self.font_size = font_size
        self.border_radius = border_radius
        # v2.9.13 HUD 自定义：按钮整体缩放与不透明度（编辑页可调）
        self.size_scale = 1.0
        self.alpha = 255
        self.hovered = False
        self.pressed = False
        self.touch_pressed = False  # 触控按下状态（跨帧保持，独立于鼠标悬停）
        self._touch_id = None       # 按下时的手指 id（区分多手指/合成鼠标，防止被别的抬手清掉）
        self.visible = True
        self.enabled = True
        self.was_pressed = False
        # v2.8.7 去抖：同一次物理点击只允许生效一次。
        # 移动端（Pydroid3/Android）触摸会**同时**产生 FINGERDOWN/FINGERUP 和
        # MOUSEBUTTONDOWN/MOUSEBUTTONUP 两套事件，且两者的抬起往往落在不同帧：
        #   FINGERUP 在第 N 帧触发一次，MOUSEBUTTONUP 在第 N+1 帧再触发一次
        # → 表现为"点一下按钮，动作执行了两次"（回放里点播放=播了又停，
        #   点倍速=跳两档，点退出=连续退出两层）。
        self._last_click_ms = -10 ** 9
        self.click_debounce_ms = 180      # 需要极快连点的按钮可自行调小

    def _now_ms(self):
        try:
            import pygame
            return pygame.time.get_ticks()
        except Exception:
            import time
            return int(time.time() * 1000)

    def get_scaled_rect(self, scale=1.0):
        _r = pygame.Rect(
            int(self.base_x * scale),
            int(self.base_y * scale),
            int(self.base_w * scale),
            int(self.base_h * scale)
        )
        _ss = float(getattr(self, "size_scale", 1.0) or 1.0)
        if _ss != 1.0:
            _c = _r.center
            _r.w = max(8, int(_r.w * _ss))
            _r.h = max(8, int(_r.h * _ss))
            _r.center = _c
        return _r

    def update(self, mouse_pos, mouse_pressed, touch_events=None, scale=1.0):
        if not self.visible or not self.enabled:
            return False
        scaled_rect = self.get_scaled_rect(scale)
        self.hovered = scaled_rect.collidepoint(mouse_pos)
        clicked = False
        if touch_events:
            for event in touch_events:
                _etype = event.get("type")
                _eid = event.get("id")
                if _etype == "down":
                    if scaled_rect.collidepoint(event["pos"]):
                        # 已被同一手势按下时不覆盖手指 id（FINGER 与合成 MOUSE 会重复下发）
                        if not self.touch_pressed:
                            self.touch_pressed = True
                            self._touch_id = _eid
                elif _etype == "up":
                    if self.touch_pressed:
                        # 只响应本次按下对应手指的抬起；合成鼠标 id=-1/0 视为同一触控。
                        # 其它手指/旧事件的 up 不能把按下态清掉，否则真正的抬手会被吞，
                        # 表现为“要点好几遍才生效 / 像按钮失灵”。
                        _same = (_eid is None or _eid == self._touch_id
                                 or _eid in (-1, 0) or self._touch_id in (-1, 0))
                        if _same:
                            self.touch_pressed = False
                            self._touch_id = None
                            if scaled_rect.collidepoint(event["pos"]):
                                clicked = True
        if self.hovered:
            if mouse_pressed[0]:
                if not self.was_pressed:
                    self.pressed = True
                    self.was_pressed = True
            else:
                if self.was_pressed:
                    self.pressed = False
                    self.was_pressed = False
                    clicked = True
        else:
            if not mouse_pressed[0]:
                self.was_pressed = False
            # 仅重置鼠标按下态；触控按下用独立 touch_pressed 保持，
            # 不会被此处清掉（纯触控设备鼠标光标不在按钮上，原逻辑会吞掉触控点击）
            self.pressed = False

        # v2.8.7 去抖：无论上面由哪条路径判定成功，短时间内只放行一次
        if clicked:
            _now = self._now_ms()
            if _now - self._last_click_ms < self.click_debounce_ms:
                return False
            self._last_click_ms = _now
        return clicked

    def draw(self, screen, font, scale=1.0):
        if not self.visible:
            return
        scaled_rect = self.get_scaled_rect(scale)
        if not self.enabled:
            color = (60, 60, 60)
        else:
            color = self.hover_color if self.hovered else self.color
        if self.pressed or self.touch_pressed:
            color = tuple(max(0, c - 40) for c in color)
        # 按钮文字按 (文本,字体,颜色) 缓存：多数按钮标签静态，避免每帧重复 font.render
        _tcache = getattr(self, "_text_cache", None)
        if _tcache is None:
            _tcache = {}
            self._text_cache = _tcache
        _tkey = (self.text, id(font), tuple(self.text_color))
        text_surf = _tcache.get(_tkey)
        if text_surf is None:
            text_surf = font.render(self.text, True, self.text_color)
            if len(_tcache) > 96:
                _tcache.clear()
            _tcache[_tkey] = text_surf
        _a = int(getattr(self, "alpha", 255) or 255)
        if 0 <= _a < 250:
            # 局部小 Surface 应用整体透明度（不新建全屏 Surface）
            try:
                _s = pygame.Surface((max(1, scaled_rect.w), max(1, scaled_rect.h)),
                                    pygame.SRCALPHA)
                _loc = pygame.Rect(0, 0, scaled_rect.w, scaled_rect.h)
                pygame.draw.rect(_s, (*color[:3], 255), _loc,
                                 border_radius=self.border_radius)
                pygame.draw.rect(_s, (*self.text_color[:3], 255), _loc, 2,
                                 border_radius=self.border_radius)
                _s.blit(text_surf, text_surf.get_rect(center=_loc.center))
                _s.set_alpha(_a)
                screen.blit(_s, scaled_rect.topleft)
                return
            except Exception:
                pass
        pygame.draw.rect(screen, color, scaled_rect, border_radius=self.border_radius)
        pygame.draw.rect(screen, self.text_color, scaled_rect, 2, border_radius=self.border_radius)
        text_rect = text_surf.get_rect(center=scaled_rect.center)
        screen.blit(text_surf, text_rect)

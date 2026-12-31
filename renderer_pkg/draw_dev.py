# -*- coding: utf-8 -*-
"""DevMixin - 由 renderer.py 自动拆分，逻辑等价"""

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染系统模块 - 黑暗色调版：技能卡选择、防爆套装动画、半透明范围圈"""

import pygame
import mod_loader
import math
import random
from config import *
from buff import BuffType
from codex import codex_unlock_manager
from weapons import Weapon

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc



class DevMixin:
    def _dev_confirm(self, g):
        """确认开发者密码（触控/鼠标按钮兜底，键盘用回车）"""
        if g.dev_input_str == g._DEV_PASSWORD:
            g.dev_mode = True
            g.dev_input_active = False
            g.dev_input_str = ""
            g._blur_dev_input()
            g.update_status_text = "开发者模式已开启！局内按 F9~F12 打开 P1~P4 调试面板"
        else:
            g.dev_input_active = False
            g.dev_input_str = ""
            g._blur_dev_input()
            g.update_status_text = "密码错误，请重试（连点版本号重新输入）"

    def _draw_dev_password(self):
        """绘制开发者密码文本输入框：点击（触控/鼠标/键盘）聚焦后接受系统输入法输入"""
        g = self.game
        scale = g.scale
        sw = g.scaled_width
        sh = g.scaled_height
        # 半透明遮罩
        ov = _sc.overlay("dev_shade", (sw, sh)) or pygame.Surface((sw, sh), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 180))
        self.screen.blit(ov, (0, 0))
        # 文本输入框
        box_w, box_h = int(420 * scale), int(56 * scale)
        box_x = sw // 2 - box_w // 2
        box_y = int(140 * scale)
        box_rect = pygame.Rect(box_x, box_y, box_w, box_h)
        focused = g.dev_input_focused
        pygame.draw.rect(self.screen, (40, 40, 52), box_rect, border_radius=6)
        border_col = (120, 210, 130) if focused else (100, 100, 130)
        pygame.draw.rect(self.screen, border_col, box_rect, 3 if focused else 2, border_radius=6)
        title = g.font.render("开发者密码", True, (240, 220, 120))
        self.screen.blit(title, (sw // 2 - title.get_width() // 2, int(92 * scale)))
        # 密码文本 + 光标（聚焦时闪烁）
        pw_txt = g.font.render("*" * len(g.dev_input_str), True, (255, 255, 255))
        self.screen.blit(pw_txt, (box_x + 18, box_y + box_h // 2 - pw_txt.get_height() // 2))
        if focused:
            cx = box_x + 18 + pw_txt.get_width() + 6
            if int(pygame.time.get_ticks() / 500) % 2 == 0:
                pygame.draw.line(self.screen, (255, 255, 255),
                                 (cx, box_y + 14), (cx, box_y + box_h - 14), 2)
        # 提示文字
        if focused:
            hint = g.font_small.render("系统输入法中… 回车确认 · 退格删除 · ESC 失焦", True, (180, 225, 185))
        else:
            hint = g.font_small.render("点击输入框唤起系统输入法 · 回车/空格聚焦 · ESC 关闭", True, GRAY)
        self.screen.blit(hint, (sw // 2 - hint.get_width() // 2, box_y + box_h + 10))
        status = g.font_small.render(g.update_status_text or "", True, (255, 180, 120))
        self.screen.blit(status, (sw // 2 - status.get_width() // 2, box_y + box_h + 44))

        # 底部操作按钮：确认 / 取消（触控兜底；键盘可用回车确认）
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        btn_w, btn_h = int(150 * scale), int(42 * scale)
        btn_y = box_y + box_h + 86
        ok_rect = pygame.Rect(sw // 2 - btn_w - 10, btn_y, btn_w, btn_h)
        cancel_rect = pygame.Rect(sw // 2 + 10, btn_y, btn_w, btn_h)
        # 确认
        hover = ok_rect.collidepoint(mouse_pos)
        pygame.draw.rect(self.screen, (60, 130, 70) if not hover else (85, 165, 95), ok_rect, border_radius=5)
        pygame.draw.rect(self.screen, (160, 160, 180), ok_rect, 1, border_radius=5)
        t = g.font.render("确认", True, (255, 255, 255))
        self.screen.blit(t, (ok_rect.centerx - t.get_width() // 2, ok_rect.centery - t.get_height() // 2))
        # 取消
        hover = cancel_rect.collidepoint(mouse_pos)
        pygame.draw.rect(self.screen, (120, 70, 70) if not hover else (150, 90, 90), cancel_rect, border_radius=5)
        pygame.draw.rect(self.screen, (160, 160, 180), cancel_rect, 1, border_radius=5)
        t = g.font.render("取消", True, (255, 255, 255))
        self.screen.blit(t, (cancel_rect.centerx - t.get_width() // 2, cancel_rect.centery - t.get_height() // 2))

        # ===== 点击交互（顺序：按钮 → 输入框聚焦 → 外部失焦）=====
        # 1) 按钮点击（鼠标按下 / 触控抬起）
        if ok_rect.collidepoint(mouse_pos) and mouse_pressed[0]:
            self._dev_confirm(g)
        for te in g.touch_events:
            if te["type"] == "up" and ok_rect.collidepoint(te["pos"]):
                self._dev_confirm(g)
        if cancel_rect.collidepoint(mouse_pos) and mouse_pressed[0]:
            g.dev_input_active = False
            g.dev_input_str = ""
            g._blur_dev_input()
        for te in g.touch_events:
            if te["type"] == "up" and cancel_rect.collidepoint(te["pos"]):
                g.dev_input_active = False
                g.dev_input_str = ""
                g._blur_dev_input()
        # 2) 点击输入框 → 聚焦（接受系统输入法输入）
        if box_rect.collidepoint(mouse_pos) and mouse_pressed[0]:
            g._focus_dev_input()
        for te in g.touch_events:
            if te["type"] == "up" and box_rect.collidepoint(te["pos"]):
                g._focus_dev_input()
        # 3) 点击输入框/按钮之外的区域 → 失焦（关闭系统输入法）
        outside = not (box_rect.collidepoint(mouse_pos) or ok_rect.collidepoint(mouse_pos)
                       or cancel_rect.collidepoint(mouse_pos))
        if outside and mouse_pressed[0]:
            g._blur_dev_input()
        for te in g.touch_events:
            if te["type"] == "up" and not (box_rect.collidepoint(te["pos"]) or ok_rect.collidepoint(te["pos"])
                                           or cancel_rect.collidepoint(te["pos"])):
                g._blur_dev_input()

    def _draw_dev_chip(self, idx, st):
        """视口右上角的 DEV 入口小芯片（P1~P4 各一个，面板打开时高亮）。"""
        g = self.game
        try:
            r = g._dev_chip_rect(idx)
        except Exception:
            return
        opened = bool(getattr(st, "panel_open", False))
        try:
            bg = (46, 128, 70) if opened else (28, 38, 32)
            border = (140, 235, 150) if opened else (96, 150, 108)
            pygame.draw.rect(self.screen, bg, r, border_radius=4)
            pygame.draw.rect(self.screen, border, r, 1, border_radius=4)
            txt = g.font_small.render("DEV P%d" % idx, True, (224, 255, 228))
            self.screen.blit(txt, (r.centerx - txt.get_width() // 2,
                                  r.centery - txt.get_height() // 2))
        except Exception:
            pass

    def _draw_dev_panel(self):
        """绘制局内开发者调试面板（v2.5.8：每玩家独立面板，各自锁在自己视口内）"""
        g = self.game
        scale = g.scale
        sw = g.scaled_width
        try:
            _local = set(g._dev_local_slots())
        except Exception:
            _local = {1, 2, 3, 4}
        for idx in (1, 2, 3, 4):
            try:
                st = g._dev_state(idx)
            except Exception:
                continue
            # v2.22.8：无论面板是否打开，都在该玩家视口右上角画 DEV 入口
            if idx in _local:
                try:
                    self._draw_dev_chip(idx, st)
                except Exception:
                    pass
            if not st.panel_open:
                continue
            if not st.buttons:
                try:
                    g._rebuild_dev_buttons(idx)
                except Exception:
                    continue
            rect = g._dev_viewport_rect(idx)
            rx, ry, rw, rh = rect
            # 面板底板（只压暗面板自身区域，不影响其他玩家视野）
            try:
                positions = g._dev_panel_positions(idx)
            except Exception:
                positions = []
            pad = 8
            lay = None
            try:
                lay = g._dev_layout(idx)
            except Exception:
                lay = None
            if lay is not None:
                # v2.18.0：滑动栏面板 —— 底板高度锁在视口内，不再被按钮数量撑出屏幕
                min_x = lay["x"] - 22
                max_x = lay["x"] + lay["bw"] + pad
                min_y = lay["top"] - pad
                max_y = lay["top"] + lay["avail"] + pad
            elif positions:
                min_x = min(p[0] for p in positions) - pad
                max_x = max(p[0] for p in positions) + g.DEV_PANEL_BTN_W + pad
                min_y = min(p[1] for p in positions) - pad
                max_y = max(p[1] for p in positions) + g.DEV_PANEL_BTN_H + pad
            else:
                min_x, max_x = rx + rw - 190, rx + rw - 20
                min_y, max_y = ry + 40, ry + 90
            bg = pygame.Rect(int(min_x), int(min_y), int(max_x - min_x), int(max_y - min_y))
            panel_bg = _sc.overlay("dev_panel", (max(1, bg.width), max(1, bg.height)))
            if panel_bg is not None:
                panel_bg.fill((0, 0, 0, 150))
                self.screen.blit(panel_bg, bg.topleft)
            pygame.draw.rect(self.screen, (60, 220, 60), bg, 2, border_radius=6)
            # 标题 + 状态
            head = g.font.render(f"开发者面板 {st.label}", True, (60, 220, 60))
            self.screen.blit(head, (bg.left + 6, bg.top - 22))
            try:
                status = g.font_small.render(st.status_text(), True, (190, 220, 190))
                self.screen.blit(status, (bg.left + 6, bg.top - 4))
            except Exception:
                pass
            tip = g.font_small.render("F9~F12 开关 P1~P4 · Ctrl+F11 伪神", True, (150, 150, 160))
            self.screen.blit(tip, (bg.left + 6, bg.bottom + 2))
            # v2.21.0：Surface 缓存占用（排查"玩久了内存暴涨/闪退"用）
            try:
                _st = _sc.stats()
                _mem = g.font_small.render(
                    "Surface %.1f/%.1fMB 峰%.1f 遮罩%.1f" % (
                        _st["cache_mb"], _st["budget_mb"], _st["peak_mb"], _st["overlay_mb"]),
                    True, (150, 210, 150))
                self.screen.blit(_mem, (bg.left + 6, bg.bottom + 18))
            except Exception:
                pass
            # 按钮（只画视口内的那一段）
            _top = bg.top + pad
            _bot = bg.bottom - pad
            _prev_clip = self.screen.get_clip()
            try:
                self.screen.set_clip(bg)
            except Exception:
                pass
            for i, btn in enumerate(st.buttons):
                if i >= len(positions):
                    break
                _by = positions[i][1]
                if _by < _top - 4 or _by + g.DEV_PANEL_BTN_H > _bot + 4:
                    continue
                btn.base_x, btn.base_y = positions[i]
                btn.draw(self.screen, g.font_large, 1.0)
            # v2.18.0 滑动栏（滑轨 + 比例滑块），手机端按住它拖动翻页
            try:
                if lay is not None:
                    rail = g._dev_scroll_rail_rect(idx)
                    pygame.draw.rect(self.screen, (28, 48, 28), rail, border_radius=4)
                    pygame.draw.rect(self.screen, (70, 120, 70), rail, 1, border_radius=4)
                    _maxs = float(lay.get("max_scroll", 0.0) or 0.0)
                    if _maxs > 0.5:
                        _ratio = min(1.0, float(lay["avail"]) / max(1.0, float(lay["content_h"])))
                        _kh = max(24, int(rail.height * _ratio))
                        _ky = rail.y + int((rail.height - _kh) * (float(st.scroll) / _maxs))
                        pygame.draw.rect(self.screen, (120, 220, 120),
                                         pygame.Rect(rail.x + 2, _ky, rail.width - 4, _kh),
                                         border_radius=4)
                    else:
                        pygame.draw.rect(self.screen, (90, 150, 90),
                                         pygame.Rect(rail.x + 2, rail.y + 2, rail.width - 4,
                                                     max(12, rail.height // 6)), border_radius=4)
            except Exception:
                pass
            try:
                self.screen.set_clip(_prev_clip)
            except Exception:
                pass
        del sw, scale

# -*- coding: utf-8 -*-
"""UiMixin - 由 renderer.py 自动拆分，逻辑等价"""

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染系统模块 - 黑暗色调版：技能卡选择、防爆套装动画、半透明范围圈"""

import pygame
import mod_loader
import math
import random
import time
import os
from config import *
from buff import BuffType
from codex import codex_unlock_manager
from weapons import Weapon

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc



class UiMixin:
    def _draw_menu(self):
        # 播放菜单音乐
        self.game.assets.play_music("menu")
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width
        # v2.22.13：非 16:9 屏幕（如手机 16:10）内容区上下有黑边，菜单整体居中，
        # 避免所有按钮堆在顶部、下方大片空黑。content_oy 是目标像素偏移。
        _oy = int(getattr(self.game, "content_oy", 0) or 0)
        _ox = int(getattr(self.game, "content_ox", 0) or 0)

        # 绘制菜单背景图（如有）
        bg_img = self.game.assets.get_image("menu_bg", sw, self.game.scaled_height)
        if bg_img:
            self.screen.blit(bg_img, (0, 0))

        # 标题带血红色效果
        title = self.game.font_title.render("丧尸幸存者", True, RED)
        title_rect = title.get_rect(center=(sw // 2, int(84 * scale) + _oy))
        # 标题阴影
        shadow = self.game.font_title.render("丧尸幸存者", True, DARK_RED)
        self.screen.blit(shadow, (title_rect.x + 3, title_rect.y + 3))
        self.screen.blit(title, title_rect)

        subtitle = self.game.font.render("Zombie Survivor", True, GRAY)
        subtitle_rect = subtitle.get_rect(center=(sw // 2, int(122 * scale) + _oy))
        self.screen.blit(subtitle, subtitle_rect)

        # 副标题下方添加氛围描述
        desc = self.game.font_small.render("在无尽的黑暗中，唯有生存才是真理", True, DARK_GRAY)
        desc_rect = desc.get_rect(center=(sw // 2, int(146 * scale) + _oy))
        self.screen.blit(desc, desc_rect)

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        # 弹窗存在时：菜单按钮仅绘制不响应点击（避免穿透），弹窗最后绘制在最上层
        notice_blocking = bool(getattr(self.game, 'update_notice', None))
        # v2.22.13：首次昵称弹窗同样屏蔽底层菜单
        nick_blocking = bool(getattr(self.game, 'nickname_prompt', False))

        # v2.22.13 菜单重排（逻辑分辨率 1280×720）：
        #   第一行主操作：继续游戏 / 开始游戏 / 全球排行榜（大按钮）
        #   中部 4 行 × 3 列功能网格（12 项），“退出”固定在最后一行最后一列，
        #   与其它按钮同样式、同尺寸（红色仅作常规退出语义），不再做成特殊页脚。
        _oy_d = _oy / max(scale, 0.01)
        _ox_d = _ox / max(scale, 0.01)
        _grid_order = [2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 10]

        def _menu_rect(i):
            if i == 0:
                return 243, 176, 250, 54
            if i == 1:
                return 515, 176, 250, 54
            if i == 14:
                return 787, 176, 250, 54
            k = _grid_order.index(i)
            _col, _row = k % 3, k // 3
            _bw, _bh, _gx, _gy = 220, 52, 26, 26
            _x0 = (1280 - (3 * _bw + 2 * _gx)) // 2
            return (_x0 + _col * (_bw + _gx),
                    262 + _row * (_bh + _gy), _bw, _bh)

        for i, btn in enumerate(self.game.menu_buttons):
            _bx, _by, _bw, _bh = _menu_rect(i)
            btn.base_x = _bx + _ox_d
            btn.base_y = _by + _oy_d
            btn.base_w = _bw
            btn.base_h = _bh
            # 排行榜主入口用金色；退出恢复普通红色按钮（与网格一致，仅在末格）
            if i == 10:
                btn.color = RED
                btn.hover_color = (214, 74, 74)
                btn.text_color = WHITE
            elif i == 14:
                btn.color = (196, 148, 46)
                btn.hover_color = (226, 174, 62)
                btn.text_color = WHITE
            # 继续游戏按钮：无存档时禁用
            if i == 0:
                btn.enabled = self.game.has_saved_game()
                if not btn.enabled:
                    btn.color = (80, 80, 80)
                else:
                    btn.color = CYAN
            if notice_blocking or nick_blocking:
                btn.draw(self.screen, self.game.font_large, scale)
                continue
            if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                self.game.logger.info(f"菜单按钮 '{btn.text}' 被点击")
                if i == 0:
                    # 继续游戏 → v2.21.0 先进槽位列表（多模式各有存档，不能盲读一个）
                    if self.game.has_saved_game():
                        self.game.save_page = 0
                        self.game.save_slots_dirty = True
                        self.game.state = GameState.SAVE_SLOTS
                elif i == 1:
                    # 开始游戏 → 单人/多人 分流（v2.10.1 修：上一版误接成网络联机）
                    self.game.net_leave_session(quiet=True)
                    self.game.state = GameState.PLAY_SELECT
                elif i == 2:
                    self.game.state = GameState.STORY_ARCHIVE
                    self.game.story_archive_scroll = 0
                    self.game.story_archive_selected = None
                elif i == 3:
                    # 图鉴
                    self.game.state = GameState.CODEX
                    self.game.codex_tab = "monster"
                    self.game.codex_category = "全部"
                    self.game.codex_scroll = 0
                    self.game.codex_selected = None
                elif i == 4:
                    self.game.state = GameState.RECORDS
                elif i == 5:
                    self.game.state = GameState.ACHIEVEMENTS
                elif i == 6:
                    # Mod管理
                    self.game.state = GameState.MOD_MANAGER
                    self.game.mod_manager_scroll = 0
                    self.game.mod_selected = None
                    self.game.mod_list_cache = mod_loader.get_all_available_mods()
                elif i == 7:
                    # 检查更新
                    self.game.state = GameState.UPDATE
                    self.game.update_status_text = '点击"检查更新"按钮查看最新版本'
                    self.game.update_progress = 0.0
                elif i == 8:
                    self.game.state = GameState.SETTINGS
                    getattr(self.game, "sync_settings_sliders", lambda: None)()
                elif i == 9:
                    self.game.state = GameState.TUTORIAL
                elif i == 12:
                    # v2.9.1 回放列表（主菜单末尾追加，不打乱既有索引）
                    self.game.state = GameState.REPLAY_LIST
                elif i == 13:
                    # v2.9.2 军械库补给（抽取武器）主菜单直达
                    try:
                        self.game.gacha_init()
                    except Exception:
                        pass
                    self.game.state = GameState.GACHA
                elif i == 14:
                    # v2.22.13 全球排行榜（单人争分夺秒）
                    try:
                        self.game.global_rank_open()
                    except Exception:
                        self.game.state = GameState.GLOBAL_RANK
                elif i == 10:
                    self.game.running = False
                elif i == 11:
                    # 更新说明
                    self.game.state = GameState.UPDATE_NOTES
                    self.game._open_update_notes()
            btn.draw(self.screen, self.game.font_large, scale)

        # ---- v2.0.9：新版本弹窗（最后绘制，位于最上层；菜单按钮半透明可见） ----
        update_notice = getattr(self.game, 'update_notice', None)
        if update_notice:
            from ui import Button
            latest_ver, changelog = update_notice
            panel_w, panel_h = int(560 * scale), int(360 * scale)
            panel_x = (sw - panel_w) // 2
            panel_y = int(180 * scale)
            overlay = pygame.Surface((self.game.scaled_width, self.game.scaled_height), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 120))
            self.screen.blit(overlay, (0, 0))
            pygame.draw.rect(self.screen, (30, 30, 40), (panel_x, panel_y, panel_w, panel_h), border_radius=12)
            pygame.draw.rect(self.screen, GOLD, (panel_x, panel_y, panel_w, panel_h), 3, border_radius=12)
            t = self.game.font_title.render("发现新版本 v" + str(latest_ver), True, GREEN)
            self.screen.blit(t, t.get_rect(center=(sw // 2, panel_y + int(48 * scale))))
            t2 = self.game.font.render("检测到新版本，是否立即更新？", True, WHITE)
            self.screen.blit(t2, t2.get_rect(center=(sw // 2, panel_y + int(95 * scale))))
            # v2.0.12：changelog 清洗（去 markdown 符号）+ 多行详情预览
            preview_lines = []
            if changelog:
                for l in changelog.split("\n"):
                    ls = l.strip()
                    if not ls:
                        continue
                    ls = ls.lstrip("#").lstrip("*").lstrip("-").lstrip("□").lstrip("▢").strip()
                    if ls.startswith("[更新包大小"):
                        preview_lines.insert(0, ls)  # 包大小置顶
                    elif len(preview_lines) < 3:
                        preview_lines.append(ls)
            if preview_lines:
                t3 = self.game.font_small.render(preview_lines[0], True, (255, 200, 100) if preview_lines[0].startswith("[更新包大小") else LIGHT_GRAY)
                self.screen.blit(t3, t3.get_rect(center=(sw // 2, panel_y + int(128 * scale))))
                for _li, _pl in enumerate(preview_lines[1:4], start=1):
                    tp = self.game.font_small.render(_pl, True, LIGHT_GRAY)
                    self.screen.blit(tp, tp.get_rect(center=(sw // 2, panel_y + int((128 + _li * 24) * scale))))
            # v2.0.12：按钮使用设计坐标（Button 内部统一缩放，修复安卓双重缩放错位/点击无效）
            yes_btn = Button(sw // 2 // scale - 160, 360, 130, 45, "立即更新", color=GREEN)
            no_btn = Button(sw // 2 // scale + 30, 360, 130, 45, "稍后", color=GRAY)
            _yes_hit = yes_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale)
            _no_hit = no_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale)
            # v2.2.5 触控容错：Button 判定之外再做大命中矩形 fallback，杜绝点不到/无反应
            if not _yes_hit and not _no_hit:
                try:
                    _yr = yes_btn.get_scaled_rect(scale).inflate(28, 28)
                    _nr = no_btn.get_scaled_rect(scale).inflate(28, 28)
                    for _te in self.game.touch_events:
                        if _te["type"] == "up":
                            _pos = _te["pos"]
                            if _yr.collidepoint(_pos):
                                _yes_hit = True
                            elif _nr.collidepoint(_pos):
                                _no_hit = True
                except Exception:
                    pass
            if _yes_hit:
                self.game.logger.info("弹窗：立即更新")
                self.game._apply_update_now()
            elif _no_hit:
                self.game.logger.info("弹窗：稍后")
                self.game._dismiss_update_notice()
            yes_btn.draw(self.screen, self.game.font_large, scale)
            no_btn.draw(self.screen, self.game.font_large, scale)
            notes_btn = Button(sw // 2 // scale - 65, 440, 130, 40, "更新说明", color=CYAN)
            if notes_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                self.game.update_notice = None
                self.game.state = GameState.UPDATE_NOTES
                self.game._open_update_notes()
            notes_btn.draw(self.screen, self.game.font_large, scale)

        # 开发者模式入口：版本号连点5次弹出密码框
        dev_rect = pygame.Rect(10, self.game.scaled_height - 34, 300, 30)
        dev_hit = False
        for te in (self.game.touch_events if not nick_blocking else []):
            if te["type"] == "down" and dev_rect.collidepoint(te["pos"]):
                dev_hit = True
        if (not nick_blocking) and dev_rect.collidepoint(mouse_pos) and mouse_pressed[0]:
            dev_hit = True
        if dev_hit:
            self.game.dev_click_count += 1
            self.game.dev_click_timer = 2.0
            if self.game.dev_click_count >= 5:
                self.game.dev_click_count = 0
                if not self.game.dev_mode:
                    self.game.dev_input_active = True
                    self.game.dev_input_str = ""
                    self.game.dev_input_focused = False
                    try:
                        pygame.key.stop_text_input()  # 未点击输入框前不唤起输入法
                    except Exception:
                        pass
                    self.game.update_status_text = "输入开发者密码（连点版本号取消）"
        if self.game.dev_click_timer > 0:
            self.game.dev_click_timer -= (1.0 / 60.0)
            if self.game.dev_click_timer <= 0:
                self.game.dev_click_count = 0

        version = self.game.font_small.render(f"v{getattr(self.game, 'current_version_str', '1.0.0')} - 黑暗尸潮", True, GRAY)
        self.screen.blit(version, (10, self.game.scaled_height - 30))
        if self.game.dev_mode:
            dev_tag = self.game.font_small.render("[开发者模式:ON]", True, (60, 220, 60))
            self.screen.blit(dev_tag, (300, self.game.scaled_height - 30))

        # 开发者密码输入框
        if self.game.dev_input_active:
            self._draw_dev_password()

    def _draw_nickname_modal(self):
        """v2.22.13 首次进入强制昵称弹窗（模态，菜单按钮已屏蔽点击）。"""
        import pygame
        g = self.game
        scale = g.scale
        sw, sh = g.scaled_width, g.scaled_height
        _oy = int(getattr(g, "content_oy", 0) or 0)
        _ox = int(getattr(g, "content_ox", 0) or 0)
        _oy_d = _oy / max(scale, 0.01)
        _ox_d = _ox / max(scale, 0.01)

        # 首次绘制时唤起系统输入法（安卓弹出软键盘）
        if getattr(g, "nickname_focus", True) and not getattr(g, "_nick_ime_started", False):
            try:
                pygame.key.start_text_input()
                g._nick_ime_started = True
            except Exception:
                pass

        overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 170))
        self.screen.blit(overlay, (0, 0))

        pw, ph = 580, 350
        px = (1280 - pw) // 2 + _ox_d
        py = 170 + _oy_d
        rx, ry, rw, rh = [int(v * scale) for v in (px, py, pw, ph)]
        pygame.draw.rect(self.screen, (28, 28, 38), (rx, ry, rw, rh), border_radius=14)
        pygame.draw.rect(self.screen, GOLD, (rx, ry, rw, rh), max(2, int(3 * scale)), border_radius=14)

        def _center(text, y_d, font, color):
            surf = font.render(text, True, color)
            self.screen.blit(surf, surf.get_rect(center=(int(640 * scale) + _ox,
                                                        int(y_d * scale) + _oy)))

        _center("设置你的昵称", 222, g.font_title, GOLD)
        _center("排行榜将显示这个名字（最多 12 个字）", 276, g.font_small, LIGHT_GRAY)

        # 输入框（设计坐标）
        fx, fy, fw, fh = 400, 304, 480, 56
        fscaled = pygame.Rect(int((fx + _ox_d) * scale), int((fy + _oy_d) * scale),
                              int(fw * scale), int(fh * scale))
        focused = bool(getattr(g, "nickname_focus", True))
        pygame.draw.rect(self.screen, (12, 12, 18), fscaled, border_radius=8)
        pygame.draw.rect(self.screen, GOLD if focused else (90, 90, 105),
                         fscaled, max(2, int(2 * scale)), border_radius=8)

        draft = getattr(g, "nickname_draft", "") or ""
        if draft:
            text_surf = g.font_large.render(draft, True, WHITE)
        else:
            text_surf = g.font_large.render("点击输入昵称…", True, (120, 120, 138))
        tx = fscaled.x + int(16 * scale)
        ty = fscaled.centery - text_surf.get_height() // 2
        # 超长时只显示末尾，保证光标可见（仅对真实输入文本裁剪）
        max_w = fscaled.width - int(40 * scale)
        if draft and text_surf.get_width() > max_w:
            while draft and g.font_large.size(draft)[0] > max_w:
                draft = draft[1:]
            text_surf = g.font_large.render(draft, True, WHITE)
        self.screen.blit(text_surf, (tx, ty))
        if focused and int(pygame.time.get_ticks() / 480) % 2 == 0:
            # 空文本时光标紧跟占位文字左侧
            _cursor_x = tx + (text_surf.get_width() if draft else 0) + int(2 * scale)
            pygame.draw.line(self.screen, GOLD,
                             (_cursor_x, fscaled.y + int(12 * scale)),
                             (_cursor_x, fscaled.bottom - int(12 * scale)),
                             max(1, int(2 * scale)))

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        field_hit = self._clicked(fscaled, mouse_pos, mouse_pressed, g.touch_events, "nick_field")
        if field_hit:
            g.nickname_focus = True
            try:
                pygame.key.start_text_input()
                g._nick_ime_started = True
            except Exception:
                pass

        if getattr(g, "nickname_error", False):
            _center("昵称不能为空，可点“随机昵称”快速生成", 388, g.font_small, (255, 120, 120))
        else:
            _center("昵称保存在本机，之后可在“设置”中修改", 388, g.font_small, (158, 158, 172))

        # 按钮：随机 + 确认（跨帧持久，避免手机按下/抬手分帧导致点不动）
        rb = self._gr_button(g, "nick_random", 400 + _ox_d, 418 + _oy_d, 210, 52,
                             "随机昵称", (70, 104, 140), font_size=20)
        okb = self._gr_button(g, "nick_ok", 630 + _ox_d, 418 + _oy_d, 250, 52,
                              "确认并进入", (54, 158, 82), font_size=20)
        rb_hit = rb.update(mouse_pos, mouse_pressed, g.touch_events, scale)
        ok_hit = okb.update(mouse_pos, mouse_pressed, g.touch_events, scale)
        if rb_hit:
            g._randomize_nickname()
            # 随机后继续保持聚焦，方便玩家在此基础上修改
            g.nickname_focus = True
            try:
                pygame.key.start_text_input()
                g._nick_ime_started = True
            except Exception:
                pass
        if ok_hit:
            g._confirm_nickname()
        rb.draw(self.screen, g.font_large, scale)
        okb.draw(self.screen, g.font_large, scale)

        # 点击输入框与按钮以外的任意区域（含遮罩）→ 失焦并收起软键盘
        if not field_hit and not rb_hit and not ok_hit:
            outside_hit = self._clicked(
                pygame.Rect(0, 0, sw, sh), mouse_pos, mouse_pressed,
                g.touch_events, "nick_outside")
            if outside_hit and getattr(g, "nickname_focus", False):
                g.nickname_focus = False
                try:
                    pygame.key.stop_text_input()
                    g._nick_ime_started = False
                except Exception:
                    pass

    def _draw_mode_select(self):
        """模式选择界面"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width

        title = self.game.font_title.render("选择模式", True, WHITE)
        title_rect = title.get_rect(center=(sw // 2, int(120 * scale)))
        self.screen.blit(title, title_rect)

        desc = self.game.font_small.render("每种模式都有独特的玩法体验", True, DARK_GRAY)
        desc_rect = desc.get_rect(center=(sw // 2, int(170 * scale)))
        self.screen.blit(desc, desc_rect)

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        # 模式描述
        mode_descs = [
            "5张地图，20分钟/张，剧情收集，特殊事件",
            "无限生存，倒计时出错后变为正向计时",
            "争分夺秒：随机地图，杀怪加时，无限挑战",
        ]

        for i, btn in enumerate(self.game.mode_select_buttons):
            btn.base_y = (250 + i * 80) if i < 3 else 520
            if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                if i == 0:
                    self.game.config.game_mode = GameMode.STORY
                    self.game.state = GameState.DIFFICULTY_SELECT
                elif i == 1:
                    self.game.config.game_mode = GameMode.ENDLESS
                    self.game.state = GameState.DIFFICULTY_SELECT
                elif i == 2:
                    self.game.config.game_mode = GameMode.TIMED
                    self.game.state = GameState.DIFFICULTY_SELECT
                elif i == 3:
                    self.game.state = GameState.MENU
            btn.draw(self.screen, self.game.font_large, scale)
            # 显示模式描述
            if i < 3:
                desc_text = self.game.font_small.render(mode_descs[i], True, LIGHT_GRAY)
                desc_rect = desc_text.get_rect(center=(sw // 2, int((290 + i * 80) * scale)))
                self.screen.blit(desc_text, desc_rect)

    def _draw_difficulty_select(self):
        """难度选择界面"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width

        title = self.game.font_title.render("选择难度", True, WHITE)
        title_rect = title.get_rect(center=(sw // 2, int(100 * scale)))
        self.screen.blit(title, title_rect)

        mode_name = {"STORY": "故事模式", "ENDLESS": "无尽模式", "TIMED": "争分夺秒"}
        mode_text = self.game.font.render(f"当前模式: {mode_name.get(self.game.config.game_mode.name, '未知')}", True, GOLD)
        mode_rect = mode_text.get_rect(center=(sw // 2, int(150 * scale)))
        self.screen.blit(mode_text, mode_rect)

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        diff_descs = [
            "僵尸较弱，刷新较慢，适合新手体验剧情",
            "标准难度，平衡的挑战与体验",
            "僵尸更强更快，资源稀缺，考验操作",
            "极限挑战，Boss伤害极高，一命通关",
        ]
        diff_colors = [GREEN, GOLD, ORANGE, CRIMSON]

        for i, btn in enumerate(self.game.difficulty_select_buttons):
            if i < 4:
                btn.base_y = (200 + i * 75)
                btn.color = diff_colors[i]
            else:
                btn.base_y = 540
            if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                if i < 4:
                    difficulties = ["简单", "普通", "困难", "地狱"]
                    self.game.config.difficulty = difficulties[i]
                    self.game.config.save()
                    # 进入局外装备选择（武器+角色）界面，确认后开始游戏
                    self.game.state = GameState.EQUIP_SELECT
                elif i == 4:
                    self.game.state = GameState.MODE_SELECT
            btn.draw(self.screen, self.game.font_large, scale)
            if i < 4:
                desc_text = self.game.font_small.render(diff_descs[i], True, LIGHT_GRAY)
                desc_rect = desc_text.get_rect(center=(sw // 2, int((240 + i * 75) * scale)))
                self.screen.blit(desc_text, desc_rect)

    # ==================================================================
    # v2.8.9 军械库补给（武器抽取）— 适配 GachaBanner
    # ==================================================================
    def draw_gacha(self):
        """军械库补给页：单抽 / 十连 / 保底进度 / UP 提示 / 出货展示"""
        import pygame
        from gacha import (PITY_5_HARD, PITY_4_HARD, RATE_5_BASE,
                           RATE_4_BASE, UP_RATE, MAX_LEVEL)
        g = self.game
        sc = getattr(g, 'scale', 1.0) or 1.0
        sw, sh = self.screen.get_size()
        self.screen.fill((16, 14, 22))

        _ga = getattr(g, 'gacha', None)
        _t = g.font_large.render("军械库补给", True, (255, 215, 120))
        self.screen.blit(_t, (int(28 * sc), int(22 * sc)))
        _sub = g.font_small.render("武器仅可通过补给获取（含 UP / 保底 / 重复叠等级）",
                                   True, (170, 170, 190))
        self.screen.blit(_sub, (int(28 * sc), int(66 * sc)))
        _coin = g.font.render(f"金币：{g.records.get_coins()}", True, (255, 215, 0))
        self.screen.blit(_coin, (sw - _coin.get_width() - int(28 * sc), int(26 * sc)))

        # ---- 保底进度 ----
        _y = int(100 * sc)
        if _ga is not None:
            try:
                _pi = _ga.pity_info()
            except Exception:
                _pi = {}
            _items = [
                f"5★ 保底：{_pi.get('to_hard5', 0)} 抽内必出",
                f"4★ 保底：{_pi.get('to_hard4', 0)} 抽内必出",
                ("已歪 · 下次必出 UP" if _pi.get("guarantee_up")
                 else f"UP 概率 {int(UP_RATE * 100)}%"),
                f"累计 {len(getattr(_ga, 'history', []) or [])} 抽",
            ]
            for _i2, _tx in enumerate(_items):
                _col = (255, 200, 120) if _i2 < 2 else (
                    (255, 140, 160) if _i2 == 2 and _pi.get("guarantee_up")
                    else (200, 200, 210))
                _s2 = g.font_small.render(_tx, True, _col)
                self.screen.blit(_s2, (int(28 * sc) + _i2 * int(228 * sc), _y))
        _y += int(28 * sc)
        _rate = (f"概率：5★ {RATE_5_BASE * 100:.1f}%  4★ {RATE_4_BASE * 100:.1f}%  "
                 f"| {PITY_5_HARD} 抽 5★ 硬保底，{PITY_4_HARD} 抽 4★ 保底，"
                 f"重复抽中叠加等级（上限 Lv.{MAX_LEVEL}）")
        _rs = g.font_small.render(_rate, True, (150, 200, 220))
        self.screen.blit(_rs, (int(28 * sc), _y))
        _y += int(24 * sc)
        if _ga is not None:
            _left = len(_ga.available())
            _lt = g.font_small.render(f"奖池剩余：{_left} 件",
                                      True, (255, 120, 120) if _left == 0
                                      else (180, 230, 180))
            self.screen.blit(_lt, (int(28 * sc), _y))

        # ---- 出货展示 ----
        _res = getattr(g, 'gacha_result', None) or []
        _ry = int(180 * sc)
        # v2.9.7：结果可**横向滑动**查看（十连时卡片会被挤得很窄），
        # 并支持点选一张在下方显示完整数值与背景故事。
        _scr = int(getattr(g, 'gacha_result_scroll', 0) or 0)
        _sel = int(getattr(g, 'gacha_result_sel', 0) or 0)
        if _res:
            _n = len(_res)
            _cw = int(190 * sc)
            # 滑动：拖拽 / 滚轮
            try:
                for _e in (getattr(g, 'touch_events', []) or []):
                    if _e.get("type") == "down":
                        g._gr_drag_x = _e.get("pos", (0, 0))[0]
                        g._gr_base = _scr
                    elif _e.get("type") == "move" and \
                            getattr(g, '_gr_drag_x', None) is not None:
                        _dx = _e.get("pos", (0, 0))[0] - g._gr_drag_x
                        _scr = int(g._gr_base - _dx)
                    elif _e.get("type") == "up":
                        # 判定为点选还是滑动
                        _p = _e.get("pos", (0, 0))
                        _sx0 = getattr(g, '_gr_drag_x', None)
                        if _sx0 is not None and abs(_p[0] - _sx0) < 12 and \
                                _ry <= _p[1] <= _ry + int(118 * sc):
                            _rel = (_p[0] - int(30 * sc) + _scr)
                            _idx = int(_rel // (_cw + int(8 * sc)))
                            if 0 <= _idx < _n:
                                g.gacha_result_sel = _idx
                        g._gr_drag_x = None
            except Exception:
                pass
            _max_scr = max(0, _n * (_cw + int(8 * sc)) - (sw - int(60 * sc)))
            _scr = max(0, min(_max_scr, _scr))
            g.gacha_result_scroll = _scr
            _sel = max(0, min(_n - 1, _sel))
            g.gacha_result_sel = _sel
            # 裁切区域
            _clip_r = pygame.Rect(int(20 * sc), _ry - int(6 * sc),
                                  sw - int(40 * sc), int(130 * sc))
            _clip = self.screen.subsurface(_clip_r).copy()
            for _i3, _r in enumerate(_res):
                _w = _r.get("weapon") or {}
                _star = int(_r.get("star", 3) or 3)
                _col = {3: (90, 170, 255), 4: (190, 120, 255),
                        5: (255, 200, 70)}.get(_star, (200, 200, 200))
                _x = int(30 * sc) + _i3 * (_cw + int(8 * sc)) - _scr
                _rh = int(118 * sc)
                _bg = (40, 36, 54) if _i3 == _sel else (26, 24, 34)
                pygame.draw.rect(_clip, _bg, (_x - int(20 * sc),
                                              int(6 * sc), _cw, _rh),
                                 border_radius=8)
                pygame.draw.rect(_clip, _col, (_x - int(20 * sc),
                                               int(6 * sc), _cw, _rh),
                                 max(2, int(3 * sc) if _i3 == _sel
                                     else int(2 * sc)), border_radius=8)
                _lx = _x - int(20 * sc)      # 裁切面内的本地坐标
                _ly = int(6 * sc)
                _ns = g.font.render(str(_w.get("name", "?"))[:8], True, _col)
                _clip.blit(_ns, (_lx + int(8 * sc), _ly + int(10 * sc)))
                _ss = g.font_small.render("★" * _star, True, _col)
                _clip.blit(_ss, (_lx + int(8 * sc), _ly + int(38 * sc)))
                if _r.get("is_up"):
                    _us = g.font_small.render("UP!", True, (255, 150, 180))
                    _clip.blit(_us, (_lx + int(_cw - 42 * sc), _ly + int(10 * sc)))
                _lv = int(_r.get("level", 1) or 1)
                _lt2 = g.font_small.render(
                    ("重复 +1" if _r.get("dup") else "新获得") + f" Lv.{_lv}",
                    True, (200, 200, 215))
                _clip.blit(_lt2, (_lx + int(8 * sc), _ly + int(62 * sc)))
                if _r.get("maxed"):
                    _ms = g.font_small.render("已满级", True, (255, 180, 90))
                    _clip.blit(_ms, (_lx + int(8 * sc), _ly + int(84 * sc)))
            self.screen.blit(_clip, _clip_r.topleft)
            # 滑动提示
            if _max_scr > 0:
                _ht = g.font_small.render("< 拖动查看全部 >", True, (150, 150, 175))
                self.screen.blit(_ht, (sw // 2 - _ht.get_width() // 2,
                                       _ry + int(122 * sc)))
            _ry += int(128 * sc)

            # ---- 选中项的完整详情（数值 + 机制 + 背景故事）----
            try:
                _sr = _res[_sel]
                _sw = _sr.get("weapon") or {}
                _dy = _ry + int(4 * sc)
                _bx = pygame.Rect(int(30 * sc), _dy,
                                  sw - int(60 * sc), int(112 * sc))
                pygame.draw.rect(self.screen, (22, 20, 30), _bx, border_radius=8)
                pygame.draw.rect(self.screen, (90, 80, 120), _bx,
                                 max(1, int(2 * sc)), border_radius=8)
                _nm = g.font.render(str(_sw.get("name", "?")), True, (240, 240, 250))
                self.screen.blit(_nm, (_bx.x + int(12 * sc), _bx.y + int(8 * sc)))
                _st2 = g.font_small.render(
                    f"伤害 {_sw.get('damage', '-')} · 射速 {_sw.get('fire_rate', '-')} "
                    f"· 射程 {_sw.get('range', '-')} · 弹匣 {_sw.get('ammo', '-')}",
                    True, (190, 190, 210))
                self.screen.blit(_st2, (_bx.x + int(12 * sc), _bx.y + int(38 * sc)))
                _ds = g.font_small.render(str(_sw.get("desc", ""))[:34],
                                          True, (170, 170, 195))
                self.screen.blit(_ds, (_bx.x + int(12 * sc), _bx.y + int(60 * sc)))
                _story = str(_sw.get("story", "") or "")
                if _story:
                    _ssy = g.font_small.render(_story[:40], True, (150, 145, 175))
                    self.screen.blit(_ssy, (_bx.x + int(12 * sc),
                                            _bx.y + int(82 * sc)))
            except Exception:
                pass
            _ry += int(120 * sc)

        # ---- 按钮 ----
        # v2.9.4：改为**持久化 ui.Button**，渲染层直接处理点击。
        # 此前是"渲染存 Rect + 输入层 handler 匹配"，而那个 handler 被误挂在
        # MOUSEWHEEL 事件的 elif 链上 —— 手机触控永不产生滚轮事件，
        # 于是按钮永远点不动。
        from ui import Button as _GB
        _btns = getattr(g, 'gacha_buttons', None)
        if not isinstance(_btns, dict) or not _btns:
            _btns = {}
            _btns["one"] = _GB(460, 570, 170, 50, "单抽",
                               color=(45, 80, 45), hover_color=(70, 120, 70))
            _btns["ten"] = _GB(650, 570, 170, 50, "十连",
                               color=(45, 80, 45), hover_color=(70, 120, 70))
            _btns["slot"] = _GB(28, 634, 172, 46, "老虎机",
                                color=(90, 70, 30), hover_color=(130, 100, 45))
            _btns["back"] = _GB(1080, 634, 172, 46, "返回",
                                color=(60, 60, 75), hover_color=(90, 90, 110))
            g.gacha_buttons = _btns
        _mp = pygame.mouse.get_pos()
        _mpr = pygame.mouse.get_pressed()
        _tev = getattr(g, 'touch_events', []) or []
        _fnt = getattr(g, 'font', None)
        _hitg = self._ui_page_click(_btns, "gacha")
        for _key, _n, _lb in (("one", 1, "单抽"), ("ten", 10, "十连")):
            _b = _btns.get(_key)
            if _b is None:
                continue
            _cost = _ga.price(_n) if _ga is not None else 160 * _n
            _can = (_ga is not None and g.records.get_coins() >= _cost
                    and not _ga.pool_empty())
            _b.enabled = bool(_can)
            try:
                _b.text = f"{_lb} · {_cost}"
            except Exception:
                pass
            if _hitg == _key:
                try:
                    g.do_gacha(_n)
                except Exception:
                    pass
                return
            if _fnt is not None:
                try:
                    _b.draw(self.screen, _fnt, sc)
                except Exception:
                    pass
        for _key in ("slot", "back"):
            _b = _btns.get(_key)
            if _b is None:
                continue
            _b.enabled = True
            if _hitg == _key:
                try:
                    from config import GameState as _GS2
                    if _key == "slot":
                        g.state = _GS2.SLOT_MACHINE
                    else:
                        g._gacha_save()
                        g.state = _GS2.EQUIP_SELECT
                except Exception:
                    pass
                return
            if _fnt is not None:
                try:
                    _b.draw(self.screen, _fnt, sc)
                except Exception:
                    pass

        _msg = getattr(g, 'gacha_tip', "")
        if _msg:
            _ms2 = g.font.render(str(_msg), True, (255, 220, 140))
            self.screen.blit(_ms2, (int(28 * sc), sh - int(190 * sc)))

        # 出货演出（GachaFx）
        # v2.9.6：此前只在 PLAYING 态推进 update（mix_playing），而抽卡页是
        # 菜单态 —— 演出 start 后永远停在"光柱蓄力"第一帧，玩家看到的就是
        # 一层静止的膜，毫无演出效果。这里按真实时间推进。
        try:
            _fx = getattr(g, 'gacha_fx', None)
            if _fx is not None:
                import time as _gft
                _gn = _gft.time()
                _gl = getattr(g, '_gacha_fx_last_t', None)
                g._gacha_fx_last_t = _gn
                if _gl is not None and hasattr(_fx, "update"):
                    _fx.update(min(0.1, _gn - _gl))
                if hasattr(_fx, "draw"):
                    _fx.draw(self.screen, g.font, g.font_small, sc)
                # v2.9.6 增强：旋转光束 / 上升粒子 / 跳过提示
                if hasattr(_fx, "draw_extra"):
                    _fx.draw_extra(self.screen, g.font_small, sc)
                # 演出期间点击 = 逐段推进（铺垫→闪光→揭示→下一条）
                # v2.9.7：改为"点击继续"而非"跳过全部"，保证铺垫阶段
                # 不会因为一次误触就被完全跳掉。
                if _fx.active and getattr(g, 'touch_events', None):
                    try:
                        _any = False
                        for _e in (g.touch_events or []):
                            if _e.get("type") == "up":
                                _any = True
                                break
                        if _any:
                            _fx.skip()
                    except Exception:
                        pass
        except Exception:
            pass

    # ==================================================================
    # v2.8.9 老虎机
    # ==================================================================
    def _slot_unlock_cost(self):
        """下一轴的解锁费用（已满返回 0）"""
        try:
            _sm = getattr(self.game, 'slot_machine', None)
            if _sm is None:
                return 0
            if int(getattr(_sm, 'reels', 3)) >= int(getattr(_sm, 'MAX_REELS', 6)):
                return 0
            return int(_sm.unlock_cost())
        except Exception:
            return 0

    def _slot_unlock_cost(self):
        """下一轴的解锁费用（已满返回 0）"""
        try:
            _sm = getattr(self.game, 'slot_machine', None)
            if _sm is None:
                return 0
            if int(getattr(_sm, 'reels', 3)) >= int(getattr(_sm, 'MAX_REELS', 6)):
                return 0
            return int(_sm.unlock_cost())
        except Exception:
            return 0

    def draw_slot_machine(self):
        """v2.9.8 老虎机：逐轴停下 + 机制说明 + 可输入赌注 + 加倍 + 金币滚动"""
        import pygame
        import time as _time
        from gacha import (SLOT_BET_MIN, SLOT_BET_MAX, SLOT_SYMBOLS,
                           SLOT_MULTIPLIERS)
        from ui import Button as _SB
        g = self.game
        sc = getattr(g, 'scale', 1.0) or 1.0
        sw, sh = self.screen.get_size()
        S = self.screen
        _ucost = self._slot_unlock_cost

        S.fill((16, 13, 20))
        pygame.draw.rect(S, (34, 24, 40), (0, 0, sw, int(56 * sc)))
        pygame.draw.rect(S, (34, 24, 40), (0, sh - int(52 * sc), sw, int(52 * sc)))

        _t = g.font_large.render("幸运老虎机", True, (255, 200, 90))
        S.blit(_t, (int(26 * sc), int(14 * sc)))

        # ---- 动画推进 ----
        _anim = getattr(g, 'slot_anim', None)
        _now = _time.time()
        _last = getattr(g, '_slot_anim_last_t', None)
        g._slot_anim_last_t = _now
        if _anim is not None and getattr(_anim, 'active', False):
            _dt = 0.0 if _last is None else min(0.1, _now - _last)
            if _anim.update(_dt):
                try:
                    g.finish_slot_spin()
                except Exception:
                    pass

        _spinning = bool(_anim is not None and getattr(_anim, 'active', False))
        _pending = getattr(g, 'slot_pending', None)
        _res = getattr(g, 'slot_result', None)

        # ---- 轴数：取当前 slot_machine.reels（加转子后立刻生效）----
        _src = _res or _pending
        _all_reels = list((_src or {}).get('reels') or [])
        _sm = getattr(g, 'slot_machine', None)
        _nreel = max(3, int(getattr(_sm, 'reels', 3) or 3))
        if len(_all_reels) > _nreel:
            _nreel = len(_all_reels)
        _sym_pool = list(SLOT_SYMBOLS)

        # ---- 转子 ----
        _rw, _rh = int(132 * sc), int(150 * sc)
        _gap = int(16 * sc)
        _total = _nreel * _rw + (_nreel - 1) * _gap
        _sx = (sw - _total) // 2
        _sy = int(96 * sc)
        _flash = float(getattr(g, 'slot_win_flash', 0.0) or 0.0)
        if _flash > 0:
            g.slot_win_flash = max(0.0, _flash - 0.03)

        for _i in range(_nreel):
            _rx = _sx + _i * (_rw + _gap)
            _win = pygame.Rect(_rx, _sy, _rw, _rh)
            _is_mult = _i >= 3
            _fc = (255, 170, 60) if _is_mult else (120, 120, 150)
            pygame.draw.rect(S, (10, 8, 14), _win, border_radius=10)
            if _flash > 0 and not _is_mult:
                _gc2 = (90 + int(165 * _flash), 80 + int(150 * _flash),
                        40 + int(60 * _flash))
                pygame.draw.rect(S, _gc2, _win, max(2, int(3 * sc)), border_radius=10)
            else:
                pygame.draw.rect(S, _fc, _win, max(1, int(3 * sc)), border_radius=10)

            _clip = S.subsurface(_win).copy()
            _clip.fill((18, 15, 24))
            # v2.9.8：倍率轴必须用 SLOT_MULTIPLIERS 作为池（此前统一用符号池，
            # 倍率 key 在符号池里找不到 → 恒返回下标 0 → 永远显示 ×5）
            _my_pool = (SLOT_MULTIPLIERS if _is_mult else _sym_pool)
            if _spinning and _anim is not None:
                _idx = _anim.symbol_index_of(_i, _my_pool)
                _off = _anim.offset_of(_i)
                _stopped = _anim.is_stopped(_i)
                _fl = _anim.flash_of(_i)
            else:
                _idx, _off, _stopped, _fl = 0, 0.0, True, 0.0
                try:
                    _k = _all_reels[_i].get('key') if _i < len(_all_reels) else None
                    for _j2, _s2 in enumerate(_my_pool):
                        if _s2.get('key') == _k:
                            _idx = _j2
                            break
                except Exception:
                    pass

            _cell = _rh / 3.0
            for _row in range(-1, 2):
                _pi = (_idx + _row) % max(1, len(_my_pool))
                try:
                    _sym = _my_pool[_pi]
                except Exception:
                    _sym = {"name": "?", "color": (150, 150, 150)}
                _cy = _cell * (1 + _row) - _off * _cell
                _nm = str(_sym.get('name', '?'))
                _col = tuple(_sym.get('color', (230, 230, 230)))
                _fs = g.font_large.render(_nm[:3], True, _col)
                _px = _rw // 2 - _fs.get_width() // 2
                _py = int(_cy + _cell / 2 - _fs.get_height() // 2)
                if not _stopped and _row != 0:
                    _fs.set_alpha(110)
                _clip.blit(_fs, (_px, _py))
            if _fl > 0:
                _ovl = pygame.Surface((_rw, _rh), pygame.SRCALPHA)
                _ovl.fill((255, 255, 255, int(90 * _fl)))
                _clip.blit(_ovl, (0, 0))
            S.blit(_clip, (_rx, _sy))

            _ly = _sy + _rh / 2.0
            for _sgn in (-1, 1):
                pygame.draw.line(S, (255, 210, 120),
                                 (_rx + int(4 * sc), int(_ly + _sgn * _cell / 2)),
                                 (_rx + _rw - int(4 * sc), int(_ly + _sgn * _cell / 2)),
                                 max(1, int(2 * sc)))
            _lab = f"倍率{_i - 2}" if _is_mult else f"符号{_i + 1}"
            _ls = g.font_small.render(_lab, True, _fc)
            S.blit(_ls, (_rx + _rw // 2 - _ls.get_width() // 2,
                         _sy + _rh + int(6 * sc)))

        # ---- 状态提示 ----
        _msg, _mc = "", (255, 220, 140)
        if _spinning:
            _msg = "转动中……"
        elif _res is not None:
            if _res.get('win'):
                _msg = f"★ {'头奖' if _res.get('kind') == 'jackpot' else '中奖'} +{_res.get('payout', 0)} ★"
                _mc = (120, 255, 140)
            else:
                _msg = f"未中奖  净 {_res.get('net', 0)}"
                _mc = (200, 150, 150)
        elif getattr(g, 'gacha_tip', ""):
            _msg = str(g.gacha_tip)
        if _msg:
            _ms = g.font.render(_msg, True, _mc)
            S.blit(_ms, (sw // 2 - _ms.get_width() // 2, _sy + _rh + int(34 * sc)))

        # ---- 机制说明 ----
        _iy = _sy + _rh + int(58 * sc)
        _box = pygame.Rect(int(40 * sc), _iy, sw - int(80 * sc), int(112 * sc))
        pygame.draw.rect(S, (24, 20, 30), _box, border_radius=8)
        pygame.draw.rect(S, (70, 60, 90), _box, max(1, int(2 * sc)), border_radius=8)
        _h1 = g.font_small.render("规则：左起 3 个符号轴，三个相同 = 头奖，两个相同 = 小奖",
                                  True, (190, 190, 210))
        S.blit(_h1, (_box.x + int(12 * sc), _box.y + int(8 * sc)))
        _h2 = g.font_small.render("倍率轴（第 4~6 轴）只放大奖金，不参与中奖判定；越高越稀有",
                                  True, (190, 190, 210))
        S.blit(_h2, (_box.x + int(12 * sc), _box.y + int(28 * sc)))
        _px2 = _box.x + int(12 * sc)
        _py2 = _box.y + int(52 * sc)
        for _s3 in SLOT_SYMBOLS:
            _lab2 = f"{_s3['name']}×{_s3['payout']}"
            _ts = g.font_small.render(_lab2, True,
                                      tuple(_s3.get('color', (200, 200, 200))))
            S.blit(_ts, (_px2, _py2))
            _px2 += _ts.get_width() + int(14 * sc)
        _mw = [(_m.get('name'), float(_m.get('weight', 1))) for _m in SLOT_MULTIPLIERS]
        _tw = sum(_w for _, _w in _mw) or 1.0
        _px4 = _box.x + int(12 * sc)
        _py4 = _box.y + int(76 * sc)
        for _mn, _wt in _mw:
            _pct = _wt / _tw * 100
            _lab4 = f"{_mn}({_pct:.1f}%)" if _pct >= 1 else f"{_mn}({_pct:.2f}%)"
            _t4 = g.font_small.render(_lab4, True, (255, 220, 150))
            S.blit(_t4, (_px4, _py4))
            _px4 += _t4.get_width() + int(10 * sc)

        # ---- 按钮 ----
        _bet = int(getattr(g, 'slot_bet', SLOT_BET_MIN) or SLOT_BET_MIN)
        _sbtns = getattr(g, 'slot_buttons', None)
        if not isinstance(_sbtns, dict) or len(_sbtns) < 6:
            _bw2, _gap2 = 118, 10
            _tot2 = 6 * _bw2 + 5 * _gap2
            _bx2 = (1280 - _tot2) // 2
            _sbtns = {}
            for _i2, (_k2, _lab2, _col2) in enumerate(
                    (("minus", "-", (200, 120, 120)),
                     ("plus", "+", (120, 200, 120)),
                     ("addreel", "加转子", (120, 170, 255)),
                     ("double", "加倍", (200, 140, 255)),
                     ("spin", "旋转", (240, 200, 90)),
                     ("back", "返回", (120, 120, 140)))):
                # v2.9.9：按钮 y 600 → 450。原位置与赌注区(sh-96)重叠，
                # 赌注框被按钮压住 → 点不到、也没法输入。
                _sbtns[_k2] = _SB(_bx2 + _i2 * (_bw2 + _gap2), 450,
                                  _bw2, 48, _lab2, color=(35, 35, 45),
                                  hover_color=_col2)
            g.slot_buttons = _sbtns
        _hit3 = self._ui_page_click(_sbtns, "slot")
        _fnt2 = getattr(g, 'font', None)
        for _k3 in ("minus", "plus", "addreel", "double", "spin", "back"):
            _b3 = _sbtns.get(_k3)
            if _b3 is None:
                continue
            if _k3 == "spin":
                _b3.enabled = (not _spinning) and bool(g.records.get_coins() >= _bet)
                try:
                    _b3.text = "转动中…" if _spinning else f"旋转 · {_bet}"
                except Exception:
                    pass
            elif _k3 == "double":
                _b3.enabled = (not _spinning) and bool(g.records.get_coins() >= _bet * 2)
                try:
                    _b3.text = f"加倍 · {_bet * 2}"
                except Exception:
                    pass
            elif _k3 == "addreel":
                _uc = _ucost()
                _b3.enabled = (not _spinning) and _uc > 0 and bool(g.records.get_coins() >= _uc)
                try:
                    _b3.text = (f"加转子 · {_uc}" if _uc > 0 else "转子已满")
                except Exception:
                    pass
            else:
                _b3.enabled = not _spinning
            if _hit3 == _k3:
                try:
                    from config import GameState as _GS3
                    if _k3 == "minus":
                        g.slot_bet = max(SLOT_BET_MIN, _bet - 50)
                    elif _k3 == "plus":
                        g.slot_bet = min(SLOT_BET_MAX, _bet + 50)
                    elif _k3 == "addreel":
                        g.slot_add_reel()
                    elif _k3 == "double":
                        g.slot_bet = min(SLOT_BET_MAX * 50, _bet * 2)
                        g.do_slot(g.slot_bet)
                    elif _k3 == "spin":
                        g.do_slot(_bet)
                    else:
                        g.state = _GS3.GACHA
                except Exception:
                    pass
                return
            if _fnt2 is not None:
                try:
                    _b3.draw(S, _fnt2, sc)
                except Exception:
                    pass

        # ---- 赌注（点击可输入）----
        _editing = bool(getattr(g, 'slot_bet_editing', False))
        _txt = (f"赌注 [{getattr(g, 'slot_bet_input', '') or ''}]"
                if _editing else f"赌注 {_bet} 金币  (点此输入)")
        _bs = g.font.render(_txt, True, (255, 240, 160) if _editing else (255, 230, 150))
        _br = _bs.get_rect(center=(sw // 2, int(540 * sc)))
        S.blit(_bs, _br)
        if _editing:
            pygame.draw.rect(S, (255, 240, 160), _br.inflate(int(16 * sc), int(10 * sc)),
                             max(1, int(2 * sc)), border_radius=6)
            _tip2 = g.font_small.render("输入数字，回车确认，ESC 取消", True, (200, 200, 215))
            S.blit(_tip2, (sw // 2 - _tip2.get_width() // 2, int(568 * sc)))
        try:
            for _e in (getattr(g, 'touch_events', []) or []):
                if _e.get("type") == "up" and _br.collidepoint(_e.get("pos", (0, 0))):
                    g.slot_bet_editing = True
                    g.slot_bet_input = ""
                    break
        except Exception:
            pass

        # ---- 金币滚动 ----
        try:
            _real = int(g.records.get_coins())
            _disp = getattr(g, 'slot_coin_display', None)
            if _disp is None:
                _disp = float(_real)
            if abs(_disp - _real) > 0.5:
                _step = max(1.0, abs(_real - _disp) * 0.18)
                _disp += (_step if _real > _disp else -_step)
                if abs(_real - _disp) < 1.0:
                    _disp = float(_real)
            else:
                _disp = float(_real)
            g.slot_coin_display = _disp
            _cd = int(_disp)
        except Exception:
            _cd = int(g.records.get_coins())
        _cs = g.font.render(f"金币：{_cd}", True, (255, 215, 0))
        pygame.draw.rect(S, (16, 13, 20),
                         (sw - _cs.get_width() - int(34 * sc), int(12 * sc),
                          _cs.get_width() + int(16 * sc), int(30 * sc)))
        S.blit(_cs, (sw - _cs.get_width() - int(26 * sc), int(16 * sc)))


    def draw_replay_list(self):
        """v2.9.3 回放列表：按钮复用主菜单 Button 机制（此前自算 Rect 点不动）"""
        import pygame
        from ui import Button as _RB
        g = self.game
        sc = getattr(g, 'scale', 1.0) or 1.0
        sw, sh = self.screen.get_size()
        self.screen.fill((16, 15, 22))
        _t = g.font_large.render("回放列表", True, (225, 200, 150))
        self.screen.blit(_t, (int(28 * sc), int(22 * sc)))
        _st = g.font_small.render("已保存的录像（死亡 / 通关）", True, (160, 160, 180))
        self.screen.blit(_st, (int(28 * sc), int(66 * sc)))

        _lst = []
        try:
            if hasattr(g, '_sync_saved_replays_from_disk'):
                g._sync_saved_replays_from_disk()
        except Exception:
            pass
        try:
            _lst = list(g.records.data.get('saved_replays', []) or [])
        except Exception:
            pass
        if not _lst:
            _e = g.font.render("还没有保存的回放 —— 在回放页点「保存」即可收藏",
                               True, (150, 150, 165))
            self.screen.blit(_e, (int(28 * sc), int(130 * sc)))

        _cache = getattr(g, 'replay_list_btns', None)
        if _cache is None:
            _cache = {}
            g.replay_list_btns = _cache
        _mp = pygame.mouse.get_pos()
        _mpr = pygame.mouse.get_pressed()
        _touch = getattr(g, 'touch_events', []) or []
        _alive = set()

        _y = int(110 * sc)
        for _i, _r in enumerate(_lst):
            _path = str(_r.get('path') or '')
            _kind = str(_r.get('kind', '') or '')
            _row_y = int(110 + _i * 72)
            if _i >= 7:
                break
            _key = (_path, _i)
            _alive.add(_key)
            _pr, _dr = _cache.get(_key, (None, None))
            if _pr is None:
                _pr = _RB(900, _row_y + 6, 100, 44, "播放",
                          color=(45, 110, 70), hover_color=(70, 160, 100))
                _dr = _RB(1010, _row_y + 6, 100, 44, "删除",
                          color=(110, 50, 50), hover_color=(160, 75, 75))
                _cache[_key] = (_pr, _dr)
            # 行背景
            _rect = pygame.Rect(int(28 * sc), int(_row_y * sc),
                                sw - int(56 * sc), int(64 * sc))
            _col = (90, 170, 120) if _kind == 'victory' else (170, 110, 110)
            pygame.draw.rect(self.screen, (26, 24, 34), _rect, border_radius=8)
            pygame.draw.rect(self.screen, _col, _rect, max(1, int(2 * sc)), border_radius=8)
            _nm = g.font.render(str(_r.get('name', '?')), True, (235, 235, 245))
            self.screen.blit(_nm, (_rect.x + int(12 * sc), _rect.y + int(8 * sc)))
            _meta = f"{_r.get('time', '')} · {_r.get('duration', 0)}s · " + (
                "通关" if _kind == 'victory' else "阵亡")
            _ms = g.font_small.render(_meta, True, (175, 175, 190))
            self.screen.blit(_ms, (_rect.x + int(12 * sc), _rect.y + int(38 * sc)))
            # 按钮点击（渲染层直接处理，同主菜单）
            if _pr.update(_mp, _mpr, _touch, sc):
                try:
                    g.load_saved_replay(_path)
                    return
                except Exception:
                    pass
            if _dr.update(_mp, _mpr, _touch, sc):
                try:
                    g.delete_saved_replay(_path)
                    return
                except Exception:
                    pass
            _fnt = getattr(g, 'font_small', None) or getattr(g, 'font', None)
            try:
                _pr.draw(self.screen, _fnt, sc)
            except Exception:
                pass
            try:
                _dr.draw(self.screen, _fnt, sc)
            except Exception:
                pass

        # 清理已删除条目的按钮
        # v2.9.3：必须跳过 __back__ —— 否则返回按钮每帧被清理重建，
        # Button 的 touch_pressed 跨帧状态丢失，导致"点了没反应"。
        for _k in list(_cache.keys()):
            if _k == "__back__":
                continue
            if _k not in _alive:
                _cache.pop(_k, None)

        # 返回按钮
        _bk = _cache.get('__back__')
        if _bk is None:
            _bk = _RB(28, 640, 180, 56, "返回主菜单",
                      color=(70, 70, 95), hover_color=(100, 100, 130))
            _cache['__back__'] = _bk
        if _bk.update(_mp, _mpr, _touch, sc):
            from config import GameState as _GS
            g.state = _GS.MENU
            return
        _bf = getattr(g, 'font_large', None) or getattr(g, 'font', None)
        try:
            _bk.draw(self.screen, _bf, sc)
        except Exception:
            pass

    def _ui_page_click(self, btns, tag):
        """v2.9.4：新页面统一点击判定

        不依赖 ui.Button 的跨帧 touch_pressed —— 本项目主循环每帧清空
        touch_events，Button 的跨帧触控状态在"只在渲染层 update"的用法下
        并不可靠（down 存下的 tp 会在下一帧前丢失，up 永远等不到配对，
        表现为"按钮点了没反应"）。

        改为自建 pending，且**触控与鼠标分开记账**（v2.9.4 修正）：
        早期版本两者共用同一份 pending，鼠标未按下的分支会把触控刚记下的
        pending 直接 pop 掉，导致触控点击永远不触发。
        返回被点击的 key，无则返回 None。
        """
        import pygame
        g = self.game
        sc = getattr(g, 'scale', 1.0) or 1.0
        pend = getattr(g, '_ui_pending', None)
        if pend is None:
            pend = {}
            g._ui_pending = pend
        tev = list(getattr(g, 'touch_events', []) or [])
        mpos = pygame.mouse.get_pos()
        mpr = pygame.mouse.get_pressed()
        hit = None

        def _rect_of(_b):
            try:
                return _b.get_scaled_rect(sc)
            except Exception:
                return None

        # ---- 触控：down 记账，up 配对 ----
        for _ev in tev:
            try:
                _t = _ev.get("type")
                _p = _ev.get("pos")
            except Exception:
                continue
            if _t == "down":
                for _k, _b in btns.items():
                    _r = _rect_of(_b)
                    if _r is not None and _r.collidepoint(_p):
                        pend[tag + ":t:" + _k] = True
            elif _t == "up":
                for _k, _b in btns.items():
                    _r = _rect_of(_b)
                    if _r is not None and _r.collidepoint(_p):
                        if pend.pop(tag + ":t:" + _k, False):
                            hit = _k
                            break
            if hit is not None:
                break

        # ---- 鼠标：按下记账，抬起配对（独立命名空间，不碰触控 pending）----
        if hit is None:
            if mpr[0]:
                for _k, _b in btns.items():
                    _r = _rect_of(_b)
                    if _r is not None and _r.collidepoint(mpos):
                        pend[tag + ":m:" + _k] = True
            else:
                for _k, _b in btns.items():
                    if pend.pop(tag + ":m:" + _k, None) is None:
                        continue
                    _r = _rect_of(_b)
                    if _r is not None and _r.collidepoint(mpos):
                        hit = _k
                        break

        if hit is not None:
            for _kk in list(pend.keys()):
                if _kk.startswith(tag + ":"):
                    pend.pop(_kk, None)
        # 同步 hover 视觉
        for _k, _b in btns.items():
            try:
                _r = _rect_of(_b)
                if _r is not None:
                    _b.hovered = _r.collidepoint(mpos)
            except Exception:
                pass
        return hit

    # ---------------- v2.9.9 分阶段选择列表 ----------------
    def _setup_sel_field(self, who, kind):
        """当前步骤对应的选中字段名（v2.22.5：支持 P1-P4）"""
        _w = str(who).upper()
        _idx = _w[1:] if _w.startswith("P") and _w[1:].isdigit() else "1"
        if kind == "weapon":
            return "selected_weapon_p%s" % _idx
        return "selected_char_p%s" % _idx

    def _setup_scroll_field(self, who, kind):
        return f"setup_scroll_{kind}_{str(who).lower()}"

    def _draw_setup_pages(self):
        """v2.9.9 分阶段开局：复用单人装备页的列表（点击选中 + 拖动/滚轮滚动）

        此前用的是 scenes/info_pages.InfoPage —— 列表项不支持触控拖动与
        点击命中，玩家看着有很多武器却一个都点不动、也滚不了。
        现在改为与单人「选择装备」页同一套绘制与交互，仅按步骤显示单栏。
        """
        from config import GameState as _GS
        g = self.game
        _st = g.state
        _map = {_GS.MAP_SELECT: ("map", "P1"),
                _GS.WEAPON_SELECT_P1: ("weapon", "P1"),
                _GS.CHARACTER_SELECT_P1: ("char", "P1"),
                _GS.WEAPON_SELECT_P2: ("weapon", "P2"),
                _GS.CHARACTER_SELECT_P2: ("char", "P2"),
                # v2.22.5：同屏 3/4 人
                getattr(_GS, "WEAPON_SELECT_P3", None): ("weapon", "P3"),
                getattr(_GS, "CHARACTER_SELECT_P3", None): ("char", "P3"),
                getattr(_GS, "WEAPON_SELECT_P4", None): ("weapon", "P4"),
                getattr(_GS, "CHARACTER_SELECT_P4", None): ("char", "P4")}
        # v2.10.2：网络联机选人页复用同一套列表 —— 只选自己的武器/角色
        _net_mode = (_st == _GS.NET_LOADOUT)
        if _net_mode:
            _step = str(getattr(g, "net_setup_step", "weapon") or "weapon")
            _info = ("char" if _step == "char" else "weapon", "P1")
        else:
            _info = _map.get(_st)
        if _info is None:
            return False
        _kind, _who = _info
        import pygame
        sc = getattr(g, 'scale', 1.0) or 1.0
        sw, sh = self.screen.get_size()
        self.screen.fill((14, 14, 20))

        # ---- 标题 ----
        if _net_mode:
            _pname = str((getattr(g, "net_cfg", {}) or {}).get("player_name") or "你")
            _title = f"{_pname} · " + ("选择角色" if _kind == "char" else "选择武器")
        else:
            _title = {"map": "选择地图", "weapon": f"{_who} · 选择武器",
                      "char": f"{_who} · 选择角色"}[_kind]
        try:
            _t = g.font_title.render(_title, True, (240, 240, 250))
            self.screen.blit(_t, _t.get_rect(center=(sw // 2, int(34 * sc))))
        except Exception:
            pass
        try:
            if _net_mode:
                _left = max(0, int(getattr(g, "net_select_left", 0) or 0))
                _sub_txt = ("全部玩家选完即开战 · 剩余 %d 秒" % _left)
                _sub_col = (255, 176, 72) if _left <= 8 else (150, 150, 175)
                if getattr(g, "net_selected", False):
                    _sub_txt = "配装已确认，等待其他玩家…"
                    _sub_col = (120, 220, 150)
            else:
                _idx = int(getattr(g, 'setup_index', 0) or 0)
                _tot = len(getattr(g, 'setup_steps', []) or [])
                _sub_txt = f"第 {_idx + 1} / {_tot} 步"
                _sub_col = (150, 150, 175)
            _sub = g.font_small.render(_sub_txt, True, _sub_col)
            self.screen.blit(_sub, _sub.get_rect(center=(sw // 2, int(66 * sc))))
        except Exception:
            pass

        # ---- 数据行 ----
        _locked = {}
        if _kind == "map":
            try:
                from config import STORY_MAP_ORDER, MAP_CONFIGS
                rows = [(_m, MAP_CONFIGS[_m]["name"]) for _m in STORY_MAP_ORDER]
            except Exception:
                rows = []
        elif _kind == "weapon":
            try:
                _wrows = list(g.get_weapon_shop_rows())
                rows = [(_r[0], _r[1]) for _r in _wrows]
                for _r in _wrows:
                    if len(_r) > 5 and _r[5]:
                        _locked[_r[0]] = _r[5]
            except Exception:
                rows = []
        else:
            try:
                _crows = list(g.get_character_shop_rows())
                rows = [(_r[0], CHARACTERS.get(_r[0], {}).get("label", _r[0])) for _r in _crows]
                for _r in _crows:
                    if len(_r) > 6 and _r[6]:
                        _locked[_r[0]] = _r[6]
            except Exception:
                rows = []
        if not rows:
            try:
                _e2 = g.font.render("暂无可选项", True, (170, 170, 190))
                self.screen.blit(_e2, _e2.get_rect(center=(sw // 2, sh // 2)))
            except Exception:
                pass

        # ---- 布局 ----
        _lw = int(sw * 0.62)
        _lx = (sw - _lw) // 2
        _ly = int(96 * sc)
        _lh = sh - _ly - int(120 * sc)
        _row_h = int(56 * sc)
        _visible = max(1, int(_lh // _row_h))
        _sf = self._setup_scroll_field(_who, _kind)
        _scroll = max(0, int(getattr(g, _sf, 0) or 0))
        _max_scroll = max(0, len(rows) - _visible)
        _scroll = min(_scroll, _max_scroll)

        # ---- 输入：拖动滚动 + 点击 ----
        _touch = list(getattr(g, 'touch_events', []) or [])
        _clicked = None
        try:
            for _e in _touch:
                if _e.get("type") == "down":
                    setattr(g, '_setup_drag_y', _e.get("pos", (0, 0))[1])
                    setattr(g, '_setup_drag_base', _scroll)
                    setattr(g, '_setup_drag_x', _e.get("pos", (0, 0))[0])
                elif _e.get("type") == "move":
                    _dy = getattr(g, '_setup_drag_y', None)
                    if _dy is not None:
                        _d = _e.get("pos", (0, 0))[1] - _dy
                        _scroll = int(getattr(g, '_setup_drag_base', 0)
                                      - _d / max(1.0, _row_h))
                        _scroll = max(0, min(_max_scroll, _scroll))
                elif _e.get("type") == "up":
                    _p = _e.get("pos", (0, 0))
                    _dy0 = getattr(g, '_setup_drag_y', None)
                    if _dy0 is not None and abs(_p[1] - _dy0) < 14:
                        _clicked = _p
                    setattr(g, '_setup_drag_y', None)
        except Exception:
            pass
        try:
            for _e in getattr(g, 'scroll_events', []) or []:
                _scroll = max(0, min(_max_scroll, _scroll - int(_e)))
        except Exception:
            pass
        setattr(g, _sf, _scroll)

        # ---- 列表绘制 ----
        try:
            pygame.draw.rect(self.screen, (20, 20, 28),
                             (_lx, _ly, _lw, _lh), border_radius=10)
            pygame.draw.rect(self.screen, (70, 70, 95),
                             (_lx, _ly, _lw, _lh), 2, border_radius=10)
        except Exception:
            pass

        _sel_field = None
        if _net_mode:
            # 联机：选择存在自己的临时字段里（不污染单机/同屏双人的选中项）
            if _kind == "weapon":
                if getattr(g, "net_sel_weapon", None) is None and rows:
                    _defw = (getattr(g, "net_cfg", {}) or {}).get("weapon")
                    g.net_sel_weapon = next(
                        (v for v, n in rows if n == _defw), rows[0][0])
                _cur = getattr(g, "net_sel_weapon", None)
            else:
                if getattr(g, "net_sel_char", None) is None and rows:
                    _defc = (getattr(g, "net_cfg", {}) or {}).get("character")
                    g.net_sel_char = (_defc if any(v == _defc for v, _ in rows)
                                      else rows[0][0])
                _cur = getattr(g, "net_sel_char", None)
        else:
            _sel_field = self._setup_sel_field(_who, _kind)
            _cur = getattr(g, _sel_field, None)
            # v2.22.5：P2-P4 第一次进来默认沿用 P1 的选择（不空白，点一下就能改）
            try:
                if _cur is None and str(_who).upper() != "P1":
                    _p1f = ("selected_weapon_p1" if _kind == "weapon"
                            else "selected_char_p1")
                    _cur = getattr(g, _p1f, None)
                    if _cur is not None:
                        setattr(g, _sel_field, _cur)
            except Exception:
                pass
        for _i, (_val, _name) in enumerate(rows[_scroll:_scroll + _visible]):
            _ry = _ly + _i * _row_h
            _rect = pygame.Rect(_lx + 6, _ry + 3, _lw - 12, _row_h - 8)
            _is_sel = (_cur == _val)
            try:
                pygame.draw.rect(self.screen,
                                 (38, 45, 70) if _is_sel else (30, 30, 42),
                                 _rect, border_radius=8)
                if _is_sel:
                    pygame.draw.rect(self.screen, (255, 200, 70), _rect, 2,
                                     border_radius=8)
                _lk = _locked.get(_val)
                _ncol = ((255, 120, 120) if _lk else
                         ((255, 255, 255) if _is_sel else (190, 190, 205)))
                _nt = g.font.render(str(_name), True, _ncol)
                self.screen.blit(_nt, (_rect.x + 12, _rect.y + 12))
                if _lk:
                    _lkt = g.font_small.render(str(_lk), True, (255, 120, 120))
                    self.screen.blit(_lkt, _lkt.get_rect(
                        midright=(_rect.right - 10, _rect.centery)))
            except Exception:
                pass
            # v2.9.9：命中判定按**行索引**而非严格矩形碰撞 ——
            # 行与行之间有 8px 间隙，严格碰撞会让点在缝隙上的操作完全无响应。
            _hit = False
            if _clicked:
                _hit = _rect.collidepoint(_clicked)
                if not _hit and _lx <= _clicked[0] <= _lx + _lw \
                        and _ly <= _clicked[1] <= _ly + _lh:
                    _hit = (int((_clicked[1] - _ly) // _row_h) == _i)
            if _hit and not _locked.get(_val):
                try:
                    if _net_mode:
                        if _kind == "weapon":
                            g.net_sel_weapon = _val
                        else:
                            g.net_sel_char = _val
                    else:
                        setattr(g, _sel_field, _val)
                        g.setup_choice_made = True
                except Exception:
                    pass

        if _max_scroll > 0:
            try:
                _bx = _lx + _lw - 10
                _th = max(18, int(_lh * (_visible / max(1, len(rows)))))
                _ty = _ly + int((_lh - _th) * (_scroll / _max_scroll))
                pygame.draw.rect(self.screen, (60, 60, 90), (_bx, _ly, 5, _lh))
                pygame.draw.rect(self.screen, (150, 150, 200), (_bx, _ty, 5, _th))
                _h2 = g.font_small.render(f"拖动滚动 {_scroll + 1}/{len(rows)}",
                                          True, (150, 150, 175))
                self.screen.blit(_h2, (_lx + 12, _ly + _lh - int(18 * sc)))
            except Exception:
                pass

        # ---- 流程按钮 ----
        _btns = getattr(g, 'setup_page_btns', None) or {}
        _hits = self._ui_page_click(_btns, "setup")
        _detail_mode = getattr(g, 'info_page_back', None) is not None
        _last = int(getattr(g, 'setup_index', 0)) >= \
            len(getattr(g, 'setup_steps', []) or []) - 1
        try:
            if _net_mode:
                _btns["next"].text = ("确定开战" if _kind == "char" else "下一步")
                _btns["back"].text = ("上一步" if _kind == "char" else "离开房间")
            else:
                _btns["next"].text = ("返回" if _detail_mode else
                                      ("开始游戏" if _last else "下一步"))
                _btns["back"].text = "上一步"
        except Exception:
            pass
        for _k in ("next", "back"):
            _b = _btns.get(_k)
            if _b is None:
                continue
            _b.visible = (not _detail_mode) if _k == "back" else True
            _b.enabled = True
            if _hits == _k:
                if _net_mode:
                    # 联机选人：不启动本地对局，只推进自己的配装流程
                    try:
                        if _k == "next":
                            if _kind == "char":
                                _wn = (Weapon(g.net_sel_weapon).name
                                       if getattr(g, "net_sel_weapon", None) is not None
                                       else (g.net_cfg.get("weapon") or "手枪"))
                                _cn = (getattr(g, "net_sel_char", None)
                                       or g.net_cfg.get("character") or "幸存者")
                                g.net_confirm_loadout(_wn, _cn)
                                g.net_toast("配装已确认，等待其他玩家…", 2)
                            else:
                                g.net_setup_step = "char"
                        else:
                            if _kind == "char":
                                g.net_setup_step = "weapon"
                            else:
                                g.net_leave_session()
                                g.state = _GS.NET_ROOM_LIST
                    except Exception:
                        pass
                    return True
                if _k == "next":
                    if getattr(g, 'info_page_back', None) is not None:
                        _back = g.info_page_back
                        g.info_page_back = None
                        g.state = _back
                        return True
                    _nx = g.setup_next()
                    if _nx is None:
                        try:
                            g.start_game()
                        except Exception:
                            pass
                    else:
                        _st2 = g.setup_state_for(_nx)
                        if _st2 is not None:
                            g.state = _st2
                else:
                    _pv = g.setup_back()
                    _st3 = g.setup_state_for(_pv)
                    if _st3 is not None:
                        g.state = _st3
                return True
            _f = getattr(g, 'font_large', None) or getattr(g, 'font', None)
            try:
                _b.draw(self.screen, _f, sc)
            except Exception:
                pass
        return True


    def _open_info_page(self, kind, who="P1"):
        """v2.9.3：打开武器/角色详情页（独立页面，可返回）"""
        try:
            from config import GameState as _GS
            g = self.game
            g.info_page_kind = str(kind)
            g.info_page_who = str(who)
            g.info_page_back = g.state
            _wi = str(who).upper()
            _i = _wi[1:] if _wi.startswith("P") and _wi[1:].isdigit() else "1"
            _wst = getattr(_GS, "WEAPON_SELECT_P" + _i, None) or _GS.WEAPON_SELECT_P1
            _cst = getattr(_GS, "CHARACTER_SELECT_P" + _i, None) or _GS.CHARACTER_SELECT_P1
            g.state = _wst if kind == "weapon" else _cst
        except Exception:
            pass

    def _draw_equip_select(self):
        """局外装备选择界面：两栏列表（点击仅选中）+ 每栏底部独立'解锁/升级'大按钮，避免误触"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        g = self.game

        title_txt = "玩家2 · 选择装备" if g.equip_p2_phase else "选择装备"
        title = self.game.font_title.render(title_txt, True, WHITE)
        self.screen.blit(title, title.get_rect(center=(sw // 2, int(30 * scale))))

        # 金币余额
        coin_txt = self.game.font.render(f"金币: {g.records.get_coins()}", True, GOLD)
        self.screen.blit(coin_txt, coin_txt.get_rect(topright=(sw - 40, int(16 * scale))))

        # 当前选择
        cur_weapon_name = Weapon(g.selected_weapon).name if g.selected_weapon else "-"
        cur_char = g.selected_character or "幸存者"
        sel_txt = self.game.font.render(f"当前武器: {cur_weapon_name} Lv.{g.selected_weapon_level}    角色: {cur_char} Lv.{g.records.get_character_level(cur_char)}", True, GREEN)
        self.screen.blit(sel_txt, sel_txt.get_rect(center=(sw // 2, int(58 * scale))))

        mouse_pos = pygame.mouse.get_pos()
        clicked = None
        for ev in g.touch_events:
            if ev["type"] == "up":
                clicked = ev["pos"]
                break

        # ================== 武器栏 ==================
        wx, wy, ww, wh = int(40 * scale), int(88 * scale), int(600 * scale), int(330 * scale)
        pygame.draw.rect(self.screen, (20, 20, 28), (wx, wy, ww, wh), border_radius=10)
        pygame.draw.rect(self.screen, (70, 70, 95), (wx, wy, ww, wh), 2, border_radius=10)
        # v2.8.9：武器不再能直接购买，只能通过「军械库补给」抽取
        w_title = self.game.font.render("武器 (点击选中 · 仅可抽取)", True, WHITE)
        self.screen.blit(w_title, (wx + 12, wy + 6))
        rows = g.get_weapon_shop_rows()
        row_h = int(58 * scale)
        header_h = int(30 * scale)
        list_top = wy + header_h
        list_h = wh - header_h
        visible = max(1, int(list_h // row_h))
        max_scroll = max(0, len(rows) - visible)
        scroll_i = max(0, int(g.equip_weapon_scroll))
        scroll_i = min(scroll_i, max_scroll)
        g.equip_weapon_scroll = scroll_i
        rows_vis = rows[scroll_i: scroll_i + visible]
        for i, (wt, name, price, owned, level, locked, desc) in enumerate(rows_vis):
            ry = list_top + i * row_h
            rect = pygame.Rect(wx + 6, ry + 3, ww - 12, row_h - 8)
            is_sel = (g.selected_weapon == wt)
            color = (38, 45, 70) if is_sel else (30, 30, 42)
            pygame.draw.rect(self.screen, color, rect, border_radius=8)
            if is_sel:
                pygame.draw.rect(self.screen, GOLD, rect, 2, border_radius=8)
            ncol = LIGHT_GRAY if locked else WHITE
            n_txt = self.game.font_small.render(name, True, ncol)
            self.screen.blit(n_txt, (rect.x + 10, rect.y + 8))
            if locked:
                st = self.game.font_small.render(locked, True, CRIMSON)
            elif owned:
                st = self.game.font_small.render(f"Lv.{level}", True, GREEN)
            else:
                st = self.game.font_small.render(f"{price}金币", True, GOLD)
            self.screen.blit(st, (rect.x + 10, rect.y + 28))
            if is_sel and not locked:
                d = self.game.font_small.render(desc if len(desc) <= 20 else desc[:20] + "…", True, LIGHT_GRAY)
                self.screen.blit(d, (rect.x + 110, rect.y + 8))
            # 行点击仅选中（解锁/升级在下方独立按钮）
            if clicked and rect.collidepoint(clicked):
                g.selected_weapon = wt
                g.selected_weapon_level = level if owned else 1
            if rect.collidepoint(mouse_pos) and not is_sel:
                pygame.draw.rect(self.screen, (75, 75, 100), rect, 2, border_radius=8)
        if max_scroll > 0:
            hint = self.game.font_small.render(f"↑↓滚动 {scroll_i + 1}/{len(rows)}", True, LIGHT_GRAY)
            self.screen.blit(hint, (wx + 12, wy + wh - 18))
            # 滚动条（图鉴式）
            bar_x = wx + ww - 10
            bar_y = list_top
            bar_h = list_h
            thumb_h = max(18, int(bar_h * (visible / len(rows))))
            thumb_y = bar_y + int((bar_h - thumb_h) * (scroll_i / max_scroll)) if max_scroll > 0 else bar_y
            pygame.draw.rect(self.screen, (60, 60, 90), (bar_x, bar_y, 5, bar_h))
            pygame.draw.rect(self.screen, (150, 150, 200), (bar_x, thumb_y, 5, thumb_h))

        # 武器操作按钮（独立大按钮，针对当前选中武器）
        sel_w_row = next((r for r in rows if r[0] == g.selected_weapon), None)
        w_op = None
        if sel_w_row:
            _wname, _wprice, _wowned, _wlevel, _wlocked = sel_w_row[1], sel_w_row[2], sel_w_row[3], sel_w_row[4], sel_w_row[5]
            if _wlocked:
                w_op = ("disabled", f"未解锁: {_wlocked}")
            elif not _wowned:
                # v2.9.2：武器不可直购——只能从军械库补给抽取
                w_op = ("disabled", f"{_wname} 未解锁 · 需补给抽取")
            elif _wlevel < 5:
                # v2.9.2：也不可直接升级——重复抽取自动叠加等级
                w_op = ("disabled", f"{_wname} Lv.{_wlevel} · 重复抽取可叠加")
            else:
                w_op = ("disabled", f"{_wname} 已满级 Lv.5")
        w_op_rect = pygame.Rect(wx + 6, wy + wh + 8, ww - 12, int(54 * scale))
        w_op_enabled = w_op and w_op[0] != "disabled"
        if w_op_enabled:
            pygame.draw.rect(self.screen, (45, 80, 45), w_op_rect, border_radius=10)
            pygame.draw.rect(self.screen, GREEN, w_op_rect, 2, border_radius=10)
        else:
            pygame.draw.rect(self.screen, (50, 50, 55), w_op_rect, border_radius=10)
            pygame.draw.rect(self.screen, GRAY, w_op_rect, 2, border_radius=10)
        w_otxt = self.game.font.render(w_op[1] if w_op else "请选择武器", True, WHITE if w_op_enabled else LIGHT_GRAY)
        self.screen.blit(w_otxt, w_otxt.get_rect(center=w_op_rect.center))
        # v2.9.3：武器详情页入口（数值 / 机制 / 背景故事 / 与初始对比）
        try:
            from ui import Button as _DB
            if 'wdetail' not in getattr(self.game, 'equip_detail_btns', {}):
                self.game.equip_detail_btns = getattr(self.game, 'equip_detail_btns', {})
                self.game.equip_detail_btns['wdetail'] = _DB(
                    wx + 6, wy + wh + 70, 180, 48, "武器详情",
                    color=(60, 80, 120), hover_color=(90, 120, 170))
                self.game.equip_detail_btns['cdetail'] = _DB(
                    cx + 6, cy + ch + 70, 180, 48, "角色详情",
                    color=(60, 80, 120), hover_color=(90, 120, 170))
            _wb = self.game.equip_detail_btns.get('wdetail')
            if _wb is not None:
                import pygame as _pg
                if _wb.update(_pg.mouse.get_pos(), _pg.mouse.get_pressed(),
                              getattr(self.game, 'touch_events', []), scale):
                    self._open_info_page("weapon", "P1")
                _wb.draw(self.screen, self.game.font, scale)
            _cb = self.game.equip_detail_btns.get('cdetail')
            if _cb is not None:
                import pygame as _pg2
                if _cb.update(_pg2.mouse.get_pos(), _pg2.mouse.get_pressed(),
                              getattr(self.game, 'touch_events', []), scale):
                    self._open_info_page("char", "P1")
                _cb.draw(self.screen, self.game.font, scale)
        except Exception:
            pass
        if clicked and w_op_enabled and w_op_rect.collidepoint(clicked):
            if w_op[0] == "unlock":
                res = g.equip_buy_weapon(g.selected_weapon)
                g.equip_hover = {"ok": f"已解锁 {_wname}", "no_coin": "金币不足",
                                 "locked_wang": "需先击败王某", "owned": "已拥有",
                                 "gacha_only": "武器仅可通过「军械库补给」抽取获得"}.get(res, "")
            else:
                # v2.9.2：升级入口同样关闭，一律提示走抽取
                res = g.upgrade_weapon_shop(g.selected_weapon)
                g.equip_hover = {"gacha_only": "武器升级只能靠重复抽取叠加",
                                 "ok": f"{_wname} 升至 Lv.{g.records.get_weapon_level(g.selected_weapon.name)}",
                                 "no_coin": "金币不足", "max": "已满级"}.get(res, "")

        # ================== 角色栏 ==================
        cx, cy, cw, ch = int(660 * scale), int(88 * scale), int(580 * scale), int(330 * scale)
        pygame.draw.rect(self.screen, (20, 20, 28), (cx, cy, cw, ch), border_radius=10)
        pygame.draw.rect(self.screen, (70, 70, 95), (cx, cy, cw, ch), 2, border_radius=10)
        c_title = self.game.font.render("角色 (点击选中)", True, WHITE)
        self.screen.blit(c_title, (cx + 12, cy + 6))
        crows = g.get_character_shop_rows()
        c_row_h = int(78 * scale)
        c_visible = max(1, int((ch - header_h) // c_row_h))
        c_max_scroll = max(0, len(crows) - c_visible)
        c_scroll = max(0, int(g.equip_character_scroll))
        c_scroll = min(c_scroll, c_max_scroll)
        g.equip_character_scroll = c_scroll
        crows_vis = crows[c_scroll: c_scroll + c_visible]
        for i, (cname, cprice, cowned, clevel, cdesc, cability, clocked) in enumerate(crows_vis):
            ry = cy + header_h + i * c_row_h
            rect = pygame.Rect(cx + 6, ry + 3, cw - 12, c_row_h - 10)
            is_sel = (g.selected_character == cname or (g.selected_character is None and cname == "幸存者"))
            color = (38, 45, 70) if is_sel else (30, 30, 42)
            pygame.draw.rect(self.screen, color, rect, border_radius=8)
            if is_sel:
                pygame.draw.rect(self.screen, GOLD, rect, 2, border_radius=8)
            ncol = LIGHT_GRAY if clocked else WHITE
            _label = CHARACTERS.get(cname, {}).get("label", cname)
            n_txt = self.game.font_small.render(_label, True, ncol)
            self.screen.blit(n_txt, (rect.x + 10, rect.y + 6))
            ab = self.game.font_small.render(cability, True, LIGHT_GRAY)
            self.screen.blit(ab, (rect.x + 10, rect.y + 24))
            if clocked:
                st = self.game.font_small.render(clocked, True, CRIMSON)
            elif cowned:
                st = self.game.font_small.render(f"Lv.{clevel}", True, GREEN)
            else:
                st = self.game.font_small.render(f"{cprice}金币", True, GOLD)
            self.screen.blit(st, (rect.x + 10, rect.y + 46))
            # 行点击仅选中
            if clicked and rect.collidepoint(clicked):
                g.selected_character = cname
            if rect.collidepoint(mouse_pos) and not is_sel:
                pygame.draw.rect(self.screen, (75, 75, 100), rect, 2, border_radius=8)
        if c_max_scroll > 0:
            c_hint = self.game.font_small.render(f"↑↓滚动 {c_scroll + 1}/{len(crows)}", True, LIGHT_GRAY)
            self.screen.blit(c_hint, (cx + 12, cy + ch - 18))
            # 滚动条（图鉴式）
            c_bar_x = cx + cw - 10
            c_bar_y = cy + header_h
            c_bar_h = ch - header_h
            c_thumb_h = max(18, int(c_bar_h * (c_visible / len(crows))))
            c_thumb_y = c_bar_y + int((c_bar_h - c_thumb_h) * (c_scroll / c_max_scroll)) if c_max_scroll > 0 else c_bar_y
            pygame.draw.rect(self.screen, (60, 60, 90), (c_bar_x, c_bar_y, 5, c_bar_h))
            pygame.draw.rect(self.screen, (150, 150, 200), (c_bar_x, c_thumb_y, 5, c_thumb_h))

        # 角色操作按钮（独立大按钮，针对当前选中角色）
        sel_c = g.selected_character or "幸存者"
        sel_c_row = next((r for r in crows if r[0] == sel_c), None)
        c_op = None
        if sel_c_row:
            _cname, _cprice, _cowned, _clevel, _clocked = sel_c_row[0], sel_c_row[1], sel_c_row[2], sel_c_row[3], sel_c_row[6]
            if _clocked:
                c_op = ("disabled", f"未解锁: {_clocked}")
            elif not _cowned:
                c_op = ("unlock", f"解锁 {CHARACTERS.get(_cname, {}).get('label', _cname)}  {_cprice}金币")
            elif _clevel < 5:
                _cup = g.get_character_upgrade_price(_cname)
                c_op = ("upgrade", f"升级 {CHARACTERS.get(_cname, {}).get('label', _cname)} 至Lv.{_clevel + 1}  {_cup}金币")
            else:
                c_op = ("disabled", f"{CHARACTERS.get(_cname, {}).get('label', _cname)} 已满级 Lv.5")
        c_op_rect = pygame.Rect(cx + 6, cy + ch + 8, cw - 12, int(54 * scale))
        c_op_enabled = c_op and c_op[0] != "disabled"
        if c_op_enabled:
            pygame.draw.rect(self.screen, (45, 80, 45), c_op_rect, border_radius=10)
            pygame.draw.rect(self.screen, GREEN, c_op_rect, 2, border_radius=10)
        else:
            pygame.draw.rect(self.screen, (50, 50, 55), c_op_rect, border_radius=10)
            pygame.draw.rect(self.screen, GRAY, c_op_rect, 2, border_radius=10)
        c_otxt = self.game.font.render(c_op[1] if c_op else "请选择角色", True, WHITE if c_op_enabled else LIGHT_GRAY)
        self.screen.blit(c_otxt, c_otxt.get_rect(center=c_op_rect.center))
        if clicked and c_op_enabled and c_op_rect.collidepoint(clicked):
            if c_op[0] == "unlock":
                res = g.equip_buy_character(_cname)
                g.equip_hover = {"ok": f"已解锁 {_cname}", "no_coin": "金币不足",
                                 "locked_wang": "需先击败王某", "owned": "已拥有"}.get(res, "")
            else:
                res = g.upgrade_character_shop(_cname)
                g.equip_hover = {"ok": f"{_cname} 升至 Lv.{g.records.get_character_level(_cname)}",
                                 "no_coin": "金币不足", "max": "已满级"}.get(res, "")

        # ================== 地图选择（故事模式） ==================
        if g.config.game_mode == GameMode.STORY:
            map_label = self.game.font.render("故事地图:", True, WHITE)
            self.screen.blit(map_label, map_label.get_rect(center=(sw // 2 - int(230 * scale), int(505 * scale))))
            mx = sw // 2 - int(150 * scale)
            for mi, m in enumerate(STORY_MAP_ORDER):
                unlocked = g.records.is_map_unlocked(m.name)
                mrect = pygame.Rect(mx + mi * 105, int(490 * scale), 95, 32)
                mcol = (30, 70, 35) if unlocked else (45, 45, 55)
                pygame.draw.rect(self.screen, mcol, mrect, border_radius=8)
                mname = MAP_CONFIGS[m]["name"]
                mtxt = self.game.font_small.render(mname if len(mname) <= 3 else mname[:3], True, WHITE if unlocked else (90, 90, 100))
                self.screen.blit(mtxt, mtxt.get_rect(center=mrect.center))
                if g.selected_map_for_story == m:
                    pygame.draw.rect(self.screen, GOLD, mrect, 2, border_radius=8)
                if clicked and mrect.collidepoint(clicked) and unlocked:
                    g.selected_map_for_story = m

        # 悬停/反馈信息
        if g.equip_hover:
            ht = self.game.font_small.render(g.equip_hover, True, ORANGE)
            self.screen.blit(ht, ht.get_rect(center=(sw // 2, int(82 * scale))))
            g.equip_hover = None

        # ================== 底部按钮：开始 / 返回 ==================
        start_rect = pygame.Rect(sw // 2 - int(175 * scale), int(545 * scale), int(350 * scale), int(56 * scale))
        pygame.draw.rect(self.screen, (40, 90, 40), start_rect, border_radius=12)
        pygame.draw.rect(self.screen, GREEN, start_rect, 2, border_radius=12)
        stxt = self.game.font.render("开始游戏", True, WHITE)
        self.screen.blit(stxt, stxt.get_rect(center=start_rect.center))
        # v2.8.9：军械库补给入口（武器唯一获取途径）
        gacha_rect = pygame.Rect(sw // 2 + int(190 * scale), int(545 * scale),
                                 int(230 * scale), int(56 * scale))
        pygame.draw.rect(self.screen, (70, 50, 90), gacha_rect, border_radius=12)
        pygame.draw.rect(self.screen, (200, 150, 255), gacha_rect, 2, border_radius=12)
        _gt = self.game.font.render("军械库补给", True, (230, 200, 255))
        self.screen.blit(_gt, _gt.get_rect(center=gacha_rect.center))
        _g2 = self.game.font_small.render("（抽取武器）", True, (180, 160, 210))
        self.screen.blit(_g2, _g2.get_rect(center=(gacha_rect.centerx,
                                                   gacha_rect.centery + int(18 * scale))))
        back_rect = pygame.Rect(sw // 2 - int(175 * scale), int(612 * scale), int(350 * scale), int(44 * scale))
        pygame.draw.rect(self.screen, (60, 50, 50), back_rect, border_radius=10)
        pygame.draw.rect(self.screen, GRAY, back_rect, 2, border_radius=10)
        btxt = self.game.font_small.render("返回难度选择", True, LIGHT_GRAY)
        self.screen.blit(btxt, btxt.get_rect(center=back_rect.center))

        if clicked:
            if start_rect.collidepoint(clicked):
                g.equip_confirm()
            elif gacha_rect.collidepoint(clicked):
                try:
                    g.gacha_init()
                    g.state = GameState.GACHA
                except Exception:
                    pass
            elif back_rect.collidepoint(clicked):
                g.state = GameState.DIFFICULTY_SELECT

    def _draw_text_viewer(self):
        """渲染可拾取文本查看界面"""
        from codex import PICKABLE_TEXTS
        from ui import ScrollablePanel
        
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        
        # 半透明遮罩
        overlay = _sc.overlay("text_viewer", (sw, sh)) or pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))
        
        # 面板
        panel_w = int(sw * 0.7)
        panel_h = int(sh * 0.8)
        panel_x = (sw - panel_w) // 2
        panel_y = (sh - panel_h) // 2
        
        pygame.draw.rect(self.screen, (25, 25, 35), (panel_x, panel_y, panel_w, panel_h), border_radius=8)
        pygame.draw.rect(self.screen, (180, 160, 100), (panel_x, panel_y, panel_w, panel_h), 3, border_radius=8)
        
        # 获取文本数据
        text_id = self.game.current_viewing_text
        text_data = PICKABLE_TEXTS.get(text_id, {})
        title = text_data.get("title", "未知文本")
        category = text_data.get("category", "")
        content_text = text_data.get("content", "")
        
        # 标题
        title_surf = self.game.font_large.render(title, True, (255, 230, 150))
        self.screen.blit(title_surf, (panel_x + 30, panel_y + 25))
        
        # 分类标签
        if category:
            cat_surf = self.game.font_small.render(f"[{category}]", True, (180, 160, 100))
            self.screen.blit(cat_surf, (panel_x + 30, panel_y + 65))
        
        # 使用 ScrollablePanel 显示内容
        content_x = panel_x + 30
        content_y = panel_y + 100
        content_w = panel_w - 60
        content_h = panel_h - 160
        
        if not hasattr(self.game, '_text_viewer_panel') or self.game._text_viewer_panel is None:
            self.game._text_viewer_panel = ScrollablePanel(
                content_x, content_y, content_w, content_h,
                title="", font=self.game.font_small, title_font=self.game.font_large
            )
        
        panel = self.game._text_viewer_panel
        panel.x = content_x
        panel.y = content_y
        panel.width = content_w
        panel.height = content_h
        panel.title = ""
        panel.set_content(content_text)
        
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        panel.handle_mouse(mouse_pos, mouse_pressed)
        if hasattr(self.game, 'touch_events'):
            panel.handle_touch(self.game.touch_events)
        panel.draw(self.screen)
        
        # 关闭按钮
        btn_w = int(120 * scale)
        btn_h = int(40 * scale)
        btn_x = panel_x + panel_w - btn_w - 30
        btn_y = panel_y + panel_h - btn_h - 20
        
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        btn_rect = pygame.Rect(btn_x, btn_y, btn_w, btn_h)
        
        btn_color = (80, 60, 30) if btn_rect.collidepoint(mouse_pos) else (60, 45, 20)
        pygame.draw.rect(self.screen, btn_color, btn_rect, border_radius=4)
        pygame.draw.rect(self.screen, (180, 160, 100), btn_rect, 2, border_radius=4)
        
        btn_text = self.game.font_small.render("关闭 (E)", True, (255, 230, 150))
        text_rect = btn_text.get_rect(center=btn_rect.center)
        self.screen.blit(btn_text, text_rect)
        
        # 点击关闭
        was_pressed = getattr(self.game, '_text_close_was_pressed', False)
        if mouse_pressed[0] and btn_rect.collidepoint(mouse_pos) and not was_pressed:
            self.game.state = getattr(self.game, 'prev_state', __import__('config').GameState.PLAYING)
            self.game.current_viewing_text = None
        self.game._text_close_was_pressed = mouse_pressed[0]
        
        # 提示文字
        hint = "按 E / ESC / 空格 关闭"
        hint_surf = self.game.font_small.render(hint, True, (150, 150, 150))
        self.screen.blit(hint_surf, (panel_x + 30, panel_y + panel_h - 35))

    def _draw_update(self):
        """渲染自动更新界面"""
        import updater
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height

        self.screen.fill(VOID_BLACK)

        # 标题
        title = self.game.font_title.render("自动更新", True, GREEN)
        title_rect = title.get_rect(center=(sw // 2, int(80 * scale)))
        self.screen.blit(title, title_rect)

        # 当前版本
        current_ver = getattr(self.game, 'current_version_str', '1.0.0')
        ver_text = self.game.font.render(f"当前版本: v{current_ver}", True, GRAY)
        ver_rect = ver_text.get_rect(center=(sw // 2, int(130 * scale)))
        self.screen.blit(ver_text, ver_rect)

        # 获取更新状态
        status = updater.get_update_status()
        latest_ver = status.get("latest_version")
        is_checking = status.get("checking", False)
        is_downloading = status.get("downloading", False)
        is_extracting = status.get("extracting", False)
        progress = status.get("download_progress", 0.0)
        apply_progress = status.get("apply_progress", 0.0)
        apply_phase = status.get("apply_phase", "")
        pending_count = status.get("pending_count", 0)
        cache_reused = status.get("cache_reused", False)
        error = status.get("error")
        changelog = status.get("changelog", "")
        update_available = status.get("update_available", False)
        downloaded = status.get("downloaded_bytes", 0)
        total = status.get("total_bytes", 0)
        speed = status.get("download_speed", 0)

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        # 状态文本
        status_y = int(170 * scale)
        if error:
            status_text = self.game.font.render(f"错误: {error}", True, RED)
        elif is_checking:
            status_text = self.game.font.render("正在检查更新...", True, YELLOW)
        elif is_downloading:
            pct = int(progress * 100)
            status_text = self.game.font.render(
                f"下载中... {pct}% ({updater.format_size(downloaded)}/{updater.format_size(total)})",
                True, CYAN
            )
        elif is_extracting:
            pct2 = int(apply_progress * 100)
            phase_txt = apply_phase or "正在应用更新..."
            status_text = self.game.font.render(f"{phase_txt} {pct2}%", True, YELLOW)
        elif update_available and latest_ver:
            status_text = self.game.font.render(f"发现新版本: v{latest_ver}", True, GREEN)
        elif latest_ver and not update_available:
            status_text = self.game.font.render("已是最新版本", True, GREEN)
        else:
            status_text = self.game.font.render(getattr(self.game, 'update_status_text', ''), True, GRAY)

        status_rect = status_text.get_rect(center=(sw // 2, status_y))
        self.screen.blit(status_text, status_rect)

        # 下载速度
        if is_downloading and speed > 0:
            speed_text = self.game.font_small.render(f"速度: {updater.format_speed(speed)}", True, LIGHT_GRAY)
            speed_rect = speed_text.get_rect(center=(sw // 2, status_y + 30))
            self.screen.blit(speed_text, speed_rect)

        # 进度条
        if is_downloading or (progress > 0 and progress < 1):
            bar_width = int(400 * scale)
            bar_height = int(25 * scale)
            bar_x = (sw - bar_width) // 2
            bar_y = int(220 * scale)

            pygame.draw.rect(self.screen, DARK_GRAY, (bar_x, bar_y, bar_width, bar_height), border_radius=5)
            fill_width = int(bar_width * progress)
            if fill_width > 0:
                pygame.draw.rect(self.screen, CYAN, (bar_x, bar_y, fill_width, bar_height), border_radius=5)
            pygame.draw.rect(self.screen, WHITE, (bar_x, bar_y, bar_width, bar_height), 2, border_radius=5)
            pct_text = self.game.font_small.render(f"{int(progress * 100)}%", True, WHITE)
            pct_rect = pct_text.get_rect(center=(sw // 2, bar_y + bar_height // 2))
            self.screen.blit(pct_text, pct_rect)

        # 应用阶段进度条（is_extracting 或应用进行中）
        if is_extracting or (apply_progress > 0 and apply_progress < 1):
            bar_width = int(400 * scale)
            bar_height = int(25 * scale)
            bar_x = (sw - bar_width) // 2
            bar_y = int(260 * scale)
            pygame.draw.rect(self.screen, DARK_GRAY, (bar_x, bar_y, bar_width, bar_height), border_radius=5)
            fill_width = int(bar_width * apply_progress)
            if fill_width > 0:
                pygame.draw.rect(self.screen, (255, 170, 60), (bar_x, bar_y, fill_width, bar_height), border_radius=5)
            pygame.draw.rect(self.screen, WHITE, (bar_x, bar_y, bar_width, bar_height), 2, border_radius=5)
            pct2_text = self.game.font_small.render(f"应用 {int(apply_progress * 100)}%", True, WHITE)
            pct2_rect = pct2_text.get_rect(center=(sw // 2, bar_y + bar_height // 2))
            self.screen.blit(pct2_text, pct2_rect)
            if pending_count > 0:
                pend_txt = self.game.font_small.render(
                    f"{pending_count} 个被占用文件将在重启后自动生效", True, LIGHT_GRAY)
                self.screen.blit(pend_txt, pend_txt.get_rect(center=(sw // 2, bar_y + bar_height + 20)))

        # 复用缓存提示
        if cache_reused and not is_downloading and not is_extracting:
            cache_txt = self.game.font_small.render("已复用已下载的更新包（未重复下载）", True, CYAN)
            self.screen.blit(cache_txt, cache_txt.get_rect(center=(sw // 2, int(320 * scale))))

        # 更新日志
        if changelog and update_available:
            log_y = int(270 * scale)
            log_title = self.game.font.render("更新日志:", True, GOLD)
            self.screen.blit(log_title, (int(100 * scale), log_y))

            log_lines = []
            for line in changelog.split('\n'):
                if not line.strip():
                    continue  # 跳过空行，避免渲染空串崩溃
                if len(line) > 60:
                    log_lines.append(line[:60])
                    log_lines.append(line[60:])
                else:
                    log_lines.append(line)

            for i, line in enumerate(log_lines[:10]):
                line_surf = self.game.font_small.render(line, True, LIGHT_GRAY)
                self.screen.blit(line_surf, (int(100 * scale), log_y + 30 + i * 22))

        # 按钮
        btn_y = 450  # BASE 坐标，Button.get_scaled_rect 内部乘 scale
        if not is_downloading and not is_extracting:
            check_btn = getattr(self.game, 'update_check_btn', None)
            if check_btn:
                check_btn.base_y = btn_y
                if check_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                    self.game.update_status_text = "正在检查更新..."
                    import threading
                    def _check():
                        result = updater.check_for_updates()
                        if result:
                            latest, url, log = result
                            current = updater.get_current_version()
                            if updater.is_newer_version(latest, current):
                                updater.UPDATE_STATE["update_available"] = True
                                self.game.update_status_text = f"发现新版本 v{latest}"
                            else:
                                self.game.update_status_text = "已是最新版本"
                        else:
                            self.game.update_status_text = updater.UPDATE_STATE.get("error", "检查失败")
                    threading.Thread(target=_check, daemon=True).start()
                check_btn.draw(self.screen, self.game.font_large, scale)

            if update_available and not is_checking:
                dl_btn = getattr(self.game, 'update_download_btn', None)
                if dl_btn:
                    dl_btn.base_y = btn_y + 70
                    if dl_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                        self.game.update_status_text = "开始下载更新..."
                        # v2.8.6 修复：此前**没有传 status_cb / progress_cb**，
                        # 后台线程跑起来后界面上完全看不到任何进展，
                        # 失败也静默 —— 表现为"点了下载并更新，只弹发现新版本就没动静了"。
                        updater.UPDATE_STATE["force_update"] = True
                        updater.perform_full_update(
                            progress_cb=lambda p: setattr(
                                self.game, "update_download_progress", p),
                            status_cb=lambda s: setattr(
                                self.game, "update_status_text", s),
                        )
                    dl_btn.draw(self.screen, self.game.font_large, scale)

        # 返回按钮
        back_btn = getattr(self.game, 'update_back_btn', None)
        if back_btn:
            back_btn.base_y = 620  # BASE 坐标
            if back_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                self.game.state = GameState.MENU
            back_btn.draw(self.screen, self.game.font_large, scale)

        esc_hint = self.game.font_small.render("按 ESC 返回菜单", True, DARK_GRAY)
        esc_rect = esc_hint.get_rect(center=(sw // 2, sh - 30))
        self.screen.blit(esc_hint, esc_rect)

    def _draw_update_notes(self):
        """渲染"更新说明"界面：版本 + ScrollablePanel 可滚动正文 + 返回
        统一采用图鉴 ScrollablePanel 实现：触控拖动 + 鼠标拖动 + 滚轮 + 自动换行 + max_scroll 边界 + 滚动条"""
        from ui import ScrollablePanel
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        self.screen.fill(VOID_BLACK)

        # 标题
        title = self.game.font_title.render("更新说明", True, GOLD)
        title_rect = title.get_rect(center=(sw // 2, int(48 * scale)))
        self.screen.blit(title, title_rect)

        # 版本
        ver = getattr(self.game, 'update_notes_version', None)
        ver_txt = f"最新版本 v{ver}" if ver else f"当前版本 v{self.game.current_version_str}"
        ver_surf = self.game.font.render(ver_txt, True, CYAN)
        ver_rect = ver_surf.get_rect(center=(sw // 2, int(90 * scale)))
        self.screen.blit(ver_surf, ver_rect)

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        # 正文滚动面板（统一图鉴实现）
        panel_x = int(40 * scale)
        panel_y = int(125 * scale)
        panel_w = sw - int(80 * scale)
        panel_h = sh - panel_y - int(75 * scale)

        body = getattr(self.game, 'update_notes_text', '')
        panel = getattr(self.game, '_update_notes_panel', None)
        if panel is None:
            panel = ScrollablePanel(panel_x, panel_y, panel_w, panel_h,
                                    title="", font=self.game.font_small, title_font=self.game.font_large)
            self.game._update_notes_panel = panel
        panel.x = panel_x
        panel.y = panel_y
        panel.width = panel_w
        panel.height = panel_h

        # 按行着色：# 标题金色，-/* 列表浅灰，其余白色
        colored = []
        for ln in body.split('\n'):
            stripped = ln.lstrip()
            if stripped.startswith('#'):
                colored.append((ln, GOLD, 0, False))
            elif stripped.startswith('-') or stripped.startswith('*'):
                colored.append((ln, LIGHT_GRAY, 12, False))
            else:
                colored.append((ln, (225, 225, 225), 0, False))
        panel.set_content(colored)

        # 输入处理（鼠标拖动 + 触控拖动；滚轮在 game.update 统一处理）
        panel.handle_mouse(mouse_pos, mouse_pressed)
        if hasattr(self.game, 'touch_events'):
            panel.handle_touch(self.game.touch_events)
        panel.draw(self.screen)

        # 返回按钮（BASE 坐标，Button 内部乘 scale）
        back = getattr(self.game, 'update_back_btn', None)
        if back:
            back.base_y = 660
            if back.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                self.game.state = GameState.MENU
            back.draw(self.screen, self.game.font_large, scale)

        hint = self.game.font_small.render("滚轮 / 手指滑动滚动 · ESC 返回菜单", True, DARK_GRAY)
        self.screen.blit(hint, (int(40 * scale), sh - int(22 * scale)))

    def _draw_mod_manager(self):
        """渲染 Mod 管理界面"""
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        
        self.screen.fill(VOID_BLACK)
        
        # 标题
        title = self.game.font_title.render("Mod 管理", True, PURPLE)
        title_rect = title.get_rect(center=(sw // 2, int(60 * scale)))
        self.screen.blit(title, title_rect)
        
        # 提示
        hint = self.game.font_small.render("单击 Mod 查看详情，点击启用/禁用即时生效（无需重启）", True, GRAY)
        hint_rect = hint.get_rect(center=(sw // 2, int(100 * scale)))
        self.screen.blit(hint, hint_rect)
        
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        
        # Mod 列表区域
        list_x = int(40 * scale)
        list_y = int(130 * scale)
        list_w = int(sw * 0.45)
        list_h = int(sh - 200 * scale)
        
        pygame.draw.rect(self.screen, (20, 20, 30), (list_x, list_y, list_w, list_h), border_radius=6)
        pygame.draw.rect(self.screen, (80, 60, 120), (list_x, list_y, list_w, list_h), 2, border_radius=6)
        
        # 获取 mod 列表
        mods = getattr(self.game, 'mod_list_cache', [])
        if not mods:
            mods = mod_loader.get_all_available_mods()
            self.game.mod_list_cache = mods
        
        # 绘制 mod 列表
        item_height = int(60 * scale)
        scroll = getattr(self.game, 'mod_manager_scroll', 0)
        
        # 裁剪区域
        clip_rect = pygame.Rect(list_x + 5, list_y + 5, list_w - 10, list_h - 10)
        self.screen.set_clip(clip_rect)
        
        was_pressed = getattr(self.game, '_mod_list_was_pressed', False)
        
        for i, mod in enumerate(mods):
            item_y = list_y + 10 + i * (item_height + 5) - scroll
            if item_y + item_height < list_y or item_y > list_y + list_h:
                continue
            
            item_rect = pygame.Rect(list_x + 10, item_y, list_w - 20, item_height)
            
            # 选中高亮
            is_selected = (self.game.mod_selected == mod.id)
            bg_color = (50, 40, 70) if is_selected else (35, 35, 45)
            pygame.draw.rect(self.screen, bg_color, item_rect, border_radius=4)
            pygame.draw.rect(self.screen, (100, 80, 140), item_rect, 1, border_radius=4)
            
            # Mod 名称
            name_color = (200, 180, 255) if mod.enabled else (120, 120, 120)
            name_surf = self.game.font_large.render(mod.name, True, name_color)
            self.screen.blit(name_surf, (item_rect.x + 15, item_rect.y + 8))
            
            # 版本和作者
            info_text = f"v{mod.version} by {mod.author}"
            info_surf = self.game.font_small.render(info_text, True, (150, 150, 150))
            self.screen.blit(info_surf, (item_rect.x + 15, item_rect.y + 32))
            
            # 启用状态标签
            status_text = ("运行中" if mod_loader.is_mod_loaded(mod.id) else "已启用") if mod.enabled else "已禁用"
            status_color = GREEN if mod.enabled else RED
            status_surf = self.game.font_small.render(status_text, True, status_color)
            status_rect = status_surf.get_rect(right=item_rect.right - 15, centery=item_rect.centery)
            self.screen.blit(status_surf, status_rect)
            
            # 点击选中
            if mouse_pressed[0] and item_rect.collidepoint(mouse_pos) and not was_pressed:
                self.game.mod_selected = mod.id
        
        self.game._mod_list_was_pressed = mouse_pressed[0]
        self.screen.set_clip(None)
        
        # 滚动条
        total_height = len(mods) * (item_height + 5)
        if total_height > list_h - 10:
            scrollbar_h = max(30, int((list_h - 10) * (list_h - 10) / total_height))
            scrollbar_y = list_y + 5 + int(scroll / total_height * (list_h - 10 - scrollbar_h))
            pygame.draw.rect(self.screen, (100, 80, 140), (list_x + list_w - 8, scrollbar_y, 6, scrollbar_h), border_radius=3)
        
        # 详情面板
        detail_x = list_x + list_w + int(20 * scale)
        detail_y = list_y
        detail_w = sw - detail_x - int(40 * scale)
        detail_h = list_h
        
        pygame.draw.rect(self.screen, (20, 20, 30), (detail_x, detail_y, detail_w, detail_h), border_radius=6)
        pygame.draw.rect(self.screen, (80, 60, 120), (detail_x, detail_y, detail_w, detail_h), 2, border_radius=6)
        
        if self.game.mod_selected:
            selected_mod = None
            for mod in mods:
                if mod.id == self.game.mod_selected:
                    selected_mod = mod
                    break
            
            if selected_mod:
                # 名称
                name_surf = self.game.font_large.render(selected_mod.name, True, (220, 200, 255))
                self.screen.blit(name_surf, (detail_x + 20, detail_y + 20))
                
                # 版本
                ver_surf = self.game.font_small.render(f"版本: {selected_mod.version}", True, (180, 180, 180))
                self.screen.blit(ver_surf, (detail_x + 20, detail_y + 55))
                
                # 作者
                auth_surf = self.game.font_small.render(f"作者: {selected_mod.author}", True, (180, 180, 180))
                self.screen.blit(auth_surf, (detail_x + 20, detail_y + 80))
                
                # 描述（自动换行）
                desc = selected_mod.description or "（无描述）"
                desc_lines = self._wrap_text(desc, detail_w - 40, self.game.font_small)
                for j, line_text in enumerate(desc_lines[:15]):
                    desc_surf = self.game.font_small.render(line_text, True, (200, 200, 200))
                    self.screen.blit(desc_surf, (detail_x + 20, detail_y + 115 + j * 22))
                
                # 启用/禁用按钮
                btn_w = int(150 * scale)
                btn_h = int(45 * scale)
                btn_x = detail_x + detail_w - btn_w - 20
                btn_y = detail_y + detail_h - btn_h - 20
                
                btn_rect = pygame.Rect(btn_x, btn_y, btn_w, btn_h)
                btn_color = (60, 100, 60) if selected_mod.enabled else (100, 60, 60)
                pygame.draw.rect(self.screen, btn_color, btn_rect, border_radius=4)
                pygame.draw.rect(self.screen, (150, 150, 150), btn_rect, 2, border_radius=4)
                
                btn_text = "禁用" if selected_mod.enabled else "启用"
                btn_surf = self.game.font_large.render(btn_text, True, WHITE)
                btn_text_rect = btn_surf.get_rect(center=btn_rect.center)
                self.screen.blit(btn_surf, btn_text_rect)
                
                # 点击切换
                btn_was_pressed = getattr(self.game, '_mod_toggle_was_pressed', False)
                if mouse_pressed[0] and btn_rect.collidepoint(mouse_pos) and not btn_was_pressed:
                    new_enabled = not selected_mod.enabled
                    # v2.20.1：热启用/禁用，立即生效（不用重启游戏）
                    ok_enabled = mod_loader.set_mod_enabled(selected_mod.id, new_enabled)
                    selected_mod.enabled = ok_enabled
                    self.game.mod_list_cache = None   # 下次重排列表状态
                    self.game.logger.info(
                        f"Mod '{selected_mod.name}' 已{'启用' if ok_enabled else '禁用'}（即时生效）")
                self.game._mod_toggle_was_pressed = mouse_pressed[0]
        else:
            # 未选中提示
            hint_text = "← 从左侧选择一个 Mod 查看详情"
            hint_surf = self.game.font_large.render(hint_text, True, (120, 120, 120))
            hint_rect = hint_surf.get_rect(center=(detail_x + detail_w // 2, detail_y + detail_h // 2))
            self.screen.blit(hint_surf, hint_rect)
        
        # 返回按钮
        back_btn_w = int(150 * scale)
        back_btn_h = int(45 * scale)
        back_btn_x = sw // 2 - back_btn_w // 2
        back_btn_y = sh - back_btn_h - int(20 * scale)
        
        back_btn_rect = pygame.Rect(back_btn_x, back_btn_y, back_btn_w, back_btn_h)
        back_color = (80, 40, 40) if back_btn_rect.collidepoint(mouse_pos) else (60, 30, 30)
        pygame.draw.rect(self.screen, back_color, back_btn_rect, border_radius=4)
        pygame.draw.rect(self.screen, DARK_RED, back_btn_rect, 2, border_radius=4)
        
        back_text = self.game.font_large.render("返回菜单", True, WHITE)
        back_text_rect = back_text.get_rect(center=back_btn_rect.center)
        self.screen.blit(back_text, back_text_rect)
        
        back_was_pressed = getattr(self.game, '_mod_back_was_pressed', False)
        if mouse_pressed[0] and back_btn_rect.collidepoint(mouse_pos) and not back_was_pressed:
            self.game.state = GameState.MENU
            self.game.mod_manager_scroll = 0
            self.game.mod_selected = None
        self.game._mod_back_was_pressed = mouse_pressed[0]

    def _draw_story_archive(self):
        """剧情资料库界面"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height

        title = self.game.font_title.render("剧情资料库", True, GOLD)
        title_rect = title.get_rect(center=(sw // 2, int(60 * scale)))
        self.screen.blit(title, title_rect)

        collected = set(self.game.records.get_collected_story())
        total = sum(len(frags) for frags in STORY_FRAGMENTS.values())
        progress_text = self.game.font.render(f"已收集: {len(collected)} / {total}", True, LIGHT_GRAY)
        progress_rect = progress_text.get_rect(center=(sw // 2, int(100 * scale)))
        self.screen.blit(progress_text, progress_rect)

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        # v2.15.3：旧版在这里**又画了一个**返回按钮（直接复用 mode_select_buttons[-1]，
        # 还把它的 base_y/文案改写），于是资料库底部出现两个"返回"，
        # 而且模式选择页的返回按钮位置也被这段代码永久改掉。
        # 现在只保留下方那个专用 story_back_btn。

        # 按地图分组显示剧情片段
        y_offset = 140 * scale - self.game.story_archive_scroll
        list_x = int(60 * scale)
        list_width = int(sw * 0.4)

        for map_type in STORY_MAP_ORDER:
            map_config = MAP_CONFIGS[map_type]
            # 地图标题
            map_title = self.game.font.render(f"{map_config['chapter']} - {map_config['name']}", True, GOLD)
            self.screen.blit(map_title, (list_x, y_offset))
            y_offset += 35 * scale

            fragments = STORY_FRAGMENTS.get(map_type, [])
            for frag in fragments:
                is_collected = frag["id"] in collected
                color = WHITE if is_collected else DARK_GRAY
                prefix = "v " if is_collected else "? "
                _pov = frag.get("pov", "")
                _label = f"【{_pov}】{frag['title']}" if _pov else frag["title"]
                text = prefix + (_label if is_collected else "未发现的资料")
                frag_text = self.game.font_small.render(text, True, color)
                frag_rect = frag_text.get_rect(x=list_x + 20, y=y_offset)
                frag_rect.width = list_width
                frag_rect.height = int(28 * scale)

                # 点击查看详情
                if frag_rect.collidepoint(mouse_pos) and is_collected:
                    pygame.draw.rect(self.screen, (40, 40, 50), frag_rect)
                    if mouse_pressed[0]:
                        self.game.story_archive_selected = frag
                self.screen.blit(frag_text, (list_x + 20, y_offset))
                y_offset += 30 * scale

            y_offset += 15 * scale

        # 右侧显示选中的剧情内容
        if self.game.story_archive_selected:
            detail_x = int(sw * 0.5)
            detail_width = int(sw * 0.45)
            pygame.draw.rect(self.screen, (25, 25, 35),
                           (detail_x, int(130 * scale), detail_width, int(sh - 200 * scale)))
            pygame.draw.rect(self.screen, GOLD,
                           (detail_x, int(130 * scale), detail_width, int(sh - 200 * scale)), 2)

            frag = self.game.story_archive_selected
            _pov = frag.get("pov", "")
            _title = f"【{_pov}】{frag['title']}" if _pov else frag["title"]
            frag_title = self.game.font.render(_title, True, GOLD)
            self.screen.blit(frag_title, (detail_x + 15, int(145 * scale)))

            # 内容自动换行
            content = frag["content"]
            lines = []
            for paragraph in content.split("\n"):
                words = paragraph
                current_line = ""
                for char in words:
                    test_line = current_line + char
                    test_surf = self.game.font_small.render(test_line, True, WHITE)
                    if test_surf.get_width() > detail_width - 30:
                        lines.append(current_line)
                        current_line = char
                    else:
                        current_line = test_line
                lines.append(current_line)

            content_y = int(185 * scale)
            for line in lines:
                line_surf = self.game.font_small.render(line, True, LIGHT_GRAY)
                self.screen.blit(line_surf, (detail_x + 15, content_y))
                content_y += 22 * scale

        # 返回按钮
        back_btn = self.game.story_back_btn
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        if back_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            self.game.logger.info("剧情资料库返回菜单")
            self.game.state = GameState.MENU
            self.game.story_archive_scroll = 0
            self.game.story_archive_selected = None
        back_btn.draw(self.screen, self.game.font_large, scale)

    def _draw_codex(self):
        """图鉴界面"""
        from ui import Button
        from codex import MONSTER_CODEX, WEAPON_CODEX, MONSTER_CATEGORIES, WEAPON_CATEGORIES, RARITY_COLORS, THREAT_COLORS, get_monster_by_category, get_weapon_by_category

        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height

        # 标题
        title = self.game.font_title.render("图鉴", True, GOLD)
        title_rect = title.get_rect(center=(sw // 2, int(40 * scale)))
        self.screen.blit(title, title_rect)

        # 标签页按钮
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        for i, btn in enumerate(self.game.codex_tab_buttons):
            if self.game.codex_tab == "monster" and i == 0:
                btn.color = CRIMSON
            elif self.game.codex_tab == "weapon" and i == 1:
                btn.color = CYAN
            else:
                btn.color = DARK_GRAY
            if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                if i == 0:
                    self.game.codex_tab = "monster"
                    self.game.codex_category = "全部"
                    self.game.codex_scroll = 0
                    self.game.codex_selected = None
                elif i == 1:
                    self.game.codex_tab = "weapon"
                    self.game.codex_category = "全部"
                    self.game.codex_scroll = 0
                    self.game.codex_selected = None
            btn.draw(self.screen, self.game.font_large, scale)
        
        # v2.13.0：图鉴不再提供“世界观”标签页，世界观只通过剧情资料库多视角呈现。
        if self.game.codex_tab not in ("monster", "weapon"):
            self.game.codex_tab = "monster"

        # 分类按钮
        categories = MONSTER_CATEGORIES if self.game.codex_tab == "monster" else WEAPON_CATEGORIES
        cat_y = int(140 * scale)
        cat_x_start = int(20 * scale)
        cat_btn_width = int(80 * scale)
        cat_btn_height = int(35 * scale)
        cat_spacing = int(10 * scale)

        # 检测鼠标点击（使用简单的矩形碰撞检测）
        mouse_clicked = False
        if hasattr(self.game, '_codex_mouse_was_pressed') and self.game._codex_mouse_was_pressed and not mouse_pressed[0]:
            mouse_clicked = True
        self.game._codex_mouse_was_pressed = mouse_pressed[0]

        for i, cat in enumerate(categories):
            cat_x = cat_x_start + i * (cat_btn_width + cat_spacing)
            if cat_x + cat_btn_width > sw - 20:
                break
            cat_color = CYAN if self.game.codex_category == cat else DARK_GRAY
            cat_rect = pygame.Rect(cat_x, cat_y, cat_btn_width, cat_btn_height)
            
            # 绘制按钮背景
            pygame.draw.rect(self.screen, cat_color, cat_rect)
            pygame.draw.rect(self.screen, WHITE, cat_rect, 2)
            
            # 绘制按钮文字
            cat_text = self.game.font_small.render(cat, True, WHITE)
            cat_text_rect = cat_text.get_rect(center=cat_rect.center)
            self.screen.blit(cat_text, cat_text_rect)
            
            # 检测点击
            if mouse_clicked and cat_rect.collidepoint(mouse_pos):
                self.game.codex_category = cat
                self.game.codex_scroll = 0
                self.game.codex_selected = None
                self.game.logger.info(f"图鉴切换分类: {cat}")

        # 获取当前分类的条目
        if self.game.codex_tab == "monster":
            entries = get_monster_by_category(self.game.codex_category)
            codex_data = MONSTER_CODEX
        else:
            entries = get_weapon_by_category(self.game.codex_category)
            codex_data = WEAPON_CODEX

        # 左侧条目列表
        list_x = int(20 * scale)
        list_y = int(190 * scale)
        list_width = int(280 * scale)
        list_height = int(sh - 280 * scale)
        item_height = int(50 * scale)

        # 绘制列表背景
        pygame.draw.rect(self.screen, CHARCOAL, (list_x, list_y, list_width, list_height))
        pygame.draw.rect(self.screen, DARK_GRAY, (list_x, list_y, list_width, list_height), 2)

        # 拖拽滚动（支持鼠标和触摸）
        list_rect = pygame.Rect(list_x, list_y, list_width, list_height)
        is_dragging = getattr(self.game, '_codex_dragging', False)
        drag_start_y = getattr(self.game, '_codex_drag_start_y', 0)
        drag_start_scroll = getattr(self.game, '_codex_drag_start_scroll', 0)
        max_scroll = max(0, len(entries) * item_height - list_height)
        
        # 检测触摸事件（touch_events 是 dict 列表）
        touch_in_list = False
        for te in self.game.touch_events:
            te_type = te.get("type", "")
            te_pos = te.get("pos", (0, 0))
            if te_type == "down" and list_rect.collidepoint(te_pos[0], te_pos[1]):
                touch_in_list = True
                self.game._codex_dragging = True
                self.game._codex_drag_start_y = te_pos[1]
                self.game._codex_drag_start_scroll = self.game.codex_scroll
            elif te_type == "move" and is_dragging:
                current_y = te_pos[1]
                delta = drag_start_y - current_y
                self.game.codex_scroll = max(0, min(max_scroll, drag_start_scroll + delta))
            elif te_type == "up":
                self.game._codex_dragging = False
        
        # 鼠标拖拽
        if list_rect.collidepoint(mouse_pos):
            if mouse_pressed[0] and not is_dragging and not getattr(self.game, '_codex_mouse_was_pressed', False):
                self.game._codex_dragging = True
                self.game._codex_drag_start_y = mouse_pos[1]
                self.game._codex_drag_start_scroll = self.game.codex_scroll
            elif mouse_pressed[0] and is_dragging:
                delta = drag_start_y - mouse_pos[1]
                self.game.codex_scroll = max(0, min(max_scroll, drag_start_scroll + delta))
            elif not mouse_pressed[0]:
                self.game._codex_dragging = False
        
        # 滚动边界限制
        self.game.codex_scroll = min(self.game.codex_scroll, max_scroll)

        # 绘制条目
        for i, entry_key in enumerate(entries):
            item_y = list_y + i * item_height - self.game.codex_scroll
            if item_y < list_y or item_y + item_height > list_y + list_height:
                continue

            entry = codex_data.get(entry_key, {})
            name = entry.get("name", entry_key)
            
            # 检查解锁状态
            if self.game.codex_tab == "monster":
                is_unlocked = codex_unlock_manager.is_monster_unlocked(entry_key)
            else:
                is_unlocked = codex_unlock_manager.is_weapon_unlocked(entry_key)

            # 选中高亮
            if self.game.codex_selected == entry_key:
                pygame.draw.rect(self.screen, DARK_BLUE, (list_x + 2, item_y, list_width - 4, item_height - 2))
            else:
                pygame.draw.rect(self.screen, (40, 40, 40), (list_x + 2, item_y, list_width - 4, item_height - 2))

            # 名称（未解锁显示???）
            display_name = name if is_unlocked else "???"
            name_color = WHITE if is_unlocked else GRAY
            name_text = self.game.font_small.render(display_name, True, name_color)
            self.screen.blit(name_text, (list_x + 15, item_y + 10))
            
            # 锁定图标
            if not is_unlocked:
                lock_text = self.game.font_small.render("【锁】", True, GRAY)
                self.screen.blit(lock_text, (list_x + list_width - 30, item_y + 12))

            # 分类/稀有度（未解锁显示未知）
            if is_unlocked:
                if self.game.codex_tab == "monster":
                    threat = entry.get("threat", "未知")
                    threat_color = THREAT_COLORS.get(threat, GRAY)
                    cat_text = self.game.font_small.render(f"威胁: {threat}", True, threat_color)
                else:
                    rarity = entry.get("rarity", "普通")
                    rarity_color = RARITY_COLORS.get(rarity, GRAY)
                    cat_text = self.game.font_small.render(f"稀有度: {rarity}", True, rarity_color)
            else:
                cat_text = self.game.font_small.render("未解锁", True, GRAY)
            self.screen.blit(cat_text, (list_x + 15, item_y + 28))

            # 点击选择
            item_rect = pygame.Rect(list_x, item_y, list_width, item_height)
            if item_rect.collidepoint(mouse_pos) and mouse_pressed[0]:
                self.game.codex_selected = entry_key

        # 滚动条
        if max_scroll > 0:
            scrollbar_height = int(list_height * (list_height / (len(entries) * item_height)))
            scrollbar_y = list_y + int(self.game.codex_scroll / max_scroll * (list_height - scrollbar_height))
            pygame.draw.rect(self.screen, GRAY, (list_x + list_width - 8, scrollbar_y, 6, scrollbar_height))

        # 右侧详情面板
        detail_x = list_x + list_width + int(20 * scale)
        detail_y = list_y
        detail_width = sw - detail_x - int(20 * scale)
        detail_height = list_height

        pygame.draw.rect(self.screen, CHARCOAL, (detail_x, detail_y, detail_width, detail_height))
        pygame.draw.rect(self.screen, DARK_GRAY, (detail_x, detail_y, detail_width, detail_height), 2)

        if self.game.codex_selected:
            entry = codex_data.get(self.game.codex_selected, {})
            # 检查解锁状态
            if self.game.codex_tab == "monster":
                is_unlocked = codex_unlock_manager.is_monster_unlocked(self.game.codex_selected)
            else:
                is_unlocked = codex_unlock_manager.is_weapon_unlocked(self.game.codex_selected)
            
            if is_unlocked:
                name = entry.get("name", "未知")
                description = entry.get("description", "")
                stats = entry.get("stats", {})
                lore = entry.get("lore", "")
            else:
                name = "???"
                description = "尚未解锁。在游戏中遇到此怪物或获得此武器后即可解锁图鉴详情。"
                stats = {}
                lore = ""

            # 名称
            name_text = self.game.font_large.render(name, True, GOLD)
            self.screen.blit(name_text, (detail_x + 20, detail_y + 20))

            # 图片预览（右上角，仅已解锁条目显示真实样子）
            if is_unlocked:
                self._draw_codex_item_preview(
                    self.game.codex_selected, self.game.codex_tab,
                    detail_x + detail_width - int(150 * scale), detail_y + int(18 * scale),
                    int(130 * scale), int(130 * scale))

            # 描述
            desc_y = detail_y + 70
            desc_lines = self._wrap_text(description, detail_width - 40, self.game.font_small)
            for line in desc_lines[:3]:
                desc_text = self.game.font_small.render(line, True, LIGHT_GRAY)
                self.screen.blit(desc_text, (detail_x + 20, desc_y))
                desc_y += 25

            # 属性（v2.14.0：图鉴不再露出 hp/damage/rate 这类程序字段）
            stats_y = desc_y + 20
            stats_title = self.game.font_small.render("归巢档案", True, CYAN)
            self.screen.blit(stats_title, (detail_x + 20, stats_y))
            stats_y += 30

            _label_map = {
                "hp": "耐久", "health": "耐久", "speed": "机动",
                "damage": "杀伤", "exp": "威胁", "threat": "威胁",
                "fire_rate": "射速", "rate": "射速", "range": "射程",
                "ammo": "弹容", "reload": "装填", "accuracy": "精度",
                "pierce": "穿透", "armor": "护甲", "size": "体型",
            }
            for stat_name, stat_value in stats.items():
                _label = _label_map.get(str(stat_name).lower(), str(stat_name))
                stat_text = self.game.font_small.render(f"  {_label}：{stat_value}", True, WHITE)
                self.screen.blit(stat_text, (detail_x + 20, stats_y))
                stats_y += 25

            # 弱点/稀有度
            if self.game.codex_tab == "monster":
                weakness = entry.get("weakness", "未知")
                weakness_text = self.game.font_small.render(f"弱点: {weakness}", True, YELLOW)
                self.screen.blit(weakness_text, (detail_x + 20, stats_y + 10))
            else:
                rarity = entry.get("rarity", "普通")
                rarity_color = RARITY_COLORS.get(rarity, GRAY)
                rarity_text = self.game.font_small.render(f"稀有度: {rarity}", True, rarity_color)
                self.screen.blit(rarity_text, (detail_x + 20, stats_y + 10))

            # 背景故事
            lore_y = detail_y + detail_height - 150
            lore_title = self.game.font_small.render("背景故事", True, AMBER)
            self.screen.blit(lore_title, (detail_x + 20, lore_y))
            lore_y += 30

            lore_lines = self._wrap_text(lore, detail_width - 40, self.game.font_small)
            for line in lore_lines[:5]:
                lore_text = self.game.font_small.render(line, True, LIGHT_GRAY)
                self.screen.blit(lore_text, (detail_x + 20, lore_y))
                lore_y += 25

            # v2.9.43：伪神专属图鉴页（整块覆盖上面的常规布局）
            if (is_unlocked and self.game.codex_tab == "monster"
                    and self.game.codex_selected == "BOSS_FALSEGOD"):
                self._draw_codex_falsegod_special(
                    detail_x, detail_y, detail_width, detail_height, scale)
        else:
            # 未选择时的提示
            hint = self.game.font_large.render("选择左侧条目查看详情", True, DARK_GRAY)
            hint_rect = hint.get_rect(center=(detail_x + detail_width // 2, detail_y + detail_height // 2))
            self.screen.blit(hint, hint_rect)

        # 返回按钮
        back_btn = self.game.codex_back_btn
        if back_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            self.game.logger.info("图鉴返回菜单")
            self.game.state = GameState.MENU
            self.game.codex_scroll = 0
            self.game.codex_selected = None
        back_btn.draw(self.screen, self.game.font_large, scale)

    def _draw_codex_falsegod_special(self, x, y, w, h, scale):
        """v2.9.43：伪神图鉴的专属页。

        它不是"一条数值表"，而是一页**碑文**：深紫底、无数字、只有宣告与
        规则。刻意隐藏全部数值（祂本来就是"不可窥"的东西），机制用文言短句
        列三条，玩家读完应当只剩一个念头：先折四柱。
        """
        g = self.game
        try:
            import math as _m
            _t = pygame.time.get_ticks() / 1000.0
            _bg = pygame.Surface((w, h), pygame.SRCALPHA)
            for _i in range(10):
                _v = 8 + _i * 2
                _bg.fill((_v, 4, _v + 10, 255), (int(_i * 3 * scale), 0,
                                                 max(1, w - int(_i * 6 * scale)), h))
            self.screen.blit(_bg, (x, y))
            pygame.draw.rect(self.screen, (112, 74, 168), (x, y, w, h), 2)

            # 旋转的光环（纯线框，不建每帧大 Surface）
            _cx = x + w // 2
            _cy = y + int(120 * scale)
            for _k in range(3):
                _rr = int((52 + _k * 20) * scale)
                _rot = _t * (0.5 + 0.22 * _k) + _k * 1.1
                _rect = pygame.Rect(_cx - _rr, _cy - _rr, _rr * 2, _rr * 2)
                pygame.draw.arc(self.screen, (150 - _k * 20, 100 - _k * 10, 210),
                                _rect, _rot % 6.283, (_rot + 2.1) % 6.283,
                                max(1, int(2 * scale)))
            pygame.draw.circle(self.screen, (236, 228, 255), (_cx, _cy),
                              max(3, int(9 * scale)))
            pygame.draw.circle(self.screen, (120, 70, 160), (_cx, _cy),
                              max(5, int(15 * scale)), 1)

            _nm = g.font_large.render("伪　神", True, (232, 220, 255))
            self.screen.blit(_nm, _nm.get_rect(center=(_cx, y + int(160 * scale))))
            _sub = g.font_small.render("终 焉 · 不 可 窥", True, (176, 150, 205))
            self.screen.blit(_sub, _sub.get_rect(center=(_cx, y + int(188 * scale))))

            # 三行规则（文言）
            _lines = [
                "四柱未折，其体不伤。",
                "灰者未定，绿者可生，红者当避。",
                "界外无立锥之地，时辰亦为吾所蔽。",
            ]
            _ly = y + int(228 * scale)
            for _s2 in _lines:
                _tx = g.font_small.render(_s2, True, (226, 220, 238))
                self.screen.blit(_tx, (x + int(22 * scale), _ly))
                _ly += int(30 * scale)

            # 碑文
            _ly += int(10 * scale)
            pygame.draw.line(self.screen, (108, 74, 150),
                             (x + int(20 * scale), _ly), (x + w - int(20 * scale), _ly), 1)
            _ly += int(14 * scale)
            _lore = ["吾非所造，吾即终焉。", "非吾不在，乃汝眼未开。",
                     "此处无生门，唯余吾。"]
            for _s3 in _lore:
                _tx2 = g.font_small.render(_s3, True, (206, 196, 224))
                self.screen.blit(_tx2, (x + int(22 * scale), _ly))
                _ly += int(26 * scale)

            _ft = g.font_small.render("——此页无数字，因祂不容窥测——", True, (150, 128, 176))
            self.screen.blit(_ft, _ft.get_rect(center=(_cx, y + h - int(22 * scale))))
        except Exception:
            pass

    def _draw_codex_item_preview(self, entry_key, tab, x, y, w, h):
        """图鉴条目图片预览：怪物用真实游戏贴图，武器程序化绘制"""
        try:
            from codex import THREAT_COLORS, RARITY_COLORS, MONSTER_CODEX
            pygame.draw.rect(self.screen, (30, 30, 42), (x, y, w, h))
            pygame.draw.rect(self.screen, (90, 90, 120), (x, y, w, h), 2)
            if tab == "monster":
                assets = self.game.assets
                img_key = entry_key.lower()
                if assets is not None and hasattr(assets, 'has_image') and assets.has_image(img_key):
                    img = assets.get_image(img_key, w - 4, h - 4)
                    self.screen.blit(img, (x + 2, y + 2))
                else:
                    # 程序化怪物剪影（按威胁等级配色）
                    entry = MONSTER_CODEX.get(entry_key, {})
                    col = THREAT_COLORS.get(entry.get('threat', ''), (150, 60, 60))
                    cx, cy = x + w // 2, y + h // 2
                    r = min(w, h) // 2 - 6
                    pygame.draw.circle(self.screen, (30, 30, 40), (cx, cy), r + 6)
                    pygame.draw.circle(self.screen, col, (cx, cy), r)
                    pygame.draw.circle(self.screen, (255, 45, 45), (cx - 9, cy - 4), 5)
                    pygame.draw.circle(self.screen, (255, 45, 45), (cx + 9, cy - 4), 5)
            else:
                self._draw_codex_weapon_preview(entry_key, x, y, w, h)
        except Exception:
            pass

    def _draw_codex_weapon_preview(self, entry_key, x, y, w, h):
        """图鉴武器预览：用局内同一套专属程序化贴图，缩放显示"""
        try:
            from config import WeaponType
            from weapons import render_weapon_icon
            wt = WeaponType[entry_key.upper()]
            icon = render_weapon_icon(wt)
            icon = pygame.transform.scale(icon, (w - 4, h - 4))
            self.screen.blit(icon, (x + 2, y + 2))
        except Exception:
            self._paint_weapon_icon(entry_key, x, y, w, h)

    def _draw_settings(self):
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width

        title = self.game.font_title.render("设置", True, WHITE)
        title_rect = title.get_rect(center=(sw // 2, int(70 * scale)))
        self.screen.blit(title, title_rect)

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        # ---- v2.20.1：音效/音乐改为拖动条（与 HUD 同一套 Slider 控件）----
        _nick_block = bool(getattr(self.game, "nickname_prompt", False))
        for _idx, sl in enumerate(getattr(self.game, "settings_sliders", []) or []):
            sl.label = ("音效音量" if _idx == 0 else "音乐音量")
            if (not _nick_block) and sl.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                pass   # on_change 回调里已经写配置 + 调音量
            sl.draw(self.screen, self.game.font, scale)

        for i, btn in enumerate(self.game.settings_buttons):
            if i == 0:
                qn = {"performance": "性能", "balanced": "均衡", "quality": "质量"}
                _qlabel = qn.get(self.game.config.graphics_quality, '均衡')
                # v2.22.12：手机降内部分辨率时在按钮上标出实际渲染比例，便于玩家判断
                try:
                    _rs = float(getattr(self.game, "_render_scale", 1.0) or 1.0)
                    if _rs < 0.999:
                        _qlabel += f" {int(round(_rs * 100))}%"
                except Exception:
                    pass
                btn.text = f"画质: {_qlabel}"
            elif i == 1:
                btn.text = f"伤害数字: {'开' if self.game.config.show_damage_numbers else '关'}"
            elif i == 2:
                btn.text = f"屏幕震动: {'开' if self.game.config.screen_shake else '关'}"
            elif i == 3:
                btn.text = f"Buff特效: {'开' if self.game.config.render_buff_effects else '关'}"
            elif i == 4:
                btn.text = f"控制: {'触控' if self.game.config.control_mode == ControlMode.TOUCH else '键控'}"

            if _nick_block:
                btn.draw(self.screen, self.game.font_large, scale)
                continue
            if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                self.game.logger.info(f"设置按钮 '{btn.text}' 被点击")
                if i == 0:
                    qs = ["performance", "balanced", "quality"]
                    cur = self.game.config.graphics_quality
                    idx = qs.index(cur) if cur in qs else 1
                    self.game.config.graphics_quality = qs[(idx + 1) % len(qs)]
                    _new_q = self.game.config.graphics_quality
                    if getattr(self.game, 'lighting', None) is not None:
                        try:
                            self.game.lighting.set_quality(
                                _new_q, is_android=getattr(self.game, 'is_android', False))
                        except Exception:
                            pass
                    # v2.21.0：画质档决定 Surface 缓存预算，切档立即重算并回收
                    try:
                        _sc.trim("quality_change", drop_overlays=False)
                        _sc.configure(quality=_new_q,
                                      is_android=getattr(self.game, 'is_android', False))
                    except Exception:
                        pass
                    # v2.22.12：画质档同时决定内部分辨率缩放，立即重建离屏目标
                    try:
                        self.game._render_scale = self.game._quality_internal_scale(_new_q)
                        self.game._rebuild_render_target()
                    except Exception:
                        pass
                    # v2.22.12：立即同步游戏侧镜像并落盘。旧版只改 config 内存值，
                    # 依赖退出时保存；手机上从设置页直接划掉/被杀进程后选择会丢失。
                    try:
                        self.game.graphics_quality = _new_q
                    except Exception:
                        pass
                    if getattr(self.game, 'particles', None) is not None:
                        try:
                            self.game.particles.quality = _new_q
                        except Exception:
                            pass
                    try:
                        self.game.config.save()
                    except Exception:
                        pass
                    for attr in ['_trauma_cache_key', '_blood_template_cache', '_buff_edge_cache',
                                 '_heat_cache', '_frost_cache', '_hb_cache']:
                        if hasattr(self, attr):
                            delattr(self, attr)
                elif i == 1:
                    self.game.config.show_damage_numbers = not self.game.config.show_damage_numbers
                elif i == 2:
                    self.game.config.screen_shake = not self.game.config.screen_shake
                    self.game.camera.shake_enabled = self.game.config.screen_shake
                elif i == 3:
                    self.game.config.render_buff_effects = not self.game.config.render_buff_effects
                elif i == 4:
                    self.game.config.control_mode = ControlMode.TOUCH if self.game.config.control_mode == ControlMode.KEYBOARD else ControlMode.KEYBOARD
                elif i == 5:
                    # 按键映射（键控专用；触控端也能看，但改键只影响键控）
                    self.game.state = GameState.KEYMAP
                    self.game.keymap_selected = None
                    self.game.keymap_await = None
                elif i == 6:
                    self.game.state = GameState.HUD_EDIT
                    self.game.hud_edit_dirty = False
                    self.game.hud_edit_drag = None
                    self.game.hud_edit_target = "P1" if self.game.is_multiplayer_active() else "单机"
                    self._hud_edit_load_target(self.game.hud_edit_target)
                elif i == 7:
                    self.game.config.save()
                    if getattr(self.game, 'settings_from_pause', False):
                        self.game.settings_from_pause = False
                        self.game.state = GameState.PAUSED
                    else:
                        self.game.state = GameState.MENU

            btn.draw(self.screen, self.game.font_large, scale)

        # v2.22.13：修改昵称独立入口（不占用 settings_buttons 的 8 项布局与旧测试断言）
        try:
            _nick_btn = self._gr_button(self.game, "settings_nick",
                                        820, 236, 220, 40, "修改昵称",
                                        (120, 96, 40), font_size=18)
            if not _nick_block:
                if _nick_btn.update(mouse_pos, mouse_pressed,
                                    self.game.touch_events, scale):
                    self.game.open_nickname_prompt()
            _nick_btn.draw(self.screen, self.game.font_large, scale)
        except Exception:
            pass

    def _draw_keymap(self):
        """v2.20.1 按键映射：点一行 → 按一个新键完成绑定（存 data/keybinds.json）

        v2.20.2：底部两个按钮改用标准 `Button`。旧版是手绘矩形 + mouse_pressed
        判定，手机端只有 FINGER 事件、没有鼠标按下态，等于"这页没有返回按钮"。
        """
        import keybind as _kb
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        self.screen.fill(VOID_BLACK)

        title = self.game.font_title.render("按键映射（键控）", True, WHITE)
        self.screen.blit(title, title.get_rect(center=(sw // 2, int(46 * scale))))
        tip_txt = "点一行 → 按下新键完成绑定（同一键会自动从别的动作解绑）"
        if getattr(self.game, "keymap_await", None):
            tip_txt = "正在等待按键…（Esc 取消，本行当前：%s）" % _kb.key_name(
                _kb.get(self.game.keymap_await))
        tip = self.game.font.render(tip_txt, True, (200, 210, 230))
        self.screen.blit(tip, tip.get_rect(center=(sw // 2, int(76 * scale))))

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        rows = _kb.actions()

        # 行布局：10 行放得下就 40 一行；小屏（真机 720 逻辑高）自动压到 34，
        # 保证 12 个动作 + 底部按钮全在屏内，不需要滚动也能点到返回。
        row_h = 38 if len(rows) * 38 <= 470 else 34
        y0 = 104
        col_x = 140
        col_w = sw - 280
        btn_top = 660          # 与 mix_menu 里 keymap_btns 的 base_y 对齐
        clip_bottom = int(btn_top * scale) - int(8 * scale)
        clip = pygame.Rect(int(col_x * scale), int(y0 * scale) - 4,
                           int(col_w * scale), max(10, clip_bottom - int(y0 * scale) + 4))
        self.screen.set_clip(clip)
        for idx, (act, label, key) in enumerate(rows):
            yy = int((y0 + idx * row_h) * scale)
            rr = pygame.Rect(int(col_x * scale), yy, int(col_w * scale),
                             int((row_h - 5) * scale))
            if not clip.colliderect(rr):
                continue
            waiting = (getattr(self.game, "keymap_await", None) == act)
            sel = (getattr(self.game, "keymap_selected", None) == act)
            bg = (70, 60, 30) if waiting else ((44, 44, 60) if sel else (28, 28, 38))
            pygame.draw.rect(self.screen, bg, rr, border_radius=4)
            pygame.draw.rect(self.screen, (90, 90, 120), rr, 1, border_radius=4)
            _lab = self.game.font.render(label, True, (215, 220, 235))
            self.screen.blit(_lab, (rr.x + 12, rr.centery - _lab.get_height() // 2))
            _kv = "按下任意键…" if waiting else _kb.key_name(key)
            _ks = self.game.font.render(_kv, True, (255, 220, 140) if waiting else (150, 220, 255))
            self.screen.blit(_ks, (rr.right - _ks.get_width() - 14,
                                   rr.centery - _ks.get_height() // 2))
            # 鼠标 / 触摸都算（触摸在 down 当帧就进等待态，抬手不影响）
            _tap = False
            if mouse_pressed[0] and rr.collidepoint(mouse_pos):
                _tap = True
            try:
                for _e in self.game.touch_events:
                    if _e.get("type") == "down" and rr.collidepoint(_e.get("pos", (-1, -1))):
                        _tap = True
            except Exception:
                pass
            if _tap:
                self.game.keymap_selected = act
                self.game.keymap_await = act
        self.screen.set_clip(None)

        # 底部按钮（Button 自带触控 + 去抖，安卓可用）
        for _b in getattr(self.game, "keymap_btns", []) or []:
            if _b.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                if _b.text == "恢复默认":
                    _kb.reset_defaults()
                    self.game.keymap_await = None
                    self.game.keymap_selected = None
                else:
                    self.game.keymap_await = None
                    self.game.config.save()
                    self.game.state = GameState.SETTINGS
                break
            _b.draw(self.screen, self.game.font, scale)

    def _draw_hud_edit(self):
        """HUD触控按钮自定义布局编辑界面：拖动按钮调整位置（双人模式支持 P1/P2 独立编辑）"""
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        # 半透明暗底
        overlay = _sc.overlay("hud_edit", (sw, sh)) or pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((10, 10, 20, 200))
        self.screen.blit(overlay, (0, 0))

        title = self.game.font_title.render("HUD按钮布局", True, WHITE)
        title_rect = title.get_rect(center=(sw // 2, int(58 * scale)))
        self.screen.blit(title, title_rect)
        tip = self.game.font.render("拖动按钮调整位置（触控/鼠标），松手放下", True, (200, 200, 220))
        self.screen.blit(tip, tip.get_rect(center=(sw // 2, int(100 * scale))))

        # ==================================================================
        # v2.22.5：布局档位（单机 / 仅P1P2 / P1P2P3 / P1P2P3P4）
        # 之前页签完全跟着"当前对局模式"走 —— 单人局根本进不去 P2-P4 的布局页。
        # 现在档位与当前模式彻底解耦：不管现在玩什么，四档都能改。
        # ==================================================================
        mp_active = self.game.is_multiplayer_active()
        try:
            _real_n = max(1, min(4, len(self.game.enabled_slots()))) if mp_active else 1
        except Exception:
            _real_n = 2 if mp_active else 1
        _topo = int(getattr(self.game, "hud_edit_topology", 0) or 0)
        if _topo not in (1, 2, 3, 4):
            _topo = _real_n
            self.game.hud_edit_topology = _topo
        self.game.hud_edit_active = True   # 让 local_human_count() 走档位覆盖
        target = getattr(self.game, "hud_edit_target", "单机") or "单机"
        # v2.22.11：每人一套「全屏 1280x720 归一化」布局，P1-P4 页签始终可见，
        # 不再要求先把档位切成 3/4 人才能编辑 P3/P4（档位只决定运行时视口，与编辑解耦）。
        tabs = [("单机", "单机布局")]
        for _i in range(1, 5):
            tabs.append(("P%d" % _i, "P%d" % _i))
        _tab_ids = [t[0] for t in tabs]
        if target not in _tab_ids:
            target = "单机"
            self.game.hud_edit_target = target
        # 首次进入本页：把当前页签的布局真正载入控件（否则看到的是上一局的旧控件）
        if not getattr(self.game, "_hud_edit_session", False):
            self.game._hud_edit_session = True
            self.game.hud_edit_dirty = False
            try:
                self._hud_edit_load_target(target)
            except Exception:
                pass
        tab_rects = []
        tab_w = int(100 * scale)
        tab_h = int(34 * scale)
        total_w = len(tabs) * tab_w + (len(tabs) - 1) * int(8 * scale)
        x0 = sw // 2 - total_w // 2
        mouse_pos0 = pygame.mouse.get_pos()
        mp0 = pygame.mouse.get_pressed()
        for i, (tid, tlabel) in enumerate(tabs):
            tr = pygame.Rect(x0 + i * (tab_w + int(8 * scale)), int(6 * scale), tab_w, tab_h)
            tab_rects.append((tid, tr))
            for e in (self.game.touch_events or []):
                if e["type"] == "down" and tr.collidepoint(e["pos"]) and self.game.hud_edit_target != tid:
                    self.game.hud_edit_target = tid
                    self.game.hud_edit_drag = None
                    self._hud_edit_load_target(tid)
            if mp0[0] and tr.collidepoint(mouse_pos0) and self.game.hud_edit_target != tid:
                self.game.hud_edit_target = tid
                self.game.hud_edit_drag = None
                self._hud_edit_load_target(tid)
            is_on = (tid == target)
            pygame.draw.rect(self.screen, (70, 140, 220) if is_on else (50, 50, 70), tr, border_radius=8)
            pygame.draw.rect(self.screen, (255, 255, 255), tr, 2, border_radius=8)
            lbl = self.game.font_small.render(tlabel, True, WHITE)
            self.screen.blit(lbl, lbl.get_rect(center=tr.center))

        # v2.22.11：原「单机/2人/3人/4人」档位选择行已移除——编辑与运行时拓扑解耦，
        # P1-P4 页签常驻；运行时由游戏按真实人数把全屏布局映射进对应视口。

        # 可编辑控件元数据：(键名, 中文名, 控件, 半径, 标签方位) —— shoot 排在 aim 前，重叠时优先选中可操作按钮
        _slot_i = 0
        if target.startswith("P") and target[1:].isdigit():
            _slot_i = int(target[1:])
        if _slot_i >= 2 and getattr(self.game, "controls_of_slot", lambda n: None)(_slot_i):
            c2 = self.game.controls_of_slot(_slot_i)
            _cm = self.game.control_of_slot
            items = [
                ("joystick", "移动摇杆", _cm(_slot_i, "joystick"), 70, "above"),
                ("shoot", "射击", _cm(_slot_i, "shoot"), 62, "above"),
                ("aim", "瞄准", _cm(_slot_i, "aim"), 62, "below"),
                ("pause", "暂停", _cm(_slot_i, "pause"), 38, "above"),
                ("sprint", "疾跑", _cm(_slot_i, "sprint"), 40, "above"),
                ("skill_selector", "技能切换", _cm(_slot_i, "skill_selector"), 42, "above"),
                ("skill_caster", "技能释放", _cm(_slot_i, "skill_caster"), 52, "above"),
                ("throwable_switch", "投掷切换", _cm(_slot_i, "throwable_switch"), 42, "above"),
                ("throwable_caster", "投掷释放", _cm(_slot_i, "throwable_caster"), 48, "above"),
                # v2.22.0：新增「乘坐 / 取消」两个按钮（可拖、可缩放、可调透明度）
                ("board", "乘坐载具", _cm(_slot_i, "board"), 44, "above"),
                ("cancel", "取消预瞄", _cm(_slot_i, "cancel"), 40, "below"),
            ]
            del c2
        elif target == "P1" and mp_active:
            _cm = self.game.control_of_slot
            items = [
                ("joystick", "移动摇杆", _cm(1, "joystick"), 70, "above"),
                ("shoot", "射击", _cm(1, "shoot"), 62, "above"),
                ("aim", "瞄准", _cm(1, "aim"), 62, "below"),
                ("pause", "暂停", _cm(1, "pause"), 38, "above"),
                ("sprint", "疾跑", _cm(1, "sprint"), 40, "above"),
                ("skill_selector", "技能切换", _cm(1, "skill_selector"), 42, "above"),
                ("skill_caster", "技能释放", _cm(1, "skill_caster"), 52, "above"),
                ("throwable_switch", "投掷切换", _cm(1, "throwable_switch"), 42, "above"),
                ("throwable_caster", "投掷释放", _cm(1, "throwable_caster"), 48, "above"),
                ("board", "乘坐载具", _cm(1, "board"), 44, "above"),
                ("cancel", "取消预瞄", _cm(1, "cancel"), 40, "below"),
            ]
        else:
            items = [
                ("joystick", "移动摇杆", self.game.joystick, 70, "above"),
                ("shoot", "射击", self.game.touch_buttons.get("shoot"), 62, "above"),
                ("aim", "瞄准", self.game.aim_button, 62, "below"),
                ("pause", "暂停", self.game.touch_buttons.get("pause"), 38, "above"),
                ("sprint", "疾跑", self.game.touch_buttons.get("sprint"), 40, "above"),
                ("skill_selector", "技能切换", self.game.skill_selector, 42, "above"),
                ("skill_caster", "技能释放", self.game.skill_caster, 52, "above"),
                ("throwable_switch", "投掷切换", self.game.throwable_switch_btn, 42, "above"),
                ("throwable_caster", "投掷释放", self.game.throwable_caster, 48, "above"),
                # v2.22.0：单机也提供「乘坐 / 取消」（单机坐不了车，但取消预瞄同样有用）
                ("board", "乘坐载具", getattr(self.game, "board_btn", None), 44, "above"),
                ("cancel", "取消预瞄", getattr(self.game, "cancel_btn", None), 40, "below"),
            ]
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        touches = self.game.touch_events or []

        # v2.9.14：滑动条持久化在 game 上（每帧重建会丢触控拖动状态）。
        # 回调只记录"当前值"，每帧再应用到当前选中控件，避免闭包捕获
        # 过期控件字典导致改到别的对象上。
        _ss = getattr(self.game, "hud_sliders", None)
        if _ss is None:
            from ui_pkg import Slider
            _ss = {
                # v2.9.15：放到**屏幕上方中央**（原在底部会被其它 HUD 按钮挡住）
                "size": Slider(180, 132, 340, 30, 0.5, 2.0, 1.0,
                               "按钮尺寸", None, step=0.05, fmt="%.2f×"),
                "alpha": Slider(760, 132, 340, 30, 40, 255, 255,
                                "按钮透明度", None, step=1, fmt="%d"),
            }
            self.game.hud_sliders = _ss
        # v2.9.15：固定上方中央，不再按屏幕下沿动态对齐
        for _sl in _ss.values():
            _sl.base_y = 132
        _sl_rects = [_v.get_scaled_rect(scale) for _v in _ss.values()]
        # 拖动独占：滑动条正在拖动的那根手指，所有事件都不再交给控件拖拽
        _sl_active_ids = set()
        for _sl in _ss.values():
            if getattr(_sl, "dragging", False) and getattr(_sl, "_touch_id", None) is not None:
                _sl_active_ids.add(_sl._touch_id)

        # 拖拽状态：game.hud_edit_drag = {"key":..., "touch_id":...}
        drag = getattr(self.game, "hud_edit_drag", None)

        def _rect_for(ctrl, radius):
            # v2.9.15：预览框随 size_scale 变化，拖动时立刻看得到
            _sc = float(getattr(ctrl, "size_scale", 1.0) or 1.0)
            r = int(radius * scale * _sc)
            bx = int(ctrl.base_x * scale)
            by = int(ctrl.base_y * scale)
            return pygame.Rect(bx - r - 12, by - r - 12, (r + 12) * 2, (r + 12) * 2), (bx, by), r

        def _find_ctrl(key):
            for k, label, ctrl, radius, side in items:
                if k == key:
                    return ctrl
            return None

        # 1) 触控事件处理（down 选中 / move 跟随 / up 放下）
        for e in touches:
            if e.get("id") in _sl_active_ids:
                continue
            if e["type"] == "down":
                # 落在滑动条上的手指不参与控件拖拽，避免两者抢同一触点
                if any(_r.collidepoint(e["pos"]) for _r in _sl_rects):
                    continue
                for key, label, ctrl, radius, side in items:
                    if ctrl is None:
                        continue
                    if not hasattr(ctrl, "base_x"):
                        continue
                    rect, (bx, by), r = _rect_for(ctrl, radius)
                    if rect.collidepoint(e["pos"]):
                        self.game.hud_edit_drag = {"key": key, "touch_id": e.get("id")}
                        self.game.hud_edit_selected = key
                        break
            elif e["type"] == "move":
                _drag = getattr(self.game, "hud_edit_drag", None)
                if _drag and (_drag.get("touch_id") is None or _drag["touch_id"] == e.get("id")):
                    ctrl = _find_ctrl(_drag["key"])
                    if ctrl is not None:
                        _nx = int(e["pos"][0] / scale)
                        _ny = int(e["pos"][1] / scale)
                        # v2.22.11：HUD 编辑器对 P1-P4 一律是完整 1280x720 全屏画布，
                        # 拖拽只夹到全屏；分屏小窗换算由游戏运行时负责。
                        if getattr(self.game, "hud_edit_fullscreen", False):
                            _pad = 24
                            _nx = max(_pad, min(BASE_WIDTH - _pad, _nx))
                            _ny = max(_pad, min(BASE_HEIGHT - _pad, _ny))
                        # v2.22.1：多人分屏时控件不许拖出自己那一格（否则会压到别人屏幕上）
                        elif _slot_i >= 2 or (str(target).startswith("P") and _topo >= 2):
                            try:
                                _vr = self.game.slot_view_rect_logical(_slot_i if _slot_i else 1)
                                _pad = 26
                                _nx = max(int(_vr[0]) + _pad, min(int(_vr[0] + _vr[2]) - _pad, _nx))
                                _ny = max(int(_vr[1]) + _pad, min(int(_vr[1] + _vr[3]) - _pad, _ny))
                            except Exception:
                                pass
                        ctrl.base_x = _nx
                        ctrl.base_y = _ny
                        self.game.hud_edit_dirty = True
            elif e["type"] == "up":
                _drag = getattr(self.game, "hud_edit_drag", None)
                if _drag and (_drag.get("touch_id") is None or _drag["touch_id"] == e.get("id")):
                    self.game.hud_edit_drag = None

        # 2) 鼠标拖动
        drag = getattr(self.game, "hud_edit_drag", None)
        if drag and drag.get("touch_id") is None:
            if mouse_pressed[0]:
                ctrl = _find_ctrl(drag["key"])
                if ctrl is not None:
                    ctrl.base_x = max(0, min(BASE_WIDTH, int(mouse_pos[0] / scale)))
                    ctrl.base_y = max(0, min(BASE_HEIGHT, int(mouse_pos[1] / scale)))
                    self.game.hud_edit_dirty = True
            else:
                self.game.hud_edit_drag = None
        elif not drag and mouse_pressed[0] and not any(
                _r.collidepoint(mouse_pos) for _r in _sl_rects):
            for key, label, ctrl, radius, side in items:
                if ctrl is None:
                    continue
                rect, (bx, by), r = _rect_for(ctrl, radius)
                if rect.collidepoint(mouse_pos):
                    self.game.hud_edit_drag = {"key": key, "touch_id": None}
                    self.game.hud_edit_selected = key
                    break

        # 3) 绘制控件（半透明框 + 名称）
        for key, label, ctrl, radius, side in items:
            if ctrl is None:
                continue
            rect, (bx, by), r = _rect_for(ctrl, radius)
            is_drag = bool(drag and drag["key"] == key)
            col = (180, 60, 220) if is_drag else (70, 140, 220)
            cell = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
            pygame.draw.circle(cell, (*col, 90), (rect.w // 2, rect.h // 2), r + 6, 3)
            pygame.draw.circle(cell, (255, 255, 255, 120), (rect.w // 2, rect.h // 2), r - 6, 1)
            # v2.9.15：透明度调整实时可见（预览格按 alpha 淡出）
            _pa = int(getattr(ctrl, "alpha", 255) or 255)
            if _pa < 250:
                cell.set_alpha(max(0, _pa))
            self.screen.blit(cell, (rect.x, rect.y))
            pygame.draw.line(self.screen, (255, 255, 255), (bx - 6, by), (bx + 6, by), 1)
            pygame.draw.line(self.screen, (255, 255, 255), (bx, by - 6), (bx, by + 6), 1)
            lbl = self.game.font.render(label, True, (230, 230, 245))
            lbl_y = by - r - 22
            if side == "below" or lbl_y < int(20 * scale):
                lbl_y = by + r + 22
            self.screen.blit(lbl, lbl.get_rect(center=(bx, lbl_y)))

        # ---- v2.9.14 样式调整：用滑动条改「按钮尺寸」与「按钮透明度」 ----
        # 血条/体力条编辑入口按需求移除，只保留按钮两项。
        _sel = getattr(self.game, "hud_edit_selected", None)
        _item_map = {it[0]: it[2] for it in items if len(it) >= 3}
        _ctrl = _item_map.get(_sel)

        _ss = self.game.hud_sliders
        # 选中项变化 → 滑动条同步到该控件当前值（不触发回调）
        if getattr(self.game, "_hud_slider_sel", None) != _sel and _ctrl is not None:
            _ss["size"].set_value(float(getattr(_ctrl, "size_scale", 1.0) or 1.0))
            _ss["alpha"].set_value(int(getattr(_ctrl, "alpha", 255) or 255))
            self.game._hud_slider_sel = _sel
        for _sl in _ss.values():
            _sl.enabled = _ctrl is not None
            if _sl.update(mouse_pos, mouse_pressed, touches, scale):
                self.game.hud_edit_dirty = True
            _sl.draw(self.screen, self.game.font_small, scale)
        # 把滑动条当前值应用到选中控件（无闭包、无过期引用）
        if _ctrl is not None:
            _ctrl.size_scale = round(float(_ss["size"].value), 2)
            _ctrl.alpha = int(_ss["alpha"].value)
        _tip2 = self.game.font_small.render(
            ("拖动滑动条调整「%s」" % _sel) if _ctrl else "先点选一个控件，再用滑动条调整",
            True, (180, 210, 240))
        self.screen.blit(_tip2, _tip2.get_rect(center=(sw // 2, int(sh - 172 * scale))))

        # 4) 底部操作按钮：保存 / 重置 / 返回
        by0 = int(sh - int(70 * scale))
        save_r = pygame.Rect(int(sw // 2 - 250 * scale), by0, int(160 * scale), int(50 * scale))
        reset_r = pygame.Rect(int(sw // 2 - 80 * scale), by0, int(160 * scale), int(50 * scale))
        back_r = pygame.Rect(int(sw // 2 + 90 * scale), by0, int(160 * scale), int(50 * scale))
        for rect, txt, col in [
            (save_r, "保存布局", (80, 200, 120)),
            (reset_r, "重置默认", (220, 170, 80)),
            (back_r, "返回", (220, 90, 90)),
        ]:
            pygame.draw.rect(self.screen, (*col, 160), rect, border_radius=8)
            pygame.draw.rect(self.screen, (255, 255, 255), rect, 2, border_radius=8)
            lbl = self.game.font_large.render(txt, True, WHITE)
            self.screen.blit(lbl, lbl.get_rect(center=rect.center))
        if self._clicked(save_r, mouse_pos, mouse_pressed, touches, "hud_save"):
            self.game._save_hud_layout(target)
            self.game.hud_edit_dirty = False
            self.game.hud_layout_feedback = {"text": f"{target} 布局已保存 ✓", "expire": pygame.time.get_ticks() + 1800}
        if self._clicked(reset_r, mouse_pos, mouse_pressed, touches, "hud_reset"):
            self.game._reset_hud_layout(target)
            self._hud_edit_load_target(target)
            self.game.hud_edit_dirty = False
            self.game.hud_layout_feedback = {"text": f"{target} 布局已重置为默认", "expire": pygame.time.get_ticks() + 1800}
        if self._clicked(back_r, mouse_pos, mouse_pressed, touches, "hud_back"):
            # v2.22.11：无论是否改动都退出编辑器并按「真实对局人数」重建控件，
            # 同时清掉全屏编辑画布/拓扑档位，避免临时控件与坐标残留到游戏里。
            try:
                self.game._hud_edit_exit_restore()
            except Exception:
                if self.game.is_multiplayer_active():
                    self.game._setup_multiplayer_controls()
                else:
                    self.game._setup_touch_controls()
                    self.game._apply_hud_layout()
            self.game.state = GameState.SETTINGS
            getattr(self.game, "sync_settings_sliders", lambda: None)()
        # ===== 保存/重置强反馈提示 =====
        fb = getattr(self.game, "hud_layout_feedback", None)
        if fb and pygame.time.get_ticks() < fb["expire"]:
            fb_txt = self.game.font_large.render(fb["text"], True, (80, 230, 120))
            pygame.draw.rect(self.screen, (20, 60, 30), fb_txt.get_rect(center=(sw // 2, int(sh - 70 * scale))).inflate(24, 12), border_radius=8)
            pygame.draw.rect(self.screen, (80, 230, 120), fb_txt.get_rect(center=(sw // 2, int(sh - 70 * scale))).inflate(24, 12), 2, border_radius=8)
            self.screen.blit(fb_txt, fb_txt.get_rect(center=(sw // 2, int(sh - 70 * scale))))

    def _hud_edit_load_target(self, target):
        """切换 HUD 编辑目标时，把对应布局载入控件。

        v2.22.11：单机与 P1-P4 一律在完整 1280x720 全屏画布上编辑；
        P1-P4 的归一化布局由游戏在运行时映射到各自分屏小窗，与 2/3/4 人拓扑无关。
        """
        g = self.game
        # ---- 单机：全屏默认控件 + 单机绝对布局 ----
        if target == "单机":
            g.hud_edit_fullscreen = True
            g.hud_edit_slot = 0
            try:
                g._build_editor_single_controls()
            except Exception:
                # 兜底：旧的内联构造
                from ui import (VirtualJoystick, AimButton, TouchButton,
                                SkillSelector, SkillCaster)
                g.joystick = VirtualJoystick(120, BASE_HEIGHT - 120, 70)
                g.aim_button = AimButton(BASE_WIDTH - 620, BASE_HEIGHT - 250, 68)
                g.touch_buttons["shoot"] = TouchButton(BASE_WIDTH - 500, BASE_HEIGHT - 145, 52, "射击", RED)
                g.touch_buttons["pause"] = TouchButton(60, 55, 38, "II", GRAY)
                g.touch_buttons["sprint"] = TouchButton(210, BASE_HEIGHT - 130, 40, "疾跑", AMBER)
                g.skill_selector = SkillSelector(1060, BASE_HEIGHT - 320, 42)
                g.skill_caster = SkillCaster(1150, BASE_HEIGHT - 145, 52)
                g.throwable_switch_btn = TouchButton(910, BASE_HEIGHT - 320, 42, "投掷", ORANGE)
                g.throwable_caster = SkillCaster(970, BASE_HEIGHT - 145, 48)
            g._apply_layout_to(g.config.hud_layout or {})
            return

        # ---- P1-P4：先按当前编辑器档位建齐控件，再把目标槽位切到全屏画布 ----
        try:
            idx = int(target[1:])
        except Exception:
            idx = 1
        try:
            _topo = int(getattr(g, "hud_edit_topology", 1) or 1)
        except Exception:
            _topo = 1
        g._hud_edit_min_slots = max(_topo, idx)
        if _topo < idx:
            g.hud_edit_topology = idx
        try:
            g._setup_multiplayer_controls()
        except Exception:
            pass
        try:
            g._hud_edit_enter_fullscreen(idx)
        except Exception:
            g.hud_edit_fullscreen = True

    def _draw_play_select(self):
        """开始游戏 → 单人/多人 选择"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width
        title = self.game.font_title.render("选择游戏方式", True, WHITE)
        self.screen.blit(title, title.get_rect(center=(sw // 2, int(100 * scale))))
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        descs = ["独自面对尸潮，体验完整剧情", "同一屏幕双人合作 / 对战"]
        for i, btn in enumerate(self.game.play_select_buttons):
            if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                if i == 0:
                    self.game.multiplayer_mode = None
                    # v2.5.10：单人模式强制关闭 PvP 开关（防止上局 PvP 残留导致单人模式出现毒圈/阵营）
                    self.game.config.pvp_enabled = False
                    self.game.state = GameState.MODE_SELECT
                elif i == 1:
                    self.game.state = GameState.MULTIPLAYER_SELECT
                elif i == 2:
                    self.game.state = GameState.MENU
            btn.draw(self.screen, self.game.font_large, scale)
            if i < 2:
                d = self.game.font_small.render(descs[i], True, LIGHT_GRAY)
                self.screen.blit(d, d.get_rect(center=(sw // 2, int((310 + i * 80) * scale))))

    def _draw_multiplayer_select(self):
        """多人游戏 → 同屏双人"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width
        title = self.game.font_title.render("多人游戏", True, WHITE)
        self.screen.blit(title, title.get_rect(center=(sw // 2, int(100 * scale))))
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        descs = ["同一屏幕，两个游戏画面，共享战场",
                 "局域网/热点联机：建房或加入，最多 8 人 · N 队"]
        for i, btn in enumerate(self.game.multiplayer_select_buttons):
            if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
                if i == 0:
                    self.game.multiplayer_mode = "same_screen"
                    # v2.2.9：进入同屏多人房间配置（人数/玩法/阵营/难度/地图/模式/统一武器）
                    g = self.game
                    if not getattr(g, 'coop_player_count', None):
                        g.coop_player_count = 2
                    if not hasattr(g, 'room_map_idx'):
                        g.room_map_idx = 0
                    if not hasattr(g, 'room_weapon_idx'):
                        g.room_weapon_idx = 0
                    # v2.5.7：恢复上次的多人房间配置（名字/武器/角色/阵营）
                    try:
                        g._load_room_cfgs_from_config()
                    except Exception:
                        pass
                    self.game.state = GameState.MULTI_ROOM_CONFIG
                elif i == 1:
                    self.game.net_leave_session(quiet=True)
                    self.game.state = GameState.NET_ROOM_LIST
                elif i == 2:
                    self.game.state = GameState.PLAY_SELECT
            btn.draw(self.screen, self.game.font_large, scale)
            if i < len(descs):
                d = self.game.font_small.render(descs[i], True, LIGHT_GRAY)
                self.screen.blit(d, d.get_rect(center=(sw // 2, int((262 + i * 92) * scale))))

    def _draw_multi_room_config(self):
        """v2.2.11 同屏多人房间配置（下拉栏 + 逐玩家设置）：
        左栏全局（人数/玩法/阵营数/难度/模式/地图），右栏逐玩家（名字/武器/角色/阵营），
        支持一键统一应用到全部玩家，阵营按玩家显式分配。"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height  # v2.3.2：下拉滚动计算曾引用未定义的 sh（安卓端 NameError）
        g = self.game
        _all_ups = [te for te in getattr(g, 'touch_events', [])
                    if te.get("type") == "up" and te.get("pos") is not None]
        # v2.9.16：精确拦截。上一版在下拉展开时把 _ups **全部清空**，
        # 导致展开后连下拉行本身都点不动、页面按钮全废，末尾还用 4 元组
        # 解包 5 元组的 _dd_pending 直接抛 ValueError 打断整页绘制 ——
        # 这正是"下滑栏又点不动了"的根因。
        # 现在用上一帧缓存的下拉覆盖区域，只排除落在下拉行/选项列表内的
        # up（这些由下拉自己消费），其余点击照常交给页面按钮，不误触也不卡死。
        _dd_ov = [r for r in getattr(g, '_dd_overlay_rects', []) or []
                  if hasattr(r, 'collidepoint')]
        # v2.9.16：精确排除。落在"下拉行/选项覆盖区"的 up 由下拉自己消费
        # （不给页面按钮，杜绝误触）；区域外的 up 照常交给页面按钮，
        # 所以点「开始游戏 / 返回」一次就生效，不必先点一下收起下拉。
        # 上一版把 _ups 全清 → 下拉行自己也点不动，且末尾 4 元组解包
        # 5 元组抛 ValueError 打断整页绘制，这就是"下滑栏又点不动了"。
        _ups = [te for te in _all_ups
                if not any(_r.collidepoint(te["pos"]) for _r in _dd_ov)]
        _dd_ups = _all_ups
        _mv = [te for te in getattr(g, 'touch_events', [])
               if te.get("type") == "move" and te.get("pos") is not None]
        _dn = [te for te in getattr(g, 'touch_events', [])
               if te.get("type") == "down" and te.get("pos") is not None]
        _dd_pending = []  # v2.2.13 展开的下拉收集，末尾统一绘制（图层最上层+滚动）
        # v2.22.4：窗口布局编辑器是独立子页（不进 GameState，返回即回房间配置页）
        if getattr(g, "layout_editor_open", False):
            g.coop_player_count = max(2, min(4, int(getattr(g.config,
                                                            'same_screen_players', 2) or 2)))
            g.human_player_count = g.coop_player_count
            return self._draw_view_layout_editor(g)
        title = self.game.font_title.render("同屏多人 · 房间配置", True, WHITE)
        self.screen.blit(title, title.get_rect(center=(sw // 2, int(46 * scale))))
        # v2.22.3：人数取玩家上次的设定（2-4），不再硬写 2
        g.coop_player_count = max(2, min(4, int(getattr(g.config, 'same_screen_players', 2) or 2)))
        _se = getattr(g.config, 'slot_enabled', None) or {}
        g.human_player_count = max(2, min(4, 2 + sum(1 for _k in ("3", "4") if _se.get(_k, True))
                                    if g.coop_player_count >= 4 else g.coop_player_count))
        _pvpm = bool(getattr(g.config, 'pvp_enabled', False))
        _nteams = max(2, min(4, int(getattr(g.config, 'pvp_teams', 2) or 2)))
        # 候选数据
        _maps = ["岚川大学", "边境城区", "联合指挥区", "白垩走廊", "零号设施", "随机"]
        try:
            from config import MapType
            _map_vals = [MapType.SCHOOL, MapType.STREET, MapType.DOWNTOWN,
                         MapType.SUBURB, MapType.NUCLEAR_PLANT, None]
        except Exception:
            _map_vals = [None] * 6
        try:
            from config import WeaponType
            from weapons import Weapon
            _throw = {WeaponType.GRENADE, WeaponType.MOLOTOV, WeaponType.SMOKE_GRENADE}
            _wlist = [wt for wt in WeaponType if wt not in _throw]
            _wnames = [Weapon(wt).name for wt in _wlist]
        except Exception:
            _wlist, _wnames = [], []
        try:
            from config import CHARACTERS
            _clist = list(CHARACTERS.keys())
        except Exception:
            _clist = []
        # v2.9.21 **显示与实际不符修复**：difficulty 表与 config.difficulty 用的
        # 都是中文 key（"普通"），旧版这里写 ["easy","normal","hard","hell"]，
        # 页面显示「普通」却把 "normal" 存进配置，难度查表失败 → 选了等于没选。
        _diff_names = ["简单", "普通", "困难", "地狱"]
        _diff_keys = ["简单", "普通", "困难", "地狱"]
        _mode_names = ["无尽模式", "故事模式", "争分夺秒"]
        _cur_mode = getattr(g.config, 'game_mode', None)
        _cur_mode_name = getattr(_cur_mode, 'name', 'endless').lower() if _cur_mode else 'endless'
        _mode_idx = {"endless": 0, "story": 1, "timed": 2}.get(_cur_mode_name, 0)
        _cur_diff = getattr(g.config, 'difficulty', 'normal')
        _diff_idx = _diff_keys.index(_cur_diff) if _cur_diff in _diff_keys else 1
        g.room_map_idx = int(getattr(g, 'room_map_idx', 0) or 0) % len(_maps)
        # 逐玩家配置
        if not hasattr(g, 'room_player_cfgs') or not isinstance(g.room_player_cfgs, dict):
            g.room_player_cfgs = {1: {}, 2: {}, 3: {}, 4: {}}
        if not hasattr(g, 'room_sel_player') or not g.room_sel_player:
            g.room_sel_player = 1
        g.room_sel_player = max(1, min(g.coop_player_count, int(g.room_sel_player) or 1))
        _rpcs = g.room_player_cfgs
        _cur = _rpcs.setdefault(g.room_sel_player, {})
        # v2.2.12 下拉展开状态：不自动清除（此前无事件帧会误关 → "一闪而过"）。
        # 展开后由点击当前按钮/其他按钮/玩家标签/开始/返回 关闭。
        _dd = getattr(g, 'room_dropdown', None)
        # ===== 下拉通用绘制/交互 =====
        def _dd_box(rect, text, color=(28, 32, 44)):
            pygame.draw.rect(self.screen, color, rect, border_radius=10)
            _t = self.game.font.render(text, True, (235, 235, 235))
            self.screen.blit(_t, _t.get_rect(midleft=(rect.x + int(14 * scale), rect.centery)))

        def _dd_item(rect, text, sel=False):
            _c = (60, 130, 90) if sel else (38, 44, 58)
            pygame.draw.rect(self.screen, _c, rect, border_radius=8)
            pygame.draw.rect(self.screen, (90, 120, 150) if sel else (55, 62, 80), rect, 2, border_radius=8)
            _t = self.game.font.render(text, True, (245, 245, 245))
            self.screen.blit(_t, _t.get_rect(midleft=(rect.x + int(12 * scale), rect.centery)))

        def _apply_to_all(_g, _src_cfg):
            """v2.2.11 一键统一：把当前选中玩家的武器/角色/阵营应用到全部玩家"""
            for _i in range(1, 5):
                _c = _rpcs.setdefault(_i, {})
                if _src_cfg.get("weapon") is not None:
                    _c["weapon"] = _src_cfg["weapon"]
                if _src_cfg.get("char"):
                    _c["char"] = _src_cfg["char"]
                if _pvpm and _src_cfg.get("team") is not None:
                    _c["team"] = _src_cfg["team"]

        def _handle_dd(key, rect, options, setter, current):
            """下拉：点击展开；展开态收集到 _dd_pending（v2.2.13 图层/滚动修复：
            选项统一在页面末尾绘制，位于一切元素之上，支持滚轮与触控拖动滚动）"""
            if _dd == key:
                _dd_pending.append((key, rect, options, setter, current))
                return True
            if any(rect.collidepoint(te["pos"]) for te in _all_ups):
                g.room_dropdown = key if _dd != key else None
                return True
            return False

        lx = int(70 * scale)
        lw = int(300 * scale)
        rh = int(46 * scale)
        y = int(95 * scale)
        gap = int(12 * scale)
        # v2.4.0 房间购买提示（金币不足/已购买等反馈）
        try:
            _tip = getattr(g, 'multi_room_tip', None)
            if _tip:
                _ttxt = self.game.font_small.render(_tip[0], True, (255, 220, 120))
                self.screen.blit(_ttxt, _ttxt.get_rect(midtop=(sw // 2, int(68 * scale))))
                g.multi_room_tip = (_tip[0], _tip[1] - 1 / 60.0) if _tip[1] > 0 else None
        except Exception:
            pass
        # ---- 左栏：全局配置 ----
        pygame.draw.rect(self.screen, (20, 24, 34), (int(40 * scale), int(80 * scale),
                         int(360 * scale), int(470 * scale)), border_radius=14)
        lt = self.game.font.render("全局设置", True, (150, 200, 255))
        self.screen.blit(lt, lt.get_rect(midleft=(int(60 * scale), int(95 * scale))))
        y = int(130 * scale)
        # v2.22.5：人数 / 玩法 / 阵营数 改为**点击循环**按钮。
        # 原来这三项走下拉，展开后的选项列表会盖住下方各行，误点就把"玩法"
        # 切掉 → pvp_enabled 变 False → 右边"阵营"整行消失（用户报的怪象）。
        # 循环按钮一步一个状态，点错也好回退，触控更稳。
        # ---- 人数：2 / 3 / 4 ----
        _n_now = max(2, min(4, int(getattr(g, 'coop_player_count', 2) or 2)))
        _nb = pygame.Rect(lx, y, lw, rh)
        _dd_box(_nb, f"人数：{_n_now} 人（同屏）· 点击切换", (32, 40, 56))
        if any(_nb.collidepoint(te["pos"]) for te in _ups):
            _n_new = 2 if _n_now >= 4 else _n_now + 1
            _se0 = dict(getattr(g.config, "slot_enabled", None)
                        or {"1": True, "2": True, "3": True, "4": True})
            # 只把新人数范围内的槽位"补启用"，不强行关掉玩家手动开着的 P3/P4 ——
            # 否则一次切人数会把配置永久写死成"P4 禁用"，下次开局少一个人
            for _kk in ("3", "4"):
                if int(_kk) <= _n_new:
                    _se0[_kk] = True
            g.config.slot_enabled = _se0
            g.config.same_screen_players = _n_new
            g.coop_player_count = _n_new
            g.human_player_count = _n_new
            g.room_sel_player = max(1, min(_n_new, int(getattr(g, 'room_sel_player', 1) or 1)))
            g.room_dropdown = None
            try:
                g.config.save()
            except Exception:
                pass
            g.sync_local_viewports()
            _n_now = _n_new
        y += rh + gap
        # ---- 玩法：合作 ⇄ 对战（点击切换）----
        _pv = "对战 PvPvE（阵营对抗）" if _pvpm else "合作 nPvE（共同抗僵尸）"
        _pb = pygame.Rect(lx, y, lw, rh)
        _dd_box(_pb, f"玩法：{_pv}", (46, 36, 36) if _pvpm else (28, 32, 44))
        if any(_pb.collidepoint(te["pos"]) for te in _ups):
            g.config.pvp_enabled = (not _pvpm)
            g.room_dropdown = None
            try:
                g.config.save()
            except Exception:
                pass
            _pvpm = bool(g.config.pvp_enabled)
        y += rh + gap
        # ---- 阵营数：2 → 3 → 4 → 2（合作模式下灰显但可点，点了会先自动开 PvP）----
        if _pvpm:
            _tb = pygame.Rect(lx, y, lw, rh)
            _dd_box(_tb, f"阵营数：{_nteams} 阵营（{'ABCD'[:_nteams]}）· 点击切换", (50, 42, 34))
            if any(_tb.collidepoint(te["pos"]) for te in _ups):
                self._set_pvp_teams(g, 2 if _nteams >= 4 else _nteams + 1)
                g.room_dropdown = None
                _nteams = max(2, min(4, int(getattr(g.config, 'pvp_teams', 2) or 2)))
            y += rh + gap
        else:
            _tb = pygame.Rect(lx, y, lw, rh)
            _dd_box(_tb, "阵营数：—（合作模式，点击改 PvP）", (38, 44, 58))
            if any(_tb.collidepoint(te["pos"]) for te in _ups):
                g.config.pvp_enabled = True
                g.room_dropdown = None
                try:
                    g.config.save()
                except Exception:
                    pass
                _pvpm = True
            y += rh + gap
        # 难度
        _dd_box(pygame.Rect(lx, y, lw, rh), f"难度：{_diff_names[_diff_idx]}")
        if not _handle_dd("diff", pygame.Rect(lx, y, lw, rh),
                          [(n, k) for n, k in zip(_diff_names, _diff_keys)],
                          lambda v: setattr(g.config, 'difficulty', v), _diff_idx):
            y += rh + gap
        else:
            y += rh + gap
        # 模式
        _dd_box(pygame.Rect(lx, y, lw, rh), f"模式：{_mode_names[_mode_idx]}")
        if not _handle_dd("mode", pygame.Rect(lx, y, lw, rh),
                          [(n, i) for i, n in enumerate(_mode_names)],
                          lambda v: self._set_room_mode(g, v), _mode_idx):
            y += rh + gap
        else:
            y += rh + gap
        # 地图
        _dd_box(pygame.Rect(lx, y, lw, rh), f"地图：{_maps[g.room_map_idx]}")
        if not _handle_dd("map", pygame.Rect(lx, y, lw, rh),
                          [(m, i) for i, m in enumerate(_maps)],
                          lambda v: setattr(g, 'room_map_idx', v), g.room_map_idx):
            y += rh + gap
        else:
            y += rh + gap
        # ---- 右栏：逐玩家配置 ----
        rx = int(430 * scale)
        rw = sw - rx - int(40 * scale)
        pygame.draw.rect(self.screen, (20, 24, 34), (rx - int(10 * scale), int(80 * scale),
                         rw + int(20 * scale), int(470 * scale)), border_radius=14)
        lt = self.game.font.render("玩家设置（点击标签切换）", True, (150, 200, 255))
        self.screen.blit(lt, lt.get_rect(midleft=(rx + int(10 * scale), int(95 * scale))))
        # 玩家标签
        _plabels = ["P1", "P2", "P3", "P4"]
        _pw = (rw - int(24 * scale)) // 4
        _player_chips = []
        _se_all = dict(getattr(g.config, "slot_enabled", None)
                       or {"1": True, "2": True, "3": True, "4": True})
        for _pi in range(1, 5):
            _pr = pygame.Rect(rx + (_pi - 1) * (_pw + int(8 * scale)), int(118 * scale), _pw, int(40 * scale))
            _player_chips.append(_pr)
            _sel = _pi == g.room_sel_player
            _c = (60, 130, 90) if _sel else (40, 46, 60)
            pygame.draw.rect(self.screen, _c, _pr, border_radius=8)
            _nm = (_rpcs.get(_pi, {}).get("name") or "").strip()
            _txt = f"{_plabels[_pi - 1]}·{_nm[:6]}" if _nm else _plabels[_pi - 1]
            _t = self.game.font_small.render(_txt, True, (245, 245, 245))
            self.screen.blit(_t, _t.get_rect(center=_pr.center))
            # v2.22.4：点标签就能切到该玩家（P3/P4 被禁用时顺手把它重新启用），
            # 旧版限死 _pi <= coop_player_count，P3/P4 永远选不中。
            if any(_pr.collidepoint(te["pos"]) for te in _ups):
                if _pi >= 3 and not bool(_se_all.get(str(_pi), True)):
                    _se_all[str(_pi)] = True
                    g.config.slot_enabled = _se_all
                    g.config.same_screen_players = 4
                g.room_sel_player = _pi
                g.room_dropdown = None
                g.room_cfg_dirty = True
        # 选中玩家详细配置
        _cy = int(172 * scale)
        # 名字（可输入）—— v2.5.7 体验优化：
        #  1) 聚焦时有光标 + 明确提示（此前聚焦且为空时只显示"名字："，像坏了）；
        #  2) 点击输入框以外的区域自动退出输入态（此前只能按回车/ESC，
        #     在手机上根本退不出 → 键盘一直被输入框吃掉，其它操作无效）；
        #  3) 名字输入框位置记录到 g.room_name_rect 供输入处理使用。
        _nr = pygame.Rect(rx, _cy, rw, rh)
        g.room_name_rect = _nr
        _focus = bool(getattr(g, 'room_name_focus', False))
        pygame.draw.rect(self.screen, (30, 60, 50) if _focus else (28, 32, 44), _nr, border_radius=10)
        pygame.draw.rect(self.screen, (120, 220, 120) if _focus else (70, 78, 96), _nr, 2, border_radius=10)
        _name_val = (_cur.get('name') or '').strip()
        if _focus:
            _shown = _name_val if _name_val else "请输入名字…"
            _nt = self.game.font.render(f"名字：{_shown}", True, (235, 235, 255) if _name_val else (170, 200, 190))
            self.screen.blit(_nt, _nt.get_rect(midleft=(_nr.x + int(14 * scale), _nr.centery)))
            # 闪烁光标
            if int(time.time() * 2) % 2 == 0:
                _cx = _nr.x + int(14 * scale) + _nt.get_width() + int(3 * scale)
                pygame.draw.line(self.screen, (150, 255, 170),
                                 (_cx, _nr.centery - int(11 * scale)),
                                 (_cx, _nr.centery + int(11 * scale)), max(1, int(2 * scale)))
        else:
            _nt = self.game.font.render(f"名字：{_name_val}" if _name_val else "名字：点击输入…",
                                        True, (235, 235, 235) if _name_val else (150, 155, 170))
            self.screen.blit(_nt, _nt.get_rect(midleft=(_nr.x + int(14 * scale), _nr.centery)))
        if any(_nr.collidepoint(te["pos"]) for te in _ups):
            g.room_name_focus = True
            try:
                pygame.key.start_text_input()
            except Exception:
                pass
        elif _focus:
            # v2.5.7：点击别处 → 退出输入态（手机端最常见的"退不出输入"问题）
            _outside = [te for te in _ups
                        if not _nr.collidepoint(te["pos"])
                        and not any(_pr.collidepoint(te["pos"]) for _pr in _player_chips)]
            if _outside:
                g.room_name_focus = False
                try:
                    pygame.key.stop_text_input()
                except Exception:
                    pass
        _cy += rh + gap
        # 武器（v2.4.0 金币解锁：与单人商店共享 records，未拥有显示 🔒 价格，选中即购买）
        _wi = max(0, _wlist.index(_cur.get("weapon")) if _cur.get("weapon") in _wlist else 0)
        _wn = _wnames[_wi] if _wlist else "默认"
        _wopts = []
        for _wt in _wlist:
            _onm = Weapon(_wt).name
            if not g.records.is_weapon_owned(_wt.name):
                _onm = f"🔒 {_onm}（需补给抽取）"
            _wopts.append((_onm, _wt))
        def _pick_weapon(v):
            if g.records.is_weapon_owned(v.name):
                _cur.update(weapon=v)
                return
            _r = g.equip_buy_weapon(v)
            if _r == "ok":
                _cur.update(weapon=v)
                g.multi_room_tip = ("已购买并装备", 2.0)
            elif _r == "no_coin":
                g.multi_room_tip = ("金币不足，无法解锁该武器", 2.0)
            elif _r == "locked_wang":
                g.multi_room_tip = ("需先击败 王 才能解锁", 2.0)
            elif _r == "gacha_only":
                g.multi_room_tip = ("武器仅可通过「军械库补给」抽取获得", 2.0)
        # v2.9.3：删除多人房间的武器下拉栏 —— 武器统一走单人模式的分阶段
        # 选择流程（地图 → P1武器 → P1角色 → P2…），避免两套选择逻辑分叉。
        # 这里只做只读展示，并给一个进入正式流程的入口。
        # v2.9.21：房间页的 weapon 配置与分阶段流程页是两套数据源，旧版
        # 显示房间页的武器名但进游戏用的是流程页选的 → "实际与显示不符"。
        # 现在明确以流程页为准，并把房间配置同步成流程页的初始选择。
        _dd_box(pygame.Rect(rx, _cy, rw, rh), "武器：以开局流程页选择为准")
        _cy += rh + gap
        # 角色（v2.4.0 金币解锁：与单人共享 records）
        _ci = _clist.index(_cur.get("char")) if _cur.get("char") in _clist else 0
        _cn = _clist[_ci] if _clist else "—"
        _copts = []
        for _cnm in _clist:
            if not g.records.is_character_owned(_cnm):
                _cp = CHARACTERS.get(_cnm, {}).get("price", 0)
                _copts.append((f"🔒 {_cnm}（{_cp}金币）", _cnm))
            else:
                _copts.append((_cnm, _cnm))
        def _pick_char(v):
            if g.records.is_character_owned(v):
                _cur.update(char=v)
                return
            _r = g.equip_buy_character(v)
            if _r == "ok":
                _cur.update(char=v)
                g.multi_room_tip = ("已购买并装备", 2.0)
            elif _r == "no_coin":
                g.multi_room_tip = ("金币不足，无法解锁该角色", 2.0)
            elif _r == "locked_wang":
                g.multi_room_tip = ("需先击败 王 才能解锁", 2.0)
            elif _r == "gacha_only":
                g.multi_room_tip = ("武器仅可通过「军械库补给」抽取获得", 2.0)
        # v2.9.8：删除多人房间角色下拉栏，角色统一走分阶段流程页
        _dd_box(pygame.Rect(rx, _cy, rw, rh), "角色：以开局流程页选择为准")
        _cy += rh + gap
        # 阵营（PvP 时）v2.2.13：默认"自动（按序号轮转分阵营）"，
        # 修复"无论如何还是同阵营"——此前默认 team=1 让显式分支吞掉轮转
        if _pvpm:
            _traw = _cur.get("team")
            _ti = 0 if _traw is None else max(1, min(_nteams, int(_traw)))
            _team_v = ("自动（开局按序号轮转）" if _traw is None
                       else f"阵营 {'ABCD'[_ti - 1]}（共 {_nteams} 阵营）")
            _tbr = pygame.Rect(rx, _cy, rw, rh)
            _dd_box(_tbr, f"阵营：{_team_v} · 点击切换", (34, 42, 54))
            if any(_tbr.collidepoint(te["pos"]) for te in _ups):
                # 自动 → A → B → … → 自动
                _nxt = 0 if _ti >= _nteams else _ti + 1
                _cur.update(team=(None if _nxt == 0 else _nxt))
                g.room_dropdown = None
                g.room_cfg_dirty = True
            _cy += rh + gap
        # ---------- v2.22.3：同屏人数 / P3 P4 开关（就在房间配置页里配）----------
        _se = dict(getattr(g.config, "slot_enabled", None) or {"1": True, "2": True, "3": True, "4": True})
        _by2 = int(575 * scale)
        _cw3 = (lw - int(8 * scale)) // 2
        _chips = []
        for _k, _si in ((3, 0), (4, 1)):
            _on = bool(_se.get(str(_k), True))
            _cr = pygame.Rect(lx + _si * (_cw3 + int(8 * scale)), _by2, _cw3, int(30 * scale))
            _chips.append((_k, _cr, _on))
        for _k, _cr, _on in _chips:
            pygame.draw.rect(self.screen, (55, 110, 82) if _on else (98, 62, 62), _cr, border_radius=8)
            pygame.draw.rect(self.screen, (205, 240, 215) if _on else (225, 175, 175), _cr, 2, border_radius=8)
            _lt = self.game.font_small.render(
                "P%d：%s" % (_k, "启用" if _on else "禁用"), True, WHITE)
            self.screen.blit(_lt, _lt.get_rect(center=_cr.center))
            if any(_cr.collidepoint(te["pos"]) for te in _ups):
                _se[str(_k)] = (not _on)
                g.config.slot_enabled = dict(_se)
                _cnt = 2 + sum(1 for _x in ("3", "4") if _se.get(_x, True))
                g.config.same_screen_players = _cnt
                g.coop_player_count = _cnt
                g.human_player_count = _cnt
                try:
                    g.config.save()
                except Exception:
                    pass
        _cnt_now = 2 + sum(1 for _x in ("3", "4") if _se.get(_x, True))
        _nt = self.game.font_small.render(
            "本局同屏 %d 人（P1、P2 必有）" % _cnt_now, True, (190, 205, 225))
        self.screen.blit(_nt, _nt.get_rect(topleft=(lx, _by2 + int(36 * scale))))
        # v2.22.4：窗口布局编辑器入口（摆积木 / 面对面旋转）
        _lb = pygame.Rect(lx, _by2 + int(58 * scale), lw, int(40 * scale))
        pygame.draw.rect(self.screen, (70, 80, 130), _lb, border_radius=10)
        pygame.draw.rect(self.screen, (150, 175, 235), _lb, 2, border_radius=10)
        _lt2 = self.game.font_small.render("窗口布局 · 拖动摆放 / 旋转 ↻", True, WHITE)
        self.screen.blit(_lt2, _lt2.get_rect(center=_lb.center))
        if any(_lb.collidepoint(te["pos"]) for te in _ups):
            g.layout_editor_open = True
            g.layout_edit_slots = {k: list(v) for k, v in
                                   g.view_slot_norm_rects(g.coop_player_count).items()}
            g.layout_drag = None

        # 按钮：一键统一 / 开始 / 返回
        by = int(575 * scale)
        ub = pygame.Rect(rx, by, int(rw * 0.48), int(52 * scale))
        pygame.draw.rect(self.screen, (90, 110, 200), ub, border_radius=12)
        ut = self.game.font.render("当前配置应用到全部", True, WHITE)
        self.screen.blit(ut, ut.get_rect(center=ub.center))
        if any(ub.collidepoint(te["pos"]) for te in _ups):
            _apply_to_all(g, _cur)
        sb = pygame.Rect(int(sw * 0.5 - 250 * scale), int(660 * scale), int(230 * scale), int(46 * scale))
        pygame.draw.rect(self.screen, (40, 150, 80), sb, border_radius=12)
        st = self.game.font.render("开始游戏", True, WHITE)
        self.screen.blit(st, st.get_rect(center=sb.center))
        if any(sb.collidepoint(te["pos"]) for te in _ups):
            g.room_name_focus = False
            try:
                pygame.key.stop_text_input()
            except Exception:
                pass
            self._start_multi_room_game()
        bb = pygame.Rect(int(sw * 0.5 + 20 * scale), int(660 * scale), int(230 * scale), int(46 * scale))
        pygame.draw.rect(self.screen, (170, 60, 60), bb, border_radius=12)
        bt = self.game.font.render("返回", True, WHITE)
        self.screen.blit(bt, bt.get_rect(center=bb.center))
        if any(bb.collidepoint(te["pos"]) for te in _ups):
            g.room_name_focus = False
            try:
                pygame.key.stop_text_input()
            except Exception:
                pass
            # v2.5.7：返回时也保存房间配置
            try:
                g._save_room_cfgs_to_config()
            except Exception:
                pass
            g.state = GameState.MULTIPLAYER_SELECT

        # ===== v2.2.13 末尾统一绘制展开的下拉（图层最上层 + 内置滑动条）=====
        if _dd_pending:
            _sc = getattr(g, 'dd_scroll', None)
            if _sc is None:
                _sc = {}
                g.dd_scroll = _sc
            _ih = int(42 * scale)
            _gap_i = int(3 * scale)
            for _dkey, _drect, _dopts, _dset, _dcur in _dd_pending:
                # 可见行数（到底部，最多显示）
                _max_rows = max(1, int((sh - _drect.bottom - int(20 * scale)) // (_ih + _gap_i)))
                _max_rows = min(_max_rows, len(_dopts))
                # v2.3.4：Android 触控坐标可能为 float，滚动值必须强制 int（否则 _dopts[float] 崩溃）
                _sval = int(_sc.get(_dkey, 0) or 0)
                _smax = max(0, len(_dopts) - _max_rows)
                _sval = int(max(0, min(_smax, _sval)))
                _list_w = _drect.width
                _list_h = _max_rows * (_ih + _gap_i)
                _bar_w = int(9 * scale)
                _bar_x = _drect.x + _list_w - _bar_w - int(3 * scale)
                _list_rect = pygame.Rect(_drect.x, _drect.bottom, _list_w, _list_h)
                # 滚轮滚动
                for _te in getattr(g, 'touch_events', []):
                    if _te.get("type") == "wheel":
                        _sval = int(max(0, min(_smax, int(_sval) - int(_te.get("dy", 0)))))
                # v2.5.0 滑动栏灵敏度：列表区任意位置按下即可拖动（手指滑到哪列表到哪），
                # 按下后未移动(<4px)抬起=点击选中；移动超阈值进入滚动（拖动中抬起不误选）
                _bar_h = max(int(22 * scale), int(_list_h * _max_rows / len(_dopts))) if _smax > 0 else 0
                _track_h = max(1.0, float(_list_h - _bar_h))
                if getattr(g, 'dd_drag', None) == _dkey:
                    _last = getattr(g, 'dd_drag_y', None)
                    _start = float(getattr(g, 'dd_drag_start', _last) or _last or 0)
                    _fy = float(_mv[-1]["pos"][1]) if _mv else float(_last or 0)
                    if _smax > 0 and abs(_fy - _start) >= max(4.0, 5.0 * scale):
                        _ratio = (_fy - _drect.bottom) / float(_list_h)
                        _sval = int(max(0, min(_smax, round(max(0.0, min(1.0, _ratio)) * _smax))))
                        g.dd_drag_moved = True
                    if _mv:
                        g.dd_drag_y = int(_mv[-1]["pos"][1])
                for _te in _dn:
                    if _list_rect.collidepoint(_te["pos"]):
                        g.dd_drag = _dkey
                        g.dd_drag_y = _te["pos"][1]
                        g.dd_drag_start = _te["pos"][1]
                        g.dd_drag_moved = False
                # 手指抬起（任意位置）→ 结束拖动
                if getattr(g, 'dd_drag', None) == _dkey:
                    for _te in _ups:
                        g.dd_drag = None
                        break
                # 绘制选项（裁剪到屏幕）
                # v2.3.3：用 clip() 返回新 Rect——clip_ip 在部分 Android pygame 构建缺失
                _clip = pygame.Rect(_drect.x, _drect.bottom, _list_w, _list_h)
                _clip = _clip.clip(pygame.Rect(0, 0, sw, sh))
                old_clip = self.screen.get_clip()
                self.screen.set_clip(_clip)
                for _oi in range(_max_rows):
                    _gidx = int(_sval) + _oi
                    if _gidx >= len(_dopts):
                        break
                    _opt, _val = _dopts[_gidx]
                    _or = pygame.Rect(_drect.x, _drect.bottom + _oi * (_ih + _gap_i), _list_w - _bar_w - int(4 * scale), _ih)
                    _dd_item(_or, _opt, _gidx == _dcur)
                    if (not getattr(g, 'dd_drag_moved', False)
                            and any(_or.collidepoint(te["pos"]) for te in _dd_ups)):
                        _dset(_val)
                        g.room_dropdown = None
                        g.dd_drag = None
                        g.dd_drag_moved = False
                self.screen.set_clip(old_clip)
                # 滚动条（滑块位置与拖动映射一致：value → 滑块中心）
                if _smax > 0:
                    _bar_y = _drect.bottom + int((_list_h - _bar_h) * (_sval / _smax))
                    pygame.draw.rect(self.screen, (70, 78, 96), (_bar_x, _drect.bottom, _bar_w, _list_h), border_radius=4)
                    pygame.draw.rect(self.screen, (150, 170, 200), (_bar_x, _bar_y, _bar_w, _bar_h), border_radius=4)
                _sc[_dkey] = int(_sval)
        # v2.9.16：缓存下拉覆盖区域供下一帧精确排除；点区域外才关闭下拉
        if _dd_pending:
            _ov = []
            for _dk, _dr, _dop, _dst, _dc in _dd_pending:   # 5 元组！
                _ov.append(_dr)
                _maxr = max(1, int((sh - _dr.bottom - int(20 * scale)) //
                                   max(1, int(42 * scale) + int(3 * scale))))
                _ov.append(pygame.Rect(_dr.x, _dr.bottom, _dr.width,
                                       min(_maxr, len(_dop)) *
                                       (int(42 * scale) + int(3 * scale))))
            g._dd_overlay_rects = _ov
            if _all_ups and getattr(g, 'room_dropdown', None):
                if not any(_r.collidepoint(te["pos"])
                           for te in _all_ups for _r in _ov):
                    g.room_dropdown = None
                    g.dd_drag = None
                    g._dd_overlay_rects = []
        else:
            g._dd_overlay_rects = []

        # v2.9.18：AI 入口移到右上角（旧位置 sh-62 正好压住
        # 「开始游戏 / 返回」650*scale 那排按钮，造成重合误触）。
        _bot_r = pygame.Rect(int(sw - 236 * scale), int(22 * scale),
                             int(210 * scale), int(44 * scale))
        pygame.draw.rect(self.screen, (36, 58, 80), _bot_r, border_radius=10)
        pygame.draw.rect(self.screen, (105, 175, 230), _bot_r, 2, border_radius=10)
        _bt = self.game.font_small.render("AI 玩家设置", True, (225, 240, 255))
        self.screen.blit(_bt, _bt.get_rect(center=_bot_r.center))
        if any(_bot_r.collidepoint(te["pos"]) for te in _all_ups):
            g.state = GameState.BOT_CONFIG

    def _set_room_mode(self, g, idx):
        try:
            from config import GameMode
            g.config.game_mode = [GameMode.ENDLESS, GameMode.STORY, GameMode.TIMED][idx]
        except Exception:
            pass

    # ==================================================================
    # v2.22.4：同屏窗口布局编辑器（"摆积木" + 面对面旋转）
    # ==================================================================
    def _layout_commit(self, g):
        """把编辑器里的坐标落盘为 custom 布局（只在松手/切预设时调用，不每帧写盘）"""
        try:
            _n = max(2, min(4, int(getattr(g, "coop_player_count", 2) or 2)))
            _slots = {str(k): [float(_c) for _c in v]
                      for k, v in (getattr(g, "layout_edit_slots", {}) or {}).items()
                      if 1 <= int(k) <= _n}
            g.config.view_slots = _slots
            g.config.view_layout = "custom"
            g.config.save()
            try:
                g.sync_local_viewports()
            except Exception:
                pass
        except Exception:
            pass

    def _draw_view_layout_editor(self, g):
        """拖动方块调整每个玩家的窗口位置；方块右上角 ↻ 让该窗口整体旋转 180°
        （现实里两人对坐一台设备时，各自那半屏要正对自己）。"""
        scale = self.game.scale
        sw = g.scaled_width
        sh = g.scaled_height
        self.screen.fill((13, 15, 21))
        _ups = [te for te in getattr(g, "touch_events", [])
                if te.get("type") == "up" and te.get("pos") is not None]
        _dns = [te for te in getattr(g, "touch_events", [])
                if te.get("type") == "down" and te.get("pos") is not None]
        _mvs = [te for te in getattr(g, "touch_events", [])
                if te.get("type") == "move" and te.get("pos") is not None]
        n = max(2, min(4, int(getattr(g, "coop_player_count", 2) or 2)))
        if not isinstance(getattr(g, "layout_edit_slots", None), dict) or not g.layout_edit_slots:
            try:
                g.layout_edit_slots = {k: list(v)
                                       for k, v in g.view_slot_norm_rects(n).items()}
            except Exception:
                g.layout_edit_slots = {}
        slots = {}
        for k in range(1, n + 1):
            _v = (g.layout_edit_slots or {}).get(k) or (g.layout_edit_slots or {}).get(str(k))
            if _v:
                slots[k] = [float(_v[0]), float(_v[1]), float(_v[2]), float(_v[3])]
            else:
                slots[k] = list(g._view_norm_auto(k, n))
        g.layout_edit_slots = slots

        _t = self.game.font_title.render("同屏窗口布局 · 拖动摆放", True, WHITE)
        self.screen.blit(_t, _t.get_rect(center=(sw // 2, int(40 * scale))))
        _sub = self.game.font_small.render(
            "拖方块改位置（自动吸附）；方块右上角 ↻ 每点一次让该玩家画面顺时针转 90°（两人对坐各看一头）",
            True, (170, 185, 210))
        self.screen.blit(_sub, _sub.get_rect(center=(sw // 2, int(74 * scale))))

        # ---- 预设 ----
        _presets = [("自动", "auto"), ("并排", "row"), ("两排两列", "grid"),
                    ("上三下一", "top3"), ("竖排", "col")]
        _cur_key = g.view_layout_key()
        _pw = int((sw - 160 * scale) / len(_presets))
        for _i, (_lab, _key) in enumerate(_presets):
            _r = pygame.Rect(int(80 * scale) + _i * _pw, int(96 * scale),
                             _pw - int(8 * scale), int(38 * scale))
            _on = (_cur_key == _key)
            pygame.draw.rect(self.screen, (60, 120, 90) if _on else (44, 50, 66),
                             _r, border_radius=9)
            pygame.draw.rect(self.screen, (200, 240, 215) if _on else (110, 120, 140),
                             _r, 2, border_radius=9)
            _lt = self.game.font_small.render(_lab, True, WHITE)
            self.screen.blit(_lt, _lt.get_rect(center=_r.center))
            if any(_r.collidepoint(te["pos"]) for te in _ups):
                g.config.view_layout = _key
                try:
                    g.config.view_slots = {}
                    g.layout_edit_slots = {k: list(v)
                                           for k, v in g.view_slot_norm_rects(n).items()}
                    g.config.save()
                    g.sync_local_viewports()
                except Exception:
                    pass
                return

        # ---- 画布 ----
        cv = pygame.Rect(int(80 * scale), int(152 * scale),
                         sw - int(160 * scale), sh - int(300 * scale))
        pygame.draw.rect(self.screen, (24, 27, 36), cv, border_radius=10)
        try:
            _gh = max(6, int(24 * scale))
            for _gx in range(cv.x, cv.right, _gh):
                pygame.draw.line(self.screen, (32, 36, 48), (_gx, cv.y), (_gx, cv.bottom))
            for _gy in range(cv.y, cv.bottom, _gh):
                pygame.draw.line(self.screen, (32, 36, 48), (cv.x, _gy), (cv.right, _gy))
        except Exception:
            pass
        pygame.draw.rect(self.screen, (120, 140, 190), cv, 2, border_radius=10)

        _cols = {1: (210, 120, 100), 2: (110, 170, 215), 3: (200, 180, 90), 4: (150, 200, 130)}
        _boxes = {}
        for k in range(1, n + 1):
            _x, _y, _w, _h = slots[k]
            _r = pygame.Rect(int(cv.x + _x * cv.w), int(cv.y + _y * cv.h),
                             max(int(24 * scale), int(_w * cv.w)),
                             max(int(20 * scale), int(_h * cv.h)))
            _r = _r.clip(cv)
            _boxes[k] = _r
            _c = _cols.get(k, (160, 160, 160))
            _surf = pygame.Surface(_r.size, pygame.SRCALPHA)
            _surf.fill((*_c, 70))
            self.screen.blit(_surf, _r.topleft)
            pygame.draw.rect(self.screen, _c, _r, max(2, int(2 * scale)), border_radius=8)
            _lab = self.game.font.render("P%d" % k, True, (250, 250, 250))
            self.screen.blit(_lab, _lab.get_rect(center=(_r.centerx, _r.centery)))
            _ang = int((getattr(g.config, "view_rot", None) or {}).get(str(k), 0) or 0) % 360
            _br = pygame.Rect(_r.right - int(40 * scale), _r.y + int(6 * scale),
                              int(34 * scale), int(26 * scale))
            pygame.draw.rect(self.screen, (70, 60, 40) if not _ang else (140, 110, 50),
                             _br, border_radius=6)
            _bl = self.game.font_small.render("↻%d" % _ang, True, WHITE)
            self.screen.blit(_bl, _bl.get_rect(center=_br.center))
            _boxes[k] = (_r, _br)

        # ---- 交互：旋转 / 拖动 ----
        _drag = getattr(g, "layout_drag", None)
        for te in _dns:
            _px, _py = te["pos"]
            for k in range(1, n + 1):
                _r, _br = _boxes[k]
                if _br.collidepoint((_px, _py)):
                    _d = dict(getattr(g.config, "view_rot", None) or {})
                    _a = int(_d.get(str(k), 0) or 0) % 360
                    _d[str(k)] = (_a + 90) % 360   # v2.22.5：每次 +90°，0→90→180→270
                    g.config.view_rot = _d
                    try:
                        g.config.save()
                    except Exception:
                        pass
                    _drag = None
                    break
                if _r.collidepoint((_px, _py)):
                    try:
                        _nx = (_px - cv.x) / max(1.0, float(cv.w))
                        _ny = (_py - cv.y) / max(1.0, float(cv.h))
                    except Exception:
                        _nx, _ny = 0.0, 0.0
                    _drag = {"slot": k, "gx": _nx - slots[k][0], "gy": _ny - slots[k][1]}
                    break
        if _drag is not None and _mvs:
            try:
                _px, _py = _mvs[-1]["pos"]
                _nx = (_px - cv.x) / max(1.0, float(cv.w)) - float(_drag.get("gx", 0.0))
                _ny = (_py - cv.y) / max(1.0, float(cv.h)) - float(_drag.get("gy", 0.0))
                _k = int(_drag.get("slot", 1))
                if _k in slots:
                    _w, _h = slots[_k][2], slots[_k][3]
                    _nx = round(_nx * 24.0) / 24.0
                    _ny = round(_ny * 24.0) / 24.0
                    slots[_k][0] = max(0.0, min(1.0 - _w, _nx))
                    slots[_k][1] = max(0.0, min(1.0 - _h, _ny))
            except Exception:
                pass
        if _ups:
            if _drag is not None:
                _drag = None
                g.layout_edit_slots = slots
                self._layout_commit(g)
        g.layout_drag = _drag

        # ---- 底部按钮 ----
        _bk = pygame.Rect(int(sw // 2 - 230 * scale), sh - int(92 * scale),
                          int(150 * scale), int(48 * scale))
        pygame.draw.rect(self.screen, (60, 120, 90), _bk, border_radius=10)
        _bt = self.game.font.render("返回", True, WHITE)
        self.screen.blit(_bt, _bt.get_rect(center=_bk.center))
        if any(_bk.collidepoint(te["pos"]) for te in _ups):
            g.layout_editor_open = False
            return
        _rs = pygame.Rect(int(sw // 2 + 80 * scale), sh - int(92 * scale),
                          int(150 * scale), int(48 * scale))
        pygame.draw.rect(self.screen, (120, 70, 70), _rs, border_radius=10)
        _rt = self.game.font.render("恢复默认", True, WHITE)
        self.screen.blit(_rt, _rt.get_rect(center=_rs.center))
        if any(_rs.collidepoint(te["pos"]) for te in _ups):
            g.config.view_layout = "auto"
            g.config.view_slots = {}
            g.config.view_rot = {}
            try:
                g.config.save()
                g.sync_local_viewports()
            except Exception:
                pass
            g.layout_edit_slots = {k: list(v) for k, v in g.view_slot_norm_rects(n).items()}
            return

    def _set_pvp_teams(self, g, n):
        """v2.22.4：阵营数 2/3/4 可自由选；已显式指定的阵营超界时收敛回来。"""
        try:
            n = max(2, min(4, int(n)))
            g.config.pvp_teams = n
            for _k, _cfg in (getattr(g, "room_player_cfgs", None) or {}).items():
                try:
                    _t = _cfg.get("team")
                    if _t is not None and int(_t) > n:
                        _cfg["team"] = n
                except Exception:
                    continue
            try:
                g.config.save()
            except Exception:
                pass
        except Exception:
            pass

    def _cycle_room_mode(self, g):
        """v2.2.9 房间模式循环：无尽 → 故事 → 争分夺秒（兼容旧调用）"""
        try:
            from config import GameMode
            _modes = [GameMode.ENDLESS, GameMode.STORY, GameMode.TIMED]
            cur = getattr(g.config, 'game_mode', GameMode.ENDLESS)
            if cur in _modes:
                g.config.game_mode = _modes[(_modes.index(cur) + 1) % len(_modes)]
            else:
                g.config.game_mode = GameMode.ENDLESS
        except Exception:
            pass

    def _start_multi_room_game(self):
        """v2.2.9/11 应用房间配置并开始同屏多人对局（逐玩家配置 + 显式阵营）"""
        g = self.game
        try:
            # v2.5.7：开局前把房间配置存盘（下次进房间配置页自动恢复）
            try:
                g._save_room_cfgs_to_config()
            except Exception:
                pass
            g.multiplayer_mode = "same_screen"
            # v2.22.3：这里也不能写死 2，否则选完人开局又变双人
            g.coop_player_count = max(2, min(4, int(getattr(g.config, 'same_screen_players', 2) or 2)))
            g.human_player_count = g.coop_player_count
            # 地图
            _maps = [None]
            try:
                from config import MapType
                _maps = [MapType.SCHOOL, MapType.STREET, MapType.DOWNTOWN,
                         MapType.SUBURB, MapType.NUCLEAR_PLANT, None]
            except Exception:
                pass
            g.room_map_idx = int(getattr(g, 'room_map_idx', 0) or 0) % len(_maps)
            _mv = _maps[g.room_map_idx]
            if _mv is not None:
                g.selected_map_for_story = _mv
            # 未单独配置的玩家沿用统一默认武器（默认 P1 的配置或手枪）
            _rpcs = getattr(g, 'room_player_cfgs', None) or {}
            try:
                from config import WeaponType
                _throw = {WeaponType.GRENADE, WeaponType.MOLOTOV, WeaponType.SMOKE_GRENADE}
                _wlist = [wt for wt in WeaponType if wt not in _throw]
                # 兜底：没配武器的玩家用 P1 武器（或默认第一个）
                _default_w = None
                for _i in range(1, 5):
                    _w2 = (_rpcs.get(_i) or {}).get("weapon")
                    if _w2 is not None:
                        _default_w = _w2
                        break
                if _default_w is None and _wlist:
                    _default_w = _wlist[0]
                if _default_w is not None:
                    g.selected_weapon = _default_w
            except Exception:
                pass
            # v2.9.21：把房间页的武器/角色同步成分阶段流程页的初始选择，
            # 保证「房间页显示」与「进游戏实际」一致（此前两套数据源分叉）。
            try:
                for _pi in (1, 2):
                    _c = _rpcs.get(_pi) or {}
                    if _c.get("weapon") is not None:
                        setattr(g, 'selected_weapon_p%d' % _pi, _c["weapon"])
                    if _c.get("char"):
                        setattr(g, 'selected_char_p%d' % _pi, _c["char"])
            except Exception:
                pass
            # v2.9.2：全模式走分阶段开局（地图 → P1武器 → P1角色 → P2…）
            # 此前直接跳 PLAYING，新流程从未对玩家生效。
            try:
                if hasattr(g, 'begin_setup_flow') and g.begin_setup_flow():
                    return
            except Exception:
                pass
            g.state = GameState.PLAYING
            g.start_game()
        except Exception as _e:
            try:
                from data_io import logger
                logger.log_exception(_e)
            except Exception:
                pass
            g.state = GameState.MULTI_ROOM_CONFIG

    def _draw_tutorial(self):
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width

        line_height = int(35 * scale)
        control_line_height = int(28 * scale)
        content_height = int(140 * scale) + len(self.game.tutorial_texts) * line_height + int(20 * scale) + 11 * control_line_height + 80
        max_scroll = max(0, content_height - self.game.scaled_height + 100)
        scroll_y = min(self.game.tutorial_scroll_offset, max_scroll)

        title = self.game.font_title.render("教程", True, WHITE)
        title_rect = title.get_rect(center=(sw // 2, int(80 * scale) - scroll_y))
        self.screen.blit(title, title_rect)

        y = int(140 * scale) - scroll_y
        for i, text in enumerate(self.game.tutorial_texts):
            color = AMBER if i == self.game.tutorial_step else WHITE
            text_surf = self.game.font.render(f"{i+1}. {text}", True, color)
            self.screen.blit(text_surf, (int(50 * scale), y))
            y += line_height

        y += int(20 * scale)
        controls = [
            "WASD - 移动", "鼠标 - 瞄准", "左键 - 射击",
            "Tab - 切换下一个技能", "G - 短按释放 / 长按瞄准释放技能",
            "1/2/3 - 切换武器", "R - 切换下一个武器", "ESC - 暂停"
        ]
        for control in controls:
            text_surf = self.game.font.render(control, True, GRAY)
            self.screen.blit(text_surf, (int(50 * scale), y))
            y += control_line_height

        # 使用预创建的按钮，不每帧创建新对象
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        # v2.22.11：实操教程入口（真实可玩的引导关卡）
        play_btn = self.game.tutorial_play_btn
        play_btn.visible = True
        if play_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            self.game.logger.info("进入实操教程")
            try:
                self.game.start_tutorial()
            except Exception as _e:
                self.game.logger.log_exception(_e)
        play_btn.draw(self.screen, self.game.font_large, scale)

        back_btn = self.game.tutorial_back_btn
        back_btn.visible = True
        if back_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            self.game.logger.info("教程返回按钮被点击")
            self.game.state = GameState.MENU
            self.game.tutorial_scroll_offset = 0
        back_btn.draw(self.screen, self.game.font_large, scale)

        if self.game.tutorial_scroll_offset > 0:
            hint = self.game.font_small.render("+ 继续上滑", True, GRAY)
            self.screen.blit(hint, (sw // 2 - 40, 10))
        if max_scroll > 0 and self.game.tutorial_scroll_offset < max_scroll:
            hint = self.game.font_small.render("- 继续下滑", True, GRAY)
            self.screen.blit(hint, (sw // 2 - 40, self.game.scaled_height - 30))

    def _draw_dialogue(self):
        g = self.game
        # v2.22.0：3/4 人四宫格时，全屏宽的字幕框会横跨下排两个视口，
        # 直接盖掉 P3/P4 的画面 —— 改成只画进 P1 的象限里。
        try:
            if g.local_human_count() >= 3:
                _r = g.player_view_rect(1)
                _sw, _sh = int(_r[2]), int(_r[3])
                _srf = _sc.overlay("dlg_quad", (_sw, _sh))
                if _srf is not None:
                    _srf.fill((0, 0, 0, 0))
                    g.dialogue.draw(_srf, g.font, g.font_large, _sw, _sh)
                    self.screen.blit(_srf, (int(_r[0] * g.scale), int(_r[1] * g.scale)))
                    return
        except Exception:
            pass
        g.dialogue.draw(self.screen, g.font, g.font_large,
                        g.scaled_width, g.scaled_height)

    def _draw_skill_select(self):
        """绘制技能卡选择界面"""
        if hasattr(self.game, 'skill_card_selector'):
            self.game.skill_card_selector.draw(
                self.screen, self.game.font, self.game.font_large, self.game.scale
            )

    def _draw_pause(self):
        overlay = _sc.overlay("pause_shade", (self.game.scaled_width, self.game.scaled_height))
        if overlay is not None:
            overlay.fill((*VOID_BLACK[:3], 200))
            self.screen.blit(overlay, (0, 0))

        title = self.game.font_title.render("暂停", True, WHITE)
        title_rect = title.get_rect(center=(self.game.scaled_width // 2, int(150 * self.game.scale)))
        self.screen.blit(title, title_rect)

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        _dlg = bool(getattr(self.game, "save_dialog_active", False))
        for i, btn in enumerate(self.game.pause_buttons):
            if _dlg:
                # 保存面板打开时不再响应底下的暂停按钮（否则点到"继续"就把面板丢了）
                continue
            # 非开发者模式下隐藏"开发者面板"按钮
            if btn.text == "开发者面板" and not getattr(self.game, 'dev_mode', False):
                continue
            # v2.5.8：P2 开发者面板按钮——仅多人模式（存在 P2）时显示
            if btn.text == "P2开发者面板":
                if not getattr(self.game, 'dev_mode', False):
                    continue
                if getattr(self.game, "player2", None) is None:
                    continue
            if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, self.game.scale):
                self.game.logger.info(f"暂停按钮 '{btn.text}' 被点击")
                if btn.text == "继续":
                    self.game.state = GameState.PLAYING
                elif btn.text == "符文":
                    self.game.prev_state = GameState.PAUSED
                    self.game.rune_view_scroll = 0
                    self.game.rune_selected = None
                    self.game.state = GameState.RUNE_VIEW
                elif btn.text == "技能树":
                    self.game.prev_state = GameState.PAUSED
                    self.game.state = GameState.SKILL_TREE
                    if hasattr(self.game, 'skill_tree_renderer'):
                        self.game.skill_tree_renderer.show()
                elif btn.text == "设置":
                    # 进入设置，标记从暂停进入
                    self.game.settings_from_pause = True
                    self.game.state = GameState.SETTINGS
                    getattr(self.game, "sync_settings_sliders", lambda: None)()
                elif btn.text == "开发者面板":
                    # 开发者模式下面板开关（P1 面板）
                    self.game.dev_panel_open = not getattr(self.game, 'dev_panel_open', False)
                    if hasattr(self.game, '_rebuild_dev_buttons'):
                        self.game._rebuild_dev_buttons(1)
                    self.game.state = GameState.PLAYING
                elif btn.text == "P2开发者面板":
                    # v2.5.8：P2 独立面板开关
                    try:
                        _st = self.game._dev_state(2)
                        _st.panel_open = not _st.panel_open
                        self.game._rebuild_dev_buttons(2)
                    except Exception:
                        pass
                    self.game.state = GameState.PLAYING
                elif btn.text == "保存进度":
                    # v2.22.0：任意模式都能在这里手动存档并给存档起名字
                    try:
                        self.game.open_save_dialog()
                    except Exception as _e:
                        self.game.logger.log_exception(_e)
                elif btn.text == "返回菜单":
                    # v2.21.0：暂停里退出也要落盘（以前直接跳菜单，什么都没存）
                    try:
                        _prev = self.game.state
                        self.game.state = GameState.PLAYING
                        self.game.save_game_state()
                        self.game.state = _prev
                    except Exception:
                        pass
                    self.game.state = GameState.MENU
            btn.draw(self.screen, self.game.font_large, self.game.scale)

        if _dlg:
            self._draw_save_dialog(mouse_pos, mouse_pressed)

    def _draw_save_dialog(self, mouse_pos, mouse_pressed):
        """v2.22.0 保存进度：命名输入框 + 保存 / 另存为新档 / 取消"""
        g = self.game
        scale = g.scale
        P = lambda v: int(v * scale)
        cx = BASE_WIDTH / 2

        _shade = _sc.overlay("save_dlg_shade", (g.scaled_width, g.scaled_height))
        if _shade is not None:
            _shade.fill((0, 0, 0, 150))
            self.screen.blit(_shade, (0, 0))
        _box = pygame.Rect(P(cx - 300), P(300), P(600), P(300))
        _bg = _sc.overlay("save_dlg_bg", (_box.w, _box.h))
        if _bg is not None:
            _bg.fill((0, 0, 0, 0))
            pygame.draw.rect(_bg, (18, 20, 27, 246), _bg.get_rect(), border_radius=P(14))
            pygame.draw.rect(_bg, (70, 120, 160, 255), _bg.get_rect(),
                             width=max(1, P(2)), border_radius=P(14))
            self.screen.blit(_bg, _box.topleft)
        else:
            pygame.draw.rect(self.screen, (18, 20, 27), _box, border_radius=P(14))

        _t = g.font_large.render("保存进度", True, (120, 210, 240))
        self.screen.blit(_t, _t.get_rect(center=(P(cx), P(336))))

        # 输入框
        _nr = pygame.Rect(P(cx - 230), P(372), P(460), P(46))
        g.save_dialog_rect = _nr
        _focus = bool(getattr(g, "save_dialog_focus", True))
        pygame.draw.rect(self.screen, (30, 46, 58) if _focus else (26, 30, 40), _nr,
                         border_radius=P(8))
        pygame.draw.rect(self.screen, (110, 200, 240) if _focus else (70, 78, 96), _nr,
                         width=max(1, P(2)), border_radius=P(8))
        _val = str(getattr(g, "save_dialog_text", "") or "")
        _shown = _val if _val else "给这个存档起个名字…"
        _txt = g.font.render(_shown, True, (238, 242, 250) if _val else (140, 148, 165))
        self.screen.blit(_txt, _txt.get_rect(midleft=(_nr.x + P(14), _nr.centery)))
        if _focus and int(time.time() * 2) % 2 == 0:
            _cx = _nr.x + P(14) + _txt.get_width() + P(4)
            pygame.draw.line(self.screen, (150, 235, 255),
                             (_cx, _nr.centery - P(11)), (_cx, _nr.centery + P(11)),
                             max(1, P(2)))
        # 点击输入框 → 聚焦
        if g.touch_events and any(_nr.collidepoint(_e.get("pos", (0, 0)))
                                  for _e in g.touch_events if _e.get("type") == "down"):
            g.save_dialog_focus = True

        _hint = g.font_small.render("同名可以重复存 · 存档在阵亡/结算时自动销毁", True, (150, 156, 172))
        self.screen.blit(_hint, _hint.get_rect(center=(P(cx), P(428))))

        _b_save, _b_new, _b_cancel = g.save_dialog_btns
        _b_new.base_y = 452
        if _b_save.update(mouse_pos, mouse_pressed, g.touch_events, scale):
            g.confirm_save_dialog(new_slot=False)
        elif _b_new.update(mouse_pos, mouse_pressed, g.touch_events, scale):
            g.confirm_save_dialog(new_slot=True)
        elif _b_cancel.update(mouse_pos, mouse_pressed, g.touch_events, scale):
            g.close_save_dialog()
        for _b in (_b_save, _b_new, _b_cancel):
            _b.draw(self.screen, g.font_medium, scale)

    def _draw_rune_view(self):
        """符文查看界面：显示玩家拥有的符文，点击符文查看详情"""
        g = self.game
        scale = g.scale
        sw, sh = g.scaled_width, g.scaled_height
        overlay = _sc.overlay("rune_view", (sw, sh)) or pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((*VOID_BLACK[:3], 215))
        self.screen.blit(overlay, (0, 0))

        title = g.font_title.render("我的符文", True, GOLD)
        self.screen.blit(title, title.get_rect(center=(sw // 2, int(60 * scale))))

        # 返回按钮（统一鼠标+触控点击）
        back_btn = pygame.Rect(int(30 * scale), int(25 * scale), int(120 * scale), int(40 * scale))
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        if self._clicked(back_btn, mouse_pos, mouse_pressed, g.touch_events, "rune_back"):
            if getattr(g, '_rune_back_cooldown', 0) <= 0:
                g._rune_back_cooldown = 0.3
                g.state = GameState.PAUSED
                g.rune_selected = None
        pygame.draw.rect(self.screen, RED, back_btn, border_radius=6)
        bt = g.font.render("返回", True, WHITE)
        self.screen.blit(bt, bt.get_rect(center=back_btn.center))

        if not hasattr(g, 'rune_manager') or not g.rune_manager or not g.rune_manager.runes:
            empty = g.font.render("尚未获得任何符文", True, GRAY)
            self.screen.blit(empty, empty.get_rect(center=(sw // 2, sh // 2)))
            return

        # 符文网格（可滚动）
        from runes import RUNE_CONFIG, RARITY_NAMES, RARITY_COLORS
        from config import RuneType
        items = list(g.rune_manager.runes.items())
        cell_w, cell_h = int(150 * scale), int(120 * scale)
        gap = int(16 * scale)
        cols = max(1, (sw - int(80 * scale)) // (cell_w + gap))
        rows_per_screen = max(1, (sh - int(160 * scale)) // (cell_h + gap))
        grid_top = int(110 * scale)
        # 滚动
        if hasattr(g, 'rune_view_scroll'):
            # 滚轮滚动
            scroll_total = max(0, (len(items) + cols - 1) // cols - rows_per_screen)
            g.rune_view_scroll = max(0, min(scroll_total, g.rune_view_scroll))
        clicked_idx = None
        for idx, (rt, stacks) in enumerate(items):
            row, col = divmod(idx, cols)
            if row < g.rune_view_scroll:
                continue
            if row >= g.rune_view_scroll + rows_per_screen:
                break
            rx = int(50 * scale) + col * (cell_w + gap)
            ry = grid_top + (row - g.rune_view_scroll) * (cell_h + gap)
            cfg = RUNE_CONFIG[rt]
            rect = pygame.Rect(rx, ry, cell_w, cell_h)
            # 选中高亮
            if g.rune_selected == rt:
                pygame.draw.rect(self.screen, GOLD, rect.inflate(6, 6), border_radius=8)
            pygame.draw.rect(self.screen, (40, 40, 45), rect, border_radius=8)
            pygame.draw.rect(self.screen, cfg["color"], rect, 2, border_radius=8)
            name = g.font.render(cfg["name"], True, cfg["color"])
            self.screen.blit(name, name.get_rect(center=(rect.centerx, ry + int(22 * scale))))
            lv = g.font_small.render(f"等级 {stacks}", True, WHITE)
            self.screen.blit(lv, lv.get_rect(center=(rect.centerx, ry + int(48 * scale))))
            rar = g.font_small.render(RARITY_NAMES.get(cfg["rarity"], "普通"), True, RARITY_COLORS.get(cfg["rarity"], GRAY))
            self.screen.blit(rar, rar.get_rect(center=(rect.centerx, ry + int(70 * scale))))
            if self._clicked(rect, mouse_pos, mouse_pressed, g.touch_events, ("rune_cell", idx)) and getattr(g, '_rune_click_cooldown', 0) <= 0:
                clicked_idx = idx

        # 点击符文 → 选中（查看详情）
        if clicked_idx is not None:
            g.rune_selected = items[clicked_idx][0]

        # 详情面板（右侧或下方）
        if g.rune_selected is not None and g.rune_selected in g.rune_manager.runes:
            rt = g.rune_selected
            cfg = RUNE_CONFIG[rt]
            stacks = g.rune_manager.runes[rt]
            # 关闭按钮（统一鼠标+触控点击）
            close_rect = pygame.Rect(int(sw - 50 * scale), int(160 * scale), int(36 * scale), int(36 * scale))
            if self._clicked(close_rect, mouse_pos, mouse_pressed, g.touch_events, "rune_close") and getattr(g, '_rune_close_cooldown', 0) <= 0:
                g.rune_selected = None
            detail_w = int(420 * scale)
            detail_h = int(300 * scale)
            detail_rect = pygame.Rect((sw - detail_w) // 2, (sh - detail_h) // 2 + int(20 * scale), detail_w, detail_h)
            panel = pygame.Surface((detail_w, detail_h), pygame.SRCALPHA)
            panel.fill((25, 25, 30, 245))
            self.screen.blit(panel, detail_rect.topleft)
            pygame.draw.rect(self.screen, cfg["color"], detail_rect, 3, border_radius=10)
            # 标题
            dtitle = g.font_large.render(cfg["name"], True, cfg["color"])
            self.screen.blit(dtitle, dtitle.get_rect(center=(detail_rect.centerx, detail_rect.y + int(35 * scale))))
            # 稀有度+等级
            dinfo = g.font.render(f"稀有度: {RARITY_NAMES.get(cfg['rarity'], '普通')}    等级: {stacks}", True, RARITY_COLORS.get(cfg["rarity"], GRAY))
            self.screen.blit(dinfo, dinfo.get_rect(center=(detail_rect.centerx, detail_rect.y + int(70 * scale))))
            # 描述（自动换行）
            desc = cfg["description"]
            words = desc
            max_w = detail_w - int(40 * scale)
            lines = []
            cur = ""
            for ch in words:
                test = cur + ch
                if g.font_small.size(test)[0] <= max_w:
                    cur = test
                else:
                    lines.append(cur)
                    cur = ch
            if cur:
                lines.append(cur)
            y = detail_rect.y + int(105 * scale)
            for line in lines:
                lt = g.font_small.render(line, True, WHITE)
                self.screen.blit(lt, (detail_rect.x + int(20 * scale), y))
                y += int(24 * scale)
            # 效果（等级相关）
            effect = self._rune_level_effect_text(rt, stacks)
            if effect:
                ef = g.font_small.render(effect, True, LIME)
                self.screen.blit(ef, (detail_rect.x + int(20 * scale), y + int(6 * scale)))

        pygame.display.flip()

    def _draw_falsegod_gameover(self):
        """伪神处决专用结算底图：黑日 / 眼 / 空间裂纹，与普通死亡页明显区分。"""
        import math as _m
        sw, sh = self.game.scaled_width, self.game.scaled_height
        cx, cy = sw // 2, int(sh * 0.38)
        _bg = _sc.overlay("falsegod_go", (sw, sh)) or pygame.Surface((sw, sh), pygame.SRCALPHA)
        # 深红径向底色
        for _i in range(9, 0, -1):
            _r = int(min(sw, sh) * 0.16 * _i)
            _a = int(10 + 12 * (9 - _i))
            _s = pygame.Surface((_r * 2, _r * 2), pygame.SRCALPHA)
            pygame.draw.circle(_s, (60 + _i * 4, 6, 14, _a), (_r, _r), _r)
            _bg.blit(_s, (cx - _r, cy - _r))
        # 黑日
        _R = int(min(sw, sh) * 0.22)
        pygame.draw.circle(_bg, (10, 7, 14, 235), (cx, cy), _R)
        pygame.draw.circle(_bg, (150, 24, 40, 200), (cx, cy), _R, 3)
        # 文字/语法式的同心环（时间与空间）
        for _k in range(3):
            _rr = _R + 16 + _k * 22
            _rect = pygame.Rect(cx - _rr, cy - _rr, _rr * 2, _rr * 2)
            pygame.draw.arc(_bg, (210, 200, 240, 90), _rect, 0.3 + _k, 2.4 + _k, 2)
        # 空间裂纹
        for _ang in range(0, 360, 24):
            _a = _m.radians(_ang)
            _x1, _y1 = cx + _m.cos(_a) * (_R - 6), cy + _m.sin(_a) * (_R - 6)
            _x2, _y2 = cx + _m.cos(_a) * (_R + 90), cy + _m.sin(_a) * (_R + 90)
            pygame.draw.line(_bg, (120, 30, 44, 90), (_x1, _y1), (_x2, _y2), 1)
        self.screen.blit(_bg, (0, 0))
        # v2.9.37：专用页标题固定在普通结算标题位（y=200），副标题紧随其下，
        # 避免旧版 cy+R+52 与下方统计行（280 起、每行 45）重叠。
        _scale = self.game.scale
        _sw = self.game.scaled_width
        try:
            _t = self.game.font_title.render("伪神处决", True, (240, 210, 214))
            self.screen.blit(_t, _t.get_rect(center=(_sw // 2, int(200 * _scale))))
            _s2 = self.game.font.render("你未能逃出祂的领域，时间与空间在此终结", True,
                                        (196, 186, 210))
            self.screen.blit(_s2, _s2.get_rect(center=(_sw // 2, int(243 * _scale))))
            # v2.9.42：神谕一行（希腊原文 + 中文），和"伪神"的语汇对齐
            _s3 = self.game.font_small.render("ΤΕΤΕΛΕΣΤΑΙ  一切已成定局", True,
                                              (150, 142, 174))
            self.screen.blit(_s3, _s3.get_rect(center=(_sw // 2, int(268 * _scale))))
        except Exception:
            pass

    def _draw_game_over(self):
        overlay = pygame.Surface((self.game.scaled_width, self.game.scaled_height), pygame.SRCALPHA)
        overlay.fill((*VOID_BLACK[:3], 220))
        self.screen.blit(overlay, (0, 0))
        # === v2.9.33：伪神处决的特殊结算画面 ===
        _falsegod_ui = bool(getattr(self.game, 'falsegod_executed', False))
        if _falsegod_ui:
            self._draw_falsegod_gameover()
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height

        # v2.4.0 阵营胜负：PvP 阵营胜利显示"阵营 X 胜利！"
        _vteam = getattr(self.game, 'victory_team', None)
        if _vteam is not None and getattr(self.game.config, 'pvp_enabled', False):
            _vc = (230, 90, 90) if _vteam == 1 else (90, 200, 250)
            title = self.game.font_title.render(f"{'AB'[_vteam % 2]} 阵营胜利！", True, _vc)
        else:
            # v2.5.6：结算标题可由玩法指定（争分夺秒：挑战完成 / 挑战失败！时间耗尽）
            _rt = getattr(self.game, 'result_title', None)
            if _rt:
                _rcol = GOLD if ("完成" in _rt or "胜利" in _rt) else RED
                title = self.game.font_title.render(_rt, True, _rcol)
            else:
                title = self.game.font_title.render("游戏结束", True, RED)
        title_rect = title.get_rect(center=(sw // 2, int(200 * scale)))
        # 伪神专用页已画「伪神处决」标题，不再叠加 result_title，防止重影。
        if not _falsegod_ui:
            self.screen.blit(title, title_rect)
        # v2.10.5：联机结算页明示"会自动回房间"，否则玩家以为又要退房重建
        if getattr(self.game, "net_role", None) in ("host", "client"):
            try:
                _left = max(0, int(round(getattr(self.game, "net_result_timer", 0) or 0)))
                _hint = self.game.font_small.render(
                    "联机对局 · %d 秒后自动返回房间" % _left, True, (170, 205, 230))
                self.screen.blit(_hint, _hint.get_rect(center=(sw // 2, int(250 * scale))))
            except Exception:
                pass

        summary = self.game.records.get_summary()
        # v2.22.13：结算统计改为「逻辑坐标自上而下流式排版」，按钮位置按实际行数
        # 动态下移。旧版争分夺秒最多画 5 行排行榜，而按钮固定在 y≈502，排行榜文字
        # 会压在「死亡详情 / 观看回放 / 返回菜单」上（截图中的重叠问题）。
        _is_falsegod = bool(getattr(self.game, 'falsegod_executed', False))
        _is_net = getattr(self.game, "net_role", None) in ("host", "client")
        ly = 300 if _is_falsegod else (292 if _is_net else 272)  # 逻辑 y（1280x720）
        _gap = 40

        def _center_line(text, font, color, ylog):
            _s = font.render(text, True, color)
            self.screen.blit(_s, _s.get_rect(center=(sw // 2, int(ylog * scale))))

        _center_line(f"最终得分: {self.game.player.score}", self.game.font_large, WHITE, ly)
        ly += _gap

        _center_line(f"历史最高: {summary['best_score']}  总击杀: {summary['total_kills']}", self.game.font, GOLD, ly)
        ly += _gap

        _center_line(f"总游戏时长: {summary['play_time']}", self.game.font, GRAY, ly)
        ly += _gap

        _center_line(f"存活时间: {int(self.game.horde_manager.total_time)}s", self.game.font_large, WHITE, ly)
        ly += _gap

        # v2.2.0 争分夺秒：排行榜展示（历次最高分+剩余倒计时+击杀）
        if self.game.config.game_mode.name == "TIMED":
            lb = self.game.records.get_race_leaderboard()
            race_best = self.game.records.data.get("race_best_score", 0)
            _center_line(f"争分夺秒最高分: {race_best}   参与次数: {self.game.records.data.get('race_total_runs', 0)}",
                         self.game.font, GOLD, ly)
            ly += _gap
            # 只展示前 3 名并收紧行距，避免顶到按钮；完整记录可在本地排行榜查看
            for i, e in enumerate(lb[:3]):
                _t = e.get("time_left", 0)
                _line = f"#{i+1} 得分{e.get('score',0)}  剩余{_t}s  击杀{e.get('kills',0)}"
                _col = GRAY if not e.get("victory") else (120, 230, 120)
                _center_line(_line, self.game.font_small, _col, ly)
                ly += 26
            if len(lb) > 3:
                _center_line(f"…另有 {len(lb) - 3} 条记录（本地排行榜可查看）",
                             self.game.font_small, (150, 150, 162), ly)
                ly += 24

        # 成就统计
        unlocked = len(self.game.records.get_unlocked_achievements())
        total_ach = len(self.game.records.get_achievements())
        _center_line(f"成就: {unlocked}/{total_ach}", self.game.font, CYAN, ly)
        ly += 34

        # 按钮：至少保持原版位置（死亡/回放 y=502、返回 y=570），内容更长时整体下移，
        # 并保证返回按钮底边不超出 720 逻辑高度。
        _btn1_y = max(500, ly + 12)
        _btn2_y = _btn1_y + 64
        if _btn2_y + 46 > 706:
            _btn2_y = 706 - 46
            _btn1_y = _btn2_y - 64

        # v2.8.0：死亡详情 / 观看回放 按钮
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        _db = self.game.gameover_death_btn
        _rb = self.game.gameover_replay_btn
        _db.visible = True
        _rb.visible = True
        # v2.22.13：按钮跟随流式内容下移（触摸热区同步）
        _db.base_y = int(_btn1_y)
        _rb.base_y = int(_btn1_y)
        if _db.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            # v2.8.2：进入独立页面（不再用反人类的结算页浮层）
            # v2.9.10 修复：这里原先有一条函数内的局部导入语句，会让
            # GameState 在整个函数里被编译成**局部变量**；玩家点
            # "返回菜单"时没走这个分支，下方的 MENU 赋值就抛
            # UnboundLocalError。模块顶部的通配导入已够用，直接删掉即可。
            self.game.show_death_detail = True
            self.game.death_detail_scroll = 0
            self.game.state = GameState.DEATH_DETAIL
        # 回放：优先播放本局刚存的死亡回放，否则播放最近一份
        if _rb.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            _path = getattr(self.game, 'replay_last_saved', None)
            if not _path or not os.path.exists(_path):
                _lst = self.game.list_replays()
                _path = _lst[0]["path"] if _lst else None
            if _path:
                self.game.enter_replay(_path)
        _db.draw(self.screen, self.game.font_large, scale)
        _rb.draw(self.screen, self.game.font_large, scale)

        # 返回按钮
        btn = self.game.gameover_back_btn
        btn.visible = True
        btn.base_y = int(_btn2_y)
        if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            # v2.10.5：联机局的"返回"应该回房间，不是踢回主菜单（退房）
            if getattr(self.game, "net_role", None) in ("host", "client"):
                self.game.net_return_to_lobby()
            else:
                self.game.logger.info("游戏结束返回菜单")
                self.game.state = GameState.MENU
        btn.draw(self.screen, self.game.font_large, scale)

        # v2.8.2：死亡详情改为独立页面，此处不再绘制浮层

    def _draw_victory(self):
        """故事模式通关界面"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width

        title = self.game.font_title.render("通关！", True, GOLD)
        title_rect = title.get_rect(center=(sw // 2, int(180 * scale)))
        self.screen.blit(title, title_rect)

        subtitle = self.game.font.render("你成功阻止了核灾难，拯救了世界", True, WHITE)
        subtitle_rect = subtitle.get_rect(center=(sw // 2, int(240 * scale)))
        self.screen.blit(subtitle, subtitle_rect)

        # 统计信息（v2.5.6：空值保护 + 剧情收集总数修正为真实总数）
        if self.game.session:
            try:
                _frag_total = 100
                try:
                    from config import STORY_FRAGMENTS as _SF
                    _frag_total = sum(len(v) for v in _SF.values())
                except Exception:
                    pass
                _frag = len(getattr(self.game, "story_collected_fragments", []) or [])
            except Exception:
                _frag, _frag_total = 0, 100
            stats = [
                f"存活时间: {int(self.game.session.total_time // 60)}分{int(self.game.session.total_time % 60)}秒",
                f"击杀数: {self.game.session.total_kills}",
                f"达到等级: {self.game.session.max_level}",
                f"收集剧情: {_frag} / {_frag_total}",
            ]
            for i, stat in enumerate(stats):
                stat_text = self.game.font.render(stat, True, LIGHT_GRAY)
                stat_rect = stat_text.get_rect(center=(sw // 2, int((300 + i * 35) * scale)))
                self.screen.blit(stat_text, stat_rect)

        # 返回菜单按钮
        btn = self.game.menu_buttons[0]
        # 转换为逻辑坐标（Button 内部会再乘 scale），避免双重缩放
        btn.base_x = int((sw // 2 - 100) / scale)
        btn.base_y = 480
        btn.text = "返回主菜单"
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            if getattr(self.game, "net_role", None) in ("host", "client"):
                self.game.net_return_to_lobby()
            else:
                self.game.state = GameState.MENU
        btn.draw(self.screen, self.game.font_large, scale)

    def _draw_ending(self):
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale

        # v2.5.6：结局文本重写——把王某（夜枭计划签字人/同为实验受害者）纳入抉择，
        # 并交代龙某、向某、王某三人的去向（剧情补完）
        endings = {
            "broadcast_truth": {
                "title": "开放结局 - 所有人都听见了半句话",
                "text": [
                    "你把赫尔维亚的疫苗订单、白垩计划的释放记录、归民的《九席宣言》打包播向所有联盟。",
                    "信号在第三秒被切断。岚川说你叛国，赫尔维亚说你伪造，环陆同盟把整座城市划为“永久观察区”。",
                    "但地下电台开始重复一句话：“第九席，同意。”",
                    "三个月后，停火线两侧都出现了同样的涂鸦：一只睁开的眼睛。",
                    "没有人知道零号井里发生了什么。也没有人再敢说，那只是一场病毒。"
                ],
                "color": CYAN
            },
            "hive_pact": {
                "title": "开放结局 - 归民自治区",
                "text": [
                    "你把闸门打开，交出疫苗样本，换取归民停止推进。",
                    "归民在废墟上建立第一个“自治区”，用人类的法律、死者的记忆和一种没人听懂的语言治理。",
                    "岚川宣布你阵亡，赫尔维亚宣布你被绑架。三年后，边境多了一座不向任何国家纳税的城市。",
                    "城门口写着：未归者，亦可入。",
                    "只是没人知道，签字那晚，你在协议末尾多加了一行什么。"
                ],
                "color": GREEN
            },
            "purge_order": {
                "title": "开放结局 - 净化之后",
                "text": [
                    "你上传净化指令。九席同时沉默，尸潮像断线的木偶倒下。",
                    "但赫尔维亚的疫苗批次在同一分钟失效——他们自己的接种者开始“归巢”。",
                    "铁砧公约以此为借口越过边境。环陆同盟保持沉默。",
                    "你站在零号井的控制室里，听见广播里自己的声音：“为了党和人民。”",
                    "你已经不记得这句话是谁教你的。"
                ],
                "color": RED
            },
            "silence": {
                "title": "开放结局 - 静默档案",
                "text": [
                    "你销毁档案，关掉电台，从通风井爬回地面。",
                    "没有人知道零号设施里有什么。岚川、赫尔维亚、环陆同盟各自发布胜利公报。",
                    "半年后，一个孩子在废墟里捡到你的军牌，背面刻着一行不是你的字：第九席，保留席位。",
                    "远处，尸群正在排队过马路。",
                    "战争没有结束。它只是学会了低声说话。"
                ],
                "color": PURPLE
            },
            "perfect": {
                "title": "完美结局 - 三人重逢",
                "text": [
                    "你用自己（0号实验体）的血，扩增出了三份疫苗。",
                    "王某、龙某、向某——三个人都活了下来。",
                    "王某颤抖着交出实验数据：夜枭计划的全部资料，拿去赎罪吧。",
                    "龙某扶着向某，笑骂你：叫你别逞能。",
                    "你们四个人背着行囊走出校门，身后是燃烧的核电站。",
                    "这一次，谁都没有被留下。"
                ],
                "color": GREEN
            },
            "save_friends": {
                "title": "结局 - 两个朋友",
                "text": [
                    "你把疫苗分成两份，救回了龙某和向某。",
                    "王某没有说话，只是隔着舱门的玻璃看着你。",
                    "然后，他自己拔掉了培养舱的电源。",
                    "龙某哑着嗓子：他...也是被逼的。",
                    "你点了点头，但你没有回头。",
                    "三个人里，你救下了你的两个朋友。"
                ],
                "color": BLUE
            },
            "save_long": {
                "title": "结局 - 选择",
                "text": [
                    "你选择了拯救龙某。",
                    "向某在你眼前停下，笑容比哭还难看。",
                    "对不起...你低声说道。",
                    "龙某抱着向某的遗体，泪如雨下。",
                    "王某在舱里低声说：他们本来...可以不用这样的。",
                    "你们活下来了，但代价是什么?"
                ],
                "color": BLUE
            },
            "save_xiang": {
                "title": "结局 - 抉择",
                "text": [
                    "你选择了拯救向某。",
                    "龙某倒下了，他的嘴角似乎带着微笑。",
                    "做得好...朋友...",
                    "向某跪在地上，无法接受这个事实。",
                    "他...他本来可以...",
                    "生存，有时候意味着失去。"
                ],
                "color": ORANGE
            },
            "save_wang": {
                "title": "结局 - 理智",
                "text": [
                    "你把疫苗给了王某——夜枭计划的签字人，也是唯一握有全部数据的人。",
                    "龙某和向某没有挣扎，只是让你去吧。",
                    "王某咳着血说：我会把解药做出来...我欠他们的。",
                    "他真的做到了——三年后，疫苗量产，病毒被终结。",
                    "只是那两个名字，再也没有出现在任何新闻里。"
                ],
                "color": ORANGE
            },
            "tragic": {
                "title": "悲剧结局 - 孤独",
                "text": [
                    "你拥有疫苗，但你选择了不使用它。",
                    "龙某、向某、王某，三个人都倒下了。",
                    "为什么...他们的眼神中充满不解。",
                    "你把疫苗装进防水箱，决定带出学校。",
                    "也许有一天，它能救更多的人。",
                    "你活下来了，但你失去了所有。"
                ],
                "color": GRAY
            },
            "kill_both": {
                "title": "结局 - 终结",
                "text": [
                    "你没有找到疫苗。",
                    "你亲手结束了龙某和向某的痛苦。",
                    "谢谢你...这是他们最后的话。",
                    "学校的大火燃烧了三天三夜。",
                    "当救援队到达时，只找到了你一个人。",
                    "你活下来了，但你的心已经死了。"
                ],
                "color": RED
            },
            "let_go": {
                "title": "结局 - 放手",
                "text": [
                    "你没有找到疫苗，但你也没有杀死他们。",
                    "你放走了龙某和向某。",
                    "去找你们自己的答案吧...",
                    "他们消失在废墟中，不知去向。",
                    "也许有一天，你们会再次相遇。",
                    "也许，这就是最好的结局。"
                ],
                "color": PURPLE
            }
        }

        ending = endings.get(self.game.ending_type, endings["kill_both"])

        title = self.game.font_title.render(ending["title"], True, ending["color"])
        title_rect = title.get_rect(center=(self.game.scaled_width // 2, int(100 * scale)))
        self.screen.blit(title, title_rect)

        y = int(180 * scale)
        for line in ending["text"]:
            text_surf = self.game.font.render(line, True, WHITE)
            text_rect = text_surf.get_rect(center=(self.game.scaled_width // 2, y))
            self.screen.blit(text_surf, text_rect)
            y += int(35 * scale)

        # ==================== v2.5.6 结局结算统计（技术修复）====================
        # 旧版只显示"本局得分/成就"两行，且直接访问 records/player（多人或异常时可能崩）。
        # 现在输出完整一局统计，并对 records/session/player 做空值保护。
        _recs = getattr(self.game, "records", None)
        _sess = getattr(self.game, "session", None)
        try:
            _summary = _recs.get_summary() if _recs else {}
        except Exception:
            _summary = {}
        _best = _summary.get("best_score", 0)
        try:
            _scores = [getattr(p, "score", 0) for p in self.game._all_players() if p is not None]
        except Exception:
            _scores = []
        if not _scores:
            _scores = [getattr(getattr(self.game, "player", None), "score", 0)]
        _score = max(_scores) if _scores else 0
        _kills = 0
        _level = 0
        _time = 0.0
        if _sess is not None:
            try:
                _kills = sum((_sess.data.get("kills_by_type", {}) or {}).values())
            except Exception:
                _kills = 0
            try:
                _level = _sess.data.get("max_level", 0)
            except Exception:
                _level = 0
            try:
                _time = _sess.data.get("time_survived", 0) or 0
            except Exception:
                _time = 0
        if not _time:
            try:
                _time = getattr(getattr(self.game, "horde_manager", None), "total_time", 0) or 0
            except Exception:
                _time = 0
        try:
            _frag = len(getattr(self.game, "story_collected_fragments", []) or [])
        except Exception:
            _frag = 0
        _frag_total = 100
        try:
            from config import STORY_FRAGMENTS as _SF
            _frag_total = sum(len(v) for v in _SF.values())
        except Exception:
            pass
        _stats = [
            f"存活时间: {int(_time // 60)}分{int(_time % 60)}秒    击杀: {_kills}    等级: {_level}",
            f"收集剧情: {_frag}/{_frag_total}    本局得分: {_score}    历史最高: {_best}",
        ]
        y_end = y
        for _line in _stats:
            _st = self.game.font.render(_line, True, GOLD)
            _sr = _st.get_rect(center=(self.game.scaled_width // 2, int(y_end + 24 * scale)))
            self.screen.blit(_st, _sr)
            y_end += int(32 * scale)

        # 显示已解锁成就数
        try:
            unlocked = len(_recs.get_unlocked_achievements()) if _recs else 0
            total_ach = len(_recs.get_achievements()) if _recs else 0
        except Exception:
            unlocked = 0
            total_ach = 0
        ach_text = self.game.font.render(f"成就: {unlocked}/{total_ach}", True, CYAN)
        ach_rect = ach_text.get_rect(center=(self.game.scaled_width // 2, int(y_end + 22 * scale)))
        self.screen.blit(ach_text, ach_rect)

        # 使用预创建的按钮
        back_btn = self.game.gameover_back_btn
        back_btn.visible = True
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        if back_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            self.game.logger.info("结局返回菜单")
            self.game.state = GameState.MENU
        back_btn.draw(self.screen, self.game.font_large, scale)

    def _draw_records(self):
        """绘制记录查看界面"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width

        # 标题
        title = self.game.font_title.render("游戏记录", True, GOLD)
        title_rect = title.get_rect(center=(sw // 2, int(60 * scale)))
        self.screen.blit(title, title_rect)

        # 获取记录数据
        data = self.game.records.get_full_report()
        summary = self.game.records.get_summary()

        # 基础统计
        y = int(120 * scale)
        line_h = int(28 * scale)

        stats = [
            ("总游戏次数", f"{summary['games']}"),
            ("总游戏时长", f"{summary['play_time']}"),
            ("最高分数", f"{summary['best_score']}"),
            ("最高等级", f"{summary['best_level']}"),
            ("最长存活", f"{summary['best_time_survived']:.1f}s"),
            ("总击杀", f"{summary['total_kills']}"),
            ("总死亡", f"{summary['total_deaths']}"),
        ]

        for label, value in stats:
            label_surf = self.game.font.render(f"{label}:", True, GRAY)
            value_surf = self.game.font.render(value, True, WHITE)
            self.screen.blit(label_surf, (int(50 * scale), y))
            self.screen.blit(value_surf, (int(200 * scale), y))
            y += line_h

        # 成就
        y += int(10 * scale)
        ach_title = self.game.font.render("成就", True, GOLD)
        self.screen.blit(ach_title, (int(50 * scale), y))
        y += line_h

        achievements = self.game.records.get_achievements()
        for ach_key, ach_data in list(achievements.items())[:8]:
            color = GREEN if ach_data["unlocked"] else DARK_GRAY
            status = "v" if ach_data["unlocked"] else "(o)"
            ach_text = self.game.font.render(f"{status} {ach_data['desc']}", True, color)
            self.screen.blit(ach_text, (int(70 * scale), y))
            y += line_h

        # 最近历史
        y = int(120 * scale)
        hist_title = self.game.font.render("最近记录", True, GOLD)
        self.screen.blit(hist_title, (sw // 2 + int(50 * scale), y))
        y += line_h

        history = self.game.records.get_game_history(5)
        for entry in history:
            died_str = "死亡" if entry.get("died", True) else "通关"
            ending = entry.get("ending", "")
            if ending:
                died_str += f"({ending})"
            hist_str = f"{entry['score']}分 Lv.{entry['level']} {died_str}"
            hist_surf = self.game.font_small.render(hist_str, True, WHITE)
            self.screen.blit(hist_surf, (sw // 2 + int(50 * scale), y))
            y += line_h

        # 返回按钮
        back_btn = self.game.gameover_back_btn
        back_btn.visible = True
        back_btn.text = "返回菜单"
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        if back_btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            self.game.state = GameState.MENU
        back_btn.draw(self.screen, self.game.font_large, scale)

    def _draw_achievements(self):
        """绘制可滚动分组成就页面，兼容旧存档缺失字段；过滤未解锁隐藏成就"""
        self.screen.fill(VOID_BLACK)
        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        title = self.game.font_title.render("成就", True, GOLD)
        title_rect = title.get_rect(center=(sw//2, int(70*scale)))
        self.screen.blit(title, title_rect)

        grouped = self.game.records.get_grouped_achievements(show_hidden_unlocked_only=True)
        line_height = int(36 * scale)
        group_title_height = int(44 * scale)
        view_top = int(110 * scale)
        view_bottom = int(sh - 120 * scale)
        clip_rect = pygame.Rect(0, view_top, sw, view_bottom - view_top)

        # 鼠标拖动滚动（PC端点击拖拽）
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        if not hasattr(self.game, '_ach_drag_state'):
            self.game._ach_drag_state = {"dragging": False, "start_y": 0, "start_scroll": 0, "moved": False}
        ds = self.game._ach_drag_state
        if clip_rect.collidepoint(mouse_pos):
            if mouse_pressed[0]:
                if not ds["dragging"]:
                    ds["dragging"] = True
                    ds["start_y"] = mouse_pos[1]
                    ds["start_scroll"] = self.game.ach_scroll_offset
                    ds["moved"] = False
                else:
                    dy = mouse_pos[1] - ds["start_y"]
                    if abs(dy) > 3:
                        ds["moved"] = True
                    self.game.ach_scroll_offset = max(0, ds["start_scroll"] - dy)
            else:
                ds["dragging"] = False
        else:
            if not mouse_pressed[0]:
                ds["dragging"] = False

        old_clip = self.screen.get_clip()
        self.screen.set_clip(clip_rect)
        y = view_top - self.game.ach_scroll_offset

        # 动态遍历所有分组，使用自定义排序顺序
        custom_order = ["战斗", "生存", "技能武器", "结局挑战", "争分夺秒", "地狱", "多人", "隐藏", "其他"]
        all_groups = list(grouped.keys())
        # 按自定义顺序排序，未在列表中的分组排在最后
        group_order = sorted(all_groups, key=lambda g: custom_order.index(g) if g in custom_order else len(custom_order))
        for gname in group_order:
            item_list = grouped.get(gname, [])
            if not item_list:
                continue
            title_surf = self.game.font_large.render(f"【{gname}】", True, AMBER)
            self.screen.blit(title_surf, (int(30*scale), y))
            y += group_title_height
            for ach_key, ach_data in item_list:
                unlocked = ach_data.get("unlocked", False)
                if unlocked:
                    col = GOLD
                    prefix = "v "
                else:
                    col = DARK_GRAY
                    prefix = "(o) "
                desc = ach_data.get("desc","???")
                text_str = prefix + desc
                surf = self.game.font.render(text_str, True, col)
                self.screen.blit(surf, (int(40*scale), y))
                # ===== v2.5.2 成就详细文本（仿剧情资料库：小字说明，换行，不挤进度条）=====
                detail = ach_data.get("detail") or ""
                detail_start = y + int(18 * scale)
                if detail:
                    _dv = int(13 * scale)
                    _dc = (200, 200, 210) if unlocked else (120, 120, 130)
                    _x0 = int(48 * scale)
                    _maxw = int(560 * scale)
                    for _li, _ln in enumerate(detail.split("\n")):
                        _seg = _ln
                        while self.game.font_small.size(_seg)[0] > _maxw and len(_seg) > 1:
                            _cut = 0
                            _acc = ""
                            for _ch in _seg:
                                if self.game.font_small.size(_acc + _ch)[0] > _maxw:
                                    break
                                _acc += _ch
                                _cut += 1
                            if _cut <= 0:
                                _cut = max(1, len(_seg) - 1)
                            _part = _seg[:_cut]
                            _ds = self.game.font_small.render(_part, True, _dc)
                            self.screen.blit(_ds, (_x0, detail_start + _li * _dv))
                            _li += 1
                            _seg = _seg[_cut:]
                        if _seg:
                            _ds = self.game.font_small.render(_seg, True, _dc)
                            self.screen.blit(_ds, (_x0, detail_start + _li * _dv))
                    y += int(14 * scale) + (_li + 1) * _dv - int(18 * scale)
                # ===== 成就进度条 =====
                progress = self.game.records.get_achievement_progress(ach_key)
                if progress:
                    cur, tgt = progress
                    ratio = min(1.0, cur / tgt) if tgt > 0 else 1.0
                    bar_w = int(180 * scale)
                    bar_h = max(4, int(10 * scale))
                    bar_x = int(420 * scale)
                    bar_y = y + int(4 * scale)
                    # 背景
                    pygame.draw.rect(self.screen, DARK_GRAY,
                        (bar_x, bar_y, bar_w, bar_h), border_radius=3)
                    # 进度
                    prog_color = GREEN if unlocked else AMBER
                    pygame.draw.rect(self.screen, prog_color,
                        (bar_x, bar_y, int(bar_w * ratio), bar_h), border_radius=3)
                    pygame.draw.rect(self.screen, GRAY,
                        (bar_x, bar_y, bar_w, bar_h), max(1, int(scale)), border_radius=3)
                    # 进度文字
                    def fmt_num(n):
                        if n >= 10000:
                            return f"{n/10000:.1f}万"
                        return str(int(n))
                    prog_text = f"{fmt_num(cur)}/{fmt_num(tgt)}"
                    prog_surf = self.game.font_small.render(prog_text, True,
                        GOLD if unlocked else LIGHT_GRAY)
                    self.screen.blit(prog_surf, (bar_x + bar_w + int(8*scale), bar_y - int(2*scale)))
                elif unlocked and ach_data.get("date"):
                    date_surf = self.game.font_small.render(ach_data["date"], True, LIGHT_GRAY)
                    self.screen.blit(date_surf, (int(420*scale), y+4))
                y += line_height

        self.screen.set_clip(old_clip)

        # 限制滚动范围
        total_content_height = max(1, y - (view_top - self.game.ach_scroll_offset))
        view_height = view_bottom - view_top
        max_scroll = max(0, total_content_height - view_height)
        self.game.ach_scroll_offset = min(self.game.ach_scroll_offset, max_scroll)

        #简易滚动条
        if total_content_height > view_height:
            scroll_ratio = self.game.ach_scroll_offset / (total_content_height - view_height)
            bar_h = max(30, int(view_height * view_height / total_content_height))
            bar_y = view_top + scroll_ratio * (view_height - bar_h)
            bar_rect = pygame.Rect(sw - int(14*scale), bar_y, int(8*scale), bar_h)
            pygame.draw.rect(self.screen, GRAY, bar_rect, border_radius=4)

        #返回按钮
        btn = self.game.ach_back_btn
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        if btn.update(mouse_pos, mouse_pressed, self.game.touch_events, scale):
            self.game.logger.info("成就页返回菜单")
            self.game.state = GameState.MENU
            self.game.ach_scroll_offset = 0
        btn.draw(self.screen, self.game.font_large, scale)

    # ==================================================================
    # v2.22.13 全球排行榜（单人争分夺秒）
    # ==================================================================
    def _gr_ensure(self):
        g = self.game
        defaults = {
            "gr_diff": "全部", "gr_mode": "TIMED", "gr_scroll": 0, "gr_detail_scroll": 0,
            "gr_selected": None, "gr_rows": None, "gr_loading": False,
            "gr_error": None, "gr_loaded_diff": None, "gr_row_rects": [],
            "gr_list_drag": None, "gr_detail_drag": None,
            # v2.22.13：按“模式|难度”缓存榜单，打开页面直接用缓存，只有点刷新才联网；
            # gr_req_id 用于丢弃快速切换时过期线程的结果，避免串数据。
            "gr_cache": {}, "gr_req_id": 0, "gr_btns": {},
        }
        for k, v in defaults.items():
            if not hasattr(g, k):
                setattr(g, k, v)

    def _gr_button(self, g, key, x, y, w, h, text, color, font_size=19):
        """获取/创建跨帧持久的榜单按钮。

        榜单按钮若每帧 new，Button 内部的 touch_pressed/was_pressed 状态无法跨帧保持，
        手机上“按下→抬手”分属两帧，会导致点击（尤其返回）永远不触发。
        这里按 key 复用实例，每帧只同步几何与配色。
        """
        from ui import Button
        btns = getattr(g, "gr_btns", None)
        if not isinstance(btns, dict):
            btns = {}
            g.gr_btns = btns
        b = btns.get(key)
        if b is None:
            b = Button(x, y, w, h, text, color=color, font_size=font_size)
            btns[key] = b
        b.base_x, b.base_y, b.base_w, b.base_h = x, y, w, h
        b.color = color
        try:
            b.hover_color = tuple(min(255, int(c) + 26) for c in color[:3])
        except Exception:
            pass
        return b

    def _gr_wrap(self, text, font, max_w):
        lines, cur = [], ""
        for ch in str(text):
            if ch == "\n":
                lines.append(cur); cur = ""; continue
            if cur and font.size(cur + ch)[0] > max_w:
                lines.append(cur); cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
        return lines or [""]

    def _gr_is_touch(self):
        g = self.game
        try:
            from config import ControlMode
            if getattr(g.config, "control_mode", None) == ControlMode.TOUCH:
                return True
        except Exception:
            pass
        # 安卓/Pydroid 即使 control_mode 仍是默认 KEYBOARD，也按触摸处理
        if getattr(g, "is_android", False):
            return True
        return False

    def _gr_gesture(self, g, clip, scroll, state_key, is_touch=None):
        """统一处理鼠标(PC)/触摸(安卓)拖动滚动；返回 (新scroll, 轻点坐标或None)。

        输入层已把 FINGER 与合成 MOUSE 统一归一化进 g.touch_events，因此优先用它；
        仅在本帧没有任何事件（PC 按住鼠标但无新事件）时回退到 pygame.mouse 状态，
        避免安卓默认 KEYBOARD 模式下列表滑不动、点不开。
        """
        st = getattr(g, state_key, None)
        if not isinstance(st, dict):
            st = {"down": False, "touch": False, "sy": 0, "ss": 0, "moved": False, "id": None}
            setattr(g, state_key, st)
        tap = None
        evs = getattr(g, "touch_events", []) or []
        used = False
        for ev in evs:
            t, p = ev.get("type"), ev.get("pos")
            if p is None:
                continue
            if t == "down" and clip.collidepoint(p):
                st.update(down=True, touch=True, sy=p[1], ss=scroll,
                          moved=False, id=ev.get("id"))
                used = True
            elif t == "move" and st.get("down"):
                dy = p[1] - st["sy"]
                if abs(dy) > 8:
                    st["moved"] = True
                scroll = max(0, st["ss"] - dy)
                used = True
            elif t == "up" and st.get("down"):
                if not st.get("moved") and clip.collidepoint(p):
                    tap = p
                st["down"] = False
                used = True
        if not used:
            mp = pygame.mouse.get_pressed()
            mpos = pygame.mouse.get_pos()
            if mp[0] and not st.get("down") and clip.collidepoint(mpos):
                st.update(down=True, touch=False, sy=mpos[1], ss=scroll,
                          moved=False, id=-1)
            elif mp[0] and st.get("down") and not st.get("touch"):
                dy = mpos[1] - st["sy"]
                if abs(dy) > 8:
                    st["moved"] = True
                scroll = max(0, st["ss"] - dy)
            elif (not mp[0]) and st.get("down") and not st.get("touch"):
                if not st.get("moved") and clip.collidepoint(mpos):
                    tap = mpos
                st["down"] = False
        return scroll, tap

    def _gr_row_view(self, row):
        import rank_score as rs
        det = row.get("detail") or {}
        f = det.get("factors") or {}
        map_name = det.get("map_name") or "未知地图"
        char = det.get("character") or "幸存者"
        ws = det.get("weapons") or []
        wtext = "/".join(str(w.get("name", "")) for w in ws[:3]) or "—"
        dur = rs.format_duration(det.get("duration") or row.get("duration") or 0)
        victory = det.get("victory")
        state_txt = "已完成" if victory else "挑战结束"
        line1 = f"{row.get('player','幸存者')}"
        line2 = (f"原始 {row.get('score',0)}　击杀 {row.get('kills',0)}　"
                 f"{row.get('difficulty','普通')} · {map_name}")
        line3 = f"{char}｜{wtext}｜{dur}｜{state_txt}"
        return line1, line2, line3, f.get("rank_score", row.get("rank_score", 0))

    def _gr_detail_lines(self, row):
        import rank_score as rs
        det = row.get("detail") or {}
        f = det.get("factors") or {}
        L = []
        L.append(("n", f"原始得分 {row.get('score',0)}　总击杀 {row.get('kills',0)}　"
                       f"时长 {rs.format_duration(det.get('duration') or row.get('duration') or 0)}"))
        L.append(("n", f"难度 {f.get('difficulty', row.get('difficulty','普通'))}　"
                       f"地图 {det.get('map_name','未知')}　角色 {det.get('character','-')}　"
                       f"{'主动完成' if det.get('victory') else '倒计时结束'}"))
        if f:
            L.append(("g", "总分系数（总分=得分×难度×地图×时间×击杀效率×角色武器×完成）："))
            L.append(("n", f"难度×{f.get('difficulty_mult')}　地图×{f.get('map_mult')}　"
                           f"时间×{f.get('time_mult')}（{f.get('time_basis','')}）　"
                           f"击杀效率×{f.get('kill_mult')}"))
            L.append(("n", f"角色+{f.get('character_bonus')}　武器+{f.get('weapon_bonus')}"
                           f"（稀有武器 {f.get('premium_weapons',0)} 把 / 武器总等级 "
                           f"{f.get('weapon_level_sum',0)}）　完成×{f.get('victory_mult')}"))
        kills = det.get("kills") or []
        if kills:
            L.append(("g", "击杀构成（Boss / 士兵 / 精英 / 普通僵尸）："))
            groups = [("Boss", lambda k: k.get("category") == "boss"),
                      ("公约士兵", lambda k: k.get("category") == "soldier"),
                      ("精英", lambda k: k.get("category") == "elite"),
                      ("普通僵尸", lambda k: k.get("category") == "zombie")]
            for gname, pred in groups:
                items = [k for k in kills if pred(k)]
                if not items:
                    continue
                L.append(("h", f"【{gname}】"))
                L.append(("n", "　".join(f"{k.get('name')}×{k.get('count')}" for k in items)))
        ws = det.get("weapons") or []
        if ws:
            L.append(("g", "持有武器："))
            L.append(("n", "　".join(f"{w.get('name')} Lv.{w.get('level')}" for w in ws)))
        sk = det.get("skills") or []
        if sk:
            L.append(("g", "持有技能："))
            L.append(("n", "　".join(f"{s.get('name')} Lv.{s.get('level')}" for s in sk)))
        st = det.get("stats") or {}
        if st:
            L.append(("g", "战斗统计："))
            L.append(("n", f"伤害输出 {st.get('damage_dealt',0)}　承受 {st.get('damage_taken',0)}　"
                           f"射击 {st.get('shots_fired',0)}　暴击 {st.get('critical_hits',0)}"))
            L.append(("n", f"闪避 {st.get('dodges',0)}　技能释放 {st.get('skills_used',0)}　"
                           f"武器收集 {st.get('weapons_collected',0)}　宝箱 {st.get('chests_opened',0)}　"
                           f"坚守尸潮 {st.get('hordes_survived',0)}"))
        if not det:
            L.append(("n", "该成绩来自旧版本上传，暂无详细战绩明细。"))
        return L

    def _gr_row_card(self, row, i, w, h, s):
        """把一行榜单渲染成静态 Surface 并缓存，避免每帧重复 font.render（手机卡顿主因）。"""
        g = self.game
        rows_id = id(g.gr_rows)
        cache = getattr(g, "_gr_card_cache", None)
        if not isinstance(cache, dict) or getattr(g, "_gr_card_rows_id", None) != rows_id:
            cache = {}
            g._gr_card_cache = cache
            g._gr_card_rows_id = rows_id
        key = (id(row), i, int(w), int(h), round(s, 3))
        surf = cache.get(key)
        if surf is not None:
            return surf
        surf = pygame.Surface((max(1, int(w)), max(1, int(h))))
        bg = (34, 38, 52) if i % 2 == 0 else (28, 31, 44)
        pygame.draw.rect(surf, bg, surf.get_rect(), border_radius=8)
        border_col = GOLD if i < 3 else (70, 76, 96)
        pygame.draw.rect(surf, border_col, surf.get_rect(),
                         max(1, int(2 * s)), border_radius=8)
        rank_col = [GOLD, LIGHT_GRAY, ORANGE][i] if i < 3 else GRAY
        surf.blit(g.font_large.render(f"#{i + 1}", True, rank_col),
                  (int(14 * s), int(27 * s)))
        l1, l2, l3, rscore = self._gr_row_view(row)
        surf.blit(g.font.render(l1, True, WHITE), (int(80 * s), int(8 * s)))
        surf.blit(g.font_small.render(l2, True, LIGHT_GRAY), (int(80 * s), int(37 * s)))
        surf.blit(g.font_small.render(l3, True, (170, 180, 200)),
                  (int(80 * s), int(59 * s)))
        rs_surf = g.font_large.render(f"{rscore:,}", True, GOLD)
        surf.blit(rs_surf, (surf.get_width() - rs_surf.get_width() - int(16 * s),
                            int(27 * s)))
        cache[key] = surf
        return surf

    def _draw_global_rank(self):
        from ui import Button
        import rank_score as rs
        self._gr_ensure()
        g = self.game
        s = g.scale
        sw, sh = g.scaled_width, g.scaled_height
        self.screen.fill(VOID_BLACK)

        is_endless = (getattr(g, "gr_mode", "TIMED") == "ENDLESS")
        mode_title = "无尽模式（仅单人）" if is_endless else "争分夺秒（单人）"
        title = g.font_title.render(f"全球排行榜 · {mode_title}", True, GOLD)
        self.screen.blit(title, title.get_rect(center=(sw // 2, int(32 * s))))
        sub = g.font_small.render(
            "按综合总分排序：得分×难度×地图×时间×击杀效率×角色武器×完成；无尽榜仅统计单人模式；点击条目看完整战绩",
            True, LIGHT_GRAY)
        self.screen.blit(sub, sub.get_rect(center=(sw // 2, int(66 * s))))

        mp = pygame.mouse.get_pos()
        mb = pygame.mouse.get_pressed()

        # 底部返回按钮（持久实例，详情页也复用；必须跨帧保留触摸状态）
        back = self._gr_button(g, "gr_back", 540, 660, 200, 42,
                               "返回菜单", DARK_RED, 21)

        # 详情覆盖层：只处理“关闭/返回”，不响应背后的筛选，避免穿透
        if g.gr_selected is not None:
            if back.update(mp, mb, g.touch_events, s):
                g.gr_selected = None
                g.state = GameState.MENU
            self._gr_draw_detail(g.gr_selected, s, sw, sh, back)
            return

        # 模式切换：争分夺秒 / 无尽模式（仅单人；各自独立缓存，切换不重复联网）
        modes = [("TIMED", "争分夺秒"), ("ENDLESS", "无尽·单人")]
        mx = 40
        for mkey, mlabel in modes:
            active = (getattr(g, "gr_mode", "TIMED") == mkey)
            col = GOLD if active else (60, 90, 140)
            b = self._gr_button(g, "gr_mode_" + mkey, mx, 78, 150, 30,
                                mlabel, col, 19)
            if b.update(mp, mb, g.touch_events, s):
                if getattr(g, "gr_mode", "TIMED") != mkey:
                    g.gr_mode = mkey
                    g.gr_scroll = 0
                    g.gr_detail_scroll = 0
                    g.gr_selected = None
                    g.gr_start_load(mode=mkey, force=False)
            b.draw(self.screen, g.font, s)
            mx += 160

        # 难度筛选 + 刷新（刷新才强制重新下载；打开/切页优先用缓存）
        diffs = ["全部", "普通", "困难", "地狱"]
        tx = 40
        for d in diffs:
            col = GOLD if g.gr_diff == d else (60, 90, 140)
            b = self._gr_button(g, "gr_diff_" + d, tx, 114, 88, 30,
                                d, col, 19)
            if b.update(mp, mb, g.touch_events, s):
                if g.gr_diff != d:
                    g.gr_diff = d
                    g.gr_scroll = 0
                    g.gr_start_load(diff=d, force=False)
            b.draw(self.screen, g.font, s)
            tx += 98
        refresh = self._gr_button(g, "gr_refresh", sw // s - 190, 114, 150, 30,
                                  "刷新榜单", GREEN, 19)
        if refresh.update(mp, mb, g.touch_events, s):
            g.gr_start_load(force=True)
        refresh.draw(self.screen, g.font, s)

        if back.update(mp, mb, g.touch_events, s):
            g.gr_selected = None
            g.state = GameState.MENU

        # 列表视口（底部给返回按钮留位）
        view = pygame.Rect(int(36 * s), int(152 * s), int((1280 - 72) * s), int(498 * s))
        g.gr_row_rects = []
        is_touch = self._gr_is_touch()
        g.gr_scroll, tap = self._gr_gesture(g, view, g.gr_scroll, "gr_list_drag", is_touch)

        if g.gr_loading:
            msg = g.font_large.render("正在加载全球榜单…", True, LIGHT_GRAY)
            self.screen.blit(msg, msg.get_rect(center=(sw // 2, int(380 * s))))
        elif g.gr_error:
            msg = g.font.render(g.gr_error, True, RED)
            self.screen.blit(msg, msg.get_rect(center=(sw // 2, int(360 * s))))
        elif not g.gr_rows:
            _tip = "还没有成绩，去单人无尽模式打一局吧（分屏/多人不计入）！" if is_endless else "还没有成绩，去单人争分夺秒打一局吧！"
            msg = g.font.render(_tip, True, LIGHT_GRAY)
            self.screen.blit(msg, msg.get_rect(center=(sw // 2, int(360 * s))))
        else:
            rows = g.gr_rows
            row_h, gap = int(80 * s), int(8 * s)
            content_h = len(rows) * (row_h + gap)
            max_scroll = max(0, content_h - view.height)
            g.gr_scroll = min(g.gr_scroll, max_scroll)
            old_clip = self.screen.get_clip()
            self.screen.set_clip(view)
            y = view.y - g.gr_scroll
            for i, row in enumerate(rows):
                rect = pygame.Rect(view.x, y, view.width, row_h)
                if rect.bottom < view.y or rect.top > view.bottom:
                    y += row_h + gap
                    continue
                # 静态卡片缓存：滚动时仅 blit，不再逐帧排版/渲染文字
                card = self._gr_row_card(row, i, view.width, row_h, s)
                self.screen.blit(card, (rect.x, rect.y))
                g.gr_row_rects.append((rect, i))
                y += row_h + gap
            self.screen.set_clip(old_clip)
            # 滚动条
            if content_h > view.height:
                bar_h = max(30, int(view.height * view.height / content_h))
                ratio = g.gr_scroll / max(1, max_scroll)
                bar_y = view.y + ratio * (view.height - bar_h)
                pygame.draw.rect(self.screen, GRAY,
                                 (view.right - int(8 * s), bar_y, int(5 * s), bar_h),
                                 border_radius=3)
            # 轻点行 → 详情
            if tap is not None:
                for rect, idx in g.gr_row_rects:
                    if rect.collidepoint(tap):
                        g.gr_selected = g.gr_rows[idx]
                        g.gr_detail_scroll = 0
                        break

        back.draw(self.screen, g.font, s)

    def _gr_draw_detail(self, row, s, sw, sh, back_btn):
        from ui import Button
        g = self.game
        panel = pygame.Rect(int(40 * s), int(92 * s), int(1200 * s), int(556 * s))
        # 半透明遮罩按分辨率缓存，避免每帧新建全屏 Surface
        overlay = getattr(g, "_gr_overlay", None)
        if overlay is None or overlay.get_size() != (sw, sh):
            overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 222))
            g._gr_overlay = overlay
        self.screen.blit(overlay, (0, 0))
        pygame.draw.rect(self.screen, (26, 29, 42), panel, border_radius=12)
        pygame.draw.rect(self.screen, GOLD, panel, max(2, int(2 * s)), border_radius=12)

        title = g.font_large.render(
            f"战绩详情 · {row.get('player','幸存者')}　总分 {row.get('rank_score', row.get('score',0)):,}",
            True, GOLD)
        self.screen.blit(title, (panel.x + int(20 * s), panel.y + int(14 * s)))
        close = self._gr_button(g, "gr_close", 1140, 104, 72, 34,
                                 "关闭", DARK_RED, 19)
        if close.update(pygame.mouse.get_pos(), pygame.mouse.get_pressed(), g.touch_events, s):
            g.gr_selected = None
        close.draw(self.screen, g.font, s)

        content = pygame.Rect(panel.x + int(20 * s), panel.y + int(60 * s),
                              panel.width - int(40 * s), panel.height - int(78 * s))
        is_touch = self._gr_is_touch()
        g.gr_detail_scroll, _ = self._gr_gesture(
            g, content, g.gr_detail_scroll, "gr_detail_drag", is_touch)

        # 排版并渲染成静态 Surface 列表，按“记录+宽度+缩放”缓存，
        # 滚动时只 blit 可见区域，避免每帧对几十行逐字 font.size + font.render。
        ckey = (id(row), int(content.width), round(s, 3))
        cache = getattr(g, "_gr_detail_cache", None)
        if not isinstance(cache, dict) or cache.get("key") != ckey:
            laid = []
            y_cursor = 0
            for kind, text in self._gr_detail_lines(row):
                font = g.font if kind in ("h", "g") else g.font_small
                color = {"h": GOLD, "g": AMBER, "n": LIGHT_GRAY}[kind]
                lh = font.get_height() + (6 if kind in ("h", "g") else 3)
                for ln in self._gr_wrap(text, font, content.width - int(8 * s)):
                    laid.append((font.render(ln, True, color), y_cursor))
                    y_cursor += lh
            cache = {"key": ckey, "items": laid, "h": y_cursor}
            g._gr_detail_cache = cache
        items = cache["items"]
        content_h = cache["h"]
        max_scroll = max(0, content_h - content.height)
        g.gr_detail_scroll = min(g.gr_detail_scroll, max_scroll)

        old_clip = self.screen.get_clip()
        self.screen.set_clip(content)
        for surf, yy in items:
            self.screen.blit(surf, (content.x + int(4 * s),
                                    content.y + yy - g.gr_detail_scroll))
        self.screen.set_clip(old_clip)
        if content_h > content.height:
            bar_h = max(30, int(content.height * content.height / content_h))
            ratio = g.gr_detail_scroll / max(1, max_scroll)
            bar_y = content.y + ratio * (content.height - bar_h)
            pygame.draw.rect(self.screen, GRAY,
                             (content.right - int(8 * s), bar_y, int(5 * s), bar_h),
                             border_radius=3)
        # 底部返回菜单（覆盖在遮罩之上，保证可见可点）
        back_btn.draw(self.screen, g.font, s)

    def _draw_skill_tree(self):
        """绘制技能树界面"""
        if hasattr(self.game, 'skill_tree_renderer') and self.game.skill_tree_renderer:
            # 处理鼠标和触控输入（拖动视图）
            mouse_pos = pygame.mouse.get_pos()
            mouse_pressed = pygame.mouse.get_pressed()
            self.game.skill_tree_renderer.handle_input(
                mouse_pos, mouse_pressed, self.game.touch_events, self.game.scale
            )
            player_skill_tree = self.game.player.skill_tree if self.game.player else None
            self.game.skill_tree_renderer.draw(
                self.screen, self.game.font, self.game.font_large, self.game.font_title,
                self.game.scale, player_skill_tree
            )

    # ==================================================================
    # v2.9.18 玩家 AI 配置页：分页卡片式，触控友好、不与任何按钮重叠
    # ==================================================================
    def _draw_bot_config(self):
        """每页 3 个 AI，每个 AI 一张卡片；字段按「两行网格」排布。

        注意坐标体系：Button 内部会把 base_x/base_y 再乘 scale，所以
        **按钮传逻辑坐标**；pygame 自绘（卡片/文字）用像素坐标 = 逻辑×scale。
        v2.9.17 版把 9 行 × 6 列按钮硬塞一屏、底部按钮与末行重合，
        且给按钮写了不存在的 .label 属性导致文字全空，本版全部重做。
        """
        g = self.game
        scale = g.scale
        from config import BASE_WIDTH, BASE_HEIGHT
        from ui import Button as _B
        from ai_pkg.player_bots import BotDifficulty, BotTactic

        def P(v):
            return int(v * scale)

        _mgr = g._bots() if hasattr(g, '_bots') else None
        if _mgr is None:
            return
        try:
            from config import WeaponType
            _wlist = [w for w in WeaponType
                      if not any(k in w.name for k in ('GRENADE', 'MOLOTOV', 'SMOKE'))]
        except Exception:
            _wlist = []
        try:
            from config import CHARACTERS
            _clist = list(CHARACTERS.keys())
        except Exception:
            _clist = []

        self.screen.fill((14, 16, 24))
        _t = g.font_large.render("玩家 AI", True, (235, 225, 195))
        self.screen.blit(_t, _t.get_rect(center=(P(BASE_WIDTH / 2), P(34))))
        _sub = g.font_small.render(
            "最多 9 名 · 人类 1 人走单机全屏，2 人走同屏分屏",
            True, (155, 172, 195))
        self.screen.blit(_sub, _sub.get_rect(center=(P(BASE_WIDTH / 2), P(70))))

        _btns = getattr(g, 'bot_cfg_btns', None)
        if _btns is None:
            _btns = {}
            g.bot_cfg_btns = _btns
        _touch = getattr(g, 'touch_events', []) or []
        _mp = pygame.mouse.get_pos()
        _mpr = pygame.mouse.get_pressed()
        _page = max(0, min(2, int(getattr(g, 'bot_cfg_page', 0) or 0)))
        g.bot_cfg_page = _page
        _slice = _mgr.profiles[_page * 3:_page * 3 + 3]

        def _btn(key, lx, ly, lw, lh, label, color):
            """lx/ly/lw/lh 为逻辑坐标（Button 内部乘 scale）"""
            if key not in _btns:
                _btns[key] = _B(lx, ly, lw, lh, "", color=color,
                                hover_color=tuple(min(255, c + 30) for c in color))
            b = _btns[key]
            b.text = label                      # 不是 .label
            b.color = color
            b.base_x, b.base_y = int(lx), int(ly)
            b.base_w, b.base_h = int(lw), int(lh)
            hit = b.update(_mp, _mpr, _touch, scale)
            b.draw(self.screen, g.font_small, scale)
            return hit

        # ---------- 翻页条 ----------
        if _btn('pg_prev', 450, 96, 80, 40, "上一页", (55, 70, 95)):
            g.bot_cfg_page = (_page - 1) % 3
        _pt = g.font_small.render("第 %d / 3 页" % (_page + 1), True, (215, 220, 235))
        self.screen.blit(_pt, _pt.get_rect(center=(P(BASE_WIDTH / 2), P(116))))
        if _btn('pg_next', 750, 96, 80, 40, "下一页", (55, 70, 95)):
            g.bot_cfg_page = (_page + 1) % 3

        # ---------- 卡片（逻辑坐标：x=50, w=1180, h=148, y0=150, gap=12）----------
        CX, CW, CH, Y0, GAP = 50, BASE_WIDTH - 100, 148, 150, 12
        for _i, _prof in enumerate(_slice):
            _cy = Y0 + _i * (CH + GAP)
            _enabled = bool(_prof.enabled)
            _bg = (28, 38, 52) if _enabled else (24, 26, 32)
            _border = (85, 150, 205) if _enabled else (58, 62, 72)
            pygame.draw.rect(self.screen, _bg,
                             (P(CX), P(_cy), P(CW), P(CH)), border_radius=12)
            pygame.draw.rect(self.screen, _border,
                             (P(CX), P(_cy), P(CW), P(CH)), 2, border_radius=12)

            _slot = _prof.slot
            _lab = g.font_large.render("P%d" % _slot, True,
                                       (225, 235, 250) if _enabled else (110, 118, 130))
            self.screen.blit(_lab, (P(CX + 20), P(_cy + 12)))
            if _btn('on_%d' % _slot, CX + 20, _cy + 58, 160, 52,
                    "已启用" if _enabled else "未启用",
                    (40, 110, 70) if _enabled else (58, 62, 74)):
                _prof.enabled = not _prof.enabled
            _st = g.font_small.render(
                ("敌方 AI·阵营 %s" % "ABCD"[min(3, int(_prof.team or 0))])
                if _prof.hostile else "友方 AI·阵营 A", True,
                (235, 130, 130) if _prof.hostile else (140, 215, 165))
            self.screen.blit(_st, (P(CX + 20), P(_cy + 118)))

            # 右侧字段两行
            FX, FW, FS = CX + 200, 190, 12
            _rows = [
                ('side', FX, _cy + 14, FW,
                 "阵营 %s·%s" % ("ABCD"[min(3, int(_prof.team or 0))],
                                 "敌" if _prof.hostile else "友"),
                 (110, 55, 60) if _prof.hostile else (40, 90, 65)),
                ('diff', FX + FW + FS, _cy + 14, FW, "难度：" + _prof.difficulty.value,
                 (95, 65, 125) if _prof.difficulty is BotDifficulty.NIGHTMARE else (48, 62, 88)),
                ('tactic', FX + 2 * (FW + FS), _cy + 14, FW,
                 "策略：" + _prof.tactic.value, (48, 62, 88)),
                ('weapon', FX, _cy + 74, 286,
                 "武器：" + str(getattr(_prof.weapon, 'name', '跟随') if _prof.weapon else '跟随'),
                 (48, 62, 88)),
                ('char', FX + 298, _cy + 74, 286,
                 "角色：" + (_prof.character or '默认'), (48, 62, 88)),
            ]
            for _k, _x, _y, _w, _label, _col in _rows:
                if not _btn('%s_%d' % (_k, _slot), _x, _y, _w, 44, _label, _col):
                    continue
                if _k == 'side':
                    # v2.9.20：循环 4 个阵营；A 为玩家所在友方阵营，其余为敌方
                    _prof.team = (int(_prof.team or 0) + 1) % 4
                    _prof.hostile = (_prof.team != 0)
                elif _k == 'diff':
                    _prof.difficulty = BotDifficulty.cycle(_prof.difficulty)
                elif _k == 'tactic':
                    _prof.tactic = BotTactic.cycle(_prof.tactic)
                elif _k == 'weapon' and _wlist:
                    _cur = _wlist.index(_prof.weapon) if _prof.weapon in _wlist else -1
                    _prof.weapon = _wlist[(_cur + 1) % len(_wlist)]
                elif _k == 'char' and _clist:
                    _cur = _clist.index(_prof.character) if _prof.character in _clist else -1
                    _prof.character = _clist[(_cur + 1) % len(_clist)]
            _sm = g.font_small.render(
                "%s · %s · %s" % (_prof.difficulty.value, _prof.tactic.value,
                                  "已上场" if _enabled else "未上场"),
                True, (140, 155, 175))
            self.screen.blit(_sm, (P(FX), P(_cy + 124)))

        # ---------- 底部全局操作（y=632，独立留白）----------
        BW, BS, BY, BH = 190, 12, 632, 46
        BX0 = int(BASE_WIDTH / 2 - (5 * BW + 4 * BS) / 2)
        _human = int(getattr(g, 'human_player_count', 1) or 1)
        _hlab = {1: "仅 1 人", 2: "同屏双人", 3: "同屏三人", 4: "同屏四人"}.get(_human, "同屏%d人" % _human)
        if _btn('human', BX0, BY, BW, BH, "人类：" + _hlab, (55, 80, 110)):
            # v2.22.0：1 → 2 → 3 → 4 → 1 循环（3/4 人时每人一套触控控件，P3/P4 不做键控）
            _next = 1 if _human >= 4 else _human + 1
            g.human_player_count = _next
            g.coop_player_count = max(2, _next)
            g.multiplayer_mode = None if _next <= 1 else "same_screen"
        # v2.22.2：P3 / P4 单独启用或禁用（关掉的槽位在 2x2 里整格留空）
        for _si, _sx in ((3, BX0 + BW + BS), (4, BX0 + 2 * (BW + BS))):
            _on = bool((getattr(g.config, "slot_enabled", None) or {}).get(str(_si), True))
            if _btn('slot_en%d' % _si, _sx, BY, BW, BH,
                    "P%d：%s" % (_si, "启用" if _on else "禁用"),
                    (55, 105, 80) if _on else (95, 65, 65)):
                _d = dict(getattr(g.config, "slot_enabled", None) or {})
                _d[str(_si)] = (not _on)
                g.config.slot_enabled = _d
                try:
                    g.config.save()
                except Exception:
                    pass
                try:
                    _mx = 2 + sum(1 for _k in ("3", "4") if _d.get(_k, True))
                    g.human_player_count = _mx
                    g.coop_player_count = max(2, _mx)
                    g.multiplayer_mode = "same_screen"
                except Exception:
                    pass
        if _btn('toggle_all', BX0 + 3 * (BW + BS), BY, BW, BH,
                "全部启用 / 关闭", (70, 70, 95)):
            _any = any(p.enabled for p in _mgr.profiles)
            for _p in _mgr.profiles:
                _p.enabled = not _any
        if _btn('back', BX0 + 4 * (BW + BS), BY, BW, BH,
                "返回房间", (100, 55, 55)):
            g.state = GameState.MULTI_ROOM_CONFIG
        _cnt = len(_mgr.enabled_profiles())
        _info = g.font_small.render(
            "已上场 %d / 9 名 AI · 超难 = 透视 + 精确提前量 + 强锁 + 全机制" % _cnt,
            True, (205, 190, 135))
        # v2.9.18 收尾：说明文字放到最底部留白（按钮底 678，屏幕 720），
        # 旧位置 y=606 正好压在第三张卡片（470~618）的下边框上。
        self.screen.blit(_info, _info.get_rect(center=(P(BASE_WIDTH / 2), P(696))))


    # ==================== v2.21.0 继续游戏：分槽存档列表 ====================
    def _save_store(self):
        return getattr(self.game, "save_store", None)

    def _save_toast(self, text, secs=5.0):
        self.game.save_toast = {"text": text, "until": time.time() + secs}

    def _refresh_save_slots(self):
        """重新读槽并切页（进入页面/导入导出后调用）"""
        g = self.game
        items = []
        try:
            items = g.saves_list() or []
        except Exception as e:
            g.logger.log_exception(e)
        items = [it for it in items if it]
        items.sort(key=lambda it: -(it.get("saved_at") or 0))
        g.save_rows_cache = items
        per = 4
        g.save_pages = max(1, (len(items) + per - 1) // per)
        g.save_page = max(0, min(int(getattr(g, "save_page", 0) or 0), g.save_pages - 1))
        st = g.save_page * per
        g.save_rows_meta = items[st:st + per]
        g.save_slots_dirty = False

    def _fmt_play_time(self, sec):
        try:
            sec = int(sec or 0)
        except Exception:
            sec = 0
        return "%d:%02d" % (sec // 60, sec % 60)

    def _fmt_when(self, ts):
        try:
            return time.strftime("%m-%d %H:%M", time.localtime(float(ts)))
        except Exception:
            return "—"

    def _draw_save_slots(self):
        g = self.game
        scale = g.scale
        cx = BASE_WIDTH / 2
        P = lambda v: int(v * scale)

        self.screen.fill((12, 13, 18))

        if getattr(g, "save_slots_dirty", True) or not hasattr(g, "save_rows_meta"):
            self._refresh_save_slots()

        # 标题
        _t = g.font_large.render("继续游戏", True, CYAN)
        self.screen.blit(_t, _t.get_rect(center=(P(cx), P(46))))
        _hint = g.font_small.render("可重复存档 · 名字可改 · 该局阵亡/结算后自动销毁", True, (150, 150, 165))
        self.screen.blit(_hint, _hint.get_rect(center=(P(cx), P(74))))

        rows = getattr(g, "save_rows_meta", [])

        if not rows:
            _e = g.font_medium.render("还没有任何存档", True, (200, 200, 210))
            self.screen.blit(_e, _e.get_rect(center=(P(cx), P(240))))
            _dir = ""
            try:
                _store = self._save_store()
                if _store is not None:
                    _dir = str(getattr(_store, "export_dir", lambda: "")() or _store.root)
            except Exception:
                _dir = ""
            _tips = [
                "开局后按 ESC / 暂停 →「保存进度」，可以自己给存档起名字，",
                "同一个模式想存几份都行：再点一次选「另存为新档」。",
                "返回主菜单或退出程序时也会自动存一份。",
                "",
                "导入：把 .zsv 存档文件放到下面的目录，再点「导入存档」",
            ]
            for _i, _ln in enumerate(_tips):
                _s = g.font_small.render(_ln, True, (165, 170, 185))
                self.screen.blit(_s, _s.get_rect(center=(P(cx), P(300 + _i * 26))))
            if _dir:
                _s = g.font_small.render(_dir, True, (140, 200, 220))
                self.screen.blit(_s, _s.get_rect(center=(P(cx), P(414))))

        try:
            from zombie_pkg.save_slots import MODE_COLOR, MODE_LABEL
        except Exception:
            MODE_COLOR, MODE_LABEL = {}, {}

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()   # Button.update 要的是三元组

        # 列表行
        for _i, _it in enumerate(rows[:4]):
            _y = 96 + _i * 94
            _rect = pygame.Rect(P(cx - 260), P(_y), P(520), P(86))
            _mode = _it.get("mode") or "legacy"
            _acc = MODE_COLOR.get(_mode, (110, 120, 140))
            _ok = bool(_it.get("ok", True))
            pygame.draw.rect(self.screen, (24, 26, 33), _rect, border_radius=P(10))
            pygame.draw.rect(self.screen, _acc if _ok else (90, 70, 70), _rect,
                             width=max(1, P(2)), border_radius=P(10))
            pygame.draw.rect(self.screen, _acc,
                             pygame.Rect(_rect.x, _rect.y, P(6), _rect.h))
            _label = _it.get("mode_label") or MODE_LABEL.get(_mode, _mode)
            # v2.22.0：标题 = 玩家起的存档名（改名后这里立刻变），模式/进度移到副行
            _nm = str(_it.get("name") or "").strip()
            if not _nm:
                try:
                    _st = self._save_store()
                    _nm = _st.name_of(_it) if _st is not None else _label
                except Exception:
                    _nm = _label
            _title = g.font_medium.render(_nm if _ok else (_nm + "（损坏）"), True,
                                          (235, 238, 245) if _ok else (220, 150, 150))
            self.screen.blit(_title, (P(cx - 240), P(_y + 8)))
            _prog = _it.get("progress") or ""
            if _prog:
                _p2 = g.font_small.render("%s · %s" % (_label, _prog), True, _acc)
                self.screen.blit(_p2, (P(cx - 240), P(_y + 46)))
            _sub = "%s · Lv.%s · %s · %s" % (
                _it.get("difficulty") or "普通",
                _it.get("level") or 1,
                self._fmt_play_time(_it.get("play_time")),
                self._fmt_when(_it.get("saved_at")),
            )
            if not _ok:
                _sub = "存档损坏 · " + _sub
            _s2 = g.font_small.render(_sub, True, (160, 165, 180))
            self.screen.blit(_s2, (P(cx - 240), P(_y + 66)))
            _sz = _it.get("bytes") or 0
            if _sz:
                _s3 = g.font_small.render("%.0fKB" % (_sz / 1024.0), True, (120, 125, 140))
                self.screen.blit(_s3, (P(cx + 106), P(_y + 48)))

            _b_in, _b_ex, _b_del = g.save_row_btns[_i]
            _b_in.base_y = _y + 8
            _b_ex.base_y = _y + 48
            _b_del.base_y = _y + 48
            _b_in.enabled = _ok
            _b_in.color = (60, 150, 90) if _ok else (80, 80, 80)
            _b_ex.enabled = bool(_it.get("slot_id")) and _it.get("slot_id") != "__legacy__"
            _b_ex.color = (90, 110, 160) if _b_ex.enabled else (80, 80, 80)
            if _b_in.update(mouse_pos, mouse_pressed, g.touch_events, scale):
                _sid = _it.get("slot_id")
                g.logger.info("继续游戏：进入槽 %s" % _sid)
                self._save_toast("正在载入 %s ..." % _label, 3.0)
                if g.load_game_state(_sid):
                    pass
                else:
                    self._save_toast("载入失败：存档可能已损坏", 6.0)
                    g.save_slots_dirty = True
            if _b_ex.update(mouse_pos, mouse_pressed, g.touch_events, scale):
                self._do_export_saves([_it.get("slot_id")])
            # 删除：两段式确认（第一下变「确认?」，4 秒内再点才真删）
            _b_del.enabled = bool(_it.get("slot_id"))
            _pending = (time.time() - float(getattr(_b_del, "confirm_at", 0.0) or 0.0)) < 4.0
            _b_del.text = "确认删除" if _pending else "删除"
            _b_del.color = (200, 60, 60) if _pending else (150, 80, 80)
            if _b_del.update(mouse_pos, mouse_pressed, g.touch_events, scale):
                if _pending:
                    _sid = _it.get("slot_id")
                    _b_del.confirm_at = 0.0
                    if _sid == "__legacy__":
                        self._save_toast("旧版存档请先进一次再删")
                    else:
                        try:
                            g.delete_saved_game(_sid)
                            if getattr(g, "current_save_slot", None) == _sid:
                                g.current_save_slot = None
                                g.current_save_name = None
                            self._save_toast("已删除存档：%s" % _nm, 4.0)
                        except Exception as _e:
                            g.logger.log_exception(_e)
                            self._save_toast("删除失败：%s" % _e, 6.0)
                        g.save_slots_dirty = True
                else:
                    _b_del.confirm_at = time.time()
            _b_in.draw(self.screen, g.font_small, scale)
            _b_ex.draw(self.screen, g.font_small, scale)
            _b_del.draw(self.screen, g.font_small, scale)

        # 翻页
        _pages = int(getattr(g, "save_pages", 1) or 1)
        if _pages > 1:
            _b_prev, _b_next = g.save_nav_btns
            _b_prev.enabled = g.save_page > 0
            _b_next.enabled = g.save_page < _pages - 1
            if _b_prev.update(mouse_pos, mouse_pressed, g.touch_events, scale):
                g.save_page = max(0, g.save_page - 1)
                g.save_slots_dirty = True
            if _b_next.update(mouse_pos, mouse_pressed, g.touch_events, scale):
                g.save_page += 1
                g.save_slots_dirty = True
            _b_prev.draw(self.screen, g.font_small, scale)
            _b_next.draw(self.screen, g.font_small, scale)
            _pn = g.font_small.render("第 %d / %d 页" % (g.save_page + 1, _pages),
                                      True, (170, 175, 190))
            self.screen.blit(_pn, _pn.get_rect(center=(P(cx), P(517))))

        # 底部动作
        _b_imp, _b_bulk, _b_back = g.save_action_btns
        if _b_imp.update(mouse_pos, mouse_pressed, g.touch_events, scale):
            self._do_import_saves()
        _b_bulk.enabled = bool(getattr(g, "save_rows_cache", []))
        if _b_bulk.update(mouse_pos, mouse_pressed, g.touch_events, scale):
            _ids = [it.get("slot_id") for it in getattr(g, "save_rows_cache", [])
                    if it.get("slot_id") and it.get("slot_id") != "__legacy__"]
            self._do_export_saves(_ids)
        if _b_back.update(mouse_pos, mouse_pressed, g.touch_events, scale):
            g.save_toast = None
            g.state = GameState.MENU
        for _b in (_b_imp, _b_bulk, _b_back):
            _b.draw(self.screen, g.font_medium, scale)

        # v2.22.0：导入/导出目录常驻显示（用户明确要求"告知玩家目录在哪"）
        try:
            _store = self._save_store()
            _save_dir = str(getattr(_store, "root", "") or "")
            _exp_dir = str(_store.export_dir()) if _store is not None else ""
        except Exception:
            _save_dir, _exp_dir = "", ""
        if _save_dir:
            _d1 = g.font_small.render("存档目录：%s" % _save_dir, True, (135, 150, 170))
            self.screen.blit(_d1, _d1.get_rect(center=(P(cx), P(626))))
        if _exp_dir:
            _d2 = g.font_small.render("导出/导入目录：%s" % _exp_dir, True, (140, 200, 220))
            self.screen.blit(_d2, _d2.get_rect(center=(P(cx), P(650))))

        # 提示条（导入/导出的进度与结果）
        _toast = getattr(g, "save_toast", None)
        if _toast and time.time() < (_toast.get("until") or 0):
            _lines = str(_toast.get("text") or "").split("\n")
            _box_h = 16 + 22 * len(_lines)
            _box = pygame.Rect(P(cx - 300), P(724 - _box_h), P(600), P(_box_h))
            _ov = _sc.overlay("save_toast_bg", (_box.w, _box.h))
            if _ov is not None:
                _ov.fill((0, 0, 0, 0))
                pygame.draw.rect(_ov, (18, 20, 26, 235), _ov.get_rect(), border_radius=P(8))
                self.screen.blit(_ov, _box.topleft)
            for _i, _ln in enumerate(_lines):
                _s = g.font_small.render(_ln, True, (215, 220, 230))
                self.screen.blit(_s, _s.get_rect(center=(P(cx), P(732 - _box_h + 14 + _i * 22))))
        elif _toast:
            g.save_toast = None

    def _do_export_saves(self, slot_ids):
        g = self.game
        store = self._save_store()
        if store is None:
            self._save_toast("导出失败：存档模块不可用")
            return
        slot_ids = [s for s in (slot_ids or []) if s]
        if not slot_ids:
            self._save_toast("没有可导出的存档")
            return
        self._save_toast("正在导出 %d 个存档 ..." % len(slot_ids), 8.0)
        try:
            n, ok, fails, dest = store.export(slot_ids, None)
        except Exception as e:
            g.logger.log_exception(e)
            self._save_toast("导出失败：%s" % e, 8.0)
            return
        if ok:
            lines = ["导出成功 %d 个存档" % n, "目录：%s" % dest]
            if fails:
                lines.append("失败 %d 个：%s" % (len(fails), os.path.basename(str(fails[0][0]))))
            self._save_toast("\n".join(lines), 9.0)
            g.logger.info("存档导出 %d 个 -> %s" % (n, dest))
        else:
            self._save_toast("导出失败：目录不可写\n%s" % dest, 9.0)

    def _do_import_saves(self):
        g = self.game
        store = self._save_store()
        if store is None:
            self._save_toast("导入失败：存档模块不可用")
            return
        try:
            paths = store.scan_importables()
        except Exception as e:
            g.logger.log_exception(e)
            paths = []
        if not paths:
            _d = ""
            try:
                _d = str(store.export_dir())
            except Exception:
                _d = str(getattr(store, "root", ""))
            self._save_toast("没有找到 .zsv 存档文件\n请放到：%s" % _d, 8.0)
            return
        self._save_toast("发现 %d 个存档文件，正在导入 ..." % len(paths), 10.0)
        try:
            ok, fails = store.import_files(paths)
        except Exception as e:
            g.logger.log_exception(e)
            self._save_toast("导入失败：%s" % e, 8.0)
            return
        if ok:
            _first = ok[0][1] if ok else ""
            lines = ["导入成功 %d 个" % len(ok)]
            if _first:
                lines.append("示例：%s" % _first)
            if fails:
                lines.append("跳过 %d 个（文件无效）" % len(fails))
            self._save_toast("\n".join(lines), 9.0)
            g.logger.info("存档导入 %d 个，失败 %d 个" % (len(ok), len(fails)))
        else:
            self._save_toast("导入失败：%d 个文件都无法识别" % len(fails), 8.0)
        g.save_slots_dirty = True

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染系统模块 - 黑暗色调版：技能卡选择、防爆套装动画、半透明范围圈"""

import time

import pygame
import mod_loader
import math
import random
from config import *
from buff import BuffType
from codex import codex_unlock_manager
from weapons import Weapon

def _gl_postprocess(game, screen, state):
    """v2.1.7：GLSL 后处理链（锐化/饱和度/低血量红屏）——GL 可用时在 flip 前执行。

    只在局内（PLAYING/DIALOGUE/PAUSED 等仍在播放画面的状态）生效，
    避免菜单/UI 被调色。任何异常静默回退（screen 原样 flip）。
    """
    try:
        from gl_renderer import GLRenderer
        gl = GLRenderer.get()
        if not gl.available:
            return
        if state not in (GameState.PLAYING, GameState.PAUSED, GameState.DIALOGUE,
                         GameState.SKILL_SELECT, GameState.GAME_OVER,
                         GameState.VICTORY, GameState.ENDING):
            return
        # 低血量红屏强度：存活玩家平均血量比例（双人取平均）
        hurt = 0.0
        _pls = [game.player]
        _p2 = getattr(game, 'player2', None)
        if _p2 is not None:
            _pls.append(_p2)
        _ratios = []
        for _p in _pls:
            if _p is not None and getattr(_p, 'max_hp', 0) > 0:
                _ratios.append(max(0.0, _p.hp / _p.max_hp))
        if _ratios:
            hurt = (1.0 - sum(_ratios) / len(_ratios)) * 0.9
        # 画质档：quality 全开锐化+饱和度；balanced 轻锐化；performance 仅红屏（保性能）
        _q = getattr(game, 'lighting', None)
        _qname = _q.quality if _q is not None else 'balanced'
        _sharpen = _qname == 'quality'
        _sat = 1.10 if _qname == 'quality' else (1.04 if _qname == 'balanced' else 1.0)
        out = gl.postprocess(screen, hurt=hurt, flash=0.0,
                             sharpen=_sharpen, sat=_sat, bright=0.0)
        if out is not None:
            screen.blit(out, (0, 0))
    except Exception:
        pass

class RenderCore:

    def __init__(self, screen, game):
        self.screen = screen
        self.game = game
        self._touch_clicks = {}  # 符文界面等：跨帧触控按下状态（key -> bool）

    def _clicked(self, rect, mouse_pos, mouse_pressed, touch_events, key):
        """统一鼠标+触控点击检测（带跨帧触控状态）。
        rect 为已缩放的屏幕坐标矩形。
        鼠标：按下且在 rect 内即触发（保持原有即时反馈）。
        触控：down 在 rect 内记录，手指抬起仍在 rect 内时触发。"""
        if rect.collidepoint(mouse_pos) and mouse_pressed[0]:
            return True
        if touch_events:
            for e in touch_events:
                if e["type"] == "down" and rect.collidepoint(e["pos"]):
                    self._touch_clicks[key] = True
                elif e["type"] == "up":
                    was = self._touch_clicks.pop(key, False)
                    if was and rect.collidepoint(e["pos"]):
                        return True
        return False

    def render(self):
        state = self.game.state
        # v2.9.21：页面切换时清掉上一页缓存的下拉覆盖区。旧版拿上一帧的
        # overlay 去排除本页按钮点击，切页后会误伤新页面（表现为「点不动」）。
        if getattr(self, '_zs_prev_state', None) != state:
            self.game._dd_overlay_rects = []
            # v2.22.5：离开 HUD 编辑页 → 清掉档位覆盖 + 把控件恢复成本局真实形态
            if getattr(self, '_zs_prev_state', None) == GameState.HUD_EDIT:
                self.game.hud_edit_active = False
                self.game.hud_edit_topology = 0
                self.game._hud_edit_min_slots = 0
                self.game._hud_edit_session = False
                try:
                    self.game._hud_edit_exit_restore()
                except Exception:
                    pass
            self._zs_prev_state = state

        if state == GameState.MENU:
            self._draw_menu()
        elif state == GameState.SETTINGS:
            self._draw_settings()
        elif state == GameState.HUD_EDIT:
            self._draw_hud_edit()
        elif state == GameState.PLAY_SELECT:
            self._draw_play_select()
        elif state == GameState.NET_ROOM_LIST:
            try:
                self._draw_net_room_list()
            except Exception:
                import traceback; traceback.print_exc()
        elif state == GameState.NET_CREATE_ROOM:
            try:
                self._draw_net_create_room()
            except Exception:
                import traceback; traceback.print_exc()
        elif state == GameState.NET_JOIN_ROOM:
            try:
                self._draw_net_join()
            except Exception:
                import traceback; traceback.print_exc()
        elif state == GameState.NET_LOBBY:
            try:
                self._draw_net_lobby()
            except Exception:
                import traceback; traceback.print_exc()
        elif state == GameState.NET_LOADOUT:
            try:
                self._draw_net_loadout()
            except Exception:
                import traceback; traceback.print_exc()
        elif state == GameState.MULTIPLAYER_SELECT:
            self._draw_multiplayer_select()
        elif state == GameState.MULTI_ROOM_CONFIG:
            self._draw_multi_room_config()
        elif state == GameState.BOT_CONFIG:
            self._draw_bot_config()
        elif state in (GameState.MAP_SELECT, GameState.WEAPON_SELECT_P1,
                       GameState.CHARACTER_SELECT_P1,
                       GameState.WEAPON_SELECT_P2,
                       GameState.CHARACTER_SELECT_P2,
                       GameState.WEAPON_SELECT_P3,
                       GameState.CHARACTER_SELECT_P3,
                       GameState.WEAPON_SELECT_P4,
                       GameState.CHARACTER_SELECT_P4):
            if not self._draw_setup_pages():
                self._draw_equip_select()
        elif state == GameState.TUTORIAL:
            self._draw_tutorial()
        elif state == GameState.PLAYING:
            self._draw_playing()
            try:
                self._draw_net_hud()
                self._draw_net_toast()
            except Exception:
                pass
            # v2.15.1：非阻塞剧情字幕覆盖在战斗画面之上
            try:
                if getattr(self.game.dialogue, "active", False):
                    self._draw_dialogue()
                self._draw_barks()
            except Exception:
                pass
            # v2.5.8：开发者面板每玩家独立——任一玩家面板打开就绘制（各自锁在自己视口内）
            # v2.22.8：dev 模式下始终绘制，以便在每个视口右上角显示 DEV 入口芯片
            if getattr(self.game, 'dev_mode', False):
                self._draw_dev_panel()
            # v2.22.11 实操教程：步骤引导浮层（最上层，含跳过/退出/完成面板）
            try:
                if getattr(self.game, "tutorial_active", False):
                    self.game.draw_tutorial_overlay(self.screen)
            except Exception:
                pass
        elif state == GameState.PAUSED:
            self._draw_playing()
            try:
                self._draw_net_hud()
                self._draw_net_toast()
            except Exception:
                pass
            self._draw_pause()
        elif state == GameState.SKILL_SELECT:
            self._draw_playing()
            self._draw_skill_select()
        elif state == GameState.DIALOGUE:
            self._draw_playing()
            self._draw_dialogue()
        elif state == GameState.DYING:
            # v2.8.0 死亡反应时间：仍画世界（定格/慢放）+ 死亡提示
            self._draw_playing()
            self._draw_dying()
        elif state == GameState.REPLAY:
            # v2.8.0 全局回放：自由摄像机重看战况
            self._draw_replay()
        elif state == GameState.DEATH_DETAIL:
            # v2.8.2 死亡详情：独立页面（带退出按钮）
            self._draw_death_detail_page()
        elif state == GameState.GAME_OVER:
            self._draw_game_over()
        elif state == GameState.VICTORY:
            self._draw_victory()
        elif state == GameState.ENDING:
            self._draw_ending()
        elif state == GameState.RECORDS:
            self._draw_records()
        elif state == GameState.ACHIEVEMENTS:
            self._draw_achievements()
        elif state == GameState.GLOBAL_RANK:
            try:
                self._draw_global_rank()
            except Exception:
                # 榜单页任何绘制异常都安全退回主菜单，避免卡死渲染循环
                self.game.state = GameState.MENU
        elif state == GameState.MODE_SELECT:
            self._draw_mode_select()
        elif state == GameState.DIFFICULTY_SELECT:
            self._draw_difficulty_select()
        elif state == GameState.REPLAY_LIST:
            try:
                self.draw_replay_list()
            except Exception:
                pass
        elif state == GameState.SAVE_SLOTS:
            try:
                self._draw_save_slots()
            except Exception as e:
                self.game.logger.log_exception(e)
        elif state == GameState.GACHA:
            try:
                self.draw_gacha()
            except Exception:
                pass
        elif state == GameState.SLOT_MACHINE:
            try:
                self.draw_slot_machine()
            except Exception:
                pass
        elif state == GameState.EQUIP_SELECT:
            self._draw_equip_select()
        elif state == GameState.STORY_ARCHIVE:
            self._draw_story_archive()
        elif state == GameState.CODEX:
            self._draw_codex()
        elif state == GameState.SKILL_TREE:
            self._draw_playing()
            self._draw_skill_tree()
        elif state == GameState.TEXT_VIEWER:
            self._draw_playing()
            self._draw_text_viewer()
        elif state == GameState.MOD_MANAGER:
            self._draw_mod_manager()
        elif state == GameState.KEYMAP:
            self._draw_keymap()
        elif state == GameState.UPDATE:
            self._draw_update()
        elif state == GameState.UPDATE_NOTES:
            self._draw_update_notes()
        elif state == GameState.RUNE_VIEW:
            self._draw_playing()
            self._draw_rune_view()

        # v2.22.13：首次昵称弹窗全局最上层（菜单/设置均可弹出）
        if getattr(self.game, "nickname_prompt", False):
            try:
                self._draw_nickname_modal()
            except Exception:
                import traceback
                traceback.print_exc()

        # v2.8.5：数据编辑模式角标（提醒当前不会自动更新数据库）
        self._draw_edit_mode_badge()

        # v2.1.7：GLSL 后处理（GL 可用时；不可用/异常静默跳过，pygame 原生渲染完整保留）
        _gl_postprocess(self.game, self.screen, state)

        pygame.display.flip()

    def _draw_edit_mode_badge(self):
        """v2.8.5 数据编辑模式角标：屏幕右上角小字提示

        只在开启时绘制，且每秒闪烁一次，避免玩家忘记关掉后
        误以为"改了数据没生效/数值不对"。
        """
        try:
            from gamedata import editmode as _em
            if not _em.enabled():
                return
        except Exception:
            return
        try:
            g = self.game
            _blink = (int(time.time()) % 2 == 0)
            _col = (255, 190, 80) if _blink else (150, 110, 50)
            _txt = "DB 编辑模式（不自动更新）"
            _surf = g.font_small.render(_txt, True, _col)
            _x = g.scaled_width - _surf.get_width() - int(8 * g.scale)
            _y = int(4 * g.scale)
            _pad = int(3 * g.scale)
            pygame.draw.rect(self.screen, (0, 0, 0),
                             (_x - _pad, _y - _pad,
                              _surf.get_width() + _pad * 2, _surf.get_height() + _pad * 2))
            self.screen.blit(_surf, (_x, _y))
        except Exception:
            pass

    def _paint_weapon_icon(self, entry_key, x, y, w, h):
        """程序化绘制武器图标（按武器类型画剪影）"""
        cx, cy = x + w // 2, y + h // 2
        key_u = entry_key.upper()
        body = (75, 75, 88)
        if key_u in ("KNIFE", "BAT", "CHAINSAW", "SCYTHE"):
            if key_u == "KNIFE":
                pygame.draw.polygon(self.screen, (200, 205, 215),
                                    [(cx - 6, cy - 6), (cx + 26, cy - 6), (cx + 32, cy + 2), (cx - 10, cy + 2)])
                pygame.draw.rect(self.screen, (130, 95, 60), (cx - 26, cy - 4, 24, 10))
            elif key_u == "SCYTHE":
                pygame.draw.arc(self.screen, (220, 225, 235), (cx - 30, cy - 26, 66, 56), 0, 3.3, 9)
                pygame.draw.line(self.screen, (145, 115, 80), (cx + 28, cy + 2), (cx - 26, cy + 42), 8)
                pygame.draw.circle(self.screen, (160, 130, 90), (cx + 28, cy + 2), 8)
            elif key_u == "CHAINSAW":
                pygame.draw.rect(self.screen, (120, 120, 132), (cx - 30, cy - 4, 60, 14))
                for i in range(-26, 30, 9):
                    pygame.draw.circle(self.screen, (90, 90, 100), (cx + i, cy + 3), 3)
                pygame.draw.rect(self.screen, (150, 80, 60), (cx - 4, cy + 10, 24, 16))
            else:
                pygame.draw.line(self.screen, (150, 120, 70), (cx - 30, cy + 2), (cx + 30, cy + 2), 10)
                pygame.draw.rect(self.screen, (120, 90, 60), (cx - 6, cy + 2, 22, 12))
        else:
            # 枪械：枪身+枪管+弹匣+瞄准
            pygame.draw.rect(self.screen, body, (cx - 20, cy - 6, 54, 14))
            pygame.draw.rect(self.screen, body, (cx + 28, cy - 3, 20, 8))
            pygame.draw.rect(self.screen, (70, 70, 80), (cx - 16, cy + 8, 24, 14))
            pygame.draw.rect(self.screen, (200, 60, 60), (cx - 30, cy - 3, 7, 7))

    def _wrap_text(self, text, max_width, font):
        """简单的文本换行（按字符分割，支持中文）"""
        lines = []
        current_line = ""
        for char in text:
            if char == '\n':
                lines.append(current_line)
                current_line = ""
                continue
            test_line = current_line + char
            if font.size(test_line)[0] <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(current_line)
                current_line = char
        if current_line:
            lines.append(current_line)
        return lines

    def _rune_level_effect_text(self, rt, stacks):
        """返回符文当前等级对应的效果描述文本"""
        from runes import RUNE_CONFIG
        from config import RuneType
        cfg = RUNE_CONFIG[rt]
        if rt == RuneType.POWER:
            return f"所有伤害 +{int(15 * stacks)}%"
        if rt == RuneType.VITALITY:
            return f"最大生命值 +{30 * stacks}"
        if rt == RuneType.SWIFTNESS:
            return f"移动速度 +{int(10 * stacks)}%"
        if rt == RuneType.CRITICAL:
            return f"暴击率 +{int(10 * stacks)}%"
        if rt == RuneType.VAMPIRE:
            return f"攻击回复 {int(5 * stacks)}% 生命"
        if rt == RuneType.GUARDIAN:
            return f"护甲 +{10 * stacks}"
        if rt == RuneType.FRENZY:
            return f"攻击速度 +{int(15 * stacks)}%"
        if rt == RuneType.REGEN:
            return f"每秒回复 {2 * stacks} 生命"
        if rt == RuneType.SHADOW:
            return f"暴击伤害 +{int(50 * stacks)}%"
        if rt == RuneType.LUCK:
            return f"掉落率 +{int(20 * stacks)}%"
        if rt == RuneType.TITAN:
            return f"体型 +{int(15 * stacks)}%  近战范围+20%  伤害+10%"
        if rt == RuneType.FLAME:
            return f"攻击灼烧敌人"
        if rt == RuneType.FROST:
            return f"攻击减速敌人"
        if rt == RuneType.POISON:
            return f"攻击使敌人中毒"
        if rt == RuneType.THUNDER:
            return f"攻击触发连锁闪电"
        return ""

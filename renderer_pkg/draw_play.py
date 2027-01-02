# -*- coding: utf-8 -*-
"""PlayMixin - 由 renderer.py 自动拆分，逻辑等价"""

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染系统模块 - 黑暗色调版：技能卡选择、防爆套装动画、半透明范围圈"""

import pygame
import mod_loader
import math
import random
from config import *

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc



# v2.9.13：HUD 血条/体力条整体透明度（由 _draw_hud 每帧设置）
_HUD_BAR_ALPHA = 255


def is_frozen_entity(ent):
    """v2.9.14：同时兼容旧 BuffManager / EntityStatus / v2.9.17 冰霜冷罐。"""
    try:
        if float(getattr(ent, 'frozen_timer', 0) or 0) > 0:
            return True
    except Exception:
        pass
    try:
        _st = getattr(ent, 'status', None)
        if _st is not None and _st.has('freeze'):
            return True
    except Exception:
        pass
    try:
        bm = getattr(ent, "buff_manager", None)
        if bm is not None and bm.is_frozen():
            return True
    except Exception:
        pass
    try:
        st = getattr(ent, "status", None)
        if st is not None and hasattr(st, "has") and st.has("freeze"):
            return True
        if st is not None and hasattr(st, "states"):
            return ("freeze" in st.states) or ("frozen" in st.states)
    except Exception:
        pass
    return False


def draw_frozen_overlay(screen, ent, camera_x, camera_y, scale, size=None):
    """玩家 / 丧尸统一「冰块状被冻住」：淡蓝六边冰晶 + 高光 + 十字霜纹"""
    try:
        if not is_frozen_entity(ent):
            return
        px = int((getattr(ent, "x", 0) - camera_x) * scale)
        py = int((getattr(ent, "y", 0) - camera_y) * scale)
        r = int((size or getattr(ent, "size", 18) or 18) * scale) + max(2, int(3 * scale))
        surf = pygame.Surface((r * 2 + 8, r * 2 + 8), pygame.SRCALPHA)
        cx = cy = r + 4
        pts = [(cx - r, cy), (cx - r // 2, cy - r), (cx + r // 2, cy - r),
               (cx + r, cy), (cx + r // 2, cy + r), (cx - r // 2, cy + r)]
        pygame.draw.polygon(surf, (150, 210, 255, 105), pts)
        pygame.draw.polygon(surf, (225, 248, 255, 205), pts, max(1, int(2 * scale)))
        pygame.draw.line(surf, (235, 252, 255, 225), (cx, cy - r + 2), (cx, cy + r - 2), 1)
        pygame.draw.line(surf, (235, 252, 255, 225), (cx - r + 2, cy), (cx + r - 2, cy), 1)
        # 内部霜裂
        for dx, dy in ((0.35, 0.2), (-0.3, -0.35), (0.15, -0.5)):
            pygame.draw.line(surf, (255, 255, 255, 150),
                             (cx, cy), (cx + int(r * dx), cy + int(r * dy)), 1)
        screen.blit(surf, (px - cx, py - cy))
    except Exception:
        pass


def _hbar(surface, color, rect, width=0, border_radius=0, alpha=None):
    """HUD 条绘制：支持整体透明度（局部小 Surface，不开全屏 Surface）"""
    _a = _HUD_BAR_ALPHA if alpha is None else alpha
    if _a >= 250:
        pygame.draw.rect(surface, color, rect, width, border_radius=border_radius)
        return
    try:
        _r = pygame.Rect(rect)
        _s = pygame.Surface((max(1, _r.w), max(1, _r.h)), pygame.SRCALPHA)
        pygame.draw.rect(_s, (*color[:3], 255), (0, 0, _r.w, _r.h), width,
                         border_radius=border_radius)
        _s.set_alpha(max(0, min(255, int(_a))))
        surface.blit(_s, _r.topleft)
    except Exception:
        pygame.draw.rect(surface, color, rect, width, border_radius=border_radius)


import mod_loader
import math
import random
from config import *
from buff import BuffType
from codex import codex_unlock_manager
from weapons import Weapon
def _cjk_font(size):
    """v2.15.4：HUD 里的中文必须走游戏字体，SysFont("arial") 在安卓上会把
    中文渲染成方框（"剩余航时""声呐探测"都中招）"""
    try:
        from ui_pkg.base import FontManager
        return FontManager.get(max(9, int(size)))
    except Exception:
        try:
            return pygame.font.SysFont("arial", max(9, int(size)))
        except Exception:
            return None



class PlayMixin:
    def _draw_playing(self):
        if not self.game.world or not self.game.player:
            return
        # v2.9.17：只有「人类玩家 ≥ 2」才分屏；只有 1 个人类（哪怕
        # 场上有 9 个 AI）也用单机全屏渲染，AI 只是世界里的实体。
        _humans = max(1, int(getattr(self.game, 'human_player_count', 1) or 1))
        # v2.10.4：联机不走分屏（每台设备整屏看自己的视角）；
        # 只有同屏双人才切分屏，否则主机端会因为 p2_controls 不存在而崩。
        if self.game.uses_split_screen() and _humans >= 2:
            self._draw_playing_split()
            # v2.9.11：每个玩家各自的选卡面板都画。
            # v2.22.6：P3/P4 也有独立选择器；面板严格画在该槽位视口区域内，
            # 小格按比例缩字号/几何，旋转槽位离屏旋转后贴回（与游戏画面同一变换）。
            try:
                for _tag in self.game.active_upgrade_tags():
                    _sel = self.game.selector_for(_tag)
                    if _sel is not None and getattr(_sel, "visible", False):
                        self._draw_slot_upgrade_selector(_tag, _sel)
            except Exception:
                pass
            return
        self._draw_playing_core(self.game.player, self.game.camera)
        # v2.10.0 联机：把其它玩家画进来（主机画远端 Player，客户端画快照替身）
        try:
            # v2.10.7 修复：`draw_net_ghosts` 定义在 Game（NetMixin）上，Renderer
            # 没有这个方法 —— 旧写法的 AttributeError 被 except 吞掉，于是
            # 客户端从来没有画过队友（"联机看不到队友"）。改为走 game。
            self.game.draw_net_ghosts(self.screen, getattr(self.game.camera, "x", 0),
                                      getattr(self.game.camera, "y", 0), self.game.scale)
        except Exception:
            pass
        self._draw_hud()
        # v2.10.7：联机升级选卡覆盖层（不暂停世界，只盖在屏幕最上层）
        try:
            self.game.draw_net_upgrade_overlay(self.screen)
        except Exception:
            pass
        self._draw_subtitles()
        # v2.8.0 打击反馈：命中标记 + 受伤红晕
        self._draw_hit_markers()
        self._draw_damage_feedback()
        # v2.22.13：倒计时/Boss 压迫感（全屏视口）
        try:
            self._draw_pressure_fx(self.screen.get_rect(), self.game.scale, self.game.player)
        except Exception:
            pass

    def _draw_slot_upgrade_selector(self, tag, sel):
        """把某槽位的升级选卡器画进它自己的视口矩形（v2.22.6）。

        * 区域/字号/几何都来自 game.slot_selector_metrics，与输入命中完全一致；
        * 0° 直接裁剪绘制；90/180/270 先画到等大离屏面，再用与游戏视口
          相同的 rotate + fit 变换贴回，保证卡片跟随窗口旋转。
        """
        import pygame
        g = self.game
        region = g.upgrade_region_for(tag)
        geo, body, large = g.slot_selector_metrics(tag)
        try:
            idx = int(str(tag).lstrip("P"))
        except Exception:
            idx = 1
        ang = 0
        try:
            ang = int(g.view_rotation_of(idx)) % 360
        except Exception:
            ang = 0
        if ang == 0:
            prev_clip = self.screen.get_clip()
            self.screen.set_clip(pygame.Rect(region))
            try:
                sel.draw(self.screen, body, large, geo)
            finally:
                self.screen.set_clip(prev_clip)
            return
        rw, rh = max(2, int(region.width)), max(2, int(region.height))
        off = pygame.Surface((rw, rh), pygame.SRCALPHA)
        old_region = sel.region
        sel.region = pygame.Rect(0, 0, rw, rh)
        try:
            sel.draw(off, body, large, geo)
        finally:
            sel.region = old_region
        rot = pygame.transform.rotate(off, ang)
        rw2, rh2 = rot.get_size()
        k = min(rw / float(max(1, rw2)), rh / float(max(1, rh2)))
        tw, th = max(1, int(round(rw2 * k))), max(1, int(round(rh2 * k)))
        if (tw, th) != (rw2, rh2):
            rot = pygame.transform.smoothscale(rot, (tw, th))
        self.screen.blit(rot, (region.x + (rw - tw) // 2,
                               region.y + (rh - th) // 2))

    def _draw_playing_split(self):
        """同屏双人：左右分屏，各玩家一个视口（v2.1.3 结构化：编排下沉到
        renderer_pkg/draw_multiplayer.py 数据驱动视口模型，N 人同屏扩展点）"""
        from renderer_pkg.draw_multiplayer import build_split_viewports, render_split_viewports
        viewports = build_split_viewports(self.game)
        if not viewports:
            return
        render_split_viewports(self, self.game, viewports)
        # v2.7.0 修复：此处原有的「P2 键控 U 长按预瞄」绘制已删除。
        # 原因：render_split_viewports 内部已经以 aim_owner="P2" 在 P2 视口的 subsurface
        # （右半屏）中绘制过一次预瞄线（draw_play.py 的 aim_owner 分支）。这里再用
        # self.screen（全屏、无裁剪）画一遍，而 _draw_aim_preview 用的是「相对视口的局部
        # 坐标」，于是 P2 的预瞄线被画到了左半屏 —— 也就是 P1 能看见 P2 的预瞄线。
        # 该绘制属于重复且漏出视口，直接移除即可（P2 预瞄仍由视口内那次绘制负责）。


    def _floating_text_visible(self, ft, viewer):
        """v2.22.13：带 owner 的飘字（隐蔽/折光解除）按视口阵营过滤。"""
        owner = getattr(ft, "owner", None)
        if owner is None:
            return True
        try:
            return bool(self.game._player_visible_to(owner, viewer))
        except Exception:
            return True

    def _pressure_vignette(self, w, h):
        """缓存的红色边缘暗角（外圈最强、向内衰减），用 set_alpha 调脉冲强度。"""
        g = self.game
        cache = getattr(g, "_pressure_vig_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            g._pressure_vig_cache = cache
        ck = (max(2, int(w)), max(2, int(h)))
        surf = cache.get(ck)
        if surf is not None:
            return surf
        w, h = ck
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        steps = 20
        bw = max(2, int(min(w, h) * 0.014))
        for i in range(steps):
            t = i / max(1, steps - 1)
            a = int(150 * ((1.0 - t) ** 1.7))
            d = i * bw
            if d * 2 >= min(w, h):
                break
            pygame.draw.rect(surf, (196, 16, 16, a), (d, d, w - 2 * d, bw))
            pygame.draw.rect(surf, (196, 16, 16, a), (d, h - d - bw, w - 2 * d, bw))
            pygame.draw.rect(surf, (196, 16, 16, a), (d, d, bw, h - 2 * d))
            pygame.draw.rect(surf, (196, 16, 16, a), (w - d - bw, d, bw, h - 2 * d))
        cache[ck] = surf
        if len(cache) > 12:
            for k in list(cache.keys())[:-12]:
                cache.pop(k, None)
        return surf

    def _draw_pressure_fx(self, rect, scale, owner):
        """v2.22.13：争分夺秒倒计时压迫感 + Boss 出场/在场压迫感。

        单机全屏与分屏每个视口各调用一次；所有几何相对 rect（视口）。
        """
        try:
            import pressure_fx as pf
            from config import GameMode
            g = self.game
            if not g or not getattr(g, "world", None):
                return
            w, h = max(2, rect.width), max(2, rect.height)
            now_ms = pygame.time.get_ticks()
            now_s = now_ms / 1000.0

            # ---- 1) 倒计时紧迫度 ----
            level, base_alpha = 0, 0.0
            hm = getattr(g, "horde_manager", None)
            if getattr(g.config, "game_mode", None) == GameMode.TIMED and hm is not None:
                left = getattr(hm, "race_time_left", None)
                if left is None:
                    try:
                        _tt, _ = hm.get_time_display()
                        _m, _s = str(_tt).split(":")
                        left = int(_m) * 60 + int(_s)
                    except Exception:
                        left = None
                level, base_alpha = pf.timer_urgency(left)

            # ---- 2) 最近的存活 Boss ----
            boss = None
            bdist = 1e18
            bhp = 1.0
            for e in getattr(g, "enemies", []) or []:
                if not getattr(e, "is_boss", False):
                    continue
                if float(getattr(e, "hp", 1) or 0) <= 0:
                    continue
                if owner is not None:
                    d = math.hypot(float(getattr(e, "x", 0)) - float(owner.x),
                                   float(getattr(e, "y", 0)) - float(owner.y))
                else:
                    d = 0.0
                if d < bdist:
                    bdist = d
                    boss = e
                    try:
                        bhp = max(0.0, min(1.0, float(e.hp) / max(1.0, float(e.max_hp))))
                    except Exception:
                        bhp = 1.0
            # v3.0.0：Boss 不再叠加红色暗角/出场横幅，只保留一条居中血条
            intensity = base_alpha
            if intensity > 0.01:
                if level >= 2:
                    pulse = pf.pulse_factor(now_s, 2)
                elif level == 1:
                    pulse = pf.pulse_factor(now_s, 1)
                else:
                    pulse = 0.72 + 0.28 * math.sin(now_s * 3.0)
                vig = self._pressure_vignette(w, h)
                vig.set_alpha(int(255 * min(1.0, intensity * (0.5 + 0.5 * pulse))))
                self.screen.blit(vig, rect.topleft)

            # ---- 3) Boss 唯一 UI：居中血条（v3.0.0 删除出场横幅/顶部名号条）----
            if boss is not None:
                bw = int(min(560 * scale, w * 0.66))
                bh = max(12, int(17 * scale))
                bx = rect.centerx - bw // 2
                by = rect.y + int(104 * scale)
                bname = str(getattr(boss, "name", "") or "BOSS")
                # 名号在血条上方居中，带深色描边阴影
                nsurf = g.font_small.render(bname, True, (255, 214, 160))
                nshadow = g.font_small.render(bname, True, (24, 4, 4))
                ny = by - int(15 * scale)
                self.screen.blit(nshadow, nshadow.get_rect(center=(rect.centerx + 1, ny + 1)))
                self.screen.blit(nsurf, nsurf.get_rect(center=(rect.centerx, ny)))
                # 外框 + 底槽
                pygame.draw.rect(self.screen, (12, 4, 4),
                                 (bx - 3, by - 3, bw + 6, bh + 6), border_radius=6)
                pygame.draw.rect(self.screen, (58, 16, 16), (bx, by, bw, bh), border_radius=4)
                fill_w = int(bw * bhp)
                if fill_w > 1:
                    if bhp > 0.35:
                        _fc = (214, 48, 44)
                    else:
                        # 低血量急促脉冲
                        _p = pf.pulse_factor(now_s, 2)
                        _fc = (int(214 + 41 * _p), int(48 + 42 * _p), 44)
                    pygame.draw.rect(self.screen, _fc, (bx, by, fill_w, bh), border_radius=4)
                    if fill_w > 8:
                        pygame.draw.rect(self.screen, (255, 178, 150),
                                         (bx + 3, by + 3, max(1, fill_w - 6),
                                          max(2, bh // 3)), border_radius=2)
                pygame.draw.rect(self.screen, (255, 120, 90), (bx, by, bw, bh),
                                 max(1, int(2 * scale)), border_radius=4)

            # ---- 5) 最后 10 秒中央警告（数字脉冲由 HUD 计时器同步放大）----
            if level >= 2:
                pulse = pf.pulse_factor(now_s, 2)
                txt = g.font_title.render("最后 10 秒！", True, (255, 96, 96))
                k = 1.0 + 0.12 * pulse
                txt = pygame.transform.smoothscale(
                    txt, (max(1, int(txt.get_width() * k)), max(1, int(txt.get_height() * k))))
                txt.set_alpha(int(205 + 50 * pulse))
                cy = rect.y + int(h * 0.48)
                pad_x, pad_y = int(26 * scale), int(12 * scale)
                bg = pygame.Surface((txt.get_width() + pad_x * 2, txt.get_height() + pad_y * 2),
                                    pygame.SRCALPHA)
                bg.fill((40, 4, 4, int(150 + 70 * pulse)))
                self.screen.blit(bg, (rect.centerx - bg.get_width() // 2,
                                      cy - bg.get_height() // 2))
                self.screen.blit(txt, txt.get_rect(center=(rect.centerx, cy)))
        except Exception:
            # 压迫感特效任何异常都不能影响游戏渲染
            import traceback
            traceback.print_exc()

    def _draw_world_event_banner(self, scale):
        """左上角事件横幅：图标条 + 名称 + 剩余秒数（同屏双人只画一次）"""
        if self.game.uses_split_screen() and getattr(self, "_hud_split_depth", 0) > 0:
            return
        info = None
        try:
            info = self.game.world_event_banner()
        except Exception:
            return
        if not info:
            return
        font = self.game.font_small
        name = info.get("name", "")
        left = float(info.get("left", 0.0))
        txt = font.render(f"{name}  {left:0.1f}s", True, (255, 206, 120))
        x = int(12 * scale)
        y = int(112 * scale)
        w = txt.get_width() + int(26 * scale)
        h = txt.get_height() + int(8 * scale)
        bg = pygame.Surface((w, h), pygame.SRCALPHA)
        bg.fill((18, 14, 10, 185))
        pygame.draw.rect(bg, (255, 170, 70), (0, 0, w, h), max(1, int(2 * scale)), border_radius=4)
        self.screen.blit(bg, (x, y))
        self.screen.blit(txt, (x + int(12 * scale), y + int(4 * scale)))

    def _draw_hud_split(self, player, label, rect, content_h=None):
        """双人分屏 HUD：完整迷你HUD（血条/经验/武器弹药/技能/时间/得分/键位提示/倒地救援/触控控件）

        v2.5.6：content_h = 该视口内世界内容的高度（窗口非 16:9 时与视口高度不同），
        底部的尸潮进度条按内容高度对齐，避免落到黑边里。
        """
        g = self.game
        scale = g.scale
        half_w = rect.width
        _ch = int(rect.height)
        bx = rect.x + int(half_w * 0.2)
        bar_w = int(half_w * 0.6)
        # ===== 顶部：时间/尸潮倒计时（P1）与波次（P2） =====
        hm = getattr(g, 'horde_manager', None)
        # v2.5.6：故事模式双方都显示「地图倒计时(20 分钟)」，
        # 非故事模式保持 P1 时间 / P2 波次 的旧布局
        _is_story = (getattr(g.config, 'game_mode', None) == GameMode.STORY)
        if _is_story:
            try:
                _mc = g.map_config
                _tl = _mc.get("time_limit", 1200)
                _rm = max(0, int(_tl - getattr(g, 'map_time_elapsed', 0)))
                _tc = RED if _rm < 60 else WHITE
                if getattr(g, "falsegod", None):
                    from zombie_pkg.mix_falsegod import _junk
                    t_txt = g.font.render(_junk(2) + ":" + _junk(2), True, (200, 170, 255))
                else:
                    t_txt = g.font.render(f"{_rm // 60:02d}:{_rm % 60:02d}", True, _tc)
                self.screen.blit(t_txt, t_txt.get_rect(midtop=(rect.x + half_w // 2, rect.y + int(4 * scale))))
                # 地图章节名（左侧，阵营角标下方）
                _mn = g.font_small.render(
                    f"{_mc.get('chapter', '')} {_mc.get('name', '')}", True, GOLD)
                self.screen.blit(_mn, (rect.x + int(6 * scale), rect.y + int(38 * scale)))
            except Exception:
                pass
        elif label == "P1":
            # v2.4.0 争分夺秒分阵营计时：PvP 时显示本阵营独立计时器（阵营内共享）
            _tr = getattr(g, 'team_race', None)
            _my_team = getattr(player, 'team_id', 0)
            if (_tr and g.config.game_mode == GameMode.TIMED and _my_team in _tr):
                try:
                    _tt = _tr[_my_team]
                    if _tt["out"]:
                        t_txt = g.font.render("出局", True, (130, 130, 130))
                    else:
                        _sec = max(0, int(_tt["time"]))
                        _tc = (230, 90, 90) if _my_team == 1 else (90, 200, 250)
                        t_txt = g.font.render(f"{_sec // 60:02d}:{_sec % 60:02d} {'AB'[_my_team % 2]}", True, _tc)
                    self.screen.blit(t_txt, t_txt.get_rect(midtop=(rect.x + half_w // 2, rect.y + int(4 * scale))))
                except Exception:
                    pass
            else:
                try:
                    t_text, is_cd = hm.get_time_display() if hm else ("00:00", True)
                    _t_left = int(t_text.split(":")[0]) * 60 + int(t_text.split(":")[1])
                    t_color = RED if (is_cd and _t_left < 30) else WHITE
                    t_txt = g.font.render(t_text, True, t_color)
                    if is_cd and _t_left < 30:
                        _spd = 7.5 if _t_left <= 10 else 3.6
                        _amp = 0.14 if _t_left <= 10 else 0.07
                        _k = 1.0 + _amp * (0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 1000.0 * _spd))
                        t_txt = pygame.transform.smoothscale(
                            t_txt, (max(1, int(t_txt.get_width() * _k)),
                                    max(1, int(t_txt.get_height() * _k))))
                    self.screen.blit(t_txt, t_txt.get_rect(midtop=(rect.x + half_w // 2, rect.y + int(4 * scale))))
                    # v2.2.3 争分夺秒加时反馈：计时器下方显示 "+N 秒"（随时间淡出）
                    try:
                        _gain = getattr(g, 'race_last_gain', 0)
                        _gt = getattr(g, 'race_gain_timer', 0.0)
                        if _gain > 0 and _gt > 0:
                            _alpha = min(1.0, _gt / 1.4)
                            _gp = int(255 * _alpha)
                            _gtxt = g.font_small.render(f"+{int(_gain)} 秒", True, (255, int(200 * _alpha), 40))
                            _gtxt.set_alpha(_gp)
                            self.screen.blit(_gtxt, _gtxt.get_rect(midtop=(rect.x + half_w // 2, rect.y + int(26 * scale))))
                    except Exception:
                        pass
                except Exception:
                    tl = max(0, int(getattr(g, 'time_left', 0)))
                    t_txt = g.font.render(f"{tl // 60:02d}:{tl % 60:02d}", True, WHITE)
                    self.screen.blit(t_txt, t_txt.get_rect(midtop=(rect.x + half_w // 2, rect.y + int(4 * scale))))
        else:
            if hm and getattr(hm, 'is_horde_active', lambda: False)():
                w_txt = g.font.render("尸潮!", True, RED)
            else:
                wv = getattr(g, 'wave_count', 0)
                w_txt = g.font.render(f"波次 {wv}", True, (150, 220, 255))
            self.screen.blit(w_txt, w_txt.get_rect(midtop=(rect.x + half_w // 2, rect.y + int(4 * scale))))
        # ===== v2.5.6 尸潮进度条（P1/P2 双方都显示） =====
        try:
            if hm is not None:
                if getattr(hm, 'is_horde_active', lambda: False)():
                    _hw = g.font_small.render("尸潮来袭", True, RED)
                    self.screen.blit(_hw, _hw.get_rect(midbottom=(
                        rect.x + half_w // 2, rect.y + _ch - int(6 * scale))))
                else:
                    _hp = hm.get_horde_progress()
                    if _hp > 0:
                        _bw = int(150 * scale)
                        _bh = max(3, int(7 * scale))
                        _bx = rect.x + half_w // 2 - _bw // 2
                        _by = rect.y + _ch - int(14 * scale)
                        pygame.draw.rect(self.screen, DARK_GRAY, (_bx, _by, _bw, _bh), border_radius=2)
                        pygame.draw.rect(self.screen, (*RED[:3], 180), (_bx, _by, int(_bw * _hp), _bh), border_radius=2)
                        pygame.draw.rect(self.screen, GRAY, (_bx, _by, _bw, _bh), max(1, int(scale)), border_radius=2)
                        _tt2 = int(getattr(hm, "timer", 0))
                        if _tt2 > 0:
                            _ct = g.font_small.render(f"尸潮 {_tt2}s", True, (*RED[:3], 170))
                            self.screen.blit(_ct, _ct.get_rect(midbottom=(
                                rect.x + half_w // 2, _by - int(2 * scale))))
        except Exception:
            pass
        # ===== v2.5.7 PvP 毒圈状态 =====
        try:
            _ztxt, _zcol = self._pvp_zone_status()
            if _ztxt:
                _zsurf = g.font_small.render(_ztxt, True, _zcol)
                self.screen.blit(_zsurf, _zsurf.get_rect(midtop=(
                    rect.x + half_w // 2, rect.y + int(116 * scale))))
        except Exception:
            pass
        # ===== 阵营角标（多人） =====
        try:
            if g.is_multiplayer_active():
                _tid2 = getattr(player, 'team_id', 0)
                _tname2 = "合作" if not getattr(g.config, 'pvp_enabled', False) else (("A队" if _tid2 % 2 == 1 else "B队") if _tid2 else "自由")
                _tcol2 = (120, 220, 120) if not getattr(g.config, 'pvp_enabled', False) else ((240, 90, 90) if _tid2 % 2 == 1 else (90, 200, 250))
                _tag_txt = g.font_small.render(f"{label} · {_tname2}", True, _tcol2)
                self.screen.blit(_tag_txt, (rect.x + int(6 * scale), rect.y + int(24 * scale)))
        except Exception:
            pass
        # ===== 血条 =====
        hp_pct = max(0, player.hp) / max(1, player.max_hp)
        bar_h = int(14 * scale)
        by = rect.y + int(26 * scale)
        pygame.draw.rect(self.screen, (40, 40, 40), (bx, by, bar_w, bar_h))
        pygame.draw.rect(self.screen, (220, 60, 60), (bx, by, int(bar_w * hp_pct), bar_h))
        pygame.draw.rect(self.screen, (200, 200, 200), (bx, by, bar_w, bar_h), 1)
        hp_txt = g.font_small.render(f"{max(0,int(player.hp))}/{player.max_hp}", True, WHITE)
        self.screen.blit(hp_txt, (bx, by - int(16 * scale)))
        # v2.9.33：多人 HUD 补护甲信息（此前只在单人 HUD 绘制，多人完全看不到）
        try:
            _alv = int(getattr(player, "armor_level", 0) or 0)
            if _alv > 0:
                _amax = max(1.0, float(getattr(player, "armor_max_durability", 0.0) or 0.0))
                _acur = max(0.0, float(getattr(player, "armor_durability", 0.0) or 0.0))
                _ar = max(0.0, min(1.0, _acur / _amax))
                _ah = max(4, int(9 * scale))
                _ay = by + bar_h + int(3 * scale)
                pygame.draw.rect(self.screen, (25, 30, 45), (bx, _ay, bar_w, _ah), border_radius=3)
                _acol = (90, 170, 255) if _ar > 0.3 else (255, 150, 60)
                pygame.draw.rect(self.screen, _acol,
                                 (bx, _ay, int(bar_w * _ar), _ah), border_radius=3)
                pygame.draw.rect(self.screen, (200, 205, 215, 180),
                                 (bx, _ay, bar_w, _ah), 1, border_radius=3)
                _atxt = g.font_small.render(
                    f"护甲 Lv{_alv} {int(_acur)}/{int(_amax)}", True, (170, 205, 245))
                self.screen.blit(_atxt, (bx + bar_w + int(8 * scale), _ay - 2))
        except Exception:
            pass
        _arm_off = int(12 * scale) if int(getattr(player, "armor_level", 0) or 0) > 0 else 0
        # ===== 经验条 =====
        if hasattr(player, 'exp_to_level') and player.exp_to_level:
            exp_pct = max(0.0, min(1.0, player.exp / max(1, player.exp_to_level)))
            exb = pygame.Rect(bx, rect.y + int(46 * scale) + _arm_off, bar_w, int(5 * scale))
            pygame.draw.rect(self.screen, (40, 40, 60), exb)
            pygame.draw.rect(self.screen, (120, 200, 255), (exb.x, exb.y, int(exb.w * exp_pct), exb.h))
            lv = g.font_small.render(f"Lv.{player.level}", True, (150, 220, 255))
            self.screen.blit(lv, (rect.x + int(half_w * 0.82), rect.y + int(38 * scale)))
        # ===== 体力条 =====
        if hasattr(player, 'stamina') and player.max_stamina > 0:
            st_ratio = max(0.0, min(1.0, player.stamina / player.max_stamina))
            stb = pygame.Rect(bx, rect.y + int(53 * scale) + _arm_off, bar_w, int(4 * scale))
            st_color = (70, 170, 255)
            if getattr(player, 'stamina_exhausted', False):
                st_color = (220, 70, 70)
            pygame.draw.rect(self.screen, (20, 25, 40), stb)
            pygame.draw.rect(self.screen, st_color, (stb.x, stb.y, int(stb.w * st_ratio), stb.h))
            st_txt = g.font_small.render(f"体力 {int(player.stamina)}/{int(player.max_stamina)}", True, st_color)
            self.screen.blit(st_txt, (bx, rect.y + int(57 * scale) + _arm_off))
        # ===== 载具状态（乘坐中：载具血条 + 下车提示） =====
        try:
            _vh2 = getattr(player, 'riding_vehicle', None)
            if _vh2 is not None and getattr(_vh2, 'alive', False):
                _vh2_hp = max(0, getattr(_vh2, 'hp', 0))
                _vh2_max = max(1, getattr(_vh2, 'max_hp', 1))
                _vbar = pygame.Rect(bx, rect.y + int(66 * scale) + _arm_off, bar_w, int(8 * scale))
                pygame.draw.rect(self.screen, (30, 30, 40), _vbar)
                pygame.draw.rect(self.screen, (255, 160, 60), (_vbar.x, _vbar.y, int(_vbar.w * _vh2_hp / _vh2_max), _vbar.h))
                pygame.draw.rect(self.screen, (220, 220, 220), _vbar, 1)
                _vt = g.font_small.render(f"载具 {_vh2_hp}/{_vh2_max} · 长按技能下车", True, (255, 200, 120))
                self.screen.blit(_vt, (bx, rect.y + int(76 * scale) + _arm_off))
        except Exception:
            pass
        # ===== 武器 + 弹药 =====
        w = player.get_current_weapon() if hasattr(player, 'get_current_weapon') else None
        if w:
            wname = getattr(w, 'display_name', None) or getattr(w, 'name', '?')
            w_txt = g.font_small.render(f"{wname}", True, GOLD)
            self.screen.blit(w_txt, (bx, rect.y + int(64 * scale) + _arm_off))
            ammo = getattr(w, 'current_ammo', None)
            if ammo is not None and ammo != "∞":
                a_txt = g.font_small.render(f"弹药 {ammo}/{getattr(w, 'max_ammo', '?')}", True, (210, 210, 215))
                self.screen.blit(a_txt, (bx, rect.y + int(78 * scale) + _arm_off))
        # ===== 技能栏（当前技能 + 冷却） =====
        sk = getattr(g, 'p2_selected_skill', None) if label == "P2" else getattr(g, 'selected_skill', None)
        if sk and hasattr(player, 'skill_tree'):
            sobj = player.skill_tree.get_skill(sk)
            if sobj:
                sname = getattr(sobj, 'name', '技能')
                cd_left = player.active_skills.get(sk, 0)
                if cd_left > 0:
                    s_txt = g.font_small.render(f"技能: {sname} ({cd_left:.0f}s)", True, (180, 180, 190))
                else:
                    s_txt = g.font_small.render(f"技能: {sname}", True, (150, 230, 150))
                self.screen.blit(s_txt, (bx, rect.y + int(92 * scale)))
        # ===== 投掷物（类型 + 数量）v2.5.7：补齐 P2（此前 P2 看不到投掷物状态） =====
        try:
            if label == "P2":
                _tkey = getattr(g, 'p2_selected_throwable', None)
            else:
                _tkey = getattr(g, 'selected_throwable', None)
            if _tkey:
                _tname = g.throwable_names.get(_tkey, "?")
                _tcol = g.throwable_colors.get(_tkey, ORANGE)
                _tc = getattr(player, 'throwables', {}).get(_tkey, 0)
                _ttotal = sum(getattr(player, 'throwables', {}).values())
                if _ttotal > 0:
                    _t_txt = g.font_small.render(f"投掷: {_tname} x{_tc}", True, _tcol)
                else:
                    _t_txt = g.font_small.render("投掷: 无", True, (110, 110, 110))
                self.screen.blit(_t_txt, (bx, rect.y + int(106 * scale)))
        except Exception:
            pass
        # ===== Buff 简览 =====
        try:
            _buffs = player.buff_manager.get_active_buffs()
            if _buffs:
                _bnames = [getattr(b, 'name', str(b.buff_type))[:6] for b in _buffs[:3]]
                b_txt = g.font_small.render("Buff: " + "·".join(_bnames), True, (200, 160, 255))
                self.screen.blit(b_txt, (bx, rect.y + int(120 * scale)))
        except Exception:
            pass
        # ===== 防爆套装状态 v2.5.7：补齐 P2 =====
        try:
            _rg = getattr(player, 'riot_gear', None)
            if _rg is not None:
                if getattr(_rg, 'equipped', False):
                    _rg_txt = "防爆套装: 已装备"
                    if getattr(_rg, 'shield_broken', False):
                        _rg_txt = "防爆套装: 观察窗已破"
                    self.screen.blit(g.font_small.render(_rg_txt, True, (120, 200, 255)),
                                     (bx, rect.y + int(134 * scale)))
                elif getattr(_rg, 'riot_gear_cd_timer', 0) > 0:
                    self.screen.blit(g.font_small.render(
                        f"防爆冷却: {getattr(_rg, 'riot_gear_cd_timer', 0):.1f}s", True, (150, 170, 190)),
                        (bx, rect.y + int(134 * scale)))
        except Exception:
            pass
        # ===== v2.10.6 镜面护盾 / 涅槃残响 =====
        try:
            _my = rect.y + int(148 * scale)
            if getattr(player, 'mirror_active', False) and getattr(player, 'mirror_hp', 0) > 0:
                _bw2 = int(120 * scale)
                _bh2 = max(3, int(6 * scale))
                _by2 = _my
                pygame.draw.rect(self.screen, (24, 34, 48), (bx, _by2, _bw2, _bh2), border_radius=2)
                _rat = max(0.0, min(1.0, float(player.mirror_hp) / max(1.0, float(player.mirror_max_hp))))
                pygame.draw.rect(self.screen, (120, 215, 255),
                                 (bx, _by2, int(_bw2 * _rat), _bh2), border_radius=2)
                self.screen.blit(g.font_small.render(
                    "镜面 %d/%d · %.1fs" % (int(player.mirror_hp), int(player.mirror_max_hp),
                                            float(player.mirror_timer)),
                    True, (150, 225, 255)), (bx + _bw2 + int(6 * scale), _by2 - int(2 * scale)))
                _my += int(12 * scale)
            if getattr(player, 'second_wind_timer', 0) > 0:
                self.screen.blit(g.font_small.render(
                    "涅槃残响 %.1fs（免处决）" % float(player.second_wind_timer),
                    True, (255, 226, 140)), (bx, _my))
        except Exception:
            pass
        # ===== 得分 =====
        if hasattr(player, 'score'):
            sc = g.font_small.render(f"分数 {player.score}", True, (240, 230, 150))
            self.screen.blit(sc, (rect.x + int(half_w * 0.82), rect.y + int(64 * scale)))
        # ===== 键位提示（键盘模式） =====
        if g.config.control_mode == ControlMode.KEYBOARD:
            if label == "P1":
                hint = "WASD移动 · 鼠标射击 · E技能 · Q投掷 · Ctrl疾跑"
            else:
                hint = "方向键移动 · J射击 · U技能 · O投掷 · Shift疾跑"
            ht = g.font_small.render(hint, True, (200, 200, 215))
            self.screen.blit(ht, (rect.x + half_w // 2 - ht.get_width() // 2, rect.y + int(120 * scale)))
        # ===== 倒地状态：显示救援进度条 =====
        if getattr(player, 'downed', False):
            pygame.draw.rect(self.screen, (80, 70, 20), (bx, rect.y + int(148 * scale), bar_w, int(10 * scale)))
            prog = max(0.0, min(1.0, getattr(player, 'rescue_progress', 0) / 2.5))
            pygame.draw.rect(self.screen, (240, 220, 80), (bx, rect.y + int(148 * scale), int(bar_w * prog), int(10 * scale)))
            pygame.draw.rect(self.screen, (255, 255, 255), (bx, rect.y + int(148 * scale), bar_w, int(10 * scale)), 1)
            # v2.22.8：两阶段倒计时——倒地爬行 30s / 濒死 60s，低时间红色闪烁。
            _bleed = bool(getattr(player, 'bleedout', False))
            if _bleed:
                _dmax = float(getattr(g, 'BLEEDOUT_TIME', 60.0) or 60.0)
                _dt = float(getattr(player, 'bleedout_timer', 0.0) or 0.0)
                _stage_txt = "濒死·无法爬行"
            else:
                _dmax = float(getattr(g, 'CRAWL_DOWN_TIME', 30.0) or 30.0)
                _dt = float(getattr(player, 'downed_timer', 0.0) or 0.0)
                _stage_txt = "倒地·可爬行"
            _dleft = max(0.0, _dmax - _dt)
            _urgent = _dleft <= (15.0 if _bleed else 10.0)
            _blink = (int(pygame.time.get_ticks() / 250) % 2 == 0)
            _col = (255, 90, 90) if (_urgent and _blink) else ((255, 150, 120) if _bleed else (240, 230, 120))
            _pct2 = int(max(0.0, min(1.0, _dleft / max(0.01, _dmax))) * 100)
            dtxt = g.font_small.render(
                f"{_stage_txt} · 队友靠近救援 ({int(_dleft)}s / {int(_dmax)}s)", True, _col)
            self.screen.blit(dtxt, (bx, rect.y + int(160 * scale)))
            # 剩余时间条（与救援进度条区分：这条是"还能撑多久"）
            _ty2 = rect.y + int(176 * scale)
            pygame.draw.rect(self.screen, (70, 40, 40), (bx, _ty2, bar_w, int(6 * scale)))
            pygame.draw.rect(self.screen, _col, (bx, _ty2, int(bar_w * _pct2 / 100), int(6 * scale)))
            pygame.draw.rect(self.screen, (255, 255, 255), (bx, _ty2, bar_w, int(6 * scale)), 1)
        # v2.22.13：分屏每个视口独立的倒计时/Boss 压迫感
        try:
            self._draw_pressure_fx(rect, scale, player)
        except Exception:
            pass
        # ===== 触控控件（仅触控模式） =====
        if g.config.control_mode == ControlMode.TOUCH:
            try:
                _slot = g.slot_of_player(player) or (1 if label == "P1" else 2)
            except Exception:
                _slot = 1 if label == "P1" else 2
            self._draw_touch_controls_split(g, _slot)

    def _draw_skill_block_overlay(self, caster, player, skill_type, scale):
        """技能被使徒封印时，在释放按钮上画「锁链 + 挂锁」（纯图元，不依赖字体）。"""
        try:
            import math as _m
            g = self.game
            if skill_type is None or player is None or caster is None:
                return
            if not hasattr(g, "_skill_block_reason"):
                return
            reason = g._skill_block_reason(player, skill_type)
            if reason != "seal":
                return
            cx, cy, r = caster.get_scaled_pos(scale)
            try:
                r *= max(0.5, min(2.0, float(getattr(caster, "size_scale", 1.0) or 1.0)))
            except Exception:
                pass
            cx, cy, r = int(cx), int(cy), max(14, int(r))

            # 暗色圆形遮罩
            _pad = 6
            veil = pygame.Surface((r * 2 + _pad * 2, r * 2 + _pad * 2),
                                  pygame.SRCALPHA)
            pygame.draw.circle(veil, (16, 24, 48, 168),
                               (r + _pad, r + _pad), r + _pad)
            self.screen.blit(veil, (cx - r - _pad, cy - r - _pad))

            steel = (188, 206, 240)
            steel_dark = (86, 104, 150)
            blue = (120, 168, 255)

            # 蓝色脉冲外圈
            try:
                _pulse = 0.5 + 0.5 * _m.sin(pygame.time.get_ticks() / 260.0)
                pygame.draw.circle(self.screen,
                                   (int(110 + 40 * _pulse), int(150 + 40 * _pulse), 255),
                                   (cx, cy), r + 2, max(2, int(r * 0.10)))
            except Exception:
                pygame.draw.circle(self.screen, blue, (cx, cy), r + 2,
                                   max(2, int(r * 0.10)))

            def _chain_link(x, y, ang, ll, ww, col):
                # 单个链节：描边椭圆，按角度旋转（相邻链节转 90 度形成咬合）
                lw = max(2, int(r * 0.075))
                surf = pygame.Surface((int(ll) + 6, int(ww) + 6),
                                      pygame.SRCALPHA)
                pygame.draw.ellipse(surf, col, (3, 3, int(ll), int(ww)), lw)
                rot = pygame.transform.rotate(surf, -_m.degrees(ang))
                self.screen.blit(rot, rot.get_rect(center=(int(x), int(y))))

            # 两条对角锁链交叉
            _L = r * 0.82
            _gap = r * 0.30
            _n = max(4, int((2.0 * _L) / _gap) + 1)
            for _ang in (_m.radians(45), _m.radians(-45)):
                dx, dy = _m.cos(_ang), _m.sin(_ang)
                for i in range(_n):
                    t = -_L + (2.0 * _L) * i / max(1, _n - 1)
                    lx = cx + dx * t
                    ly = cy + dy * t
                    link_ang = _ang + (_m.pi / 2.0 if i % 2 else 0.0)
                    _chain_link(lx + 1, ly + 2, link_ang,
                                r * 0.34, r * 0.20, steel_dark)
                    _chain_link(lx, ly, link_ang,
                                r * 0.34, r * 0.20, steel)

            # 中央挂锁：锁梁（弧）+ 锁体（圆角矩形）+ 钥匙孔
            bw, bh = r * 0.60, r * 0.48
            bx0, by0 = cx - bw / 2, cy - bh * 0.02
            shackle_r = bw * 0.30
            try:
                pygame.draw.arc(self.screen, steel,
                                (cx - shackle_r, by0 - shackle_r * 1.25,
                                 shackle_r * 2, shackle_r * 2.2),
                                _m.pi, 2 * _m.pi, max(3, int(r * 0.10)))
            except Exception:
                pass
            body_rect = pygame.Rect(int(bx0), int(by0), int(bw), int(bh))
            pygame.draw.rect(self.screen, (70, 104, 178), body_rect,
                             border_radius=max(3, int(r * 0.10)))
            pygame.draw.rect(self.screen, steel, body_rect,
                             max(2, int(r * 0.07)),
                             border_radius=max(3, int(r * 0.10)))
            pygame.draw.circle(self.screen, (20, 30, 60),
                               (cx, int(by0 + bh * 0.42)),
                               max(2, int(r * 0.085)))
            pygame.draw.rect(self.screen, (20, 30, 60),
                             (cx - max(1, int(r * 0.03)),
                              int(by0 + bh * 0.42),
                              max(2, int(r * 0.06)), int(bh * 0.26)))
        except Exception:
            pass

    def _draw_touch_controls_split(self, g, slot=1):
        """把触控控件画进对应视口（slot=1 用 P1 控件；2-4 用该槽位的控件字典）"""
        scale = g.scale
        fs = g.font_small
        left = (int(slot) == 1)
        if left:
            pl = g.player
            g.joystick.draw(self.screen, scale)
            g.aim_button.draw(self.screen, fs, scale)
            # 射击（防爆套装→肘击，与单机一致）
            sb = g.touch_buttons.get("shoot")
            if sb and pl.riot_gear.equipped:
                _ol, _oc = sb.label, sb.color
                sb.label, sb.color = "肘击", PURPLE
                sb.draw(self.screen, fs, scale)
                sb.label, sb.color = _ol, _oc
            else:
                sb.draw(self.screen, fs, scale)
            g.touch_buttons.get("pause").draw(self.screen, fs, scale)
            g.touch_buttons.get("sprint").draw(self.screen, fs, scale)
            # 技能（与单机同款：显示技能名）
            _sk = g.selected_skill
            _sobj = pl.skill_tree.get_skill(_sk) if _sk else None
            g.skill_selector.draw(self.screen, fs, _sobj.name if _sobj else "空", _sobj.icon_color if _sobj else BLUE, scale)
            g.skill_caster.draw(self.screen, fs, _sk, _sobj.name if _sobj else "空", _sobj.icon_color if _sobj else ORANGE, scale)
            self._draw_skill_block_overlay(g.skill_caster, pl, _sk, scale)
            # 投掷（与单机同款：缩写+数量角标）
            _tt = g.selected_throwable
            _t_abbr = {"incendiary": "燃", "smoke": "烟", "cluster": "束", "emp": "E"}.get(_tt, "投")
            _t_col = g.throwable_colors.get(_tt, ORANGE)
            g.throwable_switch_btn.draw(self.screen, fs, scale)
            g.throwable_caster.draw(self.screen, fs, None, _t_abbr, _t_col, scale)
            _t_count = getattr(pl, 'throwables', {}).get(_tt, 0)
            if _t_count > 0:
                _bx, _by, _br = g.throwable_caster.get_scaled_pos(scale)
                _bt = fs.render(str(_t_count), True, WHITE)
                _bb = pygame.Surface((_bt.get_width() + 8, _bt.get_height() + 4), pygame.SRCALPHA)
                _bb.fill((0, 0, 0, 180))
                self.screen.blit(_bb, (int(_bx + _br - _bt.get_width() - 4), int(_by - _br + 2)))
                self.screen.blit(_bt, (int(_bx + _br - _bt.get_width()), int(_by - _br + 4)))
        else:
            # v2.22.0：P2/P3/P4 共用这一份绘制（控件字典来自各自槽位）
            c2 = g.controls_of_slot(slot) or {}
            pl = g.player_of_slot(slot)
            if not c2 or pl is None:
                return
            if c2.get("joystick") is not None:
                c2["joystick"].draw(self.screen, scale)
            if c2.get("aim") is not None:
                c2["aim"].draw(self.screen, fs, scale)
            sb = c2.get("shoot")
            if sb and pl.riot_gear.equipped:
                _ol, _oc = sb.label, sb.color
                sb.label, sb.color = "肘击", PURPLE
                sb.draw(self.screen, fs, scale)
                sb.label, sb.color = _ol, _oc
            elif sb is not None:
                sb.draw(self.screen, fs, scale)
            for _k in ("pause", "sprint"):
                if c2.get(_k) is not None:
                    c2[_k].draw(self.screen, fs, scale)
            _sk = g.slot_selected_skill(slot) if hasattr(g, 'slot_selected_skill') else None
            _sobj = pl.skill_tree.get_skill(_sk) if _sk else None
            if c2.get("skill_selector") is not None:
                c2["skill_selector"].draw(self.screen, fs, _sobj.name if _sobj else "空",
                                          _sobj.icon_color if _sobj else BLUE, scale)
            if c2.get("skill_caster") is not None:
                c2["skill_caster"].draw(self.screen, fs, _sk, _sobj.name if _sobj else "空",
                                        _sobj.icon_color if _sobj else ORANGE, scale)
                self._draw_skill_block_overlay(c2["skill_caster"], pl, _sk, scale)
            _tt = g.slot_selected_throwable(slot) if hasattr(g, 'slot_selected_throwable') else "incendiary"
            _t_abbr = {"incendiary": "燃", "smoke": "烟", "cluster": "束", "emp": "E"}.get(_tt, "投")
            _t_col = g.throwable_colors.get(_tt, ORANGE)
            if c2.get("throwable_switch") is not None:
                c2["throwable_switch"].draw(self.screen, fs, scale)
            _tc = c2.get("throwable_caster")
            if _tc is not None:
                _tc.draw(self.screen, fs, None, _t_abbr, _t_col, scale)
                _t_count = getattr(pl, 'throwables', {}).get(_tt, 0)
                if _t_count > 0:
                    _bx, _by, _br = _tc.get_scaled_pos(scale)
                    _bt = fs.render(str(_t_count), True, WHITE)
                    _bb = pygame.Surface((_bt.get_width() + 8, _bt.get_height() + 4), pygame.SRCALPHA)
                    _bb.fill((0, 0, 0, 180))
                    self.screen.blit(_bb, (int(_bx + _br - _bt.get_width() - 4), int(_by - _br + 2)))
                    self.screen.blit(_bt, (int(_bx + _br - _bt.get_width()), int(_by - _br + 4)))
        # v2.22.0：「乘坐 / 取消」只在该槽位可用时出现（P1-P4 一致）
        try:
            g.draw_slot_extra_buttons(self.screen, slot, fs, scale)
        except Exception:
            pass

    def _draw_player_death_fx(self, cam_x, cam_y, scale):
        """v2.10.9：玩家阵亡/倒地的现场过渡特效（按真实时间推进，慢放时不冻结）。"""
        g = self.game
        _now = pygame.time.get_ticks()
        # v2.11.0：阵亡瞬间的全屏暗红闪屏 —— 即使镜头不在死者身上，
        # 同屏的另一名玩家也能立刻感知"有人倒了"。
        try:
            _newest = 0.0
            for _fx0 in list(getattr(g, "player_death_fx", []) or []):
                _a0 = max(0.0, (_now - float(_fx0.get("born", _now))) / 1000.0)
                if _a0 < 0.65:
                    _newest = max(_newest, 1.0 - _a0 / 0.65)
            if _newest > 0:
                _fs = _sc.overlay("death_flash", self.screen.get_size())
                if _fs is None:
                    raise RuntimeError("no overlay")
                _fs.fill((120, 0, 0, int(80 * _newest)))
                self.screen.blit(_fs, (0, 0))
        except Exception:
            pass
        for fx in list(getattr(g, "player_death_fx", []) or []):
            try:
                _age = max(0.0, (_now - float(fx.get("born", _now))) / 1000.0)
                _dur = max(0.1, float(fx.get("dur", 1.1)))
                if _age >= _dur + 0.8:
                    continue
                _p = min(1.0, _age / _dur)
                _sx = (float(fx["x"]) - cam_x) * scale
                _sy = (float(fx["y"]) - cam_y) * scale
                _downed = bool(fx.get("downed", False))
                _col = (240, 210, 110) if _downed else (245, 90, 90)
                _surf = _sc.overlay("death_ring", self.screen.get_size())
                if _surf is None:
                    continue
                _r = int((18 + 74 * _p) * scale)
                pygame.draw.circle(_surf, _col + (int(200 * (1 - _p)),),
                                   (int(_sx), int(_sy)), max(1, _r), max(2, int(3 * scale)))
                pygame.draw.circle(_surf, (255, 255, 255, int(120 * (1 - _p))),
                                   (int(_sx), int(_sy)), max(1, int(_r * 0.55)), 1)
                # 光柱：往上拉一条渐隐竖线，避免"人突然凭空消失"
                _hh = int(90 * scale * (1.0 - 0.4 * _p))
                pygame.draw.line(_surf, _col + (int(110 * (1 - _p)),),
                                 (int(_sx), int(_sy)), (int(_sx), int(_sy - _hh)),
                                 max(2, int(4 * scale)))
                self.screen.blit(_surf, (0, 0))
                if _age < 1.4:
                    _txt = g.font_large.render(
                        "%s %s" % (fx.get("tag", "P?"), "倒地" if _downed else "阵亡"),
                        True, _col)
                    _txt.set_alpha(int(255 * max(0.0, 1.0 - _age / 1.4)))
                    self.screen.blit(_txt, _txt.get_rect(
                        center=(int(_sx), int(_sy - 46 * scale))))
            except Exception:
                continue

    def _draw_mirror_rays(self, cam_x, cam_y, scale):
        """v2.10.9：镜面几何反射的两段光线 + 涅槃清算金色环。"""
        g = self.game
        _sw, _sh = self.screen.get_width(), self.screen.get_height()
        for r in list(getattr(g, "mirror_rays", []) or []):
            try:
                _t = float(r.get("t", 0.0))
                _dur = max(0.01, float(r.get("dur", 0.22)))
                _a = max(0.0, 1.0 - _t / _dur)
                if _a <= 0:
                    continue
                _x1 = (float(r["x1"]) - cam_x) * scale
                _y1 = (float(r["y1"]) - cam_y) * scale
                _hx = (float(r["hx"]) - cam_x) * scale
                _hy = (float(r["hy"]) - cam_y) * scale
                if "ex" in r and "ey" in r:
                    _x2 = (float(r["ex"]) - cam_x) * scale
                    _y2 = (float(r["ey"]) - cam_y) * scale
                else:
                    _len = 900.0 * scale
                    _x2 = _hx + float(r["dx"]) * _len
                    _y2 = _hy + float(r["dy"]) * _len
                _col = (255, 202, 96)   # 暖金色，和紫色轨道炮光束强对比
                # 入射段（较暗）+ 反射段（更亮更粗），一眼能看出"折了一下"
                _in_col = tuple(int(c * 0.55) for c in _col)
                _surface = _sc.overlay("mirror_ray", (_sw, _sh))
                if _surface is None:
                    continue
                pygame.draw.line(_surface, _in_col + (int(110 * _a),),
                                 (int(_x1), int(_y1)), (int(_hx), int(_hy)), 2)
                # v2.11.0：外发光 + 亮芯，0.55s 渐隐，确保实机一眼可见
                pygame.draw.line(_surface, _col + (int(120 * _a),),
                                 (int(_hx), int(_hy)), (int(_x2), int(_y2)), 16)
                pygame.draw.line(_surface, _col + (int(245 * _a),),
                                 (int(_hx), int(_hy)), (int(_x2), int(_y2)), 7)
                pygame.draw.line(_surface, (255, 255, 255, int(220 * _a)),
                                 (int(_hx), int(_hy)), (int(_x2), int(_y2)), 2)
                pygame.draw.circle(_surface, (255, 245, 210, int(230 * _a)),
                                   (int(_hx), int(_hy)), max(2, int(7 * scale)))
                # v2.11.0：命中点冲击环 + 沿反射方向飞散的火花，让"折返"看得见
                _p = min(1.0, _t / 0.38)
                _rr = max(3, int((8.0 + 40.0 * _p) * scale))
                pygame.draw.circle(_surface, (255, 210, 120, int(210 * (1.0 - _p) * _a)),
                                   (int(_hx), int(_hy)), _rr, max(1, int(2 * scale)))
                _dx, _dy = float(r.get("dx", 1.0)), float(r.get("dy", 0.0))
                _nx, _ny = -_dy, _dx
                for _k in range(6):
                    _off = (_k - 2.5) * 0.16
                    _sp = (26.0 + 30.0 * _p) * scale
                    _sx = _hx + (_dx + _nx * _off) * _sp
                    _sy = _hy + (_dy + _ny * _off) * _sp
                    pygame.draw.line(_surface, (255, 236, 180, int(190 * (1.0 - _p) * _a)),
                                     (int(_hx), int(_hy)), (int(_sx), int(_sy)), max(1, int(2 * scale)))
                self.screen.blit(_surface, (0, 0))
            except Exception:
                continue
        for rg in list(getattr(g, "nirvana_rings", []) or []):
            try:
                _t = float(rg.get("t", 0.0))
                _dur = max(0.01, float(rg.get("dur", 0.55)))
                _p = min(1.0, _t / _dur)
                _r = (float(rg.get("r1", 460.0)) * (0.25 + 0.75 * _p)) * scale
                _cx = (float(rg["x"]) - cam_x) * scale
                _cy = (float(rg["y"]) - cam_y) * scale
                _a = int(200 * (1.0 - _p))
                _surface = _sc.overlay("nirvana_ring", (_sw, _sh))
                if _surface is None:
                    continue
                pygame.draw.circle(_surface, (255, 226, 140, _a),
                                   (int(_cx), int(_cy)), int(max(1, _r)), 4)
                pygame.draw.circle(_surface, (255, 250, 220, _a // 2),
                                   (int(_cx), int(_cy)), int(max(1, _r * 0.94)), 1)
                self.screen.blit(_surface, (0, 0))
            except Exception:
                continue

    def _draw_arc_barriers(self, cam_x, cam_y, scale):
        """v2.14.0 磐石壁垒：世界层弧形装甲带 + 耐久刻度。"""
        g = self.game
        for b in list(getattr(g, 'arc_barriers', []) or []):
            try:
                sx = (float(b['x']) - cam_x) * scale
                sy = (float(b['y']) - cam_y) * scale
                R = max(8.0, float(b['radius']) * scale)
                if sx < -R - 200 or sx > self.screen.get_width() + R + 200:
                    continue
                if sy < -R - 200 or sy > self.screen.get_height() + R + 200:
                    continue
                half = float(b['half'])
                ang = float(b['angle'])
                pts = []
                for i in range(25):
                    a = ang - half + (2 * half) * (i / 24.0)
                    pts.append((sx + math.cos(a) * R, sy + math.sin(a) * R))
                # 外发光 + 主装甲带 + 内衬
                _flash = float(b.get('flash', 0.0))
                _core = (255, 238, 190) if _flash > 0 else (214, 196, 150)
                pygame.draw.lines(self.screen, (80, 68, 48), False, pts, max(3, int(10 * scale)))
                pygame.draw.lines(self.screen, (170, 150, 112), False, pts, max(2, int(7 * scale)))
                pygame.draw.lines(self.screen, _core, False, pts, max(1, int(3 * scale)))
                # 耐久比例：沿弧点亮
                ratio = max(0.0, min(1.0, float(b['hp']) / max(1.0, float(b['max_hp']))))
                if ratio > 0.01:
                    hpts = []
                    for i in range(max(2, int(25 * ratio))):
                        a = ang - half + (2 * half) * (i / max(1, int(25 * ratio) - 1))
                        hpts.append((sx + math.cos(a) * R, sy + math.sin(a) * R))
                    if len(hpts) >= 2:
                        pygame.draw.lines(self.screen, (140, 230, 255), False, hpts,
                                          max(2, int(3 * scale)))
                # 端点锚桩
                for _a in (ang - half, ang + half):
                    ex = sx + math.cos(_a) * R
                    ey = sy + math.sin(_a) * R
                    pygame.draw.circle(self.screen, (230, 214, 170), (int(ex), int(ey)),
                                       max(3, int(5 * scale)))
            except Exception:
                continue

    def _draw_medic_pods(self, cam_x, cam_y, scale):
        """v2.15.4 战地生命舱：世界层治疗圈 + 舱体 + 剩余时间。

        这个技能上线后一直没有渲染入口（只存在于逻辑里），玩家放出舱体后
        屏幕上什么都看不见，只能靠血条慢慢回 —— 这里补齐表现层。
        """
        _tick = pygame.time.get_ticks() / 1000.0
        for pod in list(getattr(self.game, 'medic_pods', []) or []):
            try:
                _x = (float(pod.get('x', 0)) - cam_x) * scale
                _y = (float(pod.get('y', 0)) - cam_y) * scale
                _r = max(6.0, float(pod.get('radius', 100)) * scale)
                if _x < -_r - 80 or _x > self.screen.get_width() + _r + 80:
                    continue
                if _y < -_r - 80 or _y > self.screen.get_height() + _r + 80:
                    continue
                _pulse = 0.5 + 0.5 * math.sin(_tick * 2.6)
                # 治疗圈（淡绿填充 + 亮边）
                try:
                    from ui_pkg.skills_ui import _ring_fill, _ring_outline
                    _ring_fill(self.screen, (90, 235, 150), int(_x), int(_y), int(_r),
                               int(16 + 10 * _pulse))
                    _ring_outline(self.screen, (120, 250, 175), int(_x), int(_y), int(_r),
                                  max(1, int(2 * scale)))
                except Exception:
                    pygame.draw.circle(self.screen, (60, 150, 100), (int(_x), int(_y)),
                                       int(_r), max(1, int(2 * scale)))
                # 舱体：六边形底座 + 十字标识
                _cr = max(7.0, 13.0 * scale)
                _pts = [(_x + math.cos(math.pi / 3 * _i + _tick * 0.4) * _cr,
                         _y + math.sin(math.pi / 3 * _i + _tick * 0.4) * _cr)
                        for _i in range(6)]
                pygame.draw.polygon(self.screen, (228, 240, 232), _pts)
                pygame.draw.polygon(self.screen, (70, 110, 92), _pts, max(1, int(2 * scale)))
                _cs = max(3, int(_cr * 0.42))
                pygame.draw.rect(self.screen, (60, 190, 120),
                                 (int(_x - _cs * 0.34), int(_y - _cs), max(2, int(_cs * 0.68)), _cs * 2))
                pygame.draw.rect(self.screen, (60, 190, 120),
                                 (int(_x - _cs), int(_y - _cs * 0.34), _cs * 2, max(2, int(_cs * 0.68))))
                # v2.22.8：移动治疗机器人——履带 + 朝向眼灯；救援中画绿色脉冲环/光束
                if pod.get("robot", True):
                    _face = 1 if int(pod.get("face", 1) or 1) >= 0 else -1
                    _tw = max(3, int(_cr * 0.55))
                    _ty = int(_y + _cr * 0.72)
                    pygame.draw.rect(self.screen, (40, 56, 50),
                                     (int(_x - _cr * 0.95), _ty, _tw, max(3, int(_cr * 0.34))),
                                     border_radius=2)
                    pygame.draw.rect(self.screen, (40, 56, 50),
                                     (int(_x + _cr * 0.40), _ty, _tw, max(3, int(_cr * 0.34))),
                                     border_radius=2)
                    _eye_x = int(_x + _face * _cr * 0.34)
                    pygame.draw.circle(self.screen, (150, 255, 200),
                                      (_eye_x, int(_y - _cr * 0.18)), max(1, int(_cr * 0.16)))
                    if pod.get("rescuing"):
                        _rr = _cr + 5 + int(3 * math.sin(_tick * 8))
                        pygame.draw.circle(self.screen, (140, 255, 180),
                                           (int(_x), int(_y)), _rr, max(1, int(2 * scale)))
                        # 救援十字上浮
                        _fy = _y - _cr - 8 - (int(_tick * 18) % 10)
                        pygame.draw.rect(self.screen, (180, 255, 200),
                                         (int(_x - 1), int(_fy - 4), 2, 8))
                        pygame.draw.rect(self.screen, (180, 255, 200),
                                         (int(_x - 4), int(_fy - 1), 8, 2))
                # 剩余时间条
                _left = max(0.0, float(pod.get('timer', 0.0) or 0.0))
                _bw = int(46 * scale)
                _by = int(_y - _cr - 14 * scale)
                pygame.draw.rect(self.screen, (24, 40, 34),
                                 (int(_x - _bw / 2), _by, _bw, max(3, int(4 * scale))))
                _ratio = max(0.0, min(1.0, _left / max(0.1, float(pod.get('timer_max', 12.0) or 12.0))))
                pygame.draw.rect(self.screen, (110, 240, 170),
                                 (int(_x - _bw / 2), _by, int(_bw * _ratio), max(3, int(4 * scale))))
            except Exception:
                continue

    def _draw_artillery_shells(self, cam_x, cam_y, scale):
        """v2.14.0 远火支援：玩家炮弹只画弹体与尾迹；v2.22.10 敌方炮击额外画红色落点预警圈。"""
        for sh in list(getattr(self.game, 'artillery_shells', []) or []):
            try:
                if float(sh.get('t', 0)) < 0:
                    continue
                _enemy = bool(sh.get('enemy_fired'))
                # 敌方炮击：飞行期间在落点画脉动红圈，给玩家躲避时间
                if _enemy:
                    try:
                        _mx = (float(sh['tx']) - cam_x) * scale
                        _my = (float(sh['ty']) - cam_y) * scale
                        _mr = max(10, float(sh.get('radius', 104)) * scale)
                        _w, _h = self.screen.get_size()
                        if -_mr < _mx < _w + _mr and -_mr < _my < _h + _mr:
                            _pulse = 0.5 + 0.5 * math.sin(
                                float(getattr(self.game, 'play_time', 0.0) or 0.0) * 10.0)
                            _col = (255, int(70 + 60 * _pulse), 60)
                            pygame.draw.circle(self.screen, _col,
                                               (int(_mx), int(_my)), int(_mr),
                                               max(2, int(3 * scale)))
                            pygame.draw.circle(self.screen, (255, 120, 90),
                                               (int(_mx), int(_my)),
                                               max(4, int(_mr * 0.35)),
                                               max(1, int(2 * scale)))
                    except Exception:
                        pass
                sx = (float(sh['x']) - cam_x) * scale
                sy = (float(sh['y']) - cam_y) * scale
                _r = max(2, int((5 if sh.get('heavy') else 3) * scale))
                if _enemy:
                    _core, _edge, _trail = (255, 205, 190), (255, 70, 50), (255, 110, 80)
                else:
                    _core, _edge, _trail = (255, 236, 190), (255, 150, 70), (255, 170, 90)
                pygame.draw.circle(self.screen, _core, (int(sx), int(sy)), _r)
                pygame.draw.circle(self.screen, _edge, (int(sx), int(sy)), _r + 2, 1)
                # 尾迹：朝起点方向拉一条渐隐短线
                _dx = float(sh['sx']) - float(sh['x'])
                _dy = float(sh['sy']) - float(sh['y'])
                _dl = math.hypot(_dx, _dy) or 1.0
                _tx = sx + _dx / _dl * 26 * scale
                _ty = sy + _dy / _dl * 26 * scale
                pygame.draw.line(self.screen, _trail, (int(sx), int(sy)),
                                 (int(_tx), int(_ty)), max(1, int(2 * scale)))
            except Exception:
                continue

    def _draw_parked_vehicles(self, cam_x, cam_y, scale):
        """v2.22.10：司机下车后停在原地的中立载具（Vehicle.draw 已含血条），
        头顶加「乘坐」提示，方便玩家找到并重新驾驶。"""
        for veh in list(getattr(self.game, "parked_vehicles", None) or []):
            try:
                if veh is None or not getattr(veh, "alive", False):
                    continue
                veh.draw(self.screen, cam_x, cam_y, scale)
                _sx = int((veh.x - cam_x) * scale)
                _sy = int((veh.y - cam_y) * scale)
                _w, _h = self.screen.get_size()
                if not (-140 < _sx < _w + 140 and -140 < _sy < _h + 140):
                    continue
                _f = getattr(self.game, "font_small", None)
                if _f is not None:
                    _t = _f.render("乘坐", True, (185, 232, 255))
                    self.screen.blit(
                        _t, (_sx - _t.get_width() // 2,
                             _sy - int(58 * scale)))
            except Exception:
                continue

    def _draw_mirror_shields(self, cam_x, cam_y, scale):
        """v2.10.7：给所有带镜面护盾的玩家画能量圈 + 护盾数值。

        世界层必须能一眼看出"身上有盾、还剩多少"，只靠左下角 HUD 小条
        玩家在混战里根本注意不到（本轮反馈的核心）。
        """
        from renderer_pkg.draw_shield import draw_mirror_shield
        g = self.game
        try:
            players = list(g._all_players())
        except Exception:
            players = [g.player, getattr(g, 'player2', None)]
        _sw = self.screen.get_width()
        _sh = self.screen.get_height()
        for p in players:
            if p is None:
                continue
            try:
                if not getattr(p, 'alive', True):
                    continue
                if not getattr(p, 'mirror_active', False) and \
                        getattr(p, 'mirror_break_flash', 0.0) <= 0:
                    continue
                _veh = getattr(p, 'vehicle', None)
                if _veh is not None and getattr(_veh, 'alive', False):
                    continue
                sx = int((p.x - cam_x) * scale)
                sy = int((p.y - cam_y) * scale)
                if not (-80 < sx < _sw + 80 and -80 < sy < _sh + 80):
                    continue
                draw_mirror_shield(
                    self.screen, sx, sy,
                    getattr(p, 'mirror_hp', 0.0), getattr(p, 'mirror_max_hp', 0.0),
                    getattr(p, 'mirror_timer', 0.0),
                    int(getattr(p, 'mirror_level', 0) or 0), scale,
                    flash=float(getattr(p, 'mirror_break_flash', 0.0) or 0.0),
                    font=getattr(g, 'font_small', None))
            except Exception:
                continue

    def _draw_playing_core(self, player, camera, viewport_x=0, aim_owner="P1"):
        self._view_owner = player   # v2.9.17：循环变量覆盖前的真实视口主人
        if not self.game.world or not player:
            return
        # v2.20.1 关键修复（同屏双人 P2 大量东西不渲染）：
        # 分屏时本方法画在**视口 subsurface** 上，坐标已经是视口局部坐标；
        # 旧代码里遗留的一堆 `+ viewport_x`（视口若为右半屏 = 半屏宽）会把
        # 丧尸状态图标、Boss 危险物（含追踪弹）、冰冻区、边界红框等整体推出表面，
        # 表现就是"P2 那边追踪弹/范围圈全都不见了"。
        # 只要当前绘制目标本身是 subsurface，就必须把 viewport_x 归零，
        # 让偏移交给 subsurface 自己承担。
        try:
            if hasattr(self.screen, "get_parent"):
                viewport_x = 0
        except Exception:
            pass

        scale = self.game.scale
        _ui_scale = scale          # v2.9.18：HUD/触控控件永远用原始缩放
        shake_x = camera.shake_x
        shake_y = camera.shake_y
        # v2.9.33：世界→屏幕的唯一口径（含 zoom 缩放与分屏半屏中心）。所有
        # 下游（世界绘制/预瞄/范围圈/命中数字/特效）必须共用这三个值，
        # 否则 zoom != 1 时会各自偏移。
        from renderer_pkg.view_transform import camera_view
        cam_x, cam_y, scale = camera_view(camera, player, scale)
        # v2.9.39：世界缩放必须单独留一份。下面 HUD 段落会把局部变量
        # `scale` 恢复成 _ui_scale，而预瞄/范围圈在 HUD 段落之后绘制，
        # 一旦误用 UI 缩放，zoom<1 时预瞄圈会按「世界坐标 × 1.0」算屏幕位置
        # → 整圈飞到屏幕外（表现就是"范围圈直接消失"）。
        _world_scale = scale

        # v2.9.15：主渲染层读取 camera.zoom（此前只有回放页用了）。
        # v2.9.20：锚点由「玩家旧屏幕位置」改为「本视口中心」。
        # 旧公式保持玩家上一帧位置，分屏时 Camera.follow 的平滑滞后与边界
        # 钳制会让玩家偏离半屏中心，zoom 后偏移被进一步放大 —— 表现为
        # 「多人模式拉远视野，摄像机中心不在玩家上，像绕屏幕中心缩放」。
        # 现在用 camera.width/height（分屏即半屏尺寸）把玩家钉在各自视口中心。
        # 所有下游绘制共用 cam_x/cam_y/scale；HUD 用 _ui_scale 不受影响。

        # 绘制世界
        # v2.5.0 地图边界警示：玩家接近有限地图边缘时屏幕红框+提示（摄像机已 clamp）
        try:
            _wb = getattr(getattr(self.game, 'world', None), 'bounds', None)
            if _wb:
                _lo, _hi = _wb
                _ed = min(player.x - _lo, _hi - player.x, player.y - _lo, _hi - player.y)
                _pd = 420.0
                if _ed < _pd and player.alive:
                    # v2.5.7 修复：分屏时用"当前视口尺寸"而不是整窗尺寸
                    #（此前用 scaled_width/scaled_height → P2 视口红框画到屏幕外，
                    #  文字又按整窗中心 + viewport_x 计算 → P2 永远看不到边界警示）
                    _vw = self.screen.get_width()
                    _vh = self.screen.get_height()
                    _a = int(150 * (1 - max(0.0, _ed) / _pd))
                    _bvs = _sc.overlay("map_bound", (_vw, _vh))
                    if _bvs is None:
                        raise RuntimeError("no overlay")
                    pygame.draw.rect(_bvs, (255, 40, 40, _a), (0, 0, _vw, _vh), max(2, int(5 * scale)))
                    self.screen.blit(_bvs, (0, 0))
                    if _ed < _pd * 0.6:
                        _bt = self.game.font_small.render("地图边界", True, (255, 90, 90))
                        self.screen.blit(_bt, _bt.get_rect(midtop=(_vw // 2, int(30 * scale))))
        except Exception:
            pass
        # 绘制世界（v2.5.1 修复：world 挂载于 game，Renderer 本身无 world 属性）
        _w = getattr(self.game, 'world', None)
        if _w is not None:
            _w.draw(self.screen, cam_x, cam_y, scale, self.game.assets)
        # v2.9.32：制导导弹/核弹的爆炸表现（大火球 + 冲击波 + 蘑菇云）
        try:
            draw_blast_fx(self.screen, self.game, cam_x, cam_y, scale)
        except Exception:
            pass
        # v2.22.9：伤害型冲击波（扩散波前）
        try:
            draw_shockwaves(self.screen, self.game, cam_x, cam_y, scale)
        except Exception:
            pass

        # 绘制可拾取文本资料
        for text_item in self.game.text_items:
            text_item.draw(self.screen, cam_x, cam_y, scale, self.game.assets)

        # 绘制剧情收集物（故事模式）
        if self.game.config.game_mode == GameMode.STORY:
            # v2.0.11 幸存者 NPC（青色标记 + 呼吸光圈）
            npc = getattr(self.game, 'survivor_npc', None)
            if npc and npc.get("active"):
                nix = int((npc["x"] - cam_x) * scale)
                niy = int((npc["y"] - cam_y) * scale)
                np_pulse = math.sin(pygame.time.get_ticks() / 180) * 0.25 + 1.0
                np_size = int(14 * scale * np_pulse)
                np_glow = pygame.Surface((np_size * 4, np_size * 4), pygame.SRCALPHA)
                pygame.draw.circle(np_glow, (120, 220, 255, 70), (np_size * 2, np_size * 2), np_size * 2)
                self.screen.blit(np_glow, (nix - np_size * 2, niy - np_size * 2))
                pygame.draw.circle(self.screen, (120, 220, 255), (nix, niy), np_size, max(1, int(scale)))
                pygame.draw.circle(self.screen, (200, 240, 255), (nix, niy), int(np_size * 0.6))
                pygame.draw.circle(self.screen, (60, 120, 160), (nix, niy), max(1, int(2 * scale)))
                # 头顶"幸存者"标签
                tag = self.game.font.render("幸存者", True, (120, 220, 255))
                self.screen.blit(tag, (nix - tag.get_width() // 2, niy - np_size - int(18 * scale)))

            # v2.7.1 防御：剧情收集物容器在部分模式下可能未初始化（见 game_core 修复），
            # 这里再兜一层 getattr，杜绝 AttributeError 打断整帧渲染。
            for item in getattr(self.game, 'story_fragment_items', []) or []:
                if self.game.is_in_smoke(item["x"], item["y"]):
                    continue
                ix = int((item["x"] - cam_x) * scale)
                iy = int((item["y"] - cam_y) * scale)
                # 脉冲动画
                pulse = math.sin(pygame.time.get_ticks() / 200) * 0.3 + 1.0
                size = int(12 * scale * pulse)
                # 发光效果
                glow_surf = pygame.Surface((size * 4, size * 4), pygame.SRCALPHA)
                pygame.draw.circle(glow_surf, (*GOLD[:3], 60), (size * 2, size * 2), size * 2)
                self.screen.blit(glow_surf, (ix - size * 2, iy - size * 2))
                # 纸张图标
                pygame.draw.rect(self.screen, (240, 230, 200), (ix - size, iy - size, size * 2, size * 2.5))
                pygame.draw.rect(self.screen, GOLD, (ix - size, iy - size, size * 2, size * 2.5), max(1, int(scale)))
                # 文字线条
                for li in range(3):
                    line_y = iy - size + int(4 * scale) + li * int(4 * scale)
                    pygame.draw.line(self.screen, DARK_GRAY,
                                   (ix - size + int(3 * scale), line_y),
                                   (ix + size - int(3 * scale), line_y), max(1, int(scale)))
                # "资料"标签
                label = self.game.font_small.render("资料", True, GOLD)
                self.screen.blit(label, (ix - label.get_width() // 2, iy - size - int(15 * scale)))

        # 绘制经验球
        for orb in self.game.exp_orbs:
            orb.draw(self.screen, cam_x, cam_y, scale)

        # v2.9.12：实体状态图标（流血/燃烧/冰冻/中毒…）渲染在头顶
        try:
            for _e in self.game.enemies:
                _st = getattr(_e, 'status', None)
                if _st is None or not _st.active_states():
                    continue
                _sx = int((_e.x - cam_x) * scale) + viewport_x
                _sy = int((_e.y - cam_y) * scale) - int(getattr(_e, 'size', 16) * scale) - 14
                self.game.draw_status_icons(self.screen, _sx, _sy, _e,
                                            self.game.font_small, scale)
        except Exception:
            pass

        # v2.9.11：近战普攻**前摇预警范围** —— 给主动格挡留反应窗口。
        # 扇形朝向锁定目标，颜色随前摇由黄渐变到红，外圈描边 + 顶部进度弧。
        # 全程直接往主屏幕画，不创建 Surface（避免多僵尸时逐帧分配拖慢帧率）。
        try:
            for _e in self.game.enemies:
                _ms = getattr(_e, 'melee_state', 'idle')
                if _ms not in ('windup', 'impact'):
                    continue
                # v2.9.12：分屏时加上 viewport_x，否则 P2 视口的预警
                # 扇形会画到左半屏（看起来像"方向/位置全反了"）。
                _ex = int((_e.x - cam_x) * scale) + viewport_x
                _ey = int((_e.y - cam_y) * scale)
                _r = int((getattr(_e, 'melee_warn_radius', 0) or 0) * scale)
                if _r <= 0:
                    continue
                if (_ex < -_r or _ey < -_r
                        or _ex > self.screen.get_width() + _r
                        or _ey > self.screen.get_height() + _r):
                    continue
                _prog = 1.0 if _ms == 'impact' else float(
                    getattr(_e, 'melee_warn_progress', 0.0) or 0.0)
                _col = (255, max(0, int(210 - 165 * _prog)),
                        max(0, int(60 - 45 * _prog)))
                _mid = math.radians(float(getattr(_e, 'melee_warn_angle', 0)))
                _a0, _a1 = _mid - math.radians(65), _mid + math.radians(65)
                _pts = [(_ex, _ey)]
                for _i in range(15):
                    _a = _a0 + (_a1 - _a0) * _i / 14
                    _pts.append((_ex + math.cos(_a) * _r,
                                 _ey + math.sin(_a) * _r))
                # 暗色填充 + 亮色描边（不使用 alpha，免去 Surface）
                pygame.draw.polygon(
                    self.screen,
                    (int(40 + 60 * _prog), int(34 - 20 * _prog), 18), _pts)
                pygame.draw.polygon(self.screen, _col, _pts,
                                    max(1, int(2 * scale)))
                pygame.draw.arc(
                    self.screen, (255, 255, 150),
                    pygame.Rect(_ex - _r, _ey - _r, _r * 2, _r * 2),
                    -math.pi / 2, -math.pi / 2 + math.pi * 2 * _prog,
                    max(1, int(3 * scale)))
                if _ms == 'impact':
                    pygame.draw.circle(
                        self.screen, (255, 240, 240), (_ex, _ey),
                        max(2, int(getattr(_e, 'size', 12) * scale)),
                        max(1, int(3 * scale)))
        except Exception:
            pass

        # 绘制敌人特殊攻击前摇预警（在敌人下方）
        try:
            _wu_vw = float(self.screen.get_width())
            _wu_vh = float(self.screen.get_height())
        except Exception:
            _wu_vw = _wu_vh = 0.0
        for enemy in self.game.enemies:
            if getattr(enemy, "special_windup_timer", 0) > 0 and getattr(enemy, "special_windup_radius", 0) > 0:
                ex = int((enemy.x - cam_x) * scale)
                ey = int((enemy.y - cam_y) * scale)
                r = int(enemy.special_windup_radius * scale)
                # v2.22.11 性能：离屏预警不建 Surface、不绘制（分屏每视口各扫一遍）
                if _wu_vw > 0 and (ex + r < -40 or ex - r > _wu_vw + 40
                                   or ey + r < -40 or ey - r > _wu_vh + 40):
                    continue
                # 前摇进度（0到1，越接近1越危险）
                windup_config = getattr(enemy, "_get_windup_config", lambda x: None)(enemy.special_windup_type)
                total_duration = windup_config["duration"] if windup_config else 1.0
                progress = 1.0 - (enemy.special_windup_timer / total_duration)
                # 绘制半透明红色预警圆圈
                warning_surface = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                alpha = int(80 + 100 * progress)  # 透明度随进度增加
                pygame.draw.circle(warning_surface, (255, 50, 50, alpha), (r, r), r)
                pygame.draw.circle(warning_surface, (255, 100, 100, 200), (r, r), r, max(2, int(3 * scale)))
                self.screen.blit(warning_surface, (ex - r, ey - r))
                # 绘制前摇进度条
                bar_width = int(40 * scale)
                bar_height = int(4 * scale)
                bar_x = ex - bar_width // 2
                bar_y = ey - r - int(15 * scale)
                pygame.draw.rect(self.screen, (50, 50, 50), (bar_x, bar_y, bar_width, bar_height))
                pygame.draw.rect(self.screen, (255, 100, 100), (bar_x, bar_y, int(bar_width * progress), bar_height))

        # 绘制敌人
        _vw, _vh = self.screen.get_width(), self.screen.get_height()
        for enemy in self.game.enemies:
            # v2.12.0 性能：屏幕外剔除。尸潮时 90% 僵尸在视口外，
            # 旧版仍然逐个走完整 Enemy.draw（贴图/血条/状态图标），
            # 地狱模式同屏几百只时纯属白烧 GPU/CPU。
            try:
                _ex = (enemy.x - cam_x) * scale
                _ey = (enemy.y - cam_y) * scale
                _m = max(80.0, float(getattr(enemy, "size", 16) or 16) * scale * 4.0)
                if _ex < -_m or _ex > _vw + _m or _ey < -_m or _ey > _vh + _m:
                    continue
            except Exception:
                pass
            # v2.9.34：烟雾中的敌人完全不可见（不渲染本体/血条/前摇）
            try:
                if self.game.is_in_smoke(enemy.x, enemy.y):
                    continue
            except Exception:
                pass
            # v2.4.0 boss 软性限制圈渲染（淡红圈，提示 boss 活动范围）
            _z = getattr(enemy, 'boss_zone', None)
            if _z and getattr(enemy, 'is_boss', False):
                _ex = int((_z[0] - cam_x) * scale)
                _ey = int((_z[1] - cam_y) * scale)
                _er = int(_z[2] * scale)
                if -_er < _ex < self.screen.get_width() + _er and -_er < _ey < self.screen.get_height() + _er:
                    _zs = pygame.Surface((_er * 2, _er * 2), pygame.SRCALPHA)
                    pygame.draw.circle(_zs, (220, 40, 40, 28), (_er, _er), _er, max(2, int(3 * scale)))
                    pygame.draw.circle(_zs, (220, 60, 60, 40), (_er, _er), _er, 1)
                    self.screen.blit(_zs, (_ex - _er, _ey - _er))
            # v2.9.18：统一走 Enemy.draw 的原生贴图分支（assets 已注册
            # 全部图鉴条目），不再叠加第二套画风不符的程序化贴图。
            enemy.draw(self.screen, cam_x, cam_y, self.game.font, scale, self.game.assets,
                       getattr(player, 'x', None), getattr(player, 'y', None))
            # 技能前摇预警：释放带前摇的技能时显示警示（红色闪烁圈+危险标记）
            if (getattr(enemy, 'boss_is_executing', False)
                    or getattr(enemy, 'skill_windup', 0) > 0
                    or getattr(enemy, 'skill_telegraph', 0) > 0
                    or getattr(enemy, 'special_windup_timer', 0) > 0):
                self._draw_skill_warning(enemy, cam_x, cam_y, scale)
            # v2.22.7-internal5：沉睡使徒（血量归 0 待复苏）——蓝色护罩 + 沉睡字样
            if getattr(enemy, "apostle_sleeping", False):
                try:
                    _px = int((enemy.x - cam_x) * scale)
                    _py = int((enemy.y - cam_y) * scale)
                    _r = int((getattr(enemy, "size", 26) + 12) * scale)
                    _ov = pygame.Surface((_r * 2 + 8, _r * 2 + 8), pygame.SRCALPHA)
                    pygame.draw.circle(_ov, (120, 150, 255, 72), (_r + 4, _r + 4), _r)
                    pygame.draw.circle(_ov, (175, 200, 255, 210),
                                       (_r + 4, _r + 4), _r, max(2, int(2 * scale)))
                    self.screen.blit(_ov, (_px - _r - 4, _py - _r - 4))
                    _zt = self.game.font_small.render("沉睡 Zzz", True, (200, 218, 255))
                    self.screen.blit(_zt, _zt.get_rect(
                        center=(_px, _py - _r - int(12 * scale))))
                except Exception:
                    pass

        # v2.5.5 PvP 被勾玩家 打断绳索 QTE（0.8s：单击绳索对称轴扇形即打断；绳索线 + 扇形提示 + 倒计时 + 成败反馈）
        try:
            _is_grappled = bool(getattr(player, 'grappled', False))
            _q_succ = getattr(player, 'qte_success_timer', 0.0)
            _q_fail = getattr(player, 'qte_fail_timer', 0.0)
            _q_flash = getattr(player, 'qte_hit_flash', 0.0)
            # v2.5.7 修复：分屏时用"当前视口"坐标（此前按整窗中心 + viewport_x 算，
            #   边缘红框又 blit 到 viewport_x → P2 视口里整块画到屏幕外，看不到被勾提示）
            _cx = self.screen.get_width() // 2
            # 被勾住：屏幕边缘红色脉冲（紧迫感）
            if _is_grappled:
                _pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() * 0.02)
                _ew = int(10 * scale * (0.6 + 0.4 * _pulse))
                _vw2 = self.screen.get_width()   # 分屏：边缘框限本视口
                _vh2 = self.screen.get_height()
                _edge = _sc.overlay("grapple_edge", (_vw2, _vh2))
                if _edge is None:
                    raise RuntimeError("no overlay")
                _ea = int(70 + 50 * _pulse)
                pygame.draw.rect(_edge, (220, 30, 30, _ea), (0, 0, _edge.get_width(), _ew))
                pygame.draw.rect(_edge, (220, 30, 30, _ea), (0, _edge.get_height() - _ew, _edge.get_width(), _ew))
                pygame.draw.rect(_edge, (220, 30, 30, _ea), (0, 0, _ew, _edge.get_height()))
                pygame.draw.rect(_edge, (220, 30, 30, _ea), (_edge.get_width() - _ew, 0, _ew, _edge.get_height()))
                self.screen.blit(_edge, (0, 0))
                # 绳索线（从钩爪源画到被勾玩家）
                try:
                    _rf = getattr(player, 'qte_rope_from', None)
                    _rt = getattr(player, 'qte_rope_to', None)
                    if _rf and _rt:
                        _l1 = (int((_rf[0] - cam_x) * scale), int((_rf[1] - cam_y) * scale))
                        _l2 = (int((_rt[0] - cam_x) * scale), int((_rt[1] - cam_y) * scale))
                        from renderer_pkg import hook_art
                        hook_art.draw_hook(self.screen, _l1[0], _l1[1], _l2[0], _l2[1],
                                           scale=scale, taut=True, size=11.0)
                except Exception:
                    pass
            # 成功/失败提示
            if _q_succ > 0:
                _st = self.game.font.render("绳索已打断！", True, (80, 255, 120))
                self.screen.blit(_st, _st.get_rect(center=(_cx, int(150 * scale))))
            elif _q_fail > 0 and not _is_grappled:
                _ft = self.game.font.render("被捕获！", True, (255, 90, 90))
                self.screen.blit(_ft, _ft.get_rect(center=(_cx, int(150 * scale))))
            # 主 QTE 指示器
            if _is_grappled:
                _qw = max(0.0, getattr(player, 'qte_window', 0.0))
                # v2.6.5 修复：恢复0.8s反应时间
                _qte_max_time = 0.8  # 与 gear.py 中的 qte_window 初始值一致
                _ratio = min(1.0, _qw / _qte_max_time)
                _cy = int(190 * scale)
                _R = int(46 * scale)
                # 环形倒计时（剩余 0.8s，红色越少越急）
                _ring_c = (255, 200, 60) if _ratio > 0.35 else (255, 70, 70)
                _seg = max(0, min(360, int((1.0 - _ratio) * 360)))
                for _a in range(_seg):
                    _rad = math.radians(-90 + _a)
                    _px = _cx + int(math.cos(_rad) * _R)
                    _py = _cy + int(math.sin(_rad) * _R)
                    pygame.draw.circle(self.screen, _ring_c, (_px, _py), max(2, int(3 * scale)))
                pygame.draw.circle(self.screen, (50, 50, 60), (_cx, _cy), _R, max(1, int(scale)))
                # 扇形提示：顶点在被勾玩家屏幕位，以绳索方向为对称轴，半角80°、半径160（世界→屏幕）
                try:
                    _rf = getattr(player, 'qte_rope_from', None)
                    if _rf:
                        _base = math.atan2(_rf[1] - player.y, _rf[0] - player.x)
                        _apex = (int((player.x - cam_x) * scale), int((player.y - cam_y) * scale))
                        _rpx = 160 * scale
                        _p1 = (_apex[0] + int(math.cos(_base - math.radians(80)) * _rpx),
                               _apex[1] + int(math.sin(_base - math.radians(80)) * _rpx))
                        _p2 = (_apex[0] + int(math.cos(_base + math.radians(80)) * _rpx),
                               _apex[1] + int(math.sin(_base + math.radians(80)) * _rpx))
                        _fan = pygame.Surface((self.game.scaled_width, self.game.scaled_height), pygame.SRCALPHA)
                        _alpha = int(50 + 30 * _pulse)
                        pygame.draw.polygon(_fan, (120, 230, 255, _alpha), [_apex, _p1, _p2])
                        pygame.draw.line(_fan, (160, 240, 255), _apex, _p1, max(1, int(scale)))
                        pygame.draw.line(_fan, (160, 240, 255), _apex, _p2, max(1, int(scale)))
                        self.screen.blit(_fan, (0, 0))
                except Exception:
                    pass
                # 命中/打断闪光（单击瞬间扩散环）
                if _q_flash > 0.12:
                    _frad = _R + int((0.18 - _q_flash) / 0.18 * 60 * scale)
                    pygame.draw.circle(self.screen, (255, 255, 255),
                                       (_cx, _cy), _frad, max(1, int(2 * scale)))
                    try:
                        self.game.assets.play_sound("ui_click")
                    except Exception:
                        pass
                # 提示文字
                _qt = self.game.font.render("被钩爪命中！点击绳索打断", True, (255, 220, 60))
                self.screen.blit(_qt, _qt.get_rect(center=(_cx, _cy + _R + int(30 * scale))))
                # v2.6.3 修复：显示实际的 QTE 剩余时间（而非固定的 0.8s）
                _qc = self.game.font_small.render(f"{_qw:.1f}s", True, (230, 230, 230))
                self.screen.blit(_qc, _qc.get_rect(center=(_cx, _cy)))
        except Exception:
            pass
        # v2.5.5 AWM 蓄力弹道预览：蓄力期间画瞄准线（从玩家指向蓄力角，长度=武器射程 clamp）
        # v2.5.6：角度随摇杆/鼠标实时更新（不再卡死在按下瞬间的角度），轨道炮同样适用
        try:
            _awm_saved = getattr(player, "_awm_saved", None)
            if _awm_saved is not None:
                _awm_w = player.get_current_weapon() if hasattr(player, 'get_current_weapon') else None
                _awm_rng = int(getattr(_awm_w, 'range', 800) if _awm_w else 800)
                _awm_col = getattr(_awm_w, 'color', (140, 255, 140)) if _awm_w else (140, 255, 140)
                _awm_ex = player.x + math.cos(_awm_saved) * _awm_rng
                _awm_ey = player.y + math.sin(_awm_saved) * _awm_rng
                _p1 = (int((player.x - cam_x) * scale), int((player.y - cam_y) * scale))
                _p2 = (int((_awm_ex - cam_x) * scale), int((_awm_ey - cam_y) * scale))
                _lw = max(1, int(2 * scale))
                # 外发光 + 实线 + 端点（激光类武器用亮紫色，其余绿色）
                pygame.draw.line(self.screen, (*_awm_col[:3], 90), _p1, _p2, _lw * 3)
                pygame.draw.line(self.screen, _awm_col[:3], _p1, _p2, _lw)
                pygame.draw.circle(self.screen, _awm_col[:3], _p2, max(3, int(5 * scale)))
                pygame.draw.circle(self.screen, WHITE, _p2, max(2, int(3 * scale)))
        except Exception:
            pass
        # 绘制玩家（v2.5.4 多人：N 人全部绘制，彼此可见 + 头顶血条/阵营/倒地倒计时）
        if self.game.is_multiplayer_active():
            try:
                _mp_players = [pp for pp in self.game._all_players() if pp is not None]
            except Exception:
                _mp_players = [pp for pp in (self.game.player, self.game.player2) if pp is not None]
            for p in _mp_players:
                if p is None:
                    continue
                # v2.9.34：烟雾里的玩家对所有人不可见（多人也不渲染）
                try:
                    if self.game.is_in_smoke(p.x, p.y):
                        continue
                except Exception:
                    pass
                # v2.19.4：真隐身 —— 敌方视口里草丛/折光/烟雾中的玩家
                # **完全不渲染**（本体、名字、血条、倒地标记一起不画）。
                # 旧版只有 _draw_cloaked_player / _draw_bush_occupants 做了阵营
                # 判断，主绘制路径照样 player.draw() 画本体，所以对手永远看得见
                # 一个"完整的人"（用户连续四轮反馈"还是能看到"的真根因）。
                try:
                    if p is not getattr(self, '_view_owner', None):
                        if not self.game._player_visible_to(p, getattr(self, '_view_owner', None)):
                            continue
                except Exception:
                    pass
                # v2.2.0 载具：优先绘制载具（玩家在载具内）
                _veh = getattr(p, 'vehicle', None)
                if _veh is not None and getattr(_veh, 'alive', False):
                    _veh.draw(self.screen, cam_x, cam_y, scale)
                    # v2.5.4 载具头顶血条
                    try:
                        _vh = getattr(_veh, 'hp', 0)
                        _vmax = max(1, getattr(_veh, 'max_hp', 1))
                        _vpx = int((_veh.x - cam_x) * scale)
                        _vpy = int((_veh.y - cam_y) * scale) - int(26 * scale)
                        _vwid = max(30, int(46 * scale))
                        pygame.draw.rect(self.screen, (30, 30, 40), (_vpx - _vwid // 2, _vpy, _vwid, int(5 * scale)))
                        pygame.draw.rect(self.screen, (255, 160, 60), (_vpx - _vwid // 2, _vpy, int(_vwid * max(0, _vh) / _vmax), int(5 * scale)))
                    except Exception:
                        pass
                    # v2.2.3 载具期间仍渲染钩爪线（riot_gear.draw 独立于玩家绘制）
                    # v2.8.7：own_view=False —— 别人的视口里只画已发射的绳索，
                    # 不画瞄准中的预瞄线/锁定圈（否则等于泄露自己的瞄准意图）
                    try:
                        p.riot_gear.draw(self.screen, p.x, p.y, cam_x, cam_y, scale,
                                         own_view=(p is self._view_owner))
                    except Exception:
                        pass
                else:
                    # v2.8.7：别人视口 → 不画本玩家的钩爪预瞄/锁定圈
                    # v2.9.11 修复：此前对**所有**玩家一律 own_view=False，
                    # 连本视口主人自己也被当成"别人的视口"，于是 P1/P2
                    # 的钩爪预瞄线与锁定圈在多人模式里全都不画。
                    p.draw(self.screen, cam_x, cam_y, self.game.font, scale,
                           own_view=(p is self._view_owner))
                draw_frozen_overlay(self.screen, p, cam_x, cam_y, scale)
                # v2.5.4 头顶状态：血条 + 名字/阵营色（PvP 敌方红、队友绿）
                try:
                    _px = int((p.x - cam_x) * scale)
                    _py = int((p.y - cam_y) * scale)
                    _tname = (getattr(p, 'name', None) or getattr(p, 'nickname', None)
                              or getattr(p, 'nick', None) or "")
                    _tid = getattr(p, 'team_id', 0)
                    _same = (_tid == getattr(player, 'team_id', 0)) or (not getattr(self.game.config, 'pvp_enabled', False))
                    _tcol = (120, 240, 120) if _same else (250, 90, 90)
                    _hp = max(0, getattr(p, 'hp', 0))
                    _hpm = max(1, getattr(p, 'max_hp', 1))
                    _wid = max(28, int(42 * scale))
                    _ty = _py - int(26 * scale)
                    # 名字（同阵营绿 / 敌对红）
                    if _tname:
                        _nt = self.game.font_small.render(_tname[:8], True, _tcol)
                        self.screen.blit(_nt, (_px - _nt.get_width() // 2, _ty - int(13 * scale)))
                    # 血条
                    pygame.draw.rect(self.screen, (30, 30, 40), (_px - _wid // 2, _ty, _wid, int(4 * scale)))
                    pygame.draw.rect(self.screen, (80, 220, 100) if _same else (240, 70, 70),
                                    (_px - _wid // 2, _ty, int(_wid * _hp / _hpm), int(4 * scale)))
                    # 倒地/濒死：阶段标签 + 剩余倒计时 + 救援进度
                    if getattr(p, 'downed', False):
                        _b2 = bool(getattr(p, 'bleedout', False))
                        _cmax2 = 60.0 if _b2 else 30.0
                        _ct2 = float(getattr(p, 'bleedout_timer', 0.0) if _b2
                                     else getattr(p, 'downed_timer', 0.0) or 0.0)
                        _left2 = max(0.0, _cmax2 - _ct2)
                        dtag = self.game.font_small.render(
                            "濒死" if _b2 else "倒地", True,
                            (255, 120, 120) if _b2 else (240, 230, 120))
                        self.screen.blit(dtag, (_px - dtag.get_width() // 2, _ty - int(22 * scale)))
                        _dtt = self.game.font_small.render(f"{_left2:.0f}s", True, (255, 150, 120) if _b2 else (240, 200, 90))
                        self.screen.blit(_dtt, (_px + _wid // 2 + 2, _ty - int(22 * scale)))
                        _rp = max(0.0, min(1.0, getattr(p, 'rescue_progress', 0) / 2.5))
                        pygame.draw.rect(self.screen, (90, 80, 30), (_px - _wid // 2, _ty + int(5 * scale), _wid, int(4 * scale)))
                        pygame.draw.rect(self.screen, (240, 220, 80), (_px - _wid // 2, _ty + int(5 * scale), int(_wid * _rp), int(4 * scale)))
                except Exception:
                    pass
        else:
            _veh = getattr(player, 'vehicle', None)
            if _veh is not None and getattr(_veh, 'alive', False):
                _veh.draw(self.screen, cam_x, cam_y, scale)
                # v2.2.3 载具期间仍渲染钩爪线
                try:
                    player.riot_gear.draw(self.screen, player.x, player.y, cam_x, cam_y, scale)
                except Exception:
                    pass
            else:
                # v2.18.0：折光迷彩 —— 只折光；v2.19.0：对敌阵营玩家不再"完全隐身"
                if float(getattr(player, "optical_cloak_timer", 0.0) or 0.0) > 0.0:
                    self._draw_cloaked_player(player, cam_x, cam_y, scale)
                else:
                    player.draw(self.screen, cam_x, cam_y, self.game.font, scale)
                draw_frozen_overlay(self.screen, player, cam_x, cam_y, scale)
                # v2.9.18：格挡特效统一在函数末尾按「本视口主人」画一次。
                # 旧版在遍历所有玩家的循环里对每个人都画，循环变量还
                # 覆盖了函数参数 player → 自己的弧漏画、别人的弧串屏。

        # v2.10.7：能量镜面护盾的世界层可视化（护盾圈 + 数值）。
        # 放在玩家绘制之后：穹顶是半透明覆盖层，画在角色身上才像"罩着"他。
        try:
            self._draw_mirror_shields(cam_x, cam_y, scale)
        except Exception:
            pass
        # v2.14.0：弧形壁垒与远火炮弹（世界层）
        try:
            self._draw_arc_barriers(cam_x, cam_y, scale)
            self._draw_artillery_shells(cam_x, cam_y, scale)
            self._draw_parked_vehicles(cam_x, cam_y, scale)
            self._draw_medic_pods(cam_x, cam_y, scale)
        except Exception:
            pass


        # v2.10.9：同屏双人阵亡过渡（死亡点冲击环 + 光柱 + 名字）
        try:
            self._draw_player_death_fx(cam_x, cam_y, scale)
        except Exception:
            pass

        # v2.9.17：格挡世界层特效在多人分屏下只画本视口主人。
        # 旧版在"遍历所有玩家"的循环里对每个人都调 draw_block_fx，
        # 且循环变量覆盖了函数参数 player，导致 P2 的格挡弧画到 P1 视口、
        # 自己的弧反而看不见（"有格挡效果但没渲染"）。
        try:
            _own = self._view_owner if hasattr(self, '_view_owner') else player
            self.game.draw_block_fx(self.screen, _own, cam_x, cam_y,
                                    scale, viewport_x, self.game.font_small)
        except Exception:
            pass

        # v2.5.0/v2.5.4 玩家冰冻冰块渲染：冻结时覆盖淡蓝冰块（多人 N 人全覆盖）
        # v2.9.20 **根因**：旧版这里写 `for player in _ice_players:`，把
        # `_draw_playing_core(player, ...)` 的**视口主人参数覆盖成列表最后一个
        # 玩家**。于是 P1 视口后续所有 `player` 判定（蓄力扇形、钩爪 own_view、
        # 预瞄线）用的都是 P2 —— 表现就是「P2 预瞄线在 P1 渲染」「P1/P2
        # 渲染不同步」。循环变量改名，并在循环后显式恢复视口主人。
        try:
            _ice_players = [q for q in self.game._all_players() if q is not None]
        except Exception:
            _ice_players = [player]
        for _ice_p in _ice_players:
            if getattr(_ice_p, 'buff_manager', None) is not None and _ice_p.buff_manager.is_frozen() and getattr(_ice_p, 'alive', True):
                _ppx = int((_ice_p.x - cam_x) * scale)
                _ppy = int((_ice_p.y - cam_y) * scale)
                _ir = max(18, int(getattr(_ice_p, 'radius', 20) * scale * 1.4))
                _ice = pygame.Surface((_ir * 2 + 8, _ir * 2 + 8), pygame.SRCALPHA)
                _cx = _cy = _ir + 4
                _pts = [(_cx - _ir, _cy), (_cx - int(_ir * 0.5), _cy - _ir),
                        (_cx + int(_ir * 0.5), _cy - _ir), (_cx + _ir, _cy),
                        (_cx + int(_ir * 0.5), _cy + _ir), (_cx - int(_ir * 0.5), _cy + _ir)]
                pygame.draw.polygon(_ice, (150, 210, 255, 110), _pts)
                pygame.draw.polygon(_ice, (220, 245, 255, 190), _pts, max(1, int(2 * scale)))
                pygame.draw.line(_ice, (230, 250, 255, 220), (_cx, _cy - _ir + 2), (_cx, _cy + _ir - 2), max(1, int(1 * scale)))
                pygame.draw.line(_ice, (230, 250, 255, 220), (_cx - _ir + 2, _cy), (_cx + _ir - 2, _cy), max(1, int(1 * scale)))
                self.screen.blit(_ice, (_ppx - _cx, _ppy - _cy))

        player = self._view_owner   # v2.9.20：恢复真实视口主人

        # v2.5.1 阵营载具乘坐提示：乘客"长按下车" / 附近候选"技能按钮上车"
        try:
            if self.game.is_multiplayer_active():
                for _ip in _ice_players:
                    _ihint = None
                    if getattr(_ip, 'riding_vehicle', None) is not None and getattr(_ip.riding_vehicle, 'alive', False):
                        _ihint = "长按技能按钮下车"
                    else:
                        _bc = self.game._find_board_candidate(_ip)
                        if _bc is not None:
                            _ihint = "技能按钮上车"
                    if _ihint:
                        _hx = int((_ip.x - cam_x) * scale)
                        _hy = int((_ip.y - cam_y) * scale) - int(34 * scale)
                        _ht = self.game.font_small.render(_ihint, True, (120, 220, 255))
                        _hb = _ht.get_rect(center=(_hx, _hy))
                        _bg = pygame.Surface((_ht.get_width() + 8, _ht.get_height() + 4), pygame.SRCALPHA)
                        _bg.fill((0, 30, 60, 170))
                        self.screen.blit(_bg, (_hb.x - 4, _hb.y - 2))
                        self.screen.blit(_ht, _hb)
        except Exception:
            pass

        # v2.9.12：近战「多段连斩 + 剑气」统一渲染（自带生命周期，
        # 不再依赖 melee_attack_active 单帧标记，收势也能完整播完）
        try:
            self.game.melee_fx.draw(self.screen, cam_x, cam_y, scale,
                                    viewport_x, self.game.font_small)
        except Exception:
            pass

        # 绘制投射物（v2.9.34：烟雾内的弹道同样不可见）
        for proj in self.game.projectiles:
            if self.game.is_in_smoke(getattr(proj, 'x', 0), getattr(proj, 'y', 0)):
                continue
            _pd = getattr(proj, "draw", None)
            if _pd is not None:
                _pd(self.screen, cam_x, cam_y, scale)

        for proj in self.game.enemy_projectiles:
            if self.game.is_in_smoke(getattr(proj, 'x', 0), getattr(proj, 'y', 0)):
                continue
            _pd = getattr(proj, "draw", None)
            if _pd is not None:
                _pd(self.screen, cam_x, cam_y, scale)

        # v2.11.0：镜面反射光线要画在光束/弹丸之上，否则会被轨道炮的白色亮芯
        # 整段盖住，实机看起来"根本没有反射"。
        try:
            self._draw_mirror_rays(cam_x, cam_y, scale)
        except Exception:
            pass

        # 绘制烟雾区域
        if hasattr(self.game, 'smoke_zones'):
            for zone in self.game.smoke_zones:
                px = int((zone["x"] - cam_x) * scale)
                py = int((zone["y"] - cam_y) * scale)
                r = int(zone["radius"] * scale)
                # v2.9.34：烟雾要能真正遮住实体，浓度随扩散加深
                alpha = int(min(235, 165 + 10 * max(0.0, float(zone.get("timer", 0)))))
                smoke_surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(smoke_surf, (120, 120, 120, alpha), (r, r), r)
                self.screen.blit(smoke_surf, (px - r, py - r))

        # 绘制手雷
        if hasattr(self.game, 'grenades'):
            for grenade in self.game.grenades:
                # 手雷飞行轨迹
                progress = 1 - grenade["timer"] / 1.5
                _gx = grenade["x"] + (grenade["target_x"] - grenade["x"]) * progress
                _gy = grenade["y"] + (grenade["target_y"] - grenade["y"]) * progress
                if self.game.is_in_smoke(_gx, _gy):
                    continue
                gx = grenade["x"] + (grenade["target_x"] - grenade["x"]) * progress
                gy = grenade["y"] + (grenade["target_y"] - grenade["y"]) * progress
                px = int((gx - cam_x) * scale)
                py = int((gy - cam_y) * scale)
                # 闪烁警告
                flash = abs(math.sin(pygame.time.get_ticks() / 100))
                color = (255, int(100 * flash), 0)
                pygame.draw.circle(self.screen, color, (px, py), max(3, int(6 * scale)))
                # 目标标记
                tpx = int((grenade["target_x"] - cam_x) * scale)
                tpy = int((grenade["target_y"] - cam_y) * scale)
                pygame.draw.circle(self.screen, (255, 50, 50, 100), (tpx, tpy), int(grenade["radius"] * scale), max(1, int(2 * scale)))

        # 绘制玩家投掷物（飞行中）
        if hasattr(self.game, 'grenades_in_flight'):
            for g in self.game.grenades_in_flight:
                if self.game.is_in_smoke(g["x"], g["y"]):
                    continue
                px = int((g["x"] - cam_x) * scale)
                py = int((g["y"] - cam_y) * scale)
                color = FIRE_ORANGE if g["type"] == "incendiary" else (SMOKE_GRAY if g["type"] == "smoke" else (CYAN if g["type"] == "emp" else ORANGE))
                pygame.draw.circle(self.screen, color, (px, py), max(3, int(7 * scale)))
                # 目标标记
                tpx = int((g["target_x"] - cam_x) * scale)
                tpy = int((g["target_y"] - cam_y) * scale)
                pygame.draw.circle(self.screen, color + (80,), (tpx, tpy), int(30 * scale), max(1, int(2 * scale)))
        
        # 绘制怪物投掷物
        if hasattr(self.game, 'enemy_throwables'):
            for g in self.game.enemy_throwables:
                if self.game.is_in_smoke(g["x"], g["y"]):
                    continue
                px = int((g["x"] - cam_x) * scale)
                py = int((g["y"] - cam_y) * scale) - int(g.get("height", 0) * scale)
                if g["type"] == "fire":
                    color = FIRE_ORANGE
                elif g["type"] == "acid":
                    color = POISON_GREEN
                elif g["type"] == "curse":
                    color = PURPLE
                else:
                    color = GRAY
                pygame.draw.circle(self.screen, color, (px, py), max(4, int(8 * scale)))
                pygame.draw.circle(self.screen, WHITE, (px, py), max(2, int(3 * scale)))
                # 阴影
                shadow_y = int((g["y"] - cam_y) * scale)
                pygame.draw.circle(self.screen, (0, 0, 0, 100), (px, shadow_y), max(3, int(5 * scale)))
                # 目标标记
                tpx = int((g["target_x"] - cam_x) * scale)
                tpy = int((g["target_y"] - cam_y) * scale)
                pygame.draw.circle(self.screen, color + (100,), (tpx, tpy), int(25 * scale), max(1, int(2 * scale)))

        # v2.20.0：黑洞/引力小球（画在燃烧区之前 → 实体仍在其上方可见）
        try:
            self._draw_black_holes(cam_x, cam_y, scale)
        except Exception:
            pass
        # 绘制燃烧区域
        self._draw_fire_zones(cam_x, cam_y, scale)
        self._draw_frost_zones(cam_x, cam_y, scale, viewport_x)

        # 核辐射区域（在烟雾之前，避免被遮住）
        self._draw_radiation_zones(cam_x, cam_y, scale)
        # 绘制烟雾区域
        self._draw_smoke_zones(cam_x, cam_y, scale)

        # v2.17.0：地雷（地面器械）→ 草层（盖住藏在里面的人）→ 噪音波纹
        self._draw_mines(cam_x, cam_y, scale)
        try:
            if getattr(self.game, "world", None) is not None:
                self.game.world.draw_bushes(self.screen, cam_x, cam_y, scale)
        except Exception:
            pass
        # v2.19.0：草丛只对感染者隐身 —— 草里的人影要能被（尤其是敌方）玩家看见
        try:
            self._draw_bush_occupants(cam_x, cam_y, scale)
        except Exception:
            pass
        self._draw_noise_rings(cam_x, cam_y, scale)

        # v2.5.7 PvP 毒圈：圈外毒雾遮罩（画在世界之上、实体之下）
        self._draw_pvp_zone_fill(cam_x, cam_y, scale)

        # 绘制空袭飞机
        self._draw_airstrike_planes(cam_x, cam_y, scale)
        self._draw_guided_missiles(cam_x, cam_y, scale, viewer=player)
        self._draw_ads_tracers(cam_x, cam_y, scale)

        # 绘制自动炮塔
        self._draw_turrets(cam_x, cam_y, scale)

        # 绘制粒子
        self.game.particles.draw(self.screen, cam_x, cam_y, scale)
        # v2.15.0：声呐波 / 游隼蜂群 / 猎隼巡航弹
        self._draw_v215_entities(cam_x, cam_y, scale)

        # v2.8.8 蓄力武器的散布扇形（按住开火键时显示，随蓄力收敛）
        try:
            # v2.9.15：必须"正在按住蓄力"才画。旧版只看 _charge_spread，
            # 松开/开火后该字段残留就会永久显示，甚至下一次射击后仍卡住。
            # v2.9.17：P1 在触控/键控下 _awm_saved 可能没被赋值，
            # 但蓄力收敛已经在跑（_charge_spread 有值）→ 扇形不该消失。
            # 只要"蓄力进行中"就画，松开后 _charge_spread 会被清空。
            _owner = getattr(self, '_view_owner', None) or player
            _charge_on = (getattr(_owner, '_awm_saved', None) is not None
                          or getattr(_owner, '_charge_active', False))
            # v2.12.0：瞄准摇杆按住时，所有武器都显示预瞄扇形（不只是蓄力枪）
            _aim_on = bool(getattr(_owner, 'aiming', False))
            _has_fan = ((_aim_on and getattr(_owner, 'aim_fan_half', 0) > 0)
                        or (_charge_on and getattr(_owner, '_charge_spread', None) is not None))
            if (_has_fan
                    and getattr(_owner, 'downed', False) is False):
                self._aim_fan_active = _aim_on
                # 只画本视口主人的扇形；别人的蓄力状态绝不在本视口出现
                # v2.12.1：扇形用"去掉镜头震动"的相机坐标绘制，
                # 连续开火时弧线不会跟着每一发抖动；震动本身仍保留在世界上。
                draw_charge_spread_fan(self, _owner,
                                       cam_x + shake_x, cam_y + shake_y,
                                       scale, viewport_x=viewport_x)
        except Exception:
            pass
        # v2.8.8 子弹破空曳光（高速弹丸/轨道炮）
        try:
            draw_bullet_tracers(self, cam_x, cam_y, scale)
        except Exception:
            pass

        # 绘制伤害数字
        # v2.8.7：列表中可能混入 None / 无 draw 的对象（第三方 Mod 通过
        # spawn_damage_number 注入时 import 失败会塞进 None），
        # 此前直接 dn.draw() → AttributeError 打断整帧渲染，表现为"游戏卡死报错"。
        # 这里做防御：跳过不可用元素，并在遍历后顺手清理，避免列表无限增长。
        _bad = False
        # v2.9.4：None 混入会直接崩整帧（AttributeError: 'NoneType' has no
        # attribute 'draw'）。来源包括 Mod API spawn_damage_number 导入失败、
        # 以及部分旧存档兜底。这里统一过滤并就地清理。
        _dn_list = getattr(self.game, 'damage_numbers', None) or []
        if any(_d is None for _d in _dn_list):
            self.game.damage_numbers = [_d for _d in _dn_list if _d is not None]
            _dn_list = self.game.damage_numbers
        # v2.22.11 性能：飘字按视口裁剪，离屏的不做 font.render/blit（四人同屏 ×4 份）
        try:
            _dn_vw = float(self.screen.get_width())
            _dn_vh = float(self.screen.get_height())
        except Exception:
            _dn_vw = _dn_vh = 0.0
        for dn in _dn_list:
            if dn is None or not hasattr(dn, "draw"):
                continue
            if dn is None or not hasattr(dn, "draw"):
                _bad = True
                continue
            try:
                if _dn_vw > 0:
                    _dx = (float(getattr(dn, "x", 0.0)) - cam_x) * scale
                    _dy = (float(getattr(dn, "y", 0.0)) - cam_y) * scale
                    if _dx < -100 or _dx > _dn_vw + 100 or _dy < -100 or _dy > _dn_vh + 100:
                        continue
                dn.draw(self.screen, self.game.font, cam_x, cam_y, scale)
            except Exception:
                _bad = True
        if _bad:
            try:
                self.game.damage_numbers = [
                    _d for _d in self.game.damage_numbers
                    if _d is not None and hasattr(_d, "draw")]
            except Exception:
                pass

        # 绘制浮动文字（同样的防御）
        _bad2 = False
        for ft in self.game.floating_texts:
            if ft is None or not hasattr(ft, "draw"):
                _bad2 = True
                continue
            # v2.22.13：草丛“隐蔽”/折光“解除”等带 owner 的提示，
            # 敌方分屏视口整块跳过，避免飘字泄露隐身者位置。
            if not self._floating_text_visible(ft, getattr(self, "_view_owner", None)):
                continue
            try:
                if _dn_vw > 0:
                    _fx = (float(getattr(ft, "x", 0.0)) - cam_x) * scale
                    _fy = (float(getattr(ft, "y", 0.0)) - cam_y) * scale
                    if _fx < -120 or _fx > _dn_vw + 120 or _fy < -120 or _fy > _dn_vh + 120:
                        continue
                ft.draw(self.screen, self.game.font, cam_x, cam_y, scale)
            except Exception:
                _bad2 = True
        if _bad2:
            try:
                self.game.floating_texts = [
                    _f for _f in self.game.floating_texts
                    if _f is not None and hasattr(_f, "draw")]
            except Exception:
                pass

        # 绘制刀光弧斩特效（死神镰刀/枪械曳光）
        # v2.9.12：传 viewport_x，分屏 P2 视口不再画到左半屏
        for sa in getattr(self.game, 'slash_arcs', []):
            try:
                sa.draw(self.screen, cam_x, cam_y, scale, viewport_x)
            except TypeError:
                sa.draw(self.screen, cam_x, cam_y, scale)

        # 绘制圆形横扫扩散环（死神镰刀换弹横扫）
        for sr in getattr(self.game, 'sweep_rings', []):
            prog = 1.0 - (sr["life"] / sr["max_life"])
            cr = int((sr["r"] + (sr["max_r"] - sr["r"]) * prog) * scale)
            cxp = int((sr["x"] - cam_x) * scale)
            cyp = int((sr["y"] - cam_y) * scale)
            alpha = int(180 * (1.0 - prog))
            ring_surf = pygame.Surface((cr * 2 + 12, cr * 2 + 12), pygame.SRCALPHA)
            cc = cr + 6
            col = sr["color"]
            pygame.draw.circle(ring_surf, (*col[:3], alpha // 2), (cc, cc), cr + 3, sr["width"] + 2)
            pygame.draw.circle(ring_surf, (*col[:3], alpha), (cc, cc), cr, sr["width"])
            pygame.draw.circle(ring_surf, (240, 190, 255, alpha), (cc, cc), cr - 3, max(1, sr["width"] // 3))
            self.screen.blit(ring_surf, (cxp - cc, cyp - cc))

        # v2.22.7-internal6：连锁闪电被动电弧（世界坐标折线，随生命淡出）
        try:
            for _cb in getattr(self.game, "chain_bolts", []):
                _pts = _cb.get("pts") or []
                if len(_pts) < 2:
                    continue
                _f = max(0.0, min(1.0, float(_cb.get("life", 0.0)) /
                                  max(0.0001, float(_cb.get("max", 0.16)))))
                _sp = [(int((px - cam_x) * scale), int((py - cam_y) * scale))
                       for px, py in _pts]
                _w_out = max(1, int((2 + 3 * _f) * scale))
                _w_in = max(1, int((1 + 1.6 * _f) * scale))
                pygame.draw.lines(self.screen, (255, 205, 70), False, _sp, _w_out)
                pygame.draw.lines(self.screen, (255, 252, 214), False, _sp, _w_in)
        except Exception:
            pass

        # v2.0.19 BOSS 锁定必中警告：蓄力期间红色锁定线 + 玩家头顶警告
        try:
            locks = getattr(self.game, "boss_lock_marks", None)
            if locks:
                _cam = camera
                for _lm in locks:
                    _e, _pl, _t = _lm
                    _ex = (_e.x - _cam.x) * self.game.scale + self.game.scaled_width / 2
                    _ey = (_e.y - _cam.y) * self.game.scale + self.game.scaled_height / 2
                    _px = (_pl.x - _cam.x) * self.game.scale + self.game.scaled_width / 2
                    _py = (_pl.y - _cam.y) * self.game.scale + self.game.scaled_height / 2
                    _pul = 0.55 + 0.45 * abs(math.sin(pygame.time.get_ticks() / 90))
                    pygame.draw.line(self.screen, (255, int(40 * _pul), int(40 * _pul)), (_ex, _ey), (_px, _py), 3)
                    pygame.draw.circle(self.screen, (255, 60, 60), (int(_px), int(_py)), int(16 * _pul) + 8, 2)
        except Exception:
            pass

        # 绘制创伤效果（屏幕边缘血溅）—— v2.5.2 双人按视口玩家渲染（修复仅P1显示）
        self._draw_trauma_effect(player)

        # 绘制吸血屏幕效果
        self._draw_lifesteal_effect()

        # 绘制Buff屏幕效果（回血发绿、狂暴动态模糊等）
        self._draw_buff_screen_effect(player)

        # 绘制枪口闪光
        self._draw_muzzle_flash()

        # 动态光照层（在世界/实体之后，HUD之前）
        # v2.1.6：多人模式全部玩家光源生效——传 players 列表，各自视口都能看到双方光照
        if hasattr(self.game, 'lighting') and self.game.state == GameState.PLAYING and self.game.lighting is not None:
            _light_players = None
            if self.game.is_multiplayer_active():
                _light_players = [p for p in (self.game.player, getattr(self.game, 'player2', None))
                                  if p is not None]
            self.game.lighting.render(
                self.screen, cam_x, cam_y, scale,
                player=player if not _light_players else None,
                players=_light_players,
                enemies=self.game.enemies,
                projectiles=getattr(self.game, 'projectiles', []),
                viewport_x=viewport_x,
                is_multiplayer=bool(_light_players),
            )

        # v2.16.0：Boss 新技能危险物（环形冲击 / 地刺阵 / 追踪弹）世界层绘制
        try:
            self.game.draw_boss_hazards(self.screen, cam_x, cam_y, scale, viewport_x)
        except Exception:
            pass
        # v2.16.2：A-150 的钩索 / 斩击弧 / 处决预警圈
        try:
            self.game.draw_a150(self.screen, cam_x, cam_y, scale, viewport_x)
        except Exception:
            pass

        # v2.16.0：战场事件视野压制（浓雾/断电/沙尘暴）：整屏压暗，但保留 HUD
        try:
            _vm = float(getattr(self.game, "ev_vision_mult", 1.0) or 1.0)
            if _vm < 0.999 and self.game.state == GameState.PLAYING:
                _dark = _sc.overlay("ev_vision", self.screen.get_size())
                _dark.fill((2, 4, 10, int(min(150, max(0, (1.0 - _vm) * 320)))))
                self.screen.blit(_dark, (0, 0))
        except Exception:
            pass

        # v2.9.32：视野遮罩（射线/AO 遮罩）已**完全删除** —— 太多玩家反馈严重掉帧，
        # 且与「减伤/躲藏」玩法无直接关系。世界层之后直接进 HUD。

        # v2.9.33：伪神/使徒的范围圈、虚线处决路径、处决演出（世界层）
        try:
            if getattr(self.game, 'falsegod', None):
                from zombie_pkg.mix_falsegod import draw_falsegod
                draw_falsegod(self.game, self.screen, player)
        except Exception:
            pass

        # v2.18.0：草丛憋闷——只在**当前玩家自己的视口**上加黑，同屏双人各算各的
        try:
            self._draw_bush_suffocation(player, viewport_x, _ui_scale)
        except Exception:
            pass

        # v2.9.18 关键修复：zoom 拉远时上面把局部 scale 改成了
        # scale*zoom（用于世界绘制）。若继续用这个值画 HUD，按钮、摇杆、
        # 文字会跟着一起缩小 —— 这正是"拉远视角 UI 也缩小"的根因。
        # 从这里开始全部是 HUD/触控控件，恢复原始 UI 缩放。
        scale = _ui_scale

        # 绘制触控控件（v2.1.3 修复：同屏双人分屏由 _draw_hud_split/_draw_touch_controls_split
        # 按各自半屏绘制，此处只画单机全屏控件，避免 P1 控件串染进 P2 半屏造成按钮重合）
        if not self.game.uses_split_screen() and (self.game.config.control_mode == ControlMode.TOUCH or self.game.is_android):
            self.game.joystick.draw(self.screen, scale)

            if hasattr(self.game, 'aim_button') and self.game.aim_button:
                self.game.aim_button.draw(self.screen, self.game.font_small, scale)

            for name, btn in self.game.touch_buttons.items():
                if name == "shoot" and player.riot_gear.equipped:
                    original_label = btn.label
                    original_color = btn.color
                    btn.label = "肘击"
                    btn.color = PURPLE
                    btn.draw(self.screen, self.game.font_small, scale)
                    btn.label = original_label
                    btn.color = original_color
                else:
                    btn.draw(self.screen, self.game.font_small, scale)

            if hasattr(self.game, 'skill_selector') and self.game.skill_selector:
                skill = player.skill_tree.get_skill(self.game.selected_skill)
                skill_name = skill.name if skill else "空"
                skill_color = skill.icon_color if skill else BLUE
                self.game.skill_selector.draw(self.screen, self.game.font_small, skill_name, skill_color, scale)

            if hasattr(self.game, 'skill_caster') and self.game.skill_caster:
                # v2.9.42：开局技能栏是空的，但 selected_skill 默认值是 GRENADE
                # → 按钮上画了个手雷图标，长按还能拉出投掷预瞄（等于白送视野）。
                # 只有真正拥有该技能（current_level > 0）才画图标/允许预瞄。
                _sk_obj = player.skill_tree.get_skill(self.game.selected_skill) \
                    if self.game.selected_skill is not None else None
                _owned = bool(_sk_obj is not None
                              and int(getattr(_sk_obj, 'current_level', 0) or 0) > 0)
                skill_name = _sk_obj.name if _owned else "空"
                skill_color = _sk_obj.icon_color if _owned else ORANGE
                self.game.skill_caster.draw(self.screen, self.game.font_small,
                    (self.game.selected_skill if _owned else None),
                    skill_name, skill_color, scale)
                self._draw_skill_block_overlay(self.game.skill_caster, player,
                                       self.game.selected_skill if _owned else None, scale)

            # 投掷物释放按钮（触控端）
            if hasattr(self.game, 'throwable_caster') and self.game.throwable_caster and self.game.throwable_caster.visible:
                t_type = self.game.selected_throwable
                t_name = self.game.throwable_names.get(t_type, "投")
                t_color = self.game.throwable_colors.get(t_type, ORANGE)
                t_count = getattr(self.game.player, 'throwables', {}).get(t_type, 0)
                t_abbr = {"incendiary": "燃", "smoke": "烟", "cluster": "束", "emp": "E",
                          "mine": "雷"}.get(t_type, "投")
                self.game.throwable_caster.draw(self.screen, self.game.font_small, 
                    None, t_abbr, t_color, scale)
                # 数量角标
                if t_count > 0:
                    bx, by, br = self.game.throwable_caster.get_scaled_pos(scale)
                    badge_text = self.game.font_small.render(str(t_count), True, WHITE)
                    badge_bg = pygame.Surface((badge_text.get_width() + 8, badge_text.get_height() + 4), pygame.SRCALPHA)
                    badge_bg.fill((0, 0, 0, 180))
                    self.screen.blit(badge_bg, (int(bx + br - badge_text.get_width() - 4), int(by - br + 2)))
                    self.screen.blit(badge_text, (int(bx + br - badge_text.get_width()), int(by - br + 4)))

            # 投掷物切换按钮（触控端）
            if hasattr(self.game, 'throwable_switch_btn') and self.game.throwable_switch_btn:
                self.game.throwable_switch_btn.draw(self.screen, self.game.font_small, scale)

            if self.game.skill_wheel_active:
                self.game.skill_wheel.draw(self.screen, self.game.font, self.game.font_large, scale)
            if self.game.weapon_wheel_active:
                self.game.weapon_wheel.draw(self.screen, self.game.font, self.game.font_large, scale)

        # ==========键鼠长按G瞄准预览（复用SkillCaster原生绘制逻辑） ==========
        # v2.2.7/2.5.8：aim_owner 区分视口——P1 视口画 P1 预瞄，P2 视口画 P2 预瞄
        # v2.5.8 修复：严格隔离，P2 预瞄线绝不出现在 P1 视口中
        _g = self.game
        # v2.9.20：以真实视口主人为准，避免 aim_owner 标签与实体不一致时串屏
        # v2.9.34：只用「本视口实际主人」判断 P1/P2，彻底避免标签错位导致
        # P2 的预瞄线被画进 P1 半屏（或反过来）。
        _owner = getattr(self, '_view_owner', None) or player
        _is_p1 = (_owner is getattr(_g, 'player', None))
        # v2.22.0：同屏 1-4 人 —— 除 P1 外的每个视口都画「自己那套控件」的预瞄
        _slot = 0 if _is_p1 else (getattr(_g, 'slot_of_player', lambda p: 0)(_owner) or 0)
        _owner_ctl = (getattr(_g, 'controls_of_slot', lambda i: None)(_slot) or {}) if _slot >= 2 else {}
        if _slot >= 2 and _owner_ctl:
            _sc2 = _owner_ctl.get("skill_caster")
            if _sc2 is not None and getattr(_sc2, "is_aiming", False):
                _sk2 = getattr(_g, 'slot_selected_skill', lambda i: None)(_slot) or None
                # v2.9.42：P2 没这个技能时不许画预瞄（否则等于开局自带视野）
                if _sk2 is not None and _g.player_has_skill(_owner, _sk2):
                    try:
                        _sc2.aim_radius = _g.skill_effect_radius(_sk2, _owner)
                    except Exception:
                        _sc2.aim_radius = 0.0
                    # 注意：分屏绘制是在 subsurface 局部坐标系里，不能再加全屏 ox
                    _sc2._draw_aim_preview(self.screen, _sk2, _world_scale,
                                          cam_x=cam_x, cam_y=cam_y, player=_owner)
            _tc2 = _owner_ctl.get("throwable_caster")
            if _tc2 is not None and getattr(_tc2, "is_aiming", False):
                try:
                    _tc2.aim_radius = _g.skill_effect_radius(SkillType.GRENADE, _owner)
                except Exception:
                    pass
                self._draw_throwable_preview(_tc2, _world_scale, cam_x=cam_x, cam_y=cam_y,
                                                 player=_owner)
        elif _is_p1:
            # v2.5.8 确保只有 P1 的预瞄在此绘制（P2 的预瞄由 aim_owner="P2" 视口负责）
            # v2.9.39：不再限制 KEYBOARD —— 触控长按技能同样要在这里画，
            # 且必须用本视口的 cam_x/cam_y/scale（含 zoom）与玩家实体世界坐标；
            # 旧版触控 P1 完全依赖 SkillCaster.draw 里那份按缓存摄像机画的
            # 预瞄，镜头一缩放就整体偏移/看不见。
            if _g.skill_caster.is_aiming and _g.player_has_skill(_owner, _g.selected_skill):
                try:
                    _g.skill_caster.aim_radius = _g.skill_effect_radius(_g.selected_skill, _owner)
                except Exception:
                    pass
                _g.skill_caster._draw_aim_preview(self.screen, _g.selected_skill, _world_scale,
                                                  cam_x=cam_x, cam_y=cam_y, player=_owner)
            # ========== 投掷物瞄准预览（键鼠长按Q/触控长按投掷均显示） ==========
            if hasattr(_g, 'throwable_caster') and _g.throwable_caster and _g.throwable_caster.is_aiming:
                try:
                    _g.throwable_caster.aim_radius = _g.skill_effect_radius(SkillType.GRENADE, _owner)
                except Exception:
                    pass
                self._draw_throwable_preview(_g.throwable_caster, _world_scale, cam_x=cam_x, cam_y=cam_y,
                                                 player=_owner)
            
        # =========【v2.0.11 成就/图鉴解锁 toast：徽章式 + 滑入 + 粒子光效】========
        scale = self.game.scale
        try:
            import time as _time
            _now = _time.time()
        except Exception:
            _now = 0
        toast_y = int(20 * scale)
        for toast in list(self.game.ach_toast_queue):
            born = toast.get("born", _now)
            age = _now - born
            if age < 0:
                age = 0
            remain = toast.get("timer", 4.0) - age
            if remain <= 0:
                self.game.ach_toast_queue.remove(toast)
                continue
            # 滑入动画（前 0.3s 从右滑入）+ 尾部淡出（后 25% 时间）
            slide = min(1.0, age / 0.3)
            fade = min(1.0, remain / max(0.001, toast.get("timer", 4.0) * 0.25))
            alpha = int(235 * min(slide * 1.2, 1.0) * fade)
            kind = toast.get("kind", "ach")
            name = toast.get("name", toast.get("desc", "成就"))
            sub = "成就达成！" if kind != "codex" else "图鉴收录"
            # 徽章尺寸
            bw = int(300 * scale)
            bh = int(64 * scale)
            bx = int(self.game.scaled_width - bw - 16 * scale) + int((1 - slide) * 60 * scale)
            by = toast_y
            # 阴影
            pygame.draw.rect(self.screen, (0, 0, 0, 110), (bx + 3, by + 4, bw, bh), border_radius=int(12 * scale))
            # 主体：深色渐变底（两段叠加模拟渐变）
            pygame.draw.rect(self.screen, (*CHARCOAL, alpha), (bx, by, bw, bh), border_radius=int(12 * scale))
            pygame.draw.rect(self.screen, (40, 32, 60, alpha), (bx + 2, by + 2, bw - 4, bh - 8), border_radius=int(10 * scale))
            # 金色边框 + 顶部亮线
            pygame.draw.rect(self.screen, (*GOLD, alpha), (bx, by, bw, bh), max(1, int(scale)), border_radius=int(12 * scale))
            pygame.draw.line(self.screen, (255, 230, 150, alpha), (bx + int(14 * scale), by + 2), (bx + bw - int(14 * scale), by + 2), max(1, int(scale)))
            # 左侧图标区：金色描边圆 + 星形
            ic = int(26 * scale)
            cx = bx + int(34 * scale)
            cy = by + bh // 2
            pygame.draw.circle(self.screen, (*GOLD, alpha), (cx, cy), ic, max(1, int(scale)))
            pygame.draw.circle(self.screen, (40, 30, 20, alpha), (cx, cy), ic - max(2, int(scale)))
            star_r = ic - max(5, int(scale))
            for k in range(5):
                ang1 = -1.5708 + k * 1.2566
                ang2 = ang1 + 0.6283
                p1 = (cx + int(star_r * 0.92 * math.cos(ang1)), cy + int(star_r * 0.92 * math.sin(ang1)))
                p2 = (cx + int(star_r * 0.42 * math.cos(ang2)), cy + int(star_r * 0.42 * math.sin(ang2)))
                p3 = (cx + int(star_r * 0.92 * math.cos(ang1 + 1.2566)), cy + int(star_r * 0.92 * math.sin(ang1 + 1.2566)))
                pygame.draw.polygon(self.screen, (255, 215, 90, alpha), [p1, p2, p3])
            # 文字：标题（成就名）+ 副标题
            title_s = max(14, int(17 * scale))
            sub_s = max(10, int(12 * scale))
            t_surf = self.game.font.render(name, True, (255, 230, 160))
            t_surf.set_alpha(alpha)
            self.screen.blit(t_surf, (bx + int(72 * scale), by + int(8 * scale)))
            s_surf = self.game.font.render(sub, True, (200, 200, 210))
            s_surf.set_alpha(alpha)
            self.screen.blit(s_surf, (bx + int(72 * scale), by + int(34 * scale)))
            # 粒子光效：3 颗金色光点沿边框浮动
            for k in range(3):
                ph = (_now * 2.2 + k * 2.1) % 1.0
                px = bx + int(ph * bw)
                py = by + bh // 2 + int((0.5 - abs(ph - 0.5)) * bh * 1.6)
                pygame.draw.circle(self.screen, (255, 220, 120, alpha), (px, py), max(1, int(2.2 * scale)))
            toast_y += int(bh + 10 * scale)


        # Mod 钩子：自定义HUD渲染
        try:
            # v2.9.32 导弹全图播报（核弹特殊样式）
            try:
                _bc = getattr(self.game, "missile_broadcast", None)
                if _bc and float(_bc.get("timer", 0)) > 0:
                    _nu = bool(_bc.get("nuke"))
                    _txt = self.game.font_large.render(_bc.get("text", "制导导弹来袭！"), True,
                                                       (255, 230, 120) if _nu else (255, 150, 130))
                    _bw = _txt.get_width() + int(48 * scale)
                    _bh = _txt.get_height() + int(18 * scale)
                    # v2.9.41：按**当前绘制表面**（单机=全屏，分屏=本视口 subsurface）
                    # 居中。旧版写 scaled_width // 2 —— 分屏时那是物理屏幕中线，
                    # P1/P2 的警示框会一起怼到两块视口的接缝上，等于"不随视口变"。
                    _sw_cur, _sh_cur = self.screen.get_size()
                    _bx = max(0, _sw_cur // 2 - _bw // 2)
                    _by = int(64 * scale)
                    _bs = pygame.Surface((_bw, _bh), pygame.SRCALPHA)
                    _bs.fill((120, 10, 10, 210) if _nu else (50, 10, 10, 180))
                    pygame.draw.rect(_bs, (255, 220, 120, 240) if _nu else (255, 90, 90, 200),
                                     (0, 0, _bw, _bh), max(1, int(2 * scale)))
                    self.screen.blit(_bs, (_bx, _by))
                    self.screen.blit(_txt, _txt.get_rect(center=(_bx + _bw // 2, _by + _bh // 2)))
            except Exception:
                pass
            # v2.22.7-internal5：伪神使徒封印进度（每个分屏视口都显示，P1-P4 一致）
            try:
                if hasattr(self.game, "_apostle_seal_state"):
                    _seal = self.game._apostle_seal_state()
                    if _seal:
                        _total, _sleep = int(_seal[0]), int(_seal[1])
                        _locked_pct = int(round(100.0 * (_total - _sleep) / max(1, _total)))
                        _label = "使徒封印 - 技能封锁 %d%%（沉睡 %d/%d）" % (
                            _locked_pct, _sleep, _total)
                        _ftxt = self.game.font_small.render(_label, True, (205, 222, 255))
                        _pad_x, _pad_y = 12, 7
                        _bw = _ftxt.get_width() + _pad_x * 2
                        _bh = _ftxt.get_height() + _pad_y * 2
                        _sw_cur, _ = self.screen.get_size()
                        _bx = max(0, _sw_cur // 2 - _bw // 2)
                        _by = int(82 * scale)
                        _pill = pygame.Surface((_bw, _bh), pygame.SRCALPHA)
                        _pill.fill((18, 28, 66, 196))
                        pygame.draw.rect(_pill, (120, 165, 255, 235),
                                         (0, 0, _bw, _bh),
                                         max(1, int(2 * scale)), border_radius=9)
                        self.screen.blit(_pill, (_bx, _by))
                        self.screen.blit(_ftxt, (_bx + _pad_x, _by + _pad_y))
            except Exception:
                pass
            # v2.9.33：小地图/全屏地图整体移除（用户要求先去掉），
            # 导弹落点改为画面长按拖拽，不再依赖地图。
            # v2.9.31 战术扫描情报：扫描窗口内把敌情贴在敌人头顶
            try:
                _lvl = int(getattr(self.game, "scan_level", 0) or 0)
                _cam = self.game.camera
                _gs = self.game.scale
                for _e, _d in list(getattr(self.game, "scan_targets", []) or []):
                    if not getattr(_e, "alive", False):
                        continue
                    _sx = int((_e.x - _cam.x) * _gs)
                    _sy = int((_e.y - _cam.y) * _gs) - int(34 * _gs)
                    _txt = ""
                    if _lvl >= 4:
                        _pct = int(100 * float(getattr(_e, "hp", 0)) /
                                   max(1.0, float(getattr(_e, "max_hp", 1))))
                        _txt = f"Lv{getattr(_e, 'level', '?')} {_pct}%"
                    elif _lvl >= 3:
                        _txt = f"Lv{getattr(_e, 'level', '?')} {int(float(getattr(_e, 'hp', 0)))}"
                    elif _lvl >= 2:
                        _txt = f"Lv{getattr(_e, 'level', '?')}"
                    else:
                        _txt = "敌"
                    _t = self.game.font_small.render(_txt, True, (120, 230, 255))
                    self.screen.blit(_t, _t.get_rect(center=(_sx, _sy)))
            except Exception:
                pass
            import mod_loader
            mod_loader.trigger_hook("on_render_hud", self.screen, self.game)
            # v2.20.0：内置「MOD 数据板」—— mod 用 hud_set() 塞进来的实时数值
            # （心率、海拔…）在这里统一排版，不再各画各的
            try:
                self._draw_mod_data_board()
            except Exception:
                pass
        except Exception:
            pass

    def _draw_mod_data_board(self):
        """绘制 mod 数据板（右上角，Buff 栏下方；自动避让、超长文本省略）"""
        import mod_loader
        _items = mod_loader.hud_snapshot()
        if not _items:
            return
        _scale = getattr(self.game, "scale", 1.0) or 1.0
        _pad = int(8 * _scale)
        _font = getattr(self.game, "font_small", None) or self.game.font
        if _font is None:
            return
        _rows = []
        for _k, _v in _items[:mod_loader.MOD_HUD_MAX]:
            _label = _v.get("label")
            _txt = str(_v.get("text", ""))
            _line = ("%s %s" % (_label, _txt)) if _label else _txt
            if len(_line) > 28:
                _line = _line[:27] + "…"
            _col = _v.get("color") or (140, 230, 255)
            try:
                _surf = _font.render(_line, True, tuple(_col))
            except Exception:
                continue
            _rows.append(_surf)
        if not _rows:
            return
        _sw = max(r.get_width() for r in _rows) + _pad * 2
        _lh = max(r.get_height() for r in _rows) + int(3 * _scale)
        _sh = _lh * len(_rows) + _pad
        _x = self.screen.get_width() - _sw - _pad
        # Buff 栏在右上角最上面：数据板从它下面开始排
        _y = _pad + int(84 * _scale)
        try:
            _bg = pygame.Surface((max(1, _sw), max(1, _sh)), pygame.SRCALPHA)
            _bg.fill((10, 16, 22, 150))
            pygame.draw.rect(_bg, (90, 150, 190, 150), _bg.get_rect(), max(1, int(1 * _scale)))
            self.screen.blit(_bg, (_x, _y))
            for _i, _r in enumerate(_rows):
                self.screen.blit(_r, (_x + _pad, _y + _pad // 2 + _i * _lh))
        except Exception:
            pass

    def _pvp_zone_status(self):
        """v2.5.7 PvP 毒圈状态文本（阶段/剩余收缩时间/圈外伤害）"""
        z = getattr(self.game, 'pvp_zone', None)
        if not z:
            return "", (200, 200, 200)
        try:
            phases = getattr(self.game, 'PVP_ZONE_PHASES', []) or []
            _ph = int(z.get('phase', 0))
            _dps = float(z.get('dps', 0.0))
            if _ph < len(phases):
                _shrink = phases[_ph][1]
                _left = max(0.0, _shrink - float(z.get('timer', 0.0)))
                return f"毒圈收缩中 {_left:.0f}s · 圈外 -{int(_dps)}/s", (255, 130, 160)
            return f"毒圈已收拢 · 圈外 -{int(_dps)}/s", (255, 90, 120)
        except Exception:
            return "", (200, 200, 200)

    def _draw_pvp_zone_fill(self, cam_x, cam_y, scale):
        """v2.5.7 PvP 毒圈：圈外毒雾遮罩 + 边界光圈（仅 PvP 生效）"""
        z = getattr(self.game, 'pvp_zone', None)
        if not z:
            return
        try:
            _cx = int((z.get('cx', 0) - cam_x) * scale)
            _cy = int((z.get('cy', 0) - cam_y) * scale)
            _r = int(z.get('r', 0) * scale)
            if _r <= 2:
                return
            _w = self.screen.get_width()
            _h = self.screen.get_height()
            if _w <= 0 or _h <= 0:
                return
            # 毒雾底色
            _surf = _sc.overlay("pvp_fill", (_w, _h))
            _mask = _sc.overlay("pvp_mask", (_w, _h))
            if _surf is None or _mask is None:
                return
            _surf.fill((120, 20, 70, 92))
            # 圈内镂空
            _mask.fill((255, 255, 255, 255))
            pygame.draw.circle(_mask, (0, 0, 0, 255), (_cx, _cy), _r)
            try:
                _surf.blit(_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            except Exception:
                pass
            self.screen.blit(_surf, (0, 0))
            # 边界光圈（双层，呼吸感）
            _t = pygame.time.get_ticks() / 1000.0
            _pulse = 0.75 + 0.25 * math.sin(_t * 3.0)
            pygame.draw.circle(self.screen, (255, 90, 130), (_cx, _cy), _r,
                               max(2, int(4 * scale * _pulse)))
            pygame.draw.circle(self.screen, (255, 190, 210), (_cx, _cy),
                               max(1, int((4 * scale * _pulse) + 3)), max(1, int(1 * scale)))
        except Exception:
            pass

    def _draw_throwable_preview(self, tc, scale, cam_x=None, cam_y=None, ox=0, oy=0, player=None):
        """投掷物瞄准预览（P1/P2 通用，v2.2.7 提取为共享绘制）

        v2.9.33：必须用本帧真实的 cam/scale（含 zoom），否则长按预览与实际
        落点对不上（旧版拿 caster 缓存的上一帧 camera.x + 原始 scale）。
        """
        try:
            _cx = cam_x if cam_x is not None else tc.camera_x
            _cy = cam_y if cam_y is not None else tc.camera_y
            # v2.9.35：投掷预览同样先算世界坐标，再由摄像机换算到屏幕。
            from renderer_pkg.view_transform import world_to_screen
            _wx = float(getattr(player, 'x', tc.player_x)) if player is not None else float(tc.player_x)
            _wy = float(getattr(player, 'y', tc.player_y)) if player is not None else float(tc.player_y)
            px, py = world_to_screen(_wx, _wy, _cx, _cy, scale, ox, oy)
            px, py = int(px), int(py)
            dist = tc.max_skill_distance * tc.distance_ratio
            tx, ty = world_to_screen(_wx + math.cos(tc.angle) * dist,
                                     _wy + math.sin(tc.angle) * dist,
                                     _cx, _cy, scale, ox, oy)
            tx, ty = int(tx), int(ty)
            # 抛物线轨迹
            points = []
            for t in range(0, 21):
                ratio = t / 20.0
                arc_x = px + (tx - px) * ratio
                arc_y = py + (ty - py) * ratio - math.sin(ratio * math.pi) * 50 * scale
                points.append((arc_x, arc_y))
            if len(points) >= 2:
                pygame.draw.lines(self.screen, (255, 140, 0), False, points, max(1, int(2 * scale)))
            # 爆炸范围圈（投掷物AOE半径约80）
            _arw = float(getattr(tc, 'aim_radius', 0.0) or 0.0)
            aoe_r = int((_arw if _arw > 0 else 80.0) * scale)
            range_surf = pygame.Surface((aoe_r * 2, aoe_r * 2), pygame.SRCALPHA)
            pygame.draw.circle(range_surf, (255, 100, 0, 50), (aoe_r, aoe_r), aoe_r)
            self.screen.blit(range_surf, (int(tx - aoe_r), int(ty - aoe_r)))
            pygame.draw.circle(self.screen, (255, 140, 0), (int(tx), int(ty)), aoe_r, max(1, int(2 * scale)))
            # 十字标记
            cs = int(12 * scale)
            pygame.draw.line(self.screen, (255, 200, 0), (int(tx) - cs, int(ty)), (int(tx) + cs, int(ty)), 2)
            pygame.draw.line(self.screen, (255, 200, 0), (int(tx), int(ty) - cs), (int(tx), int(ty) + cs), 2)
            # 距离指示
            dist_text = f"{int(dist)}m"
            dt_surf = _cjk_font(max(10, int(12 * scale))).render(dist_text, True, (255, 180, 0))
            self.screen.blit(dt_surf, (int(tx) + 10, int(ty) - 20))
        except Exception:
            pass

    def _draw_subtitles(self):
        """v2.7.1 BOSS 台词字幕条（非阻塞，全模式通用）

        画在屏幕底部中央的半透明条上，不拦截输入、不冻结世界。
        """
        g = self.game
        _cur = getattr(g, "subtitle_current", None)
        if not _cur:
            return
        try:
            scale = g.scale
            sw, sh = g.scaled_width, g.scaled_height
            _txt = _cur.get("text", "")
            if not _txt:
                return
            _spk = _cur.get("speaker", "")
            _full = f"{_spk}：{_txt}" if _spk else _txt
            # 淡入淡出
            _t = getattr(g, "subtitle_timer", 0.0)
            _dur = float(getattr(g, "SUBTITLE_DURATION", 3.2))
            _fade = float(getattr(g, "SUBTITLE_FADE", 0.35))
            _alpha = 255
            if _t > _dur - _fade:
                _alpha = int(255 * max(0.0, (_dur - _t) / _fade))
            elif _t < _fade:
                _alpha = int(255 * max(0.0, _t / _fade))
            _alpha = max(0, min(255, _alpha))
            font = getattr(g, "font_large", None) or g.font
            _surf = font.render(_full, True, (255, 240, 210))
            _pad_x, _pad_y = int(18 * scale), int(10 * scale)
            _bw = _surf.get_width() + _pad_x * 2
            _bh = _surf.get_height() + _pad_y * 2
            _bx = (sw - _bw) // 2
            _by = sh - _bh - int(90 * scale)
            _bg = pygame.Surface((_bw, _bh), pygame.SRCALPHA)
            _bg.fill((10, 8, 14, int(200 * _alpha / 255)))
            self.screen.blit(_bg, (_bx, _by))
            pygame.draw.rect(self.screen, (200, 170, 90),
                             (_bx, _by, _bw, _bh), max(1, int(2 * scale)))
            _surf.set_alpha(_alpha)
            self.screen.blit(_surf, (_bx + _pad_x, _by + _pad_y))
        except Exception:
            pass

    def _draw_dog_status(self, scale=1.0):
        """左下角的军犬小条：图标 + 数量 + 咬合/感知 + 休整倒计时。"""
        g = self.game
        _ds = [d for d in (getattr(g, "dogs", None) or []) if d.get("alive", True)]
        if not _ds:
            return
        _panel_w = int(150 * scale)
        _panel_h = int(30 * scale)
        _x = int(12 * scale)
        _y = int(g.scaled_height - 168 * scale) if getattr(g, "scaled_height", 0) else 12
        try:
            _bg = pygame.Surface((_panel_w, _panel_h), pygame.SRCALPHA)
            pygame.draw.rect(_bg, (18, 22, 20, 150), _bg.get_rect(), border_radius=max(3, int(6 * scale)))
            pygame.draw.rect(_bg, (96, 120, 96, 190), _bg.get_rect(), 1,
                             border_radius=max(3, int(6 * scale)))
            self.screen.blit(_bg, (_x, _y))
        except Exception:
            pass
        try:
            from zombie_pkg.unit_art_dog import dog_hud_icon
            _icon = dog_hud_icon(int(18 * scale))
            if _icon is not None:
                self.screen.blit(_icon, (_x + int(6 * scale), _y + int(6 * scale)))
        except Exception:
            pass
        _font = getattr(g, "font_small", None) or g.font
        _active = [d for d in _ds if d.get("state") != "rest"]
        _rest = [d for d in _ds if d.get("state") == "rest"]
        _d0 = (_active or _ds)[0]
        _txt = f"军犬 ×{len(_active)}"
        if _rest:
            _txt += f"（休整 {max(0, int(_rest[0].get('rest_t', 0)))}s）"
        _surf = _font.render(_txt, True, (214, 224, 202))
        self.screen.blit(_surf, (_x + int(30 * scale), _y + int(5 * scale)))
        _surf2 = _font.render(
            f"咬 {int(_d0.get('damage', 0))} · 血 {int(max(0.0, float(_d0.get('hp', 0))))}/"
            f"{int(_d0.get('max_hp', 0) or 0)}", True, (150, 170, 148))
        self.screen.blit(_surf2, (_x + int(30 * scale), _y + int(17 * scale)))

    def _draw_hud(self):
        scale = self.game.scale
        # v2.22.0：单机/联机整屏时也要显示「乘坐 / 取消」（可用时）
        try:
            self.game.draw_slot_extra_buttons(self.screen, 1, self.game.font_small, scale)
        except Exception:
            pass
        # v2.9.13：格挡摇杆（触控）——同屏双人时 P1/P2 各一份
        try:
            self.game.draw_block_stick(self.screen, self.game.font_small, scale,
                                       self.game.player)
            if getattr(self.game, "player2", None) is not None and \
                    self.game.uses_split_screen():
                self.game.draw_block_stick(self.screen, self.game.font_small, scale,
                                           self.game.player2)
        except Exception:
            pass
        # 常驻格挡 CD：键控/触控都显示，双人各一份
        try:
            # v2.9.16：CD 圆环挂在格挡摇杆正上方，跟着 HUD 布局一起移动
            try:
                _bc1 = self.game._block_stick_geom(self.game.player)
                self.game.draw_block_cd(self.screen, self.game.player,
                                        int(_bc1[0]), int(_bc1[1] - _bc1[2] - 26 * scale),
                                        scale, self.game.font_small)
                if getattr(self.game, "player2", None) is not None and \
                        self.game.uses_split_screen():
                    _bc2 = self.game._block_stick_geom(self.game.player2)
                    self.game.draw_block_cd(self.screen, self.game.player2,
                                            int(_bc2[0]), int(_bc2[1] - _bc2[2] - 26 * scale),
                                            scale, self.game.font_small)
            except Exception:
                pass
        except Exception:
            pass
        # v2.5.6：世界按窗口铺满（可视区域 = 窗口/scale），
        # 因此 HUD 依旧按窗口尺寸定位；窗口比例变化时由 _sync_camera_viewports
        # 调整摄像机视口，保证玩家始终在可视区域中心。
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        ox = 0
        oy = 0
        _cx = sw // 2
        player = self.game.player

        # === Buff状态栏（右上角）===
        self._draw_buff_bar()
        # === v2.19.0 军犬状态（左下角小条）===
        try:
            self._draw_dog_status(scale)
        except Exception:
            pass
        # === v2.16.0 战场事件横幅（左上，带倒计时）===
        try:
            self._draw_world_event_banner(scale)
        except Exception:
            pass

        # === 屏幕上方中央显示时间（紧迫感） ===
        if self.game.config.game_mode == GameMode.STORY:
            # 故事模式：显示当前地图和地图倒计时
            map_config = self.game.map_config
            time_limit = map_config.get("time_limit", 1200)
            remain = max(0, time_limit - self.game.map_time_elapsed)
            m = int(remain // 60)
            s = int(remain % 60)
            # v2.9.43：伪神在场 → 时间乱码（玩家不该知道还剩多久）
            if getattr(self.game, "falsegod", None):
                from zombie_pkg.mix_falsegod import _junk
                time_text = _junk(2) + ":" + _junk(2)
                time_color = (200, 170, 255)
            else:
                time_text = f"{m:02d}:{s:02d}"
                time_color = RED if remain < 60 else WHITE

            # 地图名称（上移避免与时间重叠）
            map_name_text = self.game.font_small.render(
                f"{map_config['chapter']} - {map_config['name']}", True, GOLD)
            map_name_rect = map_name_text.get_rect(center=(_cx, int(14 * scale)))
            self.screen.blit(map_name_text, map_name_rect)

            time_surf = self.game.font_large.render(time_text, True, time_color)
            time_rect = time_surf.get_rect(center=(_cx, int(40 * scale)))

            # 特殊事件激活提示
            if self.game.special_event_active:
                event_text = self.game.font_small.render("[!] 特殊事件进行中", True, RED)
                event_rect = event_text.get_rect(center=(_cx, int(65 * scale)))
                if int(pygame.time.get_ticks() / 300) % 2 == 0:
                    self.screen.blit(event_text, event_rect)
        else:
            time_text, is_countdown = self.game.horde_manager.get_time_display()
            glitch_text_surf = None
            glitch_rect = None

            if self.game.config.game_mode == GameMode.ENDLESS and self.game.horde_manager.endless_glitch_shown:
                # 无尽模式错误效果
                if int(pygame.time.get_ticks() / 500) % 2 == 0:
                    time_color = RED
                else:
                    time_color = DARK_RED
                time_surf = self.game.font_large.render(f"TIME: {time_text}", True, time_color)
                time_rect = time_surf.get_rect(center=(_cx, int(30 * scale)))
                glitch_text_surf = self.game.font_small.render("SYSTEM ERROR: TIME_OVERFLOW", True, RED)
                glitch_rect = glitch_text_surf.get_rect(center=(_cx, int(52 * scale)))
            else:
                if is_countdown:
                    parts = time_text.split(":")
                    remain_secs = int(parts[0]) * 60 + int(parts[1])
                    time_color = RED if remain_secs < 30 else WHITE
                else:
                    remain_secs = 999
                    time_color = GOLD
                time_surf = self.game.font_large.render(time_text, True, time_color)
                # v2.22.13：最后 30 秒数字随心跳放大脉冲，10 秒内更快更强
                if is_countdown and remain_secs < 30:
                    _spd = 7.5 if remain_secs <= 10 else 3.6
                    _amp = 0.13 if remain_secs <= 10 else 0.06
                    _k = 1.0 + _amp * (0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 1000.0 * _spd))
                    time_surf = pygame.transform.smoothscale(
                        time_surf, (max(1, int(time_surf.get_width() * _k)),
                                    max(1, int(time_surf.get_height() * _k))))
                time_rect = time_surf.get_rect(center=(_cx, int(30 * scale)))

        # 时间背景
        time_bg = pygame.Rect(time_rect.x - 10, time_rect.y - 5, time_rect.width + 20, time_rect.height + 10)
        pygame.draw.rect(self.screen, (*CHARCOAL[:3], 200), time_bg, border_radius=5)
        self.screen.blit(time_surf, time_rect)

        # v2.5.2 单人争分夺秒加时画面效果（计时器下方 "+N 秒"，与双人分屏一致）
        try:
            if self.game.config.game_mode == GameMode.TIMED:
                _gain = getattr(self.game, 'race_last_gain', 0)
                _gt = getattr(self.game, 'race_gain_timer', 0.0)
                if _gain > 0 and _gt > 0:
                    _alpha = min(1.0, _gt / 1.4)
                    _gp = int(255 * _alpha)
                    _gtxt = self.game.font_small.render(f"+{int(_gain)} 秒", True, (255, int(200 * _alpha), 40))
                    _gtxt.set_alpha(_gp)
                    self.screen.blit(_gtxt, _gtxt.get_rect(midtop=(_cx, time_rect.bottom + int(6 * scale))))
        except Exception:
            pass

        # v2.5.7 PvP 毒圈状态（单人 HUD）
        try:
            _ztxt, _zcol = self._pvp_zone_status()
            if _ztxt:
                _zs = self.game.font_small.render(_ztxt, True, _zcol)
                self.screen.blit(_zs, _zs.get_rect(midtop=(_cx, time_rect.bottom + int(22 * scale))))
        except Exception:
            pass

        # 绘制glitch报错文本（如果存在）
        if self.game.config.game_mode != GameMode.STORY:
            try:
                if glitch_text_surf and glitch_rect:
                    if int(pygame.time.get_ticks() / 800) % 2 == 0:
                        self.screen.blit(glitch_text_surf, glitch_rect)
            except (NameError, UnboundLocalError):
                pass

        # === 尸潮警告【全部向下偏移，避开glitch文字】 ===
        horde_base_y = oy + int(85 * scale)
        if self.game.horde_manager.is_horde_active():
            horde_text = self.game.font.render("!!! 尸潮来袭 !!!", True, RED)
            horde_rect = horde_text.get_rect(center=(_cx, horde_base_y))
            # 闪烁效果 + 背景
            if int(pygame.time.get_ticks() / 200) % 2 == 0:
                bg_pad = 10
                horde_bg = pygame.Rect(horde_rect.x - bg_pad, horde_rect.y - bg_pad//2,
                                        horde_rect.width + bg_pad*2, horde_rect.height + bg_pad)
                pygame.draw.rect(self.screen, (*BLACK[:3], 180), horde_bg, border_radius=5)
                pygame.draw.rect(self.screen, RED, horde_bg, 2, border_radius=5)
                self.screen.blit(horde_text, horde_rect)
        else:
            # 显示距离下次尸潮的进度
            horde_progress = self.game.horde_manager.get_horde_progress()
            if horde_progress > 0:
                bar_w = int(200 * scale)
                bar_h = max(3, int(8 * scale))
                bar_x = _cx - bar_w // 2
                bar_y = horde_base_y
                pygame.draw.rect(self.screen, DARK_GRAY, (bar_x, bar_y, bar_w, bar_h), border_radius=2)
                pygame.draw.rect(self.screen, (*RED[:3], 180), (bar_x, bar_y, int(bar_w * horde_progress), bar_h), border_radius=2)
                pygame.draw.rect(self.screen, GRAY, (bar_x, bar_y, bar_w, bar_h), max(1, int(scale)), border_radius=2)
                # 显示倒计时文字
                time_to_horde = int(self.game.horde_manager.timer)
                if time_to_horde > 0:
                    countdown_text = self.game.font_small.render(f"尸潮: {time_to_horde}s", True, (*RED[:3], 150))
                    self.screen.blit(countdown_text, (bar_x + bar_w + 5, bar_y - 2))

        # ========== 底部中央状态栏（大尺寸、明显） ==========
        screen_w = self.screen.get_width()
        screen_h = self.screen.get_height()
        # v2.9.13：血条 / 体力条样式（HUD 编辑页可调缩放与透明度）
        global _HUD_BAR_ALPHA
        _bstyle = getattr(self.game, "hud_bars", {}) or {}
        _hpst = _bstyle.get("hp", {}) or {}
        _stst = _bstyle.get("stamina", {}) or {}
        _HUD_BAR_ALPHA = min(int(_hpst.get("alpha", 255) or 255),
                             int(_stst.get("alpha", 255) or 255))
        _bsc = max(0.6, min(1.8, max(float(_hpst.get("scale", 1.0) or 1.0),
                                     float(_stst.get("scale", 1.0) or 1.0))))
        bar_w = int(460 * scale * _bsc)
        bar_x = (screen_w - bar_w) // 2
        bar_bottom = screen_h - int(20 * scale)

        # 经验条（最底部）
        exp_ratio = player.exp / player.exp_to_level
        exp_h = max(4, int(12 * scale * _bsc))
        exp_y = bar_bottom - exp_h
        _hbar(self.screen, (15, 25, 35), (bar_x, exp_y, bar_w, exp_h), border_radius=3)
        _hbar(self.screen, (60, 200, 230), (bar_x, exp_y, int(bar_w * exp_ratio), exp_h), border_radius=3)
        _hbar(self.screen, (*WHITE[:3], 160), (bar_x, exp_y, bar_w, exp_h), max(1, int(scale * 0.7)), border_radius=3)
        exp_label = self.game.font_small.render(f"EXP {int(player.exp)}/{int(player.exp_to_level)}", True, (120, 220, 240))
        # 经验条文字放在经验条右侧，避免与左侧标签重叠
        self.screen.blit(exp_label, (bar_x + bar_w + int(10*scale), exp_y - 1))

        # 体力条（中间）
        stamina_ratio = player.stamina / player.max_stamina if player.max_stamina > 0 else 0
        stamina_h = max(4, int(14 * scale * _bsc))
        stamina_y = exp_y - stamina_h - int(6 * scale)
        stamina_color = (70, 170, 255)
        if player.stamina_exhausted:
            stamina_color = (220, 70, 70)
        elif player.sprinting:
            stamina_color = (255, 200, 70)
        _hbar(self.screen, (20, 25, 40), (bar_x, stamina_y, bar_w, stamina_h), border_radius=4)
        _hbar(self.screen, stamina_color, (bar_x, stamina_y, int(bar_w * stamina_ratio), stamina_h), border_radius=4)
        _hbar(self.screen, (*WHITE[:3], 180), (bar_x, stamina_y, bar_w, stamina_h), max(1, int(scale * 0.8)), border_radius=4)
        sta_label = self.game.font_small.render(
            f"体力 {int(player.stamina)}/{int(player.max_stamina)}", True, (*stamina_color[:3], 220))
        # 体力标签+数字放在体力条右侧
        self.screen.blit(sta_label, (bar_x + bar_w + int(10*scale), stamina_y + 1))

        # HP条（顶部，最粗最明显）
        hp_ratio = player.hp / player.max_hp
        hp_h = max(6, int(24 * scale * _bsc))
        hp_y = stamina_y - hp_h - int(6 * scale)
        _hbar(self.screen, (35, 8, 8), (bar_x, hp_y, bar_w, hp_h), border_radius=6)
        if hp_ratio > 0.5:
            hp_color = (50, 210, 90)
        elif hp_ratio > 0.25:
            hp_color = (235, 180, 40)
        else:
            hp_color = (225, 50, 50)
        _hbar(self.screen, hp_color, (bar_x, hp_y, int(bar_w * hp_ratio), hp_h), border_radius=6)
        # HP条高光
        if hp_ratio > 0.05:
            highlight_h = max(1, int(hp_h * 0.35))
            _hbar(self.screen, (*WHITE[:3], 60), (bar_x + 2, hp_y + 2, int(bar_w * hp_ratio) - 4, highlight_h), border_radius=3)
        pygame.draw.rect(self.screen, (*WHITE[:3], 200), (bar_x, hp_y, bar_w, hp_h), max(1, int(scale)), border_radius=6)
        hp_text = self.game.font.render(f"{int(player.hp)}/{int(player.max_hp)}", True, WHITE)
        # HP文字放在HP条右侧
        self.screen.blit(hp_text, (bar_x + bar_w + int(10*scale), hp_y + 3))
        hp_label = self.game.font_small.render("生命", True, (*hp_color[:3], 220))
        # 生命标签放在HP条右侧
        self.screen.blit(hp_label, (bar_x + bar_w + int(10*scale), hp_y + 4))

        # ===== v2.9.31 护甲条（有护甲时才显示，在 HP 条上方）=====
        _alv = int(getattr(player, "armor_level", 0) or 0)
        if _alv > 0:
            _amax = max(1.0, float(getattr(player, "armor_max_durability", 0.0) or 0.0))
            _acur = max(0.0, float(getattr(player, "armor_durability", 0.0) or 0.0))
            _ar = _acur / _amax
            armor_h = max(4, int(10 * scale * _bsc))
            armor_y = hp_y - armor_h - int(5 * scale)
            _hbar(self.screen, (25, 30, 45), (bar_x, armor_y, bar_w, armor_h), border_radius=4)
            _acol = (120, 200, 255) if _alv < 6 else (255, 210, 90)
            _hbar(self.screen, _acol, (bar_x, armor_y, int(bar_w * _ar), armor_h), border_radius=4)
            pygame.draw.rect(self.screen, (*WHITE[:3], 180), (bar_x, armor_y, bar_w, armor_h),
                             max(1, int(scale * 0.7)), border_radius=4)
            _albl = self.game.font_small.render(
                f"护甲 Lv.{_alv}  {int(_acur)}/{int(_amax)}", True, (*_acol[:3], 230))
            self.screen.blit(_albl, (bar_x + bar_w + int(10 * scale), armor_y - 2))

        # 等级和分数（状态栏左侧，不与右侧文字冲突）
        level_text = self.game.font.render(f"Lv.{player.level}", True, GOLD)
        self.screen.blit(level_text, (bar_x - level_text.get_width() - int(15*scale), hp_y + 3))
        # v2.22.13 分数全模式显示；加分瞬间脉冲放大+提亮，强化击杀爽感（无脉冲时零缩放开销）
        _pulse = float(getattr(self.game, "_score_pulse", 0.0) or 0.0)
        _pulse = max(0.0, min(1.0, _pulse))
        _score_col = (
            int(GOLD[0] + (255 - GOLD[0]) * _pulse),
            int(GOLD[1] + (255 - GOLD[1]) * _pulse),
            int(GOLD[2] + (235 - GOLD[2]) * _pulse),
        )
        _score_surf = self.game.font.render(
            f"分:{int(player.score)}", True, _score_col).convert_alpha()
        _score_surf.set_alpha(int(210 + 45 * _pulse))
        _score_right = bar_x - int(15 * scale)
        _score_top = hp_y + int(25 * scale)
        if _pulse > 0.02:
            _k = 1.0 + 0.30 * _pulse
            _score_surf = pygame.transform.smoothscale(
                _score_surf,
                (max(1, int(_score_surf.get_width() * _k)),
                 max(1, int(_score_surf.get_height() * _k))))
        self.screen.blit(_score_surf, _score_surf.get_rect(
            topright=(_score_right, _score_top)))

        # ========== 左上角信息区（武器/技能/投掷物） ==========
        weapon = player.get_current_weapon()
        info_y = int(12 * scale)
        weapon_text = self.game.font_small.render(f"{weapon.name} Lv.{weapon.level}", True, WHITE)
        self.screen.blit(weapon_text, (ox + int(12*scale), oy + info_y))
        info_y += int(20 * scale)
        if hasattr(weapon, 'get_ammo_text'):
            ammo_text = self.game.font_small.render(weapon.get_ammo_text(), True, (180, 180, 180))
            self.screen.blit(ammo_text, (ox + int(12*scale), oy + info_y))
            info_y += int(18 * scale)
        if len(player.weapons) > 1:
            switch_text = self.game.font_small.render(f"R切换({len(player.weapons)})", True, (120, 120, 120))
            self.screen.blit(switch_text, (ox + int(12*scale), oy + info_y))
            info_y += int(18 * scale)
        skill = player.skill_tree.get_skill(self.game.selected_skill)
        if skill:
            skill_text = self.game.font_small.render(f"技能:{skill.name}(G)", True, GOLD)
            self.screen.blit(skill_text, (ox + int(12*scale), oy + info_y))
            info_y += int(18 * scale)
        t_type = self.game.selected_throwable
        t_name = self.game.throwable_names.get(t_type, "?")
        t_color = self.game.throwable_colors.get(t_type, ORANGE)
        t_count = getattr(player, 'throwables', {}).get(t_type, 0)
        total_throwables = sum(getattr(player, 'throwables', {}).values())
        if total_throwables > 0:
            throw_text = self.game.font_small.render(f"投掷:{t_name}x{t_count}(Q/E)", True, t_color)
        else:
            throw_text = self.game.font_small.render("投掷:无", True, (100, 100, 100))
        self.screen.blit(throw_text, (ox + int(12*scale), oy + info_y))

        # ========== 键控模式：下一个技能/武器提示 ==========
        if self.game.config.control_mode == ControlMode.KEYBOARD:
            hint_y = screen_h - int(120 * scale)
            unlocked_skills = self.game._get_unlocked_skills()
            if len(unlocked_skills) > 0:
                curr_idx = unlocked_skills.index(self.game.selected_skill) if self.game.selected_skill in unlocked_skills else -1
                next_skill_type = unlocked_skills[(curr_idx + 1) % len(unlocked_skills)]
                next_skill = player.skill_tree.get_skill(next_skill_type)
                next_skill_name = next_skill.name if next_skill else "空"
                ns_text = self.game.font_small.render(f"Tab切换: {next_skill_name}", True, AMBER)
                self.screen.blit(ns_text, (int(12*scale), hint_y))
                hint_y += int(18 * scale)
            if len(player.weapons) > 1:
                next_weapon = player.weapons[(player.current_weapon_idx + 1) % len(player.weapons)]
                nw_text = self.game.font_small.render(f"R切换: {next_weapon.name}", True, PURPLE)
                self.screen.blit(nw_text, (int(12*scale), hint_y))

        # ========== 状态行（防爆套装/冷却等，左上角信息区下方） ==========
        status_lines = []
        riot = player.riot_gear
        if self.game.riot_anim_state == "equipping":
            progress = 1 - (self.game.riot_anim_timer / self.game.riot_anim_duration)
            status_lines.append(f"防爆装备中... {int(progress*100)}%")
        elif self.game.riot_anim_state == "unequipping":
            progress = 1 - (self.game.riot_anim_timer / self.game.riot_anim_duration)
            status_lines.append(f"防爆卸下中... {int(progress*100)}%")
        elif riot.equipped:
            status_lines.append("[OK] 防爆套装已装备")
            if riot.shield_broken:
                status_lines.append("[!] 观察窗已破碎")
            else:
                vw_ratio = riot.viewing_window_hp / riot.max_viewing_window_hp
                status_lines.append(f"观察窗: {int(vw_ratio*100)}%")
            if riot.has_debuff:
                status_lines.append("[!]装备超时，移动减速")
            status_lines.append(f"盾牌体力: {int(riot.stamina)}")
        elif riot.riot_gear_cd_timer > 0:
            status_lines.append(f"防爆套装冷却: {riot.riot_gear_cd_timer:.1f}s")

        if self.game.config.control_mode == ControlMode.KEYBOARD:
            if hasattr(weapon, "shoot_cd_timer") and weapon.shoot_cd_timer > 0:
                status_lines.append(f"射击冷却: {weapon.shoot_cd_timer:.2f}s")
            if hasattr(weapon, "reload_timer") and weapon.reload_timer > 0:
                status_lines.append(f"换弹: {weapon.reload_timer:.1f}s")
            for sk_type, cd_left in player.active_skills.items():
                sk_obj = player.skill_tree.get_skill(sk_type)
                sk_name = sk_obj.name if sk_obj else str(sk_type)
                status_lines.append(f"[{sk_name}] CD: {cd_left:.1f}s")

        stat_start_y = info_y + int(24 * scale)
        stat_line_h = int(20 * scale)
        draw_y = stat_start_y
        for line_txt in status_lines:
            surf = self.game.font_small.render(line_txt, True, WHITE)
            self.screen.blit(surf, (int(12*scale), draw_y))
            draw_y += stat_line_h

    def _draw_skill_warning(self, enemy, cam_x, cam_y, scale):
        """技能前摇警示：红色闪烁圈 + 头顶危险标记，便于玩家躲避"""
        import time as _t
        px = int((enemy.x - cam_x) * scale)
        py = int((enemy.y - cam_y) * scale)
        pulse = (math.sin(_t.time() * 8) + 1) / 2  # 0-1 闪烁
        r = int((enemy.size + 14) * scale)
        ring_w = max(2, int(3 * scale))
        ring = pygame.Surface((r * 2 + 8, r * 2 + 8), pygame.SRCALPHA)
        pygame.draw.circle(ring, (255, 40, 40, int(220 - 120 * pulse)), (r + 4, r + 4), r, ring_w)
        self.screen.blit(ring, (px - r - 4, py - r - 4))
        # 顶部警告文字
        warn = self.game.font_large.render("!", True, (255, 60, 60))
        self.screen.blit(warn, (px - warn.get_width() // 2, py - r - int(30 * scale)))
        label = self.game.font_small.render("危险!", True, (255, 80, 80))
        self.screen.blit(label, (px - label.get_width() // 2, py - r - int(50 * scale)))

    def _draw_buff_bar(self):
        """绘制Buff状态栏 - 右上角图标+剩余时间，悬停/触摸显示详情"""
        player = self.game.player
        if not player:
            return
        buffs = player.buff_manager.get_active_buffs()
        if not buffs:
            return

        scale = self.game.scale
        icon_size = int(36 * scale)
        gap = int(4 * scale)
        padding = int(8 * scale)
        start_x = self.game.scaled_width - padding
        start_y = padding

        # 获取鼠标/触摸位置
        mouse_x, mouse_y = pygame.mouse.get_pos()
        # 触控模式下用最后触摸位置
        if hasattr(self.game, 'last_touch_pos') and self.game.last_touch_pos:
            mouse_x, mouse_y = self.game.last_touch_pos

        hovered_buff = None
        hovered_rect = None

        for i, buff in enumerate(buffs):
            # 从右向左排列
            x = start_x - (i + 1) * icon_size - i * gap
            y = start_y
            rect = pygame.Rect(x, y, icon_size, icon_size)

            # 背景
            bg_color = (*buff.color[:3], 180)
            bg_surf = pygame.Surface((icon_size, icon_size), pygame.SRCALPHA)
            pygame.draw.rect(bg_surf, bg_color, (0, 0, icon_size, icon_size), border_radius=6)
            # 边框：debuff红色，buff绿色
            border_color = RED if buff.is_debuff else GREEN
            pygame.draw.rect(bg_surf, (*border_color[:3], 220), (0, 0, icon_size, icon_size), 2, border_radius=6)
            self.screen.blit(bg_surf, (x, y))

            # 图标文字：去掉[]括号，取前3个有效字符
            raw_icon = buff.icon.strip("[](){}") if buff.icon else buff.name
            icon_text = raw_icon[:3] if raw_icon else "?"
            icon_surf = self.game.font_small.render(icon_text, True, WHITE)
            icon_rect = icon_surf.get_rect(center=(x + icon_size // 2, y + icon_size // 2 - int(3 * scale)))
            self.screen.blit(icon_surf, icon_rect)

            # 剩余时间条（底部）
            if buff.duration is not None and buff.duration > 0:
                ratio = max(0, buff.remaining / buff.duration)
                bar_w = icon_size - 4
                bar_h = max(2, int(4 * scale))
                bar_x = x + 2
                bar_y = y + icon_size - bar_h - 2
                pygame.draw.rect(self.screen, (*GRAY[:3], 150), (bar_x, bar_y, bar_w, bar_h))
                bar_color = RED if buff.is_debuff else GREEN
                pygame.draw.rect(self.screen, bar_color, (bar_x, bar_y, int(bar_w * ratio), bar_h))

            # 层数
            if buff.stacks > 1:
                stack_text = self.game.font_small.render(str(buff.stacks), True, GOLD)
                self.screen.blit(stack_text, (x + icon_size - stack_text.get_width() - 2, y + 1))

            # 悬停检测
            if rect.collidepoint(mouse_x, mouse_y):
                hovered_buff = buff
                hovered_rect = rect

        # 绘制悬停详情
        if hovered_buff and hovered_rect:
            self._draw_buff_tooltip(hovered_buff, hovered_rect)

    def _draw_buff_tooltip(self, buff, icon_rect):
        """绘制Buff详情提示框"""
        scale = self.game.scale
        sw = self.game.scaled_width

        lines = []
        lines.append((buff.name, GOLD if not buff.is_debuff else RED))
        lines.append((buff.description, LIGHT_GRAY))
        if buff.duration is not None:
            time_str = f"剩余: {buff.remaining:.1f}s"
            lines.append((time_str, GRAY))
        if buff.stacks > 1:
            lines.append((f"层数: {buff.stacks}", GOLD))

        # 计算提示框大小
        max_w = 0
        total_h = 0
        rendered = []
        for text, color in lines:
            surf = self.game.font_small.render(text, True, color)
            rendered.append(surf)
            max_w = max(max_w, surf.get_width())
            total_h += surf.get_height() + 2

        pad = int(8 * scale)
        tip_w = max_w + pad * 2
        tip_h = total_h + pad * 2

        # 位置：图标下方，避免超出屏幕
        tip_x = icon_rect.centerx - tip_w // 2
        tip_y = icon_rect.bottom + int(4 * scale)
        if tip_x + tip_w > sw:
            tip_x = sw - tip_w - int(4 * scale)
        if tip_x < 0:
            tip_x = int(4 * scale)

        # 背景
        tip_surf = pygame.Surface((tip_w, tip_h), pygame.SRCALPHA)
        pygame.draw.rect(tip_surf, (*CHARCOAL[:3], 230), (0, 0, tip_w, tip_h), border_radius=6)
        pygame.draw.rect(tip_surf, (*GRAY[:3], 150), (0, 0, tip_w, tip_h), 1, border_radius=6)
        self.screen.blit(tip_surf, (tip_x, tip_y))

        # 文字
        cy = tip_y + pad
        for surf in rendered:
            self.screen.blit(surf, (tip_x + pad, cy))
            cy += surf.get_height() + 2

    def _draw_trauma_effect(self, player=None):
        """绘制创伤效果 - 高性能版：预渲染缓存+血渍池+简化流淌（v2.5.2 双人按视口玩家）"""
        player = player or self.game.player
        if not player:
            return
        
        # v2.6.5 性能优化：倒地玩家不渲染创伤效果
        if getattr(player, 'downed', False):
            return

        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        trauma = player.trauma

        # 流血debuff额外增强创伤感
        bleed_mult = 1.0
        if player.buff_manager.has_buff(BuffType.BLEED):
            bleed_mult = 1.4
        if player.buff_manager.has_buff(BuffType.BURN):
            bleed_mult = max(bleed_mult, 1.2)

        effective_trauma = min(1.0, trauma * bleed_mult)

        if effective_trauma <= 0.01 and not self.game.screen_blood:
            return

        # === 1. 边缘渐变：按「创伤档位」整档缓存（v2.16.4 重做）===
        # 旧实现每当前档位变化 ≥2 就重建整屏 SRCALPHA + 240 次 draw.rect，
        # 受伤时 trauma 一直在抖 → 每帧重建一次 → 一到受伤就掉帧。
        # 现在每个档位（0.1 粒度）只构建一次并长期复用，受伤时只剩 1 次 blit。
        _lvl = max(0, min(10, int(effective_trauma * 10)))
        if _lvl <= 0 and not self.game.screen_blood:
            self.game.screen_blood = []
            return
        if not hasattr(self, '_trauma_edge_cache'):
            self._trauma_edge_cache = _sc.cdict("trauma_edge")
        _edge_key = (_lvl, sw, sh)
        _edge_surf = self._trauma_edge_cache.get(_edge_key)
        if _edge_surf is None:
            _t = _lvl / 10.0
            edge_width = max(1, min(60, int(100 * scale * _t)))
            alpha = int(200 * _t)
            _edge_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
            for i in range(edge_width):
                a = int(alpha * (1 - i / edge_width) ** 0.6)
                c = (180, 10, 10, a)
                pygame.draw.rect(_edge_surf, c, (0, i, sw, 1))
                pygame.draw.rect(_edge_surf, c, (0, sh - 1 - i, sw, 1))
                pygame.draw.rect(_edge_surf, c, (i, 0, 1, sh))
                pygame.draw.rect(_edge_surf, c, (sw - 1 - i, 0, 1, sh))
            self._trauma_edge_cache[_edge_key] = _edge_surf
        if _lvl > 0:
            self.game.screen.blit(_edge_surf, (0, 0))

        # === 2. 预渲染血渍模板缓存（按半径分级，避免每帧创建Surface）===
        if not hasattr(self, '_blood_template_cache'):
            self._blood_template_cache = _sc.cdict("blood_tmpl")
        # 血渍最大数量根据画质调整
        q = self.game.config.graphics_quality
        MAX_BLOOD = 12 if q == "performance" else 25 if q == "balanced" else 40
        drip_enabled = q != "performance"

        # 受伤时添加新血渍
        if not hasattr(self, '_last_trauma'):
            self._last_trauma = 0
        trauma_delta = trauma - self._last_trauma
        self._last_trauma = trauma
        if trauma_delta > 0.05:
            # v2.5.2 高伤害卡顿加固：每次至多新增3个血渍（大伤害瞬间曾一次性爆量）
            num_new = min(3, int(trauma_delta * 15) + 1, MAX_BLOOD - len(self.game.screen_blood))
            for _ in range(max(0, num_new)):
                sx = random.randint(0, sw)
                sy = random.randint(0, int(sh * 0.55))
                sr = random.randint(5, max(7, int(25 * scale * effective_trauma)))
                drip = random.uniform(8, 30) * scale
                self.game.screen_blood.append([sx, sy, sr, 180, drip, 0])

        # 更新和绘制血渍（使用预渲染模板）
        dt = 1 / 60
        alive_blood = []
        for bx, by, br, ba, drip, boff in self.game.screen_blood:
            boff += drip * dt
            new_y = by + boff
            ba -= 12 * dt
            if ba <= 0 or new_y > sh + br:
                continue
            # 使用缓存的血渍模板（alpha 按 16 分桶量化：alpha 每帧衰减但缓存可命中，
            # 大伤害大量血渍时不再每帧重建 Surface —— 修复受伤卡顿）
            template_key = (br, int(ba // 16) * 16)
            if template_key not in self._blood_template_cache:
                # 限制缓存大小
                blood_surf = pygame.Surface((br * 2, br * 2), pygame.SRCALPHA)
                pygame.draw.circle(blood_surf, (150, 8, 8, int(ba)), (br, br), br)
                self._blood_template_cache[template_key] = blood_surf
            self.game.screen.blit(self._blood_template_cache[template_key], (bx - br, int(new_y) - br))
            # 流淌血柱 - 性能模式关闭
            if drip_enabled and boff > 5:
                drip_h = int(min(boff * 0.6, 60 * scale))
                drip_w = max(2, int(br * 0.25))
                drip_key = (drip_w, int(drip_h // 4) * 4, int(ba // 16) * 16)
                if drip_key not in self._blood_template_cache:
                    drip_surf = pygame.Surface((drip_w * 2, drip_h), pygame.SRCALPHA)
                    for dy in range(0, drip_h, 2):  # 步长2，减少绘制次数
                        a = int(ba * (1 - dy / drip_h) * 0.7)
                        w = int(drip_w * (1 - dy / drip_h * 0.4))
                        pygame.draw.line(drip_surf, (150, 8, 8, a),
                                         (drip_w - w, dy), (drip_w + w, dy))
                    self._blood_template_cache[drip_key] = drip_surf
                self.game.screen.blit(self._blood_template_cache[drip_key], (bx - drip_w, int(new_y)))
            alive_blood.append([bx, by, br, ba, drip, boff])
        self.game.screen_blood = alive_blood

        # === 3. 心跳效果（低血量）===
        hp_ratio = player.hp / player.max_hp if player.max_hp > 0 else 0
        if hp_ratio < 0.3:
            heartbeat = abs(math.sin(pygame.time.get_ticks() / 180)) * effective_trauma * 0.4
            if heartbeat > 0.05:
                hb_key = int(heartbeat * 20)
                if not hasattr(self, '_hb_cache') or self._hb_cache[0] != (hb_key, sw, sh):
                    hb_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
                    hb_surf.fill((180, 8, 8, int(40 * heartbeat)))
                    self._hb_cache = ((hb_key, sw, sh), hb_surf)
                self.game.screen.blit(self._hb_cache[1], (0, 0))
                if heartbeat > 0.7:
                    self.game.camera.shake_intensity = max(self.game.camera.shake_intensity, 2)

        # === 4. 屏幕暗角（预渲染缓存：按 trauma 10 级分桶，不每帧新建全屏 Surface）===
        # v2.1.3 修复：vignette 仅在缓存未命中分支内定义，缓存命中时引用未定义变量
        # 触发 UnboundLocalError（用户报的"v 开头变量 + U 开头错误"，draw_play 1198 行）
        if effective_trauma > 0.5:
            vig_key = (int(effective_trauma * 10), sw, sh)
            if not hasattr(self, '_vig_cache') or self._vig_cache[0] != vig_key:
                vignette = pygame.Surface((sw, sh), pygame.SRCALPHA)
                for r in range(int(min(sw, sh) // 2), int(min(sw, sh) // 2 * 0.3), -10):
                    a = int((effective_trauma - 0.5) * 2 * 30 * (1 - r / (min(sw, sh) // 2)))
                    pygame.draw.rect(vignette, (0, 0, 0, a), (0, 0, sw, sh), border_radius=r)
                self._vig_cache = (vig_key, vignette)
            else:
                # 缓存命中：直接复用已渲染暗角，避免未定义引用
                vignette = self._vig_cache[1]
            self.game.screen.blit(vignette, (0, 0))

    def _draw_lifesteal_effect(self):
        """吸血屏幕效果：暗红色边缘向内收缩脉动"""
        if not hasattr(self.game, 'lifesteal_flash') or self.game.lifesteal_flash <= 0:
            return
        if not self.game.config.render_buff_effects:
            return
        intensity = self.game.lifesteal_flash
        # 呼吸脉动
        pulse = 0.7 + 0.3 * math.sin(pygame.time.get_ticks() * 0.012)
        intensity *= pulse
        sw, sh = self.screen.get_size()
        scale = self.game.scale
        edge_w = int(120 * scale * intensity)
        if edge_w < 2:
            return
        cache_key = (int(intensity * 20), sw, sh)
        if not hasattr(self, '_lifesteal_cache'):
            self._lifesteal_cache = _sc.cdict("lifesteal")
        if cache_key not in self._lifesteal_cache:
            surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
            # 暗红色径向边缘
            for i in range(edge_w, 0, -2):
                a = int(180 * intensity * (1 - i / edge_w) ** 1.5)
                if a <= 0:
                    continue
                pygame.draw.rect(surf, (160, 15, 15, a),
                                 (i, i, sw - i * 2, sh - i * 2), 2)
            self._lifesteal_cache[cache_key] = surf
        self.screen.blit(self._lifesteal_cache[cache_key], (0, 0))

    def _draw_buff_screen_effect(self, player=None):
        """绘制Buff屏幕效果：回血发绿、狂暴动态模糊、燃烧热浪等（v2.5.2 双人按视口玩家）"""
        player = player or self.game.player
        if not player or not hasattr(player, 'buff_manager'):
            return
        if not self.game.config.render_buff_effects:
            return
        
        # v2.6.5 性能优化：倒地玩家不渲染buff屏幕效果
        if getattr(player, 'downed', False):
            return

        scale = self.game.scale
        sw = self.game.scaled_width
        sh = self.game.scaled_height
        bm = player.buff_manager

        # (颜色, 基础强度, 是否呼吸, 特效类型)
        buff_effects = {
            BuffType.REGEN: (LIME, 0.4, True, "glow"),
            BuffType.BERSERK: (CRIMSON, 0.6, True, "berserk"),
            BuffType.BLOOD_FRENZY: ((180, 30, 30), 0.5, True, "berserk"),
            BuffType.BURN: (FIRE_ORANGE, 0.45, False, "heat"),
            BuffType.FREEZE: ((100, 180, 255), 0.5, False, "frost"),
            BuffType.POISON: (POISON_GREEN, 0.4, True, "glow"),
            BuffType.SPEED_BOOST: (CYAN, 0.3, False, "motion"),
            BuffType.HASTE: (CYAN, 0.35, False, "motion"),
            BuffType.SHIELD: ((100, 150, 255), 0.35, True, "glow"),
            BuffType.IRON_SKIN: ((150, 150, 160), 0.3, False, "glow"),
            BuffType.INVINCIBLE: (GOLD, 0.5, True, "glow"),
            BuffType.EMPOWER: (AMBER, 0.35, True, "glow"),
            BuffType.GHOST: ((180, 200, 255), 0.25, True, "glow"),
            BuffType.STUN: ((200, 200, 100), 0.3, False, "stun"),
            BuffType.FEAR: ((120, 50, 180), 0.4, True, "glow"),
            BuffType.CURSE: ((80, 20, 100), 0.35, True, "glow"),
        }

        active_effects = []
        for buff_type, (color, base_intensity, breathe, fx_type) in buff_effects.items():
            if bm.has_buff(buff_type):
                intensity = base_intensity
                if breathe:
                    intensity *= 0.5 + 0.5 * abs(math.sin(pygame.time.get_ticks() / 400))
                active_effects.append((color, intensity, fx_type))

        if not active_effects:
            return

        # 绘制边缘光晕（根据画质调整宽度）
        q = self.game.config.graphics_quality
        if q == "performance":
            edge_width = int(40 * scale)
            # 性能模式只取最强的一个buff效果
            if active_effects:
                active_effects = [max(active_effects, key=lambda e: e[1])]
        elif q == "balanced":
            edge_width = int(60 * scale)
        else:
            edge_width = int(90 * scale)
        for color, intensity, fx_type in active_effects:
            if intensity < 0.05:
                continue
            cache_key = (color[0], color[1], color[2], int(intensity * 20), sw, sh)
            if not hasattr(self, '_buff_edge_cache'):
                self._buff_edge_cache = _sc.cdict("buff_edge")
            if cache_key not in self._buff_edge_cache:
                edge_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
                alpha = int(160 * intensity)
                for i in range(edge_width):
                    a = int(alpha * (1 - i / edge_width) ** 0.5)
                    c = (color[0], color[1], color[2], a)
                    pygame.draw.rect(edge_surf, c, (0, i, sw, 1))
                    pygame.draw.rect(edge_surf, c, (0, sh - 1 - i, sw, 1))
                    pygame.draw.rect(edge_surf, c, (i, 0, 1, sh))
                    pygame.draw.rect(edge_surf, c, (sw - 1 - i, 0, 1, sh))
                self._buff_edge_cache[cache_key] = edge_surf
            self.game.screen.blit(self._buff_edge_cache[cache_key], (0, 0))

        # 狂暴 - 屏幕震动增强
        berserk_intensity = sum(i for c, i, t in active_effects if t == "berserk")
        if berserk_intensity > 0.1:
            self.game.camera.shake_intensity = max(self.game.camera.shake_intensity, 1.5 * berserk_intensity)

        # 燃烧 - 底部热浪
        heat_intensity = sum(i for c, i, t in active_effects if t == "heat")
        if heat_intensity > 0.1:
            heat_offset = int(2 * heat_intensity * math.sin(pygame.time.get_ticks() / 80))
            heat_key = (int(heat_intensity * 20), sw, sh)
            if not hasattr(self, '_heat_cache') or self._heat_cache[0] != heat_key:
                heat_surf = pygame.Surface((sw, int(60 * scale)), pygame.SRCALPHA)
                for y in range(int(60 * scale)):
                    a = int(80 * heat_intensity * (1 - y / (60 * scale)))
                    pygame.draw.line(heat_surf, (255, 120, 30, a), (0, y), (sw, y))
                self._heat_cache = (heat_key, heat_surf)
            self.game.screen.blit(self._heat_cache[1], (0, sh - int(60 * scale) + heat_offset))

        # 冻结 - 冷色调覆盖
        frost_intensity = sum(i for c, i, t in active_effects if t == "frost")
        if frost_intensity > 0.1:
            frost_key = (int(frost_intensity * 20), sw, sh)
            if not hasattr(self, '_frost_cache') or self._frost_cache[0] != frost_key:
                frost_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
                frost_surf.fill((100, 160, 255, int(25 * frost_intensity)))
                self._frost_cache = (frost_key, frost_surf)
            self.game.screen.blit(self._frost_cache[1], (0, 0))

        # 眩晕 - 顶部星星
        stun_intensity = sum(i for c, i, t in active_effects if t == "stun")
        if stun_intensity > 0.1:
            star_y = int(60 * scale)
            for s in range(3):
                angle = pygame.time.get_ticks() / 200 + s * 2.1
                sx = sw // 2 + int(80 * scale * math.cos(angle))
                sy = star_y + int(20 * scale * math.sin(angle))
                star_text = self.game.font.render("*", True, (255, 255, 100))
                self.game.screen.blit(star_text, (sx, sy))

    def _draw_melee_attack(self, cam_x, cam_y, scale, viewport_x=0):
        """v2.9.12 近战：有节奏的**多段连斩**（武侠感）

        三段：一斩横扫 → 二斩反撩 → 三斩力劈。每段含起手蓄力、
        斩击刀光、收势残影；段与段之间有短暂停顿，形成节奏。
        全部直接往主屏幕画（arc/line/polygon），**零 Surface 分配**，
        避免旧版每段建 3 张全屏 Surface 拖慢帧率。
        """
        import math as _math
        g = self.game
        px = int((g.player.x - cam_x) * scale) + viewport_x
        py = int((g.player.y - cam_y) * scale)
        rng = int(getattr(g, 'melee_attack_range', 70) * scale)
        if rng <= 0:
            return
        dur = max(0.01, float(getattr(g, 'melee_attack_duration', 0.3) or 0.3))
        prog = max(0.0, min(1.0,
                  1.0 - float(getattr(g, 'melee_attack_timer', 0.0) or 0.0) / dur))
        base = float(getattr(g, 'melee_attack_angle', 0.0) or 0.0)
        wc = (220, 225, 235)
        try:
            _w = getattr(g, 'melee_attack_weapon', None)
            if _w is not None:
                wc = tuple(getattr(_w, 'color', wc))
        except Exception:
            pass
        hi = tuple(min(255, int(c * 0.55 + 130)) for c in wc[:3])

        # 三段参数：(起始偏移, 扫过角度, 颜色, 段标签)
        segs = [(-0.95, 1.55, hi, "一"), (0.80, -1.45, wc, "二"),
                (-0.35, 1.15, (255, 230, 150), "三")]
        n = len(segs)
        seg_f = prog * n
        cur = min(n - 1, int(seg_f))
        local = seg_f - cur                      # 0..1 段内进度
        for si, (off, sweep, col, _) in enumerate(segs):
            if si > cur:
                break
            if si < cur:
                sp = 1.0                         # 已完成的段：留淡残影
            else:
                sp = local
            a0 = _math.radians(base) + off
            a1 = a0 + sweep * min(1.0, sp * 1.25)
            # 已完成段只留一道细弧，当前段画完整刀光
            width = max(1, int(2 * scale)) if si < cur else max(2, int(7 * scale))
            rect = pygame.Rect(px - rng, py - rng, rng * 2, rng * 2)
            lo, hio = (a0, a1) if a1 >= a0 else (a1, a0)
            try:
                pygame.draw.arc(self.screen, col, rect, lo, hio, width)
            except Exception:
                pass
            if si == cur:
                # 刀光扇形（半透明感用亮边 + 内部淡线模拟，不建 Surface）
                pts = [(px, py)]
                steps = 12
                for k in range(steps + 1):
                    aa = a0 + (a1 - a0) * k / steps
                    pts.append((px + _math.cos(aa) * rng,
                                py + _math.sin(aa) * rng))
                try:
                    pygame.draw.polygon(self.screen, col, pts, max(1, int(2 * scale)))
                except Exception:
                    pass
                # 刀锋线 + 端点高光
                ex = px + _math.cos(a1) * rng
                ey = py + _math.sin(a1) * rng
                pygame.draw.line(self.screen, (255, 255, 255), (px, py),
                                 (int(ex), int(ey)), max(2, int(3 * scale)))
                pygame.draw.circle(self.screen, (255, 255, 255),
                                   (int(ex), int(ey)), max(2, int(4 * scale)))
                # 起手蓄力：段内 0~0.22 画收缩的预备弧
                if local < 0.22:
                    k = local / 0.22
                    rr = int(rng * (1.0 - 0.35 * k))
                    pygame.draw.arc(self.screen, (255, 210, 110),
                                    pygame.Rect(px - rr, py - rr, rr * 2, rr * 2),
                                    a0 - 0.4, a0 + 0.4, max(1, int(3 * scale)))
        # 段数指示（三颗小点，当前段高亮）
        for i in range(n):
            c = (255, 225, 120) if i == cur else (90, 100, 115)
            pygame.draw.circle(self.screen, c,
                               (px - 14 + i * 14, py + int(20 * scale)),
                               max(2, int(3 * scale)))
        # 电锯：额外旋转锯齿（保留原特性）
        try:
            _w = getattr(g, 'melee_attack_weapon', None)
            if _w is not None and getattr(_w, 'weapon_type', None) is not None \
                    and getattr(_w.weapon_type, 'name', '') == 'CHAINSAW':
                for i in range(8):
                    aa = pygame.time.get_ticks() / 50 + i * _math.pi / 4
                    pygame.draw.circle(self.screen, (255, 100, 100),
                                       (int(px + _math.cos(aa) * rng * 0.7),
                                        int(py + _math.sin(aa) * rng * 0.7)),
                                       max(1, int(3 * scale)))
        except Exception:
            pass

    def _draw_frost_zones(self, cam_x, cam_y, scale, viewport_x=0):
        """v2.9.20：冷罐投掷轨迹 + 落地后的淡蓝圆形持续冰冻区。"""
        try:
            _zones = getattr(self.game, 'frost_zones', None) or []
            _cans = getattr(self.game, 'frost_cans', None) or []
            _n = len(_zones) + len(_cans)
            if _n == 0:
                return
            for _z in _zones[:12]:
                _px = int((_z['x'] - cam_x) * scale) + viewport_x
                _py = int((_z['y'] - cam_y) * scale)
                _r = max(6, int(float(_z.get('radius', 96)) * scale))
                _life = max(0.0, 1.0 - float(_z.get('timer', 0)) /
                            max(0.1, float(_z.get('duration', 4.6))))
                _a = int(34 + 40 * _life)
                # 局部小 Surface（不是全屏），淡蓝填充 + 双层冰边 + 霜纹
                _surf = pygame.Surface((_r * 2 + 6, _r * 2 + 6), pygame.SRCALPHA)
                _c = (_r + 3, _r + 3)
                pygame.draw.circle(_surf, (120, 205, 255, _a), _c, _r)
                pygame.draw.circle(_surf, (175, 230, 255, min(210, _a * 3)), _c, _r, 2)
                pygame.draw.circle(_surf, (225, 248, 255, 60), _c, int(_r * 0.62), 1)
                for _i in range(6):
                    _ang = _i * 1.047 + _life * 1.6
                    pygame.draw.line(_surf, (210, 242, 255, 90),
                                     _c, (_c[0] + int(math.cos(_ang) * _r * 0.9),
                                          _c[1] + int(math.sin(_ang) * _r * 0.9)), 1)
                self.screen.blit(_surf, (_px - _c[0], _py - _c[1]))
            for _c in _cans[:12]:
                _px = int((_c['x'] - cam_x) * scale) + viewport_x
                _py = int((_c['y'] - cam_y) * scale)
                _k = min(1.0, float(_c.get('t', 0)) / max(0.01, float(_c.get('dur', 0.65))))
                # 抛物线高度（冷罐飞行的视觉高度）
                _py -= int(math.sin(_k * math.pi) * 34 * scale)
                pygame.draw.circle(self.screen, (165, 225, 255), (_px, _py),
                                   max(3, int(7 * scale)))
                pygame.draw.circle(self.screen, (235, 250, 255), (_px, _py),
                                   max(2, int(4 * scale)))
        except Exception:
            pass

    # ==================== v2.20.0：区域贴图缓存 ====================
    # 核弹/辐射/烟雾这类区域旧版**每帧**新建 pygame.Surface（半径几百像素，
    # 一次核爆叠 6 个区 → 每帧几 MB 的 SRCALPHA 分配），这是核爆卡顿的主因。
    # 现在按 (种类, 半径桶, 透明度桶) 缓存预制好的面，绘制时只做 blit。
    _ZONE_SURF_CACHE = _sc.cdict("zone_surf")
    # v2.20.1：草丛缺氧黑幕缓存（分屏两视口各自尺寸都会命中）
    _suffocation_cache = _sc.cdict("suffocation")
    _ZONE_SURF_LIMIT = 96

    def _zone_surface(self, kind, radius_px, alpha, scale, builder):
        """取缓存的区域贴图；radius_px 按 8px 分桶，alpha 按 8 分桶"""
        _r = max(4, int(radius_px))
        _rb = max(4, (int(_r // 8) + 1) * 8)       # 向上取整到 8 的倍数
        _ab = max(8, min(240, (int(alpha // 8) + 1) * 8))
        _key = (kind, _rb, _ab, int(float(scale) * 10))
        _surf = self._ZONE_SURF_CACHE.get(_key)
        if _surf is None:
            if len(self._ZONE_SURF_CACHE) > self._ZONE_SURF_LIMIT:
                self._ZONE_SURF_CACHE.clear()
            _surf = builder(_rb, _ab)
            self._ZONE_SURF_CACHE[_key] = _surf
        return _surf, _rb

    def _draw_black_holes(self, cam_x, cam_y, scale):
        """v2.20.0：黑洞渲染 —— 纯黑球体 + 引力透镜环 + 旋进的吸积盘

        旧版黑洞在客户端**完全没有绘制**（技能放出来只有一个飘字），
        这里补上真正的视觉：径向渐变的引力场 + 旋转吸积弧 + 事件视界。
        """
        _holes = getattr(self.game, 'black_holes', None) or []
        _orbs = getattr(self.game, 'gravity_orbs', None) or []
        # 飞行中的引力小球
        for orb in _orbs:
            _sx = int((orb['x'] - cam_x) * scale)
            _sy = int((orb['y'] - cam_y) * scale)
            _r = max(5, int(13 * scale))
            if (_sx < -_r * 4 or _sy < -_r * 4
                    or _sx > self.screen.get_width() + _r * 4
                    or _sy > self.screen.get_height() + _r * 4):
                continue
            # 拖尾光晕
            _glow = pygame.Surface((_r * 4, _r * 4), pygame.SRCALPHA)
            pygame.draw.circle(_glow, (120, 60, 200, 46), (_r * 2, _r * 2), _r * 2)
            pygame.draw.circle(_glow, (170, 90, 255, 80), (_r * 2, _r * 2), int(_r * 1.5))
            self.screen.blit(_glow, (_sx - _r * 2, _sy - _r * 2))
            pygame.draw.circle(self.screen, (28, 8, 44), (_sx, _sy), _r)
            pygame.draw.circle(self.screen, (196, 150, 255), (_sx, _sy), _r, max(1, int(2 * scale)))
            pygame.draw.circle(self.screen, (244, 232, 255), (_sx, _sy), max(2, _r // 3))
        if not _holes:
            return
        _t = pygame.time.get_ticks() * 0.001
        for bh in _holes:
            _r_world = float(bh.get('radius', 150))
            _sx = int((bh['x'] - cam_x) * scale)
            _sy = int((bh['y'] - cam_y) * scale)
            _r = max(6, int(_r_world * scale))
            if (_sx < -_r * 2 or _sy < -_r * 2
                    or _sx > self.screen.get_width() + _r * 2
                    or _sy > self.screen.get_height() + _r * 2):
                continue
            _age = float(bh.get('age', 0.0))
            _grow = min(1.0, 0.35 + _age / 0.4)          # 生成时的"张开"动画

            def _build_well(_rb, _ab, _g=_grow):
                _s = pygame.Surface((_rb * 2, _rb * 2), pygame.SRCALPHA)
                # 引力场：从中心向外的紫色径向层（10 层同心圆，无逐像素运算）
                _layers = 10
                for _i in range(_layers, 0, -1):
                    _lr = int(_rb * (_i / _layers) * _g)
                    if _lr <= 0:
                        continue
                    _a = int(_ab * (0.10 + 0.30 * (1.0 - _i / _layers)))
                    pygame.draw.circle(_s, (86, 40, 150, min(160, _a)), (_rb, _rb), _lr)
                return _s

            _surf, _rb = self._zone_surface('bh_well', _r * _grow, 120, scale, _build_well)
            self.screen.blit(_surf, (_sx - _rb, _sy - _rb))
            # 事件视界（纯黑）
            _core = max(4, int(_r * 0.30 * _grow))
            pygame.draw.circle(self.screen, (4, 2, 8), (_sx, _sy), _core)
            # 引力透镜环（亮边）
            _lens = max(_core + 2, int(_r * 0.36 * _grow))
            _pulse = 0.5 + 0.5 * math.sin(_t * 4.0)
            pygame.draw.circle(self.screen, (188, 140, 255), (_sx, _sy), _lens,
                               max(2, int((1.6 + _pulse) * scale)))
            # 吸积盘：3 条旋转弧（每帧仅 3 次 arc，开销极低）
            _spin = float(bh.get('spin', 0.0))
            for _k in range(3):
                _base = _spin + _k * (2 * math.pi / 3)
                _rect = pygame.Rect(_sx - _rb, _sy - _rb, _rb * 2, _rb * 2)
                try:
                    pygame.draw.arc(self.screen, (150 + 30 * _k, 90, 240),
                                    _rect, _base, _base + 0.9 + 0.25 * _k,
                                    max(2, int(2 * scale)))
                except Exception:
                    pass
            # 内旋粒子快速收束（视觉上"被吸进去"）
            if int(_t * 12) % 2 == 0:
                for _k in range(4):
                    _a2 = _spin * 1.7 + _k * (math.pi / 2)
                    _rr = _r * (0.55 + 0.35 * ((_t * 0.9 + _k * 0.25) % 1.0))
                    pygame.draw.circle(self.screen, (214, 186, 255),
                                       (int(_sx + math.cos(_a2) * _rr),
                                        int(_sy + math.sin(_a2) * _rr)),
                                       max(1, int(1.6 * scale)))

    def _draw_fire_zones(self, cam_x, cam_y, scale):
        """绘制燃烧区域（v2.20.0：贴图按半径/透明度分桶缓存，不再每帧新建）"""
        import pygame
        if not hasattr(self.game, 'fire_zones') or not self.game.fire_zones:
            return
        for zone in self.game.fire_zones:
            sx = int((zone["x"] - cam_x) * scale)
            sy = int((zone["y"] - cam_y) * scale)
            r = max(4, int(zone["radius"] * scale))
            if sx < -r or sy < -r or sx > self.screen.get_width() + r or sy > self.screen.get_height() + r:
                continue
            alpha = min(120, int(80 + zone["timer"] * 5))

            def _build(_rb, _ab):
                glow = pygame.Surface((_rb * 2, _rb * 2), pygame.SRCALPHA)
                pygame.draw.circle(glow, (255, 100, 20, _ab), (_rb, _rb), _rb)
                pygame.draw.circle(glow, (255, 200, 50, _ab // 2), (_rb, _rb), int(_rb * 0.7))
                return glow

            surf, rb = self._zone_surface('fire', r, alpha, scale, _build)
            self.screen.blit(surf, (sx - rb, sy - rb))
            pygame.draw.circle(self.screen, (255, 140, 30), (sx, sy), r, max(2, int(3 * scale)))

    def _draw_smoke_zones(self, cam_x, cam_y, scale):
        """绘制烟雾区域（v2.20.0：贴图缓存；烟雾半径很大时最吃 CPU）"""
        import pygame
        if not hasattr(self.game, 'smoke_zones') or not self.game.smoke_zones:
            return
        for zone in self.game.smoke_zones:
            sx = int((zone["x"] - cam_x) * scale)
            sy = int((zone["y"] - cam_y) * scale)
            r = max(4, int(zone["radius"] * scale))
            if sx < -r or sy < -r or sx > self.screen.get_width() + r or sy > self.screen.get_height() + r:
                continue
            # v2.9.34：烟雾内实体不渲染，烟体本身加浓以遮住地面
            alpha = min(225, int(150 + zone["timer"] * 5))

            def _build(_rb, _ab):
                smoke = pygame.Surface((_rb * 2, _rb * 2), pygame.SRCALPHA)
                pygame.draw.circle(smoke, (150, 150, 150, _ab), (_rb, _rb), _rb)
                pygame.draw.circle(smoke, (180, 180, 180, _ab // 2), (_rb, _rb), int(_rb * 0.6))
                return smoke

            surf, rb = self._zone_surface('smoke', r, alpha, scale, _build)
            self.screen.blit(surf, (sx - rb, sy - rb))

    def _draw_radiation_zones(self, cam_x, cam_y, scale):
        """v2.9.34：核辐射区域。

        v2.22.10 性能：旧版用 _zone_surface 缓存一张 (2r)² 的 SRCALPHA 大 Surface，
        核弹辐射半径可达数千像素，单张近 9000px 见方（数百 MB 级），每帧 blit 巨型
        表面是核爆卡顿主因。按反馈改为直接在屏幕上画几道空心圆环（无填充、无大表面），
        中心保留一个小辐射标记。
        """
        _zs = getattr(self.game, 'radiation_zones', None) or []
        if not _zs:
            return
        _now = float(getattr(self.game, 'play_time', 0.0) or 0.0)
        _sw, _sh = self.screen.get_size()
        for z in _zs:
            _sx = int((z["x"] - cam_x) * scale)
            _sy = int((z["y"] - cam_y) * scale)
            _r = max(4, int(z["radius"] * scale))
            if _sx < -_r or _sy < -_r or _sx > _sw + _r or _sy > _sh + _r:
                continue
            _pulse = 0.5 + 0.5 * math.sin(_now * 3.2 + float(z.get("x", 0.0)) * 0.01)
            # 两道空心环：外圈亮、内圈暗，宽度随缩放但封顶，避免超大半径时粗成一片
            _w_outer = max(2, min(10, int(5 * scale)))
            _w_inner = max(1, min(6, int(2.5 * scale)))
            _outer = (
                int(96 + 70 * _pulse),
                int(190 + 45 * _pulse),
                int(70 + 30 * _pulse),
            )
            pygame.draw.circle(self.screen, _outer, (_sx, _sy), _r, _w_outer)
            pygame.draw.circle(self.screen, (70, 140, 55),
                               (_sx, _sy), max(2, int(_r * 0.72)), _w_inner)
            # 中心小辐射三叶标记（尺寸封顶，避免大区域里图标也变得巨大）
            _cr = max(5, min(40, int(_r * 0.10)))
            pygame.draw.circle(self.screen, (200, 255, 120), (_sx, _sy), _cr)
            for _k in range(3):
                _a = -math.pi / 2 + _k * (2 * math.pi / 3)
                pygame.draw.circle(
                    self.screen, (90, 200, 50),
                    (int(_sx + math.cos(_a) * _cr * 1.7),
                     int(_sy + math.sin(_a) * _cr * 1.7)),
                    max(3, _cr // 2))

    def _draw_airstrike_planes(self, cam_x, cam_y, scale):
        """绘制空袭飞机

        v2.9.12：删掉函数内的 `import pygame` / `import math`。
        模块顶部已导入二者；函数内 import 会让名字被编译成**局部变量**，
        而 `angle = math.atan2(...)` 位于 import 之前 → UnboundLocalError
        打断整帧（与 v2.9.10 的 GameState 崩溃同一根因）。
        """
        if not hasattr(self.game, 'airstrikes') or not self.game.airstrikes:
            return
        for strike in self.game.airstrikes:
            if strike.get("type") != "plane_run":
                continue
            if strike["phase"] == "done":
                continue
            px = int((strike["plane_x"] - cam_x) * scale)
            py = int((strike["plane_y"] - cam_y) * scale)
            # 飞机机身
            plane_size = int(30 * scale)
            angle = math.atan2(strike["plane_vy"], strike["plane_vx"])
            # 绘制飞机三角形
            p1 = (px + math.cos(angle) * plane_size, py + math.sin(angle) * plane_size)
            p2 = (px + math.cos(angle + 2.5) * plane_size * 0.7, py + math.sin(angle + 2.5) * plane_size * 0.7)
            p3 = (px + math.cos(angle - 2.5) * plane_size * 0.7, py + math.sin(angle - 2.5) * plane_size * 0.7)
            pygame.draw.polygon(self.screen, (80, 80, 90), [p1, p2, p3])
            pygame.draw.polygon(self.screen, (120, 120, 130), [p1, p2, p3], max(1, int(2 * scale)))
            # 机翼
            wing_len = plane_size * 0.8
            perp_angle = angle + math.pi / 2
            wx1 = (px + math.cos(perp_angle) * wing_len, py + math.sin(perp_angle) * wing_len)
            wx2 = (px - math.cos(perp_angle) * wing_len, py - math.sin(perp_angle) * wing_len)
            pygame.draw.line(self.screen, (80, 80, 90), wx1, wx2, max(2, int(4 * scale)))
            # 轰炸目标标记线
            if strike["phase"] == "incoming":
                for bomb in strike["bombs"]:
                    bx = int((bomb["x"] - cam_x) * scale)
                    by = int((bomb["y"] - cam_y) * scale)
                    pygame.draw.circle(self.screen, (255, 50, 50, 150), (bx, by), int(15 * scale), max(1, int(2 * scale)))

    def _draw_ads_tracers(self, cam_x, cam_y, scale):
        """v2.10.7：机炮防空拦截弹轨迹（炮位 → 来袭导弹），0.22 秒的亮线 + 弹头。"""
        # v2.10.9：飞行中的拦截弹（发射后 0.14s 才抵达导弹）
        for ic in list(getattr(self.game, "ads_interceptors", []) or []):
            try:
                _k = min(1.0, max(0.0, float(ic.get("t", 0.0)) / max(0.05, float(ic.get("dur", 0.14)))))
                _x0 = (float(ic["x0"]) - cam_x) * scale
                _y0 = (float(ic["y0"]) - cam_y) * scale
                _x1 = (float(ic["x1"]) - cam_x) * scale
                _y1 = (float(ic["y1"]) - cam_y) * scale
                _hx = _x0 + (_x1 - _x0) * _k
                _hy = _y0 + (_y1 - _y0) * _k
                pygame.draw.line(self.screen, (255, 226, 150), (int(_x0), int(_y0)),
                                 (int(_hx), int(_hy)), max(1, int(2 * scale)))
                pygame.draw.circle(self.screen, (255, 250, 225), (int(_hx), int(_hy)),
                                   max(2, int(3 * scale)))
                pygame.draw.circle(self.screen, (255, 200, 90), (int(_hx), int(_hy)),
                                   max(3, int(6 * scale)), 1)
            except Exception:
                continue
        _trs = getattr(self.game, "ads_tracers", None)
        if not _trs:
            return
        for tr in _trs:
            try:
                k = min(1.0, max(0.0, float(tr.get("t", 0.0)) / float(tr.get("dur", 0.22))))
            except Exception:
                k = 1.0
            x0 = (float(tr["x0"]) - cam_x) * scale
            y0 = (float(tr["y0"]) - cam_y) * scale
            x1 = (float(tr["x1"]) - cam_x) * scale
            y1 = (float(tr["y1"]) - cam_y) * scale
            hx = x0 + (x1 - x0) * k
            hy = y0 + (y1 - y0) * k
            _a = 1.0 - k * 0.55
            _col = (int(255 * _a), int(235 * _a + 10), int(150 * _a + 20))
            pygame.draw.line(self.screen, _col, (int(x0), int(y0)), (int(hx), int(hy)),
                             max(2, int(3 * scale)))
            pygame.draw.circle(self.screen, (255, 245, 215), (int(hx), int(hy)),
                              max(2, int(4 * scale)))
            pygame.draw.circle(self.screen, _col, (int(hx), int(hy)),
                              max(4, int(8 * scale)), max(1, int(1 * scale)))

    def _draw_v215_entities(self, cam_x, cam_y, scale):
        """v2.15.0 新增表现：声呐锥、无人机蜂群、巡航弹与导弹视角雷达。"""
        _sw, _sh = self.screen.get_size()
        # ---- 声呐波 ----
        for _r in list(getattr(self.game, "scan_rings", []) or []):
            try:
                _p = max(0.0, min(1.0, float(_r.get("t", 0.0)) / max(0.01, float(_r.get("dur", 0.8)))))
                _rr = int(float(_r.get("range", 4500.0)) * _p * scale)
                _cx = int((float(_r["x"]) - cam_x) * scale)
                _cy = int((float(_r["y"]) - cam_y) * scale)
                if _r.get("final"):
                    if _rr > 4:
                        pygame.draw.circle(self.screen, (110, 220, 255), (_cx, _cy), _rr, max(1, int(3 * scale)))
                else:
                    _half = float(_r.get("half", math.radians(55)))
                    _ang = float(_r.get("angle", 0.0))
                    _a1, _a2 = _ang - _half, _ang + _half
                    if _rr > 4:
                        _pts = [(_cx, _cy)]
                        for _i in range(13):
                            _aa = _a1 + (_a2 - _a1) * (_i / 12.0)
                            _pts.append((int(_cx + math.cos(_aa) * _rr), int(_cy + math.sin(_aa) * _rr)))
                        pygame.draw.polygon(self.screen, (110, 220, 255), _pts, max(1, int(2 * scale)))
            except Exception:
                continue
        # ---- 游隼蜂群（v2.15.1：机身/机翼/旋翼/尾焰/阴影）----
        for _dr in list(getattr(self.game, "drone_swarm", []) or []):
            try:
                if not _dr.get("alive", True):
                    continue
                _dx = int((float(_dr["x"]) - cam_x) * scale)
                _dy = int((float(_dr["y"]) - cam_y) * scale)
                _aa = float(_dr.get("angle", 0.0))
                _sz = max(6.0, 10.0 * scale)
                _ca, _sa = math.cos(_aa), math.sin(_aa)
                # 地面阴影
                pygame.draw.ellipse(self.screen, (20, 22, 24),
                                    (_dx - int(_sz * 1.4), _dy + int(_sz * 0.7),
                                     int(_sz * 2.6), int(_sz * 0.8)))
                # 后掠机翼
                _wing = [(0.35, 0.0), (-0.5, 1.25), (-0.72, 0.15),
                         (-0.2, 0.0), (-0.72, -0.15), (-0.5, -1.25)]
                _wp = []
                for _fx, _fy in _wing:
                    _wx = _dx + _ca * _fx * _sz - _sa * _fy * _sz
                    _wy = _dy + _sa * _fx * _sz + _ca * _fy * _sz
                    _wp.append((int(_wx), int(_wy)))
                pygame.draw.polygon(self.screen, (208, 214, 220), _wp)
                pygame.draw.polygon(self.screen, (88, 96, 104), _wp, max(1, int(1.4 * scale)))
                # 机身
                _nose = (_dx + _ca * _sz * 1.35, _dy + _sa * _sz * 1.35)
                _tail = (_dx - _ca * _sz * 0.95, _dy - _sa * _sz * 0.95)
                pygame.draw.line(self.screen, (245, 196, 90), (int(_tail[0]), int(_tail[1])),
                                 (int(_nose[0]), int(_nose[1])), max(3, int(4.5 * scale)))
                pygame.draw.circle(self.screen, (255, 230, 150), (int(_nose[0]), int(_nose[1])),
                                   max(2, int(3 * scale)))
                # 旋翼光斑
                _rot = pygame.time.get_ticks() * 0.02
                for _k in (-1, 1):
                    _rx = _dx + _ca * (-0.15 * _sz) - _sa * (_k * 0.9 * _sz)
                    _ry = _dy + _sa * (-0.15 * _sz) + _ca * (_k * 0.9 * _sz)
                    pygame.draw.circle(self.screen, (120, 200, 255),
                                       (int(_rx), int(_ry)), max(1, int(2 * scale)))
                    pygame.draw.circle(self.screen, (80, 150, 210),
                                       (int(_rx), int(_ry)), max(2, int((3 + math.sin(_rot + _k) * 1.2) * scale)), 1)
                # 尾焰
                _ex = _dx - _ca * _sz * 1.25
                _ey = _dy - _sa * _sz * 1.25
                pygame.draw.circle(self.screen, (255, 150, 60), (int(_ex), int(_ey)), max(2, int(3 * scale)))
                # 耐久
                _hp = float(_dr.get("hp", 1)); _mhp = max(1.0, float(_dr.get("max_hp", 1)))
                if _hp < _mhp:
                    _bw = int(_sz * 2.2); _bh = max(2, int(3 * scale))
                    pygame.draw.rect(self.screen, (50, 20, 20), (_dx - _bw // 2, _dy - int(_sz * 1.6), _bw, _bh))
                    pygame.draw.rect(self.screen, (255, 180, 80), (_dx - _bw // 2, _dy - int(_sz * 1.6), int(_bw * _hp / _mhp), _bh))
            except Exception:
                continue
        # ---- v2.19.0 军犬（被动召唤物）：走预渲染贴图 ----
        try:
            self._draw_dogs(cam_x, cam_y, scale)
        except Exception:
            pass
        # ---- 机动支援：士兵 / 运兵车 / 坦克 / 直升机 ----
        for _u in list(getattr(self.game, "support_units", []) or []):
            try:
                if not _u.get("alive", True):
                    continue
                _ux = int((float(_u["x"]) - cam_x) * scale)
                _uy = int((float(_u["y"]) - cam_y) * scale)
                _aa = float(_u.get("angle", 0.0))
                _kind = _u.get("kind", "rifle")
                _col = _u.get("color", (150, 200, 150))
                if _kind in ("apc", "tank"):
                    _w = int((62 if _kind == "apc" else 88) * scale)
                    _h = int((28 if _kind == "apc" else 48) * scale)
                    _rect = pygame.Rect(_ux - _w // 2, _uy - _h // 2, _w, _h)
                    pygame.draw.rect(self.screen, (18, 20, 18), _rect.move(0, 6), border_radius=5)
                    pygame.draw.rect(self.screen, _col, _rect, border_radius=5)
                    # 车体上装甲条与观察窗
                    pygame.draw.rect(self.screen, tuple(min(255, c + 24) for c in _col),
                                     (_ux - _w // 3, _uy - _h // 3, (_w * 2) // 3, max(3, _h // 4)),
                                     border_radius=2)
                    pygame.draw.rect(self.screen, (60, 65, 55), _rect, max(1, int(2 * scale)), border_radius=5)
                    for _wx in (-0.34, 0.0, 0.34):
                        pygame.draw.circle(self.screen, (30, 33, 30),
                                           (int(_ux + _wx * _w), int(_uy + _h // 2)), max(3, int(5 * scale)))
                    if _kind == "tank":
                        # 炮塔 + 长炮管 + 炮口
                        _tx = _ux + int(math.cos(_aa) * _w * 0.10)
                        _ty = _uy + int(math.sin(_aa) * _h * 0.10)
                        pygame.draw.circle(self.screen, (72, 80, 64), (_tx, _ty), max(7, int(13 * scale)))
                        pygame.draw.circle(self.screen, (100, 108, 84), (_tx, _ty), max(4, int(8 * scale)))
                        _bl = 52
                        _ex = int(_tx + math.cos(_aa) * _bl * scale)
                        _ey = int(_ty + math.sin(_aa) * _bl * scale)
                        pygame.draw.line(self.screen, (48, 52, 44), (_tx, _ty), (_ex, _ey), max(3, int(5 * scale)))
                        pygame.draw.circle(self.screen, (35, 38, 32), (_ex, _ey), max(3, int(4 * scale)))
                    else:
                        # 运兵车：车厢门与顶部天线，明确“只运人不开火”
                        _bx = _ux - int(math.cos(_aa) * _w * 0.36)
                        _by = _uy - int(math.sin(_aa) * _w * 0.36)
                        pygame.draw.line(self.screen, (90, 100, 78), (_bx, _by),
                                         (_bx, _by - int(18 * scale)), max(1, int(2 * scale)))
                else:
                    # v2.16.1：和感染者/新兵种用同一套"圆 + 盔沿弧 + 步枪线"，不再是一颗白圆点脑袋
                    _usize = float(_u.get("size", 16))
                    _r = max(9, int(_usize * scale * 0.95))
                    pygame.draw.ellipse(self.screen, (20, 22, 24),
                                        (_ux - _r, _uy + _r // 2, _r * 2, max(2, _r // 2)))
                    _is_hmg = (str(_u.get("kind", "")) == "hmg")
                    try:
                        from zombie_pkg.unit_art import draw_infantry
                        draw_infantry(self.screen, _ux, _uy, _r, _col, _aa, scale=scale,
                                      officer=bool(_u.get("officer", False)),
                                      heavy=bool(_u.get("heavy", False)) or _is_hmg,
                                      special=(str(_u.get("kind", "")) == "elite"),
                                      flash=float(_u.get("muzzle", 0.0) or 0.0))
                    except Exception:
                        pygame.draw.circle(self.screen, _col, (_ux, _uy), _r)
                        pygame.draw.line(self.screen, (35, 40, 38), (_ux, _uy),
                                         (int(_ux + math.cos(_aa) * _r * 2.2),
                                          int(_uy + math.sin(_aa) * _r * 2.2)), max(1, int(2 * scale)))
                    # v2.22.9：重装持盾兵——身前一面钢盾（图元绘制，不依赖特殊字形）
                    if str(_u.get("kind", "")) == "shield":
                        try:
                            _fx, _fy = math.cos(_aa), math.sin(_aa)
                            _px, _py = -_fy, _fx
                            _cx = _ux + int(_fx * _r * 0.72)
                            _cy = _uy + int(_fy * _r * 0.72)
                            _hw = _r * 0.78
                            _hh = _r * 1.08
                            _pts = [
                                (_cx + _px * _hw, _cy + _py * _hw),
                                (_cx + _fx * _hh * 0.5 + _px * _hw * 0.92,
                                 _cy + _fy * _hh * 0.5 + _py * _hw * 0.92),
                                (_cx + _fx * _hh, _cy + _fy * _hh),
                                (_cx + _fx * _hh * 0.5 - _px * _hw * 0.92,
                                 _cy + _fy * _hh * 0.5 - _py * _hw * 0.92),
                                (_cx - _px * _hw, _cy - _py * _hw),
                            ]
                            _pts = [(int(a), int(b)) for a, b in _pts]
                            pygame.draw.polygon(self.screen, (88, 104, 134), _pts)
                            pygame.draw.polygon(self.screen, (208, 222, 242), _pts,
                                                max(1, int(2 * scale)))
                            pygame.draw.circle(
                                self.screen, (226, 234, 248),
                                (int(_cx + _fx * _hh * 0.22), int(_cy + _fy * _hh * 0.22)),
                                max(2, int(_r * 0.22)))
                        except Exception:
                            pass
                _hp = float(_u.get("hp", 1)); _mhp = max(1.0, float(_u.get("max_hp", 1)))
                if _hp < _mhp:
                    _bw = int((82 if _kind == "tank" else (58 if _kind == "apc" else 34)) * scale)
                    _by = _uy - int((_h // 2 + 14) if _kind in ("apc", "tank") else (22 * scale))
                    pygame.draw.rect(self.screen, (45, 25, 25), (_ux - _bw // 2, _by, _bw, max(3, int(4 * scale))))
                    pygame.draw.rect(self.screen, (120, 220, 140), (_ux - _bw // 2, _by, int(_bw * _hp / _mhp), max(3, int(4 * scale))))
            except Exception:
                continue
        # ---- 支援单位的实体弹丸（v2.16.2：不再是"看不见的瞬发"）----
        for _b in list(getattr(self.game, "support_bullets", []) or []):
            try:
                _bx = int((float(_b["x"]) - cam_x) * scale)
                _by = int((float(_b["y"]) - cam_y) * scale)
                if -60 <= _bx <= self.screen.get_width() + 60 and -60 <= _by <= self.screen.get_height() + 60:
                    _ba = float(_b.get("angle", 0.0))
                    _bc = _b.get("color", (235, 245, 190))
                    _bs = float(_b.get("size", 4))
                    _tl = (18.0 if _b.get("shell") else 11.0) * scale
                    pygame.draw.line(self.screen, _bc,
                                     (_bx - int(math.cos(_ba) * _tl), _by - int(math.sin(_ba) * _tl)),
                                     (_bx, _by), max(1, int(_bs * 0.55 * scale)))
                    pygame.draw.circle(self.screen, _bc, (_bx, _by), max(2, int(_bs * 0.5 * scale)))
                    if _b.get("shell"):
                        pygame.draw.circle(self.screen, (255, 246, 210), (_bx, _by), max(1, int(_bs * 0.26 * scale)))
            except Exception:
                continue
        for _fx in list(getattr(self.game, "support_fx", []) or []):
            try:
                _fxp = max(0.0, 1.0 - float(_fx.get("t", 0)) / max(0.1, float(_fx.get("dur", 3))))
                _hx = int((float(_fx["x"]) - cam_x) * scale)
                _hy = int((float(_fx["y"]) - cam_y) * scale)
                if _fx.get("kind") == "heli":
                    pygame.draw.ellipse(self.screen, (70, 85, 70),
                                        (_hx - int(30 * scale), _hy - int(30 * scale),
                                         int(60 * scale), int(26 * scale)))
                    pygame.draw.line(self.screen, (180, 200, 210), (_hx - int(40 * scale), _hy - int(32 * scale)),
                                     (_hx + int(40 * scale), _hy - int(32 * scale)), max(1, int(2 * scale)))
                    pygame.draw.line(self.screen, (140, 160, 170), (_hx, _hy - int(32 * scale)), (_hx, _hy - int(38 * scale)), 2)
                    pygame.draw.circle(self.screen, (255, 200, 80), (_hx, _hy - int(38 * scale)), max(1, int(2 * scale)))
            except Exception:
                continue
        # ---- 猎隼巡航弹（v2.19.4：多名玩家可同时各控一发，逐发绘制）----
        try:
            _hawk_list = self.game.missiles_all()
        except Exception:
            _hawk_list = []
        for _hawk in _hawk_list:
            try:
                self._draw_hawk_missile(_hawk, cam_x, cam_y, scale)
            except Exception:
                pass
        # ---- 导弹视角 HUD ----
        # v2.18.0：同屏双人时，只有**发射者自己的视口**才显示接管 HUD，
        # 另一个玩家的屏幕不再跟着出现「猎隼巡航弹 HP…」（导弹本体仍然看得见）
        # v2.19.4：HUD 只认「本视口主人自己那发弹」—— 旧版读全局单槽
        # missile_view，P2 一发就把 P1 的 HUD 顶掉（两个屏幕还会共用同一发弹的血量）。
        _hud_owner = getattr(self, '_view_owner', None) or getattr(self.game, "player", None)
        try:
            _gr = self.game.missile_of(_hud_owner)
        except Exception:
            _gr = None
        if isinstance(_gr, dict):
            try:
                _font = _cjk_font(max(14, int(18 * scale)))
                _hp = max(0, int(_gr.get("hp", 0)))
                _mhp = max(1, int(_gr.get("max_hp", 1)))
                # 左上是武器/技能名，导弹 HUD 整体下移，避免叠字
                _y0 = max(int(88 * scale), 88)
                _srf = _font.render(f"猎隼巡航弹  HP {_hp}/{_mhp}", True, (255, 225, 130))
                self.screen.blit(_srf, (24, _y0))
                _srf2 = _cjk_font(max(12, int(14 * scale))).render(
                    "移动键/摇杆操舵 · 射击键主动引爆", True, (235, 235, 235))
                self.screen.blit(_srf2, (24, _y0 + 4 + _srf.get_height()))
                # v2.15.4：显示剩余航时（旧版只看得到血量，不知道导弹还能飞多久）
                _left = max(0.0, float(_gr.get("timer", 0.0) or 0.0))
                _tcol = (255, 110, 90) if _left <= 3.0 else (255, 225, 130)
                _srf3 = _cjk_font(max(12, int(14 * scale))).render(
                    f"剩余航时 {_left:0.1f}s", True, _tcol)
                self.screen.blit(_srf3, (24, _y0 + 8 + _srf.get_height() + _srf2.get_height()))
                _bar_w = int(240 * scale)
                _bar_y = _y0 + 10 + _srf.get_height() + _srf2.get_height() + _srf3.get_height()
                pygame.draw.rect(self.screen, (40, 30, 20), (24, _bar_y, _bar_w, max(5, int(7 * scale))))
                pygame.draw.rect(self.screen, (255, 190, 80), (24, _bar_y, int(_bar_w * _hp / _mhp), max(5, int(7 * scale))))
                # 航时进度条（与血量条并排，短条）
                _tmax = max(1.0, float(_gr.get("timer_max", 0.0) or _gr.get("timer", 1.0) or 1.0))
                _tw = int(_bar_w * 0.62)
                _ty2 = _bar_y + max(5, int(7 * scale)) + max(3, int(4 * scale))
                pygame.draw.rect(self.screen, (26, 30, 40), (24, _ty2, _tw, max(4, int(5 * scale))))
                pygame.draw.rect(self.screen, _tcol, (24, _ty2, int(_tw * min(1.0, _left / _tmax)), max(4, int(5 * scale))))
            except Exception:
                pass

        # ---- 被声呐探测到的玩家告警 ----
        for _p in self.game._alive_players():
            try:
                _wt = float(getattr(_p, "sonar_warning_timer", 0.0) or 0.0)
                if _wt <= 0:
                    continue
                _px = int((_p.x - cam_x) * scale)
                _py = int((_p.y - cam_y) * scale)
                _rr = int((28 + 6 * math.sin(pygame.time.get_ticks() / 120.0)) * scale)
                pygame.draw.circle(self.screen, (255, 90, 90), (_px, _py), max(10, _rr), max(1, int(2 * scale)))
                _tag = _cjk_font(max(10, int(12 * scale))).render(
                    f"声呐探测 {getattr(_p,'sonar_warning_tag','')}", True, (255, 110, 110))
                self.screen.blit(_tag, (_px - _tag.get_width() // 2, _py - 44))
            except Exception:
                continue

    def _missile_viewer_is_locked_target(self, m, viewer):
        """该视角玩家是否就是这发导弹当前锁定的敌方玩家（用于隐藏爆炸范围）。"""
        if viewer is None:
            return False
        owner = m.get("owner")
        if owner is viewer:
            return False
        if m.get("target_kind") == "player" or m.get("lock_player"):
            tgt = m.get("target")
            if tgt is viewer:
                return True
            # 联机房客端没有目标对象，用网络 id 判定（net_you=本机 pid）
            try:
                _g = getattr(self, "game", self)
                gid = (getattr(_g, "net_you", None)
                       or getattr(_g, "net_local_id", None)
                       or getattr(_g, "my_net_id", None)
                       or getattr(_g, "local_net_id", None))
                if gid is not None and m.get("tgt_id") == gid and m.get("own_id") != gid:
                    return True
            except Exception:
                pass
        return False

    def _draw_guided_missiles(self, cam_x, cam_y, scale, viewer=None):
        """绘制制导导弹（v3.0.0 规则）

        1) 来袭/锁定阶段（delay>0）不画爆炸范围圈；末段俯冲才画。
        2) 爆炸范围圈只对**施放者与友方**显示；被锁定的敌方玩家看不到爆炸半径
           和预警圈，只能看到导弹自身的锁定圈、跟随自己的红色锁定环与“被跟踪”警告。
        3) 导弹本体始终带一个旋转锁定圈（导弹自身的锁定圈）。
        """
        if not hasattr(self.game, "missiles") or not self.game.missiles:
            return
        _sw, _sh = self.screen.get_size()
        _diag = math.hypot(_sw, _sh)
        _tick = pygame.time.get_ticks()
        _tracked_here = False
        for m in self.game.missiles:
            tx = int((m["tx"] - cam_x) * scale)
            ty = int((m["ty"] - cam_y) * scale)
            lx = int(((m.get("lock_x", m["tx"])) - cam_x) * scale)
            ly = int(((m.get("lock_y", m["ty"])) - cam_y) * scale)
            try:
                _ir = float(self.game._missile_effective_radius(m))
            except Exception:
                _ir = float(m.get("impact_r", 200) or 200)
            _rr = int(min(_ir * scale, _diag * 1.2))
            _falling = float(m.get("delay", 0) or 0) <= 0
            _hidden = self._missile_viewer_is_locked_target(m, viewer)
            if _hidden:
                _tracked_here = True

            if not _falling and not _hidden:
                # ---- 索敌圈（还没下落）：虚线 + 目标标记，圈内优先锁人 ----
                _ar = int(float(m.get("acquire_r", 0) or 0) * scale)
                if _ar > 6:
                    _dash_ring(self.screen, (255, 170, 90), lx, ly, _ar, 10, 6, 2)
                _lock = bool(m.get("lock_player"))
                pygame.draw.circle(self.screen, (255, 90, 90) if _lock else (255, 180, 90),
                                  (lx, ly), max(3, int(7 * scale)),
                                  max(1, int(2 * scale)))
                if _lock:
                    pygame.draw.circle(self.screen, (255, 90, 90), (lx, ly),
                                      max(4, int(11 * scale)), max(1, int(1 * scale)))
                # 原落点提示：软锁下导弹只会打这里，锁定圈只代表目标当前位置
                pygame.draw.circle(self.screen, (255, 210, 120), (tx, ty),
                                  max(2, int(4 * scale)))

            if _falling and not _hidden and _rr > 2:
                # ---- 下落阶段：爆炸范围圈（仅施放者/友方可见）----
                _pulse = 0.5 + 0.5 * math.sin(_tick / 180.0)
                try:
                    from ui_pkg.skills_ui import _ring_fill, _ring_outline
                    _ring_fill(self.screen, (255, 60, 60), tx, ty, _rr,
                               int(30 + 35 * _pulse))
                    _ring_outline(self.screen,
                                  (255, (90 if m.get("is_nuke") else 60), 60), tx, ty, _rr,
                                  max(2, int((3 if m.get("is_nuke") else 2) * scale)))
                except Exception:
                    pygame.draw.circle(self.screen,
                                       (255, (90 if m.get("is_nuke") else 60), 60),
                                       (tx, ty), _rr,
                                       max(2, int((3 if m.get("is_nuke") else 2) * scale)))
                # 锁定圈（跟随目标）与真实落点分离显示
                if (lx, ly) != (tx, ty):
                    _dash_ring(self.screen, (255, 90, 90), lx, ly,
                               max(8, int(26 * scale)), 8, 5, 2)
                pygame.draw.circle(self.screen, (255, 170, 80), (tx, ty),
                                  max(2, int(4 * scale)))

                # 落点在视口外 → 贴边给方向提示（仅友方/施放者）
                _margin = 26
                _off = not (-_margin <= tx <= _sw + _margin and -_margin <= ty <= _sh + _margin)
                if _off:
                    _cxv, _cyv = _sw / 2.0, _sh / 2.0
                    _dxv, _dyv = tx - _cxv, ty - _cyv
                    _ln = math.hypot(_dxv, _dyv) or 1.0
                    _ux, _uy = _dxv / _ln, _dyv / _ln
                    _txw = ((_sw / 2.0 - _margin) / abs(_ux)) if abs(_ux) > 1e-6 else 1e9
                    _tyw = ((_sh / 2.0 - _margin) / abs(_uy)) if abs(_uy) > 1e-6 else 1e9
                    _tt = min(_txw, _tyw)
                    _ex = int(_cxv + _ux * _tt)
                    _ey = int(_cyv + _uy * _tt)
                    _pul = 0.5 + 0.5 * abs(math.sin(_tick / 220.0))
                    pygame.draw.circle(self.screen, (255, 80, 80), (_ex, _ey),
                                      max(8, int((14 + 6 * _pul) * scale)), 0)
                    pygame.draw.circle(self.screen, (255, 230, 210), (_ex, _ey),
                                      max(10, int((16 + 6 * _pul) * scale)),
                                      max(1, int(2 * scale)))

            # ---- 被锁定的敌方玩家：只显示跟随自己的红色锁定环 + 视口外方向 ----
            if _hidden:
                _pul = 0.5 + 0.5 * math.sin(_tick / 130.0)
                _rr_lock = max(16, int((30 + 6 * _pul) * scale))
                _dash_ring(self.screen, (255, 70, 70), lx, ly, _rr_lock, 10, 6,
                           max(2, int(2 * scale)))
                pygame.draw.circle(self.screen, (255, 120, 120), (lx, ly),
                                  max(2, int(4 * scale)))
                _margin = 30
                if not (-_margin <= lx <= _sw + _margin and -_margin <= ly <= _sh + _margin):
                    _cxv, _cyv = _sw / 2.0, _sh / 2.0
                    _dxv, _dyv = lx - _cxv, ly - _cyv
                    _ln = math.hypot(_dxv, _dyv) or 1.0
                    _ux, _uy = _dxv / _ln, _dyv / _ln
                    _txw = ((_sw / 2.0 - _margin) / abs(_ux)) if abs(_ux) > 1e-6 else 1e9
                    _tyw = ((_sh / 2.0 - _margin) / abs(_uy)) if abs(_uy) > 1e-6 else 1e9
                    _tt = min(_txw, _tyw)
                    _ex = int(_cxv + _ux * _tt)
                    _ey = int(_cyv + _uy * _tt)
                    pygame.draw.polygon(self.screen, (255, 70, 70), [
                        (_ex, _ey - 12 * scale),
                        (_ex - 10 * scale, _ey + 8 * scale),
                        (_ex + 10 * scale, _ey + 8 * scale)])

            # ---- 弹体 / 尾焰 / 制导射线（所有视角都可见）----
            px = int((m["x"] - cam_x) * scale)
            py = int((m["y"] - cam_y) * scale)
            _ang = float(m.get("ang") or math.atan2(ty - m["y"], tx - m["x"]))
            ang = _ang
            L = int(20 * scale)
            p1 = (px + math.cos(ang) * L, py + math.sin(ang) * L)
            p2 = (px + math.cos(ang + 2.2) * L * 0.45, py + math.sin(ang + 2.2) * L * 0.45)
            p3 = (px + math.cos(ang - 2.2) * L * 0.45, py + math.sin(ang - 2.2) * L * 0.45)
            pygame.draw.polygon(self.screen, (205, 214, 228), [p1, p2, p3])
            pygame.draw.polygon(self.screen, (90, 96, 110), [p1, p2, p3],
                                max(1, int(2 * scale)))
            fx = px - math.cos(ang) * L * 0.9
            fy = py - math.sin(ang) * L * 0.9
            pygame.draw.circle(self.screen, (255, 170, 60),
                              (int(fx), int(fy)), max(2, int(5 * scale)))
            # 导弹自身的锁定圈（旋转刻度）
            _mr = max(12, int(17 * scale))
            pygame.draw.circle(self.screen, (120, 220, 255), (px, py), _mr,
                               max(1, int(2 * scale)))
            for _k in range(4):
                _a = _tick / 260.0 + _k * math.pi / 2.0
                _x1 = px + math.cos(_a) * (_mr + 2)
                _y1 = py + math.sin(_a) * (_mr + 2)
                _x2 = px + math.cos(_a) * (_mr + 7)
                _y2 = py + math.sin(_a) * (_mr + 7)
                pygame.draw.line(self.screen, (150, 230, 255),
                                 (_x1, _y1), (_x2, _y2), max(1, int(2 * scale)))
            if not _hidden:
                pygame.draw.line(self.screen, (255, 90, 90), (px, py), (tx, ty),
                                 max(1, int(scale)))

        # 被导弹跟踪的视角：屏幕顶部警示（不显示爆炸范围）
        if _tracked_here:
            try:
                _f = getattr(self.game, "font_medium", None) or self.game.font_large
                _txt = "⚠ 已被导弹跟踪 · 横向机动规避"
                _surf = _f.render(_txt, True, (255, 90, 90))
                _rect = _surf.get_rect(center=(int(_sw / 2), int(78 * max(scale, 0.8))))
                _bg = pygame.Surface((_rect.w + 28, _rect.h + 14), pygame.SRCALPHA)
                _bg.fill((40, 8, 8, 170))
                self.screen.blit(_bg, (_rect.x - 14, _rect.y - 7))
                for _ox, _oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    self.screen.blit(_f.render(_txt, True, (40, 0, 0)),
                                    (_rect.x + _ox, _rect.y + _oy))
                self.screen.blit(_surf, _rect)
            except Exception:
                pass

    def _draw_turrets(self, cam_x, cam_y, scale):
        """绘制超重型机炮（v2.9.46）

        - 数据来自 mix_effects._create_turret_effect 的 **dict**，这里统一用
          turret["x"] 取值。旧版这里残留了 `turret.x`（对象版写法），
          只要场上有炮塔就会 AttributeError: 'dict' object has no attribute 'x'
          —— 这就是安卓端一进对局就崩的直接原因。
        - 低端机友好：不再每帧给每座炮塔分配 SRCALPHA 大 surface（旧版射程圈
          每帧一张 500*500 的透明图），射程圈直接用 draw.circle 描边。
        """
        if not hasattr(self.game, 'turrets') or not self.game.turrets:
            return

        import math as _math
        _now = pygame.time.get_ticks() / 1000.0
        for turret in self.game.turrets:
            # 兼容 dict（当前实现）与历史对象版，双保险
            _tx_w = turret["x"] if isinstance(turret, dict) else getattr(turret, "x", 0.0)
            _ty_w = turret["y"] if isinstance(turret, dict) else getattr(turret, "y", 0.0)
            if self.game.is_in_smoke(_tx_w, _ty_w):
                continue
            tx = int((_tx_w - cam_x) * scale)
            ty = int((_ty_w - cam_y) * scale)

            _max_t = float(turret.get("max_timer", 20.0) or 20.0) if isinstance(turret, dict) else 20.0
            _timer = float(turret.get("timer", 0.0) or 0.0) if isinstance(turret, dict) else 0.0
            timer_ratio = max(0.0, min(1.0, _timer / _max_t))

            # 部署 / 撤离动画
            if timer_ratio > 0.92:
                deploy = (1.0 - timer_ratio) / 0.08
            elif timer_ratio < 0.12:
                deploy = timer_ratio / 0.12
            else:
                deploy = 1.0
            deploy = max(0.12, min(1.0, deploy))

            base_r = int(30 * scale * deploy)
            if base_r < 2:
                continue

            # === 射程圈：直接描边（零 surface 分配）===
            _range = int(float(turret.get("range", 520) or 520) * scale) if isinstance(turret, dict) else int(520 * scale)
            if _range > 8 and getattr(self, "_turret_show_range", True):
                pygame.draw.circle(self.screen, (60, 150, 170), (tx, ty), _range, 1)
                pygame.draw.circle(self.screen, (120, 210, 230), (tx, ty),
                                  max(3, int(9 * scale)), 2)

            # === 底座：八边形重炮平台 + 三脚架 ===
            _leg = int(base_r * 1.05)
            for _a in (90, 210, 330):
                _rad = _math.radians(_a)
                pygame.draw.line(self.screen, (52, 58, 70), (tx, ty),
                                 (tx + _math.cos(_rad) * _leg, ty + _math.sin(_rad) * _leg),
                                 max(2, int(4 * scale)))
            _hex = []
            for i in range(8):
                _ang = _math.radians(45 * i)
                _hex.append((tx + _math.cos(_ang) * base_r, ty + _math.sin(_ang) * base_r * 0.78))
            pygame.draw.polygon(self.screen, (44, 50, 62), _hex)
            pygame.draw.polygon(self.screen, (110, 190, 210), _hex, max(1, int(2 * scale)))
            pygame.draw.circle(self.screen, (28, 34, 44), (tx, ty), int(base_r * 0.55))

            # === 双联装炮管（跟随当前目标角）===
            _aim = turret.get("aim", -1.57) if isinstance(turret, dict) else -1.57
            _aim = float(_aim) if _aim is not None else -1.57
            _blen = int(base_r * 1.75)
            _bw = max(3, int(7 * scale))
            for _off in (-0.22, 0.22):
                _a = _aim + _off
                _sx = tx + _math.cos(_a + _math.pi / 2) * (base_r * 0.28)
                _sy = ty + _math.sin(_a + _math.pi / 2) * (base_r * 0.28)
                _ex = _sx + _math.cos(_a) * _blen
                _ey = _sy + _math.sin(_a) * _blen
                pygame.draw.line(self.screen, (62, 68, 80), (_sx, _sy), (_ex, _ey), _bw + 2)
                pygame.draw.line(self.screen, (130, 142, 160), (_sx, _sy), (_ex, _ey), _bw)
                pygame.draw.circle(self.screen, (36, 40, 50), (int(_ex), int(_ey)), max(2, int(4 * scale)))

            # === 开火闪光（fire_timer 刚重置时最亮）===
            _ft = float(turret.get("fire_timer", 0.0) or 0.0) if isinstance(turret, dict) else 0.0
            if _ft > 0.055:
                _pulse = int(6 + 6 * (1.0 - min(1.0, (_ft - 0.055) / 0.04)))
                for _off in (-0.22, 0.22):
                    _a = _aim + _off
                    _ex = tx + _math.cos(_a + _math.pi / 2) * (base_r * 0.28) + _math.cos(_a) * _blen
                    _ey = ty + _math.sin(_a + _math.pi / 2) * (base_r * 0.28) + _math.sin(_a) * _blen
                    pygame.draw.circle(self.screen, (255, 244, 190), (int(_ex), int(_ey)), max(2, _pulse))
                    pygame.draw.circle(self.screen, (255, 170, 60), (int(_ex), int(_ey)), max(1, _pulse // 2))

            # === 核心 ===
            _core = max(2, int(base_r * 0.3))
            pygame.draw.circle(self.screen, (210, 245, 255), (tx, ty), _core)
            pygame.draw.circle(self.screen, CYAN, (tx, ty), max(1, _core - 2))

            # === ADS 拦截圈：只在外圈画虚线圈，表示主动防御在值班 ===
            if isinstance(turret, dict) and turret.get("ads_radius"):
                _ar = int(float(turret["ads_radius"]) * scale)
                if _ar > 10:
                    _seg = 0.24
                    _gap = 0.16
                    _a0 = _now * 1.6
                    _aa = _a0
                    while _aa < _a0 + math.pi * 2:
                        pygame.draw.arc(self.screen, (120, 220, 255),
                                        (tx - _ar, ty - _ar, _ar * 2, _ar * 2),
                                        _aa, min(_aa + _seg, _a0 + math.pi * 2), max(1, int(2 * scale)))
                        _aa += _seg + _gap

            # === 剩余时间环 ===
            if timer_ratio > 0.0:
                _tr = int(base_r * 1.15)
                pygame.draw.arc(self.screen, GOLD,
                                (tx - _tr, ty - _tr, _tr * 2, _tr * 2),
                                _math.radians(-90), _math.radians(-90 + 360 * timer_ratio),
                                max(1, int(3 * scale)))


    def _draw_muzzle_flash(self):
        """绘制枪口闪光效果 - 增强"""
        player = self.game.player
        if not player or player.muzzle_flash_timer <= 0:
            return

        scale = self.game.scale
        camera = self.game.camera

        _camx, _camy, _sc = self.game.view_params_for(player)
        px = int((player.x - _camx) * _sc)
        py = int((player.y - _camy) * _sc)

        angle_rad = math.radians(player.facing_angle)
        flash_dist = int(35 * scale)
        flash_x = px + math.cos(angle_rad) * flash_dist
        flash_y = py + math.sin(angle_rad) * flash_dist

        flash_intensity = player.muzzle_flash_timer / player.muzzle_flash_duration

        # 多层发光
        for i in range(4):
            radius = int((20 + i * 10) * scale * flash_intensity)
            alpha = int((180 - i * 35) * flash_intensity)
            colors = [(255, 240, 150, alpha), (255, 200, 80, alpha), (255, 150, 50, alpha), (255, 100, 30, alpha)]
            flash_surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(flash_surf, colors[i], (radius, radius), radius)
            self.game.screen.blit(flash_surf, (flash_x - radius, flash_y - radius))

        # 放射状光线
        for offset in [-20, -10, 0, 10, 20]:
            rad = math.radians(player.facing_angle + offset)
            line_len = int(50 * scale * flash_intensity)
            end_x = flash_x + math.cos(rad) * line_len
            end_y = flash_y + math.sin(rad) * line_len
            line_alpha = int(220 * flash_intensity)
            pygame.draw.line(self.game.screen, (255, 220, 100, line_alpha), 
                           (flash_x, flash_y), (end_x, end_y), max(2, int(4 * scale)))

        # 中心爆点
        core_size = int(8 * scale * flash_intensity)
        pygame.draw.circle(self.game.screen, WHITE, (int(flash_x), int(flash_y)), core_size)
        pygame.draw.circle(self.game.screen, (255, 255, 200), (int(flash_x), int(flash_y)), max(1, core_size - 2))


# ======================================================================
# v2.8.8 蓄力武器的散布扇形 + 弹道破空特效
# ======================================================================

    def _draw_barks(self):
        """v2.15.1：非阻塞台词条（说话人: 内容），叠在战斗画面顶部。"""
        _items = list(getattr(self.game, "barks", []) or [])
        if not _items:
            return
        try:
            _f = self.game.font_small
        except Exception:
            return
        for _i, _b in enumerate(_items[-3:]):
            _txt = f"{_b.get('speaker', '')}: {_b.get('text', '')}"
            _surf = _f.render(_txt, True, (235, 238, 230))
            _scr_w = self.screen.get_width()
            _w = min(_surf.get_width() + 24, _scr_w - 40)
            _h = _surf.get_height() + 10
            _x = (_scr_w - _w) // 2
            _y = 54 + _i * (_h + 6)
            _panel = pygame.Surface((_w, _h), pygame.SRCALPHA)
            _panel.fill((8, 12, 14, 168))
            self.screen.blit(_panel, (_x, _y))
            pygame.draw.rect(self.screen, (90, 150, 120), (_x, _y, _w, _h), 1)
            _clip = _surf
            if _surf.get_width() > _w - 16:
                _clip = _surf.subsurface(pygame.Rect(0, 0, _w - 16, _surf.get_height())).copy()
            self.screen.blit(_clip, (_x + 8, _y + 5))

    # ==================== v2.17.0 地雷 / 草丛 反馈 ====================
    def _scratch_surface(self, w, h):
        """复用的临时透明画布（同尺寸不再每帧新建 Surface）。"""
        _s = getattr(self, "_scratch_srf", None)
        if _s is None or _s.get_width() < w or _s.get_height() < h:
            _s = pygame.Surface((max(w, 64), max(h, 64)), pygame.SRCALPHA)
            self._scratch_srf = _s
        _s.fill((0, 0, 0, 0))
        return _s

    # ==================== v2.19.0 草丛人影 / 军犬 ====================
    def _draw_bush_occupants(self, cam_x, cam_y, scale=1.0):
        """草丛里的玩家：草层之上补一层半透明人影。

        v2.18.0 的问题：草丛整片画在玩家之后，人站进去就被草叶完全盖住 ——
        对**同为玩家的对手**也等于隐身（草丛只该骗感染者）。
        v2.19.1：草丛对**敌对阵营完全隐身** —— 敌方视口里草就是草，什么都不补画；
        只有自己/同阵营能看到草里的自己（否则连站位都看不见）。
        """
        g = self.game
        try:
            players = [p for p in g.registered_players() if p is not None]
        except Exception:
            players = [p for p in (getattr(g, "player", None), getattr(g, "player2", None)) if p is not None]
        if not players:
            return
        viewer = getattr(self, "_view_owner", None) or getattr(g, "player", None)
        try:
            _vteam = int(getattr(viewer, "team_id", 0) or 0) if viewer is not None else 0
        except Exception:
            _vteam = 0
        for p in players:
            if not getattr(p, "alive", True) or getattr(p, "downed", False):
                continue
            try:
                if not g.is_in_bush(p.x, p.y, pad=-2.0):
                    continue
            except Exception:
                continue
            try:
                _same = int(getattr(p, "team_id", 0) or 0) == _vteam
            except Exception:
                _same = True
            # v2.19.4：统一走感知层口径 —— 草丛里对敌阵营一律连"人影"都不补画
            try:
                _same = bool(g._player_visible_to(p, viewer))
            except Exception:
                pass
            # v2.19.1：草丛对敌对阵营**完全隐身**（草层就是他们的遮挡）
            if not _same:
                continue
            _alpha = 132
            if float(getattr(p, "optical_cloak_timer", 0.0) or 0.0) > 0.0:
                _alpha = 76
            _sx = int((float(p.x) - cam_x) * scale)
            _sy = int((float(p.y) - cam_y) * scale)
            _sz = int(max(56, 52 * scale))
            try:
                surf = self._scratch_surface(_sz, _sz)
                _cx_off = float(p.x) - (_sz / 2.0) / max(0.001, float(scale))
                _cy_off = float(p.y) - (_sz / 2.0) / max(0.001, float(scale))
                p.draw(surf, _cx_off, _cy_off, g.font, scale)
                surf.set_alpha(int(_alpha))
                self.screen.blit(surf.subsurface((0, 0, _sz, _sz)),
                                 (_sx - _sz // 2, _sy - _sz // 2))
            except Exception:
                pass
            # 草叶抖动的两三笔，便宜但足够提示"有人"
            try:
                _t = pygame.time.get_ticks() * 0.004
                for _k in (-1, 1):
                    _ox = int(_k * (10 + 3 * math.sin(_t + _k)) * scale)
                    _oy = int((-16 + 4 * math.cos(_t * 1.3 + _k)) * scale)
                    pygame.draw.line(self.screen, (86, 116, 78),
                                     (_sx + _ox, _sy + _oy),
                                     (_sx + _ox + int(_k * 7 * scale), _sy + _oy - int(7 * scale)),
                                     max(1, int(2 * scale)))
            except Exception:
                pass

    def _draw_dogs(self, cam_x, cam_y, scale=1.0):
        """军犬：本体走预渲染贴图（一次 blit），外加血条 / 休整读数。"""
        g = self.game
        _ds = getattr(g, "dogs", None) or []
        if not _ds:
            return
        try:
            from zombie_pkg.unit_art_dog import draw_dog
        except Exception:
            draw_dog = None
        # ---- 犬本体 ----
        for d in _ds:
            try:
                if not d.get("alive", True):
                    continue
                _sx = int((float(d["x"]) - cam_x) * scale)
                _sy = int((float(d["y"]) - cam_y) * scale)
                if _sx < -60 or _sy < -60 or _sx > self.screen.get_width() + 60 \
                        or _sy > self.screen.get_height() + 60:
                    continue
                _rest = d.get("state") == "rest"
                _hp = float(d.get("hp", 1.0))
                _mhp = max(1.0, float(d.get("max_hp", 1.0)))
                _sz = max(6.0, float(d.get("size", 13)) * scale)
                _col = (196, 158, 96) if not _rest else (170, 146, 108)
                if draw_dog is not None:
                    draw_dog(self.screen, _sx, _sy, float(d.get("angle", 0.0)), _sz, _col,
                             bool(d.get("gait", False)), _rest or _hp < _mhp * 0.4)
                else:
                    pygame.draw.circle(self.screen, _col, (_sx, _sy), max(3, int(_sz * 0.6)))
                # 血条
                if _hp < _mhp:
                    _bw = int(30 * scale)
                    _bx = _sx - _bw // 2
                    _by = _sy - int(20 * scale)
                    pygame.draw.rect(self.screen, (48, 30, 26), (_bx, _by, _bw, max(2, int(3 * scale))))
                    pygame.draw.rect(self.screen, (150, 220, 160),
                                     (_bx, _by, int(_bw * max(0.0, _hp) / _mhp), max(2, int(3 * scale))))
                # 休整读数
                if _rest:
                    _font = getattr(g, "font_small", None) or g.font
                    _txt = _font.render(f"休整 {max(0, int(d.get('rest_t', 0)))}s", True, (232, 196, 150))
                    self.screen.blit(_txt, (_sx - _txt.get_width() // 2, _sy - int(34 * scale)))
                # 咬合瞬间的小闪光
                if float(d.get("hurt_fx", 0.0) or 0.0) > 0.0:
                    pygame.draw.circle(self.screen, (255, 170, 140), (_sx, _sy), int(_sz * 0.9), 1)
            except Exception:
                continue

    def _draw_mines(self, cam_x, cam_y, scale=1.0):
        """反步兵地雷。

        v2.19.0：
        * **只画本视口阵营自己的雷** —— 敌方玩家看不到你埋的雷（自己人看得见）；
        * 盘体与杀伤圈都走预渲染贴图（unit_art_dog.mine_sprite），每帧只 blit。
        """
        _ms = getattr(self.game, "mines", None) or []
        if not _ms:
            return
        _t = getattr(self.game, "play_time", 0.0)
        _viewer = getattr(self, "_view_owner", None) or getattr(self.game, "player", None)
        try:
            _vteam = int(getattr(_viewer, "team_id", 0) or 0) if _viewer is not None else None
        except Exception:
            _vteam = None
        for m in _ms:
            if not m.get("alive", True):
                continue
            # 阵营过滤：敌方玩家完全看不到
            if _vteam is not None and int(m.get("team", 0) or 0) != _vteam:
                continue
            sx = int((m["x"] - cam_x) * scale)
            sy = int((m["y"] - cam_y) * scale)
            if sx < -40 or sy < -40 or sx > self.screen.get_width() + 40 \
                    or sy > self.screen.get_height() + 40:
                continue
            _r = max(3, int(9 * scale))
            _arming = float(m.get("arm", 0.0) or 0.0) > 0.0
            _fuse = float(m.get("fuse", -1.0) or -1.0) >= 0.0
            _blink = (int(_t * 2.2) % 2 == 0)
            try:
                from zombie_pkg.unit_art_dog import mine_sprite
                _spr = mine_sprite(_r, arming=_arming, fuse=_fuse, blink_on=_blink)
                if _spr is not None:
                    self.screen.blit(_spr, (sx - _spr.get_width() // 2, sy - _spr.get_height() // 2))
                else:
                    pygame.draw.circle(self.screen, (58, 64, 54), (sx, sy), _r)
            except Exception:
                pygame.draw.circle(self.screen, (58, 64, 54), (sx, sy), _r)
            # 已展开：淡淡的杀伤圈（贴图缓存，避免每帧新建 Surface）
            if not _arming:
                _alpha = 46 if not _fuse else 110
                _rr = int(float(getattr(self.game, "MINE_RADIUS", 152)) * scale)
                if 0 < _rr < 400:
                    _key = ("mine_ring", _rr, _alpha, max(1, int(2 * scale)))
                    try:
                        from zombie_pkg.sprite_cache import SpriteCache

                        def _mk(_rr=_rr, _alpha=_alpha):
                            _surf = pygame.Surface((_rr * 2, _rr * 2), pygame.SRCALPHA)
                            pygame.draw.circle(_surf, (255, 170, 90, _alpha), (_rr, _rr), _rr,
                                               max(1, int(2 * scale)))
                            return _surf
                        _ring = SpriteCache.surface(_key, _mk)
                    except Exception:
                        _ring = None
                    if _ring is not None:
                        self.screen.blit(_ring, (sx - _rr, sy - _rr))
            # 排雷进度
            _df = float(m.get("defuse", 0.0) or 0.0)
            if _df > 0.05:
                _need = float(getattr(self.game, "MINE_DEFUSE_TIME", 2.4)) or 2.4
                _pct = max(0.0, min(1.0, _df / _need))
                _bw = int(_r * 2.6)
                pygame.draw.rect(self.screen, (30, 30, 30),
                                 (sx - _bw // 2, sy - _r - int(10 * scale), _bw, max(2, int(4 * scale))))
                pygame.draw.rect(self.screen, (120, 200, 255),
                                 (sx - _bw // 2, sy - _r - int(10 * scale),
                                  int(_bw * _pct), max(2, int(4 * scale))))

    def _draw_noise_rings(self, cam_x, cam_y, scale=1.0):
        """噪音波纹：只在**草里**发出动静时才画。

        v2.18.0：开阔地开枪时，子弹和枪口焰已经说明"我很吵"，地面再一直滚波纹太吵；
        波纹只在草丛里出现，用来提示「你现在正在暴露自己」。
        """
        _rings = getattr(self.game, "noise_rings", None) or []
        for nr in _rings:
            if not nr.get("in_bush", False):
                continue
            _p = min(1.0, float(nr.get("t", 0.0)) / max(0.01, float(nr.get("dur", 0.55))))
            _r = max(6, int(min(float(nr.get("r", 200.0)), 260.0) * (0.45 + 0.55 * _p) * scale))
            _a = int(90 * (1.0 - _p))
            if _r <= 0 or _r > 360 or _a <= 0:
                continue
            sx = int((nr["x"] - cam_x) * scale)
            sy = int((nr["y"] - cam_y) * scale)
            _s = pygame.Surface((_r * 2, _r * 2), pygame.SRCALPHA)
            pygame.draw.circle(_s, (230, 235, 245, _a), (_r, _r), _r, max(1, int(2 * scale)))
            self.screen.blit(_s, (sx - _r, sy - _r))

    # ==================== v2.18.0 折光迷彩 / 草丛憋闷 ====================
    def _draw_cloaked_player(self, p, cam_x, cam_y, scale=1.0):
        """光学隐身：本体只留一层会晃的折光轮廓 + 干扰波纹。

        v2.19.1：对任何敌对视角（感染者 AI 与敌方玩家）都是**完全隐身**；
        只有自己/同阵营还能看到一层淡淡的折光轮廓（否则连自己站哪都不知道）。
        """
        try:
            _viewer = getattr(self, "_view_owner", None) or getattr(self.game, "player", None)
            _same = (_viewer is None or p is _viewer
                     or int(getattr(p, "team_id", 0) or 0) == int(getattr(_viewer, "team_id", 0) or 0))
        except Exception:
            _same = True
        # v2.19.4：统一走感知层口径（草丛/折光/烟雾对敌阵营一律完全隐身）
        try:
            _same = bool(self.game._player_visible_to(p, _viewer))
        except Exception:
            pass
        # v2.19.1：对敌对阵营**完全隐身** —— 一笔都不画（连折光环都不给）
        if not _same:
            return
        self._cloak_body_alpha = 50
        try:
            _sx = int((float(p.x) - cam_x) * scale)
            _sy = int((float(p.y) - cam_y) * scale)
            _r = int(max(26, float(getattr(p, "radius", 20) or 20) * 2.4 * scale))
            _sz = _r * 2 + 24
            surf = pygame.Surface((_sz, _sz), pygame.SRCALPHA)
            # 把玩家画到临时层：换算一个"让本人落在临时层中心"的相机偏移
            try:
                _cx_off = float(p.x) - (_sz / 2.0) / max(0.001, float(scale))
                _cy_off = float(p.y) - (_sz / 2.0) / max(0.001, float(scale))
                p.draw(surf, _cx_off, _cy_off, self.game.font, scale)
            except Exception:
                pass
            surf.set_alpha(int(getattr(self, "_cloak_body_alpha", 50)))
            self.screen.blit(surf, (_sx - _sz // 2, _sy - _sz // 2))
            # 折光轮廓（呼吸式透明圆环）
            _tk = pygame.time.get_ticks() / 1000.0
            _a = int(70 + 40 * (0.5 + 0.5 * math.sin(_tk * 6.0)))
            _ring = pygame.Surface((_r * 2 + 8, _r * 2 + 8), pygame.SRCALPHA)
            pygame.draw.ellipse(_ring, (150, 235, 210, _a),
                                (2, 2, _r * 2 + 4, _r * 2 + 4), max(1, int(2 * scale)))
            pygame.draw.ellipse(_ring, (210, 255, 240, int(_a * 0.5)),
                                (6, 6, _r * 2 - 4, _r * 2 - 4), 1)
            self.screen.blit(_ring, (_sx - _r - 4, _sy - _r - 4))
            # 剩余时间刻度（贴地细条）
            _tot = max(0.1, float(getattr(p, "optical_cloak_total", 1.0) or 1.0))
            _left = max(0.0, float(getattr(p, "optical_cloak_timer", 0.0) or 0.0))
            _bw = int(_r * 1.6)
            _by = _sy + _r - 2
            pygame.draw.rect(self.screen, (24, 52, 44),
                             (_sx - _bw // 2, _by, _bw, max(3, int(4 * scale))))
            pygame.draw.rect(self.screen, (150, 235, 210),
                             (_sx - _bw // 2, _by, int(_bw * (_left / _tot)), max(3, int(4 * scale))))
        except Exception:
            try:
                p.draw(self.screen, cam_x, cam_y, self.game.font, scale)
            except Exception:
                pass

    def _draw_bush_suffocation(self, owner, viewport_x=0, scale=1.0):
        """草丛缺氧：视野从四边向内发黑 + 氧气条。

        v2.20.1 修复（同屏双人显示错乱）：
        分屏时 `_draw_playing_core` 是画在**视口 subsurface** 上的，坐标系已经是
        该视口局部坐标；旧版又按 `viewport_x = 右半屏起点` 再平移一次，导致
        - P1 视口：vw 用 camera 宽（半屏）但坐标从 0 起 —— 还能显示；
        - P2 视口：整块黑幕与文字被推到 subsurface 之外 —— P2 完全看不到缺氧表现，
          而左上角 P1 的氧气条又按 P1 自己的读数画，看起来就像"两个人的缺氧 UI 混在一起"。
        现在统一用**当前绘制表面**的尺寸，视口偏移交给 subsurface 自己处理。
        """
        if owner is None:
            return
        try:
            prog = float(self.game.bush_hold_of(owner))
        except Exception:
            prog = 0.0
        if prog <= 0.005:
            return
        # 当前表面 = 视口（分屏 subsurface）或整屏（单人）
        surf = self.screen
        try:
            vw, vh = surf.get_size()
        except Exception:
            return
        if vw <= 2 or vh <= 2:
            return
        # 黑幕按 (尺寸, 强度档) 缓存，避免每帧重建大 Surface
        _cache = self._suffocation_cache
        _key = (vw, vh, int(prog * 12))
        _vig = _cache.get(_key)
        if _vig is None:
            _vig = pygame.Surface((vw, vh), pygame.SRCALPHA)
            _layers = 16
            for _i in range(_layers):
                _f = _i / float(_layers - 1)
                _a = int(10 + 26 * (1.0 - _f))
                _rw = int(vw * (1.02 - 0.62 * _f))
                _rh = int(vh * (1.02 - 0.62 * _f))
                _rc = pygame.Rect((vw - _rw) // 2, (vh - _rh) // 2, max(2, _rw), max(2, _rh))
                pygame.draw.ellipse(_vig, (0, 0, 0, _a), _rc, max(6, int(26 * (1.0 - _f) + 6)))
            _vig.set_alpha(int(60 + 190 * _key[2] / 12.0))
            if len(_cache) > 24:
                _cache.clear()
            _cache[_key] = _vig
        surf.blit(_vig, (0, 0))
        # 氧气条 + 提示（视口内居中）
        try:
            _font = getattr(self.game, "font_large", None) or self.game.font
            _txt = "缺氧" if prog < 0.82 else "视野在收缩"
            _srf = _font.render(_txt, True, (235, 120, 110))
            _bob = int(6 * math.sin(pygame.time.get_ticks() * 0.006))
            _ty = int(vh * 0.13) + _bob
            surf.blit(_srf, (vw // 2 - _srf.get_width() // 2, _ty))
            _bar_w = int(min(vw * 0.55, 360 * max(0.7, scale)))
            _bx = vw // 2 - _bar_w // 2
            _by = _ty + _srf.get_height() + 8
            pygame.draw.rect(surf, (40, 16, 16), (_bx - 2, _by - 2, _bar_w + 4, 10), border_radius=3)
            pygame.draw.rect(surf, (215, 90, 80), (_bx, _by, int(_bar_w * prog), 6), border_radius=3)
            _rest = max(0.0, float(getattr(self.game, "BUSH_HOLD_DEATH", 12.0))
                        * (1.0 - prog))
            _rt = self.game.font_small.render("%.1f 秒" % _rest, True, (240, 200, 190))
            surf.blit(_rt, (vw // 2 - _rt.get_width() // 2, _by + 10))
        except Exception:
            pass

    def _draw_hawk_missile(self, gr, cam_x, cam_y, scale):
        """v2.19.4：画一发猎隼巡航弹（机身/尾焰/导引头/雷达接触）。

        旧版是内联在 `_draw_playing_core` 里的单发代码，只认全局
        `guided_rocket`；同屏双人各自发射时后一发会把前一发顶掉，
        先发射者的弹从屏幕上消失（他也就"失去控制"了）。
        现在逐发绘制，雷达箭头只在**这发弹主人的视口**里出现。
        """
        if not isinstance(gr, dict):
            return
        try:
            gx = int((float(gr["x"]) - cam_x) * scale)
            gy = int((float(gr["y"]) - cam_y) * scale)
        except Exception:
            return
        sw, sh = self.screen.get_size()
        aa = float(gr.get("angle", 0.0))
        ca, sa = math.cos(aa), math.sin(aa)
        sz = max(11.0, 17.0 * scale)
        # 地面阴影
        pygame.draw.ellipse(self.screen, (16, 18, 18),
                            (gx - int(sz * 1.5), gy + int(sz * 0.65),
                             int(sz * 3.0), int(sz * 0.9)))
        # 尾焰（抖动）
        fl = 0.72 + 0.28 * math.sin(pygame.time.get_ticks() * 0.045)
        tx, ty = gx - ca * sz * 1.30, gy - sa * sz * 1.30
        pygame.draw.polygon(self.screen, (255, 120, 40), [
            (int(tx - sa * sz * 0.46), int(ty + ca * sz * 0.46)),
            (int(tx - ca * sz * 1.55 * fl), int(ty - sa * sz * 1.55 * fl)),
            (int(tx + sa * sz * 0.46), int(ty - ca * sz * 0.46)),
        ])
        pygame.draw.polygon(self.screen, (255, 230, 140), [
            (int(tx - sa * sz * 0.20), int(ty + ca * sz * 0.20)),
            (int(tx - ca * sz * 0.85 * fl), int(ty - sa * sz * 0.85 * fl)),
            (int(tx + sa * sz * 0.20), int(ty - ca * sz * 0.20)),
        ])
        # 尾翼
        for sign in (-1, 1):
            fx = gx - ca * sz * 0.82 - sa * sign * sz * 0.18
            fy = gy - sa * sz * 0.82 + ca * sign * sz * 0.18
            pygame.draw.polygon(self.screen, (150, 158, 150), [
                (int(fx), int(fy)),
                (int(fx - ca * sz * 0.55 - sa * sign * sz * 0.62),
                 int(fy - sa * sz * 0.55 + ca * sign * sz * 0.62)),
                (int(fx - ca * sz * 0.72), int(fy - sa * sz * 0.72)),
            ])
        # 弹体：暗色外轮廓 + 亮色内芯
        bx0, by0 = gx - ca * sz * 0.95, gy - sa * sz * 0.95
        bx1, by1 = gx + ca * sz * 1.18, gy + sa * sz * 1.18
        pygame.draw.line(self.screen, (58, 62, 58), (int(bx0), int(by0)),
                         (int(bx1), int(by1)), max(6, int(9 * scale)))
        pygame.draw.line(self.screen, (210, 216, 204), (int(bx0), int(by0)),
                         (int(bx1 - ca * sz * 0.24), int(by1 - sa * sz * 0.24)),
                         max(3, int(5 * scale)))
        # 导引头玻璃 + 识别灯
        nx, ny = gx + ca * sz * 1.22, gy + sa * sz * 1.22
        pygame.draw.circle(self.screen, (110, 230, 255), (int(nx), int(ny)), max(3, int(5 * scale)))
        pygame.draw.circle(self.screen, (235, 255, 255), (int(nx), int(ny)), max(1, int(2 * scale)))
        lx, ly = gx + ca * sz * 0.10, gy + sa * sz * 0.10
        pygame.draw.circle(self.screen, (255, 90, 70), (int(lx), int(ly)), max(2, int(3 * scale)))
        # 雷达接触：只在本视口主人的弹上显示（别人的弹不给情报）
        _viewer = getattr(self, "_view_owner", None)
        if _viewer is None or gr.get("owner") is not _viewer:
            return
        cx, cy = sw / 2.0, sh / 2.0
        for c in list(gr.get("contacts", []) or [])[:8]:
            wx = (c["x"] - cam_x) * scale
            wy = (c["y"] - cam_y) * scale
            on = (-30 <= wx <= sw + 30 and -30 <= wy <= sh + 30)
            if on:
                col = (255, 90, 90) if c.get("player") else (255, 190, 90)
                pygame.draw.circle(self.screen, col, (int(wx), int(wy)),
                                   max(3, int(6 * scale)), max(1, int(2 * scale)))
                txt = f"{int(c['dist'])}m" + (f" {c.get('label','')}" if c.get("player") else "")
                srf = _cjk_font(max(11, int(13 * scale))).render(txt, True, col)
                self.screen.blit(srf, (int(wx) + 8, int(wy) - 16))
            else:
                dxv, dyv = wx - cx, wy - cy
                ln = math.hypot(dxv, dyv) or 1.0
                ux, uy = dxv / ln, dyv / ln
                txv = ((sw / 2 - 34) / abs(ux)) if abs(ux) > 1e-6 else 1e9
                tyv = ((sh / 2 - 34) / abs(uy)) if abs(uy) > 1e-6 else 1e9
                tt = min(txv, tyv)
                ex, ey = int(cx + ux * tt), int(cy + uy * tt)
                col = (255, 70, 70) if c.get("player") else (255, 190, 90)
                pygame.draw.polygon(self.screen, col, [
                    (ex + int(ux * 13), ey + int(uy * 13)),
                    (ex - int(uy * 8), ey + int(ux * 8)),
                    (ex + int(uy * 8), ey - int(ux * 8)),
                ])

def compute_zoom_cam(camera, player, zoom, shake_x=0.0, shake_y=0.0):
    """v2.9.20：返回拉远后视口左上角的世界坐标，使**玩家恰好位于视口中心**。

    推导：玩家屏幕坐标 = (P - C) * scale * zoom，视口中心 = (camera.width/2)*scale。
    令两者相等 → C = P - (camera.width/2)/zoom。
    分屏时 camera.width 是半屏逻辑宽度（640），所以玩家钉在各自半屏中心，
    而不是全屏中心 —— 这正是「多人模式拉远视野中心不在玩家身上」的根因。
    """
    z = max(0.30, min(2.0, float(zoom)))
    half_w = float(getattr(camera, "width", 0) or 0) / 2.0
    half_h = float(getattr(camera, "height", 0) or 0) / 2.0
    if half_w <= 0:
        half_w = 640.0
    if half_h <= 0:
        half_h = 360.0
    # v2.9.32：技能预瞄时以"玩家↔目标圈中心的中点"为锚，保证整个范围圈可见
    _anchor = getattr(camera, "_zoom_anchor", None)
    if _anchor is not None:
        _ax, _ay = float(_anchor[0]), float(_anchor[1])
    else:
        _ax, _ay = float(getattr(player, "x", 0)), float(getattr(player, "y", 0))
    return (_ax - half_w / z - float(shake_x or 0.0),
            _ay - half_h / z - float(shake_y or 0.0))


def draw_charge_spread_fan(self, player, cam_x, cam_y, scale, viewport_x=0):
    """v2.12.0 预瞄散布扇形（瞄准摇杆 / 蓄力武器共用）。

    规则：
    - 一开始是**大圆心角扇形**，按住瞄准后圆心角逐渐收小（不是直线）；
    - 狙击类武器扇形半径更远（视野更广），普通武器较短；
    - 只画弧形边界与两条边缘，不画中心直线、不填充实心。
    """
    try:
        _aiming = bool(getattr(player, 'aiming', False))
        if _aiming:
            _ratio = float(getattr(player, 'aim_settle', 0.0) or 0.0)
            _spread = getattr(player, 'aim_fan_half', None)
        else:
            _ratio = float(getattr(player, '_charge_ratio', 0.0) or 0.0)
            _spread = getattr(player, '_charge_spread', None)
        if _spread is None:
            return
        _ang = float(getattr(player, 'facing_angle', 0.0) or 0.0)
        _w = player.get_current_weapon() if hasattr(player, 'get_current_weapon') else None
        _rng = float(getattr(_w, 'range', 900) or 900)
        _is_sniper = bool(getattr(_w, 'is_sniper', False)) or _rng >= 1400
        # 扇形半径：狙击显著更远，普通武器只到中距离
        _vw, _vh = self.screen.get_size()
        if _is_sniper:
            _R = int(_rng * scale * 0.95)
            # 狙击扇形更远，但不能远到整条弧都在屏幕外（那样只剩两条长线）
            _R = max(220, min(_R, int(min(_vw, _vh) * 0.72)))
        else:
            _R = int(max(180.0, min(620.0, _rng * 0.70)) * scale)
            _R = max(70, min(_R, int(640 * scale)))
        _px = int((getattr(player, 'x', 0) - cam_x) * scale)
        _py = int((getattr(player, 'y', 0) - cam_y) * scale)
        # v2.12.1：连续开火时扇形抖动（热量越高抖得越明显），
        # 只抖预览弧，不改变真实朝向/弹道。
        _jit = float(getattr(player, 'aim_fan_jitter', 0.0) or 0.0) if _aiming else 0.0
        _tt = pygame.time.get_ticks() / 1000.0
        _jx = int(math.sin(_tt * 47.0) * _jit * 26.0)
        _jy = int(math.cos(_tt * 41.0) * _jit * 26.0)
        _px += _jx
        _py += _jy
        _half = max(0.006, min(1.2, float(_spread)))
        _a0 = math.radians(_ang) - _half
        _a1 = math.radians(_ang) + _half
        _stable = _ratio >= 0.999 and _jit < 0.02
        _col = (120, 255, 170) if _stable else (255, 190, 90)
        # 弧形边界（21 点足够平滑，零 Surface 不吃性能）
        _edge = []
        for _i in range(21):
            _a = _a0 + (_a1 - _a0) * (_i / 20)
            _a += math.sin(_tt * 36.0 + _i * 0.9) * _jit * 0.6
            _edge.append((int(_px + math.cos(_a) * _R), int(_py + math.sin(_a) * _R)))
        _wdt = max(1, int(2 * scale))
        pygame.draw.lines(self.screen, _col, False, _edge, _wdt)
        # 两条边缘（从玩家位置出发，是扇形边而不是瞄准直线）
        pygame.draw.line(self.screen, _col, (_px, _py), _edge[0], _wdt)
        pygame.draw.line(self.screen, _col, (_px, _py), _edge[-1], _wdt)
        # 弧上刻度：强化"这是范围"的视觉，不引入中心线
        _dim = (max(0, _col[0] // 2), max(0, _col[1] // 2), max(0, _col[2] // 2))
        for _f in (0.2, 0.4, 0.6, 0.8):
            _a = _a0 + (_a1 - _a0) * _f
            _a += math.sin(_tt * 36.0 + _f * 9.0) * _jit * 0.6
            _r0 = _R * 0.92
            pygame.draw.line(self.screen, _dim,
                             (int(_px + math.cos(_a) * _r0), int(_py + math.sin(_a) * _r0)),
                             (int(_px + math.cos(_a) * _R), int(_py + math.sin(_a) * _R)), 1)
    except Exception:
        pass


def draw_bullet_tracers(self, cam_x, cam_y, scale):
    """v2.9.5 弹道破空：直接绘制一条白色烟雾线段

    v2.8.8 原实现为"三段渐隐"，且**每一段都新建一张全屏 SRCALPHA Surface
    再 blit 一次** —— 一颗子弹就要分配 3 张全屏 Surface、做 3 次全屏合成。
    轨道炮这类高射速武器同屏几十颗子弹时，光这部分就有上百次全屏像素
    操作，是明显的性能热点（分屏模式下还会翻倍）。

    现在改为**零 Surface 分配**：直接向主屏幕画线。
     - 外层：较宽、暗灰白 → "烟雾"
     - 内层：细而亮的白   → "弹道核心"
    视觉上仍是子弹划破空气的白烟拖痕，开销从"全屏 ×3"降到两次 draw.line。
    """
    try:
        _g = self.game
        _projs = getattr(_g, 'projectiles', None) or []
        if not _projs:
            return
        _sc = self.screen
        for _p in _projs:
            try:
                if not getattr(_p, 'tracer', False):
                    continue
                # v2.9.34：烟雾内的弹道同样不渲染
                if _g.is_in_smoke(getattr(_p, 'x', 0), getattr(_p, 'y', 0)):
                    continue
                _x1 = int((getattr(_p, 'x', 0) - cam_x) * scale)
                _y1 = int((getattr(_p, 'y', 0) - cam_y) * scale)
                _vx = float(getattr(_p, 'vx', 0.0) or 0.0)
                _vy = float(getattr(_p, 'vy', 0.0) or 0.0)
                _sp = math.hypot(_vx, _vy)
                if _sp <= 0.01:
                    continue
                _len = min(int(_sp * 0.075 * scale), int(320 * scale))
                _ux, _uy = _vx / _sp, _vy / _sp
                _x0 = int(_x1 - _ux * _len)
                _y0 = int(_y1 - _uy * _len)
                # 烟雾层：宽、暗灰白
                pygame.draw.line(_sc, (150, 150, 158), (_x0, _y0), (_x1, _y1),
                                 max(2, int(5 * scale)))
                # 核心层：细、亮白
                pygame.draw.line(_sc, (245, 245, 255), (_x0, _y0), (_x1, _y1),
                                 max(1, int(2 * scale)))
                # 弹头亮点
                pygame.draw.circle(_sc, (255, 255, 255), (_x1, _y1),
                                   max(2, int(3 * scale)))
            except Exception:
                continue
    except Exception:
        pass


def draw_blast_fx(screen, game, cam_x, cam_y, scale):
    """v2.9.32 爆炸视觉；v2.9.35 低开销重写。

    旧版每帧为火球/冲击波/蘑菇云各分配一张「半径级」SRCALPHA Surface，
    核弹 5 层冲击波 + 3 层火球 + 蘑菇云在手机上要分配多张上千像素的透明
    大图，单帧大量像素填充 —— 这就是核爆卡顿的根因。现在全部改为直接
    在主屏幕画实心圆/多边形：无 Surface 分配、无全屏合成。
    """
    import math as _m
    fx = getattr(game, "blast_fx", None)
    if not fx:
        return
    sw, sh = screen.get_size()
    _diag = _m.hypot(sw, sh)
    # 视觉半径上限：再大也只是屏幕外，没必要画到几千像素
    _rmax = float(min(_diag * 0.9, 980.0))
    for f in fx:
        try:
            t = float(f.get("t", 0.0))
            dur = max(0.01, float(f.get("dur", 1.0)))
            if t < 0:
                continue
            k = min(1.0, t / dur)
            cx = (float(f["x"]) - cam_x) * scale
            cy = (float(f["y"]) - cam_y) * scale
            if cx < -_diag or cy < -_diag or cx > sw + _diag or cy > sh + _diag:
                continue
            kind = f.get("kind", "ring")
            r0 = float(f.get("r0", 30)) * scale
            r1 = float(f.get("r1", 200)) * scale
            r = r0 + (r1 - r0) * (1.0 - pow(1.0 - k, 2.2))
            r = min(r, _rmax)
            if r < 1:
                continue
            if kind == "fireball":
                a = (1.0 - k) ** 1.3
                if a <= 0.02:
                    continue
                _outer = (int(220 * a + 30), int(80 * a + 20), int(24 * a + 12))
                _mid = (255, int(150 * a + 40), int(60 * a + 20))
                _core = (255, int(225 * a + 20), int(190 * a + 30))
                pygame.draw.circle(screen, _outer, (int(cx), int(cy)), int(r))
                pygame.draw.circle(screen, _mid, (int(cx), int(cy)), max(1, int(r * 0.68)))
                pygame.draw.circle(screen, _core, (int(cx), int(cy)), max(1, int(r * 0.38)))
            elif kind == "ring":
                a = (1.0 - k) ** 1.6
                if a <= 0.02:
                    continue
                _wpx = max(2, int((6 + 24 * (1 - k)) * max(1.0, scale)))
                _col = (int(255 * a + 20), int(240 * a + 12), int(210 * a + 10))
                pygame.draw.circle(screen, _col, (int(cx), int(cy)), int(r), _wpx)
            elif kind == "mushroom":
                a = (1.0 - k) ** 1.35
                if a <= 0.03 or r < 2:
                    continue
                _rise = 1.0 - pow(1.0 - min(1.0, k * 1.6), 2.0)
                _stem_h = min(_rmax * 1.2, max(6, r * 2.1 * _rise))
                _stem_w = max(6, r * 0.30)
                _cap_r = min(_rmax * 0.55, max(6, r * (0.30 + 0.40 * min(1.0, k * 1.8))))
                _ix, _iy = int(cx), int(cy)
                pygame.draw.polygon(screen, (88, 84, 88), [
                    (_ix - int(_stem_w * 0.55), _iy),
                    (_ix + int(_stem_w * 0.55), _iy),
                    (_ix + int(_stem_w * 0.9), _iy - int(_stem_h)),
                    (_ix - int(_stem_w * 0.9), _iy - int(_stem_h)),
                ])
                _cap_y = _iy - int(_stem_h)
                for _dx, _dy, _rr, _col in (
                        (-0.55, 0.15, 0.62, (96, 92, 94)),
                        (0.55, 0.12, 0.60, (96, 92, 94)),
                        (-0.25, -0.18, 0.80, (118, 110, 108)),
                        (0.28, -0.16, 0.78, (118, 110, 108)),
                        (0.0, -0.05, 1.0, (136, 126, 120))):
                    pygame.draw.circle(screen, _col,
                                       (int(_ix + _cap_r * _dx),
                                        int(_cap_y + _cap_r * _dy)),
                                       max(3, int(_cap_r * _rr)))
                _glow = int(a * 0.8)
                if _glow > 0:
                    pygame.draw.circle(screen, (255, int(150 * a + 60), 70),
                                       (_ix, _cap_y), max(3, int(_cap_r * 0.5)))
        except Exception:
            continue


def draw_shockwaves(screen, game, cam_x, cam_y, scale):
    """v2.22.9 伤害型冲击波：两道同心扩散环，颜色随扩散衰减。
    直接画实心圆环，不分配 SRCALPHA 表面（移动端友好）。"""
    import math as _m
    waves = getattr(game, "shockwaves", None)
    if not waves:
        return
    sw, sh = screen.get_size()
    for w in waves:
        try:
            r = float(w.get("r", 0.0)) * scale
            if r < 2.0:
                continue
            cx = (float(w["x"]) - cam_x) * scale
            cy = (float(w["y"]) - cam_y) * scale
            if cx < -r - 60 or cy < -r - 60 or cx > sw + r + 60 or cy > sh + r + 60:
                continue
            maxr = max(1.0, float(w.get("max_r", 1.0)) * scale)
            k = min(1.0, r / maxr)
            a = (1.0 - k) ** 1.35
            if a <= 0.03:
                continue
            col = w.get("color", (170, 225, 255))
            wpx = max(2, int(float(w.get("width", 5.0)) * scale * (1.0 - 0.45 * k)))
            # 主波前：亮环
            c1 = (int(col[0] * (0.4 + 0.6 * a)),
                  int(col[1] * (0.4 + 0.6 * a)),
                  int(col[2] * (0.4 + 0.6 * a)))
            pygame.draw.circle(screen, c1, (int(cx), int(cy)), int(r), wpx)
            # 内侧拖尾淡环
            if r > 16:
                c2 = (int(40 + col[0] * 0.35 * a),
                      int(46 + col[1] * 0.35 * a),
                      int(56 + col[2] * 0.35 * a))
                pygame.draw.circle(screen, c2, (int(cx), int(cy)),
                                  max(1, int(r * 0.84)), max(1, wpx // 3))
        except Exception:
            continue


def _dash_ring(surface, col, x, y, r, dash=10, gap=6, w=2):
    """虚线圆（导弹索敌圈用；不分配 SRCALPHA 面）。"""
    try:
        _steps = max(18, int(r / 4))
        _seg = max(1, int(_steps * dash / float(dash + gap)))
        for _i in range(0, _steps, _seg):
            _a0 = _i / _steps * math.tau
            _a1 = (_i + _seg - 1) / _steps * math.tau
            _r0 = pygame.Rect(int(x - r), int(y - r), int(r * 2), int(r * 2))
            pygame.draw.arc(surface, col, _r0, _a0, _a1, w)
    except Exception:
        pass

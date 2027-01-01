#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
同屏多人渲染模块（v2.1.3 结构化重构）
====================================
将"同屏分屏绘制"从 draw_play.py 中抽离为数据驱动的视口编排层：
- SplitViewport：单个玩家视口的纯数据描述（玩家/相机/标签/矩形）
- build_split_viewports：由游戏状态推导视口列表（N 人同屏只需扩展玩家列表）
- render_split_viewports：统一渲染编排（subsurface 切换 + core/HUD 绘制 + 分隔线/标签）

UI 与单人完全分离：单人走 draw_play._draw_playing/_draw_hud（全屏控件），
同屏多人只走本模块 + draw_play 的 _draw_hud_split/_draw_touch_controls_split（半屏视口），
杜绝单人触控控件串染进分屏（"P1 按钮在 P2 上重合"根因修复）。

未来扩展 N 人同屏：只需让 build_split_viewports 返回 N 个 SplitViewport，
分割线/标签循环与渲染循环自动适配，无需改动 draw_play 核心。
"""
import math
import pygame
from dataclasses import dataclass


def _cjk_font(size):
    """v2.15.4：中文标签统一走游戏字体，避免 arial 渲染成方框"""
    try:
        from ui_pkg.base import FontManager
        return FontManager.get(max(9, int(size)))
    except Exception:
        return pygame.font.SysFont("arial", max(9, int(size)))


@dataclass
class SplitViewport:
    """单个玩家视口：同屏分割的纯数据描述（不持有渲染逻辑）"""
    player: object
    camera: object
    label: str          # "P1"/"P2"/...，用于 HUD 标注与升级选卡归属
    rect: pygame.Rect   # 全屏坐标系下的视口矩形（subsurface 区域）
    index: int          # 视口序号（从 0 开始，用于分隔线/标签定位）


def _screen_pos_of(wx, wy, camera, scale, shake=True, player=None):
    """世界坐标 → 视口局部屏幕坐标（与 _draw_playing_core 同口径）。

    v2.9.33：必须走 view_transform（含 zoom），旧实现只用 camera.x + scale，
    拉远视野后队友/敌人箭头、扫描标记全部偏移。
    """
    from renderer_pkg.view_transform import camera_view
    cam_x, cam_y, sc = camera_view(camera, player, scale)
    return (wx - cam_x) * sc, (wy - cam_y) * sc


def draw_teammate_arrow(surface, vw, vh, sx, sy, label, downed,
                        font_small, scale, dist_m=0):
    """对方玩家不在本视口内时，在视口边缘绘制方位箭头（倒地也显示）

    Args:
        surface: 目标表面（同屏传 subsurface，全屏网络模式传 screen）
        vw/vh: 该视口逻辑宽高（像素）
        sx/sy: 对方在视口局部坐标系下的屏幕坐标
        label: 对方玩家标签（"P1"/"P2"）
        downed: 是否倒地（倒地显示红色+“倒地”提示）
        font_small: 小号字体
        scale: 缩放
        dist_m: 世界距离（米/格），>0 时显示
    """
    margin = max(18, int(22 * scale))
    if -margin <= sx <= vw + margin and -margin <= sy <= vh + margin:
        return  # 在视口内，无需指示
    cx, cy = vw / 2.0, vh / 2.0
    dx, dy = sx - cx, sy - cy
    dist = math.hypot(dx, dy)
    if dist < 1:
        return
    ux, uy = dx / dist, dy / dist
    # 射线从视口中心指向对方方向，与视口内边（留 margin）求交
    txs = ((vw / 2.0 - margin) / abs(ux)) if abs(ux) > 1e-6 else float("inf")
    tys = ((vh / 2.0 - margin) / abs(uy)) if abs(uy) > 1e-6 else float("inf")
    t = min(txs, tys)
    px = int(cx + ux * t)
    py = int(cy + uy * t)
    # 朝向角
    ang = math.atan2(uy, ux)
    col = (220, 90, 80) if downed else (110, 220, 110)
    # 箭头三角形（沿方向旋转）v2.5.8 放大箭头便于定位
    r = max(10, int(18 * scale))
    pts = [
        (px + int(math.cos(ang) * r), py + int(math.sin(ang) * r)),
        (px + int(math.cos(ang + 2.6) * r * 0.7), py + int(math.sin(ang + 2.6) * r * 0.7)),
        (px + int(math.cos(ang - 2.6) * r * 0.7), py + int(math.sin(ang - 2.6) * r * 0.7)),
    ]
    pygame.draw.polygon(surface, col, pts)
    pygame.draw.polygon(surface, (20, 20, 20), pts, max(1, int(scale)))
    # 标签与距离
    tag_text = label + (" 倒地!" if downed else "")
    if dist_m > 0:
        tag_text += f" {dist_m:.0f}m"
    tag = font_small.render(tag_text, True, col)
    surface.blit(tag, tag.get_rect(center=(px, py + (r + 10) * (1 if uy >= 0 else -1))))


def draw_teammate_indicators(renderer, game, viewports, vp):
    """为指定视口绘制其余队友的方位指示（同屏 N 人通用）

    v2.5.7 修复：PvP 下阵营不同 = 敌人，绝不能画成绿色队友箭头（更不能暴露距离）。
    只有同阵营玩家才显示绿色方位箭头；PvP 的敌方信息统一走
    draw_enemy_player_indicators（红箭头/探测脉冲，且不常驻暴露位置）。
    """
    sw = vp.rect.width
    sh = vp.rect.height
    _pvp = bool(getattr(getattr(game, "config", None), "pvp_enabled", False))
    _my_team = getattr(vp.player, "team_id", 0)
    for other in viewports:
        if other is vp or other.player is None:
            continue
        if _pvp and getattr(other.player, "team_id", 0) != _my_team:
            continue  # PvP 异阵营 = 敌人，不画队友绿箭头
        sx, sy = _screen_pos_of(other.player.x, other.player.y, vp.camera, game.scale, player=vp.player)
        dx, dy = other.player.x - vp.player.x, other.player.y - vp.player.y
        dist_m = math.hypot(dx, dy)
        draw_teammate_arrow(renderer.screen, sw, sh, sx, sy, other.label,
                            bool(getattr(other.player, "downed", False)),
                            game.font_small, game.scale, dist_m=dist_m)


def draw_enemy_player_indicators(renderer, game, viewports, vp):
    """v2.9.32 战术扫描的敌方玩家标记：
    - 只在「战术扫描」释放瞬间记录位置，之后**不跟随、不实时更新**（红色箭头停在扫描时的位置）
    - 扫描持续时间内显示，超时自动消失
    """
    try:
        if not getattr(game.config, "pvp_enabled", False):
            return
        _marks = getattr(game, "scan_player_marks", None) or []
        if not _marks:
            return
        sw = vp.rect.width
        sh = vp.rect.height
        for _m in _marks:
            sx, sy = _screen_pos_of(_m["x"], _m["y"], vp.camera, game.scale, player=vp.player)
            _dist = float(_m.get("dist", 0.0) or 0.0)
            _lbl = str(_m.get("label", "") or "")
            _in_view = (10 <= sx <= sw - 10 and 10 <= sy <= sh - 10)
            if _in_view:
                _mr = max(8, int(10 * game.scale))
                pygame.draw.polygon(renderer.screen, (255, 60, 60),
                                    [(sx, sy - _mr), (sx + _mr, sy), (sx, sy + _mr), (sx - _mr, sy)])
                pygame.draw.polygon(renderer.screen, (255, 200, 200),
                                    [(sx, sy - _mr + 2), (sx + _mr - 2, sy),
                                     (sx, sy + _mr - 2), (sx - _mr + 2, sy)], 1)
                _txt = f"{_lbl} {int(_dist)}m" if _lbl else f"{int(_dist)}m"
                _srf = _cjk_font(max(10, int(12 * game.scale))).render(
                    _txt, True, (255, 120, 120))
                renderer.screen.blit(_srf, (sx + _mr + 4, sy - _mr))
            else:
                # 屏幕外：边缘红色箭头，只指示扫描时的方位
                cx, cy = sw // 2, sh // 2
                dx, dy = sx - cx, sy - cy
                _ang = math.atan2(dy, dx)
                _rx = min(cx, cy) * 0.88
                _ax = cx + math.cos(_ang) * _rx
                _ay = cy + math.sin(_ang) * _rx
                _mr = max(7, int(9 * game.scale))
                pygame.draw.polygon(renderer.screen, (255, 60, 60), [
                    (_ax + math.cos(_ang) * _mr, _ay + math.sin(_ang) * _mr),
                    (_ax + math.cos(_ang + 2.3) * _mr, _ay + math.sin(_ang + 2.3) * _mr),
                    (_ax + math.cos(_ang - 2.3) * _mr, _ay + math.sin(_ang - 2.3) * _mr)])
                _txt = f"{_lbl} {int(_dist)}m" if _lbl else f"{int(_dist)}m"
                _srf = _cjk_font(max(10, int(12 * game.scale))).render(
                    _txt, True, (255, 120, 120))
                renderer.screen.blit(_srf, (int(_ax) + 6, int(_ay) + 4))
    except Exception:
        pass


def _rotate_screen_region(screen, rect, angle):
    """把屏幕上某块区域就地旋转。

    v2.22.5：90/270 不再拉伸回原矩形（那样字和 UI 全被拉扁，正是"旋转后字符
    渲染有问题"的来源），改成**等比缩放 + 上下/左右补黑边**；180 是纯旋转，零损耗。
    """
    try:
        angle = int(angle) % 360
        if angle == 0:
            return
        rect = pygame.Rect(rect)
        if rect.w < 2 or rect.h < 2:
            return
        shot = screen.subsurface(rect).copy()
        rot = pygame.transform.rotate(shot, angle)
        rw, rh = rot.get_size()
        if (rw, rh) != (rect.w, rect.h):
            k = min(rect.w / float(rw), rect.h / float(rh))
            tw = max(1, int(round(rw * k)))
            th = max(1, int(round(rh * k)))
            rot = pygame.transform.smoothscale(rot, (tw, th))
            screen.fill((0, 0, 0), rect)   # 黑边（否则露出上一帧残留）
            screen.blit(rot, (rect.x + (rect.w - tw) // 2,
                              rect.y + (rect.h - th) // 2))
        else:
            screen.blit(rot, rect.topleft)
    except Exception:
        pass


def build_split_viewports(game):
    """按「本机人类玩家数」构建视口（v2.22.0：支持 1-4 人）

    * 2 人：左右各半屏（与 v2.21.0 完全一致）
    * 3/4 人：2x2 网格，空槽位不建视口（整块留黑）
    AI 永远不占视口（BotManager 也会把 AI 注册进 player3/4 槽位）。
    """
    _humans = int(getattr(game, "local_human_count", lambda: 2)() or 1)
    _humans = max(1, min(4, _humans))
    _hp = []
    for _i in range(1, _humans + 1):
        _p = None
        try:
            _p = game.player_of_slot(_i)
        except Exception:
            _p = getattr(game, "player" if _i == 1 else "player%d" % _i, None)
        if _p is not None and not getattr(_p, "is_bot", False):
            _hp.append((_i, _p))
    if not _hp and getattr(game, "player", None) is not None:
        _hp = [(1, game.player)]
    _ensure_cam = getattr(game, "camera_for", None)
    viewports = []
    for _idx, _p in _hp:
        _cam = _ensure_cam(_p) if _ensure_cam else (game.camera if _idx == 1 else None)
        if _cam is None:
            continue
        try:
            _r = game.player_view_rect(_idx)
        except Exception:
            _r = (0, 0, game.scaled_width, game.scaled_height)
        viewports.append(SplitViewport(
            player=_p, camera=_cam, label="P%d" % _idx,
            rect=pygame.Rect(int(_r[0]), int(_r[1]), int(_r[2]), int(_r[3])),
            index=_idx - 1))
    return viewports


def draw_separators(renderer, game, viewports):
    """分隔线 + 左上角玩家标签（2 人竖线 / 3-4 人十字线，空象限画「空位」）

    v2.22.10：每个视口额外描一圈边、标签加半透明底，P3/P4 边界与归属更清楚；
    HUD 布局编辑时也能据此把控件拖进正确象限。
    """
    screen = renderer.screen
    scale = game.scale
    sw = game.scaled_width
    sh = game.scaled_height
    n = len(viewports)
    if n <= 1:
        return
    try:
        _font = game.font_small
    except Exception:
        _font = None

    def _tag(vp):
        if _font is None:
            return
        try:
            _t = _font.render(vp.label, True, (255, 224, 120))
            _pad = max(3, int(4 * scale))
            _bx, _by = vp.rect.x + 6, vp.rect.y + 6
            _bw, _bh = _t.get_width() + _pad * 2, _t.get_height() + _pad
            _chip = pygame.Surface((_bw, _bh), pygame.SRCALPHA)
            _chip.fill((10, 12, 20, 178))
            screen.blit(_chip, (_bx, _by))
            screen.blit(_t, (_bx + _pad, _by + _pad // 2))
        except Exception:
            pass

    _layout = "auto"
    try:
        _layout = game.view_layout_key()
    except Exception:
        _layout = "auto"
    # 任何布局都给每块视口描边，边界一目了然（自由布局/自定义布局尤其需要）
    for vp in viewports:
        pygame.draw.rect(screen, (150, 120, 190), vp.rect, max(2, int(2 * scale)))
    if _layout != "auto":
        # v2.22.4：自由布局时十字线在新布局下毫无意义，只保留每块边框
        for vp in viewports:
            _tag(vp)
        return
    _grid = (n >= 3)
    if _grid:
        pygame.draw.line(screen, (150, 120, 190), (sw // 2, 0), (sw // 2, sh), max(2, int(2 * scale)))
        pygame.draw.line(screen, (150, 120, 190), (0, sh // 2), (sw, sh // 2), max(2, int(2 * scale)))
    else:
        pygame.draw.line(screen, (150, 120, 190), (sw // 2, 0), (sw // 2, sh), max(2, int(2 * scale)))
    for vp in viewports:
        _tag(vp)
    # 3 人时右下角是空位：明确标出来，避免玩家以为是黑屏 bug
    if n == 3:
        try:
            _e = pygame.Rect(sw // 2, sh // 2, sw - sw // 2, sh - sh // 2)
            screen.fill((10, 9, 14), _e)
            _t = game.font.render("空位（最多 4 人同屏）", True, (90, 88, 100))
            screen.blit(_t, _t.get_rect(center=_e.center))
        except Exception:
            pass
    del n


def render_split_viewports(renderer, game, viewports):
    """统一渲染编排：subsurface 切换 + 每视口 core/HUD + 分隔线/标签

    Args:
        renderer: DrawPlay 渲染器实例（复用其 _draw_playing_core/_draw_hud_split）
        game: 游戏实例
        viewports: build_split_viewports 返回的视口列表
    """
    # v2.22.11：先回到真正的显示根表面。若上一帧在 subsurface 绘制中途抛异常，
    # renderer.screen 可能残留在某个视口子表面上；此时再用全屏坐标去
    # subsurface 一个半屏表面，就会报 "subsurface rectangle outside surface area"
    # 并每帧连锁弹出错误框。沿 get_parent() 回到根表面即可切断连锁。
    root = renderer.screen
    for _ in range(8):
        try:
            _parent = root.get_parent()
        except Exception:
            _parent = None
        if _parent is None:
            break
        root = _parent
    root_rect = root.get_rect()
    renderer.screen = root
    try:
        for i, vp in enumerate(viewports):
            # v2.22.11：视口矩形一律钳制进真实表面，任何分辨率/旋转/自定义布局
            # 产生的越界坐标都不会再让 subsurface 抛 ValueError。
            r = pygame.Rect(vp.rect)
            if r.x < 0:
                r.w += r.x
                r.x = 0
            if r.y < 0:
                r.h += r.y
                r.y = 0
            r.w = min(r.w, root_rect.width - r.x)
            r.h = min(r.h, root_rect.height - r.y)
            if r.w < 2 or r.h < 2:
                continue
            vp.rect = r
            # 场景渲染在 subsurface（视口偏移由 viewport_x 补偿）
            # v2.2.7：aim_owner 区分视口——P1 视口画 P1 预瞄、P2 视口画 P2 预瞄，
            # 修复"P2技能/投掷物预瞄线全部画在P1上"（原来 _draw_playing_core 无条件画 P1）
            # v2.22.0：预瞄归属按视口真实槽位（P1..P4），不再只有 P1/P2 两种
            aim_owner = vp.label
            renderer.screen = root.subsurface(r)
            try:
                renderer._draw_playing_core(vp.player, vp.camera, viewport_x=r.x, aim_owner=aim_owner)
                # v2.8.0 打击反馈：命中标记按本视口摄像机绘制（双人各自看到自己的命中）
                try:
                    renderer._draw_hit_markers(camera=vp.camera, viewport=r)
                except Exception:
                    pass
                # v2.1.3：队友方位指示（对方不在本视口内时边缘箭头，倒地仍显示）
                draw_teammate_indicators(renderer, game, viewports, vp)
                # v2.2.9：PvP 敌方玩家位置揭示（开局 8s + 每 45s 闪 3s）
                draw_enemy_player_indicators(renderer, game, viewports, vp)
                # HUD 必须回全屏绘制（_draw_hud_split 内部用全屏绝对坐标 rect.x+…，
                # 且双人触控控件 base_x 本身含半屏偏移）
                renderer.screen = root
                renderer._draw_hud_split(vp.player, vp.label, r)
                # v2.22.4：视口整体旋转（面对面同机）。世界层与 HUD 一起转，
                # 这样对面那位玩家看到的一切都是正立的。
                _rot = 0
                try:
                    _rot = int(game.view_rotation_of(vp.label[1:]) or 0) % 360
                except Exception:
                    _rot = 0
                if _rot:
                    _rotate_screen_region(root, r, _rot)
                # v2.22.0：格挡系统已删除，这里不再补画 P1/P2 的格挡摇杆与 CD 环
            finally:
                # 无论本视口绘制是否抛异常，都把渲染目标还原到根表面，
                # 避免异常把 renderer.screen 永久留在子表面导致下一帧连锁崩溃。
                renderer.screen = root
        draw_separators(renderer, game, viewports)
    finally:
        renderer.screen = root

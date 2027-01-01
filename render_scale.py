#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""内部分辨率缩放（手机填充率优化，v2.22.12）。

原理：
    游戏仍然按“屏幕尺寸”绘制，但这个屏幕是一张比物理显示更小的离屏目标
    Surface（``target``）；每帧 ``pygame.display.flip()`` 前把目标平滑放大
    到真实显示表面（``real``）再上屏。所有绘制/UI/分屏 subsurface 都在目标
    坐标系内完成，像素填充量约为 ``scale²``（如 0.85 约省 28%，0.70 约省 51%）。

坐标一致性（关键）：
    * 鼠标事件 / ``pygame.mouse.get_pos()`` 是**物理像素**，这里统一乘
      ``sx/sy`` 换算到目标坐标系；业务代码无需逐个修改。
    * 触控 ``FINGER*`` 事件的 ``x/y`` 是 0..1 归一化坐标，游戏里乘
      ``self.scaled_width/height``（=目标尺寸），而目标是整屏等比缩小，
      因此归一化坐标天然映射到目标空间，**不在此换算**。
    * 缩放比为 1（PC / 质量档原生分辨率）时全部包装为恒等透传，零行为变化。

包装方式：只在进程内安装一次，替换 pygame 的 event/mouse/display 函数；
不改动任何业务调用点，也不影响 map_editor 等独立工具（未 configure 时直通）。
"""

import pygame

_STATE = {
    "installed": False,
    "enabled": False,
    "target": None,
    "real": None,
    "sx": 1.0,
    "sy": 1.0,
    "smooth": True,
}

_ORIG = {}

# 只换算带像素坐标的鼠标事件；FINGER 归一化坐标与 MOUSEWHEEL 刻度不动。
_MOUSE_POS_EVENTS = (
    pygame.MOUSEBUTTONDOWN,
    pygame.MOUSEBUTTONUP,
    pygame.MOUSEMOTION,
)


def _to_target_pos(pos):
    try:
        return (int(round(float(pos[0]) * _STATE["sx"])),
                int(round(float(pos[1]) * _STATE["sy"])))
    except Exception:
        return pos


def _normalize_event(ev):
    """把单个鼠标事件的物理像素坐标换算到目标坐标系（原地修改，失败不影响事件）。"""
    try:
        if ev is not None and ev.type in _MOUSE_POS_EVENTS:
            if hasattr(ev, "pos"):
                ev.pos = _to_target_pos(ev.pos)
            if ev.type == pygame.MOUSEMOTION and hasattr(ev, "rel"):
                ev.rel = (int(round(float(ev.rel[0]) * _STATE["sx"])),
                          int(round(float(ev.rel[1]) * _STATE["sy"])))
    except Exception:
        pass
    return ev


def _event_get(*args, **kwargs):
    events = _ORIG["event_get"](*args, **kwargs)
    if _STATE["enabled"]:
        try:
            for _ev in events:
                _normalize_event(_ev)
        except Exception:
            pass
    return events


def _event_poll(*args, **kwargs):
    ev = _ORIG["event_poll"](*args, **kwargs)
    if _STATE["enabled"] and ev is not None:
        _normalize_event(ev)
    return ev


def _mouse_get_pos(*args, **kwargs):
    pos = _ORIG["mouse_get_pos"](*args, **kwargs)
    return _to_target_pos(pos) if _STATE["enabled"] else pos


def _mouse_get_rel(*args, **kwargs):
    rel = _ORIG["mouse_get_rel"](*args, **kwargs)
    if not _STATE["enabled"]:
        return rel
    try:
        return (int(round(float(rel[0]) * _STATE["sx"])),
                int(round(float(rel[1]) * _STATE["sy"])))
    except Exception:
        return rel


def _display_get_surface(*args, **kwargs):
    # 业务代码里少量 pygame.display.get_surface().get_size()/绘制，
    # 在缩放启用时应拿到离屏目标，保证布局与绘制坐标一致。
    if _STATE["enabled"] and _STATE["target"] is not None:
        return _STATE["target"]
    return _ORIG["display_get_surface"](*args, **kwargs)


def _display_flip(*args, **kwargs):
    if _STATE["enabled"] and _STATE["target"] is not None and _STATE["real"] is not None:
        target = _STATE["target"]
        real = _STATE["real"]
        try:
            if target.get_size() != real.get_size():
                if _STATE["smooth"]:
                    pygame.transform.smoothscale(target, real.get_size(), real)
                else:
                    pygame.transform.scale(target, real.get_size(), real)
            else:
                real.blit(target, (0, 0))
        except Exception:
            # 放大失败也至少把目标贴到真实表面，避免上一帧残留/黑屏
            try:
                real.blit(target, (0, 0))
            except Exception:
                pass
    return _ORIG["display_flip"](*args, **kwargs)


def install():
    """安装一次性包装（幂等）。"""
    if _STATE["installed"]:
        return
    _ORIG.update({
        "event_get": pygame.event.get,
        "event_poll": pygame.event.poll,
        "mouse_get_pos": pygame.mouse.get_pos,
        "mouse_get_rel": pygame.mouse.get_rel,
        "display_get_surface": pygame.display.get_surface,
        "display_flip": pygame.display.flip,
    })
    pygame.event.get = _event_get
    pygame.event.poll = _event_poll
    pygame.mouse.get_pos = _mouse_get_pos
    pygame.mouse.get_rel = _mouse_get_rel
    pygame.display.get_surface = _display_get_surface
    pygame.display.flip = _display_flip
    _STATE["installed"] = True


def configure(real_surface, target_surface, smooth=True):
    """绑定真实显示表面与离屏目标。

    target_surface 为 None 或与 real 同尺寸时关闭缩放（恒等透传）。
    """
    install()
    _STATE["real"] = real_surface
    _STATE["target"] = target_surface
    if real_surface is not None and target_surface is not None:
        rw, rh = real_surface.get_size()
        tw, th = target_surface.get_size()
        _STATE["sx"] = (tw / float(rw)) if rw else 1.0
        _STATE["sy"] = (th / float(rh)) if rh else 1.0
        _STATE["smooth"] = bool(smooth)
        _STATE["enabled"] = (tw, th) != (rw, rh)
    else:
        _STATE["enabled"] = False
        _STATE["sx"] = 1.0
        _STATE["sy"] = 1.0
    return _STATE["enabled"]


def is_enabled():
    return bool(_STATE["enabled"])


def scale_xy():
    return _STATE["sx"], _STATE["sy"]


def target_size():
    t = _STATE["target"]
    return t.get_size() if t is not None else None

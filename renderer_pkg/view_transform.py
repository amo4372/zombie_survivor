# -*- coding: utf-8 -*-
"""v2.9.33：统一「世界 ↔ 屏幕」变换的唯一入口。

**为什么需要它**：v2.9.19 起视野扩展改为 camera.zoom 缩放，但大量绘制/
输入代码仍在用 `camera.x` + `game.scale` 直接换算。zoom ≠ 1 时正确变换是

    screen = (world - cam_x) * (scale * zoom)
    cam_x  = anchor_x - camera.width  / 2 / zoom   (anchor 默认玩家)

只用 `camera.x` 会得到"缩放前"的坐标 —— 于是预瞄线起点不在玩家身上、
范围圈整体偏移、鼠标朝向与准星错位、命中数字/特效跟着飘。

本模块把这些口径收敛成 3 个函数，渲染、输入、预览一律走这里：
- camera_view(camera, player, base_scale) → (cam_x, cam_y, scale)
- world_to_screen(...) / screen_to_world(...)
"""


def _num(v, d=0.0):
    try:
        return float(v)
    except Exception:
        return float(d)


def camera_view(camera, player, base_scale):
    """返回该视口**本帧**实际使用的 (cam_x, cam_y, scale)。

    - zoom == 1（常态）：cam 直接取 camera.x/y（含震动），scale = base_scale
    - zoom != 1：按 `_zoom_anchor`（缺省为玩家）把锚点钉在视口中心，
      推导 cam = anchor - camera.width/2/zoom，scale = base_scale * zoom
    分屏时 camera.width/height 已是「半屏逻辑宽高」（game.start_game 里设置），
    所以这里天然把玩家钉在**各自半屏中心**，不会跑到屏幕外。
    """
    base = _num(base_scale, 1.0) or 1.0
    if camera is None:
        return 0.0, 0.0, base
    shx = _num(getattr(camera, "shake_x", 0.0))
    shy = _num(getattr(camera, "shake_y", 0.0))
    zoom = _num(getattr(camera, "zoom", 1.0), 1.0)
    if zoom <= 0:
        zoom = 1.0
    # v2.9.34：允许「全图视野」技能缩到整张地图；普通技能仍以 0.30 为下限
    _zmin = _num(getattr(camera, "_zoom_min", 0.30), 0.30)
    _zmin = max(0.02, min(0.30, _zmin))
    zoom = max(_zmin, min(2.0, zoom))
    if abs(zoom - 1.0) <= 0.002 or player is None:
        return _num(getattr(camera, "x", 0.0)) - shx, _num(getattr(camera, "y", 0.0)) - shy, base
    half_w = _num(getattr(camera, "width", 0.0))
    half_h = _num(getattr(camera, "height", 0.0))
    if half_w <= 0:
        half_w = 640.0
    if half_h <= 0:
        half_h = 360.0
    _anchor = getattr(camera, "_zoom_anchor", None)
    if _anchor is not None:
        ax, ay = _num(_anchor[0]), _num(_anchor[1])
    else:
        ax, ay = _num(getattr(player, "x", 0.0)), _num(getattr(player, "y", 0.0))
    return (ax - half_w / 2.0 / zoom - shx,
            ay - half_h / 2.0 / zoom - shy,
            base * zoom)


def world_to_screen(wx, wy, cam_x, cam_y, scale, ox=0, oy=0):
    """世界坐标 → 屏幕（视口局部 + ox/oy 偏移）坐标。"""
    return (ox + (_num(wx) - _num(cam_x)) * _num(scale, 1.0),
            oy + (_num(wy) - _num(cam_y)) * _num(scale, 1.0))


def screen_to_world(sx, sy, cam_x, cam_y, scale, ox=0, oy=0):
    """屏幕坐标 → 世界坐标（ox/oy 为该视口在全屏中的原点）。"""
    s = _num(scale, 1.0)
    if s <= 0:
        s = 1.0
    return (_num(cam_x) + (_num(sx) - ox) / s,
            _num(cam_y) + (_num(sy) - oy) / s)

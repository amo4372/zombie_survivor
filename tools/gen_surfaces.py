#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成「预制二进制贴图集」（assets/gen/surf_atlas.png + surf_atlas.json）

以前那些"每帧现画"的东西——暗角、柔光、圆环、软阴影、扫描线、噪点——
身体上都是**同一张图**，只是颜色和大小不同。这里把它们一次性烘焙进一张
贴图集，运行期只做 sub-surface + 缩放（缩放结果还会被 surf_cache 缓存），
不再每帧 new 一个全屏 SRCALPHA。

用法：
    python3 tools/gen_surfaces.py            # 写入 assets/gen/
    python3 tools/gen_surfaces.py --check    # 只检查是否已存在/是否过期
"""
import hashlib
import json
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "assets", "gen")
ATLAS_PNG = "surf_atlas.png"
ATLAS_JSON = "surf_atlas.json"
ATLAS_VER = 3

# 每个 tile：(名称, 宽, 高)
TILES = [
    ("vignette", 512, 512),      # 屏幕暗角（白=遮挡，靠 alpha 控制）
    ("glow", 256, 256),          # 径向柔光（中心实、边缘虚）
    ("ring", 256, 256),          # 柔边圆环
    ("disc", 128, 128),          # 实心圆盘（软边 1px）
    ("shadow", 256, 128),        # 椭圆软阴影
    ("falloff", 256, 64),        # 单向渐隐条（激光尾迹/光柱）
    ("scanline", 8, 8),          # CRT 扫描线 tile
    ("noise", 128, 128),         # 噪点 tile（固定种子，可平铺）
    ("frost", 256, 256),         # 冰冻/霜花边缘
]


def _clear(surf, color=(0, 0, 0, 0)):
    surf.fill(color)


def _tile_vignette(s):
    w, h = s.get_size()
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    maxd = math.hypot(cx, cy)
    for y in range(h):
        for x in range(w):
            d = math.hypot(x - cx, y - cy) / maxd
            # 中心 55% 透明，边缘接近全黑（0.55→1.0 平滑上升）
            a = 0.0 if d < 0.55 else ((d - 0.55) / 0.45) ** 1.6
            s.set_at((x, y), (0, 0, 0, int(min(1.0, a) * 255)))


def _tile_glow(s):
    w, h = s.get_size()
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    r = min(cx, cy)
    for y in range(h):
        for x in range(w):
            d = math.hypot(x - cx, y - cy) / r
            a = 0.0 if d >= 1.0 else (1.0 - d) ** 2.2
            s.set_at((x, y), (255, 255, 255, int(a * 255)))


def _tile_ring(s):
    w, h = s.get_size()
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    r = min(cx, cy) - 1
    band = max(1.5, r * 0.08)
    for y in range(h):
        for x in range(w):
            d = math.hypot(x - cx, y - cy)
            k = abs(d - r) / band
            a = 0.0 if k >= 1.0 else (1.0 - k) ** 1.4
            s.set_at((x, y), (255, 255, 255, int(a * 255)))


def _tile_disc(s):
    w, h = s.get_size()
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    r = min(cx, cy) - 0.5
    for y in range(h):
        for x in range(w):
            d = math.hypot(x - cx, y - cy)
            a = 1.0 if d <= r - 1 else max(0.0, (r - d))
            s.set_at((x, y), (255, 255, 255, int(a * 255)))


def _tile_shadow(s):
    w, h = s.get_size()
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    rx, ry = cx - 0.5, cy - 0.5
    for y in range(h):
        for x in range(w):
            d = math.hypot((x - cx) / rx, (y - cy) / ry)
            a = 0.0 if d >= 1.0 else (1.0 - d) ** 1.8
            s.set_at((x, y), (0, 0, 0, int(a * 210)))


def _tile_falloff(s):
    w, h = s.get_size()
    for x in range(w):
        a = (1.0 - x / max(1.0, w - 1)) ** 1.5
        col = (255, 255, 255, int(a * 255))
        for y in range(h):
            s.set_at((x, y), col)


def _tile_scanline(s):
    w, h = s.get_size()
    for y in range(h):
        col = (0, 0, 0, 90 if y % 2 == 0 else 0)
        for x in range(w):
            s.set_at((x, y), col)


def _tile_noise(s):
    w, h = s.get_size()
    seed = 20241226
    for y in range(h):
        for x in range(w):
            # xorshift：固定种子 → 每次生成的图完全一致，可以做 hash 校验
            seed ^= (seed << 13) & 0xFFFFFFFF
            seed ^= seed >> 17
            seed ^= (seed << 5) & 0xFFFFFFFF
            v = seed & 0xFF
            s.set_at((x, y), (255, 255, 255, int(v * 0.35)))


def _tile_frost(s):
    w, h = s.get_size()
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    r = min(cx, cy) - 1
    for y in range(h):
        for x in range(w):
            d = math.hypot(x - cx, y - cy) / r
            if d <= 0.72:
                a = 0.0
            else:
                a = ((d - 0.72) / 0.28) ** 1.5 * 0.85
            s.set_at((x, y), (200, 240, 255, int(min(1.0, a) * 255)))
    # 六道霜纹
    for k in range(6):
        ang = math.pi / 3 * k
        for t in range(0, 100):
            p = 0.45 + t / 100.0 * 0.55
            if p > 1.0:
                break
            xx = int(cx + math.cos(ang) * p * r)
            yy = int(cy + math.sin(ang) * p * r)
            for dx, dy in ((0, 0), (1, 0), (0, 1)):
                if 0 <= xx + dx < w and 0 <= yy + dy < h:
                    s.set_at((xx + dx, yy + dy), (235, 252, 255, 150))


_BUILDERS = {
    "vignette": _tile_vignette,
    "glow": _tile_glow,
    "ring": _tile_ring,
    "disc": _tile_disc,
    "shadow": _tile_shadow,
    "falloff": _tile_falloff,
    "scanline": _tile_scanline,
    "noise": _tile_noise,
    "frost": _tile_frost,
}


def build_atlas(path_png, path_json):
    pygame.init()
    pygame.display.set_mode((64, 64))
    # 简单货架排布：一行行往右放，超高就换行
    atlas_w = 1024
    x = y = 0
    row_h = 0
    rects = {}
    for name, w, h in TILES:
        if x + w > atlas_w:
            x = 0
            y += row_h + 2
            row_h = 0
        rects[name] = [x, y, w, h]
        x += w + 2
        row_h = max(row_h, h)
    atlas_h = y + row_h
    atlas = pygame.Surface((atlas_w, atlas_h), pygame.SRCALPHA)
    atlas.fill((0, 0, 0, 0))
    for name, w, h in TILES:
        tile = pygame.Surface((w, h), pygame.SRCALPHA)
        _BUILDERS[name](tile)
        rx, ry, _, _ = rects[name]
        atlas.blit(tile, (rx, ry))
    os.makedirs(os.path.dirname(path_png), exist_ok=True)
    pygame.image.save(atlas, path_png)
    with open(path_png, "rb") as f:
        _sha = hashlib.sha256(f.read()).hexdigest()[:16]
    meta = {
        "version": ATLAS_VER,
        "atlas": ATLAS_PNG,
        "size": [atlas_w, atlas_h],
        "sha256_16": _sha,
        "tiles": rects,
    }
    with open(path_json, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta


def main():
    check = "--check" in sys.argv
    png = os.path.join(OUT_DIR, ATLAS_PNG)
    js = os.path.join(OUT_DIR, ATLAS_JSON)
    if check:
        if not (os.path.exists(png) and os.path.exists(js)):
            print("MISSING")
            return 2
        meta = json.load(open(js, encoding="utf-8"))
        ok = meta.get("version") == ATLAS_VER
        print("OK" if ok else "STALE")
        return 0 if ok else 3
    meta = build_atlas(png, js)
    sz = os.path.getsize(png)
    print("写入 %s (%dx%d, %.1f KB, %d tiles)" % (
        png, meta["size"][0], meta["size"][1], sz / 1024.0, len(meta["tiles"])))
    print("写入 %s (version=%d, sha=%s)" % (js, ATLAS_VER, meta["sha256_16"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

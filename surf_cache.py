# -*- coding: utf-8 -*-
"""Surface 预制与缓存（v2.21.0）

为什么要有这个模块：以前渲染层大量「每帧现画一张 Surface」——暗角、柔光、
圆环、软阴影、全屏遮罩——每帧都 `pygame.Surface((w, h), SRCALPHA)`。在手机上
(1080×2400) 一张全屏 SRCALPHA 就是 ~10MB，一帧画几张、遇到爆炸/多特效就是
几十 MB 的瞬时分配，GC 跟不上就 OOM 闪退。

现在改成两层：

1. **预制二进制贴图集**（`assets/gen/surf_atlas.png`，由 `tools/gen_surfaces.py`
   烘焙）：暗角/柔光/圆环/圆盘/软阴影/渐隐条/扫描线/噪点/霜花全部预先画好，
   运行期只做 sub-surface + 缩放，不再逐像素现算。
2. **有字节预算的 LRU 缓存**：缩放/染色结果按 key 缓存，总量超过预算就按
   LRU 淘汰；全屏遮罩走**固定池**（同名同尺寸只分配一次，用前 clear），
   帧内不再新增全屏 Surface。

预算按画质档位/是否手机自动收紧（性能 20MB / 均衡 40MB / 高画质 72MB，
手机再砍一半）。`stats()` 给开发者面板显示占用，`trim()` 在切场景/结算时清。

任何一处取不到贴图集（老包、资源被删）都会自动退化成"运行期现画一张"，
不会崩，只是那一张不进缓存。
"""
import json
import math
import os

import pygame

_ATLAS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "gen")
_ATLAS_PNG = "surf_atlas.png"
_ATLAS_JSON = "surf_atlas.json"

# 画质档位 → 预算（MB）
_BUDGET_BY_QUALITY = {
    "performance": 20.0,
    "balanced": 40.0,
    "quality": 72.0,
}


def _surface_bytes(surf):
    try:
        w, h = surf.get_size()
        bpp = surf.get_bytesize()
        return int(w) * int(h) * int(bpp)
    except Exception:
        return 0


class SurfCache(object):
    def __init__(self):
        self.atlas = None
        self.tiles = {}
        self.quality = "balanced"
        self.is_android = False
        self._entries = {}          # key -> Surface
        self._order = []            # LRU 顺序（旧 → 新）
        self._bytes = 0
        self._peak = 0
        self._overlays = {}         # (name, w, h) -> Surface
        self._overlay_bytes = 0
        self._budget = 40 * 1024 * 1024
        self._max_entries = 512
        self.hits = 0
        self.misses = 0
        self.alloc_count = 0        # 真正 new 出来的 Surface 数（监控用）
        self.overlay_allocs = 0
        self.last_trim_reason = ""

    # ---------------- 初始化 ----------------
    def load_atlas(self):
        """加载预制贴图集；失败返回 False（调用方退化为现画）"""
        try:
            js = os.path.join(_ATLAS_DIR, _ATLAS_JSON)
            png = os.path.join(_ATLAS_DIR, _ATLAS_PNG)
            if not (os.path.exists(js) and os.path.exists(png)):
                return False
            with open(js, "r", encoding="utf-8") as f:
                meta = json.load(f)
            atlas = pygame.image.load(png)
            try:
                atlas = atlas.convert_alpha()
            except Exception:
                pass
            self.atlas = atlas
            self.tiles = {k: tuple(v) for k, v in (meta.get("tiles") or {}).items()}
            return bool(self.tiles)
        except Exception:
            self.atlas = None
            self.tiles = {}
            return False

    def ensure_atlas(self):
        if self.atlas is None:
            self.load_atlas()
        return self.atlas is not None

    def configure(self, quality=None, is_android=None, budget_mb=None):
        if quality in _BUDGET_BY_QUALITY:
            self.quality = quality
        if is_android is not None:
            self.is_android = bool(is_android)
        if budget_mb is None:
            mb = _BUDGET_BY_QUALITY.get(self.quality, 40.0)
            if self.is_android:
                mb *= 0.5
            budget_mb = mb
        self._budget = int(float(budget_mb) * 1024 * 1024)
        self.enforce()
        return self._budget

    # ---------------- 贴图集 ----------------
    def tex(self, name):
        """取贴图集里的一块（subsurface 不复制像素，零额外内存）"""
        if not self.ensure_atlas():
            return None
        rect = self.tiles.get(name)
        if rect is None:
            return None
        try:
            return self.atlas.subsurface(pygame.Rect(rect))
        except Exception:
            return None

    # ---------------- LRU ----------------
    def _touch(self, key):
        try:
            self._order.remove(key)
        except ValueError:
            pass
        self._order.append(key)

    def _evict(self, key):
        surf = self._entries.pop(key, None)
        if surf is not None:
            self._bytes -= _surface_bytes(surf)
            try:
                del surf
            except Exception:
                pass
        try:
            self._order.remove(key)
        except ValueError:
            pass

    def enforce(self):
        """超预算就按 LRU 淘汰，直到回到预算内"""
        while self._bytes > self._budget and self._order:
            self._evict(self._order[0])
        while len(self._entries) > self._max_entries and self._order:
            self._evict(self._order[0])
        self._peak = max(self._peak, self._bytes)

    def get(self, key, builder):
        surf = self._entries.get(key)
        if surf is not None:
            self.hits += 1
            self._touch(key)
            return surf
        self.misses += 1
        try:
            surf = builder()
        except Exception:
            return None
        if surf is None:
            return None
        self.alloc_count += 1
        self._entries[key] = surf
        self._order.append(key)
        self._bytes += _surface_bytes(surf)
        self.enforce()
        return surf

    def put(self, key, surf):
        """外部直接塞一张（已建好的）进去，计入全局预算"""
        if surf is None:
            return None
        old = self._entries.pop(key, None)
        if old is not None:
            self._bytes -= _surface_bytes(old)
            try:
                del old
            except Exception:
                pass
            try:
                self._order.remove(key)
            except ValueError:
                pass
        self._entries[key] = surf
        self._order.append(key)
        self._bytes += _surface_bytes(surf)
        self.enforce()
        return surf

    def has(self, key):
        return key in self._entries

    def drop_prefix(self, prefix):
        for key in [k for k in self._entries if isinstance(k, str) and k.startswith(prefix)]:
            self._evict(key)

    # ---------------- 缩放 / 染色 ----------------
    def scaled(self, name, w, h, color=None, alpha=None):
        """把贴图集里的 tile 缩放到 (w, h)，按 (name,w,h,color,alpha) 缓存"""
        w = max(1, int(round(w)))
        h = max(1, int(round(h)))
        if w * h > 4 * 1024 * 1024:      # 单张超过 4M 像素直接放弃缓存（宁可不画也别炸内存）
            return None
        key = (name, w, h, color, alpha)
        cached = self._entries.get(key)
        if cached is not None:
            self.hits += 1
            self._touch(key)
            return cached

        def _build():
            src = self.tex(name)
            if src is None:
                return None
            try:
                out = pygame.transform.smoothscale(src, (w, h))
            except Exception:
                out = pygame.transform.scale(src, (w, h))
            if color is not None or alpha is not None:
                out = out.copy()
                if color is not None:
                    try:
                        out.fill(tuple(int(c) for c in color[:3]) + (255,),
                                 special_flags=pygame.BLEND_RGBA_MULT)
                    except Exception:
                        pass
                if alpha is not None:
                    try:
                        out.set_alpha(max(0, min(255, int(alpha))))
                    except Exception:
                        pass
            return out

        return self.get(key, _build)

    def glow(self, radius, color=(255, 255, 255), alpha=120):
        r = max(1, int(radius))
        return self.scaled("glow", r * 2, r * 2, color, alpha)

    def ring(self, radius, color=(255, 255, 255), alpha=200):
        r = max(1, int(radius))
        return self.scaled("ring", r * 2, r * 2, color, alpha)

    def disc(self, radius, color=(255, 255, 255), alpha=255):
        r = max(1, int(radius))
        return self.scaled("disc", r * 2, r * 2, color, alpha)

    def vignette(self, w, h, alpha=150):
        return self.scaled("vignette", w, h, None, alpha)

    def shadow(self, w, h, alpha=140):
        return self.scaled("shadow", w, h, None, alpha)

    # ---------------- 全屏遮罩池 ----------------
    def overlay(self, name, size):
        """取一张已清空的全屏 SRCALPHA（同名同尺寸只分配一次）"""
        try:
            w, h = int(size[0]), int(size[1])
        except Exception:
            return None
        if w <= 0 or h <= 0:
            return None
        key = (name, w, h)
        surf = self._overlays.get(key)
        if surf is None:
            # 尺寸变了：同名的旧尺寸直接释放，避免多份全屏常驻
            for k in [k for k in self._overlays if k[0] == name and k != key]:
                old = self._overlays.pop(k, None)
                if old is not None:
                    self._overlay_bytes -= _surface_bytes(old)
                    del old
            try:
                surf = pygame.Surface((w, h), pygame.SRCALPHA)
            except Exception:
                return None
            self.overlay_allocs += 1
            self._overlays[key] = surf
            self._overlay_bytes += _surface_bytes(surf)
        else:
            surf.fill((0, 0, 0, 0))
        return surf

    # ---------------- 清理 / 统计 ----------------
    def trim(self, reason="", drop_overlays=False, keep_bytes=0):
        """释放缩放缓存（保留贴图集本身，subsurface 不占额外内存）"""
        self.last_trim_reason = reason
        for key in list(self._entries.keys()):
            self._evict(key)
        if drop_overlays:
            for key in list(self._overlays.keys()):
                surf = self._overlays.pop(key, None)
                if surf is not None:
                    self._overlay_bytes -= _surface_bytes(surf)
                    del surf
        self._peak = 0

    def stats(self):
        return {
            "quality": self.quality,
            "budget_mb": round(self._budget / 1048576.0, 1),
            "cache_mb": round(self._bytes / 1048576.0, 2),
            "overlay_mb": round(self._overlay_bytes / 1048576.0, 2),
            "peak_mb": round(self._peak / 1048576.0, 2),
            "entries": len(self._entries),
            "overlays": len(self._overlays),
            "hits": self.hits,
            "misses": self.misses,
            "allocs": self.alloc_count,
            "atlas": bool(self.tiles),
        }

    def describe(self):
        s = self.stats()
        return ("Surface缓存 %.1f/%.1fMB（峰值 %.1fMB，%d 项，遮罩 %.1fMB）"
                % (s["cache_mb"], s["budget_mb"], s["peak_mb"],
                   s["entries"], s["overlay_mb"]))


cache = SurfCache()


def _freeze(key):
    """把 list/tuple/dict 等做成可哈希的缓存键"""
    if isinstance(key, (tuple, list)):
        return tuple(_freeze(k) for k in key)
    if isinstance(key, dict):
        return tuple(sorted((k, _freeze(v)) for k, v in key.items()))
    return key


class CacheDict(object):
    """长得像 dict、实际落在全局字节预算里的小缓存。

    渲染层历史上有一堆 `if key not in self._xxx_cache: build; cache[key]=surf`，
    每份都是**独立的、无上限的**全屏 Surface 字典——手机上一份就能吃掉几百 MB
    （buff 边缘光 50 档 × 10MB）。换成这个之后，所有这类缓存共享 surf_cache
    的 LRU 与预算，超了自动淘汰最久没用的，不会再悄悄堆到 OOM。
    """

    __slots__ = ("name", "_prefix")

    def __init__(self, name):
        self.name = name
        self._prefix = "@%s|" % name

    def _k(self, key):
        return self._prefix + repr(_freeze(key))

    def __contains__(self, key):
        return cache.has(self._k(key))

    def __getitem__(self, key):
        return cache._entries[self._k(key)]

    def __setitem__(self, key, surf):
        cache.put(self._k(key), surf)

    def get(self, key, default=None):
        got = cache._entries.get(self._k(key))
        return default if got is None else got

    def pop(self, key, default=None):
        k = self._k(key)
        got = cache._entries.get(k)
        if got is None:
            return default
        cache._evict(k)
        return got

    def clear(self):
        cache.drop_prefix(self._prefix)

    def __len__(self):
        return sum(1 for k in cache._entries
                   if isinstance(k, str) and k.startswith(self._prefix))

    def keys(self):
        return [k for k in cache._entries if isinstance(k, str) and k.startswith(self._prefix)]

    def __bool__(self):
        return True   # 兼容 `if not hasattr(...)` 之后 `if not cache:` 的写法


# ---------------- 模块级快捷函数 ----------------
def tex(name):
    return cache.tex(name)


def scaled(name, w, h, color=None, alpha=None):
    return cache.scaled(name, w, h, color, alpha)


def glow(radius, color=(255, 255, 255), alpha=120):
    return cache.glow(radius, color, alpha)


def ring(radius, color=(255, 255, 255), alpha=200):
    return cache.ring(radius, color, alpha)


def disc(radius, color=(255, 255, 255), alpha=255):
    return cache.disc(radius, color, alpha)


def vignette(w, h, alpha=150):
    return cache.vignette(w, h, alpha)


def overlay(name, size):
    return cache.overlay(name, size)


def cdict(name):
    """建一个受全局预算约束的 dict 式缓存"""
    return CacheDict(name)


def trim(reason="", drop_overlays=False):
    cache.trim(reason, drop_overlays)


def stats():
    return cache.stats()


def configure(**kw):
    return cache.configure(**kw)


def blit_glow(surface, cx, cy, radius, color=(255, 255, 255), alpha=120):
    """在 (cx, cy) 画一团柔光（贴图集缩放 + 缓存，不现画 radial 渐变）"""
    s = cache.glow(radius, color, alpha)
    if s is None:
        return False
    r = max(1, int(radius))
    surface.blit(s, (int(cx) - r, int(cy) - r))
    return True


def blit_disc(surface, cx, cy, radius, color=(255, 255, 255), alpha=255):
    s = cache.disc(radius, color, alpha)
    if s is None:
        return False
    r = max(1, int(radius))
    surface.blit(s, (int(cx) - r, int(cy) - r))
    return True


def blit_vignette(surface, alpha=150):
    """给整屏压一圈暗角（用预制的 512 暗角图缩放，不再逐像素画）"""
    try:
        w, h = surface.get_size()
    except Exception:
        return False
    s = cache.vignette(w, h, alpha)
    if s is None:
        return False
    surface.blit(s, (0, 0))
    return True

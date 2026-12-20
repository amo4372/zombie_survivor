# -*- coding: utf-8 -*-
"""v2.19.0 精灵缓存（SpriteCache）

以前很多单位是**每帧现算**画出来的：军犬、地雷、支援兵身上的细节……
一次两次看不出，屏幕上一多（十几条狗腿、几十颗雷）就是纯 CPU 开销，
手机上尤其明显（用户反复提过性能）。

这里的做法很土但有效：
  1. 需要的东西**第一次**画到一张 SRCALPHA 的 Surface 上；
  2. 之后每帧只做一次 blit（GPU 侧的贴图拷贝），不再重复画线画圆；
  3. key 里带上「尺寸档位」，尺寸变化不会无限增生缓存。

尺寸按 0.25 倍缩放量化（手机上同一缩放级别基本稳定），缓存上限 384 张，
超了就整体清空重建 —— 比"内存慢慢涨到 OOM"安全。
"""

import pygame

MAX_ENTRIES = 384


class SpriteCache:
    _store = {}

    # ------------------------------------------------------------------
    @classmethod
    def surface(cls, key, factory):
        """取一张缓存贴图；没有就用 factory() 生成一张存起来。"""
        surf = cls._store.get(key)
        if surf is not None:
            return surf
        try:
            surf = factory()
        except Exception:
            surf = None
        if surf is None:
            return None
        if len(cls._store) >= MAX_ENTRIES:
            cls._store.clear()
        cls._store[key] = surf
        return surf

    # ------------------------------------------------------------------
    @classmethod
    def size_key(cls, scale, quant=0.25):
        """把连续缩放量化成档位，避免缓存被浮点抖动撑爆。"""
        try:
            return max(1, int(round(float(scale) / quant)))
        except Exception:
            return 4

    # ------------------------------------------------------------------
    @classmethod
    def clear(cls):
        cls._store.clear()

    @classmethod
    def stats(cls):
        return {"entries": len(cls._store)}

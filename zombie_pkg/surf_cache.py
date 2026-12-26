# -*- coding: utf-8 -*-
"""兼容层：Surface 缓存已上移到仓库根 `surf_cache.py`（避免 zombie_pkg ↔ renderer_pkg
互相 import 造成循环）。这里只做转发，老代码 `from zombie_pkg import surf_cache` 照旧可用。
"""
from surf_cache import (  # noqa: F401
    SurfCache, CacheDict, cache, tex, scaled, glow, ring, disc, vignette, overlay,
    cdict, trim, stats, configure, blit_glow, blit_disc, blit_vignette,
)

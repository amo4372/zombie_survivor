#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主游戏模块壳（v2.0.9 起逻辑拆分至 zombie_pkg 包，保持 import 兼容）

v2.0.10 兼容引导：旧版本更新器（平铺式）只复制顶层 .py 与 assets 目录，
不会复制 zombie_pkg/renderer_pkg 子目录。因此启动时若发现包目录缺失，
自动从 assets/_pkg_compat.zip（随 assets 一同被旧版更新器带过来）解包自愈，
保证旧版本玩家无需手动操作即可升级到包结构新版本。
"""
import os
import sys
import zipfile

_SAFE_BASE = os.path.dirname(os.path.abspath(__file__))


_PKG_DIRS = ("zombie_pkg", "renderer_pkg", "ui_pkg", "entities_pkg")


def _ensure_package_dirs():
    """包目录缺失时从 assets/_pkg_compat.zip 自愈解包。返回 0=无需处理 / N=解包数 / -1=失败

    v2.1.3：检查清单覆盖全部包目录（zombie_pkg/renderer_pkg/ui_pkg/entities_pkg），
    平铺旧版升级不再因 ui_pkg/entities_pkg 缺失崩溃（ui.py/entities.py 顶层 shim 依赖它们）。

    v2.22.6 安全加固：
    * 只解出**确实缺失的包目录**前缀下的成员，zip 根目录的顶层 .py（例如
      surf_cache.py）一律不解，避免旧兼容包把根级实现覆盖成转发壳；
    * 目标已存在的文件一律不覆盖（半更新/多来源合并时保护新版文件）；
    * 防御 zip-slip 路径穿越。
    """
    missing = [p for p in _PKG_DIRS
               if not os.path.isdir(os.path.join(_SAFE_BASE, p))]
    if not missing:
        return 0
    compat = os.path.join(_SAFE_BASE, "assets", "_pkg_compat.zip")
    if not os.path.exists(compat):
        return -1
    missing_set = set(missing)
    extracted = 0
    try:
        with zipfile.ZipFile(compat) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                rel = info.filename.replace("\\", "/").lstrip("/")
                parts = [p for p in rel.split("/") if p not in ("", ".")]
                if not parts:
                    continue
                # 兼容可能存在的单层版本前缀（zombie_survivor_vX.Y.Z/zombie_pkg/...）
                cut = 0
                if parts[0] not in missing_set:
                    hit = next((i for i, p in enumerate(parts) if p in missing_set), -1)
                    if hit <= 0:
                        # 根目录文件或不属于缺失包：跳过（关键：不覆盖根级 .py）
                        continue
                    cut = hit
                    parts = parts[hit:]
                if parts[0] not in missing_set:
                    continue
                dst_rel = os.path.join(*parts)
                dst = os.path.abspath(os.path.join(_SAFE_BASE, dst_rel))
                if not dst.startswith(os.path.abspath(_SAFE_BASE) + os.sep):
                    continue  # zip-slip 防护
                if os.path.exists(dst):
                    continue  # 已存在不覆盖
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with zf.open(info) as src, open(dst, "wb") as out:
                    import shutil
                    shutil.copyfileobj(src, out)
                extracted += 1
        return len(missing) if extracted > 0 else 0
    except Exception:
        return -1


_ensure_package_dirs()
# v2.22.6：导入 zombie_pkg 之前先修复 surf_cache 同名循环导入/被覆盖问题
try:
    import boot_repair as _boot_repair
    _boot_repair.ensure_surf_cache()
except Exception:
    pass
from zombie_pkg import Game, Config, logger, _save_encrypt, _save_decrypt  # noqa: F401
from config import GameState  # noqa: F401  （兼容 from game import GameState）

if __name__ == "__main__":
    try:
        game = Game()
        game.run()
    except Exception as e:
        logger.log_exception(e)
        raise

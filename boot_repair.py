# -*- coding: utf-8 -*-
"""启动前自愈（v2.22.6）。

在 ``import game`` / ``import zombie_pkg`` **之前**调用，只依赖标准库，
任何异常都不得阻断启动。

修复两类历史事故：

1. ``zombie_pkg/surf_cache.py`` 旧版是 ``from surf_cache import ...`` 转发壳。
   当 ``zombie_pkg/`` 被放到 ``sys.path`` 最前面时，顶层名 ``surf_cache``
   会解析到转发壳自己，形成循环导入，安卓启动即崩：
   ``ImportError: cannot import name 'SurfCache' from partially initialized
   module 'surf_cache'``。

2. 根目录 ``surf_cache.py``（真正的实现，约 15KB）被旧版平铺更新器 /
   旧 ``_pkg_compat.zip`` 解压覆盖成了转发壳或被截断。此时优先从本地
   已下载的更新包缓存里恢复完整实现；找不到就保持原样，交给
   ``boot_guard`` 走在线更新兜底。
"""

import os
import sys
import glob
import zipfile

_ROOT = os.path.dirname(os.path.abspath(__file__))
_ROOT_SC = os.path.join(_ROOT, "surf_cache.py")
_PKG_SC = os.path.join(_ROOT, "zombie_pkg", "surf_cache.py")

# 与仓库内 zombie_pkg/surf_cache.py 等价的精简稳健版（按绝对路径加载根实现，
# 绝不 import 顶层同名模块，因此不会自导入）。
_PKG_SHIM = '''# -*- coding: utf-8 -*-
"""兼容层：真正实现在仓库根 surf_cache.py；按绝对路径加载，避免同名循环导入。"""
import os as _os
import sys as _sys
import importlib.util as _ilu

_m = None
_R = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_P = _os.path.join(_R, "surf_cache.py")
try:
    _s = _ilu.spec_from_file_location("_zs_surf_cache_root_impl", _P)
    if _s is not None and _s.loader is not None:
        _m = _ilu.module_from_spec(_s)
        _sys.modules.setdefault("_zs_surf_cache_root_impl", _m)
        _s.loader.exec_module(_m)
except Exception:
    _m = None
if _m is None:
    try:
        import surf_cache as _m  # type: ignore
    except Exception:
        _m = None
if _m is not None:
    for _k in dir(_m):
        if not _k.startswith("__"):
            globals()[_k] = getattr(_m, _k)

def __getattr__(name):
    if _m is not None:
        return getattr(_m, name)
    raise AttributeError(name)
'''


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def _is_real_impl(text):
    """根 surf_cache.py 真正实现的标志：定义了 SurfCache 类。"""
    return bool(text) and "class SurfCache" in text


def _is_old_self_import_shim(text):
    if not text:
        return False
    if "_zs_surf_cache_root_impl" in text:
        return False
    # 旧转发壳：from surf_cache import ( ... )，且自身没有实现类
    if "class SurfCache" in text:
        return False
    return ("from surf_cache import" in text) or ("import surf_cache" in text)


def _write_atomic(path, data):
    tmp = path + ".bootrepair.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _find_good_root_impl_in_zips():
    """在本地更新缓存 / releases 里找一份完整的根级 surf_cache.py。

    返回 bytes 或 None。只认根目录（或带版本顶层目录）下的 surf_cache.py，
    明确排除 zombie_pkg/surf_cache.py 转发壳。
    """
    candidates = []
    for pat in (
        os.path.join(_ROOT, "_update_cache", "*.zip"),
        os.path.join(_ROOT, "releases", "*.zip"),
        os.path.join(_ROOT, "*.zip"),
    ):
        candidates.extend(glob.glob(pat))
    # 新的优先（mtime 倒序）
    candidates = sorted(set(candidates),
                        key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0,
                        reverse=True)
    for zp in candidates:
        try:
            with zipfile.ZipFile(zp) as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    rel = info.filename.replace("\\", "/").lstrip("/")
                    parts = rel.split("/")
                    if parts[-1] != "surf_cache.py":
                        continue
                    # 排除包内转发壳：zombie_pkg/surf_cache.py
                    if "zombie_pkg" in parts[:-1] or "renderer_pkg" in parts[:-1] \
                            or "ui_pkg" in parts[:-1] or "entities_pkg" in parts[:-1]:
                        continue
                    try:
                        raw = zf.read(info)
                    except Exception:
                        continue
                    if b"class SurfCache" not in raw:
                        continue
                    return raw
        except Exception:
            continue
    return None


def repair_package_shim():
    """zombie_pkg/surf_cache.py 若是旧的自导入转发壳，替换为路径加载版。"""
    try:
        text = _read_text(_PKG_SC)
        if _is_old_self_import_shim(text) or not text.strip():
            os.makedirs(os.path.dirname(_PKG_SC), exist_ok=True)
            _write_atomic(_PKG_SC, _PKG_SHIM.encode("utf-8"))
            return True
    except Exception:
        pass
    return False


def repair_root_impl():
    """根 surf_cache.py 缺失/是转发壳/被截断时，尝试从本地 zip 恢复。"""
    try:
        text = _read_text(_ROOT_SC)
        if _is_real_impl(text):
            return False
        raw = _find_good_root_impl_in_zips()
        if raw:
            _write_atomic(_ROOT_SC, raw)
            return True
    except Exception:
        pass
    return False


def ensure_surf_cache():
    """启动入口：先修包内转发壳，再尝试恢复根实现。返回修复动作列表。"""
    actions = []
    try:
        if repair_package_shim():
            actions.append("package_shim")
        if repair_root_impl():
            actions.append("root_impl")
    except Exception:
        # 自愈绝不能阻断游戏启动
        pass
    return actions


if __name__ == "__main__":
    print("boot_repair actions:", ensure_surf_cache())

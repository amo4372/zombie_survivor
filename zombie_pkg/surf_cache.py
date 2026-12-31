# -*- coding: utf-8 -*-
"""兼容层：Surface 缓存的真正实现位于仓库根目录 ``surf_cache.py``。

历史事故（v2.22.5 安卓启动即崩）
--------------------------------
本文件旧版写成 ``from surf_cache import (...)``。当 ``zombie_pkg/`` 被加到
``sys.path`` 最前面时（安卓启动器、平铺旧包、某些调试入口都会这样），
``import surf_cache`` 会解析到**本文件自己**，于是：

    ImportError: cannot import name 'SurfCache' from partially initialized
    module 'surf_cache' (most likely due to a circular import)

现在改为按**绝对文件路径**加载根实现，并使用唯一模块别名，无论 ``sys.path``
顺序如何都不会导入到自己；同时保留 ``from zombie_pkg.surf_cache import X``
与 ``import zombie_pkg.surf_cache as _sc`` 两种用法。
"""
import os
import sys
import importlib.util

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_IMPL_PATH = os.path.join(_ROOT, "surf_cache.py")
_IMPL_NAME = "_zs_surf_cache_root_impl"

_impl = None

# 1) 正常布局：项目根在 sys.path 上，顶层 surf_cache 就是根实现，直接复用，
#    保证 zombie_pkg.surf_cache.SurfCache 与 surf_cache.SurfCache 是同一个类。
try:
    import surf_cache as _cand  # type: ignore
    _cand_file = os.path.abspath(getattr(_cand, "__file__", "") or "")
    if _cand_file and _cand_file != os.path.abspath(__file__):
        _impl = _cand
except Exception:
    _impl = None

# 2) 遮蔽场景：zombie_pkg 被插到 sys.path 最前，import surf_cache 会拿到本文件
#    自己（部分初始化的模块）。此时按绝对路径加载根实现，并用唯一模块名，
#    彻底避开自导入循环。
if _impl is None:
    try:
        _spec = importlib.util.spec_from_file_location(_IMPL_NAME, _IMPL_PATH)
        if _spec is not None and _spec.loader is not None:
            _impl = importlib.util.module_from_spec(_spec)
            # 先注册，避免实现内部若反向 import 时拿到半成品
            sys.modules.setdefault(_IMPL_NAME, _impl)
            _spec.loader.exec_module(_impl)
    except Exception:
        _impl = None

if _impl is not None:
    for _k in dir(_impl):
        if not _k.startswith("__"):
            globals()[_k] = getattr(_impl, _k)


def __getattr__(name):
    # PEP 562：任何未显式复制的名字都转发给根实现
    if _impl is not None:
        return getattr(_impl, name)
    raise AttributeError(
        "zombie_pkg.surf_cache: 根实现 %s 加载失败" % _IMPL_PATH
    )

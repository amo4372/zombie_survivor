# -*- coding: utf-8 -*-
"""v2.22.6 快速冒烟测试（不初始化 main.Game()，几秒内跑完）

覆盖本轮严重修复：
  1. 安卓启动崩溃 surf_cache 循环导入：
     - 正常路径 import surf_cache / zombie_pkg.surf_cache 是同一份实现；
     - 模拟 zombie_pkg 被插到 sys.path 最前（设备上的遮蔽场景）也不能自导入。
  2. boot_repair 能把被旧更新器/兼容包写坏的根 surf_cache.py 从本地更新包恢复，
     并把 zombie_pkg/surf_cache.py 旧转发壳替换成路径加载版。
  3. 同屏 P2/P3/P4 摇杆卡死根因：touch_in_slot / view_point_unrotate 使用
     物理像素矩形，不再重复乘 self.scale（scale=1.5 时旧逻辑判定区整体右移）。
  4. 四人模式升级选卡：P3/P4 有独立选择器，区域严格跟随 player_view_rect，
     绘制/输入度量一致；P1/P2 满高视口保持旧字号。
  5. 漏打包静态检测（长期要求）：根目录与各包 .py 的顶层本地 import 目标必须存在，
     且关键模块内容正确（根实现含 class SurfCache；包垫片不得自导入）。

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2226.py
"""
import ast
import compileall
import importlib.util
import os
import py_compile
import subprocess
import sys
import tempfile
import types
import zipfile

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(_here)
sys.path.insert(0, _root)
os.chdir(_root)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

PASS = 0
FAIL = 0
FAILS = []


def chk(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  [OK] %s" % name)
    else:
        FAIL += 1
        FAILS.append(name)
        print("  [FAIL] %s %s" % (name, extra))


# ----------------------------------------------------------------------
# 1) 全量语法编译（根目录 + 四个包）
# ----------------------------------------------------------------------
print("[1] 语法编译")
_compile_dirs = [_root,
                 os.path.join(_root, "zombie_pkg"),
                 os.path.join(_root, "renderer_pkg"),
                 os.path.join(_root, "ui_pkg"),
                 os.path.join(_root, "entities_pkg")]
for _d in _compile_dirs:
    if not os.path.isdir(_d):
        continue
    ok = compileall.compile_dir(_d, quiet=1, maxlevels=1,
                                rx=__import__("re").compile(r"__pycache__"))
    chk("编译通过: %s" % os.path.basename(_d) or _d, ok)

# ----------------------------------------------------------------------
# 2) surf_cache 导入（子进程，隔离 import 期副作用）
# ----------------------------------------------------------------------
print("[2] surf_cache 导入与遮蔽场景")
_child = r'''
import os, sys
root = sys.argv[1]
mode = sys.argv[2]
sys.path.insert(0, root)
if mode == "shadow":
    # 复现安卓：zombie_pkg 被放到 sys.path 最前面，顶层 surf_cache 命中包内垫片
    sys.path.insert(0, os.path.join(root, "zombie_pkg"))
import surf_cache as a
assert hasattr(a, "SurfCache"), "root surf_cache missing SurfCache"
if mode == "normal":
    import zombie_pkg.surf_cache as b
    assert b.SurfCache is a.SurfCache, "two SurfCache classes"
    assert callable(getattr(b, "cache", None)) or hasattr(b, "cache")
print("CHILD_OK", getattr(a, "__file__", ""))
'''
for _mode in ("normal", "shadow"):
    try:
        _r = subprocess.run([sys.executable, "-c", _child, _root, _mode],
                            capture_output=True, text=True, timeout=180,
                            env={**os.environ, "SDL_VIDEODRIVER": "dummy",
                                 "SDL_AUDIODRIVER": "dummy"})
        chk("surf_cache %s 导入成功" % _mode,
            _r.returncode == 0 and "CHILD_OK" in _r.stdout,
            (_r.stderr or _r.stdout)[-600:])
    except subprocess.TimeoutExpired:
        chk("surf_cache %s 导入成功" % _mode, False, "timeout")

# ----------------------------------------------------------------------
# 3) boot_repair 损坏自愈（临时目录，不碰真实仓库）
# ----------------------------------------------------------------------
print("[3] boot_repair 自愈")
try:
    import boot_repair as br

    with tempfile.TemporaryDirectory() as _td:
        os.makedirs(os.path.join(_td, "zombie_pkg"))
        os.makedirs(os.path.join(_td, "_update_cache"))
        # 3.1 根实现被写成旧转发壳（无 class SurfCache）
        with open(os.path.join(_td, "surf_cache.py"), "w", encoding="utf-8") as f:
            f.write("from surf_cache import (SurfCache, cache)\n")
        # 3.2 包内垫片也是旧的自导入版本
        with open(os.path.join(_td, "zombie_pkg", "surf_cache.py"), "w",
                  encoding="utf-8") as f:
            f.write("from surf_cache import (\n    SurfCache,\n)\n")
        # 3.3 本地更新缓存里有一份完整根实现
        _zp = os.path.join(_td, "_update_cache", "update_package_v9.9.9.zip")
        with zipfile.ZipFile(_zp, "w") as zf:
            zf.writestr("zombie_survivor_v9.9.9/surf_cache.py",
                        "class SurfCache:\n    pass\n")
            zf.writestr("zombie_survivor_v9.9.9/zombie_pkg/surf_cache.py",
                        "from surf_cache import SurfCache\n")

        br._ROOT = _td
        br._ROOT_SC = os.path.join(_td, "surf_cache.py")
        br._PKG_SC = os.path.join(_td, "zombie_pkg", "surf_cache.py")
        actions = br.ensure_surf_cache()

        _root_txt = open(br._ROOT_SC, encoding="utf-8").read()
        _pkg_txt = open(br._PKG_SC, encoding="utf-8").read()
        chk("从更新缓存恢复根 surf_cache.py", "class SurfCache" in _root_txt, str(actions))
        chk("包内垫片替换为路径加载版", "_zs_surf_cache_root_impl" in _pkg_txt)

        # 修复后的包垫片能在临时目录里加载到恢复的根实现
        _spec = importlib.util.spec_from_file_location(
            "_tmp_pkg_sc", br._PKG_SC)
        _mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        chk("修复后垫片可导出 SurfCache", hasattr(_mod, "SurfCache"))
except Exception as _ex:
    chk("boot_repair 自愈", False, repr(_ex))

# ----------------------------------------------------------------------
# 4) 触摸坐标空间（P2 摇杆卡死根因）
# ----------------------------------------------------------------------
print("[4] 触摸判定坐标（物理像素，不重复乘 scale）")
try:
    from zombie_pkg.mix_local4 import LocalFourMixin

    def _make_slot(n=2, rot=None, sw=2400, sh=1080, scale=1.5):
        d = object.__new__(LocalFourMixin)
        d.scaled_width = sw
        d.scaled_height = sh
        d.scale = scale
        d.local_human_count = lambda: n
        d.config = types.SimpleNamespace(view_rot=dict(rot or {}))
        return d

    d = _make_slot(2)
    r2 = d.player_view_rect(2)
    chk("2P P2 视口为右半屏物理矩形", r2 == (1200, 0, 1200, 1080), str(r2))
    chk("P2 区域内按下可识别", d.touch_in_slot(2, (1300, 540)) is True)
    chk("P2 区域外（左半屏）不识别", d.touch_in_slot(2, (1199, 540)) is False)
    chk("P2 右边界外不识别", d.touch_in_slot(2, (2400, 540)) is False)
    chk("P1 左半屏可识别", d.touch_in_slot(1, (100, 100)) is True)

    d4 = _make_slot(4)
    chk("4P P3 为左下象限", d4.player_view_rect(3) == (0, 540, 1200, 540),
        str(d4.player_view_rect(3)))
    chk("4P P4 为右下象限", d4.player_view_rect(4) == (1200, 540, 1200, 540),
        str(d4.player_view_rect(4)))
    chk("4P P3 触摸命中", d4.touch_in_slot(3, (600, 800)) is True)
    chk("4P P4 触摸命中", d4.touch_in_slot(4, (1800, 800)) is True)
    chk("4P P3 不误判到 P4", d4.touch_in_slot(3, (1800, 800)) is False)

    # 旋转逆变换：中心不动、事件副本改写、原事件不变
    dr = _make_slot(2, rot={"2": 90})
    c = (1800.0, 540.0)
    chk("90° 旋转中心逆变换不变",
        all(abs(a - b) < 1e-6 for a, b in zip(dr.view_point_unrotate(2, c), c)))
    _ev = [{"type": "down", "id": 7, "pos": (1800, 540)}]
    _out = dr.transform_events_for(2, _ev)
    chk("旋转事件为副本且保留 id/type",
        _out is not _ev and _out[0]["id"] == 7 and _out[0]["type"] == "down")
    chk("原事件字典不被修改", _ev[0]["pos"] == (1800, 540))
    chk("0° 旋转事件坐标原样",
        _make_slot(2).transform_events_for(2, [{"pos": (10, 20)}])[0]["pos"] == (10, 20))
except Exception as _ex:
    chk("触摸坐标测试", False, repr(_ex))

# ----------------------------------------------------------------------
# 5) 四人升级选卡：区域 / 独立选择器 / 度量
# ----------------------------------------------------------------------
print("[5] 升级选卡按视口分配")
try:
    import pygame
    try:
        pygame.font.init()
    except Exception:
        pass
    from zombie_pkg.game_core import GameCore

    class _Dummy(GameCore, LocalFourMixin):
        pass

    def _make_game(n=4):
        g = object.__new__(_Dummy)
        g.scaled_width = 2400
        g.scaled_height = 1080
        g.scale = 1.5
        g.multiplayer_mode = "same_screen"
        g.local_human_count = lambda: n
        g.config = types.SimpleNamespace(view_rot={})
        g.skill_card_selector = object()
        g.skill_card_selector2 = object()
        g.font = object()
        g.font_large = object()
        return g

    g4 = _make_game(4)
    regions = {t: g4.upgrade_region_for(t) for t in ("P1", "P2", "P3", "P4")}
    chk("P3 选卡区域落在左下象限",
        regions["P3"].x < 1200 and regions["P3"].y >= 540 and regions["P3"].width > 100,
        str(regions["P3"]))
    chk("P4 选卡区域落在右下象限",
        regions["P4"].x >= 1200 and regions["P4"].y >= 540, str(regions["P4"]))
    # 四个区域互不重叠
    _rs = list(regions.values())
    _overlap = False
    for i in range(len(_rs)):
        for j in range(i + 1, len(_rs)):
            if _rs[i].colliderect(_rs[j]):
                _overlap = True
    chk("P1-P4 选卡区域互不重叠", not _overlap)

    chk("P1 选择器为旧实例", g4.selector_for("P1") is g4.skill_card_selector)
    chk("P2 选择器为 selector2", g4.selector_for("P2") is g4.skill_card_selector2)
    s3 = g4.selector_for("P3")
    s4 = g4.selector_for("P4")
    chk("P3/P4 各有独立选择器", s3 is not None and s4 is not None and s3 is not s4)
    chk("P3 选择器可复用", g4.selector_for("P3") is s3)

    geo4, b4, l4 = g4.slot_selector_metrics("P3")
    chk("小格几何缩放 < 1 且有字体", 0.45 <= geo4 < 1.0 and b4 is not None and l4 is not None,
        "geo=%s" % geo4)

    g2 = _make_game(2)
    geo2, b2, l2 = g2.slot_selector_metrics("P1")
    chk("满高双人视口保持旧字号/缩放",
        geo2 >= 0.999 and b2 is g2.font and l2 is g2.font_large,
        "geo=%s" % geo2)
except Exception as _ex:
    chk("升级选卡测试", False, repr(_ex))

# ----------------------------------------------------------------------
# 6) 漏打包静态检测：本地顶层 import 目标必须存在
# ----------------------------------------------------------------------
print("[6] 漏打包 import 图检测")
try:
    _skip_dirs = {".git", "__pycache__", "releases", "build", "dist", "assets",
                  "tests", "packaging", "docs", "node_modules", "_update_cache",
                  ".pytest_cache", "deliver_v2224", "deliver_v2225"}
    _py_files = []
    for _dp, _dn, _fn in os.walk(_root):
        _dn[:] = [d for d in _dn if d not in _skip_dirs and not d.startswith("deliver_")]
        for _f in _fn:
            if _f.endswith(".py"):
                _py_files.append(os.path.join(_dp, _f))

    # 本地顶层模块名（根目录 .py 与含 __init__.py 的包目录）
    _local_names = set()
    for _f in os.listdir(_root):
        _p = os.path.join(_root, _f)
        if _f.endswith(".py") and os.path.isfile(_p):
            _local_names.add(_f[:-3])
        elif os.path.isdir(_p) and os.path.exists(os.path.join(_p, "__init__.py")):
            _local_names.add(_f)

    _missing = []

    def _module_exists(base, dotted):
        rel = dotted.replace(".", os.sep)
        return (os.path.exists(os.path.join(base, rel + ".py")) or
                os.path.exists(os.path.join(base, rel, "__init__.py")))

    def _scan_imports():
        problems = []
        for _pf in _py_files:
            try:
                _tree = ast.parse(open(_pf, encoding="utf-8", errors="replace").read())
            except SyntaxError as _se:
                problems.append("%s 语法错误: %s" % (os.path.relpath(_pf, _root), _se))
                continue
            for _node in ast.walk(_tree):
                if isinstance(_node, ast.Import):
                    for _al in _node.names:
                        _top = _al.name.split(".")[0]
                        if _top in _local_names and not _module_exists(_root, _al.name):
                            problems.append("%s: import %s" %
                                            (os.path.relpath(_pf, _root), _al.name))
                elif isinstance(_node, ast.ImportFrom) and _node.module and not _node.level:
                    _top = _node.module.split(".")[0]
                    if _top in _local_names and not _module_exists(_root, _node.module):
                        # from a.b import c：仅当第一级 a 都不存在才是漏打包；
                        # a 存在但 a.b 不是模块时，可能是 from a import 某属性，不误报。
                        if not _module_exists(_root, _top):
                            problems.append("%s: from %s import ..." %
                                            (os.path.relpath(_pf, _root), _node.module))
        return problems

    _missing = _scan_imports()
    chk("所有本地顶层 import 目标存在（无漏打包）", not _missing,
        "; ".join(_missing[:8]))

    # 关键文件内容断言
    _root_sc = open(os.path.join(_root, "surf_cache.py"), encoding="utf-8").read()
    _pkg_sc_path = os.path.join(_root, "zombie_pkg", "surf_cache.py")
    _pkg_sc = open(_pkg_sc_path, encoding="utf-8").read()

    def _has_top_import_surf_cache(src):
        try:
            _t = ast.parse(src)
        except SyntaxError:
            return True
        for _n in ast.walk(_t):
            if isinstance(_n, ast.ImportFrom) and _n.module == "surf_cache" \
                    and not _n.level:
                return True
        return False

    chk("根 surf_cache.py 是真实实现（含 SurfCache 类）", "class SurfCache" in _root_sc)
    chk("zombie_pkg/surf_cache.py 不再自导入",
        not _has_top_import_surf_cache(_pkg_sc)
        and "_zs_surf_cache_root_impl" in _pkg_sc)
    chk("boot_repair.py 存在", os.path.exists(os.path.join(_root, "boot_repair.py")))
except Exception as _ex:
    chk("漏打包检测", False, repr(_ex))

# ----------------------------------------------------------------------
# 7) 发布包内容（仅当存在与当前版本匹配的 update zip 时校验）
# ----------------------------------------------------------------------
print("[7] 发布包 surf_cache 内容")
try:
    _ver = open(os.path.join(_root, "version.txt"), encoding="utf-8").read().strip()
    _zips = [f for f in os.listdir(os.path.join(_root, "releases"))
             if f.endswith("_update.zip") and ("v%s" % _ver) in f] \
        if os.path.isdir(os.path.join(_root, "releases")) else []
    if not _zips:
        print("  [SKIP] 未找到 v%s update.zip（打包后再验）" % _ver)
    else:
        _zp = os.path.join(_root, "releases", sorted(_zips)[-1])
        with zipfile.ZipFile(_zp) as zf:
            _names = zf.namelist()

            def _read_member(suffix):
                for n in _names:
                    if n.replace("\\", "/").endswith(suffix):
                        return zf.read(n).decode("utf-8", "replace")
                return ""

            _r = _read_member("surf_cache.py")
            _p = _read_member("zombie_pkg/surf_cache.py")

            def _zip_self_import(src):
                try:
                    _t = ast.parse(src)
                except SyntaxError:
                    return True
                return any(isinstance(_n, ast.ImportFrom) and _n.module == "surf_cache"
                           and not _n.level for _n in ast.walk(_t))

            chk("发布包根 surf_cache.py 为实现", "class SurfCache" in _r)
            chk("发布包包内垫片为路径加载版",
                "_zs_surf_cache_root_impl" in _p and not _zip_self_import(_p))
except Exception as _ex:
    chk("发布包内容校验", False, repr(_ex))

print("\n================ 结果 ================")
print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项：")
    for _n in FAILS:
        print("  - %s" % _n)
print("=====================================")
sys.exit(1 if FAIL else 0)

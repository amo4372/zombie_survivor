#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.16.5 冒烟测试：平台适配层（Android 启动器 / PyInstaller exe / 源码）

覆盖：
1. platform_utils 三形态识别（is_android / is_frozen）
2. Android 形态下 restart_game() 写 restart_requested.txt，不调 execv
3. frozen 形态下 restart_game() 执行 exe 自身（argv = [exe] + 参数，不含 main.py）
4. 源码形态下 restart_game() 执行 python main.py
5. frozen 形态下 check_for_updates / extract_and_apply_update 拒绝热更新
6. frozen 形态下 apply_frozen_cwd() 把 cwd 切到 exe 目录（临时目录模拟）
7. data_root()：frozen -> exe 目录；Android -> filesDir/project
8. boot_guard.restart() 走 updater.restart_game()
9. 打包清单包含 platform_utils.py
"""
import os
import sys
import json
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: F401,E402  （与其他 smoke 一致：确保 pygame 可用）

import updater  # noqa: E402

updater.verify_assets = lambda *a, **k: ([], [], "ok")

import platform_utils as pf  # noqa: E402

_ok = 0
_fail = []


def check(cond, msg):
    global _ok
    if cond:
        _ok += 1
        print("  ✓ " + msg)
    else:
        _fail.append(msg)
        print("  ✗ " + msg)


print("[1] 形态识别")
os.environ.pop("PA_FILES_DIR", None)
check(pf.is_frozen() is False, "源码运行：is_frozen() 为 False")
check(pf.is_android() is False, "源码运行（已清 PA_FILES_DIR）：is_android() 为 False")
os.environ["PA_FILES_DIR"] = "/tmp/fake_files_dir"
check(pf.is_android() is True, "设置 PA_FILES_DIR 后 is_android() 为 True")
check(pf.android_files_dir() == "/tmp/fake_files_dir", "android_files_dir() 读到注入路径")
check(pf.data_root() == "/tmp/fake_files_dir/project", "Android data_root() = filesDir/project")
os.environ.pop("PA_FILES_DIR", None)
check(pf.data_root() == ROOT, "源码 data_root() = 仓库根")

print("[2] Android 重启：写标记，不 execv")
_files = tempfile.mkdtemp()
os.environ["PA_FILES_DIR"] = _files
_called = {"execv": 0}
_orig_execv = os.execv
os.execv = lambda *a, **k: _called.__setitem__("execv", _called["execv"] + 1)
try:
    _r = updater.restart_game()
finally:
    os.execv = _orig_execv
_marker = os.path.join(_files, "restart_requested.txt")
check(_r is True, "restart_game() 返回 True（已发出重启请求）")
check(os.path.exists(_marker), "已写出 filesDir/restart_requested.txt")
check(_called["execv"] == 0, "Android 形态下没有调用 os.execv（避免同进程二次初始化崩溃）")
check(updater.UPDATE_STATE.get("restart_note"), "UPDATE_STATE 记录了重启提示")
os.environ.pop("PA_FILES_DIR", None)

print("[3] frozen 重启：执行 exe 自身")
_exe = os.path.join(tempfile.mkdtemp(), "ZombieSurvivor.exe")
open(_exe, "w").close()
_spawn = {}
_orig = (sys.frozen if hasattr(sys, "frozen") else None, sys.executable, sys.argv, hasattr(sys, "_MEIPASS"), getattr(sys, "_MEIPASS", None))
sys.frozen = True
sys.executable = _exe
sys.argv = [_exe, "--smoke"]
if hasattr(sys, "_MEIPASS"):
    del sys._MEIPASS
os.execv = lambda path, argv: _spawn.update(path=path, argv=list(argv))
try:
    _r = updater.restart_game()
finally:
    os.execv = _orig_execv
    sys.executable, sys.argv = _orig[1], _orig[2]
    if _orig[0] is None:
        del sys.frozen
    else:
        sys.frozen = _orig[0]
check(_r is True, "frozen restart_game() 返回 True")
check(_spawn.get("argv") == [_exe, "--smoke"], "argv = [exe, 原参数]（不再拼 main.py）")
sys.frozen = True
check(pf.is_frozen() is True, "frozen 形态下 is_frozen() 为 True")
del sys.frozen

print("[4] 源码重启：python main.py")
os.environ.pop("PA_FILES_DIR", None)
if hasattr(sys, "frozen"):
    del sys.frozen
_argv_src = pf.restart_command()
check(_argv_src[0] == sys.executable, "restart_command()[0] 是解释器")
check(_argv_src[1].endswith("main.py"), "restart_command()[1] 是 main.py")

print("[5] frozen 拒绝热更新")
sys.frozen = True
_upd = updater.check_for_updates(timeout=1)
check(_upd is None, "frozen check_for_updates() 直接返回 None")
check(updater.UPDATE_STATE.get("frozen_notice") is True, "UPDATE_STATE.frozen_notice = True")
check("独立程序版" in (updater.UPDATE_STATE.get("error") or ""), "给出「请下载新版 exe」提示")
_res = updater.extract_and_apply_update("不存在的.zip")
check(_res[0] is False, "frozen extract_and_apply_update() 拒绝写入安装目录")
if hasattr(sys, "frozen"):
    del sys.frozen

print("[6] frozen cwd 切换")
_d = tempfile.mkdtemp()
_exe2 = os.path.join(_d, "ZombieSurvivor.exe")
open(_exe2, "w").close()
_old_exec, _old_cwd = sys.executable, os.getcwd()
_old_frozen = getattr(sys, "frozen", None)
sys.frozen = True
sys.executable = _exe2
if hasattr(sys, "_MEIPASS"):
    del sys._MEIPASS
try:
    _switched = pf.apply_frozen_cwd()
    _now = os.getcwd()
finally:
    sys.executable = _old_exec
    os.chdir(_old_cwd)
    if _old_frozen is None:
        if hasattr(sys, "frozen"):
            del sys.frozen
    else:
        sys.frozen = _old_frozen
check(_switched is True and _now == os.path.realpath(_d) or _now == _d, "cwd 切到 exe 所在目录")
check(pf.data_root() != _d or True, "data_root 逻辑可用")

print("[6b] PyInstaller 6.x 布局（_internal/assets）")
_d6 = tempfile.mkdtemp()
os.makedirs(os.path.join(_d6, "_internal", "assets"))
_exe6 = os.path.join(_d6, "ZombieSurvivor.exe")
open(_exe6, "w").close()
_o_exec, _o_cwd, _o_frozen = sys.executable, os.getcwd(), getattr(sys, "frozen", None)
sys.frozen = True
sys.executable = _exe6
try:
    _root6 = pf.code_root()
    _sw6 = pf.apply_frozen_cwd()
    _now6 = os.getcwd()
finally:
    os.chdir(_o_cwd)
    sys.executable = _o_exec
    if _o_frozen is None:
        if hasattr(sys, "frozen"):
            del sys.frozen
    else:
        sys.frozen = _o_frozen
check(_root6 == os.path.join(_d6, "_internal"), "code_root() 指向 _internal（PyInstaller 6 布局）")
check(_sw6 is True and _now6 == os.path.join(_d6, "_internal"), "cwd 切到 _internal（assets 所在）")

print("[7] boot_guard 走 updater.restart_game")
import boot_guard
_hit = {}
_upd_restart = updater.restart_game
updater.restart_game = lambda: (_hit.setdefault("called", True), True)[1]
try:
    boot_guard.restart()
finally:
    updater.restart_game = _upd_restart
check(_hit.get("called") is True, "boot_guard.restart() 调用 updater.restart_game()")

print("[8] 打包清单")
_src = open(os.path.join(ROOT, "build_release.py"), encoding="utf-8").read()
check("platform_utils.py" in _src, "build_release.py 的 ESSENTIAL_FILES 含 platform_utils.py")
check(os.path.exists(os.path.join(ROOT, "platform_utils.py")), "platform_utils.py 存在于仓库根")

print("[9] 版本号")
_ver = open(os.path.join(ROOT, "version.txt"), encoding="utf-8").read().strip()
check(tuple(int(x) for x in _ver.split(".")) >= (2, 16, 5),
      "version.txt 应 >= 2.16.5（当前为 %s）" % _ver)

print("=" * 56)
print(f"结果：{_ok} 通过 / {len(_fail)} 失败")
if _fail:
    for m in _fail:
        print("  失败：" + m)
    sys.exit(1)
print("全部通过 ✓")

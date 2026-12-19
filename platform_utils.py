# -*- coding: utf-8 -*-
"""平台适配层（v2.16.5）

把「我是谁、资源在哪、存档该写哪、怎么重启」集中到一处，避免各模块
各自 `os.path.dirname(__file__)` 或 `sys.executable` 猜平台。

支持三种运行形态：

1. 源码运行（Windows / Linux / macOS / Termux / Pydroid3）
   代码根 = 仓库根，存档 = 仓库根/data/
2. Android 启动器（本项目自研 PythonAndroid 壳）
   代码根 = App 私有目录 project/，存档 = project/data/
   热更新重启：写 filesDir/restart_requested.txt，由 Java 看门狗冷启动进程
   （同进程二次 Py_Initialize 会 SIGABRT，所以必须换进程）
3. PyInstaller 打包（Windows exe）
   frozen 模式下代码与资源都在 exe 旁边（spec 用 contents_directory='.'），
   启动时把工作目录切到 exe 目录，保证 "assets/..." 相对路径可用；
   自更新在 frozen 形态下不可用（代码已进 exe），只提示去下载新版。
"""

import os
import sys


def is_frozen():
    """是否是 PyInstaller（或同类）打包后的可执行文件。"""
    return bool(getattr(sys, "frozen", False))


def is_android():
    """是否是 Android 环境（启动器会注入 PA_FILES_DIR，兜底再用系统变量判断）。"""
    if os.environ.get("PA_FILES_DIR"):
        return True
    try:
        if sys.platform.startswith("android"):
            return True
        return "ANDROID_DATA" in os.environ or "ANDROID_ROOT" in os.environ
    except Exception:
        return False


def android_files_dir():
    """Android 应用私有目录（App 的 filesDir），非 Android 返回 None。"""
    d = os.environ.get("PA_FILES_DIR")
    return d if d else None


def code_root():
    """代码/资源根目录（"assets/..." 相对它）。"""
    if is_frozen():
        # onefile：资源被解到临时目录
        if hasattr(sys, "_MEIPASS"):
            return sys._MEIPASS
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        # PyInstaller 6.x onedir：数据文件被放进 _internal/（5.x 则在 exe 旁边）
        internal = os.path.join(exe_dir, "_internal")
        if os.path.isdir(os.path.join(internal, "assets")):
            return internal
        return exe_dir
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except NameError:
        return os.path.abspath(".")


def data_root():
    """用户数据根目录（存档 / 记录 / 数值库所在处）。"""
    if is_frozen():
        # 存档要跟着 exe 走，不能放 _MEIPASS 临时目录（退出即删）
        return os.path.dirname(os.path.abspath(sys.executable))
    if is_android():
        files_dir = android_files_dir()
        if files_dir:
            return os.path.join(files_dir, "project")
    return code_root()


def apply_frozen_cwd():
    """frozen 形态下把工作目录切到资源根（PyInstaller 6 是 _internal/，5 是 exe 旁）。

    游戏里大量资源路径是相对 "assets/..." 写的，双击 exe 时 cwd 可能是别处。
    存档不受影响：data_root() 在 frozen 下始终是 exe 所在目录。
    返回 True 表示做了切换。
    """
    if not is_frozen():
        return False
    try:
        target = code_root()
        if target and os.path.isdir(target) and os.getcwd() != target:
            os.chdir(target)
            return True
    except Exception:
        pass
    return False


def restart_command():
    """构造「重启自己」的 argv（不含可执行文件路径时返回 None）。

    - frozen：直接重新执行 exe 本身
    - 源码：python + main.py（保持 main.py 是入口）
    - Android：无法 execv（没有独立解释器进程），返回 None 由调用方走重启标记
    """
    if is_android():
        return None
    if is_frozen():
        return [sys.executable] + list(sys.argv[1:])
    main_script = os.path.join(code_root(), "main.py")
    if not os.path.exists(main_script):
        main_script = sys.argv[0]
    return [sys.executable, main_script] + list(sys.argv[1:])

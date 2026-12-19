# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec —— 丧尸幸存者 Windows 独立程序（onedir）

用法（在仓库根执行）：
    pip install pygame pyinstaller
    pyinstaller packaging/pyinstaller/zombie_survivor.spec --noconfirm

产出：
    dist/ZombieSurvivor/ZombieSurvivor.exe    双击即玩
    dist/ZombieSurvivor/_internal/...         依赖 + assets（PyInstaller 6 布局）

关键点：
  1. onedir（不是 onefile）：资源/音效/字体留在磁盘上，启动快、可热修资源；
     onefile 每次启动都要解压 ~50MB 到临时目录，游戏这种体量体验很差。
  2. 资源作为 datas 打入（assets / mods / rl/maps），运行时由
     platform_utils.apply_frozen_cwd() 把 cwd 切到 _internal（PyInstaller 6）
     或 exe 旁边（PyInstaller 5），保证 "assets/..." 相对路径可用。
  3. 存档写在 exe 同级 data/（platform_utils.data_root()），重装 exe 不丢档。
  4. 独立程序版不支持游戏内热更新（代码在 exe 里），updater 会提示去下载新版。
  5. 不打包 onnxruntime / numpy（可选依赖，缺失时游戏自动回退），控制体积。
"""
import os

from PyInstaller.utils.hooks import collect_submodules

# SPECPATH = packaging/pyinstaller，仓库根在它的上两级
ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))

# ---------------- 数据文件 ----------------
datas = [
    (os.path.join(ROOT, "assets"), "assets"),
    (os.path.join(ROOT, "mods"), "mods"),
    (os.path.join(ROOT, "rl", "maps"), os.path.join("rl", "maps")),
]
# 说明文档（玩家可见的说明一并带上）
for _doc in ("README.md", "LICENSE", "README-PYDROID3.md"):
    _p = os.path.join(ROOT, _doc)
    if os.path.isfile(_p):
        datas.append((_p, "."))

# ---------------- 隐藏导入 ----------------
# 游戏里存在 __import__ / importlib 动态加载的分支，静态分析抓不全，
# 这里把自家包整体收进来（纯 .py，体积增量很小）。
PACKAGES = (
    "zombie_pkg", "renderer_pkg", "ui_pkg", "entities_pkg",
    "ai_pkg", "combat_pkg", "scenes", "net", "gamedata",
)
hiddenimports = []
for _pkg in PACKAGES:
    try:
        hiddenimports += collect_submodules(_pkg)
    except Exception as _e:      # 缺包不影响出包，只是少几个子模块
        print("collect_submodules(%s) 失败: %s" % (_pkg, _e))
hiddenimports += [
    "pygame", "sqlite3", "_sqlite3", "zlib", "bz2", "lzma",
    "encodings.gbk", "encodings.gb2312", "encodings.gb18030",
]

# ---------------- 排除（控制体积 / 避免误抓） ----------------
excludes = [
    # 可选重依赖：不装也能跑（numpy 缺失 → vehicles 回退叠加；onnxruntime → RL 关闭）
    "onnxruntime", "numpy", "torch", "tensorflow",
    "tkinter", "matplotlib", "scipy", "pandas", "IPython",
    "PyQt5", "PyQt6", "PySide2", "PySide6",
    "pytest", "unittest", "doctest", "pydoc", "setuptools", "pip",
    "notebook", "jupyter", "PIL",
    # 仓库里不进包的目录（数据已单独作为 datas 处理）
    "tests", "tools", "rl", "releases", "replays", "mods_data",
]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ZombieSurvivor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                 # UPX 压过的 exe 容易被杀软误报，不开
    console=False,             # 无控制台窗口；日志写 data/ 与 game_log.txt
    icon=os.path.join(SPECPATH, "zombie_survivor.ico"),
    version=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ZombieSurvivor",
)

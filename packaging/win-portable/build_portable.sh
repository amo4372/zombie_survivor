#!/usr/bin/env bash
# 在 Linux / macOS 上产出一个「Windows 绿色版」（解压即玩，不是单文件 exe）
#
# 为什么不用 PyInstaller：PyInstaller 只能在目标系统上运行，Linux 上跑不了
# 出 Windows 的 exe。这里换一条路——把官方 Windows 版 CPython 和官方
# pygame 轮子装进一个文件夹，再用 zig cc 交叉编译一个 GUI 启动器。
#
# 依赖：bash、curl、unzip、zip、python3 + pip（zig 用 pip 装）
# 用法：bash packaging/win-portable/build_portable.sh [输出目录]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:-$ROOT/releases/portable}"
WORK="$(mktemp -d)"
PKG="$WORK/ZombieSurvivor-windows-x64"
PY_VER="3.12.10"       # 与 pygame 轮子的 cp312 对齐
PYGAME_VER="2.6.1"

echo "== 1/6 准备工具链（zig）=="
python3 -m pip install --quiet ziglang
ZIG="python3 -m ziglang"

echo "== 2/6 下载官方 Windows 版 CPython（NuGet 发行版，比 python.org 快很多）=="
curl -sL -o "$WORK/py.zip" "https://www.nuget.org/api/v2/package/python/${PY_VER}"
unzip -q -o "$WORK/py.zip" -d "$WORK/py"

echo "== 3/6 下载 pygame 的 Windows 轮子 =="
python3 -m pip download pygame=="${PYGAME_VER}" --platform win_amd64 \
  --python-version 312 --implementation cp --abi cp312 --only-binary=:all: \
  --no-deps -d "$WORK/wheels" -q
unzip -q -o "$WORK/wheels"/pygame-*.whl -d "$WORK/pygame_whl"

echo "== 4/6 铺游戏本体 =="
mkdir -p "$PKG"
(cd "$ROOT" && tar \
  --exclude=.git --exclude=releases --exclude=fluidsynth_portable \
  --exclude=__pycache__ --exclude='*.pyc' --exclude=data --exclude=tests \
  --exclude=replays --exclude=_update_cache --exclude='game_log*' \
  -cf - .) | tar -xf - -C "$PKG"

echo "== 5/6 装随身 Python + pygame =="
cp -r "$WORK/py/tools" "$PKG/python"
rm -rf "$PKG/python/include" "$PKG/python/libs" \
       "$PKG/python/Lib/test" "$PKG/python/Lib/idlelib" \
       "$PKG/python/Lib/tkinter" "$PKG/python/Lib/lib2to3" \
       "$PKG/python/Lib/ensurepip" "$PKG/python/Lib/site-packages"
mkdir -p "$PKG/python/Lib/site-packages"
cp -r "$WORK/pygame_whl/pygame" "$PKG/python/Lib/site-packages/"

echo "== 6/6 交叉编译启动器并打包 =="
$ZIG cc -target x86_64-windows-gnu -O2 -s -Wl,/subsystem:windows \
  "$ROOT/packaging/win-portable/launcher.c" -o "$PKG/ZombieSurvivor.exe"
file "$PKG/ZombieSurvivor.exe"

cp "$ROOT/packaging/win-portable/README-运行说明.txt" "$PKG/"

mkdir -p "$OUT"
( cd "$WORK" && zip -q -r -9 "$OUT/ZombieSurvivor-windows-x64.zip" ZombieSurvivor-windows-x64 )
echo "完成：$OUT/ZombieSurvivor-windows-x64.zip"
echo "（$WORK 为临时目录，可自行删除）"

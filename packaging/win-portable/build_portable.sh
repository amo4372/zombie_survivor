#!/usr/bin/env bash
# 在 Linux / macOS 上产出一个「Windows 绿色版」（解压即玩，不是单文件 exe）
#
# 为什么不用 PyInstaller：PyInstaller 只能在目标系统上运行，Linux 上跑不了
# 出 Windows 的 exe。这里换一条路——把官方 Windows 版 CPython 和官方
# pygame 轮子装进一个文件夹，再用 zig cc 交叉编译一个 GUI 启动器。
#
# 依赖：bash、curl、unzip、zip、python3 + pip（zig 用 pip 装）
# 用法：bash packaging/win-portable/build_portable.sh [输出目录] [版本号]
#   版本号省略时读仓库根 version.txt，用来写启动器 exe 的版本信息。
#
# 内部资料（设计文档 / 更新日志 / 开发脚本）统一由 clean_payload.py 剔除：
# 玩家拿到的包里只留运行期必需文件 + 运行说明 + 独立地图编辑器。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:-$ROOT/releases/portable}"
VER="${2:-$(cat "$ROOT/version.txt" 2>/dev/null || echo 0.0.0)}"
VC="$(echo "$VER" | awk -F. '{printf "%d,%d,%d,0", $1, $2, $3}')"
# 绿色版目录固定放在输出目录下的 work/，安装程序那一步直接拿这个目录做输入
WORK="$OUT/work"
rm -rf "$WORK"
mkdir -p "$WORK"
PKG="$WORK/ZombieSurvivor-windows-x64"
# v2.22.7：锁定 Python 3.8.10 —— 最后一个官方支持 Windows 7 的 CPython 版本。
# 注意：游戏代码必须保持 3.8 兼容（禁用 3.9+ 语法/标准库，见 docs/PY38_COMPAT.md）。
PY_VER="3.8.10"       # Win7 兼容；NuGet python 包内含 win_amd64
PYGAME_VER="2.5.2"    # 最后提供 cp38 win_amd64 官方轮子的 pygame（2.6.x 已放弃 3.8）

echo "== 1/7 准备工具链（zig）=="
python3 -m pip install --quiet ziglang
ZIG="python3 -m ziglang"

echo "== 2/7 下载官方 Windows 版 CPython（NuGet 发行版，比 python.org 快很多）=="
curl -sL -o "$WORK/py.zip" "https://www.nuget.org/api/v2/package/python/${PY_VER}"
unzip -q -o "$WORK/py.zip" -d "$WORK/py"

echo "== 3/7 下载 pygame 的 Windows 轮子（cp38 / win_amd64）=="
python3 -m pip download pygame=="${PYGAME_VER}" --platform win_amd64 \
  --python-version 38 --implementation cp --abi cp38 --only-binary=:all: \
  --no-deps -d "$WORK/wheels" -q
unzip -q -o "$WORK/wheels"/pygame-*.whl -d "$WORK/pygame_whl"

echo "== 4/7 铺游戏本体 =="
mkdir -p "$PKG"
(cd "$ROOT" && tar \
  --exclude=.git --exclude=releases --exclude=fluidsynth_portable \
  --exclude=__pycache__ --exclude='*.pyc' --exclude=data --exclude=tests \
  --exclude=replays --exclude=_update_cache --exclude='game_log*' \
  --exclude=.tools --exclude=dist_encrypted --exclude=rl/reports \
  --exclude=rl/logs --exclude=game_data.db --exclude=skill_tree_unlock.json \
  -cf - .) | tar -xf - -C "$PKG"

echo "== 5/7 剔除内部资料（设计文档 / 更新日志 / 开发脚本）=="
python3 "$ROOT/packaging/win-portable/clean_payload.py" prune "$PKG" | tail -1

echo "== 6/7 装随身 Python + pygame =="
cp -r "$WORK/py/tools" "$PKG/python"
rm -rf "$PKG/python/include" "$PKG/python/libs" \
       "$PKG/python/Lib/test" "$PKG/python/Lib/idlelib" \
       "$PKG/python/Lib/tkinter" "$PKG/python/Lib/lib2to3" \
       "$PKG/python/Lib/ensurepip" "$PKG/python/Lib/site-packages"
mkdir -p "$PKG/python/Lib/site-packages"
cp -r "$WORK/pygame_whl/pygame" "$PKG/python/Lib/site-packages/"

echo "== 7/7 交叉编译启动器（内嵌图标 + 版本 $VER）并打包 =="
# 版本号直接替换到 rc 里（zig rc 的 /d 参数解析对引号很挑，替换更稳）
sed -e "s/__APP_VER__/$VER/" -e "s/__APP_VER_COMMA__/$VC/" \
  "$ROOT/packaging/win-portable/launcher.rc" > "$WORK/launcher.rc"
cp "$ROOT/packaging/win-portable/zombie_survivor.ico" "$WORK/"
( cd "$WORK" && $ZIG rc -fo "$WORK/launcher.res" "$WORK/launcher.rc" )
$ZIG cc -target x86_64-windows-gnu -O2 -s -Wl,/subsystem:windows \
  "$ROOT/packaging/win-portable/launcher.c" "$WORK/launcher.res" \
  -o "$PKG/ZombieSurvivor.exe"
file "$PKG/ZombieSurvivor.exe"

cp "$ROOT/packaging/win-portable/README-运行说明.txt" "$PKG/"

mkdir -p "$OUT"
rm -f "$OUT/ZombieSurvivor-windows-x64.zip"   # zip -r 会往旧包里追加，必须先删
( cd "$WORK" && zip -q -r -9 "$OUT/ZombieSurvivor-windows-x64.zip" ZombieSurvivor-windows-x64 )
# 出包即自检：包内不允许残留内部资料
LEFT="$(python3 "$ROOT/packaging/win-portable/clean_payload.py" list \
        "$OUT/ZombieSurvivor-windows-x64.zip" | awk '!/^#/' | wc -l)"
if [ "$LEFT" != "0" ]; then
  echo "!! 绿色版里还残留 $LEFT 项内部文件" >&2
  python3 "$ROOT/packaging/win-portable/clean_payload.py" list \
      "$OUT/ZombieSurvivor-windows-x64.zip" | head -20 >&2
  exit 1
fi
echo "完成：$OUT/ZombieSurvivor-windows-x64.zip"
echo "PAYLOAD=$PKG"

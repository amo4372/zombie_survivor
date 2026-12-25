#!/usr/bin/env bash
# 一键发布：更新包 + 源代码 + Windows 绿色版 + Windows 单文件安装程序 + 安卓 APK。
#
# 用法（仓库根目录）：
#   bash packaging/release_all.sh 2.19.5
# 可选环境变量：
#   LAUNCHER=../zombie_launcher     启动器工程目录（默认同级）
#   SKIP_PUBLISH=1                  只出包不发布
#   SKIP_APK=1 / SKIP_WIN=1 / SKIP_SETUP=1   跳过某个平台（调试用）
#
# 注意：Windows 包会经 win-portable/clean_payload.py 剔除设计文档 / 更新日志 /
#       开发脚本，玩家不应看到内部资料。
set -euo pipefail

V="${1:?用法: bash packaging/release_all.sh <version，例如 2.19.5>}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LAUNCHER="${LAUNCHER:-$ROOT/../zombie_launcher}"
OUT="$ROOT/releases"
mkdir -p "$OUT"

echo "== 1/5 更新包（build_release.py） =="
echo "$V" > version.txt
python3 build_release.py --version "$V"
# build_release 会改动清单/日志文件，回滚掉避免脏工作区
git checkout -- assets/manifest.json assets/music/*.mid game_log.txt.old codex_unlocks.json 2>/dev/null || true
UPDATE="$OUT/zombie_survivor_v${V}_update.zip"

echo "== 2/5 源代码包 =="
SOURCE="$OUT/zombie_survivor_v${V}_source.zip"
git archive --format=zip --prefix="zombie_survivor_v${V}/" -o "$SOURCE" HEAD
echo "   $SOURCE"

WIN_ZIP=""
WIN_DIR="/tmp/winbuild${V}"
if [ "${SKIP_WIN:-0}" != "1" ]; then
  echo "== 3/5 Windows 绿色版 =="
  bash packaging/win-portable/build_portable.sh "$WIN_DIR" "$V"
  WIN_ZIP="$WIN_DIR/ZombieSurvivor-windows-x64.zip"
  echo "   $WIN_ZIP"
fi

SETUP=""
if [ "${SKIP_SETUP:-0}" != "1" ] && [ -d "$WIN_DIR/work/ZombieSurvivor-windows-x64" ]; then
  echo "== 4/5 Windows 单文件安装程序（NSIS） =="
  SETUP="$OUT/ZombieSurvivor-Setup-v${V}.exe"
  bash packaging/win-portable/build_installer.sh \
       "$WIN_DIR/work/ZombieSurvivor-windows-x64" "$SETUP" "$V"
else
  echo "== 4/5 跳过安装程序（SKIP_SETUP=1 或没有绿色版目录） =="
fi

APK=""
if [ "${SKIP_APK:-0}" != "1" ] && [ -d "$LAUNCHER" ]; then
  echo "== 5/5 安卓 APK =="
  VC="$(echo "$V" | tr -d '.')"
  sed -i "s/versionCode [0-9]\+/versionCode ${VC}/; s/versionName \"[0-9.]*\"/versionName \"${V}\"/" \
      "$LAUNCHER/app/build.gradle"
  rm -rf "$LAUNCHER/app/src/main/assets/project"
  mkdir -p "$LAUNCHER/app/src/main/assets/project"
  rm -rf "/tmp/v${V}_x" && mkdir -p "/tmp/v${V}_x"
  unzip -q "$UPDATE" -d "/tmp/v${V}_x"
  cp -a "/tmp/v${V}_x/zombie_survivor_v${V}/." "$LAUNCHER/app/src/main/assets/project/"
  ( cd "$LAUNCHER" && \
    export JAVA_HOME="${JAVA_HOME:-/home/user/Doubao/chats/38443834799694082/.tmp-tool-results/jdk-17.0.20.1+1}" && \
    export ANDROID_HOME="${ANDROID_HOME:-/home/user/Doubao/chats/38443834799694082/.tmp-tool-results/sdk}" && \
    export ANDROID_SDK_ROOT="$ANDROID_HOME" && \
    "${GRADLE_BIN:-/home/user/Doubao/chats/38443834799694082/.tmp-tool-results/gradle-8.9/bin/gradle}" \
        --no-daemon -q assembleDebug )
  APK="$OUT/zombie_survivor_android_v${V}.apk"
  cp "$LAUNCHER/app/build/outputs/apk/debug/app-debug.apk" "$APK"
  echo "   $APK"
fi

if [ "${SKIP_PUBLISH:-0}" = "1" ]; then
  echo "跳过发布（SKIP_PUBLISH=1）。产物在 $OUT"
  exit 0
fi

echo "== 发布到 GitHub Release（更新包 + 源码 + 绿色版 + 安装程序 + APK） =="
FILES=("$UPDATE" "$SOURCE")
[ -n "$WIN_ZIP" ] && FILES+=("$WIN_ZIP")
[ -n "$SETUP" ] && FILES+=("$SETUP")
[ -n "$APK" ] && FILES+=("$APK")
python3 packaging/upload_release.py --version "$V" \
    --changelog "changelog_v${V}.md" \
    --files "${FILES[@]}"

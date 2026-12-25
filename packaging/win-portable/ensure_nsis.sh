#!/usr/bin/env bash
# 确保本机有可用的 makensis（NSIS 3）。
#
# 有系统装的就直接用；没有就从 Ubuntu 官方镜像里下 .deb 解开到
#   <仓库>/.tools/nsis
# 不走 apt（构建机没有 root），也不写系统目录。
#
# 用法：来源化后使用 export 出来的 MAKENSIS / NSISDIR
#   . packaging/win-portable/ensure_nsis.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TOOLS="${NSIS_HOME:-$ROOT/.tools/nsis}"

if command -v makensis >/dev/null 2>&1; then
  export MAKENSIS="$(command -v makensis)"
  # 系统装的通常已经知道自己的数据目录，不透传 NSISDIR 也行
  unset NSISDIR || true
  echo "使用系统 NSIS：$MAKENSIS ($("$MAKENSIS" -VERSION))" >&2
  return 0 2>/dev/null || exit 0
fi

if [ ! -x "$TOOLS/usr/bin/makensis" ]; then
  echo "本地没有 NSIS，开始下载（只解包到 $TOOLS，不动系统）..." >&2
  mkdir -p "$TOOLS"
  tmp="$(mktemp -d)"
  ok=0
  for base in \
      "https://mirrors.aliyun.com/ubuntu" \
      "https://mirrors.ustc.edu.cn/ubuntu" \
      "http://archive.ubuntu.com/ubuntu"; do
    if curl -fsSL --max-time 180 -o "$tmp/nsis.deb" \
         "$base/pool/universe/n/nsis/nsis_3.08-2_amd64.deb" && \
       curl -fsSL --max-time 180 -o "$tmp/nsis-common.deb" \
         "$base/pool/universe/n/nsis/nsis-common_3.08-2_all.deb"; then
      ok=1
      break
    fi
  done
  if [ "$ok" != "1" ]; then
    echo "下载 NSIS 失败：所有镜像都不可达。请手动安装 nsis 后重试。" >&2
    exit 1
  fi
  dpkg-deb -x "$tmp/nsis.deb" "$TOOLS"
  dpkg-deb -x "$tmp/nsis-common.deb" "$TOOLS"
  rm -rf "$tmp"
fi

export MAKENSIS="$TOOLS/usr/bin/makensis"
export NSISDIR="$TOOLS/usr/share/nsis"
echo "使用本地 NSIS：$MAKENSIS ($("$MAKENSIS" -VERSION))" >&2

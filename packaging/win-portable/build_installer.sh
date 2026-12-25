#!/usr/bin/env bash
# 用 NSIS 把「Windows 绿色版目录」压成一个单文件安装程序（Setup.exe）。
#
# 用法：bash packaging/win-portable/build_installer.sh <绿色版目录> <输出.exe> [版本号]
#   绿色版目录 = build_portable.sh 打印的 PAYLOAD=...
#
# 依赖：makensis（ensure_nsis.sh 会自动准备）
# 自检：makensis -V4 的逐文件日志要和目录里的实际文件数对齐，少一个都算失败。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PAYLOAD="${1:?用法: build_installer.sh <绿色版目录> <输出.exe> [版本]}"
OUTFILE="${2:?缺少输出 exe 路径}"
VER="${3:-$(cat "$ROOT/version.txt" 2>/dev/null || echo 0.0.0)}"

[ -d "$PAYLOAD" ] || { echo "绿色版目录不存在：$PAYLOAD" >&2; exit 1; }
[ -f "$PAYLOAD/ZombieSurvivor.exe" ] || { echo "目录里没有 ZombieSurvivor.exe：$PAYLOAD" >&2; exit 1; }

# 兜底：万一调用方跳过了 prune，这里再过滤一次内部资料
python3 "$HERE/clean_payload.py" prune "$PAYLOAD" | tail -1

. "$HERE/ensure_nsis.sh"

echo "== 打安装程序（NSIS）=="
mkdir -p "$(dirname "$OUTFILE")"
LOG="$(mktemp)"
# makensis 要在脚本所在目录跑，才能按相对路径找到 .ico
( cd "$HERE" && \
  "$MAKENSIS" -V4 -NOCD \
    -DPAYLOAD="$PAYLOAD" \
    -DOUTFILE="$OUTFILE" \
    -DAPP_VER="$VER" \
    installer.nsi ) > "$LOG" 2>&1 || { tail -30 "$LOG" >&2; exit 1; }

WANT="$(find "$PAYLOAD" -type f | wc -l)"
GOT="$(grep -c '^File:' "$LOG" || true)"
DIRS="$(grep -c '^File: Descending to' "$LOG" || true)"
BACK="$(grep -c '^File: Returning to' "$LOG" || true)"
PACKED=$((GOT - DIRS - BACK))
echo "   打包文件 $PACKED / 目录实际 $WANT"
if [ "$PACKED" != "$WANT" ]; then
  echo "!! 安装程序遗漏文件（$PACKED != $WANT），请检查 installer.nsi 的 File /r 规则" >&2
  exit 1
fi

python3 - "$OUTFILE" "$VER" <<'PY'
import os, sys
p, ver = sys.argv[1], sys.argv[2]
size = os.path.getsize(p)
with open(p, "rb") as f:
    assert f.read(2) == b"MZ", "产物不是 PE 文件"
print(f"完成：{p}  {size/1048576:.1f} MB  v{ver}")
PY
rm -f "$LOG"

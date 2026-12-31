#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows 发行包的内部文件过滤器（单一真源）。

玩家拿到的 Windows 包里**不应该**出现：技术设计文档、更新日志、平衡表、
开发/发布脚本、自动化测试、打包脚本。这些都是内部资料。

build_portable.sh、build_installer.sh 以及历史包修复脚本都调用这里的规则，
避免三处各写一份、以后又漏。

用法：
    python3 packaging/win-portable/clean_payload.py list      <zip 或目录>
    python3 packaging/win-portable/clean_payload.py prune     <目录>
    python3 packaging/win-portable/clean_payload.py strip-zip <输入.zip> <输出.zip>
"""
import os
import sys
import zipfile

# 仓库根下一律不进包：内部工具、测试、设计文档、剧情源（运行时只用编译后的 .zsd）
INTERNAL_TOP_DIRS = {"tests", "tools", "packaging", ".github", ".git",
                     ".tools", "dist_encrypted", "docs", "story_source"}

# 根目录下的开发 / 发布脚本（对局运行期完全用不到）
INTERNAL_ROOT_FILES = {
    "build_devtools.py",
    "build_release.py",
    "push_via_api.py",
    "release_via_api.py",
    "regression_v205.py",
    "gen_boss_wang.py",
    "convert_with_sf2.py",
    "generate_music_diag.py",
    "generate_music_manifest.py",
    "generate_music_race.py",
    "generate_music_v2_backup.py",
    # 运行期状态文件（我本地跑过留下的存档 / 日志 / 数据库，不该发给玩家）
    "game_data.db", "skill_tree_unlock.json", "broken_versions.json",
    # 早期根目录冒烟脚本（新版已统一放 tests/）
    "smoke_v2012.py", "smoke_v225.py", "smoke_v256.py", "smoke_v257.py",
    "smoke_v258.py", "smoke_v270.py", "smoke_v271.py", "smoke_v271_boss.py",
    "smoke_v272.py", "smoke_v280.py", "smoke_v281.py", "smoke_v282.py",
}

# 明确是内部资料的具体文件名（大小写敏感匹配 basename）
INTERNAL_BASENAMES = {
    "DAMAGE_DESIGN.md", "DEV_GUIDE.md", "MOD_DEV_GUIDE.md", "NETWORK.md",
    "MANIFEST.md", "VISION_PERF.md", "README.md", "README-PYDROID3.md",
}

INTERNAL_PREFIXES = ("changelog_", "BALANCE_", "release_id_")
INTERNAL_SUFFIXES = (".docx", ".doc")

# assets/ 下的说明文件是随素材一起的授权/占位说明，保留；
# tools/map_editor_standalone.py 是给玩家的独立地图编辑器，保留
KEEP_DIRS = ("assets/",)
KEEP_EXACT = ("tools/map_editor_standalone.py",)


def is_internal(rel):
    """判断发行包内相对路径是否属于内部文件。"""
    rel = rel.replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    if not rel:
        return False
    parts = rel.split("/")
    base = parts[-1]
    lower = base.lower()

    if rel in KEEP_EXACT or rel.startswith(KEEP_DIRS):
        return False

    if parts[0] in INTERNAL_TOP_DIRS:
        return True
    if rel.startswith(("rl/reports/", "rl/logs/")):   # RL 训练报告/日志
        return True

    # 设计文档 / 更新日志 / README 全是内部资料
    if lower.endswith((".md", ".docx", ".doc")):
        return True

    if len(parts) == 1:
        if base in INTERNAL_BASENAMES or base in INTERNAL_ROOT_FILES:
            return True
        if base.startswith(INTERNAL_PREFIXES):
            return True
        if base.startswith("release_info_"):
            return True
        if base in (".gitignore", ".gitattributes", ".editorconfig"):
            return True

    return False


# ---------------------------------------------------------------- 目录（prune）
def iter_dir(root):
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            yield full, os.path.relpath(full, root).replace(os.sep, "/")


def prune(root, dry_run=False):
    removed = []
    for full, rel in iter_dir(root):
        if is_internal(rel):
            removed.append(rel)
            if not dry_run:
                os.remove(full)
    if not dry_run:
        # 清掉被删空的目录，包里不留 packaging/ 这种空壳提示
        for dirpath, _dirnames, _files in os.walk(root, topdown=False):
            if dirpath == root:
                continue
            if not os.listdir(dirpath):
                os.rmdir(dirpath)
    return sorted(removed)


# ---------------------------------------------------------------- zip（strip）
def strip_zip(src, dst):
    """按规则重写 zip（保持条目顺序，跳过内部文件）。"""
    removed = []
    with zipfile.ZipFile(src) as zin:
        tmp = dst + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
            for info in zin.infolist():
                name = info.filename
                # 剥掉最外层目录名后再判规则
                parts = name.split("/")
                rel = "/".join(parts[1:]) if len(parts) > 1 else parts[0]
                if info.is_dir():
                    zout.writestr(info, b"")
                    continue
                if is_internal(rel):
                    removed.append(name)
                    continue
                with zin.open(info) as f:
                    data = f.read()
                zi = zipfile.ZipInfo(name, date_time=info.date_time)
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.external_attr = info.external_attr
                zout.writestr(zi, data)
    os.replace(tmp, dst)
    return sorted(removed)


def list_zip(src):
    with zipfile.ZipFile(src) as zin:
        out = []
        for info in zin.infolist():
            parts = info.filename.split("/")
            rel = "/".join(parts[1:]) if len(parts) > 1 else parts[0]
            if not info.is_dir() and is_internal(rel):
                out.append(info.filename)
        return sorted(out)


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    cmd = argv[1]
    if cmd == "list":
        target = argv[2]
        items = list_zip(target) if target.lower().endswith(".zip") else \
            [rel for _f, rel in iter_dir(target) if is_internal(rel)]
        for it in items:
            print(it)
        print(f"# 共 {len(items)} 项内部文件")
        return 0
    if cmd == "prune":
        removed = prune(argv[2])
        for it in removed:
            print("rm", it)
        print(f"# 已移除 {len(removed)} 项内部文件")
        return 0
    if cmd == "strip-zip":
        removed = strip_zip(argv[2], argv[3])
        for it in removed:
            print("rm", it)
        print(f"# 已移除 {len(removed)} 项内部文件 -> {argv[3]}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

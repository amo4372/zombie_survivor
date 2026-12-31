#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
发布打包脚本 - 自动更新版本号、打包必要文件、生成发布包
用法:
  python build_release.py --version 1.1.0          # 指定版本号打包
  python build_release.py --bump patch               # 补丁版本+1 (1.0.0 -> 1.0.1)
  python build_release.py --bump minor               # 次版本+1 (1.0.0 -> 1.1.0)
  python build_release.py --bump major               # 主版本+1 (1.0.0 -> 2.0.0)
  python build_release.py --changelog "修复了xxx"    # 附带更新日志
"""

import os
import sys
import json
import zipfile
import argparse
import shutil
from datetime import datetime

# ============ 配置 ============
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
VERSION_FILE = "version.txt"
OUTPUT_DIR = "releases"

# 游戏运行必要文件（打包时包含）
ESSENTIAL_FILES = [
    "main.py", "game.py", "config.py", "entities.py", "world.py",
    "renderer.py", "buff.py", "skills.py", "ui.py", "weapons.py",
    "assets.py", "records.py", "logger.py", "dialogue.py",
    "skill_wheel.py", "runes.py", "lighting.py", "gl_renderer.py", "mod_loader.py",
    "codex.py", "skill_tree_view.py", "updater.py", "net.py", "version.txt",
    "error_silencer.py",  # v2.2.0 错误可忽略静默机制（game_core 依赖）
    "dev_state.py",      # v2.5.8 开发者状态（每玩家独立面板，game_core 依赖）
    "replay.py",        # v2.8.0 全局回放系统（mix_replay 依赖，漏打包会导致 import 失败）
    "boot_guard.py",    # v2.8.2 启动致命错误自愈（main.py 依赖）
    "gacha.py",         # v2.8.9 军械库补给 + 老虎机 + 出货演出（mix_shop 依赖）
    "weapon_pool.py",   # v2.8.9 武器奖池（gacha 依赖）
    "balance.py",      # v2.9.30：平衡上限表（player 依赖）
    "story_data.py",   # v2.13.0：剧情资料库多视角叙事（config 依赖）
    "platform_utils.py",  # v2.16.5：平台适配（Android 启动器 / PyInstaller exe / 源码）
    "netcert.py",         # v2.16.6：随包 CA 库注入（安卓/便携版自动更新不再 SSL 失败）
    # README.md 是内部开发笔记（版本/架构/数值），不进玩家更新包；
    # 玩家向说明走 HTML 更新日志 / 启动器，见 tools/make_changelog_html.py。
    "requirements.txt",
]

# v2.22.2：根目录 .py 兜底自动收录。
# 白名单漏一个文件就是「桌面能跑、安卓闪退」——v2.22.1 的 ModuleNotFoundError:
# surf_cache 就是这样来的（surf_cache.py 在根目录、却不在 ESSENTIAL_FILES 里，
# 更新包因此不带它，APK 一启动直接崩）。以后新增模块不用再去改白名单。
_ROOT_DEV_PREFIX = ("smoke_", "regression_", "test_", "debug_", "bench_")
_ROOT_DEV_FILES = {
    "build_encrypted.py", "build_release.py", "build_devtools.py",
    "crypto_tool.py", "convert_with_sf2.py", "gen_boss_wang.py",
    "generate_music.py", "generate_music_v2_backup.py", "generate_music_diag.py",
    "generate_music_manifest.py", "generate_music_race.py", "generate_music_rich.py",
    "release_via_api.py", "push_via_api.py", "setup.py",
}


def _auto_root_py():
    _out = []
    try:
        for _fn in sorted(os.listdir(PROJECT_DIR)):
            if not _fn.endswith(".py"):
                continue
            if _fn.startswith(_ROOT_DEV_PREFIX) or _fn in _ROOT_DEV_FILES:
                continue
            if _fn not in ESSENTIAL_FILES:
                _out.append(_fn)
    except Exception:
        pass
    return _out


ESSENTIAL_FILES = list(ESSENTIAL_FILES) + _auto_root_py()

# 必要目录（打包时包含）
ESSENTIAL_DIRS = [
    "assets",      # 游戏资源（图片、音效、音乐）
    "mods",        # Mod目录（如果有）
    "gamedata",        # v2.8.3：数据与行为分离层        # v2.8.3：数据与行为分离层（SQLite 数值库访问）
    "zombie_pkg",      # v2.0.9：游戏逻辑包（由 game.py 拆分）
    "renderer_pkg",    # v2.0.9：渲染系统包（由 renderer.py 拆分）
    "ui_pkg",          # v2.0.11：UI 组件包（由 ui.py 拆分）
    "entities_pkg",    # v2.0.11：实体包（由 entities.py 拆分）
    "ai_pkg",          # v2.2.4：无训练硬编程 AI 抽象模块（决策树僵尸 AI）
    "combat_pkg",      # v2.9.34：战斗/伤害/近战特效包（combat_pkg 顶层 shim 依赖）
    "story_engine",    # v2.22.7：二进制剧情系统运行时（.zsd 解析 + 分支状态机）
    "scenes",          # v2.9.0：场景模块化（信息页，分阶段开局依赖）
    "net",             # v2.10.0：网络联机（协议/发现/主机/客户端）
    # 注意：rl/ 不进 ESSENTIAL_DIRS —— 训练工具不公开，只白名单打包
    # 地图 .zmap + map_format.py（游戏端依赖）+ ONNX 模型（create_zip 单独追加）
]

# 排除的文件模式（即使在必要目录中也排除）
EXCLUDE_PATTERNS = [
    "__pycache__", ".pyc", ".pyo", ".pyd",
    ".git", ".gitignore", ".svn",
    "game_log.txt", "config.json", "game_records.json",
    "game_data.db", "game_data.json", "broken_versions.json",  # v2.8.3 数值库/导出/坏版本标记不打包
    ".db_edit_mode",  # v2.8.5 数据编辑模式开关不打包
    "codex_unlocks.json", "mods_config.json", "skill_tree_unlock.json",
    "savegame.json", "savegame.zss",
    "_update_cache", "_update_backup",
    "dist_encrypted", "releases",
    "rl/reports", "rl/logs", "rl/eval_envs", "rl/models/",  # 兜底：RL 训练产物绝不上包
    "fluidsynth_portable",  # FluidSynth便携版，体积大，不打包
]

# 开发工具文件（不打包到发布包，但保留在源码中）
DEV_TOOLS = [
    "build_encrypted.py", "build_release.py",
    "convert_with_sf2.py", "generate_music.py",
    "crypto_tool.py",
    "DEV_GUIDE.md", "MOD_DEV_GUIDE.md", "MANIFEST.md",
]


def get_current_version():
    """获取当前版本号"""
    version_path = os.path.join(PROJECT_DIR, VERSION_FILE)
    if os.path.exists(version_path):
        with open(version_path, 'r', encoding='utf-8') as f:
            return f.read().strip()
    return "0.0.0"


def bump_version(current, bump_type):
    """递增版本号"""
    parts = current.split('.')
    while len(parts) < 3:
        parts.append('0')
    major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])

    if bump_type == 'major':
        major += 1
        minor = 0
        patch = 0
    elif bump_type == 'minor':
        minor += 1
        patch = 0
    elif bump_type == 'patch':
        patch += 1

    return f"{major}.{minor}.{patch}"


def update_version(new_version):
    """更新版本号文件"""
    version_path = os.path.join(PROJECT_DIR, VERSION_FILE)
    with open(version_path, 'w', encoding='utf-8') as f:
        f.write(new_version + '\n')
    print(f"[版本] 已更新为 v{new_version}")


def should_exclude(filepath):
    """检查文件是否应该排除"""
    filename = os.path.basename(filepath)
    for pattern in EXCLUDE_PATTERNS:
        if pattern in filepath or pattern in filename:
            return True
    # v2.22.7 内部文档兜底（与 packaging/win-portable/clean_payload.py 同策略）：
    # 除 assets/ 内随素材的授权/说明文件外，任何 md/doc/docx 都不进玩家更新包。
    norm = str(filepath).replace("\\", "/")
    in_assets = ("/assets/" in ("/" + norm)) or norm.startswith("assets/")
    low = norm.lower()
    if low.endswith((".md", ".docx", ".doc")) and not in_assets:
        return True
    # 素材目录里的占位 README.txt（仅用于占空目录）不随包
    if low.endswith("readme.txt") and in_assets:
        return True
    return False


def collect_files():
    """收集需要打包的文件"""
    files_to_pack = []

    # 必要文件
    for f in ESSENTIAL_FILES:
        fpath = os.path.join(PROJECT_DIR, f)
        if os.path.exists(fpath) and not should_exclude(f):
            files_to_pack.append((fpath, f))

    # v2.0.13：RL 发布规则 —— 训练工具不公开（train/zombie_env/export/inference/report/editor 均不上包）
    # 只打包：rl/maps/*.zmap（游戏端 MAP_FILE 可用）+ rl/map_format.py（map_loader 依赖）
    # v2.2.5：已完全移除 RL，onnx/npz 模型不再追加进发布包（无模型文件上包）
    _rl_maps = os.path.join(PROJECT_DIR, "rl", "maps")
    if os.path.isdir(_rl_maps):
        for _fn in sorted(os.listdir(_rl_maps)):
            if _fn.endswith(".zmap"):
                files_to_pack.append((os.path.join(_rl_maps, _fn), os.path.join("rl", "maps", _fn)))
    _rl_fmt = os.path.join(PROJECT_DIR, "rl", "map_format.py")
    if os.path.exists(_rl_fmt):
        files_to_pack.append((_rl_fmt, "rl/map_format.py"))

    # 必要目录
    for d in ESSENTIAL_DIRS:
        dpath = os.path.join(PROJECT_DIR, d)
        if not os.path.exists(dpath):
            continue
        for root, dirs, filenames in os.walk(dpath):
            # 排除子目录
            dirs[:] = [d for d in dirs if not should_exclude(d)]
            for filename in filenames:
                full_path = os.path.join(root, filename)
                rel_path = os.path.relpath(full_path, PROJECT_DIR)
                if not should_exclude(rel_path):
                    files_to_pack.append((full_path, rel_path))

    return files_to_pack


def _md5(file_path, chunk=65536):
    """计算文件 MD5（十六进制小写）"""
    import hashlib
    h = hashlib.md5()
    with open(file_path, 'rb') as f:
        while True:
            data = f.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def add_pkg_compat(files_to_pack):
    """v2.0.10 兼容旧版平铺更新器：把所有包目录（zombie_pkg/renderer_pkg/
    ui_pkg/entities_pkg）打成 assets/_pkg_compat.zip 一并发布（旧版更新器必复制
    assets 目录），包结构新版本启动时若发现包目录缺失，会从该 zip 自愈解包。
    v2.1.3：扩展至 ui_pkg/entities_pkg——ui.py/entities.py 顶层 shim 依赖它们，
    平铺旧版升级缺失这两个目录会直接崩溃。
    """
    import tempfile
    compat_tmp = tempfile.NamedTemporaryFile('wb', suffix='.zip', delete=False)
    compat_tmp.close()
    with zipfile.ZipFile(compat_tmp.name, 'w', zipfile.ZIP_DEFLATED) as zf:
        for d in ("zombie_pkg", "renderer_pkg", "ui_pkg", "entities_pkg", "ai_pkg",
                  "combat_pkg", "net"):
            dpath = os.path.join(PROJECT_DIR, d)
            if not os.path.isdir(dpath):
                continue
            for root, dirs, filenames in os.walk(dpath):
                dirs[:] = [x for x in dirs if not should_exclude(x)]
                for fn in filenames:
                    full = os.path.join(root, fn)
                    rel = os.path.relpath(full, PROJECT_DIR)
                    if not should_exclude(rel):
                        zf.write(full, rel)
    # v2.9.34：源目录里若已存在旧的 assets/_pkg_compat.zip，先剔除同路径，
    # 否则同一个 zip 内会出现两条同名条目，解压时弹覆盖提示/自动化直接失败。
    files_to_pack = [(src, rel) for (src, rel) in files_to_pack
                     if rel.replace(os.sep, '/') != "assets/_pkg_compat.zip"]
    files_to_pack.append((compat_tmp.name, "assets/_pkg_compat.zip"))
    print(f"  [兼容] assets/_pkg_compat.zip（包结构自愈包，供旧版平铺更新器升级）")
    return files_to_pack


def create_zip(version, files, changelog=""):
    """创建发布zip包（v2.20.1：不再生成资源完整性清单）"""
    os.makedirs(os.path.join(PROJECT_DIR, OUTPUT_DIR), exist_ok=True)
    zip_name = f"zombie_survivor_v{version}_update.zip"
    zip_path = os.path.join(PROJECT_DIR, OUTPUT_DIR, zip_name)

    # v2.2.5：RL 已完全移除——不再追加 onnx/npz 模型进发布包
    # 发布包 rl/ 白名单仅保留 map_format.py + 5 张地图（训练工具绝不上发布）
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for full_path, rel_path in files:
            rel_s = rel_path.replace(os.sep, "/")
            if rel_s == "assets/manifest.json":
                continue  # 历史残留清单不进包
            arcname = os.path.join(f"zombie_survivor_v{version}", rel_path)
            zf.write(full_path, arcname)
            print(f"  [打包] {rel_path}")

    size_mb = os.path.getsize(zip_path) / (1024 * 1024)
    print(f"\n[完成] 发布包已生成: {zip_name}")
    print(f"[大小] {size_mb:.2f} MB")
    print(f"[文件] {len(files)} 个文件")

    # 生成发布信息JSON（用于GitHub release）
    release_info = {
        "tag_name": f"v{version}",
        "name": f"僵尸幸存者 v{version}",
        "body": changelog or f"## 僵尸幸存者 v{version}\n\n发布时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n",
        "assets": [zip_name],
    }
    info_path = os.path.join(PROJECT_DIR, OUTPUT_DIR, f"release_info_v{version}.json")
    with open(info_path, 'w', encoding='utf-8') as f:
        json.dump(release_info, f, ensure_ascii=False, indent=2)
    print(f"[信息] 发布信息已保存: release_info_v{version}.json")

    return zip_path


def main():
    parser = argparse.ArgumentParser(description="僵尸幸存者 - 发布打包脚本")
    parser.add_argument("--version", help="指定版本号 (如 1.1.0)")
    parser.add_argument("--bump", choices=['major', 'minor', 'patch'],
                        help="自动递增版本号")
    parser.add_argument("--changelog", help="更新日志内容")
    parser.add_argument("--dry-run", action="store_true",
                        help="仅显示将打包的文件，不实际打包")

    args = parser.parse_args()

    print("=" * 60)
    print("  僵尸幸存者 - 发布打包工具")
    print("=" * 60)

    # 确定版本号
    current = get_current_version()
    if args.version:
        new_version = args.version
    elif args.bump:
        new_version = bump_version(current, args.bump)
    else:
        new_version = current
        print(f"[提示] 未指定版本号，使用当前版本 v{current}")
        print(f"       使用 --version 1.1.0 指定版本，或 --bump patch/minor/major 递增")

    print(f"\n当前版本: v{current}")
    print(f"发布版本: v{new_version}")

    if new_version != current and not args.dry_run:
        update_version(new_version)

    # 收集文件
    print(f"\n[收集] 正在收集必要文件...")
    files = collect_files()
    # v2.0.10 兼容旧版平铺更新器
    files = add_pkg_compat(files)
    print(f"[收集] 共 {len(files)} 个文件")

    if args.dry_run:
        print("\n[预览] 将打包以下文件:")
        for _, rel_path in files:
            print(f"  - {rel_path}")
        print(f"\n[预览] 总计 {len(files)} 个文件")
        return

    # 创建zip
    changelog = args.changelog or ""
    zip_path = create_zip(new_version, files, changelog)

    # 输出上传指南
    print("\n" + "=" * 60)
    print("  GitHub 发布指南")
    print("=" * 60)
    print(f"""
1. 打开 GitHub 仓库: https://github.com/amo4372/zombie_survivor
2. 点击 "Releases" -> "Create a new release"
3. Tag version: v{new_version}
4. Release title: 僵尸幸存者 v{new_version}
5. 描述内容: 粘贴更新日志
6. 上传附件: 将 {os.path.basename(zip_path)} 拖入附件区域
7. 点击 "Publish release"

发布后，游戏内「检查更新」会自动检测到新版本并提示更新。
""")


if __name__ == '__main__':
    main()

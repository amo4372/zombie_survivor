#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
丧尸幸存者 - Zombie Survivor v4.0
黑暗尸潮版本 + 资源系统 + 全局记录
模块化版本入口文件
"""
import sys
import os

# Pygame 中文输入法（SDL_IME）：必须在 pygame.init() 之前设置
os.environ.setdefault("SDL_IME_SHOW_UI", "1")
os.environ.setdefault("SDL_IME_INTERNAL", "1")

# PyInstaller 打包资源路径处理
def resource_path(relative_path):
    """获取资源绝对路径（支持 PyInstaller 打包后）"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


# v2.16.5：PC exe（PyInstaller onedir）启动时把 cwd 切到 exe 目录。
# 游戏里大量资源路径是相对 "assets/..." 写的，双击 exe 时 cwd 可能是别处，
# 不切就会出现"资源全缺失 + 存档写到奇怪的地方"。
try:
    import platform_utils as _platform
    if _platform.apply_frozen_cwd():
        print("[平台] 已切换到程序目录: " + os.getcwd())
except Exception as _e:  # 平台适配失败不影响启动
    print("[平台] frozen cwd 适配失败（忽略）: %s" % _e)

# v2.16.6：把随包 CA 证书塞进 SSL_CERT_FILE。
# 安卓/便携版 CPython 没有系统 CA，不设这一步自动更新会报
# [SSL: CERTIFICATE_VERIFY_FAILED]。必须早于任何 HTTPS 请求。
try:
    import netcert as _netcert
    _ca = _netcert.install_ca_bundle()
    if _ca:
        print("[证书] 已加载随包 CA 库: " + _ca)
except Exception as _e:
    print("[证书] CA 库加载失败（忽略）: %s" % _e)

import pygame

# v2.8.5 数据编辑模式（后门）：python main.py --no-db-sync
# 开启后游戏不会自动更新 game_data.db，可自由编辑数据测试。
# 这里同步写入环境变量，确保所有后续模块统一识别。
if any(_f in sys.argv for _f in ("--no-db-sync", "--db-edit", "--no-db-update")):
    os.environ["ZS_DB_NO_SYNC"] = "1"
try:
    from gamedata import editmode as _editmode
    _banner = _editmode.banner()
    if _banner:
        print(_banner)
except Exception:
    pass

import pygame

# v2.22.6：导入游戏包前先自愈 surf_cache 错位/同名循环导入
try:
    import boot_repair as _boot_repair
    _boot_repair.ensure_surf_cache()
except Exception:
    pass

try:
    from game import Game, logger
except Exception as _import_exc:
    # v2.22.6：import 期致命错误（循环导入 / 漏打包模块）也必须走启动自愈。
    # 旧版这行在下方 try 之外，boot_guard 根本拦不到，玩家只能停在启动器日志页。
    try:
        import boot_guard
        if boot_guard.guard_exception(_import_exc):
            try:
                pygame.key.stop_text_input()
            except Exception:
                pass
            sys.exit(0)
    except SystemExit:
        raise
    except Exception:
        pass
    raise

_text_input_started = False
try:
    # 开启文本输入（支持系统输入法中文候选框）
    try:
        pygame.key.start_text_input()
        _text_input_started = True
    except Exception:
        pass
    game = Game()
    if os.environ.get("ZOMBIE_SMOKE") == "1":
        # v2.5.5 运行时错误优先冒烟：跑帧+开局后退出（异常→退出码非0，供测试捕获）
        game._smoke_run()
        sys.exit(0)
    game.run()
except Exception as e:
    logger.log_exception(e)
    # v2.8.2：致命启动错误（游戏打不开）→ 尝试自动更新/回退修复
    try:
        import boot_guard
        if boot_guard.guard_exception(e):
            # 已安排修复并重启，不再向上抛
            try:
                pygame.key.stop_text_input()
            except Exception:
                pass
            sys.exit(0)
    except SystemExit:
        raise
    except Exception:
        pass
    raise
finally:
    # v2.5.6：关闭文本输入（对应 start_text_input）——
    # 否则退出/异常时 IME 候选框与文本输入状态残留（Windows 下会残留输入框/焦点异常）
    if _text_input_started:
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass

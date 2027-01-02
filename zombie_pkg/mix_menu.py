# -*- coding: utf-8 -*-
"""MenuMixin - 由 game.py 自动拆分，逻辑等价"""

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主游戏逻辑模块 - 重写版：技能卡系统、尸潮、钩爪新逻辑、触控修复、黑暗色调"""

import pygame
import random
import math
import sys
import json
import os
import traceback
import datetime
import time
import socket

from config import *
from assets import AssetManager, SOUND_MAP, MUSIC_MAP, MAP_MUSIC_MAP
from records import GameRecords, GameSession
from codex import MONSTER_CODEX, WEAPON_CODEX, MONSTER_CATEGORIES, WEAPON_CATEGORIES, codex_unlock_manager
from skill_tree_view import SkillTreeRenderer, skill_tree_unlock_manager
from mod_loader import (load_all_mods, trigger_hook, HOOK_GAME_START, HOOK_GAME_TICK, HOOK_ENEMY_SPAWN, HOOK_ENEMY_DEATH, HOOK_PLAYER_DAMAGE, HOOK_KEYDOWN, HOOK_RENDER_HUD, HOOK_GAME_OVER, HOOK_WAVE_COMPLETE, HOOK_TOUCH_EVENT, HOOK_PLAYER_MOVE, HOOK_PLAYER_FIRE, HOOK_SKILL_USE, HOOK_ENEMY_UPDATE, HOOK_DAMAGE_DEALT)
from logger import GameLogger
import updater

# ============ 存档加密工具（内联，避免加密打包后外部依赖） ============
_SAVE_CRYPT_KEY = b"Z0mb13_Surv1v0r_Save_Crypt_2024!@#$%"
_SAVE_CRYPT_SALT = b"ZombieSaveSalt_2024"

def _save_derive_key(password: bytes, salt: bytes = _SAVE_CRYPT_SALT, iterations: int = 5000) -> bytes:
    """从密码派生密钥"""
    import hashlib
    return hashlib.pbkdf2_hmac('sha256', password, salt, iterations, dklen=32)

def _save_xor_crypt(data: bytes, key: bytes) -> bytes:
    """XOR 加密/解密"""
    key_len = len(key)
    return bytes(b ^ key[i % key_len] for i, b in enumerate(data))

def _save_encrypt(data: bytes, key: bytes = _SAVE_CRYPT_KEY) -> bytes:
    """多层加密存档：XOR + 字节反转 + base64 + XOR"""
    import base64
    import hashlib
    # 第一层：XOR
    layer1 = _save_xor_crypt(data, key)
    # 第二层：字节反转
    layer2 = layer1[::-1]
    # 第三层：base64
    layer3 = base64.b64encode(layer2)
    # 第四层：再次XOR（派生密钥）
    key2 = hashlib.sha256(key + b"save_layer2").digest()
    layer4 = _save_xor_crypt(layer3, key2)
    return layer4

def _save_decrypt(data: bytes, key: bytes = _SAVE_CRYPT_KEY) -> bytes:
    """多层解密存档"""
    import base64
    import hashlib
    # 第四层反向：XOR
    key2 = hashlib.sha256(key + b"save_layer2").digest()
    layer4 = _save_xor_crypt(data, key2)
    # 第三层反向：base64解码
    layer3 = base64.b64decode(layer4)
    # 第二层反向：字节反转
    layer2 = layer3[::-1]
    # 第一层反向：XOR
    layer1 = _save_xor_crypt(layer2, key)
    return layer1
from ui import (FontManager, Button, VirtualJoystick, TouchButton, DamageNumber, 
                FloatingText, SlashArc, ParticleSystem, AimButton, SkillSelector, SkillCaster, 
                SkillCardSelector, WeaponSwitchButton, draw_dashed_line)
from skills import SkillTree
from weapons import Weapon, Projectile
from entities import Player, Enemy, ExpOrb, RiotGear
from buff import BuffType
from world import GameWorld, HordeManager, SpecialItem, TextItem
from lighting import LightingSystem
from runes import RuneManager, random_rune, RUNE_CONFIG, RuneType
import mod_loader
from dialogue import DialogueSystem
from skill_wheel import SkillWheel, WeaponWheel
from renderer import Camera, Renderer

# 向 Mod 钩子系统注入已加载的常用类引用（mod 回调可直接使用 FloatingText 等）
mod_loader.mod_hooks._global_classes = {
    "FloatingText": FloatingText,
    "WeaponType": WeaponType,
    "EnemyType": EnemyType,
    "BuffType": BuffType,
    "SkillType": SkillType,
    "ParticleSystem": ParticleSystem,
    "Player": Player,
    "Enemy": Enemy,
}

class Config:
    def __init__(self):
        self.control_mode = ControlMode.KEYBOARD
        self.game_mode = GameMode.TIMED
        self.sound_volume = 0.7
        self.music_volume = 0.5
        self.difficulty = "普通"
        self.show_damage_numbers = True
        self.screen_shake = True
        self.use_external_assets = True  # 是否使用外部图片资源
        self.render_buff_effects = True  # 是否渲染buff等额外效果
        self.graphics_quality = "balanced"  # performance / balanced / quality
        self.enable_logging = True      # 游戏日志开关（用户可选）
        self.update_auto_check = True   # 启动时自动检查更新并弹窗提示（用户可选）
        self.hud_layout = {}  # HUD触控按钮自定义布局：{控件名: [base_x, base_y]}（单机模式）
        self.mp_p1_layout = {}  # 双人模式 P1 触控布局（独立于单机）
        self.p2_hud_layout = {}  # 双人模式 P2 触控布局
        self.hud_layout_version = 0  # HUD 布局方案版本：v2.0.6 起=2（双人默认布局大改，旧布局需重置）
        # v2.5.7 同屏多人房间配置持久化（名字/武器/角色/阵营）
        self.mp_room_cfgs = {}  # {"1": {"name": str, "weapon": str, "char": str, "team": int}, ...}
        self.config_file = "config.json"
        self.load()
        # v2.0.6 布局版本升级：旧版双人布局（v2.0.2 前全屏坐标）会堆叠/缺摇杆，重置为默认并持久化
        if self.hud_layout_version < 2:
            if self.mp_p1_layout or self.p2_hud_layout:
                logger.info("检测到旧版双人 HUD 布局，已重置为 v2.0.6 默认（避免按钮堆叠/缺摇杆）")
            self.mp_p1_layout = {}
            self.p2_hud_layout = {}
            self.hud_layout_version = 2
            try:
                self.save()
            except Exception:
                pass

    def load(self):
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.control_mode = ControlMode[data.get("control_mode", "KEYBOARD")]
                    self.game_mode = GameMode[data.get("game_mode", "TIMED")]
                    self.sound_volume = data.get("sound_volume", 0.7)
                    self.music_volume = data.get("music_volume", 0.5)
                    self.difficulty = data.get("difficulty", "普通")
                    self.show_damage_numbers = data.get("show_damage_numbers", True)
                    self.screen_shake = data.get("screen_shake", True)
                    self.use_external_assets = data.get("use_external_assets", True)
                    self.render_buff_effects = data.get("render_buff_effects", True)
                    self.graphics_quality = data.get("graphics_quality", "balanced")
                    self.enable_logging = data.get("enable_logging", True)
                    self.update_auto_check = data.get("update_auto_check", True)
                    _hl = data.get("hud_layout", {})
                    if isinstance(_hl, dict):
                        self.hud_layout = {k: list(v) for k, v in _hl.items() if isinstance(v, (list, tuple)) and len(v) == 2}
                    _p1 = data.get("mp_p1_layout", {})
                    if isinstance(_p1, dict):
                        self.mp_p1_layout = {k: list(v) for k, v in _p1.items() if isinstance(v, (list, tuple)) and len(v) == 2}
                    _p2 = data.get("p2_hud_layout", {})
                    if isinstance(_p2, dict):
                        self.p2_hud_layout = {k: list(v) for k, v in _p2.items() if isinstance(v, (list, tuple)) and len(v) == 2}
                    self.hud_layout_version = data.get("hud_layout_version", 0)
                    # v2.5.7 多人房间配置持久化
                    _mrc = data.get("mp_room_cfgs", {})
                    if isinstance(_mrc, dict):
                        self.mp_room_cfgs = {}
                        for _k, _v in _mrc.items():
                            if isinstance(_v, dict):
                                self.mp_room_cfgs[str(_k)] = {
                                    k2: v2 for k2, v2 in _v.items()
                                    if isinstance(v2, (str, int, float, bool))}
        except Exception as e:
            logger.error(f"配置加载失败: {e}")

    def save(self):
        data = {
            "control_mode": self.control_mode.name,
            "game_mode": self.game_mode.name,
            "sound_volume": self.sound_volume,
            "music_volume": self.music_volume,
            "difficulty": self.difficulty,
            "show_damage_numbers": self.show_damage_numbers,
            "screen_shake": self.screen_shake,
            "use_external_assets": self.use_external_assets,
            "render_buff_effects": self.render_buff_effects,
            "graphics_quality": self.graphics_quality,
            "enable_logging": self.enable_logging,
            "update_auto_check": self.update_auto_check,
            "hud_layout": self.hud_layout,
            "mp_p1_layout": self.mp_p1_layout,
            "p2_hud_layout": self.p2_hud_layout,
            "hud_layout_version": getattr(self, 'hud_layout_version', 2),
            "mp_room_cfgs": getattr(self, 'mp_room_cfgs', {}) or {},
        }
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"配置保存失败: {e}")

logger = GameLogger()

class MenuMixin:
    def _start_auto_update_check(self):
        """启动时后台检查更新 + 资源完整性（不阻塞进入菜单）"""
        def _worker():
            try:
                # v2.20.1：资源完整性校验已整体移除（误报率高、会误触自动修复）。
                # 1) 自动检查新版本
                if not self.config.update_auto_check:
                    return
                if self.update_notice_dismissed:
                    return
                try:
                    import updater as _up
                    # v2.2.5：点过"稍后"→ 整个程序生命周期不再弹版本更新
                    if _up.UPDATE_STATE.get("notice_dismissed"):
                        self.update_notice_dismissed = True
                        return
                    _up.clear_release_notes_cache()
                    result = _up.check_for_updates(timeout=8)
                    if result:
                        latest, url, changelog = result
                        if _up.is_newer_version(latest, self.current_version_str):
                            self.update_notice = (latest, changelog)
                except Exception:
                    pass
            except Exception:
                pass
        import threading
        t = threading.Thread(target=_worker, daemon=True)
        t.start()

    def _dismiss_update_notice(self):
        """用户点『稍后』：整个程序生命周期内忽略版本更新（持久化到 updater 全局，返回菜单/重进不再弹）"""
        self.update_notice_dismissed = True
        self.update_notice = None
        try:
            import updater as _up
            _up.UPDATE_STATE["notice_dismissed"] = True
        except Exception:
            pass

    def _apply_update_now(self):
        """用户点『立即更新』：进入更新界面并自动开始下载应用"""
        self.update_notice = None
        self.state = GameState.UPDATE
        try:
            import updater as _up
            _up.perform_full_update(
                progress_cb=None,
                status_cb=lambda s: setattr(self, 'update_status_text', s),
            )
        except Exception:
            pass

    def _setup_menus(self):
        cx = BASE_WIDTH // 2 - 100
        self.menu_buttons = [
            Button(cx, 180, 200, 45, "继续游戏", color=CYAN),
            Button(cx, 235, 200, 45, "开始游戏", color=GREEN),
            Button(cx, 345, 200, 45, "剧情资料库", color=GOLD),
            Button(cx, 400, 200, 45, "图鉴", color=CYAN),
            Button(cx, 455, 200, 45, "记录", color=GOLD),
            Button(cx, 510, 200, 45, "成就", color=AMBER),
            Button(cx, 565, 200, 45, "Mod管理", color=PURPLE),
            Button(cx, 620, 200, 45, "检查更新", color=GREEN),
            Button(cx, 675, 200, 45, "设置", color=GRAY),
            Button(cx, 730, 200, 45, "教程", color=BLUE),
            Button(cx, 785, 200, 45, "退出", color=RED),
            Button(cx, 785, 200, 45, "更新说明", color=GRAY),
            # v2.9.1：主菜单入口（放末尾，不打乱已有索引）
            Button(cx, 840, 200, 45, "回放列表", color=(80, 110, 150)),
            # v2.9.2：军械库补给（抽取武器）直接放主菜单，不用先进装备页
            Button(cx, 895, 200, 45, "军械库补给", color=(150, 120, 60)),
            # v2.22.13：全球排行榜（单人争分夺秒）；实际坐标由 _draw_menu 三列网格重排
            Button(cx, 950, 200, 45, "全球排行榜", color=(190, 145, 45)),
        ]
        # 模式选择按钮
        self.mode_select_buttons = [
            Button(cx, 250, 220, 55, "故事模式", color=GOLD),
            Button(cx, 330, 220, 55, "无尽模式", color=CRIMSON),
            Button(cx, 410, 220, 55, "限时模式", color=BLUE),
            Button(cx, 500, 200, 45, "返回", color=RED),
        ]
        # 开始游戏分流：单人 / 多人
        self.play_select_buttons = [
            Button(cx, 250, 220, 55, "单人游戏", color=GREEN),
            Button(cx, 330, 220, 55, "多人游戏", color=CYAN),
            Button(cx, 420, 200, 45, "返回", color=RED),
        ]
        # 多人游戏：同屏双人
        self.multiplayer_select_buttons = [
            Button(cx, 210, 260, 55, "同屏双人", color=GOLD),
            Button(cx, 300, 260, 55, "网络联机", color=(60, 150, 210)),
            Button(cx, 420, 200, 45, "返回", color=RED),
        ]
        # 剧情资料库相关
        self.story_archive_scroll = 0
        self.story_archive_selected = None
        self.story_back_btn = Button(640 - 100, 720 - 60, 200, 45, "返回菜单", color=DARK_RED)
        # 图鉴相关
        self.codex_tab = "monster"  # monster / weapon
        self.codex_category = "全部"
        self.codex_scroll = 0
        self.codex_selected = None
        self.codex_back_btn = Button(640 - 100, 720 - 60, 200, 45, "返回菜单", color=DARK_RED)
        # Mod管理相关
        self.mod_manager_scroll = 0
        self.mod_selected = None
        self.mod_list_cache = []
        # 绑定 Mod API 到游戏实例
        if hasattr(mod_loader, 'mod_api'):
            mod_loader.mod_api._bind_game(self)
        self.codex_tab_buttons = [
            Button(120, 80, 120, 40, "怪物图鉴", color=CRIMSON),
            Button(260, 80, 120, 40, "武器图鉴", color=CYAN),
        ]
        # 难度选择按钮
        self.difficulty_select_buttons = [
            Button(cx, 200, 220, 55, "简单", color=GREEN),
            Button(cx, 275, 220, 55, "普通", color=GOLD),
            Button(cx, 350, 220, 55, "困难", color=ORANGE),
            Button(cx, 425, 220, 55, "地狱", color=CRIMSON),
            Button(cx, 520, 200, 45, "返回", color=RED),
        ]
        # v2.20.1 设置页重构：音量改为拖动条（复用 HUD 那套 Slider），
        # 其余只留玩家真会调的项（画质/伤害数字/屏幕震动/Buff特效/控制方式），
        # 「外部图片」「日志记录」这类开发/排查项已移除。
        from ui_pkg.slider import Slider as _Slider
        # v2.20.2 版式重排：8 个选项 40 高 / 46 步进，从 236 起排到最后 558，
        # 「返回」单独落在 604——旧版最后一项压在 y=666、返回在 676，
        # 两块直接叠在一起（用户看到的"设置页错位"）。
        self.settings_buttons = [
            Button(cx, 236, 260, 40, "画质: 均衡", color=GRAY),
            Button(cx, 282, 260, 40, "伤害数字: 开", color=GRAY),
            Button(cx, 328, 260, 40, "屏幕震动: 开", color=GRAY),
            Button(cx, 374, 260, 40, "Buff特效: 开", color=GRAY),
            Button(cx, 420, 260, 40, "控制: 键控", color=GRAY),
            Button(cx, 466, 260, 40, "按键映射", color=BLUE),
            Button(cx, 512, 260, 40, "HUD布局", color=BLUE),
            Button(cx, 580, 260, 42, "返回", color=RED),
        ]
        self.settings_sliders = [
            _Slider(cx - 30, 126, 300, 26, 0.0, 100.0,
                    value=float(getattr(self.config, "sound_volume", 0.7)) * 100.0,
                    label="音效音量", step=1.0, fmt="%d%%",
                    on_change=self._on_sound_volume_slider),
            _Slider(cx - 30, 186, 300, 26, 0.0, 100.0,
                    value=float(getattr(self.config, "music_volume", 0.5)) * 100.0,
                    label="音乐音量", step=1.0, fmt="%d%%",
                    on_change=self._on_music_volume_slider),
        ]
        # 按键映射界面（v2.20.2：两个按钮改成标准 Button —— 手机端只有
        # 触摸事件、没有鼠标按下态，旧版手绘矩形 + mouse_pressed 判定在安卓上
        # 等于"没有返回按钮"，只能杀进程）
        self.keymap_selected = None
        self.keymap_await = None
        self.keymap_btns = [
            Button(cx - 110, 660, 210, 42, "恢复默认", color=(96, 84, 46)),
            Button(cx + 110, 660, 210, 42, "返回设置", color=BLUE),
        ]
        self.keymap_back_btn = self.keymap_btns[1]
        # ---------------- v2.21.0 继续游戏：多模式分槽存档列表 ----------------
        # 列表一次显示 4 条（手机 720 逻辑高够用），多了走上一页/下一页。
        self.save_page = 0
        self.save_rows_meta = []
        self.save_rows = []          # [(标题, 副标题, mode, [进入按钮, 导出按钮])]
        self.save_row_btns = []
        _row_y0, _row_h, _row_gap = 96, 86, 8
        for _i in range(4):
            _y = _row_y0 + _i * (_row_h + _row_gap)
            self.save_row_btns.append([
                Button(800, _y + 8, 100, 30, "进入", color=(60, 150, 90)),
                Button(770, _y + 48, 72, 28, "导出", color=(90, 110, 160)),
                Button(848, _y + 48, 64, 28, "删除", color=(150, 80, 80)),
            ])
            self.save_row_btns[-1][2].confirm_at = 0.0   # 删除的两段式确认计时
        self.save_nav_btns = [
            Button(500, 500, 100, 34, "上一页", color=GRAY),
            Button(680, 500, 100, 34, "下一页", color=GRAY),
        ]
        self.save_action_btns = [
            Button(370, 560, 170, 42, "导入存档", color=(70, 140, 170)),
            Button(555, 560, 170, 42, "批量导出", color=(120, 100, 170)),
            Button(740, 560, 170, 42, "返回", color=RED),
        ]
        self.save_toast = None       # {"text":..., "until":ts}
        self.save_busy_text = ""     # 导入/导出进行中的一行提示
        # v2.22.0：暂停菜单插入「保存」——任意模式都能手动存、自己起名字
        self.pause_buttons = [
            Button(cx, 170, 200, 50, "继续", color=GREEN),
            Button(cx, 235, 200, 50, "保存进度", color=(60, 140, 190)),
            Button(cx, 300, 200, 50, "符文", color=GOLD),
            Button(cx, 365, 200, 50, "技能树", color=BLUE),
            Button(cx, 430, 200, 50, "设置", color=GRAY),
            Button(cx, 495, 200, 50, "返回菜单", color=RED),
            Button(cx, 560, 200, 50, "开发者面板", color=(80, 180, 90)),
            # v2.5.8：P2 独立开发者面板（仅多人模式显示）
            Button(cx, 625, 200, 50, "P2开发者面板", color=(80, 140, 200)),
        ]
        # ---------------- v2.22.0 保存面板（命名 + 覆盖/另存） ----------------
        self.save_dialog_active = False
        self.save_dialog_text = ""
        self.save_dialog_slot = None      # 覆盖目标（None = 新档）
        self.save_dialog_focus = True
        self.save_dialog_rect = None      # 输入框矩形（逻辑坐标，绘制时写回）
        self.save_dialog_btns = [
            Button(cx - 118, 452, 210, 44, "保存", color=(60, 150, 90)),
            Button(cx + 118, 452, 210, 44, "另存为新档", color=(90, 110, 170)),
            Button(cx, 506, 210, 42, "取消", color=RED),
        ]
        self.current_save_slot = None     # 本局当前所属槽（继续游戏/保存后写入）
        self.current_save_name = None
        self.settings_from_pause = False  # 标记设置是否从暂停菜单进入
        # 符文查看界面状态
        self.rune_view_scroll = 0
        self.rune_selected = None  # 选中的符文类型(RuneType)，用于查看详情
        # 更新界面相关
        self.update_status_text = ""
        self.update_progress = 0.0
        self.update_back_btn = Button(640 - 100, 720 - 60, 200, 45, "返回菜单", color=DARK_RED)
        self.update_check_btn = Button(640 - 100, 300, 200, 50, "检查更新", color=GREEN)
        self.update_download_btn = Button(640 - 100, 370, 200, 50, "下载并更新", color=CYAN)
        # 更新说明界面
        self.update_notes_scroll = 0
        self.update_notes_version = None
        self.update_notes_text = "正在加载更新说明..."
        self.current_version_str = updater.get_current_version()
        logger.info("菜单按钮初始化完成")
        # v2.0.8：启动时自动检查更新（后台线程，不阻塞菜单）
        try:
            self._start_auto_update_check()
        except Exception:
            pass

    # ==================== v2.22.13 全球排行榜 ====================
    def global_rank_open(self):
        """进入全球榜。优先显示本地缓存，仅首次进入或手动刷新时联网下载。"""
        try:
            from config import GameState
            self.state = GameState.GLOBAL_RANK
        except Exception:
            pass
        self.gr_mode = getattr(self, "gr_mode", "TIMED") or "TIMED"
        if self.gr_mode not in ("TIMED", "ENDLESS"):
            self.gr_mode = "TIMED"
        self.gr_diff = getattr(self, "gr_diff", "全部") or "全部"
        self.gr_scroll = 0
        self.gr_detail_scroll = 0
        self.gr_selected = None
        self.gr_error = None
        self.gr_drag = None
        if not isinstance(getattr(self, "gr_cache", None), dict):
            self.gr_cache = {}
        key = self._gr_cache_key()
        if key in self.gr_cache:
            # 已有该“模式|难度”的榜单：直接上屏，不发起网络请求（避免进榜卡顿）
            self.gr_rows = self.gr_cache[key]
            self.gr_loading = False
            self.gr_loaded_diff = self.gr_diff
        else:
            self.gr_rows = None
            self.gr_loading = False
            self.gr_start_load(mode=self.gr_mode, diff=self.gr_diff, force=False)
        # 打开榜单时顺带把上次没传成功的离线成绩补传（后台线程，不卡界面）
        try:
            import leaderboard
            leaderboard.get_manager().flush_async()
        except Exception:
            pass

    def _gr_cache_key(self, mode=None, diff=None):
        return "%s|%s" % (mode or getattr(self, "gr_mode", "TIMED"),
                          diff or getattr(self, "gr_diff", "全部"))

    def gr_start_load(self, diff=None, mode=None, force=False):
        import threading
        import leaderboard
        if mode:
            self.gr_mode = mode if mode in ("TIMED", "ENDLESS") else "TIMED"
        if diff:
            self.gr_diff = diff
        key = self._gr_cache_key()
        if not force and key in getattr(self, "gr_cache", {}):
            self.gr_rows = self.gr_cache[key]
            self.gr_loading = False
            self.gr_error = None
            self.gr_loaded_diff = self.gr_diff
            return
        self.gr_loading = True
        self.gr_error = None
        self.gr_loaded_diff = self.gr_diff
        self.gr_req_id = int(getattr(self, "gr_req_id", 0) or 0) + 1
        req_id = self.gr_req_id
        req_mode, req_diff = self.gr_mode, self.gr_diff

        def _work():
            try:
                rows = leaderboard.get_manager().fetch_rankings(
                    mode=req_mode, difficulty=req_diff, limit=50)
            except Exception:
                rows = None
            # 快速切换模式/难度时，过期线程的结果不得覆盖当前界面
            if req_id != int(getattr(self, "gr_req_id", 0) or 0):
                return
            if rows is None:
                self.gr_error = "网络连接失败，可点右上角“刷新榜单”重试"
                self.gr_loading = False
                return
            self.gr_cache[key] = rows
            if self._gr_cache_key() == key:
                self.gr_rows = rows
                self.gr_error = None
            self.gr_loading = False

        threading.Thread(target=_work, name="gr-fetch", daemon=True).start()

    # ==================== v2.22.0 保存进度面板 ====================
    def open_save_dialog(self):
        """暂停里点「保存进度」：开命名输入框（默认名字 = 旧名字 / 模式+时间）"""
        try:
            from . import save_slots as _ss
            mode = _ss.mode_key_of_game(self)
            store = getattr(self, "save_store", None)
            _default = getattr(self, "current_save_name", None)
            if not _default and store is not None:
                try:
                    _default = store.suggest_name(mode, store.list())
                except Exception:
                    _default = None
            if not _default:
                _default = _ss.MODE_LABEL.get(mode, "存档")
            self.save_dialog_text = str(_default)
            self.save_dialog_slot = getattr(self, "current_save_slot", None)
            self.save_dialog_active = True
            self.save_dialog_focus = True
            try:
                pygame.key.start_text_input()
            except Exception:
                pass
            return True
        except Exception as e:
            try:
                self.logger.log_exception(e)
            except Exception:
                pass
            return False

    def close_save_dialog(self):
        self.save_dialog_active = False
        self.save_dialog_focus = False
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass

    def confirm_save_dialog(self, new_slot=False):
        """确认保存：new_slot=True 时永远新开一份，否则覆盖本局当前槽"""
        try:
            name = str(getattr(self, "save_dialog_text", "") or "").strip()
            if not name:
                name = "未命名存档"
            ok = self.save_game_state(
                name=name,
                slot_id=None if new_slot else getattr(self, "save_dialog_slot", None),
                new_slot=bool(new_slot))
            self.close_save_dialog()
            if ok:
                self.update_status_text = "已保存：%s" % name
                try:
                    self.save_toast = {"text": "已保存：%s\n%s" % (
                        name, getattr(self, "current_save_name", "") or ""), "until": time.time() + 4.0}
                except Exception:
                    pass
            else:
                self.update_status_text = "保存失败（当前不在对局中？）"
            return bool(ok)
        except Exception as e:
            try:
                self.logger.log_exception(e)
            except Exception:
                pass
            self.close_save_dialog()
            return False

    def _on_sound_volume_slider(self, v):
        # Slider 跑 0~100，配置里存 0~1
        try:
            self.config.sound_volume = max(0.0, min(1.0, float(v) / 100.0))
            self.assets.set_sound_volume(self.config.sound_volume)
        except Exception:
            pass

    def _on_music_volume_slider(self, v):
        try:
            self.config.music_volume = max(0.0, min(1.0, float(v) / 100.0))
            self.assets.set_music_volume(self.config.music_volume)
        except Exception:
            pass

    def sync_settings_sliders(self):
        """打开设置页时把滑块同步到当前配置（外部改动/热更新后不跳位）"""
        try:
            _sv = float(getattr(self.config, "sound_volume", 0.7))
            _mv = float(getattr(self.config, "music_volume", 0.5))
            if self.settings_sliders:
                self.settings_sliders[0].set_value(_sv * 100.0, notify=False)
                self.settings_sliders[1].set_value(_mv * 100.0, notify=False)
        except Exception:
            pass

    def _open_update_notes(self):
        """打开“更新说明”界面：先用本地内置说明，再后台拉取 GitHub 最新发布说明"""
        self.update_notes_scroll = 0
        self.update_notes_text = (
            f"当前版本: v{self.current_version_str}\n\n"
            "丧尸幸存者 Zombie Survivor - 俯视角僵尸生存射击游戏\n"
            "由 AI 开发维护。\n\n"
            "## 功能特色\n"
            "- 无尽生存：升级、选择技能、切换武器\n"
            "- 多模式：故事 / 无尽 / 限时；多难度：简单/普通/困难/地狱\n"
            "- 武器、技能、精英怪与 Boss、符文、Buff 系统\n"
            "- 触控与键鼠双支持，适配班班通等触控一体机\n"
            "- 内置 GitHub Release 热更新（检查/下载/应用/自动重启）\n\n"
            "## v2.5.6 更新内容\n"
            "- 修复：高速弹丸（AWM/加特林等）低帧率时穿过目标导致命中丢失（改为扫掠碰撞判定）\n"
            "- 修复：AWM 蓄力预瞄「未松开就发射」+「预瞄线卡死不消失」（按住预览、拖拽跟随、松开开火一次）\n"
            "- 新增：轨道炮同样支持按住预瞄、松开开火\n"
            "- 修复：多人模式可卡在升级选卡界面长期无敌（改为限时免伤 + 超时自动选卡）\n"
            "- 修复：PvPvE 敌方玩家位置/距离被持续暴露（改为脉冲式扫描，V 键可手动触发）\n"
            "- 修复：争分夺秒倒计时结束后进入结局页面（现在正确判定为挑战失败）\n"
            "- 平衡：多人争分夺秒每阵营时间由 300 秒改为 60 秒\n"
            "- 剧情：故事模式通关后加入结局抉择（疫苗救王某/向某/龙某），结局页补全统计并写入存档\n"
            "- 修复：多人故事模式双方都不显示 20 分钟倒计时与尸潮进度条\n"
            "- 修复：PC 端调整窗口大小后 HUD 与画面错位、极小/最小化窗口渲染异常\n"
            "- 修复：旧存档 achievements.coef_threshold 为空字符串导致每局结算崩溃\n"
            "\n"
            "## v1.0.4 更新内容\n"
            "- 新增：触控端疾跑按钮（按住疾跑，键鼠下仍为 Ctrl）\n"
            "- 平衡：削弱防爆套装（冲撞伤害、控制时长降低；肘击/冲刺体力消耗增加；对 Boss 控制效果减半）\n"
            "- 钩爪：Boss 现在只能被钩中产生僵直，无法拉回；修复拉力过强导致被勾物乱飞\n"
            "- 钩爪：拉回后目标进入长僵直，短时间内无法移动或攻击玩家\n"
            "- 修复：Buff 持续伤害与钩爪伤害击杀敌人后不触发死亡结算/不掉落/尸体残留的问题\n"
            "- 修复：击退尸潮后找不到奖励（奖励改走正常掉落管线，可拾取）\n"
            "- 启用：符文系统（此前初始化缺失导致掉落加成、再生等完全不生效）\n"
            "- 修复：武器图鉴缺失武器（补齐 机枪 / 榴弹发射器 / 等离子步枪 / 连狙，共 32 把）\n"
            "\n"
            "- 修复：检查更新成功后渲染 GitHub 更新日志时空行导致的崩溃（Text has zero width）\n"
            "- 修复：装备防爆套装后体力不共享、接近无限的问题（肘击消耗不再被抹掉）\n"
            "- 删除：触控端的聊天按钮\n"
            "- 优化：触控按钮单字扩充为清晰表达（射击/换武器/投掷）\n"
            "\n"
            "## v1.0.2 更新内容\n"
            "- 修复：手机端检查更新页面按钮布局（下载/返回按钮被挤出屏幕外）\n"
            "- 修复：更新说明界面文字无法手动滚动、自动滚走消失的问题\n"
            "- 统一：所有滚动文字界面采用图鉴 ScrollablePanel 实现（触控+鼠标+滚轮+边界+滚动条）\n"
            "- 修复：图鉴世界观分类按钮触控需点好几下才响应的问题\n"
            "- 排查：技能选择/轮盘/对话等弹出界面切换时的触控状态重置，防止按键卡死\n"
            "\n"
            "## v1.0.1 更新内容\n"
            "- 修复多指操控时按菜单返回后射击按钮卡死的问题\n"
            "- 修复菜单/开头音乐在新旧版本间反复切换的异常\n"
            "- 新增：设置中可开关游戏日志记录（写入日志文件）\n"
            "- 新增：游戏内“更新说明”界面\n"
            "- 扩展热更新支持资源文件更新\n"
            "- 新增更多 Mod 钩子\n"
            "- 补全缺失图像资源（程序化生成）\n"
            "\n"
            "（正在后台获取 GitHub 最新发布说明...）"
        )
        self.update_notes_version = None
        try:
            import threading
            def _load():
                ver, body = updater.fetch_release_notes()
                if ver and body:
                    self.update_notes_version = ver
                    self.update_notes_text = f"最新版本: v{ver}\n\n{body}"
                else:
                    self.update_notes_text = self.update_notes_text.replace(
                        "（正在后台获取 GitHub 最新发布说明...）",
                        "（未能联网获取最新发布说明，显示本地内置版本）")
            threading.Thread(target=_load, daemon=True).start()
        except Exception:
            pass

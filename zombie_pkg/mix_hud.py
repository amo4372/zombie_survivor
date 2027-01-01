# -*- coding: utf-8 -*-
"""HudMixin - 由 game.py 自动拆分，逻辑等价"""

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
                        self.hud_layout = {k: list(v)[:4] for k, v in _hl.items() if isinstance(v, (list, tuple)) and len(v) in (2, 3, 4)}
                    _p1 = data.get("mp_p1_layout", {})
                    if isinstance(_p1, dict):
                        self.mp_p1_layout = {k: list(v)[:4] for k, v in _p1.items() if isinstance(v, (list, tuple)) and len(v) in (2, 3, 4)}
                    _p2 = data.get("p2_hud_layout", {})
                    if isinstance(_p2, dict):
                        self.p2_hud_layout = {k: list(v)[:4] for k, v in _p2.items() if isinstance(v, (list, tuple)) and len(v) in (2, 3, 4)}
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

class HudMixin:
    def _setup_touch_controls(self):
        """触控按钮位置调整 - 重新布局避免重叠，三列两行"""
        # 移动摇杆 - 左下角
        self.joystick = VirtualJoystick(120, BASE_HEIGHT - 120, 70)
        # v2.12.0：瞄准与射击彻底分开。
        # 瞄准摇杆放在射击键左上方，只改朝向；射击键只负责开火。
        self.aim_button = AimButton(BASE_WIDTH - 620, BASE_HEIGHT - 250, 68)
        self.touch_buttons = {
            "shoot": TouchButton(BASE_WIDTH - 500, BASE_HEIGHT - 145, 52, "射击", RED),
            "pause": TouchButton(60, 55, 38, "II", GRAY),
            "sprint": TouchButton(210, BASE_HEIGHT - 130, 40, "疾跑", AMBER),
            # v2.2.0 争分夺秒：主动结算按钮（仅 TIMED 模式显示）
            "settle": TouchButton(BASE_WIDTH - 640, BASE_HEIGHT - 145, 52, "结算", GOLD),
        }
        # 技能切换按钮（右上列）
        self.skill_selector = SkillSelector(BASE_WIDTH - 220, BASE_HEIGHT - 320, 42)
        # 技能释放按钮（右下列）
        self.skill_caster = SkillCaster(BASE_WIDTH - 130, BASE_HEIGHT - 145, 52)
        # 投掷物切换按钮（中上列）
        self.throwable_switch_btn = TouchButton(BASE_WIDTH - 370, BASE_HEIGHT - 320, 42, "投掷", ORANGE)
        # 投掷物释放器（中下列，复用SkillCaster的瞄准逻辑）
        self.throwable_caster = SkillCaster(BASE_WIDTH - 310, BASE_HEIGHT - 145, 48)
        # v2.9.16：格挡摇杆做成真正的 VirtualJoystick 控件，纳入 HUD 布局体系
        from ui_pkg import BlockStick
        from zombie_pkg.mix_block import BLOCK_STICK_X, BLOCK_STICK_Y, BLOCK_STICK_R
        # 独立持有：不进 touch_buttons，避免被通用按钮循环 handle_touch 抢绑手指
        self.block_stick = BlockStick(BLOCK_STICK_X, BLOCK_STICK_Y, BLOCK_STICK_R)
        # v2.22.0：单机也装配「乘坐 / 取消」（乘坐多人局才有意义，取消长按预瞄随时有用）
        _ex = self.make_extra_buttons(1, 0, 0, compress=False)
        self.board_btn = _ex["board"]
        self.cancel_btn = _ex["cancel"]
        # 触控模式下显示按钮，键盘模式下隐藏
        self.throwable_caster.visible = (self.config.control_mode == ControlMode.TOUCH or getattr(self, 'is_android', False))
        # 投掷物选择系统
        self.throwable_types = ["incendiary", "smoke", "cluster", "emp", "mine"]
        self.throwable_names = {"incendiary": "燃烧弹", "smoke": "烟雾弹",
                                "cluster": "集束炸弹", "emp": "EMP脉冲弹",
                                "mine": "反步兵地雷"}
        self.throwable_colors = {"incendiary": (255, 100, 0), "smoke": (160, 160, 160),
                                 "cluster": (255, 165, 0), "emp": (0, 200, 255),
                                 "mine": (196, 214, 170)}
        self.selected_throwable = "incendiary"  # 当前选中的投掷物
        # Q键投掷物状态
        self.key_q_press_start = 0
        self.key_q_held = False
        self.q_aim_started = False
        self.key_q_long_threshold = 0.3  # 长按阈值，与G键一致
        self.throwable_max_dist = 450  # 投掷物最大距离
        # v2.2.0 争分夺秒结算按钮仅 TIMED 模式显示
        _settle_btn = self.touch_buttons.get("settle")
        if _settle_btn is not None:
            _settle_btn.visible = (getattr(self.config.game_mode, 'name', '') == "TIMED")
        self._apply_hud_layout()
        logger.info("触控控件初始化完成")

    def _apply_hud_layout(self):
        """应用用户自定义的HUD按钮布局（config.hud_layout: {name: [x, y]} 逻辑坐标）"""
        self._apply_layout_to(self.config.hud_layout or {})

    def _apply_layout_to(self, layout):
        """把布局字典应用到 P1 触控控件"""
        lay = layout or {}
        if not lay:
            return
        def _set(ctrl, key):
            if ctrl is not None and key in lay:
                try:
                    ctrl.base_x = int(lay[key][0])
                    ctrl.base_y = int(lay[key][1])
                    if len(lay[key]) >= 3:
                        ctrl.size_scale = max(0.5, min(2.0, float(lay[key][2])))
                    if len(lay[key]) >= 4:
                        ctrl.alpha = max(40, min(255, int(lay[key][3])))
                except (TypeError, IndexError, ValueError):
                    pass
        _set(self.joystick, "joystick")
        _set(self.aim_button, "aim")
        _set(self.touch_buttons.get("shoot"), "shoot")
        _set(self.touch_buttons.get("pause"), "pause")
        _set(self.touch_buttons.get("sprint"), "sprint")
        _set(self.skill_selector, "skill_selector")
        _set(self.skill_caster, "skill_caster")
        _set(self.throwable_switch_btn, "throwable_switch")
        _set(self.throwable_caster, "throwable_caster")
        _set(getattr(self, "board_btn", None), "board")
        _set(getattr(self, "cancel_btn", None), "cancel")
        # v2.12.1：不再强制拆分布局。玩家可以在 HUD 编辑器里把瞄准摇杆
        # 和射击按钮放到任意位置（包括重新叠在一起），这里不做任何迁移。

    def _hud_edit_exit_restore(self):
        """v2.22.5：退出 HUD 编辑器后把控件恢复成"本局真实人数"的形态

        编辑器里为了改 P3/P4 会临时按 3/4 人档位重建整套控件，
        不还原的话回到游戏会出现"一人局却是四宫格按钮"的错位。
        v2.22.11：同时清除全屏编辑画布标记与拓扑档位，避免退出后仍按
        编辑器拓扑/全屏坐标布局（这是"保存返回后像被重置"的原因之一）。
        """
        try:
            self.hud_edit_fullscreen = False
            self.hud_edit_slot = 0
            self.hud_edit_active = False
            self.hud_edit_topology = 0
            self._hud_edit_min_slots = 0
            if self.is_multiplayer_active():
                self._setup_multiplayer_controls()
            else:
                self._setup_touch_controls()
                self._apply_hud_layout()
            self.hud_edit_dirty = False
            self.hud_edit_drag = None
        except Exception:
            pass

    def _fullscreen_control_dict(self):
        """一套完整 1280x720 全屏默认控件（HUD 编辑器 P1-P4 共用的设计画布）。"""
        from ui import (VirtualJoystick, BlockStick, AimButton,
                        TouchButton, SkillSelector, SkillCaster)
        from config import BASE_WIDTH, BASE_HEIGHT, RED, GRAY, AMBER, ORANGE
        _c = {
            "joystick": VirtualJoystick(120, BASE_HEIGHT - 120, 70),
            "aim": AimButton(BASE_WIDTH - 620, BASE_HEIGHT - 250, 68),
            "shoot": TouchButton(BASE_WIDTH - 500, BASE_HEIGHT - 145, 52, "射击", RED),
            "pause": TouchButton(60, 55, 38, "II", GRAY),
            "sprint": TouchButton(210, BASE_HEIGHT - 130, 40, "疾跑", AMBER),
            "skill_selector": SkillSelector(1060, BASE_HEIGHT - 320, 42),
            "skill_caster": SkillCaster(1150, BASE_HEIGHT - 145, 52),
            "throwable_switch": TouchButton(910, BASE_HEIGHT - 320, 42, "投掷", ORANGE),
            "throwable_caster": SkillCaster(970, BASE_HEIGHT - 145, 48),
        }
        try:
            _ex = self.make_extra_buttons(0, 0, 0, compress=False)
            _c["board"] = _ex.get("board")
            _c["cancel"] = _ex.get("cancel")
        except Exception:
            _c["board"] = None
            _c["cancel"] = None
        return _c

    def _build_editor_single_controls(self):
        """HUD 编辑器「单机 / P1 全屏画布」使用的一套 1280x720 默认控件。

        与 _setup_touch_controls 的默认坐标保持一致；编辑器可在此基础上拖动，
        保存时归一化。返回后由调用方决定是否套用已保存布局。
        """
        _c = self._fullscreen_control_dict()
        self.joystick = _c.get("joystick")
        self.aim_button = _c.get("aim")
        if self.touch_buttons is None:
            self.touch_buttons = {}
        self.touch_buttons["shoot"] = _c.get("shoot")
        self.touch_buttons["pause"] = _c.get("pause")
        self.touch_buttons["sprint"] = _c.get("sprint")
        self.skill_selector = _c.get("skill_selector")
        self.skill_caster = _c.get("skill_caster")
        self.throwable_switch_btn = _c.get("throwable_switch")
        self.throwable_caster = _c.get("throwable_caster")
        self.board_btn = _c.get("board")
        self.cancel_btn = _c.get("cancel")
        try:
            from zombie_pkg.mix_block import BLOCK_STICK_X, BLOCK_STICK_Y, BLOCK_STICK_R
            if getattr(self, "block_stick", None) is None:
                from ui import BlockStick
                self.block_stick = BlockStick(BLOCK_STICK_X, BLOCK_STICK_Y, BLOCK_STICK_R)
        except Exception:
            pass

    def _save_hud_layout(self, target="单机"):
        """保存触控布局。

        v2.22.11：P1-P4 统一保存为「全屏 1280x720 归一化布局」到
        config.slot_hud_layouts[str(slot)]，与当前是 2 人还是 3/4 人分屏彻底解耦。
        旧实现按 local_human_count() 分键，在 2 人拓扑里编辑 P3/P4 时字典构建后
        没有任何分支写入（静默丢弃），切回后又只读 mp_p1/p2 旧键，表现为
        "刚保存、回来就重置"。单机页签仍存绝对逻辑坐标 hud_layout。
        """
        from config import BASE_WIDTH, BASE_HEIGHT
        _slot_i = 0
        if isinstance(target, str) and target.startswith("P") and target[1:].isdigit():
            _slot_i = int(target[1:])

        if _slot_i >= 1:
            # ---- P1-P4：归一化全屏布局（编辑器画布固定 1280x720，fit=1）----
            try:
                layout = self.slot_canonical_layout_from_controls(_slot_i, fit=1.0)
            except Exception:
                layout = {}
            if not layout:
                logger.warning(f"HUD布局保存失败：P{_slot_i} 无可保存控件")
                return
            _all = dict(getattr(self.config, "slot_hud_layouts", {}) or {})
            _all[str(_slot_i)] = layout
            self.config.slot_hud_layouts = _all
            # 兼容旧读取路径：P1/P2 同步一份全屏绝对坐标到旧键（仅兜底）
            try:
                _legacy = {k: [int(round(v[0] * BASE_WIDTH)), int(round(v[1] * BASE_HEIGHT)),
                               v[2], v[3]] for k, v in layout.items()}
                if _slot_i == 1:
                    self.config.mp_p1_layout = _legacy
                elif _slot_i == 2:
                    self.config.p2_hud_layout = _legacy
            except Exception:
                pass
            self.config.save()
            logger.info(f"HUD布局已保存(P{_slot_i},归一化全屏): {len(layout)} 个控件")
            return

        # ---- 单机：绝对逻辑坐标，同时镜像为 P1 归一化存档 ----
        layout = {}
        def _put(ctrl, key):
            if ctrl is not None:
                layout[key] = [int(ctrl.base_x), int(ctrl.base_y),
                               round(float(getattr(ctrl, "size_scale", 1.0) or 1.0), 2),
                               int(getattr(ctrl, "alpha", 255) or 255)]
        _put(self.joystick, "joystick")
        _put(self.aim_button, "aim")
        _put(self.touch_buttons.get("shoot"), "shoot")
        _put(self.touch_buttons.get("pause"), "pause")
        _put(self.touch_buttons.get("sprint"), "sprint")
        _put(self.skill_selector, "skill_selector")
        _put(self.skill_caster, "skill_caster")
        _put(self.throwable_switch_btn, "throwable_switch")
        _put(self.throwable_caster, "throwable_caster")
        _put(getattr(self, "board_btn", None), "board")
        _put(getattr(self, "cancel_btn", None), "cancel")
        self.config.hud_layout = layout
        try:
            _canon = {}
            for _k, _v in layout.items():
                _canon[_k] = [round(_v[0] / BASE_WIDTH, 4), round(_v[1] / BASE_HEIGHT, 4),
                              _v[2], _v[3]]
            _all = dict(getattr(self.config, "slot_hud_layouts", {}) or {})
            _all["1"] = _canon
            self.config.slot_hud_layouts = _all
        except Exception:
            pass
        self.config.save()
        logger.info(f"HUD布局已保存(单机): {len(layout)} 个控件")

    def _reset_hud_layout(self, target="单机"):
        """重置 HUD 布局为默认。

        v2.22.11：P1-P4 清归一化槽位键（并清旧拓扑键），随后按当前编辑器
        全屏画布重建；单机清 hud_layout 与 P1 镜像。
        """
        _slot_i = 0
        if isinstance(target, str) and target.startswith("P") and target[1:].isdigit():
            _slot_i = int(target[1:])
        if _slot_i >= 1:
            _all = dict(getattr(self.config, "slot_hud_layouts", {}) or {})
            _all.pop(str(_slot_i), None)
            self.config.slot_hud_layouts = _all
            if _slot_i == 1:
                self.config.mp_p1_layout = {}
            elif _slot_i == 2:
                self.config.p2_hud_layout = {}
            self.config.save()
            try:
                if getattr(self, "hud_edit_active", False):
                    self._hud_edit_enter_fullscreen(_slot_i)
                else:
                    self._setup_multiplayer_controls()
            except Exception:
                self._setup_multiplayer_controls()
            logger.info(f"P{_slot_i} HUD布局已重置为默认")
            return
        self.config.hud_layout = {}
        _all = dict(getattr(self.config, "slot_hud_layouts", {}) or {})
        _all.pop("1", None)
        self.config.slot_hud_layouts = _all
        self.config.save()
        if getattr(self, "hud_edit_active", False):
            self._build_editor_single_controls()
        else:
            self._setup_touch_controls()
        logger.info("HUD布局已重置为默认")

    # ===== 多人模式：P2 控件与玩家 =====
    def _reset_touch_controls(self):
        """重置所有触控控件状态（状态切换时调用，防止摇杆卡死）"""
        try:
            if hasattr(self, 'joystick') and self.joystick:
                self.joystick.active = False
                self.joystick.touch_id = None
                self.joystick.knob_x = self.joystick.base_x
                self.joystick.knob_y = self.joystick.base_y
                self.joystick.value_x = 0
                self.joystick.value_y = 0
        except Exception:
            pass
        try:
            if hasattr(self, 'aim_button') and self.aim_button:
                self.aim_button.pressed = False
                self.aim_button.touch_id = None
                self.aim_button.just_pressed = False
                self.aim_button.just_released = False
        except Exception:
            pass
        try:
            if hasattr(self, 'skill_selector') and self.skill_selector:
                self.skill_selector.pressed = False
                self.skill_selector.touch_id = None
        except Exception:
            pass
        try:
            if hasattr(self, 'throwable_caster') and self.throwable_caster:
                self.throwable_caster.is_aiming = False
        except Exception:
            pass
        try:
            if hasattr(self, 'skill_tree_renderer') and self.skill_tree_renderer:
                self.skill_tree_renderer._dragging = False
        except Exception:
            pass

    def _synthesize_touch_ups(self):
        """状态切换时，为仍按住的触摸手指合成 up 事件，防止控件被留在按下态。"""
        for fid in list(self._active_touch_ids):
            pos = self._active_touch_pos.get(fid, (0, 0))
            self.touch_events.append({"type": "up", "pos": pos, "id": fid})
        self._active_touch_ids.clear()
        self._active_touch_pos.clear()
        self._active_touch_last.clear()

    def _reset_touch_state(self):
        """强制重置所有触控控件状态，防止游戏状态切换后摇杆/攻击/按钮卡死。

        关键：多指操控时（如一只手移动、一只手攻击）按下菜单键返回暂停，
        仍按住的攻击/摇杆手指的 up 事件在状态切换后不再被 _update_playing 消费，
        因此必须完整清掉所有控件的按下/射击/绑定状态，否则回到游戏后
        攻击摇杆会持续处于 is_shooting 状态（射击按钮卡死）。
        """
        # 虚拟摇杆
        if hasattr(self, 'joystick') and self.joystick:
            if hasattr(self.joystick, 'reset'):
                self.joystick.reset()
            else:
                self.joystick.active = False
                self.joystick.touch_id = None
                self.joystick.knob_x = self.joystick.base_x
                self.joystick.knob_y = self.joystick.base_y
                self.joystick.value_x = 0
                self.joystick.value_y = 0
        # 重置所有触控按钮的 pressed / 绑定手指 / 长按状态
        if hasattr(self, 'touch_buttons'):
            for btn in self.touch_buttons.values():
                for _a in ('pressed', 'was_pressed', 'just_released', 'just_pressed', 'is_long_press'):
                    if hasattr(btn, _a):
                        setattr(btn, _a, False)
                if hasattr(btn, 'touch_id'):
                    btn.touch_id = None
        # v2.9.16：格挡摇杆 knob 回中（独立控件，不在 touch_buttons 循环里）
        try:
            _bs = getattr(self, 'block_stick', None)
            if _bs is not None:
                _bs.knob_x, _bs.knob_y = _bs.base_x, _bs.base_y
        except Exception:
            pass
        # 重置攻击摇杆 / 技能施法器 / 投掷物施法器 / 技能选择器
        # 必须清掉 active / is_shooting / is_aiming / touch_id / knob 偏移，才能彻底解除卡死
        for attr in ['aim_button', 'skill_caster', 'throwable_caster', 'skill_selector']:
            obj = getattr(self, attr, None)
            if not obj:
                continue
            for _a in ('active', 'pressed', 'is_shooting', 'is_aiming', 'was_pressed',
                       'just_released', 'just_pressed', 'wheel_active', 'is_long_press',
                       'should_open_wheel'):
                if hasattr(obj, _a):
                    setattr(obj, _a, False)
            if hasattr(obj, 'touch_id'):
                obj.touch_id = None
            if hasattr(obj, 'knob_offset_x'):
                obj.knob_offset_x = 0
            if hasattr(obj, 'knob_offset_y'):
                obj.knob_offset_y = 0
        # 技能轮盘 / 武器轮盘：关闭活动状态
        for _w in (getattr(self, 'skill_wheel', None), getattr(self, 'weapon_wheel', None)):
            if _w and hasattr(_w, 'active'):
                _w.active = False
        # v2.2.6：同屏双人 P2 控件同样全量重置（P2 升级选卡/暂停/任何页面转换
        # 都要重置按钮，防止 P2 射击/摇杆残留按下态导致按钮卡死——此前只重置了 P1 控件）
        if hasattr(self, 'p2_controls') and self.p2_controls:
            for _name, _obj in self.p2_controls.items():
                for _a in ('active', 'pressed', 'is_shooting', 'is_aiming', 'was_pressed',
                           'just_released', 'just_pressed', 'wheel_active', 'is_long_press',
                           'should_open_wheel', 'was_aiming_on_release'):
                    if hasattr(_obj, _a):
                        setattr(_obj, _a, False)
                if hasattr(_obj, 'touch_id'):
                    _obj.touch_id = None
                if hasattr(_obj, 'knob_offset_x'):
                    _obj.knob_offset_x = 0
                if hasattr(_obj, 'knob_offset_y'):
                    _obj.knob_offset_y = 0
            if hasattr(self, '_p2_finger_ids'):
                self._p2_finger_ids.clear()
        # 注意：这里不清空 touch_events，状态切换时合成的 up 交由各控件消费；
        # 由于上面已把 touch_id 全部置空，残留的合成 up 会被控件安全忽略。

    def _reset_touch_state_for(self, tag):
        """v2.2.6：同屏双人 per-player 升级暂停不切全局状态（state 保持 PLAYING），
        状态切换重置不会触发——这里在暂停瞬间重置对应玩家的触控控件，
        防止升级玩家（P1/P2）射击/摇杆残留按下态导致按钮卡死。"""
        _tag_u = str(tag or "P1").upper()
        if _tag_u in ("P2", "P3", "P4"):
            # v2.22.6：P3/P4 复用 P2 那套控件/手指集合，通过 _slot_alias
            # 临时换到对应槽位后重置；旧版 P3/P4 会穿透到 P1 重置，误清 P1
            # 摇杆与全局手指表。
            try:
                _idx = int(_tag_u.lstrip("P") or "2")
            except Exception:
                _idx = 2

            def _reset_p2_like():
                if hasattr(self, 'p2_controls') and self.p2_controls:
                    for _obj in self.p2_controls.values():
                        for _a in ('active', 'pressed', 'is_shooting', 'is_aiming', 'was_pressed',
                                   'just_released', 'just_pressed', 'wheel_active', 'is_long_press',
                                   'should_open_wheel', 'was_aiming_on_release'):
                            if hasattr(_obj, _a):
                                setattr(_obj, _a, False)
                        if hasattr(_obj, 'touch_id'):
                            _obj.touch_id = None
                        if hasattr(_obj, 'knob_offset_x'):
                            _obj.knob_offset_x = 0
                        if hasattr(_obj, 'knob_offset_y'):
                            _obj.knob_offset_y = 0
                if hasattr(self, '_p2_finger_ids'):
                    self._p2_finger_ids.clear()

            if _idx == 2:
                _reset_p2_like()
            else:
                try:
                    with self._slot_alias(_idx):
                        _reset_p2_like()
                except Exception:
                    _reset_p2_like()
            return
        # P1：重置 P1 全部触控控件
        if hasattr(self, 'joystick') and self.joystick:
            if hasattr(self.joystick, 'reset'):
                try:
                    self.joystick.reset()
                except Exception:
                    pass
            self.joystick.active = False
            self.joystick.touch_id = None
            if hasattr(self.joystick, 'knob_x'):
                self.joystick.knob_x = self.joystick.base_x
                self.joystick.knob_y = self.joystick.base_y
            if hasattr(self.joystick, 'value_x'):
                self.joystick.value_x = 0
                self.joystick.value_y = 0
        if hasattr(self, 'touch_buttons'):
            for btn in self.touch_buttons.values():
                for _a in ('pressed', 'was_pressed', 'just_released', 'just_pressed', 'is_long_press'):
                    if hasattr(btn, _a):
                        setattr(btn, _a, False)
                if hasattr(btn, 'touch_id'):
                    btn.touch_id = None
        for attr in ('aim_button', 'skill_caster', 'throwable_caster', 'skill_selector'):
            obj = getattr(self, attr, None)
            if not obj:
                continue
            for _a in ('active', 'pressed', 'is_shooting', 'is_aiming', 'was_pressed',
                       'just_released', 'just_pressed', 'wheel_active', 'is_long_press',
                       'should_open_wheel'):
                if hasattr(obj, _a):
                    setattr(obj, _a, False)
            if hasattr(obj, 'touch_id'):
                obj.touch_id = None
            if hasattr(obj, 'knob_offset_x'):
                obj.knob_offset_x = 0
            if hasattr(obj, 'knob_offset_y'):
                obj.knob_offset_y = 0
        for _w in (getattr(self, 'skill_wheel', None), getattr(self, 'weapon_wheel', None)):
            if _w and hasattr(_w, 'active'):
                _w.active = False
        if hasattr(self, '_active_touch_ids'):
            self._active_touch_ids.clear()
            self._active_touch_pos.clear()
            self._active_touch_last.clear()

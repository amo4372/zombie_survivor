# -*- coding: utf-8 -*-
"""MultiplayerMixin - 由 game.py 自动拆分，逻辑等价"""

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
from zombie_pkg.grenade_math import flight_velocity, clamp_to_range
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

class MultiplayerMixin:
    def _setup_multiplayer_controls(self):
        """同屏 1-4 人：为每个槽位装配一套完整触控控件（v2.22.0 扩到 P1-P4）

        * 2 人：完全沿用 v2.21.0 的左右半屏坐标（玩家已习惯，不改动）
        * 3/4 人：每人 640x360 象限，用一套压缩过、互不重叠的规范布局
        * 每人都多一个「乘坐」和一个「取消」按钮（HUD 编辑器里也能拖）
        """
        _n = self.local_human_count()
        _compress = (_n >= 3)
        if not _compress:
            # ---------- 2 人：P1 左半屏（沿用旧坐标） ----------
            self.joystick = VirtualJoystick(130, BASE_HEIGHT - 120, 70)
            self.aim_button = AimButton(600, BASE_HEIGHT - 250, 68)
            self.touch_buttons["shoot"] = TouchButton(500, BASE_HEIGHT - 150, 52, "射击", RED)
            self.touch_buttons["pause"] = TouchButton(60, 55, 38, "II", GRAY)
            self.touch_buttons["sprint"] = TouchButton(220, BASE_HEIGHT - 135, 40, "疾跑", AMBER)
            self.skill_selector = SkillSelector(490, BASE_HEIGHT - 340, 42)
            self.skill_caster = SkillCaster(590, BASE_HEIGHT - 100, 52)
            self.throwable_switch_btn = TouchButton(370, BASE_HEIGHT - 340, 42, "投掷", ORANGE)
            self.throwable_caster = SkillCaster(415, BASE_HEIGHT - 120, 48)
        else:
            # ---------- 3/4 人：P1 在左上象限 ----------
            # 布局原则：**四宫格中间必须空出来**（玩家本体就在象限正中心，
            # 旧坐标把「投掷/手雷」摆在正中间，一开局人物被按钮埋住）
            _r = self.slot_view_rect_logical(1)
            self.joystick = VirtualJoystick(_r[0] + 105, _r[1] + 265, 54)
            self.aim_button = AimButton(_r[0] + 520, _r[1] + 185, 50)
            self.touch_buttons["shoot"] = TouchButton(_r[0] + 590, _r[1] + 300, 42, "射击", RED)
            self.touch_buttons["pause"] = TouchButton(_r[0] + 40, _r[1] + 30, 28, "II", GRAY)
            self.touch_buttons["sprint"] = TouchButton(_r[0] + 205, _r[1] + 255, 32, "疾跑", AMBER)
            self.skill_selector = SkillSelector(_r[0] + 120, _r[1] + 100, 32)
            self.skill_caster = SkillCaster(_r[0] + 450, _r[1] + 305, 40)
            self.throwable_switch_btn = TouchButton(_r[0] + 250, _r[1] + 50, 30, "投掷", ORANGE)
            self.throwable_caster = SkillCaster(_r[0] + 300, _r[1] + 320, 36)
        # v2.22.0：P1 的「乘坐 / 取消」（坐标在各自半屏/象限内）
        _ex1 = self.make_extra_buttons(1, *self.player_view_rect(1)[:2], compress=_compress)
        self.board_btn = _ex1["board"]
        self.cancel_btn = _ex1["cancel"]

        # ---------- 其他槽位（P2..P4） ----------
        _min_edit = int(getattr(self, "_hud_edit_min_slots", 0) or 0)
        for _i in (2, 3, 4):
            _pl = self.player_of_slot(_i)
            # v2.22.1：HUD 编辑器要能进 P3/P4 的布局页 —— 该槽位暂时没人时
            # 用 P1 当占位，只为把「属于那一格」的控件摆出来供拖动
            if _pl is None and _min_edit >= _i:
                # v2.22.5：从主菜单进 HUD 编辑器时连 self.player 都还没有 ——
                # 用一个空壳占位，只为把「属于那一格」的控件建出来供拖动
                _pl = self.player or getattr(self, "_hud_edit_placeholder", None)
                if _pl is None:
                    class _HudPh(object):
                        x = 0.0
                        y = 0.0
                        alive = True
                        weapons = []
                        hp = 100
                        max_hp = 100
                        team_id = 0
                    _pl = _HudPh()
                    self._hud_edit_placeholder = _pl
            if _pl is None or (_i > _n and _min_edit < _i):
                if _i == 2:
                    # P2 槽位总是保留（旧代码到处直接读 p2_controls）
                    setattr(self, "p%d_controls" % _i, None)
                else:
                    setattr(self, "p%d_controls" % _i, None)
                continue
            _r = self.slot_view_rect_logical(_i)
            _ctl = self._build_slot_controls(_r, _compress)
            setattr(self, "p%d_controls" % _i, _ctl)
            # 该槽位的技能/投掷默认选择
            _bag = self._slot_state_bag(_i)
            try:
                _sts = self._get_unlocked_skills_for(_pl) or []
                _bag["p2_selected_skill"] = _sts[0] if _sts else None
            except Exception:
                _bag["p2_selected_skill"] = None

        # 兼容旧代码：p2_selected_* / key_u_* 这些直接挂在 self 上的状态
        self.p2_selected_skill = None
        self.p2_selected_throwable = "incendiary"
        self.p2_fire_held = False
        self._p2_finger_ids = set()
        self.key_u_press_start = 0
        self.key_u_held = False
        self.u_aim_started = False
        self.key_u_long_threshold = 0.4
        try:
            if self.player2 is not None:
                _cl = self.controls_of_slot(2) or {}
                if _cl:
                    self.p2_selected_skill = self._slot_state_bag(2).get("p2_selected_skill")
        except Exception:
            pass

        # ---------- 布局还原 ----------
        # v2.22.11：HUD 最高权威 = 每槽位的归一化全屏布局 slot_hud_layouts[str(i)]，
        # 由游戏按当前视口映射（2 人半屏 / 3-4 人象限 / 自定义窗口），与拓扑解耦。
        # 没有归一化存档时：3/4 人沿用刚建好的象限规范默认（先 fit），
        # 2 人沿用旧的 mp_p1_layout / p2_hud_layout 绝对坐标兜底。
        if _compress:
            for _i in (1, 2, 3, 4):
                if self.player_of_slot(_i) is None:
                    continue
                self.fit_slot_controls(_i, self.slot_view_rect_logical(_i))
                if not self.apply_slot_canonical_layout(_i):
                    # 旧版拓扑专属存档已在 v4 迁移时丢弃；这里仅作运行期兜底
                    self.apply_slot_layout(_i, getattr(self.config, "slot_hud_layouts", {}).get(str(_i)))
        else:
            # 2 人：先放旧绝对坐标（若有），再让归一化存档完全覆盖
            if getattr(self.config, 'mp_p1_layout', None):
                self._apply_layout_to(self.config.mp_p1_layout)
            _lay2 = getattr(self.config, 'p2_hud_layout', None) or {}
            if _lay2:
                self.apply_slot_layout(2, _lay2)
            for _i in (1, 2):
                if self.player_of_slot(_i) is None and _i == 2:
                    continue
                self.apply_slot_canonical_layout(_i)
        logger.info("同屏多人控件初始化完成（%d 人）" % _n)

    def _build_slot_controls(self, rect, compress):
        """按视口矩形给某个槽位建一整套控件（P2/P3/P4 同构）"""
        ox, oy = rect[0], rect[1]
        if not compress:
            # 2 人右半屏：v2.21.0 原坐标（+640 偏移）
            _c = {
                "joystick": VirtualJoystick(ox + 130, oy + BASE_HEIGHT - 120, 70),
                "aim": AimButton(ox + 600, oy + BASE_HEIGHT - 250, 68),
                "shoot": TouchButton(ox + 500, oy + BASE_HEIGHT - 150, 52, "射击", RED),
                "pause": TouchButton(ox + 60, oy + 55, 38, "II", GRAY),
                "sprint": TouchButton(ox + 220, oy + BASE_HEIGHT - 135, 40, "疾跑", AMBER),
                "skill_selector": SkillSelector(ox + 490, oy + BASE_HEIGHT - 340, 42),
                "skill_caster": SkillCaster(ox + 580, oy + BASE_HEIGHT - 100, 52),
                "throwable_switch": TouchButton(ox + 370, oy + BASE_HEIGHT - 340, 42, "投掷", ORANGE),
                "throwable_caster": SkillCaster(ox + 415, oy + BASE_HEIGHT - 120, 48),
            }
        else:
            # 象限布局：中间（玩家本体所在）留空，控件贴四条边
            # v2.22.11：触控按钮整体略放大（原半径偏小，四屏同屏时不好按）
            _c = {
                "joystick": VirtualJoystick(ox + 105, oy + 262, 61),
                "aim": AimButton(ox + 520, oy + 183, 57),
                "shoot": TouchButton(ox + 588, oy + 298, 47, "射击", RED),
                "pause": TouchButton(ox + 40, oy + 30, 32, "II", GRAY),
                "sprint": TouchButton(ox + 205, oy + 253, 36, "疾跑", AMBER),
                "skill_selector": SkillSelector(ox + 120, oy + 100, 36),
                "skill_caster": SkillCaster(ox + 448, oy + 303, 45),
                "throwable_switch": TouchButton(ox + 250, oy + 50, 34, "投掷", ORANGE),
                "throwable_caster": SkillCaster(ox + 300, oy + 318, 40),
            }
        _c.update(self.make_extra_buttons(0, ox, oy, compress=compress))
        return _c

    def apply_slot_layout(self, idx, layout):
        """把保存过的 HUD 布局应用到某槽位（坐标/尺寸/透明度）"""
        if not layout:
            return
        _keys = ("joystick", "aim", "shoot", "pause", "sprint", "skill_selector",
                 "skill_caster", "throwable_switch", "throwable_caster", "board", "cancel")
        for _k in _keys:
            _c = self.control_of_slot(idx, _k)
            if _c is None or _k not in layout:
                continue
            try:
                _v = layout[_k]
                _c.base_x = int(_v[0])
                _c.base_y = int(_v[1])
                if len(_v) >= 3:
                    _c.size_scale = max(0.5, min(2.0, float(_v[2])))
                if len(_v) >= 4:
                    _c.alpha = max(40, min(255, int(_v[3])))
                # v2.22.0：象限布局下夹回自己的象限（保存时的窗口尺寸可能和现在不同）
                if self.local_human_count() >= 3:
                    self._clamp_control(_c, self.player_view_rect(idx))
            except (TypeError, IndexError, ValueError):
                pass

    def _update_player2(self, dt):
        """更新第二位玩家：移动/射击/技能/投掷/拾取（同屏键控或网络输入）"""
        p2 = self.player2
        if not p2 or not getattr(p2, "alive", True):
            # v2.22.8：倒地（可爬行/濒死）时不能直接 return——否则摇杆的抬手 up
            # 事件永远不被消费，手指松开后摇杆仍卡在 active，表现为"老摇杆卡死"。
            # 这里只做触摸排空 + 爬行位移（Player.update 内部按阶段限速/清零），
            # 跳过射击/技能等战斗逻辑。
            if p2 is not None and getattr(p2, "downed", False) \
                    and not getattr(p2, "permanently_dead", False):
                try:
                    _slot = self.slot_of_player(p2) or 2
                    _dx = _dy = 0.0
                    if self.config.control_mode == ControlMode.TOUCH and self.p2_controls:
                        for _tev in self.touch_events:
                            if _tev["type"] == "down":
                                if self.touch_in_slot(_slot, _tev["pos"]):
                                    self._p2_finger_ids.add(_tev["id"])
                            elif _tev["type"] == "up":
                                self._p2_finger_ids.discard(_tev["id"])
                        _joy = self.p2_controls.get("joystick") if isinstance(self.p2_controls, dict) else None
                        if _joy is not None:
                            _joy.handle_touch(self.touch_events, self.scale, self._p2_finger_ids)
                            if getattr(_joy, "active", False):
                                _dx, _dy = _joy.get_direction()
                        try:
                            for _c in self.p2_controls.values():
                                _tid = getattr(_c, "touch_id", None)
                                if _tid is not None:
                                    self._p2_finger_ids.add(_tid)
                        except Exception:
                            pass
                    p2.update(dt, _dx, _dy, p2.facing_angle, self.world)
                except Exception:
                    pass
            return
        # v2.5.7 修复：预瞄释放标记每帧重置（此前长按后残留 True，
        #   导致之后的短按也被当成"拖拽预瞄释放"，方向/距离全是上一次的旧值）
        self._p2_cast_aimed = False
        self._p2_cast_angle = 0.0
        self._p2_cast_ratio = 1.0
        # ===== 输入来源 =====
        # v2.22.0：本槽位号（P3/P4 复用时由 _slot_alias 换过别名，读到的就是自己）
        _slot = self.slot_of_player(p2) or 2
        _slot_label = "P%d" % _slot
        # 触控模式：先把触摸事件分发给本槽位控件（2 人=右半屏 / 4 人=各自象限）
        if self.config.control_mode == ControlMode.TOUCH and self.p2_controls:
            for _tev in self.touch_events:
                if _tev["type"] == "down":
                    if self.touch_in_slot(_slot, _tev["pos"]):
                        self._p2_finger_ids.add(_tev["id"])
                elif _tev["type"] == "up":
                    self._p2_finger_ids.discard(_tev["id"])
            # v2.5.5 打断绳索 QTE：P2 被勾期间右半屏任意"按下"登记为待判定单击点（世界坐标）
            try:
                if p2.grappled and p2.qte_window > 0 and p2.qte_break_tap is None:
                    for _e2 in self.touch_events:
                        if _e2.get("type") == "down" and self.touch_in_slot(_slot, _e2.get("pos", (0, 0))):
                            _sx, _sy = _e2["pos"]
                            # v2.9.39：QTE 打断点也是"屏幕 → 世界"，必须走本帧 zoom 变换
                            # （旧版直接 camera2.x + 屏差/scale，镜头一缩放就点不到绳索）
                            p2.qte_break_tap = self.screen_to_world(_sx, _sy, p2)
                            break
            except Exception:
                pass
            self.p2_controls["joystick"].handle_touch(self.touch_events, self.scale, self._p2_finger_ids)
            self.p2_controls["aim"].handle_touch(self.touch_events, self.scale)
            for name in ("shoot", "sprint", "skill_selector", "skill_caster", "throwable_switch", "throwable_caster"):
                if self.p2_controls.get(name) is not None:
                    self.p2_controls[name].handle_touch(self.touch_events, self.scale)
            # v2.22.6：兜底——任何本槽位控件已经认领的 touch_id 都必须留在
            # 持久手指集合里。否则一旦按下当帧的几何归属判定因缩放/旋转偏差
            # 漏登记，手指停住不动时摇杆下一帧就会被"手指丢失"逻辑复位，
            # 表现为 P2 摇杆卡顿、突然划不动。
            try:
                for _c in self.p2_controls.values():
                    _tid = getattr(_c, "touch_id", None)
                    if _tid is not None:
                        self._p2_finger_ids.add(_tid)
            except Exception:
                pass
            # v2.22.0：乘坐 / 取消（每个槽位一套按钮）
            self._handle_slot_action_buttons(_slot, self.touch_events)
        if getattr(self, "_no_slot_keyboard", False):
            # P3/P4 不做键控（4 人共用一个键盘没法玩），只响应触控
            mx, my, shoot, skill, throw, sprint = 0, 0, False, False, False, False
        else:
            mx, my, shoot, skill, throw, sprint = self._get_p2_local_input()
        # v2.15.3：P2 键控点按锁存（KEYDOWN 极短或掉帧时 get_pressed 采不到）
        if float(getattr(self, '_p2_key_shoot_latch', 0.0)) > 0:
            shoot = True
            self._p2_key_shoot_latch = max(0.0, float(self._p2_key_shoot_latch) - float(dt))
        # P2 键控技能 U 长按：预瞄瞄准（照 G 键模板）
        # v2.5.6：key_u_* 用 getattr 兜底（P2 控件未初始化时不应崩溃）
        if (self.config.control_mode != ControlMode.TOUCH
                and getattr(self, 'key_u_held', False) and self.p2_controls):
            hold_t = time.time() - getattr(self, 'key_u_press_start', 0)
            c2 = self.p2_controls
            _c2x, _c2y, _ = self.view_params_for(p2)
            c2["skill_caster"].set_player_pos(p2.x, p2.y, _c2x, _c2y)
            c2["skill_caster"].set_max_distance(self._get_skill_max_distance(self.p2_selected_skill or SkillType.GRENADE))
            # v2.2.9 P2 投掷预瞄：同样以 P2 位置/视口填充（修复渲染点不在 P2 上）
            try:
                c2["throwable_caster"].set_player_pos(p2.x, p2.y, _c2x, _c2y)
                c2["throwable_caster"].set_max_distance(getattr(self, 'throwable_max_dist', 450))
            except Exception:
                pass
            if not getattr(self, 'u_aim_started', False) and hold_t >= getattr(self, 'key_u_long_threshold', 0.4):
                self.u_aim_started = True
                c2["skill_caster"].is_aiming = True
            # v2.2.6：P2 钩爪瞄准锁定圈更新（键控 U 长按）
            # v2.6.4 修复：仅在选择了钩爪技能时才更新锁定圈
            # v2.8.7：装备防爆套装后钩爪即可用，不再要求选中 GRAPPLE_PULL 技能卡
            if self._p2_grapple_available(p2):
                self._update_p2_grapple_lock(p2, bool(self.u_aim_started))
            else:
                rg = p2.riot_gear
                rg.grapple_aiming = False
                if not rg.grapple_active:
                    rg.grapple_locked_target = None
            if getattr(self, 'u_aim_started', False):
                aim_ang = math.radians(self._p2_auto_aim_angle(p2))
                c2["skill_caster"].set_aim_angle(aim_ang)
                c2["skill_caster"].set_distance_ratio(1.0)
        # 触控模式：P2 控件输入（右半屏）
        if self.config.control_mode == ControlMode.TOUCH and self.p2_controls:
            joystick2 = self.p2_controls["joystick"]
            if joystick2.active:
                dx, dy = joystick2.get_direction()
                if dx or dy:
                    mx, my = dx, dy
            aim2 = self.p2_controls["aim"]
            # v2.12.0：开火只由射击按钮决定；瞄准摇杆只负责朝向。
            _sb2 = self.p2_controls.get("shoot")
            if _sb2 and (getattr(_sb2, 'pressed', False) or getattr(_sb2, 'just_pressed', False)):
                self._p2_shoot_latch = 0.12
            else:
                self._p2_shoot_latch = max(0.0, float(getattr(self, '_p2_shoot_latch', 0.0)) - float(dt))
            if _sb2 and (getattr(_sb2, 'pressed', False)
                         or float(getattr(self, '_p2_shoot_latch', 0.0)) > 0):
                shoot = True
            if aim2.is_aiming:
                pass
            if self.p2_controls["sprint"].pressed:
                sprint = True
            # 填充 P2 技能释放控件数据（长按/拖拽预瞄用）
            c2sc = self.p2_controls["skill_caster"]
            _c2x, _c2y, _ = self.view_params_for(p2)
            c2sc.set_player_pos(p2.x, p2.y, _c2x, _c2y)
            c2sc.set_max_distance(self._get_skill_max_distance(self.p2_selected_skill or SkillType.GRENADE))
            # v2.2.9 P2 投掷预瞄：以 P2 位置/视口填充（修复渲染点不在 P2 上）
            try:
                c2tc = self.p2_controls["throwable_caster"]
                c2tc.set_player_pos(p2.x, p2.y, _c2x, _c2y)
                c2tc.set_max_distance(getattr(self, 'throwable_max_dist', 450))
            except Exception:
                pass
            # v2.2.6/11：P2 钩爪瞄准锁定圈更新（触控长按，锚点跟随瞄准移动）
            # v2.6.4 修复：仅在选择了钩爪技能时才更新锁定圈
            # v2.8.7：同上，套装已装备也算钩爪可用
            if self._p2_grapple_available(p2):
                self._update_p2_grapple_lock(p2, bool(c2sc.is_aiming), caster=c2sc)
            else:
                # 钩爪不可用时清除瞄准状态
                rg = p2.riot_gear
                rg.grapple_aiming = False
                if not rg.grapple_active:
                    rg.grapple_locked_target = None
            if self.p2_controls["skill_caster"].just_released:
                skill = True
                # 触控长按/拖拽预瞄状态（handle_touch 会在 up 时重置 is_aiming）
                self._p2_cast_aimed = self.p2_controls["skill_caster"].was_aiming_on_release
                self._p2_cast_angle = self.p2_controls["skill_caster"].angle
                self._p2_cast_ratio = self.p2_controls["skill_caster"].distance_ratio
            if self.p2_controls["throwable_caster"].just_released:
                throw = True
            # v2.2.9 P2 投掷切换（触控投掷切换按钮）：仅在有库存的类型间轮换
            if self.p2_controls["throwable_switch"].just_released:
                self._cycle_p2_throwable(p2)
            # P2 技能切换（短按）
            if self.p2_controls["skill_selector"].just_released:
                sts = self._get_unlocked_skills_for(p2)
                if sts:
                    if self.p2_selected_skill not in sts:
                        self.p2_selected_skill = sts[0]
                    else:
                        idx = sts.index(self.p2_selected_skill)
                        self.p2_selected_skill = sts[(idx + 1) % len(sts)]
                    skill_obj = p2.skill_tree.get_skill(self.p2_selected_skill)
                    self.floating_texts.append(FloatingText(
                        p2.x, p2.y - 40,
                        f"{_slot_label}技能: {skill_obj.name if skill_obj else '空'}", color=GOLD, lifetime=1.5))
        # ===== 瞄准角度：触控摇杆 / 最近敌人 / 保持原朝向 =====
        angle = p2.facing_angle
        if self.config.control_mode == ControlMode.TOUCH and self.p2_controls:
            a2 = self.p2_controls["aim"]
            # v2.12.0：只有瞄准摇杆能改朝向；不拖摇杆时保持原朝向，
            # 不再自动扭头对准最近僵尸（那会让"朝向"脱离玩家操作）。
            p2.facing_locked = True
            if a2.active and (a2.knob_offset_x or a2.knob_offset_y):
                angle = math.degrees(math.atan2(a2.knob_offset_y, a2.knob_offset_x))
            try:
                p2.update_aim_state(a2.active, dt)
            except Exception:
                pass
        else:
            angle = self._p2_auto_aim_angle(p2)
        # ===== 移动 =====
        _veh2 = getattr(p2, 'vehicle', None)
        if _veh2 is not None and _veh2.alive:
            # v2.2.0 P2 载具并行：载具移动/撞击接管玩家移动
            _veh2.update(dt)
            _veh2.move(mx, my, dt, self.world.clamp_position, world=self.world)
            p2.x, p2.y = _veh2.x, _veh2.y
            try:
                _hits = _veh2.ram_enemies(self.enemies, self.damage_numbers, self.particles)
                # v2.9.9：P2 载具撞击敌方玩家
                try:
                    _ovt2 = getattr(_veh2, 'owner_team', None)
                    if _ovt2 is None:
                        _ovt2 = getattr(p2, 'team_id', None)
                    _veh2.ram_targets(self.enemies, self.damage_numbers,
                                      self.particles,
                                      players=[_x for _x in (self.player, p2)
                                               if _x is not None],
                                      owner_team=_ovt2)
                except Exception:
                    pass
                for _e in _hits:
                    if not getattr(_e, 'alive', False):
                        self._on_enemy_death(_e)
            except Exception:
                pass
            p2.update(dt, 0, 0, angle, self.world, sprinting=False)
        # v2.2.6：P2 载具打爆检测独立分支（原嵌套在 alive 块内，dead 后永远进不去 → CD 不触发）
        elif _veh2 is not None and not _veh2.alive:
            self._vehicle_destroyed_for(p2)
            p2.update(dt, 0, 0, angle, self.world, sprinting=False)
        elif mx != 0 or my != 0:
            # v2.5.1 P2 阵营载具乘客：位置由载具同步，禁用位移
            if getattr(p2, 'riding_vehicle', None) is not None and \
                    getattr(p2.riding_vehicle, 'alive', False):
                p2.update(dt, 0, 0, angle, self.world, sprinting=False)
            else:
                # v2.2.10 修复：P2 钩爪自我拉拽期间禁用玩家额外位移（拉回独占位移）
                try:
                    if getattr(p2, 'riot_gear', None) is not None and \
                            getattr(p2.riot_gear, 'grapple_state', None) == "self_pull":
                        mx, my = 0.0, 0.0
                except Exception:
                    pass
                # v2.19.4：只有 P2 自己那发在飞时清零位移（旧版全局单槽
                # 会被 P1 的弹误判，P2 被钉在原地）
                if self.missile_of(p2) is not None:
                    mx, my = 0.0, 0.0
                p2.update(dt, mx, my, angle, self.world, sprinting=sprint)
        else:
            p2.update(dt, 0, 0, angle, self.world, sprinting=sprint)
        p2.facing_angle = angle
        # v2.5.7 过热倾泻统一更新（P2 此前计时器永不递减 → 永久过热）
        try:
            self._update_overdrive(p2, dt)
            self._update_plasma_overload(p2, dt)
        except Exception:
            pass
        # ===== 射击 =====
        # v2.5.6：P2 蓄力预瞄武器（AWM/轨道炮）——按住蓄力（显示预瞄线，角度随摇杆实时更新），
        # 松开才开火一次（与 P1 完全一致；修掉"按下即开火"与"预瞄线卡死"）
        _p2_saved = getattr(p2, "_awm_saved", None)
        _p2_fire_angle = None
        _p2_charge_blocked = False
        try:
            _p2_w_charge = p2.get_current_weapon() if (_veh2 is None or not _veh2.alive) else None
        except Exception:
            _p2_w_charge = None
        if (_p2_w_charge is not None and getattr(_p2_w_charge, "hold_charge", False)
                and self.config.control_mode != ControlMode.TOUCH):
            if shoot:
                p2._awm_saved = math.radians(angle)   # 蓄力中：记录（实时更新）预瞄角
                _p2_charge_blocked = True
                # v2.9.14：P2 也走与 P1 相同的「散布收敛」，否则 P2
                # 屏幕上没有扇形、子弹也永远用基础散布。
                import time as _t2
                if getattr(p2, "_charge_start_t", None) is None:
                    p2._charge_start_t = _t2.time()
                _ct = max(0.0, _t2.time() - p2._charge_start_t)
                _full = float(getattr(_p2_w_charge, "charge_full_time", 1.2) or 1.2)
                _ratio = max(0.0, min(1.0, _ct / _full))
                _mx = float(getattr(_p2_w_charge, "charge_spread_max", 0.30) or 0.30)
                _mn = float(getattr(_p2_w_charge, "charge_spread_min", 0.0) or 0.0)
                p2._charge_spread = _mx + (_mn - _mx) * _ratio
                p2._charge_ratio = _ratio
            elif _p2_saved is not None:
                _p2_fire_angle = _p2_saved             # 松开：按蓄力角开火一次
                _cs2 = getattr(p2, "_charge_spread", None)
                p2._fire_spread = (float(_cs2) if _cs2 is not None else None)
                p2._awm_saved = None
                p2._charge_start_t = None
        elif _p2_saved is not None:
            p2._awm_saved = None                       # 已切换到非蓄力武器 → 清理残留预瞄
            p2._charge_start_t = None
        if getattr(p2, "_awm_saved", None) is None:
            p2._charge_spread = None
            p2._charge_ratio = 0.0
        _p2_shoot_now = bool(shoot) and not _p2_charge_blocked
        # v2.22.11：本槽位自己的巡航弹在飞时，射击键改为「主动引爆」，
        # 不再同时开主武器（P1 早在 mix_playing 做了同样抑制；P3/P4 复用本段）。
        if _p2_shoot_now and self.missile_of(p2) is not None:
            _p2_shoot_now = False
            _p2_fire_angle = None
        # v2.9.13：P2 装备防爆套装后，射击键改为盾牌肘击，且**不能射击**。
        # 旧版 P2 完全没走这条分支，举着盾还能突突突。
        _p2_riot = getattr(p2, "riot_gear", None)
        _p2_shield_on = bool(_p2_riot and getattr(_p2_riot, "equipped", False))
        if _p2_shield_on and _p2_shoot_now and p2.can_act():
            try:
                if _p2_riot.can_bash():
                    self._perform_bash(math.degrees(math.radians(angle)), player=p2)
            except Exception:
                pass
        if not _p2_shield_on and (_p2_shoot_now or _p2_fire_angle is not None) and p2.can_act():
            _p2_angle = _p2_fire_angle if _p2_fire_angle is not None else math.radians(angle)
            if _veh2 is not None and _veh2.alive and _veh2.can_shoot:
                # v2.2.0 P2 载具开火
                _projs = _veh2.fire(
                    p2.x, p2.y, _p2_angle,
                    p2.damage_mult * p2.buff_manager.get_damage_mult() * p2.damage_multiplier)
                self.projectiles.extend(_projs)
                if _projs:
                    self.assets.play_sound_random(["shoot_pistol", "shoot_smg"])
            elif _veh2 is None or not _veh2.alive:
                weapon = p2.get_current_weapon()
                # v2.5.7 过热倾泻：无限弹药（此前只有 P1 有）
                if getattr(p2, 'overdrive_timer', 0) > 0 and hasattr(weapon, 'current_ammo') \
                        and weapon.current_ammo != "∞":
                    weapon.current_ammo = min(weapon.max_ammo, weapon.current_ammo + 1)
                if weapon.can_fire():
                    projs = weapon.fire(
                        p2.x, p2.y, _p2_angle,
                        p2.damage_mult * p2.buff_manager.get_damage_mult() * p2.damage_multiplier,
                        p2.speed_mult, player=p2)
                    self.projectiles.extend(projs)
                    # v2.9.36：P2 近战武器没有投射物，weapon.fire 只置
                    # melee_attack_triggered；旧版这里从不消费 → P2 拿刀完全打不到人。
                    if getattr(weapon, "melee_attack_triggered", False):
                        weapon.melee_attack_triggered = False
                        self._p2_melee_strike(p2, weapon, _p2_angle)
                    # v2.9.15：本次射击已消费收敛散布，立刻清空避免影响下一发
                    if _p2_fire_angle is not None:
                        p2._fire_spread = None
                    self.assets.play_sound_random(["shoot_pistol", "melee_swing"])
        # ===== 技能 =====
        # v2.5.7 修复：同屏键控模式下 P2 技能统一由"松开 U 键"触发
        #   （此前按住 U 的第一帧就走了短按释放 → 长按预瞄方向/距离完全用不上）
        _kb_skill_blocked = (self.multiplayer_mode == "same_screen"
                             and self.config.control_mode != ControlMode.TOUCH)
        if skill and not _kb_skill_blocked:
            st = self.p2_selected_skill
            if st is None:
                sts = self._get_unlocked_skills_for(p2)
                if sts:
                    st = sts[0]
            if st:
                # v2.2.3 P2 载具存活时长按技能 → 退出载具
                # v2.5.7 修复：只有当前技能为「载具召唤」时长按才退出载具；其它技能照常释放
                _veh2x = getattr(p2, 'vehicle', None)
                _p2_veh_skill = (st == SkillType.VEHICLE_SUMMON)
                if _veh2x is not None and _veh2x.alive and _p2_veh_skill:
                    if getattr(self, '_p2_cast_aimed', False):
                        self._exit_vehicle(p2)
                    else:
                        self.floating_texts.append(FloatingText(
                            p2.x, p2.y - 50, "长按技能按钮退出载具", (160, 160, 160), 1.2))
                elif getattr(p2, 'riding_vehicle', None) is not None and _p2_veh_skill:
                    # v2.5.1 P2 乘客：长按技能按钮下车
                    if getattr(self, '_p2_cast_aimed', False):
                        self._exit_vehicle(p2)
                    else:
                        self.floating_texts.append(FloatingText(
                            p2.x, p2.y - 50, "长按技能按钮下车", (160, 160, 160), 1.2))
                elif self._find_board_candidate(p2) is not None and self.is_multiplayer_active():
                    # v2.5.1 P2 附近有同阵营载具：按下技能按钮上车
                    _bc2 = self._find_board_candidate(p2)
                    if _bc2 is not None:
                        self._board_vehicle(p2, _bc2)
                elif getattr(self, '_p2_cast_aimed', False):
                    # 触控长按/拖拽预瞄释放（方向+距离）
                    self._use_skill_p2_aimed(st, getattr(self, '_p2_cast_angle', p2.facing_angle),
                                             getattr(self, '_p2_cast_ratio', 1.0))
                else:
                    self._use_skill_p2(st)
        # ===== 投掷 =====
        if throw:
            self._throw_p2()
        # ===== 拾取 =====
        self._pickup_for_player(p2)
        # ===== v2.5.10 P2 按钮 CD 遮罩完整同步（射击换弹/武器冷却/技能CD/投掷CD） =====
        try:
            if self.config.control_mode == ControlMode.TOUCH and self.p2_controls:
                # P2 技能按钮 CD
                _c2 = self.p2_controls.get("skill_caster")
                if _c2 is not None:
                    _sel2 = self.p2_selected_skill
                    if _sel2 and _sel2 in p2.active_skills:
                        _c2.set_cooldown(p2.active_skills[_sel2])
                    else:
                        _c2.set_cooldown(0)
                # P2 射击按钮：换弹遮罩 + 武器发射冷却遮罩（与 P1 一致）
                _p2_shoot_btn = self.p2_controls.get("shoot")
                _p2_weapon = p2.get_current_weapon()
                if _p2_shoot_btn and _p2_weapon:
                    if _p2_weapon.is_reloading:
                        _p2_shoot_btn.is_reloading = True
                        _p2_shoot_btn.reload_progress = 1.0 - (_p2_weapon.reload_timer / _p2_weapon.reload_time) if _p2_weapon.reload_time > 0 else 0
                    else:
                        _p2_shoot_btn.is_reloading = False
                        # 武器自身发射冷却也显示
                        if hasattr(_p2_weapon, 'cooldown_timer') and _p2_weapon.cooldown_timer > 0 and _p2_weapon.fire_rate > 0:
                            _p2_shoot_btn.cooldown = _p2_weapon.cooldown_timer
                            _p2_shoot_btn.max_cooldown = _p2_weapon.fire_rate
                        else:
                            _p2_shoot_btn.cooldown = 0
                # P2 投掷按钮 CD
                _p2_throw_btn = self.p2_controls.get("throwable_caster")
                if _p2_throw_btn is not None:
                    _p2_throw_cd = getattr(p2, 'throwable_cooldown', 0)
                    _p2_throw_max = getattr(p2, 'throwable_max_cooldown', 0)
                    if _p2_throw_cd > 0 and _p2_throw_max > 0:
                        _p2_throw_btn.set_cooldown(_p2_throw_cd)
                    else:
                        _p2_throw_btn.set_cooldown(0)
        except Exception:
            pass
        # v2.2.7：P2 死神镰刀换弹期间同样触发圆形横扫（与 P1 一致）
        try:
            _cw2 = p2.get_current_weapon()
            if getattr(_cw2, "is_scythe", False) and _cw2.is_reloading:
                self._update_scythe_sweep(_cw2, dt, player=p2)
        except Exception:
            pass
        # ===== 受击数字/死亡 =====
        # v2.0.9 修复：遍历后必须清空事件列表（此前未清空导致持续累积、大伤害时严重卡顿）
        for dmg, dtype in getattr(p2, 'buff_damage_events', []):
            if dmg > 0:
                self.damage_numbers.append(DamageNumber(
                    p2.x + random.uniform(-15, 15), p2.y - 20, dmg, damage_type=dtype))
        p2.buff_damage_events = []

    def _p2_auto_aim_angle(self, p2):
        """P2 自动瞄准：朝向最近敌人 / 可勾取玩家

        v2.7.1：改为委托通用实现 auto_aim_angle_for（敌人 + 玩家）。
        此前只看敌人 —— P1 就站在面前也锁不上，这正是「P2 不能自动锁定 P1」的原因。
        """
        return self.auto_aim_angle_for(p2)

    def _update_ai_companion(self, p, dt):
        """3/4 号玩家（同屏 N 人补位）：自动作战——找最近敌人移动射击
        （AI 队友玩法），拾取地面道具"""
        if not p or not getattr(p, "alive", True):
            return
        mx = my = 0.0
        shoot = False
        # 自动作战（AI 队友）
        best = None
        best_d = 1e9
        for e in self.enemies:
            if not getattr(e, 'alive', True):
                continue
            d = (e.x - p.x) ** 2 + (e.y - p.y) ** 2
            if d < best_d:
                best_d = d
                best = e
        if best is not None:
            dx, dy = best.x - p.x, best.y - p.y
            dist = math.hypot(dx, dy)
            if dist > 1e-4:
                p.facing_angle = math.degrees(math.atan2(dy, dx))
            # 保持中距离游走：太近后退、太远靠近
            _vx, _vy = 0.0, 0.0
            if dist > 260:
                _vx, _vy = dx / dist, dy / dist
            elif dist < 140:
                _vx, _vy = -dx / dist, -dy / dist
            else:
                _vx, _vy = -dy / dist, dx / dist  # 侧向环绕
            p.update(dt, _vx, _vy, p.facing_angle, self.world)
            if p.can_act():
                _w = p.get_current_weapon()
                if _w and _w.can_fire():
                    self.projectiles.extend(_w.fire(
                        p.x, p.y, math.radians(p.facing_angle),
                        p.damage_mult * p.buff_manager.get_damage_mult() * p.damage_multiplier,
                        p.speed_mult, player=p))
        else:
            p.update(dt, 0, 0, p.facing_angle, self.world)
        self._pickup_for_player(p)

    def _use_skill_p2(self, skill_type):
        # v2.9.12：格挡期间禁止释放技能
        _bp = getattr(self, 'player2', None)
        if _bp is not None and getattr(_bp, 'block', None) is not None \
                and _bp.block.blocks_attack:
            return False
        """玩家2使用技能（P2 精简实现，覆盖常用主动技与传说专属技）"""
        p2 = self.player2
        if not p2:
            return
        # v2.22.8：被模仿者偷走的技能禁止释放（P2/P3/P4 共用此入口）
        try:
            if self._skill_seal_block_cast(p2, skill_type):
                return
        except Exception:
            pass
        # v2.2.7：未解锁技能不允许施放（P2 不再默认解锁手雷）
        try:
            if skill_type not in self._get_unlocked_skills_for(p2):
                self.floating_texts.append(FloatingText(
                    p2.x, p2.y - 40, "技能未解锁", color=GRAY, lifetime=1.0))
                return
        except Exception:
            pass
        if skill_type in p2.active_skills:
            self.floating_texts.append(FloatingText(p2.x, p2.y - 40, "冷却中...", color=GRAY, lifetime=1.0))
            return
        # v2.15.4：持续施法中只锁当前技能本身
        if self._channel_blocked(p2, skill_type):
            return
        # v2.5.7：P2 冷却同样走统一表（与 P1 一致）
        cd = get_skill_cooldown(skill_type, p2.cooldown_mult)
        # v2.7.0 无畏冲锋：冷却按等级递减；冲锋中禁止再次施放
        if skill_type == SkillType.FEARLESS_CHARGE:
            if getattr(p2, 'fearless_charge_active', False):
                self.floating_texts.append(FloatingText(p2.x, p2.y - 50, "正在冲锋!", color=GRAY, lifetime=1.0))
                return
            _fc = p2.skill_tree.get_skill(SkillType.FEARLESS_CHARGE)
            cd = get_fearless_charge_cooldown(_fc.current_level if _fc else 1, p2.cooldown_mult)
        # 简易执行
        ok = False
        if skill_type == SkillType.DASH:
            # v2.10.9：P2 冲刺改走与 P1 完全相同的实现（含墙体碰撞/无敌帧/粒子），
            # 旧版是硬编码 120 像素瞬移，会直接穿墙进掩体。
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_dash())
            except Exception:
                ok = False
        elif skill_type == SkillType.GRENADE:
            ok = True
            self._spawn_grenade(p2.x, p2.y, p2.facing_angle, p2)
        # v2.7.0：冲击波技能已移除
        elif skill_type == SkillType.VEHICLE_SUMMON:
            # v2.2.0 P2 载具召唤（与 P1 并行）
            # v2.5.7 修复：原来 cd 被写成 12.0（覆盖了 60s 载具冷却）→ 与 P1 统一为 60s
            ok = self._p2_skill_vehicle_summon()
        elif skill_type == SkillType.ICE_NOVA:
            # v2.20.0：P2 冰霜新星改走与 P1 完全相同的实现。
            # 旧版这里只遍历 self.enemies → 对敌阵营玩家既无伤害也无冻结，
            # 这就是"P2 冰霜新星打不到敌方玩家"的根因。
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_ice_nova())
            except Exception:
                ok = False
        elif skill_type == SkillType.BLACK_HOLE:
            # v2.20.0：P2 黑洞短按 = 沿朝向射引力小球（与 P1 同规则）
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_black_hole_launch())
            except Exception:
                ok = False
        elif skill_type == SkillType.CHAIN_LIGHTNING:
            # v2.20.0：P2 连锁闪电（含对敌阵营玩家的伤害/眩晕）
            _ang = math.radians(float(getattr(p2, "facing_angle", 0.0) or 0.0))
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_chain_lightning(_ang))
            except Exception:
                ok = False
        elif skill_type == SkillType.BULWARK:
            _ang = math.radians(float(getattr(p2, "facing_angle", 0.0) or 0.0))
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_bulwark(angle=_ang))
            except Exception:
                ok = False
        elif skill_type == SkillType.ARTILLERY:
            _ang = math.radians(float(getattr(p2, "facing_angle", 0.0) or 0.0))
            actual_dist = self._get_skill_max_distance(SkillType.ARTILLERY) * 0.75
            tx = p2.x + math.cos(_ang) * actual_dist
            ty = p2.y + math.sin(_ang) * actual_dist
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_artillery((tx, ty)))
            except Exception:
                ok = False
        elif skill_type == SkillType.SUICIDE_DRONE:
            _ang = math.radians(float(getattr(p2, "facing_angle", 0.0) or 0.0))
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_suicide_drone(angle=_ang, distance_ratio=0.9))
            except Exception:
                ok = False
        elif skill_type == SkillType.GUIDED_ROCKET:
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_guided_rocket())
            except Exception:
                ok = False
        elif skill_type == SkillType.SCYTHE_DANCE:
            ok = self._skill_p2_scythe_dance(p2)
        elif skill_type == SkillType.MINIGUN_OVERDRIVE:
            # v2.5.7：时长/倍率按等级（P1 同规则）
            _odlv = self._legendary_skill_level(SkillType.MINIGUN_OVERDRIVE, p2)
            p2.overdrive_timer = {1: 3.0, 2: 4.0, 3: 5.0, 4: 6.0, 5: 8.0}.get(_odlv, 5.0)
            p2.overdrive_mult = {1: 2.5, 2: 3.0, 3: 3.5, 4: 4.0, 5: 4.5}.get(_odlv, 3.0)
            p2.overdrive_burn = (_odlv >= 4)
            ok = True
        elif skill_type == SkillType.RAILGUN_ANNIHILATION:
            ok = True
            dmg = 300 * p2.damage_multiplier
            proj = Projectile(p2.x, p2.y, math.cos(math.radians(p2.facing_angle)) * 3,
                              math.sin(math.radians(p2.facing_angle)) * 3, dmg, 1200, (140, 200, 245), 15,
                              pierce=99, explosive=True, explosion_radius=90,
                              is_laser=True, laser_width=50, laser_duration=0.85)
            self.projectiles.append(proj)
        elif skill_type == SkillType.RIOT_GEAR:
            # v2.14.0：P2 与 P1 共用同一套即时装卸逻辑；长按/短按都只切换一次。
            try:
                with self.acting_as(p2):
                    ok = bool(self._toggle_riot_gear_skill())
            except Exception:
                ok = False
        elif skill_type == SkillType.FEARLESS_CHARGE:
            # v2.7.0：P2 无畏冲锋（与 P1 同规则：未装备则强制装备并重置套装CD）
            ok = self._skill_fearless_charge(p2)
        elif skill_type == SkillType.GRAPPLE_PULL:
            # v2.7.2：短按钩爪此前完全没有分支，直接落到
            # "该技能暂不支持双人" —— 这是 P2 钩爪在实机上失效的主因。
            # 短按 = 自动瞄准方向 + 满距离，与 P1 短按同规则（走共用核心）。
            _aa = self.auto_aim_angle_for(p2) if hasattr(self, 'auto_aim_angle_for') else p2.facing_angle
            return self._use_skill_p2_aimed(skill_type, math.radians(_aa), 1.0)
        else:
            # v2.7.1 全技能平等：不再提示"暂不支持双人"。
            # P1 的执行器以 self.player 为操作对象，临时切换上下文即可让 P2
            # 复用同一套完整实现（黑洞/连锁闪电/狂暴/幻影打击/医疗舱/空袭…全部可用）。
            try:
                with self.acting_as(p2):
                    ok = bool(self._execute_skill(skill_type))
            except Exception:
                ok = False
            if not ok:
                self.floating_texts.append(FloatingText(
                    p2.x, p2.y - 40, "技能释放失败", color=GRAY, lifetime=1.2))
                return
        if ok:
            # 防爆套装的冷却由装备自身在卸下时计时，不写技能表（否则会立刻锁 30s）
            # v2.15.3：持续型技能施法期间不进CD，效果结束后结算（含 P2）
            if skill_type in self.SUSTAINED_SKILLS:
                self._begin_channel(p2, skill_type, cd)
            elif skill_type != SkillType.RIOT_GEAR:
                p2.active_skills[skill_type] = cd
            self.floating_texts.append(FloatingText(p2.x, p2.y - 45, "技能释放!", color=GOLD, lifetime=1.5))

    # v2.7.0：盾牌肘击技能已从技能池移除（肘击保留为防爆套装自带机制）

    def _use_skill_p2_aimed(self, skill_type, angle, distance_ratio=1.0):
        """P2 带瞄准方向/距离的技能释放（触控长按拖拽/键控长按）"""
        p2 = self.player2
        if not p2:
            return False
        if not p2.can_act():
            return False
        # v2.22.8：被模仿者偷走的技能禁止释放（长按瞄准入口）
        try:
            if self._skill_seal_block_cast(p2, skill_type):
                return False
        except Exception:
            pass
        if skill_type in p2.active_skills:
            self.floating_texts.append(FloatingText(p2.x, p2.y - 40, "冷却中...", color=GRAY, lifetime=1.0))
            return False
        # v2.15.4：持续施法中只锁当前技能本身
        if self._channel_blocked(p2, skill_type):
            return False
        cd = get_skill_cooldown(skill_type, p2.cooldown_mult)
        ok = False
        if skill_type == SkillType.GRENADE:
            actual_dist = self._get_skill_max_distance(SkillType.GRENADE) * max(0.1, distance_ratio)
            tx = p2.x + math.cos(angle) * actual_dist
            ty = p2.y + math.sin(angle) * actual_dist
            self._throw_skill_grenade_p2(tx, ty, p2)
            ok = True
        elif skill_type == SkillType.BLACK_HOLE:
            # v2.20.0：P2 长按瞄准 → 引力小球朝瞄准方向（含距离比例）射出
            actual_dist = self._get_skill_max_distance(SkillType.BLACK_HOLE) * max(0.1, distance_ratio)
            try:
                with self.acting_as(p2):
                    ok = bool(self._launch_gravity_orb(angle, actual_dist))
            except Exception:
                ok = False
        elif skill_type == SkillType.BULWARK:
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_bulwark(angle=float(angle)))
            except Exception:
                ok = False
        elif skill_type == SkillType.MEDIC_POD:
            # v2.15.3：P2 缺这个分支 → 落进 `_use_skill_p2(skill_type)`，
            # 而那条路径里也没有医疗舱实现，表现为"战地医疗舱 P2 按了没反应"。
            actual_dist = self._get_skill_max_distance(SkillType.MEDIC_POD) * max(0.15, distance_ratio)
            tx = p2.x + math.cos(angle) * actual_dist
            ty = p2.y + math.sin(angle) * actual_dist
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_medic_pod(tx, ty))
            except Exception:
                ok = False
        elif skill_type == SkillType.ARTILLERY:
            actual_dist = self._get_skill_max_distance(SkillType.ARTILLERY) * max(0.25, distance_ratio)
            tx = p2.x + math.cos(angle) * actual_dist
            ty = p2.y + math.sin(angle) * actual_dist
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_artillery((tx, ty)))
            except Exception:
                ok = False
        elif skill_type == SkillType.SUICIDE_DRONE:
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_suicide_drone(angle=float(angle),
                                                        distance_ratio=max(0.25, distance_ratio)))
            except Exception:
                ok = False
        elif skill_type == SkillType.GUIDED_ROCKET:
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_guided_rocket())
            except Exception:
                ok = False
        elif skill_type == SkillType.AIRSTRIKE:
            # v2.9.33：P2 同样支持拖拽落点（此前 P2 没有该分支 → 多人导弹失效）
            actual_dist = self._get_skill_max_distance(SkillType.AIRSTRIKE) * max(0.1, distance_ratio)
            tx = p2.x + math.cos(angle) * actual_dist
            ty = p2.y + math.sin(angle) * actual_dist
            try:
                with self.acting_as(p2):
                    ok = bool(self._skill_airstrike((tx, ty)))
            except Exception:
                ok = False
        elif skill_type == SkillType.RAILGUN_ANNIHILATION:
            lv = self._legendary_skill_level(SkillType.RAILGUN_ANNIHILATION, p2)
            width = {1: 40, 2: 40, 3: 55, 4: 70, 5: 85}[lv]
            # v2.9.22.1：P2 同样走锁血制帧伤
            proj = Projectile(p2.x, p2.y, math.cos(angle) * 3, math.sin(angle) * 3,
                              1.0, 1200, (140, 200, 245), 15, pierce=99,
                              is_laser=True, laser_width=width,
                              laser_duration=ANNIHILATION_DURATION,
                              laser_angle=angle)
            proj.owner = p2
            proj.annihilation = True
            proj.beam_dps = ANNIHILATION_BEAM_DPS
            proj.beam_total = ANNIHILATION_BEAM_TOTAL
            proj.damage_vs_player = ANNIHILATION_PVP_MULT
            self.projectiles.append(proj)
            ok = True
        elif skill_type == SkillType.SCYTHE_DANCE:
            ok = self._skill_p2_scythe_dance(p2)
        elif skill_type == SkillType.MINIGUN_OVERDRIVE:
            _odlv = self._legendary_skill_level(SkillType.MINIGUN_OVERDRIVE, p2)
            p2.overdrive_timer = {1: 3.0, 2: 4.0, 3: 5.0, 4: 6.0, 5: 8.0}.get(_odlv, 5.0)
            p2.overdrive_mult = {1: 2.5, 2: 3.0, 3: 3.5, 4: 4.0, 5: 4.5}.get(_odlv, 3.0)
            p2.overdrive_burn = (_odlv >= 4)
            ok = True
        elif skill_type == SkillType.FEARLESS_CHARGE:
            # v2.7.0：P2 无畏冲锋（预瞄释放同样生效）
            ok = self._skill_fearless_charge(p2)
        elif skill_type == SkillType.GRAPPLE_PULL:
            # v2.7.2 重构：P2 钩爪**完全复用 P1 的同一份核心实现**。
            #
            # 旧实现的两大缺陷（即本次报的 bug）：
            #  1) 长按（_was_aim）分支被硬编码为 `_direct_pull = True`——
            #     无论路径上有没有僵尸/道具/玩家，都只会把自己拉到锚点，
            #     "长按无论如何都只能放置锚点"就是这么来的。
            #     P1 长按走的是 _perform_grapple_at，会正常做路径勾取。
            #  2) 短按分支另写了一套路径搜索，与 P1 的两套逻辑长期分叉。
            #
            # 现在 P1/P2 走同一个 _perform_grapple_at(player=...)，
            # 决策链完全一致：锁定直飞 → 路径勾取 → 自我拉拽。
            rg = p2.riot_gear
            # v2.2.7 载具中禁用钩爪
            _v2 = getattr(p2, 'vehicle', None)
            if _v2 is not None and getattr(_v2, 'alive', False):
                self.floating_texts.append(FloatingText(p2.x, p2.y - 40, "载具中无法使用钩爪", color=GRAY, lifetime=1.2))
                return False
            if rg.grapple_cooldown > 0 or rg.grapple_active:
                self.floating_texts.append(FloatingText(p2.x, p2.y - 40, "冷却中...", color=GRAY, lifetime=1.0))
                return False
            actual_dist = rg.grapple_max_range * max(0.1, distance_ratio)
            tx = p2.x + math.cos(angle) * actual_dist
            ty = p2.y + math.sin(angle) * actual_dist
            # force_self_pull：仅当玩家明确处于「直拉模式」标志时才强制自我拉拽，
            # 不再因为"是长按"就跳过路径勾取（与 P1 同规则）。
            ok = bool(self._perform_grapple_at(
                tx, ty, player=p2,
                force_self_pull=bool(getattr(rg, 'grapple_direct_pull', False))))
            if ok:
                cd = self._grapple_cd_for(p2)   # 与 P1 同一套：技能CD与装备CD取大者
            else:
                return False
        else:
            return self._use_skill_p2(skill_type)
        if ok:
            # 防爆套装/载具的冷却由自身计时，写进技能表会把「刚穿上」锁死 30 秒，
            # 长按卸甲就会完全没反应（用户报的 P2 长按无法卸除）。
            if skill_type in self.SUSTAINED_SKILLS:
                self._begin_channel(p2, skill_type, cd)
            elif skill_type not in (SkillType.RIOT_GEAR, SkillType.VEHICLE_SUMMON):
                p2.active_skills[skill_type] = cd
            self.floating_texts.append(FloatingText(p2.x, p2.y - 45, "技能释放!", color=GOLD, lifetime=1.5))
        return ok

    def _is_wielding_scythe_for(self, pl):
        """判断 P2 当前武器是否为死神镰刀（切换钩爪索引为死神钩爪）"""
        try:
            _w = pl.get_current_weapon()
            if _w is None:
                return False
            _wt = getattr(_w, "weapon_type", None)
            return _wt is not None and getattr(_wt, "name", "") == "SCYTHE"
        except Exception:
            return False

    def _p2_grapple_available(self, p2):
        """v2.8.7：P2 当前是否"可用钩爪"

        此前锁定圈只在 `p2_selected_skill == GRAPPLE_PULL` 时更新。
        但钩爪在 v2.7.0 后已改为**防爆套装自带能力**，不再占技能卡位，
        只要装备了套装就能用 —— 于是 P2 装备套装后瞄准，
        选中技能并不是 GRAPPLE_PULL，锁定圈永远不更新，表现为"自动锁定无效"。

        现在两种情况都算可用：选中了钩爪技能，或套装已装备（钩爪随套装解锁）。
        """
        try:
            if self.p2_selected_skill == SkillType.GRAPPLE_PULL:
                return True
            _rg = getattr(p2, 'riot_gear', None)
            if _rg is not None and bool(getattr(_rg, 'equipped', False)):
                return True
        except Exception:
            pass
        return False

    def _update_p2_grapple_lock(self, p2, aiming, caster=None):
        """v2.2.6/11：P2 钩爪瞄准锁定圈更新（瞄准中圈内锁定最近非 Boss 敌人）
        caster=触控 SkillCaster，提供实时方向/距离使锚点跟随瞄准移动"""
        rg = p2.riot_gear
        if aiming:
            rg.grapple_aiming = True
            _a_ang = _a_dist = None
            if caster is not None:
                try:
                    import math as _m
                    _a_ang = _m.degrees(caster.angle)
                    _a_dist = getattr(caster, 'max_skill_distance', 500) * getattr(caster, 'distance_ratio', 1.0)
                    try:
                        p2._skill_aim_dist = float(_a_dist)
                        try:
                            p2.riot_gear.grapple_max_dist = float(_a_dist)
                        except Exception:
                            pass
                    except Exception:
                        pass
                except Exception:
                    pass
            rg.update_grapple_lock(p2.x, p2.y, self.enemies,
                                   items=getattr(self.world, 'items', None),
                                                                      aim_angle=_a_ang, aim_dist=_a_dist,
                                   players_down=self._downed_teammates_of(p2),
                                   players_enemy=self._enemy_players_of(p2),
                                   players_teammate=self._alive_teammates_of(p2))
        else:
            rg.grapple_aiming = False
            # v2.9.17：释放帧（is_aiming 已被 handle_touch 置 False）绝不
            # 清 locked_target —— 旧版在这里清掉，P2 只能靠预瞄线精准
            # 命中，锁定圈的自动锁定形同虚设。锁定态统一由发射后清理。
            if not rg.grapple_active and not self._p2_casting_this_frame():
                rg.grapple_locked_target = None

    def _p2_casting_this_frame(self):
        """本帧是否有 P2 技能释放（触控 just_released / 键控 skill 标志）"""
        try:
            _c2 = getattr(self, 'p2_controls', None) or {}
            if getattr(_c2.get('skill_caster'), 'just_released', False):
                return True
        except Exception:
            pass
        return bool(getattr(self, '_p2_skill_pending', False))

    def _skill_p2_scythe_dance(self, p2):
        """P2 死神镰刀专属技能（等级随 P2 武器等级成长）"""
        lv = self._legendary_skill_level(SkillType.SCYTHE_DANCE, p2)
        seg = {1: 3, 2: 4, 3: 5, 4: 6, 5: 8}[lv]
        radius = {1: 300, 2: 320, 3: 340, 4: 360, 5: 400}[lv]
        dmg = 60 * seg * p2.damage_multiplier * p2.buff_manager.get_damage_mult()
        for e in list(self.enemies):
            if not getattr(e, 'alive', True):
                continue
            if math.hypot(e.x - p2.x, e.y - p2.y) <= radius:
                e.take_damage(dmg, damage_type="aoe")
        for i in range(seg):
            ang = (math.pi * 2 / seg) * i
            self.slash_arcs.append(SlashArc(p2.x, p2.y, ang, radius * 0.8, (190, 80, 230), lifetime=0.55,
                                            kind="scythe", start_radius=radius * 0.5, end_angle_offset=3.0))
        self.sweep_rings.append({"x": p2.x, "y": p2.y, "r": radius * 0.3, "max_r": radius,
                                 "color": (190, 80, 230), "width": 10, "life": 0.5, "max_life": 0.5})
        return True

    def _throw_skill_grenade_p2(self, tx, ty, p2):
        """P2 定向手雷：向目标点投掷（带附魔，与 P1 一致走 grenades_in_flight）"""
        if not hasattr(self, 'grenades_in_flight'):
            self.grenades_in_flight = []
        dx = tx - p2.x
        dy = ty - p2.y
        total_dist = math.hypot(dx, dy)
        # v2.9.39：旧版 speed = dist/0.26 却 timer = 1.1 → 实飞 4.23 倍距离。
        # 统一由 grenade_math 反推，落点严格等于 (tx, ty)。
        vx, vy, _timer = flight_velocity(p2.x, p2.y, tx, ty)
        p2.facing_angle = math.degrees(math.atan2(dy, dx)) if total_dist > 0 else p2.facing_angle
        skill = p2.skill_tree.get_skill(SkillType.GRENADE)
        skill_level = skill.current_level if skill else 1
        g_effects = ["frag"]
        if skill_level >= 2:
            g_effects.append("fire")
        if skill_level >= 3:
            g_effects.append("frost")
        if skill_level >= 4:
            g_effects.append("poison")
        if skill_level >= 5:
            g_effects.append("nuke")
        self.grenades_in_flight.append({
            "type": "frag",
            "effects": g_effects,
            "owner": p2,
            "x": p2.x, "y": p2.y,
            "vx": vx, "vy": vy,
            "timer": _timer,
            "target_x": tx, "target_y": ty,
        })
        self.assets.play_sound("grenade_throw")

    def _p2_throwable_stock(self, p2):
        """确保 P2 有投掷物库存容器（与 P1 完全一致的规则，见 _ensure_throwable_stock）"""
        self._ensure_throwable_stock(p2)

    def _cycle_p2_throwable(self, p2):
        """P2 投掷物切换：仅在持有库存的类型间轮换（燃烧弹→烟雾弹→集束→EMP）"""
        try:
            self._p2_throwable_stock(p2)
            types = getattr(self, 'throwable_types', None) or ["incendiary", "smoke", "cluster", "emp"]
            names = getattr(self, 'throwable_names', None) or {}
            avail = [t for t in types if p2.throwables.get(t, 0) > 0]
            if not avail:
                return
            cur = getattr(self, 'p2_selected_throwable', None)
            idx = avail.index(cur) if cur in avail else 0
            nxt = avail[(idx + 1) % len(avail)]
            self.p2_selected_throwable = nxt
            self.floating_texts.append(FloatingText(
                p2.x, p2.y - 40,
                f"P2投掷: {names.get(nxt, nxt)}", color=(255, 200, 80), lifetime=1.2))
        except Exception:
            pass

    def _throw_p2(self):
        """P2 投掷物释放（v2.2.9：与单人一致——按 p2_selected_throwable 从库存扣减，
        走 grenades_in_flight 统一飞行/爆炸渲染；修复原来固定发"奇怪火焰弹"）"""
        p2 = self.player2
        if not p2:
            return
        try:
            self._p2_throwable_stock(p2)
            gtype = getattr(self, 'p2_selected_throwable', "incendiary")
            if p2.throwables.get(gtype, 0) <= 0:
                # 自动找第一个有库存的
                for _t in (getattr(self, 'throwable_types', None) or ["incendiary", "smoke", "cluster", "emp"]):
                    if p2.throwables.get(_t, 0) > 0:
                        gtype = _t
                        self.p2_selected_throwable = _t
                        break
                else:
                    self.floating_texts.append(FloatingText(
                        p2.x, p2.y - 40, "P2没有投掷物！", color=(230, 80, 80), lifetime=1.0))
                    return
            p2.throwables[gtype] = p2.throwables.get(gtype, 0) - 1
            # 投掷方向：触控用投掷预瞄数据（若有），否则 P2 朝向 300px
            _ang = math.radians(p2.facing_angle)
            _dist = 300.0
            _tc2 = None
            try:
                if self.p2_controls and self.config.control_mode == ControlMode.TOUCH:
                    _tc2 = self.p2_controls["throwable_caster"]
                    if getattr(_tc2, "was_aiming_on_release", False):
                        _ang = _tc2.angle
                        _dist = getattr(self, 'throwable_max_dist', 450) * max(0.1, _tc2.distance_ratio)
            except Exception:
                pass
            _tx = p2.x + math.cos(_ang) * _dist
            _ty = p2.y + math.sin(_ang) * _dist
            _dx = _tx - p2.x
            _dy = _ty - p2.y
            _dd = math.hypot(_dx, _dy)
            # v2.9.39：P2 投掷物改用与 P1 相同的飞行时间（0.42s），
            # 速度由 grenade_math 反推，落点严格等于预瞄目标点
            _vx, _vy, _timer = flight_velocity(p2.x, p2.y, _tx, _ty)
            p2.facing_angle = math.degrees(math.atan2(_dy, _dx)) if _dd > 0 else p2.facing_angle
            if not hasattr(self, 'grenades_in_flight'):
                self.grenades_in_flight = []
            self.grenades_in_flight.append({
                "type": gtype,
                "owner": p2,
                "x": p2.x, "y": p2.y,
                "vx": _vx, "vy": _vy,
                "timer": _timer,
                "target_x": _tx, "target_y": _ty,
            })
            try:
                self.assets.play_sound("grenade_throw")
            except Exception:
                pass
        except Exception:
            # 兜底：基础投掷（防完全失效）
            try:
                ang = math.radians(p2.facing_angle)
                proj = Projectile(p2.x, p2.y, math.cos(ang) * 10, math.sin(ang) * 10,
                                  30, 300, (255, 100, 0), 6, is_flame=True)
                self.projectiles.append(proj)
            except Exception:
                pass

    def _pickup_for_player(self, player):
        """玩家拾取掉落物（world.items）"""
        items = getattr(getattr(self, 'world', None), 'items', None)
        if not items:
            return
        for drop in list(items):
            d = math.hypot(drop.x - player.x, drop.y - player.y)
            if d <= getattr(player, 'pickup_range', 50):
                self._collect_drop(drop, player)

    # ==================== P2 载具（v2.2.0） ====================
    def _p2_skill_vehicle_summon(self):
        """P2 载具召唤（与 P1 并行，独立血条/冷却）"""
        try:
            p2 = self.player2
            if not p2:
                return False
            skill = p2.skill_tree.get_skill(SkillType.VEHICLE_SUMMON)
            if not skill or skill.current_level == 0:
                return False
            cur = getattr(p2, 'vehicle', None)
            if cur is not None and getattr(cur, 'alive', False):
                self.floating_texts.append(FloatingText(
                    p2.x, p2.y - 40, "P2载具仍在作战中!", color=GRAY, lifetime=1.5))
                return False
            # v2.2.7 载具三级全为大运重卡：仅数值与皮肤色调（红→黄→银）区分
            vid = "truck"
            tint = {1: (225, 55, 40), 2: (240, 200, 70), 3: (205, 210, 220)}.get(skill.current_level, None)
            vname = {1: "大运重卡·红", 2: "大运重卡·金", 3: "大运重卡·银"}.get(skill.current_level, "大运重卡")
            from entities_pkg.vehicles import Vehicle, load_vehicle_images, _VEHICLE_IMAGES
            if not _VEHICLE_IMAGES:
                load_vehicle_images()
            dmg_mult = p2.damage_mult * p2.buff_manager.get_damage_mult() * p2.damage_multiplier
            # v2.2.7 钩爪拉取中召唤 → 先终止（防永久无敌）
            _rg2 = p2.riot_gear
            if getattr(_rg2, 'self_pull_active', False) or getattr(_rg2, 'grapple_active', False):
                try:
                    _rg2._reset_grapple()
                except Exception:
                    pass
            p2.vehicle = Vehicle(vid, p2.x, p2.y, damage_mult=dmg_mult, tint=tint,
                                  level=skill.current_level)  # v2.5.1 三级大运属性递增
            p2.vehicle.on_enemy_death_cb = self._on_enemy_death
            # v2.5.1 阵营乘坐：记录司机与阵营
            p2.vehicle.owner = p2
            p2.vehicle.owner_team = getattr(p2, 'team_id', 0)
            self.floating_texts.append(FloatingText(
                p2.x, p2.y - 60, f"P2召唤 {vname}!", color=(0, 190, 255), lifetime=2.0))
            self.particles.spawn_explosion(p2.x, p2.y, (0, 190, 255), 30)
            return True
        except Exception:
            return False

    def _vehicle_destroyed_for(self, player, friendly=False):
        """指定玩家载具被摧毁（P1/P2 通用）；friendly=True 为主动退出（v2.2.3）"""
        try:
            if getattr(player, 'vehicle', None) is not None:
                # v2.5.1 乘客全员下车
                try:
                    player.vehicle.dismount_all()
                except Exception:
                    pass
                player.vehicle = None
                cd = 60.0 * getattr(player, 'cooldown_mult', 1.0)
                player.active_skills[SkillType.VEHICLE_SUMMON] = cd
                if friendly:
                    self.particles.spawn_explosion(player.x, player.y, (120, 200, 255), 20)
                    self.floating_texts.append(FloatingText(
                        player.x, player.y - 50, "已退出载具", color=(120, 200, 255), lifetime=1.5))
                else:
                    self.particles.spawn_explosion(player.x, player.y, (255, 120, 40), 40)
                    self.camera.shake(10, 0.4)
                    self.floating_texts.append(FloatingText(
                        player.x, player.y - 50, "载具被摧毁!", color=RED, lifetime=1.8))
        except Exception:
            pass

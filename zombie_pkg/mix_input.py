# -*- coding: utf-8 -*-
"""InputMixin - 由 game.py 自动拆分，逻辑等价"""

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

class InputMixin:
    def handle_events(self):
        # ===== 统一事件收集（所有状态共享，避免重复消费导致事件丢失）=====
        all_events = pygame.event.get()
        # v2.9.11：供渲染层（网络客户端选卡面板）读取本帧键盘事件
        self.all_events = list(all_events)
        self.touch_events = []
        # 预处理：将所有 FINGER 事件和鼠标事件统一转换为 touch_events（dict 格式）
        # Windows 触控一体机（班班通等）的触摸会被 SDL 同时合成 FINGER 与鼠标事件，
        # 先收集本帧 FINGER 事件位置用于去重，避免同一根手指被当成两个事件源反复抢绑控件。
        _finger_down_pos = set()
        _finger_up_pos = set()
        _has_finger_move = False
        for event in all_events:
            if event.type == pygame.FINGERDOWN:
                _finger_down_pos.add((event.x * self.scaled_width, event.y * self.scaled_height))
            elif event.type == pygame.FINGERUP:
                _finger_up_pos.add((event.x * self.scaled_width, event.y * self.scaled_height))
            elif event.type == pygame.FINGERMOTION:
                _has_finger_move = True
        _near_finger = lambda p, s: any(math.hypot(p[0] - q[0], p[1] - q[1]) <= 24 for q in s)
        for event in all_events:
            if event.type == pygame.FINGERDOWN:
                x = event.x * self.scaled_width
                y = event.y * self.scaled_height
                self._active_touch_ids.add(event.finger_id)
                self._active_touch_pos[event.finger_id] = (x, y)
                self._active_touch_last[event.finger_id] = time.time()
                self.touch_events.append({"type": "down", "pos": (x, y), "id": event.finger_id})
                self.on_block_touch("down", (x, y), event.finger_id)
            elif event.type == pygame.FINGERUP:
                x = event.x * self.scaled_width
                y = event.y * self.scaled_height
                self._active_touch_ids.discard(event.finger_id)
                self._active_touch_pos.pop(event.finger_id, None)
                self._active_touch_last.pop(event.finger_id, None)
                self.touch_events.append({"type": "up", "pos": (x, y), "id": event.finger_id})
                self.on_block_touch("up", (x, y), event.finger_id)
            elif event.type == pygame.FINGERMOTION:
                x = event.x * self.scaled_width
                y = event.y * self.scaled_height
                if event.finger_id in self._active_touch_ids:
                    self._active_touch_pos[event.finger_id] = (x, y)
                    self._active_touch_last[event.finger_id] = time.time()
                self.touch_events.append({"type": "move", "pos": (x, y), "id": event.finger_id})
                self.on_block_touch("move", (x, y), event.finger_id)
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if _near_finger(event.pos, _finger_down_pos):
                    continue  # 同一手指的鼠标合成事件，去重
                self._active_touch_ids.add(-1)
                self._active_touch_pos[-1] = event.pos
                self._active_touch_last[-1] = time.time()
                self.touch_events.append({"type": "down", "pos": event.pos, "id": -1})
                self.on_block_touch("down", event.pos, -1)
            elif event.type == pygame.MOUSEBUTTONUP:
                if _near_finger(event.pos, _finger_up_pos):
                    continue  # 同一手指的鼠标合成事件，去重
                self._active_touch_ids.discard(-1)
                self._active_touch_pos.pop(-1, None)
                self._active_touch_last.pop(-1, None)
                self.touch_events.append({"type": "up", "pos": event.pos, "id": -1})
                self.on_block_touch("up", event.pos, -1)
            elif event.type == pygame.MOUSEMOTION:
                if _has_finger_move:
                    continue  # 手指移动时跳过鼠标合成移动
                if -1 in self._active_touch_ids:
                    self._active_touch_last[-1] = time.time()
                self.touch_events.append({"type": "move", "pos": event.pos, "id": -1})
                self.on_block_touch("move", event.pos, -1)
            elif event.type == pygame.MOUSEWHEEL:
                # v2.2.13：滚轮事件进入统一事件流（下拉栏滚动条等使用）
                self.touch_events.append({"type": "wheel", "pos": pygame.mouse.get_pos(), "dy": event.y})

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        # v2.22.13：首次昵称弹窗打开时，吞掉所有原始键盘/文本事件，
        # 只交给昵称输入框，避免回车/ESC/快捷键穿透到主菜单。
        if getattr(self, "nickname_prompt", False):
            self._handle_nickname_events(all_events)
            all_events.clear()
            return

        # 开发者模式：密码输入 / 局内面板开关
        self._handle_dev_keys(all_events)

        # v2.9.11：同屏双人升级输入 —— 遍历**所有**正在选卡的玩家，
        # 各自用自己的 selector、只吃自己半屏的触控事件。
        # 旧版只处理 _upgrade_pause_player 一个人，且始终调用
        # self.skill_card_selector（P1 的那个），P2 的卡根本点不动。
        if (self.is_multiplayer_active()
                and getattr(self, 'multiplayer_mode', None) == "same_screen"
                and self.active_upgrade_tags()):
            for _tag in self.active_upgrade_tags():
                _up_pl = self.player_for_tag(_tag)
                if _up_pl is None or not _up_pl.skill_cards:
                    continue
                _region = self.upgrade_region_for(_tag)
                # v2.22.6：旋转槽位先把当前帧原始触摸事件逆变换到该槽位坐标，
                # 再按它自己的视口区域过滤；P3/P4 与 P1/P2 完全隔离。
                try:
                    _idx = int(str(_tag).lstrip("P"))
                except Exception:
                    _idx = 1
                try:
                    _slot_evs = self.transform_events_for(
                        _idx, list(self.touch_events or []))
                except Exception:
                    _slot_evs = list(self.touch_events or [])
                _evs = [_e for _e in _slot_evs
                        if _e.get("type") == "wheel"
                        or _region.collidepoint(_e.get("pos", (0, 0)))]
                _sel = self.selector_for(_tag)
                # 绘制/命中必须用同一套缩放度量（小格子字号与几何一起收缩）
                try:
                    _geo, _body_f, _large_f = self.slot_selector_metrics(_tag)
                except Exception:
                    _geo, _body_f, _large_f = self.scale, None, None
                # 键控：P1 用 1/2/3 + Enter/Space；P2 用 7/8/9 + 右Shift/小键盘Enter。
                # P3/P4 为纯触控（4 人共用一个键盘无法分配），不绑定键位，避免串台。
                if _tag == "P1":
                    _num = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}
                    _ok = (pygame.K_RETURN, pygame.K_SPACE)
                elif _tag == "P2":
                    _num = {pygame.K_7: 0, pygame.K_8: 1, pygame.K_9: 2}
                    _ok = (pygame.K_RSHIFT, pygame.K_KP_ENTER)
                else:
                    _num = {}
                    _ok = ()
                _picked = None
                for _ev in all_events:
                    if _ev.type != pygame.KEYDOWN:
                        continue
                    if _ev.key in _num and _num[_ev.key] < len(_up_pl.skill_cards):
                        _sel.select_tab(_num[_ev.key])
                    elif _ok and _ev.key in _ok:
                        _picked = _sel.confirm()
                        break
                if _picked is None:
                    _picked = _sel.handle_input(
                        (0, 0), (0, 0, 0), _evs, _geo)
                if _picked is not None:
                    self._apply_skill_card(_picked, player=_up_pl, tag=_tag)
            # 不 return：另一玩家 / 正常流程输入继续

        # v2.10.7：联机升级选卡页（全屏覆盖，世界照跑；确认后立刻收起并压掉开火）
        if (getattr(self, "net_role", None) in ("host", "client")
                and hasattr(self, "net_upgrade_local_visible")
                and self.net_upgrade_local_visible()):
            _n_sel, _n_cards, _n_remain = self._net_upgrade_local_state()
            _n_picked = None
            if _n_sel is not None and _n_cards:
                _num_net = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}
                for _ev in all_events:
                    if _ev.type != pygame.KEYDOWN:
                        continue
                    if _ev.key in _num_net and _num_net[_ev.key] < len(_n_cards):
                        _n_sel.select_tab(_num_net[_ev.key])
                    elif _ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                        _n_picked = _n_sel.confirm()
                        break
                if _n_picked is None:
                    _n_picked = _n_sel.handle_input(
                        mouse_pos, mouse_pressed, list(self.touch_events or []), self.scale)
            if _n_picked is not None:
                try:
                    _n_idx = int(list(_n_cards).index(_n_picked))
                except Exception:
                    _n_idx = int(getattr(_n_sel, "selected_index", 0) or 0)
                try:
                    self.net_upgrade_pick(_n_idx)
                except Exception:
                    pass
            # 选卡期间不许开枪（否则点卡片会顺带打空一梭子）
            return mouse_pos, (0, 0, 0)

        # 技能卡选择界面
        if self.state == GameState.SKILL_SELECT:
            _up_pl = self.player2 if getattr(self, 'pending_upgrade_for', None) == "P2" and self.player2 else self.player
            for event in all_events:
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    if not self.is_android:
                        # v2.5.6：统一走 _apply_resize（最小尺寸钳制 + 0 尺寸保护）
                        self._apply_resize(event.w, event.h)
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_1 and len(_up_pl.skill_cards) > 0:
                        self._select_skill_card(0)
                    elif event.key == pygame.K_2 and len(_up_pl.skill_cards) > 1:
                        self._select_skill_card(1)
                    elif event.key == pygame.K_3 and len(_up_pl.skill_cards) > 2:
                        self._select_skill_card(2)
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        selected = self.skill_card_selector.handle_input(
                            event.pos, (1, 0, 0), [], self.scale
                        )
                        if selected:
                            self._apply_skill_card(selected)
                elif event.type == pygame.FINGERDOWN:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    selected = self.skill_card_selector.handle_input(
                        (0, 0), (0, 0, 0), [{"type": "down", "pos": (x, y), "id": event.finger_id}], self.scale
                    )
                    if selected:
                        self._apply_skill_card(selected)
            return mouse_pos, mouse_pressed

        # v2.8.2 死亡详情独立页面：滚动 + 退出
        if self.state == GameState.DEATH_DETAIL:
            for event in all_events:
                if event.type == pygame.QUIT:
                    logger.info("收到退出事件")
                    self.running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE,
                                     pygame.K_BACKSPACE):
                        self.show_death_detail = False
                        self.death_detail_scroll = 0
                        self.state = GameState.GAME_OVER
                        return mouse_pos, mouse_pressed
                    elif event.key == pygame.K_DOWN:
                        self.death_detail_scroll = max(0, getattr(self, 'death_detail_scroll', 0) - 0) + 1
                    elif event.key == pygame.K_UP:
                        self.death_detail_scroll = max(0, getattr(self, 'death_detail_scroll', 0) - 1)
                elif event.type == pygame.MOUSEWHEEL:
                    self.death_detail_scroll = max(
                        0, getattr(self, 'death_detail_scroll', 0) + (-event.y))
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button in (4, 5):
                        self.death_detail_scroll = max(
                            0, getattr(self, 'death_detail_scroll', 0) + (1 if event.button == 5 else -1))
                elif event.type == pygame.FINGERMOTION:
                    # 触控滑动滚动列表
                    try:
                        _dy = getattr(event, 'dy', 0) or 0
                        if _dy:
                            self.death_detail_scroll = max(
                                0, getattr(self, 'death_detail_scroll', 0) + int(-_dy * 10))
                    except Exception:
                        pass
            return mouse_pos, mouse_pressed

        # v2.8.0 回放：键盘控制（空格/逐帧/倍速/缩放/跟随/退出）
        if self.state == GameState.REPLAY:
            for event in all_events:
                if event.type == pygame.QUIT:
                    logger.info("收到退出事件")
                    self.running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.exit_replay()
                        return mouse_pos, mouse_pressed
                    elif event.key == pygame.K_SPACE:
                        self.replay_toggle_play()
                    elif event.key == pygame.K_LEFT:
                        self.replay_step(-1)
                    elif event.key == pygame.K_RIGHT:
                        self.replay_step(1)
                    elif event.key == pygame.K_f:
                        self.replay_follow = not getattr(self, 'replay_follow', True)
                    elif event.key == pygame.K_d:
                        self.replay_show_data = not getattr(self, 'replay_show_data', False)
                    elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                        _sp = {pygame.K_1: 0.5, pygame.K_2: 1.0,
                               pygame.K_3: 2.0, pygame.K_4: 4.0}[event.key]
                        if getattr(self, 'replay_data', None) is not None:
                            self.replay_data.speed = _sp
                elif event.type == pygame.MOUSEWHEEL:
                    if getattr(self, 'replay_cam', None) is not None:
                        self.replay_cam.zoom_by(1.15 if event.y > 0 else 1 / 1.15)
                elif event.type == pygame.FINGERMOTION:
                    # 触控拖动 = 移动自由摄像机
                    try:
                        if getattr(self, 'replay_cam', None) is not None:
                            _dx = getattr(event, 'dx', 0) or 0
                            _dy = getattr(event, 'dy', 0) or 0
                            if _dx or _dy:
                                self.replay_follow = False
                                self.replay_cam.move(-_dx * 2.2, -_dy * 2.2)
                    except Exception:
                        pass
                elif event.type == pygame.FINGERDOWN:
                    # v2.9.4：回放页此前从不填充 touch_events，而页面按钮是
                    # ui.Button，靠 touch_events 判定点击 → 手机上全部失灵。
                    try:
                        self.touch_events.append({
                            "type": "down",
                            "pos": (event.x * self.scaled_width,
                                    event.y * self.scaled_height),
                            "id": getattr(event, 'finger_id', 0)})
                    except Exception:
                        pass
                elif event.type == pygame.FINGERUP:
                    try:
                        self.touch_events.append({
                            "type": "up",
                            "pos": (event.x * self.scaled_width,
                                    event.y * self.scaled_height),
                            "id": getattr(event, 'finger_id', 0)})
                    except Exception:
                        pass
                elif event.type == pygame.MOUSEBUTTONUP:
                    try:
                        self.touch_events.append({
                            "type": "up", "pos": mouse_pos, "id": 0})
                    except Exception:
                        pass
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    # 点击时间轴跳转
                    try:
                        sw, sh = self.scaled_width, self.scaled_height
                        _th = int(26 * self.scale)
                        _ty = sh - _th - int(10 * self.scale)
                        if _ty <= event.pos[1] <= _ty + _th:
                            _tw = sw - int(40 * self.scale)
                            _tx = int(20 * self.scale)
                            self.replay_seek((event.pos[0] - _tx) / max(1.0, _tw))
                    except Exception:
                        pass
            return mouse_pos, mouse_pressed

        # v2.8.0 死亡反应时间：任意键/点击跳过
        if self.state == GameState.DYING:
            for event in all_events:
                if event.type == pygame.QUIT:
                    logger.info("收到退出事件")
                    self.running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE):
                        self.skip_death_reaction()
                        return mouse_pos, mouse_pressed
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    self.skip_death_reaction()
                    return mouse_pos, mouse_pressed
                elif event.type == pygame.FINGERDOWN:
                    self.skip_death_reaction()
                    return mouse_pos, mouse_pressed
            return mouse_pos, mouse_pressed

        if (self.state == GameState.DIALOGUE or (
                self.state == GameState.PLAYING and self.dialogue.choices
                and len(self.dialogue.displayed_text) >= len(self.dialogue.text))) and self.dialogue.active:
            for event in all_events:
                if event.type == pygame.QUIT:
                    logger.info("收到退出事件")
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    if not self.is_android:
                        # v2.5.6：统一走 _apply_resize（最小尺寸钳制 + 0 尺寸保护）
                        self._apply_resize(event.w, event.h)
                        logger.info(f"窗口调整: {event.w}x{event.h}")
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE or event.key == pygame.K_RETURN:
                        logger.debug("对话：空格/回车键推进")
                        self._advance_dialogue()
                    elif event.key == pygame.K_1 and self.dialogue.choices:
                        effect = self.dialogue.choices[0].get("effect")
                        self._apply_choice_effect(effect)
                        self.dialogue.select_choice(0)
                        logger.info("对话：选择选项1")
                    elif event.key == pygame.K_2 and len(self.dialogue.choices) > 1:
                        effect = self.dialogue.choices[1].get("effect")
                        self._apply_choice_effect(effect)
                        self.dialogue.select_choice(1)
                        logger.info("对话：选择选项2")
                    elif event.key == pygame.K_3 and len(self.dialogue.choices) > 2:
                        effect = self.dialogue.choices[2].get("effect")
                        self._apply_choice_effect(effect)
                        self.dialogue.select_choice(2)
                        logger.info("对话：选择选项3")
                    elif event.key == pygame.K_4 and len(self.dialogue.choices) > 3:
                        effect = self.dialogue.choices[3].get("effect")
                        self._apply_choice_effect(effect)
                        self.dialogue.select_choice(3)
                        logger.info("对话：选择选项4")
                    elif event.key == pygame.K_5 and len(self.dialogue.choices) > 4:
                        # v2.5.6：故事结局选项增加到 6 个，扩展到 5/6
                        effect = self.dialogue.choices[4].get("effect")
                        self._apply_choice_effect(effect)
                        self.dialogue.select_choice(4)
                        logger.info("对话：选择选项5")
                    elif event.key == pygame.K_6 and len(self.dialogue.choices) > 5:
                        effect = self.dialogue.choices[5].get("effect")
                        self._apply_choice_effect(effect)
                        self.dialogue.select_choice(5)
                        logger.info("对话：选择选项6")
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        mouse_pos = event.pos
                        if self.dialogue.choices and len(self.dialogue.displayed_text) >= len(self.dialogue.text):
                            choice_clicked = self._check_choice_click(mouse_pos)
                            if choice_clicked >= 0:
                                effect = self.dialogue.choices[choice_clicked].get("effect")
                                self._apply_choice_effect(effect)
                                self.dialogue.select_choice(choice_clicked)
                                logger.info(f"对话：鼠标选择选项 {choice_clicked + 1}")
                            else:
                                self._advance_dialogue()
                        else:
                            self._advance_dialogue()
                elif event.type == pygame.FINGERDOWN:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    touch_pos = (x, y)
                    if self.dialogue.choices and len(self.dialogue.displayed_text) >= len(self.dialogue.text):
                        choice_clicked = self._check_choice_click(touch_pos)
                        if choice_clicked >= 0:
                            effect = self.dialogue.choices[choice_clicked].get("effect")
                            self._apply_choice_effect(effect)
                            self.dialogue.select_choice(choice_clicked)
                            logger.info(f"对话：手指选择选项 {choice_clicked + 1}")
                        else:
                            self._advance_dialogue()
                    else:
                        self._advance_dialogue()
                elif event.type == pygame.FINGERMOTION:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    self.touch_events.append({"type": "move", "pos": (x, y), "id": event.finger_id})
            return mouse_pos, mouse_pressed

        # 菜单/设置/教程/剧情资料库/难度选择的滚轮和触摸滚动
                # v2.9.2：新页面（回放列表 / 分阶段开局三个页面）此前**没进这个分支**，
        # 导致这些页面里的按钮全部点不动——鼠标点击事件根本走不到 handler。
        if self.state in (GameState.MENU, GameState.SETTINGS, GameState.TUTORIAL, GameState.RECORDS, GameState.STORY_ARCHIVE, GameState.CODEX, GameState.MODE_SELECT, GameState.DIFFICULTY_SELECT, GameState.MOD_MANAGER, GameState.KEYMAP, GameState.ACHIEVEMENTS, GameState.GLOBAL_RANK, GameState.UPDATE, GameState.UPDATE_NOTES, GameState.EQUIP_SELECT, GameState.GACHA, GameState.SLOT_MACHINE,
                  getattr(GameState, 'REPLAY_LIST', None),
                  getattr(GameState, 'MAP_SELECT', None),
                  getattr(GameState, 'WEAPON_SELECT_P1', None),
                  getattr(GameState, 'CHARACTER_SELECT_P1', None),
                  getattr(GameState, 'WEAPON_SELECT_P2', None),
                  getattr(GameState, 'CHARACTER_SELECT_P2', None),
                  getattr(GameState, 'WEAPON_SELECT_P3', None),
                  getattr(GameState, 'CHARACTER_SELECT_P3', None),
                  getattr(GameState, 'WEAPON_SELECT_P4', None),
                  getattr(GameState, 'CHARACTER_SELECT_P4', None)):
            # v2.9.8：老虎机赌注**数字输入**（点赌注区进入编辑态后敲数字）
            if self.state == GameState.SLOT_MACHINE and getattr(
                    self, "slot_bet_editing", False):
                for event in all_events:
                    if event.type == pygame.KEYDOWN:
                        try:
                            from gacha import SLOT_BET_MIN
                        except Exception:
                            SLOT_BET_MIN = 50
                        _cur = str(getattr(self, "slot_bet_input", "") or "")
                        if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                            try:
                                _v = int(_cur) if _cur else 0
                            except Exception:
                                _v = 0
                            self.slot_bet = max(SLOT_BET_MIN, _v)
                            self.slot_bet_editing = False
                            self.slot_bet_input = ""
                        elif event.key == pygame.K_ESCAPE:
                            self.slot_bet_editing = False
                            self.slot_bet_input = ""
                        elif event.key == pygame.K_BACKSPACE:
                            self.slot_bet_input = _cur[:-1]
                        else:
                            _ch = getattr(event, "unicode", "") or ""
                            if _ch.isdigit() and len(_cur) < 9:
                                self.slot_bet_input = _cur + _ch
            for event in all_events:
                if event.type == pygame.QUIT:
                    logger.info("收到退出事件")
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    if not self.is_android:
                        # v2.5.6：统一走 _apply_resize（最小尺寸钳制 + 0 尺寸保护）
                        self._apply_resize(event.w, event.h)
                        logger.info(f"窗口调整: {event.w}x{event.h}")
                elif event.type == pygame.MOUSEWHEEL:
                    if self.state == GameState.SKILL_TREE and hasattr(self, 'skill_tree_renderer'):
                        self.skill_tree_renderer.handle_wheel(event.y, getattr(event, 'x', 0))
                    elif self.state == GameState.MENU:
                        self.menu_scroll_offset = max(0, self.menu_scroll_offset - event.y * 40)
                    elif self.state == GameState.SETTINGS:
                        self.settings_scroll_offset = max(0, self.settings_scroll_offset - event.y * 40)
                    elif self.state == GameState.TUTORIAL:
                        self.tutorial_scroll_offset = max(0, self.tutorial_scroll_offset - event.y * 40)
                    elif self.state == GameState.RECORDS:
                        self.records_scroll_offset = max(0, getattr(self, 'records_scroll_offset', 0) - event.y * 40)
                    elif self.state == GameState.STORY_ARCHIVE:
                        self.story_archive_scroll = max(0, self.story_archive_scroll - event.y * 40)
                    elif self.state == GameState.CODEX:
                        self.codex_scroll = max(0, self.codex_scroll - event.y * 40)
                    elif self.state == GameState.MOD_MANAGER:
                        self.mod_manager_scroll = max(0, self.mod_manager_scroll - event.y * 40)
                    elif self.state == GameState.ACHIEVEMENTS:
                        self.ach_scroll_offset = max(0, self.ach_scroll_offset - event.y * 40)
                    elif self.state == GameState.GLOBAL_RANK:
                        if getattr(self, "gr_selected", None) is not None:
                            self.gr_detail_scroll = max(0, getattr(self, "gr_detail_scroll", 0) - event.y * 40)
                        else:
                            self.gr_scroll = max(0, getattr(self, "gr_scroll", 0) - event.y * 40)
                    elif self.state == GameState.UPDATE_NOTES:
                        if hasattr(self, '_update_notes_panel') and self._update_notes_panel:
                            self._update_notes_panel.handle_wheel(event.y)
                    # v2.9.4：GACHA / SLOT_MACHINE / 分阶段开局 / 回放列表的点击
                    # 此前误挂在 MOUSEWHEEL 事件的 elif 链上 —— 手机触控永不
                    # 产生滚轮事件，于是这些页面按钮全部点不动。
                    # 现已改为渲染层用 ui.Button 直接处理点击，此处不再触发。
                    elif self.state == GameState.EQUIP_SELECT:
                        try:
                            mx, _ = pygame.mouse.get_pos()
                            if mx < 640 * self.scale:
                                n = len(self.get_weapon_shop_rows())
                                visible = max(1, int((330 - 30) / (58 * self.scale)))
                                self.equip_weapon_scroll = max(0, min(max(0, n - visible), int(self.equip_weapon_scroll) - event.y))
                            else:
                                nc = len(self.get_character_shop_rows())
                                visiblec = max(1, int((330 - 30) / (78 * self.scale)))
                                self.equip_character_scroll = max(0, min(max(0, nc - visiblec), int(self.equip_character_scroll) - event.y))
                        except Exception:
                            pass
                elif event.type == pygame.FINGERDOWN:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    self.touch_events.append({"type": "down", "pos": (x, y), "id": event.finger_id})
                    self.is_menu_dragging = True
                    self.menu_drag_start_y = y
                    if self.state == GameState.MENU:
                        self.menu_drag_start_offset = self.menu_scroll_offset
                    elif self.state == GameState.SETTINGS:
                        self.menu_drag_start_offset = self.settings_scroll_offset
                    elif self.state == GameState.TUTORIAL:
                        self.menu_drag_start_offset = self.tutorial_scroll_offset
                    elif self.state == GameState.RECORDS:
                        self.menu_drag_start_offset = getattr(self, 'records_scroll_offset', 0)
                    elif self.state == GameState.STORY_ARCHIVE:
                        self.menu_drag_start_offset = self.story_archive_scroll
                    elif self.state == GameState.CODEX:
                        self.menu_drag_start_offset = self.codex_scroll
                    elif self.state == GameState.MOD_MANAGER:
                        self.menu_drag_start_offset = self.mod_manager_scroll
                    elif self.state == GameState.ACHIEVEMENTS:
                        self.menu_drag_start_offset = self.ach_scroll_offset
                    elif self.state == GameState.EQUIP_SELECT:
                        # 拖动起点：按落点栏位存储对应滚动值
                        self.menu_drag_start_offset = self.equip_character_scroll if x >= 660 * self.scale else self.equip_weapon_scroll
                elif event.type == pygame.FINGERMOTION:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    self.touch_events.append({"type": "move", "pos": (x, y), "id": event.finger_id})
                    if self.is_menu_dragging:
                        dy = self.menu_drag_start_y - y
                        new_offset = max(0, self.menu_drag_start_offset + dy)
                        if self.state == GameState.MENU:
                            self.menu_scroll_offset = new_offset
                        elif self.state == GameState.SETTINGS:
                            self.settings_scroll_offset = new_offset
                        elif self.state == GameState.TUTORIAL:
                            self.tutorial_scroll_offset = new_offset
                        elif self.state == GameState.RECORDS:
                            self.records_scroll_offset = new_offset
                        elif self.state == GameState.STORY_ARCHIVE:
                            self.story_archive_scroll = new_offset
                        elif self.state == GameState.CODEX:
                            self.codex_scroll = new_offset
                        elif self.state == GameState.MOD_MANAGER:
                            self.mod_manager_scroll = new_offset
                        elif self.state == GameState.ACHIEVEMENTS:
                            self.ach_scroll_offset = new_offset
                        elif self.state == GameState.EQUIP_SELECT:
                            try:
                                # 拖动像素换算为行数（合理速度：拖动约一行高才滚一行）
                                if x < 640 * self.scale:
                                    row_h = 58 * self.scale
                                    base = int(getattr(self, 'menu_drag_start_offset', self.equip_weapon_scroll))
                                    n = len(self.get_weapon_shop_rows())
                                    visible = max(1, int((330 - 30) / row_h))
                                    self.equip_weapon_scroll = max(0, min(max(0, n - visible), base + int(dy / row_h)))
                                else:
                                    row_h = 78 * self.scale
                                    base = int(getattr(self, 'menu_drag_start_offset', self.equip_character_scroll))
                                    nc = len(self.get_character_shop_rows())
                                    visiblec = max(1, int((330 - 30) / row_h))
                                    self.equip_character_scroll = max(0, min(max(0, nc - visiblec), base + int(dy / row_h)))
                            except Exception:
                                pass
                elif event.type == pygame.FINGERUP:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    self.touch_events.append({"type": "up", "pos": (x, y), "id": event.finger_id})
                    self.is_menu_dragging = False
                elif event.type == pygame.KEYDOWN:
                    self._handle_keydown(event.key)
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if self.config.control_mode == ControlMode.TOUCH:
                        self.touch_events.append({"type": "down", "pos": mouse_pos, "id": 0})
                elif event.type == pygame.MOUSEBUTTONUP:
                    if self.config.control_mode == ControlMode.TOUCH:
                        self.touch_events.append({"type": "up", "pos": mouse_pos, "id": 0})
                elif event.type == pygame.MOUSEMOTION:
                    if self.config.control_mode == ControlMode.TOUCH:
                        self.touch_events.append({"type": "move", "pos": mouse_pos, "id": 0})
            return mouse_pos, mouse_pressed

        # PAUSED和GAME_OVER状态需要处理鼠标/触摸事件用于按钮点击
        is_paused_or_over = self.state in (GameState.PAUSED, GameState.GAME_OVER)

        if self.state == GameState.ACHIEVEMENTS:
            for event in all_events:
                if event.type == pygame.QUIT:
                    logger.info("收到退出事件")
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    if not self.is_android:
                        # v2.5.6：统一走 _apply_resize（最小尺寸钳制 + 0 尺寸保护）
                        self._apply_resize(event.w, event.h)
                elif event.type == pygame.MOUSEWHEEL:
                    self.ach_scroll_offset -= event.y * 32
                    self.ach_scroll_offset = max(0, self.ach_scroll_offset)
                elif event.type == pygame.FINGERMOTION:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    # 触控拖动滚动
                    if hasattr(self, '_ach_touch_last_y') and self._ach_touch_last_y is not None:
                        delta = y - self._ach_touch_last_y
                        self.ach_scroll_offset -= delta
                        self.ach_scroll_offset = max(0, self.ach_scroll_offset)
                    self._ach_touch_last_y = y
                    self.touch_events.append({"type": "move", "pos": (x, y), "id": event.finger_id})
                elif event.type == pygame.FINGERDOWN:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    self._ach_touch_last_y = y
                    self.touch_events.append({"type": "down", "pos": (x, y), "id": event.finger_id})
                elif event.type == pygame.FINGERUP:
                    x = event.x * self.scaled_width
                    y = event.y * self.scaled_height
                    self._ach_touch_last_y = None
                    self.touch_events.append({"type": "up", "pos": (x, y), "id": event.finger_id})
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.state = GameState.MENU
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button ==1:
                        self.touch_events.append({"type":"down","pos":event.pos,"id":0})
                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button ==1:
                        self.touch_events.append({"type":"up","pos":event.pos,"id":0})
            return mouse_pos, mouse_pressed
        
        for event in all_events:
            if event.type == pygame.QUIT:
                logger.info("收到退出事件")
                self.running = False

            elif event.type == pygame.VIDEORESIZE:
                if not self.is_android:
                    # v2.5.6：统一走 _apply_resize（最小尺寸钳制 + 0 尺寸保护）
                    self._apply_resize(event.w, event.h)

            elif event.type == pygame.KEYDOWN:
                self._handle_keydown(event.key)

            elif event.type == pygame.KEYUP:
                self._handle_keyup(event.key)

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    # 触摸事件已在预处理统一收集到 touch_events，这里只保留日志
                    if self.config.control_mode == ControlMode.TOUCH:
                        logger.debug(f"鼠标触控按下: {event.pos}")

            elif event.type == pygame.MOUSEWHEEL:
                # 剧情资料库滚动
                if self.state == GameState.STORY_ARCHIVE:
                    self.story_archive_scroll -= event.y * 40
                    self.story_archive_scroll = max(0, self.story_archive_scroll)

            elif event.type == pygame.FINGERDOWN:
                x = event.x * self.scaled_width
                y = event.y * self.scaled_height
                self.last_touch_pos = (x, y)
                logger.debug(f"手指按下: ({x:.0f}, {y:.0f}), id={event.finger_id}")

            elif event.type == pygame.FINGERUP:
                x = event.x * self.scaled_width
                y = event.y * self.scaled_height
                logger.debug(f"手指抬起: ({x:.0f}, {y:.0f}), id={event.finger_id}")

        return mouse_pos, mouse_pressed

    # ================= 开发者测试模式 =================
    # v2.9.23：地图编辑器已独立为 tools/map_editor_standalone.py，游戏内无入口
    def _handle_nickname_events(self, events):
        """首次昵称弹窗的文本输入（TEXTINPUT 走系统输入法，含中文候选）。"""
        for ev in events:
            if ev.type == pygame.QUIT:
                self.running = False
                continue
            if ev.type == pygame.TEXTINPUT:
                if getattr(self, "nickname_focus", True):
                    if len(getattr(self, "nickname_draft", "") or "") < 12:
                        self.nickname_draft = (self.nickname_draft or "") + ev.text
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_BACKSPACE:
                    # 失焦（已收起软键盘）时不再改草稿
                    if getattr(self, "nickname_focus", True):
                        self.nickname_draft = (self.nickname_draft or "")[:-1]
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._confirm_nickname()
                elif ev.key == pygame.K_ESCAPE:
                    # 昵称必填，ESC 只收起输入法，不允许跳过
                    self.nickname_focus = False
                    try:
                        pygame.key.stop_text_input()
                    except Exception:
                        pass

    def _confirm_nickname(self):
        import rank_score as rs
        name = (getattr(self, "nickname_draft", "") or "").strip()
        if not name:
            self.nickname_error = True
            return False
        if rs.set_player_name(self, name):
            self.nickname_prompt = False
            self.nickname_error = False
            self.nickname_focus = False
            self._nick_ime_started = False
            try:
                pygame.key.stop_text_input()
            except Exception:
                pass
            try:
                self.logger.info(f"玩家设置排行榜昵称: {name}")
            except Exception:
                pass
            return True
        self.nickname_error = True
        return False

    def _randomize_nickname(self):
        import rank_score as rs
        self.nickname_draft = rs.random_player_name()
        self.nickname_error = False
        self.nickname_focus = True
        try:
            pygame.key.start_text_input()
            self._nick_ime_started = True
        except Exception:
            pass

    def open_nickname_prompt(self):
        """设置页“修改昵称”入口：回填当前昵称并弹出模态。"""
        import rank_score as rs
        self.nickname_draft = rs._raw_player_name(self) or ""
        self.nickname_prompt = True
        self.nickname_error = False
        self.nickname_focus = True
        self._nick_ime_started = False
        try:
            pygame.key.start_text_input()
            self._nick_ime_started = True
        except Exception:
            pass

    def _handle_dev_keys(self, events):
        """处理开发者密码输入与局内调试面板开关（键盘）"""
        # v2.22.0：保存面板（命名输入）优先级最高 —— 开着它时不吃别的按键
        if getattr(self, "save_dialog_active", False):
            for ev in events:
                if ev.type == pygame.TEXTINPUT:
                    if getattr(self, "save_dialog_focus", True):
                        if len(getattr(self, "save_dialog_text", "") or "") < 20:
                            self.save_dialog_text = (getattr(self, "save_dialog_text", "") or "") + ev.text
                    continue
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_BACKSPACE:
                        self.save_dialog_text = (getattr(self, "save_dialog_text", "") or "")[:-1]
                    elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        self.confirm_save_dialog(new_slot=bool(ev.mod & pygame.KMOD_SHIFT))
                    elif ev.key == pygame.K_ESCAPE:
                        self.close_save_dialog()
                    elif ev.key == pygame.K_TAB:
                        self.save_dialog_focus = True
            return
        # v2.2.11 同屏多人房间配置：逐玩家名字输入（SDL_IME 系统输入法）
        if self.state == GameState.MULTI_ROOM_CONFIG and getattr(self, 'room_name_focus', False):
            try:
                _rpc = (getattr(self, 'room_player_cfgs', None) or {}).get(
                    getattr(self, 'room_sel_player', 1) or 1, {})
                for ev in events:
                    if ev.type == pygame.TEXTINPUT:
                        if len(_rpc.get("name", "")) < 12:
                            _rpc["name"] = (_rpc.get("name", "") or "") + ev.text
                    elif ev.type == pygame.KEYDOWN:
                        if ev.key == pygame.K_BACKSPACE:
                            _rpc["name"] = (_rpc.get("name", "") or "")[:-1]
                        elif ev.key in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_KP_ENTER):
                            self.room_name_focus = False
                            self.stop_text_input()
            except Exception:
                pass
            return
        if self.dev_input_active:
            for ev in events:
                # SDL_IME 系统输入法：TEXTINPUT 是最终合成字符事件（含中文候选），
                # 同一按键还会伴随 KEYDOWN，字符追加只走 TEXTINPUT，避免双重输入。
                # 只有输入框聚焦后才接受输入（点击输入框/回车/空格/Tab 聚焦）
                if ev.type == pygame.TEXTINPUT:
                    if self.dev_input_focused and len(self.dev_input_str) < 16:
                        self.dev_input_str += ev.text
                    continue
                if ev.type == pygame.KEYDOWN:
                    if not self.dev_input_focused:
                        # 未聚焦：回车/空格/Tab = 键盘"点击"输入框聚焦；ESC 关闭密码框
                        if ev.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_TAB):
                            self._focus_dev_input()
                        elif ev.key == pygame.K_ESCAPE:
                            self._blur_dev_input()
                            self.dev_input_active = False
                            self.dev_input_str = ""
                        continue
                    # ===== 聚焦态：接受系统输入法输入 =====
                    if ev.key == pygame.K_RETURN:
                        if self.dev_input_str == self._DEV_PASSWORD:
                            self.dev_mode = True
                            self.dev_input_active = False
                            self.dev_input_str = ""
                            self._blur_dev_input()
                            self.update_status_text = "开发者模式已开启！局内按 F9~F12 打开 P1~P4 调试面板"
                        else:
                            self.dev_input_active = False
                            self.dev_input_str = ""
                            self._blur_dev_input()
                            self.update_status_text = "密码错误，请重试（连点版本号重新输入）"
                    elif ev.key == pygame.K_BACKSPACE:
                        self.dev_input_str = self.dev_input_str[:-1]
                    elif ev.key == pygame.K_ESCAPE:
                        self._blur_dev_input()
            return
        for ev in events:
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F9:
                if self.state == GameState.PLAYING and self.dev_mode:
                    # v2.5.8：F9 切换 P1 面板（各自独立）
                    self._dev_toggle_panel(1)
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F10:
                if self.state == GameState.PLAYING and self.dev_mode:
                    # F10 切换 P2 面板
                    self._dev_toggle_panel(2)
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F11:
                if self.state == GameState.PLAYING and self.dev_mode:
                    if ev.mod & pygame.KMOD_CTRL:
                        # 旧版 F11 直接召唤伪神；v2.22.8 起 F11 让给 P3 面板，
                        # 伪神召唤保留为 Ctrl+F11（面板里也有"召唤伪神"按钮）。
                        try:
                            from zombie_pkg.mix_falsegod import summon_falsegod
                            _st = summon_falsegod(self)
                            self.update_status_text = ("伪神已降临" if _st else "伪神已在场")
                        except Exception as _e:
                            self.update_status_text = f"召唤失败: {_e}"
                    else:
                        # v2.22.8：F11 切换 P3 面板
                        self._dev_toggle_panel(3)
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F12:
                # v2.22.8：F12 切换 P4 面板
                if self.state == GameState.PLAYING and self.dev_mode:
                    self._dev_toggle_panel(4)
            # v2.15.3：P2 键控点按锁存（get_pressed 在极短点按/掉帧时采不到）
            if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_j, pygame.K_k):
                self._p2_key_shoot_latch = 0.12
            # v2.2.0 争分夺秒：K 键主动结算关卡
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_k:
                _ms = getattr(self, '_settle_race_manual', None)
                if _ms is not None:
                    _ms()

    def start_text_input(self):
        """唤起系统输入法（SDL_IME），供网络IP输入框/开发者密码框使用"""
        try:
            pygame.key.start_text_input()
        except Exception:
            pass

    def stop_text_input(self):
        """收起系统输入法"""
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass

    def _focus_dev_input(self):
        """聚焦开发者密码输入框：激活系统输入法（SDL_IME），开始接受输入"""
        if not self.dev_input_active:
            return
        self.dev_input_focused = True
        try:
            pygame.key.start_text_input()
        except Exception:
            pass

    def _blur_dev_input(self):
        """失焦：关闭系统输入法候选框，不再接受输入"""
        self.dev_input_focused = False
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass

    # ================================================================
    # v2.5.8 开发者面板（多人化）：每玩家一份独立面板
    # ================================================================
    def _rebuild_dev_buttons(self, index=1):
        """重建某玩家（1~4）的调试面板按钮（依据当前 dev 状态）

        v2.5.8：面板按玩家独立——P1/P2 各开各的，互不影响。
        新增：无敌开关、抗尸（免疫僵尸不免疫玩家）、传送目标、立即传送、
              PvP 秒杀敌对。
        """
        # Button 已在 game.py 顶部 from ui import 导入
        st = self._dev_state(index)
        pvp = bool(getattr(self.config, 'pvp_enabled', False))
        specs = [
            (f"无敌:{'开' if st.god else '关'}", (60, 60, 220), "god"),
            (f"抗尸:{'开' if st.zombie_immune else '关'}", (150, 95, 40), "zombie_immune"),
            (f"禁刷怪:{'开' if st.disable_zombie_spawn else '关'}", (120, 100, 140), "disable_spawn"),
            (f"倍率:x{self.dev_time_scale}", (40, 140, 80), "time_scale"),
            (f"TP:{st.tp_target_label}", (70, 60, 160), "tp_target"),
            ("立即传送", (40, 120, 150), "tp_now"),
        ]
        if pvp:
            specs.append(("秒杀敌对", (190, 60, 60), "kill_hostile"))
        # v2.9.31 开发者模式：指定升级哪个技能（循环切换目标技能 + 技能+1）
        player = self._dev_player_entity(index)
        try:
            _tgts = self._dev_skill_targets(player)
            _cur_sk = None
            if player is not None and _tgts:
                _pick_t = _tgts[int(getattr(st, "skill_pick", 0)) % len(_tgts)]
                _cur_sk = player.skill_tree.get_skill(_pick_t)
            if _cur_sk is not None:
                specs.append((f"技能:{_cur_sk.name} Lv{_cur_sk.current_level}",
                              (70, 110, 200), "skill_cycle"))
                specs.append(("技能+1", (60, 180, 120), "skill_up"))
        except Exception:
            pass
        # v2.22.7-internal6：开发者面板可指认要刷新的 Boss（0=随机）
        try:
            from config import EnemyType as _ETB
            _boss_choices = [
                ("随机", None), ("龙某", _ETB.BOSS_LONG), ("向某", _ETB.BOSS_XIANG),
                ("白垩-7", _ETB.BOSS_MUTANT), ("第一执政", _ETB.BOSS_QUEEN),
                ("铁砧T-04", _ETB.BOSS_TITAN), ("王某", _ETB.BOSS_WANG),
                ("A-150", _ETB.BOSS_A150),
                ("伪神", _ETB.BOSS_FALSEGOD),
            ]
            _bp = int(getattr(st, "boss_pick", 0) or 0) % len(_boss_choices)
            specs.append((f"Boss:{_boss_choices[_bp][0]}", (150, 70, 180), "boss_cycle"))
        except Exception:
            pass
        specs += [
            ("生成Boss", (180, 60, 60), "spawn_boss"),
            ("立即下一尸潮", (190, 120, 60), "horde_next"),
            ("结束当前尸潮", (120, 90, 60), "horde_end"),
            ("召唤伪神", (200, 80, 160), "spawn_falsegod"),
            ("生成精英", (120, 80, 160), "spawn_elite"),
            ("生成小怪", (90, 130, 80), "spawn_zombie"),
            ("清空敌人", (120, 120, 130), "clear_enemies"),
            ("+5000金币", (200, 170, 60), "coins"),
            ("+5000经验", (90, 160, 200), "exp"),
            ("满血满弹", (60, 200, 120), "full_heal"),
            # v2.18.0 开发者便利项
            ("全部满级", (120, 230, 190), "max_all_skills"),
            ("投掷物全满", (200, 200, 110), "fill_throwables"),
            (f"无限子弹:{'开' if st.infinite_ammo else '关'}", (110, 190, 230), "infinite_ammo"),
            (f"无开火间隔:{'开' if st.no_fire_delay else '关'}", (230, 150, 110), "no_fire_delay"),
            ("直接下一章", (200, 120, 60), "next_chapter"),
            ("关闭面板", (130, 60, 60), "close"),
        ]
        btns = []
        for text, color, act in specs:
            b = Button(0, 0, 150, 36, text, color=color)
            b.dev_action = act
            btns.append(b)
        st.buttons = btns
        return btns

    def _dev_skill_targets(self, player=None):
        """开发者面板可指定升级的技能列表。

        v2.9.33：改为直接遍历该玩家技能树里的**全部技能（含被动）**，
        旧版只列 22 个主动技能名，被动技能（生命/伤害/射速/护甲…）无法升级。
        """
        from config import SkillType as _ST
        _pl = player if player is not None else getattr(self, "player", None)
        try:
            _skills = list(getattr(_pl.skill_tree, "skills", []) or [])
            if _skills:
                return [s.skill_type for s in _skills]
        except Exception:
            pass
        _names = ("HEALTH_UP", "SPEED_UP", "DAMAGE_UP", "FIRE_RATE_UP", "RELOAD_UP",
                  "CRIT_CHANCE_UP", "CRIT_DAMAGE_UP", "LIFE_STEAL", "ARMOR_UP",
                  "PICKUP_RANGE", "EXP_BOOST", "COOLDOWN_REDUCTION",
                  "DASH", "GRENADE", "AIRSTRIKE", "TURRET", "GRAPPLE_PULL",
                  "TIME_SLOW", "OVERLOAD", "BLINK", "BLACK_HOLE", "ICE_NOVA",
                  "CHAIN_LIGHTNING", "BERSERK", "PHANTOM_STRIKE", "MEDIC_POD",
                  "FEARLESS_CHARGE", "WAR_CRY", "PURIFY", "RIOT_GEAR",
                  "SCYTHE_DANCE", "MINIGUN_OVERDRIVE", "RAILGUN_ANNIHILATION",
                  "PLASMA_OVERLOAD", "VEHICLE_SUMMON", "SCAN", "ENERGY_MIRROR",
                  "NIRVANA_ECHO", "BULWARK", "ARTILLERY")
        _out = []
        for _n in _names:
            _v = getattr(_ST, _n, None)
            if _v is not None:
                _out.append(_v)
        return _out

    def _dev_layout(self, index=1):
        """面板布局参数：按钮尺寸 / 顶部 / 可视高度 / 内容总高。

        v2.18.0：按钮已经多到一屏放不下了（旧版会把 24 个按钮硬塞进半屏，
        手机端直接糊成一片）。现在改成**单列 + 竖向滑动栏**：一屏只放得下几行，
        手指在左侧滑轨上拖动（或滚轮）就能翻到后面那一截。
        """
        rect = self._dev_viewport_rect(index)
        rx, ry, rw, rh = rect
        bw, bh, gap = 150, 36, 7
        spacing = bh + gap
        top = ry + self.DEV_PANEL_TOP
        avail = max(bh, (ry + rh - 12) - top)
        st = self._dev_state(index)
        n = max(1, len(st.buttons))
        content_h = n * spacing
        return {"rect": rect, "x": rx + rw - bw - 10, "top": top,
                "bw": bw, "bh": bh, "gap": gap, "spacing": spacing,
                "avail": avail, "content_h": content_h,
                "max_scroll": max(0.0, content_h - avail)}

    def _dev_scroll_to(self, index, value):
        st = self._dev_state(index)
        lay = self._dev_layout(index)
        st.scroll = max(0.0, min(float(lay["max_scroll"]), float(value)))
        return st.scroll

    def _dev_scroll_rail_rect(self, index=1):
        lay = self._dev_layout(index)
        x = lay["x"] - 16
        return pygame.Rect(int(x), int(lay["top"]), 12, int(lay["avail"]))

    def _dev_toggle_panel(self, index=1):
        """切换某槽位（1~4）的开发者面板；该槽位无玩家时给出提示。"""
        try:
            idx = int(index)
        except Exception:
            idx = 1
        if self._dev_player_entity(idx) is None:
            self.update_status_text = f"当前没有 P{idx}（同屏多人模式才有）"
            return False
        st = self._dev_state(idx)
        st.panel_open = not st.panel_open
        if st.panel_open:
            # v2.22.8：打开面板会接管触摸，先清掉该槽位摇杆/按键，避免老摇杆卡死
            try:
                self._reset_touch_state_for("P%d" % idx)
            except Exception:
                pass
            try:
                self._rebuild_dev_buttons(idx)
            except Exception:
                pass
        return True

    def _dev_chip_rect(self, index=1):
        """每个视口右上角的小型 DEV 入口按钮（鼠标/触摸可点，P1~P4 通用）。"""
        r = self._dev_viewport_rect(index)
        w, h = 56, 22
        return pygame.Rect(int(r.right - w - 8), int(r.y + 6), w, h)

    def _dev_chip_clicked(self, index, mouse_pos, mouse_pressed, touch_events):
        """芯片点击：鼠标按下沿触发 + 触摸抬起触发（避免按住连发）。"""
        try:
            r = self._dev_chip_rect(index)
        except Exception:
            return False
        held = getattr(self, "_dev_chip_mouse_down", None)
        if not isinstance(held, dict):
            held = {}
        try:
            down = bool(mouse_pressed and len(mouse_pressed) > 0 and mouse_pressed[0])
        except Exception:
            down = False
        was = bool(held.get(index, False))
        clicked = bool(down and not was and r.collidepoint(mouse_pos))
        held[index] = down
        self._dev_chip_mouse_down = held
        for te in (touch_events or []):
            try:
                if te.get("type") == "up" and r.collidepoint(te.get("pos", (-1, -1))):
                    clicked = True
            except Exception:
                continue
        return clicked

    def _dev_panel_positions(self, index=1):
        """面板按钮的全局屏幕坐标（单列 + 竖向滚动）"""
        st = self._dev_state(index)
        lay = self._dev_layout(index)
        self._dev_scroll_to(index, st.scroll)
        out = []
        for i in range(len(st.buttons)):
            y = lay["top"] + i * lay["spacing"] - float(st.scroll)
            out.append((int(lay["x"]), int(y)))
        return out

    def _update_dev_panel(self, mouse_pos, mouse_pressed, touch_events, scale):
        """局内调试面板：按钮点击检测与功能执行（逐玩家独立面板）"""
        if not self.dev_mode:
            return
        # v2.22.8：每个视口右上角的 DEV 芯片，面板全关时也能点开 P1~P4。
        for idx in self._dev_local_slots():
            try:
                if self._dev_chip_clicked(idx, mouse_pos, mouse_pressed, touch_events):
                    self._dev_toggle_panel(idx)
            except Exception:
                continue
        for idx in (1, 2, 3, 4):
            st = self._dev_state(idx)
            if not st.panel_open:
                continue
            if not st.buttons:
                self._rebuild_dev_buttons(idx)
            pos = self._dev_panel_positions(idx)
            rect = self._dev_viewport_rect(idx)
            rail = self._dev_scroll_rail_rect(idx)
            lay = self._dev_layout(idx)
            # v2.18.0 滑动栏：滚轮（桌面）或按住滑轨拖动（手机）
            for te in list(touch_events or []):
                try:
                    _ty = str(te.get("type", ""))
                    _tp = te.get("pos", (-1, -1))
                    if _ty == "wheel" and rect.collidepoint(_tp):
                        self._dev_scroll_to(idx, st.scroll - float(te.get("dy", 0) or 0) * 46.0)
                    elif _ty == "down" and rail.collidepoint(_tp):
                        st.scroll_drag = te.get("id", -1)
                        st.scroll_drag_y = _tp[1]
                        st.scroll_drag_track = float(max(1, rail.height))
                    elif _ty == "move" and st.scroll_drag is not None and st.scroll_drag == te.get("id", None):
                        _dy = _tp[1] - st.scroll_drag_y
                        st.scroll_drag_y = _tp[1]
                        _ratio = float(lay["content_h"]) / float(max(1, rail.height))
                        self._dev_scroll_to(idx, st.scroll + _dy * _ratio)
                    elif _ty == "up" and st.scroll_drag is not None and st.scroll_drag == te.get("id", None):
                        st.scroll_drag = None
                except Exception:
                    continue
            _top = lay["top"]
            _bot = lay["top"] + lay["avail"]
            for i, btn in enumerate(st.buttons):
                if i >= len(pos):
                    break
                btn.base_x, btn.base_y = pos[i]
                # 滚出可视区的按钮不参与命中（否则点到的是看不见的按钮）
                if pos[i][1] < _top - 4 or pos[i][1] + lay["bh"] > _bot + 4:
                    continue
                # 注意：坐标已是屏幕像素，Button 内部不再缩放（传 scale=1.0）
                if btn.update(mouse_pos, mouse_pressed, touch_events, 1.0):
                    self._dev_action(idx, getattr(btn, 'dev_action', ''))

    def _dev_notify(self, index, text, color=(200, 200, 210)):
        """在指定玩家头顶显示提示"""
        try:
            p = self._dev_player_entity(index)
            if p is None:
                return
            self.floating_texts.append(FloatingText(p.x, p.y - 40, text, color=color, lifetime=1.5))
        except Exception:
            pass

    def _dev_action(self, index=1, action=""):
        """执行调试面板按钮动作（index = 面板所属玩家序号）"""
        try:
            idx = int(index or 1)
        except Exception:
            idx = 1
        st = self._dev_state(idx)
        player = self._dev_player_entity(idx)
        if action == "god":
            st.god = not st.god
            st.apply_to(player)
            self._dev_notify(idx, f"{st.label} 无敌:{'开' if st.god else '关'}", (120, 160, 255))
        elif action == "zombie_immune":
            st.zombie_immune = not st.zombie_immune
            st.apply_to(player)
            self._dev_notify(idx, f"{st.label} 抗尸:{'开' if st.zombie_immune else '关'}", (255, 170, 90))
        elif action == "disable_spawn":
            st.disable_zombie_spawn = not st.disable_zombie_spawn
            self._dev_notify(idx, f"{st.label} 禁刷怪:{'开' if st.disable_zombie_spawn else '关'}", (180, 140, 200))
        elif action == "skill_cycle":
            _tgts = self._dev_skill_targets(player)
            if _tgts:
                st.skill_pick = (int(getattr(st, "skill_pick", 0)) + 1) % len(_tgts)
                self._rebuild_dev_buttons(idx)
        elif action == "skill_up":
            _tgts = self._dev_skill_targets(player)
            if _tgts and player is not None:
                _t = _tgts[int(getattr(st, "skill_pick", 0)) % len(_tgts)]
                _sk = player.skill_tree.get_skill(_t)
                if _sk is not None:
                    if _sk.current_level < _sk.max_level:
                        _sk.current_level += 1
                        self._dev_notify(idx, f"{_sk.name} → Lv{_sk.current_level}", (120, 230, 170))
                    else:
                        self._dev_notify(idx, f"{_sk.name} 已满级", (230, 200, 120))
                    try:
                        if hasattr(player, "_update_stats"):
                            player._update_stats()
                    except Exception:
                        pass
                self._rebuild_dev_buttons(idx)
        elif action == "time_scale":
            self.dev_time_scale = {1.0: 2.0, 2.0: 4.0, 4.0: 0.5, 0.5: 1.0}.get(self.dev_time_scale, 1.0)
        elif action == "tp_target":
            seq = [0] + self._dev_tp_targets(idx)
            try:
                pos = seq.index(st.tp_target)
            except ValueError:
                pos = 0
            st.tp_target = seq[(pos + 1) % len(seq)]
            self._dev_notify(idx, f"传送目标: {st.tp_target_label}", (150, 220, 255))
        elif action == "tp_now":
            ok, msg = self._dev_teleport_to(idx, st.tp_target)
            self._dev_notify(idx, msg if ok else msg, (120, 230, 180) if ok else (255, 140, 140))
        elif action == "kill_hostile":
            n = self._dev_kill_hostile_players(idx)
            self._dev_notify(idx, f"秒杀敌对玩家 x{n}", (255, 120, 120))
        elif action == "horde_next":
            # v2.9.43：立即开始下一波尸潮（跳过冷却倒计时）
            try:
                _hm = self.horde_manager
                if getattr(_hm, "falsegod_lock", False):
                    self._dev_notify(idx, "伪神在场：尸潮已冻结", (220, 200, 255))
                else:
                    if _hm.horde_active:
                        _hm.horde_active = False
                    _hm.timer = 0.0
                    _hm.update(0.016)
                    self._dev_notify(idx, f"下一波尸潮开始（第 {_hm.horde_count} 波）",
                                     (220, 180, 120))
            except Exception as _e:
                logger.log_exception(_e)
                self._dev_notify(idx, "操作失败", (255, 140, 140))
        elif action == "horde_end":
            # v2.9.43：立即结束当前尸潮（回到冷却阶段）
            try:
                _hm = self.horde_manager
                if getattr(_hm, "falsegod_lock", False):
                    self._dev_notify(idx, "伪神在场：尸潮已冻结", (220, 200, 255))
                elif not _hm.horde_active:
                    self._dev_notify(idx, "当前没有尸潮", (200, 200, 210))
                else:
                    _hm.horde_active = False
                    _hm.timer = _hm._get_current_horde_cooldown()
                    _hm.boss_spawned_this_horde = False
                    _hm.spawn_timer = 0.0
                    self._dev_notify(idx, "当前尸潮已强制结束", (180, 220, 200))
            except Exception as _e:
                logger.log_exception(_e)
                self._dev_notify(idx, "操作失败", (255, 140, 140))
        elif action == "spawn_falsegod":
            # v2.9.35：开发者面板召唤伪神（王车易位 Boss）
            try:
                from zombie_pkg.mix_falsegod import summon_falsegod
                _fg = summon_falsegod(self, player.x if player is not None else None,
                                      (player.y - 200) if player is not None else None)
                self._dev_notify(idx, "伪神降临（4 使徒）" if _fg else "伪神已在场",
                                 (230, 220, 255))
            except Exception as _e:
                logger.log_exception(_e)
                self._dev_notify(idx, "召唤失败", (255, 140, 140))
        elif action == "boss_cycle":
            try:
                from config import EnemyType as _ETB
                _n = 9
                st.boss_pick = (int(getattr(st, "boss_pick", 0) or 0) + 1) % _n
                self._rebuild_dev_buttons(idx)
            except Exception:
                pass
        elif action == "spawn_boss":
            from config import EnemyType as _ET
            bs = [_ET.BOSS_LONG, _ET.BOSS_XIANG, _ET.BOSS_MUTANT, _ET.BOSS_QUEEN,
                  _ET.BOSS_TITAN, _ET.BOSS_WANG, _ET.BOSS_A150,
                  _ET.BOSS_FALSEGOD]
            import random as _r
            # v2.22.8：面板指定了 Boss 就刷指定的；“随机”才从全表抽取
            et = None
            try:
                _choices = [None, _ET.BOSS_LONG, _ET.BOSS_XIANG, _ET.BOSS_MUTANT,
                            _ET.BOSS_QUEEN, _ET.BOSS_TITAN, _ET.BOSS_WANG,
                            _ET.BOSS_A150, _ET.BOSS_FALSEGOD]
                _bp = int(getattr(st, "boss_pick", 0) or 0)
                if 0 < _bp < len(_choices):
                    et = _choices[_bp]
            except Exception:
                et = None
            if et is None:
                et = _r.choice(bs)
            _px = player.x if player is not None else self.player.x
            _py = player.y if player is not None else self.player.y
            e = Enemy(_px + _r.randint(-100, 100), _py + _r.randint(-100, 100), et, 1, self.config.difficulty)
            self.enemies.append(e)
            if et == _ET.BOSS_FALSEGOD:
                from zombie_pkg.mix_falsegod import spawn_falsegod_encounter
                spawn_falsegod_encounter(self, e)
            self.floating_texts.append(FloatingText(e.x, e.y, f"生成 {getattr(e, 'name', '')}", color=(255, 80, 80), lifetime=2.0))
        elif action == "spawn_elite":
            import random as _r
            from config import EnemyType as _ET
            ets = [_ET.ELITE_BRUTE, _ET.ELITE_ASSASSIN, _ET.ELITE_SORCERER, _ET.ELITE_GUARDIAN]
            _px = player.x if player is not None else self.player.x
            _py = player.y if player is not None else self.player.y
            for _ in range(5):
                e = Enemy(_px + _r.randint(-150, 150), _py + _r.randint(-150, 150), _r.choice(ets), 1, self.config.difficulty)
                self.enemies.append(e)
        elif action == "spawn_zombie":
            import random as _r
            from config import EnemyType as _ET
            ets = [_ET.ZOMBIE_NORMAL, _ET.ZOMBIE_FAST, _ET.ZOMBIE_CRAWLER, _ET.ZOMBIE_RANGED]
            _px = player.x if player is not None else self.player.x
            _py = player.y if player is not None else self.player.y
            for _ in range(12):
                e = Enemy(_px + _r.randint(-200, 200), _py + _r.randint(-200, 200), _r.choice(ets), 1, self.config.difficulty)
                self.enemies.append(e)
        elif action == "clear_enemies":
            self.enemies.clear()
            # v2.9.44：清空敌人必须连伪神的领域圈/处决圈/走廊/特效一起抹掉，
            # 否则本体会从敌人列表消失，但 update_falsegod 还在跑，圈留在场上。
            try:
                from zombie_pkg.mix_falsegod import clear_falsegod_scene
                clear_falsegod_scene(self)
            except Exception:
                pass
            self._dev_notify(idx, "已清空敌人（伪神圈一并清除）", (200, 200, 210))
        elif action == "coins":
            try:
                self.records.add_coins(5000)
            except Exception:
                pass
            self._dev_notify(idx, "+5000金币", (255, 215, 0))
        elif action == "exp":
            if player is not None:
                player.gain_exp(5000)
            self._dev_notify(idx, "+5000经验", (90, 200, 240))
        elif action == "full_heal":
            if player is not None:
                player.hp = player.max_hp
                for w in player.weapons:
                    if hasattr(w, 'current_ammo') and w.current_ammo != "Inf":
                        w.current_ammo = w.max_ammo
            self._dev_notify(idx, "已回复满", (60, 220, 120))
        elif action == "next_chapter":
            # v2.1.6：开发者"直接下一章"——仅故事模式生效，其余模式提示
            if self.config.game_mode == GameMode.STORY:
                try:
                    self._advance_to_next_map()
                except Exception as _e:
                    logger.warning(f"下一章失败: {_e}")
            else:
                self._dev_notify(idx, "仅故事模式可用", (200, 200, 210))
        elif action == "max_all_skills":
            # v2.18.0：把该玩家技能树上所有技能一次点到满级
            try:
                _n = 0
                for _sk in list(getattr(getattr(player, "skill_tree", None), "skills", []) or []):
                    if int(getattr(_sk, "current_level", 0) or 0) < int(getattr(_sk, "max_level", 1) or 1):
                        _sk.current_level = int(getattr(_sk, "max_level", 1) or 1)
                        _n += 1
                if player is not None and hasattr(player, "_update_stats"):
                    player._update_stats()
                self._dev_notify(idx, f"全部技能满级（{_n} 项）", (120, 240, 190))
            except Exception as _e:
                logger.log_exception(_e)
                self._dev_notify(idx, "满级失败", (255, 140, 140))
        elif action == "fill_throwables":
            # v2.18.0：投掷物（燃烧/烟雾/集束/EMP/地雷）一次补满
            try:
                if player is not None:
                    _tv = getattr(player, "throwables", None)
                    if not isinstance(_tv, dict):
                        _tv = {}
                        player.throwables = _tv
                    for _k in ("incendiary", "smoke", "cluster", "emp", "mine"):
                        _tv[_k] = max(int(_tv.get(_k, 0) or 0), 9)
                self._dev_notify(idx, "投掷物已补满", (220, 220, 130))
            except Exception as _e:
                logger.log_exception(_e)
        elif action == "infinite_ammo":
            st.infinite_ammo = not st.infinite_ammo
            st.apply_to(player)
            self._dev_notify(idx, f"无限子弹:{'开' if st.infinite_ammo else '关'}", (110, 200, 240))
        elif action == "no_fire_delay":
            st.no_fire_delay = not st.no_fire_delay
            st.apply_to(player)
            self._dev_notify(idx, f"无开火间隔:{'开' if st.no_fire_delay else '关'}", (235, 160, 110))
        elif action == "close":
            st.panel_open = False
        # 状态文字可能变了 → 重建按钮
        if action != "close":
            self._rebuild_dev_buttons(idx)

    def _handle_keydown(self, key):
        import time
        # v2.10.0 联机聊天/输入框聚焦时，键盘只用于打字，不触发技能/暂停热键
        if getattr(self, "net_field", None):
            return
        # v2.22.0：「乘坐」/「取消」键（格挡系统 v2.9.31 已删除，这两个键位改作他用）
        #   P1 → keybind 的 board / cancel（默认 B / X）
        #   P2 → 固定 M（乘坐）/ N（取消），不与 P1 冲突
        try:
            if self.state == GameState.PLAYING:
                import keybind as _kb2
                if key == pygame.K_m and self.is_multiplayer_active():
                    self._try_board(getattr(self, 'player2', None))
                    return
                if key == pygame.K_n and self.is_multiplayer_active():
                    self._cancel_aim_for(getattr(self, 'player2', None))
                    return
                if _kb2.is_action_key("board", key):
                    self._try_board(getattr(self, 'player', None))
                    return
                if _kb2.is_action_key("cancel", key):
                    self._cancel_aim_for(getattr(self, 'player', None))
                    return
        except Exception:
            pass
        # Mod 按键钩子：返回 True 则阻止默认处理
        try:
            results = trigger_hook(HOOK_KEYDOWN, key)
            if any(r is True for r in results):
                return
        except Exception:
            pass
        # v2.20.2：安卓返回键优先处理（不依赖具体页面各自实现）
        _ab = getattr(pygame, "K_AC_BACK", None)
        if _ab is not None and key == _ab:
            if self.state == GameState.KEYMAP:
                self.keymap_await = None
                self.config.save()
                self.state = GameState.SETTINGS
                return
            if self.state == GameState.SETTINGS:
                self.config.save()
                if getattr(self, "settings_from_pause", False):
                    self.settings_from_pause = False
                    self.state = GameState.PAUSED
                else:
                    self.state = GameState.MENU
                return

        if self.state == GameState.PLAYING:
            # v2.20.1：可自定义键位（设置 → 按键映射）。方向键/ESC/F9-F12 仍为固定兜底。
            import keybind as _kb
            # 单武器模式：删除武器切换键控（K1/K2/K3/R 不再切武器）
            if _kb.is_action_key("switch_skill", key):
                # Tab：短按切换下一个技能（非观战模式且玩家可操作时）
                if self.player.can_act():
                    unlocked = self._get_unlocked_skills()
                    if len(unlocked) > 0:
                        current_idx = unlocked.index(self.selected_skill) if self.selected_skill in unlocked else -1
                        next_idx = (current_idx + 1) % len(unlocked)
                        self.selected_skill = unlocked[next_idx]
                        skill = self.player.skill_tree.get_skill(self.selected_skill)
                        self.floating_texts.append(FloatingText(
                            self.player.x, self.player.y - 40,
                            f"技能: {skill.name if skill else '空'}", color=GOLD, lifetime=1.5
                        ))
            elif _kb.is_action_key("skill_tree", key):
                # 技能树键（默认 T）
                self.prev_state = self.state
                self.state = GameState.SKILL_TREE
                self.skill_tree_renderer.show()
            elif _kb.is_action_key("skill", key):
                import time
                self.key_g_press_start = time.time()
                self.key_g_held = True
                self.g_aim_started = False
                self.skill_caster.is_aiming = False
                # 只记录按下，不释放技能
            elif _kb.is_action_key("throw", key):
                # 投掷物键（默认 Q，短按快投/长按瞄准）
                import time
                self.key_q_press_start = time.time()
                self.key_q_held = True
                self.q_aim_started = False
                self.throwable_caster.is_aiming = False
            elif _kb.is_action_key("switch_throwable", key):
                # 切换投掷物类型（默认 E）
                if self.player.can_act():
                    self._cycle_throwable()
            elif key == pygame.K_p:
                # P：P2 切换投掷物类型（v2.2.9）
                if self.multiplayer_mode == "same_screen" and self.player2:
                    try:
                        self._cycle_p2_throwable(self.player2)
                    except Exception:
                        pass
            elif key == pygame.K_u:
                # U：P2 技能（短按快放，长按预瞄释放）
                if self.multiplayer_mode == "same_screen" and self.player2:
                    import time as _t
                    self.key_u_press_start = _t.time()
                    self.key_u_held = True
                    self.u_aim_started = False
                    if self.p2_controls:
                        self.p2_controls["skill_caster"].is_aiming = False
            elif key == pygame.K_f:
                    pass
            elif key == pygame.K_v:
                # v2.9.31：旧 V 键脉冲扫描已删除，扫描并入主动技能「战术扫描」
                pass
            elif key == pygame.K_ESCAPE:
                self.state = GameState.PAUSED
        elif self.state == GameState.PAUSED:
            if key == pygame.K_ESCAPE:
                self.state = GameState.PLAYING
        elif self.state == GameState.RUNE_VIEW:
            if key == pygame.K_ESCAPE:
                self.state = GameState.PAUSED
                self.rune_selected = None
        elif self.state == GameState.HUD_EDIT:
            if key == pygame.K_ESCAPE:
                self.state = GameState.SETTINGS
                getattr(self, "sync_settings_sliders", lambda: None)()
        elif self.state == GameState.SETTINGS:
            if key == pygame.K_ESCAPE:
                self.config.save()
                if getattr(self, 'settings_from_pause', False):
                    self.settings_from_pause = False
                    self.state = GameState.PAUSED
                else:
                    self.state = GameState.MENU
        elif self.state == GameState.RECORDS:
            if key == pygame.K_ESCAPE:
                self.state = GameState.MENU
        elif self.state == GameState.CODEX:
            if key == pygame.K_ESCAPE:
                self.state = GameState.MENU
                self.codex_scroll = 0
                self.codex_selected = None
        elif self.state == GameState.SKILL_TREE:
            if key == pygame.K_ESCAPE or key == pygame.K_t:
                self.state = getattr(self, 'prev_state', GameState.PLAYING)
                self.skill_tree_renderer.hide()
            elif key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
                if hasattr(self, 'skill_tree_renderer'):
                    self.skill_tree_renderer.handle_key(key)
        elif self.state == GameState.TEXT_VIEWER:
            if key == pygame.K_ESCAPE or key == pygame.K_e or key == pygame.K_RETURN or key == pygame.K_SPACE:
                self.state = getattr(self, 'prev_state', GameState.PLAYING)
                self.current_viewing_text = None
        elif self.state == GameState.STORY_ARCHIVE:
            if key == pygame.K_ESCAPE:
                self.state = GameState.MENU
                self.story_archive_scroll = 0
                self.story_archive_selected = None
        elif self.state == GameState.MOD_MANAGER:
            if key == pygame.K_ESCAPE:
                self.state = GameState.MENU
                self.mod_manager_scroll = 0
                self.mod_selected = None
        elif self.state == GameState.KEYMAP:
            # v2.20.1：改键。等待状态下任意键即绑定；Esc 取消。
            import keybind as _kb
            _act = getattr(self, "keymap_await", None)
            # v2.20.2：安卓硬件/手势返回（pygame 映射为 K_AC_BACK）也要能退出去，
            # 真机上没有 Esc 键，旧版进了这页就只能杀进程。
            _back = getattr(pygame, "K_AC_BACK", None)
            if _back is not None and key == _back and not _act:
                self.config.save()
                self.state = GameState.SETTINGS
                return
            if _act:
                if key == pygame.K_ESCAPE or (_back is not None and key == _back):
                    self.keymap_await = None
                    return
                ok, dropped = _kb.set_binding(_act, key)
                if ok:
                    self.update_status_text = "%s → %s" % (
                        _kb.label_of(_act), _kb.key_name(key))
                    if dropped:
                        self.update_status_text += "（%s 已自动换键）" % _kb.label_of(dropped)
                self.keymap_await = None
                return
            elif key == pygame.K_ESCAPE:
                self.config.save()
                self.state = GameState.SETTINGS
                getattr(self, "sync_settings_sliders", lambda: None)()
        elif self.state == GameState.UPDATE:
            if key == pygame.K_ESCAPE:
                self.state = GameState.MENU
        elif self.state == GameState.UPDATE_NOTES:
            if key == pygame.K_ESCAPE:
                self.state = GameState.MENU


    def _handle_setup_click(self, pos):
        """v2.9.0 分阶段开局：点击下一步 / 上一步"""
        try:
            _nr = getattr(self, "setup_next_rect", None)
            _br = getattr(self, "setup_back_rect", None)
            from config import GameState as _GS
            if _nr is not None and _nr.collidepoint(pos):
                _nx = self.setup_next()
                if _nx is None:
                    try:
                        self.start_game()
                    except Exception:
                        pass
                else:
                    _st = self.setup_state_for(_nx)
                    if _st is not None:
                        self.state = _st
                return True
            if _br is not None and _br.collidepoint(pos):
                _pv = self.setup_back()
                _st = self.setup_state_for(_pv)
                if _st is not None:
                    self.state = _st
                return True
        except Exception:
            pass
        return False



    def _handle_replay_list_click(self, pos):
        """v2.9.1 回放列表：播放 / 删除 / 返回"""
        try:
            _rs = getattr(self, 'replay_list_rects', None) or {}
            from config import GameState as _GS
            _b = _rs.get('back')
            if _b is not None and _b.collidepoint(pos):
                self.state = _GS.MENU
                return True
            for _k, _v in _rs.items():
                if _k == 'back' or not isinstance(_v, tuple):
                    continue
                _pr, _dr, _path = _v
                if _pr.collidepoint(pos):
                    try:
                        if self.load_saved_replay(_path):
                            return True
                    except Exception:
                        pass
                elif _dr.collidepoint(pos):
                    try:
                        self.delete_saved_replay(_path)
                        return True
                    except Exception:
                        pass
        except Exception:
            pass
        return False


    def _handle_keyup(self, key):
        # v2.22.0：格挡抬键处理已随格挡系统一起删除（B/M 现用于乘坐/取消，按下即生效）
        import time
        # 技能树方向键释放
        if self.state == GameState.SKILL_TREE and hasattr(self, 'skill_tree_renderer'):
            self.skill_tree_renderer.handle_key_up(key)
            return
        if self.state != GameState.PLAYING:
            return
        import keybind as _kb
        if _kb.is_action_key("skill", key):
            hold_time = time.time() - self.key_g_press_start
            self.key_g_held = False
            self.skill_caster.is_aiming = False #松开关闭瞄准标记

            if not self.player.can_act():
                self.g_aim_started = False
                self.player.riot_gear.end_aim()
                return

            # v2.2.3 载具存活时长按 G 退出载具；短按提示（不误触）
            # v2.5.7 修复：只有当前技能为「载具召唤」时长按才退出载具；其它技能照常释放
            _veh = getattr(self.player, 'vehicle', None)
            if _veh is not None and _veh.alive and self.selected_skill == SkillType.VEHICLE_SUMMON:
                if hold_time >= self.key_g_long_threshold:
                    self._exit_vehicle(self.player)
                else:
                    self.floating_texts.append(FloatingText(
                        self.player.x, self.player.y - 50, "长按技能键退出载具", (160, 160, 160), 1.2))
                self.g_aim_started = False
                self.player.riot_gear.end_aim()
                return

            # v2.10.5：联机客户端按 G 不在本地施法（本地没有僵尸/伤害权威，
            # 而且技能 CD 只在主机算），改为排队发给主机。
            if getattr(self, "net_role", None) == "client":
                if hold_time < self.key_g_long_threshold:
                    _ang = math.radians(float(getattr(self.player, "facing_angle", 0.0) or 0.0))
                    self._net_queue_skill(_ang, 1.0)
                else:
                    self._net_queue_skill(self.skill_caster.angle,
                                          getattr(self.skill_caster, "distance_ratio", 1.0))
                self.g_aim_started = False
                try:
                    self.player.riot_gear.end_aim()
                except Exception:
                    pass
                return

            selected_skill = self.selected_skill
            if hold_time < self.key_g_long_threshold:
                # --------短按快放--------
                if selected_skill == SkillType.RIOT_GEAR:
                    riot_skill = self.player.skill_tree.get_skill(SkillType.RIOT_GEAR)
                    if riot_skill is not None and riot_skill.current_level > 0:
                        cd_mult = self.player.cooldown_mult
                        # v2.2.3 载具期间禁止装备防爆套装（勾爪等技能仍可用）
                        if not self.player.riot_gear.equipped and getattr(self.player, 'vehicle', None) is not None \
                                and getattr(self.player.vehicle, 'alive', False):
                            self.floating_texts.append(FloatingText(
                                self.player.x, self.player.y - 50, "载具内无法装备防爆套装!", (255, 160, 60), 1.2))
                        elif self.player.riot_gear.equipped:
                            self.player.riot_gear.unequip(cd_reduction_mult=cd_mult)
                            self.floating_texts.append(FloatingText(self.player.x,self.player.y-50,"卸下防爆套装",ORANGE,1.2))
                        else:
                            ok = self.player.riot_gear.equip()
                            if ok:
                                self.floating_texts.append(FloatingText(self.player.x,self.player.y-50,"装备防爆套装",GREEN,1.2))
                            else:
                                self.floating_texts.append(FloatingText(self.player.x,self.player.y-50,"防爆套装冷却中！",RED,1.2))
                else:
                    self._use_skill(selected_skill)
            else:
                # --------长按瞄准释放，复用原有 _use_skill_aimed 接口--------
                angle = self.skill_caster.angle
                ratio = self.skill_caster.distance_ratio
                self._use_skill_aimed(selected_skill, angle, ratio)

            self.g_aim_started = False
            self.player.riot_gear.end_aim()

        elif _kb.is_action_key("throw", key):
            # 投掷键释放：短按快投，长按瞄准投掷
            import time
            hold_time = time.time() - self.key_q_press_start
            self.key_q_held = False
            self.throwable_caster.is_aiming = False

            if not self.player.can_act():
                self.q_aim_started = False
                return

            if getattr(self, "net_role", None) == "client":
                if hold_time < self.key_q_long_threshold:
                    _ang = math.radians(float(getattr(self.player, "facing_angle", 0.0) or 0.0))
                    self._net_queue_throw(_ang, 1.0)
                else:
                    self._net_queue_throw(self.throwable_caster.angle,
                                          getattr(self.throwable_caster, "distance_ratio", 1.0))
                self.q_aim_started = False
                return

            if hold_time < self.key_q_long_threshold:
                # 短按：朝鼠标方向快速投掷
                self._throw_grenade()
            else:
                # 长按：按瞄准方向和距离投掷
                angle = self.throwable_caster.angle
                ratio = self.throwable_caster.distance_ratio
                self._throw_grenade_aimed(angle, ratio)

            self.q_aim_started = False

        elif key == pygame.K_u:
            # U键释放：P2 技能（短按快放，长按预瞄释放）
            if self.multiplayer_mode != "same_screen" or not self.player2:
                return
            import time as _t
            hold_time = _t.time() - self.key_u_press_start
            self.key_u_held = False
            if self.p2_controls:
                self.p2_controls["skill_caster"].is_aiming = False
            if not self.player2.can_act():
                self.u_aim_started = False
                return
            st = self.p2_selected_skill
            if st is None:
                sts = self._get_unlocked_skills_for(self.player2)
                if sts:
                    st = sts[0]
            if not st:
                self.u_aim_started = False
                return
            if hold_time < self.key_u_long_threshold:
                # 短按快放（当前朝向）
                self._use_skill_p2(st)
            else:
                # 长按：按预瞄方向+距离释放
                c2 = self.p2_controls
                if self.u_aim_started:
                    self._use_skill_p2_aimed(st, c2["skill_caster"].angle, c2["skill_caster"].distance_ratio)
                else:
                    self._use_skill_p2_aimed(st, math.radians(self.player2.facing_angle), 1.0)
            self.u_aim_started = False

# -*- coding: utf-8 -*-
"""SkillsMixin - 由 game.py 自动拆分，逻辑等价"""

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

class SkillsMixin:
    def _sync_legendary_skill_level(self, player=None):
        """传说专属技能等级与武器等级同步（player 缺省= P1）"""
        pl = player if player is not None else self.player
        if not pl:
            return None
        try:
            w = pl.get_current_weapon()
            ls = self.LEGENDARY_WEAPON_SKILLS.get(w.weapon_type.name)
            if ls:
                sk = pl.skill_tree.get_skill(ls)
                if sk:
                    sk.current_level = min(sk.max_level, max(1, int(getattr(w, 'level', 1))))
                    return ls
        except Exception:
            pass
        return None

    def _get_unlocked_skills_for(self, player):
        """获取某玩家的已解锁主动技能列表（技能树主动 + 传说武器专属；初始无技能，手雷需技能树解锁）"""
        if not player:
            return []
        skills = list(player.skill_tree.get_unlocked_active_skills())
        ls = self._sync_legendary_skill_level(player)
        if ls and ls not in skills:
            skills.append(ls)
        return skills

    def _get_unlocked_skills(self):
        """获取已解锁的主动技能列表（基础 + 传说武器专属）"""
        return self._get_unlocked_skills_for(self.player)

    def _get_unlocked_skill_objects(self):
        """获取已解锁的主动技能对象列表（用于轮盘显示）"""
        if not self.player:
            return []
        unlocked = self._get_unlocked_skills()
        return [self.player.skill_tree.get_skill(st) for st in unlocked if self.player.skill_tree.get_skill(st)]

    def player_has_skill(self, player, skill_type):
        """v2.9.42：该玩家是否**真正拥有**这个技能（等级 > 0）。

        开局技能栏是空的，但 selected_skill 的默认值是 GRENADE —— 旧版
        直接按 selected_skill 画图标/预瞄，于是"空手"也能拉出手雷的投掷圈，
        配合瞄准缩放还能白看一片视野。所有"是否允许预瞄/显示"的判断都走这里。
        """
        try:
            if player is None or skill_type is None:
                return False
            tree = getattr(player, "skill_tree", None)
            if tree is None:
                return False
            sk = tree.get_skill(skill_type)
            return bool(sk is not None
                        and int(getattr(sk, "current_level", 0) or 0) > 0)
        except Exception:
            return False

    def _get_skill_max_distance(self, skill_type):
        """获取技能的最大瞄准距离"""
        distances = {
            SkillType.GRENADE: 400,
            SkillType.AIRSTRIKE: 500,
            SkillType.GRAPPLE_PULL: 800,
            SkillType.BLINK: 300,
            SkillType.BLACK_HOLE: 400,
            SkillType.MEDIC_POD: 150,
            SkillType.BULWARK: 0,       # 方向固定为面朝/预瞄方向，不需要距离
            SkillType.ARTILLERY: 1200,
            SkillType.SUICIDE_DRONE: 870,
            SkillType.GUIDED_ROCKET: 0,
            SkillType.MILITARY_SUPPORT: 0,
            SkillType.CHAIN_LIGHTNING: 350,
            SkillType.DASH: 150,
            SkillType.FEARLESS_CHARGE: 120,   # v2.7.0 无畏冲锋（沿面朝方向冲撞，不需瞄准）
            # v2.5.7 传说级：湮灭射线（射线长度）/ 死亡轮回（AoE 半径）
            SkillType.RAILGUN_ANNIHILATION: 900,
            SkillType.SCYTHE_DANCE: 400,
        }
        return distances.get(skill_type, 500)

    def _grapple_cd_for(self, player):
        """v2.5.7 统一钩爪冷却（P1/P2 同一套规则）：
        技能 CD（SKILL_COOLDOWNS，2.0s × 冷却缩减）与防爆装备自带 CD 取较大者。
        修复：P2 此前只吃装备 CD（0.8s），比 P1（2.0s）快 2.5 倍。"""
        cd = get_skill_cooldown(SkillType.GRAPPLE_PULL, getattr(player, 'cooldown_mult', 1.0))
        rg = getattr(player, 'riot_gear', None)
        if rg is not None:
            try:
                gear_cd = (rg.grapple_scythe_max_cooldown if self._is_wielding_scythe_for(player)
                           else rg.grapple_max_cooldown)
                cd = max(cd, float(gear_cd))
            except Exception:
                pass
        return cd

    def _charge_locked(self, player=None):
        """v2.8.8：该玩家是否正处于无畏冲锋中（此时禁用一切主动操作，只能转向）"""
        _p = player if player is not None else getattr(self, 'player', None)
        if _p is None:
            return False
        return bool(getattr(_p, 'fearless_charge_active', False)) or \
               bool(getattr(getattr(_p, 'riot_gear', None), 'charge_active', False))

    def _blocked_by_charge(self, action="操作", player=None):
        """冲锋中禁用某项操作并给出提示"""
        try:
            self.floating_texts.append(FloatingText(
                getattr(player or self.player, 'x', 0),
                getattr(player or self.player, 'y', 0) - 50,
                f"冲锋中无法{action}!", color=(255, 130, 60), lifetime=1.0))
        except Exception:
            pass
        return False

    def _use_skill(self, skill_type):
        # v2.9.12：格挡期间禁止释放技能
        _bp = getattr(self, 'player', None)
        if _bp is not None and getattr(_bp, 'block', None) is not None \
                and _bp.block.blocks_attack:
            return False
        # v2.9.1：技能释放记入回放（此前回放里看不到玩家放了什么技能）
        try:
            _pl = getattr(self, 'player', None)
            _who = "P1"
            try:
                if _pl is not None and _pl is getattr(self, 'player2', None):
                    _who = "P2"
            except Exception:
                pass
            self.record_skill_event(_who, getattr(skill_type, 'name', str(skill_type)))
        except Exception:
            pass
        """使用指定技能"""
        try:
            trigger_hook(HOOK_SKILL_USE, skill_type, self.player)
        except Exception:
            pass
        if not self.player:
            return False
        # v2.22.8：被模仿者偷走的技能禁止释放（按钮同时画叉）
        try:
            if self._skill_seal_block_cast(self.player, skill_type):
                return False
        except Exception:
            pass
        # v2.8.8：无畏冲锋期间禁用技能释放键
        if self._charge_locked(self.player):
            return self._blocked_by_charge("使用技能", self.player)
        if not self.player.can_act():
            return False
        # v2.15.4：持续施法中只锁**这个技能本身**，其他技能照常可用
        if self._channel_blocked(self.player, skill_type):
            return False
        # v2.7.0 无畏冲锋期间：无法使用任何技能（冲锋中只能转向）
        if getattr(self.player, 'fearless_charge_active', False):
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 50, "冲锋中无法使用技能!", color=(255, 130, 60), lifetime=1.0))
            return False
        # v2.17.0：技能释放的动静最大——草丛里丢技能会立刻把尸群招过来
        try:
            self._mark_noise(self.player, self.NOISE_SKILL, 1.5, kind="skill")
        except Exception:
            pass
        self._sync_legendary_skill_level()  # 传说专属技能等级与武器同步

        skill = self.player.skill_tree.get_skill(skill_type)
        if not skill or skill.current_level == 0:
            # 所有技能（含手雷）0级=未解锁，需先点技能树
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40, 
                f"技能未解锁!", color=GRAY, lifetime=1.5
            ))
            return False

        if skill_type in self.player.active_skills:
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40, 
                f"冷却中...", color=GRAY, lifetime=1.0
            ))
            return False

        # 检查并设置冷却（v2.5.7：统一走 config.SKILL_COOLDOWNS，P1/P2/预瞄一致）
        cd = get_skill_cooldown(skill_type, self.player.cooldown_mult)
        # v2.7.0 无畏冲锋：冷却按技能等级递减
        if skill_type == SkillType.FEARLESS_CHARGE:
            cd = get_fearless_charge_cooldown(skill.current_level, self.player.cooldown_mult)

        # 执行技能效果
        success = self._execute_skill(skill_type)

        if success:
            # v2.5.7 钩爪 CD 统一（技能 CD 与装备 CD 取大者，P1/P2 一致）
            if skill_type == SkillType.GRAPPLE_PULL:
                cd = self._grapple_cd_for(self.player)
            # v2.2.3 载具召唤不在释放时进入冷却：CD 从载具报废或主动退出后才开始
            # v2.15.3：持续型技能（战术扫描/无畏冲锋）释放期间不进CD，
            #           效果结束后由 _end_channel 写入，期间禁止重复释放。
            if skill_type in self.SUSTAINED_SKILLS:
                self._begin_channel(self.player, skill_type, cd)
            elif skill_type == SkillType.AIRSTRIKE and not self._net_is_client():
                # v3.0.0：制导导弹冷却从“爆炸/被拦截”后才开始（_on_missile_terminated）
                pass
            elif skill_type not in (SkillType.RIOT_GEAR, SkillType.VEHICLE_SUMMON):
                self.player.active_skills[skill_type] = cd
            skill_name = skill.name if skill else "未知技能"
            # 记录技能使用
            if self.session:
                self.session.add_skill_use(skill_name)
            # 播放技能音效
            sk_key = skill_type.name.lower()
            self.assets.play_sound_random(SOUND_MAP.get(sk_key, ["ui_click"]))
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40, 
                f"使用 {skill_name}!", color=GOLD, lifetime=1.5
            ))
            return True
        return False

    def _use_skill_aimed(self, skill_type, angle, distance_ratio=1.0, force_self_pull=False):
        """使用带瞄准方向和距离的技能 - distance_ratio: 0.1~1.0
        force_self_pull: v2.2.12 长按瞄准未锁定时钩爪直接自我拉拽到锚点（不检查路径僵尸）"""
        if not self.player:
            return False
        if not self.player.can_act():
            return False
        # v2.22.8：被模仿者偷走的技能禁止释放
        try:
            if self._skill_seal_block_cast(self.player, skill_type):
                return False
        except Exception:
            pass
        # v2.15.4：持续施法中只锁**这个技能本身**，其他技能照常可用
        if self._channel_blocked(self.player, skill_type):
            return False
        # v2.7.0 无畏冲锋期间：无法使用任何技能（冲锋中只能转向）
        if getattr(self.player, 'fearless_charge_active', False):
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 50, "冲锋中无法使用技能!", color=(255, 130, 60), lifetime=1.0))
            return False
        self._sync_legendary_skill_level()  # 传说专属技能等级与武器同步

        skill = self.player.skill_tree.get_skill(skill_type)
        if not skill or skill.current_level == 0:
            # 所有技能（含手雷）0级=未解锁，需先点技能树
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40, 
                f"技能未解锁!", color=GRAY, lifetime=1.5
            ))
            return False

        if skill_type in self.player.active_skills:
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40, 
                f"冷却中...", color=GRAY, lifetime=1.0
            ))
            return False

        cooldowns = {
            SkillType.DASH: 5.0, 
            SkillType.GRENADE: 8.0,
            SkillType.TURRET: 15.0,
            SkillType.AIRSTRIKE: 20.0,
            SkillType.GRAPPLE_PULL: 2.0,
            SkillType.TIME_SLOW: 25.0, 
            SkillType.OVERLOAD: 30.0,
            SkillType.RIOT_GEAR: 30.0,
            SkillType.BLINK: 8.0,
            SkillType.BLACK_HOLE: 25.0,
            SkillType.ICE_NOVA: 20.0,
            SkillType.CHAIN_LIGHTNING: 15.0,
            SkillType.BERSERK: 20.0,
            SkillType.PHANTOM_STRIKE: 18.0,
            SkillType.MEDIC_POD: 30.0,
        }
        # v2.5.7：预瞄释放的冷却同样走统一表（原来这里缺传说级技能 → 一律 10s）
        cd = get_skill_cooldown(skill_type, self.player.cooldown_mult)
        # v2.7.0 无畏冲锋：冷却按技能等级递减
        if skill_type == SkillType.FEARLESS_CHARGE:
            cd = get_fearless_charge_cooldown(skill.current_level, self.player.cooldown_mult)

        # 根据 distance_ratio 计算实际距离
        max_dist = self._get_skill_max_distance(skill_type)
        actual_dist = max_dist * distance_ratio

        success = False
        if skill_type == SkillType.GRENADE:
            target_x = self.player.x + math.cos(angle) * actual_dist
            target_y = self.player.y + math.sin(angle) * actual_dist
            self._throw_skill_grenade(target_x, target_y)
            success = True
        elif skill_type == SkillType.AIRSTRIKE:
            # v2.9.33：优先使用玩家在屏幕上拖出的真实落点（不再走小地图）
            _dt = getattr(self._caster_for_player(self.player), "direct_target", None) \
                if hasattr(self, "_caster_for_player") else None
            if _dt is not None:
                target_x, target_y = float(_dt[0]), float(_dt[1])
            else:
                target_x = self.player.x + math.cos(angle) * actual_dist
                target_y = self.player.y + math.sin(angle) * actual_dist
            success = self._skill_airstrike(target=(target_x, target_y))
            try:
                self._caster_for_player(self.player).direct_target = None
            except Exception:
                pass
        elif skill_type == SkillType.DASH:
            self.player.facing_angle = math.degrees(angle)
            # 冲刺距离也受 distance_ratio 影响
            success = self._skill_dash_aimed(angle, actual_dist)
        elif skill_type == SkillType.GRAPPLE_PULL:
            success = self._perform_grapple_aimed(angle, actual_dist)
        elif skill_type == SkillType.SHIELD_BASH:
            success = self._perform_bash(math.degrees(angle))
        elif skill_type == SkillType.BLINK:
            # 闪烁支持方向和距离
            success = self._skill_blink_aimed(angle, actual_dist)
        elif skill_type == SkillType.BLACK_HOLE:
            target_x = self.player.x + math.cos(angle) * actual_dist
            target_y = self.player.y + math.sin(angle) * actual_dist
            success = self._skill_black_hole(target_x, target_y)
        elif skill_type == SkillType.CHAIN_LIGHTNING:
            success = self._skill_chain_lightning(angle)
        elif skill_type == SkillType.MEDIC_POD:
            target_x = self.player.x + math.cos(angle) * actual_dist
            target_y = self.player.y + math.sin(angle) * actual_dist
            success = self._skill_medic_pod(target_x, target_y)
        elif skill_type == SkillType.BULWARK:
            # 壁垒方向跟预瞄方向；位置固定，不跟随后续移动
            success = self._skill_bulwark(angle=angle)
        elif skill_type == SkillType.ARTILLERY:
            target_x = self.player.x + math.cos(angle) * actual_dist
            target_y = self.player.y + math.sin(angle) * actual_dist
            success = self._skill_artillery((target_x, target_y))
        elif skill_type == SkillType.SUICIDE_DRONE:
            # 长按拖出矩形走廊：angle 为方向，distance_ratio 为走廊长度比例
            success = self._skill_suicide_drone(angle=angle, distance_ratio=distance_ratio)
        elif skill_type == SkillType.GUIDED_ROCKET:
            success = self._skill_guided_rocket()
        elif skill_type == SkillType.RAILGUN_ANNIHILATION:
            # v2.5.7 修复：湮灭射线按预瞄方向释放（原来忽略瞄准角，恒定朝 facing_angle）
            success = self._skill_railgun_annihilation(angle=angle)
        elif skill_type == SkillType.SCAN:
            success = self._skill_scan()
        elif skill_type == SkillType.SCYTHE_DANCE:
            # v2.5.7：死亡轮回为自身周围 AoE（有预瞄圈），方向不影响效果
            success = self._skill_scythe_dance()
        else:
            success = self._execute_skill(skill_type)

        if success:
            # v2.5.7 钩爪 CD 统一（技能 CD 与装备 CD 取大者，P1/P2 一致）
            if skill_type == SkillType.GRAPPLE_PULL:
                cd = self._grapple_cd_for(self.player)
            # v2.2.3 载具召唤不在释放时进入冷却：CD 从载具报废或主动退出后才开始
            # v2.15.3：持续型技能（战术扫描/无畏冲锋）释放期间不进CD，
            #           效果结束后由 _end_channel 写入，期间禁止重复释放。
            if skill_type in self.SUSTAINED_SKILLS:
                self._begin_channel(self.player, skill_type, cd)
            elif skill_type == SkillType.AIRSTRIKE and not self._net_is_client():
                # v3.0.0：制导导弹冷却从“爆炸/被拦截”后才开始（_on_missile_terminated）
                pass
            elif skill_type not in (SkillType.RIOT_GEAR, SkillType.VEHICLE_SUMMON):
                self.player.active_skills[skill_type] = cd
            skill_name = skill.name if skill else "未知技能"
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40, 
                f"使用 {skill_name}!", color=GOLD, lifetime=1.5
            ))
        return success

    def _skill_dash(self):
        """冲刺技能"""
        self.player.dash_timer = 0.3
        self.player.invincible_timer = 0.5
        angle_rad = math.radians(self.player.facing_angle)
        dash_dist = 150
        new_x = self.player.x + math.cos(angle_rad) * dash_dist
        new_y = self.player.y + math.sin(angle_rad) * dash_dist
        # 检查新位置是否安全
        if self.world and self.world.is_position_safe(new_x, new_y, self.player.size):
            self.player.x = new_x
            self.player.y = new_y
        else:
            # 如果目标位置不安全，尝试缩短距离
            for dist in range(150, 0, -10):
                test_x = self.player.x + math.cos(angle_rad) * dist
                test_y = self.player.y + math.sin(angle_rad) * dist
                if self.world.is_position_safe(test_x, test_y, self.player.size):
                    self.player.x = test_x
                    self.player.y = test_y
                    break
        self.player.ensure_safe_position(self.world)
        self.particles.spawn_explosion(self.player.x, self.player.y, CYAN, 20)
        self.camera.shake(8, 0.3)
        return True

    def _skill_blink(self, angle):
        """闪烁技能 - 短按固定距离"""
        blink_dist = 200
        new_x = self.player.x + math.cos(angle) * blink_dist
        new_y = self.player.y + math.sin(angle) * blink_dist
        if self.world and self.world.is_position_safe(new_x, new_y, self.player.size):
            self.player.x = new_x
            self.player.y = new_y
        else:
            for dist in range(200, 0, -10):
                test_x = self.player.x + math.cos(angle) * dist
                test_y = self.player.y + math.sin(angle) * dist
                if self.world.is_position_safe(test_x, test_y, self.player.size):
                    self.player.x = test_x
                    self.player.y = test_y
                    break
        self.player.ensure_safe_position(self.world)
        self.particles.spawn_explosion(self.player.x, self.player.y, CYAN, 15)
        self.camera.shake(5, 0.2)
        return True

    def _skill_blink_aimed(self, angle, distance):
        """闪烁技能 - 长按指定方向和距离"""
        new_x = self.player.x + math.cos(angle) * distance
        new_y = self.player.y + math.sin(angle) * distance
        if self.world and self.world.is_position_safe(new_x, new_y, self.player.size):
            self.player.x = new_x
            self.player.y = new_y
        else:
            for dist in range(int(distance), 0, -10):
                test_x = self.player.x + math.cos(angle) * dist
                test_y = self.player.y + math.sin(angle) * dist
                if self.world.is_position_safe(test_x, test_y, self.player.size):
                    self.player.x = test_x
                    self.player.y = test_y
                    break
        self.player.ensure_safe_position(self.world)
        self.particles.spawn_explosion(self.player.x, self.player.y, CYAN, 15)
        self.camera.shake(3, 0.2)
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 40, 
            f"闪烁!", color=CYAN, lifetime=1.0
        ))
        return True

    def _skill_dash_aimed(self, angle, distance):
        """冲刺技能 - 支持指定距离"""
        self.player.dash_timer = 0.3
        self.player.invincible_timer = 0.5
        new_x = self.player.x + math.cos(angle) * distance
        new_y = self.player.y + math.sin(angle) * distance
        if self.world and self.world.is_position_safe(new_x, new_y, self.player.size):
            self.player.x = new_x
            self.player.y = new_y
        else:
            for dist in range(int(distance), 0, -10):
                test_x = self.player.x + math.cos(angle) * dist
                test_y = self.player.y + math.sin(angle) * dist
                if self.world.is_position_safe(test_x, test_y, self.player.size):
                    self.player.x = test_x
                    self.player.y = test_y
                    break
        self.player.ensure_safe_position(self.world)
        self.particles.spawn_explosion(self.player.x, self.player.y, CYAN, 20)
        self.camera.shake(8, 0.3)
        return True

    def _skill_grenade(self):
        """手雷技能：抛物线投掷，不消耗库存

        v2.9.39：短按（未预瞄）也走「玩家实体 → 朝向前方最大射程」，
        与预瞄圈、长按瞄准同一套距离口径（旧版写死 350，
        和 _get_skill_max_distance(GRENADE)=400 的预瞄圈对不上）。
        """
        angle_rad = math.radians(self.player.facing_angle)
        _d = float(self._get_skill_max_distance(SkillType.GRENADE) or 400.0)
        # 若技能按钮正在预瞄，则用预瞄的实际方向/距离（严格基于玩家实体位置）
        try:
            _c = self._caster_for_player(self.player) if hasattr(self, "_caster_for_player") else None
            if _c is not None and getattr(_c, "is_aiming", False):
                angle_rad = float(getattr(_c, "angle", angle_rad) or angle_rad)
                _d = _d * max(0.1, min(1.0, float(getattr(_c, "distance_ratio", 1.0) or 1.0)))
        except Exception:
            pass
        target_x = self.player.x + math.cos(angle_rad) * _d
        target_y = self.player.y + math.sin(angle_rad) * _d
        self._throw_skill_grenade(target_x, target_y)
        return True

    def _skill_turret(self):
        """自动炮塔技能"""
        angle_rad = math.radians(self.player.facing_angle)
        turret_x = self.player.x + math.cos(angle_rad) * 80
        turret_y = self.player.y + math.sin(angle_rad) * 80
        self.particles.spawn_explosion(turret_x, turret_y, GRAY, 20)
        self.floating_texts.append(FloatingText(
            turret_x, turret_y - 30, "炮塔部署!", color=GRAY, lifetime=2.0
        ))
        self._create_turret_effect(turret_x, turret_y)
        return True

    def _skill_airstrike(self, target=None):
        """制导导弹打击（v2.9.33：屏幕长按拖拽选点，不再打开小地图/全景地图）。

        流程：长按技能键 → 手指（或鼠标）在画面上拖出落点圈 → 松手即发射；
        蓄力期间全图播报，落点圈只在来袭前 N 秒显示；Lv5 = 核弹头。
        """
        if self.player is None:
            return False
        # v3.0.0：冷却改到爆炸后结算，因此导弹在飞期间禁止再次释放（避免连发刷屏）
        try:
            if not self._net_is_client():
                for _mm in getattr(self, "missiles", []) or []:
                    if _mm.get("owner") is self.player and not _mm.get("done"):
                        self.floating_texts.append(FloatingText(
                            self.player.x, self.player.y - 48,
                            "制导导弹飞行中…", color=(255, 180, 90), lifetime=0.9))
                        return False
        except Exception:
            pass
        airstrike_skill = self.player.skill_tree.get_skill(SkillType.AIRSTRIKE)
        skill_level = max(1, int(airstrike_skill.current_level if airstrike_skill else 1))

        if target is None:
            # 兼容短按：沿当前朝向前方落点（不再进入选点态/开地图）
            _ang = math.radians(float(getattr(self.player, "facing_angle", 0.0) or 0.0))
            _d = float(self._get_skill_max_distance(SkillType.AIRSTRIKE) or 500.0)
            target = (self.player.x + math.cos(_ang) * _d,
                      self.player.y + math.sin(_ang) * _d)
        aim_x, aim_y = float(target[0]), float(target[1])
        self.missile_target_mode = False

        effects = ["basic"]
        if skill_level >= 3:
            effects.append("fire")
        if skill_level >= 5:
            effects.append("emp")

        _impact_r = missile_impact_radius(skill_level)
        if not hasattr(self, "missiles"):
            self.missiles = []

        # 索敌（v2.9.43）：落点附近有一个**索敌范围圈**，圈内优先锁定「敌方玩家」
        # （PvP 里制导导弹应该追人，而不是被一堆僵尸抢走锁定）；圈内没有敌方
        # 玩家时再退回最近的怪物，最后才打空地。
        # v3.0.0 平衡：锁定圈与爆炸半径解耦。爆炸 AoE 已收窄（避免“必中+大范围”），
        # 但制导导弹的索敌/锁定范围必须保持稳定，否则近距离瞄准反而锁不到人。
        _acquire_r = max(380.0, float(_impact_r) * 0.5)
        # v2.15.0 声呐引导：扫描窗口内的情报让导弹索敌圈扩大
        if getattr(self, "scan_player_marks", None) or getattr(self, "scan_targets", None):
            _acquire_r *= 1.5
        tgt = None
        best = None
        _my_team = int(getattr(self.player, "team_id", 0) or 0)
        _lock_is_player = False
        try:
            _humans = [p for p in self.registered_players()
                       if p is not None and p is not self.player
                       and getattr(p, "alive", True)
                       and not getattr(p, "is_bot", False)
                       and int(getattr(p, "team_id", 0) or 0) != _my_team]
            for p in _humans:
                d = math.hypot(p.x - aim_x, p.y - aim_y)
                if d <= _acquire_r and (best is None or d < best):
                    best, tgt, _lock_is_player = d, p, True
        except Exception:
            pass
        if tgt is None:
            try:
                for e in self.enemies:
                    if not getattr(e, "alive", False):
                        continue
                    d = math.hypot(e.x - aim_x, e.y - aim_y)
                    if d <= _acquire_r and (best is None or d < best):
                        best = d
                        tgt = e
            except Exception:
                pass
        tx, ty = (tgt.x, tgt.y) if tgt is not None else (aim_x, aim_y)

        # v3.0.0 目标优先级归一：敌方玩家 > Boss > 僵尸集群最优炸点 > 空地
        _is_boss_tgt = bool(tgt is not None and (
            getattr(tgt, "is_boss", False)
            or getattr(tgt, "boss_key", None) or getattr(tgt, "boss_id", None)))
        _cluster_score = 0
        if _lock_is_player:
            _target_kind = "player"
        elif _is_boss_tgt:
            _target_kind = "boss"
        else:
            # 普通僵尸不作为“追踪目标”，改为自动计算覆盖最多僵尸的爆炸点
            try:
                _cx, _cy, _cluster_score = self._optimize_cluster_point(
                    aim_x, aim_y, _impact_r)
            except Exception:
                _cx, _cy, _cluster_score = aim_x, aim_y, 0
            if _cluster_score > 0:
                tx, ty = _cx, _cy
                _target_kind = "cluster"
            else:
                tx, ty = aim_x, aim_y
                _target_kind = "point"
            tgt = None

        # v3.0.0 时序：锁定/高空逼近阶段更长（给被锁定者反应与机动时间），
        # 末段俯冲速度快但带有限转弯率，可被横向急转/冲刺甩掉。
        _lock_dur = 16.5 if skill_level >= 5 else 14.0
        _dive_speed = 1250 if skill_level >= 5 else 980
        # 转弯率随等级小幅提升，但始终低于“贴脸横向机动”所需角速度，保留闪避窗口
        _turn_rate = 2.48 if skill_level >= 5 else 2.0 + 0.12 * (skill_level - 1)
        _chase_max = 2.8
        # 追踪玩家/Boss 时的“直击半径”：比集群溅射半径更窄，急转拉开即可出圈；
        # 核弹（Lv5）保留地图级半径，不做收窄。
        _chase_r = None if skill_level >= 5 else 120.0 + 12.0 * skill_level
        try:
            _cd_after = float(get_skill_cooldown(
                SkillType.AIRSTRIKE, getattr(self.player, "cooldown_mult", 1.0)) or 20.0)
        except Exception:
            _cd_after = 20.0
        self.missiles.append({
            "x": tx + 60, "y": ty - 3600,
            "tx": tx, "ty": ty, "target": tgt,
            "lock_x": float(tx), "lock_y": float(ty),
            "tgt_px": float(getattr(tgt, "x", tx) or tx),
            "tgt_py": float(getattr(tgt, "y", ty) or ty),
            "tgt_pt": 0.0, "terminal_corrected": False,
            "lock_player": bool(_lock_is_player),
            "target_kind": _target_kind,
            "acquire_r": _acquire_r,
            # 锁定/逼近与末段俯冲两套速度；转弯率限制机动性（蛇形可躲）
            "speed": _dive_speed, "cruise_speed": 320.0,
            "turn_rate": _turn_rate, "chase_max": _chase_max, "chase_t": _chase_max,
            "chase_r": _chase_r, "overshoot_t": 0.0,
            "altitude": 1.0, "ang": math.atan2(-3600.0, 60.0),
            "delay": _lock_dur, "eta": _lock_dur + 1.4, "t": 0.0,
            "effects": list(effects),
            "is_nuke": bool(skill_level >= 5),
            "impact_r": _impact_r,
            "level": skill_level,
            "trail_t": 0.0, "done": False,
            # v2.10.7：记住是谁打的这发导弹 —— 自伤/归属/机炮反导都要靠它
            "owner": self.player,
            # v3.0.0：爆炸/被拦截后才写入的技能冷却
            "cd_after": _cd_after,
        })
        # v3.0.0：制导导弹/核弹发射呼啸（缺失时音频层自动跳过）
        try:
            self.assets.play_sound("missile_launch", 0.7)
        except Exception:
            pass
        self._bark("指挥部", "火力覆盖已批准，注意弹着。")
        self.missile_broadcast = {
            "text": ("核弹来袭！立即规避！" if skill_level >= 5
                     else "制导导弹来袭！"),
            "timer": _lock_dur + 1.4, "nuke": bool(skill_level >= 5),
        }
        return True

    # ==================== v2.15.3 持续施法（channel）统一机制 ====================
    # 规则（用户明确）：长按/短按释放后技能进入「施法中」状态，
    #   · 施法期间不开始冷却；
    #   · 施法期间无法再次释放同一技能（也不能重复刷新延续时间）；
    #   · 技能效果自然结束时，才把冷却写入 active_skills。
    SUSTAINED_SKILLS = (SkillType.SCAN, SkillType.FEARLESS_CHARGE)

    def _channel_of(self, player):
        try:
            return getattr(player, "channeling_skill", None)
        except Exception:
            return None

    def _channel_blocked(self, player, skill_type=None):
        """施法中：**只**禁止再次释放同一个技能（返回 True 表示已拦住）

        v2.15.4：旧版只要有一个持续技能在跑（战术扫描 25s），玩家所有技能都被
        一起锁死 —— 扫描期间连冲刺、手雷、医疗舱都放不出来，手感像"技能坏了"。
        用户要求：持续施法只阻塞**当前这一个**技能的释放，其他技能照常可用。
        """
        sk = self._channel_of(player)
        if sk is None:
            return False
        if skill_type is not None and sk != skill_type:
            return False
        try:
            self.floating_texts.append(FloatingText(
                getattr(player, 'x', 0), getattr(player, 'y', 0) - 48,
                "技能施法中!", color=(120, 200, 255), lifetime=0.9))
        except Exception:
            pass
        return True

    def _begin_channel(self, player, skill_type, cd=0.0):
        if player is None:
            return
        try:
            player.channeling_skill = skill_type
            player.channeling_cd = float(cd or 0.0)
        except Exception:
            pass

    def _end_channel(self, player, skill_type=None):
        """施法结束 → 此时才进入冷却"""
        if player is None:
            return
        cur = self._channel_of(player)
        if cur is None:
            return
        if skill_type is not None and cur != skill_type:
            return
        cd = float(getattr(player, "channeling_cd", 0.0) or 0.0)
        try:
            player.channeling_skill = None
            player.channeling_cd = 0.0
        except Exception:
            pass
        if cd > 0:
            try:
                player.active_skills[cur] = cd
            except Exception:
                pass

    def _is_channeling_scan(self, player):
        return self._channel_of(player) == SkillType.SCAN

    # v2.7.0：盾牌肘击技能已从技能池移除，改为防爆套装自带机制（Q / 射击键）
    def _skill_scan(self):
        """v2.15.3 战术扫描：极远距离扇形声呐，只捕捉移动目标。

        25 秒内每 3 秒脉冲一次，每次显示 2 秒；第 9 次（末次）转为 360°
        全向强扫描。扫描结果会同步给被探测的敌方玩家（声呐告警），
        并与制导系技能共享目标标记，形成「声呐引导」。

        v2.15.3：
          · 扫描状态按「施法者」隔离存放（P1/P2 各一份），脉冲中心/朝向一律
            取状态里的 owner，修掉「P2 释放却作用在 P1 身上」；
          · 施法期间不再重置 t（旧版每次释放都把 t 归零 → 25 秒永远走不完）。
        """
        owner = getattr(self, "player", None)
        if owner is None:
            return False
        skill = owner.skill_tree.get_skill(SkillType.SCAN)
        states = self._scan_states()
        if id(owner) in states:
            # 已经在扫描中：不允许叠加/续时
            self.floating_texts.append(FloatingText(
                owner.x, owner.y - 48, "声呐阵列仍在工作", color=(120, 200, 255), lifetime=1.0))
            return False
        # 用户明确：仅能升一级，范围极远，持续 25 秒
        range_m = 4500.0
        # 预置当前位置，保证 0.2 秒后的第一帧就有位移可比较
        try:
            _prev = getattr(self, "_sonar_prev", None)
            if not isinstance(_prev, dict):
                _prev = {}
                self._sonar_prev = _prev
            for _o in list(getattr(self, "enemies", []) or []) + self._alive_players():
                _prev.setdefault(id(_o), (float(_o.x), float(_o.y)))
        except Exception:
            pass
        _cd = get_skill_cooldown(SkillType.SCAN, getattr(owner, "cooldown_mult", 1.0))
        self._begin_channel(owner, SkillType.SCAN, _cd)
        states[id(owner)] = {
            "t": 0.0, "duration": 25.0, "next_pulse": 0.2,
            "pulse_count": 0, "pulse_timer": 0.0, "pulse_serial": 0,
            "final_done": False, "range": range_m, "half": math.radians(55.0),
            "level": 1,
            "owner": owner,
            "end_cd": _cd,
            "targets": [], "player_marks": [], "mini_marks": [],
        }
        self._scan_refresh_aggregate()
        self.floating_texts.append(FloatingText(
            owner.x, owner.y - 52,
            "声呐阵列展开 · 25 秒", color=(90, 220, 255), lifetime=2.0))
        self._bark("指挥部", "声呐阵列上线，移动目标才会显形。")
        try:
            self.assets.play_sound("emp_pulse")
        except Exception:
            pass
        return True

    def _sonar_is_moving(self, obj):
        try:
            _m = (getattr(self, "_sonar_motion", {}) or {}).get(id(obj))
            return bool(_m and _m.get("moving"))
        except Exception:
            return False

    def _sonar_update_motion(self, dt):
        """每 0.2 秒采样一次位置，用位移判断「正在移动」。"""
        self._sonar_motion_acc = float(getattr(self, "_sonar_motion_acc", 0.0)) + float(dt)
        if self._sonar_motion_acc < 0.2:
            return
        _step = self._sonar_motion_acc
        self._sonar_motion_acc = 0.0
        _prev = getattr(self, "_sonar_prev", None)
        if not isinstance(_prev, dict):
            _prev = {}
            self._sonar_prev = _prev
        _move = getattr(self, "_sonar_motion", None)
        if not isinstance(_move, dict):
            _move = {}
            self._sonar_motion = _move
        _objs = []
        try:
            _objs.extend(list(getattr(self, "enemies", []) or []))
        except Exception:
            pass
        try:
            _objs.extend(self._alive_players())
        except Exception:
            pass
        for _o in _objs:
            try:
                _k = id(_o)
                _x, _y = float(_o.x), float(_o.y)
                _old = _prev.get(_k)
                if _old is not None:
                    _d = math.hypot(_x - _old[0], _y - _old[1])
                    _move[_k] = {"moving": bool(_d >= 3.0), "d": _d}
                else:
                    _move[_k] = {"moving": False, "d": 0.0}
                _prev[_k] = (_x, _y)
            except Exception:
                continue

    def _scan_states(self):
        """扫描状态按施法者隔离（v2.15.3）：{id(player): state}"""
        st = getattr(self, "scan_states", None)
        if not isinstance(st, dict):
            st = {}
            self.scan_states = st
        return st

    @property
    def scan_state(self):
        """兼容旧接口：优先返回 P1 的扫描状态，否则任意一个。"""
        states = self._scan_states()
        p1 = getattr(self, "player", None)
        if p1 is not None and id(p1) in states:
            return states[id(p1)]
        for _s in states.values():
            return _s
        return None

    @scan_state.setter
    def scan_state(self, value):
        states = self._scan_states()
        if not value:
            states.clear()
            return
        _owner = value.get("owner") if isinstance(value, dict) else None
        states[id(_owner) if _owner is not None else -1] = value

    def _scan_refresh_aggregate(self):
        """把各玩家的扫描结果合并成渲染层读取的全局字段。"""
        states = self._scan_states()
        targets = []
        marks = []
        mini = []
        timer = 0.0
        radius = 0.0
        for _st in states.values():
            if float(_st.get("pulse_timer", 0.0)) > 0:
                targets.extend(_st.get("targets") or [])
                marks.extend(_st.get("player_marks") or [])
                mini.extend(_st.get("mini_marks") or [])
            timer = max(timer, max(0.0, float(_st.get("duration", 0.0)) - float(_st.get("t", 0.0))))
            radius = max(radius, float(_st.get("range", 0.0)))
        self.scan_targets = targets
        self.scan_player_marks = marks
        self.scan_mini_marks = mini
        self.scan_reveal_timer = timer
        self.scan_reveal_radius = radius if states else 0.0
        self.scan_level = 1 if states else 0

    def _scan_end_state(self, owner, st):
        """单个扫描结束：结算 CD、清施法状态。"""
        try:
            self._end_channel(owner, SkillType.SCAN)
        except Exception:
            pass
        _cd = float((st or {}).get("end_cd", 30.0) or 30.0)
        if owner is not None and _cd > 0:
            try:
                owner.active_skills[SkillType.SCAN] = _cd
            except Exception:
                pass
        try:
            self._scan_states().pop(id(owner), None)
        except Exception:
            pass

    def _sonar_pulse(self, st=None, final=False):
        """一次声呐脉冲：以 state.owner 为圆心/朝向（v2.15.3 修 P2 扫描作用到 P1）"""
        if st is None:
            st = getattr(self, "scan_state", None)
        if not isinstance(st, dict):
            return
        pl = st.get("owner")
        if pl is None:
            return
        _range = float(st.get("range", 4500.0))
        _half = math.pi if final else float(st.get("half", math.radians(55.0)))
        _facing = math.radians(float(getattr(pl, "facing_angle", 0.0) or 0.0))
        _my_team = int(getattr(pl, "team_id", 0) or 0)
        _found = []
        _mini = []
        _player_marks = []
        _now = time.time()
        # 僵尸/普通敌人：只收移动目标
        for _e in list(getattr(self, "enemies", []) or []):
            try:
                if not getattr(_e, "alive", False):
                    continue
                if not self._sonar_is_moving(_e):
                    continue
                _dx, _dy = float(_e.x) - float(pl.x), float(_e.y) - float(pl.y)
                _d = math.hypot(_dx, _dy)
                if _d > _range:
                    continue
                if not final:
                    _diff = abs((math.atan2(_dy, _dx) - _facing + math.pi) % (math.pi * 2) - math.pi)
                    if _diff > _half:
                        continue
                _found.append((_e, _d))
                _mini.append((float(_e.x), float(_e.y), bool(getattr(_e, "is_boss", False))))
            except Exception:
                continue
        # 敌方玩家：单独标记，附带实时距离
        for _p in self._alive_players():
            try:
                if _p is pl or _p is None:
                    continue
                if int(getattr(_p, "team_id", 0) or 0) == _my_team:
                    continue
                if not self._sonar_is_moving(_p):
                    continue
                _dx, _dy = float(_p.x) - float(pl.x), float(_p.y) - float(pl.y)
                _d = math.hypot(_dx, _dy)
                if _d > _range:
                    continue
                if not final:
                    _diff = abs((math.atan2(_dy, _dx) - _facing + math.pi) % (math.pi * 2) - math.pi)
                    if _diff > _half:
                        continue
                _player_marks.append({
                    "x": float(_p.x), "y": float(_p.y),
                    "dist": float(_d), "t": _now,
                    "label": getattr(_p, "label", "P?"),
                    "final": bool(final),
                })
                # 被探测方自己也会收到声呐告警（位置暴露）
                _p.sonar_warning_timer = 2.4
                _p.sonar_warning_scanner = (float(pl.x), float(pl.y))
                _p.sonar_warning_tag = getattr(pl, "label", "P1")
            except Exception:
                continue
        st["targets"] = _found
        st["mini_marks"] = _mini
        st["player_marks"] = _player_marks
        st["pulse_serial"] = int(st.get("pulse_serial", 0)) + 1
        st["pulse_timer"] = 2.0
        # 声呐锥形波（最终 pulse 为全向圆）
        try:
            _rings = getattr(self, "scan_rings", None)
            if not isinstance(_rings, list):
                _rings = []
                self.scan_rings = _rings
            _rings.append({
                "x": float(pl.x), "y": float(pl.y),
                "angle": _facing, "half": _half, "range": _range,
                "t": 0.0, "dur": 1.0 if final else 0.75,
                "final": bool(final),
            })
            if len(_rings) > 6:
                del _rings[:-6]
        except Exception:
            pass
        try:
            _mx = pl.x + math.cos(_facing) * min(260.0, _range * 0.1)
            _my = pl.y + math.sin(_facing) * min(260.0, _range * 0.1)
            self.particles.spawn_explosion(_mx, _my, (90, 220, 255), 18 if final else 10)
        except Exception:
            pass
        if final:
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 74, "声呐·终末强扫描（全向）", color=(150, 240, 255), lifetime=2.2))

    def _update_scan(self, dt):
        # 被探测方告警计时（即使声呐已结束也要衰减）
        try:
            for _p in self._alive_players():
                _wt = float(getattr(_p, "sonar_warning_timer", 0.0) or 0.0)
                if _wt > 0:
                    _p.sonar_warning_timer = max(0.0, _wt - float(dt))
        except Exception:
            pass
        states = self._scan_states()
        if not states:
            if getattr(self, "scan_targets", None):
                self._scan_refresh_aggregate()
            return
        self._sonar_update_motion(dt)
        for _key, st in list(states.items()):
            owner = st.get("owner")
            if owner is None or not getattr(owner, "alive", True) or getattr(owner, "downed", False):
                # 施法者离场/倒地：直接结束并结算 CD
                self._scan_end_state(owner, st)
                continue
            st["t"] = float(st.get("t", 0.0)) + float(dt)
            _dur = float(st.get("duration", 25.0))
            # 每 3 秒一次，共 9 次；最后一次全向
            while (float(st.get("t", 0.0)) >= float(st.get("next_pulse", 0.2))
                   and int(st.get("pulse_count", 0)) < 9):
                _idx = int(st.get("pulse_count", 0))
                _final = (_idx >= 8)
                self._sonar_pulse(st, final=_final)
                st["pulse_count"] = _idx + 1
                st["next_pulse"] = float(st.get("next_pulse", 0.2)) + 3.0
                if _final:
                    st["final_done"] = True
            if float(st.get("pulse_timer", 0.0)) > 0:
                st["pulse_timer"] = max(0.0, float(st["pulse_timer"]) - float(dt))
                if st["pulse_timer"] <= 0:
                    st["targets"] = []
                    st["player_marks"] = []
                    st["mini_marks"] = []
            if st["t"] >= _dur:
                self._scan_end_state(owner, st)
        # 声呐环推进
        for _r in list(getattr(self, "scan_rings", []) or []):
            _r["t"] = float(_r.get("t", 0.0)) + float(dt)
            if _r["t"] >= float(_r.get("dur", 0.8)):
                try:
                    self.scan_rings.remove(_r)
                except Exception:
                    pass
        self._scan_refresh_aggregate()

    def _skill_fearless_charge(self, player=None):
        """v2.7.0 无畏冲锋：进入限时冲撞状态
        未装备防爆套装时先装备（并强行重置防爆套装技能冷却CD），装备中同样重置CD。
        冲锋期间：任意伤害减伤50%、移速+50%、无法肘击与使用技能、只能缓慢改变朝向。
        """
        pl = player if player is not None else self.player
        if pl is None:
            return False
        skill = pl.skill_tree.get_skill(SkillType.FEARLESS_CHARGE)
        if not skill or skill.current_level == 0:
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 40, "未解锁无畏冲锋!", color=RED, lifetime=1.5))
            return False
        rg = getattr(pl, 'riot_gear', None)
        if rg is None:
            return False
        # 已在冲锋中：不重复触发
        if getattr(rg, 'charge_active', False):
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 50, "正在冲锋!", color=GRAY, lifetime=1.0))
            return False
        # 载具中禁止
        if getattr(pl, 'vehicle', None) is not None and getattr(pl.vehicle, 'alive', False):
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 40, "载具中无法冲锋!", color=(255, 160, 60), lifetime=1.2))
            return False
        riot_skill = pl.skill_tree.get_skill(SkillType.RIOT_GEAR)
        if not riot_skill or riot_skill.current_level == 0:
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 40, "需要先解锁防爆套装!", color=RED, lifetime=1.5))
            return False
        # 未装备 → 先装备防爆套装（无视冷却）
        if not getattr(rg, 'equipped', False):
            try:
                rg.riot_gear_cd_timer = 0.0
                rg.equip()
            except Exception:
                pass
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 62, "防爆套装·强制装备!", color=(120, 200, 255), lifetime=1.2))
        # 强行重置防爆套装技能冷却CD
        pl.riot_gear_cooldown = 0.0
        try:
            pl.active_skills.pop(SkillType.RIOT_GEAR, None)
        except Exception:
            pass
        lv = max(1, int(skill.current_level))
        dur = get_fearless_charge_duration(lv)
        # 冲锋速度 = 当前实际移动速度 ×1.5
        try:
            base_px = pl.speed * getattr(pl, 'speed_mult', 1.0) * 60.0
            base_px *= pl.buff_manager.get_speed_mult()
        except Exception:
            base_px = 270.0
        rg.charge_active = True
        rg.charge_timer = dur
        rg.charge_duration = dur
        rg.charge_direction = pl.facing_angle
        rg.charge_speed = base_px * FEARLESS_CHARGE_SPEED_MULT
        rg.charge_hit_ids = set()
        rg.fearless_active = True
        rg.fearless_level = lv
        pl.fearless_charge_active = True
        pl.fearless_charge_level = lv
        self.floating_texts.append(FloatingText(
            pl.x, pl.y - 50, "无畏冲锋!", color=(255, 130, 60), lifetime=1.5))
        self.particles.spawn_explosion(pl.x, pl.y, (255, 130, 60), 26)
        self.camera.shake(7, 0.25)
        try:
            self.assets.play_sound("bash")
        except Exception:
            pass
        return True

    def _skill_grapple(self):
        """钩爪技能（独立技能，无需防爆套装）
        v2.2.5：持有死神镰刀时切换为『死神钩爪』——CD 3s，长按显示锁定圈：
        松开后圈内锁定僵尸→无视沿途直飞锁定目标；未锁定→自我拉拽+沿途旋转镰刀伤害+全程免伤"""
        self._perform_grapple()
        return True

    def _is_wielding_scythe(self, player=None):
        """判断玩家当前武器是否为死神镰刀（切换钩爪索引为死神钩爪）

        v2.7.2：支持传入任意玩家；不传则默认 P1（兼容旧调用）。
        """
        try:
            _pl = player if player is not None else self.player
            _w = _pl.get_current_weapon()
            if _w is None:
                return False
            _wt = getattr(_w, "weapon_type", None)
            return _wt is not None and getattr(_wt, "name", "") == "SCYTHE"
        except Exception:
            return False

    def _skill_time_slow(self):
        """时间减缓技能"""
        if not hasattr(self, 'time_slow_active'):
            self.time_slow_active = False
            self.time_slow_timer = 0
        self.time_slow_active = True
        self.time_slow_timer = 5.0
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 40, 
            "时间减缓!", color=PURPLE, lifetime=2.0
        ))
        return True

    @staticmethod
    def _player_skill_level(player, skill_type):
        """安全取技能等级（0 = 未拥有）。"""
        try:
            st = getattr(player, "skill_tree", None)
            sk = st.get_skill(skill_type) if st else None
            return int(getattr(sk, "current_level", 0) or 0)
        except Exception:
            return 0

    def _skill_level_scaled(self, skill_type, table, fallback=1):
        """v2.9.46：把「1~5 级查表」统一封装，越界自动夹到表尾。"""
        lv = self._player_skill_level(self.player, skill_type) or fallback
        lv = max(1, min(5, int(lv)))
        try:
            return table[lv]
        except Exception:
            return table[max(table.keys())]

    def _skill_overload(self):
        """超载模式（v2.9.46 重做）

        旧版：固定 x2.5 伤害 / 8 秒，等级完全不生效 —— 玩家点满也还是同一个数。
        新版：伤害倍率、持续时间、攻速、激活冲击波全部随等级成长，而且把
        「自伤惩罚」做成可用操作化解的机制：Lv3 起免掉一半惩罚，Lv5 直接无惩罚。
        """
        lv = max(1, min(5, self._player_skill_level(self.player, SkillType.OVERLOAD) or 1))
        _mult = {1: 2.6, 2: 3.1, 3: 3.8, 4: 4.6, 5: 5.8}[lv]
        _dur = {1: 6.0, 2: 7.0, 3: 8.5, 4: 10.0, 5: 12.0}[lv]
        _haste = {1: 1.0, 2: 1.15, 3: 1.3, 4: 1.45, 5: 1.7}[lv]
        _self_hurt = {1: 1.5, 2: 1.4, 3: 1.2, 4: 1.1, 5: 1.0}[lv]   # 受到伤害倍率

        self.player.damage_boost_mult = 1.0
        self.player.damage_boost_timer = 0.0
        try:
            self.player.buff_manager.add_buff(BuffType.DAMAGE_BOOST, duration=_dur)
            _db = self.player.buff_manager.get_buff(BuffType.DAMAGE_BOOST)
            if _db:
                _db.value = _mult
            self.player.buff_manager.add_buff(BuffType.HASTE, duration=_dur)
            _hb = self.player.buff_manager.get_buff(BuffType.HASTE)
            if _hb:
                _hb.value = _haste
            if _self_hurt > 1.0:
                # 惩罚做成 debuff（CURSE = 受伤+50%），便于结算页/词条读取
                self.player.buff_manager.add_buff(BuffType.CURSE, duration=_dur)
        except Exception:
            pass
        self.overload_self_hurt_mult = _self_hurt
        self.overload_timer = _dur

        # 激活冲击波：等级越高范围/伤害越大（不再是纯特效）
        try:
            _burst_r = 120 + 25 * lv
            self.apply_area_damage(self.player.x, self.player.y, _burst_r,
                                   int(220 + 90 * lv), "electric", self.player,
                                   stun=0.5 if lv >= 3 else 0.0)
        except Exception:
            pass

        self.particles.spawn_explosion(self.player.x, self.player.y, RED, 40)
        self.camera.shake(12, 0.5)
        try:
            _cnt = 16 + lv * 2
            for i in range(_cnt):
                ang = math.pi * 2 * i / _cnt + random.uniform(-0.4, 0.4)
                rr = random.uniform(20, 60)
                self.particles.spawn_particle(
                    self.player.x + math.cos(ang) * rr,
                    self.player.y + math.sin(ang) * rr,
                    math.cos(ang) * random.uniform(60, 140),
                    math.sin(ang) * random.uniform(60, 140),
                    (255, 200, 60) if i % 3 else (255, 240, 150), 0.6, 4)
            if hasattr(self, 'sweep_rings'):
                for _clr, _mr in (((255, 220, 80), 260 + 20 * lv), ((255, 160, 40), 180 + 12 * lv)):
                    self.sweep_rings.append({
                        "x": self.player.x, "y": self.player.y,
                        "r": 30, "max_r": _mr, "color": _clr,
                        "width": 7, "life": 0.55, "max_life": 0.55,
                    })
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 60, "超载爆发! x%.1f" % _mult,
                color=(255, 220, 80), lifetime=1.4))
            self.assets.play_sound_random(["boss_death", "explosion"])
        except Exception:
            pass
        return True

    def _skill_ice_nova(self):
        """冰霜新星（v2.9.46 重做）

        旧版：范围 200、冻结 2 秒、伤害 40~120，满级也就 4 秒 —— 在尸潮里
        等于挠痒。新版：
          · 半径/伤害随等级大幅成长（Lv5 半径 460、伤害 660）
          · 冻结时长 2.4 → 5.0 秒，冻结结束挂 MARK（受到暴击伤害 +100%）
          · Lv3 起附带"碎冰"：被冻结目标解冻瞬间额外吃一次伤害
        """
        lv = max(1, min(5, self._player_skill_level(self.player, SkillType.ICE_NOVA) or 1))
        _radius = {1: 190, 2: 240, 3: 300, 4: 380, 5: 460}[lv]
        _dmg = {1: 160, 2: 240, 3: 340, 4: 480, 5: 660}[lv]
        _freeze = {1: 2.4, 2: 3.0, 3: 3.6, 4: 4.2, 5: 5.0}[lv]

        self.apply_area_damage(self.player.x, self.player.y, _radius,
                               _dmg, "ice", self.player, freeze=_freeze)
        # 易伤标记 + 碎冰（对僵尸生效；玩家走 PvP 由 apply_area_damage 处理）
        try:
            for enemy in getattr(self, "enemies", [])[:]:
                if not getattr(enemy, "alive", False):
                    continue
                if math.hypot(enemy.x - self.player.x, enemy.y - self.player.y) > _radius:
                    continue
                try:
                    enemy.apply_buff(BuffType.MARK, duration=_freeze + 2.0)
                except Exception:
                    pass
                if lv >= 3:
                    # 冰晶碎裂：额外 25% 伤害
                    try:
                        enemy.take_damage(_dmg * 0.25)
                        self.damage_numbers.append(DamageNumber(
                            enemy.x, enemy.y, _dmg * 0.25, color=(160, 230, 255)))
                    except Exception:
                        pass
        except Exception:
            pass
        self.particles.spawn_explosion(self.player.x, self.player.y, BLUE, 60)
        self.camera.shake(8, 0.3)
        label = "绝对零度!" if lv >= 5 else "冰霜新星!"
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 40, label, color=BLUE, lifetime=1.5))
        return True

    # ==================== 黑洞 v2.20.0：引力小球 ====================
    # 旧版是"落点直接生成静态黑洞"。新版改成**可看见的飞行弹体**：
    #   短按 → 沿当前朝向直接射出一颗引力小球；
    #   长按 → 朝瞄准方向（含距离比例）射出小球。
    # 小球碰到任何实体（僵尸/敌阵营玩家/掩体）或飞到射程极限时炸开，
    # 在原地生成真黑洞（引力牵引 + 持续伤害）。
    # 结构字段（供 mix_effects / 渲染层消费）：
    #   x, y, vx, vy, owner, travel, max_travel, radius, damage, is_max
    GRAVITY_ORB_SPEED = 620.0

    def _bh_skill_params(self, player=None):
        """黑洞等级参数（半径/伤害/是否满级）"""
        pl = player or self.player
        bh_skill = pl.skill_tree.get_skill(SkillType.BLACK_HOLE) if pl else None
        if bh_skill and bh_skill.current_level > 0:
            return (int(bh_skill.get_effective_radius()),
                    int(bh_skill.get_effective_damage()),
                    bool(bh_skill.is_maxed()))
        return (150, 30, False)

    def _launch_gravity_orb(self, angle, distance):
        """射出引力小球。angle=弧度，distance=允许飞行的最大距离"""
        if not self.player:
            return False
        _radius, _damage, _is_max = self._bh_skill_params()
        if not hasattr(self, "gravity_orbs"):
            self.gravity_orbs = []
        _max = max(60.0, float(distance or self._get_skill_max_distance(SkillType.BLACK_HOLE)))
        self.gravity_orbs.append({
            "x": float(self.player.x), "y": float(self.player.y),
            "vx": math.cos(angle) * self.GRAVITY_ORB_SPEED,
            "vy": math.sin(angle) * self.GRAVITY_ORB_SPEED,
            "owner": self.player,
            "travel": 0.0, "max_travel": _max,
            "radius": _radius, "damage": _damage, "is_max": _is_max,
            "life": 0.0, "spin": 0.0,
        })
        try:
            self.particles.spawn_explosion(self.player.x, self.player.y, PURPLE, 12)
            self.camera.shake(3, 0.12)
        except Exception:
            pass
        return True

    def _skill_black_hole_launch(self):
        """短按：沿当前朝向直接发射引力小球"""
        _ang = math.radians(float(getattr(self.player, "facing_angle", 0.0) or 0.0))
        return self._launch_gravity_orb(_ang, self._get_skill_max_distance(SkillType.BLACK_HOLE))

    def _skill_black_hole(self, x, y):
        """长按/带瞄准：朝 (x, y) 方向按比例射出引力小球（P1..Pn 通用）"""
        if not self.player:
            return False
        try:
            dx, dy = float(x) - self.player.x, float(y) - self.player.y
            dist = math.hypot(dx, dy)
        except Exception:
            return False
        if dist < 1e-3:
            return self._skill_black_hole_launch()
        return self._launch_gravity_orb(math.atan2(dy, dx), dist)

    def _spawn_black_hole(self, x, y, radius=None, damage=None, is_max=None, owner=None):
        """引力小球炸开 → 生成真黑洞（引力/伤害/时长按等级）"""
        if radius is None or damage is None or is_max is None:
            _r, _d, _m = self._bh_skill_params()
            radius = _r if radius is None else radius
            damage = _d if damage is None else damage
            is_max = _m if is_max is None else is_max
        if not hasattr(self, 'black_holes'):
            self.black_holes = []
        self.black_holes.append({"x": x, "y": y, "timer": 10.0 if is_max else 5.0,
                                "radius": radius, "damage": damage,
                                # v2.11.0：自己的黑洞不吸/不伤自己
                                "owner": owner or getattr(self, "player", None),
                                "age": 0.0, "spin": 0.0})
        label = "奇点生成!" if is_max else "黑洞生成!"
        try:
            self.floating_texts.append(FloatingText(
                x, y - 30, label, color=PURPLE, lifetime=1.5))
            self.particles.spawn_explosion(x, y, PURPLE, 26)
            self.camera.shake(7, 0.25)
        except Exception:
            pass
        return True

    # ============================================================
    # 连锁闪电·被动（v2.22.7-internal6）
    # 攻击命中僵尸时，以「本次伤害的一定比例」向周围僵尸连锁；
    # 被连锁的僵尸可继续传播，跳数有上限，每跳按衰减系数递减。
    # ============================================================
    CHAIN_PASSIVE_TABLE = {
        1: {"hops": 3, "ratio": 0.45, "radius": 170.0},
        2: {"hops": 4, "ratio": 0.50, "radius": 185.0},
        3: {"hops": 5, "ratio": 0.56, "radius": 200.0},
        4: {"hops": 6, "ratio": 0.63, "radius": 220.0},
        5: {"hops": 7, "ratio": 0.70, "radius": 240.0},
    }
    CHAIN_PASSIVE_FALLOFF = 0.75      # 每多跳一层，伤害再乘 0.75
    CHAIN_PASSIVE_BRANCH = 4          # 每个节点最多向多少个目标分叉
    CHAIN_PASSIVE_MAX_HITS = 48       # 单次触发总命中上限，防止尸群爆炸
    CHAIN_PASSIVE_PER_ENEMY_CD = 0.12 # 同一僵尸作为「首个被命中目标」的触发间隔（秒）

    def _chain_passive_level(self, player):
        try:
            return int(self._player_skill_level(player, SkillType.CHAIN_LIGHTNING) or 0)
        except Exception:
            return 0

    def _on_enemy_damage_hook(self, enemy, damage, damage_type):
        """Enemy.take_damage 成功扣血后的全局回调（仅权威端）。

        用 _chain_resolving 重入守卫 + damage_type=='chain' 双重保证：
        连锁伤害本身不再开启新的连锁，传播由 _chain_bfs 显式递归完成。
        """
        try:
            if getattr(self, "_chain_resolving", False):
                return
            if damage_type == "chain" or enemy is None:
                return
            if not getattr(enemy, "alive", False) or getattr(enemy, "apostle_sleeping", False):
                return
            # 同一僵尸短时间内只作为起点触发一次（霰弹多弹/DoT 节流）
            now_ms = pygame.time.get_ticks()
            if now_ms < float(getattr(enemy, "_chain_cd_until", 0.0) or 0.0):
                return
            attacker = getattr(enemy, "_last_hit_player", None)
            if attacker is None:
                attacker = getattr(self, "player", None)
            lv = self._chain_passive_level(attacker)
            if lv <= 0:
                return
            cfg = self.CHAIN_PASSIVE_TABLE.get(lv) or self.CHAIN_PASSIVE_TABLE[1]
            enemy._chain_cd_until = now_ms + int(self.CHAIN_PASSIVE_PER_ENEMY_CD * 1000)
            self._chain_resolving = True
            try:
                self._chain_bfs(enemy, float(damage), cfg, set(), 0, 0, attacker)
            finally:
                self._chain_resolving = False
        except Exception:
            self._chain_resolving = False

    def _chain_hit_player(self, tgt, damage, sx, sy):
        """连锁闪电对敌方玩家结算（PvP）。口径与 apply_area_damage 的技能 AOE 一致：
        先过 PvP 技能倍率，再走玩家 take_damage 的技能抗性 / 无敌帧 / 击杀回调。"""
        try:
            dmg = float(damage)
            try:
                dmg = float(self._pvp_dmg_to_player(dmg, None, kind="skill"))
            except Exception:
                dmg *= 0.75
            try:
                from config import SOURCE_RESIST_SCALE as _SRC_RES
                _resist = float(_SRC_RES.get("skill", 0.45))
            except Exception:
                _resist = 0.45
            ret = tgt.take_damage(
                dmg, damage_type="chain", from_front=False,
                attack_x=float(sx), attack_y=float(sy),
                bypass_dodge=True, source="player", attacker=None,
                resist_scale=_resist)
            try:
                if isinstance(ret, (int, float)) and ret > 0:
                    self.damage_numbers.append(
                        __import__("ui_pkg.fx", fromlist=["DamageNumber"]).DamageNumber(
                            tgt.x, tgt.y, int(ret)))
            except Exception:
                pass
        except Exception:
            pass

    def _chain_bfs(self, src, orig_damage, cfg, visited, hop, total_hits, attacker=None):
        """从 src 向外传播一层；返回累计命中数。

        目标默认是周围僵尸；PvP 下同时把敌阵营玩家纳入连锁（合作模式
        pvp_targets 返回空，不会误伤队友）。玩家被命中后仍可作为中继，
        继续向其周围的僵尸 / 敌方玩家传播。
        """
        try:
            if hop >= int(cfg["hops"]) or total_hits >= self.CHAIN_PASSIVE_MAX_HITS:
                return total_hits
            radius = float(cfg["radius"])
            # 首跳比例作用于「原始命中伤害」，之后每跳乘衰减；不重复乘首跳比例
            jump_dmg = float(orig_damage) * float(cfg["ratio"]) * \
                (self.CHAIN_PASSIVE_FALLOFF ** hop)
            if jump_dmg <= 0:
                return total_hits
            sx = getattr(src, "x", 0.0)
            sy = getattr(src, "y", 0.0)
            cand = []
            for e in getattr(self, "enemies", []) or []:
                if e is src or e in visited:
                    continue
                if not getattr(e, "alive", False) or getattr(e, "apostle_sleeping", False):
                    continue
                dx = getattr(e, "x", 0.0) - sx
                dy = getattr(e, "y", 0.0) - sy
                d2 = dx * dx + dy * dy
                if d2 <= radius * radius:
                    cand.append((d2, e, False))
            # PvP 敌方玩家（pvp_targets 已过滤己方 / 死亡 / 倒地 / 施法者本人）
            player_targets = []
            try:
                _pvp_fn = getattr(self, "pvp_targets", None)
                if callable(_pvp_fn):
                    player_targets = list(_pvp_fn(attacker) or [])
            except Exception:
                player_targets = []
            for pl in player_targets:
                if pl is src or pl in visited:
                    continue
                if not getattr(pl, "alive", True) or getattr(pl, "downed", False):
                    continue
                dx = getattr(pl, "x", 0.0) - sx
                dy = getattr(pl, "y", 0.0) - sy
                d2 = dx * dx + dy * dy
                if d2 <= radius * radius:
                    cand.append((d2, pl, True))
            cand.sort(key=lambda t: t[0])
            for _d2, tgt, is_player in cand[:self.CHAIN_PASSIVE_BRANCH]:
                if total_hits >= self.CHAIN_PASSIVE_MAX_HITS:
                    break
                visited.add(tgt)
                if is_player:
                    self._chain_hit_player(tgt, jump_dmg, sx, sy)
                else:
                    try:
                        tgt.take_damage(jump_dmg, damage_type="chain")
                    except Exception:
                        pass
                self._spawn_chain_bolt(src, tgt)
                total_hits += 1
                total_hits = self._chain_bfs(
                    tgt, orig_damage, cfg, visited, hop + 1, total_hits, attacker)
        except Exception:
            pass
        return total_hits

    def _spawn_chain_bolt(self, a, b):
        """生成一条带随机折点的闪电折线（世界坐标，短生命）。"""
        try:
            import random as _r
            x1, y1 = float(a.x), float(a.y)
            x2, y2 = float(b.x), float(b.y)
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length, dx / length
            pts = [(x1, y1)]
            segs = 5
            for i in range(1, segs):
                t = i / float(segs)
                off = _r.uniform(-11.0, 11.0)
                pts.append((x1 + dx * t + nx * off,
                            y1 + dy * t + ny * off))
            pts.append((x2, y2))
            bolts = getattr(self, "chain_bolts", None)
            if not isinstance(bolts, list):
                bolts = []
                self.chain_bolts = bolts
            bolts.append({"pts": pts, "life": 0.16, "max": 0.16})
            if len(bolts) > 80:
                del bolts[:len(bolts) - 80]
        except Exception:
            pass

    def _skill_chain_lightning(self, angle):
        """[已被动化] 旧的主动闪电链入口保留为空实现，防止旧调用/旧存档报错。

        v2.22.7-internal6 起连锁闪电改为命中触发的被动，见 _on_enemy_damage_hook。
        """
        return False
        # ---- 以下为旧主动实现（不可达，保留备查）----
        """连锁闪电（v2.9.46 重做）

        旧版衰减 0.7^i：第 6 跳只剩 17% 伤害，弹射 4 次封顶 —— 打群怪不如一发
        步枪。新版：
          · 弹射次数 5/6/8/10/14，衰减改为 0.90^i（衰减慢得多）
          · Lv3 起每跳附带 0.45s 眩晕；Lv4 起必暴击
          · Lv5「雷神之怒」：每一跳在原地留下 2.2 秒雷暴区，持续电击
        """
        lv = max(1, min(5, self._player_skill_level(self.player, SkillType.CHAIN_LIGHTNING) or 1))
        _dmg = {1: 180, 2: 265, 3: 370, 4: 510, 5: 720}[lv]
        _range = {1: 260, 2: 300, 3: 350, 4: 410, 5: 500}[lv]
        _bounces = {1: 5, 2: 6, 3: 8, 4: 10, 5: 14}[lv]
        _stun = 0.45 if lv >= 3 else 0.0
        _crit = lv >= 4

        start_x, start_y = self.player.x, self.player.y
        _srch = _range + 180
        target_x = start_x + math.cos(angle) * _srch
        target_y = start_y + math.sin(angle) * _srch

        # v2.20.0：连锁闪电的候选目标 = 僵尸 + 敌阵营玩家（PvP 下此前完全不含玩家，
        # 所以 P2 的连锁闪电对敌玩家"看起来没伤害"）。
        _cands = []
        for _e in getattr(self, "enemies", [])[:]:
            if getattr(_e, "alive", False):
                _cands.append(_e)
        for _pl in self.pvp_targets(self.player):
            if getattr(_pl, "alive", True) and not getattr(_pl, "downed", False):
                _cands.append(_pl)

        closest, closest_dist = None, _srch
        for enemy in _cands:
            d = math.hypot(enemy.x - target_x, enemy.y - target_y)
            if d < closest_dist:
                closest_dist, closest = d, enemy
        if closest is None:
            return False

        hit_enemies = [closest]
        current = closest
        for _ in range(_bounces - 1):
            nxt, nd = None, _range
            for enemy in _cands:
                if enemy in hit_enemies or not getattr(enemy, "alive", False):
                    continue
                d = math.hypot(enemy.x - current.x, enemy.y - current.y)
                if d < nd:
                    nd, nxt = d, enemy
            if nxt is None:
                break
            hit_enemies.append(nxt)
            current = nxt

        for i, enemy in enumerate(hit_enemies):
            damage = _dmg * (0.90 ** i)
            if _crit:
                damage *= 1.5
            _is_pl = hasattr(enemy, "skill_tree") and enemy is not self.player
            if _is_pl:
                # 对玩家走独立 PvP 倍率 + 技能抗性（与 apply_area_damage 同口径）
                try:
                    _pdmg = self._pvp_dmg_to_player(damage, None, kind="skill")
                except Exception:
                    _pdmg = damage * 0.75
                try:
                    from zombie_pkg.mix_targets import SOURCE_RESIST_SCALE
                except Exception:
                    SOURCE_RESIST_SCALE = {}
                try:
                    enemy.take_damage(_pdmg, damage_type="lightning", from_front=False,
                                      bypass_dodge=True, source="player",
                                      resist_scale=SOURCE_RESIST_SCALE.get("skill", 0.45))
                except Exception:
                    pass
                if _stun > 0:
                    try:
                        enemy.buff_manager.add_buff(BuffType.STUN, duration=_stun)
                    except Exception:
                        pass
                try:
                    self.damage_numbers.append(DamageNumber(
                        enemy.x, enemy.y, int(_pdmg), color=YELLOW, is_crit=_crit))
                except Exception:
                    pass
                continue
            try:
                enemy.take_damage(damage)
                enemy.apply_buff(BuffType.STUN, duration=_stun) if _stun > 0 else None
            except Exception:
                pass
            try:
                self.damage_numbers.append(DamageNumber(
                    enemy.x, enemy.y, damage, color=YELLOW, is_crit=_crit))
                self.particles.spawn(enemy.x, enemy.y, YELLOW, 8)
            except Exception:
                pass
            if lv >= 5:
                try:
                    if not hasattr(self, "lightning_zones"):
                        self.lightning_zones = []
                    self.lightning_zones.append({
                        "x": enemy.x, "y": enemy.y, "radius": 90,
                        "timer": 2.2, "tick": 0.0, "damage": _dmg * 0.22,
                    })
                except Exception:
                    pass
            try:
                if not getattr(enemy, "alive", False):
                    self._on_enemy_death(enemy)
            except Exception:
                pass

        try:
            self.particles.spawn_explosion(self.player.x, self.player.y, YELLOW, 20)
            self.camera.shake(6, 0.25)
        except Exception:
            pass
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 40,
            "连锁闪电! x%d" % len(hit_enemies), color=YELLOW, lifetime=1.5))
        return True

    def _skill_berserk(self):
        """狂暴（v2.9.46 重做）

        旧版：攻速 x2、伤害 x2、固定 10 秒、受伤 +30%，等级只影响特效粒子数。
        新版：攻速 2.2 → 3.6 倍，伤害 2.1 → 4.2 倍，持续时间 6 → 12 秒；
              Lv3 起击杀回血 4%，Lv5 免疫控制并附带吸血。
        """
        lv = max(1, min(5, self._player_skill_level(self.player, SkillType.BERSERK) or 1))
        _atk = {1: 2.2, 2: 2.6, 3: 3.0, 4: 3.3, 5: 3.6}[lv]
        _dmg = {1: 2.1, 2: 2.5, 3: 3.0, 4: 3.6, 5: 4.2}[lv]
        _dur = {1: 6.0, 2: 7.5, 3: 9.0, 4: 10.5, 5: 12.0}[lv]

        self.player.berserk_active = True
        try:
            self.player.buff_manager.add_buff(BuffType.BERSERK, duration=_dur)
            _bb = self.player.buff_manager.get_buff(BuffType.BERSERK)
            if _bb:
                _bb.value = _atk
            self.player.buff_manager.add_buff(BuffType.DAMAGE_BOOST, duration=_dur)
            _db = self.player.buff_manager.get_buff(BuffType.DAMAGE_BOOST)
            if _db:
                _db.value = _dmg
            self.player.buff_manager.add_buff(BuffType.SPEED_BOOST, duration=_dur)
            _sb = self.player.buff_manager.get_buff(BuffType.SPEED_BOOST)
            if _sb:
                _sb.value = 1.2 if lv >= 2 else 1.1
            if lv >= 5:
                self.player.buff_manager.add_buff(BuffType.VAMPIRE, duration=_dur)
                self.player.buff_manager.add_buff(BuffType.INVINCIBLE, duration=0.8)
        except Exception:
            pass

        # 狂暴期间击杀回血（Lv3+）：挂一个计时器，由击杀回调读取
        self.berserk_lifesteal = 0.04 if lv >= 3 else 0.0
        self.berserk_timer = _dur

        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 40, "狂暴! 攻速x%.1f" % _atk,
            color=RED, lifetime=2.0))
        self.particles.spawn_explosion(self.player.x, self.player.y, RED, 35)
        self.camera.shake(10, 0.4)
        try:
            _cnt = 14 + lv * 3
            for i in range(_cnt):
                ang = math.pi * 2 * i / _cnt + random.uniform(-0.3, 0.3)
                rr = 30.0
                self.particles.spawn_particle(
                    self.player.x + math.cos(ang) * rr,
                    self.player.y + math.sin(ang) * rr,
                    math.cos(ang) * random.uniform(40, 90),
                    math.sin(ang) * random.uniform(40, 90),
                    (255, 60, 40) if i % 2 else (255, 140, 40), 0.5, 4)
            if hasattr(self, 'sweep_rings'):
                self.sweep_rings.append({
                    "x": self.player.x, "y": self.player.y,
                    "r": 40, "max_r": 220, "color": (255, 60, 40),
                    "width": 8, "life": 0.6, "max_life": 0.6,
                })
            self.assets.play_sound_random(["boss_death", "zombie_leap"])
        except Exception:
            pass
        return True

    def _skill_phantom_strike(self):
        """幻影打击（v2.9.46 重做）

        旧版：固定 3 个分身、每个 60 伤害、半径 40，满级也一模一样。
        新版：分身数量 4/6/8/10/14，每个分身 140/210/300/420/600 伤害，
              半径 70 → 120；Lv4 起分身落地爆炸，Lv5 起每命中一个敌人回复 2%
              生命并给玩家 1.5 秒 30% 减伤（"千影护体"）。
        """
        lv = max(1, min(5, self._player_skill_level(self.player, SkillType.PHANTOM_STRIKE) or 1))
        _clones = {1: 4, 2: 6, 3: 8, 4: 10, 5: 14}[lv]
        _dmg = {1: 140, 2: 210, 3: 300, 4: 420, 5: 600}[lv]
        _radius = {1: 70, 2: 80, 3: 90, 4: 105, 5: 120}[lv]

        _hits = 0
        for i in range(_clones):
            # 以面朝方向为轴散开，避免全部重叠在一点
            spread = (i - (_clones - 1) / 2.0) * (360.0 / max(1, _clones))
            rad = math.radians(self.player.facing_angle + spread)
            dist = 70 + (i % 3) * 45
            fx = self.player.x + math.cos(rad) * dist
            fy = self.player.y + math.sin(rad) * dist
            _hits += int(self.apply_area_damage(fx, fy, _radius, _dmg, "physical", self.player) or 0)
            try:
                self.particles.spawn_explosion(fx, fy, LIME, 25 if lv < 4 else 38)
                self.slash_arcs.append(SlashArc(
                    fx, fy, rad, 90, LIME, lifetime=0.4, kind="scythe",
                    start_radius=20, end_angle_offset=1.3))
            except Exception:
                pass
            if lv >= 4:
                try:
                    self.apply_area_damage(fx, fy, _radius * 1.1, _dmg * 0.35,
                                           "physical", self.player)
                except Exception:
                    pass
        try:
            self.camera.shake(5, 0.2)
        except Exception:
            pass
        if lv >= 5 and _hits > 0:
            try:
                self.player.heal(int(getattr(self.player, "max_hp", 100) * 0.02 * _hits))
                self.player.buff_manager.add_buff(BuffType.SHIELD, duration=1.5)
            except Exception:
                pass
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 40,
            "幻影打击! x%d" % _clones, color=LIME, lifetime=1.5))
        return True


    def _skill_medic_pod(self, x, y):
        """v2.14.0 战地生命舱：百分比治疗 + 范围减伤 + 清创；满级一次濒死保命。"""
        mp_skill = self.player.skill_tree.get_skill(SkillType.MEDIC_POD) if self.player else None
        lv = max(1, int(mp_skill.current_level)) if mp_skill and mp_skill.current_level > 0 else 1
        mp_radius = int(100 + 26 * (lv - 1))
        duration = 10.0 + 2.0 * (lv - 1)
        if not hasattr(self, 'medic_pods'):
            self.medic_pods = []
        pod = {
            "x": x, "y": y, "timer": duration, "heal_timer": 0.0,
            "radius": mp_radius, "level": lv,
            "timer_max": duration,   # v2.15.4：世界层剩余时间条需要总时长
            "heal_pct": 0.03 + 0.01 * (lv - 1),   # 每秒 3%~7% 最大生命
            "dr": 0.0 if lv < 3 else min(0.30, 0.12 + 0.06 * lv),
            "purify": lv >= 2,
            "cleanse_all": lv >= 4,
            "save_used": False,
            "owner": self.player,
            # v2.22.8：自动跟随/救援的治疗机器人
            "robot": True,
            "team": int(getattr(self.player, "team_id", 0) or 0),
            "mode": "follow", "moving": False, "rescuing": False, "face": 1,
        }
        self.medic_pods.append(pod)
        # 部署瞬间：清创 + 小口急救
        try:
            for _p in self._alive_players():
                if math.hypot(_p.x - x, _p.y - y) <= mp_radius:
                    _p.heal(int(getattr(_p, 'max_hp', 100) * 0.10))
                    if pod["purify"]:
                        for _bt in ("BLEED", "POISON"):
                            try:
                                _p.buff_manager.remove_buff(getattr(BuffType, _bt))
                            except Exception:
                                pass
                    if pod["cleanse_all"]:
                        _p.buff_manager.clear_debuffs()
        except Exception:
            pass
        label = "伊甸园展开!" if lv >= 5 else ("生命之泉展开!" if lv >= 4 else "战地生命舱部署!")
        self.floating_texts.append(FloatingText(x, y - 30, label, color=GREEN, lifetime=1.8))
        self.particles.spawn_explosion(x, y, GREEN, 26)
        return True

    # ==================== v2.14.0 磐石壁垒 ====================
    def _bulwark_half_angle(self, level):
        """v2.18.0：磐石壁垒改为 360° 全环（不再只挡正面）。

        用户口径：一整圈都挡，敌方玩家进不来，只有友方（含机动支援士兵）
        能自由穿行。所以这半角恒为 π —— 所有依赖 half 的求交/渲染自然闭环。
        """
        return math.pi

    # ==================== v2.15.0 新增技能 ====================
    def _skill_suicide_drone(self, angle=None, distance_ratio=1.0):
        """游隼蜂群：沿矩形走廊放出多架自爆无人机。

        短按沿当前朝向发射；长按可拉出矩形轨迹（预览由 SkillCaster 负责）。
        """
        pl = getattr(self, "player", None)
        if pl is None:
            return False
        sk = pl.skill_tree.get_skill(SkillType.SUICIDE_DRONE)
        if not sk or sk.current_level <= 0:
            return False
        lv = int(sk.current_level)
        count = 4 + (lv - 1)
        damage = 180.0 + 80.0 * (lv - 1)
        radius = 110.0 + 18.0 * (lv - 1)
        _ang = math.radians(float(angle if angle is not None else getattr(pl, "facing_angle", 0.0) or 0.0))
        _max_len = 780.0 + 90.0 * (lv - 1)
        _ratio = max(0.25, min(1.0, float(distance_ratio or 1.0)))
        _length = _max_len * _ratio
        _width = 116.0 + 18.0 * (lv - 1)
        _ux, _uy = math.cos(_ang), math.sin(_ang)
        _px, _py = -_uy, _ux
        _swarm = getattr(self, "drone_swarm", None)
        if not isinstance(_swarm, list):
            _swarm = []
            self.drone_swarm = _swarm
        for _i in range(count):
            _off = 0.0 if count <= 1 else (_i - (count - 1) / 2.0) * (_width / max(1, count - 1))
            _sx = float(pl.x) + _px * _off
            _sy = float(pl.y) + _py * _off
            _ex = float(pl.x) + _ux * _length + _px * _off
            _ey = float(pl.y) + _uy * _length + _py * _off
            _swarm.append({
                "x": _sx, "y": _sy,
                "sx": _sx, "sy": _sy,
                "ex": _ex, "ey": _ey,
                "angle": _ang, "speed": 520.0 + 18.0 * lv,
                "turn": 5.2,
                "seek": (960.0 + 55.0 * lv) * (1.35 if getattr(self, "scan_player_marks", None) or getattr(self, "scan_targets", None) else 1.0),
                "damage": damage, "radius": radius,
                "owner": pl, "team": int(getattr(pl, "team_id", 0) or 0),
                "delay": 0.09 * _i, "life": 7.0,
                # v2.15.4：蜂群改为极低耐久（8/10/12…），一发子弹即可击落
                "hp": 8.0 + 2.0 * (lv - 1), "max_hp": 8.0 + 2.0 * (lv - 1),
                "target": None, "acquire_t": 0.0, "trail_t": 0.0,
                "alive": True,
            })
        try:
            self.assets.play_sound("drone_launch")
        except Exception:
            pass
        self.floating_texts.append(FloatingText(
            pl.x, pl.y - 48, f"游隼蜂群 x{count}", color=(255, 170, 80), lifetime=1.6))
        self._bark("林昭", "游隼放，清空走廊。")
        return True

    def _drone_pick_target(self, dr):
        """敌方玩家最高优先级，其次最近僵尸。"""
        _owner = dr.get("owner")
        _best, _best_score = None, 1e18
        try:
            for _p in self._alive_players():
                if _p is _owner:
                    continue
                if int(getattr(_p, "team_id", 0) or 0) == int(dr.get("team", 0) or 0):
                    continue
                _d = math.hypot(_p.x - dr["x"], _p.y - dr["y"])
                if _d <= dr["seek"] and _d < _best_score:
                    _best, _best_score = _p, _d
        except Exception:
            pass
        if _best is not None:
            return _best
        try:
            for _e in list(getattr(self, "enemies", []) or []):
                if not getattr(_e, "alive", False):
                    continue
                _d = math.hypot(_e.x - dr["x"], _e.y - dr["y"])
                if _d <= dr["seek"] and _d < _best_score:
                    _best, _best_score = _e, _d
        except Exception:
            pass
        return _best

    # v2.19.4：游隼蜂群对**玩家**的整体伤害下调（对僵尸/士兵保持原样）。
    # 8 架一起扑上来、爆炸圈互相重叠时，旧版等于把玩家瞬间清空；现在
    # 单架对玩家只有 42%，同一目标 0.9 秒内被连爆还会继续衰减（0.45^n）。
    DRONE_PLAYER_SCALE = 0.35
    DRONE_STACK_WINDOW = 0.9
    # 一轮蜂群（含连爆衰减）对同一名玩家的总伤害上限 = 40% 最大生命。
    # 8 架一起扑上来时旧版等于必杀，现在最多打掉四成血，留出反打窗口。
    DRONE_VOLLEY_WINDOW = 2.6
    DRONE_VOLLEY_CAP = 0.40

    def _drone_explode(self, dr):
        _x, _y = float(dr["x"]), float(dr["y"])
        _own = dr.get("owner")
        # 先对「非玩家目标」（僵尸 / 公约士兵 / 支援单位）结算
        self.apply_area_damage(
            _x, _y, float(dr["radius"]), float(dr["damage"]),
            dtype="explosion", owner=_own, include_owner=False,
            scale_by_dist=True, status_kind="burn", status_duration=2.0,
            skip_players=True)
        # 再单独结算敌对玩家（带连爆衰减）
        try:
            _now = float(getattr(self, "play_time", 0.0) or 0.0)
            _log = getattr(self, "_drone_hit_log", None)
            if not isinstance(_log, dict):
                _log = {}
                self._drone_hit_log = _log
            _oteam = int(getattr(_own, "team_id", 0) or 0)
            for _p in self._alive_players():
                try:
                    if _p is _own or getattr(_p, "permanently_dead", False):
                        continue
                    if int(getattr(_p, "team_id", 0) or 0) == _oteam:
                        continue
                    _d = math.hypot(float(_p.x) - _x, float(_p.y) - _y)
                    if _d > float(dr["radius"]) + float(getattr(_p, "size", 16) or 16):
                        continue
                    _prev = _log.get(id(_p))
                    _mul = float(self.DRONE_PLAYER_SCALE)
                    _total = 0.0
                    _cnt = 0
                    if isinstance(_prev, (list, tuple)) and len(_prev) >= 3:
                        _last, _cnt, _total = float(_prev[0]), int(_prev[1]), float(_prev[2])
                        if _now - _last > self.DRONE_VOLLEY_WINDOW:
                            _cnt, _total = 0, 0.0
                        if _now - _last <= self.DRONE_STACK_WINDOW:
                            _mul *= 0.45 ** min(3, _cnt)
                    _hurt = float(dr["damage"]) * (1.0 - min(0.9, _d / max(1.0, float(dr["radius"])))) * _mul
                    # 一轮蜂群的总伤害封顶（对同一名玩家）
                    _cap = float(self.DRONE_VOLLEY_CAP) * max(1.0, float(getattr(_p, "max_hp", 100) or 100))
                    _hurt = min(_hurt, max(0.0, _cap - _total))
                    if _hurt <= 0:
                        _log[id(_p)] = [_now, _cnt + 1, _total]
                        continue
                    _log[id(_p)] = [_now, _cnt + 1, _total + _hurt]
                    try:
                        _hurt = self._pvp_dmg_to_player(_hurt, None, kind="skill")
                    except Exception:
                        _hurt *= 0.75
                    _p.take_damage(_hurt, damage_type="explosion", from_front=False,
                                   attack_x=_x, attack_y=_y, bypass_dodge=True,
                                   source="player", attacker=_own, resist_scale=0.45)
                    if self.damage_numbers:
                        from ui_pkg.fx import DamageNumber
                        self.damage_numbers.append(DamageNumber(_p.x, _p.y, int(_hurt),
                                                                damage_type="explosion"))
                except Exception:
                    continue
        except Exception:
            pass
        # v2.22.9：游隼蜂群补上火球+扩散环（尺寸跟随单架爆炸半径），并带伤害冲击波
        try:
            self._spawn_explosion_fx(
                _x, _y, float(dr.get("radius", 180.0)),
                color=(255, 150, 60), scale=0.8, shake=8.0,
                sound="explosion_small", particles=24)
        except Exception:
            pass
        dr["alive"] = False

    def _update_drones(self, dt):
        if self._net_is_client():
            return   # v2.15.4：房客端只渲染主机下发的实体，不本地推进

        _swarm = getattr(self, "drone_swarm", None)
        if not isinstance(_swarm, list) or not _swarm:
            return
        for _dr in list(_swarm):
            if not _dr.get("alive", True):
                try:
                    _swarm.remove(_dr)
                except Exception:
                    pass
                continue
            _dr["delay"] = float(_dr.get("delay", 0.0)) - float(dt)
            if _dr["delay"] > 0:
                continue
            _dr["life"] = float(_dr.get("life", 7.0)) - float(dt)
            if _dr["life"] <= 0:
                self._drone_explode(_dr)
                continue
            # 目标失效/超时则重新索敌
            _t = _dr.get("target")
            if _t is not None and (not getattr(_t, "alive", False)
                                   or math.hypot(_t.x - _dr["x"], _t.y - _dr["y"]) > _dr["seek"] * 1.25):
                _t = None
                _dr["target"] = None
            _dr["acquire_t"] = float(_dr.get("acquire_t", 0.0)) - float(dt)
            if _t is None and _dr["acquire_t"] <= 0:
                _t = self._drone_pick_target(_dr)
                _dr["target"] = _t
                _dr["acquire_t"] = 0.28
            _hit_t = None
            _hit_r = 22.0
            if _t is not None:
                _want = math.atan2(_t.y - _dr["y"], _t.x - _dr["x"])
                _aim = _want
                _hit_r = max(22.0, float(getattr(_t, "size", 16) or 16) + 10.0)
                # v2.20.2：无人机 520px/s，一帧能走 26px（低帧率更远），
                # 旧的"当前点距"判定会从目标身侧穿过去。改为扫掠：
                # 在移动之后用（旧位置 → 新位置）线段判定。
                _hit_t = _t
            else:
                # v2.15.3：无目标时**沿释放方向一直直线飞行**（旧版朝矩形走廊终点
                # 转向、抵达 30px 就自爆 —— 表现为"没敌人时蜂群飞一半就炸"）。
                # 现在直线巡航，直到寿命耗尽或撞上目标才引爆。
                _aim = float(_dr.get("angle", 0.0))
            _cur = float(_dr.get("angle", 0.0))
            _diff = (_aim - _cur + math.pi) % (math.pi * 2) - math.pi
            _max_turn = float(_dr.get("turn", 5.0)) * float(dt)
            _cur += max(-_max_turn, min(_max_turn, _diff))
            _dr["angle"] = _cur
            _sp = float(_dr.get("speed", 520.0))
            _px0, _py0 = float(_dr["x"]), float(_dr["y"])
            _dr["x"] += math.cos(_cur) * _sp * float(dt)
            _dr["y"] += math.sin(_cur) * _sp * float(dt)
            # v2.20.2：撞击目标改扫掠判定（线段 vs 目标圆）
            if _hit_t is not None:
                try:
                    from .sweep import swept_hit_circle
                except Exception:                            # pragma: no cover
                    from zombie_pkg.sweep import swept_hit_circle
                if swept_hit_circle(_px0, _py0, _dr["x"], _dr["y"],
                                    _hit_t.x, _hit_t.y, _hit_r):
                    self._drone_explode(_dr)
                    continue
            # v2.15.1：敌方子弹可以击落无人机，命中即空中爆炸
            _shot = False
            for _bl in (getattr(self, "enemy_projectiles", None), getattr(self, "projectiles", None)):
                if not isinstance(_bl, list):
                    continue
                for _pr in list(_bl):
                    try:
                        if not getattr(_pr, "alive", True):
                            continue
                        _po = getattr(_pr, "owner", None)
                        if _po is not None and int(getattr(_po, "team_id", 0) or 0) == int(_dr.get("team", 0) or 0):
                            continue
                        if _po is None and _bl is getattr(self, "projectiles", None):
                            continue
                        # v2.15.4：判定半径 22→34（无人机飞行快，旧半径几乎打不中）
                        # v2.20.2：子弹自身也快（弑星者 96px/帧），点判定会穿过无人机，
                        # 改为"子弹本帧线段 vs 无人机圆"。
                        try:
                            from .sweep import segment_circle_hit as _sch
                        except Exception:                    # pragma: no cover
                            from zombie_pkg.sweep import segment_circle_hit as _sch
                        _bpx = float(getattr(_pr, "prev_x", _pr.x) or _pr.x)
                        _bpy = float(getattr(_pr, "prev_y", _pr.y) or _pr.y)
                        if not _sch(_bpx, _bpy, float(_pr.x), float(_pr.y),
                                    float(_dr["x"]), float(_dr["y"]), 34.0):
                            continue
                        _dr["hp"] = float(_dr.get("hp", 1.0)) - float(getattr(_pr, "damage", 10.0) or 10.0)
                        _pr.alive = False
                        try:
                            _bl.remove(_pr)
                        except Exception:
                            pass
                        if _dr["hp"] <= 0:
                            _shot = True
                            break
                    except Exception:
                        continue
                if _shot:
                    break
            if _shot:
                self._drone_explode(_dr)
                continue
            _dr["trail_t"] = float(_dr.get("trail_t", 0.0)) - float(dt)
            if _dr["trail_t"] <= 0:
                _dr["trail_t"] = 0.05
                try:
                    self.particles.spawn_trail(_dr["x"], _dr["y"], (255, 160, 80))
                except Exception:
                    pass

    # ==================== v2.19.4 猎隼巡航弹：每名玩家独立弹槽 ====================
    # 旧版全局只有 guided_rocket / missile_view 两个单槽。P2 一发射就把 P1 的
    # 弹和视角一起顶掉 —— P1 的相机跳回本体、导弹失控乱飞，屏幕上只剩 P2 那发。
    # 现在按「发射者」分槽存弹（key = id(owner)），guided_rocket / missile_view
    # 保留为兼容别名（永远指向 P1 那发，没有则指第一发）。
    def _missile_map(self):
        _m = getattr(self, "_guided_rockets", None)
        if not isinstance(_m, dict):
            _m = {}
            self._guided_rockets = _m
        return _m

    def missiles_all(self):
        """所有在飞的巡航弹（渲染/更新/网络同步都用它）。"""
        return [g for g in list(self._missile_map().values())
                if isinstance(g, dict) and g.get("alive", True)]

    def missile_of(self, p):
        """这名玩家自己的那发弹（没有则 None）。"""
        if p is None:
            return None
        _g = self._missile_map().get(id(p))
        return _g if isinstance(_g, dict) else None

    def missile_view_of(self, p):
        """这名玩家此刻是否处于「导弹视角」（= 他有一发在飞的弹）。"""
        return self.missile_of(p) is not None

    def _sync_missile_alias(self):
        """刷新单发时代的兼容别名 guided_rocket / missile_view。"""
        _pl = getattr(self, "player", None)
        _mine = self.missile_of(_pl)
        _any = None
        for _g in self.missiles_all():
            _any = _g
            break
        _gr = _mine if _mine is not None else _any
        self.guided_rocket = _gr
        # missile_view 只代表「本机 P1 自己那发」——别人的弹不再抢占视角/HUD
        self.missile_view = ({"owner": _pl, "id": id(_pl)} if _mine is not None else None)
        return _gr

    def _drop_missile(self, gr):
        _m = self._missile_map()
        for _k in [k for k, v in _m.items() if v is gr]:
            _m.pop(_k, None)
        self._sync_missile_alias()

    def _skill_guided_rocket(self):
        """猎隼巡航弹：发射后进入导弹视角，手动操舵。"""
        pl = getattr(self, "player", None)
        if pl is None:
            return False
        sk = pl.skill_tree.get_skill(SkillType.GUIDED_ROCKET)
        if not sk or sk.current_level <= 0:
            return False
        lv = int(sk.current_level)
        _ang = math.radians(float(getattr(pl, "facing_angle", 0.0) or 0.0))
        # v2.15.4：巡航弹改为**极低耐久**（20/26/32）——敌方一发步枪弹就能打爆，
        # 之前 120~190 需要连打 4~6 发，等于"打不掉"。
        _hp = 20.0 + 6.0 * (lv - 1)
        self.guided_rocket = {
            "x": float(pl.x) + math.cos(_ang) * 34.0,
            "y": float(pl.y) + math.sin(_ang) * 34.0,
            "angle": _ang, "speed": 620.0, "turn_rate": 2.5,
            "hp": _hp, "max_hp": _hp,
            "owner": pl, "team": int(getattr(pl, "team_id", 0) or 0),
            "radius": 180.0 + 25.0 * (lv - 1),
            "damage": 520.0 + 140.0 * (lv - 1),
            "radar": (1500.0 + 100.0 * (lv - 1)) * (1.35 if getattr(self, "scan_player_marks", None) or getattr(self, "scan_targets", None) else 1.0),
            "timer": 11.0 + lv, "timer_max": 11.0 + lv, "armed": 0.35, "trail_t": 0.0,
            "contacts": [], "alive": True,
        }
        self._missile_map()[id(pl)] = self.guided_rocket
        self._sync_missile_alias()
        self._bark("林昭", "猎隼，接管。")
        if getattr(self, "scan_player_marks", None) or getattr(self, "scan_targets", None):
            self.floating_texts.append(FloatingText(
                pl.x, pl.y - 64, "声呐引导 · 雷达增益", color=(120, 235, 255), lifetime=1.6))
        try:
            self.assets.play_sound("missile_launch")
        except Exception:
            pass
        self.floating_texts.append(FloatingText(
            pl.x, pl.y - 48, "猎隼巡航弹 · 已接管", color=(255, 210, 90), lifetime=1.8))
        return True

    def _rocket_detonate(self, reason="manual", gr=None):
        """引爆一发巡航弹（v2.19.4：按弹结算，不再动别人的弹/视角）。

        gr 为 None 时退回旧接口语义：优先引爆 P1（self.player）那发，
        没有则引爆任意一发 —— 兼容老测试与外部调用。
        """
        if not isinstance(gr, dict):
            gr = self.missile_of(getattr(self, "player", None))
            if not isinstance(gr, dict):
                _all = self.missiles_all()
                gr = _all[0] if _all else None
        if not isinstance(gr, dict):
            # 状态不一致（有导弹视角却没弹）→ 兜底清干净，避免永久禁用射击/移动
            self._guided_rockets = {}
            self.guided_rocket = None
            self.missile_view = None
            return
        _x, _y = float(gr.get("x", 0.0)), float(gr.get("y", 0.0))
        # v2.15.3：伤害结算**必须**包在 try/finally 里，否则一次异常就把
        # 弹槽永久留在场上（射击键永远被判为"导弹视角"，移动被清零）。
        try:
            self.apply_area_damage(
                _x, _y, float(gr.get("radius", 180.0)), float(gr.get("damage", 500.0)),
                dtype="explosion", owner=gr.get("owner"), include_owner=False,
                scale_by_dist=True, status_kind="burn", status_duration=2.5)
        except Exception:
            pass
        finally:
            gr["alive"] = False
            self._drop_missile(gr)
            if gr.get("owner") is getattr(self, "player", None):
                self._prev_space = True   # 防止同一帧的射击键把下一发立刻引爆
            # 导弹视角期间松手的手指事件不可靠，退出视角时把该玩家触控状态归零
            try:
                _own = gr.get("owner")
                _tag = self.tag_of(_own) if _own is not None else None
                if not _tag:
                    _tag = "P2" if (_own is not None and _own is getattr(self, "player2", None)) else "P1"
                self._reset_touch_state_for(_tag)
            except Exception:
                pass
        # v2.22.9：猎隼巡航弹补上与爆炸半径匹配的火球/扩散环（此前只有零散粒子）
        try:
            self._spawn_explosion_fx(
                _x, _y, float(gr.get("radius", 180.0)),
                color=(255, 180, 70), scale=1.05, shake=22.0,
                sound="explosion", particles=46, big=True)
        except Exception:
            pass

    def _guided_input(self, gr):
        _mx, _my = 0.0, 0.0
        _owner = gr.get("owner")
        # v2.15.4：房客操控自己的巡航弹时，方向来自他的输入包
        # （旧版永远读主机的摇杆/键盘，房客怎么推都不转向）。
        try:
            _pid = getattr(_owner, "net_pid", None)
            if _pid is not None and getattr(self, "net_server", None) is not None:
                _inp = self.net_server.get_input(int(_pid)) or {}
                _rmx = float(_inp.get("mx", 0.0) or 0.0)
                _rmy = float(_inp.get("my", 0.0) or 0.0)
                if math.hypot(_rmx, _rmy) > 0.01:
                    return _rmx, _rmy
        except Exception:
            pass
        try:
            # v2.22.11：按发射者槽位取摇杆，P1-P4 通用。旧版只认 P2 摇杆、
            # 其余一律回退 P1，导致 P3/P4 巡航弹错误响应 P1 摇杆（"弹不听指挥"）。
            _idx = 1
            _idx = self.slot_of_player(_owner) if _owner is not None else 1
            if not isinstance(_idx, int) or _idx < 1:
                _idx = 1
            _js = None
            try:
                _js = self.control_of_slot(_idx, "joystick")
            except Exception:
                _js = None
            if _js is None and _idx == 1:
                _js = getattr(self, "joystick", None)
            if _js is not None:
                _d = _js.get_direction()
                if _d:
                    _mx, _my = float(_d[0]), float(_d[1])
        except Exception:
            pass
        # 键盘 WASD 只服务 P1（P3/P4 同屏走触控，共用键盘会串键）
        if _idx == 1 and abs(_mx) < 0.01 and abs(_my) < 0.01:
            try:
                _k = pygame.key.get_pressed()
                if _k[pygame.K_a] or _k[pygame.K_LEFT]:
                    _mx -= 1.0
                if _k[pygame.K_d] or _k[pygame.K_RIGHT]:
                    _mx += 1.0
                if _k[pygame.K_w] or _k[pygame.K_UP]:
                    _my -= 1.0
                if _k[pygame.K_s] or _k[pygame.K_DOWN]:
                    _my += 1.0
            except Exception:
                pass
        return _mx, _my

    def _guided_radar(self, gr):
        _out = []
        _r = float(gr.get("radar", 1500.0))
        try:
            for _t in list(getattr(self, "enemies", []) or []):
                if not getattr(_t, "alive", False):
                    continue
                _d = math.hypot(_t.x - gr["x"], _t.y - gr["y"])
                if _d <= _r:
                    _out.append({"x": float(_t.x), "y": float(_t.y), "dist": _d,
                                 "player": False, "boss": bool(getattr(_t, "is_boss", False)),
                                 "label": ""})
            for _p in self._alive_players():
                if _p is gr.get("owner"):
                    continue
                if int(getattr(_p, "team_id", 0) or 0) == int(gr.get("team", 0) or 0):
                    continue
                _d = math.hypot(_p.x - gr["x"], _p.y - gr["y"])
                if _d <= _r:
                    _out.append({"x": float(_p.x), "y": float(_p.y), "dist": _d,
                                 "player": True, "boss": False,
                                 "label": getattr(_p, "label", "P?")})
        except Exception:
            pass
        _out.sort(key=lambda c: c["dist"])
        gr["contacts"] = _out[:12]

    def _guided_fire_pressed(self, gr):
        """这发弹的主人这一刻是否按下了「主动引爆」（按 owner 分流输入）。"""
        _owner = gr.get("owner")
        _fire = False
        try:
            # v2.22.11：按发射者槽位读射击键，P1-P4 都能主动引爆。
            # 旧版只检查 P2 的 p2_controls 与 P1 的 touch_buttons/空格，P3/P4 无法引爆。
            _idx = self.slot_of_player(_owner) if _owner is not None else 1
            if not isinstance(_idx, int) or _idx < 1:
                _idx = 1
            _btn = None
            try:
                _btn = self.control_of_slot(_idx, "shoot")
            except Exception:
                _btn = None
            if _btn is not None and getattr(_btn, "just_pressed", False):
                _fire = True
            # P1 键盘空格引爆（触控 P1 走上面的按钮）
            if not _fire and _idx == 1:
                try:
                    if bool(pygame.key.get_pressed()[pygame.K_SPACE]) and not bool(getattr(self, "_prev_space", False)):
                        _fire = True
                except Exception:
                    pass
        except Exception:
            _fire = False
        if not _fire:
            # v2.15.4：房客按射击键 → 主机这边替他引爆
            try:
                _pid = getattr(_owner, "net_pid", None)
                if _pid is not None and getattr(self, "net_server", None) is not None:
                    _inp = self.net_server.get_input(int(_pid)) or {}
                    _fire = bool(_inp.get("shoot"))
            except Exception:
                _fire = False
        if _owner is not None and _owner is getattr(self, "player", None):
            try:
                self._prev_space = bool(pygame.key.get_pressed()[pygame.K_SPACE])
            except Exception:
                pass
        return bool(_fire)

    def _update_guided_rocket(self, dt):
        if self._net_is_client():
            return   # v2.15.4：房客端只渲染主机下发的实体，不本地推进

        # v2.19.4：逐发推进 —— 同屏双人/联机多人可以同时各控一发，
        # 谁的弹谁操舵、谁按键谁引爆，互不覆盖。
        for gr in list(self.missiles_all()):
            self._update_one_rocket(gr, dt)
        self._sync_missile_alias()

    def _update_one_rocket(self, gr, dt):
        if not isinstance(gr, dict):
            return
        if not gr.get("alive", True) or not getattr(gr.get("owner"), "alive", False):
            self._rocket_detonate("lost", gr)
            return
        gr["armed"] = max(0.0, float(gr.get("armed", 0.0)) - float(dt))
        gr["timer"] = float(gr.get("timer", 12.0)) - float(dt)
        if gr["timer"] <= 0:
            self._rocket_detonate("timeout", gr)
            return
        _mx, _my = self._guided_input(gr)
        if math.hypot(_mx, _my) > 0.18:
            _want = math.atan2(_my, _mx)
            _diff = (_want - float(gr["angle"]) + math.pi) % (math.pi * 2) - math.pi
            _max_turn = float(gr.get("turn_rate", 2.5)) * float(dt)
            gr["angle"] = float(gr["angle"]) + max(-_max_turn, min(_max_turn, _diff))
        _sp = float(gr.get("speed", 620.0))
        gr["x"] += math.cos(float(gr["angle"])) * _sp * float(dt)
        gr["y"] += math.sin(float(gr["angle"])) * _sp * float(dt)
        gr["trail_t"] = float(gr.get("trail_t", 0.0)) - float(dt)
        if gr["trail_t"] <= 0:
            gr["trail_t"] = 0.035
            try:
                self.particles.spawn_trail(gr["x"], gr["y"], (255, 190, 90))
            except Exception:
                pass
        self._guided_radar(gr)
        # 被敌方枪械/子弹击落（僵尸投射物 + 敌方玩家子弹），判定半径 34
        _hit_r = 34.0
        for _bl in [getattr(self, "enemy_projectiles", None),
                    getattr(self, "projectiles", None)]:
            if not isinstance(_bl, list):
                continue
            for _pr in list(_bl):
                try:
                    if not getattr(_pr, "alive", True):
                        continue
                    _po = getattr(_pr, "owner", None)
                    if _po is not None and _po is gr.get("owner"):
                        continue
                    if _po is not None and int(getattr(_po, "team_id", 0) or 0) == int(gr.get("team", 0) or 0):
                        continue
                    # 玩家子弹列表里没有 owner 的通常是自己的炮塔/载具火力
                    if _po is None and _bl is getattr(self, "projectiles", None):
                        continue
                    # v2.20.2：子弹一帧 96px（弑星者）远超 34 的判定半径，
                    # 点判定会整颗穿过去 → 用子弹本帧线段与弹体圆求交。
                    try:
                        from .sweep import segment_circle_hit as _sch2
                    except Exception:                        # pragma: no cover
                        from zombie_pkg.sweep import segment_circle_hit as _sch2
                    _bpx2 = float(getattr(_pr, "prev_x", _pr.x) or _pr.x)
                    _bpy2 = float(getattr(_pr, "prev_y", _pr.y) or _pr.y)
                    if not _sch2(_bpx2, _bpy2, float(_pr.x), float(_pr.y),
                                 float(gr["x"]), float(gr["y"]), _hit_r):
                        continue
                    gr["hp"] = float(gr.get("hp", 1.0)) - float(getattr(_pr, "damage", 10.0) or 10.0)
                    _pr.alive = False
                    try:
                        _bl.remove(_pr)
                    except Exception:
                        pass
                    try:
                        self.particles.spawn_explosion(_pr.x, _pr.y, (255, 220, 120), 8)
                    except Exception:
                        pass
                    if gr["hp"] <= 0:
                        self._rocket_detonate("shot_down", gr)
                        return
                except Exception:
                    continue
        # 射击键主动引爆（只在武装后）
        if gr.get("armed", 0.0) <= 0.0 and self._guided_fire_pressed(gr):
            self._rocket_detonate("manual", gr)

    # ==================== v2.15.1 机动支援 ====================
    def _skill_military_support(self):
        pl = getattr(self, "player", None)
        if pl is None:
            return False
        sk = pl.skill_tree.get_skill(SkillType.MILITARY_SUPPORT)
        if not sk or sk.current_level <= 0:
            return False
        lv = max(1, min(3, int(sk.current_level)))
        if not isinstance(getattr(self, "support_units", None), list):
            self.support_units = []
        if not isinstance(getattr(self, "support_fx", None), list):
            self.support_fx = []
        owner = pl
        team = int(getattr(pl, "team_id", 0) or 0)
        base_ang = math.radians(float(getattr(pl, "facing_angle", 0.0) or 0.0))
        ux, uy = math.cos(base_ang), math.sin(base_ang)
        px, py = -uy, ux
        _seq = [0]

        def _add(kind, name, ox, oy, hp, speed, rng, dmg, interval, size, color,
                 splash=0.0, combat=True, role="infantry", follow_ox=0.0, follow_oy=0.0,
                 armor=0.0, burst=0):
            _i = _seq[0]
            _seq[0] += 1
            # 队形：跟在召唤者身侧/身后，避免全部挤在准星方向
            _fx = follow_ox if follow_ox else -34.0 - (_i % 3) * 34.0
            _fy = follow_oy if follow_oy else ((_i % 4) - 1.5) * 42.0
            _u = {
                "kind": kind, "name": name,
                "x": float(pl.x) + ux * ox + px * oy,
                "y": float(pl.y) + uy * ox + py * oy,
                "hp": float(hp), "max_hp": float(hp),
                "speed": float(speed), "range": float(rng),
                "damage": float(dmg), "fire_interval": float(interval),
                "fire_timer": random.uniform(0.2, 0.7),
                "size": float(size), "color": color,
                "angle": base_ang, "owner": owner, "team": team, "team_id": team,
                "alive": True, "downed": False, "life": 46.0 + 5.0 * lv,
                "splash": float(splash), "hurt_fx": 0.0,
                "armor": max(0.0, min(0.8, float(armor or 0.0))),
                "burst_override": int(burst or 0),
                "target": None, "acquire": 0.0,
                "combat": bool(combat), "role": role,
                "follow_ox": float(_fx), "follow_oy": float(_fy),
                "drop_x": float(pl.x) + ux * 42.0 + px * _fy,
                "drop_y": float(pl.y) + uy * 42.0 + py * _fy,
                "delivered": False, "leave_t": 0.0,
            }
            self.support_units.append(_u)
            return _u

        # v2.22.9：召唤上限——每名玩家最多 12 名士兵 + 3 辆坦克（运兵车/直升机不计入）。
        # 上限按召唤者分别统计，P1/P2 各自独立；士兵为常驻单位（被打死才消失）。
        MAX_SUPPORT_SOLDIERS = 12
        MAX_SUPPORT_TANKS = 3
        MAX_SUPPORT_APC = 2

        def _alive_units():
            return [u for u in self.support_units
                    if u.get("owner") is owner and u.get("alive", True)]

        def _soldier_room():
            return max(0, MAX_SUPPORT_SOLDIERS - sum(
                1 for u in _alive_units() if u.get("role") == "infantry"))

        def _tank_room():
            return max(0, MAX_SUPPORT_TANKS - sum(
                1 for u in _alive_units() if u.get("kind") == "tank"))

        def _apc_room():
            return max(0, MAX_SUPPORT_APC - sum(
                1 for u in _alive_units() if u.get("kind") == "apc"))

        # Lv1/2 只出步兵；Lv3 还会出坦克。满员时不放技能、不进 CD。
        _blocked = (_soldier_room() <= 0 and (_tank_room() <= 0 or lv < 3))
        if _blocked:
            try:
                self.floating_texts.append(FloatingText(
                    pl.x, pl.y - 58, "支援已达上限（12 士兵 / 3 坦克）",
                    color=(255, 180, 120), lifetime=2.0))
            except Exception:
                pass
            return False

        _skipped = []

        def _add_infantry(*a, **kw):
            if _soldier_room() <= 0:
                _skipped.append("士兵")
                return None
            return _add(*a, **kw)

        def _add_tank(*a, **kw):
            if _tank_room() <= 0:
                _skipped.append("坦克")
                return None
            return _add(*a, **kw)

        def _add_apc(*a, **kw):
            if _apc_room() <= 0:
                return None
            return _add(*a, **kw)

        if lv == 1:
            # 运兵车只负责把班组建制送到前线，本身不参战
            _add_apc("apc", "运兵车", -360, 0, 1200, 175, 0, 0, 0, 30,
                     (150, 170, 120), combat=False, role="carrier", follow_oy=0.0)
            for _i in range(3):
                _add_infantry("rifle", "持械士兵", -300, (_i - 1) * 40, 168, 142, 700, 14, 0.58,
                              16, (150, 190, 150), follow_ox=-28.0,
                              follow_oy=(_i - 1) * 40.0)
        elif lv == 2:
            _add_apc("apc", "运兵车", -380, 0, 1200, 175, 0, 0, 0, 30,
                     (150, 170, 120), combat=False, role="carrier", follow_oy=0.0)
            for _i in range(4):
                _add_infantry("ranger", "机降突击兵", -320, (_i - 1.5) * 38, 215, 152, 820, 20, 0.46,
                              16, (120, 205, 190), follow_ox=-30.0,
                              follow_oy=(_i - 1.5) * 38.0)
            self.support_fx.append({"kind": "heli", "x": float(pl.x) + ux * 150,
                                    "y": float(pl.y) + uy * 150, "t": 0.0, "dur": 3.2})
        else:
            # v2.22.9 满级编制：1 名重机枪手（压制/长点射）+ 1 名突击手（均衡输出）
            # + 1 名重装持盾兵（高血量+45%减伤，顶在最前的肉盾），另呼叫 1 辆 AI 主战坦克。
            _add_infantry("hmg", "重机枪手", -24, -52, 330, 138, 860, 17, 0.42, 17,
                          (214, 190, 120), follow_ox=-30.0, follow_oy=-52.0,
                          armor=0.10, burst=6)
            _add_infantry("assault", "突击手", -24, 0, 285, 168, 820, 24, 0.34, 16,
                          (120, 205, 190), follow_ox=-30.0, follow_oy=0.0,
                          armor=0.05, burst=3)
            _add_infantry("shield", "重装持盾兵", 14, 52, 640, 118, 380, 20, 0.72, 19,
                          (150, 172, 208), follow_ox=-18.0, follow_oy=52.0,
                          armor=0.45, burst=2)
            # 主战坦克从后方驶入，体积与火力都明显高于步兵
            _add_tank("tank", "AI主战坦克", -330, 0, 1900, 82, 900, 210, 2.55,
                      54, (120, 135, 110), splash=135.0, role="armor",
                      follow_ox=-96.0, follow_oy=0.0)
            self.support_fx.append({"kind": "heli", "x": float(pl.x) + ux * 170,
                                    "y": float(pl.y) + uy * 170, "t": 0.0, "dur": 3.6})
            self.support_fx.append({"kind": "drop", "x": float(pl.x) - ux * 260,
                                    "y": float(pl.y) - uy * 260, "t": 0.0, "dur": 2.4})
        try:
            self.assets.play_sound_random(["ui_click", "cannon_fire"])
        except Exception:
            pass
        _cap_note = ""
        if _skipped:
            _cap_note = f"（{ '、'.join(sorted(set(_skipped))) }已达上限，未追加）"
        self.floating_texts.append(FloatingText(
            pl.x, pl.y - 58, f"机动支援 Lv.{lv} · 已呼叫{_cap_note}",
            color=(140, 235, 170), lifetime=2.0))
        self._bark("指挥部", "机动支援已出发，保持阵地。")
        return True

    def _support_pick_target(self, u):
        _owner = u.get("owner")
        _team = int(u.get("team", 0) or 0)
        _best, _bd = None, float(u.get("range", 800)) * 1.35
        try:
            for _p in self._alive_players():
                if _p is _owner or _p is None:
                    continue
                if int(getattr(_p, "team_id", 0) or 0) == _team:
                    continue
                _d = math.hypot(_p.x - u["x"], _p.y - u["y"])
                if _d <= _bd:
                    _best, _bd = _p, _d
        except Exception:
            pass
        if _best is not None:
            return _best
        try:
            for _e in list(getattr(self, "enemies", []) or []):
                if not getattr(_e, "alive", False):
                    continue
                _d = math.hypot(_e.x - u["x"], _e.y - u["y"])
                if _d <= _bd:
                    _best, _bd = _e, _d
        except Exception:
            pass
        return _best

    # ==================== 支援单位实弹（v2.16.2）====================
    # 以前支援兵是"瞬间命中"（直接 take_damage + 一条曳光线），观感上就是没有子弹。
    # 现在改成和远程僵尸同一套实体弹：真弹丸、真有飞行时间、真能被掩体/距离甩开。
    def _support_spawn_bullet(self, u, tgt, shell=False):
        if not isinstance(getattr(self, "support_bullets", None), list):
            self.support_bullets = []
        _tx = float(getattr(tgt, "x", u["x"]))
        _ty = float(getattr(tgt, "y", u["y"]))
        _ang = math.atan2(_ty - float(u["y"]), _tx - float(u["x"]))
        _spread = 0.055 if shell else 0.028
        _ang += random.uniform(-_spread, _spread)
        _speed = 6.4 if shell else 12.0          # 像素/帧（60fps）
        _kind = str(u.get("kind", "rifle"))
        if _kind == "tank":
            _col, _sz = (255, 190, 90), 6
        elif _kind == "elite":
            _col, _sz = (150, 235, 255), 4
        elif _kind == "ranger":
            _col, _sz = (170, 240, 220), 4
        else:
            _col, _sz = (235, 245, 190), 4
        _d = math.hypot(_tx - float(u["x"]), _ty - float(u["y"]))
        self.support_bullets.append({
            "x": float(u["x"]) + math.cos(_ang) * 14.0,
            "y": float(u["y"]) + math.sin(_ang) * 14.0,
            "vx": math.cos(_ang) * _speed, "vy": math.sin(_ang) * _speed,
            "angle": _ang, "traveled": 0.0, "alive": True,
            "range": max(120.0, min(980.0, _d + 90.0)),
            "damage": float(u.get("damage", 20)), "shell": bool(shell),
            "splash": float(u.get("splash", 0.0)) if shell else 0.0,
            "owner": u.get("owner"), "color": _col, "size": _sz,
            # v2.17.0：记住阵营，子弹才分得清「敌方玩家」和「自己人」
            "team": int(u.get("team", 0) or 0),
        })
        # 炮口闪光 / 曳光
        try:
            self.slash_arcs.append(SlashArc(
                float(u["x"]), float(u["y"]), _ang, 190 if shell else 130,
                _col, lifetime=0.07, kind="tracer"))
        except Exception:
            pass

    def _support_hostile_players(self, team, owner=None):
        """v2.17.0：支援单位的敌人名单 = 不同阵营的存活玩家。"""
        _out = []
        try:
            for _p in self._alive_players():
                if _p is None or _p is owner:
                    continue
                if int(getattr(_p, "team_id", 0) or 0) == int(team):
                    continue
                _out.append(_p)
        except Exception:
            pass
        return _out

    def _support_hit_player(self, p, damage, b):
        """支援子弹命中敌方玩家：走玩家自己的受伤入口（护甲/闪避/受击方向都生效）"""
        if p is None or damage <= 0:
            return
        try:
            p.take_damage(damage, damage_type="bullet", from_front=True,
                          attack_x=b["x"], attack_y=b["y"],
                          attacker=b.get("owner"), source="player")
        except Exception:
            return
        try:
            self.particles.spawn_blood(p.x, p.y, 6)
            self.damage_numbers.append(DamageNumber(p.x, p.y - 26, int(damage),
                                                    damage_type="bullet"))
        except Exception:
            pass

    def _update_support_bullets(self, dt):
        _bl = getattr(self, "support_bullets", None)
        if not _bl:
            return
        _enemies = [e for e in (getattr(self, "enemies", []) or [])
                    if e is not None and getattr(e, "alive", True)]
        _keep = []
        for b in _bl:
            if not b.get("alive", True):
                continue
            # v2.17.0：PvP 命中判定——支援兵打敌对玩家以前完全没有结算（子弹穿人而过）
            _hp_list = self._support_hostile_players(b.get("team", 0), b.get("owner"))
            _px, _py = b["x"], b["y"]
            _steps = max(1, int(math.hypot(b["vx"], b["vy"]) * float(dt) * 60 / 6.0) + 1)
            _stx = b["vx"] * float(dt) * 60 / _steps
            _sty = b["vy"] * float(dt) * 60 / _steps
            _hit = None
            for _i in range(_steps):
                b["x"] += _stx
                b["y"] += _sty
                for e in _enemies:
                    if not getattr(e, "alive", True):
                        continue
                    _r = float(getattr(e, "size", 16) or 16) + float(b["size"])
                    if abs(b["x"] - e.x) <= _r and abs(b["y"] - e.y) <= _r:
                        _hit = e
                        break
                if _hit is not None:
                    break
                for _hp in _hp_list:
                    if not getattr(_hp, "alive", True) or getattr(_hp, "downed", False):
                        continue
                    _r = float(getattr(_hp, "size", 16) or 16) + float(b["size"]) + 6.0
                    if abs(b["x"] - _hp.x) <= _r and abs(b["y"] - _hp.y) <= _r:
                        _hit = _hp
                        break
                if _hit is not None:
                    break
            b["traveled"] += math.hypot(b["x"] - _px, b["y"] - _py)
            if _hit is not None:
                b["alive"] = False
                try:
                    if b["shell"] and b["splash"] > 0:
                        self.apply_area_damage(b["x"], b["y"], b["splash"], b["damage"],
                                               dtype="explosion", owner=b.get("owner"),
                                               include_owner=False, scale_by_dist=True,
                                               status_kind="burn", status_duration=2.0)
                        self._spawn_explosion_fx(
                            b["x"], b["y"], float(b.get("splash", 120.0)),
                            color=(255, 176, 88), scale=0.5, shake=5.0,
                            sound="explosion_small", particles=16)
                        for _hp in _hp_list:
                            _d2 = math.hypot(_hp.x - b["x"], _hp.y - b["y"])
                            if _d2 <= b["splash"]:
                                self._support_hit_player(
                                    _hp, b["damage"] * max(0.35, 1.0 - _d2 / max(1.0, b["splash"])),
                                    b)
                    elif hasattr(_hit, "skill_tree"):
                        # 玩家目标：护甲/闪避/受击方向全部照常生效
                        self._support_hit_player(_hit, b["damage"], b)
                    else:
                        _hit.take_damage(b["damage"])
                        self.particles.spawn(_hit.x, _hit.y, b["color"], 4,
                                             size_range=(2, 4), velocity_range=(-40, 40),
                                             lifetime_range=(0.15, 0.35))
                        if not getattr(_hit, "alive", True):
                            self._on_enemy_death(_hit)
                except Exception:
                    pass
                continue
            if b["traveled"] >= b["range"]:
                if b["shell"] and b["splash"] > 0:
                    try:
                        self.apply_area_damage(b["x"], b["y"], b["splash"], b["damage"],
                                               dtype="explosion", owner=b.get("owner"),
                                               include_owner=False, scale_by_dist=True)
                        self._spawn_explosion_fx(
                            b["x"], b["y"], float(b.get("splash", 120.0)),
                            color=(255, 176, 88), scale=0.45, shake=4.0,
                            sound="explosion_small", particles=12)
                        for _hp in _hp_list:
                            _d2 = math.hypot(_hp.x - b["x"], _hp.y - b["y"])
                            if _d2 <= b["splash"]:
                                self._support_hit_player(
                                    _hp, b["damage"] * max(0.35, 1.0 - _d2 / max(1.0, b["splash"])),
                                    b)
                    except Exception:
                        pass
                continue
            _keep.append(b)
        self.support_bullets = _keep

    def _support_fire(self, u, tgt):
        """支援单位开火：一律打出实体弹（坦克是明确的炮弹，带落点爆炸）"""
        _shell = (str(u.get("kind", "")) == "tank")
        try:
            self._support_spawn_bullet(u, tgt, shell=_shell)
        except Exception:
            pass
        try:
            self.assets.play_sound_random(["shoot", "shoot_rifle", "cannon_fire"])
        except Exception:
            pass

    def _kill_support_unit(self, u):
        if not u.get("alive", True):
            return
        u["alive"] = False
        try:
            self.particles.spawn_explosion(u["x"], u["y"], (220, 200, 160), 16)
        except Exception:
            pass
        try:
            self.floating_texts.append(FloatingText(
                u["x"], u["y"] - 24, f"{u.get('name', '援军')}阵亡",
                color=(230, 140, 120), lifetime=1.2))
        except Exception:
            pass

    # ---- v2.15.4 护卫阵位 ----
    SUPPORT_FRONT_R = 104.0   # 平时站在玩家前方（挡在玩家与僵尸之间）
    SUPPORT_RING_R = 112.0    # 被四面合围时收缩成环形护卫
    SUPPORT_ARMOR_R = 196.0   # 载具/坦克的阵位半径更大，避免压住玩家

    def _support_surrounded(self, owner):
        """判断召唤者是否被四面合围：返回 (是否合围, 近敌数量)。

        统计 520px 内僵尸的方位角，取"最大空隙"，覆盖角 ≥248° 即视为四面来敌。
        """
        try:
            _cx, _cy = float(owner.x), float(owner.y)
        except Exception:
            return False, 0
        _angs = []
        for _e in list(getattr(self, "enemies", []) or []):
            try:
                if not getattr(_e, "alive", False):
                    continue
                _dx, _dy = float(_e.x) - _cx, float(_e.y) - _cy
                if math.hypot(_dx, _dy) <= 520.0:
                    _angs.append(math.atan2(_dy, _dx) % (math.pi * 2))
            except Exception:
                continue
        _n = len(_angs)
        if _n < 4:
            return False, _n
        _angs.sort()
        _gap = 0.0
        for _i in range(_n):
            _a0 = _angs[_i]
            _a1 = _angs[(_i + 1) % _n] + (math.pi * 2 if _i == _n - 1 else 0.0)
            _gap = max(_gap, _a1 - _a0)
        return (math.pi * 2 - _gap) >= math.radians(248.0), _n

    def _support_slot(self, u, owner, surrounded, idx, total):
        """返回该援军的阵位坐标与朝向：平时前方一字排开，被合围时环形分布。"""
        _base = math.radians(float(getattr(owner, "facing_angle", 0.0) or 0.0))
        _armor = u.get("kind") in ("tank", "apc")
        _shield = u.get("kind") == "shield"
        _n = max(1, int(total))
        if surrounded:
            _r = self.SUPPORT_ARMOR_R if _armor else self.SUPPORT_RING_R
            _bear = _base + (math.pi * 2) * (float(idx) / _n)
        else:
            _spread = math.radians(46.0)
            if _shield:
                # 重装持盾兵固定站在正前方中央，替队友挡线
                _off = 0.0
            else:
                _off = 0.0 if _n <= 1 else ((float(idx) / float(_n - 1)) - 0.5) * 2.0 * _spread
            if _armor:
                _r = self.SUPPORT_ARMOR_R
            elif _shield:
                _r = self.SUPPORT_FRONT_R + 18.0
            else:
                _r = self.SUPPORT_FRONT_R
            _bear = _base + _off
        return (float(owner.x) + math.cos(_bear) * _r,
                float(owner.y) + math.sin(_bear) * _r, _bear)

    SUPPORT_BURN_DPS = 14.0

    def _support_status_tick(self, u, dt):
        """v2.19.4：支援士兵的状态计时（燃烧 / 减速 / 眩晕 / 冻结）。

        这些键由 `apply_area_damage`（爆炸类技能）与地雷/火焰区域写入。
        旧版支援士兵是完全免疫的 dict，所以"炸弹炸不动士兵、冰冻冻不住"
        被用户当成硬 bug 报上来。
        """
        _alive = True
        for _k in ("burn_t", "slow_t", "stun_t", "freeze_t"):
            if float(u.get(_k, 0.0) or 0.0) > 0.0:
                u[_k] = max(0.0, float(u.get(_k, 0.0)) - float(dt))
        # 燃烧 DOT
        if float(u.get("burn_t", 0.0) or 0.0) > 0.0:
            _dps = float(u.get("burn_dps", self.SUPPORT_BURN_DPS) or self.SUPPORT_BURN_DPS)
            u["hp"] = float(u.get("hp", 0.0)) - _dps * float(dt)
            u["hurt_fx"] = 0.4
            if float(u["hp"]) <= 0:
                u["alive"] = False
                _alive = False
                try:
                    self.particles.spawn_explosion(u.get("x", 0.0), u.get("y", 0.0),
                                                  (170, 90, 70), 12)
                except Exception:
                    pass
        # 速度/开火门控：眩晕、冻结 = 定住；减速 = 六成速度
        _frozen = float(u.get("freeze_t", 0.0) or 0.0) > 0.0
        _stunned = float(u.get("stun_t", 0.0) or 0.0) > 0.0
        _slowed = float(u.get("slow_t", 0.0) or 0.0) > 0.0
        if _frozen or _stunned:
            u["_spd_mul"] = 0.0
            u["_can_fire"] = False
        elif _slowed:
            u["_spd_mul"] = 0.6
            u["_can_fire"] = True
        else:
            u["_spd_mul"] = 1.0
            u["_can_fire"] = True
        # 冻结的视觉：复用 hurt_fx 之外的淡蓝罩子（渲染层读 freeze_t）
        return _alive

    def _update_support_units(self, dt):
        try:
            self._update_support_bullets(dt)
        except Exception:
            pass
        if self._net_is_client():
            return   # v2.15.4：房客端只渲染主机下发的实体，不本地推进

        _us = getattr(self, "support_units", None)
        _slot_cache = {}

        def _slots_for(_owner):
            """同一召唤者每帧只统计一次合围情况（含阵型切换台词）"""
            _key = id(_owner)
            if _key in _slot_cache:
                return _slot_cache[_key]
            _sur, _cnt = self._support_surrounded(_owner)
            _members = [x for x in (_us or [])
                        if x.get("owner") is _owner and x.get("alive", True)
                        and x.get("combat", True)]
            _info = {"sur": _sur, "members": _members, "near": _cnt}
            _slot_cache[_key] = _info
            try:
                if bool(_sur) != bool(getattr(_owner, "_support_ring_on", False)):
                    _owner._support_ring_on = bool(_sur)
                    if _sur:
                        self._bark("突击班长", "四面都有！收成环形，把核心护在中间！", 3.6)
                        self.floating_texts.append(FloatingText(
                            float(_owner.x), float(_owner.y) - 74,
                            "援军环形护卫", color=(150, 230, 190), lifetime=1.8))
                    else:
                        self._bark("突击班长", "包围解除，散开前压！", 2.8)
            except Exception:
                pass
            return _info

        if isinstance(_us, list):
            for u in list(_us):
                if not u.get("alive", True):
                    try:
                        _us.remove(u)
                    except Exception:
                        pass
                    continue
                # v2.22.1：步兵班组建制改为**常驻**（只有被打死才消失）；
                # 运兵车 / 直升机 / 坦克仍按各自航时退场。
                if u.get("role") != "infantry":
                    u["life"] = float(u.get("life", 40.0)) - float(dt)
                    if u["life"] <= 0:
                        u["alive"] = False
                        continue
                else:
                    u["life"] = 1e9
                # v2.19.4：支援士兵也要吃状态（燃烧 DOT / 减速 / 眩晕 / 冻结），
                # 旧版他们是 dict，所有 BUFF 与爆炸都被无声吞掉。
                self._support_status_tick(u, dt)
                if not u.get("alive", True):
                    continue
                # ---- 运兵车：驶入 → 放下步兵 → 驶离，不参战 ----
                if u.get("role") == "carrier":
                    if not u.get("delivered"):
                        _dx = float(u.get("drop_x", u["x"])) - u["x"]
                        _dy = float(u.get("drop_y", u["y"])) - u["y"]
                        _dd = math.hypot(_dx, _dy)
                        if _dd <= 34.0:
                            u["delivered"] = True
                            u["leave_t"] = 0.0
                        else:
                            _want = math.atan2(_dy, _dx)
                            u["angle"] = _want
                            _sp = float(u.get("speed", 175)) * float(dt)
                            u["x"] += math.cos(_want) * _sp
                            u["y"] += math.sin(_want) * _sp
                    else:
                        u["leave_t"] = float(u.get("leave_t", 0.0)) + float(dt)
                        _want = float(u.get("angle", 0.0))
                        _sp = float(u.get("speed", 175)) * float(dt) * 1.15
                        u["x"] += math.cos(_want) * _sp
                        u["y"] += math.sin(_want) * _sp
                        if u["leave_t"] >= 1.8:
                            u["alive"] = False
                    continue
                if not u.get("combat", True):
                    continue
                u["fire_timer"] = float(u.get("fire_timer", 0.0)) - float(dt)
                u["muzzle"] = max(0.0, float(u.get("muzzle", 0.0) or 0.0) - float(dt))
                u["acquire"] = float(u.get("acquire", 0.0)) - float(dt)
                if u.get("target") is None or not getattr(u.get("target"), "alive", False) or u["acquire"] <= 0:
                    u["target"] = self._support_pick_target(u)
                    u["acquire"] = 0.35
                tgt = u.get("target")
                _owner = u.get("owner")
                _moved = False
                # v2.15.4：合围时优先回位守圈，不再为了追怪脱离阵位
                _slot_info = _slots_for(_owner) if _owner is not None else None
                _hold_line = bool(_slot_info and _slot_info.get("sur"))
                if tgt is not None:
                    _dx, _dy = tgt.x - u["x"], tgt.y - u["y"]
                    _dist = math.hypot(_dx, _dy) or 1.0
                    _want = math.atan2(_dy, _dx)
                    u["angle"] = _want
                    _keep_mul = (0.74 if u.get("kind") == "tank"
                                 else (0.42 if u.get("kind") == "shield" else 0.54))
                    _keep = float(u.get("range", 700)) * _keep_mul
                    _move = 0.0
                    if _dist > _keep * 1.2:
                        _move = 1.0
                    elif _dist < _keep * 0.52:
                        _move = -1.0
                    # 不允许追出召唤者太远，超出就回队
                    if _owner is not None and math.hypot(u["x"] - _owner.x, u["y"] - _owner.y) > 620:
                        _move = -0.6
                    if _move and not _hold_line:
                        _sp = (float(u.get("speed", 120)) * float(dt) * _move
                               * float(u.get("_spd_mul", 1.0) or 0.0))
                        u["x"] += math.cos(_want) * _sp
                        u["y"] += math.sin(_want) * _sp
                        _moved = True
                    # v2.17.0：连发。以前是「一次扣扳机打一枪」，机枪兵看起来在一发一发点射；
                    # 现在改成短点射队列：3~4 发按 0.07~0.12s 间隔连续出膛。
                    _bk = str(u.get("kind", "rifle"))
                    if _dist <= float(u.get("range", 700)) and u["fire_timer"] <= 0 \
                            and u.get("_can_fire", True) \
                            and int(u.get("burst_left", 0) or 0) <= 0:
                        u["fire_timer"] = float(u.get("fire_interval", 0.5))
                        if _bk == "tank":
                            _burst_n = 1
                        elif int(u.get("burst_override", 0) or 0) > 0:
                            _burst_n = int(u["burst_override"])
                        elif _bk == "elite":
                            _burst_n = 4
                        else:
                            _burst_n = 3
                        u["burst_left"] = _burst_n
                        u["burst_gap"] = 0.0
                        u["burst_target"] = tgt
                    if (int(u.get("burst_left", 0) or 0) > 0 and u.get("alive", True)
                            and u.get("_can_fire", True)):
                        _bt = u.get("burst_target") or tgt
                        if _bt is None or not getattr(_bt, "alive", True):
                            u["burst_left"] = 0
                            u["burst_gap"] = 0.0
                        else:
                            u["burst_gap"] = float(u.get("burst_gap", 0.0) or 0.0) - float(dt)
                            _g2 = 0
                            while int(u.get("burst_left", 0) or 0) > 0 \
                                    and float(u.get("burst_gap", 0.0) or 0.0) <= 0.0 and _g2 < 3:
                                _g2 += 1
                                u["muzzle"] = 0.08
                                self._support_fire(u, _bt)
                                u["burst_left"] = int(u.get("burst_left", 0)) - 1
                                u["burst_gap"] = float(u.get("burst_gap", 0.0) or 0.0) + (
                                    0.17 if _bk == "tank"
                                    else (0.06 if _bk == "hmg"
                                          else (0.075 if _bk == "elite" else 0.09)))
                # ===== v2.15.4：护卫阵位（前压站位 / 合围时环形护住玩家）=====
                if _owner is not None:
                    _info = _slot_info if _slot_info is not None else _slots_for(_owner)
                    try:
                        _mem = _info["members"]
                        _idx = _mem.index(u) if u in _mem else 0
                    except Exception:
                        _idx = 0
                    _tot = max(1, len(_info.get("members") or [u]))
                    _sx, _sy, _sbear = self._support_slot(u, _owner, _info["sur"], _idx, _tot)
                    # v2.22.10 阵型惰性：理想阵位随主人朝向/位置连续旋转，旧版每帧
                    # 直追理想点，士兵会频繁转向、左右横跳。对目标点做指数平滑 + 6px
                    # 死区（时间常数约 0.38s），站位变化更沉稳；朝向也做角度插值。
                    _fx = u.get("_form_x")
                    _fy = u.get("_form_y")
                    if _fx is None or _fy is None:
                        _fx, _fy = float(_sx), float(_sy)
                    else:
                        _jx = float(_sx) - float(_fx)
                        _jy = float(_sy) - float(_fy)
                        if _jx * _jx + _jy * _jy > 36.0:
                            _k = 1.0 - math.exp(-float(dt) * 2.6)
                            _fx += _jx * _k
                            _fy += _jy * _k
                    u["_form_x"] = _fx
                    u["_form_y"] = _fy
                    _fb = u.get("_form_bear")
                    if _fb is None:
                        _fb = float(_sbear)
                    else:
                        _da = math.atan2(math.sin(float(_sbear) - _fb),
                                          math.cos(float(_sbear) - _fb))
                        _fb += _da * min(1.0, float(dt) * 5.0)
                    u["_form_bear"] = _fb
                    _ddx, _ddy = _fx - u["x"], _fy - u["y"]
                    _dd = math.hypot(_ddx, _ddy)
                    _owner_dist = math.hypot(u["x"] - _owner.x, u["y"] - _owner.y)
                    # 追击中且离玩家不远 → 先打完再归位；被合围时无论如何先回位
                    _chasing = (tgt is not None and _info["sur"] is False
                                and _owner_dist <= 300.0 and _dist > float(u.get("range", 700)) * 0.9)
                    if _dd > 14.0 and (not _chasing or _info["sur"]):
                        _want2 = math.atan2(_ddy, _ddx)
                        u["angle"] = _want2
                        _sp = min(float(u.get("speed", 120)) * float(dt)
                                  * float(u.get("_spd_mul", 1.0) or 0.0), _dd)
                        u["x"] += math.cos(_want2) * _sp
                        u["y"] += math.sin(_want2) * _sp
                        _moved = True
                    elif tgt is None:
                        # 站定后朝阵位外侧（环形朝外 / 前压朝前）；用平滑后的朝向
                        u["angle"] = _fb
                # ===== v2.18.0：主人倒地 → 不顾一切扑回来救 =====
                if _owner is not None and getattr(_owner, "downed", False):
                    try:
                        if not u.get("rescue_bark"):
                            u["rescue_bark"] = True
                            self._bark("突击班长", "核心倒了！全员回防，把人拖起来！", 3.8)
                            self.floating_texts.append(FloatingText(
                                float(getattr(_owner, "x", u["x"])),
                                float(getattr(_owner, "y", u["y"])) - 64,
                                "援军回防救援", color=(150, 230, 190), lifetime=2.0))
                        _odx = float(_owner.x) - u["x"]
                        _ody = float(_owner.y) - u["y"]
                        _od = math.hypot(_odx, _ody)
                        if _od > 44.0:
                            _oang = math.atan2(_ody, _odx)
                            u["angle"] = _oang
                            _osp = min(float(u.get("speed", 120)) * float(dt) * 1.3, _od - 40.0)
                            u["x"] += math.cos(_oang) * _osp
                            u["y"] += math.sin(_oang) * _osp
                    except Exception:
                        pass
                # 敌方投射物命中
                for _pr in list(getattr(self, "enemy_projectiles", []) or []):
                    try:
                        if not getattr(_pr, "alive", True):
                            continue
                        if math.hypot(_pr.x - u["x"], _pr.y - u["y"]) > float(u.get("size", 16)) + 6:
                            continue
                        _pr_dmg = float(getattr(_pr, "damage", 10) or 10) * (
                            1.0 - max(0.0, min(0.8, float(u.get("armor", 0.0) or 0.0))))
                        u["hp"] = float(u.get("hp", 1.0)) - _pr_dmg
                        _pr.alive = False
                        try:
                            self.enemy_projectiles.remove(_pr)
                        except Exception:
                            pass
                        u["hurt_fx"] = 0.2
                        if u["hp"] <= 0:
                            self._kill_support_unit(u)
                            break
                    except Exception:
                        continue
                # 僵尸近身撕咬（v2.15.4：改成"咬一口"的节奏 + 最多两人同时撕咬，
                # 旧版按 damage*dt 连续结算，十几只僵尸叠在一起会让士兵 0.3 秒蒸发）
                if u.get("alive", True):
                    u["bite_t"] = float(u.get("bite_t", 0.0)) - float(dt)
                    if u["bite_t"] <= 0.0:
                        _near = []
                        for _e in list(getattr(self, "enemies", []) or [])[:64]:
                            if not getattr(_e, "alive", False):
                                continue
                            if math.hypot(_e.x - u["x"], _e.y - u["y"]) < float(u.get("size", 16)) + 18:
                                _near.append(_e)
                        if _near:
                            _near.sort(key=lambda _z: math.hypot(_z.x - u["x"], _z.y - u["y"]))
                            _bite = 0.0
                            for _z in _near[:2]:
                                _bite += min(float(getattr(_z, "damage", 10) or 10) * 0.55, 18.0)
                            _bite *= (1.0 - max(0.0, min(0.8, float(u.get("armor", 0.0) or 0.0))))
                            u["hp"] = float(u.get("hp", 1.0)) - _bite
                            u["hurt_fx"] = 0.2
                            u["bite_t"] = 0.55
                            if u["hp"] <= 0:
                                self._kill_support_unit(u)
        # 支援到场特效
        for _fx in list(getattr(self, "support_fx", []) or []):
            _fx["t"] = float(_fx.get("t", 0.0)) + float(dt)
            if _fx["t"] >= float(_fx.get("dur", 3.0)):
                try:
                    self.support_fx.remove(_fx)
                except Exception:
                    pass

    def _bark(self, speaker, text, duration=3.2):
        """非阻塞台词条：显示为「说话人: 内容」。"""
        try:
            if not isinstance(getattr(self, "barks", None), list):
                self.barks = []
            self.barks.append({"speaker": str(speaker), "text": str(text),
                              "t": 0.0, "dur": float(duration)})
            if len(self.barks) > 4:
                del self.barks[:-4]
        except Exception:
            pass

    def _update_barks(self, dt):
        for b in list(getattr(self, "barks", []) or []):
            b["t"] = float(b.get("t", 0.0)) + float(dt)
            if b["t"] >= float(b.get("dur", 3.0)):
                try:
                    self.barks.remove(b)
                except Exception:
                    pass

    def _skill_bulwark(self, angle=None):
        """在面前部署固定弧形壁垒。中心点固定，不随玩家移动。"""
        if self.player is None:
            return False
        sk = self.player.skill_tree.get_skill(SkillType.BULWARK)
        if not sk or sk.current_level <= 0:
            return False
        lv = max(1, int(sk.current_level))
        facing = math.radians(float(self.player.facing_angle or 0.0)) if angle is None else float(angle)
        radius = float(118 + 9 * (lv - 1))
        # v2.18.0：360° 环墙——圆心就放在施放者脚下，整圈把人和阵地圈起来
        cx = float(self.player.x)
        cy = float(self.player.y)
        hp = float(360 + 190 * lv)
        if not hasattr(self, 'arc_barriers'):
            self.arc_barriers = []
        # 同一玩家最多两面，旧的不叠加
        self.arc_barriers = [b for b in self.arc_barriers if b.get("owner") is not self.player]
        self.arc_barriers.append({
            "owner": self.player,
            "team": int(getattr(self.player, 'team_id', 0) or 0),
            "x": cx, "y": cy, "angle": facing,
            "radius": radius, "half": self._bulwark_half_angle(lv),
            "hp": hp, "max_hp": hp, "timer": 12.0 + 2.0 * (lv - 1),
            "level": lv, "flash": 0.0, "hit_cd": {},
        })
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 56,
            "磐石壁垒展开 360° · 耐久 %d" % int(hp), color=(210, 190, 140), lifetime=1.8))
        self.particles.spawn_explosion(cx, cy, (196, 174, 126), 22)
        self.assets.play_sound_random(["bash", "shield_block", "ui_click"])
        return True

    def _bulwark_segment_hit(self, x0, y0, x1, y1, team, damage, attacker=None, is_laser=False):
        """线段与所有敌对壁垒求交；命中则扣壁垒耐久并返回 True。"""
        try:
            for b in list(getattr(self, 'arc_barriers', []) or []):
                if int(b.get("team", 0)) == int(team):
                    continue
                dx, dy = x1 - x0, y1 - y0
                fx, fy = x0 - b["x"], y0 - b["y"]
                a = dx * dx + dy * dy
                if a < 1e-9:
                    continue
                c2 = fx * fx + fy * fy - b["radius"] * b["radius"]
                bq = fx * dx + fy * dy
                disc = bq * bq - a * c2
                if disc < 0:
                    continue
                sq = math.sqrt(disc)
                for t in ((-bq - sq) / a, (-bq + sq) / a):
                    if t < 0.0 or t > 1.0:
                        continue
                    hx, hy = x0 + dx * t, y0 + dy * t
                    ang = math.atan2(hy - b["y"], hx - b["x"])
                    diff = abs((ang - b["angle"] + math.pi) % (math.pi * 2) - math.pi)
                    if diff > b["half"]:
                        continue
                    _dmg = max(6.0, float(damage) * (0.22 if is_laser else 0.60))
                    b["hp"] = max(0.0, float(b["hp"]) - _dmg)
                    b["flash"] = 0.18
                    try:
                        self.particles.spawn(hx, hy, (235, 220, 170), 5,
                                             (2, 5), (-45, 45), (0.15, 0.35))
                    except Exception:
                        pass
                    if b["hp"] <= 0:
                        self._bulwark_break(b)
                    return True
            return False
        except Exception:
            return False

    def _bulwark_absorb_projectile(self, proj):
        """敌方子弹/投掷物撞壁垒。友方（同队）子弹直接穿过。"""
        if not getattr(proj, 'alive', True) or not getattr(self, 'arc_barriers', None):
            return False
        owner = getattr(proj, 'owner', None)
        if owner is None:
            # enemy_projectiles 没有 owner，默认按敌方处理
            team = -999
        else:
            team = int(getattr(owner, 'team_id', 0) or 0)
        x0 = float(getattr(proj, 'prev_x', proj.x))
        y0 = float(getattr(proj, 'prev_y', proj.y))
        if self._bulwark_segment_hit(x0, y0, float(proj.x), float(proj.y), team,
                                     getattr(proj, 'damage', 10) or 10,
                                     attacker=owner,
                                     is_laser=bool(getattr(proj, 'is_laser', False))):
            proj.alive = False
            return True
        return False

    def _bulwark_contains(self, b, x, y, pad=0.0):
        try:
            return math.hypot(float(x) - float(b["x"]), float(y) - float(b["y"])) < \
                float(b["radius"]) - float(pad)
        except Exception:
            return False

    def _bulwark_eject_hostile(self, obj, dt=0.0, is_player=True):
        """把敌对玩家/敌方支援单位挤出环墙。

        360° 环墙的语义：**进不去**。所以不管是「从外面撞上来」还是
        「墙立起来时已经在圈里」，一律推到环外；友方（同队）完全不受影响，
        可以从任意方向自由穿行 —— 包括机动支援的士兵。
        """
        try:
            if obj is None or not isinstance(getattr(self, "arc_barriers", None), list):
                return
            _is_dict = isinstance(obj, dict)
            if _is_dict:
                _team = int(obj.get("team", obj.get("team_id", 0)) or 0)
                _x = float(obj.get("x", 0.0))
                _y = float(obj.get("y", 0.0))
                _sz = float(obj.get("size", 18) or 18)
            else:
                _team = int(getattr(obj, "team_id", getattr(obj, "team", 0)) or 0)
                _x = float(getattr(obj, "x", 0.0))
                _y = float(getattr(obj, "y", 0.0))
                _sz = float(getattr(obj, "size", 18) or 18)
            for b in list(self.arc_barriers):
                if int(b.get("team", 0)) == _team:
                    continue
                _dx, _dy = _x - float(b["x"]), _y - float(b["y"])
                _d = math.hypot(_dx, _dy)
                _min_d = float(b["radius"]) + _sz * 0.5
                if _d >= _min_d:
                    continue
                if _d < 1e-4:
                    _dx, _dy, _d = 1.0, 0.0, 1.0
                _nx = float(b["x"]) + _dx / _d * _min_d
                _ny = float(b["y"]) + _dy / _d * _min_d
                if _is_dict:
                    obj["x"], obj["y"] = _nx, _ny
                else:
                    obj.x, obj.y = _nx, _ny
                _x, _y = _nx, _ny
                b["flash"] = max(float(b.get("flash", 0.0)), 0.1)
                if is_player:
                    try:
                        self.floating_texts.append(FloatingText(
                            _x, _y - 46, "环墙挡住了去路", color=(210, 190, 140), lifetime=0.8))
                    except Exception:
                        pass
        except Exception:
            pass

    def _bulwark_block_players(self, dt=0.0):
        """每帧把所有敌对玩家/敌方支援单位推出环墙（v2.18.0）。"""
        try:
            if not getattr(self, "arc_barriers", None):
                return
            for _p in self._all_players():
                if _p is None or not getattr(_p, "alive", True):
                    continue
                self._bulwark_eject_hostile(_p, dt, is_player=True)
            for _u in list(getattr(self, "support_units", []) or []):
                if not _u.get("alive", True):
                    continue
                self._bulwark_eject_hostile(_u, dt, is_player=False)
        except Exception:
            pass

    def _bulwark_block_enemy(self, enemy, dt):
        """阻挡敌人穿过弧面，并对壁垒造成持续撞击伤害。"""
        try:
            if not getattr(self, 'arc_barriers', None) or not getattr(enemy, 'alive', True):
                return
            ex, ey = float(enemy.x), float(enemy.y)
            esz = float(getattr(enemy, 'size', 16) or 16)
            for b in list(self.arc_barriers):
                dx, dy = ex - b["x"], ey - b["y"]
                d = math.hypot(dx, dy)
                if d < 1e-3:
                    continue
                ang = math.atan2(dy, dx)
                diff = abs((ang - b["angle"] + math.pi) % (math.pi * 2) - math.pi)
                margin = min(math.radians(28.0), math.asin(min(0.95, (esz + 12.0) / max(1.0, b["radius"]))))
                if diff > b["half"] + margin:
                    continue
                # v2.18.0：360° 全环——贴外侧的挡在门外，已经钻进圈里的也一并推出去
                if d > b["radius"] + esz + 20:
                    continue
                # 推回外侧，并给一点切向滑动，避免卡死
                target_d = b["radius"] + esz + 8
                enemy.x = b["x"] + dx / d * target_d
                enemy.y = b["y"] + dy / d * target_d
                # 撞击耐久（每个敌人 22/s，Boss 35/s）
                _rate = 35.0 if getattr(enemy, 'is_boss', False) else 22.0
                b["hp"] = max(0.0, float(b["hp"]) - _rate * float(dt))
                b["flash"] = 0.12
                if b["hp"] <= 0:
                    self._bulwark_break(b)
                    break
        except Exception:
            pass

    def _bulwark_break(self, b):
        try:
            if b not in self.arc_barriers:
                return
            self.arc_barriers.remove(b)
            self.particles.spawn_explosion(b["x"], b["y"], (196, 174, 126), 34)
            self.floating_texts.append(FloatingText(
                b["x"], b["y"] - 24, "壁垒破碎", color=(210, 190, 140), lifetime=1.2))
            # Lv5：破碎时正面震荡
            if int(b.get("level", 1)) >= 5:
                _ang = b["angle"]
                for e in self.enemies:
                    if not getattr(e, 'alive', True):
                        continue
                    _dx, _dy = e.x - b["x"], e.y - b["y"]
                    if math.hypot(_dx, _dy) > 240:
                        continue
                    if abs((math.atan2(_dy, _dx) - _ang + math.pi) % (math.pi * 2) - math.pi) > math.radians(85):
                        continue
                    e.x += _dx * 0.35
                    e.y += _dy * 0.35
                    try:
                        e.take_damage(90, damage_type="aoe")
                    except Exception:
                        pass
        except Exception:
            pass

    def _update_bulwark(self, dt):
        if self._net_is_client():
            return   # v2.15.4：房客端只渲染主机下发的实体，不本地推进

        for b in list(getattr(self, 'arc_barriers', []) or []):
            b["timer"] = float(b["timer"]) - float(dt)
            b["flash"] = max(0.0, float(b.get("flash", 0.0)) - float(dt))
            if b["timer"] <= 0 or b["hp"] <= 0:
                self._bulwark_break(b)

    # ==================== v2.14.0 远火支援 ====================
    def _skill_artillery(self, target=None):
        if self.player is None:
            return False
        sk = self.player.skill_tree.get_skill(SkillType.ARTILLERY)
        if not sk or sk.current_level <= 0:
            return False
        lv = max(1, int(sk.current_level))
        if target is None:
            _ang = math.radians(float(self.player.facing_angle or 0.0))
            target = (self.player.x + math.cos(_ang) * 760.0,
                      self.player.y + math.sin(_ang) * 760.0)
        tx, ty = float(target[0]), float(target[1])
        count = 3 + lv
        radius = float(150 + 30 * lv)
        damage = 280 + 240 * lv
        if not hasattr(self, 'artillery_shells'):
            self.artillery_shells = []
        for i in range(count):
            # 随机落点：不画范围圈，也不预告具体落点
            _a = random.uniform(0, math.pi * 2)
            _r = random.uniform(0.15, 1.0) * radius
            ix = tx + math.cos(_a) * _r
            iy = ty + math.sin(_a) * _r
            # 从远方某方向切入，形成弧线
            _sa = random.uniform(0, math.pi * 2)
            _sd = random.uniform(1300.0, 1700.0)
            sx = ix + math.cos(_sa) * _sd
            sy = iy + math.sin(_sa) * _sd
            self.artillery_shells.append({
                "sx": sx, "sy": sy, "tx": ix, "ty": iy,
                "x": sx, "y": sy, "t": -0.22 * i,
                "dur": 1.15 + random.uniform(0.0, 0.25),
                "arc": 420.0 + random.uniform(-60.0, 80.0),
                "damage": float(damage) * (1.45 if (i == count - 1 and lv >= 5) else 1.0),
                "radius": 150.0 + 22.0 * lv,
                "owner": self.player,
                "team": int(getattr(self.player, 'team_id', 0) or 0),
                "heavy": bool(i == count - 1 and lv >= 5),
                "done": False,
            })
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 56, "远火支援已呼叫 · 注意弹着", color=(255, 186, 110), lifetime=2.2))
        self._bark("指挥部", "远火支援，放。")
        self.assets.play_sound_random(["ui_click", "explosion"])
        return True

    def _update_artillery(self, dt):
        if self._net_is_client():
            return   # v2.15.4：房客端只渲染主机下发的实体，不本地推进

        if not getattr(self, 'artillery_shells', None):
            return
        for sh in list(self.artillery_shells):
            sh["t"] = float(sh["t"]) + float(dt)
            if sh["t"] < 0:
                continue
            u = min(1.0, float(sh["t"]) / max(0.01, float(sh["dur"])))
            # 二次贝塞尔：起点 → 高空控制点 → 落点
            mx, my = (sh["sx"] + sh["tx"]) * 0.5, (sh["sy"] + sh["ty"]) * 0.5
            dx, dy = sh["tx"] - sh["sx"], sh["ty"] - sh["sy"]
            dl = math.hypot(dx, dy) or 1.0
            px, py = -dy / dl, dx / dl
            cx, cy = mx + px * sh["arc"], my + py * sh["arc"]
            iu = 1.0 - u
            sh["x"] = iu * iu * sh["sx"] + 2 * iu * u * cx + u * u * sh["tx"]
            sh["y"] = iu * iu * sh["sy"] + 2 * iu * u * cy + u * u * sh["ty"]
            # 尾迹
            try:
                self.particles.spawn(sh["x"], sh["y"], (255, 190, 120), 2,
                                     (2, 4), (-18, 18), (0.18, 0.4))
            except Exception:
                pass
            if u >= 1.0 and not sh["done"]:
                sh["done"] = True
                self._artillery_impact(sh)
                self.artillery_shells.remove(sh)

    def _artillery_impact(self, sh):
        x, y = float(sh["tx"]), float(sh["ty"])
        radius = float(sh.get("radius", 180))
        damage = float(sh.get("damage", 600))
        owner = sh.get("owner")
        team = int(sh.get("team", 0))
        # 爆炸表现
        try:
            if not hasattr(self, "blast_fx"):
                self.blast_fx = []
            self.blast_fx.append({"x": x, "y": y, "t": 0.0, "dur": 1.6,
                                  "r0": 24, "r1": radius * 0.85, "kind": "ring"})
            self.particles.spawn_explosion(x, y, ORANGE, 46 if not sh.get("heavy") else 80)
            self.camera.shake(18 if sh.get("heavy") else 9, 0.45)
            self.assets.play_sound("explosion")
        except Exception:
            pass
        # v2.22.10：敌方世界事件炮击（enemy_fired）只炸玩家，不伤害僵尸；
        # 旧版弹体因 schema 缺失根本飞不到这里（见 _world_event_barrage_shell）。
        if sh.get("enemy_fired"):
            try:
                self._damage_players_near(
                    x, y, radius, damage, dtype="explosion",
                    from_front=False, attacker=None)
            except Exception:
                pass
            # v3.0.0：敌方炮击同样摧毁落点附近停放的载具（无主世界伤害）
            try:
                self._damage_parked_vehicles_near(
                    x, y, radius, damage, owner=None,
                    enemy_world=True, damage_type="explosion")
            except Exception:
                pass
            # 注意：不挂伤害冲击波——冲击波只伤施法者的敌人（僵尸），
            # 敌方炮击若挂波会反过来炸死僵尸，与"敌弹只打玩家"矛盾。
            return
        for e in self.enemies[:]:
            if not getattr(e, 'alive', True):
                continue
            _d = math.hypot(e.x - x, e.y - y)
            if _d <= radius + float(getattr(e, 'size', 16) or 16):
                _fall = max(0.35, 1.0 - _d / max(1.0, radius))
                try:
                    e._last_hit_team = team
                    e._last_hit_player = owner
                    e.take_damage(damage * _fall, damage_type="explosion")
                    self.damage_numbers.append(DamageNumber(e.x, e.y, damage * _fall, damage_type="explosion"))
                    if not e.alive:
                        self._on_enemy_death(e)
                except Exception:
                    pass
        # v2.22.10：玩家炮击与其它爆炸统一，附带一道伤害冲击波（仅伤敌方）
        try:
            self._spawn_damage_shockwave(
                x, y, radius, damage, owner=owner, include_owner=False)
        except Exception:
            pass
        # PvP：只打敌方玩家；绝不伤自己与同队
        if getattr(self.config, 'pvp_enabled', False):
            for p in self._all_players():
                if p is owner or not getattr(p, 'alive', True) or getattr(p, 'downed', False):
                    continue
                if int(getattr(p, 'team_id', 0) or 0) == team:
                    continue
                _d = math.hypot(p.x - x, p.y - y)
                if _d <= radius + float(getattr(p, 'size', 20) or 20):
                    _fall = max(0.35, 1.0 - _d / max(1.0, radius))
                    try:
                        p.take_damage(damage * _fall, damage_type="explosion",
                                      attack_x=x, attack_y=y, attacker=owner,
                                      bypass_dodge=True, source="player")
                    except Exception:
                        pass
        # v3.0.0：玩家炮击也会波及停放载具（己方同队车跳过，PvP 敌方车可摧毁）
        try:
            self._damage_parked_vehicles_near(
                x, y, radius, damage, owner=owner,
                enemy_world=False, damage_type="explosion")
        except Exception:
            pass

    # v2.7.0：冲击波技能已从技能池移除，由无畏冲锋取代

    def _skill_war_cry(self):
        """战吼：获得伤害+攻速+护盾三重buff"""
        skill = self.player.skill_tree.get_skill(SkillType.WAR_CRY)
        level = skill.current_level if skill else 1
        durations = {1: 5.0, 2: 7.0, 3: 10.0}
        damage_mults = {1: 1.5, 2: 1.8, 3: 2.2}
        attack_mults = {1: 1.3, 2: 1.5, 3: 1.8}
        dur = durations.get(level, 5.0)
        self.player.buff_manager.add_buff(BuffType.DAMAGE_BOOST, duration=dur)
        self.player.buff_manager.add_buff(BuffType.HASTE, duration=dur)
        self.player.buff_manager.add_buff(BuffType.SHIELD, duration=dur)
        db = self.player.buff_manager.get_buff(BuffType.DAMAGE_BOOST)
        if db:
            db.value = damage_mults.get(level, 1.5)
        hb = self.player.buff_manager.get_buff(BuffType.HASTE)
        if hb:
            hb.value = attack_mults.get(level, 1.3)
        self.floating_texts.append(FloatingText(self.player.x, self.player.y - 50, "战吼！", color=GOLD, lifetime=2.0))
        self.particles.spawn_explosion(self.player.x, self.player.y, GOLD, 20)
        self.camera.shake(3, 0.2)
        self.assets.play_sound("weapon_switch")
        self.war_cry_timer = dur
        return True

    def _skill_purify(self):
        """净化：清除所有debuff并获得短暂无敌"""
        skill = self.player.skill_tree.get_skill(SkillType.PURIFY)
        level = skill.current_level if skill else 1
        self.player.buff_manager.clear_debuffs()
        inv_durations = {1: 2.0, 2: 3.0, 3: 5.0}
        self.player.buff_manager.add_buff(BuffType.INVINCIBLE, duration=inv_durations.get(level, 2.0))
        if level >= 2:
            heal_amount = self.player.max_hp * (0.3 if level == 2 else 1.0)
            self.player.heal(heal_amount)
        self.floating_texts.append(FloatingText(self.player.x, self.player.y - 50, "净化！", color=WHITE, lifetime=2.0))
        self.particles.spawn(self.player.x, self.player.y, WHITE, 30, (2, 6), (-4, 4), (0.3, 0.8))
        self.particles.spawn(self.player.x, self.player.y, (200, 220, 255), 20)
        self.assets.play_sound("pickup_item")
        return True

    # ========== 传说级武器专属技能 ==========
    def _legendary_skill_level(self, skill_type, player=None):
        """读取传说专属技能当前等级（与武器等级同步，施放前先同步一次）"""
        try:
            pl = player if player is not None else self.player
            self._sync_legendary_skill_level(pl)
            sk = pl.skill_tree.get_skill(skill_type)
            if sk:
                return max(1, min(sk.max_level, sk.current_level))
        except Exception:
            pass
        return 1

    def _skill_scythe_dance(self):
        """死神镰刀专属·死亡轮回：360°满月斩风暴，多段收割周围所有敌人"""
        lv = self._legendary_skill_level(SkillType.SCYTHE_DANCE)
        seg = {1: 3, 2: 4, 3: 5, 4: 6, 5: 8}[lv]
        radius = {1: 300, 2: 320, 3: 340, 4: 360, 5: 400}[lv]
        dmg = 60 * seg
        dmg *= (self.player.damage_multiplier *
                self.player.buff_manager.get_damage_mult() *
                getattr(self.player, 'damage_mult', 1.0))
        # 对范围内所有敌人造成多段收割伤害
        for e in list(self.enemies):
            if not getattr(e, 'alive', True):
                continue
            if math.hypot(e.x - self.player.x, e.y - self.player.y) <= radius:
                e.take_damage(dmg, damage_type="aoe")
        # v2.22.8：死亡轮回此前只结算僵尸（self.enemies），PvP 同屏/联机时
        # 对敌方玩家完全无伤害。这里走与近战命中敌人玩家一致的完整伤害链。
        try:
            if getattr(self.config, 'pvp_enabled', False):
                _my_team = int(getattr(self.player, 'team_id', 0) or 0)
                for _pp in self._all_players():
                    if _pp is self.player or not getattr(_pp, 'alive', True):
                        continue
                    # 与 PvP 近战一致：已倒地/濒死的玩家不被这招追加收割
                    if getattr(_pp, 'downed', False) or getattr(_pp, 'bleedout', False):
                        continue
                    if int(getattr(_pp, 'team_id', 0) or 0) == _my_team:
                        continue
                    if math.hypot(_pp.x - self.player.x, _pp.y - self.player.y) <= radius:
                        _pp.take_damage(
                            dmg, damage_type="aoe",
                            attack_x=self.player.x, attack_y=self.player.y,
                            source='player', attacker=self.player)
                        self.damage_numbers.append(
                            DamageNumber(_pp.x, _pp.y - 20, int(dmg), color=(210, 130, 250)))
        except Exception:
            pass
        # 特效：满月紫刃 × seg 道 + 双层扩散环 + 屏幕震动
        for i in range(seg):
            ang = (math.pi * 2 / seg) * i + random.uniform(-0.12, 0.12)
            self.slash_arcs.append(SlashArc(
                self.player.x, self.player.y, ang, radius * 0.85,
                (190, 80, 230), lifetime=0.6, kind="scythe",
                start_radius=radius * 0.5, end_angle_offset=3.0))
        for rr, tt in ((radius, 0.55), (radius * 0.65, 0.7)):
            self.sweep_rings.append({
                "x": self.player.x, "y": self.player.y,
                "r": rr * 0.3, "max_r": rr, "color": (190, 80, 230),
                "width": max(5, int(rr * 0.05)), "life": tt, "max_life": tt,
            })
        self.camera.shake(14, 0.5)
        self.particles.spawn(self.player.x, self.player.y, (200, 110, 245), 40, (2, 7), (-6, 6), (0.3, 0.9))
        self.assets.play_sound_random(["melee_swing", "scythe_sweep", "shoot_pistol"])
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 55, "死亡轮回！", color=(210, 130, 250), lifetime=1.6))
        return True

    def _skill_minigun_overdrive(self):
        """加特林专属·过热倾泻：射速暴增 + 弹药无限"""
        lv = self._legendary_skill_level(SkillType.MINIGUN_OVERDRIVE)
        dur = {1: 3.0, 2: 4.0, 3: 5.0, 4: 6.0, 5: 8.0}[lv]
        mult = {1: 2.5, 2: 3.0, 3: 3.5, 4: 4.0, 5: 4.5}[lv]
        self.player.overdrive_timer = dur
        self.player.overdrive_mult = mult
        self.player.overdrive_burn = (lv >= 4)
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 55, f"过热倾泻 x{mult:.1f}！", color=(255, 160, 60), lifetime=1.6))
        self.particles.spawn(self.player.x, self.player.y, (255, 170, 60), 30, (2, 6), (-5, 5), (0.2, 0.7))
        self.assets.play_sound("minigun")
        return True

    def _skill_plasma_overload(self):
        """弑星者专属·超新星倾泻（v2.11.0）

        与加特林「过热倾泻」的区别：这里**不送无限弹**，只取消射击间隔。
        20 发弹匣会在 2~3 秒内打空，然后进入 4.8s 的充能换弹 ——
        强度来自爆发窗口，而不是无脑按住不放。
        """
        try:
            lv = self._legendary_skill_level(SkillType.PLASMA_OVERLOAD)
            dur = {1: 4.0, 2: 5.0, 3: 6.0, 4: 7.0, 5: 8.0}[lv]
            self.player.plasma_overload_timer = dur
            self.player.plasma_overload_level = lv
            # 过载瞬间把当前弹匣顶满（换弹中则直接完成），让技能有"立刻能打"的手感
            try:
                _w = self.player.get_current_weapon()
                if _w is not None and getattr(_w, "weapon_type", None) is not None \
                        and getattr(_w.weapon_type, "name", "") == "PLASMA_SNIPER":
                    _w.is_reloading = False
                    _w.reload_timer = 0.0
                    _w.current_ammo = _w.max_ammo
            except Exception:
                pass
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 55,
                "超新星倾泻！按住开火连射", color=(150, 240, 255), lifetime=1.8))
            try:
                self.particles.spawn_explosion(self.player.x, self.player.y, (150, 240, 255), 22)
            except Exception:
                pass
            self.assets.play_sound_random(["railgun", "emp_pulse"])
            self.camera.shake(8, 0.25)
            return True
        except Exception:
            return False

    def _skill_railgun_annihilation(self, angle=None):
        """轨道炮专属·湮灭射线：超粗贯穿激光 + 命中爆炸
        v2.5.7：支持传入瞄准角（长按预瞄时按预瞄方向释放，而不是固定朝向前方）"""
        lv = self._legendary_skill_level(SkillType.RAILGUN_ANNIHILATION)
        width = {1: 40, 2: 40, 3: 55, 4: 70, 5: 85}[lv]
        if angle is None:
            angle = math.radians(self.player.facing_angle)
        # v2.9.23 锁血制：取消 300 瞬发 + 爆炸，改为持续帧伤。
        # 帧伤较大，但敌方玩家永不致死（至少留 1 HP）；僵尸/Boss 另按 PVE 系数结算。
        proj = Projectile(
            self.player.x, self.player.y,
            math.cos(angle) * 3, math.sin(angle) * 3,
            1.0, 1200, (140, 200, 245), 15, pierce=99,
            is_laser=True, laser_width=width,
            laser_duration=ANNIHILATION_DURATION,
            laser_angle=angle)
        proj.owner = getattr(self, "player", None)
        proj.annihilation = True
        proj.beam_dps = ANNIHILATION_BEAM_DPS
        proj.beam_total = ANNIHILATION_BEAM_TOTAL
        proj.damage_vs_player = ANNIHILATION_PVP_MULT
        self.projectiles.append(proj)
        self.camera.shake(20, 0.7)
        self.particles.spawn(self.player.x, self.player.y, (160, 210, 255), 30, (2, 8), (-8, 8), (0.3, 1.0))
        self.assets.play_sound_random(["railgun", "shoot_pistol"])
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 55, "湮灭射线！", color=(170, 220, 255), lifetime=1.6))
        return True

    def _toggle_riot_gear(self):
        """切换防爆套装（带动画保护）"""
        self._toggle_riot_gear_skill()

    def _toggle_riot_gear_skill(self):
        """切换防爆套装（v2.14.0：即时装卸，冷却只在卸下时开始）。"""
        riot_skill = self.player.skill_tree.get_skill(SkillType.RIOT_GEAR)
        if not riot_skill or riot_skill.current_level == 0:
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40,
                "未解锁防爆套装!", color=RED, lifetime=1.5))
            return False
        rg = getattr(self.player, 'riot_gear', None)
        if rg is None:
            return False
        # 装备动画不再作为操作门槛：按一下就能穿，再按一下立刻脱。
        self.riot_anim_state = "idle"
        self.riot_anim_timer = 0
        if getattr(rg, 'equipped', False):
            rg.unequip(cd_reduction_mult=self.player.cooldown_mult)
            # 卸下瞬间才开始结算冷却（30s × 冷却缩减）
            self.player.riot_gear_cooldown = float(getattr(rg, 'riot_gear_cd_timer', 0.0) or 0.0)
            try:
                self.player.active_skills.pop(SkillType.RIOT_GEAR, None)
            except Exception:
                pass
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40,
                "防爆套装已卸下 · 冷却开始", color=(255, 170, 90), lifetime=1.4))
            return True
        # 装备：只检查卸下后留下的内部冷却，不再额外写“装备冷却”
        if float(getattr(rg, 'riot_gear_cd_timer', 0.0) or 0.0) > 0 or self.player.riot_gear_cooldown > 0:
            _left = int(max(float(getattr(rg, 'riot_gear_cd_timer', 0.0) or 0.0),
                            float(self.player.riot_gear_cooldown or 0.0)))
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40,
                f"冷却中 {_left}s", color=GRAY, lifetime=1.0))
            return False
        if getattr(self.player, 'vehicle', None) is not None and getattr(self.player.vehicle, 'alive', False):
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40,
                "载具内无法装备防爆套装!", color=(255, 160, 60), lifetime=1.2))
            return False
        ok = bool(rg.equip())
        if ok:
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40,
                "防爆套装已装备", color=(120, 200, 255), lifetime=1.2))
        return ok

    def _perform_bash(self, direction_angle=None, player=None):
        """盾牌肘击（v2.2.0 原地肘击：一次性范围伤害+击退+眩晕，不位移）
        v2.2.7：player 参数化，P2 可复用"""
        if player is None:
            player = self.player
        # v2.7.0 无畏冲锋期间：无法肘击
        if getattr(player, 'fearless_charge_active', False):
            self.floating_texts.append(FloatingText(
                player.x, player.y - 50, "冲锋中无法肘击!", color=(255, 130, 60), lifetime=1.0))
            return False
        if self.session:
            self.session.add_bash()
        self.assets.play_sound("bash")
        rg = player.riot_gear
        success = rg.bash(direction_angle)
        if success:
            # 体力回流共享池
            player.stamina = rg.stamina
            # v2.2.3 肘击：盾牌前方扇形区域（±75°，半径约70）一次性结算
            hit_any = False
            bash_r = 70
            bash_angle = direction_angle if direction_angle is not None else player.facing_angle
            half_arc = 75.0
            for enemy in self.enemies:
                dist = math.hypot(enemy.x - player.x, enemy.y - player.y)
                if dist > bash_r + enemy.size:
                    continue
                # 前方扇形判定
                if dist > 1:
                    ang_to = math.degrees(math.atan2(enemy.y - player.y, enemy.x - player.x))
                    diff = abs((ang_to - bash_angle + 180) % 360 - 180)
                    if diff > half_arc:
                        continue
                is_crit = random.random() < player.crit_chance
                actual_damage = rg.charge_damage * 1.6 * player.damage_mult * player.buff_manager.get_damage_mult() * (player.crit_damage if is_crit else 1)
                enemy.take_damage(actual_damage)
                self._vampire_heal(self._capped_hit(enemy, actual_damage))
                _is_boss = getattr(enemy, "is_boss", False)
                enemy.apply_buff(BuffType.STUN, duration=rg.charge_stun_duration * (0.5 if _is_boss else 1.0))
                enemy.knockdown(1.0 if not _is_boss else 0.5)
                if dist > 0:
                    _kb = rg.charge_knockback * (0.4 if _is_boss else 1.2)
                    enemy.x += (enemy.x - player.x) / dist * _kb
                    enemy.y += (enemy.y - player.y) / dist * _kb
                self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, actual_damage, is_crit=is_crit, damage_type="melee"))
                self.particles.spawn_blood(enemy.x, enemy.y, 12)
                hit_any = True
                if not enemy.alive:
                    self._on_enemy_death(enemy)
            # v2.9.8：肘击对**敌方玩家**生效。
            # 原实现只遍历 self.enemies（僵尸），PvP 下肘击打敌人玩家完全无判定。
            try:
                _others = []
                for _op in (getattr(self, 'player2', None),
                            getattr(self, 'player', None)):
                    if _op is None or _op is player:
                        continue
                    if not getattr(_op, 'alive', True):
                        continue
                    _others.append(_op)
                for _op in _others:
                    _dist = math.hypot(_op.x - player.x, _op.y - player.y)
                    if _dist > bash_r + 20:
                        continue
                    # 阵营判定：team 不同才算敌人（合作模式同队不打）
                    _t1 = getattr(player, 'team_id', 0)
                    _t2 = getattr(_op, 'team_id', 0)
                    if _t1 == _t2:
                        continue
                    if _dist > 1:
                        _ang = math.degrees(math.atan2(_op.y - player.y,
                                                       _op.x - player.x))
                        _df = abs((_ang - bash_angle + 180) % 360 - 180)
                        if _df > half_arc:
                            continue
                    # v2.9.13：PvP 肘击定位从"爆发伤害"改为"控制开团"。
                    # 原 160×1.6=256（再吃伤害乘区），一肘接近秒人；
                    # 现在约 35 点，换来更长眩晕 + 更强击退 + 短缴械。
                    # v2.9.22：防爆套装对玩家伤害单独计算，不再混用通用 ×0.2。
                    # 基础系数 0.22 → 0.45，再乘 PVP_GEAR_MULT（控制定位不变）。
                    _dmg = self._pvp_dmg_to_player(
                        rg.charge_damage * 0.45 * player.damage_mult,
                        None, kind='gear')
                    try:
                        _dmg *= player.buff_manager.get_damage_mult()
                    except Exception:
                        pass
                    try:
                        # v2.9.23：用户要的是「抗性计算系数独立」，不是再堆总倍率
                        _op.take_damage(_dmg, damage_type="melee",
                                        attack_x=player.x, attack_y=player.y,
                                        source="player", attacker=player,
                                        resist_scale=SOURCE_RESIST_SCALE.get("gear", 0.25))
                    except Exception:
                        pass
                    try:
                        _op.apply_buff(BuffType.STUN,
                                       duration=rg.charge_stun_duration * 2.2)
                        # 缴械：短时间内连射击也按不出来（can_act 消费）
                        try:
                            _op.elbow_disarm_timer = 1.4
                        except Exception:
                            pass
                        try:
                            _op.apply_buff(BuffType.SLOW, duration=1.8)
                        except Exception:
                            pass
                    except Exception:
                        pass
                    if _dist > 0:
                        _kb = rg.charge_knockback * 1.6
                        _op.x += (_op.x - player.x) / _dist * _kb
                        _op.y += (_op.y - player.y) / _dist * _kb
                    self.damage_numbers.append(DamageNumber(
                        _op.x, _op.y, _dmg, is_crit=False, damage_type="melee"))
                    self.particles.spawn_blood(_op.x, _op.y, 10)
                    hit_any = True
            except Exception:
                pass
            self.floating_texts.append(FloatingText(
                player.x, player.y - 40, "盾牌肘击!", color=CYAN, lifetime=1.0
            ))
            self.particles.spawn_explosion(player.x, player.y, CYAN, 22)
            self.camera.shake(6 if hit_any else 3, 0.25)
            # 前方扇形冲击波
            if hasattr(self, 'sweep_rings'):
                self.sweep_rings.append({
                    "x": player.x + math.cos(math.radians(bash_angle)) * 30,
                    "y": player.y + math.sin(math.radians(bash_angle)) * 30,
                    "r": 20, "max_r": bash_r + 30, "color": (80, 220, 255),
                    "width": 6, "life": 0.35, "max_life": 0.35,
                })

    def _update_charge(self, dt, player=None):
        """更新盾牌冲撞 / v2.7.0 无畏冲锋：移动玩家，检测沿途敌人与敌对玩家碰撞"""
        pl = player if player is not None else self.player
        rg = getattr(pl, 'riot_gear', None)
        if rg is None or not getattr(rg, 'charge_active', False):
            # v2.15.3：冲锋已不在进行 → 持续施法状态收尾（结束时才开始算CD）
            if pl is not None and self._channel_of(pl) == SkillType.FEARLESS_CHARGE:
                self._end_channel(pl, SkillType.FEARLESS_CHARGE)
            return
        fearless = bool(getattr(rg, 'fearless_active', False))
        lv = max(1, int(getattr(rg, 'fearless_level', 0) or 1))
        rg.charge_timer -= dt
        # 无畏冲锋：方向实时跟随玩家朝向（朝向已在 Player.update 中被限速转向）
        if fearless:
            rg.charge_direction = pl.facing_angle
        angle_rad = math.radians(rg.charge_direction)
        move_x = math.cos(angle_rad) * rg.charge_speed * dt
        move_y = math.sin(angle_rad) * rg.charge_speed * dt
        # 尝试移动（受世界边界限制）
        new_x = pl.x + move_x
        new_y = pl.y + move_y
        try:
            clamped_x, clamped_y = self.world.clamp_position(new_x, new_y, pl.size)
        except Exception:
            clamped_x, clamped_y = new_x, new_y
        # 如果被墙挡住，提前结束冲撞
        if abs(clamped_x - new_x) > 1 or abs(clamped_y - new_y) > 1:
            rg.charge_timer = min(rg.charge_timer, 0.0)
        pl.x, pl.y = clamped_x, clamped_y
        # 检测沿途敌人碰撞
        hit_any = False
        for enemy in list(self.enemies):
            if not getattr(enemy, 'alive', True):
                continue
            if id(enemy) in rg.charge_hit_ids:
                continue
            dist = math.hypot(enemy.x - pl.x, enemy.y - pl.y)
            hit_radius = pl.size + getattr(enemy, 'size', 12) + (16 if fearless else 10)
            if dist >= hit_radius:
                continue
            rg.charge_hit_ids.add(id(enemy))
            _is_boss = getattr(enemy, "is_boss", False)
            if fearless and not _is_boss:
                # 无畏冲锋：沿途普通僵尸直接秒杀（Boss 受常规伤害）
                _kill = max(99999, int(getattr(enemy, 'max_hp', 100) * 100))
                enemy.take_damage(_kill, damage_type="melee")
                enemy._last_hit_player = pl
                self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, int(getattr(enemy, 'max_hp', 100)),
                                                        color=(255, 130, 60), damage_type="melee"))
                self.particles.spawn_blood(enemy.x, enemy.y, 16)
                self.particles.spawn_explosion(enemy.x, enemy.y, (255, 130, 60), 14)
                if dist > 0:
                    _kb = rg.charge_knockback * 1.4
                    enemy.x += (enemy.x - pl.x) / dist * _kb
                    enemy.y += (enemy.y - pl.y) / dist * _kb
                hit_any = True
                if not enemy.alive:
                    self._on_enemy_death(enemy)
                continue
            is_crit = random.random() < pl.crit_chance
            _mult = (1.0 + 0.2 * (lv - 1)) if fearless else 1.0
            actual_damage = rg.charge_damage * _mult * pl.damage_mult * pl.buff_manager.get_damage_mult() * (pl.crit_damage if is_crit else 1)
            enemy.take_damage(actual_damage)
            enemy._last_hit_player = pl
            self._vampire_heal(self._capped_hit(enemy, actual_damage))
            # 强控制：眩晕（对 boss 控制效果减半）
            enemy.apply_buff(BuffType.STUN, duration=rg.charge_stun_duration * (0.5 if _is_boss else 1.0))
            enemy.knockdown(1.0 if not _is_boss else 0.5)
            # 击退（对 boss 大幅减弱）
            if dist > 0:
                _kb = rg.charge_knockback * (0.3 if _is_boss else 1.0)
                enemy.x += math.cos(angle_rad) * _kb
                enemy.y += math.sin(angle_rad) * _kb
            self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, actual_damage, is_crit=is_crit, damage_type="melee"))
            self.particles.spawn_blood(enemy.x, enemy.y, 12)
            self.particles.spawn_explosion(enemy.x, enemy.y, CYAN, 15)
            hit_any = True
            if not enemy.alive:
                self._on_enemy_death(enemy)
            # v2.9.22：无畏冲锋撞到 Boss 立即退出冲锋状态（Boss 不再被一路推着走）
            if fearless and _is_boss:
                rg.charge_timer = min(rg.charge_timer, 0.0)
        # v2.7.0 无畏冲锋：撞到敌对阵营玩家 → 强眩晕 + 直接扣除 50% 最大生命
        if fearless and getattr(self.config, 'pvp_enabled', False):
            for _pp in self._all_players():
                if _pp is pl or not getattr(_pp, 'alive', True) or getattr(_pp, 'downed', False):
                    continue
                if getattr(_pp, 'team_id', 1) == getattr(pl, 'team_id', 0):
                    continue
                _key = ("pl", id(_pp))
                if _key in rg.charge_hit_ids:
                    continue
                _d = math.hypot(_pp.x - pl.x, _pp.y - pl.y)
                if _d > pl.size + getattr(_pp, 'size', 16) + 18:
                    continue
                rg.charge_hit_ids.add(_key)
                _drain = max(1.0, getattr(_pp, 'max_hp', 100.0) * FEARLESS_PLAYER_HP_DRAIN)
                try:
                    _pp.buff_manager.add_buff(BuffType.STUN, duration=FEARLESS_PLAYER_STUN)
                except Exception:
                    pass
                _pp.hp = max(0, getattr(_pp, 'hp', 0) - _drain)
                self.damage_numbers.append(DamageNumber(_pp.x, _pp.y, int(_drain), color=RED, damage_type="melee"))
                self.particles.spawn_blood(_pp.x, _pp.y, 14)
                self.camera.shake(10, 0.3)
                self.floating_texts.append(FloatingText(
                    _pp.x, _pp.y - 45, "撞飞!", color=(255, 130, 60), lifetime=1.2))
                if getattr(_pp, 'hp', 1) <= 0:
                    # 交由既有救援/倒地系统接管（同屏双人会自动判定倒地）
                    _pp.alive = False
                hit_any = True
                # v2.9.22：无畏冲锋撞到敌方玩家后退出冲锋状态
                rg.charge_timer = min(rg.charge_timer, 0.0)
        if hit_any:
            self.camera.shake(8, 0.3)
        # 冲撞拖尾粒子
        _trail = (255, 130, 60) if fearless else CYAN
        self.particles.spawn(pl.x, pl.y, _trail, 2, (4, 10), (-3, 3), (0.15, 0.35))
        # 冲撞结束
        if rg.charge_timer <= 0:
            rg.charge_active = False
            rg.charge_hit_ids = set()
            _was_fearless = fearless
            rg.fearless_active = False
            pl.fearless_charge_active = False
            pl.fearless_charge_level = 0
            # v2.15.3：冲锋结束 → 此时才开始结算冷却
            try:
                self._end_channel(pl, SkillType.FEARLESS_CHARGE)
            except Exception:
                pass
            # 结束冲击波
            self.particles.spawn_explosion(pl.x, pl.y, _trail, 20)
            self.camera.shake(6, 0.25)
            if _was_fearless:
                # 3级起：结束时爆裂冲击波，击退周围敌人
                if lv >= 3:
                    try:
                        self.slash_arcs.append(SlashArc(
                            pl.x, pl.y, 0.0, 150 + 20 * lv, (255, 150, 60),
                            lifetime=0.45, kind="scythe", start_radius=40, end_angle_offset=6.2))
                    except Exception:
                        pass
                    for _e in list(self.enemies):
                        if not getattr(_e, 'alive', True):
                            continue
                        _d = math.hypot(_e.x - pl.x, _e.y - pl.y)
                        if _d < 150 + 20 * lv and _d > 0:
                            _kb = 130 * (0.3 if getattr(_e, 'is_boss', False) else 1.0)
                            _e.x += (_e.x - pl.x) / _d * _kb
                            _e.y += (_e.y - pl.y) / _d * _kb
                            _e.apply_buff(BuffType.STUN, duration=0.6)
                # 5级：冲锋结束后 1 秒无敌
                if lv >= 5:
                    pl.invincible_timer = max(getattr(pl, 'invincible_timer', 0.0), 1.0)
                    self.floating_texts.append(FloatingText(
                        pl.x, pl.y - 60, "绝境突进!", color=GOLD, lifetime=1.4))

    def _perform_grapple_aimed(self, angle, max_dist=800):
        """带瞄准方向和距离的钩爪（独立技能，无需防爆套装）"""
        target_x = self.player.x + math.cos(angle) * max_dist
        target_y = self.player.y + math.sin(angle) * max_dist
        return self._perform_grapple_at(target_x, target_y)

    def _perform_grapple(self):
        """键盘模式钩爪 - 短按直接沿当前方向发射"""
        max_grapple_range = 800
        angle_rad = math.radians(self.player.facing_angle)
        target_x = self.player.x + math.cos(angle_rad) * max_grapple_range
        target_y = self.player.y + math.sin(angle_rad) * max_grapple_range
        return self._perform_grapple_at(target_x, target_y)

    def _perform_grapple_at(self, target_x, target_y, player=None, force_self_pull=False):
        """在指定位置执行钩爪核心逻辑 - 新逻辑（独立技能）

        v2.7.2 重构：**唯一**的钩爪核心实现，P1..Pn 共用。
          player=None → 作用于 self.player（旧调用全部兼容）
          player=p2    → 作用于 P2，行为与 P1 逐条一致
        force_self_pull=True → 强制自我拉拽到锚点（不做路径勾取）
        """
        _p = player if player is not None else self.player
        # v2.5.0 锚点钳制到地图界内（修复钩爪锚点出界）
        # v2.7.2 修复方向歪斜：旧写法对 x/y 各自独立 clamp，当玩家位于边界外侧时
        #   （例如被击退到地图边缘）会把某个轴硬抬到 lo，导致锚点方向相对玩家偏转，
        #   表现为"朝敌人发射却勾到旁边的空气"。
        #   改为：仅在锚点越界时**沿原方向按比例缩短**到边界交点，方向恒定不变。
        try:
            _b = getattr(getattr(self, 'world', None), 'bounds', None)
            if _b:
                _lo, _hi = float(_b[0]), float(_b[1])
                _dx0 = target_x - _p.x
                _dy0 = target_y - _p.y
                _scale = 1.0
                if _dx0 > 0 and target_x > _hi:
                    _scale = min(_scale, (_hi - _p.x) / _dx0)
                elif _dx0 < 0 and target_x < _lo:
                    _scale = min(_scale, (_lo - _p.x) / _dx0)
                if _dy0 > 0 and target_y > _hi:
                    _scale = min(_scale, (_hi - _p.y) / _dy0)
                elif _dy0 < 0 and target_y < _lo:
                    _scale = min(_scale, (_lo - _p.y) / _dy0)
                _scale = max(0.0, min(1.0, _scale))
                target_x = _p.x + _dx0 * _scale
                target_y = _p.y + _dy0 * _scale
        except Exception:
            pass
        # v2.2.7 载具中禁用钩爪
        _v = getattr(_p, 'vehicle', None)
        if _v is not None and getattr(_v, 'alive', False):
            self.floating_texts.append(FloatingText(
                _p.x, _p.y - 40, "载具中无法使用钩爪", color=GRAY, lifetime=1.2))
            return False
        # 寻找钩爪路径上的目标
        dx = target_x - _p.x
        dy = target_y - _p.y
        dist = math.hypot(dx, dy)
        if dist > _p.riot_gear.grapple_max_range:
            ratio = _p.riot_gear.grapple_max_range / dist
            dx *= ratio
            dy *= ratio
            target_x = _p.x + dx
            target_y = _p.y + dy
            dist = _p.riot_gear.grapple_max_range

        dir_x = dx / dist if dist > 0 else 1
        dir_y = dy / dist if dist > 0 else 0

        # v2.7.1：目标解算统一走通用实现（倒地队友 > 异阵营玩家 > 同阵营玩家 > 僵尸）
        # P1/P2、键控/触控、单人/多人共用同一份逻辑，避免两套实现行为分叉。
        target = None
        target_dist = dist
        search_radius = 30  # 搜索半径
        try:
            _t = self.resolve_grapple_target(_p, dir_x, dir_y, dist, search_radius)
            if _t is not None:
                target = _t
                _ex = _t.x - _p.x
                _ey = _t.y - _p.y
                target_dist = _ex * dir_x + _ey * dir_y
        except Exception:
            target = None
        # 搜索经验球
        for orb in self.exp_orbs:
            if not orb.alive:
                continue
            ex = orb.x - _p.x
            ey = orb.y - _p.y
            proj = ex * dir_x + ey * dir_y
            if proj < 0 or proj > dist:
                continue
            perp_x = ex - proj * dir_x
            perp_y = ey - proj * dir_y
            perp_dist = math.hypot(perp_x, perp_y)
            if perp_dist < search_radius + orb.size and proj < target_dist:
                # 经验球直接拉取
                target_dist = proj
                # 经验球没有 grappled 属性，直接设置为目标位置
                pass

        # 搜索道具
        for item in self.world.items:
            if not item.alive:
                continue
            ex = item.x - _p.x
            ey = item.y - _p.y
            proj = ex * dir_x + ey * dir_y
            if proj < 0 or proj > dist:
                continue
            perp_x = ex - proj * dir_x
            perp_y = ey - proj * dir_y
            perp_dist = math.hypot(perp_x, perp_y)
            if perp_dist < search_radius + item.size and proj < target_dist:
                target_dist = proj

        # v2.2.5/12 钩爪发射决策：
        # 1) 瞄准圈锁定的僵尸/道具 → 无视沿途可勾取物，直飞锁定目标（沿途可造成伤害）
        # 2) 长按瞄准但未锁定（force_self_pull）→ 直接自我拉拽到锚点，不检查路径上是否有僵尸
        # 3) 短按直发：路径上检测到敌人 → 勾取拉回
        # 4) 其余 → 自我拉拽（把自己拉向目标点；死神钩爪沿途旋转镰刀伤害）
        scythe = self._is_wielding_scythe(_p)
        rg = _p.riot_gear
        locked = getattr(rg, "grapple_locked_target", None)
        if (locked is not None
                and (getattr(locked, "alive", False) or getattr(locked, "downed", False))
                and not getattr(locked, "is_boss", False)):
            success = rg.use_grapple(locked.x, locked.y, _p.x, _p.y, locked, scythe=scythe)
            _locked_name = "锁定直飞"
        elif force_self_pull or getattr(rg, 'grapple_direct_pull', False):
            # v2.4.0 修复：force_self_pull 残留未定义引用 → 改用钩爪直拉标志
            success = rg.use_grapple(target_x, target_y, _p.x, _p.y, None, scythe=scythe,
                                     direct_pull=True)
            _locked_name = "拉拽自身"
        elif target:
            success = rg.use_grapple(target.x, target.y, _p.x, _p.y, target, scythe=scythe)
            _locked_name = "勾取拉回"
        else:
            success = rg.use_grapple(target_x, target_y, _p.x, _p.y, None, scythe=scythe)
            _locked_name = "自我拉拽"

        # 发射后关闭瞄准锁定态
        rg.grapple_aiming = False
        rg.grapple_locked_target = None

        if success:
            # 记录钩爪使用
            if self.session:
                self.session.add_grapple()
            # 播放音效
            self.assets.play_sound("grapple")
            _txt = "死神钩爪·" + _locked_name if scythe else "钩爪·" + _locked_name
            self.floating_texts.append(FloatingText(
                _p.x, _p.y - 40, _txt,
                color=(200, 120, 255) if scythe else GREEN, lifetime=1.2
            ))
        return success

    def _select_skill_card(self, index, player=None, tag=None):
        """选择技能卡（v2.9.11：可显式指定玩家，双人不再靠全局单值推断）"""
        if player is None:
            tag = (tag or getattr(self, '_upgrade_pause_player', None)
                   or getattr(self, 'pending_upgrade_for', None) or 'P1')
            player = self.player_for_tag(tag)
        if tag is None:
            tag = self.tag_for_player(player)
        _cards = getattr(player, 'skill_cards', None) or [] if player else []
        if 0 <= index < len(_cards):
            self._apply_skill_card(_cards[index], player=player, tag=tag)

    def _apply_skill_card(self, skill, player=None, tag=None, display_tag=None):
        """应用选中的技能卡 —— v2.9.11：显式指定玩家，P1/P2 完全独立

        v2.10.7：tag 支持联机用的 "N<pid>"，display_tag 用于飘字/标题里显示
        玩家名（联机时标签是 N1 这种内部编号，不能直接给玩家看）。
        旧版靠 `_upgrade_pause_player` 这个单值推断作用对象，两人同时升级时
        会把卡加到错的玩家身上、或者直接 return；收尾还无条件把全局
        `_upgrade_pause_player` 清空，导致另一方的选卡会话永久悬空。
        """
        if player is None:
            tag = (tag or getattr(self, '_upgrade_pause_player', None)
                   or getattr(self, 'pending_upgrade_for', None) or 'P1')
            player = self.player_for_tag(tag)
        if tag is None:
            tag = self.tag_for_player(player)
        if player is None:
            return
        # 防重复应用（超时自动选卡与玩家点击可能同帧发生）
        if not (getattr(player, 'pending_level_up', False)
                or getattr(player, 'skill_cards', None)):
            return
        _disp = str(display_tag or tag or "P1")
        if player.skill_tree.upgrade_skill(skill.skill_type):
            self.floating_texts.append(FloatingText(
                player.x, player.y - 40,
                f"{_disp} 升级: {skill.name}!", color=GOLD, lifetime=2.0))
            if self.session:
                self.session.add_skill_upgrade()
                if skill.skill_type == SkillType.FLAME_ENCHANT:
                    self.session.set_has_enchant("flame", True)
                elif skill.skill_type == SkillType.FROST_ENCHANT:
                    self.session.set_has_enchant("frost", True)
                elif skill.skill_type == SkillType.POISON_ENCHANT:
                    self.session.set_has_enchant("poison", True)
            if skill.skill_type == SkillType.ADRENALINE:
                _ad = player.skill_tree.get_skill(SkillType.ADRENALINE)
                if _ad:
                    player.riot_gear.adrenaline_level = _ad.current_level
            self.assets.play_sound("skill_select")
        try:
            self._check_combos()
        except Exception:
            pass
        # 多级连升：只递减**这个玩家**自己的待结算级数
        _left = getattr(player, 'pending_levels', 0) - 1
        player.pending_levels = max(0, _left)
        try:
            _mp_now = (self.is_multiplayer_active()
                       and getattr(self, 'multiplayer_mode', None) == "same_screen")
        except Exception:
            _mp_now = False
        # v2.10.7 联机：走 "N<pid>" 标签 → 既不切 SKILL_SELECT、也不用分屏 region，
        # 卡面由 draw_net_upgrade_overlay 全屏覆盖显示。
        _mp_net = str(tag or "").startswith("N") and getattr(self, "net_role", None) is not None
        if _left > 0:
            player.skill_cards = player.skill_tree.get_random_skill_cards(
                getattr(player, 'skill_slot_count', 3))
            player.pending_level_up = True
            player.upgrade_grace_timer = self.UPGRADE_GRACE_TIME
            player.upgrade_auto_timer = self.UPGRADE_AUTO_PICK_TIME
            if _mp_net:
                # 联机：连升下一级由 _net_upgrade_tick 重新发 offer，这里只保留状态
                player.upgrade_paused = True
                player.upgrade_grace_timer = self.UPGRADE_GRACE_TIME
                _region = None
                _sel = None
            elif _mp_now:
                player.upgrade_paused = True
                self._upgrade_pause_player = tag      # 兼容
                self.pending_upgrade_for = tag
                _region = self.upgrade_region_for(tag)
                _sel = self.selector_for(tag)
            else:
                _region = None
                _sel = self.skill_card_selector
            # 连升下一级：必须重新 show 对应 selector（旧版只 show P1 的）
            if _sel is not None:
                _sel.show(player.skill_cards, region=_region,
                          title=f"{_disp} 升级！选择你的强化",
                          subtitle=f"{_disp} 等级 {player.level} → 选择技能卡")
            if not _mp_now and not _mp_net:
                self.state = GameState.SKILL_SELECT
        else:
            self._finish_upgrade_session(player, tag)
            if not _mp_now and not _mp_net:
                self.state = GameState.PLAYING
        # 每次选卡完毕：该玩家周围僵尸眩晕 + 击退（选卡保底防围死）
        try:
            _sr = 260.0
            for _e in list(self.enemies):
                if not getattr(_e, 'alive', False):
                    continue
                _dx = _e.x - player.x
                _dy = _e.y - player.y
                _dd = math.hypot(_dx, _dy)
                if _dd < _sr:
                    _e.apply_buff(BuffType.STUN, duration=1.2)
                    if _dd > 1:
                        _k = 230.0 / _dd
                        _e.x += _dx * _k
                        _e.y += _dy * _k
                    self.particles.spawn(
                        _e.x, _e.y, (255, 220, 120), 6, size_range=(2, 5),
                        velocity_range=(-60, 60), lifetime_range=(0.2, 0.4))
        except Exception:
            pass

def missile_impact_radius(skill_level):
    """v3.0.0 制导导弹真实爆炸半径（也是预瞄圈/集群覆盖半径）。

    v3.0.0 平衡：旧版 Lv1 就有 620、Lv4 达 1650（接近全屏），配合末段追踪
    几乎必中、无法靠机动躲避。普通导弹改为“精确打击 + 小范围溅射”，
    Lv1≈190 仍能覆盖一小群密集僵尸；Lv5 为核弹头，保留 7000 的地图级毁伤。
    追踪玩家/Boss 时另用更窄的 chase_r（见 _missile_effective_radius），
    让横向急转/冲刺可以真正甩开爆炸范围。
    """
    lv = max(1, int(skill_level or 1))
    _R = {1: 190.0, 2: 230.0, 3: 280.0, 4: 340.0, 5: 7000.0}
    return float(_R.get(lv, 340.0 + (lv - 4) * 120.0))



    # v2.9.11：这里原先还有一份**同名** `_apply_skill_card(self, skill)`
    # 历史重复定义，且是文件最后一个方法。Python 类里后定义的覆盖先定义的，
    # 所以此前所有版本真正执行的一直是那份旧实现：靠 _upgrade_pause_player
    # 单值推断玩家、收尾无条件清空全局状态 —— 这是双人连升多级死锁的最后一环。
    # 已整体删除，统一由上面带 player/tag 参数的版本负责。

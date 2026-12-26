# -*- coding: utf-8 -*-
"""CombatMixin - 由 game.py 自动拆分，逻辑等价"""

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

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc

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
                        self.mp_p1_layout = {k: list(v) for k, v in _p1.items() if isinstance(v, (list, tuple)) and len(v) >= 2}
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

class CombatMixin:
    def _spawn_grenade(self, x, y, angle_deg, player):
        """生成手雷（P2 用）"""
        ang = math.radians(angle_deg)
        proj = Projectile(x, y, math.cos(ang) * 12, math.sin(ang) * 12,
                          250 * player.damage_multiplier, 400, ORANGE, 6,
                          explosive=True, explosion_radius=180, gravity=0.1)
        self.projectiles.append(proj)

    def _collect_drop(self, drop, player):
        """拾取掉落物（v2.2.7：完整委托 _apply_item_effect，覆盖全部 17 种道具——
        宝箱/武器箱/疫苗/回血/护符/符文/投掷物等，P1/P2 完全一致）"""
        try:
            # 委托完整道具效果（参数化玩家；session/音效/粒子等全局共享）
            self._apply_item_effect(drop.item_type, player)
            if drop.alive:
                drop.alive = False
            if drop in list(getattr(getattr(self, 'world', None), 'items', [])):
                self.world.items.remove(drop)
        except Exception:
            pass

    def _throw_grenade_at(self, target_x, target_y):
        """在指定位置投掷手雷 - 超增强爆炸效果"""
        # 多层冲击波
        self.particles.spawn_explosion(target_x, target_y, ORANGE, 120)
        self.particles.spawn_explosion(target_x, target_y, RED, 80)
        self.particles.spawn_explosion(target_x, target_y, FIRE_YELLOW, 60)
        self.camera.shake(35, 1.0)

        # 多层冲击波环
        for i in range(8):
            radius = 20 + i * 25
            alpha = int(220 - i * 25)
            shock_surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(shock_surf, (255, 255, 255, alpha), (radius, radius), radius, max(2, int(4 - i * 0.4)))
            _camx, _camy, _vsc = self.view_params_for(self.player)
            self.screen.blit(shock_surf, (int((target_x - _camx) * _vsc) - radius,
                                         int((target_y - _camy) * _vsc) - radius))

        # 烟雾 - 大量
        for _ in range(35):
            angle = random.uniform(0, math.pi * 2)
            dist = random.uniform(10, 120)
            sx = target_x + math.cos(angle) * dist
            sy = target_y + math.sin(angle) * dist
            self.particles.spawn(sx, sy, SMOKE_GRAY, 1, (20, 40), (-2, 2), (1.5, 3.5))

        # 火焰 - 大量
        for _ in range(25):
            angle = random.uniform(0, math.pi * 2)
            dist = random.uniform(5, 80)
            fx = target_x + math.cos(angle) * dist
            fy = target_y + math.sin(angle) * dist
            self.particles.spawn(fx, fy, FIRE_ORANGE, 1, (10, 25), (-3, 3), (0.5, 2.0))
            self.particles.spawn(fx, fy, FIRE_YELLOW, 1, (5, 15), (-2, 2), (0.3, 1.5))

        # 火花
        for _ in range(30):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(5, 20)
            sx = target_x + math.cos(angle) * random.uniform(0, 30)
            sy = target_y + math.sin(angle) * random.uniform(0, 30)
            self.particles.spawn(sx, sy, (255, 255, 200), 1, (3, 8), (-speed, speed), (0.2, 1.0))

        self.particles.spawn(target_x, target_y, RED, 35, (8, 25), (-15, 15), (0.3, 1.2))
        self.particles.spawn(target_x, target_y, YELLOW, 25, (5, 18), (-12, 12), (0.2, 1.0))
        self.particles.spawn(target_x, target_y, WHITE, 15, (3, 10), (-8, 8), (0.1, 0.5))

        for enemy in self.enemies:
            dist = math.hypot(enemy.x - target_x, enemy.y - target_y)
            if dist < 200:
                damage = 300 * (1 - dist / 200)
                if dist > 0:
                    push_x = (enemy.x - target_x) / dist * 120
                    push_y = (enemy.y - target_y) / dist * 120
                    enemy.x += push_x
                    enemy.y += push_y
                    enemy.knockdown(0.5)
                enemy.take_damage(damage)
                self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, damage))
                if not enemy.alive:
                    self._on_enemy_death(enemy)

    def _call_airstrike_at(self, target_x, target_y):
        """在指定位置呼叫空袭"""
        self.floating_texts.append(FloatingText(
            target_x, target_y - 50, "导弹来袭!", color=CRIMSON, lifetime=2.0
        ))
        if not hasattr(self, 'airstrikes'):
            self.airstrikes = []
        self.airstrikes.append({"x": target_x, "y": target_y, "timer": 2.0, "warned": False})

    def _cycle_throwable(self):
        """切换到下一种有库存的投掷物"""
        if not hasattr(self.player, 'throwables'):
            self.player.throwables = {}
        # 从当前选中的下一个开始找有库存的
        start_idx = self.throwable_types.index(self.selected_throwable) if self.selected_throwable in self.throwable_types else 0
        for i in range(1, len(self.throwable_types) + 1):
            idx = (start_idx + i) % len(self.throwable_types)
            gtype = self.throwable_types[idx]
            if self.player.throwables.get(gtype, 0) > 0:
                self.selected_throwable = gtype
                name = self.throwable_names.get(gtype, gtype)
                count = self.player.throwables[gtype]
                self.floating_texts.append(FloatingText(self.player.x, self.player.y - 40,
                    f"切换: {name} x{count}", color=self.throwable_colors.get(gtype, WHITE), lifetime=1.2))
                return
        # 没有任何有库存的投掷物
        self.floating_texts.append(FloatingText(self.player.x, self.player.y - 40,
            "没有投掷物！", color=RED, lifetime=1.0))

    def _get_selected_throwable(self):
        """获取当前选中且有库存的投掷物类型，没有则返回None"""
        if not hasattr(self.player, 'throwables'):
            self.player.throwables = {}
        gtype = self.selected_throwable
        if self.player.throwables.get(gtype, 0) > 0:
            return gtype
        # 当前选中的没库存了，自动找第一个有库存的
        for t in self.throwable_types:
            if self.player.throwables.get(t, 0) > 0:
                self.selected_throwable = t
                return t
        return None

    def _throw_grenade(self):
        """投掷物：朝鼠标/瞄准方向投掷"""
        # v2.5.7：P1/P2 统一投掷物规则（开局保底库存一致）
        try:
            self._ensure_throwable_stock(self.player)
        except Exception:
            pass
        grenade_type = self._get_selected_throwable()
        if not grenade_type:
            self.floating_texts.append(FloatingText(self.player.x, self.player.y - 40,
                "没有投掷物！(按E切换)", color=RED, lifetime=1.0))
            return

        self.player.throwables[grenade_type] -= 1

        # 计算投掷目标：一律从「玩家实体世界坐标」出发
        # v2.9.39：旧版键鼠用鼠标世界点、触控用朝向 300，但速度写死 400、timer 0.42
        # → 无论瞄哪里都只飞 168 单位，与预瞄落点完全不符。
        if self.config.control_mode == ControlMode.KEYBOARD:
            mouse_pos = pygame.mouse.get_pos()
            target_x, target_y = self.screen_to_world(mouse_pos[0], mouse_pos[1], self.player)
            # 鼠标再远也不超过投掷物最大距离
            target_x, target_y = clamp_to_range(
                self.player.x, self.player.y, target_x, target_y,
                getattr(self, 'throwable_max_dist', 450))
        else:
            angle_rad = math.radians(self.player.facing_angle)
            _d = min(300.0, float(getattr(self, 'throwable_max_dist', 450) or 450))
            target_x = self.player.x + math.cos(angle_rad) * _d
            target_y = self.player.y + math.sin(angle_rad) * _d

        vx, vy, timer = flight_velocity(self.player.x, self.player.y, target_x, target_y)

        if not hasattr(self, 'grenades_in_flight'):
            self.grenades_in_flight = []

        self.grenades_in_flight.append({
            "type": grenade_type,
            # v2.9.35：记录投掷者，爆炸时按 owner 结算 PvP（P2 的手雷不再打自己）
            "owner": self.player,
            "x": self.player.x, "y": self.player.y,
            "vx": vx, "vy": vy,
            "timer": timer,
            "target_x": target_x, "target_y": target_y,
        })
        self.assets.play_sound("grenade_throw")
        return True

    def _throw_grenade_aimed(self, angle, distance_ratio):
        """瞄准投掷：根据角度和距离比例投掷到指定位置"""
        # v2.5.7：P1/P2 统一投掷物规则（开局保底库存一致）
        try:
            self._ensure_throwable_stock(self.player)
        except Exception:
            pass
        grenade_type = self._get_selected_throwable()
        if not grenade_type:
            self.floating_texts.append(FloatingText(self.player.x, self.player.y - 40,
                "没有投掷物！(按E切换)", color=RED, lifetime=1.0))
            return

        self.player.throwables[grenade_type] -= 1

        # 根据瞄准角度和距离比例计算目标位置（世界坐标，与预瞄圈同一套公式）
        dist = self.throwable_max_dist * max(0.1, min(1.0, distance_ratio))
        target_x = self.player.x + math.cos(angle) * dist
        target_y = self.player.y + math.sin(angle) * dist

        # v2.9.39：速度与飞行时间必须同源。旧版 speed=dist/0.42 但 timer 写成 1.2，
        # 实飞距离 = dist * 1.2/0.42 = 2.86 倍 —— 松手后手雷远远飞过预瞄圈。
        vx, vy, timer = flight_velocity(self.player.x, self.player.y, target_x, target_y)

        if not hasattr(self, 'grenades_in_flight'):
            self.grenades_in_flight = []

        self.grenades_in_flight.append({
            "type": grenade_type,
            "owner": self.player,
            "x": self.player.x, "y": self.player.y,
            "vx": vx, "vy": vy,
            "timer": timer,
            "target_x": target_x, "target_y": target_y,
        })
        self.assets.play_sound("grenade_throw")

    def _start_melee_attack(self, weapon, angle):
        """开始近战攻击"""
        self.melee_attack_active = True
        base_rate = getattr(weapon, "fire_rate", 0.3)
        
        # 应用近战攻速技能
        melee_speed_skill = self.player.skill_tree.get_skill(SkillType.MELEE_SPEED)
        speed_mult = 1.0
        if melee_speed_skill and melee_speed_skill.current_level > 0:
            speed_mult = 1.0 + melee_speed_skill.current_level * 0.2
        effective_rate = base_rate / speed_mult
        
        self.melee_attack_timer = effective_rate * 0.8
        self.melee_attack_duration = effective_rate * 0.8
        self.melee_attack_angle = angle
        
        # 应用近战范围技能
        base_range = getattr(weapon, "range", 60)
        melee_range_skill = self.player.skill_tree.get_skill(SkillType.MELEE_RANGE)
        if melee_range_skill and melee_range_skill.current_level > 0:
            base_range *= (1.0 + melee_range_skill.current_level * 0.15)
        # 泰坦符文：近战攻击范围+20%
        if hasattr(self, 'rune_manager'):
            base_range *= (1.0 + self.rune_manager.get_bonus("melee_range_mult"))
        self.melee_attack_range = base_range
        
        self.melee_attack_damage = weapon.melee_attack_damage
        self.melee_attack_weapon = weapon
        self.melee_hit_enemies = set()
        # v2.5.2 修复PvP连续攻击只受一次伤害：连击/快速挥砍时 timer 被重置，
        # 旧挥砍的 melee_hit_players 永不走到 clear → 后续挥砍跳过玩家。每次挥砍重置。
        self.melee_hit_players = set()
        
        # 连击系统：增加连击计数
        if not hasattr(self, 'melee_combo_count'):
            self.melee_combo_count = 0
            self.melee_combo_timer = 0
        self.melee_combo_count += 1
        self.melee_combo_timer = 2.0  # 连击2秒内有效
        
        if weapon.weapon_type == WeaponType.CHAINSAW:
            self.melee_attack_duration = 0.15
            self.melee_attack_timer = 0.15

        # v2.9.12：每次挥砍生成「多段连斩 + 剑气」视觉特效。
        # 伤害仍由 _update_melee_attack 的扇形判定统一结算，剑气纯视觉，
        # 保证画面与判定范围一致、不改变平衡。
        try:
            if getattr(self, 'melee_fx', None) is None:
                from combat_pkg import MeleeFxSystem
                self.melee_fx = MeleeFxSystem(self)
            self.melee_fx.spawn_slash(
                self.player.x, self.player.y, angle, self.melee_attack_range,
                weapon, combo=getattr(self, 'melee_combo_count', 1),
                owner=self.player)
        except Exception:
            pass

    def _p2_melee_strike(self, player, weapon, angle):
        """v2.9.36：P2 近战即时挥砍。

        旧版 P2 只调用 weapon.fire()，近战武器只置 melee_attack_triggered 并
        返回空投射物列表，而 P2 分支从不消费该标记 → 拿刀/球棒/镰刀完全没伤害。
        P1 的挥砍状态是全局单例（self.player），P2 直接复用会抢 P1 的攻击，
        所以这里为 P2 做独立的一次性扇形结算 + 剑气视觉。
        """
        try:
            if player is None or weapon is None:
                return
            _range = float(getattr(weapon, "range", 60) or 60)
            try:
                _st = getattr(player, "skill_tree", None)
                _rs = _st.get_skill(SkillType.MELEE_RANGE) if _st else None
                if _rs and _rs.current_level > 0:
                    _range *= (1.0 + _rs.current_level * 0.15)
            except Exception:
                pass
            _base = float(getattr(weapon, "melee_attack_damage", None)
                          or getattr(weapon, "damage", 30) or 30)
            try:
                _base *= (player.damage_mult * player.damage_boost_mult
                          * player.buff_manager.get_damage_mult()
                          * player.damage_multiplier)
            except Exception:
                pass
            _base *= (1.0 + float(getattr(player, "char_melee_dmg", 0.0) or 0.0))
            try:
                _st = getattr(player, "skill_tree", None)
                _md = _st.get_skill(SkillType.MELEE_DAMAGE) if _st else None
                if _md and _md.current_level > 0:
                    _base *= (1.0 + _md.current_level * 0.25)
                _bs = _st.get_skill(SkillType.BERSERKER) if _st else None
                if _bs and _bs.current_level > 0:
                    _hp_r = player.hp / max(1, player.max_hp)
                    if _hp_r < 0.5:
                        _bonus = _bs.current_level * 0.3
                        if _bs.current_level >= 3 and _hp_r < 0.2:
                            _bonus += 0.5
                        _base *= (1.0 + _bonus)
                _cs = _st.get_skill(SkillType.COMBO_MASTER) if _st else None
                if _cs and _cs.current_level > 0:
                    _layers = min(getattr(self, "melee_combo_count", 0),
                                  [0, 5, 8, 10][_cs.current_level])
                    _base *= (1.0 + _layers * [0, 0.05, 0.08, 0.10][_cs.current_level])
            except Exception:
                pass
            _arc = math.pi * 0.8
            _hit = 0
            for enemy in list(getattr(self, "enemies", []) or []):
                if enemy is None or not getattr(enemy, "alive", True):
                    continue
                _dx, _dy = enemy.x - player.x, enemy.y - player.y
                _dist = math.hypot(_dx, _dy)
                if _dist > _range + float(getattr(enemy, "size", 16) or 16):
                    continue
                _ea = math.atan2(_dy, _dx)
                if abs(((_ea - angle + math.pi) % (math.pi * 2)) - math.pi) > _arc / 2:
                    continue
                _dmg = _base
                if getattr(weapon, "weapon_type", None) == WeaponType.KNIFE:
                    if random.random() < float(getattr(weapon, "crit_chance", 0.3) or 0.3):
                        _dmg *= 2.0
                        self.damage_numbers.append(DamageNumber(enemy.x, enemy.y - 20, int(_dmg), is_crit=True))
                if getattr(weapon, "weapon_type", None) == WeaponType.BAT:
                    _kb = float(getattr(weapon, "knockback", 15) or 15)
                    enemy.x += math.cos(angle) * _kb
                    enemy.y += math.sin(angle) * _kb
                enemy._last_hit_team = getattr(player, "team_id", 0)
                enemy._last_hit_player = player
                enemy.take_damage(_dmg)
                self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, int(_dmg)))
                self.particles.spawn(enemy.x, enemy.y, getattr(enemy, "color", (120, 120, 120)),
                                     8, size_range=(3, 6), velocity_range=(-50, 50),
                                     lifetime_range=(0.3, 0.6))
                _hit += 1
                if not enemy.alive:
                    self._on_enemy_death(enemy)
            # PvP：P2 的近战同样能砍到非队友玩家
            if getattr(self.config, "pvp_enabled", False):
                for _pp in self._all_players():
                    if _pp is player or not getattr(_pp, "alive", True) or getattr(_pp, "downed", False):
                        continue
                    if getattr(_pp, "team_id", 1) == getattr(player, "team_id", 0):
                        continue
                    _dx, _dy = _pp.x - player.x, _pp.y - player.y
                    _dist = math.hypot(_dx, _dy)
                    if _dist > _range + 20:
                        continue
                    _ea = math.atan2(_dy, _dx)
                    if abs(((_ea - angle + math.pi) % (math.pi * 2)) - math.pi) > _arc / 2:
                        continue
                    _pp.take_damage(_base, damage_type="melee", attack_x=player.x,
                                    attack_y=player.y, source="player", attacker=player)
                    self.damage_numbers.append(DamageNumber(_pp.x, _pp.y, int(_base), color=RED))
                    _hit += 1
            # 吸血斩
            try:
                _st = getattr(player, "skill_tree", None)
                _ls = _st.get_skill(SkillType.MELEE_LIFESTEAL) if _st else None
                if _hit > 0 and _ls and _ls.current_level > 0:
                    player.hp = min(player.max_hp, player.hp + _base * _ls.current_level * 0.1)
            except Exception:
                pass
            # 与 P1 相同的剑气视觉（owner=P2）
            try:
                if getattr(self, "melee_fx", None) is None:
                    from combat_pkg import MeleeFxSystem
                    self.melee_fx = MeleeFxSystem(self)
                self.melee_combo_count = getattr(self, "melee_combo_count", 0) + 1
                self.melee_fx.spawn_slash(player.x, player.y, angle, _range,
                                          weapon, combo=self.melee_combo_count, owner=player)
            except Exception:
                pass
        except Exception:
            try:
                logger.log_exception(sys.exc_info()[1])
            except Exception:
                pass

    def _update_melee_attack(self, dt):
        """更新近战攻击，进行伤害判定"""
        if not self.melee_attack_active:
            return
        
        self.melee_attack_timer -= dt
        attack_progress = 1 - (self.melee_attack_timer / max(0.01, self.melee_attack_duration))
        
        if attack_progress < 0.7:
            attack_arc = math.pi * 0.8
            for enemy in self.enemies:
                if id(enemy) in self.melee_hit_enemies:
                    continue
                dx = enemy.x - self.player.x
                dy = enemy.y - self.player.y
                dist = math.hypot(dx, dy)
                if dist > self.melee_attack_range + enemy.size:
                    continue
                enemy_angle = math.atan2(dy, dx)
                angle_diff = abs(((enemy_angle - self.melee_attack_angle + math.pi) % (math.pi * 2)) - math.pi)
                if angle_diff > attack_arc / 2:
                    continue
                damage = self.melee_attack_damage

                # v2.9.30：角色词条「死神」的仅近战加成
                damage *= (1.0 + float(getattr(self.player, 'char_melee_dmg', 0.0) or 0.0))

                # 应用近战伤害技能
                melee_dmg_skill = self.player.skill_tree.get_skill(SkillType.MELEE_DAMAGE)
                if melee_dmg_skill and melee_dmg_skill.current_level > 0:
                    damage *= (1.0 + melee_dmg_skill.current_level * 0.25)
                
                # 应用狂暴技能（低血量增伤）
                berserker_skill = self.player.skill_tree.get_skill(SkillType.BERSERKER)
                if berserker_skill and berserker_skill.current_level > 0:
                    hp_ratio = self.player.hp / self.player.max_hp
                    if hp_ratio < 0.5:
                        dmg_bonus = berserker_skill.current_level * 0.3
                        if berserker_skill.current_level >= 3 and hp_ratio < 0.2:
                            dmg_bonus += 0.5
                        damage *= (1.0 + dmg_bonus)
                
                # 应用连击大师技能
                combo_skill = self.player.skill_tree.get_skill(SkillType.COMBO_MASTER)
                if combo_skill and combo_skill.current_level > 0:
                    max_layers = [0, 5, 8, 10][combo_skill.current_level]
                    per_layer = [0, 0.05, 0.08, 0.10][combo_skill.current_level]
                    combo_count = min(getattr(self, 'melee_combo_count', 0), max_layers)
                    damage *= (1.0 + combo_count * per_layer)
                
                # 匕首暴击
                if self.melee_attack_weapon and self.melee_attack_weapon.weapon_type == WeaponType.KNIFE:
                    crit_chance = getattr(self.melee_attack_weapon, "crit_chance", 0.3)
                    if random.random() < crit_chance:
                        damage *= 2
                        self.damage_numbers.append(DamageNumber(enemy.x, enemy.y - 20, int(damage), is_crit=True))
                
                # 近战吸血
                lifesteal_skill = self.player.skill_tree.get_skill(SkillType.MELEE_LIFESTEAL)
                if lifesteal_skill and lifesteal_skill.current_level > 0:
                    steal_amount = damage * lifesteal_skill.current_level * 0.1
                    self.player.hp = min(self.player.max_hp, self.player.hp + steal_amount)
                
                if self.melee_attack_weapon and self.melee_attack_weapon.weapon_type == WeaponType.BAT:
                    knockback = getattr(self.melee_attack_weapon, "knockback", 15)
                    enemy.x += math.cos(self.melee_attack_angle) * knockback
                    enemy.y += math.sin(self.melee_attack_angle) * knockback
                enemy._last_hit_team = getattr(self.player, 'team_id', 0)  # v2.4.0 击杀归属阵营
                enemy._last_hit_player = self.player  # v2.5.2 击杀归属玩家（P2得分计入）
                enemy.take_damage(damage)
                self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, int(damage)))
                self.melee_hit_enemies.add(id(enemy))
                self.particles.spawn(enemy.x, enemy.y, enemy.color, 8, size_range=(3, 6), velocity_range=(-50, 50), lifetime_range=(0.3, 0.6))
                if not enemy.alive:
                    self._on_enemy_death(enemy)

            # v2.2.13 PvPvE：近战可命中非队友玩家（同屏/网络对战互砍）
            if getattr(self.config, 'pvp_enabled', False):
                for _pp in self._all_players():
                    if _pp is self.player or not getattr(_pp, 'alive', True) or getattr(_pp, 'downed', False):
                        continue
                    if getattr(_pp, 'team_id', 1) == getattr(self.player, 'team_id', 0):
                        continue
                    _dx = _pp.x - self.player.x
                    _dy = _pp.y - self.player.y
                    _dist = math.hypot(_dx, _dy)
                    if _dist > self.melee_attack_range + 20:
                        continue
                    _ea = math.atan2(_dy, _dx)
                    _ad = abs(((_ea - self.melee_attack_angle + math.pi) % (math.pi * 2)) - math.pi)
                    if _ad > attack_arc / 2:
                        continue
                    if id(_pp) in getattr(self, 'melee_hit_players', set()):
                        continue
                    if not hasattr(self, 'melee_hit_players'):
                        self.melee_hit_players = set()
                    self.melee_hit_players.add(id(_pp))
                    # v2.9.9：命中敌人玩家时走**与命中僵尸一致的完整伤害链**
                    # 此前直接用固定 melee_attack_damage，不吃任何技能乘区、
                    # 不暴击、也不触发吸血斩 —— 表现为"打敌人玩家不回血、
                    # 伤害明显偏低"。
                    _pd = float(self.melee_attack_damage) * (1.0 + float(getattr(self.player, 'char_melee_dmg', 0.0) or 0.0))
                    try:
                        _st = getattr(self.player, 'skill_tree', None)
                        if _st is not None:
                            _md = _st.get_skill(SkillType.MELEE_DAMAGE)
                            if _md and _md.current_level > 0:
                                _pd *= (1.0 + _md.current_level * 0.25)
                    except Exception:
                        pass
                    try:
                        _pd *= (self.player.damage_mult *
                                self.player.damage_boost_mult *
                                self.player.buff_manager.get_damage_mult())
                        _rune = getattr(self, 'rune_buffs', {}) or {}
                        _pd *= (1.0 + float(_rune.get("damage", 0)))
                    except Exception:
                        pass
                    _crit = False
                    try:
                        if random.random() < self.player.crit_chance:
                            _crit = True
                            _pd *= self.player.crit_damage
                    except Exception:
                        pass
                    _pp.take_damage(_pd, damage_type='melee',
                                    attack_x=self.player.x, attack_y=self.player.y, source='player',
                                    attacker=self.player)
                    # 吸血斩 / 生命偷取：对敌人玩家同样生效
                    try:
                        _ls = getattr(self.player, 'skill_tree', None)
                        if _ls is not None:
                            _lss = _ls.get_skill(SkillType.MELEE_LIFESTEAL)
                            if _lss and _lss.current_level > 0:
                                _hp_add = _pd * _lss.current_level * 0.1
                                self.player.hp = min(self.player.max_hp,
                                                     self.player.hp + _hp_add)
                    except Exception:
                        pass
                    try:
                        if hasattr(self, '_vampire_heal'):
                            self._vampire_heal(self._capped_hit(None, _pd), sx=_pp.x, sy=_pp.y)
                    except Exception:
                        pass
                    self.damage_numbers.append(DamageNumber(_pp.x, _pp.y, int(_pd), is_crit=_crit, color=RED))
        
        if self.melee_attack_timer <= 0:
            self.melee_attack_active = False
            if hasattr(self, 'melee_hit_players'):
                self.melee_hit_players.clear()
            self.melee_attack_weapon = None
        
        # 更新连击计时器
        if hasattr(self, 'melee_combo_timer') and self.melee_combo_timer > 0:
            self.melee_combo_timer -= dt
            if self.melee_combo_timer <= 0:
                self.melee_combo_count = 0

    # ==================== v2.16.0：敌方投掷物并发上限 ====================
    # 场景：一片区域里十几个吐酸/爆破僵尸同时抬手，屏幕上会同时飞出十几瓶
    # 酸液 + 炸弹，玩家除了跑没有别的选择，而且帧率也扛不住。现在给"同时在飞
    # 的投掷物"设一个按难度递增的硬上限，超限的投掷者只是延后几秒再扔。
    THROW_CAP_BY_DIFFICULTY = {"简单": 3, "普通": 5, "困难": 8, "地狱": 11}

    def _bullet_cap_for(self, extra=0):
        """敌方子弹并发上限（士兵/远程僵尸共用，防止弹幕糊满屏幕）"""
        try:
            _d = int(getattr(self.config, "difficulty", 1) or 1)
        except Exception:
            _d = 1
        _name = {0: "简单", 1: "普通", 2: "困难", 3: "地狱"}.get(_d, "普通")
        _cap = {"简单": 40, "普通": 60, "困难": 85, "地狱": 110}.get(_name, 60)
        try:
            _cap += max(0, len(self._all_players()) - 1) * 20
        except Exception:
            pass
        return _cap + int(extra)

    def _bullet_budget_left(self, extra=0):
        try:
            _n = len(getattr(self, "enemy_projectiles", None) or [])
        except Exception:
            _n = 0
        return max(0, self._bullet_cap_for(extra) - _n)

    def _throw_cap_for(self, extra=0):
        """当前允许的在飞投掷物数量（随难度、玩家数、Boss 在场微调）"""
        try:
            _d = int(getattr(self.config, "difficulty", 1) or 1)
        except Exception:
            _d = 1
        _name = {0: "简单", 1: "普通", 2: "困难", 3: "地狱"}.get(_d, "普通")
        _cap = int(self.THROW_CAP_BY_DIFFICULTY.get(_name, 5))
        try:
            _cap += max(0, len(self._all_players()) - 1) * 2
        except Exception:
            pass
        return _cap + int(extra)

    def _throw_budget_left(self, extra=0):
        try:
            _n = len(getattr(self, "enemy_throwables", None) or [])
        except Exception:
            _n = 0
        return max(0, self._throw_cap_for(extra) - _n)

    def _spawn_enemy_throwable(self, throw_data, cap_extra=0):
        # v2.16.0：容器懒初始化（此前只有结算/更新环节才建，士兵工兵第一个手雷会崩）
        if getattr(self, "enemy_throwables", None) is None:
            self.enemy_throwables = []
        # v2.16.0：并发上限在这里兜底，任何调用点超限都不会再堆投掷物
        if self._throw_budget_left(int(cap_extra)) <= 0:
            return False
        """生成怪物投掷物
        v2.5.2：不再实时追踪玩家，改为发射时预测玩家轨迹固定着落点直线飞出，
        准度随难度（EASY 低命中 → HELL 高命中）"""
        # 预测落点：玩家当前速度 * 飞行时间 * 准度 + 低难度随机偏移
        try:
            _target = None
            for _pl in self._all_players():
                if getattr(_pl, 'downed', False):
                    continue
                _d = math.hypot(throw_data["x"] - _pl.x, throw_data["y"] - _pl.y)
                if _target is None or _d < _target[0]:
                    _target = (_d, _pl)
            _tpx, _tpy = throw_data["target_x"], throw_data["target_y"]
            if _target is not None:
                _tp = _target[1]
                _dist = _target[0]
                _t_flight = max(0.4, _dist / 250.0)
                from .mix_soldiers import diff_level as _dl
                _acc = {0: 0.45, 1: 0.7, 2: 0.9, 3: 1.0}.get(_dl(getattr(self, "config", None)), 0.7)
                _pv = self._player_velocity(_tp)
                _px = _tp.x + _pv[0] * _t_flight * _acc
                _py = _tp.y + _pv[1] * _t_flight * _acc
                _off = (1.0 - _acc) * 150.0
                _tpx = _px + random.uniform(-_off, _off)
                _tpy = _py + random.uniform(-_off, _off)
            dx = _tpx - throw_data["x"]
            dy = _tpy - throw_data["y"]
        except Exception:
            dx = throw_data["target_x"] - throw_data["x"]
            dy = throw_data["target_y"] - throw_data["y"]
        dist = math.hypot(dx, dy)
        if dist > 0:
            speed = 250
            vx = dx / dist * speed
            vy = dy / dist * speed
        else:
            vx, vy = 0, -250
        
        self.enemy_throwables.append({
            "type": throw_data["type"],
            "x": throw_data["x"], "y": throw_data["y"],
            "vx": vx, "vy": vy,
            "timer": dist / 250 if dist > 0 else 1.0,
            "target_x": _tpx if 'dx' in dir() or True else throw_data["target_x"],
            "target_y": _tpy if 'dx' in dir() or True else throw_data["target_y"],
            "damage": throw_data["damage"],
            "height": 0,  # 抛物线高度
            "owner": throw_data.get("owner", "boss"),
            "predicted": True,
        })
        self.assets.play_sound("grenade_throw")

# -*- coding: utf-8 -*-
"""EffectsMixin - 由 game.py 自动拆分，逻辑等价"""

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

class EffectsMixin:
    # ------------------------------------------------------------------
    # v2.9.46 超重型机炮（Mk-IX "雷霆" 自动机炮）
    #  · 高射速弹雨：0.10s → 0.055s（随等级缩短），双联装炮管
    #  · 防空：优先咬空中目标（is_air / flying / z>0 / 飞行类僵尸名）
    #  · ADS 主动防御：每 0.35s 扫描一次，击落逼近的敌方投射物
    #  · 射程：380 + 45/级（Lv1 425 / Lv5 605），比旧版 200 翻倍
    #  · 数据仍然是 dict，渲染层已同步兼容（这是安卓崩溃的根因）
    # ------------------------------------------------------------------
    TURRET_BASE_RANGE = 380.0
    TURRET_RANGE_PER_LEVEL = 45.0
    # v2.10.2：待机时间与射速一起砍 —— 旧版 12+2×等级 秒持续 + 15s CD，
    # 满级等于永久在线，且 0.055s 一发 × 双弹丸输出爆表。
    TURRET_BASE_SECONDS = 7.5
    TURRET_SECONDS_PER_LEVEL = 1.2
    TURRET_ADS_RADIUS = 260.0

    def _turret_target_is_air(self, target):
        """判断目标是否算"空中单位"（防空机制用）。

        项目里没有统一的飞行标记，因此这里做兼容判断：属性 is_air/flying/
        can_fly、世界坐标 z>0，或者名字/类型里带 fly/air/drone/wing 等关键词。
        """
        if target is None:
            return False
        for _attr in ("is_air", "flying", "can_fly", "is_flying"):
            try:
                if bool(getattr(target, _attr, False)):
                    return True
            except Exception:
                pass
        try:
            if float(getattr(target, "z", 0.0) or 0.0) > 6.0:
                return True
        except Exception:
            pass
        try:
            _name = (str(getattr(target, "name", "") or "") + " " +
                     str(getattr(target, "type", "") or "") + " " +
                     str(getattr(target, "kind", "") or "")).lower()
            for _kw in ("fly", "air", "drone", "wing", "bat", "鸟", "飞行", "空"):
                if _kw in _name:
                    return True
        except Exception:
            pass
        return False

    def _create_turret_effect(self, tx, ty):
        if not hasattr(self, 'turrets'):
            self.turrets = []
        turret_skill = self.player.skill_tree.get_skill(SkillType.TURRET) if self.player else None
        if turret_skill and turret_skill.current_level > 0:
            _lv = max(1, int(turret_skill.current_level))
            t_damage = int(turret_skill.get_effective_damage())
            t_range = max(self.TURRET_BASE_RANGE,
                          self.TURRET_BASE_RANGE + self.TURRET_RANGE_PER_LEVEL * _lv)
        else:
            _lv = 1
            t_damage = 30
            t_range = self.TURRET_BASE_RANGE + self.TURRET_RANGE_PER_LEVEL
        _secs = self.TURRET_BASE_SECONDS + self.TURRET_SECONDS_PER_LEVEL * _lv
        self.turrets.append({
            "x": tx, "y": ty,
            "timer": _secs, "max_timer": _secs,
            "fire_timer": 0.15,
            "damage": t_damage,
            "range": t_range,
            "level": _lv,
            # v2.10.2：记录归属玩家 —— 弹丸 owner 要用它，PvP 才能正确结算阵营
            "owner": self.player,
            "multi": 1 if _lv < 4 else (2 if _lv < 5 else 3),
            "aim": -math.pi / 2.0,
            "ads_timer": 0.0,
            "ads_radius": self.TURRET_ADS_RADIUS,
            "ads_kills": 0,
            "air_kills": 0,
        })
        if self.session:
            self.session.add_turret_deployed()

    def _turret_fire_interval(self, level):
        """射速：Lv1 0.18s 一发，Lv5 0.12s（v2.10.2 由 0.10/0.055 下调）。"""
        return max(0.12, 0.18 - 0.015 * (max(1, int(level)) - 1))

    def _turret_is_player(self, target):
        """目标是不是玩家实体（PvP 索敌/提前量用）。"""
        if target is None:
            return False
        return (hasattr(target, "skill_tree") and
                hasattr(target, "get_current_weapon"))

    def _turret_pick_targets(self, turret, count):
        """v2.10.2 智能选目标；返回 [(dist, target)]

        优先级：
          1. PvP 下的敌对玩家（多人模式"优先锁人"，压过一切僵尸）
          2. 空中单位（防空本职）
          3. 残血小怪（场上残血怪 ≥3 且存在 Boss 时，优先扫掉它们，
             避免炮塔把弹雨全喂给血厚的 Boss，小怪趁机贴脸）
          4. 普通僵尸（按距离）
          5. Boss（没有残血小怪时正常参与；有残血潮时排最后）
        """
        rng = float(turret.get("range", 520) or 520)
        owner = turret.get("owner") or getattr(self, "player", None)
        ranked = []

        # ---- 敌对玩家（仅 PvP）----
        if owner is not None and bool(getattr(self.config, "pvp_enabled", False)):
            _team = getattr(owner, "team_id", 0)
            try:
                _players = self._all_players()
            except Exception:
                _players = []
            for _pp in _players:
                if _pp is owner or not getattr(_pp, "alive", True) \
                        or getattr(_pp, "downed", False):
                    continue
                if getattr(_pp, "team_id", 0) == _team:
                    continue
                try:
                    _d = math.hypot(_pp.x - turret["x"], _pp.y - turret["y"])
                except Exception:
                    continue
                if _d <= rng:
                    ranked.append((0, _d, _pp))

        # ---- 僵尸候选 ----
        _mobs = []
        _low_count = 0
        _boss_present = False
        for _e in getattr(self, "enemies", [])[:]:
            if not getattr(_e, "alive", True):
                continue
            try:
                _d = math.hypot(_e.x - turret["x"], _e.y - turret["y"])
            except Exception:
                continue
            if _d > rng:
                continue
            _air = bool(self._turret_target_is_air(_e))
            _boss = bool(getattr(_e, "is_boss", False))
            try:
                _hp = float(getattr(_e, "hp", 0) or 0)
                _mhp = float(getattr(_e, "max_hp", 0) or 0)
                _ratio = (_hp / _mhp) if _mhp > 0 else 1.0
            except Exception:
                _ratio = 1.0
            _low = (not _boss) and _ratio <= 0.35
            if _low:
                _low_count += 1
            if _boss:
                _boss_present = True
            _mobs.append((_d, _e, _air, _low, _boss))

        _crowd = (_low_count >= 3 and _boss_present)
        for _d, _e, _air, _low, _boss in _mobs:
            if _air:
                _rank = 1
            elif _low:
                _rank = 2          # 残血小怪优先补刀
            elif _crowd and _boss:
                _rank = 5          # 有残血潮时 Boss 排最后
            else:
                _rank = 3
            ranked.append((_rank, _d, _e))

        ranked.sort(key=lambda t: (t[0], t[1]))
        return [(d, t) for _, d, t in ranked[:max(1, int(count))]]

    def _update_turrets(self, dt):
        if self._net_is_client():
            return   # v2.15.4：房客端只渲染主机下发的实体，不本地推进

        if not hasattr(self, 'turrets'):
            self.turrets = []

        # v2.10.7：防空拦截弹的飞行轨迹（纯表现，不参与结算）
        if not hasattr(self, "ads_tracers"):
            self.ads_tracers = []
        for _tr in self.ads_tracers[:]:
            _tr["t"] = float(_tr.get("t", 0.0)) + dt
            if _tr["t"] >= float(_tr.get("dur", 0.22)):
                self.ads_tracers.remove(_tr)
        # v2.10.9：防空拦截弹改成「真的飞出去」——先发射，飞抵后在空中引爆导弹，
        # 而不是隔空瞬间删除（用户要的是机炮发射防空导弹拦截制导导弹）。
        if not hasattr(self, "ads_interceptors"):
            self.ads_interceptors = []
        for _ic in self.ads_interceptors[:]:
            _ic["t"] = float(_ic.get("t", 0.0)) + dt
            _dur = max(0.05, float(_ic.get("dur", 0.14)))
            if _ic["t"] < _dur:
                continue
            try:
                self.ads_interceptors.remove(_ic)
            except Exception:
                pass
            _m = _ic.get("m")
            try:
                if _m is not None and _m in getattr(self, "missiles", []):
                    # v3.0.0：被防空拦截也算导弹终结，结算爆炸后冷却，避免技能卡死
                    self._on_missile_terminated(_m)
                    self.missiles.remove(_m)
            except Exception:
                pass
            _dr = _ic.get("drone")
            if _dr is not None and _dr.get("alive", True):
                try:
                    self._drone_explode(_dr)
                except Exception:
                    pass
            _sh = _ic.get("shell")
            if _sh is not None:
                try:
                    if _sh in getattr(self, "artillery_shells", []):
                        self.artillery_shells.remove(_sh)
                    _sh["done"] = True
                except Exception:
                    pass
            _mx, _my = float(_ic.get("x1", 0)), float(_ic.get("y1", 0))
            try:
                self.ads_tracers.append({
                    "x0": float(_ic.get("x0", _mx)), "y0": float(_ic.get("y0", _my)),
                    "x1": _mx, "y1": _my, "t": 0.0, "dur": 0.16,
                })
                self.particles.spawn_explosion(_mx, _my, (255, 220, 120), 26)
            except Exception:
                pass
            try:
                self.floating_texts.append(FloatingText(
                    _mx, _my - 24, "防空反导 · 导弹击落",
                    color=(255, 220, 130), lifetime=1.2))
            except Exception:
                pass


        for turret in self.turrets[:]:
            turret["timer"] -= dt
            turret["fire_timer"] -= dt
            turret["ads_timer"] = float(turret.get("ads_timer", 0.0)) - dt

            _lv = int(turret.get("level", 1) or 1)
            _multi = int(turret.get("multi", 1) or 1)

            # ---- ADS 主动防御：击落飞向阵地/玩家的敌方投射物 ----
            if turret["ads_timer"] <= 0:
                turret["ads_timer"] = 0.35
                _ads_r = float(turret.get("ads_radius", self.TURRET_ADS_RADIUS) or self.TURRET_ADS_RADIUS)
                _hit = 0
                for proj in getattr(self, "enemy_projectiles", [])[:]:
                    try:
                        _d = math.hypot(proj.x - turret["x"], proj.y - turret["y"])
                    except Exception:
                        continue
                    if _d > _ads_r:
                        continue
                    # 只拦"正在接近"的弹：远离的不管，省性能也符合直觉
                    try:
                        _vx, _vy = float(proj.vx), float(proj.vy)
                        _to_x, _to_y = turret["x"] - proj.x, turret["y"] - proj.y
                        if _vx * _to_x + _vy * _to_y <= 0:
                            continue
                    except Exception:
                        pass
                    try:
                        proj.alive = False
                    except Exception:
                        pass
                    try:
                        self.enemy_projectiles.remove(proj)
                    except Exception:
                        pass
                    try:
                        self.particles.spawn_explosion(proj.x, proj.y, CYAN, 6)
                    except Exception:
                        pass
                    _hit += 1
                    if _hit >= 4:
                        break
                # ---- v2.10.7 反导：ADS 真正的本职是拦「制导导弹」----
                # 旧版只扫 enemy_projectiles（直线弹），导弹是 missiles 里的独立对象，
                # 于是「超重型机炮 · 防空/ADS 主动防御」对导弹完全没用。
                # 现在：来袭导弹进入拦截圈 → 机炮发射拦截弹把它在空中打爆。
                try:
                    _own = turret.get("owner") or getattr(self, "player", None)
                    _own_team = int(getattr(_own, "team_id", 0) or 0)
                    for _m in list(getattr(self, "missiles", []) or []):
                        if float(_m.get("delay", 0) or 0) > 0:
                            continue          # 还在预警/高空，够不着
                        _mo = _m.get("owner")
                        if _mo is not None and int(getattr(_mo, "team_id", 0) or 0) == _own_team:
                            continue          # 不打自家导弹
                        try:
                            _md = math.hypot(float(_m.get("x", 0)) - turret["x"],
                                             float(_m.get("y", 0)) - turret["y"])
                        except Exception:
                            continue
                        if _md > _ads_r * 2.4:
                            continue
                        # v2.10.9：不再隔空删除 —— 发射一枚拦截弹，飞抵后再引爆
                        try:
                            self.ads_interceptors.append({
                                "x0": turret["x"], "y0": turret["y"] - 18,
                                "x1": float(_m.get("x", turret["x"])),
                                "y1": float(_m.get("y", turret["y"])),
                                "t": 0.0, "dur": 0.14, "m": _m,
                            })
                            if len(self.ads_interceptors) > 24:
                                del self.ads_interceptors[:-24]
                        except Exception:
                            continue
                        _hit += 1
                        turret["mir_kills"] = int(turret.get("mir_kills", 0)) + 1
                        try:
                            self.assets.play_sound_random(["explosion", "cannon_fire"])
                        except Exception:
                            pass
                        if _hit >= 4:
                            break
                    # v2.15.1：防空反导同样拦截游隼蜂群与远火炮弹
                    for _dr in list(getattr(self, "drone_swarm", []) or []):
                        if _hit >= 4 or not _dr.get("alive", True):
                            break
                        if int(_dr.get("team", 0) or 0) == _own_team:
                            continue
                        _dd = math.hypot(float(_dr.get("x", 0)) - turret["x"],
                                         float(_dr.get("y", 0)) - turret["y"])
                        if _dd > _ads_r * 2.6:
                            continue
                        self.ads_interceptors.append({
                            "x0": turret["x"], "y0": turret["y"] - 18,
                            "x1": float(_dr.get("x", turret["x"])),
                            "y1": float(_dr.get("y", turret["y"])),
                            "t": 0.0, "dur": 0.13, "drone": _dr,
                        })
                        _hit += 1
                    for _sh in list(getattr(self, "artillery_shells", []) or []):
                        if _hit >= 4 or _sh.get("done"):
                            break
                        if int(_sh.get("team", 0) or 0) == _own_team:
                            continue
                        _sd = math.hypot(float(_sh.get("x", 0)) - turret["x"],
                                         float(_sh.get("y", 0)) - turret["y"])
                        if _sd > _ads_r * 2.6:
                            continue
                        self.ads_interceptors.append({
                            "x0": turret["x"], "y0": turret["y"] - 18,
                            "x1": float(_sh.get("x", turret["x"])),
                            "y1": float(_sh.get("y", turret["y"])),
                            "t": 0.0, "dur": 0.13, "shell": _sh,
                        })
                        _hit += 1
                    if len(self.ads_interceptors) > 24:
                        del self.ads_interceptors[:-24]
                except Exception:
                    pass

                if _hit:
                    turret["ads_kills"] = int(turret.get("ads_kills", 0)) + _hit
                    try:
                        self.floating_texts.append(FloatingText(
                            turret["x"], turret["y"] - 46, "ADS 拦截",
                            color=(140, 230, 255), lifetime=0.8))
                    except Exception:
                        pass

            # ---- 开火 ----
            if turret["fire_timer"] <= 0:
                turret["fire_timer"] = self._turret_fire_interval(_lv)
                targets = self._turret_pick_targets(turret, _multi)
                if targets:
                    for _i, (_d, tgt) in enumerate(targets):
                        dx = tgt.x - turret["x"]
                        dy = tgt.y - turret["y"]
                        dist = math.hypot(dx, dy) or 1.0
                        _ang = math.atan2(dy, dx)
                        turret["aim"] = _ang
                        # 提前量：空中目标/高速目标需要 lead
                        _lead = 0.0
                        try:
                            _tvx = float(getattr(tgt, "vx", 0.0) or 0.0)
                            _tvy = float(getattr(tgt, "vy", 0.0) or 0.0)
                            _lead = float(dist) / 26.0
                            dx += _tvx * _lead
                            dy += _tvy * _lead
                        except Exception:
                            pass
                        _ang = math.atan2(dy, dx)
                        _spread = math.radians(1.6)
                        _owner = turret.get("owner") or getattr(self, "player", None)
                        _fast = (self._turret_target_is_air(tgt) or
                                 self._turret_is_player(tgt))
                        for _r in range(2):
                            _a = _ang + random.uniform(-_spread, _spread)
                            _spd = 26.0 if _fast else 24.0
                            proj = Projectile(
                                turret["x"], turret["y"],
                                math.cos(_a) * _spd, math.sin(_a) * _spd,
                                # v2.10.2：单发系数 0.5 → 0.30，配合射速下调
                                max(4, int(turret.get("damage", 30) * 0.30)),
                                float(turret.get("range", 520) or 520),
                                (255, 236, 140), 3, pierce=1
                            )
                            try:
                                proj.owner = _owner
                            except Exception:
                                pass
                            self.projectiles.append(proj)
                        try:
                            self.particles.spawn(turret["x"], turret["y"],
                                                 (255, 220, 120), 3)
                        except Exception:
                            pass
                else:
                    turret["aim"] = -math.pi / 2.0 + math.sin(
                        pygame.time.get_ticks() / 900.0) * 0.35

            if turret["timer"] <= 0:
                try:
                    self.particles.spawn_explosion(turret["x"], turret["y"], GRAY, 10)
                except Exception:
                    pass
                self.turrets.remove(turret)


    def _create_plane_run(self, target_x, target_y, effects, direction=0, length=400, width=220, angle_offset=0):
        """长方形区域横扫轰炸：飞机沿direction方向飞过，炸弹网格密铺整个长方形区域"""
        rad = math.radians(direction + angle_offset)
        perp = rad + math.pi / 2
        # 飞机从远处沿direction飞来
        fly_dist = 900
        plane_x = target_x - math.cos(rad) * fly_dist
        plane_y = target_y - math.sin(rad) * fly_dist
        plane_speed = 620
        plane_vx = math.cos(rad) * plane_speed
        plane_vy = math.sin(rad) * plane_speed
        # 长方形区域网格炸弹（沿length列 × 垂直width行）
        cols = max(3, int(length / 70))
        rows = max(2, int(width / 70))
        bombs = []
        for i in range(cols):
            t = (i / max(1, cols - 1)) - 0.5
            lx = target_x + math.cos(rad) * t * length
            ly = target_y + math.sin(rad) * t * length
            for j in range(rows):
                wt = (j / max(1, rows - 1)) - 0.5
                bx = lx + math.cos(perp) * wt * width
                by = ly + math.sin(perp) * wt * width
                bombs.append({"x": bx, "y": by, "exploded": False})
        self.airstrikes.append({
            "type": "plane_run",
            "phase": "incoming",
            "plane_x": plane_x, "plane_y": plane_y,
            "plane_vx": plane_vx, "plane_vy": plane_vy,
            "target_x": target_x, "target_y": target_y,
            "bombs": bombs, "bomb_index": 0,
            "bomb_drop_timer": 0.0, "timer": 0,
            "effects": effects, "warned": False,
        })

    def _update_airstrikes(self, dt):
        """更新空袭效果 - 飞机呼啸+一行炸弹连锁爆炸"""
        if not hasattr(self, 'airstrikes'):
            self.airstrikes = []

        for strike in self.airstrikes[:]:
            strike["timer"] -= dt

            # 旧版单点空袭兼容
            if strike.get("type") != "plane_run":
                if strike["timer"] <= 0:
                    self._explode_airstrike(strike["x"], strike["y"], strike.get("effects", ["basic"]), strike.get("is_nuke", False))
                    self.airstrikes.remove(strike)
                elif strike["timer"] <= 1.0 and not strike.get("warned", False):
                    strike["warned"] = True
                    self.particles.spawn(strike["x"], strike["y"], RED, 30, size_range=(8, 15),
                                        velocity_range=(-5, 5), lifetime_range=(0.3, 0.8))
                continue

            # === 新版飞机轰炸 ===
            if strike["phase"] == "incoming":
                # 飞机飞行
                strike["plane_x"] += strike["plane_vx"] * dt
                strike["plane_y"] += strike["plane_vy"] * dt
                # 警告标记
                if not strike.get("warned", False):
                    strike["warned"] = True
                    for bomb in strike["bombs"]:
                        self.particles.spawn(bomb["x"], bomb["y"], RED, 15, size_range=(6, 12),
                                            velocity_range=(-3, 3), lifetime_range=(0.5, 1.0))
                # 飞机到达投弹点开始投弹
                dist_to_target = math.hypot(strike["plane_x"] - strike["target_x"],
                                           strike["plane_y"] - strike["target_y"])
                if dist_to_target < 200:
                    strike["phase"] = "bombing"
                    strike["bomb_drop_timer"] = 0.0

            elif strike["phase"] == "bombing":
                # 依次投弹并爆炸
                strike["bomb_drop_timer"] -= dt
                if strike["bomb_drop_timer"] <= 0 and strike["bomb_index"] < len(strike["bombs"]):
                    bomb = strike["bombs"][strike["bomb_index"]]
                    if not bomb["exploded"]:
                        bomb["exploded"] = True
                        self._explode_airstrike(bomb["x"], bomb["y"], strike.get("effects", ["basic"]))
                        self.assets.play_sound("explosion")
                    strike["bomb_index"] += 1
                    strike["bomb_drop_timer"] = 0.12  # 每0.12秒一枚，连锁爆炸

                # 飞机继续飞
                strike["plane_x"] += strike["plane_vx"] * dt
                strike["plane_y"] += strike["plane_vy"] * dt

                # 所有炸弹投完后结束
                if strike["bomb_index"] >= len(strike["bombs"]):
                    strike["phase"] = "done"
                    strike["timer"] = 1.0

            elif strike["phase"] == "done":
                if strike["timer"] <= 0:
                    self.airstrikes.remove(strike)

    # ==================== v2.22.9 统一爆炸特效 + 伤害型冲击波 ====================
    SHOCKWAVE_SPEED = 470.0        # 波前中等扩散速度（像素/秒）
    SHOCKWAVE_BAND = 30.0          # 命中环带宽（像素），防止高速穿透
    SHOCKWAVE_DMG_RATIO = 1.0     # v2.22.11：冲击波伤害与爆炸基础伤害一致（旧版 0.22 且封 700）
    SHOCKWAVE_DMG_MIN = 0.0       # 不再用 16 保底抬高小伤害爆炸
    SHOCKWAVE_DMG_MAX = 10 ** 9   # 不封 700 上限（核弹 66666 等大伤害完整结算）
    SHOCKWAVE_MAX_R_MUL = 1.15     # 波最大半径相对爆炸半径
    SHOCKWAVE_MAX_R_CAP = 1150.0   # 旧版固定上限（保留作常量兼容；v2.22.10 起改用全图比例）
    # v2.22.10：所有爆炸（含核弹）的覆盖直径不超过全图的 75%。
    # 项目惯例用「直径 ≈ 地图边长」表示覆盖比例（旧核弹半径 6000≈半张图），
    # 因此半径上限 = map * 0.5 * 0.75 = map * 0.375（14000 图 → 5250）。
    EXPLOSION_MAP_COVERAGE = 0.75

    def _map_blast_radius_cap(self):
        try:
            ms = float(getattr(getattr(self, "world", None), "LIMITED_SIZE", 14000) or 14000)
        except Exception:
            ms = 14000.0
        return max(200.0, ms * 0.5 * self.EXPLOSION_MAP_COVERAGE)

    def _shockwave_damage_for(self, base_damage, ratio=None, dmg_min=None, dmg_max=None):
        try:
            _ratio = self.SHOCKWAVE_DMG_RATIO if ratio is None else float(ratio)
            d = float(base_damage or 0.0) * _ratio
        except (TypeError, ValueError):
            d = 0.0
        _lo = self.SHOCKWAVE_DMG_MIN if dmg_min is None else float(dmg_min)
        _hi = self.SHOCKWAVE_DMG_MAX if dmg_max is None else float(dmg_max)
        if _hi is None or _hi >= 1e8:
            return max(_lo, d)
        return max(_lo, min(_hi, d))

    def _spawn_explosion_fx(self, x, y, radius, *, color=(255, 150, 60),
                             scale=1.0, shake=10.0, sound="explosion",
                             particles=26, big=False, fireball=True, ring=True):
        """统一爆炸视觉：火球 + 扩散环（尺寸与实际爆炸半径匹配）+ 粒子 + 震屏 + 音效。
        游隼蜂群 / 巡航弹 / 坦克炮弹 / 地雷等此前只有零散粒子，统一走这里补齐。"""
        try:
            r = max(30.0, float(radius or 120.0))
            if not isinstance(getattr(self, "blast_fx", None), list):
                self.blast_fx = []
            if fireball:
                self.blast_fx.append({
                    "x": float(x), "y": float(y), "t": 0.0,
                    "dur": 0.58 if big else 0.42,
                    "r0": r * 0.18, "r1": r * 0.62, "kind": "fireball"})
            if ring:
                self.blast_fx.append({
                    "x": float(x), "y": float(y), "t": 0.0,
                    "dur": 0.8 if big else 0.55,
                    "r0": r * 0.25, "r1": r * 1.02, "kind": "ring"})
            if particles and getattr(self, "particles", None) is not None:
                try:
                    self.particles.spawn_explosion(float(x), float(y), color, int(particles))
                except Exception:
                    pass
            if shake:
                try:
                    self.camera.shake(float(shake), 0.5 if big else 0.32)
                except Exception:
                    pass
            if sound:
                try:
                    self.assets.play_sound(sound)
                except Exception:
                    pass
        except Exception:
            pass

    def _shock_damage_number(self, x, y, amount, dtype="explosion"):
        try:
            if not getattr(self, "damage_numbers", None):
                return
            from ui_pkg.fx import DamageNumber
            self.damage_numbers.append(
                DamageNumber(float(x), float(y), int(amount), damage_type=dtype))
        except Exception:
            pass

    def _spawn_damage_shockwave(self, x, y, radius, base_damage, owner=None,
                                color=(170, 225, 255), include_owner=False,
                                damage_ratio=None, damage_min=None, damage_max=None):
        """从爆炸中心放出一道向外扩散的伤害波：波前扫过的每个实体只受一次固定伤害。
        阵营规则与 apply_area_damage 一致：只伤敌方（僵尸 / 敌对阵营玩家 / 敌方支援单位），
        不重复伤害施法者与队友（include_owner=True 时才把施法者本人纳入，供自伤类爆炸使用）。"""
        try:
            # 联网客户端不本地生成/结算伤害波（主机权威；特效同步另行处理）
            if getattr(self, "_net_is_client", lambda: False)():
                return None
            r = max(40.0, float(radius or 120.0))
            # v2.22.10：普通爆炸沿用旧的 1.15 倍外扩 + 1150 上限、470px/s 波速；
            # 只有核弹这种超大当量（r 超过旧上限）才把波前放到「全图 75% 直径」，
            # 并按约 1.15s 到边提速（封顶 3400px/s），避免波在大地图上跑十几秒。
            if r > self.SHOCKWAVE_MAX_R_CAP:
                max_r = min(r * self.SHOCKWAVE_MAX_R_MUL + 24.0,
                            self._map_blast_radius_cap())
                _wave_speed = min(3400.0, max_r / 1.15)
            else:
                max_r = min(r * self.SHOCKWAVE_MAX_R_MUL + 24.0,
                            self.SHOCKWAVE_MAX_R_CAP)
                _wave_speed = self.SHOCKWAVE_SPEED
            dmg = self._shockwave_damage_for(
                base_damage, ratio=damage_ratio, dmg_min=damage_min, dmg_max=damage_max)
            now = float(getattr(self, "play_time", 0.0) or 0.0)
            rec = getattr(self, "_shock_recent", None)
            if not isinstance(rec, dict):
                rec = {}
                self._shock_recent = rec
            key = (round(float(x) / 12.0), round(float(y) / 12.0), round(r / 14.0))
            prev = rec.get(key)
            # 同一爆炸对敌人/玩家分两段结算时会在同一帧重复触发：波前仍在中心则去重
            if isinstance(prev, (tuple, list)) and len(prev) >= 2:
                if (now - float(prev[0])) < 0.12 and float(prev[1]) < 90.0:
                    return None
            rec[key] = (now, 12.0)
            if len(rec) > 200:
                for _k in list(rec.keys())[:-200]:
                    rec.pop(_k, None)
            if not isinstance(getattr(self, "shockwaves", None), list):
                self.shockwaves = []
            w = {
                "x": float(x), "y": float(y), "r": 12.0, "max_r": max_r,
                "speed": _wave_speed, "damage": dmg,
                "owner": owner, "team": int(getattr(owner, "team_id", 0) or 0),
                "include_owner": bool(include_owner), "hit": set(),
                "t": 0.0, "color": color,
                "width": max(3.0, min(9.0, r * 0.028)),
            }
            self.shockwaves.append(w)
            if len(self.shockwaves) > 20:
                self.shockwaves[:-20] = []
            return w
        except Exception:
            return None

    def _shockwave_players(self, w, oteam):
        out = []
        try:
            for p in (self._alive_players() if callable(getattr(self, "_alive_players", None))
                      else [getattr(self, "player", None)]):
                if p is None or getattr(p, "permanently_dead", False) or getattr(p, "downed", False):
                    continue
                # 同阵营（含队友与施法者）默认不受冲击波；自伤类爆炸显式 include_owner
                if int(getattr(p, "team_id", 0) or 0) == oteam and not w.get("include_owner"):
                    continue
                out.append(p)
        except Exception:
            pass
        return out

    def _update_shockwaves(self, dt):
        if getattr(self, "_net_is_client", lambda: False)():
            return
        waves = getattr(self, "shockwaves", None)
        if not waves:
            return
        try:
            dt = max(0.0, float(dt or 0.0))
        except (TypeError, ValueError):
            dt = 0.0
        for w in list(waves):
            try:
                w["t"] = float(w.get("t", 0.0)) + dt
                w["r"] = float(w.get("r", 0.0)) + float(w.get("speed", self.SHOCKWAVE_SPEED)) * dt
                r = float(w["r"])
                x, y = float(w["x"]), float(w["y"])
                band = self.SHOCKWAVE_BAND
                dmg = float(w.get("damage", 0.0))
                owner = w.get("owner")
                oteam = int(w.get("team", 0) or 0)
                hit = w.setdefault("hit", set())

                # 僵尸 / 公约士兵（都在 self.enemies）；沉睡使徒无敌，跳过
                for e in list(getattr(self, "enemies", []) or []):
                    try:
                        if id(e) in hit or not getattr(e, "alive", False):
                            continue
                        if getattr(e, "apostle_sleeping", False):
                            continue
                        if math.hypot(float(e.x) - x, float(e.y) - y) > r + band:
                            continue
                        hit.add(id(e))
                        try:
                            e.take_damage(dmg, damage_type="explosion")
                        except TypeError:
                            e.take_damage(dmg)
                        self._shock_damage_number(e.x, e.y, dmg)
                        if not getattr(e, "alive", True):
                            self._on_enemy_death(e)
                    except Exception:
                        continue

                # 敌对阵营玩家（PvP）；PvE 同队玩家被阵营规则排除
                for p in self._shockwave_players(w, oteam):
                    try:
                        if id(p) in hit:
                            continue
                        if math.hypot(float(p.x) - x, float(p.y) - y) > r + band:
                            continue
                        hit.add(id(p))
                        hurt = dmg
                        try:
                            hurt = self._pvp_dmg_to_player(hurt, None, kind="skill")
                        except Exception:
                            hurt *= 0.75
                        p.take_damage(hurt, damage_type="explosion", from_front=False,
                                      attack_x=x, attack_y=y, bypass_dodge=True,
                                      source="player", attacker=owner, resist_scale=0.45)
                        self._shock_damage_number(p.x, p.y, hurt)
                    except Exception:
                        continue

                # 敌方机动支援单位（dict），吃护甲减伤
                for u in list(getattr(self, "support_units", []) or []):
                    try:
                        if not isinstance(u, dict) or not u.get("alive", True):
                            continue
                        if u.get("role") == "carrier" or id(u) in hit:
                            continue
                        if int(u.get("team", 0) or 0) == oteam and not w.get("include_owner"):
                            continue
                        if math.hypot(float(u.get("x", 0.0)) - x,
                                      float(u.get("y", 0.0)) - y) > r + band:
                            continue
                        hit.add(id(u))
                        armor = max(0.0, min(0.8, float(u.get("armor", 0.0) or 0.0)))
                        uh = dmg * (1.0 - armor)
                        u["hp"] = float(u.get("hp", 0.0)) - uh
                        u["hurt_fx"] = 0.6
                        self._shock_damage_number(u.get("x", x), u.get("y", y), uh)
                        if float(u.get("hp", 0.0)) <= 0:
                            self._kill_support_unit(u)
                    except Exception:
                        continue
            except Exception:
                continue
            if float(w.get("r", 0.0)) >= float(w.get("max_r", 0.0)):
                try:
                    waves.remove(w)
                except Exception:
                    pass

    def _update_blast_fx(self, dt):
        """v2.9.32 爆炸视觉（火球/冲击波/蘑菇云）推进，超时销毁。"""
        try:
            _lst = getattr(self, "blast_fx", None)
            if _lst:
                for _f in _lst:
                    _f["t"] = _f.get("t", 0.0) + dt
                self.blast_fx = [_f for _f in _lst
                                 if _f["t"] < float(_f.get("dur", 1.0))]
        except Exception:
            pass
        # v2.10.9 导弹全图播报倒计时：必须**每帧**推进，且与真实导弹状态同步。
        # 旧版这段写在 _update_blast_fx 的 "没有爆炸特效就 return" 之后 ——
        # 导弹还在飞、但场上没有 blast_fx 时计时器永远不走，
        # 顶部"制导导弹来袭！"会一直挂到下一次爆炸为止（用户报的警示文字常驻）。
        try:
            _bc = getattr(self, "missile_broadcast", None)
            _ms = list(getattr(self, "missiles", None) or [])
            if _bc:
                _left = 0.0
                for _m in _ms:
                    try:
                        # v3.0.0：锁定阶段用 delay，末段追踪用 eta（含高速飞行时间）
                        _left = max(_left, float(_m.get("eta", _m.get("delay", 0.0)) or 0.0))
                    except Exception:
                        pass
                if _ms:
                    _bc["timer"] = max(0.0, _left)
                else:
                    # v2.11.0：场上已经没有导弹 → 播报立即撤掉。
                    # 旧版让它按 11.5s 的延迟慢慢减，落地后"制导导弹来袭"还挂十几秒。
                    self.missile_broadcast = None
        except Exception:
            pass

    def _missile_acquire(self, m):
        """在落点周围 acquire_r 内重新索敌：先咬敌方玩家，再咬僵尸。

        v2.10.9：索敌必须按**这发导弹的投掷者**判阵营。
        旧版固定用 self.player（P1）的阵营 —— P2 打出的导弹会把 P2 自己当成
        "敌方玩家"锁上，P1 反而永远不被锁（用户报的"P2 导弹锁自己"）。
        """
        try:
            ax, ay = float(m.get("tx", 0.0)), float(m.get("ty", 0.0))
            r = max(120.0, float(m.get("acquire_r", 200.0) or 200.0))
            _owner = m.get("owner") or getattr(self, "player", None)
            _my_team = int(getattr(_owner, "team_id", 0) or 0)
            best, tgt = None, None
            for p in self.registered_players():
                if p is None or p is _owner or not getattr(p, "alive", True):
                    continue
                if getattr(p, "downed", False):
                    continue
                if int(getattr(p, "team_id", 0) or 0) == _my_team:
                    continue
                d = math.hypot(p.x - ax, p.y - ay)
                if d <= r and (best is None or d < best):
                    best, tgt = d, p
            if tgt is not None:
                return tgt
            for e in self.enemies:
                if not getattr(e, "alive", False):
                    continue
                d = math.hypot(e.x - ax, e.y - ay)
                if d <= r and (best is None or d < best):
                    best, tgt = d, e
            return tgt
        except Exception:
            return None

    # ================= v3.0.0 制导导弹：优先级索敌 / 集群炸点 / 有限转弯追踪 =================
    def _missile_owner_team(self, m):
        _owner = m.get("owner") or getattr(self, "player", None)
        return _owner, int(getattr(_owner, "team_id", 0) or 0)

    def _missile_enemy_players(self, m, ax, ay, radius):
        """半径内的敌方存活玩家（PvP 优先目标），按距离排序。"""
        _owner, _my_team = self._missile_owner_team(m)
        out = []
        try:
            for p in self.registered_players():
                if p is None or p is _owner or not getattr(p, "alive", True):
                    continue
                if getattr(p, "downed", False):
                    continue
                if int(getattr(p, "team_id", 0) or 0) == _my_team:
                    continue
                d = math.hypot(p.x - ax, p.y - ay)
                if d <= radius:
                    out.append((d, p))
        except Exception:
            pass
        out.sort(key=lambda t: t[0])
        return out

    def _missile_bosses(self, ax, ay, radius):
        """半径内的 Boss（第二优先），按距离排序。"""
        out = []
        try:
            for e in (getattr(self, "enemies", []) or []):
                if not getattr(e, "alive", False):
                    continue
                if not (getattr(e, "is_boss", False)
                        or getattr(e, "boss_key", None)
                        or getattr(e, "boss_id", None)):
                    continue
                d = math.hypot(e.x - ax, e.y - ay)
                if d <= radius:
                    out.append((d, e))
        except Exception:
            pass
        out.sort(key=lambda t: t[0])
        return out

    def _optimize_cluster_point(self, ax, ay, blast_r, scan_r=None):
        """集群炸点算法：在“瞄准点 + 最近若干僵尸位置”候选中，选覆盖僵尸最多的点。

        普通僵尸权重 1，精英 2，Boss 4；并对偏离原瞄准点加极小惩罚，
        避免为多打一只怪把炸点偏到天边。返回 (x, y, 加权命中数)。
        """
        scan_r = float(scan_r or max(blast_r * 1.8, 900.0))
        enemies = [e for e in (getattr(self, "enemies", []) or [])
                   if getattr(e, "alive", False)]
        near = []
        for e in enemies:
            d = math.hypot(e.x - ax, e.y - ay)
            if d <= scan_r:
                near.append((d, e))
        if not near:
            return float(ax), float(ay), 0
        near.sort(key=lambda t: t[0])
        candidates = [(float(ax), float(ay))]
        for _, e in near[:24]:
            candidates.append((float(e.x), float(e.y)))
        cover_r = max(blast_r * 0.92, 60.0)
        best = None  # (排序分=命中权重-偏离惩罚, 原始命中权重, cx, cy)
        for cx, cy in candidates:
            raw = 0.0
            for e in enemies:
                if math.hypot(e.x - cx, e.y - cy) <= cover_r:
                    if getattr(e, "is_boss", False):
                        raw += 4.0
                    elif getattr(e, "is_elite", False) or getattr(e, "elite", False):
                        raw += 2.0
                    else:
                        raw += 1.0
            penalty = math.hypot(cx - ax, cy - ay) / max(scan_r, 1.0) * 0.5
            rank = raw - penalty
            if best is None or rank > best[0]:
                best = (rank, raw, cx, cy)
        return best[2], best[3], int(best[1])

    def _missile_pick(self, m, ax, ay, radius):
        """目标优先级：敌方玩家 > Boss > 僵尸集群最优炸点 > 原瞄准点。

        返回 (kind, obj, x, y)；kind ∈ player/boss/cluster/point。
        """
        ps = self._missile_enemy_players(m, ax, ay, radius)
        if ps:
            _, p = ps[0]
            return "player", p, float(p.x), float(p.y)
        bs = self._missile_bosses(ax, ay, radius)
        if bs:
            _, e = bs[0]
            return "boss", e, float(e.x), float(e.y)
        br = float(m.get("impact_r", 200) or 200)
        cx, cy, score = self._optimize_cluster_point(ax, ay, br)
        if score > 0:
            return "cluster", None, cx, cy
        return "point", None, float(ax), float(ay)

    def _missile_lead_point(self, obj, m):
        """对移动目标做提前量预测（仅用于末段追踪）。

        v3.0.0 平衡：只做“半速、最多 0.42s”的有限预测，而不是满速 0.85s，
        让目标突然横向变向 / 冲刺时导弹会预测过头，留出闪避窗口。
        同时把目标瞬时速度写回 m["_tvx/_tvy"]，供近距硬机动脱锁判定。
        """
        try:
            now = time.time()
            # 注意不能用 `or obj.x`：上一帧坐标合法值可能就是 0.0，会被误判为缺失
            _px = m.get("tgt_px", None)
            _py = m.get("tgt_py", None)
            px = float(obj.x) if _px is None else float(_px)
            py = float(obj.y) if _py is None else float(_py)
            pt = float(m.get("tgt_pt", 0.0) or 0.0)
            vx = vy = 0.0
            if pt > 0.0:
                dtv = max(0.05, now - pt)
                vx = (float(obj.x) - px) / dtv
                vy = (float(obj.y) - py) / dtv
            m["_tvx"], m["_tvy"] = vx, vy
            m["tgt_px"], m["tgt_py"], m["tgt_pt"] = float(obj.x), float(obj.y), now
            dist = math.hypot(float(m.get("tx", 0)) - float(m["x"]),
                              float(m.get("ty", 0)) - float(m["y"]))
            lead = min(0.42, dist / max(300.0, float(m.get("speed", 980.0)))) * 0.55
            return float(obj.x) + vx * lead, float(obj.y) + vy * lead
        except Exception:
            m["_tvx"], m["_tvy"] = 0.0, 0.0
            return float(getattr(obj, "x", 0.0)), float(getattr(obj, "y", 0.0))

    def _missile_effective_radius(self, m):
        """这发导弹实际爆炸半径：追踪玩家/Boss 用更窄的直击半径，集群/空地用溅射半径。"""
        base = float(m.get("impact_r", 200) or 200)
        if m.get("is_nuke"):
            return base
        if m.get("target_kind") in ("player", "boss") and m.get("chase_r"):
            return min(base, float(m["chase_r"]))
        return base

    def _on_missile_terminated(self, m):
        """导弹终结（爆炸 / 被防空拦截 / 燃料耗尽）时才结算技能冷却。

        v3.0.0：冷却从爆炸后开始，而不是发射瞬间；被拦截也必须结算，
        否则这发导弹的技能会永远卡在“飞行中”。
        """
        try:
            if self._net_is_client():
                return
            owner = m.get("owner")
            cd = m.get("cd_after")
            if owner is not None and cd:
                from config import SkillType as _ST
                owner.active_skills[_ST.AIRSTRIKE] = float(cd)
        except Exception:
            pass

    def _missile_trail(self, m, dt):
        m["trail_t"] = float(m.get("trail_t", 0.0)) + dt
        if m["trail_t"] >= 0.045:
            m["trail_t"] = 0.0
            self.particles.spawn(m["x"], m["y"], FIRE_ORANGE, 2,
                                size_range=(2, 4), velocity_range=(-30, 30),
                                lifetime_range=(0.15, 0.35))
            self.particles.spawn(m["x"], m["y"] - 12, (120, 120, 130), 1,
                                 size_range=(4, 7), velocity_range=(-15, 15),
                                 lifetime_range=(0.4, 0.8))

    def _update_missiles(self, dt):
        if self._net_is_client():
            return   # 房客端只渲染主机下发的实体，不本地推进
        if not hasattr(self, "missiles") or not self.missiles:
            return
        for m in self.missiles[:]:
            try:
                self._update_one_missile(m, dt)
            except Exception:
                traceback.print_exc()
                self._on_missile_terminated(m)
                try:
                    self.missiles.remove(m)
                except Exception:
                    pass

    def _update_one_missile(self, m, dt):
        """单发制导导弹推进。

        阶段：
          lock  高空锁定/逼近（较长预警，锁定圈跟随目标，不显示爆炸范围）；
          dive  高速末段追踪：有限转弯率，可被横向急转（蛇形/三九机动）甩掉，
                有内部追击时间/高度预算，超时在当前位置自毁。
        目标优先级：敌方玩家 > Boss > 僵尸集群最优炸点。
        """
        if "phase" not in m:
            m["phase"] = "dive" if float(m.get("delay", 0) or 0) <= 0 else "lock"
        tgt = m.get("target")
        if tgt is not None and getattr(tgt, "alive", True):
            m["lock_x"], m["lock_y"] = float(tgt.x), float(tgt.y)

        # 周期索敌 / 集群炸点刷新
        m["reacquire_t"] = float(m.get("reacquire_t", 0.0)) + dt
        _refresh = 0.35 if m.get("phase") == "dive" else 0.5
        kind = m.get("target_kind", "point")
        sticky = (tgt is not None and getattr(tgt, "alive", False)
                  and kind in ("player", "boss"))
        if m["reacquire_t"] >= _refresh and not sticky:
            m["reacquire_t"] = 0.0
            ax, ay = float(m.get("tx", 0.0)), float(m.get("ty", 0.0))
            radius = max(float(m.get("acquire_r", 200.0) or 200.0),
                         float(m.get("impact_r", 200.0) or 200.0) * 0.9)
            k, o, x, y = self._missile_pick(m, ax, ay, radius)
            m["target_kind"] = k
            if k in ("player", "boss"):
                m["target"] = o
                m["lock_player"] = (k == "player")
                m["tx"], m["ty"] = x, y
            else:
                m["target"] = None
                m["lock_player"] = False
                if k == "cluster":
                    m["tx"], m["ty"] = x, y

        # ---------------- 高空锁定 / 逼近阶段 ----------------
        if m.get("phase") == "lock":
            m["delay"] = float(m.get("delay", 0.0) or 0.0) - dt
            # 追踪玩家/Boss 时，高空悬停点缓慢跟随目标（巡航速度 320 略快于步行），
            # 不会停在发射时的旧坐标；集群/空地弹仍打固定炸点。
            if tgt is not None and getattr(tgt, "alive", False) \
                    and kind in ("player", "boss"):
                m["tx"], m["ty"] = float(tgt.x), float(tgt.y)
            ax, ay = float(m.get("tx", 0.0)), float(m.get("ty", 0.0))
            hx, hy = ax, ay - 1100.0
            dx, dy = hx - float(m["x"]), hy - float(m["y"])
            d = math.hypot(dx, dy) or 1.0
            cs = float(m.get("cruise_speed", 320.0) or 320.0)
            step = min(d, cs * dt)
            m["x"] += dx / d * step
            m["y"] += dy / d * step
            m["ang"] = math.atan2(dy, dx)
            m["eta"] = max(0.0, float(m.get("delay", 0.0) or 0.0)) + 1.4
            if float(m["delay"]) <= 0.0:
                m["phase"] = "dive"
                m["chase_t"] = float(m.get("chase_max", 3.6) or 3.6)
                m["altitude"] = 1.0
                m["ang"] = math.atan2(ay - float(m["y"]), ax - float(m["x"]))
            self._missile_trail(m, dt)
            return

        # ---------------- 高速末段追踪阶段 ----------------
        m["chase_t"] = float(m.get("chase_t", 2.8) or 2.8) - dt
        _cmax = max(0.001, float(m.get("chase_max", 2.8) or 2.8))
        m["altitude"] = max(0.0, float(m["chase_t"]) / _cmax)

        tgt = m.get("target")
        aim_x, aim_y = float(m.get("tx", 0.0)), float(m.get("ty", 0.0))
        _tvx = _tvy = 0.0
        if tgt is not None and getattr(tgt, "alive", False) \
                and m.get("target_kind") in ("player", "boss"):
            aim_x, aim_y = self._missile_lead_point(tgt, m)
            _tvx = float(m.get("_tvx", 0.0) or 0.0)
            _tvy = float(m.get("_tvy", 0.0) or 0.0)
            m["tx"], m["ty"] = aim_x, aim_y

        # 近距硬机动脱锁（“三九机动”）：导弹贴脸（<280）且目标横向速度很高
        # （横向急转/冲刺，垂直于弹体航向分量 >200px/s）时，导弹短暂无法压弯，
        # 沿当前航向直线飞越，给玩家确定的闪避窗口。
        _overshoot = float(m.get("overshoot_t", 0.0) or 0.0)
        if tgt is not None and getattr(tgt, "alive", False) \
                and m.get("target_kind") in ("player", "boss"):
            _ddx = float(tgt.x) - float(m["x"])
            _ddy = float(tgt.y) - float(m["y"])
            _dd = math.hypot(_ddx, _ddy)
            _ux0, _uy0 = math.cos(float(m.get("ang", 0.0) or 0.0)), \
                math.sin(float(m.get("ang", 0.0) or 0.0))
            _perp = abs(_tvx * _uy0 - _tvy * _ux0)
            if _dd < 280.0 and _perp > 200.0:
                _overshoot = 0.5
        if _overshoot > 0.0:
            _overshoot = max(0.0, _overshoot - dt)
            m["overshoot_t"] = _overshoot
            # 沿当前航向直飞：目标点取正前方远处，使 desired≈当前航向、不转弯
            _ha = float(m.get("ang", 0.0) or 0.0)
            aim_x = float(m["x"]) + math.cos(_ha) * 1000.0
            aim_y = float(m["y"]) + math.sin(_ha) * 1000.0
        else:
            m["overshoot_t"] = 0.0

        # 有限转弯率：导弹速度快但不能瞬间掉头，横向急转可甩掉
        desired = math.atan2(aim_y - float(m["y"]), aim_x - float(m["x"]))
        _ang0 = m.get("ang")
        cur = float(desired if _ang0 is None else _ang0)
        da = (desired - cur + math.pi) % (2.0 * math.pi) - math.pi
        _turn_rate = float(m.get("turn_rate", 2.0) or 2.0)
        if _overshoot > 0.0:
            _turn_rate *= 0.12  # 脱锁飞越期间几乎不压弯
        turn = _turn_rate * dt
        cur += max(-turn, min(turn, da))
        m["ang"] = cur
        sp = float(m.get("speed", 980.0) or 980.0)
        m["x"] += math.cos(cur) * sp * dt
        m["y"] += math.sin(cur) * sp * dt
        m["eta"] = max(0.0, math.hypot(aim_x - float(m["x"]),
                                       aim_y - float(m["y"])) / sp)

        dist = math.hypot(aim_x - float(m["x"]), aim_y - float(m["y"]))
        ground = float(m["y"]) >= aim_y
        # 脱锁飞越时不做近距/地面引爆（否则会在玩家身旁提前炸），只等追击预算耗尽
        _hit_ground = (not _overshoot) and (dist <= 38.0 or ground)
        if _hit_ground or float(m["chase_t"]) <= 0.0:
            ix, iy = float(m["x"]), float(m["y"])
            _eff_r = self._missile_effective_radius(m)
            _blast_kw = {}
            if not m.get("is_nuke"):
                # 普通导弹：用 v3.0.0 收窄后的实际半径（与渲染圈/集群选点一致）。
                # 核弹不传 impact_r，沿用 _explode_airstrike 的地图比例上限逻辑。
                _blast_kw["impact_r"] = _eff_r
            self._explode_airstrike(ix, iy,
                                    m.get("effects", ["basic"]),
                                    m.get("is_nuke", False),
                                    owner=m.get("owner"), **_blast_kw)
            self._on_missile_terminated(m)
            try:
                self.missiles.remove(m)
            except Exception:
                pass
            return

        self._missile_trail(m, dt)

    def _explode_airstrike(self, x, y, effects=None, is_nuke=False, impact_r=None,
                           owner=None, damage_mult=1.0, sfx="auto"):
        """导弹/爆炸伤害结算 - 支持累加附魔效果（原空袭爆炸，v2.9.30 复用于制导导弹）
        effects: ["basic", "fire", "emp", "nuke"]
        is_nuke: 是否为超级核爆（范围/伤害大幅提升）
        owner: v2.10.7 真正投下这发导弹的玩家（P2 的导弹必须算 P2 的自伤与归属，
               旧版一律用 self.player，导致 P2 炸自己没伤害、P1 反而被扣血）
        """
        if owner is None:
            owner = getattr(self, "player", None)
        if effects is None:
            effects = ["basic"]
        has_fire = "fire" in effects or is_nuke
        has_emp = "emp" in effects or is_nuke
        has_nuke = "nuke" in effects or is_nuke

        # 空袭伤害/半径随技能等级缩放
        # v2.10.9：必须读**投掷者**的技能等级 —— P2 的导弹此前一直按 P1 的
        # 空袭等级结算伤害/半径（P1 没点空袭 → P2 的核弹只有兜底伤害）。
        _caster = owner if hasattr(owner, "skill_tree") else getattr(self, "player", None)
        airstrike_skill = _caster.skill_tree.get_skill(SkillType.AIRSTRIKE) if _caster else None
        if airstrike_skill and airstrike_skill.current_level > 0:
            as_damage = airstrike_skill.get_effective_damage()
            as_radius = airstrike_skill.get_effective_radius()
        else:
            as_damage = 400
            as_radius = 200
        # v2.9.32：制导导弹打击范围全面放大
        #  - 普通导弹：不再只有一小圈，约 780（+等级）
        #  - 核弹：覆盖半张地图（地图 14000 → 半径 6000）
        _map_size = float(getattr(getattr(self, "world", None), "LIMITED_SIZE", 14000) or 14000)
        if impact_r is not None and float(impact_r) > 0:
            # v2.9.34：伤害半径必须和玩家看到的落点圈/弹头参数完全一致
            explosion_radius = int(float(impact_r))
        elif has_nuke:
            # v2.22.10：只有核弹限制为「全图直径的 75%」（14000 图 → 半径 5250）。
            # 旧值半径 6000、外层视觉环到 1.8×≈10800，明显超出地图且极端卡顿。
            _nuke_r = int(max(as_radius * 2.2, min(6000.0, _map_size * 0.44)))
            explosion_radius = int(min(_nuke_r, self._map_blast_radius_cap()))
        else:
            # 其他爆炸物（空袭/制导导弹/手雷等）保持原有调参，不做全图封顶
            explosion_radius = int(max(as_radius * 2.2, 620.0 + 55.0 * float(as_radius) / 150.0))
        # v2.22.11：核弹伤害固定为 66666（用户指定的测试/终局级毁伤），
        # 不再随空袭技能等级缩放；普通空袭仍走技能伤害 ×1.0。
        if has_nuke:
            base_damage = 66666
        else:
            base_damage = int(as_damage * 1.0)
        # v3.0.0：集束炸弹的 6 枚小炸弹复用本函数，按系数压缩单发伤害，
        # 避免一次集束 = 6 发满额空袭（叠加后远超预期）。
        if damage_mult and damage_mult != 1.0:
            base_damage = max(1, int(base_damage * float(damage_mult)))
        shake_intensity = 90 if has_nuke else 30
        shake_duration = 2.4 if has_nuke else 1.0

        # v2.9.32 视觉：大火球 + 多层冲击波 + 蘑菇云都进 blast_fx 逐帧渲染
        try:
            if not hasattr(self, "blast_fx"):
                self.blast_fx = []
            if has_nuke:
                _blast_cap = self._map_blast_radius_cap()
                # v2.9.33：更慢更持久的大火球 + 5 层慢速冲击波 + 缓慢升起的蘑菇云
                self.blast_fx.append({"x": x, "y": y, "t": 0.0, "dur": 6.5,
                                      "r0": 60, "r1": min(explosion_radius * 0.5, _blast_cap), "kind": "fireball"})
                for _i, _k in enumerate((0.45, 0.7, 1.0, 1.35, 1.8)):
                    self.blast_fx.append({"x": x, "y": y, "t": -_i * 0.55,
                                          "dur": 3.4 + 0.7 * _i,
                                          "r0": 40, "r1": min(explosion_radius * _k, _blast_cap), "kind": "ring"})
                self.blast_fx.append({"x": x, "y": y, "t": 0.0, "dur": 8.0,
                                      "r0": 90, "r1": min(explosion_radius * 0.22, _blast_cap), "kind": "mushroom"})
                self.floating_texts.append(FloatingText(x, y - 60, "核爆！", color=(255, 140, 60), lifetime=4.0))
            else:
                self.blast_fx.append({"x": x, "y": y, "t": 0.0, "dur": 2.4,
                                      "r0": 30, "r1": explosion_radius * 0.5, "kind": "fireball"})
                self.blast_fx.append({"x": x, "y": y, "t": 0.0, "dur": 2.2,
                                      "r0": 30, "r1": explosion_radius * 0.9, "kind": "ring"})
            # 上限保护，避免叠加几十个后掉帧
            if len(self.blast_fx) > 30:
                del self.blast_fx[:len(self.blast_fx) - 30]
        except Exception:
            pass

        # v3.0.0：核弹/制导导弹使用专属音效（音频系统缺失时自动回退通用爆炸）
        try:
            if sfx == "auto":
                if has_nuke:
                    self.assets.play_sound("nuke_boom", 1.0)
                    # 核弹小曲持续约 12 秒（自适应音乐导演读取）
                    import time as _time
                    self._nuke_music_until = _time.time() + 12.0
                elif "nuke" in (effects or []):
                    self.assets.play_sound("nuke_boom", 0.9)
                else:
                    self.assets.play_sound("missile_boom", 0.85)
            elif sfx:
                self.assets.play_sound(sfx, 0.8)
        except Exception:
            if sfx == "auto":
                self.assets.play_sound("explosion")
        # v2.9.35：手机上核爆粒子砍半，把开销让给可读的画面与帧率
        _pf = 0.45 if getattr(self, "is_android", False) else 1.0
        _n = lambda v: max(6, int(v * _pf))
        # 核心爆炸粒子
        self.particles.spawn_explosion(x, y, ORANGE, _n(200 if has_nuke else 150))
        self.particles.spawn_explosion(x, y, RED, _n(150 if has_nuke else 100))
        self.particles.spawn_explosion(x, y, FIRE_YELLOW, _n(120 if has_nuke else 80))
        self.particles.spawn_explosion(x, y, WHITE, _n(100 if has_nuke else 50))
        if has_nuke:
            self.particles.spawn_explosion(x, y, PURPLE, _n(120))
            self.particles.spawn_explosion(x, y, (255, 255, 255), _n(200))
            # 核爆冲天蘑菇云（单独渲染：火球+烟柱+蘑菇帽）
            self._spawn_nuke_mushroom(x, y)
        self.camera.shake(shake_intensity, shake_duration)

        # 冲击波环
        ring_count = 16 if has_nuke else 8
        for i in range(ring_count):
            radius = 20 + i * (30 if has_nuke else 25)
            self.particles.spawn(x, y, WHITE, 1, (radius, radius), (0, 0), (0.2, 0.4))

        # 烟雾
        smoke_count = _n(60 if has_nuke else 30)
        for _ in range(smoke_count):
            angle = random.uniform(0, math.pi * 2)
            dist = random.uniform(20, explosion_radius * 0.7)
            sx = x + math.cos(angle) * dist
            sy = y + math.sin(angle) * dist
            if getattr(self, 'particles', None) is not None:
                    self.particles.spawn(sx, sy, SMOKE_GRAY, 1, (20, 40), (-3, 3), (2.0, 4.0))

        # 火焰粒子
        fire_count = _n(50 if has_nuke else 25)
        for _ in range(fire_count):
            angle = random.uniform(0, math.pi * 2)
            dist = random.uniform(10, explosion_radius * 0.5)
            fx = x + math.cos(angle) * dist
            fy = y + math.sin(angle) * dist
            if getattr(self, 'particles', None) is not None:
                    self.particles.spawn(fx, fy, FIRE_ORANGE, 1, (10, 25), (-4, 4), (1.0, 2.5))

        # 火花
        for _ in range(30):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(8, 25)
            sx = x + math.cos(angle) * random.uniform(0, 40)
            sy = y + math.sin(angle) * random.uniform(0, 40)
            self.particles.spawn(sx, sy, (255, 255, 200), 1, (4, 10), (-speed, speed), (0.3, 1.5))

        # v2.9.34：核爆留下持续「核辐射区域」，对僵尸与玩家同时生效
        if has_nuke:
            try:
                if not hasattr(self, "radiation_zones"):
                    self.radiation_zones = []
                self.radiation_zones.append({
                    "x": x, "y": y, "radius": explosion_radius * 0.75,
                    "timer": 20.0, "tick": 0.0,
                    # v2.11.0：自己的核弹辐射不挂自己
                    "owner": owner,
                })
                if len(self.radiation_zones) > 6:
                    del self.radiation_zones[:-6]
            except Exception:
                pass

        # 燃烧区域（fire 效果）
        if has_fire:
            if not hasattr(self, 'fire_zones'):
                self.fire_zones = []
            fire_radius = 150 if has_nuke else 100
            self.fire_zones.append({
                "x": x, "y": y, "radius": fire_radius,
                "timer": 10.0 if has_nuke else 6.0, "damage_timer": 0.0,
            })
            self.floating_texts.append(FloatingText(x, y - 30, "燃烧区域!", color=FIRE_ORANGE, lifetime=1.5))

        # v2.9.34：爆炸范围内**所有僵尸**都吃伤害（不再因为墙体/遮挡直接免伤）。
        # 衰减改为 70% 线性（边缘仍有 30% 基础伤害），核弹完全无视掩体。
        _world = getattr(self, "world", None)
        for enemy in self.enemies:
            if not getattr(enemy, "alive", False):
                continue
            dist = math.hypot(enemy.x - x, enemy.y - y)
            # v2.10.9：按「体型半球」判定 —— 旧版只比较中心点，圈边缘的
            # 僵尸/残缺体有一半身子在火球里却一点伤害都不吃。
            if dist <= explosion_radius + float(getattr(enemy, "size", 16) or 16):
                _cover_mul = 1.0
                if _world is not None and not has_nuke:
                    try:
                        if not _world.has_line_of_sight(x, y, enemy.x, enemy.y):
                            _cover_mul = 0.75
                    except Exception:
                        _cover_mul = 1.0
                _falloff = max(0.30, 1.0 - 0.70 * (dist / max(1.0, explosion_radius)))
                damage = base_damage * _falloff * _cover_mul
                if dist > 0:
                    push_force = 200 if has_nuke else 100
                    push_x = (enemy.x - x) / dist * push_force
                    push_y = (enemy.y - y) / dist * push_force
                    enemy.x += push_x
                    enemy.y += push_y
                    enemy.knockdown(1.2 if has_nuke else 0.8)
                enemy.take_damage(damage)
                self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, damage, is_crit=True))
                # 燃烧DOT
                if has_fire:
                    enemy.apply_buff(BuffType.BURN, duration=5.0)
                # EMP眩晕
                if has_emp:
                    enemy.apply_buff(BuffType.STUN, duration=4.0 if has_nuke else 2.0)
                if not enemy.alive:
                    self._on_enemy_death(enemy)

        # v2.9.32 爆炸清场：范围内的掩体被摧毁（核弹连实体墙一起铲平）
        try:
            if _world is not None:
                _clear_r = explosion_radius * (0.9 if has_nuke else 0.6)
                self._last_cleared_covers = _world.destroy_obstacles_in_radius(
                    x, y, _clear_r, keep_solid=not has_nuke)
        except Exception:
            pass

        # v2.9.12：空袭/手雷爆炸对敌方玩家同样生效（含燃烧/EMP 状态）
        # v2.9.32：墙后玩家只吃 35%，不再完全免疫
        try:
            self.apply_area_damage(
                x, y, explosion_radius, base_damage, "explosion", owner,
                players_only=True, scale_by_dist=True,
                status_kind=("burn" if has_fire else ("stun" if has_emp else None)),
                status_duration=(5.0 if has_fire else (4.0 if has_nuke else 2.0)),
                cover_scale=(1.0 if has_nuke else 0.35), cover_from=(x, y),
                # v2.10.8：自己的技能不伤自己 —— 技能爆炸只结算敌方目标。
                # （v2.10.7 曾让施法者吃满额自伤，实战里等于"放技能自杀"，已回退）
                include_owner=False)
        except Exception:
            pass

        # v3.0.0：爆炸同时波及停放中的载具（玩家自己的车按同队规则跳过，
        # PvP 敌方玩家的导弹/空袭可摧毁我方停放车）。
        try:
            self._damage_parked_vehicles_near(
                x, y, explosion_radius, base_damage, owner=owner,
                enemy_world=False, damage_type="explosion")
        except Exception:
            pass

        # 核爆：对玩家也有轻微自伤（远处），增加真实感
        if has_nuke:
            for _p in self._alive_players():
                pdist = math.hypot(_p.x - x, _p.y - y)
                if _p is owner:
                    continue      # v2.10.8：自己的核爆不再伤到自己
                if pdist < explosion_radius * 0.5:
                    _p.take_damage(20)  # 对他人仍保留轻微波及

        # v2.22.11：冲击波伤害与爆炸一致（默认 ratio=1.0、不封顶）。
        # 这里再显式挂一道，保证核弹即使在 apply_area_damage 玩家结算提前异常时也有波；
        # 同一爆炸同帧的重复波由 _spawn_damage_shockwave 的去重键合并，不会打两次。
        if has_nuke:
            try:
                self._spawn_damage_shockwave(
                    x, y, explosion_radius, base_damage, owner=owner,
                    include_owner=False)
            except Exception:
                pass

    def _spawn_nuke_mushroom(self, x, y):
        """核爆冲天蘑菇云单独渲染：底部火球 + 冲天烟柱 + 顶部蘑菇帽"""
        import math as _m
        _pf = 0.45 if getattr(self, "is_android", False) else 1.0
        _n = lambda v: max(6, int(v * _pf))
        # 底部核心火球（更亮更白）
        self.particles.spawn_explosion(x, y, (255, 240, 200), _n(180))
        self.particles.spawn_explosion(x, y, (255, 200, 100), _n(120))
        self.particles.spawn_explosion(x, y, (255, 120, 40), _n(80))
        # 冲天烟柱（从地面高速上升，形成粗柱）
        for _ in range(_n(110)):
            px = x + random.uniform(-26, 26)
            py = y + random.uniform(-12, 8)
            self.particles.spawn(px, py, (95, 90, 95), 1,
                                 (28, 55), (random.uniform(-3, 3), -random.uniform(15, 24)), (2.5, 4.2))
        # 顶部蘑菇帽（水平扩散的烟，顶部翻卷）
        for _ in range(_n(120)):
            ang = random.uniform(0, _m.pi * 2)
            r = random.uniform(25, 125)
            capx = x + _m.cos(ang) * r
            capy = y - random.uniform(80, 150)
            self.particles.spawn(capx, capy, (130, 122, 115), 1,
                                 (26, 50), (_m.cos(ang) * random.uniform(4, 10), random.uniform(-4, 3)), (2.2, 3.8))
        # 顶部火红内焰（蘑菇帽下方）
        for _ in range(_n(50)):
            px = x + random.uniform(-42, 42)
            py = y - random.uniform(60, 105)
            self.particles.spawn(px, py, (255, 160, 70), 1,
                                 (20, 42), (random.uniform(-2, 2), -random.uniform(7, 14)), (1.6, 2.8))
        # 二次冲击烟圈（蘑菇云底部环形烟）
        for _ in range(_n(40)):
            ang = random.uniform(0, _m.pi * 2)
            r = random.uniform(20, 90)
            self.particles.spawn(x + _m.cos(ang) * r, y + _m.sin(ang) * r, (110, 105, 100), 1,
                                 (24, 44), (_m.cos(ang) * 4, _m.sin(ang) * 4 - 2), (2.0, 3.2))

    def _update_gravity_orbs(self, dt):
        """v2.20.0 引力小球：飞行 → 碰任何实体/掩体/到射程极限 → 炸开成黑洞

        旧版黑洞是"落点直接生成静态黑洞"（玩家看不到任何弹体）。新版小球是
        可见的飞行实体，命中即爆，射程极限也爆 —— 盲甩也能在远处开洞。
        """
        if self._net_is_client():
            return
        if not hasattr(self, "gravity_orbs"):
            self.gravity_orbs = []
        for orb in self.gravity_orbs[:]:
            _px, _py = orb["x"], orb["y"]
            _vx, _vy = float(orb["vx"]), float(orb["vy"])
            orb["x"] += _vx * dt
            orb["y"] += _vy * dt
            orb["travel"] += math.hypot(_vx, _vy) * dt
            orb["life"] = float(orb.get("life", 0.0)) + dt
            try:
                self.particles.spawn(orb["x"], orb["y"], PURPLE, 2,
                                     (-1.5, 1.5), (-1.5, 1.5), (0.22, 0.5))
            except Exception:
                pass
            _hit = False
            # 1) 僵尸
            for _e in getattr(self, "enemies", [])[:]:
                if not getattr(_e, "alive", False):
                    continue
                if math.hypot(_e.x - orb["x"], _e.y - orb["y"]) <= float(getattr(_e, "size", 16) or 16) + 10:
                    _hit = True
                    break
            # 2) 敌阵营玩家
            if not _hit:
                for _p in self.pvp_targets(orb.get("owner") or self.player):
                    if math.hypot(_p.x - orb["x"], _p.y - orb["y"]) <= 22:
                        _hit = True
                        break
            # 3) 机动支援士兵（dict 单位）
            if not _hit:
                for _s in (getattr(self, "support_units", None) or []):
                    try:
                        if math.hypot(_s.get("x", 0) - orb["x"], _s.get("y", 0) - orb["y"]) <= 18:
                            _hit = True
                            break
                    except Exception:
                        continue
            # 4) 掩体/墙体（扫掠判定，避免高速穿墙）
            if not _hit:
                try:
                    _w = getattr(self, "world", None)
                    if _w is not None and not _w.has_line_of_sight(_px, _py, orb["x"], orb["y"]):
                        _hit = True
                except Exception:
                    pass
            if _hit or orb["travel"] >= float(orb.get("max_travel", 400)) or orb["life"] > 4.0:
                try:
                    self.gravity_orbs.remove(orb)
                except ValueError:
                    pass
                self._spawn_black_hole(orb["x"], orb["y"],
                                       orb.get("radius"), orb.get("damage"),
                                       orb.get("is_max"), owner=orb.get("owner"))

    def _update_black_holes(self, dt):
        """更新黑洞效果（v2.20.0：引力更"重"，玩家/支援兵同样被牵拉）"""
        if self._net_is_client():
            # 房客端黑洞由主机快照覆盖，本地不再推进（否则会二次牵引镜像僵尸）
            return
        if not hasattr(self, 'black_holes'):
            self.black_holes = []
        for bh in self.black_holes[:]:
            bh["timer"] -= dt
            bh["age"] = float(bh.get("age", 0.0)) + dt
            bh["spin"] = float(bh.get("spin", 0.0)) + dt * 2.2
            _r = float(bh.get("radius", 150))
            _out = max(0.0, 1.0 - bh["age"] / 0.35)   # 生成前一瞬的"吸入"缓动
            _mul = (1.0 - _out * 0.6)
            # 吸引敌人（越靠近越沉，边缘 240px/s → 核心 640px/s）
            for enemy in self.enemies:
                dist = math.hypot(enemy.x - bh["x"], enemy.y - bh["y"])
                if 20 < dist < _r:
                    _near = 1.0 - min(1.0, dist / max(1.0, _r))
                    _spd = (240.0 + 400.0 * _near) * _mul
                    enemy.x += (bh["x"] - enemy.x) / dist * _spd * dt
                    enemy.y += (bh["y"] - enemy.y) / dist * _spd * dt
                if dist < 30:
                    enemy.take_damage(bh.get("damage", 30) * dt)
                    if not enemy.alive:
                        self._on_enemy_death(enemy)
            # v2.9.12：黑洞对敌方玩家同样有持续伤害与牵引
            try:
                _bh_owner = bh.get("owner") or getattr(self, "player", None)
                self.apply_area_damage(bh["x"], bh["y"], 30,
                                       bh.get("damage", 30) * dt, "magic",
                                       _bh_owner, players_only=True,
                                       damage_numbers=False,
                                       include_owner=False)
                for _p in self.pvp_targets(_bh_owner):
                    _d = math.hypot(_p.x - bh["x"], _p.y - bh["y"])
                    if 20 < _d < _r:
                        _near = 1.0 - min(1.0, _d / max(1.0, _r))
                        _spd = (220.0 + 360.0 * _near) * _mul
                        _p.x += (bh["x"] - _p.x) / _d * _spd * dt
                        _p.y += (bh["y"] - _p.y) / _d * _spd * dt
            except Exception:
                pass
            # 支援士兵（dict 单位）也被吸入
            try:
                for _s in (getattr(self, "support_units", None) or []):
                    if not _s.get("alive", True):
                        continue
                    _d = math.hypot(_s.get("x", 0) - bh["x"], _s.get("y", 0) - bh["y"])
                    if 20 < _d < _r:
                        _near = 1.0 - min(1.0, _d / max(1.0, _r))
                        _spd = (180.0 + 300.0 * _near) * _mul
                        _s["x"] = _s.get("x", 0) + (bh["x"] - _s.get("x", 0)) / _d * _spd * dt
                        _s["y"] = _s.get("y", 0) + (bh["y"] - _s.get("y", 0)) / _d * _spd * dt
            except Exception:
                pass
            # 视觉效果（粒子数随半径缩放，避免大黑洞每帧刷屏）
            _n = 5 if _r < 240 else 8
            self.particles.spawn(bh["x"], bh["y"], PURPLE, _n, (2, 6), (-2, 2), (0.3, 0.7))
            if bh["timer"] <= 0:
                self.particles.spawn_explosion(bh["x"], bh["y"], PURPLE, 30)
                self.black_holes.remove(bh)

    def _update_medic_pods(self, dt):
        if self._net_is_client():
            return   # v2.15.4：房客端只渲染主机下发的实体，不本地推进

        """v2.14.0 战地生命舱；v2.22.8 改为可自动跟随的治疗机器人：
        优先奔赴倒地队友，到位后由统一救援流程累积进度把人救起；
        无倒地者时跟随/靠近受伤队友并持续范围治疗。"""
        if not hasattr(self, 'medic_pods'):
            self.medic_pods = []
        import pygame as _pg
        for pod in self.medic_pods[:]:
            pod.setdefault("robot", True)
            pod["heal_timer"] = pod.get("heal_timer", 0.0) - dt
            _radius = float(pod.get("radius", 100))
            _team = pod.get("team")
            if _team is None:
                _owner0 = pod.get("owner")
                _team = int(getattr(_owner0, "team_id", 0) or 0)
            else:
                _team = int(_team or 0)

            # ---- 目标选择：倒地队友优先，其次受伤队友，最后跟随 owner/最近队友 ----
            _owner = pod.get("owner")
            # v2.22.8：宿主（召唤者）血量危险时，机器人先贴身保宿主，不丢下他去远处救人；
            # 宿主健康（>=45%）时才主动追踪倒地队友。宿主自己倒地时不受此限制（仍去救他）。
            _owner_danger = False
            try:
                if _owner is not None and getattr(_owner, "alive", True) \
                        and not getattr(_owner, "downed", False):
                    _omax = max(1.0, float(getattr(_owner, "max_hp", 100) or 100))
                    _owner_danger = (float(getattr(_owner, "hp", _omax)) / _omax) < 0.45
            except Exception:
                _owner_danger = False

            _down = None
            _bd = 1e18
            for _p in self._all_players():
                if _p is None or getattr(_p, "permanently_dead", False):
                    continue
                if int(getattr(_p, "team_id", 0) or 0) != _team:
                    continue
                if getattr(_p, "downed", False):
                    _d = math.hypot(_p.x - pod["x"], _p.y - pod["y"])
                    if _d < _bd:
                        _bd, _down = _d, _p
            # 宿主残血且站立：暂缓奔赴远处倒地者，先回到宿主身边
            if _owner_danger:
                _down = None
            _follow = None
            if _down is None:
                _wf, _wd = None, 1e18
                for _p in self._alive_players():
                    if int(getattr(_p, "team_id", 0) or 0) != _team:
                        continue
                    if float(getattr(_p, "hp", 0)) < float(getattr(_p, "max_hp", 100)) * 0.995:
                        _d = math.hypot(_p.x - pod["x"], _p.y - pod["y"])
                        if _d < _wd:
                            _wd, _wf = _d, _p
                _follow = _wf
                if _owner_danger and _owner is not None and getattr(_owner, "alive", True):
                    _follow = _owner
                elif _follow is None:
                    if _owner is not None and getattr(_owner, "alive", True) and not getattr(_owner, "downed", False):
                        _follow = _owner
                    else:
                        _best = 1e18
                        for _p in self._alive_players():
                            if int(getattr(_p, "team_id", 0) or 0) != _team:
                                continue
                            _d = math.hypot(_p.x - pod["x"], _p.y - pod["y"])
                            if _d < _best:
                                _best, _follow = _d, _p
            _target = _down if _down is not None else _follow
            _rescue_range = 56.0
            _move_speed = 235.0   # v2.22.8：移速加快（原 150），更快赶到倒地队友身边
            _moving = False
            _rescuing = False
            if _target is not None:
                _tx, _ty = float(_target.x), float(_target.y)
                _dd = math.hypot(_tx - pod["x"], _ty - pod["y"])
                _stop = _rescue_range if _down is not None else 52.0
                if _down is not None and _dd <= _rescue_range:
                    _rescuing = True
                    pod["mode"] = "rescue"
                    # 救援进度统一由 _update_rescue 累积（避免双份/被每帧清零），
                    # 这里只负责到位与表现。
                elif _dd > _stop:
                    _ux = (_tx - pod["x"]) / max(1e-6, _dd)
                    _uy = (_ty - pod["y"]) / max(1e-6, _dd)
                    _step = _move_speed * dt
                    _nx, _ny = pod["x"] + _ux * _step, pod["y"] + _uy * _step
                    try:
                        _rx = _pg.Rect(_nx - 12, pod["y"] - 12, 24, 24)
                        _ry = _pg.Rect(pod["x"] - 12, _ny - 12, 24, 24)
                        if self.world is None or not self.world.check_collision(_rx):
                            pod["x"] = _nx
                        if self.world is None or not self.world.check_collision(_ry):
                            pod["y"] = _ny
                    except Exception:
                        pod["x"], pod["y"] = _nx, _ny
                    pod["face"] = 1 if _ux >= 0 else -1
                    _moving = True
                    pod["mode"] = "rescue" if _down is not None else "follow"
            pod["moving"] = _moving
            pod["rescuing"] = _rescuing
            # 救援中不消耗持续时间，避免救到一半机器人消失
            if not _rescuing:
                pod["timer"] -= dt

            _radius = float(pod.get("radius", 100))
            # 每帧刷新范围减伤标记（离开力场 0.35 秒后失效）
            for _p in self._alive_players():
                if math.hypot(_p.x - pod["x"], _p.y - pod["y"]) <= _radius:
                    _p.medic_cover_timer = 0.35
                    _p.medic_cover_mult = min(0.82, 1.0 - float(pod.get("dr", 0.0)))
            if pod["heal_timer"] <= 0:
                pod["heal_timer"] = 1.0
                for _p in self._alive_players():
                    if math.hypot(_p.x - pod["x"], _p.y - pod["y"]) > _radius:
                        continue
                    _amt = max(2, int(float(getattr(_p, 'max_hp', 100)) * float(pod.get("heal_pct", 0.03))))
                    _p.heal(_amt)
                    if pod.get("purify"):
                        for _bt in ("BLEED", "POISON"):
                            try:
                                _p.buff_manager.remove_buff(getattr(BuffType, _bt))
                            except Exception:
                                pass
                    if pod.get("cleanse_all"):
                        _p.buff_manager.clear_debuffs()
                    self.floating_texts.append(FloatingText(
                        _p.x, _p.y - 40, "+%d" % _amt, color=GREEN, lifetime=0.5))
                    # Lv5：首次濒死拉回 45% 最大生命（每个生命舱一次）
                    if int(pod.get("level", 1)) >= 5 and not pod.get("save_used", False):
                        if 0 < float(getattr(_p, 'hp', 0)) <= float(getattr(_p, 'max_hp', 100)) * 0.18:
                            _p.heal(int(float(getattr(_p, 'max_hp', 100)) * 0.45))
                            _p.invincible_timer = max(float(getattr(_p, 'invincible_timer', 0.0)), 1.2)
                            pod["save_used"] = True
                            self.floating_texts.append(FloatingText(
                                _p.x, _p.y - 58, "生命之泉·回响！", color=(120, 255, 170), lifetime=1.8))
            if _rescuing:
                self.particles.spawn(pod["x"], pod["y"] - 6, GREEN, 2, (3, 6), (-1, 1), (0.4, 0.8))
            else:
                self.particles.spawn(pod["x"], pod["y"], GREEN, 3, (2, 4), (-1, 1), (0.5, 1.0))
            if pod["timer"] <= 0:
                self.medic_pods.remove(pod)

    def _update_grenades(self, dt):
        """更新飞行中的投掷物"""
        if not hasattr(self, 'grenades_in_flight'):
            self.grenades_in_flight = []
        for g in self.grenades_in_flight[:]:
            if g.get("_mirror"):
                continue      # v2.20.0：房客端镜像手雷只渲染，不本地结算
            g["x"] += g["vx"] * dt
            g["y"] += g["vy"] * dt
            g["timer"] -= dt
            # 拖尾粒子
            if g["type"] == "incendiary":
                self.particles.spawn(g["x"], g["y"], FIRE_ORANGE, 1, (4, 8), (-2, 2), (0.3, 0.6))
            elif g["type"] == "smoke":
                self.particles.spawn(g["x"], g["y"], SMOKE_GRAY, 1, (5, 10), (-2, 2), (0.5, 1.0))
            elif g["type"] == "emp":
                self.particles.spawn(g["x"], g["y"], CYAN, 1, (4, 8), (-2, 2), (0.3, 0.6))
            else:
                self.particles.spawn(g["x"], g["y"], ORANGE, 1, (3, 6), (-2, 2), (0.3, 0.6))

            if g["timer"] <= 0:
                self._detonate_grenade(g)
                self.grenades_in_flight.remove(g)

    def _detonate_grenade(self, g):
        """投掷物爆炸效果"""
        x, y = g["x"], g["y"]
        gtype = g["type"]
        effects = g.get("effects", [gtype])  # 兼容旧格式
        _owner = g.get("owner") or getattr(self, "player", None)
        has_nuke = "nuke" in effects
        has_fire = "fire" in effects or has_nuke
        has_frost = "frost" in effects or has_nuke
        has_poison = "poison" in effects or has_nuke
        # v2.9.35：补上缺失的 has_emp —— 旧版这里 NameError 被 except 吞掉，
        # 导致所有技能手雷的 PvP 结算从未执行（对敌方玩家永远 0 伤害）。
        has_emp = "emp" in effects or has_nuke

        if gtype == "incendiary":
            # 燃烧弹：大范围持续燃烧区域
            self.assets.play_sound("fire_explosion")
            self.camera.shake(15, 0.8)
            # 初始爆炸
            self.particles.spawn_explosion(x, y, FIRE_ORANGE, 80)
            self.particles.spawn_explosion(x, y, FIRE_YELLOW, 60)
            # 创建持续燃烧区域
            if not hasattr(self, 'fire_zones'):
                self.fire_zones = []
            self.fire_zones.append({
                "x": x, "y": y, "radius": 120,
                "timer": 8.0, "damage_timer": 0.0,
                "owner": _owner,
            })
            self.floating_texts.append(FloatingText(x, y - 30, "燃烧区域!", color=FIRE_ORANGE, lifetime=2.0))

        elif gtype == "smoke":
            # 烟雾弹：大范围烟雾，减速致盲
            self.assets.play_sound("smoke_pop")
            if not hasattr(self, 'smoke_zones'):
                self.smoke_zones = []
            self.smoke_zones.append({
                "x": x, "y": y, "radius": 150,
                "timer": 10.0, "damage_timer": 0.0,
            })
            # 大量烟雾粒子
            for _ in range(60):
                angle = random.uniform(0, math.pi * 2)
                dist = random.uniform(0, 100)
                sx = x + math.cos(angle) * dist
                sy = y + math.sin(angle) * dist
                if getattr(self, 'particles', None) is not None:
                    self.particles.spawn(sx, sy, SMOKE_GRAY, 1, (15, 30), (-3, 3), (3.0, 6.0))
            self.floating_texts.append(FloatingText(x, y - 30, "烟雾弹!", color=SMOKE_GRAY, lifetime=2.0))

        elif gtype == "cluster":
            # 集束炸弹：爆炸后分裂多枚小炸弹
            self.assets.play_sound("explosion")
            self.camera.shake(20, 1.0)
            self.particles.spawn_explosion(x, y, ORANGE, 100)
            self.particles.spawn_explosion(x, y, RED, 80)
            # 分裂6枚小炸弹（v3.0.0：单发伤害×0.5、半径收窄，避免6发满额空袭叠加）
            for i in range(6):
                angle = (i / 6) * math.pi * 2
                bx = x + math.cos(angle) * 80
                by = y + math.sin(angle) * 80
                self._explode_airstrike(bx, by, owner=_owner,
                                        impact_r=170, damage_mult=0.5,
                                        sfx="explosion_small")
            self.floating_texts.append(FloatingText(x, y - 30, "集束爆炸!", color=ORANGE, lifetime=2.0))

        elif gtype == "mine":
            # v2.17.0：地雷不是「爆炸弹」，落地是就地埋设
            try:
                self.deploy_mine(_owner, x, y)
                self.assets.play_sound("pickup_grenade")
            except Exception:
                pass
            self.floating_texts.append(FloatingText(
                x, y - 26, "地雷已布设", color=(190, 210, 170), lifetime=1.6))
            return

        elif gtype == "emp":
            # EMP脉冲：范围眩晕+破盾
            self.assets.play_sound("emp_pulse")
            self.camera.shake(10, 0.5)
            # 电磁脉冲环
            for i in range(8):
                radius = 20 + i * 25
                alpha = int(180 - i * 20)
                self.particles.spawn(x, y, CYAN, 1, (radius, radius), (0, 0), (0.3, 0.5))
            # 范围效果
            for enemy in self.enemies:
                dist = math.hypot(enemy.x - x, enemy.y - y)
                if dist < 180:
                    # 眩晕（Boss有抗性，apply_buff内部处理）
                    enemy.apply_buff(BuffType.STUN, duration=3.0)
                    enemy.take_damage(50)
                    self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, 50, color=CYAN))
            # v2.9.23：EMP 同样作用于敌方玩家（眩晕 + 伤害）
            try:
                self.apply_area_damage(x, y, 180, 50, "magic",
                                       _owner,
                                       players_only=True, scale_by_dist=True,
                                       stun=3.0, include_owner=False)
            except Exception:
                pass
            self.floating_texts.append(FloatingText(x, y - 30, "EMP脉冲!", color=CYAN, lifetime=2.0))

        elif gtype in ("frag", "frag_fire", "frag_frost", "frag_poison", "frag_nuke"):
            # 技能手雷：根据附魔类型有不同效果，伤害/半径随技能等级缩放
            # v2.9.35：按投掷者（owner）的技能等级算伤害/半径，P2 的手雷
            # 不再套用 P1 的手雷等级
            _gsrc = _owner if hasattr(_owner, "skill_tree") else self.player
            grenade_skill = _gsrc.skill_tree.get_skill(SkillType.GRENADE) if _gsrc else None
            if grenade_skill and grenade_skill.current_level > 0:
                scaled_damage = grenade_skill.get_effective_damage()
                scaled_radius = grenade_skill.get_effective_radius()
            else:
                scaled_damage = 300
                scaled_radius = 150      # v2.9.44：无技能兜底半径同步下调（旧 200）
            explosion_radius = int(scaled_radius * 1.5 if has_nuke else scaled_radius)
            base_damage = int(scaled_damage * 1.6 if has_nuke else scaled_damage)
            # v2.5.0 燃烧弹机制：直接爆炸伤害低（转地面持续高伤，"踩上才持续受高伤"）
            if gtype in ("incendiary", "frag_fire"):
                base_damage = max(30, int(base_damage * 0.22))
            
            self.assets.play_sound("explosion")
            self.particles.spawn_explosion(x, y, ORANGE, 120)
            self.particles.spawn_explosion(x, y, RED, 80)
            self.particles.spawn_explosion(x, y, FIRE_YELLOW, 60)
            if has_nuke:
                self.particles.spawn_explosion(x, y, WHITE, 150)
                self.particles.spawn_explosion(x, y, PURPLE, 100)
            self.camera.shake(50 if has_nuke else 35, 1.2 if has_nuke else 1.0)
            
            # 冲击波环
            ring_count = 12 if has_nuke else 8
            for i in range(ring_count):
                radius = 20 + i * 25
                alpha = int(220 - i * 18)
                self.particles.spawn(x, y, WHITE, 1, (radius, radius), (0, 0), (0.2, 0.4))
            
            # 烟雾
            for _ in range(40 if has_nuke else 25):
                angle = random.uniform(0, math.pi * 2)
                dist = random.uniform(10, explosion_radius * 0.6)
                self.particles.spawn(x + math.cos(angle) * dist, y + math.sin(angle) * dist,
                    SMOKE_GRAY, 1, (15, 30), (-2, 2), (1.0, 2.5))
            
            # 火焰
            for _ in range(30 if has_nuke else 20):
                angle = random.uniform(0, math.pi * 2)
                dist = random.uniform(5, explosion_radius * 0.4)
                self.particles.spawn(x + math.cos(angle) * dist, y + math.sin(angle) * dist,
                    FIRE_ORANGE, 1, (8, 20), (-3, 3), (0.4, 1.5))
            
            # 范围伤害（v2.9.31：爆炸射线判定，掩体后不吃伤害）
            _world = getattr(self, "world", None)
            for enemy in self.enemies:
                if not getattr(enemy, "alive", False):
                    continue
                dist = math.hypot(enemy.x - x, enemy.y - y)
                # v2.10.9：+体型半球，圈边缘的目标也要算进伤害
                if dist < explosion_radius + float(getattr(enemy, "size", 16) or 16):
                    # v2.9.34：爆炸是球形冲击，不再做视线遮挡；范围内一律结算，
                    # 仅保留边缘最低 35% 伤害（避免"站在圈里却完全没事"）。
                    damage = base_damage * max(0.35, 1.0 - 0.65 * (dist / explosion_radius))
                    if dist > 0:
                        push = 180 if has_nuke else 120
                        enemy.x += (enemy.x - x) / dist * push
                        enemy.y += (enemy.y - y) / dist * push
                    enemy.knockdown(0.8 if has_nuke else 0.5)
                    enemy.take_damage(damage)
                    self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, damage, damage_type="explosion"))
                    
                    # 附魔效果
                    if has_fire:
                        enemy.apply_buff(BuffType.BURN, duration=5.0)
                    if has_frost:
                        enemy.apply_buff(BuffType.SLOW, duration=3.0)
                    if has_poison:
                        enemy.apply_buff(BuffType.POISON, duration=5.0)
                    
                    if not enemy.alive:
                        self._on_enemy_death(enemy)
            
            # v2.9.23：技能手雷此前只遍历 self.enemies → 对敌方玩家完全无效。
            # 统一走 apply_area_damage（含独立 PvP 倍率与抗性系数）。
            try:
                # v2.9.31：对玩家倍率单独压低（旧版手雷可一颗秒满血玩家）
                self.apply_area_damage(
                    x, y, explosion_radius, base_damage * 0.55, "explosion",
                    _owner, players_only=True,
                    scale_by_dist=True,
                    # v2.10.8：自己的手雷不炸自己（对敌仍按 55% 压低）
                    include_owner=False,
                    status_kind=("burn" if has_fire else ("stun" if has_emp else None)),
                    status_duration=(5.0 if has_fire else 3.0))
            except Exception as _e:
                # v2.9.35：不再静默吞掉，否则「手雷打不到 PvP 玩家」无从排查
                try:
                    logger.log_exception(_e)
                except Exception:
                    pass

            # 燃烧附魔：创建持续燃烧区域
            if has_fire:
                if not hasattr(self, 'fire_zones'):
                    self.fire_zones = []
                self.fire_zones.append({
                    "x": x, "y": y, "radius": 120 if has_nuke else 80,
                    "timer": 8.0 if has_nuke else 5.0, "damage_timer": 0.0,
                    "owner": _owner,
                })
            
            # 冰霜附魔：创建减速区域
            if has_frost:
                if not hasattr(self, 'smoke_zones'):
                    self.smoke_zones = []
                self.smoke_zones.append({
                    "x": x, "y": y, "radius": 150 if has_nuke else 100,
                    "timer": 6.0 if has_nuke else 4.0, "damage_timer": 0.0,
                })
            
            # 显示附魔名称
            enchant_names = {
                "frag": "手雷爆炸!",
                "frag_fire": "燃烧手雷!",
                "frag_frost": "冰霜手雷!",
                "frag_poison": "剧毒手雷!",
                "frag_nuke": "核弹爆炸!!!",
            }
            enchant_colors = {
                "frag": ORANGE,
                "frag_fire": FIRE_ORANGE,
                "frag_frost": CYAN,
                "frag_poison": POISON_GREEN,
                "frag_nuke": PURPLE,
            }
            self.floating_texts.append(FloatingText(x, y - 30, enchant_names.get(gtype, "手雷爆炸!"), 
                                                     color=enchant_colors.get(gtype, ORANGE), lifetime=2.0))

    def _update_enemy_throwables(self, dt):
        """更新怪物投掷物"""
        if not hasattr(self, 'enemy_throwables'):
            self.enemy_throwables = []
        for g in self.enemy_throwables[:]:
            # v2.5.2 投掷物固定沿发射时预测方向直线飞行（着落点=预测玩家轨迹，不再实时追踪）
            g["x"] += g["vx"] * dt
            g["y"] += g["vy"] * dt
            g["timer"] -= dt
            # 抛物线高度计算
            progress = 1 - max(0, g["timer"]) / max(0.1, g["timer"] + dt)
            g["height"] = math.sin(progress * math.pi) * 40
            
            # 拖尾粒子
            if g["type"] == "fire":
                self.particles.spawn(g["x"], g["y"], FIRE_ORANGE, 1, (4, 8), (-2, 2), (0.3, 0.6))
            elif g["type"] == "acid":
                self.particles.spawn(g["x"], g["y"], POISON_GREEN, 1, (4, 8), (-2, 2), (0.3, 0.6))
            elif g["type"] == "curse":
                self.particles.spawn(g["x"], g["y"], PURPLE, 1, (4, 8), (-2, 2), (0.3, 0.6))
            else:
                self.particles.spawn(g["x"], g["y"], GRAY, 1, (3, 6), (-2, 2), (0.3, 0.6))
            
            # 检测命中玩家（P1/P2 双判定，判定范围加大，保证能砸中移动中的玩家）
            hit = False
            for _p in self._alive_players():
                if math.hypot(g["x"] - _p.x, g["y"] - _p.y) < 40:
                    self._detonate_enemy_throwable(g)
                    hit = True
                    break
            if hit:
                self.enemy_throwables.remove(g)
                continue
            
            if g["timer"] <= 0:
                self._detonate_enemy_throwable(g)
                self.enemy_throwables.remove(g)

    def _detonate_enemy_throwable(self, g):
        """怪物投掷物爆炸效果
        投掷僵尸的投掷物属于僵尸阵营：对玩家造成伤害，不对僵尸造成伤害
        """
        x, y = g["x"], g["y"]
        gtype = g["type"]
        damage = g["damage"]

        if gtype == "fire":
            # 燃烧瓶：小范围燃烧区域
            self.assets.play_sound("fire_explosion")
            self.camera.shake(8, 0.5)
            self.particles.spawn_explosion(x, y, FIRE_ORANGE, 40)
            if not hasattr(self, 'fire_zones'):
                self.fire_zones = []
            self.fire_zones.append({
                "x": x, "y": y, "radius": 80,
                "timer": 5.0, "damage_timer": 0.0,
                "from_enemy": True,
            })
            # 直接伤害玩家（P1/P2 双判定）
            for _p in self._alive_players():
                if math.hypot(x - _p.x, y - _p.y) < 90:
                    _p.take_damage(int(damage * 0.5), damage_type="fire")
                    _p.buff_manager.add_buff(BuffType.BURN, duration=3.0)

        elif gtype == "acid":
            # 酸液瓶：腐蚀+持续伤害
            self.assets.play_sound("poison_splash")
            self.particles.spawn_explosion(x, y, POISON_GREEN, 50)
            for _p in self._alive_players():
                if math.hypot(x - _p.x, y - _p.y) < 80:
                    _p.take_damage(int(damage), damage_type="melee")
                    _p.buff_manager.add_buff(BuffType.CORROSION, duration=5.0)
                    _p.buff_manager.add_buff(BuffType.POISON, duration=4.0)

        elif gtype == "curse":
            # 诅咒瓶：多种debuff
            self.assets.play_sound("curse_cast")
            self.particles.spawn_explosion(x, y, PURPLE, 40)
            for _p in self._alive_players():
                if math.hypot(x - _p.x, y - _p.y) < 80:
                    _p.take_damage(int(damage * 0.7), damage_type="magic")
                    _p.buff_manager.add_buff(BuffType.CURSE, duration=6.0)
                    _p.buff_manager.add_buff(BuffType.WEAKEN, duration=5.0)

        else:  # rock
            # 石块：物理伤害+眩晕
            self.assets.play_sound("rock_impact")
            self.camera.shake(10, 0.6)
            if self.camera2:
                self.camera2.shake(10, 0.6)
            self.particles.spawn_explosion(x, y, GRAY, 30)
            for _p in self._alive_players():
                if math.hypot(x - _p.x, y - _p.y) < 60:
                    _p.take_damage(int(damage), damage_type="melee")
                    if random.random() < 0.4:
                        _p.buff_manager.add_buff(BuffType.STUN, duration=1.0)

    def _proj_intercept_consume(self, proj):
        """子弹打爆追踪弹/投掷物时，是否耗尽穿透而销毁。

        v2.22.8：此前拦截 Boss 追踪弹/投掷物一律直接移除子弹，穿透词条完全失效。
        现在把"打爆一个飞行物"视作一次命中：pierce 还有剩余就继续飞（返回 False），
        耗尽才销毁（返回 True）。
        """
        try:
            _p = int(getattr(proj, 'pierce', 1) or 1)
        except Exception:
            _p = 1
        if _p > 1:
            try:
                proj.pierce = _p - 1
            except Exception:
                pass
            return False
        return True

    def _bullet_intercept_throwable(self, proj):
        """v2.22.8：任何实体投掷物都能被子弹主动打爆。

        覆盖：玩家手雷/燃烧/烟雾/EMP、敌方石块/火瓶/酸液/诅咒、冰霜僵尸冷罐。
        用子弹本帧扫掠线段（prev→current）与投掷物圆做相交，避免高速弹穿透。
        命中即引爆并由调用方销毁子弹（投掷物视为硬障碍，不消耗穿透次数）。
        返回 True 表示本帧子弹已被投掷物拦下。
        """
        try:
            if getattr(proj, 'is_laser', False):
                return False
            x0 = float(getattr(proj, 'prev_x', proj.x))
            y0 = float(getattr(proj, 'prev_y', proj.y))
            x1 = float(proj.x)
            y1 = float(proj.y)
            _dx = x1 - x0
            _dy = y1 - y0
            _l2 = _dx * _dx + _dy * _dy

            def _seg_hits(cx, cy, r):
                if _l2 <= 1e-6:
                    return math.hypot(cx - x1, cy - y1) <= r
                _t = ((cx - x0) * _dx + (cy - y0) * _dy) / _l2
                _t = 0.0 if _t < 0.0 else (1.0 if _t > 1.0 else _t)
                _px = x0 + _t * _dx
                _py = y0 + _t * _dy
                return math.hypot(cx - _px, cy - _py) <= r

            _hit_r = 15.0 + max(0.0, float(getattr(proj, 'size', 4) or 4) * 0.5)

            # 1) 玩家投掷物（手雷/燃烧/烟雾/EMP…）
            for g in list(getattr(self, 'grenades_in_flight', []) or []):
                try:
                    if g.get("_mirror"):
                        continue
                    if _seg_hits(float(g.get("x", 0)), float(g.get("y", 0)), _hit_r):
                        self._detonate_grenade(g)
                        try:
                            self.grenades_in_flight.remove(g)
                        except ValueError:
                            pass
                        return True
                except Exception:
                    continue

            # 2) 敌方投掷物（石块/火瓶/酸液/诅咒）
            for g in list(getattr(self, 'enemy_throwables', []) or []):
                try:
                    if _seg_hits(float(g.get("x", 0)), float(g.get("y", 0)), _hit_r):
                        self._detonate_enemy_throwable(g)
                        try:
                            self.enemy_throwables.remove(g)
                        except ValueError:
                            pass
                        return True
                except Exception:
                    continue

            # 3) 冰霜僵尸冷罐：在空中被打爆，原地生成冰冻区
            for c in list(getattr(self, 'frost_cans', []) or []):
                try:
                    if _seg_hits(float(c.get("x", 0)), float(c.get("y", 0)), _hit_r):
                        if not hasattr(self, 'frost_zones'):
                            self.frost_zones = []
                        self.frost_zones.append({
                            "x": float(c.get("x", 0)), "y": float(c.get("y", 0)),
                            "radius": float(c.get("radius", 64.0)),
                            "duration": float(c.get("duration", 3.0)),
                            "timer": 0.0, "applied": {},
                        })
                        try:
                            self.particles.spawn_explosion(
                                c.get("x", 0), c.get("y", 0), (150, 220, 255), 14)
                        except Exception:
                            pass
                        try:
                            self.frost_cans.remove(c)
                        except ValueError:
                            pass
                        return True
                except Exception:
                    continue
        except Exception:
            return False
        return False

    def _spawn_horde_rewards(self):
        """尸潮过后根据规模刷新奖励"""
        scale = getattr(self.horde_manager, 'current_scale', 1)
        horde_count = getattr(self.horde_manager, 'horde_count', 0)
        
        # 奖励数量和类型根据规模、时间、难度综合计算
        base_count = {1: 1, 2: 2, 3: 3, 4: 4}.get(scale, 1)
        # 时间系数：每存活5分钟，奖励+1（上限+2）
        time_bonus = min(2, int(self.horde_manager.total_time / 300))
        # 难度系数：困难+1，地狱+1（限制奖励泛滥）
        diff_bonus = {"困难": 1, "地狱": 1, "hard": 1, "hell": 1}.get(self.config.difficulty, 0)
        reward_count = min(3, base_count + time_bonus // 2 + diff_bonus)
        
        # 奖励生成中心：优先使用 boss 死亡位置，否则使用玩家位置
        _boss_pos = getattr(self, 'last_boss_death_pos', None)
        center_x, center_y = _boss_pos if _boss_pos else (self.player.x, self.player.y)
        
        for i in range(reward_count):
            # 在中心附近随机位置生成
            angle = random.uniform(0, math.pi * 2)
            dist = random.uniform(80, 200)
            rx = center_x + math.cos(angle) * dist
            ry = center_y + math.sin(angle) * dist
            
            # 奖励类型选择：根据规模和运气
            luck = self.rune_manager.get_bonus("drop_rate_mult") if hasattr(self, 'rune_manager') else 0
            chest_chance = 0.22 + min(0.18, self.horde_manager.total_time / 900) + diff_bonus * 0.06 + luck * 0.08
            golden_chance = 0.04 + min(0.08, self.horde_manager.total_time / 1500) + luck * 0.04
            rune_chance = 0.13 + luck * 0.08
            mystery_chance = 0.07
            
            roll = random.random()
            if scale >= 4 and roll < golden_chance:
                item_type = ItemType.GOLDEN_CHEST  # 巨型尸潮有概率出黄金宝箱
            elif scale >= 3 and roll < chest_chance + golden_chance:
                item_type = ItemType.TREASURE_CHEST
            elif roll < chest_chance + rune_chance:
                item_type = ItemType.RUNE
            elif roll < chest_chance + rune_chance + mystery_chance:
                item_type = ItemType.MYSTERY_BOX
            else:
                # 武器箱或道具
                if random.random() < 0.55:
                    item_type = ItemType.WEAPON_BOX
                else:
                    item_type = random.choice([
                        ItemType.HEALTH_PACK, ItemType.AMMO_BOX, ItemType.DAMAGE_BOOST,
                        ItemType.SPEED_BOOST, ItemType.SHIELD_REPAIR, ItemType.BUFF_CHARM
                    ])
            
            self.world.items.append(SpecialItem(rx, ry, item_type))
        
        # 显示奖励提示
        scale_names = {1: "小型", 2: "中型", 3: "大型", 4: "巨型"}
        self.floating_texts.append(FloatingText(
            self.player.x, self.player.y - 60,
            f"{scale_names.get(scale, '')}尸潮击退! 奖励已刷新",
            color=GOLD, lifetime=3.0
        ))
        self.assets.play_sound("level_up")

    def _update_fire_zones(self, dt):
        """更新燃烧区域"""
        if not hasattr(self, 'fire_zones'):
            self.fire_zones = []
        for zone in self.fire_zones[:]:
            zone["timer"] = zone.get("timer", 0.0) - dt
            # v2.8.1 兜底：历史存档/部分创建点可能缺 damage_timer，用 get 防御
            zone["damage_timer"] = zone.get("damage_timer", 0.0) - dt
            # 持续火焰粒子
            if random.random() < 0.5:
                angle = random.uniform(0, math.pi * 2)
                dist = random.uniform(0, zone["radius"])
                fx = zone["x"] + math.cos(angle) * dist
                fy = zone["y"] + math.sin(angle) * dist
                if getattr(self, 'particles', None) is not None:
                    self.particles.spawn(fx, fy, FIRE_ORANGE, 1, (8, 16), (-3, 3), (0.8, 1.5))
                if getattr(self, 'particles', None) is not None:
                    self.particles.spawn(fx, fy, FIRE_YELLOW, 1, (5, 10), (-2, 2), (0.5, 1.0))
            # 伤害（v2.5.0：踩上持续高伤害——区域内单位每 0.5s 高额伤害）
            if zone["damage_timer"] <= 0:
                zone["damage_timer"] = 0.5
                for enemy in self.enemies:
                    dist = math.hypot(enemy.x - zone["x"], enemy.y - zone["y"])
                    if dist < zone["radius"] + float(getattr(enemy, "size", 16) or 16):
                        enemy.take_damage(35)
                        enemy.apply_buff(BuffType.BURN, duration=3.0)
                # 玩家也会被烧（敌方火区对玩家造成伤害，P1/P2 双判定）
                _zown = zone.get("owner")
                for _p in self._alive_players():
                    # v2.9.35：玩家自己的燃烧弹不烧自己，但可以烧到对面玩家
                    if _zown is not None and _p is _zown:
                        continue
                    pdist = math.hypot(_p.x - zone["x"], _p.y - zone["y"])
                    if pdist < zone["radius"] + float(getattr(_p, "size", 20) or 20):
                        _p.take_damage(12, damage_type="fire")
            if zone["timer"] <= 0:
                self.fire_zones.remove(zone)

    def _update_smoke_zones(self, dt):
        """更新烟雾区域"""
        if not hasattr(self, 'smoke_zones'):
            self.smoke_zones = []
        for zone in self.smoke_zones[:]:
            zone["timer"] = zone.get("timer", 0.0) - dt
            # v2.8.1 兜底：历史存档/部分创建点可能缺 damage_timer，用 get 防御
            zone["damage_timer"] = zone.get("damage_timer", 0.0) - dt
            # 持续烟雾粒子
            if random.random() < 0.3:
                angle = random.uniform(0, math.pi * 2)
                dist = random.uniform(0, zone["radius"])
                sx = zone["x"] + math.cos(angle) * dist
                sy = zone["y"] + math.sin(angle) * dist
                if getattr(self, 'particles', None) is not None:
                    self.particles.spawn(sx, sy, SMOKE_GRAY, 1, (10, 20), (-2, 2), (2.0, 4.0))
            # v2.9.34：烟雾不再提供减速（减速改由冰霜僵尸的冷罐区域提供）
            if zone["timer"] <= 0:
                self.smoke_zones.remove(zone)

    def is_in_smoke(self, x, y, pad=0.0):
        """v2.9.34：坐标是否处在任一有效烟雾区域内（用于隐藏实体/僵尸丢失目标）。"""
        try:
            for z in (getattr(self, 'smoke_zones', None) or []):
                if float(z.get('timer', 0.0)) <= 0:
                    continue
                _r = float(z.get('radius', 0.0)) + float(pad)
                if (x - z['x']) ** 2 + (y - z['y']) ** 2 <= _r * _r:
                    return True
        except Exception:
            pass
        return False

    def _update_radiation_zones(self, dt):
        """v2.9.34：核辐射区域推进（对僵尸与玩家都施加 RADIATION）。"""
        _zs = getattr(self, "radiation_zones", None) or []
        for z in _zs[:]:
            z["timer"] = float(z.get("timer", 0.0)) - dt
            z["tick"] = float(z.get("tick", 0.0)) - dt
            if z["timer"] <= 0:
                try:
                    _zs.remove(z)
                except ValueError:
                    pass
                continue
            if z["tick"] > 0:
                continue
            z["tick"] = 0.5
            _r = float(z.get("radius", 0.0))
            _r2 = _r * _r
            for e in getattr(self, "enemies", []):
                if not getattr(e, "alive", False):
                    continue
                if (e.x - z["x"]) ** 2 + (e.y - z["y"]) ** 2 <= _r2:
                    try:
                        e.apply_buff(BuffType.RADIATION, duration=2.2)
                    except Exception:
                        pass
            try:
                _pls = self.registered_players()
            except Exception:
                _pls = [getattr(self, "player", None)]
            _zown = z.get("owner")
            for p in _pls:
                if p is None or not getattr(p, "alive", True):
                    continue
                if _zown is not None and p is _zown:
                    continue  # 自己的核辐射不挂自己
                if (p.x - z["x"]) ** 2 + (p.y - z["y"]) ** 2 <= _r2:
                    try:
                        p.buff_manager.add_buff(BuffType.RADIATION, duration=2.2)
                    except Exception:
                        pass
        self.radiation_zones = _zs

    def _update_buff_visuals(self, dt):
        """更新玩家和敌人的buff视觉粒子效果"""
        if not self.config.render_buff_effects:
            return
        from buff import BUFF_CONFIGS
        # 玩家buff
        self._spawn_buff_particles(self.player, dt, BUFF_CONFIGS)
        # 敌人buff
        for enemy in self.enemies:
            if enemy.alive and hasattr(enemy, 'buff_manager'):
                self._spawn_buff_particles(enemy, dt, BUFF_CONFIGS)

    def _spawn_buff_particles(self, entity, dt, buff_configs):
        """为实体的活跃buff生成视觉粒子
        两种模式:
        - splatter(喷溅型): 粒子从身体向外飞溅，受重力下落，如流血
        - attached(附着型): 粒子附着在身体表面，轻微上升或静止，如燃烧/冻结/中毒
        """
        if not hasattr(entity, 'buff_manager') or not entity.buff_manager.buffs:
            return
        # 实体尺寸（用于附着粒子的分布范围）
        ent_size = getattr(entity, 'size', 14)
        ent_radius = ent_size
        ent_height = ent_size * 2

        for buff_type, buff_data in entity.buff_manager.buffs.items():
            config = buff_configs.get(buff_type, {})
            fx_color = config.get("fx_particle")
            if not fx_color:
                continue
            fx_rate = config.get("fx_rate", 0.2)
            fx_count = config.get("fx_count", 1)
            fx_size = config.get("fx_size", (4, 8))
            fx_mode = config.get("fx_mode", "attached")
            fx_second = config.get("fx_second_color")
            fx_attached_lift = config.get("fx_attached_lift", False)

            # 按概率生成粒子
            if random.random() >= fx_rate * dt * 60:
                continue

            for _ in range(fx_count):
                if fx_mode == "splatter":
                    # ===== 喷溅型：从身体中心向外飞溅 =====
                    offset_x = random.uniform(-ent_radius * 0.3, ent_radius * 0.3)
                    offset_y = random.uniform(-ent_height * 0.3, ent_height * 0.1)
                    px = entity.x + offset_x
                    py = entity.y + offset_y
                    # 随机方向向外飞溅，速度中等
                    angle = random.uniform(0, math.pi * 2)
                    speed = random.uniform(25, 70)
                    vx = math.cos(angle) * speed
                    vy = math.sin(angle) * speed - random.uniform(10, 30)  # 略微向上初速度
                    lifetime = random.uniform(0.3, 0.8)
                    size = random.randint(*fx_size)
                    self.particles.spawn_particle(px, py, vx, vy, fx_color, lifetime, size)
                    # 喷溅型偶尔有小血滴
                    if fx_second and random.random() < 0.4:
                        self.particles.spawn_particle(px, py, vx * 0.6, vy * 0.6, fx_second,
                                            random.uniform(0.2, 0.5), size // 2)

                else:  # attached 附着型
                    # ===== 附着型：在身体表面生成，不远离 =====
                    # 在身体轮廓范围内随机位置
                    offset_x = random.uniform(-ent_radius * 0.8, ent_radius * 0.8)
                    offset_y = random.uniform(-ent_height * 0.7, ent_height * 0.1)
                    px = entity.x + offset_x
                    py = entity.y + offset_y
                    # 水平速度极小，保持在身体附近
                    vx = random.uniform(-4, 4)
                    if fx_attached_lift:
                        # 火焰/毒泡：轻微上升，抵消部分重力形成飘动效果
                        vy = random.uniform(-14, -6)
                    else:
                        # 冰霜/骨屑：几乎静止，轻微飘动
                        vy = random.uniform(-3, 2)
                    lifetime = random.uniform(0.15, 0.45)  # 短寿命，不远离身体
                    size = random.randint(*fx_size)
                    self.particles.spawn_particle(px, py, vx, vy, fx_color, lifetime, size)
                    # 附着型的第二颜色（如火焰的黄色内核）
                    if fx_second and random.random() < 0.6:
                        self.particles.spawn_particle(px, py, vx * 0.5, vy * 0.8, fx_second,
                                            random.uniform(0.1, 0.3), max(1, size // 2))

    def _update_scythe_sweep(self, weapon, dt, player=None):
        """死神镰刀换弹期间：玩家周围形成大圆形横扫区域，持续伤害 + 环形刀光特效"""
        if player is None:
            player = self.player
        if not player or not player.alive:
            return
        r = getattr(weapon, "sweep_radius", 210)
        dps = getattr(weapon, "sweep_damage", 85)
        dps *= (player.damage_multiplier *
                player.buff_manager.get_damage_mult() *
                getattr(player, 'damage_mult', 1.0))
        # 圆形横扫：对范围内所有敌人持续伤害
        for e in list(self.enemies):
            if not getattr(e, "alive", True):
                continue
            dx, dy = e.x - player.x, e.y - player.y
            if math.hypot(dx, dy) <= r:
                e.take_damage(dps * dt, damage_type="aoe")
        # 视觉特效
        self._sweep_fx_timer = getattr(self, "_sweep_fx_timer", 0.0) - dt
        if self._sweep_fx_timer <= 0:
            self._sweep_fx_timer = 0.09
            self.sweep_rings.append({
                "x": player.x, "y": player.y,
                "r": r * 0.25, "max_r": r, "color": (175, 60, 220),
                "width": max(4, int(r * 0.05)), "life": 0.38, "max_life": 0.38,
            })
        self._sweep_arc_timer = getattr(self, "_sweep_arc_timer", 0.0) - dt
        if self._sweep_arc_timer <= 0:
            self._sweep_arc_timer = 0.22
            import random as _r
            ang = _r.uniform(0, math.pi * 2)
            self.slash_arcs.append(SlashArc(
                player.x, player.y, ang, r,
                (180, 60, 220), lifetime=0.4, kind="scythe",
                start_radius=r * 0.55, end_angle_offset=2.9))
        self._sweep_sound_timer = getattr(self, "_sweep_sound_timer", 0.0) - dt
        if self._sweep_sound_timer <= 0:
            self._sweep_sound_timer = 0.42
            self.assets.play_sound_random(["melee_swing", "shoot_pistol"])

    def _check_combos(self):
        """检查组合技（多个技能达到等级后触发），解锁时给被动加成并实时弹出"""
        try:
            unlocked = self.records.get_combo_unlocked()
            p = self.player
            for cname, cfg in COMBO_SKILLS.items():
                if cname in unlocked:
                    continue
                ok = True
                for st_name, min_lvl in cfg["require"].items():
                    st = getattr(SkillType, st_name, None)
                    if st is None:
                        ok = False
                        break
                    sk = p.skill_tree.get_skill(st)
                    if not sk or sk.current_level < min_lvl:
                        ok = False
                        break
                if ok:
                    self.records.unlock_combo(cname)
                    for k, v in cfg["bonus"].items():
                        if k == "damage":
                            p.damage_multiplier += v
                        elif k == "fire_rate":
                            p.fire_rate_mult = getattr(p, 'fire_rate_mult', 1.0) + v
                        elif k == "reduce":
                            p.dmg_reduce = min(0.5, getattr(p, 'dmg_reduce', 0) + v)
                    self.ach_toast_queue.append({"key": "combo", "desc": f"组合技解锁: {cname}", "timer": 3.5})
                    self.floating_texts.append(FloatingText(p.x, p.y - 60, f"组合技! {cname}", color=PURPLE, lifetime=2.0))
        except Exception:
            pass

    def _enemy_coin_reward(self, enemy):
        # 基础金币（按敌人类别）
        if getattr(enemy, 'is_boss', False):
            base = 100
        else:
            et = getattr(enemy, 'enemy_type', None)
            name = getattr(et, 'name', str(et)).upper()
            elite_types = {"ZOMBIE_TANK", "ZOMBIE_BERSERKER", "ZOMBIE_RANGED", "ZOMBIE_EXPLODER",
                           "ZOMBIE_PHANTOM", "ZOMBIE_HEALER", "ZOMBIE_SHIELD", "ZOMBIE_SPLITTER",
                           "ZOMBIE_WRAITH", "ZOMBIE_THROWER", "ZOMBIE_WANG", "BOSS_WANG"}
            if name in elite_types:
                base = random.randint(6, 12)
            else:
                base = random.randint(1, 4)
        # 金币结算根据难度进行加成（难度越高金币越多，鼓励挑战高难度）
        try:
            diff_cfg = DIFFICULTY_CONFIG.get(self.config.difficulty, {})
            mult = diff_cfg.get("enemy_hp_mult", 1.0)
        except Exception:
            mult = 1.0
        return max(1, int(base * mult))

    def _apply_kill_cd_slash(self):
        """v2.1.8：击杀冷却削减（P1/P2 都生效）
        - 死亡轮回（SCYTHE_DANCE）：每击杀一个敌人，当前死亡轮回冷却缩短 1%（满级 2%）
        - 死亡咏唱（KILL_CD_SLASH）：每击杀一个敌人，所有冷却中技能冷却缩短
          2%/3%/4.5%（v2.22.9 平衡，原 3%/5%/7%），并回复少量生命
        """
        try:
            _alive = getattr(self, '_alive_players', None)
            if _alive is not None:
                _players = _alive()
            else:
                _players = [self.player]
                if getattr(self, 'player2', None) is not None:
                    _players.append(self.player2)
            for _p in _players:
                if _p is None:
                    continue
                _st = getattr(_p, 'skill_tree', None)
                if _st is None:
                    continue
                _acs = getattr(_p, 'active_skills', {})
                _scy = _st.get_skill(SkillType.SCYTHE_DANCE)
                if _scy is not None and _scy.current_level > 0:
                    _cd_scy = _acs.get(SkillType.SCYTHE_DANCE, 0.0)
                    if _cd_scy > 0:
                        _cut = 0.01 if _scy.current_level < 5 else 0.02
                        _acs[SkillType.SCYTHE_DANCE] = max(0.0, _cd_scy * (1.0 - _cut))
                # v2.22.9 平衡：击杀冷却缩减 -2%/3%/4.5%（原 3/5/7%，尸潮下近乎无 CD），
                # 回血砍到 0.6%/1.0%/1.6% 最大生命（原 2/3/5%，高频击杀回血过量）；
                # 每层 +4%/5%/6% 攻速保留（最多 10 层，持续 6 秒）。
                _kcs = _st.get_skill(SkillType.KILL_CD_SLASH)
                if _kcs is not None and _kcs.current_level > 0:
                    _klv = max(1, min(3, int(_kcs.current_level)))
                    _cut = {1: 0.02, 2: 0.03, 3: 0.045}[_klv]
                    for _k in list(_acs.keys()):
                        _acs[_k] = max(0.0, _acs[_k] * (1.0 - _cut))
                    if getattr(_p, 'alive', False):
                        try:
                            _stacks = min(10, int(getattr(_p, 'kcs_stacks', 0)) + 1)
                            _p.kcs_stacks = _stacks
                            _p.kcs_stack_timer = 6.0
                            _p.heal(int(getattr(_p, 'max_hp', 100) * {1: 0.006, 2: 0.010, 3: 0.016}[_klv]))
                            _per = {1: 0.04, 2: 0.05, 3: 0.06}[_klv]
                            _p.buff_manager.add_buff(BuffType.HASTE, duration=6.0)
                            _hb = _p.buff_manager.get_buff(BuffType.HASTE)
                            if _hb:
                                _hb.value = 1.0 + _per * _stacks
                        except Exception:
                            pass
        except Exception:
            pass

    def _on_enemy_death(self, enemy):
        if getattr(enemy, '_death_processed', False):
            return
        enemy._death_processed = True
        # v2.22.11 实操教程：统计有效击杀（使徒沉睡不算）
        if getattr(self, "tutorial_active", False) and not getattr(enemy, "is_apostle", False):
            try:
                self.tutorial_kills = int(getattr(self, "tutorial_kills", 0)) + 1
            except Exception:
                pass
        # v2.22.7-internal5：伪神使徒不可击杀，血量归 0 仅暂时沉睡，
        # 不发经验/掉落、不移除，由 mix_falsegod 定时复苏。
        if getattr(enemy, "is_apostle", False):
            if not getattr(enemy, "apostle_sleeping", False):
                try:
                    from zombie_pkg.mix_falsegod import _sleep_apostle
                    _sleep_apostle(self, enemy)
                except Exception:
                    try:
                        enemy.apostle_sleeping = True
                        enemy.alive = True
                        enemy.hp = 0.0
                    except Exception:
                        pass
            return
        # v2.9.46 狂暴：Lv3+ 击杀回血（由 _skill_berserk 写入比率）
        try:
            if float(getattr(self, 'berserk_lifesteal', 0.0) or 0.0) > 0 and \
                    getattr(self.player, 'alive', False):
                self.player.heal(int(getattr(self.player, 'max_hp', 100) *
                                    float(self.berserk_lifesteal)))
        except Exception:
            pass
        # v2.2.0 争分夺秒：击杀加时（按敌人类型）；v2.2.3 加时直观反馈
        try:
            _hm = getattr(self, 'horde_manager', None)
            if _hm is not None and hasattr(_hm, 'race_kill_bonus_for'):
                _gain = _hm.race_kill_bonus_for(enemy)
                if _gain > 0:
                    # v2.4.0 争分夺秒分阵营：PvP 时加时计入击杀者阵营，合作/单人走全局计时
                    if getattr(self.config, 'pvp_enabled', False) and getattr(self, 'team_race', None):
                        self._team_race_add_time(getattr(enemy, '_last_hit_team', 0), _gain)
                    else:
                        _hm.add_race_time(_gain)
                    self.race_last_gain = getattr(self, 'race_last_gain', 0) + _gain
                    self.race_gain_timer = 1.4
                    # 击杀位置也飘字反馈（双人各自可见）
                    try:
                        self.floating_texts.append(FloatingText(
                            enemy.x, enemy.y - 60, f"+{_gain:.0f}秒", color=GOLD, lifetime=1.4))
                    except Exception:
                        pass
        except Exception:
            pass
        # v2.1.8：击杀冷却削减
        self._apply_kill_cd_slash()
        # 记录击杀
        # Mod 敌人死亡钩子
        try:
            trigger_hook(HOOK_ENEMY_DEATH, enemy, self.player)
        except Exception:
            pass
        if self.session:
            self.session.add_kill(enemy.enemy_type)
        # 击杀金币奖励（积分另一形式，跨局即时累加）
        coin_reward = self._enemy_coin_reward(enemy)
        if coin_reward > 0:
            try:
                self.records.add_coins(coin_reward)
                self.session_coins_earned = getattr(self, 'session_coins_earned', 0) + coin_reward
                self.floating_texts.append(FloatingText(
                    enemy.x, enemy.y - 40, f"+{coin_reward}金币", color=GOLD, lifetime=1.2))
            except Exception:
                pass
        # 击败王某标记（解锁死神镰刀购买）
        _et = getattr(enemy, 'enemy_type', None)
        if _et is not None and getattr(_et, 'name', '').upper() in ('ZOMBIE_WANG', 'BOSS_WANG'):
            try:
                self.records.mark_wang_defeated()
                self._unlock_achievement("wang_slayer")
                # 图鉴解锁王某
                try:
                    _cu = codex_unlock_manager.unlock_monster("BOSS_WANG")
                    if _cu:
                        self._codex_unlock_toast(_cu, "王某")
                except Exception:
                    pass
                self.floating_texts.append(FloatingText(
                    enemy.x, enemy.y - 60, "击败王某! 解锁死神镰刀", color=(180, 60, 220), lifetime=3.0))
            except Exception:
                pass
        # 播放击杀音效
        if getattr(enemy, "is_boss", False):
            self.assets.play_sound("boss_death")
            self.last_boss_death_pos = (enemy.x, enemy.y)
            # 击杀Boss获得宝箱奖励（奖励随难度与游戏时间变化）
            self._grant_boss_chest(enemy)
        else:
            self.assets.play_sound_random(["zombie_death", "zombie_groan"])
        self.particles.spawn_blood(enemy.x, enemy.y, 15)
        self.particles.spawn_explosion(enemy.x, enemy.y, enemy.color, 10)
        self.particles.spawn_death_aura(enemy.x, enemy.y, enemy.color)

        # 分裂者分裂+溅射
        if getattr(enemy, "is_splitter", False) and enemy.split_count < 1:
            enemy.split_count += 1
            # 分裂溅射伤害
            splash_r = 80
            self._damage_players_near(enemy.x, enemy.y, splash_r, 15, dtype="aoe")  # 溅射伤害（P1/P2）
            self.particles.spawn_explosion(enemy.x, enemy.y, BLOOD_RED, 25)
            for _ in range(2):
                offset_x = random.uniform(-20, 20)
                offset_y = random.uniform(-20, 20)
                small_enemy = Enemy(enemy.x + offset_x, enemy.y + offset_y, 
                                   EnemyType.ZOMBIE_FAST, 1, self.config.difficulty)
                small_enemy.size = 8
                small_enemy.max_hp = small_enemy.hp = 15
                small_enemy.damage = 5
                self.enemies.append(small_enemy)
                try:
                    _cu = codex_unlock_manager.unlock_monster(small_enemy.enemy_type.name if hasattr(small_enemy, "enemy_type") else small_enemy.type.name)
                    if _cu:
                        self._codex_unlock_toast(_cu, small_enemy.enemy_type.name if hasattr(small_enemy, "enemy_type") else small_enemy.type.name)
                except Exception:
                    pass
            self.floating_texts.append(FloatingText(
                enemy.x, enemy.y - 30, "分裂!", color=BLOOD_RED, lifetime=1.5
            ))

        # 战吼击杀统计
        if self.war_cry_timer > 0 and self.session:
            self.session.add_war_cry_kill()
        # 流血状态下击杀统计
        if self.player.buff_manager.has_buff(BuffType.BLEED) and self.session:
            self.session.add_bleeding_kill()
        # 中毒击杀统计（敌人死时带有中毒buff且血量较低）
        if enemy.buff_manager.has_buff(BuffType.POISON) and self.session:
            self.session.add_poison_kill()

        exp_value = getattr(enemy, "exp", 10)
        self.exp_orbs.append(ExpOrb(enemy.x, enemy.y, exp_value))
        gained_score = getattr(enemy, "score", 10)
        # v2.5.2 得分计入击杀者玩家（多人 P2 击杀得分不再丢失）
        _kp = getattr(enemy, '_last_hit_player', None) or self.player
        _kp.score = getattr(_kp, 'score', 0) + gained_score
        if self.session:
            self.session.add_score(gained_score)
        # v2.22.13 加分爽感：普通击杀聚合飘字（防尸潮刷屏掉帧），精英/Boss 立即大字
        try:
            self._add_score_pop(gained_score, enemy)
        except Exception:
            pass

        # 吸血光环
        vampire_skill = self.player.skill_tree.get_skill(SkillType.VAMPIRE_AURA)
        if vampire_skill and vampire_skill.current_level > 0:
            # v2.9.14 削弱：原 5%×等级（满级 15% 每次击杀）在尸潮里
            # 等于无限续航。改为 1.2%×等级且单次封顶 3% 最大血，
            # 并加 1.5s 内置冷却，避免一帧多杀叠满。
            import time as _vt
            _now = _vt.time()
            if _now - float(getattr(self, "_vamp_aura_last", 0.0)) >= 1.5:
                self._vamp_aura_last = _now
                heal_amount = min(self.player.max_hp * 0.03,
                                  self.player.max_hp * 0.012 * vampire_skill.current_level)
                self.player.heal(heal_amount)
                self.spawn_heal_fx(self.player.x, self.player.y, heal_amount)
                self.lifesteal_flash = min(1.0, self.lifesteal_flash + 0.25)
        # 嗜血：击杀后获得加速buff
        bloodlust_skill = self.player.skill_tree.get_skill(SkillType.BLOODLUST)
        if bloodlust_skill and bloodlust_skill.current_level > 0:
            bl_durations = {1: 3.0, 2: 4.0, 3: 5.0}
            bl_mults = {1: 1.2, 2: 1.35, 3: 1.5}
            dur = bl_durations.get(bloodlust_skill.current_level, 3.0)
            self.player.buff_manager.add_buff(BuffType.SPEED_BOOST, duration=dur)
            sb = self.player.buff_manager.get_buff(BuffType.SPEED_BOOST)
            if sb:
                sb.value = bl_mults.get(bloodlust_skill.current_level, 1.2)

        # 武器掉落
        # 问题3a: 应用难度掉落率倍率
        drop_mult = getattr(self, '_difficulty_drop_mult', 1.0)
        if random.random() < 0.008 * drop_mult:
            weapon_types = [WeaponType.RIFLE, WeaponType.SHOTGUN, WeaponType.SNIPER,
                          WeaponType.MACHINE_GUN, WeaponType.ROCKET_LAUNCHER, WeaponType.FLAMETHROWER,
                          WeaponType.CROSSBOW, WeaponType.GRENADE_LAUNCHER, WeaponType.PLASMA_RIFLE,
                          WeaponType.RAILGUN, WeaponType.MINIGUN, WeaponType.DOUBLE_BARREL,
                          WeaponType.SEMI_AUTO_SNIPER]
            new_weapon = random.choice(weapon_types)
            self.player.add_weapon(new_weapon)
            # 记录武器收集
            if self.session:
                self.session.add_weapon_collected()
            # 播放音效
            self.assets.play_sound("weapon_switch")
            self.floating_texts.append(FloatingText(enemy.x, enemy.y, f"获得{Weapon(new_weapon).name}!"))

        # Boss掉落疫苗（标记drops_vaccine的必出，限时模式必出，其他模式15%概率）
        if getattr(enemy, "is_boss", False) and not self.has_vaccine:
            if getattr(enemy, "drops_vaccine", False) or self.config.game_mode == GameMode.TIMED or random.random() < 0.15:
                self.has_vaccine = True
                try:
                    self._unlock_achievement("vaccine_hunter")
                except Exception:
                    pass
                self.floating_texts.append(FloatingText(enemy.x, enemy.y, "获得疫苗！", color=GREEN, lifetime=3.0))
                if self.session:
                    self.session.set_got_vaccine(True)

        if getattr(enemy, "is_boss", False):
            if enemy.enemy_type == EnemyType.BOSS_LONG:
                self.boss_kills["long"] += 1
            elif enemy.enemy_type == EnemyType.BOSS_XIANG:
                self.boss_kills["xiang"] += 1

        self.enemies.remove(enemy)

    def _grant_boss_chest(self, enemy):
        """击杀Boss掉落宝箱奖励：金币/经验/治疗/符文/弹药，奖励随难度与游戏时间变化"""
        # 难度倍率
        diff_mult = {"简单": 0.8, "普通": 1.0, "困难": 1.4, "噩梦": 2.0}.get(getattr(self, 'difficulty', '普通'), 1.0)
        # 游戏时间（秒）
        elapsed = 0.0
        hm = getattr(self, 'horde_manager', None)
        if hm is not None:
            elapsed = getattr(hm, 'total_time', 0.0)
        time_bonus = 1.0 + min(1.5, elapsed / 600.0)  # 随时间增长，最多+150%
        mult = diff_mult * time_bonus
        if self.session:
            self.session.add_chest_opened()
        rewards = []
        # 金币（随难度与时间）
        coin = int((120 + elapsed * 0.2) * mult)
        try:
            self.records.add_coins(coin)
        except Exception:
            pass
        rewards.append(f"+{coin}金币")
        # 大量经验
        exp = int((400 + elapsed * 0.4) * mult)
        self.player.gain_exp(exp)
        rewards.append(f"+{exp}经验")
        # 治疗
        heal = int(60 * diff_mult)
        self.player.heal(heal)
        rewards.append(f"+{heal}HP")
        # 符文（击杀Boss保底出一个）
        luck = self.rune_manager.get_bonus("drop_rate_mult") if hasattr(self, 'rune_manager') else 0
        rune_type = random_rune(luck_bonus=luck + 0.3)
        if hasattr(self, 'rune_manager') and self._gain_rune(rune_type):
            rewards.append(f"符文: {RUNE_CONFIG[rune_type]['name']}")
            self._apply_rune_bonuses()
        else:
            rewards.append("符文(已满)")
        # 弹药补满
        for weapon in self.player.weapons:
            if hasattr(weapon, 'current_ammo') and weapon.current_ammo != "Inf":
                weapon.current_ammo = weapon.max_ammo
        # 计分
        score_gain = int(800 * diff_mult)
        if self.session:
            self.session.add_score(score_gain)
        self.player.score += score_gain
        # 特效与提示
        particles = getattr(self, 'particles', None)
        flt = getattr(self, 'floating_texts', None)
        self.assets.play_sound("pickup_treasure")
        if particles is not None:
            particles.spawn_explosion(enemy.x, enemy.y, (255, 215, 0), 40)
            particles.spawn(enemy.x, enemy.y, (255, 255, 200), 25)
        reward_text = "击杀奖励: " + ", ".join(rewards[:4])
        if flt is not None:
            flt.append(FloatingText(enemy.x, enemy.y - 60, reward_text, color=(255, 215, 0), lifetime=4.0))

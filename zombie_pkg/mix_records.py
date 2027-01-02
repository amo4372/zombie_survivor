# -*- coding: utf-8 -*-
"""RecordsMixin - 由 game.py 自动拆分，逻辑等价"""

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

def _ss_mode_key(game):
    """本局归到哪个存档模式（story/endless/timed/splitscreen/net）"""
    try:
        from . import save_slots as _ss
        return _ss.mode_key_of_game(game)
    except Exception:
        return "endless"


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

class RecordsMixin:
    def save_game_state(self, name=None, slot_id=None, new_slot=False):
        """保存当前对局状态

        v2.22.0：从「一模式一槽自动写」改成**命名多槽**：
          * `slot_id=None, new_slot=False` → 覆盖本局当前槽（没有就新建）
          * `new_slot=True` → 永远新建一份（同名允许，靠时间戳区分文件）
          * `name` → 玩家在保存面板里起的名字
        阵亡/失败结算时会由 `discard_current_save()` 把这个槽删掉。
        """
        import json
        try:
            # v2.22.0：暂停里也能存（用户在暂停菜单点「保存进度」时 state=PAUSED，
            # 旧守卫只放行 PLAYING → 面板点确认必然失败）
            if self.state not in (GameState.PLAYING, GameState.PAUSED) or self.player is None:
                return False
            save_data = {
                "game_mode": self.config.game_mode.name if hasattr(self.config.game_mode, 'name') else str(self.config.game_mode),
                "difficulty": self.config.difficulty,
                "player_x": self.player.x,
                "player_y": self.player.y,
                "player_hp": self.player.hp,
                "player_max_hp": self.player.max_hp,
                "player_level": self.player.level,
                "player_exp": self.player.exp,
                "player_score": getattr(self.player, 'score', 0),
                "has_vaccine": self.has_vaccine,
                "total_time": self.horde_manager.total_time if self.horde_manager else 0,
                "horde_count": self.horde_manager.horde_count if self.horde_manager else 0,
                "horde_active": self.horde_manager.horde_active if self.horde_manager else False,
                "horde_timer": self.horde_manager.timer if self.horde_manager else 0,
                "horde_scale": self.horde_manager.current_scale if self.horde_manager else 1,
                "boss_guaranteed": self.horde_manager.boss_guaranteed if self.horde_manager else False,
                "boss_spawned_this_horde": self.horde_manager.boss_spawned_this_horde if self.horde_manager else False,
                "vaccine_boss_spawned": self.horde_manager.vaccine_boss_spawned if self.horde_manager else False,
                "boss_queue_remaining": [b.name for b in self.horde_manager.boss_queue] if (self.horde_manager and getattr(self.horde_manager, 'boss_queue', None)) else [],
                "endless_glitch_shown": self.horde_manager.endless_glitch_shown if self.horde_manager else False,
                "endless_countdown_left": self.horde_manager.endless_countdown_left if self.horde_manager else 90,
                "map_time_elapsed": getattr(self, 'map_time_elapsed', 0),
                "special_event_triggered": getattr(self, 'special_event_triggered', False),
                "story_collected": list(getattr(self, 'story_collected_fragments', [])),
                "current_map_index": getattr(self, 'current_map_index', 0),
                "map_seed": getattr(self, 'map_seed', None),
                "weapons": [w.weapon_type.name if hasattr(w.weapon_type, 'name') else str(w.weapon_type) 
                           for w in self.player.weapons],
                "current_weapon_idx": getattr(self.player, "current_weapon_idx", 0),
                "weapon_ammo": {w.weapon_type.name if hasattr(w.weapon_type, 'name') else str(w.weapon_type): 
                               getattr(w, 'current_ammo', None) for w in self.player.weapons},
                "skill_tree": self._serialize_skill_tree(),
                "skill_slot_count": getattr(self.player, 'skill_slot_count', 3),
                "throwables": getattr(self.player, 'throwables', {}),
                "selected_throwable": getattr(self, 'selected_throwable', 'incendiary'),
                "riot_gear": {
                    "equipped": self.player.riot_gear.equipped,
                    "stamina": self.player.riot_gear.stamina,
                    "viewing_window_hp": self.player.riot_gear.viewing_window_hp,
                    "shield_broken": self.player.riot_gear.shield_broken,
                    "equip_cooldown": getattr(self.player, 'riot_gear_cooldown', 0),
                    "adrenaline_level": self.player.riot_gear.adrenaline_level,
                },
                "second_wind_used": bool(getattr(self.player, "second_wind_used", False)),
                "support_units": self._serialize_support_units(),
                "active_buffs": self._serialize_active_buffs(),
                "enemies": self._serialize_enemies(),
                "save_time": __import__('datetime').datetime.now().isoformat(),
            }
            # v2.22.0：命名多槽。文件才是真相，meta 里额外带一份可改的名字。
            store = getattr(self, "save_store", None)
            _cur = getattr(self, "current_save_slot", None)
            if slot_id:
                _sid = str(slot_id)
            elif new_slot or not _cur:
                _sid = store.new_slot_id(_ss_mode_key(self)) if store is not None else None
            else:
                _sid = _cur
                # 手动/外部删掉了当前槽 → 别把状态写进一个新的同名空文件里
                try:
                    if store is not None and not store.exists(_sid):
                        _sid = store.new_slot_id(_ss_mode_key(self))
                except Exception:
                    pass
            meta = self._build_save_meta(save_data, name=name, slot_id=_sid)
            slot = _sid or meta.get("slot_id") or "endless"
            if store is not None:
                ok, path, size, err = store.save(slot, save_data, meta)
                if ok:
                    self.current_save_slot = slot
                    self.current_save_name = meta.get("name") or slot
                    self.last_save_info = {"ok": True, "slot": slot, "path": path,
                                           "bytes": size, "at": time.time(), "err": ""}
                    logger.info(f"存档已写入槽 [{slot}] {size}B -> {path}")
                    # 旧单文件存档不再维护，顺手清掉避免"两份都像真的"
                    for _old in (self.savegame_path, self.savegame_json_path):
                        try:
                            if os.path.exists(_old):
                                os.remove(_old)
                        except Exception:
                            pass
                    return True
                self.last_save_info = {"ok": False, "slot": slot, "path": path,
                                       "bytes": 0, "at": time.time(), "err": err}
                logger.error(f"存档写入失败[{slot}]: {err}")
                return False
            # 没有 store（极端降级）：退回旧的单文件写法
            json_bytes = json.dumps(save_data, ensure_ascii=False, indent=2).encode('utf-8')
            encrypted = _save_encrypt(json_bytes)
            with open(self.savegame_path, "wb") as f:
                f.write(encrypted)
            logger.info(f"对局状态已加密保存 ({len(json_bytes)}B -> {len(encrypted)}B)")
            return True
        except Exception as e:
            logger.log_exception(e)
            return False

    def _serialize_support_units(self):
        """机动支援援军入档（v2.22.1：旧版读档后援军瞬间失踪）"""
        out = []
        try:
            for u in (getattr(self, "support_units", None) or []):
                if not isinstance(u, dict) or not u.get("alive", True):
                    continue
                _slot = 1
                try:
                    _slot = int(self.slot_of_player(u.get("owner")) or 1)
                except Exception:
                    _slot = 1
                out.append({
                    "kind": u.get("kind"), "name": u.get("name"),
                    "x": float(u.get("x", 0.0)), "y": float(u.get("y", 0.0)),
                    "hp": float(u.get("hp", 1.0)), "max_hp": float(u.get("max_hp", 1.0)),
                    "speed": float(u.get("speed", 140.0)), "range": float(u.get("range", 600.0)),
                    "damage": float(u.get("damage", 10.0)),
                    "fire_interval": float(u.get("fire_interval", 0.6)),
                    "size": float(u.get("size", 16.0)),
                    "color": list(u.get("color") or (150, 190, 150)),
                    "splash": float(u.get("splash", 0.0)),
                    "combat": bool(u.get("combat", True)),
                    "role": u.get("role", "infantry"),
                    "follow_ox": float(u.get("follow_ox", -34.0)),
                    "follow_oy": float(u.get("follow_oy", 0.0)),
                    "team": int(u.get("team", 0) or 0),
                    "owner_slot": _slot,
                })
        except Exception:
            pass
        return out

    def _restore_support_units(self, units):
        try:
            if not units:
                return
            import random as _rnd
            _lst = []
            for d in units:
                if not isinstance(d, dict):
                    continue
                _owner = None
                try:
                    _owner = self.player_of_slot(int(d.get("owner_slot", 1) or 1))
                except Exception:
                    _owner = None
                if _owner is None:
                    _owner = self.player
                _u = dict(d)
                _u.pop("owner_slot", None)
                _u["color"] = tuple(_u.get("color") or (150, 190, 150))
                _u["owner"] = _owner
                _u["team"] = int(d.get("team", getattr(_owner, "team_id", 0)) or 0)
                _u["team_id"] = _u["team"]
                _u["alive"] = True
                _u["downed"] = False
                _u["life"] = 1e9 if _u.get("role") == "infantry" else 120.0
                _u["fire_timer"] = _rnd.uniform(0.2, 0.7)
                _u["angle"] = 0.0
                _u["target"] = None
                _u["acquire"] = 0.0
                _u["hurt_fx"] = 0.0
                _u["delivered"] = False
                _u["leave_t"] = 0.0
                _lst.append(_u)
            self.support_units = _lst
        except Exception:
            pass

    def _serialize_skill_tree(self):
        """序列化技能树（技能等级+技能点）"""
        try:
            skills = {}
            st = self.player.skill_tree
            for skill in st.skills:
                skills[skill.skill_type.name if hasattr(skill.skill_type, 'name') else str(skill.skill_type)] = skill.current_level
            return {
                "levels": skills,
                "skill_points": st.skill_points,
                "pending_level_up": getattr(self.player, 'pending_level_up', False),
            }
        except Exception as e:
            logger.log_exception(e)
            return {"levels": {}, "skill_points": 0, "pending_level_up": False}

    def _serialize_active_buffs(self):
        """序列化玩家当前激活的buff"""
        try:
            buffs = []
            bm = self.player.buff_manager
            active = getattr(bm, 'active_buffs', getattr(bm, 'buffs', {}))
            if isinstance(active, dict):
                for btype, buff in active.items():
                    buffs.append({
                        "type": btype.name if hasattr(btype, 'name') else str(btype),
                        "duration": getattr(buff, 'duration', 0),
                        "stacks": getattr(buff, 'stacks', 1),
                        "value": getattr(buff, 'value', None),
                    })
            elif isinstance(active, list):
                for buff in active:
                    btype = getattr(buff, 'buff_type', getattr(buff, 'type', None))
                    buffs.append({
                        "type": btype.name if hasattr(btype, 'name') else str(btype) if btype else "unknown",
                        "duration": getattr(buff, 'duration', 0),
                        "stacks": getattr(buff, 'stacks', 1),
                        "value": getattr(buff, 'value', None),
                    })
            return buffs
        except:
            return []

    def _serialize_enemies(self):
        """序列化当前场上的敌人（僵尸+Boss）"""
        try:
            enemies_data = []
            for enemy in getattr(self, 'enemies', []):
                if not getattr(enemy, 'alive', True):
                    continue
                etype = enemy.enemy_type
                enemies_data.append({
                    "type": etype.name if hasattr(etype, 'name') else str(etype),
                    "x": enemy.x,
                    "y": enemy.y,
                    "hp": enemy.hp,
                    "wave": getattr(enemy, 'wave', 1),
                    "difficulty": getattr(enemy, 'difficulty', 'normal'),
                    "split_count": getattr(enemy, 'split_count', 0),
                    "is_boss": getattr(enemy, 'is_boss', False),
                    "is_elite": getattr(enemy, 'is_elite', False),
                    "special_windup_timer": getattr(enemy, 'special_windup_timer', 0),
                    "special_windup_type": getattr(enemy, 'special_windup_type', None),
                    "special_windup_radius": getattr(enemy, 'special_windup_radius', 0),
                })
            return enemies_data
        except Exception as e:
            logger.log_exception(e)
            return []

    # ==================== v2.21.0 分槽存档 ====================
    def _build_save_meta(self, save_data, name=None, slot_id=None):
        """给列表页用的元信息（名字/模式/难度/进度/时长/存档时间）"""
        from . import save_slots as _ss
        mode = _ss.mode_key_of_game(self)
        gm = getattr(self.config, "game_mode", None)
        gm_name = getattr(gm, "name", "ENDLESS")
        hm = getattr(self, "horde_manager", None)
        prog = ""
        try:
            if mode == "story":
                idx = int(getattr(self, "current_map_index", 0) or 0) + 1
                _map = getattr(self, "current_map", None)
                _map_name = getattr(_map, "name", str(_map or ""))
                _cn = {"SCHOOL": "校区", "STREET": "街区", "DOWNTOWN": "城区",
                       "SUBURB": "郊区", "NUCLEAR_PLANT": "核电站"}.get(_map_name, _map_name)
                prog = "第%d章 %s" % (idx, _cn)
            elif mode == "timed":
                left = 0.0
                try:
                    left = float(getattr(hm, "endless_countdown_left", 0.0) or 0.0)
                except Exception:
                    left = 0.0
                prog = "剩余 %d:%02d" % (int(left) // 60, int(left) % 60) if left else "限时"
            else:
                wave = int(getattr(hm, "horde_count", 0) or 0)
                prog = "第%d波" % wave
                if mode == "splitscreen":
                    n = 1
                    for _i in (2, 3, 4):
                        if getattr(self, "player%d" % _i, None) is not None:
                            n += 1
                    prog = "%dP · %s" % (n, prog)
                elif mode == "net":
                    prog = "联机 · %s" % prog
        except Exception:
            prog = ""
        p = getattr(self, "player", None)
        # v2.22.0：名字（列表页标题）。没给就沿用老名字，再没有就用「模式 + 时间」。
        _nm = str(name or "").strip()
        if not _nm:
            _old = getattr(self, "current_save_name", None) or ""
            _nm = str(_old).strip()
        if not _nm:
            import time as _t
            _nm = "%s %s" % (_ss.MODE_LABEL.get(mode, mode),
                             _t.strftime("%m-%d %H:%M", _t.localtime()))
        _meta = {
            "slot_id": slot_id or mode,
            "name": _nm,
            "mode": mode,
            "mode_label": _ss.MODE_LABEL.get(mode, mode),
            "game_mode": gm_name,
            "difficulty": getattr(self.config, "difficulty", "普通"),
            "progress": prog,
            "level": int(getattr(p, "level", 1) or 1) if p is not None else 1,
            "play_time": float(getattr(hm, "total_time", 0.0) or 0.0) if hm else 0.0,
            "saved_at": time.time(),
            "version": __import__("updater").get_current_version(),
            "score": int(getattr(p, "score", 0) or 0) if p is not None else 0,
            "map_seed": getattr(self, "map_seed", None),
        }
        return _meta

    def saves_list(self):
        """所有可用存档（列表页数据源），附带是否可继续的判定"""
        store = getattr(self, "save_store", None)
        items = []
        if store is not None:
            try:
                items = store.list()
            except Exception:
                items = []
        # 老单文件存档也当成一条可迁移的槽显示出来
        try:
            import os
            if os.path.exists(self.savegame_path) or os.path.exists(self.savegame_json_path):
                items.append({"slot_id": "__legacy__", "mode": "legacy",
                              "mode_label": "旧版存档", "ok": True,
                              "progress": "点进入会自动迁移",
                              "saved_at": max(os.path.getmtime(p) for p in
                                              (self.savegame_path, self.savegame_json_path)
                                              if os.path.exists(p)),
                              "bytes": sum(os.path.getsize(p) for p in
                                           (self.savegame_path, self.savegame_json_path)
                                           if os.path.exists(p))})
        except Exception:
            pass
        return items

    def has_saved_game(self):
        """是否至少有一个存档（分槽 + 旧单文件兼容）"""
        import os
        try:
            store = getattr(self, "save_store", None)
            if store is not None and store.list():
                return True
        except Exception:
            pass
        return os.path.exists(self.savegame_path) or os.path.exists(self.savegame_json_path)

    def _read_save_payload(self, slot_id=None):
        """读一个槽（或旧单文件），统一返回 state dict"""
        import json
        store = getattr(self, "save_store", None)
        if slot_id and slot_id != "__legacy__" and store is not None:
            data = store.read(slot_id)
            if data:
                return data.get("state") or {}
            logger.error("槽 %s 读取失败" % slot_id)
            return None
        if slot_id in (None,) and store is not None:
            try:
                items = store.list()
                for it in items:
                    if it.get("ok", True):
                        data = store.read(it.get("slot_id"))
                        if data:
                            return data.get("state") or {}
            except Exception:
                pass
        # 旧单文件（加密优先，明文兜底）
        try:
            import os
            if os.path.exists(self.savegame_path):
                with open(self.savegame_path, "rb") as f:
                    save_data = json.loads(_save_decrypt(f.read()).decode("utf-8"))
                logger.info("加载旧版加密存档")
                return save_data
            if os.path.exists(self.savegame_json_path):
                with open(self.savegame_json_path, "r", encoding="utf-8") as f:
                    save_data = json.load(f)
                logger.info("加载旧版明文存档")
                return save_data
        except Exception as e:
            logger.log_exception(e)
        return None

    def load_game_state(self, slot_id=None):
        """加载存档并开始游戏（slot_id 指定槽；不给则取最新一个）"""
        import json
        try:
            save_data = self._read_save_payload(slot_id)
            if not save_data:
                logger.warning("没有可加载的存档")
                return False
            self.loading_slot_id = slot_id
            
            # 恢复模式和难度
            mode_name = save_data.get("game_mode", "ENDLESS")
            from config import GameMode, SkillType, WeaponType
            self.config.game_mode = getattr(GameMode, mode_name, GameMode.ENDLESS)
            self.config.difficulty = save_data.get("difficulty", "普通")
            
            # 开始游戏
            # v2.22.0：先给 start_game 塞种子，让它在建世界时就用存档那套地形
            try:
                self._pending_map_seed = save_data.get("map_seed")
            except Exception:
                self._pending_map_seed = None
            self.start_game()
            
            # 恢复玩家状态
            self.player.x = save_data.get("player_x", 0)
            self.player.y = save_data.get("player_y", 0)
            self.player.hp = save_data.get("player_hp", self.player.max_hp)
            self.player.max_hp = save_data.get("player_max_hp", self.player.max_hp)
            self.player.level = save_data.get("player_level", 1)
            self.player.exp = save_data.get("player_exp", 0)
            self.player.score = save_data.get("player_score", 0)
            self.has_vaccine = save_data.get("has_vaccine", False)
            # v2.22.1：涅槃残响「每局一次」的状态要存档，否则读档后又能再涅槃一次
            if save_data.get("second_wind_used"):
                self.player.second_wind_used = True

            # 恢复技能槽数量
            self.player.skill_slot_count = save_data.get("skill_slot_count", 3)

            # 恢复投掷物
            self.player.throwables = save_data.get("throwables", {})
            self.selected_throwable = save_data.get("selected_throwable", "incendiary")

            # 恢复时间和尸潮状态
            if self.horde_manager:
                self.horde_manager.total_time = save_data.get("total_time", 0)
                self.horde_manager.horde_count = save_data.get("horde_count", 0)
                self.horde_manager.horde_active = save_data.get("horde_active", False)
                self.horde_manager.timer = save_data.get("horde_timer", 0)
                self.horde_manager.current_scale = save_data.get("horde_scale", 1)
                self.horde_manager.boss_guaranteed = save_data.get("boss_guaranteed", False)
                self.horde_manager.boss_spawned_this_horde = save_data.get("boss_spawned_this_horde", False)
                self.horde_manager.vaccine_boss_spawned = save_data.get("vaccine_boss_spawned", False)
                # 恢复 boss 队列（保证每个Boss全局只出现一次，重启不重复）
                q_names = save_data.get("boss_queue_remaining", None)
                if q_names is not None:
                    from config import EnemyType
                    _by_name = {e.name: e for e in EnemyType}
                    self.horde_manager.boss_queue = [_by_name.get(n) for n in q_names if _by_name.get(n) is not None]
                self.horde_manager.endless_glitch_shown = save_data.get("endless_glitch_shown", False)
                self.horde_manager.endless_countdown_left = save_data.get("endless_countdown_left", 90)
            # 恢复故事模式地图时间和事件状态
            self.map_time_elapsed = save_data.get("map_time_elapsed", 0)
            self.special_event_triggered = save_data.get("special_event_triggered", False)
            self.special_event_active = False
            collected = save_data.get("story_collected", [])
            if collected:
                self.story_collected_fragments = set(collected)

            # 恢复故事模式地图
            if self.config.game_mode == GameMode.STORY:
                map_idx = save_data.get("current_map_index", 0)
                self.current_map_index = map_idx
                from config import STORY_MAP_ORDER, MAP_CONFIGS
                if map_idx < len(STORY_MAP_ORDER):
                    self.current_map = STORY_MAP_ORDER[map_idx]
                    self.map_config = MAP_CONFIGS[self.current_map]
                    self.world = GameWorld(map_type=self.current_map,
                                           seed=getattr(self, "map_seed", None))

            # 恢复武器
            weapon_names = save_data.get("weapons", [])
            if weapon_names:
                self.player.weapons = []
                for wname in weapon_names:
                    wtype = getattr(WeaponType, wname, WeaponType.PISTOL)
                    self.player.add_weapon(wtype)
                self.player.current_weapon_idx = save_data.get("current_weapon_idx", 0)
            # 恢复武器弹药
            weapon_ammo = save_data.get("weapon_ammo", {})
            for w in self.player.weapons:
                wname = w.weapon_type.name if hasattr(w.weapon_type, 'name') else str(w.weapon_type)
                if wname in weapon_ammo and weapon_ammo[wname] is not None:
                    w.current_ammo = weapon_ammo[wname]

            # 恢复技能等级、技能点、待升级状态
            skill_data = save_data.get("skill_tree", {})
            # 兼容旧格式：直接是等级字典
            if isinstance(skill_data, dict) and "levels" in skill_data:
                skill_levels = skill_data.get("levels", {})
                self.player.skill_tree.skill_points = skill_data.get("skill_points", 0)
                self.player.pending_level_up = skill_data.get("pending_level_up", False)
            else:
                skill_levels = skill_data
            for sname, level in skill_levels.items():
                try:
                    stype = getattr(SkillType, sname)
                    skill = self.player.skill_tree.get_skill(stype)
                    if skill:
                        skill.current_level = level
                except:
                    pass
            # 如果有待升级，重新生成技能卡
            if getattr(self.player, 'pending_level_up', False):
                try:
                    self.player.skill_cards = self.player.skill_tree.get_random_skill_cards(
                        getattr(self.player, 'skill_slot_count', 3),
                        current_weapon=self.player.get_current_weapon())
                    # 解锁全局技能树（三选一出现过就算）
                    for sc in self.player.skill_cards:
                        if hasattr(sc, 'skill_type'):
                            skill_tree_unlock_manager.unlock_skill(sc.skill_type)
                        elif hasattr(sc, 'type'):
                            skill_tree_unlock_manager.unlock_skill(sc.type)
                except:
                    self.player.pending_level_up = False
            # 应用肾上腺素被动效果
            ad_skill = self.player.skill_tree.get_skill(SkillType.ADRENALINE)
            if ad_skill:
                self.player.riot_gear.adrenaline_level = ad_skill.current_level
            # 检查组合技（加载存档后）
            self._check_combos()

            # 恢复防爆套装状态
            rg_data = save_data.get("riot_gear", {})
            if rg_data:
                self.player.riot_gear.adrenaline_level = rg_data.get("adrenaline_level", 0)
                if rg_data.get("equipped", False):
                    self.player.riot_gear.equip()
                self.player.riot_gear.stamina = rg_data.get("stamina", self.player.riot_gear.max_stamina)
                self.player.riot_gear.viewing_window_hp = rg_data.get("viewing_window_hp", self.player.riot_gear.max_viewing_window_hp)
                self.player.riot_gear.shield_broken = rg_data.get("shield_broken", False)
                self.player.riot_gear_cooldown = rg_data.get("equip_cooldown", 0)

            # 恢复激活的buff
            active_buffs = save_data.get("active_buffs", [])
            for bd in active_buffs:
                try:
                    btype = getattr(BuffType, bd["type"], None)
                    if btype:
                        self.player.buff_manager.add_buff(btype, duration=bd.get("duration", 5), stacks=bd.get("stacks", 1))
                        if bd.get("value") is not None:
                            buff = self.player.buff_manager.get_buff(btype)
                            if buff:
                                buff.value = bd["value"]
                except:
                    pass
            
            # v2.22.1：恢复机动支援援军（士兵常驻，不会再读档就消失）
            try:
                self._restore_support_units(save_data.get("support_units") or [])
            except Exception:
                pass

            # 恢复敌人（僵尸+Boss）
            enemies_data = save_data.get("enemies", [])
            if enemies_data:
                from entities import Enemy
                from config import EnemyType
                self.enemies = []
                for ed in enemies_data:
                    try:
                        etype = getattr(EnemyType, ed["type"], None)
                        if etype is None:
                            continue
                        enemy = Enemy(
                            ed["x"], ed["y"], etype,
                            ed.get("wave", 1),
                            ed.get("difficulty", self.config.difficulty)
                        )
                        enemy.hp = ed.get("hp", enemy.max_hp)
                        enemy.split_count = ed.get("split_count", 0)
                        enemy.special_windup_timer = ed.get("special_windup_timer", 0)
                        enemy.special_windup_type = ed.get("special_windup_type", None)
                        enemy.special_windup_radius = ed.get("special_windup_radius", 0)
                        self.enemies.append(enemy)
                        try:
                            _cu = codex_unlock_manager.unlock_monster(enemy.enemy_type.name if hasattr(enemy, "enemy_type") else enemy.type.name)
                            if _cu:
                                self._codex_unlock_toast(_cu, enemy.enemy_type.name if hasattr(enemy, "enemy_type") else enemy.type.name)
                        except Exception:
                            pass
                    except Exception as e:
                        logger.log_exception(e)
                        continue
                logger.info(f"已恢复 {len(self.enemies)} 个敌人")

            # v2.22.0：记住本局属于哪个槽 ——「保存」默认覆盖它，阵亡时删的也是它
            try:
                if slot_id and slot_id != "__legacy__":
                    self.current_save_slot = slot_id
                    _st = getattr(self, "save_store", None)
                    _meta = ((_st.read(slot_id) or {}).get("meta") or {}) if _st is not None else {}
                    self.current_save_name = _meta.get("name") or slot_id
                    logger.info("本局存档槽: %s (%s)" % (slot_id, self.current_save_name))
            except Exception:
                pass
            logger.info(f"存档已加载，模式: {mode_name}, 时间: {save_data.get('total_time', 0):.0f}s")
            # v2.2.7：加载后强制清除换弹状态（换弹时退出→重载后不再卡死无法开火）
            try:
                self._reset_weapons_reload(self.player)
            except Exception:
                pass
            self.floating_texts.append(FloatingText(self.player.x, self.player.y - 60, 
                "对局已恢复！", color=GREEN, lifetime=3.0))
            return True
        except Exception as e:
            logger.log_exception(e)
            return False

    def delete_saved_game(self, slot_id=None):
        """删除存档（一局结束时调用）

        v2.21.0：只删「这一局所属模式」的槽——以前一局无论什么模式结束都会把
        唯一的存档删掉，于是玩完无尽退出后再进剧情，"继续游戏"直接没了。
        """
        import os
        from . import save_slots as _ss
        store = getattr(self, "save_store", None)
        targets = []
        if slot_id:
            targets = [slot_id]
        elif getattr(self, "current_save_slot", None):
            # v2.22.0：多槽之后「按模式删」不再成立（同一模式可能有好几份），
            # 默认只删本局自己那一份。
            targets = [self.current_save_slot]
        done = []
        if store is not None:
            for sid in targets:
                try:
                    if store.exists(sid):
                        store.delete(sid)
                        done.append(sid)
                except Exception:
                    pass
            # v2.22.0：删的就是本局当前槽 → 别让下一局又把状态写进这个名字
            try:
                if getattr(self, "current_save_slot", None) in targets:
                    self.current_save_slot = None
                    self.current_save_name = None
            except Exception:
                pass
        # 旧单文件存档：只有在"没有槽了"时才清，避免顺手删掉别模式的迁移来源
        try:
            if not targets:
                for save_file in [self.savegame_path, self.savegame_json_path]:
                    if os.path.exists(save_file):
                        os.remove(save_file)
                        done.append(os.path.basename(save_file))
        except Exception:
            pass
        if done:
            logger.info("已销毁存档: %s" % ", ".join(done))
        return done

    def discard_current_save(self):
        """v2.22.0：本局结束（阵亡/失败/胜利结算）→ 销毁本局存档

        「继续游戏」里不该出现一个已经打完/已经死掉的档，所以结局落定时删掉。
        返回被删掉的槽名列表（空表示这一局从来没有落过盘）。
        """
        sid = getattr(self, "current_save_slot", None)
        if not sid:
            return []
        try:
            done = self.delete_saved_game(sid)
        except Exception:
            done = []
        try:
            self.current_save_slot = None
            self.current_save_name = None
        except Exception:
            pass
        return done or []

    def _unlock_achievement(self, key):
        """即时解锁成就并显示提示（实时弹窗toast + 浮字）"""
        if self.records and self.records.unlock_achievement(key):
            ach = self.records.get_achievements().get(key, {})
            desc = ach.get("desc", key)
            # 实时弹出成就toast（右上角弹窗）
            try:
                self.ach_toast_queue.append({"key": key, "name": desc, "desc": desc,
                                            "timer": 4.0, "kind": "ach", "born": time.time()})
            except Exception:
                pass
            self.floating_texts.append(FloatingText(self.player.x, self.player.y - 60,
                f"成就解锁: {desc}", color=GOLD, lifetime=4.0))
            logger.info(f"成就解锁: {key} - {desc}")

    def _player_has_five_debuffs(self):
        """v2.22.13 恶搞成就「五毒俱全」：同一时刻同时持有
        冰冻 / 燃烧 / 剧毒 / 恐惧 / 眩晕。

        冰冻/燃烧/剧毒/眩晕优先读结构化 status 组件，缺失时回退到 BuffManager
        （status.apply 会桥接同名 Buff）；恐惧只在 BuffManager（BuffType.FEAR）。
        单人查 self.player，双人/分屏额外查 player2，任一人吃满即算。
        """
        try:
            from buff import BuffType
            _status_to_buff = {
                "freeze": BuffType.FREEZE,
                "burn": BuffType.BURN,
                "poison": BuffType.POISON,
                "stun": BuffType.STUN,
            }

            def _has_control(p, kind):
                st = getattr(p, "status", None)
                if st is not None:
                    try:
                        if st.has(kind):
                            return True
                    except Exception:
                        pass
                bm = getattr(p, "buff_manager", None)
                if bm is not None:
                    bt = _status_to_buff.get(kind)
                    if bt is not None:
                        try:
                            if bm.has_buff(bt):
                                return True
                        except Exception:
                            pass
                return False

            players = []
            for attr in ("player", "player2"):
                p = getattr(self, attr, None)
                if p is not None:
                    players.append(p)
            if not players:
                return False
            for p in players:
                try:
                    if getattr(p, "downed", False) or not getattr(p, "alive", True):
                        continue
                except Exception:
                    pass
                if not all(_has_control(p, k) for k in ("freeze", "burn", "poison", "stun")):
                    continue
                bm = getattr(p, "buff_manager", None)
                if bm is not None:
                    try:
                        if bm.has_buff(BuffType.FEAR):
                            return True
                    except Exception:
                        pass
            return False
        except Exception:
            return False

    def _on_rescue_completed(self, rescued_player, soldier_near=False,
                             medic_near=False, mate_near=False):
        """v2.22.13 救援系列成就：按救援完成瞬间的在场救援者判定。

        soldier_near：机动支援士兵（_su_near）；medic_near：战地医疗舱/机器人（_medic_near）；
        mate_near：有人类/AI 队友贴身救援（near）。
        仅当没有队友贴身、主要由士兵/医疗舱完成时才计对应成就，避免抢功误判。
        """
        try:
            if medic_near and not mate_near:
                self._unlock_achievement("rescue_medic_pod")
            if soldier_near and not mate_near:
                self._unlock_achievement("rescue_soldier")
        except Exception:
            pass

    def _check_teammate_grapple_achievements(self):
        """v2.22.13 钩爪系列：每帧只读扫描队友钩爪，识别
        千钧一钩（救被 A-150 勾中的人）/ 与神抢人（伪神处决圈里钩出队友）/
        友军之钩（无危险时误勾队友，恶搞）。

        解锁本身幂等，重复调用无副作用；任何异常都不得影响主循环。
        """
        try:
            players = self._all_players()
        except Exception:
            players = []
        if not players:
            return

        # 当前正被 A-150 猎钩 hold/pull 控制的玩家（按对象 id 去重）
        a150_held = set()
        try:
            _st = getattr(self, "a150_state", None) or {}
            for _h in (_st.get("hooks") or []):
                if _h.get("held") and _h.get("target") is not None:
                    a150_held.add(id(_h["target"]))
        except Exception:
            a150_held = set()

        # 使徒「原地处决」读条圈（未结算的才算救援窗口）
        exec_zones = []
        try:
            _fg = getattr(self, "falsegod", None) or {}
            exec_zones = list(_fg.get("zones") or [])
        except Exception:
            exec_zones = []

        for owner in players:
            try:
                gear = getattr(owner, "riot_gear", None)
                if gear is None:
                    continue
                target = getattr(gear, "grapple_target", None)
                if target is None or target is owner:
                    continue
                if not any(target is p for p in players):
                    continue  # 只统计钩到玩家队友
                if not (getattr(gear, "grapple_active", False)
                        or getattr(target, "grappled", False)):
                    continue
                tid = id(target)

                # 1) 千钧一钩：队友正被 A-150 猎钩锁住
                if tid in a150_held:
                    self._unlock_achievement("rescue_a150_hook")
                    continue

                # 2) 与神抢人：队友在使徒处决读条圈内被钩出
                in_exec = False
                for z in exec_zones:
                    try:
                        if float(z.get("t", 0.0)) >= float(z.get("warn", 99.0)):
                            continue
                        _r = float(z.get("r", 235.0)) + 12.0
                        if math.hypot(float(target.x) - float(z["x"]),
                                      float(target.y) - float(z["y"])) <= _r:
                            in_exec = True
                            break
                    except Exception:
                        continue
                if in_exec:
                    self._unlock_achievement("rescue_falsegod")
                    continue

                # 3) 友军之钩：非倒地救援、无上述致命危险时钩中存活队友（恶搞）
                if (not getattr(target, "downed", False)
                        and not getattr(target, "permanently_dead", False)):
                    self._unlock_achievement("friendly_grapple")
            except Exception:
                continue

    def _pvp_zone_kill_qualifies(self, killer, victim, z):
        """v2.22.13 极限成就「PvP 毒圈外击杀」：击杀者在圈外、死者在圈内。"""
        try:
            cx = float(z.get("cx", 0.0))
            cy = float(z.get("cy", 0.0))
            r = float(z.get("r", 0.0))
            if r <= 0:
                return False
            k_out = math.hypot(float(killer.x) - cx, float(killer.y) - cy) > r
            v_in = math.hypot(float(victim.x) - cx, float(victim.y) - cy) <= r
            return bool(k_out and v_in)
        except Exception:
            return False

    def _check_pvp_zone_kills(self):
        """每帧扫描 PvP 倒地/阵亡玩家：最后一击来自圈外玩家、死者在圈内 → 解锁。"""
        try:
            if not getattr(getattr(self, "config", None), "pvp_enabled", False):
                return
            z = getattr(self, "pvp_zone", None)
            if not isinstance(z, dict):
                return
            for v in self.registered_players():
                try:
                    if getattr(v, "_pvp_zone_ach_done", False):
                        continue
                    _dead = (getattr(v, "hp", 1) <= 0 or getattr(v, "downed", False)
                             or not getattr(v, "alive", True)
                             or getattr(v, "permanently_dead", False))
                    if not _dead:
                        continue
                    # 每个倒地/阵亡事件只判定一次
                    v._pvp_zone_ach_done = True
                    if not getattr(v, "_last_hit_by_player", False):
                        continue
                    k = getattr(v, "last_pvp_attacker", None)
                    if k is None or k is v or not hasattr(k, "x"):
                        continue
                    if self._pvp_zone_kill_qualifies(k, v, z):
                        self._unlock_achievement("pvp_zone_winner")
                except Exception:
                    continue
        except Exception:
            pass

    def _check_achievements_realtime(self):
        """游戏中实时结算成就（不等到游戏结束），达标即解锁+实时弹出"""
        if not hasattr(self, 'records') or self.records is None:
            return
        try:
            rd = self.records.data
            ach = rd.get("achievements", {})
            d = self.session.data if (self.session is not None) else {}
            game_coef = self.records.calculate_achievement_coefficient(d)
            # 本局存活时间
            try:
                from datetime import datetime as _dt
                time_survived = int((_dt.now() - self.session.start_time).total_seconds()) if self.session is not None else 0
            except Exception:
                time_survived = int(getattr(self, 'map_time_elapsed', 0) or 0)
            tk = rd.get("total_kills", 0)
            td = rd.get("total_deaths", 0)
            kb = rd.get("kills_by_type", {})
            boss_total = kb.get("boss_long", 0) + kb.get("boss_xiang", 0)
            su = rd.get("skill_usage", {})
            dkills = sum(d.get("kills_by_type", {}).values())

            def cond(key, ok):
                try:
                    item = ach.get(key, {})
                    if not ok or item.get("unlocked", False):
                        return
                    thr = item.get("coef_threshold", 0)
                    if thr > 0 and game_coef < thr:
                        return
                    self._unlock_achievement(key)
                except Exception:
                    pass

            # 击杀
            cond("first_blood", tk >= 1)
            cond("zombie_slayer", tk >= 100)
            cond("zombie_hunter", tk >= 1000)
            cond("zombie_destroyer", tk >= 10000)
            # 存活
            cond("survivor", time_survived >= 300)
            cond("veteran", time_survived >= 900)
            cond("legend", time_survived >= 1800)
            # 死亡
            cond("die_1", td >= 1); cond("die_10", td >= 10)
            cond("die_100", td >= 100); cond("die_1000", td >= 1000); cond("die_10000", td >= 10000)
            # 技能/武器
            cond("skill_master", d.get("skills_upgraded", 0) >= 20)
            cond("weapon_collector", d.get("weapons_collected", 0) >= 13)
            # Boss
            cond("boss_slayer", boss_total >= 10)
            cond("dragon_hunter", kb.get("boss_long", 0) >= 5)
            cond("xiang_hunter", kb.get("boss_xiang", 0) >= 5)
            # 战斗/累计
            cond("shield_master", rd.get("total_shield_blocks", 0) >= 100)
            cond("grapple_master", rd.get("total_grapples", 0) >= 50)
            cond("berserker", su.get("berserk", 0) >= 10)
            cond("centurion", dkills >= 100)
            cond("crit_master", rd.get("total_critical_hits", 0) >= 500)
            cond("damage_deal_500k", rd.get("total_damage_dealt", 0) >= 500000)
            cond("gunner", rd.get("total_shots_fired", 0) >= 10000)
            cond("tough_guy", rd.get("total_damage_taken", 0) >= 200000)
            # 尸潮
            cond("horde_survivor_5", rd.get("total_horde_survived", 0) >= 5)
            cond("horde_survivor_20", rd.get("total_horde_survived", 0) >= 20)
            # 本局
            cond("turret_master", d.get("turrets_deployed", 0) >= 10)
            cond("chest_opener", d.get("chests_opened", 0) >= 5)
            cond("ice_sculptor", d.get("enemies_frozen", 0) >= 30)
            cond("poison_master", d.get("poison_kills", 0) >= 30)
            cond("purifier", su.get("purify", 0) >= 10)
            cond("war_crier", d.get("war_cry_kills", 0) >= 50)
            # 元素/隐藏
            cond("elemental_master", d.get("has_flame_enchant", False) and d.get("has_frost_enchant", False) and d.get("has_poison_enchant", False))
            cond("fire_and_ice", d.get("has_flame_enchant", False) and d.get("has_frost_enchant", False))
            cond("debuff_collector", d.get("max_debuffs_at_once", 0) >= 5)
            # v2.22.13 恶搞成就「五毒俱全」：冰冻+燃烧+剧毒+恐惧+眩晕同时存在
            cond("five_debuffs", self._player_has_five_debuffs())
            # v2.22.13 救援/恶搞系列：队友钩爪事件（千钧一钩/与神抢人/友军之钩）
            try:
                self._check_teammate_grapple_achievements()
            except Exception:
                pass
            cond("burning_survivor", d.get("burning_survive_time", 0) >= 60)
            cond("bleeding_warrior", d.get("bleeding_kills", 0) >= 20)
            # 地狱铁人
            cond("iron_will", d.get("difficulty") == "地狱" and time_survived >= 480)
            # v2.0.12 补全实时结算：财富/本局得分/Boss/组合技/全武器/无伤
            cond("coin_rich", rd.get("total_coins_earned", 0) >= 1000)
            cond("millionaire", d.get("score", 0) >= 1000000)
            cond("wang_slayer", kb.get("boss_wang", 0) >= 1)
            cond("combo_master", len(rd.get("combo_unlocked", []) or []) >= 3)
            try:
                _owned_n = sum(1 for _w in self.records.get_owned_weapons()) if hasattr(self.records, "get_owned_weapons") else 0
                if _owned_n <= 0:
                    from weapons import WEAPONS
                    _owned_n = sum(1 for _wt in WEAPONS if self.records.is_weapon_owned(_wt))
            except Exception:
                _owned_n = 0
            cond("full_armory", _owned_n >= 13)
            cond("untouchable", d.get("damage_taken", 0) == 0 and time_survived >= 600)
        except Exception as e:
            logger.log_exception(e)

    def _save_collected_texts(self):
        """保存已收集的文本资料到文件"""
        import json
        try:
            save_path = "collected_texts.json"
            data = {"collected": list(self.collected_texts)}
            with open(save_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _load_collected_texts(self):
        """从文件加载已收集的文本资料"""
        import json
        try:
            save_path = "collected_texts.json"
            with open(save_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.collected_texts = set(data.get("collected", []))
        except Exception:
            self.collected_texts = set()

    def _apply_item_effect(self, item_type, player=None):
        p = player or self.player
        """应用特殊道具效果"""
        # 记录道具收集
        if self.session:
            self.session.add_item_collected()
        # 播放拾取音效
        self.assets.play_sound("pickup_item")
        # 兼容int类型（客户端同步过来的）
        if isinstance(item_type, int):
            try:
                item_type = ItemType(item_type)
            except:
                pass
        if item_type == ItemType.VACCINE:
            self.has_vaccine = True
            if self.session:
                self.session.set_got_vaccine(True)
            self.floating_texts.append(FloatingText(p.x, p.y - 40, "获得疫苗！", color=GREEN, lifetime=3.0))
        elif item_type == ItemType.HEALTH_PACK:
            p.heal(50)
            # v2.2.7 回血画面效果全模式（单人/双人/网络统一触发）
            try:
                self.particles.spawn_heal_particles(p.x, p.y, 16)
            except Exception:
                pass
            self.floating_texts.append(FloatingText(p.x, p.y - 40, "+50 HP", color=RED, lifetime=1.5))
        elif item_type == ItemType.AMMO_BOX:
            # 补充所有武器弹药
            for weapon in p.weapons:
                if hasattr(weapon, 'current_ammo') and weapon.current_ammo != "Inf":
                    weapon.current_ammo = weapon.max_ammo
            self.floating_texts.append(FloatingText(p.x, p.y - 40, "弹药补给", color=YELLOW, lifetime=1.5))
        elif item_type == ItemType.RACE_TIME:
            # v2.2.3 争分夺秒加时道具：拾取 +5s（非 TIMED 模式转为小量经验，避免浪费）
            try:
                if self.config.game_mode == GameMode.TIMED:
                    _hm = getattr(self, 'horde_manager', None)
                    if _hm is not None and hasattr(_hm, 'add_race_time'):
                        _hm.add_race_time(5.0)
                        self.race_last_gain = getattr(self, 'race_last_gain', 0) + 5
                        self.race_gain_timer = 1.4
                        self.floating_texts.append(FloatingText(p.x, p.y - 40, "+5 秒!", color=GOLD, lifetime=1.5))
                    else:
                        p.gain_exp(40)
                        self.floating_texts.append(FloatingText(p.x, p.y - 40, "+40 经验", color=GOLD, lifetime=1.5))
                else:
                    p.gain_exp(40)
                    self.floating_texts.append(FloatingText(p.x, p.y - 40, "+40 经验", color=GOLD, lifetime=1.5))
                self.assets.play_sound("pickup_coin")
                self.particles.spawn_explosion(p.x, p.y, (255, 215, 60), 14)
            except Exception:
                p.gain_exp(40)
        elif item_type == ItemType.SPEED_BOOST:
            p.buff_manager.add_buff(BuffType.SPEED_BOOST, duration=10.0)
            self.floating_texts.append(FloatingText(p.x, p.y - 40, "速度提升！", color=BLUE, lifetime=2.0))
        elif item_type == ItemType.DAMAGE_BOOST:
            p.buff_manager.add_buff(BuffType.DAMAGE_BOOST, duration=10.0)
            self.floating_texts.append(FloatingText(p.x, p.y - 40, "伤害提升！", color=ORANGE, lifetime=2.0))
        elif item_type == ItemType.SHIELD_REPAIR:
            if p.riot_gear.equipped:
                p.riot_gear.viewing_window_hp = min(
                    p.riot_gear.max_viewing_window_hp,
                    p.riot_gear.viewing_window_hp + 50
                )
                p.riot_gear.shield_broken = False
                self.floating_texts.append(FloatingText(p.x, p.y - 40, "盾牌修复！", color=BLUE, lifetime=2.0))
        elif item_type == ItemType.WEAPON_BOX:
            # 武器箱：不再掉落武器，改为金币+经验奖励（武器由局外商店购买解锁）
            coin = random.randint(30, 60)
            try:
                self.records.add_coins(coin)
                self.floating_texts.append(FloatingText(p.x, p.y - 40, f"武器箱: +{coin}金币!", color=(200, 160, 80), lifetime=3.0))
            except Exception:
                pass
            p.gain_exp(50)
            self.assets.play_sound("pickup_weapon_box")
            self.particles.spawn_explosion(p.x, p.y, (200, 160, 80), 15)

            # 概率掉落可拾取文本资料
            try:
                from codex import PICKABLE_TEXTS
                uncollected = [tid for tid in PICKABLE_TEXTS if tid not in self.collected_texts]
                if uncollected and random.random() < 0.35:
                    text_id = random.choice(uncollected)
                    tx = p.x + random.randint(-50, 50)
                    ty = p.y + random.randint(-50, 50)
                    self.text_items.append(TextItem(tx, ty, text_id))
            except Exception:
                pass
        elif item_type == ItemType.TREASURE_CHEST:
            # 宝箱：多重奖励
            if self.session:
                self.session.add_chest_opened()
            rewards = []
            # 1. 金币（不再掉落武器，武器由局外商店购买解锁）
            coin = random.randint(40, 80)
            try:
                self.records.add_coins(coin)
            except Exception:
                pass
            rewards.append(f"+{coin}金币")
            # 2. 大量经验
            p.gain_exp(100)
            rewards.append("+100经验")
            # 3. 治疗
            p.heal(30)
            rewards.append("+30HP")
            # 4. 随机符文（局内永久buff，使用新符文系统）
            luck = self.rune_manager.get_bonus("drop_rate_mult") if hasattr(self, 'rune_manager') else 0
            rune_type = random_rune(luck_bonus=luck)
            if hasattr(self, 'rune_manager') and self._gain_rune(rune_type):
                cfg = RUNE_CONFIG[rune_type]
                rewards.append(f"符文: {cfg['name']}")
                self._apply_rune_bonuses()
            else:
                rewards.append("符文(已满)")
            # 5. 弹药补给
            for weapon in p.weapons:
                if hasattr(weapon, 'current_ammo') and weapon.current_ammo != "Inf":
                    weapon.current_ammo = weapon.max_ammo
            if self.session:
                self.session.add_weapon_collected()
                self.session.add_score(500)
            p.score += 500
            self.assets.play_sound("pickup_treasure")
            self.particles.spawn_explosion(p.x, p.y, (255, 215, 0), 30)
            self.particles.spawn(p.x, p.y, (255, 255, 200), 20)
            reward_text = "宝箱: " + ", ".join(rewards[:3])

            # 6. 概率掉落可拾取文本资料
            try:
                from codex import PICKABLE_TEXTS
                uncollected = [tid for tid in PICKABLE_TEXTS if tid not in self.collected_texts]
                if uncollected and random.random() < 0.6:
                    text_id = random.choice(uncollected)
                    tx = p.x + random.randint(-60, 60)
                    ty = p.y + random.randint(-60, 60)
                    self.text_items.append(TextItem(tx, ty, text_id))
            except Exception:
                pass
            self.floating_texts.append(FloatingText(p.x, p.y - 50, reward_text, color=(255, 215, 0), lifetime=4.0))

        elif item_type == ItemType.SKILL_SLOT:
            # 技能槽扩展：升级时多一个技能选项
            if not hasattr(p, 'skill_slot_count'):
                p.skill_slot_count = 3
            p.skill_slot_count += 1
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                f"技能槽+1！(当前{p.skill_slot_count}选1)", color=GOLD, lifetime=3.0))
            self.assets.play_sound("pickup_skill_slot")
            self.particles.spawn_explosion(p.x, p.y, GOLD, 25)

        elif item_type == ItemType.BUFF_CHARM:
            # 护符：随机获得一个强力正面buff
            buff_choices = [BuffType.EMPOWER, BuffType.GHOST, BuffType.THORNS,
                           BuffType.BLOOD_FRENZY, BuffType.INVINCIBLE, BuffType.BERSERK]
            chosen = random.choice(buff_choices)
            p.buff_manager.add_buff(chosen, duration=20.0)
            from buff import BUFF_CONFIGS
            buff_name = BUFF_CONFIGS[chosen]["name"]
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                f"护符: {buff_name}!", color=CYAN, lifetime=3.0))
            self.assets.play_sound("pickup_buff_charm")
            self.particles.spawn_explosion(p.x, p.y, CYAN, 20)

        elif item_type == ItemType.INCENDIARY:
            # 燃烧弹：添加到投掷物库存
            if not hasattr(p, 'throwables'):
                p.throwables = {}
            p.throwables["incendiary"] = p.throwables.get("incendiary", 0) + 2
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                "燃烧弹 x2！(按Q投掷)", color=FIRE_ORANGE, lifetime=3.0))
            self.assets.play_sound("pickup_grenade")
            self.particles.spawn_explosion(p.x, p.y, FIRE_ORANGE, 15)

        elif item_type == ItemType.SMOKE_GRENADE:
            # 烟雾弹
            if not hasattr(p, 'throwables'):
                p.throwables = {}
            p.throwables["smoke"] = p.throwables.get("smoke", 0) + 2
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                "烟雾弹 x2！(按Q投掷)", color=SMOKE_GRAY, lifetime=3.0))
            self.assets.play_sound("pickup_grenade")
            self.particles.spawn_explosion(p.x, p.y, SMOKE_GRAY, 15)

        elif item_type == ItemType.MINE:
            # v2.17.0：反步兵地雷——进投掷物库存，按 Q 投出去就地埋设
            if not hasattr(p, 'throwables'):
                p.throwables = {}
            p.throwables["mine"] = p.throwables.get("mine", 0) + 2
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                "反步兵地雷 x2！(按Q布设)", color=(200, 220, 180), lifetime=3.0))
            self.assets.play_sound("pickup_grenade")
            self.particles.spawn_explosion(p.x, p.y, (150, 170, 140), 14)

        elif item_type == ItemType.CLUSTER_BOMB:
            # 集束炸弹
            if not hasattr(p, 'throwables'):
                p.throwables = {}
            p.throwables["cluster"] = p.throwables.get("cluster", 0) + 1
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                "集束炸弹 x1！(按Q投掷)", color=ORANGE, lifetime=3.0))
            self.assets.play_sound("pickup_grenade")
            self.particles.spawn_explosion(p.x, p.y, ORANGE, 20)

        elif item_type == ItemType.EMP_GRENADE:
            # EMP脉冲弹
            if not hasattr(p, 'throwables'):
                p.throwables = {}
            p.throwables["emp"] = p.throwables.get("emp", 0) + 2
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                "EMP脉冲弹 x2！(按Q投掷)", color=CYAN, lifetime=3.0))
            self.assets.play_sound("pickup_grenade")
            self.particles.spawn_explosion(p.x, p.y, CYAN, 15)

        elif item_type in (ItemType.ARMOR_1, ItemType.ARMOR_2, ItemType.ARMOR_3,
                           ItemType.ARMOR_4, ItemType.ARMOR_5):
            # v2.9.31 地面护甲：1~5 级，拾取同级=修补、更高级=替换
            _lv = getattr(item_type, "name", "").split("_")[-1]
            try:
                _lv = int(_lv)
            except Exception:
                _lv = 1
            try:
                _equipped = p.equip_armor(_lv)
            except Exception:
                _equipped = False
            _lvl_now = int(getattr(p, "armor_level", 0) or 0)
            if _equipped:
                self.floating_texts.append(FloatingText(
                    p.x, p.y - 40, f"装备 {_lvl_now} 级护甲!", color=(180, 220, 255), lifetime=2.4))
                self.particles.spawn_explosion(p.x, p.y, (150, 200, 255), 14)
            else:
                self.floating_texts.append(FloatingText(
                    p.x, p.y - 40, f"护甲已修补（{_lvl_now} 级）", color=(150, 220, 180), lifetime=2.0))
            self.assets.play_sound("pickup_item")

        elif item_type == ItemType.ARMOR_REPAIR:
            _cur = int(getattr(p, "armor_level", 0) or 0)
            if _cur <= 0:
                self.floating_texts.append(FloatingText(
                    p.x, p.y - 40, "没有护甲可修补", color=GRAY, lifetime=1.6))
            else:
                _add = p.repair_armor(p.armor_max_durability * 0.6)
                self.floating_texts.append(FloatingText(
                    p.x, p.y - 40, f"护甲修补 +{int(_add)} 耐久", color=(120, 230, 170), lifetime=2.2))

        elif item_type == ItemType.ARMOR_UPGRADE:
            _cur = int(getattr(p, "armor_level", 0) or 0)
            if _cur <= 0:
                self.floating_texts.append(FloatingText(
                    p.x, p.y - 40, "没有护甲可升级（先捡护甲）", color=GRAY, lifetime=1.8))
            elif _cur >= 6:
                p.repair_armor(p.armor_max_durability)
                self.floating_texts.append(FloatingText(
                    p.x, p.y - 40, "顶级护甲已回满耐久", color=GOLD, lifetime=2.2))
            else:
                p.upgrade_armor()
                self.floating_texts.append(FloatingText(
                    p.x, p.y - 40, f"护甲升级 → {int(getattr(p, 'armor_level', 0))} 级！", color=GOLD, lifetime=2.6))
                self.assets.play_sound("level_up")
                self.particles.spawn_explosion(p.x, p.y, GOLD, 20)

        elif item_type == ItemType.RUNE:
            # 符文：局内永久buff
            luck = self.rune_manager.get_bonus("drop_rate_mult") if hasattr(self, 'rune_manager') else 0
            rune_type = random_rune(luck_bonus=luck)
            if hasattr(self, 'rune_manager') and self._gain_rune(rune_type):
                cfg = RUNE_CONFIG[rune_type]
                self.floating_texts.append(FloatingText(p.x, p.y - 40,
                    f"获得符文: {cfg['name']}!", color=cfg['color'], lifetime=3.5))
                self.assets.play_sound("level_up")
                self.particles.spawn_explosion(p.x, p.y, cfg['color'], 20)
                # 立即应用属性加成
                self._apply_rune_bonuses()
            else:
                self.floating_texts.append(FloatingText(p.x, p.y - 40,
                    "符文已达上限！", color=GRAY, lifetime=2.0))

        elif item_type == ItemType.GOLDEN_CHEST:
            # 黄金宝箱：必出符文+大量资源
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                "黄金宝箱开启！", color=GOLD, lifetime=2.5))
            self.assets.play_sound("level_up")
            # 必出1-2枚符文
            luck = self.rune_manager.get_bonus("drop_rate_mult") if hasattr(self, 'rune_manager') else 0
            rune_count = 2 if random.random() < 0.3 + luck else 1
            for _ in range(rune_count):
                rune_type = random_rune(luck_bonus=luck + 0.5)  # 黄金宝箱提升稀有度
                if hasattr(self, 'rune_manager'):
                    self._gain_rune(rune_type)
                    cfg = RUNE_CONFIG[rune_type]
                    self.floating_texts.append(FloatingText(p.x, p.y - 70,
                        f"符文: {cfg['name']}!", color=cfg['color'], lifetime=3.0))
            # 大量资源
            p.hp = min(p.max_hp, p.hp + 50)
            # v2.2.7 回血画面效果全模式
            try:
                self.particles.spawn_heal_particles(p.x, p.y, 14)
            except Exception:
                pass
            if hasattr(p, 'ammo'):
                for w in p.weapons:
                    if hasattr(w, 'ammo') and w.ammo is not None:
                        w.ammo = getattr(w, 'max_ammo', w.ammo + 30)
            self.floating_texts.append(FloatingText(p.x, p.y - 100,
                "生命+50, 弹药全满!", color=GREEN, lifetime=2.5))
            self.particles.spawn_explosion(p.x, p.y, GOLD, 30)
            if hasattr(self, '_apply_rune_bonuses'):
                self._apply_rune_bonuses()

        elif item_type == ItemType.MYSTERY_BOX:
            # 神秘盒：随机效果（可能好可能坏）
            self.assets.play_sound("pickup_grenade")
            effects = [
                ("good", "full_heal", "神秘盒: 生命全满!", GREEN),
                ("good", "max_hp_up", "神秘盒: 最大生命+20!", GREEN),
                ("good", "damage_up", "神秘盒: 伤害永久+10%!", ORANGE),
                ("good", "speed_up", "神秘盒: 移速永久+10%!", CYAN),
                ("good", "rune", "神秘盒: 获得符文!", GOLD),
                ("good", "ammo", "神秘盒: 弹药全满!", YELLOW),
                ("bad", "damage", "神秘盒: 受到20点伤害!", RED),
                ("bad", "slow", "神秘盒: 移速降低5秒!", BLUE),
                ("bad", "zombies", "神秘盒: 引来一群僵尸!", RED),
            ]
            effect = random.choice(effects)
            etype, ekind, emsg, ecolor = effect
            self.floating_texts.append(FloatingText(p.x, p.y - 40,
                emsg, color=ecolor, lifetime=3.0))
            if etype == "good":
                if ekind == "full_heal":
                    p.hp = p.max_hp
                elif ekind == "max_hp_up":
                    p.max_hp += 20
                    p.hp += 20
                elif ekind == "damage_up":
                    p.damage_mult = getattr(p, 'damage_mult', 1.0) + 0.10
                elif ekind == "speed_up":
                    p.speed_mult = getattr(p, 'speed_mult', 1.0) + 0.10
                elif ekind == "rune":
                    if hasattr(self, 'rune_manager'):
                        rt = random_rune()
                        self._gain_rune(rt)
                        self._apply_rune_bonuses()
                elif ekind == "ammo":
                    for w in p.weapons:
                        if hasattr(w, 'ammo') and w.ammo is not None:
                            w.ammo = getattr(w, 'max_ammo', w.ammo + 30)
            else:
                if ekind == "damage":
                    p.hp -= 20
                elif ekind == "slow":
                    if hasattr(self, 'buff_manager'):
                        self.buff_manager.add_buff(BuffType.SLOW, 5.0)
                elif ekind == "zombies":
                    # 在玩家周围生成5只普通僵尸
                    for _ in range(5):
                        angle = random.uniform(0, math.pi * 2)
                        dist = random.uniform(150, 250)
                        zx = p.x + math.cos(angle) * dist
                        zy = p.y + math.sin(angle) * dist
                        from entities import Enemy, EnemyType
                        self.enemies.append(Enemy(zx, zy, EnemyType.ZOMBIE, 1, self.config.difficulty))
            self.particles.spawn_explosion(p.x, p.y, PURPLE, 15)

    def _load_permanent_runes(self):
        """符文不跨局永久保存：本局从0开始，不加载跨局存档（符文本局获得/升级/重置）"""
        if not hasattr(self, 'rune_manager'):
            return
        # 符文改为局内：不再从跨局存档加载永久符文
        self.rune_manager.load_permanent({})

    def _gain_rune(self, rune_type):
        """获得/升级一枚符文：仅升级本局层数（不跨局保存）"""
        if not hasattr(self, 'rune_manager'):
            return False
        if not self.rune_manager.upgrade_rune(rune_type):
            return False
        # 符文不跨局：移除跨局永久存档同步
        return True

    def _apply_rune_bonuses(self):
        """应用所有符文的属性加成到玩家"""
        if not hasattr(self, 'rune_manager') or not hasattr(self, 'player') or self.player is None:
            return
        rm = self.rune_manager
        # 保存基础值（只在第一次应用时保存）
        if not hasattr(self.player, '_rune_base_max_hp'):
            self.player._rune_base_max_hp = self.player.max_hp
            self.player._rune_base_damage_mult = getattr(self.player, 'damage_mult', 1.0)
            self.player._rune_base_speed_mult = getattr(self.player, 'speed_mult', 1.0)
            self.player._rune_base_crit_chance = getattr(self.player, 'crit_chance', 0.05)
            self.player._rune_base_crit_damage = getattr(self.player, 'crit_damage_mult', 1.5)
            self.player._rune_base_lifesteal = getattr(self.player, 'lifesteal', 0.0)
            self.player._rune_base_armor = getattr(self.player, 'armor', 0)
            self.player._rune_base_fire_rate = getattr(self.player, 'fire_rate_mult', 1.0)
            self.player._rune_base_crit_damage = getattr(self.player, 'crit_damage', 1.5)
            self.player._rune_base_regen = getattr(self.player, 'regen_rate', 0.0)
        # 应用加成
        self.player.max_hp = self.player._rune_base_max_hp + rm.get_bonus("max_hp")
        self.player.damage_mult = self.player._rune_base_damage_mult + rm.get_bonus("damage_mult")
        self.player.speed_mult = self.player._rune_base_speed_mult + rm.get_bonus("speed_mult")
        self.player.crit_chance = self.player._rune_base_crit_chance + rm.get_bonus("crit_chance")
        self.player.crit_damage_mult = self.player._rune_base_crit_damage + rm.get_bonus("crit_damage_mult")
        # 暗影符文：暴击伤害倍率实际生效（攻击命中用crit_damage计算暴击伤害）
        self.player.crit_damage = self.player._rune_base_crit_damage + rm.get_bonus("crit_damage_mult")
        self.player.lifesteal = self.player._rune_base_lifesteal + rm.get_bonus("lifesteal")
        # v2.9.31：符文护甲改为独立加成层，不再覆盖装备护甲换算值
        self.player.armor_rune_bonus = max(0.0, self.player._rune_base_armor + rm.get_bonus("armor"))
        self.player.armor = self.player.get_armor_reduction()
        self.player.fire_rate_mult = self.player._rune_base_fire_rate + rm.get_bonus("fire_rate_mult")
        # 再生符文：每秒回血实际生效（player.update按regen_rate回血）
        self.player.regen_rate = self.player._rune_base_regen + rm.get_bonus("regen")
        # 泰坦符文：体型增大15%（渲染用，碰撞仍用原size）
        titan_stacks = rm.get_stacks(RuneType.TITAN)
        base_size = getattr(self.player, '_rune_base_size', self.player.size)
        if not hasattr(self.player, '_rune_base_size'):
            self.player._rune_base_size = self.player.size
        self.player.render_size = int(base_size * (1.0 + 0.15 * titan_stacks))

    def _apply_rune_elemental_on_hit(self, enemy, base_damage=1.0):
        """玩家攻击命中敌人时应用元素符文效果（火焰/冰霜/毒素/雷电）"""
        if not hasattr(self, 'rune_manager') or enemy is None or not getattr(enemy, 'alive', False):
            return
        try:
            rm = self.rune_manager
            if rm.has_elemental("fire"):
                enemy.apply_buff(BuffType.BURN, duration=3.0)
            if rm.has_elemental("frost"):
                enemy.apply_buff(BuffType.SLOW, duration=2.0)
            if rm.has_elemental("poison"):
                enemy.apply_buff(BuffType.POISON, duration=5.0)
            if rm.has_elemental("thunder"):
                self._rune_thunder_chain(enemy, base_damage)
        except Exception:
            pass

    def _rune_thunder_chain(self, enemy, base_damage):
        """雷电符文：攻击命中时触发连锁闪电，跳跃到附近敌人（最多3次）"""
        try:
            stacks = self.rune_manager.get_stacks(RuneType.THUNDER)
            hit = [enemy]
            src = enemy
            dmg = max(1.0, base_damage * (0.5 + 0.25 * stacks))
            jumps = min(3, 1 + stacks)
            for _ in range(jumps):
                candidates = [e for e in self.enemies
                              if e not in hit and getattr(e, 'alive', False)
                              and math.hypot(e.x - src.x, e.y - src.y) < 220]
                if not candidates:
                    break
                tgt = min(candidates, key=lambda e: math.hypot(e.x - src.x, e.y - src.y))
                tgt.take_damage(dmg)
                self.damage_numbers.append(DamageNumber(tgt.x, tgt.y, dmg, is_crit=False, damage_type="thunder"))
                self.particles.spawn(tgt.x, tgt.y, YELLOW, 8, (2, 5), (-3, 3), (0.2, 0.4))
                hit.append(tgt)
                src = tgt
                dmg *= 0.7
        except Exception:
            pass

    def _vampire_heal(self, amount, sx=None, sy=None, player=None):
        """吸血符文：造成伤害时按lifesteal回复生命值（v2.1.8：加血滴/绿光画面效果）"""
        try:
            p = player if player is not None else self.player
            ls = getattr(p, 'lifesteal', 0.0)
            if ls > 0 and amount > 0:
                healed = int(amount * ls)
                if healed <= 0:
                    return
                p.heal(healed)
                # 画面效果：血滴从伤害点飞向玩家 + 玩家身上绿色回光
                if sx is None or sy is None:
                    sx, sy = p.x, p.y
                _ps = getattr(self, 'particles', None)
                if _ps is not None:
                    dx, dy = p.x - sx, p.y - sy
                    d = math.hypot(dx, dy) or 1.0
                    _ps.spawn_particle(sx, sy, dx / d * random.uniform(60, 120),
                                      dy / d * random.uniform(60, 120),
                                      (230, 40, 40), 0.4, 3)
                    _ps.spawn_particle(sx, sy, dx / d * random.uniform(60, 120),
                                      dy / d * random.uniform(60, 120),
                                      (255, 90, 90), 0.5, 4)
                    _ps.spawn_heal_particles(p.x, p.y - 10, 8)
                _ft = getattr(self, 'floating_texts', None)
                if _ft is not None:
                    _ft.append(FloatingText(p.x, p.y - 28, f"+{healed}", color=(120, 255, 120), lifetime=0.8))
        except Exception:
            pass

    def _codex_unlock_toast(self, unlocked, label):
        """图鉴新解锁时实时弹出提示（v2.0.12：敌人英文名映射为中文名）"""
        if unlocked:
            try:
                from codex import MONSTER_CODEX
                cn = MONSTER_CODEX.get(label, {}).get("name", "")
                if cn:
                    label = cn
            except Exception:
                pass
            self.ach_toast_queue.append({"key": "codex", "name": label, "desc": "已收录进图鉴",
                                            "timer": 3.0, "kind": "codex", "born": time.time()})

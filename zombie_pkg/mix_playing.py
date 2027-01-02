# -*- coding: utf-8 -*-
"""PlayingMixin - 由 game.py 自动拆分，逻辑等价"""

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
from ai_pkg.zombie_ai import SupportTarget as _SupportTarget
import updater


def projectile_enemy_order(proj, enemies):
    """v2.12.0：高速/穿透弹的命中结算顺序。

    按目标在弹道方向上的投影距离由近到远排序。否则先进了远处目标、
    把 pierce 次数耗光，弹道近处的僵尸就会整只漏伤（弑星者最明显）。
    """
    try:
        _vx = float(getattr(proj, 'vx', 0.0) or 0.0)
        _vy = float(getattr(proj, 'vy', 0.0) or 0.0)
        _spd = math.hypot(_vx, _vy)
        if _spd <= 0:
            return enemies
        if int(getattr(proj, 'pierce', 1) or 1) <= 1 and _spd < 55:
            return enemies
        _px = float(getattr(proj, 'x', 0.0) or 0.0)
        _py = float(getattr(proj, 'y', 0.0) or 0.0)
        return sorted(enemies,
                      key=lambda e: ((float(getattr(e, 'x', 0.0) or 0.0) - _px) * _vx
                                     + (float(getattr(e, 'y', 0.0) or 0.0) - _py) * _vy) / _spd)
    except Exception:
        return enemies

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

class PlayingMixin:
    # v2.2.6：救援平衡参数（防"挨得近无限互救根本死不掉"）
    RESCUE_COOLDOWN = 15.0      # 被救活后再次可被救援的冷却（秒）
    # v2.8.8：合作模式倒地时间 20s → 45s（原时长太短，队友根本来不及赶到）
    # 保留为旧常量/旧测试兼容；v2.22.8 起实际走下面两阶段计时。
    DOWNED_DEATH_TIME = 45.0    # （已废弃）旧版倒地总超时
    # v2.22.8 倒地两阶段（用户定制）：
    #   阶段一 倒地爬行 30s：可缓慢爬行，可被救援；
    #   30s 未救起 → 阶段二 濒死 60s：无法爬行，仍可被救援；
    #   每场对局每个玩家只有一次进入濒死的机会（整场计数，跨复活保留，开新局重置），
    #   机会已用后，阶段一超时直接阵亡；濒死 60s 仍未救起也阵亡。
    CRAWL_DOWN_TIME = 30.0
    BLEEDOUT_TIME = 60.0

    def _dying_used_tags(self):
        """本场已用过「濒死机会」的玩家标签集合（整场一次，跨复活保留）。

        注意：存储属性必须叫 _dying_used_tag_set，不能与本方法同名，
        否则 start_game 赋值集合后会把方法覆盖，调用即 TypeError: 'set' object is not callable。
        """
        _s = getattr(self, "_dying_used_tag_set", None)
        if not isinstance(_s, set):
            _s = set()
            self._dying_used_tag_set = _s
        return _s

    def _dying_chance_used(self, p):
        try:
            _tag = self.tag_of(p) if hasattr(self, "tag_of") else "P1"
        except Exception:
            _tag = "P1"
        return str(_tag) in self._dying_used_tags() or bool(getattr(p, "dying_chance_used", False))

    def _consume_dying_chance(self, p):
        try:
            _tag = self.tag_of(p) if hasattr(self, "tag_of") else "P1"
        except Exception:
            _tag = "P1"
        self._dying_used_tags().add(str(_tag))
        try:
            p.dying_chance_used = True
        except Exception:
            pass

    def _permanently_kill(self, p, reason="救援超时，未能生还..."):
        """统一的永久阵亡结算（倒地/濒死超时、无人救援）。"""
        p.downed = False
        p.bleedout = False
        p.alive = False
        p.permanently_dead = True
        p.rescue_progress = 0.0
        try:
            self.floating_texts.append(FloatingText(
                p.x, p.y - 40, reason, color=(200, 60, 60), lifetime=2.5))
            self.assets.play_sound_random(["player_hurt", "hurt"])
        except Exception:
            pass
        try:
            self._spawn_player_death_fx(p)
            self._reset_touch_state_for(self.tag_of(p) if hasattr(self, 'tag_of') else 'P1')
            self._reset_weapons_reload(p)
        except Exception:
            pass

    def _enter_bleedout(self, p):
        """阶段一超时：若本场还有濒死机会则进入 60s 濒死，否则直接阵亡。返回是否进入濒死。"""
        if self._dying_chance_used(p):
            self._permanently_kill(p, "已无濒死机会，未能生还...")
            return False
        self._consume_dying_chance(p)
        p.bleedout = True
        p.bleedout_timer = 0.0
        p.downed_timer = self.CRAWL_DOWN_TIME
        p.rescue_progress = 0.0
        try:
            self.floating_texts.append(FloatingText(
                p.x, p.y - 44, "濒死！60秒内仍可被救起", color=(255, 120, 120), lifetime=2.6))
            self.assets.play_sound_random(["player_hurt", "hurt"])
        except Exception:
            pass
        return True

    def _team_has_survivor(self, team_id=None):
        """v2.9.19：同阵营是否还有存活玩家（**含 AI**）。

        用户要求：玩家自己死了，只要同阵营还有 AI 活着，本局就继续。
        旧版只看 p1/p2，AI 在 P3~P10 完全不参与胜负判定。
        """
        try:
            if team_id is None:
                team_id = int(getattr(getattr(self, 'player', None), 'team_id', 0) or 0)
            for _p in self._all_players():
                if _p is None:
                    continue
                if int(getattr(_p, 'team_id', 0) or 0) != int(team_id):
                    continue
                # 永久死亡：若生前召唤的机动支援兵还在，阵营仍有战力（可救援/可获胜）
                if getattr(_p, 'permanently_dead', False):
                    if self._friendly_support_of(_p):
                        return True
                    continue
                # 活着站立，或倒地爬行 / 濒死待救，都算阵营仍在局内。
                # （无人可救援时会在救援流程里立即永久阵亡，不会长期挂着。）
                return True
            # 兜底：所有玩家都已永久死亡，但该阵营仍有存活的机动支援兵
            # （v2.22.8：支援兵算正式阵营单位，可单独获胜）。
            for _u in list(getattr(self, "support_units", []) or []):
                if not _u.get("alive", True):
                    continue
                if int(_u.get("team", _u.get("team_id", 0)) or 0) == int(team_id):
                    return True
            return False
        except Exception:
            return False

    def _watch_player_deaths(self):
        """v2.11.0：阵亡过渡的兜底触发器（不依赖救援系统的分支）。

        `_update_rescue` 的 PvP / 团灭 / AI 分支都可能提前 return，导致 P2 死亡时
        一次 `_spawn_player_death_fx` 都没调用 —— 实机表现就是"队友凭空消失"。
        这里按「上一帧活着、这一帧死了」独立检测，任何人阵亡都必有一次过渡。
        """
        try:
            _seen = getattr(self, "_death_fx_seen", None)
            if not isinstance(_seen, dict):
                _seen = {}
                self._death_fx_seen = _seen
            for _p in self.registered_players():
                if _p is None:
                    continue
                _k = id(_p)
                _dead = (not getattr(_p, "alive", True)) and not getattr(_p, "downed", False)
                if _dead:
                    if not _seen.get(_k, False):
                        _seen[_k] = True
                        self._spawn_player_death_fx(_p)
                elif getattr(_p, "alive", True):
                    _seen[_k] = False
        except Exception:
            pass

    def _spawn_player_death_fx(self, p, downed=False):
        """v2.10.9：同屏双人阵亡过渡 —— 在死亡点留下红/黄冲击环 + 墓碑光柱。

        旧版玩家一死直接从渲染里消失，同屏另一人只看到人凭空没了，
        分屏那边也没有任何"队友倒了/对手死了"的反馈。
        """
        try:
            if not hasattr(self, "player_death_fx"):
                self.player_death_fx = []
            import pygame as _pg
            self.player_death_fx.append({
                "x": float(p.x), "y": float(p.y),
                "born": _pg.time.get_ticks(),
                "t": 0.0, "dur": 1.9,
                "tag": self.tag_of(p) if hasattr(self, "tag_of") else "P?",
                "downed": bool(downed),
            })
            if len(self.player_death_fx) > 8:
                del self.player_death_fx[:-8]
            try:
                self.particles.spawn_explosion(p.x, p.y, (240, 80, 80), 26)
                self.camera.shake(7, 0.3)
            except Exception:
                pass
        except Exception:
            pass

    def _friendly_support_of(self, p):
        """该玩家（同阵营）还活着的机动支援单位。"""
        _out = []
        try:
            _team = int(getattr(p, "team_id", 0) or 0)
            for _u in list(getattr(self, "support_units", []) or []):
                if not _u.get("alive", True):
                    continue
                if int(_u.get("team", _u.get("team_id", 0)) or 0) != _team:
                    continue
                _out.append(_u)
        except Exception:
            pass
        return _out

    def _friendly_medic_of(self, p):
        """v2.22.8：该玩家同阵营、仍在场上的战地医疗机器人（可自动前来救援）。"""
        _out = []
        try:
            _team = int(getattr(p, "team_id", 0) or 0)
            for _pod in list(getattr(self, "medic_pods", []) or []):
                if _pod.get("timer", 0.0) <= 0:
                    continue
                _pt = _pod.get("team")
                if _pt is None:
                    _owner = _pod.get("owner")
                    _pt = getattr(_owner, "team_id", 0) if _owner is not None else 0
                if int(_pt or 0) != _team:
                    continue
                _out.append(_pod)
        except Exception:
            pass
        return _out

    # ==================== v2.19.0 援军救援 / 拖行 ====================
    def _drag_downed_player(self, p, supports, dt):
        """支援兵拖着倒地的玩家撤退（边拖边救）。

        旧版 v2.18.0 的救援只是"士兵站到 44px 内、进度条自己涨"——
        人躺着不动，尸群照样围上来把人撕了。现在士兵会**拖**：朝远离最近威胁的
        方向缓慢平移（约 62px/s），同时保留救援进度。
        """
        try:
            _threats = []
            for _e in list(getattr(self, "enemies", []) or [])[:120]:
                if not getattr(_e, "alive", True):
                    continue
                _dx = float(_e.x) - float(p.x)
                _dy = float(_e.y) - float(p.y)
                if _dx * _dx + _dy * _dy <= 260.0 * 260.0:
                    _threats.append((_dx, _dy))
            _vx = _vy = 0.0
            for _dx, _dy in _threats:
                _d = math.hypot(_dx, _dy) or 1.0
                _vx -= _dx / _d
                _vy -= _dy / _d
            if _threats:
                _n = math.hypot(_vx, _vy)
                if _n < 1e-3:
                    _vx, _vy = 0.0, 0.0
                else:
                    _vx, _vy = _vx / _n, _vy / _n
            else:
                # 没有威胁：往最近的士兵方向被拽（看上去就是"被人架着走"）
                _best = None
                _bd = 1e9
                for _u in supports:
                    _dd = math.hypot(float(_u.get("x", 0)) - p.x, float(_u.get("y", 0)) - p.y)
                    if _dd < _bd:
                        _bd = _dd
                        _best = _u
                if _best is not None and _bd > 34.0:
                    _dx = float(_best.get("x", 0)) - p.x
                    _dy = float(_best.get("y", 0)) - p.y
                    _d = math.hypot(_dx, _dy) or 1.0
                    _vx, _vy = _dx / _d, _dy / _d
            _spd = 62.0
            p.x += _vx * _spd * dt
            p.y += _vy * _spd * dt
            p._dragged_by_support = True
            p._drag_dir = (_vx, _vy)
            # 拖痕（少量尘土，别把粒子池打满）
            if not hasattr(self, "_drag_dust_t"):
                self._drag_dust_t = 0.0
            self._drag_dust_t += dt
            if self._drag_dust_t >= 0.22:
                self._drag_dust_t = 0.0
                try:
                    self.particles.spawn(float(p.x), float(p.y) + 10, (150, 140, 120),
                                         2, speed=26, lifetime=0.45, size=2)
                except Exception:
                    pass
        except Exception:
            pass

    def _last_stand_rescue(self, dt):
        """单人模式的援军救援。返回 True = 还在救（本局继续），False = 该判死了。

        口径（用户定的）：
          * 阵营生前召唤的机动支援兵还在 → 不立刻结束，士兵优先过来拖人；
          * 士兵全灭而你仍倒地 → 结束；
          * 人已死透但士兵还在 → 让他们打（返回 True，由他们在场上顶着，不结算）。
        """
        _p = getattr(self, "player", None)
        if _p is None:
            return False
        _su = self._friendly_support_of(_p)
        if not _su:
            # 兜底：按"召唤者"归属认人（阵营号万一被改过也不会把援军判没）
            _su = [_u for _u in (getattr(self, "support_units", None) or [])
                   if _u.get("alive", True) and _u.get("owner") is _p]
        if not _su:
            return False
        # 已经永久死亡但援军还在：让他们继续打，别结算
        if getattr(_p, "permanently_dead", False):
            return True
        if not getattr(_p, "downed", False):
            _p.downed = True
            _p.alive = False
            _p.downed_timer = 0.0
            _p.bleedout = False
            _p.bleedout_timer = 0.0
            _p.rescue_progress = 0.0
            _p.last_rescue_time = -999.0
            try:
                self.floating_texts.append(FloatingText(
                    _p.x, _p.y - 42, "倒地！援军正在扑过来...", color=(240, 230, 120), lifetime=2.2))
                self.assets.play_sound_random(["player_hurt", "hurt"])
            except Exception:
                pass
            try:
                self._spawn_player_death_fx(_p, downed=True)
            except Exception:
                pass
        _p.downed_timer += dt
        _near = False
        for _u in _su:
            try:
                if math.hypot(float(_u.get("x", 0)) - _p.x, float(_u.get("y", 0)) - _p.y) < 96.0:
                    _near = True
                    break
            except Exception:
                continue
        if _near:
            _p.rescue_progress += dt * 1.15
            self._drag_downed_player(_p, _su, dt)
        else:
            _p.rescue_progress = max(0.0, _p.rescue_progress - dt * 0.35)
        # 拖行中也算体力流失，但比"没人管"慢得多
        # v2.22.8：30s 爬行 → 60s 濒死（整场仅一次）；超时永久阵亡，援军继续作战
        if getattr(_p, "bleedout", False):
            _p.bleedout_timer += dt
            if _p.bleedout_timer >= self.BLEEDOUT_TIME:
                self._permanently_kill(_p, "拖不回来了...")
                return True     # 士兵还在，让他们继续打
        elif _p.downed_timer >= self.CRAWL_DOWN_TIME:
            if not self._enter_bleedout(_p):
                return True
        if _p.rescue_progress >= 2.5:
            _p.downed = False
            _p.bleedout = False
            _p.bleedout_timer = 0.0
            _p.alive = True
            _p.permanently_dead = False
            _p.hp = int(_p.max_hp * 0.5)
            _p.rescue_progress = 0.0
            _p.last_rescue_time = time.monotonic()
            # v2.22.13 火线救兵：单人倒地时由机动支援士兵拖起
            try:
                self._unlock_achievement("rescue_soldier")
            except Exception:
                pass
            try:
                self._apply_rescue_buff(_p)
            except Exception:
                pass
            try:
                self.floating_texts.append(FloatingText(
                    _p.x, _p.y - 44, "援军把你就地拖起来了！", color=(150, 230, 160), lifetime=2.2))
                self._bark("突击班长", "架起来！接着打！", 3.0)
            except Exception:
                pass
        return True

    def _update_rescue(self, dt):
        """v2.9.19 救援系统：支持任意数量玩家（含最多 9 个 AI）。

        旧版硬编码 `p1, p2 = self.player, self.player2`，于是：
          * AI 在 P3~P10 时永远不会被判定倒地 / 救队友 / 被救
          * P1 死后即使友方 AI 还活着，也会被当成"全灭"直接结算
        现在全部走 `_all_players()`，队友取「最近的同阵营存活者」，
        只有同阵营真的没人了才返回 True（触发结算）。
        """
        # v2.11.0：死亡过渡兜底（即使下面任何分支提前 return 也一定会触发）
        self._watch_player_deaths()
        players = self._all_players()
        if len(players) < 2:
            # v2.19.0：单人也能被"援军"拖起来 —— 只要有自己阵营的机动支援兵活着，
            # 救援流程就必须跑（详见 _last_stand_rescue）。
            if not any(self._friendly_support_of(_pp) for _pp in players if _pp is not None):
                return False
        _now = time.monotonic()
        _human_team = int(getattr(getattr(self, 'player', None), 'team_id', 0) or 0)
        # v2.10.7：PvP 下没有「倒地等待救援」 —— 打死就是打死。
        # 旧版 P1 在 PvP 里血量归零会被塞进合作模式的倒地流程，于是：
        # 人躺在地上 45 秒不死、对面也判不出胜负、整局既不结算也不播死亡过渡。
        _pvp = bool(getattr(getattr(self, 'config', None), 'pvp_enabled', False))

        # 1) 触发倒地
        for p in players:
            if getattr(p, 'permanently_dead', False):
                continue
            if _pvp and p.hp <= 0 and not getattr(p, 'downed', False):
                # v2.19.1：PvP 也不许"一碰就结算" —— 生前召唤的机动支援兵还在，
                # 就先倒地给士兵一个拖人的机会（合作模式已验证这套流程没问题）。
                # v2.22.4：PvP 2v2 里同阵营队友还活着 → 也要进"倒地可救"流程。
                # 旧版只看援军，于是 P1 一死就 permanently_dead，P3/P4 扶着人
                # 也救不起来（表现为"队友救不了我"）。
                _ally_can_help = False
                try:
                    for _m in self._alive_players():
                        if _m is p:
                            continue
                        if int(getattr(_m, 'team_id', 0) or 0) != int(getattr(p, 'team_id', 0) or 0):
                            continue
                        # v2.22.8：人类队友与 AI 队友都算可救援者（与合作模式一致）
                        _ally_can_help = True
                        break
                except Exception:
                    _ally_can_help = False
                if self._friendly_support_of(p) or _ally_can_help or self._friendly_medic_of(p):
                    p.downed = True
                    p.alive = False
                    p.downed_timer = 0.0
                    p.bleedout = False
                    p.bleedout_timer = 0.0
                    p.rescue_progress = 0.0
                    p.last_rescue_time = -999.0
                    p._rescue_mate_last_hp = 0.0
                    try:
                        self.floating_texts.append(FloatingText(
                            p.x, p.y - 40, "倒地！援军正在扑过来...", color=(240, 230, 120),
                            lifetime=2.2))
                        self.assets.play_sound_random(["player_hurt", "hurt"])
                    except Exception:
                        pass
                    self._spawn_player_death_fx(p, downed=True)
                    try:
                        self._reset_weapons_reload(p)
                    except Exception:
                        pass
                    continue
                # PvP：没有任何可救援者（无站立队友/AI、无机动支援）→ 直接阵亡
                self._permanently_kill(p, "阵亡（无人救援）")
                continue
            if p.hp <= 0 and not p.downed:
                p.downed = True
                p.alive = False
                p.downed_timer = 0.0
                p.bleedout = False
                p.bleedout_timer = 0.0
                p.rescue_progress = 0.0
                p.last_rescue_time = getattr(p, 'last_rescue_time', -999.0)
                p._rescue_mate_last_hp = 0.0
                try:
                    self.floating_texts.append(FloatingText(
                        p.x, p.y - 40, "倒地！等待救援...", color=(240, 230, 120), lifetime=2.0))
                    self.assets.play_sound_random(["player_hurt", "hurt"])
                except Exception:
                    pass
                self._spawn_player_death_fx(p, downed=True)
                try:
                    self._reset_touch_state_for(self.tag_of(p) if hasattr(self, 'tag_of') else 'P1')
                    self._reset_weapons_reload(p)
                except Exception:
                    pass

        # 2) 救援 / 自动复活
        for p in players:
            if not p.downed:
                continue
            p.downed_timer += dt
            _same = [m for m in players
                     if m is not p and int(getattr(m, 'team_id', 0) or 0) == int(getattr(p, 'team_id', 0) or 0)
                     and getattr(m, 'alive', True) and not getattr(m, 'downed', False)]
            mate = min(_same, key=lambda m: math.hypot(m.x - p.x, m.y - p.y)) if _same else None
            rescued = False
            # v2.10.5：联机（"net"）与同屏一样支持"靠近队友按住救起"；
            # 旧版联机走 else 分支 —— 8 秒后自动复活，队友根本救不了，
            # 而 8 秒内又因为 alive=False 被判定团灭。
            if self.multiplayer_mode in ("same_screen", "net") or getattr(p, 'is_bot', False) or (mate is not None and getattr(mate, 'is_bot', False)):
                _cd_ok = (_now - getattr(p, 'last_rescue_time', -999.0)) >= self.RESCUE_COOLDOWN
                near = (mate is not None and
                        math.hypot(mate.x - p.x, mate.y - p.y) < 120)
                # v2.18.0：没有队友在旁边，但机动支援的士兵还活着 → 他们就是救援者。
                # 士兵会主动扑过来（见 _update_support_units），到位后玩家自己按住救援同理。
                _su = self._friendly_support_of(p)
                _su_near = False
                for _u in _su:
                    try:
                        if math.hypot(float(_u.get("x", 0)) - p.x,
                                      float(_u.get("y", 0)) - p.y) < 92.0:
                            _su_near = True
                            break
                    except Exception:
                        continue
                # v2.22.8：医疗机器人赶到倒地者身边也会累积救援进度
                _medic = self._friendly_medic_of(p)
                _medic_near = False
                for _m in _medic:
                    try:
                        if math.hypot(float(_m.get("x", 0)) - p.x,
                                      float(_m.get("y", 0)) - p.y) < 58.0:
                            _medic_near = True
                            break
                    except Exception:
                        continue
                if (near or _su_near or _medic_near) and _cd_ok:
                    _remote = (_su_near or _medic_near) and not near
                    p.rescue_progress += dt * (1.15 if _remote else 1.0)
                    # v2.19.0：支援兵不只是蹲在旁边 —— 边拖边救（把人往安全方向拽）
                    if _su_near:
                        self._drag_downed_player(p, _su, dt)
                    if p.rescue_progress >= 2.5:
                        rescued = True
                        try:
                            if _su_near and not near:
                                self._bark("突击班长", "抬起来！我们带你回去！", 3.0)
                        except Exception:
                            pass
                else:
                    p.rescue_progress = 0.0
                # v2.22.8：无人可救援 → 直接阵亡；否则按「30s 爬行 → 60s 濒死」结算。
                # 旧版双倒会一直卡在倒地状态，玩家看到的只是"游戏不结束"。
                _help_exists = bool(_same) or bool(_su) or bool(_medic)
                if not _help_exists:
                    self._permanently_kill(p, "无人可救援，直接阵亡")
                    continue
                if getattr(p, "bleedout", False):
                    p.bleedout_timer += dt
                    if p.bleedout_timer >= self.BLEEDOUT_TIME:
                        self._permanently_kill(p, "濒死超时，未能生还...")
                        continue
                elif p.downed_timer >= self.CRAWL_DOWN_TIME:
                    # 本场还有濒死机会则进入 60s 濒死；机会已用则直接阵亡
                    if not self._enter_bleedout(p):
                        continue
            else:
                # 兜底分支（非联机 / 无 AI 队友）：同样走两阶段，不再 8s 自动复活
                if getattr(p, "bleedout", False):
                    p.bleedout_timer += dt
                    if p.bleedout_timer >= self.BLEEDOUT_TIME:
                        self._permanently_kill(p, "濒死超时，未能生还...")
                        continue
                elif p.downed_timer >= self.CRAWL_DOWN_TIME:
                    if not self._enter_bleedout(p):
                        continue
            if rescued:
                # v2.22.13 救援系列成就：按在场救援者区分士兵/医疗舱
                try:
                    self._on_rescue_completed(
                        p,
                        locals().get("_su_near", False),
                        locals().get("_medic_near", False),
                        locals().get("near", False),
                    )
                except Exception:
                    pass
                p.downed = False
                p.bleedout = False
                p.bleedout_timer = 0.0
                p.alive = True
                p.permanently_dead = False
                p._rescue_cd_hint = 0.0
                try:
                    if self.is_multiplayer_active():
                        self.records.add_mp_stat("mp_rescues")
                except Exception:
                    pass
                p.hp = int(p.max_hp * 0.5)
                # v2.9.20：毒圈可能已收缩，倒地位置在圈外 → 复活瞬间又死。
                # v2.22.8 修复"救活后瞬移"：旧实现复用出生点找位
                # _zone_safe_point(pad=0.68)，会按 38 半径重新摆放，失败还兜底到
                # 地图/毒圈中心，导致人被救起时瞬移。改为优先保留倒地坐标，仅在
                # 真的越界/卡墙时就近小范围修正（见 _revive_safe_position）。
                try:
                    _rsize = max(18.0, float(getattr(p, "size", 18) or 18))
                    p.x, p.y = self._revive_safe_position(p.x, p.y, _rsize)
                except Exception:
                    pass
                p.rescue_progress = 0.0
                p.last_rescue_time = _now
                # v2.9.31：刚被救起 → 清除全部 DEBUFF + 短时「惊魂未定」守护 buff
                try:
                    self._apply_rescue_buff(p)
                except Exception:
                    pass
                try:
                    self._reset_touch_state_for(self.tag_of(p) if hasattr(self, 'tag_of') else 'P1')
                    self._reset_weapons_reload(p)
                    self.floating_texts.append(FloatingText(p.x, p.y - 40, "已复活!", color=GREEN, lifetime=1.5))
                except Exception:
                    pass

        # 3) 只有「人类阵营全灭」才结算；友方 AI 还活着就继续（观战）
        return not self._team_has_survivor(_human_team)

    def _apply_rescue_buff(self, p):
        """刚被救起：清除全部负面状态，并给 1.5s 无敌 + 4s 再生"""
        try:
            p.buff_manager.clear_debuffs()
        except Exception:
            pass
        try:
            p.buff_manager.add_buff(BuffType.INVINCIBLE, duration=1.5)
            p.buff_manager.add_buff(BuffType.REGEN, duration=4.0)
        except Exception:
            pass
        try:
            self.floating_texts.append(FloatingText(
                p.x, p.y - 58, "惊魂未定：DEBUFF 已清除", color=(120, 220, 255), lifetime=1.8))
        except Exception:
            pass

    def _update_overdrive(self, player, dt):
        """v2.5.7 过热倾泻统一更新（P1/P2 共用）：
        1) 倒计时递减——此前只有 P1 递减，P2 的 overdrive_timer 只被赋值 → 永久过热；
        2) 当前武器冷却额外削减（射速暴增的真正实现，P2 此前完全缺失）；
        3) 枪口灼烧粒子。
        """
        if player is None:
            return
        _t = getattr(player, 'overdrive_timer', 0)
        if _t <= 0:
            return
        player.overdrive_timer = max(0.0, _t - dt)
        if player.overdrive_timer <= 0:
            player.overdrive_burn = False
        try:
            _ow = player.get_current_weapon()
        except Exception:
            _ow = None
        if _ow is not None and getattr(_ow, 'cooldown_timer', 0) > 0:
            try:
                _ow.cooldown_timer -= (getattr(player, 'overdrive_mult', 2.0) - 1.0) * dt
            except Exception:
                pass
        try:
            self.particles.spawn(player.x, player.y, (255, 160, 60), 2, (1, 3), (-2, 2), (0.1, 0.4))
        except Exception:
            pass

    def _update_plasma_overload(self, player, dt):
        """v2.11.0 弑星者·超新星倾泻：过载倒计时 + 枪口等离子焰。"""
        if player is None:
            return
        _t = float(getattr(player, 'plasma_overload_timer', 0.0) or 0.0)
        if _t <= 0:
            return
        player.plasma_overload_timer = max(0.0, _t - float(dt))
        try:
            self.particles.spawn(player.x, player.y, (150, 240, 255), 2, (1, 3), (-2, 2), (0.1, 0.35))
        except Exception:
            pass

    def _reset_weapons_reload(self, player):
        """v2.2.7：强制清除玩家所有武器换弹状态（退出重载/倒地救起后调用，
        防止 reload_timer 残留导致永远无法开火）"""
        if player is None:
            return
        try:
            for _w in (getattr(player, 'weapons', None) or []):
                if hasattr(_w, 'reset_reload'):
                    _w.reset_reload(refill=True)
            _cw = player.get_current_weapon() if hasattr(player, 'get_current_weapon') else None
            if _cw is not None and hasattr(_cw, 'reset_reload'):
                _cw.reset_reload(refill=True)
        except Exception:
            pass

    def _all_players(self):
        """v2.9.19：全部玩家实体（含最多 9 个 AI），统一走注册表。

        旧版硬编码只遍历 player..player4，AI 放在 P5~P10 时完全不参与
        伤害/救援/结算/经验拾取 —— 这是"AI 不吃经验、不救援"的根因之一。
        """
        try:
            _fid = getattr(self, "_frame_id", None)
            if _fid is not None and getattr(self, "_allp_cache_fid", None) == _fid:
                _c = getattr(self, "_allp_cache", None)
                if _c is not None:
                    return list(_c)
            _lst = [p for p in self.registered_players() if p is not None]
            if _fid is not None:
                self._allp_cache = _lst
                self._allp_cache_fid = _fid
            return list(_lst)
        except Exception:
            return [p for p in (self.player, getattr(self, 'player2', None),
                                getattr(self, 'player3', None), getattr(self, 'player4', None))
                    if p is not None]

    # ==================== v2.17.0 远程单位连发 ====================
    def _queue_enemy_shot_volley(self, enemy, bullets, gap=0.075):
        """把「一次性散射一簇」拆成「连续快射」：逐发按 gap 间隔出膛。

        远程僵尸原本在 update() 里返回一个 bullet 列表，调用方一帧就把整簇打出去，
        观感像霰弹枪；现在进队列，一发接一发地打。
        """
        try:
            _q = list(getattr(enemy, "_shot_queue", []) or [])
            _q.extend([b for b in (bullets or []) if isinstance(b, dict)])
            enemy._shot_queue = _q
            enemy._shot_gap = 0.0
            enemy._shot_step = float(gap)
        except Exception:
            pass

    def _tick_enemy_shot_queue(self, enemy, dt):
        """推进某只敌人的连发队列（每帧最多补 3 发，掉帧不倾泻）"""
        _q = getattr(enemy, "_shot_queue", None)
        if not _q:
            return
        if not getattr(enemy, "alive", False):
            enemy._shot_queue = []
            return
        _gap = float(getattr(enemy, "_shot_step", 0.075) or 0.075)
        enemy._shot_gap = float(getattr(enemy, "_shot_gap", 0.0) or 0.0) - float(dt)
        _guard = 0
        while getattr(enemy, "_shot_queue", None) and enemy._shot_gap <= 0.0 and _guard < 3:
            _guard += 1
            _b = enemy._shot_queue.pop(0)
            try:
                _dx = float(_b.get("target_x", 0.0)) - float(_b.get("x", enemy.x))
                _dy = float(_b.get("target_y", 0.0)) - float(_b.get("y", enemy.y))
                _d = math.hypot(_dx, _dy)
                if _d > 0 and self._bullet_budget_left() > 0:
                    _spd = float(_b.get("speed", 7.0) or 7.0)
                    _proj = Projectile(
                        float(_b.get("x", enemy.x)), float(_b.get("y", enemy.y)),
                        _dx / _d * _spd, _dy / _d * _spd,
                        _b.get("damage", 10), _b.get("max_range", 460),
                        _b.get("color", RED), _b.get("size", 4))
                    _proj.is_enemy_bullet = True
                    self.enemy_projectiles.append(_proj)
                    try:
                        self.slash_arcs.append(SlashArc(
                            float(_b.get("x", enemy.x)), float(_b.get("y", enemy.y)),
                            math.atan2(_dy, _dx), 120,
                            _b.get("color", RED), lifetime=0.06, kind="tracer"))
                    except Exception:
                        pass
            except Exception:
                pass
            enemy._shot_gap = float(getattr(enemy, "_shot_gap", 0.0) or 0.0) + _gap
        if not getattr(enemy, "_shot_queue", None):
            enemy._shot_gap = 0.0

    def _alive_players(self):
        """存活（未倒地）的全部玩家，含 AI。"""
        return [p for p in self._all_players()
                if getattr(p, 'alive', True) and not getattr(p, 'downed', False)]

    def _damage_players_near(self, x, y, radius, damage, dtype="melee", from_front=True, shake_cam=None, attacker=None):
        """对半径内所有存活玩家造成伤害（双人双判定），shake_cam=(cam, intensity, dur) 可选震屏"""
        hit_any = False
        for p in self._alive_players():
            if math.hypot(x - p.x, y - p.y) < radius:
                # v3.0.0：记录受伤前是否在载具上——伤害会转移给载具，
                # take_damage 返回载具实际扣血；据此补一个车身伤害飘字，
                # 避免“炮击打在载具上却没有任何数字反馈”。
                _in_veh = getattr(p, "vehicle", None) or getattr(p, "riding_vehicle", None)
                _ret = p.take_damage(damage, damage_type=dtype, from_front=from_front,
                              attack_x=x, attack_y=y, attacker=attacker)
                if _in_veh is not None and isinstance(_ret, (int, float)) and _ret > 0:
                    try:
                        self.damage_numbers.append(
                            DamageNumber(p.x, p.y, float(_ret), damage_type=dtype))
                    except Exception:
                        pass
                hit_any = True
        # v2.18.0：人形单位必须有碰撞箱 —— 僵尸的近战/践踏/AOE 同样能打到
        # 机动支援的士兵（旧版只有玩家吃这一圈伤害，援军像影子一样打不掉）。
        try:
            for _su in list(getattr(self, "support_units", []) or []):
                if not _su.get("alive", True) or not _su.get("combat", True):
                    continue
                _sd = math.hypot(x - float(_su.get("x", 0.0)), y - float(_su.get("y", 0.0)))
                if _sd >= float(radius) + float(_su.get("size", 16) or 16):
                    continue
                _sdmg = max(1.0, float(damage) * 0.85)
                _su["hp"] = float(_su.get("hp", 1.0) or 1.0) - _sdmg
                _su["hurt_fx"] = 0.2
                try:
                    self.damage_numbers.append(DamageNumber(
                        float(_su.get("x", 0.0)), float(_su.get("y", 0.0)), _sdmg,
                        color=(235, 180, 120)))
                except Exception:
                    pass
                if float(_su.get("hp", 0.0)) <= 0:
                    self._kill_support_unit(_su)
        except Exception:
            pass
        if hit_any and shake_cam:
            cam, intensity, dur = shake_cam
            if cam is not None:
                cam.shake(intensity, dur)
        return hit_any

    def _humanoid_body_push(self, dt=0.0):
        """v2.18.0：给"人形单位"补上实体体积。

        公约士兵走的是独立 AI 分支（不走 enemy.update 的贴脸推挤），机动支援的
        士兵更是纯字典单位 —— 两者在旧版里玩家可以直接站进身体里，视觉上
        像两个纸片叠在一起。这里统一做一次圆形分离：
          · 玩家 ↔ 公约士兵：把玩家推开为主，士兵让一点；
          · 玩家 ↔ 支援士兵：同队互相让开（避免把友军挤进墙里）。
        """
        try:
            _bodies = []
            for _e in list(getattr(self, "enemies", []) or []):
                if not getattr(_e, "alive", True) or not getattr(_e, "is_soldier", False):
                    continue
                _bodies.append([float(_e.x), float(_e.y), float(getattr(_e, "size", 15) or 15), _e])
            for _u in list(getattr(self, "support_units", []) or []):
                if not _u.get("alive", True):
                    continue
                _bodies.append([float(_u.get("x", 0.0)), float(_u.get("y", 0.0)),
                                float(_u.get("size", 16) or 16), _u])
            if not _bodies:
                return
            for _p in self._all_players():
                if _p is None or not getattr(_p, "alive", True) or getattr(_p, "downed", False):
                    continue
                _psz = float(getattr(_p, "size", 20) or 20)
                for _bd in _bodies:
                    _bx, _by, _bsz, _obj = _bd
                    _dx = float(_p.x) - _bx
                    _dy = float(_p.y) - _by
                    _min_d = _psz + _bsz * 0.85
                    _d = math.hypot(_dx, _dy)
                    if _d >= _min_d:
                        continue
                    if _d < 1e-4:
                        _dx, _dy, _d = 1.0, 0.0, 1.0
                    _push = (_min_d - _d)
                    _ux, _uy = _dx / _d, _dy / _d
                    # 玩家让 60%，人形单位让 40%
                    _p.x += _ux * _push * 0.6
                    _p.y += _uy * _push * 0.6
                    _bx -= _ux * _push * 0.4
                    _by -= _uy * _push * 0.4
                    try:
                        if isinstance(_obj, dict):
                            _obj["x"], _obj["y"] = _bx, _by
                        else:
                            _obj.x, _obj.y = _bx, _by
                    except Exception:
                        pass
                    _bd[0], _bd[1] = _bx, _by
        except Exception:
            pass

    def _enemy_hit_all_players(self, enemy):
        """v2.22.4：把怪物-玩家碰撞判定铺到**所有**玩家槽位。

        旧版这里硬编码 `self.player` / `self.player2`：于是近战僵尸能锁定
        P3/P4、也能贴到脸上起手，但 impact 结算永远轮不到它们（打空气）。
        """
        try:
            _slots = int(self.local_human_count()) if hasattr(self, "local_human_count") else 4
        except Exception:
            _slots = 4
        for _pi in range(1, max(2, min(4, _slots)) + 1):
            try:
                _pp = self.player_of_slot(_pi) if hasattr(self, "player_of_slot") \
                    else getattr(self, "player" if _pi == 1 else "player%d" % _pi, None)
            except Exception:
                _pp = None
            if _pp is None:
                continue
            try:
                _cam = self.camera_of_slot(_pi) if hasattr(self, "camera_of_slot") \
                    else getattr(self, "camera%d" % _pi, None)
            except Exception:
                _cam = None
            self._enemy_collide_damage(enemy, _pp, _cam)

    def _enemy_collide_damage(self, enemy, player, camera):
        """近战伤害（P1/P2… 共用）

        v2.9.11：加入**前摇 / 后摇**与**预警范围**，为主动格挡做准备。
          idle → windup（画预警扇形，锁定目标）→ impact（结算一次）
                → recover（后摇硬直）→ idle
        物理推挤与伤害解耦；攻击范围用中心距离；CD 按 (敌人,玩家) 独立。
        """
        if enemy.grappled or not getattr(player, 'alive', True):
            return
        dx = enemy.x - player.x
        dy = enemy.y - player.y
        dist = math.hypot(dx, dy)

        # ---- 1) 物理推挤（重叠才分离，与伤害判定解耦） ----
        min_dist = enemy.size + player.size + 2
        if dist > 0 and dist < min_dist:
            push = (min_dist - dist) * 0.5
            enemy.x += (dx / dist) * push
            enemy.y += (dy / dist) * push
            player.x -= (dx / dist) * push
            player.y -= (dy / dist) * push

        reach = float(getattr(enemy, 'melee_attack_reach', 10.0) or 10.0)
        attack_range = enemy.size + player.size + reach
        _mst = getattr(enemy, 'melee_state', 'idle')

        # ---- 2) impact：只对前摇锁定的那名玩家结算一次 ----
        if _mst == 'impact':
            if (not getattr(enemy, 'melee_hit_consumed', False)
                    and getattr(enemy, 'melee_target_pid', None) == id(player)):
                enemy.melee_hit_consumed = True
                # v2.9.14：判定用**前摇发起时锁定的方向**（melee_warn_angle），
                # 不是实时朝向。玩家横向走位绕出预警扇形同样能躲开，
                # 这才是"抓前摇 Timing"；僵尸在前摇/后摇定在原地不追踪。
                _warn_a = getattr(enemy, 'melee_warn_angle', None)
                _in_arc = True
                if _warn_a is not None:
                    try:
                        # dx/dy 是 player→enemy，预警角是 enemy→player，取反
                        _to_p = math.degrees(math.atan2(-dy, -dx))
                        _in_arc = abs((_to_p - float(_warn_a) + 180) % 360 - 180) <= 62.0
                    except Exception:
                        _in_arc = True
                if dist <= attack_range and _in_arc:
                    self._resolve_melee_impact(enemy, player, camera, dx, dy)
                enemy.melee_state = 'recover'
                enemy.melee_state_timer = max(0.05, float(
                    getattr(enemy, 'melee_recover', 0.25) or 0.25))
            return
        if _mst != 'idle':
            return     # 前摇/后摇期间不再起手

        # ---- 3) 起手：进入前摇（预警范围由渲染层读取） ----
        timers = getattr(enemy, 'melee_attack_timers', None)
        if not isinstance(timers, dict):
            timers = {}
            enemy.melee_attack_timers = timers
        _key = id(player)
        if float(timers.get(_key, 0.0)) > 0:
            return
        if enemy.knockdown_timer > 0:
            return
        if dist > attack_range:
            return
        cd = max(0.15, float(getattr(enemy, 'melee_attack_cooldown', 1.2) or 1.2))
        timers[_key] = cd
        # v2.9.12 修复「扇形画反」：dx/dy 是 **玩家 → 敌人** 的方向
        # （物理推挤 `enemy.x += dx/dist*push` 依赖这个符号），
        # 但预警扇形要画的是 **敌人 → 玩家** 的攻击方向，必须取反。
        enemy.begin_melee_windup(_key,
                                 math.degrees(math.atan2(-dy, -dx)),
                                 attack_range)

    def _is_melee_blocked(self, enemy, player):
        """主动格挡判定（v2.9.11 预留接口，之后做主动格挡技能时接这里）

        支持三种写法：parry_active 标记 / is_blocking() / riot_gear 举盾窗口。
        """
        try:
            if bool(getattr(player, 'parry_active', False)):
                return True
            _ib = getattr(player, 'is_blocking', None)
            if callable(_ib) and _ib():
                return True
            _rg = getattr(player, 'riot_gear', None)
            if _rg is not None and bool(getattr(_rg, 'parry_window', False)):
                return True
        except Exception:
            pass
        return False

    def _on_melee_parried(self, enemy, player):
        """格挡成功：免伤 + 敌人硬直 + 反馈（为后续主动格挡技能预留）"""
        try:
            enemy.knockdown_timer = max(getattr(enemy, 'knockdown_timer', 0.0), 0.6)
            enemy.melee_state = 'recover'
            enemy.melee_state_timer = max(0.05, float(
                getattr(enemy, 'melee_recover', 0.25) or 0.25) * 2)
            _a = math.atan2(enemy.y - player.y, enemy.x - player.x)
            enemy.x += math.cos(_a) * 24
            enemy.y += math.sin(_a) * 24
            self.floating_texts.append(FloatingText(
                player.x, player.y - 40, "格挡!", color=(120, 230, 255), lifetime=1.0))
            self.assets.play_sound("shield_block")
        except Exception:
            pass

    def _resolve_melee_impact(self, enemy, player, camera, dx, dy):
        """前摇结束的一帧：结算一次伤害（含主动格挡接口）"""
        if self._is_melee_blocked(enemy, player):
            self._on_melee_parried(enemy, player)
            return
        angle_to_enemy = math.atan2(dy, dx)
        facing_rad = math.radians(player.facing_angle)
        angle_diff = abs(math.atan2(math.sin(angle_to_enemy - facing_rad),
                                    math.cos(angle_to_enemy - facing_rad)))
        from_front = angle_diff < math.pi / 3
        if player.riot_gear.equipped and from_front:
            shield_rect = player.riot_gear.get_shield_rect(player.x, player.y)
            if shield_rect and shield_rect.colliderect(enemy.get_rect()):
                push_back = 15
                enemy.x += math.cos(angle_to_enemy) * push_back
                enemy.y += math.sin(angle_to_enemy) * push_back
                player.take_damage(enemy.damage, "melee", True, enemy.x, enemy.y,
                                   attacker=enemy)
            else:
                player.take_damage(enemy.damage, "melee", from_front, enemy.x, enemy.y,
                                   attacker=enemy)
        else:
            player.take_damage(enemy.damage, "melee", from_front, enemy.x, enemy.y,
                               attacker=enemy)
        # debuff 也只在真实命中那一次按概率触发
        etype = enemy.enemy_type
        if etype == EnemyType.ZOMBIE_FAST and random.random() < 0.25:
            player.buff_manager.add_buff(BuffType.BLEED, duration=4.0)
        elif etype == EnemyType.ZOMBIE_TANK and random.random() < 0.3:
            player.buff_manager.add_buff(BuffType.FRACTURE, duration=5.0)
        elif etype == EnemyType.ZOMBIE_NORMAL and random.random() < 0.1:
            player.buff_manager.add_buff(BuffType.BLEED, duration=3.0)
        player.ensure_safe_position(self.world)
        if self.config.screen_shake and camera is not None:
            camera.shake(6, 0.4)

    def _update_frost_throwers(self, dt):
        """冰霜僵尸投掷『冷罐』：像燃烧弹一样有可见飞行物，落地才成区。

        v2.9.20：旧版直接 append frost_zones，没有投掷过程，看上去像
        "凭空冒出一个圈"。现在先生成飞行中的冷罐，飞到预测落点再爆开。
        """
        _players = [q for q in (self.registered_players() if hasattr(self, 'registered_players') else [])
                    if getattr(q, 'alive', True)]
        if not _players:
            return
        if not hasattr(self, 'frost_cans'):
            self.frost_cans = []
        for _e in (getattr(self, 'enemies', []) or []):
            try:
                if not getattr(_e, 'alive', False) or getattr(_e, 'is_boss', False):
                    continue
                _nm = str(getattr(getattr(_e, 'enemy_type', None), 'name', '') or '').upper()
                if 'FROST' not in _nm and 'ICE' not in _nm and 'FREEZE' not in _nm:
                    continue
                _cd = float(getattr(_e, '_frost_cd', 0.0) or 0.0) - dt
                if _cd > 0:
                    _e._frost_cd = _cd
                    continue
                # 目标：最近玩家，带 0.35s 提前量（用位置差分更稳）
                _tg = min(_players, key=lambda q: (q.x - _e.x) ** 2 + (q.y - _e.y) ** 2)
                _tdist = math.hypot(float(_tg.x) - float(_e.x), float(_tg.y) - float(_e.y))
                # v2.22.8：投掷距离窗口与普通远程僵尸（try_throw 150~450）一致；
                # 过近/过远都不投，只给一个很短的重试节拍，不进入长 CD。
                if _tdist < 150.0 or _tdist > 450.0:
                    _e._frost_cd = 0.4
                    continue
                # v2.9.33：投罐节奏大幅放缓（并带明显抬手前摇，不再是连环砸）
                _e._frost_cd = 9.5 + (hash(str(getattr(_e, 'id', id(_e)))) % 21) / 10.0
                _e._frost_windup = 0.55
                _tvx = float(getattr(_tg, '_last_vel_x', 0) or 0)
                _tvy = float(getattr(_tg, '_last_vel_y', 0) or 0)
                _tx = float(_tg.x) + _tvx * 0.35
                _ty = float(_tg.y) + _tvy * 0.35
                # v2.22.8：飞行速度对齐远程僵尸投掷（250 px/s），飞行时间按距离计算；
                # 范围/持续/冻结时长一并削弱（旧版半径 96、冻结 3.2s 近乎永久控场）。
                _fdur = max(0.4, min(1.6, _tdist / 250.0))
                self.frost_cans.append({
                    "x": float(_e.x), "y": float(_e.y),
                    "sx": float(_e.x), "sy": float(_e.y),
                    "tx": _tx, "ty": _ty,
                    "t": 0.0, "dur": _fdur,
                    "radius": 64.0, "duration": 3.0,
                })
                try:
                    self.replay_event("skill", "冰霜僵尸·冷罐", _tx, _ty, 0, tag="frost")
                except Exception:
                    pass
            except Exception:
                continue

    def _update_frost_cans(self, dt):
        """冷罐飞行推进；落地瞬间生成圆形持续冰冻区。"""
        _cans = getattr(self, 'frost_cans', None) or []
        if not hasattr(self, 'frost_zones'):
            self.frost_zones = []
        for _c in _cans[:]:
            _c["t"] = float(_c.get("t", 0.0)) + dt
            _k = min(1.0, _c["t"] / max(0.01, float(_c.get("dur", 0.65))))
            _c["x"] = _c["sx"] + (_c["tx"] - _c["sx"]) * _k
            _c["y"] = _c["sy"] + (_c["ty"] - _c["sy"]) * _k
            if _k >= 1.0:
                self.frost_zones.append({
                    "x": _c["tx"], "y": _c["ty"],
                    "radius": float(_c.get("radius", 96.0)),
                    "duration": float(_c.get("duration", 4.6)),
                    "timer": 0.0, "applied": {},
                })
                _cans.remove(_c)
                try:
                    self.particles.spawn_explosion(_c["tx"], _c["ty"], (150, 220, 255), 12)
                except Exception:
                    pass
        self.frost_cans = _cans

    def _update_frost_zones(self, dt):
        """冷罐落地形成的淡蓝圆形区域：施加**冰冻 debuff**（走 EntityStatus）。

        v2.9.20：旧版直接写 `frozen_timer`，绕过了状态/抗性/免疫系统，
        于是冰冻既不进图鉴状态、也不会触发「连续 debuff 免疫」。现在统一
        走 status.apply('freeze')，同时同步 frozen_timer 兼容旧渲染与移速逻辑。
        """
        _zs = getattr(self, 'frost_zones', None) or []
        for _z in _zs[:]:
            _z["timer"] = float(_z.get("timer", 0.0)) + dt
            if _z["timer"] >= float(_z.get("duration", 3.0)):
                _zs.remove(_z)
                continue
            _applied = _z.setdefault("applied", {})
            for _p in (self.registered_players() if hasattr(self, 'registered_players') else []):
                if not getattr(_p, 'alive', True):
                    continue
                _d = ((_p.x - _z["x"]) ** 2 + (_p.y - _z["y"]) ** 2) ** 0.5
                if _d > float(_z.get("radius", 64.0)):
                    continue
                # v2.22.8：削弱控场——刷新节流放宽到 1.4s、冻结 1.8s（旧 0.9s/3.2s
                # 几乎在区内永久冻结），减速也同步缩短，给玩家走出范围的窗口。
                _last = float(_applied.get(id(_p), -99.0))
                if _z["timer"] - _last < 1.4:
                    continue
                _applied[id(_p)] = _z["timer"]
                _st = getattr(_p, 'status', None)
                if _st is None:
                    try:
                        from combat_pkg import attach_status
                        _st = attach_status(_p)
                    except Exception:
                        _st = None
                if _st is not None:
                    if _st.is_immune('freeze'):
                        # 免疫窗口：不清除当前冰冻，只给一条可见反馈
                        try:
                            self.floating_texts.append(FloatingText(
                                _p.x, _p.y - 52, "冰冻免疫", color=(185, 150, 255), lifetime=0.9))
                        except Exception:
                            pass
                        continue
                    _st.apply('freeze', duration=1.8, bridge=False)
                # v2.9.34：冷罐区域同时提供减速（原烟雾弹的减速职责移到这里）
                try:
                    _p.buff_manager.add_buff(BuffType.SLOW, duration=1.6)
                except Exception:
                    pass
                # 兼容旧链路（移速 / 冰块覆盖）
                _p.frozen_timer = max(float(getattr(_p, 'frozen_timer', 0) or 0), 1.8)
        self.frost_zones = _zs

    def _update_playing(self, dt):
        # v2.16.0：本局计时（供士兵投放概率、战场事件、台词节奏使用）
        self.play_time = float(getattr(self, "play_time", 0.0)) + float(dt)
        # v2.16.2：帧号（玩家列表等「一帧内恒定」的缓存以它为键）
        self._frame_id = int(getattr(self, "_frame_id", 0)) + 1
        # v2.22.5：视口被旋转时，各槽位要把屏幕点逆变换回自己未旋转的画面坐标
        try:
            if getattr(self, "multiplayer_mode", None) == "same_screen":
                self._touch_raw_events = list(getattr(self, "touch_events", []) or [])
                self._touch_view_cache = {}
                self.touch_events = self.view_events_for(1)
            else:
                self._touch_raw_events = None
                self._touch_view_cache = None
        except Exception:
            pass
        # v2.15.1：剧情字幕非阻塞推进，世界照常运行
        try:
            if self.dialogue is not None and getattr(self.dialogue, "active", False):
                self.dialogue.update(dt)
        except Exception:
            pass
        # v2.9.17：玩家 AI 每帧决策（人类数决定渲染，不影响 AI 更新）
        try:
            self.update_bots(dt)
        except Exception:
            pass
        # v2.9.14：消费所有玩家的回复事件 → 世界坐标浮字/粒子（分屏可见）
        try:
            for _hp in self._all_players():
                _ev = getattr(_hp, "_heal_fx_events", None)
                if _ev:
                    for _amt in _ev:
                        self.spawn_heal_fx(_hp.x, _hp.y, _amt, who=_hp)
                    _ev.clear()
                # 角色/技能的自然回血（regen_rate）也给出轻量反馈
                _rr = float(getattr(_hp, "regen_rate", 0) or 0)
                if _rr > 0 and getattr(_hp, "hp", 0) < getattr(_hp, "max_hp", 1):
                    _hp._regen_fx_t = float(getattr(_hp, "_regen_fx_t", 0.0)) + dt
                    if _hp._regen_fx_t >= 1.0:
                        _hp._regen_fx_t = 0.0
                        self.spawn_heal_fx(_hp.x, _hp.y, _rr, who=_hp)
        except Exception:
            pass
        # v2.9.12：主动格挡状态机每帧推进（P1/P2 各自独立）
        try:
            self.update_block(dt)
        except Exception:
            pass
        # v2.16.0：战场短事件（敌军巡逻队/炮兵压制/补给空投/浓雾…）
        try:
            self._update_world_events(dt)
        except Exception as _we:
            logger.log_exception(_we)
        # v2.16.0：Boss 新技能危险物（环形冲击/地刺/追踪弹）
        try:
            self._update_boss_hazards(dt)
        except Exception as _bh:
            logger.log_exception(_bh)
        # v2.16.2：A-150 的钩索/连招/处决预警推进
        try:
            self._update_a150(dt)
        except Exception as _a1:
            logger.log_exception(_a1)
        # v2.2.3 争分夺秒加时反馈计时（HUD "+N 秒"淡出）
        if getattr(self, 'race_gain_timer', 0) > 0:
            self.race_gain_timer = max(0.0, self.race_gain_timer - dt)
            if self.race_gain_timer <= 0:
                self.race_last_gain = 0
        # v2.0.19 BOSS 锁定必中标记推进（蓄力结束 → 必中伤害）
        locks = getattr(self, "boss_lock_marks", [])
        if locks:
            alive = []
            for lm in locks:
                _e, _pl, _t = lm
                _t -= dt
                if _t <= 0:
                    try:
                        _dmg = int(getattr(_e, "damage", 20) * 4.0)  # 必中高伤（4倍普攻）
                        _dodge = getattr(_pl, "dodge_chance", 0.0)
                        _pl.dodge_chance = 0.0   # 锁定必中：不可闪避
                        _pl.take_damage(_dmg, "magic")
                        _pl.dodge_chance = _dodge
                        self.floating_texts.append(FloatingText(_pl.x, _pl.y - 40, "被锁定重创!", color=(255, 60, 60), lifetime=1.2))
                        if hasattr(self, "camera") and self.camera is not None:
                            self.camera.shake(8, 0.5)
                    except Exception:
                        pass
                    continue
                alive.append([_e, _pl, _t])
            self.boss_lock_marks = alive
        # 衰减吸血屏幕效果
        # Mod 每帧钩子
        try:
            trigger_hook(HOOK_GAME_TICK, self, dt)
        except Exception:
            pass
        if self.lifesteal_flash > 0:
            self.lifesteal_flash = max(0, self.lifesteal_flash - dt * 1.5)

        # v2.9.0 抽卡演出推进
        try:
            self.update_gacha_fx(dt)
        except Exception:
            pass

        # v2.8.9 通用动态视野（v2.9.17 起改为镜头跟随预瞄线移动）
        try:
            if hasattr(self, 'update_dynamic_zoom'):
                self.update_dynamic_zoom(dt)
        except Exception:
            pass

        # v2.9.17 冰霜僵尸：周期性投掷冷罐 → 圆形持续冰冻区域
        try:
            self._update_frost_throwers(dt)
            self._update_frost_cans(dt)
        except Exception:
            pass
        try:
            self._update_frost_zones(dt)
        except Exception:
            pass

        # 角色技能：随时间缓慢回血（如医护兵）
        # v2.8.8 修复：此前**只给 P1 回血**，P2/P3/P4 选了医护兵却完全不回血
        # —— 这就是"P2 没有角色效果"的直接原因。改为遍历全部注册玩家。
        self._char_regen_timer = getattr(self, '_char_regen_timer', 0) + dt
        if self._char_regen_timer >= 2.0:
            self._char_regen_timer = 0.0
            for _p in self.registered_players():
                try:
                    if getattr(_p, 'health_regen', 0) > 0 and \
                            getattr(_p, 'alive', False) and not getattr(_p, 'downed', False):
                        _p.heal(_p.health_regen * 2)
                except Exception:
                    pass

        # 聊天输入模式：游戏继续运行，仅跳过玩家输入处理
        keys = pygame.key.get_pressed()
        move_x, move_y = 0, 0
        mouse_angle = 0.0
        sprinting = False  # 默认值，确保所有路径都有定义

        import time
        if self.config.control_mode == ControlMode.KEYBOARD:
            keys = pygame.key.get_pressed()
            # v2.20.1：移动/疾跑走可自定义键位（方向键仍作固定兜底）
            import keybind as _kb
            if keys[_kb.get("move_up")] or keys[pygame.K_UP]:
                move_y = -1
            if keys[_kb.get("move_down")] or keys[pygame.K_DOWN]:
                move_y = 1
            if keys[_kb.get("move_left")] or keys[pygame.K_LEFT]:
                move_x = -1
            if keys[_kb.get("move_right")] or keys[pygame.K_RIGHT]:
                move_x = 1
            # 疾跑检测（自定义键，默认 Ctrl；右 Ctrl 恒为兜底）
            sprinting = bool(keys[_kb.get("sprint")] or keys[pygame.K_RCTRL])
            # v2.9.33：鼠标朝向必须用本帧有效变换（含 zoom），否则拉远视野后
            # 玩家屏幕坐标算错 → 技能/投掷预瞄方向整体歪掉
            _camx, _camy, _vsc = self.view_params_for(self.player)
            player_screen_x = (self.player.x - _camx) * _vsc
            player_screen_y = (self.player.y - _camy) * _vsc
            mouse_pos = pygame.mouse.get_pos()
            mouse_angle = math.atan2(mouse_pos[1] - player_screen_y, mouse_pos[0] - player_screen_x)
            self.mouse_angle = mouse_angle

            # ========= 技能键按住：只更新skill_caster内部数据，不绘制 =========
            if keys[_kb.get("skill")] and self.key_g_held:
                hold_t = time.time() - self.key_g_press_start
                if not self.g_aim_started and hold_t >= self.key_g_long_threshold:
                    self.g_aim_started = True
                    self.player.riot_gear.start_aim(self.mouse_angle)
                    # 【重要】打开瞄准标记，_draw_aim_preview才会执行绘制
                    self.skill_caster.is_aiming = True

                if self.g_aim_started:
                    self.player.riot_gear.update_aim(self.mouse_angle, dt)
                    # 填充skill_caster，复用触控全部数据
                    self.skill_caster.set_player_pos(self.player.x, self.player.y, _camx, _camy)
                    max_dist = self._get_skill_max_distance(self.selected_skill)
                    self.skill_caster.set_max_distance(max_dist)
                    self.skill_caster.set_aim_angle(self.mouse_angle)
                    # v2.9.46：制导导弹不再"鼠标/手指在哪就落哪"（那条路径会让
                    # 落点跟手跑、和自己脚下偏离半个屏幕），统一改成
                    # 「拖拽方向 + 拖拽程度」决定落点，与 P2/摇杆手感一致。
                    self.skill_caster.direct_target = None
                    # 根据鼠标到玩家的屏幕距离动态计算距离比例（范围圈跟随鼠标）
                    mouse_screen_dist = math.hypot(mouse_pos[0] - player_screen_x, mouse_pos[1] - player_screen_y)
                    max_screen_dist = max_dist * _vsc
                    distance_ratio = min(1.0, max(0.1, mouse_screen_dist / max_screen_dist)) if max_screen_dist > 0 else 1.0
                    self.skill_caster.set_distance_ratio(distance_ratio)
            else:
                self.g_aim_started = False

            # ========= 投掷键按住：投掷物瞄准（复用SkillCaster逻辑） =========
            if keys[_kb.get("throw")] and self.key_q_held:
                hold_t = time.time() - self.key_q_press_start
                if not self.q_aim_started and hold_t >= self.key_q_long_threshold:
                    self.q_aim_started = True
                    self.throwable_caster.is_aiming = True

                if self.q_aim_started:
                    _camx, _camy, _vsc = self.view_params_for(self.player)
                    self.throwable_caster.set_player_pos(self.player.x, self.player.y, _camx, _camy)
                    self.throwable_caster.set_max_distance(self.throwable_max_dist)
                    self.throwable_caster.set_aim_angle(self.mouse_angle)
                    # 范围圈跟随鼠标：根据鼠标到玩家的屏幕距离计算距离比例
                    mouse_screen_dist = math.hypot(mouse_pos[0] - player_screen_x, mouse_pos[1] - player_screen_y)
                    max_screen_dist = self.throwable_max_dist * _vsc
                    distance_ratio = min(1.0, max(0.1, mouse_screen_dist / max_screen_dist)) if max_screen_dist > 0 else 1.0
                    self.throwable_caster.set_distance_ratio(distance_ratio)
            else:
                self.q_aim_started = False
        else:
            # 触控模式
            # 防全卡死兜底：逐根手指按"无任何事件的时间"超时强制释放（事件彻底丢失时也能恢复）
            _now_t = time.time()
            # v2.22.6：同屏多人时，P2/P3/P4 仍按住的手指属于其他玩家，绝不能被
            # P1 这个全局看门狗误发 up（否则对方摇杆/按钮会在手指没抬起时被释放，
            # 且不会再有新的 down，表现为"突然划不动"）。
            _other_held = set()
            try:
                _n_hum = int(self.local_human_count() or 1)
                for _si in range(2, _n_hum + 1):
                    if _si == 2:
                        _other_held |= set(getattr(self, "_p2_finger_ids", set()) or set())
                    else:
                        _bag = self._slot_state_bag(_si)
                        _other_held |= set(_bag.get("_p2_finger_ids", set()) or set())
            except Exception:
                _other_held = set()
            for _fid in list(self._active_touch_ids):
                if _fid in _other_held:
                    continue
                if _now_t - self._active_touch_last.get(_fid, 0) > self.touch_stuck_timeout:
                    self.touch_events.append({
                        "type": "up", "pos": self._active_touch_pos.get(_fid, (0, 0)), "id": _fid})
                    self._active_touch_ids.discard(_fid)
                    self._active_touch_pos.pop(_fid, None)
                    self._active_touch_last.pop(_fid, None)
                    logger.debug(f"触控超时强制释放: 手指id={_fid}")
            _tev = []
            for _e in self.touch_events:
                _r = trigger_hook(HOOK_TOUCH_EVENT, _e, self)
                if not (True in _r):
                    _tev.append(_e)
            # 双人/多人同屏：P1 控件只接收自己视口内的按下事件（防止其他玩家区域
            # 误触 P1；up 全收防卡死）。v2.22.6：按 P1 实际视口矩形判定，兼容
            # 并排4个/2x2/自定义积木布局与旋转；旧版硬切左半屏会在非标准布局误杀。
            if self.is_multiplayer_active() and self.state == GameState.PLAYING:
                # 旋转槽位时 self.touch_events 已被逆变换，归属判定要用原始物理坐标
                _raw_down_pos = {}
                try:
                    for _re in (getattr(self, "_touch_raw_events", None) or []):
                        if _re.get("type") == "down":
                            _raw_down_pos[_re.get("id")] = _re.get("pos", (0, 0))
                except Exception:
                    _raw_down_pos = {}

                def _p1_in_own_slot(_e):
                    _p = _raw_down_pos.get(_e.get("id"), _e.get("pos", (0, 0)))
                    try:
                        return self.touch_in_slot(1, _p)
                    except Exception:
                        return _p[0] < self.scaled_width // 2

                _tev = [e for e in _tev if e["type"] != "down" or _p1_in_own_slot(e)]
            # v2.5.5 打断绳索 QTE：被勾期间任意"按下"即登记为待判定单击点（世界坐标，P1 视口 x 偏移 0）
            try:
                if self.player.grappled and self.player.qte_window > 0 and self.player.qte_break_tap is None:
                    for _e2 in _tev:
                        if _e2.get("type") == "down":
                            _sx, _sy = _e2.get("pos", (0, 0))
                            _wx, _wy = self.screen_to_world(_sx, _sy, self.player)
                            self.player.qte_break_tap = (_wx, _wy)
                            break
            except Exception:
                pass
            # v2.9.32：全屏地图打开时，世界操控（摇杆/射击/技能）全部冻结，
            # v2.9.33：小地图已删除，触控不再有地图按钮分支
            if getattr(self, "map_open", False):
                self.joystick.active = False
                _tev = []
            self.joystick.handle_touch(_tev, self.scale, self._active_touch_ids)
            # Windows 触控一体机（班班通等）的触摸以鼠标事件合成为主，up 可能被系统手势/驱动吞掉：
            # 用 mouse.get_pressed 兜底释放"鼠标手指(id=-1)"，防止摇杆/攻击按钮卡在按下态
            mouse_btn = pygame.mouse.get_pressed()
            if not (mouse_btn and mouse_btn[0]):
                if self.joystick.active and self.joystick.touch_id == -1:
                    self.joystick.reset()
                if self.aim_button.active and self.aim_button.touch_id == -1:
                    self.aim_button.active = False
                    self.aim_button.touch_id = None
                    self.aim_button.is_shooting = False
                    self.aim_button.is_aiming = False
                    self.aim_button.knob_offset_x = 0
                    self.aim_button.knob_offset_y = 0
                if self.skill_selector.pressed and self.skill_selector.touch_id == -1:
                    self.skill_selector.pressed = False
                    self.skill_selector.touch_id = None
                    self.skill_selector.wheel_active = False
                    self.skill_selector.is_long_press = False
                    self.skill_selector.should_open_wheel = False
            move_x, move_y = self.joystick.get_direction()

            # 触控疾跑按钮：按住期间疾跑
            sprint_btn = self.touch_buttons.get("sprint")
            if sprint_btn and sprint_btn.pressed:
                sprinting = True

            # v2.12.0：瞄准摇杆（只改朝向，不再开火）
            self.aim_button.handle_touch(_tev, self.scale)
            # v2.22.0：P1 的「乘坐 / 取消」按钮（触控）
            try:
                self._handle_slot_action_buttons(1, _tev)
            except Exception:
                pass
            mouse_angle = self.aim_button.get_angle()
            # 只有手指真的拖出了死区才改朝向；点一下中心不会让人物乱转。
            _aim_has_dir = bool(self.aim_button.active and (
                abs(getattr(self.aim_button, 'knob_offset_x', 0.0)) > 0.5
                or abs(getattr(self.aim_button, 'knob_offset_y', 0.0)) > 0.5))
            if _aim_has_dir:
                self.player.facing_angle = math.degrees(mouse_angle)

            # === 技能轮盘处理 ===
            if self.skill_wheel_active:
                selected_skill = self.skill_wheel.handle_touch(_tev, self.scale)
                if selected_skill is not None:
                    self.selected_skill = selected_skill.skill_type if hasattr(selected_skill, 'skill_type') else selected_skill
                    self.skill_wheel_active = False
                    self.skill_wheel.hide()
                    skill = self.player.skill_tree.get_skill(self.selected_skill)
                    self.floating_texts.append(FloatingText(
                        self.player.x, self.player.y - 40,
                        f"选择技能: {skill.name if skill else '?'}", color=GOLD, lifetime=1.5
                    ))
                elif not self.skill_wheel.active:
                    self.skill_wheel_active = False
            
            if not self.skill_wheel_active:
                self.skill_selector.handle_touch(_tev, self.scale)
                if self.skill_selector.is_showing_wheel():
                    unlocked_objs = self._get_unlocked_skill_objects()
                    current_skill_obj = self.player.skill_tree.get_skill(self.selected_skill)
                    self.skill_wheel.show(unlocked_objs, current_skill_obj)
                    self.skill_wheel_active = True
                elif self.skill_selector.just_released:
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

            # === 武器轮盘处理 ===
            if self.weapon_wheel_active:
                selected_idx = self.weapon_wheel.handle_touch(_tev, self.scale)
                if selected_idx is not None:
                    self.player.switch_weapon(selected_idx)
                    self.weapon_wheel_active = False
                    self.weapon_wheel.hide()
                    weapon = self.player.get_current_weapon()
                    self.floating_texts.append(FloatingText(
                        self.player.x, self.player.y - 40,
                        f"选择武器: {weapon.name}", color=PURPLE, lifetime=1.0
                    ))
            # === 单武器模式：无武器轮盘/切换（局内只有一种武器） ===

            # ===== v2.2.5/11 钩爪瞄准锁定圈：长按瞄准期间每帧更新圈内锁定目标 =====
            _rg_aim = self.player.riot_gear
            if self.skill_caster.is_aiming and self.selected_skill == SkillType.GRAPPLE_PULL:
                _rg_aim.grapple_aiming = True
                # v2.2.11 触控：锚点跟随瞄准方向/距离实时移动（skill_caster.angle 弧度→度）
                _aim_ang = math.degrees(self.skill_caster.angle)
                _aim_dist = self._get_skill_max_distance(self.selected_skill) * self.skill_caster.distance_ratio
                # v2.9.14：让动态视野真正消费技能瞄准距离（此前只是局部变量）
                try:
                    self.player._skill_aim_dist = float(_aim_dist)
                    # v2.9.20：钩爪也是「大范围技能」，预瞄时同样触发视野拉远
                    try:
                        self.player.riot_gear.grapple_max_dist = float(_aim_dist)
                    except Exception:
                        pass
                except Exception:
                    pass
                _rg_aim.update_grapple_lock(self.player.x, self.player.y, self.enemies,
                                            items=getattr(self.world, 'items', None),
                                            aim_angle=_aim_ang, aim_dist=_aim_dist,
                                            players_down=self._downed_teammates_of(self.player),
                                            players_enemy=self._enemy_players_of(self.player),
                                            players_teammate=self._alive_teammates_of(self.player))
            else:
                _rg_aim.grapple_aiming = False
                if not _rg_aim.grapple_active:
                    _rg_aim.grapple_locked_target = None

            # 技能释放按钮 - 支持拖拽改变方向和距离
            _camx, _camy, _vsc = self.view_params_for(self.player)
            self.skill_caster.set_player_pos(self.player.x, self.player.y, _camx, _camy)
            self.skill_caster.set_max_distance(self._get_skill_max_distance(self.selected_skill))
            # 保存释放前的瞄准状态（handle_touch会在up时重置is_aiming）
            cast_result = self.skill_caster.handle_touch(_tev, self.scale)
            # v2.10.5：联机客户端不本地施法 —— 只把这次释放排进网络队列，
            # 由主机用 acting_as(该玩家) 执行（否则客户端特效自嗨、伤害不结算）。
            if cast_result and getattr(self, "net_role", None) == "client":
                self._net_queue_skill(self.skill_caster.angle,
                                      getattr(self.skill_caster, "distance_ratio", 1.0))
                cast_result = False
            # v2.9.46：制导导弹落点 = 摇杆拖拽方向 × 拖拽程度（不再读手指绝对坐标）
            # direct_target 置空即可让 _use_skill_aimed 走 angle + distance_ratio 分支。
            try:
                if self.selected_skill == SkillType.AIRSTRIKE:
                    self.skill_caster.direct_target = None
            except Exception:
                pass
            # v2.2.9 触控长按瞄准：钩爪锁定圈同步更新（修复触控端锁定圈完全失效/中心错位）
            try:
                _rg_t = self.player.riot_gear
                if self.skill_caster.is_aiming and self.selected_skill == SkillType.GRAPPLE_PULL:
                    _rg_t.grapple_aiming = True
                    _aim_t_ang = math.degrees(self.skill_caster.angle)
                    _aim_t_dist = self._get_skill_max_distance(self.selected_skill) * self.skill_caster.distance_ratio
                    _rg_t.update_grapple_lock(self.player.x, self.player.y, self.enemies,
                                              items=getattr(self.world, 'items', None),
                                              aim_angle=_aim_t_ang, aim_dist=_aim_t_dist,
                                              players_down=self._downed_teammates_of(self.player),
                                              players_enemy=self._enemy_players_of(self.player),
                                              players_teammate=self._alive_teammates_of(self.player))
                else:
                    # v2.2.12 修复：释放帧（up 后 is_aiming=False）不得清 locked_target——
                    # 否则"红色锁定"在松开瞬间被清空，钩爪决策拿不到锁定目标导致未勾取。
                    # 锁定态由发射决策（_use_skill_aimed 后）统一清理。
                    _rg_t.grapple_aiming = False
                    if not _rg_t.grapple_active and not cast_result:
                        _rg_t.grapple_locked_target = None
            except Exception:
                pass
            if cast_result:
                # v2.2.3 载具存活时长按技能按钮 → 退出载具（不执行预瞄/施放）
                # v2.5.7 修复：只有当前技能为「载具召唤」时长按才退出载具；
                #   其它技能在载具中照常释放（原来任何技能长按都会被吞掉并强制下车）
                _veh_t = getattr(self.player, 'vehicle', None)
                _is_veh_skill = (self.selected_skill == SkillType.VEHICLE_SUMMON)
                # v2.22.10：旧版只认 was_aiming_on_release；载具召唤是即时技能，
                # 长按不一定进入 aiming，导致"长按下车"偶发失效。补一个按住时长兜底。
                try:
                    import time as _time
                    _held = _time.time() - float(
                        getattr(self.skill_caster, "press_start_time", 0) or 0)
                except Exception:
                    _held = 0.0
                _long_press = bool(
                    getattr(self.skill_caster, "was_aiming_on_release", False)) or _held >= 0.4
                if _veh_t is not None and _veh_t.alive and _is_veh_skill:
                    if _long_press:
                        self._exit_vehicle(self.player)
                    else:
                        self.floating_texts.append(FloatingText(
                            self.player.x, self.player.y - 50, "长按技能按钮退出载具（或点「下车」）", (160, 160, 160), 1.2))
                elif getattr(self.player, 'riding_vehicle', None) is not None and _is_veh_skill:
                    # v2.5.1 乘客：长按技能按钮下车
                    if _long_press:
                        self._exit_vehicle(self.player)
                    else:
                        self.floating_texts.append(FloatingText(
                            self.player.x, self.player.y - 50, "长按技能按钮下车（或点「下车」）", (160, 160, 160), 1.2))
                elif self._find_board_candidate(self.player) is not None and self.is_multiplayer_active():
                    # v2.5.1 附近有同阵营载具：按下技能按钮即上车
                    _bc = self._find_board_candidate(self.player)
                    if _bc is not None:
                        self._board_vehicle(self.player, _bc)
                elif self.skill_caster.was_aiming_on_release:
                    self._use_skill_aimed(self.selected_skill, self.skill_caster.angle, self.skill_caster.distance_ratio,
                                            force_self_pull=self.skill_caster.was_aiming_on_release)
                else:
                    self._use_skill(self.selected_skill)

            # 投掷物释放按钮 - 支持短按快投、长按瞄准
            self.throwable_caster.set_player_pos(self.player.x, self.player.y, _camx, _camy)
            self.throwable_caster.set_max_distance(self.throwable_max_dist)
            throw_result = self.throwable_caster.handle_touch(_tev, self.scale)
            if throw_result and getattr(self, "net_role", None) == "client":
                self._net_queue_throw(self.throwable_caster.angle,
                                      getattr(self.throwable_caster, "distance_ratio", 1.0))
                throw_result = False
            if throw_result:
                if self.throwable_caster.was_aiming_on_release:
                    self._throw_grenade_aimed(self.throwable_caster.angle, self.throwable_caster.distance_ratio)
                else:
                    self._throw_grenade()

            # 投掷物切换按钮
            self.throwable_switch_btn.handle_touch(_tev, self.scale)
            if self.throwable_switch_btn.just_released:
                self._cycle_throwable()

            # 其他按钮
            for name, btn in self.touch_buttons.items():
                if name == "weapon_switch":
                    continue  # 已在上面处理
                btn.handle_touch(_tev, self.scale)
                if name == "shoot" and btn.just_released:
                    if self.player.riot_gear.equipped:
                        self._perform_bash(self.player.facing_angle)
                elif name == "pause" and btn.just_released:
                    self.state = GameState.PAUSED
                elif name == "settle" and btn.just_released:
                    # v2.2.0 争分夺秒：主动结算关卡
                    _ss = getattr(self, '_settle_race_manual', None)
                    if _ss is not None:
                        _ss()

        # v2.12.0：瞄准扇形随按住时长收束（触控摇杆按住才算瞄准）
        try:
            if self.config.control_mode == ControlMode.TOUCH:
                self.player.facing_locked = True
                self.player.update_aim_state(self.aim_button.active, dt)
            else:
                self.player.facing_locked = False
                self.player.update_aim_state(False, dt)
        except Exception:
            pass

        move_len = math.hypot(move_x, move_y)
        if move_len > 1:
            move_x /= move_len
            move_y /= move_len

        # v2.10.5：联机客户端把「本帧真实输入」交给网络层。
        # 输入解析只此一份，网络层不再自己读键鼠/触控，避免两套解析不一致。
        _net_client = (getattr(self, "net_role", None) == "client")
        if _net_client:
            try:
                self.net_ax = float(move_x)
                self.net_ay = float(move_y)
                self.net_aim = float(math.degrees(mouse_angle) % 360.0)
                self.net_sprint = bool(sprinting)
            except Exception:
                pass

        # 盾牌冲撞中：锁定玩家移动方向
        if self.player.riot_gear.charge_active:
            move_x, move_y = 0, 0

        # === 恐惧(FEAR)状态：无法自控，随机乱走 ===
        _fear_buff = self.player.buff_manager.get_buff(BuffType.FEAR) if hasattr(self.player, 'buff_manager') else None
        if _fear_buff is not None and not _fear_buff.is_expired():
            if not hasattr(self, '_fear_rand_angle'):
                self._fear_rand_angle = random.uniform(0, math.pi * 2)
            if not hasattr(self, '_fear_phase'):
                self._fear_phase = 0.0
            # 恐惧：随机乱走（不响应玩家输入），攻击已被 attack_speed_mult=0 禁用
            _fear_speed = 0.9
            _fa = self._fear_rand_angle + math.sin(self._fear_phase * 0.8) * 0.6
            self._fear_phase += dt
            move_x = math.cos(_fa) * _fear_speed
            move_y = math.sin(_fa) * _fear_speed
            sprinting = False

        # 更新防爆套装动画
        self._update_riot_animation(dt)

        # 更新武器切换冷却
        if self.weapon_switch_cooldown > 0:
            self.weapon_switch_cooldown -= dt

        # 应用符文速度加成
        rune_speed_mult = 1.0 + getattr(self, 'rune_buffs', {}).get("speed", 0)
        orig_speed_mult = self.player.speed_mult
        self.player.speed_mult *= rune_speed_mult
        # Mod 钩子：玩家移动覆盖
        for _mv in trigger_hook(HOOK_PLAYER_MOVE, self, move_x, move_y, dt):
            if isinstance(_mv, (tuple, list)) and len(_mv) >= 2:
                try:
                    move_x, move_y = float(_mv[0]), float(_mv[1])
                except Exception:
                    pass
        # v2.0.13：.zmap 效果区（水坑减速 / 尖刺伤害）
        _zone_mult = 1.0
        if getattr(self.world, "zones", None):
            try:
                from zombie_pkg.map_loader import apply_player_zones
                _zone_mult = apply_player_zones(self.world, self.player, dt)
            except Exception:
                pass
        # v2.15.1：导弹视角期间玩家本体不再移动，摇杆只用于操舵
        # v2.19.4：按 owner 判断"我在导弹视角"，不再读全局单槽
        _p1_missile = self.missile_of(self.player)
        # 看门狗：槽表里已经没有活弹却还留着视角 → 立刻清干净
        _mv0 = getattr(self, "missile_view", None)
        if isinstance(_mv0, dict) and not self.missiles_all():
            self.missile_view = None
            self.guided_rocket = None
            self._mv0 = None
            _mv0 = None
        if _p1_missile is not None:
            move_x, move_y = 0.0, 0.0
        # v2.1.3：同屏双人 P1 升级选卡时暂停 P1 移动/受击（怪物脱锁由目标选择处处理）
        _p1_paused = bool(getattr(self.player, 'upgrade_paused', False))
        if not _p1_paused:
            # v2.2.0 载具期间：载具移动/撞击/开火逻辑接管玩家移动
            _veh = getattr(self.player, 'vehicle', None)
            if _veh is not None and _veh.alive:
                _veh.update(dt)
                _veh.move(move_x * _zone_mult, move_y * _zone_mult, dt,
                          self.world.clamp_position, world=self.world)
                self.player.x, self.player.y = _veh.x, _veh.y
                # 载具撞击伤害
                try:
                    _hits = _veh.ram_enemies(self.enemies, self.damage_numbers, self.particles)
                    # v2.9.9：载具也要能撞敌方玩家（此前只撞僵尸）
                    try:
                        _ovt = getattr(_veh, 'owner_team', None)
                        if _ovt is None:
                            _ovt = getattr(self.player, 'team_id', None)
                        _veh.ram_targets(self.enemies, self.damage_numbers,
                                         self.particles,
                                         players=self._other_players(),
                                         owner_team=_ovt)
                    except Exception:
                        pass
                    for _e in _hits:
                        if not getattr(_e, 'alive', False):
                            self._on_enemy_death(_e)
                except Exception:
                    pass
                # 玩家 update 只处理状态/冷却（移动已由载具接管）
                self.player.update(dt, 0.0, 0.0, mouse_angle, self.world, sprinting=False)
            # v2.2.6：载具被打爆检测移到独立分支（原嵌套在 alive 块内，dead 后永远进不去 → CD 不触发）
            if _veh is not None and not _veh.alive:
                self._vehicle_destroyed()
            elif _veh is None:
                # v2.5.1 阵营载具乘客：位置由载具 update 同步，禁用玩家位移（射击/技能照常）
                _rv2 = getattr(self.player, 'riding_vehicle', None)
                if _rv2 is not None and getattr(_rv2, 'alive', False):
                    self.player.update(dt, 0.0, 0.0, mouse_angle, self.world, sprinting=False)
                else:
                    # v2.2.10 修复：钩爪自我拉拽期间禁用玩家额外位移（拉回独占位移，
                    # 防"故意不走蹭无敌"）——玩家输入 move 清零，仅由 gear self_pull 拉回
                    try:
                        if getattr(self.player, 'riot_gear', None) is not None and \
                                getattr(self.player.riot_gear, 'grapple_state', None) == "self_pull":
                            move_x, move_y = 0.0, 0.0
                    except Exception:
                        pass
                    _fx0, _fy0 = self.player.x, self.player.y
                    self.player.update(dt, move_x * _zone_mult, move_y * _zone_mult,
                                       mouse_angle, self.world, sprinting=sprinting)
                    # v2.15.4：导弹视角期间把玩家钉在原地（地形水坑/传送带等
                    # 会在 update 内给玩家带来几像素的缓慢位移，测试里表现为
                    # "按移动键时玩家仍会挪动"）
                    try:
                        if self.missile_of(self.player) is not None:
                            self.player.x, self.player.y = _fx0, _fy0
                    except Exception:
                        pass
                # 符文：再生效果
                if hasattr(self, 'rune_manager'):
                    regen = self.rune_manager.get_bonus("regen")
                    if regen > 0 and self.player.hp < self.player.max_hp:
                        self.player.hp = min(self.player.max_hp, self.player.hp + regen * dt)
        # speed_mult 已乘符文加成，无论暂停与否都必须恢复
        self.player.speed_mult = orig_speed_mult
        # 盾牌冲撞 / v2.7.0 无畏冲锋更新（移动+碰撞伤害；P1 升级暂停时不更新）
        if not _p1_paused:
            self._update_charge(dt)
        # v2.7.0：同屏双人时同步更新 P2 的冲撞/无畏冲锋
        _p2c = getattr(self, 'player2', None)
        if _p2c is not None and getattr(_p2c, 'riot_gear', None) is not None:
            if getattr(_p2c.riot_gear, 'charge_active', False):
                self._update_charge(dt, player=_p2c)
        # 过热倾泻：计时 + 射速加成（冷却额外递减）+ 灼烧枪口特效
        # v2.5.7：抽成 P1/P2 共用函数（此前 P2 只被赋值，计时器从不递减 → 永久过热）
        self._update_overdrive(self.player, dt)
        self._update_plasma_overload(self.player, dt)
        # 显示玩家受到的buff伤害数字
        for dmg, dtype in getattr(self.player, 'buff_damage_events', []):
            if dmg > 0:
                self.damage_numbers.append(DamageNumber(
                    self.player.x + random.uniform(-15, 15), 
                    self.player.y - 20, 
                    dmg, damage_type=dtype
                ))
        self.player.buff_damage_events = []
        # v2.15.0：战术扫描的计时/脉冲/清理统一由 _update_scan 处理
        # v2.9.31：护甲耐久归零 → 爆甲提示
        try:
            if getattr(self.player, "_armor_break_pending", False):
                self.player._armor_break_pending = False
                self.floating_texts.append(FloatingText(
                    self.player.x, self.player.y - 50, "护甲破损！", color=(255, 120, 80), lifetime=1.8))
        except Exception:
            pass
        self.player.x, self.player.y = self.world.clamp_position(
            self.player.x, self.player.y, self.player.size)
        # 战吼计时器
        if self.war_cry_timer > 0:
            self.war_cry_timer -= dt
        # debuff统计和燃烧存活时间
        if self.session:
            debuff_count = len([b for b in self.player.buff_manager.get_active_buffs() if b.is_debuff])
            self.session.update_max_debuffs(debuff_count)
            if self.player.buff_manager.has_buff(BuffType.BURN):
                self.session.add_burning_survive_time(dt)

        # 更新世界
        # v2.5.7：PvP 毒圈更新（收缩 + 圈外伤害）
        try:
            self._update_pvp_zone(dt)
        except Exception:
            pass
        # v2.5.7：世界更新考虑所有活跃玩家（道具刷新/区块生成按每个玩家进行）
        _wpos = []
        try:
            for _pp in self._all_players():
                if _pp is None or _pp is self.player:
                    continue
                if not getattr(_pp, 'alive', True) or getattr(_pp, 'downed', False):
                    continue
                _wpos.append((_pp.x, _pp.y))
        except Exception:
            _wpos = []
        # v2.8.1 防御：world 缺失时不要抛 NoneType 异常打断整帧
        if getattr(self, 'world', None) is not None:
            self.world.update(dt, self.player.x, self.player.y, _wpos)

        # === Buff视觉效果 ===
        self._update_buff_visuals(dt)

        # 更新尸潮管理器
        # v2.22.11 实操教程：不跑尸潮导演（教程用脚本刷怪，避免尸潮/Boss 干扰新手）
        if getattr(self, 'horde_manager', None) is not None and not getattr(self, 'tutorial_active', False):
            self.horde_manager.update(dt)

        # 尸潮音乐切换
        if self.horde_manager is not None and self.horde_manager.is_horde_active() \
                and not getattr(self, 'tutorial_active', False):
            self.assets.play_music("horde")
            self._music_context = 'horde'
        elif (hasattr(self, '_was_horde') and self._was_horde
              and self.horde_manager is not None and not self.horde_manager.is_horde_active()):
            # 尸潮结束，记录存活
            if self.session:
                self.session.add_horde_survived()
            # 尸潮结束，恢复地图专属音乐（争分夺秒模式恢复 race 专用配乐）
            map_music = self._resolve_map_music()
            self.assets.play_music(map_music)
            self._music_context = 'explore'
            # 尸潮奖励：根据规模刷新对应奖励
            self._spawn_horde_rewards()
        self._was_horde = bool(self.horde_manager is not None and self.horde_manager.is_horde_active())

        # v3.0.0 自适应音乐：核弹小曲 > Boss 专属曲 > 尸潮曲 > 场景曲。
        # 仅在 PLAYING 状态运行，避免覆盖结算/胜利音乐；play_music 内部按曲目去重。
        try:
            if getattr(self.state, "name", "") == "PLAYING":
                import time as _time
                _nuke = _time.time() < float(getattr(self, "_nuke_music_until", 0) or 0)
                _boss = None
                if not _nuke:
                    _bd = 1e18
                    _px = float(getattr(self.player, "x", 0) or 0)
                    _py = float(getattr(self.player, "y", 0) or 0)
                    for _e in getattr(self, "enemies", []) or []:
                        if getattr(_e, "is_boss", False) and float(getattr(_e, "hp", 1) or 0) > 0:
                            _d = math.hypot(float(getattr(_e, "x", 0)) - _px,
                                             float(getattr(_e, "y", 0)) - _py)
                            if _d < _bd:
                                _bd = _d
                                _boss = _e
                _horde = (self.horde_manager is not None
                          and self.horde_manager.is_horde_active()
                          and not getattr(self, "tutorial_active", False))
                if _nuke:
                    self.assets.direct_music("nuke", nuke=True)
                    self._music_context = "nuke"
                elif _boss is not None:
                    self.assets.direct_music("boss", boss=_boss)
                    self._music_context = "boss"
                elif _horde:
                    self.assets.direct_music("horde")
                    self._music_context = "horde"
                else:
                    self.assets.direct_music("scene", map_name=self._resolve_map_music())
                    self._music_context = "explore"
        except Exception:
            pass

        # v2.10.6：镜面护盾计时/反伤、涅槃残响 30 秒与崩解（所有玩家）
        try:
            self._update_mirror(dt)
            # v2.14.0 新技能：固定弧障计时 / 远火炮弹弧线
            self._update_bulwark(dt)
            # v2.18.0：360° 环墙——敌对玩家/敌方支援单位进不来，友方可自由穿行
            self._bulwark_block_players(dt)
            # v2.18.0：人权（人形单位）体积分离
            self._humanoid_body_push(dt)
            self._update_artillery(dt)
            # v2.22.10：停放的中立载具推进计时器/清理
            self._update_parked_vehicles(dt)
        except Exception:
            pass

        # ========== 故事模式核心逻辑 ==========
        if self.config.game_mode == GameMode.STORY:
            self._update_story_mode(dt)

        # 检查升级选择（同屏双人：P1/P2 各自升级，半屏显示并标注是谁）
        # v2.1.3：双人模式改为 per-player 暂停升级 —— 不再切全局 SKILL_SELECT，
        # 升级玩家进入选卡弹窗（半屏）且怪物脱锁/免伤，另一玩家游戏完全不受影响
        _mp = self.is_multiplayer_active() and self.multiplayer_mode == "same_screen"
        # v2.9.11 重构：升级会话按玩家完全独立。
        # 旧代码末尾有一个无条件 break —— 每帧只处理第一个待升级的玩家，
        # 且 _upgrade_pause_player / pending_upgrade_for / _upgrade_pause_timer
        # 全是**单值**，输入层和渲染层也只认 selector(P1)。
        # 结果：两人同时连升多级时，没被选中的一方既不弹卡也不渲染，
        # 只能干等对方把所有级选完（甚至永远等不到）。
        _mp = self.is_multiplayer_active() and self.multiplayer_mode == "same_screen"
        # v2.10.5：联机不做「全局选卡」——旧版会把整个 update 卡在 SKILL_SELECT，
        # 主机不跑世界、也不发快照，客户端跟着一起罚站（表现为"突然全场不动"）。
        # 联机改为自动强化：按「升级超时自动选择」的同一套规则取第一张。
        # v2.10.7：联机升级恢复"选卡页" —— 主机为每个升级的玩家开一张卡页
        # （自己本地全屏覆盖、远端玩家下发卡面数据），世界照常运行；
        # 超时才按第一张自动选。旧版联机是"静默自动强化"，玩家看不到任何卡。
        if getattr(self, "net_role", None) in ("host", "client"):
            _mp = None
            try:
                self._net_upgrade_tick(dt)
            except Exception:
                pass
        if self.state != GameState.SKILL_SELECT and getattr(self, "net_role", None) is None:
            # v2.22.6：同屏多人按实际启用槽位 P1..Pn 逐个开卡（旧版写死 P1/P2，
            # P3/P4 升级永远不弹卡）；单机仍只处理 P1 并走全局 SKILL_SELECT。
            if _mp:
                try:
                    _n_slots = max(1, min(4, int(self.local_human_count() or 1)))
                except Exception:
                    _n_slots = 2
                _pairs = []
                for _i in range(1, _n_slots + 1):
                    _p = None
                    try:
                        _p = self.player_of_slot(_i)
                    except Exception:
                        _p = getattr(self, "player" if _i == 1 else "player%d" % _i, None)
                    if _p is not None:
                        _pairs.append((_p, "P%d" % _i))
            else:
                _pairs = [(self.player, "P1")]
            for _pl, _tag in _pairs:
                if not _pl or not _pl.pending_level_up:
                    continue
                if _mp and getattr(_pl, 'upgrade_paused', False):
                    continue
                if _pl.skill_cards:
                    _region = self.upgrade_region_for(_tag) if _mp else None
                    _title = f"{_tag} 升级！选择你的强化"
                    _sub = f"{_tag} 等级 {_pl.level} → 选择技能卡"
                    if _mp:
                        # 双人：per-player 暂停，不切全局状态，两人可同时选
                        self._upgrade_pause_player = _tag   # 兼容旧代码
                        self.pending_upgrade_for = _tag
                        _pl.upgrade_paused = True
                        _pl.upgrade_grace_timer = self.UPGRADE_GRACE_TIME
                        _pl.upgrade_auto_timer = self.UPGRADE_AUTO_PICK_TIME
                        try:
                            self._reset_touch_state_for(_tag)
                        except Exception:
                            pass
                        self.selector_for(_tag).show(
                            _pl.skill_cards, region=_region,
                            title=_title, subtitle=_sub)
                    else:
                        # 单机：仍走全局 SKILL_SELECT
                        self.state = GameState.SKILL_SELECT
                        self.pending_upgrade_for = _tag
                        self.skill_card_selector.show(
                            _pl.skill_cards, region=None,
                            title=_title, subtitle=_sub)
                    if self.session:
                        self.session.add_level_up()
                    self.assets.play_sound("level_up")
                    if not _mp:
                        break          # 单机一帧只处理一个
                else:
                    _pl.pending_level_up = False
                    _pl.pending_levels = 0

        # v2.5.6：升级选卡保护倒计时 + 超时自动选卡（防卡界面无限无敌）
        self._update_upgrade_pause(dt)
        # v2.7.1：BOSS 台词字幕（非阻塞，游戏全程继续运行）
        try:
            self._update_subtitles(dt)
        except Exception:
            pass
        # v2.8.0 全局回放采样 + 打击反馈推进
        try:
            self._replay_tick(dt)
        except Exception:
            pass
        try:
            self._feedback_tick(dt)
        except Exception:
            pass

        # 自动射击 / 盾肘击【修改】
        auto_shoot = False
        # v2.1.3：P1 升级选卡暂停射击/肘击（触控模式下 P1 输入也已暂停）
        if (not bool(getattr(self.player, 'upgrade_paused', False))
                and not getattr(self, 'map_open', False)):
            if self.config.control_mode == ControlMode.KEYBOARD:
                mouse_left = pygame.mouse.get_pressed()[0]
                # 装备防爆套装，鼠标左键执行肘击，不再开火
                # v2.8.8：无畏冲锋期间禁用肘击（冲锋只能靠摇杆/方向键转向）
                if mouse_left and self.player.can_act() and \
                        not getattr(self.player, 'fearless_charge_active', False):
                    # v2.9.32：只要装备了防爆套装，左键永远是肘击——
                    # 不再看 riot_anim_state（旧逻辑装备动画未结束时被吞掉，
                    # 于是 AWM 等 hold_charge 武器反而进入了长按蓄力/拉远视野）
                    if self.player.riot_gear.equipped:
                        if self.player.riot_gear.can_bash():
                            self._perform_bash(math.degrees(mouse_angle))
                        # 无论能否肘击都**不进入射击/蓄力**，避免"装备时还能开枪/拉远"
                    else:
                        auto_shoot = True
                elif not getattr(self.player, 'fearless_charge_active', False):
                    auto_shoot = bool(mouse_left and self.player.can_act())
                # v2.20.1：键盘射击键（默认 J，可改）也能开火，K 恒为兜底；
                # 以前键控只认鼠标左键，"射击"键位在设置里改了也没用。
                try:
                    import keybind as _kb2
                    _ks = pygame.key.get_pressed()
                    if (not auto_shoot) and self.player.can_act() and (
                            _ks[_kb2.get("fire")] or _ks[pygame.K_k]):
                        auto_shoot = True
                except Exception:
                    pass
            else:
                # v2.12.0：开火只由射击按钮决定（点按单发 / 长按连发）；
                # 保留 aim_button.is_shooting 作为旧测试的兼容入口。
                _sb_now = self.touch_buttons.get("shoot")
                # v2.15.3：单帧点按（按下+松开落在同一帧）时 pressed 会被立即清回
                # False → 旧逻辑这一枪根本没开。这里补 just_pressed，并加 0.12s
                # 锁存，保证"点一下必出一发"，长按照常连发。
                if _sb_now is not None and (getattr(_sb_now, 'pressed', False)
                                            or getattr(_sb_now, 'just_pressed', False)):
                    self._p1_shoot_latch = 0.12
                else:
                    self._p1_shoot_latch = max(0.0, float(getattr(self, '_p1_shoot_latch', 0.0)) - float(dt))
                auto_shoot = bool((_sb_now and _sb_now.pressed)
                                  or float(getattr(self, '_p1_shoot_latch', 0.0)) > 0
                                  or getattr(self.aim_button, 'is_shooting', False))

        # v2.15.0：导弹视角下射击键改为「主动引爆」，不再触发射手武器
        _mv_fire = False
        if self.missile_of(self.player) is not None:
            _mv_fire = bool(auto_shoot)   # v2.15.4：这次按下代表"引爆"
            auto_shoot = False

        # v2.10.5：客户端本地子弹活不过一帧（net_client_frame 每帧清空 projectiles），
        # 所以客户端「不本地开枪」，只把 shoot 交给主机，伤害与弹道由主机快照回传。
        if getattr(self, "net_role", None) == "client":
            try:
                # v2.15.4：导弹视角下的按键也要上行，否则房客永远引爆不了自己的导弹
                self.net_shoot = bool(auto_shoot or _mv_fire)
            except Exception:
                pass
            auto_shoot = False

        # ========== v2.5.6 蓄力预瞄武器（AWM / 轨道炮）============
        # 规则：按住开火键 = 蓄力（显示弹道预瞄线，角度随摇杆/鼠标实时更新），松开 = 开火一次。
        # v2.5.5 实现存在三处 bug，本版全部修正：
        #   ① 蓄力中只置 auto_shoot=False，但开火分支并未检查该标记 → 「未松开就发射」；
        #   ② 松开分支被包在「要求 auto_shoot 为真」的外层 elif 内 → 永远不可达 → 松开不开火；
        #   ③ 蓄力角度从不清除 → 「预瞄线卡死，不消失也不改变」。
        _fire_angle = None       # 本帧实际开火角度（松开瞬间的蓄力角）
        _charge_blocked = False  # True=按住蓄力中，本帧禁止开火
        _charge_weapon = None
        try:
            _veh_now = getattr(self.player, 'vehicle', None)
            if _veh_now is None or not _veh_now.alive:
                _charge_weapon = self.player.get_current_weapon()
        except Exception:
            _charge_weapon = None
        if (_charge_weapon is not None and getattr(_charge_weapon, "hold_charge", False)
                and self.config.control_mode != ControlMode.TOUCH
                and not self.player.riot_gear.equipped
                and float(getattr(self.player, "plasma_overload_timer", 0.0) or 0.0) <= 0):
            _saved_aim = getattr(self.player, "_awm_saved", None)
            # v2.9.17：P1 触控/键控下 auto_shoot 可能为 False（射击按钮
            # 走的是另一条路径），但蓄力依旧应当进行。用"按住射击"通用
            # 标志驱动扇形与散布收敛，避免 P1 完全没有扇形也没有散布。
            try:
                _holding = bool(auto_shoot or getattr(self.aim_button, 'is_shooting', False)
                                or getattr(self.aim_button, 'is_aiming', False))
                if getattr(self, "map_open", False):
                    _holding = False
                if _holding and not _p1_paused:
                    if getattr(self.player, '_awm_saved', None) is None:
                        self.player._awm_saved = float(getattr(self.player, 'facing_angle', 0.0) or 0.0)
                    self.player._charge_active = True
                    if getattr(self.player, '_charge_start_t', None) is None:
                        self.player._charge_start_t = time.time()
                else:
                    self.player._charge_active = False
            except Exception:
                pass
            if auto_shoot and not _p1_paused:
                # 按住：实时更新蓄力角（拖拽时预瞄线跟随摇杆），本帧不开火
                self.player._awm_saved = mouse_angle
                _charge_blocked = True
                # v2.8.8 蓄力收敛：记录蓄力起始时间，供散布扇形收敛 + 视野拉大使用
                if getattr(self.player, '_charge_start_t', None) is None:
                    self.player._charge_start_t = time.time()
            elif _saved_aim is not None and not _p1_paused:
                # 松开：按蓄力角开火一次，并立刻清空预瞄（预瞄线立即消失，不再卡死）
                _fire_angle = _saved_aim
                # v2.9.3 关键修复：散布值必须**先固化再清空**。
                # 此前这里清掉 _awm_saved 后，下面的收敛计算走 else 分支把
                # _charge_spread 置 None，等真正开火时读到的已是 None
                # → 扇形在收窄、子弹却依然笔直。现在先把收敛结果存进
                # _fire_spread 供本次开火使用。
                _cs_now = getattr(self.player, "_charge_spread", None)
                try:
                    self.player._fire_spread = (
                        float(_cs_now) if _cs_now is not None else None)
                except Exception:
                    self.player._fire_spread = None
                self.player._awm_saved = None
                self.player._charge_start_t = None
                # v2.9.15：松开这一帧就把扇形状态清掉，只保留 _fire_spread
                # 给本次开火用。旧版 _charge_spread 残留 → 扇形永久显示。
                self.player._charge_spread = None
                self.player._charge_ratio = 0.0
        elif getattr(self.player, "_awm_saved", None) is not None:
            self.player._awm_saved = None
            self.player._charge_start_t = None
            self.player._charge_spread = None
            self.player._charge_ratio = 0.0
            self.player._fire_spread = None

        # ==================================================================
        # v2.8.8 蓄力武器的"散布收敛"与"视野拉远"
        # ------------------------------------------------------------------
        # 按住开火键时：
        #   1) 子弹散布由一个**大扇形**逐渐收窄（圆心角随蓄力时长变小），
        #      收敛到阈值后达到该武器最小散布 —— 直观表达"越稳越准"；
        #   2) 视野（摄像机缩放）随蓄力逐渐拉远，直至能看见子弹的极限射程，
        #      模拟狙击手"屏息拉远观察"的体验。
        # 松开即恢复。
        # ==================================================================
        _charge_t = 0.0
        _charge_ratio = 0.0
        _charge_w = _charge_weapon
        if _charge_w is not None and getattr(_charge_w, "hold_charge", False) \
                and (getattr(self.player, "_awm_saved", None) is not None
                     or getattr(self.player, "_charge_active", False)):
            _st = getattr(self.player, "_charge_start_t", None)
            if _st is not None:
                _charge_t = max(0.0, time.time() - _st)
            _full = float(getattr(_charge_w, "charge_full_time", 1.2) or 1.2)
            _charge_ratio = max(0.0, min(1.0, _charge_t / _full))
            # 1) 散布收敛：扇形圆心角从 spread 上限线性收敛到下限
            try:
                _sp_max = float(getattr(_charge_w, "charge_spread_max",
                                        getattr(_charge_w, "spread", 0.06) or 0.06) or 0.06)
                _sp_min = float(getattr(_charge_w, "charge_spread_min", 0.0) or 0.0)
                _cur_spread = _sp_max + (_sp_min - _sp_max) * _charge_ratio
                self.player._charge_spread = _cur_spread
                self.player._charge_ratio = _charge_ratio
            except Exception:
                pass
            # v2.9.18：视野拉远统一由 update_dynamic_zoom 处理。
            # 旧版这里另写一套 zoom，与通用 zoom 同帧抢写 camera.zoom，
            # 导致"蓄力能拉远、松开回不去"以及全模式不一致。已删除。
        elif getattr(self.player, "_charge_zoom_active", False):
            self.player._charge_zoom_active = False
            self.player._charge_spread = None
            self.player._charge_ratio = 0.0
        elif getattr(self.player, "_awm_saved", None) is not None:
            # 当前武器不是蓄力武器（切武器/装备被卸下等）：清理残留预瞄，避免预瞄线卡死
            self.player._awm_saved = None

        # v2.2.3 载具开火独立于防爆套装/装备动画条件（装备防爆套装也能发射载具武器）
        _veh = getattr(self.player, 'vehicle', None)
        if _veh is not None and _veh.alive and _veh.can_shoot:
            if auto_shoot and self.player.can_act():
                rune_dmg_mult = 1.0 + getattr(self, 'rune_buffs', {}).get("damage", 0)
                _projs = _veh.fire(
                    self.player.x, self.player.y, self.player.facing_angle,
                    self.player.damage_mult * self.player.damage_boost_mult * self.player.buff_manager.get_damage_mult() * rune_dmg_mult)
                self.projectiles.extend(_projs)
                if _projs:
                    self.assets.play_sound_random(["shoot_pistol", "shoot_smg"])
        elif (auto_shoot or _fire_angle is not None) and self.player.can_act() and not self.player.riot_gear.equipped and self.riot_anim_state != "equipping":
            weapon = None  # 防御：weapon_type 为 None（异常存档兜底）
            if _veh is None or not _veh.alive:
                weapon = self.player.get_current_weapon()
            # v2.5.6 蓄力武器：按住期间抑制开火（仅在松开瞬间开火一次）
            _shot_angle = _fire_angle if _fire_angle is not None else mouse_angle
            # v2.9.3：固化散布只在本次开火生效，用完即清（平射回归基础散布）
            if _fire_angle is None:
                try:
                    self.player._fire_spread = None
                except Exception:
                    pass
            if weapon is not None and getattr(weapon, "hold_charge", False) and _charge_blocked:
                pass  # 蓄力中 → 本帧不开火（预瞄线由 draw 渲染）
            # v2.1.3：防御 weapon/weapon_type 为 None（异常存档兜底，不再崩溃）
            elif weapon is not None and getattr(weapon, "weapon_type", None) is not None and weapon.can_fire():
                # 过热倾泻buff：无限弹药
                if getattr(self.player, 'overdrive_timer', 0) > 0 and hasattr(weapon, 'current_ammo') and weapon.current_ammo != "∞":
                    weapon.current_ammo = min(weapon.max_ammo, weapon.current_ammo + 1)
                # 符文伤害加成
                rune_dmg_mult = 1.0 + getattr(self, 'rune_buffs', {}).get("damage", 0)
                trigger_hook(HOOK_PLAYER_FIRE, weapon, self.player)
                _fire_mult = self.player.damage_mult * self.player.damage_boost_mult * self.player.buff_manager.get_damage_mult() * rune_dmg_mult * self.player.damage_multiplier
                # v2.5.2 近战武器（死神镰刀等）吃全部近战系列技能：
                # MELEE_DAMAGE / BERSERKER / COMBO_MASTER 并入火力乘区；
                # MELEE_SPEED 压缩发射冷却；MELEE_RANGE 临时扩剑气射程；LIFESTEAL 命中回血
                _is_near = getattr(weapon, "is_scythe", False) or getattr(weapon, "is_melee", False)
                _melee_bonus_speed = 1.0
                _melee_bonus_range = 1.0
                if _is_near and getattr(self.player, 'skill_tree', None):
                    _st = self.player.skill_tree
                    # 近战伤害
                    _melee_dmg_skill = _st.get_skill(SkillType.MELEE_DAMAGE)
                    if _melee_dmg_skill and _melee_dmg_skill.current_level > 0:
                        _fire_mult *= (1.0 + _melee_dmg_skill.current_level * 0.25)
                    # 狂暴（低血量增伤）
                    _berserker_skill = _st.get_skill(SkillType.BERSERKER)
                    if _berserker_skill and _berserker_skill.current_level > 0:
                        _hp_ratio = self.player.hp / max(1, self.player.max_hp)
                        if _hp_ratio < 0.5:
                            _dmg_bonus = _berserker_skill.current_level * 0.3
                            if _berserker_skill.current_level >= 3 and _hp_ratio < 0.2:
                                _dmg_bonus += 0.5
                            _fire_mult *= (1.0 + _dmg_bonus)
                    # 连击大师
                    _combo_skill = _st.get_skill(SkillType.COMBO_MASTER)
                    if _combo_skill and _combo_skill.current_level > 0:
                        _max_layers = [0, 5, 8, 10][_combo_skill.current_level]
                        _per_layer = [0, 0.05, 0.08, 0.10][_combo_skill.current_level]
                        _cc = min(getattr(self, 'melee_combo_count', 0), _max_layers)
                        _fire_mult *= (1.0 + _cc * _per_layer)
                    # 近战攻速（发射后压缩冷却）
                    _melee_speed_skill = _st.get_skill(SkillType.MELEE_SPEED)
                    if _melee_speed_skill and _melee_speed_skill.current_level > 0:
                        _melee_bonus_speed = 1.0 + _melee_speed_skill.current_level * 0.2
                    # 近战范围（发射前临时扩射程）
                    _melee_range_skill = _st.get_skill(SkillType.MELEE_RANGE)
                    if _melee_range_skill and _melee_range_skill.current_level > 0:
                        _melee_bonus_range = 1.0 + _melee_range_skill.current_level * 0.15
                _orig_range = weapon.range
                if _melee_bonus_range != 1.0:
                    weapon.range = int(weapon.range * _melee_bonus_range)
                try:
                    proj_list = weapon.fire(
                        self.player.x, self.player.y, _shot_angle,
                        _fire_mult, self.player.speed_mult,
                        player=self.player
                    )
                finally:
                    weapon.range = _orig_range
                if _melee_bonus_speed != 1.0:
                    weapon.cooldown_timer = max(0.0, weapon.cooldown_timer / _melee_bonus_speed)
                self.projectiles.extend(proj_list)
                # v2.17.0：开火制造噪音——草丛里开枪等于把自己喊出去
                if proj_list:
                    try:
                        self._mark_noise(self.player,
                                         self._weapon_noise_radius(weapon),
                                         1.35, kind="gun")
                    except Exception:
                        pass
                # v2.9.15：本次射击消费完收敛散布，立刻清空，避免影响下一发
                if _fire_angle is not None:
                    self.player._fire_spread = None
                    self.player._charge_zoom_active = False
                # 过热倾泻灼烧：子弹附带火焰
                if getattr(self.player, 'overdrive_burn', False):
                    for _p in proj_list:
                        _p.is_flame = True
                
                # 近战武器攻击处理
                if getattr(weapon, "melee_attack_triggered", False):
                    weapon.melee_attack_triggered = False
                    self._start_melee_attack(weapon, _shot_angle)
                
                # 记录射击
                if self.session:
                    self.session.add_shot_fired()
                # 播放射击音效
                if getattr(weapon, "is_melee", False):
                    self.assets.play_sound_random(["melee_swing", "shoot_pistol"])
                elif getattr(weapon, "is_scythe", False):
                    # 死神镰刀：剑气挥砍音效
                    self.assets.play_sound_random(["melee_swing", "shoot_pistol"])
                elif getattr(weapon, "is_throwable", False):
                    self.assets.play_sound("grenade_throw")
                else:
                    # v2.1.3：weapon_type 兜底（防御 Weapon(None) 遗留对象）
                    _wt = getattr(weapon, "weapon_type", None)
                    wtype = _wt.name.lower() if _wt is not None else "pistol"
                    sound_key = wtype if wtype in SOUND_MAP else "pistol"
                    self.assets.play_sound_random(SOUND_MAP.get(sound_key, ["shoot_pistol"]))
                if self.config.screen_shake:
                    self.camera.shake(weapon.shake_intensity, 0.08)

        # 同步换弹状态到射击按钮 - 增强
        if self.config.control_mode == ControlMode.TOUCH:
            weapon = self.player.get_current_weapon()
            shoot_btn = self.touch_buttons.get("shoot")
            if shoot_btn and weapon:
                if weapon.is_reloading:
                    shoot_btn.is_reloading = True
                    shoot_btn.reload_progress = 1.0 - (weapon.reload_timer / weapon.reload_time) if weapon.reload_time > 0 else 0
                else:
                    shoot_btn.is_reloading = False
                    # 武器自身冷却也显示
                    if weapon.cooldown_timer > 0 and weapon.fire_rate > 0:
                        shoot_btn.cooldown = weapon.cooldown_timer
                        shoot_btn.max_cooldown = weapon.fire_rate
                    else:
                        shoot_btn.cooldown = 0

        # 死神镰刀换弹期间：形成大圆形横扫区域（持续伤害+特效）
        _cw = self.player.get_current_weapon()
        if getattr(_cw, "is_scythe", False) and _cw.is_reloading:
            self._update_scythe_sweep(_cw, dt)

        # 防爆套装自动肘击
        if self.player.riot_gear.equipped and self.config.control_mode == ControlMode.TOUCH:
            _sb_bash = self.touch_buttons.get("shoot")
            if _sb_bash and _sb_bash.pressed and self.player.riot_gear.can_bash():
                self._perform_bash(self.player.facing_angle)

        # v2.6.0：开发者面板禁用僵尸刷新（任一玩家开启则全局禁用）
        _spawn_disabled = False
        try:
            for _idx in (1, 2, 3, 4):
                _dst = self._dev_state(_idx)
                if getattr(_dst, 'disable_zombie_spawn', False):
                    _spawn_disabled = True
                    break
        except Exception:
            pass
        # 生成敌人 - 尸潮期间大量刷新，非尸潮期间少量刷新
        # 同屏多人：怪物按玩家人数调整难度（上限×1.8 + 额外刷新频率）
        # v2.22.11 实操教程：关闭常规刷怪/尸潮，改由 TutorialMixin 脚本刷少量弱丧尸
        if getattr(self, "tutorial_active", False):
            try:
                self._update_tutorial(dt)
            except Exception as _tut_e:
                logger.warning(f"教程更新异常: {_tut_e}")
            _spawn_disabled = True
        spawn_type = self.horde_manager.should_spawn() if not _spawn_disabled else None
        # v2.9.43：伪神在场 = 终局，场上不再刷新任何怪物（旧怪照常残留在场）
        if getattr(self, "falsegod", None) is not None:
            spawn_type = None
        mp_mult = 1.8 if self.is_multiplayer_active() else 1.0
        max_enemies = 80 if self.horde_manager.is_horde_active() else 25
        if not hasattr(self, 'time_slow_active') or not self.time_slow_active:
            pass
        else:
            max_enemies = int(max_enemies * 0.7)
        max_enemies = int(max_enemies * mp_mult)
        # v2.9.35：容量满时不能「吃掉」Boss。旧版 should_spawn 已把
        # boss_spawned_this_horde 置 True，若此时因 80 上限跳过生成，
        # 这个 Boss（尤其第 4 波保底伪神）就永远不会再出现。
        if spawn_type and len(self.enemies) >= max_enemies:
            _bt = spawn_type[0] if isinstance(spawn_type, tuple) else spawn_type
            if _bt in (EnemyType.BOSS_LONG, EnemyType.BOSS_XIANG, EnemyType.BOSS_MUTANT,
                       EnemyType.BOSS_QUEEN, EnemyType.BOSS_TITAN, EnemyType.BOSS_WANG,
                       EnemyType.BOSS_A150, EnemyType.BOSS_FALSEGOD):
                try:
                    self.horde_manager.boss_queue.insert(0, _bt)
                    self.horde_manager.boss_spawned_this_horde = False
                    # v2.17.0：占位也要还回去，否则这场尸潮的 Boss 名额被白白吃掉
                    try:
                        self.horde_manager.boss_spawned_count = max(
                            0, int(getattr(self.horde_manager, "boss_spawned_count", 1)) - 1)
                    except Exception:
                        pass
                except Exception:
                    pass
            spawn_type = None
        if spawn_type and len(self.enemies) < max_enemies:
            # 处理元组返回：(boss_type, drops_vaccine)
            drops_vaccine = False
            if isinstance(spawn_type, tuple):
                spawn_type, drops_vaccine = spawn_type
            # v2.9.14 全模式统一丧尸池：
            # 旧版故事/争分夺秒在这里用 map_config["enemy_weights"] 二次覆盖
            # world.should_spawn() 的结果，而无尽模式直接用 world 的解锁池。
            # 于是"无尽里能遇到冰冻僵尸等新类别、故事里刷不出来"——两套池
            # 长期分叉。现在一律以 world 的统一池为准（内含 32 种全部类型），
            # 地图权重只作为**额外加权候选**，不再替换类型。
            boss_types = (EnemyType.BOSS_LONG, EnemyType.BOSS_XIANG, EnemyType.BOSS_MUTANT,
                         EnemyType.BOSS_QUEEN, EnemyType.BOSS_TITAN, EnemyType.BOSS_WANG,
                         EnemyType.BOSS_A150, EnemyType.BOSS_FALSEGOD)
            if spawn_type not in boss_types:
                _weights = self.map_config.get("enemy_weights", {})
                if _weights and random.random() < 0.35:
                    try:
                        _tot = sum(_weights.values())
                        _r = random.uniform(0, _tot)
                        _cum = 0
                        for _et, _w in _weights.items():
                            _cum += _w
                            if _r <= _cum:
                                # 只在候选本身属于统一池时才加权（不引入池外类型）
                                spawn_type = _et
                                break
                    except Exception:
                        pass
            # v2.16.0：有一定概率把这一只普通感染者"换成"铁砧公约正规军
            if spawn_type not in boss_types:
                try:
                    _st = self._maybe_soldier_type()
                    if _st is not None:
                        spawn_type = _st
                except Exception:
                    pass
            angle = random.uniform(0, math.pi * 2)
            dist = random.randint(400, 700)
            # v2.5.3 多人刷怪：随机一个活跃玩家为中心（每个玩家周围都会刷新，不再只围最近者）
            _sc = self._random_spawn_center()
            # v2.19.3：环上取点后过地形/毒圈校验（旧版只 clamp 到地图边界，
            # 会刷进墙里、刷到房间内死角，甚至刷到毒圈外）
            try:
                spawn_x, spawn_y = self.spawn_ring_point(
                    _sc.x, _sc.y, dist, dist + 60, size=26.0, min_gap=300.0)
            except Exception:
                spawn_x = _sc.x + math.cos(angle) * dist
                spawn_y = _sc.y + math.sin(angle) * dist
                spawn_x, spawn_y = self.world.clamp_position(spawn_x, spawn_y, 20)
            enemy = Enemy(spawn_x, spawn_y, spawn_type, 1, self.config.difficulty)
            # v2.16.0：血月/其它战场事件期间生成的新敌人同样吃增益
            try:
                if getattr(self, "_ev_buffed", False) or float(getattr(self, "ev_enemy_speed_mult", 1.0)) != 1.0:
                    self._world_event_apply_enemy(enemy)
            except Exception:
                pass
            # v2.2.4：决策树 AI（无训练硬编程）挂载；未挂载/异常 → 回退原规则 AI
            if getattr(self, "ai_controller", None) is not None:
                enemy.ai_rl = self.ai_controller
            if drops_vaccine:
                enemy.drops_vaccine = True  # 标记此Boss必爆疫苗
            self.enemies.append(enemy)
            # 见到怪物即解锁图鉴（在 mod 钩子之前，确保不被吞掉）
            try:
                _cu = codex_unlock_manager.unlock_monster(spawn_type.name)
                if _cu:
                    self._codex_unlock_toast(_cu, spawn_type.name)
            except Exception:
                pass
            # mod 钩子：敌人生成
            try:
                trigger_hook(HOOK_ENEMY_SPAWN, enemy)
            except:
                pass
            # v2.9.33：伪神登场 → 同步生成 4 位使徒（王车易位/处决体系）
            if spawn_type == EnemyType.BOSS_FALSEGOD:
                try:
                    from zombie_pkg.mix_falsegod import spawn_falsegod_encounter
                    spawn_falsegod_encounter(self, enemy)
                except Exception as _e:
                    logger.log_exception(_e)
            if getattr(enemy, "is_boss", False):
                # v2.4.0 boss 软性限制圈：中心=生成点，半径随波次增大（出圈减速拉回，不硬阻挡）
                try:
                    _bzr = 420.0 + min(260.0, getattr(self.horde_manager, 'wave_count', 0) * 12.0)
                    enemy.boss_zone = (float(enemy.x), float(enemy.y), _bzr)
                except Exception:
                    pass
                try:
                    self._boss_dialogue(spawn_type)
                except Exception:
                    # v2.2.7 防御：BOSS对话触发异常不得中断本帧/卡死游戏
                    try:
                        self.state = GameState.PLAYING
                    except Exception:
                        pass
                # 尸潮规模提示
                scale_name = self.horde_manager.get_current_scale_name()
                scale_color = self.horde_manager.get_scale_color()
                self.floating_texts.append(FloatingText(
                    self.player.x, self.player.y - 80,
                    f"【{scale_name}】", color=scale_color, lifetime=3.0
                ))

        # 同屏多人：额外刷新频率（难度随玩家数调整）
        if self.is_multiplayer_active() and not _spawn_disabled:
            self._mp_spawn_timer = getattr(self, '_mp_spawn_timer', 0) + dt
            if self._mp_spawn_timer >= 0.35 and len(self.enemies) < max_enemies:
                self._mp_spawn_timer -= 0.35
                _extra = self.horde_manager.should_spawn()
                if _extra:
                    if isinstance(_extra, tuple):
                        _extra, _dv = _extra
                    _ang2 = random.uniform(0, math.pi * 2)
                    _dist2 = random.randint(400, 700)
                    _sc2 = self._next_spawn_center()
                    _sx, _sy = self.world.clamp_position(
                        _sc2.x + math.cos(_ang2) * _dist2,
                        _sc2.y + math.sin(_ang2) * _dist2, 20)
                    self.enemies.append(Enemy(_sx, _sy, _extra, 1, self.config.difficulty))

        # 更新敌人
        # v2.22.10 性能：光照更新与粒子画质同步是「帧级」系统，旧代码写在下面的
        # 敌人循环内，N 只僵尸每帧就 lighting.update(dt) N 次——尸潮时既掉帧，
        # 又让光照衰减/计时器按 N 倍速度推进。移到循环外，每帧只跑一次。
        try:
            if getattr(self, 'lighting', None) is not None:
                if self.lighting.quality != self.config.graphics_quality:
                    self.lighting.set_quality(self.config.graphics_quality)
                self.lighting.update(dt)
            # v2.22.12：画质档变化（含设置页之外的修改路径）时同步内部分辨率目标
            try:
                _want_rs = self._quality_internal_scale()
                if abs(float(getattr(self, '_render_scale', 1.0) or 1.0) - float(_want_rs)) > 0.001:
                    self._render_scale = _want_rs
                    self._rebuild_render_target()
            except Exception:
                pass
            if getattr(self, 'particles', None) is not None:
                self.particles.quality = self.config.graphics_quality
                # v2.22.11 性能：同屏 3/4 人时多份战斗特效叠加，收紧粒子硬上限保帧率
                # （只在大规模 AOE/尸潮时减少多余粒子，不影响伤害与玩法）。
                try:
                    _lhc = self.local_human_count() if getattr(self, 'multiplayer_mode', None) == 'same_screen' else 1
                    self.particles.MAX_PARTICLES = 1200 if _lhc <= 2 else (850 if _lhc == 3 else 600)
                    # v2.22.12 手机性能优化：在“按同屏人数”基线之上，再按画质档/设备
                    # 收紧粒子硬上限（只减少大规模特效的多余粒子，不影响伤害与玩法）。
                    # 性能档统一 ×0.55；安卓均衡档再 ×0.85；质量档与 PC 保持基线。
                    try:
                        _pcap = int(self.particles.MAX_PARTICLES)
                        _pq = getattr(self.config, "graphics_quality", "balanced")
                        if _pq == "performance":
                            _pcap = int(_pcap * 0.55)
                        elif _pq == "balanced" and getattr(self, "is_android", False):
                            _pcap = int(_pcap * 0.85)
                        self.particles.MAX_PARTICLES = max(240, _pcap)
                    except Exception:
                        pass
                except Exception:
                    pass
        except Exception:
            pass
        for enemy in self.enemies[:]:
            # v2.2.11 多人目标选择：所有存活玩家（P1~P4）取最近，倒地/升级暂停中不成为目标
            target_x = target_y = None
            target_obj = None
            _best_d = 1e18
            _heard_pt = None      # v2.19.2：只听见、看不见的玩家的声音落点
            for _pp in self._all_players():
                # v2.5.6：升级选卡保护改为限时（见 _player_is_protected），
                # 超时后玩家会重新被怪物锁定，不再"停在升级界面永久无敌"
                _pf = self._player_is_protected(_pp)
                if _pf:
                    continue
                # v2.17.0 / v2.19.2：烟雾、草丛、折光迷彩 = 感知层「看不见」。
                # 声音不再夺回视野，只留下一个声音落点，让附近的感染者循声过来张望。
                try:
                    if self._player_hidden(_pp, enemy):
                        if self._player_heard(_pp, enemy):
                            _heard_pt = (float(_pp.x), float(_pp.y))
                        continue
                except Exception:
                    pass
                _d = (enemy.x - _pp.x) ** 2 + (enemy.y - _pp.y) ** 2
                # v2.5.4 低血玩家优先（狩猎残血）：血量越低权重越小 → 越优先成为目标
                _hp_r = max(0.0, min(1.0, getattr(_pp, 'hp', 100) / max(1, getattr(_pp, 'max_hp', 100))))
                _score = _d * (0.6 + 0.8 * _hp_r)
                if _score < _best_d:
                    _best_d = _score
                    target_x, target_y, target_obj = _pp.x, _pp.y, _pp
            # v2.15.2：僵尸 AI 也会把机动支援的步兵/坦克当成目标
            for _su in list(getattr(self, "support_units", []) or []):
                try:
                    if not _su.get("combat", True) or not _su.get("alive", True):
                        continue
                    _sd = (enemy.x - _su["x"]) ** 2 + (enemy.y - _su["y"]) ** 2
                    _shr = max(0.0, min(1.0, float(_su.get("hp", 1)) / max(1.0, float(_su.get("max_hp", 1)))))
                    _sscore = _sd * (0.55 + 0.75 * _shr) * 0.92
                    if _sscore < _best_d:
                        _best_d = _sscore
                        target_x, target_y, target_obj = _su["x"], _su["y"], _SupportTarget(_su)
                except Exception:
                    continue
            # v2.19.2：目标全隐身时，清理上一帧残留的战术目标，避免"看得见"的假象
            try:
                _tt = getattr(enemy, "_tactical_target", None)
                if _tt is not None and self._player_hidden(_tt, enemy):
                    enemy._tactical_target = None
            except Exception:
                pass
            if target_obj is None:
                # 全员隐身：本次不再锁定任何人。若刚才听见了声音，就循声摸过去张望
                # （听得见 ≠ 看得见：走近了也不攻击，直到对方自己暴露）。
                if _heard_pt is not None:
                    try:
                        if self._enemy_investigate(enemy, _heard_pt, dt):
                            continue
                    except Exception:
                        pass
                continue
            try:
                enemy._invest_pt = None
                enemy._invest_t = 0.0
            except Exception:
                pass
            # v2.17.0：先推进这只敌人的连发队列（远程僵尸的名额）
            try:
                self._tick_enemy_shot_queue(enemy, dt)
            except Exception:
                pass
            try:
                trigger_hook(HOOK_ENEMY_UPDATE, enemy, dt)
            except Exception:
                pass
            # v2.16.0 铁砧公约正规军：走位/点射由士兵 AI 接管，不走僵尸贴脸逻辑
            if getattr(enemy, "is_soldier", False):
                _buff_ok = True
                try:
                    if getattr(enemy, "buff_manager", None) is not None:
                        enemy.buff_manager.update(dt, enemy)
                except Exception:
                    pass
                try:
                    if getattr(enemy, "status", None) is not None:
                        enemy.status.update(dt)
                except Exception:
                    pass
                try:
                    self._update_soldier(enemy, dt, target_obj, target_x, target_y)
                except Exception as _se:
                    logger.log_exception(_se)
                self._bulwark_block_enemy(enemy, dt)
                for dmg, dtype in getattr(enemy, 'buff_damage_events', []):
                    if dmg > 0:
                        self.damage_numbers.append(DamageNumber(
                            enemy.x + random.uniform(-15, 15), enemy.y - 20,
                            dmg, damage_type=dtype))
                enemy.buff_damage_events = []
                if not getattr(enemy, "alive", True):
                    try:
                        self._on_enemy_death(enemy)
                    except Exception:
                        pass
                continue
            result = enemy.update(dt, target_x, target_y, target_obj, self.world)
            # v2.14.0 磐石壁垒：敌人/僵尸撞上弧面会被挡住并持续磨损壁垒
            self._bulwark_block_enemy(enemy, dt)
            # 显示敌人受到的buff伤害数字（Enemy.update内部已处理buff_manager.update）
            for dmg, dtype in getattr(enemy, 'buff_damage_events', []):
                if dmg > 0:
                    self.damage_numbers.append(DamageNumber(
                        enemy.x + random.uniform(-15, 15), 
                        enemy.y - 20, 
                        dmg, damage_type=dtype
                    ))
            enemy.buff_damage_events = []

            # v2.22.10：光照更新 / 粒子画质同步已移到敌人循环外，每帧一次。

            # 爆炸僵尸自爆
            if isinstance(result, str) and result.startswith("a150_"):
                try:
                    if self._handle_a150_action(result, enemy):
                        continue
                except Exception:
                    pass
            if result == "explode":
                self.particles.spawn_explosion(enemy.x, enemy.y, RUST, 40)
                self.camera.shake(10, 0.5)
                # 爆炸光源（性能模式下跳过）
                if getattr(self, 'lighting', None) is not None and getattr(self.lighting, 'quality', 'balanced') != 'performance':
                    self.lighting.add_light(enemy.x, enemy.y, 200, (255, 150, 50), intensity=1.0, lifetime=0.4, flicker=True)
                for other in self.enemies[:]:
                    if other is not enemy and other.alive:
                        dist = math.hypot(other.x - enemy.x, other.y - enemy.y)
                        if dist < getattr(enemy, "explode_radius", 100):
                            other.take_damage(getattr(enemy, "explode_damage", 80) * (1 - dist / getattr(enemy, "explode_radius", 100)))
                # 对玩家造成伤害（P1/P2 双判定）
                self._damage_players_near(enemy.x, enemy.y, getattr(enemy, "explode_radius", 100),
                                          getattr(enemy, "explode_damage", 80) * 0.5, dtype="aoe")
                self._on_enemy_death(enemy)
                continue

            # ========== Boss行为返回处理 ==========
            # v2.16.0：Boss 新技能（环形冲击/地刺阵/追踪弹幕）统一入口
            if isinstance(result, str) and result in (
                    "boss_ring_shock", "boss_spike_field", "boss_seeker_barrage"):
                if self.boss_skill_combo(enemy, result):
                    result = None

            if result == "boss_aoe":
                # 龙某 AOE地面震荡攻击
                aoe_radius = 190
                aoe_damage = int(enemy.damage * 1.4)
                self._damage_players_near(enemy.x, enemy.y, aoe_radius, aoe_damage, dtype="aoe")
                self.camera.shake(int(6), 0.3)
                if self.camera2:
                    self.camera2.shake(int(6), 0.3)

            elif result == "boss_execution_slash":
                # --------龙某【处决重劈】--------
                exec_radius = 230
                exec_dmg = int(enemy.damage * 3.2)
                self._damage_players_near(enemy.x, enemy.y, exec_radius, exec_dmg, dtype="aoe")
                self.camera.shake(int(18), 0.9)
                if self.camera2:
                    self.camera2.shake(int(18), 0.9)
                self.particles.spawn_explosion(enemy.x, enemy.y, CRIMSON, 60)

            elif result == "boss_execution_salvo":
                # --------向某【处决霰弹爆发】近距离多段伤害--------
                pellet_count = 12
                pellet_dmg = int(enemy.damage * 0.6)
                for _ in range(pellet_count):
                    self._damage_players_near(enemy.x, enemy.y, 230, pellet_dmg, dtype="melee")
                self.camera.shake(int(16),0.8)
                self.particles.spawn_explosion(enemy.x, enemy.y, ORANGE,55)

            elif result == "boss_execution_mutant":
                # --------变异体【毁灭连招终结】超高伤害AOE--------
                exec_radius = 240
                exec_dmg = int(enemy.damage * 3.6)
                self._damage_players_near(enemy.x, enemy.y, exec_radius, exec_dmg, dtype="aoe")
                self.camera.shake(22, 0.9)
                if self.camera2:
                    self.camera2.shake(22, 0.9)
                self.particles.spawn_explosion(enemy.x, enemy.y, BLOOD_RED, 70)
                self.particles.spawn_explosion(enemy.x, enemy.y, CRIMSON, 40)

            elif result == "boss_execution_queen":
                # --------尸潮女王【虫群吞噬】召唤大量小怪+持续伤害--------
                for _ in range(10):
                    angle = random.uniform(0, math.pi * 2)
                    spawn_x = enemy.x + math.cos(angle) * 100
                    spawn_y = enemy.y + math.sin(angle) * 100
                    minion = Enemy(spawn_x, spawn_y, random.choice([EnemyType.ZOMBIE_FAST, EnemyType.ZOMBIE_CRAWLER, EnemyType.ZOMBIE_SPITTER]), 1, self.config.difficulty)
                    self.enemies.append(minion)
                    try:
                        _cu = codex_unlock_manager.unlock_monster(minion.enemy_type.name if hasattr(minion, "enemy_type") else minion.type.name)
                        if _cu:
                            self._codex_unlock_toast(_cu, minion.enemy_type.name if hasattr(minion, "enemy_type") else minion.type.name)
                    except Exception:
                        pass
                for p in self._alive_players():
                    p.buff_manager.add_buff(BuffType.POISON, 10.0)
                self.camera.shake(12, 0.6)
                if self.camera2:
                    self.camera2.shake(12, 0.6)
                self.particles.spawn_explosion(enemy.x, enemy.y, PURPLE, 60)

            elif result == "boss_execution_titan":
                # --------泰坦【泰坦之怒】超大范围地震--------
                exec_radius = 320
                exec_dmg = int(enemy.damage * 3.0)
                self._damage_players_near(enemy.x, enemy.y, exec_radius, exec_dmg, dtype="aoe")
                self.camera.shake(30, 1.2)
                if self.camera2:
                    self.camera2.shake(30, 1.2)
                self.particles.spawn_explosion(enemy.x, enemy.y, GRAY, 80)
                self.particles.spawn_explosion(enemy.x, enemy.y, CHARCOAL, 50)

            # === 新增Boss技能处理 ===
            elif result == "boss_ground_slam":
                # 龙某地震波：大范围环形AOE
                slam_radius = 280
                slam_dmg = int(enemy.damage * 1.8)
                self._damage_players_near(enemy.x, enemy.y, slam_radius, slam_dmg, dtype="aoe")
                self.camera.shake(10, 0.5)
                if self.camera2:
                    self.camera2.shake(10, 0.5)
                self.particles.spawn_explosion(enemy.x, enemy.y, ORANGE, 50)
                # 环形冲击波粒子
                for i in range(24):
                    angle = i * math.pi * 2 / 24
                    self.particles.spawn_particle(
                        enemy.x + math.cos(angle) * 30,
                        enemy.y + math.sin(angle) * 30,
                        math.cos(angle) * 5, math.sin(angle) * 5,
                        ORANGE, 0.6, 8
                    )

            elif result == "boss_charge_trail":
                # 龙某狂暴冲锋拖尾+碰撞伤害（P1/P2 双判定）
                self.particles.spawn_particle(enemy.x, enemy.y, 0, 0, CRIMSON, 0.3, 12)
                for p in self._alive_players():
                    dist_pl = math.hypot(self.player.x - enemy.x, self.player.y - enemy.y) if p is self.player \
                        else math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if dist_pl < enemy.size + p.size + 5:
                        p.take_damage(int(enemy.damage * 0.8), damage_type="melee", attack_x=enemy.x, attack_y=enemy.y)

            elif isinstance(result, dict) and result.get("type") in ("rock", "fire", "acid", "bomb", "curse", "grenade"):
                # v2.0.14.1：RL 投掷物技能 → 复用怪物投掷物生成链路
                # v2.16.0：Boss 享有 +2 名额，但仍受并发上限约束
                if self._throw_budget_left(2 if getattr(enemy, "is_boss", False) else 0) > 0:
                    self._spawn_enemy_throwable(
                        result, 2 if getattr(enemy, "is_boss", False) else 0)

            elif result == "boss_summon":
                # v2.0.14：RL 召唤技能
                for _ in range(2):
                    angle = random.uniform(0, math.pi * 2)
                    sx = enemy.x + math.cos(angle) * 80
                    sy = enemy.y + math.sin(angle) * 80
                    try:
                        sx, sy = self.safe_spawn_point(sx, sy, size=24.0, tries=3)
                    except Exception:
                        pass
                    _e = Enemy(sx, sy, EnemyType.ZOMBIE_NORMAL, 1, self.config.difficulty)
                    if getattr(self, "ai_controller", None) is not None:
                        _e.ai_rl = self.ai_controller
                    self.enemies.append(_e)
                self.particles.spawn_explosion(enemy.x, enemy.y, DARK_GREEN, 24)
                if hasattr(self, "assets"):
                    self.assets.play_sound("boss_queen_summon")

            elif result == "boss_summon_melee":
                # 龙某召唤普通僵尸
                for _ in range(3):
                    angle = random.uniform(0, math.pi * 2)
                    sx = enemy.x + math.cos(angle) * 80
                    sy = enemy.y + math.sin(angle) * 80
                    try:
                        sx, sy = self.safe_spawn_point(sx, sy, size=24.0, tries=3)
                    except Exception:
                        pass
                    self.enemies.append(Enemy(sx, sy, EnemyType.ZOMBIE_NORMAL, 1, self.config.difficulty))
                self.particles.spawn_explosion(enemy.x, enemy.y, DARK_GREEN, 30)

            elif result == "boss_summon_ranged":
                # 向某召唤远程僵尸
                for _ in range(2):
                    angle = random.uniform(0, math.pi * 2)
                    sx = enemy.x + math.cos(angle) * 80
                    sy = enemy.y + math.sin(angle) * 80
                    try:
                        sx, sy = self.safe_spawn_point(sx, sy, size=24.0, tries=3)
                    except Exception:
                        pass
                    self.enemies.append(Enemy(sx, sy, EnemyType.ZOMBIE_RANGED, 1, self.config.difficulty))
                self.assets.play_sound("boss_queen_summon")
                self.particles.spawn_explosion(enemy.x, enemy.y, PURPLE, 30)

            elif result == "boss_regen":
                # 龙某护盾再生/回血
                self.particles.spawn_heal_particles(enemy.x, enemy.y, 15)
                self.floating_texts.append(FloatingText(enemy.x, enemy.y - 30, "护盾再生!", color=GREEN, lifetime=1.5))

            elif result == "boss_lockon":
                # v2.0.19 锁定必中：标记目标玩家，蓄力 0.9s 后必中高伤（不可闪避）
                if not hasattr(self, "boss_lock_marks"):
                    self.boss_lock_marks = []
                _tgt = None
                for _pl in self._alive_players():
                    if math.hypot(enemy.x - _pl.x, enemy.y - _pl.y) < 520:
                        _tgt = _pl
                        break
                if _tgt is not None:
                    self.boss_lock_marks.append([enemy, _tgt, 0.9])
                    self.floating_texts.append(FloatingText(_tgt.x, _tgt.y - 50, "已被锁定!", color=(255, 50, 50), lifetime=0.9))
                    if hasattr(self, "assets"):
                        self.assets.play_sound("curse_cast")

            elif result == "boss_debuff":
                # v2.0.19 恶心人：减速+虚弱+诅咒（缴械等效=虚弱降伤害）
                for _pl in self._alive_players():
                    if math.hypot(enemy.x - _pl.x, enemy.y - _pl.y) < 380:
                        _pl.buff_manager.add_buff(BuffType.SLOW, duration=4.0)
                        _pl.buff_manager.add_buff(BuffType.WEAKEN, duration=4.0)
                        _pl.buff_manager.add_buff(BuffType.CURSE, duration=4.0)
                        self.floating_texts.append(FloatingText(_pl.x, _pl.y - 40, "被诅咒! 减速+虚弱", color=(160, 60, 220), lifetime=1.4))
                self.particles.spawn_explosion(enemy.x, enemy.y, PURPLE, 30)
                if hasattr(self, "assets"):
                    self.assets.play_sound("curse_cast")

            elif result == "boss_elite_summon":
                # v2.0.19 特种召唤：1~2 只精英怪（brute/assassin/sorcerer/guardian 随机）
                _elites = [EnemyType.ELITE_BRUTE, EnemyType.ELITE_ASSASSIN,
                           EnemyType.ELITE_SORCERER, EnemyType.ELITE_GUARDIAN]
                _n = random.choice([1, 2])
                for _ in range(_n):
                    angle = random.uniform(0, math.pi * 2)
                    sx = enemy.x + math.cos(angle) * 90
                    sy = enemy.y + math.sin(angle) * 90
                    _e = Enemy(sx, sy, random.choice(_elites), 1, self.config.difficulty)
                    if getattr(self, "ai_controller", None) is not None:
                        _e.ai_rl = self.ai_controller
                    self.enemies.append(_e)
                self.particles.spawn_explosion(enemy.x, enemy.y, DARK_GREEN, 34)
                self.floating_texts.append(FloatingText(enemy.x, enemy.y - 40, "召唤精英护卫!", color=(120, 255, 120), lifetime=1.5))
                if hasattr(self, "assets"):
                    self.assets.play_sound("boss_queen_summon")

            elif result == "boss_heal":
                # v2.0.19 回血：恢复 25% 最大生命
                _heal = int(enemy.max_hp * 0.25)
                enemy.hp = min(enemy.max_hp, enemy.hp + _heal)
                self.particles.spawn_heal_particles(enemy.x, enemy.y, 20)
                self.floating_texts.append(FloatingText(enemy.x, enemy.y - 30, f"+{_heal} 回血!", color=GREEN, lifetime=1.5))

            elif result == "boss_barrage":
                # 向某弹幕扫射：环形16发子弹
                for i in range(16):
                    angle = i * math.pi * 2 / 16
                    proj = Projectile(
                        enemy.x, enemy.y,
                        math.cos(angle) * 6, math.sin(angle) * 6,
                        int(enemy.damage * 0.7), 420, PURPLE, 4
                    )
                    self.enemy_projectiles.append(proj)
                self.camera.shake(4, 0.2)

            # ===== 王某技能（枪械+死神镰刀双形态）=====
            elif result == "wang_gunfire":
                # 枪械形态：6连发实体子弹朝玩家 + 曳光弹道
                # v2.17.0：真正打成「连发」——一发一发出膛，而不是六发同帧喷出
                base_ang = math.atan2(self.player.y - enemy.y, self.player.x - enemy.x)
                _volley = []
                for _ in range(6):
                    ang = base_ang + random.uniform(-0.11, 0.11)
                    _volley.append({
                        "x": enemy.x, "y": enemy.y,
                        "target_x": enemy.x + math.cos(ang) * 400.0,
                        "target_y": enemy.y + math.sin(ang) * 400.0,
                        "damage": int(enemy.damage * 0.72), "speed": 8.6,
                        "max_range": 520, "color": FIRE_ORANGE, "size": 5,
                    })
                self._queue_enemy_shot_volley(enemy, _volley, gap=0.055)
                self.assets.play_sound("shoot_pistol")
                self.particles.spawn(enemy.x, enemy.y, FIRE_ORANGE, 6, (3, 6), (-2, 2), (0.2, 0.5))

            elif result == "wang_grenade":
                # 枪榴弹：范围爆炸对玩家造成伤害+击退
                self.camera.shake(12, 0.6)
                if self.camera2:
                    self.camera2.shake(12, 0.6)
                self.assets.play_sound("explosion")
                self.particles.spawn_explosion(enemy.x, enemy.y, FIRE_ORANGE, 60)
                for p in self._alive_players():
                    gdist = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if gdist < 230:
                        p.take_damage(int(enemy.damage * 2.2), damage_type="explosion", attack_x=enemy.x, attack_y=enemy.y)
                        if gdist > 0:
                            p.x += (p.x - enemy.x) / gdist * 40
                            p.y += (p.y - enemy.y) / gdist * 40

            elif result == "wang_scythe_sweep":
                # 死神镰刀：大范围横扫，玩家受伤+强击退（紫色刀光弧斩可见）
                self.camera.shake(15, 0.7)
                if self.camera2:
                    self.camera2.shake(15, 0.7)
                self.assets.play_sound("melee_swing")
                self.particles.spawn_explosion(enemy.x, enemy.y, CRIMSON, 70)
                _tgt = min(self._alive_players(), key=lambda p: math.hypot(p.x - enemy.x, p.y - enemy.y), default=self.player)
                s_ang = math.atan2(_tgt.y - enemy.y, _tgt.x - enemy.x)
                for _off in (-0.5, 0.0, 0.5):
                    self.slash_arcs.append(SlashArc(
                        enemy.x, enemy.y, s_ang + _off, 240 + abs(_off) * 90,
                        (196, 100, 240), lifetime=0.45, kind="scythe",
                        start_radius=40, end_angle_offset=1.1))
                for p in self._alive_players():
                    sdist = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if sdist < 290:
                        p.take_damage(int(enemy.damage * 2.4), damage_type="melee", attack_x=enemy.x, attack_y=enemy.y)
                        if sdist > 0:
                            p.x += (p.x - enemy.x) / sdist * 55
                            p.y += (p.y - enemy.y) / sdist * 55

            elif result == "wang_execution_scythe":
                # 王某处决斩击：超高伤害AOE（血红满月斩 + 双镰刀弧）
                self.camera.shake(20, 1.0)
                if self.camera2:
                    self.camera2.shake(20, 1.0)
                self.assets.play_sound("melee_swing")
                self.particles.spawn_explosion(enemy.x, enemy.y, CRIMSON, 90)
                self.particles.spawn_explosion(enemy.x, enemy.y, BLOOD_RED, 60)
                _tgt = min(self._alive_players(), key=lambda p: math.hypot(p.x - enemy.x, p.y - enemy.y), default=self.player)
                e_ang = math.atan2(_tgt.y - enemy.y, _tgt.x - enemy.x)
                self.slash_arcs.append(SlashArc(
                    enemy.x, enemy.y, e_ang, 330, CRIMSON,
                    lifetime=0.6, kind="scythe", start_radius=60, end_angle_offset=6.2))
                self.slash_arcs.append(SlashArc(
                    enemy.x, enemy.y, e_ang + math.pi, 260, (210, 90, 240),
                    lifetime=0.5, kind="scythe", start_radius=30, end_angle_offset=6.2))
                for p in self._alive_players():
                    edist = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if edist < 280:
                        p.take_damage(int(enemy.damage * 4.0), damage_type="aoe", attack_x=enemy.x, attack_y=enemy.y)
                        if edist > 0:
                            p.x += (p.x - enemy.x) / edist * 80
                            p.y += (p.y - enemy.y) / edist * 80

            elif result == "boss_smoke":
                # 向某烟雾弹：在玩家位置生成减速烟雾区域
                if not hasattr(self, 'smoke_zones'):
                    self.smoke_zones = []
                # v2.8.1 修复：此区域此前缺 damage_timer 字段，
                # _update_smoke_zones 里 zone["damage_timer"] -= dt 直接抛
                # KeyError: 'damage_timer'（向某烟雾弹一命中就崩）。
                self.smoke_zones.append({
                    "x": self.player.x, "y": self.player.y,
                    "radius": 120, "timer": 5.0, "damage_timer": 0.0
                })
                self.particles.spawn_explosion(self.player.x, self.player.y, GRAY, 40)

            elif result == "boss_grenade":
                # 向某手雷：延迟爆炸
                if not hasattr(self, 'grenades'):
                    self.grenades = []
                self.grenades.append({
                    "x": enemy.x, "y": enemy.y,
                    "target_x": self.player.x, "target_y": self.player.y,
                    "timer": 1.5, "damage": int(enemy.damage * 1.5), "radius": 100
                })

            elif result == "boss_teleport":
                # 向某闪现特效
                self.particles.spawn_explosion(enemy.x, enemy.y, PURPLE, 25)
                self.particles.spawn_explosion(enemy.x, enemy.y, CYAN, 15)

            # === 特种僵尸能力处理 ===
            elif result == "fast_dash":
                # 快速僵尸冲刺（前摇结束后高速冲刺+路径碰撞伤害）
                fd = getattr(enemy, "fast_dash_dir", (1, 0))
                dash_steps = 10
                hit = False
                for _ in range(dash_steps):
                    enemy.x += fd[0] * 8
                    enemy.y += fd[1] * 8
                    for p in self._alive_players():
                        pd = math.hypot(p.x - enemy.x, p.y - enemy.y)
                        if pd < enemy.size + p.size + 4:
                            p.take_damage(int(enemy.damage * 1.5), damage_type="melee", attack_x=enemy.x, attack_y=enemy.y)
                            hit = True
                    if hit:
                        break
                if hit:
                    self.camera.shake(4, 0.2)
                self.particles.spawn_particle(enemy.x, enemy.y, 0, 0, POISON_GREEN, 0.2, 8)

            elif result == "tank_slam":
                # 坦克重击AOE
                slam_r = 70
                self._damage_players_near(enemy.x, enemy.y, slam_r, int(enemy.damage * 1.3), dtype="aoe")
                self.camera.shake(5, 0.25)
                self.particles.spawn_explosion(enemy.x, enemy.y, GRAY, 25)

            elif result == "healer_wave":
                # 治疗僵尸治疗波：治疗周围所有敌人
                heal_r = 150
                heal_amt = 30
                for other in self.enemies:
                    if other is not enemy and other.alive:
                        d = math.hypot(other.x - enemy.x, other.y - enemy.y)
                        if d < heal_r:
                            other.hp = min(other.max_hp, other.hp + heal_amt)
                self.particles.spawn_heal_particles(enemy.x, enemy.y, 20)

            # 统一死亡清理：DOT/buff/钩爪等路径致死后在此触发掉落与移除
            if not enemy.alive:
                self._on_enemy_death(enemy)

            elif result == "phantom_teleport":
                # 幻影瞬移特效
                self.particles.spawn_explosion(enemy.x, enemy.y, PURPLE, 20)

            elif result == "shield_charge":
                # 盾兵冲锋碰撞伤害（P1/P2 双判定）
                for p in self._alive_players():
                    dist_pl = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if dist_pl < enemy.size + p.size + 10:
                        p.take_damage(int(enemy.damage * 1.5), damage_type="melee", attack_x=enemy.x, attack_y=enemy.y)
                self.particles.spawn_particle(enemy.x, enemy.y, 0, 0, CHARCOAL, 0.3, 10)

            # === 新普通僵尸技能 ===
            elif result == "leaper_strike":
                # 跳跃僵尸扑击（前摇结束后扑向玩家+落地伤害）
                ld = getattr(enemy, "leap_dir", (1, 0))
                # 扑向最近的存活玩家
                _tgt = min(self._alive_players(), key=lambda p: math.hypot(p.x - enemy.x, p.y - enemy.y), default=self.player)
                leap_dist = min(math.hypot(_tgt.x - enemy.x, _tgt.y - enemy.y), getattr(enemy, "leap_range", 200))
                enemy.x += ld[0] * leap_dist
                enemy.y += ld[1] * leap_dist
                for p in self._alive_players():
                    dist_pl = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if dist_pl < enemy.size + p.size + 15:
                        p.take_damage(int(enemy.damage * getattr(enemy, "leap_damage_mult", 2.0)), damage_type="melee", attack_x=enemy.x, attack_y=enemy.y)
                self.assets.play_sound("zombie_leap")
                self.particles.spawn_explosion(enemy.x, enemy.y, ORANGE, 12)

            elif result == "wraith_fear":
                # 怨灵恐惧
                for p in self._alive_players():
                    dist_pl = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if dist_pl < 120:
                        p.buff_manager.add_buff(BuffType.FEAR, 2.0)
                self.assets.play_sound("fear_scream")
                self.particles.spawn_explosion(enemy.x, enemy.y, PURPLE, 15)

            # === 精英怪技能 ===
            elif result == "elite_heavy_slam":
                # 精英蛮兵重击
                slam_r = 80
                self._damage_players_near(enemy.x, enemy.y, slam_r,
                                          int(enemy.damage * getattr(enemy, "heavy_damage_mult", 2.5)), dtype="aoe")
                self.camera.shake(6, 0.3)
                self.assets.play_sound("elite_heavy_attack")
                self.particles.spawn_explosion(enemy.x, enemy.y, DARK_RED, 20)

            elif result == "elite_assassin_dash":
                # 精英刺客冲刺
                for p in self._alive_players():
                    dist_pl = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if dist_pl < enemy.size + p.size + 10:
                        p.take_damage(int(enemy.damage * getattr(enemy, "dash_damage_mult", 3.0)), damage_type="melee", attack_x=enemy.x, attack_y=enemy.y)
                self.assets.play_sound("elite_dash")
                self.particles.spawn_particle(enemy.x, enemy.y, 0, 0, CYAN, 0.3, 12)

            # === 新Boss技能 ===
            elif result == "mutant_combo_hit":
                # 变异体连招攻击
                for p in self._alive_players():
                    dist_pl = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if dist_pl < enemy.size + p.size + 20:
                        p.take_damage(int(enemy.damage * 1.2), damage_type="melee", attack_x=enemy.x, attack_y=enemy.y)
                self.assets.play_sound("boss_mutant_combo")
                self.particles.spawn_explosion(enemy.x, enemy.y, BLOOD_RED, 15)
                self.camera.shake(4, 0.15)

            elif result == "mutant_combo_finisher":
                # 变异体连招终结AOE
                finisher_r = 120
                self._damage_players_near(enemy.x, enemy.y, finisher_r,
                                          int(enemy.damage * getattr(enemy, "combo_damage_mult", 2.5)), dtype="aoe")
                self.assets.play_sound("boss_mutant_combo", 1.5)
                self.camera.shake(10, 0.4)
                self.particles.spawn_explosion(enemy.x, enemy.y, BLOOD_RED, 40)

            elif result == "queen_summon":
                # v2.9.10：原写 self.difficulty —— Game 上没有这个属性，
                # 只有 Config 有；经 PlayerRegistryMixin.__getattr__ 抛
                # AttributeError: difficulty，导致 Boss 召唤直接崩帧。
                # 尸潮女王召唤小怪
                for _ in range(3):
                    angle = random.uniform(0, math.pi * 2)
                    spawn_x = enemy.x + math.cos(angle) * 80
                    spawn_y = enemy.y + math.sin(angle) * 80
                    minion = Enemy(spawn_x, spawn_y, random.choice([EnemyType.ZOMBIE_NORMAL, EnemyType.ZOMBIE_FAST, EnemyType.ZOMBIE_CRAWLER]), 1, self.config.difficulty)
                    self.enemies.append(minion)
                    try:
                        _cu = codex_unlock_manager.unlock_monster(minion.enemy_type.name if hasattr(minion, "enemy_type") else minion.type.name)
                        if _cu:
                            self._codex_unlock_toast(_cu, minion.enemy_type.name if hasattr(minion, "enemy_type") else minion.type.name)
                    except Exception:
                        pass
                self.assets.play_sound("boss_queen_summon")
                self.particles.spawn_explosion(enemy.x, enemy.y, PURPLE, 30)

            elif result == "queen_mind_control":
                # 女王精神控制（恐惧）
                for p in self._alive_players():
                    dist_pl = math.hypot(p.x - enemy.x, p.y - enemy.y)
                    if dist_pl < 300:
                        p.buff_manager.add_buff(BuffType.FEAR, 3.0)
                self.assets.play_sound("boss_queen_tentacle")
                self.particles.spawn_explosion(self.player.x, self.player.y, PURPLE, 20)

            elif result == "queen_poison_cloud":
                # 女王毒雾
                for p in self._alive_players():
                    p.buff_manager.add_buff(BuffType.POISON, 5.0)
                self.particles.spawn_explosion(self.player.x, self.player.y, POISON_GREEN, 25)

            elif result == "queen_tentacle":
                # 女王触手突袭
                tentacle_r = 60
                self._damage_players_near(enemy.x, enemy.y, tentacle_r, int(enemy.damage * 1.5), dtype="aoe")
                self.assets.play_sound("boss_queen_tentacle")
                self.particles.spawn_explosion(self.player.x, self.player.y, PURPLE, 20)

            elif result == "titan_stomp":
                # 泰坦地震踩踏
                stomp_r = getattr(enemy, "stomp_radius", 150)
                self._damage_players_near(enemy.x, enemy.y, stomp_r, getattr(enemy, "stomp_damage", 120), dtype="aoe")
                self.assets.play_sound("boss_titan_stomp")
                self.camera.shake(15, 0.5)
                if self.camera2:
                    self.camera2.shake(15, 0.5)
                self.particles.spawn_explosion(enemy.x, enemy.y, GRAY, 50)
                self.particles.spawn_explosion(enemy.x, enemy.y, CHARCOAL, 30)

            elif isinstance(result, list):
                # v2.17.0：远程僵尸的「散射」改成连续快射（逐发出膛，不再一帧喷一簇）
                self._queue_enemy_shot_volley(enemy, result, gap=0.08)

            elif isinstance(result, dict):
                # Boss向某远程射击，生成投射物，复用现有远程敌人子弹格式
                dx = result["target_x"] - result["x"]
                dy = result["target_y"] - result["y"]
                dist = math.hypot(dx, dy)
                if dist > 0:
                    proj = Projectile(
                        result["x"], result["y"],
                        dx / dist * 8, dy / dist * 8,
                        result["damage"], 500, RED, 5
                    )
                    self.enemy_projectiles.append(proj)

            # 怪物与障碍物碰撞
            if self.world.check_collision_for_enemy(enemy.get_rect()):
                enemy.x -= enemy.speed * dt * 60 * 0.5
                enemy.y -= enemy.speed * dt * 60 * 0.5

            # 怪物之间碰撞
            enemy._collision_skip += 1
            if enemy._collision_skip >= 3:
                enemy._collision_skip = 0
                for other in self.enemies:
                    if other is not enemy and other.alive:
                        dx = enemy.x - other.x
                        dy = enemy.y - other.y
                        if abs(dx) > enemy.size + other.size + 10 or abs(dy) > enemy.size + other.size + 10:
                            continue
                        if enemy.get_rect().colliderect(other.get_rect()):
                            dist = math.hypot(dx, dy)
                            if dist > 0 and dist < enemy.size + other.size:
                                push_x = (dx / dist) * 2
                                push_y = (dy / dist) * 2
                                enemy.x += push_x
                                enemy.y += push_y

            # 治疗僵尸治疗周围僵尸（v2.2.5：修复重置互踩 bug——enemy.update 不再提前重置，
            # 这里触发后统一重置；并新增持续范围回血光环）
            if getattr(enemy, "is_healer", False):
                # 持续光环：半径内僵尸平滑回血（等效 heal_amount/秒，按帧平滑）
                _per_sec = max(getattr(enemy, "heal_amount", 5), 1) / max(getattr(enemy, "heal_interval", 2.0), 0.5)
                for other in self.enemies:
                    if other is not enemy and other.alive and other.hp < other.max_hp:
                        dist = math.hypot(other.x - enemy.x, other.y - enemy.y)
                        if dist < enemy.heal_radius:
                            other.hp = min(other.max_hp, other.hp + _per_sec * dt)
                # 间隔脉冲治疗
                if enemy.heal_timer <= 0:
                    enemy.heal_timer = enemy.heal_interval
                    for other in self.enemies:
                        if other is not enemy and other.alive and other.hp < other.max_hp:
                            dist = math.hypot(other.x - enemy.x, other.y - enemy.y)
                            if dist < enemy.heal_radius:
                                other.hp = min(other.max_hp, other.hp + enemy.heal_amount * 2.0)

            # v2.4.0 boss 软性限制圈：出圈越远拉回越强（软性，圈内完全自由）
            _z = getattr(enemy, 'boss_zone', None)
            if _z and getattr(enemy, 'is_boss', False) and enemy.alive:
                _zx, _zy, _zr = _z
                _zd = math.hypot(enemy.x - _zx, enemy.y - _zy)
                if _zd > _zr:
                    _pull = min(1.0, (_zd - _zr) / max(50.0, _zr * 0.5))
                    _fx = (_zx - enemy.x) / _zd
                    _fy = (_zy - enemy.y) / _zd
                    enemy.x += _fx * 90.0 * _pull * dt
                    enemy.y += _fy * 90.0 * _pull * dt
            # 限制怪物在地图内
            enemy.x, enemy.y = self.world.clamp_position(enemy.x, enemy.y, enemy.size)

            # 怪物与玩家碰撞（被钩爪拉回中的敌人无法造成任何伤害）
            self._enemy_hit_all_players(enemy)

            # 确保玩家被推动后不在障碍物内
            self.player.ensure_safe_position(self.world)

            # 普通远程敌人攻击（选择最近玩家作为目标）
            if (not enemy.grappled) and getattr(enemy, "attack_range", 0) > 0 and not getattr(enemy, "is_boss", False):
                # 选择最近的玩家作为远程攻击目标
                r_target_x, r_target_y = self.player.x, self.player.y
                dist_e_p = math.hypot(enemy.x - r_target_x, enemy.y - r_target_y)
                r_result = enemy._ranged_attack(dt, r_target_x, r_target_y, dist_e_p)
                if r_result:
                    dx = r_result["target_x"] - r_result["x"]
                    dy = r_result["target_y"] - r_result["y"]
                    dist = math.hypot(dx, dy)
                    if dist > 0 and self._bullet_budget_left() > 0:
                        proj = Projectile(
                            r_result["x"], r_result["y"],
                            dx / dist * 8, dy / dist * 8,
                            r_result["damage"], 500, RED, 5
                        )
                        self.enemy_projectiles.append(proj)
            
            # 怪物投掷道具（v2.16.0：受"在飞投掷物"并发上限约束）
            if not enemy.grappled and not getattr(enemy, "is_soldier", False):
                dist_e_p = math.hypot(enemy.x - self.player.x, enemy.y - self.player.y)
                throw_result = enemy.try_throw(dt, self.player.x, self.player.y, dist_e_p)
                if throw_result:
                    _extra = 2 if getattr(enemy, "is_boss", False) else 0
                    if self._throw_budget_left(_extra) > 0:
                        self._spawn_enemy_throwable(throw_result)
                    else:
                        # 名额满：让投掷者歇 1.2~2.4 秒再试，而不是持续空挥
                        try:
                            enemy.throw_cd = max(float(getattr(enemy, "throw_cd", 0.0)),
                                                 random.uniform(1.2, 2.4))
                        except Exception:
                            pass

        # 更新钩爪碰撞检测
        # v2.7.1：改为逐玩家执行（旧版只跑 self.player → P2 及后续玩家
        # 的钩爪飞行碰撞从不触发，表现为「P2 勾不到僵尸/道具/玩家」）
        self.update_grapple_collisions()

        # 更新按钮CD显示
        if self.config.control_mode == ControlMode.TOUCH:
            if self.selected_skill in self.player.active_skills:
                self.skill_caster.set_cooldown(self.player.active_skills[self.selected_skill])
            else:
                self.skill_caster.set_cooldown(0)

        # v2.9.14：限制同屏持续光束数量（连发时旧光束不回收会越积越多，
        # 每束都要遍历敌人 + 画三条全屏线，是"激光多了就卡"的主因）
        if len(self.projectiles) > 6:
            _beams = [_p for _p in self.projectiles
                      if getattr(_p, "is_laser", False) and _p.alive
                      and int(getattr(_p, "beam_total", 0) or 0) > 0]
            if len(_beams) > 6:
                for _old in _beams[:len(_beams) - 6]:
                    _old.alive = False

        # 更新投射物
        for proj in self.projectiles[:]:
            if not hasattr(proj, "update"):
                # v2.15.4：房客端的玩家子弹是 _NetProj 镜像（只有 draw 没有 update），
                # 旧版在这里 AttributeError 直接把整段 _update_playing 打断，
                # 后面的镜头/输入处理全被跳过 —— 房客"人手飘、不跟随"的一半原因。
                continue
            result = proj.update(dt)
            # v2.20.1：Boss 追踪弹可被打爆（命中即消散，玩家有反制手段）
            if getattr(proj, 'alive', True):
                try:
                    if self._seeker_intercept_projectile(proj):
                        # v2.22.8：打爆追踪弹也吃子弹穿透，未耗尽则继续飞
                        if self._proj_intercept_consume(proj):
                            try:
                                self.projectiles.remove(proj)
                            except ValueError:
                                pass
                            continue
                except Exception:
                    pass
            # v2.22.8：任何实体投掷物（手雷/敌方投掷/冷罐）都能被子弹主动打爆
            if getattr(proj, 'alive', True):
                try:
                    if self._bullet_intercept_throwable(proj):
                        if self._proj_intercept_consume(proj):
                            try:
                                self.projectiles.remove(proj)
                            except ValueError:
                                pass
                            continue
                except Exception:
                    pass
            # v2.15.3：同屏 PvP 下敌方玩家的子弹同样在镜面盾面上反弹
            if getattr(proj, 'alive', True):
                try:
                    if self._mirror_intercept_projectile(proj):
                        # 归属可能已被改成持盾者，仍在 self.projectiles 里，无需搬表
                        continue
                except Exception:
                    pass
            # v2.14.0 磐石壁垒：敌方（非同队）子弹/投掷物被弧面吸收；
            # 自己与友方的子弹直接穿过。
            if getattr(proj, 'alive', True) and self._bulwark_absorb_projectile(proj):
                try:
                    self.projectiles.remove(proj)
                except ValueError:
                    pass
                continue
            # v2.9.21 障碍物按材质抵挡不同子弹（扫掠线段 + 网格候选，性能可控）
            try:
                _w = getattr(self, 'world', None)
                if _w is not None and getattr(proj, 'alive', True) \
                        and not getattr(proj, 'is_laser', False) \
                        and not getattr(proj, 'ignore_cover', False):
                    _x0 = float(getattr(proj, 'prev_x', proj.x))
                    _y0 = float(getattr(proj, 'prev_y', proj.y))
                    _pad = max(0.0, float(getattr(proj, 'size', 4) or 4) * 0.5)
                    for _o in _w.obstacle_candidates(_x0, _y0, proj.x, proj.y):
                        if not _w.segment_hits_rect(_x0, _y0, proj.x, proj.y,
                                                    _o['rect'], pad=_pad):
                            continue
                        _res = _w.bullet_vs_obstacle(_o, proj)
                        if _res == 'pass':
                            continue
                        if _res == 'break':
                            try:
                                # v2.9.32：统一走 destroy_obstacle（标记 dead，修
                                # "打掉了但碰撞箱还在"的旧空间网格残留）
                                _w.destroy_obstacle(_o)
                                self.particles.spawn_explosion(proj.x, proj.y, ORANGE, 8)
                            except Exception:
                                pass
                        proj.alive = False
                        break
            except Exception:
                pass
            if result == "explode":
                self.particles.spawn_explosion(proj.x, proj.y, ORANGE, 30)
                self.camera.shake(5, 0.3)
                _ht = getattr(getattr(proj, 'owner', None), 'team_id', 0)
                _st_ex = getattr(proj, 'single_target', None)
                _refl_ex = bool(getattr(proj, 'from_mirror', False))
                for enemy in self.enemies:
                    if not getattr(enemy, "alive", True):
                        continue
                    # v2.10.9：反射光只结算发射源，绝不顺手清一片路人
                    if _refl_ex and enemy is not _st_ex:
                        continue
                    dist = math.hypot(enemy.x - proj.x, enemy.y - proj.y)
                    # v2.10.9：+体型半球，弹头爆点边缘的目标不再漏结算
                    if dist < proj.explosion_radius + float(getattr(enemy, "size", 16) or 16):
                        damage = proj.damage * (1 - dist / proj.explosion_radius)
                        enemy._last_hit_team = _ht  # v2.4.0 击杀归属阵营（争分夺秒分阵营加时）
                        enemy._last_hit_player = getattr(proj, 'owner', None)  # v2.5.2 击杀归属玩家
                        enemy.take_damage(damage)
                        self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, damage))
                        if not enemy.alive:
                            self._on_enemy_death(enemy)
                # v2.2.7 PvPvE：爆炸对非队友玩家造成伤害
                if getattr(self.config, 'pvp_enabled', False):
                    for _pp in self._all_players():
                        if _pp is proj.owner or not getattr(_pp, 'alive', True) or getattr(_pp, 'downed', False):
                            continue
                        if _st_ex is not None and _pp is not _st_ex:
                            continue
                        if getattr(_pp, 'team_id', 1) == getattr(proj.owner, 'team_id', 0):
                            continue
                        _d = math.hypot(_pp.x - proj.x, _pp.y - proj.y)
                        if _d < proj.explosion_radius + float(getattr(_pp, "size", 20) or 20):
                            _dmg = proj.damage * (1 - _d / proj.explosion_radius)
                            _pvp_d = self._pvp_dmg_to_player(_dmg, proj)
                            _ret = _pp.take_damage(_pvp_d, damage_type='ranged', attack_x=proj.x, attack_y=proj.y,
                                                   bypass_dodge=True, source='player', attacker=proj.owner,
                                                   is_railgun=self._proj_is_energy(proj))
                            _shown = float(_ret) if isinstance(_ret, (int, float)) else _pvp_d
                            self.damage_numbers.append(DamageNumber(_pp.x, _pp.y, _shown, color=RED))
                    for _su in list(getattr(self, "support_units", []) or []):
                        try:
                            if not _su.get("combat", True) or not _su.get("alive", True):
                                continue
                            if getattr(proj.owner, "team_id", 0) == _su.get("team", 0):
                                continue
                            _d = math.hypot(_su["x"] - proj.x, _su["y"] - proj.y)
                            if _d < proj.explosion_radius + float(_su.get("size", 16)):
                                _ed = proj.damage * (1 - _d / proj.explosion_radius)
                                _su["hp"] = float(_su.get("hp", 1)) - _ed
                                if _su["hp"] <= 0:
                                    self._kill_support_unit(_su)
                        except Exception:
                            continue

            if not proj.alive:
                self.projectiles.remove(proj)
                continue

            # v2.2.7 PvPvE：投射物直接命中非队友玩家
            if getattr(self.config, 'pvp_enabled', False) and proj.owner is not None and proj.is_laser is False:
                _st_pp = getattr(proj, 'single_target', None)
                for _pp in self._all_players():
                    if _pp is proj.owner or not getattr(_pp, 'alive', True) or getattr(_pp, 'downed', False):
                        continue
                    # v2.10.9：镜面反射光线只认发射源（即使打穿也绝不误伤旁边的人）
                    if _st_pp is not None:
                        if _pp is not _st_pp:
                            continue
                    elif getattr(_pp, 'team_id', 1) == getattr(proj.owner, 'team_id', 0):
                        continue
                    # v2.6.4 修复：检查是否已经命中过该玩家（穿透效果）
                    if _pp in proj.hits:
                        continue
                    # v2.5.6：扫掠碰撞（防高速弹丸穿透玩家）
                    if proj.swept_hit_rect(_pp.get_rect()):
                        proj.hits.append(_pp)
                        # v2.6.4 修复：只有当穿透次数用尽时才销毁子弹
                        if len(proj.hits) >= proj.pierce:
                            proj.alive = False
                        # v2.10.7：镜面反射的轨道炮弹是「自己的枪」，满额结算、
                        # 且不再触发对方的镜面反射（否则两面镜子无限对射）
                        _mirror_ref = bool(getattr(proj, 'from_mirror', False))
                        _pvp_d = (min(float(proj.damage), 160.0) if _mirror_ref
                                  else self._pvp_dmg_to_player(proj.damage, proj))
                        _ret = _pp.take_damage(_pvp_d, damage_type='ranged', attack_x=proj.x, attack_y=proj.y,
                                               bypass_dodge=True, source='player',
                                               incoming_angle=self.incoming_angle_of(proj),
                                               attacker=proj.owner,
                                               is_railgun=bool(self._proj_is_energy(proj)
                                                               and not _mirror_ref))
                        _shown = float(_ret) if isinstance(_ret, (int, float)) else _pvp_d
                        self.damage_numbers.append(DamageNumber(_pp.x, _pp.y, _shown, color=RED))
                        # v2.9.32：命中玩家附加武器 debuff（燃烧/冻结/中毒/标记/腐蚀/流血/眩晕）
                        try:
                            _pb = getattr(proj, "player_buff", None)
                            if _pb:
                                from buff import BuffType as _BT
                                _bt = getattr(_BT, str(_pb[0]).upper(), None)
                                if _bt is not None:
                                    _pp.buff_manager.add_buff(_bt, duration=float(_pb[1]))
                        except Exception:
                            pass
                        self._on_player_hit_by_projectile(_pp, proj)
                # v2.15.2：敌方玩家子弹同样能打机动支援单位
                for _su in list(getattr(self, "support_units", []) or []):
                    try:
                        if not _su.get("combat", True) or not _su.get("alive", True):
                            continue
                        if _su in getattr(proj, "hits", []):
                            continue
                        if int(_su.get("team", 0) or 0) == int(getattr(proj.owner, "team_id", 0) or 0):
                            continue
                        _sz = float(_su.get("size", 16))
                        _rect = pygame.Rect(int(_su["x"] - _sz), int(_su["y"] - _sz),
                                            int(_sz * 2), int(_sz * 2))
                        if not proj.swept_hit_rect(_rect):
                            continue
                        proj.hits.append(_su)
                        if len(proj.hits) >= proj.pierce:
                            proj.alive = False
                        _dmg = float(getattr(proj, "damage", 10) or 10)
                        _su["hp"] = float(_su.get("hp", 1)) - _dmg
                        self.damage_numbers.append(DamageNumber(_su["x"], _su["y"], _dmg, color=RED))
                        if _su["hp"] <= 0:
                            self._kill_support_unit(_su)
                    except Exception:
                        continue

            # v2.9.14 持续光束帧伤（轨道炮）：僵尸 / Boss / 玩家走**完全相同**的
            # 「按 dt 累计（beam_dps=80/s）、单目标上限 beam_total=240」链路。
            # 性能三件套：线段 AABB 粗筛、同屏光束数上限、伤害数字 0.1s 节流。
            if proj.is_laser and int(getattr(proj, "beam_total", 0) or 0) > 0:
                _cap = int(proj.beam_total)
                if getattr(proj, "beam_targets", None) is None:
                    proj.beam_targets = {}
                if getattr(proj, "beam_pending", None) is None:
                    proj.beam_pending = {}
                    proj.beam_fx_timer = 0.0
                _bt = proj.beam_targets
                _pend = proj.beam_pending
                _dx = proj.laser_end_x - proj.x
                _dy = proj.laser_end_y - proj.y
                _ll = _dx * _dx + _dy * _dy
                _dps = float(getattr(proj, "beam_dps", 0) or 0)
                _tick = (_dps * float(dt) if _dps > 0
                         else float(proj.damage or 1.0))
                if _tick <= 0:
                    _tick = 1.0
                _rw = float(getattr(proj, "laser_width", 25) or 25)
                if _ll > 0:
                    # 包围盒粗筛：绝大多数僵尸一次比较就被排除，不再每帧
                    # 对全部敌人做投影 + hypot
                    _m = _rw + 40.0
                    _minx = min(proj.x, proj.laser_end_x) - _m
                    _maxx = max(proj.x, proj.laser_end_x) + _m
                    _miny = min(proj.y, proj.laser_end_y) - _m
                    _maxy = max(proj.y, proj.laser_end_y) + _m

                    def _beam_hit(_tx, _ty, _sz):
                        if _tx < _minx or _tx > _maxx or _ty < _miny or _ty > _maxy:
                            return False
                        _t = max(0.0, min(1.0,
                            ((_tx - proj.x) * _dx + (_ty - proj.y) * _dy) / _ll))
                        _cx = proj.x + _t * _dx
                        _cy = proj.y + _t * _dy
                        _rr = float(_sz) + _rw
                        return (_tx - _cx) ** 2 + (_ty - _cy) ** 2 < _rr * _rr

                    def _accum(_k, _amt, _tx, _ty, _is_player=False):
                        _rec = _pend.get(_k)
                        if _rec is None:
                            _pend[_k] = [_amt, _tx, _ty, _is_player]
                        else:
                            _rec[0] += _amt
                            _rec[1], _rec[2] = _tx, _ty

                    for _e in self.enemies:
                        if not getattr(_e, "alive", True):
                            continue
                        _k = id(_e)
                        if _bt.get(_k, 0) >= _cap:
                            continue
                        if not _beam_hit(_e.x, _e.y, getattr(_e, "size", 16)):
                            continue
                        _d = min(_tick, _cap - _bt.get(_k, 0))
                        # v2.9.22.1：湮灭射线对僵尸 / Boss 单独计算（可致死）
                        if getattr(proj, "annihilation", False):
                            _d *= ANNIHILATION_PVE_MULT
                        _e._last_hit_team = getattr(proj.owner, "team_id", 0)
                        _e._last_hit_player = proj.owner
                        _e.take_damage(_d)
                        _bt[_k] = _bt.get(_k, 0) + _d
                        _accum(_k, _d, _e.x, _e.y)
                        if not _e.alive:
                            self._on_enemy_death(_e)

                    if getattr(self.config, "pvp_enabled", False) and proj.owner is not None:
                        for _pp in self._all_players():
                            if _pp is proj.owner or not getattr(_pp, "alive", True) \
                                    or getattr(_pp, "downed", False):
                                continue
                            if getattr(_pp, "team_id", 1) == getattr(proj.owner, "team_id", 0):
                                continue
                            _k = id(_pp)
                            if _bt.get(_k, 0) >= _cap:
                                continue
                            if not _beam_hit(_pp.x, _pp.y, getattr(_pp, "size", 20)):
                                continue
                            # damage_vs_player=1 → 与僵尸完全对等，不吃通用衰减
                            _pd = min(_tick * float(getattr(proj, "damage_vs_player", 1) or 1),
                                      _cap - _bt.get(_k, 0))
                            # v2.9.22.1 锁血制：帧伤再大，敌方玩家至少保留 1 滴血
                            if getattr(proj, "annihilation", False):
                                _hp = float(getattr(_pp, "hp", 0) or 0)
                                _pd = max(0.0, min(_pd, _hp - float(ANNIHILATION_LOCK_HP)))
                                _pd = float(int(_pd))   # 玩家 hp 整数结算，精确停在 1
                                if _pd <= 0:
                                    continue
                            _pp.take_damage(_pd, damage_type="ranged",
                                            attack_x=proj.x, attack_y=proj.y,
                                            bypass_dodge=True, source="player",
                                            incoming_angle=self.incoming_angle_of(proj),
                                            attacker=proj.owner,
                                            is_railgun=self._proj_is_energy(proj),
                                            lock_hp=(ANNIHILATION_LOCK_HP
                                                     if getattr(proj, "annihilation", False)
                                                     else None))
                            _bt[_k] = _bt.get(_k, 0) + _pd
                            _accum(_k, _pd, _pp.x, _pp.y, True)

                    # 伤害数字合并节流：原来每帧都 spawn（60 次/秒），
                    # 现在攒 0.1s 一次 add，调用次数降到 1/6
                    proj.beam_fx_timer = getattr(proj, "beam_fx_timer", 0.0) + float(dt)
                    if proj.beam_fx_timer >= 0.1:
                        proj.beam_fx_timer = 0.0
                        for _k, _rec in list(_pend.items()):
                            _amt, _tx, _ty, _is_p = _rec
                            if _amt > 0:
                                self.spawn_damage(_tx, _ty, _amt,
                                                  merge_key=("beam", _k),
                                                  color=RED if _is_p else None,
                                                  damage_type="ranged")
                            _pend.pop(_k, None)
                continue

            # 激光束碰撞检测（一次性激光技能，保持原有逻辑）
            if proj.is_laser:
                # 激光束对路径上的所有敌人造成伤害
                for enemy in self.enemies:
                    if enemy in proj.hits:
                        continue
                    # 计算敌人到激光线段的距离
                    dx = proj.laser_end_x - proj.x
                    dy = proj.laser_end_y - proj.y
                    line_len_sq = dx * dx + dy * dy
                    if line_len_sq == 0:
                        continue
                    t = max(0, min(1, ((enemy.x - proj.x) * dx + (enemy.y - proj.y) * dy) / line_len_sq))
                    closest_x = proj.x + t * dx
                    closest_y = proj.y + t * dy
                    dist = math.hypot(enemy.x - closest_x, enemy.y - closest_y)
                    if dist < enemy.size + proj.laser_width:
                        proj.hits.append(enemy)
                        is_crit = random.random() < self.player.crit_chance
                        actual_damage = proj.damage * (self.player.crit_damage if is_crit else 1)
                        enemy._last_hit_team = getattr(getattr(proj, 'owner', None), 'team_id', 0)  # v2.4.0
                        enemy._last_hit_player = getattr(proj, 'owner', None)  # v2.5.2 击杀归属玩家
                        enemy.take_damage(actual_damage)
                        self._apply_rune_elemental_on_hit(enemy, actual_damage)
                        self._vampire_heal(self._capped_hit(enemy, actual_damage), sx=enemy.x, sy=enemy.y)
                        self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, actual_damage, is_crit=is_crit, damage_type="ranged"))
                        self.particles.spawn(enemy.x, enemy.y, PURPLE, 5, (2, 5), (-3, 3), (0.2, 0.5))
                        if not enemy.alive:
                            self._on_enemy_death(enemy)
                # v2.5.5 激光武器 PvP：粗激光对敌对玩家同样造成伤害（轨道炮修复"激光不打玩家"）
                if getattr(self.config, 'pvp_enabled', False):
                    _lo = getattr(proj, 'owner', None)
                    if _lo is not None:
                        _lldx = proj.laser_end_x - proj.x
                        _lldy = proj.laser_end_y - proj.y
                        _lll = _lldx * _lldx + _lldy * _lldy
                        for _pp in self._all_players():
                            if _pp is _lo or not getattr(_pp, 'alive', True) or getattr(_pp, 'downed', False):
                                continue
                            if getattr(_pp, 'team_id', 1) == getattr(_lo, 'team_id', 0):
                                continue
                            _t2 = 0.0
                            if _lll > 0:
                                _t2 = max(0.0, min(1.0, ((_pp.x - proj.x) * _lldx + (_pp.y - proj.y) * _lldy) / _lll))
                            _clx = proj.x + _t2 * _lldx
                            _cly = proj.y + _t2 * _lldy
                            if math.hypot(_pp.x - _clx, _pp.y - _cly) < getattr(_pp, 'size', 20) + proj.laser_width:
                                _pvp_d = self._pvp_dmg_to_player(proj.damage, proj)
                                _pp.take_damage(_pvp_d, damage_type='ranged', attack_x=proj.x, attack_y=proj.y,
                                                bypass_dodge=True, source='player',
                                                attacker=getattr(proj, 'owner', None),
                                                incoming_angle=self.incoming_angle_of(proj),
                                                is_railgun=self._proj_is_energy(proj))
                                self.damage_numbers.append(DamageNumber(_pp.x, _pp.y, _pvp_d, color=RED))
                continue

            # v2.5.6：扫掠碰撞——按整段飞行路径判定命中，
            # 修复高速弹丸（AWM 34/帧、加特林弹幕、低帧率 dt=0.05）穿过目标导致碰撞事件丢失
            # v2.10.9：反射光只认发射源；目标若是玩家，路径上的僵尸全部穿过
            _st_en = getattr(proj, 'single_target', None)
            # v2.12.0：高速弹（弑星者等）按「沿弹道的投影距离」由近到远结算。
            # 旧版按 self.enemies 的生成顺序遍历，先撞上远处目标会把穿透次数
            # 耗光，近处目标整段漏伤 —— 这是"子弹太快、路径上对象没伤害"的根因。
            _enemy_iter = projectile_enemy_order(proj, self.enemies)
            for enemy in _enemy_iter:
                if enemy in proj.hits:
                    continue
                if _st_en is not None and enemy is not _st_en:
                    continue
                if proj.swept_hit_rect(enemy.get_rect()):
                    proj.hits.append(enemy)
                    proj.pierce -= 1

                    # 应用元素符文效果（火焰/冰霜/毒素/雷电）
                    self._apply_rune_elemental_on_hit(enemy, proj.damage)

                    # 爆炸弹击中敌人时触发爆炸 - 超增强效果
                    if proj.explosive:
                        result = proj.hit_and_explode()
                        if result == "explode":
                            self.particles.spawn_explosion(proj.x, proj.y, ORANGE, 80)
                            self.particles.spawn_explosion(proj.x, proj.y, RED, 50)
                            self.particles.spawn_explosion(proj.x, proj.y, FIRE_YELLOW, 40)
                            self.particles.spawn_explosion(proj.x, proj.y, WHITE, 25)
                            self.camera.shake(20, 0.8)

                            # v2.9.39：这里原来在 update 阶段直接用 self.camera.x/self.scale
                            # 把 6 层冲击波 blit 到 self.screen —— 既在渲染流程之外（会把上一帧
                            # 的画面糊掉），又完全绕过 zoom/分屏锚点，摄像机可缩放后位置全错，
                            # 还要每次爆炸新建 6 个 Surface（低端机掉帧）。改由粒子表现冲击波。
                            for _i in range(3):
                                self.particles.spawn(proj.x, proj.y, WHITE, 4,
                                                     (6 + _i * 6, 10 + _i * 6),
                                                     (-3, 3), (0.18, 0.30))

                            # 烟雾
                            for _ in range(20):
                                angle = random.uniform(0, math.pi * 2)
                                dist = random.uniform(10, 80)
                                sx = proj.x + math.cos(angle) * dist
                                sy = proj.y + math.sin(angle) * dist
                                self.particles.spawn(sx, sy, SMOKE_GRAY, 1, (15, 30), (-2, 2), (1.0, 2.5))

                            # 火焰
                            for _ in range(15):
                                angle = random.uniform(0, math.pi * 2)
                                dist = random.uniform(5, 50)
                                fx = proj.x + math.cos(angle) * dist
                                fy = proj.y + math.sin(angle) * dist
                                self.particles.spawn(fx, fy, FIRE_ORANGE, 1, (8, 18), (-3, 3), (0.5, 1.5))
                                self.particles.spawn(fx, fy, FIRE_YELLOW, 1, (4, 12), (-2, 2), (0.3, 1.0))

                            # 火花
                            for _ in range(20):
                                angle = random.uniform(0, math.pi * 2)
                                speed = random.uniform(5, 20)
                                sx = proj.x + math.cos(angle) * random.uniform(0, 30)
                                sy = proj.y + math.sin(angle) * random.uniform(0, 30)
                                self.particles.spawn(sx, sy, (255, 255, 200), 1, (3, 8), (-speed, speed), (0.2, 1.0))

                            self.particles.spawn(proj.x, proj.y, RED, 25, (8, 20), (-10, 10), (0.3, 1.0))
                            self.particles.spawn(proj.x, proj.y, YELLOW, 15, (5, 15), (-8, 8), (0.2, 0.8))

                            for e in self.enemies:
                                dist = math.hypot(e.x - proj.x, e.y - proj.y)
                                # v2.11.0：+体型半球 —— 圈边缘的僵尸不再漏算
                                if dist < proj.explosion_radius + float(getattr(e, "size", 16) or 16):
                                    damage = proj.damage * (1 - dist / proj.explosion_radius)
                                    if dist > 0:
                                        push_x = (e.x - proj.x) / dist * 80
                                        push_y = (e.y - proj.y) / dist * 80
                                        e.x += push_x
                                        e.y += push_y
                                        e.knockdown(0.3)
                                    is_crit = random.random() < self.player.crit_chance
                                    actual_damage = damage * (self.player.crit_damage if is_crit else 1)
                                    e.take_damage(actual_damage)
                                    self._vampire_heal(self._capped_hit(e, actual_damage), sx=e.x, sy=e.y)
                                    # 火箭筒爆炸施加燃烧
                                    if getattr(proj, 'explosive', False) and random.random() < 0.6:
                                        e.apply_buff(BuffType.BURN, duration=3.0)
                                    self.damage_numbers.append(DamageNumber(e.x, e.y, actual_damage, is_crit=is_crit, damage_type="explosion"))
                                    if not e.alive:
                                        self._on_enemy_death(e)
                            
                            # 投掷物特殊效果：燃烧瓶创建持续燃烧区域
                            if hasattr(proj, 'is_grenade_type') and proj.is_grenade_type == WeaponType.MOLOTOV:
                                if not hasattr(self, 'fire_zones'):
                                    self.fire_zones = []
                                burn_r = getattr(proj, 'burn_radius', 80)
                                burn_d = getattr(proj, 'burn_duration', 5.0)
                                self.fire_zones.append({
                                    "x": proj.x, "y": proj.y, "radius": burn_r,
                                    "timer": burn_d, "damage_timer": 0.0,
                                })
                                self.floating_texts.append(FloatingText(proj.x, proj.y - 30, "燃烧区域!", color=(255,120,30), lifetime=1.5))
                            # 投掷物特殊效果：烟雾弹创建减速烟雾区域
                            if hasattr(proj, 'is_grenade_type') and proj.is_grenade_type == WeaponType.SMOKE_GRENADE:
                                if not hasattr(self, 'smoke_zones'):
                                    self.smoke_zones = []
                                slow_r = getattr(proj, 'slow_radius', 100)
                                slow_d = getattr(proj, 'slow_duration', 8.0)
                                self.smoke_zones.append({
                                    "x": proj.x, "y": proj.y, "radius": slow_r,
                                    "timer": slow_d, "damage_timer": 0.0,
                                })
                                self.floating_texts.append(FloatingText(proj.x, proj.y - 30, "烟雾区域!", color=(180,180,180), lifetime=1.5))
                        break  # 爆炸后不再继续检测

                    is_crit = random.random() < self.player.crit_chance
                    actual_damage = proj.damage * (self.player.crit_damage if is_crit else 1)
                    # 记录伤害和暴击
                    if self.session:
                        self.session.add_damage_dealt(actual_damage)
                        if is_crit:
                            self.session.add_critical_hit()

                    # 机枪压制效果 - 大幅增强
                    weapon = self.player.get_current_weapon()
                    if hasattr(weapon, 'suppression') and weapon.suppression:
                        push_angle = math.atan2(enemy.y - self.player.y, enemy.x - self.player.x)
                        enemy.x += math.cos(push_angle) * 15
                        enemy.y += math.sin(push_angle) * 15
                        enemy.knockdown_timer = max(enemy.knockdown_timer, 0.3)
                        self.particles.spawn_blood(enemy.x, enemy.y, 18)
                        # 压制特效
                        self.particles.spawn(enemy.x, enemy.y, (255, 80, 30), 3, (2, 5), (-3, 3), (0.2, 0.5))
                        if random.random() < 0.2:
                            self.floating_texts.append(FloatingText(
                                enemy.x, enemy.y - 30, "压制!", color=RED, lifetime=0.8
                            ))

                    enemy.take_damage(actual_damage)
                    self._vampire_heal(self._capped_hit(enemy, actual_damage), sx=enemy.x, sy=enemy.y)
                    # v2.5.2 死神镰刀吃近战吸血（MELEE_LIFESTEAL）
                    if getattr(proj, "is_scythe_slash", False) and getattr(self.player, 'skill_tree', None):
                        _ls_skill = self.player.skill_tree.get_skill(SkillType.MELEE_LIFESTEAL)
                        if _ls_skill and _ls_skill.current_level > 0:
                            self.player.hp = min(self.player.max_hp, self.player.hp + actual_damage * _ls_skill.current_level * 0.1)
                    # 根据武器类型施加debuff
                    wtype = weapon.weapon_type
                    if wtype == WeaponType.FLAMETHROWER or getattr(weapon, 'is_flame', False):
                        enemy.apply_buff(BuffType.BURN, duration=4.0)
                    elif wtype == WeaponType.CROSSBOW:
                        if random.random() < 0.5:
                            enemy.apply_buff(BuffType.BLEED, duration=5.0)
                    elif wtype == WeaponType.PLASMA_RIFLE:
                        if random.random() < 0.3:
                            enemy.apply_buff(BuffType.SLOW, duration=2.0)
                    # === 附魔技能debuff ===
                    # 元素精通加成
                    elem_skill = self.player.skill_tree.get_skill(SkillType.ELEMENTAL_MASTERY)
                    elem_mult = 1.0 + (0.3 * (elem_skill.current_level if elem_skill else 0))
                    # 火焰附魔
                    flame_skill = self.player.skill_tree.get_skill(SkillType.FLAME_ENCHANT)
                    if flame_skill and flame_skill.current_level > 0:
                        flame_chances = {1: 0.2, 2: 0.3, 3: 0.4, 4: 0.5, 5: 0.6}
                        flame_durs = {1: 3, 2: 4, 3: 5, 4: 6, 5: 8}
                        if random.random() < flame_chances.get(flame_skill.current_level, 0.2):
                            enemy.apply_buff(BuffType.BURN, duration=flame_durs.get(flame_skill.current_level, 3) * elem_mult)
                    # 冰霜附魔
                    frost_skill = self.player.skill_tree.get_skill(SkillType.FROST_ENCHANT)
                    if frost_skill and frost_skill.current_level > 0:
                        frost_chances = {1: 0.2, 2: 0.3, 3: 0.4, 4: 0.5, 5: 0.6}
                        frost_durs = {1: 3, 2: 4, 3: 5, 4: 2, 5: 3}
                        if random.random() < frost_chances.get(frost_skill.current_level, 0.2):
                            if frost_skill.current_level >= 4:
                                enemy.apply_buff(BuffType.FREEZE, duration=frost_durs.get(frost_skill.current_level, 2) * elem_mult)
                                if self.session:
                                    self.session.add_enemy_frozen()
                            else:
                                enemy.apply_buff(BuffType.SLOW, duration=frost_durs.get(frost_skill.current_level, 3) * elem_mult)
                    # 剧毒附魔
                    poison_skill = self.player.skill_tree.get_skill(SkillType.POISON_ENCHANT)
                    if poison_skill and poison_skill.current_level > 0:
                        poison_chances = {1: 0.15, 2: 0.25, 3: 0.35, 4: 0.45, 5: 0.55}
                        poison_durs = {1: 5, 2: 6, 3: 7, 4: 8, 5: 10}
                        if random.random() < poison_chances.get(poison_skill.current_level, 0.15):
                            enemy.apply_buff(BuffType.POISON, duration=poison_durs.get(poison_skill.current_level, 5) * elem_mult)
                    self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, actual_damage, is_crit=is_crit, damage_type="ranged"))
                    self.particles.spawn_blood(enemy.x, enemy.y, 5)

                    if self.player.life_steal > 0:
                        heal_amt = actual_damage * self.player.life_steal
                        self.player.heal(heal_amt)
                        # 吸血屏幕效果，强度与吸血量挂钩
                        self.lifesteal_flash = min(1.0, self.lifesteal_flash + heal_amt / 30.0)

                    if not enemy.alive:
                        self._on_enemy_death(enemy)

                    if proj.pierce <= 0:
                        proj.alive = False
                        break

        for proj in self.enemy_projectiles[:]:
            if self._net_is_client():
                break   # v2.15.4：房客端的敌方弹幕是主机镜像，只画不算（避免双重伤害）
            proj.update(dt)
            # v2.15.3：镜面护盾是**实体盾面**——碰到就反弹（不等命中玩家本体）
            if getattr(proj, 'alive', True):
                try:
                    if self._mirror_intercept_projectile(proj):
                        try:
                            self.enemy_projectiles.remove(proj)
                        except ValueError:
                            pass
                        continue
                except Exception:
                    pass
            # v2.14.0：敌方投射物先在弧障上结算，不再穿过壁垒打玩家
            if getattr(proj, 'alive', True) and self._bulwark_absorb_projectile(proj):
                try:
                    self.enemy_projectiles.remove(proj)
                except ValueError:
                    pass
                continue
            if not proj.alive:
                self.enemy_projectiles.remove(proj)
                continue
            # v2.15.1：敌方投射物先判定命中巡航弹，命中即扣弹体耐久
            # v2.19.4：遍历所有在飞的弹（双人各一发时两发都能被打爆）
            try:
                _rocket_hit = False
                for _gr0 in self.missiles_all():
                    _r = pygame.Rect(int(_gr0["x"]) - 16, int(_gr0["y"]) - 16, 32, 32)
                    if proj.swept_hit_rect(_r):
                        _gr0["hp"] = float(_gr0.get("hp", 1.0)) - float(getattr(proj, "damage", 10) or 10)
                        proj.alive = False
                        try:
                            self.enemy_projectiles.remove(proj)
                        except ValueError:
                            pass
                        if _gr0["hp"] <= 0:
                            self._rocket_detonate("shot_down", _gr0)
                        _rocket_hit = True
                        break
                if _rocket_hit:
                    continue
            except Exception:
                pass
            hit_any = False
            for _p in self._alive_players():
                # v2.5.6：扫掠碰撞（敌人投射物高速时同样可能穿过玩家）
                if proj.swept_hit_rect(_p.get_rect()):
                    hit_any = True
                    # 检测是否被盾牌阻挡
                    dx = proj.x - _p.x
                    dy = proj.y - _p.y
                    attack_angle = math.atan2(dy, dx)
                    facing_rad = math.radians(_p.facing_angle)
                    angle_diff = abs(math.atan2(math.sin(attack_angle - facing_rad),
                                               math.cos(attack_angle - facing_rad)))
                    from_front = angle_diff < math.pi / 3
                    if _p.riot_gear.equipped and from_front and not _p.riot_gear.shield_broken:
                        # 盾牌阻挡远程攻击
                        _p.riot_gear.take_damage(proj.damage * 0.3, "ranged", True, proj.x, proj.y)
                        proj.alive = False
                        self.particles.spawn(proj.x, proj.y, CYAN, 5, (2, 4), (-2, 2), (0.2, 0.5))
                        self.floating_texts.append(FloatingText(proj.x, proj.y - 20, "格挡!", color=CYAN, lifetime=0.5))
                    else:
                        _p.take_damage(proj.damage, "ranged")
                        proj.alive = False
                        if self.config.screen_shake:
                            (self.camera if _p is self.player else self.camera2).shake(2, 0.15)
                    break
            if not hit_any:
                # v2.18.0：敌方子弹也会打在机动支援的士兵身上（旧版只判玩家，
                # 援军站在弹道上等于透明，这就是"没有碰撞箱"的观感来源）。
                for _su in list(getattr(self, "support_units", []) or []):
                    try:
                        if not _su.get("alive", True) or not _su.get("combat", True):
                            continue
                        _ssz = float(_su.get("size", 16) or 16)
                        _srect = pygame.Rect(int(float(_su["x"]) - _ssz),
                                             int(float(_su["y"]) - _ssz),
                                             int(_ssz * 2), int(_ssz * 2))
                        if not proj.swept_hit_rect(_srect):
                            continue
                        _hit_dmg = float(getattr(proj, "damage", 10) or 10)
                        _su["hp"] = float(_su.get("hp", 1.0) or 1.0) - _hit_dmg
                        _su["hurt_fx"] = 0.18
                        try:
                            self.damage_numbers.append(DamageNumber(
                                float(_su["x"]), float(_su["y"]), _hit_dmg, color=(235, 180, 120)))
                        except Exception:
                            pass
                        proj.alive = False
                        hit_any = True
                        if float(_su.get("hp", 0.0)) <= 0:
                            self._kill_support_unit(_su)
                        break
                    except Exception:
                        continue
            if hit_any:
                continue

        # 更新烟雾区域
        if hasattr(self, 'smoke_zones'):
            for zone in self.smoke_zones[:]:
                zone["timer"] -= dt
                if zone["timer"] <= 0:
                    self.smoke_zones.remove(zone)
                else:
                    dist_pl = math.hypot(self.player.x - zone["x"], self.player.y - zone["y"])
                    if dist_pl < zone["radius"]:
                        self.player.speed_mult = 0.5
                    if random.random() < 0.3:
                        angle = random.uniform(0, math.pi * 2)
                        r = random.uniform(0, zone["radius"])
                        self.particles.spawn_particle(
                            zone["x"] + math.cos(angle) * r,
                            zone["y"] + math.sin(angle) * r,
                            random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5),
                            GRAY, 1.0, 10
                        )

        # 更新手雷
        if hasattr(self, 'grenades'):
            for grenade in self.grenades[:]:
                grenade["timer"] -= dt
                if grenade["timer"] <= 0:
                    self.particles.spawn_explosion(grenade["target_x"], grenade["target_y"], ORANGE, 50)
                    self.camera.shake(8, 0.4)
                    if self.camera2:
                        self.camera2.shake(8, 0.4)
                    for _p in self._alive_players():
                        dist_pl = math.hypot(_p.x - grenade["target_x"], _p.y - grenade["target_y"])
                        if dist_pl < grenade["radius"]:
                            dmg = grenade["damage"] * (1 - dist_pl / grenade["radius"])
                            _p.take_damage(int(dmg), damage_type="aoe", attack_x=grenade["target_x"], attack_y=grenade["target_y"])
                    self.grenades.remove(grenade)

        # 更新经验球
        # v2.1.3：同屏双人经验球按距离磁吸到最近玩家，P1/P2 均可吸经验
        # （此前只吸 self.player，P2 永远吃不到经验）
        for orb in self.exp_orbs[:]:
            # v2.9.19：AI 玩家同样能吸经验（旧版只有 P1/P2）
            _targets = [p for p in self._all_players() if getattr(p, 'alive', True)]
            if not _targets:
                _targets = [self.player]
            if len(_targets) > 1:
                _best = min(_targets, key=lambda _pl: math.hypot(orb.x - _pl.x, orb.y - _pl.y))
            else:
                _best = _targets[0]
            orb.update(dt, _best.x, _best.y, _best.pickup_range)
            if math.hypot(orb.x - _best.x, orb.y - _best.y) < 20:
                _best.gain_exp(orb.value)
                # 记录经验收集
                if self.session:
                    self.session.add_exp(orb.value)
                # 播放拾取音效
                self.assets.play_sound("pickup_exp")
                self.exp_orbs.remove(orb)
            elif not orb.alive:
                self.exp_orbs.remove(orb)

        # 拾取特殊道具
        for item in self.world.items[:]:
            if math.hypot(item.x - self.player.x, item.y - self.player.y) < 25:
                self._apply_item_effect(item.item_type)
                item.alive = False
            if not item.alive:
                self.world.items.remove(item)

        # 更新和拾取文本资料
        for text_item in self.text_items[:]:
            text_item.update(dt, self.player.x, self.player.y)
            if math.hypot(text_item.x - self.player.x, text_item.y - self.player.y) < 25:
                # 拾取文本资料
                self.collected_texts.add(text_item.text_id)
                self.current_viewing_text = text_item.text_id
                self.text_items.remove(text_item)
                self.assets.play_sound("pickup_exp")
                self.floating_texts.append(FloatingText(self.player.x, self.player.y - 40, "获得文本资料！", (200, 180, 100)))
                # 保存已收集文本
                try:
                    self._save_collected_texts()
                except Exception:
                    pass
                # 进入文本查看界面
                self.state = GameState.TEXT_VIEWER
                continue
            if not text_item.alive:
                self.text_items.remove(text_item)

        if getattr(self, 'particles', None) is not None:
            self.particles.update(dt)
        # v2.9.10：先剔除 None（任何路径误塞进来的都在这里兜住），
        # 避免 `None.update()` 打断整帧 update。
        if any(_d is None for _d in self.damage_numbers):
            self.damage_numbers[:] = [_d for _d in self.damage_numbers
                                      if _d is not None]
        for dn in self.damage_numbers[:]:
            try:
                dn.update(dt)
            except Exception:
                self.damage_numbers.remove(dn)
                continue
            if not dn.is_alive():
                self.damage_numbers.remove(dn)
        for ft in self.floating_texts[:]:
            ft.update(dt)
            if not ft.is_alive():
                self.floating_texts.remove(ft)
        # v2.0.9：渲染列表有界，防止极端时刻（大伤害/大规模AOE）瞬时爆炸导致卡顿
        if len(self.damage_numbers) > 120:
            del self.damage_numbers[:len(self.damage_numbers) - 120]
        if len(self.floating_texts) > 60:
            del self.floating_texts[:len(self.floating_texts) - 60]
        # v2.22.13 加分飘字聚合 + HUD 分数脉冲衰减
        try:
            self._update_score_fx(dt)
        except Exception:
            pass
        # v2.9.12：近战连斩 / 剑气特效推进
        try:
            self.melee_fx.update(dt)
        except Exception:
            pass
        for sa in self.slash_arcs[:]:
            sa.update(dt)
            if not sa.is_alive():
                self.slash_arcs.remove(sa)
        for sr in self.sweep_rings[:]:
            sr["life"] -= dt
            if sr["life"] <= 0:
                self.sweep_rings.remove(sr)

        # v2.22.7-internal6：连锁闪电被动电弧淡出
        for _cb in getattr(self, "chain_bolts", [])[:]:
            _cb["life"] -= dt
            if _cb["life"] <= 0:
                try:
                    self.chain_bolts.remove(_cb)
                except Exception:
                    pass

        # 摄像机跟随（v2.5.0：钳制到有限地图界内）
        # v2.5.6：先同步视口尺寸（窗口缩放后玩家仍居中）
        self._sync_camera_viewports()
        _wbo = getattr(getattr(self, 'world', None), 'bounds', None)
        # v2.19.4：镜头按「本摄像机主人自己那发弹」跟随
        _gr_cam = self.missile_of(self.player)
        _mv_owner = self.player if _gr_cam else None
        if _gr_cam:
            # P1 巡航弹：主摄像机跟随导弹，而不是继续盯玩家
            self.camera.follow(_gr_cam["x"], _gr_cam["y"], dt, bounds=_wbo)
        else:
            self.camera.follow(self.player.x, self.player.y, dt, bounds=_wbo)
        # v2.15.3：P2 操控巡航弹时，**不能**跳过 _update_player2 ——
        # 旧版把 _update_player2 写在"镜头跟随 P2 本体"的 elif 分支里，
        # 一旦 P2 接管导弹，P2 的触控/键控在这一整段时间完全不处理：
        #   · 导弹只能等超时或被击落引爆（射击键 just_pressed 永远采不到）；
        #   · 期间松开的摇杆/射击手指事件被丢掉，控制权回来时摇杆 touch_id
        #     指向一根已经不存在的手指 → 摇杆卡死（用户报的"猎隼后摇杆卡死"）。
        # 现在输入永远处理，只把"位移"在 _update_player2 内部清零。
        # v2.22.0：同屏 1-4 人统一按槽位更新（P3/P4 复用 P2 的完整输入/技能逻辑）
        _lhc = self.local_human_count() if getattr(self, 'multiplayer_mode', None) == 'same_screen' else 1
        if _lhc >= 2 and self.player2 is not None and self.camera2 is not None:
            self._update_local_slot(2, dt)
        for _i in (3, 4):
            if _lhc >= _i and self.player_of_slot(_i) is not None:
                try:
                    self._update_local_slot(_i, dt)
                except Exception as _e4:
                    logger.warning("P%d 更新异常: %s" % (_i, _e4))

        if getattr(self, "net_role", None) == "client":
            # v2.10.5：客户端不跑救援/死亡判定。倒地、永久死亡、团灭全部由主机
            # 判定并经快照/结算消息下发；旧版客户端 hp 一旦为 0 会自己进死亡反应，
            # 从此不再收网络包 —— 表现为"队友倒了我也跟着卡死"。
            pass
        elif self.is_multiplayer_active():
            # 同屏多人：救援系统——全部倒地才游戏结束
            # v2.8.0：不再立刻结算，先进死亡反应时间（慢放+镜头），给玩家反应余地
            # v2.8.8：合作模式下若仍有队友存活，则**不结算**，转为观战
            _rescue_done = self._update_rescue(dt)
            _is_pvp = bool(getattr(getattr(self, 'config', None), 'pvp_enabled', False))
            if _is_pvp:
                # v2.22.13 极限成就「PvP 毒圈外击杀」：圈外玩家击杀圈内敌人
                try:
                    self._check_pvp_zone_kills()
                except Exception:
                    pass
                # v2.22.8 修复"只剩一个阵营却不结束"：PvP 必须每帧检查阵营胜负。
                # 旧逻辑把 _check_round_end 嵌在 _update_rescue 返回 True（P1 阵营团灭）
                # 的分支里，于是敌方先被全灭、P1 还活着时根本不结算。
                _pvp_win = None
                try:
                    _pvp_win = self._check_round_end(dt)
                except Exception:
                    _pvp_win = None
                if _pvp_win is not None and int(_pvp_win) >= 0:
                    if self._pvp_needs_death_reaction(int(_pvp_win)):
                        self._pvp_pending_winner = int(_pvp_win)
                        self._begin_death_reaction()
                    else:
                        self._trigger_team_victory(int(_pvp_win))
                elif _rescue_done:
                    try:
                        if hasattr(self, 'update_spectate') and self.update_spectate(dt):
                            # 还有队友活着 → 进入观战，本局继续
                            pass
                        else:
                            self._begin_death_reaction()
                    except Exception:
                        self._begin_death_reaction()
                else:
                    try:
                        if hasattr(self, 'update_spectate'):
                            self.update_spectate(dt)
                    except Exception:
                        pass
            elif _rescue_done:
                try:
                    if hasattr(self, 'update_spectate') and self.update_spectate(dt):
                        # 还有队友活着 → 进入观战，本局继续
                        pass
                    else:
                        self._begin_death_reaction()
                except Exception:
                    self._begin_death_reaction()
            else:
                try:
                    if hasattr(self, 'update_spectate'):
                        self.update_spectate(dt)
                except Exception:
                    pass
        elif self.player.hp <= 0:
            if getattr(self, "net_role", None) != "client":
                # v2.19.0：单人同样有「最后一搏」—— 生前召唤的机动支援兵还在，
                # 他们会扑过来把你从地上拖起来；士兵全没了才真正判死。
                if not self._last_stand_rescue(dt):
                    self._begin_death_reaction()
        # v2.2.0 争分夺秒：倒计时耗尽 → 挑战结算（非死亡）
        # v2.10.5：客户端不本地判定，否则它自己跑够 60s 就弹结算，
        # 主机却还在打（两边状态分叉）。
        if self.config.game_mode == GameMode.TIMED and self.state == GameState.PLAYING \
                and getattr(self, "net_role", None) != "client":
            try:
                if self.horde_manager.is_timed_over():
                    self._settle_race_auto()
            except Exception:
                pass

    # ==================== v2.4.0 阵营胜负判定 ====================
    def _update_upgrade_pause(self, dt):
        """v2.9.11：每个玩家独立的保护倒计时 + 超时自动选卡

        旧版只处理 `_upgrade_pause_player` 指向的那一个人，另一个人的
        upgrade_paused 永远为 True 且没有计时器 → 卡死不渲染。
        """
        try:
            for _tag in self.active_upgrade_tags():
                _pl = self.player_for_tag(_tag)
                if _pl is None:
                    continue
                _g = getattr(_pl, "upgrade_grace_timer", 0.0)
                if _g > 0:
                    _pl.upgrade_grace_timer = max(0.0, _g - dt)
                _t = float(getattr(_pl, "upgrade_auto_timer",
                                   self.UPGRADE_AUTO_PICK_TIME)) - dt
                _pl.upgrade_auto_timer = max(0.0, _t)
                self._upgrade_pause_timer = _t      # 兼容旧字段
                if _t > 0:
                    continue
                _cards = getattr(_pl, "skill_cards", None) or []
                if not _cards or not getattr(_pl, "pending_level_up", False):
                    self._finish_upgrade_session(_pl, _tag)
                    continue
                try:
                    self.floating_texts.append(FloatingText(
                        _pl.x, _pl.y - 50, f"{_tag} 升级超时，自动选择",
                        color=(200, 200, 120), lifetime=1.6))
                except Exception:
                    pass
                self._apply_skill_card(_cards[0], player=_pl, tag=_tag)
        except Exception:
            pass

    # v2.5.6：多人争分夺秒每阵营只给 1 分钟（旧版 race_max_time=300s 太过充裕）
    TEAM_RACE_TIME = 60.0

    def _init_team_race(self):
        """争分夺秒：为每个阵营初始化独立计时器（阵营内共享；单人=单一阵营 0）

        v2.5.6：每阵营只给 1 分钟（击杀可加时，但最多攒到 1 分钟）"""
        if getattr(self, '_team_race_inited', False):
            return
        self._team_race_inited = True
        self.team_race = {}
        _init = float(self.TEAM_RACE_TIME)
        _teams = set()
        for _pp in self._all_players():
            if _pp is not None:
                _teams.add(getattr(_pp, 'team_id', 0))
        for _t in _teams or {0}:
            self.team_race[int(_t)] = {"time": float(_init), "out": False}

    def _team_race_add_time(self, team, amount):
        """分阵营加时（击杀归属阵营，上限 1 分钟）"""
        try:
            _init = float(self.TEAM_RACE_TIME)
            _tr = self.team_race.get(int(team))
            if _tr is not None:
                _tr["time"] = min(_init, _tr["time"] + max(0.0, float(amount)))
        except Exception:
            pass

    def _check_round_end(self, dt):
        """v2.4.0 阵营胜负判定（多人）：
        故事/无尽 PvPvE：只剩一个阵营有存活玩家 → 该阵营胜利；
        争分夺秒：每阵营独立计时（阵营内共享），计时尽或全灭 → 出局，最后一阵营胜利。
        返回胜利阵营 team_id（int）或 None（继续游戏）。"""
        if not self.is_multiplayer_active():
            return None
        _players = [p for p in self._all_players() if p is not None]
        if not _players:
            return None
        # v2.8.1 关键修复：合作模式（所有玩家同一阵营）不做『阵营胜负』判定。
        # 旧逻辑在争分夺秒下：合作时全场只有 team 0 一个阵营，
        # _active 长度恒为 1 → 开局第一帧就返回 0 判为"阵营 0 胜利"
        # → 立刻 GAME_OVER。这就是"合作模式争分夺秒一打开就结束"。
        # 阵营胜负只在真正多阵营（PvP）时有意义。
        _all_teams = {int(getattr(_pp, 'team_id', 0) or 0) for _pp in _players}
        if len(_all_teams) <= 1 and not getattr(self.config, 'pvp_enabled', False):
            return None
        _alive_teams = set()
        for _pp in _players:
            _t = int(getattr(_pp, 'team_id', 0) or 0)
            if getattr(_pp, 'permanently_dead', False):
                # 玩家已永久阵亡，但生前召唤的机动支援兵还在 → 阵营仍在局内，
                # 且支援兵可作为正式单位单独获胜（v2.22.8）。
                if self._friendly_support_of(_pp):
                    _alive_teams.add(_t)
                continue
            # 站立、倒地爬行、濒死待救都算阵营在局内（倒地者仍可被救）。
            _alive_teams.add(_t)
        # 兜底：支援兵可能挂在已不在玩家列表的 owner 下，直接按单位阵营统计，
        # 保证"敌方玩家全灭、只剩我方支援兵"时能正确判胜。
        for _u in list(getattr(self, "support_units", []) or []):
            if not _u.get("alive", True):
                continue
            _alive_teams.add(int(_u.get("team", _u.get("team_id", 0)) or 0))
        if self.config.game_mode == GameMode.TIMED:
            if not getattr(self, '_team_race_inited', False):
                self._init_team_race()
            # 阵营计时递减 / 全灭出局
            for _t in list(getattr(self, 'team_race', {}).keys()):
                _tr = self.team_race[_t]
                if _t in _alive_teams and not _tr["out"]:
                    _tr["time"] = max(0.0, _tr["time"] - dt)
                    if _tr["time"] <= 0.0:
                        _tr["out"] = True
                elif _t not in _alive_teams:
                    _tr["out"] = True
            _active = [t for t, v in self.team_race.items() if not v["out"]]
            if len(_active) <= 1:
                return _active[0] if _active else None
            return None
        # 故事/无尽 PvP：只剩一个阵营存活 → 胜利
        if getattr(self.config, 'pvp_enabled', False):
            if len(_alive_teams) <= 1:
                return next(iter(_alive_teams), None)
        return None

    def _pvp_needs_death_reaction(self, winner):
        """v2.9.42：PvP 判定出胜负后，是否需要先播「你死亡」过渡。

        旧版 P1 阵亡当场直接 `_trigger_team_victory` → 画面从对局硬切到
        结算页，没有慢放/镜头/死亡提示；而且结算标题走的是"游戏结束"，
        根本看不到"B 阵营胜利"。

        现在：只要有玩家是"死了但还没走过死亡反应"，就先播过渡，
        过渡结束（_finish_death）再进结算页并写上阵营胜利。
        """
        try:
            if not getattr(self.config, 'pvp_enabled', False):
                return False
            if getattr(self, '_pvp_pending_winner', None) is not None:
                return False
            for _p in self.registered_players():
                if getattr(_p, 'alive', True) or getattr(_p, 'downed', False):
                    continue
                if int(getattr(_p, 'team_id', 0) or 0) != int(winner):
                    return True
        except Exception:
            pass
        return False

    def _trigger_team_victory(self, team):
        """v2.4.0 阵营胜利结算：显示阵营胜利页面"""
        if self.state != GameState.PLAYING:
            return
        # v2.8.7：PvP/阵营胜利**此前完全不归档** —— 不冻结伤害日志、不保存回放，
        # 导致结算页「死亡详情」空白、「观看回放」无录像可用。
        # 现在与死亡路径统一走 finalize_replay()。
        try:
            if hasattr(self, 'finalize_replay'):
                self.finalize_replay(tag="victory")
        except Exception:
            pass
        self.victory_team = int(team or 0)
        self.victory_timer = 3.0
        # v2.5.2 多人胜利统计与成就（mp_first_win / mp_pvp_win / mp_team_win）
        try:
            if self.is_multiplayer_active() and getattr(self, 'records', None) is not None:
                self.records.add_mp_stat("mp_wins")
                if getattr(self.config, 'pvp_enabled', False):
                    self.records.add_mp_stat("mp_pvp_wins")
                else:
                    _tm = self.records.data["achievements"].get("mp_team_win")
                    if _tm and not _tm.get("unlocked", False):
                        import datetime as _dt
                        _tm["unlocked"] = True
                        _tm["date"] = _dt.datetime.now().isoformat()
                        self.records._save()
        except Exception:
            pass
        try:
            if self.config.game_mode == GameMode.TIMED:
                self._record_race_result(victory=True)
            if self.session:
                self.session.end_session(victory=True)
                _unlocks = self.session.finalize() or []
                for _k in _unlocks:
                    _ad = self.records.data["achievements"].get(_k)
                    if _ad:
                        self.ach_toast_queue.append({"key": _k, "desc": _ad["desc"], "timer": 4.0})
            self.session = None
        except Exception:
            pass
        self.assets.play_music("gameover")
        self.delete_saved_game()
        self.state = GameState.GAME_OVER

    # ==================== 争分夺秒结算（v2.2.0） ====================
    def _record_race_result(self, victory=True):
        """争分夺秒：写入排行榜 + 达标金币奖励 + 成就（含多人模式全体生效）"""
        try:
            if self.config.game_mode != GameMode.TIMED:
                return
            if getattr(self, '_race_recorded', False):
                return
            self._race_recorded = True
            score = getattr(self.player, 'score', 0)
            if self.player2 is not None:
                score = max(score, getattr(self.player2, 'score', 0))
            time_left = getattr(self.horde_manager, 'race_time_left', 0.0)
            kills = 0
            if self.session:
                kills = sum(self.session.data.get("kills_by_type", {}).values())
            coins = self.records.record_race_result(score, time_left, kills, victory)
            # v2.22.13 全球榜：仅单人 TIMED/ENDLESS。采集完整战绩并后台上报；
            # 网络失败由 leaderboard 离线队列补传，任何异常都不得影响结算。
            self._submit_leaderboard(victory)
            if coins > 0:
                # 金币奖励到账提示（双人全体）
                txt = f"争分夺秒达标奖励 +{coins} 金币!"
                self.floating_texts.append(FloatingText(
                    self.player.x, self.player.y - 60, txt, color=GOLD, lifetime=2.5))
                if self.player2 is not None:
                    self.floating_texts.append(FloatingText(
                        self.player2.x, self.player2.y - 60, txt, color=GOLD, lifetime=2.5))
        except Exception:
            pass

    def _add_score_pop(self, gained, enemy=None):
        """v2.22.13 击杀加分反馈。

        普通击杀：累计到 ~0.12s 或累计分数较高时合并成一个“+N x连击”飘字，
        避免尸潮时每杀一个就生成飘字造成手机端刷屏/掉帧；
        精英/Boss/高分击杀：立即弹一次醒目飘字。同时触发 HUD 分数脉冲。
        """
        try:
            gained = int(gained or 0)
        except Exception:
            gained = 0
        if gained <= 0:
            return
        now = pygame.time.get_ticks() / 1000.0
        self._score_pulse = 1.0
        is_boss = bool(getattr(enemy, "is_boss", False))
        is_elite = bool(getattr(enemy, "is_elite", False))
        if gained >= 80 or is_boss or is_elite:
            try:
                from ui import FloatingText
                ex = getattr(enemy, "x", None)
                ey = getattr(enemy, "y", None)
                if ex is None:
                    ex = getattr(self.player, "x", 0)
                if ey is None:
                    ey = getattr(self.player, "y", 0) - 30
                color = (255, 206, 92) if is_boss else (255, 158, 96)
                self.floating_texts.append(FloatingText(
                    ex, ey - 12, "+%d" % gained, color=color, lifetime=1.15))
                if len(self.floating_texts) > 60:
                    del self.floating_texts[:len(self.floating_texts) - 60]
            except Exception:
                pass
            return
        # 普通击杀聚合
        self._score_pop_acc = int(getattr(self, "_score_pop_acc", 0) or 0) + gained
        self._score_pop_combo = int(getattr(self, "_score_pop_combo", 0) or 0) + 1
        if enemy is not None:
            self._score_pop_x = getattr(enemy, "x", getattr(self.player, "x", 0))
            self._score_pop_y = getattr(enemy, "y", getattr(self.player, "y", 0)) - 10
        self._score_pop_last = now
        # 连续击杀时不逐杀弹字；累计到上限先出一批，其余由 _update_score_fx 在停顿后打出
        if self._score_pop_acc >= 120:
            self._flush_score_pop()

    def _flush_score_pop(self):
        acc = int(getattr(self, "_score_pop_acc", 0) or 0)
        if acc <= 0:
            return
        combo = int(getattr(self, "_score_pop_combo", 0) or 0)
        try:
            from ui import FloatingText
            x = getattr(self, "_score_pop_x", None)
            y = getattr(self, "_score_pop_y", None)
            if x is None:
                x = getattr(self.player, "x", 0)
            if y is None:
                y = getattr(self.player, "y", 0) - 30
            txt = "+%d" % acc
            if combo >= 3:
                txt += "  x%d" % combo
            self.floating_texts.append(FloatingText(
                x, y, txt, color=(255, 238, 150), lifetime=0.8))
            if len(self.floating_texts) > 60:
                del self.floating_texts[:len(self.floating_texts) - 60]
        except Exception:
            pass
        self._score_pop_acc = 0
        self._score_pop_combo = 0

    def _update_score_fx(self, dt):
        # HUD 分数脉冲快速衰减
        p = float(getattr(self, "_score_pulse", 0.0) or 0.0)
        if p > 0:
            self._score_pulse = max(0.0, p - dt * 3.4)
        # 聚合飘字在停顿 0.18s 后兜底打出最后一批
        acc = int(getattr(self, "_score_pop_acc", 0) or 0)
        if acc > 0:
            now = pygame.time.get_ticks() / 1000.0
            if now - float(getattr(self, "_score_pop_last", 0.0) or 0.0) >= 0.18:
                self._flush_score_pop()

    def _submit_leaderboard(self, victory=False):
        """v2.22.13 全球榜上报（幂等）。

        单人 TIMED / ENDLESS 均上报；TIMED 在 _record_race_result 内调用，
        ENDLESS 在死亡结算 _trigger_multiplayer_game_over 内调用，
        用 _lb_submitted 防止同一局重复提交。
        """
        if getattr(self, "_lb_submitted", False):
            return
        try:
            from config import GameMode
            if self.config.game_mode not in (GameMode.TIMED, GameMode.ENDLESS):
                return
            if getattr(self, "player2", None) is not None:
                return
            try:
                if callable(getattr(self, "is_multiplayer_active", None)) and self.is_multiplayer_active():
                    return
            except Exception:
                pass
            from rank_score import build_race_snapshot
            snap = build_race_snapshot(self, victory=bool(victory))
            if snap:
                import leaderboard
                # 仅在成功入队后锁定本局限报；快照为空或入队失败时不锁，
                # 允许后续结算入口（如 ENDLESS 死亡结算）重试，避免永久漏报。
                if leaderboard.get_manager().submit(snap, background=True):
                    self._lb_submitted = True
        except Exception:
            # 上报永远不能阻断游戏结算
            pass

    def _settle_race_auto(self):
        """倒计时耗尽：挑战失败（游戏失败结算页）

        v2.5.6：旧版把"倒计时归零"当成挑战成功（victory=True），
        甚至会跳到结局页面——语义完全错了。倒计时归零 = 失败。
        """
        if self.state != GameState.PLAYING:
            return
        self._record_race_result(victory=False)
        self._trigger_multiplayer_game_over(victory=False,
                                            title="挑战失败！时间耗尽")

    def _settle_race_manual(self):
        """玩家主动结算关卡（键盘 K / HUD 按钮）→ 挑战完成（成功结算）"""
        if self.config.game_mode != GameMode.TIMED or self.state != GameState.PLAYING:
            return
        if self.state != GameState.PLAYING:
            return
        self._record_race_result(victory=True)
        if self.session:
            try:
                self.session.end_session(victory=True)
            except Exception:
                pass
        self._trigger_multiplayer_game_over(victory=True, title="挑战完成！")

    def _trigger_multiplayer_game_over(self, victory=False, title=None):
        """触发游戏结束结算（单/双人共用）

        v2.5.6：新增 victory / title 参数——争分夺秒倒计时结束 = 失败，
        主动结算 = 完成，结局页只属于故事模式通关流程。
        """
        if self.state != GameState.PLAYING:
            return
        # v2.22.13：无尽模式死亡在此上报（争分夺秒已在 _record_race_result 上报，幂等去重）
        self._submit_leaderboard(victory=bool(victory))
        self.result_title = title
        # v2.5.6：清理蓄力预瞄状态（避免结算页仍残留预瞄线）
        try:
            for _p in self._all_players():
                if _p is not None:
                    _p._awm_saved = None
        except Exception:
            pass
        # 单人模式：正常游戏结束
        if self.session:
            # v2.2.0 争分夺秒：主动结算视为挑战完成；倒计时耗尽视为失败
            if victory:
                try:
                    self.session.end_session(victory=True)
                except Exception:
                    pass
            else:
                self.session.set_died(True)
            new_unlock_keys = self.session.finalize() or []
            for k in new_unlock_keys:
                ach_data = self.records.data["achievements"].get(k)
                if ach_data:
                    self.ach_toast_queue.append({
                        "key":k,
                        "desc": ach_data["desc"],
                        "timer":4.0
                    })
            self.session = None
        # 播放失败音乐
        self.assets.play_music("gameover")
        self.delete_saved_game()
        self.state = GameState.GAME_OVER

        # v2.5.6：争分夺秒倒计时结束 = 挑战失败 → 停留在「游戏失败」结算页，
        # 不再跳到结局页面（结局抉择只属于故事模式通关流程）
        if self.config.game_mode == GameMode.TIMED:
            pass
        elif self.horde_manager.is_timed_over():
            self._final_dialogue()

        if self.config.game_mode == GameMode.ENDLESS:
            if self.boss_kills["long"] >= 3 and self.boss_kills["xiang"] >= 3:
                self._final_dialogue()
        # 更新成就toast提示队列（此处无帧dt，用固定步长清理过期项）
        remove_list = []
        for toast in self.ach_toast_queue:
            toast["timer"] -= 0.1
            if toast["timer"] <= 0:
                remove_list.append(toast)
        for t in remove_list:
            self.ach_toast_queue.remove(t)

    def _get_all_player_targets(self):
        """获取所有存活玩家目标列表（单人模式只有本地玩家），用于怪物AI选择目标"""
        targets = []
        if self.player and self.player.alive:
            targets.append({
                "id": "player",
                "x": self.player.x, "y": self.player.y,
                "obj": self.player, "is_local": True
            })
        # v2.22.4：P3/P4 也要进目标池（旧版只到 P2）
        for _pi in range(2, 5):
            _pp = None
            try:
                _pp = self.player_of_slot(_pi)
            except Exception:
                _pp = getattr(self, "player%d" % _pi, None)
            if _pp is not None and getattr(_pp, "alive", True) and not getattr(_pp, "downed", False):
                targets.append({
                    "id": "player%d" % _pi,
                    "x": _pp.x, "y": _pp.y,
                    "obj": _pp, "is_local": False,
                })
        return targets

    def _on_player_hit_by_projectile(self, p, proj):
        """v2.2.7 PvPvE：玩家被玩家投射物命中时的反馈"""
        try:
            self.floating_texts.append(FloatingText(
                p.x, p.y - 40, f"被 {getattr(proj.owner, 'name', '对方')} 击中!", color=RED, lifetime=1.0))
            # v2.9.9：删除命中后的通用无敌帧（只保留冲刺技能词条写入）
        except Exception:
            pass

    def _damage_player_target(self, target, damage, damage_type="melee", attack_x=0, attack_y=0):
        """对玩家目标造成伤害（单人模式只有本地玩家）"""
        if target.get("obj") is not None:
            target["obj"].take_damage(damage, damage_type=damage_type, attack_x=attack_x, attack_y=attack_y)

    def _update_grapple_collision(self):
        # v2.7.1 委托给通用实现（以 player 为参数），旧名保留以兼容其它调用点。
        # 通用实现见 mix_players.PlayerRegistryMixin._update_grapple_collision_for
        return self._update_grapple_collision_for(self.player)

        # v2.2.12 直拉模式：长按未锁定钩爪不勾取路径上任何僵尸/道具，
        # 直接飞向锚点后自我拉拽（碰撞勾取整体跳过，齿轮 _update_grapple 处理到点 self_pull）
        if getattr(self.player.riot_gear, 'grapple_direct_pull', False):
            return
        """更新钩爪碰撞检测 - 敌人/道具/经验球/文本资料/宝箱全部可勾
        v2.2.5：新增自我拉拽沿途伤害 / 锁定目标直飞 / 拉敌撞击词条"""
        rg = self.player.riot_gear
        if not rg.grapple_active:
            return

        # ===== v2.2.5 自我拉拽状态：沿途伤害处理（每帧调用） =====
        if rg.grapple_state == "self_pull":
            _p = self.player
            # 死神钩爪：沿途旋转挥舞镰刀造成范围伤害（间隔 ticks）+ 旋转刀光特效
            if getattr(rg, "grapple_is_scythe", False):
                rg.grapple_swing_timer -= self.dt if hasattr(self, "dt") else 1 / 60
                if rg.grapple_swing_timer <= 0:
                    rg.grapple_swing_timer = rg.grapple_swing_interval
                    _swing_r = 85
                    for e in self.enemies:
                        if not e.alive:
                            continue
                        d = math.hypot(e.x - _p.x, e.y - _p.y)
                        if d < _swing_r + getattr(e, "size", 20):
                            e.take_damage(35)
                            self.damage_numbers.append(DamageNumber(e.x, e.y, 35, color=(210, 130, 255)))
                            # 击退
                            if hasattr(e, "knockback_x"):
                                _a = math.atan2(e.y - _p.y, e.x - _p.x)
                                e.knockback_x = math.cos(_a) * 90
                                e.knockback_y = math.sin(_a) * 90
                    # 旋转刀光特效（环绕整圆）
                    self.slash_arcs.append(SlashArc(
                        _p.x, _p.y, _p.facing_angle, _swing_r, (200, 120, 255),
                        lifetime=0.22, kind="scythe", start_radius=_swing_r * 0.6,
                        end_angle_offset=4.8))
            else:
                # 普通钩爪自我拉拽：无范围伤害，仅免伤（gear 已刷新无敌）
                pass
            return

        # ===== v2.2.5 拉敌撞击词条：被拉回敌人沿途撞击其他敌人造成伤害 =====
        if rg.grapple_state == "pulling" and rg.grapple_target is not None \
                and getattr(rg.grapple_target, "alive", False):
            _gt = rg.grapple_target
            _impact = getattr(rg, "_grapple_impact_damage", 25)
            for e2 in self.enemies:
                if e2 is _gt or not e2.alive:
                    continue
                if id(e2) in rg.grapple_pull_impact_hit:
                    continue
                if math.hypot(e2.x - _gt.x, e2.y - _gt.y) < getattr(e2, "size", 20) + getattr(_gt, "size", 20):
                    rg.grapple_pull_impact_hit.add(id(e2))
                    e2.take_damage(_impact)
                    self.damage_numbers.append(DamageNumber(e2.x, e2.y, _impact, color=ORANGE))
                    if hasattr(e2, "knockback_x"):
                        _a = math.atan2(e2.y - _gt.y, e2.x - _gt.x)
                        e2.knockback_x = math.cos(_a) * 120
                        e2.knockback_y = math.sin(_a) * 120

        if rg.grapple_state != "shooting":
            return

        head_pos = rg.grapple_head_pos
        if not head_pos:
            return

        grapple_skill = self.player.skill_tree.get_skill(SkillType.GRAPPLE_PULL)
        grapple_lvl = grapple_skill.current_level if grapple_skill else 1

        # ===== v2.2.5 锁定目标直飞：无视沿途其他可勾取物，只检测锁定目标 =====
        _locked = rg.grapple_target
        if _locked is not None and getattr(_locked, "alive", False) \
                and not getattr(_locked, "is_boss", False):
            dist = math.hypot(_locked.x - head_pos[0], _locked.y - head_pos[1])
            if dist < getattr(_locked, "size", 20) + 12:
                if hasattr(_locked, "take_damage"):
                    base_dmg = 15 + grapple_lvl * 10
                    _locked.take_damage(base_dmg)
                    self.damage_numbers.append(DamageNumber(_locked.x, _locked.y, base_dmg, color=ORANGE))
                    rg._grapple_impact_damage = base_dmg
                    # 4级以上眩晕
                    if grapple_lvl >= 4:
                        _locked.apply_buff(BuffType.STUN, duration=1.0)
                    rg.set_grapple_target(_locked)
                    rg.grapple_state = "hit"
                    rg.grapple_hit_stun_timer = rg.grapple_hit_stun_duration
                    _locked.grappled = True
                    self.floating_texts.append(FloatingText(
                        _locked.x, _locked.y - 30, "锁定直飞!", color=(200, 120, 255), lifetime=1.0
                    ))
                else:
                    # v2.2.7 锁定特殊道具：与僵尸拉回一致（钩爪线拉回，非磁吸）
                    rg.set_grapple_target(_locked)
                    rg.grapple_state = "pulling"
                    rg._pulling_timer = 0.0
                    self.floating_texts.append(FloatingText(
                        _locked.x, _locked.y - 30, "勾取道具!", color=(120, 230, 140), lifetime=1.0
                    ))
                return

        # 检测钩爪头与敌人的碰撞
        for enemy in self.enemies:
            if not enemy.alive:
                continue
            dist = math.hypot(enemy.x - head_pos[0], enemy.y - head_pos[1])
            if dist < enemy.size + 12:
                # 钩爪伤害
                base_dmg = 15 + grapple_lvl * 10
                enemy.take_damage(base_dmg)
                rg._grapple_impact_damage = base_dmg
                self.damage_numbers.append(DamageNumber(enemy.x, enemy.y, base_dmg, color=ORANGE))
                # 高等级AOE
                if grapple_lvl >= 5:
                    aoe_radius = 120
                    aoe_dmg = base_dmg * 2
                    for e2 in self.enemies:
                        if e2 is not enemy and e2.alive:
                            d2 = math.hypot(e2.x - enemy.x, e2.y - enemy.y)
                            if d2 < aoe_radius:
                                e2.take_damage(aoe_dmg)
                                self.damage_numbers.append(DamageNumber(e2.x, e2.y, aoe_dmg, color=RED))
                    # 爆炸特效
                    for _ in range(20):
                        ang = random.uniform(0, math.pi * 2)
                        spd = random.uniform(2, 6)
                        self.particles.spawn(enemy.x, enemy.y, FIRE_ORANGE, 1, (6, 12),
                                            (math.cos(ang)*spd, math.sin(ang)*spd), (0.5, 1.0))
                elif grapple_lvl >= 3:
                    aoe_radius = 60
                    aoe_dmg = int(base_dmg * 0.5)
                    for e2 in self.enemies:
                        if e2 is not enemy and e2.alive:
                            d2 = math.hypot(e2.x - enemy.x, e2.y - enemy.y)
                            if d2 < aoe_radius:
                                e2.take_damage(aoe_dmg)
                # 4级以上眩晕
                if grapple_lvl >= 4:
                    enemy.apply_buff(BuffType.STUN, duration=1.0)
                # Boss 免勾取：只能命中产生僵直/眩晕，不能拉回
                if getattr(enemy, "is_boss", False):
                    rg = self.player.riot_gear
                    rg.grapple_state = "retracting"
                    rg.grapple_hit_stun_timer = rg.grapple_hit_stun_duration * 0.5
                    rg.grapple_target = None
                    enemy.apply_buff(BuffType.STUN, duration=0.8)
                    self.floating_texts.append(FloatingText(
                        enemy.x, enemy.y - 30, "僵直!", color=YELLOW, lifetime=1.0
                    ))
                    return
                # 勾中敌人
                self.player.riot_gear.set_grapple_target(enemy)
                self.player.riot_gear.grapple_state = "hit"
                self.player.riot_gear.grapple_hit_stun_timer = self.player.riot_gear.grapple_hit_stun_duration
                enemy.grappled = True
                self.floating_texts.append(FloatingText(
                    enemy.x, enemy.y - 30, "勾中!", color=GREEN, lifetime=1.0
                ))
                return

        # 检测经验球 - 磁化拉向玩家
        for orb in self.exp_orbs:
            if not orb.alive:
                continue
            dist = math.hypot(orb.x - head_pos[0], orb.y - head_pos[1])
            if dist < orb.size + 12:
                orb.magnetized = True
                self.player.riot_gear._reset_grapple()
                return

        # 检测世界道具 - v2.2.7 与僵尸拉回一致（钩爪线拉回，非磁吸）
        for item in self.world.items:
            if not item.alive:
                continue
            dist = math.hypot(item.x - head_pos[0], item.y - head_pos[1])
            if dist < item.size + 12:
                rg.set_grapple_target(item)
                rg.grapple_state = "pulling"
                rg._pulling_timer = 0.0
                return

        # 检测文本资料
        if hasattr(self, 'text_items'):
            for ti in self.text_items:
                if not ti.alive:
                    continue
                dist = math.hypot(ti.x - head_pos[0], ti.y - head_pos[1])
                if dist < 20:
                    ti.magnetized = True
                    self.player.riot_gear._reset_grapple()
                    return

        # 检测剧情碎片
        if hasattr(self, 'story_fragment_items'):
            for si in self.story_fragment_items:
                dist = math.hypot(si["x"] - head_pos[0], si["y"] - head_pos[1])
                if dist < 20:
                    si["magnetized"] = True
                    self.player.riot_gear._reset_grapple()
                    return

        # 检测特殊道具/宝箱
        if hasattr(self, 'special_items'):
            for si in self.special_items:
                if not si.alive:
                    continue
                dist = math.hypot(si.x - head_pos[0], si.y - head_pos[1])
                if dist < getattr(si, 'size', 15) + 12:
                    si.magnetized = True
                    self.player.riot_gear._reset_grapple()
                    return

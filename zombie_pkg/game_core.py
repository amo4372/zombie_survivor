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

import error_silencer

from config import *
from assets import AssetManager, SOUND_MAP, MUSIC_MAP, MAP_MUSIC_MAP
from records import GameRecords, GameSession
from codex import MONSTER_CODEX, WEAPON_CODEX, MONSTER_CATEGORIES, WEAPON_CATEGORIES, codex_unlock_manager
from skill_tree_view import SkillTreeRenderer, skill_tree_unlock_manager
from mod_loader import (load_all_mods, trigger_hook, HOOK_GAME_START, HOOK_GAME_TICK, HOOK_ENEMY_SPAWN, HOOK_ENEMY_DEATH, HOOK_PLAYER_DAMAGE, HOOK_KEYDOWN, HOOK_RENDER_HUD, HOOK_GAME_OVER, HOOK_WAVE_COMPLETE, HOOK_TOUCH_EVENT, HOOK_PLAYER_MOVE, HOOK_PLAYER_FIRE, HOOK_SKILL_USE, HOOK_ENEMY_UPDATE, HOOK_DAMAGE_DEALT)
from logger import GameLogger
from zombie_pkg.grenade_math import flight_velocity, clamp_to_range
import updater
from dev_state import build_dev_states, DevPlayerState  # v2.5.8 开发者状态（每玩家独立面板）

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
    # ===== v2.2.5：RL 已完全移除，AI 由 ai_pkg 决策树硬编程接管 =====
    MAP_FILE = ""                # .zmap 二进制大地图（空=默认随机地图；如 rl/maps/demo.zmap）

    def __init__(self):
        # v2.9.23：独立地图编辑器导出的 .zmap 可零配置导入
        # 优先 config.json 的 "map_file"，其次 maps/active.zmap（编辑器「导出为当前地图」）
        try:
            import json as _json, os as _os
            self.MAP_FILE = ""
            if _os.path.isfile("config.json"):
                with open("config.json", encoding="utf-8") as _f:
                    self.MAP_FILE = str((_json.load(_f) or {}).get("map_file", "") or "")
            if not self.MAP_FILE and _os.path.isfile("maps/active.zmap"):
                self.MAP_FILE = "maps/active.zmap"
        except Exception:
            self.MAP_FILE = ""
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
        # v2.22.0：同屏 3/4 人时每人一套布局（键 "1".."4"，值为 {控件名: [x,y,scale,alpha]}）
        self.slot_hud_layouts = {}
        # v2.22.2：同屏多人「哪位玩家参战」由玩家自己勾选（P3/P4 可单独禁用）
        # 键 "1".."4"，缺省全开；关掉的槽位整格留空（2x2 里就是一块黑）
        self.slot_enabled = {"1": True, "2": True, "3": True, "4": True}
        # v2.22.3：同屏人数落盘。旧版房间配置/选人页把 coop_player_count 硬写死 2，
        # 于是"设了 4 人一进房间就变回 2 人"（P3/P4 永远启用不了）
        self.same_screen_players = 2

        # v2.22.4：同屏分屏「窗口布局」——玩家自己摆积木。
        #   view_layout：预设键 "auto"(2人左右/3-4人2×2) / "row"(并排)
        #                "grid"(两排两列) / "top3"(上三下一居中) / "col"(竖排)
        #                "custom"(用 view_slots 里的自由坐标)
        #   view_slots ：{"1": [x, y, w, h], ...}，按 0..1 归一化（左上角原点）
        #   view_rot   ：{"2": 180} 该玩家视口整体旋转角度（0/90/180/270），
        #                用来实现"两个人面对面各看一头"的现实摆法
        self.view_layout = "auto"
        self.view_slots = {}
        self.view_rot = {}
        # 初始保持 0：缺失/损坏配置也会进入下方迁移块并落盘为 4；load 会用文件值覆盖。
        self.hud_layout_version = 0  # v2.22.11 迁移目标=4：每槽位全屏归一化布局，与拓扑解耦
        # v2.5.7 同屏多人房间配置持久化（名字/武器/角色/阵营）：
        #   此前每次进房间配置页都要重选一遍，这里保存到 config.json
        self.mp_room_cfgs = {}  # {"1": {"name": str, "weapon": str, "char": str, "team": int}, ...}
        # v2.9.39：血条/体力条样式默认值。
        # 旧版只在 GameCore.__init__ 里补这个字段，Config 自身没有，于是
        # load() 里 self.hud_bars = data.get(...) 每次都抛 AttributeError，
        # 被 except 吞成 "[ERROR] 配置加载失败: 'Config' object has no attribute 'hud_bars'"
        # —— 该行之后的 mp_room_cfgs 读取也一并被跳过（多人房间配置等于丢失）。
        self.hud_bars = {
            "hp": {"scale": 1.0, "alpha": 255},
            "stamina": {"scale": 1.0, "alpha": 255},
        }
        # v2.0.11：配置文件统一存入 data/ 目录，并迁移旧 config.json
        from .data_io import get_base_dir, get_data_dir, migrate_legacy
        _base_root = get_base_dir()
        migrate_legacy(_base_root, "config.json")
        self.config_file = os.path.join(get_data_dir(_base_root), "config.json")
        self.load()
        # v2.22.11 布局版本升级到 4：
        # 旧 slot_hud_layouts 存的是「当前拓扑下的象限/半屏绝对坐标」，2 人与 3/4 人
        # 坐标体系不同，切拓扑即错位，且编辑器按拓扑分键保存会静默丢 P3/P4。
        # 新模型统一为「每人全屏 1280x720 归一化坐标」，运行时由游戏映射进当前视口。
        if self.hud_layout_version < 4:
            _old_ver = int(self.hud_layout_version or 0)
            if _old_ver < 3:
                # 更老的双人全屏坐标同样作废
                self.mp_p1_layout = {}
                self.p2_hud_layout = {}
            # 旧槽位绝对坐标无法可靠换算成归一化（不知道当时拓扑），一次性重置；
            # 2 人 mp_p1/p2 旧键坐标体系与左/右半屏一致，保留作为未重新保存前的兜底。
            if getattr(self, 'slot_hud_layouts', None):
                logger.info("v4 迁移：清空拓扑混用的旧分屏 HUD 槽位布局（改用全屏归一化）")
            self.slot_hud_layouts = {}
            self.hud_layout_version = 4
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
                        self.hud_layout = {k: list(v) for k, v in _hl.items() if isinstance(v, (list, tuple)) and len(v) >= 2}
                    _p1 = data.get("mp_p1_layout", {})
                    if isinstance(_p1, dict):
                        self.mp_p1_layout = {k: list(v) for k, v in _p1.items() if isinstance(v, (list, tuple)) and len(v) >= 2}
                    _p2 = data.get("p2_hud_layout", {})
                    if isinstance(_p2, dict):
                        self.p2_hud_layout = {k: list(v) for k, v in _p2.items() if isinstance(v, (list, tuple)) and len(v) >= 2}
                    # v2.22.0：同屏 3/4 人的逐槽位布局
                    _sl = data.get("slot_hud_layouts", {})
                    if isinstance(_sl, dict):
                        self.slot_hud_layouts = {}
                        for _k, _v in _sl.items():
                            if isinstance(_v, dict):
                                self.slot_hud_layouts[str(_k)] = {
                                    _kk: list(_vv) for _kk, _vv in _v.items()
                                    if isinstance(_vv, (list, tuple)) and len(_vv) >= 2}
                    _se = data.get("slot_enabled", {})
                    try:
                        self.same_screen_players = max(2, min(4, int(data.get("same_screen_players", 2) or 2)))
                    except Exception:
                        self.same_screen_players = 2
                    if isinstance(_se, dict):
                        for _k in ("1", "2", "3", "4"):
                            if _k in _se:
                                self.slot_enabled[_k] = bool(_se[_k])
                    self.hud_layout_version = data.get("hud_layout_version", 0)
                    _vl = data.get("view_layout", "auto")
                    self.view_layout = _vl if _vl in ("auto", "row", "grid", "top3",
                                                    "col", "custom") else "auto"
                    _vs = data.get("view_slots", {})
                    self.view_slots = {}
                    if isinstance(_vs, dict):
                        for _k, _v in _vs.items():
                            try:
                                if isinstance(_v, (list, tuple)) and len(_v) == 4:
                                    self.view_slots[str(_k)] = [float(_x) for _x in _v]
                            except Exception:
                                continue
                    _vr = data.get("view_rot", {})
                    self.view_rot = {}
                    if isinstance(_vr, dict):
                        for _k, _v in _vr.items():
                            try:
                                _a = int(float(_v)) % 360
                                if _a in (0, 90, 180, 270):
                                    self.view_rot[str(_k)] = _a
                            except Exception:
                                continue
                    # v2.9.39：getattr 兜底 + 结构校验，损坏的 hud_bars 不再拖垮整份配置
                    _hb = data.get("hud_bars")
                    if isinstance(_hb, dict):
                        _hb_def = {"scale": 1.0, "alpha": 255}
                        self.hud_bars = {}
                        for _bk in ("hp", "stamina"):
                            _bv = _hb.get(_bk)
                            _bv = _bv if isinstance(_bv, dict) else {}
                            try:
                                _sc = float(_bv.get("scale", _hb_def["scale"]))
                            except (TypeError, ValueError):
                                _sc = _hb_def["scale"]
                            try:
                                _al = int(_bv.get("alpha", _hb_def["alpha"]))
                            except (TypeError, ValueError):
                                _al = _hb_def["alpha"]
                            self.hud_bars[_bk] = {"scale": max(0.4, min(3.0, _sc)),
                                                  "alpha": max(0, min(255, _al))}
                    elif not isinstance(getattr(self, "hud_bars", None), dict):
                        self.hud_bars = {"hp": {"scale": 1.0, "alpha": 255},
                                         "stamina": {"scale": 1.0, "alpha": 255}}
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
            "hud_bars": getattr(self, "hud_bars", {}),
            "mp_p1_layout": self.mp_p1_layout,
            "p2_hud_layout": self.p2_hud_layout,
            "slot_hud_layouts": getattr(self, 'slot_hud_layouts', {}) or {},
            "slot_enabled": getattr(self, 'slot_enabled', {}) or {},
            "same_screen_players": int(getattr(self, 'same_screen_players', 2) or 2),
            "view_layout": getattr(self, 'view_layout', "auto") or "auto",
            "view_slots": getattr(self, 'view_slots', {}) or {},
            "view_rot": getattr(self, 'view_rot', {}) or {},
            "hud_layout_version": getattr(self, 'hud_layout_version', 2),
            "mp_room_cfgs": getattr(self, 'mp_room_cfgs', {}) or {},
        }
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"配置保存失败: {e}")

logger = GameLogger()

class GameCore:

    def __init__(self):
        self.logger = logger
        try:
            # v3.0.0：在 pygame.init 前设置音频参数，buffer 加大到 1024 减少手机爆音
            try:
                pygame.mixer.pre_init(44100, -16, 2, 1024)
            except Exception:
                pass
            pygame.init()
            pygame.mixer.init(44100, -16, 2, 1024)
            try:
                pygame.mixer.set_num_channels(32)
            except Exception:
                pass
            logger.info("Pygame初始化成功")
        except Exception as e:
            logger.log_exception(e)

        self.is_android = "ANDROID_ROOT" in os.environ or hasattr(sys, "getandroidapilevel")
        logger.info(f"平台: {'Android' if self.is_android else 'PC/Desktop'}")

        info = pygame.display.Info()
        self.native_width = info.current_w
        self.native_height = info.current_h
        logger.info(f"屏幕分辨率: {self.native_width}x{self.native_height}")

        try:
            if self.is_android:
                self.screen = pygame.display.set_mode(
                    (self.native_width, self.native_height),
                    pygame.FULLSCREEN | pygame.DOUBLEBUF
                )
                logger.info("Android全屏模式")
            else:
                self.screen = pygame.display.set_mode(
                    (BASE_WIDTH, BASE_HEIGHT),
                    pygame.RESIZABLE | pygame.DOUBLEBUF
                )
                logger.info("PC窗口模式")
        except Exception as e:
            logger.log_exception(e)
            self.screen = pygame.display.set_mode((BASE_WIDTH, BASE_HEIGHT))

        # v2.22.12 内部分辨率缩放：_display_surface 是物理分辨率的真实显示表面；
        # 游戏实际绘制到 _render_target（按画质/设备降分辨率的离屏表面），
        # flip 前由 render_scale 放大回 _display_surface。scale=1 时两者相同。
        self._display_surface = self.screen
        self._render_scale = 1.0
        self._render_target = None

        pygame.display.set_caption("丧尸幸存者 - 黑暗尸潮")
        self.clock = pygame.time.Clock()
        self.running = True

        # v2.21.0：按画质档 + 是否手机定 Surface 缓存预算，并加载预制贴图集。
        # 以前渲染层各画各的、各自无限缓存全屏 Surface，手机上一局就能吃到几百 MB
        # 后 OOM 闪退；现在所有缩放/染色结果共用一份字节预算。
        try:
            _sc.configure(quality="balanced", is_android=getattr(self, "is_android", False))
            if _sc.cache.ensure_atlas():
                logger.info("Surface 贴图集已加载 (assets/gen/surf_atlas.png)")
            else:
                logger.warning("Surface 贴图集缺失，退回运行期现画（建议重跑 tools/gen_surfaces.py）")
            logger.info(_sc.cache.describe())
        except Exception as _e:
            logger.warning(f"Surface 缓存初始化失败: {_e}")

        self.scale = 1.0
        self._update_scale()
        logger.info(f"初始缩放比例: {self.scale}")

        # 兼容 PyInstaller 打包：资源从 exe 同级目录加载（不内嵌资源模式）
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            # v2.0.9 包结构：game_core.py 位于 zombie_pkg/ 子包，上溯一级为仓库根
            base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        # v2.16.5：资源根与存档根分开。
        #  - asset_root：assets/ 所在处（PyInstaller 6 是 _internal/，5.x 是 exe 旁）
        #  - base_path ：存档/日志/数值库所在处（frozen 固定 exe 同级）
        asset_root = base_path
        try:
            import platform_utils as _platform
            if _platform.is_frozen():
                asset_root = _platform.code_root()
                base_path = _platform.data_root()
        except Exception:
            pass
        # v2.0.8：启动时先应用上次更新被占用而延迟替换的文件（字体/音频等），
        # 必须在 FontManager 加载任何字体之前执行，避免 ttf 被旧文件占用导致热更新失败
        try:
            _pending = updater.apply_pending_updates(base_path)
            if _pending > 0:
                logger.info(f"已应用 {_pending} 个延迟替换文件（上次更新被占用）")
        except Exception as e:
            logger.warning(f"应用延迟替换失败: {e}")

        FontManager.init(asset_root)

        self.config = Config()
        logger.info(f"控制模式: {self.config.control_mode.name}")

        # v2.22.12：按画质档 + 设备启用内部分辨率缩放（手机填充率优化）。
        # 必须在 LightingSystem / Renderer 创建前把 self.screen 切到离屏目标，
        # 这样缩放尺寸、光照表面、HUD 与分屏 subsurface 全部基于目标分辨率。
        try:
            self._render_scale = self._quality_internal_scale()
            self._rebuild_render_target()
            logger.info(f"内部分辨率缩放: {self._render_scale:.2f} "
                        f"({self.screen.get_width()}x{self.screen.get_height()})")
        except Exception as _rs_e:
            logger.warning(f"内部分辨率缩放初始化失败，使用原生分辨率: {_rs_e}")
            self._render_scale = 1.0
            self._render_target = None
        # 应用日志开关：默认只写游戏日志文件，不打印终端
        logger.set_enabled(self.config.enable_logging)
        logger.set_console(False)

        self.font_small = FontManager.get(14)
        self.font = FontManager.get(18)
        self.font_medium = self.font  # 别名，兼容renderer
        self.font_large = FontManager.get(24)
        self.font_title = FontManager.get(40)

        # v2.1.3 修复：实例化动态光照系统（此前仅 import 从未创建实例
        # → hasattr(game,'lighting') 恒 False → render 永不执行 → 光照完全不可见）
        try:
            from lighting import LightingSystem
            self.lighting = LightingSystem(self.scaled_width, self.scaled_height,
                                           getattr(self.config, 'graphics_quality', "balanced"),
                                           is_android=getattr(self, "is_android", False))
            logger.info(f"动态光照已启用 (quality={getattr(self.config, 'graphics_quality', 'balanced')}, "
                        f"android={getattr(self, 'is_android', False)})")
        except Exception as e:
            self.lighting = None
            logger.warning(f"动态光照初始化失败: {e}")

        self.state = GameState.MENU
        self.previous_state = None
        # v2.10.0：网络联机字段必须早于任何 __getattr__ 访问初始化
        try:
            self._net_ensure()
        except Exception:
            pass

        self.player = None
        # 观战模式
        self.world = None
        self.horde_manager = None
        self.camera = None
        self.particles = None
        self.dialogue = None

        self.rune_manager = RuneManager()  # 符文系统（修复：此前从未初始化导致不生效）
        self.enemies = []
        # v2.2.5：完全移除 RL，统一由无训练硬编程决策树 AI（ai_pkg）接管
        # 决策树 AI 恒可用（无需模型/无需训练），异常时 enemy 自动回退原生规则 AI
        self.ai_controller = None
        try:
            from ai_pkg import ZombieTreeAI
            self.ai_controller = ZombieTreeAI()
            logger.info("[AI] 决策树 AI（无训练硬编程）已接管全部僵尸")
        except Exception as e:
            self.ai_controller = None
            logger.warning(f"[AI] 决策树 AI 初始化失败，回退原生 AI: {e}")

        self.projectiles = []
        self.special_items = []  # 场景道具（武器箱/宝箱/生命/弹药等）
        self.text_items = []  # 可拾取文本资料
        # v2.7.1 修复：剧情收集物此前只在「故事模式」分支里初始化，
        # 其它模式（无尽/限时/争分夺秒）下该属性根本不存在，
        # 渲染层无条件遍历它就会抛 AttributeError（表现为刷 Boss 时报错/卡死）。
        # 这里无条件初始化，所有模式都有这个容器。
        self.story_fragment_items = []  # 地图上的剧情收集物
        self.story_pending_fragments = []
        self.story_collected_fragments = set()
        # v2.7.1 BOSS 台词字幕（非阻塞，全模式通用）
        self.subtitle_queue = []
        self.subtitle_current = None
        self.subtitle_timer = 0.0
        self.collected_texts = set()  # 已收集的文本ID
        self.current_viewing_text = None  # 当前查看的文本
        self._load_collected_texts()
        self.rune_buffs = {}  # 符文永久buff（局内）
        self.exp_orbs = []
        self.damage_numbers = []
        self._damage_merge = {}   # v2.9.13：merge_key -> [上次时间, DamageNumber]
        self.floating_texts = []
        self.slash_arcs = []  # 刀光弧斩特效（死神镰刀横扫/处决/枪械曳光）
        # v2.9.12：近战多段连斩 + 剑气统一渲染系统
        from combat_pkg import MeleeFxSystem
        self.melee_fx = MeleeFxSystem(self)
        self.sweep_rings = []  # 圆形横扫扩散环特效（死神镰刀换弹横扫）
        # v2.22.7-internal6：连锁闪电被动的瞬时电弧折线
        self.chain_bolts = []
        self._chain_resolving = False
        try:
            from entities_pkg.enemy import Enemy as _Enemy
            _Enemy.damage_hook = self._on_enemy_damage_hook
        except Exception:
            pass
        self.enemy_projectiles = []
        # v2.10.9：镜面反射光线 / 涅槃清算光环（世界层特效容器）
        self.mirror_rays = []
        self.nirvana_rings = []

        # 近战攻击状态
        self.melee_attack_active = False
        self.melee_attack_timer = 0
        self.melee_attack_duration = 0.25
        self.melee_attack_angle = 0
        self.melee_attack_range = 60
        self.melee_attack_damage = 0
        self.melee_attack_weapon = None
        self.melee_hit_enemies = set()

        # 技能相关
        self.selected_skill = SkillType.GRENADE
        self.skill_wheel = SkillWheel()
        self.weapon_wheel = WeaponWheel()
        self.skill_wheel_active = False
        self.weapon_wheel_active = False
        self.skill_selector = None
        self.skill_caster = None
        self.skill_card_selector = SkillCardSelector()
        # v2.9.8：P2 独立选卡器 —— 此前 P1/P2 共用一个 selector，
        # 两人同时升级时第二个人根本弹不出卡（也正因如此才被设计成"串行"）。
        self.skill_card_selector2 = SkillCardSelector()
        self.pending_upgrade_for = None  # 单机：当前升级的玩家
        # v2.9.11：_upgrade_pause_player 降级为**兼容字段**（"最近一个"），
        # 不再作为排他依据。真正的权威状态放在每个 player 自己身上：
        # upgrade_paused / upgrade_grace_timer / upgrade_auto_timer / skill_cards。
        # 旧代码用单个字符串表示"谁在选卡"，两人同时连升多级时必有一方
        # 被跳过、输入与渲染也只认一个 selector —— 就是"卡住干等"的根因。
        self._upgrade_pause_player = None
        self.hud_layout_feedback = None  # HUD布局保存/重置的屏幕反馈提示
        # v2.9.13：血条/体力条样式（缩放、透明度），HUD 编辑页可调
        self.hud_bars = getattr(self.config, "hud_bars", None) or {
            "hp": {"scale": 1.0, "alpha": 255},
            "stamina": {"scale": 1.0, "alpha": 255},
        }
        self.config.hud_bars = self.hud_bars
        self.skill_tree_renderer = SkillTreeRenderer()
        # 加载 mod
        try:
            self.loaded_mods = load_all_mods()
        except Exception as e:
            print(f"[Mod] 加载失败: {e}")
            self.loaded_mods = []

        # 菜单滚动
        self.menu_scroll_offset = 0
        self.settings_scroll_offset = 0
        self.tutorial_scroll_offset = 0
        self.records_scroll_offset = 0
        self.story_archive_scroll = 0
        self.is_menu_dragging = False
        self.menu_drag_start_y = 0
        self.menu_drag_start_offset = 0

        # 防爆套装动画
        self.riot_anim_timer = 0
        self.riot_anim_duration = 0.5
        self.riot_anim_state = "idle"
        self.riot_long_press_timer = 0
        self.riot_long_press_threshold = 0.5

        # 武器切换（已改为单武器模式，保留旧变量兼容）
        self.weapon_switch_cooldown = 0

        # ==== 局外选择：武器 / 角色 / 地图 ====
        self.selected_weapon = WeaponType.PISTOL      # 局外选定的武器（局内唯一）
        self.selected_weapon_level = 1                # 局外武器等级
        self.selected_character = None                # 局外选定的角色（None=默认角色）
        # v2.8.9 军械库补给（武器抽取）初始化
        try:
            self.gacha_init()
        except Exception:
            self.gacha = None

        self.selected_map_for_story = None            # 故事模式局外选定地图（None=流程）
        # 装备选择界面滚动与选中
        self.equip_weapon_scroll = 0
        self.equip_character_scroll = 0
        self.equip_hover = None

        # 钩爪相关
        self.grapple_aiming = False
        self.grapple_aim_angle = 0
        self.grapple_press_time = 0

        self.touch_events = []
        # 跨状态、跨帧持久的手指按下跟踪（防止界面切换后控件被留在按下态）
        self._active_touch_ids = set()   # 当前仍按住的手指 id（鼠标统一用 -1 表示）
        self._active_touch_pos = {}      # 每根手指最后一次已知位置，用于切换时合成 up
        self._active_touch_last = {}     # 每根手指最后一次出现任何事件的时间（用于空闲超时恢复）
        self.touch_stuck_timeout = 4.0   # 手指静默多少秒后强制释放（防事件彻底丢失卡死，可调）
        self._setup_touch_controls()

        # ===== 开发者测试模式（不公开，主菜单连点版本号+密码进入）=====
        self.dev_mode = False            # 是否已进入开发者模式
        self.dev_click_count = 0         # 主菜单版本号连点计数
        self.dev_click_timer = 0.0       # 连点窗口计时
        self.dev_input_active = False    # 密码输入框是否激活
        self.dev_input_focused = False   # 密码输入框是否聚焦（点击后接受系统输入法）
        self.dev_input_str = ""          # 已输入密码
        # v2.5.8：开发者模式多人化——每个玩家一份独立状态（独立面板/无敌/抗尸/传送目标）
        self.dev_states = build_dev_states()
        self.dev_time_scale = 1.0        # 时间倍率（局内已支持，见 run()；全局共享）
        self._DEV_PASSWORD = "dev4372"   # 开发者密码
        self.update_status_text = ""     # 主菜单提示文本
        self.update_notice = None        # 自动检查发现的新版本弹窗 (latest_version, changelog)
        # v2.2.5：点"稍后"后整个程序生命周期忽略版本更新（读 updater 全局持久标记）
        try:
            self.update_notice_dismissed = bool(updater.UPDATE_STATE.get("notice_dismissed", False))
        except Exception:
            self.update_notice_dismissed = False

        #键鼠相关【新版：Tab/R只有短按；G支持短按快放 / 长按瞄准】
        self.key_g_press_start = 0.0
        self.key_g_long_threshold = 0.4
        self.g_aim_started = False
        self.key_g_held = False
        self.mouse_angle = 0.0

        # ===== 多人模式（v2.0）=====
        self.multiplayer_mode = None      # None / "same_screen"
        self.player2 = None               # 双人模式的第二位玩家
        self.camera2 = None               # 双人模式第二摄像机
        self.equip_p2_phase = False       # 多人模式装备选择阶段（False=P1 / True=P2）
        self.selected_weapon_p1 = None
        self.selected_char_p1 = None
        self.selected_weapon_p1_level = 1
        self.selected_weapon_p2 = None
        self.selected_char_p2 = None
        self.selected_weapon_p2_level = 1
        # 同屏双人 P2 键控输入状态
        self.p2_input = {"mx": 0.0, "my": 0.0, "shoot": False, "skill": False,
                         "throw": False, "sprint": False}
        self.p2_controls = None
        # v2.9.17 玩家 AI 管理器 / 人类玩家数（1 → 单机全屏，2 → 同屏分屏）
        self.bot_manager = None
        self.human_player_count = 1
        self._p2_finger_ids = set()
        self.hud_edit_target = "P1"  # HUD布局编辑对象（双人模式 P1/P2）

        self.menu_buttons = []
        self.settings_buttons = []
        self.pause_buttons = []
        self._setup_menus()

        # 额外的UI按钮（避免每帧创建导致状态丢失）
        from ui import Button
        self.tutorial_back_btn = Button(640 - 100, 720 - 80, 200, 50, "返回", color=DARK_RED)
        # v2.22.11：图文教程页 → 可玩实操教程
        self.tutorial_play_btn = Button(640 - 190, 720 - 142, 380, 52,
                                        "▶ 开始实操教程（新手推荐）", color=(38, 122, 74))
        self.gameover_back_btn = Button(640 - 100, 720 - 150, 200, 50, "返回菜单", color=DARK_RED)
        # v2.8.0 结算页：死亡详情（查看最近伤害来源）+ 观看回放
        self.gameover_death_btn = Button(640 - 235, 720 - 218, 215, 48, "死亡详情",
                                         color=(70, 40, 40), hover_color=(110, 60, 60))

        # v2.8.2 死亡详情独立页面：退出按钮（大尺寸，触控友好）
        self.death_detail_exit_btn = Button(640 - 110, 720 - 96, 220, 56, "返回结算",
                                            color=(70, 45, 45), hover_color=(115, 70, 70))
        # v2.8.2 回放页触控控件（播放/暂停、逐帧、缩放、跟随、退出）
        self.replay_touch_btns = {
            "play":   Button(20,  640, 120, 56, "播放/暂停", color=(40, 60, 80), hover_color=(65, 95, 120)),
            "prev":   Button(150, 640,  96, 56, "上一帧", color=(40, 60, 80), hover_color=(65, 95, 120)),
            "next":   Button(254, 640,  96, 56, "下一帧", color=(40, 60, 80), hover_color=(65, 95, 120)),
            "zoom_o": Button(1160, 560, 100, 52, "放大", color=(40, 60, 80), hover_color=(65, 95, 120)),
            "zoom_i": Button(1160, 620, 100, 52, "缩小", color=(40, 60, 80), hover_color=(65, 95, 120)),
            "follow": Button(1040, 560, 110, 52, "跟随", color=(40, 60, 80), hover_color=(65, 95, 120)),
            "data":   Button(1040, 620, 110, 52, "数据", color=(40, 60, 80), hover_color=(65, 95, 120)),
            "exit":   Button(1160, 20,  100, 52, "退出", color=(80, 40, 40), hover_color=(120, 60, 60)),
            # v2.9.1：保存当前回放，之后可在主菜单回放列表里反复观看
            "save":   Button(920, 620, 110, 52, "保存", color=(40, 80, 55), hover_color=(60, 120, 80)),
        }
        # v2.9.3：分阶段开局页 + 回放列表页的按钮 —— **持久化**在主菜单同款
        # Button 对象上。此前这些页面自己算 Rect 再交给输入层 handler，
        # 结果新状态没进输入白名单时按钮全死；现在改成和主菜单完全一样的
        # 「渲染层 update + 直接处理点击」，跨帧状态（was_pressed /
        # touch_pressed）也由 Button 自己维护，不会丢。
        from ui import Button as _Btn2
        self.setup_page_btns = {
            "next": _Btn2(520, 640, 200, 56, "下一步",
                          color=(45, 110, 70), hover_color=(70, 160, 100)),
            "back": _Btn2(40, 640, 160, 56, "上一步",
                          color=(80, 80, 100), hover_color=(110, 110, 135)),
        }
        self.replay_list_btns = {}
        self.gameover_replay_btn = Button(640 + 20, 720 - 218, 215, 48, "观看回放",
                                          color=(40, 55, 80), hover_color=(60, 85, 120))

        self.story_progress = 0
        self.boss_kills = {"long": 0, "xiang": 0}
        self.ending_type = None
        self.has_vaccine = False

        self.tutorial_step = 0
        self.tutorial_texts = [
            "欢迎来到丧尸幸存者！",
            "WASD/左摇杆移动，鼠标/右摇杆瞄准，左键/射击按钮攻击",
            "击败敌人获得经验，升级选择技能",
            "防爆套装为主动技能，Tab切换选中，G释放",
            "盾牌有观察窗，受损过多会破碎",
            "钩爪为独立主动技能，升级后射程更远、可连射、命中爆炸",
            "尸潮会定期来袭，准备好面对无尽的黑暗...",
            "找到疫苗可以拯救你的朋友...",
            "祝你好运，幸存者！"
        ]

        # 资源管理器
        self.assets = AssetManager(asset_root)
        self.assets.print_status()
        # 应用配置的音量
        self.assets.set_sound_volume(self.config.sound_volume)
        self.assets.set_music_volume(self.config.music_volume)

        # v2.0.11：存档路径统一 data/ 专门文件夹（旧平铺存档自动迁移）
        from .data_io import get_data_dir, migrate_legacy
        _data_dir = get_data_dir(base_path)
        migrate_legacy(base_path, "savegame.zss")
        migrate_legacy(base_path, "savegame.json")
        self.savegame_path = os.path.join(_data_dir, "savegame.zss")
        self.savegame_json_path = os.path.join(_data_dir, "savegame.json")
        # v2.21.0：多模式分槽存档（data/savegames/<mode>.zsv）。
        # 旧的两个单文件保留为「导入/迁移」来源，不再作为主存储。
        try:
            from .save_slots import SaveStore
            _import_dirs = []
            for _d in ("/sdcard/Download", "/sdcard/Download/ZombieSurvivorSaves",
                       os.path.expanduser("~/Downloads")):
                try:
                    if os.path.isdir(_d):
                        _import_dirs.append(_d)
                except Exception:
                    pass
            self.save_store = SaveStore(os.path.join(_data_dir, "savegames"))
            self.save_store.import_dirs = _import_dirs
            logger.info("存档目录: %s（已有 %d 个槽）"
                        % (self.save_store.root, len(self.save_store.list())))
        except Exception as _e:
            self.save_store = None
            logger.warning(f"存档槽初始化失败: {_e}")

        # 全局记录系统
        self.records = GameRecords(base_path)
        # v2.22.13：首次进入强制设置昵称（全球排行榜署名，避免全是“幸存者”）
        try:
            import rank_score as _rs
            self.nickname_prompt = not _rs.has_player_name(self)
        except Exception:
            self.nickname_prompt = False
        self.nickname_draft = ""
        self.nickname_focus = True
        self._nick_ime_started = False
        self._nick_error = False
        # v2.22.13：Boss 出场横幅去重 + 红暗角缓存
        self._boss_intro_seen = set()
        self._boss_intro_name = None
        self._boss_intro_until = 0
        self._pressure_vig_cache = {}
        # 首张故事地图默认解锁（供局外直接选图）
        try:
            if not self.records.is_map_unlocked(MapType.SCHOOL.name):
                self.records.unlock_map(MapType.SCHOOL.name)
        except Exception:
            pass
        self.session = None

        #成就页面滚动
        self.ach_scroll_offset = 0
        self._ach_touch_last_y = None
        #成就解锁toast队列
        self.ach_toast_queue = []
        # v2.0.11 资源完整性自愈请求标记（后台校验置位，主循环消费）
        # 实时成就检查节流计时器
        self._ach_check_timer = 0.0
        #成就返回按钮
        self.ach_back_btn = Button(640 -100, 720 -80, 200,50,"返回菜单",color=DARK_RED)

        self.renderer = Renderer(self.screen, self)
        logger.info("游戏初始化完成")

        # ================================================================
        # v2.5.8 开发者模式多人化 —— 兼容属性 + 辅助方法
        # ================================================================
        # 旧字段（dev_god / dev_panel_open / dev_buttons）保留为 P1 的别名，
        # 保证旧代码与旧存档行为不变，同时新增 P2~P4 独立面板。
        self._dev_button_owner = 1      # dev_buttons 当前指向的玩家序号

    # ---------- 开发者状态：兼容属性（P1 别名）----------
    @property
    def dev_god(self):
        """P1 无敌开关（v2.5.8：转发到 dev_states[1].god）"""
        st = getattr(self, "dev_states", {}).get(1)
        return bool(st.god) if st else False

    @dev_god.setter
    def dev_god(self, value):
        st = getattr(self, "dev_states", {}).get(1)
        if st is not None:
            st.god = bool(value)
            st.apply_to(getattr(self, "player", None))

    @property
    def dev_panel_open(self):
        """P1 调试面板开关（v2.5.8：转发到 dev_states[1].panel_open）"""
        st = getattr(self, "dev_states", {}).get(1)
        return bool(st.panel_open) if st else False

    @dev_panel_open.setter
    def dev_panel_open(self, value):
        st = getattr(self, "dev_states", {}).get(1)
        if st is not None:
            st.panel_open = bool(value)

    @property
    def dev_buttons(self):
        """P1 面板按钮（v2.5.8：转发到 dev_states[1].buttons）"""
        st = getattr(self, "dev_states", {}).get(1)
        return st.buttons if st else []

    @dev_buttons.setter
    def dev_buttons(self, value):
        st = getattr(self, "dev_states", {}).get(1)
        if st is not None:
            st.buttons = value

    # ---------- 开发者状态：查询 ----------
    def _dev_state(self, index=1):
        """取某玩家（1~4）的开发者状态；越界回退 P1"""
        try:
            index = int(index)
        except Exception:
            index = 1
        states = getattr(self, "dev_states", None) or {}
        if index not in states:
            index = 1
        return states[index]

    def _dev_player_entity(self, index=1):
        """取某玩家序号（1~4）对应的玩家实体（不存在返回 None）"""
        try:
            index = int(index)
        except Exception:
            index = 1
        # v2.22.8：统一走 player_of_slot（同屏/联机/机器人槽位的规范解析），
        # 旧实现只 getattr player/player2..，遇到槽位重排或联机远端玩家会取空。
        try:
            _p = self.player_of_slot(index)
            if _p is not None:
                return _p
        except Exception:
            pass
        return getattr(self, "player" if index == 1 else f"player{index}", None)

    def _dev_player_indices(self):
        """当前真实存在的玩家序号列表（P1~P4）"""
        out = []
        for i in (1, 2, 3, 4):
            p = self._dev_player_entity(i)
            if p is not None:
                out.append(i)
        return out

    def _dev_tp_targets(self, index=1):
        """可传送的目标玩家序号（排除自己）"""
        return [i for i in self._dev_player_indices() if i != int(index or 1)]

    # 开发者面板布局常量（渲染与点击检测共用，保证位置一致）
    DEV_PANEL_TOP = 52
    DEV_PANEL_BTN_W = 150
    DEV_PANEL_BTN_H = 36
    DEV_PANEL_GAP = 6

    def _dev_viewport_rect(self, index=1):
        """该玩家所在视口矩形（分屏时是各自那格，单人时全屏）

        v2.22.8 修复：旧实现按「存在玩家数等宽切竖条」，但真实分屏
        （draw_multiplayer.build_split_viewports / player_view_rect）在 3/4 人时
        是 2x2 网格，且支持自定义布局与旋转，导致 P3/P4 面板被放到错误的竖条里、
        甚至超出自己的视口。这里直接复用 player_view_rect，保证面板与该玩家
        实际画面、触控坐标系完全一致。
        """
        try:
            sw = int(self.scaled_width)
            sh = int(self.scaled_height)
        except Exception:
            return pygame.Rect(0, 0, 800, 600)
        idx = int(index or 1)
        idxs = self._dev_player_indices()
        if idx not in idxs or len(idxs) <= 1:
            return pygame.Rect(0, 0, sw, sh)
        try:
            _r = self.player_view_rect(idx)
            if _r and len(_r) == 4 and int(_r[2]) > 1 and int(_r[3]) > 1:
                return pygame.Rect(int(_r[0]), int(_r[1]), int(_r[2]), int(_r[3]))
        except Exception:
            pass
        # 兜底：旧的等宽竖条（player_view_rect 不可用时）
        k = idxs.index(idx)
        half = sw // len(idxs)
        return pygame.Rect(k * half, 0, half, sh)

    def _dev_local_slots(self):
        """拥有本机分屏视口、可显示 DEV 芯片的槽位。

        同屏多人 = 各人类槽位（跳过空槽/AI 机器人，AI 不占视口）；
        联机模式本机只有 P1 视口，远端玩家不画芯片，避免多个芯片叠在同一格。
        """
        out = []
        try:
            n = int(self.local_human_count())
        except Exception:
            n = 1
        n = max(1, min(4, n))
        for i in range(1, n + 1):
            p = self._dev_player_entity(i)
            if p is None or getattr(p, "is_bot", False):
                continue
            out.append(i)
        if not out and self._dev_player_entity(1) is not None:
            out = [1]
        return out

    def _dev_sync_states(self):
        """把所有玩家状态同步到实体（开局/换人后调用）"""
        for i in (1, 2, 3, 4):
            st = getattr(self, "dev_states", {}).get(i)
            if st is not None:
                st.apply_to(self._dev_player_entity(i))

    def _dev_reset_states(self):
        """重置全部开发者状态（开局时调用）"""
        for st in (getattr(self, "dev_states", None) or {}).values():
            try:
                st.reset()
            except Exception:
                pass
        self.dev_time_scale = 1.0

    def _dev_teleport_to(self, index=1, target_index=0):
        """把 index 号玩家传送到 target_index 号玩家身边。

        返回 (是否成功, 说明文本)。PvP 调试最常用：
        传送到敌对玩家旁边观察对局 / 抢点。
        """
        idx = int(index or 1)
        tgt = int(target_index or 0)
        if not tgt:
            return False, "未选择传送目标"
        src = self._dev_player_entity(idx)
        dst = self._dev_player_entity(tgt)
        if src is None:
            return False, "目标玩家不存在"
        if dst is None:
            return False, f"P{tgt} 不存在"
        try:
            src.x = dst.x + 60
            src.y = dst.y + 40
            cam = getattr(self, "camera" if idx == 1 else f"camera{idx}", None)
            if cam is not None and hasattr(cam, "update"):
                try:
                    cam.update(0.016, src.x, src.y)
                except TypeError:
                    pass
            self._dev_sync_states()
            return True, f"P{idx} → P{tgt}"
        except Exception as e:
            return False, f"传送失败: {e}"

    def _dev_kill_hostile_players(self, index=1):
        """PvP 调试：秒杀所有敌对阵营玩家，返回击杀数量"""
        idx = int(index or 1)
        src = self._dev_player_entity(idx)
        if src is None:
            return 0
        pvp = bool(getattr(self.config, "pvp_enabled", False))
        my_team = getattr(src, "team_id", 0)
        killed = 0
        for i in self._dev_player_indices():
            if i == idx:
                continue
            p = self._dev_player_entity(i)
            if p is None or not getattr(p, "alive", True):
                continue
            if pvp and getattr(p, "team_id", 0) == my_team:
                continue  # 同阵营不杀
            try:
                p.hp = 0
                p.alive = False
                killed += 1
            except Exception:
                continue
        return killed

    def save_ai_stats(self):
        """导出 RL 遥测数据到 data/ai_stats.json（开发者分析用）"""
        try:
            # v2.2.4 决策树 AI 遥测（无训练硬编程，统计决策分布）
            _ai = getattr(self, "ai_controller", None)
            if _ai is not None and getattr(_ai, "ready", False):
                import os as _os
                _d = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "data")
                _os.makedirs(_d, exist_ok=True)
                try:
                    _ai.save_stats(_os.path.join(_d, "ai_stats.json"))
                except Exception:
                    pass
                return True
        except Exception:
            pass
        return False

    def _quality_internal_scale(self, quality=None):
        """画质档对应的内部渲染分辨率比例（v2.22.12 手机填充率优化）。

        PC 性能足够，统一 1.0 保持清晰；安卓按档降采样：
          性能 0.70（约省 51% 像素）/ 均衡 0.85（约省 28%）/ 质量 1.0 原生清晰。
        可用环境变量 ZOMBIE_RENDER_SCALE=0.75 强制覆盖（无头测试/真机调试）。
        """
        q = quality or getattr(getattr(self, "config", None), "graphics_quality", "balanced")
        env = os.environ.get("ZOMBIE_RENDER_SCALE")
        if env:
            try:
                return max(0.5, min(1.0, float(env)))
            except Exception:
                pass
        if not getattr(self, "is_android", False):
            return 1.0
        return {"performance": 0.70, "balanced": 0.85, "quality": 1.0}.get(q, 0.85)

    def _rebuild_render_target(self):
        """按当前 _render_scale 重建离屏渲染目标，并把所有绘制/坐标引用切过去。

        物理窗口尺寸不变（仅画质档变化或窗口 resize 后调用）。scale=1 时直接
        使用真实显示表面，关闭缩放层（恒等透传）。
        """
        import render_scale as _rscale
        real = getattr(self, "_display_surface", None)
        if real is None:
            real = pygame.display.get_surface()
            self._display_surface = real
        rw, rh = real.get_size()
        scale = float(getattr(self, "_render_scale", 1.0) or 1.0)
        scale = max(0.5, min(1.0, scale))
        tw = max(2, int(round(rw * scale)))
        th = max(2, int(round(rh * scale)))

        if (tw, th) == (rw, rh):
            target = real
            self._render_target = None
            self._render_scale = 1.0
        else:
            # 不透明 32 位表面（与真实 display 一致），convert 后 blit 更快
            target = pygame.Surface((tw, th)).convert()
            self._render_target = target
            self._render_scale = scale

        self.screen = target
        try:
            if getattr(self, "renderer", None) is not None:
                self.renderer.screen = target
        except Exception:
            pass

        _q = getattr(getattr(self, "config", None), "graphics_quality", "balanced")
        _rscale.configure(real, self._render_target, smooth=(_q != "performance"))

        # 缩放/视口/光照表面都基于新目标尺寸重算
        try:
            self._update_scale()
        except Exception:
            pass
        try:
            self._sync_camera_viewports()
        except Exception:
            pass
        try:
            if getattr(self, "lighting", None) is not None:
                self.lighting.resize(tw, th)
        except Exception:
            pass
        try:
            import surf_cache as _sc
            _sc.trim("render_scale", drop_overlays=True)
        except Exception:
            pass
        return target

    def _update_scale(self):
        sw = self.screen.get_width()
        sh = self.screen.get_height()
        self.scale = min(sw / BASE_WIDTH, sh / BASE_HEIGHT)
        # v2.5.6：窗口被拉到 0 尺寸（最小化）时 scale 会变成 0 → 后续除法/绘制异常
        if not (self.scale > 0):
            self.scale = 0.01
        self.scaled_width = sw
        self.scaled_height = sh
        # v2.5.6：内容区（16:9 画布）尺寸 + 黑边偏移
        # 世界始终绘制在 [0, content_w) x [0, content_h)，HUD 也要对齐到这里，
        # 否则窗口不是 16:9 时 HUD 会与画面错位（缩放/放大窗口后渲染错乱）。
        self.content_w = BASE_WIDTH * self.scale
        self.content_h = BASE_HEIGHT * self.scale
        self.content_ox = int((sw - self.content_w) / 2)
        self.content_oy = int((sh - self.content_h) / 2)
        logger.debug(f"缩放更新: scale={self.scale:.3f}, {sw}x{sh}, 内容区={self.content_w:.0f}x{self.content_h:.0f}")

    def _apply_resize(self, w, h):
        """v2.5.6 处理窗口缩放：钳制最小尺寸 + 重建显示表面 + 重算缩放

        旧版直接 set_mode(event.w, event.h)：窗口最小化时 (0,0) 会让 pygame 抛异常，
        极小窗口下 scale→0 也会导致渲染异常。这里统一做保护。
        """
        try:
            w = int(w)
            h = int(h)
        except Exception:
            return False
        if w <= 0 or h <= 0:
            return False   # 最小化/非法尺寸：忽略（保持上一帧画面）
        w = max(MIN_WINDOW_WIDTH, w)
        h = max(MIN_WINDOW_HEIGHT, h)
        # v2.20.2：安卓全屏下绝不能带 RESIZABLE（会退化成可缩放窗口，
        # 导航栏收起后系统给的新尺寸就变成"多出来一条黑边"）；直接按全屏重建。
        _flags = (pygame.FULLSCREEN | pygame.DOUBLEBUF) if getattr(self, "is_android", False) \
            else (pygame.RESIZABLE | pygame.DOUBLEBUF)
        try:
            self.screen = pygame.display.set_mode((w, h), _flags)
        except Exception as e:
            logger.warning(f"窗口调整失败({w}x{h}): {e}")
            return False
        # v2.22.12：set_mode 重建了真实显示表面，必须同步更新 _display_surface，
        # 并按当前内部分辨率重建离屏目标（内部会把新表面交给 renderer、重算
        # scale/视口/光照尺寸）。旧版只换 self.screen，renderer 仍持有旧表面，
        # 某些平台/全屏切换下会画在失效表面上（画面卡住/范围圈错位）。
        self._display_surface = self.screen
        try:
            self._rebuild_render_target()
        except Exception as _re:
            logger.warning(f"缩放目标重建失败，退回直接显示: {_re}")
            try:
                if getattr(self, 'renderer', None) is not None:
                    self.renderer.screen = self.screen
                self._update_scale()
                self._sync_camera_viewports()
            except Exception:
                pass
        try:
            _sc.trim("window_resize", drop_overlays=True)
        except Exception:
            pass
        logger.info(f"窗口调整: {w}x{h} (缩放 {self.scale:.3f}, 内部分辨率 {self._render_scale:.2f})")
        return True

    def _sync_camera_viewports(self):
        """v2.5.6 摄像机视口跟随实际窗口/分屏视口

        世界按窗口铺满（可视世界区域 = 窗口尺寸 / scale），
        而摄像机原本按固定 1280x720（或 640x720 分屏）居中玩家，
        窗口比例一变玩家就会偏离中心、画面观感错乱。
        这里把摄像机视口改成真实可视区域，保证任意窗口尺寸下玩家都居中。
        """
        try:
            _sc = max(0.01, float(self.scale))
            # v2.22.0：同屏多人一律按「每个槽位自己的视口矩形」算视口宽高
            # （2 人=左右半屏全高，3-4 人=2x2 象限），不再只有"按人数切宽度"这一种
            if (self.is_multiplayer_active()
                    and getattr(self, 'multiplayer_mode', '') == 'same_screen'):
                self.sync_local_viewports()
                return
            _vw = self.scaled_width / _sc
            _vh = self.scaled_height / _sc
            for _cam in (getattr(self, 'camera', None), getattr(self, 'camera2', None),
                         getattr(self, 'camera3', None), getattr(self, 'camera4', None)):
                if _cam is not None:
                    _cam.width = _vw
                    _cam.height = _vh
        except Exception:
            pass

    def _apply_character_bonuses2(self):
        """应用玩家2及 N 人（player3/player4）的局外角色加成（v2.5.5 支持 N 人角色效果）"""
        for _idx, _attr, _sel in ((2, 'player2', 'selected_character2'),
                                  (3, 'player3', 'selected_character3'),
                                  (4, 'player4', 'selected_character4')):
            _pp = getattr(self, _attr, None)
            _sc = getattr(self, _sel, None)
            if not _pp:
                continue
            if _sc:
                try:
                    from gamedata.models import apply_character
                    apply_character(_pp, _sc, self.records.get_character_level(_sc))
                    _pp.char_name = _sc
                except Exception:
                    pass

    def is_multiplayer_active(self):
        """场上是否存在"多个人类玩家"（含联机的远端玩家）"""
        return bool(self.player2 is not None)

    def uses_split_screen(self):
        """是否走同屏双人分屏渲染（联机不算）。

        v2.10.4：联机主机也会为远端玩家创建 player2/player3…，
        旧版渲染层只看 `is_multiplayer_active()` 就切分屏 ——
        结果电脑端当房主时被画成同屏双人左右分屏，而 P2 的触控控件
        （p2_controls）只有同屏模式才创建，于是渲染直接
        `TypeError: 'NoneType' object is not subscriptable` 崩掉。
        联机永远是"一台设备一个人"的整屏视角。
        """
        return bool(self.player2 is not None) and \
            getattr(self, "multiplayer_mode", None) != "net"

    # ---------- v2.9.11 升级会话：P1/P2 完全独立 ----------
    def selector_for(self, tag):
        """每个玩家一个技能卡选择器（P2 用 selector2，不再和 P1 抢同一个）

        v2.10.7：联机玩家用 "N<pid>" 标签，各自缓存一个 selector ——
        旧版联机复用 P1 的 selector，远端玩家的选卡会导致主机自己的面板被 hide。
        """
        _tag = str(tag or "")
        if _tag.startswith("N"):
            try:
                _pid = int(_tag[1:])
            except Exception:
                _pid = 0
            _d = getattr(self, '_net_selectors', None)
            if _d is None:
                _d = self._net_selectors = {}
            _sel = _d.get(_pid)
            if _sel is None:
                try:
                    from ui_pkg.skills_ui import SkillCardSelector
                    _sel = SkillCardSelector()
                except Exception:
                    _sel = None
                _d[_pid] = _sel
            if _sel is not None:
                return _sel
            return self.skill_card_selector
        if tag == "P2":
            _s2 = getattr(self, 'skill_card_selector2', None)
            if _s2 is not None:
                return _s2
        # v2.22.6：P3/P4（以及更多本地槽位）各自独立的选卡器，
        # 旧版全部回退到 P1 的 selector，导致四人模式选卡互相覆盖/不弹出。
        if str(tag or "") in ("P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10"):
            _d = getattr(self, '_slot_selectors', None)
            if _d is None:
                _d = self._slot_selectors = {}
            _sel = _d.get(tag)
            if _sel is None:
                try:
                    from ui_pkg.skills_ui import SkillCardSelector
                    _sel = SkillCardSelector()
                except Exception:
                    _sel = None
                _d[tag] = _sel
            if _sel is not None:
                return _sel
        return self.skill_card_selector

    def player_for_tag(self, tag):
        # v2.10.7：联机标签 "N<pid>" → 主机上的那个真实 Player
        _tag = str(tag or "")
        if _tag.startswith("N"):
            try:
                _pid = int(_tag[1:])
            except Exception:
                _pid = 0
            _pm = getattr(self, "net_player_map", None) or {}
            if _pid in _pm:
                return _pm[_pid]
            if _pid == getattr(self, "net_you", 0):
                return getattr(self, "player", None)
            return None
        # v2.9.17：支持 P1..P10（AI 玩家也走同一套升级/注册表）
        try:
            _i = int(str(tag).lstrip('P')) - 1
            if 0 <= _i < len(self.PLAYER_ATTRS):
                return getattr(self, self.PLAYER_ATTRS[_i], None)
        except Exception:
            pass
        return self.player

    def tag_for_player(self, player):
        if player is None:
            return "P1"
        for _i, _a in enumerate(self.PLAYER_ATTRS):
            if player is getattr(self, _a, None):
                return "P%d" % (_i + 1)
        return "P1"

    def active_upgrade_tags(self):
        """当前正在选卡的玩家列表（含 AI 玩家，P1..P10）"""
        _out = []
        for _i in range(len(self.PLAYER_ATTRS)):
            _t = "P%d" % (_i + 1)
            _p = self.player_for_tag(_t)
            if (_p is not None and getattr(_p, 'upgrade_paused', False)
                    and (getattr(_p, 'pending_level_up', False)
                         or getattr(_p, 'skill_cards', None))):
                _out.append(_t)
        return _out

    def upgrade_region_for(self, tag):
        """该玩家选卡面板区域（物理像素），触控事件按此过滤，互不串台。

        v2.22.6：同屏多人时直接取该槽位的实际视口矩形 player_view_rect()，
        天然跟随并排 4 个 / 2x2 / 上 3 下 1 / 自定义积木布局与 90° 旋转；
        非多人模式保持旧的左右半屏逻辑。
        """
        import pygame
        _sw = getattr(self, 'scaled_width', 1280)
        _sh = getattr(self, 'scaled_height', 720)
        try:
            _idx = int(str(tag).lstrip("P"))
        except Exception:
            _idx = 1
        _same = getattr(self, "multiplayer_mode", None) == "same_screen"
        try:
            _n = int(self.local_human_count() or 1)
        except Exception:
            _n = 1
        if _same and 2 <= _n <= 4 and 1 <= _idx <= _n:
            try:
                _r = self.player_view_rect(_idx)
                _pad = max(4, int(round(6.0 * float(getattr(self, "scale", 1.0) or 1.0))))
                _x = int(_r[0]) + _pad
                _y = int(_r[1]) + _pad
                _w = max(1, int(_r[2]) - _pad * 2)
                _h = max(1, int(_r[3]) - _pad * 2)
                return pygame.Rect(_x, _y, _w, _h)
            except Exception:
                pass
        _half = max(320, _sw // 2)
        return pygame.Rect(0 if _idx == 1 else _sw - _half, 0, _half, _sh)

    def slot_selector_metrics(self, tag):
        """返回某槽位选卡器的 (几何缩放, 正文字体, 大标题字体)。

        绘制与输入命中必须共用同一套度量，否则小格子里按钮位置对不上。
        满高视口（单机/双人左右分屏）沿用全局 scale 与 18/24 字号，保持旧观感；
        3/4 人网格或自定义小格按视口高度等比缩小，避免内容溢出。
        """
        try:
            from ui_pkg.base import FontManager
        except Exception:
            FontManager = None
        region = self.upgrade_region_for(tag)
        rw = max(1, int(region.width))
        rh = max(1, int(region.height))
        base = float(getattr(self, "scale", 1.0) or 1.0)
        if base <= 0:
            base = 1.0
        # 满高时 rh/720 与 base 一致；格子被对半切时高度比例才是约束
        geo = min(base, rh / 720.0)
        geo = max(0.45, min(1.6, geo))
        if geo >= 0.999:
            body = getattr(self, "font", None)
            large = getattr(self, "font_large", None)
            if body is None and FontManager is not None:
                body = FontManager.get(18)
            if large is None and FontManager is not None:
                large = FontManager.get(24)
            return geo, body, large
        if FontManager is not None:
            body = FontManager.get(max(10, int(round(18 * geo))))
            large = FontManager.get(max(12, int(round(24 * geo))))
        else:
            body = getattr(self, "font", None)
            large = getattr(self, "font_large", None)
        return geo, body, large

    def _finish_upgrade_session(self, player, tag):
        """结束某一玩家的升级会话（只清它自己，绝不碰另一个玩家）"""
        if player is not None:
            player.upgrade_paused = False
            player.upgrade_grace_timer = 0.0
            player.upgrade_auto_timer = 0.0
            player.pending_level_up = False
            player.pending_levels = 0
            player.skill_cards = []
        try:
            self.selector_for(tag).hide()
        except Exception:
            pass
        if getattr(self, 'pending_upgrade_for', None) == tag:
            self.pending_upgrade_for = None
        if getattr(self, '_upgrade_pause_player', None) == tag:
            self._upgrade_pause_player = None

    # ==================== v2.5.6 升级选卡保护（防卡界面无限无敌）====================
    UPGRADE_GRACE_TIME = 2.0      # 选卡开始后的免伤+脱锁保护时长（秒）
    UPGRADE_AUTO_PICK_TIME = 10.0  # 选卡超时自动选卡（秒），防止无限等待


    def _trigger_pvp_scan(self, auto=False):
        """v2.9.31 已废弃：旧的自动/按键脉冲扫描由主动技能「战术扫描」取代。
        保留空实现仅为兼容旧测试与外部调用，恒返回 False。"""
        return False

    def _player_is_protected(self, player):
        """玩家当前是否处于「受保护」状态（怪物不锁定、伤害免疫）

        v2.5.6：倒地 = 永久保护（等待救援）；升级选卡 = 仅前 UPGRADE_GRACE_TIME 秒保护，
        之后重新会被怪物锁定并受到伤害，杜绝"卡在升级界面刷无敌"的玩法。
        """
        if player is None:
            return False
        if getattr(player, 'downed', False):
            return True
        if getattr(player, 'upgrade_paused', False) and getattr(player, 'upgrade_grace_timer', 0) > 0:
            return True
        return False

    def _get_p2_local_input(self):
        """同屏双人：P2 键控输入（方向键+J/K/L）"""
        keys = pygame.key.get_pressed()
        mx = (1 if keys[pygame.K_RIGHT] else 0) - (1 if keys[pygame.K_LEFT] else 0)
        my = (1 if keys[pygame.K_DOWN] else 0) - (1 if keys[pygame.K_UP] else 0)
        shoot = bool(keys[pygame.K_j] or keys[pygame.K_k])
        skill = bool(keys[pygame.K_u])
        throw = bool(keys[pygame.K_o])
        sprint = bool(keys[pygame.K_LSHIFT])
        return mx, my, shoot, skill, throw, sprint

    def _reset_hazard_zones(self):
        """v2.9.42：清空所有"地面持续效果"与在场投射物。

        这些域对象（辐射/火墙/毒雾/霜冻/烟雾/爆炸特效/在飞导弹）都是按
        "这一局"存在的，但历史上从来没人重置过 —— 上一局核弹炸出来的辐射区
        （timer 20s）会跨局保留，于是新局开局站在出生点就在掉血；火墙、
        冰罐的霜冻、烟雾遮蔽同样会残留。
        """
        for _attr in ("radiation_zones", "fire_zones", "smoke_zones",
                      "frost_zones", "poison_zones", "blast_fx",
                      "missiles", "grenades", "grenades_in_flight"):
            try:
                setattr(self, _attr, [])
            except Exception:
                pass
        for _attr in ("missile_broadcast", "airstrike_pending", "strike_warning"):
            try:
                if hasattr(self, _attr):
                    setattr(self, _attr, None)
            except Exception:
                pass
        # v2.20.1：跨局清理补齐（上一版仍有几处"按局存在"的容器没清）——
        #   * 黑洞 / 引力小球：这俩是**懒创建**的，上一局没飞完的黑洞会原样
        #     留到下一局（开局就站在一个吸人的洞里）；
        #   * 地面可拾取物（special_items / text_items）与剧情碎片：换局后
        #     旧道具还躺在原地，能白拿上一局的箱子；
        #   * 字幕队列 / 涅槃残响光圈 / 符文临时词条：文本与特效残留。
        for _attr in ("gravity_orbs", "black_holes", "special_items", "text_items",
                      "story_fragment_items", "subtitle_queue", "nirvana_rings",
                      "trail_fx", "impact_fx", "charge_fx", "explosion_fx",
                      "shockwaves", "parked_vehicles"):
            try:
                setattr(self, _attr, [])
            except Exception:
                pass
        for _attr in ("rune_buffs", "dog_pings", "boss_hazards"):
            try:
                if isinstance(getattr(self, _attr, None), (dict, list)):
                    setattr(self, _attr, {} if isinstance(getattr(self, _attr), dict) else [])
            except Exception:
                pass
        for _attr in ("current_viewing_text", "pending_subtitle", "boss_intro_text"):
            try:
                if hasattr(self, _attr):
                    setattr(self, _attr, None)
            except Exception:
                pass
        # v2.15.3：一并清掉「召唤物 / 技能实体 / 扫描与制导状态」——
        # 旧版只清地面域，超重型机炮、医疗舱、壁垒圆弧、游隼蜂群、援军、
        # 在飞巡航弹与导弹视角都会带进下一局，表现为"上把的机炮又出现了"。
        try:
            self._clear_summoned_objects()
        except Exception:
            pass

    def _clear_summoned_objects(self):
        """v2.15.3：清空所有按「局」存在的召唤物与技能实体"""
        for _attr in ("turrets", "medic_pods", "arc_barriers", "drone_swarm",
                      "support_units", "support_targets", "mirror_rays",
                      "scan_rings", "slash_arcs", "sweep_rings",
                      "falsegod_minions", "hover_drones"):
            try:
                setattr(self, _attr, [])
            except Exception:
                pass
        # v2.19.4：巡航弹按发射者分槽，换局时连槽表一起清
        try:
            self._missile_map().clear()
        except Exception:
            pass
        for _attr in ("guided_rocket", "missile_view", "airstrike_pending",
                      "strike_warning"):
            try:
                if hasattr(self, _attr):
                    setattr(self, _attr, None)
            except Exception:
                pass
        # 扫描/声呐：按施法者隔离的字典整体清空
        try:
            self._scan_states().clear()
            self.scan_targets = []
            self.scan_player_marks = []
            self.scan_mini_marks = []
            self.scan_reveal_timer = 0.0
            self.scan_reveal_radius = 0.0
        except Exception:
            pass
        # 施法状态（持续施法）
        try:
            for _pl in self.registered_players():
                try:
                    _pl.channeling_skill = None
                    _pl.channeling_cd = 0.0
                except Exception:
                    pass
        except Exception:
            pass

    def start_game(self):
        logger.info("开始新游戏")
        # v2.21.0：新开一局先把上一局堆下的缩放缓存/全屏遮罩收掉（跨局不清是
        # 内存只涨不降的另一半原因），再按当前画质重新配置预算。
        try:
            _sc.trim("new_game", drop_overlays=True)
            _sc.configure(quality=getattr(self.config, "graphics_quality", "balanced"),
                          is_android=getattr(self, "is_android", False))
            logger.info("Surface 缓存已重置: " + _sc.cache.describe())
        except Exception:
            pass
        # v2.9.20 **跨局残留根治**：BotManager 把 AI 注册到 player2..player10，
        # 但 start_game 只重建了 player/player2、只在部分分支把 player3/4 置 None。
        # 于是「开了多 AI 玩一局 → 禁用 AI 再开一局」，上局的 AI 尸体仍挂在
        # P5..P10 槽位，registered_players() 会把它们当活人渲染 / 计入胜负 /
        # 参与伤害与救援。开局统一清空全部非 P1/P2 槽位与摄像机。
        try:
            for _i in range(3, 11):
                setattr(self, "player%d" % _i, None)
                setattr(self, "camera%d" % _i, None)
            self.frost_zones = []
            self.frost_cans = []
            _bm = getattr(self, 'bot_manager', None)
            if _bm is not None:
                _bm.clear()
        except Exception:
            pass
        # v2.5.8：开发者状态随新局重置（每玩家独立面板/无敌/抗尸/传送目标）
        try:
            self._dev_reset_states()
        except Exception:
            pass
        # v2.16.0：战场短事件随新局清空（避免上一把的事件/修正带进下一把）
        try:
            self._init_world_events()
        except Exception:
            pass
        # v2.16.0：本局计时（战斗 AI 的"开局多少秒"判断统一用它，而不是不存在的 game_time）
        self.play_time = 0.0
        # v3.0.1：每局重置"整场一次"的结算标志。Game 实例跨局复用（再来一局走 start_game），
        # 若不重置，第二局起全球榜不再上报、争分夺秒达标奖励也不再发。
        self._lb_submitted = False
        self._race_recorded = False
        # v3.0.1：开局顺带补传上次因断网/切后台被杀而滞留的成绩（后台线程，不卡开局）。
        try:
            import leaderboard as _lb
            _lb.get_manager().flush_async()
        except Exception:
            pass
        # v2.22.8：每场对局重置「整场一次」的濒死机会（跨复活保留，开新局清空）
        try:
            self._dying_used_tag_set = set()
        except Exception:
            pass
        # v2.16.0：Boss 新技能危险物清空
        try:
            self._init_boss_hazards()
        except Exception:
            pass
        # v2.5.10：非多人模式时强制关闭 PvP 开关（防止上局 PvP 残留导致单人/非PvP模式出现毒圈/阵营）
        if self.multiplayer_mode != "same_screen":
            self.config.pvp_enabled = False
        # v2.2.11 逐玩家房间配置：先把 per-player 武器/角色写入选择槽
        # （必须在 selected_character/玩家创建之前生效）
        try:
            _rpcs0 = getattr(self, 'room_player_cfgs', None) or {}
            for _i in range(1, 5):
                _rcfg0 = _rpcs0.get(_i) or {}
                _w0 = _rcfg0.get("weapon")
                if _w0 is not None:
                    setattr(self, f"selected_weapon_p{_i}", _w0)
                _c0 = _rcfg0.get("char")
                if _c0:
                    setattr(self, f"selected_char_p{_i}", _c0)
        except Exception:
            pass
        # 初始化游戏会话记录
        self.session = self.records.on_game_start(self.config.difficulty, self.config.game_mode)
        self.session.set_difficulty(self.config.difficulty)
        self.session.set_mode(self.config.game_mode)
        # v2.9.19：开局强制复位动态视野（防上一局残留 zoom）
        try:
            for _c in [getattr(self, "camera", None)] + [getattr(self, "camera%d" % _i, None) for _i in range(2, 11)]:
                if _c is not None and hasattr(_c, "reset_zoom"):
                    _c.reset_zoom()
        except Exception:
            pass
        # v2.9.33：技能卡权重按模式刷新（单人下调战术扫描）
        try:
            for _p in self.registered_players():
                _pt = getattr(_p, "skill_tree", None)
                if _pt is not None and hasattr(_pt, "set_multiplayer"):
                    _pt.set_multiplayer(self.is_multiplayer_active())
        except Exception:
            pass
        # 播放游戏音乐
        # 播放地图专属音乐（争分夺秒模式优先用 race_urgency.ogg，缺文件自动回退）
        map_music = self._resolve_map_music()
        self.assets.play_music(map_music)
        self._current_map_music = map_music
        self._music_context = 'explore'  # explore / boss / horde / tension
        try:
            # 故事模式：从局外选定地图开始；未指定则从第一张未通关地图开始
            if self.config.game_mode == GameMode.STORY:
                if self.selected_map_for_story is not None and self.records.is_map_unlocked(self.selected_map_for_story.name):
                    self.current_map = self.selected_map_for_story
                else:
                    self.current_map = self._first_available_story_map()
                self.current_map_index = STORY_MAP_ORDER.index(self.current_map) if self.current_map in STORY_MAP_ORDER else 0
                self.map_config = MAP_CONFIGS[self.current_map]
                self.story_collected_fragments = set(self.records.get_collected_story())
                self.story_pending_fragments = []  # 待刷新的剧情片段
                self.story_fragment_items = []  # 地图上的剧情收集物
                self.special_event_triggered = False
                self.special_event_active = False
                self.map_time_elapsed = 0.0
                self.map_transition_timer = 0.0
                logger.info(f"故事模式开始，当前地图: {self.map_config['name']}")
            else:
                self.current_map = MapType.SCHOOL
                self.map_config = MAP_CONFIGS[MapType.SCHOOL]
                # v2.7.1 修复：这些字段此前只在故事模式分支初始化。
                # 一旦玩家中途切到故事模式（或从存档恢复、模式切换），
                # 渲染层访问 map_time_elapsed 等就会抛 AttributeError，
                # 整帧渲染中断 —— 表现为"刷 Boss 时报错/卡死"。
                # 现在所有模式一律初始化同一套字段，数据层平等。
                self.current_map_index = 0
                self.story_collected_fragments = set()
                self.story_pending_fragments = []
                self.story_fragment_items = []
                self.special_event_triggered = False
                self.special_event_active = False
                self.map_time_elapsed = 0.0
                self.map_transition_timer = 0.0
            # v2.2.0 争分夺秒：随机地图（替代原固定校园）
            if self.config.game_mode == GameMode.TIMED:
                # v2.10.0：联机时用主机指定的固定地图，避免两端地图不一致
                self.current_map = getattr(self, "net_force_map", None) or random.choice([
                    MapType.SCHOOL, MapType.STREET, MapType.DOWNTOWN,
                    MapType.SUBURB, MapType.NUCLEAR_PLANT])
                self.map_config = MAP_CONFIGS[self.current_map]
                logger.info(f"争分夺秒模式随机地图: {self.map_config['name']}")
            # v2.10.3：联机地图必须在**任何模式**下生效。
            # 旧版只写在 TIMED 分支里 —— 玩家上一局打过剧情/无尽后，
            # game_mode 不是 TIMED，建房选的地图就被上面的 SCHOOL 兜底覆盖，
            # 表现为"选哪张图都是校园"。
            _nfm = getattr(self, "net_force_map", None)
            if _nfm is not None:
                self.current_map = _nfm
                self.map_config = MAP_CONFIGS.get(_nfm, self.map_config)
                try:
                    self.current_map_index = STORY_MAP_ORDER.index(_nfm)
                except Exception:
                    pass
                logger.info(f"联机强制地图: {self.map_config.get('name')}")
                # 用掉即清，避免退出联机后单机局继续被这张图钉死
                self.net_force_map = None

            # v2.22.0 地图种子：本局地形唯一的随机源。读档时由 _pending_map_seed
            # 注入同一个 seed，于是障碍物/草丛布局和存档前一模一样（旧版每次
            # 重新开局都用全局 random → 读档后地图全变，玩家报的就是这个）。
            _seed = getattr(self, "_pending_map_seed", None)
            self._pending_map_seed = None
            try:
                self.map_seed = int(_seed) if _seed else random.randint(1, 2147483646)
            except Exception:
                self.map_seed = None
            # v2.4.0 全模式有限大地图（12000² 正方形）：删除无限地图
            self.world = GameWorld(map_type=self.current_map, limited=True,
                                   seed=self.map_seed)
            # v2.15.2：让僵尸 AI 能从世界反查 game，读取机动支援单位
            try:
                self.world.game = self
            except Exception:
                pass
            # v2.4.0 新局重置阵营胜负状态
            self.victory_team = None
            self._pvp_pending_winner = None
            # v2.8.0 全局回放 / 打击反馈：新局重置并立即开始录制
            self._replay_init()
            self._feedback_init()
            self.start_replay_recording()
            # v2.5.6 结算页标题（争分夺秒：挑战完成/挑战失败）
            self.result_title = None
            # v2.9.33：新局清空伪神体系状态
            self.falsegod = None
            self.falsegod_executed = False
            self.falsegod_exec_reason = None
            self._team_race_inited = False
            # v2.9.42（严重）：上一局的爆炸/辐射/火墙/毒雾/霜冻/烟雾、在飞导弹
            # 与爆炸特效全部会带进新一局 —— 上一局落地的核弹，开局站在出生点
            # 还在吃核辐射。这些域对象从建库起就没人清过，这里统一重置。
            self._reset_hazard_zones()
            # v2.0.13/14：可选加载 .zmap 二进制大地图（默认空=原随机地图；缺失/损坏自动回退并提示）
            _mf = getattr(self.config, "MAP_FILE", "")
            if _mf:
                import os as _os
                if not _os.path.exists(_mf):
                    logger.info(f"[ZMAP] 地图文件不存在({_mf})，已回退默认随机地图")
                else:
                    try:
                        from zombie_pkg.map_loader import apply_zmap
                        _r = apply_zmap(self.world, _mf)
                        logger.info(f"[ZMAP] 已应用: {_r}")
                    except Exception as _e:
                        logger.log_exception(_e)
                        logger.info(f"[ZMAP] 地图损坏({_mf})，已回退默认地图")
            logger.info(f"世界创建完成，地图: {self.map_config['name']}")

            # v2.19.3：出生点从"左下角"改为"地图中心附近的空地"
            # （用户反馈：开局被刷在角落、或直接刷在圈外）
            _sx, _sy = 0, 0
            if getattr(self.world, 'limited', False):
                try:
                    _sx, _sy = self.pick_player_spawn()
                except Exception:
                    _sx, _sy = float(self.world.map_size) * 0.5, float(self.world.map_size) * 0.5
            # v2.6.0：PvP 模式下出生点必须在毒圈内（毒圈中心是地图中心，初始半径 6200）
            if getattr(self.config, 'pvp_enabled', False) and getattr(self, 'pvp_zone', None):
                _zone_cx = self.pvp_zone.get('cx', 6000.0)
                _zone_cy = self.pvp_zone.get('cy', 6000.0)
                # v2.19.3：毒圈内偏移加点随机，并在建人前先夹一次圈（缩圈后也不会在圈外）
                _ang = random.uniform(0, math.pi * 2)
                _r0 = random.uniform(600.0, 1200.0)
                try:
                    _sx, _sy = self.safe_spawn_point(
                        _zone_cx + math.cos(_ang) * _r0,
                        _zone_cy + math.sin(_ang) * _r0,
                        size=40.0, avoid_bush=True)
                except Exception:
                    _sx, _sy = _zone_cx - 1000.0, _zone_cy + 1000.0
            self.player = Player(_sx, _sy, start_weapon=self.selected_weapon, start_weapon_level=self.selected_weapon_level)
            # v2.0.14：加载 .zmap 时玩家出生对齐地图出生点（默认 0,0）
            # v2.6.0：PvP 模式下不使用 spawn_points（确保在毒圈内）
            _psp = getattr(self.world, "spawn_points", {}).get("player", [])
            if _psp and not (getattr(self.config, 'pvp_enabled', False) and getattr(self, 'pvp_zone', None)):
                # v2.19.3：.zmap 自带的出生点也要过一遍地形/圈校验
                try:
                    self.player.x, self.player.y = self.safe_spawn_point(
                        float(_psp[0][0]), float(_psp[0][1]), size=40.0, avoid_bush=True)
                except Exception:
                    self.player.x, self.player.y = float(_psp[0][0]), float(_psp[0][1])
            # 双人模式：P1 实际武器/角色来自第一轮选择
            if self.multiplayer_mode == "same_screen":
                if getattr(self, 'selected_weapon_p1', None):
                    self.player = Player(_sx, _sy, start_weapon=self.selected_weapon_p1,
                                         start_weapon_level=self.selected_weapon_level)
                    # v2.6.0：PvP 模式下不使用 spawn_points
                    if _psp and not (getattr(self.config, 'pvp_enabled', False) and getattr(self, 'pvp_zone', None)):
                        try:
                            self.player.x, self.player.y = self.safe_spawn_point(
                                float(_psp[0][0]), float(_psp[0][1]), size=40.0, avoid_bush=True)
                        except Exception:
                            self.player.x, self.player.y = float(_psp[0][0]), float(_psp[0][1])
                if getattr(self, 'selected_char_p1', None):
                    self.selected_character = self.selected_char_p1
            # 加载跨局永久符文(可升级)到本局符文管理器
            self._load_permanent_runes()
            # 应用符文属性加成（需在玩家初始化后）
            self._apply_rune_bonuses()
            # 应用局外角色特殊能力
            self._apply_character_bonuses()
            # Mod 游戏开始钩子
            try:
                trigger_hook(HOOK_GAME_START, self)
            except Exception:
                pass
            # 解锁所选武器图鉴
            try:
                _cu = codex_unlock_manager.unlock_weapon(self.selected_weapon.name)
                if _cu:
                    self._codex_unlock_toast(_cu, self.selected_weapon.name)
            except Exception:
                pass
                    # 问题3a: 应用难度配置到玩家初始资源
            try:
                from config import DIFFICULTY_CONFIG
                diff_cfg = DIFFICULTY_CONFIG.get(self.config.difficulty, {})
                if diff_cfg:
                    self.player.max_hp = int(100 * diff_cfg.get("player_hp_mult", 1.0))
                    self.player.hp = self.player.max_hp
                    self.player.damage_mult = diff_cfg.get("player_damage_mult", 1.0)
                    self.player.exp_mult = diff_cfg.get("exp_mult", 1.0)
                    self._difficulty_drop_mult = diff_cfg.get("drop_rate_mult", 1.0)
                    logger.info(f"难度应用: {self.config.difficulty}, HP={self.player.max_hp}, 伤害倍率={self.player.damage_mult}")
            except Exception as e:
                logger.warning(f"难度配置应用失败: {e}")
                self._difficulty_drop_mult = 1.0
            logger.info(f"玩家创建: ({self.player.x}, {self.player.y})")

            self.horde_manager = HordeManager(self.config.game_mode, self.config.difficulty)
            self._was_horde = False
            self.last_boss_death_pos = None
            self.camera = Camera(BASE_WIDTH, BASE_HEIGHT)
            self.camera.shake_enabled = self.config.screen_shake
            # ===== 多人模式：创建第二位玩家 + 第二摄像机 =====
            if self.multiplayer_mode == "same_screen":
                # v2.2.11 逐玩家房间配置：先把 per-player 武器/角色写入选择槽（创建玩家前生效）
                try:
                    _rpcs = getattr(self, 'room_player_cfgs', None) or {}
                    for _i in range(1, 5):
                        _rcfg = _rpcs.get(_i) or {}
                        _w2 = _rcfg.get("weapon")
                        if _w2 is not None:
                            setattr(self, f"selected_weapon_p{_i}", _w2)
                        _c2 = _rcfg.get("char")
                        if _c2:
                            setattr(self, f"selected_char_p{_i}", _c2)
                except Exception:
                    pass
                # 同屏双人：每半屏视口宽 = 半屏，摄像机中心偏移应为半宽（否则玩家会贴在全屏中心）
                if self.multiplayer_mode == "same_screen":
                    self.camera = Camera(BASE_WIDTH // 2, BASE_HEIGHT)
                    self.camera.shake_enabled = self.config.screen_shake
                p1_w = getattr(self, 'selected_weapon_p1', None) or self.selected_weapon
                p2_w = getattr(self, 'selected_weapon_p2', None) or self.selected_weapon
                p2_char = getattr(self, 'selected_char_p2', None)
                try:
                    # v2.2.9 多人出生点分散（有限地图概念：各玩家独立出生位，避免贴脸出生）
                    # v2.19.3：P2 出生点同样过地形校验（原来 +140 直接可能落进墙里）
                    _p2x, _p2y = self.safe_spawn_point(
                        self.player.x + 140, self.player.y, size=40.0) \
                        if hasattr(self, "safe_spawn_point") else (self.player.x + 140, self.player.y)
                    self.player2 = Player(_p2x, _p2y, start_weapon=p2_w,
                                          start_weapon_level=getattr(self, 'selected_weapon_p2_level', 1))
                    if p2_char:
                        self.selected_character2 = p2_char
                        self._apply_character_bonuses2()
                except Exception as e:
                    logger.warning(f"创建玩家2失败: {e}")
                    self.player2 = None
                self.camera2 = Camera(BASE_WIDTH // 2, BASE_HEIGHT)  # 同屏半屏视口宽=半宽
                self.camera2.shake_enabled = self.config.screen_shake
                # v2.5.8：P2 实体就绪 → 同步该玩家的开发者状态（无敌/抗尸）
                try:
                    self._dev_sync_states()
                except Exception:
                    pass
                # v2.2.7：同屏 N 人补位（P3/P4）
                for _i in (3, 4):
                    setattr(self, f"player{_i}", None)
                    setattr(self, f"camera{_i}", None)
                if self.multiplayer_mode == "same_screen":
                    # v2.22.0：同屏 2-4 人全部由**人类**操控（coop_player_count = 本机人数）
                    _ccnt = max(2, min(4, int(getattr(self, 'coop_player_count', 2) or 2)))
                    self.coop_player_count = _ccnt
                    self.human_player_count = _ccnt
                    # v2.22.0：3/4 人是 2x2 网格，窗口不足 1280x720 时更本看不清 ——
                    # 桌面端自动把窗口放大到能显示四宫格的尺寸（安卓保持全屏不动）
                    if _ccnt >= 3 and not getattr(self, "is_android", False):
                        try:
                            _cw, _ch = self.screen.get_size()
                            # v2.22.4：按玩家自定义的窗口布局算最小可用窗口 ——
                            # 4 人一条横排时 1280 宽会让每人只有 320px，窗口要更宽。
                            _want_w = BASE_WIDTH
                            _want_h = BASE_HEIGHT
                            try:
                                _lk = self.view_layout_key()
                            except Exception:
                                _lk = "auto"
                            if _lk == "row":
                                _want_w = max(int(BASE_WIDTH), int(360 * _ccnt))
                            elif _lk == "col":
                                _want_h = max(int(BASE_HEIGHT), int(260 * _ccnt))
                            elif _lk == "custom":
                                try:
                                    _nr = self.view_slot_norm_rects(_ccnt)
                                    _mw = max(1e-3, max(v[2] for v in _nr.values()))
                                    _mh = max(1e-3, max(v[3] for v in _nr.values()))
                                    _want_w = max(int(BASE_WIDTH), int(560.0 / _mw))
                                    _want_h = max(int(BASE_HEIGHT), int(400.0 / _mh))
                                except Exception:
                                    pass
                            _tw = max(int(_want_w), int(_cw))
                            _th = max(int(_want_h), int(_ch))
                            _nw = min(int(getattr(self, "native_width", _tw) or _tw), _tw)
                            _nh = min(int(getattr(self, "native_height", _th) or _th), _th)
                            if (_nw, _nh) != (_cw, _ch) and _nw > 0 and _nh > 0:
                                self._apply_resize(_nw, _nh)
                        except Exception:
                            pass
                    # 出生点四向分散：P2 右 / P3 下 / P4 左，且逐个过地形校验
                    for _i, _off in ((3, (0, 140)), (4, (-140, 0))):
                        if _ccnt < _i:
                            continue
                        # v2.22.2：被玩家禁用的槽位不建实体（该格留黑）
                        if not self.slot_is_enabled(_i):
                            continue
                        try:
                            _pw = getattr(self, f'selected_weapon_p{_i}', None) or self.selected_weapon
                            _sx, _sy = (self.player.x + _off[0], self.player.y + _off[1])
                            try:
                                _sx, _sy = self.safe_spawn_point(_sx, _sy, size=40.0)
                            except Exception:
                                pass
                            setattr(self, f"player{_i}", Player(
                                _sx, _sy, start_weapon=_pw,
                                start_weapon_level=int(getattr(self, f'selected_weapon_p{_i}_level', 1) or 1)))
                            _cam = Camera(BASE_WIDTH // 2, BASE_HEIGHT)
                            _cam.shake_enabled = self.config.screen_shake
                            setattr(self, f"camera{_i}", _cam)
                            # v2.22.5：开局流程里 P3/P4 选的角色也要真正生效
                            _ch3 = getattr(self, f'selected_char_p{_i}', None)
                            if _ch3:
                                try:
                                    with self._slot_alias(_i):
                                        self.selected_character2 = _ch3
                                        self._apply_character_bonuses2()
                                except Exception:
                                    pass
                        except Exception as _e:
                            logger.warning(f"创建同屏第 {_i} 位玩家失败: {_e}")
                # v2.2.7/8 PvPvE 阵营分配：
                # pvp_enabled=False → nPvE（全体同阵营 0，纯合作抗僵尸）
                # pvp_enabled=True + pvp_teams=N → aPvbPv...vE
                # v2.2.11：优先使用房间配置的显式阵营（room_player_cfgs 每玩家 team），
                # 未配置时回退序号轮转 N 阵营
                try:
                    _pvpm = getattr(self.config, 'pvp_enabled', False)
                    _nteams = max(1, int(getattr(self.config, 'pvp_teams', 2) or 2)) if _pvpm else 1
                    _rpcs = getattr(self, 'room_player_cfgs', None) or {}
                    for _idx, _pn in enumerate(("player", "player2", "player3", "player4")):
                        _pp = getattr(self, _pn, None)
                        if _pp is None:
                            continue
                        _rcfg = _rpcs.get(_idx + 1) or {}
                        if _pvpm and _rcfg.get("team") is not None:
                            # 显式阵营（1..N，1-based 用户选项 → 0-based team_id）
                            _pp.team_id = max(0, min(_nteams - 1, int(_rcfg["team"]) - 1))
                            _pp.hp = _pp.max_hp
                        else:
                            _pp.team_id = _idx % _nteams
                            if _pvpm:
                                _pp.hp = _pp.max_hp
                        # v2.5.0/v2.5.5 阵营出生点：v2.5.5 改为随机化（不再固定左下/右上），
                        # 异阵营间距≥3000m（有限地图 12000²，避开边界墙 640）
                        if _pvpm:
                            try:
                                _ms = getattr(getattr(self, 'world', None), 'map_size', 12000) or 12000
                                _margin = 640
                                if not hasattr(self, '_pvp_spawn_pool'):
                                    # v2.19.3：候选点改成「毒圈内 + 地形可站」，不再全图随机
                                    # （旧版在 640 边距里随便撒点，会撒到圈外和墙角）
                                    self._pvp_spawn_pool = []
                                    _zc = getattr(self, 'pvp_zone', None) or {}
                                    _pcx = float(_zc.get('cx', _ms * 0.5))
                                    _pcy = float(_zc.get('cy', _ms * 0.5))
                                    _pr = float(_zc.get('r', _ms * 0.52)) * 0.72
                                    for _ in range(80):
                                        _ang = random.uniform(0, math.pi * 2)
                                        _rad = random.uniform(0.0, max(0.0, _pr))
                                        try:
                                            _px, _py = self.safe_spawn_point(
                                                _pcx + math.cos(_ang) * _rad,
                                                _pcy + math.sin(_ang) * _rad,
                                                size=40.0, avoid_bush=True, tries=3)
                                        except Exception:
                                            _px, _py = _pcx + math.cos(_ang) * _rad, _pcy + math.sin(_ang) * _rad
                                        self._pvp_spawn_pool.append((_px, _py))
                                _assigned = [(getattr(getattr(self, _pxn, None), 'team_id', 0) if getattr(self, _pxn, None) else None,
                                              getattr(getattr(self, _pxn, None), 'x', None),
                                              getattr(getattr(self, _pxn, None), 'y', None))
                                             for _pxn in ("player", "player2", "player3", "player4")
                                             if getattr(self, _pxn, None) is not None]
                                _pteam = getattr(_pp, 'team_id', 0)
                                _chosen = None
                                for _c in self._pvp_spawn_pool:
                                    _ok = True
                                    for _at, _ax, _ay in _assigned:
                                        if _at == _pteam:
                                            continue  # 同阵营可近，异阵营必须远
                                        if _ax is not None and math.hypot(_c[0] - _ax, _c[1] - _ay) < 3000:
                                            _ok = False
                                            break
                                    if _ok:
                                        _chosen = _c
                                        break
                                if _chosen is None and self._pvp_spawn_pool:
                                    _chosen = random.choice(self._pvp_spawn_pool)
                                if _chosen is not None:
                                    _pp.x, _pp.y = float(_chosen[0]), float(_chosen[1])
                            except Exception:
                                pass
                        # v2.2.11 逐玩家自定义名字（动态挂 nick 属性，HUD 标签显示）
                        _nm = (_rcfg.get("name") or "").strip()
                        if _nm:
                            try:
                                # v2.5.7：HUD 读取 nickname/nick（此前只写 nick → 自定义名字不显示）
                                _pp.nick = _nm
                                _pp.nickname = _nm
                            except Exception:
                                pass
                except Exception as _e:
                    logger.warning(f"阵营分配失败: {_e}")
                self._setup_multiplayer_controls()
            else:
                self.player2 = None
                self.camera2 = None
                self.p2_controls = None
                # 单机：刷新触控控件并应用最新 HUD 布局（保存布局后直接开局也能生效）
                self._setup_touch_controls()
                self._apply_hud_layout()
            self.particles = ParticleSystem()
            self.lifesteal_flash = 0.0  # 吸血屏幕效果强度(0-1)
            # 屏幕血渍系统（持久化，受伤时添加，随时间淡出流淌）
            self.screen_blood = []  # [(x, y, radius, alpha, drip_speed, drip_offset)]
            self.war_cry_timer = 0.0  # 战吼状态计时器
            self.last_touch_pos = None  # 最后触摸位置，用于buff详情
            self._trauma_cache = None  # 缓存边缘渐变
            self.dialogue = DialogueSystem()
            # v2.5.7：所有玩家统一投掷物开局库存（P1/P2 规则一致）
            for _pn in ("player", "player2", "player3", "player4"):
                _pp2 = getattr(self, _pn, None)
                if _pp2 is not None:
                    self._ensure_throwable_stock(_pp2)
            # v2.5.7：PvP 毒圈初始化（仅 PvP）
            self._init_pvp_zone()

            self.enemies = []
            self.projectiles = []
            self.exp_orbs = []
            self.damage_numbers = []
            try:
                self._damage_merge.clear()
            except Exception:
                self._damage_merge = {}
            self.floating_texts = []
            self.slash_arcs = []
            try:
                self.melee_fx.clear()
            except Exception:
                pass
            self.sweep_rings = []
            self.chain_bolts = []
            self._chain_resolving = False
            self.enemy_projectiles = []
            self.smoke_zones = []
            self.grenades = []
            # v2.17.0：地雷阵与噪音/草丛状态（每局重开都要清干净）
            try:
                self._init_gadgets()
                self._init_stealth()
            except Exception:
                self.mines = []
                self.noise_rings = []
                self._bush_state = {}
            # v2.19.0：军犬（被动召唤物，每局清空后由技能等级重新补员）
            try:
                self._init_pets()
            except Exception:
                self.dogs = []
                self.dog_pings = []
            # v2.18.0：折光迷彩 / 草丛缺氧读数（换局不能带着上一局的计时）
            try:
                for _p in self._all_players():
                    if _p is None:
                        continue
                    _p.optical_cloak_timer = 0.0
                    _p.optical_cloak_total = 1.0
                    _p.optical_cloak_level = 1
                    _p.dev_infinite_ammo = False
                    _p.dev_no_fire_delay = False
            except Exception:
                pass

            self.story_progress = 0
            self.boss_kills = {"long": 0, "xiang": 0}
            self.ending_type = None
            self.has_vaccine = False

            # 重置技能系统
            self.selected_skill = SkillType.GRENADE
            self.skill_wheel_active = False

            # 重置防爆套装动画
            self.riot_anim_timer = 0
            self.riot_anim_state = "idle"
            self.riot_long_press_timer = 0

            # 重置武器切换
            self.weapon_switch_cooldown = 0

            # 重置钩爪
            self.grapple_aiming = False

            self.state = GameState.PLAYING
            # v2.9.17：按房间配置创建玩家 AI（人类数决定渲染方式）
            try:
                self.setup_bots(self.human_player_count if self.multiplayer_mode == "same_screen" else 1)
                # v2.9.20：全部玩家（含 AI）创建完成后统一按阵营分散出生点
                try:
                    self._scatter_player_spawns()
                except Exception as _se:
                    logger.warning("出生点分散失败: %s" % _se)
            except Exception:
                pass
            # v2.9.32 自动扫描已彻底移除：不再有揭示周期，只有战术扫描快照
            self.pvp_reveal_active = False
            # v2.5.2 多人局数统计（成就 mp_10_games）
            try:
                if self.is_multiplayer_active() and getattr(self, 'records', None) is not None:
                    self.records.add_mp_stat("mp_games")
            except Exception:
                pass
            # v2.22.0：玩家/控件/摄像机全部就位后，刷新同屏各槽位技能默认选中，
            # 并把每台摄像机的视口宽度对齐各自的可视矩形（否则 P1..P4 视野比例不一致）
            try:
                self._refresh_local_slot_state()
            except Exception:
                pass
            try:
                self._sync_camera_viewports()
            except Exception:
                pass
            self._start_intro_dialogue()
            logger.info("游戏状态切换到PLAYING")
        except Exception as e:
            logger.log_exception(e)

    def _execute_skill(self, skill_type):
        """执行具体技能效果"""
        # v2.22.7-internal6：技能封印最后一道拦截（伪神使徒），
        # 覆盖别名复用、机器人等绕过统一入口的调用。
        try:
            if hasattr(self, "_skill_block_reason") and \
                    self._skill_block_reason(getattr(self, "player", None), skill_type):
                return False
        except Exception:
            pass
        # v2.22.11 实操教程：统计主动技能释放（用于"释放技能"步骤）
        if getattr(self, "tutorial_active", False):
            try:
                self.tutorial_skill_uses = int(getattr(self, "tutorial_skill_uses", 0)) + 1
            except Exception:
                pass
        if skill_type == SkillType.DASH:
            return self._skill_dash()
        elif skill_type == SkillType.GRENADE:
            return self._skill_grenade()
        elif skill_type == SkillType.TURRET:
            return self._skill_turret()
        elif skill_type == SkillType.AIRSTRIKE:
            return self._skill_airstrike()
        elif skill_type == SkillType.FEARLESS_CHARGE:
            return self._skill_fearless_charge()
        elif skill_type == SkillType.GRAPPLE_PULL:
            return self._skill_grapple()
        elif skill_type == SkillType.TIME_SLOW:
            return self._skill_time_slow()
        elif skill_type == SkillType.OVERLOAD:
            return self._skill_overload()
        elif skill_type == SkillType.RIOT_GEAR:
            return self._toggle_riot_gear_skill()
        elif skill_type == SkillType.ICE_NOVA:
            return self._skill_ice_nova()
        elif skill_type == SkillType.BLACK_HOLE:
            # v2.20.0：短按 = 沿朝向射出引力小球（此前这里没有分支 →
            #   P2/短按直接 return False，表现为"黑洞技能释放失败"）
            return self._skill_black_hole_launch()
        elif skill_type == SkillType.CHAIN_LIGHTNING:
            # v2.20.0：同上，短按沿朝向搜索最近目标（含敌阵营玩家）
            return self._skill_chain_lightning(
                math.radians(float(getattr(self.player, "facing_angle", 0.0) or 0.0)))
        elif skill_type == SkillType.BERSERK:
            return self._skill_berserk()
        elif skill_type == SkillType.PHANTOM_STRIKE:
            return self._skill_phantom_strike()
        elif skill_type == SkillType.WAR_CRY:
            return self._skill_war_cry()
        elif skill_type == SkillType.PURIFY:
            return self._skill_purify()
        elif skill_type == SkillType.SCYTHE_DANCE:
            return self._skill_scythe_dance()
        elif skill_type == SkillType.MINIGUN_OVERDRIVE:
            return self._skill_minigun_overdrive()
        elif skill_type == SkillType.RAILGUN_ANNIHILATION:
            return self._skill_railgun_annihilation()
        elif skill_type == SkillType.PLASMA_OVERLOAD:
            return self._skill_plasma_overload()
        elif skill_type == SkillType.VEHICLE_SUMMON:
            return self._skill_vehicle_summon()
        elif skill_type == SkillType.ENERGY_MIRROR:
            return self._skill_energy_mirror()
        elif skill_type == SkillType.BULWARK:
            return self._skill_bulwark()
        elif skill_type == SkillType.ARTILLERY:
            return self._skill_artillery()
        elif skill_type == SkillType.SUICIDE_DRONE:
            return self._skill_suicide_drone()
        elif skill_type == SkillType.GUIDED_ROCKET:
            return self._skill_guided_rocket()
        elif skill_type == SkillType.MILITARY_SUPPORT:
            return self._skill_military_support()
        elif skill_type == SkillType.OPTICAL_CLOAK:
            # v2.18.0：折光迷彩（仅光学隐身）—— 短按 / P2 复用路径都要能放出来
            return self._skill_optical_cloak()
        elif skill_type == SkillType.MEDIC_POD:
            # v2.15.3：短按（含 P2 走 acting_as 复用本函数）此前完全没有分支，
            # 落到最后 return False —— "战地医疗舱按了没反应"。
            _ang = math.radians(float(getattr(self.player, "facing_angle", 0.0) or 0.0))
            _d = self._get_skill_max_distance(SkillType.MEDIC_POD) * 0.6
            return self._skill_medic_pod(self.player.x + math.cos(_ang) * _d,
                                         self.player.y + math.sin(_ang) * _d)
        # v2.10.9：闪烁 / 战术扫描此前只存在于"预瞄释放"分支里。
        # 短按（以及 P2 走 acting_as 复用 _execute_skill 的路径）落到这里直接
        # return False → 表现为"按了没反应/技能释放失败"。
        elif skill_type == SkillType.BLINK:
            return self._skill_blink(math.radians(float(getattr(self.player, "facing_angle", 0.0) or 0.0)))
        elif skill_type == SkillType.SCAN:
            return self._skill_scan()
        return False

    # ==================== 载具召唤（v2.2.0） ====================
    def _skill_vehicle_summon(self):
        """载具召唤：1级大运重卡 / 2级99A坦克 / 3级武装直升机"""
        try:
            skill = self.player.skill_tree.get_skill(SkillType.VEHICLE_SUMMON)
            if not skill or skill.current_level == 0:
                return False
            cur = getattr(self.player, 'vehicle', None)
            if cur is not None and getattr(cur, 'alive', False):
                self.floating_texts.append(FloatingText(
                    self.player.x, self.player.y - 40, "载具仍在作战中!", color=GRAY, lifetime=1.5))
                return False
            # v2.22.10：召唤新车时移除该玩家此前停放的中立车，避免世界上堆积
            for _pv in list(getattr(self, "parked_vehicles", None) or []):
                if getattr(_pv, "parked_by", None) is self.player:
                    try:
                        self.parked_vehicles.remove(_pv)
                    except ValueError:
                        pass
            # v2.2.7 载具三级全为大运重卡：仅数值与皮肤色调（红→黄→银）区分
            vid = "truck"
            tint = {1: (225, 55, 40), 2: (240, 200, 70), 3: (205, 210, 220)}.get(skill.current_level, None)
            vname = {1: "大运重卡·红", 2: "大运重卡·金", 3: "大运重卡·银"}.get(skill.current_level, "大运重卡")
            from entities_pkg.vehicles import Vehicle, load_vehicle_images, _VEHICLE_IMAGES
            if not _VEHICLE_IMAGES:
                load_vehicle_images()
            dmg_mult = self.player.damage_mult * self.player.damage_boost_mult * self.player.buff_manager.get_damage_mult()
            # v2.2.7 钩爪自我拉拽期间召唤载具：先终止拉取（防"拉回无敌+载具无敌"残留永久无敌）
            _rg = self.player.riot_gear
            if getattr(_rg, 'self_pull_active', False) or getattr(_rg, 'grapple_active', False):
                try:
                    _rg._reset_grapple()
                except Exception:
                    pass
            self.player.vehicle = Vehicle(vid, self.player.x, self.player.y, damage_mult=dmg_mult, tint=tint,
                                           level=skill.current_level)  # v2.5.1 三级大运属性递增
            self.player.vehicle.on_enemy_death_cb = self._on_enemy_death
            # v2.5.1 阵营乘坐：记录司机与阵营（PvP 时异阵营不可乘坐）
            self.player.vehicle.owner = self.player
            self.player.vehicle.owner_team = getattr(self.player, 'team_id', 0)
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 60, f"召唤 {vname}!", color=(0, 190, 255), lifetime=2.0))
            self.particles.spawn_explosion(self.player.x, self.player.y, (0, 190, 255), 30)
            self.camera.shake(6, 0.3)
            self.assets.play_sound_random(["ui_click", "bash"])
            return True
        except Exception:
            return False

    def _vehicle_destroyed(self):
        """载具被摧毁：司机+乘客全员脱离，技能进入冷却"""
        try:
            _veh = getattr(self.player, 'vehicle', None)
            if _veh is not None:
                # v2.5.1 乘客全员下车
                try:
                    _veh.dismount_all()
                except Exception:
                    pass
                self.player.vehicle = None
                # 技能进入冷却（60s * 冷却缩减）
                cd = 60.0 * getattr(self.player, 'cooldown_mult', 1.0)
                self.player.active_skills[SkillType.VEHICLE_SUMMON] = cd
                self.particles.spawn_explosion(self.player.x, self.player.y, (255, 120, 40), 40)
                self.camera.shake(10, 0.4)
                self.floating_texts.append(FloatingText(
                    self.player.x, self.player.y - 50, "载具被摧毁!", color=RED, lifetime=1.8))
        except Exception:
            pass

    def _exit_vehicle(self, player):
        """v2.2.3 主动退出载具（长按技能键/按钮触发）：
        玩家脱离载具，载具进入 60s 冷却（与摧毁同规则，从退出后才开始计时）。
        v2.5.1：乘客下车不触发司机技能冷却，仅司机退出才冷却。"""
        try:
            # v2.5.1 乘客下车
            _rv = getattr(player, 'riding_vehicle', None)
            if _rv is not None:
                try:
                    _rv.remove_passenger(player)
                except Exception:
                    player.riding_vehicle = None
                player.riding_vehicle = None
                self.particles.spawn_explosion(player.x, player.y, (120, 200, 255), 18)
                self.floating_texts.append(FloatingText(
                    player.x, player.y - 50, "已下车", color=(120, 200, 255), lifetime=1.2))
                return True
            veh = getattr(player, 'vehicle', None)
            if veh is None:
                return False
            # v2.22.10：司机下车不再让车直接消失，而是停在原地成为中立空载具，
            # 玩家靠近点「乘坐」可重新驾驶（也可在多人模式被其他玩家驾驶）。
            return self._park_vehicle(player, veh)
        except Exception:
            return False

    def _park_vehicle(self, player, veh):
        """司机下车：载具变为中立、空载、留在世界（parked_vehicles），可再次乘坐。"""
        try:
            if veh is None or not getattr(veh, "alive", False):
                player.vehicle = None
                return False
            # 乘客一并下车
            try:
                veh.dismount_all()
            except Exception:
                pass
            try:
                veh.parked = True
                veh.owner = None
                veh.driver = None
                veh.owner_team = -1          # 中立：绕过 PvP 同队判定
                veh.parked_by = player
            except Exception:
                pass
            player.vehicle = None
            player.riding_vehicle = None
            if not isinstance(getattr(self, "parked_vehicles", None), list):
                self.parked_vehicles = []
            if veh not in self.parked_vehicles:
                self.parked_vehicles.append(veh)
            # 保留召唤技能 60s 冷却（防止立刻再召一辆）；重新驾驶停放车不看该 CD
            cd = 60.0 * getattr(player, 'cooldown_mult', 1.0)
            player.active_skills[SkillType.VEHICLE_SUMMON] = cd
            self.particles.spawn_explosion(player.x, player.y, (120, 200, 255), 24)
            self.camera.shake(5, 0.25)
            self.floating_texts.append(FloatingText(
                player.x, player.y - 50, "载具已停放 · 靠近点「乘坐」",
                color=(120, 200, 255), lifetime=1.8))
            return True
        except Exception:
            return False

    def _drive_parked_vehicle(self, player, veh):
        """重新驾驶一辆停放中的中立载具（成为司机，而非乘客）。"""
        try:
            if player is None or veh is None:
                return False
            if not getattr(veh, "alive", False) or not getattr(veh, "parked", False):
                return False
            if getattr(player, "vehicle", None) is not None or \
                    getattr(player, "riding_vehicle", None) is not None:
                return False
            try:
                veh.parked = False
                veh.owner = player
                veh.driver = player
                veh.owner_team = int(getattr(player, "team_id", 0) or 0)
                veh.parked_by = None
            except Exception:
                pass
            if isinstance(getattr(self, "parked_vehicles", None), list):
                try:
                    self.parked_vehicles.remove(veh)
                except ValueError:
                    pass
            player.vehicle = veh
            player.riding_vehicle = None
            # 玩家坐标对齐到车位，避免重新上车瞬间的位移/拖拽
            try:
                player.x = float(veh.x)
                player.y = float(veh.y)
            except Exception:
                pass
            self.particles.spawn_explosion(player.x, player.y, (0, 190, 255), 18)
            self.floating_texts.append(FloatingText(
                player.x, player.y - 50, "已驾驶载具", color=(0, 190, 255), lifetime=1.2))
            return True
        except Exception:
            return False

    def _update_parked_vehicles(self, dt):
        """v2.22.10：停放中的中立载具只推进计时器；若损毁则从世界列表移除。"""
        lst = getattr(self, "parked_vehicles", None)
        if not isinstance(lst, list) or not lst:
            return
        for veh in list(lst):
            try:
                if veh is None or not getattr(veh, "alive", False):
                    try:
                        lst.remove(veh)
                    except ValueError:
                        pass
                    continue
                veh.update(dt)
            except Exception:
                pass

    # ==================== v2.5.2 玩家速度缓存（僵尸投掷物预测轨迹用） ====================
    def _update_player_vel_cache(self, dt):
        try:
            if not hasattr(self, '_vel_cache'):
                self._vel_cache = {}
                self._vel_prev = {}
            cur = {}
            for _p in self._all_players():
                _pid = id(_p)
                _ox, _oy = self._vel_prev.get(_pid, (_p.x, _p.y))
                _vx = (_p.x - _ox) / max(dt, 0.001)
                _vy = (_p.y - _oy) / max(dt, 0.001)
                cur[_pid] = [_vx, _vy]
                self._vel_prev[_pid] = (_p.x, _p.y)
            self._vel_cache = cur
        except Exception:
            pass

    def _player_velocity(self, player):
        try:
            return self._vel_cache.get(id(player), [0.0, 0.0])
        except Exception:
            return [0.0, 0.0]

    # ==================== v2.5.2 刷怪中心 ====================
    def _spawn_center_player(self):
        """多人刷怪中心：最近活跃玩家（非倒地/非升级暂停），单人返回 self.player"""
        try:
            if not self.is_multiplayer_active():
                return self.player
            best, best_d = self.player, 1e18
            for _p in self._all_players():
                if self._player_is_protected(_p):
                    continue
                _d = (_p.x - self.player.x) ** 2 + (_p.y - self.player.y) ** 2
                if _d < best_d:
                    best_d = _d
                    best = _p
            return best
        except Exception:
            return self.player

    def _random_spawn_center(self):
        """v2.5.3 多人刷怪中心：随机一个活跃玩家（每个玩家周围都会刷怪，避免只围最近者）"""
        try:
            if not self.is_multiplayer_active():
                return self.player
            _avail = [p for p in self._all_players() if not self._player_is_protected(p)]
            if not _avail:
                _avail = [p for p in self._all_players() if getattr(p, 'downed', False) is False]
            if not _avail:
                return self.player
            return random.choice(_avail)
        except Exception:
            return self.player

    def _next_spawn_center(self):
        """v2.5.3 多人额外刷怪：轮转活跃玩家，保证每个玩家周围都会被轮到"""
        try:
            if not self.is_multiplayer_active():
                return self.player
            _avail = [p for p in self._all_players() if not self._player_is_protected(p)]
            if not _avail:
                _avail = [p for p in self._all_players() if getattr(p, 'downed', False) is False]
            if not _avail:
                return self.player
            self._mp_spawn_idx = getattr(self, '_mp_spawn_idx', 0)
            _c = _avail[self._mp_spawn_idx % len(_avail)]
            self._mp_spawn_idx += 1
            return _c
        except Exception:
            return self.player

    @staticmethod
    def incoming_angle_of(proj):
        """由投射物速度反推「玩家→攻击者」方向（度），供盾牌/格挡判定。

        命中瞬间 attack_x/y 是弹丸当前位置，已贴在玩家身边，角度近乎随机 ——
        这是旧版盾牌"判定与面朝方向相反"的根因。
        """
        try:
            vx, vy = float(proj.vx or 0), float(proj.vy or 0)
            if math.hypot(vx, vy) > 1e-3:
                return math.degrees(math.atan2(-vy, -vx)) % 360.0
            ex, ey = getattr(proj, "laser_end_x", None), getattr(proj, "laser_end_y", None)
            if ex is not None and ey is not None:
                return math.degrees(math.atan2(proj.y - ey, proj.x - ex)) % 360.0
        except Exception:
            pass
        return None

    def _capped_hit(self, target, raw):
        """v2.9.14 生命偷取口径：按**实际打掉的血量**算，溢出不计。
        敌人 100 血挨 200 伤害 → 只按 100 计。玩家目标没有该字段时用原值。
        """
        try:
            a = getattr(target, "last_actual_damage", None)
            if a is None:
                return float(raw)
            return max(0.0, min(float(raw), float(a)))
        except Exception:
            return float(raw)

    def spawn_heal_fx(self, x, y, amount, who=None):
        """v2.9.14 所有生命回复统一视觉反馈（世界坐标 → 分屏各视口可见）"""
        try:
            if amount <= 0:
                return
            from ui_pkg import FloatingText
            _tag = (" P2" if who is not None and who is getattr(self, "player2", None)
                    else "")
            self.floating_texts.append(FloatingText(
                x, y - 34, "+%d%s" % (int(amount), _tag),
                color=(120, 245, 150), lifetime=1.1))
            if hasattr(self, "particles"):
                self.particles.spawn(x, y, (110, 240, 140), 8, (2, 5), (-2, 2), (0.3, 0.7))
            self.heal_flash = min(1.0, float(getattr(self, "heal_flash", 0.0)) + 0.35)
        except Exception:
            pass

    # ==================== v2.9.13 伤害数字合并 ====================
    def spawn_damage(self, x, y, damage, merge_key=None, color=None,
                     is_crit=False, damage_type="normal"):
        """生成伤害数字；merge_key 相同且 0.5s 内连续命中时累加成一个跳动数字。

        用于轨道炮这类「1 帧 1 伤」的持续光束：不会刷出几百个数字，
        而是同一个数字不断跳大，玩家一眼看出累计伤害。
        """
        try:
            if not getattr(self.config, "show_damage_numbers", True):
                return None
            import time as _t
            now = _t.time()
            if merge_key is not None:
                rec = self._damage_merge.get(merge_key)
                if rec and (now - rec[0]) < 0.5:
                    dn = rec[1]
                    if dn in self.damage_numbers and dn.is_alive():
                        dn.add(damage)
                        dn.x, dn.y = x, y
                        rec[0] = now
                        return dn
            # v2.16.4 性能：伤害数字总量封顶（连续流血/喷火时不再无限堆叠，
            # 旧实现受伤久了会攒几十个数字，每个都要 render/blit，手机端明显掉帧）
            _cap = 24 if getattr(self.config, "graphics_quality", "balanced") != "quality" else 36
            if len(self.damage_numbers) >= _cap:
                _old = self.damage_numbers[0]
                if _old.is_alive() and damage <= getattr(_old, "damage", 0):
                    _old.add(damage)
                    _old.x, _old.y = x, y
                    return _old
                try:
                    self.damage_numbers.pop(0)
                except Exception:
                    pass
            dn = DamageNumber(x, y, damage, color=color, is_crit=is_crit,
                              damage_type=damage_type)
            dn.merge_key = merge_key
            self.damage_numbers.append(dn)
            if merge_key is not None:
                self._damage_merge[merge_key] = [now, dn]
                if len(self._damage_merge) > 64:
                    for k in list(self._damage_merge)[:16]:
                        self._damage_merge.pop(k, None)
            return dn
        except Exception:
            return None

    # ==================== v2.5.2 钩爪玩家锁定辅助 ====================
    def _proj_is_energy(self, proj):
        """v2.11.0：能量系投射物判定（镜面护盾几何反射的唯一入口）。

        旧版只看 `is_rail`/`annihilation`，而轨道炮本体是 **is_laser + beam_dps**、
        等离子是 `is_plasma`，于是实机里"轨道炮打盾 -> 反弹"从来没触发过（用户看不到反射）。
        现在统一按弹体属性 + 武器名判定；镜面反射光本身必须排除，否则两面镜子会无限对射。
        """
        try:
            if proj is None or getattr(proj, "from_mirror", False):
                return False
            if getattr(proj, "is_rail", False) or getattr(proj, "annihilation", False):
                return True
            if getattr(proj, "is_plasma", False):
                return True
            if getattr(proj, "is_chain", False):
                return True
            if getattr(proj, "is_laser", False) and int(getattr(proj, "beam_total", 0) or 0) > 0:
                return True
            _wt = str(getattr(proj, "weapon_type", "") or "").upper()
            return any(k in _wt for k in ("RAILGUN", "PLASMA", "LASER", "TESLA", "ARC"))
        except Exception:
            return False

    def _pvp_dmg_to_player(self, base, owner_proj=None, kind=None):
        """v2.9.22：PvP 对玩家伤害按**来源独立**结算。

        kind: gear=防爆套装肘击/盾冲, vehicle=载具撞击,
              sniper=精确/狙击武器, None=通用武器。
        damage_vs_player 仍是策划设定的权威值（AWM 等），优先于一切倍率。
        """
        try:
            _dv = getattr(owner_proj, 'damage_vs_player', None)
            if _dv is not None:
                return int(round(_dv))
            # v2.9.23：每把武器自己的倍率优先于任何通用分类模板
            _pm = getattr(owner_proj, 'pvp_mult', None)
            if _pm is not None:
                return int(round(base * float(_pm)))
            # round 而不是 int：1.15 × 100 = 114.999...，直接截断会莫名少 1 点
            if kind == 'skill':
                return int(round(base * PVP_SKILL_MULT))
            if kind == 'gear':
                return int(round(base * PVP_GEAR_MULT))
            if kind == 'vehicle':
                return int(round(base * PVP_VEHICLE_MULT))
            if bool(getattr(owner_proj, 'pvp_no_atten', False)):
                return int(round(base * PVP_NO_ATTEN_MULT))
            _wt = str(getattr(owner_proj, 'weapon_type', '') or '').upper()
            _is_sniper = (kind == 'sniper' or getattr(owner_proj, 'is_sniper', False)
                          or any(k in _wt for k in ('AWP', 'SNIPER', 'RAILGUN')))
            return int(round(base * (PVP_SNIPER_MULT if _is_sniper else PVP_GENERAL_MULT)))
        except Exception:
            return int(round(base * PVP_GENERAL_MULT))

    def _downed_teammates_of(self, player):
        """同阵营倒地玩家（可被钩爪勾取救援，优先级最高）"""
        try:
            _res = []
            _pv = bool(getattr(self.config, 'pvp_enabled', False))
            _t = getattr(player, 'team_id', 0)
            for _p in self._all_players():
                if _p is player:
                    continue
                # v2.6.5 修复：倒地玩家 alive=False 但 downed=True，应该可以被勾取
                if not getattr(_p, 'downed', False):
                    continue
                if _pv and getattr(_p, 'team_id', 0) != _t:
                    continue  # PvP：仅同阵营
                _res.append(_p)
            return _res
        except Exception:
            return []

    # ==================== v2.5.7 音乐选择 ====================
    def _resolve_map_music(self):
        """当前应播放的地图音乐名。

        v2.5.7：争分夺秒（TIMED）模式优先用专用配乐 race（assets/music/race_urgency.ogg，
        由用户用手机音乐 App 从 race_urgency.mid 制作）。文件缺失时自动回退地图原声，
        不会因为缺资源报错或静音。"""
        try:
            map_name = self.world.map_type.name.lower() if hasattr(self.world, 'map_type') else 'school'
        except Exception:
            map_name = 'school'
        _m = MAP_MUSIC_MAP.get(map_name, 'school')
        try:
            if getattr(self.config, 'game_mode', None) == GameMode.TIMED:
                if "race" in (getattr(self.assets, 'music', None) or {}):
                    return "race"
        except Exception:
            pass
        return _m

    # ==================== v2.5.7 PvP 毒圈 ====================
    # (目标半径, 收缩耗时秒, 圈外每秒伤害)
    # v2.9.20：原总时长仅 205s（3.4 分钟），一局还没展开圈就缩完了。
    # 按故事模式 20 分钟（1200s）的节奏铺开，总收缩约 1260s，
    # 且第一阶段给足 240s 的发育期，圈外伤害也更温和。
    PVP_ZONE_PHASES = [
        (5400.0, 240.0, 2.0),
        (4200.0, 220.0, 3.5),
        (3000.0, 220.0, 6.0),
        (2000.0, 210.0, 10.0),
        (1200.0, 200.0, 15.0),
        (600.0, 170.0, 22.0),
    ]
    PVP_ZONE_START_R = 6200.0

    # ==================== v2.9.20 出生点 / 圈内夹取 ====================
    def _zone_safe_point(self, x, y, pad=0.72):
        """把坐标夹进当前毒圈与地图边界，并推离障碍物；复活/出生/章节切换都走这里。

        v2.19.3：旧版只做几何夹取，复活点可能正好落在墙里/房间里出不来。
        """
        try:
            _bd = getattr(getattr(self, 'world', None), 'bounds', None)
            _lo, _hi = (float(_bd[0]), float(_bd[1])) if _bd and len(_bd) == 2 else (0.0, 12000.0)
            _lo, _hi = _lo + 120.0, _hi - 120.0
            x = max(_lo, min(_hi, float(x)))
            y = max(_lo, min(_hi, float(y)))
            _z = getattr(self, 'pvp_zone', None)
            if _z:
                _cx, _cy = float(_z.get('cx', x)), float(_z.get('cy', y))
                _r = max(120.0, float(_z.get('r', 6200)) * pad)
                _dx, _dy = x - _cx, y - _cy
                _d = (_dx * _dx + _dy * _dy) ** 0.5
                if _d > _r:
                    x = _cx + _dx / _d * _r
                    y = _cy + _dy / _d * _r
            # v2.19.3：地形复核（复活/章节切换不能站在墙里）
            try:
                if hasattr(self, "safe_spawn_point"):
                    x, y = self.safe_spawn_point(x, y, size=38.0, tries=2, zone_pad=40.0)
            except Exception:
                pass
            return x, y
        except Exception:
            return x, y

    def _scatter_player_spawns(self):
        """按 team_id 分组分散出生点：同阵营聚拢、异阵营拉开 ≥ 900，
        且全部落在毒圈内。修复「多人出生点一直是同一点」与「复活在圈外」。
        """
        try:
            _ps = [q for q in self.registered_players() if q is not None]
        except Exception:
            return
        if not _ps:
            return
        import random as _rnd
        import math as _m
        _teams = {}
        for _p in _ps:
            _teams.setdefault(int(getattr(_p, 'team_id', 0) or 0), []).append(_p)
        _z = getattr(self, 'pvp_zone', None)
        if _z:
            _cx, _cy = float(_z.get('cx', 6000)), float(_z.get('cy', 6000))
        else:
            _ms = float(getattr(getattr(self, 'world', None), 'map_size', 12000) or 12000)
            _cx, _cy = _ms / 2.0, _ms / 2.0
        _n = max(1, len(_teams))
        for _ti, (_tid, _group) in enumerate(sorted(_teams.items())):
            _base_a = 2 * _m.pi * _ti / _n + _rnd.uniform(-0.18, 0.18)
            _sep = 900.0 if _n > 1 else 0.0
            _tx = _cx + _m.cos(_base_a) * _sep
            _ty = _cy + _m.sin(_base_a) * _sep
            for _i, _p in enumerate(_group):
                _a = _base_a + (_i - (len(_group) - 1) / 2.0) * 0.85
                _rad = 150.0 + (_i % 3) * 75.0 + _rnd.uniform(0.0, 70.0)
                # v2.19.3：散点也要过地形校验。
                # 旧版只夹圈（_zone_safe_point 不看障碍物），而它跑在出生之后，
                # 会把刚校验好的出生点又推力到墙里 —— 这就是"出生点异常"的真正来源。
                _try_p = self._zone_safe_point(
                    _tx + _m.cos(_a) * _rad, _ty + _m.sin(_a) * _rad)
                try:
                    _p.x, _p.y = self.safe_spawn_point(
                        _try_p[0], _try_p[1],
                        size=max(18.0, float(getattr(_p, 'size', 16))) + 22.0,
                        avoid_bush=True)
                except Exception:
                    _p.x, _p.y = _try_p
                _p.downed = False
                _p.permanently_dead = False
                _p.rescue_progress = 0.0
                # 摄像机立刻跟上，避免开局一帧镜头还在旧位置
                try:
                    _cam = self.camera_for(_p) if hasattr(self, 'camera_for') else None
                    if _cam is not None:
                        _cam.x = _p.x - _cam.width // 2
                        _cam.y = _p.y - _cam.height // 2
                        if hasattr(_cam, 'reset_zoom'):
                            _cam.reset_zoom()
                except Exception:
                    pass

    def _init_pvp_zone(self):
        """初始化 PvP 毒圈（开局覆盖全图，逐阶段收缩，逼玩家进圈交手）"""
        try:
            if not getattr(self.config, 'pvp_enabled', False):
                self.pvp_zone = None
                return
            _ms = getattr(getattr(self, 'world', None), 'map_size', 12000) or 12000
            self.pvp_zone = {
                "cx": float(_ms) / 2.0,
                "cy": float(_ms) / 2.0,
                # v2.9.31：起始圈按地图尺寸自适应，避免扩大地图后角落永远在圈外
                "r": float(min(self.PVP_ZONE_START_R, _ms * 0.52)),
                "r_start": float(min(self.PVP_ZONE_START_R, _ms * 0.52)),
                "phase": 0,
                "timer": 0.0,
                "dps": 0.0,
                "warned": False,
                # v2.15.0：多人对局节奏更快，毒圈同步加速（同屏/联机都生效）
                "speed_mult": 1.6 if self.is_multiplayer_active() else 1.0,
            }
        except Exception:
            self.pvp_zone = None

    def _update_pvp_zone(self, dt):
        if self._net_is_client():
            return   # v2.15.4：房客端只渲染主机下发的实体，不本地推进

        """v2.5.7 PvP 毒圈更新：逐阶段收缩 + 圈外持续伤害 + 收缩预警"""
        z = getattr(self, 'pvp_zone', None)
        if not z:
            return
        try:
            phases = self.PVP_ZONE_PHASES
            _ph = int(z.get("phase", 0))
            if _ph < len(phases):
                _target_r, _shrink_time, _dps = phases[_ph]
                z["dps"] = _dps
                if not z.get("r_start"):
                    z["r_start"] = float(z["r"])
                z["timer"] = float(z.get("timer", 0.0)) + float(dt) * float(z.get("speed_mult", 1.0) or 1.0)
                _t = min(1.0, z["timer"] / max(0.1, _shrink_time))
                z["r"] = float(z["r_start"]) + (_target_r - float(z["r_start"])) * _t
                # 收缩前 10 秒预警
                if not z.get("warned") and (_shrink_time - z["timer"]) <= 10.0:
                    z["warned"] = True
                    for _p in self._alive_players():
                        try:
                            self.floating_texts.append(FloatingText(
                                _p.x, _p.y - 70, "毒圈即将收缩！", color=(255, 120, 150), lifetime=2.5))
                        except Exception:
                            pass
                if _t >= 1.0:
                    # 进入下一阶段：新中心必须在当前圈内（否则新圈会瞬间盖住整张图）
                    z["phase"] = _ph + 1
                    z["timer"] = 0.0
                    z["r_start"] = 0.0
                    z["r"] = _target_r
                    z["warned"] = False
                    try:
                        _nx = z["cx"] + random.uniform(-0.35, 0.35) * _target_r
                        _ny = z["cy"] + random.uniform(-0.35, 0.35) * _target_r
                        _ms2 = getattr(getattr(self, 'world', None), 'map_size', 12000) or 12000
                        z["cx"] = max(280.0, min(float(_ms2) - 280.0, _nx))
                        z["cy"] = max(280.0, min(float(_ms2) - 280.0, _ny))
                    except Exception:
                        pass
            else:
                z["dps"] = phases[-1][2]
            # 圈外持续伤害（环境伤害：直接结算，不占用玩家的无敌帧，
            #  否则每帧 take_damage 会被 invincible_timer 吞掉 → 实际不掉血）
            _dps = float(z.get("dps", 0.0))
            if _dps > 0:
                for _p in self._alive_players():
                    try:
                        if math.hypot(_p.x - z["cx"], _p.y - z["cy"]) <= z["r"]:
                            continue
                        _acc = getattr(_p, '_zone_dmg_acc', 0.0) + _dps * dt
                        if _acc >= 1.0:
                            _dmg = int(_acc)
                            _p._zone_dmg_acc = _acc - _dmg
                            _red = 1.0 - min(0.9, float(getattr(_p, 'armor', 0.0) or 0.0))
                            _dr = float(getattr(_p, 'dmg_reduce', 0.0) or 0.0)
                            if _dr > 0:
                                _red *= (1.0 - _dr)
                            try:
                                _red *= float(_p.buff_manager.get_damage_taken_mult())
                            except Exception:
                                pass
                            _final = max(1, int(_dmg * _red))
                            _p.hp -= _final
                            if _p.hp <= 0:
                                _p.hp = 0
                                _p.alive = False
                            # v2.22.13：毒圈持续伤害直接扣血（不走 take_damage），
                            # 清掉此前的 PvP 玩家击杀归因，避免圈外毒伤被算成玩家击杀。
                            try:
                                _p._last_hit_by_player = False
                            except Exception:
                                pass
                            try:
                                self.floating_texts.append(FloatingText(
                                    _p.x + random.uniform(-12, 12), _p.y - 24,
                                    f"-{_final}", color=(255, 110, 140), lifetime=0.6))
                            except Exception:
                                pass
                        else:
                            _p._zone_dmg_acc = _acc
                    except Exception:
                        continue
        except Exception:
            pass

    # ==================== v2.5.7 多人房间配置持久化 ====================
    def _ensure_throwable_stock(self, player):
        """统一投掷物库存规则（P1/P2 完全一致）

        v2.5.7 修复：此前只有 P2 有开局保底库存（燃烧弹+烟雾弹各 2），
        P1 开局一个都没有 → 同一局里两人规则不同（用户反馈"P2 开局有异常投掷物"）。
        现在 P1/P2 都走这一个函数：首次使用时给同样的保底库存，之后靠地图拾取补充。
        """
        try:
            if player is None:
                return
            if not hasattr(player, 'throwables') or not isinstance(getattr(player, 'throwables', None), dict):
                player.throwables = {}
            if not getattr(player, '_throwables_init', False):
                player._throwables_init = True
                if player.throwables.get("incendiary", 0) <= 0:
                    player.throwables["incendiary"] = 2
                if player.throwables.get("smoke", 0) <= 0:
                    player.throwables["smoke"] = 2
        except Exception:
            pass

    def _load_room_cfgs_from_config(self):
        """从 config.json 恢复同屏多人房间配置（名字/武器/角色/阵营）。

        修复：此前每次进入房间配置页都是空白，必须重选一遍；现在自动恢复上次配置。
        """
        try:
            saved = getattr(self.config, 'mp_room_cfgs', {}) or {}
            if not saved:
                return
            cfgs = {1: {}, 2: {}, 3: {}, 4: {}}
            for i in range(1, 5):
                sc = saved.get(str(i)) or saved.get(i) or {}
                if not isinstance(sc, dict):
                    continue
                d = {}
                nm = sc.get("name")
                if isinstance(nm, str) and nm.strip():
                    d["name"] = nm.strip()[:12]
                wn = sc.get("weapon")
                if isinstance(wn, str) and wn:
                    try:
                        from weapons import WeaponType
                        d["weapon"] = WeaponType[wn]
                    except Exception:
                        pass
                ch = sc.get("char")
                if isinstance(ch, str) and ch:
                    d["char"] = ch
                tm = sc.get("team")
                if isinstance(tm, int):
                    d["team"] = tm
                cfgs[i] = d
            self.room_player_cfgs = cfgs
        except Exception:
            pass

    def _save_room_cfgs_to_config(self):
        """把同屏多人房间配置写回 config.json（下次进房间配置页自动恢复）"""
        try:
            cfgs = getattr(self, 'room_player_cfgs', None) or {}
            out = {}
            for i in range(1, 5):
                c = cfgs.get(i) or {}
                if not isinstance(c, dict) or not c:
                    continue
                d = {}
                nm = c.get("name")
                if isinstance(nm, str) and nm.strip():
                    d["name"] = nm.strip()[:12]
                w = c.get("weapon")
                if w is not None:
                    wn = getattr(w, "name", None)
                    if isinstance(wn, str) and wn:
                        d["weapon"] = wn
                ch = c.get("char")
                if isinstance(ch, str) and ch:
                    d["char"] = ch
                tm = c.get("team")
                if isinstance(tm, int):
                    d["team"] = tm
                if d:
                    out[str(i)] = d
            self.config.mp_room_cfgs = out
            try:
                self.config.save()
            except Exception:
                pass
        except Exception:
            pass

    def _enemy_players_of(self, player):
        """异阵营存活玩家（可被钩爪勾取+QTE 挣脱）"""
        try:
            if not getattr(self.config, 'pvp_enabled', False):
                return []
            _t = getattr(player, 'team_id', 0)
            _res = []
            for _p in self._all_players():
                if _p is player or not getattr(_p, 'alive', True) or getattr(_p, 'downed', False):
                    continue
                # v2.7.0 修复：默认值统一为 0（原来自身默认 0、他人默认 1 → 永远不同队）
                if getattr(_p, 'team_id', 0) == _t:
                    continue
                # v2.5.7 修复：载具形态（司机/乘客）的玩家不可被钩爪勾取
                #（此前会把载具连人一起拖走，位置与状态全乱）
                if getattr(_p, 'vehicle', None) is not None or getattr(_p, 'riding_vehicle', None) is not None:
                    continue
                _res.append(_p)
            return _res
        except Exception:
            return []

    def _alive_teammates_of(self, player):
        """同阵营存活玩家（不含自身，可用于钩爪勾取救援）"""
        try:
            _res = []
            _t = getattr(player, 'team_id', 0)
            for _p in self._all_players():
                if _p is player or not getattr(_p, 'alive', True):
                    continue
                # v2.7.0 修复：默认值统一为 0（原来他人默认 1 → 合作模式永远勾不到队友）
                if getattr(_p, 'team_id', 0) != _t:
                    continue
                # 载具形态不可被钩爪勾取
                if getattr(_p, 'vehicle', None) is not None or getattr(_p, 'riding_vehicle', None) is not None:
                    continue
                _res.append(_p)
            return _res
        except Exception:
            return []

    # ==================== v2.5.1 阵营载具乘坐 ====================
    def _find_board_candidate(self, player):
        """找玩家附近（<150px）同阵营存活载具：合作模式全队可坐，PvP 仅同阵营

        v2.22.0：整段逻辑收敛到 LocalFourMixin._board_candidate_for ——
        旧实现在这里读 `self.pvp_enabled`（Game 上并不存在这个属性），
        AttributeError 被 except 吞掉后**永远返回 None**，
        于是"多人模式载具坐不上去"。
        """
        return self._board_candidate_for(player)

    def _board_vehicle(self, player, veh):
        """上车：同阵营玩家进入载具成为乘客"""
        try:
            if veh is None:
                return False
            if getattr(player, 'vehicle', None) is not None or getattr(player, 'riding_vehicle', None) is not None:
                return False
            if not getattr(veh, 'alive', False):
                return False
            # v2.22.0：PvP 判定统一读 config（旧代码 self.pvp_enabled 恒抛异常 → 上车永远 False）
            if self._pvp_on() and int(getattr(veh, 'owner_team', 0) or 0) != int(getattr(player, 'team_id', 0) or 0):
                return False
            if veh.add_passenger(player):
                self.particles.spawn_explosion(player.x, player.y, (0, 190, 255), 16)
                self.floating_texts.append(FloatingText(
                    player.x, player.y - 50, "登上载具!", color=(0, 190, 255), lifetime=1.2))
                # v2.5.2 载具乘坐统计（成就 mp_vehicle）
                try:
                    if getattr(self, 'records', None) is not None:
                        self.records.add_mp_stat("mp_rides")
                except Exception:
                    pass
                return True
            return False
        except Exception:
            return False

    def _throw_skill_grenade(self, target_x, target_y):
        """技能手雷：抛物线投射物，根据技能等级解锁附魔"""
        if not hasattr(self, 'grenades_in_flight'):
            self.grenades_in_flight = []
        # v2.9.39：速度与飞行时间统一由 grenade_math 反推（与投掷物入口同一口径），
        # 保证落点严格等于玩家实体位置 → 目标世界点。
        vx, vy, _timer = flight_velocity(self.player.x, self.player.y, target_x, target_y)
        
        # 根据手雷技能等级累加附魔效果（高等级保留低等级效果）
        grenade_skill = self.player.skill_tree.get_skill(SkillType.GRENADE)
        skill_level = grenade_skill.current_level if grenade_skill else 1
        g_effects = ["frag"]  # 基础破片效果
        if skill_level >= 2:
            g_effects.append("fire")     # 燃烧区域+燃烧DOT
        if skill_level >= 3:
            g_effects.append("frost")    # 减速区域+减速Debuff
        if skill_level >= 4:
            g_effects.append("poison")   # 剧毒DOT
        if skill_level >= 5:
            g_effects.append("nuke")     # 核弹：范围+伤害大幅提升

        self.grenades_in_flight.append({
            "type": "frag",
            "effects": g_effects,
            "x": self.player.x, "y": self.player.y,
            "vx": vx, "vy": vy,
            "timer": _timer,
            "target_x": target_x, "target_y": target_y,
        })
        self.assets.play_sound("grenade_throw")

    def _update_riot_animation(self, dt):
        """更新防爆套装装备/卸盾动画"""
        if self.riot_anim_state == "idle":
            return

        self.riot_anim_timer -= dt
        if self.riot_anim_timer <= 0:
            if self.riot_anim_state == "equipping":
                self.player.riot_gear.equip()
                # v2.14.0：装备不写冷却；冷却只在卸下时开始
                self.floating_texts.append(FloatingText(
                    self.player.x, self.player.y - 40, 
                    "防爆套装已装备!", color=GREEN, lifetime=1.5
                ))
            elif self.riot_anim_state == "unequipping":
                self.player.riot_gear.unequip()
                self.floating_texts.append(FloatingText(
                    self.player.x, self.player.y - 40, 
                    "防爆套装已卸下", color=GRAY, lifetime=1.5
                ))
            self.riot_anim_state = "idle"
            self.riot_anim_timer = 0

    def update(self, dt):
        # 状态变化检测：切换状态时先合成 up（释放仍按住的控件），回到 PLAYING 再全量重置
        if not hasattr(self, '_last_state'):
            self._last_state = self.state
        state_changed = (self.state != self._last_state)
        if state_changed:
            self._synthesize_touch_ups()
            # 离开 PLAYING 也要全量重置触控（多指操控中按菜单返回时，
            # 仍按住的攻击/摇杆手指的 up 事件不会被 _update_playing 消费，
            # 必须清掉控件状态，否则攻击摇杆会持续 is_shooting 卡死）
            if self.state == GameState.PLAYING or self._last_state == GameState.PLAYING:
                self._reset_touch_state()
        self._last_state = self.state

        # 时间减缓效果
        if hasattr(self, 'time_slow_active') and self.time_slow_active:
            self.time_slow_timer -= dt
            if self.time_slow_timer <= 0:
                self.time_slow_active = False
            else:
                dt *= 0.3

        # v2.10.0：大厅/选人页也要收网络消息（放在 PLAYING 分支之前）
        try:
            if self.state in (GameState.NET_LOBBY, GameState.NET_LOADOUT,
                              GameState.NET_ROOM_LIST, GameState.NET_CREATE_ROOM,
                              GameState.NET_JOIN_ROOM):
                self.net_poll(dt)
            # v2.10.5：结算页也要继续收网络消息/走"回房间"倒计时，
            # 否则对局一结束主机就不再 poll，6 秒后自动回大厅永远不会发生。
            elif getattr(self, "net_role", None) in ("host", "client") and \
                    self.state in (GameState.GAME_OVER, GameState.VICTORY):
                self.net_poll(dt)
                self._net_after_update(dt)
        except Exception:
            pass
        if self.state == GameState.PLAYING:
            # v2.10.0 网络联机：主机跑完整模拟 + 收远端输入；客户端只跑本地动作
            try:
                if getattr(self, "net_role", None) == "client":
                    self.net_client_frame(dt)
                    self._net_after_update(dt)
                elif getattr(self, "net_role", None) == "host":
                    self.net_host_frame(dt)
                    self._update_playing(dt)
                    self._net_after_update(dt)
                else:
                    self._update_playing(dt)
            except Exception:
                if getattr(self, "net_role", None) is None:
                    raise
                self._update_playing(dt)
            # 开发者调试面板（v2.5.8：任一玩家面板打开即处理，各自独立；
            # v2.22.8：dev 模式下始终处理，以便点击各视口的 DEV 入口芯片）
            if self.dev_mode:
                self._update_dev_panel(pygame.mouse.get_pos(), pygame.mouse.get_pressed(), self.touch_events, self.scale)
        elif self.state == GameState.DIALOGUE:
            # v2.2.6 兜底：对话对象缺失或已非活跃但状态仍卡在 DIALOGUE → 自动恢复 PLAYING，
            # 防止"整个游戏卡住、点关闭无反应"（异常残留导致输入分支被跳过）
            if self.dialogue is None or not getattr(self.dialogue, "active", False):
                self.state = GameState.PLAYING
            else:
                self.dialogue.update(dt)
        elif self.state == GameState.DYING:
            # v2.8.0 死亡反应时间：慢放 + 镜头拉近，不立刻结算
            self._update_dying(dt)
        elif self.state == GameState.REPLAY:
            # v2.8.0 全局回放：自由摄像机重看当时的战况
            self._update_replay(dt)
        elif self.state == GameState.DEATH_DETAIL:
            # v2.8.2 死亡详情独立页面：纯静态页，不推进世界
            pass
        elif self.state == GameState.SKILL_SELECT:
            if self.particles:
                self.particles.update(dt)
            # v2.7.1：BOSS 字幕在选卡时也继续推进（非阻塞设计，不该被任何状态冻住）
            try:
                self._update_subtitles(dt)
            except Exception:
                pass
            # v2.5.6：选卡界面也推进「升级保护/超时自动选卡」计时
            # （单机切全局 SKILL_SELECT 后 _update_playing 不再跑，计时器必须在这里走）
            try:
                self._update_upgrade_pause(dt)
            except Exception:
                pass
        elif self.state == GameState.RECORDS:
            pass
        elif self.state == GameState.SKILL_TREE:
            if hasattr(self, 'skill_tree_renderer') and self.skill_tree_renderer:
                mouse_pos = pygame.mouse.get_pos()
                mouse_pressed = pygame.mouse.get_pressed()
                touch_events = getattr(self, 'touch_events', [])
                self.skill_tree_renderer.handle_input(mouse_pos, mouse_pressed, touch_events, self.scale)
                # 返回按钮：回到暂停菜单
                if self.skill_tree_renderer.back_requested:
                    self.skill_tree_renderer.back_requested = False
                    self.skill_tree_renderer.hide()
                    self.state = GameState.PAUSED
                    logger.info("技能树返回暂停菜单")

        # 更新轮盘动画
        if self.skill_wheel_active:
            self.skill_wheel.update(dt)
        if self.weapon_wheel_active:
            self.weapon_wheel.update(dt)

        # 更新炮塔、空袭、黑洞、医疗舱
        self._update_turrets(dt)
        self._update_airstrikes(dt)
        self._update_missiles(dt)
        self._update_drones(dt)
        self._update_guided_rocket(dt)
        self._update_support_units(dt)
        self._update_barks(dt)
        self._update_scan(dt)
        self._update_blast_fx(dt)
        self._update_shockwaves(dt)
        self._update_melee_attack(dt)
        self._update_grenades(dt)
        # v2.17.0：地雷起爆/排雷/被子弹击毁 + 噪音衰减与草丛判定
        self._update_mines(dt)
        self._update_stealth(dt)
        # v2.19.0：军犬（被动召唤物）
        self._update_dogs(dt)
        self._update_player_vel_cache(dt)
        self._update_enemy_throwables(dt)
        self._update_fire_zones(dt)
        self._update_smoke_zones(dt)
        self._update_radiation_zones(dt)
        # 实时成就结算（节流0.5s，不等到游戏结束）
        self._ach_check_timer -= dt
        if self._ach_check_timer <= 0:
            self._check_achievements_realtime()
            self._ach_check_timer = 0.5
        # v2.20.0：引力小球飞行/爆开（先于黑洞推进）
        self._update_gravity_orbs(dt)
        self._update_black_holes(dt)
        self._update_medic_pods(dt)
        # v2.9.32：删除旧的周期性"自动扫描/自动揭示"（开局全显 + 每 20s 闪烁 3s）。
        # 玩家位置只由主动技能「战术扫描」在释放瞬间快照，不再实时/周期暴露。
        self.pvp_reveal_active = False
        # v2.9.31：原有「30s 自动脉冲扫描」已删除，扫描改为主动技能「战术扫描」。
        # 这里仅保证旧字段归零，避免任何 UI/旧存档把它当成开启状态。
        # v2.9.33：伪神/使徒 Boss 逻辑（领域圈、处决读条、王车易位、抗性）
        try:
            from zombie_pkg.mix_falsegod import update_falsegod
            update_falsegod(self, dt)
        except Exception as _e:
            logger.log_exception(_e)

        # 双人救援：每帧结算倒地/救援（全倒地时在此结束游戏）
        # v2.8.1：与 mix_playing 保持一致——先给死亡反应时间，不立刻结算
        if getattr(self, "net_role", None) == "client":
            # v2.10.5：救援/阵营胜负/计时结算全部由主机权威判定，
            # 客户端本地再算一次只会和主机分叉（自己先弹结算页）。
            pass
        elif self.is_multiplayer_active() and self._update_rescue(dt):
            self._begin_death_reaction()
        else:
            # v2.4.0 阵营胜负判定：只剩一阵营/计时耗尽 → 阵营胜利结算
            try:
                if self.is_multiplayer_active():
                    _wt = self._check_round_end(dt)
                    if _wt is not None:
                        if _wt >= 0:
                            # v2.9.42：有人刚被打死时先播「你死亡」过渡
                            # （慢放 + 镜头 + 死亡提示），过渡结束再结算，
                            # 结算页标题写「X 阵营胜利」。
                            if self._pvp_needs_death_reaction(_wt):
                                self._pvp_pending_winner = int(_wt)
                                self._begin_death_reaction()
                            else:
                                self._trigger_team_victory(_wt)
                        else:
                            # v2.5.6：所有阵营都出局（计时耗尽）→ 挑战失败
                            self._trigger_multiplayer_game_over(
                                victory=False, title="挑战失败！时间耗尽")
            except Exception:
                pass

    def draw(self):
        # v2.2.8 错误弹窗优先绘制（游戏画面不覆盖弹窗，弹窗持续停留可操作）
        if getattr(self, "error_ask_visible", False):
            self._draw_error_ask(self.error_ask_pending)
            return
        self.renderer.render()

    def run(self):
        logger.info("游戏主循环开始")
        # v2.2.0 错误可忽略静默机制：首次错误询问，忽略后同类错误静默
        self.error_silencer = error_silencer.ErrorSilencer()
        self.error_ask_visible = False
        self.error_ask_choice = None  # 'ignore' / 'raise'
        self.error_ask_lock = 0.0  # 询问框防误触锁定剩余秒数
        while self.running:
            dt = self.clock.tick(60) / 1000.0
            dt = min(dt, 0.05)
            # 开发者模式：游戏速度倍率
            if hasattr(self, 'dev_time_scale') and self.dev_time_scale and self.dev_time_scale != 1.0:
                dt *= self.dev_time_scale

            # v2.2.0 错误询问框（暂停游戏等待用户决策）
            if self.error_ask_visible:
                self._update_error_ask(dt)
                self.draw()
                continue

            try:
                self.handle_events()
                self.update(dt)
                self.draw()
            except Exception as e:
                action = self.error_silencer.handle(e)
                if action == "ignore":
                    # 用户已选择忽略（同类静默）：静默跳过，继续正常运行
                    logger.warning(f"[静默] 已忽略错误: {type(e).__name__}: {e}")
                    continue
                # v2.2.7：每次出现错误都弹窗（ask）；不忽略=仅本次继续，不再退出
                # 记录到游戏日志（gamelog）+ 独立错误日志（error_silencer 内已强制写）
                logger.log_exception(e)
                self.error_ask_visible = True
                self.error_ask_choice = None
                self.error_ask_pending = self.error_silencer.pending_info
                # 防误触：弹出后 1 秒内屏蔽按钮点击（玩家可能正在操作中）
                self.error_ask_lock = 1.0
                # 显示询问框（绘制异常有兜底，保证弹窗可见，不会隐形卡死）
                self._draw_error_ask(self.error_ask_pending)
                pygame.display.flip()
                continue

        logger.info("游戏退出")
        # 退出时自动保存对局（v2.21.0：暂停中关窗也要存，否则进度白打）
        if self.state in (GameState.PLAYING, GameState.PAUSED):
            try:
                if self.state == GameState.PAUSED:
                    self.state = GameState.PLAYING
                self.save_game_state()
            except Exception as _e:
                logger.warning(f"退出保存失败: {_e}")
        pygame.quit()
        # Pydroid3/安卓上 sys.exit 有时只结束 Python 线程、SDL 活动仍挂着，
        # 表现为点了“退出”画面停在菜单、触摸无响应。安卓收尾后强制结束进程。
        if getattr(self, "is_android", False):
            try:
                os._exit(0)
            except Exception:
                pass
        try:
            sys.exit(0)
        except:
            pass

    # ==================== v2.5.5 运行时冒烟（ZOMBIE_SMOKE=1 时由 main.py 调用） ====================
    def _smoke_run(self):
        """运行时错误优先的冒烟：真实实例化游戏并跑多帧 update/draw + 一局开局，
        任何 RuntimeError/异常都会向上抛出（main.py 捕获后退出码非 0），供测试子进程判定。"""
        try:
            # 菜单态跑帧（handle_events/update/draw 全链路）
            for _i in range(20):
                self.update(0.05)
                self.draw()
            # 开局并跑帧（含世界/实体/渲染/碰撞/刷怪等全部子系统）
            try:
                self.start_game()
            except Exception as _e:
                raise RuntimeError(f"[SMOKE] start_game 异常: {_e!r}") from _e
            for _i in range(90):
                self.update(0.05)
                self.draw()
            # 触发一次渲染刷新，确保 surface 有效
            pygame.display.flip()
            print("[SMOKE] 运行时冒烟通过（20 菜单帧 + 90 对局帧）", flush=True)
        except Exception:
            import traceback
            traceback.print_exc()
            raise

    # ==================== 错误可忽略询问框（v2.2.0 / v2.2.8 三按钮+复制） ====================
    def _error_ask_hit(self, mx, my):
        """错误询问框按钮命中：返回 'ignore'/'continue'/'menu'/'copy'/None（物理像素坐标）
        v2.2.8：三按钮（忽略并静默/继续运行/返回主菜单）+ 复制错误按钮"""
        sc = getattr(self, "scale", 1.0)
        sw = getattr(self, "scaled_width", 1280)
        sh = getattr(self, "scaled_height", 720)
        bw = int(190 * sc)
        bh = int(58 * sc)
        gap = int(14 * sc)
        total = bw * 3 + gap * 2
        x0 = int(sw * 0.5 - total // 2)
        y0 = int(sh * 0.83)
        # 复制按钮（位于按钮行上方居中，小按钮）
        cbw = int(150 * sc)
        cbh = int(36 * sc)
        cbx = int(sw * 0.5 - cbw // 2)
        cby = y0 - int(48 * sc)
        if cbx <= mx <= cbx + cbw and cby <= my <= cby + cbh:
            return "copy"
        for i, act in enumerate(("ignore", "continue", "menu")):
            bx = x0 + i * (bw + gap)
            if bx <= mx <= bx + bw and y0 <= my <= y0 + bh:
                return act
        return None

    def _update_error_ask(self, dt):
        """处理错误询问框输入：Y/回车=忽略，N/ESC=继续运行，M=返回主菜单；
        触控/鼠标支持抬手确认（FINGERUP/MOUSEBUTTONUP），热区已加大；
        弹出后 error_ask_lock 秒内屏蔽按钮点击（防误触），键盘仍即时生效"""
        if getattr(self, "error_ask_lock", 0) > 0:
            self.error_ask_lock -= dt
        for ev in pygame.event.get():
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_y or ev.key == pygame.K_RETURN:
                    self.error_silencer.decide(True)
                    self.error_ask_visible = False
                elif ev.key == pygame.K_n or ev.key == pygame.K_ESCAPE:
                    self.error_silencer.decide(False)
                    self.error_ask_visible = False
                elif ev.key == pygame.K_m:
                    self._error_ask_menu()
            elif ev.type == pygame.FINGERUP or ev.type == pygame.FINGERDOWN:
                if getattr(self, "error_ask_lock", 0) > 0:
                    continue  # 防误触锁定期间忽略按钮点击
                # 触控：归一化坐标(0~1) → 物理像素；UP 抬手确认，DOWN 兜底（无UP设备）
                mx = ev.x * self.scaled_width
                my = ev.y * self.scaled_height
                act = self._error_ask_hit(mx, my)
                if act is not None:
                    self._apply_error_ask_choice(act)
            elif ev.type == pygame.MOUSEBUTTONUP or ev.type == pygame.MOUSEBUTTONDOWN:
                if getattr(self, "error_ask_lock", 0) > 0:
                    continue  # 防误触锁定期间忽略按钮点击
                act = self._error_ask_hit(*ev.pos)
                if act is not None:
                    self._apply_error_ask_choice(act)

    def _apply_error_ask_choice(self, act):
        """v2.2.8 统一处理错误弹窗按钮动作"""
        if act == "ignore":
            self.error_silencer.decide(True)
            self.error_ask_visible = False
        elif act == "continue":
            self.error_silencer.decide(False)
            self.error_ask_visible = False
        elif act == "menu":
            self._error_ask_menu()
        elif act == "copy":
            self._error_ask_copy()

    def _error_ask_menu(self):
        """v2.2.8 返回主菜单：保存对局并回到菜单"""
        try:
            self.error_ask_visible = False
            self.error_silencer.decide(False)
            if self.state == GameState.PLAYING:
                self.save_game_state()
            self.state = GameState.MENU
            logger.info("错误弹窗：返回主菜单")
        except Exception:
            try:
                self.state = GameState.MENU
            except Exception:
                pass

    def _error_ask_copy(self):
        """v2.2.8 复制错误内容到剪贴板（pygame.scrap 尽力而为；失败提示日志路径）"""
        info = getattr(self, "error_ask_pending", {}) or {}
        txt = "错误: " + str(info.get("message", "")) + "\n" + str(info.get("trace", ""))
        copied = False
        # v2.3.3：Android 无 pygame.scrap——用 find_spec 探测，
        # 属性访问/直接 import 都会触发 "No module named 'pygame.scrap'" RuntimeWarning
        try:
            import importlib.util
            if importlib.util.find_spec("pygame.scrap") is not None:
                import pygame.scrap as _scrap
                _scrap.init()
                _scrap.set_mode(_scrap.SCRAP_CLIPBOARD)
                _scrap.put(_scrap.SCRAP_TEXT, txt.encode("utf-8"))
                copied = True
        except Exception:
            copied = False
        try:
            self.floating_texts.append(FloatingText(
                self.player.x, self.player.y - 40,
                "错误已复制到剪贴板" if copied else f"复制失败，完整日志: {info.get('log_path', 'data/game_error.log')}",
                color=(120, 230, 140) if copied else (240, 200, 60), lifetime=2.0))
        except Exception:
            pass

    def _draw_error_ask(self, info):
        """绘制错误询问框（v2.2.7：完整错误日志展示+日志保存路径提示+绘制兜底）
        - 文本可复制：完整 traceback 已强制写入 data/game_error.log，弹窗显示路径
        - 每次错误都弹窗；忽略=同类静默，继续运行=仅本次
        - 绘制兜底：任何异常用最基础矩形+系统字体重绘，保证弹窗可见（防隐形卡死）"""
        info = info or {}
        sc = getattr(self, "scale", 1.0)
        sw = getattr(self, "scaled_width", 1280)
        sh = getattr(self, "scaled_height", 720)
        try:
            ov = _sc.overlay("error_ask", (sw, sh))
            if ov is None:
                raise RuntimeError("no overlay")
            ov.fill((0, 0, 0, 175))
            self.screen.blit(ov, (0, 0))
        except Exception:
            pass
        try:
            msg = info.get("message", "未知错误")
            trace_txt = info.get("trace", "")
            log_path = info.get("log_path", "")
            title_txt = "检测到错误，是否继续游戏？"
            try:
                title = self.font_title.render(title_txt, True, (255, 200, 60))
                self.screen.blit(title, title.get_rect(center=(sw // 2, int(sh * 0.24))))
            except Exception:
                title = pygame.font.Font(None, 40).render(title_txt, True, (255, 200, 60))
                self.screen.blit(title, title.get_rect(center=(sw // 2, int(sh * 0.24))))
            # 错误信息：消息 + 最近若干行 trace（滚动首屏；完整见日志文件）
            lines = [("错误: " + str(msg))[:100]]
            tr_lines = [l[:100] for l in trace_txt.split("\n") if l.strip()][-10:]
            lines.extend(tr_lines)
            if log_path:
                lines.append(f"完整日志已保存: {log_path}（可打开复制）")
            yy = int(sh * 0.30)
            step = max(20, int(22 * sc))
            for ln in lines[:12]:
                try:
                    ts = self.font.render(ln, True, (255, 140, 140))
                except Exception:
                    ts = pygame.font.Font(None, 22).render(ln, True, (255, 140, 140))
                self.screen.blit(ts, ts.get_rect(center=(sw // 2, yy)))
                yy += step
            hint_txt = "Y/回车=忽略静默  N/ESC=继续运行  M=返回主菜单（弹窗将停留，可安心操作）"
            try:
                hint = self.font.render(hint_txt, True, (180, 180, 180))
            except Exception:
                hint = pygame.font.Font(None, 22).render(hint_txt, True, (180, 180, 180))
            self.screen.blit(hint, hint.get_rect(center=(sw // 2, int(sh * 0.775))))
            # v2.2.8 三按钮 + 复制按钮
            bw = int(190 * sc)
            bh = int(58 * sc)
            gap = int(14 * sc)
            total = bw * 3 + gap * 2
            x0 = int(sw * 0.5 - total // 2)
            y0 = int(sh * 0.83)
            cbw = int(150 * sc)
            cbh = int(36 * sc)
            cbx = int(sw * 0.5 - cbw // 2)
            cby = y0 - int(48 * sc)
            pygame.draw.rect(self.screen, (70, 80, 140), (cbx, cby, cbw, cbh), border_radius=10)
            try:
                cbt = self.font.render("复制错误", True, (230, 230, 255))
            except Exception:
                cbt = pygame.font.Font(None, 24).render("复制错误", True, (230, 230, 255))
            self.screen.blit(cbt, cbt.get_rect(center=(cbx + cbw // 2, cby + cbh // 2)))
            lock = getattr(self, "error_ask_lock", 0)
            btns = [("忽略并静默", (40, 160, 90), "ignore"),
                    ("继续运行", (200, 90, 70), "continue"),
                    ("返回主菜单", (110, 110, 150), "menu")]
            for i, (bt, col, act) in enumerate(btns):
                bx = x0 + i * (bw + gap)
                if lock > 0:
                    col = tuple(max(0, c - 60) for c in col)
                pygame.draw.rect(self.screen, col, (bx, y0, bw, bh), border_radius=12)
                try:
                    bt_s = self.font.render(bt, True, (255, 255, 255))
                except Exception:
                    bt_s = pygame.font.Font(None, 24).render(bt, True, (255, 255, 255))
                self.screen.blit(bt_s, bt_s.get_rect(center=(bx + bw // 2, y0 + bh // 2)))
            if lock > 0:
                try:
                    lt = self.font.render(f"请稍候 {max(1, int(lock) + 1)} 秒…（防误触）", True, (255, 220, 80))
                except Exception:
                    lt = pygame.font.Font(None, 24).render(f"请稍候 {max(1, int(lock) + 1)} 秒…（防误触）", True, (255, 220, 80))
                self.screen.blit(lt, lt.get_rect(center=(sw // 2, int(sh * 0.80))))
        except Exception:
            # 最后兜底：极简系统字体渲染，保证弹窗可见可操作
            try:
                pygame.draw.rect(self.screen, (20, 20, 20), (0, 0, sw, sh))
                f = pygame.font.Font(None, 30)
                for i, ln in enumerate([str(info.get("message", "错误")),
                                        "Y=忽略  N=继续",
                                        "完整日志: " + str(info.get("log_path", "data/game_error.log"))]):
                    t = f.render(ln[:80], True, (255, 255, 255))
                    self.screen.blit(t, (30, int(sh * 0.3) + i * 36))
            except Exception:
                pass

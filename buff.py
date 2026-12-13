#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用Buff系统 - 支持正面buff和负面debuff，玩家和僵尸共用"""
import math
from enum import Enum
from config import *


# v2.8.4：BUFF_CONFIGS 本身也以数据库为准合并（缺行/异常保留内置值）
try:
    from gamedata import db as _gdb
    for _bk in list(BUFF_CONFIGS.keys()):
        try:
            BUFF_CONFIGS[_bk] = _gdb.buff(_bk, fallback=BUFF_CONFIGS[_bk])
        except Exception:
            pass
except Exception:
    pass


class BuffType(Enum):
    # === 正面 Buff ===
    SPEED_BOOST = "speed_boost"       # 加速
    DAMAGE_BOOST = "damage_boost"     # 伤害提升
    HASTE = "haste"                   # 急速（攻速+换弹加速）
    SHIELD = "shield"                 # 护盾（减伤）
    REGEN = "regen"                   # 生命恢复
    INVINCIBLE = "invincible"         # 无敌
    BERSERK = "berserk"               # 狂暴（攻速翻倍，受伤增加）
    IRON_SKIN = "iron_skin"           # 铁皮（护甲提升）
    LUCKY = "lucky"                   # 幸运（暴击率提升）
    RAGE = "rage"                     # 怒火（击杀后短暂增伤）
    VAMPIRE = "vampire"               # 吸血鬼（攻击吸血）
    GOLD_RUSH = "gold_rush"           # 淘金热（经验获取提升）
    SHADOW_STEP = "shadow_step"       # 暗影步（闪避率提升）
    FROST_WEAPON = "frost_weapon"     # 冰霜武器（攻击减速）
    POISON_WEAPON = "poison_weapon"   # 剧毒武器（攻击中毒）
    FIRE_WEAPON = "fire_weapon"       # 火焰武器（攻击灼烧）
    WEAKNESS = "weakness"             # 虚弱（伤害降低）
    NIRVANA = "nirvana"               # 涅槃（v2.10.6 主动技能「涅槃残响」的 30 秒神性）

    # === 负面 Debuff ===
    BLEED = "bleed"                   # 流血（持续掉血）
    FRACTURE = "fracture"             # 骨折（移动减速）
    BURN = "burn"                     # 燃烧（持续掉血+伤害加深）
    FREEZE = "freeze"                 # 冻结（无法移动）
    POISON = "poison"                 # 中毒（持续掉血）
    SLOW = "slow"                     # 减速
    WEAKEN = "weaken"                 # 虚弱（伤害降低）
    STUN = "stun"                     # 眩晕（无法行动）
    # === 新增正面Buff ===
    EMPOWER = "empower"               # 强化（下次攻击伤害x3）
    GHOST = "ghost"                   # 幽灵化（半透明+穿越敌人）
    THORNS = "thorns"                 # 荆棘（反伤50%）
    BLOOD_FRENZY = "blood_frenzy"     # 血怒（血量越低伤害越高）
    # === 新增负面Debuff ===
    CORROSION = "corrosion"           # 腐蚀（护甲归零+持续伤害）
    FEAR = "fear"                     # 恐惧（无法攻击+随机移动）
    CURSE = "curse"                   # 诅咒（受伤+50%+治疗-50%）
    MARK = "mark"                     # 标记（受到暴击伤害+100%）
    RADIATION = "radiation"           # 核辐射（持续掉血，对僵尸/玩家都生效）


# Buff 预设配置
BUFF_CONFIGS = {
    BuffType.SPEED_BOOST: {
        "name": "加速", "icon": "[E]", "color": LIME, "is_debuff": False,
        "desc": "移动速度提升50%",
        "speed_mult": 1.5,
    },
    BuffType.DAMAGE_BOOST: {
        "name": "伤害提升", "icon": "[S]", "color": ORANGE, "is_debuff": False,
        "desc": "造成伤害提升100%",
        "damage_mult": 2.0,
    },
    BuffType.HASTE: {
        "name": "急速", "icon": "[T]", "color": YELLOW, "is_debuff": False,
        "desc": "攻击速度和换弹速度提升40%",
        "attack_speed_mult": 1.4, "reload_speed_mult": 1.4,
    },
    # v2.10.6 涅槃残响专用：30 秒神性（与技能描述逐条对齐，别再用 4 个普通 buff 拼）
    BuffType.NIRVANA: {
        "name": "涅槃", "icon": "[NIRV]", "color": (255, 226, 140), "is_debuff": False,
        "desc": "伤害×2、攻速+80%、移速+40%、受到伤害-50%",
        "damage_mult": 2.0, "attack_speed_mult": 1.8, "reload_speed_mult": 1.8,
        "speed_mult": 1.4, "damage_taken_mult": 0.5,
    },
    BuffType.SHIELD: {
        "name": "护盾", "icon": "[SHLD]", "color": BLUE, "is_debuff": False,
        "desc": "受到伤害降低50%",
        "damage_taken_mult": 0.5,
    },
    BuffType.REGEN: {
        "name": "恢复", "icon": "+", "color": GREEN, "is_debuff": False,
        "desc": "每秒恢复5%最大生命值",
        "tick_interval": 1.0, "heal_percent": 0.05,
    },
    BuffType.INVINCIBLE: {
        "name": "无敌", "icon": "*", "color": GOLD, "is_debuff": False,
        "desc": "免疫所有伤害",
        "damage_taken_mult": 0.0,
    },
    BuffType.BERSERK: {
        "name": "狂暴", "icon": "[FIRE]", "color": CRIMSON, "is_debuff": False,
        "desc": "攻速翻倍，移动速度+20%，但受到伤害+30%",
        "attack_speed_mult": 2.0, "speed_mult": 1.2, "damage_taken_mult": 1.3,
    },
    BuffType.IRON_SKIN: {
        "name": "铁皮", "icon": "[SHLD]", "color": GRAY, "is_debuff": False,
        "desc": "受到伤害降低30%",
        "damage_taken_mult": 0.7,
    },
    BuffType.LUCKY: {
        "name": "幸运", "icon": "[*]", "color": YELLOW, "is_debuff": False,
        "desc": "暴击率提升20%",
        "crit_chance_add": 0.2,
    },
    # === Debuff ===
    BuffType.BLEED: {
        "name": "流血", "icon": "[BLD]", "color": BLOOD_RED, "is_debuff": True,
        "desc": "每 0.5 秒流失 7 点生命",
        "tick_interval": 0.5, "tick_damage": 7,
        "fx_particle": BLOOD_RED, "fx_rate": 0.15, "fx_count": 3, "fx_size": (4, 8),
        "fx_mode": "splatter", "screen_flash": (180, 30, 30, 30), "screen_shake": 2,
    },
    BuffType.FRACTURE: {
        "name": "骨折", "icon": "[BONE]", "color": GRAY, "is_debuff": True,
        "desc": "移动速度降低50%",
        "speed_mult": 0.5,
        "fx_particle": (180, 180, 180), "fx_rate": 0.3, "fx_count": 1, "fx_size": (3, 5),
        "fx_mode": "attached", "limp_animation": True,
    },
    BuffType.BURN: {
        "name": "燃烧", "icon": "[FIRE]", "color": FIRE_ORANGE, "is_debuff": True,
        "desc": "每 0.5 秒流失 9 点生命，受到伤害+20%",
        "tick_interval": 0.5, "tick_damage": 9, "damage_taken_mult": 1.2,
        "fx_particle": FIRE_ORANGE, "fx_rate": 0.08, "fx_count": 5, "fx_size": (8, 16),
        "fx_second_color": FIRE_YELLOW, "fx_mode": "attached", "fx_attached_lift": True,
        "screen_flash": (200, 100, 20, 25), "screen_shake": 3, "aura_color": FIRE_ORANGE,
    },
    BuffType.FREEZE: {
        "name": "冻结", "icon": "[ICE]", "color": CYAN, "is_debuff": True,
        "desc": "无法移动和攻击",
        "speed_mult": 0.0, "stunned": True,
        "fx_particle": CYAN, "fx_rate": 0.2, "fx_count": 2, "fx_size": (3, 6),
        "fx_mode": "attached", "fx_attached_lift": False, "screen_tint": (100, 180, 255, 40), "aura_color": CYAN, "frozen_overlay": True,
    },
    BuffType.POISON: {
        "name": "中毒", "icon": "[X]", "color": POISON_GREEN, "is_debuff": True,
        "desc": "每秒流失 8 点生命，移动速度-20%",
        "tick_interval": 1.0, "tick_damage": 8, "speed_mult": 0.8,
        "fx_particle": POISON_GREEN, "fx_rate": 0.25, "fx_count": 2, "fx_size": (5, 10),
        "fx_mode": "attached", "fx_attached_lift": True, "aura_color": POISON_GREEN,
    },
    BuffType.SLOW: {
        "name": "减速", "icon": "[SLOW]", "color": TEAL, "is_debuff": True,
        "desc": "移动速度降低40%",
        "speed_mult": 0.6,
    },
    BuffType.WEAKEN: {
        "name": "虚弱", "icon": "[BRKN]", "color": PURPLE, "is_debuff": True,
        "desc": "造成伤害降低30%",
        "damage_mult": 0.7,
    },
    BuffType.STUN: {
        "name": "眩晕", "icon": "[STUN]", "color": YELLOW, "is_debuff": True,
        "desc": "无法行动",
        "speed_mult": 0.0, "stunned": True,
        "fx_particle": YELLOW, "fx_rate": 0.1, "fx_count": 3, "fx_size": (4, 8),
        "fx_mode": "attached", "stars_above_head": True,
    },
    BuffType.EMPOWER: {
        "name": "强化", "icon": "[GLW]", "color": GOLD, "is_debuff": False,
        "desc": "下次攻击伤害提升200%",
        "damage_mult": 3.0, "consume_on_attack": True,
    },
    BuffType.GHOST: {
        "name": "幽灵化", "icon": "[GHST]", "color": CYAN, "is_debuff": False,
        "desc": "半透明，穿越敌人，受到伤害-40%",
        "damage_taken_mult": 0.6, "ghost_mode": True,
    },
    BuffType.THORNS: {
        "name": "荆棘", "icon": "[CACT]", "color": LIME, "is_debuff": False,
        "desc": "受到近战攻击时反弹50%伤害",
        "thorns_damage": 0.5,
    },
    BuffType.BLOOD_FRENZY: {
        "name": "血怒", "icon": "[BLD]", "color": CRIMSON, "is_debuff": False,
        "desc": "血量越低伤害越高，最多+100%",
        "blood_frenzy": True,
    },
    BuffType.CORROSION: {
        "name": "腐蚀", "icon": "[CHEM]", "color": LIME, "is_debuff": True,
        "desc": "护甲归零，每秒受到8点伤害",
        "tick_interval": 1.0, "tick_damage": 8, "armor_mult": 0.0,
        "fx_particle": LIME, "fx_rate": 0.12, "fx_count": 4, "fx_size": (4, 9),
        "fx_mode": "attached", "fx_attached_lift": True, "aura_color": LIME, "armor_shatter": True,
    },
    BuffType.FEAR: {
        "name": "恐惧", "icon": "[FEAR]", "color": PURPLE, "is_debuff": True,
        "desc": "无法攻击，随机方向移动",
        "attack_speed_mult": 0.0, "fear_move": True,
        "fx_particle": PURPLE, "fx_rate": 0.15, "fx_count": 3, "fx_size": (5, 10),
        "fx_mode": "attached", "screen_tint": (120, 40, 180, 35), "tremble": True,
    },
    BuffType.CURSE: {
        "name": "诅咒", "icon": "[X]", "color": PURPLE, "is_debuff": True,
        "desc": "受到伤害+50%，治疗效果-50%",
        "damage_taken_mult": 1.5, "heal_mult": 0.5,
        "fx_particle": (80, 20, 120), "fx_rate": 0.2, "fx_count": 2, "fx_size": (4, 8),
        "fx_mode": "attached", "fx_attached_lift": True, "aura_color": (80, 20, 120), "dark_aura": True,
    },
    BuffType.RADIATION: {
        "name": "核辐射", "icon": "[RAD]", "color": (150, 240, 90), "is_debuff": True,
        "desc": "每 0.6 秒流失 8 点生命，受到伤害+15%",
        "tick_interval": 0.6, "tick_damage": 8, "damage_taken_mult": 1.15,
        "fx_particle": (150, 240, 90), "fx_rate": 0.12, "fx_count": 3, "fx_size": (4, 9),
        "fx_mode": "attached", "fx_attached_lift": True,
        "screen_tint": (120, 200, 60, 18), "aura_color": (150, 240, 90),
    },
    BuffType.MARK: {
        "name": "标记", "icon": "[TGT]", "color": RED, "is_debuff": True,
        "desc": "受到暴击伤害+100%",
        "crit_taken_mult": 2.0,
        "fx_particle": RED, "fx_rate": 0.25, "fx_count": 1, "fx_size": (3, 6),
        "fx_mode": "attached", "mark_above_head": True,
    },
}


class Buff:
    """单个Buff实例"""
    def __init__(self, buff_type, duration=None, stacks=1):
        self.buff_type = buff_type
        self.config = BUFF_CONFIGS[buff_type]
        # v2.8.4 数据与行为分离：以数据库 buffs 表为准，缺失/异常回退内置值
        try:
            from gamedata import db as _gdb
            self.config = _gdb.buff(buff_type, fallback=self.config)
        except Exception:
            pass
        self.name = self.config["name"]
        self.icon = self.config["icon"]
        self.color = self.config["color"]
        self.is_debuff = self.config["is_debuff"]
        self.description = self.config["desc"]
        self.duration = duration  # None = 永久
        self.remaining = duration
        self.stacks = stacks
        self.tick_timer = 0

    def refresh(self, duration=None):
        """刷新持续时间"""
        if duration is not None:
            self.remaining = duration
        elif self.duration is not None:
            self.remaining = self.duration

    def add_stack(self):
        """叠加层数"""
        self.stacks += 1

    def is_expired(self):
        return self.duration is not None and self.remaining <= 0

    def get_effect(self, key, default=1.0):
        """获取效果值（乘区），受层数影响"""
        val = self.config.get(key, default)
        if key in ("speed_mult", "damage_mult", "attack_speed_mult",
                   "reload_speed_mult", "damage_taken_mult"):
            # 乘区效果：多层时非线性叠加（1 + (val-1)*stacks）
            return 1.0 + (val - 1.0) * self.stacks
        return val

    def get_flat_effect(self, key, default=0.0):
        """获取扁平加成效果，受层数影响"""
        val = self.config.get(key, default)
        return val * self.stacks


# v2.5.0 控制类 debuff（连续硬控免疫窗口 2 秒）
CONTROL_DEBUFFS = frozenset((BuffType.STUN, BuffType.FREEZE, BuffType.FEAR))


class BuffManager:
    """Buff管理器 - 玩家和僵尸共用"""
    def __init__(self):
        self.buffs = {}  # {BuffType: Buff}
        # v2.5.0 debuff 免疫窗口：控制类 debuff 结束后 2 秒内免疫同种
        self._clock = 0.0
        self._ctrl_end = {}

    def add_buff(self, buff_type, duration=None, stacks=1):
        """添加buff，已存在则刷新时间+叠加层数。
        返回 True=成功添加/刷新；False=免疫窗口内被拒绝（防连续硬控）"""
        if buff_type in CONTROL_DEBUFFS:
            _cd = self._clock - self._ctrl_end.get(buff_type, -999.0)
            if _cd < 2.0:
                return False  # 免疫窗口：同种控制 debuff 刚结束，短暂免疫
        if buff_type in self.buffs:
            self.buffs[buff_type].refresh(duration)
            self.buffs[buff_type].stacks = min(
                self.buffs[buff_type].stacks + stacks, 5)
        else:
            self.buffs[buff_type] = Buff(buff_type, duration, stacks)
        return True

    def remove_buff(self, buff_type):
        if buff_type in self.buffs:
            del self.buffs[buff_type]

    def has_buff(self, buff_type):
        return buff_type in self.buffs

    def get_buff(self, buff_type):
        return self.buffs.get(buff_type)

    def update(self, dt, entity):
        """
        更新所有buff，处理tick伤害/治疗
        entity需要有 hp, max_hp, take_damage(), heal() 方法
        返回：(damage_dealt, damage_events) 其中 damage_events 是 [(damage, type_name), ...]
        """
        self._clock += dt  # v2.5.0 免疫窗口时钟
        damage_dealt = 0
        damage_events = []  # [(damage, type_name), ...]
        expired = []
        # buff类型到伤害类型的映射
        type_map = {
            "burn": "fire",
            "poison": "poison",
            "bleed": "bleed",
            "corrosion": "corrosion",
            "radiation": "radiation",
            "freeze": "freeze",
        }
        for btype, buff in list(self.buffs.items()):
            if buff.duration is not None:
                buff.remaining -= dt
            # 处理tick效果
            tick_interval = buff.config.get("tick_interval", 0)
            if tick_interval > 0:
                buff.tick_timer -= dt
                if buff.tick_timer <= 0:
                    buff.tick_timer = tick_interval
                    # 持续伤害
                    dmg_pct = buff.config.get("damage_percent", 0)
                    tick_dmg = buff.config.get("tick_damage", 0)
                    dmg = 0
                    if dmg_pct > 0 and hasattr(entity, 'max_hp'):
                        dmg += entity.max_hp * dmg_pct * buff.stacks
                    if tick_dmg > 0:
                        dmg += tick_dmg * buff.stacks
                    # v2.9.14：所有持续/魔法伤害改为固定值；即便策划日后
                    # 又加了 damage_percent，Boss 也按「每跳最多 0.2% 最大血」
                    # 限幅，杜绝 6000 血 Boss 被烫 3 下就没。
                    if dmg > 0 and getattr(entity, "is_boss", False):
                        _cap = max(1.0, float(getattr(entity, "max_hp", 100)) * 0.002)
                        dmg = min(dmg, _cap * max(1, buff.stacks))
                    # v2.9.42：核辐射 / 剧毒 / 流血 对**玩家**改为不致死 ——
                    # 最多把你压到 1 点血，留一口气让你自己走开或吃药。
                    # 旧版这几条 DOT 能直接把人耗死，而玩家在被辐射区/毒雾
                    # 裹住时往往已经没得选，等于白给一局。
                    # 敌人不受影响（否则毒/火流派对僵尸直接失效）。
                    _nonlethal = btype in (BuffType.RADIATION, BuffType.POISON,
                                           BuffType.BLEED)
                    if dmg > 0 and _nonlethal and not (hasattr(entity, "enemy_type")
                                                     or getattr(entity, "is_enemy", False)):
                        try:
                            _hp_now = float(getattr(entity, "hp", 1.0))
                            dmg = min(float(dmg), max(0.0, _hp_now - 1.0))
                        except (TypeError, ValueError):
                            pass
                        if dmg < 1:
                            dmg = 0
                    if dmg > 0 and hasattr(entity, 'take_damage'):
                        dmg = max(1, int(dmg + 0.999))  # DOT伤害向上取整至少1点
                        entity.take_damage(dmg, damage_type="dot")
                        damage_dealt += dmg
                        dmg_type = type_map.get(btype.name.lower(), "dot")
                        damage_events.append((dmg, dmg_type))
                    # 持续治疗
                    heal_pct = buff.config.get("heal_percent", 0)
                    if heal_pct > 0 and hasattr(entity, 'max_hp') and hasattr(entity, 'heal'):
                        entity.heal(entity.max_hp * heal_pct * buff.stacks)
            if buff.is_expired():
                expired.append(btype)
        for btype in expired:
            del self.buffs[btype]
            # v2.5.0 控制类 debuff 到期：记录免疫窗口起点
            if btype in CONTROL_DEBUFFS:
                self._ctrl_end[btype] = self._clock
        return damage_dealt, damage_events

    # === 效果计算（所有乘区相乘）===
    def get_speed_mult(self):
        mult = 1.0
        for buff in self.buffs.values():
            mult *= buff.get_effect("speed_mult", 1.0)
        return mult

    def get_damage_mult(self):
        mult = 1.0
        for buff in self.buffs.values():
            mult *= buff.get_effect("damage_mult", 1.0)
        return mult

    def get_attack_speed_mult(self):
        mult = 1.0
        for buff in self.buffs.values():
            mult *= buff.get_effect("attack_speed_mult", 1.0)
        return mult

    def get_reload_speed_mult(self):
        mult = 1.0
        for buff in self.buffs.values():
            mult *= buff.get_effect("reload_speed_mult", 1.0)
        return mult

    def get_damage_taken_mult(self):
        mult = 1.0
        for buff in self.buffs.values():
            mult *= buff.get_effect("damage_taken_mult", 1.0)
        return mult

    def get_crit_chance_add(self):
        add = 0.0
        for buff in self.buffs.values():
            add += buff.get_flat_effect("crit_chance_add", 0.0)
        return add

    def is_stunned(self):
        for buff in self.buffs.values():
            if buff.config.get("stunned", False):
                return True
        return False

    def is_frozen(self):
        return BuffType.FREEZE in self.buffs

    def is_burning(self):
        return BuffType.BURN in self.buffs

    def is_bleeding(self):
        return BuffType.BLEED in self.buffs

    def get_active_buffs(self):
        """返回所有激活的buff列表"""
        return list(self.buffs.values())

    def clear(self):
        self.buffs.clear()

    def clear_debuffs(self):
        """清除所有负面buff"""
        to_remove = [bt for bt, b in self.buffs.items() if b.is_debuff]
        for bt in to_remove:
            del self.buffs[bt]
        return len(to_remove)

    def clear_positive_buffs(self):
        """v2.10.6：清除所有正面 buff（涅槃残响 30 秒结束后一次性清空）"""
        to_remove = [bt for bt, b in self.buffs.items() if not b.is_debuff]
        for bt in to_remove:
            del self.buffs[bt]
        return len(to_remove)

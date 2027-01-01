#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""技能系统模块 - 技能卡选择系统，带前置解锁条件、等级词条变化、属性详情"""
import random
from config import *


class Skill:
    def __init__(self, skill_type, name, description, max_level=5, current_level=0,
                 icon_color=WHITE, requires=None, is_active=False,
                 level_descriptions=None, effect_key=None, effect_per_level=None,
                 weight=1.0, base_damage=0, damage_per_level=0,
                 base_radius=0, radius_per_level=0, max_level_bonus=None,
                 is_legendary=False, preserve_requires=False, lore=None):
        self.skill_type = skill_type
        self.name = name
        self.description = description
        self.max_level = max_level
        self.current_level = current_level
        self.icon_color = icon_color
        self.requires = requires or []
        self.is_active = is_active
        self.is_legendary = is_legendary
        # v2.2.0：保留原始前置（不被依赖减弱 clamp）
        self.preserve_requires = preserve_requires
        # 等级词条：{等级: 描述}，高等级技能显示不同词条
        self.level_descriptions = level_descriptions or {}
        # 效果属性键（用于属性详情显示）
        self.effect_key = effect_key
        # 每级效果数值（用于计算属性变化）
        self.effect_per_level = effect_per_level
        # 刷新权重（爆率系统，数值越高越常见）
        self.weight = weight
        # AoE技能伤害/半径缩放
        self.base_damage = base_damage
        self.damage_per_level = damage_per_level
        self.base_radius = base_radius
        self.radius_per_level = radius_per_level
        # 满级特殊效果描述
        self.max_level_bonus = max_level_bonus
        # v2.7.0：背景介绍（技能卡详情页可滚动文本框展示）
        self.lore = lore

    def get_effective_damage(self):
        """获取当前等级的技能伤害（AoE技能）"""
        if self.current_level <= 0:
            return self.base_damage
        return self.base_damage + self.damage_per_level * self.current_level

    def get_effective_radius(self):
        """获取当前等级的技能影响半径"""
        if self.current_level <= 0:
            return self.base_radius
        return self.base_radius + self.radius_per_level * self.current_level

    def is_maxed(self):
        return self.current_level >= self.max_level

    def can_upgrade(self, player_skills):
        if self.is_maxed():
            return False
        for req_type, req_level in self.requires:
            found = False
            for ps in player_skills:
                if ps.skill_type == req_type and ps.current_level >= req_level:
                    found = True
                    break
            if not found:
                return False
        return True

    def get_description(self):
        """根据当前等级获取描述词条（高等级有不同词条）"""
        if self.current_level in self.level_descriptions:
            return self.level_descriptions[self.current_level]
        return self.description

    def get_next_level_desc(self):
        """获取下一级的效果描述词条"""
        next_lv = self.current_level + 1
        if next_lv in self.level_descriptions:
            return self.level_descriptions[next_lv]
        return self.description

    def get_effect_value(self, level=None):
        """获取指定等级的效果数值"""
        if level is None:
            level = self.current_level
        if self.effect_per_level is not None:
            return self.effect_per_level * level
        return None

    def get_stat_change_text(self):
        """获取属性变化详情文本，返回 (原属性文本, 新属性文本) 或 None"""
        if self.effect_key is None or self.effect_per_level is None:
            return None
        old_val = self.effect_per_level * self.current_level
        new_val = self.effect_per_level * (self.current_level + 1)
        key = self.effect_key
        if key == "max_hp":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "speed":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "damage":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "fire_rate":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "reload_speed":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "crit_chance":
            return (f"{5 + old_val * 100:.0f}%", f"{5 + new_val * 100:.0f}%")
        elif key == "crit_damage":
            return (f"{150 + old_val * 100:.0f}%", f"{150 + new_val * 100:.0f}%")
        elif key == "life_steal":
            return (f"{old_val * 100:.0f}%", f"{new_val * 100:.0f}%")
        elif key == "pickup_range":
            return (f"{80 + old_val:.0f}", f"{80 + new_val:.0f}")
        elif key == "exp_mult":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "cooldown":
            return (f"{100 - old_val * 100:.0f}%", f"{100 - new_val * 100:.0f}%")
        elif key == "armor":
            return (f"{old_val * 100:.0f}%", f"{new_val * 100:.0f}%")
        elif key == "dodge":
            return (f"{old_val * 100:.0f}%", f"{new_val * 100:.0f}%")
        elif key == "regen":
            return (f"{old_val * 100:.1f}%/s", f"{new_val * 100:.1f}%/s")
        elif key == "stamina":
            return (f"{100 + old_val:.0f}", f"{100 + new_val:.0f}")
        elif key == "melee_damage":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "melee_range":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "melee_speed":
            return (f"{100 + old_val * 100:.0f}%", f"{100 + new_val * 100:.0f}%")
        elif key == "melee_lifesteal":
            return (f"{old_val * 100:.0f}%", f"{new_val * 100:.0f}%")
        elif key == "berserker":
            return (f"+{old_val * 100:.0f}%", f"+{new_val * 100:.0f}%")
        elif key == "combo":
            # v2.10.7：连击不是线性叠加 —— 实现按「层数上限 + 每层增伤」双表，
            # 旧版按 effect_per_level 线性显示，2/3 级会写成 +10%/+15%（实际 8%/10%）。
            _per = [0.0, 0.05, 0.08, 0.10]
            _cap = [0, 5, 8, 10]
            _c = max(0, min(3, int(self.current_level)))
            _c2 = max(0, min(3, int(self.current_level) + 1))
            return (f"每层+{_per[_c] * 100:.0f}%（{_cap[_c]}层）",
                    f"每层+{_per[_c2] * 100:.0f}%（{_cap[_c2]}层）")
        elif key == "fearless_duration":
            # v2.7.0 无畏冲锋：持续时间 + 冷却 一起对比
            try:
                _d_old = get_fearless_charge_duration(max(1, self.current_level))
                _d_new = get_fearless_charge_duration(self.current_level + 1)
                _c_old = get_fearless_charge_cooldown(max(1, self.current_level))
                _c_new = get_fearless_charge_cooldown(self.current_level + 1)
            except Exception:
                return None
            return (f"持续{_d_old:.1f}秒·冷却{_c_old:.1f}秒", f"持续{_d_new:.1f}秒·冷却{_c_new:.1f}秒")
        return None


class SkillTree:
    def __init__(self):
        self.skills = self._create_skills()
        self.skill_points = 0
        self._skill_pool = []
        self._apply_tuning()
        # 最近升级的被动技能（倾向性）：升级某被动后，后续几次技能卡更倾向再次出现它
        self._last_upgraded_passive = None
        self._passive_boost_remaining = 0
        # v2.9.33：单人模式「战术扫描」权重下调（多人模式维持原权重）
        self.solo_mode = True
        # v2.10.6：技能树回指玩家，升级瞬间需要给玩家发状态（如镜界格挡次数）
        self.owner = None

    def _apply_tuning(self):
        """平衡调整：被动技能最高3级；减弱技能间前置依赖"""
        # 被动技能(非主动)统一 max_level=3，裁剪等级词条
        for s in self.skills:
            if not s.is_active and s.max_level > 3:
                s.max_level = 3
                if s.level_descriptions:
                    s.level_descriptions = {k: v for k, v in s.level_descriptions.items() if k <= 3}
                s.max_level_bonus = None
        # 减弱依赖：所有前置需求等级 clamp 到 1（只需拥有前置技能即可解锁后续）
        # v2.2.0 例外：VEHICLE_SUMMON 保留"生命强化满级"前置（preserve_requires）
        for s in self.skills:
            if s.requires and not getattr(s, "preserve_requires", False):
                s.requires = [(rt, 1) for rt, _ in s.requires]

    def _create_skills(self):
        _skills = [
            # === 被动技能 ===
            Skill(SkillType.HEALTH_UP, "生命强化", "最大生命值+20%", 99, icon_color=RED,
                  level_descriptions={1: "体魄强健：最大生命+20%", 2: "钢筋铁骨：最大生命+40%",
                                      3: "铜皮铁骨：最大生命+60%", 4: "不灭之躯：最大生命+80%",
                                      5: "泰坦血脉：最大生命+100%"},
                  effect_key="max_hp", effect_per_level=0.2),
            Skill(SkillType.SPEED_UP, "速度强化", "移动速度+10%", 99, icon_color=GREEN,
                  level_descriptions={1: "疾步：移动速度+10%", 2: "风行者：移动速度+20%",
                                      3: "闪电疾走：移动速度+30%", 4: "瞬息千里：移动速度+40%",
                                      5: "幻影步法：移动速度+50%"},
                  effect_key="speed", effect_per_level=0.1),
            Skill(SkillType.DAMAGE_UP, "伤害强化", "武器伤害+15%", 99, icon_color=ORANGE,
                  level_descriptions={1: "锐利：武器伤害+15%", 2: "锋刃：武器伤害+30%",
                                      3: "破甲：武器伤害+45%", 4: "毁灭：武器伤害+60%",
                                      5: "湮灭：武器伤害+75%"},
                  effect_key="damage", effect_per_level=0.15),
            Skill(SkillType.FIRE_RATE_UP, "射速强化", "攻击速度+10%", 99, icon_color=YELLOW,
                  level_descriptions={1: "快手：攻击速度+10%", 2: "连发：攻击速度+20%",
                                      3: "弹幕：攻击速度+30%", 4: "倾泻：攻击速度+40%",
                                      5: "风暴：攻击速度+50%"},
                  effect_key="fire_rate", effect_per_level=0.1, requires=[(SkillType.DAMAGE_UP, 1)]),
            Skill(SkillType.RELOAD_SPEED, "快速换弹", "换弹速度+15%", 99, icon_color=CYAN,
                  requires=[(SkillType.FIRE_RATE_UP, 1)],
                  level_descriptions={1: "熟练装填：换弹速度+15%", 2: "战术换弹：换弹速度+30%",
                                      3: "极速装填：换弹速度+45%", 4: "闪电换弹：换弹速度+60%",
                                      5: "弹匣大师：换弹速度+75%"},
                  effect_key="reload_speed", effect_per_level=0.15),
            Skill(SkillType.CRIT_CHANCE, "暴击率", "暴击几率+5%", 99, icon_color=PURPLE,
                  requires=[(SkillType.DAMAGE_UP, 1)],
                  level_descriptions={1: "精准：暴击率+5%", 2: "致命：暴击率+10%",
                                      3: "绝杀：暴击率+15%", 4: "死神之眼：暴击率+20%",
                                      5: "必中要害：暴击率+25%"},
                  effect_key="crit_chance", effect_per_level=0.05),
            Skill(SkillType.CRIT_DAMAGE, "暴击伤害", "暴击伤害+25%", 99, icon_color=PURPLE,
                  requires=[(SkillType.CRIT_CHANCE, 1)],
                  level_descriptions={1: "重击：暴击伤害+25%", 2: "重创：暴击伤害+50%",
                                      3: "致命一击：暴击伤害+75%", 4: "毁天灭地：暴击伤害+100%",
                                      5: "诸神黄昏：暴击伤害+125%"},
                  effect_key="crit_damage", effect_per_level=0.25),
            Skill(SkillType.LIFE_STEAL, "生命偷取", "造成伤害的3%转化为生命", 99, icon_color=RED,
                  requires=[(SkillType.HEALTH_UP, 1)],
                  level_descriptions={1: "吸血：伤害3%回血", 2: "汲取：伤害6%回血",
                                      3: "血祭：伤害9%回血", 4: "血怒：伤害12%回血",
                                      5: "血魔：伤害15%回血"},
                  effect_key="life_steal", effect_per_level=0.03),
            Skill(SkillType.PICKUP_RANGE, "拾取范围", "经验/道具拾取范围+25", 99, icon_color=CYAN,
                  requires=[(SkillType.SPEED_UP, 1)],
                  level_descriptions={1: "磁吸：拾取范围+25", 2: "引力：拾取范围+50",
                                      3: "黑洞：拾取范围+75", 4: "奇点：拾取范围+100",
                                      5: "万物归宗：拾取范围+125"},
                  effect_key="pickup_range", effect_per_level=25),
            Skill(SkillType.EXP_BOOST, "经验加成", "获得经验+15%", 99, icon_color=CYAN,
                  requires=[(SkillType.PICKUP_RANGE, 1)],
                  level_descriptions={1: "好学：经验+15%", 2: "勤奋：经验+30%",
                                      3: "顿悟：经验+45%", 4: "开窍：经验+60%",
                                      5: "醍醐灌顶：经验+75%"},
                  effect_key="exp_mult", effect_per_level=0.15),
            Skill(SkillType.COOLDOWN_REDUCTION, "冷却缩减", "技能冷却-10%", 99, icon_color=BLUE,
                  requires=[(SkillType.FIRE_RATE_UP, 1)],
                  level_descriptions={1: "冷静：技能冷却-10%", 2: "迅捷：技能冷却-20%",
                                      3: "极速：技能冷却-30%", 4: "瞬发：技能冷却-40%",
                                      5: "无冷却：技能冷却-50%"},
                  effect_key="cooldown", effect_per_level=0.1),
            Skill(SkillType.ARMOR_UP, "魔法抗性强化", "魔法/爆炸/元素伤害-5%（每级）", 99, icon_color=GRAY,
                  level_descriptions={1: "皮甲：魔法/爆炸/元素伤害-5%", 2: "锁甲：-10%",
                                      3: "板甲：-15%", 4: "重甲：-20%",
                                      5: "金刚不坏：-25%"},
                  effect_key="armor", effect_per_level=0.05, requires=[(SkillType.HEALTH_UP, 1)]),
            Skill(SkillType.REGENERATION, "生命恢复", "每秒恢复1%最大生命值", 99, icon_color=GREEN,
                  requires=[(SkillType.HEALTH_UP, 2)],
                  level_descriptions={1: "自愈：每秒回血1%", 2: "恢复：每秒回血2%",
                                      3: "再生：每秒回血3%", 4: "不死：每秒回血4%",
                                      5: "永生：每秒回血5%"},
                  effect_key="regen", effect_per_level=0.01),
            Skill(SkillType.DODGE_CHANCE, "闪避", "有5%几率完全闪避攻击", 99, icon_color=LIME,
                  requires=[(SkillType.SPEED_UP, 2)],
                  level_descriptions={1: "灵巧：闪避5%", 2: "敏捷：闪避10%",
                                      3: "飘忽：闪避15%", 4: "幻影：闪避20%",
                                      5: "无形：闪避25%"},
                  effect_key="dodge", effect_per_level=0.05),
            Skill(SkillType.VAMPIRE_AURA, "吸血光环", "击杀敌人时恢复生命（每级1.2%，单次不超过3%最大生命）", 3,
                  icon_color=RUST, requires=[(SkillType.LIFE_STEAL, 2)],
                  level_descriptions={1: "血雾：击杀回血1.2%（≤3%最大生命）",
                                      2: "血潮：击杀回血2.4%（≤3%最大生命）",
                                      3: "血海：击杀回血3%（封顶）"},
                  max_level_bonus="同一次回血有 1.5 秒间隔，尸潮里也不会瞬间满血"),
            Skill(SkillType.FORTRESS, "不动堡垒", "静止不动时受到伤害-30%", 3, icon_color=TEAL,
                  requires=[(SkillType.ARMOR_UP, 2)],
                  level_descriptions={1: "原地据守：静止时受伤-30%",
                                      2: "扎稳脚跟：静止时受伤-36%",
                                      3: "不动如山：静止时受伤-42%"}),
            # v2.10.6：涅槃残响（被动·唯一 1 级，无前置）
            Skill(SkillType.NIRVANA_ECHO, "涅槃残响",
                  "「祂」留在血肉里的一声余息：命数被写死的那一刻，它会替你顶掉一次。",
                  1, icon_color=(255, 226, 140), weight=0.8,
                  level_descriptions={
                      1: "残响·初次：死不被承认。命数归零的一瞬，你仍会站起来，"
                         "并把身周 460 范围内所有普通僵尸就地清算（Boss 不受影响）——"
                         "之后那十秒，伪神的名册上读不到你的名字，骸骨也会替你多挨几下。"
                         "十秒走完，血肉开始归还，你只剩最后一口气。"},
                  max_level_bonus="每局一次：有些门，只为你开一次。",
                  lore="观察者档案·第 41 号：「祂走的时候什么都没留下，除了一声回响。"
                       "第一个从死亡里走回来的人说，那十秒里她听得见自己的骨头在替她数数。"
                       "之后她再没提过，那十秒看见了什么。」"),
            # === 近战专属技能 ===
            Skill(SkillType.MELEE_DAMAGE, "近战精通", "近战武器伤害+25%", 5, icon_color=CRIMSON,
                  level_descriptions={1: "利刃：近战伤害+25%", 2: "嗜血：近战伤害+50%",
                                      3: "狂暴：近战伤害+75%", 4: "屠戮：近战伤害+100%",
                                      5: "战神：近战伤害+150%"},
                  effect_key="melee_damage", effect_per_level=0.25),
            Skill(SkillType.MELEE_RANGE, "长臂", "近战攻击范围+15%", 3, icon_color=ORANGE,
                  requires=[(SkillType.MELEE_DAMAGE, 1)],
                  level_descriptions={1: "伸展：近战范围+15%", 2: "长臂：近战范围+30%",
                                      3: "触不可及：近战范围+45%"},
                  effect_key="melee_range", effect_per_level=0.15),
            Skill(SkillType.MELEE_SPEED, "疾风斩", "近战攻击速度+20%", 3, icon_color=YELLOW,
                  requires=[(SkillType.MELEE_DAMAGE, 1)],
                  level_descriptions={1: "快斩：近战攻速+20%", 2: "疾风：近战攻速+40%",
                                      3: "残影：近战攻速+60%"},
                  effect_key="melee_speed", effect_per_level=0.2),
            Skill(SkillType.MELEE_LIFESTEAL, "吸血斩", "近战攻击造成伤害的10%转化为生命", 3, icon_color=RED,
                  requires=[(SkillType.MELEE_DAMAGE, 2)],
                  level_descriptions={1: "吸血：10%生命偷取", 2: "嗜血：20%生命偷取",
                                      3: "汲取：30%生命偷取"},
                  effect_key="melee_lifesteal", effect_per_level=0.1),
            Skill(SkillType.BERSERKER, "狂暴", "生命值低于50%时，近战伤害+30%", 3, icon_color=BLOOD_RED,
                  requires=[(SkillType.MELEE_DAMAGE, 2), (SkillType.HEALTH_UP, 2)],
                  level_descriptions={1: "狂战士：半血以下近战+30%", 2: "浴血：半血以下近战+60%",
                                      3: "不死不休：半血以下近战+90%，20%血以下额外+50%"},
                  effect_key="berserker", effect_per_level=0.30),
            Skill(SkillType.COMBO_MASTER, "连击大师", "连续近战攻击每次叠加5%伤害，最多5层", 3, icon_color=PURPLE,
                  requires=[(SkillType.MELEE_SPEED, 1)],
                  level_descriptions={1: "连击：每层+5%伤害，最多5层", 2: "连招：每层+8%伤害，最多8层",
                                      3: "无限连击：每层+10%伤害，最多10层"},
                  effect_key="combo", effect_per_level=0.05),
            # === 主动技能（全部5级上限，高级解锁额外效果）===
            Skill(SkillType.DASH, "冲刺", "快速向一个方向冲刺，获得短暂无敌", 5, icon_color=BLUE,
                  requires=[(SkillType.SPEED_UP, 1)], is_active=True,
                  level_descriptions={1: "短距冲刺：距离8m，无敌0.3秒", 2: "强化冲刺：距离12m，无敌0.5秒，冷却-20%",
                                      3: "疾风步：距离16m，无敌0.7秒，可穿越敌人", 4: "影袭：距离20m，无敌1秒，穿越时对敌人造成伤害",
                                      5: "次元跳跃：距离25m，无敌1.5秒，穿越造成范围伤害+短暂残影迷惑敌人"}),
            Skill(SkillType.GRENADE, "手雷", "投掷爆炸手雷，造成范围伤害。升级可解锁附魔：火焰/冰霜/剧毒/核弹", 5, icon_color=ORANGE,
                  requires=[(SkillType.DAMAGE_UP, 1)], is_active=True, weight=2.0,
                  # v2.9.44：爆炸范围削减 —— 旧版 Lv5 半径 280（核弹 420），
                  # 一颗手雷能把半个屏幕的走位封死。现在 Lv1 130 / Lv5 190
                  # （核弹 285），约缩减 32%，预瞄圈与真实爆炸同步变小的。
                  base_damage=250, damage_per_level=50, base_radius=130, radius_per_level=12,
                  max_level_bonus="核弹：范围+50%，附加燃烧+减速+中毒三重效果",
                  level_descriptions={1: "破片手雷：普通范围爆炸", 2: "燃烧附魔：爆炸后留下燃烧区域",
                                      3: "冰霜附魔：爆炸减速敌人50%，持续3秒", 4: "剧毒附魔：爆炸施加中毒，持续掉血",
                                      5: "核弹附魔：超大范围爆炸+燃烧+减速+中毒三重效果"}),
            Skill(SkillType.TURRET, "超重型机炮", "部署「Mk-IX 雷霆」超重型机炮：弹雨压制 + 防空 + ADS 主动防御，射程远大于普通炮塔", 5,
                  icon_color=GRAY,
                  requires=[(SkillType.FIRE_RATE_UP, 1)], is_active=True, weight=2.4,
                  base_damage=24, damage_per_level=9, base_radius=425, radius_per_level=45,
                  max_level_bonus="三位一体炮塔：3 根炮管各自独立索敌 + ADS 拦截半径翻倍 + 弹雨附带穿甲",
                  level_descriptions={1: "Mk-IX 机炮：射程 425，0.18s 一发，双联装弹雨，可打空中单位",
                                      2: "增压炮闩：射程 470，伤害 +38%，ADS 拦截圈 280",
                                      3: "相控阵防空：射程 515，优先咬空中目标并计算提前量，0.15s 一发",
                                      4: "三联装炮塔：3 目标并行开火，射程 560，子弹穿透 2 个目标",
                                      5: "三位一体：射程 605，0.12s 弹雨，ADS 拦截圈 400，命中附加穿甲"}),
            Skill(SkillType.AIRSTRIKE, "制导导弹", "呼叫制导导弹打击指定区域，导弹自动索敌并追踪目标", 5,
                  icon_color=RED,
                  requires=[(SkillType.GRENADE, 1)], is_active=True, weight=1.0,
                  base_damage=900, damage_per_level=320, base_radius=150, radius_per_level=22,
                  max_level_bonus="核弹头：满级升级为核弹，超大范围+蘑菇云+持续辐射",
                  level_descriptions={1: "单发制导导弹：锁定最近目标，900 点爆炸伤害",
                                      2: "单发导弹：伤害 1220，爆炸半径扩大",
                                      3: "单发导弹：命中后留下燃烧区",
                                      4: "单发导弹：伤害 2180，半径大幅扩大",
                                      5: "核弹头：伤害 x3，半径 x2.2，蘑菇云+EMP+辐射残留"}),
            Skill(SkillType.SCAN, "战术扫描", "声呐扫描：向面朝方向发射极远距离扇形声呐，只捕捉正在移动的目标；持续 25 秒，每 3 秒扫描一次，最后一次为全向强扫描",
                  1, icon_color=(90, 220, 255), requires=[], is_active=True, weight=1.8,
                  base_radius=4500, radius_per_level=0,
                  max_level_bonus="终末强扫描：最后一次脉冲转为 360° 全向，暴露所有移动目标",
                  level_descriptions={1: "声呐阵列：前方 110° 扇形，射程 4500，持续 25 秒；每 3 秒脉冲 2 秒，仅捕捉移动目标，终末脉冲全向"}),
            # v2.10.6：能量镜面护盾（依赖魔法抗性强化）
            Skill(SkillType.ENERGY_MIRROR, "能量镜面护盾",
                  "展开镜面力场：受到的伤害按比例返还攻击者；轨道炮按入射角度原路反射。护盾值随受击下降，耗尽即碎",
                  5, icon_color=(150, 225, 255),
                  requires=[(SkillType.ARMOR_UP, 1)], is_active=True, weight=1.6,
                  base_radius=0, radius_per_level=0,
                  max_level_bonus="镜界·逆神之镜：额外获得 1 次「格挡伪神处决」的机会",
                  level_descriptions={
                      1: "镜面展开：护盾值 160，持续 9 秒，非轨道炮伤害返还 24%",
                      2: "棱镜折射：护盾值 230，持续 10 秒，返还 30%",
                      3: "相位镜壁：护盾值 300，持续 11 秒，返还 36%",
                      4: "反射矩阵：护盾值 370，持续 12 秒，返还 42%",
                      5: "镜界·逆神之镜：护盾值 440，持续 13 秒，返还 48%，并格挡一次伪神处决"},
                  lore="把「魔法抗性」推到极限后，护甲表面会析出一层会思考的镜面。"
                       "它不懂防御，只懂把疼痛原样寄回去 —— 寄不回去的东西（比如轨道炮），"
                       "就顺着来路弹回去。"),
            # v2.14.0：磐石壁垒（固定弧形屏障）
            Skill(SkillType.BULWARK, "磐石壁垒", "在面前展开一道固定弧形壁垒：独立耐久，阻挡敌人与敌方投射物，友军与友方子弹可自由穿过",
                  5, icon_color=(196, 174, 126), requires=[(SkillType.ARMOR_UP, 1)],
                  is_active=True, weight=1.8,
                  base_radius=110, radius_per_level=8,
                  max_level_bonus="不动如山：壁垒破碎时向正面释放一次震荡，短暂击退敌人",
                  level_descriptions={1: "壁垒·立：弧长 130°，耐久 420，持续 12 秒",
                                      2: "壁垒·固：耐久 560，持续 14 秒",
                                      3: "壁垒·城：弧长 150°，耐久 720，持续 16 秒",
                                      4: "壁垒·山：耐久 900，持续 18 秒，敌人撞击壁垒时受到反震",
                                      5: "壁垒·天堑：弧长 170°，耐久 1120，持续 20 秒，破碎时释放正面震荡"},
                  lore="岚川工兵把边境哨所的折叠装甲板改成了单兵可部署的弧形掩体。它不挡自己人，只挡那些已经不再认得门牌的东西。"),
            # v2.18.0：折光迷彩（仅光学隐身）
            Skill(SkillType.OPTICAL_CLOAK, "折光迷彩",
                  "只折光、不消音：视觉上从感染者眼中消失，但枪声、技能声、脚步声照样把它们引来，子弹也照样能打中你",
                  5, icon_color=(150, 235, 210),
                  requires=[(SkillType.SPEED_UP, 1)], is_active=True, weight=1.5,
                  base_radius=0, radius_per_level=0,
                  max_level_bonus="静默行军：隐身期间移动不再额外扬尘，脚步声更轻",
                  level_descriptions={
                      1: "折光膜：光学隐身 6 秒，开火不破隐",
                      2: "相位错位：隐身 7.5 秒，开火与技能的噪音半径 -15%",
                      3: "光路折叠：隐身 9 秒，噪音半径 -25%",
                      4: "镜面皮肤：隐身 10.5 秒，噪音半径 -35%",
                      5: "静默行军：隐身 12 秒，噪音半径 -45%，移动不再扬起尘迹"},
                  lore="归民管它叫「折光」：把光绕开身体，人就没了影子。"
                       "但它只骗眼睛 —— 那些东西本来就不用眼睛。"),
            # v2.19.0：军犬（被动召唤物）
            Skill(SkillType.COMBAT_DOG, "军犬",
                  "归民营地里跟着你走的黑背：会扑咬逼近的感染者（PvP 里也会咬敌对玩家），"
                  "也能替你挡两下；它撑不住就夹着尾巴回你脚边养伤，缓过来再上（伤得重，养得慢）",
                  3, icon_color=(196, 158, 96),
                  requires=[(SkillType.SPEED_UP, 1)], is_active=False, weight=1.6,
                  base_damage=18, damage_per_level=16, base_radius=300, radius_per_level=80,
                  level_descriptions={
                      1: "随行犬：一条黑背跟着你，咬合 18，血量 120，倒下后休整 40 秒",
                      2: "训练犬：咬合 34，血量 190，休整 32 秒",
                      3: "战地犬：咬合 50，血量 260，休整 24 秒"},
                  lore="岚川的哨位上总趴着一条狗。它不懂什么叫静默档案，"
                       "只知道有东西靠近的时候要叫、要咬，然后回到人的脚边。"),
            # v2.14.0：火炮支援（远方弧线炮弹，无落点预警圈）
            Skill(SkillType.ARTILLERY, "远火支援", "呼叫后方火炮群：多枚炮弹沿弧线从远方飞来，随机覆盖目标区域；不显示落点预警圈",
                  # v2.16.2：远火不再要求先点空袭，权重上调 —— 炮术分支能早点起手
                  5, icon_color=(255, 166, 92), requires=[(SkillType.DAMAGE_UP, 1)],
                  is_active=True, weight=2.0,
                  base_damage=520, damage_per_level=240, base_radius=180, radius_per_level=30,
                  max_level_bonus="火力覆盖：炮弹数量 +2，末发为重型榴弹",
                  level_descriptions={1: "试射：4 发炮弹，单发 520 伤害，覆盖半径 180",
                                      2: "效力射：5 发，单发 760，半径 210",
                                      3: "压制射击：6 发，单发 1000，半径 240，落点更密集",
                                      4: "弹幕覆盖：7 发，单发 1240，半径 270",
                                      5: "天崩：8 发，单发 1480，半径 300，末发重型榴弹"},
                  lore="岚川的炮兵团在通讯中断后仍然守着最后一条射击诸元。只要前沿还有人报坐标，远方的炮口就会替他们说话。"),
            # v2.15.0：游隼蜂群（矩形航线自爆无人机）
            Skill(SkillType.SUICIDE_DRONE, "游隼蜂群", "释放多架自爆无人机沿矩形航线前出，自动索敌（敌方玩家优先），抵达或逼近目标后引爆",
                  # v2.16.2：前置从「远火支援」放宽到「空袭」——原来要连点四级才能摸到游隼，太靠后
                  5, icon_color=(255, 196, 92), requires=[(SkillType.DAMAGE_UP, 1)],
                  is_active=True, weight=1.9,
                  base_damage=180, damage_per_level=80, base_radius=110, radius_per_level=18,
                  max_level_bonus="蜂群饱和：无人机 +2，末架为重型战斗部",
                  level_descriptions={1: "四机编队：4 架无人机，单架 180 伤害",
                                      2: "五机编队：5 架，单架 260",
                                      3: "八机编队：6 架，单架 340，索敌范围扩大",
                                      4: "十二机编队：7 架，单架 420",
                                      5: "游隼风暴：8 架，单架 500，末架重型战斗部"}),
            # v2.15.0：猎隼巡航弹（导弹视角手动制导）
            Skill(SkillType.GUIDED_ROCKET, "猎隼巡航弹", "发射后进入导弹视角：用移动键持续修正航向，射击键主动引爆；弹体可被敌方枪械击落",
                  5, icon_color=(255, 130, 90), requires=[(SkillType.SUICIDE_DRONE, 1)],
                  is_active=True, weight=1.8,
                  base_damage=520, damage_per_level=140, base_radius=180, radius_per_level=25,
                  max_level_bonus="猎隼·终末：弹体耐久与转向率提升，爆炸范围扩大",
                  level_descriptions={1: "猎隼·试射：巡航 10 秒，爆炸 520",
                                      2: "猎隼·增压：巡航 11 秒，爆炸 660",
                                      3: "猎隼·穿云：巡航 12 秒，爆炸 800，雷达范围提升",
                                      4: "猎隼·猎杀：巡航 13 秒，爆炸 940，转向更灵敏",
                                      5: "猎隼·天罚：巡航 14 秒，爆炸 1080，末段自动校准"}),
            # v2.15.1：机动支援（3 级，AI 友军）
            Skill(SkillType.MILITARY_SUPPORT, "机动支援",
                  "呼叫本国军队前出支援：1 级运兵车输送持械士兵，2 级直升机投送突击兵，3 级重机枪手+突击手+重装持盾兵与AI坦克；每名玩家最多 12 名士兵、3 辆坦克，运兵车只负责运输",
                  3, icon_color=(120, 210, 150), requires=[(SkillType.ARTILLERY, 1)],
                  is_active=True, weight=1.4,
                  base_damage=45, damage_per_level=25, base_radius=0, radius_per_level=0,
                  max_level_bonus="联合突击：重机枪手压制、突击手输出、持盾兵顶前，并呼叫 AI 主战坦克",
                  level_descriptions={1: "运兵班：运兵车输送 3 名持械士兵（车辆不参战）",
                                      2: "空中投送：直升机机降 4 名机降突击兵，AI 更聪明",
                                      3: "联合突击：1 名重机枪手 + 1 名突击手 + 1 名重装持盾兵（肉盾）+ 1 辆 AI 主战坦克；士兵上限 12、坦克上限 3"}),
            # v2.7.0：盾牌肘击技能已从技能池移除（肘击改为防爆套装自带机制，Q/射击键触发）
            Skill(SkillType.GRAPPLE_PULL, "钩爪牵引", "发射钩爪抓取敌人/道具/地形，独立技能无需防爆套装", 5, icon_color=GREEN,
                  requires=[], is_active=True, weight=2.0,
                  level_descriptions={1: "基础钩爪：射程15m，可抓取道具和小型敌人",
                                      2: "强化钩爪：射程20m，可抓取中型敌人，抓取速度+30%",
                                      3: "战斗钩爪：射程25m，可抓取所有敌人，拉回时造成撞击伤害",
                                      4: "闪电钩爪：射程30m，命中后敌人眩晕1秒，可连续发射2次",
                                      5: "湮灭钩爪：射程40m，拉回敌人造成范围爆炸，可连续发射3次，命中即秒杀小怪"}),
            Skill(SkillType.TIME_SLOW, "时间减缓", "短时间内大幅减缓周围时间", 5, icon_color=PURPLE,
                  requires=[(SkillType.COOLDOWN_REDUCTION, 1)], is_active=True,
                  level_descriptions={1: "时间减速：敌人速度-40%，持续3秒", 2: "时间停滞：敌人速度-60%，持续4秒",
                                      3: "时间冻结：敌人速度-80%，持续5秒，玩家攻速+30%", 4: "时空裂隙：敌人速度-90%，持续6秒，玩家伤害+30%",
                                      5: "时间停止：敌人完全静止2秒后减速90%共8秒，玩家全属性+50%"}),
            Skill(SkillType.OVERLOAD, "超载模式", "过载核心：伤害与攻速暴涨，激活时释放一圈电弧冲击（高等级免自伤惩罚）", 5, icon_color=RED,
                  requires=[(SkillType.CRIT_DAMAGE, 1)], is_active=True, weight=1.6,
                  level_descriptions={1: "超载：伤害 x2.6，攻速不变，受伤 +50%，持续 6 秒，冲击波 120 半径",
                                      2: "强超载：伤害 x3.1，攻速 +15%，受伤 +40%，持续 7 秒",
                                      3: "极限超载：伤害 x3.8，攻速 +30%，受伤 +20%，冲击波附带 0.5 秒眩晕",
                                      4: "过载爆发：伤害 x4.6，攻速 +45%，受伤 +10%，持续 10 秒",
                                      5: "神化：伤害 x5.8，攻速 +70%，无受伤惩罚，持续 12 秒"}),
            Skill(SkillType.RIOT_GEAR, "防爆套装", "解锁防爆盾牌、肘击系统（钩爪已独立）", 1, icon_color=BLUE,
                  requires=[(SkillType.HEALTH_UP, 2)], is_active=True,
                  level_descriptions={1: "警用遗产：举盾正面挡弹、近身肘击破防；观察窗可被重击打碎"}),
            # v2.19.0：钢铁意志是被动，以前误标成主动 → 占了一个技能槽还放不出来
            Skill(SkillType.STEEL_WILL, "钢铁意志", "生命值低于30%时获得大幅减伤", 5, icon_color=CRIMSON,
                  requires=[(SkillType.HEALTH_UP, 3)], is_active=False,
                  level_descriptions={1: "坚韧：生命低于30%时受伤-40%", 2: "不屈：低于30%时受伤-50%",
                                      3: "钢铁：低于30%时受伤-60%", 4: "不灭：低于30%时受伤-70%",
                                      5: "泰坦之躯：低于30%时受伤-80%"}),
            Skill(SkillType.BLINK, "闪烁", "瞬移到鼠标/瞄准方向位置", 5, icon_color=CYAN,
                  requires=[(SkillType.DASH, 2)], is_active=True,
                  level_descriptions={1: "短距闪烁：距离10m，冷却8秒", 2: "中距闪烁：距离15m，冷却6秒，瞬移后短暂隐身",
                                      3: "长距闪烁：距离20m，冷却5秒，瞬移后攻速+50%持续2秒", 4: "双重闪烁：距离25m，可连续闪烁2次，每次留下幻影",
                                      5: "空间折跃：距离35m，可连续闪烁3次，闪烁路径上的敌人受到伤害并被标记"}),
            Skill(SkillType.BLACK_HOLE, "黑洞", "在指定位置生成黑洞吸引敌人", 5, icon_color=PURPLE,
                  requires=[(SkillType.GRENADE, 2)], is_active=True, weight=1.0,
                  base_damage=30, damage_per_level=15, base_radius=80, radius_per_level=20,
                  max_level_bonus="奇点：吸引范围+100%，持续时间翻倍",
                  level_descriptions={1: "微型黑洞：吸引范围80，持续3秒，造成少量伤害", 2: "小型黑洞：范围100，持续4秒，伤害+50%",
                                      3: "中型黑洞：范围120，持续5秒，吸引强度+50%", 4: "大型黑洞：范围150，持续6秒，敌人无法挣脱",
                                      5: "奇点：范围200，持续8秒，吸引强度翻倍，结束时爆炸造成巨额伤害"}),
            Skill(SkillType.ICE_NOVA, "冰霜新星", "以自身为中心炸开冰环：高额冰伤 + 长时间冻结 + 易伤标记（碎冰）", 5, icon_color=BLUE,
                  requires=[(SkillType.TIME_SLOW, 1)], is_active=True, weight=1.5,
                  base_damage=160, damage_per_level=130, base_radius=190, radius_per_level=75,
                  max_level_bonus="绝对零度：冻结 5 秒 + 全场易伤 + 解冻碎冰，被冻目标受到暴击伤害翻倍",
                  level_descriptions={1: "冰环：半径 190，冻结 2.4 秒，160 冰伤", 2: "寒霜扩张：半径 240，冻结 3 秒，240 冰伤",
                                      3: "极寒碎裂：半径 300，冻结 3.6 秒，额外 25% 碎冰伤害", 4: "冰封万里：半径 380，冻结 4.2 秒，挂易伤标记",
                                      5: "绝对零度：半径 460，冻结 5 秒，660 冰伤，全场易伤 + 碎冰"}),
            Skill(SkillType.CHAIN_LIGHTNING, "连锁闪电·被动", "【被动】攻击命中僵尸时，闪电在周围僵尸之间连锁弹射，造成一定比例的连锁伤害；被连锁击中的僵尸还会继续向周围传播，层数与伤害随跳跃衰减", 5, icon_color=YELLOW,
                  requires=[(SkillType.CRIT_CHANCE, 2)], is_active=False, weight=1.5,
                  base_damage=180, damage_per_level=130, base_radius=260, radius_per_level=65,
                  max_level_bonus="满级：最多 7 层连锁，首跳 70% 伤害，每跳衰减 25%，搜索半径 240",
                  level_descriptions={1: "被动：命中后连锁 3 层，首跳造成 45% 伤害，每跳衰减 25%，半径 170",
                                      2: "被动：连锁 4 层，首跳 50% 伤害，半径 185",
                                      3: "被动：连锁 5 层，首跳 56% 伤害，半径 200",
                                      4: "被动：连锁 6 层，首跳 63% 伤害，半径 220",
                                      5: "被动：连锁 7 层，首跳 70% 伤害，半径 240"}),
            Skill(SkillType.BERSERK, "狂暴", "进入血怒状态：攻速与伤害大幅提升，承受伤害增加（高等级后惩罚消失）", 5, icon_color=RED,
                  requires=[(SkillType.OVERLOAD, 1)], is_active=True, weight=1.6,
                  level_descriptions={1: "狂暴：攻速 x2.2，伤害 x2.1，受伤 +30%，持续 6 秒",
                                      2: "狂怒：攻速 x2.6，伤害 x2.5，受伤 +25%，移速 +20%，持续 7.5 秒",
                                      3: "血怒：攻速 x3.0，伤害 x3.0，受伤 +20%，击杀回血 4%，持续 9 秒",
                                      4: "魔怔：攻速 x3.3，伤害 x3.6，受伤 +15%，持续 10.5 秒",
                                      5: "战神：攻速 x3.6，伤害 x4.2，无受伤惩罚，持续 12 秒，免疫控制 + 吸血"}),
            Skill(SkillType.PHANTOM_STRIKE, "幻影打击", "以自身为中心召出环形幻影，每个分身独立造成范围斩击", 5, icon_color=LIME,
                  requires=[(SkillType.DODGE_CHANCE, 2)], is_active=True, weight=1.6,
                  base_damage=140, damage_per_level=115, base_radius=70, radius_per_level=12,
                  level_descriptions={1: "四幻影：4 个分身，每个 140 伤害，半径 70",
                                      2: "六幻影：6 个分身，每个 210 伤害，半径 80",
                                      3: "幻影军团：8 个分身，每个 300 伤害，半径 90",
                                      4: "幻影风暴：10 个分身，每个 420 伤害，落地再爆一次 35% 伤害",
                                      5: "千影护体：14 个分身，每个 600 伤害，命中回血 2%/个 + 1.5 秒 30% 减伤"}),
            Skill(SkillType.KILL_CD_SLASH, "死亡咏唱", "每击杀一个敌人：全部技能冷却缩短 + 少量回复生命 + 叠加攻速（最多 10 层）", 3,
                  icon_color=PURPLE, is_active=False, weight=3.2,
                  # v2.14.0：旧前置 BERSERK→OVERLOAD→… 链路太深，实战几乎刷不到；
                  # 改为无前置，作为纯被动直接在卡池出现。
                  requires=[],
                  level_descriptions={1: "收割咏唱：击杀 -2% 全部冷却，回 0.6% 生命",
                                      2: "死亡颂歌：击杀 -3% 全部冷却，回 1.0% 生命，叠加 4% 攻速",
                                      3: "轮回终曲：击杀 -4.5% 全部冷却，回 1.6% 生命，每层 6% 攻速（最多 10 层）"}),
            # v2.2.0 载具召唤：生命强化满级（3级）解锁；保留满级前置（preserve_requires）
            Skill(SkillType.VEHICLE_SUMMON, "载具召唤", "生命强化满级解锁：召唤大运重卡作战（3级，红/金/银）", 3,
                  icon_color=(0, 190, 255), is_active=True,
                  requires=[(SkillType.HEALTH_UP, 3)], preserve_requires=True,
                  level_descriptions={1: "红色经典大运：基础数值，撞击伤害、可被破坏、禁射击、可用其他技能，同阵营玩家可乘坐",
                                      2: "金色大运：血量+67%、撞击伤害+57%、移速提升、车身更大",
                                      3: "银色大运：血量+144%、撞击伤害+129%、移速更快、车身最大"},
                  max_level_bonus="王牌载具：召唤物属性全面提升（红→金→银）"),
            Skill(SkillType.MEDIC_POD, "战地生命舱", "部署持续治疗力场：按最大生命百分比回血、范围减伤、清创；满级可保命一次", 5, icon_color=GREEN,
                  requires=[(SkillType.REGENERATION, 1)], is_active=True, weight=2.0,
                  base_damage=0, damage_per_level=0, base_radius=100, radius_per_level=26,
                  max_level_bonus="生命之泉：范围内减伤 30%，首次濒死自动拉回 45% 生命",
                  level_descriptions={1: "野战医疗舱：范围 100，每秒回复 3% 最大生命，持续 10 秒",
                                      2: "强化生命舱：范围 126，每秒回复 4% 最大生命，持续 12 秒，部署时清除流血/中毒",
                                      3: "急救矩阵：范围 152，每秒回复 5% 最大生命，持续 14 秒，范围内减伤 18%",
                                      4: "生命之泉：范围 178，每秒回复 6% 最大生命，持续 16 秒，范围减伤 24%，部署时清创",
                                      5: "伊甸园：范围 204，每秒回复 7% 最大生命，持续 18 秒，范围减伤 30%，首次濒死自动拉回 45% 生命"}),
            # v2.7.0：冲击波技能已从技能池移除（由无畏冲锋取代）
            # === Buff相关技能 ===
            Skill(SkillType.FLAME_ENCHANT, "火焰附魔", "攻击有20%几率使敌人燃烧", 5, icon_color=ORANGE,
                  requires=[(SkillType.DAMAGE_UP, 1)],
                  level_descriptions={1: "火花：20%几率燃烧3秒", 2: "烈焰：30%几率燃烧4秒",
                                      3: "狱火：40%几率燃烧5秒", 4: "焚天：50%几率燃烧6秒",
                                      5: "凤凰之焰：60%几率燃烧8秒"},
                  effect_key="damage", effect_per_level=0.0),
            Skill(SkillType.FROST_ENCHANT, "冰霜附魔", "攻击有20%几率使敌人减速", 5, icon_color=CYAN,
                  requires=[(SkillType.FIRE_RATE_UP, 1)],
                  level_descriptions={1: "寒霜：20%几率减速3秒", 2: "冰刺：30%几率减速4秒",
                                      3: "冰封：40%几率减速5秒", 4: "极寒：50%几率冻结2秒",
                                      5: "绝对零度：60%几率冻结3秒"},
                  effect_key="damage", effect_per_level=0.0),
            Skill(SkillType.POISON_ENCHANT, "剧毒附魔", "攻击有15%几率使敌人中毒", 5, icon_color=POISON_GREEN,
                  requires=[(SkillType.CRIT_CHANCE, 1)],
                  level_descriptions={1: "蛇毒：15%几率中毒5秒", 2: "蝎毒：25%几率中毒6秒",
                                      3: "蛛毒：35%几率中毒7秒", 4: "蛊毒：45%几率中毒8秒",
                                      5: "鸩毒：55%几率中毒10秒"},
                  effect_key="damage", effect_per_level=0.0),
            Skill(SkillType.BLOODLUST, "嗜血", "击杀敌人后获得短暂加速", 3, icon_color=CRIMSON,
                  requires=[(SkillType.LIFE_STEAL, 1)],
                  level_descriptions={1: "饥渴：击杀后加速20%持续3秒", 2: "狂热：击杀后加速35%持续4秒",
                                      3: "嗜血狂魔：击杀后加速50%持续5秒"},
                  effect_key="speed", effect_per_level=0.0),
            Skill(SkillType.ELEMENTAL_MASTERY, "元素精通", "所有施加的debuff效果+30%", 3, icon_color=PURPLE,
                  requires=[(SkillType.FLAME_ENCHANT, 1), (SkillType.FROST_ENCHANT, 1)],
                  level_descriptions={1: "元素亲和：debuff效果+30%", 2: "元素掌控：debuff效果+60%",
                                      3: "元素主宰：debuff效果+100%"},
                  effect_key="damage", effect_per_level=0.0),
            Skill(SkillType.WAR_CRY, "战吼", "获得伤害+攻速+护盾三重buff", 5, icon_color=GOLD,
                  requires=[(SkillType.BERSERK, 1)], is_active=True,
                  level_descriptions={1: "怒吼：伤害+50%攻速+30%护盾5秒", 2: "战吼：伤害+80%攻速+50%护盾7秒",
                                      3: "战神降临：伤害+120%攻速+80%护盾10秒", 4: "军神：伤害+150%攻速+100%护盾12秒，周围友军也获得buff",
                                      5: "不朽战吼：伤害+200%攻速+120%护盾15秒，期间免疫死亡，结束后回血50%"}),
            Skill(SkillType.PURIFY, "净化", "清除所有debuff并获得短暂无敌", 5, icon_color=WHITE,
                  requires=[(SkillType.REGENERATION, 2)], is_active=True,
                  level_descriptions={1: "净化：清除debuff+无敌2秒", 2: "圣洁：清除debuff+无敌3秒+回血30%",
                                      3: "神圣庇护：清除debuff+无敌5秒+满血", 4: "圣光：清除debuff+无敌6秒+满血+全属性+30%持续5秒",
                                      5: "神降：清除debuff+无敌8秒+满血+复活所有幻影分身+下一个技能无冷却"}),
            Skill(SkillType.ADRENALINE, "肾上腺素", "装备防爆套装时体力上限+25，回复+4/s", 5, icon_color=CRIMSON,
                  requires=[(SkillType.RIOT_GEAR, 1)],
                  level_descriptions={1: "兴奋：装备时体力+25，回复+4/s", 2: "激昂：装备时体力+50，回复+8/s",
                                      3: "狂热：装备时体力+75，回复+12/s", 4: "暴走：装备时体力+100，回复+16/s",
                                      5: "极限：装备时体力+125，回复+20/s"},
                  effect_key="stamina", effect_per_level=25,
                  lore="白垩撤离走廊断供后，黑市开始流通一种从归民体内提取的「体能强化剂」。幸存者把它灌进防爆套装的注射槽——代价是每一次心跳都像在耳膜上擂鼓。"),
            # v2.7.0 无畏冲锋：防爆套装之后解锁的终极冲撞状态（v2.9.31 解除肾上腺素前置）
            Skill(SkillType.FEARLESS_CHARGE, "无畏冲锋", "进入限时冲锋：减伤50%、移速+50%，沿途撞飞敌人；撞中敌方玩家立即收势", 5,
                  icon_color=(255, 120, 60),
                  requires=[(SkillType.RIOT_GEAR, 1)], is_active=True, weight=1.5,
                  level_descriptions={
                      1: "无畏·起：持续2.0秒，减伤50%，移速+50%，撞击秒杀普通僵尸",
                      2: "无畏·驰：持续2.4秒，冷却-1.5秒，撞击伤害提升",
                      3: "无畏·裂：持续2.8秒，撞击留下爆裂冲击波",
                      4: "无畏·狂：持续3.2秒，冲锋结束时范围击退",
                      5: "无畏·绝：持续4.0秒，冲锋结束后获得1秒无敌"},
                  max_level_bonus="绝境突进：冲锋结束后 1 秒无敌 + 大范围击退",
                  effect_key="fearless_duration", effect_per_level=1.0,
                  lore="观察者档案·第13号：「当幸存者不再回头，尸潮便不再可怕。」防爆套装的过载推进器配上肾上腺素，能让人在三秒内忘记恐惧——也忘记怎么停下。"),
            # === 传说级武器专属技能（不出现在技能卡池，持有对应武器自动解锁，等级=武器等级）===
            Skill(SkillType.SCYTHE_DANCE, "死亡轮回", "死神镰刀专属：360°满月斩风暴收割周围敌人；每击杀一个敌人，当前死亡轮回冷却缩短1%", 5,
                  icon_color=(190, 80, 230), requires=[], is_active=True, is_legendary=True,
                  level_descriptions={1: "死亡轮回·初醒：3段收割，范围300，击杀减冷却1%", 2: "死亡轮回·侵蚀：4段收割，范围320，击杀减冷却1%",
                                      3: "死亡轮回·深渊：5段收割，范围340，击杀减冷却1%", 4: "死亡轮回·终焉：6段收割，范围360，击杀减冷却1%",
                                      5: "死亡轮回·神陨：8段收割，范围400，每段附带吸血，击杀减冷却2%"}),
            Skill(SkillType.MINIGUN_OVERDRIVE, "过热倾泻", "加特林专属：过热爆发，射速暴增3倍且弹药无限，持续6秒", 5,
                  icon_color=(235, 120, 50), requires=[], is_active=True, is_legendary=True,
                  level_descriptions={1: "过热·预热：射速×2.5，无限弹3秒", 2: "过热·燃烧：射速×3，无限弹4秒",
                                      3: "过热·沸腾：射速×3.5，无限弹5秒", 4: "过热·熔毁：射速×4，无限弹6秒，子弹附带灼烧",
                                      5: "过热·湮灭：射速×4.5，无限弹8秒，子弹灼烧+暴击+50%"}),
            Skill(SkillType.RAILGUN_ANNIHILATION, "湮灭射线", "轨道炮专属：蓄能后轰出超粗贯穿射线，命中处剧烈爆炸", 5,
                  icon_color=(140, 200, 245), requires=[], is_active=True, is_legendary=True,
                  level_descriptions={1: "湮灭·穿透：宽40激光，贯穿一切", 2: "湮灭·迸裂：激光命中处爆炸",
                                      3: "湮灭·超载：宽55激光，爆炸范围+40%", 4: "湮灭·坍缩：宽70激光，命中区域灼烧",
                                      5: "湮灭·末日：宽85激光，贯穿+爆炸+灼烧+短暂黑洞"}),
            Skill(SkillType.PLASMA_OVERLOAD, "超新星倾泻", "弑星者专属：过载等离子线圈，取消射击间隔，按住即倾泻近光速弹丸（仍消耗弹药）", 5,
                  icon_color=(120, 235, 255), requires=[], is_active=True, is_legendary=True,
                  level_descriptions={1: "超新星·点火：过载4秒，连发间隔0.16s", 2: "超新星·增压：过载5秒，间隔0.15s",
                                      3: "超新星·熔芯：过载6秒，间隔0.14s", 4: "超新星·裂变：过载7秒，间隔0.12s",
                                      5: "超新星·白洞：过载8秒，间隔0.10s，弹丸附带等离子灼烧"}),
        ]
        _apply_skill_lore(_skills)
        return _skills

    def get_skill(self, skill_type):
        for s in self.skills:
            if s.skill_type == skill_type:
                return s
        return None

    def upgrade_skill(self, skill_type):
        skill = self.get_skill(skill_type)
        if skill and skill.can_upgrade(self.skills) and self.skill_points > 0:
            skill.current_level += 1
            self.skill_points -= 1
            # v2.10.6：能量镜面护盾满级 → 隐藏形态「镜界·逆神之镜」（名字随技能卡/技能栏一起变）
            if skill_type == SkillType.ENERGY_MIRROR and skill.current_level >= 5:
                skill.name = "镜界·逆神之镜"
                skill.description = "镜界展开：伤害返还 48%，并额外格挡一次伪神处决"
                # 升级到满级的那一刻就发放格挡次数：否则「先开盾、后升满级」
                # 的玩家会看到满级特效却挡不住处决（旧版只在施放时发）。
                owner = getattr(self, "owner", None)
                if owner is not None and hasattr(owner, "mirror_exec_block"):
                    owner.mirror_exec_block = max(int(getattr(owner, "mirror_exec_block", 0) or 0), 1)
                    owner.mirror_level = max(int(getattr(owner, "mirror_level", 0) or 0), 5)
            # 升级被动后：后续几次技能卡倾向再次出现该被动（本被动权重额外提升）
            if not skill.is_active:
                self._last_upgraded_passive = skill_type
                self._passive_boost_remaining = 3
            else:
                self._last_upgraded_passive = None
                self._passive_boost_remaining = 0
            return True
        return False

    def get_available_skills(self):
        """获取当前可升级的技能列表"""
        available = []
        for skill in self.skills:
            if getattr(skill, "is_legendary", False):
                continue  # 传说专属技能不出现在技能卡池（等级随武器等级成长）
            if not skill.is_maxed() and skill.can_upgrade(self.skills):
                available.append(skill)
        return available

    def set_multiplayer(self, on):
        """v2.9.33：多人模式下恢复战术扫描正常权重。"""
        self.solo_mode = not bool(on)

    # ==================== v2.9.46 技能倾向性 ====================
    SKILL_CATEGORIES = {
        "生存": {"HEALTH_UP", "ARMOR_UP", "REGENERATION", "STEEL_WILL", "FORTRESS",
                 "MEDIC_POD", "PURIFY", "RIOT_GEAR", "VAMPIRE_AURA",
                 "ENERGY_MIRROR", "NIRVANA_ECHO", "BULWARK"},
        "火力": {"DAMAGE_UP", "CRIT_CHANCE", "CRIT_DAMAGE", "FIRE_RATE_UP", "RELOAD_SPEED",
                 "OVERLOAD", "BERSERK", "GRENADE", "AIRSTRIKE", "CHAIN_LIGHTNING",
                 "PHANTOM_STRIKE", "ICE_NOVA", "BLACK_HOLE", "ARTILLERY",
                 "SUICIDE_DRONE", "GUIDED_ROCKET", "MILITARY_SUPPORT", "FLAME_ENCHANT",
                 "FROST_ENCHANT", "POISON_ENCHANT", "MELEE_DAMAGE", "MELEE_SPEED",
                 "BERSERKER", "COMBO_MASTER", "WAR_CRY"},
        "机动": {"SPEED_UP", "DASH", "DODGE_CHANCE", "BLINK", "GRAPPLE_PULL",
                 "PICKUP_RANGE", "FEARLESS_CHARGE", "OPTICAL_CLOAK"},
        "战术": {"TURRET", "SCAN", "TIME_SLOW", "COOLDOWN_REDUCTION", "KILL_CD_SLASH",
                 "EXP_BOOST", "LIFE_STEAL", "BLOODLUST", "ELEMENTAL_MASTERY",
                 "VEHICLE_SUMMON", "MELEE_LIFESTEAL", "MELEE_RANGE", "ADRENALINE",
                 "COMBAT_DOG"},
    }

    def skill_category_of(self, skill_type):
        """技能 → 系别（生存/火力/机动/战术），未知返回 None。"""
        if skill_type is None:
            return None
        _name = getattr(skill_type, "name", None)
        if not _name:
            return None
        for _cat, _names in self.SKILL_CATEGORIES.items():
            if _name in _names:
                return _cat
        return None

    def get_skill_affinity(self):
        """当前玩家的技能倾向（按已投等级加权，最高的那一系）。

        规则：每个已拥有技能的等级计入该系；平票时按 火力 > 生存 > 战术 > 机动
        排序，避免开局全是 0 级时随机摇摆。
        """
        _score = {"火力": 0, "生存": 0, "战术": 0, "机动": 0}
        try:
            for _sk in self.skills:
                _lv = int(getattr(_sk, "current_level", 0) or 0)
                if _lv <= 0:
                    continue
                _cat = self.skill_category_of(getattr(_sk, "skill_type", None))
                if _cat:
                    _score[_cat] += _lv
        except Exception:
            return None
        _best = max(_score.values())
        if _best <= 0:
            return None
        for _cat in ("火力", "生存", "战术", "机动"):
            if _score[_cat] == _best:
                return _cat
        return None

    def get_random_skill_cards(self, count=3, current_weapon=None):
        """随机获取技能卡供选择（基于技能权重的归一化爆率系统）
        
        权重规则：
        - 技能自身 weight 属性（稀有度）
        - 已拥有未满级的被动技能 ×4（倾向继续强化同一被动路线）
        - 最近一次升级的被动技能额外 ×3（升级后紧随其后的技能卡更倾向该被动，最多生效3次）
        - 满级技能不出现（已在 get_available_skills 中过滤）
        - 近战武器（如死神镰刀）时，近战类技能权重 ×3（技能池按武器类型优化）
        """
        melee_boost = set()
        try:
            for name in ("BERSERK", "PHANTOM_STRIKE", "FEARLESS_CHARGE", "STEEL_WILL", "BLOODLUST", "FLAME_ENCHANT", "FROST_ENCHANT", "POISON_ENCHANT"):
                s = getattr(SkillType, name, None)
                if s is not None:
                    melee_boost.add(s)
        except Exception:
            pass
        available = self.get_available_skills()
        if len(available) <= count:
            return available
        # v2.9.46 技能倾向性（affinity）：玩家已经点出来的技能会决定后续卡池偏向。
        # 例如先点生命强化，之后出现的技能就会明显偏「生存系」；
        # 先点伤害/暴击，就往「火力系」倾斜。倾向只做加权，绝不封死其它路线。
        _dominant_cat = None
        try:
            _dominant_cat = self.get_skill_affinity()
        except Exception:
            _dominant_cat = None
        # 计算归一化权重
        boost_last = bool(self._passive_boost_remaining > 0 and self._last_upgraded_passive is not None)
        weights = []
        for skill in available:
            w = skill.weight
            # v2.9.33：单人模式战术扫描出现率下调（多人里它才有团队价值）
            try:
                if getattr(self, "solo_mode", True) and \
                        getattr(skill, "skill_type", None) == SkillType.SCAN:
                    w *= 0.35
            except Exception:
                pass
            if not skill.is_active and 0 < skill.current_level < skill.max_level:
                w *= 4.0  # 已拥有未满级的被动技能：倾向继续强化（高权重更易再次出现）
            elif skill.current_level == 0 and not skill.is_active:
                w *= 1.2  # 未解锁被动：普通权重
            if boost_last and getattr(skill, "skill_type", None) == self._last_upgraded_passive:
                w *= 3.0  # 最近升级的被动：额外倾向
            is_melee = bool(current_weapon and getattr(current_weapon, "is_melee", False))
            if is_melee and getattr(skill, "skill_type", None) in melee_boost:
                w *= 3.0  # 近战武器优先近战/附魔类技能
            # 倾向性：同系技能 ×1.8（已拥有的同系会再叠 ×4，所以同系路线很稳）
            try:
                _cat = self.skill_category_of(getattr(skill, "skill_type", None))
                if _dominant_cat and _cat == _dominant_cat:
                    w *= 1.8
            except Exception:
                pass
            weights.append(max(0.01, w))
        selected = []
        temp_available = available.copy()
        temp_weights = weights.copy()
        while len(selected) < count and temp_available:
            total = sum(temp_weights)
            if total <= 0:
                break
            r = random.uniform(0, total)
            cumsum = 0
            for i, (skill, w) in enumerate(zip(temp_available, temp_weights)):
                cumsum += w
                if r <= cumsum:
                    selected.append(skill)
                    temp_available.pop(i)
                    temp_weights.pop(i)
                    break
        if boost_last and self._passive_boost_remaining > 0:
            self._passive_boost_remaining -= 1
        return selected

    def get_unlocked_active_skills(self):
        """获取已解锁的主动技能"""
        unlocked = []
        for skill in self.skills:
            if skill.is_active and skill.current_level > 0:
                unlocked.append(skill.skill_type)
        return unlocked


# ======================================================================
# v2.10.7：技能背景介绍（lore）
# 玩家反馈「技能卡只有数值、没有世界观」，这里给每个技能补一段 1~2 句的
# 背景文本，展示在技能详情页的可滚动 lore 框里。措辞只写"来历/现场感"，
# 不复述数值（数值在词条区），避免两处数字打架。
# ======================================================================
SKILL_LORE = {
    "HEALTH_UP": "幸存者体检记录：「他把伤口缝起来，又缝了一层。」在尸潮里，多出来的每一寸皮肉都是时间。",
    "SPEED_UP": "跑得快的人不一定活得久，但跑得慢的人，最早被记进死亡名单。",
    "DAMAGE_UP": "军械库备注：把子弹磨尖没用，真正致命的是扣扳机时那点不肯松手的决心。",
    "FIRE_RATE_UP": "他的手在扳机上停不下来。队友后来说，那不是紧张，是习惯。",
    "RELOAD_SPEED": "换弹的两秒里，世界只剩心跳。能把这两秒压到一秒的人，往往活得到第三波。",
    "CRIT_CHANCE": "伪神档案·准星：「凡人的眼睛都会抖，但有些人抖得比别人更准。」",
    "CRIT_DAMAGE": "同样的弹孔，有人只打穿皮肉，有人能打碎骨头里的名字。",
    "LIFE_STEAL": "血不是白流的。有些人喝下去，就再也没吐出来。",
    "PICKUP_RANGE": "经验散在地上像碎玻璃，弯腰去捡的人常被咬断喉咙——所以有人学会了不弯腰。",
    "EXP_BOOST": "观察者档案·第 12 号：「他学得太快了，像是提前读过自己这一生的死法。」",
    "COOLDOWN_REDUCTION": "技能之间的空隙，是留给伪神插手的。有人把这道缝削得越来越薄。",
    "ARMOR_UP": "魔法、爆炸、元素都不认血肉，只认阻挡。皮甲到板甲的距离，就是能不能站着回家的距离。",
    "REGENERATION": "伤口在夜里自己合上，像有人在里面一针一针缝。第二天他只说了一句：「睡得好。」",
    "DODGE_CHANCE": "「打不中」不是运气，是身体先于脑子做了决定。",
    "VAMPIRE_AURA": "击杀之后，血雾会顺着脚边流回来。老一辈说这是代价，年轻人说这是补给。",
    "FORTRESS": "站着不动的人反而最难杀——因为不动，就没有破绽。",
    "MELEE_DAMAGE": "子弹会用完，刀刃不会。近战的人把命握在手里，所以下手更重。",
    "MELEE_RANGE": "镰刀的长度，就是死神的脾气。多一寸，名单上就多一个人。",
    "MELEE_SPEED": "挥砍太快会看不清血是从哪里溅出来的。他们不在乎。",
    "MELEE_LIFESTEAL": "「刀口舔血」这句老话，在沦陷区是字面意思。",
    "BERSERKER": "半血以下的近战者最危险：他已经接受了自己会死，所以不再护着自己。",
    "COMBO_MASTER": "第一刀是试探，第二刀是习惯，第三刀之后就是节奏——节奏起来了，砍多少刀都不算多。",
    "DASH": "「冲」在战术手册里写作「位移」，在老兵嘴里写作「别死在那儿」。",
    "GRENADE": "手雷是穷人版的火炮：扔出去，然后祈祷它落在你看不见的地方。",
    "TURRET": "Mk-IX「雷霆」：三根枪管，一套主动防御。它不需要勇气，只需要电。",
    "AIRSTRIKE": "制导导弹不认人，只认坐标。呼叫之前，请确认自己的坐标不在里面。",
    "SCAN": "看得见的人才谈得上活。扫描不是作弊，是把黑暗暂时买下来。",
    "GRAPPLE_PULL": "钩爪原本是工程兵的东西，后来被用来把敌人拽到刀口上——用途变了，绳子没变。",
    "TIME_SLOW": "时间没有真的变慢，只是你比它快了一点点。那一点点，通常够用。",
    "OVERLOAD": "过载核心一直在尖叫。操作员的耳膜早就破了，所以听不见。",
    "RIOT_GEAR": "防爆套装是旧警察局的遗产：盾面上全是弹痕，肘击位磨得发亮。",
    "STEEL_WILL": "钢铁意志不是不怕死，是怕死得不够体面。",
    "COMBAT_DOG": "它不问你为什么开枪，只问你还回不回家。",
    "BLINK": "眨眼之间挪开三米。有人说是幻觉，活下来的人不解释。",
    "BLACK_HOLE": "把一小块「无」扔在地上，敌人会自己走进去。伪神管这个叫亵渎。",
    "ICE_NOVA": "冰环炸开的那一瞬，世界安静得像停电。碎冰声之后，才是尖叫。",
    "CHAIN_LIGHTNING": "闪电不喜欢孤单，它总在找下一个。",
    "BERSERK": "血怒上来时，痛觉会先走一步。剩下的，交给刀。",
    "PHANTOM_STRIKE": "环形幻影不是分身，是他挥刀太快留下的残影——敌人常常数错。",
    "KILL_CD_SLASH": "每杀一个，咏唱就快一分。有人说，那是技能在吸气。",
    "VEHICLE_SUMMON": "大运重卡：车身比尸潮硬，喇叭比枪响。老司机只在最后一档才踩油门。",
    "MEDIC_POD": "医疗舱会一直亮着绿灯，直到里面的人不再需要它。",
    "FLAME_ENCHANT": "火是最好的消毒剂，也是最慢的处决方式。",
    "FROST_ENCHANT": "冻住的敌人不会喊，只会碎。",
    "POISON_ENCHANT": "毒不着急，它知道时间站在自己这边。",
    "BLOODLUST": "杀完一个之后腿会自己跑起来——那不是兴奋，是血在催。",
    "ELEMENTAL_MASTERY": "元素之间有自己的语言。所谓精通，只是学会了替它们说话。",
    "WAR_CRY": "战吼不是喊给敌人听的，是喊给自己的骨头听的。",
    "PURIFY": "把脏东西从血里赶出去，需要一点蛮力，和一点信仰。",
    "SCYTHE_DANCE": "死神镰刀的满月斩：一圈走完，地上只剩收割后的安静。",
    "MINIGUN_OVERDRIVE": "加特林过热时枪管会发白。操作员说，那是它笑的样子。",
    "RAILGUN_ANNIHILATION": "轨道炮蓄能的声音，像有人在很远的地方拉长了一口气。射线过后，那口气就断了。",
    "PLASMA_OVERLOAD": "把线圈的保险全部拔掉。那一瞬，枪口比太阳还亮，而你会忘记呼吸。",
    "BULWARK": "岚川工兵把边境哨所的折叠装甲板改成了单兵可部署的环形掩体。它不挡自己人，只挡那些已经不再认得门牌的东西。",
    "OPTICAL_CLOAK": "归民管它叫「折光」：把光绕开身体，人就没了影子。但它只骗眼睛 —— 那些东西本来就不用眼睛。",
    "ARTILLERY": "炮兵团在通讯中断后仍然守着最后一条射击诸元。只要前沿还有人报坐标，远方的炮口就会替他们说话。",
    "SUICIDE_DRONE": "游隼不是鸟，是岚川无人机连给一次性攻击机起的绰号。它们出巢时总是成群，回来时从来不满编。",
    "GUIDED_ROCKET": "猎隼的操作员要做的只有两件事：把十字线压在目标上，然后在最后一秒相信自己。",
    "MILITARY_SUPPORT": "岚川的条令里写着：步兵不抛弃步兵。于是当无线电里响起那句坐标时，总会有人从地平线那边赶来。",
}

# 兜底：没有专门 lore 的技能也至少有一句来历，避免详情页空白
_FALLBACK_LORE = "观察者档案残页：「这一招是从沦陷区带回来的，写它的人没活到写完最后一句。」"


def _apply_skill_lore(skills):
    """给所有技能补齐 lore（已有自定义 lore 的不覆盖）。"""
    for _s in skills:
        if getattr(_s, "lore", None):
            continue
        try:
            _key = _s.skill_type.name
        except Exception:
            _key = ""
        _s.lore = SKILL_LORE.get(_key) or _FALLBACK_LORE
    return skills

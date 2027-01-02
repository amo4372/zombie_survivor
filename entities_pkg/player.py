#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""游戏实体模块 - 玩家、敌人(含新机制僵尸)、经验球、防爆套装等"""

import pygame
import math
import random
import time
from config import *
from .gear import RiotGear
from weapons import Weapon, Projectile
from skills import SkillTree
from buff import BuffManager, BuffType


class Player:
    def __init__(self, x, y, start_weapon=WeaponType.PISTOL, start_weapon_level=1):
        # v2.1.3：防御 None 武器（异常存档时兜底手枪，避免 weapon_type 为 None 导致崩溃）
        if start_weapon is None:
            start_weapon = WeaponType.PISTOL
        self.x = x
        self.y = y
        self.size = 16
        self.speed = 3.5
        self.base_speed = 3.5

        self.max_hp = 100
        self.hp = 100
        self.alive = True
        self.downed = False
        self.downed_timer = 0.0    # 倒地时长（第一阶段：可爬行的倒地，30s）
        # v2.22.8 倒地两阶段：downed=True 时，bleedout=False=可爬行倒地；
        # 30s 未救起 → bleedout=True 进入 60s 濒死（无法爬行）。
        # dying_chance_used 为「整场对局一次」的濒死机会标记（跨复活保留，开新局重置）。
        self.bleedout = False
        self.bleedout_timer = 0.0
        self.dying_chance_used = False
        # v2.5.0/v2.5.5 PvP 钩爪勾取玩家：被勾状态 + 打断绳索 QTE（0.8s 内单击绳索附近扇形即打断）
        self.grappled = False          # 被敌方钩爪勾中（位置由钩爪控制，禁用输入移动）
        self.qte_window = 0.0          # QTE 剩余时间（秒，0.8s）
        self.qte_hit_flash = 0.0       # QTE 命中/打断闪光计时（画面反馈）
        self.qte_success_timer = 0.0   # 打断成功提示计时
        self.qte_fail_timer = 0.0      # 打断失败提示计时
        self.qte_immune_timer = 0.0    # 打断成功后短暂免疫被勾
        # v2.5.5 打断绳索：绳索几何 + 待判定单击点 + 提示显示
        self.qte_break_tap = None      # 被勾期间玩家单击的世界坐标（待 gear 判定扇形）
        self.qte_rope_from = (0.0, 0.0)  # 绳索起点（钩爪源）
        self.qte_rope_to = (0.0, 0.0)    # 绳索终点（被勾玩家）
        self.qte_break_hint = 0.0        # 打断提示显示计时
        self.rescue_progress = 0.0  # 队友救援进度（0~2.5）
        # v2.5.7 永久死亡标记（救援超时后不再被重新判定倒地）
        self.permanently_dead = False
        self.last_rescue_time = -999.0  # 上次被救起的时间（救援冷却用）
        self.level = 1
        self.exp = 0
        self.exp_to_level = 100
        self.score = 0

        # ---- v2.9.12 战斗数据层：抗性 / 状态 / 主动格挡（每位玩家独立一份） ----
        from combat_pkg import attach_resistances, attach_status, attach_block
        attach_resistances(self, "PLAYER")
        attach_status(self)
        attach_block(self)
        self.last_damage_result = None   # 供命中反馈 / 死亡详情 / 调试面板

        # 局外选定武器，局内仅一种武器，不可切换
        # v2.2.12：装备投掷物（手雷/燃烧瓶/烟雾弹）开局时附带一把手枪备用，
        # 投掷物 3 发弹药耗尽后可切换手枪继续战斗
        self.weapons = [Weapon(start_weapon, level=start_weapon_level)]
        if getattr(self.weapons[0], "is_throwable", False):
            self.weapons.append(Weapon(WeaponType.PISTOL))
        self.current_weapon_idx = 0

        self.skill_tree = SkillTree()
        self.skill_tree.owner = self
        self.active_skills = {}

        # === v2.10.6 能量镜面护盾 / 涅槃残响 状态 ===
        # 镜面：护盾值随受击下降，归零即碎；满级额外带 1 次「格挡处决」
        self.mirror_active = False
        self.mirror_hp = 0.0
        self.mirror_max_hp = 0.0
        self.mirror_timer = 0.0
        self.mirror_reflect = 0.0        # 非轨道炮伤害返还比例
        self.mirror_level = 0
        self.mirror_exec_block = 0       # 满级：可格挡伪神处决的次数
        self.mirror_break_flash = 0.0
        # 待结算的反射事件（由 game._update_mirror 消费，避免在 take_damage 里反查世界）
        self.mirror_pending = []
        self.mirror_reflect_total = 0.0  # 统计：累计返还伤害（测试/HUD 用）
        # v2.14.0 战地生命舱范围减伤（由 medic pod 每帧刷新）
        self.medic_cover_timer = 0.0
        self.medic_cover_mult = 1.0
        # v2.10.7：轨道炮是「每帧小伤害」的持续光束，逐帧各反射一发等于什么都没反射。
        # 这里把同一道光束的帧伤攒起来，攒够/光束断开时合成一发真实反射弹。
        self.mirror_rail_acc = 0.0       # 待反射的累计伤害
        self.mirror_rail_ang = 0.0       # 反射角度（度）
        self.mirror_rail_idle = 0.0      # 光束静默计时（归零即结算这一发）
        self.mirror_rail_ox = None
        self.mirror_rail_oy = None
        self.mirror_rail_src = None
        # 涅槃残响：每局一次，死亡瞬间满血复活；timer 走完进入「崩解」阶段
        self.second_wind_used = False
        self.second_wind_timer = 0.0
        self.second_wind_fade = 0.0
        self.second_wind_total = 0.0
        self.nirvana_just_activated = False

        # v2.7.0 修复：玩家必须显式初始化 team_id（合作模式全队 0）
        # 此前 Player 从未设置该属性，而队友判定用 getattr(_p,'team_id',1) 取默认 1、
        # 自身用默认 0 —— 双方永远不同队，导致钩爪永远勾不到队友（P2 勾不到 P1）。
        self.team_id = 0

        # 角色加成（局外角色特殊能力）
        self.damage_multiplier = 1.0   # 射击伤害倍率加成
        self.crit_bonus_add = 0.0       # 额外暴击率
        self.health_regen = 0.0         # 每2秒回血
        self.dmg_reduce = 0.0           # 受伤减免
        # v2.9.30：角色词条的持久层。此前角色加成就写在上面这些字段里，
        # 而 _update_stats() 每帧都会把它们整段重算 —— 血量/暴击加成当场被抹掉。
        # 现在角色只写 char_*，_update_stats 再统一合成，二者不再互相覆盖。
        self.char_hp_bonus = 0.0        # 生命上限（绝对值）
        self.char_crit_bonus = 0.0      # 暴击率加成
        self.char_speed_ratio = 0.0     # 移速比例加成（0.1 = +10%）
        self.char_melee_dmg = 0.0       # 仅近战伤害加成（0.25 = +25%）
        self.char_regen = 0.0           # 每 2 秒回复量

        self.riot_gear = RiotGear()
        self.riot_gear_cooldown = 0
        self.riot_gear_equip_cooldown = 30.0
        # v2.7.0 无畏冲锋限时状态（减伤/加速/禁技能，由防爆套装冲撞系统驱动）
        self.fearless_charge_active = False
        self.fearless_charge_level = 0
        # v2.15.3：持续施法状态（施法中不开始CD、不可重复释放，效果结束才进CD）
        self.channeling_skill = None
        self.channeling_cd = 0.0

        # 加特林专属技能·过热倾泻 buff（射速暴增+弹药无限）
        self.overdrive_timer = 0
        self.overdrive_mult = 2.0
        self.overdrive_burn = False
        # v2.11.0 弑星者专属技能·超新星倾泻（快速连发，不送无限弹）
        self.plasma_overload_timer = 0.0
        self.plasma_overload_level = 1
        # v2.12.0 触控瞄准状态：只有瞄准摇杆能改朝向；预瞄扇形随时间收束
        self.aiming = False
        self.aim_hold_time = 0.0
        self.aim_settle = 0.0
        self.aim_fan_half = 0.06
        self.aim_fan_jitter = 0.0

        # 钢铁意志特效
        self.steel_will_active = False
        self.steel_will_flash_timer = 0

        self.invincible_timer = 0
        self.dash_timer = 0
        self.facing_angle = 0
        # v2.12.0：触控模式下朝向只由瞄准摇杆写，Player.update 不再覆盖
        self.facing_locked = False
        # v2.5.6：升级选卡保护倒计时（仅选卡刚开始的一小段时间免伤+脱锁，
        # 防止"卡在升级界面无限无敌"）
        self.upgrade_paused = False
        self.upgrade_grace_timer = 0.0

        self.damage_mult = 1.0
        self.speed_mult = 1.0
        self.fire_rate_mult = 1.0
        self.reload_speed_mult = 1.0  # 新增：换弹速度加成
        # v2.5.8 开发者：无敌 / 抗尸（免疫僵尸伤害但仍会被玩家打伤）
        self.dev_god = False
        self.dev_zombie_immune = False
        self.crit_chance = 0.05
        self.crit_damage = 1.5
        self.life_steal = 0.0
        self.pickup_range = 80
        self.exp_mult = 1.0
        self.cooldown_mult = 1.0
        self.armor = 0.0  # 护甲减伤（v2.9.31 起由装备护甲等级换算，不再来自技能）
        # === v2.9.31 护甲体系 ===
        self.armor_level = 0                    # 0~6，0 表示裸奔
        self.armor_durability = 0.0             # 当前耐久
        self.armor_max_durability = 0.0         # 满耐久（按等级）
        self.magic_resist = 0.0                 # 魔法伤害抗性（原"护甲强化"技能）
        self.dodge_chance = 0.0  # 新增：闪避几率
        self.regen_rate = 0.0  # 新增：生命恢复
        self.fortress_active = False  # 新增：堡垒状态

        # 临时增益（保留兼容，实际由buff_manager管理）
        self.speed_boost_timer = 0
        self.speed_boost_mult = 1.0
        self.damage_boost_timer = 0
        self.damage_boost_mult = 1.0
        self.berserk_active = False  # 新增：狂暴状态
        # Buff系统
        self.buff_manager = BuffManager()
        self.buff_damage_events = []

        # 升级选择状态
        self.pending_level_up = False
        self.pending_levels = 0  # v2.5.2 待结算升级次数（多级连升逐级弹卡）
        # v2.9.11：每个玩家独立的选卡超时计时（旧版共用 game._upgrade_pause_timer，
        # 两人同时升级时只有一个人会被倒计时，另一个永远不自动选卡）
        self.upgrade_auto_timer = 0.0
        self.upgrade_paused = False
        self.upgrade_grace_timer = 0.0
        self.skill_cards = []
        self.skill_slot_count = 3  # 升级时可选技能卡数量

        # 创伤效果 - 增强
        self.trauma = 0.0
        # v2.8.0 死亡详情：最近受到的伤害来源流水（环形缓冲）
        # 记录于 take_damage 的统一扣血出口，因此自动覆盖
        # 僵尸 / 敌对玩家 / 技能 / AOE / DOT 等全部来源，无需改各处调用点。
        self.damage_log = []
        self.MAX_DAMAGE_LOG = 40
        self.trauma_decay = 1.5
        self.recoil_offset = [0, 0]
        self.recoil_recovery = 3.0
        self.muzzle_flash_timer = 0
        self.muzzle_flash_duration = 0.08

        # === 疾跑体力系统 ===
        self.max_stamina = 100.0
        self.stamina = 100.0
        self.stamina_regen_rate = 18.0
        self.sprint_stamina_cost = 28.0
        self.sprint_speed_mult = 1.6
        self.sprinting = False
        self.stamina_exhausted = False

        # v2.2.0 载具召唤物（玩家骑乘时非 None）
        self.vehicle = None
        self.riding_vehicle = None  # v2.5.1 阵营载具乘客：乘坐他人载具时指向载具

    def can_act(self):
        """检查玩家是否可以执行主动操作（射击/技能/切换武器等）
        死亡、眩晕、冻结、恐惧状态下不可操作；v2.9.12 格挡期间同样禁止"""
        if not self.alive:
            return False
        # v2.9.13：肘击缴械（由 update 递减）
        if float(getattr(self, 'elbow_disarm_timer', 0.0) or 0.0) > 0:
            return False
        _blk = getattr(self, 'block', None)
        if _blk is not None and _blk.blocks_attack:
            return False
        # 检查Buff系统的眩晕/冻结状态
        if hasattr(self, 'buff_manager') and self.buff_manager:
            if self.buff_manager.is_stunned() or self.buff_manager.is_frozen():
                return False
            # 恐惧：无法攻击/施放技能
            _fear = self.buff_manager.get_buff(BuffType.FEAR)
            if _fear is not None and not _fear.is_expired():
                return False
        # 兼容直接属性
        if getattr(self, 'stunned', False) or getattr(self, 'frozen', False):
            return False
        return True

    def get_current_weapon(self):
        return self.weapons[self.current_weapon_idx]

    def switch_weapon(self, idx):
        if 0 <= idx < len(self.weapons):
            self.current_weapon_idx = idx
            return True
        return False

    def next_weapon(self):
        if len(self.weapons) > 1:
            self.current_weapon_idx = (self.current_weapon_idx + 1) % len(self.weapons)
            return True
        return False

    def add_weapon(self, weapon_type):
        """添加武器，已有同类型则升级，避免重复"""
        # v2.1.3：防御 None 武器（避免 Weapon(None) 进列表后 weapon_type 崩溃）
        if weapon_type is None:
            return
        # 统一转为枚举值进行比较（兼容int和枚举）
        from weapons import WeaponType
        if isinstance(weapon_type, int):
            try:
                weapon_type = WeaponType(weapon_type)
            except:
                pass
        wt_val = weapon_type.value if hasattr(weapon_type, 'value') else weapon_type
        for w in self.weapons:
            w_val = w.weapon_type.value if hasattr(w.weapon_type, 'value') else w.weapon_type
            if w_val == wt_val:
                w.upgrade()
                return
        self.weapons.append(Weapon(weapon_type))
        # 添加后去重（防止历史遗留的重复武器）
        self._dedupe_weapons()

    def _dedupe_weapons(self):
        """合并重复武器，同类型保留等级最高的，其余等级累加"""
        from weapons import WeaponType
        seen = {}
        for w in self.weapons:
            w_val = w.weapon_type.value if hasattr(w.weapon_type, 'value') else w.weapon_type
            if w_val in seen:
                existing = seen[w_val]
                existing.level += w.level - 1  # 累加等级（减去重复的1级基础）
                existing._setup_weapon()
            else:
                seen[w_val] = w
        self.weapons = list(seen.values())
        if self.current_weapon_idx >= len(self.weapons):
            self.current_weapon_idx = 0

    def equip_riot_gear(self):
        riot_skill = self.skill_tree.get_skill(SkillType.RIOT_GEAR)
        if not riot_skill or riot_skill.current_level == 0:
            return False
        if self.riot_gear.equipped:
            self.riot_gear.unequip(cd_reduction_mult=self.cooldown_mult)
            # v2.14.0：冷却从卸下瞬间开始，而不是装备时
            self.riot_gear_cooldown = float(getattr(self.riot_gear, 'riot_gear_cd_timer', 0.0) or 0.0)
            return True
        if self.riot_gear_cooldown <= 0 and float(getattr(self.riot_gear, 'riot_gear_cd_timer', 0.0) or 0.0) <= 0:
            self.riot_gear.equip()
            return True
        return False

    def update_aim_state(self, aiming, dt):
        """v2.12.0：瞄准摇杆驱动的瞄准状态。

        aiming=True 表示手指按在瞄准摇杆上（不要求拖出死区）。
        按住时间越长，预瞄扇形越小；松开后快速回落，
        下次按下重新从"大扇形"开始，保证手感一致。
        """
        self.aiming = bool(aiming)
        if self.aiming:
            self.aim_hold_time = min(4.0, self.aim_hold_time + dt)
        else:
            self.aim_hold_time = max(0.0, self.aim_hold_time - dt * 5.0)
        try:
            w = self.get_current_weapon()
        except Exception:
            w = None
        _v0, _v1 = 0.28, 0.02
        settle_time = 1.1
        if w is not None:
            try:
                _v0, _v1 = getattr(w, "aim_fan_profile", lambda: (0.28, 0.02))()
                settle_time = float(getattr(w, "aim_settle_seconds", lambda: 1.1)())
            except Exception:
                pass
        settle = 0.0
        if settle_time > 0:
            settle = max(0.0, min(1.0, self.aim_hold_time / settle_time))
        self.aim_settle = settle
        _heat = 0.0
        if w is not None:
            try:
                _heat = max(0.0, min(1.0, float(getattr(w, "heat", 0.0) or 0.0)))
            except Exception:
                _heat = 0.0
        # v2.12.1：各枪型起手/收拢角不同（步枪起手最大、狙击收得最紧）；
        # 连续开火让扇形扩张并抖动，热量越高越明显。
        _fan = _v0 + (_v1 - _v0) * settle
        _fan *= (1.0 + 3.8 * _heat)
        self.aim_fan_half = max(0.006, _fan)
        self.aim_fan_jitter = _heat * 0.05

    def update(self, dt, move_x, move_y, mouse_angle, world=None, sprinting=False):
        # v2.14.0 战地生命舱：离开力场后 0.35 秒减伤失效
        if self.medic_cover_timer > 0:
            self.medic_cover_timer = max(0.0, self.medic_cover_timer - dt)
            if self.medic_cover_timer <= 0:
                self.medic_cover_mult = 1.0
        # v2.9.20 冰冻 debuff 化：status.freeze 是权威，frozen_timer 只是旧链路镜像。
        # 任一侧被写入都能同步到另一侧，保证冰块覆盖 / 移速 / 免疫一致。
        try:
            _st = getattr(self, 'status', None)
            if _st is not None:
                _fs = _st.get('freeze')
                if _fs is not None and _fs.time > 0:
                    self.frozen_timer = max(float(getattr(self, 'frozen_timer', 0) or 0),
                                            float(_fs.time))
                elif float(getattr(self, 'frozen_timer', 0) or 0) > 0:
                    _st.apply('freeze', duration=float(self.frozen_timer), bridge=False)
            _fz = float(getattr(self, 'frozen_timer', 0) or 0)
            if _fz > 0:
                self.frozen_timer = max(0.0, _fz - float(dt))
                move_x *= 0.35
                move_y *= 0.35
                sprinting = False
        except Exception:
            pass
        # 倒地状态处理（v2.22.8 两阶段：倒地可爬行 / 濒死不能动）
        if self.downed:
            self.hp = 0
            self.alive = False
            # 第一阶段（未濒死）允许以约 30% 速度缓慢爬行；濒死阶段完全无法移动。
            # 只做带碰撞的位移，跳过战斗/Buff/体力等常规更新。
            if not getattr(self, "bleedout", False) and (abs(move_x) > 0.01 or abs(move_y) > 0.01):
                try:
                    _cl = 0.30
                    _nx = self.x + move_x * self.speed * self.speed_mult * _cl * dt * 60
                    _ny = self.y + move_y * self.speed * self.speed_mult * _cl * dt * 60
                    if world is not None:
                        _rx = pygame.Rect(_nx - self.size, self.y - self.size,
                                           self.size * 2, self.size * 2)
                        _ry = pygame.Rect(self.x - self.size, _ny - self.size,
                                          self.size * 2, self.size * 2)
                        if not world.check_collision(_rx):
                            self.x = _nx
                        if not world.check_collision(_ry):
                            self.y = _ny
                    else:
                        self.x, self.y = _nx, _ny
                except Exception:
                    pass
            return

        # ---- v2.9.12：状态 DOT 与格挡状态机每帧推进 ----
        try:
            _st = getattr(self, 'status', None)
            if _st is not None:
                for _amt, _dtype in _st.update(dt):
                    if self.alive and self.hp > 0:
                        self.take_damage(_amt, damage_type=_dtype,
                                         source="status", bypass_dodge=True)
        except Exception:
            pass
        _blk = getattr(self, 'block', None)
        if _blk is not None:
            _blk.update(dt)

        # v2.2.0：肾上腺素体力加成动态应用（上限+25/级、回复+4/s，装备防爆套装时生效）
        try:
            _rg = getattr(self, 'riot_gear', None)
            if _rg is not None:
                _adl = getattr(_rg, 'adrenaline_level', 0)
                _new_max = 100.0 + (_adl * 25 if getattr(_rg, 'equipped', False) else 0)
                _new_regen = 18.0 + (_adl * 4 if getattr(_rg, 'equipped', False) else 0)
                if abs(_new_max - self.max_stamina) > 0.01:
                    _old_max = self.max_stamina
                    self.max_stamina = _new_max
                    if _old_max > 0 and self.stamina > 0:
                        self.stamina = min(_new_max, self.stamina * _new_max / _old_max)
                    self.stamina = min(self.max_stamina, self.stamina)
                self.stamina_regen_rate = _new_regen
        except Exception:
            pass

        self._update_stats()
        # Buff系统对攻速/换弹/暴击的加成
        self.fire_rate_mult *= self.buff_manager.get_attack_speed_mult()
        self.reload_speed_mult *= self.buff_manager.get_reload_speed_mult()
        self.crit_chance += self.buff_manager.get_crit_chance_add()

        # 更新Buff系统（处理持续伤害/治疗等）
        _, self.buff_damage_events = self.buff_manager.update(dt, self)
        # 兼容旧接口：把旧的临时增益转换为Buff
        if self.speed_boost_timer > 0:
            self.buff_manager.add_buff(BuffType.SPEED_BOOST, self.speed_boost_timer)
            self.speed_boost_timer = 0
        if self.damage_boost_timer > 0:
            self.buff_manager.add_buff(BuffType.DAMAGE_BOOST, self.damage_boost_timer)
            self.damage_boost_timer = 0
        if self.berserk_active and not self.buff_manager.has_buff(BuffType.BERSERK):
            self.buff_manager.add_buff(BuffType.BERSERK, 10.0)

        if self.dash_timer > 0:
            self.dash_timer -= dt
            speed_mult = 4.0
        else:
            speed_mult = 1.0

        # === 疾跑体力系统 ===
        is_moving = (abs(move_x) > 0.05 or abs(move_y) > 0.05)
        gear_equipped = self.riot_gear.equipped
        sprint_cost_mult = 1.9 if gear_equipped else 1.0
        regen_mult = 0.65 if gear_equipped else 1.0
        gear_move_drain = 5.5 if gear_equipped else 0.0

        if sprinting and is_moving and not self.stamina_exhausted and self.stamina > 0:
            self.sprinting = True
            cost = self.sprint_stamina_cost * sprint_cost_mult * dt
            self.stamina = max(0, self.stamina - cost)
            speed_mult *= self.sprint_speed_mult
            if self.stamina <= 0:
                self.stamina_exhausted = True
        else:
            self.sprinting = False
            if gear_equipped and is_moving and not self.stamina_exhausted:
                self.stamina = max(0, self.stamina - gear_move_drain * dt)
                if self.stamina <= 0:
                    self.stamina_exhausted = True
            if self.stamina < self.max_stamina:
                regen = self.stamina_regen_rate * regen_mult * dt
                if self.stamina_exhausted:
                    regen *= 0.5
                self.stamina = min(self.max_stamina, self.stamina + regen)
                if self.stamina_exhausted and self.stamina >= self.max_stamina * 0.25:
                    self.stamina_exhausted = False

        # 同步体力到防爆套装（共用同一体力池）
        self.riot_gear.stamina = self.stamina
        self.riot_gear.max_stamina = self.max_stamina

        # 应用Buff速度加成
        speed_mult *= self.buff_manager.get_speed_mult()

        # 防爆套装DEBUFF减速
        if self.riot_gear.equipped and self.riot_gear.has_debuff:
            speed_mult *= self.riot_gear.get_debuff_speed_mult()

        # 生命恢复
        if self.regen_rate > 0 and self.hp < self.max_hp:
            self.hp = min(self.max_hp, self.hp + self.regen_rate * dt)

        # v2.5.0/v2.5.5 PvP 钩爪被勾：输入位移禁用（位置由钩爪拉取控制），打断改为单击绳索扇形判定
        if self.grappled:
            move_x, move_y = 0.0, 0.0
        # v2.5.3 QTE 反馈计时衰减
        if self.qte_hit_flash > 0:
            self.qte_hit_flash = max(0.0, self.qte_hit_flash - dt)
        if self.qte_success_timer > 0:
            self.qte_success_timer = max(0.0, self.qte_success_timer - dt)
        if self.qte_fail_timer > 0:
            self.qte_fail_timer = max(0.0, self.qte_fail_timer - dt)
        if self.qte_immune_timer > 0:
            self.qte_immune_timer = max(0.0, self.qte_immune_timer - dt)
        if getattr(self, 'qte_break_hint', 0) > 0:
            self.qte_break_hint = max(0.0, self.qte_break_hint - dt)
        # v2.7.0 无畏冲锋：冲锋期间位移完全由冲撞系统接管（玩家只能转向）
        if getattr(self, 'fearless_charge_active', False):
            move_x, move_y = 0.0, 0.0
        # v2.9.33：被『伪神』处决读取期间完全无法移动
        if getattr(self, 'execution_locked', False):
            move_x, move_y = 0.0, 0.0
        new_x = self.x + move_x * self.speed * self.speed_mult * speed_mult * dt * 60
        new_y = self.y + move_y * self.speed * self.speed_mult * speed_mult * dt * 60

        # v2.2.6：记录本帧实际输入位移（供钩爪自我拉拽叠加，移动中也能被快速拉过去）
        _ox, _oy = self.x, self.y
        if world:
            new_rect_x = pygame.Rect(new_x - self.size, self.y - self.size, self.size * 2, self.size * 2)
            new_rect_y = pygame.Rect(self.x - self.size, new_y - self.size, self.size * 2, self.size * 2)
            if not world.check_collision(new_rect_x):
                self.x = new_x
            if not world.check_collision(new_rect_y):
                self.y = new_y
        else:
            self.x = new_x
            self.y = new_y
        self._inp_dx = self.x - _ox
        self._inp_dy = self.y - _oy

        # v2.7.0 无畏冲锋：冲锋期间玩家仅能改变方向，且转向速度大幅降低
        if getattr(self, 'fearless_charge_active', False):
            _target = math.degrees(mouse_angle)
            _diff = (_target - self.facing_angle + 180) % 360 - 180
            _max_step = FEARLESS_CHARGE_TURN_RATE * dt
            if abs(_diff) <= _max_step:
                self.facing_angle = _target
            else:
                self.facing_angle += _max_step if _diff > 0 else -_max_step
            self.facing_angle = (self.facing_angle + 360) % 360
        elif not getattr(self, 'facing_locked', False):
            self.facing_angle = math.degrees(mouse_angle)

        for w in self.weapons:
            w.reload_speed_mult = self.reload_speed_mult
            w.update(dt)

        for skill_type in list(self.active_skills.keys()):
            self.active_skills[skill_type] -= dt
            if self.active_skills[skill_type] <= 0:
                del self.active_skills[skill_type]

        if self.riot_gear.equipped or self.riot_gear.riot_gear_cd_timer > 0 or self.riot_gear.grapple_active or self.riot_gear.grapple_cooldown > 0:
            self.riot_gear.update(dt, self.x, self.y, self.facing_angle, self.speed_mult, cd_reduction_mult=self.cooldown_mult, player=self)

        if float(getattr(self, 'elbow_disarm_timer', 0.0) or 0.0) > 0:
            self.elbow_disarm_timer = max(0.0, self.elbow_disarm_timer - dt)
        if self.riot_gear_cooldown > 0:
            self.riot_gear_cooldown -= dt

        if self.invincible_timer > 0:
            self.invincible_timer -= dt

        # 钢铁意志检测
        steel_skill = self.skill_tree.get_skill(SkillType.STEEL_WILL)
        if steel_skill and steel_skill.current_level > 0:
            hp_threshold = 0.3
            if self.hp / self.max_hp < hp_threshold and not self.steel_will_active:
                self.steel_will_active = True
                self.steel_will_flash_timer = 2.0
            elif self.hp / self.max_hp >= hp_threshold + 0.05:
                self.steel_will_active = False
        if self.steel_will_active:
            self.steel_will_flash_timer -= dt

        # 堡垒检测
        fortress_skill = self.skill_tree.get_skill(SkillType.FORTRESS)
        if fortress_skill and fortress_skill.current_level > 0:
            self.fortress_active = (abs(move_x) < 0.1 and abs(move_y) < 0.1)

        # 创伤效果衰减
        if self.trauma > 0:
            self.trauma = max(0, self.trauma - self.trauma_decay * dt)

        # 后坐力恢复
        self.recoil_offset[0] *= max(0, 1 - self.recoil_recovery * dt)
        self.recoil_offset[1] *= max(0, 1 - self.recoil_recovery * dt)

        # 枪口闪光衰减
        if self.muzzle_flash_timer > 0:
            self.muzzle_flash_timer -= dt

    def ensure_safe_position(self, world):
        """确保玩家不在障碍物内"""
        if world and not world.is_position_safe(self.x, self.y, self.size):
            self.x, self.y = world.find_safe_position(self.x, self.y, self.size)

    def _update_stats(self):
        """v2.9.30：技能数值统一走 balance.py 的上限表

        以前这里是纯线性叠加，被动技能 max_level=99 时护甲能堆到 240%、
        闪避 150%、冷却缩减 -300%，等于无敌 + 技能无 CD。现在每项都 clamp。
        角色词条走 char_* 持久字段（不再在这里被重置）。
        """
        import balance as _bal
        skill = self.skill_tree

        _char_hp = float(getattr(self, "char_hp_bonus", 0.0) or 0.0)
        _char_crit = float(getattr(self, "char_crit_bonus", 0.0) or 0.0)
        _char_speed = float(getattr(self, "char_speed_ratio", 0.0) or 0.0)

        health_skill = skill.get_skill(SkillType.HEALTH_UP)
        _hp_lv = health_skill.current_level if health_skill else 0
        _hp_mult = min(1.0 + _hp_lv * 0.2, _bal.CAP_MAX_HP_MULT)
        self.max_hp = (100.0 + _char_hp) * _hp_mult
        if self.hp > self.max_hp:
            self.hp = self.max_hp

        speed_skill = skill.get_skill(SkillType.SPEED_UP)
        _spd_lv = speed_skill.current_level if speed_skill else 0
        self.speed_mult = min(1.0 + _spd_lv * 0.1 + _char_speed,
                              _bal.CAP_SPEED_MULT)

        damage_skill = skill.get_skill(SkillType.DAMAGE_UP)
        if damage_skill:
            self.damage_mult = min(1.0 + damage_skill.current_level * 0.15,
                                   _bal.CAP_DAMAGE_MULT)

        fire_rate_skill = skill.get_skill(SkillType.FIRE_RATE_UP)
        if fire_rate_skill:
            self.fire_rate_mult = min(1.0 + fire_rate_skill.current_level * 0.1,
                                      _bal.CAP_FIRE_RATE_MULT)

        reload_skill = skill.get_skill(SkillType.RELOAD_SPEED)
        if reload_skill:
            self.reload_speed_mult = min(1.0 + reload_skill.current_level * 0.15,
                                         _bal.CAP_RELOAD_MULT)

        crit_skill = skill.get_skill(SkillType.CRIT_CHANCE)
        _crit_lv = crit_skill.current_level if crit_skill else 0
        self.crit_chance = min(0.05 + _crit_lv * 0.05 + _char_crit,
                               _bal.CAP_CRIT_CHANCE)

        crit_dmg_skill = skill.get_skill(SkillType.CRIT_DAMAGE)
        if crit_dmg_skill:
            self.crit_damage = min(1.5 + crit_dmg_skill.current_level * 0.25,
                                   _bal.CAP_CRIT_DAMAGE)

        ls_skill = skill.get_skill(SkillType.LIFE_STEAL)
        if ls_skill:
            self.life_steal = min(ls_skill.current_level * 0.03,
                                  _bal.CAP_LIFE_STEAL)

        pickup_skill = skill.get_skill(SkillType.PICKUP_RANGE)
        if pickup_skill:
            self.pickup_range = min(80 + pickup_skill.current_level * 25,
                                    _bal.CAP_PICKUP_RANGE)

        exp_skill = skill.get_skill(SkillType.EXP_BOOST)
        if exp_skill:
            self.exp_mult = min(1.0 + exp_skill.current_level * 0.15,
                                _bal.CAP_EXP_MULT)

        cd_skill = skill.get_skill(SkillType.COOLDOWN_REDUCTION)
        _cd_lv = cd_skill.current_level if cd_skill else 0
        self.cooldown_mult = max(1.0 - _bal.CAP_COOLDOWN_REDUCTION,
                                 min(1.0, 1.0 - _cd_lv * 0.1))

        # v2.9.31：护甲强化改为「魔法抗性强化」——只对魔法/爆炸/元素伤害生效
        armor_skill = skill.get_skill(SkillType.ARMOR_UP)
        self.magic_resist = min((armor_skill.current_level if armor_skill else 0) * 0.05,
                                _bal.CAP_ARMOR)
        self.armor = self.get_armor_reduction()

        dodge_skill = skill.get_skill(SkillType.DODGE_CHANCE)
        self.dodge_chance = min((dodge_skill.current_level if dodge_skill else 0) * 0.05,
                                _bal.CAP_DODGE)

        # 肾上腺素等级同步（体力加成在 update 动态应用）
        ad_skill = skill.get_skill(SkillType.ADRENALINE)
        if ad_skill and getattr(self, 'riot_gear', None) is not None:
            self.riot_gear.adrenaline_level = ad_skill.current_level

        regen_skill = skill.get_skill(SkillType.REGENERATION)
        _regen_lv = regen_skill.current_level if regen_skill else 0
        self.regen_rate = min(_regen_lv * 0.01, _bal.CAP_REGEN_RATE) * self.max_hp

    def gain_exp(self, amount):
        self.exp += int(amount * self.exp_mult)
        while self.exp >= self.exp_to_level:
            self.exp -= self.exp_to_level
            self.level_up()

    def level_up(self):
        self.level += 1
        self.exp_to_level = int(100 * (1.2 ** (self.level - 1)))
        self.skill_tree.skill_points += 1
        self.max_hp += 10
        self.hp = min(self.hp + 20, self.max_hp)
        # v2.5.2 多级连升逐级弹卡：累计待结算次数，仅首次生成卡片；
        # 选卡确认后若还有剩余级数则再次弹卡（玩家升级属性已全部结算）
        self.pending_levels = getattr(self, 'pending_levels', 0) + 1
        self.pending_level_up = True
        if self.pending_levels == 1:
            self.skill_cards = self.skill_tree.get_random_skill_cards(getattr(self, 'skill_slot_count', 3))
        # 解锁全局技能树（三选一出现过就算）
        try:
            from skill_tree_view import skill_tree_unlock_manager
            for sc in self.skill_cards:
                stype = getattr(sc, 'skill_type', getattr(sc, 'type', None))
                if stype:
                    skill_tree_unlock_manager.unlock_skill(stype)
        except Exception:
            pass

    def take_damage(self, damage, damage_type="melee", from_front=False, attack_x=None, attack_y=None, bypass_dodge=False, source="zombie", incoming_angle=None, resist_scale=1.0, lock_hp=None, attacker=None, is_railgun=False):
        # 开发者模式：无敌
        if getattr(self, 'dev_god', False):
            return 0
        # v2.5.8 开发者：抗尸——只免疫僵尸造成的伤害，玩家造成的伤害照吃
        # （PvP 调试核心：可以安心刷怪，但依然会被敌对玩家击杀）
        if getattr(self, 'dev_zombie_immune', False) and source != "player":
            return 0
        # v2.5.1 阵营载具乘客：受到的伤害记在载具血条上（乘客本体不扣血）
        _rv = getattr(self, 'riding_vehicle', None)
        if _rv is not None and getattr(_rv, 'alive', False):
            _rv_applied = _rv.take_damage(max(1, int(damage)), damage_type=damage_type)
            # v3.0.0：返回载具实际扣血，爆炸 AOE 才能在车身上飘出伤害数字，
            # 旧版固定 return 0 会让 apply_area_damage 把飘字覆盖成 0。
            return float(_rv_applied if _rv_applied is not None else 0.0)
        # v2.1.3：同屏双人升级选卡期间该玩家免伤（临时脱锁，选卡完成后恢复）
        # v2.5.6：改为「限时免伤」——只保护选卡刚开始的 grace 秒数，
        # 防止玩家故意停在升级界面无限吃无敌（且怪物不再锁定他）
        if getattr(self, 'upgrade_paused', False) and getattr(self, 'upgrade_grace_timer', 0) > 0:
            return 0
        # v2.1.6：倒地（等待救援）期间无敌——脱锁无敌机制完整闭环：
        # 怪物目标选择已排除倒地者，此处兜底所有遗漏路径（锁定技能/AOE/DOT/盾冲/钩爪/残留投射物）
        if getattr(self, 'downed', False):
            return 0
        # v2.22.13 PvP 毒圈击杀成就：记录最后一次实际命中是否来自玩家及其攻击者。
        # 走到这里说明伤害已通过无敌/载具/免伤等早退，是真实结算的一击。
        try:
            if (source == "player" and attacker is not None and attacker is not self
                    and hasattr(attacker, "weapons") and hasattr(attacker, "riot_gear")):
                self.last_pvp_attacker = attacker
                self._last_hit_by_player = True
            else:
                self._last_hit_by_player = False
        except Exception:
            pass
        # ---- v2.9.12：统一伤害计算（基础伤害 × 倍率 → 状态易伤 → 抗性） ----
        from combat_pkg import coerce_packet, resolve_damage
        _pkt = coerce_packet(damage, damage_type=damage_type,
                             source=source, attack_x=attack_x, attack_y=attack_y,
                             resist_scale=resist_scale)
        _res = resolve_damage(_pkt, self)
        self.last_damage_result = _res
        damage = _res.final
        if damage <= 0:
            return 0
        # v2.9.31 格挡系统已删除：不再调用 block.try_block
        # 角色受伤减免（如铁壁）
        dmg_reduce = getattr(self, 'dmg_reduce', 0.0)
        if dmg_reduce > 0:
            # v2.9.30：直减免伤封顶 60%，否则多来源叠加会让伤害归零
            try:
                import balance as _bal
                dmg_reduce = _bal.clamp(dmg_reduce, _bal.CAP_DMG_REDUCE)
            except Exception:
                dmg_reduce = min(dmg_reduce, 0.6)
            damage = max(0, damage * (1.0 - dmg_reduce))
        # v2.7.0 无畏冲锋：冲锋期间任意伤害减伤 50%
        if getattr(self, 'fearless_charge_active', False):
            damage = max(0, damage * (1.0 - FEARLESS_CHARGE_DAMAGE_REDUCTION))
        # Mod 钩子：玩家受伤 - 允许 mod 修改伤害值
        try:
            import mod_loader
            results = mod_loader.trigger_hook("on_player_damage", damage)
            if results:
                # 取最后一个非 None 的返回值作为新伤害
                for r in reversed(results):
                    if r is not None and isinstance(r, (int, float)):
                        damage = r
                        break
        except Exception:
            pass
        # Mod 钩子：伤害结算（受害者=玩家）
        try:
            import mod_loader
            for _v in reversed(mod_loader.trigger_hook("on_damage_dealt", self, damage, damage_type, None)):
                if isinstance(_v, (int, float)):
                    damage = _v
                    break
        except Exception:
            pass
        
        # v2.6.5 修复：来自玩家的远程伤害（子弹）跳过无敌帧检查，允许多发子弹连续命中
        _skip_invincible = (source == "player" and damage_type == "ranged")
        if not _skip_invincible and self.invincible_timer > 0:
            return 0

        # v2.2.0 载具期间：玩家无敌，伤害转移给载具专属血条（不应用回血）
        _veh = getattr(self, 'vehicle', None)
        if _veh is not None and getattr(_veh, 'alive', False):
            _veh_applied = _veh.take_damage(damage, damage_type)
            # v3.0.0：返回载具实际扣血（同上，保证爆炸/炮击飘字与统计正确）
            return float(_veh_applied if _veh_applied is not None else 0.0)

        # 闪避检测（PvP 弹道/爆炸/激光命中时 bypass_dodge=True，命中必然扣血，修复"数字有但没扣血"）
        if not bypass_dodge and random.random() < self.dodge_chance:
            return 0  # 完全闪避

        # 钢铁意志减伤
        steel_skill = self.skill_tree.get_skill(SkillType.STEEL_WILL)
        if steel_skill and steel_skill.current_level > 0 and self.steel_will_active:
            reduction = 0.3 + steel_skill.current_level * 0.1
            damage *= (1 - reduction)

        # 堡垒减伤（v2.10.7：按等级 30%/36%/42%，旧版三级同值、词条写着会涨）
        if self.fortress_active:
            fortress_skill = self.skill_tree.get_skill(SkillType.FORTRESS)
            if fortress_skill and fortress_skill.current_level > 0:
                _f_red = min(0.75, 0.24 + 0.06 * fortress_skill.current_level)
                damage *= (1 - _f_red)

        # v2.14.0 战地生命舱：范围内减伤（不叠护甲，离开即失效）
        if self.medic_cover_timer > 0:
            damage *= float(getattr(self, 'medic_cover_mult', 1.0))
        # v2.11.0 能量镜面护盾：**先吃下整段伤害**（不吃护甲/爆炸抗性/魔法抗性的折扣）。
        # 旧顺序是"护甲先削 80%，再让护盾吃剩下的 20%" —— 实机上轨道炮打盾只掉 20% 盾值，
        # 看起来像"护盾没承伤"。现在护盾是真正的第一层血条：任何伤害原样扣盾，
        # 打穿才轮到护甲与血条，所以盾值掉得飞快，符合"承受所有伤害"的设定。
        _mirror_soak = 0.0
        if (self.mirror_active and float(self.mirror_timer) > 0
                and float(self.mirror_hp) > 0 and float(damage) > 0):
            _mirror_soak = min(float(self.mirror_hp), float(damage))
            damage = max(0.0, float(damage) - _mirror_soak)
            # v2.10.9：能量系（轨道炮/湮灭射线/闪电链/等离子…）统一走「几何反射」，
            # 不再只有 is_railgun 一条分支 —— 用户要求所有能量武器与技能同规则。
            _is_energy = bool(is_railgun) or str(damage_type).lower() in (
                "energy", "thunder", "laser", "plasma", "rail", "lightning")
            try:
                self._mirror_on_damage(_mirror_soak, attacker, _is_energy,
                                       incoming_angle, attack_x, attack_y,
                                       allow_reflect=(str(damage_type) != "mirror"))
            except Exception:
                pass

        # v2.9.31 护甲减伤：按等级换算减伤，并消耗耐久（耐久归零即爆甲）
        damage = self.absorb_with_armor(damage)
        # v2.9.44：护甲的**爆炸抗性** —— 爆炸是钝性冲击，硬质护甲对它的吸收
        # 明显好过刀砍/子弹（手雷、制导导弹、集束弹、核弹都属这一类）。
        # 只在护甲还有耐久时生效，爆甲后自然归零。
        if str(damage_type).lower() in self.EXPLOSION_DAMAGE_TYPES:
            damage *= (1.0 - self.get_explosion_resist())
        # 魔法抗性：仅对魔法/爆炸/元素类伤害生效
        if damage_type in ("magic", "explosion", "fire", "poison", "energy", "thunder"):
            damage *= (1.0 - self.magic_resist)

        # Buff系统受伤倍率（包含狂暴、护盾、燃烧等）
        damage *= self.buff_manager.get_damage_taken_mult()

        # v2.2.0 优化格挡判定：盾牌几何命中优先（矩形碰撞或60°方向），再交给防爆套装结算
        # v2.9.31 格挡系统已全面删除：不再做任何盾牌几何/方向格挡判定
        blocked = False
        actual_damage = self.riot_gear.take_damage(damage, damage_type, from_front, attack_x, attack_y, blocked=blocked)
        # v2.9.23 湮灭射线锁血制：每次命中至少扣 1 点，精确收敛到下限，
        # 不受护甲 / 格挡 / buff 把小额帧伤截成 0 的影响，且永不致死。
        if lock_hp is not None:
            try:
                _floor = max(0, int(lock_hp))
                self.hp = max(_floor, self.hp - max(1.0, float(actual_damage)))
                self.alive = True
                self.downed = False
            except Exception:
                self.hp -= actual_damage
        else:
            self.hp -= actual_damage
        # v2.8.0 死亡详情：登记本次伤害来源（actual_damage 为格挡/护甲后的真实扣血）
        if actual_damage > 0:
            self._log_damage(actual_damage, damage_type, source, attack_x, attack_y)
        self.last_actual_damage = float(actual_damage)
        # v2.10.6：镜面反伤 / 护盾耐久
        # v2.10.7：护盾承伤已在上面的 take_damage 入口结算，这里不再重复调用
        # （否则同一笔伤害会扣两次盾值，护盾瞬间蒸发）。
        # v2.9.9：**删除受伤后的通用无敌帧**。
        # 原逻辑"非玩家远程伤害命中后设置 0.3s 无敌"会让近战类伤害
        # （剑气/吸血斩/肘击/载具撞击/钩爪撞击）在 0.3 秒内完全无效 ——
        # 表现为 PvP 下打敌人玩家"只有第一下有效，后面全不掉血"。
        # invincible_timer 现在**只由冲刺类技能词条写入**（见 mix_skills）。

        # 创伤效果 - 增强
        trauma_add = min(0.7, actual_damage / self.max_hp * 3)
        self.trauma = min(1.0, self.trauma + trauma_add)

        # v2.10.6 涅槃残响：致命伤瞬间强制满血复活（每局一次）
        if self.hp <= 0:
            try:
                if self._try_nirvana_echo():
                    pass
            except Exception:
                pass
        # 神性窗口 / 崩解期内不允许被击杀（"免疫处决"的兜底：任何致死伤害都留 1 血）
        # 崩解期也要兜住：否则最后 1.4 秒被流弹补刀会在血条降到 1 之前直接死。
        if (getattr(self, "second_wind_timer", 0.0) > 0 or
                getattr(self, "second_wind_fade", 0.0) > 0) and self.hp < 1:
            self.hp = 1
            self.alive = True
            self.downed = False
            self.permanently_dead = False
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            # v2.8.2：致命一击已记录 → 冻结日志，保住真正的死因数据
            self._damage_log_frozen = True
        # v2.9.32：返回真实扣血值，供伤害数字/统计使用（修复"数字与实际扣血不符"）
        return float(actual_damage)

    # ==================== v2.10.6 能量镜面护盾 ====================
    MIRROR_SHIELD_BASE = 160.0
    MIRROR_SHIELD_PER_LV = 70.0
    MIRROR_DURATION_BASE = 8.0
    MIRROR_DURATION_PER_LV = 1.0
    MIRROR_REFLECT_BASE = 0.18
    MIRROR_REFLECT_PER_LV = 0.06
    MIRROR_EXEC_NAME_LEVEL = 5

    def start_mirror_shield(self, level):
        """展开镜面护盾：等级决定护盾值/持续时间/返还比例，满级多 1 次格挡处决。"""
        lv = max(1, min(5, int(level or 1)))
        self.mirror_active = True
        self.mirror_level = lv
        self.mirror_max_hp = self.MIRROR_SHIELD_BASE + self.MIRROR_SHIELD_PER_LV * (lv - 1)
        self.mirror_hp = self.mirror_max_hp
        self.mirror_timer = self.MIRROR_DURATION_BASE + self.MIRROR_DURATION_PER_LV * lv
        self.mirror_reflect = self.MIRROR_REFLECT_BASE + self.MIRROR_REFLECT_PER_LV * lv
        if lv >= self.MIRROR_EXEC_NAME_LEVEL:
            self.mirror_exec_block = max(self.mirror_exec_block, 1)
        self.mirror_break_flash = 0.0
        return True

    def mirror_radius(self):
        """护盾在世界里的半径（必须与 renderer_pkg/draw_shield.py 的公式一致）。"""
        try:
            return 40.0 + min(12.0, float(self.mirror_max_hp) / 220.0 * 10.0)
        except Exception:
            return 40.0

    def stop_mirror_shield(self, broken=False):
        self.mirror_active = False
        self.mirror_timer = 0.0
        self.mirror_hp = 0.0
        self.mirror_break_flash = 0.35 if broken else 0.0

    def mirror_blocks_execution(self):
        """满级镜界：消耗 1 次机会格挡伪神处决（返回 True=挡下）。"""
        # 满级镜界本身就是常驻的镜面：即使这一秒没按技能，也保留 1 次格挡
        if (self.mirror_active or int(getattr(self, "mirror_level", 0) or 0) >= self.MIRROR_EXEC_NAME_LEVEL) \
                and int(self.mirror_exec_block) > 0:
            self.mirror_exec_block -= 1
            return True
        return False

    def _mirror_flush_rail(self):
        """把攒起来的轨道炮帧伤合成一发反射弹（返回事件或 None）。"""
        _amt = float(getattr(self, "mirror_rail_acc", 0.0) or 0.0)
        _src = getattr(self, "mirror_rail_src", None)
        _ang = float(getattr(self, "mirror_rail_ang", 0.0) or 0.0)
        _ox, _oy = getattr(self, "mirror_rail_ox", None), getattr(self, "mirror_rail_oy", None)
        self.mirror_rail_acc = 0.0
        self.mirror_rail_idle = 0.0
        self.mirror_rail_src = None
        if _amt < 1.0 or _src is None:
            return None
        ev = {
            "kind": "rail", "attacker": _src, "amount": _amt,
            "angle": _ang, "x": self.x, "y": self.y,
            "ox": _ox, "oy": _oy,
            "radius": self.mirror_radius(),
            "energy": True,
        }
        self.mirror_pending.append(ev)
        self.mirror_reflect_total += _amt
        return ev

    def _mirror_on_damage(self, amount, attacker, is_railgun, incoming_angle=None,
                          attack_x=None, attack_y=None, allow_reflect=True):
        """护盾吞伤结算：从护盾值里扣掉 amount，并按伤害类型排队返还事件。

        v2.10.7：伤害已经由 take_damage 拦在护盾上（血条不再掉），这里只负责
        扣护盾值 + 生成反伤/反射。轨道炮这类"每帧一点点"的持续光束不再逐帧
        生成一颗看不见的迷你反射弹，而是攒够一发再打回去。
        """
        if amount <= 0:
            return
        if not self.mirror_active or self.mirror_timer <= 0 or self.mirror_hp <= 0:
            return
        # v2.11.0：扣盾只在这里做一次。take_damage 里只负责把伤害从 damage 中
        # 剥离出来（不再重复扣 mirror_hp），否则同一笔伤害会双倍掉盾。
        self.mirror_hp = max(0.0, self.mirror_hp - float(amount))
        if allow_reflect and attacker is not None:
            if is_railgun:
                # 轨道炮：按入射角度原路反射（100% 伤害），攒满一发再走真实弹道
                _ang = incoming_angle
                if _ang is None:
                    try:
                        _ang = math.degrees(math.atan2(float(attacker.y) - self.y,
                                                       float(attacker.x) - self.x))
                    except Exception:
                        _ang = float(self.facing_angle)
                self.mirror_rail_acc += float(amount)
                self.mirror_rail_ang = float(_ang or 0.0)
                self.mirror_rail_src = attacker
                # v2.11.0：入射源点必须是**发射源**，不能是弹丸命中瞬间的坐标。
                # 高速弹丸命中点就在盾面上，拿它当源点会让「入射弹道 ∩ 护盾圆」
                # 退化成零点，反射光线看起来像从盾里凭空冒出来。
                _near_shield = True
                if attack_x is not None and attack_y is not None:
                    try:
                        _near_shield = math.hypot(float(attack_x) - self.x,
                                                  float(attack_y) - self.y) <= float(self.mirror_radius()) * 1.15
                    except Exception:
                        _near_shield = True
                if attack_x is None or attack_y is None or _near_shield:
                    _att_x = getattr(attacker, "x", None)
                    _att_y = getattr(attacker, "y", None)
                    if _att_x is not None and _att_y is not None:
                        attack_x, attack_y = float(_att_x), float(_att_y)
                    else:
                        _ra = math.radians(float(_ang or 0.0))
                        _dist = max(160.0, float(self.mirror_radius()) * 4.0)
                        attack_x = float(self.x) + math.cos(_ra) * _dist
                        attack_y = float(self.y) + math.sin(_ra) * _dist
                self.mirror_rail_ox, self.mirror_rail_oy = attack_x, attack_y
                self.mirror_rail_idle = 0.18   # 光束中断 0.18s 就算这一段结束
                if self.mirror_rail_acc >= 16.0:
                    self._mirror_flush_rail()
            else:
                _out = float(amount) * float(self.mirror_reflect)
                if _out >= 1.0:
                    self.mirror_pending.append({
                        "kind": "reflect", "attacker": attacker, "amount": _out,
                        "x": self.x, "y": self.y,
                        "ox": attack_x, "oy": attack_y,
                    })
                    self.mirror_reflect_total += _out
        if self.mirror_hp <= 0:
            if is_railgun:
                self._mirror_flush_rail()
            self.stop_mirror_shield(broken=True)

    # ==================== v2.10.6 涅槃残响 ====================
    # v2.10.9：神性窗口 30s → 10s（用户要求），改用「范围清算」补足强度
    NIRVANA_DURATION = 10.0
    NIRVANA_FADE_TIME = 1.4
    NIRVANA_EXEC_RADIUS = 460.0    # 涅槃瞬间清算半径（Boss 除外）

    def nirvana_available(self):
        try:
            _sk = self.skill_tree.get_skill(SkillType.NIRVANA_ECHO)
        except Exception:
            return False
        return bool(_sk and _sk.current_level >= 1 and not self.second_wind_used)

    def _try_nirvana_echo(self):
        """死亡瞬间：满血复活 + 30 秒神性（每局一次）。返回是否触发。"""
        if not self.nirvana_available():
            return False
        if getattr(self, "downed", False) or getattr(self, "permanently_dead", False):
            return False
        self.second_wind_used = True
        self.hp = float(self.max_hp)
        self.alive = True
        self.downed = False
        self.permanently_dead = False
        self.execution_locked = False
        self.second_wind_timer = self.NIRVANA_DURATION
        self.second_wind_fade = 0.0
        self.second_wind_total += 1
        self.nirvana_just_activated = True
        try:
            self.buff_manager.clear_debuffs()
        except Exception:
            pass
        try:
            from buff import BuffType as _BT
            # 一个「涅槃」buff 承载全部词条（攻速+80%/伤害×2/移速+40%/受伤-50%），
            # 旧写法用 HASTE(+40%)+IRON_SKIN(-30%) 拼，和技能描述对不上。
            self.buff_manager.add_buff(_BT.NIRVANA, duration=self.NIRVANA_DURATION)
            self.buff_manager.add_buff(_BT.INVINCIBLE, duration=1.5)
        except Exception:
            # buff 表异常（老存档/Mod 改过 BuffType）不能让复活本身失败，
            # 否则会出现「涅槃触发瞬间报错 + 人也没活过来」的双重故障。
            pass
        return True

    def _log_damage(self, amount, dtype, source, attack_x, attack_y):
        """v2.8.2 死亡详情：登记一条伤害记录（环形缓冲，最多 MAX_DAMAGE_LOG 条）

        关键修复：玩家倒地/死亡后**立即冻结**日志。
        旧实现会继续记录后续伤害（尸体被 AOE 溅射、残留 DOT 等），
        把真正致死那几秒的数据挤出环形缓冲 —— 用户看到的死亡详情
        就变成了"死后挨的无关伤害"，找不到真正死因。
        """
        try:
            if getattr(self, '_damage_log_frozen', False):
                return
            if getattr(self, 'downed', False) or getattr(self, 'permanently_dead', False) \
                    or not getattr(self, 'alive', True):
                self._damage_log_frozen = True
                return
            self.damage_log.append({
                "t": time.monotonic(),
                "amount": round(float(amount), 1),
                "type": str(dtype),
                "source": str(source),
                "x": attack_x, "y": attack_y,
                "hp": max(0, float(self.hp)),
            })
            if len(self.damage_log) > self.MAX_DAMAGE_LOG:
                del self.damage_log[:len(self.damage_log) - self.MAX_DAMAGE_LOG]
        except Exception:
            pass

    def death_detail(self, window=12.0, limit=20):
        """v2.8.0 死亡详情面板数据：最近 window 秒内对本人造成伤害的来源与数值

        返回 [(距死亡秒数, 伤害值, 类型, 来源描述, 剩余HP)]，按时间倒序（最近在前）。
        """
        try:
            _now = getattr(self, '_damage_log_frozen_at', None) or time.monotonic()
            _out = []
            for _r in reversed(self.damage_log):
                # v2.8.4：基准是冻结时刻（死亡瞬间），不是实时时钟
                _ago = _now - _r.get("t", _now)
                if _ago > window:
                    break
                _out.append({
                    "ago": round(_ago, 2),
                    "amount": _r.get("amount", 0.0),
                    "type": _r.get("type", ""),
                    "source": _r.get("source", ""),
                    "hp": _r.get("hp", 0),
                    "x": _r.get("x"), "y": _r.get("y"),
                })
                if len(_out) >= limit:
                    break
            return _out
        except Exception:
            return []

    def freeze_damage_log(self):
        """v2.8.2：死亡瞬间冻结伤害日志，并返回快照（供死亡详情页面使用）

        v2.8.4：同时记录**冻结时刻** `_damage_log_frozen_at`。
        此后所有"距死亡 N 秒"都以这个时刻为基准计算 —— 不再用实时
        `time.monotonic()`，否则玩家在结算页多停留一会儿，
        每条伤害的"距死亡"就会一直往后走，超过窗口后被过滤掉，
        表现为"看一会伤害全没了"。
        """
        try:
            self._damage_log_frozen = True
            self._damage_log_frozen_at = time.monotonic()
            return list(self.damage_log)
        except Exception:
            return []

    # ==================== v2.9.31 护甲体系 ====================
    # v2.10.7 重做：「护甲承伤、护甲先坏」。
    #   旧版护甲只减伤 10~46%，剩余伤害全进血条 —— 穿着满级甲像没穿。
    #   现在护甲有两层作用：先按等级减伤，再把剩余伤害的大头也吃进耐久，
    #   也就是「有甲时血条几乎不掉、甲掉得飞快」，甲一爆就回到纯伤。
    ARMOR_REDUCTION = (0.0, 0.18, 0.24, 0.30, 0.36, 0.42, 0.48)
    ARMOR_MAX_DUR = (0.0, 120.0, 170.0, 220.0, 280.0, 340.0, 420.0)
    # v2.10.9：护甲改为「高强度短续航」——减伤之后再由护甲吞掉 80%，
    # 有甲时血条几乎不掉；但耐久按 5 倍消耗，甲会碎得很快。
    # 甲一碎就彻底裸奔（纯伤），符合用户"护甲承伤较多、坏得更快"的要求。
    ARMOR_SOAK = 0.90
    ARMOR_DRAIN = 7.0
    # v2.9.44：护甲附带的爆炸抗性（在护甲减伤之后**再乘一次**，不叠加到别的抗性表里）
    ARMOR_EXPLOSION_RESIST = (0.0, 0.06, 0.09, 0.12, 0.15, 0.18, 0.22)
    EXPLOSION_DAMAGE_TYPES = ("explosion", "blast", "grenade", "nuke",
                              "airstrike", "missile", "fireball")

    def get_armor_reduction(self):
        _lv = int(getattr(self, "armor_level", 0) or 0)
        _rune = max(0.0, float(getattr(self, "armor_rune_bonus", 0.0) or 0.0))
        _eq = 0.0 if (_lv <= 0 or float(getattr(self, "armor_durability", 0.0) or 0.0) <= 0.0)             else self.ARMOR_REDUCTION[min(_lv, 6)]
        return min(0.75, _eq + _rune)

    def get_explosion_resist(self):
        """护甲爆炸抗性（0~22%）。耐久耗尽/未穿护甲 = 0。"""
        _lv = int(getattr(self, "armor_level", 0) or 0)
        if _lv <= 0 or float(getattr(self, "armor_durability", 0.0) or 0.0) <= 0.0:
            return 0.0
        try:
            return min(0.35, float(self.ARMOR_EXPLOSION_RESIST[min(_lv, 6)]))
        except Exception:
            return 0.0

    def equip_armor(self, level):
        """拾取护甲：同级只修补，更高等级则替换（耐久按满值）"""
        _lv = max(1, min(6, int(level)))
        if _lv <= int(getattr(self, "armor_level", 0) or 0):
            # 同级/更低：转化为耐久修补
            self.repair_armor(self.armor_max_durability * 0.45)
            return False
        self.armor_level = _lv
        self.armor_max_durability = self.ARMOR_MAX_DUR[_lv]
        self.armor_durability = self.armor_max_durability
        self.armor = self.get_armor_reduction()
        return True

    def repair_armor(self, amount):
        if int(getattr(self, "armor_level", 0) or 0) <= 0:
            return 0.0
        _max = float(getattr(self, "armor_max_durability", 0.0) or 0.0)
        _before = float(getattr(self, "armor_durability", 0.0) or 0.0)
        self.armor_durability = min(_max, _before + max(0.0, float(amount)))
        return self.armor_durability - _before

    def upgrade_armor(self):
        """稀有升级件：护甲 +1 级（5→6 顶级），并回满耐久"""
        _lv = int(getattr(self, "armor_level", 0) or 0)
        if _lv <= 0:
            self.equip_armor(1)
            return True
        if _lv >= 6:
            self.repair_armor(self.armor_max_durability)
            return False
        self.armor_level = min(6, _lv + 1)
        self.armor_max_durability = self.ARMOR_MAX_DUR[self.armor_level]
        self.armor_durability = self.armor_max_durability
        self.armor = self.get_armor_reduction()
        return True

    def absorb_with_armor(self, damage):
        """v2.10.7 护甲结算：减伤 + 护甲吞伤，耐久按吞伤量快速消耗，归零即爆甲。

        与旧版（只减伤、耐久按吸收量 1.6 倍掉）的区别：
          * 剩余伤害的 80% 也由护甲承担 → 有甲时血条掉得很少（"承伤较多"）；
          * 耐久按 ARMOR_DRAIN（5.0 倍）消耗 → 甲很快就坏（"坏得更快"）；
          * 甲一坏 `armor_level=0`、耐久 0 → 此后完全纯伤，没有任何减免。
        """
        _red = self.get_armor_reduction()
        if _red <= 0 or damage <= 0:
            return damage
        _absorbed = damage * _red              # 减伤吃掉的
        _rest = damage - _absorbed
        _soak = _rest * self.ARMOR_SOAK        # 护甲继续吞掉的
        _out = _rest * (1.0 - self.ARMOR_SOAK)
        self.armor_durability = max(0.0, self.armor_durability - (_absorbed + _soak) * self.ARMOR_DRAIN)
        if self.armor_durability <= 0:
            self.armor_level = 0
            self.armor_max_durability = 0.0
            try:
                self._armor_break_pending = True
            except Exception:
                pass
        self.armor = self.get_armor_reduction()
        return _out

    def heal(self, amount):
        _before = float(self.hp)
        self.hp = min(self.hp + amount, self.max_hp)
        # v2.9.14：全模式统一的回复可视化事件（由 Game 每帧消费）。
        # 不在这里直接依赖 game，避免实体层与渲染层耦合。
        try:
            _real = self.hp - _before
            if _real > 0:
                if getattr(self, "_heal_fx_events", None) is None:
                    self._heal_fx_events = []
                self._heal_fx_events.append(float(_real))
                if len(self._heal_fx_events) > 8:
                    del self._heal_fx_events[:len(self._heal_fx_events) - 8]
        except Exception:
            pass

    def use_skill(self, skill_type):
        if skill_type in self.active_skills:
            return False
        skill = self.skill_tree.get_skill(skill_type)
        if not skill or skill.current_level == 0:
            return False

        cooldowns = {
            SkillType.DASH: 5.0, 
            SkillType.GRENADE: 8.0, 
            SkillType.TURRET: 15.0,
            SkillType.AIRSTRIKE: 20.0,
            SkillType.GRAPPLE_PULL: 6.0,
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
            SkillType.FEARLESS_CHARGE: 18.0,
        }
        cd = cooldowns.get(skill_type, 10.0) * self.cooldown_mult
        self.active_skills[skill_type] = cd
        return True

    def get_rect(self):
        return pygame.Rect(self.x - self.size, self.y - self.size, 
                          self.size * 2, self.size * 2)

    def draw(self, screen, camera_x, camera_y, font, scale=1.0, assets=None,
             own_view=True):
        """绘制玩家

        v2.8.7：`own_view=False` 表示"这是别人的视口"。
        钩爪的瞄准预瞄/锁定圈只在本人的视口绘制（详见 gear.draw 注释）。
        """
        px = int((self.x - camera_x) * scale)
        py = int((self.y - camera_y) * scale)
        # 用 render_size（泰坦符文体型增大用），碰撞仍用原 size
        draw_size = getattr(self, 'render_size', self.size)
        s = max(2, int(draw_size * scale))

        if self.invincible_timer > 0 and int(self.invincible_timer * 10) % 2 == 0:
            pass
        else:
            # 优先使用玩家贴图（防爆套装在身用护盾贴图）；缺失时退回几何绘制
            use_img = assets is not None and assets.has_image("player")
            shield_img = assets is not None and getattr(self.riot_gear, 'equipped', False) and assets.has_image("player_shield")
            if use_img or shield_img:
                key = "player_shield" if shield_img else "player"
                pimg = assets.get_image(key, s * 2, s * 2)
                screen.blit(pimg, (px - s, py - s))
                # 朝向指示线
                angle_rad = math.radians(self.facing_angle)
                end_x = px + math.cos(angle_rad) * int(25 * scale)
                end_y = py + math.sin(angle_rad) * int(25 * scale)
                pygame.draw.line(screen, WHITE, (px, py), (end_x, end_y), max(1, int(2 * scale)))
            else:
                pygame.draw.circle(screen, BLUE, (px, py), s)
                angle_rad = math.radians(self.facing_angle)
                end_x = px + math.cos(angle_rad) * int(25 * scale)
                end_y = py + math.sin(angle_rad) * int(25 * scale)
                pygame.draw.line(screen, WHITE, (px, py), (end_x, end_y), max(1, int(3 * scale)))

        # 武器程序化贴图（局内可见，随朝向旋转，独立于身体）
        try:
            from weapons import render_weapon_icon
            _cw = self.get_current_weapon()
            _wicon = render_weapon_icon(_cw.weapon_type)
            _off = int(16 * scale)
            _arad = math.radians(self.facing_angle)
            _wx = px + math.cos(_arad) * _off
            _wy = py + math.sin(_arad) * _off
            _rot = pygame.transform.rotate(_wicon, -self.facing_angle)
            _wrect = _rot.get_rect(center=(_wx, _wy))
            screen.blit(_rot, _wrect)
        except Exception:
            pass

        self.riot_gear.draw(screen, self.x, self.y, camera_x, camera_y, scale,
                             own_view=own_view)

        bar_width = int(40 * scale)
        bar_height = max(2, int(6 * scale))
        hp_ratio = self.hp / self.max_hp
        pygame.draw.rect(screen, RED, (px - bar_width // 2, py - s - max(6, int(12 * scale)), 
                                     bar_width, bar_height))
        pygame.draw.rect(screen, GREEN, (px - bar_width // 2, py - s - max(6, int(12 * scale)), 
                                       int(bar_width * hp_ratio), bar_height))

        level_text = font.render(f"Lv.{self.level}", True, WHITE)
        screen.blit(level_text, (px - int(20 * scale), py + s + max(2, int(5 * scale))))

        # 钢铁意志特效
        if self.steel_will_active:
            flash = abs(math.sin(self.steel_will_flash_timer * 5)) if self.steel_will_flash_timer > 0 else 0.5
            aura_color = (220, 20, 60, int(100 + 80 * flash))
            aura_surf = pygame.Surface((int(80*scale), int(80*scale)), pygame.SRCALPHA)
            pygame.draw.circle(aura_surf, aura_color, (int(40*scale), int(40*scale)), int(35*scale))
            screen.blit(aura_surf, (px - int(40*scale), py - int(40*scale)))
            if int(pygame.time.get_ticks() / 200) % 2 == 0:
                pygame.draw.circle(screen, CRIMSON, (px, py), int((s + 8) * scale), max(1, int(2*scale)))

        # v2.2.13 PvPvE 阵营标识：合作模式 team_id=0 不显示，PvP 时头顶 A/B 标签
        _tid = getattr(self, 'team_id', 0)
        if _tid and font is not None:
            try:
                _tc = (230, 90, 90) if _tid == 1 else (90, 200, 250)
                _tt = font.render('AB'[_tid % 2], True, _tc)
                screen.blit(_tt, _tt.get_rect(centerx=px, top=py - s - int(22 * scale)))
            except Exception:
                pass

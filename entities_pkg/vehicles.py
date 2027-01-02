#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.2.0 载具召唤物系统（结构化模块化设计，为同屏N人预留）

3 级载具：
  1. 大运重卡 (truck)：禁射击、可用其他技能、移速中等、撞击伤害、
     僵尸可伤载具（伤害记在载具专属血条，不应用回血），血条归零技能结束进 CD
  2. 99A 坦克 (tank)：血条更厚、速度更慢、可撞击；主炮 4 发弹夹
     （3 发高爆 ≈ 1 级手雷 + 1 发尾翼稳定穿甲弹可穿透尸群）、发射间隔长
  3. 武装直升机 (heli)：无视近战攻击、仅受远程+投掷物伤害、血量中、
     速度较快、机炮（自动连射）+ 火箭弹（CD）
"""
import math
import os

import pygame

from weapons import Projectile

# 载具图片目录（工具程序化生成 PNG 后放入）
VEHICLE_IMAGE_DIR = os.path.join(os.path.dirname(__file__), "..", "assets", "vehicles")

_VEHICLE_IMAGES = {}
_VEHICLE_TINT_CACHE = {}  # v2.2.10 智能着色缓存：tint 元组 -> 已着色 surface


def _tint_vehicle_image(img, tint, cache_key=None):
    """v2.2.10 载具智能着色：只把原图红色车身染成目标色（红→金→银三级），
    保留轮胎/车窗/车灯/阴影等非红色细节，避免整图纯色覆盖导致"配色太假"。
    按车身亮度保留明暗，结果缓存（每级一帧生成一次）。"""
    if tint is None:
        return img
    # v2.22.4：缓存 key 必须带**车型**，旧版只用 tint 元组 → 卡车着色后
    # 被坦克/武直直接拿去用（同一张图轮着显示），且下面 blit_array 丢 alpha。
    key = (cache_key or id(img), tuple(tint))
    if key in _VEHICLE_TINT_CACHE:
        return _VEHICLE_TINT_CACHE[key]
    try:
        import numpy as np
        # v2.22.8：先 copy（保留 per-pixel alpha），计算后只通过 pixels3d 的 RGB
        # 视图原地写回。绝不能用 surfarray.blit_array——它在部分 pygame 版本会把
        # alpha 一并冲成 255，透明四角变成不透明黑块（"载具黑底"真凶）。
        res = img.copy()
        arr = pygame.surfarray.pixels3d(res).astype(np.int32)  # 计算用副本
        r = arr[:, :, 0]
        g = arr[:, :, 1]
        b = arr[:, :, 2]
        # 红色车身判定：R 显著高于 G/B（红色大运经典款的车漆），且非纯黑轮胎/纯白高光
        mask = (r > g * 1.18) & (r > b * 1.18) & (r > 40) & (r < 245)
        lum = (r + g + b) / 3.0  # 保留原明暗
        tr, tg, tb = tint
        out = arr.copy()
        out[:, :, 0][mask] = np.clip(tr * lum / 128.0, 0, 255)[mask]
        out[:, :, 1][mask] = np.clip(tg * lum / 128.0, 0, 255)[mask]
        out[:, :, 2][mask] = np.clip(tb * lum / 128.0, 0, 255)[mask]
        del arr
        _rgbv = pygame.surfarray.pixels3d(res)
        _rgbv[:] = np.ascontiguousarray(out.astype(np.uint8))
        del _rgbv, out
        _VEHICLE_TINT_CACHE[key] = res
        return res
    except Exception:
        # 无 numpy/无头环境：用 BLEND_RGB_MULT 只乘 RGB，alpha 原样保留（不会出黑底）
        try:
            _t = pygame.Surface(img.get_size(), pygame.SRCALPHA)
            _t.fill((tint[0], tint[1], tint[2], 255))
            _img2 = img.copy()
            _img2.blit(_t, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
            return _img2
        except Exception:
            return img


def load_vehicle_images():
    """预加载载具图片（缺失时返回 None，调用方绘制回退图形）"""
    for vid in ("truck", "tank", "heli"):
        try:
            path = os.path.normpath(os.path.join(VEHICLE_IMAGE_DIR, f"{vid}.png"))
            if os.path.exists(path):
                surf = pygame.image.load(path)
                try:
                    surf = surf.convert_alpha()
                except Exception:
                    pass  # 无显示环境（测试/无头）直接使用原 surface
                # v2.22.8：不再做任何"按颜色抠底"。三张载具 PNG 本身就是透明底，
                # 早期的全局删暗色会挖空黑色轮胎/车窗，边缘 flood-fill 又会沿轮胎/旋翼
                # 轮廓把整台车抠没（玩家反馈"轮子黑色没了/武直只剩一点"）。
                # 运行时黑底的真正原因是染色 blit_array 冲掉 alpha，已在 _tint_vehicle_image
                # 改为只写 RGB 视图解决。这里仅确保是 32 位带 alpha 的 surface。
                try:
                    if surf.get_bitsize() < 32:
                        surf = surf.convert_alpha()
                except Exception:
                    pass
                _VEHICLE_IMAGES[vid] = surf
        except Exception:
            _VEHICLE_IMAGES.pop(vid, None)
    return _VEHICLE_IMAGES


class Vehicle:
    """玩家召唤载具：专属血条、不应用回血、可被僵尸破坏"""

    def __init__(self, vehicle_type, x, y, damage_mult=1.0, tint=None, level=1):
        self.type_id = vehicle_type          # v2.2.7 三级全为 "truck"（大运），tint 区分红/黄/银
        self.tint = tint                     # v2.2.7 载具皮肤色调（None=原图）
        self.level = max(1, min(3, int(level or 1)))  # v2.5.1 三级数值递增
        self.x = float(x)
        self.y = float(y)
        self.damage_mult = damage_mult
        self.facing_angle = 0.0
        # v2.5.1 阵营乘坐系统：owner=召唤者(司机)，passengers=同阵营乘客，owner_team 用于同阵营判定
        self.owner = None
        self.owner_team = 0
        self.passengers = []

        # === 类型属性表（等级1重卡为基础，2坦克、3武直增强）===
        base = {
            "hp": 540, "speed": 250, "size": 72, "ram_damage": 70,
            "immune_melee": False, "can_shoot": False,
            "mag_size": 0, "mag_left": 0, "reload_time": 0.0,
            "fire_rate": 0.0, "fire_timer": 0.0, "rocket_cd": 0.0,
            "armor_reduction": 0.0, "collision": 104,   # v2.22.8 随体型放大
        }
        if vehicle_type == "tank":
            base.update({
                "hp": 1080, "speed": 195, "size": 88, "ram_damage": 130,
                "can_shoot": True, "mag_size": 4, "mag_left": 4,
                "reload_time": 2.6, "fire_rate": 0.0, "armor_reduction": 0.35,
                "collision": 126,   # v2.22.8 坦克碰撞箱随体型放大
            })
        elif vehicle_type == "heli":
            base.update({
                "hp": 700, "speed": 340, "size": 74, "ram_damage": 95,
                "immune_melee": True, "can_shoot": True,
                "fire_rate": 0.14, "fire_timer": 0.0, "rocket_cd": 0.0,
                "armor_reduction": 0.15, "collision": 104,   # v2.22.8 武直碰撞箱
            })
        # v2.5.1 三级全为大运：属性按级增强（红→金→银），每级血量/撞击/车身/碰撞箱递增
        if vehicle_type == "truck" and self.level > 1:
            _lv_up = {
                2: {"hp": 900, "speed": 265, "ram_damage": 110, "size": 78, "collision": 114},
                3: {"hp": 1320, "speed": 282, "ram_damage": 160, "size": 86, "collision": 126},
            }.get(self.level, {})
            base.update(_lv_up)

        self.max_hp = base["hp"]
        self.hp = self.max_hp
        self.speed = base["speed"]
        self.size = base["size"]
        self.collision_radius = base.get("collision", self.size + 24)  # v2.5.0 碰撞箱（>渲染 size）
        # v2.5.5 贴合车体的多圆碰撞箱：沿车身轴向多圆近似长方形，替代单一圆形
        self._build_collision_hull()
        self.ram_damage = base["ram_damage"]
        self.immune_melee = base["immune_melee"]
        self.can_shoot = base["can_shoot"]
        self.mag_size = base["mag_size"]
        self.mag_left = base["mag_left"]
        self.reload_time = base["reload_time"]
        self.reload_timer = 0.0
        self.fire_rate = base["fire_rate"]
        self.fire_timer = 0.0
        self.rocket_cd = 0.0
        self.armor_reduction = base["armor_reduction"]

        self.dead = False
        self.shake_timer = 0.0
        self.image = _VEHICLE_IMAGES.get(vehicle_type)

    # ==================== 状态 ====================
    def visual_dims(self):
        """v2.22.4：载具的实际世界尺寸 (长, 宽)，由贴图长宽比 + 体型决定。"""
        _img = _VEHICLE_IMAGES.get(getattr(self, 'type_id', 'truck'))
        _asp = 0.66
        if _img is not None:
            _w, _h = _img.get_size()
            if _w > 0:
                _asp = float(_h) / float(_w)
        _len = float(self.size) * 2.0
        return _len, max(10.0, _len * _asp)

    def _build_collision_hull(self):
        """v2.22.4：碰撞箱**严格贴合贴图轮廓** —— 一张"胶囊"：车头方向 +X，
        圆沿长轴等距分布，半径取车身半宽，两端正好顶到贴图边缘。"""
        _len, _wid = self.visual_dims()
        _r = max(7.0, _wid * 0.475)          # 车身半宽（留一点内缩）
        _half = max(4.0, _len * 0.5 - _r)    # 圆心能走的最远距离
        self.collision_hull_rel = [
            (-_half, _r * 0.96),
            (-_half * 0.34, _r),
            (_half * 0.34, _r),
            (_half, _r * 1.04),              # 车头优先面
        ]
        self.collision_hull_rot = math.radians(getattr(self, 'facing_angle', 0.0))
        # 兜底半径（hull 失败时用）与贴图外接尺寸保持一致
        self.collision_radius = max(float(self.collision_radius or 0.0), _half + _r)

    def _hull_circles(self):
        """返回世界坐标下的碰撞圆列表 [(wx, wy, r), ...]（随 facing 旋转）"""
        try:
            _rot = math.radians(getattr(self, 'facing_angle', 0.0))
            _cos = math.cos(_rot)
            _sin = math.sin(_rot)
            _out = []
            for _dx, _r in self.collision_hull_rel:
                _wx = self.x + _dx * _cos
                _wy = self.y + _dx * _sin
                _out.append((_wx, _wy, _r))
            return _out
        except Exception:
            return [(self.x, self.y, max(6, self.size * 0.3))]

    def hull_overlap(self, other_x, other_y, other_r=0.0):
        """v2.5.5 贴合车体碰撞检测：任意车身碰撞圆与目标圆重叠即视为碰撞"""
        try:
            for _cx, _cy, _cr in self._hull_circles():
                _d = math.hypot(other_x - _cx, other_y - _cy)
                if _d < _cr + other_r:
                    return True
            return False
        except Exception:
            return math.hypot(other_x - self.x, other_y - self.y) < self.collision_radius + other_r

    @property
    def alive(self):
        return not self.dead

    def take_damage(self, dmg, damage_type="melee"):
        """载具专属血条。武直无视近战；减伤装甲生效；不应用回血。
        返回本次实际扣除的耐久（车毁时按剩余血量封顶），供伤害数字/统计使用。"""
        if self.dead:
            return 0.0
        if self.immune_melee and damage_type in ("melee", "bite"):
            return 0.0
        dmg = max(0.0, dmg * (1.0 - self.armor_reduction))
        _before = float(self.hp)
        self.hp -= dmg
        self.shake_timer = 0.2
        if self.hp <= 0:
            self.hp = 0
            self.dead = True
        return max(0.0, _before - float(self.hp))

    def update(self, dt):
        if self.dead:
            return
        # v2.5.1 乘客位置跟随载具（射击/技能从载具位置发出，伤害判定在载具上）
        for _ps in list(getattr(self, 'passengers', []) or []):
            if getattr(_ps, 'alive', False):
                _ps.x = self.x
                _ps.y = self.y
        if self.reload_timer > 0:
            self.reload_timer = max(0.0, self.reload_timer - dt)
            if self.reload_timer <= 0 and self.mag_size > 0:
                self.mag_left = self.mag_size
        if self.fire_timer > 0:
            self.fire_timer = max(0.0, self.fire_timer - dt)
        if self.rocket_cd > 0:
            self.rocket_cd = max(0.0, self.rocket_cd - dt)
        if self.shake_timer > 0:
            self.shake_timer = max(0.0, self.shake_timer - dt)

    # ==================== v2.5.1 乘客 ====================
    def add_passenger(self, p):
        """同阵营玩家上车成为乘客：位置锁定到载具，受击转扣载具"""
        if p is None or getattr(p, 'riding_vehicle', None) is self:
            return False
        if p is self.owner or getattr(p, 'vehicle', None) is not None:
            return False  # 司机/已有载具者不能作为乘客
        self.passengers.append(p)
        p.riding_vehicle = self
        p.x = self.x
        p.y = self.y
        # 上车后清空位移输入痕迹
        try:
            p.vx = p.vy = 0.0
        except Exception:
            pass
        return True

    def remove_passenger(self, p):
        if p in self.passengers:
            self.passengers.remove(p)
        if getattr(p, 'riding_vehicle', None) is self:
            p.riding_vehicle = None
        return True

    def dismount_all(self):
        for _ps in list(self.passengers or []):
            self.remove_passenger(_ps)
        self.passengers = []

    # ==================== 移动 ====================
    def move(self, move_x, move_y, dt, clamp_func=None, world=None):
        """按输入方向移动载具（重卡/坦克/武直共用），返回实际位移后的坐标。

        v2.22.8：
        - 传入 world 时，用贴合车体的多圆碰撞箱做**分轴**墙体/障碍碰撞（贴墙滑动），
          不再只有玩家大小的单点判定；
        - 边界夹取使用车体外接半径 collision_radius（旧版用 self.size，车长明明更大）。
        """
        if self.dead:
            return self.x, self.y
        length = math.hypot(move_x, move_y)
        if length > 0:
            move_x /= length
            move_y /= length
            # 先更新朝向，让本帧碰撞箱与车头方向一致
            self.facing_angle = math.degrees(math.atan2(move_y, move_x))
        nx = self.x + move_x * self.speed * dt
        ny = self.y + move_y * self.speed * dt

        def _hull_blocked(cx, cy):
            try:
                _rot = math.radians(getattr(self, 'facing_angle', 0.0))
                _cos = math.cos(_rot)
                _sin = math.sin(_rot)
                for _dx, _r in self.collision_hull_rel:
                    _wx = cx + _dx * _cos
                    _wy = cy + _dx * _sin
                    _rr = max(4.0, float(_r))
                    _rect = pygame.Rect(int(_wx - _rr), int(_wy - _rr),
                                        int(_rr * 2), int(_rr * 2))
                    if world.check_collision(_rect):
                        return True
                return False
            except Exception:
                return False

        if world is not None:
            # 分轴：X 被挡则保留旧 x，再单独尝试 Y，实现贴墙滑动
            if not _hull_blocked(nx, self.y):
                self.x = nx
            if not _hull_blocked(self.x, ny):
                self.y = ny
        else:
            self.x, self.y = nx, ny

        if clamp_func is not None:
            try:
                _cr = float(self.collision_radius or self.size)
                self.x, self.y = clamp_func(self.x, self.y, _cr)
            except Exception:
                pass
        return self.x, self.y

    # ==================== 撞击 ====================
    def ram_targets(self, enemies, damage_numbers=None, particles=None,
                    players=None, owner_team=None):
        """v2.9.9：撞击**敌方玩家**

        此前 ram_enemies 只遍历 self.enemies（僵尸列表），PvP 下载具撞到
        敌人玩家完全不结算 —— 撞飞了但不掉血。
        """
        hit_list = []
        if self.dead or self.type_id == "heli":
            return hit_list
        facing = self.facing_angle
        for _pp in (players or []):
            try:
                if _pp is None or not getattr(_pp, "alive", True):
                    continue
                # 阵营过滤：同队不撞（合作模式安全）
                if owner_team is not None and \
                        getattr(_pp, "team_id", 0) == owner_team:
                    continue
                if not self.hull_overlap(_pp.x, _pp.y, getattr(_pp, "size", 20)):
                    continue
                _dist = math.hypot(_pp.x - self.x, _pp.y - self.y)
                if _dist > 1:
                    _a = math.degrees(math.atan2(_pp.y - self.y, _pp.x - self.x))
                    _df = abs((_a - facing + 180) % 360 - 180)
                    if _df > 80.0:
                        continue
                # v2.9.22：载具撞击敌方玩家走独立倍率（不混用通用 PvP 衰减）
                try:
                    from config import PVP_VEHICLE_MULT, SOURCE_RESIST_SCALE
                    _vmult = float(PVP_VEHICLE_MULT)
                    _vrs = float(SOURCE_RESIST_SCALE.get("vehicle", 0.20))
                except Exception:
                    _vmult = 1.15
                    _vrs = 0.20
                _act = self.ram_damage * self.damage_mult * _vmult
                # 关键：damage_type 用 melee、source 用 player，
                # 并保证 attack_x/attack_y 传入以便正确判定盾牌格挡方向
                try:
                    _pp.take_damage(_act, damage_type="melee",
                                    attack_x=self.x, attack_y=self.y,
                                    source="player", attacker=getattr(self, "owner", None),
                                    resist_scale=_vrs)
                except Exception:
                    pass
                _kb = 160
                _pa = math.radians(facing)
                _pp.x += math.cos(_pa) * _kb
                _pp.y += math.sin(_pa) * _kb
                if damage_numbers is not None:
                    try:
                        damage_numbers.append(
                            __import__("ui", fromlist=["DamageNumber"]).DamageNumber(
                                _pp.x, _pp.y, int(_act), is_crit=False,
                                damage_type="melee"))
                    except Exception:
                        pass
                hit_list.append(_pp)
            except Exception:
                continue
        return hit_list

    def ram_enemies(self, enemies, damage_numbers=None, particles=None):
        """载具撞击伤害（v2.2.3）：仅车头前方 ±80° 扇形内的敌人受伤；
        武装直升机不参与撞击（低空飞行，不碾压地面单位）"""
        if self.dead or self.type_id == "heli":
            return []
        hit_list = []
        facing = self.facing_angle
        for enemy in enemies:
            if not getattr(enemy, "alive", False):
                continue
            if not self.hull_overlap(enemy.x, enemy.y, getattr(enemy, "size", 20)):
                continue
            dist = math.hypot(enemy.x - self.x, enemy.y - self.y)
            # 方向性：只撞车头前方（侧面/后方擦过不造成撞击伤害）
            if dist > 1:
                ang_to = math.degrees(math.atan2(enemy.y - self.y, enemy.x - self.x))
                diff = abs((ang_to - facing + 180) % 360 - 180)
                if diff > 80.0:
                    continue
            actual = self.ram_damage * self.damage_mult
            enemy.take_damage(actual)
            # 击退（沿车头方向推出）
            kb = 140
            push_ang = math.radians(facing)
            enemy.x += math.cos(push_ang) * kb
            enemy.y += math.sin(push_ang) * kb
            if damage_numbers is not None:
                damage_numbers.append(
                    __import__("ui", fromlist=["DamageNumber"]).DamageNumber(
                        enemy.x, enemy.y, int(actual), is_crit=False, damage_type="melee"))
            hit_list.append(enemy)
            if not getattr(enemy, "alive", False):
                on_death = getattr(self, "on_enemy_death_cb", None)
                if on_death is not None:
                    try:
                        on_death(enemy)
                    except Exception:
                        pass
        return hit_list

    # ==================== 射击 ====================
    def fire(self, x, y, angle_deg, damage_mult=1.0):
        """载具开火：
        - 坦克：主炮 4 发弹夹（3 高爆 + 1 穿甲），换弹间隔长
        - 武直：机炮连射 + 火箭弹（CD 到自动补一发）
        返回 Projectile 列表（无弹药/冷却中返回空）
        """
        if self.dead or not self.can_shoot:
            return []
        projs = []
        ang = math.radians(angle_deg)
        if self.type_id == "tank":
            if self.mag_left <= 0:
                return []
            if self.fire_timer > 0:
                return []
            self.mag_left -= 1
            is_ap = (self.mag_left == 0)  # 最后一发为穿甲弹
            self.fire_timer = 0.5 if not is_ap else 0.5
            if not is_ap:
                # 高爆弹：≈1级手雷，命中/到点爆炸
                projs.append(Projectile(
                    x, y,
                    math.cos(ang) * 420, math.sin(ang) * 420,
                    int(60 * damage_mult), 520, (255, 165, 30), 9,
                    explosive=True, explosion_radius=70,
                ))
            else:
                # 尾翼稳定穿甲弹：穿透尸群（pierce 高、速度快、伤害高）
                projs.append(Projectile(
                    x, y,
                    math.cos(ang) * 900, math.sin(ang) * 900,
                    int(180 * damage_mult), 900, (255, 80, 80), 6,
                    pierce=12,
                ))
            if self.mag_left <= 0:
                self.reload_timer = self.reload_time
        elif self.type_id == "heli":
            if self.fire_timer > 0:
                # 机炮冷却中仍可打火箭
                if self.rocket_cd <= 0 and self.mag_left < 99:
                    pass
            else:
                self.fire_timer = self.fire_rate
                projs.append(Projectile(
                    x, y,
                    math.cos(ang) * 780, math.sin(ang) * 780,
                    int(18 * damage_mult), 700, (255, 220, 120), 4,
                    pierce=2,
                ))
            # 火箭弹（CD 2s）
            if self.rocket_cd <= 0:
                self.rocket_cd = 2.2
                projs.append(Projectile(
                    x, y,
                    math.cos(ang) * 480, math.sin(ang) * 480,
                    int(110 * damage_mult), 600, (255, 120, 0), 12,
                    explosive=True, explosion_radius=90,
                ))
        return projs

    # ==================== 绘制 ====================
    def get_image(self):
        return self.image

    def draw(self, screen, cam_x=0.0, cam_y=0.0, scale=1.0, debug=False):
        """绘制载具（图片或回退图形）。cam_x/cam_y 为相机世界坐标，scale 为缩放
        v2.6.3：新增 debug 参数，开启时绘制碰撞箱可视化"""
        if self.dead:
            return
        sx = (self.x - cam_x) * scale
        sy = (self.y - cam_y) * scale
        # 震动偏移
        ox = oy = 0.0
        if self.shake_timer > 0:
            ox = (self.shake_timer * 30.0) * math.sin(self.shake_timer * 90)
            oy = (self.shake_timer * 30.0) * math.cos(self.shake_timer * 70)
        img = self.image
        if img is not None:
            if self.tint is not None:
                img = _tint_vehicle_image(img, self.tint, self.type_id)
            # v2.22.4：贴图按**世界尺寸**缩放，不再按像素原样铺（原来 300px 的车
            # 和 16px 的玩家同屏，碰撞箱怎么调都对不上图）。
            _vl, _vw = self.visual_dims()
            _isc = scale * (_vl / max(1.0, float(img.get_width())))
            rot = pygame.transform.rotozoom(img, -self.facing_angle, _isc)
            rect = rot.get_rect(center=(int(sx + ox), int(sy + oy)))
            screen.blit(rot, rect)
        else:
            # v2.22.4：回退图形与 visual_dims 同尺寸（贴图缺失时也不会跟碰撞箱错位）
            color = {"truck": (200, 120, 40), "tank": (60, 110, 60), "heli": (90, 150, 190)}.get(self.type_id, (150, 150, 150))
            _vl, _vw = self.visual_dims()
            _w = max(6, int(_vl * scale))
            _h = max(4, int(_vw * scale))
            rect = pygame.Rect(0, 0, _w, _h)
            # 旋转矩形
            rot_surf = pygame.Surface((_w, _h), pygame.SRCALPHA)
            pygame.draw.rect(rot_surf, color, (0, 0, _w, _h), border_radius=6)
            pygame.draw.rect(rot_surf, (255, 255, 255), (0, 0, _w, _h), 2, border_radius=6)
            rot_surf = pygame.transform.rotate(rot_surf, -self.facing_angle)
            rot_rect = rot_surf.get_rect(center=(int(sx + ox), int(sy + oy)))
            screen.blit(rot_surf, rot_rect)
        
        # v2.6.3：调试模式下绘制碰撞箱可视化
        if debug:
            try:
                for _cx, _cy, _cr in self._hull_circles():
                    _sx = int((_cx - cam_x) * scale)
                    _sy = int((_cy - cam_y) * scale)
                    _sr = int(_cr * scale)
                    pygame.draw.circle(screen, (255, 0, 0, 100), (_sx, _sy), _sr, 2)
            except Exception:
                pass
        
        # 专属血条（载具上方）
        bar_w = int(90 * scale)
        bar_h = int(8 * scale)
        bx = int(sx - bar_w // 2)
        by = int(sy - self.size * scale - 16)
        ratio = max(0.0, self.hp / max(1, self.max_hp))
        pygame.draw.rect(screen, (40, 40, 40), (bx, by, bar_w, bar_h))
        bar_color = (80, 220, 90) if ratio > 0.5 else ((240, 200, 40) if ratio > 0.25 else (240, 60, 50))
        pygame.draw.rect(screen, bar_color, (bx, by, int(bar_w * ratio), bar_h))

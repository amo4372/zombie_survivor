#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""游戏世界和波次管理模块 - 尸潮系统 + 特殊道具"""

import pygame
import random
import math
from config import *

class SpecialItem:
    """特殊道具 - 随机刷新在地图上"""
    def __init__(self, x, y, item_type):
        self.x = x
        self.y = y
        self.item_type = item_type
        self.size = 12
        self.alive = True
        self.lifetime = 45.0
        self.pulse_timer = 0
        self.magnetized = False

        self.colors = {
            ItemType.VACCINE: (GREEN, CYAN),
            ItemType.HEALTH_PACK: (RED, WHITE),
            ItemType.AMMO_BOX: (YELLOW, ORANGE),
            ItemType.SPEED_BOOST: (BLUE, CYAN),
            ItemType.DAMAGE_BOOST: (ORANGE, RED),
            ItemType.SHIELD_REPAIR: (BLUE, WHITE),
            ItemType.WEAPON_BOX: ((139, 90, 43), (200, 160, 80)),
            ItemType.TREASURE_CHEST: ((218, 165, 32), (255, 215, 0)),
            ItemType.SKILL_SLOT: ((255, 215, 0), (255, 255, 200)),
            ItemType.BUFF_CHARM: ((0, 200, 200), (150, 255, 255)),
            ItemType.INCENDIARY: ((220, 80, 20), (255, 160, 40)),
            ItemType.SMOKE_GRENADE: ((120, 120, 120), (180, 180, 180)),
            ItemType.CLUSTER_BOMB: ((180, 100, 30), (240, 180, 60)),
            ItemType.EMP_GRENADE: ((0, 180, 220), (100, 240, 255)),
            ItemType.MINE: ((96, 104, 96), (255, 170, 80)),
            ItemType.RUNE: ((120, 60, 200), (180, 120, 255)),
            ItemType.MYSTERY_BOX: ((90, 90, 140), (160, 160, 220)),
            ItemType.GOLDEN_CHEST: ((218, 165, 32), (255, 230, 120)),
            ItemType.RACE_TIME: ((255, 215, 60), (255, 240, 160)),  # 加时道具：金色沙漏
            ItemType.ARMOR_1: ((140, 150, 165), (200, 210, 225)),
            ItemType.ARMOR_2: ((110, 150, 120), (170, 225, 185)),
            ItemType.ARMOR_3: ((90, 130, 200), (150, 195, 255)),
            ItemType.ARMOR_4: ((160, 110, 210), (215, 170, 255)),
            ItemType.ARMOR_5: ((235, 180, 60), (255, 225, 130)),
            ItemType.ARMOR_REPAIR: ((90, 200, 140), (170, 255, 205)),
            ItemType.ARMOR_UPGRADE: ((255, 90, 60), (255, 190, 120)),
        }
        # 武器箱和宝箱更大、存在更久
        if item_type in (ItemType.WEAPON_BOX, ItemType.TREASURE_CHEST, ItemType.GOLDEN_CHEST,
                         ItemType.RUNE, ItemType.MYSTERY_BOX):
            self.size = 18
            self.lifetime = 120.0
        if item_type in (ItemType.TREASURE_CHEST, ItemType.GOLDEN_CHEST):
            self.size = 22
        self.color = self.colors.get(item_type, (WHITE, GRAY))[0]
        self.glow_color = self.colors.get(item_type, (WHITE, GRAY))[1]

    def update(self, dt, player_x=None, player_y=None):
        self.lifetime -= dt
        self.pulse_timer += dt
        if self.lifetime <= 0:
            self.alive = False
        if self.magnetized and player_x is not None and player_y is not None:
            dx = player_x - self.x
            dy = player_y - self.y
            dist = math.hypot(dx, dy)
            if dist > 5:
                speed = 6
                self.x += (dx / dist) * speed * dt * 60
                self.y += (dy / dist) * speed * dt * 60

    def get_rect(self):
        return pygame.Rect(self.x - self.size, self.y - self.size, self.size * 2, self.size * 2)

    def draw(self, screen, camera_x, camera_y, scale=1.0, assets=None):
        px = int((self.x - camera_x) * scale)
        py = int((self.y - camera_y) * scale)
        s = max(2, int(self.size * scale))

        pulse = abs(math.sin(self.pulse_timer * 3)) * 0.5 + 0.5

        # === 优先使用assets图片绘制 ===
        img_key = None
        item_img_map = {
            ItemType.VACCINE: "item_vaccine",
            ItemType.HEALTH_PACK: "item_health",
            ItemType.AMMO_BOX: "item_ammo",
            ItemType.SPEED_BOOST: "item_speed",
            ItemType.DAMAGE_BOOST: "item_damage",
            ItemType.SHIELD_REPAIR: "item_shield",
            ItemType.WEAPON_BOX: "item_weapon_box",
            ItemType.TREASURE_CHEST: "item_treasure",
            ItemType.SKILL_SLOT: "item_skill_slot",
            ItemType.BUFF_CHARM: "item_buff_charm",
            ItemType.INCENDIARY: "item_incendiary",
            ItemType.SMOKE_GRENADE: "item_smoke",
            ItemType.CLUSTER_BOMB: "item_cluster",
            ItemType.EMP_GRENADE: "item_emp",
            ItemType.MINE: "item_mine",
            ItemType.RUNE: "item_rune",
            ItemType.MYSTERY_BOX: "item_mystery",
            ItemType.GOLDEN_CHEST: "item_golden",
        }
        img_key = item_img_map.get(self.item_type)
        if assets is not None and img_key is not None and assets.has_image(img_key):
            # 发光效果
            glow_s = int(s * (1 + pulse * 0.5))
            glow = pygame.Surface((glow_s * 2, glow_s * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (*self.glow_color[:3], int(80 * pulse)), (glow_s, glow_s), glow_s)
            screen.blit(glow, (px - glow_s, py - glow_s))
            # 图片
            img = assets.get_image(img_key, s * 2, s * 2)
            screen.blit(img, (px - s, py - s))
            return

        if self.item_type == ItemType.WEAPON_BOX:
            # 武器箱：木质军箱外观
            glow_s = int(s * (1 + pulse * 0.3))
            glow = pygame.Surface((glow_s * 2, glow_s * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (*self.glow_color[:3], int(60 * pulse)), (glow_s, glow_s), glow_s)
            screen.blit(glow, (px - glow_s, py - glow_s))
            # 箱体
            box_rect = pygame.Rect(px - s, py - s, s * 2, s * 2)
            pygame.draw.rect(screen, self.color, box_rect, border_radius=3)
            pygame.draw.rect(screen, (80, 50, 20), box_rect, max(1, int(2 * scale)), border_radius=3)
            # 金属条
            pygame.draw.rect(screen, (100, 100, 110), (px - s, py - int(s * 0.3), s * 2, max(2, int(4 * scale))))
            pygame.draw.rect(screen, (100, 100, 110), (px - int(s * 0.3), py - s, max(2, int(4 * scale)), s * 2))
            # 锁
            pygame.draw.rect(screen, (180, 180, 190), (px - int(s * 0.2), py - int(s * 0.1), int(s * 0.4), int(s * 0.3)), border_radius=2)
        elif self.item_type == ItemType.TREASURE_CHEST:
            # 宝箱：金色发光宝箱
            glow_s = int(s * (1 + pulse * 0.6))
            glow = pygame.Surface((glow_s * 2, glow_s * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (*self.glow_color[:3], int(100 * pulse)), (glow_s, glow_s), glow_s)
            screen.blit(glow, (px - glow_s, py - glow_s))
            # 箱体
            box_rect = pygame.Rect(px - s, py - int(s * 0.7), s * 2, int(s * 1.4))
            pygame.draw.rect(screen, (139, 90, 43), box_rect, border_radius=4)
            # 金色边框
            pygame.draw.rect(screen, self.color, box_rect, max(2, int(3 * scale)), border_radius=4)
            # 箱盖
            lid_rect = pygame.Rect(px - s, py - int(s * 0.9), s * 2, int(s * 0.5))
            pygame.draw.rect(screen, (160, 100, 50), lid_rect, border_radius=4)
            pygame.draw.rect(screen, self.glow_color, lid_rect, max(1, int(2 * scale)), border_radius=4)
            # 锁
            pygame.draw.rect(screen, self.glow_color, (px - int(s * 0.2), py - int(s * 0.2), int(s * 0.4), int(s * 0.35)), border_radius=2)
            # 闪光粒子
            for i in range(3):
                angle = self.pulse_timer * 2 + i * 2.1
                spark_x = px + int(math.cos(angle) * s * 1.2)
                spark_y = py + int(math.sin(angle) * s * 1.2)
                pygame.draw.circle(screen, (255, 255, 200, int(150 * pulse)), (spark_x, spark_y), max(1, int(2 * scale)))
        else:
            glow_s = int(s * (1 + pulse * 0.5))
            pygame.draw.circle(screen, (*self.glow_color[:3], int(100 * pulse)), (px, py), glow_s)
            pygame.draw.circle(screen, self.color, (px, py), s)
            pygame.draw.circle(screen, WHITE, (px, py), s, max(1, int(scale)))




class TextItem:
    """可拾取的文本资料道具"""
    def __init__(self, x, y, text_id):
        self.x = x
        self.y = y
        self.text_id = text_id
        self.size = 10
        self.alive = True
        self.lifetime = 180.0  # 文本道具存在更久
        self.pulse_timer = 0
        self.magnetized = False
        self.color = (200, 180, 100)  # 羊皮纸色
        self.glow_color = (255, 230, 150)

    def update(self, dt, player_x=None, player_y=None):
        self.lifetime -= dt
        self.pulse_timer += dt
        if self.lifetime <= 0:
            self.alive = False
        if self.magnetized and player_x is not None and player_y is not None:
            dx = player_x - self.x
            dy = player_y - self.y
            dist = math.hypot(dx, dy)
            if dist > 5:
                speed = 6
                self.x += (dx / dist) * speed * dt * 60
                self.y += (dy / dist) * speed * dt * 60

    def get_rect(self):
        return pygame.Rect(self.x - self.size, self.y - self.size, self.size * 2, self.size * 2)

    def draw(self, screen, camera_x, camera_y, scale=1.0, assets=None):
        px = int((self.x - camera_x) * scale)
        py = int((self.y - camera_y) * scale)
        s = max(2, int(self.size * scale))
        pulse = abs(math.sin(self.pulse_timer * 2)) * 0.5 + 0.5

        # 发光效果
        glow_s = int(s * (1 + pulse * 0.6))
        glow = pygame.Surface((glow_s * 2, glow_s * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*self.glow_color[:3], int(80 * pulse)), (glow_s, glow_s), glow_s)
        screen.blit(glow, (px - glow_s, py - glow_s))

        # 纸张外观（折叠的纸条）
        paper_rect = pygame.Rect(px - s, py - int(s * 0.8), s * 2, int(s * 1.6))
        pygame.draw.rect(screen, self.color, paper_rect, border_radius=2)
        pygame.draw.rect(screen, (150, 130, 70), paper_rect, max(1, int(scale)), border_radius=2)
        # 纸张折痕
        pygame.draw.line(screen, (170, 150, 90), (px - s + 2, py), (px + s - 2, py), max(1, int(scale)))
        # 文字线条（模拟文字）
        for i in range(3):
            line_y = py - int(s * 0.5) + i * int(s * 0.4)
            line_w = int(s * 1.2) if i != 2 else int(s * 0.8)
            pygame.draw.line(screen, (120, 100, 50), (px - int(s * 0.6), line_y), (px - int(s * 0.6) + line_w, line_y), max(1, int(scale * 0.8)))

class GameWorld:
    # v2.4.0 有限大地图边界（12000² 正方形，四周厚墙；全模式不再使用无限地图）
    LIMITED_SIZE = 14000   # v2.9.31 进一步扩大地图（原 12000），配合小地图与毒圈
    LIMITED_WALL = 240

    def __init__(self, chunk_size=2000, map_type=MapType.SCHOOL, limited=False, map_size=LIMITED_SIZE,
                 seed=None):
        self.chunk_size = chunk_size
        self.map_type = map_type
        # v2.22.0 地图种子：地形生成一律走 self.rng，读档时注入同一个 seed
        # 就能得到一模一样的障碍物/草丛布局（旧版全用模块级 random → 读档后地图全变）。
        try:
            self.seed = int(seed) if seed is not None else None
        except Exception:
            self.seed = None
        self.rng = random.Random(self.seed if self.seed is not None else None)
        # v2.4.0 有限地图：limited=True 时一次性生成整张正方形大地图 + 边界墙
        self.limited = bool(limited)
        self.map_size = int(map_size or self.LIMITED_SIZE)
        self._n_chunks = max(1, self.map_size // self.chunk_size)
        self.bounds = (self.LIMITED_WALL + 40,
                       self.map_size - self.LIMITED_WALL - 40) if self.limited else None
        # 惰性空间网格（障碍只增不删，构建一次即可；有限大地图碰撞 O(1) 附近格）
        self._grid = {}
        self._grid_cell = 220
        self._grid_built = False
        self.map_config = MAP_CONFIGS.get(map_type, MAP_CONFIGS[MapType.SCHOOL])
        # 地图专属地面瓷砖颜色
        self.ground_colors = {
            MapType.SCHOOL: ((55, 52, 48), (62, 58, 53)),       # 校园 - 灰黄地砖
            MapType.STREET: ((48, 50, 55), (55, 57, 62)),         # 街区 - 灰沥青
            MapType.DOWNTOWN: ((60, 35, 25), (70, 42, 30)),       # 市中心 - 火光橙红
            MapType.SUBURB: ((40, 55, 38), (48, 62, 45)),         # 郊区 - 墨绿草地
            MapType.NUCLEAR_PLANT: ((35, 35, 60), (42, 42, 70)),  # 核电站 - 深紫辐射
        }
        self.tile_color_a, self.tile_color_b = self.ground_colors.get(map_type, ((50, 48, 45), (58, 55, 50)))
        self.obstacles = []
        # v2.0.13：.zmap 效果区（水坑/尖刺）与出生点
        self.zones = []
        self.spawn_points = {"player": [], "zombie": [], "patrol": [],
                             "exit": [], "supply": []}
        self.generated_chunks = set()
        # v2.17.0：草丛——不挡路、不挡弹的植被，站进去对僵尸隐身（潜行用）
        self.bushes = []
        self._bush_grid = {}
        self._bush_cell = 256
        self._bush_cache = {}
        self.items = []
        self.item_spawn_timer = 0
        self.item_spawn_interval = 15.0
        self._generate_initial_area()

    def _generate_initial_area(self):
        if self.limited:
            # v2.4.0 一次性生成全部 chunk（6×6 @12000），四边加厚墙
            for _cx in range(self._n_chunks):
                for _cy in range(self._n_chunks):
                    self._generate_chunk(_cx, _cy)
            _w = self.LIMITED_WALL
            _sz = self.map_size
            # 四周边界墙（世界之外不可通行）
            self._add_obs('wall', 0, 0, _w, _sz, color=(70, 66, 60))
            self._add_obs('wall', _sz - _w, 0, _w, _sz, color=(70, 66, 60))
            self._add_obs('wall', 0, 0, _sz, _w, color=(70, 66, 60))
            self._add_obs('wall', 0, _sz - _w, _sz, _w, color=(70, 66, 60))
            return
        self._generate_chunk(0, 0)

    def _get_chunk_key(self, x, y):
        cx = math.floor(x / self.chunk_size)
        cy = math.floor(y / self.chunk_size)
        return (cx, cy)

    def _generate_chunk(self, cx, cy):
        if (cx, cy) in self.generated_chunks:
            return
        if self.limited and (cx < 0 or cy < 0 or cx >= self._n_chunks or cy >= self._n_chunks):
            return
        self.generated_chunks.add((cx, cy))
        self._cx, self._cy = cx, cy
        wx_start = cx * self.chunk_size
        wy_start = cy * self.chunk_size
        margin = 240
        bx0, by0 = wx_start + margin, wy_start + margin
        bx1, by1 = wx_start + self.chunk_size - margin, wy_start + self.chunk_size - margin
        gen = {
            MapType.SCHOOL: self._gen_school,
            MapType.STREET: self._gen_street,
            MapType.DOWNTOWN: self._gen_downtown,
            MapType.SUBURB: self._gen_suburb,
            MapType.NUCLEAR_PLANT: self._gen_nuclear,
        }.get(self.map_type, self._gen_school)
        # 删除情景化大地图：改为普通零散障碍物
        self._gen_scattered(bx0, by0, bx1, by1)
        # v2.17.0：草丛林地（覆盖在障碍物生成之后，避开实心掩体）
        self._gen_bushes(bx0, by0, bx1, by1)

    # ================= 情景化生成辅助 =================
    def _gen_scattered(self, x0, y0, x1, y1):
        """普通零散障碍物：随机散落的基础障碍物（墙壁段/路障/木箱/碎石堆/垃圾桶/树），无情景化布局"""
        W, H = x1 - x0, y1 - y0
        # v2.9.31：中等数量掩体——增加沙袋/栅栏等可依托的实掩体，密度适中不挡路
        types = ['wall', 'barricade', 'crate', 'debris_pile', 'trash_bin', 'tree',
                 'sandbag', 'fence', 'sandbag', 'barricade']
        # v2.9.32：掩体刷新量再上调（用户明确要求更多掩体）
        count = self.rng.randint(30, 42)
        attempts = 0
        placed = 0
        while placed < count and attempts < 60:
            attempts += 1
            t = self.rng.choice(types)
            if t == 'wall':
                w = self.rng.randint(30, 80); h = self.rng.randint(12, 18)
            elif t == 'tree':
                w = self.rng.randint(22, 34); h = self.rng.randint(22, 34)
            else:
                w = self.rng.randint(16, 34); h = self.rng.randint(16, 34)
            if W - w - 20 <= 0 or H - h - 20 <= 0:
                continue
            cx = x0 + self.rng.randint(10, int(W) - w - 10)
            cy = y0 + self.rng.randint(10, int(H) - h - 10)
            rot = self.rng.choice([0, 90]) if t == 'wall' else 0
            self._add_obs(t, cx, cy, w, h, rot=rot)
            placed += 1

        # v2.9.32：特殊建筑刷新——每个区块有概率出现一座"地标级"实掩体
        # （大型、solid、挡弹挡视线；爆炸可清除，核弹可铲平）
        try:
            if self.rng.random() < 0.45:
                _specials = {
                    'reactor': ((120, 160), (100, 140)),
                    'cooling_tower': ((90, 130), (110, 150)),
                    'water_tower': ((70, 100), (90, 120)),
                    'checkpoint': ((140, 190), (50, 70)),
                    'generator': ((70, 95), (60, 85)),
                    'shed': ((100, 140), (80, 110)),
                }
                _st = self.rng.choice(list(_specials.keys()))
                _swr, _shr = _specials[_st]
                _sw = self.rng.randint(*_swr)
                _sh = self.rng.randint(*_shr)
                if W - _sw - 40 > 0 and H - _sh - 40 > 0:
                    _sx = x0 + self.rng.randint(20, int(W) - _sw - 20)
                    _sy = y0 + self.rng.randint(20, int(H) - _sh - 20)
                    self._add_obs(_st, _sx, _sy, _sw, _sh)
        except Exception:
            pass

    # ==================== v2.17.0 草丛 ====================
    def _gen_bushes(self, x0, y0, x1, y1):
        """成片长出草丛：不参与碰撞，纯粹是「可以躲进去的植被」。"""
        W, H = x1 - x0, y1 - y0
        if W < 200 or H < 200:
            return
        count = self.rng.randint(9, 15)
        for _ in range(count):
            r = self.rng.randint(58, 100)
            if W - r * 2 - 30 <= 0 or H - r * 2 - 30 <= 0:
                continue
            cx = x0 + self.rng.randint(r + 10, int(W) - r - 10)
            cy = y0 + self.rng.randint(r + 10, int(H) - r - 10)
            # 出生点留一块干净视野，别让玩家一睁眼就蹲在草里
            if getattr(self, '_cx', None) == 0 and getattr(self, '_cy', None) == 0:
                if pygame.Rect(int(cx - r), int(cy - r), r * 2, r * 2).colliderect(
                        pygame.Rect(0, 0, 520, 520)):
                    continue
            # 与实心掩体重叠太多就换地方（草里塞了堵墙就没法蹲）
            _box = pygame.Rect(int(cx - r), int(cy - r), r * 2, r * 2)
            _clash = False
            for o in self.obstacles[-40:]:
                if o.get('dead'):
                    continue
                if o['rect'].colliderect(_box):
                    _clash = True
                    break
            if _clash and self.rng.random() < 0.75:
                continue
            self._add_bush(cx, cy, r)

    def _add_bush(self, cx, cy, r, seed=None):
        # v2.20.0：seed 可由主机下发 —— 联机房客必须长出和主机**一模一样**的草
        bush = {"x": float(cx), "y": float(cy), "r": float(r),
                "seed": float(seed) if seed is not None else self.rng.random() * 6.28}
        self.bushes.append(bush)
        _cs = self._bush_cell
        for gx in range(int((cx - r) // _cs), int((cx + r) // _cs) + 1):
            for gy in range(int((cy - r) // _cs), int((cy + r) // _cs) + 1):
                self._bush_grid.setdefault((gx, gy), []).append(bush)

    def bush_at(self, x, y, pad=0.0):
        """点是否落在某片草丛里（pad 可放大判定）"""
        if not self.bushes:
            return None
        _cs = self._bush_cell
        _cell = self._bush_grid.get((int(x // _cs), int(y // _cs)))
        if not _cell:
            return None
        for b in _cell:
            _r = b["r"] + pad
            if (x - b["x"]) ** 2 + (y - b["y"]) ** 2 <= _r * _r:
                return b
        return None

    def _bush_surface(self, r):
        """草丛底图：按半径档位缓存，避免每帧重新画（手机端性能）"""
        _key = int(r // 8) * 8
        _surf = self._bush_cache.get(_key)
        if _surf is not None:
            return _surf
        _d = _key * 2
        _surf = pygame.Surface((_d, _d), pygame.SRCALPHA)
        # v2.22.8 修复：self.rng 是种子化的 random.Random 实例（v2.22.0 地图种子
        # 改造后），实例没有 .Random 构造器，旧写法每次画草都抛 AttributeError，
        # 又被 draw_bushes 调用处的 except:pass 吞掉，导致整片草丛不渲染。
        # 这里用模块级 random.Random 按半径档位独立取种：既修复崩溃，又不会在
        # 渲染时消耗地图生成用的 self.rng（保证同种子地形/草丛布局确定）。
        _rng = random.Random(_key * 7919)
        # 底层：深绿冠幅
        for _i in range(7):
            _ox = int(_d / 2 + _rng.uniform(-_key * 0.42, _key * 0.42))
            _oy = int(_d / 2 + _rng.uniform(-_key * 0.38, _key * 0.30))
            _rr = int(_key * _rng.uniform(0.38, 0.58))
            pygame.draw.circle(_surf, (32, 62, 38, 210), (_ox, _oy), _rr)
        # 中层：亮一档的叶簇
        for _i in range(9):
            _ox = int(_d / 2 + _rng.uniform(-_key * 0.40, _key * 0.40))
            _oy = int(_d / 2 + _rng.uniform(-_key * 0.34, _key * 0.26))
            _rr = int(_key * _rng.uniform(0.22, 0.36))
            pygame.draw.circle(_surf, (46, 88, 50, 200), (_ox, _oy), _rr)
        # 顶层：高光叶片
        for _i in range(10):
            _ox = int(_d / 2 + _rng.uniform(-_key * 0.36, _key * 0.36))
            _oy = int(_d / 2 + _rng.uniform(-_key * 0.30, _key * 0.20))
            _rr = max(2, int(_key * _rng.uniform(0.07, 0.14)))
            pygame.draw.circle(_surf, (74, 122, 66, 185), (_ox, _oy), _rr)
        self._bush_cache[_key] = _surf
        return _surf

    def draw_bushes(self, screen, camera_x, camera_y, scale=1.0):
        """草丛画在实体**之上**：站在草里的人和僵尸会被叶簇遮住。"""
        if not self.bushes:
            return
        _sw, _sh = screen.get_width(), screen.get_height()
        for b in self.bushes:
            _r = b["r"]
            _sx = int((b["x"] - camera_x) * scale)
            _sy = int((b["y"] - camera_y) * scale)
            _pr = int(_r * scale)
            if _sx + _pr < -8 or _sy + _pr < -8 or _sx - _pr > _sw + 8 or _sy - _pr > _sh + 8:
                continue
            _base = self._bush_surface(_r)
            _size = max(8, int(_base.get_width() * scale))
            try:
                _img = pygame.transform.scale(_base, (_size, _size))
            except Exception:
                continue
            screen.blit(_img, (_sx - _size // 2, _sy - _size // 2))

    def _add_obs(self, otype, x, y, w, h, color=None, rot=0):
        """添加一个障碍物(带碰撞), 与已有障碍物重叠则跳过"""
        r = pygame.Rect(int(x), int(y), int(w), int(h))
        if r.width < 4 or r.height < 4:
            return
        # 出生 chunk (0,0) 的玩家出生区保留空地(玩家出生在左上角 0,0)
        if getattr(self, '_cx', None) == 0 and getattr(self, '_cy', None) == 0:
            if r.colliderect(pygame.Rect(0, 0, 460, 460)):
                return
        for o in self.obstacles:
            if o['rect'].colliderect(r):
                return
        if color is None:
            color = self._obs_color(otype)
        _sp = otype in ('reactor', 'cooling_tower', 'water_tower', 'checkpoint',
                        'generator', 'shed', 'building', 'house')
        self.obstacles.append({'rect': r, 'type': otype, 'color': color,
                               'rotation': rot, 'special': _sp})

    # ==================== v2.9.21 障碍物材质 / 弹道 / 视线 ====================
    # 六类材质，与 _obs_color 的 otype 一一对应：
    #   solid    实体墙/建筑：挡所有实物弹，只有高穿透/激光能过
    #   vehicle  车辆：挡所有弹，爆炸弹可炸穿
    #   thin     薄掩体（栅栏/沙袋/路障）：挡普通弹，高伤/爆炸打穿
    #   glass    易碎（终端/饮水机/黑板/油桶）：低速普通弹被挡，高速/高伤/爆炸打碎
    #   hollow   中空（管道/垃圾堆/板条箱）：挡普通弹，高穿透弹穿过
    #   foliage  植被（树/灌木/花坛/草垛）：**不挡子弹，但挡视线**
    OBSTACLE_MATERIAL = {}
    for _t in ('wall', 'building', 'house', 'pillar', 'locker', 'bookshelf',
               'reactor', 'container', 'cooling_tower', 'shed', 'water_tower',
               'checkpoint', 'desk', 'podium', 'server_rack', 'generator',
               'pingpong_table', 'dumpster', 'streetlight', 'basketball_hoop'):
        OBSTACLE_MATERIAL[_t] = 'solid'
    for _t in ('car', 'bus', 'truck', 'school_bus', 'burning_car',
               'wrecked_tank', 'tractor', 'vending_machine'):
        OBSTACLE_MATERIAL[_t] = 'vehicle'
    for _t in ('fence', 'barricade', 'sandbag', 'radiation_barrier',
               'billboard', 'bench', 'mailbox', 'bus_stop', 'fire_hydrant',
               'shopping_cart', 'barrel'):
        OBSTACLE_MATERIAL[_t] = 'thin'
    for _t in ('water_dispenser', 'terminal', 'control_panel', 'blackboard',
               'trash_bin', 'well', 'crate'):
        OBSTACLE_MATERIAL[_t] = 'glass'
    for _t in ('pipe', 'debris_pile', 'chair'):
        OBSTACLE_MATERIAL[_t] = 'hollow'
    for _t in ('tree', 'bush', 'flower_bed', 'haystack'):
        OBSTACLE_MATERIAL[_t] = 'foliage'

    @staticmethod
    def material_of(obs):
        _t = (obs or {}).get('type', '')
        _m = GameWorld.OBSTACLE_MATERIAL.get(_t)
        if _m:
            return _m
        # 地图编辑器可直接把材质名当类型用，也允许外部数据表写材质
        if _t in ('solid', 'vehicle', 'thin', 'glass', 'hollow', 'foliage'):
            return _t
        return 'solid'

    @staticmethod
    def blocks_sight(obs):
        """视线遮挡：植被、实体、车辆挡视线；玻璃/薄板/中空可看穿。"""
        return GameWorld.material_of(obs) in ('solid', 'vehicle', 'foliage')

    @staticmethod
    def bullet_vs_obstacle(obs, proj):
        """返回 'pass'（穿过）/ 'block'（弹丸消失）/ 'break'（打碎障碍仍消失）。

        不同武器 / 弹种对同一障碍物结果不同，是本轮「不同障碍物抵挡不同子弹」的核心。
        """
        import math as _m
        _mat = GameWorld.material_of(obs)
        _laser = bool(getattr(proj, 'is_laser', False))
        _rail = bool(getattr(proj, 'is_rail', False))
        _plasma = bool(getattr(proj, 'is_plasma', False))
        _chain = bool(getattr(proj, 'is_chain', False))
        _dmg = float(getattr(proj, 'damage', 0) or 0)
        _spd = _m.hypot(float(getattr(proj, 'vx', 0) or 0),
                        float(getattr(proj, 'vy', 0) or 0))
        _pierce = int(getattr(proj, 'pierce', 1) or 1)
        _boom = bool(getattr(proj, 'explosive', False))
        if _mat == 'foliage':
            return 'pass'
        if _mat == 'glass':
            if _boom or _dmg >= 60 or _spd >= 16 or _pierce >= 3:
                return 'break'
            return 'block'
        if _mat == 'thin':
            if _boom or _dmg >= 80 or _rail or _pierce >= 5:
                return 'break'
            return 'block'
        if _mat == 'hollow':
            if _laser or _rail or _plasma or _pierce >= 3:
                return 'pass'
            return 'block'
        if _mat == 'vehicle':
            if _boom:
                return 'break'
            return 'block'
        # solid
        if _laser or _rail or _pierce >= 5:
            return 'pass'
        return 'block'

    def _ensure_obs_grid(self):
        """懒构建 160px 网格；地图编辑器改动 obstacles 后调 invalidate_obs_grid()。"""
        if getattr(self, '_obs_grid', None) is not None:
            return self._obs_grid
        _g = {}
        for _o in self.obstacles:
            _r = _o['rect']
            for _cx in range(_r.left // 160, _r.right // 160 + 1):
                for _cy in range(_r.top // 160, _r.bottom // 160 + 1):
                    _g.setdefault((_cx, _cy), []).append(_o)
        self._obs_grid = _g
        return _g

    def invalidate_obs_grid(self):
        # v2.9.33 修复：此前误写成 self._obs_grid（不存在），网格永远不重建，
        # 运行期新增/摧毁的障碍在碰撞里始终按旧网格算。
        self._grid = {}
        self._grid_built = False

    # ==================== v2.9.32 障碍物摧毁 / 爆炸清场 ====================
    def destroy_obstacle(self, obs, debris=True):
        """摧毁一个障碍物：标记 dead（旧空间网格里仍持有引用，靠 dead 跳过）
        并从 obstacles 列表移除，避免"明明打掉了却还能挡路/挡子弹"。"""
        try:
            if obs is None or obs.get('dead'):
                return False
            obs['dead'] = True
            try:
                self.obstacles.remove(obs)
            except ValueError:
                pass
            # 旧网格（_grid）与子弹网格（_obs_grid）都会因为 dead 标记而失效
            self._obs_grid = None
            return True
        except Exception:
            return False

    def destroy_obstacles_in_radius(self, x, y, radius, keep_solid=False, chance=1.0):
        """爆炸清场：半径内障碍物被清除（solid 可保留给核弹打穿）"""
        import math as _m, random as _rnd
        _removed = 0
        _r2 = float(radius) * float(radius)
        for _o in list(self.obstacles):
            _r = _o['rect']
            _cx = _r.centerx
            _cy = _r.centery
            if (_cx - x) ** 2 + (_cy - y) ** 2 > _r2:
                continue
            if keep_solid and self.material_of(_o) == 'solid':
                continue
            if chance < 1.0 and _rnd.random() > chance:
                continue
            if self.destroy_obstacle(_o):
                _removed += 1
        return _removed

    def obstacle_candidates(self, x0, y0, x1, y1):
        """线段包围盒覆盖的格子里的障碍（去重），避免上千障碍×每颗子弹全表扫描。"""
        _g = self._ensure_obs_grid()
        _minx, _maxx = min(x0, x1), max(x0, x1)
        _miny, _maxy = min(y0, y1), max(y0, y1)
        _out, _seen = [], set()
        for _cx in range(int(_minx) // 160, int(_maxx) // 160 + 1):
            for _cy in range(int(_miny) // 160, int(_maxy) // 160 + 1):
                for _o in _g.get((_cx, _cy), ()):
                    if _o.get('dead'):
                        continue
                    _id = id(_o)
                    if _id not in _seen:
                        _seen.add(_id)
                        _out.append(_o)
        return _out

    @staticmethod
    def segment_hits_rect(x0, y0, x1, y1, rect, pad=0):
        """扫掠线段 vs AABB（Liang–Barsky），防高速弹丸穿透薄障碍。"""
        _dx, _dy = x1 - x0, y1 - y0
        _p = (-_dx, _dx, -_dy, _dy)
        _q = (x0 - rect.left + pad, rect.right + pad - x0,
              y0 - rect.top + pad, rect.bottom + pad - y0)
        _u0, _u1 = 0.0, 1.0
        for _pi, _qi in zip(_p, _q):
            if abs(_pi) < 1e-9:
                if _qi < 0: return False
                continue
            _t = _qi / _pi
            if _pi < 0:
                if _t > _u1: return False
                if _t > _u0: _u0 = _t
            else:
                if _t < _u0: return False
                if _t < _u1: _u1 = _t
        return _u0 <= _u1

    def has_line_of_sight(self, x0, y0, x1, y1, pad=0):
        """v2.9.31 爆炸射线判定：两点之间是否无遮挡（供爆炸类技能使用）。
        与子弹共用材质表：植被/实体/车辆挡视线，玻璃/薄板/中空可看穿。"""
        try:
            _cands = self.obstacle_candidates(min(x0, x1) - 64, min(y0, y1) - 64,
                                              max(x0, x1) + 64, max(y0, y1) + 64)
        except Exception:
            _cands = getattr(self, 'obstacles', []) or []
        for _o in _cands:
            try:
                if not self.blocks_sight(_o):
                    continue
                _r = _o.get('rect')
                if _r is None:
                    continue
                if self.segment_hits_rect(x0, y0, x1, y1, _r, pad=pad):
                    return False
            except Exception:
                continue
        return True

    def _obs_color(self, otype):
        palettes = {
            'desk': (139,119,101), 'chair': (80,70,60), 'podium': (100,80,60),
            'blackboard': (30,60,40), 'bookshelf': (90,60,40), 'locker': (60,80,100),
            'wall': (145,130,115), 'fence': (150,135,110), 'barricade': (90,70,40),
            'building': (140,120,105), 'car': (170,80,80), 'house': (120,90,60),
            'tree': (30,70,30), 'reactor': (40,50,70), 'pipe': (70,75,85),
            'debris_pile': (55,50,45), 'pillar': (70,70,75), 'basketball_hoop': (200,80,80),
            'pingpong_table': (40,80,120), 'water_dispenser': (200,200,210),
            'trash_bin': (50,80,50), 'flower_bed': (60,100,50), 'school_bus': (220,180,30),
            'bus_stop': (50,70,90), 'streetlight': (70,70,75), 'mailbox': (40,60,120),
            'fire_hydrant': (180,40,40), 'bench': (90,70,50), 'shopping_cart': (80,80,85),
            'vending_machine': (150,40,40), 'dumpster': (60,80,50), 'bus': (180,160,40),
            'truck': (120,50,40), 'checkpoint': (100,80,40), 'sandbag': (130,110,70),
            'wrecked_tank': (50,55,45), 'burning_car': (80,30,20), 'billboard': (70,70,80),
            'shed': (100,70,45), 'bush': (40,80,35), 'well': (90,85,75),
            'haystack': (180,150,60), 'tractor': (40,70,40), 'water_tower': (100,100,110),
            'control_panel': (50,55,65), 'barrel': (150,120,30), 'crate': (110,85,50),
            'generator': (60,60,70), 'cooling_tower': (80,85,95),
            'radiation_barrier': (200,180,30), 'terminal': (30,35,45),
            'server_rack': (35,40,50), 'container': (50,60,50),
            'bus_stop': (50,70,90), 'school_bus': (220,180,30),
        }
        return palettes.get(otype, (60,55,50))

    def _add_wall_run(self, otype, x, y, length, th, horizontal=True, gap_frac=None):
        """沿方向铺一段墙, 中间留缺口"""
        if gap_frac is None:
            gap_frac = (0.45, 0.55)
        gs = int(length * gap_frac[0])
        ge = int(length * gap_frac[1])
        if horizontal:
            if gs > 0:
                self._add_obs(otype, x, y, gs, th)
            if length - ge > 0:
                self._add_obs(otype, x + ge, y, length - ge, th)
        else:
            if gs > 0:
                self._add_obs(otype, x, y, th, gs)
            if length - ge > 0:
                self._add_obs(otype, x, y + ge, th, length - ge)

    def _add_room(self, x, y, w, h, otype='wall', wall_h=16, gaps=None):
        """生成矩形房间四面墙(每边留门洞), 返回内部区域"""
        if gaps is None:
            gaps = {'top':(0.44,0.56),'bottom':(0.44,0.56),'left':(0.44,0.56),'right':(0.44,0.56)}
        self._add_wall_run(otype, x, y, w, wall_h, True, gaps['top'])
        self._add_wall_run(otype, x, y + h - wall_h, w, wall_h, True, gaps['bottom'])
        self._add_wall_run(otype, x, y, h, wall_h, False, gaps['left'])
        self._add_wall_run(otype, x + w - wall_h, y, h, wall_h, False, gaps['right'])
        return pygame.Rect(x + wall_h, y + wall_h, max(20, w - 2*wall_h), max(20, h - 2*wall_h))

    def _fill_classroom(self, inner):
        """教室内布局: 黑板+讲台+课桌成排+书架+储物柜"""
        # 黑板(上墙)
        self._add_obs('blackboard', inner.x + inner.w//4, inner.y - 2, inner.w//2, 18)
        # 讲台
        self._add_obs('podium', inner.centerx - 40, inner.y + 30, 80, 44)
        # 课桌成排(网格，隔格放置降低密度)
        desk_w, desk_h, gap = 100, 62, 46
        cols = max(1, (inner.w - 30) // (desk_w + gap))
        rows = max(1, (inner.h - 130) // (desk_h + gap + 30))
        sx = inner.x + 15
        sy = inner.y + 90
        for r_ in range(rows):
            for c_ in range(cols):
                if (r_ + c_) % 2 != 0:  # 隔格放置，仅保留一半课桌
                    continue
                dx = sx + c_ * (desk_w + gap)
                dy = sy + r_ * (desk_h + gap + 30)
                self._add_obs('desk', dx, dy, desk_w, desk_h)
                # 配椅子
                if c_ % 2 == 0:
                    self._add_obs('chair', dx - 26, dy + desk_h - 10, 34, 30)
        # 靠墙书架/储物柜
        self._add_obs('bookshelf', inner.x + 8, inner.y + inner.h - 44, 70, 34)
        self._add_obs('locker', inner.right - 60, inner.y + inner.h - 70, 52, 60)
        self._add_obs('trash_bin', inner.right - 16, inner.y + inner.h - 40, 26, 34)

    def _gen_school(self, x0, y0, x1, y1):
        """校园: 教室(课桌成排+黑板+讲台) + 走廊 + 拐角 + 墙体"""
        W, H = x1 - x0, y1 - y0
        cw = int(W * 0.36); ch = int(H * 0.40)
        # 三间教室
        rooms = [
            (x0 + 10, y0 + 12, cw, ch),                       # 左上教室
            (x0 + W - cw - 10, y0 + 12, cw, ch),              # 右上教室
            (x0 + 10, y0 + H - ch - 12, cw, ch),              # 左下教室
        ]
        for rx, ry, rw, rh in rooms:
            inner = self._add_room(rx, ry, rw, rh, 'wall', 18)
            self._fill_classroom(inner)
        # 中间纵向走廊(两段墙留出入口)
        corr_x = x0 + W//2 - 100
        self._add_wall_run('wall', corr_x, y0, H, 18, False, (0.30,0.42))
        self._add_wall_run('wall', corr_x + 200, y0, H, 18, False, (0.58,0.70))
        # 走廊内储物柜/垃圾桶
        for i in range(3):
            self._add_obs('locker', corr_x + 20 + i*60, y0 + 40, 48, 58)
            self._add_obs('locker', corr_x + 20 + i*60, y0 + H - 100, 48, 58)
        # 右下空地: 篮球架/乒乓球桌/饮水机/花坛
        gx = x0 + W - 300; gy = y0 + H - 220
        self._add_obs('basketball_hoop', gx + 40, gy, 60, 60)
        self._add_obs('pingpong_table', gx + 150, gy, 110, 60)
        self._add_obs('water_dispenser', gx + 40, gy + 110, 44, 56)
        self._add_obs('flower_bed', gx + 160, gy + 100, 90, 46)
        self._add_obs('trash_bin', gx + 60, gy + 170, 26, 32)

    def _gen_street(self, x0, y0, x1, y1):
        """街区: 纵向主路 + 两侧建筑/车辆/设施"""
        W, H = x1 - x0, y1 - y0
        road_cx = x0 + W//2
        road_w = 220
        # 路两侧建筑(排成排)
        for side in (0, 1):
            build_x = x0 + (10 if side == 0 else W - 190)
            y = y0 + 20
            while y < y1 - 150:
                bw = 170; bh = 120
                self._add_obs('building', build_x, y, bw, bh)
                # 门前设施
                self._add_obs('mailbox', build_x + 30, y + bh, 26, 36)
                self._add_obs('bench', build_x + 90, y + bh, 60, 24)
                y += bh + 90
        # 路边车辆与设施
        for i in range(4):
            y = y0 + 60 + i * (H//4)
            side = 0 if i % 2 == 0 else 1
            cx = road_cx + (120 if side == 0 else -120 - 90)
            self._add_obs('car', cx, y, 90, 46)
            self._add_obs('streetlight', road_cx + (150 if side==0 else -150-18), y, 16, 60)
            self._add_obs('fire_hydrant', road_cx + (70 if side==0 else -70-18), y + 40, 20, 26)
        # 路障/废墟点缀
        for i in range(3):
            self._add_obs('barricade', road_cx - 60 + i*70, y0 + 260 + i*80, 90, 30)
        self._add_obs('vending_machine', x0 + 230, y0 + 80, 44, 60)
        self._add_obs('dumpster', x1 - 240, y1 - 120, 70, 46)
        self._add_obs('school_bus', road_cx - 50, y1 - 100, 160, 60)

    def _gen_downtown(self, x0, y0, x1, y1):
        """市中心: 密集楼宇 + 废墟 + 燃烧车辆 + 检查站/路障 + 十字通道"""
        W, H = x1 - x0, y1 - y0
        # 高密度建筑群(网格布置, 留十字道路)
        bw, bh, gap = 190, 160, 90
        cols = max(1, W // (bw + gap))
        rows = max(1, H // (bh + gap))
        for r_ in range(rows):
            for c_ in range(cols):
                if (r_ + c_) % 2 != 0:  # 隔格放置，降低密度
                    continue
                bx = x0 + c_ * (bw + gap) + 15
                by = y0 + r_ * (bh + gap) + 15
                if random.random() < 0.7:
                    self._add_obs('building', bx, by, bw, bh)
                else:
                    self._add_obs('debris_pile', bx + 40, by + 40, 80, 60)
        # 街道废墟/燃烧车/检查站
        for i in range(3):
            self._add_obs('burning_car', x0 + 40 + i*140, y0 + 150, 80, 42)
            self._add_obs('debris_pile', x0 + 90 + i*180, y1 - 160, 70, 50)
        self._add_obs('checkpoint', x0 + W - 260, y0 + 90, 90, 40)
        self._add_obs('sandbag', x0 + W - 230, y0 + 150, 120, 30)
        self._add_obs('wrecked_tank', x0 + 60, y1 - 90, 100, 56)
        self._add_obs('truck', x1 - 200, y1 - 130, 130, 56)
        self._add_obs('bus', x0 + 220, y0 + 320, 130, 56)

    def _gen_suburb(self, x0, y0, x1, y1):
        """郊区: 分散独栋房屋 + 院子围栏 + 树/灌木 + 小路"""
        W, H = x1 - x0, y1 - y0
        hw, hh = 170, 120
        gap_x, gap_y = 180, 140
        cols = max(2, W // (hw + gap_x))
        rows = max(2, H // (hh + gap_y))
        for r_ in range(rows):
            for c_ in range(cols):
                if (r_ + c_) % 2 != 0:  # 隔格放置，降低密度
                    continue
                hx = x0 + c_ * (hw + gap_x) + 10
                hy = y0 + r_ * (hh + gap_y) + 10
                if random.random() < 0.6:
                    self._add_obs('house', hx, hy, hw, hh)
                    # 院子围栏
                    self._add_wall_run('fence', hx - 40, hy + hh + 10, hw + 80, 12, True, (0.2,0.8))
                    self._add_wall_run('fence', hx - 40, hy + hh + 10, 12, 90, False)
                    self._add_wall_run('fence', hx + hw + 28, hy + hh + 10, 12, 90, False)
                    # 院中树/灌木
                    self._add_obs('tree', hx + hw + 60, hy + 20, 50, 50)
                    self._add_obs('bush', hx + 40, hy + hh + 40, 40, 30)
                else:
                    self._add_obs('haystack', hx, hy + 20, 60, 44)
                    self._add_obs('tractor', hx + 90, hy + 30, 70, 50)
        # 池塘/水塔/水井
        self._add_obs('well', x0 + 60, y0 + 60, 40, 34)
        self._add_obs('water_tower', x1 - 130, y0 + 60, 60, 80)
        self._add_obs('shed', x0 + W - 220, y1 - 160, 80, 56)

    def _gen_nuclear(self, x0, y0, x1, y1):
        """核电站: 厂房 + 反应堆 + 冷却塔 + 管道 + 围栏 + 辐射屏障"""
        W, H = x1 - x0, y1 - y0
        # 主厂房
        main_inner = self._add_room(x0 + 80, y0 + 80, W - 160, H - 160, 'wall', 20)
        # 厂房内: 反应堆 + 控制台 + 服务器 + 发电机 + 管道
        self._add_obs('reactor', main_inner.x + main_inner.w//2 - 60, main_inner.y + 60, 120, 110)
        self._add_obs('control_panel', main_inner.x + 40, main_inner.y + 50, 80, 44)
        self._add_obs('server_rack', main_inner.right - 90, main_inner.y + 50, 50, 70)
        self._add_obs('generator', main_inner.x + main_inner.w//2 - 40, main_inner.bottom - 120, 80, 56)
        # 管道沿墙
        self._add_obs('pipe', main_inner.x + 30, main_inner.y + main_inner.h//2, main_inner.w - 60, 16)
        # 冷却塔(厂房外)
        self._add_obs('cooling_tower', x0 + 40, y1 - 150, 90, 110)
        self._add_obs('cooling_tower', x1 - 130, y1 - 150, 90, 110)
        # 油桶/板条箱点缀
        for i in range(4):
            self._add_obs('barrel', main_inner.x + 60 + i*70, main_inner.bottom - 60, 30, 36)
        self._add_obs('crate', main_inner.right - 70, main_inner.bottom - 60, 40, 40)
        # 辐射屏障(出入口)
        self._add_obs('radiation_barrier', x0 + W//2 - 90, y0 + 30, 180, 22)
        # 核电站围栏(四周)
        self._add_wall_run('fence', x0, y0 + H - 40, W, 12, True, (0.1,0.9))

    def ensure_chunks_around(self, x, y, radius=1500):
        if self.limited:
            return  # v2.4.0 整张地图已生成
        min_cx = math.floor((x - radius) / self.chunk_size)
        max_cx = math.floor((x + radius) / self.chunk_size)
        min_cy = math.floor((y - radius) / self.chunk_size)
        max_cy = math.floor((y + radius) / self.chunk_size)

        for cx in range(min_cx, max_cx + 1):
            for cy in range(min_cy, max_cy + 1):
                self._generate_chunk(cx, cy)

    def spawn_item(self, player_x, player_y, min_dist=300, max_dist=800):
        angle = random.uniform(0, math.pi * 2)
        dist = random.uniform(min_dist, max_dist)
        x = player_x + math.cos(angle) * dist
        y = player_y + math.sin(angle) * dist
        if self.limited and self.bounds:
            _lo, _hi = self.bounds
            x = max(_lo, min(_hi, x))
            y = max(_lo, min(_hi, y))

        weights = [0.04, 0.16, 0.16, 0.11, 0.09, 0.06, 0.05, 0.035, 0.035, 0.025,
                   0.04, 0.03, 0.025, 0.015, 0.05,
                   0.035,
                   # v2.9.31 护甲掉落：1~5 级依次递减；修补常见；升级件稀有
                   0.050, 0.035, 0.028, 0.022, 0.016, 0.050, 0.008]
        types = [ItemType.VACCINE, ItemType.HEALTH_PACK, ItemType.AMMO_BOX, 
                ItemType.SPEED_BOOST, ItemType.DAMAGE_BOOST, ItemType.SHIELD_REPAIR,
                ItemType.WEAPON_BOX, ItemType.TREASURE_CHEST,
                ItemType.SKILL_SLOT, ItemType.BUFF_CHARM,
                ItemType.INCENDIARY, ItemType.SMOKE_GRENADE,
                ItemType.CLUSTER_BOMB, ItemType.EMP_GRENADE,
                ItemType.RACE_TIME, ItemType.MINE,
                ItemType.ARMOR_1, ItemType.ARMOR_2, ItemType.ARMOR_3,
                ItemType.ARMOR_4, ItemType.ARMOR_5, ItemType.ARMOR_REPAIR,
                ItemType.ARMOR_UPGRADE]
        item_type = random.choices(types, weights=weights)[0]

        self.items.append(SpecialItem(x, y, item_type))

    def update(self, dt, player_x, player_y, extra_positions=None):
        """更新世界

        v2.5.7：支持传入多名玩家位置（extra_positions=[(x, y), ...]）：
        区块生成与道具刷新按"每个玩家"各算一次 —— 此前只用 P1 的位置，
        多人模式里 P2 走到没人生成过道具的角落就永远捡不到补给。
        """
        positions = [(player_x, player_y)]
        if extra_positions:
            for _p in extra_positions:
                try:
                    positions.append((float(_p[0]), float(_p[1])))
                except Exception:
                    continue

        for _px, _py in positions:
            self.ensure_chunks_around(_px, _py)

        for item in self.items[:]:
            item.update(dt, player_x, player_y)
            if not item.alive:
                self.items.remove(item)

        self.item_spawn_timer += dt
        if self.item_spawn_timer >= self.item_spawn_interval:
            self.item_spawn_timer = 0
            # v2.5.7：每个玩家周围各刷一个道具（人数越多补给越多，但有上限）
            _cap = 8 + 4 * (len(positions) - 1)
            for _px, _py in positions:
                if len(self.items) >= _cap:
                    break
                self.spawn_item(_px, _py)

    def _ensure_grid(self):
        """v2.4.0 惰性构建障碍空间网格（障碍只增不删，构建一次）"""
        if self._grid_built:
            return
        self._grid_built = True
        _c = self._grid_cell
        for _obs in self.obstacles:
            _r = _obs['rect']
            for _gx in range(_r.left // _c, _r.right // _c + 1):
                for _gy in range(_r.top // _c, _r.bottom // _c + 1):
                    self._grid.setdefault((_gx, _gy), []).append(_obs)

    def check_collision(self, rect):
        # v2.4.0 空间网格：只查矩形覆盖的格子（有限大地图 obstacles 上千个也不卡）
        if len(self.obstacles) > 60:
            self._ensure_grid()
            _c = self._grid_cell
            _gx0, _gx1 = rect.left // _c, rect.right // _c
            _gy0, _gy1 = rect.top // _c, rect.bottom // _c
            for _gx in range(_gx0, _gx1 + 1):
                for _gy in range(_gy0, _gy1 + 1):
                    for _obs in self._grid.get((_gx, _gy), ()):
                        if _obs.get('dead'):
                            continue
                        if rect.colliderect(_obs['rect']):
                            return True
            return False
        for obs in self.obstacles:
            if obs.get('dead'):
                continue
            if rect.colliderect(obs['rect']):
                return True
        return False


    @staticmethod
    def blocks_enemy(obs):
        """v2.9.33：普通僵尸**可以穿过**掩体（沙袋/栅栏/箱子/车辆…），
        只有地标级特殊建筑与大建筑（标记 special）真正阻挡它们。"""
        if not obs:
            return False
        if obs.get('dead'):
            return False
        return bool(obs.get('special'))

    def check_collision_for_enemy(self, rect):
        """僵尸专用碰撞：只与 special 障碍判定（普通掩体可穿过）。"""
        if len(self.obstacles) > 60:
            self._ensure_grid()
            _c = self._grid_cell
            for _gx in range(rect.left // _c, rect.right // _c + 1):
                for _gy in range(rect.top // _c, rect.bottom // _c + 1):
                    for _obs in self._grid.get((_gx, _gy), ()):
                        if self.blocks_enemy(_obs) and rect.colliderect(_obs['rect']):
                            return True
            return False
        for obs in self.obstacles:
            if self.blocks_enemy(obs) and rect.colliderect(obs['rect']):
                return True
        return False

    def is_position_safe(self, x, y, size):
        """检查位置是否安全（不在障碍物内）"""
        test_rect = pygame.Rect(x - size, y - size, size * 2, size * 2)
        return not self.check_collision(test_rect)

    def find_safe_position(self, x, y, size, max_search_radius=200):
        """找到最近的安全位置"""
        if self.is_position_safe(x, y, size):
            return x, y

        # v2.5.2 螺旋搜索减半开销（高伤害击退撞墙时触发，240次全障碍物检测曾致卡顿）
        for radius in range(12, min(max_search_radius, 150) + 1, 12):
            for angle in range(0, 360, 45):
                rad = math.radians(angle)
                test_x = x + math.cos(rad) * radius
                test_y = y + math.sin(rad) * radius
                if self.limited and self.bounds:
                    _lo, _hi = self.bounds
                    test_x = max(_lo + size, min(_hi - size, test_x))
                    test_y = max(_lo + size, min(_hi - size, test_y))
                if self.is_position_safe(test_x, test_y, size):
                    return test_x, test_y
        return x, y  # 如果找不到，返回原位置

    def clamp_position(self, x, y, size):
        self.ensure_chunks_around(x, y)
        if self.limited and self.bounds:
            _lo, _hi = self.bounds
            x = max(_lo, min(_hi, x))
            y = max(_lo, min(_hi, y))
        return x, y

    def _floor_pattern(self, tile_size, border_w):
        """预渲染 2x2 地砖图案（缓存）。返回 None 时回退逐格绘制。"""
        try:
            key = (tile_size, border_w, self.tile_color_a, self.tile_color_b)
            cached = getattr(self, "_floor_cache", None)
            if cached is not None and cached[0] == key:
                return cached[1]
            period = 2 * tile_size
            if period <= 2 or period > 4096:
                return None
            surf = pygame.Surface((period, period)).convert()
            for tx in (0, tile_size):
                for ty in (0, tile_size):
                    same = (tx // tile_size) == (ty // tile_size)
                    color = self.tile_color_a if same else self.tile_color_b
                    pygame.draw.rect(surf, color, (tx, ty, tile_size + 1, tile_size + 1))
                    pygame.draw.rect(surf, (color[0] - 8, color[1] - 8, color[2] - 8),
                                     (tx, ty, tile_size + 1, tile_size + 1), border_w)
            self._floor_cache = (key, surf)
            return surf
        except Exception:
            return None

    def draw(self, screen, camera_x, camera_y, scale=1.0, assets=None):
        screen_w = screen.get_width()
        screen_h = screen.get_height()

        visible_left = camera_x - 100
        visible_right = camera_x + screen_w / scale + 100
        visible_top = camera_y - 100
        visible_bottom = camera_y + screen_h / scale + 100

        tile_size = int(100 * scale)

        # v2.16.3 性能：地砖由「每帧 200+ 次 draw.rect」改为「一次预渲染 2x2 图案 + 少量 blit」。
        # 棋盘是严格 200 世界单位周期的，所以整块图案可以无缝平铺，观感与逐格绘制一致。
        pattern = self._floor_pattern(tile_size, int(scale))
        if pattern is not None:
            period = 2 * tile_size
            bx = int((-camera_x * scale) % period)
            by = int((-camera_y * scale) % period)
            ys = range(by - period, screen_h + period, period)
            xs = range(bx - period, screen_w + period, period)
            for px in xs:
                for py in ys:
                    screen.blit(pattern, (px, py))
        else:
            start_x = math.floor(visible_left / 100) * 100
            start_y = math.floor(visible_top / 100) * 100
            for x in range(int(start_x), int(visible_right) + 100, 100):
                for y in range(int(start_y), int(visible_bottom) + 100, 100):
                    px = int((x - camera_x) * scale)
                    py = int((y - camera_y) * scale)
                    if -tile_size <= px <= screen_w and -tile_size <= py <= screen_h:
                        color = self.tile_color_a if (x // 100 + y // 100) % 2 == 0 else self.tile_color_b
                        pygame.draw.rect(screen, color, (px, py, tile_size + 1, tile_size + 1))
                        pygame.draw.rect(screen, (color[0]-8, color[1]-8, color[2]-8), (px, py, tile_size + 1, tile_size + 1), max(1, int(scale)))

        for item in self.items:
            item.draw(screen, camera_x, camera_y, scale, assets)

        # v2.5.5 空气墙边界线：有限地图四周明确红色警示线（可通行边界清晰化）
        if self.limited and self.bounds:
            try:
                _b0, _b1 = self.bounds[0], self.bounds[1]
                _edge_pts = [(_b0, _b0, _b1, _b0), (_b0, _b1, _b1, _b1),
                             (_b0, _b0, _b0, _b1), (_b1, _b0, _b1, _b1)]
                for _x1, _y1, _x2, _y2 in _edge_pts:
                    if _x2 < visible_left or _x1 > visible_right or _y2 < visible_top or _y1 > visible_bottom:
                        continue
                    _sx1, _sy1 = int((_x1 - camera_x) * scale), int((_y1 - camera_y) * scale)
                    _sx2, _sy2 = int((_x2 - camera_x) * scale), int((_y2 - camera_y) * scale)
                    _lw = max(2, int(4 * scale))
                    pygame.draw.line(screen, (235, 70, 60), (_sx1, _sy1), (_sx2, _sy2), _lw)
                    pygame.draw.line(screen, (255, 220, 120), (_sx1, _sy1), (_sx2, _sy2), max(1, _lw - 2))
            except Exception:
                pass

        # 预分配一个SRCALPHA阴影surface供所有障碍物复用（性能优化）
        shadow_surf = pygame.Surface((8, 8), pygame.SRCALPHA)

        for obs in self.obstacles:
            if obs.get('dead'):
                continue
            rect = obs['rect']
            if rect.right < visible_left or rect.left > visible_right or                rect.bottom < visible_top or rect.top > visible_bottom:
                continue

            draw_rect = pygame.Rect(
                int((rect.x - camera_x) * scale),
                int((rect.y - camera_y) * scale),
                int(rect.width * scale),
                int(rect.height * scale)
            )

            obs_type = obs['type']
            color = obs['color']

            if obs_type == 'building':
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.rect(screen, (color[0]+20, color[1]+20, color[2]+20), draw_rect, max(1, int(2*scale)))
                # 简化：固定两个窗口，去循环
                if draw_rect.width > 24:
                    pygame.draw.rect(screen, (40, 45, 50),
                                    pygame.Rect(draw_rect.x+draw_rect.width//4, draw_rect.y+4,
                                                max(4, draw_rect.width//3), max(3, draw_rect.height//3)))
            elif obs_type == 'car':
                pygame.draw.ellipse(screen, color, draw_rect)
                pygame.draw.ellipse(screen, (color[0]-20, color[1]-20, color[2]-20), draw_rect, max(1, int(2*scale)))
                win_rect = pygame.Rect(draw_rect.x + draw_rect.width//4, 
                                      draw_rect.y + 2, 
                                      draw_rect.width//2, 
                                      draw_rect.height//3)
                pygame.draw.rect(screen, (40, 50, 60), win_rect)
            elif obs_type == 'fence':
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.line(screen, (color[0]+15, color[1]+15, color[2]+15),
                                (draw_rect.centerx, draw_rect.y), (draw_rect.centerx, draw_rect.bottom), max(1, int(scale)))
            elif obs_type == 'wall':
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.rect(screen, (color[0]-10, color[1]-10, color[2]-10), draw_rect, max(1, int(2*scale)))
            elif obs_type == 'barricade':
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.line(screen, (color[0]+30, color[1]+30, color[2]+30),
                                draw_rect.topleft, draw_rect.bottomright, max(2, int(3*scale)))
                pygame.draw.line(screen, (color[0]+30, color[1]+30, color[2]+30),
                                draw_rect.topright, draw_rect.bottomleft, max(2, int(3*scale)))
            elif obs_type == 'container':
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.rect(screen, (color[0]+10, color[1]+10, color[2]+10), draw_rect, max(1, int(scale)))
            elif obs_type == 'debris_pile':
                center = draw_rect.center
                radius = min(draw_rect.width, draw_rect.height) // 2
                pygame.draw.circle(screen, color, center, radius)
                pygame.draw.circle(screen, (color[0]+15, color[1]+15, color[2]+15),
                                 (center[0]+radius//3, center[1]-radius//3), max(2, radius//3))
            elif obs_type == 'pillar':
                pygame.draw.rect(screen, color, draw_rect, border_radius=max(2, int(4*scale)))
                pygame.draw.rect(screen, (color[0]+20, color[1]+20, color[2]+20), draw_rect, 
                                max(1, int(2*scale)), border_radius=max(2, int(4*scale)))
            # === 学校特色障碍物绘制 ===
            elif obs_type == 'desk':
                # 课桌：桌面（浅色）+ 桌腿（深色）+ 桌洞
                desk_top = pygame.Rect(draw_rect.x, draw_rect.y, draw_rect.width, max(4, draw_rect.height // 3))
                pygame.draw.rect(screen, (color[0]+25, color[1]+20, color[2]+15), desk_top)  # 桌面浅色
                pygame.draw.rect(screen, (color[0]-15, color[1]-15, color[2]-15), draw_rect, max(1, int(2*scale)))
                # 桌腿
                leg_w = max(2, int(3 * scale))
                pygame.draw.rect(screen, (color[0]-30, color[1]-30, color[2]-30),
                                 (draw_rect.x + 2, desk_top.bottom, leg_w, draw_rect.height - desk_top.height))
                pygame.draw.rect(screen, (color[0]-30, color[1]-30, color[2]-30),
                                 (draw_rect.right - leg_w - 2, desk_top.bottom, leg_w, draw_rect.height - desk_top.height))
                # 桌洞（储物空间）
                if draw_rect.width > 15:
                    hole_rect = pygame.Rect(draw_rect.x + 4, desk_top.bottom + 2, draw_rect.width - 8, max(3, draw_rect.height // 4))
                    pygame.draw.rect(screen, (color[0]-40, color[1]-40, color[2]-40), hole_rect)
                # 桌面上的书（固定一本，去循环）
                if draw_rect.width > 20:
                    pygame.draw.rect(screen, (150, 90, 90),
                                    (desk_top.x + 4, desk_top.y + 2, max(3, desk_top.width//3), max(2, desk_top.height - 4)))
            elif obs_type == 'chair':
                # 椅子：座面+靠背
                pygame.draw.rect(screen, color, draw_rect)
                back_rect = pygame.Rect(draw_rect.x, draw_rect.y - draw_rect.height // 2, draw_rect.width, draw_rect.height // 2)
                pygame.draw.rect(screen, (color[0]-15, color[1]-15, color[2]-15), back_rect)
            elif obs_type == 'podium':
                # 讲台：梯形感
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.rect(screen, (color[0]+20, color[1]+20, color[2]+20), draw_rect, max(1, int(2*scale)))
                # 讲台桌面
                top_rect = pygame.Rect(draw_rect.x - 3, draw_rect.y - 4, draw_rect.width + 6, 6)
                pygame.draw.rect(screen, (color[0]+10, color[1]+10, color[2]+10), top_rect)
            elif obs_type == 'blackboard':
                # 黑板：绿色板面+木框
                pygame.draw.rect(screen, (80, 50, 30), draw_rect)  # 木框
                inner = pygame.Rect(draw_rect.x + 3, draw_rect.y + 3, max(2, draw_rect.width - 6), max(2, draw_rect.height - 6))
                pygame.draw.rect(screen, color, inner)
                # 粉笔字迹（固定一条，去循环）
                if inner.width > 20 and inner.height > 8:
                    pygame.draw.line(screen, (200, 200, 200),
                                    (inner.x + 5, inner.y + inner.height//2),
                                    (inner.x + inner.width//2, inner.y + inner.height//2), max(1, int(scale)))
            elif obs_type == 'bookshelf':
                # 书架：简单隔板+几本书（去循环）
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.line(screen, (color[0]-20, color[1]-20, color[2]-20),
                                (draw_rect.x, draw_rect.centery),
                                (draw_rect.right, draw_rect.centery), max(1, int(2*scale)))
                if draw_rect.width > 15:
                    pygame.draw.rect(screen, (150, 80, 80),
                                    (draw_rect.x+3, draw_rect.y+3, max(3, draw_rect.width//4), max(2, draw_rect.height//3)))
                    pygame.draw.rect(screen, (60, 90, 150),
                                    (draw_rect.x+draw_rect.width//4+3, draw_rect.centery+3, max(3, draw_rect.width//4), max(2, draw_rect.height//3)))
            elif obs_type == 'locker':
                # 储物柜：简单柜门（去循环）
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.rect(screen, (color[0]+15, color[1]+15, color[2]+15), draw_rect, max(1, int(2*scale)))
                pygame.draw.line(screen, (color[0]+15, color[1]+15, color[2]+15),
                                (draw_rect.centerx, draw_rect.y), (draw_rect.centerx, draw_rect.bottom), max(1, int(scale)))
            elif obs_type == 'basketball_hoop':
                # 篮球架：立柱+篮板+篮筐
                pygame.draw.rect(screen, (80, 80, 80), 
                                pygame.Rect(draw_rect.centerx - 2, draw_rect.y, 4, draw_rect.height))
                backboard = pygame.Rect(draw_rect.x, draw_rect.y, draw_rect.width, draw_rect.height // 2)
                pygame.draw.rect(screen, (240, 240, 240), backboard)
                pygame.draw.rect(screen, (100, 100, 100), backboard, max(1, int(2*scale)))
                # 篮筐
                pygame.draw.circle(screen, (200, 80, 80), 
                                 (backboard.centerx, backboard.bottom + 3), max(2, int(5*scale)), max(1, int(2*scale)))
            elif obs_type == 'pingpong_table':
                # 乒乓球桌：蓝色桌面+中线+球网
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.rect(screen, (255, 255, 255), draw_rect, max(1, int(2*scale)))
                # 中线
                pygame.draw.line(screen, (255, 255, 255), 
                                (draw_rect.centerx, draw_rect.y), 
                                (draw_rect.centerx, draw_rect.bottom), max(1, int(scale)))
                # 球网
                pygame.draw.line(screen, (50, 50, 50), 
                                (draw_rect.x, draw_rect.centery), 
                                (draw_rect.right, draw_rect.centery), max(1, int(2*scale)))
            elif obs_type == 'water_dispenser':
                # 饮水机：机身+水桶
                pygame.draw.rect(screen, color, 
                                pygame.Rect(draw_rect.x, draw_rect.y + draw_rect.height // 3, draw_rect.width, draw_rect.height * 2 // 3))
                # 水桶（蓝色）
                bottle = pygame.Rect(draw_rect.x + 3, draw_rect.y, draw_rect.width - 6, draw_rect.height // 3)
                pygame.draw.ellipse(screen, (60, 120, 200), bottle)
                # 出水口
                pygame.draw.rect(screen, (150, 150, 150), 
                                pygame.Rect(draw_rect.centerx - 3, draw_rect.centery, 6, 8))
            elif obs_type == 'trash_bin':
                # 垃圾桶：圆柱感+盖子
                pygame.draw.rect(screen, color, draw_rect, border_radius=max(2, int(4*scale)))
                pygame.draw.rect(screen, (color[0]-20, color[1]-20, color[2]-20), 
                                pygame.Rect(draw_rect.x - 2, draw_rect.y - 3, draw_rect.width + 4, 5))
            elif obs_type == 'flower_bed':
                # 花坛：泥土+花朵
                pygame.draw.rect(screen, (80, 50, 30), draw_rect)  # 边框
                inner = pygame.Rect(draw_rect.x + 2, draw_rect.y + 2, max(2, draw_rect.width - 4), max(2, draw_rect.height - 4))
                pygame.draw.rect(screen, (60, 40, 25), inner)  # 泥土
                # 花朵
                if inner.width > 10 and inner.height > 10:
                    flower_colors = [(255, 100, 150), (255, 200, 50), (150, 100, 255), (255, 150, 50)]
                    for _ in range(random.randint(2, 5)):
                        fx = random.randint(inner.x + 3, max(inner.x + 4, inner.right - 3))
                        fy = random.randint(inner.y + 3, max(inner.y + 4, inner.bottom - 3))
                        pygame.draw.circle(screen, random.choice(flower_colors), (fx, fy), max(2, int(3*scale)))
            elif obs_type == 'school_bus':
                # 校车：车身+窗户+轮子
                pygame.draw.rect(screen, color, draw_rect, border_radius=max(2, int(5*scale)))
                # 窗户
                win_w = draw_rect.width // 5
                for i in range(4):
                    win_rect = pygame.Rect(draw_rect.x + 8 + i * win_w, draw_rect.y + 5, win_w - 4, draw_rect.height // 3)
                    pygame.draw.rect(screen, (150, 200, 230), win_rect)
                # 轮子
                pygame.draw.circle(screen, (30, 30, 30), 
                                 (draw_rect.x + draw_rect.width // 4, draw_rect.bottom), max(3, int(6*scale)))
                pygame.draw.circle(screen, (30, 30, 30), 
                                 (draw_rect.right - draw_rect.width // 4, draw_rect.bottom), max(3, int(6*scale)))
            else:
                pygame.draw.rect(screen, color, draw_rect)
                pygame.draw.rect(screen, (color[0]-15, color[1]-15, color[2]-15), draw_rect, max(1, int(2*scale)))

            # 底部投影（用SRCALPHA surface正常alpha混合, 避免pygame.draw不支持alpha导致纯黑块）
            # 复用单一surface，避免每个障碍物重复创建
            shadow_rect = pygame.Rect(draw_rect.x + 3, draw_rect.bottom - max(2, int(3*scale)),
                                      max(1, draw_rect.width), max(3, int(5*scale)))
            shadow_surf.scroll(0, 0)
            shadow_surf.fill((0, 0, 0, 0))
            pygame.draw.rect(shadow_surf, (0, 0, 0, 70), shadow_surf.get_rect())
            screen.blit(shadow_surf, (shadow_rect.x, shadow_rect.y))


class HordeManager:
    # 尸潮规模等级
    SCALE_SMALL = 1    # 小型：普通僵尸，无Boss
    SCALE_MEDIUM = 2   # 中型：精英怪，有概率Boss
    SCALE_LARGE = 3    # 大型：必刷Boss，大量精英
    SCALE_MASSIVE = 4  # 巨型：多Boss，尸潮女王级

    # v2.17.0：Boss 出场节奏（秒）
    BOSS_HUNT_MAX_GAP = 60.0     # 还有 Boss 没出完时，尸潮最长间隔
    BOSS_SECOND_AT = 42.0        # 一场尸潮里第 2 个 Boss 的最早登场时间
    BOSS_THIRD_AT = 88.0         # 第 3 个 Boss（仅超长尸潮可能出现）
    BOSS_MAX_PER_HORDE = 3

    def __init__(self, game_mode, difficulty):
        self.game_mode = game_mode
        self.difficulty = difficulty

        # 基础参数（开局）：尸潮间隔大幅延长、持续时间大幅延长
        self.base_horde_duration = 120.0
        self.min_horde_duration = 60.0
        self.base_horde_cooldown = 240.0
        self.min_horde_cooldown = 120.0

        self.base_boss_chance_horde = 0.08
        self.base_spawn_rate_horde = 0.35
        self.base_spawn_rate_normal = 1.8

        # 兼容中英文难度名称
        diff_map = {"easy":"简单", "normal":"普通", "hard":"困难", "hell":"地狱",
                    "Easy":"简单", "Normal":"普通", "Hard":"困难", "Hell":"地狱"}
        difficulty = diff_map.get(difficulty, difficulty)
        diff_mod = {
            "简单": {"dur_mod":1.2, "cd_mod":1.2, "boss":0.04, "spawn_h":0.5, "spawn_n":2.2},
            "普通": {"dur_mod":1.0, "cd_mod":1.0, "boss":0.08, "spawn_h":0.35, "spawn_n":1.8},
            "困难": {"dur_mod":0.85, "cd_mod":0.85, "boss":0.12, "spawn_h":0.28, "spawn_n":1.4},
            "地狱": {"dur_mod":0.70, "cd_mod":0.70, "boss":0.16, "spawn_h":0.20, "spawn_n":1.0},
        }.get(difficulty, {"dur_mod":1.0, "cd_mod":1.0, "boss":0.08, "spawn_h":0.35, "spawn_n":1.8})

        self.dur_mod = diff_mod["dur_mod"]
        self.cd_mod = diff_mod["cd_mod"]
        self.base_boss_chance_horde = diff_mod["boss"]
        self.base_spawn_rate_horde = diff_mod["spawn_h"]
        self.base_spawn_rate_normal = diff_mod["spawn_n"]

        self.horde_active = False
        self.timer = self.base_horde_cooldown * self.cd_mod

        self.boss_spawned_this_horde = False
        # v2.17.0：一场尸潮内可以放多个 Boss，靠计时而不是"一场一个"来控节奏
        self.boss_spawned_count = 0
        self.horde_elapsed = 0.0
        self.spawn_timer = 0.0
        self.total_time = 0.0

        # === 争分夺秒模式（v2.2.0，替代原限时模式）===
        self.race_time_left = 60.0          # 初始倒计时
        self.race_max_time = 300.0          # 倒计时上限（防无限溢出）
        self.race_kill_bonus = {"normal": 1.0, "elite": 3.0, "boss": 10.0}

        # === 尸潮规模系统 ===
        self.horde_count = 0           # 已发生的尸潮次数
        self.current_scale = self.SCALE_SMALL
        self.boss_guaranteed = False   # 本次尸潮是否保底Boss
        self.vaccine_boss_spawned = False  # 是否已刷出保底疫苗Boss

        # === 每个Boss全局只出现一次：boss_queue 依次消耗 ===
        # 第1个尸潮(初始)无Boss，第2~N+1个尸潮每轮刷一个Boss，共 len(boss)+1 个带Boss流程
        self.boss_queue = [
            EnemyType.BOSS_LONG, EnemyType.BOSS_XIANG, EnemyType.BOSS_MUTANT,
            EnemyType.BOSS_QUEEN, EnemyType.BOSS_TITAN, EnemyType.BOSS_WANG, EnemyType.BOSS_A150,
        ]
        random.shuffle(self.boss_queue)
        # v2.16.2：强度顺序固定 —— A-150（弱于王某）中段出场，王某更靠后压阵。
        # 直接指定槽位而不是交换，避免随机洗牌后两人位置互串。
        try:
            _has_a = EnemyType.BOSS_A150 in self.boss_queue
            _has_w = EnemyType.BOSS_WANG in self.boss_queue
            if _has_a:
                self.boss_queue.remove(EnemyType.BOSS_A150)
            if _has_w:
                self.boss_queue.remove(EnemyType.BOSS_WANG)
            if _has_a:
                self.boss_queue.insert(min(2, len(self.boss_queue)), EnemyType.BOSS_A150)
            if _has_w:
                _wi = min(4, len(self.boss_queue))
                if _has_a:
                    _wi = max(_wi, self.boss_queue.index(EnemyType.BOSS_A150) + 1)
                self.boss_queue.insert(_wi, EnemyType.BOSS_WANG)
        except Exception:
            pass
        # v2.9.43：伪神是**最后一个出场**的 Boss（不是随机插队）。
        # 它登场之后场上不再刷怪、尸潮/死亡倒计时全部冻结 —— 那是终局，
        # 不是又一场遭遇战。所以它必须排在其他 Boss 之后。
        self.boss_queue.append(EnemyType.BOSS_FALSEGOD)
        self.falsegod_spawned = False
        # 伪神在场时冻结整个尸潮系统（刷怪/倒计时/争分夺秒计时）
        self.falsegod_lock = False

        # 故事/限时模式：确保至少刷一个Boss且其中一个爆疫苗
        self.story_boss_guaranteed = game_mode in (GameMode.STORY, GameMode.TIMED)
        self.story_min_horde_for_boss = 2  # 第2波起保底Boss

        self.endless_glitch_shown = False
        self.glitch_trigger_time = 1200.0
        self.endless_countdown_total = 90
        self.endless_countdown_left = 90

    def update(self, dt):
        # v2.9.43：伪神在场 = 终局。场上不再刷新怪物，尸潮倒计时/争分夺秒
        # 倒计时全部暂停（玩家不会在打终局时被时间判死）。
        if getattr(self, "falsegod_lock", False):
            return
        self.total_time += dt
        if self.game_mode == GameMode.ENDLESS:
            if not self.endless_glitch_shown:
                self.endless_countdown_left -= dt
                if self.endless_countdown_left <= 0:
                    self.endless_glitch_shown = True
        # 争分夺秒：倒计时递减
        if self.game_mode == GameMode.TIMED:
            self.race_time_left = max(0.0, self.race_time_left - dt)
        self.timer -= dt
        if self.horde_active:
            self.horde_elapsed += dt
            if self.timer <= 0:
                self.horde_active = False
                new_cd = self._get_current_horde_cooldown()
                self.timer = new_cd
                self.boss_spawned_this_horde = False
                self.boss_spawned_count = 0
                self.horde_elapsed = 0.0
        else:
            # v2.17.0 Boss 追猎：只要队列里还有没登场的 Boss，尸潮间隔就被压到
            # BOSS_HUNT_MAX_GAP 之内 —— 否则冷却比一局时长还长，队列永远耗不完。
            try:
                if self.boss_queue and self.horde_count >= 1:
                    _cap = float(self.BOSS_HUNT_MAX_GAP)
                    if self.timer > _cap:
                        self.timer = _cap
            except Exception:
                pass
            if self.timer <= 0:
                self.horde_active = True
                self.horde_count += 1
                new_dur = self._get_current_horde_duration()
                self.timer = new_dur
                self.boss_spawned_this_horde = False
                self.boss_spawned_count = 0
                self.horde_elapsed = 0.0
                # 计算本次尸潮规模
                self._calculate_horde_scale()
        self.spawn_timer -= dt

    def _calculate_horde_scale(self):
        """根据波次和时间计算尸潮规模"""
        wave = self.horde_count
        time_min = self.total_time / 60.0

        # 基础规模随波次提升
        if wave <= 1:
            base_scale = self.SCALE_SMALL
        elif wave <= 3:
            base_scale = self.SCALE_SMALL if random.random() < 0.5 else self.SCALE_MEDIUM
        elif wave <= 6:
            base_scale = self.SCALE_MEDIUM
        elif wave <= 10:
            base_scale = self.SCALE_MEDIUM if random.random() < 0.4 else self.SCALE_LARGE
        else:
            base_scale = self.SCALE_LARGE if random.random() < 0.6 else self.SCALE_MASSIVE

        # 时间加成
        if time_min > 10:
            base_scale = max(base_scale, self.SCALE_MEDIUM)
        if time_min > 20:
            base_scale = max(base_scale, self.SCALE_LARGE)

        self.current_scale = base_scale

        # 保底Boss判定
        self.boss_guaranteed = False
        if self.current_scale >= self.SCALE_LARGE:
            self.boss_guaranteed = True
        elif self.current_scale == self.SCALE_MEDIUM and wave >= 3:
            self.boss_guaranteed = random.random() < 0.4

        # 故事/限时模式强制保底
        if self.story_boss_guaranteed and wave >= self.story_min_horde_for_boss:
            self.boss_guaranteed = True
            # 确保至少有一个Boss爆疫苗
            if not self.vaccine_boss_spawned:
                self.boss_guaranteed = True

    def get_current_scale_name(self):
        names = {1: "小型尸潮", 2: "中型尸潮", 3: "大型尸潮", 4: "巨型尸潮"}
        return names.get(self.current_scale, "未知")

    def get_scale_color(self):
        colors = {1: (180, 180, 180), 2: (220, 180, 60), 3: (220, 80, 40), 4: (180, 30, 180)}
        return colors.get(self.current_scale, (255, 255, 255))

    def get_time_display(self):
        """返回(显示文本, 是否倒计时模式)"""
        if getattr(self, "falsegod_lock", False):
            if self.game_mode == GameMode.TIMED:
                # 暂停：数字不再变化（不是清零）
                remain = max(0, self.race_time_left)
                return f"{int(remain // 60):02d}:{int(remain % 60):02d}", True
            # 无尽：伪神是最后一个出场的，之后没有尸潮可数
            return "无", False
        if self.game_mode == GameMode.TIMED:
            # 争分夺秒：剩余倒计时
            remain = max(0, self.race_time_left)
            m = int(remain // 60)
            s = int(remain % 60)
            return f"{m:02d}:{s:02d}", True
        else:
            # 无尽模式
            if not self.endless_glitch_shown:
                # 前置倒计时
                cd = max(0, self.endless_countdown_left)
                m = int(cd // 60)
                s = int(cd % 60)
                return f"{m:02d}:{s:02d}", True
            else:
                # glitch阶段正向计时（从倒计时结束后开始算）
                secs = self.total_time - self.endless_countdown_total
                m = int(secs // 60)
                s = int(secs % 60)
                return f"{m}:{s:02d}", False

    def add_race_time(self, amount):
        """争分夺秒：击杀加时（上限 race_max_time）"""
        if self.game_mode == GameMode.TIMED:
            self.race_time_left = min(self.race_max_time, self.race_time_left + max(0, amount))

    def race_kill_bonus_for(self, enemy):
        """按敌人类型返回加时秒数"""
        if self.game_mode != GameMode.TIMED:
            return 0.0
        if getattr(enemy, "is_boss", False):
            return self.race_kill_bonus.get("boss", 10.0)
        et = getattr(enemy, "enemy_type", None)
        name = getattr(et, "name", "") if et is not None else ""
        if "elite" in str(name).lower() or "brute" in str(name).lower() or "assassin" in str(name).lower() \
                or "sorcerer" in str(name).lower() or "guardian" in str(name).lower():
            return self.race_kill_bonus.get("elite", 3.0)
        return self.race_kill_bonus.get("normal", 1.0)

    def is_horde_active(self):
        return self.horde_active

    def get_horde_progress(self):
        if self.horde_active:
            return 0.0
        return min(1.0, 1.0 - (self.timer / (self._get_current_horde_cooldown())))

    def _get_current_horde_duration(self):
        """计算当前尸潮持续时间：随时间变短，有下限，叠加难度"""
        # 每120秒，尸潮时长衰减一部分，最大衰减系数0.45
        time_decay = max(0.45, 1.0 - self.total_time / 240.0)
        dur = self.base_horde_duration * self.dur_mod * time_decay
        return max(self.min_horde_duration, dur)

    def _get_current_horde_cooldown(self):
        """计算当前尸潮冷却间隔，随时间变短，有下限"""
        time_decay = max(0.50, 1.0 - self.total_time / 300.0)
        cd = self.base_horde_cooldown * self.cd_mod * time_decay
        # v2.17.0：队列里还有 Boss 未登场时，冷却按 0.7 压缩（配合追猎上限）
        try:
            if self.boss_queue:
                cd *= 0.7
        except Exception:
            pass
        return max(self.min_horde_cooldown, cd)

    def should_spawn(self):
        if getattr(self, "falsegod_lock", False):
            return None
        time_factor = min(2.2, 1.0 + self.total_time / 180.0)

        # 规模影响刷新速率
        scale_mult = {1: 1.2, 2: 0.9, 3: 0.65, 4: 0.45}
        scale_spawn_mult = scale_mult.get(self.current_scale, 1.0)

        spawn_rate_horde = self.base_spawn_rate_horde / time_factor * scale_spawn_mult
        spawn_rate_normal = self.base_spawn_rate_normal / time_factor
        boss_chance_horde = self.base_boss_chance_horde * time_factor

        if self.horde_active:
            spawn_rate = spawn_rate_horde
        else:
            spawn_rate = spawn_rate_normal

        if self.spawn_timer > 0:
            return None
        self.spawn_timer = spawn_rate

        # === Boss刷新逻辑：每个Boss全局只出现一次 ===
        # 第1个尸潮(初始)无Boss；第2个及之后，每轮必刷 boss_queue 中下一个Boss，
        # 直到全部Boss出完(共 len(boss)+1 个流程)，队列耗尽后不再刷Boss。
        if self.horde_active and self.boss_queue:
            # v2.17.0：从「一场一个 Boss」改成「按尸潮进度放」——
            # 开场即放 1 个，42s 后第 2 个，88s 后第 3 个（上限 3 个/场）。
            _allow = 1
            if float(self.horde_elapsed) >= self.BOSS_SECOND_AT:
                _allow = 2
            if float(self.horde_elapsed) >= self.BOSS_THIRD_AT:
                _allow = 3
            _allow = min(self.BOSS_MAX_PER_HORDE, _allow)
            if self.horde_count >= 2 and int(getattr(self, "boss_spawned_count", 0)) < _allow:
                self.boss_spawned_count = int(getattr(self, "boss_spawned_count", 0)) + 1
                self.boss_spawned_this_horde = True
                # v2.9.43：伪神排在 Boss 队列末尾，按队列顺序自然登场；
                # 队列只剩它一个时直接放它出来（终局不再被别的 Boss 插队）。
                if (not getattr(self, "falsegod_spawned", False)
                        and self.boss_queue and len(self.boss_queue) == 1
                        and self.boss_queue[0] == EnemyType.BOSS_FALSEGOD
                        and self.horde_count >= 2):
                    try:
                        self.boss_queue.remove(EnemyType.BOSS_FALSEGOD)
                    except ValueError:
                        pass
                    self.falsegod_spawned = True
                    _dv = bool(self.story_boss_guaranteed and not self.vaccine_boss_spawned)
                    if _dv:
                        self.vaccine_boss_spawned = True
                    return (EnemyType.BOSS_FALSEGOD, _dv)
                btype = self._select_boss_type()
                if btype is not None:
                    return btype

        # === 普通怪物池（按规模）===
        base_pool = [
            EnemyType.ZOMBIE_NORMAL,
            EnemyType.ZOMBIE_FAST,
            EnemyType.ZOMBIE_TANK,
            EnemyType.ZOMBIE_GHOUL,
            EnemyType.ZOMBIE_BERSERKER,
        ]
        mid_pool = [
            EnemyType.ZOMBIE_RANGED,
            EnemyType.ZOMBIE_CRAWLER,
            EnemyType.ZOMBIE_SPITTER,
            EnemyType.ZOMBIE_LEAPER,
            EnemyType.ZOMBIE_FROST,
            EnemyType.ZOMBIE_VENOM,
            EnemyType.ZOMBIE_HUNTER,
        ]
        elite_pool = [
            EnemyType.ELITE_BRUTE,
            EnemyType.ELITE_ASSASSIN,
            EnemyType.ELITE_SORCERER,
            EnemyType.ELITE_GUARDIAN,
        ]
        advanced_pool = [
            EnemyType.ZOMBIE_EXPLODER,
            EnemyType.ZOMBIE_SPLITTER,
            EnemyType.ZOMBIE_SHIELD,
            EnemyType.ZOMBIE_HEALER,
            EnemyType.ZOMBIE_PHANTOM,
            EnemyType.ZOMBIE_WRAITH,
            EnemyType.ZOMBIE_BOMBER,
            EnemyType.ZOMBIE_SHAMAN,
            EnemyType.ZOMBIE_JUGGERNAUT,
        ]

        # 精英怪：中型以上加入（先判精英，权重随时间提升）
        if self.current_scale >= 2:
            elite_weight = 0.15 if self.current_scale == 2 else 0.25
            if random.random() < elite_weight:
                return random.choice(elite_pool)

        # === 严格按时间/章节解锁（前期只普通+快速，避免前期僵尸类型过多）===
        # 时间阈值（秒）；current_scale>=2 时提前解锁一档，加速节奏
        t = self.total_time
        boost = (self.current_scale >= 2)
        unlock_pool = [EnemyType.ZOMBIE_NORMAL]
        if t >= 30.0 or boost:
            unlock_pool.append(EnemyType.ZOMBIE_FAST)
        # 前期尽量只有普通僵尸和快速僵尸；更高级类型显著推迟
        if t >= 120.0 or boost:
            unlock_pool.extend([EnemyType.ZOMBIE_TANK, EnemyType.ZOMBIE_GHOUL])
        if t >= 180.0 or boost:
            unlock_pool.append(EnemyType.ZOMBIE_BERSERKER)
            unlock_pool.extend(mid_pool)
        if t >= 300.0 or self.current_scale >= 3:
            unlock_pool.extend(advanced_pool)

        if self.horde_active:
            return random.choice(unlock_pool)
        else:
            # 非尸潮时间：同样按时间/章节解锁（不设精英概率）
            return random.choice(unlock_pool)

    def _select_boss_type(self):
        """从全局 boss_queue 依次取一个Boss（每个Boss全局只出现一次），标记疫苗Boss"""
        if not self.boss_queue:
            return None
        boss_type = self.boss_queue.pop(0)
        # v2.22.7-internal6：模仿者 Boss 已完全移除。旧队列/存档若残留 BOSS_MIMIC，
        # 统一映射为 A-150，避免刷出已删除 AI 的敌人。
        if boss_type == EnemyType.BOSS_MIMIC:
            boss_type = EnemyType.BOSS_A150
        if boss_type == EnemyType.BOSS_FALSEGOD:
            self.falsegod_spawned = True

        # 标记疫苗Boss：故事/限时模式第一个Boss必爆疫苗
        if self.story_boss_guaranteed and not self.vaccine_boss_spawned:
            self.vaccine_boss_spawned = True
            return (boss_type, True)
        return boss_type

    def is_timed_over(self):
        if self.game_mode == GameMode.TIMED:
            return self.race_time_left <= 0.0
        return False
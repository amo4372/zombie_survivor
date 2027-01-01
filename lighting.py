#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""动态光照渲染系统 - 为游戏添加黑暗氛围与动态光源"""

import math
import os
import sys
import pygame
from config import *

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc


def _detect_android():
    """是否运行在安卓（与 game_core.GameCore.is_android 同一套判定）。"""
    try:
        return "ANDROID_ROOT" in os.environ or hasattr(sys, "getandroidapilevel")
    except Exception:
        return False




class Light:
    """单个光源"""
    def __init__(self, x, y, radius, color, intensity=1.0, lifetime=None, flicker=False):
        self.x = x
        self.y = y
        self.radius = radius
        self.color = color  # (R, G, B)
        self.intensity = intensity  # 0.0 - 1.0
        self.lifetime = lifetime  # None = 永久
        self.max_lifetime = lifetime
        self.flicker = flicker  # 火焰闪烁效果
        self.flicker_seed = 0
        self.alive = True

    def update(self, dt):
        if self.lifetime is not None:
            self.lifetime -= dt
            if self.lifetime <= 0:
                self.alive = False
        if self.flicker:
            self.flicker_seed += dt * 15

    def get_effective_radius(self):
        """获取有效半径（闪烁时变化）"""
        if self.flicker:
            import math as _m
            flicker_amount = 0.85 + 0.15 * _m.sin(self.flicker_seed) + 0.05 * _m.sin(self.flicker_seed * 2.7)
            return self.radius * flicker_amount
        return self.radius

    def get_alpha(self):
        """获取当前alpha值"""
        base = int(255 * self.intensity)
        if self.lifetime is not None and self.max_lifetime:
            # 快消失时淡出
            life_ratio = self.lifetime / self.max_lifetime
            if life_ratio < 0.3:
                base = int(base * (life_ratio / 0.3))
        return max(0, min(255, base))


class LightingSystem:
    """动态光照系统 - 全屏黑暗覆盖 + 光源挖洞"""

    # 画质预设（v2.22.12 重新梳理为三档可感知差异，且都能在无 moderngl 的
    # 手机 CPU 回退路径上稳定显示，不再出现“选质量档整屏全黑”）：
    #   performance：关闭动态光照（零全屏合成开销），粒子/血渍另由画质档收紧；
    #   balanced   ：轻量光照——仅玩家柔光 + Boss 微光，关手电筒旋转/敌人与投射物
    #                光源/暗角/闪烁，手机用 1/3 降采样 + 最近邻放大，保帧率；
    #   quality    ：完整光照——手电筒、敌人/投射物/Boss 光源、闪烁、暗角全开，
    #                1/2 降采样 + 双线性放大，GL 可用时走 GPU 合成/后处理。
    QUALITY_PRESETS = {
        "performance": {
            "ambient_darkness": 48,
            "player_light_radius": 260,
            "player_light_intensity": 1.3,
            "enemy_lights": False,
            "projectile_lights": False,
            "boss_lights": False,
            "flicker": False,
            "gradient_layers": 6,
            "vignette": False,
            "flashlight": False,
        },
        "balanced": {
            "ambient_darkness": 72,
            "player_light_radius": 430,
            "player_light_intensity": 1.7,
            "enemy_lights": False,
            "projectile_lights": False,
            "boss_lights": True,
            "flicker": False,
            "gradient_layers": 10,
            "vignette": False,
            "flashlight": False,
        },
        "quality": {
            "ambient_darkness": 100,
            "player_light_radius": 540,
            "player_light_intensity": 2.2,
            "enemy_lights": True,
            "projectile_lights": True,
            "boss_lights": True,
            "flicker": True,
            "gradient_layers": 12,   # v2.9.14 28→12：渐变生成 O(层数×圆面积)
            "vignette": True,
            "flashlight": True,
        },
    }

    def __init__(self, screen_width, screen_height, quality="balanced", is_android=None):
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.quality = quality
        self.is_android = _detect_android() if is_android is None else bool(is_android)
        self.enabled = True
        self.lights = []  # 动态光源列表
        self._light_surface = None
        self._dark_surface = None
        self._up_surface = None  # 全分辨率合成目标（SRCALPHA，复用，避免每帧 new 全屏 Surface）
        self._upscale_smooth = True  # 放大算法：质量档双线性，均衡档最近邻（更快）
        self._gradient_cache = _sc.cdict("light_grad")  # 预渲染径向渐变缓存（受全局预算约束）
        self._render_scale = 1  # 降采样系数（性能优化：小表面渲染后放大）
        self._init_surfaces()
        self._flashlight_angle = 0.0
        # v2.1.6/2.1.7：可选 OpenGL/OpenGL ES 光照合成后端（GLRenderer 单例，探测失败自动回退 CPU）
        try:
            from gl_renderer import GLRenderer
            self._gl = GLRenderer.get()
        except Exception:
            # gl_renderer 缺失/损坏时也不阻塞游戏：纯 CPU 光照
            self._gl = None
        self.set_quality(quality)

    def _init_surfaces(self):
        """初始化表面（按降采样分辨率，渲染后 smoothscale 回目标尺寸）"""
        rs = getattr(self, '_render_scale', 1)
        lw = max(2, self.screen_width // rs)
        lh = max(2, self.screen_height // rs)
        self._dark_surface = pygame.Surface((lw, lh), pygame.SRCALPHA)
        self._light_surface = pygame.Surface((lw, lh), pygame.SRCALPHA)

    def set_quality(self, quality, is_android=None):
        """根据画质设置调整光照参数

        v2.22.12：三档都能在 CPU 回退路径正常显示（修复质量档整屏全黑）。
          - performance：关闭动态光照，零全屏合成开销（手机低端机/省电）；
          - balanced   ：轻量光照（玩家柔光+Boss 微光），手机 1/3 降采样 + 最近邻放大；
          - quality    ：完整光照 + 暗角 + 手电筒，1/2 降采样 + 双线性放大。
        旧版仅 quality 启用，且 CPU 回退用 smoothscale(dest=screen) 把带 alpha 的
        黑层直接写进无 alpha 显示表面，alpha 被丢弃、黑色 RGB 不透明覆盖 → 全黑。
        """
        self.quality = quality
        if is_android is not None:
            self.is_android = bool(is_android)
        preset = self.QUALITY_PRESETS.get(quality, self.QUALITY_PRESETS["balanced"])
        self.ambient_darkness = preset["ambient_darkness"]
        self.player_light_radius = preset["player_light_radius"]
        self.player_light_intensity = preset.get("player_light_intensity", 1.0)
        self.enemy_lights_enabled = preset["enemy_lights"]
        self.projectile_lights_enabled = preset["projectile_lights"]
        self.boss_lights_enabled = preset["boss_lights"]
        self.flicker_enabled = preset["flicker"]
        self.gradient_layers = preset["gradient_layers"]
        self.vignette_enabled = preset.get("vignette", False)
        self.flashlight_enabled = preset.get("flashlight", False)
        # 降采样：暗层是低频信号，缩小渲染再放大，开销随像素数近似平方下降。
        # 均衡档在手机上更激进（1/3），PC 保持 1/2 更清晰；质量档统一 1/2。
        if quality == "balanced":
            self._render_scale = 3 if getattr(self, "is_android", False) else 2
        else:
            self._render_scale = 2
        # 质量档双线性放大更柔和；均衡档最近邻更快（暗层边缘对锯齿不敏感）。
        self._upscale_smooth = (quality == "quality")
        # 性能档完全关闭光照；均衡/质量启用（均衡为轻量参数，开销可控）。
        self.enabled = quality in ("balanced", "quality")
        self._init_surfaces()
        # 全屏放大目标尺寸可能变化，丢弃旧缓存，下一帧按需重建。
        self._up_surface = None
        try:
            self._gradient_cache.clear()  # 清除缓存，用新层数重新渲染
        except Exception:
            pass

    def resize(self, w, h):
        """窗口大小变化时重建表面"""
        self.screen_width = w
        self.screen_height = h
        self._init_surfaces()
        self._up_surface = None
        try:
            self._gradient_cache.clear()
        except Exception:
            pass

    def _get_gradient(self, radius, color):
        """获取或创建预渲染的径向渐变光（v2.1.3：半径量化 4px 粒度，减少缓存重建）"""
        key = (int(radius / 4.0) * 4, color)
        # v2.21.0：直接用预制贴图集里的 radial glow（缩放结果进全局预算缓存），
        # 不再每次现画 16 层圆 —— 旧版这个 _gradient_cache 无字节上限，
        # 128 档 × (2r)² × 4B 在 quality 档能吃到几百 MB，是闪退主因之一。
        _r = key[0]
        _pre = _sc.scaled("glow", _r * 2, _r * 2, tuple(int(c) for c in color[:3]), 255)
        if _pre is not None:
            self._gradient_cache[key] = _pre
            return _pre
        radius = key[0]

        # 渲染径向渐变
        size = int(radius * 2)
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        center = radius
        max_r = radius
        # 分层绘制渐变（性能优化：不用逐像素）
        layers = getattr(self, 'gradient_layers', 16)
        for i in range(layers, 0, -1):
            t = i / layers  # 0=中心, 1=边缘
            r = int(max_r * t)
            if r <= 0:
                continue
            # 更陡的衰减曲线，中心更亮
            brightness = (1 - t) ** 2.2
            alpha = int(255 * brightness)
            # 颜色随距离衰减，但中心保持高饱和
            color_boost = 0.4 + 0.6 * brightness
            cr = min(255, int(color[0] * color_boost))
            cg = min(255, int(color[1] * color_boost))
            cb = min(255, int(color[2] * color_boost))
            pygame.draw.circle(surf, (cr, cg, cb, alpha), (int(center), int(center)), r)
        # 中心亮点
        core_r = max(2, int(max_r * 0.08))
        pygame.draw.circle(surf, (min(255, color[0]+60), min(255, color[1]+60, min(255, color[2]+60)), 200),
                           (int(center), int(center)), core_r)

        self._gradient_cache[key] = surf
        return surf

    def _get_flashlight_cone(self, length):
        """按长度档缓存朝向 0° 的手电筒锥，使用时旋转即可"""
        key = int(length // 16) * 16
        cache = getattr(self, "_cone_cache", None)
        if cache is None:
            cache = self._cone_cache = _sc.cdict("flash_cone")
        if key in cache:
            return cache[key]
        L = max(8, key)
        surf = pygame.Surface((L * 2, L * 2), pygame.SRCALPHA)
        half = 0.3
        for layer in range(8, 0, -1):
            t = layer / 8
            r = int(L * t)
            a = int(110 * (1 - t) ** 1.5)
            if a <= 0 or r <= 0:
                continue
            pts = [(L, L)]
            for i in range(13):
                ang = -half + 2 * half * i / 12
                pts.append((int(L + math.cos(ang) * r), int(L + math.sin(ang) * r)))
            pygame.draw.polygon(surf, (255, 250, 220, a // 3), pts)
        cache[key] = surf
        return surf

    def add_light(self, x, y, radius, color, intensity=1.0, lifetime=None, flicker=False):
        """添加动态光源"""
        light = Light(x, y, radius, color, intensity, lifetime, flicker)
        self.lights.append(light)
        return light

    def clear_temporary_lights(self):
        """清除所有临时光源（保留永久光源）"""
        self.lights = [l for l in self.lights if l.lifetime is None]

    def update(self, dt):
        """更新所有光源"""
        for light in self.lights[:]:
            light.update(dt)
            if not light.alive:
                self.lights.remove(light)

    def set_flashlight_angle(self, angle):
        """设置手电筒朝向（弧度）"""
        self._flashlight_angle = angle

    def render(self, screen, camera_x, camera_y, scale, player=None, enemies=None, projectiles=None, particles=None, viewport_x=0, players=None, is_multiplayer=False):
        """渲染光照层到屏幕

        Args:
            screen: 目标屏幕
            camera_x, camera_y: 摄像机世界坐标
            scale: 缩放比例
            player: 玩家对象（提供恒定光源，单人或兼容旧调用）
            enemies: 敌人列表（燃烧的敌人提供光源）
            projectiles: 投射物列表（提供尾迹光）
            particles: 粒子系统（爆炸提供光源）
            viewport_x: 视口屏幕偏移（分屏：P2 传 half，画进右半屏 subsurface）
            players: 玩家对象列表（v2.1.6 多人模式：全部玩家光源同时生效；
                     传此参数时忽略 player，每个存活玩家的恒定光源+手电筒都渲染）
        """
        if not self.enabled:
            return

        # v2.1.3 修复：按目标屏幕尺寸工作（分屏 subsurface 宽度为半屏），
        # 表面尺寸不匹配时重建，避免光源坐标越界/错位导致光照不可见
        vw, vh = screen.get_size()
        rs = self._render_scale
        if self._light_surface.get_size() != (max(2, vw // rs), max(2, vh // rs)) \
                or self._dark_surface.get_size() != (max(2, vw // rs), max(2, vh // rs)):
            self.resize(vw, vh)

        # 清空光表面
        self._light_surface.fill((0, 0, 0, 0))
        lw, lh = self._light_surface.get_size()

        def _in_view(sx, sy, r=0):
            """屏幕外光源裁剪：降采样坐标系下是否与视口相交"""
            return -r - 4 <= sx <= lw + r + 4 and -r - 4 <= sy <= lh + r + 4

        # 1. 玩家恒定光源（v2.1.6 支持多人：players 列表全部生效；兼容旧 player 单参数）
        _pls = players if players else ([player] if player else [])
        for _pl in _pls:
            if not getattr(_pl, 'alive', True) or getattr(_pl, 'downed', False):
                continue
            px = int((_pl.x - camera_x) * scale / rs) - (viewport_x // rs)
            py = int((_pl.y - camera_y) * scale / rs)
            # v2.5.8：多人模式下增大光源半径和强度防止画面过暗
            _plr = getattr(self, 'player_light_radius', 280)
            _pli = getattr(self, 'player_light_intensity', 1.3)
            if is_multiplayer:
                _plr = int(_plr * 1.4)
                _pli = min(2.5, _pli * 1.3)
            player_radius = max(8, int(_plr * scale / rs))
            player_intensity = _pli
            if _in_view(px, py, player_radius):
                gradient = self._get_gradient(player_radius, (255, 245, 210))
                self._light_surface.blit(gradient, (px - player_radius, py - player_radius),
                                          special_flags=pygame.BLEND_RGBA_ADD)
                if player_intensity > 1.0:
                    # v2.21.0：强度叠加改用预制的次级柔光（曾经每帧 copy 整张渐变
                    # + 新建 boost 表面，等于每帧两次全屏级分配）
                    _boost_r = max(4, int(player_radius * 0.55))
                    _boost = _sc.scaled("glow", _boost_r * 2, _boost_r * 2,
                                        (255, 250, 220), int(min(160, 70 * (player_intensity - 1.0))))
                    if _boost is not None:
                        self._light_surface.blit(_boost, (px - _boost_r, py - _boost_r),
                                                 special_flags=pygame.BLEND_RGBA_ADD)
            # 手电筒：玩家朝向的锥形光源（v2.1.6 取玩家自身朝向；旧版用全局角度兜底）
            if getattr(self, 'flashlight_enabled', False):
                flash_angle = getattr(_pl, 'aim_angle', getattr(self, '_flashlight_angle', 0.0))
                flash_length = max(8, int(350 * scale / rs))
                flash_width = 0.6  # 弧度，约35度
                # v2.9.14：锥形光**预渲染缓存**。旧版每帧每玩家建 8 张
                # Surface、每张再画几十条 line —— quality 档最重的一块。
                # 现在按 (长度档, 角度量化到 15°) 缓存，每帧只做一次 blit。
                cone = self._get_flashlight_cone(flash_length)
                ang_deg = math.degrees(flash_angle)
                rot = pygame.transform.rotate(cone, -ang_deg)
                self._light_surface.blit(rot,
                    (px - rot.get_width() // 2, py - rot.get_height() // 2),
                    special_flags=pygame.BLEND_RGBA_ADD)

        # 2. 燃烧/发光的敌人（受画质控制；屏幕外裁剪）
        if enemies and getattr(self, 'enemy_lights_enabled', True):
            for enemy in enemies:
                if not getattr(enemy, 'alive', True):
                    continue
                # 燃烧中的敌人
                if hasattr(enemy, 'buff_manager') and enemy.buff_manager.is_burning():
                    ex = int((enemy.x - camera_x) * scale / rs) - (viewport_x // rs)
                    ey = int((enemy.y - camera_y) * scale / rs)
                    er = max(6, int(80 * scale / rs))
                    if _in_view(ex, ey, er):
                        gradient = self._get_gradient(er, (255, 120, 30))
                        self._light_surface.blit(gradient, (ex - er, ey - er),
                                                  special_flags=pygame.BLEND_RGBA_ADD)
                # Boss自带微光（受画质控制）
                elif getattr(enemy, 'is_boss', False) and getattr(self, 'boss_lights_enabled', True):
                    ex = int((enemy.x - camera_x) * scale / rs) - (viewport_x // rs)
                    ey = int((enemy.y - camera_y) * scale / rs)
                    er = max(6, int(120 * scale / rs))
                    if _in_view(ex, ey, er):
                        gradient = self._get_gradient(er, (180, 50, 200))
                        self._light_surface.blit(gradient, (ex - er, ey - er),
                                                  special_flags=pygame.BLEND_RGBA_ADD)

        # 3. 投射物尾迹光（受画质控制；屏幕外裁剪）
        if projectiles and getattr(self, 'projectile_lights_enabled', True):
            # v2.9.14：弹幕时不为每一颗子弹都生成径向渐变 + BLEND_RGBA_ADD
            for proj in projectiles[:24]:
                if not getattr(proj, 'alive', True):
                    continue
                proj_x = int((proj.x - camera_x) * scale / rs) - (viewport_x // rs)
                proj_y = int((proj.y - camera_y) * scale / rs)
                color = getattr(proj, 'color', (255, 255, 200))
                pr = max(4, int(40 * scale / rs))
                if _in_view(proj_x, proj_y, pr):
                    gradient = self._get_gradient(pr, color[:3])
                    self._light_surface.blit(gradient, (proj_x - pr, proj_y - pr),
                                              special_flags=pygame.BLEND_RGBA_ADD)

        # 4. 动态光源（爆炸、技能特效等；屏幕外裁剪）
        for light in self.lights[:20]:
            if not light.alive:
                continue
            lx = int((light.x - camera_x) * scale / rs) - (viewport_x // rs)
            ly = int((light.y - camera_y) * scale / rs)
            # 性能模式下禁用闪烁
            if not getattr(self, 'flicker_enabled', True):
                light.flicker = False
            eff_r = max(4, int(light.get_effective_radius() * scale / rs))
            if not _in_view(lx, ly, eff_r):
                continue
            alpha = light.get_alpha()
            gradient = self._get_gradient(eff_r, light.color[:3])
            # 调整alpha
            if alpha < 255:
                gradient.set_alpha(alpha)
            self._light_surface.blit(gradient, (lx - eff_r, ly - eff_r),
                                      special_flags=pygame.BLEND_RGBA_ADD)

        # 5. 构建黑暗层：全屏黑暗 - 光源区域 = 最终黑暗（降采样表面）
        # v2.1.6：优先 GPU（OpenGL / OpenGL ES）合成——暗层挖洞 + 暗角 + 放大一步完成；
        # 任何失败立即永久回退 CPU 路径，保证功能不受影响
        if self._gl is not None and self._gl.available:
            try:
                _out = self._gl.composite(
                    self._light_surface, self.ambient_darkness,
                    getattr(self, 'vignette_enabled', False), vw, vh)
                if _out is not None:
                    screen.blit(_out, (0, 0))
                    return
            except Exception:
                self._gl = None  # 永久回退，避免每帧重试的开销

        # —— CPU 合成路径（GPU 不可用时的回退）——
        # v2.5.8：多人模式下降低黑暗度防止画面过黑（多人有多个光源但分屏视口更小）
        _darkness = self.ambient_darkness
        if is_multiplayer:
            _darkness = max(40, int(_darkness * 0.55))  # 多人模式减少约45%黑暗
        self._dark_surface.fill((0, 0, 0, _darkness))
        # 用光源表面"挖洞"（从黑暗中减去光）
        self._dark_surface.blit(self._light_surface, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)

        # 6. 暗角效果（vignette，降采样表面绘制后随整体缩放）
        if getattr(self, 'vignette_enabled', False):
            dlw, dlh = self._dark_surface.get_size()
            # v2.21.0：暗角只算一次（尺寸变化才重建），不再每帧新建整屏 Surface
            _vc = getattr(self, "_vig_cache", None)
            if _vc is None:
                _vc = self._vig_cache = _sc.cdict("light_vig")
            vignette_surf = _vc.get((dlw, dlh))
            if vignette_surf is None:
                vignette_surf = pygame.Surface((dlw, dlh), pygame.SRCALPHA)
                v_steps = 8
                for i in range(v_steps, 0, -1):
                    t = i / v_steps
                    margin = int(min(dlw, dlh) * 0.12 * t)
                    alpha = int(50 * (1 - t) ** 1.5)
                    if margin > 0 and alpha > 0:
                        pygame.draw.rect(vignette_surf, (0, 0, 0, alpha),
                                         (margin//2, margin//2, dlw - margin, dlh - margin),
                                         border_radius=20)
                _vc[(dlw, dlh)] = vignette_surf
            self._dark_surface.blit(vignette_surf, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)

        # 7. 应用到屏幕（降采样表面放大后做 alpha 混合）
        # 关键：不能把带 per-pixel alpha 的暗层直接 smoothscale 进「无 alpha 的
        # 显示表面」(dest=screen)。那样 alpha 会被丢弃，暗层 RGB 又恒为 0，
        # 结果整屏被不透明黑色覆盖（质量档黑屏，手机无 moderngl 走 CPU 必现）。
        # 正确做法：缩放到一张 SRCALPHA 目标，再 screen.blit 由其 alpha 混合。
        if rs == 1:
            screen.blit(self._dark_surface, (0, 0))
        else:
            try:
                up = getattr(self, "_up_surface", None)
                if up is None or up.get_size() != (vw, vh):
                    up = pygame.Surface((vw, vh), pygame.SRCALPHA)
                    self._up_surface = up
                if getattr(self, "_upscale_smooth", True):
                    pygame.transform.smoothscale(self._dark_surface, (vw, vh), up)
                else:
                    pygame.transform.scale(self._dark_surface, (vw, vh), up)
                screen.blit(up, (0, 0))
            except Exception:
                # 兜底：缩放到「新建」表面（不指定 dest）再 alpha blit，绝不直接写屏
                try:
                    scaled = pygame.transform.smoothscale(self._dark_surface, (vw, vh))
                    screen.blit(scaled, (0, 0))
                except Exception:
                    screen.blit(self._dark_surface, (0, 0))



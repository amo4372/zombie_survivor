import random
import math
import pygame

class Camera:
    def __init__(self, width, height):
        self.x = 0
        self.y = 0
        self.width = width
        self.height = height
        self.shake_x = 0
        self.shake_y = 0
        self.shake_duration = 0
        self.shake_intensity = 0
        self.shake_enabled = True
        # v2.9.18：视野扩展统一用 zoom（缩放），不再做镜头位移。
        # 旧的镜头平移方案会让 HUD 与世界坐标脱节，已移除。
        self.zoom = 1.0
        self._zoom_base = 1.0

    def reset_zoom(self):
        """v2.9.19 开局/结算时强制复位视野"""
        self.zoom = 1.0
        self._zoom_base = 1.0

    def shake(self, intensity=5, duration=0.3):
        if not self.shake_enabled:
            return
        # v2.12.1：瞄准时降低后坐力镜头位移（默认 1.0，不影响键鼠手感）
        _m = float(getattr(self, "aim_shake_mult", 1.0) or 1.0)
        self.shake_intensity = intensity * max(0.0, min(1.0, _m))
        self.shake_duration = duration

    def follow(self, target_x, target_y, dt, smooth=0.1, bounds=None):
        target_cam_x = target_x - self.width // 2
        target_cam_y = target_y - self.height // 2
        # v2.5.0 摄像机钳制到地图界内（边界明显化：玩家到墙边时镜头停住露出边界墙）
        if bounds:
            try:
                _lo, _hi = bounds
                target_cam_x = max(_lo - self.width, min(_hi - self.width, target_cam_x))
                target_cam_y = max(_lo - self.height, min(_hi - self.height, target_cam_y))
            except Exception:
                pass
        self.x += (target_cam_x - self.x) * smooth
        self.y += (target_cam_y - self.y) * smooth

        if self.shake_duration > 0:
            self.shake_x = random.uniform(-self.shake_intensity, self.shake_intensity)
            self.shake_y = random.uniform(-self.shake_intensity, self.shake_intensity)
            self.shake_duration -= dt
            self.shake_intensity *= 0.9
        else:
            self.shake_x = 0
            self.shake_y = 0

    def shake(self, intensity=5, duration=0.3):
        _m = float(getattr(self, "aim_shake_mult", 1.0) or 1.0)
        self.shake_intensity = intensity * max(0.0, min(1.0, _m))
        self.shake_duration = duration

    def apply(self, x, y):
        return x - self.x + self.shake_x, y - self.y + self.shake_y


# -*- coding: utf-8 -*-
"""v2.19.3 出生点校验（SpawnMixin）

用户反馈：出生点偶尔刷到圈外、刷到地图角落。成因是三处各写一遍的
「坐标 = 中心 + 半径 × 三角函数」：

* 玩家默认出生在有限地图的**左下角** (400, map_size-400)，角落是生硬锚点；
* 感染者在玩家周围 400~700 环上刷，环点常常正好落在墙里 / 房间内 / 图外；
* Boss 召唤与公约小队在 80~640 半径上刷，同样不检查地形。

这里统一成一套校验：先夹进地图与毒圈，再推离障碍物（可选避开草丛），
最后校验与参照点的距离，避免"安全位置"被推得贴脸。
"""

import math
import random


class SpawnMixin:

    SPAWN_MARGIN = 96.0        # 距地图边界的默认留白
    SPAWN_PUSH_MAX = 260.0     # 螺旋推离障碍物的最大搜索半径

    # ==================== 基础校验 ====================
    def _spawn_in_pvp_zone(self, x, y, pad=60.0):
        """把坐标夹进 PvP 毒圈（圈没用或被关掉时原样返回）。"""
        try:
            z = getattr(self, "pvp_zone", None)
            if not z or not getattr(self.config, "pvp_enabled", False):
                return x, y
            _cx, _cy = float(z.get("cx", 0.0)), float(z.get("cy", 0.0))
            _r = max(0.0, float(z.get("r", 0.0)) - float(pad))
            _dx, _dy = x - _cx, y - _cy
            _d = math.hypot(_dx, _dy)
            if _d <= _r or _d <= 1e-6:
                return x, y
            _k = _r / _d
            return _cx + _dx * _k, _cy + _dy * _k
        except Exception:
            return x, y

    def _spawn_avoid_bush(self, x, y, pad=0.0):
        """把坐标从草丛里挪出来（玩家出生不该一睁眼就蹲草）。"""
        try:
            _b = self.world.bush_at(x, y, pad)
            if not _b:
                return x, y
            _ang = math.atan2(y - _b["y"], x - _b["x"])
            if abs(x - _b["x"]) < 1e-6 and abs(y - _b["y"]) < 1e-6:
                _ang = random.uniform(0, math.pi * 2)
            _rr = float(_b["r"]) + float(pad) + 34.0
            return _b["x"] + math.cos(_ang) * _rr, _b["y"] + math.sin(_ang) * _rr
        except Exception:
            return x, y

    def _spawn_ok(self, x, y, size, avoid_bush=False):
        try:
            if not self.world.is_position_safe(x, y, size):
                return False
            if avoid_bush and self.world.bush_at(x, y, size * 0.5):
                return False
            return True
        except Exception:
            return True

    def safe_spawn_point(self, x, y, size=26.0, avoid_bush=False,
                         max_search=None, tries=10, zone_pad=60.0):
        """返回一个「站得住、在圈内、不刷墙里」的出生点。

        顺序：夹地图 → 夹毒圈 → 推离障碍 → 可选避开草丛；每一步之后都复核，
        一轮不成就换角度重试。兜底也是「安全 + 不进草」，绝不返回墙角原点。
        """
        _ms = float(getattr(getattr(self, "world", None), "map_size", 12000.0) or 12000.0)
        _msr = min(float(max_search or self.SPAWN_PUSH_MAX), _ms * 0.5)
        _x, _y = float(x), float(y)
        for _i in range(max(1, int(tries))):
            _x, _y = self._spawn_in_pvp_zone(_x, _y, zone_pad)
            try:
                _x, _y = self.world.clamp_position(_x, _y, self.SPAWN_MARGIN)
            except Exception:
                _x = max(self.SPAWN_MARGIN, min(_ms - self.SPAWN_MARGIN, _x))
                _y = max(self.SPAWN_MARGIN, min(_ms - self.SPAWN_MARGIN, _y))
            for _k in range(4):
                if avoid_bush:
                    _bx, _by = self._spawn_avoid_bush(_x, _y, size * 0.5)
                    if (_bx, _by) != (_x, _y):
                        _x, _y = _bx, _by
                        continue
                if not self._spawn_ok(_x, _y, size, False):
                    try:
                        _x, _y = self.world.find_safe_position(_x, _y, size, _msr)
                    except Exception:
                        pass
                    if not self._spawn_ok(_x, _y, size, False):
                        break
                if self._spawn_ok(_x, _y, size, avoid_bush):
                    return _x, _y
                break
            _ang = random.uniform(0, math.pi * 2)
            _rad = min(_msr, 90.0 + 60.0 * _i)
            _x += math.cos(_ang) * _rad
            _y += math.sin(_ang) * _rad
        # 兜底：地图中心 / 毒圈中心附近的空地
        _cx, _cy = _ms * 0.5, _ms * 0.5
        try:
            _z = getattr(self, "pvp_zone", None)
            if _z and getattr(self.config, "pvp_enabled", False):
                _cx, _cy = float(_z.get("cx", _cx)), float(_z.get("cy", _cy))
        except Exception:
            pass
        for _i in range(24):
            _ang = random.uniform(0, math.pi * 2)
            _rad = (math.pi * 2 / 24.0) * 0 + (60.0 + _i * 45.0)
            _tx = _cx + math.cos(_ang) * _rad
            _ty = _cy + math.sin(_ang) * _rad
            _tx, _ty = self._spawn_in_pvp_zone(_tx, _ty, zone_pad)
            if avoid_bush:
                _tx, _ty = self._spawn_avoid_bush(_tx, _ty, size * 0.5)
            if self._spawn_ok(_tx, _ty, size, False):
                return _tx, _ty
        try:
            return self.world.find_safe_position(_cx, _cy, size, _ms * 0.4)
        except Exception:
            return _cx, _cy

    def _revive_safe_position(self, x, y, size=18.0):
        """被救起 / 复活时的落点：**优先原地不动**，只在确实越界或卡墙时就近修正。

        与 ``safe_spawn_point`` 的关键区别：后者是"出生点摆放"，会做随机角度
        散布、螺旋推离，失败还兜底到地图/毒圈中心；复活时直接复用它，会把
        刚被救起的玩家瞬移到几十~几千像素外（用户反馈"救活后瞬移"）。

        本方法：
          1. 仅做地图边界夹取；
          2. PvP 毒圈只有在**真的在圈外**时才拉回圈边（用真实半径，不缩到 0.68）；
          3. 原地能站就原样返回（倒地位置通常就是队友救援点，不该移动）；
          4. 原地卡墙才在很小半径内找最近安全点；找不到就就近螺旋采样；
          5. 任何兜底都限定在倒地位置附近，绝不跳到地图中心。
        """
        try:
            _x, _y = float(x), float(y)
            _wx = getattr(self, "world", None)
            _size = max(12.0, float(size or 18.0))

            # 1) 地图边界
            if _wx is not None:
                try:
                    _x, _y = _wx.clamp_position(_x, _y, _size)
                except Exception:
                    _ms = float(getattr(_wx, "map_size", 12000.0) or 12000.0)
                    _x = max(60.0, min(_ms - 60.0, _x))
                    _y = max(60.0, min(_ms - 60.0, _y))
            else:
                _x = max(60.0, min(11940.0, _x))
                _y = max(60.0, min(11940.0, _y))

            # 2) PvP 毒圈：圈外才拉，且用真实半径（留 40px 边距）
            try:
                _z = getattr(self, "pvp_zone", None)
                if _z and getattr(getattr(self, "config", None), "pvp_enabled", False):
                    _cx = float(_z.get("cx", _x))
                    _cy = float(_z.get("cy", _y))
                    _r = max(120.0, float(_z.get("r", 0.0)) - 40.0)
                    _dx, _dy = _x - _cx, _y - _cy
                    _d = math.hypot(_dx, _dy)
                    if _d > _r and _d > 1e-6:
                        _k = _r / _d
                        _x, _y = _cx + _dx * _k, _cy + _dy * _k
            except Exception:
                pass

            if _wx is None:
                return _x, _y

            # 3) 原地安全 → 完全保留
            try:
                if _wx.is_position_safe(_x, _y, _size):
                    return _x, _y
            except Exception:
                return _x, _y

            # 4) 卡墙：小半径螺旋找最近安全点（find_safe_position 自身只搜到 150）
            for _rad in (24, 48, 80, 120, 160):
                try:
                    _nx, _ny = _wx.find_safe_position(_x, _y, _size, _rad)
                    if _wx.is_position_safe(_nx, _ny, _size):
                        return _nx, _ny
                except Exception:
                    continue

            # 5) 仍失败：在倒地位置附近做黄金角螺旋，绝不远跳
            for _i in range(1, 25):
                _ang = _i * 2.39996323
                _rr = 12.0 * _i
                _tx = _x + math.cos(_ang) * _rr
                _ty = _y + math.sin(_ang) * _rr
                try:
                    if _wx.is_position_safe(_tx, _ty, _size):
                        return _tx, _ty
                except Exception:
                    return _tx, _ty
            return _x, _y
        except Exception:
            try:
                return float(x), float(y)
            except Exception:
                return x, y

    # ==================== 环形刷怪点 ====================
    def spawn_ring_point(self, cx, cy, dmin, dmax, size=26.0,
                         avoid_bush=False, min_gap=0.0, tries=14):
        """在 (cx,cy) 的环带里取一个可用刷怪点。

        min_gap：与参照点的最小距离（防止"安全位置"把怪推到玩家脸上）。
        """
        _cx, _cy = float(cx), float(cy)
        _best = None
        _best_d = -1.0
        for _i in range(max(1, int(tries))):
            _ang = random.uniform(0, math.pi * 2)
            _dist = random.uniform(float(dmin), float(max(dmin, dmax)))
            _x = _cx + math.cos(_ang) * _dist
            _y = _cy + math.sin(_ang) * _dist
            _x, _y = self.safe_spawn_point(_x, _y, size=size,
                                           avoid_bush=avoid_bush, tries=1)
            _d = math.hypot(_x - _cx, _y - _cy)
            if min_gap and _d < float(min_gap):
                if _d > _best_d:
                    _best, _best_d = (_x, _y), _d
                continue
            return _x, _y
        if _best is not None:
            return _best
        return _cx + float(dmin), _cy

    # ==================== 玩家出生点 ====================
    def pick_player_spawn(self):
        """玩家出生点：地图中心附近的空地（不再钉在左下角）。"""
        _ms = float(getattr(getattr(self, "world", None), "map_size", 12000.0) or 12000.0)
        _cx = _cy = _ms * 0.5
        _z = getattr(self, "pvp_zone", None)
        if _z and getattr(self.config, "pvp_enabled", False):
            _cx = float(_z.get("cx", _cx))
            _cy = float(_z.get("cy", _cy))
        # 中心稍微偏一点，避免每次开局都站在同一块地砖上
        _ang = random.uniform(0, math.pi * 2)
        _rad = random.uniform(0.0, 260.0)
        return self.safe_spawn_point(_cx + math.cos(_ang) * _rad,
                                     _cy + math.sin(_ang) * _rad,
                                     size=40.0, avoid_bush=True, tries=12)

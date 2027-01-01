# -*- coding: utf-8 -*-
"""v2.22.0 本地多人通用层（LocalFourMixin）

把「同屏双人」升级成「同屏 1-4 人」，并收敛三件此前互相耦合的事情：

1) **槽位模型**：P1..P4 都有玩家实体 / 摄像机 / 控件集合 / 选中技能；
   槽位 → 实体、槽位 → 视口矩形、屏幕点 → 槽位 的换算统一在这里。
2) **每人额外按钮**：「乘坐」（靠近同阵营载具才亮）与「取消」（长按预瞄中才亮），
   键控也走同一套入口（keybind: board / cancel）。
3) **P2 逻辑复用**：P3/P4 的每帧更新不复制一遍 `_update_player2`，而是把
   `p2_*` 那一整套状态临时换到目标槽位后直接调用同一份实现（别名交换），
   这样 P2 后续任何修复都会自动作用于 P3/P4。

设计约束：
* 不改 `_update_player2` 内部结构（它已经被多轮修复打磨过），只在外部换别名；
* 2 人时布局/视口与 v2.21.0 完全一致（左右各半屏），3/4 人才切 2×2 网格；
* 控件坐标一律是**未缩放的全屏逻辑坐标**（与 `_setup_multiplayer_controls` 同口径）。
"""

import math
from contextlib import contextmanager

import pygame

from config import BASE_WIDTH, BASE_HEIGHT

MAX_LOCAL_PLAYERS = 4

_MISSING = object()


class LocalFourMixin:
    """同屏 1-4 人的槽位/控件/输入/更新驱动"""

    # ==================================================================
    # 1) 槽位基础
    # ==================================================================
    def slot_is_enabled(self, idx):
        """该槽位本局是否参战（P3/P4 可在多人配置页单独关掉）"""
        try:
            _d = getattr(self.config, "slot_enabled", None) or {}
            return bool(_d.get(str(int(idx)), True))
        except Exception:
            return True

    def enabled_slots(self):
        """本局参战的槽位号列表（按序）。2 人局至少含 1、2"""
        _n = max(2, min(4, int(getattr(self, "coop_player_count", 2) or 2)))
        _out = [i for i in range(1, _n + 1) if self.slot_is_enabled(i)]
        for _i in (1, 2):
            if _i not in _out and _i <= _n:
                _out.append(_i)
        return sorted(set(_out))

    def local_human_count(self):
        """本局真实人类玩家数（1-4）；非 same_screen 恒为 1"""
        # v2.22.5：HUD 布局编辑器可把"档位"临时切到 单机/2/3/4 人，
        # 不受当前对局人数限制（否则单人局永远改不了 P2-P4 的 HUD）
        try:
            _topo = int(getattr(self, "hud_edit_topology", 0) or 0)
            if _topo and getattr(self, "hud_edit_active", False):
                return max(1, min(MAX_LOCAL_PLAYERS, _topo))
        except Exception:
            pass
        try:
            if getattr(self, "multiplayer_mode", None) != "same_screen":
                return 1
        except Exception:
            return 1
        # v2.22.1：人数分配取「人类数」与「同屏坑位数」的较大值 ——
        # 少 2 人多 4 人都要正确摆视口/控件（1 人类 + 1 陪玩也算双人分屏）
        # v2.22.2：再按 slot_enabled 扣掉被禁用的槽位（P3/P4 可单独关）
        return max(1, min(MAX_LOCAL_PLAYERS, len(self.enabled_slots())))

    def player_of_slot(self, idx):
        if idx is None or idx < 1 or idx > MAX_LOCAL_PLAYERS:
            return None
        try:
            return getattr(self, "player" if idx == 1 else "player%d" % idx, None)
        except Exception:
            return None

    def camera_of_slot(self, idx):
        if idx is None or idx < 1 or idx > MAX_LOCAL_PLAYERS:
            return None
        try:
            return getattr(self, "camera" if idx == 1 else "camera%d" % idx, None)
        except Exception:
            return None

    def controls_of_slot(self, idx):
        """P1 的控件是 game 自身的属性（返回 None），P2..P4 是 dict"""
        if idx is None or idx == 1:
            return None
        if idx < 1 or idx > MAX_LOCAL_PLAYERS:
            return None
        try:
            return getattr(self, "p%d_controls" % idx, None)
        except Exception:
            return None

    def slot_of_player(self, player):
        if player is None:
            return 0
        for _i in range(1, MAX_LOCAL_PLAYERS + 1):
            if self.player_of_slot(_i) is player:
                return _i
        return 0

    _P1_CONTROL_ATTRS = {
        "joystick": "joystick",
        "aim": "aim_button",
        "skill_selector": "skill_selector",
        "skill_caster": "skill_caster",
        "throwable_switch": "throwable_switch_btn",
        "throwable_caster": "throwable_caster",
        "board": "board_btn",
        "cancel": "cancel_btn",
    }

    def control_of_slot(self, idx, key):
        """取某槽位的某个控件对象（P1 走属性表，P2..P4 走 dict）"""
        if idx is None:
            return None
        if idx == 1:
            _attr = self._P1_CONTROL_ATTRS.get(key)
            if _attr:
                return getattr(self, _attr, None)
            try:
                return (getattr(self, "touch_buttons", None) or {}).get(key)
            except Exception:
                return None
        _c = self.controls_of_slot(idx) or {}
        return _c.get(key)

    def slot_selected_skill(self, idx):
        """该槽位当前选中的主动技能（P1=selected_skill / P2=p2_selected_skill / P3-P4=状态包）"""
        if idx == 1:
            return getattr(self, "selected_skill", None)
        if idx == 2:
            return getattr(self, "p2_selected_skill", None)
        return self._slot_state_bag(idx).get("p2_selected_skill")

    def slot_selected_throwable(self, idx):
        if idx == 1:
            return getattr(self, "selected_throwable", "incendiary")
        if idx == 2:
            return getattr(self, "p2_selected_throwable", "incendiary")
        return self._slot_state_bag(idx).get("p2_selected_throwable", "incendiary")

    def _refresh_local_slot_state(self):
        """玩家实体就位后，为 2-4 号槽位选好默认主动技能

        v2.22.0：控件是在玩家创建之前装配的，那时 `_get_unlocked_skills_for`
        还拿不到技能树 → 各槽位 `p2_selected_skill` 全是 None，
        表现为"P2/P3/P4 按技能没反应"。开局收尾统一补一次。
        """
        try:
            from config import SkillType
            _def = getattr(self, "selected_skill", None) or SkillType.GRENADE
        except Exception:
            _def = None
        _n = max(2, min(MAX_LOCAL_PLAYERS, self.local_human_count()))
        for _i in range(2, _n + 1):
            _bag = self._slot_state_bag(_i)
            try:
                _sts = self._get_unlocked_skills_for(self.player_of_slot(_i)) or []
            except Exception:
                _sts = []
            _cur = _bag.get("p2_selected_skill")
            if _cur not in _sts:
                _bag["p2_selected_skill"] = (_sts[0] if _sts else _def)
            if _i == 2:
                try:
                    self.p2_selected_skill = _bag.get("p2_selected_skill")
                except Exception:
                    pass

    # ---------- v2.22.4：玩家自编辑的窗口布局（"摆积木"） ----------
    VIEW_LAYOUT_PRESETS = ("auto", "row", "grid", "top3", "col", "custom")

    def view_layout_key(self):
        try:
            _k = str(getattr(self.config, "view_layout", "auto") or "auto")
        except Exception:
            _k = "auto"
        return _k if _k in self.VIEW_LAYOUT_PRESETS else "auto"

    def view_slot_norm_rects(self, n=None):
        """归一化（0..1）的每槽位视口矩形表 {槽号: (x, y, w, h)}

        预设：
          auto  —— 2 人左右对半；3/4 人 2×2（与旧版完全一致）
          row   —— 全部并排（4 人一条横线，适合四个人站一排）
          grid  —— 两排两列
          top3  —— 上排 3 个、下排居中 1 个
          col   —— 全部竖排
          custom—— 用 config.view_slots 的自由坐标（缺的槽位回落到 auto）
        """
        _n = int(n if n is not None else self.local_human_count())
        _n = max(1, min(MAX_LOCAL_PLAYERS, _n))
        _key = self.view_layout_key()
        _out = {}
        if _key == "custom":
            _cust = {}
            try:
                _cust = getattr(self.config, "view_slots", None) or {}
            except Exception:
                _cust = {}
            for _i in range(1, _n + 1):
                _v = _cust.get(str(_i))
                if isinstance(_v, (list, tuple)) and len(_v) == 4:
                    _x, _y, _w, _h = (float(_v[0]), float(_v[1]), float(_v[2]), float(_v[3]))
                    _w = max(0.16, min(1.0, _w))
                    _h = max(0.16, min(1.0, _h))
                    _x = max(0.0, min(1.0 - _w, _x))
                    _y = max(0.0, min(1.0 - _h, _y))
                    _out[_i] = (_x, _y, _w, _h)
            for _i in range(1, _n + 1):
                if _i not in _out:
                    _out[_i] = self._view_norm_auto(_i, _n)
            return _out
        if _key == "auto":
            return {_i: self._view_norm_auto(_i, _n) for _i in range(1, _n + 1)}
        if _key == "row":
            # 一条横排：4 人时窗口会被拉宽（sync_local_viewports 里已保证最小宽度）
            _w = 1.0 / _n
            return {_i: ((_i - 1) * _w, 0.0, _w, 1.0) for _i in range(1, _n + 1)}
        if _key == "col":
            _h = 1.0 / _n
            return {_i: (0.0, (_i - 1) * _h, 1.0, _h) for _i in range(1, _n + 1)}
        if _key == "top3":
            if _n <= 3:
                _w = 1.0 / _n
                return {_i: ((_i - 1) * _w, 0.0, _w, 1.0) for _i in range(1, _n + 1)}
            _w = 1.0 / 3.0
            _out = {1: (0.0, 0.0, _w, 0.5),
                    2: (_w, 0.0, _w, 0.5),
                    3: (_w * 2, 0.0, _w, 0.5)}
            # 第 4 个：下排居中
            _out[4] = (_w, 0.5, _w, 0.5)
            return _out
        # grid（两排两列）
        _w, _h = 0.5, 0.5
        _out = {}
        for _i in range(1, _n + 1):
            if _n <= 2:
                _out[_i] = ((_i - 1) * 1.0, 0.0, 1.0, 1.0)
                continue
            _c = (_i - 1) % 2
            _r = (_i - 1) // 2
            _out[_i] = (_c * _w, _r * _h, _w, _h)
        return _out

    @staticmethod
    def _view_norm_auto(idx, n):
        """旧版默认布局的归一化版：2 人左右，3/4 人 2×2"""
        if n <= 1:
            return (0.0, 0.0, 1.0, 1.0)
        if n == 2:
            return (0.0, 0.0, 0.5, 1.0) if idx == 1 else (0.5, 0.0, 0.5, 1.0)
        _c = (int(idx) - 1) % 2
        _r = (int(idx) - 1) // 2
        return (_c * 0.5, _r * 0.5, 0.5, 0.5)

    def view_rotation_of(self, idx):
        """该槽位视口整体旋转角（0/90/180/270）：面对面摆机时让各自看到正立的画面"""
        try:
            _d = getattr(self.config, "view_rot", None) or {}
            return int(_d.get(str(int(idx)), 0)) % 360
        except Exception:
            return 0

    def player_view_rect(self, idx):
        """该槽位视口矩形，**scaled_width/scaled_height 物理像素坐标**（与触摸
        event.pos、mouse.pos 同空间）。需要 1280x720 逻辑坐标请用
        slot_view_rect_logical()。v2.22.6 修正：旧注释误写为"逻辑坐标"，
        导致 touch_in_slot/view_point_unrotate 又乘了一次 self.scale。"""
        sw = int(getattr(self, "scaled_width", 1280) or 1280)
        sh = int(getattr(self, "scaled_height", 720) or 720)
        n = self.local_human_count()
        if n <= 1:
            return (0, 0, sw, sh)
        try:
            _r = self.view_slot_norm_rects(n).get(int(idx))
        except Exception:
            _r = None
        if not _r:
            _r = self._view_norm_auto(int(idx), n)
        x = int(round(_r[0] * sw))
        y = int(round(_r[1] * sh))
        w = max(1, int(round(_r[2] * sw)))
        h = max(1, int(round(_r[3] * sh)))
        w = min(w, sw - x)
        h = min(h, sh - y)
        return (max(0, x), max(0, y), max(1, w), max(1, h))

    def slot_view_rect_logical(self, idx):
        """槽位视口，**逻辑坐标**（BASE_WIDTH x BASE_HEIGHT 体系）。

        触控控件的 base_x/base_y 全在 1280x720 逻辑空间里，而 `player_view_rect`
        返回的是缩放后的屏幕像素（例如 1024 宽窗口里 P1 是 0..512）。
        两者混用会让按钮被压到自己那一格的左半边，甚至压到别人屏幕上。
        """
        try:
            r = self.player_view_rect(idx)
            sw = int(getattr(self, "scaled_width", BASE_WIDTH) or BASE_WIDTH)
            sh = int(getattr(self, "scaled_height", BASE_HEIGHT) or BASE_HEIGHT)
            kx = float(BASE_WIDTH) / max(1.0, float(sw))
            ky = float(BASE_HEIGHT) / max(1.0, float(sh))
            return (r[0] * kx, r[1] * ky, r[2] * kx, r[3] * ky)
        except Exception:
            return (0, 0, BASE_WIDTH, BASE_HEIGHT)

    # ------------------------------------------------------------------
    # v2.22.11：HUD 归一化全屏布局（每人一套，与分屏拓扑解耦）
    #
    # 编辑器里每个玩家都按「完整 1280x720 全屏」摆放控件，存档只存归一化
    # 坐标 nx,ny（0..1）+ 用户缩放/透明度；运行时再由游戏映射进该玩家当前
    # 实际视口（2 人半屏 / 3-4 人象限 / 自定义窗口）。这样切 2/4 人拓扑、
    # 改窗口尺寸都不会让布局错位或"保存后重置"。已保存布局始终覆盖默认
    # （HUD 最高权威）。
    # ------------------------------------------------------------------
    CANON_HUD_W = 1280.0
    CANON_HUD_H = 720.0
    CANON_HUD_KEYS = ("joystick", "aim", "shoot", "pause", "sprint", "skill_selector",
                     "skill_caster", "throwable_switch", "throwable_caster", "board", "cancel")
    # v2.22.11：分屏时触控半径在等比 fit 基础上再整体放大一点（用户反馈按钮略小）。
    # 仅运行时分屏生效；HUD 编辑器全屏画布与单人全屏不乘，避免保存时把放大倍率写进存档。
    HUD_SPLIT_RADIUS_BOOST = 1.22
    # 每个键在 1280x720 全屏设计画布上的权威半径（与 _fullscreen_control_dict 保持一致）。
    # 归一化布局应用时先把 base_radius 重置为该值，避免 P3/P4 象限小半径再被 fit 二次缩小。
    CANON_HUD_RADII = {
        "joystick": 70, "aim": 68, "shoot": 52, "pause": 38, "sprint": 40,
        "skill_selector": 42, "skill_caster": 52, "throwable_switch": 42,
        "throwable_caster": 48, "board": 44, "cancel": 40,
    }

    def slot_canonical_rect_fit(self, idx, force_fullscreen=False):
        """返回 (逻辑视口矩形 R=(x,y,w,h), 等比适配系数 fit)。

        force_fullscreen=True 时按完整 1280x720 编辑画布计算（HUD 编辑器用）。
        """
        if force_fullscreen:
            return (0.0, 0.0, self.CANON_HUD_W, self.CANON_HUD_H), 1.0
        R = self.slot_view_rect_logical(idx)
        rw = max(1.0, float(R[2]))
        rh = max(1.0, float(R[3]))
        fit = min(rw / self.CANON_HUD_W, rh / self.CANON_HUD_H)
        return R, max(0.2, min(1.0, fit))

    def canonical_hud_to_runtime(self, idx, nx, ny, force_fullscreen=False):
        R, fit = self.slot_canonical_rect_fit(idx, force_fullscreen=force_fullscreen)
        bx = float(R[0]) + max(0.0, min(1.0, float(nx))) * float(R[2])
        by = float(R[1]) + max(0.0, min(1.0, float(ny))) * float(R[3])
        return bx, by, fit

    def apply_slot_canonical_layout(self, idx, force_fullscreen=False):
        """把该槽位的归一化全屏布局映射到当前视口并覆盖控件。无存档返回 False。"""
        try:
            lay = (getattr(self.config, "slot_hud_layouts", {}) or {}).get(str(idx))
        except Exception:
            lay = None
        if not isinstance(lay, dict) or not lay:
            return False
        R, fit = self.slot_canonical_rect_fit(idx, force_fullscreen=force_fullscreen)
        pad = 16
        for key, v in lay.items():
            ctrl = self.control_of_slot(idx, key)
            if ctrl is None or not isinstance(v, (list, tuple)) or len(v) < 2:
                continue
            try:
                nx = max(0.0, min(1.0, float(v[0])))
                ny = max(0.0, min(1.0, float(v[1])))
                bx, by, _ = self.canonical_hud_to_runtime(idx, nx, ny, force_fullscreen)
                ctrl.base_x = int(round(bx))
                ctrl.base_y = int(round(by))
                user_scale = float(v[2]) if len(v) >= 3 else 1.0
                user_scale = max(0.5, min(2.0, user_scale))
                # 运行时 size_scale = 用户缩放 × 视口适配系数；编辑器全屏 fit=1。
                # v2.22.11：① 先把半径基准统一回全屏设计值，杜绝 P3/P4 象限小半径
                #   被 fit 二次缩小；② 仅真实分屏（fit<1）额外放大一点便于触控。
                _is_split_runtime = (not force_fullscreen) and fit < 0.999
                _design_r = self.CANON_HUD_RADII.get(key)
                if _design_r:
                    try:
                        ctrl.base_radius = float(_design_r)
                    except Exception:
                        pass
                _radius_boost = self.HUD_SPLIT_RADIUS_BOOST if _is_split_runtime else 1.0
                ctrl.size_scale = max(0.25, min(2.5, user_scale * fit * _radius_boost))
                if len(v) >= 4:
                    ctrl.alpha = max(40, min(255, int(v[3])))
                try:
                    _rad = float(getattr(ctrl, "base_radius", 40) or 40) * float(
                        getattr(ctrl, "size_scale", 1.0) or 1.0)
                except Exception:
                    _rad = 40.0
                # 边缘钳制预留约 40% 半径，避免放大后圆钮贴边/出界
                _pad = pad + int(_rad * 0.4)
                _minx, _maxx = R[0] + _pad, R[0] + R[2] - _pad
                _miny, _maxy = R[1] + _pad, R[1] + R[3] - _pad
                if _maxx > _minx:
                    ctrl.base_x = int(max(_minx, min(_maxx, ctrl.base_x)))
                if _maxy > _miny:
                    ctrl.base_y = int(max(_miny, min(_maxy, ctrl.base_y)))
            except Exception:
                continue
        return True

    def slot_canonical_layout_from_controls(self, idx, fit=1.0):
        """把当前控件坐标（全屏编辑画布）归一化为可持久化字典。"""
        out = {}
        fit = max(0.05, float(fit or 1.0))
        for key in self.CANON_HUD_KEYS:
            ctrl = self.control_of_slot(idx, key)
            if ctrl is None or not hasattr(ctrl, "base_x"):
                continue
            try:
                nx = max(0.0, min(1.0, float(ctrl.base_x) / self.CANON_HUD_W))
                ny = max(0.0, min(1.0, float(ctrl.base_y) / self.CANON_HUD_H))
                ss = float(getattr(ctrl, "size_scale", 1.0) or 1.0)
                user_scale = max(0.5, min(2.0, ss / fit))
                alpha = int(getattr(ctrl, "alpha", 255) or 255)
                out[key] = [round(nx, 4), round(ny, 4), round(user_scale, 2), alpha]
            except Exception:
                continue
        return out

    def _hud_edit_enter_fullscreen(self, idx):
        """HUD 编辑器：把指定槽位的控件放到完整 1280x720 全屏画布（与分屏拓扑无关）。"""
        idx = int(idx)
        try:
            if idx >= 2:
                ctl = self.controls_of_slot(idx)
                if ctl is None:
                    ctl = {}
                    setattr(self, "p%d_controls" % idx, ctl)
                # 统一用完整 1280x720 全屏默认坐标（与 P1 同一套设计画布）
                full = self._fullscreen_control_dict()
                for _k, _c in full.items():
                    ctl[_k] = _c
            else:
                # P1：复用单机全屏默认控件构造，再由存档覆盖
                self._build_editor_single_controls()
            # 已保存的归一化布局在全屏画布上还原（fit=1）
            self.apply_slot_canonical_layout(idx, force_fullscreen=True)
            self.hud_edit_fullscreen = True
            self.hud_edit_slot = idx
        except Exception:
            self.hud_edit_fullscreen = False

    # ------------------------------------------------------------------
    # v2.22.5：视口旋转后的触控逆变换
    # 画面被整体转了 90/270/180，但触摸事件仍是"屏幕原始坐标"。
    # 这两步把屏幕点反算回该槽位未旋转的画面坐标，按钮侦测才会跟着转。
    # ------------------------------------------------------------------
    def view_point_unrotate(self, idx, pos):
        """屏幕物理像素点 → 该槽位未旋转画面坐标（同为物理像素）；无旋转原样返回。

        v2.22.6 修复：player_view_rect() 返回的已经是 scaled_width/scaled_height
        物理像素矩形，触摸 pos 也是物理像素（event.x*scaled_width）。旧实现又乘
        一次 self.scale，在安卓高分辨率（scale>1）上判定区被整体缩放偏移，
        P2/P3/P4 手指按下后立刻"滑出"槽位，摇杆被防卡死逻辑复位，表现为
        "摇杆很卡、突然划不动、手指停住就断触"。
        """
        try:
            _ang = int(self.view_rotation_of(idx)) % 360
            if _ang == 0:
                return (float(pos[0]), float(pos[1]))
            x0, y0, w, h = self.player_view_rect(idx)
            rw = max(1.0, float(w))
            rh = max(1.0, float(h))
            cx, cy = x0 + rw * 0.5, y0 + rh * 0.5
            _k = 1.0
            if _ang in (90, 270):
                # 渲染时是 fit 等比缩放 + 居中黑边，这里要除回去
                _k = min(rw / rh, rh / rw) or 1.0
            dx = (float(pos[0]) - cx) / _k
            dy = (float(pos[1]) - cy) / _k
            if _ang == 90:
                nx, ny = cx - dy, cy + dx
            elif _ang == 270:
                nx, ny = cx + dy, cy - dx
            else:  # 180
                nx, ny = cx - dx, cy - dy
            # 落在黑边/边界外的点夹回本格，避免"点了没反应"
            nx = min(max(nx, x0 + 1.0), x0 + w - 1.0)
            ny = min(max(ny, y0 + 1.0), y0 + h - 1.0)
            return (nx, ny)
        except Exception:
            return pos

    def transform_events_for(self, idx, events):
        """把一批原始（屏幕物理像素）触摸事件变换为某槽位的未旋转事件副本。

        旋转 0 时返回浅拷贝列表（不改原事件字典）；90/180/270 复制并改写 pos。
        每帧更新与升级选卡输入过滤共用，保证两处坐标空间一致。
        """
        try:
            if int(self.view_rotation_of(idx)) % 360 == 0:
                return list(events)
            _out = []
            for _e in events:
                _c = dict(_e)
                _p = _c.get("pos", None)
                if _p is not None:
                    _c["pos"] = self.view_point_unrotate(idx, _p)
                _out.append(_c)
            return _out
        except Exception:
            return list(events)

    def view_events_for(self, idx):
        """把本帧触摸事件表换成该槽位视角的副本（一帧内缓存，不做重复运算）"""
        _raw = getattr(self, "_touch_raw_events", None)
        if _raw is None:
            return self.touch_events
        if int(self.view_rotation_of(idx)) % 360 == 0:
            return _raw
        _cache = getattr(self, "_touch_view_cache", None)
        if not isinstance(_cache, dict):
            _cache = {}
            self._touch_view_cache = _cache
        _key = int(idx)
        _hit = _cache.get(_key)
        if _hit is not None:
            return _hit
        _out = self.transform_events_for(idx, _raw)
        _cache[_key] = _out
        return _out

    def touch_in_slot(self, idx, pos):
        """屏幕物理像素点是否属于该槽位操作区（pos 与 player_view_rect 同空间）"""
        try:
            x0, y0, w, h = self.player_view_rect(idx)
            x, y = float(pos[0]), float(pos[1])
            return (x0 <= x < (x0 + w)) and (y0 <= y < (y0 + h))
        except Exception:
            return False

    # ==================================================================
    # 2) 视口同步（摄像机宽高）
    # ==================================================================
    def sync_local_viewports(self):
        """按当前人数把各摄像机视口设成真实可视区域（2 人左右半屏 / 3-4 人 2×2）"""
        try:
            _s = max(0.01, float(self.scale or 1.0))
            _sw = float(getattr(self, "scaled_width", 1280) or 1280)
            _sh = float(getattr(self, "scaled_height", 720) or 720)
            _n = self.local_human_count()
            for _i in range(1, MAX_LOCAL_PLAYERS + 1):
                _cam = self.camera_of_slot(_i)
                _pl = self.player_of_slot(_i)
                if _cam is None or _pl is None:
                    continue
                _r = self.player_view_rect(_i)
                _cam.width = float(_r[2]) / _s
                _cam.height = float(_r[3]) / _s
            del _sw, _sh, _n
        except Exception:
            pass

    # ==================================================================
    # 3) 乘坐 / 取消
    # ==================================================================
    def _pvp_on(self):
        """PvP 开关（历史上多处写成 self.pvp_enabled，那个属性并不存在）"""
        return bool(getattr(getattr(self, "config", None), "pvp_enabled", False))

    def _board_candidate_for(self, player):
        """附近（<150px）可乘坐的同阵营载具；不可乘坐返回 None

        v2.22.0 修复：旧实现读 `self.pvp_enabled`（Game 上没有这个属性）→
        AttributeError 被 except 吞掉 → 永远返回 None → **多人模式根本坐不上载具**。
        现在统一读 config，并且合作模式（非 PvP）里谁的车都能坐（同阵营判定照旧）。
        """
        try:
            if player is None:
                return None
            if getattr(player, "vehicle", None) is not None:
                return None
            if getattr(player, "riding_vehicle", None) is not None:
                return None
            _pvp = self._pvp_on()
            _pteam = int(getattr(player, "team_id", 0) or 0)
            _best = None
            _bd = 1e9
            # v2.22.10：司机下车后停放的中立空载具，单机/联机都能靠近重新驾驶。
            for _pv in list(getattr(self, "parked_vehicles", None) or []):
                if _pv is None or not getattr(_pv, "alive", False):
                    continue
                if not getattr(_pv, "parked", False):
                    continue
                _d = math.hypot(_pv.x - player.x, _pv.y - player.y)
                if _d < 150.0 and _d < _bd:
                    _bd, _best = _d, _pv
            # 其他玩家正在驾驶的载具 → 当乘客（仅多人模式；单机没有其他玩家）
            if self.is_multiplayer_active():
                for _other in self._alive_players():
                    if _other is None or _other is player:
                        continue
                    _v = getattr(_other, "vehicle", None)
                    if _v is None or not getattr(_v, "alive", False):
                        continue
                    if getattr(_v, "owner", None) is player:
                        continue
                    _vteam = getattr(_v, "owner_team", None)
                    if _vteam is None:
                        _vteam = int(getattr(_other, "team_id", 0) or 0)
                    if _pvp and int(_vteam or 0) != _pteam:
                        continue
                    _cap = int(getattr(_v, "max_passengers", 3) or 3)
                    if len(getattr(_v, "passengers", []) or []) >= _cap:
                        continue
                    _d = math.hypot(_v.x - player.x, _v.y - player.y)
                    if _d < 150.0 and _d < _bd:
                        _bd, _best = _d, _v
            return _best
        except Exception:
            return None

    def _try_board(self, player):
        """点「乘坐」：司机→下车停放；乘客→下车；附近停放车/他人载具→上车。"""
        if player is None:
            return False
        # 司机：下车并把车停为中立空载具
        if getattr(player, "vehicle", None) is not None:
            return bool(self._exit_vehicle(player))
        # 乘客：下车
        if getattr(player, "riding_vehicle", None) is not None:
            self._exit_vehicle(player)
            return True
        _veh = self._board_candidate_for(player)
        if _veh is None:
            try:
                self.floating_texts.append(type(self.floating_texts[0])(
                    player.x, player.y - 46, "附近没有可乘坐的载具",
                    color=(170, 170, 170), lifetime=1.0)) if self.floating_texts else None
            except Exception:
                pass
            return False
        # 停放的中立车：重新驾驶（司机）；他人正在驾驶的车：当乘客
        if getattr(_veh, "parked", False):
            return bool(self._drive_parked_vehicle(player, _veh))
        return bool(self._board_vehicle(player, _veh))

    def _cancel_aim_for(self, player):
        """取消该玩家正在进行的长按预瞄（技能 / 投掷），不释放"""
        _slot = self.slot_of_player(player)
        if _slot <= 0:
            return False
        _cancelled = False
        for _key in ("skill_caster", "throwable_caster"):
            _c = self.control_of_slot(_slot, _key)
            if _c is None:
                continue
            if getattr(_c, "pressed", False) or getattr(_c, "is_aiming", False):
                try:
                    _c.cancel()
                    _cancelled = True
                except Exception:
                    _c.pressed = False
                    _c.is_aiming = False
                    _c.touch_id = None
        # P1/P2 的键控瞄准标记一并清掉（否则松键那一帧仍会按"预瞄释放"施放）
        try:
            if _slot == 1:
                self.g_aim_started = False
                self.q_aim_started = False
            else:
                self._p2_cast_aimed = False
                self.u_aim_started = False
                self.key_u_held = False
        except Exception:
            pass
        if _cancelled:
            try:
                from effects import FloatingText
                self.floating_texts.append(FloatingText(
                    player.x, player.y - 46, "已取消", color=(210, 210, 210), lifetime=0.8))
            except Exception:
                pass
        return _cancelled

    def _handle_slot_action_buttons(self, idx, tev):
        """乘坐 / 取消：触控事件分发 + 单击响应（每个槽位各一套）"""
        try:
            _pl = self.player_of_slot(idx)
            if _pl is None:
                return False
            _hit = False
            _b = self.control_of_slot(idx, "board")
            if _b is not None:
                _b.handle_touch(tev, self.scale)
                if getattr(_b, "just_released", False):
                    if self._board_candidate_for(_pl) is not None or \
                            getattr(_pl, "riding_vehicle", None) is not None or \
                            getattr(_pl, "vehicle", None) is not None:
                        self._try_board(_pl)
                        _hit = True
            _c = self.control_of_slot(idx, "cancel")
            if _c is not None:
                _c.handle_touch(tev, self.scale)
                if getattr(_c, "just_released", False):
                    _cancelled = self._cancel_aim_for(_pl)
                    _hit = _hit or _cancelled
            return _hit
        except Exception:
            return False

    def slot_has_board_target(self, idx):
        """该槽位此刻是否应该显示「乘坐」按钮"""
        _pl = self.player_of_slot(idx)
        if _pl is None or not getattr(_pl, "alive", True):
            return False
        # 司机 / 乘客：按钮变成「下车」
        if getattr(_pl, "vehicle", None) is not None:
            return True
        if getattr(_pl, "riding_vehicle", None) is not None:
            return True
        return self._board_candidate_for(_pl) is not None

    def slot_is_aiming(self, idx):
        """该槽位此刻是否应该显示「取消」按钮"""
        for _key in ("skill_caster", "throwable_caster"):
            _c = self.control_of_slot(idx, _key)
            if _c is not None and (getattr(_c, "pressed", False) or getattr(_c, "is_aiming", False)):
                return True
        return False

    def draw_slot_extra_buttons(self, screen, idx, font, scale=1.0):
        """画该槽位的「乘坐」「取消」：只在当前可用时出现，避免常态占屏

        * 乘坐：附近有可乘坐载具（或自己正在当乘客 → 变成下车）才显示
        * 取消：正在长按预瞄（技能/投掷）才显示
        """
        try:
            _b = self.control_of_slot(idx, "board")
            if _b is not None and self.slot_has_board_target(idx):
                _pl0 = self.player_of_slot(idx)
                _is_in = getattr(_pl0, "riding_vehicle", None) is not None or \
                    getattr(_pl0, "vehicle", None) is not None
                _lab = "下车" if _is_in else "乘坐"
                _prev = _b.label
                _b.label = _lab
                _b.draw(screen, font, scale)
                _b.label = _prev
            _c = self.control_of_slot(idx, "cancel")
            if _c is not None and self.slot_is_aiming(idx):
                _c.draw(screen, font, scale)
        except Exception:
            pass

    # ==================================================================
    # 4) 每槽位额外按钮（乘坐 / 取消）
    # ==================================================================
    # 2 人布局沿用 v2.21.0 的半屏坐标；3/4 人用 640×360 的象限规范布局
    _EXTRA_BTN_TMPL = {
        "board": ("乘坐", (60, 160, 120), 44),
        "cancel": ("取消", (170, 80, 80), 40),
    }

    def make_extra_buttons(self, idx, ox, oy, compress=False):
        """创建某槽位的乘坐/取消按钮（ox/oy 为该视口原点，逻辑坐标）"""
        from ui_pkg import TouchButton
        _w = 640 if not compress else 640
        if compress:
            # 右上角留白处（象限中心是玩家本体，绝不压在上面）
            _pos = {"board": (575, 90, 30), "cancel": (500, 45, 28)}
        else:
            _pos = {"board": (330, 470, 44), "cancel": (240, 470, 40)}
        _out = {}
        for _k, (_label, _col, _r) in self._EXTRA_BTN_TMPL.items():
            _x = ox + _pos[_k][0]
            _y = oy + _pos[_k][1]
            _rr = _pos[_k][2] if compress else _pos[_k][2]
            _out[_k] = TouchButton(_x, _y, _rr, _label, _col)
        del _w
        return _out

    # ==================================================================
    # 4.5) 控件自适应：把「640×360 规范布局」装进真实象限
    # ==================================================================
    def _fit_control(self, c, rect, base_w=640.0, base_h=360.0):
        """把单个控件按象限实际尺寸缩放（原点仍锚在象限左上角）"""
        try:
            if c is None:
                return c
            ox, oy, w, h = float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3])
            sx, sy = w / base_w, h / base_h
            if abs(sx - 1.0) < 1e-3 and abs(sy - 1.0) < 1e-3:
                return c
            _s = min(sx, sy)
            for _a, _f, _o in (("base_x", sx, ox), ("base_y", sy, oy)):
                if hasattr(c, _a):
                    setattr(c, _a, _o + (float(getattr(c, _a)) - _o) * _f)
            if hasattr(c, "knob_x"):
                c.knob_x = ox + (float(c.knob_x) - ox) * sx
            if hasattr(c, "knob_y"):
                c.knob_y = oy + (float(c.knob_y) - oy) * sy
            if hasattr(c, "base_radius"):
                c.base_radius = float(c.base_radius) * _s
            return c
        except Exception:
            return c

    def _clamp_control(self, c, rect, pad=8.0):
        """布局还原后把控件夹回象限内（换了窗口尺寸也不会跑到别人屏幕上）"""
        try:
            if c is None or not hasattr(c, "base_x"):
                return c
            _r = float(getattr(c, "base_radius", 20) or 20) + pad
            x0, y0, w, h = float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3])
            c.base_x = min(max(float(c.base_x), x0 + _r), x0 + w - _r)
            c.base_y = min(max(float(c.base_y), y0 + _r), y0 + h - _r)
            if hasattr(c, "knob_x"):
                c.knob_x = min(max(float(c.knob_x), x0), x0 + w)
                c.knob_y = min(max(float(c.knob_y), y0), y0 + h)
            return c
        except Exception:
            return c

    def fit_slot_controls(self, idx, rect):
        """把某槽位整套控件按象限尺寸缩放 + 夹紧"""
        try:
            c = self.controls_of_slot(idx)
            if c:
                for _v in c.values():
                    self._fit_control(_v, rect)
                    self._clamp_control(_v, rect)
                return
            # P1：控件挂在 Game 属性上
            for _c in self.p1_control_list():
                self._fit_control(_c, rect)
                self._clamp_control(_c, rect)
        except Exception:
            pass

    def p1_control_list(self):
        """P1 的全部控件（HUD 编辑器/自适应共用同一份清单）"""
        out = []
        for _a in ("joystick", "aim_button", "skill_selector", "skill_caster",
                   "throwable_switch_btn", "throwable_caster", "board_btn", "cancel_btn"):
            _v = getattr(self, _a, None)
            if _v is not None:
                out.append(_v)
        try:
            _tb = getattr(self, "touch_buttons", None) or {}
            for _k in ("shoot", "pause", "sprint"):
                if _tb.get(_k) is not None:
                    out.append(_tb[_k])
        except Exception:
            pass
        return out

    # ==================================================================
    # 5) 每帧更新（P2 别名交换驱动 P3/P4）
    # ==================================================================
    _SLOT_STATE_DEFAULTS = {
        "p2_selected_skill": None,
        "p2_selected_throwable": "incendiary",
        "p2_fire_held": False,
        "p2_input": None,
        "_p2_finger_ids": None,
        "_p2_shoot_latch": 0.0,
        "_p2_key_shoot_latch": 0.0,
        "_p2_cast_aimed": False,
        "_p2_cast_angle": 0.0,
        "_p2_cast_ratio": 1.0,
        "key_u_press_start": 0.0,
        "key_u_held": False,
        "u_aim_started": False,
    }

    def _slot_state_bag(self, idx):
        """某槽位的 P2 同构状态包（首次访问时按默认值/已解锁技能初始化）"""
        _bags = getattr(self, "_slot_state_bags", None)
        if _bags is None:
            _bags = {}
            object.__setattr__(self, "_slot_state_bags", _bags)
        _bag = _bags.get(idx)
        if _bag is None:
            _bag = {}
            for _k, _v in self._SLOT_STATE_DEFAULTS.items():
                _bag[_k] = set() if _k == "_p2_finger_ids" else _v
            try:
                _sts = self._get_unlocked_skills_for(self.player_of_slot(idx)) or []
                _bag["p2_selected_skill"] = _sts[0] if _sts else None
            except Exception:
                _bag["p2_selected_skill"] = None
            _bags[idx] = _bag
        return _bag

    @contextmanager
    def _slot_alias(self, idx):
        """把 P2 那一整套状态/实体/摄像机/控件临时换成 idx 槽位的，退出时原样还回"""
        if idx == 2:
            yield
            return
        _pl = self.player_of_slot(idx)
        _cam = self.camera_of_slot(idx)
        _ctl = self.controls_of_slot(idx)
        _d = self.__dict__
        _bag = self._slot_state_bag(idx)
        _saved = {}
        for _k in ("player2", "camera2", "p2_controls"):
            _saved[_k] = _d.get(_k, _MISSING)
        for _k in self._SLOT_STATE_DEFAULTS:
            _saved[_k] = _d.get(_k, _MISSING)
            _v = _bag.get(_k, _MISSING)
            if _v is _MISSING:
                _d.pop(_k, None)
            else:
                _d[_k] = _v
        self.player2 = _pl
        self.camera2 = _cam
        self.p2_controls = _ctl
        try:
            yield
        finally:
            for _k in self._SLOT_STATE_DEFAULTS:
                _v = _d.get(_k, _MISSING)
                if _v is _MISSING:
                    _bag.pop(_k, None)
                else:
                    _bag[_k] = _v
                _old = _saved.get(_k, _MISSING)
                if _old is _MISSING:
                    _d.pop(_k, None)
                else:
                    _d[_k] = _old
            for _k in ("player2", "camera2", "p2_controls"):
                _old = _saved.get(_k, _MISSING)
                if _old is _MISSING:
                    _d.pop(_k, None)
                else:
                    _d[_k] = _old

    def _update_local_slot(self, idx, dt):
        """同屏槽位每帧更新：镜头跟随（含巡航弹接管）+ 复用 _update_player2"""
        _pl = self.player_of_slot(idx)
        _cam = self.camera_of_slot(idx)
        if _pl is None or _cam is None:
            return
        _bounds = getattr(getattr(self, "world", None), "bounds", None)
        try:
            _gr = self.missile_of(_pl)
        except Exception:
            _gr = None
        if _gr:
            _cam.follow(_gr["x"], _gr["y"], dt, bounds=_bounds)
        else:
            _cam.follow(_pl.x, _pl.y, dt, bounds=_bounds)
        if getattr(_pl, "upgrade_paused", False):
            return
        if not getattr(_pl, "alive", True):
            # v2.22.8：倒地（爬行/濒死）仍需处理摇杆触摸与爬行，不能提前 return，
            # 否则抬手事件丢失导致 P3/P4 摇杆卡死；真正阵亡则清空该槽控件。
            if getattr(_pl, "downed", False) and not getattr(_pl, "permanently_dead", False):
                pass
            else:
                try:
                    self._reset_touch_state_for(
                        self.tag_of(_pl) if hasattr(self, "tag_of") else ("P%d" % idx))
                except Exception:
                    pass
                return
        # v2.22.5：本槽位画面若被旋转，先用逆变换后的触摸事件再分发给控件
        _prev_tev = self.touch_events
        self.touch_events = self.view_events_for(idx)
        try:
            if idx == 2:
                self._update_player2(dt)
            else:
                _prev_kb = getattr(self, "_no_slot_keyboard", False)
                self._no_slot_keyboard = True   # P3/P4 不做键控（4 人共用一个键盘没法玩）
                try:
                    with self._slot_alias(idx):
                        self._update_player2(dt)
                finally:
                    self._no_slot_keyboard = _prev_kb
        finally:
            self.touch_events = _prev_tev

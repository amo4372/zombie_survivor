# -*- coding: utf-8 -*-
"""v2.8.0 全局回放系统的游戏侧集成（ReplayMixin）

录制：开局即启动，按 20Hz 采样世界快照，环形缓冲保留最近 120 秒。
     任何时刻都能"把刚刚发生的事"存成 .zsr（尤其是死亡瞬间）。
播放：进入 GameState.REPLAY，用自由摄像机重新观察当时的战况，
     叠加显示时间轴与相关数据（血量/敌人数/击杀/事件流水）。
"""

import math
import os
import time

from replay import ReplayRecorder, load_replay, ReplayData, FreeCamera

REPLAY_DIR = "replays"


def _to_byte(v):
    try:
        return max(0, min(255, int(v)))
    except Exception:
        return 255


def _enemy_flag(e, bit):
    """敌人帧标志位读取（兼容 v1/v2 布局，类型安全）"""
    try:
        _n = len(e)
        _idx = 8 if _n >= 9 else 6      # v2: 下标8；v1: 下标6
        return bool(int(e[_idx]) & bit)
    except Exception:
        return False


def _player_flag(p, bit):
    """玩家帧标志位读取（兼容 v1/v2 布局，类型安全）"""
    try:
        _n = len(p)
        _idx = 5 if _n >= 6 else 4      # v2: 下标5；v1: 下标4
        return bool(int(p[_idx]) & bit)
    except Exception:
        return False


class ReplayMixin:
    """回放录制 / 保存 / 播放"""

    # ==================================================================
    # 录制
    # ==================================================================
    def _replay_init(self):
        """初始化（在 start_game 里调用）"""
        self.replay_recorder = ReplayRecorder()
        self.replay_data = None
        self.replay_cam = None
        self.replay_playing = True
        self.replay_last_saved = None
        self.replay_ui_drag = None
        self.replay_zoom_step = 1.0

    def _replay_dir(self):
        _d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), REPLAY_DIR)
        try:
            os.makedirs(_d, exist_ok=True)
        except Exception:
            pass
        return _d

    def start_replay_recording(self):
        """开局启动录制"""
        try:
            _meta = {
                "mode": str(getattr(getattr(self, 'config', None), 'game_mode', '')),
                "map": str(getattr(self, 'current_map', '')),
                "difficulty": str(getattr(getattr(self, 'config', None), 'difficulty', '')),
                "multiplayer": bool(self.is_multiplayer_active()) if hasattr(self, 'is_multiplayer_active') else False,
            }
            self.replay_recorder.start(_meta)
        except Exception:
            pass

    def _replay_tick(self, dt):
        """每逻辑帧采样（由 _update_playing 调用）"""
        try:
            if getattr(self, 'replay_recorder', None) is None or not self.replay_recorder.recording:
                return
            self.replay_recorder.tick(dt, self.registered_players(),
                                      getattr(self, 'enemies', []),
                                      extra=self._replay_frame_extra())
        except Exception:
            pass

    def _replay_frame_extra(self):
        """v2.9.17：采集本帧的"画面层"数据，让回放还原子弹/技能特效/区域。

        只存轻量数值（坐标/颜色索引/尺寸），不存 pygame 对象，序列化后
        由 zlib 压缩。数量设上限，避免 30Hz 下文件膨胀。
        """
        _ex = {"bullets": [], "fx": [], "zones": []}
        try:
            for _p in (getattr(self, 'projectiles', []) or [])[:90]:
                if not getattr(_p, 'alive', True):
                    continue
                _c = getattr(_p, 'color', (255, 220, 140)) or (255, 220, 140)
                try:
                    _col = [_to_byte(v) for v in tuple(_c)[:3]]
                except Exception:
                    _col = [255, 220, 140]
                # v2.9.43：激光要存**真实终点**。旧版回放里按 laser_angle 硬
                # 拉 320px 假长度，轨道炮看起来像一根短棍。现在存
                # laser_end_x/y，回放按真实长度画三层光束。
                _end_x = getattr(_p, 'laser_end_x', None)
                _end_y = getattr(_p, 'laser_end_y', None)
                if _end_x is None or _end_y is None:
                    _ang0 = float(getattr(_p, 'laser_angle', 0) or 0)
                    _end_x = float(getattr(_p, 'x', 0)) + math.cos(_ang0) * 320.0
                    _end_y = float(getattr(_p, 'y', 0)) + math.sin(_ang0) * 320.0
                _ex["bullets"].append([
                    round(float(getattr(_p, 'x', 0)), 1), round(float(getattr(_p, 'y', 0)), 1),
                    round(float(getattr(_p, 'vx', 0)), 1), round(float(getattr(_p, 'vy', 0)), 1),
                    _col, round(float(getattr(_p, 'size', 4) or 4), 1),
                    1 if getattr(_p, 'is_laser', False) else 0,
                    round(float(getattr(_p, 'laser_angle', 0) or 0), 3),
                    int(getattr(_p, 'laser_width', 0) or 0),
                    round(float(_end_x), 1), round(float(_end_y), 1)])
        except Exception:
            pass
        # v2.9.43：导弹 / 钩爪 / 载具 / 防爆套装 —— 旧回放完全没有这些图层，
        # 看录像时会觉得"技能像没生效"。这里只存轻量数值。
        _ex["missiles"] = []
        try:
            for _m in (getattr(self, 'missiles', []) or [])[:10]:
                _ex["missiles"].append([
                    round(float(_m.get('x', 0)), 1), round(float(_m.get('y', 0)), 1),
                    round(float(_m.get('tx', 0)), 1), round(float(_m.get('ty', 0)), 1),
                    1 if float(_m.get('delay', 0) or 0) <= 0 else 0,
                    1 if _m.get('is_nuke') else 0,
                    round(float(_m.get('impact_r', 0) or 0), 1)])
        except Exception:
            pass
        _ex["rigs"] = []
        try:
            for _i0, _pp in enumerate(self.registered_players()):
                if _pp is None:
                    continue
                _tag = 1 if getattr(_pp, 'team_id', 0) else 0
                if getattr(_pp, 'grapple_active', False):
                    _hp2 = getattr(_pp, 'grapple_head_pos', None) or (_pp.x, _pp.y)
                    _ex["rigs"].append([0, _i0, _tag,
                                        round(float(_hp2[0]), 1), round(float(_hp2[1]), 1),
                                        str(getattr(_pp, 'grapple_state', '') or '')])
                _veh = getattr(_pp, 'vehicle', None) or getattr(_pp, 'riding_vehicle', None)
                if _veh is not None:
                    _ex["rigs"].append([1, _i0, _tag,
                                        round(float(getattr(_veh, 'x', 0)), 1),
                                        round(float(getattr(_veh, 'y', 0)), 1),
                                        round(float(getattr(_veh, 'angle', 0) or 0), 1),
                                        round(float(getattr(_veh, 'hp', 0) or 0), 1),
                                        round(float(getattr(_veh, 'max_hp', 0) or 0), 1),
                                        round(float(getattr(_veh, 'size', 26) or 26), 1),
                                        round(float(getattr(_pp, 'x', 0)), 1),
                                        round(float(getattr(_pp, 'y', 0)), 1)])
                elif (lambda _g: bool(_g is not None and getattr(_g, 'equipped', False)))(getattr(_pp, 'riot_gear', None)):
                    _rg = getattr(_pp, 'riot_gear', None)
                    _facing = float(getattr(_pp, 'facing_angle', 0) or 0)
                    _brk = bool(getattr(_rg, 'shield_broken', False))
                    _whp = float(getattr(_rg, 'viewing_window_hp', 0) or 0)
                    _ex["rigs"].append([2, _i0, _tag,
                                        round(float(getattr(_pp, 'x', 0)), 1),
                                        round(float(getattr(_pp, 'y', 0)), 1),
                                        round(_facing, 1), 1 if _brk else 0,
                                        round(_whp, 1)])
        except Exception:
            pass
        try:
            for _zn in ('fire_zones', 'smoke_zones', 'frost_zones', 'poison_zones', 'radiation_zones'):
                for _z in (getattr(self, _zn, []) or [])[:12]:
                    if not isinstance(_z, dict):
                        continue
                    _ex["zones"].append([round(float(_z.get('x', 0)), 1),
                                         round(float(_z.get('y', 0)), 1),
                                         round(float(_z.get('radius', 60) or 60), 1), _zn])
        except Exception:
            pass
        # v2.9.34：伪神领域圈也进回放（否则回放里看不到 Boss 的核心机制）
        try:
            for _c in (getattr(getattr(self, 'falsegod', None), 'circles', []) or [])[:8]:
                _st = str(_c.get('state', 'gray'))
                if _c.get('exec'):
                    _st = 'exec'
                _ex["zones"].append([round(float(_c.get('x', 0)), 1),
                                     round(float(_c.get('y', 0)), 1),
                                     round(float(_c.get('r', 100)), 1), 'fg_' + _st])
        except Exception:
            pass
        try:
            for _pt in (getattr(self, 'particles', None).particles[:40]
                        if getattr(self, 'particles', None) is not None else [])[:40]:
                _ex["fx"].append([round(float(getattr(_pt, 'x', 0)), 1),
                                  round(float(getattr(_pt, 'y', 0)), 1),
                                  round(float(getattr(_pt, 'size', 2) or 2), 1)])
        except Exception:
            pass
        return _ex

    def replay_event(self, kind, text="", x=0.0, y=0.0, value=0.0, tag=None):
        """记录一条回放事件（击杀/受伤/技能/Boss/升级）"""
        try:
            if getattr(self, 'replay_recorder', None) is not None:
                self.replay_recorder.add_event(kind, text, x, y, value, tag)
        except Exception:
            pass

    def finalize_replay(self, tag="death"):
        """v2.8.7 统一的"局末归档"：冻结伤害日志 + 强制采样 + 保存回放

        此前只有『玩家死亡』路径（`_begin_death_reaction`）做了这些，
        **PvP 阵营胜利 / 计时结算 / 其他结束路径一律没做** →
        表现为"多人模式不保存录像""PvP 死亡详情空白"。

        现在任何结束路径都调用本函数，保证：
        - 每位玩家的伤害日志都被冻结（死亡详情有数据且时间不漂移）
        - 强制落最后一帧 + 写死亡/结算事件
        - 自动保存 .zsr 回放
        可重复调用（第二次起只保存一次，不会重复写文件）。
        """
        try:
            # 1) 冻结所有玩家的伤害日志（死亡详情数据源）
            try:
                if getattr(self, 'death_detail_base_time', None) is None:
                    self.death_detail_base_time = time.monotonic()
                _snap = getattr(self, 'death_detail_snapshot', None)
                if not _snap:
                    self.death_detail_snapshot = {}
                    for _p in self.registered_players():
                        _tag = self.tag_of(_p) if hasattr(self, 'tag_of') else "P1"
                        try:
                            self.death_detail_snapshot[_tag] = (
                                _p.freeze_damage_log()
                                if hasattr(_p, 'freeze_damage_log')
                                else list(getattr(_p, 'damage_log', []) or []))
                        except Exception:
                            self.death_detail_snapshot[_tag] = []
            except Exception:
                pass

            # 2) 强制采样最后一帧 + 事件 + 保存
            try:
                if getattr(self, 'death_replay_saved', False):
                    return getattr(self, 'replay_last_saved', None)
                _r = getattr(self, 'replay_recorder', None)
                if _r is not None and _r.frames:
                    _r.force_capture(self.registered_players(), getattr(self, 'enemies', []),
                                     extra=self._replay_frame_extra())
                    self.replay_event("death", "本局结束", 0, 0, 0, tag=tag)
                    _saved = self.save_replay(tag=tag)
                    self.death_replay_saved = bool(_saved)
                    return _saved
            except Exception:
                pass
            return None
        except Exception:
            return None

    def save_replay(self, name=None, tag="manual"):
        """把当前环形缓冲存成 .zsr 文件，返回路径（失败返回 None）"""
        try:
            _r = getattr(self, 'replay_recorder', None)
            if _r is None or not _r.frames:
                return None
            if name is None:
                _stamp = time.strftime("%Y%m%d_%H%M%S")
                name = f"replay_{tag}_{_stamp}.zsr"
            if not name.endswith(".zsr"):
                name += ".zsr"
            _path = os.path.join(self._replay_dir(), name)
            _r.save(_path)
            self.replay_last_saved = _path
            return _path
        except Exception:
            return None

    def list_replays(self):
        """列出已保存的回放（最新在前）"""
        try:
            _d = self._replay_dir()
            _out = []
            for _fn in os.listdir(_d):
                if _fn.endswith(".zsr"):
                    _p = os.path.join(_d, _fn)
                    _out.append({"name": _fn, "path": _p,
                                 "size": os.path.getsize(_p),
                                 "mtime": os.path.getmtime(_p)})
            _out.sort(key=lambda r: r["mtime"], reverse=True)
            return _out
        except Exception:
            return []

    # ==================================================================
    # 播放
    # ==================================================================
    def enter_replay(self, path):
        """加载并进入回放"""
        try:
            _d = load_replay(path)
        except Exception:
            return False
        self.replay_data = _d
        self.replay_cam = FreeCamera(0.0, 0.0, 1.0)
        self.replay_playing = True
        self.replay_follow = True
        # v2.8.2 玩家向：默认隐藏数据面板（按 D/数据键可切换），
        # 默认从「致死时刻前 3 秒」开始播，直接看到自己是怎么死的
        self.replay_show_data = False
        try:
            _di = _d.death_index()
            _back = int(3.0 * float(_d.meta.get("sample_hz", 20)))
            _d.index = max(0, _di - _back)
        except Exception:
            _d.index = 0
        # 摄像机对准第一位玩家
        _f = _d.current
        if _f and _f.players:
            self.replay_cam.center_on(_f.players[0][0], _f.players[0][1])
        self.state = self._replay_state()
        return True

    def _replay_state(self):
        from config import GameState
        return GameState.REPLAY

    def exit_replay(self):
        """退出回放"""
        self.replay_data = None
        self.replay_cam = None
        from config import GameState
        self.state = GameState.MENU

    def _update_replay(self, dt):
        """回放播放推进 + 自由摄像机输入"""
        _d = getattr(self, 'replay_data', None)
        if _d is None:
            return
        # 播放推进
        if self.replay_playing:
            _d.update(dt)
        _cam = self.replay_cam
        if _cam is None:
            return
        if not hasattr(self, 'replay_follow'):
            self.replay_follow = True

        # --- 自由摄像机：WASD 平移 ---
        try:
            import pygame
            _keys = pygame.key.get_pressed()
            _sp = 900.0 * dt / max(0.25, _cam.zoom)
            _dx = _dy = 0.0
            if _keys[pygame.K_a]:
                _dx -= _sp
            if _keys[pygame.K_d]:
                _dx += _sp
            if _keys[pygame.K_w]:
                _dy -= _sp
            if _keys[pygame.K_s]:
                _dy += _sp
            if _dx or _dy:
                self.replay_follow = False
                _cam.move(_dx, _dy)
        except Exception:
            pass

        # --- 自由摄像机：鼠标/触摸拖动 ---
        try:
            import pygame
            if pygame.mouse.get_pressed()[0]:
                _rel = pygame.mouse.get_rel()
                if _rel[0] or _rel[1]:
                    self.replay_follow = False
                    _cam.move(-_rel[0], -_rel[1])
            else:
                pygame.mouse.get_rel()
        except Exception:
            pass

        # --- 跟随主玩家（未手动操作时） ---
        _f = _d.current
        if _f and _f.players and self.replay_follow:
            # v2.15.0：回放镜头直接吸附当前帧玩家坐标。
            # 旧版 lerp 滞后于播放进度，导致画面整体偏移、子弹与人物错位。
            _cam.x = float(_f.players[0][0])
            _cam.y = float(_f.players[0][1])

    def record_skill_event(self, who, skill_name, level=None, target=""):
        """v2.9.1：记录技能释放（玩家技能 + Boss 技能都记）

        此前回放只记死亡/拾取等事件，玩家放了什么技能、Boss 放了什么招
        在回放里完全看不到，复盘价值大打折扣。
        """
        try:
            _d = getattr(self, 'replay_data', None)
            if _d is None:
                return
            _txt = str(skill_name or "")
            if level:
                _txt += f" Lv.{level}"
            if target:
                _txt += f" → {target}"
            _tag = "技能" if str(who).upper().startswith("P") else "BOSS"
            _d.add_event(f"{_tag}·{who}:{_txt}")
        except Exception:
            pass

    def record_boss_skill(self, boss_name, skill):
        """Boss 技能专用记录"""
        self.record_skill_event(str(boss_name), str(skill))

    # ---------------- v2.21.0：回放保存的进度与结果提示 ----------------
    @staticmethod
    def _replay_size_str(n):
        try:
            n = float(n or 0)
        except Exception:
            n = 0.0
        if n >= 1048576:
            return "%.1fMB" % (n / 1048576.0)
        if n >= 1024:
            return "%.0fKB" % (n / 1024.0)
        return "%dB" % int(n)

    def _replay_save_tip(self, text, secs=6.0):
        """保存结果提示（回放页底部会画出来，以前只赋值没人渲染）"""
        self.replay_save_tip = {"text": str(text), "until": time.time() + secs}
        self.replay_save_progress = None

    def _replay_save_pump(self, pct, text):
        """同步写盘时手动刷一帧进度条。没有 renderer（无头测试）就只记状态。"""
        self.replay_save_progress = {"pct": max(0.0, min(1.0, float(pct))), "text": str(text)}
        try:
            _r = getattr(self, "renderer", None)
            _s = getattr(self, "screen", None)
            if _r is None or _s is None:
                return
            import pygame as _pg
            _sw, _sh = _s.get_width(), _s.get_height()
            _w, _h = int(_sw * 0.46), int(_sh * 0.028)
            _x, _y = (_sw - _w) // 2, int(_sh * 0.86)
            _sh_s = _pg.Surface((_w, _h), _pg.SRCALPHA)
            _sh_s.fill((0, 0, 0, 170))
            _s.blit(_sh_s, (_x, _y))
            _fill = _pg.Surface((max(2, int(_w * self.replay_save_progress["pct"])), _h), _pg.SRCALPHA)
            _fill.fill((90, 200, 230, 230))
            _s.blit(_fill, (_x, _y))
            _txt = self.font_small.render(text, True, (235, 240, 245))
            _s.blit(_txt, _txt.get_rect(center=(_sw // 2, _y - int(_sh * 0.024))))
            _pg.display.flip()
            _pg.event.pump()
        except Exception:
            pass

    def _replay_write_bytes(self, dst, data):
        """分块写，边写边报进度（大录像不至于一帧卡死）"""
        _n = len(data) or 1
        _step = max(64 * 1024, _n // 20)
        with open(dst, "wb") as f:
            _done = 0
            while _done < _n:
                f.write(data[_done:_done + _step])
                _done += _step
                self._replay_save_pump(min(1.0, _done / _n) * 0.9, "正在写入回放 %d%%" % int(min(1.0, _done / _n) * 90))
        return len(data)

    def _replay_copy_file(self, src, dst):
        """分块拷贝 + 进度"""
        try:
            _size = os.path.getsize(src) or 1
        except Exception:
            _size = 1
        _done = 0
        with open(src, "rb") as fi, open(dst, "wb") as fo:
            while True:
                _buf = fi.read(256 * 1024)
                if not _buf:
                    break
                fo.write(_buf)
                _done += len(_buf)
                self._replay_save_pump(min(1.0, _done / _size) * 0.9,
                                       "正在写入回放 %d%%" % int(min(1.0, _done / _size) * 90))
        return _done

    def save_current_replay(self, name=None):
        """v2.9.1：把当前回放保存成"可收藏"的录像

        保存到 replays/saved/ 并在 records 里登记元信息，
        之后可在主菜单「回放列表」里反复观看（不止死亡回放，通关录像同样可存）。

        v2.21.0：改为分块写盘 + 进度条 + 明确的成功/失败提示
        （旧实现只有返回值，按钮点了没有任何反馈）。
        """
        self.replay_save_tip = None
        try:
            import shutil as _sh
            self._replay_save_pump(0.02, "准备保存回放 ...")
            _d = getattr(self, 'replay_data', None)
            _dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                'replays', 'saved')
            os.makedirs(_dir, exist_ok=True)
            if _d is None:
                _r = getattr(self, 'replay_recorder', None)
                if _r is None or not getattr(_r, 'frames', None):
                    self._replay_save_tip("保存失败：当前没有可保存的录像")
                    return False
                _nm0 = str(name or 'replay_%s' % int(time.time()))
                _dst0 = os.path.join(_dir, _nm0 + '.zsr')
                _i0 = 1
                _base0 = _dst0[:-4]
                while os.path.exists(_dst0):
                    _dst0 = "%s_%d.zsr" % (_base0, _i0)
                    _i0 += 1
                self._replay_save_pump(0.1, "正在导出正在录制的回放 ...")
                try:
                    _r.save(_dst0)
                except Exception as e:
                    self._replay_save_tip("保存失败：%s" % e)
                    return False
                self._register_saved_replay(_dst0, 'manual', 0.0)
                _sz = os.path.getsize(_dst0) if os.path.exists(_dst0) else 0
                self._replay_save_tip("已保存：%s（%s）"
                                      % (os.path.basename(_dst0), self._replay_size_str(_sz)))
                return True
            _src = getattr(_d, 'path', None)
            _kind = str(getattr(_d, 'kind', '') or getattr(self, 'replay_kind', '') or 'death')
            _t = getattr(_d, 'duration', 0.0) or 0.0
            _nm = str(name or f"{_kind}_{int(_t)}s")
            _dst = os.path.join(_dir, f"{_nm}.zsr")
            _i = 1
            while os.path.exists(_dst):
                _dst = os.path.join(_dir, f"{_nm}_{_i}.zsr")
                _i += 1
            _bytes = 0
            if _src and os.path.exists(_src):
                self._replay_save_pump(0.05, "正在复制回放文件 ...")
                _bytes = self._replay_copy_file(_src, _dst)
            elif hasattr(_d, 'to_bytes'):
                self._replay_save_pump(0.05, "正在序列化回放 ...")
                _data = _d.to_bytes()
                self._replay_save_pump(0.1, "正在写入回放 0%")
                _bytes = self._replay_write_bytes(_dst, _data)
            elif hasattr(_d, 'save'):
                self._replay_save_pump(0.3, "正在写入回放 ...")
                _d.save(_dst)
                try:
                    _bytes = os.path.getsize(_dst)
                except Exception:
                    _bytes = 0
            else:
                self._replay_save_tip("保存失败：录像格式不支持导出")
                return False
            self._replay_save_pump(0.96, "正在登记回放 ...")
            self._register_saved_replay(_dst, _kind, _t)
            self.replay_last_saved = _dst
            self._replay_save_tip("已保存：%s（%s）"
                                  % (os.path.basename(_dst), self._replay_size_str(_bytes)), 7.0)
            return True
        except Exception as e:
            try:
                self.logger.log_exception(e)
            except Exception:
                pass
            self._replay_save_tip("保存失败：%s" % e, 8.0)
            return False

    def _register_saved_replay(self, path, kind, duration):
        """把保存的回放登记进 records（失败不影响文件本身已存盘）"""
        try:
            _r = getattr(self, 'records', None)
            if _r is None:
                return
            _data = getattr(_r, 'data', None)
            if not isinstance(_data, dict):
                return
            _lst = _data.setdefault('saved_replays', [])
            _lst.append({"name": os.path.basename(path), "path": path,
                         "kind": str(kind), "duration": round(float(duration or 0), 1),
                         "time": time.strftime("%Y-%m-%d %H:%M")})
            if hasattr(_r, 'save'):
                _r.save()
        except Exception:
            pass

    def _sync_saved_replays_from_disk(self):
        """v2.9.43：把 replays/saved/ 里实际存在的 .zsr 补登记进 records。

        双保险：① records 落盘现在真的会写（GameRecords.save）；
        ② 即便 records 被清空/换机/旧版本存档，只要录像文件还在，
        列表就能把它们重新捡回来 —— 玩家不会再"重启后回放全没了"。
        """
        try:
            import os
            _dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                'replays', 'saved')
            if not os.path.isdir(_dir):
                return 0
            _r = getattr(self, 'records', None)
            if _r is None or not isinstance(getattr(_r, 'data', None), dict):
                return 0
            _lst = _r.data.setdefault('saved_replays', [])
            _known = set()
            for _it in _lst:
                try:
                    _known.add(os.path.basename(str(_it.get('path', ''))))
                except Exception:
                    continue
            _added = 0
            for _fn in sorted(os.listdir(_dir)):
                if not _fn.lower().endswith('.zsr'):
                    continue
                if _fn in _known:
                    continue
                _fp = os.path.join(_dir, _fn)
                try:
                    _mt = os.path.getmtime(_fp)
                    _when = time.strftime("%Y-%m-%d %H:%M", time.localtime(_mt))
                except Exception:
                    _when = ""
                _lst.append({"name": _fn, "path": _fp, "kind": "saved",
                             "duration": 0.0, "time": _when, "recovered": True})
                _added += 1
            if _added:
                if hasattr(_r, 'save'):
                    _r.save()
                elif hasattr(_r, '_save'):
                    _r._save()
            return _added
        except Exception:
            return 0

    def load_saved_replay(self, path):
        """从回放列表打开一个已保存的录像"""
        try:
            # v2.9.32 修复：ReplayData 根本没有 .load() classmethod → 旧代码
            # 抛 AttributeError 被 except 吞掉，表现为「点播放毫无反应」。
            # 必须使用模块级 load_replay()。
            from replay import load_replay
            _d = load_replay(path)
            if _d is None:
                return False
            self.replay_data = _d
            self.replay_playing = True
            # v2.9.31 修复：从列表重播时此前没有创建 replay_cam → 更新/绘制全部 nullptr 退出，
            # 表现为点了播放仍然黑屏/停在列表。
            self.replay_cam = FreeCamera(0.0, 0.0, 1.0)
            self.replay_follow = True
            try:
                self.replay_show_data = getattr(self, 'replay_show_data', False)
            except Exception:
                pass
            try:
                _d.playing = True
                _d.index = 0
                _d._acc = 0.0
            except Exception:
                pass
            try:
                _f = _d.current
                if _f and _f.players:
                    self.replay_cam.center_on(_f.players[0][0], _f.players[0][1])
            except Exception:
                pass
            from config import GameState
            self.state = GameState.REPLAY
            return True
        except Exception:
            return False

    def delete_saved_replay(self, path):
        try:
            import os
            if os.path.exists(path):
                os.remove(path)
            _lst = self.records.data.get('saved_replays', []) or []
            self.records.data['saved_replays'] = [
                _r for _r in _lst if _r.get('path') != path]
            if hasattr(self.records, 'save'):
                self.records.save()
            return True
        except Exception:
            return False

    def replay_toggle_play(self):
        _d = getattr(self, 'replay_data', None)
        if _d is None:
            return
        if _d.index >= len(_d.frames) - 1:
            _d.index = 0          # 播完后再按 = 从头播
        self.replay_playing = not self.replay_playing
        # v2.9.1 关键修复：ReplayData 内部还有自己的 playing 字段，
        # 播完时会被置 False。此前只切 Game.replay_playing 而不同步它，
        # 导致"播完一次后无论怎么点播放都不动"（update 里 if not self.playing 直接 return）。
        try:
            _d.playing = bool(self.replay_playing)
        except Exception:
            pass
        if self.replay_playing:
            try:
                _d._acc = 0.0
            except Exception:
                pass

    def replay_seek(self, ratio):
        _d = getattr(self, 'replay_data', None)
        if _d is not None:
            _d.seek_ratio(ratio)
            try:
                _d._acc = 0.0
            except Exception:
                pass

    def replay_step(self, delta):
        _d = getattr(self, 'replay_data', None)
        if _d is not None:
            self.replay_playing = False
            try:
                _d.playing = False
            except Exception:
                pass
            _d.step(delta)

    def replay_cycle_speed(self):
        _d = getattr(self, 'replay_data', None)
        if _d is None:
            return 1.0
        _steps = (0.25, 0.5, 1.0, 2.0, 4.0)
        _cur = _d.speed
        for _s in _steps:
            if _s > _cur + 1e-6:
                _d.speed = _s
                return _d.speed
        _d.speed = _steps[0]
        return _d.speed

    @staticmethod
    def _flag_of(seq, idx, bit):
        """按位取标志（类型安全）：下标越界/类型异常一律返回 False"""
        try:
            _v = seq[idx]
            return bool(int(_v) & bit)
        except Exception:
            # 兼容：旧版 7 字段布局 flags 在下标 6
            try:
                return bool(int(seq[6]) & bit)
            except Exception:
                return False


    def replay_stats(self):
        """回放数据面板用的统计（当前帧）"""
        _d = getattr(self, 'replay_data', None)
        if _d is None:
            return {}
        _f = _d.current
        if _f is None:
            return {}
        # v2.8.4 修复：帧格式为 v2（9 字段），flags 在**下标 8**，
        # 旧代码按下标 6 取——v2 下那是 angle（float），
        # 于是 float & 1 直接抛 "unsupported operand type(s) for &: 'float' and 'int'"，
        # 数据面板一打开就崩。改为按 v2 布局取，并用类型安全的辅助函数兜底。
        _alive = sum(1 for e in _f.enemies if _enemy_flag(e, 1))
        _boss = sum(1 for e in _f.enemies if _enemy_flag(e, 2))
        return {
            "time": _f.t,
            "duration": _d.duration,
            "frame": _d.index + 1,
            "frames": len(_d.frames),
            "players": len(_f.players),
            "enemies": len(_f.enemies),
            "enemies_alive": _alive,
            "boss": _boss,
            "events": _d.events_until(_f.t, 8),
            "meta": _d.meta,
        }

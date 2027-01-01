# -*- coding: utf-8 -*-
"""v2.22.11 可玩新手教程（TutorialMixin）

设计目标：在「简单难度 + 单人参战 + 校园地图」的真实对局里，用脚本刷少量
弱丧尸，按步骤引导新手掌握：移动 → 瞄准射击 → 经验升级/选卡 → 释放技能 →
投掷物 → 实战击杀考核。

与既有「静态图文教程」（GameState.TUTORIAL，仅滚动说明）互补：
- 主菜单「教程」仍打开图文页；图文页新增「开始实操教程」按钮进入本模式。
- 教程期间关闭常规尸潮/刷怪与波次导演，改由本模块脚本刷怪；玩家无敌，
  不会因为手生而死亡中断。
- 每一步都可「跳过本步」，右上角可随时退出（不写存档，避免覆盖正常存档）。

所有接入点都用 getattr 防御，且只在 tutorial_active=True 时生效，
正常对局路径零影响。
"""

import math

import pygame

from logger import GameLogger

logger = GameLogger()

# 步骤：(标题, 引导文案)
TUT_STEPS = [
    ("第 1 步 · 移动", "拖动左下摇杆（手机）或按 WASD（电脑），先走动起来。"),
    ("第 2 步 · 瞄准与射击", "用右摇杆/鼠标瞄准，按住右下「射击」键，击败 1 只丧尸。"),
    ("第 3 步 · 经验与升级", "靠近绿色经验宝石拾取；升级后在三选一卡片里点选一个技能。"),
    ("第 4 步 · 释放技能", "点右下「技能」键（电脑按 G），释放你刚获得的主动技能。"),
    ("第 5 步 · 使用投掷物", "点「投掷」切换/释放键，扔出一颗燃烧弹（已为你补给）。"),
    ("第 6 步 · 实战考核", "保持移动、边走边打，累计击败 8 只丧尸，完成基础训练！"),
]

# 逻辑画布 1280x720 下的布局
_BANNER = pygame.Rect(150, 50, 980, 84)
_BTN_SKIP_STEP = pygame.Rect(980, 140, 150, 38)
_BTN_EXIT = pygame.Rect(1150, 18, 112, 38)
_MODAL = pygame.Rect(340, 200, 600, 320)
_BTN_REPLAY = pygame.Rect(400, 440, 220, 54)
_BTN_MENU = pygame.Rect(660, 440, 220, 54)


class TutorialMixin:
    # ------------------------------------------------------------------
    # 开局 / 退出
    # ------------------------------------------------------------------
    def start_tutorial(self):
        """从图文教程页进入可玩教程：配置成最简单的单人对局后 start_game。"""
        try:
            from config import GameMode
            self.config.difficulty = "简单"
            self.config.game_mode = GameMode.ENDLESS
            self.config.pvp_enabled = False
            try:
                self.config.same_screen_players = 1
            except Exception:
                pass
            self.multiplayer_mode = "single"
            # 教程标志必须在 start_game 前后都为 True（start_game 会重建部分状态）
            self.tutorial_active = True
            self.tutorial_finished = False
            self.tutorial_step = 0
            self.tutorial_kills = 0
            self.tutorial_move_dist = 0.0
            self.tutorial_skill_uses = 0
            self.tutorial_throw_uses = 0
            self._tut_prev_xy = None
            self._tut_prev_throw_total = 0
            self._tut_skill_base = 0
            self._tut_throw_base = 0
            self._tut_spawn_t = 1.2
            self._tut_step_t = 0.0
            self._tut_finish_t = 0.0
            self._tut_buttons = {}
            self.start_game()
            try:
                from config import GameState
                self.state = GameState.PLAYING
            except Exception:
                pass
            # 初始补给：投掷物 + 保证有技能可选（升级后）
            try:
                pl = self.player
                if pl is not None:
                    pl.invincible_timer = 9999.0
                    if isinstance(getattr(pl, "throwables", None), dict):
                        pl.throwables["incendiary"] = max(int(pl.throwables.get("incendiary", 0) or 0), 3)
                    # 给一点起步经验，让新手很快体验第一次升级选卡
                    if hasattr(pl, "gain_exp"):
                        pl.gain_exp(40)
            except Exception as _e:
                logger.warning(f"教程初始补给失败: {_e}")
            logger.info("实操教程已开始")
        except Exception as _e:
            logger.log_exception(_e)
            try:
                from config import GameState
                self.state = GameState.MENU
                self.tutorial_active = False
            except Exception:
                pass

    def _tutorial_exit_to_menu(self):
        """退出教程回主菜单；不调用 save_game_state，避免教程局覆盖正常存档。"""
        try:
            self.tutorial_active = False
            self.tutorial_finished = False
            from config import GameState
            self.state = GameState.MENU
            try:
                self.assets.play_music("menu")
            except Exception:
                pass
        except Exception:
            pass

    def _tutorial_skip_step(self):
        """跳过当前步骤（不跳整个教程），避免新手在某一步卡死。"""
        if self.tutorial_finished:
            return
        self.tutorial_step = min(len(TUT_STEPS) - 1, int(self.tutorial_step) + 1)
        self._tut_enter_step(self.tutorial_step)

    def _tutorial_finish(self):
        self.tutorial_finished = True
        self._tut_finish_t = 0.0

    # ------------------------------------------------------------------
    # 步骤进入时的基线/补给
    # ------------------------------------------------------------------
    def _tut_enter_step(self, step):
        try:
            pl = getattr(self, "player", None)
            if step == 3:
                # 记录当前技能释放次数，之后只统计进入本步后的释放
                self._tut_skill_base = int(getattr(self, "tutorial_skill_uses", 0) or 0)
            elif step == 4:
                if pl is not None and isinstance(getattr(pl, "throwables", None), dict):
                    pl.throwables["incendiary"] = max(int(pl.throwables.get("incendiary", 0) or 0), 3)
                self._tut_throw_base = self._tut_throw_total()
                self._tut_prev_throw_total = self._tut_throw_base
            self._tut_step_t = 0.0
        except Exception:
            pass

    def _tut_throw_total(self):
        pl = getattr(self, "player", None)
        tb = getattr(pl, "throwables", None) if pl is not None else None
        if not isinstance(tb, dict):
            return 0
        try:
            return sum(int(v or 0) for v in tb.values())
        except Exception:
            return 0

    # ------------------------------------------------------------------
    # 每帧更新（由刷怪段调用，位于敌人 AI/伤害结算之前）
    # ------------------------------------------------------------------
    def _update_tutorial(self, dt):
        if not getattr(self, "tutorial_active", False):
            return
        try:
            dt = min(0.05, float(dt or 0.016))
        except Exception:
            dt = 0.016
        pl = getattr(self, "player", None)

        # 完成面板：只响应按钮，不再刷怪/推进
        if self.tutorial_finished:
            self._tut_finish_t += dt
            self._tut_handle_buttons()
            return

        self._tut_step_t += dt

        # 无敌 + 兜底复活：教程里绝不能因为手生而死亡中断
        if pl is not None:
            try:
                pl.invincible_timer = 9999.0
                if getattr(pl, "alive", True) is False or getattr(pl, "hp", 1) <= 0:
                    pl.alive = True
                    pl.hp = getattr(pl, "max_hp", 100)
                    for _a in ("downed", "is_downed", "revive_in_progress"):
                        if hasattr(pl, _a):
                            setattr(pl, _a, False)
                elif getattr(pl, "hp", 1) < getattr(pl, "max_hp", 100):
                    pl.hp = min(getattr(pl, "max_hp", 100),
                                float(pl.hp) + float(getattr(pl, "max_hp", 100)) * dt * 2.0)
            except Exception:
                pass

        # 移动距离（用实际位移，摇杆/键盘/载具都算）
        if pl is not None and getattr(pl, "alive", True):
            px, py = float(pl.x), float(pl.y)
            prev = self._tut_prev_xy
            if prev is not None:
                self.tutorial_move_dist += math.hypot(px - prev[0], py - prev[1])
            self._tut_prev_xy = (px, py)

        # 投掷物消耗检测
        try:
            total = self._tut_throw_total()
            if total < self._tut_prev_throw_total:
                self.tutorial_throw_uses += 1
            self._tut_prev_throw_total = total
        except Exception:
            pass

        # 脚本刷怪：少量、慢速、低伤害的普通丧尸，始终围绕玩家
        self._tut_spawn_t -= dt
        try:
            if self._tut_spawn_t <= 0 and len(self.enemies) < 5:
                self._tut_spawn_dummy()
                self._tut_spawn_t = 2.0
        except Exception as _e:
            logger.warning(f"教程刷怪异常: {_e}")
            self._tut_spawn_t = 2.0

        self._tut_advance()
        self._tut_handle_buttons()

    def _tut_spawn_dummy(self):
        from entities_pkg.enemy import Enemy
        from config import EnemyType
        pl = self.player
        if pl is None:
            return
        ang = __import__("random").uniform(0, math.pi * 2)
        dist = __import__("random").randint(380, 520)
        sx, sy = pl.x + math.cos(ang) * dist, pl.y + math.sin(ang) * dist
        try:
            sx, sy = self.spawn_ring_point(pl.x, pl.y, dist, dist + 60, size=26.0, min_gap=260.0)
        except Exception:
            try:
                sx, sy = self.world.clamp_position(sx, sy, 20)
            except Exception:
                pass
        e = Enemy(sx, sy, EnemyType.ZOMBIE_NORMAL, 1, self.config.difficulty)
        # 教程僵尸：血更薄、走得慢、伤害低，给新手练习空间
        try:
            e.max_hp = e.hp = max(1, int(float(getattr(e, "max_hp", 20)) * 0.35))
            e.speed = float(getattr(e, "speed", 60)) * 0.7
            e.damage = max(1, int(float(getattr(e, "damage", 8)) * 0.4))
            e.tutorial_dummy = True
        except Exception:
            pass
        self.enemies.append(e)

    def _tut_advance(self):
        step = int(self.tutorial_step)
        pl = getattr(self, "player", None)
        done = False
        if step == 0:
            done = self.tutorial_move_dist >= 160.0
        elif step == 1:
            done = int(self.tutorial_kills) >= 1
        elif step == 2:
            # 升到 2 级且选卡流程已结束（pending 清零）
            if pl is not None and getattr(pl, "level", 1) >= 2 \
                    and not getattr(pl, "pending_level_up", False) \
                    and int(getattr(pl, "pending_levels", 0) or 0) == 0:
                done = True
            # 保底：击杀 3 只还没升级，直接给经验触发选卡
            elif int(self.tutorial_kills) >= 3 and pl is not None and getattr(pl, "level", 1) < 2:
                try:
                    pl.gain_exp(120)
                except Exception:
                    pass
        elif step == 3:
            done = int(self.tutorial_skill_uses) > int(self._tut_skill_base)
        elif step == 4:
            done = int(self.tutorial_throw_uses) > 0
        elif step == 5:
            done = int(self.tutorial_kills) >= 8
            # 兜底：在考核步停留超过 60 秒也视为完成，避免卡住
            if not done and self._tut_step_t > 60.0:
                done = True
        if done:
            if step >= len(TUT_STEPS) - 1:
                self._tutorial_finish()
            else:
                self.tutorial_step = step + 1
                self._tut_enter_step(self.tutorial_step)

    # ------------------------------------------------------------------
    # 按钮（复用 ui.Button，鼠标/触摸都能点；在渲染层 update+draw）
    # ------------------------------------------------------------------
    def _tut_ensure_buttons(self):
        from ui import Button
        btns = getattr(self, "_tut_buttons", None)
        if btns is None:
            btns = {}
            self._tut_buttons = btns
        if "skip" not in btns:
            btns["skip"] = Button(_BTN_SKIP_STEP.x, _BTN_SKIP_STEP.y,
                                  _BTN_SKIP_STEP.w, _BTN_SKIP_STEP.h,
                                  "跳过本步", color=(70, 90, 130))
        if "exit" not in btns:
            btns["exit"] = Button(_BTN_EXIT.x, _BTN_EXIT.y,
                                  _BTN_EXIT.w, _BTN_EXIT.h,
                                  "退出教程", color=(120, 40, 40))
        if "replay" not in btns:
            btns["replay"] = Button(_BTN_REPLAY.x, _BTN_REPLAY.y,
                                    _BTN_REPLAY.w, _BTN_REPLAY.h,
                                    "再来一次", color=(40, 120, 70))
        if "menu" not in btns:
            btns["menu"] = Button(_BTN_MENU.x, _BTN_MENU.y,
                                  _BTN_MENU.w, _BTN_MENU.h,
                                  "返回主菜单", color=(90, 80, 140))
        return btns

    def _tut_handle_buttons(self):
        """更新阶段的鼠标兜底（按钮主要在渲染层 update；这里仅处理无渲染帧的极端情况）。"""
        # 实际点击统一在 draw_tutorial_overlay 里用 Button.update 处理，避免重复触发。
        return

    # ------------------------------------------------------------------
    # 渲染浮层（由 Renderer 在对局 HUD 之后调用，画在根表面）
    # ------------------------------------------------------------------
    def draw_tutorial_overlay(self, screen):
        if not getattr(self, "tutorial_active", False):
            return
        try:
            scale = float(getattr(self, "scale", 1.0) or 1.0)
        except Exception:
            scale = 1.0
        font = getattr(self, "font_small", None)
        font_big = getattr(self, "font", None)
        font_title = getattr(self, "font_large", None)
        if font is None:
            return
        btns = self._tut_ensure_buttons()
        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()
        touch_events = getattr(self, "touch_events", []) or []

        def _draw_btn(key, color=None):
            b = btns.get(key)
            if b is None:
                return
            if color is not None:
                b.color = color
            if b.update(mouse_pos, mouse_pressed, touch_events, scale):
                if key == "skip":
                    self._tutorial_skip_step()
                elif key == "exit":
                    self._tutorial_exit_to_menu()
                elif key == "replay":
                    self.start_tutorial()
                elif key == "menu":
                    self._tutorial_exit_to_menu()
            b.draw(screen, font, scale)

        # ---------- 完成面板 ----------
        if self.tutorial_finished:
            shade = pygame.Surface((screen.get_width(), screen.get_height()), pygame.SRCALPHA)
            shade.fill((0, 0, 0, 170))
            screen.blit(shade, (0, 0))
            m = _MODAL
            mr = pygame.Rect(int(m.x * scale), int(m.y * scale),
                             int(m.w * scale), int(m.h * scale))
            panel = pygame.Surface((mr.w, mr.h), pygame.SRCALPHA)
            panel.fill((24, 28, 40, 245))
            pygame.draw.rect(panel, (230, 190, 70), panel.get_rect(), max(2, int(3 * scale)), border_radius=14)
            screen.blit(panel, mr.topleft)
            title = (font_title or font_big or font).render("教程完成！", True, (240, 210, 90))
            screen.blit(title, title.get_rect(center=(mr.centerx, mr.y + int(66 * scale))))
            lines = [
                "你已经掌握了移动、射击、升级、技能与投掷物的基础操作。",
                "接下来去无尽模式里挑战尸潮，或在故事模式中寻找疫苗吧！",
            ]
            yy = mr.y + int(120 * scale)
            for ln in lines:
                for wln in self._tut_wrap(ln, font, int((m.w - 70) * scale)):
                    ts = font.render(wln, True, (225, 228, 238))
                    screen.blit(ts, ts.get_rect(center=(mr.centerx, yy)))
                    yy += int(28 * scale)
                yy += int(6 * scale)
            _draw_btn("replay", (40, 120, 70))
            _draw_btn("menu", (90, 80, 140))
            return

        # ---------- 顶部步骤横幅 ----------
        b = _BANNER
        br = pygame.Rect(int(b.x * scale), int(b.y * scale),
                         int(b.w * scale), int(b.h * scale))
        banner = pygame.Surface((br.w, br.h), pygame.SRCALPHA)
        banner.fill((18, 24, 38, 215))
        pygame.draw.rect(banner, (230, 190, 70), banner.get_rect(),
                         max(2, int(2 * scale)), border_radius=10)
        screen.blit(banner, br.topleft)

        step = int(self.tutorial_step)
        title, hint = TUT_STEPS[min(step, len(TUT_STEPS) - 1)]
        ts = (font_big or font).render(title, True, (240, 210, 90))
        screen.blit(ts, (br.x + int(18 * scale), br.y + int(10 * scale)))
        # 步骤圆点
        for i in range(len(TUT_STEPS) - 1):
            cx = br.right - int(24 * scale) - (len(TUT_STEPS) - 2 - i) * int(22 * scale)
            cy = br.y + int(22 * scale)
            col = (240, 210, 90) if i <= step else (90, 96, 115)
            pygame.draw.circle(screen, col, (cx, cy), int(6 * scale))
        # 引导文案（自动换行，最多两行）
        wrapped = self._tut_wrap(hint, font, int((b.w - 40) * scale))[:2]
        hy = br.y + int(42 * scale)
        for wln in wrapped:
            hs = font.render(wln, True, (228, 232, 242))
            screen.blit(hs, (br.x + int(18 * scale), hy))
            hy += int(20 * scale)

        _draw_btn("skip", (70, 90, 130))
        _draw_btn("exit", (120, 40, 40))

    def _tut_wrap(self, text, font, max_w):
        """按像素宽度对中文/英文混合文本做简单换行。"""
        out = []
        cur = ""
        for ch in str(text):
            if ch == "\n":
                out.append(cur)
                cur = ""
                continue
            trial = cur + ch
            try:
                w = font.size(trial)[0]
            except Exception:
                w = len(trial) * 12
            if w > max_w and cur:
                out.append(cur)
                cur = ch
            else:
                cur = trial
        if cur:
            out.append(cur)
        return out

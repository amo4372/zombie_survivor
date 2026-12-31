#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对话系统（v2.22.7 起底层接入 .zsd 二进制剧情引擎 story_engine）。

设计目标
--------
1. 替换旧的内联打字机实现：打字速度、自动推进、选项、跳动、颜色、字号、
   条件分支等全部由 ``story_engine.StoryPlayer`` 驱动；旧的 ``dialogues``
   列表会在内存里编译成一张 ``Story`` 图，现有全部剧情（序章 / 碎片 /
   幸存者 / 四结局）无需改动即可运行。
2. 对外接口完全保持不变：``active / current_dialogue / current_index /
   speaker / text / text_timer / text_speed / displayed_text / on_complete /
   choices / selected_choice / dialog_rect / _hold / auto_hold``，以及
   ``start_dialogue / update / advance / select_choice /
   get_choice_layout / draw``。mix_story / mix_input / draw_ui 无需修改。
3. 无素材兜底：节点里的头像 / 语音 / BGM / 特殊字体字段为空，或对应文件不
   存在时，一律静默回退到纯文字与默认字体，绝不报错、绝不阻塞剧情。
4. 效果不重复触发：旧流程里 mix_input 会在 ``select_choice`` 之前自行调用
   ``_apply_choice_effect(effect)``。因此内联剧情的选项效果仍由旧调用方执行，
   门面不再执行一遍；只有通过 ``start_zsd`` 直接播放的二进制剧情，其选项 /
   节点 / 结局里的游戏效果动作才由门面通过 ``effect_applier`` 转发给游戏。

新增能力（供后续把剧情迁移成 .zsd 时使用）
----------------------------------------
- ``start_zsd(path_or_story, on_complete)``：直接播放 .zsd 二进制剧情。
- ``effect_applier``：游戏侧注入的效果回调（一般是 ``self._apply_choice_effect``）。
- 节点支持速度 / 颜色 / 字号 / 跳动 / 特殊字体 / 头像 / 音频 / 条件分支 /
  标志变量等，详见 ``docs/STORY_ZSD_FORMAT.md``。
"""

import os
import sys
import logging

import pygame

# 保证从任意工作目录启动都能导入同目录的 story_engine
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from config import *  # noqa: F401,F403  （YELLOW / WHITE 等颜色常量）
from story_engine import (
    Story, StoryNode, Choice, StoryAction, StoryPlayer,
    action_to_game_effect,
)
from story_engine.zsd_format import load_story_file, decode_story

logger = logging.getLogger(__name__)

# 旧版默认打字速度：0.03 秒 / 字（换算成引擎的“字 / 秒”约 33.3）
_DEFAULT_TEXT_SPEED = 0.03
# 旧版默认：一行文字打完后停留 2.4 秒自动推进
_DEFAULT_AUTO_HOLD = 2.4
_DEFAULT_BODY_COLOR = (245, 245, 240)


def _color_tuple(value, default=_DEFAULT_BODY_COLOR):
    """把剧情颜色（[r,g,b] / (r,g,b) / '#rrggbb'）安全转成三元组。"""
    if value is None:
        return default
    try:
        if isinstance(value, str):
            s = value.strip().lstrip("#")
            if len(s) == 6:
                return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
            return default
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            return (int(value[0]), int(value[1]), int(value[2]))
    except Exception:
        return default
    return default


def _action_from_dict(data):
    """把内联 dict 动作转成 StoryAction；无法识别返回 None。

    新格式使用 kind/key/text/num；兼容旧的 type/params 写法。
    """
    if not isinstance(data, dict):
        return None
    kind = str(data.get("kind") or data.get("type") or "").strip()
    if not kind:
        return None
    key = str(data.get("key", data.get("target", "")) or "")
    text = str(data.get("text", "") or "")
    num = data.get("num", data.get("value", 0.0))
    try:
        num = float(num or 0.0)
    except (TypeError, ValueError):
        num = 0.0
    return StoryAction(kind=kind, key=key, text=text, num=num)


class DialogueSystem:
    """旧接口兼容门面，内部用 StoryPlayer 播放。"""

    def __init__(self):
        # ---- 旧版公开属性（保持同名同义） ----
        self.active = False
        self.current_dialogue = []
        self.current_index = 0
        self.speaker = ""
        self.text = ""
        self.text_timer = 0.0
        self.text_speed = _DEFAULT_TEXT_SPEED
        self._displayed = ""
        self.on_complete = None
        self.choices = []
        self.selected_choice = 0
        self.dialog_rect = None
        self._hold = 0.0
        self.auto_hold = _DEFAULT_AUTO_HOLD

        # ---- 新引擎内部状态 ----
        self.player = None
        self._story = None
        self._node_order = []          # node_id -> 顺序下标
        self._cur_node_id = ""
        self._zsd_mode = False         # True=二进制剧情（效果由门面转发）
        self._completed_fired = False
        # 游戏侧注入：把 zsd 动作转成的游戏效果交给 _apply_choice_effect
        self.effect_applier = None

    # ==================================================================
    # 启动 / 转换
    # ==================================================================
    def start_dialogue(self, dialogues, on_complete=None):
        """播放旧版内联 ``dialogues`` 列表（结构与旧实现完全一致）。"""
        self.current_dialogue = dialogues or []
        self.on_complete = on_complete
        self._completed_fired = False
        self._zsd_mode = False
        self.selected_choice = 0
        self.text_timer = 0.0
        self._hold = 0.0
        self._cur_node_id = ""

        story = self._build_story_from_list(self.current_dialogue)
        self._start_story(story)

    def start_zsd(self, path_or_story, on_complete=None):
        """直接播放一个 ``.zsd`` 文件路径、字节串，或已解码的 ``Story``。"""
        self.on_complete = on_complete
        self._completed_fired = False
        self._zsd_mode = True
        self.selected_choice = 0
        self.text_timer = 0.0
        self._hold = 0.0
        self._cur_node_id = ""

        if isinstance(path_or_story, Story):
            story = path_or_story
        elif isinstance(path_or_story, (bytes, bytearray)):
            story = decode_story(bytes(path_or_story))
        else:
            story = load_story_file(str(path_or_story))
        self.current_dialogue = []
        self._start_story(story)

    def _start_story(self, story):
        self._story = story
        self._node_order = list(story.order)
        self.player = StoryPlayer(
            story,
            hooks={
                "on_finish": self._on_player_finish,
                "on_effect": self._on_player_effect,
            },
        )
        if not story.nodes:
            # 空剧情：与旧版空列表一致，立即结束并回调一次
            self.active = False
            self.choices = []
            self.text = ""
            self.speaker = ""
            self._fire_complete()
            return

        self.active = True
        self.player.start(story.start_id())
        self._sync()

    def _build_story_from_list(self, dialogues):
        """把旧的 list[dict] 内存编译成 Story 图（不写盘）。"""
        nodes = {}
        order = []
        total = len(dialogues)
        for i, entry in enumerate(dialogues):
            entry = entry or {}
            nid = f"n{i}"
            next_id = f"n{i + 1}" if i + 1 < total else ""
            order.append(nid)

            # 打字速度：优先显式 cps，其次旧的“秒/字”
            speed_cps = 0.0
            if entry.get("speed_cps"):
                speed_cps = float(entry["speed_cps"])
            elif entry.get("speed"):
                speed_cps = float(entry["speed"])
            elif entry.get("text_speed"):
                speed_cps = 1.0 / max(1e-6, float(entry["text_speed"]))
            if speed_cps <= 0:
                speed_cps = 1.0 / _DEFAULT_TEXT_SPEED

            auto_hold = entry.get("auto_hold", _DEFAULT_AUTO_HOLD)
            try:
                auto_hold = float(auto_hold)
            except (TypeError, ValueError):
                auto_hold = _DEFAULT_AUTO_HOLD

            node = StoryNode(
                id=nid,
                speaker=str(entry.get("speaker", "") or ""),
                text=str(entry.get("text", "") or ""),
                speed=speed_cps,
                font=str(entry.get("font", "") or ""),
                font_size=int(entry.get("font_size", 0) or 0),
                color=_color_tuple(entry.get("color"), None),
                skip_allowed=bool(entry.get("skip_allowed", True)),
                bounce=bool(entry.get("bounce", False)),
                bounce_amp=float(entry.get("bounce_amp", 0) or 0),
                auto_advance=bool(entry.get("auto_advance", True)),
                auto_hold=auto_hold,
                portrait=str(entry.get("portrait", "") or ""),
                audio=str(entry.get("audio", "") or ""),
                bgm=str(entry.get("bgm", "") or ""),
                next=next_id,
                ending=str(entry.get("ending", "") or ""),
                show_condition=str(entry.get("show_condition", "") or ""),
                actions=[a for a in (_action_from_dict(x)
                                     for x in entry.get("actions", []) or []) if a],
            )

            # 选项：旧版 effect 仍由 mix_input 在选择时执行，这里挂到 Choice 上
            for raw_choice in entry.get("choices", []) or []:
                raw_choice = raw_choice or {}
                choice = Choice(
                    text=str(raw_choice.get("text", "") or ""),
                    target=next_id,
                    condition=str(raw_choice.get("condition", "") or ""),
                    enabled=bool(raw_choice.get("enabled", True)),
                    actions=[a for a in (_action_from_dict(x)
                                         for x in raw_choice.get("actions", []) or []) if a],
                )
                # 侧表：内联选项的原始游戏效果（字符串 / dict）
                choice._inline_effect = raw_choice.get("effect")
                node.choices.append(choice)

            nodes[nid] = node

        return Story(
            meta={"start": order[0] if order else "",
                  "default_speed": 1.0 / _DEFAULT_TEXT_SPEED},
            nodes=nodes,
            order=order,
            endings={},
        )

    # ==================================================================
    # 引擎回调
    # ==================================================================
    def _on_player_finish(self, ending=None):
        # 引擎播完（最后一行 / 选项走到终点 / 结局节点）
        self.active = False
        self.choices = []
        self._sync()
        self._fire_complete()

    def _on_player_effect(self, action):
        # 仅 .zsd 模式由门面转发游戏效果；内联模式效果走旧调用方，避免重复
        if not self._zsd_mode or self.effect_applier is None:
            return
        try:
            effect = action_to_game_effect(action)
            if effect is not None:
                self.effect_applier(effect)
        except Exception:
            logger.exception("剧情动作转发游戏效果失败: %r", action)

    def _fire_complete(self):
        if self._completed_fired:
            return
        self._completed_fired = True
        cb = self.on_complete
        self.on_complete = None
        if callable(cb):
            try:
                cb()
            except Exception:
                logger.exception("对话 on_complete 回调异常")

    # ==================================================================
    # 状态同步
    # ==================================================================
    @property
    def displayed_text(self):
        if self.player is not None and self.player.node is not None:
            return self.player.visible_text
        return self._displayed

    @displayed_text.setter
    def displayed_text(self, value):
        self._displayed = value
        # mix_story._advance_dialogue 会在第一次点击时直接把文本补全，
        # 这里同步让引擎打字机立即显示整行，避免“多点一次”。
        if self.player is not None:
            try:
                self.player.complete_text()
            except Exception:
                pass

    def _sync(self):
        p = self.player
        if p is None or p.node is None:
            self.choices = []
            return
        if p.finished:
            # 结束后不再暴露选项，避免输入分支误判
            self.choices = []
            return

        node = p.node
        if node.id != self._cur_node_id:
            self._cur_node_id = node.id
            self.text_timer = 0.0
            self._hold = 0.0

        self.speaker = node.speaker or ""
        self.text = node.text or ""
        if node.speed and node.speed > 0:
            self.text_speed = 1.0 / node.speed
        else:
            self.text_speed = _DEFAULT_TEXT_SPEED
        try:
            self.current_index = self._node_order.index(node.id)
        except ValueError:
            self.current_index = 0

        view = []
        for choice in p.available_choices():
            view.append({
                "text": choice.text,
                "effect": getattr(choice, "_inline_effect", None),
                "_choice": choice,
            })
        self.choices = view
        if self.selected_choice >= len(view):
            self.selected_choice = 0

    # ==================================================================
    # 旧版驱动接口
    # ==================================================================
    def update(self, dt):
        if not self.active or self.player is None:
            return
        node = self.player.node
        if node is not None and not self.player.text_complete:
            self.text_timer += dt
        else:
            self._hold += dt
        try:
            self.player.update(dt)
        except Exception:
            logger.exception("剧情引擎 update 异常")
        self._sync()
        # 引擎在 update 内可能已结束并触发 on_finish
        if self.player is not None and self.player.finished:
            self.active = False

    def advance(self):
        """空格/回车/点击：文字未打完先补全；有选项则等待选择；否则下一行。"""
        if not self.active or self.player is None:
            return
        if not self.player.text_complete:
            self.player.complete_text()
            self._sync()
            return
        if self.choices:
            # 有选项时不允许直接跳过（与旧版一致）
            return
        try:
            self.player.advance()
        except Exception:
            logger.exception("剧情引擎 advance 异常")
        self._sync()
        if self.player.finished:
            self.active = False

    def select_choice(self, choice_idx):
        """选择第 choice_idx 个选项，返回该选项的旧版 effect（供调用方应用）。

        注意：内联剧情的游戏效果由 mix_input 在调用本方法“之前”应用，
        这里不再重复应用；.zsd 剧情的动作效果由引擎 on_effect 转发。
        """
        effect = None
        if 0 <= choice_idx < len(self.choices):
            effect = self.choices[choice_idx].get("effect")
        if not self.active or self.player is None:
            return effect
        try:
            self.player.choose(choice_idx)
        except Exception:
            logger.exception("剧情引擎 choose 异常")
        self._sync()
        if self.player.finished:
            self.active = False
        return effect

    def skip_scene(self):
        """跳过当前场景（跳到结局/结束），供后续“跳过剧情”按钮使用。"""
        if self.player is None:
            return False
        try:
            done = self.player.skip_scene()
        except Exception:
            logger.exception("剧情引擎 skip_scene 异常")
            done = False
        self._sync()
        if self.player.finished:
            self.active = False
        return done

    # ==================================================================
    # 字体 / 颜色兜底（无素材时与旧版外观一致）
    # ==================================================================
    def _effective_font(self, fallback_font):
        """根据当前节点字号返回字体；未指定字号时原样返回（默认外观不变）。"""
        size = 0
        if self.player is not None and self.player.node is not None:
            size = int(getattr(self.player.node, "font_size", 0) or 0)
        if size <= 0:
            return fallback_font
        try:
            from ui_pkg.base import FontManager
            return FontManager.get(size)
        except Exception:
            return fallback_font

    def _current_color(self):
        if self.player is not None and self.player.node is not None:
            c = getattr(self.player.node, "color", None)
            if c:
                return c
        return _DEFAULT_BODY_COLOR

    def _bounce_y(self):
        if self.player is None:
            return 0
        try:
            return int(self.player.bounce_offset())
        except Exception:
            return 0

    # ==================================================================
    # 布局 / 绘制（几何与旧版完全一致，保证点击热区不变）
    # ==================================================================
    def get_choice_layout(self, font, screen_width, screen_height):
        """计算选项排版（返回 [(index, rect, text)]）。

        v2.5.6 起按宽度自动换行 + 居中，与 draw() / 点击判定共用同一份布局。
        """
        try:
            if not self.choices:
                return []
            fnt = self._effective_font(font)
            _items = []
            for i, ch in enumerate(self.choices):
                _t = f"{i+1}. {ch['text']}"
                _w = fnt.size(_t)[0] + 16
                _items.append((i, _t, _w))
            _dlg_h = min(220, screen_height // 3)
            _dlg_rect = pygame.Rect(20, screen_height - _dlg_h - 10,
                                    screen_width - 40, _dlg_h)
            _max_w = max(120, _dlg_rect.width - 40)
            _rows = []
            _cur = []
            _cur_w = 0
            for it in _items:
                if _cur and (_cur_w + it[2] > _max_w):
                    _rows.append(_cur)
                    _cur = []
                    _cur_w = 0
                _cur.append(it)
                _cur_w += it[2] + 8
            if _cur:
                _rows.append(_cur)
            _line_h = 26
            _y = _dlg_rect.y + _dlg_rect.height - 14 - _line_h * len(_rows)
            if _y < _dlg_rect.y + 50:
                _y = _dlg_rect.y + 50
            _out = []
            for _row in _rows:
                _row_w = sum(it[2] for it in _row)
                _x = _dlg_rect.x + 20 + max(0, (_dlg_rect.width - 40 - _row_w) // 2)
                for (i, t, w) in _row:
                    _out.append((i, pygame.Rect(_x, _y, w, _line_h), t))
                    _x += w + 8
                _y += _line_h
            return _out
        except Exception:
            return []

    def draw(self, screen, font, large_font, screen_width, screen_height):
        if not self.active:
            return
        fnt = self._effective_font(font)
        body_color = self._current_color()
        bounce_y = self._bounce_y()

        # v2.15.1：紧凑字幕，统一「说话人: 内容」；不再占满屏幕下部
        _has_choices = bool(self.choices and len(self.displayed_text) >= len(self.text))
        dialog_height = min(210 if _has_choices else 92, screen_height // 3)
        dialog_rect = pygame.Rect(20, screen_height - dialog_height - 10,
                                  screen_width - 40, dialog_height)
        self.dialog_rect = dialog_rect
        overlay = pygame.Surface((dialog_rect.width, dialog_rect.height), pygame.SRCALPHA)
        overlay.fill((10, 14, 18, 210))
        screen.blit(overlay, (dialog_rect.x, dialog_rect.y))
        pygame.draw.rect(screen, (180, 200, 220), dialog_rect, 2)
        pygame.draw.rect(screen, (255, 220, 120), dialog_rect, 1)

        _prefix = f"{self.speaker}: " if self.speaker else ""
        _full = _prefix + self.displayed_text
        _max_w = dialog_rect.width - 30
        lines, cur = [], ""
        for ch in _full:
            if fnt.size(cur + ch)[0] > _max_w:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
        for i, line in enumerate(lines[:3 if not _has_choices else 5]):
            _surf = fnt.render(line, True, body_color)
            screen.blit(_surf, (dialog_rect.x + 15,
                                dialog_rect.y + 12 + i * 22 + bounce_y))

        if _has_choices:
            _layout = self.get_choice_layout(font, screen_width, screen_height)
            if _layout:
                _bg_top = min(r.y for _, r, _ in _layout) - 6
                choice_bg = pygame.Rect(dialog_rect.x + 10, _bg_top,
                                        dialog_rect.width - 20,
                                        dialog_rect.bottom - 10 - _bg_top)
                pygame.draw.rect(screen, (50, 50, 50), choice_bg, border_radius=5)
            for i, _rect, _txt in _layout:
                color = YELLOW if i == self.selected_choice else WHITE
                choice_text = fnt.render(_txt, True, color)
                screen.blit(choice_text, (_rect.x + 8, _rect.y + 2))

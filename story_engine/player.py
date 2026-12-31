# -*- coding: utf-8 -*-
"""二进制剧情播放器（纯逻辑，不依赖 pygame，可无头测试）。

职责
----
* 按 ``StoryNode`` 推进：打字机速度、自动停留、点击补全；
* 演出参数：跳动幅度、颜色、字号、特殊字体、头像、语音/BGM（通过 hooks 回调给 UI）；
* 分支：选项按条件显示/可选，选项可设置标志位、改变量、触发游戏效果；
* 结局可埋在任意节点：节点 ``ending`` 或 ``ending`` 动作都能结束并结算；
* 存档：``to_state/load_state`` 保存当前节点、标志、变量、已访问节点。

UI 接入
-------
播放器不直接画界面。游戏侧实现 hooks：

::

    player = StoryPlayer(story, hooks={
        "on_node": lambda n: ui.show(n),
        "on_portrait": lambda key: ...,
        "on_audio": lambda key, kind: assets.play_sound(key),
        "on_effect": lambda a: game._apply_choice_effect(action_to_game_effect(a)),
        "on_ending": lambda e: game._record_ending(e.id),
    })
    player.start("start")
    # 每帧：player.update(dt)；点击：player.advance() / player.choose(i)
"""
from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from .zsd_format import Story, StoryNode, StoryAction, Choice, Ending

__all__ = [
    "StoryPlayer", "ConditionError", "eval_condition",
    "action_to_game_effect", "choice_game_effects",
]


class ConditionError(ValueError):
    pass


# --------------------------------------------------------------------------- #
# 安全条件表达式（不用 eval）
# 文法：
#   or  := and (('or'|'|') and)*
#   and := not (('and'|'&') not)*
#   not := ('not'|'!') not | comparison
#   comparison := atom (('=='|'!='|'>='|'<='|'>'|'<') atom)?
#   atom := '(' or ')' | number | true/false | 标识符
# 标识符：flag:NAME（布尔）、var:NAME（数值）、裸 NAME（先查变量再查标志）。
# --------------------------------------------------------------------------- #
class _Lexer:
    def __init__(self, text: str) -> None:
        self.s = text
        self.i = 0
        self.tokens: List[Tuple[str, str]] = []
        self._tokenize()

    def _tokenize(self) -> None:
        s = self.s
        n = len(s)
        while self.i < n:
            ch = s[self.i]
            if ch.isspace():
                self.i += 1
                continue
            if ch == "(" or ch == ")":
                self.tokens.append(("LP" if ch == "(" else "RP", ch))
                self.i += 1
                continue
            if ch in "!&|":
                if s.startswith("&&", self.i):
                    self.tokens.append(("AND", "&&")); self.i += 2; continue
                if s.startswith("||", self.i):
                    self.tokens.append(("OR", "||")); self.i += 2; continue
                if ch == "!":
                    self.tokens.append(("NOT", "!")); self.i += 1; continue
                if ch == "&":
                    self.tokens.append(("AND", "&")); self.i += 1; continue
                if ch == "|":
                    self.tokens.append(("OR", "|")); self.i += 1; continue
            if ch in "=<>!":
                two = s[self.i:self.i + 2]
                if two in ("==", "!=", ">=", "<="):
                    self.tokens.append(("OP", two)); self.i += 2; continue
                if ch in "=<>":
                    self.tokens.append(("OP", ch)); self.i += 1; continue
                raise ConditionError("无法识别的运算符: %r" % ch)
            # 数字
            if ch.isdigit() or (ch == "." and self.i + 1 < n and s[self.i + 1].isdigit()):
                j = self.i
                while j < n and (s[j].isdigit() or s[j] == "."):
                    j += 1
                self.tokens.append(("NUM", s[self.i:j]))
                self.i = j
                continue
            # 标识符（允许中文、字母数字、下划线、冒号、点、连字符）
            if ch.isalpha() or ch == "_" or "\u4e00" <= ch <= "\u9fff":
                j = self.i
                while j < n and (s[j].isalnum() or s[j] in "_:.-" or "\u4e00" <= s[j] <= "\u9fff"):
                    j += 1
                word = s[self.i:j]
                low = word.lower()
                if low in ("and",):
                    self.tokens.append(("AND", word))
                elif low in ("or",):
                    self.tokens.append(("OR", word))
                elif low in ("not",):
                    self.tokens.append(("NOT", word))
                elif low in ("true", "false"):
                    self.tokens.append(("BOOL", low))
                else:
                    self.tokens.append(("ID", word))
                self.i = j
                continue
            raise ConditionError("条件中出现非法字符: %r" % ch)
        self.tokens.append(("EOF", ""))


class _Parser:
    def __init__(self, text: str, flags: Dict[str, bool], variables: Dict[str, float]) -> None:
        self.toks = _Lexer(text).tokens
        self.pos = 0
        self.flags = flags
        self.vars = variables

    def _peek(self) -> Tuple[str, str]:
        return self.toks[self.pos]

    def _next(self) -> Tuple[str, str]:
        t = self.toks[self.pos]
        self.pos += 1
        return t

    def parse(self):
        node = self._or()
        if self._peek()[0] != "EOF":
            raise ConditionError("条件表达式有多余内容: %r" % self._peek()[1])
        return node

    def _or(self):
        left = self._and()
        while self._peek()[0] == "OR":
            self._next()
            right = self._and()
            left = ("or", left, right)
        return left

    def _and(self):
        left = self._not()
        while self._peek()[0] == "AND":
            self._next()
            right = self._not()
            left = ("and", left, right)
        return left

    def _not(self):
        if self._peek()[0] == "NOT":
            self._next()
            return ("not", self._not())
        return self._cmp()

    def _cmp(self):
        left = self._atom()
        if self._peek()[0] == "OP":
            op = self._next()[1]
            right = self._atom()
            return ("cmp", left, op, right)
        return left

    def _atom(self):
        kind, val = self._next()
        if kind == "LP":
            node = self._or()
            if self._next()[0] != "RP":
                raise ConditionError("缺少右括号 )")
            return node
        if kind == "NUM":
            return ("num", float(val))
        if kind == "BOOL":
            return ("bool", val == "true")
        if kind == "ID":
            return ("id", val)
        raise ConditionError("条件表达式不完整，意外的 token: %r" % val)

    def eval(self, ast) -> Any:
        tag = ast[0]
        if tag == "num":
            return ast[1]
        if tag == "bool":
            return ast[1]
        if tag == "id":
            return self._resolve(ast[1])
        if tag == "not":
            return not self._truthy(self.eval(ast[1]))
        if tag == "and":
            return self._truthy(self.eval(ast[1])) and self._truthy(self.eval(ast[2]))
        if tag == "or":
            return self._truthy(self.eval(ast[1])) or self._truthy(self.eval(ast[2]))
        if tag == "cmp":
            l = self.eval(ast[1]); op = ast[2]; r = self.eval(ast[3])
            return self._compare(l, op, r)
        raise ConditionError("未知表达式节点")

    def _resolve(self, name: str) -> Any:
        if name.startswith("flag:"):
            return bool(self.flags.get(name[5:], False))
        if name.startswith("var:"):
            return float(self.vars.get(name[4:], 0.0))
        if name in self.vars:
            return float(self.vars[name])
        return bool(self.flags.get(name, False))

    @staticmethod
    def _truthy(v: Any) -> bool:
        if isinstance(v, str):
            return v not in ("", "0", "false", "False", "no", "否")
        return bool(v)

    @staticmethod
    def _compare(l: Any, op: str, r: Any) -> bool:
        # 数值比较优先
        try:
            ln = float(l); rn = float(r)
            if op == "==": return ln == rn
            if op == "!=": return ln != rn
            if op == ">":  return ln > rn
            if op == "<":  return ln < rn
            if op == ">=": return ln >= rn
            if op == "<=": return ln <= rn
        except (TypeError, ValueError):
            pass
        ls = str(l); rs = str(r)
        if op == "==": return ls == rs
        if op == "!=": return ls != rs
        raise ConditionError("字符串不支持比较运算符 %r" % op)


def eval_condition(expr: str, flags: Optional[Dict[str, bool]] = None,
                  variables: Optional[Dict[str, float]] = None) -> bool:
    """求一个条件表达式的布尔值。空表达式恒为 True；语法错误抛 ConditionError。"""
    if not expr or not str(expr).strip():
        return True
    parser = _Parser(str(expr), dict(flags or {}), dict(variables or {}))
    return bool(parser.eval(parser.parse()))


# --------------------------------------------------------------------------- #
# 动作 → 现有游戏效果字典（衔接 mix_story._apply_choice_effect）
# --------------------------------------------------------------------------- #
def action_to_game_effect(action: StoryAction) -> Optional[Dict[str, Any]]:
    k = action.kind
    if k == "heal":
        return {"type": "heal", "value": action.num}
    if k == "coin":
        return {"type": "coin", "value": action.num}
    if k == "info":
        return {"type": "info", "value": action.text or action.key}
    if k == "buff":
        return {"type": "buff", "value": action.key, "duration": action.num or 10.0}
    if k == "ending":
        return {"type": "ending", "value": action.key or action.text}
    return None


def choice_game_effects(choice: Choice) -> List[Dict[str, Any]]:
    out = []
    for a in choice.actions:
        eff = action_to_game_effect(a)
        if eff is not None:
            out.append(eff)
    return out


def _as_bool(text: str, default: bool = True) -> bool:
    t = str(text).strip().lower()
    if t == "":
        return default
    return t in ("1", "true", "yes", "on", "是", "真")


# --------------------------------------------------------------------------- #
# 播放器
# --------------------------------------------------------------------------- #
class StoryPlayer:
    def __init__(self, story: Story, hooks: Optional[Dict[str, Callable]] = None,
                 state: Optional[Dict[str, Any]] = None) -> None:
        self.story = story
        self.hooks: Dict[str, Callable] = dict(hooks or {})
        self.flags: Dict[str, bool] = {}
        self.vars: Dict[str, float] = {}
        self.visited: List[str] = []
        self.current_id: str = ""
        self.node: Optional[StoryNode] = None
        self.finished: bool = False
        self.ending_id: str = ""
        self.elapsed: float = 0.0
        self.shown: float = 0.0
        self._hold: float = 0.0
        self._enter_guard: set = set()
        if state:
            self.load_state(state)

    # ---------------- 回调 ---------------- #
    def _emit(self, name: str, *args: Any) -> None:
        fn = self.hooks.get(name)
        if fn is None:
            return
        try:
            fn(*args)
        except Exception:
            #  UI 回调异常不应中断剧情状态机
            pass

    # ---------------- 生命周期 ---------------- #
    def start(self, node_id: str = "") -> None:
        self.flags = {}
        self.vars = {}
        self.visited = []
        self.finished = False
        self.ending_id = ""
        self._enter_guard = set()
        self._enter(node_id or self.story.start_id())

    def refresh(self) -> None:
        """从存档恢复后，让 UI 重新渲染当前节点（不重复触发进入动作）。"""
        if self.node is not None:
            self._emit_node_view(self.node)

    def _enter(self, node_id: str) -> None:
        if node_id not in self.story.nodes:
            self._close()
            return
        if node_id in self._enter_guard:
            # 防止 show_condition 沿 next 形成死循环
            self._close()
            return
        self._enter_guard.add(node_id)

        node = self.story.nodes[node_id]
        # 进入条件不满足 → 沿 next 跳过
        if node.show_condition and not self._condition(node.show_condition):
            if node.next:
                self._enter(node.next)
            else:
                self._close()
            return

        self.current_id = node_id
        self.node = node
        self.elapsed = 0.0
        self.shown = 0.0
        self._hold = 0.0
        if node_id not in self.visited:
            self.visited.append(node_id)

        self._apply_actions(node.actions)
        self._emit_node_view(node)

    def _emit_node_view(self, node: StoryNode) -> None:
        self._emit("on_node", node)
        self._emit("on_speaker", node.speaker)
        if node.portrait:
            self._emit("on_portrait", node.portrait)
        if node.audio:
            self._emit("on_audio", node.audio, "voice")
        if node.bgm:
            self._emit("on_bgm", node.bgm)

    # ---------------- 条件 / 动作 ---------------- #
    def _condition(self, expr: str) -> bool:
        try:
            return eval_condition(expr, self.flags, self.vars)
        except ConditionError:
            # 条件写错时按“不满足”处理，避免卡死；错误可由校验/日志发现
            return False

    def _apply_actions(self, actions: List[StoryAction]) -> None:
        for a in actions:
            if a.kind == "set_flag":
                if a.text:
                    self.flags[a.key] = _as_bool(a.text)
                elif a.num:
                    self.flags[a.key] = bool(a.num)
                else:
                    self.flags[a.key] = True
            elif a.kind == "add_var":
                delta = a.num if a.num != 0.0 else 1.0
                self.vars[a.key] = float(self.vars.get(a.key, 0.0)) + float(delta)
            else:
                # 游戏效果 / 演出资源，交给 hooks
                self._emit("on_effect", a)
                if a.kind == "ending":
                    self._finish(a.key or a.text)
                elif a.kind == "set_bgm":
                    self._emit("on_bgm", a.key or a.text)
                elif a.kind == "set_portrait":
                    self._emit("on_portrait", a.key or a.text)
                elif a.kind == "play_sound":
                    self._emit("on_audio", a.key or a.text, "sfx")

    # ---------------- 每帧更新 ---------------- #
    def update(self, dt: float) -> None:
        if self.finished or self.node is None:
            return
        try:
            dt = max(0.0, float(dt))
        except (TypeError, ValueError):
            dt = 0.0
        self.elapsed += dt
        node = self.node
        total = len(node.text or "")
        if self.shown < total:
            speed = node.speed if node.speed > 0 else self.story.default_speed()
            self.shown = min(float(total), self.shown + dt * max(1.0, speed))
            return
        # 文字已打完
        if self.available_choices():
            self._hold = 0.0
            return
        if node.auto_advance and node.auto_hold > 0:
            self._hold += dt
            if self._hold >= node.auto_hold:
                self.advance()

    @property
    def text_complete(self) -> bool:
        if self.node is None:
            return True
        return self.shown >= len(self.node.text or "")

    @property
    def visible_text(self) -> str:
        if self.node is None:
            return ""
        return (self.node.text or "")[:int(self.shown)]

    def bounce_offset(self) -> float:
        """跳动时的纵向像素偏移（UI 每帧调用）；未开启跳动返回 0。"""
        if self.node is None or not self.node.bounce:
            return 0.0
        amp = self.node.bounce_amp if self.node.bounce_amp > 0 else self.story.default_bounce_amp()
        return math.sin(self.elapsed * 6.0) * amp

    # ---------------- 选项 ---------------- #
    def available_choices(self) -> List[Choice]:
        if self.node is None:
            return []
        out = []
        for c in self.node.choices:
            if not c.enabled:
                continue
            if c.condition and not self._condition(c.condition):
                continue
            out.append(c)
        return out

    def choose(self, index: int) -> bool:
        if self.finished or self.node is None:
            return False
        choices = self.available_choices()
        if index < 0 or index >= len(choices):
            return False
        c = choices[index]
        self._apply_actions(c.actions)
        if self.finished:
            return True  # 选项动作直接触发结局
        if c.target:
            self._enter(c.target)
        elif self.node.ending:
            self._finish(self.node.ending)
        else:
            self._close()
        return True

    # ---------------- 推进 / 跳过 ---------------- #
    def complete_text(self) -> None:
        if self.node is not None:
            self.shown = float(len(self.node.text or ""))
            self._hold = 0.0

    def advance(self) -> bool:
        """点击/确认：先补全文字，再推进到下一节点或结局。"""
        if self.finished or self.node is None:
            return False
        if not self.text_complete:
            self.complete_text()
            return True
        if self.available_choices():
            return False  # 必须先做选择
        if self.node.next:
            self._enter(self.node.next)
            return True
        if self.node.ending:
            self._finish(self.node.ending)
            return True
        self._close()
        return True

    def skip_scene(self) -> bool:
        """全局跳过：遇到选项/禁止跳过的节点会停下。返回是否已到结局/结束。"""
        if self.finished:
            return True
        for _ in range(10000):
            if self.node is None:
                return True
            if self.available_choices():
                return False
            if not self.node.skip_allowed:
                return False
            if not self.text_complete:
                self.complete_text()
                continue
            if self.node.next:
                self._enter(self.node.next)
                continue
            if self.node.ending:
                self._finish(self.node.ending)
                return True
            self._close()
            return True
        return False

    # ---------------- 结局 ---------------- #
    def _finish(self, ending_id: str) -> None:
        if self.finished:
            return
        self.finished = True
        self.ending_id = ending_id
        ending = self.story.endings.get(ending_id)
        if ending is not None:
            self._apply_actions(ending.actions)
            self._emit("on_ending", ending)
        self._emit("on_finish", ending_id)

    def _close(self) -> None:
        if self.finished:
            return
        self.finished = True
        self.ending_id = ""
        self._emit("on_finish", "")

    # ---------------- 存档 ---------------- #
    def to_state(self) -> Dict[str, Any]:
        return {
            "current": self.current_id,
            "flags": dict(self.flags),
            "vars": dict(self.vars),
            "visited": list(self.visited),
            "finished": self.finished,
            "ending_id": self.ending_id,
            "elapsed": self.elapsed,
        }

    def load_state(self, state: Dict[str, Any]) -> None:
        self.flags = dict(state.get("flags") or {})
        self.vars = {k: float(v) for k, v in (state.get("vars") or {}).items()}
        self.visited = list(state.get("visited") or [])
        self.finished = bool(state.get("finished", False))
        self.ending_id = str(state.get("ending_id") or "")
        self.elapsed = float(state.get("elapsed", 0.0) or 0.0)
        cid = str(state.get("current") or "")
        if cid in self.story.nodes:
            self.current_id = cid
            self.node = self.story.nodes[cid]
            self.shown = float(len(self.node.text or ""))
        else:
            self.node = None

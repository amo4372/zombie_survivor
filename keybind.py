# -*- coding: utf-8 -*-
"""v2.20.1 键位映射（Keybinds）

玩家可自定义 P1 键控键位，写入 data/keybinds.json，重启/更新后保留。
只覆盖「操作类」按键：移动 / 疾跑 / 技能 / 投掷 / 切技能 / 切投掷物 / 技能树 / 暂停。
方向键（↑↓←→）与功能键（Esc/F9-F12）作为固定兜底，不占用可改槽位。

设计约束：
* 模块级只做纯数据读写，不 import game，避免循环依赖；
* `get(action)` 永远返回一个可用的键码（配置损坏 → 回落默认值）；
* 同一按键不允许绑定两个动作（改键时自动解绑冲突项，避免"按一下同时干两件事"）。
"""

import json
import os

import pygame

_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
_CFG = os.path.join(_DATA_DIR, "keybinds.json")

# 动作 → (默认键, 界面上显示的名字)
ACTIONS = [
    ("move_up", pygame.K_w, "向上移动"),
    ("move_down", pygame.K_s, "向下移动"),
    ("move_left", pygame.K_a, "向左移动"),
    ("move_right", pygame.K_d, "向右移动"),
    ("sprint", pygame.K_LCTRL, "疾跑"),
    ("fire", pygame.K_j, "射击"),
    ("skill", pygame.K_g, "技能（短按快放/长按瞄准）"),
    ("throw", pygame.K_q, "投掷物（短按快投/长按瞄准）"),
    ("switch_skill", pygame.K_TAB, "切换技能"),
    ("switch_throwable", pygame.K_e, "切换投掷物"),
    ("board", pygame.K_b, "登上载具 / 下车"),
    ("cancel", pygame.K_x, "取消长按预瞄"),
    ("skill_tree", pygame.K_t, "技能树"),
    ("pause", pygame.K_ESCAPE, "暂停"),
]

_DEFAULT = {a: k for a, k, _ in ACTIONS}
_LABEL = {a: n for a, _, n in ACTIONS}
_binds = dict(_DEFAULT)
_loaded = False

# 键码 → 人类可读名（用来在界面上显示）
_KEY_NAMES = {
    pygame.K_a: "A", pygame.K_b: "B", pygame.K_c: "C", pygame.K_d: "D",
    pygame.K_e: "E", pygame.K_f: "F", pygame.K_g: "G", pygame.K_h: "H",
    pygame.K_i: "I", pygame.K_j: "J", pygame.K_k: "K", pygame.K_l: "L",
    pygame.K_m: "M", pygame.K_n: "N", pygame.K_o: "O", pygame.K_p: "P",
    pygame.K_q: "Q", pygame.K_r: "R", pygame.K_s: "S", pygame.K_t: "T",
    pygame.K_u: "U", pygame.K_v: "V", pygame.K_w: "W", pygame.K_x: "X",
    pygame.K_y: "Y", pygame.K_z: "Z",
    pygame.K_1: "1", pygame.K_2: "2", pygame.K_3: "3", pygame.K_4: "4",
    pygame.K_5: "5", pygame.K_6: "6", pygame.K_7: "7", pygame.K_8: "8",
    pygame.K_9: "9", pygame.K_0: "0",
    pygame.K_SPACE: "空格", pygame.K_LSHIFT: "左Shift", pygame.K_RSHIFT: "右Shift",
    pygame.K_LCTRL: "左Ctrl", pygame.K_RCTRL: "右Ctrl", pygame.K_LALT: "左Alt",
    pygame.K_TAB: "Tab", pygame.K_RETURN: "回车", pygame.K_ESCAPE: "Esc",
    pygame.K_BACKSPACE: "退格", pygame.K_MINUS: "-", pygame.K_EQUALS: "=",
    pygame.K_LEFTBRACKET: "[", pygame.K_RIGHTBRACKET: "]",
    pygame.K_SEMICOLON: ";", pygame.K_QUOTE: "'", pygame.K_COMMA: ",",
    pygame.K_PERIOD: ".", pygame.K_SLASH: "/", pygame.K_BACKSLASH: "\\",
    pygame.K_UP: "↑", pygame.K_DOWN: "↓", pygame.K_LEFT: "←", pygame.K_RIGHT: "→",
}


def key_name(key):
    """键码 → 显示名（未知键返回 #码值）"""
    try:
        return _KEY_NAMES.get(int(key), "键%d" % int(key))
    except Exception:
        return "?"


def label_of(action):
    return _LABEL.get(action, action)


def actions():
    """[(action, label, key)]，供设置界面逐行渲染"""
    _ensure_loaded()
    return [(a, _LABEL.get(a, a), _binds.get(a, _DEFAULT[a])) for a, _k, _n in ACTIONS]


def _ensure_loaded():
    global _loaded
    if _loaded:
        return
    _loaded = True
    load()


def load():
    """从 data/keybinds.json 读取；缺项/非法项回落默认值"""
    global _binds
    _binds = dict(_DEFAULT)
    try:
        if os.path.exists(_CFG):
            with open(_CFG, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            for a in _DEFAULT:
                v = data.get(a)
                if isinstance(v, int) and v >= 0:
                    _binds[a] = v
    except Exception:
        _binds = dict(_DEFAULT)
    return dict(_binds)


def save():
    try:
        os.makedirs(_DATA_DIR, exist_ok=True)
        with open(_CFG, "w", encoding="utf-8") as f:
            json.dump(_binds, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def get(action):
    """取动作当前绑定的键码"""
    _ensure_loaded()
    return _binds.get(action, _DEFAULT.get(action))


def is_action_key(action, key):
    """按下的键是否匹配某动作（含 Esc 兜底：暂停永远可用）"""
    if action == "pause" and key == pygame.K_ESCAPE:
        return True
    try:
        return int(key) == int(get(action))
    except Exception:
        return False


def conflict_of(key, exclude=None):
    """返回同样绑定了 key 的其它动作（无冲突返回 None）"""
    _ensure_loaded()
    for a, _k in _DEFAULT.items():
        if a == exclude:
            continue
        if _binds.get(a) == key:
            return a
    return None


def set_binding(action, key, auto_unbind=True):
    """把 action 绑到 key。返回 (ok, 被解绑的动作 or None)"""
    _ensure_loaded()
    if action not in _DEFAULT:
        return False, None
    if isinstance(key, str):
        # 允许 "f" / "space" 这类名字
        try:
            key = pygame.key.key_code(key)
        except Exception:
            return False, None
    if not isinstance(key, int) or key <= 0:
        return False, None
    # 这些是全局功能键，不允许被吃掉
    if key in (pygame.K_F9, pygame.K_F10, pygame.K_F11, pygame.K_F12):
        return False, None
    dropped = None
    if auto_unbind:
        other = conflict_of(key, exclude=action)
        if other is not None:
            # 冲突时把对方换成"它自己原来的默认键"，若仍然冲突就换成一个空闲键
            _binds[other] = _pick_free_key(other)
            dropped = other
    _binds[action] = key
    save()
    return True, dropped


def _pick_free_key(action):
    """给被顶掉的动作找一个没被占用的键（字母区优先）"""
    used = {v for k, v in _binds.items() if k != action}
    pref = _DEFAULT.get(action)
    if pref not in used:
        return pref
    for code in range(pygame.K_a, pygame.K_z + 1):
        if code not in used:
            return code
    for code in range(pygame.K_1, pygame.K_9 + 1):
        if code not in used:
            return code
    return pref


def reset_defaults():
    global _binds
    _binds = dict(_DEFAULT)
    save()
    return dict(_binds)

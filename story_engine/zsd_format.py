# -*- coding: utf-8 -*-
"""``.zsd`` 二进制剧情格式（Zombie Story Data）编解码。

设计目标
--------
1. 剧情文本与游戏代码分离：作者只维护 ``.json`` 源，编译成玩家端只读的
   ``*.zsd`` 二进制；运行时不解析 JSON，也不 import 剧情脚本。
2. 每条对话/每个节点自带演出与分支数据：
   文字、打字机速度、是否允许跳过、是否跳动及幅度、特殊字体/颜色/字号、
   说话人、NPC 头像、语音/BGM、玩家选项、进入/选项动作、结局 id。
3. 分支与结局可以安插在任意节点：选项带条件与动作，任意节点都能是结局，
   不再依赖“最后一个问题”。

二进制布局（小端，所有长度均为 u32，字符串为 UTF-8 + u32 字节长度）
--------------------------------------------------------------------
::

    魔数 "ZSD1" (4B)
    u16 format_version (=1)
    u16 header_flags (保留=0)
    u32 node_count
    u32 ending_count
    u32 meta_length
    meta JSON (UTF-8)
    节点记录 × node_count   （每条：u32 record_length + body）
    结局记录 × ending_count （每条：u32 record_length + body）
    字符串表：u32 count，随后 count 个 [u32 byte_len + utf8]

节点 body 为定长字段 + 长度前缀的动作/选项数组；整条记录带长度，
未来新增字段时旧读取器可直接跳过未知尾部，向前兼容。

本模块只依赖标准库，兼容 Python 3.8（Windows 7 便携版）与 3.14（安卓）。
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

MAGIC = b"ZSD1"
FORMAT_VERSION = 1

# 节点 flags 位
FLAG_SKIP_ALLOWED = 1 << 0   # 允许跳过整段剧情（全局 skip）
FLAG_BOUNCE = 1 << 1         # 文字跳动
FLAG_AUTO_ADVANCE = 1 << 2   # 文字打完且无选项时按 auto_hold 自动推进

# 动作类型（与游戏内 _apply_choice_effect 的 dict 效果对应）
ACT_SET_FLAG = 1
ACT_ADD_VAR = 2
ACT_HEAL = 3
ACT_COIN = 4
ACT_INFO = 5
ACT_BUFF = 6
ACT_ENDING = 7
ACT_PLAY_SOUND = 8
ACT_SET_BGM = 9
ACT_SET_PORTRAIT = 10

ACTION_KINDS = {
    "set_flag": ACT_SET_FLAG,
    "add_var": ACT_ADD_VAR,
    "heal": ACT_HEAL,
    "coin": ACT_COIN,
    "info": ACT_INFO,
    "buff": ACT_BUFF,
    "ending": ACT_ENDING,
    "play_sound": ACT_PLAY_SOUND,
    "set_bgm": ACT_SET_BGM,
    "set_portrait": ACT_SET_PORTRAIT,
}
KIND_NAMES = {v: k for k, v in ACTION_KINDS.items()}

# 结局 tone（UI 配色倾向）
ENDING_TONES = {"normal": 0, "good": 1, "bad": 2, "true": 3, "secret": 4}


# --------------------------------------------------------------------------- #
# 数据模型
# --------------------------------------------------------------------------- #
@dataclass
class StoryAction:
    """一个可执行动作。

    kind:   见 ACTION_KINDS；
    key:    标志名 / 变量名 / buff id / 结局 id（按 kind 解释）；
    text:   文本类参数（info 内容、音效 key 等）；
    num:    数值参数（增量、治疗量、时长、音量等）。
    """
    kind: str = "set_flag"
    key: str = ""
    text: str = ""
    num: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = {"kind": self.kind}
        if self.key:
            d["key"] = self.key
        if self.text:
            d["text"] = self.text
        if self.num:
            d["num"] = self.num
        return d


@dataclass
class Choice:
    text: str = ""
    target: str = ""                 # 目标节点 id；空串=关闭/结束
    condition: str = ""              # 显示/可选条件表达式，空=始终可选
    actions: List[StoryAction] = field(default_factory=list)
    enabled: bool = True             # 静态禁用（条件不满足时通常直接过滤）


@dataclass
class StoryNode:
    id: str
    speaker: str = ""
    portrait: str = ""              # 头像资源 key（相对 portrait_dir）
    audio: str = ""                  # 本句语音/音效 key
    bgm: str = ""                    # 进入本句切换的 BGM（空=不变）
    font: str = ""                   # 特殊字体 key/文件名（空=默认字体）
    color: Optional[Tuple[int, int, int]] = None
    font_size: int = 0               # 0=用全局默认
    speed: float = 0.0               # 打字机速度：字/秒；0=全局默认
    skip_allowed: bool = True
    bounce: bool = False
    bounce_amp: float = 0.0          # 跳动幅度（像素）；0=全局默认
    auto_advance: bool = True
    auto_hold: float = 0.0           # 打完后停留秒数；0=等待点击
    text: str = ""
    next: str = ""                   # 无选项时的下一节点；空=本段结束
    ending: str = ""                 # 本节点是某结局的尾声（结局 id）
    show_condition: str = ""         # 进入条件；不满足则沿 next 跳过
    actions: List[StoryAction] = field(default_factory=list)
    choices: List[Choice] = field(default_factory=list)


@dataclass
class Ending:
    id: str
    title: str = ""
    desc: str = ""
    tone: int = 0
    achievement: str = ""
    actions: List[StoryAction] = field(default_factory=list)


@dataclass
class Story:
    meta: Dict[str, Any] = field(default_factory=dict)
    nodes: Dict[str, StoryNode] = field(default_factory=dict)
    order: List[str] = field(default_factory=list)
    endings: Dict[str, Ending] = field(default_factory=dict)

    def start_id(self) -> str:
        return str(self.meta.get("start") or (self.order[0] if self.order else ""))

    def default_speed(self) -> float:
        try:
            return float(self.meta.get("default_speed", 30.0))
        except (TypeError, ValueError):
            return 30.0

    def default_font_size(self) -> int:
        try:
            return int(self.meta.get("default_font_size", 22))
        except (TypeError, ValueError):
            return 22

    def default_color(self) -> Tuple[int, int, int]:
        c = self.meta.get("default_color", [235, 235, 235])
        try:
            return (int(c[0]), int(c[1]), int(c[2]))
        except Exception:
            return (235, 235, 235)

    def default_bounce_amp(self) -> float:
        try:
            return float(self.meta.get("default_bounce_amp", 5.0))
        except (TypeError, ValueError):
            return 5.0

    def validate(self) -> List[str]:
        """返回错误信息列表（空=通过）。只做静态校验，不抛异常。"""
        errs: List[str] = []
        if not self.nodes:
            errs.append("没有任何节点")
        if self.start_id() not in self.nodes:
            errs.append("起始节点不存在: %r" % self.start_id())
        for nid in self.order:
            n = self.nodes[nid]
            if n.next and n.next not in self.nodes:
                errs.append("节点 %s 的 next 指向不存在的 %r" % (nid, n.next))
            if n.ending and n.ending not in self.endings:
                errs.append("节点 %s 引用了未定义结局 %r" % (nid, n.ending))
            for i, ch in enumerate(n.choices):
                if ch.target and ch.target not in self.nodes:
                    errs.append("节点 %s 选项%d 指向不存在的 %r" % (nid, i + 1, ch.target))
                for a in ch.actions:
                    if a.kind not in ACTION_KINDS:
                        errs.append("节点 %s 选项%d 未知动作 %r" % (nid, i + 1, a.kind))
            for a in n.actions:
                if a.kind not in ACTION_KINDS:
                    errs.append("节点 %s 未知进入动作 %r" % (nid, a.kind))
        for eid, e in self.endings.items():
            for a in e.actions:
                if a.kind not in ACTION_KINDS:
                    errs.append("结局 %s 未知动作 %r" % (eid, a.kind))
        return errs


# --------------------------------------------------------------------------- #
# 字符串表
# --------------------------------------------------------------------------- #
class StringPool:
    def __init__(self) -> None:
        self._map: Dict[str, int] = {"": 0}
        self._list: List[str] = [""]

    def intern(self, s: Any) -> int:
        if s is None:
            s = ""
        s = str(s)
        idx = self._map.get(s)
        if idx is None:
            idx = len(self._list)
            self._map[s] = idx
            self._list.append(s)
        return idx

    def encode(self) -> bytes:
        out = bytearray(struct.pack("<I", len(self._list)))
        for s in self._list:
            b = s.encode("utf-8")
            out += struct.pack("<I", len(b))
            out += b
        return bytes(out)


# --------------------------------------------------------------------------- #
# 二进制写入
# --------------------------------------------------------------------------- #
class _Writer:
    def __init__(self) -> None:
        self.b = bytearray()

    def u8(self, v: int) -> None:
        self.b += struct.pack("<B", int(v) & 0xFF)

    def u16(self, v: int) -> None:
        self.b += struct.pack("<H", int(v) & 0xFFFF)

    def u32(self, v: int) -> None:
        self.b += struct.pack("<I", int(v) & 0xFFFFFFFF)

    def f32(self, v: float) -> None:
        self.b += struct.pack("<f", float(v))

    def f64(self, v: float) -> None:
        self.b += struct.pack("<d", float(v))

    def raw(self, data: bytes) -> None:
        self.b += data

    def record(self, body: bytes) -> None:
        self.u32(len(body))
        self.raw(body)


def _write_action(w: _Writer, p: StringPool, a: StoryAction) -> None:
    w.u8(ACTION_KINDS.get(a.kind, 0))
    w.u32(p.intern(a.key))
    w.u32(p.intern(a.text))
    w.f64(a.num)


def _write_choice(w: _Writer, p: StringPool, c: Choice) -> None:
    w.u32(p.intern(c.text))
    w.u32(p.intern(c.target))
    w.u32(p.intern(c.condition))
    w.u16(len(c.actions))
    for a in c.actions:
        _write_action(w, p, a)
    w.u8(1 if c.enabled else 0)


def _write_node(p: StringPool, n: StoryNode) -> bytes:
    w = _Writer()
    w.u32(p.intern(n.id))
    w.u32(p.intern(n.speaker))
    w.u32(p.intern(n.portrait))
    w.u32(p.intern(n.audio))
    w.u32(p.intern(n.bgm))
    w.u32(p.intern(n.font))
    if n.color is not None:
        w.u8(1)
        w.u8(n.color[0] & 0xFF)
        w.u8(n.color[1] & 0xFF)
        w.u8(n.color[2] & 0xFF)
    else:
        w.u8(0)
        w.u8(0)
        w.u8(0)
        w.u8(0)
    w.u16(n.font_size)
    w.f32(n.speed)
    flags = 0
    if n.skip_allowed:
        flags |= FLAG_SKIP_ALLOWED
    if n.bounce:
        flags |= FLAG_BOUNCE
    if n.auto_advance:
        flags |= FLAG_AUTO_ADVANCE
    w.u8(flags)
    w.f32(n.bounce_amp)
    w.f32(n.auto_hold)
    w.u32(p.intern(n.text))
    w.u32(p.intern(n.next))
    w.u32(p.intern(n.ending))
    w.u32(p.intern(n.show_condition))
    w.u16(len(n.actions))
    for a in n.actions:
        _write_action(w, p, a)
    w.u16(len(n.choices))
    for c in n.choices:
        _write_choice(w, p, c)
    return bytes(w.b)


def _write_ending(p: StringPool, e: Ending) -> bytes:
    w = _Writer()
    w.u32(p.intern(e.id))
    w.u32(p.intern(e.title))
    w.u32(p.intern(e.desc))
    w.u8(int(e.tone) & 0xFF)
    w.u32(p.intern(e.achievement))
    w.u16(len(e.actions))
    for a in e.actions:
        _write_action(w, p, a)
    return bytes(w.b)


def encode_story(story: Story) -> bytes:
    """把 Story 编码为 .zsd 二进制。"""
    p = StringPool()
    # 先把 meta 里可能出现的字符串也纳入（meta 整体是 JSON，不进字符串表，
    # 这里仅保证节点/结局字符串在同一池中；meta 单独 JSON 编码）。
    meta_bytes = json.dumps(story.meta, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    nodes_blob = bytearray()
    for nid in story.order:
        body = _write_node(p, story.nodes[nid])
        nodes_blob += struct.pack("<I", len(body))
        nodes_blob += body

    endings_blob = bytearray()
    for eid, e in story.endings.items():
        body = _write_ending(p, e)
        endings_blob += struct.pack("<I", len(body))
        endings_blob += body

    table = p.encode()

    header = struct.pack(
        "<4sHHIIIII",
        MAGIC,
        FORMAT_VERSION,
        0,
        len(story.order),
        len(story.endings),
        len(meta_bytes),
        28 + len(meta_bytes) + len(nodes_blob) + len(endings_blob),  # string table offset
        len(p._list),
    )
    return header + meta_bytes + bytes(nodes_blob) + bytes(endings_blob) + table


# --------------------------------------------------------------------------- #
# 二进制读取
# --------------------------------------------------------------------------- #
class _Reader:
    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.data = data
        self.pos = pos

    def _need(self, n: int) -> None:
        if self.pos + n > len(self.data):
            raise ValueError("zsd 数据截断：需要 %d 字节，剩余 %d" % (n, len(self.data) - self.pos))

    def u8(self) -> int:
        self._need(1)
        v = self.data[self.pos]
        self.pos += 1
        return v

    def u16(self) -> int:
        self._need(2)
        v = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return v

    def u32(self) -> int:
        self._need(4)
        v = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        return v

    def f32(self) -> float:
        self._need(4)
        v = struct.unpack_from("<f", self.data, self.pos)[0]
        self.pos += 4
        return v

    def f64(self) -> float:
        self._need(8)
        v = struct.unpack_from("<d", self.data, self.pos)[0]
        self.pos += 8
        return v

    def take(self, n: int) -> bytes:
        self._need(n)
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def seek(self, pos: int) -> None:
        self.pos = pos


def _read_action(r: _Reader, strings: List[str]) -> StoryAction:
    kind_code = r.u8()
    key = strings[r.u32()]
    text = strings[r.u32()]
    num = r.f64()
    kind = KIND_NAMES.get(kind_code, "set_flag")
    return StoryAction(kind=kind, key=key, text=text, num=num)


def _read_choice(r: _Reader, strings: List[str]) -> Choice:
    c = Choice()
    c.text = strings[r.u32()]
    c.target = strings[r.u32()]
    c.condition = strings[r.u32()]
    n_act = r.u16()
    for _ in range(n_act):
        c.actions.append(_read_action(r, strings))
    c.enabled = r.u8() != 0
    return c


def _read_node(r: _Reader, strings: List[str]) -> StoryNode:
    n = StoryNode(id=strings[r.u32()])
    n.speaker = strings[r.u32()]
    n.portrait = strings[r.u32()]
    n.audio = strings[r.u32()]
    n.bgm = strings[r.u32()]
    n.font = strings[r.u32()]
    color_on = r.u8()
    cr, cg, cb = r.u8(), r.u8(), r.u8()
    if color_on:
        n.color = (cr, cg, cb)
    n.font_size = r.u16()
    n.speed = r.f32()
    flags = r.u8()
    n.skip_allowed = bool(flags & FLAG_SKIP_ALLOWED)
    n.bounce = bool(flags & FLAG_BOUNCE)
    n.auto_advance = bool(flags & FLAG_AUTO_ADVANCE)
    n.bounce_amp = r.f32()
    n.auto_hold = r.f32()
    n.text = strings[r.u32()]
    n.next = strings[r.u32()]
    n.ending = strings[r.u32()]
    n.show_condition = strings[r.u32()]
    n_act = r.u16()
    for _ in range(n_act):
        n.actions.append(_read_action(r, strings))
    n_ch = r.u16()
    for _ in range(n_ch):
        n.choices.append(_read_choice(r, strings))
    return n


def _read_ending(r: _Reader, strings: List[str]) -> Ending:
    e = Ending(id=strings[r.u32()])
    e.title = strings[r.u32()]
    e.desc = strings[r.u32()]
    e.tone = r.u8()
    e.achievement = strings[r.u32()]
    n_act = r.u16()
    for _ in range(n_act):
        e.actions.append(_read_action(r, strings))
    return e


def decode_story(data: bytes) -> Story:
    if len(data) < 28 or data[:4] != MAGIC:
        raise ValueError("不是合法的 .zsd 文件（魔数错误）")
    r = _Reader(data, 4)
    version = r.u16()
    r.u16()  # header flags
    node_count = r.u32()
    ending_count = r.u32()
    meta_len = r.u32()
    table_offset = r.u32()
    str_count = r.u32()
    if version != FORMAT_VERSION:
        raise ValueError("不支持的 zsd 版本: %d（本程序支持 %d）" % (version, FORMAT_VERSION))

    meta_raw = r.take(meta_len)
    try:
        meta = json.loads(meta_raw.decode("utf-8")) if meta_raw else {}
    except Exception:
        meta = {}
    if not isinstance(meta, dict):
        meta = {}

    # 先读字符串表（节点解析需要）。表内第 0 项就是空串，不能再预置。
    tr = _Reader(data, table_offset)
    actual_count = tr.u32()
    strings: List[str] = []
    for _ in range(actual_count):
        blen = tr.u32()
        strings.append(tr.take(blen).decode("utf-8", "replace"))
    if not strings:
        strings = [""]

    # 回到 meta 之后顺序读节点/结局
    r.pos = 28 + meta_len
    story = Story(meta=meta)
    for _ in range(node_count):
        rec_len = r.u32()
        body_start = r.pos
        n = _read_node(r, strings)
        # 兼容前向版本：跳过记录尾部未知字节
        r.pos = body_start + rec_len
        story.nodes[n.id] = n
        story.order.append(n.id)
    for _ in range(ending_count):
        rec_len = r.u32()
        body_start = r.pos
        e = _read_ending(r, strings)
        r.pos = body_start + rec_len
        story.endings[e.id] = e
    return story


def load_story_file(path: str) -> Story:
    with open(path, "rb") as f:
        return decode_story(f.read())

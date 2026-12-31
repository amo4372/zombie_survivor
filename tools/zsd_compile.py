#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把剧情 JSON 源编译成 .zsd 二进制（剧情文本与代码分离）。

用法（在仓库根目录）：
    python3 tools/zsd_compile.py story_source/sample_intro.json
        → assets/story/sample_intro.zsd
    python3 tools/zsd_compile.py --dir story_source --outdir assets/story
    python3 tools/zsd_compile.py --inspect assets/story/sample_intro.zsd

JSON 源结构见 docs/STORY_ZSD_FORMAT.md。编译期会做静态校验：
节点/选项/结局引用不存在、未知动作等都会报错并以非零码退出。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from story_engine.zsd_format import (  # noqa: E402
    Story, StoryNode, Choice, Ending, StoryAction, encode_story, load_story_file,
)


def _action(d: dict) -> StoryAction:
    d = d or {}
    return StoryAction(
        kind=str(d.get("kind", "set_flag")),
        key=str(d.get("key", "") or ""),
        text=str(d.get("text", "") or ""),
        num=float(d.get("num", 0.0) or 0.0),
    )


def _choice(d: dict) -> Choice:
    d = d or {}
    return Choice(
        text=str(d.get("text", "") or ""),
        target=str(d.get("target", "") or ""),
        condition=str(d.get("condition", "") or ""),
        actions=[_action(a) for a in d.get("actions", []) or []],
        enabled=bool(d.get("enabled", True)),
    )


def _color(v):
    if not v:
        return None
    try:
        return (int(v[0]), int(v[1]), int(v[2]))
    except Exception:
        return None


def build_story(data: dict) -> Story:
    story = Story(meta=dict(data.get("meta", {}) or {}))

    for e in data.get("endings", []) or []:
        e = e or {}
        eid = str(e.get("id", ""))
        story.endings[eid] = Ending(
            id=eid,
            title=str(e.get("title", "") or ""),
            desc=str(e.get("desc", "") or ""),
            tone=int(e.get("tone", 0) or 0),
            achievement=str(e.get("achievement", "") or ""),
            actions=[_action(a) for a in e.get("actions", []) or []],
        )

    for n in data.get("nodes", []) or []:
        n = n or {}
        nid = str(n.get("id", ""))
        node = StoryNode(
            id=nid,
            speaker=str(n.get("speaker", "") or ""),
            portrait=str(n.get("portrait", "") or ""),
            audio=str(n.get("audio", "") or ""),
            bgm=str(n.get("bgm", "") or ""),
            font=str(n.get("font", "") or ""),
            color=_color(n.get("color")),
            font_size=int(n.get("font_size", 0) or 0),
            speed=float(n.get("speed", 0.0) or 0.0),
            skip_allowed=bool(n.get("skip_allowed", True)),
            bounce=bool(n.get("bounce", False)),
            bounce_amp=float(n.get("bounce_amp", 0.0) or 0.0),
            auto_advance=bool(n.get("auto_advance", True)),
            auto_hold=float(n.get("auto_hold", 0.0) or 0.0),
            text=str(n.get("text", "") or ""),
            next=str(n.get("next", "") or ""),
            ending=str(n.get("ending", "") or ""),
            show_condition=str(n.get("show_condition", "") or ""),
            actions=[_action(a) for a in n.get("actions", []) or []],
            choices=[_choice(c) for c in n.get("choices", []) or []],
        )
        story.nodes[nid] = node
        story.order.append(nid)
    return story


def compile_file(src: str, dst: str) -> int:
    with open(src, "r", encoding="utf-8") as f:
        data = json.load(f)
    story = build_story(data)
    errs = story.validate()
    if errs:
        print("[失败] %s" % src, file=sys.stderr)
        for e in errs:
            print("   - %s" % e, file=sys.stderr)
        return 1

    blob = encode_story(story)
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with open(dst, "wb") as f:
        f.write(blob)
    n_choice = sum(len(n.choices) for n in story.nodes.values())
    print("[OK] %s -> %s  (%d 节点 / %d 选项 / %d 结局 / %d 字节)"
          % (os.path.relpath(src, ROOT), os.path.relpath(dst, ROOT),
             len(story.order), n_choice, len(story.endings), len(blob)))
    return 0


def inspect(path: str) -> int:
    story = load_story_file(path)
    print("文件: %s" % path)
    print("标题: %s" % story.meta.get("title", ""))
    print("起始: %s   默认速度 %s 字/秒   默认字号 %s"
          % (story.start_id(), story.default_speed(), story.default_font_size()))
    print("节点 %d，结局 %d" % (len(story.order), len(story.endings)))
    for nid in story.order:
        n = story.nodes[nid]
        flags = []
        if not n.skip_allowed:
            flags.append("禁跳")
        if n.bounce:
            flags.append("跳动%.0f" % (n.bounce_amp or story.default_bounce_amp()))
        if n.color:
            flags.append("颜色%s" % (n.color,))
        if n.font:
            flags.append("字体:%s" % n.font)
        if n.portrait:
            flags.append("头像:%s" % n.portrait)
        if n.audio:
            flags.append("语音:%s" % n.audio)
        tag = (" [%s]" % " ".join(flags)) if flags else ""
        print("  - %s  %s: %s%s" % (nid, n.speaker or "?", (n.text or "")[:28], tag))
        for i, c in enumerate(n.choices):
            cond = " 当[%s]" % c.condition if c.condition else ""
            print("      %d. %s -> %s%s" % (i + 1, c.text, c.target or "(结束)", cond))
        if n.ending:
            print("      ★ 结局: %s" % n.ending)
    for eid, e in story.endings.items():
        print("  结局 %s《%s》 tone=%d ach=%s" % (eid, e.title, e.tone, e.achievement))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="剧情 JSON -> .zsd 二进制编译器")
    ap.add_argument("input", nargs="?", help="单个 JSON 源文件")
    ap.add_argument("output", nargs="?", help="输出 .zsd 路径（省略则自动到 assets/story/）")
    ap.add_argument("--dir", help="批量编译目录（所有 *.json）")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "assets", "story"),
                    help="批量输出目录（默认 assets/story）")
    ap.add_argument("--inspect", help="只查看一个 .zsd 的内容")
    args = ap.parse_args(argv)

    if args.inspect:
        return inspect(args.inspect)

    if args.dir:
        rc = 0
        for fn in sorted(os.listdir(args.dir)):
            if fn.endswith(".json"):
                src = os.path.join(args.dir, fn)
                dst = os.path.join(args.outdir, os.path.splitext(fn)[0] + ".zsd")
                rc |= compile_file(src, dst)
        return rc

    if not args.input:
        ap.error("需要提供 JSON 源文件，或使用 --dir")
    src = args.input
    if not os.path.isabs(src):
        src = os.path.join(ROOT, src)
    if args.output:
        dst = args.output
        if not os.path.isabs(dst):
            dst = os.path.join(ROOT, dst)
    else:
        stem = os.path.splitext(os.path.basename(src))[0]
        dst = os.path.join(ROOT, "assets", "story", stem + ".zsd")
    return compile_file(src, dst)


if __name__ == "__main__":
    raise SystemExit(main())

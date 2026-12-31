# -*- coding: utf-8 -*-
"""二进制剧情系统（.zsd）。

- zsd_format：二进制编解码 + 数据模型；
- player：分支/条件/打字机/跳动/结局状态机（无 pygame 依赖）。

作者用 tools/zsd_compile.py 把 story_source/*.json 编译成
assets/story/*.zsd；游戏运行时只读取二进制。
"""
from .zsd_format import (
    Story, StoryNode, Choice, Ending, StoryAction,
    encode_story, decode_story, load_story_file,
    MAGIC, FORMAT_VERSION, ACTION_KINDS,
)
from .player import (
    StoryPlayer, ConditionError, eval_condition,
    action_to_game_effect, choice_game_effects,
)

__all__ = [
    "Story", "StoryNode", "Choice", "Ending", "StoryAction",
    "encode_story", "decode_story", "load_story_file",
    "MAGIC", "FORMAT_VERSION", "ACTION_KINDS",
    "StoryPlayer", "ConditionError", "eval_condition",
    "action_to_game_effect", "choice_game_effects",
]

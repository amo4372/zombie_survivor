# -*- coding: utf-8 -*-
"""zombie_pkg - 游戏逻辑包（由 game.py 拆分，零逻辑改动）
类 Game 聚合 GameCore + 各功能 Mixin，外部 from game import Game 保持兼容。
"""
from .game_core import GameCore, Config, logger, _save_encrypt, _save_decrypt
from .mix_menu import MenuMixin
from .mix_hud import HudMixin
from .mix_input import InputMixin
from .mix_skills import SkillsMixin
from .mix_combat import CombatMixin
from .mix_effects import EffectsMixin
from .mix_playing import PlayingMixin
from .mix_multi import MultiplayerMixin
from .mix_local4 import LocalFourMixin
from .mix_players import PlayerRegistryMixin
from .mix_replay import ReplayMixin
from .mix_feedback import FeedbackMixin
from .mix_records import RecordsMixin
from .mix_shop import ShopMixin
from .mix_story import StoryMixin
from .mix_block import BlockMixin
from .mix_targets import TargetMixin
from .mix_bots import BotMixin
from .mix_net import NetMixin
from .mix_mirror import MirrorMixin
from .mix_soldiers import SoldierMixin
from .mix_worldevents import WorldEventMixin
from .mix_bosskit import BossKitMixin
from .mix_a150 import A150Mixin
from .mix_skill_seal import SkillSealMixin
from .mix_gadgets import GadgetsMixin
from .mix_stealth import StealthMixin
from .mix_spawn import SpawnMixin
from .mix_pets import PetsMixin
from .mix_tutorial import TutorialMixin


class Game(GameCore, PlayerRegistryMixin, ReplayMixin, FeedbackMixin, MenuMixin, HudMixin,
           InputMixin, SkillsMixin, CombatMixin, EffectsMixin, PlayingMixin,
           MultiplayerMixin, LocalFourMixin, RecordsMixin, ShopMixin, StoryMixin,
           BlockMixin, TargetMixin, BotMixin, NetMixin, MirrorMixin,
           SoldierMixin, WorldEventMixin, BossKitMixin, A150Mixin, SkillSealMixin,
           GadgetsMixin, StealthMixin, PetsMixin, SpawnMixin, TutorialMixin,
           ):
    """完整游戏类（聚合拆分后的全部功能 Mixin，逻辑与拆分前等价）

    v2.7.1：插入 PlayerRegistryMixin，提供玩家注册表 / 每玩家上下文 /
    通用钩爪，使所有玩家（P1..P4）与单人模式玩家能力一致。
    """
    pass


__all__ = ["Game", "GameCore", "Config", "logger",
           "_save_encrypt", "_save_decrypt", "PlayerRegistryMixin",
           "ReplayMixin", "FeedbackMixin", "LocalFourMixin"]

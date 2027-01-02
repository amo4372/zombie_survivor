#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全局游戏记录系统 - 记录玩家自开始游玩以来的各项详细记录【兼容旧存档版】"""
# v2.8.9：武器只能抽取，给玩家初始资金用于首抽
INITIAL_COINS = 1200

import json
import os
import datetime
from config import GameMode
from logger import GameLogger
RECORDS_FILE = "game_records.json"
logger = GameLogger()
class GameRecords:
    """全局游戏记录管理器 - 持久化存储所有游戏数据"""
    def __init__(self, base_path="."):
        # v2.0.11：存档统一存入游戏根 data/ 专门文件夹（旧平铺存档自动迁移）
        from zombie_pkg.data_io import get_data_dir, migrate_legacy
        if base_path == ".":
            base_path = os.path.dirname(os.path.abspath(__file__))
        migrate_legacy(base_path, RECORDS_FILE)
        self.file_path = os.path.join(get_data_dir(base_path), RECORDS_FILE)
        self.data = self._load()
        self._ensure_structure()

    def _load(self):
        """从文件加载记录，损坏文件返回空字典，保证不崩溃"""
        try:
            if os.path.exists(self.file_path):
                with open(self.file_path, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            print(f"[RECORDS] 加载记录失败/文件损坏: {e}")
        return {}

    def _save(self):
        """保存记录到文件"""
        try:
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[RECORDS] 保存记录失败: {e}")

    def save(self):
        """v2.9.43：对外公开的落盘入口。

        旧版只有私有 `_save()`，而 `mix_replay._register_saved_replay` 用
        `hasattr(records, 'save')` 判断是否落盘 —— 判定永远为 False，
        所以"保存的回放"只活在内存的 `records.data` 里，**重启游戏就没了**。
        这是回放丢失的根因，不是文件没写（.zsr 一直在 replays/saved/）。
        """
        self._save()

    def _ensure_structure(self):
        """
        【兼容旧存档】只补缺失字段，不覆盖旧存档已有数据
        不会重置玩家已解锁成就、统计数据
        """
        defaults = {
            # === 基础统计 ===
            "total_games_played": 0,
            "total_play_time_seconds": 0,
            "total_play_time_formatted": "0:00:00",
            "first_play_date": None,
            "last_play_date": None,
            # === 最高记录 ===
            "best_score": 0,
            "best_score_date": None,
            "best_level": 0,
            "best_level_date": None,
            "best_time_survived": 0,
            "best_time_survived_date": None,
            "best_kills_single_game": 0,
            "best_kills_date": None,
            # === 累计统计 ===
            "total_kills": 0,
            "total_deaths": 0,
            "total_level_ups": 0,
            "total_skills_upgraded": 0,
            "total_weapons_collected": 0,
            "total_items_collected": 0,
            "total_exp_collected": 0,
            "total_damage_dealt": 0,
            "total_damage_taken": 0,
            "total_shots_fired": 0,
            "total_skills_used": 0,
            "total_dashes": 0,
            "total_bashes": 0,
            "total_grapples": 0,
            # === 敌人击杀统计 ===
            "kills_by_type": {
                "zombie_normal": 0,
                "zombie_fast": 0,
                "zombie_tank": 0,
                "zombie_ranged": 0,
                "zombie_exploder": 0,
                "zombie_crawler": 0,
                "zombie_splitter": 0,
                "zombie_shield": 0,
                "zombie_healer": 0,
                "zombie_phantom": 0,
                "boss_long": 0,
                "boss_xiang": 0,
            },
            # === 武器使用统计 ===
            "weapon_usage": {
                "pistol": 0,
                "rifle": 0,
                "shotgun": 0,
                "sniper": 0,
                "machine_gun": 0,
                "rocket_launcher": 0,
                "flamethrower": 0,
                "crossbow": 0,
                "grenade_launcher": 0,
                "plasma_rifle": 0,
                "railgun": 0,
                "minigun": 0,
                "double_barrel": 0,
            },
            # === 技能使用统计 ===
            "skill_usage": {
                "dash": 0,
                "grenade": 0,
                "turret": 0,
                "airstrike": 0,
                "shield_bash": 0,
                "grapple_pull": 0,
                "time_slow": 0,
                "overload": 0,
                "riot_gear": 0,
                "steel_will": 0,
                "blink": 0,
                "black_hole": 0,
                "ice_nova": 0,
                "chain_lightning": 0,
                "berserk": 0,
                "phantom_strike": 0,
                "medic_pod": 0,
                "shockwave": 0,
            },
            # === 结局统计 ===
            "endings": {
                # v2.13.0 新主线四结局
                "broadcast_truth": 0,
                "hive_pact": 0,
                "purge_order": 0,
                "silence": 0,
                # 旧版结局键保留，兼容旧存档
                "perfect": 0,
                "save_friends": 0,
                "save_long": 0,
                "save_xiang": 0,
                "save_wang": 0,
                "tragic": 0,
                "kill_both": 0,
                "let_go": 0,
            },
            # === 难度统计 ===
            "games_by_difficulty": {
                "简单": 0,
                "普通": 0,
                "困难": 0,
                "地狱": 0,
            },
            # === 模式统计 ===
            "games_by_mode": {
                "timed": 0,
                "endless": 0,
            },
            # === 历史记录（最近50局）===
            "game_history": [],
            # === 成就【带分组+隐藏标记】 ===
            "achievements": {
                # 战斗
                "first_blood": {"unlocked": False, "desc": "首次击杀", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '完成你的第一次击杀。这是所有幸存者的起点，也是你与这座沦陷之城的第一段对话。'},
                "zombie_slayer": {"unlocked": False, "desc": "累计击杀100只僵尸", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '累计击杀100只僵尸。它们步履蹒跚却永不停歇，学会用走位与武器效率清理尸群。'},
                "zombie_hunter": {"unlocked": False, "desc": "累计击杀1000只僵尸", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '累计击杀1000只僵尸。当尸潮成为日常，你就真正理解了这座城市的生存法则。'},
                "zombie_destroyer": {"unlocked": False, "desc": "累计击杀10000只僵尸", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 1.5,
                    "detail": '累计击杀10000只僵尸。你已经不是幸存者，而是这座城市的清道夫——尸潮在你面前只是数字。'},
                "boss_slayer": {"unlocked": False, "desc": "累计击杀10个Boss", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 1.5,
                    "detail": '累计击杀10个Boss。每个Boss都有独特的技能与弱点，观察前摇、抓准输出窗口是制胜关键。'},
                "dragon_hunter": {"unlocked": False, "desc": "累计击杀龙某5次", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '累计击杀龙某5次。这位老朋友每次登场都带来新的压迫感，记住他的招式节奏就能找到破绽。'},
                "xiang_hunter": {"unlocked": False, "desc": "累计击杀向某5次", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '累计击杀向某5次。向某的连招凶悍，但每一次硬直都是你的机会。'},
                "centurion": {"unlocked": False, "desc": "单局击杀超过100只", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '单局击杀超过100只僵尸。高效输出与弹药管理缺一不可，让每一发子弹都物有所值。'},
                "crit_master": {"unlocked": False, "desc": "累计打出500次暴击", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '累计打出500次暴击。暴击率、暴击伤害与命中弱点的组合，能把伤害数字推上新的高度。'},
                "damage_deal_500k": {"unlocked": False, "desc": "累计造成50万伤害", "date": None, "group":"战斗", "hidden":False,
                    "detail": '累计造成50万点伤害。伤害总量是武器、技能与附魔体系综合实力的体现。'},
                "gunner": {"unlocked": False, "desc": "累计射击10000发子弹", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '累计射击10000发子弹。持续的火力输出是清理尸群的基础，但换弹时机同样决定生死。'},
                "tough_guy": {"unlocked": False, "desc": "累计承受20万伤害", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '累计承受20万点伤害。挨打也是生存的一部分——格挡、护甲与减伤词条能让你站得更久。'},
                "wang_slayer": {"unlocked": False, "desc": "击败王某（Boss）", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '击败王某（Boss）。这位既持枪又挥舞死神镰刀的强敌，需要你同时应对远程火力与近战刀锋。'},
                "falsegod_witness": {"unlocked": False, "desc": "见证伪神降临", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '见证伪神降临。时间与空间的主宰带着四位使徒走入战场，这一眼足以写进幸存者的噩梦。'},
                "falsegod_slayer": {"unlocked": False, "desc": "击败伪神", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 2.0,
                    "detail": '击败伪神。先斩断四位使徒的锚，再在绿圈与红圈之间求生，最后把子弹送进神的伤口。'},
                "apostle_hunter": {"unlocked": False, "desc": "令4位伪神使徒同时沉睡", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 1.0,
                    "detail": '令4位伪神使徒同时沉睡。使徒无法被彻底击杀，只能把它们的血量打到归零使其沉睡；每沉睡一位，伪神都会承受反噬，且技能封印会随之解开四分之一。'},
                "apostle_revive_witness": {"unlocked": False, "desc": "见证沉睡使徒复苏", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '见证沉睡的伪神使徒重新苏醒。它们会在一段时间后集体复苏，封印也会随之重新收紧——趁它们沉睡时输出伪神。'},
                "map_complete": {"unlocked": False, "desc": "通关全部故事地图", "date": None, "group":"剧情", "hidden":False, "coef_threshold": 0,
                    "detail": '通关全部故事地图。从岚川大学到零号设施，五张大地图、五种视角，等你一路走完。'},
                "coin_rich": {"unlocked": False, "desc": "累计获得1000金币", "date": None, "group":"财富", "hidden":False, "coef_threshold": 0,
                    "detail": '累计获得1000金币。金币来自击杀、宝箱与挑战结算，是解锁武器与角色的硬通货。'},
                "combo_master": {"unlocked": False, "desc": "解锁3个组合技", "date": None, "group":"技能", "hidden":False, "coef_threshold": 0,
                    "detail": '解锁3个组合技。组合技在特定技能搭配下激活，多尝试不同的技能组合会发现惊喜。'},
                # 生存
                "survivor": {"unlocked": False, "desc": "存活超过5分钟", "date": None, "group":"生存", "hidden":False, "coef_threshold": 0,
                    "detail": '存活超过5分钟。适应移动、走位与道具节奏，跨过生存的第一道门槛。'},
                "veteran": {"unlocked": False, "desc": "存活超过15分钟", "date": None, "group":"生存", "hidden":False, "coef_threshold": 0,
                    "detail": '存活超过15分钟。尸潮一波接一波，合理规划弹药与技能冷却才能走得够远。'},
                "legend": {"unlocked": False, "desc": "存活超过30分钟", "date": None, "group":"生存", "hidden":False, "coef_threshold": 1.8,
                    "detail": '存活超过30分钟。长时间的拉锯战考验耐力与资源管理，真正的传奇只在坚持者中诞生。'},
                # 新增死亡成就
                "die_1": {"unlocked": False, "desc": "首次阵亡", "date": None, "group": "生存", "hidden": False,
                    "detail": '首次阵亡。死亡不是终点——从失败中总结，下一次会走得更远。'},
                "die_10": {"unlocked": False, "desc": "累计阵亡10次", "date": None, "group": "生存", "hidden": False,
                    "detail": '累计阵亡10次。每一次倒下都在教你避开同样的陷阱。'},
                "die_100": {"unlocked": False, "desc": "累计阵亡100次", "date": None, "group": "生存", "hidden": False,
                    "detail": '累计阵亡100次。你已经与死亡交手过百次，却依然选择站起来。'},
                "die_1000": {"unlocked": False, "desc": "累计阵亡1000次", "date": None, "group": "生存", "hidden": False,
                    "detail": '累计阵亡1000次。连死神都记住了你的名字，这本身就是一种成就。'},
                "die_10000": {"unlocked": False, "desc": "累计阵亡10000次", "date": None, "group": "生存", "hidden": False,
                    "detail": '累计阵亡10000次。你对这座城市的了解，已经超越了绝大多数仍活着的人。'},
                "horde_survivor_5": {"unlocked": False, "desc": "累计挺过5波尸潮", "date": None, "group":"生存", "hidden":False,
                    "detail": '累计挺过5波尸潮。尸潮期间怪物密集刷新，善用范围武器与技能守住阵地。'},
                "horde_survivor_20": {"unlocked": False, "desc": "累计挺过20波尸潮", "date": None, "group":"生存", "hidden":False,
                    "detail": '累计挺过20波尸潮。尸潮的规模与Boss强度逐波上升，你已经是尸潮的常客。'},
                "untouchable": {"unlocked": False, "desc": "单局不受伤通关", "date": None, "group":"生存", "hidden":False, "coef_threshold": 0,
                    "detail": '单局不受伤通关。极限挑战：格挡、走位、道具与运气缺一不可。'},
                "iron_will": {"unlocked": False, "desc": "地狱难度存活8分钟以上", "date": None, "group":"生存", "hidden":False, "coef_threshold": 2.5,
                    "detail": '地狱难度存活8分钟以上。地狱前8分钟资源最匮乏，活下来本身就是胜利。'},
                "speedrunner": {"unlocked": False, "desc": "争分夺秒模式10分钟内完成挑战", "date": None, "group":"生存", "hidden":False, "coef_threshold": 0,
                               "detail": "在争分夺秒模式中，从开局到结算（主动结算或倒计时结束）在10分钟内完成挑战。速战速决，不恋战也是一种战术。"},
                
                # 技能武器
                "skill_master": {"unlocked": False, "desc": "单局升级技能20次", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '单局升级技能20次。击杀与拾取经验加速升级，每局都是一次技能体系的构建之旅。'},
                "weapon_collector": {"unlocked": False, "desc": "单局收集所有武器类型", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '单局收集所有武器类型。开局武器选择之外，宝箱与掉落会带来更多武器。'},
                "shield_master": {"unlocked": False, "desc": "累计格挡100次攻击", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '累计格挡100次攻击。格挡时机决定成败，卡准时机格挡能大幅削减伤害。'},
                "grapple_master": {"unlocked": False, "desc": "累计使用钩爪50次", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '累计使用钩爪50次。钩爪既能勾取敌人，也能自我拉拽，是位移与控场的神器。'},
                "berserker": {"unlocked": False, "desc": "累计使用狂暴10次", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '累计使用狂暴10次。狂暴期间攻速与伤害提升，但也要留意承受的代价。'},
                "full_armory": {"unlocked": False, "desc": "解锁全部武器", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '解锁全部武器。武器库的完整度，象征你的财力与探索深度。'},
                "no_skill_challenge": {"unlocked": False, "desc": "单局不使用任何主动技能存活10分钟", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '单局不使用任何主动技能存活10分钟。纯粹依靠走位与枪法，向自己证明基本功。'},
                # 结局挑战
                "millionaire": {"unlocked": False, "desc": "单局得分超过100万", "date": None, "group":"结局挑战", "hidden":False, "coef_threshold": 0,
                    "detail": '单局得分超过100万。连杀、精英怪与Boss击杀是高分来源，保持节奏冲向百万大关。'},
                "truth_ending": {"unlocked": False, "desc": "达成「所有人都听见了半句话」", "date": None, "group":"结局挑战", "hidden":False, "coef_threshold": 0.0,
                    "detail": '向所有联盟广播真相。信号只持续了三秒，但足够让一些人开始追问。'},
                "hive_pact_ending": {"unlocked": False, "desc": "达成「归民自治区」", "date": None, "group":"结局挑战", "hidden":False, "coef_threshold": 0.0,
                    "detail": '以岚川军官身份与归民签署停火。你被宣布阵亡，但边境多了一座不向任何国家纳税的城市。'},
                "purge_ending": {"unlocked": False, "desc": "达成「净化之后」", "date": None, "group":"结局挑战", "hidden":False, "coef_threshold": 0.0,
                    "detail": '执行净化指令。九席沉默，赫尔维亚的接种者也一起倒下，战争换了一个名字继续。'},
                "silence_ending": {"unlocked": False, "desc": "达成「静默档案」", "date": None, "group":"结局挑战", "hidden":False, "coef_threshold": 0.0,
                    "detail": '销毁档案，关闭零号井。没有人知道地下有什么，但有人替你保留了第九席。'},
                "perfect_ending": {"unlocked": False, "desc": "达成旧版完美结局", "date": None, "group":"结局挑战", "hidden":True, "coef_threshold": 2.0,
                    "detail": '旧版故事线的完美结局，保留给经历过旧剧情的玩家。'},
                "all_endings": {"unlocked": False, "desc": "达成所有结局", "date": None, "group":"结局挑战", "hidden":False, "coef_threshold": 2.5,
                    "detail": '达成所有结局。故事模式的多分支选择通向不同结局，集齐它们等于读完整个故事。'},
                # === Buff/新机制相关成就 ===
                "turret_master": {"unlocked": False, "desc": "单局部署10个自动炮塔", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '单局部署10个自动炮塔。炮塔是可靠的自动火力点，部署位置决定清场效率。'},
                "chest_opener": {"unlocked": False, "desc": "单局开启5个宝箱", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '单局开启5个宝箱。宝箱散落在地图各处，打开它们能获得武器、弹药与道具补给。'},
                "ice_sculptor": {"unlocked": False, "desc": "单局冻结30个敌人", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '单局冻结30个敌人。冰霜附魔或冰冻技能能让尸群减速，冻结状态下处理起来更安全。'},
                "poison_master": {"unlocked": False, "desc": "单局用毒素击杀30个敌人", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '单局用毒素击杀30个敌人。剧毒持续伤害会慢慢啃噬敌人，配合风筝打法效果拔群。'},
                "purifier": {"unlocked": False, "desc": "累计使用净化技能10次", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '累计使用净化技能10次。净化能清除负面效果，是面对毒圈与Debuff时的保命手段。'},
                "war_crier": {"unlocked": False, "desc": "战吼状态下累计击杀50个敌人", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0,
                    "detail": '战吼状态下累计击杀50个敌人。战吼提升团队战力，吼声过后就是收割时间。'},
                "vaccine_hunter": {"unlocked": False, "desc": "限时模式击败Boss获得疫苗", "date": None, "group":"结局挑战", "hidden":False, "coef_threshold": 0,
                    "detail": '限时模式击败Boss获得疫苗。疫苗是击败Boss后的珍贵战利品，别错过。'},
                "elemental_master": {"unlocked": False, "desc": "同时拥有火焰、冰霜、剧毒三种附魔", "date": None, "group":"技能武器", "hidden":False, "coef_threshold": 0,
                    "detail": '同时拥有火焰、冰霜、剧毒三种附魔。三种元素附魔叠加，让每一发子弹都附带复合效果。'},
                # 隐藏趣味成就
                "fire_and_ice": {"unlocked": False, "desc": "冰火双修：同时拥有火焰和冰霜附魔", "date": None, "group":"隐藏", "hidden":True, "coef_threshold": 0,
                    "detail": '同时拥有火焰和冰霜附魔。冰火双修，温度差本身就是一种杀伤力。'},
                "debuff_collector": {"unlocked": False, "desc": "debuff收藏家：同时受到5种不同负面效果", "date": None, "group":"隐藏", "hidden":True, "coef_threshold": 0,
                    "detail": '同时受到5种不同负面效果。被燃烧、冰冻、中毒、流血与减速同时缠身还活下来，你比它们都硬。'},
                "five_debuffs": {"unlocked": False, "desc": "五毒俱全：同时被冰冻/燃烧/剧毒/恐惧/眩晕缠身", "date": None, "group":"隐藏", "hidden":True, "coef_threshold": 0,
                    "detail": '同一时刻身上同时挂着冰冻、燃烧、剧毒、恐惧与眩晕五种状态。硬控与持续伤害齐活，还能站着就是传奇（恶搞成就）。'},
                "burning_survivor": {"unlocked": False, "desc": "浴火重生：在燃烧状态下存活60秒", "date": None, "group":"隐藏", "hidden":True, "coef_threshold": 0,
                    "detail": '在燃烧状态下存活60秒。烈火焚身仍不退却，浴火重生。'},
                "bleeding_warrior": {"unlocked": False, "desc": "浴血奋战：在流血状态下击杀20个敌人", "date": None, "group":"隐藏", "hidden":True, "coef_threshold": 0,
                    "detail": '在流血状态下击杀20个敌人。以血还血，把伤痛化作杀戮的燃料。'},
                # 隐藏成就示例
                "secret_zombie": {"unlocked": False, "desc": "发现秘密僵尸", "date": None, "group":"隐藏", "hidden":True, "coef_threshold": 0,
                               "detail": "在地图的某个隐秘角落，藏着一只与众不同的僵尸。它不会主动攻击你，但当你与它对视，会解锁一段隐藏剧情。多逛逛地图的边角，也许会有意外发现。"},
                # === 争分夺秒成就（v2.2.0）===
                "race_first_win": {"unlocked": False, "desc": "争分夺秒首次完成挑战", "date": None, "group":"争分夺秒", "hidden":False, "coef_threshold": 0,
                    "detail": '争分夺秒模式首次完成挑战。击杀怪物可以增加倒计时，活到结算就是胜利。'},
                "race_5_wins": {"unlocked": False, "desc": "争分夺秒累计完成5次挑战", "date": None, "group":"争分夺秒", "hidden":False, "coef_threshold": 0,
                    "detail": '争分夺秒模式累计完成5次挑战。每一次主动结算或倒计时结束都会计入。'},
                "race_100_kills": {"unlocked": False, "desc": "争分夺秒单局击杀100个敌人", "date": None, "group":"争分夺秒", "hidden":False, "coef_threshold": 0,
                    "detail": '争分夺秒单局击杀100个敌人。击杀回馈时间，越杀越有时间，节奏是胜负手。'},
                "race_30k_score": {"unlocked": False, "desc": "争分夺秒单局得分达到30000", "date": None, "group":"争分夺秒", "hidden":False, "coef_threshold": 0,
                    "detail": '争分夺秒单局得分达到30000。连杀与精英击杀带来高分，冲击排行榜前列。'},
                # === 地狱难度成就（v2.5.2）===
                "hell_clear": {"unlocked": False, "desc": "地狱难度通关任意地图", "date": None, "group":"地狱", "hidden":False, "coef_threshold": 2.5,
                               "detail": "在最高难度的地狱模式中，面对成倍血量与伤害的尸群仍然坚持到通关。这是对操作与配装的全方位考验，只有真正的幸存者才能做到。"},
                "hell_boss": {"unlocked": False, "desc": "地狱难度击败任意Boss", "date": None, "group":"地狱", "hidden":False, "coef_threshold": 2.0,
                              "detail": "地狱难度下 Boss 的血量与技能强度大幅提升。在弹幕、召唤与软性限制圈的夹击中找到输出窗口并完成击杀。"},
                "hell_survivor": {"unlocked": False, "desc": "地狱难度存活3分钟", "date": None, "group":"地狱", "hidden":False, "coef_threshold": 1.5,
                                  "detail": "地狱难度下普通僵尸的伤害都足以致命。在资源匮乏的开局前3分钟活下来，意味着你掌握了走位、格挡与道具利用的精髓。"},
                # === v2.6.0 极限挑战成就 ===
                "hell_no_damage": {"unlocked": False, "desc": "地狱难度单局不受伤通关", "date": None, "group":"极限挑战", "hidden":False, "coef_threshold": 3.0,
                                   "detail": "在地狱难度下完成一次不受伤通关。这是极限中的极限，需要完美的走位、格挡时机和对敌人攻击模式的深刻理解。"},
                "hell_boss_all": {"unlocked": False, "desc": "地狱难度击败全部6种Boss", "date": None, "group":"极限挑战", "hidden":False, "coef_threshold": 3.5,
                                  "detail": "在地狱难度下击败龙某、向某、白垩-7、第一执政、铁砧壁垒 T-04 和王某。每一位Boss都是地狱级别的考验，集齐它们证明你是真正的末日王者。"},
                "hell_speed_clear": {"unlocked": False, "desc": "地狱难度10分钟内通关", "date": None, "group":"极限挑战", "hidden":False, "coef_threshold": 3.0,
                                   "detail": "在地狱难度下10分钟内通关任意地图。极速清场需要极高的输出效率和完美的资源管理，是速度与实力的双重证明。"},
                "hell_1v5": {"unlocked": False, "desc": "地狱难度单局击败5个Boss", "date": None, "group":"极限挑战", "hidden":False, "coef_threshold": 3.0,
                             "detail": "在地狱难度单局内击败5个不同的Boss。连续的高强度战斗考验耐力、配装和临场应变，是真正的极限挑战。"},
                "pvp_zone_winner": {"unlocked": False, "desc": "PvP模式在毒圈外击杀敌人", "date": None, "group":"极限挑战", "hidden":False, "coef_threshold": 2.0,
                                    "detail": "在PvP或PvPvE模式中，站在毒圈外成功击杀圈内的敌人。利用毒圈作为战术优势，是高手的博弈。"},
                "race_hell_100k": {"unlocked": False, "desc": "地狱难度争分夺秒单局10万分", "date": None, "group":"极限挑战", "hidden":False, "coef_threshold": 3.5,
                                   "detail": "在地狱难度的争分夺秒模式下单局得分突破10万。地狱难度下怪物更强、资源更少，能拿到10万分已是传奇。"},
                # === 争分夺秒进阶成就（v2.5.2）===
                "race_10_wins": {"unlocked": False, "desc": "争分夺秒累计完成10次挑战", "date": None, "group":"争分夺秒", "hidden":False, "coef_threshold": 0,
                                 "detail": "在争分夺秒模式中累计完成（主动结算或倒计时结束）10次挑战。每一次结算都会把最高积分写入排行榜。"},
                "race_200_kills": {"unlocked": False, "desc": "争分夺秒单局击杀200个敌人", "date": None, "group":"争分夺秒", "hidden":False, "coef_threshold": 0,
                                   "detail": "争分夺秒单局内击杀200个敌人。合理安排武器轮换与技能冷却，让尸潮成为你的加分机器。"},
                "race_60k_score": {"unlocked": False, "desc": "争分夺秒单局得分达到60000", "date": None, "group":"争分夺秒", "hidden":False, "coef_threshold": 0,
                                   "detail": "争分夺秒单局得分突破60000。击杀不同敌人获得不同分数，保持连杀节奏才能冲击高分榜。"},
                # === 多人模式成就（v2.5.2）===
                "mp_first_win": {"unlocked": False, "desc": "多人模式首次取得胜利", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                                 "detail": "在任何多人模式（合作或对战）中首次获胜。与队友并肩作战，或在一场阵营对决中活到最后。"},
                # === v2.8.8 军械库 / 老虎机 / 观战 ===
                "castle_survived": {"unlocked": False, "desc": "易位余生：在王车易位的禁用效果下存活", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0},
                "gacha_first": {"unlocked": False, "desc": "军械补给：首次从军械库抽取武器", "date": None, "group":"收集", "hidden":False, "coef_threshold": 0},
                "gacha_legend": {"unlocked": False, "desc": "传说入库：抽到传说品质武器", "date": None, "group":"收集", "hidden":False, "coef_threshold": 0},
                "slot_jackpot": {"unlocked": False, "desc": "头奖：老虎机三轴全中", "date": None, "group":"收集", "hidden":False, "coef_threshold": 0},
                "spectator": {"unlocked": False, "desc": "旁观者：合作模式观战队友并见证其获胜", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0},
                "fearless_10s": {"unlocked": False, "desc": "十秒无畏：单次无畏冲锋持续满10秒", "date": None, "group":"战斗", "hidden":False, "coef_threshold": 0},
                "mp_team_win": {"unlocked": False, "desc": "合作模式通关一场战斗", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                                "detail": "合作（nPvE）模式下与队友配合通关任意一场战斗。救援倒地队友、共享资源，才能走得更远。"},
                "mp_pvp_win": {"unlocked": False, "desc": "PvP 对战阵营获胜", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                               "detail": "在 PvP 或 PvPvE 模式中，让己方阵营成为最后一个存活/积分最高的阵营。注意敌方位置揭示的窗口期。"},
                "mp_rescue_10": {"unlocked": False, "desc": "累计救援队友10次", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                                 "detail": "在多人模式中累计将倒地队友救起10次。救援会被怪物打断，先清场再施救是铁律。"},
                # === v2.22.13 救援系列成就 ===
                "rescue_a150_hook": {"unlocked": False, "desc": "千钧一钩", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                                 "detail": "队友被 A-150 的猎钩锁住、即将被拖走时，及时用钩爪把他拉回。"},
                "rescue_soldier": {"unlocked": False, "desc": "火线救兵", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                                 "detail": "机动支援士兵在你倒地后扑上来，把你从鬼门关拖了回来。"},
                "rescue_medic_pod": {"unlocked": False, "desc": "战地仁心", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                                 "detail": "战地医疗舱（医疗机器人）赶到倒地队友身边，将其救起。"},
                "rescue_falsegod": {"unlocked": False, "desc": "与神抢人", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                                 "detail": "队友被困在使徒的原地处决读条圈里，你在处决落下前用钩爪把他钩出死亡范围。"},
                "friendly_grapple": {"unlocked": False, "desc": "友军之钩", "date": None, "group":"多人", "hidden":True, "coef_threshold": 0,
                                 "detail": "没有任何危险的时候，莫名其妙被队友的钩爪勾中了。"},
                "mp_10_games": {"unlocked": False, "desc": "累计游玩10局多人模式", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                                "detail": "累计参与10局多人模式（同屏多人）。每局都会计入统计。"},
                "mp_vehicle": {"unlocked": False, "desc": "多人模式乘坐队友载具", "date": None, "group":"多人", "hidden":False, "coef_threshold": 0,
                               "detail": "靠近同阵营队友召唤的大运载具，按下技能按钮上车成为乘客。在载具上你仍可射击与使用技能。"},
            },
            # === 杂项统计 ===
            "total_shield_blocks": 0,
            "total_horde_survived": 0,
            "total_critical_hits": 0,
            "total_dodge_count": 0,
            "total_life_steal_heal": 0,
            "highest_combo_kills": 0,
            # === 金币（积分另一形式，用于购买武器/角色/升级）===
            "coins": INITIAL_COINS,   # v2.8.9：初始资金，用于抽取初始武器
            "total_coins_earned": 0,
            # === 争分夺秒排行榜（v2.2.0）：历次挑战记录，取最高分 ===
            "race_leaderboard": [],
            "race_best_score": 0,
            "race_wins": 0,
            "race_total_runs": 0,
            # === 多人模式统计（v2.5.2）===
            "mp_games": 0,
            "mp_wins": 0,
            "mp_pvp_wins": 0,
            "mp_rescues": 0,
            "mp_rides": 0,
            # === 局外武器解锁/升级：{weapon_name: {"unlocked": bool, "level": int}} ===
            "owned_weapons": {},
            # === 角色解锁/升级：{char_name: {"unlocked": bool, "level": int}} ===
            "owned_characters": {},
            # === 地图解锁（故事模式）：{map_name: {"unlocked": bool, "cleared": bool}} ===
            "unlocked_maps": {},
            # === 是否击败王某（Boss），解锁死神镰刀购买 ===
            "defeated_wang": False,
            # === 已解锁组合技 ===
            "combo_unlocked": [],
            # === 故事模式剧情收集 ===
            "collected_story": [],
            # === 永久符文（跨局生效，可升级）：{rune_name: level} ===
            "permanent_runes": {},
        }

        # 顶层key：只补缺失，不覆盖旧数据
        for top_key, default_val in defaults.items():
            if top_key not in self.data:
                self.data[top_key] = default_val

        # v2.13.0：旧存档的 endings 是旧键集合，必须把新四结局键补进去
        if isinstance(self.data.get("endings"), dict):
            for _ek, _ev in defaults["endings"].items():
                self.data["endings"].setdefault(_ek, _ev)

        # 成就单独兼容：旧存档已有成就key，只补group/hidden，不覆盖unlocked/date
        ach_defaults = defaults["achievements"]
        if "achievements" not in self.data:
            self.data["achievements"] = ach_defaults
        else:
            for ach_key, def_data in ach_defaults.items():
                if ach_key not in self.data["achievements"]:
                    # 新成就key直接完整写入
                    self.data["achievements"][ach_key] = def_data
                else:
                    old = self.data["achievements"][ach_key]
                    # 只补缺失字段，保留旧存档unlocked、date、desc
                    for fill_k in ["group", "hidden", "coef_threshold", "detail"]:
                        if fill_k not in old:
                            # v2.5.6 修复：coef_threshold 必须是数值——
                            # 旧逻辑用 "" 兜底，导致旧存档里 coef_threshold=""，
                            # 结算时 `coef_threshold > 0` 抛 TypeError（每局结束必崩）
                            if fill_k == "coef_threshold":
                                old[fill_k] = def_data.get(fill_k, 0)
                            else:
                                old[fill_k] = def_data.get(fill_k, "")

            # v2.22.7：双子 Boss（郑某/惠某）已整体移除，清掉旧存档里的对应成就
            for _gone in ("twin_boss_meet", "twin_boss_slain"):
                self.data["achievements"].pop(_gone, None)

        self._save()

    def get_grouped_achievements(self, show_hidden_unlocked_only=True):
        """
        获取分组成就，兼容旧存档缺失group/hidden字段
        show_hidden_unlocked_only: True -> 未解锁的隐藏成就过滤
        """
        ach = self.data["achievements"]
        groups = {}
        for key, data in ach.items():
            # 旧存档兜底默认值
            g = data.get("group", "其他")
            h = data.get("hidden", False)
            unlocked = data.get("unlocked", False)
            if h and (not unlocked) and show_hidden_unlocked_only:
                continue
            if g not in groups:
                groups[g] = []
            groups[g].append((key, data))
        return groups

    def get_achievement_progress(self, key):
        """
        获取成就进度，返回 (current, target)；无法量化的成就返回 None。
        已解锁成就返回 (target, target) 即 100%。
        """
        ach = self.data["achievements"].get(key)
        if not ach:
            return None
        if ach.get("unlocked", False):
            # 已解锁直接返回满进度
            targets = {
                "first_blood": 1, "zombie_slayer": 100, "zombie_hunter": 1000,
                "falsegod_witness": 1, "falsegod_slayer": 1, "apostle_hunter": 4,
                "apostle_revive_witness": 1,
                "zombie_destroyer": 10000, "boss_slayer": 10, "dragon_hunter": 5,
                "xiang_hunter": 5, "centurion": 100, "crit_master": 500,
                "damage_deal_500k": 500000, "gunner": 10000, "tough_guy": 200000,
                "survivor": 300, "veteran": 900, "legend": 1800,
                "horde_survivor_5": 5, "horde_survivor_20": 20,
                "shield_master": 100, "grapple_master": 50, "berserker": 10,
                "millionaire": 1000000, "perfect_ending": 1, "all_endings": 4,
                "truth_ending": 1, "hive_pact_ending": 1, "purge_ending": 1, "silence_ending": 1,
                "untouchable": 1, "iron_will": 480, "speedrunner": 1,
                "skill_master": 20, "weapon_collector": 13, "full_armory": 13,
                "no_skill_challenge": 1, "secret_zombie": 1,
                "race_first_win": 1, "race_5_wins": 5, "race_100_kills": 100, "race_30k_score": 30000,
            }
            t = targets.get(key, 1)
            return (t, t)
        d = self.data
        _kbt = d.get("kills_by_type", {}) or {}
        _su = d.get("skill_usage", {}) or {}
        _end = d.get("endings", {}) or {}
        progress_map = {
            # 战斗 - 累计类
            "first_blood": (d.get("total_kills", 0), 1),
            "zombie_slayer": (d.get("total_kills", 0), 100),
            "zombie_hunter": (d.get("total_kills", 0), 1000),
            "zombie_destroyer": (d.get("total_kills", 0), 10000),
            "boss_slayer": (_kbt.get("boss_long", 0) + _kbt.get("boss_xiang", 0), 10),
            "dragon_hunter": (_kbt.get("boss_long", 0), 5),
            "xiang_hunter": (_kbt.get("boss_xiang", 0), 5),
            "falsegod_witness": (1 if _kbt.get("boss_falsegod", 0) or _kbt.get("apostle_falsegod", 0) else 0, 1),
            "falsegod_slayer": (_kbt.get("boss_falsegod", 0), 1),
            "apostle_hunter": (d.get("apostle_max_concurrent_sleep", 0), 4),
            "apostle_revive_witness": (d.get("apostle_revive_count", 0), 1),
            "crit_master": (d.get("total_critical_hits", 0), 500),
            "damage_deal_500k": (d.get("total_damage_dealt", 0), 500000),
            "gunner": (d.get("total_shots_fired", 0), 10000),
            "tough_guy": (d.get("total_damage_taken", 0), 200000),
            # 生存 - 用历史最佳
            "survivor": (d.get("best_time_survived", 0), 300),
            "veteran": (d.get("best_time_survived", 0), 900),
            "legend": (d.get("best_time_survived", 0), 1800),
            # 新增死亡进度
            "die_1": (self.data.get("total_deaths", 0), 1),
            "die_10": (self.data.get("total_deaths", 0), 10),
            "die_100": (self.data.get("total_deaths", 0), 100),
            "die_1000": (self.data.get("total_deaths", 0), 1000),
            "die_10000": (self.data.get("total_deaths", 0), 10000),
            "horde_survivor_5": (d.get("total_horde_survived", 0), 5),
            "horde_survivor_20": (d.get("total_horde_survived", 0), 20),
            # 技能武器
            "shield_master": (d.get("total_shield_blocks", 0), 100),
            "grapple_master": (d.get("total_grapples", 0), 50),
            "berserker": (_su.get("berserk", 0), 10),
            # 结局挑战
            "millionaire": (d.get("best_score", 0), 1000000),
            "perfect_ending": (_end.get("perfect", 0), 1),
            "truth_ending": (_end.get("broadcast_truth", 0), 1),
            "hive_pact_ending": (_end.get("hive_pact", 0), 1),
            "purge_ending": (_end.get("purge_order", 0), 1),
            "silence_ending": (_end.get("silence", 0), 1),
            "all_endings": (sum(1 for k in ("broadcast_truth", "hive_pact", "purge_order", "silence") if _end.get(k, 0) > 0), 4),
            # 争分夺秒（v2.2.0）
            "race_first_win": (self.data.get("race_wins", 0), 1),
            "race_5_wins": (self.data.get("race_wins", 0), 5),
            "race_100_kills": (max((e.get("kills", 0) for e in self.data.get("race_leaderboard", [])), default=0), 100),
            "race_30k_score": (max((e.get("score", 0) for e in self.data.get("race_leaderboard", [])), default=0), 30000),
            # v2.5.2 争分夺秒/多人/地狱进度
            "race_10_wins": (self.data.get("race_wins", 0), 10),
            "race_200_kills": (max((e.get("kills", 0) for e in self.data.get("race_leaderboard", [])), default=0), 200),
            "race_60k_score": (max((e.get("score", 0) for e in self.data.get("race_leaderboard", [])), default=0), 60000),
            "mp_10_games": (self.data.get("mp_games", 0), 10),
            "mp_first_win": (self.data.get("mp_wins", 0), 1),
            "mp_team_win": (self.data.get("mp_wins", 0), 1),
            "mp_pvp_win": (self.data.get("mp_pvp_wins", 0), 1),
            "mp_rescue_10": (self.data.get("mp_rescues", 0), 10),
            "mp_vehicle": (self.data.get("mp_rides", 0), 1),
            "hell_clear": (0, 1), "hell_boss": (0, 1), "hell_survivor": (0, 1),
        }
        return progress_map.get(key, None)

    # ==================== 游戏开始/结束 ====================
    def on_game_start(self, difficulty, game_mode):
        """游戏开始时调用"""
        now = datetime.datetime.now().isoformat()
        if self.data["first_play_date"] is None:
            self.data["first_play_date"] = now
        self.data["last_play_date"] = now
        self.data["total_games_played"] += 1
        self.data["games_by_difficulty"][difficulty] = self.data["games_by_difficulty"].get(difficulty, 0) + 1
        mode_key = "timed" if str(game_mode) == "GameMode.TIMED" or str(game_mode) == "TIMED" else "endless"
        self.data["games_by_mode"][mode_key] = self.data["games_by_mode"].get(mode_key, 0) + 1
        self._save()
        return self._new_session()

    def _new_session(self):
        """创建新游戏会话记录器"""
        return GameSession(self)

    def calculate_achievement_coefficient(self, session_data):
        """计算成就解锁系数
        - difficulty_weight: 简单0.5, 普通1.0, 困难1.8, 地狱3.0
        - survival_factor: min(2.0, 存活时间/300秒)，最低0.3
        - kill_factor: min(2.0, log10(击杀数+1))，最低0.5
        返回系数值，>=1.0表示普通难度标准局
        """
        try:
            from config import DIFFICULTY_WEIGHT
            difficulty = session_data.get("difficulty", "普通")
            diff_weight = DIFFICULTY_WEIGHT.get(difficulty, 1.0)
        except:
            diff_weight = 1.0

        # 存活时间因子
        survival_time = session_data.get("time_survived", 0)
        survival_factor = max(0.3, min(2.0, survival_time / 300.0))

        # 击杀因子（从 kills_by_type 计算总数）
        kills = sum(session_data.get("kills_by_type", {}).values())
        import math
        kill_factor = max(0.5, min(2.0, math.log10(kills + 10) - 0.5))

        coefficient = diff_weight * survival_factor * kill_factor
        return round(coefficient, 2)

    def on_game_end(self, session_data):
        """游戏结束时调用，更新所有统计"""
        d = session_data
        # 更新最高记录
        if d.get("score", 0) > self.data["best_score"]:
            self.data["best_score"] = d["score"]
            self.data["best_score_date"] = datetime.datetime.now().isoformat()
        if d.get("level", 0) > self.data["best_level"]:
            self.data["best_level"] = d["level"]
            self.data["best_level_date"] = datetime.datetime.now().isoformat()
        if d.get("time_survived", 0) > self.data["best_time_survived"]:
            self.data["best_time_survived"] = d["time_survived"]
            self.data["best_time_survived_date"] = datetime.datetime.now().isoformat()
        total_kills = sum(d.get("kills_by_type", {}).values())
        if total_kills > self.data["best_kills_single_game"]:
            self.data["best_kills_single_game"] = total_kills
            self.data["best_kills_date"] = datetime.datetime.now().isoformat()
        # 更新累计统计
        self.data["total_kills"] += total_kills
        self.data["total_deaths"] += 1 if d.get("died", True) else 0
        self.data["total_level_ups"] += d.get("level_ups", 0)
        self.data["total_skills_upgraded"] += d.get("skills_upgraded", 0)
        self.data["total_weapons_collected"] += d.get("weapons_collected", 0)
        self.data["total_items_collected"] += d.get("items_collected", 0)
        self.data["total_exp_collected"] += d.get("exp_collected", 0)
        self.data["total_damage_dealt"] += d.get("damage_dealt", 0)
        self.data["total_damage_taken"] += d.get("damage_taken", 0)
        self.data["total_shots_fired"] += d.get("shots_fired", 0)
        self.data["total_skills_used"] += d.get("skills_used", 0)
        self.data["total_dashes"] += d.get("dashes", 0)
        self.data["total_bashes"] += d.get("bashes", 0)
        self.data["total_grapples"] += d.get("grapples", 0)
        self.data["total_play_time_seconds"] += d.get("play_time", 0)
        self.data["total_shield_blocks"] += d.get("shield_blocks", 0)
        self.data["total_horde_survived"] += d.get("hordes_survived", 0)
        self.data["total_critical_hits"] += d.get("critical_hits", 0)
        self.data["total_dodge_count"] += d.get("dodge_count", 0)
        self.data["total_life_steal_heal"] += d.get("life_steal_heal", 0)
        # 格式化总时长
        total_secs = self.data["total_play_time_seconds"]
        hours = int(total_secs // 3600)
        mins = int((total_secs % 3600) // 60)
        secs = int(total_secs % 60)
        self.data["total_play_time_formatted"] = f"{hours}:{mins:02d}:{secs:02d}"
        # 更新敌人击杀
        for enemy_type, count in d.get("kills_by_type", {}).items():
            key = enemy_type.lower().replace("zombie_", "zombie_").replace("boss_", "boss_")
            if key in self.data["kills_by_type"]:
                self.data["kills_by_type"][key] += count
        # 更新武器使用
        for weapon, count in d.get("weapon_usage", {}).items():
            if weapon in self.data["weapon_usage"]:
                self.data["weapon_usage"][weapon] += count
        # 更新技能使用
        for skill, count in d.get("skill_usage", {}).items():
            if skill in self.data["skill_usage"]:
                self.data["skill_usage"][skill] += count
        # 更新结局
        ending = d.get("ending")
        if ending:
            # v2.5.6：新增结局键（save_friends/save_wang）时旧存档也能安全累加
            _ends = self.data.setdefault("endings", {})
            _ends[ending] = _ends.get(ending, 0) + 1

        # 检查成就，拿到本次新解锁列表
        new_unlock_keys = self._check_achievements(d, total_kills)
        self.data["newly_unlocked_ach_keys"] = new_unlock_keys

        # 更新历史记录
        history_entry = {
            "date": datetime.datetime.now().isoformat(),
            "score": d.get("score", 0),
            "level": d.get("level", 0),
            "time_survived": d.get("time_survived", 0),
            "kills": total_kills,
            "difficulty": d.get("difficulty", "普通"),
            "mode": d.get("mode", "timed"),
            "ending": ending,
            "died": d.get("died", True),
        }
        self.data["game_history"].insert(0, history_entry)
        if len(self.data["game_history"]) > 50:
            self.data["game_history"] = self.data["game_history"][:50]

        self._save()
        return new_unlock_keys

    def _check_achievements(self, d, total_kills):
        """检查并解锁成就，返回本次新解锁key列表，兼容旧存档字段"""
        new_unlocks = []
        now = datetime.datetime.now().isoformat()
        ach = self.data["achievements"]
        # 计算本局成就系数
        game_coef = self.calculate_achievement_coefficient(d)
        total_k = sum(d.get("kills_by_type", {}).values())
        logger.info("成就系数计算: %.2f (难度=%s, 存活=%ds, 击杀=%d)" % (
            game_coef, d.get("difficulty", "普通"), d.get("time_survived", 0), total_k))

        def unlock(key, enforce_coef=True):
            item = ach.get(key)
            if not item:
                return
            if not item.get("unlocked", False):
                # 问题3b: 检查成就系数阈值
                coef_threshold = item.get("coef_threshold", 0)
                # v2.5.6 修复：旧存档里 coef_threshold 可能是 ""（字符串）→ 比较会抛异常
                try:
                    coef_threshold = float(coef_threshold or 0)
                except (TypeError, ValueError):
                    coef_threshold = 0.0
                # v2.22.13：极限挑战等成就的触发条件本身已限定「地狱难度/特定模式」，
                # 系数里的存活/击杀因子可能因速通而偏低，此时不应再用系数阈值误拦。
                if enforce_coef and coef_threshold > 0 and game_coef < coef_threshold:
                    logger.debug(f"成就 {key} 未解锁: 系数 {game_coef} < 阈值 {coef_threshold}")
                    return
                item["unlocked"] = True
                item["date"] = now
                new_unlocks.append(key)
        # 首次击杀
        if self.data.get("total_kills", 0) >= 1:
            unlock("first_blood")
        if self.data.get("total_kills", 0) >= 100:
            unlock("zombie_slayer")
        if self.data.get("total_kills", 0) >= 1000:
            unlock("zombie_hunter")
        if self.data.get("total_kills", 0) >= 10000:
            unlock("zombie_destroyer")
        # 存活时间
        if d.get("time_survived", 0) >= 300:
            unlock("survivor")
        if d.get("time_survived", 0) >= 900:
            unlock("veteran")
        if d.get("time_survived", 0) >= 1800:
            unlock("legend")
                # 死亡成就解锁
        if self.data.get("total_deaths", 0) >= 1:
            unlock("die_1")
        if self.data.get("total_deaths", 0) >= 10:
            unlock("die_10")
        if self.data.get("total_deaths", 0) >= 100:
            unlock("die_100")
        if self.data.get("total_deaths", 0) >= 1000:
            unlock("die_1000")
        if self.data.get("total_deaths", 0) >= 10000:
            unlock("die_10000")
        # 技能/武器
        if d.get("skills_upgraded", 0) >= 20:
            unlock("skill_master")
        if d.get("weapons_collected", 0) >= 13:
            unlock("weapon_collector")
        # Boss击杀
        _kbt = self.data.get("kills_by_type", {}) or {}
        boss_total = _kbt.get("boss_long", 0) + _kbt.get("boss_xiang", 0)
        if boss_total >= 10:
            unlock("boss_slayer")
        if _kbt.get("boss_long", 0) >= 5:
            unlock("dragon_hunter")
        if _kbt.get("boss_xiang", 0) >= 5:
            unlock("xiang_hunter")
        # v2.9.34 伪神体系
        if _kbt.get("boss_falsegod", 0) >= 1:
            unlock("falsegod_witness")
            unlock("falsegod_slayer")
        # v2.22.8：使徒成就要求「同一波 4 位同时沉睡」，按同波峰值判定；
        # 旧存档若曾按旧机制击杀过 4 使徒（kills_by_type.apostle_falsegod>=4），一次性迁移解锁。
        _apostle_best = int(d.get("apostle_max_concurrent_sleep", 0) or 0)
        if _apostle_best >= 4 or _kbt.get("apostle_falsegod", 0) >= 4:
            if _kbt.get("apostle_falsegod", 0) >= 4 and _apostle_best < 4:
                d["apostle_max_concurrent_sleep"] = 4
            unlock("apostle_hunter")
        if int(d.get("apostle_revive_count", 0) or 0) >= 1:
            unlock("apostle_revive_witness")
        # v2.5.2 地狱难度成就（本局 difficulty 来自 session data）
        _hell_game = (d.get("difficulty") == "地狱")
        if _hell_game:
            _d_kbt = d.get("kills_by_type", {}) or {}
            _boss_now = _d_kbt.get("boss_long", 0) + _d_kbt.get("boss_xiang", 0)
            _cleared = (d.get("ending") is not None) or bool(d.get("victory", False))
            if _cleared:
                unlock("hell_clear")
            if _boss_now > 0:
                unlock("hell_boss")
            if d.get("time_survived", 0) >= 180:
                unlock("hell_survivor")

            # === v2.22.13 补全「极限挑战」组（此前只有定义、全代码无解锁调用，永远无法获得）===
            # 6 位剧情 Boss：龙某 / 向某 / 白垩-7 / 第一执政 / 铁砧壁垒 T-04 / 王某。
            # 伪神、使徒、A-150 属于额外/机制 Boss，不计入这 6 位。
            _SIX_STORY_BOSSES = (
                "boss_long", "boss_xiang", "boss_mutant",
                "boss_queen", "boss_titan", "boss_wang",
            )
            _boss_killed_this_run = [
                k for k in _SIX_STORY_BOSSES if int(_d_kbt.get(k, 0) or 0) > 0
            ]
            # 地狱单局不受伤通关（受伤统计来自 session.add_damage_taken）
            if _cleared and int(d.get("damage_taken", 0) or 0) == 0:
                unlock("hell_no_damage", enforce_coef=False)
            # 地狱单局击败全部 6 位 Boss
            if len(_boss_killed_this_run) >= 6:
                unlock("hell_boss_all", enforce_coef=False)
            # 地狱 10 分钟内通关
            if _cleared and int(d.get("time_survived", 0) or 0) <= 600:
                unlock("hell_speed_clear", enforce_coef=False)
            # 地狱单局击败 5 位不同 Boss
            if len(_boss_killed_this_run) >= 5:
                unlock("hell_1v5", enforce_coef=False)
            # 地狱争分夺秒单局 10 万分（倒计时耗尽也算，故不要求 victory）
            _run_mode = (d.get("game_mode") or d.get("mode") or "").upper()
            if _run_mode == "TIMED" and int(d.get("score", 0) or 0) >= 100000:
                unlock("race_hell_100k", enforce_coef=False)
        # 结局
        ending = d.get("ending")
        if ending == "perfect":
            unlock("perfect_ending")
        _end_ach = {
            "broadcast_truth": "truth_ending",
            "hive_pact": "hive_pact_ending",
            "purge_order": "purge_ending",
            "silence": "silence_ending",
        }
        if ending in _end_ach:
            unlock(_end_ach[ending])
        _end = self.data.get("endings", {}) or {}
        if all(_end.get(k, 0) > 0 for k in ("broadcast_truth", "hive_pact", "purge_order", "silence")):
            unlock("all_endings")
        # 其他旧成就
        if self.data.get("total_shield_blocks", 0) >= 100:
            unlock("shield_master")
        if self.data.get("total_grapples", 0) >= 50:
            unlock("grapple_master")
        if (self.data.get("skill_usage", {}) or {}).get("berserk", 0) >= 10:
            unlock("berserker")
        # v2.2.0 口径统一：本局得分或历史最佳任一达标即解锁（与进度展示一致）
        if max(d.get("score", 0), self.data.get("best_score", 0)) >= 1000000:
            unlock("millionaire")
        if total_kills >= 100:
            unlock("centurion")
        if d.get("damage_taken", 0) == 0 and not d.get("died", True):
            unlock("untouchable")
        # 新增：击败王某 / 通关全图 / 金币累计 / 组合技
        if self.data.get("defeated_wang", False):
            unlock("wang_slayer")
        _story_maps = ["SCHOOL", "STREET", "DOWNTOWN", "SUBURB", "NUCLEAR_PLANT"]
        if all(self.data.get("unlocked_maps", {}).get(m, {}).get("cleared", False) for m in _story_maps):
            unlock("map_complete")
        if self.data.get("total_coins_earned", 0) >= 1000:
            unlock("coin_rich")
        if len(self.data.get("combo_unlocked", [])) >= 3:
            unlock("combo_master")
        # 新增成就检测
        _horde_surv = self.data.get("total_horde_survived", 0)
        if _horde_surv >= 5:
            unlock("horde_survivor_5")
        if _horde_surv >= 20:
            unlock("horde_survivor_20")
        if self.data.get("total_critical_hits", 0) >= 500:
            unlock("crit_master")
        if self.data.get("total_damage_dealt", 0) >= 500000:
            unlock("damage_deal_500k")
        if self.data.get("total_shots_fired", 0) >= 10000:
            unlock("gunner")
        if self.data.get("total_damage_taken", 0) >= 200000:
            unlock("tough_guy")
        # v2.5.2 修复 speedrunner 永不触发：session data 使用 game_mode="TIMED"，d.get("mode") 恒为空
        _gm = (d.get("game_mode") or d.get("mode") or "").upper()
        if _gm == "TIMED" and d.get("time_survived", 0) <= 600 and not d.get("died", True):
            unlock("speedrunner")
        if d.get("difficulty") == "地狱" and d.get("time_survived",0)>=480:
            unlock("iron_will")
        # v2.5.2 修复 no_skill_challenge 触发缺失（session 已有 skills_used 计数）
        if d.get("skills_used", 0) == 0 and d.get("time_survived", 0) >= 600:
            unlock("no_skill_challenge")
        # === 新成就检测 ===
        if d.get("turrets_deployed", 0) >= 10:
            unlock("turret_master")
        if d.get("chests_opened", 0) >= 5:
            unlock("chest_opener")
        if d.get("enemies_frozen", 0) >= 30:
            unlock("ice_sculptor")
        if d.get("poison_kills", 0) >= 30:
            unlock("poison_master")
        if (self.data.get("skill_usage", {}) or {}).get("purify", 0) >= 10:
            unlock("purifier")
        if d.get("war_cry_kills", 0) >= 50:
            unlock("war_crier")
        if d.get("mode") == "timed" and d.get("got_vaccine", False):
            unlock("vaccine_hunter")
        if d.get("has_flame_enchant", False) and d.get("has_frost_enchant", False) and d.get("has_poison_enchant", False):
            unlock("elemental_master")
        if d.get("has_flame_enchant", False) and d.get("has_frost_enchant", False):
            unlock("fire_and_ice")
        if d.get("max_debuffs_at_once", 0) >= 5:
            unlock("debuff_collector")
        if d.get("burning_survive_time", 0) >= 60:
            unlock("burning_survivor")
        if d.get("bleeding_kills", 0) >= 20:
            unlock("bleeding_warrior")
    # ==================== 查询接口 ====================
    def get_summary(self):
        return {
            "games": self.data["total_games_played"],
            "play_time": self.data["total_play_time_formatted"],
            "best_score": self.data["best_score"],
            "best_level": self.data["best_level"],
            "best_time_survived": self.data["best_time_survived"],
            "total_kills": self.data["total_kills"],
            "total_deaths": self.data["total_deaths"],
        }
    def get_full_report(self):
        return self.data.copy()
    def get_achievements(self):
        return self.data["achievements"]
    def get_unlocked_achievements(self):
        return {k: v for k, v in self.data["achievements"].items() if v.get("unlocked",False)}
    def unlock_achievement(self, key):
        """即时解锁指定成就，返回是否是新解锁"""
        ach = self.data["achievements"]
        item = ach.get(key)
        if not item:
            return False
        if not item.get("unlocked", False):
            item["unlocked"] = True
            item["date"] = datetime.datetime.now().isoformat()
            self._save()
            return True
        return False
    def get_collected_story(self):
        """获取已收集的剧情片段ID列表"""
        return self.data.get("collected_story", [])
    def add_collected_story(self, fragment_id):
        """添加已收集的剧情片段（去重）"""
        if "collected_story" not in self.data:
            self.data["collected_story"] = []
        if fragment_id not in self.data["collected_story"]:
            self.data["collected_story"].append(fragment_id)
            self._save()
    def get_game_history(self, limit=10):
        return self.data["game_history"][:limit]
    def get_kills_by_type(self):
        return self.data["kills_by_type"]
    def get_weapon_usage(self):
        return self.data["weapon_usage"]
    def get_skill_usage(self):
        return self.data["skill_usage"]
    def get_endings(self):
        return self.data["endings"]
    def reset_all(self):
        self.data = {}
        self._ensure_structure()
        self._save()

    # ==================== 金币系统 ====================
    def get_coins(self):
        return self.data.get("coins", 0)

    def add_coins(self, amount):
        amount = max(0, int(amount))
        self.data["coins"] = self.data.get("coins", 0) + amount
        self.data["total_coins_earned"] = self.data.get("total_coins_earned", 0) + amount
        self._save()
        return self.data["coins"]

    # ==================== 争分夺秒（v2.2.0） ====================
    def record_race_result(self, score, time_left, kills, victory=True):
        """记录争分夺秒挑战成绩；达标给予金币奖励；返回本局奖励金币数。
        排行榜保留历次记录（取最高分展示），达标标准：击杀>=100 或 得分>=30000 且 victory。"""
        try:
            score = max(0, int(score))
            kills = max(0, int(kills))
            entry = {
                "date": datetime.datetime.now().isoformat(),
                "score": score,
                "time_left": round(float(time_left), 1),
                "kills": kills,
                "victory": bool(victory),
            }
            lb = self.data.setdefault("race_leaderboard", [])
            lb.append(entry)
            # 保留最近 20 条，按得分降序
            lb.sort(key=lambda e: e.get("score", 0), reverse=True)
            del lb[20:]
            if score > self.data.get("race_best_score", 0):
                self.data["race_best_score"] = score
            self.data["race_total_runs"] = self.data.get("race_total_runs", 0) + 1
            if victory:
                self.data["race_wins"] = self.data.get("race_wins", 0) + 1
            # 达标全局奖励（金币）
            coins = 0
            if victory and (kills >= 100 or score >= 30000):
                coins = 50
                self.add_coins(coins)
            # 即时成就解锁（争分夺秒）
            self._check_race_achievements(score, kills, victory)
            self._save()
            return coins
        except Exception:
            import traceback as _tb
            _tb.print_exc()
            return 0

    def _check_race_achievements(self, score, kills, victory):
        """争分夺秒专属成就"""
        try:
            ach = self.data["achievements"]
            def _unlock(k):
                item = ach.get(k)
                if item and not item.get("unlocked", False):
                    item["unlocked"] = True
                    item["date"] = datetime.datetime.now().isoformat()
            if victory and self.data.get("race_wins", 0) >= 1:
                _unlock("race_first_win")
            if self.data.get("race_wins", 0) >= 5:
                _unlock("race_5_wins")
            if kills >= 100:
                _unlock("race_100_kills")
            if score >= 30000:
                _unlock("race_30k_score")
            # v2.5.2 争分夺秒进阶成就
            if victory and self.data.get("race_wins", 0) >= 10:
                _unlock("race_10_wins")
            if kills >= 200:
                _unlock("race_200_kills")
            if score >= 60000:
                _unlock("race_60k_score")
        except Exception:
            pass

    def add_mp_stat(self, stat_name, amount=1):
        """v2.5.2 多人模式统计累计 + 对应成就即时解锁"""
        try:
            key_map = {
                "mp_games": ("mp_10_games", 10),
                "mp_wins": ("mp_first_win", 1),
                "mp_pvp_wins": ("mp_pvp_win", 1),
                "mp_rescues": ("mp_rescue_10", 10),
                "mp_rides": ("mp_vehicle", 1),
            }
            if stat_name not in key_map:
                return
            self.data[stat_name] = self.data.get(stat_name, 0) + amount
            ach_key, need = key_map[stat_name]
            ach = self.data["achievements"]
            item = ach.get(ach_key)
            if item and not item.get("unlocked", False) and self.data.get(stat_name, 0) >= need:
                item["unlocked"] = True
                item["date"] = datetime.datetime.now().isoformat()
            self._save()
        except Exception:
            pass

    def get_race_leaderboard(self):
        """返回排行榜列表（最高分在前）"""
        return list(self.data.get("race_leaderboard", []))

    def spend_coins(self, amount):
        if self.get_coins() >= amount:
            self.data["coins"] = self.get_coins() - amount
            self._save()
            return True
        return False

    # ==================== 局外武器解锁/升级 ====================
    def is_weapon_owned(self, weapon_name):
        return self.data.get("owned_weapons", {}).get(weapon_name, {}).get("unlocked", False)

    def get_weapon_level(self, weapon_name):
        return self.data.get("owned_weapons", {}).get(weapon_name, {}).get("level", 1)

    def unlock_weapon_purchase(self, weapon_name):
        """购买解锁武器（默认等级1）"""
        self.data.setdefault("owned_weapons", {})
        self.data["owned_weapons"][weapon_name] = {"unlocked": True, "level": 1}
        self._save()

    def upgrade_weapon_purchase(self, weapon_name, level):
        self.data.setdefault("owned_weapons", {})
        self.data["owned_weapons"][weapon_name] = {"unlocked": True, "level": level}
        self._save()

    # ==================== 角色解锁/升级 ====================
    def is_character_owned(self, char_name):
        return self.data.get("owned_characters", {}).get(char_name, {}).get("unlocked", False)

    def get_character_level(self, char_name):
        return self.data.get("owned_characters", {}).get(char_name, {}).get("level", 1)

    def unlock_character_purchase(self, char_name):
        self.data.setdefault("owned_characters", {})
        self.data["owned_characters"][char_name] = {"unlocked": True, "level": 1}
        self._save()

    def upgrade_character_purchase(self, char_name, level):
        self.data.setdefault("owned_characters", {})
        self.data["owned_characters"][char_name] = {"unlocked": True, "level": level}
        self._save()

    # ==================== 地图解锁（故事模式） ====================
    def is_map_unlocked(self, map_name):
        return self.data.get("unlocked_maps", {}).get(map_name, {}).get("unlocked", False)

    def is_map_cleared(self, map_name):
        return self.data.get("unlocked_maps", {}).get(map_name, {}).get("cleared", False)

    def unlock_map(self, map_name):
        self.data.setdefault("unlocked_maps", {})
        self.data["unlocked_maps"][map_name] = {
            "unlocked": True, "cleared": self.data["unlocked_maps"].get(map_name, {}).get("cleared", False)
        }
        self._save()

    def clear_map(self, map_name):
        self.data.setdefault("unlocked_maps", {})
        self.data["unlocked_maps"][map_name] = {"unlocked": True, "cleared": True}
        self._save()

    # ==================== 王某（Boss）击败标记 ====================
    def has_defeated_wang(self):
        return self.data.get("defeated_wang", False)

    def mark_wang_defeated(self):
        self.data["defeated_wang"] = True
        self._save()

    # ==================== 组合技 ====================
    def get_combo_unlocked(self):
        return set(self.data.get("combo_unlocked", []))

    def unlock_combo(self, name):
        combos = self.data.get("combo_unlocked", [])
        if name not in combos:
            combos.append(name)
            self.data["combo_unlocked"] = combos
            self._save()

class GameSession:
    """单局游戏会话记录器"""
    def __init__(self, records_manager):
        self.records = records_manager
        self.start_time = datetime.datetime.now()
        self.data = {
            "score": 0,
            "level": 1,
            "level_ups": 0,
            "skills_upgraded": 0,
            "weapons_collected": 0,
            "items_collected": 0,
            "exp_collected": 0,
            "damage_dealt": 0,
            "damage_taken": 0,
            "shots_fired": 0,
            "skills_used": 0,
            "dashes": 0,
            "bashes": 0,
            "grapples": 0,
            "shield_blocks": 0,
            "hordes_survived": 0,
            "critical_hits": 0,
            "dodge_count": 0,
            "life_steal_heal": 0,
            "kills_by_type": {},
            "weapon_usage": {},
            "skill_usage": {},
            "ending": None,
            "died": True,
            "difficulty": "普通",
            "mode": "timed",
            "time_survived": 0,
            "play_time": 0,
            # 新成就统计
            "turrets_deployed": 0,
            "chests_opened": 0,
            "enemies_frozen": 0,
            "poison_kills": 0,
            "war_cry_kills": 0,
            "bleeding_kills": 0,
            "max_debuffs_at_once": 0,
            "burning_survive_time": 0,
            "has_flame_enchant": False,
            "has_frost_enchant": False,
            "has_poison_enchant": False,
            "got_vaccine": False,

        }
    def set_difficulty(self, diff):
        self.data["difficulty"] = diff
    def set_mode(self, mode):
        self.data["mode"] = "timed" if str(mode) == "GameMode.TIMED" or str(mode) == "TIMED" else "endless"
    def add_kill(self, enemy_type):
        key = str(enemy_type).lower().replace("enemytype.", "")
        self.data["kills_by_type"][key] = self.data["kills_by_type"].get(key, 0) + 1
    def add_weapon_use(self, weapon_name):
        key = weapon_name.lower().replace(" ", "_")
        self.data["weapon_usage"][key] = self.data["weapon_usage"].get(key, 0) + 1
    def add_skill_use(self, skill_name):
        key = skill_name.lower().replace(" ", "_")
        self.data["skill_usage"][key] = self.data["skill_usage"].get(key, 0) + 1
        self.data["skills_used"] += 1
    def add_score(self, points):
        self.data["score"] += points
    def add_level_up(self):
        self.data["level_ups"] += 1
        self.data["level"] += 1
    def add_skill_upgrade(self):
        self.data["skills_upgraded"] += 1
    def add_weapon_collected(self):
        self.data["weapons_collected"] += 1
    def add_item_collected(self):
        self.data["items_collected"] += 1
    def add_exp(self, amount):
        self.data["exp_collected"] += amount
    def add_damage_dealt(self, amount):
        self.data["damage_dealt"] += amount
    def add_damage_taken(self, amount):
        self.data["damage_taken"] += amount
    def add_shot_fired(self):
        self.data["shots_fired"] += 1
    def add_dash(self):
        self.data["dashes"] += 1
    def add_bash(self):
        self.data["bashes"] += 1
    def add_grapple(self):
        self.data["grapples"] += 1
    def add_shield_block(self):
        self.data["shield_blocks"] += 1
    def add_horde_survived(self):
        self.data["hordes_survived"] += 1
    def add_critical_hit(self):
        self.data["critical_hits"] += 1
    def add_dodge(self):
        self.data["dodge_count"] += 1
    def add_life_steal(self, amount):
        self.data["life_steal_heal"] += amount
    def set_ending(self, ending_type):
        self.data["ending"] = ending_type
    def set_died(self, died):
        self.data["died"] = died
    def add_turret_deployed(self):
        self.data["turrets_deployed"] += 1
    def add_chest_opened(self):
        self.data["chests_opened"] += 1
    def add_enemy_frozen(self):
        self.data["enemies_frozen"] += 1
    def add_poison_kill(self):
        self.data["poison_kills"] += 1
    def add_war_cry_kill(self):
        self.data["war_cry_kills"] += 1
    def add_bleeding_kill(self):
        self.data["bleeding_kills"] += 1
    def update_max_debuffs(self, count):
        if count > self.data["max_debuffs_at_once"]:
            self.data["max_debuffs_at_once"] = count
    def add_burning_survive_time(self, dt):
        self.data["burning_survive_time"] += dt
    def set_has_enchant(self, enchant_type, value=True):
        key = f"has_{enchant_type}_enchant"
        if key in self.data:
            self.data[key] = value
    def set_got_vaccine(self, value=True):
        self.data["got_vaccine"] = value
    def end_session(self, victory=False):
        """结束本局会话（v2.1.9 补：故事模式结算调用）"""
        self.data["ended"] = True
        self.data["end_time"] = datetime.datetime.now().isoformat()
        if victory:
            self.data["died"] = False
            self.data["ending"] = "victory"
    def to_dict(self):
        """导出会话统计字典（供 records.on_game_end 结算）"""
        d = dict(self.data)
        d["time_survived"] = max(d.get("time_survived", 0), (datetime.datetime.now() - self.start_time).total_seconds())
        return d
    def add_chat_message(self):
        self.data["chat_messages"] += 1
    def set_reconnected(self, value=True):
        self.data["reconnected"] = value
    def set_last_killed_by(self, player_id):
        self.data["last_killed_by"] = player_id
    def finalize(self):
        elapsed = (datetime.datetime.now() - self.start_time).total_seconds()
        self.data["play_time"] = elapsed
        self.data["time_survived"] = elapsed
        new_unlocks = self.records.on_game_end(self.data)
        return new_unlocks
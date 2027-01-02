#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配置和常量模块 - 黑暗色调版"""

import pygame
from enum import Enum, auto

BASE_WIDTH = 1280

# ===== RL 研究原型接入开关（v2.0.13，默认关闭不影响原玩法） =====
# 注：AI_MODE / MAP_FILE / RL_MODEL_PATH 定义在 game_core.Config（运行时配置实例）

BASE_HEIGHT = 720

# v2.5.6：PC 窗口最小尺寸（防止用户把窗口拉到过小/最小化导致渲染异常）
MIN_WINDOW_WIDTH = 640
MIN_WINDOW_HEIGHT = 360

# 黑暗色调配色方案
WHITE = (220, 220, 220)
BLACK = (10, 10, 12)
RED = (200, 50, 50)
GREEN = (50, 180, 80)
BLUE = (60, 120, 200)
YELLOW = (220, 200, 60)
ORANGE = (220, 140, 40)
PURPLE = (160, 60, 180)

MAGENTA = (255, 0, 255)

# ========== 游戏难度完整配置 ==========
DIFFICULTY_CONFIG = {
    "简单": {
        "enemy_hp_mult": 0.7,
        "enemy_damage_mult": 0.7,
        "enemy_speed_mult": 0.9,
        "enemy_spawn_mult": 0.7,
        "player_hp_mult": 1.3,
        "player_damage_mult": 1.2,
        "drop_rate_mult": 1.5,
        "exp_mult": 1.3,
        "start_weapons": 1,  # 初始武器数量
        "description": "敌人较弱，资源丰富，适合新手",
    },
    "普通": {
        "enemy_hp_mult": 1.0,
        "enemy_damage_mult": 1.0,
        "enemy_speed_mult": 1.0,
        "enemy_spawn_mult": 1.0,
        "player_hp_mult": 1.0,
        "player_damage_mult": 1.0,
        "drop_rate_mult": 1.0,
        "exp_mult": 1.0,
        "start_weapons": 1,
        "description": "标准体验，平衡的挑战",
    },
    "困难": {
        "enemy_hp_mult": 1.5,
        "enemy_damage_mult": 1.4,
        "enemy_speed_mult": 1.1,
        "enemy_spawn_mult": 1.3,
        "player_hp_mult": 0.9,
        "player_damage_mult": 0.95,
        "drop_rate_mult": 0.8,
        "exp_mult": 1.2,
        "start_weapons": 1,
        "description": "敌人更强，资源稀缺，考验技巧",
    },
    "地狱": {
        "enemy_hp_mult": 2.2,
        "enemy_damage_mult": 1.8,
        "enemy_speed_mult": 1.2,
        "enemy_spawn_mult": 1.6,
        "player_hp_mult": 0.75,
        "player_damage_mult": 0.9,
        "drop_rate_mult": 0.6,
        "exp_mult": 1.5,
        "start_weapons": 1,
        "description": "极致挑战，敌人凶猛，步步惊心",
    },
}

# v2.8.3 数据与行为分离：以数据库 difficulty 表为准合并。
# 数据库缺失/损坏时原样保留上面的内置值（此处必须 try/except 到底，
# config.py 被最先导入，任何异常都会导致游戏无法启动）。
try:
    from gamedata import db as _gdb
    for _dk in list(DIFFICULTY_CONFIG.keys()):
        try:
            DIFFICULTY_CONFIG[_dk] = _gdb.difficulty(_dk, fallback=DIFFICULTY_CONFIG[_dk])
        except Exception:
            pass
except Exception:
    pass

DIFFICULTY_LIST = ["简单", "普通", "困难", "地狱"]
DIFFICULTY_WEIGHT = {"简单": 0.5, "普通": 1.0, "困难": 1.8, "地狱": 3.0}

GRAY = (80, 80, 85)
DARK_GRAY = (35, 35, 40)
LIGHT_GRAY = (160, 160, 165)
BROWN = (100, 60, 35)
DARK_GREEN = (20, 80, 30)
CYAN = (40, 200, 200)
DARK_RED = (120, 20, 20)

# 新增/调整配色 - 黑暗主题
GOLD = (220, 180, 40)
DARK_BLUE = (30, 40, 80)
PINK = (220, 80, 140)
LIME = (80, 200, 60)
TEAL = (30, 140, 140)
CRIMSON = (180, 30, 50)
AMBER = (220, 160, 30)
DARK_PURPLE = (60, 20, 80)
BLOOD_RED = (160, 20, 20)
SLATE = (45, 50, 60)
CHARCOAL = (25, 25, 28)
RUST = (180, 80, 30)
POISON_GREEN = (100, 220, 60)
VOID_BLACK = (5, 5, 8)
MUTED_GOLD = (180, 150, 60)

SMOKE_GRAY = (60, 60, 65)
FIRE_ORANGE = (255, 100, 20)
FIRE_YELLOW = (255, 200, 50)
SHOCKWAVE_WHITE = (255, 255, 255, 100)
BLOOD_SPLATTER = (180, 20, 20)
LASER_RED = (255, 50, 50)
PLASMA_BLUE = (50, 150, 255)
MUZZLE_FLASH = (255, 220, 100)
LASER_CORE = (200, 255, 255)
LASER_GLOW = (100, 200, 255, 80)
PLASMA_GLOW = (50, 255, 255, 60)
FLAME_CORE = (255, 180, 50)
FLAME_GLOW = (255, 100, 20, 70)
TRACER_YELLOW = (255, 220, 80)
TRACER_RED = (255, 80, 30)
SPARK_WHITE = (255, 255, 220)
SCREEN_BLOOD = (180, 10, 10, 120)
SHOCK_RING = (255, 255, 255, 150)


class ItemType(Enum):
    VACCINE = auto()
    HEALTH_PACK = auto()
    AMMO_BOX = auto()
    SPEED_BOOST = auto()
    DAMAGE_BOOST = auto()
    SHIELD_REPAIR = auto()
    WEAPON_BOX = auto()   # 武器箱：随机一把武器
    TREASURE_CHEST = auto()  # 宝箱：多重奖励
    SKILL_SLOT = auto()   # 技能槽扩展：升级时多一个技能选项
    BUFF_CHARM = auto()   # 护符：随机获得一个正面buff
    INCENDIARY = auto()   # 燃烧弹：大范围持续燃烧区域
    SMOKE_GRENADE = auto()  # 烟雾弹：大范围烟雾减速致盲
    CLUSTER_BOMB = auto()  # 集束炸弹：爆炸后分裂多枚小炸弹
    EMP_GRENADE = auto()   # EMP脉冲：范围眩晕+破盾
    MINE = auto()          # v2.17.0 反步兵地雷：布设后踩发，可被工兵拆除/枪弹击毁
    RUNE = auto()         # 符文：局内永久buff，从宝箱开出
    GOLDEN_CHEST = auto() # 黄金宝箱：必出符文+大量资源
    MYSTERY_BOX = auto()  # 神秘盒：随机效果（可能好可能坏）
    RACE_TIME = auto()    # 争分夺秒加时道具（拾取 +5s 倒计时）
    # v2.9.31 护甲体系：地面可拾取 1~5 级护甲 + 修补 / 稀有升级道具
    ARMOR_1 = auto()
    ARMOR_2 = auto()
    ARMOR_3 = auto()
    ARMOR_4 = auto()
    ARMOR_5 = auto()
    ARMOR_REPAIR = auto()   # 护甲修补包：恢复耐久
    ARMOR_UPGRADE = auto()  # 稀有升级件：护甲 +1 级（5→6 顶级）

class RuneType(Enum):
    FLAME = "flame"           # 火焰符文：攻击附带燃烧
    FROST = "frost"           # 冰霜符文：攻击附带减速
    POISON = "poison"         # 毒素符文：攻击附带中毒
    POWER = "power"           # 力量符文：伤害+15%
    VITALITY = "vitality"     # 生命符文：最大生命+30
    SWIFTNESS = "swiftness"   # 迅捷符文：移速+10%
    CRITICAL = "critical"     # 暴击符文：暴击率+10%
    VAMPIRE = "vampire"       # 吸血符文：生命偷取+5%
    GUARDIAN = "guardian"     # 守护符文：护甲+10
    FRENZY = "frenzy"         # 狂怒符文：攻速+15%
    THUNDER = "thunder"       # 雷电符文：攻击有几率连锁闪电
    REGEN = "regen"           # 再生符文：每秒回复2点生命
    LUCK = "luck"             # 幸运符文：掉落率+20%
    SHADOW = "shadow"         # 暗影符文：暴击伤害+50%
    TITAN = "titan"           # 泰坦符文：体型增大，近战范围+20%

class GameState(Enum):
    MENU = auto()
    SETTINGS = auto()
    TUTORIAL = auto()
    PLAYING = auto()
    PAUSED = auto()
    SKILL_SELECT = auto()  # 替换 SKILL_TREE
    GAME_OVER = auto()
    VICTORY = auto()
    DIALOGUE = auto()
    ENDING = auto()
    RECORDS = auto()  # 新增：记录查看
    ACHIEVEMENTS = auto() #新增:成就页面状态
    GLOBAL_RANK = auto()  # v2.22.13 全球排行榜（单人争分夺秒）
    MODE_SELECT = auto()  # 新增：模式选择（故事/无尽）
    DIFFICULTY_SELECT = auto()  # 新增：难度选择页面
    STORY_ARCHIVE = auto()
    CODEX = auto()  # 新增：剧情资料库
    SKILL_TREE = auto()  # 新增：技能树界面
    MAP_TRANSITION = auto()  # 新增：地图切换过场
    TEXT_VIEWER = auto()  # 新增：可拾取文本查看界面
    MOD_MANAGER = auto()  # 新增：Mod管理页面
    KEYMAP = auto()  # v2.20.1：按键映射（键控改键）
    UPDATE = auto()  # 新增：自动更新页面
    UPDATE_NOTES = auto()  # 新增：更新说明/版本详情页面
    RUNE_VIEW = auto()  # 新增：符文查看界面（玩家拥有符文+详情）
    EQUIP_SELECT = auto()  # 新增：局外装备选择（武器+角色，开始游戏前）
    # v2.9.0 多人分阶段开局：地图 → P1武器 → P1角色 → P2武器 → P2角色
    MAP_SELECT = auto()
    WEAPON_SELECT_P1 = auto()
    CHARACTER_SELECT_P1 = auto()
    WEAPON_SELECT_P2 = auto()
    CHARACTER_SELECT_P2 = auto()
    # v2.22.5：同屏 3/4 人开局也要各自选武器/角色
    WEAPON_SELECT_P3 = auto()
    CHARACTER_SELECT_P3 = auto()
    WEAPON_SELECT_P4 = auto()
    CHARACTER_SELECT_P4 = auto()
    HUD_EDIT = auto()  # 新增：HUD触控按钮自定义布局编辑
    PLAY_SELECT = auto()  # 新增：开始游戏 → 单人/多人选择
    MULTIPLAYER_SELECT = auto()  # 多人 → 同屏双人选择
    MULTI_ROOM_CONFIG = auto()  # v2.2.9：同屏多人房间配置（人数/玩法/阵营/难度/地图/模式/统一武器）
    DYING = auto()    # v2.8.0：死亡反应时间（不立刻结算，慢动作展示死亡瞬间）
    REPLAY = auto()   # v2.8.0：全局回放（自由摄像机 + 数据面板）
    DEATH_DETAIL = auto()  # v2.8.2：死亡详情独立页面（带退出按钮，触控可滚动）
    REPLAY_LIST = auto()   # v2.9.1：主菜单回放列表（已保存的死亡/通关录像）
    GACHA = auto()         # v2.8.9：军械库补给（武器抽取，米哈游式保底）
    SLOT_MACHINE = auto()  # v2.8.9：老虎机
    BOT_CONFIG = auto()    # v2.9.17：多人模式玩家 AI 配置（最多 9 个）
    SAVE_SLOTS = auto()    # v2.21.0：继续游戏 → 存档槽列表（进入/导入/导出/返回）
    # v2.10.0 网络联机
    NET_ROOM_LIST = auto()   # 局域网房间列表
    NET_CREATE_ROOM = auto() # 创建房间配置页
    NET_JOIN_ROOM = auto()   # 加入房间（IP/端口/密码）
    NET_LOBBY = auto()       # 大厅（队伍/聊天/准备）
    NET_LOADOUT = auto()     # 开赛前选武器与角色（30 秒超时）


class ControlMode(Enum):
    KEYBOARD = auto()
    TOUCH = auto()

class GameMode(Enum):
    TIMED = auto()
    ENDLESS = auto()
    STORY = auto()  # 新增：故事模式

class MapType(Enum):
    SCHOOL = auto()        # 学校（第一章）
    STREET = auto()        # 街区（第二章）
    DOWNTOWN = auto()      # 城市中心区（第三章）
    SUBURB = auto()        # 郊区（第四章）
    NUCLEAR_PLANT = auto() # 核电站（第五章）

class EnemyType(Enum):
    ZOMBIE_NORMAL = auto()
    ZOMBIE_FAST = auto()
    ZOMBIE_TANK = auto()
    ZOMBIE_RANGED = auto()
    ZOMBIE_EXPLODER = auto()   # 爆炸僵尸 - 靠近玩家后自爆
    ZOMBIE_CRAWLER = auto()    # 爬行者 - 体型小，速度快，难以命中
    ZOMBIE_SPLITTER = auto()   # 分裂者 - 死后分裂成2个小僵尸
    ZOMBIE_SHIELD = auto()     # 盾兵僵尸 - 正面减伤
    ZOMBIE_HEALER = auto()     # 治疗僵尸 - 给周围僵尸回血
    ZOMBIE_PHANTOM = auto()    # 幻影僵尸 - 偶尔隐身
    BOSS_LONG = auto()
    BOSS_XIANG = auto()
    # === 新Boss ===
    BOSS_MUTANT = auto()      # 变异体Boss - 高伤害连招
    BOSS_QUEEN = auto()       # 尸潮女王 - 召唤+控制
    BOSS_TITAN = auto()       # 泰坦 - 巨型坦克Boss
    BOSS_WANG = auto()        # 王某 - 枪械+死神镰刀双形态，极强
    BOSS_FALSEGOD = auto()    # 伪神 - 时间/空间之主，王车易位（v2.9.33）
    APOSTLE_FALSEGOD = auto() # 伪神的使徒 - 只有处决攻击（v2.9.33）
    BOSS_A150 = auto()        # A-150 敌国150号特种变异体 - 钩爪牵引+连招，远近通吃（v2.16.2）
    # === 精英怪 ===
    ELITE_BRUTE = auto()      # 精英蛮兵 - 高血量重击
    ELITE_ASSASSIN = auto()   # 精英刺客 - 高速高爆
    ELITE_SORCERER = auto()   # 精英术士 - 远程法术
    ELITE_GUARDIAN = auto()   # 精英守卫 - 护盾+治疗
    # === 新普通僵尸 ===
    ZOMBIE_SPITTER = auto()   # 吐酸僵尸 - 远程酸液
    ZOMBIE_LEAPER = auto()    # 跳跃僵尸 - 远距离扑击
    ZOMBIE_CORPSE_EATER = auto() # 食尸者 - 吞噬尸体变强
    ZOMBIE_WRAITH = auto()    # 怨灵 - 穿墙+恐惧
    # === 新增僵尸类型 ===
    ZOMBIE_BOMBER = auto()       # 爆破手 - 投掷炸弹
    ZOMBIE_FROST = auto()        # 冰霜僵尸 - 减速攻击
    ZOMBIE_VENOM = auto()        # 剧毒僵尸 - 中毒DOT
    ZOMBIE_BERSERKER = auto()    # 狂暴僵尸 - 低血量加速
    ZOMBIE_GHOUL = auto()        # 食尸鬼 - 啃咬持续伤害
    ZOMBIE_SHAMAN = auto()       # 萨满僵尸 - 增益周围僵尸
    ZOMBIE_HUNTER = auto()       # 猎人僵尸 - 远程精准射击
    ZOMBIE_JUGGERNAUT = auto()   # 重甲僵尸 - 高护甲高血量
    # === v2.16.0 铁砧公约正规军（不是感染者，是"人"）===
    ENEMY_SOLDIER = auto()       # 公约列兵 - 步枪点射，标准交战距离
    ENEMY_SNIPER = auto()        # 公约狙击手 - 远距离瞄准线 + 单发高伤
    ENEMY_HEAVY = auto()         # 公约重机枪手 - 高血量压制扫射
    ENEMY_SAPPER = auto()        # 公约工兵 - 手雷/燃烧瓶投掷
    ENEMY_SPECIAL = auto()       # 公约特种兵 - 高速侧翼 + 短点射
    ENEMY_OFFICER = auto()       # 公约军官 - 光环增益 + 呼叫增援
    BOSS_MIMIC = auto()          # 模仿者 - 限时偷取玩家主动技能并模仿释放（v2.22.8）

class WeaponType(Enum):
    PISTOL = auto()
    RIFLE = auto()
    SHOTGUN = auto()
    SNIPER = auto()
    MACHINE_GUN = auto()
    ROCKET_LAUNCHER = auto()
    FLAMETHROWER = auto()
    CROSSBOW = auto()          # 十字弩 - 高穿透，可回收
    GRENADE_LAUNCHER = auto()  # 榴弹发射器 - 抛物线AOE
    PLASMA_RIFLE = auto()      # 等离子步枪 - 持续伤害
    RAILGUN = auto()           # 轨道炮 - 超高伤害，穿透一切
    PLASMA_SNIPER = auto()     # 弑星者 - 传说等离子狙击，近光速弹丸无视掩体（v2.11.0）
    MINIGUN = auto()           # 加特林 - 极高射速，移动减速
    DOUBLE_BARREL = auto()     # 双管霰弹 - 近距离毁灭
    SEMI_AUTO_SNIPER = auto()  # 连狙 - 半自动狙击，高射速高精度
    # 近战武器
    KNIFE = auto()             # 匕首 - 快速近战，高暴击
    BAT = auto()               # 棒球棍 - 中速近战，击退效果
    CHAINSAW = auto()          # 电锯 - 持续伤害，高DPS
    SCYTHE = auto()            # 死神镰刀 - 近战+扔出返回，击败王某解锁
    # 手枪扩展
    REVOLVER = auto()          # 左轮手枪 - 高伤害，低射速
    DESERT_EAGLE = auto()      # 沙漠之鹰 - 超高伤害，低射速
    # 冲锋枪扩展
    SMG = auto()               # 冲锋枪 - 基础冲锋枪
    UMP45 = auto()             # UMP45 - 高伤害冲锋枪
    P90 = auto()               # P90 - 高射速大容量
    # 步枪扩展
    AK47 = auto()              # AK47 - 高伤害，后坐力大
    M4A1 = auto()              # M4A1 - 均衡步枪
    SCAR = auto()              # SCAR - 高精度步枪
    # 狙击枪扩展
    AWP = auto()               # AWP - 超高伤害狙击
    # 霰弹枪扩展
    AA12 = auto()              # AA12 - 全自动霰弹枪
    # 重武器扩展
    LMG = auto()               # 轻机枪 - 大容量，中等射速
    # 投掷物
    GRENADE = auto()           # 手雷 - 范围爆炸伤害
    MOLOTOV = auto()           # 燃烧瓶 - 持续燃烧区域
    SMOKE_GRENADE = auto()     # 烟雾弹 - 减速视野内敌人


# ========== 故事模式地图配置 ==========
MAP_CONFIGS = {
    MapType.SCHOOL: {
        "name": "岚川大学·旧校区",
        "chapter": "第一章",
        "description": "你被空降到母校。三年前，你和三个室友从这里毕业；现在，这里是‘静默档案’的坐标原点。",
        "time_limit": 1200,  # 20分钟（秒）
        "bg_color": (25, 25, 30),
        "obstacle_types": ["desk", "chair", "podium", "blackboard", "bookshelf", "locker",
                           "basketball_hoop", "pingpong_table", "water_dispenser", "trash_bin",
                           "flower_bed", "school_bus", "fence", "wall", "barricade", "pillar", "debris_pile"],
        "enemy_weights": {
            EnemyType.ZOMBIE_NORMAL: 50, EnemyType.ZOMBIE_FAST: 20, EnemyType.ZOMBIE_RANGED: 10,
            EnemyType.ZOMBIE_TANK: 5, EnemyType.ZOMBIE_CRAWLER: 8, EnemyType.ZOMBIE_EXPLODER: 4,
            EnemyType.ZOMBIE_SPLITTER: 3,
            EnemyType.ZOMBIE_SPITTER: 5, EnemyType.ZOMBIE_LEAPER: 4, EnemyType.ZOMBIE_WRAITH: 2,
        },
        "weapon_pool": [WeaponType.PISTOL, WeaponType.RIFLE, WeaponType.SHOTGUN, WeaponType.CROSSBOW],
        "boss_type": EnemyType.BOSS_LONG,
        "boss_spawn_minute": 15,
        "special_event": "school_evacuation",  # 14分钟后从室内转场室外
        "difficulty_mult": 1.0,
    },
    MapType.STREET: {
        "name": "边境城区·撤离线",
        "chapter": "第二章",
        "description": "防线在四十八小时内崩溃。难民、溃兵和举着白旗的归民，挤在同一条公路上。",
        "time_limit": 1200,
        "bg_color": (20, 22, 28),
        "obstacle_types": ["car", "bus_stop", "streetlight", "mailbox", "fire_hydrant", "bench",
                           "trash_bin", "fence", "wall", "barricade", "pillar", "debris_pile",
                           "shopping_cart", "vending_machine", "dumpster"],
        "enemy_weights": {
            EnemyType.ZOMBIE_NORMAL: 40, EnemyType.ZOMBIE_FAST: 22, EnemyType.ZOMBIE_RANGED: 15,
            EnemyType.ZOMBIE_TANK: 8, EnemyType.ZOMBIE_CRAWLER: 5, EnemyType.ZOMBIE_EXPLODER: 5,
            EnemyType.ZOMBIE_SPLITTER: 3, EnemyType.ZOMBIE_SHIELD: 2,
            EnemyType.ZOMBIE_SPITTER: 4, EnemyType.ZOMBIE_LEAPER: 3, EnemyType.ZOMBIE_CORPSE_EATER: 2,
            EnemyType.ELITE_BRUTE: 1, EnemyType.ELITE_ASSASSIN: 1,
        },
        "weapon_pool": [WeaponType.RIFLE, WeaponType.SHOTGUN, WeaponType.MACHINE_GUN, WeaponType.GRENADE_LAUNCHER, WeaponType.CROSSBOW, WeaponType.SEMI_AUTO_SNIPER],
        "boss_type": EnemyType.BOSS_XIANG,
        "boss_spawn_minute": 15,
        "special_event": "street_blackout",  # 12分钟后停电，视野缩小
        "difficulty_mult": 1.2,
    },
    MapType.DOWNTOWN: {
        "name": "联合指挥区·废墟",
        "chapter": "第三章",
        "description": "环陆同盟的旗帜还挂在楼顶，指挥链却已经断了。每个人都在等一个能背锅的真相。",
        "time_limit": 1200,
        "bg_color": (38, 18, 14),  # 市中心 - 火光橙红
        "obstacle_types": ["car", "bus", "truck", "barricade", "wall", "pillar", "debris_pile",
                           "checkpoint", "sandbag", "wrecked_tank", "burning_car", "billboard",
                           "bus_stop", "streetlight", "bench"],
        "enemy_weights": {
            EnemyType.ZOMBIE_NORMAL: 25, EnemyType.ZOMBIE_FAST: 18, EnemyType.ZOMBIE_RANGED: 15,
            EnemyType.ZOMBIE_TANK: 8, EnemyType.ZOMBIE_EXPLODER: 7, EnemyType.ZOMBIE_SPLITTER: 5,
            EnemyType.ZOMBIE_SHIELD: 4, EnemyType.ZOMBIE_HEALER: 2, EnemyType.ZOMBIE_PHANTOM: 2,
            EnemyType.ZOMBIE_SPITTER: 4, EnemyType.ZOMBIE_LEAPER: 3, EnemyType.ZOMBIE_WRAITH: 3,
            EnemyType.ELITE_BRUTE: 2, EnemyType.ELITE_SORCERER: 2,
        },
        "weapon_pool": [WeaponType.MACHINE_GUN, WeaponType.ROCKET_LAUNCHER, WeaponType.FLAMETHROWER,
                        WeaponType.GRENADE_LAUNCHER, WeaponType.SHOTGUN, WeaponType.DOUBLE_BARREL,
                        WeaponType.SEMI_AUTO_SNIPER],
        "boss_type": EnemyType.BOSS_MUTANT,
        "boss_spawn_minute": 14,
        "special_event": "downtown_airstrike",  # 10分钟后军方空袭，随机爆炸
        "difficulty_mult": 1.4,
    },
    MapType.SUBURB: {
        "name": "白垩撤离走廊",
        "chapter": "第四章",
        "description": "通往零号设施的补给线。赫尔维亚的疫苗箱、岚川的难民车、归民的使节，都从这条路上经过。",
        "time_limit": 1200,
        "bg_color": (18, 30, 18),  # 郊区 - 幽暗墨绿
        "obstacle_types": ["house", "shed", "fence", "tree", "bush", "well", "haystack",
                           "tractor", "water_tower", "barricade", "wall", "debris_pile", "pillar",
                           "trash_bin", "bench"],
        "enemy_weights": {
            EnemyType.ZOMBIE_NORMAL: 20, EnemyType.ZOMBIE_FAST: 15, EnemyType.ZOMBIE_RANGED: 10,
            EnemyType.ZOMBIE_TANK: 10, EnemyType.ZOMBIE_CRAWLER: 8, EnemyType.ZOMBIE_EXPLODER: 7,
            EnemyType.ZOMBIE_SPLITTER: 5, EnemyType.ZOMBIE_SHIELD: 4, EnemyType.ZOMBIE_HEALER: 3,
            EnemyType.ZOMBIE_PHANTOM: 2, EnemyType.ZOMBIE_CORPSE_EATER: 5, EnemyType.ZOMBIE_WRAITH: 4,
            EnemyType.ELITE_ASSASSIN: 2, EnemyType.ELITE_GUARDIAN: 2,
        },
        "weapon_pool": [WeaponType.SNIPER, WeaponType.RIFLE, WeaponType.SHOTGUN, WeaponType.FLAMETHROWER,
                        WeaponType.CROSSBOW, WeaponType.MINIGUN, WeaponType.SEMI_AUTO_SNIPER],
        "boss_type": EnemyType.BOSS_QUEEN,
        "boss_spawn_minute": 14,
        "special_event": "suburb_mutation",  # 8分钟后变异体大量出现
        "difficulty_mult": 1.6,
    },
    MapType.NUCLEAR_PLANT: {
        "name": "白垩井·零号设施",
        "chapter": "第五章 - 终章",
        "description": "核电站只是掩护。真正的东西埋在反应堆下面——一座会说话的城市，和一份不该被人类看到的协议。",
        "time_limit": 1200,
        "bg_color": (12, 14, 35),  # 核电站 - 深紫辐射
        "obstacle_types": ["reactor", "pipe", "control_panel", "barrel", "crate", "barricade",
                           "wall", "pillar", "debris_pile", "generator", "cooling_tower",
                           "radiation_barrier", "terminal", "server_rack"],
        "enemy_weights": {
            EnemyType.ZOMBIE_NORMAL: 15, EnemyType.ZOMBIE_FAST: 12, EnemyType.ZOMBIE_RANGED: 12,
            EnemyType.ZOMBIE_TANK: 10, EnemyType.ZOMBIE_EXPLODER: 8, EnemyType.ZOMBIE_SPLITTER: 7,
            EnemyType.ZOMBIE_SHIELD: 5, EnemyType.ZOMBIE_HEALER: 4, EnemyType.ZOMBIE_PHANTOM: 5,
            EnemyType.ZOMBIE_CRAWLER: 4, EnemyType.ZOMBIE_SPITTER: 5, EnemyType.ZOMBIE_WRAITH: 5,
            EnemyType.ELITE_BRUTE: 3, EnemyType.ELITE_ASSASSIN: 2, EnemyType.ELITE_SORCERER: 2, EnemyType.ELITE_GUARDIAN: 1,
        },
        "weapon_pool": [WeaponType.PLASMA_RIFLE, WeaponType.RAILGUN, WeaponType.ROCKET_LAUNCHER,
                        WeaponType.MINIGUN, WeaponType.FLAMETHROWER, WeaponType.GRENADE_LAUNCHER],
        "boss_type": EnemyType.BOSS_TITAN,  # 最终Boss：泰坦"
        "boss_spawn_minute": 12,
        "special_event": "nuclear_meltdown",  # 6分钟后堆芯熔毁，辐射区扩散
        "difficulty_mult": 2.0,
    },
}

# 故事模式地图顺序
STORY_MAP_ORDER = [MapType.SCHOOL, MapType.STREET, MapType.DOWNTOWN, MapType.SUBURB, MapType.NUCLEAR_PLANT]

# ========== 剧情文本资料（游戏中可收集） ==========
# 每条：id, 地图, 刷新时间(分钟), 标题, 内容
# v2.13.0：剧情资料库迁移到 story_data.py（多视角叙事，便于后续扩展隐藏结局）
from story_data import (
    STORY_FRAGMENTS_RAW as _STORY_FRAGMENTS_RAW,
    STORY_INTRO_RAW as _STORY_INTRO_RAW,
    STORY_ENDING_DIALOGUE as _STORY_ENDING_DIALOGUE,
)


def _map_key_dict(raw):
    out = {}
    for _k, _v in raw.items():
        try:
            out[MapType[_k]] = _v
        except Exception:
            continue
    return out


STORY_FRAGMENTS = _map_key_dict(_STORY_FRAGMENTS_RAW)
STORY_INTRO_DIALOGUE = _map_key_dict(_STORY_INTRO_RAW)
STORY_ENDING_DIALOGUE = list(_STORY_ENDING_DIALOGUE)


class SkillType(Enum):
    # 被动技能
    HEALTH_UP = auto()
    SPEED_UP = auto()
    DAMAGE_UP = auto()
    FIRE_RATE_UP = auto()
    CRIT_CHANCE = auto()
    CRIT_DAMAGE = auto()
    LIFE_STEAL = auto()
    PICKUP_RANGE = auto()
    EXP_BOOST = auto()
    COOLDOWN_REDUCTION = auto()
    RELOAD_SPEED = auto()      # 新增：换弹速度 - 加快武器换弹
    ARMOR_UP = auto()          # 新增：护甲提升
    REGENERATION = auto()      # 新增：生命恢复
    DODGE_CHANCE = auto()      # 新增：闪避几率
    VAMPIRE_AURA = auto()      # 新增：吸血光环
    FORTRESS = auto()          # 新增：堡垒 - 静止时减伤
    # 近战专属技能
    MELEE_DAMAGE = auto()      # 近战伤害提升
    MELEE_RANGE = auto()       # 近战范围提升
    MELEE_SPEED = auto()       # 近战攻速提升
    MELEE_LIFESTEAL = auto()   # 近战吸血
    BERSERKER = auto()         # 狂暴 - 低血量增伤
    COMBO_MASTER = auto()      # 连击大师 - 连续攻击增伤

    # 主动技能
    DASH = auto()
    GRENADE = auto()
    TURRET = auto()
    AIRSTRIKE = auto()
    SHIELD_BASH = auto()
    GRAPPLE_PULL = auto()
    TIME_SLOW = auto()
    OVERLOAD = auto()
    RIOT_GEAR = auto()
    STEEL_WILL = auto()
    BLINK = auto()             # 新增：闪烁 - 瞬移到鼠标位置
    BLACK_HOLE = auto()        # 新增：黑洞 - 吸引并伤害敌人
    ICE_NOVA = auto()          # 新增：冰霜新星 - 冻结周围敌人
    CHAIN_LIGHTNING = auto()   # 新增：连锁闪电
    BERSERK = auto()           # 新增：狂暴 - 攻速翻倍，受到伤害增加
    PHANTOM_STRIKE = auto()    # 新增：幻影打击 - 分身攻击
    MEDIC_POD = auto()         # 新增：医疗舱 - 持续回血区域
    SHOCKWAVE = auto()         # 新增：冲击波 - 推开周围敌人
    # Buff相关技能
    FLAME_ENCHANT = auto()     # 火焰附魔 - 攻击几率施加燃烧
    FROST_ENCHANT = auto()     # 冰霜附魔 - 攻击几率施加减速
    POISON_ENCHANT = auto()    # 剧毒附魔 - 攻击几率施加中毒
    BLOODLUST = auto()         # 嗜血 - 击杀后获得加速buff
    WAR_CRY = auto()           # 战吼 - 主动获得多重正面buff
    PURIFY = auto()            # 净化 - 清除debuff并短暂无敌
    ELEMENTAL_MASTERY = auto() # 元素精通 - 增强debuff效果
    ADRENALINE = auto()        # 肾上腺素 - 装备防爆套装时体力上限和回复提升
    FEARLESS_CHARGE = auto()   # v2.7.0 无畏冲锋 - 防爆套装→肾上腺素后解锁的限时冲撞状态
    # 传说级武器专属技能（持有对应武器自动解锁，等级随武器等级成长）
    SCYTHE_DANCE = auto()      # 死神镰刀·死亡轮回 - 360°满月斩收割周围一切
    MINIGUN_OVERDRIVE = auto() # 加特林·过热倾泻 - 射速暴增+弹药无限
    RAILGUN_ANNIHILATION = auto() # 轨道炮·湮灭射线 - 超粗贯穿射线+爆炸
    PLASMA_OVERLOAD = auto()   # v2.11.0 弑星者·超新星倾泻 - 过载快速连发
    KILL_CD_SLASH = auto()     # 死亡咏唱 - 每击杀一个敌人，所有冷却中技能冷却缩短（高级技能）
    VEHICLE_SUMMON = auto()    # 载具召唤（v2.2.0）- 生命强化满级解锁：重卡/99A坦克/武装直升机
    SCAN = auto()              # v2.9.31 战术扫描 - 无前置主动技能：揭示周围敌情
    # v2.10.6 新技能
    ENERGY_MIRROR = auto()     # 能量镜面护盾 - 主动：按比例反伤 + 轨道炮按入射角反射
    NIRVANA_ECHO = auto()      # 涅槃残响 - 被动（1 级）：死亡强制复活 30 秒
    # v2.14.0 新技能
    BULWARK = auto()           # 磐石壁垒 - 固定弧形屏障，独立耐久，阻挡敌方单位与投射物
    ARTILLERY = auto()         # 火炮支援 - 远方弧线炮弹随机覆盖，无落点预警圈
    # v2.15.0 制导体系
    SUICIDE_DRONE = auto()     # 游隼蜂群 - 矩形航线自爆无人机，优先追敌方玩家
    GUIDED_ROCKET = auto()     # 猎隼巡航弹 - 进入导弹视角，手动操舵与主动引爆
    MILITARY_SUPPORT = auto()  # v2.15.1 机动支援 - 呼叫运兵车/直升机/坦克与AI士兵
    OPTICAL_CLOAK = auto()     # v2.18.0 折光迷彩 - 仅光学隐身：子弹/技能可见、声音照旧招僵尸、仍可被打中
    COMBAT_DOG = auto()        # v2.19.0 军犬 - 被动召唤：跟随、咬敌、侦测，可被攻击，打光血回身边养伤


# ==================== v2.5.7 技能冷却表（P1/P2 唯一真源） ====================
# 修复：此前 P1 在 _use_skill / _use_skill_aimed 里各写了一份冷却表（且 _use_skill_aimed
# 缺了传说级技能 → 预瞄释放时 CD 变成默认 10s），P2 又是第三份（载具召唤还被写成 12s）。
# 现在统一到这张表，P1/P2/预瞄/短按 全部共用，保证同一技能 CD 一致。
SKILL_COOLDOWNS = {
    # 基础主动技
    SkillType.DASH: 5.0,
    SkillType.GRENADE: 8.0,
    SkillType.TURRET: 24.0,   # v2.10.2：15s → 24s（旧值配合 14~22s 待机近乎永久在线）
    SkillType.AIRSTRIKE: 38.0,   # v2.22.9：35→38（新增伤害冲击波，爆发与清场更强）
    SkillType.GRAPPLE_PULL: 2.0,
    SkillType.TIME_SLOW: 28.0,   # v2.22.9：25→28（强控减速，避免近乎常驻）
    SkillType.OVERLOAD: 30.0,
    SkillType.RIOT_GEAR: 30.0,
    SkillType.STEEL_WILL: 30.0,
    SkillType.BLINK: 8.0,
    SkillType.BLACK_HOLE: 28.0,  # v2.22.9：25→28（聚怪强控）
    SkillType.ICE_NOVA: 20.0,
    # v2.22.7-internal6：连锁闪电改为被动，不再有主动冷却
    SkillType.BERSERK: 20.0,
    SkillType.PHANTOM_STRIKE: 18.0,
    SkillType.MEDIC_POD: 33.0,    # v2.22.9：30→33（持续治疗/减伤覆盖过长）
    SkillType.FEARLESS_CHARGE: 18.0,   # v2.7.0 无畏冲锋（实际按等级递减，见 _fearless_cd_for）
    # Buff 系
    SkillType.WAR_CRY: 27.0,      # v2.22.9：25→27
    SkillType.PURIFY: 35.0,
    # 传说级武器专属
    SkillType.SCYTHE_DANCE: 30.0,
    SkillType.MINIGUN_OVERDRIVE: 25.0,
    SkillType.RAILGUN_ANNIHILATION: 35.0,
    SkillType.PLASMA_OVERLOAD: 30.0,
    SkillType.VEHICLE_SUMMON: 60.0,
    SkillType.SCAN: 18.0,             # v2.9.31 战术扫描
    SkillType.OPTICAL_CLOAK: 26.0,    # v2.18.0 折光迷彩（只改视觉，不改声音/受击）
    SkillType.ENERGY_MIRROR: 26.0,    # v2.10.6 能量镜面护盾
    SkillType.BULWARK: 28.0,          # v2.14.0 磐石壁垒
    SkillType.ARTILLERY: 45.0,        # v2.22.9：42→45（大范围轰炸+冲击波）
    SkillType.SUICIDE_DRONE: 36.0,    # v2.22.9：34→36（蜂群爆炸+冲击波）
    SkillType.GUIDED_ROCKET: 42.0,    # v2.22.9：40→42（巡航弹爆炸+冲击波）
    SkillType.MILITARY_SUPPORT: 55.0, # v2.22.9：CD 不变，改用 12 兵/3 坦克上限控制常驻强度
}
DEFAULT_SKILL_COOLDOWN = 10.0


def get_skill_cooldown(skill_type, cooldown_mult=1.0):
    """统一取技能冷却秒数（P1/P2 共用）。v2.9.31：优先读数据库 skills.extra.cooldown。
    数据库没有该行/该列时回落到内置 SKILL_COOLDOWNS。"""
    base = None
    try:
        from gamedata import db as _gdb
        _row = _gdb.skill(skill_type, fallback=None) or {}
        _cdv = _row.get("cooldown")
        if _cdv is not None:
            base = float(_cdv)
    except Exception:
        base = None
    if base is None:
        base = SKILL_COOLDOWNS.get(skill_type, DEFAULT_SKILL_COOLDOWN)
    try:
        mult = float(cooldown_mult) if cooldown_mult else 1.0
    except Exception:
        mult = 1.0
    if mult < 0:
        mult = 1.0
    # v2.10.2：机炮冷却下限保护 —— 老存档的数据库里仍写着 15s，
    # 只改常量对已安装的玩家无效，这里统一兜底（与待机 8.7~13.5s 拉开）。
    if skill_type == SkillType.TURRET:
        return max(float(base) * mult, 24.0)
    return base * mult


# ==================== v2.7.0 无畏冲锋参数 ====================
# 防爆套装 → 肾上腺素 → 无畏冲锋 解锁链的最后一级：限时冲撞状态
# v2.8.8：无畏冲锋基础时长 2.0s → 10s（原时长太短，冲撞手感几乎体会不到）
FEARLESS_CHARGE_DURATION = {1: 10.0, 2: 11.0, 3: 12.0, 4: 13.0, 5: 15.0}   # 各等级持续时间（秒）
FEARLESS_CHARGE_DAMAGE_REDUCTION = 0.50   # 冲锋期间任意伤害减伤 50%
FEARLESS_CHARGE_SPEED_MULT = 1.50         # 冲锋期间移速 +50%
FEARLESS_CHARGE_TURN_RATE = 70.0          # 冲锋期间转向速度（度/秒，正常为瞬时转向）
FEARLESS_CHARGE_CD_BASE = 26.0            # v2.14.0：冷却必须始终长于持续时间（防无缝）
FEARLESS_CHARGE_CD_PER_LEVEL = 1.5
FEARLESS_CHARGE_CD_MIN = 20.0
FEARLESS_PLAYER_HP_DRAIN = 0.50           # 撞到敌对玩家：直接扣除其 50% 最大生命
FEARLESS_PLAYER_STUN = 2.0                # 撞到敌对玩家：强眩晕秒数


def get_fearless_charge_duration(level=1):
    """无畏冲锋持续秒数（按技能等级）"""
    try:
        lv = int(level)
    except Exception:
        lv = 1
    return FEARLESS_CHARGE_DURATION.get(lv, FEARLESS_CHARGE_DURATION[1])


def get_fearless_charge_cooldown(level=1, cooldown_mult=1.0):
    """无畏冲锋冷却（按技能等级递减，再乘冷却缩减）"""
    try:
        lv = max(1, int(level))
    except Exception:
        lv = 1
    try:
        mult = float(cooldown_mult) if cooldown_mult else 1.0
    except Exception:
        mult = 1.0
    if mult < 0:
        mult = 1.0
    cd = FEARLESS_CHARGE_CD_BASE - (lv - 1) * FEARLESS_CHARGE_CD_PER_LEVEL
    cd = max(FEARLESS_CHARGE_CD_MIN, cd) * mult
    # v2.14.0：即使冷却缩减堆满，也必须留出 4 秒空窗；
    # 旧版 Lv5 持续 15s、冷却最低 10s → 冲锋结束即可再冲，表现为无缝。
    _dur = get_fearless_charge_duration(lv)
    return max(cd, _dur + 4.0)


# ==================== 局外商店：武器价格（金币） ====================
# 武器解锁价格（首次购买），升级费用 = 基础价 * 0.6 * 目标等级
WEAPON_PRICES = {
    "PISTOL": 0,             # 初始武器，默认拥有
    "KNIFE": 120, "BAT": 180, "CHAINSAW": 320,
    "REVOLVER": 250, "DESERT_EAGLE": 450,
    "SMG": 220, "UMP45": 380, "P90": 420,
    "RIFLE": 300, "AK47": 500, "M4A1": 460, "SCAR": 560,
    "SHOTGUN": 350, "DOUBLE_BARREL": 420, "AA12": 600,
    "SNIPER": 400, "SEMI_AUTO_SNIPER": 520, "AWP": 680,
    "MACHINE_GUN": 550, "MINIGUN": 900, "LMG": 650,
    "ROCKET_LAUNCHER": 700, "GRENADE_LAUNCHER": 620,
    "FLAMETHROWER": 480, "CROSSBOW": 300, "PLASMA_RIFLE": 640, "RAILGUN": 980,
    "GRENADE": 150, "MOLOTOV": 150, "SMOKE_GRENADE": 120,
    # 死神镰刀：需打败王某（ZOMBIE_WANG）后才可购买解锁
    "SCYTHE": 3000,
}
# 死神镰刀特殊解锁条件标记
SCYTHE_REQUIRES_WANG = True

# ==================== 局外角色（有特殊能力，可购买/升级） ====================
# 每个角色：价格、描述、能力、初始属性加成
CHARACTERS = {
    "幸存者": {
        "price": 0, "label": "列兵·林昭",
        "desc": "岚川陆军列兵，各科目均衡，从边境哨所一路打到旧校区",
        "hp_bonus": 0, "speed_bonus": 0, "damage_bonus": 0,
        "crit_bonus": 0, "ability": "新兵底子：无额外加成，但没有任何短板"
    },
    "医护兵": {
        "price": 500, "label": "卫生员·苏芮",
        "desc": "前线卫生队出身，能在临时掩体里把伤口从鬼门关拉回来",
        "hp_bonus": 20, "speed_bonus": 0, "damage_bonus": 0,
        "crit_bonus": 0, "ability": "战地包扎：每2秒回复1点生命",
        "regen": 0.5
    },
    "突击手": {
        "price": 800, "label": "突击兵·陈锋",
        "desc": "把火力覆盖当成战术的猛人，信奉「先打空弹匣再讲道理」",
        "hp_bonus": 0, "speed_bonus": 0, "damage_bonus": 0.12,
        "crit_bonus": 0.05, "ability": "火力压制：全武器伤害+12%，暴击+5%"
    },
    "疾行者": {
        "price": 900, "label": "侦察兵·叶莺",
        "desc": "边境侦察连的活地图，习惯在尸群合围前先找到缝隙",
        "hp_bonus": 0, "speed_bonus": 0.35, "damage_bonus": 0,
        "crit_bonus": 0, "ability": "轻装疾进：移速+10%"
    },
    "铁壁": {
        "price": 1100, "label": "重装兵·岳岩",
        "desc": "背着重型防爆甲走在最前面，替身后的人挡下第一轮冲击",
        "hp_bonus": 50, "speed_bonus": 0, "damage_bonus": 0,
        "crit_bonus": 0, "ability": "重装壁垒：生命上限+50，受到伤害-10%",
        "dmg_reduce": 0.1
    },
    "死神": {
        "price": 2500, "label": "肃清者·无名",
        "desc": "档案被整页涂黑的近战处决者，只在归民九席的名单上留下刀痕（需击败王某后出现）",
        "hp_bonus": -10, "speed_bonus": 0.1, "damage_bonus": 0.25,
        "crit_bonus": 0.1, "ability": "肃清：仅近战伤害+25%，暴击+10%",
        "requires_scythe": True, "melee_only_damage": True
    },
}

# ==================== 组合技（多个技能达到等级后触发） ====================
# key: 组合名; require: {技能类型名: 最低等级}; bonus: 解锁时获得的被动加成
COMBO_SKILLS = {
    "火焰风暴": {
        "require": {"FLAME_ENCHANT": 2, "ELEMENTAL_MASTERY": 1},
        "desc": "火焰附魔+元素精通：燃烧伤害大幅提升",
        "bonus": {"damage": 0.15},
    },
    "冰霜领域": {
        "require": {"FROST_ENCHANT": 2, "ELEMENTAL_MASTERY": 1},
        "desc": "冰霜附魔+元素精通：冻结时间延长，冰伤提升",
        "bonus": {"damage": 0.15},
    },
    "剧毒专家": {
        "require": {"POISON_ENCHANT": 2, "ELEMENTAL_MASTERY": 1},
        "desc": "剧毒附魔+元素精通：中毒持续与伤害提升",
        "bonus": {"damage": 0.15},
    },
    "狂暴野兽": {
        "require": {"BERSERK": 2, "BLOODLUST": 1},
        "desc": "狂暴+嗜血：攻速提升，击杀后更强",
        "bonus": {"fire_rate": 0.15},
    },
    "钢铁巨像": {
        "require": {"STEEL_WILL": 2, "RIOT_GEAR": 1},
        "desc": "钢铁意志+防爆套装：受伤大幅减免",
        "bonus": {"reduce": 0.15},
    },
    "疾影闪烁": {
        "require": {"BLINK": 2, "PHANTOM_STRIKE": 1},
        "desc": "闪烁+幻影打击：位移与分身更频繁",
        "bonus": {"fire_rate": 0.10, "damage": 0.10},
    },
    "雷霆风暴": {
        "require": {"CHAIN_LIGHTNING": 2, "OVERLOAD": 1},
        "desc": "连锁闪电+过载：闪电更强更远",
        "bonus": {"damage": 0.20},
    },
}


# ==================== v2.9.22 PvP 对玩家伤害：按来源独立结算 ====================
# 旧版通用 ×0.2 太弱，防爆套装 / 载具 / 狙击全部"打不动"。
# 现在通用武器 0.6、狙击 0.9、特高伤武器 1.2；
# 防爆套装与载具走各自独立倍率，不再混用通用衰减。
PVP_GENERAL_MULT = 0.6
PVP_SNIPER_MULT = 0.9
PVP_NO_ATTEN_MULT = 1.2
PVP_GEAR_MULT = 0.85       # 防爆套装肘击 / 盾冲对敌方玩家
PVP_VEHICLE_MULT = 1.15    # 载具撞击对敌方玩家（质量大，不衰减）

# ==================== v2.9.23 ====================
# 技能类 AOE 对敌方玩家的独立伤害倍率（手雷 / 空袭 / EMP 等）
PVP_SKILL_MULT = 0.75
# 「吃伤害一方」的抗性计算系数按来源独立：
# 1.0 = 完整抗性；0.25 = 只吃 25% 抗性减免效果（防爆肘击 / 载具能打动盾与车）
SOURCE_RESIST_SCALE = {"gear": 0.25, "vehicle": 0.20, "skill": 0.45, "default": 1.0}
# 湮灭射线（锁血制）：帧伤较大，对敌方玩家永不致死；对僵尸 / Boss 另算
ANNIHILATION_BEAM_DPS = 220.0
ANNIHILATION_BEAM_TOTAL = 480.0
ANNIHILATION_DURATION = 1.6
ANNIHILATION_PVE_MULT = 0.55
ANNIHILATION_PVP_MULT = 1.0
ANNIHILATION_LOCK_HP = 1          # 敌方玩家至少保留 1 滴血
ZOMBIE_OBSTACLE_SLOW = 0.35       # 僵尸越障时的行动受阻系数

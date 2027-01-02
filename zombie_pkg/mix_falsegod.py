"""v2.9.43 伪神（False God）与四位使徒 Boss 体系。

设计（严格按玩家需求）：
* 一次刷新 = 1 个伪神 + 4 个使徒；
* **使徒不再是"只会处决的桩"**，它们有四种手段：
    1. 宽幅普攻   —— 半径远大于普通僵尸的近身横扫；
    2. 冲刺攻击   —— 先画出**长方形冲击走廊**，再沿走廊冲刺；
    3. 冲刺处决   —— 同样画走廊，但渲染不同（更窄、更暗、带处决纹），
                    被撞到即处决；走廊边缘可以极限躲开；
    4. 原地处决   —— 法术型，圈直接落在玩家脚下（老版处决圈），
                    读条结束时仍在圈内就抹除；
* 每个存活使徒给伪神 +25% 伤害抗性（4 个 = 免疫一切伤害）；
* 使徒全部存活（无人阵亡）时，所有范围圈的**倒计时数字/进度弧都是乱码**，
  玩家读不到真实秒数（内部计时仍然是随机的合理区间，不会出现极端值）；
* 伪神本体不再共用 Boss 框架：不投掷、不冲刺，只放领域圈 / 王车易位，
  且施法间隔明显拉长；
* 共同技能「王车易位」：伪神与随机使徒交换位置（带空间撕裂演出）；
* 伪神登场 = 终局：场上不再刷怪、尸潮与死亡倒计时冻结（见 world.HordeManager
  的 falsegod_lock 与 mix_playing / mix_story 的处理）。
"""
import math
import random
import pygame

from config import EnemyType

# v2.21.0：Surface 预制贴图集 + 有界缓存（全屏遮罩走池，不再每帧 new）
import surf_cache as _sc



# ---------------------------------------------------------------- 常量
APOSTLE_COUNT = 4
# v2.22.7-internal6：使徒无法被击杀，血量归 0 仅「暂时沉睡」。
# 基础复苏间隔 90s，随难度缩短（越难复苏越快）。
APOSTLE_REVIVE_BASE = 90.0
_APOSTLE_REVIVE_DIFF_MUL = {
    "简单": 1.25, "普通": 1.0, "困难": 0.8, "噩梦": 0.65, "地狱": 0.55,
}
# 沉睡使徒复苏时恢复的最大生命比例
APOSTLE_REVIVE_HP_RATIO = 1.0
# 每有一位使徒沉睡，伪神立刻受到其最大生命一定比例的「反噬」真伤（无视抗性）
APOSTLE_SLEEP_GOD_DMG_RATIO = 0.08


def _apostle_revive_interval(game):
    diff = getattr(getattr(game, "config", None), "difficulty", None)
    if not diff:
        diff = getattr(game, "difficulty", "普通")
    mul = _APOSTLE_REVIVE_DIFF_MUL.get(str(diff), 1.0)
    try:
        return max(18.0, APOSTLE_REVIVE_BASE * float(mul))
    except Exception:
        return APOSTLE_REVIVE_BASE


def _sleep_apostle(game, a):
    """使徒血量归 0：进入沉睡（保留在场上、不可受伤、不死亡掉落）。"""
    try:
        a.apostle_sleeping = True
        a.alive = True
        a.hp = 0.0
        a._death_processed = True
        a._atk = None
        a._atk_cd = 2.0
        a.skill_windup = 0.0
        a.knockdown_timer = 0.0
        try:
            a.knockback_vx = a.knockback_vy = 0.0
        except Exception:
            pass
        from ui_pkg.fx import FloatingText
        game.floating_texts.append(FloatingText(
            a.x, a.y - 46, "使徒沉睡", color=(170, 190, 255), lifetime=2.0))
        if hasattr(game, "sweep_rings"):
            game.sweep_rings.append({
                "x": a.x, "y": a.y, "r": 10, "max_r": 90,
                "color": (150, 175, 255), "width": 6,
                "life": 0.6, "max_life": 0.6})
        game.assets.play_sound_random(["boss_death", "explosion"])

        # 沉睡反噬：使徒被镇压时，伪神承受其最大生命一定比例的真实伤害
        # （直接扣血，绕过按活跃使徒数计算的伤害抗性，避免当帧抗性未刷新）。
        try:
            fg = getattr(game, "falsegod", None)
            god = fg.get("god") if isinstance(fg, dict) else None
            if god is not None and getattr(god, "alive", False):
                _dmg = float(getattr(a, "max_hp", a.hp) or 1.0) * APOSTLE_SLEEP_GOD_DMG_RATIO
                god.hp = max(0.0, float(getattr(god, "hp", 0.0)) - _dmg)
                try:
                    from ui_pkg.fx import DamageNumber
                    game.damage_numbers.append(DamageNumber(
                        god.x, god.y - 60, int(_dmg), (190, 150, 255),
                        big=True, crit=False))
                except Exception:
                    pass
                game.floating_texts.append(FloatingText(
                    god.x, god.y - 92, "使徒反噬 -%d" % int(_dmg),
                    color=(214, 180, 255), lifetime=1.6))
                if god.hp <= 0.0:
                    god.alive = False
        except Exception:
            pass

        # 成就：同一波 4 位使徒「同时」沉睡才解锁「四柱皆眠」。
        # apostle_sleep_count 仅作累计统计；apostle_max_concurrent_sleep 记录同波峰值用于进度。
        try:
            rec = getattr(game, "records", None)
            _fg = getattr(game, "falsegod", None)
            _ap = _fg.get("apostles", []) if isinstance(_fg, dict) else []
            _sleeping = sum(1 for x in _ap if getattr(x, "apostle_sleeping", False))
            if rec is not None:
                data = getattr(rec, "data", None)
                if isinstance(data, dict):
                    data["apostle_sleep_count"] = int(
                        data.get("apostle_sleep_count", 0) or 0) + 1
                    data["apostle_max_concurrent_sleep"] = max(
                        int(data.get("apostle_max_concurrent_sleep", 0) or 0), _sleeping)
                if _sleeping >= APOSTLE_COUNT:
                    rec.unlock_achievement("apostle_hunter")
        except Exception:
            pass
    except Exception:
        pass


def _revive_apostle(game, a):
    """沉睡使徒复苏：恢复生命、清除沉睡状态。"""
    try:
        a.apostle_sleeping = False
        a.alive = True
        a.hp = float(getattr(a, "max_hp", a.hp) or a.hp) * APOSTLE_REVIVE_HP_RATIO
        a._death_processed = False
        a._atk = None
        a._atk_cd = random.uniform(1.6, 3.0)
        a.skill_windup = 0.0
        from ui_pkg.fx import FloatingText
        game.floating_texts.append(FloatingText(
            a.x, a.y - 52, "使徒复苏!", color=(210, 180, 255), lifetime=2.2))
        if hasattr(game, "sweep_rings"):
            game.sweep_rings.append({
                "x": a.x, "y": a.y, "r": 20, "max_r": 130,
                "color": (206, 150, 255), "width": 8,
                "life": 0.7, "max_life": 0.7})
        game.assets.play_sound_random(["boss_roar", "boss_death"])
        try:
            rec = getattr(game, "records", None)
            if rec is not None:
                _rd = getattr(rec, "data", None)
                if isinstance(_rd, dict):
                    _rd["apostle_revive_count"] = int(
                        _rd.get("apostle_revive_count", 0) or 0) + 1
                rec.unlock_achievement("apostle_revive_witness")
        except Exception:
            pass
    except Exception:
        pass


def _update_apostle_revive(game, st, all_apostles, dt):
    """每基础 90s（难度缩放）复活场上所有沉睡使徒。"""
    sleeping = [a for a in all_apostles if getattr(a, "apostle_sleeping", False)]
    interval = _apostle_revive_interval(game)
    if not sleeping:
        st["revive_timer"] = interval
        return
    t = float(st.get("revive_timer", interval) or interval) - float(dt)
    st["revive_timer"] = t
    if t <= 0:
        for a in sleeping:
            _revive_apostle(game, a)
        st["revive_timer"] = interval
        try:
            from ui_pkg.fx import FloatingText
            _p = getattr(game, "player", None)
            if _p is not None:
                game.floating_texts.append(FloatingText(
                    _p.x, _p.y - 120, "伪神召回复苏的使徒",
                    color=(220, 190, 255), lifetime=2.4))
        except Exception:
            pass

# ---------------------------------------------------------------- 神性设定 (v2.9.43)
# 伪神不是"被制造出来的 Boss"，也不是"某种更厉害的僵尸"。
# 设定上：它是这个世界的「终局」本身 —— 人类在崩塌的最后阶段才终于
# 看见了它，于是给它起了个自以为是的名字：「伪神」。
# 所以它对玩家说的不是威胁，而是**宣告**：文言文，短、冷、不带情绪。
# v2.9.44：语气改成「西化的文言」——它不威胁，只**宣告**（如经卷里的
# "I am the Alpha and the Omega"），但句式仍是文言：吾/汝/此界/凡有血气者。
GOD_TONGUE = {
    "spawn":      ("吾为始亦为终", "此界至吾而止"),
    "castling":   ("易位", "乾坤在吾掌中，易之则易之"),
    "circle":     ("立界", "画地为牢，汝不得出"),
    "execution":  ("定数", "汝之数，尽于此刻"),
    "apostle":    ("四柱", "四柱既立，吾界不倾"),
    "death":      ("吾亦终焉", "然汝等，仍在劫中"),
}

# 初次相遇：三句话把它从"怪"抬到"神"。只在第一次遭遇时播一次。
GOD_LORE_FIRST = [
    ("吾非受造", "吾非受造之物；吾自太初便在"),
    ("汝等未见吾", "非吾匿形，乃汝目未启"),
    ("稚子，汝来得其时", "凡有血气者，终须见吾一面"),
]

# 乱码字符池：只挑字体里一定有的 ASCII 数字与问号，避免又变豆腐块
_JUNK_CHARS = "？0123456789"


def _junk(n=4):
    """未知乱码（倒计时/时间被伪神遮蔽时显示）。"""
    return "".join(random.choice(_JUNK_CHARS) for _ in range(max(1, int(n))))


def _lore_dim(game):
    """初次相遇只播一次（存进 records，跨存档不再重复）。"""
    try:
        _d = game.records.data.setdefault("misc", {})
        if _d.get("falsegod_lore_seen"):
            return False
        _d["falsegod_lore_seen"] = True
        try:
            game.records._save()
        except Exception:
            pass
        return True
    except Exception:
        return False


def _speak(game, x, y, key, dy=0.0, lifetime=1.8):
    """让伪神"说话"：大字 + 文言注解，浮在它头顶。"""
    _gr, _cn = GOD_TONGUE.get(key, ("", ""))
    try:
        from ui_pkg.fx import FloatingText
        if _gr:
            game.floating_texts.append(FloatingText(
                x, y - 96 + dy, _gr, color=(238, 232, 255), lifetime=lifetime))
        if _cn:
            game.floating_texts.append(FloatingText(
                x, y - 70 + dy, _cn, color=(196, 186, 214), lifetime=lifetime))
    except Exception:
        pass


APOSTLE_ZONE_R = 235.0          # 原地处决圈半径
APOSTLE_WARN = 6.0              # 原地处决读条（秒，实际会在区间内随机）
APOSTLE_WARN_MIN, APOSTLE_WARN_MAX = 4.6, 6.8
APOSTLE_ZONE_CD = 9.5           # 每个使徒的处决间隔（v2.9.43：拉长）

# ---- 使徒新增攻击参数（v2.9.43）----
AP_MELEE_R = 145.0              # 宽幅普攻半径（普通僵尸约 40，这是"大范围"）
AP_MELEE_DMG = 26.0
AP_MELEE_WIND = 0.80            # 前摇
AP_DASH_LEN = 560.0             # 冲刺攻击走廊长度
AP_DASH_WID = 130.0             # 走廊宽度
AP_DASH_DMG = 52.0
AP_DASH_WIND = 1.00
AP_DASH_GO = 0.30
AP_EXEC_DASH_LEN = 780.0        # 冲刺处决走廊更长
AP_EXEC_DASH_WID = 84.0         # 更窄 —— 边缘可以极限躲
AP_EXEC_DASH_WIND = 1.25
AP_EXEC_DASH_GO = 0.22
AP_ATK_CD_MIN, AP_ATK_CD_MAX = 4.2, 7.0
AP_MAX_CONCURRENT = 2           # 同时最多 2 个使徒在读条

GOD_CAST_CD = 15.0              # v2.9.43：伪神刷圈间隔 9 → 15
GOD_CIRCLE_LIFE = 4.6           # 灰 → 变色 → 结算的总时长
GOD_CIRCLE_LIFE_MIN, GOD_CIRCLE_LIFE_MAX = 4.2, 5.6
GOD_GRAY_TIME = 2.0             # 灰色阶段
GOD_GRAY_MIN, GOD_GRAY_MAX = 1.7, 2.4
GOD_CIRCLE_R_MIN, GOD_CIRCLE_R_MAX = 130.0, 300.0
GOD_CASTLING_CD = 22.0          # v2.9.43：易位间隔 12 → 22

# v2.9.41：圈外扣血大幅下调。旧值 0.18/0.3s × 3s = 扣 180% 最大生命
# （也就是 3 秒内必死，实际等同处决）—— 一旦没踩进圈就直接判死，太狠。
# 现在 0.025/0.6s × 3s = 约 12.5% 最大生命，只是"提醒你该进圈了"。
OUTER_TICK = 0.6                # 圈外帧伤判定间隔
OUTER_PCT = 0.025               # 每跳扣最大生命 2.5%
OUTER_DURATION = 3.0

# v2.9.41：每次刷圈至少保证 1 个绿色（安全/回血）圈 —— 否则灰圈全变红时
# 玩家在场上找不到任何可以站的安全区，只能硬吃伤害。
GREEN_GUARANTEED = 1

# v2.9.41：使徒处决圈与伪神领域圈之间的最小间隙（世界单位）。
# 处决圈落在领域圈里 = 玩家既要逃处决又要站在领域圈内，等于没有生路。
CIRCLE_CLEARANCE = 30.0

# v2.9.42：使徒绕着伪神的软/硬牵引半径（世界单位）
APOSTLE_ORBIT_R = 380.0
APOSTLE_SOFT_LEASH = 520.0
APOSTLE_HARD_LEASH = 760.0

COL_GRAY = (150, 150, 158)
COL_GREEN = (86, 214, 128)
COL_RED = (228, 58, 66)
COL_EXEC = (176, 26, 44)
COL_MELEE = (255, 176, 84)
COL_DASH = (255, 132, 60)
COL_DASH_EXEC = (168, 12, 34)


def _players(game):
    try:
        _out = [p for p in game.registered_players()
                if p is not None and getattr(p, 'alive', True)
                and not getattr(p, 'permanently_dead', False)]
    except Exception:
        return []
    # v2.19.2：伪神 / 使徒 也看不见草丛、折光、烟雾里的目标
    try:
        return [p for p in _out if not game._player_hidden(p)]
    except Exception:
        return _out


def _dist2(ax, ay, bx, by):
    return (ax - bx) ** 2 + (ay - by) ** 2


def _seg_point_dist(px, py, ax, ay, bx, by):
    """点到线段距离（冲刺走廊判定）。"""
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / float(dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + dx * t), py - (ay + dy * t))


def _push_out_of_circles(x, y, r, circles, clearance=CIRCLE_CLEARANCE, passes=3):
    """把半径 r、圆心 (x, y) 的圈推到不与 circles 里任何一个圈重叠的位置。

    v2.9.41：使徒处决圈不能落在伪神领域圈内 —— 否则玩家一边躲处决一边
    还得站在领域圈里，等于没有生路。反向同理（领域圈也不能盖住处决圈）。
    Returns: (x, y, ok)
    """
    _x, _y = float(x), float(y)
    for _ in range(max(1, passes)):
        _moved = False
        for c in circles or []:
            try:
                _cr = float(c.get("r", 0.0))
            except (TypeError, ValueError):
                continue
            _need = _cr + float(r) + float(clearance)
            _dx, _dy = _x - float(c["x"]), _y - float(c["y"])
            _d = math.hypot(_dx, _dy)
            if _d >= _need:
                continue
            if _d < 1e-3:
                _ang = random.uniform(0, math.pi * 2)
            else:
                _ang = math.atan2(_dy, _dx)
            _x = float(c["x"]) + math.cos(_ang) * _need
            _y = float(c["y"]) + math.sin(_ang) * _need
            _moved = True
        if not _moved:
            return _x, _y, True
    # 兜底复核：仍然重叠就当失败，调用方改期再试
    for c in circles or []:
        try:
            _need = float(c.get("r", 0.0)) + float(r) + float(clearance)
        except (TypeError, ValueError):
            continue
        if math.hypot(_x - float(c["x"]), _y - float(c["y"])) < _need - 0.5:
            return _x, _y, False
    return _x, _y, True


# ---------------------------------------------------------------- 生成
def spawn_falsegod_encounter(game, god):
    """伪神刷出后立刻在其周围铺 4 个使徒，并初始化管理器。"""
    from entities_pkg.enemy import Enemy
    # v2.22.11：按玩家要求，伪神血量取五位全 6 = 66666；使徒低一档取四位全 6 = 6666。
    # 难度系数可能在 Enemy 构造时放大表值，这里在生成后强制覆盖；复活比例也以各自 max_hp 为上限。
    _FG_GOD_HP = 66666
    _FG_AP_HP = 6666
    try:
        god.max_hp = _FG_GOD_HP
        god.hp = _FG_GOD_HP
    except Exception:
        pass
    apostles = []
    for i in range(APOSTLE_COUNT):
        ang = math.pi * 2 * i / APOSTLE_COUNT + random.uniform(-0.2, 0.2)
        d = random.uniform(520, 760)
        ax, ay = god.x + math.cos(ang) * d, god.y + math.sin(ang) * d
        try:
            ax, ay = game.world.clamp_position(ax, ay, 26)
        except Exception:
            pass
        a = Enemy(ax, ay, EnemyType.APOSTLE_FALSEGOD, 1, game.config.difficulty)
        try:
            a.max_hp = _FG_AP_HP
            a.hp = _FG_AP_HP
        except Exception:
            pass
        a.drops_vaccine = False
        # v2.9.43：使徒不投掷、不进通用 Boss AI
        a.can_throw = False
        a.damage = 0
        a.attack_range = 0
        a._atk = None
        a._atk_cd = random.uniform(1.6, 3.4)
        apostles.append(a)
        game.enemies.append(a)

    god.extra_damage_taken_mult = max(0.0, 1.0 - 0.25 * len(apostles))
    # v2.9.34：伪神/使徒进图鉴；首次遭遇解锁成就
    try:
        from codex import codex_unlock_manager
        for _nm in ("BOSS_FALSEGOD", "APOSTLE_FALSEGOD"):
            _cu = codex_unlock_manager.unlock_monster(_nm)
            if _cu and hasattr(game, "_codex_unlock_toast"):
                game._codex_unlock_toast(_cu, _nm)
        game.records.unlock_achievement("falsegod_witness")
    except Exception:
        pass
    # v2.9.37：伪神本体固定原地（速度归零 + 每帧回到出生点）；
    # 使徒保留正常移速。
    try:
        god.speed = 0.0
        god.spawn_x, god.spawn_y = float(god.x), float(god.y)
    except Exception:
        pass
    game.falsegod = {
        "god": god,
        "god_home": (float(god.x), float(god.y)),
        "apostles": apostles,
        "next_exec_t": 1.6,
        "cast_t": random.uniform(1.6, 3.0),
        "castling_t": GOD_CASTLING_CD + random.uniform(-1.0, 2.0),
        "circles": [],           # 伪神领域圈
        "zones": [],             # 使徒原地处决圈
        "fx": [],                # 王车易位/处决视觉
        "executions": [],        # 正在被处决的玩家
        "outer": {},             # id(player) -> 剩余帧伤时间
        "announced": False,
        "spawn_t": 0.0,
        "revive_timer": _apostle_revive_interval(game),  # 沉睡使徒复苏倒计时
    }
    # v2.9.43：伪神登场 = 终局 —— 冻结尸潮/刷怪/争分夺秒倒计时
    try:
        _hm = getattr(game, "horde_manager", None)
        if _hm is not None:
            _hm.falsegod_lock = True
    except Exception:
        pass
    try:
        game._falsegod_terminal = True
    except Exception:
        pass
    try:
        game.replay_event("boss", "伪神降临", god.x, god.y, 0, tag="falsegod")
        _speak(game, god.x, god.y, "spawn", lifetime=3.4)
        # v2.9.42：初次相遇的三句话（一辈子只播一次）
        if _lore_dim(game):
            from ui_pkg.fx import FloatingText
            for _i, (_gr, _cn) in enumerate(GOD_LORE_FIRST):
                game.floating_texts.append(FloatingText(
                    god.x, god.y - 170 - _i * 32, _gr, color=(240, 236, 255), lifetime=7.0))
                game.floating_texts.append(FloatingText(
                    god.x, god.y - 144 - _i * 32, _cn, color=(198, 190, 216), lifetime=7.0))
        # 终局提示（不影响 HUD 倒计时，只是气氛）
        from ui_pkg.fx import FloatingText
        game.floating_texts.append(FloatingText(
            god.x, god.y + 60, "尸潮止息 · 时辰不再流逝", color=(210, 200, 225), lifetime=5.0))
    except Exception:
        pass
    return game.falsegod


def summon_falsegod(game, x=None, y=None):
    """v2.9.34：开发者测试入口——立即在玩家附近召唤伪神+4使徒（替换旧遭遇）。"""
    from entities_pkg.enemy import Enemy
    if getattr(game, 'falsegod', None):
        return None
    p = getattr(game, 'player', None)
    if x is None or y is None:
        if p is None:
            return None
        x, y = p.x + 760, p.y + 120
    # v2.19.3：伪神登场点过地形校验，避免本体卡在墙里
    try:
        x, y = game.safe_spawn_point(x, y, size=48.0, tries=4)
    except Exception:
        try:
            x, y = game.world.clamp_position(x, y, 40)
        except Exception:
            pass
    god = Enemy(x, y, EnemyType.BOSS_FALSEGOD, 1, game.config.difficulty)
    game.enemies.append(god)
    return spawn_falsegod_encounter(game, god)


def _despawn_apostles(game, st):
    """v2.22.10：伪神被击败 / 清场时，把所有使徒（含沉睡中、hp=0 但仍在
    game.enemies 里的残留）彻底移除。

    旧版只把 a.alive=False：沉睡使徒带 _death_processed=True 且仍留在
    game.enemies，而 game.falsegod 已被清空，复苏/清理逻辑不再运行，于是
    使徒成为永远站在场上的"幽灵"。这里直接从敌人列表摘除，不触发死亡掉落、
    击杀成就或复苏。
    """
    if not isinstance(st, dict):
        return
    aps = list(st.get("apostles") or [])
    enemies = getattr(game, "enemies", None)
    for a in aps:
        if a is None:
            continue
        try:
            a.apostle_sleeping = False
            a._death_processed = True
            a.alive = False
            a._atk = None
            try:
                a.skill_windup = 0.0
            except Exception:
                pass
            if enemies is not None:
                try:
                    enemies.remove(a)
                except ValueError:
                    pass
        except Exception:
            pass
    st["apostles"] = []


def clear_falsegod(game):
    game.falsegod = None


def clear_falsegod_scene(game, resume_horde=True):
    """v2.9.44：开发者「清空敌人」时同步抹掉伪神的一切残留。

    旧版只 `self.enemies.clear()` —— 伪神本体与使徒虽然从敌人列表里消失，
    `game.falsegod` 字典还在，`update_falsegod` 每帧继续跑，于是**范围圈、
    虚线、处决演出全部留在场上**，而且刷怪/倒计时还锁着。现在一起清。
    """
    st = getattr(game, 'falsegod', None)
    if st:
        for _c in (st.get('circles') or []):
            _c['dead'] = True
        for _z in (st.get('zones') or []):
            _z['dead'] = True
        st['circles'] = []
        st['zones'] = []
        st['fx'] = []
        st['executions'] = []
        st['outer'] = {}
        _despawn_apostles(game, st)
        try:
            _g = st.get('god')
            if _g is not None:
                _g.alive = False
        except Exception:
            pass
    clear_falsegod(game)
    try:
        game.falsegod_executed = False
        game.falsegod_exec_reason = None
    except Exception:
        pass
    try:
        game._falsegod_terminal = False
    except Exception:
        pass
    try:
        _hm = getattr(game, "horde_manager", None)
        if _hm is not None:
            if resume_horde:
                _hm.falsegod_lock = False
            # 伪神已经被"清掉"，不该再排队重来
            _hm.falsegod_spawned = True
    except Exception:
        pass


def _release_terminal(game):
    """伪神死亡后解除终局锁定（无尽/争分夺秒要继续打下去的）。"""
    try:
        _hm = getattr(game, "horde_manager", None)
        if _hm is not None:
            _hm.falsegod_lock = False
    except Exception:
        pass
    try:
        game._falsegod_terminal = False
    except Exception:
        pass


def _on_falsegod_slain(game):
    """v2.9.43：击败伪神的收尾（各模式不同奖励）。"""
    from config import GameMode
    _mode = getattr(getattr(game, "config", None), "game_mode", None)
    try:
        # v2.22.13：旧代码误写为不存在的 "falsegod_slain"，导致即时解锁无效
        # （结算 _check_achievements 仍会解锁正确的 falsegod_slayer）。
        if hasattr(game, "_unlock_achievement"):
            game._unlock_achievement("falsegod_slayer")
        else:
            game.records.unlock_achievement("falsegod_slayer")
    except Exception:
        pass
    _release_terminal(game)
    try:
        from ui_pkg.fx import FloatingText
        _p = getattr(game, "player", None)
        _x = _p.x if _p is not None else 0.0
        _y = (_p.y - 70) if _p is not None else 0.0
        game.floating_texts.append(FloatingText(
            _x, _y, GOD_TONGUE["death"][0], color=(238, 232, 255), lifetime=3.2))
        game.floating_texts.append(FloatingText(
            _x, _y + 24, GOD_TONGUE["death"][1], color=(196, 186, 214), lifetime=3.2))
    except Exception:
        pass
    if _mode == GameMode.TIMED:
        # 争分夺秒：上限 +2 分钟，并立即把死亡倒计时拉满
        try:
            _hm = game.horde_manager
            _hm.race_max_time = float(getattr(_hm, "race_max_time", 300.0)) + 120.0
            _hm.race_time_left = float(_hm.race_max_time)
            _m = int(_hm.race_max_time // 60)
            _s = int(_hm.race_max_time % 60)
            from ui_pkg.fx import FloatingText
            _p = getattr(game, "player", None)
            game.floating_texts.append(FloatingText(
                (_p.x if _p else 0), (_p.y - 110 if _p else -110),
                f"伪神已陨 · 时限增至 {_m:02d}:{_s:02d}", color=(255, 214, 120), lifetime=3.0))
        except Exception:
            pass
    elif _mode == GameMode.STORY:
        # 故事：伪神是本图终点 —— 只有击败它这一章才结束
        try:
            game._advance_to_next_map()
        except Exception:
            pass


# ---------------------------------------------------------------- 更新
def update_falsegod(game, dt):
    st = getattr(game, 'falsegod', None)
    if not st:
        return
    god = st.get("god")
    if god is None or not getattr(god, 'alive', False):
        # 伪神被击败：清场，留下胜利提示
        try:
            for c in st.get("circles", []):
                c['dead'] = True
            for z in st.get("zones", []):
                z['dead'] = True
            # v2.22.10：伪神死亡后使徒（含沉睡残留）必须一并消失，
            # 否则 falsegod 清空后再无复苏/清理逻辑，使徒永久残留。
            _despawn_apostles(game, st)
        except Exception:
            pass
        clear_falsegod(game)
        _on_falsegod_slain(game)
        return
    st["spawn_t"] = float(st.get("spawn_t", 0.0)) + dt

    players = _players(game)
    # v2.22.7-internal5：沉睡使徒仍保留在 st["apostles"] 中等待复苏，
    # 不能再按 alive 过滤丢弃；只有「活跃（未沉睡）」使徒参与跟随/攻击/抗性。
    all_apostles = [a for a in st.get("apostles", []) if a is not None]
    st["apostles"] = all_apostles
    apostles = [a for a in all_apostles
                if getattr(a, 'alive', False) and not getattr(a, 'apostle_sleeping', False)]
    # 沉睡使徒的复苏计时（先于行动更新，本帧复苏的使徒可立即行动）
    _update_apostle_revive(game, st, all_apostles, dt)
    # 抗性随「仍在场活跃」的使徒数量实时刷新（沉睡 = 暂时失去庇护）
    god.extra_damage_taken_mult = max(0.0, 1.0 - 0.25 * len(apostles))

    if not st.get("announced"):
        st["announced"] = True

    _update_players_execution(game, st, dt)
    _update_apostle_follow(game, st, god, apostles, players, dt)
    _update_apostle_attacks(game, st, apostles, players, dt)
    _update_apostle_zones(game, st, apostles, players, dt)
    _update_castling(game, st, god, apostles, dt)
    _update_god_circles(game, st, god, apostles, players, dt)
    _update_outer_damage(game, st, players, dt)
    _update_fx(st, dt)
    # v2.9.37/38：伪神不做自主移动，也不被击退带走；但「王车易位」是
    # 允许的位移技能。本帧若发生过易位，就把新位置登记为锚点，否则拉回锚点。
    if st.get("god_moved_by_skill"):
        st["god_home"] = (float(god.x), float(god.y))
        st["god_moved_by_skill"] = False
    else:
        _home = st.get("god_home")
        if _home is not None:
            try:
                god.x, god.y = float(_home[0]), float(_home[1])
            except Exception:
                pass


def _update_apostle_follow(game, st, god, apostles, *args):
    """兼容旧调用 `(g, st, god, apostles, dt)` 与新调用 `(..., players, dt)`。"""
    players, dt = None, 0.016
    if len(args) == 1:
        dt = float(args[0] or 0.016)
    elif len(args) >= 2:
        players, dt = args[0], float(args[1] or 0.016)
    if players is None:
        players = _players(game)
    """v2.9.42/43：使徒必须围着伪神转，不能自己跑去追玩家。

    - 使徒在轨道角上缓慢自转（视觉上有"环绕感"）
    - 会朝最近的玩家压过去（否则打不到人），但被软/硬牵引半径拴住：
      离开伪神太远就按比例拉回；超过硬牵引直接拉回轨道环。
    - 正在读条（普攻前摇/冲刺前摇）时定身不动。
    """
    if not apostles:
        return
    _gx, _gy = float(god.x), float(god.y)
    for _i, a in enumerate(apostles):
        try:
            _ang = getattr(a, "_orbit_ang", None)
            if _ang is None:
                _ang = math.pi * 2 * _i / max(1, len(apostles)) + random.uniform(-0.15, 0.15)
            _ang += (0.22 if _i % 2 == 0 else -0.22) * dt
            a._orbit_ang = _ang

            _atk = getattr(a, "_atk", None)
            _rooted = bool(_atk) and _atk.get("phase") in ("wind",)
            if not _rooted and players:
                # 朝最近玩家移动（速度略低于普通冲刺型僵尸，给玩家反应空间）
                _tp = min(players, key=lambda p: _dist2(p.x, p.y, a.x, a.y))
                _dx, _dy = float(_tp.x) - float(a.x), float(_tp.y) - float(a.y)
                _dd = math.hypot(_dx, _dy)
                if _dd > 96.0:
                    _sp = float(getattr(a, "speed", 2.9) or 2.9) * 1.55 * dt
                    _nx = float(a.x) + _dx / _dd * _sp
                    _ny = float(a.y) + _dy / _dd * _sp
                    try:
                        _nx, _ny = game.world.clamp_position(_nx, _ny, 22)
                    except Exception:
                        pass
                    a.x, a.y = float(_nx), float(_ny)

            _dx, _dy = float(a.x) - _gx, float(a.y) - _gy
            _d = math.hypot(_dx, _dy)
            if _d <= APOSTLE_SOFT_LEASH:
                continue
            _rr = APOSTLE_ORBIT_R
            _tx, _ty = _gx + math.cos(_ang) * _rr, _gy + math.sin(_ang) * _rr
            if _d >= APOSTLE_HARD_LEASH:
                _nx, _ny = _tx, _ty
            else:
                _k = (_d - APOSTLE_SOFT_LEASH) / max(1.0, APOSTLE_HARD_LEASH - APOSTLE_SOFT_LEASH)
                _k = min(1.0, max(0.0, _k)) * min(1.0, 3.2 * dt)
                _nx = float(a.x) + (_tx - float(a.x)) * _k
                _ny = float(a.y) + (_ty - float(a.y)) * _k
            try:
                _nx, _ny = game.world.clamp_position(_nx, _ny, 24)
            except Exception:
                pass
            a.x, a.y = float(_nx), float(_ny)
        except Exception:
            continue


def _corridor_hits_circles(sx, sy, ang, ln, wid, circles, clearance=CIRCLE_CLEARANCE):
    """冲刺走廊（长方形）是否压在伪神领域圈上。

    v2.9.44：**伪神圈内不允许出现使徒的技能攻击**（普攻除外）。
    旧版使徒会在领域圈里划一道冲刺走廊 —— 玩家站在伪神圈里躲技能，
    结果被走廊正面撞上，等于"两个机制互相打脸"。
    """
    if not circles:
        return False
    _ex = float(sx) + math.cos(ang) * float(ln)
    _ey = float(sy) + math.sin(ang) * float(ln)
    for c in circles:
        try:
            _r = float(c.get("r", 0.0))
            _pad = _r + float(wid) * 0.5 + float(clearance)
            if _seg_point_dist(float(c["x"]), float(c["y"]), sx, sy, _ex, _ey) <= _pad:
                return True
        except Exception:
            continue
    return False


def _circle_hits_corridors(cx, cy, r, apostles, clearance=CIRCLE_CLEARANCE):
    """反向：领域圈是否压在某个**已经在读条**的冲刺走廊上。"""
    for a in apostles or []:
        _atk = getattr(a, "_atk", None)
        if not _atk or _atk.get("kind") not in ("dash", "dash_exec"):
            continue
        _sx = float(_atk.get("sx", getattr(a, "x", 0.0)))
        _sy = float(_atk.get("sy", getattr(a, "y", 0.0)))
        _ln = float(_atk.get("len", AP_DASH_LEN))
        _wid = float(_atk.get("wid", AP_DASH_WID))
        _ang = float(_atk.get("ang", 0.0))
        _ex = _sx + math.cos(_ang) * _ln
        _ey = _sy + math.sin(_ang) * _ln
        if _seg_point_dist(float(cx), float(cy), _sx, _sy, _ex, _ey) <= \
                float(r) + _wid * 0.5 + float(clearance):
            return True
    return False


def _pick_attack(a, players, circles=None):
    """按距离/概率选一种攻击；返回 (kind, target)。

    v2.9.44：冲刺类攻击（普通冲刺 / 冲刺处决）的走廊**不得压住伪神领域圈**；
    压住就换成别的目标或改用普攻（普攻允许与领域圈重叠）。
    """
    if not players:
        return None, None
    _cands = sorted(players, key=lambda p: _dist2(p.x, p.y, a.x, a.y))
    _tp = _cands[0]
    _d = math.hypot(float(_tp.x) - float(a.x), float(_tp.y) - float(a.y))
    if _d <= AP_MELEE_R * 0.9:
        return "melee", _tp
    _r = random.random()
    _want_exec = (_d <= AP_EXEC_DASH_LEN * 0.85 and _r < 0.14)
    _want_dash = (_d <= AP_DASH_LEN * 0.9 and _r < 0.44)
    if _want_exec or _want_dash:
        for _p in _cands:
            _pd = math.hypot(float(_p.x) - float(a.x), float(_p.y) - float(a.y))
            _ang = math.atan2(float(_p.y) - float(a.y), float(_p.x) - float(a.x))
            if _want_exec and _pd <= AP_EXEC_DASH_LEN * 0.9:
                if not _corridor_hits_circles(a.x, a.y, _ang, AP_EXEC_DASH_LEN,
                                              AP_EXEC_DASH_WID, circles):
                    return "dash_exec", _p
            if _pd <= AP_DASH_LEN * 0.9:
                if not _corridor_hits_circles(a.x, a.y, _ang, AP_DASH_LEN,
                                              AP_DASH_WID, circles):
                    return "dash", _p
        # 走廊全被领域圈挡住 → 退回普攻（普攻不受限制）
        _near = [p for p in _cands
                 if math.hypot(float(p.x) - float(a.x), float(p.y) - float(a.y))
                 <= AP_MELEE_R * 0.95]
        if _near:
            return "melee", _near[0]
        return None, None
    if _d <= 620.0:
        return "melee", _tp
    # 远距离只能靠冲刺：同样要避开领域圈，否则这次不攻击
    _ang = math.atan2(float(_tp.y) - float(a.y), float(_tp.x) - float(a.x))
    if not _corridor_hits_circles(a.x, a.y, _ang, AP_DASH_LEN, AP_DASH_WID, circles):
        return "dash", _tp
    return None, None


def _update_apostle_attacks(game, st, apostles, players, dt):
    """v2.9.43：使徒专属攻击状态机（普攻 / 冲刺 / 冲刺处决）。

    原地处决走 _update_apostle_zones（老版本的圈）。四种攻击互斥：
    一个使徒同一时间只会有一个 _atk。
    """
    if not apostles:
        return
    _active = [a for a in apostles if getattr(a, "_atk", None)]
    for a in apostles:
        _atk = getattr(a, "_atk", None)
        if not _atk:
            a._atk_cd = float(getattr(a, "_atk_cd", random.uniform(2.0, 4.0))) - dt
            if a._atk_cd > 0:
                continue
            if len(_active) >= AP_MAX_CONCURRENT:
                a._atk_cd = 0.35
                continue
            _kind, _tp = _pick_attack(a, players, st.get("circles", []))
            if _kind is None or _tp is None:
                a._atk_cd = 0.5
                continue
            _ang = math.atan2(float(_tp.y) - float(a.y), float(_tp.x) - float(a.x))
            if _kind == "melee":
                _w = {"phase": "wind", "kind": "melee", "t": 0.0,
                      "dur": AP_MELEE_WIND, "ang": _ang,
                      "r": AP_MELEE_R, "hit": False}
            elif _kind == "dash_exec":
                _w = {"phase": "wind", "kind": "dash_exec", "t": 0.0,
                      "dur": AP_EXEC_DASH_WIND, "ang": _ang,
                      "len": AP_EXEC_DASH_LEN, "wid": AP_EXEC_DASH_WID,
                      "sx": float(a.x), "sy": float(a.y), "hit": False}
            else:
                _w = {"phase": "wind", "kind": "dash", "t": 0.0,
                      "dur": AP_DASH_WIND, "ang": _ang,
                      "len": AP_DASH_LEN, "wid": AP_DASH_WID,
                      "sx": float(a.x), "sy": float(a.y), "hit": False}
            a._atk = _w
            a._atk_cd = random.uniform(AP_ATK_CD_MIN, AP_ATK_CD_MAX)
            try:
                game.replay_event("boss_skill", f"使徒-{_kind}", a.x, a.y, 0,
                                  tag="apostle")
            except Exception:
                pass
            continue

        # 推进
        _atk["t"] = float(_atk.get("t", 0.0)) + dt
        _kind = _atk.get("kind")
        if _atk.get("phase") == "wind":
            if _atk["t"] < _atk.get("dur", 1.0):
                continue
            # 前摇结束 → 进入命中/冲刺阶段
            if _kind == "melee":
                _atk["phase"] = "hit"
                _atk["t"] = 0.0
                _hit_melee(game, a, _atk, players)
            else:
                _atk["phase"] = "go"
                _atk["t"] = 0.0
                _atk["sx"], _atk["sy"] = float(a.x), float(a.y)
                _atk["ex"] = float(a.x) + math.cos(_atk["ang"]) * _atk["len"]
                _atk["ey"] = float(a.y) + math.sin(_atk["ang"]) * _atk["len"]
        elif _atk.get("phase") == "hit":
            # 宽幅普攻的命中窗（0.22s，扫过一圈）
            if _atk["t"] >= 0.22:
                a._atk = None
        elif _atk.get("phase") == "go":
            _go_dur = AP_EXEC_DASH_GO if _kind == "dash_exec" else AP_DASH_GO
            _k = min(1.0, _atk["t"] / max(0.01, _go_dur))
            # 沿走廊推进（用插值，避免高速穿模）
            a.x = float(_atk["sx"]) + (float(_atk["ex"]) - float(_atk["sx"])) * _k
            a.y = float(_atk["sy"]) + (float(_atk["ey"]) - float(_atk["sy"])) * _k
            try:
                a.x, a.y = game.world.clamp_position(a.x, a.y, 24)
            except Exception:
                pass
            if not _atk.get("hit"):
                _hit_corridor(game, st, a, _atk, players)
            if _k >= 1.0:
                a._atk = None


def _hit_melee(game, a, atk, players):
    _r = float(atk.get("r", AP_MELEE_R))
    for p in players:
        if _dist2(p.x, p.y, a.x, a.y) <= (_r + 12) ** 2:
            try:
                p.take_damage(AP_MELEE_DMG, damage_type="skill", attacker=a,
                              attack_x=a.x, attack_y=a.y)
                game.floating_texts.append(_float(p.x, p.y - 44, "使徒·横扫", COL_MELEE))
            except Exception:
                pass


def _hit_corridor(game, st, a, atk, players):
    """冲刺命中：走廊（长方形）内的玩家。冲刺处决 = 直接处决。"""
    _wid = float(atk.get("wid", AP_DASH_WID)) * 0.5
    _sx, _sy = float(atk.get("sx", a.x)), float(atk.get("sy", a.y))
    _ex, _ey = float(atk.get("ex", a.x)), float(atk.get("ey", a.y))
    _kind = atk.get("kind")
    for p in players:
        if _seg_point_dist(float(p.x), float(p.y), _sx, _sy, _ex, _ey) > _wid + 14:
            continue
        atk["hit"] = True
        if _kind == "dash_exec":
            begin_execution(game, st, p, "使徒-冲刺处决")
        else:
            try:
                p.take_damage(AP_DASH_DMG, damage_type="skill", attacker=a,
                              attack_x=a.x, attack_y=a.y)
                game.floating_texts.append(_float(p.x, p.y - 44, "使徒·冲撞", COL_DASH))
            except Exception:
                pass
        break


def _update_castling(game, st, god, apostles, dt):
    st["castling_t"] -= dt
    if st["castling_t"] > 0:
        return
    st["castling_t"] = GOD_CASTLING_CD + random.uniform(-2.5, 3.5)
    if not apostles:
        # v2.9.38：王车易位是伪神唯一允许的位移；没有使徒时改为短距离空间撕裂。
        ang = random.uniform(0, math.pi * 2)
        nx, ny = god.x + math.cos(ang) * 520, god.y + math.sin(ang) * 520
        try:
            nx, ny = game.world.clamp_position(nx, ny, 40)
        except Exception:
            pass
        st["fx"].append({"kind": "rift", "x": god.x, "y": god.y, "t": 0.0})
        god.x, god.y = nx, ny
        st["god_moved_by_skill"] = True
        st["fx"].append({"kind": "rift", "x": nx, "y": ny, "t": 0.0})
        return
    # 王车易位：伪神 ↔ 随机使徒
    a = random.choice(apostles)
    gx, gy = god.x, god.y
    st["fx"].append({"kind": "castling", "x": gx, "y": gy, "t": 0.0})
    god.x, god.y = a.x, a.y
    a.x, a.y = gx, gy
    st["god_moved_by_skill"] = True
    st["fx"].append({"kind": "castling", "x": god.x, "y": god.y, "t": 0.0})
    try:
        game.replay_event("boss", "王车易位", god.x, god.y, 0, tag="castling")
        _speak(game, god.x, god.y, "castling")
    except Exception:
        pass


def _update_apostle_zones(game, st, apostles, players, dt):
    """v2.9.37/43：使徒「原地处决」读条。

    这是**法术**型处决：圈直接落在目标玩家脚下（原地），读条结束仍在圈内
    即被抹除 —— 中了之后不会"追着你跑"，但没跑出去就躲不掉。
    全局同时只允许 1 个读条（+ 2.2 秒间隔），避免四圈齐压。
    """
    zones = [z for z in st.get("zones", []) if getattr(z.get('e'), 'alive', False)]
    st["zones"] = zones
    if not players:
        return
    # 所有使徒的个体冷却都照常推进（不因为没轮到就停止恢复）
    for a in apostles:
        a._exe_cd = float(getattr(a, '_exe_cd', random.uniform(2.0, 5.0)))
        a._exe_cd -= dt
    st["next_exec_t"] = max(0.0, float(st.get("next_exec_t", 0.0)) - dt)

    # 场上已有读条：锁定，不再开第二个
    if not zones and st["next_exec_t"] <= 0.0:
        _ready = [a for a in apostles
                  if float(getattr(a, '_exe_cd', 0.0)) <= 0.0
                  and not getattr(a, "_atk", None)]
        if _ready:
            # 选离目标玩家最近的使徒，避免"远处使徒隔空处决"的突兀感
            def _near_player(a):
                return min(_dist2(a.x, a.y, p.x, p.y) for p in players)
            a = min(_ready, key=_near_player)
            tg = min(players, key=lambda p: _dist2(p.x, p.y, a.x, a.y))
            # v2.9.41：处决圈禁止与伪神领域圈重叠。先尝试把圈心沿
            # 「领域圈心 → 玩家」方向推到圈外；推不开（被多个圈夹住）
            # 就放弃这次读条，0.7 秒后再找机会，避免出现"无解合圈"。
            _zx, _zy, _ok = _push_out_of_circles(tg.x, tg.y, APOSTLE_ZONE_R,
                                                 st.get("circles", []))
            if not _ok:
                st["next_exec_t"] = 0.7
                a._exe_cd = min(float(getattr(a, '_exe_cd', 0.0)), 1.2)
            else:
                a._exe_cd = APOSTLE_ZONE_CD
                zones.append({
                    "e": a, "x": float(_zx), "y": float(_zy), "r": APOSTLE_ZONE_R,
                    "t": 0.0,
                    "warn": random.uniform(APOSTLE_WARN_MIN, APOSTLE_WARN_MAX),
                    "junk": "", "junk_t": 0.0,
                    "vx": random.uniform(-14, 14), "vy": random.uniform(-14, 14),
                })
                try:
                    game.replay_event("boss", "使徒-原地处决", _zx, _zy, 0, tag="apostle")
                    _speak(game, a.x, a.y, "execution", dy=40, lifetime=1.4)
                except Exception:
                    pass

    for z in list(zones):
        z["t"] += dt
        z["x"] += z["vx"] * dt
        z["y"] += z["vy"] * dt
        # v2.9.41：处决圈漂移时同样不许漂进领域圈
        _z2x, _z2y, _z2ok = _push_out_of_circles(z["x"], z["y"], z["r"],
                                                 st.get("circles", []), passes=2)
        if _z2ok:
            z["x"], z["y"] = _z2x, _z2y
        else:
            z["vx"] = -float(z.get("vx", 0.0))
            z["vy"] = -float(z.get("vy", 0.0))
        if z["t"] >= z["warn"]:
            _resolve_apostle_zone(game, st, z, players)
            try:
                zones.remove(z)
            except ValueError:
                pass
            # 一次处决结束后给玩家 2.2 秒喘息，再轮到下一位使徒
            st["next_exec_t"] = 2.2


def _resolve_apostle_zone(game, st, z, players):
    for p in players:
        if _dist2(p.x, p.y, z["x"], z["y"]) <= (z["r"] + 14) ** 2:
            begin_execution(game, st, p, "使徒-原地处决")


def _update_god_circles(game, st, god, apostles, players, dt):
    st["cast_t"] = max(0.0, st["cast_t"] - dt)
    circles = st.get("circles", [])
    # 漂移 + 变色 + 结算
    for c in list(circles):
        c["t"] += dt
        c["x"] += c.get("vx", 0) * dt
        c["y"] += c.get("vy", 0) * dt
        c["junk_t"] = float(c.get("junk_t", 0.0)) + dt
        if c["junk_t"] >= 0.18:
            c["junk_t"] = 0.0
            c["junk"] = _junk(3)
        # v2.9.41：漂移过程中也要维持「领域圈不压处决圈」—— 4 秒漂移足够
        # 把一个圈推进处决圈里，之前的避让就白做了。
        _zx2, _zy2, _ok2 = _push_out_of_circles(c["x"], c["y"], c["r"],
                                                st.get("zones", []), passes=2)
        if _ok2:
            c["x"], c["y"] = _zx2, _zy2
        else:
            c["vx"] = -float(c.get("vx", 0.0))
            c["vy"] = -float(c.get("vy", 0.0))
        _gray = float(c.get("gray", GOD_GRAY_TIME))
        _life = float(c.get("life", GOD_CIRCLE_LIFE))
        if c.get("state") == "gray" and c["t"] >= _gray:
            # v2.9.41：颜色在刷圈时就已经定好（plan），这里只负责到点揭晓。
            c["state"] = c.get("plan") or ("green" if random.random() < 0.45 else "red")
            c["vx"] = random.uniform(-24, 24)
            c["vy"] = random.uniform(-24, 24)
        if c["t"] >= _life and not c.get("resolved"):
            c["resolved"] = True
            _resolve_god_circle(game, st, c, players, bool(apostles))
        if c["t"] >= _life + 0.6:
            c["dead"] = True
    st["circles"] = [c for c in circles if not c.get("dead")]

    if not players:
        st["cast_t"] = 0.0
        return
    if st["cast_t"] > 0:
        return
    st["cast_t"] = GOD_CAST_CD + random.uniform(-1.5, 2.5)
    # v2.9.37：最多 2 个领域圈，并让它们分居目标两侧，避免叠在一起变成
    # 「必死合圈」。单圈难度也同步下降。
    n = random.randint(1, 2)
    # v2.9.41：每次刷新**至少 1 个绿圈**（安全/回血），否则灰圈全变红时
    # 场上没有任何能站的地方。第 0 个固定绿，其余按概率绿/红。
    _plans = ["green"] * min(GREEN_GUARANTEED, n)
    while len(_plans) < n:
        _plans.append("green" if random.random() < 0.45 else "red")
    random.shuffle(_plans)
    _base = random.choice(players)
    _ang0 = random.uniform(0, math.pi * 2)
    # 绿圈离玩家更近（110~260），保证灰色阶段 2 秒内跑得进去；
    # 红圈可以远一点（180~430），是"逼你动起来"的威胁而不是送死。
    _zone_list = list(st.get("zones", []))
    for _i in range(n):
        _plan = _plans[_i]
        base = _base
        ang = _ang0 + (math.pi if (_i == 1 and n == 2) else 0.0)
        r = random.uniform(GOD_CIRCLE_R_MIN, GOD_CIRCLE_R_MAX)
        _placed = None
        for _try in range(6):
            if _plan == "green":
                off = random.uniform(110, 260)
            else:
                off = random.uniform(180, 430)
            _a = ang + (_try * math.pi / 3.0)
            x, y = base.x + math.cos(_a) * off, base.y + math.sin(_a) * off
            # v2.9.41：领域圈也不能盖住使徒处决圈（双向避让）
            _x, _y, _ok = _push_out_of_circles(x, y, r, _zone_list)
            # v2.9.44：也不许压住正在读条的冲刺走廊（否则圈内又出现技能攻击）
            if _ok and _circle_hits_corridors(_x, _y, r, apostles):
                _ok = False
            if _ok:
                _placed = (_x, _y)
                break
        if _placed is None:
            continue
        st["circles"].append({
            "x": _placed[0], "y": _placed[1], "r": r, "t": 0.0,
            "state": ("exec" if not apostles else "gray"),
            "plan": _plan,
            "life": random.uniform(GOD_CIRCLE_LIFE_MIN, GOD_CIRCLE_LIFE_MAX),
            "gray": random.uniform(GOD_GRAY_MIN, GOD_GRAY_MAX),
            "junk": _junk(3), "junk_t": 0.0,
            "vx": random.uniform(-18, 18), "vy": random.uniform(-18, 18),
            "exec": not apostles,
        })
    # 兜底：绿圈可能因为避让处决圈被整批跳过 —— 把刚刷出来的某个灰圈
    # 改成绿，保证"每次刷新必有绿圈"这条硬规则永远成立。
    if apostles and not any(c.get("plan") == "green" for c in st["circles"]):
        for c in st["circles"]:
            if not c.get("exec"):
                c["plan"] = "green"
                c["r"] = min(float(c["r"]), 240.0)
                break


def _resolve_god_circle(game, st, c, players, apostles_alive):
    inside = set()
    for p in players:
        if _dist2(p.x, p.y, c["x"], c["y"]) <= c["r"] ** 2:
            inside.add(id(p))
    if c.get("exec"):
        for p in players:
            if id(p) in inside:
                begin_execution(game, st, p, "伪神-处决领域")
        return
    if c.get("state") == "green":
        for p in players:
            if id(p) in inside:
                try:
                    p.hp = min(p.max_hp, p.hp + p.max_hp * 0.22)
                    game.floating_texts.append(_float(p.x, p.y - 40, "+22% 生命", COL_GREEN))
                except Exception:
                    pass
    else:
        for p in players:
            if id(p) in inside:
                try:
                    _god = st.get("god")
                    p.take_damage(p.max_hp * 0.34, damage_type="skill",
                                  attacker=_god,
                                  attack_x=getattr(_god, "x", None),
                                  attack_y=getattr(_god, "y", None))
                    game.floating_texts.append(_float(p.x, p.y - 40, "领域灼烧", COL_RED))
                except Exception:
                    pass
    # 结算时不在任何圈内 → 帧伤
    for p in players:
        if id(p) not in inside:
            st["outer"][id(p)] = OUTER_DURATION
            try:
                game.floating_texts.append(_float(p.x, p.y - 52, "你不在任何领域内", (255, 120, 120)))
            except Exception:
                pass


def _update_outer_damage(game, st, players, dt):
    outer = st.get("outer", {})
    for p in players:
        pid = id(p)
        t = outer.get(pid)
        if not t:
            continue
        t -= dt
        outer[pid] = t
        p._outer_tick = float(getattr(p, '_outer_tick', 0.0)) - dt
        if p._outer_tick <= 0:
            p._outer_tick = OUTER_TICK
            try:
                p.take_damage(p.max_hp * OUTER_PCT, damage_type="dot")
            except Exception:
                pass
        if t <= 0:
            outer.pop(pid, None)


# ---------------------------------------------------------------- 处决
def begin_execution(game, st, player, reason):
    if getattr(player, 'execution_locked', False):
        return
    # v2.10.6：涅槃残响（神性期间免疫处决）/ 满级能量镜面护盾（格挡一次处决）
    try:
        if game.nirvana_blocks_execution(player):
            return
        if game.mirror_try_block_execution(player):
            return
    except Exception:
        pass
    # v2.10.7：被动「涅槃残响」在**被处决的瞬间**也要能救一次。
    # 旧版只有死亡伤害经 take_damage 时才触发，处决走的是这里直接抹除，
    # 于是"直接被伪神处决"等于把每局一次的被动白送了。
    if _try_nirvana_on_execution(game, player, reason):
        return
    player.execution_locked = True
    player.execution_reason = reason
    st["executions"].append({"p": player, "t": 0.0, "reason": reason})
    try:
        game.replay_event("boss", reason, player.x, player.y, 0, tag="execute")
        game.floating_texts.append(_float(player.x, player.y - 60, "定数 命数已定", COL_EXEC))
    except Exception:
        pass


def _try_nirvana_on_execution(game, player, reason):
    """处决瞬间触发涅槃残响：返回 True 表示这次处决被回响顶掉。"""
    try:
        if player is None or not hasattr(player, "_try_nirvana_echo"):
            return False
        if not player._try_nirvana_echo():
            return False
    except Exception:
        return False
    try:
        player.execution_locked = False
        player.execution_reason = ""
    except Exception:
        pass
    try:
        from ui_pkg.fx import FloatingText
        game.floating_texts.append(FloatingText(
            player.x, player.y - 74, "祂的回响 · 命数不可定",
            color=(255, 226, 140), lifetime=2.8))
        game.replay_event("boss", f"{reason}（涅槃残响）", player.x, player.y, 0, tag="nirvana")
    except Exception:
        pass
    # 爆炸/震屏/闪光统一由 mix_mirror._update_nirvana_for 播（避免重复叠两层）
    return True


def _update_players_execution(game, st, dt):
    for ex in list(st["executions"]):
        ex["t"] += dt
        p = ex["p"]
        if ex["t"] >= 1.45:
            try:
                st["executions"].remove(ex)
            except ValueError:
                pass
            _kill_executed(game, st, p, ex["reason"])


def _same_team_survivor(game, p):
    """同阵营是否还有能继续打的队友（倒地的不算，AI 算）。"""
    try:
        _team = int(getattr(p, "team_id", 0) or 0)
        for _o in game.registered_players():
            if _o is None or _o is p:
                continue
            if int(getattr(_o, "team_id", 0) or 0) != _team:
                continue
            if getattr(_o, "permanently_dead", False):
                continue
            if getattr(_o, "alive", True) and not getattr(_o, "downed", False):
                return True
        return False
    except Exception:
        return False


def _kill_executed(game, st, p, reason):
    """处决结算。

    v2.9.44：**合作模式里队友被处决不该直接结束整局**。
    旧版无论几人，被处决一律 `permanently_dead=True` + `_begin_death_reaction()`，
    于是 P2 被抹除的瞬间整局就结算了 —— 但合作模式本来就该"倒地等救援"。
    现在：同阵营还有活人 → 处决只是把人打成**倒地**（走现有救援系统，
    计时 45 秒没人救才彻底死亡）；只有真的全灭（solo / PvP 1v1 最后一人）
    才进死亡结算。
    """
    # v2.10.6：读条期间获得免疫也要生效（否则读条最后一帧仍会被抹除）
    try:
        if game.nirvana_blocks_execution(p):
            p.execution_locked = False
            return
        if game.mirror_try_block_execution(p):
            p.execution_locked = False
            return
    except Exception:
        pass
    # v2.10.7：兜底——读条开始时没触发（那时没有可用被动），结算前又被点满，
    # 或者别的入口直接把 hp 清零，这里再给涅槃残响一次机会。
    if _try_nirvana_on_execution(game, p, reason):
        return
    _fx = {"kind": "execute_burst", "x": p.x, "y": p.y, "t": 0.0}
    try:
        p.execution_locked = False
        p.hp = 0
    except Exception:
        pass
    st.setdefault("fx", []).append(_fx)

    # v2.19.1：生前召唤的机动支援兵还在 → 处决也只是把人打成倒地，交给士兵去拖
    _su_alive = []
    try:
        _su_alive = game._friendly_support_of(p)
    except Exception:
        _su_alive = []
    if _same_team_survivor(game, p) or _su_alive:
        # → 倒地（可被队友/支援兵救起；45 秒无人救援才彻底死亡）
        try:
            p.alive = False
            p.downed = True
            p.downed_timer = 0.0
            p.rescue_progress = 0.0
            p.permanently_dead = False
            p.rescue_cd_hint = 0.0
            p._rescue_mate_last_hp = 0.0
            from ui_pkg.fx import FloatingText
            game.floating_texts.append(FloatingText(
                p.x, p.y - 46, "被伪神处决 · 倒地", color=(240, 90, 110), lifetime=2.4))
        except Exception:
            pass
        try:
            game.replay_event("boss", f"{reason}（倒地）", p.x, p.y, 0, tag="execute")
        except Exception:
            pass
        return

    # 全灭 / 单人流：维持原来的死亡结算
    try:
        p.alive = False
        p.permanently_dead = True
        p.downed = False
    except Exception:
        pass
    try:
        game.falsegod_executed = True
        game.falsegod_exec_reason = reason
        game.result_title = "你已被伪神处决"
        if hasattr(game, '_begin_death_reaction'):
            game._begin_death_reaction()
    except Exception:
        pass


# ---------------------------------------------------------------- 绘制
def _float(x, y, text, color):
    from ui_pkg.fx import FloatingText
    return FloatingText(x, y, text, color=color, lifetime=1.4)


def draw_falsegod(game, surface, player=None):
    """v2.9.43：**视口局部坐标**绘制（修复 P2 半屏完全不渲染伪神范围圈）。

    旧版走的是全屏口径的世界→屏幕换算 —— 它会把视口原点 ox（P2 是 640）
    一起加进坐标，而分屏时 surface 是 P2 的 subsurface（宽 640、本地原点 0），
    于是所有图形都被画到 surface 外面，同时 set_clip 还按全屏坐标裁一刀，
    结果 P2 屏幕上一个圈都看不到。现在统一用 view_params_for(player) 的
    cam_x/cam_y/scale 得到**局部**坐标，裁剪到 surface 自身范围。
    """
    st = getattr(game, 'falsegod', None)
    if not st:
        return
    _cam_x, _cam_y, _sc = game.view_params_for(player)
    _clip = surface.get_clip()

    def _s(wx, wy):
        return ((float(wx) - _cam_x) * _sc, (float(wy) - _cam_y) * _sc)

    try:
        surface.set_clip(surface.get_rect())
    except Exception:
        pass

    _sw, _sh = surface.get_width(), surface.get_height()
    # 没有使徒阵亡（4 个都在）→ 倒计时全部是乱码
    # v2.22.7-internal5：沉睡也算「倒下」，只要有使徒沉睡就解除乱码
    _all_ap = st.get("apostles", []) or []
    _active_ap = [a for a in _all_ap if not getattr(a, "apostle_sleeping", False)]
    _junk_mode = len(_active_ap) >= APOSTLE_COUNT

    god = st.get("god")

    # ---- 使徒攻击预警：宽幅普攻 / 冲刺走廊 / 冲刺处决走廊
    for a in st.get("apostles", []):
        _atk = getattr(a, "_atk", None)
        if not _atk:
            continue
        _kind = _atk.get("kind")
        if _kind == "melee":
            _pct = min(1.0, _atk.get("t", 0.0) / max(0.01, _atk.get("dur", 1.0))) \
                if _atk.get("phase") == "wind" else 1.0
            sx, sy = _s(a.x, a.y)
            rp = float(_atk.get("r", AP_MELEE_R)) * _sc
            _fill_circle(surface, COL_MELEE, sx, sy, rp * max(0.15, _pct), alpha=42)
            _ring(surface, COL_MELEE, sx, sy, rp)
            if _pct >= 1.0:
                _fill_circle(surface, (255, 230, 170), sx, sy, rp, alpha=70)
            _text(surface, "横扫", sx, sy - rp - 14, COL_MELEE, 13)
            continue
        # 走廊类：前摇阶段画预告矩形，冲刺阶段画残影
        _sx0, _sy0 = float(_atk.get("sx", a.x)), float(_atk.get("sy", a.y))
        _ang = float(_atk.get("ang", 0.0))
        _len = float(_atk.get("len", AP_DASH_LEN))
        _wid = float(_atk.get("wid", AP_DASH_WID))
        _col = COL_DASH_EXEC if _kind == "dash_exec" else COL_DASH
        _cx, _cy = math.cos(_ang), math.sin(_ang)
        _nx, _ny = -_cy, _cx
        # 走廊四角（世界坐标）
        _q = [(_sx0 + _nx * _wid / 2, _sy0 + _ny * _wid / 2),
              (_sx0 + _cx * _len + _nx * _wid / 2, _sy0 + _cy * _len + _ny * _wid / 2),
              (_sx0 + _cx * _len - _nx * _wid / 2, _sy0 + _cy * _len - _ny * _wid / 2),
              (_sx0 - _nx * _wid / 2, _sy0 - _ny * _wid / 2)]
        _pts = [_s(*p) for p in _q]
        if _atk.get("phase") == "wind":
            _pct = min(1.0, _atk.get("t", 0.0) / max(0.01, _atk.get("dur", 1.0)))
            _fill_poly(surface, _col, _pts, alpha=int(26 + 52 * _pct))
            _poly_line(surface, _col, _pts, 2)
            # 冲刺处决：内部再画箭头 + 处决纹，与普通冲刺区分
            if _kind == "dash_exec":
                _arrow_chevrons(surface, _sx0, _sy0, _ang, _len, _wid, _col, _s)
                _mx, _my = _s(_sx0 + _cx * _len * 0.5, _sy0 + _cy * _len * 0.5)
                _text(surface, (_junk(2) if _junk_mode else "处决"),
                      _mx, _my - 18, (255, 190, 190), 13)
            else:
                _mx, _my = _s(_sx0 + _cx * _len * 0.5, _sy0 + _cy * _len * 0.5)
                _text(surface, "冲刺", _mx, _my - 18, COL_DASH, 13)
        else:
            _fill_poly(surface, _col, _pts, alpha=70)
            _poly_line(surface, (255, 240, 220), _pts, 2)
            if _kind == "dash_exec":
                _arrow_chevrons(surface, _sx0, _sy0, _ang, _len, _wid, (255, 220, 220), _s)

    # ---- 使徒原地处决圈 + 虚线路径
    for z in st.get("zones", []):
        a = z.get("e")
        if a is None or not getattr(a, 'alive', False):
            continue
        _pct = min(1.0, z["t"] / max(0.01, z["warn"]))
        sx, sy = _s(z["x"], z["y"])
        rp = z["r"] * _sc
        col = COL_EXEC
        _draw_dashed_line(surface, _s(a.x, a.y), (sx, sy), col, 7, 2)
        _ring(surface, col, sx, sy, rp)
        _ring(surface, (255, 90, 90), sx, sy, rp * (1.0 - _pct))
        _arc(surface, (255, 210, 90), sx, sy, rp + 6,
             (random.random() if _junk_mode else _pct))
        if -60 <= sx <= _sw + 60 and -60 <= sy <= _sh + 60:
            _left = max(0.0, z['warn'] - z['t'])
            _label = _junk(3) if _junk_mode else f"{_left:.1f}"
            _text(surface, f"定数 {_label}", sx, sy - rp - 18, (255, 120, 120), 15)

    # ---- 伪神领域圈
    for c in st.get("circles", []):
        sx, sy = _s(c["x"], c["y"])
        rp = c["r"] * _sc
        if c.get("state") == "gray":
            col = COL_GRAY
        elif c.get("state") == "green":
            col = COL_GREEN
        else:
            col = COL_RED
        if c.get("exec") and c.get("state") != "gray":
            col = COL_EXEC
        _fill_circle(surface, col, sx, sy, rp, alpha=46)
        _ring(surface, col, sx, sy, rp)
        if not c.get("resolved"):
            _arc(surface, (240, 240, 240), sx, sy, rp + 5,
                 (random.random() if _junk_mode
                  else min(1.0, c["t"] / float(c.get("life", GOD_CIRCLE_LIFE)))))
            if _junk_mode and -40 <= sx <= _sw + 40 and -40 <= sy <= _sh + 40:
                _text(surface, c.get("junk") or _junk(3), sx, sy, (225, 225, 232), 14)

    # ---- 伪神本体：抗性护盾弧 + 光环
    if god is not None and getattr(god, 'alive', False):
        gx, gy = _s(god.x, god.y)
        gr = max(30, 58 * _sc)
        _all_n = len(st.get("apostles", []))
        n = len([a for a in (st.get("apostles", []) or [])
                 if not getattr(a, "apostle_sleeping", False)])
        if n > 0:
            for i in range(n):
                a0 = -math.pi / 2 + i * (math.pi * 2 / 4)
                _arc_seg(surface, (232, 226, 255), gx, gy, gr, a0, a0 + math.pi * 1.9 / 4)
        _sleep_n = max(0, _all_n - n)
        _hud = f"四柱 {n}/4（抗性 {int(25 * n)}%）"
        if _sleep_n > 0:
            _hud += f" · 沉睡{_sleep_n}"
        _text(surface, _hud, gx, gy - gr - 16, (226, 228, 244), 14)
        # 王车易位前兆
        if st.get("castling_t", 99) < 1.4:
            _ring(surface, (240, 240, 255), gx, gy, gr + 8)

    # ---- 处决演出（黑日吞噬）
    for ex in st.get("executions", []):
        p = ex["p"]
        px, py = _s(p.x, p.y)
        k = min(1.0, ex["t"] / 1.45)
        rr = int(90 * (0.3 + k) * max(1.0, _sc))
        try:
            _surf = pygame.Surface((rr * 2, rr * 2), pygame.SRCALPHA)
            pygame.draw.circle(_surf, (8, 4, 10, int(200 * k)), (rr, rr), rr)
            pygame.draw.circle(_surf, (150, 20, 40, int(160 * (1 - k))), (rr, rr),
                               max(2, int(rr * 0.8)), 3)
            surface.blit(_surf, (px - rr, py - rr))
        except Exception:
            pass
        _text(surface, "定数 处决", px, py - 70, (255, 220, 220), 20)

    # ---- 特效
    for fx in st.get("fx", []):
        t = fx.get("t", 0.0)
        sx, sy = _s(fx["x"], fx["y"])
        if fx["kind"] == "castling":
            k = min(1.0, t / 0.55)
            _ring(surface, (245, 245, 255), sx, sy, 20 + 150 * k)
            _ring(surface, (180, 190, 255), sx, sy, 10 + 90 * k)
        elif fx["kind"] == "rift":
            k = min(1.0, t / 0.6)
            _ring(surface, (210, 180, 255), sx, sy, 30 + 110 * k)
        elif fx["kind"] == "execute_burst":
            k = min(1.0, t / 0.9)
            _ring(surface, (190, 24, 48), sx, sy, 30 + 260 * k)
    try:
        surface.set_clip(_clip)
    except Exception:
        pass


def _update_fx(st, dt):
    for fx in st.get("fx", [])[:]:
        fx["t"] = fx.get("t", 0.0) + dt
        if fx["t"] > 1.0:
            try:
                st["fx"].remove(fx)
            except ValueError:
                pass


# ---------------------------------------------------------------- 绘制小工具
def _ring(surface, col, x, y, r, w=3):
    if r < 2:
        return
    try:
        pygame.draw.circle(surface, col, (int(x), int(y)), int(r), w)
    except Exception:
        pass


def _arc(surface, col, x, y, r, pct):
    if r < 3:
        return
    try:
        rect = pygame.Rect(int(x - r), int(y - r), int(r * 2), int(r * 2))
        pygame.draw.arc(surface, col, rect, -math.pi / 2,
                        -math.pi / 2 + math.pi * 2 * max(0.0, min(1.0, pct)), 3)
    except Exception:
        pass


def _arc_seg(surface, col, x, y, r, a0, a1):
    try:
        rect = pygame.Rect(int(x - r), int(y - r), int(r * 2), int(r * 2))
        pygame.draw.arc(surface, col, rect, a0, a1, 4)
    except Exception:
        pass


def _fill_circle(surface, col, x, y, r, alpha=45):
    if r < 2:
        return
    try:
        _s = pygame.Surface((int(r * 2) + 2, int(r * 2) + 2), pygame.SRCALPHA)
        pygame.draw.circle(_s, (col[0], col[1], col[2], alpha),
                           (int(r) + 1, int(r) + 1), int(r))
        surface.blit(_s, (int(x - r) - 1, int(y - r) - 1))
    except Exception:
        pass


def _fill_poly(surface, col, pts, alpha=60):
    """半透明多边形（冲刺走廊）。"""
    try:
        _xs = [p[0] for p in pts]
        _ys = [p[1] for p in pts]
        _x0, _y0 = int(min(_xs)) - 2, int(min(_ys)) - 2
        _w = int(max(_xs) - min(_xs)) + 5
        _h = int(max(_ys) - min(_ys)) + 5
        if _w <= 1 or _h <= 1:
            return
        _s = pygame.Surface((_w, _h), pygame.SRCALPHA)
        pygame.draw.polygon(_s, (col[0], col[1], col[2], alpha),
                            [(p[0] - _x0, p[1] - _y0) for p in pts])
        surface.blit(_s, (_x0, _y0))
    except Exception:
        pass


def _poly_line(surface, col, pts, w=2):
    """只描边不填充（走廊边框）。"""
    try:
        _pp = [(int(p[0]), int(p[1])) for p in pts]
        pygame.draw.polygon(surface, col, _pp, max(1, int(w)))
    except Exception:
        pass


def _arrow_chevrons(surface, sx0, sy0, ang, ln, wid, col, _s):
    """冲刺走廊内部的箭头纹（冲刺处决专用，和普通冲刺一眼分得开）。"""
    try:
        _cx, _cy = math.cos(ang), math.sin(ang)
        _nx, _ny = -_cy, _cx
        for _i in range(4):
            _t = (_i + 1) / 5.0 * ln
            _bx = sx0 + _cx * _t
            _by = sy0 + _cy * _t
            _half = wid * 0.34
            _tip = _s(_bx + _cx * 30.0, _by + _cy * 30.0)
            _l = _s(_bx - _cx * 10.0 + _nx * _half, _by - _cy * 10.0 + _ny * _half)
            _r = _s(_bx - _cx * 10.0 - _nx * _half, _by - _cy * 10.0 - _ny * _half)
            pygame.draw.line(surface, col, (int(_l[0]), int(_l[1])),
                             (int(_tip[0]), int(_tip[1])), 2)
            pygame.draw.line(surface, col, (int(_r[0]), int(_r[1])),
                             (int(_tip[0]), int(_tip[1])), 2)
    except Exception:
        pass


def _draw_dashed_line(surface, a, b, col, dash=8, gap=5):
    try:
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy)
        if ln < 1:
            return
        ux, uy = dx / ln, dy / ln
        t = 0.0
        while t < ln:
            e = min(ln, t + dash)
            pygame.draw.line(surface, col, (int(ax + ux * t), int(ay + uy * t)),
                             (int(ax + ux * e), int(ay + uy * e)), 2)
            t += dash + gap
    except Exception:
        pass


_FONT_CACHE = {}


def _font(size):
    """v2.9.41：伪神所有文字改用游戏内置中文字体。

    旧版用 `pygame.font.Font(None, ...)` —— 那是 pygame 自带的西文字体
    （freesansbold），**没有汉字字形**，中文全部渲染成"豆腐块"乱码框。
    现在优先走 FontManager（assets/fonts/custom.ttf，含完整中文）。
    """
    _key = int(size)
    _f = _FONT_CACHE.get(_key)
    if _f is not None:
        return _f
    _f = None
    try:
        from ui_pkg.base import FontManager
        _f = FontManager.get(max(10, int(size * 1.6)))
    except Exception:
        _f = None
    if _f is None:
        try:
            _f = pygame.font.Font(None, max(10, int(size * 2)))
        except Exception:
            _f = None
    _FONT_CACHE[_key] = _f
    return _f


def _text(surface, text, x, y, col, size):
    try:
        f = _font(size)
        if f is None:
            return
        surf = f.render(str(text), True, col)
        rect = surf.get_rect(center=(int(x), int(y)))
        surface.blit(surf, rect)
    except Exception:
        pass

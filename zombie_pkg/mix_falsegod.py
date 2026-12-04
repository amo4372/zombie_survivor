"""v2.9.33 伪神（False God）与四位使徒 Boss 体系。

设计（严格按玩家需求）：
* 一次刷新 = 1 个伪神 + 4 个使徒；
* 使徒只有一种攻击：处决。以玩家为中心画出范围圈，并用**虚线**把
  圈心与使徒自己连起来（路径）。倒计时内没逃出圈 → 玩家被定身并
  播放处决演出，随后直接判负（结算页是特殊的"伪神处决"画面）；
* 每个存活使徒给伪神 +25% 伤害抗性（4 个 = 免疫一切伤害）；
* 使徒存在时，伪神周期性在玩家附近刷 1~3 个灰色范围圈，一段时间后
  变绿（安全/回血）或变红（高伤害），结算瞬间**不在任何圈内**的玩家
  受到帧伤（近似处决）；
* 使徒全灭后，伪神改刷「处决圈」：结算时在圈内即被处决；
* 所有圈都会随机缓慢漂移；
* 共同技能「王车易位」：伪神与随机使徒交换位置（带空间撕裂演出）。
"""
import math
import random

import pygame

from config import EnemyType

# ---------------------------------------------------------------- 常量
APOSTLE_COUNT = 4
# ---------------------------------------------------------------- 神性设定 (v2.9.42)
# 伪神不是"被制造出来的 Boss"，也不是"某种更厉害的僵尸"。
# 设定上：它是这个世界的「终局」本身 —— 人类在崩塌的最后阶段才终于
# 看见了它，于是给它起了个自以为是的名字：「伪神」。
# 所以它对玩家说的不是威胁，而是**宣告**；用的是希腊语（新约与命运女神
# 的语言），中文只是给凡人看的注解。
GOD_TONGUE = {
    "spawn":      ("ΤΕΛΟΣ", "终局"),
    "castling":   ("ΑΛΛΑΓΗ", "易位"),
    "circle":     ("ΟΡΟΣ", "界限"),
    "execution":  ("ΜΟΙΡΑ", "命定"),
    "apostle":    ("ΑΠΟΣΤΟΛΟΣ", "使徒"),
    "death":      ("ΤΕΤΕΛΕΣΤΑΙ", "成了"),
}

# 初次相遇：三句话把它从"怪"抬到"神"。只在第一次遭遇时播一次。
GOD_LORE_FIRST = [
    ("ΕΓΩ ΕΙΜΙ ΤΟ ΤΕΛΟΣ", "我不是被造出来的"),
    ("ΟΥΚ ΕΓΕΝΕΤΟ. ΑΕΙ ΗΝ", "你们只是终于看见了我"),
    ("ΚΑΛΩΣ ΗΛΘΕΣ, ΤΕΚΝΟΝ", "孩子，你来得正好"),
]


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
    """让伪神"说话"：希腊原文 + 中文注解，浮在它头顶。"""
    _gr, _cn = GOD_TONGUE.get(key, ("", ""))
    try:
        from entities_pkg.effects import FloatingText
        if _gr:
            game.floating_texts.append(FloatingText(
                x, y - 96 + dy, _gr, color=(238, 232, 255), lifetime=lifetime))
        if _cn:
            game.floating_texts.append(FloatingText(
                x, y - 70 + dy, _cn, color=(196, 186, 214), lifetime=lifetime))
    except Exception:
        pass


APOSTLE_ZONE_R = 235.0          # 处决圈半径
APOSTLE_WARN = 6.2              # 处决读条（秒）
APOSTLE_ZONE_CD = 7.5           # 每个使徒的处决间隔

GOD_CAST_CD = 9.0               # 伪神刷圈间隔
GOD_CIRCLE_LIFE = 4.2           # 灰 → 变色 → 结算的总时长
GOD_GRAY_TIME = 2.0             # 灰色阶段
GOD_CIRCLE_R_MIN, GOD_CIRCLE_R_MAX = 130.0, 300.0
GOD_CASTLING_CD = 12.0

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


def _players(game):
    try:
        return [p for p in game.registered_players()
                if p is not None and getattr(p, 'alive', True)
                and not getattr(p, 'permanently_dead', False)]
    except Exception:
        return []


def _dist2(ax, ay, bx, by):
    return (ax - bx) ** 2 + (ay - by) ** 2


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
        a.drops_vaccine = False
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
        "next_exec_t": 1.2,
        "cast_t": random.uniform(1.0, 2.5),
        "castling_t": GOD_CASTLING_CD,
        "circles": [],           # 伪神领域圈
        "zones": [],             # 使徒处决圈
        "fx": [],                # 王车易位/处决视觉
        "executions": [],        # 正在被处决的玩家
        "outer": {},             # id(player) -> 剩余帧伤时间
        "announced": False,
    }
    try:
        game.replay_event("boss", "伪神降临", god.x, god.y, 0, tag="falsegod")
        _speak(game, god.x, god.y, "spawn", lifetime=3.2)
        # v2.9.42：初次相遇的三句话（一辈子只播一次）
        if _lore_dim(game):
            from entities_pkg.effects import FloatingText
            for _i, (_gr, _cn) in enumerate(GOD_LORE_FIRST):
                game.floating_texts.append(FloatingText(
                    god.x, god.y - 150 - _i * 30, _gr, color=(240, 236, 255), lifetime=7.0))
                game.floating_texts.append(FloatingText(
                    god.x, god.y - 126 - _i * 30, _cn, color=(198, 190, 216), lifetime=7.0))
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
    try:
        x, y = game.world.clamp_position(x, y, 40)
    except Exception:
        pass
    god = Enemy(x, y, EnemyType.BOSS_FALSEGOD, 1, game.config.difficulty)
    game.enemies.append(god)
    return spawn_falsegod_encounter(game, god)


def clear_falsegod(game):
    game.falsegod = None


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
        except Exception:
            pass
        clear_falsegod(game)
        return

    players = _players(game)
    apostles = [a for a in st.get("apostles", []) if getattr(a, 'alive', False)]
    st["apostles"] = apostles
    # 抗性随使徒数量实时刷新
    god.extra_damage_taken_mult = max(0.0, 1.0 - 0.25 * len(apostles))

    if not st.get("announced"):
        st["announced"] = True

    _update_players_execution(game, st, dt)
    _update_apostle_zones(game, st, apostles, players, dt)
    _update_apostle_follow(game, st, god, apostles, dt)
    _update_castling(game, st, god, apostles, dt)
    _update_apostle_follow(game, st, god, apostles, dt)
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


def _update_apostle_follow(game, st, god, apostles, dt):
    """v2.9.42：使徒必须围着伪神转，不能自己跑去追玩家。

    旧版使徒和普通僵尸共用同一套追击 AI，直接朝玩家直线压过去 ——
    打起来经常出现四个使徒全跑到地图另一头，伪神孤零零站在原地。

    现在给每个使徒一个绕着伪神的轨道角：
    - 距离 < SOFT_LEASH：完全自由（还能追附近的玩家，保留压迫感）
    - SOFT_LEASH ~ HARD_LEASH：按比例往回拽
    - > HARD_LEASH：直接拉回轨道环（伪神易位跑远后立刻归位）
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


def _update_castling(game, st, god, apostles, dt):
    st["castling_t"] -= dt
    if st["castling_t"] > 0:
        return
    st["castling_t"] = GOD_CASTLING_CD + random.uniform(-1.5, 2.5)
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
    """v2.9.37：全局同时只允许 **1 个**使徒处决读条。

    旧版每个使徒各凭 _exe_cd 开圈，四个圈可能同时压上来，玩家没有
    足够的反应/走位空间。现在改为「全局单读条 + 2.2 秒间隔」：
    场上有圈时任何使徒都不再开新圈；圈结算后统一等冷却再轮到下一位。
    """
    zones = [z for z in st.get("zones", []) if getattr(z.get('e'), 'alive', False)]
    st["zones"] = zones
    if not players:
        return
    # 所有使徒的个体冷却都照常推进（不因为没轮到就停止恢复）
    for a in apostles:
        a._exe_cd = float(getattr(a, '_exe_cd', random.uniform(1.0, 4.0)))
        a._exe_cd -= dt
    st["next_exec_t"] = max(0.0, float(st.get("next_exec_t", 0.0)) - dt)

    # 场上已有读条：锁定，不再开第二个
    if not zones and st["next_exec_t"] <= 0.0:
        _ready = [a for a in apostles if float(getattr(a, '_exe_cd', 0.0)) <= 0.0]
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
                    "t": 0.0, "warn": APOSTLE_WARN,
                    "vx": random.uniform(-18, 18), "vy": random.uniform(-18, 18),
                })
                try:
                    game.replay_event("boss", "使徒-处决读条", _zx, _zy, 0, tag="apostle")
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
            begin_execution(game, st, p, "使徒-处决")


def _update_god_circles(game, st, god, apostles, players, dt):
    st["cast_t"] = max(0.0, st["cast_t"] - dt)
    circles = st.get("circles", [])
    # 漂移 + 变色 + 结算
    for c in list(circles):
        c["t"] += dt
        c["x"] += c.get("vx", 0) * dt
        c["y"] += c.get("vy", 0) * dt
        # v2.9.41：漂移过程中也要维持「领域圈不压处决圈」—— 4 秒漂移足够
        # 把一个圈推进处决圈里，之前的避让就白做了。
        _zx2, _zy2, _ok2 = _push_out_of_circles(c["x"], c["y"], c["r"],
                                                st.get("zones", []), passes=2)
        if _ok2:
            c["x"], c["y"] = _zx2, _zy2
        else:
            c["vx"] = -float(c.get("vx", 0.0))
            c["vy"] = -float(c.get("vy", 0.0))
        if c.get("state") == "gray" and c["t"] >= GOD_GRAY_TIME:
            # v2.9.41：颜色在刷圈时就已经定好（plan），这里只负责到点揭晓。
            # 旧版每圈独立 34% 概率变绿 —— 会出现"一次刷 2 个圈全变红"，
            # 玩家在场上找不到任何安全区。
            c["state"] = c.get("plan") or ("green" if random.random() < 0.45 else "red")
            c["vx"] = random.uniform(-24, 24)
            c["vy"] = random.uniform(-24, 24)
        if c["t"] >= GOD_CIRCLE_LIFE and not c.get("resolved"):
            c["resolved"] = True
            _resolve_god_circle(game, st, c, players, bool(apostles))
        if c["t"] >= GOD_CIRCLE_LIFE + 0.6:
            c["dead"] = True
    st["circles"] = [c for c in circles if not c.get("dead")]

    if not players:
        st["cast_t"] = 0.0
        return
    if st["cast_t"] > 0:
        return
    st["cast_t"] = GOD_CAST_CD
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
            if _ok:
                _placed = (_x, _y)
                break
        if _placed is None:
            continue
        st["circles"].append({
            "x": _placed[0], "y": _placed[1], "r": r, "t": 0.0,
            "state": ("exec" if not apostles else "gray"),
            "plan": _plan,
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
                    p.sync_hp_to_record() if hasattr(p, 'sync_hp_to_record') else None
                    game.floating_texts.append(_float(p.x, p.y - 40, "+22% 生命", COL_GREEN))
                except Exception:
                    pass
    else:
        for p in players:
            if id(p) in inside:
                try:
                    p.take_damage(p.max_hp * 0.34, damage_type="skill")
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
    player.execution_locked = True
    player.execution_reason = reason
    st["executions"].append({"p": player, "t": 0.0, "reason": reason})
    try:
        game.replay_event("boss", reason, player.x, player.y, 0, tag="execute")
        game.floating_texts.append(_float(player.x, player.y - 60, "ΜΟΙΡΑ 命定", COL_EXEC))
    except Exception:
        pass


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


def _kill_executed(game, st, p, reason):
    try:
        p.execution_locked = False
        p.hp = 0
        p.alive = False
        p.permanently_dead = True
        p.downed = False
    except Exception:
        pass
    st["fx"].append({"kind": "execute_burst", "x": p.x, "y": p.y, "t": 0.0})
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
    from entities_pkg.effects import FloatingText
    return FloatingText(x, y, text, color=color, lifetime=1.4)


def draw_falsegod(game, surface, player=None):
    st = getattr(game, 'falsegod', None)
    if not st:
        return
    _cam_x, _cam_y, _sc = game.view_params_for(player)
    ox, oy, vw, vh = game.viewport_rect_for(player)
    _clip = surface.get_clip()

    def _s(wx, wy):
        return game.world_to_screen(wx, wy, player)

    try:
        surface.set_clip(pygame.Rect(ox, oy, vw, vh))
    except Exception:
        pass

    god = st.get("god")

    # ---- 使徒处决圈 + 虚线路径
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
        _arc(surface, (255, 210, 90), sx, sy, rp + 6, _pct)
        if 0 <= sx <= ox + vw and 0 <= sy <= oy + vh:
            _text(surface, f"ΜΟΙΡΑ {max(0.0, z['warn'] - z['t']):.1f}", sx, sy - rp - 18,
                  (255, 120, 120), 15)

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
                 min(1.0, c["t"] / GOD_CIRCLE_LIFE))

    # ---- 伪神本体：抗性护盾弧 + 光环
    if god is not None and getattr(god, 'alive', False):
        gx, gy = _s(god.x, god.y)
        gr = max(30, 58 * _sc)
        n = len(st.get("apostles", []))
        if n > 0:
            for i in range(n):
                a0 = -math.pi / 2 + i * (math.pi * 2 / 4)
                _arc_seg(surface, (232, 226, 255), gx, gy, gr, a0, a0 + math.pi * 1.9 / 4)
        _text(surface, f"ΑΠΟΣΤΟΛΟΙ {n}/4（抗性 {int(25 * n)}%）", gx, gy - gr - 16,
              (226, 228, 244), 14)
        # 王车易位前兆
        if st["castling_t"] < 1.2:
            _ring(surface, (240, 240, 255), gx, gy, gr + 8)

    # ---- 处决演出（黑日吞噬）
    for ex in st.get("executions", []):
        p = ex["p"]
        px, py = _s(p.x, p.y)
        k = min(1.0, ex["t"] / 1.45)
        rr = int(90 * (0.3 + k))
        try:
            _surf = pygame.Surface((rr * 2, rr * 2), pygame.SRCALPHA)
            pygame.draw.circle(_surf, (8, 4, 10, int(200 * k)), (rr, rr), rr)
            pygame.draw.circle(_surf, (150, 20, 40, int(160 * (1 - k))), (rr, rr), max(2, int(rr * 0.8)), 3)
            surface.blit(_surf, (px - rr, py - rr))
        except Exception:
            pass
        _text(surface, "ΜΟΙΡΑ 处决", px, py - 70, (255, 220, 220), 20)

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
        pygame.draw.circle(_s, (col[0], col[1], col[2], alpha), (int(r) + 1, int(r) + 1), int(r))
        surface.blit(_s, (int(x - r) - 1, int(y - r) - 1))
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

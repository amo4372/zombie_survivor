# -*- coding: utf-8 -*-
"""争分夺秒全球榜：综合总分公式 + 结算战绩快照采集（v2.22.13）

设计原则
--------
* 纯标准库，不依赖 pygame，便于无头测试与安卓打包；
* 游戏内原始得分 ``player.score`` 已经包含「按僵尸类型的击杀分」、Boss 宝箱分等，
  总分在其基础上按 **难度 / 地图 / 剩余时间 / 击杀效率 / 角色与武器 / 完成情况** 做
  透明的系数修正，所有系数集中在本文件常量区，方便平衡性调整与 UI 展示；
* 快照同时携带 ``detail``（击杀构成、技能、武器、角色、地图、伤害统计等），
  供排行榜详情页完整展示。

总分公式（UI 会原样展示）::

    总分 = 游戏得分 × 难度系数 × 地图系数 × 时间系数
           × 击杀效率系数 × (1 + 角色系数 + 武器系数) × 完成系数
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 系数表（集中可调）
# ---------------------------------------------------------------------------
DIFFICULTY_MULT = {
    "简单": 0.80,
    "普通": 1.00,
    "困难": 1.25,
    "噩梦": 1.50,
    "地狱": 2.00,
}
DIFFICULTY_ALIAS = {
    "EASY": "简单", "NORMAL": "普通", "HARD": "困难",
    "NIGHTMARE": "噩梦", "HELL": "地狱",
}

# 角色系数：越后期/越强的角色，同等成绩的排名加成越高
CHARACTER_BONUS = {
    "幸存者": 0.00, "": 0.00,
    "医护兵": 0.03,
    "疾行者": 0.04,
    "突击手": 0.06,
    "铁壁": 0.06,
    "死神": 0.12,
}

# 高稀有度/高威力武器（按 WeaponType 枚举名）。每把 +0.03，上限 0.12；
# 另外武器总等级给少量加成（每级 0.002，上限 0.03）。
PREMIUM_WEAPONS = {
    "PLASMA_SNIPER", "RAILGUN", "MINIGUN", "ROCKET_LAUNCHER", "FLAMETHROWER",
    "GRENADE_LAUNCHER", "PLASMA_RIFLE", "DOUBLE_BARREL", "SCYTHE", "CHAINSAW",
    "DESERT_EAGLE", "SEMI_AUTO_SNIPER", "CROSSBOW", "MACHINE_GUN", "SNIPER",
}
PREMIUM_PER_WEAPON = 0.03
PREMIUM_CAP = 0.12
WEAPON_LEVEL_PER = 0.002
WEAPON_LEVEL_CAP = 0.03

TIME_LEFT_FULL = 300.0      # 剩余 300 秒拿满时间加成
TIME_LEFT_BONUS_MAX = 0.50  # 最多 +50%
DURATION_FULL = 600.0       # 无剩余时间时，存活 600 秒拿满
DURATION_BONUS_MAX = 0.30
KILL_FULL = 500             # 500 击杀拿满效率系数
KILL_BONUS_MAX = 0.50
VICTORY_MULT = 1.10         # 主动结算/完成 +10%

# ---------------------------------------------------------------------------
# 僵尸 / 士兵 / Boss 中文名（key 为 kills_by_type 的小写枚举名）
# ---------------------------------------------------------------------------
ENEMY_NAMES: Dict[str, str] = {
    # 普通僵尸
    "zombie_normal": "普通僵尸", "zombie_fast": "疾速僵尸", "zombie_tank": "重装僵尸",
    "zombie_ranged": "远程僵尸", "zombie_exploder": "爆炸僵尸", "zombie_crawler": "爬行者",
    "zombie_splitter": "分裂者", "zombie_shield": "盾兵僵尸", "zombie_healer": "治疗僵尸",
    "zombie_phantom": "幻影僵尸", "zombie_spitter": "吐酸僵尸", "zombie_leaper": "跳跃僵尸",
    "zombie_corpse_eater": "食尸者", "zombie_wraith": "怨灵", "zombie_bomber": "爆破手",
    "zombie_frost": "冰霜僵尸", "zombie_venom": "剧毒僵尸", "zombie_berserker": "狂暴僵尸",
    "zombie_ghoul": "食尸鬼", "zombie_shaman": "萨满僵尸", "zombie_hunter": "猎人僵尸",
    "zombie_juggernaut": "重甲僵尸",
    # 精英
    "elite_brute": "精英蛮兵", "elite_assassin": "精英刺客",
    "elite_sorcerer": "精英术士", "elite_guardian": "精英守卫",
    # 公约正规军（人类士兵）
    "enemy_soldier": "公约列兵", "enemy_sniper": "公约狙击手",
    "enemy_heavy": "公约重机枪手", "enemy_sapper": "公约工兵",
    "enemy_special": "公约特种兵", "enemy_officer": "公约军官",
    # Boss / 特殊
    "boss_long": "Boss·龙某", "boss_xiang": "Boss·向某",
    "boss_mutant": "Boss·白垩-7", "boss_queen": "Boss·第一执政",
    "boss_titan": "Boss·铁砧 T-04", "boss_wang": "Boss·王某",
    "boss_falsegod": "Boss·伪神", "apostle_falsegod": "伪神使徒",
    "boss_a150": "Boss·A-150 猎钩", "boss_mimic": "Boss·模仿者",
}

BOSS_KEYS = {k for k in ENEMY_NAMES if k.startswith("boss_") or k.startswith("apostle_")}
SOLDIER_KEYS = {k for k in ENEMY_NAMES if k.startswith("enemy_")}
ELITE_KEYS = {k for k in ENEMY_NAMES if k.startswith("elite_")}

# 各类怪物的基础击杀分（仅用于“击杀构成”里的参考估算；运行时实际分值可能被
# entities_pkg/templates.py 或 game_data.db 覆盖，总分以游戏内 player.score 为准）
ENEMY_BASE_SCORE: Dict[str, int] = {
    "zombie_normal": 10, "zombie_fast": 15, "zombie_tank": 30, "zombie_ranged": 20,
    "zombie_exploder": 25, "zombie_crawler": 12, "zombie_splitter": 35,
    "zombie_shield": 22, "zombie_healer": 30, "zombie_phantom": 28,
    "zombie_spitter": 18, "zombie_leaper": 20, "zombie_corpse_eater": 25,
    "zombie_wraith": 30, "zombie_bomber": 28, "zombie_frost": 25, "zombie_venom": 26,
    "zombie_berserker": 35, "zombie_ghoul": 28, "zombie_shaman": 32,
    "zombie_hunter": 30, "zombie_juggernaut": 50,
    "elite_brute": 80, "elite_assassin": 80, "elite_sorcerer": 90, "elite_guardian": 100,
    "enemy_soldier": 26, "enemy_sniper": 34, "enemy_heavy": 44, "enemy_sapper": 32,
    "enemy_special": 48, "enemy_officer": 52,
    "boss_long": 1000, "boss_xiang": 1000, "boss_mutant": 1500, "boss_queen": 1500,
    "boss_titan": 2000, "boss_wang": 2500, "boss_falsegod": 9999,
    "apostle_falsegod": 1800, "boss_a150": 3000, "boss_mimic": 3200,
}


def enemy_display_name(key: str) -> str:
    k = str(key or "").lower().replace("enemytype.", "")
    if k in ENEMY_NAMES:
        return ENEMY_NAMES[k]
    # 兜底：把下划线换成空格并首字母大写，避免显示原始枚举
    return k.replace("_", " ").title() if k else "未知目标"


def categorize_enemy(key: str) -> str:
    k = str(key or "").lower()
    if k in BOSS_KEYS:
        return "boss"
    if k in SOLDIER_KEYS:
        return "soldier"
    if k in ELITE_KEYS:
        return "elite"
    return "zombie"


def normalize_difficulty(d: Any) -> str:
    s = str(d if d is not None else "普通").strip()
    if s in DIFFICULTY_MULT:
        return s
    up = s.upper()
    if up in DIFFICULTY_ALIAS:
        return DIFFICULTY_ALIAS[up]
    # 包含关键字的容错（如“地狱难度”）
    for cn in DIFFICULTY_MULT:
        if cn in s:
            return cn
    return "普通"


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if v is None:
            return default
        return float(v)
    except Exception:
        return default


def compute_rank_score(*, raw_score: int, difficulty: str = "普通",
                       map_mult: float = 1.0, time_left: Optional[float] = None,
                       duration: float = 0.0, total_kills: int = 0,
                       character: str = "幸存者", weapons: Optional[List[Dict[str, Any]]] = None,
                       victory: bool = False) -> Tuple[int, Dict[str, float]]:
    """返回 (总分, 各系数明细)。所有输入都做容错，绝不抛异常。"""
    raw = max(0, int(raw_score or 0))
    diff = normalize_difficulty(difficulty)
    d_mult = DIFFICULTY_MULT.get(diff, 1.0)
    m_mult = max(0.5, _safe_float(map_mult, 1.0) or 1.0)

    # 时间系数：争分夺秒优先用剩余时间；否则用存活时长
    t_left = _safe_float(time_left, 0.0) if time_left is not None else None
    dur = _safe_float(duration, 0.0)
    if t_left is not None and t_left > 0:
        t_mult = 1.0 + TIME_LEFT_BONUS_MAX * _clamp(t_left / TIME_LEFT_FULL, 0, 1)
        time_basis = f"剩余{int(t_left)}秒"
    else:
        t_mult = 1.0 + DURATION_BONUS_MAX * _clamp(dur / DURATION_FULL, 0, 1)
        time_basis = f"存活{int(dur)}秒"

    k_mult = 1.0 + KILL_BONUS_MAX * _clamp(int(total_kills or 0) / KILL_FULL, 0, 1)
    c_bonus = float(CHARACTER_BONUS.get(character or "幸存者", 0.0))

    weapons = weapons or []
    premium = 0
    level_sum = 0
    for w in weapons:
        if not isinstance(w, dict):
            continue
        wtype = str(w.get("type") or "").upper()
        if wtype in PREMIUM_WEAPONS:
            premium += 1
        try:
            level_sum += max(0, int(w.get("level", 1) or 1))
        except Exception:
            level_sum += 1
    w_bonus = min(PREMIUM_CAP, premium * PREMIUM_PER_WEAPON) + \
        min(WEAPON_LEVEL_CAP, level_sum * WEAPON_LEVEL_PER)

    v_mult = VICTORY_MULT if victory else 1.0

    factors = {
        "raw_score": raw,
        "difficulty": diff,
        "difficulty_mult": round(d_mult, 3),
        "map_mult": round(m_mult, 3),
        "time_mult": round(t_mult, 3),
        "time_basis": time_basis,
        "kill_mult": round(k_mult, 3),
        "character_bonus": round(c_bonus, 3),
        "weapon_bonus": round(w_bonus, 3),
        "victory_mult": round(v_mult, 3),
        "premium_weapons": premium,
        "weapon_level_sum": level_sum,
    }
    total = raw * d_mult * m_mult * t_mult * k_mult * (1.0 + c_bonus + w_bonus) * v_mult
    factors["rank_score"] = int(round(total))
    return factors["rank_score"], factors


# ---------------------------------------------------------------------------
# 战绩快照采集（从游戏对象读取，字段缺失一律容错）
# ---------------------------------------------------------------------------
def _read_version() -> str:
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "version.txt"), "r", encoding="utf-8") as f:
            return f.read().strip()[:24]
    except Exception:
        return ""


def _resolve_map(game: Any) -> Tuple[str, float]:
    """尽量解析当前地图名与地图难度系数。返回 (名称, 系数)。"""
    name = "争分夺秒竞技场"
    mult = 1.0
    # 1) 直接是地图配置 dict
    cur = getattr(game, "current_map", None)
    try:
        if isinstance(cur, dict):
            name = cur.get("name") or name
            mult = float(cur.get("difficulty_mult", mult) or mult)
        elif cur is not None:
            # 2) MapType 枚举：尝试从 config.MAP_CONFIGS 取
            try:
                import config as _cfg
                cfg = getattr(_cfg, "MAP_CONFIGS", {}) or {}
                m = cfg.get(cur) or cfg.get(getattr(cur, "name", None))
                if isinstance(m, dict):
                    name = m.get("name") or getattr(cur, "name", name)
                    mult = float(m.get("difficulty_mult", mult) or mult)
                else:
                    name = getattr(cur, "name", str(cur))
            except Exception:
                name = getattr(cur, "name", str(cur))
    except Exception:
        pass
    # 3) 房间/选图索引（联机或房间）
    if name == "争分夺秒竞技场":
        try:
            idx = getattr(game, "room_map_idx", None)
            if idx is not None:
                import config as _cfg
                maps = getattr(_cfg, "MAPS", None) or getattr(_cfg, "MAP_CONFIGS", None)
                if isinstance(maps, (list, tuple)) and 0 <= idx < len(maps):
                    m = maps[idx]
                    if isinstance(m, dict):
                        name = m.get("name", name)
                        mult = float(m.get("difficulty_mult", mult) or mult)
        except Exception:
            pass
    return name, mult


def _player_name(game: Any) -> str:
    for obj in (getattr(game, "records", None), getattr(game, "config", None)):
        if obj is None:
            continue
        for attr in ("player_name", "name", "nickname"):
            v = getattr(obj, attr, None)
            if isinstance(v, str) and v.strip():
                return v.strip()[:24]
        data = getattr(obj, "data", None)
        if isinstance(data, dict):
            for k in ("player_name", "name", "nickname"):
                v = data.get(k)
                if isinstance(v, str) and v.strip():
                    return v.strip()[:24]
    return "幸存者"


def _raw_player_name(game: Any) -> str:
    """返回玩家已设置的昵称原文；未设置（含默认“幸存者”）返回空串。"""
    for obj in (getattr(game, "records", None), getattr(game, "config", None)):
        if obj is None:
            continue
        for attr in ("player_name", "name", "nickname"):
            v = getattr(obj, attr, None)
            if isinstance(v, str) and v.strip() and v.strip() != "幸存者":
                return v.strip()[:24]
        data = getattr(obj, "data", None)
        if isinstance(data, dict):
            for k in ("player_name", "name", "nickname"):
                v = data.get(k)
                if isinstance(v, str) and v.strip() and v.strip() != "幸存者":
                    return v.strip()[:24]
    return ""


def has_player_name(game: Any) -> bool:
    """是否已设置真实昵称（用于首次进入强制弹窗）。"""
    return bool(_raw_player_name(game))


def set_player_name(game: Any, name: str) -> bool:
    """持久化昵称到 game_records.json（主）与 config（兼容旧读取点）。"""
    cleaned = str(name or "").strip()
    if not cleaned:
        return False
    cleaned = cleaned[:12]
    rec = getattr(game, "records", None)
    if rec is not None:
        data = getattr(rec, "data", None)
        if isinstance(data, dict):
            data["player_name"] = cleaned
        try:
            rec.player_name = cleaned
        except Exception:
            pass
        try:
            rec.save()
        except Exception:
            pass
    cfg = getattr(game, "config", None)
    if cfg is not None:
        try:
            cfg.player_name = cleaned
        except Exception:
            pass
    try:
        game.player_name = cleaned
    except Exception:
        pass
    return True


import random as _random

_NAME_PREFIX = ["幸存者", "丧尸猎手", "夜行客", "废墟行者", "破晓", "猎尸人",
                "绷带客", "孤狼", "铁壁", "疾风", "拾荒者", "守望者"]


def random_player_name() -> str:
    """随机一个可读昵称，避免玩家懒得输入时榜单全是“幸存者”。"""
    return _random.choice(_NAME_PREFIX) + str(_random.randint(10, 99))


def _extract_weapons(player: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for w in (getattr(player, "weapons", None) or []):
        try:
            wtype = getattr(w, "weapon_type", None)
            wtype_name = getattr(wtype, "name", None) or str(wtype or "").replace("WeaponType.", "")
            out.append({
                "name": str(getattr(w, "name", "") or wtype_name or "武器"),
                "type": str(wtype_name or "").upper(),
                "level": int(getattr(w, "level", 1) or 1),
            })
        except Exception:
            continue
    return out[:12]


def _extract_skills(player: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    tree = getattr(player, "skill_tree", None)
    skills = getattr(tree, "skills", None) if tree is not None else None
    if not skills:
        return out
    for s in skills:
        try:
            lvl = int(getattr(s, "current_level", 0) or 0)
            if lvl <= 0:
                continue
            st = getattr(s, "skill_type", None)
            st_name = getattr(st, "name", None) or str(st or "").replace("SkillType.", "")
            out.append({
                "name": str(getattr(s, "name", "") or st_name or "技能"),
                "type": str(st_name or ""),
                "level": lvl,
            })
        except Exception:
            continue
    # 按等级降序，详情页更好看
    out.sort(key=lambda x: (-x["level"], x["name"]))
    return out[:40]


def build_race_snapshot(game: Any, *, victory: bool = False) -> Optional[Dict[str, Any]]:
    """从游戏对象采集一局单人成绩（争分夺秒 TIMED / 无尽 ENDLESS）。不满足条件返回 None。"""
    try:
        if game is None:
            return None
        # 仅单人：有 P2 或处于多人/联机时不上报
        if getattr(game, "player2", None) is not None:
            return None
        try:
            if callable(getattr(game, "is_multiplayer_active", None)) and game.is_multiplayer_active():
                return None
        except Exception:
            pass
        cfg = getattr(game, "config", None)
        mode = getattr(cfg, "game_mode", None)
        mode_name = getattr(mode, "name", str(mode or ""))
        if mode_name not in ("TIMED", "ENDLESS"):
            return None

        player = getattr(game, "player", None)
        if player is None:
            return None
        session = getattr(game, "session", None)
        sdata = getattr(session, "data", {}) if session is not None else {}
        if not isinstance(sdata, dict):
            sdata = {}

        raw_score = int(getattr(player, "score", 0) or sdata.get("score", 0) or 0)
        kills_by_type = dict(sdata.get("kills_by_type", {}) or {})
        total_kills = int(sum(int(v or 0) for v in kills_by_type.values()))

        difficulty = (getattr(game, "difficulty", None)
                      or sdata.get("difficulty") or "普通")
        map_name, map_mult = _resolve_map(game)

        horde = getattr(game, "horde_manager", None)
        time_left = None
        if horde is not None:
            try:
                time_left = float(getattr(horde, "race_time_left", 0.0) or 0.0)
            except Exception:
                time_left = None
        # 无尽模式没有“剩余倒计时”，传 None 让总分走存活时长系数
        if mode_name == "ENDLESS":
            time_left = None
        duration = float(sdata.get("play_time", 0) or sdata.get("time_survived", 0) or 0)
        if duration <= 0 and horde is not None:
            try:
                duration = float(getattr(horde, "total_time", 0.0) or 0.0)
            except Exception:
                duration = 0.0

        character = (getattr(game, "selected_character", None)
                     or getattr(player, "character_name", None)
                     or "幸存者")
        character = str(character or "幸存者")
        weapons = _extract_weapons(player)
        skills = _extract_skills(player)

        rank_score, factors = compute_rank_score(
            raw_score=raw_score, difficulty=difficulty, map_mult=map_mult,
            time_left=time_left, duration=duration, total_kills=total_kills,
            character=character, weapons=weapons, victory=bool(victory))

        # 击杀构成（中文名 + 数量 + 参考分）
        kill_breakdown: List[Dict[str, Any]] = []
        kill_score_est = 0
        for key, cnt in sorted(kills_by_type.items(), key=lambda kv: -int(kv[1] or 0)):
            cnt = int(cnt or 0)
            if cnt <= 0:
                continue
            base = int(ENEMY_BASE_SCORE.get(str(key).lower(), 10))
            kill_score_est += base * cnt
            kill_breakdown.append({
                "key": str(key),
                "name": enemy_display_name(key),
                "category": categorize_enemy(key),
                "count": cnt,
                "ref_score": base * cnt,
            })

        detail = {
            "factors": factors,
            "map_name": map_name,
            "character": character,
            "victory": bool(victory),
            "duration": round(duration, 1),
            "time_left": (round(time_left, 1) if time_left is not None else None),
            "level": int(sdata.get("level", getattr(player, "level", 1)) or 1),
            "total_kills": total_kills,
            "kill_score_est": kill_score_est,
            "kills": kill_breakdown,
            "weapons": weapons,
            "skills": skills,
            "stats": {
                "damage_dealt": int(sdata.get("damage_dealt", 0) or 0),
                "damage_taken": int(sdata.get("damage_taken", 0) or 0),
                "shots_fired": int(sdata.get("shots_fired", 0) or 0),
                "critical_hits": int(sdata.get("critical_hits", 0) or 0),
                "dodges": int(sdata.get("dodge_count", 0) or 0),
                "skills_used": int(sdata.get("skills_used", 0) or 0),
                "weapons_collected": int(sdata.get("weapons_collected", 0) or 0),
                "chests_opened": int(sdata.get("chests_opened", 0) or 0),
                "hordes_survived": int(sdata.get("hordes_survived", 0) or 0),
            },
        }

        return {
            "player": _player_name(game),
            "mode": mode_name,
            "difficulty": normalize_difficulty(difficulty),
            "score": raw_score,
            "rank_score": rank_score,
            "kills": total_kills,
            "time_left": round(float(time_left or 0.0), 2),
            "duration": int(duration),
            "ver": _read_version(),
            "detail": detail,
        }
    except Exception:
        # 采集绝不能影响结算
        return None


def format_duration(sec: float) -> str:
    try:
        sec = max(0, int(float(sec or 0)))
    except Exception:
        sec = 0
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"

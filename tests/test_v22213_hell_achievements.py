#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.13 验证：极限挑战组成就此前只有定义、无任何解锁调用（永远无法获得）。
本测试覆盖 records.on_game_end 结算路径：
  hell_no_damage / hell_boss_all / hell_speed_clear / hell_1v5 / race_hell_100k
并确认：
  - 非地狱难度不会误解锁；
  - 这些「条件本身已限定地狱」的成就不再被成就系数（存活/击杀因子）误拦；
  - pvp_zone_winner 仍需 PvP 毒圈击杀事件钩子（本批不覆盖）。
"""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from records import GameRecords

ok = 0
fail = 0

def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [PASS] {name}")
    else:
        fail += 1
        print(f"  [FAIL] {name} {detail}")

def make_rec():
    r = GameRecords()
    # 测试只走内存，不写玩家真实存档
    r._save = lambda *a, **k: None
    return r

def base_session(**over):
    d = {
        "difficulty": "地狱",
        "game_mode": "TIMED",
        "mode": "timed",
        "score": 0,
        "time_survived": 300,
        "damage_taken": 0,
        "died": False,
        "victory": True,
        "ending": "victory",
        "kills_by_type": {},
        "skills_used": 0,
        "skills_upgraded": 0,
        "weapons_collected": 0,
        "items_collected": 0,
        "exp_collected": 0,
        "damage_dealt": 0,
        "shots_fired": 0,
        "dashes": 0, "bashes": 0, "grapples": 0, "play_time": 300,
        "shield_blocks": 0, "hordes_survived": 0, "critical_hits": 0,
        "dodge_count": 0, "life_steal_heal": 0, "level_ups": 0, "level": 1,
        "weapon_usage": {}, "skill_usage": {},
    }
    d.update(over)
    return d

SIX = ["boss_long", "boss_xiang", "boss_mutant", "boss_queen", "boss_titan", "boss_wang"]

# 1. 地狱无伤通关
r = make_rec()
r.on_game_end(base_session(damage_taken=0, time_survived=420))
check("地狱无伤通关 → hell_no_damage",
      r.data["achievements"]["hell_no_damage"]["unlocked"] is True)

# 1b. 受伤则不解锁
r = make_rec()
r.on_game_end(base_session(damage_taken=50, time_survived=420))
check("地狱受伤通关 → 不解锁 hell_no_damage",
      r.data["achievements"]["hell_no_damage"]["unlocked"] is False)

# 2. 地狱击败全部 6 Boss
r = make_rec()
kbt = {k: 1 for k in SIX}
r.on_game_end(base_session(kills_by_type=kbt, damage_taken=999, time_survived=900))
check("地狱单局6 Boss → hell_boss_all",
      r.data["achievements"]["hell_boss_all"]["unlocked"] is True)
check("同局6 Boss → hell_1v5 也解锁",
      r.data["achievements"]["hell_1v5"]["unlocked"] is True)

# 3. 只击败 5 Boss：解锁 hell_1v5，不解锁 hell_boss_all
r = make_rec()
kbt5 = {k: 1 for k in SIX[:5]}
r.on_game_end(base_session(kills_by_type=kbt5, damage_taken=999, time_survived=900))
check("地狱单局5 Boss → hell_1v5",
      r.data["achievements"]["hell_1v5"]["unlocked"] is True)
check("仅5 Boss → 不解锁 hell_boss_all",
      r.data["achievements"]["hell_boss_all"]["unlocked"] is False)

# 4. 地狱 10 分钟内通关（有受伤，避免同时触发无伤）
r = make_rec()
r.on_game_end(base_session(damage_taken=120, time_survived=420))
check("地狱 420s 通关 → hell_speed_clear",
      r.data["achievements"]["hell_speed_clear"]["unlocked"] is True)

# 4b. 超过 10 分钟不解锁速通
r = make_rec()
r.on_game_end(base_session(damage_taken=120, time_survived=660))
check("地狱 660s 通关 → 不解锁 hell_speed_clear",
      r.data["achievements"]["hell_speed_clear"]["unlocked"] is False)

# 5. 地狱争分夺秒 10 万分（倒计时耗尽失败也算，不要求 victory）
r = make_rec()
r.on_game_end(base_session(score=120000, victory=False, ending=None, died=True,
                           time_survived=200, damage_taken=999))
check("地狱 TIMED 12万分（失败）→ race_hell_100k",
      r.data["achievements"]["race_hell_100k"]["unlocked"] is True)

# 5b. 普通难度同样分数不解锁
r = make_rec()
r.on_game_end(base_session(difficulty="普通", score=120000, victory=False,
                           ending=None, died=True, time_survived=200, damage_taken=999))
check("普通难度 TIMED 12万分 → 不解锁 race_hell_100k",
      r.data["achievements"]["race_hell_100k"]["unlocked"] is False)

# 6. 系数误拦回归：速通且击杀很少 → 系数很低，但条件已限定地狱，仍应解锁
r = make_rec()
r.on_game_end(base_session(time_survived=60, damage_taken=0,
                           kills_by_type={"zombie_normal": 5}))
check("低系数地狱速通无伤 → hell_no_damage 仍解锁（绕过系数）",
      r.data["achievements"]["hell_no_damage"]["unlocked"] is True)

# 7. 非地狱：即使满足 Boss/分数条件，地狱组也不解锁
r = make_rec()
r.on_game_end(base_session(difficulty="困难", score=120000,
                           kills_by_type={k: 1 for k in SIX},
                           time_survived=420, damage_taken=0))
for key in ("hell_no_damage", "hell_boss_all", "hell_speed_clear",
            "hell_1v5", "race_hell_100k"):
    check(f"困难难度不解锁 {key}",
          r.data["achievements"][key]["unlocked"] is False)

print(f"\n结果：通过 {ok} 项，失败 {fail} 项")
sys.exit(1 if fail else 0)

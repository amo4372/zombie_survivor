#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.13 争分夺秒全球榜：总分公式 + 战绩快照 + 榜单查询。"""
import os, sys, json, types
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rank_score as rs
import leaderboard as lb

ok = 0
def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name
    ok += 1

# ---------- 难度/名称 ----------
check("难度别名归一", rs.normalize_difficulty("HELL") == "地狱"
      and rs.normalize_difficulty("地狱难度") == "地狱"
      and rs.normalize_difficulty(None) == "普通")
check("僵尸中文名", rs.enemy_display_name("zombie_normal") == "普通僵尸"
      and rs.enemy_display_name("boss_a150") == "Boss·A-150 猎钩"
      and rs.enemy_display_name("enemy_sniper") == "公约狙击手")
check("怪物分类", rs.categorize_enemy("boss_long") == "boss"
      and rs.categorize_enemy("enemy_heavy") == "soldier"
      and rs.categorize_enemy("elite_brute") == "elite"
      and rs.categorize_enemy("zombie_fast") == "zombie")

# ---------- 总分公式 ----------
base, f = rs.compute_rank_score(raw_score=10000, difficulty="普通", map_mult=1.0,
                               time_left=0, duration=0, total_kills=0,
                               character="幸存者", weapons=[], victory=False)
check("基准总分=原始分", base == 10000 and f["difficulty_mult"] == 1.0)

hell, fh = rs.compute_rank_score(raw_score=10000, difficulty="地狱", map_mult=2.0,
                                 time_left=300, total_kills=500, character="死神",
                                 weapons=[{"type": "RAILGUN", "level": 5}], victory=True)
check("高难度/地图/时间/击杀/角色/武器/完成全部加成且更高", hell > 10000)
check("系数明细齐全", all(k in fh for k in
      ("difficulty_mult", "map_mult", "time_mult", "kill_mult",
       "character_bonus", "weapon_bonus", "victory_mult", "rank_score")))
check("时间加成封顶", rs.compute_rank_score(raw_score=100, time_left=9999)[1]["time_mult"] == 1.5)
check("击杀效率封顶", rs.compute_rank_score(raw_score=100, total_kills=99999)[1]["kill_mult"] == 1.5)
check("完成加成=1.1", rs.compute_rank_score(raw_score=100, victory=True)[1]["victory_mult"] == 1.1)
check("异常输入不抛错且非负", rs.compute_rank_score(raw_score=-5, difficulty="??",
      weapons="x", time_left="bad")[0] >= 0)

# ---------- 快照采集 ----------
def make_game(**over):
    w = types.SimpleNamespace(name="轨道炮", level=5,
                              weapon_type=types.SimpleNamespace(name="RAILGUN"))
    w2 = types.SimpleNamespace(name="步枪", level=2,
                               weapon_type=types.SimpleNamespace(name="RIFLE"))
    sk = types.SimpleNamespace(name="生命强化", current_level=3,
                               skill_type=types.SimpleNamespace(name="HEALTH_UP"))
    sk0 = types.SimpleNamespace(name="未学", current_level=0,
                               skill_type=types.SimpleNamespace(name="X"))
    player = types.SimpleNamespace(
        score=88888, level=12, character_name="突击手",
        weapons=[w, w2], skill_tree=types.SimpleNamespace(skills=[sk, sk0]))
    sdata = {
        "score": 88888, "kills_by_type": {"zombie_normal": 100, "boss_long": 1,
                                          "enemy_sniper": 3, "elite_brute": 2},
        "play_time": 420, "time_survived": 420, "difficulty": "地狱",
        "damage_dealt": 99999, "damage_taken": 1200, "shots_fired": 500,
        "critical_hits": 80, "dodge_count": 10, "skills_used": 20,
        "weapons_collected": 2, "chests_opened": 1, "hordes_survived": 4,
    }
    session = types.SimpleNamespace(data=sdata)
    horde = types.SimpleNamespace(race_time_left=120.0, total_time=420.0)
    cfg = types.SimpleNamespace(game_mode=types.SimpleNamespace(name="TIMED"))
    records = types.SimpleNamespace(data={"player_name": "阿强"})
    g = types.SimpleNamespace(
        player=player, player2=None, session=session, horde_manager=horde,
        config=cfg, records=records, difficulty="地狱",
        selected_character="突击手",
        current_map={"name": "白垩井·零号设施", "difficulty_mult": 2.0},
        is_multiplayer_active=lambda: False)
    for k, v in over.items():
        setattr(g, k, v)
    return g

snap = rs.build_race_snapshot(make_game(), victory=True)
check("单人TIMED快照生成", isinstance(snap, dict))
check("快照基础字段", snap["mode"] == "TIMED" and snap["difficulty"] == "地狱"
      and snap["score"] == 88888 and snap["kills"] == 106
      and snap["player"] == "阿强" and snap["rank_score"] > 88888)
d = snap["detail"]
check("明细含地图/角色/时长", d["map_name"] == "白垩井·零号设施"
      and d["character"] == "突击手" and d["duration"] == 420 and d["victory"] is True)
names = {k["name"]: k for k in d["kills"]}
check("击杀构成含Boss/士兵/精英/普通且数量正确",
      names["Boss·龙某"]["count"] == 1 and names["公约狙击手"]["count"] == 3
      and names["精英蛮兵"]["category"] == "elite" and names["普通僵尸"]["count"] == 100)
check("武器/技能明细", {w["name"] for w in d["weapons"]} == {"轨道炮", "步枪"}
      and d["skills"][0]["name"] == "生命强化" and d["skills"][0]["level"] == 3
      and len(d["skills"]) == 1)
check("伤害统计", d["stats"]["damage_dealt"] == 99999 and d["stats"]["critical_hits"] == 80)

# 拒绝场景
check("双人不上报", rs.build_race_snapshot(make_game(player2=object())) is None)
g_mp = make_game(); g_mp.is_multiplayer_active = lambda: True
check("多人不上报", rs.build_race_snapshot(g_mp) is None)
g_endless = make_game()
g_endless.config.game_mode = types.SimpleNamespace(name="ENDLESS")
snap_e = rs.build_race_snapshot(g_endless)
check("无尽模式也生成快照并标记ENDLESS", isinstance(snap_e, dict) and snap_e["mode"] == "ENDLESS")
check("无尽模式无剩余时间，走存活时长系数(time_left=None)",
      snap_e["detail"]["time_left"] is None and snap_e["time_left"] == 0.0
      and snap_e["rank_score"] > 0)
check("故事模式仍不上报", rs.build_race_snapshot(
    make_game(config=types.SimpleNamespace(game_mode=types.SimpleNamespace(name="STORY")))) is None)
check("空对象安全返回None", rs.build_race_snapshot(None) is None)

# 无 session 也能从 player 兜底
g_nosess = make_game(); g_nosess.session = None
snap2 = rs.build_race_snapshot(g_nosess)
check("session缺失时用player分数兜底", snap2 is not None and snap2["score"] == 88888
      and snap2["kills"] == 0)

# ---------- leaderboard 集成 ----------
p = lb.normalize_payload(snap)
check("归一化携带rank_score/detail", p["rank_score"] == snap["rank_score"]
      and isinstance(p["detail"], dict) and p["mode"] == "TIMED")

captured = {}
def fake_transport(method, url, headers, body, timeout=8.0):
    captured["url"] = url
    captured["body"] = json.loads(body.decode()) if body else None
    return 200, b"[]"
mgr = lb.LeaderboardManager(config={"url": "https://x.supabase.co", "anon_key": "k"},
                           data_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                 "_tmp_rank_data"),
                           transport=fake_transport)
mgr.fetch_rankings(difficulty="地狱", limit=30)
check("榜单按rank_score倒序且只查TIMED",
      "order=rank_score.desc" in captured["url"] and "mode=eq.TIMED" in captured["url"]
      and "difficulty=eq." in captured["url"] and "limit=30" in captured["url"])
check("榜单查询含detail列", "detail" in captured["url"] and "rank_score" in captured["url"])

# 模式切换：ENDLESS 单独查询；非法模式回退 TIMED
mgr.fetch_rankings(mode="ENDLESS", difficulty=None, limit=50)
check("无尽榜单按mode=eq.ENDLESS查询", "mode=eq.ENDLESS" in captured["url"])
mgr.fetch_rankings(mode="STORY", difficulty=None)
check("非法mode回退TIMED", "mode=eq.TIMED" in captured["url"])

# 旧表缺列 400 → 自动降级
calls = {"n": 0}
def fallback_transport(method, url, headers, body, timeout=8.0):
    calls["n"] += 1
    if "rank_score" in url:
        return 400, b'{"message":"column rank_score does not exist"}'
    return 200, json.dumps([{"player": "old", "score": 100, "rank_score": 100}]).encode()
mgr._transport = fallback_transport
rows = mgr.fetch_rankings()
check("缺列时降级为score排序并补默认rank_score",
      isinstance(rows, list) and rows[0]["player"] == "old"
      and rows[0]["rank_score"] == 100 and calls["n"] == 2)

# 提交时缺列 400 → 剥离新字段重试成功
post_calls = []
def post_fallback(method, url, headers, body, timeout=8.0):
    post_calls.append(json.loads(body.decode()))
    if "rank_score" in post_calls[-1]:
        return 400, b"{}"
    return 201, b""
mgr._transport = post_fallback
mgr._queue = []
ok_sub = mgr.submit(snap, background=False)
check("缺列提交降级为基础字段并成功", ok_sub and len(post_calls) == 2
      and "rank_score" not in post_calls[1] and "detail" not in post_calls[1]
      and mgr.pending_count() == 0)

import shutil
shutil.rmtree(mgr.data_dir, ignore_errors=True)
print(f"\n结果：通过 {ok} 项")

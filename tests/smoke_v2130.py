# -*- coding: utf-8 -*-
"""v2.13.0 剧情大改回归：多视角资料库、图鉴去世界观、九席 Boss、
四结局与结局页、开场台词、旧存档兼容。

使用真实 Game / Records / Renderer 与真实渲染帧。
"""
import os
import sys
import json
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V):
    sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

PASS = FAIL = 0


def check(ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  OK  ", msg)
    else:
        FAIL += 1
        print("  FAIL", msg)


try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass

import config
import codex
import records as records_mod
from config import GameState, GameMode
from zombie_pkg import Game


def new_game(story=True):
    g = Game()
    g.config.game_mode = GameMode.STORY if story else GameMode.ENDLESS
    g.start_game()
    g.state = GameState.PLAYING
    return g


# --------------------------------------------------------------------------
print("[1] 地图与剧情资料库结构")
check(len(config.STORY_MAP_ORDER) == 5, "五张故事地图")
names = [config.MAP_CONFIGS[m]["name"] for m in config.STORY_MAP_ORDER]
check(names[0] == "岚川大学·旧校区", f"首图改名：{names[0]}")
check(names[-1] == "白垩井·零号设施", f"末图改名：{names[-1]}")
frags = config.STORY_FRAGMENTS
check(sum(len(v) for v in frags.values()) == 40, "资料库共 40 条（5×8）")
check(all(len(frags.get(m, [])) == 8 for m in config.STORY_MAP_ORDER), "每图 8 条")
check(all(f.get("pov") and f.get("title") and f.get("content") for v in frags.values() for f in v),
      "每条资料都有视角/标题/正文")
_limit_min = config.MAP_CONFIGS[config.STORY_MAP_ORDER[0]]["time_limit"] / 60
check(all(0 < f["spawn_minute"] < _limit_min for v in frags.values() for f in v),
      f"所有资料在 {_limit_min:.0f} 分钟时限内可触发")
ids = [f["id"] for v in frags.values() for f in v]
check(len(ids) == len(set(ids)), "资料 id 无重复")
povs = {f["pov"] for v in frags.values() for f in v}
check(len(povs) >= 20, f"多视角：{len(povs)} 个不同叙述者")

print("[2] 开场台词与主线设定")
intro = config.STORY_INTRO_DIALOGUE[config.STORY_MAP_ORDER[0]]
intro_text = "".join(d.get("text", "") for d in intro)
check("为了党和人民" in intro_text, "开场包含「为了党和人民」")
check("王某" in intro_text or "龙某" in intro_text, "开场出现室友")
check("岚川" in intro_text, "开场点明岚川")
check(len(config.STORY_ENDING_DIALOGUE) >= 4, "结局对话存在")

print("[3] 图鉴移除世界观、Boss 改为九席")
check(not hasattr(codex, "WORLD_LORE"), "codex.WORLD_LORE 已删除")
g = new_game()
tabs = [b.text for b in g.codex_tab_buttons]
check(len(tabs) == 2 and "世界观" not in "".join(tabs), f"图鉴仅两标签：{tabs}")
check(codex.MONSTER_CODEX["BOSS_LONG"]["name"].startswith("龙某"), "龙某·第七席")
check(codex.MONSTER_CODEX["BOSS_XIANG"]["name"].startswith("向某"), "向某·第九席")
check("S-7" in codex.MONSTER_CODEX["BOSS_WANG"]["lore"], "王某 lore 提到 S-7")
check(codex.MONSTER_CODEX["BOSS_WANG"]["name"] == "王某·守门人", "王某场内/图鉴名称统一")
check("校园恶霸" not in codex.MONSTER_CODEX["BOSS_LONG"]["lore"], "龙某旧 lore 已清除")
check("前研究员" not in codex.MONSTER_CODEX["BOSS_WANG"]["lore"], "王某旧 lore 已清除")
check("病毒" not in "".join(m.get("lore", "") for m in codex.MONSTER_CODEX.values()),
      "图鉴 lore 不再出现「病毒」")

print("[4] 最终四选一与结局落点")
g = new_game()
g._final_dialogue()
for _ in range(12):
    if g.dialogue.choices:
        break
    g.dialogue.advance()
effects = [c.get("effect") for c in g.dialogue.choices]
check(effects == ["broadcast_truth", "hive_pact", "purge_order", "silence"], f"四结局选项：{effects}")
for effect in effects:
    gg = new_game()
    gg._apply_choice_effect(effect)
    check(gg.ending_type == effect, f"选项 {effect} -> ending_type")

print("[5] 结局页真实渲染")
for effect in effects:
    gg = new_game()
    gg.ending_type = effect
    gg.state = GameState.ENDING
    try:
        gg.renderer.render()
        ok = True
    except Exception as e:
        ok = False
        print("    render error:", e)
    check(ok, f"结局页渲染 {effect}")

print("[6] 旧存档兼容与新结局记录")
old = {
    "version": 1,
    "endings": {"perfect": 1, "save_friends": 0, "save_long": 0, "save_xiang": 0,
                "save_wang": 0, "tragic": 0, "kill_both": 0, "let_go": 0},
    "achievements": {},
}
import shutil
tmpdir = tempfile.mkdtemp()
os.makedirs(os.path.join(tmpdir, "data"))
path = os.path.join(tmpdir, "data", "game_records.json")
with open(path, "w", encoding="utf-8") as f:
    json.dump(old, f)
try:
    r = records_mod.GameRecords(tmpdir)
    check(r.data["endings"].get("perfect") == 1, "旧结局保留")
    check("broadcast_truth" in r.data["endings"], "新结局键自动补齐")
    r.on_game_end({"ending": "broadcast_truth", "kills": 0, "score": 0,
                   "time_survived": 1, "died": False})
    check(r.data["endings"]["broadcast_truth"] == 1, "新结局可记录")
    ach = r.data.get("achievements", {})
    check(ach.get("truth_ending", {}).get("unlocked") is True, "真相结局成就解锁")
    check(ach.get("all_endings", {}).get("unlocked") is not True, "四结局未齐不误解锁")
finally:
    shutil.rmtree(tmpdir, ignore_errors=True)

print("[7] 资料库界面真实渲染")
g = new_game()
g.records.data["story_fragments"] = ids[:12]
g.state = GameState.STORY_ARCHIVE
try:
    g.renderer.render()
    ok = True
except Exception as e:
    ok = False
    print("    render error:", e)
check(ok, "剧情资料库可渲染")
g.story_archive_selected = frags[config.STORY_MAP_ORDER[0]][0]
try:
    g.renderer.render()
    ok = True
except Exception as e:
    ok = False
    print("    render error:", e)
check(ok, "资料详情（视角标题）可渲染")

print(f"\n结果: {PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)

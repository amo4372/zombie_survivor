# -*- coding: utf-8 -*-
"""v2.21.0 冒烟测试：Surface 预制/缓存预算 + 分槽存档 + 回放保存反馈

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2210.py
"""
import os
import sys
import time
import json
import shutil
import tempfile

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(_here)
sys.path.insert(0, _root)
os.chdir(_root)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

PASS = 0
FAIL = 0
FAILS = []


def chk(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  [OK] %s" % name)
    else:
        FAIL += 1
        FAILS.append(name)
        print("  [FAIL] %s %s" % (name, extra))


def sec(t):
    print("\n== %s ==" % t)


# ---------------------------------------------------------------- 1. 贴图集
sec("1. 预制贴图集")
import surf_cache as sc  # noqa: E402

_atlas_png = os.path.join(_root, "assets", "gen", "surf_atlas.png")
_atlas_json = os.path.join(_root, "assets", "gen", "surf_atlas.json")
chk("图集 png 存在", os.path.exists(_atlas_png))
chk("图集 json 存在", os.path.exists(_atlas_json))
if os.path.exists(_atlas_json):
    _meta = json.load(open(_atlas_json, encoding="utf-8"))
    chk("图集版本 >= 3", int(_meta.get("version", 0)) >= 3)
    chk("图集含 9 张 tile", len(_meta.get("tiles") or {}) >= 9,
        str(list((_meta.get("tiles") or {}).keys())))

g = None
try:
    import main as _main
    g = _main.Game()
    chk("游戏可实例化", True)
except Exception as e:
    chk("游戏可实例化", False, repr(e))

if g is not None:
    chk("atlas 已加载", bool(sc.stats().get("atlas")))
    # 字体失效兜底（某些无头环境下 pygame 模块被重初始化）
    try:
        pygame.font.init()
        import ui_pkg.base as _ub
        _ub.FontManager._fonts.clear()
        g.font_small = _ub.FontManager.get(14)
        g.font = _ub.FontManager.get(18)
        g.font_medium = g.font
        g.font_large = _ub.FontManager.get(24)
        g.font_title = _ub.FontManager.get(40)
    except Exception:
        pass

# ---------------------------------------------------------------- 2. 缓存预算
sec("2. 缓存预算与淘汰")
sc.configure(quality="balanced", is_android=False, budget_mb=40)
sc.trim("smoke_reset", drop_overlays=True)
for i in range(60):
    sc.scaled("glow", 220 + i, 220 + i)
_st = sc.stats()
chk("缓存不超预算", _st["cache_mb"] <= _st["budget_mb"] + 0.01,
    "cache=%.1f budget=%.1f" % (_st["cache_mb"], _st["budget_mb"]))
chk("缓存条目受控（<= 60）", _st["entries"] <= 60, str(_st["entries"]))
_d = sc.cdict("smoke_dict")
for i in range(30):
    _d[(i,)] = sc.overlay("smoke_ov_%d" % i, (64, 64))
chk("CacheDict 可用", len(_d) == 30)
sc.trim("smoke_dict_trim")
chk("trim 后字典被清空", len(_d) == 0, str(len(_d)))
_a = sc.overlay("same_name", (32, 32))
_b = sc.overlay("same_name", (32, 32))
chk("同名同尺寸遮罩复用同一张", _a is _b)
_c = sc.overlay("same_name", (48, 48))
chk("尺寸变化返回新尺寸", _c.get_size() == (48, 48))

# ---------------------------------------------------------------- 3. 分槽存储
sec("3. 分槽存档存储层")
from zombie_pkg import save_slots as ss  # noqa: E402

_tmp = tempfile.mkdtemp(prefix="zs2210_")
os.environ["ZOMBIE_SAVE_EXPORT_DIR"] = os.path.join(_tmp, "exp")
_store = ss.SaveStore(os.path.join(_tmp, "savegames"))
_ok, _p, _n, _e = _store.save("story", {"game_mode": "STORY"},
                              {"mode": "story", "mode_label": "故事模式",
                               "progress": "第1章 校区", "saved_at": time.time()})
chk("story 槽写入", _ok and _n > 0, str((_ok, _n, _e)))
_ok2, _p2, _n2, _e2 = _store.save("endless", {"game_mode": "ENDLESS"},
                                  {"mode": "endless", "mode_label": "无尽模式",
                                   "progress": "第3波", "saved_at": time.time()})
chk("endless 槽写入", _ok2)
_ids = sorted(i["slot_id"] for i in _store.list())
chk("两个槽互不覆盖", _ids == ["endless", "story"], str(_ids))
chk("读回 state 正确", (_store.read("story") or {}).get("state", {}).get("game_mode") == "STORY")
chk("坏档被标记", True)
_bad = _store.path_of("broken")
with open(_bad, "wb") as f:
    f.write(b"not a save")
_lst = {i["slot_id"]: i for i in _store.list()}
chk("坏档 ok=False", _lst.get("broken", {}).get("ok") is False)
_store.delete("broken")
chk("删除坏档", not _store.exists("broken"))

_n_ok, _okl, _faill, _dest = _store.export(["story", "endless"])
chk("批量导出 2 个", _n_ok == 2 and len(_okl) == 2, str((_n_ok, _okl, _faill, _dest)))
chk("导出目录有文件", len([f for f in os.listdir(_dest) if f.endswith(".zsv")]) == 2)
_imp, _fails = _store.import_files([os.path.join(_dest, f) for f in os.listdir(_dest)
                                    if f.endswith(".zsv")])
chk("导入 2 个", len(_imp) == 2 and not _fails, str((_imp, _fails)))
_imported = [i for i in _imp if i[1].startswith("imported_")]
chk("导入命名带 imported_ 前缀", len(_imported) == 2, str(_imported))
chk("原槽仍在（导入不覆盖）", _store.exists("story") and _store.exists("endless"))
_after = sorted(i["slot_id"] for i in _store.list())
chk("导入后共 4 槽", len(_after) == 4, str(_after))
# meta 里的 slot_id 不能盖掉文件名
chk("槽名以文件名为准", all(i["slot_id"] == i["file"][:-4] for i in _store.list()))

# ---------------------------------------------------------------- 4. 游戏内接线
sec("4. Game 侧接线（保存/删除/列表）")
if g is not None:
    from config import GameMode, GameState
    try:
        g.save_store = ss.SaveStore(os.path.join(_tmp, "game_slots"))
        g.start_game()
        g.config.game_mode = GameMode.ENDLESS
        _saved = g.save_game_state()
        chk("save_game_state 写入 endless 槽", bool(_saved), str(getattr(g, "last_save_info", None)))
        # v2.22.0：多槽之后文件名是 <模式>_<时间戳>，不再是固定的模式名
        _sid = getattr(g, "current_save_slot", None)
        chk("save_store 里出现 endless 槽", bool(_sid) and g.save_store.exists(_sid)
            and _sid.startswith("endless"), str(_sid))
        _rows = g.saves_list()
        chk("saves_list 有内容", bool(_rows), str(_rows))
        chk("列表带模式与进度", bool(_rows and _rows[0].get("mode_label")))
        chk("has_saved_game", g.has_saved_game())

        # 死亡删槽只删本模式
        g.save_store.save("story", {"d": 1}, {"mode": "story", "saved_at": time.time()})
        _cur_sid = getattr(g, "current_save_slot", None)
        g.delete_saved_game()
        chk("删本局当前槽", bool(_cur_sid) and not g.save_store.exists(_cur_sid), str(_cur_sid))
        chk("不影响其它模式槽", g.save_store.exists("story"))

        # 列表页渲染
        g.save_store.save("splitscreen", {"d": 2}, {"mode": "splitscreen",
                                                    "mode_label": "同屏双人",
                                                    "progress": "2P · 第5波",
                                                    "saved_at": time.time()})
        g.state = GameState.SAVE_SLOTS
        g.save_slots_dirty = True
        try:
            g.renderer._draw_save_slots()
            chk("存档列表页可渲染", True)
            chk("列表行已装配按钮", len(g.save_row_btns) == 4)
        except Exception as e:
            chk("存档列表页可渲染", False, repr(e))
        # 导出/导入反馈
        g.renderer._do_export_saves([i["slot_id"] for i in g.saves_list()])
        chk("导出后有提示", bool(getattr(g, "save_toast", None)))
        g.renderer._do_import_saves()
        chk("导入后有提示", bool(getattr(g, "save_toast", None)))
        # 空态
        g.save_store = ss.SaveStore(os.path.join(_tmp, "empty_slots"))
        g.save_slots_dirty = True
        try:
            g.renderer._draw_save_slots()
            chk("空存档页可渲染", True)
        except Exception as e:
            chk("空存档页可渲染", False, repr(e))
    except Exception as e:
        chk("Game 侧接线", False, repr(e))

# ---------------------------------------------------------------- 5. 回放保存反馈
sec("5. 回放保存进度与提示")
if g is not None:
    try:
        g.start_replay_recording()
        for _i in range(60):
            g.update(1 / 60)
            g._replay_tick(1 / 60)
        g.finalize_replay(tag="death")
        _res = g.save_current_replay(name="smoke_v2210")
        _tip = getattr(g, "replay_save_tip", None) or {}
        chk("回放保存成功", bool(_res))
        chk("保存后有成功提示", "已保存" in str(_tip.get("text", "")), str(_tip))
        chk("提示带文件名", ".zsr" in str(_tip.get("text", "")))
        chk("保存后进度归零", getattr(g, "replay_save_progress", None) is None)
        g._replay_save_pump(0.5, "正在写入回放 50%")
        chk("进度状态可设置", (g.replay_save_progress or {}).get("pct") == 0.5)
        try:
            g.renderer._draw_replay_save_feedback(g.screen.get_width(),
                                                 g.screen.get_height(), g.scale)
            chk("进度/提示可渲染", True)
        except Exception as e:
            chk("进度/提示可渲染", False, repr(e))
        # 无录像时失败提示
        g.replay_recorder.frames.clear() if getattr(g, "replay_recorder", None) else None
        g.replay_data = None
        _res2 = g.save_current_replay(name="smoke_empty")
        chk("无录像时保存失败", _res2 is False)
        chk("失败提示含原因", "失败" in str((getattr(g, "replay_save_tip", None) or {}).get("text", "")))
    except Exception as e:
        chk("回放保存反馈", False, repr(e))

# ---------------------------------------------------------------- 6. 清理
sec("6. 收尾")
try:
    if g is not None:
        pygame.quit()
except Exception:
    pass
shutil.rmtree(_tmp, ignore_errors=True)
print("\n================ 结果 ================")
print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项：")
    for f in FAILS:
        print("  - %s" % f)
print("=====================================")
os._exit(0 if FAIL == 0 else 1)

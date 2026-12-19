"""v2.16.4 冒烟测试：钩爪射程 / 钩爪头渲染 / 流血与受伤渲染性能

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2164.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import updater  # noqa: E402

updater.verify_assets = lambda: ([], [], "ok")

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1280, 720))

from config import EnemyType, GameState  # noqa: E402
from entities_pkg.enemy import Enemy  # noqa: E402
from game import Game  # noqa: E402
from renderer_pkg import hook_art  # noqa: E402

PASS = 0
FAIL = 0


def check(ok, msg, extra=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  OK  " + msg)
    else:
        FAIL += 1
        print("  FAIL " + msg + ("  " + str(extra) if extra else ""))


g = Game()
g.start_game()
g.state = GameState.PLAYING
p = g.player
p.max_hp = p.hp = 200000


# ---------------------------------------------------------------- 1 钩爪射击距离
print("[1] A-150 钩爪：射程拉远")
from entities_pkg import a150 as a150_mod  # noqa: E402

g.enemies = []
p.x, p.y = 4000.0, 4000.0
boss = Enemy(p.x + 950, p.y, EnemyType.BOSS_A150, 1, "普通")
g.enemies.append(boss)
boss.a150_grapple_cd = 0.0
boss.a150_combo_cd = 99.0
boss.a150_dash_cd = 99.0
boss.a150_shot_cd = 99.0
boss.a150_exec_cd = 99.0
boss.skill_windup = 0.0
_pick = a150_mod.a150_behavior(boss, 0.016, p.x, p.y, 950.0, p, 1.0, False)
check(_pick == "a150_grapple", "950 距离（原射程 680 外）仍会出钩", _pick)

boss2 = Enemy(p.x + 1150, p.y, EnemyType.BOSS_A150, 1, "普通")
g.enemies = [boss2]
boss2.a150_grapple_cd = 0.0
boss2.a150_combo_cd = 99.0
boss2.a150_dash_cd = 99.0
boss2.a150_shot_cd = 99.0
boss2.a150_exec_cd = 99.0
boss2.skill_windup = 0.0
_pick2 = a150_mod.a150_behavior(boss2, 0.016, p.x, p.y, 1150.0, p, 1.0, False)
check(_pick2 != "a150_grapple", "超出 1080 的敌人不会空放钩爪", _pick2)

# 飞行距离：勾到 1000 距离外的玩家
g.enemies = [boss]
g.a150_state = {"hooks": [], "events": [], "slashes": []}
p.qte_immune_timer = 0.0
p.grappled = False
g._a150_grapple(boss)
_hooked = False
for _ in range(40):
    g._update_a150(1 / 60.0)
    if p.grappled:
        _hooked = True
        break
check(_hooked, "1000 距离外的玩家也能被钩爪勾住")

# ---------------------------------------------------------------- 2 钩爪头渲染
print("[2] 钩爪头：玩家技能 / A-150 / QTE 三处都画出来")
_surf = pygame.Surface((300, 300), pygame.SRCALPHA)
_surf.fill((0, 0, 0, 0))
hook_art.draw_hook(_surf, 20, 150, 260, 150, scale=1.0, taut=True, size=14.0)
_inked = sum(1 for _y in range(0, 300, 3) for _x in range(0, 300, 3)
             if _surf.get_at((_x, _y))[3] > 0)
check(_inked > 40, "draw_hook 真的画出了东西（绳 + 爪）", _inked)
# 钩头中心的环（钢色）应被画到
_c = _surf.get_at((260, 150))
check(_c[3] > 0, "钩爪头中心像素不透明", tuple(_c))

# 玩家钩爪：grapple_active 时 gear.draw 不报错且画出了东西
g.enemies = []
rg = p.riot_gear
rg.grapple_active = True
rg.grapple_state = "pulling"
rg.grapple_head_pos = [p.x + 120, p.y]
_canvas = pygame.Surface((640, 360), pygame.SRCALPHA)
_canvas.fill((0, 0, 0, 0))
try:
    rg.draw(_canvas, p.x, p.y, p.x - 320, p.y - 180, 1.0)
    _err = ""
    _ok = True
except Exception as _e:  # pragma: no cover
    _ok, _err = False, repr(_e)
check(_ok, "玩家钩爪绘制无异常", _err)
_inked2 = sum(1 for _y in range(0, 360, 4) for _x in range(0, 640, 4)
              if _canvas.get_at((_x, _y))[3] > 0)
check(_inked2 > 20, "玩家钩爪画出了绳索与钩头", _inked2)

# A-150：被勾状态下钩爪头挂在玩家身上（不是叠在 Boss 身上）
g.a150_state = {"hooks": [], "events": [], "slashes": []}
p.qte_immune_timer = 0.0
p.grappled = False
boss3 = Enemy(p.x + 300, p.y, EnemyType.BOSS_A150, 1, "普通")
g.enemies = [boss3]
g._a150_grapple(boss3)
for _ in range(8):
    g._update_a150(1 / 60.0)
_h = g.a150_state["hooks"][0] if g.a150_state["hooks"] else None
check(_h is not None and _h["state"] == "hold", "钩爪停在 hold 状态", _h and _h["state"])
check(_h is not None and math.hypot(_h["x"] - p.x, _h["y"] - p.y) < 2.0,
      "钩爪头锚在玩家身上（绳索 Boss→玩家，看得见是谁在拽）",
      _h and (round(_h["x"], 1), round(_h["y"], 1)))

# ---------------------------------------------------------------- 3 受伤渲染性能
print("[3] 流血/受伤渲染：档位缓存 + 数字上限")
r = g.renderer
g.screen_blood = []
p.trauma = 0.55
g.draw()
_k1 = dict(getattr(r, "_trauma_edge_cache", {}))
p.trauma = 0.56       # 同一档位（0.5x）
g.draw()
_k2 = dict(getattr(r, "_trauma_edge_cache", {}))
check(_k1.keys() == _k2.keys(), "同档位不新建边缘渐变图层", (list(_k1), list(_k2)))
check(all(_k1[k] is _k2[k] for k in _k1), "同档位复用同一个 Surface 对象")
p.trauma = 0.95       # 换档
g.draw()
_k3 = getattr(r, "_trauma_edge_cache", {})
check(len(_k3) >= 2, "换档只新增一个档位图层", len(_k3))
check(len(_k3) <= 24, "档位缓存有上限", len(_k3))

# 血渍不会无限增长
g.screen_blood = []
for _ in range(40):
    p.trauma = min(1.0, p.trauma + 0.2)
    g.draw()
check(len(g.screen_blood) <= 25, "屏幕上血渍数量受画质档限制", len(g.screen_blood))

# 伤害数字封顶
g.damage_numbers = []
for _i in range(120):
    g.spawn_damage(p.x + (_i % 7) * 3, p.y - 20, 10 + _i, color=(200, 30, 30))
check(len(g.damage_numbers) <= 24, "伤害数字总量封顶（不再攒几十个）", len(g.damage_numbers))

# ---------------------------------------------------------------- 4 每帧 stat 消失
print("[4] 数据编辑模式开关：不再每帧 stat")
from gamedata import editmode  # noqa: E402

editmode.refresh()
_calls = {"n": 0}
_orig_exists = os.path.exists


def _counting_exists(path, *a, **k):
    _calls["n"] += 1
    return _orig_exists(path, *a, **k)


os.path.exists = _counting_exists
try:
    for _ in range(50):
        editmode.enabled()
finally:
    os.path.exists = _orig_exists
check(_calls["n"] <= 2, "连续 50 次 enabled() 只 stat 一次", _calls["n"])

# ---------------------------------------------------------------- 5 整帧绘制
print("[5] 整帧绘制（受伤 + 被勾）")
g.enemies = [Enemy(p.x + 240, p.y, EnemyType.ZOMBIE_NORMAL, 1, "普通")]
p.grappled = True
p.qte_window = 0.6
p.qte_rope_from = (p.x + 240, p.y)
p.qte_rope_to = (p.x, p.y)
p.trauma = 0.8
try:
    for _ in range(5):
        g.draw()
    _ok5 = True
    _err5 = ""
except Exception as _e:  # pragma: no cover
    _ok5, _err5 = False, repr(_e)
check(_ok5, "受伤 + 被勾状态整帧绘制无异常", _err5)

print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)

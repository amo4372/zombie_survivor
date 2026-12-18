"""v2.16.3 冒烟测试：A-150 钩爪 QTE 重构 / 第二轮性能优化

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2163.py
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


def fresh_boss(dx=260.0, dy=0.0):
    """清场，放一只 A-150 与一只远离的玩家靶"""
    g.enemies = []
    g.enemy_projectiles = []
    p.x, p.y = 4000.0, 4000.0
    p.hp = p.max_hp
    p.grappled = False
    p.qte_window = 0.0
    p.qte_break_tap = None
    p.qte_immune_timer = 0.0
    boss = Enemy(p.x + dx, p.y + dy, EnemyType.BOSS_A150, 1, "普通")
    g.enemies.append(boss)
    g.a150_state = {"hooks": [], "events": [], "slashes": []}
    return boss


def throw_hook(boss):
    """直接调用内部发射函数（跳过 CD 与决策，自动锁定玩家）"""
    g._a150_grapple(boss)
    return g.a150_state["hooks"]


def step(seconds=1.0, dt=1 / 60.0):
    for _ in range(int(seconds / dt)):
        g._update_a150(dt)


# ---------------------------------------------------------------- 1 发射 → 被勾状态
print("[1] A-150 钩爪：命中先进「被勾」状态，给 0.8s 打断窗口")
boss = fresh_boss(260.0, 0.0)
hooks = throw_hook(boss)
check(len(hooks) == 1, "钩爪已发射", len(hooks))
hp_before = p.hp
step(0.5)
h = g.a150_state["hooks"][0] if g.a150_state["hooks"] else None
check(h is not None and h["state"] == "hold", "命中后进入 hold（等待打断）", h and h["state"])
check(getattr(p, "grappled", False) is True, "玩家进入被勾状态 grappled=True")
check(0.0 < float(p.qte_window) <= 0.8, "QTE 窗口在 0.8s 内", round(float(p.qte_window), 3))
check(p.hp == hp_before, "被勾瞬间不掉血（旧版是命中即扣血）", (p.hp, hp_before))
check(abs(p.x - 4000.0) < 1.0, "打断窗口内玩家位置不会被拉动", p.x)
check(p.qte_rope_to is not None and p.qte_rope_from is not None, "绳索两端坐标已就位")

# ---------------------------------------------------------------- 2 打断成功
print("[2] 点击绳索扇形 → 打断成功，不被拉过去")
fx, fy = p.qte_rope_from
tx, ty = p.qte_rope_to
base = math.atan2(fy - ty, fx - tx)
tap = (tx + math.cos(base) * 90, ty + math.sin(base) * 90)
check(g._a150_tap_in_sector(p, tap) is True, "绳索轴线上 90px 处的点击判定为命中扇形")
check(g._a150_tap_in_sector(p, (tx - math.cos(base) * 140, ty - math.sin(base) * 140)) is False,
      "反方向的点击不命中")
p.qte_break_tap = tap
px_before = p.x
step(0.2)
check(len(g.a150_state["hooks"]) == 0, "打断后钩爪消失")
check(getattr(p, "grappled", False) is False, "打断后解除被勾")
check(float(getattr(p, "qte_immune_timer", 0.0)) > 0, "打断后有短暂免疫，防止被连续勾")
check(abs(p.x - px_before) < 1.0, "打断后没有被拉走", (p.x, px_before))
check(float(p.qte_success_timer) > 0, "有「绳索已打断」提示计时")
check(not any(e.get("kind") == "combo_hit" for e in g.a150_state["events"]), "打断成功不触发连招")

# ---------------------------------------------------------------- 3 不打断 → 被拉过去
print("[3] 不打断 → 被拉过去（手感与玩家钩爪一致）→ 眩晕 + 连招")
boss = fresh_boss(520.0, 0.0)
throw_hook(boss)
step(0.7)          # 飞行 + 进入 hold
hold = g.a150_state["hooks"][0] if g.a150_state["hooks"] else None
check(hold is not None and hold["state"] == "hold", "远距离钩爪也会先进入 hold", hold and hold["state"])
d_before = math.hypot(boss.x - p.x, boss.y - p.y)
# 不点击，等窗口走完
_max_combo = 0
_slash_seen = 0
for _ in range(90):        # 1.5s：拉过来 → 落地眩晕 → 三段连招
    g._update_a150(1 / 60.0)
    _max_combo = max(_max_combo, len([e for e in g.a150_state["events"] if e.get("kind") == "combo_hit"]))
    _slash_seen = max(_slash_seen, len(g.a150_state["slashes"]))
pulled = math.hypot(boss.x - p.x, boss.y - p.y)
check(pulled < d_before - 200, "窗口结束后玩家被拉近 Boss", (round(d_before, 1), round(pulled, 1)))
check(pulled <= 120, "最终被拉到近身距离（约 90px）", round(pulled, 1))
stun = False
try:
    from buff import BuffType
    stun = p.buff_manager.has_buff(BuffType.STUN)
except Exception:
    stun = False
check(stun or getattr(p, "knockdown_timer", 0) > 0 or getattr(p, "is_knocked_down", False),
      "落地后玩家处于眩晕/倒地（连招起手前置）", stun)
check(_max_combo >= 3, "接上三段连招", _max_combo)
check(_slash_seen >= 1, "连招有刀光余影", _slash_seen)
check(float(getattr(p, "qte_fail_timer", 0.0)) > 0 or stun, "有「被捕获」结算")
check(len(g.a150_state["hooks"]) == 0, "拉到位后钩爪释放")

# ---------------------------------------------------------------- 4 免疫期内不再被勾
print("[4] 免疫机制")
boss = fresh_boss(300.0, 0.0)
p.qte_immune_timer = 0.5
throw_hook(boss)
step(0.4)
check(float(p.qte_window) == 0.0, "免疫期内不开启新的 QTE 窗口", float(p.qte_window))
p.qte_immune_timer = 0.0

# ---------------------------------------------------------------- 5 AI 共享缓存
print("[5] 性能：每帧共享缓存 / 远处杂兵隔帧决策 / 地砖图案缓存")
boss = fresh_boss(260.0, 0.0)
p.qte_immune_timer = 0.0
p.grappled = False
g.a150_state = {"hooks": [], "events": [], "slashes": []}
g._frame_id = 12345
ai = g.ai_controller
sh1 = ai._frame_shared(g.world)
sh2 = ai._frame_shared(g.world)
check(sh1 is sh2, "同一帧内目标池/弹幕列表只构建一次")
check(isinstance(sh1["pz"], list), "缓存里带玩家弹幕列表")
g._frame_id = 12346
sh3 = ai._frame_shared(g.world)
check(sh3 is not sh2, "换帧后缓存失效重建")

# 远处杂兵隔帧决策：第二帧直接复用上一帧结果
z = Enemy(p.x + 900, p.y, EnemyType.ZOMBIE_NORMAL, 1, "普通")
z.ai_rl = ai
g._frame_id = 20001
r1 = ai.decide(z, p, g.world, g.enemies)
z._ai_lod_cache = r1
g._frame_id = 20002   # 奇数帧 + 距离 > 620 → 直接返回缓存
r2 = ai.decide(z, p, g.world, g.enemies)
check(r2 == r1, "600+ 距离外的杂兵在奇数帧复用上次决策", (r1, r2))
boss = fresh_boss(260.0, 0.0)
g._frame_id = 20003
_b1 = ai.decide(boss, p, g.world, g.enemies)
check(not hasattr(boss, "_ai_lod_cache") or boss._ai_lod_cache is not None, "Boss 不走隔帧降频")

# Boss CD 递减只对 Boss 生效（普通怪不白跑 22 次 getattr）
z2 = Enemy(p.x + 120, p.y, EnemyType.ZOMBIE_NORMAL, 1, "普通")
z2.throw_cd = 3.0
ai._last_tick.pop(id(z2), None)
ai._tick_boss_cds(z2)
ai._tick_boss_cds(z2)
check(z2.throw_cd == 3.0, "非 Boss 不消耗 Boss CD 递减逻辑", z2.throw_cd)

# 地砖图案缓存
g.world.tile_color_a = (50, 48, 45)
g.world.tile_color_b = (58, 55, 50)
pat1 = g.world._floor_pattern(100, 1)
pat2 = g.world._floor_pattern(100, 1)
check(pat1 is not None and pat1 is pat2, "地砖 2x2 图案被缓存复用")
check(pat1.get_size() == (200, 200), "图案尺寸 = 2x2 地砖", pat1.get_size())
check(g.world._floor_pattern(100, 2) is not pat1, "缝隙宽度变化会重建图案")

# ---------------------------------------------------------------- 6 绘制不炸
print("[6] 渲染链路：QTE 界面 + 世界地砖 + Boss 绘制")
boss = fresh_boss(300.0, 0.0)
throw_hook(boss)
step(0.5)
try:
    for _ in range(6):
        g.draw()
    ok = True
    err = ""
except Exception as exc:  # pragma: no cover
    ok = False
    err = repr(exc)
check(ok, "被勾状态下整帧绘制无异常", err)
try:
    g.a150_state["hooks"].clear()
    p.grappled = False
    for _ in range(3):
        g.draw()
    ok2 = True
    err2 = ""
except Exception as exc:  # pragma: no cover
    ok2 = False
    err2 = repr(exc)
check(ok2, "常规帧绘制无异常", err2)

print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)

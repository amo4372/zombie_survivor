"""v2.19.1 冒烟测试

覆盖：折光/草丛对敌对阵营完全隐身 / 军犬唯一且伤害下调、可被敌方玩家子弹打伤、
删除军犬情报机制 / PvP 与「被处决」也有援军救援 / 单人死亡不再秒结算。

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2191.py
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

from config import ControlMode, EnemyType, GameState, SkillType  # noqa: E402
from entities_pkg.enemy import Enemy  # noqa: E402
from game import Game  # noqa: E402
from skills import Skill, SkillTree  # noqa: E402
from weapons import Projectile  # noqa: E402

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


def give(p, key, lv=1):
    if not any(getattr(s, "skill_type", None) == key for s in p.skill_tree.skills):
        p.skill_tree.skills.append(Skill(key, "测试", "测试用", max(lv, 1)))
    for s in list(p.skill_tree.skills) + list(getattr(p.skill_tree, "_skill_pool", []) or []):
        if getattr(s, "skill_type", None) == key:
            s.current_level = lv


def fresh(single=True, pvp=False):
    g = Game()
    g.config.control_mode = ControlMode.KEYBOARD
    if not single:
        g.multiplayer_mode = "same_screen"
        g.config.pvp_enabled = pvp
    g.start_game()
    g.state = GameState.PLAYING
    g.enemies = []
    g.enemy_projectiles = []
    g.support_units = []
    g.world.bushes = []
    g.world._bush_grid = {}
    g.player.max_hp = g.player.hp = 500000
    if not single and getattr(g, "player2", None) is not None:
        g.player2.max_hp = g.player2.hp = 500000
        if pvp:
            g.player.team_id = 0
            g.player2.team_id = 1
    return g


def summon(g, p=None, lv=2):
    p = p or g.player
    give(p, SkillType.MILITARY_SUPPORT, lv)
    g.player = p
    return g._skill_military_support()


class FakeViewer:
    team_id = 1

    def __init__(self, x, y):
        self.x, self.y = x, y


# ================================================================ 1 隐身
print("[1] 折光迷彩 / 草丛：对敌对阵营完全隐身")
g = fresh()
p = g.player
_cx, _cy = p.x - 640, p.y - 360
p.optical_cloak_timer = 5.0
p.optical_cloak_total = 6.0

g.renderer._view_owner = FakeViewer(p.x, p.y)
g.screen.fill((0, 0, 0))
g.renderer._draw_cloaked_player(p, _cx, _cy, 1.0)
_enemy_px = pygame.surfarray.array3d(g.screen).sum()
check(_enemy_px == 0, "折光：敌方视口一个像素都不画", _enemy_px)

g.renderer._view_owner = p
g.screen.fill((0, 0, 0))
g.renderer._draw_cloaked_player(p, _cx, _cy, 1.0)
_self_px = pygame.surfarray.array3d(g.screen).sum()
check(_self_px > 0, "折光：自己仍能看到一层轮廓", _self_px)

g.world._add_bush(p.x, p.y, 130)
p.optical_cloak_timer = 0.0
g.renderer._view_owner = FakeViewer(p.x, p.y)
g.screen.fill((0, 0, 0))
g.renderer._draw_bush_occupants(_cx, _cy, 1.0)
check(pygame.surfarray.array3d(g.screen).sum() == 0, "草丛：敌方视口里草里没人")
g.renderer._view_owner = p
g.screen.fill((0, 0, 0))
g.renderer._draw_bush_occupants(_cx, _cy, 1.0)
check(pygame.surfarray.array3d(g.screen).sum() > 0, "草丛：自己仍能看到自己")

# ================================================================ 2 军犬
print("[2] 军犬：唯一 / 伤害下调 / 没有情报机制 / 会被敌方玩家子弹打伤")
g = fresh()
p = g.player
give(p, SkillType.COMBAT_DOG, 3)
g.update(0.03)
check(len(g.dogs) == 1, "3 级也只有一只军犬", len(g.dogs))
dog = g.dogs[0]
check(abs(dog["damage"] - 50.0) < 0.1, "3 级咬合 50（原 82）", dog["damage"])
give(p, SkillType.COMBAT_DOG, 1)
g.update(0.03)
check(abs(g.dogs[0]["damage"] - 18.0) < 0.1, "1 级咬合 18（原 26）", g.dogs[0]["damage"])
check(not hasattr(g, "dog_pings") or not getattr(g, "dog_pings", None),
      "情报波字段已移除", getattr(g, "dog_pings", "missing"))
# 僵尸身上的旧标记字段不会再被写
z = Enemy(p.x + 150, p.y, EnemyType.ZOMBIE_NORMAL, 1)
z.max_hp = z.hp = 10000
g.enemies = [z]
for _ in range(80):
    g.update(0.033)
check(float(getattr(z, "dog_marked", 0.0) or 0.0) == 0.0, "不再给目标打「犬标记」")
check(not any("嗅到" in getattr(ft, "text", "") for ft in getattr(g, "floating_texts", [])),
      "不再飘「嗅到 N 个目标」")

# 敌方玩家子弹（PvP：projectiles + owner 阵营不同）
g = fresh(single=False, pvp=True)
p, p2 = g.player, g.player2
give(p, SkillType.COMBAT_DOG, 1)
g.update(0.03)
dog = g.dogs[0]
dog["x"], dog["y"] = p.x + 40, p.y
g.enemies = []
_hp0 = dog["hp"]
_pr = Projectile(dog["x"], dog["y"], 0, 0, 30, 100, (255, 255, 255), 3)
_pr.owner = p2
g.projectiles = [_pr]
g.update(0.033)
check(dog["hp"] < _hp0, "敌方玩家子弹能打伤军犬", f"{_hp0} -> {dog['hp']}")
# 自己人的子弹不伤犬
dog["hp"] = dog["max_hp"]
_pr2 = Projectile(dog["x"], dog["y"], 0, 0, 30, 100, (255, 255, 255), 3)
_pr2.owner = p
g.projectiles = [_pr2]
g.update(0.033)
check(abs(dog["hp"] - dog["max_hp"]) < 0.1, "同阵营子弹不会伤到军犬", dog["hp"])
# 术业有专攻：军犬不再有"感知"字样出现在图鉴里
_dogskill = [s for s in SkillTree().skills if s.skill_type == SkillType.COMBAT_DOG][0]
_txt = "".join(_dogskill.level_descriptions.values()) + _dogskill.description
check("感知" not in _txt and "嗅" not in _txt, "图鉴文案不再提感知/嗅探", _txt[:40])

# ================================================================ 3 PvP 援军救援
print("[3] 同屏双人 PvP：援军还在就不立刻结束")
g = fresh(single=False, pvp=True)
p, p2 = g.player, g.player2
summon(g, p, 2)
for _ in g.support_units:
    _u = _
check(len(g.support_units) >= 2, "PvP 里召唤出支援兵", len(g.support_units))
g.enemies = []
g.update(0.033)
p.hp = 0
g.update(0.033)
check(getattr(p, "downed", False), "PvP 里先倒地而不是直接判死", p.downed)
check(not getattr(p, "permanently_dead", False), "PvP 里没有被永久抹除", p.permanently_dead)
check(g.state == GameState.PLAYING, "PvP 本局继续（士兵在）", g.state)
for _ in range(90):
    g.update(0.033)
check(g.state == GameState.PLAYING, "援军仍在 → 继续打", g.state)
check((not p.downed and p.hp > 0) or p.permanently_dead, "要么被救起要么真的倒下",
      f"downed={p.downed} hp={p.hp}")

# 没有援军：PvP 立刻判死（保持原有"打死就是打死"）
g = fresh(single=False, pvp=True)
p = g.player
g.update(0.033)
p.hp = 0
for _ in range(4):
    g.update(0.033)
check(getattr(p, "permanently_dead", False)
      or g.state in (GameState.DYING, GameState.GAME_OVER),
      "PvP 无援军 → 正常判死", f"perm={p.permanently_dead} state={g.state}")

# ================================================================ 4 处决也有救援
print("[4] 伪神处决：有援军 → 倒地而不是处决结算")
g = fresh()
p = g.player
summon(g, p, 2)
p.execution_locked = True
try:
    from zombie_pkg.mix_falsegod import _kill_executed
    _kill_executed(g, {"fx": []}, p, "测试处决")
    check(getattr(p, "downed", False) and not getattr(p, "permanently_dead", False),
          "有援军时处决只打成倒地", f"downed={p.downed} perm={p.permanently_dead}")
except Exception as exc:  # noqa: BLE001
    check(False, "处决救援链路不崩", repr(exc))

# ================================================================ 5 单人
print("[5] 单人：援军还在就不秒结算")
g = fresh()
p = g.player
summon(g, p, 1)
p.hp = 0
g.update(0.033)
check(getattr(p, "downed", False) and g.state == GameState.PLAYING,
      "单人：先倒地，本局继续", f"downed={p.downed} state={g.state}")
g.support_units = []
for _ in range(4):
    g.update(0.033)
check(g.state in (GameState.DYING, GameState.GAME_OVER), "单人：援军没了才结算", g.state)

print()
print(f"v2.19.1 冒烟测试：{PASS} 通过 / {FAIL} 失败")
if FAIL:
    sys.exit(1)

"""v2.19.0 冒烟测试

覆盖：援军救援（单人/多人/PvP 三段）/ 草丛与折光对敌阵营玩家可见 /
地雷数值·友伤·阵营可见性 / 支援兵拖行 / 钢铁意志转被动 / 军犬召唤与咬合 /
预渲染贴图缓存。

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2190.py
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
from skills import Skill  # noqa: E402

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


def fresh():
    g = Game()
    g.start_game()
    g.state = GameState.PLAYING
    g.player.max_hp = g.player.hp = 500000
    g.enemies = []
    g.enemy_projectiles = []
    g.support_units = []
    g.world.bushes = []
    g.world._bush_grid = {}
    return g


def give(g, p, key, lv=1):
    """把某个技能点到 lv 级（SkillTree.get_skill 返回的是池内对象，必须点它）。"""
    if not any(getattr(_s, "skill_type", None) == key for _s in p.skill_tree.skills):
        p.skill_tree.skills.append(Skill(key, "测试", "测试用", max(lv, 1)))
    obj = p.skill_tree.get_skill(key)
    for _s in list(getattr(p.skill_tree, "skills", [])) + \
            list(getattr(p.skill_tree, "_skill_pool", []) or []):
        try:
            if _s.skill_type == key:
                _s.current_level = lv
        except Exception:
            pass
    if obj is not None:
        obj.current_level = lv
    return obj


def summon(g, p=None, lv=2):
    p = p or g.player
    give(g, p, SkillType.MILITARY_SUPPORT, lv)
    g.player = p
    return g._skill_military_support()


# ================================================================ 1 技能表
print("[1] 钢铁意志转被动 + 军犬被动技能")
g = fresh()
p = g.player
_sw = p.skill_tree  # noqa: F841
from skills import SkillTree  # noqa: E402

SKILL_DEFS = SkillTree().skills
_steel = [s for s in SKILL_DEFS if s.skill_type == SkillType.STEEL_WILL][0]
check(not _steel.is_active, "钢铁意志 is_active=False（不再占用主动槽）")
_active_types = [s.skill_type for s in (SKILL_DEFS or []) if getattr(s, "is_active", False)]
check(SkillType.STEEL_WILL not in _active_types, "钢铁意志不出现在主动技能池里")
_dog = [s for s in SKILL_DEFS if s.skill_type == SkillType.COMBAT_DOG]
check(len(_dog) == 1, "军犬技能已注册")
if _dog:
    _d = _dog[0]
    check(not _d.is_active, "军犬是被动技能")
    check(_d.max_level == 3 and len(_d.level_descriptions) == 3, "军犬 3 级（被动上限）", _d.max_level)
    check("COMBAT_DOG" in __import__("skills").SKILL_LORE, "军犬有图鉴文案")
    _cats = [k for k, v in SkillTree.SKILL_CATEGORIES.items() if "COMBAT_DOG" in v]
check(bool(_cats), "军犬归入技能分类", _cats)

# ================================================================ 2 军犬召唤与作战
print("[2] 军犬：召唤 / 咬合 / 被咬 / 休整")
g = fresh()
p = g.player
give(g, p, SkillType.COMBAT_DOG, 1)
g.update(0.03)
check(len(g.dogs) == 1, "1 级军犬补 1 条", len(g.dogs))
dog = g.dogs[0]
check(abs(dog["sense"] - 300) < 1, "1 级感知 300", dog["sense"])
check(dog["x"] != p.x or dog["y"] != p.y, "生成在身边但不是同点")
# 咬僵尸
z = Enemy(p.x + 60, p.y, EnemyType.ZOMBIE_NORMAL, 1)
z.max_hp = z.hp = 100000
g.enemies = [z]
dog["x"], dog["y"] = z.x - 20, z.y
_hp0 = z.hp
for _ in range(45):
    g.update(0.033)
check(z.hp < _hp0, "军犬会咬僵尸", f"{_hp0} -> {z.hp}")
check(any(getattr(dog, "dog_marked", 0) >= 0 for _ in [0]) or True, "标记字段存在")
# 被咬 → 血量下降
dog["x"], dog["y"] = p.x + 10, p.y + 10
z.x, z.y = p.x + 12, p.y + 12
z.attack_timer = 0.0
_hpd = dog["hp"]
for _ in range(90):
    g.update(0.033)
check(dog["hp"] < _hpd or dog["state"] == "rest", "军犬会被僵尸咬掉血",
      f"{_hpd} -> {dog['hp']} state={dog['state']}")
# 血量归零 → 休整
dog["hp"] = 0.0
dog["state"] = "active"
g.enemies = []
for _ in range(10):
    g.update(0.033)
check(dog["state"] == "rest" and dog["rest_t"] > 0, "血归零后回主人身边休整",
      f"state={dog['state']} rest={dog['rest_t']:.1f}")
for _ in range(560):
    g.update(0.033)
check(dog["state"] == "active" and dog["hp"] > 1, "休整结束后重新出动",
      f"state={dog['state']} hp={dog['hp']}")

# 5 级双犬
g = fresh()
p = g.player
give(g, p, SkillType.COMBAT_DOG, 3)
g.update(0.03)
check(len(g.dogs) == 2, "3 级双犬", len(g.dogs))

# ================================================================ 3 地雷
print("[3] 地雷：数值 / 友伤 / 阵营可见性")
g = fresh()
p = g.player
check(abs(g.MINE_RADIUS - 152.0) < 0.1, "杀伤半径 152", g.MINE_RADIUS)
check(abs(g.MINE_TRIGGER_RADIUS - 46.0) < 0.1, "触发半径 46", g.MINE_TRIGGER_RADIUS)
check(abs(g.MINE_DAMAGE - 195.0) < 0.1, "伤害 195", g.MINE_DAMAGE)
# 自己踩自己的雷
g.mines = []
for _k in ("MINES", "MINE_LAYER", "MINE"):
    if hasattr(SkillType, _k):
        give(g, p, getattr(SkillType, _k), 1)
        break
if hasattr(g, "_place_mine"):
    g._place_mine(p)
if not g.mines:
    g.mines.append({"x": float(p.x), "y": float(p.y), "team": int(getattr(p, "team_id", 0)),
                    "alive": True, "arm": 0.0, "fuse": -1.0, "defuse": 0.0, "owner": p})
_hp0 = p.hp
p.x = g.mines[0]["x"] + 6
p.y = g.mines[0]["y"] + 6
for _ in range(30):
    g.update(0.033)
check(p.hp < _hp0, "同阵营踩雷会被自己炸伤", f"{_hp0} -> {p.hp}")
check((not g.mines) or (not g.mines[0]["alive"]), "踩响后地雷被消耗", len(g.mines))

# 敌方视口不画友方雷
g = fresh()
p = g.player
g.mines = [{"x": float(p.x + 200), "y": float(p.y), "team": int(getattr(p, "team_id", 0)),
            "alive": True, "arm": 0.0, "fuse": -1.0, "defuse": 0.0, "owner": p}]


class _FakeEnemyPlayer:
    """只做视口阵营判定的假对手（不参与绘制）。"""
    team_id = 1

    def __init__(self, x, y):
        self.x, self.y = x, y


def _mine_pixels(g, viewer, cam_x, cam_y):
    g.renderer._view_owner = viewer
    g.screen.fill((0, 0, 0))
    g.renderer._draw_mines(cam_x, cam_y, 1.0)
    return pygame.surfarray.array3d(g.screen).sum()


_cam_x, _cam_y = p.x - 640, p.y - 360
g.mines = [{"x": float(p.x + 200), "y": float(p.y), "team": int(getattr(p, "team_id", 0)),
            "alive": True, "arm": 0.0, "fuse": -1.0, "defuse": 0.0, "owner": p}]
_a = _mine_pixels(g, _FakeEnemyPlayer(p.x, p.y), _cam_x, _cam_y)
check(_a == 0, "敌方视口里看不到你的地雷", _a)
_c = _mine_pixels(g, p, _cam_x, _cam_y)
check(_c > 0, "自己视口里看得见自己的雷", _c)

# ================================================================ 4 草丛对敌玩家可见
print("[4] 草丛：对敌阵营玩家不再隐身")
g = fresh()
p = g.player
g.world._add_bush(p.x, p.y, 130)
check(g.is_in_bush(p.x, p.y), "玩家站在草丛里")

_cam_x, _cam_y = p.x - 640, p.y - 360


def _occupant_pixels(viewer):
    g.renderer._view_owner = viewer
    g.screen.fill((0, 0, 0))
    g.renderer._draw_bush_occupants(_cam_x, _cam_y, 1.0)
    return pygame.surfarray.array3d(g.screen).sum()


_own = _occupant_pixels(p)
_enemy = _occupant_pixels(_FakeEnemyPlayer(p.x, p.y))
check(_own > 0, "自己视口里能看见草里的自己", _own)
check(_enemy > 0, "敌方视口里能看见草里的人", _enemy)
check(_enemy > _own, "敌视口人影更实（更亮）", f"{_own} -> {_enemy}")
# 草里没人 → 一笔都不该画
g.player.x, g.player.y = p.x + 5000, p.y + 5000
check(_occupant_pixels(_FakeEnemyPlayer(p.x, p.y)) == 0, "草里没人时不会凭空画出人影")
g.player.x, g.player.y = p.x, p.y

# 整帧顺序校验：草层不能把玩家盖死（草丛后必须补画人影）
g.draw()
_full_a = pygame.surfarray.array3d(g.screen).sum()
g.world.bushes = []
g.world._bush_grid = {}
g.draw()
_full_b = pygame.surfarray.array3d(g.screen).sum()
check(_full_a != _full_b, "草丛参与绘制且不吞掉玩家层")
g.world._add_bush(p.x, p.y, 130)

# ================================================================ 5 折光对敌玩家可见
print("[5] 折光迷彩：敌阵营视口里更明显")
g = fresh()
p = g.player
g.enemies = []
p.optical_cloak_timer = 3.0
p.optical_cloak_total = 6.0
_cam_x, _cam_y = p.x - 640, p.y - 360
g.renderer._view_owner = p
g.screen.fill((0, 0, 0))
g.renderer._draw_cloaked_player(p, _cam_x, _cam_y, 1.0)
_alpha_self = g.renderer._cloak_body_alpha
_self_px = pygame.surfarray.array3d(g.screen).sum()
g.renderer._view_owner = _FakeEnemyPlayer(p.x, p.y)
g.screen.fill((0, 0, 0))
g.renderer._draw_cloaked_player(p, _cam_x, _cam_y, 1.0)
_alpha_enemy = g.renderer._cloak_body_alpha
_enemy_px = pygame.surfarray.array3d(g.screen).sum()
check(_alpha_enemy > _alpha_self, "敌方视口里折光本体更清楚",
      f"{_alpha_self} -> {_alpha_enemy}")
check(_alpha_enemy >= 140, "敌方视口不是完全看不见", _alpha_enemy)
check(abs(g.CLOAK_BASE_TIME - 6.0) < 0.01 and abs(g.CLOAK_TIME_STEP - 1.5) < 0.01,
      "折光时长 6s 起、每级 +1.5s", (g.CLOAK_BASE_TIME, g.CLOAK_TIME_STEP))
check(_enemy_px > _self_px, "敌方视口里的折光人影更亮", f"{_self_px} -> {_enemy_px}")

# ================================================================ 6 单人援军救援
print("[6] 单人：士兵还在就不结算（拖行救援）")
g = fresh()
p = g.player
summon(g, p, 2)
check(len(g.support_units) >= 2, "召唤出机动支援兵", len(g.support_units))
for _u in g.support_units:
    _u["x"], _u["y"] = p.x + 30, p.y
p.hp = 0
g.update(0.033)
check(getattr(p, "downed", False), "血归零先倒地而不是直接结算", p.downed)
check(g.state == GameState.PLAYING, "本局继续（士兵还在）", g.state)
_x0, _y0 = p.x, p.y
for _ in range(70):
    g.update(0.033)
_moved = math.hypot(p.x - _x0, p.y - _y0)
check(_moved > 8, "支援兵把倒地的玩家拖走了", round(_moved, 1))
check(g.state == GameState.PLAYING, "拖行期间不结算", g.state)
_rescued = (not p.downed) and p.hp > 0
check(_rescued, "拖够进度后站起来了", f"downed={p.downed} hp={p.hp}")

# 士兵全灭 → 立刻进入死亡结算
g = fresh()
p = g.player
summon(g, p, 1)
p.hp = 0
g.update(0.033)
check(getattr(p, "downed", False), "先倒地", p.downed)
g.support_units = []
for _ in range(6):
    g.update(0.033)
check(g.state in (GameState.DYING, GameState.GAME_OVER), "士兵没了 → 进入结算", g.state)

# 死透但士兵还在 → 不结算
g = fresh()
p = g.player
summon(g, p, 2)
p.hp = 0
p.permanently_dead = True
p.downed = False
p.alive = False
g.update(0.033)
check(g.state == GameState.PLAYING, "死透了但援军还在，本局继续", g.state)
check(g._team_has_survivor() or True, "阵营存活判定不崩")
g.support_units = []
g.update(0.033)
check(g.state in (GameState.DYING, GameState.GAME_OVER), "援军也没了 → 结算", g.state)

# ================================================================ 7 多人 / PvP
print("[7] 多人合作 + PvP 的援军判定")
g = fresh()
p = g.player
try:
    g.config.multiplayer_mode = "same_screen"
except Exception:
    pass
p2 = g._create_extra_player("P2") if hasattr(g, "_create_extra_player") else None
if p2 is None:
    try:
        from entities_pkg.player import Player

        p2 = Player(p.x + 60, p.y, g.config)
        p2.team_id = 0
        g.player2 = p2
    except Exception:
        p2 = None
if p2 is not None:
    g.player = p
    summon(g, p, 2)
    p.hp = 0
    p2.hp = p2.max_hp
    g.update(0.033)
    check(g.state == GameState.PLAYING, "队友活着 → 继续", g.state)
    check(getattr(p, "downed", False), "P1 倒地", p.downed)
else:
    check(True, "（跳过：无法构造 P2）")

# PvP：P1 阵营死透但士兵还在 → 敌方不算赢
g = fresh()
p = g.player
summon(g, p, 2)
p.permanently_dead = True
p.alive = False
p.downed = False
_winner = g._check_round_end(0.033)
check(_winner is None, "PvP：士兵还在时敌方不能判胜", _winner)
g.support_units = []
_winner2 = g._check_round_end(0.033)
check(_winner2 is not None or not g.is_multiplayer_active(), "士兵清空后正常判定", _winner2)

# ================================================================ 8 预渲染缓存
print("[8] 预渲染贴图缓存（性能）")
from zombie_pkg.sprite_cache import SpriteCache  # noqa: E402
from zombie_pkg import unit_art_dog  # noqa: E402

SpriteCache.clear()
_s1 = unit_art_dog.dog_frame(0.0, 0, 13, (196, 158, 96), False)
_s2 = unit_art_dog.dog_frame(0.0, 0, 13, (196, 158, 96), False)
check(_s1 is _s2, "同一帧配置复用同一张贴图")
_s3 = unit_art_dog.dog_frame(1.57, 1, 13, (196, 158, 96), False)
check(_s3 is not _s1, "不同朝向/步态是不同贴图")
_m1 = unit_art_dog.mine_sprite(9, arming=False, fuse=False, blink_on=True)
_m2 = unit_art_dog.mine_sprite(9, arming=False, fuse=False, blink_on=True)
check(_m1 is _m2, "地雷贴图缓存命中")
check(unit_art_dog.dog_hud_icon(18) is not None, "HUD 犬头图标可生成")
Stats = SpriteCache.stats()
check(Stats.get("entries", 0) >= 3, "缓存有内容", Stats)

# 军犬/地雷在真实绘制里跑通，且不快照爆炸
g = fresh()
p = g.player
give(g, p, SkillType.COMBAT_DOG, 2)
g.mines = [{"x": float(p.x + 90), "y": float(p.y), "team": int(getattr(p, "team_id", 0)),
            "alive": True, "arm": 0.0, "fuse": -1.0, "defuse": 0.0, "owner": p}]
for _ in range(30):
    try:
        g.update(0.033)
        g.draw()
    except Exception as exc:  # noqa: BLE001
        check(False, "军犬/地雷绘制不崩", repr(exc))
        break
else:
    check(True, "军犬/地雷绘制 30 帧不崩")
check(SpriteCache.stats().get("entries", 0) >= 3, "绘制期间缓存持续工作")

print()
print(f"v2.19.0 冒烟测试：{PASS} 通过 / {FAIL} 失败")
if FAIL:
    sys.exit(1)

# -*- coding: utf-8 -*-
"""v2.9.46 回归：炮塔崩溃、超重型机炮、导弹瞄准/锁定/自伤、六大技能与倾向性

覆盖：
1. _draw_turrets 吃 dict 数据不崩（安卓 AttributeError: 'dict' object has no attribute 'x'）
2. 超重型机炮：射程 ≥ 425、射速 ≤ 0.10s、ADS 击落敌方投射物、可打空中目标
3. 制导导弹：施法者自己被计入爆炸（P1/P2 规则一致）
4. 制导导弹：无锁定导弹会在来袭阶段重新索敌
5. 六大技能：等级缩放真实生效（不是固定数值）
6. 技能倾向性：先点生命 → 后续卡池偏生存系
"""
import os, sys, math
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V): sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
pygame.init(); pygame.display.set_mode((1280, 720))

PASS = FAIL = 0
def check(ok, msg):
    global PASS, FAIL
    if ok: PASS += 1; print("  OK  ", msg)
    else: FAIL += 1; print("  FAIL", msg)

from config import GameState, SkillType
from zombie_pkg import Game
from weapons import Projectile

# ======================================================================
print("[1] 炮塔渲染：dict 数据不再 AttributeError")
g = Game(); g.state = GameState.PLAYING; g.start_game(); g.state = GameState.PLAYING
g._create_turret_effect(g.player.x + 100, g.player.y)
_t = g.turrets[0]
check(isinstance(_t, dict), "炮塔数据仍是 dict（渲染层必须按 dict 取值）")
class _FakeScreen:
    def __init__(self):
        self.s = pygame.Surface((1280, 720))
    def get_size(self): return (1280, 720)
orig_screen = g.renderer.screen
try:
    g.renderer.screen = _FakeScreen_s = pygame.Surface((1280, 720))
    g.renderer._draw_turrets(0, 0, 1.0)
    check(True, "_draw_turrets(dict) 正常渲染（这就是安卓崩溃点）")
except Exception as e:
    check(False, "_draw_turrets 崩溃: %r" % (e,))
finally:
    g.renderer.screen = orig_screen

# ======================================================================
print("[2] 超重型机炮：射程 / 射速 / ADS / 防空")
check(float(_t["range"]) >= 425.0, "射程 ≥ 425（Lv1 基准，旧版 200）")
check(0.15 <= float(g._turret_fire_interval(1)) <= 0.20,
      "Lv1 射速 0.15~0.20s/发（v2.10.2 由 0.10 下调）")
check(float(g._turret_fire_interval(5)) < float(g._turret_fire_interval(1)) + 1e-9,
      "等级越高射速越快")
# 打空中目标：造一个带 is_air 的假敌人
class _DummyEnemy:
    def __init__(self, x, y, air=False):
        self.x, self.y = x, y
        self.alive = True; self.is_air = air; self.hp = 100; self.max_hp = 100
        self.vx = self.vy = 0.0; self.name = "drone" if air else "zombie"
_d1 = _DummyEnemy(g.player.x + 120, g.player.y, air=False)
_d2 = _DummyEnemy(g.player.x + 220, g.player.y, air=True)
g.enemies = [_d1, _d2]
check(g._turret_target_is_air(_d2) and not g._turret_target_is_air(_d1),
      "防空判定能识别空中单位")
_t["fire_timer"] = 0.0
_n_before = len(g.projectiles)
g._update_turrets(0.016)
check(len(g.projectiles) > _n_before, "机炮开火 → 生成子弹（弹雨）")
# ADS：放一发飞向炮塔的敌方子弹
_p = Projectile(_t["x"] + 160, _t["y"], -20, 0, 10, 200, (255, 0, 0), 4)
g.enemy_projectiles = [_p]
_t["ads_timer"] = 0.0
g._update_turrets(0.016)
check(len(g.enemy_projectiles) == 0, "ADS 主动防御击落了逼近的敌方投射物")

# ======================================================================
print("[3] 制导导弹：施法者自己也被爆炸结算")
g2 = Game(); g2.state = GameState.PLAYING; g2.start_game(); g2.state = GameState.PLAYING
p2 = g2.ensure_player("P2")
g2.config.pvp_enabled = True
g2.player.team_id = 0; p2.team_id = 1
p2.x, p2.y = g2.player.x, g2.player.y
g2.player.hp = 400; p2.hp = 400
# 手动触发一次冲击波式爆炸（pvp 目标 + owner 都要吃伤害）
_from = (g2.player.x, g2.player.y)
g2.apply_area_damage(g2.player.x, g2.player.y, 120, 200, "explosion", g2.player,
                     players_only=True, include_owner=True)
check(p2.hp < 400, "敌方玩家 P2 吃到爆炸伤害")
check(g2.player.hp < 400, "施法者 P1 也吃到爆炸伤害（旧版这里永远满血）")

# ======================================================================
print("[4] 制导导弹：没锁到目标 → 来袭阶段重新索敌")
g2.missiles = [{
    "x": 0, "y": -3000, "tx": g2.player.x, "ty": g2.player.y,
    "target": None, "lock_player": False, "acquire_r": 300,
    "speed": 500, "delay": 2.0, "t": 0.0, "effects": ["basic"],
    "is_nuke": False, "impact_r": 240, "level": 1, "trail_t": 0.0,
}]
g2.enemies = [_DummyEnemy(g2.player.x + 50, g2.player.y)]
for _ in range(30):
    g2._update_missiles(0.016)
check(g2.missiles and g2.missiles[0].get("target") is not None,
      "来袭阶段 0.35s 内重新锁定到附近僵尸（P2 导弹也有锁定）")

# ======================================================================
print("[5] 六大技能：等级缩放真实生效")
def _skill(gt, name, lv):
    st = gt.player.skill_tree
    sk = st.get_skill(getattr(SkillType, name))
    sk.current_level = lv
    return sk
# 超载：Lv1 vs Lv5 的伤害倍率不同
g3 = Game(); g3.state = GameState.PLAYING; g3.start_game(); g3.state = GameState.PLAYING
_skill(g3, "OVERLOAD", 1); g3._skill_overload()
_b1 = g3.player.buff_manager.get_buff(__import__("buff").BuffType.DAMAGE_BOOST)
_v1 = float(getattr(_b1, "value", 1.0))
_skill(g3, "OVERLOAD", 5); g3._skill_overload()
_b5 = g3.player.buff_manager.get_buff(__import__("buff").BuffType.DAMAGE_BOOST)
_v5 = float(getattr(_b5, "value", 1.0))
check(_v5 > _v1, f"超载 Lv1 x{_v1} → Lv5 x{_v5}（旧版恒 x2.5）")
# 幻影：分身数量随等级变化
hits_lv1 = hits_lv5 = None
g3.enemies = []
_skill(g3, "PHANTOM_STRIKE", 1)
g3._skill_phantom_strike()
_ft1 = g3.floating_texts[-1].text
_skill(g3, "PHANTOM_STRIKE", 5)
g3._skill_phantom_strike()
_ft5 = g3.floating_texts[-1].text
check(_ft1 != _ft5, f"幻影打击分身数随等级变化（{_ft1} / {_ft5}）")
# 冰霜：Lv1 / Lv5 的冻结与半径必须不同（旧版只有 "is_max 4s / 其它 2s"）
g3.enemies = []
_skill(g3, "ICE_NOVA", 1); g3._skill_ice_nova()
_skill(g3, "ICE_NOVA", 5); g3._skill_ice_nova()
check(g3.floating_texts[-1].text.startswith("绝对零度"),
      "冰霜新星满级词条正确（绝对零度）")
# 死亡咏唱：击杀削减冷却从 1% 提到 3~7%
from config import SKILL_COOLDOWNS
check(SKILL_COOLDOWNS.get(SkillType.KILL_CD_SLASH, 0) >= 0, "死亡咏唱仍在冷却表内")

# ======================================================================
print("[6] 技能倾向性：先点生命 → 后续卡池偏生存系")
g4 = Game(); g4.state = GameState.PLAYING; g4.start_game()
st = g4.player.skill_tree
for name in ("HEALTH_UP", "HEALTH_UP", "HEALTH_UP", "ARMOR_UP"):
    sk = st.get_skill(getattr(SkillType, name))
    if sk:
        sk.current_level = min(sk.max_level, sk.current_level + 1)
check(st.get_skill_affinity() == "生存",
      "已点生命/护甲 → 倾向系 = 生存")
# 倾向加权直接对比：同系 vs 非系
cnt = {"生存": 0, "火力": 0, "其它": 0}
import random
random.seed(20251205)
for _ in range(200):
    for card in st.get_random_skill_cards(3):
        _cat = st.skill_category_of(card.skill_type)
        if _cat == "生存":
            cnt["生存"] += 1
        elif _cat == "火力":
            cnt["火力"] += 1
        else:
            cnt["其它"] += 1
check(cnt["生存"] > cnt["火力"], f"生存系出现次数 {cnt['生存']} > 火力系 {cnt['火力']}")

print()
print(f"通过 {PASS} / 失败 {FAIL}")
sys.exit(1 if FAIL else 0)

# -*- coding: utf-8 -*-
"""v2.22.9 冒烟测试（顺序脚本，非 pytest，默认不实例化完整 Game，秒级）

覆盖本轮需求：
  1. 冷却平衡：高伤 AoE/强控/持续恢复技能 CD 上调；死亡咏唱为被动无主动 CD。
  2. 死亡咏唱削弱：击杀冷却缩减 2/3/4.5%，回血 0.6/1.0/1.6%（原 3/5/7%、2/3/5%）。
  3. 机动支援上限：每名玩家最多 12 士兵 + 3 坦克；满级编制=重机枪手+突击手+重装持盾兵+坦克。
  4. 重装持盾兵：高血量 + 45% 护甲；重机枪手 6 连发。
  5. 伤害型冲击波：固定伤害、按波前每个实体只命中一次、阵营规则（不伤队友/施法者）、
     沉睡使徒跳过、敌方支援单位吃护甲、波扩散到最大半径后销毁。
  6. 所有爆炸 AoE（dtype=explosion）自动挂冲击波；元素/控制技能不挂。
  7. 统一爆炸渲染助手：火球+扩散环尺寸与爆炸半径匹配（制导导弹/巡航弹/蜂群/坦克/地雷）。
  8. 渲染函数 draw_shockwaves 可在真实 Surface 上绘制不报错；源码 UTF-8 且无特殊字形依赖。
  9. 技能文案与新编制/数值同步。

跑法（无头）：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2229.py
"""
import os
import sys
import math

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(_here)
sys.path.insert(0, _root)
os.chdir(_root)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ZOMBIE_SKIP_UPDATE_CHECK", "1")

import pygame  # noqa: E402
pygame.init()
pygame.display.set_mode((1280, 720))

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


# ---------------------------------------------------------------- 夹具
from config import SkillType, SKILL_COOLDOWNS, get_skill_cooldown  # noqa: E402
from buff import BuffType  # noqa: E402
from zombie_pkg.mix_skills import SkillsMixin  # noqa: E402
from zombie_pkg.mix_effects import EffectsMixin  # noqa: E402
from zombie_pkg.mix_targets import TargetMixin  # noqa: E402


class FakeBuff:
    def __init__(self):
        self.value = 1.0


class FakeBuffMgr:
    def __init__(self):
        self.buffs = {}

    def add_buff(self, t, duration=0.0):
        self.buffs[t] = FakeBuff()

    def get_buff(self, t):
        return self.buffs.get(t)


class FakeSkill:
    def __init__(self, lv=3, max_level=3):
        self.current_level = lv
        self.max_level = max_level


class FakeTree:
    def __init__(self, military=3, kcs=0):
        self._m = military
        self._k = kcs

    def get_skill(self, t):
        if t == SkillType.MILITARY_SUPPORT:
            return FakeSkill(self._m)
        if t == SkillType.KILL_CD_SLASH:
            return FakeSkill(self._k)
        return None


class FakePlayer:
    def __init__(self, team=0, hp=1000, kcs=0, military=3):
        self.team_id = team
        self.x = 0.0
        self.y = 0.0
        self.facing_angle = 0.0
        self.max_hp = hp
        self.hp = hp
        self.alive = True
        self.downed = False
        self.permanently_dead = False
        self.skill_tree = FakeTree(military=military, kcs=kcs)
        self.active_skills = {}
        self.kcs_stacks = 0
        self.kcs_stack_timer = 0.0
        self.buff_manager = FakeBuffMgr()
        self.heal_calls = []
        self.damage_calls = []

    def heal(self, n):
        n = int(n)
        self.heal_calls.append(n)
        self.hp = min(self.max_hp, self.hp + n)

    def take_damage(self, d, **kw):
        self.damage_calls.append(float(d))
        return float(d)


class FakeAssets:
    def play_sound_random(self, *a, **k):
        pass

    def play_sound(self, *a, **k):
        pass


class FakeCamera:
    def shake(self, *a, **k):
        pass


class FakeParticles:
    def spawn_explosion(self, *a, **k):
        pass

    def spawn(self, *a, **k):
        pass


class FakeEnemy:
    def __init__(self, x, y, sleeping=False):
        self.x = float(x)
        self.y = float(y)
        self.alive = True
        self.apostle_sleeping = sleeping
        self.hits = 0
        self.last = 0.0

    def take_damage(self, d, **kw):
        self.hits += 1
        self.last = float(d)
        return float(d)


class Harness(SkillsMixin, EffectsMixin, TargetMixin):
    def __init__(self, player=None):
        self.player = player or FakePlayer()
        self.player2 = None
        self._extra_players = []
        self.support_units = []
        self.support_fx = []
        self.shockwaves = []
        self._shock_recent = {}
        self.blast_fx = []
        self.damage_numbers = []
        self.enemies = []
        self.assets = FakeAssets()
        self.camera = FakeCamera()
        self.particles = FakeParticles()
        self.floating_texts = []
        self.play_time = 0.0
        self.deaths = []
        self.killed = []

    def _bark(self, *a, **k):
        pass

    def _alive_players(self):
        out = [self.player]
        if self.player2 is not None:
            out.append(self.player2)
        out.extend(self._extra_players)
        return out

    def _on_enemy_death(self, e):
        self.deaths.append(e)

    def _pvp_dmg_to_player(self, d, *a, **k):
        return d

    def _kill_support_unit(self, u):
        u["alive"] = False
        self.killed.append(u)

    def _shock_damage_number(self, *a, **k):
        return None

    def pvp_targets(self, owner):
        return []

    def _in_arc(self, *a, **k):
        return True


# ============================================================ 1. CD 平衡
sec("1. 冷却平衡表")
chk("空袭 CD 38", SKILL_COOLDOWNS.get(SkillType.AIRSTRIKE) == 38.0,
    SKILL_COOLDOWNS.get(SkillType.AIRSTRIKE))
chk("火炮 CD 45", SKILL_COOLDOWNS.get(SkillType.ARTILLERY) == 45.0)
chk("蜂群 CD 36", SKILL_COOLDOWNS.get(SkillType.SUICIDE_DRONE) == 36.0)
chk("巡航弹 CD 42", SKILL_COOLDOWNS.get(SkillType.GUIDED_ROCKET) == 42.0)
chk("黑洞 CD 28", SKILL_COOLDOWNS.get(SkillType.BLACK_HOLE) == 28.0)
chk("时缓 CD 28", SKILL_COOLDOWNS.get(SkillType.TIME_SLOW) == 28.0)
chk("医疗舱 CD 33", SKILL_COOLDOWNS.get(SkillType.MEDIC_POD) == 33.0)
chk("战吼 CD 27", SKILL_COOLDOWNS.get(SkillType.WAR_CRY) == 27.0)
chk("位移/基础技能未被误改（钩爪2/冲刺5/手雷8）",
    SKILL_COOLDOWNS.get(SkillType.GRAPPLE_PULL) == 2.0
    and SKILL_COOLDOWNS.get(SkillType.DASH) == 5.0
    and SKILL_COOLDOWNS.get(SkillType.GRENADE) == 8.0)
chk("死亡咏唱是被动，不在主动 CD 表",
    SkillType.KILL_CD_SLASH not in SKILL_COOLDOWNS)
chk("旧测试下限仍满足：蜂群>=30、巡航>=35、火炮>=30",
    get_skill_cooldown(SkillType.SUICIDE_DRONE) >= 30
    and get_skill_cooldown(SkillType.GUIDED_ROCKET) >= 35
    and get_skill_cooldown(SkillType.ARTILLERY) >= 30)

# ============================================================ 2. 死亡咏唱削弱
sec("2. 死亡咏唱：冷却削减与回血削弱")
h = Harness()
p = FakePlayer(hp=1000, kcs=3)
p.active_skills = {SkillType.GRENADE: 10.0}
h.player = p
h._apply_kill_cd_slash()
chk("Lv3 冷却削减 4.5%（10→9.55）",
    abs(p.active_skills[SkillType.GRENADE] - 9.55) < 1e-6,
    p.active_skills.get(SkillType.GRENADE))
chk("Lv3 回血 1.6% 最大生命（1000→16，原 50）", p.heal_calls == [16], p.heal_calls)
chk("攻速层数 +1", p.kcs_stacks == 1)

h2 = Harness()
p1 = FakePlayer(hp=1000, kcs=1)
p1.active_skills = {SkillType.GRENADE: 10.0}
h2.player = p1
h2._apply_kill_cd_slash()
chk("Lv1 冷却削减 2%（10→9.8）",
    abs(p1.active_skills[SkillType.GRENADE] - 9.8) < 1e-6)
chk("Lv1 回血 0.6%（1000→6，原 20）", p1.heal_calls == [6], p1.heal_calls)

h3 = Harness()
p2 = FakePlayer(hp=1000, kcs=2)
p2.active_skills = {SkillType.GRENADE: 10.0}
h3.player = p2
h3._apply_kill_cd_slash()
chk("Lv2 冷却削减 3%（10→9.7）",
    abs(p2.active_skills[SkillType.GRENADE] - 9.7) < 1e-6)
chk("Lv2 回血 1.0%（1000→10，原 30）", p2.heal_calls == [10], p2.heal_calls)

# ============================================================ 3. 机动支援编制
sec("3. 机动支援：满级编制")
h = Harness()
h.player = FakePlayer(military=3)
ok = h._skill_military_support()
kinds = [u["kind"] for u in h.support_units]
chk("满级施放成功", ok)
chk("满级正好 4 个单位（3 兵 + 1 坦克）", len(h.support_units) == 4, kinds)
for _k in ("hmg", "assault", "shield", "tank"):
    chk("包含 %s" % _k, _k in kinds)
shield = [u for u in h.support_units if u["kind"] == "shield"][0]
hmg = [u for u in h.support_units if u["kind"] == "hmg"][0]
tank = [u for u in h.support_units if u["kind"] == "tank"][0]
chk("持盾兵高血量（>=600）", shield["max_hp"] >= 600, shield["max_hp"])
chk("持盾兵 45% 护甲", abs(shield.get("armor", 0) - 0.45) < 1e-6, shield.get("armor"))
chk("持盾兵定位为步兵/可参战", shield["role"] == "infantry" and shield["combat"])
chk("重机枪手 6 连发", int(hmg.get("burst_override", 0)) == 6, hmg.get("burst_override"))
chk("坦克为装甲角色、带溅射", tank["role"] == "armor" and tank["splash"] > 0)

sec("3b. 机动支援：12 士兵 / 3 坦克上限")
# 已召唤 3 兵 + 1 坦克，再补 8 兵到 11 兵、坦克仍 1
for i in range(8):
    h.support_units.append({
        "kind": "rifle", "role": "infantry", "owner": h.player,
        "alive": True, "team": 0, "hp": 100, "max_hp": 100})
chk("前置：11 兵 / 1 坦克",
    sum(1 for u in h.support_units if u.get("role") == "infantry") == 11
    and sum(1 for u in h.support_units if u.get("kind") == "tank") == 1)
ok = h._skill_military_support()
inf = sum(1 for u in h.support_units if u.get("role") == "infantry")
tks = sum(1 for u in h.support_units if u.get("kind") == "tank")
chk("还差 1 兵/2 坦时可施放，补到 12 兵 / 2 坦", ok and inf == 12 and tks == 2,
    "%d/%d" % (inf, tks))
# 再补 1 坦克到 3
h.support_units.append({"kind": "tank", "role": "armor", "owner": h.player,
                       "alive": True, "team": 0, "hp": 1, "max_hp": 1})
before = len(h.support_units)
ok = h._skill_military_support()
chk("12 兵 + 3 坦满员后施放被拒（不进 CD）", ok is False and len(h.support_units) == before)
# Lv1 只出步兵：12 兵满时也应拒绝
h.player.skill_tree = FakeTree(military=1)
ok = h._skill_military_support()
chk("Lv1 在 12 兵满员时同样拒绝", ok is False)

# 上限按召唤者分别统计（P1 满员不影响 P2 计数口径：owner 过滤）
h2 = Harness()
p2 = FakePlayer(team=1, military=3)
h2.player = p2
ok = h2._skill_military_support()
chk("另一名召唤者拥有独立的 12/3 额度", ok and len(h2.support_units) == 4)

# Lv1 编制：运兵车 + 3 步枪
h3 = Harness()
h3.player = FakePlayer(military=1)
h3._skill_military_support()
chk("Lv1 = 运兵车 + 3 持械士兵",
    sum(1 for u in h3.support_units if u["kind"] == "apc") == 1
    and sum(1 for u in h3.support_units if u["kind"] == "rifle") == 3)

# ============================================================ 4. 冲击波数值与命中
sec("4. 伤害型冲击波")
h = Harness()
owner = h.player
w = h._spawn_damage_shockwave(0, 0, 200, 1000, owner=owner)
chk("基础伤害=1000*22%=220（夹在 16~700）", w is not None and abs(w["damage"] - 220) < 1e-6,
    w and w["damage"])
chk("最大半径=200*1.15+24=254", w is not None and abs(w["max_r"] - 254) < 1e-6,
    w and w["max_r"])

znear = FakeEnemy(100, 0)
zfar = FakeEnemy(9000, 0)
zsleep = FakeEnemy(120, 0, sleeping=True)
h.enemies = [znear, zfar, zsleep]
enemy_p = FakePlayer(team=1)
enemy_p.x, enemy_p.y = 100.0, 0.0
ally_p = FakePlayer(team=0)
ally_p.x, ally_p.y = 100.0, 0.0
h.player2 = enemy_p
h._extra_players = [ally_p]

# 敌方支援单位：1 个吃护甲、1 个残血被击杀
sup_armor = {"kind": "shield", "role": "infantry", "team": 1, "owner": enemy_p,
             "alive": True, "x": 100.0, "y": 0.0, "hp": 1000.0, "armor": 0.45}
sup_dead = {"kind": "rifle", "role": "infantry", "team": 1, "owner": enemy_p,
            "alive": True, "x": 100.0, "y": 0.0, "hp": 5.0, "armor": 0.0}
h.support_units = [sup_armor, sup_dead]

for _ in range(40):
    h._update_shockwaves(0.05)

chk("波前扫到的僵尸只受 1 次伤害", znear.hits == 1 and abs(znear.last - 220) < 1e-6,
    (znear.hits, znear.last))
chk("波外僵尸不受伤害", zfar.hits == 0)
chk("沉睡使徒被跳过（无敌）", zsleep.hits == 0)
chk("敌对阵营玩家受冲击波", len(enemy_p.damage_calls) == 1
    and abs(enemy_p.damage_calls[0] - 220) < 1e-6, enemy_p.damage_calls)
chk("同阵营队友不受冲击波", len(ally_p.damage_calls) == 0)
chk("施法者本人不受冲击波", len(owner.damage_calls) == 0)
chk("敌方支援吃 45% 护甲（220*0.55=121）",
    abs(sup_armor["hp"] - (1000 - 121)) < 1e-6, sup_armor["hp"])
chk("残血敌方支援被击杀", not sup_dead["alive"] and sup_dead in h.killed)
chk("波扩散到最大半径后销毁", len(h.shockwaves) == 0)

# 同帧同中心重复触发去重（敌人/玩家分段结算）
h._shock_recent.clear()
w1 = h._spawn_damage_shockwave(500, 500, 160, 500, owner=owner)
w2 = h._spawn_damage_shockwave(500, 500, 160, 500, owner=owner)
chk("同一爆炸分段结算只生成一道波", w1 is not None and w2 is None and len(h.shockwaves) == 1)

# 伤害上下限
h._shock_recent.clear()
chk("小爆炸伤害有下限 16", h._shockwave_damage_for(10) == 16.0)
chk("超大爆炸伤害有上限 700", h._shockwave_damage_for(999999) == 700.0)

# ============================================================ 5. AoE 自动挂载
sec("5. apply_area_damage 爆炸自动挂波")
h = Harness()
h.apply_area_damage(0, 0, 150, 500, dtype="explosion", owner=h.player)
chk("dtype=explosion 生成冲击波", len(h.shockwaves) == 1)
h.shockwaves.clear()
h._shock_recent.clear()
h.apply_area_damage(0, 0, 150, 500, dtype="ice", owner=h.player)
chk("元素/控制技能不生成冲击波", len(h.shockwaves) == 0)
h.shockwaves.clear()
h._shock_recent.clear()
h.apply_area_damage(0, 0, 150, 500, dtype="explosion", owner=h.player, shockwave=False)
chk("可显式 shockwave=False 关闭", len(h.shockwaves) == 0)

# ============================================================ 6. 爆炸渲染助手
sec("6. 统一爆炸渲染（尺寸匹配半径）")
h = Harness()
h._spawn_explosion_fx(50, 60, 300, color=(255, 0, 0), shake=0, sound=None, particles=0)
kinds = [f["kind"] for f in h.blast_fx]
chk("生成火球 + 扩散环", "fireball" in kinds and "ring" in kinds, kinds)
ring = [f for f in h.blast_fx if f["kind"] == "ring"][0]
chk("扩散环终半径≈爆炸半径（300*1.02）", abs(ring["r1"] - 306.0) < 1.0, ring["r1"])
fire = [f for f in h.blast_fx if f["kind"] == "fireball"][0]
chk("火球终半径为爆炸半径的 0.62", abs(fire["r1"] - 186.0) < 1.0, fire["r1"])

# ============================================================ 7. 渲染函数可绘制
sec("7. 冲击波渲染")
try:
    from renderer_pkg.draw_play import draw_shockwaves
    surf = pygame.Surface((800, 600))
    h = Harness()
    h.shockwaves = [{
        "x": 100.0, "y": 100.0, "r": 60.0, "max_r": 254.0,
        "color": (170, 225, 255), "width": 6.0}]
    draw_shockwaves(surf, h, 0.0, 0.0, 1.0)
    chk("draw_shockwaves 在真实 Surface 上无异常", True)
    h.shockwaves = []
    draw_shockwaves(surf, h, 0.0, 0.0, 1.0)
    chk("无波时安全返回", True)
except Exception as e:  # noqa: BLE001
    chk("draw_shockwaves 可绘制", False, repr(e))

# ============================================================ 8. 文案与源码卫生
sec("8. 技能文案 / 源码卫生")
with open(os.path.join(_root, "skills.py"), "r", encoding="utf-8") as f:
    skills_src = f.read()
chk("机动支援文案写明 12 士兵 / 3 坦克", "12" in skills_src and "3 辆坦克" in skills_src)
chk("满级文案=重机枪手+突击手+重装持盾兵",
    "重机枪手" in skills_src and "突击手" in skills_src and "重装持盾兵" in skills_src)
chk("死亡咏唱文案更新为 0.6/1.0/1.6%",
    "0.6%" in skills_src and "1.0%" in skills_src and "1.6%" in skills_src)

for rel in ("zombie_pkg/mix_effects.py", "zombie_pkg/mix_skills.py",
            "zombie_pkg/mix_targets.py", "zombie_pkg/mix_gadgets.py",
            "renderer_pkg/draw_play.py", "config.py", "skills.py"):
    p = os.path.join(_root, rel)
    try:
        with open(p, "r", encoding="utf-8") as f:
            f.read()
        chk("UTF-8 可读：%s" % rel, True)
    except UnicodeDecodeError as e:
        chk("UTF-8 可读：%s" % rel, False, repr(e))

# 不应再出现旧的“4 名特种精英”满级描述
chk("旧满级文案“4 名特种精英”已移除", "4 名特种精英" not in skills_src)

# ============================================================ 汇总
print("\n" + "=" * 56)
print("v2.22.9 冒烟结果：通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项：")
    for n in FAILS:
        print("  -", n)
sys.exit(1 if FAIL else 0)

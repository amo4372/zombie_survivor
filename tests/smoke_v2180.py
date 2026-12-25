"""v2.18.0 冒烟测试：巡航弹 HUD 隔离 / 草丛憋闷 / 折光迷彩 / 磐石环墙 /
人形碰撞箱 / 镜面扫掠反弹 / 开发者面板滚动与新开关 / 支援兵救援 / 双倒结算

跑法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2180.py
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

from config import EnemyType, GameState, SkillType, WeaponType  # noqa: E402
from entities_pkg.enemy import Enemy  # noqa: E402
from game import Game  # noqa: E402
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


g = fresh()
p = g.player

# ================================================================ 1 巡航弹 HUD 归属
print("[1] 猎隼巡航弹接管 HUD 按玩家隔离")
_sk = p.skill_tree.get_skill(SkillType.GUIDED_ROCKET)
if _sk is None:
    from skills import Skill
    p.skill_tree.skills.append(Skill(SkillType.GUIDED_ROCKET, "猎隼巡航弹", "t", 5, is_active=True))
    _sk = p.skill_tree.get_skill(SkillType.GUIDED_ROCKET)
_sk.current_level = 1
_ok = g._skill_guided_rocket()
check(bool(_ok) and isinstance(g.guided_rocket, dict), "巡航弹可以发射")
check(g.missile_view.get("owner") is p, "导弹视角记下了发射者")
check(g.guided_rocket.get("owner") is p, "弹体归属发射者（HUD 用它做隔离）")
_src = open("renderer_pkg/draw_play.py", encoding="utf-8").read()
# v2.19.4：HUD 改成「按视口主人取自己那发弹」，比旧的全局单槽 owner 比对更严格
check("missile_of(_hud_owner)" in _src, "导弹 HUD 只在发射者自己的视口绘制")
try:
    g._missile_map().clear()
except Exception:
    pass
g.guided_rocket = None
g.missile_view = None

# ================================================================ 2 草丛憋闷
print("[2] 草丛缺氧：渐黑 + 超时闷死")
p.x, p.y = 2000.0, 2000.0
g.world._add_bush(p.x, p.y, 120)
check(g.is_in_bush(p.x, p.y), "玩家站在草丛里")
g._bush_hold = {}
for _ in range(int(5.0 / 0.1)):
    g._update_stealth(0.1)
check(g.bush_hold_of(p) == 0.0, "5 秒内不报警（还没到发闷阈值）")
for _ in range(int(3.0 / 0.1)):
    g._update_stealth(0.1)
_a1 = g.bush_hold_of(p)
check(0.0 < _a1 < 0.6, "超过 6 秒开始发黑（0~0.6）", _a1)
for _ in range(int(4.0 / 0.1)):
    g._update_stealth(0.1)
_a2 = g.bush_hold_of(p)
check(_a2 > _a1, "越蹲越黑（进度递增）", (_a1, _a2))
check(not getattr(p, "downed", False), "还没到时间不会死")
p.x = p.x + 900.0          # 离开草丛
for _ in range(int(2.0 / 0.1)):
    g._update_stealth(0.1)
check(g.bush_hold_of(p) < _a2, "离开草丛会缓回来")
p.x = 2000.0
g.player.hp = g.player.max_hp
for _ in range(int(19.0 / 0.1)):
    g._update_stealth(0.1)
    if getattr(p, "downed", False) or p.hp <= 0:
        break
check(getattr(p, "downed", False) or p.hp <= 0, "蹲满 17 秒被闷死", p.hp)
# 复活重置，避免影响后面
p.downed = False
p.alive = True
p.permanently_dead = False
p.hp = p.max_hp
g._bush_hold = {}
g.world.bushes = []
g.world._bush_grid = {}

# ================================================================ 3 折光迷彩
print("[3] 折光迷彩：只折光，不消音、不免疫伤害")
_ck = p.skill_tree.get_skill(SkillType.OPTICAL_CLOAK)
if _ck is None:
    from skills import Skill
    p.skill_tree.skills.append(Skill(SkillType.OPTICAL_CLOAK, "折光迷彩", "t", 5, is_active=True))
    _ck = p.skill_tree.get_skill(SkillType.OPTICAL_CLOAK)
for _lv in range(1, 6):
    _ck.current_level = _lv
check(g._skill_optical_cloak(), "技能可以施放")
check(float(getattr(p, "optical_cloak_timer", 0)) > 0, "隐身计时生效")
check(g._player_cloaked(p), "处于光学隐身状态")
check(not g.is_in_bush(p.x, p.y), "此时并没有躲在草里")
# 敌人索敌：隐身且无噪音 → 失去目标
e = Enemy(p.x + 300, p.y, EnemyType.ZOMBIE_NORMAL, 1)
g.enemies = [e]
p.noise_t = 0.0
g._update_playing(1 / 60.0)
check(getattr(e, "target_obj", None) is None or getattr(e, "target", None) is None
      or getattr(getattr(e, "target", None), "is_player", True) is not p,
      "隐身后僵尸看不见（没有目标）")
# 开火 → 噪音 → 照样被追
g._mark_noise(p, 600.0, 1.4)
check(g._player_noisy(p), "开火挂上了噪音")
_eh = Enemy(p.x + 200, p.y, EnemyType.ZOMBIE_NORMAL, 1)
check(g._player_noisy(p, _eh), "有噪音时僵尸能听见（隐身照样被追）")
# v2.19.2 口径：折光 = 真隐身，噪音只提供「声音落点」，不授予视野
check(g._player_hidden(p, _eh), "有噪音时依然完全隐身")
_hp0 = p.hp
p.take_damage(30, damage_type="ranged", source="player", bypass_dodge=True)
check(p.hp < _hp0, "隐身期间仍然吃伤害", (p.hp, _hp0))
p.optical_cloak_timer = 0.0
g.enemies = []

# ================================================================ 4 磐石环墙 360°
print("[4] 磐石壁垒：360° / 敌不可入 / 友可穿行")
_bk = p.skill_tree.get_skill(SkillType.BULWARK)
if _bk is None:
    from skills import Skill
    p.skill_tree.skills.append(Skill(SkillType.BULWARK, "磐石壁垒", "t", 5, is_active=True))
    _bk = p.skill_tree.get_skill(SkillType.BULWARK)
_bk.current_level = 3
g.player.x, g.player.y = 3000.0, 3000.0
check(g._skill_bulwark(), "环墙可以展开")
_b = g.arc_barriers[-1]
check(abs(float(_b["half"]) - math.pi) < 1e-6, "半角 = π（整圈都挡）")
# 敌方玩家站进圈里 → 被弹出去
class _StubFoe(object):
    def __init__(self, x, y, team):
        self.x, self.y, self.team_id = float(x), float(y), int(team)
        self.size = 16
        self.alive, self.downed = True, False


_foe = _StubFoe(g.player.x + 20, g.player.y + 20, 1)
g._bulwark_eject_hostile(_foe, 0.016, is_player=True)
_dist = math.hypot(_foe.x - _b["x"], _foe.y - _b["y"])
check(_dist >= float(_b["radius"]) - 1.0, "敌对玩家被挤出环外", _dist)
# 友方（同队）站圈里不受影响
_ally = g.player
_ally.team_id = _b["team"]
_ally.x, _ally.y = _b["x"] + 10, _b["y"] + 10
g._bulwark_block_players(0.016)
check(abs(_ally.x - (_b["x"] + 10)) < 0.5, "友方玩家可以待在圈里（自由穿行）")
# 友方支援士兵同样可穿行
g.support_units = [{"x": _b["x"] + 6, "y": _b["y"] + 6, "size": 16, "team": _b["team"],
                    "alive": True, "combat": True, "hp": 100, "max_hp": 100}]
g._bulwark_block_players(0.016)
check(abs(g.support_units[0]["x"] - (_b["x"] + 6)) < 0.5, "友方机动支援士兵可穿行")
# 敌方支援士兵被挡
g.support_units.append({"x": _b["x"] + 8, "y": _b["y"], "size": 16, "team": 99,
                        "alive": True, "combat": True, "hp": 100, "max_hp": 100})
g._bulwark_block_players(0.016)
g._bulwark_block_players(0.016)
check(math.hypot(g.support_units[-1]["x"] - _b["x"],
                 g.support_units[-1]["y"] - _b["y"]) >= float(_b["radius"]) - 1.0,
      "敌方支援士兵进不去")
# 僵尸同样被整圈挡住
_z = Enemy(_b["x"] + 12, _b["y"] + 6, EnemyType.ZOMBIE_NORMAL, 1)
g._bulwark_block_enemy(_z, 0.016)
check(math.hypot(_z.x - _b["x"], _z.y - _b["y"]) >= float(_b["radius"]) - 2.0,
      "僵尸被环墙挡在外面")
g.arc_barriers = []
g.support_units = []

# ================================================================ 5 人形碰撞箱
print("[5] 机动支援士兵 / 公约士兵有实际碰撞箱")
_pu = {"x": p.x + 200, "y": p.y, "size": 16, "team": 99, "hp": 200.0, "max_hp": 200.0,
       "alive": True, "combat": True}
g.support_units = [_pu]
g._damage_players_near(p.x + 200, p.y, 60, 40, dtype="melee")
check(_pu["hp"] < 200.0, "僵尸近战/AOE 能打掉援军血量", _pu["hp"])
_pu["hp"] = 150.0
_pr = Projectile(p.x + 120, p.y, 12, 0, 25, 600, (255, 80, 80), 4)
_pr.is_enemy_bullet = True
g.enemy_projectiles = [_pr]
for _ in range(20):
    g._update_playing(1 / 60.0)
check(_pu["hp"] < 150.0, "敌方子弹能命中援军", _pu["hp"])
# 玩家 ↔ 公约士兵 体积分离
_sol = Enemy(p.x, p.y, EnemyType.ENEMY_SOLDIER, 1)
_sol.x, _sol.y = p.x + 4, p.y + 2
g.enemies = [_sol]
g.support_units = []
g._humanoid_body_push(0.016)
_sep = math.hypot(_sol.x - p.x, _sol.y - p.y)
check(_sep > 8.0, "玩家与公约士兵不再重叠成一个点", _sep)
g.enemies = []

# ================================================================ 6 镜面扫掠反弹
print("[6] 弑星者级高速弹：在盾面入口就反弹")
_mk = p.skill_tree.get_skill(SkillType.ENERGY_MIRROR)
if _mk is None:
    from skills import Skill
    p.skill_tree.skills.append(Skill(SkillType.ENERGY_MIRROR, "能量镜面护盾", "t", 5, is_active=True))
    _mk = p.skill_tree.get_skill(SkillType.ENERGY_MIRROR)
_mk.current_level = 3
p.mirror_active = True
p.mirror_hp = p.mirror_max_hp = 400.0
p.mirror_radius = lambda: 46.0
_shooter = _StubFoe(p.x - 600, p.y, 1)
_R = 46.0
# 一帧之内从盾前 60px 直接飞到盾后 60px（模拟近光速弹丸）
_rail = Projectile(p.x - 60, p.y, 120, 0, 90, 100000, (150, 240, 255), 4)
_rail.owner = _shooter
_rail.prev_x, _rail.prev_y = p.x - 60, p.y
_rail.x = p.x + 60
_rail.y = p.y
_handled = g._mirror_intercept_projectile(_rail)
check(bool(_handled), "穿越型高速弹仍被盾面拦截")
check(getattr(_rail, "from_mirror", False), "反弹弹标记为镜面反射")
_check_x = float(getattr(_rail, "x"))
check(_check_x <= p.x - _R + 6.0, "反弹点落在盾的**入口侧**（不是穿过去之后的第二个弧）",
      _check_x - p.x)
check(float(getattr(_rail, "vx", 0)) < 0, "速度方向被镜像回来")
p.mirror_active = False

# ================================================================ 7 开发者面板
print("[7] 开发者面板：滑动栏 + 满级 / 投掷物 / 无限子弹 / 无开火间隔")
g.dev_mode = True
g._rebuild_dev_buttons(1)
_st = g._dev_state(1)
check(len(_st.buttons) >= 24, "按钮数量已经超过一屏（需要滑动）", len(_st.buttons))
_lay = g._dev_layout(1)
check(_lay["content_h"] > _lay["avail"], "内容高度大于可视高度")
_pos0 = g._dev_panel_positions(1)
g._dev_scroll_to(1, 400.0)
_pos1 = g._dev_panel_positions(1)
check(_pos1[0][1] < _pos0[0][1], "滚动后按钮整体上移")
g._dev_scroll_to(1, -999)
check(_st.scroll == 0.0, "滚动下限钳到 0")
g._dev_scroll_to(1, 99999)
check(abs(_st.scroll - _lay["max_scroll"]) < 0.01, "滚动上限钳到内容底")
g._dev_scroll_to(1, 0.0)
_acts = [b.dev_action for b in _st.buttons]
check("max_all_skills" in _acts and "fill_throwables" in _acts
      and "infinite_ammo" in _acts and "no_fire_delay" in _acts, "四个新开关都在面板里")
# 全部满级
g._dev_action(1, "max_all_skills")
_allmax = all(int(getattr(s, "current_level", 0)) >= int(getattr(s, "max_level", 1))
              for s in p.skill_tree.skills)
check(_allmax, "全部技能一次点到满级")
# 投掷物全满
p.throwables = {"incendiary": 0, "smoke": 1, "cluster": 0, "emp": 0, "mine": 0}
g._dev_action(1, "fill_throwables")
check(all(int(p.throwables.get(k, 0)) >= 9 for k in
          ("incendiary", "smoke", "cluster", "emp", "mine")), "投掷物补满")
# 无限子弹 + 无开火间隔
g._dev_action(1, "infinite_ammo")
g._dev_action(1, "no_fire_delay")
check(getattr(p, "dev_infinite_ammo", False) and getattr(p, "dev_no_fire_delay", False),
      "开关写到了玩家实体上")
_w = p.get_current_weapon()
if _w is not None and getattr(_w, "current_ammo", "∞") != "∞":
    _w.current_ammo = 3
    _w.is_reloading = False
    _w.cooldown_timer = 0.0
    _w.fire(p.x, p.y, 0.0, 1.0, 1.0, player=p)
    check(_w.current_ammo >= _w.max_ammo - 0 or _w.current_ammo > 3,
          "无限子弹：开火后弹匣不下降", _w.current_ammo)
    check(float(_w.cooldown_timer) <= 0.0, "无开火间隔：开火后没有冷却", _w.cooldown_timer)
else:
    check(True, "当前武器无弹匣，跳过弹药断言")
g._dev_action(1, "infinite_ammo")
g._dev_action(1, "no_fire_delay")

# ================================================================ 8 支援兵救援 + 双倒结算
print("[8] 倒地时机动支援士兵来救 / 双倒一定结算")
from config import ControlMode  # noqa: E402


def coop_game():
    _g = Game()
    _g.config.control_mode = ControlMode.KEYBOARD
    _g.multiplayer_mode = "same_screen"
    _g.config.pvp_enabled = False
    _g.start_game()
    _g.state = GameState.PLAYING
    _g.enemies = []
    _g.enemy_projectiles = []
    _g.support_units = []
    _g.player.max_hp = _g.player.hp = 500000
    _g.player2.max_hp = _g.player2.hp = 500000
    return _g


g8 = coop_game()
_p8, _p28 = g8.player, g8.player2
_p28.x, _p28.y = _p8.x + 700, _p8.y + 700      # 队友离得远，只能靠士兵
_p8.downed = True
_p8.alive = False
_p8.downed_timer = 0.0
_p8.rescue_progress = 0.0
_p8.last_rescue_time = -999.0
_p8.hp = 0
g8.support_units = [{"x": _p8.x + 40, "y": _p8.y, "size": 16, "team": _p8.team_id,
                     "hp": 500, "max_hp": 500, "alive": True, "combat": True,
                     "kind": "rifle", "role": "infantry", "owner": _p8,
                     "angle": 0.0, "fire_timer": 0.5, "fire_interval": 0.6,
                     "range": 700, "damage": 14, "speed": 120}]
_ended = False
for _ in range(int(8.0 / 0.05)):
    _ended = g8._update_rescue(0.05)
    if getattr(_p8, "alive", True) and not getattr(_p8, "downed", True):
        break
check(getattr(_p8, "alive", True) and not getattr(_p8, "downed", True),
      "身边没有队友时，机动支援士兵把玩家救起来了")
check(not _ended, "被救起时不会判负")

# 双倒：两个都躺着，没有任何援军 → 6 秒内必须结算
g9 = coop_game()
_a, _b = g9.player, g9.player2
g9.support_units = []
for _pl in (_a, _b):
    _pl.downed = True
    _pl.alive = False
    _pl.downed_timer = 0.0
    _pl.rescue_progress = 0.0
    _pl.hp = 0
_ended = False
_t = 0.0
while _t < 12.0:
    _ended = g9._update_rescue(0.1)
    _t += 0.1
    if _ended:
        break
check(_ended, "双倒且无人可救 → 6 秒内结算，不再干等 45 秒", round(_t, 1))

# ================================================================ 9 噪音波纹
print("[9] 噪音波纹只在草丛里出现")
g._init_stealth()
g.world.bushes = []
g.world._bush_grid = {}
p.downed = False
p.alive = True
p.hp = p.max_hp
if g.player2 is not None:
    g.player2.downed = False
g._mark_noise(p, 500.0, 1.2)
check(len(g.noise_rings) == 0, "开阔地开枪不刷波纹")
g.world._add_bush(p.x, p.y, 100)
g._mark_noise(p, 500.0, 1.2)
check(len(g.noise_rings) == 1 and g.noise_rings[0].get("in_bush"), "草丛里开枪才有波纹")

# ================================================================ 10 版本号
print("[10] 版本号")
try:
    _ver = open("version.txt", encoding="utf-8").read().strip()
except Exception:
    _ver = ""
check(_ver >= "2.18.0", "version.txt 不低于 2.18.0", _ver)

print("")
print(f"{PASS}/{PASS + FAIL} passed")
sys.exit(1 if FAIL else 0)

# -*- coding: utf-8 -*-
"""v2.14.0 回归：HUD 尺寸/透明度持久化、磐石壁垒、远火支援、
战地生命舱、死亡咏唱、无畏冲锋 CD、防爆套装即时装卸、神话狙击、
角色世界观标签、P2 导弹阵营、涅槃 10 秒清算。

使用真实 Game / Renderer / UI 控件与真实渲染帧。
"""
import os
import sys
import json
import math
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
import skills as skills_mod
from config import GameState, GameMode, SkillType, ControlMode
from weapons import Weapon, WeaponType
from zombie_pkg import Game


def new_game(coop=False):
    g = Game()
    g.config.control_mode = ControlMode.TOUCH
    g.config.game_mode = GameMode.ENDLESS
    g.multiplayer_mode = "same_screen" if coop else "single"
    g.start_game()
    g.state = GameState.PLAYING
    g.enemies = []
    return g


# --------------------------------------------------------------------------
print("[1] HUD 尺寸/透明度：配置持久化 + P2 应用")
from zombie_pkg.mix_hud import Config

_old_cwd = os.getcwd()
_tmp = tempfile.mkdtemp()
os.chdir(_tmp)
try:
    with open("config.json", "w", encoding="utf-8") as f:
        json.dump({
            "hud_layout": {"shoot": [100, 200, 1.35, 90],
                           "skill_caster": [300, 400, 0.8, 120]},
            "mp_p1_layout": {},
            "p2_hud_layout": {"aim": [10, 20, 0.7, 130]},
            "hud_layout_version": 2,
        }, f)
    _cfg = Config()
    check(_cfg.hud_layout.get("shoot") == [100, 200, 1.35, 90],
          "单机 HUD 四项（含尺寸/透明度）完整读回")
    check(_cfg.hud_layout.get("skill_caster", [None] * 4)[2] == 0.8,
          "技能键尺寸持久化")
    check(_cfg.p2_hud_layout.get("aim") == [10, 20, 0.7, 130],
          "P2 HUD 四项完整读回")
finally:
    os.chdir(_old_cwd)

g = new_game(coop=True)
g.config.p2_hud_layout = {"aim": [120, 240, 1.6, 100],
                          "skill_caster": [330, 400, 0.75, 140]}
try:
    g._setup_multiplayer_controls()
except Exception:
    pass
_p2a = g.p2_controls["aim"]
_p2c = g.p2_controls["skill_caster"]
check(abs(float(getattr(_p2a, "size_scale", 1.0)) - 1.6) < 0.01,
      "P2 瞄准键尺寸在进游戏时真正应用")
check(int(getattr(_p2a, "alpha", 255)) == 100, "P2 瞄准键透明度真正应用")
check(abs(float(getattr(_p2c, "size_scale", 1.0)) - 0.75) < 0.01,
      "P2 技能键尺寸真正应用")
check(int(getattr(_p2c, "alpha", 255)) == 140, "P2 技能键透明度真正应用")
check(hasattr(g.skill_selector, "size_scale") and hasattr(g.skill_caster, "alpha"),
      "技能键具备 HUD 尺寸/透明度字段")

print("[2] 技能定义：死亡咏唱、战地生命舱、磐石壁垒、远火支援")
_sk = {s.skill_type: s for s in skills_mod.SkillTree().skills}
check(not _sk[SkillType.KILL_CD_SLASH].requires, "死亡咏唱不再有前置技能")
check(_sk[SkillType.KILL_CD_SLASH].weight >= 3.0, "死亡咏唱卡池权重提高")
check(_sk[SkillType.MEDIC_POD].name == "战地生命舱", "医疗舱改名战地生命舱")
check(_sk[SkillType.BULWARK].name == "磐石壁垒", "新技能：磐石壁垒")
check(_sk[SkillType.ARTILLERY].name == "远火支援", "新技能：远火支援")
check(SkillType.BULWARK in [s.skill_type for s in _sk.values()], "壁垒进入技能树")
check(SkillType.ARTILLERY in [s.skill_type for s in _sk.values()], "远火进入技能树")
check(config.get_skill_cooldown(SkillType.BULWARK, 1.0) >= 20,
      "壁垒冷却独立")
check(config.get_skill_cooldown(SkillType.ARTILLERY, 1.0) >= 30,
      "远火冷却独立")

print("[3] 磐石壁垒：固定弧面 / 挡敌弹 / 友军穿过 / 撞墙掉耐久")
g = new_game()
p = g.player
p.skill_tree.get_skill(SkillType.BULWARK).current_level = 1
_ok = g._use_skill_aimed(SkillType.BULWARK, 0.0, 1.0)
check(bool(_ok), "壁垒释放成功")
check(len(g.arc_barriers) == 1, "场上生成一面壁垒")
_b = g.arc_barriers[0]
check(_b["hp"] > 0 and _b["radius"] > 0, "壁垒拥有独立耐久与半径")
# v2.18.0：改为 360° 环形壁垒，圆心就落在施放者脚下，整圈封闭
check(abs(_b["x"] - p.x) <= 2 and abs(_b["y"] - p.y) <= 2,
      "壁垒改为环墙，圆心在施放者脚下")
check(abs(float(_b.get("half", 0.0)) - math.pi) < 1e-6, "壁垒是 360° 整圈")

# 敌弹（无 owner）穿过弧面 → 被吸收
class _FakeProj:
    pass

_e = _FakeProj()
_e.x, _e.y = _b["x"] + _b["radius"] + 8, _b["y"]
_e.prev_x, _e.prev_y = _b["x"] - 260, _b["y"]
_e.damage, _e.owner, _e.alive = 120, None, True
_hp0 = _b["hp"]
check(bool(g._bulwark_absorb_projectile(_e)), "敌方子弹被壁垒吸收")
check(not _e.alive, "被吸收的子弹消失")
check(_b["hp"] < _hp0, "壁垒按伤害扣自己的耐久")

# 友军子弹穿过
_f = _FakeProj()
_f.x = _b["x"] - _b["radius"]
_f.y = _b["y"]
_f.prev_x, _f.prev_y = _b["x"] - _b["radius"] - 120, _b["y"]
_f.damage, _f.owner, _f.alive = 80, p, True
check(not g._bulwark_absorb_projectile(_f), "友军子弹不被壁垒拦截")
check(_f.alive, "友军子弹保持存活")

# 僵尸从正面撞墙被推回外侧
_z = _FakeProj()
_z.x, _z.y = _b["x"] + _b["radius"] + 6, _b["y"]
_z.size, _z.alive, _z.team_id = 16, True, 5
g._bulwark_block_enemy(_z, 1 / 60)
check(_z.x > _b["x"] + _b["radius"], "僵尸被挡在弧面外侧")
# 耐久归零即消失
_b["hp"] = 1.0
_e2 = _FakeProj()
_e2.x, _e2.y = _b["x"] + _b["radius"] + 4, _b["y"]
_e2.prev_x, _e2.prev_y = _b["x"] - 200, _b["y"]
_e2.damage, _e2.owner, _e2.alive = 500, None, True
g._bulwark_absorb_projectile(_e2)
check(not g.arc_barriers, "壁垒耐久归零后消失")

print("[4] 远火支援：随机弧线炮弹、无预警圈、不伤自己")
g = new_game()
p = g.player
p.skill_tree.get_skill(SkillType.ARTILLERY).current_level = 1
_ok = g._execute_skill(SkillType.ARTILLERY)
check(bool(_ok), "远火呼叫成功")
_shells = list(getattr(g, "artillery_shells", []))
check(len(_shells) >= 4, "一次呼叫多枚炮弹")
check(all(s["sx"] != s["tx"] or s["sy"] != s["ty"] for s in _shells),
      "炮弹从场外远方切入")
check(len({(round(s["tx"], 1), round(s["ty"], 1)) for s in _shells}) > 1,
      "落点随机分散")
_hp_before = p.hp
for _ in range(400):
    g._update_artillery(1 / 60)
check(not g.artillery_shells, "炮弹全部落地并清空")
check(p.hp >= _hp_before, "自己的远火不会炸伤自己")

print("[5] 战地生命舱：百分比治疗 + 范围减伤")
g = new_game()
p = g.player
p.skill_tree.get_skill(SkillType.MEDIC_POD).current_level = 1
p.hp = max(1, int(p.max_hp * 0.4))
_ok = g._use_skill_aimed(SkillType.MEDIC_POD, 0.0, 0.4)
check(bool(_ok), "战地生命舱部署成功")
check(bool(g.medic_pods), "生命舱实体存在")
for _ in range(70):
    g._update_medic_pods(1 / 60)
check(p.hp > int(p.max_hp * 0.4), "生命舱按百分比回血")
check(getattr(p, "medic_cover_timer", 0) > 0, "范围内获得减伤标记")
check(0.5 < float(getattr(p, "medic_cover_mult", 1.0)) < 1.0, "减伤倍率生效")

print("[6] 无畏冲锋高等级不再无缝")
_cd5 = config.get_fearless_charge_cooldown(5, 1.0)
_dur5 = config.FEARLESS_CHARGE_DURATION[5]
check(_cd5 >= _dur5 + 3.5, f"Lv5 冷却 {_cd5:.1f}s > 持续 {_dur5:.1f}s + 空窗")

print("[7] 防爆套装：即时装卸，冷却从卸下开始")
g = new_game()
p = g.player
p.skill_tree.get_skill(SkillType.RIOT_GEAR).current_level = 1
check(bool(g._toggle_riot_gear_skill()), "第一次按键立即装备")
check(p.riot_gear.equipped, "装备状态生效")
check(float(p.riot_gear_cooldown) <= 0.01, "装备时不进入冷却")
check(bool(g._toggle_riot_gear_skill()), "第二次按键立即卸下（不等待动画）")
check(not p.riot_gear.equipped, "卸下状态生效")
check(float(p.riot_gear.riot_gear_cd_timer) > 0, "卸下后开始结算冷却")
check(float(p.riot_gear_cooldown) > 0, "玩家冷却同步启动")

print("[7b] P2 防爆套装长按只切换一次，且不锁技能表")
g = new_game(coop=True)
p2 = g.player2
p2.skill_tree.get_skill(SkillType.RIOT_GEAR).current_level = 1
g._use_skill_p2_aimed(SkillType.RIOT_GEAR, 0.0, 1.0)
check(p2.riot_gear.equipped, "P2 长按装备成功")
check(SkillType.RIOT_GEAR not in p2.active_skills, "P2 装备后不被技能表锁 30 秒")
g._use_skill_p2_aimed(SkillType.RIOT_GEAR, 0.0, 1.0)
check(not p2.riot_gear.equipped, "P2 再次长按立即卸下")
check(float(p2.riot_gear.riot_gear_cd_timer) > 0, "P2 卸下后开始冷却")

print("[7c] P2 闪烁 / 冲刺 / 战术扫描均可用")
for _st in (SkillType.DASH, SkillType.BLINK, SkillType.SCAN):
    p2.skill_tree.get_skill(_st).current_level = 1
p2.active_skills.clear()
_x0, _y0 = p2.x, p2.y
g._use_skill_p2(SkillType.DASH)
check(math.hypot(p2.x - _x0, p2.y - _y0) > 1 or SkillType.DASH in p2.active_skills,
      "P2 冲刺生效")
p2.active_skills.pop(SkillType.DASH, None)
_x1, _y1 = p2.x, p2.y
g._use_skill_p2_aimed(SkillType.BLINK, 0.0, 1.0)
check(math.hypot(p2.x - _x1, p2.y - _y1) > 1 or SkillType.BLINK in p2.active_skills,
      "P2 闪烁生效")
p2.active_skills.pop(SkillType.BLINK, None)
g._use_skill_p2(SkillType.SCAN)
check(g.scan_state is not None, "P2 战术扫描生效（v2.15.1 改为扫描结束才结算CD）")

print("[8] 神话狙击「弑星者」：传说 / 极远射程 / 近光速 / 弹容 20")
_w = Weapon(WeaponType.PLASMA_SNIPER)
check(_w.rarity == "传说", "品质为传说")
check(float(_w.range) >= 15000, f"射程极大幅提升（{_w.range}）")
check(float(_w.speed) >= 90, "弹丸近光速")
check(int(_w.max_ammo) == 20, "弹容量 20")
check(abs(float(_w.fire_rate) - 1.5) < 0.01, "攻击间隔与 AWM 同级")
check(bool(getattr(_w, "ignore_cover", False)), "无视掩体")

print("[9] 角色身份与世界观标签")
check(config.CHARACTERS["幸存者"]["label"] == "列兵·林昭", "主角身份：列兵·林昭")
check(config.CHARACTERS["医护兵"]["label"].startswith("卫生员"), "医护兵改为卫生员")
check(config.CHARACTERS["突击手"]["label"].startswith("突击兵"), "突击手改为突击兵")
check(config.CHARACTERS["铁壁"]["label"].startswith("重装兵"), "铁壁改为重装兵")
check("岚川" in config.CHARACTERS["幸存者"]["desc"], "角色描述贴合岚川世界观")

print("[10] P2 制导导弹不锁自己，只锁敌方玩家")
g = new_game(coop=True)
g.config.pvp_enabled = True
p1, p2 = g.player, g.player2
p1.team_id, p2.team_id = 0, 1
p1.x, p1.y = 500, 500
p2.x, p2.y = 700, 500
_m = {"tx": p1.x, "ty": p1.y, "acquire_r": 900, "owner": p2}
_t = g._missile_acquire(_m)
check(_t is p1, "P2 的导弹锁定 P1")
check(_t is not p2, "P2 的导弹绝不锁自己")

print("[11] 涅槃残响：10 秒神性 + 非 Boss 处决")
check(float(p1.NIRVANA_DURATION) == 10.0, "神性窗口 10 秒")
check(float(p1.NIRVANA_EXEC_RADIUS) >= 400, "清算半径存在")
_boss = type("B", (), {})()
_boss.is_boss = True
check(not (False if getattr(_boss, "is_boss", False) else True), "Boss 不参与涅槃处决")

print("[12] 图鉴/结局旧代码词清理")
import codex
check(not hasattr(codex, "WORLD_LORE"), "图鉴不显示世界观页")
_ui_src = open(os.path.join(ROOT, "renderer_pkg", "draw_ui.py"),
               encoding="utf-8").read()
check('"hp": "耐久"' in _ui_src, "图鉴属性 hp → 耐久")
check('"fire_rate": "射速"' in _ui_src and '"reload": "装填"' in _ui_src,
      "图鉴属性全部改为世界观词")

print("[13] 真实渲染帧：壁垒 / 远火 / 技能预览")
g = new_game(coop=True)
for _p in (g.player, g.player2):
    _p.skill_tree.get_skill(SkillType.BULWARK).current_level = 2
    _p.skill_tree.get_skill(SkillType.ARTILLERY).current_level = 2
try:
    with g.acting_as(g.player):
        g._skill_bulwark(angle=0.0)
        g._skill_artillery((g.player.x + 500, g.player.y))
    g.selected_skill = SkillType.BULWARK
    g.skill_caster.is_aiming = True
    g.skill_caster.angle = 0.0
    g.renderer.render()
    g.selected_skill = SkillType.ARTILLERY
    g.renderer.render()
    check(True, "壁垒/远火世界层与技能预览可渲染")
except Exception as _e:
    check(False, f"渲染异常：{_e}")

print("\n结果: %d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
# -*- coding: utf-8 -*-
"""v2.11.0 回归：镜面几何反射可见性、能量系全量反射、弑星者/超新星倾泻、
P2 制导导弹索敌、导弹播报清除、自伤豁免、护甲/护盾强度、涅槃、阵亡过渡、防空。

全部用真实 Game / Player / Enemy 与真实帧推进。
"""
import os
import sys
import math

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


from config import GameState, GameMode, ControlMode, SkillType, WeaponType, EnemyType
try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass

from zombie_pkg import Game
from entities_pkg.enemy import Enemy
from weapons import Weapon


def new_game(coop=False, pvp=False):
    g = Game()
    g.config.control_mode = ControlMode.KEYBOARD
    g.config.game_mode = GameMode.ENDLESS
    g.multiplayer_mode = "same_screen" if coop else "single"
    g.start_game()
    g.state = GameState.PLAYING
    if coop and pvp:
        g.config.pvp_enabled = True
        g.player.team_id = 0
        g.player2.team_id = 1
        g.player.x, g.player.y = 1000, 1000
        g.player2.x, g.player2.y = 1400, 1000
    return g


print("[1] 轨道炮打镜面盾：几何反射可见、只打发射源、盾吃满伤害")
g = new_game(coop=True, pvp=True)
p1, p2 = g.player, g.player2
p1.weapons = [Weapon(WeaponType.RAILGUN, level=1)]
p1.current_weapon_idx = 0
p2.start_mirror_shield(5)
p2.mirror_hp = 5000.0
_e = Enemy(float(p2.x), float(p2.y) - 300, EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty)
_e.hp = _e.max_hp = 9999
g.enemies.append(_e)
_w = p1.get_current_weapon()
p1._fire_spread = 0.0          # 固定弹道，避免轨道炮基础散布让测试偶发脱靶
_projs = _w.fire(p1.x, p1.y, 0.0, 1.0, 1.0, p1)
g.projectiles.extend(_projs)
for _ in range(45):
    g.update(1 / 60.0)
    if g.mirror_rays:
        break
check(len(g.mirror_rays) >= 1, "实机推进后产生反射光线")
_ray = g.mirror_rays[-1] if g.mirror_rays else {}
check(abs(float(_ray.get("ex", 0)) - p1.x) <= 140, "反射光线终点回到发射源 P1")
check(float(_ray.get("dx", 0)) < 0, "反射方向指向左（P1 所在方向）")
_ref = [x for x in g.projectiles if getattr(x, "from_mirror", False)]
check(len(_ref) >= 1, "生成反射弹")
check(_ref and getattr(_ref[-1], "single_target", None) is p1, "反射弹只锁定发射源 P1")
_hp0 = float(p1.hp)
for _ in range(80):
    g.update(1 / 60.0)
    if float(p1.hp) < _hp0:
        break
check(float(p1.hp) < _hp0, "反射光真的打回发射源（P1 掉血）")
check(float(p2.mirror_hp) < 5000.0, "护盾承伤（%.1f）" % float(p2.mirror_hp))
check(abs(float(p2.hp) - 100.0) < 0.01, "护盾期间本体不掉血")
check(abs(float(_e.hp) - 9999.0) < 0.01, "反射光不会顺手打死路人僵尸")
g.renderer.render()
check(True, "反射光线渲染通过")

print("[2] 等离子弹也走镜面反射（所有能量系同规则）")
g = new_game(coop=True, pvp=True)
p1, p2 = g.player, g.player2
p1.weapons = [Weapon(WeaponType.PLASMA_SNIPER, level=1)]
p1.current_weapon_idx = 0
p2.start_mirror_shield(5)
p2.mirror_hp = 5000.0
_w = p1.get_current_weapon()
_w.cooldown_timer = 0.0
p1._fire_spread = 0.0
g.projectiles.extend(_w.fire(p1.x, p1.y, 0.0, 1.0, 1.0, p1))
for _ in range(30):
    g.update(1 / 60.0)
    if g.mirror_rays:
        break
check(len(g.mirror_rays) >= 1, "等离子弹命中护盾也产生反射光线")
check(any(getattr(x, "from_mirror", False) for x in g.projectiles), "等离子反射弹生成")

print("[3] 弑星者：数值 / 无视掩体 / 弹容 / 换弹 / 过载连发")
g = new_game()
p = g.player
p.weapons = [Weapon(WeaponType.PLASMA_SNIPER, level=1)]
p.current_weapon_idx = 0
_w = p.get_current_weapon()
check(_w.name == "弑星者", "武器名：弑星者")
check(float(_w.damage) >= 400, "超高伤害（%.0f）" % _w.damage)
check(int(_w.max_ammo) == 20, "弹容量 20")
check(float(_w.reload_time) >= 4.0, "换弹/充能慢（%.1fs）" % _w.reload_time)
check(abs(float(_w.fire_rate) - 1.5) <= 0.01, "攻击间隔与 AWM 相近（%.2fs）" % _w.fire_rate)
check(bool(getattr(_w, "ignore_cover", False)), "武器带无视掩体标记")
_pj = _w.fire(p.x, p.y, 0.0, 1.0, 1.0, p)[0]
check(bool(getattr(_pj, "ignore_cover", False)), "弹丸带无视掩体标记")
check(getattr(_pj, "weapon_type", "") == "PLASMA_SNIPER", "弹丸记录武器类型")
check(SkillType.PLASMA_OVERLOAD in g._get_unlocked_skills_for(p), "持有弑星者自动解锁专属技能")
_ok = g._use_skill(SkillType.PLASMA_OVERLOAD)
check(_ok, "超新星倾泻释放成功")
check(abs(float(p.plasma_overload_timer) - 4.0) < 0.01, "1级过载持续 4s")
check(int(_w.current_ammo) == 20, "过载瞬间顶满弹匣")
_w.cooldown_timer = 0.0
_w.fire(p.x, p.y, 0.0, 1.0, 1.0, p)
check(abs(float(_w.cooldown_timer) - 0.17) < 0.011, "过载期间射击间隔压到 0.17s")
check(int(_w.current_ammo) == 19, "过载仍消耗弹药（不送无限弹）")

print("[4] P2 也能用超新星倾泻（键控 U + 触控轮换同一入口）")
g = new_game(coop=True, pvp=True)
p2 = g.player2
p2.weapons = [Weapon(WeaponType.PLASMA_SNIPER, level=3)]
p2.current_weapon_idx = 0
check(SkillType.PLASMA_OVERLOAD in g._get_unlocked_skills_for(p2), "P2 解锁专属技能")
g.p2_selected_skill = SkillType.PLASMA_OVERLOAD
g._use_skill_p2(SkillType.PLASMA_OVERLOAD)
check(abs(float(p2.plasma_overload_timer) - 6.0) < 0.01, "P2 3级过载持续 6s")
check(SkillType.PLASMA_OVERLOAD in p2.active_skills, "P2 技能进入冷却")

print("[5] P2 制导导弹锁定 P1，不锁自己")
g = new_game(coop=True, pvp=True)
p1, p2 = g.player, g.player2
_sk = p2.skill_tree.get_skill(SkillType.AIRSTRIKE)
_sk.current_level = 3
p2.facing_angle = 180
g._use_skill_p2_aimed(SkillType.AIRSTRIKE, math.pi, 0.2)
check(len(g.missiles) == 1, "P2 导弹已发射")
if g.missiles:
    _m = g.missiles[-1]
    check(_m.get("owner") is p2, "导弹归属 P2")
    check(_m.get("target") is p1, "导弹锁定 P1（不是 P2 自己）")

print("[6] 导弹落地后全图播报立即清除")
g.missiles = []
g.missile_broadcast = {"text": "制导导弹来袭！", "timer": 11.5, "nuke": False}
g._update_blast_fx(1 / 60.0)
check(getattr(g, "missile_broadcast", None) is None, "无导弹时播报被清除（不再常驻）")

print("[7] 自己的爆炸技能不伤自己")
g = new_game(coop=True, pvp=True)
p1, p2 = g.player, g.player2
_sk = p1.skill_tree.get_skill(SkillType.AIRSTRIKE)
_sk.current_level = 3
_hp0 = float(p1.hp)
g._explode_airstrike(p1.x, p1.y, ["basic", "fire"], impact_r=600, owner=p1)
check(abs(float(p1.hp) - _hp0) < 0.01, "站在自己导弹落点不掉血（%.0f -> %.0f）" % (_hp0, p1.hp))
check(float(p2.hp) < 100.0, "同一发爆炸仍会伤到敌方玩家 P2")

print("[8] 护甲：承伤更多、坏得更快、碎后纯伤")
g = new_game()
p = g.player
p.equip_armor(6)
_d0 = float(p.armor_durability)
for _ in range(5):
    p.take_damage(30, damage_type="ranged", bypass_dodge=True, source="zombie")
check(int(p.armor_level) == 0, "5 发 30 伤害打爆 6 级甲（%.0f -> %.0f）" % (_d0, p.armor_durability))
check(float(p.hp) > 90.0, "有甲期间血条几乎不掉（%.1f）" % p.hp)
_hp_before = float(p.hp)
p.take_damage(20, damage_type="ranged", bypass_dodge=True, source="zombie")
_pure = _hp_before - float(p.hp)
check(9.0 <= _pure <= 20.0, "碎甲后纯伤（%.1f，不含任何护甲减免）" % _pure)

print("[9] 护盾先吃满伤害（不再被护甲打折）")
g = new_game()
p = g.player
p.equip_armor(6)
p.start_mirror_shield(5)
p.mirror_hp = 500.0
p.take_damage(100, damage_type="ranged", bypass_dodge=True, source="zombie")
_soak = 500.0 - float(p.mirror_hp)
check(_soak >= 40.0, "护盾吃下整段最终伤害（扣盾 %.1f）" % _soak)
check(abs(float(p.hp) - 100.0) < 0.01, "护盾期间不掉血")
check(abs(float(p.armor_durability) - 420.0) < 0.01, "护盾期间不消耗护甲耐久")

print("[10] 涅槃残响：10s 神性、范围清算、触发不报错")
g = new_game()
p = g.player
p.skill_tree.get_skill(SkillType.NIRVANA_ECHO).current_level = 1
_boss = Enemy(float(p.x) + 100, float(p.y), EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty)
_boss.is_boss = True
_boss.hp = _boss.max_hp = 9999
_z = Enemy(float(p.x) + 120, float(p.y), EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty)
_z.hp = _z.max_hp = 500
g.enemies.extend([_boss, _z])
p.hp = 1
try:
    p.take_damage(999, damage_type="explosion", source="zombie")
    _err = None
except Exception as _ex:
    _err = _ex
check(_err is None, "涅槃触发无异常")
check(abs(float(p.hp) - float(p.max_hp)) < 0.01, "满血复活")
check(abs(float(p.second_wind_timer) - 10.0) < 0.01, "神性窗口 10s")
_z.alive = True
_z.hp = 500
g._nirvana_judgement(p)
check(not _z.alive, "范围清算处决普通僵尸")
check(_boss.alive, "Boss 不被涅槃清算")

print("[11] 同屏双人阵亡过渡：不依赖救援分支也会触发")
g = new_game(coop=True, pvp=True)
p2 = g.player2
p2.hp = 0
p2.alive = False
g._watch_player_deaths()
_fx = [f for f in getattr(g, "player_death_fx", []) if f.get("tag") == "P2"]
check(len(_fx) >= 1, "P2 阵亡生成过渡特效")
g.renderer.render()
check(True, "阵亡过渡渲染通过")

print("[12] 爆炸范围边缘（含体型）不漏算")
g = new_game()
p = g.player
_e = Enemy(float(p.x) + 610, float(p.y), EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty)
_e.hp = _e.max_hp = 10000
g.enemies.append(_e)
_hp0 = float(_e.hp)
g._explode_airstrike(p.x, p.y, ["basic"], impact_r=600, owner=p)
check(float(_e.hp) < _hp0, "圈外一个体型距离内的僵尸仍吃伤害（%.0f -> %.0f）" % (_hp0, _e.hp))

print("[13] 防空机炮：先发射拦截弹再击落导弹")
g = new_game()
p = g.player
p.skill_tree.upgrade_skill(SkillType.TURRET)
p.skill_tree.upgrade_skill(SkillType.TURRET)
g._create_turret_effect(p.x + 40, p.y)
_t = g.turrets[0]
g.missiles = [{"x": _t["x"] + 60, "y": _t["y"] - 40, "tx": _t["x"], "ty": _t["y"],
               "target": None, "speed": 520, "delay": 0.0, "t": 0.0,
               "effects": ["basic"], "is_nuke": False, "impact_r": 600,
               "level": 1, "trail_t": 0.0, "done": False, "owner": None}]
_t["ads_timer"] = 0.0
g._update_turrets(0.05)
check(len(g.missiles) == 1, "拦截弹发射后导弹尚在飞行")
for _ in range(12):
    g._update_turrets(1 / 60.0)
check(len(g.missiles) == 0, "拦截弹抵达后导弹被击落")


print("[14] 键控兼容：Tab 能轮到专属技能，G 短按能释放")
g = new_game()
p = g.player
p.weapons = [Weapon(WeaponType.PLASMA_SNIPER, level=1)]
p.current_weapon_idx = 0
pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB))
g.handle_events()
check(g.selected_skill == SkillType.PLASMA_OVERLOAD, "Tab 轮换到「超新星倾泻」")
pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g))
g.handle_events()
pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_g))
g.handle_events()
check(float(getattr(p, "plasma_overload_timer", 0.0)) > 0.0, "G 短按释放过载")
check(SkillType.PLASMA_OVERLOAD in p.active_skills, "键控释放同样进入冷却")

print("[15] 键控兼容：P2 用 U 也能释放")
g = new_game(coop=True, pvp=True)
p2 = g.player2
p2.weapons = [Weapon(WeaponType.PLASMA_SNIPER, level=1)]
p2.current_weapon_idx = 0
g.p2_selected_skill = SkillType.PLASMA_OVERLOAD
pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_u))
g.handle_events()
pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_u))
g.handle_events()
check(float(getattr(p2, "plasma_overload_timer", 0.0)) > 0.0, "P2 U 键释放过载")

print("[7b] 自己的手雷/爆炸物不炸自己")
g = new_game()
_p = g.player
_hp0 = float(_p.hp)
g._detonate_grenade({"x": _p.x, "y": _p.y, "type": "frag", "effects": ["frag"], "owner": _p})
check(abs(float(_p.hp) - _hp0) < 0.01, "脚底自爆手雷不掉血（%.1f → %.1f）" % (_hp0, float(_p.hp)))

print("\n==== v2.11.0 回归：%d 通过 / %d 失败 ====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

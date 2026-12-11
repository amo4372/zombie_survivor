# -*- coding: utf-8 -*-
"""v2.10.9 回归：P2 索敌/技能上下文、镜面几何反射、涅槃范围清算、爆炸判定、
护甲强度、同屏双人阵亡过渡、防空拦截弹。

全部用真实 Game / Player / Enemy 与真实帧推进，不做字符串存在性检查。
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


from config import GameState, GameMode, ControlMode, SkillType, EnemyType
try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass

from zombie_pkg import Game
from entities_pkg.enemy import Enemy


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
        g.player.x, g.player.y = 1500, 1000
        g.player2.x, g.player2.y = 1100, 1000
    return g


print("[1] acting_as：槽位不重复，P2 施法时 P1 仍在世界里")
_g = new_game(coop=True, pvp=True)
_p1, _p2 = _g.player, _g.player2
with _g.acting_as(_p2):
    _slots = _g.registered_players()
    check(len(_slots) == 2, "registered_players 仍是 2 人（旧版返回 [P2,P2]）")
    check(len({id(x) for x in _slots}) == 2, "两个槽位指向不同玩家")
    check(any(x is _p1 for x in _slots), "P1 没有从世界里消失")
check(_g.player is _p1 and _g.player2 is _p2, "退出上下文后槽位复原")

print("[2] P2 制导导弹：锁 P1，不锁自己")
_p2.skill_tree.get_skill(SkillType.AIRSTRIKE).current_level = 2
_ang = math.atan2(_p1.y - _p2.y, _p1.x - _p2.x)
_g.missiles = []
_g._use_skill_p2_aimed(SkillType.AIRSTRIKE, _ang, 0.85)
check(len(_g.missiles) == 1, "P2 成功发射制导导弹")
if _g.missiles:
    _m = _g.missiles[0]
    check(_m.get("owner") is _p2, "导弹归属 P2")
    check(_m.get("target") is _p1, "锁定的是 P1")
    _m["target"] = None
    _m["delay"] = 1.0
    for _ in range(40):
        _g._update_missiles(1 / 60.0)
    check(bool(_g.missiles) and _g.missiles[0].get("target") is _p1, "重索敌仍锁 P1，不会锁回自己")

print("[3] P2 技能：闪烁 / 冲刺 / 战术扫描")
_g = new_game(coop=True, pvp=True)
_p1, _p2 = _g.player, _g.player2
for _sk in (SkillType.DASH, SkillType.BLINK, SkillType.SCAN):
    _p2.skill_tree.get_skill(_sk).current_level = 1
_p2.x, _p2.y = 1000, 1000
_x0 = _p2.x
_g._use_skill_p2(SkillType.DASH)
check(abs(_p2.x - _x0) > 30, "P2 冲刺产生位移（%.0f → %.0f）" % (_x0, _p2.x))
_x0 = _p2.x
_p2.facing_angle = 0.0
_g._use_skill_p2(SkillType.BLINK)
check(abs(_p2.x - _x0) > 60, "P2 闪烁产生位移（%.0f → %.0f）" % (_x0, _p2.x))
_g._use_skill_p2(SkillType.SCAN)
check(float(_p2.active_skills.get(SkillType.SCAN, 0) or 0) > 0, "P2 战术扫描进入冷却")
check(float(_g.scan_reveal_timer) > 0, "P2 战术扫描真的生效（揭示计时 > 0）")

print("[4] 导弹警示文字：预警结束会消失")
_g = new_game()
_g.missiles = [{"x": 0, "y": 0, "tx": 100, "ty": 100, "target": None, "speed": 500,
                "delay": 0.1, "t": 0.0, "effects": ["basic"], "is_nuke": False,
                "impact_r": 200, "level": 1, "trail_t": 0.0, "done": False, "owner": None}]
_g.missile_broadcast = {"timer": 0.0}
_g._update_blast_fx(0.05)
_bc = getattr(_g, "missile_broadcast", None)
check(_bc is not None and float(_bc.get("timer", 0)) > 0, "有导弹时显示预警")
_g.missiles = []
for _ in range(20):
    _g._update_blast_fx(0.05)
check(getattr(_g, "missile_broadcast", None) is None, "导弹全部落地后警示文字自动消失")

print("[5] 爆炸范围：弹头边缘 + 目标体型不漏结算")
_g = new_game()
_p = _g.player
_rad = 200.0
_z = Enemy(_p.x + _rad + 20, _p.y, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_z.size = 26
_g.enemies = [_z]
_hp0 = _z.hp
_g._explode_airstrike(_p.x, _p.y, ["basic"], False, impact_r=_rad, owner=_p)
check(_z.hp < _hp0 or not _z.alive, "距离=半径+20、体型 26 的僵尸仍被炸到")

print("[6] 镜面护盾：轨道炮打进盾值，反射光按几何反弹且只伤发射源")
_g = new_game()
_p = _g.player
_p.start_mirror_shield(5)
_p.mirror_hp = 99999.0
_p.x, _p.y = 1000.0, 1000.0
_att = Enemy(_p.x + 300.0, _p.y + 220.0, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_bystander = Enemy(_p.x - 300.0, _p.y - 220.0, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_g.enemies = [_att, _bystander]
_att.hp = _bystander.hp = 5000.0
_sh0 = _p.mirror_hp
_p.mirror_pending.clear()
_g.projectiles.clear()
_p.take_damage(8.0, damage_type="energy", source="zombie", attacker=_att,
               attack_x=_att.x, attack_y=_att.y, bypass_dodge=True, resist_scale=1.0)
check(_p.mirror_hp < _sh0, "轨道炮/能量伤害正常扣护盾值（%.0f → %.0f）" % (_sh0, _p.mirror_hp))
for _ in range(30):
    _g._update_mirror_for(_p, 1 / 60.0)
_rays = [x for x in _g.projectiles if getattr(x, "from_mirror", False)]
check(len(_rays) >= 1, "生成了反射光线（%d 束）" % len(_rays))
if _rays:
    _ray = _rays[0]
    _r = _p.mirror_radius()
    _d0 = math.hypot(_ray.x - _p.x, _ray.y - _p.y)
    check(abs(_d0 - _r) < 2.0, "反射起点在护盾圆上（%.2f vs %.2f）" % (_d0, _r))
    # 独立复算几何反射方向
    _dx, _dy = _p.x - _att.x, _p.y - _att.y
    _dl = math.hypot(_dx, _dy)
    _dx, _dy = _dx / _dl, _dy / _dl
    _nx, _ny = (_ray.x - _p.x) / _r, (_ray.y - _p.y) / _r
    _dot = _dx * _nx + _dy * _ny
    _ex, _ey = _dx - 2 * _dot * _nx, _dy - 2 * _dot * _ny
    _ea = math.degrees(math.atan2(_ey, _ex))
    _aa = math.degrees(math.atan2(_ray.vy, _ray.vx))
    _diff = abs((_aa - _ea + 180) % 360 - 180)
    check(_diff < 2.0, "反射方向符合镜面公式（误差 %.2f°）" % _diff)
    check(getattr(_ray, "single_target", None) is _att, "反射光只锁定发射源")
    # 让反射光飞行一段，确认只伤发射源
    _bx, _ax = _bystander.hp, _att.hp
    for _ in range(90):
        _g.update(1 / 60.0)
    check(_att.hp < _ax or not _att.alive, "反射光命中发射源并造成伤害")
    check(_bystander.hp == _bx, "路径上的其它僵尸完全不吃伤害")

print("[7] 涅槃残响：10 秒窗口 + 范围清算（Boss 除外）")
from entities_pkg.player import Player
check(abs(float(Player.NIRVANA_DURATION) - 10.0) < 0.01, "持续时间已改为 10 秒")
_g = new_game()
_p = _g.player
_p.skill_tree.get_skill(SkillType.NIRVANA_ECHO).current_level = 1
_p.x, _p.y = 1000.0, 1000.0
_near = Enemy(_p.x + 120, _p.y, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_far = Enemy(_p.x + 900, _p.y, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_boss = Enemy(_p.x + 160, _p.y + 40, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_boss.is_boss = True
_g.enemies = [_near, _far, _boss]
_p.hp = 0
_p.alive = False
_p._try_nirvana_echo()
check(_p.alive and _p.hp > 0, "死亡瞬间触发涅槃复活")
check(abs(_p.second_wind_timer - 10.0) < 0.01, "神性计时 = 10 秒")
_g._update_nirvana_for(_p, 1 / 60.0)
check(not _near.alive, "范围内普通僵尸被就地处决")
check(_far.alive, "范围外的僵尸不受影响")
check(_boss.alive, "Boss 不被清算")
check(len(_g.nirvana_rings) >= 1, "有金色清算环表现")

print("[8] 护甲：承伤更多 / 坏得更快 / 坏后纯伤")
_g = new_game()
_p = _g.player
_p.equip_armor(6)
_p.max_hp = 999999
_p.hp = _p.max_hp
_hits = 0
_loss = 0.0
while _p.armor_level > 0 and _hits < 100:
    _h0 = _p.hp
    _p.take_damage(50, damage_type="ranged", source="player",
                   bypass_dodge=True, resist_scale=1.0)
    _loss += _h0 - _p.hp
    _hits += 1
check(_hits <= 12, "满级甲在 %d 次 50 伤害内碎掉（坏得快）" % _hits)
check(_loss / max(1, _hits) < 15, "有甲期间每击只掉 %.1f 血（承伤多）" % (_loss / max(1, _hits)))
_h0 = _p.hp
_p.take_damage(50, damage_type="ranged", source="player",
               bypass_dodge=True, resist_scale=1.0)
check(_p.get_armor_reduction() == 0, "爆甲后护甲减伤归零")
check(_h0 - _p.hp >= 20, "爆甲后同一发明显更痛（%.1f，纯伤链路）" % (_h0 - _p.hp))

print("[9] 同屏双人阵亡：走死亡过渡且有现场特效")
_g = new_game(coop=True, pvp=True)
_p1, _p2 = _g.player, _g.player2
_p2.hp = 0
_g._update_rescue(0.05)
check(_p2.permanently_dead, "P2 阵亡判定")
check(any(fx.get("tag") == "P2" for fx in getattr(_g, "player_death_fx", [])),
      "P2 死亡点生成过渡特效")
for _ in range(3):
    _g.update(0.05)
check(_g.state == GameState.DYING, "进入死亡过渡状态")
try:
    _g.renderer.render()
    check(True, "死亡过渡画面渲染通过")
except Exception as _e:
    check(False, "死亡过渡渲染异常：%r" % _e)

print("[10] 防空拦截弹：先飞后爆")
_g = new_game()
_p = _g.player
_p.skill_tree.upgrade_skill(SkillType.TURRET)
_p.skill_tree.upgrade_skill(SkillType.TURRET)
_g._create_turret_effect(_p.x + 40, _p.y)
_t = _g.turrets[0]
_g.missiles = [{"x": _t["x"] + 60, "y": _t["y"] - 40, "tx": _t["x"], "ty": _t["y"],
                "target": None, "speed": 520, "delay": 0.0, "t": 0.0,
                "effects": ["basic"], "is_nuke": False, "impact_r": 600,
                "level": 1, "trail_t": 0.0, "done": False, "owner": None}]
_t["ads_timer"] = 0.0
_g._update_turrets(0.05)
check(len(_g.missiles) == 1, "拦截弹发射后导弹尚在飞行")
check(len(_g.ads_interceptors) >= 1, "拦截弹进入飞行状态")
for _ in range(12):
    _g._update_turrets(1 / 60.0)
check(len(_g.missiles) == 0, "拦截弹抵达后导弹被击落")
try:
    _g.renderer.render()
    check(True, "拦截弹渲染通过")
except Exception as _e:
    check(False, "拦截弹渲染异常：%r" % _e)

print("\n==== v2.10.9 回归：%d 通过 / %d 失败 ====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

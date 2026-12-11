# -*- coding: utf-8 -*-
"""v2.10.6 新技能：能量镜面护盾 / 涅槃残响

全部用真实游戏对象 + 真实帧推进验证（不是只检查代码里有没有字符串）：
  1. 技能表结构：依赖、等级、满级改名、被动 1 级无前置
  2. 主动释放：护盾值 / 持续时间 / 返还比例 / 进入 CD
  3. 僵尸近战 → 按比例返还给僵尸；护盾值随受击下降；耗尽破碎
  4. 敌方玩家伤害 → 返还给玩家；"镜面"伤害不会二次反弹（防无限弹射）
  5. 轨道炮 → 生成反向真实弹道（按入射角原路反射）
  6. 满级镜界：格挡一次伪神处决（只挡一次）
  7. 涅槃残响：死亡→满血复活、30 秒 buff、免疫处决、结束后血量降到 1、每局一次
  8. 联机：客户端施法由主机执行，快照把护盾/残响状态传回客户端
  9. 三模式跑帧 + 两端渲染不崩
"""
import os
import sys
import time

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
from net import GameClient
from entities_pkg.enemy import Enemy
from weapons import Projectile

# 假输入（联机段用）
WHO = {"who": "host"}
KEYS = {"host": {}, "client": {}}
MOUSE = {"host": {"pos": (640, 360), "left": False},
         "client": {"pos": (900, 360), "left": False}}


class _KeyState:
    def __init__(self, mapping):
        self._m = mapping

    def __getitem__(self, k):
        return bool(self._m.get(int(k), False))

    def __len__(self):
        return 512


_orig_key = pygame.key.get_pressed
_orig_mouse = pygame.mouse.get_pressed
_orig_pos = pygame.mouse.get_pos
pygame.key.get_pressed = lambda: _KeyState(KEYS[WHO["who"]])
pygame.mouse.get_pressed = lambda *a, **kw: (1 if MOUSE[WHO["who"]]["left"] else 0, 0, 0)
pygame.mouse.get_pos = lambda: MOUSE[WHO["who"]]["pos"]


def new_game(mode=GameMode.ENDLESS, coop=False):
    g = Game()
    g.config.control_mode = ControlMode.KEYBOARD
    g.config.game_mode = mode
    g.multiplayer_mode = "same_screen" if coop else "single"
    g.start_game()
    g.state = GameState.PLAYING
    return g


def pump_pair(h, c, seconds=0.35, dt=1 / 60.0):
    _t = time.time()
    while time.time() - _t < seconds:
        WHO["who"] = "host"
        try:
            h.update(dt)
        except Exception as e:
            print("  pump host error:", repr(e))
            break
        WHO["who"] = "client"
        try:
            c.update(dt)
        except Exception as e:
            print("  pump client error:", repr(e))
            break
        try:
            h.enemies = []
        except Exception:
            pass
        time.sleep(0.001)


# ======================================================================
print("[1] 技能表结构")
_g = new_game()
_tree = _g.player.skill_tree
_mirror = _tree.get_skill(SkillType.ENERGY_MIRROR)
_echo = _tree.get_skill(SkillType.NIRVANA_ECHO)
check(_mirror is not None and _mirror.is_active, "能量镜面护盾存在且是主动技能")
check(_mirror.max_level == 5 and _mirror.current_level == 0, "镜面护盾 5 级、初始 0 级")
check([r[0] for r in _mirror.requires] == [SkillType.ARMOR_UP],
      "镜面护盾依赖『魔法抗性强化』")
check(_echo is not None and (not _echo.is_active) and _echo.max_level == 1 and not _echo.requires,
      "涅槃残响是被动、只能升 1 级、无前置")
check(_tree.skill_category_of(SkillType.ENERGY_MIRROR) == "生存" and
      _tree.skill_category_of(SkillType.NIRVANA_ECHO) == "生存",
      "两个新技能归入生存系（会影响技能倾向）")

# 满级改名
_mirror.current_level = 5
_tree.skill_points = 1
_tree.upgrade_skill(SkillType.ENERGY_MIRROR)  # 已满级不会升
check(_mirror.name == "能量镜面护盾", "未触发升级时名字不变（满级由升级路径改名）")

# ======================================================================
print("[2] 主动释放：护盾值 / 时长 / 返还 / CD")
_g = new_game()
_p = _g.player
_p.skill_tree.get_skill(SkillType.ARMOR_UP).current_level = 1
_m = _p.skill_tree.get_skill(SkillType.ENERGY_MIRROR)
_m.current_level = 3
_g.selected_skill = SkillType.ENERGY_MIRROR
check(_g._use_skill(SkillType.ENERGY_MIRROR) is True, "技能可以释放")
check(_p.mirror_active and _p.mirror_hp > 0, "护盾已展开（%.0f 点）" % _p.mirror_hp)
check(abs(_p.mirror_reflect - 0.36) < 1e-6, "3 级返还 36%%（实际 %.0f%%）" % (_p.mirror_reflect * 100))
check(SkillType.ENERGY_MIRROR in _p.active_skills, "释放后进入冷却")
check(_g._use_skill(SkillType.ENERGY_MIRROR) is False, "冷却中无法重复释放")
check(SkillType.ENERGY_MIRROR in _g._get_unlocked_skills(), "镜面护盾出现在已解锁技能栏（Tab/轮盘可选）")

# ======================================================================
print("[3] 僵尸近战 → 按比例返还")
_g = new_game()
_p = _g.player
_p.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 1
_g._skill_energy_mirror()
_z = Enemy(_p.x + 40, _p.y, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_g.enemies = [_z]
_z.hp = 100000.0                       # 不让它被反死，方便算比例
_shield0 = _p.mirror_hp
_hp0 = _p.hp
_dealt = _p.take_damage(100, damage_type="melee", attack_x=_z.x, attack_y=_z.y, attacker=_z)
# v2.10.7 起护盾是「真减伤盾」：伤害先打进护盾值，打穿才落到血条
_dealt = float(_dealt or 0)
check(_p.hp == _hp0, "护盾吸收全部伤害，本体不掉血（护盾剩余 %.1f）" % _p.mirror_hp)
_soaked = _shield0 - _p.mirror_hp
check(_soaked > 0, "护盾值按承受的伤害下降（%.1f → %.1f）" % (_shield0, _p.mirror_hp))
check(len(_p.mirror_pending) == 1, "生成了 1 条返还事件")
_g._update_mirror(1 / 60.0)
_z_hit = 100000.0 - _z.hp
check(abs(_z_hit - _soaked * 0.24) < 1.0,
      "僵尸被返还 %.1f 点（期望 %.1f，24%%）" % (_z_hit, _soaked * 0.24))
check(abs(_p.mirror_reflect_total - _z_hit) < 1.0, "累计反伤统计正确")
check(_p.hp == _hp0, "护盾期间本体不掉血（护盾先承伤）")

# 护盾耗尽 → 破碎（弱鸡 Mod 会把伤害减半，所以直接把护盾压到很薄再打）
_p.mirror_hp = 8.0
_p.take_damage(200, damage_type="melee", attack_x=_z.x, attack_y=_z.y, attacker=_z)
check(_p.mirror_active is False and _p.mirror_hp == 0, "护盾值耗尽后破碎")
for _i in range(40):                    # 破碎文案在闪白 0.35s 结束后弹
    _g._update_mirror(1 / 60.0)
check(any("破碎" in str(getattr(t, "text", "")) for t in _g.floating_texts), "破碎有提示")

# ======================================================================
print("[4] 敌方玩家伤害返还 + 不会二次弹射")
_g = new_game(coop=True)
_p1, _p2 = _g.player, _g.player2
check(_p2 is not None and _p2 in _g._all_players(), "同屏双人：P2 在真实玩家注册表里")
_p1.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 5
_g._skill_energy_mirror()
_p2.hp = _p2.max_hp = 500
_d = _p1.take_damage(60, damage_type="ranged", attack_x=_p2.x, attack_y=_p2.y,
                     attacker=_p2, source="player", bypass_dodge=True)
_g._update_mirror(1 / 60.0)
check(_p2.hp < 500, "P2 被返还 %.1f 点" % (500 - _p2.hp))
# P2 也开盾，返还伤害不应被再次返还（damage_type=mirror）
_p2.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 5
_p2.start_mirror_shield(5)
_p1.hp = _p1.max_hp = 500
_pend_before = len(_p2.mirror_pending)
_p2.take_damage(30, damage_type="mirror", attacker=_p1, source="player")
check(len(_p2.mirror_pending) == _pend_before, "镜面伤害不会二次反弹（防无限弹射）")

# ======================================================================
print("[5] 轨道炮：按入射角原路反射")
_g = new_game()
_p = _g.player
_p.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 2
_g._skill_energy_mirror()
_shooter = new_game().player
_shooter.x, _shooter.y = _p.x - 300, _p.y
_p.take_damage(40, damage_type="ranged", attack_x=_shooter.x, attack_y=_shooter.y,
               attacker=_shooter, source="player", is_railgun=True, incoming_angle=180.0)
_pend = list(_p.mirror_pending)
check(_pend and _pend[0].get("kind") == "rail", "轨道炮命中生成『原路反射』事件")
check(abs(float(_pend[0].get("angle", 0)) - 180.0) < 1e-6, "反射角=入射角（180°）")
_n0 = len(_g.projectiles)
_g._update_mirror(1 / 60.0)
_new = [pr for pr in _g.projectiles[_n0:] if getattr(pr, "is_rail", False)]
check(len(_new) == 1, "生成了 1 发反射轨道炮弹")
check(_shooter.hp >= _shooter.max_hp - 1e-6, "反射只走弹道，不再额外结算一次即时伤害（无双重倍率）")
if _new:
    _pr = _new[0]
    check(_pr.owner is _p, "反射弹归属被攻击的玩家")
    check(abs(float(_pr.vx) - (-26.0)) < 1.0 and abs(float(_pr.vy)) < 1.0,
          "反射弹朝攻击者方向飞（vx=%.1f）" % float(_pr.vx))
    check(float(_pr.damage) > 0, "反射弹带真实伤害（%.1f）" % float(_pr.damage))

# ======================================================================
print("[6] 满级镜界：格挡一次伪神处决")
_g = new_game()
_p = _g.player
_p.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 5
_g._skill_energy_mirror()
check(_p.mirror_exec_block == 1, "满级展开时获得 1 次格挡处决")
from zombie_pkg.mix_falsegod import begin_execution
_st = {"executions": [], "fx": []}
begin_execution(_g, _st, _p, "测试处决")
check(len(_st["executions"]) == 0 and _p.mirror_exec_block == 0,
      "处决被镜界挡下（未进入处决队列）")
begin_execution(_g, _st, _p, "第二次处决")
check(len(_st["executions"]) == 1, "格挡次数用完 → 第二次处决正常生效")
_st["executions"].clear()

# 先开盾、后升满级：升级瞬间也要发格挡次数（旧版只在施放时发，会白升）
_g = new_game()
_p = _g.player
_p.skill_tree.get_skill(SkillType.ARMOR_UP).current_level = 1
_m = _p.skill_tree.get_skill(SkillType.ENERGY_MIRROR)
_m.current_level = 4
_g._skill_energy_mirror()
check(_p.mirror_exec_block == 0, "4 级开盾没有格挡次数")
_p.skill_tree.skill_points = 1
_p.skill_tree.upgrade_skill(SkillType.ENERGY_MIRROR)
check(_m.current_level == 5 and _m.name == "镜界·逆神之镜", "升到满级后技能改名")
check(_p.mirror_exec_block == 1 and _p.mirror_level == 5,
      "先开盾后升满级也能拿到 1 次格挡")
_st2 = {"executions": []}
begin_execution(_g, _st2, _p, "升级后处决")
check(len(_st2["executions"]) == 0, "升级后立刻能挡下处决")

# 满级但没开盾：镜界是常驻的，同样保留 1 次格挡
_g = new_game()
_p = _g.player
_p.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 5
_p.mirror_level = 5
_p.mirror_exec_block = 1
_st3 = {"executions": []}
begin_execution(_g, _st3, _p, "未开盾处决")
check(len(_st3["executions"]) == 0, "满级未开盾也能挡一次处决")

# ======================================================================
print("[7] 涅槃残响：死亡复活 → 30 秒神性 → 崩解到 1")
_g = new_game()
_p = _g.player
_p.skill_tree.get_skill(SkillType.NIRVANA_ECHO).current_level = 1
_p.hp = 1
_z = Enemy(_p.x + 30, _p.y, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_g.enemies = [_z]
_p.take_damage(9999, damage_type="melee", attack_x=_z.x, attack_y=_z.y, attacker=_z)
check(_p.hp == _p.max_hp and _p.alive and not _p.downed,
      "致命伤触发满血复活（%.0f/%.0f）" % (_p.hp, _p.max_hp))
check(abs(_p.second_wind_timer - 10.0) < 1e-6, "获得 10 秒神性")
from buff import BuffType as _BT
check(_p.buff_manager.has_buff(_BT.NIRVANA), "获得「涅槃」神性 buff")
_nb = _p.buff_manager.get_buff(_BT.NIRVANA)
check(_nb is not None and
      abs(_nb.get_effect("attack_speed_mult", 1.0) - 1.8) < 1e-6 and
      abs(_nb.get_effect("reload_speed_mult", 1.0) - 1.8) < 1e-6 and
      abs(_nb.get_effect("damage_mult", 1.0) - 2.0) < 1e-6 and
      abs(_nb.get_effect("speed_mult", 1.0) - 1.4) < 1e-6 and
      abs(_nb.get_effect("damage_taken_mult", 1.0) - 0.5) < 1e-6,
      "神性数值与技能词条一致（攻速×1.8 / 伤害×2 / 移速×1.4 / 受伤×0.5）")
check(_g.nirvana_blocks_execution(_p) is True, "神性期间免疫处决")
# 神性期间不会被击杀
_p.take_damage(99999, damage_type="melee", attacker=_z)
check(_p.hp >= 1 and _p.alive, "神性期间致死伤害只压到 1 血，不死亡")
# 第二次致命伤不再触发（每局一次）。先把神性 buff / 无敌帧清干净，
# 否则 1.5s 的 INVINCIBLE 会让这一下直接免伤（真实对局里 10 秒早就过了）
_p.second_wind_timer = 0.0
_p.buff_manager.clear_positive_buffs()
_p.invincible_timer = 0.0
_p.hp = 1
_p.take_damage(9999, damage_type="melee", attacker=_z)
check(_p.hp == 0 and _p.second_wind_used, "涅槃每局只触发一次（第二次正常死亡）")
# 时间推进 → 崩解
_p.hp = _p.max_hp
_p.second_wind_timer = 0.05
_p.second_wind_fade = 0.0
for _i in range(120):
    _g._update_nirvana_for(_p, 1 / 60.0)
check(_p.hp <= 1.0 + 1e-6, "10 秒结束后血量快速降到 1（%.2f）" % _p.hp)
check(len(_p.buff_manager.buffs) == 0, "崩解后所有 buff 清空")
check(_p.alive, "崩解不会直接死亡")
# 崩解期被补刀也不能死（血条必须是"降到 1"，不是"被打死"）
_p.second_wind_fade = 0.7
_p.second_wind_collapse_from = 1.0
_p.take_damage(9999, damage_type="melee", attacker=_z)
check(_p.hp >= 1.0 and _p.alive, "崩解期受到致死伤害仍保留 1 血")
# 没学这个被动就没有复活
_g2 = new_game()
_g2.player.hp = 1
_g2.player.take_damage(999, damage_type="melee")
check(_g2.player.hp == 0 and not _g2.player.alive, "未学习涅槃残响时正常死亡")


# ======================================================================
print("[8] 联机：客户端施法 → 主机执行 → 快照回传状态")
PORT = 47861


def make_match(port):
    h = Game()
    h.config.control_mode = ControlMode.KEYBOARD
    h.config.game_mode = GameMode.TIMED
    h.net_cfg.update({"room_name": "v2106", "port": port, "password": "",
                      "player_name": "房主", "teams": 1, "map": 0, "mode": "timed"})
    ok = h.net_create_room()
    c = Game()
    c.config.control_mode = ControlMode.KEYBOARD
    c.config.game_mode = GameMode.TIMED
    cl = GameClient("127.0.0.1", port, name="小明", password="")
    connected = cl.connect_now()
    c.net_client = cl
    c.net_role = "client"
    c.net_you = cl.you
    c.net_lobby = cl.lobby or {}
    c.state = GameState.NET_LOBBY
    return h, c, cl, bool(ok and connected)


h, c, cl, ok = make_match(PORT)
check(ok, "建房 + 客户端连接")
cl.poll()
pump_pair(h, c, 0.35)
cl.send({"cmd": "ready", "ready": True})
pump_pair(h, c, 0.25)
h.net_host_start()
pump_pair(h, c, 0.35)
h.net_confirm_loadout("突击步枪", "突击手")
cl.send({"cmd": "loadout", "weapon": "霰弹枪", "character": "医护兵",
         "weapon_level": 1, "char_level": 1})
pump_pair(h, c, 0.7)
check(h.state == GameState.PLAYING and c.state == GameState.PLAYING, "联机进入对局")
_remote = h.net_player_map.get(int(c.net_you))
check(_remote is not None, "主机有远端玩家对象")
_remote.skill_tree.get_skill(SkillType.ARMOR_UP).current_level = 1
_remote.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 4
c.selected_skill = SkillType.ENERGY_MIRROR
c._net_queue_skill(0.0, 1.0)
pump_pair(h, c, 0.4)
check(getattr(_remote, "mirror_active", False), "客户端按技能 → 主机为远端玩家展开护盾")
check(SkillType.ENERGY_MIRROR in (_remote.active_skills or {}), "主机端进入冷却")
pump_pair(h, c, 0.4)
check(getattr(c.player, "mirror_active", False), "快照把护盾状态回传给客户端")
check(float(getattr(c.player, "mirror_timer", 0)) > 0, "客户端护盾倒计时 > 0")
# 主机判定远端玩家死亡 → 远端开启涅槃后能复活
_remote.skill_tree.get_skill(SkillType.NIRVANA_ECHO).current_level = 1
_remote.hp = 1
_remote.take_damage(9999, damage_type="melee", attack_x=_remote.x + 20, attack_y=_remote.y)
check(_remote.hp == _remote.max_hp and _remote.second_wind_timer > 0,
      "远端玩家在主机侧触发涅槃复活")
pump_pair(h, c, 0.4)
check(float(getattr(c.player, "second_wind_timer", 0)) > 0, "残响状态同步回客户端")
# 渲染
_ok_r = True
for _gg in (h, c):
    try:
        _gg.renderer.render()
    except Exception as e:
        _ok_r = False
        print("  render error:", repr(e))
check(_ok_r, "联机两端渲染通过（护盾 HUD 不崩）")
h.net_leave_session(quiet=True)
cl.close()

# ======================================================================
print("[9] 三种模式跑帧")
for _mode in (GameMode.STORY, GameMode.ENDLESS, GameMode.TIMED):
    _gm = new_game(_mode)
    _gm.player.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 5
    _gm.player.skill_tree.get_skill(SkillType.NIRVANA_ECHO).current_level = 1
    _gm._skill_energy_mirror()
    for _i in range(90):
        try:
            _gm.update(1 / 60.0)
        except Exception as e:
            print("  update error:", _mode, repr(e))
            break
        _gm.enemies = []
    check(_gm.state == GameState.PLAYING, "%s 模式下跑 90 帧仍在局内" % _mode)
    try:
        _gm.renderer.render()
        _ok2 = True
    except Exception as e:
        _ok2 = False
        print("  render error:", repr(e))
    check(_ok2, "%s 模式渲染通过" % _mode)

pygame.key.get_pressed = _orig_key
pygame.mouse.get_pressed = _orig_mouse
pygame.mouse.get_pos = _orig_pos

print("\n==== v2.10.6 新技能测试：%d 通过 / %d 失败 ====" % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)

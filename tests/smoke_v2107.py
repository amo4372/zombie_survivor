# -*- coding: utf-8 -*-
"""v2.10.7 战斗机制回归：镜面反射轨道炮 / 爆炸自伤 / 同屏双人死亡过渡 /
超重型机炮反导 / 护盾全伤吸收 / 护甲重做 / 联机升级选卡页 / 键控端鼠标点击

全部使用真实 Game / Player / 真实帧推进，不依赖字符串存在性检查。
"""
import os
import sys
import math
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
from entities_pkg.enemy import Enemy

MOUSE = {"pos": (0, 0), "left": False}
pygame.mouse.get_pos = lambda: MOUSE["pos"]
pygame.mouse.get_pressed = lambda *a, **kw: (1 if MOUSE["left"] else 0, 0, 0)


def new_game(mode=GameMode.ENDLESS, coop=False):
    g = Game()
    g.config.control_mode = ControlMode.KEYBOARD
    g.config.game_mode = mode
    g.multiplayer_mode = "same_screen" if coop else "single"
    g.start_game()
    g.state = GameState.PLAYING
    return g


print("[1] 镜面护盾：承受所有伤害、掉得快、破碎后回到纯伤")
_g = new_game()
_p = _g.player
_p.start_mirror_shield(3)                      # 300 点
_sh0 = _p.mirror_hp
_hp0 = _p.hp
_dealt = _p.take_damage(60, damage_type="magic", source="zombie",
                        bypass_dodge=True, resist_scale=1.0)
check(float(_p.hp) == float(_hp0), "护盾吃掉全部伤害，玩家本体不掉血")
check(_sh0 - _p.mirror_hp > 0, "护盾值随之下降（%.0f → %.0f）" % (_sh0, _p.mirror_hp))
check(float(_dealt or 0) == 0.0, "本次真实扣血为 0（伤害被护盾截住）")
# 毒圈/流血这类"无攻击者"的伤害也照样磨盾
_p.mirror_pending.clear()
_sh1 = _p.mirror_hp
_p.take_damage(40, damage_type="poison", source="zone", bypass_dodge=True, resist_scale=1.0)
check(_p.mirror_hp < _sh1, "不明来源（毒圈/流血）同样由护盾承伤")
# 打穿：护盾归零后剩余伤害落到血条
_p.mirror_hp = 10
_hp1 = _p.hp
_p.take_damage(200, damage_type="ranged", source="player", bypass_dodge=True, resist_scale=1.0)
check(_p.mirror_active is False and _p.mirror_hp == 0, "护盾打穿后破碎")
check(_p.hp < _hp1, "护盾破后伤害回到血条（纯伤）")
check(_p.mirror_break_flash > 0, "破碎闪白计时已置位")

print("[2] 轨道炮：持续光束攒成一发真实反射弹（原路打回）")
_g = new_game()
_p = _g.player
_p.start_mirror_shield(5)
_p.mirror_hp = 99999.0
_z = Enemy(_p.x + 200, _p.y, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_g.enemies = [_z]
_z.hp = 100000.0
_p.mirror_pending.clear()
for _ in range(60):                            # 60 帧小伤害 = 一道持续光束
    _p.take_damage(2.0, damage_type="ranged", source="player", attacker=_z,
                    bypass_dodge=True, is_railgun=True, incoming_angle=25.0,
                    resist_scale=1.0)
_acc = _p.mirror_rail_acc
check(_acc > 0 or _p.mirror_pending, "光束帧伤被累积（当前 %.1f）" % _acc)
for _ in range(30):
    _g._update_mirror_for(_p, 1 / 60.0)
_rp = [x for x in _g.projectiles if getattr(x, "from_mirror", False)]
check(len(_rp) >= 1, "生成了轨道炮反射弹（%d 发）" % len(_rp))
if _rp:
    _ang = math.degrees(math.atan2(_rp[0].vy, _rp[0].vx))
    # v2.11.0：几何反射以「发射源」为入射起点，反射光必须指回攻击者
    _want = math.degrees(math.atan2(_z.y - _p.y, _z.x - _p.x))
    check(abs((_ang - _want + 180) % 360 - 180) < 4.0,
          "反射方向指向攻击者（%.0f° / 期望 %.0f°）" % (_ang, _want))
    check(_rp[0].owner is _p, "反射弹归属自己（owner=释放者）")
    check(_rp[0].damage >= 8.0, "反射弹带真实伤害（%.1f），不是看不见的迷你弹" % _rp[0].damage)
check(len(_rp) <= 8, "一束光不会刷出几十发碎弹（%d 发）" % len(_rp))

print("[3] 爆炸类技能：自己的技能不伤自己，但仍能伤到敌人")
_g = new_game()
_p = _g.player
_hp0 = _p.hp
_z = Enemy(_p.x + 30, _p.y, EnemyType.ZOMBIE_NORMAL, 1, _g.config.difficulty)
_g.enemies = [_z]
_g._explode_airstrike(_p.x, _p.y, ["basic"], False, owner=_p)
check(_p.hp == _hp0 and _p.alive, "自己的制导导弹落在脚下不伤自己（hp=%.0f）" % _p.hp)
check(_z.hp < _z.max_hp or not _z.alive, "同一发爆炸仍然炸到范围内的僵尸")

_g = new_game()
_p = _g.player
_hp0 = _p.hp
_g.grenades_in_flight = [{"type": "frag", "effects": ["frag"], "owner": _p,
                          "x": _p.x, "y": _p.y, "vx": 0, "vy": 0, "timer": 0.0}]
_g._update_grenades(0.02)
check(_p.hp == _hp0 and _p.alive, "自己的技能手雷不炸自己（hp=%.0f）" % _p.hp)

_g = new_game(coop=True)
_p1, _p2 = _g.player, _g.player2
_g.config.pvp_enabled = True
_p1.team_id, _p2.team_id = 0, 1
_d1, _d2 = _p1.hp, _p2.hp
_p2.x, _p2.y = _p1.x + 40, _p1.y
_g._explode_airstrike(_p2.x, _p2.y, ["basic"], False, owner=_p2)
check(_p2.hp == _d2, "P2 自己的导弹不伤 P2（%.0f）" % _p2.hp)
check(_p1.hp < _d1, "但敌方玩家 P1 吃到伤害（%.0f → %.0f）" % (_d1, _p1.hp))

print("[4] 超重型机炮：ADS 拦截来袭制导导弹")
_g = new_game()
_p = _g.player
_p.skill_tree.upgrade_skill(SkillType.TURRET)
_p.skill_tree.upgrade_skill(SkillType.TURRET)
_g._create_turret_effect(_p.x + 40, _p.y)
_t = _g.turrets[0]
_g.missiles = [{"x": _t["x"] + 70, "y": _t["y"] - 50, "tx": _t["x"], "ty": _t["y"],
                "target": None, "speed": 520, "delay": 0.0, "t": 0.0,
                "effects": ["basic"], "is_nuke": False, "impact_r": 600,
                "level": 1, "trail_t": 0.0, "done": False, "owner": None}]
_t["ads_timer"] = 0.0
_g._update_turrets(0.05)
# v2.10.9：拦截弹要"飞过去"（0.14s）才引爆，不再是隔空瞬间删除
check(len(_g.missiles) == 1, "发射拦截弹后导弹仍在飞行（有拦截过程）")
check(len(getattr(_g, "ads_interceptors", [])) >= 1, "出现飞行中的防空拦截弹")
for _ in range(12):
    _g._update_turrets(1 / 60.0)
check(len(_g.missiles) == 0, "拦截弹抵达后导弹被击落")
check(int(_t.get("mir_kills", 0)) >= 1, "反导计数 +1")
check(len(getattr(_g, "ads_tracers", [])) >= 1, "出现防空拦截弹轨迹（有画面表现）")
# 自家导弹不拦
_g.missiles = [{"x": _t["x"] + 70, "y": _t["y"] - 50, "tx": _t["x"], "ty": _t["y"],
                "target": None, "speed": 520, "delay": 0.0, "t": 0.0,
                "effects": ["basic"], "is_nuke": False, "impact_r": 600,
                "level": 1, "trail_t": 0.0, "done": False, "owner": _p}]
_t["ads_timer"] = 0.0
_g._update_turrets(0.05)
check(len(_g.missiles) == 1, "不打自家导弹（友军导弹保留）")

print("[5] 护甲重做：承伤更多 / 坏得更快 / 坏后纯伤")
_g = new_game()
_p = _g.player
_p.equip_armor(6)
_p.max_hp = 999999
_p.hp = _p.max_hp
check(_p.armor_level == 6 and _p.armor_durability > 0, "穿上 6 级甲")
_hits = 0
_loss = 0.0
while _p.armor_level > 0 and _hits < 200:
    _h0 = _p.hp
    _p.take_damage(50, damage_type="ranged", source="player",
                    bypass_dodge=True, resist_scale=1.0)
    _loss += _h0 - _p.hp
    _hits += 1
check(0 < _hits < 25, "满级甲在 %d 次 50 伤害内打坏（掉得快）" % _hits)
check(_loss / max(1, _hits) < 20, "有甲期间血条掉得很少（每击 %.1f）" % (_loss / max(1, _hits)))
_h0 = _p.hp
_p.take_damage(50, damage_type="ranged", source="player",
                bypass_dodge=True, resist_scale=1.0)
check(_h0 - _p.hp > 20, "爆甲后同一发伤害明显变高（纯伤 %.1f）" % (_h0 - _p.hp))

print("[6] 同屏双人阵亡：先播死亡过渡，再结算")
_g = new_game(coop=True)
_g.config.pvp_enabled = True
_p1, _p2 = _g.player, _g.player2
_p1.team_id, _p2.team_id = 0, 1
_p1.hp = 1
_p1.take_damage(999, damage_type="ranged", source="player", attacker=_p2,
                bypass_dodge=True, resist_scale=1.0)
check(_p1.hp <= 0, "P1 被 P2 打死")
check(not _p1.downed, "PvP 不再进入『倒地待救』（旧版会躺 45 秒卡死本局）")
for _ in range(3):
    _g._update_rescue(0.05)
check(_p1.permanently_dead, "PvP 阵亡直接判死")
for _ in range(3):
    _g.update(0.05)
check(_g.state == GameState.DYING, "进入死亡过渡（慢放/镜头），不是直接结算")
check(getattr(_g, "_pvp_pending_winner", None) == 1, "过渡结束后会判 B 阵营胜利")

# 合作模式：一人倒下不判死，另有队友时继续
_g = new_game(coop=True)
_p1, _p2 = _g.player, _g.player2
_p1.hp = 1
_p1.take_damage(999, damage_type="ranged", source="player", attacker=_p2,
                bypass_dodge=True, resist_scale=1.0)
_g._update_rescue(0.05)
check(_p1.downed and not _p1.permanently_dead, "合作模式仍是『倒地可救』")

print("[7] 联机升级：恢复选卡页（卡面/倒计时/选卡生效）")
_g = new_game(coop=True)
_p1, _p2 = _g.player, _g.player2
_g.net_role = "host"
_g.net_player_map = {0: _p1, 1: _p2}
_p2.skill_cards = _p2.skill_tree.get_random_skill_cards(3)
_p2.pending_level_up = True
_p2.pending_levels = 1
_p2.skill_tree.skill_points = 1        # 升级本应持有的技能点
_g.net_upgrade_offers = {}
_g._net_upgrade_tick(1 / 60.0)
check(1 in _g.net_upgrade_offers, "主机为远端玩家开了选卡会话")
check(_p2.upgrade_paused, "选卡期间该玩家暂停/免伤")
_pick_idx = 1
_sk = _p2.skill_cards[_pick_idx]
_lv_before = _sk.current_level
_g._net_upgrade_apply(1, _pick_idx)
check(_p2.skill_tree.get_skill(_sk.skill_type).current_level == _lv_before + 1,
      "选中的卡真正加到该玩家技能树（%s）" % _sk.name)
check(1 not in _g.net_upgrade_offers, "应用后会话关闭")
check(not _p2.pending_level_up, "升级状态收尾")

# 客户端：收到卡面数据 → 渲染代理卡
_g = new_game()
_g.net_role = "client"
_g.net_you = 1
_g.net_upgrade_offer = None
_payload = {"cards": [{"t": "GRENADE", "n": "手雷", "d": "投掷手雷",
                       "lv": 2, "mx": 5, "a": True, "c": [220, 160, 60],
                       "lds": {"3": "爆炸半径提升"}, "mb": "满级奖励",
                       "lr": "档案残页"}], "lv": 5, "t": 8.0}
_g._net_client_show_upgrade(_payload)
check(_g.net_upgrade_offer is not None, "客户端拿到选卡会话")
_off = _g.net_upgrade_offer
check(_off["cards"] and _off["cards"][0].name == "手雷", "卡面代理读得出名字")
check(_off["cards"][0].get_next_level_desc() == "爆炸半径提升", "下一级词条可显示")
check(_off["cards"][0].lore == "档案残页", "背景介绍可显示")
try:
    _g.renderer.render()
    check(True, "联机选卡覆盖层渲染通过")
except Exception as _e:
    check(False, "联机选卡覆盖层渲染异常：%r" % _e)
check(_g.net_upgrade_pick(0) is True, "客户端确认选择返回成功")
check(_g.net_upgrade_offer is None, "确认后覆盖层关闭")

print("[8] 键控端菜单鼠标点击")
_g = new_game()
_g.state = GameState.MENU
_g.renderer.render()
_btn = _g.menu_buttons[1]
MOUSE["pos"] = (int(_btn.base_x * _g.scale) + 40, int(_btn.base_y * _g.scale) + 20)
MOUSE["left"] = True
for _ in range(2):
    _g.handle_events(); _g.renderer.render()
MOUSE["left"] = False
for _ in range(2):
    _g.handle_events(); _g.renderer.render()
check(_g.state == GameState.PLAY_SELECT, "键控模式下鼠标能点动菜单按钮（%s）" % _g.state)

print("[9] 三模式跑帧 + 渲染（含护盾/ADS 表现）")
for _mode in (GameMode.STORY, GameMode.ENDLESS, GameMode.TIMED):
    _g = new_game(_mode)
    _p = _g.player
    _p.skill_tree.get_skill(SkillType.ENERGY_MIRROR).current_level = 3
    _g._skill_energy_mirror()
    _p.skill_tree.upgrade_skill(SkillType.TURRET)
    _g._create_turret_effect(_p.x + 30, _p.y)
    _g.missiles = [{"x": _p.x + 60, "y": _p.y - 40, "tx": _p.x, "ty": _p.y,
                    "target": None, "speed": 520, "delay": 0.0, "t": 0.0,
                    "effects": ["basic"], "is_nuke": False, "impact_r": 300,
                    "level": 1, "trail_t": 0.0, "done": False, "owner": None}]
    try:
        for _i in range(45):
            _g.update(1 / 60.0)
            _g.renderer.render()
        check(True, "%s 模式跑帧+渲染通过（护盾 %.0f）" % (_mode.name, _p.mirror_hp))
    except Exception as _e:
        check(False, "%s 模式异常：%r" % (_mode.name, _e))

print("[10] 真实联机（host+client 双端 socket）：升级选卡页真的弹出来")
from net import GameClient
KEYS = {"host": {}, "client": {}}
WHO = {"who": "host"}


class _KeyState:
    def __init__(self, m):
        self._m = m

    def __getitem__(self, k):
        return bool(self._m.get(int(k), False))

    def __len__(self):
        return 512


_press = {"left": False}


def _keys():
    return _KeyState(KEYS[WHO["who"]])


pygame.key.get_pressed = _keys
pygame.mouse.get_pressed = lambda *a, **kw: (1 if _press["left"] else 0, 0, 0)
pygame.mouse.get_pos = lambda: MOUSE["pos"]


def pump_pair(h, c, seconds=0.4, dt=1 / 60.0):
    _t = time.time()
    while time.time() - _t < seconds:
        WHO["who"] = "host"
        try:
            h.update(dt)
        except Exception:
            break
        WHO["who"] = "client"
        try:
            c.update(dt)
        except Exception:
            break
        try:
            h.enemies = []
        except Exception:
            pass
        time.sleep(0.001)


_NPORT = 47877
_h = Game()
_h.config.control_mode = ControlMode.KEYBOARD
_h.config.game_mode = GameMode.TIMED
_h.net_cfg.update({"room_name": "v2107", "port": _NPORT, "password": "",
                   "player_name": "房主", "teams": 2, "map": 0, "mode": "timed"})
_ok_h = _h.net_create_room()
_c = Game()
_c.config.control_mode = ControlMode.KEYBOARD
_c.config.game_mode = GameMode.TIMED
_cl = GameClient("127.0.0.1", _NPORT, name="小明", password="")
_ok_c = _cl.connect_now()
_c.net_client = _cl
_c.net_role = "client"
_c.net_you = _cl.you
_c.net_lobby = _cl.lobby or {}
_c.state = GameState.NET_LOBBY
check(bool(_ok_h and _ok_c), "建房 + 客户端连接成功")
WHO["who"] = "client"
_cl.poll()
pump_pair(_h, _c, 0.35)
_cl.send({"cmd": "ready", "ready": True})
pump_pair(_h, _c, 0.3)
_h.net_host_start()
pump_pair(_h, _c, 0.35)
_h.net_confirm_loadout("突击步枪", "突击手")
_cl.send({"cmd": "loadout", "weapon": "霰弹枪", "character": "医护兵",
          "weapon_level": 1, "char_level": 1})
pump_pair(_h, _c, 0.7)
check(_h.state == GameState.PLAYING and _c.state == GameState.PLAYING, "两端进入对局")

_pid = int(_c.net_you)
_remote = _h.net_player_map.get(_pid)
check(_remote is not None, "主机侧远端 Player 存在")
_remote.skill_tree.skill_points = 1
_remote.skill_cards = _remote.skill_tree.get_random_skill_cards(3)
_remote.pending_level_up = True
_remote.pending_levels = 1
_sk_sel = list(_remote.skill_cards)[1]
_lv0 = _remote.skill_tree.get_skill(_sk_sel.skill_type).current_level
pump_pair(_h, _c, 0.6)
check(_pid in (_h.net_upgrade_offers or {}), "主机为远端玩家开了选卡会话")
check(bool(getattr(_c, "net_upgrade_offer", None)), "客户端收到卡面（选卡页弹出）")
_c_sel, _c_cards, _c_remain = _c._net_upgrade_local_state()
check(_c_sel is not None and getattr(_c_sel, "visible", False) and len(_c_cards) >= 3,
      "客户端选卡页可见且有 %d 张卡" % len(_c_cards))
try:
    _c.renderer.render()
    check(True, "客户端选卡页渲染通过")
except Exception as _e:
    check(False, "客户端选卡页渲染异常：%r" % _e)
WHO["who"] = "client"
_c.net_upgrade_pick(1)
MOUSE["left"] = False
pump_pair(_h, _c, 0.7)
check(_remote.skill_tree.get_skill(_sk_sel.skill_type).current_level == _lv0 + 1,
      "客户端点击 → 主机应用（%s 升级）" % _sk_sel.name)
check(getattr(_c, "net_upgrade_offer", None) is None, "选完覆盖层关闭")

print("\n==== v2.10.7 战斗机制测试：%d 通过 / %d 失败 ====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

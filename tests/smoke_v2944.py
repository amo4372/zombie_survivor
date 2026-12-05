# -*- coding: utf-8 -*-
"""v2.9.44 回归：合作处决只倒地、西化文言、清场连圈清、圈内禁技能、
手雷范围收窄、护甲爆炸抗性

1. 合作模式：队友被伪神处决 → 倒地（可救援），整局不结束
2. solo / PvP 最后一人：被处决仍然进死亡结算
3. 伪神台词为「西化的文言」（吾/汝/此界，无希腊字母，字体可渲染）
4. 开发者「清空敌人」→ 伪神范围圈/处决圈/终局锁一起清掉
5. 伪神领域圈内**不允许**出现使徒的冲刺走廊 / 冲刺处决（普攻例外）
6. 手雷爆炸范围削减（技能 Lv1/Lv5 与预瞄圈同源变小）
7. 护甲带爆炸抗性（护甲减伤之后再乘一次，爆甲即失效）
"""
import os, sys, math, json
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

from config import GameState, GameMode, ControlMode, SkillType
from zombie_pkg import Game
import zombie_pkg.mix_falsegod as fg

# ======================================================================
print("[1] 合作模式：队友被处决 → 只是倒地")
g = Game(); g.state = GameState.PLAYING; g.start_game(); g.state = GameState.PLAYING
_p1, _p2 = g.player, g.ensure_player("P2")
_p2.team_id = _p1.team_id = 0
_st = fg.summon_falsegod(g, x=_p1.x + 400, y=_p1.y)
fg.begin_execution(g, _st, _p1, "使徒-原地处决")
for _ in range(120):
    fg._update_players_execution(g, _st, 0.016)
check(_p1.downed is True and _p1.alive is False,
      "被处决的 P1 变成「倒地」（alive=False / downed=True）")
check(_p1.permanently_dead is False, "没有直接永久死亡")
check(getattr(g, "falsegod_executed", False) is False, "没有触发伪神处决结算页")
check(getattr(g, "result_title", "") != "你已被伪神处决", "result_title 未被处决文案占用")
check(g._team_has_survivor(0) is True, f"队友 P2 还活着 → 同阵营仍有幸存者")
_ended = g._update_rescue(0.016)
check(_ended is False, "救援更新没有判定全灭（整局继续）")
check(_p1.downed_timer > 0, f"倒地计时在走（{_p1.downed_timer:.2f}s / 45s 上限）")

# 救援仍能把他救起来（同屏合作 = 靠近 2.5 秒）
g.multiplayer_mode = "same_screen"
_p2.x, _p2.y = _p1.x + 40, _p1.y
_p1.last_rescue_time = -999.0
_p1.rescue_progress = 0.0
for _ in range(240):
    g._update_rescue(0.016)
    if _p1.alive:
        break
check(_p1.alive is True and _p1.downed is False, "队友靠近即可把被处决者救起")

# ======================================================================
print("[2] solo / PvP 最后一人：处决仍然致死")
_g2 = Game(); _g2.state = GameState.PLAYING; _g2.start_game(); _g2.state = GameState.PLAYING
_s2 = fg.summon_falsegod(_g2, x=_g2.player.x + 200, y=_g2.player.y)
fg.begin_execution(_g2, _s2, _g2.player, "伪神-处决领域")
for _ in range(120):
    fg._update_players_execution(_g2, _s2, 0.016)
check(_g2.player.permanently_dead is True, "单人流：被处决 = 永久死亡")
check(getattr(_g2, "falsegod_executed", False) is True, "单人流：进入伪神处决结算")

# PvP 1v1（不同阵营、对手已死）同样保持死亡
_g3 = Game(); _g3.state = GameState.PLAYING; _g3.start_game(); _g3.state = GameState.PLAYING
_p3b = _g3.ensure_player("P2")
_p3b.team_id = 1; _g3.player.team_id = 0
_p3b.alive = False; _p3b.permanently_dead = True
_s3 = fg.summon_falsegod(_g3, x=_g3.player.x + 200, y=_g3.player.y)
fg.begin_execution(_g3, _s3, _g3.player, "使徒-冲刺处决")
for _ in range(120):
    fg._update_players_execution(_g3, _s3, 0.016)
check(_g3.player.permanently_dead is True, "PvP 最后一人：被处决仍然死亡（对手拿胜）")

# ======================================================================
print("[3] 伪神台词：西化的文言")
for _k, (_big, _sm) in fg.GOD_TONGUE.items():
    check(any(ch in _big + _sm for ch in "吾汝"), f"[{_k}] 用文言人称：{_big}")
_src = open(os.path.join(ROOT, "zombie_pkg/mix_falsegod.py"), encoding="utf-8").read()
_gr = [ch for ch in _src if "\u0370" <= ch <= "\u03ff"]
check(not _gr, f"源码里没有希腊字母残留（{''.join(_gr[:5])}）")
_fnt = pygame.font.Font(os.path.join(ROOT, "assets", "fonts", "custom.ttf"), 30)
_TOFU = (3, 20, 0, 24, 22)
_bad = []
for _k, (_big, _sm) in fg.GOD_TONGUE.items():
    for _ch in _big + _sm:
        _m = _fnt.metrics(_ch)
        if _ch.strip() and _m and _m[0] is not None and tuple(_m[0]) == _TOFU:
            _bad.append(_ch)
check(not _bad, f"台词字符在 custom.ttf 里都有字形（缺字：{''.join(_bad)}）")
check("吾为始亦为终" in fg.GOD_TONGUE["spawn"][0], "开篇是「吾为始亦为终」（经卷式宣告）")

# ======================================================================
print("[4] 开发者清空敌人 → 伪神圈一起清")
_g4 = Game(); _g4.state = GameState.PLAYING; _g4.start_game(); _g4.state = GameState.PLAYING
_s4 = fg.summon_falsegod(_g4, x=_g4.player.x + 300, y=_g4.player.y)
_s4["circles"].append({"x": _g4.player.x, "y": _g4.player.y, "r": 200.0, "t": 0.0,
                       "state": "gray", "plan": "red", "life": 4.4, "gray": 2.0,
                       "junk": "?1?", "junk_t": 0.0, "vx": 0.0, "vy": 0.0, "exec": False})
_s4["zones"].append({"e": _s4["apostles"][0], "x": _g4.player.x + 100,
                     "y": _g4.player.y, "r": 235.0, "t": 0.5, "warn": 5.0,
                     "junk": "", "junk_t": 0.0, "vx": 0.0, "vy": 0.0})
check(_g4.horde_manager.falsegod_lock is True, "清场前：尸潮被终局冻结")
try:
    _g4._dev_action(0, "clear_enemies")
except Exception as _e:
    print("   dev_action 异常", _e)
check(len(_g4.enemies) == 0, "敌人已清空")
check(getattr(_g4, "falsegod", None) is None, "falsegod 状态也被清掉（圈不再更新）")
check(_g4.horde_manager.falsegod_lock is False, "尸潮冻结解除")
check(getattr(_g4, "_falsegod_terminal", False) is False, "终局标记解除")
_src_inp = open(os.path.join(ROOT, "zombie_pkg/mix_input.py"), encoding="utf-8").read()
check("clear_falsegod_scene" in _src_inp, "开发者面板的 clear_enemies 调用了清场函数")
_src_mod = open(os.path.join(ROOT, "mods/dev_mode.py"), encoding="utf-8").read()
check("clear_falsegod_scene" in _src_mod, "Mod 的「清空敌人」同样调用清场函数")

# 清场后再跑几帧，确保不会因为空 apostles 崩
for _ in range(20):
    _g4.update(0.016)
check(fg.update_falsegod(_g4, 0.016) is None, "清场后 update_falsegod 安全退出")

# ======================================================================
print("[5] 伪神领域圈内不许出现使徒技能攻击（普攻除外）")
_g5 = Game(); _g5.state = GameState.PLAYING; _g5.start_game(); _g5.state = GameState.PLAYING
_s5 = fg.summon_falsegod(_g5, x=_g5.player.x + 500, y=_g5.player.y)
_ap = _s5["apostles"][0]
_ap.x, _ap.y = _g5.player.x - 300, _g5.player.y
_ap._atk = None
# 在玩家（也就是走廊必经处）铺一个巨大的领域圈
_s5["circles"] = [{"x": _g5.player.x, "y": _g5.player.y, "r": 420.0, "t": 0.0,
                   "state": "gray", "plan": "green", "life": 4.4, "gray": 2.0,
                   "junk": "??", "junk_t": 0.0, "vx": 0.0, "vy": 0.0, "exec": False}]
_ang = math.atan2(_g5.player.y - _ap.y, _g5.player.x - _ap.x)
check(fg._corridor_hits_circles(_ap.x, _ap.y, _ang, fg.AP_DASH_LEN,
                                fg.AP_DASH_WID, _s5["circles"]) is True,
      "判定：走廊确实压在领域圈上")
_kind, _tp = fg._pick_attack(_ap, [_g5.player], _s5["circles"])
check(_kind != "dash", f"被挡住时不选普通冲刺（得到 {_kind}）")
_kind2, _tp2 = fg._pick_attack(_ap, [_g5.player], _s5["circles"])
check(_kind2 != "dash_exec", f"也不选冲刺处决（得到 {_kind2}）")
# 远处且被完全挡住 → 宁可不攻击，也不在圈里划走廊
_ap.x, _ap.y = _g5.player.x - 900, _g5.player.y
_kind3, _ = fg._pick_attack(_ap, [_g5.player], _s5["circles"])
check(_kind3 is None, f"远处被挡住 → 这次不出手（得到 {_kind3}）")
# 普攻例外：贴脸时仍允许（圈内可以有普攻）
_ap.x, _ap.y = _g5.player.x - fg.AP_MELEE_R * 0.5, _g5.player.y
_kind4, _ = fg._pick_attack(_ap, [_g5.player], _s5["circles"])
check(_kind4 == "melee", f"普攻不受领域圈限制（得到 {_kind4}）")
# 没有领域圈时冲刺恢复正常
_kind5, _ = fg._pick_attack(_ap, [_g5.player], [])
check(_kind5 in ("dash", "dash_exec", "melee"), f"无圈时攻击恢复正常（{_kind5}）")
# 新刷的领域圈也不能压住正在读条的走廊
_ap.x, _ap.y = _g5.player.x - 300, _g5.player.y
_ap._atk = {"kind": "dash", "phase": "wind", "t": 0.0, "dur": 1.0,
            "ang": 0.0, "len": fg.AP_DASH_LEN, "wid": fg.AP_DASH_WID,
            "sx": _ap.x, "sy": _ap.y, "hit": False}
check(fg._circle_hits_corridors(_g5.player.x, _g5.player.y, 240.0, [_ap]) is True,
      "判定：新圈会压住已在读条的走廊 → 换位置")
check(fg._circle_hits_corridors(_g5.player.x, _g5.player.y - 900, 240.0, [_ap]) is False,
      "离走廊足够远的圈不受影响")

# ======================================================================
print("[6] 手雷爆炸范围收窄")

_g6 = Game(); _g6.start_game()
_sk = _g6.player.skill_tree.get_skill(SkillType.GRENADE)
check(_sk is not None, "找到手雷技能")
if _sk is not None:
    _sk.current_level = 1
    _r1 = int(_sk.get_effective_radius())
    _sk.current_level = 5
    _r5 = int(_sk.get_effective_radius())
    check(_r1 <= 145 and _r1 >= 130, f"Lv1 半径 {_r1}（旧版 200，约 -29%）")
    check(_r5 <= 200, f"Lv5 半径 {_r5}（旧版 280，约 -32%）")
    check(_sk.base_radius == 130 and _sk.radius_per_level == 12,
          "技能表里的原始半径已同步下调（预瞄圈同源）")
_src_w = open(os.path.join(ROOT, "weapons.py"), encoding="utf-8").read()
check('"explosion_radius": 78' in _src_w, "投掷手雷的爆炸半径 100 → 78")

# ======================================================================
print("[7] 护甲爆炸抗性")
from entities_pkg.player import Player
_armored = Player(0, 0)
_armored.equip_armor(6)
check(_armored.get_explosion_resist() > 0.2,
      f"Lv6 护甲爆炸抗性 {_armored.get_explosion_resist() * 100:.0f}%")
_bare = Player(0, 0)
check(_bare.get_explosion_resist() == 0.0, "没穿护甲 = 0")
_hp0a, _hp0b = _armored.hp, _armored.hp
_armored.take_damage(100.0, "explosion")
_expl = _hp0a - _armored.hp
_armored.hp = _hp0a
_armored.armor_durability = _armored.armor_max_durability
_armored.take_damage(100.0, "physical")
_phys = _hp0a - _armored.hp
check(_expl < _phys, f"同样 100 伤害：爆炸 {_expl:.1f} < 物理 {_phys:.1f}")
_bare2 = Player(0, 0)
_hb0 = _bare2.hp
_bare2.take_damage(100.0, "explosion")
_bare_exp = _hb0 - _bare2.hp
check(_bare_exp > _expl, f"无甲吃爆炸更多（{_bare_exp:.1f} > {_expl:.1f}）")
# 爆甲后抗性消失
_armored.armor_durability = 0.0
_armored.armor_level = 0
check(_armored.get_explosion_resist() == 0.0, "爆甲后爆炸抗性归零")

print()
print(f"===== v2.9.44 快速回归: PASS={PASS} FAIL={FAIL} =====")
sys.exit(1 if FAIL else 0)

# -*- coding: utf-8 -*-
"""v2.10.2 回归：联机 UI 组件复用 / 选人页复用 / 机炮平衡与智能索敌

1. 联机按钮复用 ui.Button + _ui_page_click：按住不放只算一次，抬起才触发
2. 输入框照开发者模式：点框聚焦（系统输入法）、点其它区域失焦
3. NET_LOADOUT 复用同屏双人的分步选择页（只选自己的武器/角色）
4. 超重型机炮：射速/待机/CD 三项全砍
5. 索敌：PvP 先打敌对玩家；残血小怪 ≥3 且有 Boss 时先清小怪
"""
import os
import sys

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

from config import GameState, get_skill_cooldown, SkillType
from zombie_pkg import Game
from weapons import Weapon

h = Game()


def tap(g, x, y, tid=21):
    _s = g.scale
    pos = (int(x * _s), int(y * _s))
    g.touch_events = [{"type": "down", "pos": pos, "id": tid},
                      {"type": "up", "pos": pos, "id": tid}]


def down(g, x, y, tid=22):
    _s = g.scale
    g.touch_events = [{"type": "down", "pos": (int(x * _s), int(y * _s)),
                       "id": tid}]


def up(g, x, y, tid=22):
    _s = g.scale
    g.touch_events = [{"type": "up", "pos": (int(x * _s), int(y * _s)),
                       "id": tid}]


def pump(g):
    g.touch_events = []
    g.renderer.render()


# ======================================================================
print("[1] 联机按钮：按住不放不会连续触发")
try:
    h.state = GameState.NET_ROOM_LIST
    h.renderer.render()
    down(h, 116, 133)                 # 「创建房间」按钮中心
    for _ in range(6):
        h.renderer.render()           # 手指一直按着
    check(h.state == GameState.NET_ROOM_LIST, "按住 6 帧仍停留在房间列表（只记 down）")
    up(h, 116, 133)
    h.renderer.render()
    check(h.state == GameState.NET_CREATE_ROOM, "抬起后才切到创建房间页（边沿触发）")
except Exception as e:
    check(False, "按钮按住测试异常: %r" % (e,))

# ======================================================================
print("[2] 输入框：点框聚焦、点其它区域失焦（开发者模式同款）")
try:
    h.state = GameState.NET_CREATE_ROOM
    h.net_field = None
    h.renderer.render()
    tap(h, 300, 168)                  # 房间名输入框
    h.renderer.render()
    check(h.net_field == "room_name", "点输入框 → 聚焦（并唤起系统输入法）")
    tap(h, 900, 480)                  # 空白区域
    h.renderer.render()
    check(h.net_field is None, "点其它区域 → 失焦")
except Exception as e:
    check(False, "输入框失焦测试异常: %r" % (e,))

# ======================================================================
print("[3] 联机选人：复用分步选择列表（先武器、再角色）")
try:
    h.state = GameState.NET_LOADOUT
    h.net_select_left = 30
    h.net_selected = False
    h.net_setup_step = "weapon"
    h.net_sel_weapon = None
    h.net_sel_char = None
    h.net_cfg["weapon"] = "步枪"
    h.net_cfg["character"] = "幸存者"
    h.renderer.render()               # 布局
    _sw = h.scaled_width
    _lx = (int(_sw * 0.62) and (int(_sw * 0.62) // 2))  # 仅用于说明，真实 x 在下一行
    _lw = int(_sw * 0.62)
    _x0 = (_sw - _lw) // 2
    _row_y = int(96 * h.scale) + 2 * int(56 * h.scale)
    tap(h, int((_x0 + _lw / 2) / h.scale), int(_row_y / h.scale) + 20)
    h.renderer.render()
    check(h.net_sel_weapon is not None, "点列表行 → 选中自己的武器")
    tap(h, 620, 668)                  # 「下一步」
    h.renderer.render()
    check(h.net_setup_step == "char", "「下一步」→ 切到选择角色")
    tap(h, int((_x0 + _lw / 2) / h.scale), int(_row_y / h.scale) + 20)
    h.renderer.render()
    check(h.net_sel_char is not None, "点列表行 → 选中自己的角色")
    tap(h, 620, 668)                  # 「确定开战」
    h.renderer.render()
    check(h.net_selected is True, "「确定开战」→ 配装已确认")
    check(h.net_cfg["weapon"] == Weapon(h.net_sel_weapon).name,
          "确认后的武器名写回 net_cfg：%s" % h.net_cfg["weapon"])
    check(h.net_cfg["character"] == h.net_sel_char,
          "确认后的角色名写回 net_cfg：%s" % h.net_cfg["character"])
except Exception as e:
    check(False, "联机选人页测试异常: %r" % (e,))

# ======================================================================
class _Mob:
    def __init__(self, x, y, hp=100, max_hp=100, boss=False, air=False):
        self.x, self.y = x, y
        self.hp, self.max_hp = hp, max_hp
        self.alive = True
        self.is_boss = boss
        self.is_air = air
        self.vx = self.vy = 0.0
        self.name = "boss" if boss else "zombie"
        self.type = "boss" if boss else "walker"


print("[4] 超重型机炮：射速 / 待机 / 冷却三项下调")
g = Game()
g.state = GameState.PLAYING
g.start_game()
g.state = GameState.PLAYING
try:
    check(abs(float(g._turret_fire_interval(1)) - 0.18) < 1e-6,
          "Lv1 射速 0.18s/发（旧 0.10）")
    check(float(g._turret_fire_interval(5)) >= 0.12,
          "Lv5 射速 ≥ 0.12s/发（旧 0.055）")
    g._create_turret_effect(g.player.x + 60, g.player.y)
    _t = g.turrets[-1]
    check(float(_t["timer"]) <= 9.0, "Lv1 待机 ≤ 9s（旧 14s）")
    check(float(get_skill_cooldown(SkillType.TURRET)) >= 24.0,
          "技能冷却 ≥ 24s（旧存档 15s 也被兜底抬到 24）")
    _t["fire_timer"] = 0.0
    g.enemies = [_Mob(g.player.x + 120, g.player.y)]
    g.projectiles = []
    g._update_turrets(0.016)
    _dmg = [p.damage for p in g.projectiles]
    check(bool(_dmg) and max(_dmg) <= int(_t["damage"] * 0.30) + 1,
          "单发伤害系数 0.30（旧 0.50）：%s" % (_dmg[:2],))
except Exception as e:
    check(False, "机炮参数测试异常: %r" % (e,))

# ======================================================================
print("[5] 机炮索敌：PvP 先打人；残血潮 + Boss 先清小怪")


try:
    g2 = Game()
    g2.state = GameState.PLAYING
    g2.start_game()
    g2.state = GameState.PLAYING
    _p2 = g2.ensure_player("P2")
    _p2.x, _p2.y = g2.player.x + 150, g2.player.y
    _p2.team_id = 1
    g2.player.team_id = 0
    g2.config.pvp_enabled = True
    g2._create_turret_effect(g2.player.x, g2.player.y)
    _t2 = g2.turrets[-1]
    g2.enemies = [_Mob(g2.player.x + 90, g2.player.y),
                  _Mob(g2.player.x + 70, g2.player.y, boss=True)]
    _tg = g2._turret_pick_targets(_t2, 1)
    check(bool(_tg) and _tg[0][1] is _p2, "PvP：优先锁定敌对玩家（压过更近的僵尸）")

    # 关掉 PvP，造 4 只残血小怪 + 1 个满血 Boss
    g2.config.pvp_enabled = False
    g2.enemies = [_Mob(g2.player.x + 60 + i * 12, g2.player.y,
                       hp=10, max_hp=100) for i in range(4)]
    g2.enemies.append(_Mob(g2.player.x + 40, g2.player.y, boss=True))
    _tg2 = g2._turret_pick_targets(_t2, 1)
    check(bool(_tg2) and not getattr(_tg2[0][1], "is_boss", False),
          "残血小怪 ≥3 且有 Boss → 先扫小怪，不喂弹雨给 Boss")
    # 没有 Boss 时：残血小怪仍然优先于满血普通怪
    g2.enemies = [_Mob(g2.player.x + 40, g2.player.y),
                  _Mob(g2.player.x + 90, g2.player.y, hp=8, max_hp=100)]
    _tg3 = g2._turret_pick_targets(_t2, 1)
    check(bool(_tg3) and getattr(_tg3[0][1], "hp", 100) <= 8,
          "残血目标优先补刀：%s" % (getattr(_tg3[0][1], "hp", None) if _tg3 else None,))
except Exception as e:
    check(False, "索敌测试异常: %r" % (e,))

print("\n结果：%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)

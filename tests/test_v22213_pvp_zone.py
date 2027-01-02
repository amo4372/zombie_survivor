#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.13 极限成就「PvP 毒圈外击杀」判定测试。"""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zombie_pkg.mix_records import RecordsMixin

ok = 0
def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name
    ok += 1

class P:
    def __init__(self, x, y, hp=100, alive=True, downed=False):
        self.x, self.y = x, y
        self.hp, self.alive, self.downed = hp, alive, downed
        self.permanently_dead = False
        self._last_hit_by_player = False
        self.last_pvp_attacker = None
        self._pvp_zone_ach_done = False

class Cfg:
    def __init__(self, pvp=True): self.pvp_enabled = pvp

class Dummy(RecordsMixin):
    def __init__(self, pvp=True, zone=None):
        self.config = Cfg(pvp)
        self.pvp_zone = zone
        self.players = []
        self.unlocked = []
    def registered_players(self):
        return self.players
    def _unlock_achievement(self, key):
        if key not in self.unlocked:
            self.unlocked.append(key)

z = {"cx": 0.0, "cy": 0.0, "r": 100.0}
d = Dummy(zone=z)

# 几何判定
k_out, v_in = P(200, 0), P(50, 0)
check("圈外击杀者 + 圈内死者 → True", d._pvp_zone_kill_qualifies(k_out, v_in, z) is True)
check("击杀者也在圈内 → False", d._pvp_zone_kill_qualifies(P(50, 0), v_in, z) is False)
check("死者在圈外 → False", d._pvp_zone_kill_qualifies(k_out, P(200, 0), z) is False)
check("半径为 0 → False", d._pvp_zone_kill_qualifies(k_out, v_in, {"cx":0,"cy":0,"r":0}) is False)

# 检测器：合格击杀
v = P(50, 0, hp=0, alive=False)
k = P(200, 0)
v._last_hit_by_player = True
v.last_pvp_attacker = k
d.players = [v, k]
d._check_pvp_zone_kills()
check("检测器解锁 pvp_zone_winner", "pvp_zone_winner" in d.unlocked)
check("每个死者只判定一次（标记 done）", v._pvp_zone_ach_done is True)

# 毒圈/环境击杀（最后一击非玩家）不解锁
d.unlocked.clear()
v2 = P(50, 0, hp=0, alive=False)
v2._last_hit_by_player = False
v2.last_pvp_attacker = k
d.players = [v2, k]
d._check_pvp_zone_kills()
check("毒圈/怪物收尾 → 不解锁", "pvp_zone_winner" not in d.unlocked)

# 圈外击杀但死者也在圈外
d.unlocked.clear()
v3 = P(200, 0, hp=0, alive=False)
v3._last_hit_by_player = True
v3.last_pvp_attacker = k
d.players = [v3, k]
d._check_pvp_zone_kills()
check("死者在圈外 → 不解锁", "pvp_zone_winner" not in d.unlocked)

# PvP 关闭时不判定
d2 = Dummy(pvp=False, zone=z)
v4 = P(50, 0, hp=0, alive=False)
v4._last_hit_by_player = True
v4.last_pvp_attacker = k
d2.players = [v4, k]
d2._check_pvp_zone_kills()
check("非 PvP 模式不判定", d2.unlocked == [])

print(f"\n结果：通过 {ok} 项")

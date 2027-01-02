#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.13 恶搞成就「五毒俱全」判定测试：
同一时刻 冰冻+燃烧+剧毒+恐惧+眩晕 全部存在才解锁；缺任意一个都不算。"""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from combat_pkg.status import EntityStatus
from buff import BuffType
from zombie_pkg.mix_records import RecordsMixin

ok = 0
def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name
    ok += 1

class FakeBM:
    def __init__(self, fear=False):
        self.fear = fear
    def has_buff(self, bt):
        return bool(self.fear) and bt == BuffType.FEAR
    def add_buff(self, *a, **k):
        pass

class FakeP:
    def __init__(self, fear=False):
        self.status = EntityStatus(self)
        self.buff_manager = FakeBM(fear)
        self.alive = True
        self.downed = False

class Dummy(RecordsMixin):
    pass

d = Dummy()
p = FakeP()
d.player = p
d.player2 = None

check("无任何 DEBUFF → False", d._player_has_five_debuffs() is False)

for k in ("freeze", "burn", "poison", "stun"):
    p.status.apply(k, duration=5.0)
check("只有冰/火/毒/晕，缺恐惧 → False", d._player_has_five_debuffs() is False)

p.buff_manager.fear = True
check("五种全齐 → True", d._player_has_five_debuffs() is True)

p.status.clear("poison")
check("去掉剧毒 → False", d._player_has_five_debuffs() is False)

p.status.apply("poison", duration=5.0)
check("补回剧毒 → True", d._player_has_five_debuffs() is True)

# 倒地/死亡玩家不计
p.downed = True
check("倒地中不计 → False", d._player_has_five_debuffs() is False)
p.downed = False
p.alive = False
check("死亡不计 → False", d._player_has_five_debuffs() is False)

print(f"\n结果：通过 {ok} 项")

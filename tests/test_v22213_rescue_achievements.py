#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.13 救援/钩爪系列成就判定测试：
千钧一钩 / 与神抢人 / 友军之钩 + 火线救兵 / 战地仁心 的救援者区分。"""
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

class Gear:
    def __init__(self, target, active=True):
        self.grapple_target = target
        self.grapple_active = active

class P:
    def __init__(self, x=0.0, y=0.0, downed=False, dead=False, grappled=False):
        self.x, self.y = x, y
        self.downed = downed
        self.permanently_dead = dead
        self.grappled = grappled
        self.riot_gear = None

class Dummy(RecordsMixin):
    def __init__(self):
        self.unlocked = []
        self.a150_state = {"hooks": []}
        self.falsegod = {"zones": []}
    def _all_players(self):
        return self.players
    def _unlock_achievement(self, key):
        if key not in self.unlocked:
            self.unlocked.append(key)

def make_pair(**kw):
    a = P(0, 0)
    b = P(10, 10, **kw)
    a.riot_gear = Gear(b)
    return a, b

d = Dummy()

# 1) 千钧一钩：A-150 正勾住 b，a 出钩
a, b = make_pair(grappled=True)
d.players = [a, b]
d.a150_state = {"hooks": [{"held": True, "target": b}]}
d._check_teammate_grapple_achievements()
check("A-150 勾中时队友出钩 → rescue_a150_hook", "rescue_a150_hook" in d.unlocked)
check("该场景不触发友军之钩", "friendly_grapple" not in d.unlocked)

# 2) 与神抢人：b 在未结算的处决圈内被钩
d.unlocked.clear()
d.a150_state = {"hooks": []}
d.falsegod = {"zones": [{"x": 0, "y": 0, "r": 235, "t": 1.0, "warn": 6.0}]}
d._check_teammate_grapple_achievements()
check("处决圈内钩出队友 → rescue_falsegod", "rescue_falsegod" in d.unlocked)
check("处决圈场景不触发友军之钩", "friendly_grapple" not in d.unlocked)

# 3) 处决圈已结算（t>=warn）不再算
d.unlocked.clear()
d.falsegod = {"zones": [{"x": 0, "y": 0, "r": 235, "t": 7.0, "warn": 6.0}]}
d._check_teammate_grapple_achievements()
check("处决已结算不再给与神抢人", "rescue_falsegod" not in d.unlocked)
check("但无危险正常钩中 → 友军之钩", "friendly_grapple" in d.unlocked)

# 4) 普通情况下钩中存活队友 → 友军之钩
d.unlocked.clear()
d.falsegod = {"zones": []}
a, b = make_pair()
d.players = [a, b]
d._check_teammate_grapple_achievements()
check("无危险误勾存活队友 → friendly_grapple", "friendly_grapple" in d.unlocked)

# 5) 钩倒地队友（救援拉人）不触发恶搞
d.unlocked.clear()
a, b = make_pair(downed=True)
d.players = [a, b]
d._check_teammate_grapple_achievements()
check("钩倒地队友救援 → 不触发友军之钩", "friendly_grapple" not in d.unlocked)

# 6) 钩的是非玩家目标（敌人/道具）→ 无
d.unlocked.clear()
a = P()
a.riot_gear = Gear(object())
d.players = [a]
d._check_teammate_grapple_achievements()
check("钩中非玩家目标 → 无成就", d.unlocked == [])

# 7) 没有钩爪/没有目标 → 无异常无成就
d.unlocked.clear()
d.players = [P(), P()]
d._check_teammate_grapple_achievements()
check("无钩爪目标 → 无成就", d.unlocked == [])

# 8) 救援完成者区分
d.unlocked.clear()
d._on_rescue_completed(b, soldier_near=False, medic_near=True, mate_near=False)
check("仅医疗舱救援 → rescue_medic_pod", d.unlocked == ["rescue_medic_pod"])

d.unlocked.clear()
d._on_rescue_completed(b, soldier_near=True, medic_near=False, mate_near=False)
check("仅士兵救援 → rescue_soldier", d.unlocked == ["rescue_soldier"])

d.unlocked.clear()
d._on_rescue_completed(b, soldier_near=True, medic_near=True, mate_near=False)
check("士兵+医疗舱都在 → 两个都给",
      set(d.unlocked) == {"rescue_soldier", "rescue_medic_pod"})

d.unlocked.clear()
d._on_rescue_completed(b, soldier_near=True, medic_near=True, mate_near=True)
check("队友贴身救援时不抢士兵/医疗舱成就", d.unlocked == [])

print(f"\n结果：通过 {ok} 项")

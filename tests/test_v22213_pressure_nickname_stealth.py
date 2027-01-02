#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.13 第三轮：倒计时/Boss 压迫感纯逻辑、昵称持久化、草丛飘字阵营过滤。"""
import os, sys, inspect

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pressure_fx as pf
import rank_score as rs
from ui_pkg.fx import FloatingText
from renderer_pkg.draw_play import PlayMixin
from zombie_pkg.mix_stealth import StealthMixin

ok = 0
def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name
    ok += 1

# ============ 1. 倒计时紧迫档位 ============
check("无剩余时间 → 0 档", pf.timer_urgency(None) == (0, 0.0))
check("非法值 → 0 档", pf.timer_urgency("abc") == (0, 0.0))
check("已结束(0) → 0 档", pf.timer_urgency(0) == (0, 0.0))
check("31 秒不紧迫", pf.timer_urgency(31)[0] == 0)
check("30 秒进入 1 档", pf.timer_urgency(30)[0] == 1)
check("20 秒仍为 1 档", pf.timer_urgency(20)[0] == 1)
check("10 秒进入 2 档", pf.timer_urgency(10)[0] == 2)
check("5 秒为 2 档且强度更高",
      pf.timer_urgency(5)[1] > pf.timer_urgency(20)[1])

# 脉冲系数始终在 0.35~1.0；档位越高节奏越快（速度常量在源码中校验）
for lvl in (1, 2):
    vals = [pf.pulse_factor(i / 30.0, lvl) for i in range(60)]
    check(f"{lvl} 档脉冲在区间内", all(0.34 <= v <= 1.01 for v in vals))
_src = inspect.getsource(pf.pulse_factor)
check("危急档脉冲速度更快（7.5 vs 3.6）", "7.5" in _src and "3.6" in _src)

# ============ 2. Boss 压迫强度 ============
near_low = pf.boss_pressure(0.1, 60)
far_full = pf.boss_pressure(1.0, 2000)
check("近且残血 Boss 压迫更强", near_low > far_full)
check("压迫值被钳制在 0~1", 0.0 <= pf.boss_pressure(2.0, -99) <= 1.0)
check("非法血量/距离不崩", 0.0 <= pf.boss_pressure("x", None) <= 1.0)

# Boss 出场横幅：同一对象只弹一次，新对象再弹
seen = set()
show1, seen, until1 = pf.boss_intro_should_show(seen, 1001, 1000, 0)
show2, seen, until2 = pf.boss_intro_should_show(seen, 1001, 1200, until1)
show3, seen, until3 = pf.boss_intro_should_show(seen, 1002, 1300, until2)
check("首个 Boss 触发出场", show1 is True and until1 > 1000)
check("同一 Boss 不重复触发", show2 is False)
check("新 Boss 再次触发", show3 is True and until3 > 1300)

# ============ 3. 昵称持久化 ============
class FakeRecords:
    def __init__(self):
        self.data = {}
        self.saved = 0
    def save(self):
        self.saved += 1

class FakeConfig:
    pass

class FakeGame:
    def __init__(self):
        self.records = FakeRecords()
        self.config = FakeConfig()

g = FakeGame()
check("新存档无昵称", rs.has_player_name(g) is False)
check("默认兜底为幸存者", rs._player_name(g) == "幸存者")
check("空昵称被拒绝", rs.set_player_name(g, "   ") is False)
check("设置昵称成功", rs.set_player_name(g, "  猎尸人  ") is True)
check("昵称写入 records.data", g.records.data.get("player_name") == "猎尸人")
check("昵称落盘一次", g.records.saved == 1)
check("has_player_name 变真", rs.has_player_name(g) is True)
check("_player_name 读取并去空格", rs._player_name(g) == "猎尸人")
check("昵称截断到 12 字", rs.set_player_name(g, "一二三四五六七八九十一二三四") and
      rs._player_name(g) == "一二三四五六七八九十一二")
check("随机昵称非空且不是默认值",
      rs.random_player_name() and rs.random_player_name() != "幸存者")

# 旧存档里写着“幸存者”不算已设置（避免强制弹窗被默认值跳过的反面：这里应视为未设置）
g2 = FakeGame()
g2.records.data["player_name"] = "幸存者"
check("旧默认名“幸存者”视为未设置", rs.has_player_name(g2) is False)

# ============ 4. 草丛/折光飘字按视口阵营过滤 ============
class P:
    def __init__(self, team, hidden=False):
        self.team_id = team
        self.hidden = hidden
        self.x = self.y = 0

class StealthGame:
    def __init__(self):
        self._hidden_map = {}
    def _player_hidden(self, p):
        return bool(getattr(p, "hidden", False))
    def _player_visible_to(self, p, viewer):
        return StealthMixin._player_visible_to(self, p, viewer)

r = PlayMixin.__new__(PlayMixin)
r.game = StealthGame()
owner = P(1, hidden=True)      # 隐身的 P1
mate = P(1, hidden=True)
enemy = P(2)
local = P(1, hidden=False)

ft_hide = FloatingText(0, 0, "隐蔽")
ft_hide.owner = owner
ft_global = FloatingText(0, 0, "击杀 +10")  # 无 owner，全局可见

def vis(ft, viewer):
    return r._floating_text_visible(ft, viewer)

check("隐身者自己可见“隐蔽”", vis(ft_hide, owner) is True)
check("同队视口可见", vis(ft_hide, mate) is True)
check("敌方视口看不到“隐蔽”（位置不泄露）", vis(ft_hide, enemy) is False)
# local 与 owner 同队（team=1），即使隐身也应可见
check("同队非隐身视口也可见", vis(ft_hide, local) is True)
check("无 owner 的普通飘字任何视口可见", vis(ft_global, enemy) is True)
check("viewer=None（单机兜底）可见", vis(ft_hide, None) is True)

# 折光解除同样带 owner
ft_cloak = FloatingText(0, 0, "折光解除")
ft_cloak.owner = owner
check("折光解除飘字也按阵营过滤", vis(ft_cloak, enemy) is False)

# ============ 5. 榜单 UI 明确“无尽仅单人” ============
_ui_src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "renderer_pkg", "draw_ui.py")
with open(_ui_src, "r", encoding="utf-8") as f:
    ui_text = f.read()
check("模式标签为“无尽·单人”", "无尽·单人" in ui_text)
check("标题注明仅单人", "无尽模式（仅单人）" in ui_text)
check("空榜提示分屏/多人不计入", "分屏/多人不计入" in ui_text)

# 上报门禁源码：player2 / 多人活跃 双重拦截
_mp_src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "zombie_pkg", "mix_playing.py")
with open(_mp_src, "r", encoding="utf-8") as f:
    mp_text = f.read()
check("上报拦截 player2", "player2" in mp_text and "_submit_leaderboard" in mp_text)
check("上报拦截多人活跃", "is_multiplayer_active" in mp_text)

print(f"\n结果：通过 {ok} 项，失败 0 项")

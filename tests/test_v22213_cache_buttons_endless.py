#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.13 第二轮真机反馈回归：
1) 榜单按“模式|难度”缓存，打开/切换优先用缓存，仅 force 刷新联网；
2) 榜单按钮跨帧复用同一实例（修复手机上“返回点好几遍没反应”）；
3) 单人 ENDLESS 也能上报，且同一局幂等不重复；STORY/多人不上报。
"""
import os, sys, types, time
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ZOMBIE_SKIP_UPDATE_CHECK", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ok = 0
def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name
    ok += 1

# ============ 1) 榜单缓存与加载 ============
import leaderboard as lb
from zombie_pkg.mix_menu import MenuMixin

fetched = []
import threading
_gate = threading.Event()
_gate2 = threading.Event()
class FakeMgr:
    def fetch_rankings(self, **kw):
        fetched.append(kw)
        # 第1次 ENDLESS、第2次手动刷新分别阻塞，便于确定性观察“加载中”
        if len(fetched) == 1 and not _gate.is_set():
            _gate.wait(3)
        if len(fetched) == 2 and not _gate2.is_set():
            _gate2.wait(3)
        return [{"player": "net"}]
    def flush_async(self):
        pass
lb.get_manager = lambda: FakeMgr()

class H(MenuMixin):
    pass

h = H()
h.gr_mode = "TIMED"; h.gr_diff = "全部"; h.gr_req_id = 0
h.gr_cache = {"TIMED|全部": [{"player": "cached"}]}
h.gr_rows = None; h.gr_loading = True
MenuMixin.gr_start_load(h)
check("命中缓存直接上屏且不联网",
      h.gr_rows == [{"player": "cached"}] and h.gr_loading is False and fetched == [])

# 切换到未缓存的 ENDLESS：起后台线程拉取，参数带 mode
h.gr_rows = None
MenuMixin.gr_start_load(h, mode="ENDLESS", force=False)
check("未缓存模式进入加载态并自增请求序号", h.gr_loading is True and h.gr_req_id == 1)
_gate.set()
deadline = time.time() + 3
while h.gr_loading and time.time() < deadline:
    time.sleep(0.05)
check("后台拉取完成并上屏 ENDLESS 结果",
      h.gr_loading is False and h.gr_rows == [{"player": "net"}]
      and fetched and fetched[-1].get("mode") == "ENDLESS")
check("结果写入按模式区分的缓存", "ENDLESS|全部" in h.gr_cache)

# 再次切回 TIMED 命中缓存，不新增网络请求
n_before = len(fetched)
MenuMixin.gr_start_load(h, mode="TIMED", force=False)
check("切回已缓存模式不重复联网", h.gr_rows == [{"player": "cached"}] and len(fetched) == n_before)

# force=True 无视缓存强制联网，并使旧请求作废
n_before = len(fetched)
MenuMixin.gr_start_load(h, force=True)
_deadline = time.time() + 2
while len(fetched) < n_before + 1 and time.time() < _deadline:
    time.sleep(0.02)
check("手动刷新强制联网且请求序号+1", h.gr_loading is True and h.gr_req_id == 2
      and len(fetched) == n_before + 1)
_gate2.set()
deadline = time.time() + 3
while h.gr_loading and time.time() < deadline:
    time.sleep(0.05)
check("强制刷新完成", h.gr_loading is False)

# ============ 2) 榜单按钮跨帧持久化 ============
import renderer_pkg.draw_ui as du

g = types.SimpleNamespace(gr_btns={})
s = types.SimpleNamespace()
b1 = du.UiMixin._gr_button(s, g, "gr_back", 10, 20, 100, 40, "返回菜单", (200, 40, 40), 21)
b2 = du.UiMixin._gr_button(s, g, "gr_back", 12, 22, 120, 44, "返回菜单", (200, 40, 40), 21)
check("同一 key 返回同一 Button 实例（跨帧保留触摸状态）", b1 is b2)
check("每帧同步最新几何", b1.base_x == 12 and b1.base_y == 22
      and b1.base_w == 120 and b1.base_h == 44)
b3 = du.UiMixin._gr_button(s, g, "gr_refresh", 0, 0, 1, 1, "刷新榜单", (0, 200, 0))
check("不同 key 是独立按钮", b3 is not b1 and set(g.gr_btns) == {"gr_back", "gr_refresh"})

# 真实触摸跨帧 down/up 必须能触发（回归“点返回没反应”）
import pygame
from ui import Button
btn = du.UiMixin._gr_button(s, g, "gr_back", 100, 100, 200, 44, "返回菜单", (200, 40, 40))
# 第一帧：手指按下（touch_events 归一化坐标，scale=1）
down = [{"type": "down", "id": 1, "pos": (150, 122)}]
clicked_frame1 = btn.update((0, 0), (0, 0, 0), down, 1.0)
check("按下帧不立即触发点击", clicked_frame1 is False)
# 第二帧：抬手（新事件列表，鼠标位置仍在按钮内）
up = [{"type": "up", "id": 1, "pos": (150, 122)}]
clicked_frame2 = btn.update((150, 122), (1, 0, 0), up, 1.0)
check("跨帧抬手触发一次点击（返回可用）", clicked_frame2 is True)

# ============ 3) ENDLESS 上报幂等与模式门禁 ============
import rank_score as rs
from config import GameMode
from zombie_pkg.mix_playing import PlayingMixin

submitted = []
rs.build_race_snapshot = lambda game, victory=False: {"mode": getattr(game.config.game_mode, "name", "?")}
class FakeMgr2:
    def submit(self, snap, background=True):
        submitted.append(snap)
        return True
lb.get_manager = lambda: FakeMgr2()

class P:
    pass
p = P()
p.config = types.SimpleNamespace(game_mode=GameMode.ENDLESS)
p.player2 = None
p.is_multiplayer_active = lambda: False
p._lb_submitted = False
PlayingMixin._submit_leaderboard(p, victory=False)
PlayingMixin._submit_leaderboard(p, victory=False)
check("ENDLESS 死亡上报且同一局幂等仅一次", len(submitted) == 1
      and submitted[0]["mode"] == "ENDLESS")

p2 = P()
p2.config = types.SimpleNamespace(game_mode=GameMode.STORY)
p2.player2 = None
p2.is_multiplayer_active = lambda: False
p2._lb_submitted = False
PlayingMixin._submit_leaderboard(p2)
check("STORY 模式不上报", submitted and len(submitted) == 1)

p3 = P()
p3.config = types.SimpleNamespace(game_mode=GameMode.ENDLESS)
p3.player2 = object()
p3.is_multiplayer_active = lambda: False
p3._lb_submitted = False
PlayingMixin._submit_leaderboard(p3)
check("双人模式不上报", len(submitted) == 1)

# ============ 4) 击杀加分聚合飘字 + HUD 脉冲 ============
class FX(PlayingMixin):
    pass
fx = FX()
fx.player = types.SimpleNamespace(x=120, y=200)
fx.floating_texts = []
en = types.SimpleNamespace(x=120, y=190, is_boss=False, is_elite=False)
# 连续普通击杀：未达上限且未停顿前不逐杀弹字（防刷屏），但脉冲点亮、分数累计
for _ in range(3):
    PlayingMixin._add_score_pop(fx, 10, en)
check("普通击杀先聚合不刷屏", len(fx.floating_texts) == 0
      and fx._score_pop_acc == 30 and fx._score_pop_combo == 3
      and fx._score_pulse == 1.0)
PlayingMixin._flush_score_pop(fx)
check("聚合后弹出 +30 x3 连击", len(fx.floating_texts) == 1
      and fx.floating_texts[-1].text == "+30  x3")
# 停顿兜底：更新循环在 0.18s 后把残留批次打出
PlayingMixin._add_score_pop(fx, 15, en)
fx._score_pop_last = pygame.time.get_ticks() / 1000.0 - 1.0
PlayingMixin._update_score_fx(fx, 0.016)
check("停顿后自动打出最后一批", fx._score_pop_acc == 0 and len(fx.floating_texts) == 2)
# Boss/高分立即弹，不参与聚合
PlayingMixin._add_score_pop(fx, 3000, types.SimpleNamespace(
    x=1, y=1, is_boss=True, is_elite=False))
check("Boss 击杀立即大飘字", fx.floating_texts[-1].text == "+3000")
# 脉冲衰减
fx._score_pulse = 1.0
PlayingMixin._update_score_fx(fx, 0.1)
check("HUD 脉冲随时间衰减", abs(fx._score_pulse - 0.66) < 1e-6)

print(f"\n结果：通过 {ok} 项，失败 0 项")

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.0.1 排行榜可靠性回归：
1) 每局重置幂等锁，"再来一局"后第二局仍可上报（跨局漏报根因）；
2) 永久失败成绩进死信，不阻塞队头其后的正常成绩（队头阻塞）；
3) 5xx / 网络错误有限重试，成功后出队；
4) 死信与状态落盘，可被新 Manager 恢复；
5) 安卓 CA 上下文与多路径定位；
6) start_game 接线：重置标志 + 开局补传离线队列。
"""
import os, sys, json, types, shutil
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ZOMBIE_SKIP_UPDATE_CHECK", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import leaderboard as lb
import rank_score as rs
from config import GameMode
from zombie_pkg.mix_playing import PlayingMixin

ok = 0
def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name
    ok += 1

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
TMP1 = os.path.join(HERE, "_tmp_v301_lb1")
TMP2 = os.path.join(HERE, "_tmp_v301_lb2")
shutil.rmtree(TMP1, ignore_errors=True)
shutil.rmtree(TMP2, ignore_errors=True)
CFG = {"url": "https://x.supabase.co", "anon_key": "k"}

# ---------- 1) 跨局重置后可再次上报 ----------
submitted = []
rs.build_race_snapshot = lambda game, victory=False: {"mode": "ENDLESS"}

class FakeMgr:
    def submit(self, snap, background=True):
        submitted.append(snap)
        return True

lb.get_manager = lambda: FakeMgr()

class P:
    pass

def make_p():
    p = P()
    p.config = types.SimpleNamespace(game_mode=GameMode.ENDLESS)
    p.player2 = None
    p.is_multiplayer_active = lambda: False
    p._lb_submitted = False
    return p

p = make_p()
PlayingMixin._submit_leaderboard(p)
check("首局成功入队并锁定", len(submitted) == 1 and p._lb_submitted is True)
PlayingMixin._submit_leaderboard(p)
check("同局重复结算幂等", len(submitted) == 1)
# 模拟 start_game 每局重置
p._lb_submitted = False
PlayingMixin._submit_leaderboard(p)
check("新一局重置后可再次上报（修复跨局漏报）", len(submitted) == 2)

# start_game 源码接线（Game 实例跨局复用，重置必须发生在开局）
gc_path = os.path.join(ROOT, "zombie_pkg", "game_core.py")
src = open(gc_path, encoding="utf-8").read()
_i = src.index("def start_game")
_j = src.find("\n    def ", _i + 10)
body = src[_i:_j if _j != -1 else len(src)]
check("start_game 重置 _lb_submitted/_race_recorded",
      "self._lb_submitted = False" in body and "self._race_recorded = False" in body)
check("start_game 开局触发离线队列补传", "flush_async" in body)

# ---------- 2) 永久失败进死信，不阻塞队头其后的好成绩 ----------
calls = []
def transport_dead_good(method, url, headers, body, timeout=15.0):
    payload = json.loads(body.decode()) if body else {}
    calls.append(payload.get("player"))
    if payload.get("player") == "bad":
        return 422, b'{"message":"invalid payload"}'
    return 201, b""

mgr = lb.LeaderboardManager(config=CFG, data_dir=TMP1, transport=transport_dead_good)
mgr._queue = [
    lb.normalize_payload({"player": "bad", "score": 100, "kills": 1}),
    lb.normalize_payload({"player": "good", "score": 200, "kills": 2}),
]
mgr._save_queue()
flush_ok = mgr.flush()
check("死信隔离后整轮 flush 不被坏成绩阻塞", flush_ok is True)
check("坏成绩进死信、好成绩正常上传、队列清空",
      mgr.pending_count() == 0 and len(mgr._dead) == 1
      and mgr._dead[0]["player"] == "bad" and "good" in calls)
check("坏成绩经历完整字段降级（完整+两档剥离=3次POST）", calls.count("bad") == 3)

st_path = os.path.join(TMP1, lb.STATUS_FILE)
st = json.load(open(st_path, encoding="utf-8"))
check("状态文件记录 pending=0/dead=1", st.get("pending") == 0 and st.get("dead") == 1)
mgr_reload = lb.LeaderboardManager(config=CFG, data_dir=TMP1, transport=transport_dead_good)
check("死信队列持久化并可被新实例恢复",
      len(mgr_reload._dead) == 1 and mgr_reload._dead[0]["player"] == "bad")
check("运行日志文件已写入", os.path.isfile(os.path.join(TMP1, lb.LOG_FILE)))

# ---------- 3) 5xx 有限重试后成功 ----------
lb.RETRY_BACKOFF = (0.0, 0.0)
n503 = {"i": 0}
def transport_503(method, url, headers, body, timeout=15.0):
    n503["i"] += 1
    return (503, b"busy") if n503["i"] < 3 else (201, b"")

mgr3 = lb.LeaderboardManager(config=CFG, data_dir=TMP2, transport=transport_503)
mgr3.submit({"player": "retry", "score": 300, "kills": 3}, background=False)
check("503 有限重试后成功（共 3 次请求）且出队",
      n503["i"] == 3 and mgr3.pending_count() == 0)

# ---------- 4) 网络异常重试耗尽：保留队列、不进死信 ----------
def transport_neterr(*a, **k):
    raise OSError("network down")

mgr4 = lb.LeaderboardManager(config=CFG, data_dir=TMP2, transport=transport_neterr)
mgr4._queue = []
mgr4.submit({"player": "offline", "score": 400, "kills": 4}, background=False)
check("网络异常重试耗尽仍保留队列待补传", mgr4.pending_count() == 1)
check("可重试失败不误入死信", len(mgr4._dead) == 0)

# ---------- 5) 安卓 CA / SSL 上下文 ----------
import ssl
ctx = lb._ssl_context()
check("SSL 上下文可构建", isinstance(ctx, ssl.SSLContext))
paths = lb._ca_candidate_paths()
check("能定位到随包 cacert.pem",
      any(p.endswith("cacert.pem") and os.path.isfile(p) for p in paths))

shutil.rmtree(TMP1, ignore_errors=True)
shutil.rmtree(TMP2, ignore_errors=True)
print(f"\n结果：通过 {ok} 项，失败 0 项")

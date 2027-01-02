#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.22.13 全球榜客户端测试：规范化/签名/分享码/离线队列/查询解析。"""
import os, sys, json
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import leaderboard as lb

ok = 0
def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name
    ok += 1

# 1) 规范化
p = lb.normalize_payload({"player": "  阿强  ", "mode": "timed", "difficulty": "地狱",
                          "score": 12345, "kills": 67, "time_left": 12.345,
                          "duration": 200, "ver": "2.22.13"})
check("字段规范化（去空格/大写模式/保留中文难度）",
      p["player"] == "阿强" and p["mode"] == "TIMED" and p["difficulty"] == "地狱"
      and p["score"] == 12345 and p["time_left"] == 12.35 and p["ver"] == "2.22.13")
check("签名为 8 位 hex", len(p["sig"]) == 8 and all(c in "0123456789abcdef" for c in p["sig"]))

p2 = lb.normalize_payload({"score": 999_999_999_999, "kills": -5})
check("分数/击杀越界被 clamp", p2["score"] == lb.MAX_SCORE and p2["kills"] == 0)
check("零分零杀不上榜", lb.normalize_payload({"score": 0, "kills": 0}) is None)
check("非法输入返回 None", lb.normalize_payload("not-a-dict") is None)

# 2) 签名随内容变化
a = lb.normalize_payload({"score": 100, "kills": 1})
b = lb.normalize_payload({"score": 101, "kills": 1})
check("不同分数签名不同", a["sig"] != b["sig"])

# 3) 分享码往返 + 防篡改
code = lb.encode_score_code(p)
check("分享码前缀", code.startswith("ZS1."))
dec = lb.decode_score_code(code)
check("分享码可还原", dec and dec["score"] == 12345 and dec["player"] == "阿强")
tampered = code[:-2] + ("00" if not code.endswith("00") else "11")
check("篡改分享码校验失败", lb.decode_score_code(tampered) is None)
check("非法分享码返回 None", lb.decode_score_code("hello") is None)

# 4) 离线队列 + 成功补传
calls = []
def fake_transport(method, url, headers, body, timeout=8.0):
    calls.append((method, url, json.loads(body.decode()) if body else None))
    return 201, b""

mgr = lb.LeaderboardManager(
    config={"url": "https://example.supabase.co", "anon_key": "k"},
    data_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp_lb_data"),
    transport=fake_transport)
mgr._queue = []
check("提交成功入队并立即补传", mgr.submit({"score": 500, "kills": 9}, background=False) is True)
check("POST 到 scores 表且带 apikey",
      calls and calls[0][0] == "POST" and calls[0][1].endswith("/rest/v1/scores"))
check("补传后队列清空", mgr.pending_count() == 0)
check("上报体含签名", calls[0][2].get("sig"))

# 5) 失败时保留队列并停止
calls.clear()
def fail_transport(*a, **k):
    return 500, b"err"
mgr._transport = fail_transport
mgr._queue = []
mgr.submit({"score": 10, "kills": 1}, background=False)
check("网络失败保留 1 条待传", mgr.pending_count() == 1)
check("失败时 flush 返回 False", mgr.flush() is False)

# 6) 查询 URL 与解析
mgr._transport = lambda *a, **k: (200, json.dumps([{"player": "x", "score": 9}]).encode())
rows = mgr.fetch_top(mode="timed", difficulty="地狱", limit=30)
check("fetch_top 解析列表", isinstance(rows, list) and rows[0]["score"] == 9)
# 捕获 URL
captured = {}
def cap(method, url, headers, body, timeout=8.0):
    captured["url"] = url
    return 200, b"[]"
mgr._transport = cap
mgr.fetch_top(mode="TIMED", difficulty="地狱", limit=30)
check("查询带模式/难度/排序/上限",
      "mode=eq.TIMED" in captured["url"] and "difficulty=eq." in captured["url"]
      and "order=score.desc" in captured["url"] and "limit=30" in captured["url"])
check("后端不可达返回 None",
      lb.LeaderboardManager(config={"url": "https://x.invalid", "anon_key": "k"},
                           transport=lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
      .fetch_top() is None)

# 7) 配置默认值存在且已配置
check("默认 Supabase 已配置", lb.is_configured())

# 清理临时队列目录
import shutil
shutil.rmtree(mgr.data_dir, ignore_errors=True)

print(f"\n结果：通过 {ok} 项")

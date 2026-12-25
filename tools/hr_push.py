#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""心率推送器（配合 mods/heart_rate.py 使用）

用途：游戏进程本身不需要蓝牙依赖。这个脚本负责读手环，再把心率推给游戏里的
本地数据桥（mod_loader.start_data_bridge，默认 127.0.0.1:8765）。

用法：
    python3 tools/hr_push.py --sim            # 模拟心率，先验证链路
    python3 tools/hr_push.py                  # 用 bleak 读手环并推送
    python3 tools/hr_push.py --port 8765 --url http://127.0.0.1:8765/push

手环侧准备：小米运动健康 → 手环 → 「心率广播」打开。
"""

import argparse
import json
import random
import sys
import time
import urllib.request

HR_SERVICE = "0000180d-0000-1000-8000-00805f9b34fb"
HR_CHAR = "00002a37-0000-1000-8000-00805f9b34fb"


def push(url, key, value):
    body = json.dumps({"key": key, "value": value}).encode("utf-8")
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def parse_hr(data):
    if not data:
        return 0
    flags = data[0]
    if flags & 0x01:
        return int(data[1]) | (int(data[2]) << 8)
    return int(data[1])


def run_sim(url, key, secs=0):
    print("[hr] 模拟模式，Ctrl+C 退出")
    bpm = 72.0
    t0 = time.time()
    while secs <= 0 or time.time() - t0 < secs:
        bpm += random.uniform(-2.2, 2.2)
        bpm = max(58.0, min(150.0, bpm))
        ok = push(url, key, int(bpm))
        print("\r[hr] %d BPM  %s" % (int(bpm), "OK" if ok else "游戏未运行？"), end="")
        sys.stdout.flush()
        time.sleep(1.0)
    print()


def run_ble(url, key):
    try:
        import asyncio
        from bleak import BleakScanner, BleakClient
    except Exception as e:
        print("[hr] 缺少 bleak：pip install bleak（%s）" % e)
        return 1

    def on_data(_s, data):
        bpm = parse_hr(bytes(data))
        if bpm > 0:
            push(url, key, bpm)
            print("\r[hr] 手环 %d BPM" % bpm, end="")
            sys.stdout.flush()

    async def main():
        print("[hr] 扫描心率广播设备…")
        dev = await BleakScanner.find_device_by_filter(
            lambda d, ad: (HR_SERVICE in [str(u).lower() for u in (ad.service_uuids or [])]
                           or any(k in (d.name or "").lower()
                                  for k in ("mi band", "xiaomi", "mi smart", "redmi", "小米"))),
            timeout=15.0)
        if dev is None:
            print("[hr] 没找到设备：确认手环已打开「心率广播」")
            return 1
        print("[hr] 连接 %s" % (dev.name or dev.address))
        async with BleakClient(dev) as cli:
            await cli.start_notify(HR_CHAR, on_data)
            while cli.is_connected:
                await asyncio.sleep(1.0)
        return 0

    return asyncio.run(main())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8765/push")
    ap.add_argument("--key", default="hr")
    ap.add_argument("--sim", action="store_true", help="模拟心率")
    ap.add_argument("--secs", type=float, default=0)
    args = ap.parse_args()
    if args.sim:
        run_sim(args.url, args.key, args.secs)
        return 0
    return run_ble(args.url, args.key)


if __name__ == "__main__":
    sys.exit(main())

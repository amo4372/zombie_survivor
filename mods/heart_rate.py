"""
心率广播 · 趣味 Mod（v2.20.0）

把小米手环（或任何支持 BLE 心率广播的胸带/手表）的实时心率显示在游戏 HUD 上。

两种取数方式，任选其一：

1) 游戏内直接读 BLE（需要 python 包 `bleak`，PC / 有 BLE 权限的安卓都可用）
   手环上打开「心率广播」（小米运动健康 → 手环 → 心率广播），进游戏即可。
   本 mod 会自动扫描 0x180D 心率服务的设备并订阅 0x2A37。

2) 外部推送（游戏内不需要任何蓝牙依赖 —— 手机端推荐）
   本 mod 首次运行会在 127.0.0.1:8765 起一个本地数据桥，然后：
       python3 tools/hr_push.py --sim          # 模拟心率，先看效果
       python3 tools/hr_push.py                # 用 bleak 读手环并推给游戏
   任何程序都可以 POST：
       curl -X POST http://127.0.0.1:8765/push -d '{"key":"hr","value":78}'

显示位置：游戏内置「MOD 数据板」（右上角），由 mod_loader.hud_set() 统一排版。
"""

import threading
import time

MOD_ID = "heart_rate"
MOD_NAME = "心率广播"
MOD_VERSION = "1.0.0"
MOD_AUTHOR = "静默档案"
MOD_DESCRIPTION = "读取小米手环/心率带的 BLE 广播并显示在 HUD 数据板上"
_HR_UUID_SERVICE = "0000180d-0000-1000-8000-00805f9b34fb"
_HR_UUID_CHAR = "00002a37-0000-1000-8000-00805f9b34fb"

_api = None
_state = {
    "bpm": 0,
    "ts": 0.0,
    "source": "",       # "ble" / "bridge" / ""
    "ble_error": "",
    "bridge_port": 0,
    "started": False,
}


def _parse_hr(data):
    """解析 0x2A37 Heart Rate Measurement（flags bit0: 0=uint8, 1=uint16）"""
    try:
        if not data:
            return 0
        flags = data[0]
        if flags & 0x01:
            return int(data[1]) | (int(data[2]) << 8)
        return int(data[1])
    except Exception:
        return 0


def _ble_worker():
    """后台线程：扫描 + 订阅心率广播（卡死/断线自动重连）"""
    try:
        import asyncio
        from bleak import BleakScanner, BleakClient
    except Exception as e:                     # 没有 bleak 就安静退化成"外部推送"模式
        _state["ble_error"] = "未安装 bleak：%s" % e
        return

    def _on_data(_sender, data):
        bpm = _parse_hr(bytes(data))
        if bpm > 0:
            _state["bpm"] = bpm
            _state["ts"] = time.time()
            _state["source"] = "ble"

    async def _run():
        while True:
            try:
                dev = await BleakScanner.find_device_by_filter(
                    lambda d, ad: (_HR_UUID_SERVICE in [str(u).lower() for u in (ad.service_uuids or [])]
                                   or any(k in (d.name or "").lower()
                                          for k in ("mi band", "xiaomi", "mi smart", "redmi", "小米"))),
                    timeout=10.0)
                if dev is None:
                    await asyncio.sleep(3.0)
                    continue
                async with BleakClient(dev) as client:
                    await client.start_notify(_HR_UUID_CHAR, _on_data)
                    while client.is_connected:
                        await asyncio.sleep(1.0)
            except Exception as e:
                _state["ble_error"] = str(e)[:80]
                await asyncio.sleep(4.0)

    try:
        asyncio.run(_run())
    except Exception as e:
        _state["ble_error"] = str(e)[:80]


def _ensure_started():
    if _state["started"]:
        return
    _state["started"] = True
    # 1) 本地数据桥（外部推送用，失败不影响 BLE 模式）
    try:
        _state["bridge_port"] = _api.start_data_bridge(8765) if _api else 0
    except Exception:
        _state["bridge_port"] = 0
    # 2) BLE 读取线程（没有 bleak 会自动跳过）
    threading.Thread(target=_ble_worker, name="mod-hr-ble", daemon=True).start()


def _on_tick(game, dt):
    _ensure_started()
    # 优先用 BLE 直读；没有 BLE 数据时用总线（外部推送）
    bpm = int(_state.get("bpm") or 0)
    fresh = (time.time() - float(_state.get("ts") or 0)) < 6.0
    src = "ble"
    if not (bpm > 0 and fresh):
        try:
            _bus = _api.bus_get("hr", None) if _api else None
            if _bus is not None:
                bpm = int(float(_bus))
                src = "bridge"
                fresh = True
        except Exception:
            pass
    if bpm > 0 and fresh:
        # 心率越高，颜色越红：<80 青 / <110 黄 / 更高橙红
        col = (120, 230, 255) if bpm < 80 else ((255, 220, 120) if bpm < 110 else (255, 130, 90))
        _api.hud_set("hr", "%d BPM" % bpm, label="心率", color=col, order=0)
    else:
        _api.hud_set("hr", "-- 等待手环", label="心率", color=(150, 160, 170), order=0)


def register(mod_loader):
    """mod_loader 是 ModHookManager（带 .register 和 .mod_api）"""
    global _api
    _api = getattr(mod_loader, "mod_api", None)
    if _api is None:
        try:
            import mod_loader as _ml
            _api = _ml.mod_api
        except Exception:
            return None
    mod_loader.register("on_game_tick", _on_tick)
    return {"name": MOD_NAME, "version": MOD_VERSION,
            "author": MOD_AUTHOR, "description": MOD_DESCRIPTION}

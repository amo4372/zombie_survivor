# -*- coding: utf-8 -*-
"""局域网房间发现（v2.10.0）

Host 每 1.5 秒往 UDP 47779 广播一次房间摘要；客户端在同一端口监听，
4 秒没更新就从列表里过期。广播失败（某些手机热点/路由器）不影响
手动输入 IP 加入 —— 那条路径永远可用。
"""
import json
import socket
import threading
import time


class RoomAnnouncer(threading.Thread):
    def __init__(self, room_info_fn, port=47779, interval=1.5):
        super().__init__(daemon=True, name="zs-net-announcer")
        self.room_info_fn = room_info_fn
        self.port = int(port)
        self.interval = float(interval)
        self._stop = threading.Event()
        self.sock = None

    def run(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except Exception:
            self.sock = None
        while not self._stop.is_set():
            try:
                info = self.room_info_fn() or {}
                if info:
                    info["app"] = "zombie_survivor_net"
                    info["ts"] = time.time()
                    data = json.dumps(info, ensure_ascii=False).encode("utf-8")
                    if self.sock is not None and len(data) < 1400:
                        for target in (("255.255.255.255", self.port),):
                            try:
                                self.sock.sendto(data, target)
                            except Exception:
                                pass
            except Exception:
                pass
            self._stop.wait(self.interval)

    def stop(self):
        self._stop.set()
        try:
            if self.sock is not None:
                self.sock.close()
        except Exception:
            pass


class RoomBrowser(threading.Thread):
    def __init__(self, port=47779, expire=4.5):
        super().__init__(daemon=True, name="zs-net-browser")
        self.port = int(port)
        self.expire = float(expire)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._rooms = {}
        self.error = ""

    def run(self):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", self.port))
            sock.settimeout(0.6)
        except Exception as e:
            self.error = "%s: %s" % (type(e).__name__, e)
            return
        while not self._stop.is_set():
            try:
                data, addr = sock.recvfrom(2048)
                info = json.loads(data.decode("utf-8"))
                if not isinstance(info, dict) or info.get("app") != "zombie_survivor_net":
                    continue
                if float(info.get("ts", 0) or 0) <= 0:
                    info["ts"] = time.time()
                key = "%s:%s" % (addr[0], info.get("port"))
                info["ip"] = addr[0]
                info["seen"] = time.time()
                with self._lock:
                    self._rooms[key] = info
            except socket.timeout:
                pass
            except Exception:
                continue
        try:
            sock.close()
        except Exception:
            pass

    def rooms(self):
        now = time.time()
        with self._lock:
            dead = [k for k, v in self._rooms.items()
                    if now - float(v.get("seen", 0)) > self.expire]
            for k in dead:
                self._rooms.pop(k, None)
            return sorted(self._rooms.values(), key=lambda r: str(r.get("name", "")))

    def stop(self):
        self._stop.set()

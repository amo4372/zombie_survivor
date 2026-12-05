# -*- coding: utf-8 -*-
"""客户端网络会话（v2.10.0）

只负责「连上去 / 收消息 / 发输入」。收到的消息进队列，由主线程 Game 消费。
所有 socket 读写都在后台线程或带锁，主线程永不阻塞。
"""
import queue
import socket
import threading
import time

from .protocol import NET_VERSION, DEFAULT_TCP_PORT, encode, decode, send_line, connect


class GameClient:
    def __init__(self, host, port=DEFAULT_TCP_PORT, name="玩家", password="",
                 weapon=None, character=None, timeout=4.0):
        self.host = str(host).strip()
        self.port = int(port)
        self.name = str(name or "玩家")[:12]
        self.password = str(password or "")
        self.weapon = weapon
        self.character = character
        self.sock = None
        self.you = None
        self.room = {}
        self.lobby = {}
        self.connected = False
        self.error = ""
        self.latency = 0.0
        self._msgs = queue.SimpleQueue()
        self._write_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._timeout = float(timeout)
        self.msgs_sent = 0

    # ------------------------------------------------------------------
    def connect_now(self):
        sock, err = connect(self.host, self.port, timeout=self._timeout)
        if sock is None:
            self.error = "连接 %s:%s 失败：%s" % (self.host, self.port, err)
            return False
        try:
            send_line(sock, {"cmd": "hello", "ver": NET_VERSION, "name": self.name,
                             "password": self.password, "weapon": self.weapon,
                             "character": self.character})
            sock.settimeout(self._timeout)
            f = sock.makefile("rb")
            line = f.readline(65536)
            msg = decode(line) if line else None
            if not isinstance(msg, dict):
                self.error = "服务器没有响应"
                sock.close()
                return False
            if msg.get("type") == "error":
                self.error = str(msg.get("text", "加入失败"))
                sock.close()
                return False
            if msg.get("type") != "welcome":
                self.error = "协议错误：%s" % msg.get("type")
                sock.close()
                return False
            self.you = int(msg.get("you", 0))
            self.room = msg.get("room") or {}
            self.lobby = msg.get("lobby") or {}
            self.sock = sock
            sock.settimeout(None)
            self.connected = True
            # v2.10.0 修复：welcome 必须先入队，再启动读线程，
            # 否则 lobby 会先于 welcome 到达（顺序反了，UI 拿不到自己的 id）。
            self._msgs.put(msg)
            self._thread = threading.Thread(target=self._read_loop, args=(f,),
                                            daemon=True, name="zs-net-client-read")
            self._thread.start()
            return True
        except Exception as e:
            self.error = "握手失败：%s: %s" % (type(e).__name__, e)
            try:
                sock.close()
            except Exception:
                pass
            return False

    def _read_loop(self, f):
        while not self._stop.is_set():
            try:
                line = f.readline(65536)
            except Exception:
                break
            if not line:
                break
            msg = decode(line)
            if msg is not None:
                self._msgs.put(msg)
        self.connected = False
        self._msgs.put({"type": "disconnected"})

    # ------------------------------------------------------------------
    def send(self, msg):
        if not self.connected or self.sock is None:
            return False
        msg.setdefault("cmd", msg.get("cmd"))
        ok = send_line(self.sock, msg, self._write_lock)
        if ok:
            self.msgs_sent += 1
        else:
            self.connected = False
        return ok

    def send_input(self, mx, my, aim, shoot, sprint=False, skill=None,
                   skill_angle=0.0, skill_ratio=1.0,
                   throw=False, throw_angle=0.0, throw_ratio=1.0,
                   throw_type=None, weapon_index=0):
        """v2.10.5：新增投掷指令；skill/throw 为「一次性事件」，发完即空。"""
        return self.send({"cmd": "input", "mx": round(float(mx), 3),
                          "my": round(float(my), 3), "aim": round(float(aim), 1),
                          "shoot": bool(shoot), "sprint": bool(sprint),
                          "skill": skill, "skill_angle": round(float(skill_angle), 1),
                          "skill_ratio": round(float(skill_ratio), 2),
                          "throw": bool(throw),
                          "throw_angle": round(float(throw_angle), 1),
                          "throw_ratio": round(float(throw_ratio), 2),
                          "throw_type": throw_type,
                          "wi": int(weapon_index or 0)})

    def poll(self):
        out = []
        while True:
            try:
                out.append(self._msgs.get_nowait())
            except queue.Empty:
                break
        return out

    def close(self):
        self._stop.set()
        try:
            if self.sock is not None:
                send_line(self.sock, {"cmd": "leave"})
                self.sock.close()
        except Exception:
            pass
        self.connected = False

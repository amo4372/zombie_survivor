# -*- coding: utf-8 -*-
"""主机端网络服务（v2.10.0）

职责边界：
- 本模块只管「连接 / 大厅 / 聊天 / 准备 / 选人 / 收输入 / 发快照」，
  **不跑游戏逻辑**。游戏逻辑仍在主线程的 Game 对象里，通过 poll() 取事件、
  通过 get_input() 取每个玩家的最新输入。
- 主机自己是 0 号玩家，永远在线、永远 ready。
"""
import json
import queue
import socket
import threading
import time

from .protocol import (NET_VERSION, DEFAULT_TCP_PORT, encode, decode,
                       send_line, open_listener, local_ip)


class GameServer:
    def __init__(self, port=DEFAULT_TCP_PORT, room_name="我的房间", host_name="房主",
                 password="", max_players=8, map_id=0, mode="timed", teams=2):
        self.port = int(port)
        self.room_name = str(room_name or "我的房间")[:24]
        self.password = str(password or "")
        self.max_players = max(2, min(8, int(max_players or 8)))
        self.map_id = map_id
        self.mode = mode
        self.teams = max(1, min(4, int(teams or 2)))
        self.state = "lobby"          # lobby / select / playing / ended
        self.select_deadline = 0.0
        self.select_seconds = 30.0

        self.ip = local_ip()
        self.players = {0: {"id": 0, "name": str(host_name or "房主")[:12], "team": 0,
                            "ready": True, "weapon": None, "character": None,
                            "weapon_level": 1, "char_level": 1,
                            "select_sent": False, "connected": True, "host": True}}
        self.conns = {}               # pid -> {"sock","lock","addr"}
        self.inputs = {0: {}}
        self._lock = threading.RLock()
        self._events = queue.Queue()
        self._stop = threading.Event()
        self._listener = None
        self._accept_thread = None
        self.error = ""
        self.snaps_sent = 0

    # ------------------------------------------------------------------ 生命周期
    def start(self):
        s, err = open_listener(self.port)
        if s is None:
            self.error = "监听端口 %d 失败：%s" % (self.port, err)
            return False
        self._listener = s
        self._accept_thread = threading.Thread(target=self._accept_loop,
                                               daemon=True, name="zs-net-accept")
        self._accept_thread.start()
        return True

    def stop(self):
        self._stop.set()
        try:
            if self._listener is not None:
                self._listener.close()
        except Exception:
            pass
        with self._lock:
            conns = list(self.conns.items())
            self.conns.clear()
        for _pid, c in conns:
            try:
                c["sock"].close()
            except Exception:
                pass

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                sock, addr = self._listener.accept()
            except socket.timeout:
                continue
            except Exception:
                break
            threading.Thread(target=self._client_loop, args=(sock, addr),
                             daemon=True, name="zs-net-client").start()

    # ------------------------------------------------------------------ 大厅
    def lobby_payload(self):
        with self._lock:
            return {
                "type": "lobby",
                "room": {"name": self.room_name, "ip": self.ip, "port": self.port,
                         "map": self.map_id, "mode": self.mode},
                "state": self.state,
                "teams": self.teams,
                "max_players": self.max_players,
                "players": [dict(p) for p in self.players.values()],
            }

    def room_summary(self):
        with self._lock:
            return {
                "name": self.room_name,
                "host": self.players[0]["name"],
                "ip": self.ip,
                "port": self.port,
                "players": len([p for p in self.players.values() if p.get("connected")]),
                "max": self.max_players,
                "locked": bool(self.password),
                "teams": self.teams,
                "map": self.map_id,
                "mode": self.mode,
                "state": self.state,
            }

    def broadcast(self, msg, skip_pid=None):
        data = encode(msg)
        with self._lock:
            conns = list(self.conns.items())
        dead = []
        for pid, c in conns:
            if pid == skip_pid:
                continue
            try:
                with c["lock"]:
                    c["sock"].sendall(data)
            except Exception:
                dead.append(pid)
        for pid in dead:
            self._drop(pid)

    def broadcast_lobby(self):
        self.broadcast(self.lobby_payload())

    def send_to(self, pid, msg):
        with self._lock:
            c = self.conns.get(pid)
        if not c:
            return False
        try:
            with c["lock"]:
                c["sock"].sendall(encode(msg))
            return True
        except Exception:
            self._drop(pid)
            return False

    def chat(self, pid, text):
        with self._lock:
            p = self.players.get(pid)
        if not p:
            return
        text = str(text or "").strip()
        if not text:
            return
        text = text[:120]
        self.broadcast({"type": "chat", "id": pid, "name": p["name"],
                        "text": text, "t": time.time()})
        try:
            self._events.put({"type": "chat", "id": pid, "name": p["name"], "text": text})
        except Exception:
            pass

    def set_team(self, pid, team):
        with self._lock:
            p = self.players.get(pid)
            if not p:
                return
            p["team"] = max(0, min(self.teams - 1, int(team)))
        self.broadcast_lobby()

    def set_ready(self, pid, ready):
        with self._lock:
            p = self.players.get(pid)
            if p and not p.get("host"):
                p["ready"] = bool(ready)
        self.broadcast_lobby()

    def set_loadout(self, pid, weapon, character,
                    weapon_level=None, char_level=None):
        _all_sent = False
        with self._lock:
            p = self.players.get(pid)
            if not p:
                return
            p["weapon"] = weapon
            p["character"] = character
            if weapon_level is not None:
                p["weapon_level"] = max(1, int(weapon_level))
            if char_level is not None:
                p["char_level"] = max(1, int(char_level))
            p["select_sent"] = True
            _all_sent = all(q.get("select_sent") for q in self.players.values())
        self.broadcast_lobby()
        self._events.put({"type": "loadout", "id": pid,
                          "weapon": weapon, "character": character,
                          "weapon_level": p.get("weapon_level", 1),
                          "char_level": p.get("char_level", 1)})
        # v2.10.0：所有人都选完就立刻开赛（不等 30 秒超时）。
        if _all_sent:
            self.finish_select()

    def begin_select(self):
        with self._lock:
            if self.state != "lobby":
                return False
            self.state = "select"
            self.select_deadline = time.time() + self.select_seconds
            for p in self.players.values():
                p["select_sent"] = False
        self.broadcast({"type": "select_start", "seconds": self.select_seconds,
                        "teams": self.teams, "map": self.map_id, "mode": self.mode})
        self._events.put({"type": "select_start", "seconds": self.select_seconds})
        return True

    def tick(self):
        """由主机游戏循环每帧调用：选人超时就自动补默认并开赛。"""
        with self._lock:
            if self.state != "select":
                return
            if any(not p.get("select_sent") for p in self.players.values()):
                if time.time() < self.select_deadline:
                    return
        self.finish_select()

    def finish_select(self):
        with self._lock:
            if self.state != "select":
                return
            for p in self.players.values():
                if not p.get("select_sent"):
                    p["weapon"] = p.get("weapon") or "手枪"
                    p["character"] = p.get("character") or "幸存者"
                    p["select_sent"] = True
            match = {
                "type": "match_start",
                "map": self.map_id, "mode": self.mode, "teams": self.teams,
                "room": self.room_name,
                "players": [dict(p) for p in self.players.values()],
            }
            self.state = "playing"
        self.broadcast(match)
        self._events.put({"type": "match_start", "match": match})

    def end_match(self, result):
        with self._lock:
            self.state = "ended"
        self.broadcast({"type": "match_end", "result": result})

    def return_to_lobby(self):
        """v2.10.5：一局结束后把房间重置回大厅，允许直接再开一局。

        旧版 end_match 只把 state 设成 "ended" 就再也没人动它 ——
        begin_select 要求 state == "lobby"，所以打完一局后房主点开始永远无效，
        双方只能退房重建。这里统一重置状态并广播 to_lobby 让客户端一起回大厅。
        """
        with self._lock:
            self.state = "lobby"
            self.select_deadline = 0.0
            self.inputs = {0: {}}
            for p in self.players.values():
                p["select_sent"] = False
                p["ready"] = bool(p.get("host"))
                p["weapon"] = None
                p["character"] = None
        self.broadcast({"type": "to_lobby"})
        self.broadcast_lobby()
        self._events.put({"type": "to_lobby"})

    def broadcast_snapshot(self, payload):
        if not self.conns:
            return
        payload["type"] = "snapshot"
        payload["seq"] = self.snaps_sent
        self.snaps_sent += 1
        self.broadcast(payload)

    # ------------------------------------------------------------------ 事件
    def poll(self):
        out = []
        while True:
            try:
                out.append(self._events.get_nowait())
            except queue.Empty:
                break
        return out

    def get_input(self, pid):
        with self._lock:
            return dict(self.inputs.get(pid) or {})

    def consume_input(self, pid, *keys):
        """v2.10.5：技能/投掷是「一次性事件」，主机消费后立刻清掉。

        不清理的话，同一条输入消息会在主机连续多帧里被反复读取 ——
        表现就是按一次 Q 连扔一串手雷、按一次 G 连续施法。
        """
        with self._lock:
            inp = self.inputs.get(pid)
            if not inp:
                return
            for k in keys:
                if k in ("skill", "throw_type"):
                    inp[k] = None
                elif k == "throw":
                    inp[k] = False

    def roster(self):
        with self._lock:
            return [dict(p) for p in self.players.values()]

    def client_count(self):
        with self._lock:
            return len(self.conns)

    # ------------------------------------------------------------------ 连接处理
    def _drop(self, pid):
        with self._lock:
            c = self.conns.pop(pid, None)
            p = self.players.get(pid)
            if p:
                p["connected"] = False
        if c:
            try:
                c["sock"].close()
            except Exception:
                pass
        if p:
            self.broadcast({"type": "player_left", "id": pid, "name": p.get("name")})
            self._events.put({"type": "leave", "id": pid, "name": p.get("name")})
            self.broadcast_lobby()

    def _client_loop(self, sock, addr):
        buf = b""
        f = None
        pid = None
        try:
            sock.settimeout(8.0)
            f = sock.makefile("rb")
            line = f.readline(8192)
            if not line:
                sock.close()
                return
            hello = decode(line)
            if not isinstance(hello, dict) or hello.get("cmd") != "hello":
                send_line(sock, {"type": "error", "text": "握手失败"})
                sock.close()
                return
            if str(hello.get("ver", "")) != NET_VERSION:
                send_line(sock, {"type": "error", "text":
                             "版本不一致（房间 %s / 你 %s），请更新到同一版本"
                             % (NET_VERSION, hello.get("ver", "?"))})
                sock.close()
                return
            if self.password and str(hello.get("password", "")) != self.password:
                send_line(sock, {"type": "error", "text": "房间密码错误"})
                sock.close()
                return
            with self._lock:
                if len(self.conns) + 2 > self.max_players:
                    send_line(sock, {"type": "error", "text": "房间已满"})
                    sock.close()
                    return
                pid = max([0] + [k for k in self.players.keys() if k > 0]) + 1
                name = str(hello.get("name", "") or ("玩家%d" % pid))[:12]
                self.players[pid] = {
                    "id": pid, "name": name, "team": (pid - 1) % self.teams,
                    "ready": False, "weapon": hello.get("weapon"),
                    "character": hello.get("character"),
                    "weapon_level": 1, "char_level": 1,
                    "select_sent": False, "connected": True, "host": False,
                }
                self.inputs[pid] = {}
                self.conns[pid] = {"sock": sock, "lock": threading.Lock(), "addr": addr}
            sock.settimeout(None)
            send_line(sock, {"type": "welcome", "you": pid,
                             "room": self.room_summary(),
                             "lobby": self.lobby_payload()})
            self.broadcast_lobby()
            self._events.put({"type": "join", "id": pid, "name": name})

            while not self._stop.is_set():
                line = f.readline(65536)
                if not line:
                    break
                msg = decode(line)
                if not isinstance(msg, dict):
                    continue
                cmd = msg.get("cmd")
                if cmd == "chat":
                    self.chat(pid, msg.get("text"))
                elif cmd == "ready":
                    self.set_ready(pid, msg.get("ready"))
                elif cmd == "team":
                    self.set_team(pid, msg.get("team", 0))
                elif cmd == "loadout":
                    self.set_loadout(pid, msg.get("weapon"), msg.get("character"),
                                     weapon_level=msg.get("weapon_level"),
                                     char_level=msg.get("char_level"))
                elif cmd == "start":
                    if pid == 0:
                        self.begin_select()
                elif cmd == "input":
                    with self._lock:
                        if pid in self.players:
                            self.inputs[pid] = {
                                "mx": float(msg.get("mx", 0) or 0),
                                "my": float(msg.get("my", 0) or 0),
                                "aim": float(msg.get("aim", 0) or 0),
                                "shoot": bool(msg.get("shoot")),
                                "sprint": bool(msg.get("sprint")),
                                "skill": msg.get("skill"),
                                "skill_angle": float(msg.get("skill_angle", 0) or 0),
                                "skill_ratio": float(msg.get("skill_ratio", 1) or 1),
                                "throw": bool(msg.get("throw")),
                                "throw_angle": float(msg.get("throw_angle", 0) or 0),
                                "throw_ratio": float(msg.get("throw_ratio", 1) or 1),
                                "throw_type": msg.get("throw_type"),
                                "wi": int(msg.get("wi", 0) or 0),
                                "t": time.time(),
                            }
                elif cmd == "upgrade":
                    # v2.10.7：联机升级选卡 —— 客户端把选择结果回传主机，
                    # 由主机对该玩家的真实 Player 应用（客户端没有权威状态）
                    try:
                        _idx = int(msg.get("idx", 0) or 0)
                    except Exception:
                        _idx = 0
                    self._events.put({"type": "upgrade_pick", "pid": pid, "idx": _idx})
                elif cmd == "ping":
                    self.send_to(pid, {"type": "pong", "t": msg.get("t")})
                elif cmd == "leave":
                    break
        except Exception:
            pass
        finally:
            try:
                if f is not None:
                    f.close()
            except Exception:
                pass
            try:
                sock.close()
            except Exception:
                pass
            if pid is not None:
                self._drop(pid)

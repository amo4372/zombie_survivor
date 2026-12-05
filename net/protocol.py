# -*- coding: utf-8 -*-
"""网络联机协议层（v2.10.0）

TCP + 换行分隔的 JSON（json.dumps 会把聊天里的换行转义，所以按行切包是安全的）。
UDP 用于局域网房间广播发现。
"""
import json
import socket
import time

NET_VERSION = "2.10.0"
DISCOVERY_PORT = 47779
DEFAULT_TCP_PORT = 47778
APP_TAG = "zombie_survivor_net"
MAX_LINE = 256 * 1024


def encode(msg):
    """dict → 一行 UTF-8 JSON（带换行结尾）。"""
    return (json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def decode(line):
    try:
        obj = json.loads(line.decode("utf-8") if isinstance(line, (bytes, bytearray)) else line)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def send_line(sock, msg, lock=None):
    try:
        data = encode(msg)
        if lock is not None:
            with lock:
                sock.sendall(data)
        else:
            sock.sendall(data)
        return True
    except Exception:
        return False


def open_listener(port, backlog=8, timeout=1.0):
    """创建监听 socket；失败返回 (None, 错误文本)。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", int(port)))
        s.listen(backlog)
        s.settimeout(timeout)
        return s, ""
    except Exception as e:
        return None, "%s: %s" % (type(e).__name__, e)


def connect(host, port, timeout=4.0):
    try:
        s = socket.create_connection((host, int(port)), timeout=timeout)
        s.settimeout(None)
        return s, ""
    except Exception as e:
        return None, "%s: %s" % (type(e).__name__, e)


def local_ip():
    """尽量拿到本机在局域网里的 IP（拿不到就回 127.0.0.1）。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.4)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"

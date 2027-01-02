# -*- coding: utf-8 -*-
"""全球排行榜客户端（v2.22.13）

设计目标：
* 零第三方依赖（仅标准库 urllib / json / threading），Windows 与安卓打包都能用；
* 直连 Supabase PostgREST，客户端只持有公开的 anon/publishable key；
  数据库用 RLS 限制为「匿名可读 + 可插入」，禁止改/删成绩；
* 网络失败时成绩进入本地离线队列，联网后自动补传；
* 无网/后端不可用时，可生成「成绩分享码」，别人粘贴即可核对（带校验，防随手改）。

注意：客户端签名 sig 只是提高随手篡改门槛，密钥随包分发，**不是**强反作弊；
真正的防刷依赖服务端 RLS、分数区间校验与后续的服务端校验函数。
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from typing import Any, Callable, Dict, List, Optional

# ---------------------------------------------------------------------------
# 默认配置：anon/publishable key 本就是公开钥匙，可随客户端分发。
# 可用 data/leaderboard.json 覆盖（{"url": ..., "anon_key": ...}），便于换后端。
# ---------------------------------------------------------------------------
DEFAULT_URL = "https://imzzanmtdtuthjfmhinh.supabase.co"
DEFAULT_ANON_KEY = "sb_publishable_-qOvinqBbDtryMWMXwd_jA_IXXchMNw"
TABLE = "scores"
API_TIMEOUT = 8.0
QUEUE_MAX = 50
CODE_PREFIX = "ZS1"
_CODE_SALT = "zombie_survivor_share_v1"

# 允许上报的字段与上限（与数据库 CHECK 对齐，避免脏数据/刷分）
MAX_SCORE = 100_000_000
MAX_KILLS = 1_000_000
MAX_PLAYER_LEN = 24
_VALID_MODES = {"ENDLESS", "TIMED", "PVP", "COOP", "DAILY", "OTHER"}
_VALID_DIFFS = {"普通", "困难", "地狱", "简单", "噩梦", "NORMAL", "HARD", "HELL", "EASY"}


def _data_dir() -> str:
    """尽量定位可写的 data 目录；找不到就用当前工作目录下的 data。"""
    env = os.environ.get("ZOMBIE_DATA_DIR")
    if env:
        return env
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "data"), os.path.join(os.getcwd(), "data")):
        try:
            if os.path.isdir(cand) or os.path.isdir(os.path.dirname(cand)):
                return cand
        except Exception:
            continue
    return os.path.join(os.getcwd(), "data")


def _load_config_file() -> Dict[str, str]:
    path = os.path.join(_data_dir(), "leaderboard.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {k: str(v) for k, v in data.items() if v}
    except Exception:
        pass
    return {}


def get_config() -> Dict[str, str]:
    cfg = {"url": DEFAULT_URL, "anon_key": DEFAULT_ANON_KEY}
    cfg.update(_load_config_file())
    cfg["url"] = cfg["url"].rstrip("/")
    return cfg


def is_configured() -> bool:
    cfg = get_config()
    return bool(cfg.get("url", "").startswith("http") and cfg.get("anon_key"))


# ---------------------------------------------------------------------------
# 成绩规范化 / 校验 / 轻签名
# ---------------------------------------------------------------------------
def _norm_text(v: Any, default: str, max_len: int) -> str:
    try:
        s = str(v if v is not None else default).strip()
    except Exception:
        s = default
    if not s:
        s = default
    return s[:max_len]


def _clamp_int(v: Any, lo: int, hi: int, default: int = 0) -> int:
    try:
        n = int(float(v))
    except Exception:
        n = default
    return max(lo, min(hi, n))


def _clamp_float(v: Any, lo: float, hi: float, default: float = 0.0) -> float:
    try:
        n = float(v)
    except Exception:
        n = default
    return max(lo, min(hi, n))


def make_signature(payload: Dict[str, Any]) -> str:
    """轻量校验和：对规范化字段做 crc32（非密码学安全，仅防随手改）。"""
    raw = "|".join(str(payload.get(k, "")) for k in
                   ("player", "mode", "difficulty", "score", "rank_score", "kills",
                    "time_left", "duration", "ver"))
    raw += "|" + _CODE_SALT
    return f"{zlib.crc32(raw.encode('utf-8')) & 0xFFFFFFFF:08x}"


def normalize_payload(raw: Dict[str, Any], version: str = "") -> Optional[Dict[str, Any]]:
    """把游戏内结算数据规范化为可上报行；明显非法时返回 None。"""
    if not isinstance(raw, dict):
        return None
    score = _clamp_int(raw.get("score", 0), 0, MAX_SCORE, 0)
    kills = _clamp_int(raw.get("kills", 0), 0, MAX_KILLS, 0)
    if score <= 0 and kills <= 0:
        return None  # 零分零杀不上榜，避免刷屏

    mode = _norm_text(raw.get("mode", "ENDLESS"), "ENDLESS", 16).upper()
    if mode not in _VALID_MODES:
        mode = "OTHER"
    difficulty = _norm_text(raw.get("difficulty", "普通"), "普通", 16)
    if difficulty not in _VALID_DIFFS:
        # 保留原始中文难度（如“地狱”），但去掉异常长串
        difficulty = difficulty[:16] or "普通"

    payload = {
        "player": _norm_text(raw.get("player", "幸存者"), "幸存者", MAX_PLAYER_LEN),
        "mode": mode,
        "difficulty": difficulty,
        "score": score,
        "kills": kills,
        "time_left": round(_clamp_float(raw.get("time_left", 0.0), 0.0, 1e6), 2),
        "duration": _clamp_int(raw.get("duration", 0), 0, 100000, 0),
        "ver": _norm_text(raw.get("ver", version), version or "0.0.0", 24),
    }
    # 综合总分（争分夺秒榜排序用）；缺省回退为原始得分
    rank_score = _clamp_int(raw.get("rank_score", score), 0, MAX_SCORE, score)
    payload["rank_score"] = rank_score
    # 完整战绩明细（JSONB）；只接受 dict，且限制体积，避免异常大包
    detail = raw.get("detail")
    if isinstance(detail, dict):
        try:
            blob = json.dumps(detail, ensure_ascii=False, separators=(",", ":"))
            if len(blob.encode("utf-8")) <= 200_000:
                payload["detail"] = detail
        except Exception:
            pass
    payload["sig"] = make_signature(payload)
    return payload


# ---------------------------------------------------------------------------
# 成绩分享码（离线兜底）
# ---------------------------------------------------------------------------
def encode_score_code(payload: Dict[str, Any]) -> str:
    """生成形如 ZS1.xxxx.yyyy 的分享码（base64url + crc 校验）。"""
    p = normalize_payload(payload) or payload
    body = json.dumps(p, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    b64 = base64.urlsafe_b64encode(body.encode("utf-8")).decode("ascii").rstrip("=")
    chk = f"{zlib.crc32(body.encode('utf-8')) & 0xFFFFFFFF:08x}"
    return f"{CODE_PREFIX}.{b64}.{chk}"


def decode_score_code(code: str) -> Optional[Dict[str, Any]]:
    """校验并解析分享码；任何篡改/格式错误都返回 None。"""
    try:
        code = (code or "").strip().replace(" ", "")
        if not code.startswith(CODE_PREFIX + "."):
            return None
        _, b64, chk = code.split(".", 2)
        pad = "=" * (-len(b64) % 4)
        body = base64.urlsafe_b64decode(b64 + pad).decode("utf-8")
        if f"{zlib.crc32(body.encode('utf-8')) & 0xFFFFFFFF:08x}" != chk:
            return None
        data = json.loads(body)
        if not isinstance(data, dict):
            return None
        return normalize_payload(data)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# HTTP 传输（可注入，便于测试；默认走 urllib）
# ---------------------------------------------------------------------------
def _http_request(method: str, url: str, headers: Dict[str, str],
                  body: Optional[bytes] = None, timeout: float = API_TIMEOUT):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


class LeaderboardManager:
    """线程安全的排行榜客户端：后台提交 + 离线队列 + 同步查询。"""

    def __init__(self, config: Optional[Dict[str, str]] = None,
                 data_dir: Optional[str] = None,
                 transport: Optional[Callable] = None):
        self.config = config or get_config()
        self.data_dir = data_dir or _data_dir()
        self._transport = transport or _http_request
        self._lock = threading.RLock()
        self._queue_path = os.path.join(self.data_dir, "leaderboard_queue.json")
        self._queue: List[Dict[str, Any]] = self._load_queue()
        self._flushing = False

    # ---- 离线队列持久化 ----
    def _load_queue(self) -> List[Dict[str, Any]]:
        try:
            with open(self._queue_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)][-QUEUE_MAX:]
        except Exception:
            pass
        return []

    def _save_queue(self) -> None:
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            tmp = self._queue_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._queue, f, ensure_ascii=False)
            os.replace(tmp, self._queue_path)
        except Exception:
            pass

    def pending_count(self) -> int:
        with self._lock:
            return len(self._queue)

    # ---- 提交 ----
    def submit(self, raw: Dict[str, Any], version: str = "",
               background: bool = True) -> bool:
        """规范化并入队；background=True 时起守护线程立即补传。"""
        payload = normalize_payload(raw, version)
        if payload is None:
            return False
        with self._lock:
            self._queue.append(payload)
            if len(self._queue) > QUEUE_MAX:
                self._queue = self._queue[-QUEUE_MAX:]
            self._save_queue()
        if background:
            self.flush_async()
        else:
            return self.flush()
        return True

    def flush_async(self) -> None:
        if not is_configured() or self._flushing:
            return
        t = threading.Thread(target=self.flush, name="lb-flush", daemon=True)
        t.start()

    def flush(self) -> bool:
        """顺序补传队列；遇到第一个失败就停止（网络可能已断）。返回是否全部成功。"""
        if not is_configured():
            return False
        with self._lock:
            if self._flushing:
                return False
            self._flushing = True
        ok_all = True
        try:
            while True:
                with self._lock:
                    if not self._queue:
                        break
                    payload = self._queue[0]
                status, _ = self._post_score(payload)
                if status not in (200, 201, 204):
                    ok_all = False
                    break
                with self._lock:
                    if self._queue and self._queue[0] is payload:
                        self._queue.pop(0)
                    self._save_queue()
        finally:
            with self._lock:
                self._flushing = False
        return ok_all

    def _headers(self) -> Dict[str, str]:
        key = self.config.get("anon_key", "")
        return {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Prefer": "return=minimal",
        }

    def _rest_url(self, path: str) -> str:
        return self.config["url"].rstrip("/") + "/rest/v1/" + path

    def _post_score(self, payload: Dict[str, Any]):
        url = self._rest_url(TABLE)

        def _do(p: Dict[str, Any]):
            body = json.dumps(p, ensure_ascii=False).encode("utf-8")
            try:
                return self._transport("POST", url, self._headers(), body)
            except urllib.error.HTTPError as e:
                try:
                    return e.code, e.read()
                except Exception:
                    return e.code, b""
            except Exception:
                return 0, b""

        status, raw = _do(payload)
        # 后端尚未加 rank_score/detail 列时（400/422），降级为基础字段，保证分数仍能上传
        if status in (400, 422) and ("rank_score" in payload or "detail" in payload):
            minimal = {k: v for k, v in payload.items()
                       if k not in ("rank_score", "detail")}
            m_status, m_raw = _do(minimal)
            if m_status in (200, 201, 204):
                return m_status, m_raw
        return status, raw

    # ---- 查询 ----
    def fetch_top(self, mode: Optional[str] = None, difficulty: Optional[str] = None,
                  limit: int = 50, timeout: float = API_TIMEOUT) -> Optional[List[Dict[str, Any]]]:
        """同步拉取排行榜（请在工作线程调用）。失败返回 None，空榜返回 []。"""
        if not is_configured():
            return None
        # 手动拼接：保留 PostgREST 操作符里的 “eq.” 与参数分隔 “=”，只编码筛选值。
        parts = [
            "select=" + urllib.parse.quote(
                "player,mode,difficulty,score,kills,time_left,duration,ver,created_at",
                safe=","),
            "order=score.desc",
            "limit=" + str(max(1, min(200, int(limit)))),
        ]
        if mode:
            parts.append("mode=eq." + urllib.parse.quote(str(mode).upper(), safe=""))
        if difficulty:
            parts.append("difficulty=eq." + urllib.parse.quote(str(difficulty), safe=""))
        url = self._rest_url(TABLE) + "?" + "&".join(parts)
        try:
            status, raw = self._transport("GET", url, self._headers(), None, timeout)
            if status != 200:
                return None
            data = json.loads(raw.decode("utf-8", "replace"))
            return data if isinstance(data, list) else []
        except Exception:
            return None

    def fetch_rankings(self, difficulty: Optional[str] = None, limit: int = 50,
                       timeout: float = API_TIMEOUT, mode: str = "TIMED") -> Optional[List[Dict[str, Any]]]:
        """单人全球榜：按综合总分 rank_score 倒序，含 detail 明细。

        mode 支持 TIMED（争分夺秒）/ ENDLESS（无尽模式）。
        若后端尚未迁移 rank_score/detail 列（400），自动降级为按原始 score 排序、
        不返回明细，保证旧表也能打开榜单。
        """
        if not is_configured():
            return None
        mode = str(mode or "TIMED").upper()
        if mode not in _VALID_MODES:
            mode = "TIMED"

        def _query(columns: str, order: str, with_rank: bool):
            parts = [
                "select=" + urllib.parse.quote(columns, safe=","),
                "order=" + order,
                "limit=" + str(max(1, min(200, int(limit)))),
                "mode=eq." + urllib.parse.quote(mode, safe=""),
            ]
            if difficulty and difficulty != "全部":
                parts.append("difficulty=eq." + urllib.parse.quote(str(difficulty), safe=""))
            url = self._rest_url(TABLE) + "?" + "&".join(parts)
            status, raw = self._transport("GET", url, self._headers(), None, timeout)
            if status != 200:
                return None, status
            data = json.loads(raw.decode("utf-8", "replace"))
            return (data if isinstance(data, list) else []), 200

        cols_full = ("player,mode,difficulty,score,rank_score,kills,time_left,"
                     "duration,ver,detail,created_at")
        try:
            rows, status = _query(cols_full, "rank_score.desc", True)
            if rows is None and status in (400, 422):
                cols_basic = ("player,mode,difficulty,score,kills,time_left,"
                              "duration,ver,created_at")
                rows, _ = _query(cols_basic, "score.desc", False)
                if isinstance(rows, list):
                    for r in rows:
                        r.setdefault("rank_score", r.get("score", 0))
                        r.setdefault("detail", None)
            return rows if isinstance(rows, list) else None
        except Exception:
            return None


# 模块级单例（游戏内共用）
_manager: Optional[LeaderboardManager] = None
_manager_lock = threading.Lock()


def get_manager() -> LeaderboardManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = LeaderboardManager()
        return _manager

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
API_TIMEOUT = 12.0          # GET 榜单超时（移动网络到海外节点偏慢，8s 容易误判）
POST_TIMEOUT = 15.0         # POST 成绩超时（要等服务端写库）
QUEUE_MAX = 50
DEAD_MAX = 100              # 永久失败（如字段被服务端拒绝）的隔离队列上限
NET_RETRY = 2               # 网络错误 / 5xx / 429 的额外重试次数
RETRY_BACKOFF = (0.7, 1.4)  # 每次重试前等待秒数（后台线程，不卡界面）
CODE_PREFIX = "ZS1"
_CODE_SALT = "zombie_survivor_share_v1"
DEAD_QUEUE_FILE = "leaderboard_dead.json"
STATUS_FILE = "leaderboard_status.json"
LOG_FILE = "leaderboard.log"
LOG_MAX_LINES = 300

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
    # 安卓：优先用启动器分配的可写目录 filesDir/project/data（与存档同根）。
    # 旧实现只看 __file__/data，若代码在 APK 只读资产目录，队列会静默写失败，
    # 进程被杀后离线成绩丢失。
    try:
        import platform_utils  # 游戏内模块；独立测试时可能不存在
        dr = platform_utils.data_root()
        if dr and os.path.isdir(dr):
            return os.path.join(dr, "data")
    except Exception:
        pass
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
_ca_ctx_cache = None


def _ca_candidate_paths():
    """随包 CA 库的所有可能位置（安卓解压目录 / 资源目录 / 平台 data 目录）。"""
    cands = []
    try:
        import netcert
        p = netcert.ca_bundle_path()
        if p:
            cands.append(p)
    except Exception:
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    cands.append(os.path.join(here, "assets", "certs", "cacert.pem"))
    try:
        import platform_utils
        root = platform_utils.code_root()
        if root:
            cands.append(os.path.join(root, "assets", "certs", "cacert.pem"))
        dr = platform_utils.data_root()
        if dr:
            cands.append(os.path.join(dr, "assets", "certs", "cacert.pem"))
        af = platform_utils.android_files_dir()
        if af:
            cands.append(os.path.join(af, "project", "assets", "certs", "cacert.pem"))
            cands.append(os.path.join(af, "python", "certs", "cacert.pem"))
    except Exception:
        pass
    cands.append(os.path.join(os.getcwd(), "assets", "certs", "cacert.pem"))
    out = []
    for p in cands:
        try:
            if p and os.path.isfile(p) and p not in out:
                out.append(p)
        except Exception:
            continue
    return out


def _ssl_context():
    """优先用随包 CA 构建校验上下文；找不到则用系统 CA；再不行用不校验上下文。

    排行榜只上报公开匿名成绩（anon key）。部分安卓设备系统时间错误或根证书过旧
    会导致证书校验失败、成绩永远发不出去，这里在最后兜底不校验证书以保证可上榜。
    """
    global _ca_ctx_cache
    if _ca_ctx_cache is not None:
        return _ca_ctx_cache
    try:
        import netcert
        netcert.install_ca_bundle()  # 同时设置 SSL_CERT_FILE 等环境变量，惠及全局 opener
    except Exception:
        pass
    import ssl
    ctx = None
    for p in _ca_candidate_paths():
        try:
            ctx = ssl.create_default_context(cafile=p)
            break
        except Exception:
            ctx = None
    if ctx is None:
        try:
            ctx = ssl.create_default_context()
        except Exception:
            ctx = ssl._create_unverified_context()
    _ca_ctx_cache = ctx
    return ctx


def _is_cert_error(exc):
    import ssl
    if isinstance(exc, ssl.SSLError):
        return True
    return isinstance(getattr(exc, "reason", None), ssl.SSLError)


def _http_request(method: str, url: str, headers: Dict[str, str],
                  body: Optional[bytes] = None, timeout: float = API_TIMEOUT):
    import ssl

    def _open(context):
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
            return resp.status, resp.read()

    try:
        return _open(_ssl_context())
    except urllib.error.URLError as e:
        # 证书链/主机名校验失败：最后兜底不校验证书再试一次（仅公开匿名上报）
        if _is_cert_error(e):
            return _open(ssl._create_unverified_context())
        raise


def _safe_text(raw: Any, limit: int = 500) -> str:
    try:
        if isinstance(raw, bytes):
            return raw.decode("utf-8", "replace")[:limit]
        return str(raw or "")[:limit]
    except Exception:
        return ""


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
        self._dead_path = os.path.join(self.data_dir, DEAD_QUEUE_FILE)
        self._status_path = os.path.join(self.data_dir, STATUS_FILE)
        self._log_path = os.path.join(self.data_dir, LOG_FILE)
        self._queue = self._load_queue()
        self._dead = self._load_dead()
        self._flushing = False
        self._status: Dict[str, Any] = {"pending": len(self._queue),
                                        "dead": len(self._dead),
                                        "flushing": False}
        self._write_status()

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

    def _load_dead(self) -> List[Dict[str, Any]]:
        try:
            with open(self._dead_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)][-DEAD_MAX:]
        except Exception:
            pass
        return []

    def _save_dead(self) -> None:
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            tmp = self._dead_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._dead, f, ensure_ascii=False)
            os.replace(tmp, self._dead_path)
        except Exception:
            pass

    def _append_log(self, event: str, **kv: Any) -> None:
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            rec = {"t": time.time(), "event": event}
            rec.update(kv)
            with open(self._log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            try:
                with open(self._log_path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                if len(lines) > LOG_MAX_LINES:
                    with open(self._log_path, "w", encoding="utf-8") as f:
                        f.writelines(lines[-LOG_MAX_LINES:])
            except Exception:
                pass
        except Exception:
            pass

    def _write_status(self, **extra: Any) -> None:
        try:
            with self._lock:
                self._status.update({
                    "updated_at": time.time(),
                    "pending": len(self._queue),
                    "dead": len(self._dead),
                    "flushing": self._flushing,
                })
                self._status.update(extra)
                snap = dict(self._status)
            os.makedirs(self.data_dir, exist_ok=True)
            tmp = self._status_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(snap, f, ensure_ascii=False)
            os.replace(tmp, self._status_path)
        except Exception:
            pass

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._status)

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
        self._write_status(last_action="queued")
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
        """顺序补传队列。

        - 网络错误 / 5xx / 429 / 408：可重试，保留队首并结束本轮（等下次触发）。
        - 4xx 且字段降级后仍被拒：永久失败，移入死信队列，避免一条坏成绩堵住后面所有成绩。
        返回是否全部成功（死信视为已处理，不阻塞后续；留痕在 status/dead/log）。
        """
        if not is_configured():
            return False
        with self._lock:
            if self._flushing:
                return False
            self._flushing = True
            self._write_status(last_action="flushing")
        ok_all = True
        try:
            while True:
                with self._lock:
                    if not self._queue:
                        break
                    payload = self._queue[0]
                status, raw, permanent = self._post_score(payload)
                if status in (200, 201, 204):
                    with self._lock:
                        if self._queue and self._queue[0] is payload:
                            self._queue.pop(0)
                        self._save_queue()
                    self._append_log("submit_ok", http=status)
                    self._write_status(last_action="ok", last_ok_at=time.time(),
                                       last_http=status, last_error="")
                    continue
                if permanent:
                    self._move_to_dead(payload, status, raw)
                    with self._lock:
                        if self._queue and self._queue[0] is payload:
                            self._queue.pop(0)
                        self._save_queue()
                    self._append_log("submit_dead", http=status, error=_safe_text(raw))
                    self._write_status(last_action="dead", last_http=status,
                                       last_error=_safe_text(raw, 300))
                    continue
                # 可重试失败：保留队首，等下一轮（网络恢复 / 打开榜单 / 新一局开局补传）
                ok_all = False
                self._append_log("submit_retry", http=status, error=_safe_text(raw))
                self._write_status(last_action="retry", last_http=status,
                                   last_error=_safe_text(raw, 300),
                                   last_fail_at=time.time())
                break
        finally:
            with self._lock:
                self._flushing = False
                self._write_status()
        return ok_all

    def _move_to_dead(self, payload: Dict[str, Any], status: int, raw: Any) -> None:
        try:
            rec = dict(payload)
            rec["_dead_at"] = time.time()
            rec["_http"] = status
            rec["_error"] = _safe_text(raw)
            with self._lock:
                self._dead.append(rec)
                if len(self._dead) > DEAD_MAX:
                    self._dead = self._dead[-DEAD_MAX:]
                self._save_dead()
        except Exception:
            pass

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
        """上报单条成绩，返回 (http_status, raw_bytes, permanent)。

        permanent=True 表示重试也不会成功（如字段被服务端拒绝且降级后仍 4xx），
        调用方应移入死信队列，避免队头阻塞后续成绩。
        """
        url = self._rest_url(TABLE)

        def _do(p: Dict[str, Any]):
            body = json.dumps(p, ensure_ascii=False).encode("utf-8")
            try:
                return self._transport("POST", url, self._headers(), body, POST_TIMEOUT)
            except urllib.error.HTTPError as e:
                try:
                    return e.code, e.read()
                except Exception:
                    return e.code, b""
            except Exception:
                return 0, b""

        def _retryable(status: int) -> bool:
            return status == 0 or status in (408, 429) or status >= 500

        # 1) 完整 payload：对网络错误 / 5xx / 429 / 408 做有限次退避重试
        status, raw = 0, b""
        for attempt in range(NET_RETRY + 1):
            status, raw = _do(payload)
            if status in (200, 201, 204):
                return status, raw, False
            if status in (400, 422):
                break  # 字段/约束问题，交给下面的字段降级
            if _retryable(status) and attempt < NET_RETRY:
                time.sleep(RETRY_BACKOFF[min(attempt, len(RETRY_BACKOFF) - 1)])
                continue
            if 400 <= status < 500:
                return status, raw, True   # 其他 4xx（401/403/404…）永久失败
            return status, raw, False     # 重试耗尽的网络/5xx：可重试，保留队列

        # 2) 400/422：逐档剥离新版本列（rank_score/detail → sig），兼容旧表结构
        fallbacks = [
            {k: v for k, v in payload.items() if k not in ("rank_score", "detail")},
            {k: v for k, v in payload.items()
             if k not in ("rank_score", "detail", "sig")},
        ]
        last_status, last_raw = status, raw
        for minimal in fallbacks:
            if minimal == payload:
                continue
            m_status, m_raw = _do(minimal)
            last_status, last_raw = m_status, m_raw
            if m_status in (200, 201, 204):
                return m_status, m_raw, False
            if m_status in (400, 422):
                continue
            if 400 <= m_status < 500:
                return m_status, m_raw, True
            return m_status, m_raw, False  # 降级请求遇到网络/5xx：可重试
        # 所有字段方案都被 400/422 拒绝：永久失败，进死信
        return last_status, last_raw, True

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

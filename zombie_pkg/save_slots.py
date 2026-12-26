# -*- coding: utf-8 -*-
"""多模式分槽存档（v2.21.0）

以前的存档只有一份 `data/savegame.zss`：单人剧情、无尽、限时、同屏双人、网络
联机全往同一个文件里写，谁最后退出谁覆盖谁。这里改成**按模式分槽**：

    data/savegames/
        story.zsv          # 故事模式
        endless.zsv
        timed.zsv
        splitscreen.zsv    # 同屏双人（含 3/4 人）
        net.zsv            # 网络联机（房主侧）
        imported_story_1.zsv ...

文件格式：加密后的 JSON（复用游戏里那套多层 XOR/反转/base64），
里面分两半：`meta`（列表页要显示的东西）与 `state`（真正的对局状态）。

规则（产品侧约定）：
- 返回菜单 / 关闭程序时写一次；
- 该局**结束**（阵亡、失败结算）时把这一槽删掉，避免"continue 进去是尸体"；
- 列表页支持单个导出、批量导出、导入（扫描若干可写目录里的 *.zsv）。
"""
import json
import os
import shutil
import time

MODE_ORDER = ["story", "endless", "timed", "splitscreen", "net"]
MODE_LABEL = {
    "story": "故事模式",
    "endless": "无尽模式",
    "timed": "限时模式",
    "splitscreen": "同屏双人",
    "net": "网络联机",
    "legacy": "旧版存档",
}
MODE_COLOR = {
    "story": (214, 178, 88),
    "endless": (200, 70, 70),
    "timed": (86, 150, 220),
    "splitscreen": (220, 176, 96),
    "net": (72, 172, 210),
    "legacy": (150, 150, 160),
}
SAVE_EXT = ".zsv"
_FILE_MAGIC = b"ZSVP\x01"


def _encrypt(data):
    """复用游戏内多层加密；失败就明文（老包/裁剪包也能读）"""
    try:
        from .game_core import _save_encrypt
        return _FILE_MAGIC + _save_encrypt(data)
    except Exception:
        return _FILE_MAGIC + data


def _decrypt(blob):
    if blob.startswith(_FILE_MAGIC):
        blob = blob[len(_FILE_MAGIC):]
    try:
        from .game_core import _save_decrypt
        return _save_decrypt(blob)
    except Exception:
        return blob


def _fmt_duration(sec):
    try:
        sec = int(max(0, float(sec)))
    except Exception:
        sec = 0
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return "%d:%02d:%02d" % (h, m, s)
    return "%d:%02d" % (m, s)


class SaveStore(object):
    def __init__(self, root):
        self.root = root
        self.import_dirs = []      # 额外扫描目录（由 Game 注入，比如 Download）
        try:
            os.makedirs(self.root, exist_ok=True)
        except Exception:
            pass

    # ---------------- 路径 ----------------
    def path_of(self, slot_id):
        return os.path.join(self.root, str(slot_id) + SAVE_EXT)

    def exists(self, slot_id):
        return os.path.exists(self.path_of(slot_id))

    # ---------------- v2.22.0 命名多槽 ----------------
    def new_slot_id(self, mode="endless"):
        """生成一个新的槽名（同一模式/难度可以同时存在很多份）

        旧版「一模式一槽」= 一局开始就把上一局覆盖掉；现在每次「保存」
        只要选择"另存为新档"就落一个新文件，文件名带时间戳保证唯一。
        """
        base = "%s_%s" % (str(mode or "endless"), time.strftime("%Y%m%d_%H%M%S"))
        sid = base
        n = 2
        while self.exists(sid):
            sid = "%s_%d" % (base, n)
            n += 1
        return sid

    def name_of(self, meta):
        """列表页标题：玩家起的名字优先，没有就用「模式 + 时间」"""
        meta = meta or {}
        nm = str(meta.get("name") or "").strip()
        if nm:
            return nm
        mode = str(meta.get("mode") or "legacy")
        try:
            ts = float(meta.get("saved_at") or 0)
        except Exception:
            ts = 0.0
        when = time.strftime("%m-%d %H:%M", time.localtime(ts)) if ts else ""
        return ("%s %s" % (MODE_LABEL.get(mode, mode), when)).strip()

    def suggest_name(self, mode="endless", store_list=None):
        """给输入框一个默认名字：模式 + 序号（同名允许，只是默认不重复）"""
        label = MODE_LABEL.get(str(mode or "endless"), str(mode or "存档"))
        used = 0
        for it in (store_list or []):
            nm = str(it.get("name") or "")
            if nm.startswith(label):
                used += 1
        return "%s %d" % (label, used + 1)

    def export_dir(self):
        """导出落点：优先外部可访问目录（手机上文件管理器能找到）"""
        cands = []
        env = os.environ.get("ZOMBIE_SAVE_EXPORT_DIR")
        if env:
            cands.append(env)
        cands.append(os.path.join(os.path.dirname(self.root), "save_exports"))
        for base in ("/sdcard/Download/ZombieSurvivorSaves",
                     os.path.expanduser("~/Downloads/ZombieSurvivorSaves")):
            cands.append(base)
        for c in cands:
            try:
                os.makedirs(c, exist_ok=True)
                probe = os.path.join(c, ".w")
                with open(probe, "w") as f:
                    f.write("1")
                os.remove(probe)
                return c
            except Exception:
                continue
        return os.path.join(os.path.dirname(self.root), "save_exports")

    # ---------------- 读写 ----------------
    def save(self, slot_id, state, meta):
        """写一个槽；返回 (ok, path, bytes)"""
        meta = dict(meta or {})
        meta["slot_id"] = slot_id          # 文件名才是真相，meta 里的旧值一律覆盖
        payload = {"meta": meta, "state": state or {}}
        try:
            raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except Exception as e:
            return False, "", 0, "序列化失败: %s" % e
        blob = _encrypt(raw)
        path = self.path_of(slot_id)
        tmp = path + ".tmp"
        try:
            os.makedirs(self.root, exist_ok=True)
            with open(tmp, "wb") as f:
                f.write(blob)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except Exception:
                    pass
            os.replace(tmp, path)     # 原子替换：写一半断电也不会毁掉旧存档
        except Exception as e:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass
            return False, path, 0, "写入失败: %s" % e
        meta = dict(meta or {})
        meta["bytes"] = len(blob)
        meta["slot_id"] = slot_id
        meta["file"] = os.path.basename(path)
        return True, path, len(blob), ""

    def read(self, slot_id):
        path = self.path_of(slot_id)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "rb") as f:
                blob = f.read()
            data = json.loads(_decrypt(blob).decode("utf-8"))
            if not isinstance(data, dict) or "state" not in data:
                return None
            return data
        except Exception:
            return None

    def delete(self, slot_id):
        for p in (self.path_of(slot_id), self.path_of(slot_id) + ".tmp"):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass
        return not os.path.exists(self.path_of(slot_id))

    # ---------------- 列表 ----------------
    def list(self):
        """返回所有槽的 meta（按保存时间倒序），坏档也会标出来"""
        out = []
        try:
            names = sorted(os.listdir(self.root))
        except Exception:
            return out
        for name in names:
            if not name.endswith(SAVE_EXT):
                continue
            slot_id = name[:-len(SAVE_EXT)]
            path = os.path.join(self.root, name)
            item = {"slot_id": slot_id, "file": name, "ok": True}
            _fname_slot = slot_id
            try:
                item["bytes"] = os.path.getsize(path)
                item["mtime"] = os.path.getmtime(path)
            except Exception:
                item["bytes"] = 0
                item["mtime"] = 0
            data = self.read(slot_id)
            if data is None:
                item["ok"] = False
                item["mode"] = "legacy"
                item["saved_at"] = item["mtime"]
                out.append(item)
                continue
            meta = dict(data.get("meta") or {})
            item.update(meta)
            item["slot_id"] = _fname_slot   # 列表里的槽名永远来自文件名
            item.setdefault("mode", "legacy")
            item.setdefault("saved_at", item["mtime"])
            out.append(item)
        out.sort(key=lambda m: float(m.get("saved_at") or m.get("mtime") or 0), reverse=True)
        return out

    def summary_line(self, meta):
        """列表页每一行的第二行文案"""
        bits = []
        mode = meta.get("mode", "legacy")
        bits.append(MODE_LABEL.get(mode, mode))
        diff = meta.get("difficulty")
        if diff:
            bits.append(str(diff))
        chap = meta.get("progress")
        if chap:
            bits.append(str(chap))
        lv = meta.get("level")
        if lv:
            bits.append("Lv.%s" % lv)
        tm = meta.get("play_time")
        if tm is not None:
            bits.append(_fmt_duration(tm))
        elif meta.get("play_time_str"):
            bits.append(str(meta["play_time_str"]))
        return " · ".join(bits)

    def subtitle(self, meta):
        try:
            ts = float(meta.get("saved_at") or 0)
            when = time.strftime("%m-%d %H:%M", time.localtime(ts)) if ts else "时间未知"
        except Exception:
            when = "时间未知"
        return "%s · %s" % (when, self._size_str(meta.get("bytes", 0)))

    @staticmethod
    def _size_str(n):
        try:
            n = float(n)
        except Exception:
            n = 0.0
        if n >= 1048576:
            return "%.1fMB" % (n / 1048576.0)
        if n >= 1024:
            return "%.0fKB" % (n / 1024.0)
        return "%dB" % int(n)

    # ---------------- 导出 / 导入 ----------------
    def export(self, slot_ids, dest_dir=None):
        """导出若干槽，返回 (ok, 成功列表, 失败列表, 目录)"""
        dest = dest_dir or self.export_dir()
        ok, fails = [], []
        try:
            os.makedirs(dest, exist_ok=True)
        except Exception as e:
            return 0, [], [(s, "目录不可写: %s" % e) for s in slot_ids], dest
        stamp = time.strftime("%Y%m%d-%H%M")
        for sid in slot_ids:
            src = self.path_of(sid)
            if not os.path.exists(src):
                fails.append((sid, "文件不存在"))
                continue
            name = "zombie_%s_%s%s" % (sid, stamp, SAVE_EXT)
            target = os.path.join(dest, name)
            try:
                shutil.copyfile(src, target)
                ok.append(target)
            except Exception as e:
                fails.append((sid, "复制失败: %s" % e))
        return len(ok), ok, fails, dest

    def scan_importables(self):
        """扫描「导入源」：导出目录 + 存档目录 + 应用外目录，返回 [(path, slot_hint)]"""
        dirs = [self.export_dir(), self.root]
        dirs.extend(self.import_dirs or [])
        seen, found = set(), []
        for d in dirs:
            try:
                if not d or not os.path.isdir(d):
                    continue
                for name in sorted(os.listdir(d)):
                    if not name.lower().endswith(SAVE_EXT):
                        continue
                    p = os.path.join(d, name)
                    rp = os.path.realpath(p)
                    if rp in seen or os.path.realpath(self.root) == os.path.dirname(rp):
                        continue
                    seen.add(rp)
                    found.append(p)
            except Exception:
                continue
        return found

    def import_files(self, paths):
        """导入：能解出 meta/state 才落盘；同名自动加序号，绝不覆盖现有槽"""
        ok, fails = [], []
        for p in paths:
            try:
                with open(p, "rb") as f:
                    blob = f.read()
                data = json.loads(_decrypt(blob).decode("utf-8"))
                if not isinstance(data, dict) or "state" not in data:
                    fails.append((p, "不是有效的存档文件"))
                    continue
                meta = dict(data.get("meta") or {})
                mode = str(meta.get("mode") or "legacy")
                base = "imported_%s" % mode
                slot_id = base
                n = 2
                while self.exists(slot_id):
                    slot_id = "%s_%d" % (base, n)
                    n += 1
                meta["imported_from"] = os.path.basename(p)
                meta["imported_at"] = time.time()
                okw, _path, _size, err = self.save(slot_id, data.get("state") or {}, meta)
                if okw:
                    ok.append((p, slot_id))
                else:
                    fails.append((p, err or "写入失败"))
            except Exception as e:
                fails.append((p, "读取失败: %s" % e))
        return ok, fails


# ---------------- 模式判定 ----------------
def mode_key_of_game(game):
    """把一局游戏归到一个槽：剧情 / 无尽 / 限时 / 同屏双人 / 联机"""
    try:
        if getattr(game, "net_active", False) or game.is_net_host() or game.is_net_client():
            return "net"
    except Exception:
        pass
    try:
        if getattr(game, "multiplayer_mode", "") in ("same_screen",) or \
                (getattr(game, "is_multiplayer_active", lambda: False)() and
                 getattr(game, "multiplayer_mode", "") == "same_screen"):
            return "splitscreen"
    except Exception:
        pass
    gm = getattr(getattr(game, "config", None), "game_mode", None)
    name = getattr(gm, "name", str(gm or "")).upper()
    if name == "STORY":
        return "story"
    if name == "ENDLESS":
        return "endless"
    if name == "TIMED":
        return "timed"
    return "endless"

# -*- coding: utf-8 -*-
"""v2.9.45 回归：音频资产换成 CC0 实录素材后的完整性

1. 82 个音效全部存在、能加载、44.1kHz 单声道 16bit、时长在合理区间
2. 12 首配乐 + 经典备选全部可加载，race_urgency.ogg 不再缺失（0 缺失资源）
3. 音效不再是单频正弦式的"滴滴"占位（用频谱平坦度粗筛）
4. 音量分层：枪械/爆炸明显大于 UI/脚步
5. 素材来源清单存在且写明 CC0
6. 资源管理器自检：82/82、23/23、缺失 0
"""
import os, sys, wave, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V): sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
pygame.init(); pygame.display.set_mode((1280, 720))
try:
    pygame.mixer.init(44100, -16, 1, 512)
except Exception as _e:
    print("mixer init 失败", _e)

PASS = FAIL = 0
def check(ok, msg):
    global PASS, FAIL
    if ok: PASS += 1; print("  OK  ", msg)
    else: FAIL += 1; print("  FAIL", msg)

from assets import ASSET_REGISTRY, AssetManager

SOUNDS = ASSET_REGISTRY["sounds"]
MUSIC = ASSET_REGISTRY["music"]

# ======================================================================
print("[1] 82 个音效的格式与时长")
check(len(SOUNDS) == 82, f"注册表仍有 82 个音效（{len(SOUNDS)}）")
_bad_fmt, _bad_dur, _bad_load = [], [], []
_tiny = []
for key, rel in SOUNDS.items():
    p = rel
    if not os.path.exists(p):
        _bad_fmt.append((key, "缺失")); continue
    w = wave.open(p, "rb")
    ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
    dur = n / float(sr)
    w.close()
    if ch != 1 or sw != 2 or sr != 44100:
        _bad_fmt.append((key, ch, sw, sr))
    if dur < 0.04 or dur > 2.5:
        _bad_dur.append((key, round(dur, 2)))
    if dur < 0.09:
        _tiny.append((key, round(dur, 3)))
    snd = pygame.mixer.Sound(p)
    if snd.get_length() <= 0:
        _bad_load.append(key)
check(not _bad_fmt, f"全部 44.1kHz / 16bit / 单声道（异常：{_bad_fmt[:4]}）")
check(not _bad_dur, f"时长都在 0.04~2.5s（异常：{_bad_dur[:4]}）")
check(not _bad_load, f"全部能被 pygame 加载（异常：{_bad_load[:4]}）")
check(len(_tiny) <= 4, f"极短音效极少（<90ms：{_tiny}）")

# ======================================================================
print("[2] 配乐完整、不再缺文件")
check(len(MUSIC) == 23, f"音乐注册表 23 项（{len(MUSIC)}）")
_miss = [k for k, p in MUSIC.items() if not os.path.exists(p)]
check(not _miss, f"没有缺失的配乐文件（缺：{_miss}）")
check(os.path.exists("assets/music/race_urgency.ogg"), "race_urgency.ogg 已补齐（争分夺秒模式有声了）")
_sizes = {k: os.path.getsize(p) for k, p in MUSIC.items() if os.path.exists(p)}
check(min(_sizes.values()) > 200 * 1024, f"每首配乐都 >200KB（最小 {min(_sizes.values())//1024}KB）")
_i = pygame.mixer.Sound("assets/music/boss.ogg")
check(_i.get_length() > 60, f"boss.ogg 长度 {_i.get_length():.0f}s（够一整场 BOSS 战）")
_i = pygame.mixer.Sound("assets/music/suburb.ogg")
check(_i.get_length() > 120, f"suburb.ogg 长度 {_i.get_length():.0f}s（郊区长时间探索不重复）")

# ======================================================================
print("[3] 不再是正弦式的合成占位音")
import numpy as np
def bands(key):
    """三段能量占比（低频/中频/高频）。合成正弦只会挤在一个段里，
    实录素材一定跨段分布——这是"不是占位音"的客观判据。"""
    p = SOUNDS[key]
    w = wave.open(p, "rb")
    a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
    w.close()
    a = a - a.mean()
    s = np.abs(np.fft.rfft(a * np.hanning(a.size))) ** 2
    f = np.fft.rfftfreq(a.size, 1 / 44100.0)
    lo = float(s[f < 500].sum()); mid = float(s[(f >= 500) & (f < 2000)].sum())
    hi = float(s[f >= 2000].sum()); tot = lo + mid + hi + 1e-12
    peak = float(np.abs(a).max())
    return peak, lo / tot, mid / tot, hi / tot

_pk, _lo, _mid, _hi = bands("shoot_shotgun")
check(0.30 <= _mid <= 0.80 and _lo > 0.05 and _hi > 0.05,
      f"霰弹枪跨三段（低 {_lo:.2f} / 中 {_mid:.2f} / 高 {_hi:.2f}，旧版中频只有 0.05）")
_pk2, _lo2, _mid2, _hi2 = bands("shoot_pistol")
check(0.30 <= _mid2 <= 0.80, f"手枪有中频枪声主体（{_mid2:.2f}）")
_pk3, _lo3, _mid3, _hi3 = bands("ui_click")
check(_hi3 > 0.15 and _lo3 > 0.15, f"UI 点击有高频与低频瞬态（高 {_hi3:.2f} / 低 {_lo3:.2f}）")
_pk4, _lo4, _mid4, _hi4 = bands("zombie_groan")
check(_lo4 < 0.90 and _mid4 > 0.10, f"僵尸吼叫低中频共存（低 {_lo4:.2f} / 中 {_mid4:.2f}）")

# ======================================================================
print("[4] 音量分层合理")
_guns = [bands(k)[0] for k in ("shoot_pistol", "shoot_rifle", "shoot_shotgun", "shoot_sniper")]
_ui = [bands(k)[0] for k in ("ui_click", "ui_hover")]
_foot = bands("footstep")[0]
check(min(_guns) > 0.55, f"枪声峰值 ≥0.55（{min(_guns):.2f}）")
check(max(_ui) < 0.45, f"UI 峰值 <0.45（{max(_ui):.2f}）")
check(_foot < 0.35, f"脚步峰值 <0.35（{_foot:.2f}）")
check(min(_guns) > max(_ui) + 0.2, "枪声明显压过 UI（不会本末倒置）")

# ======================================================================
print("[5] 素材来源清单")
check(os.path.exists("assets/audio_credits.md"), "assets/audio_credits.md 存在")
_c = open("assets/audio_credits.md", encoding="utf-8").read()
check("CC0" in _c, "清单写明 CC0 授权")
check("kenney.nl" in _c and "OpenGameArt" in _c, "清单列出 Kenney 与 OpenGameArt 两类来源")
check("race_urgency.ogg" in _c and "boss.ogg" in _c, "清单逐首列出配乐映射")

# ======================================================================
print("[6] 资源管理器自检")
am = AssetManager(".")
am._load_all()
st = am.get_status()
check(st["sounds_loaded"] == 82 and st["sounds_total"] == 82,
      f"音效 {st['sounds_loaded']}/{st['sounds_total']}")
check(st["music_loaded"] == 23 and st["music_total"] == 23,
      f"音乐 {st['music_loaded']}/{st['music_total']}")
check(len(st["missing"]) == 0, f"缺失资源 {len(st['missing'])} 项：{st['missing'][:3]}")

# 播音不报错（dummy 声卡）
for k in ("ui_click", "shoot_pistol", "explosion", "zombie_groan"):
    try:
        am.play_sound(k)
    except Exception as e:
        check(False, f"play_sound({k}) 异常 {e}")
else:
    check(True, "代表性音效能正常播放（dummy 声卡）")

print()
print(f"===== v2.9.45 音频回归: PASS={PASS} FAIL={FAIL} =====")
sys.exit(1 if FAIL else 0)

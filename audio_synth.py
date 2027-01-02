# -*- coding: utf-8 -*-
"""v3.0.0 程序化音效 / 核弹小曲合成（纯标准库，Pydroid3 可用，无需 numpy）。

设计目标：
- 修复枪械音效“失真、没有枪声感”：提供带高频脆响 + 低频枪体 + 噪声的真实感枪声；
- 制导导弹发射/爆炸、核弹爆炸使用独立音色；
- 核弹专属循环小曲 nuke_theme.wav（首次运行生成到可写 data 目录）。

所有函数都在 mixer 初始化之后调用；任何失败都由调用方 try/except 回退到原音效。
"""
import os
import math
import random
import wave
import struct
import tempfile

SR = 44100          # 音效采样率（与 mixer 一致）
MUSIC_SR = 22050     # 小曲用单声道 22.05k，体积小、手机友好


# ---------------------------------------------------------------- 基础工具

def _clamp(v, lo=-1.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def _normalize(samples, peak=0.85):
    m = 0.0
    for v in samples:
        a = abs(v)
        if a > m:
            m = a
    if m > 1e-6:
        k = peak / m
        for i in range(len(samples)):
            samples[i] = _clamp(samples[i] * k)
    return samples


def _one_pole_lp(x, prev, alpha):
    y = prev + alpha * (x - prev)
    return y, y


def _one_pole_hp(x, prev_x, prev_y, alpha):
    # y[n] = alpha * (y[n-1] + x[n] - x[n-1])
    y = alpha * (prev_y + x - prev_x)
    return y, x, y


def _sine_phase(freq_fn, n, sr=SR, phase0=0.0):
    """freq_fn(t, i) -> 瞬时频率；积分相位避免滑音时出现相位跳变。"""
    out = [0.0] * n
    ph = phase0
    for i in range(n):
        f = freq_fn(i / sr, i)
        ph += 2.0 * math.pi * f / sr
        out[i] = math.sin(ph)
    return out


def _to_sound(samples, sr=SR):
    import pygame
    n = len(samples)
    buf = bytearray(n * 4)  # 16bit 立体声
    for i, v in enumerate(samples):
        iv = int(_clamp(v) * 32767)
        struct.pack_into("<hh", buf, i * 4, iv, iv)
    return pygame.mixer.Sound(buffer=bytes(buf))


def _add(master, start, samples, gain=1.0):
    end = min(len(master), start + len(samples))
    if start >= len(master) or end <= start:
        return
    for i in range(start, end):
        master[i] += samples[i - start] * gain


# ---------------------------------------------------------------- 枪声

_GUN_PARAMS = {
    # kind: (时长s, 低频起始Hz, 低频衰减, 噪声衰减, 脆响时长s, 低频增益, 噪声增益)
    "pistol":   (0.16, 165, 26, 30, 0.030, 0.50, 0.55),
    "rifle":    (0.20, 150, 22, 26, 0.035, 0.55, 0.60),
    "smg":      (0.11, 190, 34, 40, 0.022, 0.42, 0.50),
    "minigun":  (0.10, 210, 40, 46, 0.018, 0.38, 0.46),
    "shotgun":  (0.34, 110, 13, 15, 0.050, 0.72, 0.78),
    "sniper":   (0.38, 96, 11, 13, 0.055, 0.78, 0.82),
    "shoot":    (0.18, 155, 24, 28, 0.032, 0.52, 0.58),
}


def gunshot(kind="rifle"):
    p = _GUN_PARAMS.get(str(kind).lower(), _GUN_PARAMS["rifle"])
    dur, f0, body_decay, noise_decay, crack_dur, body_g, noise_g = p
    n = int(SR * dur)
    rng = random.Random(abs(hash(kind)) & 0xFFFF)
    out = [0.0] * n

    # 1) 高频脆响：高通白噪声 + 极快指数衰减（“啪”的瞬态）
    prev_x = 0.0
    prev_y = 0.0
    crack_n = int(SR * crack_dur)
    for i in range(crack_n):
        x = rng.uniform(-1.0, 1.0)
        y, prev_x, prev_y = _one_pole_hp(x, prev_x, prev_y, 0.82)
        e = math.exp(-i / (SR * 0.006))
        out[i] += y * e * 0.95

    # 2) 枪体低频：音高快速下坠的正弦（“咚”的箱体/后坐）
    body = _sine_phase(lambda t, i: max(42.0, f0 * math.exp(-t * 16.0) + 52.0), n)
    for i in range(n):
        t = i / SR
        out[i] += body[i] * math.exp(-t * body_decay) * body_g

    # 3) 中低频噪声枪身（低通噪声，比纯正弦更像机械/火药）
    lp = 0.0
    for i in range(n):
        x = rng.uniform(-1.0, 1.0)
        lp, _ = _one_pole_lp(x, lp, 0.22)
        t = i / SR
        out[i] += lp * math.exp(-t * noise_decay) * noise_g

    # 4) 起始极短“咔” click，强化打击点
    click_n = int(SR * 0.004)
    for i in range(click_n):
        out[i] += rng.uniform(-1, 1) * math.exp(-i / (SR * 0.0012)) * 0.5

    # 霰弹/狙击额外加一层低频轰鸣
    if kind in ("shotgun", "sniper"):
        sub = _sine_phase(lambda t, i: 58.0 * math.exp(-t * 6.0) + 34.0, n)
        for i in range(n):
            t = i / SR
            out[i] += sub[i] * math.exp(-t * 9.0) * 0.5

    _normalize(out, 0.82)
    return _to_sound(out)


# ---------------------------------------------------------------- 爆炸 / 导弹

def missile_launch():
    """制导导弹发射：喷气呼啸（噪声滤波扫频 + 上升滑音）。"""
    dur = 0.95
    n = int(SR * dur)
    rng = random.Random(20240101)
    out = [0.0] * n
    lp = 0.0
    # 滤波截止随时间升高（alpha 0.08 -> 0.5）
    for i in range(n):
        t = i / SR
        u = t / dur
        alpha = 0.08 + 0.42 * u
        x = rng.uniform(-1, 1)
        lp, _ = _one_pole_lp(x, lp, alpha)
        # 音量：快速起、尾部稍收
        env = min(1.0, u / 0.22) * (1.0 - 0.35 * max(0.0, (u - 0.7) / 0.3))
        out[i] += lp * env * 0.8
    sweep = _sine_phase(lambda t, i: 170.0 + 620.0 * (t / dur) ** 1.4, n)
    for i in range(n):
        u = i / n
        out[i] += sweep[i] * math.sin(math.pi * min(1.0, u * 1.15)) * 0.18
    _normalize(out, 0.8)
    return _to_sound(out)


def missile_boom():
    """导弹命中爆炸：中频轰鸣 + 脆响。"""
    dur = 0.85
    n = int(SR * dur)
    rng = random.Random(7788)
    out = [0.0] * n
    sub = _sine_phase(lambda t, i: 78.0 * math.exp(-t * 5.0) + 36.0, n)
    lp = 0.0
    prev_x = prev_y = 0.0
    for i in range(n):
        t = i / SR
        x = rng.uniform(-1, 1)
        lp, _ = _one_pole_lp(x, lp, 0.30)
        y, prev_x, prev_y = _one_pole_hp(x, prev_x, prev_y, 0.8)
        e = math.exp(-t * 4.2)
        out[i] += sub[i] * e * 0.62
        out[i] += lp * math.exp(-t * 6.0) * 0.55
        if t < 0.05:
            out[i] += y * math.exp(-t / 0.012) * 0.6
    _normalize(out, 0.85)
    return _to_sound(out)


def nuke_boom():
    """核弹：超长次低频轰鸣 + 持续噪声墙 + 起始爆裂，带轻度饱和失真。"""
    dur = 2.8
    n = int(SR * dur)
    rng = random.Random(999)
    out = [0.0] * n
    sub = _sine_phase(lambda t, i: 46.0 * math.exp(-t * 1.1) + 25.0, n)
    lp = 0.0
    lp2 = 0.0
    prev_x = prev_y = 0.0
    for i in range(n):
        t = i / SR
        x = rng.uniform(-1, 1)
        lp, _ = _one_pole_lp(x, lp, 0.10)
        lp2, _ = _one_pole_lp(lp, lp2, 0.35)
        y, prev_x, prev_y = _one_pole_hp(x, prev_x, prev_y, 0.85)
        # 次低频缓慢衰减，噪声墙先强后弱
        out[i] += sub[i] * math.exp(-t * 0.9) * 0.85
        out[i] += lp2 * math.exp(-t * 1.35) * 0.7
        out[i] += lp * math.exp(-t * 2.2) * 0.35
        if t < 0.08:
            out[i] += y * math.exp(-t / 0.02) * 0.8
        # 饱和：模拟大音量爆炸的失真感
        out[i] = math.tanh(out[i] * 1.6)
    _normalize(out, 0.9)
    return _to_sound(out)


# ---------------------------------------------------------------- 核弹小曲

def _tone(freq, dur, sr, kind="tri", gain=0.2, attack=0.006, release=0.06):
    n = int(dur * sr)
    out = [0.0] * n
    ph = 0.0
    a_n = max(1, int(attack * sr))
    r_n = max(1, int(release * sr))
    for i in range(n):
        ph += 2.0 * math.pi * freq / sr
        if kind == "sine":
            w = math.sin(ph)
        elif kind == "square":
            w = 1.0 if math.sin(ph) >= 0 else -1.0
            w *= 0.6
        elif kind == "saw":
            w = 2.0 * ((ph / (2 * math.pi)) % 1.0) - 1.0
            w *= 0.5
        else:  # tri
            w = 2.0 / math.pi * math.asin(math.sin(ph))
        if i < a_n:
            env = i / a_n
        elif i > n - r_n:
            env = max(0.0, (n - i) / r_n)
        else:
            env = 1.0
        out[i] = w * env * gain
    return out


def _kick(sr=22050):
    dur = 0.18
    n = int(dur * sr)
    out = [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / sr
        f = 120.0 * math.exp(-t * 22.0) + 44.0
        ph += 2 * math.pi * f / sr
        out[i] = math.sin(ph) * math.exp(-t * 16.0) * 0.55
    return out


def nuke_theme_wav(path, sr=MUSIC_SR):
    """生成约 8 秒、可循环的暗色核爆倒计时小曲（Am-F-C-G）。"""
    bpm = 120.0
    beat = 60.0 / bpm
    bars = 4
    total = bars * 4 * beat
    n = int(total * sr)
    master = [0.0] * n

    # 每小节：贝斯根音、和弦（三音）、琶音
    roots = [55.0, 43.65, 65.41, 49.0]          # A1 F1 C2 G1
    chords = [
        [220.0, 261.63, 329.63],                 # Am
        [174.61, 220.0, 261.63],                 # F
        [261.63, 329.63, 392.0],                 # C
        [196.0, 246.94, 293.66],                 # G
    ]
    arps = [
        [220.0, 261.63, 329.63, 440.0],
        [174.61, 220.0, 261.63, 349.23],
        [261.63, 329.63, 392.0, 523.25],
        [196.0, 246.94, 293.66, 392.0],
    ]

    for b in range(bars):
        bar_start = int(b * 4 * beat * sr)
        root = roots[b]
        # 贝斯：每拍一个短音
        for bt in range(4):
            start = bar_start + int(bt * beat * sr)
            _add(master, start, _tone(root, beat * 0.9, sr, "tri", 0.26, 0.004, 0.05))
        # 和弦垫：整小节，轻微失谐
        for f in chords[b]:
            _add(master, bar_start, _tone(f, 4 * beat * 0.98, sr, "saw", 0.045, 0.25, 0.3))
            _add(master, bar_start, _tone(f * 1.005, 4 * beat * 0.98, sr, "saw", 0.035, 0.25, 0.3))
        # 琶音：八分音符
        for k in range(8):
            start = bar_start + int(k * beat * 0.5 * sr)
            f = arps[b][k % 4]
            _add(master, start, _tone(f, beat * 0.46, sr, "square", 0.075, 0.004, 0.05))
        # 底鼓：每小节第 1、3 拍
        for bt in (0, 2):
            _add(master, bar_start + int(bt * beat * sr), _kick(sr), 0.9)

    # 最后一小节上升噪声 + 滑音，制造“即将核爆”的压迫感
    riser_start = int(3 * 4 * beat * sr)
    riser_n = n - riser_start
    rng = random.Random(31337)
    lp = 0.0
    for i in range(riser_n):
        u = i / max(1, riser_n)
        x = rng.uniform(-1, 1)
        lp, _ = _one_pole_lp(x, lp, 0.1 + 0.5 * u)
        master[riser_start + i] += lp * (u ** 2) * 0.22
    sweep = _sine_phase(lambda t, i: 220.0 + 880.0 * (i / max(1, riser_n)) ** 2,
                        riser_n, sr)
    for i in range(riser_n):
        u = i / riser_n
        master[riser_start + i] += sweep[i] * (u ** 2) * 0.10

    # 首尾淡入淡出，保证循环无爆音
    fade_in = int(0.03 * sr)
    fade_out = int(0.12 * sr)
    for i in range(fade_in):
        master[i] *= i / fade_in
    for i in range(fade_out):
        master[n - 1 - i] *= i / fade_out

    _normalize(master, 0.8)

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray(len(master) * 2)
        for i, v in enumerate(master):
            struct.pack_into("<h", frames, i * 2, int(_clamp(v) * 32767))
        wf.writeframes(bytes(frames))
    return path


# ---------------------------------------------------------------- 汇总

def build_sfx():
    """返回 {音效名: Sound}；单项失败不影响其它音效。"""
    out = {}
    try:
        for kind, name in (
            ("pistol", "shoot_pistol"),
            ("rifle", "shoot_rifle"),
            ("shotgun", "shoot_shotgun"),
            ("smg", "shoot_smg"),
            ("minigun", "shoot_minigun"),
            ("sniper", "shoot_sniper"),
            ("shoot", "shoot"),
        ):
            try:
                out[name] = gunshot(kind)
            except Exception:
                pass
        for name, fn in (
            ("missile_launch", missile_launch),
            ("missile_boom", missile_boom),
            ("nuke_boom", nuke_boom),
        ):
            try:
                out[name] = fn()
            except Exception:
                pass
    except Exception:
        pass
    return out


def ensure_nuke_theme_file():
    """把核弹小曲写到可写目录，返回路径；失败返回 None。"""
    candidates = []
    try:
        import config
        for attr in ("DATA_DIR", "DATA_PATH", "SAVE_DIR", "USER_DATA_DIR", "CONFIG_DIR"):
            v = getattr(config, attr, None)
            if v:
                candidates.append(str(v))
    except Exception:
        pass
    candidates += [
        os.path.join(os.getcwd(), "data"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"),
        os.path.join(tempfile.gettempdir(), "zombie_survivor_data"),
    ]
    for d in candidates:
        try:
            os.makedirs(d, exist_ok=True)
            probe = os.path.join(d, ".write_probe")
            with open(probe, "w") as f:
                f.write("ok")
            os.remove(probe)
            path = os.path.join(d, "nuke_theme.wav")
            if (not os.path.exists(path)) or os.path.getsize(path) < 1024:
                nuke_theme_wav(path)
            if os.path.exists(path) and os.path.getsize(path) > 1024:
                return path
        except Exception:
            continue
    return None

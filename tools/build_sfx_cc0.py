#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.9.45（可复现脚本，需先把 CC0 素材包解到 ZS_AUDIO_SRC 指向的目录，见 assets/audio_credits.md）
v2.9.45 音频重建：把仓库里合成的占位音效换成 CC0 实录音/实乐器素材。

素材来源（全部 CC0 / 公共领域，可商用、可修改、无需署名）：
  · Kenney 音效包（Impact / Interface / Sci-Fi / RPG / Digital Audio）— kenney.nl
  · OpenGameArt「100 CC0 SFX」「80 CC0 RPG SFX」
  · OpenGameArt「75 CC0 breaking / falling / hit SFX」
  · OpenGameArt「25 CC0 bang / firework SFX」「Sci-Fi SFX」
  · OpenGameArt「Gunshot Sounds」（cz / sks / shotty / mosin 实枪录音）
  · OpenGameArt「Zombies Sound Pack」（24 段真人僵尸配音）
  · OpenGameArt「80 CC0 creature SFX #2」（咆哮 / 攻击 / 死亡 / 脚步）
  · OpenGameArt「CC0 Deep Monster Roar」「Ice Spells」「Swishes」
  · OpenGameArt「Fire Crackling」「Time Slow」

每个音效统一裁掉首尾静音、去直流、峰值归一到目标电平、尾部加 15ms 淡出，
输出 44.1kHz / 16bit / 单声道 WAV（与游戏原有格式一致，安卓端直接可用）。
"""
import os, sys, wave, subprocess, math
import numpy as np

SR = 44100
BASE = os.environ.get("ZS_AUDIO_SRC", os.path.dirname(os.path.abspath(__file__)))
R = {
    "ken_impact": os.path.join(BASE, "ext/impact/Audio"),
    "ken_ui":     os.path.join(BASE, "ext/ui/Audio"),
    "ken_scifi":  os.path.join(BASE, "ext/scifi/Audio"),
    "ken_rpg":    os.path.join(BASE, "ext/rpg/Audio"),
    "ken_dig":    os.path.join(BASE, "ext/digital/Audio"),
    "sfx100":     os.path.join(BASE, "ext2/100-CC0-SFX_0"),
    "rpg80":      os.path.join(BASE, "ext2/80-CC0-RPG-SFX_0"),
    "bfh":        os.path.join(BASE, "ext2/sfx_breaking_and_falling"),
    "guns":       os.path.join(BASE, "ext2/guns/sounds"),
    "zomb":       os.path.join(BASE, "ext2/zombies/zombies"),
    "c2":         os.path.join(BASE, "extra/c2"),
    "ice":        os.path.join(BASE, "extra/ice"),
    "swish":      os.path.join(BASE, "extra/swish/swishes"),
    "misc":       os.path.join(BASE, "extra"),
    "bang25":     os.path.join(BASE, "ext2/25-CC0-bang-sfx"),
    "scioga":     os.path.join(BASE, "ext2/sci-fi-sfx"),
    "rel":        os.path.join(BASE, "extra/reload"),
}
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "out_sfx")

# key: (root, file, max_len, peak_db, extra_filters)
#   extra_filters 直接拼进 ffmpeg -af，用于降调/提速/滤波（不改素材本身）
M = {
 # ---------------- 枪械（实枪录音）----------------
 "shoot_pistol":   ("guns", "cz.wav",     0.42, -3.0, "highpass=80"),
 "shoot_rifle":    ("guns", "sks.wav",    0.40, -3.0, "highpass=80"),
 "shoot_shotgun":  ("guns", "shotty.wav", 0.65, -2.5, "highpass=60"),
 "shoot_sniper":   ("guns", "mosin.wav",  1.05, -2.5, "highpass=50"),
 "shoot_mg":       ("guns", "sks.wav",    0.22, -4.0, "highpass=90,asetrate=47000,aresample=44100"),
 "shoot_minigun":  ("guns", "sks.wav",    0.15, -4.5, "highpass=110,asetrate=50000,aresample=44100"),
 "shoot_rocket":   ("scioga", "rocket_01.ogg", 1.20, -4.0, "highpass=40"),
 "shoot_flame":    ("misc", "fire.ogg",   1.30, -6.0, "highpass=90,lowpass=5200"),
 "shoot_plasma":   ("ken_scifi", "laserSmall_001.ogg", 0.30, -5.0, "highpass=200"),
 "shoot_railgun":  ("ken_scifi", "laserLarge_002.ogg", 0.95, -4.0, "highpass=120"),
 "reload":         ("rel", "rifle_reload.wav", 0.75, -5.0, "highpass=120"),
 "empty_click":    ("rel", "shotgun_cock.wav", 0.30, -8.0, "highpass=200"),

 # ---------------- 技能 ----------------
 "skill_dash":     ("swish", "swish-9.wav",  0.40, -6.0, "highpass=200"),
 "skill_grenade":  ("swish", "swish-4.wav",  0.45, -6.0, "highpass=180"),
 "skill_turret":   ("sfx100", "machine_01.ogg", 0.70, -6.0, "highpass=60"),
 "skill_airstrike":("bang25", "cannon_02.ogg", 1.80, -3.0, "highpass=35"),
 "skill_bash":     ("ken_impact", "impactPunch_heavy_002.ogg", 0.35, -4.0, "highpass=60"),
 "skill_grapple":  ("rpg80", "chain_01.ogg", 0.50, -6.0, "highpass=180"),
 "skill_time_slow":("misc", "timestop.mp3", 1.30, -6.0, "lowpass=6000"),
 "skill_overload": ("ken_dig", "zap1.ogg", 0.45, -5.0, "highpass=150"),
 "skill_riot_gear":("ken_rpg", "beltHandle1.ogg", 0.45, -7.0, None),
 "skill_blink":    ("scioga", "teleport_01.ogg", 0.50, -6.0, None),
 "skill_black_hole":("scioga", "weird_01.ogg", 1.30, -7.0, "lowpass=1200,asetrate=28000,aresample=44100"),
 "skill_ice_nova": ("ice", "ice.wav", 0.90, -4.0, "highpass=200"),
 "skill_chain":    ("rpg80", "chain_02.ogg", 0.55, -6.0, "highpass=180"),
 "skill_berserk":  ("misc", "monster_roar.wav", 1.10, -4.0, "highpass=50"),
 "skill_phantom":  ("scioga", "teleport_02.ogg", 0.55, -6.0, None),
 "skill_medic":    ("ken_ui", "confirmation_002.ogg", 0.55, -6.0, None),
 "skill_shockwave":("ken_scifi", "lowFrequency_explosion_000.ogg", 0.95, -4.0, None),
 "skill_select":   ("ken_ui", "confirmation_003.ogg", 0.35, -8.0, None),

 # ---------------- 僵尸 / BOSS 人声 ----------------
 "zombie_groan":   ("zomb", "zombie-3.wav",  1.15, -6.0, "highpass=60"),
 "zombie_attack":  ("c2", "attack_01.ogg",   0.45, -5.0, None),
 "zombie_death":   ("c2", "die_01.ogg",      1.00, -5.0, None),
 "zombie_explode": ("c2", "slime_04.ogg",    0.60, -5.0, "highpass=60"),
 "boss_roar":      ("misc", "monster_roar.wav", 1.80, -3.0, "highpass=45"),
 "boss_death":     ("c2", "die_02.ogg",      1.00, -3.5, "highpass=45,asetrate=40000,aresample=44100"),
 "boss_mutant_roar":("c2", "roar_05.ogg",    1.20, -4.0, "highpass=50"),
 "boss_mutant_combo":("c2", "attack_03.ogg", 0.70, -4.0, None),
 "boss_queen_summon":("c2", "monster_19.ogg",1.40, -4.0, "highpass=50"),
 "boss_queen_tentacle":("c2", "monster_17.ogg", 0.60, -5.0, "highpass=120,asetrate=38000,aresample=44100"),
 "boss_titan_stomp":("c2", "stomp_01.ogg",   0.85, -3.0, "lowpass=2500"),
 "boss_titan_charge":("c2", "roar_04.ogg",   1.20, -4.0, "highpass=45"),
 "boss_titan_boulder":("bfh", "bfh1_rock_breaking_01.ogg", 1.00, -4.0, "highpass=50"),
 "zombie_spit":    ("c2", "slime_01.ogg",    0.55, -5.0, "highpass=100"),
 "zombie_leap":    ("swish", "swish-6.wav",  0.40, -5.0, "highpass=150"),
 "zombie_curse":   ("c2", "grunt_07.ogg",    0.80, -6.0, "highpass=60,asetrate=38000,aresample=44100"),
 "elite_heavy_attack":("ken_impact", "impactPunch_heavy_003.ogg", 0.40, -4.0, "highpass=50"),
 "elite_dash":     ("swish", "swish-7.wav",  0.35, -6.0, "highpass=200"),
 "elite_heal":     ("ken_dig", "powerUp5.ogg", 0.55, -6.0, None),
 "fear_scream":    ("c2", "human_05.ogg",    1.10, -4.0, "highpass=120"),
 "curse_whisper":  ("c2", "grunt_06.ogg",    0.90, -9.0, "highpass=200,asetrate=36000,aresample=44100"),
 "tentacle_rise":  ("c2", "monster_17.ogg",  0.70, -6.0, "highpass=100,asetrate=36000,aresample=44100"),
 "boulder_throw":  ("bfh", "bfh1_rock_falling_03.ogg", 0.55, -5.0, "highpass=120"),
 "stomp_shock":    ("c2", "stomp_01.ogg",    0.60, -3.0, "lowpass=2200,asetrate=40000,aresample=44100"),
 "acid_splash":    ("sfx100", "splash_01.ogg", 0.55, -5.0, None),

 # ---------------- 打击 / 护盾 / 钩爪 ----------------
 "hit_shield":     ("ken_scifi", "forceField_001.ogg", 0.30, -5.0, "highpass=120"),
 "shield_break":   ("ken_scifi", "forceField_004.ogg", 0.55, -4.0, "highpass=80"),
 "grapple_hit":    ("ken_impact", "impactMetal_light_001.ogg", 0.25, -6.0, "highpass=300"),
 "grapple_pull":   ("rpg80", "chain_02.ogg", 0.45, -6.0, "highpass=150"),
 "glass_break":    ("bfh", "bfh1_glass_breaking_02.ogg", 0.65, -5.0, "highpass=200"),
 "freeze_break":   ("bfh", "bfh1_glass_breaking_04.ogg", 0.70, -5.0, "highpass=300,asetrate=46500,aresample=44100"),
 "explosion":      ("bang25", "bang_05.ogg", 1.10, -2.0, "highpass=35"),
 "fire_burn":      ("misc", "fire.ogg", 1.25, -6.0, "highpass=80,lowpass=6000"),
 "electric_spark": ("ken_dig", "zap2.ogg", 0.30, -5.0, "highpass=250"),

 # ---------------- 玩家 ----------------
 "player_hurt":    ("c2", "grunt_08.ogg", 0.35, -6.0, "highpass=120"),
 "player_death":   ("c2", "die_04.ogg",   1.20, -5.0, "highpass=80"),
 "player_dash":    ("swish", "swish-7.wav", 0.35, -7.0, "highpass=250"),
 "footstep":       ("ken_impact", "footstep_concrete_001.ogg", 0.22, -13.0, "highpass=80,lowpass=5000"),

 # ---------------- 拾取 / 升级 ----------------
 "pickup_exp":     ("rpg80", "item_gem_01.ogg", 0.35, -9.0, None),
 "pickup_item":    ("rpg80", "item_misc_02.ogg", 0.30, -9.0, None),
 "level_up":       ("ken_dig", "powerUp1.ogg", 0.80, -6.0, None),
 "pickup_weapon_box":("sfx100", "wooded_box_open.ogg", 0.55, -8.0, None),
 "pickup_treasure":("rpg80", "item_coins_01.ogg", 0.50, -8.0, None),
 "pickup_skill_slot":("ken_dig", "pepSound3.ogg", 0.35, -9.0, None),
 "pickup_buff_charm":("ken_dig", "powerUp9.ogg", 0.50, -8.0, None),
 "weapon_switch":  ("ken_rpg", "metalLatch.ogg", 0.25, -9.0, "highpass=150"),

 # ---------------- 尸潮预警 ----------------
 "horde_warning":  ("sfx100", "bell_01.ogg",  1.20, -2.0, "highpass=40,lowpass=3000"),
 "horde_start":    ("c2", "roar_06.ogg",     1.30, -3.0, "highpass=45"),

 # ---------------- UI ----------------
 "ui_click":       ("ken_ui", "click_001.ogg", 0.14, -10.0, None),
 "ui_hover":       ("ken_ui", "select_007.ogg", 0.10, -14.0, None),
 "ui_back":        ("ken_ui", "back_002.ogg",  0.18, -10.0, None),
 "ui_error":       ("ken_ui", "error_004.ogg", 0.28, -8.0, None),
}


def src_path(entry):
    root, fn = R[entry[0]], entry[1]
    p = os.path.join(root, fn)
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    return p


def decode(path, filters):
    af = ["aresample=44100", "aformat=sample_fmts=flt:channel_layouts=mono"]
    if filters:
        af.insert(0, filters)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", path, "-af", ",".join(af),
           "-f", "f32le", "-acodec", "pcm_f32le", "pipe:1"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<f4").astype(np.float32)


def prep(x, max_len, peak_db):
    if x.size == 0:
        raise ValueError("empty")
    # 去直流 + 峰值搜索式裁头（保留 5ms 预处理）
    x = x - float(x.mean())
    thr = 10 ** (-52 / 20.0)
    idx = np.where(np.abs(x) > thr)[0]
    if idx.size:
        s = max(0, idx[0] - int(0.005 * SR))
        e = min(x.size, idx[-1] + int(0.012 * SR))
        x = x[s:e]
    if max_len and x.size > int(max_len * SR):
        x = x[: int(max_len * SR)]
    # 尾部 15ms 淡出、头部 5ms 淡入，消除爆点
    nf = min(x.size, int(0.015 * SR))
    if nf > 1:
        x[-nf:] *= np.linspace(1.0, 0.0, nf, dtype=np.float32)
    ni = min(x.size, int(0.005 * SR))
    if ni > 1:
        x[:ni] *= np.linspace(0.0, 1.0, ni, dtype=np.float32)
    peak = float(np.max(np.abs(x))) or 1e-9
    x *= (10 ** (peak_db / 20.0)) / peak
    return np.clip(x, -1.0, 1.0)


def write_wav(path, x):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767.0).astype("<i2").tobytes())


def main():
    os.makedirs(OUT, exist_ok=True)
    total = 0
    for key, entry in sorted(M.items()):
        p = src_path(entry)
        x = decode(p, entry[4])
        x = prep(x, entry[2], entry[3])
        out = os.path.join(OUT, key + ".wav")
        write_wav(out, x)
        total += os.path.getsize(out)
        print(f"{key:20s} <- {entry[0]}/{entry[1]:38s} {x.size / SR:5.2f}s "
              f"{os.path.getsize(out) // 1024:4d}KB")
    print(f"\n{len(M)} 个音效，共 {total / 1024 / 1024:.2f} MB -> {OUT}")


if __name__ == "__main__":
    main()

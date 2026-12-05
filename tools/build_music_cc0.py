#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.9.45（可复现脚本，需先把 CC0 素材包解到 ZS_AUDIO_SRC 指向的目录，见 assets/audio_credits.md）
v2.9.45 音乐重建：把原来的程序化 MIDI 配乐换成 CC0 公共领域成品曲。

来源（全部 CC0，可商用免署名）：
  menu      Juhani Junkala? / "Tragic ambient main menu"        (OpenGameArt)
  victory   "Triumphant"                                        (OpenGameArt)
  gameover  "Bleeding out"                                      (OpenGameArt)
  school    "PS2 horror / mystery ambient theme"                (OpenGameArt)
  street    "I swear I saw it - background track"                (OpenGameArt)
  downtown  "EmptyCity: Background Music"                       (OpenGameArt)
  suburb    Juhani Junkala - Post Apocalyptic Wastelands [Loop]  (OpenGameArt)
  nuclear   "Factory ambiance"                                  (OpenGameArt)
  boss      Juhani Junkala - Epic Boss Battle [Seamless Loop]    (OpenGameArt)
  horde     "Zombies' March / ZombiesAreComing"                 (OpenGameArt)
  tension   "Eyes in the Shadows [loop]"                        (OpenGameArt)
  race      "Chase"                                             (OpenGameArt)

统一做 EBU 响度归一到 -18 LUFS（峰值上限 -2dB），44.1kHz 立体声 OGG(q4)，
可直接被 pygame.mixer.music 循环播放；标了 loop 的曲子不切头尾，保持无缝。
"""
import os, subprocess, sys

BASE = os.environ.get("ZS_AUDIO_SRC", os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "music_src")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "out_music")

# out_name: (source, seamless_loop)
TRACKS = {
    "menu.ogg":        ("menu.ogg",     True),
    "victory.ogg":     ("victory_rpg.mp3", False),
    "gameover.ogg":    ("gameover.ogg", False),
    "school.ogg":      ("school.mp3",   True),
    "street.ogg":      ("street.ogg",   True),
    "downtown.ogg":    ("downtown.ogg", True),
    "suburb.ogg":      ("suburb.ogg",   True),
    "nuclear.ogg":     ("nuclear.ogg",  True),
    "boss.ogg":        ("boss.wav",     True),
    "horde.ogg":       ("horde.ogg",    True),
    "tension.ogg":     ("tension.flac", True),
    "race_urgency.ogg":("race.ogg",     False),
}


def build(name, src, loop):
    p = os.path.join(SRC, src)
    if not os.path.exists(p) or os.path.getsize(p) < 50000:
        print(f"  !! 缺素材 {src}，跳过 {name}")
        return False
    out = os.path.join(OUT, name)
    fade = "" if loop else ",afade=t=in:st=0:d=0.25,areverse,afade=t=in:st=0:d=0.25,areverse"
    af = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,"
          "loudnorm=I=-18:TP=-2:LRA=11" + fade)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", p, "-af", af,
           "-c:a", "libvorbis", "-q:a", "4", "-ar", "44100", "-ac", "2", out]
    subprocess.run(cmd, check=True)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip()
    print(f"  {name:18s} <- {src:14s} {float(dur)/60:5.2f}min "
          f"{os.path.getsize(out)//1024:5d}KB loop={loop}")
    return True


def main():
    os.makedirs(OUT, exist_ok=True)
    ok = 0
    for name, (src, loop) in TRACKS.items():
        if build(name, src, loop):
            ok += 1
    print(f"\n{ok}/{len(TRACKS)} 首 -> {OUT}")


if __name__ == "__main__":
    main()

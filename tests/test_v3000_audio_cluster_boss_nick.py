#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.0.0 第一轮：程序化音频、自适应音乐导演、集束炸弹削弱、
Boss 单一中央血条、昵称输入失焦。纯逻辑/源码契约，不初始化完整 Game。"""
import os, sys, inspect, wave, tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame
pygame.mixer.init(44100, -16, 2, 1024)
pygame.mixer.set_num_channels(32)

import audio_synth
import assets
from renderer_pkg.draw_play import PlayMixin
from renderer_pkg.draw_ui import UiMixin

ok = 0
def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name
    ok += 1

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def _read(rel):
    with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as f:
        return f.read()

# ============ 1. 音频素材：真实 CC0 优先，合成仅作缺失兜底 ============
sfx = audio_synth.build_sfx()
for n in ("shoot_pistol", "shoot_rifle", "shoot_shotgun", "shoot_smg",
          "shoot_minigun", "missile_launch", "missile_boom", "nuke_boom"):
    check(f"合成兜底音效可用 {n}", n in sfx and sfx[n].get_length() > 0.05)

# 合成音不能削波：峰值 <= 32767，且有足够响度
import array as _array
for n in ("shoot_rifle", "shoot_shotgun", "nuke_boom"):
    raw = sfx[n].get_raw()
    samples = _array.array("h")
    samples.frombytes(raw)
    peak = max(abs(v) for v in samples)
    check(f"合成兜底 {n} 峰值不削波且响度充足 ({peak})", 8000 < peak <= 32767)

# 真实 CC0 录音 / 派生件：注册表路径存在、可加载、非静音
reg_sounds = assets.ASSET_REGISTRY["sounds"]
for n in ("shoot_rifle", "shoot_smg", "shoot_shotgun", "shoot_rocket", "skill_airstrike",
          "missile_launch", "missile_boom", "nuke_boom", "explosion_small"):
    rel = reg_sounds[n]
    p = os.path.join(ROOT, rel.replace("/", os.sep))
    check(f"真实音频文件存在 {n} -> {rel}", os.path.exists(p))
    snd = pygame.mixer.Sound(p)
    check(f"真实音频可加载且非空 {n} ({snd.get_length():.2f}s)", snd.get_length() > 0.1)

# 关键回归：真实步枪录音 0.40s，明显长于合成短枪声，证明没被合成覆盖
_real_rifle = pygame.mixer.Sound(
    os.path.join(ROOT, reg_sounds["shoot_rifle"].replace("/", os.sep)))
check("步枪使用真实录音（>0.30s，未被短合成音覆盖）", _real_rifle.get_length() > 0.30)
_real_nuke = pygame.mixer.Sound(
    os.path.join(ROOT, reg_sounds["nuke_boom"].replace("/", os.sep)))
check("核弹音为约 5.5s 的爆炸+远处闷爆长尾", 3.5 <= _real_nuke.get_length() <= 6.5)

# v3.0.0 第六轮新下载的 CC0 成品音乐：注册、存在、可加载、时长合理
reg_music = assets.ASSET_REGISTRY["music"]
for _mk, _minsec in (("battle_a", 60), ("ambient_dark", 60), ("ambient_dark2", 60)):
    check(f"新音乐已注册 {_mk}", _mk in reg_music)
    _mp = os.path.join(ROOT, reg_music[_mk].replace("/", os.sep))
    check(f"新音乐文件存在 {_mk}", os.path.exists(_mp))
    _ms = pygame.mixer.Sound(_mp)
    check(f"新音乐可加载且时长 >= {_minsec}s {_mk} ({_ms.get_length():.1f}s)",
          _ms.get_length() >= _minsec)

# 源码契约：合成音只在真实素材缺失时补位；核弹曲不再用程序化 wav 覆盖
assets_src = _read("assets.py")
check("合成音仅在真实素材缺失时补位（不覆盖枪声）",
      "if name not in self.sounds:" in assets_src and
      "for name, snd in audio_synth.build_sfx().items():" in assets_src)
check("核弹曲不再由程序化 wav 覆盖真实 nuclear.ogg",
      "ensure_nuke_theme_file" not in assets_src)

# 历史遗留逻辑名别名回退：原本静默的近战/受伤/拾取等动作改播真实素材
check("音效别名表覆盖 >=30 个历史键", len(assets.AssetManager._SOUND_ALIAS) >= 30)
check("dog_bark 已注册", "dog_bark" in reg_sounds)
_am3 = assets.AssetManager.__new__(assets.AssetManager)
_am3._sound_enabled = True
_am3._volume_sound = 0.7
_am3._last_play = {}
_am3.sounds = {
    "skill_bash": pygame.mixer.Sound(
        os.path.join(ROOT, reg_sounds["skill_bash"].replace("/", os.sep))),
}
_played_ch = []
class _FakeCh:
    def set_volume(self, v): pass
    def play(self, s): _played_ch.append(s)
_orig_find = pygame.mixer.find_channel
pygame.mixer.find_channel = lambda force=False: _FakeCh()
try:
    _am3.play_sound("melee_swing")  # 别名 -> skill_dash，但目标尚未加载：安全静默
    check("别名目标缺失时安全跳过", _played_ch == [])
    _am3.sounds["skill_dash"] = pygame.mixer.Sound(
        os.path.join(ROOT, reg_sounds["skill_dash"].replace("/", os.sep)))
    _am3.play_sound("melee_swing")
    check("历史键 melee_swing 经别名播放真实 skill_dash", len(_played_ch) == 1)
    _am3.play_sound("hurt")  # -> player_hurt（未加载）不报错
finally:
    pygame.mixer.find_channel = _orig_find

# ============ 2. 音乐导演（真实 CC0 曲目差异化映射 + JSON + drop-in）============
am = assets.AssetManager.__new__(assets.AssetManager)
am._music_enabled = True
am._music_choice_cache = {}
am.base_path = ROOT
am.music = {"boss": "boss.ogg", "boss_classic": "boss_theme.ogg",
            "horde": "horde.ogg", "horde_classic": "horde_theme.ogg",
            "tension": "tension.ogg", "race": "race.ogg", "nuclear": "nuclear.ogg",
            "gameplay": "gameplay.ogg", "nuke_theme": "nuclear.ogg",
            "battle_a": "battle_theme_a.ogg", "ambient_dark": "ambient_dark.ogg",
            "ambient_dark2": "ambient_dark2.ogg"}
am._current_music = None
played = []
def _fake_play(name, loops=-1, fade_ms=1000):
    played.append(name)
am.play_music = _fake_play

class _B:
    def __init__(self, nm): self.name = nm

check("A-150 映射 boss_classic", am.boss_theme_name(_B("A-150 猎钩")) == "boss_classic")
check("女王映射 horde（尸潮曲）", am.boss_theme_name(_B("虫族女王")) == "horde")
check("泰坦映射 horde_classic", am.boss_theme_name(_B("泰坦 TITAN")) == "horde_classic")
check("伪神映射 nuclear", am.boss_theme_name(_B("伪神使徒")) == "nuclear")
_unk = am.boss_theme_name(_B("神秘怪"))
check("未知 Boss 从 default_pool 选曲（boss/battle_a）", _unk in ("boss", "battle_a"))
check("同一 Boss 选曲稳定（不每帧跳曲）",
      am.boss_theme_name(_B("神秘怪")) == _unk)
check("None Boss 回退 default（池首）", am.boss_theme_name(None) == "boss")
check("boss_themes.json 关键字已加载",
      getattr(am, "_boss_keyword_map", None) is not None and len(am._boss_keyword_map) >= 15)
check("default_pool 已加载且含新战斗曲 battle_a",
      isinstance(getattr(am, "_boss_default_pool", None), list)
      and "battle_a" in am._boss_default_pool)

# 列表型关键字（恐怖原型 tension/ambient 池）：返回值合法且对同一 Boss 稳定
_mut = am.boss_theme_name(_B("变异母体"))
check("变异 Boss 从 tension/ambient_dark 池选曲",
      _mut in ("tension", "ambient_dark"))
check("变异 Boss 选曲稳定", am.boss_theme_name(_B("变异母体")) == _mut)
_mimic = am.boss_theme_name(_B("模仿者"))
check("模仿 Boss 从 tension/ambient_dark2 池选曲",
      _mimic in ("tension", "ambient_dark2"))

# JSON 里所有曲目逻辑名（含列表/池）都在资源注册表中，防止拼写错误导致静默回退
import json as _json
with open(os.path.join(ROOT, "assets", "music", "boss_themes.json"), "r", encoding="utf-8") as _f:
    _bj = _json.load(_f)
_all_theme_refs = {_bj.get("default")} | set(_bj.get("default_pool") or [])
for _k, _v in _bj.get("keywords", []):
    if isinstance(_v, list):
        _all_theme_refs.update(_v)
    else:
        _all_theme_refs.add(_v)
_missing = [x for x in _all_theme_refs if x and x not in reg_music]
check(f"boss_themes.json 引用的曲目全部已注册（缺失：{_missing}）", not _missing)

# 曲池选择器：列表按 seed 取模（同 seed 稳定），字符串原样返回
check("_pick_theme 列表按 seed 取模且稳定",
      assets.AssetManager._pick_theme(["a", "b", "c"], 0) == "a"
      and assets.AssetManager._pick_theme(["a", "b", "c"], 3) == "a"
      and assets.AssetManager._pick_theme(["a", "b", "c"], 1) == "b"
      and assets.AssetManager._pick_theme("x", 99) == "x")
# 多个不同未知 Boss 都必须落在合法池内（不报错、不返回未注册键）
for _i in range(12):
    check(f"未知 Boss {_i} 选曲合法",
          am.boss_theme_name(_B(f"无名精英{_i}号")) in ("boss", "battle_a"))

# drop-in：assets/music/boss_<id>.ogg 最高优先（模拟扫描进 music 表）
am.music["boss_queen"] = "boss_queen.ogg"
check("drop-in boss_<id>.ogg 优先于关键字", am.boss_theme_name(_B("queen")) == "boss_queen")
del am.music["boss_queen"]

# 专属曲文件缺失时解析到通用 boss
check("缺失 boss_a150 回退 boss", am._resolve_music_name("boss_a150") == "boss")
check("核弹曲 nuke_theme 解析到 nuclear.ogg", am._resolve_music_name("nuke_theme") == "nuke_theme")

played.clear()
am.direct_music("scene", map_name="race")
check("场景优先级最低", played[-1] == "race")
am.direct_music("horde")
check("尸潮覆盖场景", played[-1] == "horde")
am.direct_music("boss", boss=_B("A-150"))
check("Boss 覆盖尸潮", played[-1] == "boss_classic")
am.direct_music("nuke", nuke=True, boss=_B("A-150"))
check("核弹最高优先级覆盖 Boss", played[-1] == "nuke_theme")
am.direct_music("scene", map_name="race")
check("核弹结束后恢复场景曲", played[-1] == "race")

# ============ 3. 枪声限流（同一帧多次触发只放一个通道）============
am2 = assets.AssetManager.__new__(assets.AssetManager)
am2._sound_enabled = True
am2._volume_sound = 0.7
am2._last_play = {}
am2.sounds = {"shoot_rifle": sfx["shoot_rifle"]}
_calls = {"n": 0}
_orig_find = pygame.mixer.find_channel
def _count_find(*a, **k):
    _calls["n"] += 1
    return _orig_find(*a, **k)
pygame.mixer.find_channel = _count_find
try:
    am2.play_sound("shoot_rifle")
    am2.play_sound("shoot_rifle")  # 45ms 内第二次应被限流
    am2.play_sound("shoot_rifle")
finally:
    pygame.mixer.find_channel = _orig_find
check("高速枪声被限流（3 次触发仅 1 次分配通道）", _calls["n"] == 1)

# ============ 4. 集束炸弹削弱契约 ============
fx_src = _read(os.path.join("zombie_pkg", "mix_effects.py"))
check("集束子炸弹伤害系数 0.5", "damage_mult=0.5" in fx_src)
check("集束子炸弹半径收窄 170", "impact_r=170" in fx_src)
check("伤害系数确实作用于 base_damage",
      "base_damage * float(damage_mult)" in fx_src)
check("子炸弹使用独立小音效（不刷导弹轰鸣）", 'sfx="explosion_small"' in fx_src)

# ============ 5. Boss 仅保留中央血条 ============
pressure_src = inspect.getsource(PlayMixin._draw_pressure_fx)
check("已删除【BOSS 来袭】出场横幅", "BOSS 来袭" not in pressure_src)
check("已删除出场横幅计时状态读取", "_boss_intro_until" not in pressure_src)
check("已删除 Boss 红色暗角叠加", "0.55 * bpressure" not in pressure_src
      and "boss_pressure(" not in pressure_src)
check("保留居中血条（y=104 设计坐标，避开计时器）", "rect.y + int(104 * scale)" in pressure_src)
check("保留倒计时压迫感", "timer_urgency" in pressure_src)

# ============ 6. 昵称框失焦/聚焦 ============
nick_src = inspect.getsource(UiMixin._draw_nickname_modal)
check("点击外部区域失焦", '"nick_outside"' in nick_src and "nickname_focus = False" in nick_src)
check("失焦时收起系统输入法", "stop_text_input()" in nick_src)
check("空昵称显示占位提示", "点击输入昵称" in nick_src)
check("随机昵称后保持聚焦", "g._randomize_nickname()" in nick_src and
      "nickname_focus = True" in nick_src)
input_src = _read(os.path.join("zombie_pkg", "mix_input.py"))
check("失焦时禁止退格改草稿",
      "if getattr(self, \"nickname_focus\", True):" in input_src)

# ============ 7. 自适应音乐已接入主循环 ============
playing_src = _read(os.path.join("zombie_pkg", "mix_playing.py"))
check("主循环接入核弹/Boss/尸潮/场景导演",
      'direct_music("nuke", nuke=True)' in playing_src and
      'direct_music("boss", boss=_boss)' in playing_src and
      'direct_music("horde")' in playing_src and
      'direct_music("scene"' in playing_src)

print(f"\n结果：通过 {ok} 项，失败 0 项")

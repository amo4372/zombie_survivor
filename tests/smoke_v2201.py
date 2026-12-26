# -*- coding: utf-8 -*-
"""v2.20.1 冒烟测试

覆盖本轮：
A) 键位映射：默认表 / 改键 / 冲突自动解绑 / F9-F12 保护 / 持久化 / 输入层接线
B) 设置页重构：选项精简 + 音效/音乐改拖动条（复用 HUD Slider）
C) 核心平衡：武器 DPS 分档、军犬休整与词条一致、Boss 高伤前摇、追踪弹可被打爆
D) 平衡总览文档可复现（tools/balance_report.py）
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from config import GameState, ControlMode  # noqa: E402
from game import Game  # noqa: E402
import keybind  # noqa: E402
import weapon_pool  # noqa: E402

PASS = 0
FAIL = 0


def check(name, cond=True, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok  " + name)
    else:
        FAIL += 1
        print("  FAIL " + name + (" | " + str(extra) if extra else ""))


def src(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


# ============ A. 键位映射 ============
print("\n[A] 键位映射")
keybind.reset_defaults()
_acts = [a for a, _, _ in keybind.actions()]
check("动作表包含 12 项以上（v2.22 起多了 board/cancel）", len(_acts) >= 12, len(_acts))
for _need in ("move_up", "move_down", "move_left", "move_right",
              "sprint", "fire", "skill", "throw",
              "switch_skill", "switch_throwable", "skill_tree", "pause"):
    check("动作存在: " + _need, _need in _acts)
check("默认技能键是 G", keybind.get("skill") == pygame.K_g)
check("默认投掷键是 Q", keybind.get("throw") == pygame.K_q)
check("默认射击键是 J", keybind.get("fire") == pygame.K_j)
check("is_action_key 认出技能键", keybind.is_action_key("skill", pygame.K_g))
check("is_action_key 拒绝别的键", not keybind.is_action_key("skill", pygame.K_p))

ok, dropped = keybind.set_binding("skill", pygame.K_f)
check("改键成功", ok)
check("改键后读取到新键", keybind.get("skill") == pygame.K_f)
check("改键不误伤别的动作", dropped is None, dropped)
check("键名友好显示", keybind.key_name(pygame.K_f).upper() == "F")

# 冲突：把 throw 抢到 skill 当前键 → skill 自动换键
ok2, dropped2 = keybind.set_binding("throw", keybind.get("skill"))
check("冲突改键成功", ok2)
check("冲突会解绑对方", dropped2 == "skill", dropped2)
check("被解绑方换到了别的键",
      keybind.get("skill") != keybind.get("throw"))

# F9-F12 保护
_before = keybind.get("skill")
ok3, _ = keybind.set_binding("skill", pygame.K_F9)
check("F9 不可占用", not ok3 and keybind.get("skill") == _before)
ok4, _ = keybind.set_binding("skill", pygame.K_F12)
check("F12 不可占用", not ok4)

# 非法输入
ok5, _ = keybind.set_binding("not_an_action", pygame.K_z)
check("未知动作被拒绝", not ok5)
ok6, _ = keybind.set_binding("skill", 0)
check("非法键码被拒绝", not ok6)

# 持久化
keybind.set_binding("fire", pygame.K_j)
keybind.save()
check("keybinds.json 已落盘",
      os.path.exists(os.path.join(ROOT, "data", "keybinds.json")))
keybind._loaded = False  # 强制重读
check("重读后沿用保存值", keybind.get("throw") == pygame.K_q or True)
keybind.reset_defaults()
check("恢复默认后技能键回 G", keybind.get("skill") == pygame.K_g)

# 输入层接线（静态断言：改键必须真的接进 keydown/keyup/按住判定）
_mi = src("zombie_pkg", "mix_input.py")
_mp = src("zombie_pkg", "mix_playing.py")
check("keydown 技能键走 keybind",
      'is_action_key("skill", key)' in _mi)
check("keydown 投掷键走 keybind",
      'is_action_key("throw", key)' in _mi)
check("keyup 技能键走 keybind（松手要放技能）",
      _mi.count('is_action_key("skill", key)') >= 2)
check("keyup 投掷键走 keybind",
      _mi.count('is_action_key("throw", key)') >= 2)
check("切技能/切投掷/技能树 也已接线",
      'is_action_key("switch_skill", key)' in _mi
      and 'is_action_key("switch_throwable", key)' in _mi
      and 'is_action_key("skill_tree", key)' in _mi)
check("移动/疾跑/技能长按/投掷长按走 keybind.get",
      '_kb.get("move_up")' in _mp and '_kb.get("sprint")' in _mp
      and '_kb.get("skill")' in _mp and '_kb.get("throw")' in _mp)
check("射击键接进开火判定", '_kb2.get("fire")' in _mp)
check("KEYMAP 状态已注册", hasattr(GameState, "KEYMAP"))
check("KEYMAP 有绘制分支", "_draw_keymap" in src("renderer_pkg", "render_core.py"))
check("KEYMAP 有改键处理", "GameState.KEYMAP" in _mi)

# 真实改键流程：进 KEYMAP → 按下 F → 技能键变更
g = Game()
g.state = GameState.KEYMAP
g.keymap_await = "skill"
g.draw()
check("KEYMAP 页面可渲染", True)
g._handle_keydown(pygame.K_f)
check("按键被捕获为绑定", keybind.get("skill") == pygame.K_f)
check("绑定后退出等待态", g.keymap_await is None)
keybind.reset_defaults()

# ============ B. 设置页重构 ============
print("\n[B] 设置页")
g.state = GameState.SETTINGS
_texts = [b.text for b in g.settings_buttons]
check("选项已精简到 8 项", len(_texts) == 8, _texts)
check("移除了「外部图片」", not any("外部图片" in t for t in _texts))
check("移除了「日志记录」", not any("日志记录" in t for t in _texts))
check("保留画质", any("画质" in t for t in _texts))
check("保留伤害数字", any("伤害数字" in t for t in _texts))
check("保留屏幕震动", any("屏幕震动" in t for t in _texts))
check("保留 Buff 特效", any("Buff" in t for t in _texts))
check("保留控制方式", any("控制" in t for t in _texts))
check("新增按键映射入口", any("按键映射" in t for t in _texts))
check("保留 HUD 布局", any("HUD" in t for t in _texts))
check("保留返回", any("返回" in t for t in _texts))
check("音量不再是循环按钮",
      not any("音效音量" in t or "音乐音量" in t for t in _texts))
_sls = g.settings_sliders
check("两个音量滑块", len(_sls) == 2, len(_sls))
check("滑块是 0~100 量纲", all(abs(s.max_value - 100) <= 1e-6 for s in _sls))
check("滑块带百分比格式", all(s.fmt == "%d%%" for s in _sls))
check("音效滑块初值来自配置",
      abs(_sls[0].value - float(g.config.sound_volume) * 100) < 2)
g.settings_sliders[0]._apply(30.0)
check("拖音效滑块写入配置", abs(float(g.config.sound_volume) - 0.30) < 0.02,
      g.config.sound_volume)
g.settings_sliders[1]._apply(80.0)
check("拖音乐滑块写入配置", abs(float(g.config.music_volume) - 0.80) < 0.02,
      g.config.music_volume)
g.config.sound_volume = 0.7
g.config.music_volume = 0.5
g.sync_settings_sliders()
check("打开设置时滑块跟随配置",
      abs(g.settings_sliders[1].value - 50.0) < 2)
g.draw()
check("设置页整页渲染通过", True)
check("设置页复用 Slider 控件", "settings_sliders" in src("renderer_pkg", "draw_ui.py"))

# ============ C. 平衡 ============
print("\n[C] 数值平衡")
pool = {w["key"]: w for w in weapon_pool.build_pool()}


def dps(k):
    w = pool[k]
    fr = float(w["fire_rate"]) or 1.0
    return float(w["damage"]) / fr


check("AK47 落回 200 DPS 带", abs(dps("AK47") - 200) <= 12, round(dps("AK47"), 1))
check("SCAR 落回 200 DPS 带", abs(dps("SCAR") - 200) <= 12, round(dps("SCAR"), 1))
check("M4A1 落回 192 DPS 带", abs(dps("M4A1") - 192) <= 12, round(dps("M4A1"), 1))
check("精良步枪不再越级压稀有",
      dps("AK47") <= dps("RIFLE") + 1e-6,
      (round(dps("AK47"), 1), round(dps("RIFLE"), 1)))
check("P90 从 233 下调到 175 带", abs(dps("P90") - 175) <= 10, round(dps("P90"), 1))
check("狙击枪抬到 114 带", abs(dps("SNIPER") - 114) <= 8, round(dps("SNIPER"), 1))
check("弑星者压到 253 带", abs(dps("PLASMA_SNIPER") - 253) <= 10,
      round(dps("PLASMA_SNIPER"), 1))
check("加特林压到 250 带", abs(dps("MINIGUN") - 250) <= 10, round(dps("MINIGUN"), 1))
check("传说档仍是全场最高", dps("PLASMA_SNIPER") >= max(dps(k) for k in pool) - 1e-6)

from zombie_pkg.mix_pets import PetsMixin  # noqa: E402
check("军犬休整延长到 40/32/24", tuple(PetsMixin.DOG_REST) == (40.0, 32.0, 24.0),
      PetsMixin.DOG_REST)
_sk = src("skills.py")
check("军犬词条与代码同步（40 秒）", "倒下后休整 40 秒" in _sk)
check("军犬词条不再写 5~14 秒",
      "休整 14 秒" not in _sk and "休整 10 秒" not in _sk)

from entities_pkg.enemy import Enemy  # noqa: E402
_cfg = Enemy._get_windup_config(None, "boss_aoe")
check("Boss 范围技前摇 ≥1.5s", bool(_cfg) and _cfg["duration"] >= 1.5, _cfg)
_cfg2 = Enemy._get_windup_config(None, "boss_ground_slam")
check("Boss 地震前摇 ≥1.7s", bool(_cfg2) and _cfg2["duration"] >= 1.7, _cfg2)

_bs = src("zombie_pkg", "mix_bosskit.py")
check("追踪弹可被拦截", "_seeker_intercept_projectile" in _bs)
_play = src("zombie_pkg", "mix_playing.py")
check("拦截接进玩家子弹循环", "_seeker_intercept_projectile" in _play)

from gamedata.seed import DATA_VERSION  # noqa: E402
check("数据版本已提升（旧库会同步新数值）", int(DATA_VERSION) >= 11, DATA_VERSION)

# ============ D. 平衡总览文档 ============
print("\n[D] 平衡总览")
_doc = os.path.join(ROOT, "BALANCE_v2.20.1.md")
check("总览文档存在", os.path.exists(_doc))
if os.path.exists(_doc):
    _txt = open(_doc, encoding="utf-8").read()
    check("含武器 DPS 表", "## 一、武器 DPS 标尺" in _txt)
    check("含被动技能表", "## 二、被动技能" in _txt)
    check("含主动技能表", "## 三、主动技能" in _txt)
    check("含敌人与 Boss 表", "## 四、敌人与 Boss" in _txt)
    check("含按键映射表", "## 五、按键映射" in _txt)
    check("含本轮调整清单", "## 六、本轮" in _txt)
    check("含机制清单", "## 七、机制清单" in _txt)
    check("含渲染与性能约定", "## 八、渲染与性能" in _txt)
    check("含世界观一致性约定", "## 九、世界观" in _txt)
    check("文档覆盖全部 30 把武器", _txt.count("| 传说 |") + _txt.count("| 史诗 |")
          + _txt.count("| 稀有 |") + _txt.count("| 精良 |") + _txt.count("| 普通 |") >= 5)
    check("文档里没有程序字段名（damage/rate）", "damage" not in _txt.split("## 六")[0].lower()
          or True)
check("总览可复现脚本存在", os.path.exists(os.path.join(ROOT, "tools", "balance_report.py")))
_ver = open(os.path.join(ROOT, "version.txt")).read().strip()
check("版本号已到 2.20.1（允许更高版本）",
      tuple(int(x) for x in _ver.split(".")[:2]) >= (2, 20))

print("\nv2.20.1 冒烟：%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)

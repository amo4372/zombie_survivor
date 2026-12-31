# -*- coding: utf-8 -*-
"""v2.22.8 冒烟测试（顺序脚本，非 pytest）

覆盖 v2.22.8 发布内容：
  1. 发布包漏打包检测：根目录运行期 .py 必须被 collect_files 收录 + 全部可编译，
     核心包链路可导入（防 v2.22.1 surf_cache 式 ModuleNotFoundError）。
  2. 连锁闪电改为被动：is_active=False / 无主动冷却 / 命名带「被动」。
  3. 伪神使徒技能封印分档（4 使徒，每沉睡 1 个解锁 1/4，P1-P4 同口径）。
  4. 使徒复活基数 90s 与难度系数。
  5. 使徒沉睡反噬伪神 8% 最大生命 + 沉睡/复苏成就。
  6. 连锁被动 BFS：首跳比例、每跳衰减、半径、节流、重入守卫、只链僵尸。
  7. 模仿者 Boss 完全移除（无方法/无模块/刷怪与开发者面板无入口，枚举仅休眠兼容）。
  8. 近战特效精简（每刀单段、无飞行剑气）。
  9. 图鉴与成就文案同步。
 10. 更新器资产选择：优先 *_update.zip，排除 Windows 绿色版/源码/APK/EXE，
     修复 GitHub 资产字典序导致“取第一个 zip”误下完整包的问题。

跑法（无头，默认不实例化 Game，秒级）：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2228.py
需要完整 Game 集成（初始化可能 10-20 分钟）：
    ZOMBIE_RUN_GAME=1 SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2228.py
"""
import os
import sys
import py_compile
import tempfile

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(_here)
sys.path.insert(0, _root)
os.chdir(_root)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ZOMBIE_SKIP_UPDATE_CHECK", "1")

PASS = 0
FAIL = 0
FAILS = []


def chk(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  [OK] %s" % name)
    else:
        FAIL += 1
        FAILS.append(name)
        print("  [FAIL] %s %s" % (name, extra))


def sec(t):
    print("\n== %s ==" % t)


# ============================================================ 1. 打包/导入
sec("1. 漏打包检测 + 核心包导入")
import build_release as br  # noqa: E402

_files = br.collect_files()
_arc = {os.path.normpath(a).replace("\\", "/") for _p, a in _files}

# 1a. 根目录每个运行期 .py（与 build_release 同一套自动收录规则）都必须在收集清单
_root_py = []
for _fn in sorted(os.listdir(_root)):
    if not _fn.endswith(".py"):
        continue
    if _fn.startswith(br._ROOT_DEV_PREFIX) or _fn in br._ROOT_DEV_FILES:
        continue
    _root_py.append(_fn)
_missing = [f for f in _root_py if f not in _arc]
chk("根目录运行期 .py 全部进入收集清单（%d 个）" % len(_root_py), not _missing,
    "缺失: %s" % _missing)

# 1b. 收集到的所有 .py 可编译（语法层，杜绝发版带语法错误；不落 pyc）
_bad_syntax = []
for _p, _a in _files:
    if _a.endswith(".py"):
        try:
            with open(_p, "r", encoding="utf-8") as _f:
                compile(_f.read(), _p, "exec")
        except Exception as e:  # noqa: BLE001
            _bad_syntax.append((_a, repr(e)))
chk("收集清单内全部 .py 可编译（%d 个）" % sum(1 for _, a in _files if a.endswith(".py")),
    not _bad_syntax, str(_bad_syntax[:3]))

# 1c. 核心包导入链路（main 会拉起绝大部分运行时模块）
try:
    import main  # noqa: F401
    chk("import main 成功", True)
except Exception as e:  # noqa: BLE001
    chk("import main 成功", False, repr(e))

for _pkg in ("zombie_pkg", "renderer_pkg", "combat_pkg", "entities_pkg",
             "ui_pkg", "ai_pkg", "story_engine", "gamedata"):
    try:
        __import__(_pkg)
        chk("import %s" % _pkg, True)
    except Exception as e:  # noqa: BLE001
        chk("import %s" % _pkg, False, repr(e))

# ============================================================ 2. 连锁被动
sec("2. 连锁闪电被动化")
import config  # noqa: E402
from config import SkillType  # noqa: E402
from skills import SkillTree  # noqa: E402

_tree = SkillTree()
_chain = next((s for s in _tree.skills
               if s.skill_type == SkillType.CHAIN_LIGHTNING), None)
chk("连锁闪电技能存在", _chain is not None)
if _chain:
    chk("连锁闪电 is_active=False（被动）", _chain.is_active is False, _chain.is_active)
    chk("技能名标注被动", "被动" in _chain.name, _chain.name)
    chk("描述说明命中连锁", "命中" in _chain.description and "连锁" in _chain.description)
chk("连锁闪电已移出主动冷却表",
    SkillType.CHAIN_LIGHTNING not in getattr(config, "SKILL_COOLDOWNS", {}))

# ============================================================ 3. 封印分档
sec("3. 伪神使徒技能封印分档")
from zombie_pkg.mix_skill_seal import SkillSealMixin  # noqa: E402


class _FakeSkill:
    def __init__(self, st):
        self.skill_type = st
        self.current_level = 1
        self.is_active = True


class _FakeTree:
    def __init__(self, sts):
        self.skills = {i: _FakeSkill(st) for i, st in enumerate(sts)}


class _FakePlayer:
    def __init__(self, sts):
        self.skill_tree = _FakeTree(sts)


_S1, _S2, _S3, _S4, _S5, _S6 = (object() for _ in range(6))
_pl = _FakePlayer([_S1, _S2, _S3, _S4, _S5, _S6])


class _FakeGod:
    alive = True


class _FakeAp:
    def __init__(self, sleeping):
        self.apostle_sleeping = sleeping


def _seal_game(sleeping, total=4):
    g = SkillSealMixin()
    g.net_role = None
    g.falsegod = {"god": _FakeGod(),
                 "apostles": [_FakeAp(i < sleeping) for i in range(total)]}
    return g


g0 = _seal_game(0)
chk("0 沉睡：全部主动技能封印",
    all(g0._apostle_skill_locked(_pl, s) for s in (_S1, _S2, _S3, _S4, _S5, _S6)))
chk("0 沉睡：block reason=seal", g0._skill_block_reason(_pl, _S1) == "seal")
g1 = _seal_game(1)
chk("沉睡1：第0组解锁(idx0/4)", g1._apostle_skill_locked(_pl, _S1) is False)
chk("沉睡1：第1组仍封(idx1)", g1._apostle_skill_locked(_pl, _S2) is True)
chk("沉睡1：idx4 同属第0组解锁", g1._apostle_skill_locked(_pl, _S5) is False)
g2 = _seal_game(2)
chk("沉睡2：第0/1组解锁(idx1)", g2._apostle_skill_locked(_pl, _S2) is False)
chk("沉睡2：idx2 属第2组仍封", g2._apostle_skill_locked(_pl, _S3) is True)
chk("沉睡2：idx3 仍封", g2._apostle_skill_locked(_pl, _S4) is True)
g4 = _seal_game(4)
chk("沉睡4：全部解锁",
    not any(g4._apostle_skill_locked(_pl, s) for s in (_S1, _S2, _S3, _S4, _S5, _S6)))
gdead = _seal_game(0)
gdead.falsegod["god"].alive = False
chk("伪神已死：不封印", gdead._apostle_seal_state() is None)
gc = SkillSealMixin()
gc.net_role = "client"
gc._net_apostle_seal = [4, 2]
chk("客户端快照 [4,2]", gc._apostle_seal_state() == (4, 2))
chk("客户端按快照：idx1 解锁", gc._apostle_skill_locked(_pl, _S2) is False)
chk("客户端按快照：idx2 封", gc._apostle_skill_locked(_pl, _S3) is True)
chk("客户端按快照：idx3 封", gc._apostle_skill_locked(_pl, _S4) is True)

# ============================================================ 4. 复活基数
sec("4. 使徒复活 90s 基数与难度")
from zombie_pkg.mix_falsegod import (APOSTLE_REVIVE_BASE, _apostle_revive_interval,
                                    APOSTLE_SLEEP_GOD_DMG_RATIO)  # noqa: E402
chk("复活基数=90s", APOSTLE_REVIVE_BASE == 90.0, APOSTLE_REVIVE_BASE)
chk("沉睡反噬比例=8%", abs(APOSTLE_SLEEP_GOD_DMG_RATIO - 0.08) < 1e-9)


class _Cfg:
    def __init__(self, d):
        self.difficulty = d


class _GD:
    def __init__(self, d):
        self.config = _Cfg(d)


chk("普通 90s", abs(_apostle_revive_interval(_GD("普通")) - 90.0) < 1e-6)
chk("简单 112.5s", abs(_apostle_revive_interval(_GD("简单")) - 112.5) < 1e-6)
chk("困难 72s", abs(_apostle_revive_interval(_GD("困难")) - 72.0) < 1e-6)
chk("地狱 49.5s", abs(_apostle_revive_interval(_GD("地狱")) - 49.5) < 1e-6)

# ============================================================ 5. 反噬/成就
sec("5. 沉睡反噬与成就")
from zombie_pkg import mix_falsegod as fg  # noqa: E402


class _Assets:
    def play_sound_random(self, *a, **k):
        pass


class _Rec:
    def __init__(self):
        self.data = {}
        self.unlocked = []

    def unlock_achievement(self, k):
        self.unlocked.append(k)


class _God2:
    def __init__(self):
        self.alive = True
        self.hp = self.max_hp = 1000.0
        self.x = self.y = 0.0


class _Ap:
    def __init__(self):
        self.apostle_sleeping = False
        self.alive = True
        self.hp = self.max_hp = 1000.0
        self._death_processed = False
        self._atk = None
        self._atk_cd = 0.0
        self.skill_windup = 0.0
        self.knockdown_timer = 0.0
        self.knockback_vx = self.knockback_vy = 0.0
        self.x = self.y = 0.0


class _Game:
    def __init__(self, aps, god):
        self.falsegod = {"god": god, "apostles": aps}
        self.floating_texts = []
        self.sweep_rings = []
        self.damage_numbers = []
        self.assets = _Assets()
        self.records = _Rec()


god = _God2()
aps = [_Ap() for _ in range(4)]
game = _Game(aps, god)
for a in aps:
    fg._sleep_apostle(game, a)
chk("4 使徒沉睡共反噬 32%（1000→680）", abs(god.hp - 680.0) < 1e-6, god.hp)
chk("4 使徒均沉睡", all(a.apostle_sleeping for a in aps))
chk("解锁 apostle_hunter", "apostle_hunter" in game.records.unlocked)
chk("沉睡计数=4", game.records.data.get("apostle_sleep_count") == 4)
fg._revive_apostle(game, aps[0])
chk("复苏解锁 apostle_revive_witness",
    "apostle_revive_witness" in game.records.unlocked)
chk("复苏计数=1", game.records.data.get("apostle_revive_count") == 1)
chk("使徒满血复苏", aps[0].apostle_sleeping is False and aps[0].hp == aps[0].max_hp)

# 成就口径：必须同一波 4 位同时沉睡；跨波累计 4 次不解锁
_god2 = _God2()
_aps2 = [_Ap() for _ in range(4)]
_g2 = _Game(_aps2, _god2)
for a in _aps2[:3]:
    fg._sleep_apostle(_g2, a)
chk("同波沉睡3位不解锁", "apostle_hunter" not in _g2.records.unlocked)
for a in _aps2[:3]:
    fg._revive_apostle(_g2, a)
fg._sleep_apostle(_g2, _aps2[3])  # 累计第4次，但当前同波仅1位
chk("跨波累计4次不解锁（须同时沉睡）", "apostle_hunter" not in _g2.records.unlocked)
chk("同波峰值保留为3（不随复苏回落）", _g2.records.data.get("apostle_max_concurrent_sleep") == 3)
for a in _aps2[:3]:
    fg._sleep_apostle(_g2, a)
chk("同波4位同时沉睡解锁", "apostle_hunter" in _g2.records.unlocked)
chk("同波峰值=4", _g2.records.data.get("apostle_max_concurrent_sleep") == 4)

# ============================================================ 6. 连锁 BFS
sec("6. 连锁闪电被动传播")
from zombie_pkg.mix_skills import SkillsMixin  # noqa: E402


class _Enemy:
    def __init__(self, x, y, hp=999999.0):
        self.x = x
        self.y = y
        self.hp = hp
        self.max_hp = hp
        self.alive = True
        self.apostle_sleeping = False
        self._last_hit_player = None
        self._chain_cd_until = 0.0
        self.hits = []

    def take_damage(self, dmg, damage_type="normal"):
        self.hits.append((float(dmg), damage_type))
        self.hp -= dmg
        if self.hp <= 0:
            self.alive = False
        return True


def _chain_game():
    d = object.__new__(SkillsMixin)
    d.chain_bolts = []
    d._chain_resolving = False
    d._chain_passive_level = lambda player: 1
    return d


src = _Enemy(0, 0)
e1 = _Enemy(100, 0)
e2 = _Enemy(200, 0)
far = _Enemy(900, 0)
d = _chain_game()
d.enemies = [src, e1, e2, far]
src._last_hit_player = object()
d._on_enemy_damage_hook(src, 1000.0, "bullet")
chk("首跳 450（45%）", any(abs(h[0] - 450.0) < 1e-6 and h[1] == "chain" for h in e1.hits),
    e1.hits)
chk("二跳 337.5（再 ×0.75）", any(abs(h[0] - 337.5) < 1e-6 for h in e2.hits), e2.hits)
chk("超出半径不链", len(far.hits) == 0, far.hits)
chk("生成电弧折线", len(d.chain_bolts) >= 2, len(d.chain_bolts))
_n = len(e1.hits)
d._on_enemy_damage_hook(e1, 100.0, "chain")
chk("chain 伤害不重入", len(e1.hits) == _n)
d._on_enemy_damage_hook(src, 1000.0, "bullet")
chk("同源 120ms 节流", len(e1.hits) == 1, e1.hits)

# 沉睡使徒不参与连锁
d2 = _chain_game()
s2 = _Enemy(0, 0)
sleeping = _Enemy(100, 0)
sleeping.apostle_sleeping = True
d2.enemies = [s2, sleeping]
s2._last_hit_player = object()
d2._on_enemy_damage_hook(s2, 1000.0, "bullet")
chk("沉睡使徒不被连锁", len(sleeping.hits) == 0)

# 无等级不触发
d3 = _chain_game()
s3 = _Enemy(0, 0)
t3 = _Enemy(100, 0)
d3.enemies = [s3, t3]
d3._chain_passive_level = lambda player: 0
s3._last_hit_player = object()
d3._on_enemy_damage_hook(s3, 1000.0, "bullet")
chk("未学被动不连锁", len(t3.hits) == 0)

# 满级比例/层数表
chk("Lv5 首跳 70%/7 层/240",
    SkillsMixin.CHAIN_PASSIVE_TABLE[5]["ratio"] == 0.70 and
    SkillsMixin.CHAIN_PASSIVE_TABLE[5]["hops"] == 7 and
    SkillsMixin.CHAIN_PASSIVE_TABLE[5]["radius"] == 240.0)

# ============================================================ 7. 模仿者移除
sec("7. 模仿者 Boss 完全移除")
import zombie_pkg  # noqa: E402
from zombie_pkg import Game  # noqa: E402
chk("Game 无 _update_mimic", not hasattr(Game, "_update_mimic"))
chk("Game 无 _mimic_block_cast", not hasattr(Game, "_mimic_block_cast"))
chk("Game 有封印入口 _skill_seal_block_cast",
    hasattr(Game, "_skill_seal_block_cast"))
chk("mix_mimic.py 已删除",
    not os.path.exists(os.path.join(_root, "zombie_pkg", "mix_mimic.py")))
with open(os.path.join(_root, "world.py"), encoding="utf-8") as f:
    _world_src = f.read()
chk("world 残留 BOSS_MIMIC 映射为 A150（旧档兼容）",
    "EnemyType.BOSS_MIMIC" in _world_src and "BOSS_A150" in _world_src)
with open(os.path.join(_root, "zombie_pkg", "mix_input.py"), encoding="utf-8") as f:
    _input_src = f.read()
chk("开发者面板无「模仿者」选项", "模仿者" not in _input_src)
with open(os.path.join(_root, "zombie_pkg", "mix_net.py"), encoding="utf-8") as f:
    _net_src = f.read()
chk("网络快照无模仿者偷取字段/方法",
    "_mimic_lock_snapshot" not in _net_src and "_mimic_apply_lock_snapshot" not in _net_src)

# ============================================================ 8. 近战精简
sec("8. 近战特效精简")
from combat_pkg.melee_fx import MeleeFxSystem  # noqa: E402

fx = MeleeFxSystem(game=None)
sl = fx.spawn_slash(0, 0, 0.0, 60.0, weapon="KNIFE")
chk("每刀仅 1 段弧光", sl.n == 1, sl.n)
chk("不生成飞行剑气", sl.style.get("qi_count") == 0)
_qis = sl.update(0.05)
chk("update 不产出剑气", len(_qis) == 0, len(_qis))
chk("刀光时长被压缩", sl.duration <= 0.22, sl.duration)

# ============================================================ 9. 图鉴/成就
sec("9. 图鉴与成就文案")
import codex  # noqa: E402

_boss_codex = None
for _v in vars(codex).values():
    if isinstance(_v, dict) and "APOSTLE_FALSEGOD" in _v:
        _boss_codex = _v
        break
chk("图鉴含伪神使徒", _boss_codex is not None)
if _boss_codex:
    _ap = _boss_codex["APOSTLE_FALSEGOD"]
    _alltext = (_ap.get("description", "") + _ap.get("weakness", ""))
    chk("图鉴说明沉睡机制", "沉睡" in _alltext)
    chk("图鉴说明 90s 复苏", "90" in _alltext)
    chk("图鉴说明反噬", "反噬" in _alltext)
with open(os.path.join(_root, "records.py"), encoding="utf-8") as f:
    _rec_src = f.read()
chk("成就 apostle_hunter 改为沉睡口径", "令4位伪神使徒同时沉睡" in _rec_src)
chk("成就进度按同波峰值统计", "apostle_max_concurrent_sleep" in _rec_src)
chk("新增 apostle_revive_witness 成就", "apostle_revive_witness" in _rec_src)

# ============================================================ 10. 更新器资产选择
sec("10. 更新器资产选择（防误下 Windows 绿色版/源码包）")
try:
    import updater as _upd  # noqa: E402
    # 与 v2.22.8 GitHub Release 实际返回顺序一致（assets 按名称字典序）：
    # 大写 Z 开头的 Setup/绿色版排在小写 zombie_ 之前，源码又排在 _update 之前。
    _real_assets = [
        {"name": "ZombieSurvivor-Setup-v2.22.8.exe", "size": 187893424},
        {"name": "ZombieSurvivor-windows-x64.zip", "size": 196627583},
        {"name": "zombie_survivor_android_v2.22.8.apk", "size": 92298160},
        {"name": "zombie_survivor_v2.22.8_source.zip", "size": 50866344},
        {"name": "zombie_survivor_v2.22.8_update.zip", "size": 43828079},
    ]
    _picked = _upd._pick_update_asset(_real_assets, "2.22.8")
    chk("真实资产序下选中 _update.zip",
        _picked is not None and _picked["name"] == "zombie_survivor_v2.22.8_update.zip",
        _picked.get("name") if _picked else "None")
    chk("不会误选 Windows 绿色版",
        _picked is not None and "windows" not in _picked["name"].lower())
    chk("不会误选源码包",
        _picked is not None and "source" not in _picked["name"].lower())
    _picked2 = _upd._pick_update_asset(_real_assets, "2.22.9")
    chk("版本号不匹配仍回退选 _update.zip",
        _picked2 is not None and _picked2["name"].endswith("_update.zip"))
    _only_full = [a for a in _real_assets if a["name"].endswith(".zip") and
                  ("windows" in a["name"].lower() or "source" in a["name"].lower())]
    chk("仅剩绿色版/源码 zip 时返回 None（不误下完整包）",
        _upd._pick_update_asset(_only_full, "2.22.8") is None)
    chk("旧版单 zip 布局（x.zip）仍兼容",
        _upd._pick_update_asset([{"name": "x.zip"}], "2.5.7") is not None)
    chk("空资产返回 None", _upd._pick_update_asset([], "2.22.8") is None)
    with open(os.path.join(_root, "updater.py"), encoding="utf-8") as _f:
        _upd_src = _f.read()
    chk("check_for_updates 走统一选择器",
        "_pick_update_asset(assets, latest_version)" in _upd_src)
    chk("download_version_zip 走统一选择器",
        '_pick_update_asset(_r.get("assets", []), version)' in _upd_src)
    chk("旧的“取第一个 zip”循环已移除",
        "如果没找到特定名称的，取第一个zip" not in _upd_src)
except Exception as _e:  # noqa: BLE001
    chk("更新器资产选择测试导入/执行", False, repr(_e))

# ============================================================ 11. 可选 Game 集成
if os.environ.get("ZOMBIE_RUN_GAME") == "1":
    sec("11. 完整 Game 实例化（慢，可选）")
    try:
        import main as _main  # noqa: E402
        g = _main.Game()
        chk("Game 实例化成功", g is not None)
        chk("伤害钩子已绑定",
            getattr(__import__("entities_pkg.enemy", fromlist=["Enemy"]).Enemy,
                    "damage_hook", None) is not None)
        chk("chain_bolts 容器存在", isinstance(getattr(g, "chain_bolts", None), list))
        for _ in range(30):
            g.update(1 / 60.0)
        chk("连续 30 帧 update 无异常", True)
    except Exception as e:  # noqa: BLE001
        chk("完整 Game 集成", False, repr(e))
else:
    print("\n[跳过] 完整 Game 实例化（设置 ZOMBIE_RUN_GAME=1 启用，初始化可能 10-20 分钟）")

print("\n================ 结果 ================")
print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
if FAILS:
    print("失败项：")
    for _f in FAILS:
        print("  - %s" % _f)
print("=====================================")
sys.exit(0 if FAIL == 0 else 1)

# -*- coding: utf-8 -*-
"""v2.20.1 平衡总览生成器

从代码里**实际读数值**生成 BALANCE_v<ver>.md 的表格部分，避免文档与实现脱节
（历史上出过"文档写 14 秒、代码 5 秒"这类词条不一致）。

用法：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tools/balance_report.py
输出：
    BALANCE_v<ver>.md（仓库根目录）
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame

pygame.init()
pygame.display.set_mode((320, 200))

from config import get_skill_cooldown, SkillType  # noqa: E402
from skills import SkillTree  # noqa: E402
import weapon_pool  # noqa: E402
from entities_pkg import templates as TM  # noqa: E402
import keybind  # noqa: E402


def _ver():
    try:
        return open(os.path.join(ROOT, "version.txt")).read().strip()
    except Exception:
        return "unknown"


QUALITY_CN = {"common": "普通", "fine": "精良", "rare": "稀有",
              "epic": "史诗", "legend": "传说"}


def weapon_rows():
    rows = []
    for w in weapon_pool.build_pool():
        fr = float(w.get("fire_rate") or 0)
        dps = (w["damage"] / fr) if fr > 0 else float(w["damage"])
        rows.append((w["key"], w["name"], QUALITY_CN.get(w["quality"], w["quality"]),
                     w["damage"], fr, dps, w["range"], w["ammo"], w.get("pierce", 1)))
    rows.sort(key=lambda r: -r[5])
    return rows


def skill_rows():
    st = SkillTree()
    passive, active = [], []
    for s in st.skills:
        if s.is_active:
            cd = get_skill_cooldown(s.skill_type)
            active.append((s.name, s.skill_type.name, s.max_level, cd,
                           getattr(s, "weight", 1.0), s.description))
        else:
            passive.append((s.name, s.skill_type.name, s.max_level,
                            s.effect_per_level, getattr(s, "weight", 1.0), s.description))
    active.sort(key=lambda r: -r[3])
    passive.sort(key=lambda r: r[0])
    return passive, active


def enemy_rows():
    out = []
    for k, v in TM.BUILTIN_TEMPLATES.items():
        out.append((k, v.get("name") or k, v.get("hp"), v.get("speed"),
                    v.get("damage"), v.get("size"), v.get("exp")))
    return out


def build():
    ver = _ver()
    L = []
    A = L.append
    A(f"# 《丧尸幸存者》平衡总览 · v{ver}\n")
    A("> 本文件由 `tools/balance_report.py` 从代码实际数值生成，"
      "数值改动后重跑即可同步，避免文档与实现脱节。\n")

    A("## 一、武器 DPS 标尺\n")
    A("设计标尺（同一档内 DPS 差 ≤ 15%，跨档允许一个身位）：\n")
    A("| 档位 | 目标 DPS 带 | 承担角色 |")
    A("| --- | --- | --- |")
    A("| 普通 | 70 ~ 180 | 开局保命、无限弹药的手感枪 |")
    A("| 精良 | 175 ~ 200 | 中距离主力，弹匣换弹压力小 |")
    A("| 稀有 | 180 ~ 210 | 精度/穿透换容错，DPS 不再拔高 |")
    A("| 史诗 | 200 ~ 230 | 压制型（大弹匣/溅射），持续输出 |")
    A("| 传说 | 240 ~ 280 | 质变级（贯穿/超远射程/过热倾泻） |")
    A("")
    A("| 武器 | 代码键 | 品质 | 单发 | 间隔(s) | DPS | 射程 | 弹药 | 穿透 |")
    A("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for k, n, q, dmg, fr, dps, rng, ammo, pierce in weapon_rows():
        A(f"| {n} | `{k}` | {q} | {dmg:.0f} | {fr:.3f} | {dps:.0f} | "
          f"{rng:.0f} | {ammo} | {pierce} |")
    A("")

    passive, active = skill_rows()
    A("## 二、被动技能（统一 3 级上限，`balance.py` 收敛总上限）\n")
    A("| 技能 | 代码键 | 上限 | 每级效果 | 权重 |")
    A("| --- | --- | --- | --- | --- |")
    for n, k, ml, per, w, desc in passive:
        per_s = "-" if per in (None, 0) else (f"{per:g}")
        A(f"| {n} | `{k}` | {ml} | {per_s} | {w:g} |")
    A("")
    A("被动总上限（`balance.py`，最终值 clamp）：生命 ×3.0、移速 ×1.8、伤害 ×3.0、"
      "射速 ×2.0、换弹 ×2.5、暴击率 90%、暴击伤害 350%、偷取 15%、冷却缩减 75%、"
      "护甲 75%、闪避 60%、直减伤 60%、回血 5%/s、拾取 300、经验 ×2.0。\n")

    A("## 三、主动技能（CD 唯一真源 `config.SKILL_COOLDOWNS`）\n")
    A("| 技能 | 代码键 | 上限 | CD(s) | 权重 | 机制 |")
    A("| --- | --- | --- | --- | --- | --- |")
    for n, k, ml, cd, w, desc in active:
        A(f"| {n} | `{k}` | {ml} | {cd:g} | {w:g} | {desc} |")
    A("")

    A("## 四、敌人与 Boss\n")
    A("| 键 | 名称 | 血量 | 速度(px/帧) | 伤害 | 体型 | 经验 |")
    A("| --- | --- | --- | --- | --- | --- | --- |")
    for k, n, hp, spd, dmg, size, exp in enemy_rows():
        A(f"| `{k}` | {n} | {hp} | {spd} | {dmg} | {size} | {exp} |")
    A("")
    A("**TTK 对标**（玩家单武器 200 DPS + 被动 ×2 ≈ 400 DPS）：\n")
    A("- 普通僵尸 35 血 → 0.1 s，属于「清理」而非「战斗」；")
    A("- 精英蛮兵 300 血 → 0.8 s；")
    A("- Boss 6000~12000 血 → 15~30 s，配合前摇/召唤/处决机制形成机制战。\n")

    A("## 五、按键映射（v2.20.1 新增，可在 设置 → 按键映射 里改）\n")
    A("| 动作 | 中文 | 默认键 |")
    A("| --- | --- | --- |")
    for act, label, key in keybind.actions():
        A(f"| `{act}` | {label} | {keybind.key_name(key)} |")
    A("")
    A("规则：方向键恒为移动兜底、`K` 恒为射击兜底、`Esc` 恒为暂停/返回、"
      "`F9~F12` 留给开发者面板不可占用；改键冲突时旧动作自动换到空闲键。\n")

    A("## 六、本轮（v2.20.1）数值与机制调整\n")
    A("| 对象 | 调整前 | 调整后 | 理由 |")
    A("| --- | --- | --- | --- |")
    A("| AK47 | 30 / 0.12s = 250 DPS | 28 / 0.14s = 200 DPS | 精良品质却压过稀有主力步枪 44%，越级 |")
    A("| SCAR | 26 / 0.11s = 236 DPS | 26 / 0.13s = 200 DPS | 同上，三把精良步枪统一到 192~200 带 |")
    A("| M4A1 | 24 / 0.10s = 240 DPS | 24 / 0.125s = 192 DPS | 保留「最稳」手感，用略低 DPS 换散布 |")
    A("| 突击步枪 | 26 / 0.15s = 173 DPS | 26 / 0.13s = 200 DPS | 稀有档不该输给精良档 |")
    A("| P90 | 14 / 0.06s = 233 DPS | 14 / 0.08s = 175 DPS | 普通品质 + 50 发弹匣的双重优势过强 |")
    A("| 狙击枪 | 120 / 1.5s = 80 DPS | 120 / 1.05s = 114 DPS | 稀有狙击的拉栓惩罚过重，几乎无人拿 |")
    A("| 弑星者 | 420 = 280 DPS | 380 = 253 DPS | 16000 射程 + 贯穿 10，DPS 已含定位溢价 |")
    A("| 加特林 | 5 / 0.018s = 278 DPS | 5 / 0.02s = 250 DPS | 压回传说带中段，避免「无脑过热倾泻」 |")
    A("| 军犬休整 | 14 / 10 / 6 秒 | 40 / 32 / 24 秒 | 5~14 秒等于无代价复活，召唤物必须有真空期 |")
    A("| 军犬词条 | 文案写「休整 14/10/6 秒」 | 与代码同步为 40/32/24 | 词条一致性 |")
    A("")
    A("> 数值落在 `game_data.db`（数据库权威），本轮同时把 `DATA_VERSION` 提到 11，"
      "老玩家升级时按行级 dataver 覆盖生效。\n")

    A("## 七、机制清单（本轮定位）\n")
    A("- **草丛**：对敌阵营完全隐藏（不渲染本体）；僵尸靠听觉——开火/放技能/高速移动都会招来它们；"
      "待太久屏幕变黑，超时窒息死亡（同屏双人只黑当前玩家屏）。")
    A("- **折光迷彩**：纯光学隐身，子弹与技能可见、声音照旧引怪、仍可被击中；"
      "对敌阵营玩家同样**不渲染本体**。")
    A("- **地雷**：友阵营可见、敌阵营不可见；自己踩自己的雷也会炸死自己；中幅伤害与触发半径。")
    A("- **磐石壁垒**：360° 环，敌方单位与投射物不可穿，友阵营（含机动支援士兵）可穿行。")
    A("- **机动车支援/公约士兵**：公约士兵不进常规刷新池，只在特殊事件出现（A-150 除外）；"
      "士兵有实体碰撞箱、吃爆炸与 BUFF；远程单位连续快速点射而非一次散射。")
    A("- **倒地救援**：玩家倒地时若有本阵营支援兵存活，游戏不立即结束，支援兵拖行救援 + 火力掩护；"
      "士兵打光则结算。")
    A("- **军犬**：全局仅一只，可被敌人子弹与感染者攻击，血量归零回玩家身边养伤。")
    A("- **Boss 高伤技**：地震/地刺/环形冲击统一走长前摇 + 地面预警圈，不再瞬发。")
    A("- **追踪弹**：可被玩家子弹打爆（`SEEKER_HIT_PAD` 命中判定）。")
    A("")

    A("## 八、渲染与性能约定\n")
    A("- 程序化图形一律走预渲染缓存（`_trauma_cache_key` / `_blood_template_cache` / "
      "`_buff_edge_cache` / `_heat_cache` / `_frost_cache` / `_hb_cache`），画质切换时整批失效重建。")
    A("- 大范围区域（核弹/辐射/烟雾/黑洞）按「半径 + alpha 分桶」缓存 Surface，不再每帧新建。")
    A("- 分屏时所有世界层绘制走视口 subsurface 的局部坐标（`viewport_x` 归零），"
      "避免「P2 完全不渲染」这类偏移 bug。")
    A("- 缺氧黑幕按 (视口尺寸, 进度 1/12) 缓存，上限 24 张。")
    A("")

    A("## 九、世界观一致性约定\n")
    A("- 名词表：**岚川**（城市）、**静默档案**（敌方档案体系）、**铁砧公约**（公约阵营）、"
      "**夜莺-9**（归民的通讯代号）、**归民**（幸存者自称）、**伪神/使徒**（高阶敌人）。")
    A("- 技能与图鉴文案只写感受与代价，**不出现 damage / rate / cooldown 这类程序字段**；"
      "数值写进「伤害」「射速」「冷却」这类中文词。")
    A("- 所有新技能必须有一句 lore（谁在什么处境下第一次用它），与档案编号体系一致。")
    A("")

    path = os.path.join(ROOT, f"BALANCE_v{ver}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("[balance] 已生成:", path, "行数:", len(L))
    return path


if __name__ == "__main__":
    build()

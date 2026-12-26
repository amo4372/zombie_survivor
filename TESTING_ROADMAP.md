# 测试与 CI 路线图（内部文档，不进发行包）

> 来源：外部 AI 给本项目的测试/CI 建议 + 本项目实际结构。根目录 `.md` 不会进更新包
> （`build_release.py` 只白名单打包 `README.md`），所以本文件对玩家不可见。

## 一、现状

- `tests/smoke_vXXXX.py` 是**顺序脚本**（非 pytest），自带 `[OK]/[FAIL]` 计数，退出码即结果。
  这是最初级的「冒烟层」：能启动、能实例化 `Game`、关键模块能导入。
- 跑法（无头）：`SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2220.py`
- 现有基线：`smoke_v2220`(67)、`smoke_v2210`(46)、`smoke_v2202`(37)、`smoke_v2201`(97)、`smoke_v2200`(51)、`smoke_v2194`(50)。
- `.github/workflows/smoke.yml` 已建：手动触发 + push main 自动跑 import 冒烟与三个主回归。

## 二、测试四层，本项目对应做法

| 层级 | 要回答的问题 | 本项目落点 |
|---|---|---|
| 冒烟 | 还能不能启动 | `tests/smoke_*.py`（已有） |
| 单元 | 规则有没有算对 | 新增 `tests/unit/`：伤害、暴击、抗性、Buff、武器倍率、PvP 伤害 |
| 集成 | 一整套一起跑对不对 | 已有：四人同屏、P2 技能、载具、存档读档 |
| 端到端 | 玩家完整流程 | 暂不做（窗口/触控成本高），只保留无头脚本级模拟 |

## 三、优先级（按"最容易自动化 + 最容易坏"排）

1. **伤害与减伤**：`player.take_damage` / `enemy.take_damage`，护甲→护盾的扣血顺序、
   轨道炮 `is_railgun` 几何反射、`damage_vs_player` 的 PvP 数值。
2. **Buff 系统**：叠加 / 覆盖 / 免疫 / 持续时间衰减，尤其 `NIRVANA`、燃烧 DOT、减速冻结。
3. **武器倍率与弹药**：`Weapon.fire` 的 `damage_vs_player`、穿透/贯穿、扫掠判定（`sweep.py`）。
4. **存档序列化**：`save_game_state → load_game_state` 往返一致（种子、援军、`second_wind_used`、
   Boss 队列），以及**旧版本存档能否读**（`DATA_VERSION` 迁移）——这是玩家最容易丢档的地方。
5. **地图生成确定性**：同 `seed` 两局指纹一致（已有临时脚本，转成正式测试）。

## 四、CI 下一步

1. 保持 `smoke.yml` 只跑"轻"测试（< 5 分钟），失败即红。
2. 新增 `tests/unit/` 用 pytest 风格写（`def test_xxx()` + `assert`），在 workflow 里加一步 `pytest tests/unit -q`。
3. 单元测试稳定后，再加一个 `release.yml`（手动触发）：跑全量测试 → 出包 → 附到 Release。
   **APK 构建不要放进 push 触发**：需要 Android SDK + 十几分钟，成本太高。
4. 任何"漏打包导致闪退"类问题（如 v2.22.2 的 `surf_cache`），都应加一条**导入齐全性测试**：
   遍历更新包内的根目录 `.py`，逐个 `import`，缺哪个立刻红。

## 五、代码层面的前置改造

- `Game.__init__` 里网络更新检查、音频初始化要能被环境变量短路（CI 无网络/无声卡）：
  已用 `ZOMBIE_SKIP_UPDATE_CHECK` 之类开关的思路，后续统一收口到一个 `platform_utils.is_ci()`。
- 纯逻辑（伤害公式、Buff 计时、存档结构）尽量不依赖 `pygame.Surface`，方便脱离窗口单测。

# 丧尸幸存者 · 黑暗尸潮（Zombie Survivor）

> 一款用 **Python + Pygame** 打造的俯视角「吸血鬼幸存者」类肉鸽游戏：在无尽尸潮中走位、拾取经验、构筑 Build、挑战 Boss，在争分夺秒的倒计时里刷出最高分。
> 支持 **Windows / Android（Pydroid3、APK）**，键鼠与触控双操作，支持**本地分屏双人**与**局域网联机**。

当前正式版本 **v3.0.0**。

---

## ✨ 核心特色

- **快节奏幸存者玩法**：自动攻击 + 手动技能，经验升级三选一，武器 / 技能 / 被动 / 天赋树自由构筑，每一局都不一样。
- **三种模式**
  - **剧情模式**：校园、街区、市中心、郊区、核电站 5 张地图，剧情收集与特殊事件。
  - **无尽生存**：无限尸潮，难度随时间爬升，挑战存活极限。
  - **争分夺秒**：倒计时内杀怪加时，分数与击杀效率直接影响总分，主打爽快冲榜。
- **丰富的战斗内容**：数十种武器与技能、手榴弹 / EMP / 制导导弹 / 核弹等战术道具、精英怪与多阶段 Boss（女王、泰坦、变异体、A-150、伪神……）、载具、宠物、护盾与各类 Debuff。
- **重做的制导导弹（v3.0.0）**：高空锁定逼近后高速末段俯冲，带有限转弯率、半速提前量与 2.8 秒追击预算；贴脸横向急转或冲刺可触发“脱锁飞越”，配合收窄的直击 / 溅射半径（普通 190–340，追踪玩家直击仅 132–168，核弹仍为地图级），不再必中。目标优先级为**敌方玩家 ＞ Boss ＞ 僵尸集群最优炸点**。被锁定的玩家看不到爆炸圈，只会看到导弹锁定圈、跟随红环、来袭方向箭头与「被导弹跟踪」警示；冷却在爆炸或被防空拦截后才开始结算。
- **全球排行榜（单人）**：争分夺秒与无尽模式分别上榜，按**综合总分**排序——同时计入难度、地图、对局时长、得分、击杀数、武器与角色加成、通关奖励；榜单可展开查看**每种僵尸 / Boss / 士兵的击杀数、所持技能、武器与角色**等详细战绩。
  - 榜单带**本地缓存**：进入排行榜先展示上次下载的结果，只有点击「刷新榜单」才会重新请求，弱网 / 手机上不卡顿。
  - 离线时成绩进入本地队列，联网后自动补传。
  - 仅**单人模式**成绩参与排名；分屏 / 联机 / 剧情模式不上传。
- **角色与成长**：多名可玩角色（各有初始武器与被动）、技能树、成就、图鉴、军械库补给、回放系统与 Mod 支持。
- **手机端深度优化**
  - **性能 / 均衡 / 质量**三档画质，设置即时保存；
  - **内部分辨率缩放**：安卓按档位以 70% / 85% / 100% 分辨率渲染再放大，显著降低发热与掉帧（PC 始终原生分辨率）；
  - 触控摇杆 / 按钮 / 手势，按钮跨帧复用，避免手机按下与抬手分帧导致的「点不动」。
- **自适应音乐与音效（v3.0.0）**
  - 全部枪声 / 爆炸 / 技能音使用真实 CC0 录音或其派生件（步枪、霰弹、冲锋枪、导弹、核爆等），并修复高速射击的失真与爆音；
  - 补齐近战、手雷、受伤、拾取、格挡等 30 余个历史哑音（别名映射到真实素材）；
  - 核弹事件专属核爆音 + 工业氛围配乐；
  - 音乐导演按 **核弹 > Boss > 尸潮 > 场景** 的优先级自动切换，尸潮与场景音乐随局势转场；Boss 按原型分配差异化曲目（`assets/music/boss_themes.json` 可改），也可放置 `assets/music/boss_<id>.ogg` 作为完全专属曲，缺失自动回退通用 Boss 战曲。
- **多人同乐**：本地分屏双人；局域网联机为主机权威架构（TCP 47778 / UDP 47779），支持大厅、组队、倒地救援与阵营对抗，详见 [`NETWORK.md`](NETWORK.md)。

---

## 🎮 操作

- **PC**：`WASD / 方向键`移动，鼠标瞄准，左键 / 空格攻击，`Shift` 冲刺，`Q/E/R` 等释放技能与投掷物，`Esc` 暂停（具体以游戏内「教程」与「设置 → 按键」为准）。
- **手机**：左下虚拟摇杆移动，右侧攻击 / 技能 / 冲刺按钮，支持多点触控与分屏。
- 首次进入会要求设置**排行榜昵称**（最多 12 字），之后可在「设置 → 修改昵称」更改；昵称与成绩仅保存在本机并用于榜单展示。

---

## 🚀 运行

### Windows / 桌面

```bash
pip install -r requirements.txt
python main.py
```

### Android（Pydroid3）

1. 安装 Pydroid3，在终端执行：

   ```bash
   pip install pygame-ce
   # 若失败可改用：pip install pygame
   ```

2. 把源码包解压到手机，用 Pydroid3 打开 `main.py` 运行。
3. 详细说明（含可选的 RL 依赖、地图编辑器）见 **[`README-PYDROID3.md`](README-PYDROID3.md)**。

> 可选：`onnxruntime` 用于 RL 僵尸 AI，不安装会自动回退到内置 AI，不影响正常游玩。

### 分发产物

- **Windows 绿色版**：解压即玩；**NSIS 安装程序**：一键安装。
- **Android APK**：debug 证书签名，可直接覆盖升级（存档保留）。
- **游戏内热更新包**：`000_zombie_survivor_v<版本>_update.zip`，游戏内「检查更新」自动下载。
- 打包脚本与发布流程见 `packaging/`。

---

## 📊 排行榜与数据

- 榜单后端为 **Supabase**（Postgres + REST + RLS）。客户端只允许插入成绩，不允许修改 / 删除他人记录。
- 成绩包含：模式、难度、原始分、综合总分、击杀数、剩余时间 / 存活时长、用时、版本号、明细 JSON（僵尸 / Boss / 士兵击杀、技能、武器、角色）与防重放签名。
- 综合总分公式与快照结构见 [`rank_score.py`](rank_score.py)，网络与缓存实现见 [`leaderboard.py`](leaderboard.py)。
- 玩家可随时在设置中修改昵称；游戏不收集真实姓名、手机号等身份信息。

---

## 🧪 测试与质量

项目使用顺序执行的无头冒烟脚本（非 pytest），位于 `tests/`：

```bash
# Windows PowerShell
$env:SDL_VIDEODRIVER="dummy"; $env:SDL_AUDIODRIVER="dummy"
$env:ZOMBIE_SKIP_UPDATE_CHECK="1"
python -u tests/test_v3000_guided_missile.py
python -u tests/test_v3000_vehicle_explosion.py
python -u tests/test_v3000_audio_cluster_boss_nick.py
```

- 最新完整基线：`tests/smoke_v22212.py`（110 项）。
- v2.22.13 专项：`tests/test_v22213_*.py`（8 个文件、156 项）。
- v3.0.0 专项：`tests/test_v3000_audio_cluster_boss_nick.py`（96 项）、`tests/test_v3000_guided_missile.py`（40 项）、`tests/test_v3000_vehicle_explosion.py`（24 项）。
- 载具 / 爆炸旧冒烟：`tests/smoke_v22210.py`（81 项）、`tests/smoke_v22211.py` 全部通过。
- 测试会读写 `data/config.json`，运行前建议备份；长冒烟在低配环境初始化可能需要 10–20 分钟，看到「通过 N 项，失败 0 项」即可。

更多测试约定与路线图见 [`TESTING_ROADMAP.md`](TESTING_ROADMAP.md)。

---

## 🧩 Mod 与二次开发

- Mod 管理：游戏内「Mod 管理」可加载 / 启用 / 禁用。
- 开发指南：[`DEV_GUIDE.md`](DEV_GUIDE.md)；Mod API：[`MOD_DEV_GUIDE.md`](MOD_DEV_GUIDE.md)。
- 地图编辑器：`python tools/map_editor_standalone.py`（导出 `.zmap`）。

---

## 📁 文档索引

| 文档 | 内容 |
| --- | --- |
| [`README-PYDROID3.md`](README-PYDROID3.md) | 安卓 Pydroid3 运行与工具链 |
| [`NETWORK.md`](NETWORK.md) | 局域网联机架构、端口与规则 |
| [`DEV_GUIDE.md`](DEV_GUIDE.md) | 代码结构与开发约定 |
| [`MOD_DEV_GUIDE.md`](MOD_DEV_GUIDE.md) | Mod API 与示例 |
| [`TESTING_ROADMAP.md`](TESTING_ROADMAP.md) | 测试现状与路线图 |
| [`VISION_PERF.md`](VISION_PERF.md) | 视野 / 渲染性能取舍 |
| [`changelog_v3.0.0.md`](changelog_v3.0.0.md) | v3.0.0 正式版更新说明 |

---

## 📜 许可证

[AGPL-3.0](LICENSE)。游戏内素材（音效 / 音乐 / 贴图）的来源与许可见对应目录与 `tools/build_sfx_cc0.py`、`tools/build_music_cc0.py` 中的记录。

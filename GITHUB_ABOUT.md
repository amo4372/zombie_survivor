# GitHub 仓库介绍素材（v3.0.0）

> 仓库：https://github.com/amo4372/zombie_survivor
> 用途：GitHub 仓库首页 **About**、**Topics**、Release 说明、社交分享文案。
> 带 `【】` 的地方按实际情况替换。

---

## 1. About（仓库右侧简介，建议 ≤ 120 字符）

**中文（推荐）：**

> 纯 Python + Pygame 的俯视角丧尸幸存者肉鸽：多模式 / 多角色 / 技能构筑 / Boss 战 / 全球排行榜，支持 Windows 与 Android、键鼠触控、分屏与局域网联机。

**English:**

> A top-down zombie survivor roguelike built with Python & Pygame. Multiple modes, characters, builds and bosses, global leaderboards, Windows & Android, keyboard/touch, split-screen and LAN co-op.

---

## 2. Topics（仓库标签，建议 8–12 个）

```
pygame
python
game
roguelike
survivors-like
zombie
indie-game
android
windows
multiplayer
leaderboard
open-source
```

> 若仓库已开启 Discussions，可在 About 勾选 “Releases” 与 “Packages”。

---

## 3. 仓库描述（`gh repo edit --description` 用）

```
丧尸幸存者 · 黑暗尸潮 —— Python/Pygame 俯视角幸存者肉鸽，PC/Android 双端，触控+键鼠，分屏/局域网联机，含全球排行榜与 Mod 支持。
```

---

## 4. 首页 README 顶部一句话（已写入 README.md）

> 一款用 Python + Pygame 打造的俯视角「吸血鬼幸存者」类肉鸽游戏，支持 Windows / Android、键鼠 / 触控、本地分屏与局域网联机。

---

## 5. Release 发布标题与说明模板

**标题：**

```
v3.0.0 正式版 · 全球排行榜 / 制导导弹重做 / 自适应音乐 / 手机画质大升级
```

**Release notes（可直接粘贴，完整版见 `changelog_v3.0.0.md`）：**

```markdown
## 🎉 v3.0.0 正式版

经过 v2.22.x 多轮手机端与排行榜迭代，v3.0.0 带来更完整的冲榜体验、
更爽的加分反馈、更有压迫感的 Boss 与全新的音频系统。

### 亮点
- 🌍 全球排行榜：争分夺秒 / 无尽·单人双榜，综合总分计入难度、地图、时长、
  击杀效率、角色武器与通关；可查看每种僵尸/Boss/士兵击杀、技能、武器与角色明细。
- 📴 榜单缓存 + 手动刷新：先看本地榜单，点刷新才联网，弱网不卡；离线成绩自动补传。
- ⚡ 全模式分数 HUD 脉冲与聚合飘字，加分更爽。
- 🚀 制导导弹重做：高空锁定后高速末段追踪，有限转弯 + 半速提前量 + 2.8s 追击预算，
  贴脸横向急转 / 冲刺可脱锁飞越；爆炸半径收窄（普通 190–340、追踪直击 132–168，核弹地图级），
  目标优先玩家/Boss/僵尸集群，被锁定者看不到爆炸圈、只收到“被导弹跟踪”警告；冷却在爆炸或被拦截后才开始。
- 🎵 音频重做：真实 CC0 枪声/导弹/核爆录音与派生音效，补齐近战/手雷/受伤等历史哑音；
  音乐按 核弹 > Boss > 尸潮 > 场景 自适应切换，Boss 按原型分曲且支持放入专属 ogg。
- 📱 手机画质三档 + 内部分辨率缩放（70%/85%/100%），发热掉帧明显改善。
- 🎯 倒计时压迫感、Boss 单一中央血条、集束炸弹平衡削弱。
- 🔤 首次进入强制昵称，输入框支持聚焦/失焦与系统输入法。
- 🐛 修复草丛“隐蔽”飘字被敌方视口看到的位置泄露等问题。

### 下载
- Windows 安装程序：ZombieSurvivor-Setup-v3.0.0.exe
- Windows 绿色版：ZombieSurvivor-windows-x64.zip
- Android APK：ZombieSurvivor-v3.0.0.apk（覆盖安装，存档保留）
- 游戏内热更：000_zombie_survivor_v3.0.0_update.zip

### 反馈
欢迎在 Issues 反馈机型、系统版本、卡顿场景与崩溃日志；
也可加入【QQ群/Discord 链接】参与小范围测试。
```

---

## 6. 社交分享短文案（朋友圈 / QQ 群 / 贴吧）

**短版：**

> 我做的丧尸幸存者游戏更新到 3.0 正式版了！新增全球排行榜，争分夺秒杀僵尸冲总分，手机也能流畅玩，快来比比谁杀的 Boss 多 👉【下载链接】

**技术向：**

> 纯 Python+Pygame 独立游戏 v3.0.0：自己写的排行榜总分模型、榜单缓存与离线队列、自适应音乐导演、真实 CC0 音效与核爆/Boss 分曲，还有手机内部分辨率缩放。Windows/安卓双端，欢迎试玩反馈。

---

## 7. 发布前检查清单（GitHub）

- [x] `version.txt` 改为 `3.0.0`，游戏内关于页版本号同步（运行时读取 `version.txt`）。
- [ ] 提交并推送 `main`，打 tag `v3.0.0`（Release 标签必须指向远端 main）。
- [ ] 上传 5 个资产：source zip、update zip（`000_` 前缀）、Windows 绿色 zip、NSIS exe、APK。
- [ ] Release 勾选 “Set as the latest release”。
- [ ] 确认 `scores` 表已执行明细列迁移（`rank_score`、`detail` 与索引）。
- [ ] 仓库 About / Topics / 官网或群链接更新。
- [ ] 置顶一条 Issue：`v3.0.0 反馈收集（机型/崩溃/建议）`。

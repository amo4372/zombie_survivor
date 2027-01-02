# 音频素材来源（v2.9.45 起）

游戏里的 82 个音效与 12 首配乐，从这一版起全部换成**真实录音 / 真实乐器演奏**的素材，
不再使用程序合成的占位音。所有素材均为 **CC0（公共领域）**，可商用、可修改、无需署名，
下面的清单仅作存档与溯源。

## 音乐（assets/music/）

| 游戏内文件 | 用途 | 原曲 / 作者 | 来源 |
|---|---|---|---|
| menu.ogg | 主菜单 | Tragic ambient main menu | OpenGameArt（CC0） |
| victory.ogg | 胜利 | Victory Theme for RPG | OpenGameArt（CC0） |
| gameover.ogg | 失败 / 结局 | Bleeding out | OpenGameArt（CC0） |
| school.ogg | 学校 | PS2 horror / mystery ambient theme | OpenGameArt（CC0） |
| street.ogg | 街道 | I swear I saw it — background track | OpenGameArt（CC0） |
| downtown.ogg | 市区 | EmptyCity: Background Music | OpenGameArt（CC0） |
| suburb.ogg | 郊区 | Juhani Junkala — Post Apocalyptic Wastelands（Loop Ready） | OpenGameArt（CC0） |
| nuclear.ogg | 核电站 | Factory ambiance | OpenGameArt（CC0） |
| boss.ogg | BOSS 战 | Juhani Junkala — Epic Boss Battle（Seamless Loop） | OpenGameArt（CC0） |
| horde.ogg | 尸潮 | Zombies Are Coming / Zombies' March | OpenGameArt（CC0） |
| tension.ogg | 紧张段 | Eyes in the Shadows（loop） | OpenGameArt（CC0） |
| race_urgency.ogg | 争分夺秒 | Chase | OpenGameArt（CC0） |

统一处理：44.1kHz 立体声、Vorbis q4、EBU 响度归一到 −18 LUFS（峰值 ≤ −2dB）。
标了 Loop 的曲子保留原曲无缝循环结构，不做淡入淡出。

## 音效（assets/sounds/）

| 类别 | 素材包 | 来源 |
|---|---|---|
| 枪械（手枪/步枪/霰弹/狙击） | Gunshot Sounds（cz / sks / shotty / mosin 实枪录音） | OpenGameArt（CC0） |
| 换弹 / 空仓 | Gun reload sounds（步枪换弹、霰弹上膛） | OpenGameArt（CC0） |
| 爆炸 / 空袭 | 25 CC0 bang / firework SFX | OpenGameArt（CC0） |
| 玻璃破碎 / 落石 / 金属撞击 | 75 CC0 breaking / falling / hit SFX | OpenGameArt（CC0） |
| 僵尸人声 | Zombies Sound Pack（24 段真人配音） | OpenGameArt（CC0） |
| BOSS / 小怪咆哮、攻击、死亡、脚步 | 80 CC0 creature SFX #2、CC0 Deep Monster Roar | OpenGameArt（CC0） |
| 护盾 / 等离子 / 传送 / 火箭 | Sci-Fi SFX | OpenGameArt（CC0） |
| 技能 / 拾取 / 连锁 / 金属 | 100 CC0 SFX、80 CC0 RPG SFX | OpenGameArt（CC0） |
| 冰霜 | Ice Spells | OpenGameArt（CC0） |
| 挥击风声 | Swishes Sound Pack | OpenGameArt（CC0） |
| 火焰 | Fire Crackling | OpenGameArt（CC0） |
| 时停 | Time Slow | OpenGameArt（CC0） |
| UI（点击/悬停/返回/错误） | Kenney Interface Sounds | kenney.nl（CC0） |
| 撞击 / 脚步 | Kenney Impact Sounds | kenney.nl（CC0） |
| 科幻枪械 / 力场 | Kenney Sci-Fi Sounds | kenney.nl（CC0） |
| 布料 / 金属扣 / 链条 | Kenney RPG Audio | kenney.nl（CC0） |
| 电子音 / 升级音 | Kenney Digital Audio | kenney.nl（CC0） |

统一处理：44.1kHz / 16bit / 单声道 PCM WAV，裁掉首尾静音、去直流、峰值归一到统一电平
（枪械 −3dB、爆炸 −2dB、人声 −4~6dB、UI −10~14dB），尾部 15ms 淡出消除爆点。

> 以上素材均为 CC0 1.0（Creative Commons Zero），允许商用与修改且无需署名；
> 本文件仅记录来源，供后续替换或追溯使用。

## v3.0.0 新增 / 派生音频

为增强导弹、核弹与集束炸弹的辨识度，以下文件由上表已署名的 CC0 真实录音**二次加工**
（降调、低通、变调加速、混音、限幅、淡出）得到，未引入新的外部版权素材，仍按 CC0 处理：

| 游戏内文件 | 加工来源 | 处理方式 |
|---|---|---|
| sounds/nuke_boom.wav | skill_airstrike.wav（cannon_02）+ explosion.wav（bang_05）+ NenadSimic《Muffled Distant Explosion》 | 降速降调（×0.68 / ×0.58）、低通 1400/600Hz、双轨混音；v3.0.0 再混入远处闷爆（低通 480Hz、×0.92 减速）作为 5.5s 低频长尾，尾部淡出、限幅 |
| sounds/explosion_small.wav | explosion.wav（bang_05） | 升调加速（×1.18）、低通 4200Hz、短淡出，约 0.75s，用于集束炸弹子炸弹 |
| sounds/shoot_smg.wav | shoot_rifle.wav（实枪录音） | 升调加速（×1.16）、带通 280–7000Hz、短淡出，约 0.34s，作为冲锋枪枪声 |
| sounds/missile_launch（逻辑名） | shoot_rocket.wav | 直接复用真实火箭发射录音 |
| sounds/missile_boom（逻辑名） | skill_airstrike.wav | 直接复用真实炮击/空袭爆炸录音 |

### 历史逻辑音效名别名（v3.0.0）

代码中近战挥砍/命中、手雷投掷与爆炸、受伤、金币/拾取、盾牌格挡、连锁、
EMP、榴弹、弩、狗吠等 30 余个历史逻辑名此前没有对应文件而被静默跳过。
v3.0.0 在 `assets.py::_SOUND_ALIAS` 中把它们映射到上表已有的真实 CC0 音效
（例如 `melee_swing→skill_dash`、`hurt→player_hurt`、`grenade_explode→explosion`、
`shield_block→hit_shield`），沿用目标音效的限流与增益，避免叠加爆音；
`dog_bark.wav` 已注册加载。后续若下载到更贴切的专属音效，只需把 wav 放进
`assets/sounds/` 并在 `ASSET_REGISTRY["sounds"]` 注册、把别名指向新键即可。

### 自适应音乐导演（v3.0.0）

- 核弹事件：`nuke_theme` 默认播放 `nuclear.ogg`（Factory ambiance，CC0）。
- Boss 战：按 Boss 原型把已有的 CC0 成品曲做差异化分配，映射表见
  `assets/music/boss_themes.json`（可自行增改，无需动代码）：
  机械/猎钩/执政/铁砧/王/守门 → `boss_classic`；虫族女王 → `horde`；
  泰坦 → `horde_classic`；伪神/使徒 → `nuclear`；龙 → `race`；
  白垩/模仿/变异/向 → `tension`（部分 Boss 按身份稳定轮换到 `ambient_dark` 压抑氛围）；
  未命中 → `default_pool` 曲池 `boss` / `boss` / `battle_a` 按 Boss 身份稳定选曲。
  列表型 value 与 `default_pool` 都支持，同一个 Boss 整场固定一首，不同 Boss 轮换，不会每帧跳曲。

### v3.0.0 第六轮：网络新下载的 CC0 成品素材（OpenGameArt）

以下素材为本轮从 OpenGameArt 新检索下载、转码后加入，均为 **CC0 1.0**，可商用/修改/随 AGPL 源码再分发：

| 游戏内文件 | 原曲 / 作者 | 来源页 | 处理 |
|---|---|---|---|
| music/battle_theme_a.ogg | Battle Theme A — cynicmusic | https://opengameart.org/content/battle-theme-a | MP3→Vorbis q4，−18 LUFS，约 95.9s，进入通用 Boss 曲池 |
| music/ambient_dark.ogg | Dark Cavern Ambient 001 — Paul Wortmann | https://opengameart.org/content/dark-cavern-ambient | OGG→Vorbis q4，−19 LUFS，120s 无缝氛围循环 |
| music/ambient_dark2.ogg | Dark Cavern Ambient 002 — Paul Wortmann | https://opengameart.org/content/dark-cavern-ambient | 同上，第二段变体循环 |
| sounds/nuke_boom.wav（低频层） | Muffled Distant Explosion — NenadSimic | https://opengameart.org/content/muffled-distant-explosion | 低通 480Hz、减速 ×0.92、混入核弹音作长尾（见上表） |

> 备注：检索中还发现 Matthew Pablo《Colossal Boss Battle Theme》等 **CC-BY 3.0** 优质 Boss 曲，
> 因需要在游戏内与本文件显式署名、且作者署名页有额外要求，暂未打入开源包；如后续启用，
> 必须在本文件与游戏“关于/鸣谢”中完整署名，并保留其许可链接。Mixkit 音效许可禁止把素材作为
> 独立素材/模板再分发，因此未纳入随源码发布的安装包。
- **替换为网络下载的真实音乐**：把曲目转成 `.ogg`（建议 44.1kHz 立体声、Vorbis q4），
  命名为 `boss_<BossId>.ogg` 放入 `assets/music/` 即自动优先使用；
  核弹曲命名为 `nuke_theme.ogg` 放入同目录即覆盖默认工业氛围曲。
  注意：从 Freesound / OpenGameArt / itch.io 下载时务必确认许可——CC0 可直接用；
  CC-BY 系列必须在本文件与游戏“关于/鸣谢”中署名作者；CC-BY-NC 不可用于商用发行。

> 程序化合成音（audio_synth.py）仅在对应真实音频文件缺失时作为兜底，
> 正常发行包内枪声/爆炸/音乐全部为上述真实素材或其派生件，不会覆盖真实录音。

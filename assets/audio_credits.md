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

# 二进制剧情系统 `.zsd` 格式说明（内部设计稿 v1）

> 状态：**内部开发中，未发布**。对应运行时包 `story_engine/`，编译器 `tools/zsd_compile.py`。
> 目标：把剧情文本、演出参数、分支逻辑从游戏代码里剥离；作者写 JSON 源，编译成玩家端只读的 `.zsd` 二进制。

---

## 1. 工作流

```
story_source/*.json   （作者维护的可读源，不进发布包）
        │  python3 tools/zsd_compile.py --dir story_source --outdir assets/story
        ▼
assets/story/*.zsd    （二进制剧情，随更新包/APK 发布）
        │  StoryPlayer.load_story_file(...)
        ▼
游戏内剧情 UI（后续接入 mix_story / 独立剧情界面）
```

- 运行时**只依赖标准库**（`struct/json/dataclasses/math`），不 import pygame，可无头测试，兼容 **Python 3.8.10（Win7 便携版）** 与安卓 Python 3.14。
- `.zsd` 是真正的二进制：魔数 `ZSD1`、小端、字符串表 + 长度前缀记录；不是把 JSON 改后缀。
- 编译器带静态校验：节点/选项/结局引用缺失、未知动作、起始节点不存在都会报错并以非零码退出。
- 查看二进制内容：`python3 tools/zsd_compile.py --inspect assets/story/xxx.zsd`。

---

## 2. JSON 源结构

```jsonc
{
  "meta": {
    "title": "剧情标题",
    "start": "node_id",
    "default_speed": 30,          // 打字机速度：字/秒
    "default_font_size": 22,
    "default_color": [236,236,236],
    "default_bounce_amp": 5,
    "portrait_dir": "assets/images/npc/",
    "audio_dir": "assets/audio/voice/",
    "bgm_dir": "assets/audio/music/"
  },
  "endings": [
    {"id":"truth", "title":"结局名", "desc":"结算文案",
     "tone": 3, "achievement":"truth_ending",
     "actions": [{"kind":"ending","key":"truth"}]}
  ],
  "nodes": [
    {
      "id": "n1",
      "speaker": "向某",
      "portrait": "xiang.png",          // 头像 key（相对 portrait_dir）
      "audio": "n1.ogg",                // 本句语音/音效
      "bgm": "ending",                  // 进入本句切换 BGM（空=不变）
      "font": "custom.ttf",             // 特殊字体 key/文件名（空=默认）
      "color": [255,96,96],             // 文字颜色；省略=默认色
      "font_size": 26,                  // 0=默认字号
      "speed": 42,                      // 本句打字速度；0=全局
      "skip_allowed": false,           // 是否允许全局跳过整段
      "bounce": true,                   // 文字是否跳动
      "bounce_amp": 8,                  // 跳动幅度（像素）；0=全局
      "auto_advance": false,             // 打完且无选项时是否自动推进
      "auto_hold": 2.4,                 // 自动推进停留秒数（0=等点击）
      "text": "台词正文……",
      "next": "n2",                     // 无选项时的下一节点；空=本段结束
      "ending": "truth",                // 本节点是某结局尾声（看完即结算）
      "show_condition": "",              // 进入条件，不满足沿 next 跳过
      "actions": [ /* 进入本节点执行一次 */ ],
      "choices": [
        {
          "text": "选项文字",
          "target": "n3",               // 目标节点；空=关闭/结束
          "condition": "flag:met_wang or flag:trust_wang", // 可选条件
          "enabled": true,
          "actions": [ /* 选择后执行 */ ]
        }
      ]
    }
  ]
}
```

### 2.1 选项与分支

- 每个节点可以有任意数量选项；选项按 `condition` 过滤（不满足的不显示）。
- **结局可以安插在任意对话中**：某个选项直接 `target` 到一个带 `ending` 的尾声节点，或选项动作里放 `{"kind":"ending","key":"xxx"}`，不必等到最后一个问题。
- 选项/进入动作可修改剧情状态：

| kind | 参数 | 作用 |
|---|---|---|
| `set_flag` | `key`，`text` 为 true/false（缺省 true） | 设置布尔标志 |
| `add_var` | `key`，`num` 增量（缺省 +1） | 数值变量（如疫苗数、信任值） |
| `heal` | `num` 治疗量 | 桥接游戏：全体回血 |
| `coin` | `num` 金币 | 桥接游戏：加金币 |
| `info` | `text` 提示 | 桥接游戏：浮字提示 |
| `buff` | `key`，`num` 时长 | 桥接游戏：施加 Buff |
| `ending` | `key` 结局 id | 立即结算结局 |
| `play_sound` / `set_bgm` / `set_portrait` | `key`/`text` | 演出资源回调 |

`set_flag/add_var` 是剧情内部状态；`heal/coin/info/buff/ending` 会通过
`action_to_game_effect()` 转成现有 `mix_story._apply_choice_effect` 认识的字典，
后续接入时无需重写游戏效果系统。

### 2.2 条件表达式（安全，不用 eval）

支持 `and/or/not` 与符号 `&& || !`，比较 `== != > < >= <=`，括号与优先级。

- `flag:met_wang`：布尔标志；裸写 `met_wang` 等价（先查变量再查标志）。
- `var:vaccine >= 2`：数值变量比较。
- `flag:a or flag:b and not flag:c`（`and` 优先于 `or`，可用括号）。
- 空表达式恒为真；表达式语法错误按“不满足”处理，避免卡死，并应在编译期/日志暴露。

---

## 3. 二进制布局（v1，小端）

```
偏移  字段                类型/长度
0     magic               4B  "ZSD1"
4     format_version      u16 (=1)
6     header_flags        u16 保留
8     node_count          u32
12    ending_count        u32
16    meta_length         u32
20    string_table_offset u32
24    string_count        u32
28    meta JSON           meta_length B（UTF-8）
…     节点记录 ×N：u32 record_length + node_body
…     结局记录 ×E：u32 record_length + ending_body
…     字符串表：u32 count；每项 u32 byte_len + UTF-8（第 0 项为空串）
```

**node_body**（顺序固定，记录整体带长度，便于前向兼容跳过未知尾部）：

```
u32 id, speaker, portrait, audio, bgm, font
u8  color_on; u8 r,g,b
u16 font_size
f32 speed
u8  flags(bit0 允许跳过 / bit1 跳动 / bit2 自动推进)
f32 bounce_amp, auto_hold
u32 text, next, ending, show_condition
u16 action_count; action[]
u16 choice_count; choice[]
```

**action**：`u8 kind; u32 key; u32 text; f64 num`
**choice**：`u32 text; u32 target; u32 condition; u16 action_count; action[]; u8 enabled`
**ending_body**：`u32 id; u32 title; u32 desc; u8 tone; u32 achievement; u16 action_count; action[]`

字符串全部进入字符串表，字段只存 u32 下标，避免重复长文本膨胀。

---

## 4. 播放器 API（`story_engine.player.StoryPlayer`）

```python
player = StoryPlayer(story, hooks={
    "on_node":      lambda n: ...,   # 进入节点（演出参数都在 n 上）
    "on_speaker":   lambda name: ...,
    "on_portrait":  lambda key: ...,
    "on_audio":     lambda key, kind: ...,   # kind: voice/sfx
    "on_bgm":       lambda key: ...,
    "on_effect":    lambda a: game._apply_choice_effect(action_to_game_effect(a)),
    "on_ending":    lambda e: game._record_ending(e.id),
    "on_finish":    lambda ending_id: ...,
})
player.start("start")

player.update(dt)          # 每帧：打字机/自动推进/跳动计时
player.visible_text       # 当前已打出的文字
player.text_complete
player.bounce_offset()    # 跳动纵向偏移（像素），UI 绘制时叠加 y
player.available_choices()
player.choose(index)
player.advance()          # 点击：先补全，再推进/结算
player.complete_text()
player.skip_scene()       # 全局跳过；遇选项或禁跳节点停下
player.to_state() / player.load_state(state)
```

存档只保存 `current/flags/vars/visited/finished/ending_id/elapsed`；
读档后默认显示当前句全文，避免打字机停在半行。

---

## 5. 后续接入 TODO（等需求确认）

- [ ] 新增剧情界面渲染（头像、说话人名牌、打字机、跳动/颜色/字号/字体、选项按钮），
      支持同屏多人时的归属（谁触发、谁操作），并兼容 90° 旋转视口。
- [ ] `mix_story` 的 `_start_intro_dialogue / _final_dialogue / _boss_dialogue`
      改为优先加载 `.zsd`，旧 `dialogue.py` 数据保留为回退。
- [ ] 音频资源实际放入 `assets/audio/voice/`，头像放入 `assets/images/npc/`，
      并接入 `assets.py` 的加载/缓存与安卓打包。
- [ ] 剧情标志/变量写入存档（`data/savegame.zss` 或 session），支持“不同选择不同结局线”的跨局记录。
- [ ] 结局页（结算统计 + 成就）与现有 `_record_ending` 打通。
- [ ] 可视化编辑器（可选）：JSON 源 → 表单/节点图编辑 → 一键编译 `.zsd`。

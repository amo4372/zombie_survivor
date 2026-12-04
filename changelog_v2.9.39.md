# v2.9.39 — 预瞄圈/投掷落点全部回归玩家实体坐标，修掉颜色崩溃

## 严重问题

- **`ui_pkg/fx.py` 颜色崩溃（每帧刷 EXCEPTION）**：`DeathAura.draw` 里
  `ring_color = tuple(int(c * ...) for c in self.color[:3])` 假设颜色每通道是数字。
  敌人颜色可能来自 mod / 模板 / 外部赋值，实际会是字符串（`'red'`）或嵌套序列
  （`((r,g,b), a)`），`c * float` 直接抛
  `TypeError: can't multiply sequence by non-int of type 'float'`，整帧渲染中断。
  现在统一由 `_rgb()` 兜底：字符串走命名色解析、嵌套序列自动下钻、越界/浮点夹紧取整，
  并同时用于 `DeathAura / Particle / FloatingText / DamageNumber / SlashArc`。

## 范围圈 / 预瞄圈 / 投掷落点（严格按玩家实体位置）

- **根因一：预瞄用错缩放。** `_draw_playing_core` 在世界层算好 `scale = base*zoom`
  后，HUD 段落又把局部变量 `scale` 恢复成 `_ui_scale`，而预瞄/范围圈在 HUD 段落**之后**
  绘制 —— zoom < 1 时预瞄圈按「世界坐标 × 1.0」算屏幕位置，整圈飞出屏幕，
  表现就是「范围圈直接消失看不到」。新增 `_world_scale` 专供世界层预览使用。
- **根因二：按钮层重复画预瞄。** `SkillCaster.draw` 内部还会再画一次预瞄，用的是
  caster 缓存的 `camera_x/camera_y`（无 zoom、无锚点、无分屏 ox）。分屏时 P2 按钮
  由 `_draw_touch_controls_split` 画在**全屏**上，于是 P2 的整条预瞄线落进左半屏
  （P1 视口）。现已移除按钮层预瞄，预瞄只在各视口内由 `_draw_playing_core` 绘制。
- **P1 触控预瞄补齐**：`_draw_playing_core` 的 P1 分支此前被 `control_mode == KEYBOARD`
  限制，触控 P1 只能依赖按钮层那份错误绘制。现已放开，键盘/触控同一套绘制。
- **P2 QTE 打断点**改用 `screen_to_world`（含 zoom 与右半屏 ox），不再手算 `camera2.x`。
- **P2 控件数据填充**统一走 `view_params_for(p2)`，不再写死 `camera2.x/y`。
- **移除了 update 阶段的多层冲击波 blit**：它用 `self.camera.x/self.scale` 直接在
  渲染流程之外往 `screen` 上糊 6 个 Surface（位置错、白掉上一帧、低端机掉帧），
  改由粒子表现。

## 投掷与预期不符（速度与飞行时间不同源）

各投掷入口把 `speed` 和 `timer` 写成了不同数字，落点 = 目标距离 × (timer / 反推时间)：

| 入口 | 旧 speed / timer | 实际飞行距离 |
| --- | --- | --- |
| `_throw_grenade`（P1 短按） | 400 固定 / 0.42 | 永远 168 单位 |
| `_throw_grenade_aimed`（P1 瞄准） | dist/0.42 / 1.2 | 2.86 × 目标距离 |
| `_throw_skill_grenade`（P1 技能） | dist/0.22 / 0.22 | 正确 |
| `_throw_skill_grenade_p2`（P2 技能） | dist/0.26 / 1.1 | 4.23 × 目标距离 |
| `_throw_p2`（P2 投掷） | dist/1.2 / 1.2 | 距离正确但比 P1 慢 3 倍 |

新增 `zombie_pkg/grenade_math.py`：`flight_velocity(玩家实体坐标 → 目标世界点)`
统一反推速度并返回配套 `timer`，全部投掷入口（含 P1 技能手雷、P2 技能手雷、P2 投掷物）
改为同一口径，飞行时间统一 0.42s，落点严格等于预瞄点；键鼠投掷超出射程时按
`throwable_max_dist` 夹紧。P1 手雷技能短按也不再写死 350（改为技能最大射程/预瞄值）。

## 其他

- `Config` 补 `hud_bars` 默认字段并做结构校验：此前 `Config.load()` 每次都在
  `self.hud_bars = data.get(...)` 抛 `AttributeError`，日志刷
  `[ERROR] 配置加载失败: 'Config' object has no attribute 'hud_bars'`，
  且该行之后的 `mp_room_cfgs`（多人房间配置）被整体跳过。
- 王车易位仍允许伪神位移（新增回归断言，40 秒模拟中每 12s 一次大位移）。
- 新增 `tests/smoke_v2939.py`（31 项）：落点精确性、颜色兜底、预瞄归属与 zoom 下
  真实像素位置、王车易位位移、Config 缺字段加载。
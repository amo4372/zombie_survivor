# v2.10.4 — 联机整屏视角 / 子弹镜像崩溃 / 局内聊天可发送

## 修复

1. **客户端一看见主机子弹就崩** → `AttributeError: '_NetProj' object has no attribute 'draw'`。
   主机子弹同步到客户端后被包成轻量对象 `_NetProj`（只带位置/速度/颜色），但渲染层照常遍历 `game.projectiles` 调 `proj.draw(...)`，这个类压根没有 `draw`。
   - 给 `_NetProj` 补上真正的 `draw()`：曳光短线 + 弹头点，带屏幕外裁剪；
   - 渲染层同时对"没有 draw 的对象"做兜底跳过，以后任何镜像对象都不会再把整局渲染打断。

2. **电脑当房主时被画成同屏双人分屏，并且直接崩** → `TypeError: 'NoneType' object is not subscriptable`（`c2["joystick"]`）。
   联机主机会给每个远端玩家创建 `player2/player3…`，而渲染层只看 `is_multiplayer_active()`（= 有 player2）就切左右分屏；可 `p2_controls` 这套触控控件只有**同屏双人**才会创建，于是分屏里 P2 的控件是 `None`。
   - 新增 `uses_split_screen()`：只有"同屏双人"才分屏，联机一律整屏看自己的视角；
   - 分屏触控绘制在 `p2_controls` 缺失时安全返回；P2 的格挡摇杆/CD 环也只画同屏双人；
   - 全屏触控控件改为"非分屏就画"（联机安卓端不再丢摇杆）；
   - 主机端不再重复画远端玩家的彩色圆点（远端已经是真实 Player，血条/名字由世界渲染负责，之前是重叠重影）。

3. **游戏里发不出消息** → 局内聊天框从来没接过输入事件：`net_text_pump()` 只在大厅和选人页调用，局内键入的字符进不了 `net_chat_draft`，点"发送"发出去的是空串。
   - `_draw_net_hud` 每帧调用 `net_text_pump()`：系统输入法（TEXTINPUT）、退格、回车都生效；
   - 发送/回车后自动失焦并收起输入法，`net_field` 不再一直挂着吃掉 WASD/技能热键；
   - 空白消息不发送（避免脏数据刷屏）。

## 测试

- 新增 `tests/smoke_v2104.py`（25 项，真实 socket 回环 + 真实渲染）：
  - 2 名人类开赛后 `uses_split_screen()` 为 False、渲染确实没走分屏、`p2_controls` 为 None 也不崩；
  - 同屏双人仍必须分屏（防止把原有功能改坏）；
  - `_NetProj.draw()` 可调用、快照里的子弹解析为 `_NetProj`、客户端渲染不崩；
  - 局内 TEXTINPUT → 草稿 → 回车发送 → 自己与对方聊天记录都能看到；空白消息被拦；输入框聚焦时热键不触发。
- 回归：`smoke_net_v2100.py` 51 项、`smoke_v2103.py` 39 项、`smoke_v2102.py` 18 项、`smoke_v2946.py` 17 项、`smoke_v287.py` 27 项全绿；主程序运行时冒烟通过。

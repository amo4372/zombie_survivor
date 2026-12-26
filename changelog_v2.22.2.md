# v2.22.2 更新日志（内部）

## 一、严重 Bug：安卓启动即崩（ModuleNotFoundError: surf_cache）

- 根因：`surf_cache.py` 在项目根目录、被 `game_core / draw_ui / ui_pkg / lighting` 等十几处
  顶层 `import surf_cache` 依赖，但 `build_release.py` 的 `ESSENTIAL_FILES` 白名单里没有它 →
  更新包（以及据此打出的 APK）不带这个文件。桌面从源码跑正常，安装包一启动就崩。
- 修复：`build_release.py` 增加**根目录 .py 兜底自动收录**（排除 `smoke_*/regression_*/build_*/generate_*/release_via_api` 等开发脚本）。
  以后新增模块不用再手动改白名单，杜绝"桌面能跑、安卓闪退"这一类漏打包。
- 顺带补齐了同类漏包：`keybind.py`（按键映射，v2.22.0 新增）。

## 二、同屏多人：P3 / P4 可单独启用或禁用

- 多人配置页底部新增「P3：启用/禁用」「P4：启用/禁用」两个按钮。
- 选择持久化在 `config.slot_enabled`；关闭的槽位本局不创建玩家实体，2×2 网格里整格留空。
- 人数分配随开关自动收敛（关 P4 → 三人局；关 P3 留 P4 → 三人局但空的是左下格）。
- `local_human_count()` 改为按「实际参战槽位数」计算，视口/触控/渲染全部跟随。

## 三、工程

- `local_human_count()` 计数来源统一到 `enabled_slots()`，不再各模块各算一套。

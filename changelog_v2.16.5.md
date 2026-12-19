# v2.16.5 更新日志

## 平台化：一套代码跑 源码 / 安卓 / Windows exe

- 新增 `platform_utils.py`，把「我是谁、资源在哪、存档写哪、怎么重启」集中管理：
  - `is_android()` / `is_frozen()` / `code_root()` / `data_root()` / `restart_command()`
  - 修掉 PyInstaller 打包后**资源全部丢失**的问题：`game_core` 原来只按
    `dirname(sys.executable)` 找 assets，而 PyInstaller 6 把资源放在 `_internal\`，
    结果启动后「缺失资源 222 项」、全是占位图。现在资源根与存档根彻底分开：
    资源走 `code_root()`，存档/日志/数值库仍固定在 exe 同级 `data\`。
- `main.py` 启动最早期调用 `apply_frozen_cwd()`：exe 双击时 cwd 可能是别处，
  不切目录会导致 `assets/...` 相对路径全断、日志写到莫名其妙的位置。

## 热更新 / 重启适配三种形态

- **Android 启动器**：`restart_game()` 不再 `os.execv`（安卓上没有独立解释器进程，
  同进程二次 `Py_Initialize` 会 SIGABRT），改为写 `filesDir/restart_requested.txt`，
  由 Java 侧看门狗冷启动新进程。
- **Windows exe**：重启改为重新执行 exe 自身（原来会错误地拼 `main.py` 参数）。
- **独立程序版禁热更新**：代码已经打进 exe，覆盖 `.py` 无效还会写坏安装目录。
  现在 `check_for_updates()` 直接给出「请到 GitHub Releases 下载新版 exe」提示，
  `extract_and_apply_update()` 也拒绝落盘。
- `boot_guard.restart()` 统一改走 `updater.restart_game()`，不再自己 `execv`。

## 打包套件（新增）

- `packaging/pyinstaller/zombie_survivor.spec`：onedir 出包（不用 onefile，
  否则每次启动都要解压几十 MB），`console=False`，关 UPX（避免杀软误报），
  不打包 numpy / onnxruntime（可选依赖，缺失自动回退，省 100MB+）。
- `packaging/pyinstaller/build_windows.bat`：Windows 一键出包 + 压 zip。
- `packaging/pyinstaller/zombie_survivor.ico`：血月 + 幸存者剪影图标（多尺寸）。
- `.github/workflows/windows-exe.yml`：GitHub Actions 在 `windows-latest` 上出包，
  tag 触发时自动挂到同名 Release，手动触发可取 artifact。
- 本机已用同一份 spec 跑通 Linux onedir 验证（资源 117/117、音效 82/82、
  音乐 23/23、缺失 0 项；存档正确落在 exe 同级 `data/`）。

## 测试

- 新增 `tests/smoke_v2165.py`（27 项）：三形态识别、Android 重启标记、
  frozen 重启 argv、frozen 拒绝热更新、PyInstaller 5/6 两种资源布局、
  `boot_guard` 重启链路、打包清单与版本号。
- 历史套件 v2.16.4(17) / v2.16.3(35) / v2.16.2(45) / v2.15.4(54) / v2.15.2(9) /
  v2.15.1(18) / v2.15.0(38) / v2.14.0(74) / v2.13.0(38) 全绿。

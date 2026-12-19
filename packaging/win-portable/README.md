# Windows 绿色版（在 Linux 上产出）

这套东西解决的问题：**Linux 上没法用 PyInstaller 打 Windows exe**（PyInstaller 会把当前系统的
Python 解释器和扩展原样塞进包里，交叉不了），但我们仍然可以在 Linux 上做出一个「解压即玩」的
Windows 包——只是形态是文件夹，不是单文件。

## 组成

| 部件 | 来源 | 说明 |
| --- | --- | --- |
| `python/` | NuGet `python/3.12.10` | 官方 Windows x64 CPython，自带全套标准库（含 sqlite3、ssl） |
| `python/Lib/site-packages/pygame/` | PyPI `pygame 2.6.1` cp312 win_amd64 | 官方轮子，自带 SDL2 / SDL2_mixer / SDL2_ttf 等 DLL |
| `ZombieSurvivor.exe` | `launcher.c` + `zig cc -target x86_64-windows-gnu` | 73KB GUI 启动器：切工作目录 → 拉起 `python\pythonw.exe main.py` |
| 其余 | 仓库 | `main.py`、`assets/`、`mods/` 等，与热更新包内容一致 |

启动器用 `-Wl,/subsystem:windows` 链成 GUI 子系统，运行时不会弹黑框；游戏退出后启动器才退出，
不会在任务管理器里留僵尸进程。

## 用法

```bash
bash packaging/win-portable/build_portable.sh [输出目录]
```

需要网络（nuget.org / pypi.org）与 `pip install ziglang`（脚本会自动装）。

## 已知限制

- 不是单文件：一个文件夹，约 125MB，压缩后 ~70MB。
- 首次运行会在同级 `data/` 建存档。
- 不内置 numpy / onnxruntime；RL 僵尸 AI 会自动回退到规则 AI（与手机端一致）。
- 若要真正的单文件 exe，还是需要在 Windows 上跑 `packaging/pyinstaller/build_windows.bat`，
  或走 `windows-exe.workflow.yml` 的 GitHub Actions 模板。

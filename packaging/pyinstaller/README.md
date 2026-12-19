# 丧尸幸存者 · Windows 独立程序（exe）打包

目标：把游戏打成**一个文件夹里双击就能玩**的 Windows 程序，玩家不需要装 Python。

```
ZombieSurvivor\
├─ ZombieSurvivor.exe        ← 双击这里
└─ _internal\                ← 依赖 + assets（PyInstaller 6 布局，别删）
   ├─ assets\
   └─ ...
```

存档写在 `ZombieSurvivor.exe` 同级的 `data\`（`platform_utils.data_root()`），
换新 exe 不会丢档。

## 一、在 Windows 上一键打包

```bat
:: 仓库根目录执行
packaging\pyinstaller\build_windows.bat
```

脚本会：建虚拟环境 → 装 `pygame` + `pyinstaller` → 按 spec 出包 →
把 `dist\ZombieSurvivor\` 压成 `ZombieSurvivor-windows-x64.zip`。

产物：`dist\ZombieSurvivor\ZombieSurvivor.exe`

## 二、用 GitHub Actions 云端出包（本机没有 Windows 时）

先把这个 workflow 放到位（PAT 没有 `workflow` 权限时提交不了，所以留在包里手动装）：

```bat
mkdir .github\workflows
copy packaging\pyinstaller\windows-exe.workflow.yml .github\workflows\windows-exe.yml
```

推一个 `v*` tag（或 Actions 里手动 Run workflow），`.github/workflows/windows-exe.yml`
会在 `windows-latest` 上自动：

1. 装 Python 3.12 + pygame + pyinstaller
2. 跑 spec 出 onedir
3. 上传 `ZombieSurvivor-windows-x64.zip` 为 artifact
4. 如果这次是 tag 触发，顺手挂到对应的 GitHub Release 上

## 三、手动等价命令

```bat
python -m venv .venv
.venv\Scripts\activate
pip install pygame pyinstaller
pyinstaller packaging\pyinstaller\zombie_survivor.spec --noconfirm
```

## 四、几个改不动的约定（改代码前先读）

| 约定 | 位置 | 说明 |
|---|---|---|
| 资源根判定 | `platform_utils.code_root()` | frozen 下是 `_internal\`（PyInstaller 6）或 exe 旁（5.x） |
| 启动切 cwd | `platform_utils.apply_frozen_cwd()` | `main.py` 最早期调用，否则 `assets\...` 全找不到 |
| 存档根 | `platform_utils.data_root()` | frozen 下固定 exe 同级，绝不进 `_internal\` |
| 重启 | `updater.restart_game()` | frozen 下重开 exe 自身；Android 下写重启标记交给 Java |
| 热更新 | `updater.check_for_updates()` | frozen 下**直接拒绝**并提示去 Releases 下新版（代码在 exe 里，覆盖 .py 无效） |

## 五、已知注意点

- `console=False`：没有控制台窗口。报错看 `game_log.txt` / `data\game_error.log`。
- 不要用 onefile：这游戏体积大，onefile 每次启动都要解压几十 MB。
- 不打包 `numpy` / `onnxruntime`：都是可选依赖，缺失会自动回退（体积省 100MB+）。
- UPX 关闭：压过的 exe 容易被杀软误报。
- 首次运行会在 `data\` 下自动建 `game_data.db`（数值库），这是正常现象。

丧尸幸存者 Windows 绿色版（解压即玩）
=================================================

一、怎么玩
  解压到一个**没有中文、没有空格**的目录（例如 D:\Games\ZombieSurvivor），
  双击 ZombieSurvivor.exe 即可。

  如果杀毒/安全软件提示，请把整个文件夹加入白名单——
  这是"自己带的 Python 运行时"被误判，不是病毒。

二、这套包为什么不是 exe 单文件
  这次的 Windows 包是在 Linux 机器上做出来的：PyInstaller 必须在
  Windows 上运行，所以改用另一条路线——
    · 官方 Windows 版 CPython 3.12（NuGet 发行版）
    · 官方 pygame Windows 轮子（2.6.1 / cp312 / win_amd64）
    · 自写启动器 ZombieSurvivor.exe（zig cc 交叉编译，PE32+ GUI）
  启动器做的事：把工作目录切到自己所在目录 → 启动
  python\pythonw.exe main.py。所以它是"便携版"，不是单文件，
  但同样是双击即玩、不依赖系统里的 Python。

三、目录说明
  ZombieSurvivor.exe        启动器（双击这个）
  main.py / game.py / ...   游戏本体（与热更新包里的代码完全一致）
  assets\                   图片 / 音效 / 音乐
  python\                   随身 Python 3.12 + pygame
  data\                     你的存档、设置、记录（第一次运行后生成）
  mods\                     模组

四、存档与迁移
  存档在 data\ 下。换电脑只拷 data\ 就行。
  和 Android 版存档互相独立（安卓存档在 App 私有目录里）。

五、常见问题
  · 双击没反应：确认是完整解压（不要在压缩包里直接双击）；
    再看目录里有没有 python\pythonw.exe。
  · 提示缺 DLL：装一次微软 VC++ 2015-2022 运行库(x64)。
  · 想自己重新打包 exe：见目录里的 packaging\pyinstaller\ 套件，
    在自己 Windows 上跑 build_windows.bat，或走 GitHub Actions 模板。

六、版本
  见包内 version.txt（当前 v2.16.6）

丧尸幸存者 Windows 版（安装版 / 绿色版通用说明）
=================================================

一、怎么装、怎么玩
  安装版：双击 ZombieSurvivor-Setup-vX.Y.Z.exe，一路下一步即可。
    · 默认装到 %LOCALAPPDATA%\Programs\ZombieSurvivor，当前用户目录，
      不写系统目录、不需要管理员权限、不弹 UAC；
    · 会自动建开始菜单项，桌面快捷方式可选；
    · 卸载走「设置 → 应用 → 丧尸幸存者」，或开始菜单里的卸载项。
  绿色版：解压到任意目录（例如 D:\Games\ZombieSurvivor），双击
    ZombieSurvivor.exe 即可；卸载就是删文件夹。

  如果杀毒/安全软件提示，请把整个文件夹加入白名单——
  这是"自己带的 Python 运行时"被误判，不是病毒。

二、这套包为什么不是 PyInstaller 单文件
  这个包是在 Linux 机器上做出来的：PyInstaller 必须在 Windows 上运行，
  所以改用另一条路线——
    · 官方 Windows 版 CPython 3.12（NuGet 发行版）
    · 官方 pygame Windows 轮子（2.6.1 / cp312 / win_amd64）
    · 自写启动器 ZombieSurvivor.exe（zig cc 交叉编译，PE32+ GUI，
      内嵌图标与版本信息）
  启动器做的事：把工作目录切到自己所在目录 → 启动
  python\pythonw.exe main.py。所以它自带运行时，不依赖系统里的 Python。

三、目录说明
  ZombieSurvivor.exe        启动器（双击这个）
  Uninstall.exe             卸载程序（安装版才有）
  main.py / game.py / ...   游戏本体（与热更新包里的代码完全一致）
  assets\                   图片 / 音效 / 音乐
  python\                   随身 Python 3.12 + pygame
  data\                     你的存档、设置、记录（第一次运行后生成）
  mods\                     模组
  tools\map_editor_standalone.py   独立地图编辑器（导出 .zmap 给游戏用）

四、存档与迁移
  存档在 data\ 下。换电脑只拷 data\ 就行。
  和 Android 版存档互相独立（安卓存档在 App 私有目录里）。

五、常见问题
  · 双击没反应：确认是完整解压（不要在压缩包里直接双击）；
    再看目录里有没有 python\pythonw.exe。
  · 提示缺 DLL：装一次微软 VC++ 2015-2022 运行库(x64)。
  · 安装版想换位置：安装时改路径即可；卸载会连 data\（存档）一起删掉，
    要留存档请先备份 data\ 目录。

六、版本
  见包内 version.txt。

/*
 * 丧尸幸存者 · Windows 启动器（无控制台窗口）
 *
 * 作用：把自己所在目录当工作目录，启动同目录下的
 *        python\pythonw.exe main.py
 * 为什么不用 PyInstaller：PyInstaller 必须在 Windows 上跑；
 * 这个启动器在 Linux 上用 zig cc 交叉编译成 PE，配合官方 Windows 版
 * CPython + pygame wheel，就能在 Linux 上直接把 Windows 绿包做出来。
 */
#define UNICODE
#define _UNICODE
#include <windows.h>

static void dir_of(wchar_t *path) {
    wchar_t *p = wcsrchr(path, L'\\');
    if (p) *p = 0;
}

int WINAPI WinMain(HINSTANCE hInst, HINSTANCE hPrev, LPSTR cmdLine, int nShow) {
    (void)hInst; (void)hPrev; (void)cmdLine; (void)nShow;

    wchar_t exeDir[MAX_PATH];
    if (!GetModuleFileNameW(NULL, exeDir, MAX_PATH)) {
        MessageBoxW(NULL, L"无法获取程序所在目录。", L"丧尸幸存者", MB_ICONERROR);
        return 1;
    }
    dir_of(exeDir);
    SetCurrentDirectoryW(exeDir);

    wchar_t pyPath[MAX_PATH];
    wchar_t scriptPath[MAX_PATH];
    wchar_t cmdBuf[4096];

    // 优先级：python\pythonw.exe（无控制台）> python\python.exe
    wsprintfW(pyPath, L"%s\\python\\pythonw.exe", exeDir);
    if (GetFileAttributesW(pyPath) == INVALID_FILE_ATTRIBUTES) {
        wsprintfW(pyPath, L"%s\\python\\python.exe", exeDir);
    }
    wsprintfW(scriptPath, L"%s\\main.py", exeDir);
    wsprintfW(cmdBuf, L"\"%s\" \"%s\"", pyPath, scriptPath);

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    ZeroMemory(&pi, sizeof(pi));

    if (!CreateProcessW(pyPath, cmdBuf, NULL, NULL, FALSE,
                        0, NULL, exeDir, &si, &pi)) {
        MessageBoxW(NULL,
                    L"启动失败：\n\n"
                    L"1. 请确认压缩包是完整解压出来的（不要直接在压缩包里双击）\n"
                    L"2. 目录里应该有 python\\pythonw.exe 和 main.py\n"
                    L"3. 如果被杀毒软件拦过，请把整个文件夹加入白名单\n",
                    L"丧尸幸存者", MB_ICONERROR);
        return 1;
    }

    // 等游戏退出后再结束自己，避免任务管理器里残留进程
    WaitForSingleObject(pi.hProcess, INFINITE);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    return 0;
}

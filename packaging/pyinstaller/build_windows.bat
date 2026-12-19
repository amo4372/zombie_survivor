@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title 丧尸幸存者 · Windows 打包

rem 在仓库根目录执行：packaging\pyinstaller\build_windows.bat
cd /d "%~dp0..\.."

echo [1/5] 检查 Python...
where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 没找到 python，请先安装 Python 3.10+ 并勾选 Add to PATH
    pause
    exit /b 1
)
python -c "import sys;print('  Python', sys.version.split()[0])"

echo [2/5] 创建/复用虚拟环境 .venv ...
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || goto :fail
)
call ".venv\Scripts\activate.bat"

echo [3/5] 安装依赖（pygame + pyinstaller）...
python -m pip install --upgrade pip >nul
python -m pip install "pygame>=2.5" "pyinstaller>=6.0" || goto :fail

echo [4/5] PyInstaller 出包（onedir）...
python -m PyInstaller packaging\pyinstaller\zombie_survivor.spec --noconfirm --clean || goto :fail
if not exist "dist\ZombieSurvivor\ZombieSurvivor.exe" goto :fail

echo [5/5] 压缩为 zip ...
set "VER="
if exist "version.txt" set /p VER=<version.txt
if "%VER%"=="" set "VER=dev"
powershell -NoProfile -Command "if (Test-Path 'ZombieSurvivor-windows-x64.zip') { Remove-Item 'ZombieSurvivor-windows-x64.zip' }; Compress-Archive -Path 'dist\ZombieSurvivor\*' -DestinationPath 'ZombieSurvivor-windows-x64.zip' -CompressionLevel Optimal"

echo.
echo ============================================
echo  打包完成
echo    目录：dist\ZombieSurvivor\
echo    程序：dist\ZombieSurvivor\ZombieSurvivor.exe
echo    压缩：ZombieSurvivor-windows-x64.zip  (v%VER%)
echo ============================================
echo  （存档会写在 exe 同级 data\ 下，换新 exe 不丢档）
pause
exit /b 0

:fail
echo.
echo [失败] 上一步出错，请把上面的报错贴出来。
pause
exit /b 1

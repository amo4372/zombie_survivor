/* ============================================================================
 * 丧尸幸存者 · Windows 单文件安装程序（NSIS 3）
 *
 * 由 packaging/win-portable/build_installer.sh 调用：
 *   makensis -DPAYLOAD=<绿色版目录> -DOUTFILE=<输出 exe> -DAPP_VER=<版本> installer.nsi
 *
 * 设计取舍：
 *   · 装到 %LOCALAPPDATA%\Programs\ZombieSurvivor（当前用户目录），
 *     RequestExecutionLevel user —— 全程不弹 UAC，也不需要管理员；
 *   · 游戏要往自己目录写存档 / 更新缓存，装在 Program Files 会被 UAC 虚拟化挡住，
 *     所以选当前用户目录（VS Code、Discord 也是这个路子）；
 *   · 带「应用和功能」卸载项、开始菜单、可选桌面快捷方式，卸载器一并写入。
 * ========================================================================== */
Unicode true
SetCompressor /SOLID lzma
SetCompressorDictSize 32
SetDatablockOptimize on
CRCCheck on
XPStyle on

!ifndef APP_VER
  !define APP_VER "0.0.0"
!endif
!ifndef PAYLOAD
  !error "缺少 -DPAYLOAD=<绿色版目录>"
!endif
!ifndef OUTFILE
  !define OUTFILE "ZombieSurvivor-Setup-${APP_VER}.exe"
!endif

!define APP_NAME      "丧尸幸存者"
!define APP_FULLNAME  "丧尸幸存者 Zombie Survivor"
!define APP_EXE       "ZombieSurvivor.exe"
!define APP_PUB       "静默档案 · Silent Archive"
!define APP_KEY       "Software\Microsoft\Windows\CurrentVersion\Uninstall\ZombieSurvivor"
!define APP_REG       "Software\ZombieSurvivor"

Name "${APP_FULLNAME} ${APP_VER}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\ZombieSurvivor"
InstallDirRegKey HKCU "${APP_KEY}" "InstallLocation"
RequestExecutionLevel user
BrandingText "${APP_PUB}"
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${APP_VER}.0"
VIAddVersionKey /LANG=2052 "ProductName"     "${APP_FULLNAME}"
VIAddVersionKey /LANG=2052 "FileDescription" "${APP_FULLNAME} 安装程序"
VIAddVersionKey /LANG=2052 "FileVersion"     "${APP_VER}"
VIAddVersionKey /LANG=2052 "ProductVersion"  "${APP_VER}"
VIAddVersionKey /LANG=2052 "CompanyName"     "${APP_PUB}"
VIAddVersionKey /LANG=2052 "LegalCopyright"  "${APP_PUB}"

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"

!define MUI_ICON   "zombie_survivor.ico"
!define MUI_UNICON "zombie_survivor.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立刻启动 ${APP_NAME}"
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\README-运行说明.txt"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "查看运行说明"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!define MUI_WELCOMEPAGE_TITLE "${APP_FULLNAME}"
!define MUI_WELCOMEPAGE_TEXT "这是一个末日尸潮生存射击游戏，装完即玩，不需要另外装 Python 或其它运行库。$\r$\n$\r$\n安装位置在当前用户目录下（不写系统目录、不需要管理员权限），卸载时存档与日志会一起清掉。$\r$\n$\r$\n点击「下一步」继续。"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "SimpChinese"

; ---------------------------------------------------------------- 安装
Section "游戏本体（必需）" SEC_CORE
  SectionIn RO
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File /r "${PAYLOAD}\*"

  ; 卸载器 + 卸载信息
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr   HKCU "${APP_KEY}" "DisplayName"     "${APP_FULLNAME}"
  WriteRegStr   HKCU "${APP_KEY}" "DisplayVersion"  "${APP_VER}"
  WriteRegStr   HKCU "${APP_KEY}" "Publisher"       "${APP_PUB}"
  WriteRegStr   HKCU "${APP_KEY}" "DisplayIcon"     "$INSTDIR\${APP_EXE},0"
  WriteRegStr   HKCU "${APP_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr   HKCU "${APP_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr   HKCU "${APP_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${APP_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${APP_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${APP_KEY}" "EstimatedSize" "$0"

  WriteRegStr HKCU "${APP_REG}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${APP_REG}" "Version"    "${APP_VER}"
SectionEnd

Section "开始菜单快捷方式" SEC_SM
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" \
                 "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "${APP_FULLNAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe" "" \
                 "$INSTDIR\Uninstall.exe" 0
SectionEnd

Section /o "桌面快捷方式" SEC_DESK
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" \
                 "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "${APP_FULLNAME}"
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_CORE} "游戏本体、随身运行时与运行说明，约 250 MB。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_SM}   "在开始菜单建一个「丧尸幸存者」文件夹（含卸载入口）。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_DESK} "在桌面放一个启动图标。"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

; 覆盖安装时先把旧版本的安装目录带出来
Function .onInit
  ReadRegStr $0 HKCU "${APP_KEY}" "InstallLocation"
  ${If} $0 != ""
    StrCpy $INSTDIR $0
  ${EndIf}
FunctionEnd

; ---------------------------------------------------------------- 卸载
Section "Uninstall"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
  RMDir  "$SMPROGRAMS\${APP_NAME}"

  DeleteRegKey HKCU "${APP_KEY}"
  DeleteRegKey HKCU "${APP_REG}"

  ; 先删自己再删目录：卸载器运行中无法删除自身，留给最后一步
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$INSTDIR"
  RMDir "$INSTDIR"
SectionEnd

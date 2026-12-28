Unicode True
RequestExecutionLevel user
!include "MUI2.nsh"
!include "x64.nsh"
Name "Saki"
OutFile "../downloads/Saki-Setup.exe"
InstallDir "$LOCALAPPDATA\Saki"
Icon "saki.ico"
UninstallIcon "saki.ico"
BrandingText "Saki 0.1.0   /   Local studio"
VIProductVersion "0.1.0.0"
VIAddVersionKey "ProductName" "Saki"
VIAddVersionKey "ProductVersion" "0.1.0"
VIAddVersionKey "FileVersion" "0.1.0"
VIAddVersionKey "FileDescription" "Saki local studio installer"
VIAddVersionKey "LegalCopyright" "Saki contributors"
SetCompressor /SOLID lzma
!define MUI_ICON "saki.ico"
!define MUI_UNICON "saki.ico"
!define MUI_WELCOMEPAGE_TITLE "Saki   /   Local studio"
!define MUI_WELCOMEPAGE_TEXT "Install Saki for this Windows account. A Desktop shortcut will open the local site.$\r$\n$\r$\nInternet is needed on first start and for the models you choose. Start with CPU chat. Images and video use an NVIDIA GPU.$\r$\n$\r$\nClose Saki before updating. Chats, downloads and outputs are kept during updates and uninstall."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchSaki
!define MUI_FINISHPAGE_RUN_TEXT "Open Saki"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Saki needs x64 Windows."
    Abort
  ${EndIf}
FunctionEnd
Function LaunchSaki
  SetOutPath "$INSTDIR"
  ExecShell "open" "$INSTDIR\START.cmd"
FunctionEnd
Section "Install"
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File "../START.cmd"
  File "../README.md"
  File "../MODELS.md"
  File "../LTXV-LICENSE.txt"
  File "saki.ico"
  SetOutPath "$INSTDIR\studio"
  File "../studio/*.py"
  File "../studio/*.txt"
  File "../studio/*.cmd"
  File "../studio/*.json"
  File "../studio/*.js"
  File "../studio/*.html"
  File "../studio/*.svg"
  File "../studio/*.css"
  SetOutPath "$INSTDIR\studio\data"
  File "../studio/data/*.json"
  File "../studio/data/*.txt"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\Saki.lnk" "$INSTDIR\START.cmd" "" "$INSTDIR\saki.ico"
  CreateShortCut "$SMPROGRAMS\Saki.lnk" "$INSTDIR\START.cmd" "" "$INSTDIR\saki.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Saki" "DisplayName" "Saki"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Saki" "DisplayVersion" "0.1.0"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Saki" "DisplayIcon" "$INSTDIR\saki.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Saki" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\Saki.lnk"
  Delete "$SMPROGRAMS\Saki.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Saki"
  !include "remove.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR\studio\data"
  RMDir "$INSTDIR\studio"
  RMDir "$INSTDIR"
SectionEnd

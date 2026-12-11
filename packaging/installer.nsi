; TV Downloader – instalátor pro Windows (NSIS)
; Sestavení: makensis /DVERSION=2.0 packaging\installer.nsi   (spouští build_windows.bat)

Unicode true
!include "MUI2.nsh"

!ifndef VERSION
  !define VERSION "2.0"
!endif
!define APPNAME "TV Downloader"
!define APPEXE  "TV Downloader.exe"
!define REGKEY  "Software\Microsoft\Windows\CurrentVersion\Uninstall\TVDownloader"

Name "${APPNAME} ${VERSION}"
OutFile "..\dist\TV-Downloader-Setup-${VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\${APPNAME}"
InstallDirRegKey HKCU "Software\TVDownloader" "InstallDir"
; instalace bez práv správce – yt-dlp se pak může sám aktualizovat
RequestExecutionLevel user
SetCompressor /SOLID lzma

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APPEXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Spustit ${APPNAME}"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Czech"

Section "!${APPNAME}" SecMain
  SectionIn RO
  ; ukončit běžící instanci, aby šly soubory přepsat
  nsExec::Exec 'taskkill /F /IM "${APPEXE}"'
  SetOutPath "$INSTDIR"
  File /r "..\dist\TV Downloader\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  CreateDirectory "$SMPROGRAMS\${APPNAME}"
  CreateShortCut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" "$INSTDIR\${APPEXE}"
  CreateShortCut "$SMPROGRAMS\${APPNAME}\Odinstalovat.lnk" "$INSTDIR\Uninstall.exe"

  WriteRegStr HKCU "Software\TVDownloader" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${REGKEY}" "Publisher" "Marek Chromý"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\${APPEXE}"
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${REGKEY}" "URLInfoAbout" "https://github.com/krovak1/tv-downloader"
  WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
SectionEnd

Section "Zástupce na ploše" SecDesktop
  CreateShortCut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\${APPEXE}"
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /F /IM "${APPEXE}"'
  RMDir /r "$INSTDIR"
  Delete "$DESKTOP\${APPNAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APPNAME}"
  DeleteRegKey HKCU "${REGKEY}"
  DeleteRegKey HKCU "Software\TVDownloader"
  ; nastavení v %APPDATA%\tv-downloader zůstává
SectionEnd

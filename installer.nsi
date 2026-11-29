; Race Engineer per-user installer for the durable, onedir application.
; All telemetry and preferences live in %LOCALAPPDATA%\RaceEngineer,
; OUTSIDE the install folder, and survive uninstall/reinstall.
Unicode true
!include "MUI2.nsh"

!ifndef VERSION
!define VERSION "0.8.0-beta"
!endif

Name "Race Engineer ${VERSION}"
OutFile "release\RaceEngineer-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\RaceEngineer"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
ShowUnInstDetails show

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "Race Engineer" SectionMain
    SetOutPath "$INSTDIR"
    File /r "dist\RaceEngineer\*"
    WriteUninstaller "$INSTDIR\Uninstall.exe"
    CreateDirectory "$SMPROGRAMS\Race Engineer"
    CreateShortcut "$SMPROGRAMS\Race Engineer\Race Engineer.lnk" "$INSTDIR\RaceEngineer.exe"
    CreateShortcut "$SMPROGRAMS\Race Engineer\Uninstall Race Engineer.lnk" "$INSTDIR\Uninstall.exe"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\RaceEngineer" "DisplayName" "Race Engineer"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\RaceEngineer" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\RaceEngineer" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\RaceEngineer" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\RaceEngineer" "NoModify" 1
    WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\RaceEngineer" "NoRepair" 1
SectionEnd

Section "Uninstall"
    Delete "$SMPROGRAMS\Race Engineer\Race Engineer.lnk"
    Delete "$SMPROGRAMS\Race Engineer\Uninstall Race Engineer.lnk"
    RMDir "$SMPROGRAMS\Race Engineer"
    DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\RaceEngineer"
    RMDir /r "$INSTDIR"
    ; Do not erase user telemetry database or saved unit preferences.
SectionEnd

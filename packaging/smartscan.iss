; Inno Setup script (free). UNVERIFIED: never compiled or installed. Requires dist\ARSScanDetector from build_windows.ps1.
; Installs per-user, needs no administrator rights. Uninstall removes the program but keeps %LOCALAPPDATA%\SmartScanAI
; (your scan history) unless you delete it yourself. The data folder keeps its old name on purpose so existing scan history
; is still found after the rename to ARS Scan Detector.
[Setup]
AppName=ARS Scan Detector
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\ARSScanDetector
DefaultGroupName=ARS Scan Detector
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ARSScanDetector-Setup
SetupIconFile=ars-scan-detector.ico
Compression=lzma
SolidCompression=yes
; LicenseFile=..\LICENSE   (enable once the owner has chosen a license)

[Files]
Source: "..\dist\ARSScanDetector\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\ARS Scan Detector"; Filename: "{app}\ARSScanDetector.exe"
Name: "{autodesktop}\ARS Scan Detector"; Filename: "{app}\ARSScanDetector.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\ARSScanDetector.exe"; Description: "Start ARS Scan Detector"; Flags: postinstall nowait skipifsilent

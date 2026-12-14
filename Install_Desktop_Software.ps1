$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$FrontendDir = Join-Path $RootDir "frontend"
$DesktopDir = Join-Path $RootDir "desktop"
$ElectronExe = Join-Path $DesktopDir "node_modules\electron\dist\electron.exe"
$IconPath = Join-Path $DesktopDir "assets\app_icon.ico"
$VbsPath = Join-Path $RootDir "Launch_Workspace.vbs"

Write-Host "=== Installing Universal Autonomous AI Workspace as Windows Software ===" -ForegroundColor Cyan

# 1. Build production React UI into frontend\dist
Write-Host "[1/3] Building production desktop UI..." -ForegroundColor Yellow
Push-Location $FrontendDir
& npm.cmd run build
Pop-Location

if (-not (Test-Path $ElectronExe)) {
    Write-Host "[!] Electron binary missing, installing..." -ForegroundColor Yellow
    Push-Location $DesktopDir
    Remove-Item Env:ELECTRON_SKIP_BINARY_DOWNLOAD -ErrorAction SilentlyContinue
    & npm.cmd install electron@latest --foreground-scripts
    Pop-Location
}

# 2. Create silent zero-console VBScript launcher
Write-Host "[2/3] Creating silent Windows app launcher..." -ForegroundColor Yellow
$vbsContent = @"
Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "$DesktopDir"
WshShell.Run """$ElectronExe"" ""$DesktopDir""", 0, False
"@
Set-Content -Path $VbsPath -Value $vbsContent -Encoding ASCII

# 3. Create Desktop & Start Menu shortcuts
Write-Host "[3/3] Creating Desktop and Start Menu shortcuts..." -ForegroundColor Yellow
$WshShell = New-Object -ComObject WScript.Shell

$DesktopShortcutPath = Join-Path ([Environment]::GetFolderPath("Desktop")) "Universal AI Workspace.lnk"
$StartMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$StartMenuShortcutPath = Join-Path $StartMenuDir "Universal AI Workspace.lnk"

foreach ($scPath in @($DesktopShortcutPath, $StartMenuShortcutPath)) {
    $sc = $WshShell.CreateShortcut($scPath)
    $sc.TargetPath = "wscript.exe"
    $sc.Arguments = "`"$VbsPath`""
    $sc.WorkingDirectory = $DesktopDir
    $sc.Description = "Universal Autonomous AI Desktop Workspace"
    if (Test-Path $IconPath) {
        $sc.IconLocation = "$IconPath,0"
    }
    $sc.Save()
}

Write-Host ""
Write-Host "DONE! 'Universal AI Workspace' is now installed on your Desktop and Start Menu." -ForegroundColor Green
Write-Host "Launching your software now..." -ForegroundColor Cyan
Start-Process "wscript.exe" "`"$VbsPath`""

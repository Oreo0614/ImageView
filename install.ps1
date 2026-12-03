#requires -Version 5.1
$ErrorActionPreference = "Stop"
$source = Split-Path -Parent $MyInvocation.MyCommand.Path
# Running this from the project root should install the built package, not the
# source tree (which also contains .venv and tests).
if (Test-Path (Join-Path $source "dist\ImageView\ImageView.exe")) {
    $source = Join-Path $source "dist\ImageView"
}
$target = Join-Path $env:LOCALAPPDATA "Programs\ImageView"

Write-Host "正在安装 ImageView ..." -ForegroundColor Cyan
if (Test-Path $target) {
    Get-Process ImageView -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 250
    Remove-Item $target -Recurse -Force -ErrorAction SilentlyContinue
}
New-Item -ItemType Directory -Force -Path $target | Out-Null

# Copy everything except the installer's own uninstall helpers (kept in the
# installed folder too, because the app can be repaired from there).
Get-ChildItem $source -Force | Where-Object { $_.Name -notin @("build", "dist") } | ForEach-Object {
    Copy-Item $_.FullName $target -Recurse -Force
}

$exe = Join-Path $target "ImageView.exe"
$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath("Desktop")
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"

$desktopShortcut = $shell.CreateShortcut((Join-Path $desktop "ImageView.lnk"))
$desktopShortcut.TargetPath = $exe
$desktopShortcut.WorkingDirectory = $target
$desktopShortcut.IconLocation = "$exe,0"
$desktopShortcut.Description = "ImageView RAW 选片浏览器"
$desktopShortcut.Save()

$startShortcut = $shell.CreateShortcut((Join-Path $startMenu "ImageView.lnk"))
$startShortcut.TargetPath = $exe
$startShortcut.WorkingDirectory = $target
$startShortcut.IconLocation = "$exe,0"
$startShortcut.Description = "ImageView RAW 选片浏览器"
$startShortcut.Save()

# Registers the per-user "Open with" entry and folder context menu.
& $exe --register | Out-Null

# Register the app in Settings > Apps > Installed apps for this user.  The
# uninstaller stays inside the install folder and removes this key first.
$version = (Get-Item $exe).VersionInfo.ProductVersion
if ($version -and $version.EndsWith(".0")) {
    $version = $version.Substring(0, $version.Length - 2)
}
$installedBytes = (Get-ChildItem $target -Recurse -File | Measure-Object Length -Sum).Sum
$estimatedKb = [int]([math]::Ceiling($installedBytes / 1KB))
$ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$uninstallCommand = "`"$ps`" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$target\uninstall.ps1`""
$quietUninstallCommand = "`"$ps`" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$target\uninstall.ps1`" -Quiet"
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ImageView"
Remove-Item $uninstallKey -Recurse -Force -ErrorAction SilentlyContinue
New-Item -Path $uninstallKey -Force | Out-Null
$properties = @(
    @{ Name = "DisplayName"; Value = "ImageView"; Type = "String" },
    @{ Name = "DisplayVersion"; Value = $version; Type = "String" },
    @{ Name = "Publisher"; Value = "ImageView"; Type = "String" },
    @{ Name = "InstallLocation"; Value = $target; Type = "String" },
    @{ Name = "DisplayIcon"; Value = "$exe,0"; Type = "String" },
    @{ Name = "UninstallString"; Value = $uninstallCommand; Type = "String" },
    @{ Name = "QuietUninstallString"; Value = $quietUninstallCommand; Type = "String" },
    @{ Name = "Comments"; Value = "轻量 RAW 选片浏览器"; Type = "String" },
    @{ Name = "InstallDate"; Value = (Get-Date -Format "yyyyMMdd"); Type = "String" },
    @{ Name = "EstimatedSize"; Value = $estimatedKb; Type = "DWord" },
    @{ Name = "NoModify"; Value = 1; Type = "DWord" },
    @{ Name = "NoRepair"; Value = 1; Type = "DWord" }
)
foreach ($property in $properties) {
    New-ItemProperty -Path $uninstallKey -Name $property.Name -Value $property.Value -PropertyType $property.Type -Force | Out-Null
}

Start-Process -FilePath $exe -WorkingDirectory $target
Write-Host "安装完成，已创建桌面/开始菜单快捷方式，并加入“设置 → 应用”列表。" -ForegroundColor Green

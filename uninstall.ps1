#requires -Version 5.1
param([switch]$Quiet)
$ErrorActionPreference = "Stop"
Set-Location $env:TEMP
$target = Join-Path $env:LOCALAPPDATA "Programs\ImageView"
$exe = Join-Path $target "ImageView.exe"

Write-Host "正在卸载 ImageView ..." -ForegroundColor Cyan
Get-Process ImageView -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 300

if (Test-Path $exe) {
    & $exe --unregister | Out-Null
}

# Remove the Settings > Apps entry before deleting the folder that contains
# this uninstall script.
Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ImageView" -Recurse -Force -ErrorAction SilentlyContinue

$desktop = [Environment]::GetFolderPath("Desktop")
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
Remove-Item (Join-Path $desktop "ImageView.lnk") -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $startMenu "ImageView.lnk") -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:LOCALAPPDATA "ImageView\cache") -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:LOCALAPPDATA "ImageView\logs") -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $target -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "已卸载。你的照片文件没有被改动。" -ForegroundColor Green

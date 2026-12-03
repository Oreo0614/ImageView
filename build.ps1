#requires -Version 5.1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "== ImageView build ==" -ForegroundColor Cyan
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "缺少 .venv，正在创建干净构建环境 ..." -ForegroundColor Yellow
    python -m venv .venv
    $py = Join-Path $root ".venv\Scripts\python.exe"
    & $py -m pip install --disable-pip-version-check PyQt5 rawpy pillow pillow-heif exifread send2trash pyinstaller
}
& $py -c "import PyInstaller, rawpy, PyQt5, PIL, pillow_heif" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "缺少构建依赖，请先运行: .venv\Scripts\python -m pip install rawpy pyinstaller pillow-heif exifread" -ForegroundColor Yellow
    exit 1
}

if (Test-Path build) { Remove-Item build -Recurse -Force }
if (Test-Path dist) { Remove-Item dist -Recurse -Force }

& $py -m PyInstaller --noconfirm --clean ImageView.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }

$out = Join-Path $root "dist\ImageView"
Copy-Item "README.md" $out -Force
Copy-Item "THIRD_PARTY_NOTICES.md" $out -Force
Copy-Item "LICENSE" $out -Force
Copy-Item "安装 ImageView.cmd" $out -Force
Copy-Item "卸载 ImageView.cmd" $out -Force
Copy-Item "install.ps1" $out -Force
Copy-Item "uninstall.ps1" $out -Force
if (Test-Path "docs") { Copy-Item "docs" $out -Recurse -Force }

$exe = Join-Path $out "ImageView.exe"
if (-not (Test-Path $exe)) { throw "没有生成 ImageView.exe" }
$size = [math]::Round((Get-ChildItem $out -Recurse | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "构建完成: $exe" -ForegroundColor Green
Write-Host "发布目录大小: $size MB" -ForegroundColor Green

#requires -Version 5.1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$isccCandidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    throw "找不到 Inno Setup 的 ISCC.exe。请先安装 Inno Setup 6。"
}
if (-not (Test-Path (Join-Path $root "dist\ImageView\ImageView.exe"))) {
    throw "请先运行 build.ps1 生成 dist\ImageView\ImageView.exe"
}

& $iscc "ImageView.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup 构建失败" }

Get-ChildItem "release" -Filter "ImageView-*-Setup.exe" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1 |
    ForEach-Object {
        Write-Host "安装包: $($_.FullName)" -ForegroundColor Green
        $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
        Set-Content -Path ($_.FullName + ".sha256") -Value $hash
        Write-Host "SHA256: $hash"
    }

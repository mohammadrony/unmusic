$ErrorActionPreference = "Stop"

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "Administrator mode is required to install UnMusic and VB-Cable. Requesting permission..." -ForegroundColor Yellow
    Start-Process powershell -Verb RunAs -ArgumentList "-NoExit -NoProfile -ExecutionPolicy Bypass -Command `"irm https://mohammadrony.github.io/unmusic/install.ps1 | iex`""
    return
}

Write-Host "Fetching latest UnMusic release..." -ForegroundColor Cyan
$release = Invoke-RestMethod -Uri "https://api.github.com/repos/mohammadrony/unmusic/releases/latest" -Headers @{ "User-Agent" = "UnMusic-Installer" }
$asset = $release.assets | Where-Object { $_.name -like "UnMusic-*-Setup.exe" } | Select-Object -First 1

if (-not $asset) {
    throw "Could not find UnMusic Windows installer in release $($release.tag_name)."
}

$installerPath = Join-Path $env:TEMP $asset.name
Write-Host "Downloading $($asset.name)..." -ForegroundColor Cyan
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $installerPath -UseBasicParsing

Write-Host "Installing UnMusic..." -ForegroundColor Cyan
Start-Process -FilePath $installerPath -ArgumentList "/VERYSILENT", "/NORESTART" -Wait
Remove-Item -Path $installerPath -Force -ErrorAction SilentlyContinue

if (Get-Command winget -ErrorAction SilentlyContinue) {
    Write-Host "Installing VB-Cable virtual audio driver via WinGet..." -ForegroundColor Cyan
    winget install --id VB-Audio.Cable --exact --accept-source-agreements --accept-package-agreements --silent
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Note: VB-Cable install skipped or requires admin elevation. You can install it manually from https://vb-audio.com/Cable/" -ForegroundColor Yellow
    }
} else {
    Write-Host "Note: Install VB-Cable from https://vb-audio.com/Cable/ to route system audio into UnMusic." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "UnMusic installed! Reboot if VB-Cable was just installed, then set Windows Sound Output to 'CABLE Input (VB-Audio Virtual Cable)' and launch UnMusic." -ForegroundColor Green

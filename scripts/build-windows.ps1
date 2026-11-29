# Build UnMusic Windows Installer (UnMusic-1.0.0-Setup.exe)
# Requires Python 3.11+, PySide6, PyInstaller, and Inno Setup (iscc)

$ErrorActionPreference = "Stop"
$Version = "1.0.0"
$Root = Split-Path -Parent $PSScriptRoot

Set-Location $Root
New-Item -ItemType Directory -Force -Path "$Root\dist" | Out-Null

# Convert PNG logo to ICO for Windows exe icon using Pillow if installed
python -c "
from PIL import Image
img = Image.open(r'$Root\apps\desktop-linux\icons\unmusic.png')
img.save(r'$Root\dist\unmusic.ico', format='ICO', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])
"

pyinstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name "UnMusic" `
  --icon "$Root\dist\unmusic.ico" `
  --add-data "$Root\packages\engine-core;engine-core" `
  --add-data "$Root\apps\desktop-linux\icons;icons" `
  "$Root\apps\desktop-cross\unmusic_desktop.py"

# Build Windows Setup.exe via Inno Setup if available
$iscc = Get-Command iscc -ErrorAction SilentlyContinue
if ($iscc) {
  iscc "/DAppVersion=$Version" "$Root\scripts\unmusic-windows.iss"
  Write-Host "Built: $Root\dist\UnMusic-$Version-Setup.exe"
} else {
  Compress-Archive -Force -Path "$Root\dist\UnMusic\*" -DestinationPath "$Root\dist\UnMusic-$Version-Windows.zip"
  Write-Host "Inno Setup not found; built portable zip: $Root\dist\UnMusic-$Version-Windows.zip"
}

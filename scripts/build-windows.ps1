# Build UnMusic Windows Installer (UnMusic-<version>-Setup.exe)
# Requires Python 3.11+, PySide6, PyInstaller, and Inno Setup (iscc)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

$rawVer = if ($env:VERSION) {
  $env:VERSION
} elseif ($env:GITHUB_REF_NAME -match '^v?\d+\.\d+') {
  $env:GITHUB_REF_NAME
} else {
  (git -C $Root describe --tags --abbrev=0 2>$null)
}
$Version = if ($rawVer) { ($rawVer.Trim() -replace '^[vV]', '') } else { "0.0.0" }
Write-Host "Building UnMusic Windows installer for version $Version"

Set-Location $Root
New-Item -ItemType Directory -Force -Path "$Root\dist" | Out-Null

# Convert PNG logo to ICO for Windows exe icon using Pillow if installed
python -c "
from PIL import Image
img = Image.open(r'$Root\apps\desktop-linux\icons\unmusic.png')
img.save(r'$Root\dist\unmusic.ico', format='ICO', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])
"

Set-Content -Path "$Root\dist\VERSION" -Value $Version -NoNewline -Encoding ASCII

pyinstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name "UnMusic" `
  --icon "$Root\dist\unmusic.ico" `
  --add-data "$Root\packages\engine-core;engine-core" `
  --add-data "$Root\dist\VERSION;engine-core" `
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

# Build Microsoft Store MSIX package via Windows SDK makeappx.exe if available
$makeappx = Get-ChildItem -Path "C:\Program Files (x86)\Windows Kits\10\bin\*\x64\makeappx.exe" -ErrorAction SilentlyContinue |
  Sort-Object FullName -Descending |
  Select-Object -First 1

if ($makeappx) {
  $MsixParts = ($Version -replace '[^0-9.]', '').Split('.') | Where-Object { $_ -ne '' }
  while ($MsixParts.Count -lt 3) { $MsixParts += '0' }
  $MsixVersion = "$($MsixParts[0]).$($MsixParts[1]).$($MsixParts[2]).0"

  $MsixStage = "$Root\dist\msix_stage"
  if (Test-Path $MsixStage) { Remove-Item -Recurse -Force $MsixStage }
  New-Item -ItemType Directory -Force -Path "$MsixStage\app", "$MsixStage\Assets" | Out-Null

  Copy-Item -Recurse -Force "$Root\dist\UnMusic\*" "$MsixStage\app\"

  # Generate required MSIX visual assets from unmusic.png
  python -c "
from PIL import Image
icon = Image.open(r'$Root\apps\desktop-linux\icons\unmusic.png').convert('RGBA')
for fname, size in [
    ('StoreLogo.png', (50, 50)),
    ('Square44x44Logo.png', (44, 44)),
    ('Square150x150Logo.png', (150, 150)),
]:
    icon.resize(size, Image.Resampling.LANCZOS).save(rf'$MsixStage\Assets\{fname}')

wide = Image.new('RGBA', (310, 150), (0, 0, 0, 0))
inner = icon.resize((120, 120), Image.Resampling.LANCZOS)
wide.alpha_composite(inner, ((310 - 120) // 2, (150 - 120) // 2))
wide.save(r'$MsixStage\Assets\Wide310x150Logo.png')
"

  $Manifest = @"
<?xml version="1.0" encoding="utf-8"?>
<Package
  xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
  xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
  xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
  IgnorableNamespaces="uap rescap">
  <Identity
    Name="MohammadRony.UnMusic"
    Publisher="CN=66ECD759-120E-4096-A22F-537688CF5395"
    Version="$MsixVersion"
    ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>UnMusic</DisplayName>
    <PublisherDisplayName>Mohammad Rony</PublisherDisplayName>
    <Logo>Assets\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>
  <Resources>
    <Resource Language="en-us" />
  </Resources>
  <Applications>
    <Application Id="UnMusic" Executable="app\UnMusic.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements
        DisplayName="UnMusic"
        Description="Pure human voice, free from instruments"
        BackgroundColor="transparent"
        Square150x150Logo="Assets\Square150x150Logo.png"
        Square44x44Logo="Assets\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Assets\Wide310x150Logo.png" />
      </uap:VisualElements>
    </Application>
  </Applications>
  <Capabilities>
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
"@
  [System.IO.File]::WriteAllText("$MsixStage\AppxManifest.xml", $Manifest, (New-Object System.Text.UTF8Encoding($false)))

  $MsixOut = "$Root\dist\UnMusic-$Version-x64.msix"
  & $makeappx.FullName pack /d "$MsixStage" /p "$MsixOut" /o
  Write-Host "Built Microsoft Store MSIX: $MsixOut"
} else {
  Write-Warning "makeappx.exe not found; skipped MSIX packaging."
}

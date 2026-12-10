# Build a native Windows installer for Raonix. Run in PowerShell on Windows.
#
#   .\packaging\build-windows.ps1
#   .\packaging\build-windows.ps1 -WithModel
#
# Output: dist\Raonix-<version>-Setup.exe (when Inno Setup is installed),
# otherwise dist\Raonix-<version>-windows.zip.
param([switch]$WithModel)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$Version = (Select-String -Path "raonix.py" -Pattern 'APP_VERSION\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
Write-Host "Building Raonix $Version for Windows"

python -m pip install --upgrade pyinstaller pillow

if (!(Test-Path "assets\raonix.ico")) {
  python -c "from PIL import Image; Image.open('assets/icon.png').save('assets/raonix.ico', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
}

Remove-Item build\pyinstaller -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item dist\Raonix -Recurse -Force -ErrorAction SilentlyContinue

python -m PyInstaller --noconfirm --clean --windowed --name Raonix `
  --icon "assets\raonix.ico" `
  --add-data "assets;assets" `
  --distpath dist --workpath build\pyinstaller `
  raonix.py

if (Test-Path "runtime\bin") {
  Copy-Item "runtime" "dist\Raonix\runtime" -Recurse -Force
}
if ($WithModel) {
  New-Item -ItemType Directory -Force -Path "dist\Raonix\models" | Out-Null
  Copy-Item "models\*.gguf" "dist\Raonix\models\" -Force
}
Copy-Item README.md, LICENSE, THIRD_PARTY_NOTICES.md "dist\Raonix\" -Force

$iscc = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) "Inno Setup 6\ISCC.exe"
if (!(Test-Path $iscc)) { $iscc = Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe" }
if (Test-Path $iscc) {
  & $iscc "/DMyAppVersion=$Version" "packaging\raonix.iss"
  Write-Host "Built: dist\Raonix-$Version-Setup.exe"
} else {
  Compress-Archive -Path "dist\Raonix\*" -DestinationPath "dist\Raonix-$Version-windows.zip" -Force
  Write-Host "Built: dist\Raonix-$Version-windows.zip"
  Write-Host "Install Inno Setup to produce a real .exe installer."
}

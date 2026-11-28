# Builds dist\Bolt (the app) and dist\BoltSetup.exe (the installer) for the version in version.py.
#   .\build.ps1
Set-Location $PSScriptRoot      # (no ErrorAction Stop: PyInstaller logs to stderr; exit codes are checked instead)
$version = (Select-String -Path version.py -Pattern 'VERSION = "([^"]+)"').Matches[0].Groups[1].Value
Write-Host "Building Bolt $version"
if (Test-Path dist\Bolt) { Remove-Item -Recurse -Force dist\Bolt }
python -m PyInstaller bolt.spec --noconfirm
if ($LASTEXITCODE) { throw "PyInstaller failed" }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 isn't installed (winget install JRSoftware.InnoSetup)" }
& $iscc /Q "/DAppVersion=$version" installer\bolt.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Write-Host "Done: dist\BoltSetup.exe ($version)"

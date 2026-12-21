# Run from the root on a Windows x64 builder with Python 3.13 and Inno Setup 6.
$ErrorActionPreference = 'Stop'
python -m PyInstaller --clean --noconfirm windows/desktop.spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed' }

$runtime = python -c "import sys; print(sys.base_prefix)"
$notice = New-Item -ItemType Directory -Path dist/notices -Force
Copy-Item "$runtime/LICENSE.txt" "$notice/Python.txt"
Get-ChildItem "$runtime/tcl" -Recurse -Filter license.terms | ForEach-Object {
    Copy-Item $_.FullName "$notice/$($_.Directory.Name)-license.terms"
}
$compiler = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $compiler)) { $compiler = (Get-Command ISCC.exe).Source }
& $compiler /Qp windows/setup.iss
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup build failed' }
(Get-FileHash dist/HandoffSeal-Setup.exe -Algorithm SHA256).Hash | Set-Content -Encoding ascii dist/HandoffSeal-Setup.sha256

Copy-Item -LiteralPath 'Open HandoffSeal.cmd' -Destination 'dist/Open.HandoffSeal.cmd'

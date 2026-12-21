@echo off
setlocal DisableDelayedExpansion
title Open HandoffSeal
set "HANDOFFSEAL_LAUNCHER=%~f0"
set "HANDOFFSEAL_ACTION=%~1"
powershell.exe -NoLogo -NoProfile -Command "$ErrorActionPreference='Stop'; try { $parts=[IO.File]::ReadAllText($env:HANDOFFSEAL_LAUNCHER) -split '(?m)^# POWERSHELL START\r?$'; if ($parts.Count -ne 2) { throw 'Launcher is incomplete. Download it again.' }; & ([scriptblock]::Create($parts[1])) } catch { Write-Host ('HandoffSeal: ' + $_.Exception.Message); exit 1 }"
set "HANDOFFSEAL_RESULT=%ERRORLEVEL%"
if not "%HANDOFFSEAL_RESULT%"=="0" pause
exit /b %HANDOFFSEAL_RESULT%
# POWERSHELL START
$ErrorActionPreference = 'Stop'
$action = $env:HANDOFFSEAL_ACTION
if ($action -eq '/help') {
    Write-Host 'Double-click this file to open HandoffSeal, or install it if it is missing.'
    Write-Host 'To update: run "Open HandoffSeal.cmd" /update'
    exit 0
}
if ($action -and $action -ne '/update') { throw 'Unknown option. Use /help or /update.' }
$app = Join-Path $env:LOCALAPPDATA 'Programs\HandoffSeal\HandoffSeal.exe'
if ((Test-Path -LiteralPath $app -PathType Leaf) -and $action -ne '/update') {
    Start-Process -FilePath $app
    exit 0
}
Write-Host 'HandoffSeal setup'
Write-Host 'This downloads the latest Windows installer from the official HandoffSeal GitHub release.'
Write-Host 'Your saved projects and journals stay in place. AI connections still need your approval.'
$answer = Read-Host 'Press Enter to continue, or type C to cancel'
if ($answer -ne '') { Write-Host 'Cancelled. Nothing installed.'; exit 0 }
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$folder = Join-Path ([IO.Path]::GetTempPath()) ('HandoffSeal-setup-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $folder | Out-Null
try {
    $base = 'https://github.com/idkwatimdoing420/HandoffSeal/releases/latest/download/'
    $installer = Join-Path $folder 'HandoffSeal-Setup.exe'
    $checksum = Join-Path $folder 'HandoffSeal-Setup.sha256'
    Write-Host 'Downloading the latest installer...'
    Invoke-WebRequest -UseBasicParsing -Uri ($base + 'HandoffSeal-Setup.exe') -OutFile $installer -TimeoutSec 120
    Invoke-WebRequest -UseBasicParsing -Uri ($base + 'HandoffSeal-Setup.sha256') -OutFile $checksum -TimeoutSec 30
    $expected = ([IO.File]::ReadAllText($checksum)).Trim()
    if ($expected -notmatch '^[a-fA-F0-9]{64}$') { throw 'The release checksum is invalid. No installer was started.' }
    $hash = [Security.Cryptography.SHA256]::Create()
    try {
        $stream = [IO.File]::OpenRead($installer)
        try { $actual = [BitConverter]::ToString($hash.ComputeHash($stream)).Replace('-', '') }
        finally { $stream.Dispose() }
    } finally { $hash.Dispose() }
    if ($actual -ne $expected) { throw 'The download did not match its release checksum. Try again. No installer was started.' }
    $signature = Get-AuthenticodeSignature -LiteralPath $installer
    if ($signature.Status -ne 'Valid' -or !$signature.TimeStamperCertificate) {
        throw 'The installer has no valid timestamped Windows publisher signature. No installer was started. Wait for a signed release; keep Windows protection enabled.'
    }
    Write-Host ('Verified Windows publisher: ' + $signature.SignerCertificate.Subject)
    Write-Host 'Opening setup. Finish setup to open HandoffSeal.'
    $process = Start-Process -FilePath $installer -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw ('Setup did not finish (exit ' + $process.ExitCode + '). Run this launcher again when ready.') }
    Write-Host 'Ready. Next time, open HandoffSeal Desktop from your desktop or Start menu.'
} finally {
    Remove-Item -LiteralPath $folder -Recurse -Force -ErrorAction SilentlyContinue
}

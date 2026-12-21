# Audit reports candidate deficiencies. Release mode is fail-closed.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$InstalledRoot,
    [Parameter(Mandatory)][string]$Report,
    [ValidateSet('Audit','Release')][string]$Mode = 'Audit',
    [string]$ExpectedPublisher = ''
)
$ErrorActionPreference = 'Stop'
if ($Mode -eq 'Release' -and [string]::IsNullOrWhiteSpace($ExpectedPublisher)) {
    throw 'Release requires the exact approved signing certificate subject.'
}
$installerFile = Get-Item -LiteralPath $Installer
$root = Get-Item -LiteralPath $InstalledRoot
if ($installerFile.PSIsContainer -or !$root.PSIsContainer) { throw 'Invalid candidate paths.' }
$owned = @('HandoffSeal.exe','HandoffSeal-CLI.exe')
foreach ($name in $owned) {
    if (!(Test-Path -LiteralPath (Join-Path $root.FullName $name) -PathType Leaf)) {
        throw "Missing application binary $name"
    }
}
$uninstallers = @(Get-ChildItem -LiteralPath $root.FullName -File -Filter 'unins*.exe')
if ($uninstallers.Count -lt 1) { throw 'Installed uninstaller missing.' }
$peExtensions = @('.exe','.dll','.pyd','.sys','.ocx','.cpl','.scr','.msi','.ps1')
$installedFiles = @(Get-ChildItem -LiteralPath $root.FullName -File -Recurse | Where-Object {
    $_.Extension.ToLowerInvariant() -in $peExtensions
})
$files = @($installerFile) + $installedFiles
$entries = foreach ($file in $files) {
    if (($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Unexpected reparse point in package.' }
    $sig = Get-AuthenticodeSignature -LiteralPath $file.FullName
    $isInstaller = $file.FullName -eq $installerFile.FullName
    $relative = if ($isInstaller) { 'installer/' + $file.Name } else { 'installed/' + $file.FullName.Substring($root.FullName.Length).TrimStart([char[]]'\/') }
    $firstParty = $isInstaller -or ($file.DirectoryName -eq $root.FullName -and ($file.Name -in $owned -or $file.Name -like 'unins*.exe'))
    $subject = if ($sig.SignerCertificate) { $sig.SignerCertificate.Subject } else { '' }
    $timestamped = $null -ne $sig.TimeStamperCertificate
    $trusted = $sig.Status -eq 'Valid' -and $timestamped
    $publisherMatches = !$firstParty -or (![string]::IsNullOrWhiteSpace($ExpectedPublisher) -and $subject -ceq $ExpectedPublisher)
    [pscustomobject]@{
        path=$relative
        sha256=(Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        status=[string]$sig.Status
        publisher=$subject
        timestamped=$timestamped
        first_party=$firstParty
        publisher_matches=$publisherMatches
        trusted=($trusted -and $publisherMatches)
    }
}
$untrusted = @($entries | Where-Object { !$_.trusted })
$result = [pscustomobject]@{
    mode=$Mode
    expected_publisher=$ExpectedPublisher
    release_eligible=($untrusted.Count -eq 0)
    checked=$entries.Count
    blocked=$untrusted.Count
    files=@($entries)
}
$result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $Report -Encoding utf8
Write-Host ("Authenticode audit: {0} files checked, {1} blocked. Eligibility: {2}" -f $result.checked,$result.blocked,$result.release_eligible)
if ($Mode -eq 'Release' -and !$result.release_eligible) {
    throw 'Release blocked: one or more installer, runtime or application signatures are missing, invalid, untimestamped or from an unexpected publisher.'
}

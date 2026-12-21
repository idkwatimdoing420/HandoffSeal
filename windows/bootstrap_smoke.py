"""Exercise the reusable Windows launcher without downloading or running installers."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).resolve().parents[1]/'Open HandoffSeal.cmd'
body = source.read_text().split('\n# POWERSHELL START\n')[1]
with tempfile.TemporaryDirectory(prefix='Seal launcher ') as temp:
    root = Path(temp)
    launcher = root/source.name
    launcher.write_bytes(source.read_bytes())
    help_result = subprocess.run(['cmd.exe', '/d', '/c', str(launcher), '/help'],
                                 capture_output=True, text=True, timeout=20)
    assert help_result.returncode == 0, help_result.stdout + help_result.stderr
    assert 'Double-click this file' in help_result.stdout
    fake = root/'Programs'/'HandoffSeal'/'HandoffSeal.exe'
    fake.parent.mkdir(parents=True)
    fake.write_bytes(b'placeholder - never executed')
    payload = b'synthetic installer - never executed'
    checksum = hashlib.sha256(payload).hexdigest()
    mocks = r'''
function Read-Host { return [string]$env:TEST_REPLY }
function Invoke-WebRequest {
    param($Uri, $OutFile, $TimeoutSec, [switch]$UseBasicParsing)
    Write-Output ('DOWNLOAD|' + $Uri)
    if ($Uri.EndsWith('.sha256')) { [IO.File]::WriteAllText($OutFile, $env:TEST_CHECKSUM) }
    else { [IO.File]::WriteAllText($OutFile, 'synthetic installer - never executed') }
}
function Get-AuthenticodeSignature {
    param($LiteralPath)
    $stamp = $null
    if ($env:TEST_SIGNATURE -eq 'Valid') { $stamp = [pscustomobject]@{Present=$true} }
    return [pscustomobject]@{
        Status=$env:TEST_SIGNATURE
        TimeStamperCertificate=$stamp
        SignerCertificate=[pscustomobject]@{Subject='CN=Synthetic test only'}
    }
}
function Start-Process {
    param($FilePath, [switch]$Wait, [switch]$PassThru)
    Write-Host ('START|' + $FilePath)
    if ($PassThru) { return [pscustomobject]@{ExitCode=0} }
}
'''
    def run(action='', reply='', digest=checksum, signature='Valid'):
        env = dict(os.environ, LOCALAPPDATA=str(root), HANDOFFSEAL_ACTION=action,
                   TEST_REPLY=reply, TEST_CHECKSUM=digest, TEST_SIGNATURE=signature, TEMP=str(root), TMP=str(root))
        script = mocks + '\ntry { & ([scriptblock]::Create(@\'\n' + body + "\n'@)) } catch { Write-Host $_.Exception.Message; exit 1 }"
        result = subprocess.run(['powershell.exe', '-NoProfile', '-Command', script],
                                env=env, capture_output=True, text=True, timeout=20)
        assert not list(root.glob('HandoffSeal-setup-*')), 'temporary installer not removed'
        return result.returncode, result.stdout + result.stderr
    code, output = run()
    assert code == 0 and 'START|' + str(fake) in output and 'DOWNLOAD|' not in output, output
    code, output = run('/update')
    assert code == 0 and output.count('DOWNLOAD|') == 2 and 'HandoffSeal-Setup.exe' in output, output
    assert output.count('START|') == 1 and 'START|' + str(fake) not in output, output
    code, output = run('/update', digest='0'*64)
    assert code == 1 and 'START|' not in output and 'did not match' in output, output
    code, output = run('/update', digest='invalid')
    assert code == 1 and 'START|' not in output and 'checksum is invalid' in output, output
    code, output = run('/update', signature='NotSigned')
    assert code == 1 and 'START|' not in output and 'publisher signature' in output, output
    fake.unlink()
    code, output = run(reply='C')
    assert code == 0 and 'DOWNLOAD|' not in output and 'START|' not in output, output
    code, output = run()
    assert code == 0 and output.count('DOWNLOAD|') == 2 and output.count('START|') == 1, output
    code, output = run('/unknown')
    assert code == 1 and 'DOWNLOAD|' not in output and 'START|' not in output, output
print('Launcher passed: installed app, update, first install, cancellation, corrupt download, invalid checksum and help')

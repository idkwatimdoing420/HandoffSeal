"""Test v0.3.3 -> candidate -> same-version repair using disposable CI data."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

OLD_SHA256 = 'be29822f1e9688d2a268947fa93d92d3e2b769ea827df3728507bbde3dc41d60'
old, candidate = map(lambda p: Path(p).resolve(), sys.argv[1:3])
assert hashlib.sha256(old.read_bytes()).hexdigest() == OLD_SHA256, 'Previous release digest mismatch'
app = Path(os.environ['LOCALAPPDATA'])/'Programs'/'HandoffSeal'
cli = app/'HandoffSeal-CLI.exe'
setup_args = ['/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-']
with tempfile.TemporaryDirectory(prefix='HandoffSeal upgrade ') as tmp:
    root = Path(tmp)
    repo = root/'project'
    env = dict(os.environ,HANDOFFSEAL_HOME=str(root/'data'))

    def run(*args, code=0):
        result = subprocess.run(args, env=env, cwd=root, capture_output=True, timeout=120)
        assert result.returncode == code, (args[0],result.returncode,result.stderr)
        return result.stdout

    run(old,*setup_args)
    run('git','init','-q',repo)
    run('git','-C',repo,'-c','user.name=Demo','-c','user.email=test@example.invalid',
        '-c','commit.gpgsign=false','commit','--allow-empty','-qm','Upgrade')
    run(cli,'record','task','resume','codex','start','Preserve this task','--repo',repo)
    run(cli,'record','checkpoint','next','codex','resume','Preserve checkpoint','--repo',repo)
    run(cli,'projects','add',repo)
    before = json.loads(run(cli,'resume','--repo',repo,code=1))
    registry = json.loads(run(cli,'projects','list'))
    assert registry and before['pending']==['resume']
    for step in ('upgrade','repair'):
        run(candidate,*setup_args)
        after = json.loads(run(cli,'resume','--repo',repo,code=1))
        assert after == before, (step,'journal changed')
        assert json.loads(run(cli,'projects','list')) == registry, (step,'registry changed')
        run(app/'HandoffSeal.exe','--check-gui')
        print(f'{step}: identical journal, Git identity, token, history seal and project registry')

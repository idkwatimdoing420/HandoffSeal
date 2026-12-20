"""Exercise the installed files with only Git and Windows tools on PATH."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request

app = Path(os.environ['LOCALAPPDATA'])/'Programs'/'HandoffSeal'
gui = app/'HandoffSeal.exe'
cli = app/'HandoffSeal-CLI.exe'
git = Path(shutil.which('git')).parent
system = Path(os.environ['SystemRoot'])
with tempfile.TemporaryDirectory(prefix='Seal offline ') as temp:
    env = dict(os.environ, PATH=os.pathsep.join(map(str, [git, system/'System32', system])),
               HANDOFFSEAL_HOME=str(Path(temp)/'data'))
    for var in ('PYTHONPATH','PYTHONHOME','VIRTUAL_ENV'):
        env.pop(var, None)
    assert not shutil.which('python', path=env['PATH'])

    def run(*args, code=0, data=None):
        result = subprocess.run(args, env=env, cwd=temp, capture_output=True,
                                input=data, timeout=45)
        if result.returncode != code:
            raise RuntimeError((args, result.returncode, result.stderr))
        return result.stdout

    run(gui, '--check-gui')
    result = json.loads(run(cli, 'benchmark'))
    assert result['passed'] and len(result['cases']) >= 20
    print('Installed GUI and benchmarks passed with no Python on PATH')
    repo = Path(temp)/'test project'
    run('git', 'init', '-q', repo)
    run('git','-C',repo,'-c','user.name=Demo','-c','user.email=test@example.invalid',
        '-c','commit.gpgsign=false','commit','--allow-empty','-qm','Test')
    run(cli,'record','task','resume','codex','start','Check recovery','--repo',repo)
    assert json.loads(run(cli,'resume','--repo',repo,code=1))['pending']==['resume']
    request = dict(jsonrpc='2.0', id=1, method='initialize', params=dict(
        protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='test',version='1')))
    output = run(cli,'mcp','--agent','claude','--repo',repo,
                 data=(json.dumps(request)+'\n').encode())
    assert 'tools' in json.loads(output)['result']['capabilities']
    print('Installed journal round trip and MCP handshake passed')
    p = subprocess.Popen([cli,'dashboard','--no-browser','--repo',repo], cwd=temp,
                         env=env, stdout=subprocess.PIPE)
    try:
        base,session = p.stdout.readline().decode().strip().split('#')
        assert base.startswith('http://127.0.0.1:')
        for name in ('','desk.js','desk.css'):
            with urllib.request.urlopen(base+name,timeout=10) as response:
                assert response.status==200 and len(response.read())>100
        def post(**data):
            req = urllib.request.Request(base+'api',data=json.dumps(data).encode(),
                headers={'Origin':base.rstrip('/'),'X-Session':session,'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=25) as response:
                return json.load(response)
        assert post(op='check-bridge',agent='codex')['ok']
        assert post(op='connections')['profiles']['codex']['read'] is None
        print('Installed dashboard, local bridge and bundled assets passed')
    finally:
        p.kill()
        p.wait(timeout=15)

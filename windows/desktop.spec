# One runtime shared by two entry points. Build from the project root.
from pathlib import Path
root = Path(SPECPATH).parent
assets = ('desk.css', 'desk.js', 'desk.html', 'cases.json')
a = Analysis([str(root/'windows'/'entry.py')], pathex=[str(root)],
             datas=[(str(root/item), '.') for item in assets])
pyz = PYZ(a.pure)
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name='HandoffSeal',
          console=False, upx=False, version=str(root/'windows'/'version_info.txt'))
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name='HandoffSeal-CLI',
          console=True, upx=False, version=str(root/'windows'/'version_info.txt'))
dist = COLLECT(gui, cli, a.binaries, a.datas, name='HandoffSeal', upx=False)

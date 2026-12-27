from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import ast
import subprocess
import json
import os
import sys

root = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable, '-I', root / 'build.py'], check=True)
versions = set()
uuid = 'appgrid-uninstall-plus@bakhoo45.github.io'
for label in ('3.36-44', '45-51'):
    archive = root / 'dist' / f'AppGridUninstallPlus-GNOME-{label}.zip'
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        runtime = directory / 'run'
        runtime.mkdir(mode=0o700)
        env = dict(os.environ, HOME=tmp, XDG_RUNTIME_DIR=str(runtime), XDG_DATA_HOME=str(directory / 'data'),
                   XDG_CONFIG_HOME=str(directory / 'config'), XDG_CACHE_HOME=str(directory / 'cache'),
                   XDG_STATE_HOME=str(directory / 'state'), GIO_USE_VFS='local', GSETTINGS_BACKEND='keyfile')
        env.pop('DBUS_SESSION_BUS_ADDRESS', None)
        with ZipFile(archive) as bundle:
            assert bundle.testzip() is None
            assert not {'__main__.py','build.py','schemas/gschemas.compiled'}.intersection(bundle.namelist())
            meta = json.loads(bundle.read('metadata.json'))
            assert meta['uuid'] == uuid and 'version' not in meta
            for module in ['backend.py', 'engine.py']:
                ast.parse(bundle.read(module).decode(), feature_version=8)
        subprocess.run(['gnome-extensions', 'install', archive], env=env, check=True)
        installed = directory / 'data/gnome-shell/extensions' / uuid
        subprocess.run(['glib-compile-schemas', '--strict', installed / 'schemas'], env=env, check=True)
        subprocess.run(['gsettings', '--schemadir', installed / 'schemas', 'get', meta['settings-schema'],
                        'enable-for-manual'],env=env,check=True)
        for file in installed.glob('*.js'):
            js = file.read_text()
            args = ['node','--check']
            if label == '45-51':
                args.append('--input-type=module')
            subprocess.run(args, input=js, text=True, check=True)
        for version in meta['shell-version']:
            assert version not in versions
            versions.add(version)
            subprocess.run(['node',root / 'tests/menu.mjs',version,str(installed)],check=True)
assert versions == {'3.36','3.38',*map(str,range(40,52))}
print('Passed all',len(versions),'simulated Shell targets')

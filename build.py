from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import json
import re
import shutil

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'dist'
LEGACY = ['3.36', '3.38', '40', '41', '42', '43', '44']
META = json.loads((ROOT / 'metadata.json').read_text())
LOCAL_VERSION = 3


def old_module(path):
    if path.name in ('extension.js', 'prefs.js'):
        return (ROOT / 'legacy' / path.name).read_text()
    source = path.read_text()
    source = re.sub(r"^import (\w+) from 'gi://(\w+)';$", r'const \1 = imports.gi.\2;', source, flags=re.M)
    source = re.sub(r"^import \* as (\w+) from 'resource:///org/gnome/shell/(ui|misc)/(\w+)\.js';$",
                    r'const \1 = imports.\2.\3;', source, flags=re.M)
    source = re.sub(r"^import (\{\w+\}) from '\./(\w+)\.js';$",
                    r'const \1 = imports.misc.extensionUtils.getCurrentExtension().imports.\2;', source, flags=re.M)
    source = re.sub(r'^export class (\w+)', r'var \1 = class \1', source, flags=re.M)
    source = source.replace('export function ', 'function ')
    if re.search(r'^\s*(import |export )|\?\.|\?\?', source, flags=re.M):
        raise ValueError(f'Unsupported legacy syntax in {path}')
    return source


def build(label, legacy, local, schemas):
    metadata = dict(META)
    if legacy:
        metadata['shell-version'] = LEGACY
    if local:
        metadata.update(uuid='appgrid-uninstall-plus@local', version=LOCAL_VERSION)
    suffix = '-local' if local else ''
    destination = OUTPUT / f'AppGridUninstallPlus-GNOME-{label}{suffix}.zip'
    with ZipFile(destination, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('metadata.json', json.dumps(metadata, indent=2) + '\n')
        for path in sorted(ROOT.glob('*.js')):
            archive.writestr(path.name, old_module(path) if legacy else path.read_text())
        for name in ['backend.py', 'engine.py', 'AUTHORS.md', 'LICENSE']:
            archive.write(ROOT / name, name)
        for schema in sorted(schemas.glob('*.gschema.xml')):
            archive.write(schema, 'schemas/' + schema.name)
        if local:
            archive.write(schemas / 'gschemas.compiled', 'schemas/gschemas.compiled')
            archive.write(ROOT / '__main__.py', '__main__.py')
            archive.write(ROOT / 'README.md', 'README.md')
    print(destination)


def main():
    OUTPUT.mkdir(exist_ok=True)
    with TemporaryDirectory() as temp:
        schemas = Path(temp)
        for schema in (ROOT / 'schemas').glob('*.gschema.xml'):
            shutil.copyfile(schema, schemas / schema.name)
        run(['glib-compile-schemas', '--strict', str(schemas)], check=True)
        for label, legacy in [('3.36-44', True), ('45-51', False)]:
            for local in (False, True):
                build(label, legacy, local, schemas)


if __name__ == '__main__':
    main()

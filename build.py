from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import json
import shutil

root = Path(__file__).resolve().parent
version = json.loads((root / 'metadata.json').read_text())['version']
output = root / 'dist' / f'AppGridUninstallPlus-v{version}.zip'
output.parent.mkdir(exist_ok=True)
files = ['__main__.py', 'backend.py', 'engine.py', 'metadata.json', 'LICENSE', 'AUTHORS.md', 'README.md']
files.extend(sorted(path.name for path in root.glob('*.js')))
with TemporaryDirectory() as temp:
    schemas = Path(temp) / 'schemas'
    schemas.mkdir()
    for schema in (root / 'schemas').glob('*.gschema.xml'):
        shutil.copyfile(schema, schemas / schema.name)
    run(['glib-compile-schemas', '--strict', str(schemas)], check=True)
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(root / name, name)
        for entry in sorted(schemas.iterdir()):
            archive.write(entry, 'schemas/' + entry.name)
print(output)

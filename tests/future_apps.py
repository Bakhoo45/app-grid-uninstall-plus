from pathlib import Path
import tempfile, json, os, uuid, subprocess, sys

worker = Path(__file__).resolve().parents[1] / 'backend.py'
tmp = tempfile.TemporaryDirectory()
home = Path(tmp.name)
data = home / '.local/share'
apps = data / 'applications'
apps.mkdir(parents=True)
binpath = home / '.local/bin'
binpath.mkdir()
env = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(data), XDG_CONFIG_HOME=str(home / '.config'),
           XDG_STATE_HOME=str(home / '.local/state'), XDG_CACHE_HOME=str(home / '.cache'),
           GIO_USE_VFS='local', PATH=str(binpath) + ':/usr/bin:/bin')


def issue(*args, fail=False):
    p = subprocess.run(['/usr/bin/python3','-I','-B',worker,*args], env=env,
                       text=True,capture_output=True)
    assert (p.returncode != 0) == fail, (args,p.stdout,p.stderr)
    return json.loads(p.stdout)


def write(path, body, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    if executable:
        path.chmod(0o700)
    return path


def launcher(name, cmd):
    return write(apps / (name + '.desktop'),f'[Desktop Entry]\nType=Application\nName=Demo\nExec={cmd}\n')


def inspect(path, *args, **kwargs):
    return issue(path.name,path,*args,**kwargs)


def uid():
    return 'demo' + uuid.uuid4().hex[:12]


for mode in ('standard','complete'):
    name = uid()
    root = home / 'Applications' / name
    program = write(root / 'bin' / name,'#!/bin/sh\nexit 1\n',True)
    alias = binpath / name
    alias.symlink_to(program)
    desktop = launcher(name,name)
    write(root / 'share/applications' / desktop.name,desktop.read_text())
    startup = write(home / '.config/autostart' / desktop.name,desktop.read_text())
    icon = write(data / 'icons/hicolor/scalable/apps' / (name + '.svg'), 'test icon')
    desktop.write_text(desktop.read_text() + 'Icon=' + name + '\n')
    config = write(home / '.config' / name / 'settings', 'test')
    other = write(home / '.config' / (name + '2') / 'settings','test')
    private = write(home / 'Documents' / name,'never touch')
    (home / '.cache').mkdir(exist_ok=True)
    (home / '.cache' / name).symlink_to(private.parent)
    plan = inspect(desktop)
    assert plan['kind'] == 'portable' and len(plan['optional']) == 1, plan
    assert {str(p) for p in [alias,root,desktop,icon,startup]} == set(plan['files']), plan
    inspect(desktop,plan['token'],'[99]',fail=True)
    assert root.exists()
    write(root / 'bin' / 'new-file','changed')
    inspect(desktop,plan['token'],'[]',fail=True)
    assert root.exists()
    plan = inspect(desktop)
    inspect(desktop,plan['token'],'[0]' if mode == 'complete' else '[]')
    assert not any(os.path.lexists(p) for p in [alias,root,desktop,icon,startup])
    assert config.exists() == (mode == 'standard') and private.exists() and other.exists()
    print('PASS', mode, 'fresh bundle',name, 'with link, icon, startup, changed files and data checks')

name = uid()
exe = write(binpath / name, '#!/bin/sh\nexit 1\n', True)
desktop = launcher(name, str(exe))
other = launcher(uid(), str(exe))
assert 'shared' in inspect(desktop,fail=True)['error']
other.unlink()
plan = inspect(desktop)
assert plan['kind']=='portable'
inspect(desktop,plan['token'])
assert not exe.exists()
print('PASS shared binary blocked, then standalone script removed', name)

name = uid()
root = home / 'Applications' / name
html = write(root / 'page.html','test')
desktop = launcher(name, '/usr/bin/xdg-open ' + str(html))
assert inspect(desktop)['kind'] == 'shortcut'
issue('--register',desktop.name,home,fail=True)
issue('--register',desktop.name,root)
plan = inspect(desktop)
assert plan['kind'] == 'portable'
inspect(desktop,plan['token'])
assert not root.exists() and not desktop.exists()
print('PASS registered custom HTML app',name)

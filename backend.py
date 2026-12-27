import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from gi.repository import Gio, GLib
try:
    from gi.repository import GioUnix
    DesktopAppInfo = GioUnix.DesktopAppInfo
except (ImportError, AttributeError, ValueError):
    DesktopAppInfo = Gio.DesktopAppInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine

HOME = Path.home()
APPS = Path(GLib.get_user_data_dir()) / 'applications'
SYSTEM = Path('/usr/share/applications')
SNAPS = Path('/var/lib/snapd/desktop/applications')
EXPORTS = {'system': Path('/var/lib/flatpak/exports/share/applications'),
           'user': APPS.parent / 'flatpak/exports/share/applications'}
PROTECTED = set('''gnome-shell gnome-session gnome-session-bin nautilus gnome-control-center
gnome-terminal ptyxis network-manager network-manager-gnome gdm3 polkitd systemd
ubuntu-desktop ubuntu-desktop-minimal ubuntu-session gnome-settings-daemon
gnome-software snapd xdg-utils python3 python3-minimal update-manager
network-manager-gnome-common language-selector-gnome'''.split())
SNAP_CORE = {'snapd', 'snapd-desktop-integration', 'desktop-security-center',
             'prompting-client', 'snap-store', 'firmware-updater'}
DOTTED = r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_-]*)+'
DEB = r'[a-z0-9][a-z0-9+.-]+(?::[a-z0-9-]+)?'
ENV = dict(os.environ, LC_ALL='C.UTF-8', PATH='/usr/sbin:/usr/bin:/sbin:/bin')


class Stop(Exception):
    pass


def run(*args, allow=(), change=False):

    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                                env=ENV, text=True, errors='replace', timeout=None if change else 22)
    except subprocess.TimeoutExpired:
        raise Stop('The package check timed out. Close other package managers and try again.')
    if result.returncode and result.returncode not in allow:
        if args[0] == '/usr/bin/pkexec' and result.returncode in (126, 127):
            raise Stop('Administrator approval was cancelled or unavailable.')
        raise Stop((result.stderr or result.stdout or 'Package manager failed.').strip()[-450:])
    return result.stdout.strip()


def stamp(path):
    return tuple(engine.fingerprint(path))


def owned(path):
    return (not path.is_symlink() and path.is_file() and
            path.stat().st_uid == os.getuid() and engine.within(path.resolve(), HOME.resolve()))


def launcher(path):
    try:
        return DesktopAppInfo.new_from_filename(str(path))
    except TypeError:
        return None


def owner(path):
    if any(c in str(path) for c in '*?[]\\\n'):
        return None
    out = run('/usr/bin/dpkg-query', '-S', str(path), allow=(1,))
    package, _, actual = out.partition(': ')
    return package if actual == str(path) and re.fullmatch(DEB, package) else None


def deb_version(pkg):
    fmt = '${db:Status-Status}|${Essential}|${Protected}|${Priority}|${db:Status-Want}|${Version}'
    state = run('/usr/bin/dpkg-query', '-W', '-f=' + fmt, pkg)
    status, essential, protected, priority, wanted, version = state.split('|')
    if (status != 'installed' or wanted != 'install' or essential == 'yes' or
            protected == 'yes' or priority in ('required', 'important') or
            pkg.split(':')[0] in PROTECTED):
        raise Stop(f'{pkg} is protected, held, or unavailable. No changes made.')
    return version


def check_deps(pkg):
    output = run('/usr/bin/apt-get', '-s', '-o', 'Debug::NoLocking=1', 'remove', pkg)
    changes = re.findall(r'^(Remv|Purg|Inst|Conf) (\S+)', output, re.M)
    expected = (pkg, pkg.split(':')[0])
    if len(changes) == 1 and changes[0][0] == 'Remv' and changes[0][1] in expected:
        return []


    extras = [name for _, name in changes if name not in expected]
    base = pkg.split(':')[0]
    if (extras and len(extras) < 10 and len(changes) == len(extras) + 1 and
            all(op == 'Remv' for op, _ in changes) and
            all(re.fullmatch(DEB, name) and name.startswith(base + '-plugin-') for name in extras)):
        source = run('/usr/bin/dpkg-query', '-W', '-f=${source:Package}', pkg)
        if all(run('/usr/bin/dpkg-query', '-W', '-f=${source:Package}', p) == source for p in extras):
            return [(p, deb_version(p)) for p in extras]
    others = ', '.join(name for _, name in changes if name != pkg)
    raise Stop('APT could not confirm a single-package removal.' +
                   (' Other packages involved include ' + others[:200] if others else ''))


def flat_refs(scope, app_id):
    out = run('/usr/bin/flatpak', 'list', '--' + scope, '--app', '--columns=ref')
    return [r for r in out.splitlines() if r.startswith(app_id + '/') and
            re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_]+/[A-Za-z0-9_.-]+', r)]


def android_packages():
    out = run('/usr/bin/waydroid', 'app', 'list')
    names = set(re.findall(r'^packageName:\s*(\S+)', out, re.M))
    if not names:
        raise Stop('Start Waydroid, wait for Android to finish loading, then try again.')
    return names


def resolve(desktop_id, filename, simulate=True):
    try:
        info = DesktopAppInfo.new(desktop_id)
    except TypeError:
        raise Stop('This launcher is no longer available. Reopen the app grid.')
    if not info or info.get_filename() != filename or not info.should_show():
        raise Stop('This launcher has changed or is hidden. Reopen the app grid.')
    path = Path(filename)
    local = path.parent == APPS and owned(path)
    _, args = GLib.shell_parse_argv(info.get_string('Exec') or '/usr/bin/false')
    if args and args[0] in ('env', '/usr/bin/env'):
        args.pop(0)
        while args and re.match(r'^\w+=', args[0]):
            args.pop(0)
    exe = args[0] if args else ''
    key = engine.strip_suffix(desktop_id, '.desktop')

    def plan(kind, target, scope, detail, files=(), version='', action='Uninstall', manual=None, flat_shared=False):
        files = list(files)
        if local and kind != 'waydroid':
            files.append(path)
            if action == 'Uninstall':
                detail += ' The local launcher will also move to Trash.'
        data = dict(kind=kind, target=target, scope=scope, detail=detail, action=action,
                    files=[str(f) for f in files], version=version, launcher=stamp(path),
                    stamps=[stamp(f) for f in files])
        if manual:
            data.update({k: v for k,v in manual.items() if k not in ('files', 'target')})
        data['optional'] = engine.extra_data(data, path, exe, flat_shared)
        data['token'] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        return data

    if exe in ('waydroid', '/usr/bin/waydroid') and args[1:3] == ['app', 'launch']:
        if (len(args) != 4 or not re.fullmatch(DOTTED, args[3]) or
                key != 'waydroid.' + args[3] or not local):
            raise Stop('This Waydroid launcher does not match its package ID.')
        name = args[3]
        if name.startswith(('com.android.', 'org.lineageos.')) or name in (
                'com.google.android.gms', 'com.google.android.gsf', 'com.google.android.setupwizard'):
            raise Stop('This is an Android system component. Manage it in Waydroid Settings.')
        return plan('waydroid', name, 'Android · Waydroid',
                    'This removes the Android app and its local data. Waydroid must be running.')

    snap = info.get_string('X-SnapInstanceName')
    if snap or path.parent == SNAPS or exe.startswith('/snap/bin/'):
        snap = snap or (exe[10:] if exe.startswith('/snap/bin/') else exe).split('.')[0]
        if (not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*(?:_[a-z0-9]{1,10})?', snap)
                or not (path.parent == SNAPS or local)
                or not key.startswith(snap + '_') or snap in SNAP_CORE):
            raise Stop('This Snap is protected or its identity could not be verified.')
        source = launcher(SNAPS / path.name)
        if (not source or source.get_string('X-SnapInstanceName') != snap or
                source.get_executable() != info.get_executable()):
            raise Stop('The launcher does not match the Snap export.')
        meta = Path('/snap') / snap / 'current/meta/snap.yaml'
        if not meta.is_file():
            raise Stop('The installed Snap could not be found.')
        return plan('snap', snap, 'Snap · All users',
                    'Removes all revisions and their local data. Automatic snapshots may be disabled.',
                    version=str(meta.resolve()))

    flat = info.get_string('X-Flatpak')
    if flat or path.parent in EXPORTS.values() or exe in ('flatpak', '/usr/bin/flatpak'):
        flat = flat or key
        if (not re.fullmatch(DOTTED, flat) or exe not in ('flatpak', '/usr/bin/flatpak')
                or 'run' not in args or flat not in args or not (key == flat or key.startswith(flat + '.'))):
            raise Stop('The Flatpak launcher could not be verified.')
        matches = []
        for scope, root in EXPORTS.items():
            if path.parent != root and not local:
                continue
            for ref in flat_refs(scope, flat):
                _, arch, branch = ref.split('/')
                if all(a in ('--branch=' + branch, '--arch=' + arch)
                       for a in args if a.startswith(('--branch=', '--arch='))):
                    matches.append((scope, ref))
        if len(matches) != 1:
            raise Stop('The Flatpak installation is missing or ambiguous. Check its branch and scope.')
        scope, ref = matches[0]
        all_refs = [r for which in EXPORTS for r in flat_refs(which, flat)]
        shared = len(all_refs) != 1
        detail = ('A second installation uses this profile. It will be kept.' if shared else
                  'Standard removal keeps the Flatpak profile.')
        return plan('flatpak', ref, 'Flatpak · ' + ('All users' if scope == 'system' else 'This user'),
                    detail, version=scope, flat_shared=shared)


    source = SYSTEM / path.name if local else path
    if local:
        original = launcher(source)
        if not original or original.get_executable() != info.get_executable():
            source = None
    if source and source.parent in (SYSTEM, Path('/usr/local/share/applications')):
        pkg = owner(source)
        if pkg:
            version = deb_version(pkg)
            plugins = check_deps(pkg) if simulate else []
            names = [name for name, _ in plugins]
            detail = 'Removes the package and its launchers. No automatic cleanup or purge.'
            if names:
                detail += ' Also removes these plug-ins: ' + ', '.join(names) + '.'
            if pkg == 'waydroid':
                detail += ' This removes the Android environment, affecting all Android apps.'
            return plan('apt', pkg, 'DEB / APT · All users', detail, version=[version, plugins])

    if local or path.parent == engine.SYSTEM_APPS:
        manual = engine.registered(path, run) if local else None
        if not manual:
            manual = engine.discover(exe, path, run)
        if manual:
            admin = bool(manual['admin'])
            kind = 'manual' if admin else 'appimage' if manual['category'] == 'image' else 'portable'
            label = {'image':'AppImage', 'bundle':'App folder', 'executable':'Standalone file'}[manual['category']]
            detail = ('Permanently deletes the listed system files for all users after administrator approval.'
                      if admin else 'Moves the listed local files to Trash. Close the app first.')
            if manual['services']:
                detail += ' Stops the listed user service after removal.'
            return plan(kind, manual['target'], label + (' · All users' if admin else ' · This user'),
                        detail, manual['files'], action='Uninstall' if admin else 'Move to Trash', manual=manual)
    if local:
        return plan('shortcut', str(path), 'Local shortcut only',
                    'No verified uninstaller was found. This only moves the shortcut to Trash. The application and its data stay installed.',
                    action='Remove Shortcut')
    raise Stop('No verified package owns this launcher. Use the original installer to remove it.\n' + filename)


def trash(paths):
    for path in paths:
        try:
            if os.path.lexists(path):
                if not engine.local_item(Path(path)):
                    raise Stop('File ownership changed.')
                if not Gio.File.new_for_path(path).trash(None):
                    raise Stop('Trash unavailable')
                if os.path.lexists(path):
                    raise Stop('The file is still present or the app recreated it.')
        except (GLib.Error, Stop) as exc:
            raise Stop(f'Could not move {path} to Trash. Earlier steps may have completed. {exc}')


def check_local(plan, selected):
    for item in plan['stamps']:
        path = Path(item[0])
        if os.path.lexists(path) and (not engine.local_item(path) or stamp(path) != tuple(item)):
            raise Stop('A local file changed. It was left in place. Check the installation.')
    for item in selected:
        path = Path(item['path'])
        if os.path.lexists(path) and (not engine.local_item(path) or path.is_symlink() or
                                     engine.fingerprint(path)[:5] != item['identity']):
            raise Stop('A profile changed. It was left in place. Check the installation.')


def remove_system(plan):

    target = Path(plan['target'])
    paths = [Path(item[0]) for item in plan['admin']]
    if (not paths or target not in paths or Path('/').stat().st_uid != 0 or
            target.parent not in (*engine.ADMIN_BASES, engine.LOCAL / 'bin')):
        raise Stop('The system installation could not be verified.')
    for path, expected in zip(paths, plan['admin']):
        if not engine.root_item(path) or engine.fingerprint(path) != expected:
            raise Stop('The installation changed. Reopen the app menu.')
        if path != target and not (path.is_symlink() or path.is_file()):
            raise Stop('Unexpected system directory.')
    if target.is_dir() and (target.parent not in engine.ADMIN_BASES or
                            engine.read_manifest(target, True) != plan['manifest']):
        raise Stop('The folder contents changed. Review the new file list.')
    if target.is_symlink() or not engine.valid(engine.strip_suffix(target.name, '.app')):
        raise Stop('Invalid installation target.')
    engine.check_packages(paths, run)
    options = ['--recursive', '--one-file-system', '--preserve-root=all'] if target.is_dir() else []
    run('/usr/bin/pkexec', '/usr/bin/rm', *options, '--', *map(str, paths), change=True)
    if any(os.path.lexists(p) for p in paths):
        raise Stop('Some system files remain. Check the installation.')


def apply(plan, token, choices=()):
    if token != plan['token']:
        raise Stop('The app or removal plan changed. Reopen the menu to review it.')
    options = plan.get('optional', [])
    if any(type(i) is not int or not 0 <= i < len(options) for i in choices):
        raise Stop('Invalid cleanup selection.')
    selected = [options[i] for i in sorted(set(choices))]
    check_local(plan, selected)
    kind, name = plan['kind'], plan['target']
    if kind == 'apt':
        packages = [p for p, _ in plan['version'][1]] + [name]
        run('/usr/bin/pkexec', '/usr/bin/dpkg', '--remove', *packages, change=True)
        for package in packages:
            state = run('/usr/bin/dpkg-query', '-W', '-f=${db:Status-Status}', package, allow=(1,))
            if state not in ('', 'config-files', 'not-installed'):
                raise Stop(f'{package} is still present. Check its status in APT.')
    elif kind == 'snap':
        run('/usr/bin/pkexec', '/usr/bin/snap', 'remove', name, change=True)
        if (Path('/snap') / name / 'current/meta/snap.yaml').exists():
            raise Stop('Snap still reports this application as installed.')
    elif kind == 'flatpak':
        scope = plan['version']
        run('/usr/bin/flatpak', 'uninstall', '--' + scope, '--app', '--noninteractive',
            '--assumeyes', 'app/' + name, change=True)
        if name in flat_refs(scope, name.split('/')[0]):
            raise Stop('Flatpak still reports this application as installed.')
    elif kind == 'waydroid':
        if name not in android_packages():
            raise Stop('Waydroid did not report this package. Check Android Settings.')
        run('/usr/bin/waydroid', 'app', 'remove', name, change=True)
        if name in android_packages():
            raise Stop('Android kept this app. It may be a system app. Check Waydroid Settings.')
    elif kind == 'manual':
        remove_system(plan)
    elif kind not in ('shortcut', 'appimage', 'portable'):
        raise Stop('Unsupported package.')
    warnings = []
    for service in plan.get('services', []):
        try:
            run('/usr/bin/systemctl', '--user', 'stop', service)
        except (Stop, OSError):
            warnings.append(f'Could not stop {service}. Sign out to stop the session.')
    check_local(plan, selected)
    trash(plan['files'])
    trash([entry['path'] for entry in selected])
    if plan.get('services'):
        try:
            run('/usr/bin/systemctl', '--user', 'daemon-reload')
        except (Stop, OSError):
            warnings.append('Sign out to refresh user services.')
    return dict(success=True, warning=' '.join(warnings), count=len(selected))


def main(argv):
    if os.geteuid() == 0:
        raise Stop('Use the extension as your desktop user.')
    if len(argv) == 3 and argv[0] == '--register':
        return {'registered': engine.register(argv[1], argv[2])}
    if len(argv) not in (2, 3, 4):
        raise Stop('Expected a desktop ID and the absolute launcher path.')
    plan = resolve(argv[0], argv[1])
    if len(argv) >= 3:
        selected = json.loads(argv[3]) if len(argv) == 4 else []
        if not isinstance(selected, list):
            raise Stop('Invalid cleanup selection.')
        return apply(plan, argv[2], selected)
    return plan


if __name__ == '__main__':
    try:
        print(json.dumps(main(sys.argv[1:])))
    except (Stop, OSError, GLib.Error, ValueError, TypeError, RuntimeError) as error:
        print(json.dumps({'error': str(error)}))
        sys.exit(1)

from pathlib import Path
from gi.repository import GLib
import os
import re
import shutil
import stat
import hashlib
import configparser

HOME = Path.home()
DATA = Path(GLib.get_user_data_dir())
APPS = DATA / 'applications'
CONFIG = Path(GLib.get_user_config_dir())
CACHE = Path(GLib.get_user_cache_dir())
STATE = (Path(GLib.get_user_state_dir()) if hasattr(GLib, 'get_user_state_dir')
         else Path(os.environ.get('XDG_STATE_HOME') or HOME / '.local/state'))
LOCAL = Path('/usr/local')
SYSTEM_APPS = LOCAL / 'share/applications'
ADMIN_BASES = (Path('/opt'), LOCAL / 'lib', LOCAL / 'opt')
USER_BASES = (HOME / '.local', HOME / '.local/lib', HOME / '.local/opt',
              HOME / 'Applications', HOME / 'opt', DATA / 'apps', DATA)
BIN = HOME / '.local/bin'
SAFE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{1,100}')
RESERVED = set('''bin sbin opt lib lib32 lib64 libexec share local src include etc usr var tmp
home media run games applications apps data config state cache user system systemd icons
themes autostart flatpak snap python python3 node java sh bash env perl ruby electron wine
gtk glib gnome kde google microsoft mozilla chromium org com io xdg-open xdg-utils
shell desktop common default linux core tools scripts init files resources documents
downloads projects work dev app browser main launcher server client start update'''.split())


def valid(name):
    return bool(SAFE.fullmatch(name)) and name.casefold() not in RESERVED


def within(path, root):
    return path == root or root in path.parents


def strip_suffix(text, suffix):
    return text[:-len(suffix)] if text.endswith(suffix) else text


def command(line):
    try:
        args = GLib.shell_parse_argv(line)[1] if line else []
        if args and args[0] in ('env', '/usr/bin/env'):
            args.pop(0)
            while args and re.match(r'^\w+=', args[0]):
                args.pop(0)
        return args[0] if args else ''
    except GLib.Error:
        return ''


def binary_for(name):
    if not name or '..' in Path(name).parts:
        return None
    if name.startswith('/'):
        return Path(name)
    if '/' in name or not SAFE.fullmatch(name):
        return None
    hit = shutil.which(name)
    if hit and Path(hit).is_absolute():
        return Path(hit)
    return BIN / name if (BIN / name).is_file() else None


def key(path, field, group='Desktop Entry'):
    try:
        if not path.is_file() or path.stat().st_size > 524288:
            return ''
        if group == 'App':
            ini = configparser.ConfigParser(interpolation=None)
            ini.read(path, encoding='utf-8')
            return ini.get(group, field, fallback='')
        doc = GLib.KeyFile.new()
        doc.load_from_file(str(path), GLib.KeyFileFlags.NONE)
        return doc.get_string(group, field) or ''
    except (OSError, GLib.Error, UnicodeError, configparser.Error):
        return ''


def local_item(path):
    try:
        return (within(path, HOME) and path != HOME and path.parent.resolve() == path.parent
                and path.lstat().st_uid == os.getuid() and not path.is_mount())
    except (RuntimeError, OSError):
        return False


def root_item(path):

    uid = Path('/').stat().st_uid
    if uid == os.getuid():
        return False
    for node in (path, *path.parents):
        st = node.lstat()
        if st.st_uid != uid:
            return False
        if stat.S_ISLNK(st.st_mode):
            if node != path:
                return False
        elif st.st_mode & 0o022:
            return False
    return not path.is_mount()


def fingerprint(path):
    s = path.lstat()
    return [str(path), s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def read_manifest(root, system=False):
    if not root.is_dir() or root.is_symlink() or root.is_mount():
        raise ValueError('Unsafe application folder.')
    dev = root.stat().st_dev
    owner = root.lstat().st_uid

    mounts = Path('/proc/self/mountinfo')
    if mounts.exists():
        for line in mounts.read_text(errors='replace').splitlines():
            where = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), line.split()[4])
            if within(Path(where), root):
                raise ValueError('A mount point is inside this installation.')
    seen = 0
    digest = hashlib.sha256()
    pending = [root]
    while pending:
        folder = pending.pop()
        for f in sorted(folder.iterdir()):
            seen += 1
            if seen > 60000:
                raise ValueError('The application folder is too large to verify.')
            s = f.lstat()
            if s.st_dev != dev or (stat.S_ISDIR(s.st_mode) and f.is_mount()):
                raise ValueError('A mounted directory is inside this application.')
            if s.st_uid != owner or (system and not f.is_symlink() and s.st_mode & 0o022):
                raise ValueError('Mixed ownership or writable system files. Use the original installer.')
            if stat.S_ISDIR(s.st_mode):
                pending.append(f)
            elif not (stat.S_ISLNK(s.st_mode) or stat.S_ISREG(s.st_mode)):
                raise ValueError('Special files inside the app require manual review.')
            digest.update(repr(fingerprint(f)).encode())
    return [seen, digest.hexdigest()]


def looks_like_bundle(root, exe, desktop):
    stem = strip_suffix(root.name, '.app').casefold()
    app_id = desktop.stem.casefold()
    names = {app_id, app_id.split('.')[-1], exe.name.casefold()}
    if not valid(stem) or stem not in names:
        return False

    for folder in (root, root / 'share/applications', root / 'usr/share/applications'):
        inside = folder / desktop.name
        if inside.is_file() and within(inside.resolve(), root):
            cmd = command(key(inside, 'Exec'))
            if Path(cmd).name.casefold() in (stem, exe.name.casefold()):
                return True
    ini = root / 'application.ini'
    if (ini.is_file() and within(ini.resolve(), root) and
            key(ini, 'Name', 'App').casefold() == stem and exe.name.casefold() == stem):
        return True
    return (exe.name.casefold() == stem and
            any(p.is_file() and within(p.resolve(), root) for p in
                (root / 'resources/app.asar', root / 'resources/app/package.json')))


def target_for(exe, path):
    raw = binary_for(exe)
    if not raw or not raw.is_file() or not os.access(raw, os.X_OK):
        return None
    real = raw.resolve()
    if not real.is_file() or any(not c.isprintable() or c in '\u202a\u202b\u202c\u202d\u202e' for c in str(real)):
        return None
    for base in ADMIN_BASES + USER_BASES:
        if not within(real, base) or len(real.relative_to(base).parts) < 2:
            continue
        root = base / real.relative_to(base).parts[0]
        if not looks_like_bundle(root, real, path):
            continue
        system = base in ADMIN_BASES
        if not (root_item(root) if system else local_item(root)):
            continue
        return root, real, system, 'bundle'
    user = local_item(real)
    system = real.parent == LOCAL / 'bin' and root_item(real)
    if not (user or system) or real.stat().st_nlink != 1:
        return None
    with real.open('rb') as stream:
        header = stream.read(11)
    if (user and real.suffix.casefold() == '.appimage' and header.startswith(b'\x7fELF')
            and header[8:] in (b'AI\x01', b'AI\x02')):
        return real, real, False, 'image'
    name = real.stem.casefold()
    if (real.parent in (BIN, HOME / 'bin', HOME / 'Applications', LOCAL / 'bin')
            and name in (path.stem.casefold(), path.stem.split('.')[-1].casefold())
            and valid(name) and header.startswith((b'\x7fELF', b'#!'))):
        return real, real, system, 'executable'
    return None


def related_commands(raw, target):
    p = binary_for(command(raw))
    if p is None:
        return False
    try:
        return within(p.resolve(), target)
    except (RuntimeError, OSError):
        return False


def check_packages(paths, run):
    if not paths:
        return
    queries = []
    for path in paths:
        if any(c in str(path) for c in '*?[]\\\n'):
            raise ValueError('Unsafe path for ownership check.')
        queries.append(str(path))
        if path.is_dir() and not path.is_symlink():
            queries.append(str(path) + '/*')
    if run('/usr/bin/dpkg-query', '-S', *queries, allow=(1,)):
        raise ValueError('A Debian package owns part of this installation. Shared files were protected.')


def service_command(path):

    if not path.is_file() or path.is_symlink() or path.stat().st_size > 65536:
        return ''
    lines = path.read_text(errors='replace').splitlines()
    commands = [s.split('=', 1)[1].strip() for s in lines if re.match(r'^\s*ExecStart\s*=', s)]
    if len(commands) != 1 or commands[0].endswith('\\'):
        return ''
    return commands[0]


def associations(desktop, target, system, run):
    user_paths, admin, services, notes = set(), set(), [], []
    names = {desktop.stem.casefold(), desktop.stem.split('.')[-1].casefold(),
             strip_suffix(target.name, '.app').casefold()}
    names = {n for n in names if valid(n)}
    icon = key(desktop, 'Icon')
    shared_icon = False
    for folder in (APPS, CONFIG / 'autostart', SYSTEM_APPS, Path('/usr/share/applications'),
                   Path('/etc/xdg/autostart')):
        for file in sorted(folder.glob('*.desktop')):
            if file == desktop:
                continue
            linked = related_commands(key(file, 'Exec'), target)
            if not linked:
                if not file.is_symlink() and key(file, 'Exec'):
                    try:
                        refs = GLib.shell_parse_argv(key(file, 'Exec'))[1][1:]
                    except GLib.Error:
                        refs = []
                    if any(a.startswith('/') and within(Path(a), target) for a in refs):
                        raise ValueError('Another launcher references this installation: ' + file.name)
                if icon and key(file, 'Icon') == icon:
                    shared_icon = True
                continue
            stem = file.stem.casefold()
            matched = stem in names or any(stem == n + suffix for n in names
                      for suffix in ('-url-handler', '-autostart', '-handler', '-daemon', '-applet'))
            if not matched:
                raise ValueError('The executable is shared with ' + file.name + '. Review both launchers first.')
            if folder in (APPS, CONFIG / 'autostart') and local_item(file):
                user_paths.add(file)
            elif system and folder == SYSTEM_APPS and root_item(file) and not file.is_symlink():
                admin.add(file)
            else:
                raise ValueError('Another launcher also needs this app: ' + str(file))
    for folder in (BIN, HOME / 'bin', LOCAL / 'bin'):
        for link in folder.glob('*'):
            if not link.is_symlink():
                continue
            try:
                dest = link.resolve()
            except (OSError, RuntimeError):
                continue
            if not within(dest, target):
                continue
            if link.name.casefold() not in names:
                raise ValueError('Another command also needs this app: ' + str(link))
            if folder == LOCAL / 'bin' and system and root_item(link):
                admin.add(link)
            elif local_item(link):
                user_paths.add(link)
            else:
                raise ValueError('Shared command link requires review.')
    units = CONFIG / 'systemd/user'
    for folder in (units, LOCAL / 'lib/systemd/user', Path('/usr/lib/systemd/user'),
                   Path('/etc/systemd/user'), LOCAL / 'lib/systemd/system', Path('/etc/systemd/system')):
        for service in sorted(folder.glob('*.service')):
            if not related_commands(service_command(service), target):
                continue
            if service.stem.casefold() not in names:
                raise ValueError('Shared with service ' + service.name)
            if folder == units and local_item(service):
                user_paths.add(service)
            elif system and folder == LOCAL / 'lib/systemd/user' and root_item(service):
                admin.add(service)
            else:
                raise ValueError('A system service depends on this app: ' + service.name)
            services.append(service.name)
            for link in units.glob('*.wants/' + service.name):
                if link.is_symlink() and link.resolve() == service and local_item(link):
                    user_paths.add(link)
    if icon and not shared_icon and icon.casefold() in names and valid(icon):
        for base in (DATA, LOCAL / 'share'):
            for ext in ('.png', '.svg', '.xpm'):
                for file in (base / 'icons').glob('hicolor/*/apps/' + icon + ext):
                    if file.is_symlink() or not file.is_file():
                        continue
                    if base == DATA and local_item(file):
                        user_paths.add(file)
                    elif system and base == LOCAL / 'share' and root_item(file):
                        admin.add(file)
    if system:
        admin.add(target)
        if desktop.parent == SYSTEM_APPS:
            if not root_item(desktop) or desktop.is_symlink():
                raise ValueError('Unsafe system launcher.')
            admin.add(desktop)
    else:
        user_paths.add(target)
    if len(user_paths) + len(admin) > 48:
        raise ValueError('Too many linked files for one app. Review the installation manually.')
    check_packages(sorted(admin), run)
    return sorted(user_paths), sorted(admin), sorted(set(services)), notes


def discover(exe, desktop, run):
    found = target_for(exe, desktop)
    if not found:
        return None
    target, binary, system, category = found
    if desktop.parent != APPS and (not system or desktop.parent != SYSTEM_APPS):
        return None
    manifest = read_manifest(target, system) if category == 'bundle' else None
    user, admin, services, notes = associations(desktop, target, system, run)
    return dict(target=str(target), binary=str(binary), category=category, files=user,
                admin=[fingerprint(f) for f in admin], services=services, manifest=manifest,
                notes=notes)


def extra_data(plan, desktop, exe, flat_shared=False):
    kind = plan['kind']
    if kind in ('shortcut', 'snap', 'waydroid'):
        return []
    result = []
    def propose(path, label):
        if (local_item(path) and not path.is_symlink() and (path.is_dir() or path.is_file())
                and not any(within(path, Path(f)) or within(Path(f), path)
                            for f in plan['files'])):

            result.append(dict(path=str(path), label=label, identity=fingerprint(path)[:5]))
    if kind == 'flatpak':
        if not flat_shared:
            propose(HOME / '.var/app' / plan['target'].split('/')[0], 'Flatpak profile')
        return result
    key_id = desktop.stem
    real = Path(plan.get('binary', exe))
    app_name = key_id.split('.')[-1]
    candidates = {key_id}
    if kind == 'apt':
        pkg = plan['target'].split(':')[0]
        if pkg == 'waydroid':
            return []
        if pkg.casefold() == app_name.casefold() or pkg.casefold() == real.name.casefold():
            candidates.add(pkg)
    else:
        folder = strip_suffix(Path(plan['target']).name, '.app')
        if folder.casefold() == app_name.casefold() or real.stem.casefold() == app_name.casefold():
            candidates.add(app_name)

    names = {n for name in candidates for n in (name, name.lower()) if valid(n)}
    for root, label in ((CONFIG, 'Settings / profile'), (CACHE, 'Cache'), (DATA, 'App data'), (STATE, 'Saved state')):
        for name in sorted(names):
            propose(root / name, label)
            if root == CONFIG:
                propose(root / (name + '.conf'), 'Settings')
    return result


def registration(desktop, target):
    if (desktop.parent != APPS or not local_item(desktop) or desktop.is_symlink() or
            not desktop.is_file() or not valid(desktop.stem) or desktop.suffix != '.desktop'):
        raise ValueError('Choose a local .desktop launcher.')
    if (target.parent not in (HOME / 'Applications', HOME / 'opt', HOME / '.local/opt',
                              HOME / '.local/lib', DATA / 'apps') or not valid(target.name)
            or not local_item(target) or target.is_symlink() or not target.is_dir()):
        raise ValueError('Choose an owned application folder directly under ~/Applications, ~/opt, ~/.local/opt, ~/.local/lib or the XDG apps folder.')
    def points_to_folder(file):
        line = key(file, 'Exec')
        if not line:
            return False
        try:
            args = GLib.shell_parse_argv(line)[1]
        except GLib.Error:
            return False
        paths = [Path(arg) for arg in args if arg.startswith('/')]
        exe = binary_for(command(line))
        if exe:
            paths.append(exe)
        return any(p.is_file() and within(p.resolve(), target) for p in paths)
    if not points_to_folder(desktop):
        raise ValueError('The launcher does not reference an application file inside this folder.')
    for directory in (APPS, SYSTEM_APPS, Path('/usr/share/applications'), CONFIG / 'autostart'):
        for other in directory.glob('*.desktop'):
            if other != desktop and points_to_folder(other):
                raise ValueError('Another launcher uses this folder: ' + other.name)
    return dict(folder=str(target), identity=fingerprint(target)[:5],
                command=hashlib.sha256(key(desktop, 'Exec').encode()).hexdigest())


def record_path(desktop):
    return STATE / 'appgrid-uninstall-plus' / (desktop.name + '.json')


def register(desktop_id, folder):
    import json
    import tempfile
    if '/' in desktop_id or not desktop_id.endswith('.desktop'):
        raise ValueError('Use a desktop ID ending in .desktop.')
    desktop = APPS / desktop_id
    target = Path(folder).expanduser().absolute()
    record = registration(desktop, target)
    read_manifest(target)
    dest = record_path(desktop)
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not local_item(dest.parent) or dest.parent.is_symlink():
        raise ValueError('Unsafe registry directory.')
    with tempfile.NamedTemporaryFile(dir=dest.parent, mode='w', delete=False) as tmp:
        json.dump(record, tmp)
    os.replace(tmp.name, dest)
    return str(target)


def registered(desktop, run):
    import json
    dest = record_path(desktop)
    if not dest.exists():
        return None
    if not local_item(dest) or dest.is_symlink() or not dest.is_file() or dest.stat().st_size > 4096:
        raise ValueError('Invalid registration record.')
    rec = json.loads(dest.read_text())
    if not isinstance(rec, dict) or not isinstance(rec.get('folder'), str):
        raise ValueError('Invalid registration record.')
    target = Path(rec['folder'])
    if rec != registration(desktop, target):
        raise ValueError('The registered app changed. Review it and register the folder again.')
    user, admin, services, notes = associations(desktop, target, False, run)
    return dict(target=str(target), binary=str(target), category='bundle', files=user + [dest],
                admin=[], services=services, manifest=read_manifest(target), notes=notes)

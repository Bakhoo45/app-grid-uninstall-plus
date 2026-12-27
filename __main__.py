import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile
from gi.repository import Gio, GLib, GioUnix

UUID = 'appgrid-uninstall-plus@local'
PREVIOUS = 'appgrid-uninstall@i-soumya18.github.io'
base = Path(GLib.get_user_data_dir()) / 'gnome-shell/extensions'
target = base / UUID
marker = target / '.previous-enabled'
args = argparse.ArgumentParser(description='Install App Grid Uninstall Plus for this user.')
args.add_argument('--restore', action='store_true', help='Disable Plus and switch back to the previous extension if it was enabled.')
args.add_argument('--check', action='store_true', help='Check requirements without making changes.')
args.add_argument('--register', nargs=2, metavar=('ID.desktop', 'FOLDER'), help='Associate a local app with its dedicated installation folder.')
args.add_argument('--inspect', metavar='ID.desktop', help='Read a removal plan without uninstalling.')
opts = args.parse_args()
if os.geteuid() == 0:
    sys.exit('Run without sudo from your GNOME desktop.')
if opts.register or opts.inspect:
    if opts.check or opts.restore or (opts.register and opts.inspect):
        sys.exit('Select exactly one action.')
    sys.path.insert(0, str(Path(sys.argv[0]).resolve()))
    import engine
    try:
        if opts.register:
            print('Registered', engine.register(*opts.register))
        else:
            import backend
            info = GioUnix.DesktopAppInfo.new(opts.inspect)
            plan = backend.resolve(opts.inspect, info.get_filename())
            print(plan['scope'], plan['target'])
            print(plan['detail'])
            for item in plan.get('admin', []):
                print('Permanent removal  ', item[0])
            for item in plan['files']:
                print('Move to Trash      ', item)
            for item in plan['optional']:
                print('Optional cleanup   ', item['path'])
    except Exception as e:
        sys.exit(str(e))
    sys.exit(0)
version = subprocess.check_output(['/usr/bin/gnome-shell', '--version'], text=True).strip()
if not opts.restore and not version.split()[-1].split('.')[0] == '50':
    sys.exit('This build targets GNOME Shell 50. Detected ' + version)
settings = Gio.Settings.new('org.gnome.shell')
enabled = list(settings.get_strv('enabled-extensions'))
disabled = list(settings.get_strv('disabled-extensions'))
if not all(settings.is_writable(k) for k in ('enabled-extensions', 'disabled-extensions')):
    sys.exit('GNOME extension preferences are locked.')
if opts.check:
    print(version, '· Requirements met. No changes made.')
    sys.exit(0)
if opts.restore:
    if not target.is_dir():
        sys.exit('Plus is not installed.')
    enabled = [s for s in enabled if s != UUID]
    if marker.is_file() and (base / PREVIOUS).is_dir():
        disabled = [s for s in disabled if s != PREVIOUS]
        if PREVIOUS not in enabled:
            enabled.append(PREVIOUS)
else:
    archive = Path(sys.argv[0]).resolve()
    if not zipfile.is_zipfile(archive):
        sys.exit('Run the ZIP file directly with /usr/bin/python3 -I.')
    if target.is_symlink():
        sys.exit('Plus is installed through a symbolic link. The linked files were left alone.')
    backup = None
    previously_enabled = marker.is_file()
    if target.exists():
        import tempfile
        meta = json.loads((target / 'metadata.json').read_text())
        if meta.get('uuid') != UUID or meta.get('version') != 1:
            sys.exit('Plus is already installed. Enable it in Extensions.')
        backup = Path(tempfile.mkdtemp(prefix='plus-v1-', dir=base.parent)) / UUID
        target.rename(backup)
        print('Previous Plus version saved at', backup)
    try:
        subprocess.run(['/usr/bin/gnome-extensions', 'install', str(archive)], check=True)
    except Exception:
        if backup and not target.exists():
            backup.rename(target)
        raise
    if previously_enabled:
        marker.touch()
    if not (target / 'extension.js').is_file() or not (target / 'backend.py').is_file():
        sys.exit('Installation could not be verified. Your settings were left alone.')
    if PREVIOUS in enabled and PREVIOUS not in disabled:
        marker.touch()
        print('Switching off App Grid Uninstall v6. Its files and preferences are preserved.')
    enabled = [s for s in enabled if s not in (PREVIOUS, UUID)] + [UUID]
    disabled = [s for s in disabled if s != UUID]
settings.delay()
if not settings.set_strv('enabled-extensions', enabled) or not settings.set_strv('disabled-extensions', disabled):
    settings.revert()
    sys.exit('Could not change extension settings.')
settings.apply()
Gio.Settings.sync()
if settings.get_boolean('disable-user-extensions'):
    print('Turn on the global switch in Extensions to use user extensions.')
print('Previous configuration selected.' if opts.restore else 'App Grid Uninstall Plus installed.')
print('Log out of Ubuntu and log back in to finish.')

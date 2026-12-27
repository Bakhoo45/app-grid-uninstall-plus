import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, call

sandbox = tempfile.TemporaryDirectory()
home = Path(sandbox.name)
os.environ.update(HOME=str(home), XDG_DATA_HOME=str(home / '.local/share'),
                  XDG_CONFIG_HOME=str(home / '.config'), XDG_CACHE_HOME=str(home / '.cache'),
                  GIO_USE_VFS='local')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backend as b
assert b.HOME == home and b.engine.within(b.APPS, home)
b.APPS.mkdir(parents=True)


def fixture(name, executable, extra=''):
    path = b.APPS / (name + '.desktop')
    path.write_text('[Desktop Entry]\nName=Example\nType=Application\nExec=' + executable + '\n' + extra)
    return path.name, str(path)


def mock_plan(kind, target, version=''):
    return dict(kind=kind, target=target, version=version, token='test', files=[], stamps=[])


for name in ('test-link', 'test-image', 'test-fake', 'test-edited', 'org.example.App',
             'waydroid.org.example.Test'):
    fixture(name, '/usr/bin/true')


class Tests(unittest.TestCase):
    @patch.object(b, 'run')
    def test_flatpak_scopes(self, run):
        for scope in ('user', 'system'):
            ref = 'org.example.App/x86_64/stable'
            run.reset_mock()
            run.side_effect = ['', '']
            b.apply(mock_plan('flatpak', ref, scope), 'test')
            run.assert_has_calls([call('/usr/bin/flatpak', 'uninstall', '--' + scope, '--app',
                                       '--noninteractive', '--assumeyes', 'app/' + ref, change=True)])

    @patch.object(b, 'run', return_value='org.example.App/x86_64/stable')
    def test_ambiguous_flatpak(self, run):
        launcher = fixture('org.example.App', '/usr/bin/flatpak run org.example.App',
                           'X-Flatpak=org.example.App\n')
        with self.assertRaisesRegex(b.Stop, 'ambiguous'):
            b.resolve(*launcher)

    @patch.object(b, 'run')
    def test_apt_exact_targets(self, run):
        run.side_effect = ['', 'config-files', '']
        b.apply(mock_plan('apt', 'demo', ['1', [('demo-plugin-one', '1')]]), 'test')
        self.assertEqual(run.call_args_list[0], call('/usr/bin/pkexec', '/usr/bin/dpkg',
                         '--remove', 'demo-plugin-one', 'demo', change=True))

    @patch.object(b, 'run', return_value='Remv demo [1]\nRemv ubuntu-desktop [1]')
    def test_reverse_dependencies(self, run):
        with self.assertRaisesRegex(b.Stop, 'ubuntu-desktop'):
            b.check_deps('demo')

    @patch.object(b, 'run', return_value='installed|yes|no|optional|install|1')
    def test_essential(self, run):
        with self.assertRaises(b.Stop):
            b.deb_version('demo')

    @patch.object(b, 'run', return_value='')
    def test_snap(self, run):
        b.apply(mock_plan('snap', 'dummy-test-app'), 'test')
        run.assert_called_once_with('/usr/bin/pkexec', '/usr/bin/snap', 'remove',
                                    'dummy-test-app', change=True)

    @patch.object(b, 'run')
    def test_android_verify(self, run):
        packages = 'packageName: org.example.App\npackageName: org.example.Other'
        run.side_effect = [packages, '', packages]
        with self.assertRaisesRegex(b.Stop, 'Android kept'):
            b.apply(mock_plan('waydroid', 'org.example.App'), 'test')
        run.side_effect = [packages, '', 'packageName: org.example.Other']
        b.apply(mock_plan('waydroid', 'org.example.App'), 'test')

    @patch.object(b, 'run', return_value='')
    def test_android_stopped(self, run):
        with self.assertRaisesRegex(b.Stop, 'Start Waydroid'):
            b.apply(mock_plan('waydroid', 'org.example.App'), 'test')
        self.assertEqual(run.call_count, 1)

    def test_android_launcher(self):
        path = fixture('waydroid.org.example.Test', '/usr/bin/waydroid app launch org.example.Test')
        self.assertEqual(b.resolve(*path)['kind'], 'waydroid')
        path = fixture('waydroid.org.example.Test', '/usr/bin/waydroid app launch org.example.Other')
        with self.assertRaises(b.Stop):
            b.resolve(*path)

    @patch.object(b, 'run')
    def test_changed_plan(self, run):
        with self.assertRaises(b.Stop):
            b.apply(mock_plan('snap', 'example'), 'wrong')
        run.assert_not_called()

    def test_shortcut_never_runs_exec(self):
        sentinel = home / 'sentinel'
        path = fixture('test-link', f'/usr/bin/touch {sentinel}')
        p = b.resolve(*path)
        self.assertEqual(p['kind'], 'shortcut')
        self.assertEqual(p['files'], [path[1]])
        b.apply(p, p['token'])
        self.assertFalse(sentinel.exists())
        self.assertFalse(Path(path[1]).exists())

    def test_appimage_trash(self):
        binary = home / 'Test App.AppImage'
        binary.write_bytes(b'\x7fELF' + bytes(4) + b'AI\x02')
        binary.chmod(0o700)
        path = fixture('test-image', f'"{binary}" %U')
        p = b.resolve(*path)
        self.assertEqual(p['kind'], 'appimage')
        b.apply(p, p['token'])
        self.assertFalse(binary.exists())
        self.assertFalse(Path(path[1]).exists())
        self.assertTrue((b.APPS.parent / 'Trash/files' / binary.name).is_file())

    def test_fake_image(self):
        binary = home / 'Fake.AppImage'
        binary.write_bytes(b'not an appimage')
        binary.chmod(0o700)
        path = fixture('test-fake', str(binary))
        self.assertEqual(b.resolve(*path)['kind'], 'shortcut')

    def test_replaced_launcher(self):
        path = fixture('test-edited', '/usr/bin/true')
        p = b.resolve(*path)
        Path(path[1]).write_text('edited')
        with self.assertRaises(b.Stop):
            b.apply(p, p['token'])
        self.assertEqual(Path(path[1]).read_text(), 'edited')


if __name__ == '__main__':
    unittest.main()

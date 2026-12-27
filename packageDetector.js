import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export class PackageDetector {
    constructor(root, app) {
        const info = app.get_app_info();
        if (!info || !info.get_filename() || !app.get_id())
            throw new Error('There is no desktop launcher for this app.');
        this._argv = ['/usr/bin/python3', '-I', '-B',
            GLib.build_filenamev([root, 'backend.py']), app.get_id(), info.get_filename()];
    }

    inspect() {
        return this._run(this._argv);
    }

    remove(plan, selected = []) {
        if (!/^[a-f0-9]{64}$/.test(plan.token))
            throw new Error('The confirmation has expired.');
        return this._run([...this._argv, plan.token, JSON.stringify(selected)]);
    }

    _run(argv) {
        return new Promise((resolve, reject) => {
            const proc = Gio.Subprocess.new(argv,
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE);
            proc.communicate_utf8_async(null, null, (process, result) => {
                try {
                    const [, out, err] = process.communicate_utf8_finish(result);
                    if (!out)
                        throw new Error((err || '').trim().slice(-400) || 'The uninstaller stopped unexpectedly.');
                    const response = JSON.parse(out);
                    if (response.error || !process.get_successful())
                        throw new Error(response.error || 'Package operation failed.');
                    resolve(response);
                } catch (error) {
                    reject(error);
                }
            });
        });
    }
}

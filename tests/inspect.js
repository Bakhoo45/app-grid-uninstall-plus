import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
let DesktopAppInfo;
try {
    DesktopAppInfo = (await import('gi://GioUnix')).default.DesktopAppInfo;
} catch (_) {
    DesktopAppInfo = Gio.DesktopAppInfo;
}
import {PackageDetector} from '../packageDetector.js';

const [path] = GLib.filename_from_uri(import.meta.url);
const root = GLib.path_get_dirname(GLib.path_get_dirname(path));
for (const id of ARGV) {
    const info = DesktopAppInfo.new(id);
    const app = {get_id: () => id, get_app_info: () => info};
    const plan = await new PackageDetector(root, app).inspect();
    if (!plan.token || !plan.kind || !plan.target)
        throw new Error('Incomplete plan');
    print(id, plan.scope, plan.target);
}

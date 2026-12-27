import {RemovalNotice} from './notifications.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {PackageDetector} from './packageDetector.js';
import {ask} from './confirmDialog.js';
import {SystemAppGuard} from './systemAppGuard.js';

export class UninstallManager {
    constructor(extension) {
        this._notice = new RemovalNotice();
        this._path = extension.path;
        this._settings = extension.getSettings();
        this._guard = new SystemAppGuard(this._settings);
        this._active = true;
        this._busy = false;
        this._dialog = null;
    }

    destroy() {
        this._active = false;
        if (this._dialog)
            this._dialog.close();
        this._notice.clear();
    }

    async _prompt(...args) {
        const {dialog, answer} = ask(...args);
        this._dialog = dialog;
        try {
            return await answer;
        } finally {
            this._dialog = null;
        }
    }

    async startUninstall(app) {
        if (!this._active)
            return;
        if (this._busy) {
            Main.notify('App Grid Uninstall Plus', 'Another app is already being checked or removed.');
            return;
        }
        this._busy = true;
        const name = app.get_name();
        let started = false;
        try {
            if (this._guard.isProtected(app))
                throw new Error('This app is protected.');
            const detector = new PackageDetector(this._path, app);
            const plan = await detector.inspect();
            if (!this._active)
                return;
            const allowed = () => this._settings.get_boolean('enable-for-' + plan.kind);
            if (!allowed())
                throw new Error('This type of removal is disabled in the extension settings.');
            const title = plan.kind === 'shortcut' ? 'Remove the shortcut for “' + name + '”?' :
                'Uninstall “' + name + '”?';
            const body = [plan.scope, plan.target].join('\n');
            const approved = await this._prompt(title, body, plan.action, plan);
            if (approved && this._active && (approved.length || (plan.admin && plan.admin.length))) {
                const data = approved.length ? 'Move ' + approved.length + ' selected data locations to Trash. ' : '';
                const admin = (plan.admin && plan.admin.length) ? 'Permanently delete the reviewed system files for all users. ' : '';
                const confirm = await this._prompt('Confirm removal of “' + name + '”',
                    admin + data + 'Close the application and save your work first.', 'Confirm removal');
                if (!confirm)
                    return;
            }
            if (!approved || !this._active || !allowed() || this._guard.isProtected(app))
                return;
            started = true;
            Main.overview.hide();
            this._notice.update('Removing ' + name + '…', plan.scope);
            const result = await detector.remove(plan, approved);
            if (!result.success)
                throw new Error('Removal could not be verified.');
            if (!this._active)
                return;
            if (result.warning) {
                this._notice.update(name + ' needs attention', result.warning, true);
            } else if (this._settings.get_boolean('notify-on-success')) {
                const shortcut = plan.kind === 'shortcut';
                const detail = result.count ? result.count + ' data locations moved to Trash.' : plan.scope;
                this._notice.update(shortcut ? 'Shortcut removed' : name + ' removed',
                    shortcut ? name + ' remains installed.' : detail, true);
            } else {
                this._notice.clear();
            }
        } catch (e) {
            if (!this._active)
                return;
            const title = started ? 'Check removal of “' + name + '”' : 'Cannot uninstall “' + name + '”';
            if (started)
                this._notice.update(title, e.message, true);
            else
                await this._prompt(title, e.message);
        } finally {
            this._busy = false;
        }
    }
}

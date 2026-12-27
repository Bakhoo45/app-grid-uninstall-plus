import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';

export class RemovalNotice {
    constructor() {
        this.current = null;
    }

    _track(note) {
        this.current = note;
        note.connect('destroy', () => {
            if (this.current === note)
                this.current = null;
        });
    }

    _classic(title, body) {
        let note = this.current;
        if (note && typeof note.update === 'function') {
            note.update(title, body);
            note.source.showNotification(note);
            return;
        }
        this.clear();
        const source = new MessageTray.Source('App Grid Uninstall Plus', 'user-trash-symbolic');
        Main.messageTray.add(source);
        try {
            note = new MessageTray.Notification(source, title, body);
            this._track(note);
            note.setTransient(false);
            source.showNotification(note);
        } catch (error) {
            source.destroy();
            throw error;
        }
    }

    update(title, body, final = false) {
        try {
            if (typeof MessageTray.getSystemSource !== 'function') {
                this._classic(title, body);
            } else if (this.current) {
                this.current.title = title;
                this.current.body = body;
                this.current.acknowledged = false;
            } else {
                const source = MessageTray.getSystemSource();
                const note = new MessageTray.Notification({
                    source, title, body, isTransient: false, forFeedback: true,
                    iconName: 'user-trash-symbolic',
                });
                this._track(note);
                source.addNotification(note);
            }
        } catch (error) {
            this.clear();
            try {
                Main.notify(title, body);
            } catch (fallback) {
                logError(fallback);
            }
        }
        if (final)
            this.current = null;
    }

    clear() {
        const current = this.current;
        this.current = null;
        if (current)
            current.destroy();
    }
}

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';

export class RemovalNotice {
    constructor() {
        this.current = null;
    }

    update(title, body, final = false) {
        try {
            if (this.current) {
                this.current.title = title;
                this.current.body = body;
                this.current.acknowledged = false;
            } else {
                const source = MessageTray.getSystemSource();
                const note = new MessageTray.Notification({
                    source, title, body, isTransient: false, forFeedback: true,
                    iconName: 'user-trash-symbolic',
                });
                this.current = note;
                note.connect('destroy', () => {
                    if (this.current === note)
                        this.current = null;
                });
                source.addNotification(note);
            }
        } catch (error) {
            this.clear();
            console.warn('Uninstall notification failed: ' + error.message);
            try {
                Main.notify(title, body);
            } catch (fallback) {
                console.warn(fallback.message);
            }
        }
        if (final)
            this.current = null;
    }

    clear() {
        try {
            this.current?.destroy();
        } catch (error) {
            console.warn(error.message);
        }
        this.current = null;
    }
}

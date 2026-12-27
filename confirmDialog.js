import * as Config from 'resource:///org/gnome/shell/misc/config.js';
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import * as CheckBox from 'resource:///org/gnome/shell/ui/checkBox.js';
import * as Dialog from 'resource:///org/gnome/shell/ui/dialog.js';
import * as ModalDialog from 'resource:///org/gnome/shell/ui/modalDialog.js';

function shortPath(value) {
    const home = GLib.get_home_dir() + '/';
    return value.startsWith(home) ? '~/' + value.slice(home.length) : value;
}

function preview(dialog, plan) {
    const scroll = new St.ScrollView({
        hscrollbar_policy: St.PolicyType ? St.PolicyType.NEVER : 2,
        vscrollbar_policy: St.PolicyType ? St.PolicyType.AUTOMATIC : 1,
        style: 'max-height: 16em;',
        x_expand: true,
    });
    const list = new St.BoxLayout({
        ...(parseInt(Config.PACKAGE_VERSION, 10) >= 48
            ? {orientation: Clutter.Orientation.VERTICAL} : {vertical: true}),
        x_expand: true, style: 'spacing: 8px; padding: 4px 12px;',
    });
    if (typeof scroll.set_child === 'function')
        scroll.set_child(list);
    else if (typeof scroll.add_actor === 'function')
        scroll.add_actor(list);
    else
        scroll.add_child(list);
    dialog.contentLayout.add_child(scroll);
    function text(value, heading = false) {
        const label = new St.Label({text: value, x_expand: true,
            style: heading ? 'font-weight: bold; padding-top: 4px;' : 'font-size: 0.94em;'});
        label.clutter_text.line_wrap = true;
        label.clutter_text.line_wrap_mode = Pango.WrapMode.WORD_CHAR;
        label.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
        list.add_child(label);
    }
    function checkbox(value) {
        const box = new CheckBox.CheckBox(value);
        if (typeof box.getLabelActor === 'function')
            box.getLabelActor().clutter_text.line_wrap_mode = Pango.WrapMode.WORD_CHAR;
        list.add_child(box);
        return box;
    }
    text(plan.detail);
    if (plan.manifest)
        text('Installation folder · ' + plan.manifest[0] + ' entries including subfolders', true);
    if ((plan.admin && plan.admin.length)) {
        text('Delete permanently · All users', true);
        for (const row of plan.admin)
            text(row[0]);
    }
    if ((plan.files && plan.files.length)) {
        text('Move to Trash · This user', true);
        for (const file of plan.files)
            text(shortPath(file));
    }
    if (!(plan.optional && plan.optional.length))
        return [];
    text('Standard uninstall keeps the data below.', true);
    text('Review each match. Profiles may contain accounts, history or personal files.');
    const all = checkbox('Complete uninstall · Move all listed data to Trash');
    const items = plan.optional.map(row => checkbox(row.label + '\n' + shortPath(row.path)));
    all.connect('clicked', () => {
        for (const box of items)
            box.checked = all.checked;
    });
    for (const box of items) {
        box.connect('clicked', () => {
            all.checked = items.every(b => b.checked);
        });
    }
    return items;
}

export function ask(title, description, action = null, plan = null) {
    const dialog = new ModalDialog.ModalDialog({styleClass: 'prompt-dialog'});
    if (typeof Dialog.MessageDialogContent === 'function') {
        dialog.contentLayout.add_child(new Dialog.MessageDialogContent({title, description}));
    } else {
        for (const value of [title, description]) {
            const label = new St.Label({text: value});
            label.clutter_text.line_wrap = true;
            label.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
            dialog.contentLayout.add_child(label);
        }
    }
    let approved = null;
    const choices = plan ? preview(dialog, plan) : [];
    const answer = new Promise(resolve => {
        dialog.connect('closed', () => resolve(approved));
        dialog.connect('destroy', () => resolve(null));
    });
    dialog.addButton({
        label: action ? 'Cancel' : 'Close',
        action: () => dialog.close(),
        key: Clutter.KEY_Escape,
        default: true,
    });
    if (action) {
        const button = dialog.addButton({
            label: action,
            action: () => {
                approved = choices.map((box, i) => box.checked ? i : -1).filter(i => i >= 0);
                dialog.close();
            },
        });
        if (button)
            button.add_style_class_name('destructive-action');
    }
    if (!dialog.open()) {
        dialog.destroy();
        throw new Error('Close other dialogs and try again.');
    }
    return {dialog, answer};
}

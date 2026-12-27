const {Gtk, Gio} = imports.gi;
const ExtensionUtils = imports.misc.extensionUtils;

function init() {}

function buildPrefsWidget() {
    const settings = ExtensionUtils.getSettings('org.gnome.shell.extensions.appgrid-uninstall-plus');
    const grid = new Gtk.Grid({
        column_spacing: 24,
        row_spacing: 12,
        margin_top: 16,
        margin_bottom: 16,
        margin_start: 16,
        margin_end: 16,
    });
    const options = [
        ['notify-on-success', 'Show a notification after removal'],
        ['enable-for-flatpak', 'Flatpak'],
        ['enable-for-snap', 'Snap'],
        ['enable-for-apt', 'DEB / APT'],
        ['enable-for-waydroid', 'Android apps in Waydroid'],
        ['enable-for-appimage', 'AppImage'],
        ['enable-for-portable', 'Supported portable apps'],
        ['enable-for-manual', 'Verified system-wide manual installs'],
        ['enable-for-shortcut', 'Remove unrecognized local shortcuts only'],
    ];
    options.forEach(([name, title], index) => {
        const label = new Gtk.Label({label: title, xalign: 0, hexpand: true});
        const toggle = new Gtk.Switch({valign: Gtk.Align.CENTER});
        settings.bind(name, toggle, 'active', Gio.SettingsBindFlags.DEFAULT);
        grid.attach(label, 0, index, 1, 1);
        grid.attach(toggle, 1, index, 1, 1);
    });
    if (typeof grid.show_all === 'function')
        grid.show_all();
    return grid;
}

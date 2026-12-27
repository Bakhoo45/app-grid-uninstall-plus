import Adw from 'gi://Adw';
import Gio from 'gi://Gio';

import {ExtensionPreferences, gettext as _} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

export default class AppGridUninstallPreferences extends ExtensionPreferences {
  fillPreferencesWindow(window) {
    const settings = this.getSettings();

    const page = new Adw.PreferencesPage({
      title: _('General'),
      icon_name: 'preferences-system-symbolic',
    });

    const behaviorGroup = new Adw.PreferencesGroup({
      title: _('Behavior'),
    });

    const notifyRow = new Adw.SwitchRow({
      title: _('Success Notifications'),
      subtitle: _('Show a notification when an app is successfully removed'),
    });
    settings.bind(
      'notify-on-success',
      notifyRow,
      'active',
      Gio.SettingsBindFlags.DEFAULT
    );
    behaviorGroup.add(notifyRow);

    page.add(behaviorGroup);

    const packageGroup = new Adw.PreferencesGroup({
      title: _('Package Types'),
      description: _('Choose which removals to allow. Every removal requires confirmation.'),
    });

    for (const [key, label] of [
      ['enable-for-flatpak', _('Flatpak')],
      ['enable-for-snap', _('Snap')],
      ['enable-for-apt', _('DEB / APT')],
      ['enable-for-waydroid', _('Android apps in Waydroid')],
      ['enable-for-appimage', _('AppImage')],
      ['enable-for-portable', _('Supported portable apps')],
      ['enable-for-manual', _('Verified system-wide manual installs')],
      ['enable-for-shortcut', _('Remove unrecognized local shortcuts only')],
    ]) {
      const row = new Adw.SwitchRow({title: label});
      settings.bind(key, row, 'active', Gio.SettingsBindFlags.DEFAULT);
      packageGroup.add(row);
    }

    page.add(packageGroup);
    window.add(page);
  }
}

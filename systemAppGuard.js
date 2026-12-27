const PROTECTED_APP_IDS = new Set([
  'org.gnome.Nautilus',
  'org.gnome.Settings',
  'org.gnome.Shell',
  'org.gnome.Terminal',
  'org.gnome.Ptyxis',
  'org.freedesktop.Tracker3.Miner.Files',
  'org.gnome.Software',
  'gnome-session',
  'polkit-gnome-authentication-agent-1',
]);

export class SystemAppGuard {
  constructor(settings = null) {
    this._settings = settings;
  }

  isProtected(app) {
    if (!app)
      return true;

    const appId = this._normalizeAppId(app.get_id?.() ?? '');
    const blockedAppIds = this._getUserBlockedAppIds();

    if (blockedAppIds.has(appId))
      return true;

    if (PROTECTED_APP_IDS.has(appId))
      return true;

    const appInfo = app.get_app_info?.();
    if (appInfo && !appInfo.should_show?.())
      return true;

    return false;
  }

  _normalizeAppId(appId) {
    return appId.replace(/\.desktop$/, '');
  }

  _getUserBlockedAppIds() {
    if (!this._settings || typeof this._settings.get_strv !== 'function')
      return new Set();

    try {
      const entries = this._settings.get_strv('blocked-apps') ?? [];
      return new Set(entries.map(appId => this._normalizeAppId(appId)));
    } catch (_) {
      return new Set();
    }
  }
}

const ExtensionUtils = imports.misc.extensionUtils;
const Me = ExtensionUtils.getCurrentExtension();
const {AppGridMenuPatcher} = Me.imports.appGridMenu;

function init() {
    return {
        path: Me.path,
        getSettings() {
            return ExtensionUtils.getSettings(Me.metadata['settings-schema']);
        },
        enable() {
            this.patcher = new AppGridMenuPatcher(this);
            this.patcher.patch();
        },
        disable() {
            if (this.patcher)
                this.patcher.unpatch();
            this.patcher = null;
        },
    };
}

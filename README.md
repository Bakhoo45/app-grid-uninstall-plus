# App Grid Uninstall Plus

Right-click an app in the GNOME app grid, choose **Uninstall…**, and review what will change before you confirm.

The extension identifies how the app was installed and shows the package or folder it found. If it can only identify a local shortcut, it offers **Remove Shortcut** and leaves the application installed.

## What you can remove

| Installation | What happens |
| --- | --- |
| DEB or APT | Checks package ownership and simulates removal. Blocks unexpected dependency changes. |
| Snap | Checks the Snap instance and removes all revisions, including local data. |
| Flatpak | Identifies the application, branch, architecture and user or system installation. |
| Waydroid | Removes an Android app and its data while Waydroid is running. Android may protect system apps. |
| AppImage and standalone apps | Moves recognized user files, launchers and related links to Trash. |
| Manual installations | Checks installation folders, startup entries and services. Verified system files require administrator approval. |

## Choose what to keep

**Standard uninstall** leaves optional data folders unchecked. **Complete uninstall** selects all suggested data locations. You can also select individual folders.

Review the paths carefully. Suggested folders can contain accounts, history or documents. A folder entry includes everything inside it. Selected local files move to Trash. System-wide manual removal is permanent. Snap and Waydroid may remove app data in either mode.

The confirmation dialog shows whether the change affects only you or all users. Progress and results appear in GNOME Notification Center.

## Compatibility

The two builds share one extension listing and use different JavaScript module systems. Choose the archive that matches your installed version of GNOME Shell.

| Shell versions | GNOME Extensions upload | Loading method |
| --- | --- | --- |
| 3.36, 3.38, 40, 41, 42, 43, 44 | `AppGridUninstallPlus-GNOME-3.36-44.zip` | Legacy GJS imports and GTK preferences |
| 45, 46, 47, 48, 49, 50, 51 | `AppGridUninstallPlus-GNOME-45-51.zip` | ES modules and libadwaita preferences |

These are compatibility candidates. Tests cover simulated Shell interfaces and installation into isolated profiles on Ubuntu 26.04 with GNOME Shell 50.1. Each target still needs a live desktop test. Early GNOME 3 releases before 3.36, development versions and future releases are outside this matrix.

Required components include Python 3.8 or later at `/usr/bin/python3`, PyGObject with GioUnix or Gio desktop file support, GNOME Extensions tools and the relevant package managers. System changes require polkit. DEB and manual system ownership checks use dpkg. Supporting another Shell version does not add native RPM or Pacman removal.

## Build and install locally

Run these from the project directory as your normal desktop user. The build requires the GLib schema compiler.

```sh
gnome-shell --version
/usr/bin/python3 -I build.py
```

For GNOME Shell 45 through 51, install the modern local archive.

```sh
/usr/bin/python3 -I dist/AppGridUninstallPlus-GNOME-45-51-local.zip
```

For Shell 3.36, 3.38 or 40 through 44, use the legacy local archive instead.

```sh
/usr/bin/python3 -I dist/AppGridUninstallPlus-GNOME-3.36-44-local.zip
```

The local installer verifies the running Shell version, backs up prior local versions and switches off the original extension if enabled. Enable only one variant at a time. Sign out and back in. Open **Show Apps**, right-click an application and choose **Uninstall…**. Select **Cancel** to inspect the plan without removing anything.

## Publishing

Submit the two non-local archives separately to [GNOME Extensions](https://extensions.gnome.org/upload/). Both use the listing ID `appgrid-uninstall-plus@bakhoo45.github.io`. Each declares its own Shell versions. Neither contains the local installer, compiled schema, build script or tests. Both retain the Python helper. The GNOME review process may require changes to that dependency. See [GNOME's module migration guide](https://gjs.guide/extensions/upgrading/gnome-shell-45.html) and [extension review guidelines](https://gjs.guide/extensions/review-guidelines/review-guidelines.html).

The local builds use `appgrid-uninstall-plus@local` for development. Do not upload them to the public listing. Examples below use the modern local build. Substitute the legacy local filename for older desktops.

## Inspect or register a custom app

To view a removal plan, replace the example desktop ID with your app’s launcher ID.

```sh
/usr/bin/python3 -I dist/AppGridUninstallPlus-GNOME-45-51-local.zip --inspect demo.desktop
```

For a custom installation, you can register a dedicated app folder. The local launcher must directly reference a file inside it. Never register a folder that contains unrelated work.

```sh
/usr/bin/python3 -I dist/AppGridUninstallPlus-GNOME-45-51-local.zip --register demo.desktop "$HOME/Applications/Demo"
```

## Switch back

```sh
/usr/bin/python3 -I dist/AppGridUninstallPlus-GNOME-45-51-local.zip --restore
```

Sign out and back in. This disables Plus and restores the previous extension if it was enabled. It does not reinstall removed applications.

## Tests

The Python tests use temporary files and mock package removal. The compatibility test uses Node.js 18 or newer with simulated GNOME widgets. It installs both public ZIPs in temporary profiles. For a live check, verify context menu placement, preferences, cancellation, and notification delivery on each desktop. Use disposable test applications for removal checks.

```sh
/usr/bin/python3 -I -B tests/test_backend.py
/usr/bin/python3 -I -B tests/future_apps.py
/usr/bin/python3 -I -B tests/compatibility.py
```

## Credits and license

Based on [App Grid Uninstall](https://github.com/i-soumya18/gnome-shell-appgrid-uninstall) by i-soumya18. See [AUTHORS.md](AUTHORS.md) for the changes in this fork.

Distributed under the [GNU General Public License, version 2 or later](LICENSE).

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

This version targets **GNOME Shell 50 on Ubuntu 26.04**. It has been checked with automated tests, simulated GNOME widgets and read-only package queries. Live desktop behavior and other distributions still need testing.

You need Python 3 with PyGObject and GioUnix, the GNOME Extensions command-line tools, and the package manager for each app format you use. System changes require polkit. Building from source also requires the GLib schema compiler.

## Install from source

From the repository directory, run these commands as your desktop user.

```sh
/usr/bin/python3 -I build.py
/usr/bin/python3 -I dist/AppGridUninstallPlus-v2.zip
```

Sign out and back in. Open **Show Apps**, right-click an application and select **Uninstall…**. Choose **Cancel** to inspect the plan without removing anything.

The installer switches off the original App Grid Uninstall extension if enabled. It preserves the original files and preferences. If Plus v2 is already installed, enable it in Extensions.

## Inspect or register a custom app

To view a removal plan, replace the example desktop ID with your app’s launcher ID.

```sh
/usr/bin/python3 -I dist/AppGridUninstallPlus-v2.zip --inspect demo.desktop
```

For a custom installation, you can register a dedicated app folder. The local launcher must directly reference a file inside it. Never register a folder that contains unrelated work.

```sh
/usr/bin/python3 -I dist/AppGridUninstallPlus-v2.zip --register demo.desktop "$HOME/Applications/Demo"
```

## Switch back

```sh
/usr/bin/python3 -I dist/AppGridUninstallPlus-v2.zip --restore
```

Sign out and back in. This disables Plus and restores the previous extension if it was enabled. It does not reinstall removed applications.

## Tests

The Python tests use temporary files and mock package removal. The menu tests use Node.js with simulated GNOME widgets.

```sh
/usr/bin/python3 -I -B tests/test_backend.py
/usr/bin/python3 -I -B tests/future_apps.py
node tests/menu.mjs
```

## Credits and license

Based on [App Grid Uninstall](https://github.com/i-soumya18/gnome-shell-appgrid-uninstall) by i-soumya18. See [AUTHORS.md](AUTHORS.md) for the changes in this fork.

Distributed under the [GNU General Public License, version 2 or later](LICENSE).

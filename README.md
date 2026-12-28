# TabKeys

A full touch keyboard for KDE Plasma on Wayland: function keys, arrows, Ctrl, Alt, Super, Home, End, Delete.

- **It is a real keyboard to every program.** Keys go in through the kernel (uinput), so Shift with arrows, Ctrl+Shift+End, Alt+Tab and
  terminals all work.
- **It comes by itself** when you touch a text field, and goes away again. Not in terminals: open it there from the tray.
- **Modifiers:** tap once for the next key, twice to lock, three times to let go.
- **It moves:** the key with two arrows puts it at the top or the bottom of the screen.

## Install

    ./install.sh

It needs GTK 4, gtk4-layer-shell, PyGObject and python-evdev; the script offers to install them. It also asks once for your password to
let the person at the screen create a keyboard (`/etc/udev/rules.d/70-tabkeys-uinput.rules`). Remove it with `./install.sh --remove`.

It works on desktops with the layer-shell protocol: KDE Plasma, Sway, Hyprland. GNOME doesn't have it.

`TABKEYS_ROW_HEIGHT=54` in the environment makes the keys taller (46 is normal).

## With the others

TabKeys works alone. **Dashboard** comes with it: its keyboard key opens TabKeys, and the dashboard's settings can switch off that it
comes by itself there. **Talk** uses it when you type in its settings.

## Licence

Copyright (C) 2026 picocryptfan. Free software under the GNU General Public License, version 3 or (at your option) any later version:
use it, change it and pass it on; who passes it on, changed or not, passes on the source under the same terms. There is no warranty. The whole
text is in `LICENSE`.

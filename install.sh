#!/bin/sh
# Installs TabKeys for the user who runs it. Asks before it installs packages or the one rule the system needs.
set -e
from=$(cd "$(dirname "$0")" && pwd); to="$HOME/.local/share/tabkeys"; bin="$HOME/.local/bin"; rule=/etc/udev/rules.d/70-tabkeys-uinput.rules
apps="$HOME/.local/share/applications"; auto="$HOME/.config/autostart"
if [ "$1" = --remove ]; then
  pkill -u "$(id -u)" -f 'tabkeys/tabkeys.py' || true; pkill -u "$(id -u)" -f 'tabkeys/tray.py' || true
  rm -f "$to/tabkeys.py" "$to/tray.py" "$bin/tabkeys" "$bin/tabkeys-show" "$bin/tabkeys-hide" "$apps/tabkeys.desktop" "$auto/tabkeys.desktop" "$auto/tabkeys-tray.desktop"
  echo "Removed. The system's rule stays: sudo rm $rule"; exit 0
fi
ask() { [ -n "$YES" ] && return 0; [ -t 0 ] || return 1; printf '%s [y/N] ' "$1"; read -r a; case "$a" in y|Y) return 0;; *) return 1;; esac; }
missing=""
python3 -c 'import gi; gi.require_version("Gtk","4.0"); gi.require_version("Gtk4LayerShell","1.0"); gi.require_version("Atspi","2.0"); from gi.repository import Gtk, Gtk4LayerShell, Atspi' 2>/dev/null || missing="GTK 4 and gtk4-layer-shell"
python3 -c 'import evdev' 2>/dev/null || missing="$missing evdev"
if [ -n "$missing" ]; then
  if command -v pacman >/dev/null; then get="sudo pacman -S --needed gtk4 gtk4-layer-shell python-gobject python-evdev at-spi2-core python-pyqt6"
  elif command -v apt >/dev/null; then get="sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-gtk4layershell-1.0 gir1.2-atspi-2.0 python3-evdev python3-pyqt6"
  elif command -v dnf >/dev/null; then get="sudo dnf install gtk4 gtk4-layer-shell python3-gobject python3-evdev at-spi2-core python3-pyqt6"
  else echo "Missing: $missing. Please install them first."; exit 1; fi
  echo "Missing: $missing. This would install them:"; echo "  $get"
  ask "Go ahead?" && $get || { echo "Nothing was installed."; exit 1; }
fi
mkdir -p "$to" "$bin" "$apps" "$auto"
cp "$from/tabkeys.py" "$from/tray.py" "$to/"; cp "$from"/bin/tabkeys* "$bin/"; chmod +x "$bin"/tabkeys*
entry() { printf '[Desktop Entry]\nType=Application\nName=%s\nComment=%s\nExec=%s\nIcon=input-keyboard-virtual\nCategories=Utility;Accessibility;\nX-KDE-autostart-phase=2\n' "$1" "$2" "$3"; }
entry "TabKeys" "Touch keyboard: show or hide" "$bin/tabkeys" > "$apps/tabkeys.desktop"
entry "TabKeys" "Touch keyboard" "$bin/tabkeys --hidden" > "$auto/tabkeys.desktop"
if python3 -c 'import PyQt6' 2>/dev/null; then entry "TabKeys tray icon" "Touch keyboard" "python3 $to/tray.py" > "$auto/tabkeys-tray.desktop"; fi
if [ ! -e "$rule" ] && [ ! -w /dev/uinput ]; then
  echo "To type, TabKeys must be allowed to create a keyboard. That is one line in $rule."
  if ask "Write it now (needs your password)?"; then
    printf '# Lets the person at the screen create virtual keyboards (TabKeys)\nKERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"\n' | sudo tee "$rule" >/dev/null
    sudo modprobe uinput || true; sudo udevadm control --reload; sudo udevadm trigger --name-match=uinput || true
    echo uinput | sudo tee /etc/modules-load.d/tabkeys.conf >/dev/null
  else echo "Without it no key will arrive. Run this script again when you want it."; fi
fi
[ -n "$NO_START" ] && exit 0
(cd / && setsid "$bin/tabkeys" >/dev/null 2>&1 &)
echo "Installed. It is on the screen now, and starts with the computer."

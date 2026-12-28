#!/usr/bin/env python3
"""TabKeys - full-size touch keyboard for KDE Plasma (Wayland) via uinput.

Keys are injected through a kernel uinput device, so they behave exactly like
a hardware keyboard: Shift+arrows, Ctrl+Shift+End, Alt+Tab, etc. all work.

Modifiers (Shift/Ctrl/Alt/Super): tap = one-shot (applies to next key),
tap again = locked, tap again = off.  SIGUSR1 toggles visibility, SIGUSR2 shows it, SIGHUP hides it.
"""
import json
import os
import signal
import sys

# "show the keyboard" arriving while we are still starting must not end the program (that's what it does by default)
for _s in (signal.SIGUSR1, signal.SIGUSR2, signal.SIGHUP):
    signal.signal(_s, signal.SIG_IGN)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio  # noqa: E402

from evdev import UInput, ecodes as e  # noqa: E402

ROW_HEIGHT = int(os.environ.get("TABKEYS_ROW_HEIGHT", "46"))

UNIT = 4  # grid columns per 1.0 key width (allows 0.25 steps)

# (label, shifted_label, keycode, width)   shifted_label None => same / letter
L = lambda c: (c, None, getattr(e, "KEY_" + c.upper()), 1)  # letter key
LAYOUT = [
    [("Esc", None, e.KEY_ESC, 1)]
    + [(f"F{i}", None, getattr(e, f"KEY_F{i}"), 0.75) for i in range(1, 13)]
    + [("Home", None, e.KEY_HOME, 1), ("End", None, e.KEY_END, 1),
       ("PgUp", None, e.KEY_PAGEUP, 1), ("PgDn", None, e.KEY_PAGEDOWN, 1),
       ("Del", None, e.KEY_DELETE, 1)],
    [("`", "~", e.KEY_GRAVE, 1), ("1", "!", e.KEY_1, 1), ("2", "@", e.KEY_2, 1),
     ("3", "#", e.KEY_3, 1), ("4", "$", e.KEY_4, 1), ("5", "%", e.KEY_5, 1),
     ("6", "^", e.KEY_6, 1), ("7", "&", e.KEY_7, 1), ("8", "*", e.KEY_8, 1),
     ("9", "(", e.KEY_9, 1), ("0", ")", e.KEY_0, 1), ("-", "_", e.KEY_MINUS, 1),
     ("=", "+", e.KEY_EQUAL, 1), ("⌫", None, e.KEY_BACKSPACE, 2)],
    [("Tab", None, e.KEY_TAB, 1.5)] + [L(c) for c in "qwertyuiop"]
    + [("[", "{", e.KEY_LEFTBRACE, 1), ("]", "}", e.KEY_RIGHTBRACE, 1),
       ("\\", "|", e.KEY_BACKSLASH, 1.5)],
    [("Caps", None, e.KEY_CAPSLOCK, 1.75)] + [L(c) for c in "asdfghjkl"]
    + [(";", ":", e.KEY_SEMICOLON, 1), ("'", '"', e.KEY_APOSTROPHE, 1),
       ("Enter", None, e.KEY_ENTER, 2.25)],
    [("Shift", None, e.KEY_LEFTSHIFT, 2.25)] + [L(c) for c in "zxcvbnm"]
    + [(",", "<", e.KEY_COMMA, 1), (".", ">", e.KEY_DOT, 1), ("/", "?", e.KEY_SLASH, 1),
       ("Shift", None, e.KEY_RIGHTSHIFT, 1.75), ("↑", None, e.KEY_UP, 1)],
    [("Ctrl", None, e.KEY_LEFTCTRL, 1.25), ("Super", None, e.KEY_LEFTMETA, 1.25),
     ("Alt", None, e.KEY_LEFTALT, 1.25), ("", None, e.KEY_SPACE, 5.25), ("⇅", None, -1, 1),
     ("Ctrl", None, e.KEY_RIGHTCTRL, 1), ("⌨▾", None, None, 1),
     ("←", None, e.KEY_LEFT, 1), ("↓", None, e.KEY_DOWN, 1), ("→", None, e.KEY_RIGHT, 1)],
]

MODIFIERS = {e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT, e.KEY_LEFTCTRL, e.KEY_RIGHTCTRL,
             e.KEY_LEFTALT, e.KEY_LEFTMETA}
SHIFTS = {e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT}
OFF, ONESHOT, LOCKED = 0, 1, 2

CSS = f"""
window.tabkeys {{ background: rgba(20,22,26,0.96); }}
.key {{
  background: #3a3f47; color: #eef0f3; border-radius: 7px; margin: 3px;
  min-height: {ROW_HEIGHT - 6}px; font-size: 16px; font-weight: 500;
}}
.key.fn {{ background: #2b2f35; font-size: 14px; }}
.key.mod {{ background: #2b2f35; font-size: 15px; }}
.key.down {{ background: #6b7686; }}
.key.oneshot {{ background: #2f6fb5; }}
.key.locked {{ background: #1d9e6b; box-shadow: inset 0 -4px #b6ffe0; }}
.key.caps-on {{ background: #1d9e6b; }}
"""


class TabKeys(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="local.tabkeys")
        codes = {k[2] for row in LAYOUT for k in row if k[2] is not None and k[2] >= 0}
        self.ui = UInput({e.EV_KEY: sorted(codes)}, name="TabKeys virtual keyboard")
        self.mod_state = {m: OFF for m in MODIFIERS}
        self.mod_widgets = {m: [] for m in MODIFIERS}
        self.down = set()           # keycodes currently pressed by us
        self.label_widgets = []     # (label, base, shifted, is_letter)
        self.caps = False
        self.caps_widget = None
        self.win = None
        self.top = False

    # ---------- key injection ----------
    def emit(self, code, value):
        self.ui.write(e.EV_KEY, code, value)
        self.ui.syn()
        if value:
            self.down.add(code)
        else:
            self.down.discard(code)

    def release_all(self):
        for code in list(self.down):
            self.emit(code, 0)
        for m in self.mod_state:
            self.mod_state[m] = OFF
        self.refresh()

    # ---------- modifier logic ----------
    def tap_modifier(self, code):
        st = (self.mod_state[code] + 1) % 3
        self.mod_state[code] = st
        if st == ONESHOT:
            self.emit(code, 1)
        elif st == OFF:
            self.emit(code, 0)
        self.refresh()

    def clear_oneshots(self):
        changed = False
        for m, st in self.mod_state.items():
            if st == ONESHOT:
                self.mod_state[m] = OFF
                self.emit(m, 0)
                changed = True
        if changed:
            self.refresh()

    def shift_active(self):
        return any(self.mod_state[s] != OFF for s in SHIFTS)

    def refresh(self):
        for m, widgets in self.mod_widgets.items():
            for w in widgets:
                for c in ("oneshot", "locked"):
                    w.remove_css_class(c)
                st = self.mod_state[m]
                if st == ONESHOT:
                    w.add_css_class("oneshot")
                elif st == LOCKED:
                    w.add_css_class("locked")
        shift = self.shift_active()
        for lbl, base, shifted, letter in self.label_widgets:
            if letter:
                lbl.set_text(base.upper() if (shift != self.caps) else base)
            elif shifted:
                lbl.set_text(shifted if shift else base)
        if self.caps_widget:
            (self.caps_widget.add_css_class if self.caps
             else self.caps_widget.remove_css_class)("caps-on")

    # ---------- touch handling ----------
    def on_press(self, gesture, n, x, y, code, box):
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        box.add_css_class("down")
        if code is None or code == -1:
            return
        if code in MODIFIERS:
            self.tap_modifier(code)
            return
        if code in self.down:       # same key touched twice: re-trigger
            self.emit(code, 0)
        self.emit(code, 1)

    def on_release(self, gesture, *args, code, box):
        if not box.has_css_class("down"):
            return
        box.remove_css_class("down")
        if code is None:
            self.toggle()
            return
        if code == -1:              # move keyboard between bottom and top of screen
            self.place(not self.top)
            return
        if code in MODIFIERS:
            return
        if code in self.down:
            self.emit(code, 0)
        if code == e.KEY_CAPSLOCK:
            self.caps = not self.caps
            self.refresh()
        self.clear_oneshots()

    # ---------- UI ----------
    def build_key(self, label, shifted, code, width):
        box = Gtk.Box(hexpand=True, vexpand=True)
        box.add_css_class("key")
        lbl = Gtk.Label(label=label, hexpand=True, halign=Gtk.Align.CENTER)
        box.append(lbl)
        letter = len(label) == 1 and label.isalpha() and shifted is None
        if shifted or letter:
            self.label_widgets.append((lbl, label, shifted, letter))
        if code in MODIFIERS:
            box.add_css_class("mod")
            self.mod_widgets[code].append(box)
        elif code is None or code == -1 or (len(label) > 1 and not label.startswith("F")):
            box.add_css_class("mod")
        if label.startswith("F") and len(label) > 1:
            box.add_css_class("fn")
        if code == e.KEY_CAPSLOCK:
            self.caps_widget = box

        g = Gtk.GestureClick(button=0)
        g.connect("pressed", self.on_press, code, box)
        g.connect("released", lambda gg, n, x, y: self.on_release(gg, code=code, box=box))
        # not "stopped": that comes 0.4 s into a hold, and would end key repeat (hold to delete) before it starts
        g.connect("end", lambda gg, seq: self.on_release(gg, code=code, box=box))
        g.connect("cancel", lambda gg, seq: self.on_release(gg, code=code, box=box))
        box.add_controller(g)
        return box

    def do_activate(self):
        if self.win:
            self.toggle()
            return
        prov = Gtk.CssProvider()
        prov.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        win = Gtk.ApplicationWindow(application=self, title="TabKeys")
        win.add_css_class("tabkeys")
        LayerShell.init_for_window(win)
        LayerShell.set_namespace(win, "tabkeys")
        LayerShell.set_layer(win, LayerShell.Layer.OVERLAY)  # above panel popups
        for edge in (LayerShell.Edge.BOTTOM, LayerShell.Edge.LEFT, LayerShell.Edge.RIGHT):
            LayerShell.set_anchor(win, edge, True)
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.NONE)
        # Exclusive zone 0: KWin keeps the keyboard clear of the panel by itself.
        # (Reserving space would make Plasma move the panel up above the keyboard.)
        LayerShell.set_exclusive_zone(win, 0)

        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True,
                        margin_start=4, margin_end=4, margin_top=4, margin_bottom=4)
        for r, row in enumerate(LAYOUT):
            col = 0
            for label, shifted, code, width in row:
                span = int(round(width * UNIT))
                grid.attach(self.build_key(label, shifted, code, width), col, r, span, 1)
                col += span
        grid.set_size_request(-1, ROW_HEIGHT * len(LAYOUT))
        win.set_child(grid)
        self.win = win
        win.present()
        if getattr(self, "start_hidden", False):
            win.set_visible(False)
        self.refresh()
        self.start_autoshow()

    def place(self, top):
        self.top = top
        LayerShell.set_anchor(self.win, LayerShell.Edge.TOP, top)
        LayerShell.set_anchor(self.win, LayerShell.Edge.BOTTOM, not top)

    def show(self, top=False):
        if not self.win:
            return
        if top:
            self.place(True)
        if not self.win.get_visible():
            if not top:
                self.place(False)
            self.win.set_visible(True)

    # ---------- auto show/hide on text-field focus (accessibility events) ----------
    NO_AUTO_ROLES = {"terminal"}
    DASHBOARD = "gridsquare.py"
    DASHBOARD_SETTINGS = os.path.expanduser("~/.config/truck-dashboard.json")

    def wanted_in(self, app):
        """The dashboard has its own switch for popping up the keyboard."""
        if app != self.DASHBOARD:
            return True
        try:
            with open(self.DASHBOARD_SETTINGS) as f:
                return json.load(f).get("auto_keyboard", True)
        except (OSError, ValueError):
            return True

    def start_autoshow(self):
        try:  # make apps report focus over the accessibility bus
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            bus.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set",
                          GLib.Variant("(ssv)", ("org.a11y.Status", "IsEnabled", GLib.Variant("b", True))),
                          None, Gio.DBusCallFlags.NONE, 3000, None)
        except Exception as ex:
            print("a11y enable failed:", ex, flush=True)
        self.auto_shown = False
        self.hide_timer = 0
        self.focus_listener = Atspi.EventListener.new(self.on_focus)
        self.focus_listener.register("object:state-changed:focused")

    def on_focus(self, ev):
        if not ev.detail1:
            return
        try:
            obj = ev.source
            app = obj.get_application().get_name() or ""
            if app.startswith("tabkeys"):
                return
            st = obj.get_state_set()
            editable = st.contains(Atspi.StateType.EDITABLE) and \
                obj.get_role_name() not in self.NO_AUTO_ROLES
        except Exception:
            return
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
            self.hide_timer = 0
        if editable:
            if not self.win.get_visible() and self.wanted_in(app):
                # panel popups sit at the bottom: put the keyboard at the top there
                self.show(top=(app == "plasmashell"))
                self.auto_shown = True
        elif self.auto_shown and self.win.get_visible() and self.in_active_window(obj):
            self.hide_timer = GLib.timeout_add(600, self.auto_hide)

    @staticmethod
    def in_active_window(obj):
        """True only if obj is inside the active window (background apps
        sometimes report focus changes; ignore those)."""
        try:
            o = obj
            for _ in range(60):
                if o is None:
                    return False
                if o.get_role_name() in ("frame", "window", "dialog", "alert", "file chooser"):
                    return o.get_state_set().contains(Atspi.StateType.ACTIVE)
                o = o.get_parent()
        except Exception:
            pass
        return False

    def auto_hide(self):
        self.hide_timer = 0
        if self.auto_shown and self.win.get_visible():
            self.toggle()
        return False

    def tray_toggle(self):
        """Tray icon: hide if shown, else show at the top of the screen so it
        sits clear of the panel popup (e.g. Wi-Fi password) at the bottom."""
        if not self.win:
            return
        if self.win.get_visible():
            self.toggle()
        else:
            self.show(top=True)

    def hide(self):
        if self.win and self.win.get_visible():
            self.toggle()

    def toggle(self):
        self.auto_shown = False
        if self.win.get_visible():
            self.release_all()
            self.win.set_visible(False)
        else:
            self.place(self.top)
            self.win.set_visible(True)

    def shutdown_cleanup(self):
        try:
            self.release_all()
            self.ui.close()
        except Exception:
            pass


def _signal_add(*a):
    try:
        from gi.repository import GLibUnix
        return GLibUnix.signal_add(*a)
    except ImportError:
        return GLib.unix_signal_add(*a)


def main():
    hidden = "--hidden" in sys.argv
    argv = [a for a in sys.argv if a != "--hidden"]
    app = TabKeys()
    app.start_hidden = hidden
    _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1,
                         lambda: (app.toggle() if app.win else None) or True)
    _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, lambda: app.show() or True)  # show only
    _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGHUP, lambda: app.hide() or True)
    # SIGWINCH: tray icon - toggle, showing at the top of the screen
    _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGWINCH, lambda: app.tray_toggle() or True)
    for s in (signal.SIGTERM, signal.SIGINT):
        _signal_add(GLib.PRIORITY_DEFAULT, s, lambda: (app.quit(), False)[1])
    try:
        return app.run(argv)
    finally:
        app.shutdown_cleanup()


if __name__ == "__main__":
    sys.exit(main())

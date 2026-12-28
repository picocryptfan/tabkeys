#!/usr/bin/env python3
"""System-tray keyboard icon: tap to show/hide TabKeys."""
import os, subprocess, sys
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

TK = os.path.expanduser("~/.local/bin/tabkeys")
app = QApplication(sys.argv)
app.setApplicationName("tabkeys")
app.setQuitOnLastWindowClosed(False)
app.setDesktopFileName("tabkeys")
def tray_click():
    # SIGWINCH = toggle at top of screen; start TabKeys if it isn't running
    if subprocess.run(["pkill", "-WINCH", "-u", str(os.getuid()), "-f", "tabkeys/tabkeys.py"]).returncode:
        subprocess.Popen([TK])

tray = QSystemTrayIcon(QIcon.fromTheme("input-keyboard-virtual"))
tray.setToolTip("TabKeys keyboard")
menu = QMenu()
menu.addAction("Show / hide keyboard", tray_click)
tray.setContextMenu(menu)
tray.activated.connect(lambda r: tray_click()
                       if r in (QSystemTrayIcon.ActivationReason.Trigger,
                                QSystemTrayIcon.ActivationReason.MiddleClick) else None)
tray.show()
sys.exit(app.exec())

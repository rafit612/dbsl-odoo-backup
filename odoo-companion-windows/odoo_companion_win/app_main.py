"""Windows entry point: QApplication + system tray + background poller."""
import os
import sys

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .constants import APP_NAME
from .features import notification_target_url, open_target
from .gui import MainWindow
from .poller import Poller, WinNotifier
from .storage import config_store

CARD_QSS = """
QFrame#card {
    background: palette(base);
    border: 1px solid rgba(120,120,120,0.25);
    border-radius: 10px;
}
QListWidget { border: none; font-size: 13px; }
QListWidget::item { padding: 9px 12px; border-radius: 6px; }
QListWidget::item:selected { background: #6b4fa3; color: white; }
"""


def _icon():
    """Load the app icon, searching every place PyInstaller might bundle it
    (next to this module, the bundle root, and the odoo_companion_win subdir).
    A wrong path here means a blank/invisible system-tray icon."""
    here = os.path.dirname(os.path.abspath(__file__))
    bases = [here, getattr(sys, "_MEIPASS", None)]
    for base in bases:
        if not base:
            continue
        for sub in ("", "odoo_companion_win"):
            for name in ("odoo-companion.ico", "odoo-companion.png"):
                path = os.path.join(base, sub, name)
                if os.path.exists(path):
                    return QIcon(path)
    return QIcon()


def main():
    # Windows 10/11 only shows tray toast notifications reliably when the process
    # declares an explicit AppUserModelID that matches its Start-Menu shortcut.
    # Without this, QSystemTrayIcon.showMessage popups are silently suppressed.
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DotBD.OdooCompanion")
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(CARD_QSS)

    icon = _icon()
    app.setWindowIcon(icon)
    window = MainWindow()
    window.setWindowIcon(icon)

    tray = QSystemTrayIcon(icon)
    tray.setToolTip(APP_NAME)
    menu = QMenu()
    act_open = QAction("Open Odoo Companion")
    act_open.triggered.connect(lambda: (window.showNormal(), window.raise_(), window.activateWindow()))
    menu.addAction(act_open)
    act_float = QAction("Show/hide floating widget")
    act_float.triggered.connect(window.toggle_floating)
    menu.addAction(act_float)
    act_browser = QAction("Open Odoo in browser")
    act_browser.triggered.connect(lambda: _open_odoo())
    menu.addAction(act_browser)
    menu.addSeparator()
    act_quit = QAction("Quit")
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.show()
    window.tray = tray

    def on_activated(reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            window.showNormal()
            window.raise_()
            window.activateWindow()

    tray.activated.connect(on_activated)

    last_target = {}
    notifier = WinNotifier()

    def on_notify(entry):
        last_target["t"] = entry.get("target")
        tray.showMessage(entry.get("title") or APP_NAME, (entry.get("body") or "")[:200], icon, 8000)
        window.note_received(entry)

    notifier.notify.connect(on_notify)

    def on_msg_clicked():
        target = last_target.get("t")
        if target and notification_target_url(target):
            open_target(target)

    tray.messageClicked.connect(on_msg_clicked)

    poller = Poller(notifier)
    poller.start()

    def quit_app():
        window.close_timer_for_system_event("Odoo Companion was quit")
        poller.stop()
        poller.wait(2000)
        tray.hide()
        app.quit()

    act_quit.triggered.connect(quit_app)
    app.aboutToQuit.connect(lambda: poller.stop())

    # Land on Settings the first time, when nothing is configured yet.
    if not config_store.read().get("odoo_url"):
        info = window.pages.get("settings")
        if info:
            window.nav.setCurrentRow(info["index"])

    window.show()
    window.apply_floating_setting()
    return app.exec()


def _open_odoo():
    url = config_store.read().get("odoo_url")
    if url:
        open_target({"kind": "url", "url": url})

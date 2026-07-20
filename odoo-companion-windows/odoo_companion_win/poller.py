"""Background polling thread — the Windows replacement for the systemd service.

Runs in-process (same app), reusing FeatureRunner for all the work. Desktop
notifications are marshalled to the GUI thread via a Qt signal and shown as
Windows toasts through the tray icon.
"""
import time

from PySide6.QtCore import QObject, QThread, Signal

from .constants import DEFAULT_NOTIFICATION_POLL_SECONDS, MIN_NOTIFICATION_POLL_SECONDS, SERVER_STATUS_INTERVAL_SECONDS
from .features import FeatureRunner, check_server_status
from .storage import config_store


class WinNotifier(QObject):
    """Passed to FeatureRunner as its ``notifier``; show() emits to the GUI."""
    notify = Signal(dict)

    def show(self, entry):
        self.notify.emit(entry)


class Poller(QThread):
    def __init__(self, notifier, parent=None):
        super().__init__(parent)
        self.notifier = notifier
        self._stop = False
        self._next_notif = 0.0
        self._next_dash = 0.0
        self._next_server = 0.0

    def stop(self):
        self._stop = True

    def run(self):
        while not self._stop:
            config = config_store.read()
            if not config.get("odoo_url") or not config.get("login"):
                time.sleep(2)
                continue
            now = time.monotonic()
            try:
                if now >= self._next_notif:
                    FeatureRunner(notifier=self.notifier).poll_notifications()
                    secs = max(MIN_NOTIFICATION_POLL_SECONDS, float(config.get("notification_poll_seconds") or DEFAULT_NOTIFICATION_POLL_SECONDS))
                    self._next_notif = time.monotonic() + secs
                if now >= self._next_dash:
                    FeatureRunner(notifier=self.notifier).poll_dashboard_extras()
                    self._next_dash = time.monotonic() + max(30.0, float(config.get("poll_minutes") or 1) * 60)
                if now >= self._next_server:
                    check_server_status(self.notifier)
                    self._next_server = time.monotonic() + SERVER_STATUS_INTERVAL_SECONDS
            except Exception as exc:  # never let the loop die
                print(f"Odoo Companion poll error: {exc}")
            time.sleep(1)

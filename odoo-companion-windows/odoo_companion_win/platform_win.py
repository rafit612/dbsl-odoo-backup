"""Windows-specific integration: autostart on login via the registry Run key."""
import sys

try:
    import winreg
except ImportError:  # allows importing on non-Windows for sanity checks
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "OdooCompanion"


def _launch_command():
    if getattr(sys, "frozen", False):
        # PyInstaller one-file/one-dir exe.
        return f'"{sys.executable}"'
    return f'"{sys.executable}" -m odoo_companion_win'


def set_autostart_enabled(enabled):
    if winreg is None:
        return ["Registry autostart is only available on Windows."]
    try:
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY)
        try:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _launch_command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        finally:
            winreg.CloseKey(key)
    except OSError as exc:
        return [str(exc)]
    return []


def is_autostart_enabled():
    if winreg is None:
        return False
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ)
        try:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
        finally:
            winreg.CloseKey(key)
    except OSError:
        return False

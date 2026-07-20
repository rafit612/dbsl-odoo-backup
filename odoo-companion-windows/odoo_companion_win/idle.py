"""Windows user-idle detection used by the task-timer safeguard."""
import ctypes
from ctypes import wintypes


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


def get_user_idle_seconds():
    """Return seconds since the last keyboard/mouse input, or None if unknown."""
    if not hasattr(ctypes, "windll"):
        return None
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    # LASTINPUTINFO.dwTime uses the 32-bit GetTickCount clock, so use the same
    # clock and account for its normal wraparound.
    now = ctypes.windll.kernel32.GetTickCount()
    idle_ms = (int(now) - int(info.dwTime)) & 0xFFFFFFFF
    return max(0.0, idle_ms / 1000.0)

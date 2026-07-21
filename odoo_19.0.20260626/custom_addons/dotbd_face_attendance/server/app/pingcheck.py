"""Lightweight reachability/latency check.

A raw ICMP ping needs root (or CAP_NET_RAW), which we don't want to require just to show a
number in Odoo. Timing a TCP connect to the camera's RTSP port is a more portable
equivalent — and arguably more meaningful here, since it's the exact port/protocol this app
actually talks to the camera over.
"""
from __future__ import annotations

import socket
import time


def tcp_ping_ms(host: str, port: int, timeout: float = 2.0) -> float | None:
    if not host:
        return None
    start = time.time()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
    except OSError:
        return None
    return round((time.time() - start) * 1000, 1)

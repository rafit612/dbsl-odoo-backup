"""System metrics for the server (CPU / RAM / disk / GPU), no external dependency.

Uses /proc + os.statvfs so it works on any Linux without psutil. GPU stats come from
nvidia-smi when available, else are reported as None (CPU-only box).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time


class Metrics:
    def __init__(self, disk_path: str = "."):
        self.disk_path = disk_path
        self._prev_cpu = self._read_cpu_times()
        self._prev_ts = time.time()

    # ---- CPU (whole machine) ---------------------------------------
    def _read_cpu_times(self):
        try:
            with open("/proc/stat") as f:
                parts = f.readline().split()[1:]
            vals = [int(x) for x in parts]
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            total = sum(vals)
            return total, idle
        except Exception:
            return 0, 0

    def _cpu_percent(self):
        total, idle = self._read_cpu_times()
        dt, di = total - self._prev_cpu[0], idle - self._prev_cpu[1]
        self._prev_cpu = (total, idle)
        if dt <= 0:
            return 0.0
        return round(100.0 * (dt - di) / dt, 1)

    # ---- RAM -------------------------------------------------------
    def _mem(self):
        info = {}
        try:
            with open("/proc/meminfo") as f:
                for line in f:
                    k, v = line.split(":")
                    info[k] = int(v.strip().split()[0])  # kB
        except Exception:
            return {}
        total = info.get("MemTotal", 0)
        avail = info.get("MemAvailable", info.get("MemFree", 0))
        used = total - avail
        return {
            "total_mb": round(total / 1024),
            "used_mb": round(used / 1024),
            "percent": round(100.0 * used / total, 1) if total else 0.0,
        }

    # ---- Disk ------------------------------------------------------
    def _disk(self):
        try:
            usage = shutil.disk_usage(self.disk_path)
        except Exception:
            return {}
        return {
            "total_gb": round(usage.total / 1e9, 1),
            "used_gb": round(usage.used / 1e9, 1),
            "percent": round(100.0 * usage.used / usage.total, 1) if usage.total else 0.0,
        }

    # ---- GPU (optional) --------------------------------------------
    def _gpu(self):
        if not shutil.which("nvidia-smi"):
            return None
        try:
            out = subprocess.run(
                ["nvidia-smi",
                 "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5,
            )
            if out.returncode != 0 or not out.stdout.strip():
                return None
            name, util, mem_used, mem_total, temp = [
                x.strip() for x in out.stdout.strip().splitlines()[0].split(",")
            ]
            return {
                "name": name, "util_percent": float(util),
                "mem_used_mb": float(mem_used), "mem_total_mb": float(mem_total),
                "temp_c": float(temp),
            }
        except Exception:
            return None

    # ---- process (this server) -------------------------------------
    def _process(self):
        try:
            with open(f"/proc/{os.getpid()}/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return {"rss_mb": round(int(line.split()[1]) / 1024)}
        except Exception:
            pass
        return {}

    def collect(self) -> dict:
        return {
            "cpu_percent": self._cpu_percent(),
            "cpu_count": os.cpu_count(),
            "mem": self._mem(),
            "disk": self._disk(),
            "gpu": self._gpu(),
            "process": self._process(),
            "ts": time.time(),
        }

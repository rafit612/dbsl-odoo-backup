"""Auto-optimization: detect the machine and tune the recognition pipeline to fit it.

Runs once at startup (before recognition starts) so the app is right-sized for whatever it's
installed on — a beefy GPU server, a desktop PC, or a laptop — instead of one fixed setting.

What it looks at:
  - CPU core count
  - total RAM
  - NVIDIA GPU present? (via nvidia-smi)
  - co-located? i.e. is Odoo running on THIS same machine (shared CPU/RAM budget)

What it tunes on `config.recognition`:
  - providers      (GPU vs CPU execution)
  - det_size       (face-detector input; smaller = faster, less range)
  - target_fps     (how often each camera is analysed)
  - detect_every   (frame-skip throttle)
  - recog_max_width(frame downscale cap before detection)
  - motion_gated   (skip AI on static scenes)

A user can still pin a profile (server/pc/laptop/gpu) or force GPU on/off from config; auto is
the default. `perf_preset` (eco/balanced/accurate) nudges the chosen tier softer/harder.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from urllib.parse import urlparse

log = logging.getLogger("autotune")

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def detect_hardware() -> dict:
    cpu = os.cpu_count() or 2
    ram_gb = _ram_gb()
    has_gpu, gpu_name = _detect_gpu()
    return {"cpu_count": cpu, "ram_gb": ram_gb, "has_gpu": has_gpu, "gpu_name": gpu_name}


def _ram_gb() -> float:
    try:
        with open("/proc/meminfo") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / (1024 * 1024), 1)  # kB -> GB
    except OSError:
        pass
    return 4.0


def _detect_gpu() -> tuple[bool, str]:
    if not shutil.which("nvidia-smi"):
        return False, ""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        name = (out.stdout or "").strip().splitlines()
        if out.returncode == 0 and name:
            return True, name[0].strip()
    except (subprocess.SubprocessError, OSError):
        pass
    return False, ""


def _is_colocated(config) -> bool:
    """Whether Odoo shares this machine. Honors an explicit override, else infers from the
    Odoo base URL pointing at localhost."""
    choice = getattr(config.optimize, "colocated", "auto")
    if choice in ("yes", "true", True):
        return True
    if choice in ("no", "false", False):
        return False
    host = urlparse(config.odoo.base_url or "").hostname or ""
    return host in _LOCAL_HOSTS


def _gpu_available_to_ort(config) -> bool:
    """GPU only helps if onnxruntime-gpu is actually installed with a CUDA provider."""
    try:
        import onnxruntime as ort
        return "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def pick_profile(hw: dict, colocated: bool, forced: str, use_gpu: bool) -> tuple[str, dict]:
    cpu = hw["cpu_count"]
    ram = hw["ram_gb"]
    # co-located: Odoo + Postgres need headroom, so budget on half the cores.
    eff_cores = max(1, cpu // 2) if colocated else cpu

    if forced == "gpu" or (forced == "auto" and hw["has_gpu"] and use_gpu):
        return "gpu", dict(
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
            det_size=640, target_fps=6.0, detect_every=2, recog_max_width=1280,
            motion_gated=True,
        )
    if forced == "server" or (forced == "auto" and eff_cores >= 8 and ram >= 16):
        tier = "server"
        prof = dict(det_size=640, target_fps=4.0, detect_every=3, recog_max_width=960)
    elif forced == "pc" or (forced == "auto" and eff_cores >= 4 and ram >= 8):
        tier = "pc"
        prof = dict(det_size=480, target_fps=3.0, detect_every=4, recog_max_width=800)
    else:
        tier = "laptop"
        prof = dict(det_size=320, target_fps=2.0, detect_every=5, recog_max_width=640)
    prof["providers"] = ["CPUExecutionProvider"]
    prof["motion_gated"] = True
    return tier, prof


def _apply_preset(prof: dict, preset: str) -> None:
    """eco = calmer (less CPU), accurate = harder (more CPU). balanced leaves it as picked."""
    if preset == "eco":
        prof["target_fps"] = max(1.0, round(prof["target_fps"] * 0.7, 1))
        prof["detect_every"] = prof["detect_every"] + 1
    elif preset == "accurate":
        prof["target_fps"] = prof["target_fps"] + 1.0
        prof["detect_every"] = max(1, prof["detect_every"] - 1)
        prof["det_size"] = min(640, prof["det_size"] + 160)


def autotune(config) -> str:
    """Detect hardware and (if enabled) tune config.recognition in place. Returns a summary."""
    opt = getattr(config, "optimize", None)
    hw = detect_hardware()
    if opt is None or not opt.auto:
        summary = (f"auto-optimize OFF — {hw['cpu_count']} cores, {hw['ram_gb']}GB RAM, "
                   f"GPU={hw['gpu_name'] or 'none'}")
        if opt is not None:
            opt.summary = summary
        log.info(summary)
        return summary

    colocated = _is_colocated(config)
    use_gpu = getattr(config.optimize, "use_gpu", True) and _gpu_available_to_ort(config)
    if hw["has_gpu"] and not use_gpu and opt.profile in ("auto", "gpu"):
        log.info("GPU present (%s) but onnxruntime-gpu/CUDA provider not available — using CPU",
                 hw["gpu_name"])
    tier, prof = pick_profile(hw, colocated, opt.profile, use_gpu)
    _apply_preset(prof, getattr(config.optimize, "preset", "balanced"))

    rc = config.recognition
    for key, val in prof.items():
        setattr(rc, key, val)

    # keep BLAS/OMP from oversubscribing cores (a big CPU-box win, esp. when co-located).
    threads = max(1, (os.cpu_count() or 2) // (2 if colocated else 1))
    os.environ.setdefault("OMP_NUM_THREADS", str(threads))

    summary = (f"tier={tier}{'+colocated' if colocated else ''} · "
               f"{hw['cpu_count']} cores / {hw['ram_gb']}GB / GPU={hw['gpu_name'] or 'none'} → "
               f"det_size={rc.det_size}, target_fps={rc.target_fps}, detect_every={rc.detect_every}, "
               f"providers={'GPU' if any('CUDA' in p for p in rc.providers) else 'CPU'}, "
               f"omp={threads}")
    opt.summary = summary
    opt.tier = tier
    opt.colocated = "yes" if colocated else "no"
    log.info("auto-optimize: %s", summary)
    return summary

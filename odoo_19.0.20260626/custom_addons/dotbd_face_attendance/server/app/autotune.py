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
import sys
from pathlib import Path
from urllib.parse import urlparse

log = logging.getLogger("autotune")

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def detect_hardware() -> dict:
    cpu = os.cpu_count() or 2
    ram_gb = _ram_gb()
    has_gpu, gpu_name = _detect_gpu()
    intel_gpu, intel_gpu_name = _detect_pci_gpu("8086")  # Intel PCI vendor ID
    amd_gpu, amd_gpu_name = _detect_pci_gpu("1002")      # AMD/ATI PCI vendor ID
    return {
        "cpu_count": cpu, "ram_gb": ram_gb, "has_gpu": has_gpu, "gpu_name": gpu_name,
        "intel_gpu": intel_gpu, "intel_gpu_name": intel_gpu_name,
        "amd_gpu": amd_gpu, "amd_gpu_name": amd_gpu_name,
    }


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


def _detect_pci_gpu(vendor_id: str) -> tuple[bool, str]:
    """Detect a display/3D controller by PCI vendor id via sysfs — no external tool needed
    (works for both an integrated GPU baked into the CPU package, e.g. Intel iGPU/Ryzen
    Vega/RDNA graphics, and a discrete card). Class 03xxxx = VGA/3D/display controller."""
    try:
        base = Path("/sys/bus/pci/devices")
        if not base.is_dir():
            return False, ""
        for dev in base.iterdir():
            try:
                cls = (dev / "class").read_text().strip()
                vid = (dev / "vendor").read_text().strip()
            except OSError:
                continue
            if vid.lower() == f"0x{vendor_id}" and cls.lower().startswith("0x03"):
                name = _pci_device_name(dev.name) or f"PCI {vendor_id}:display"
                return True, name
    except OSError:
        pass
    return False, ""


def _pci_device_name(pci_addr: str) -> str:
    """Best-effort human-readable name via lspci, if present; sysfs alone has no name field."""
    if not shutil.which("lspci"):
        return ""
    try:
        out = subprocess.run(["lspci", "-s", pci_addr], capture_output=True, text=True, timeout=5)
        line = (out.stdout or "").strip()
        return line.split(": ", 1)[-1] if ": " in line else line
    except (subprocess.SubprocessError, OSError):
        return ""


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


#: which onnxruntime execution provider each vendor choice maps to. Each needs its OWN
#: onnxruntime PyPI build installed on THIS machine — they're mutually-exclusive packages
#: (onnxruntime-gpu / onnxruntime-openvino / onnxruntime-rocm), verified against onnxruntime's
#: own execution-providers docs (each provider ships in its own wheel; there is no single
#: build with all backends). ROCm's supported-GPU list is narrow (mostly datacenter/workstation
#: Radeon cards) — Ryzen integrated graphics is generally NOT on it, so 'amd' on an APU-only
#: box will very likely fall back to CPU; that's flagged in the summary, not silently hidden.
_VENDOR_PROVIDER = {
    "nvidia": "CUDAExecutionProvider",   # pip install onnxruntime-gpu (+ CUDA/cuDNN)
    "intel": "OpenVINOExecutionProvider",  # pip install onnxruntime-openvino (CPU+iGPU+Arc)
    "amd": "ROCMExecutionProvider",      # pip install onnxruntime-rocm (Linux, narrow GPU list)
}


def _available_providers() -> set:
    try:
        import onnxruntime as ort
        return set(ort.get_available_providers())
    except Exception:
        return set()


def _provider_available(vendor: str) -> bool:
    provider = _VENDOR_PROVIDER.get(vendor)
    return bool(provider) and provider in _available_providers()


def resolve_gpu_vendor(hw: dict, requested: str) -> str:
    """'auto' picks whichever vendor is BOTH physically present AND has a working onnxruntime
    provider installed; otherwise CPU. An explicit vendor is honored only if its provider is
    actually installed (else falls back to CPU with a clear log line). 'hybrid' is resolved
    separately by benchmark_vendor(), which needs a loaded model to time — this function only
    picks the CANDIDATE vendor hybrid would benchmark against CPU (same logic as 'auto')."""
    if requested == "none":
        return "none"
    if requested in _VENDOR_PROVIDER:
        if _provider_available(requested):
            return requested
        log.warning("gpu_vendor=%s requested but %s is not installed (pip install "
                   "onnxruntime-%s) — using CPU", requested, _VENDOR_PROVIDER[requested],
                   {"nvidia": "gpu", "intel": "openvino", "amd": "rocm"}[requested])
        return "none"
    # auto/hybrid: prefer whichever is present AND installed, NVIDIA first (most common/best tested)
    if hw.get("has_gpu") and _provider_available("nvidia"):
        return "nvidia"
    if hw.get("intel_gpu") and _provider_available("intel"):
        return "intel"
    if hw.get("amd_gpu") and _provider_available("amd"):
        return "amd"
    return "none"


def benchmark_vendor(vendor: str, model_root: str, model_name: str,
                      runs: int = 12, warmup: int = 3) -> dict:
    """Times real inference on CPU vs `vendor`'s GPU provider using the actual recognition
    (embedding) model this app runs per detected face — not a synthetic/generic benchmark —
    and returns which one is genuinely faster on THIS machine. Small face-embedding models
    (112x112 input) don't reliably win on a GPU once you count data transfer overhead, so this
    measures it instead of assuming a GPU is always the better choice.

    Returns {"cpu_ms": float, "gpu_ms": float|None, "winner": "cpu"|vendor, "note": str}.
    gpu_ms is None (winner forced to "cpu") if the vendor's provider can't even load."""
    import glob
    import time as _time

    import numpy as np
    import onnxruntime as ort

    candidates = glob.glob(f"{model_root}/models/{model_name}/w600k_r50.onnx") or \
                 glob.glob(f"{model_root}/models/{model_name}/*.onnx")
    if not candidates:
        return {"cpu_ms": 0.0, "gpu_ms": None, "winner": "cpu",
                "note": "no model file found to benchmark — defaulting to CPU"}
    model_path = candidates[0]
    x = np.random.rand(1, 3, 112, 112).astype(np.float32)

    def _session_with_stderr_check(providers):
        """OpenVINOExecutionProvider can silently keep running (get_providers() still lists
        it, no Python exception) even when the requested DEVICE (e.g. GPU) isn't actually
        reachable — it just falls back to its own internal CPU-device execution, invisible to
        the public API. Verified live: requesting device_type=GPU without the intel-opencl-icd
        driver installed prints '[OpenVINO] Device GPU is not available' straight to the
        process's stderr FILE DESCRIPTOR (not Python's sys.stderr, so a normal try/except or
        redirect doesn't see it) and returns an apparently-healthy session anyway. Capture fd 2
        directly around session creation so we can detect that and refuse to benchmark a fake
        GPU run as if it were real."""
        stderr_fd = 2
        saved_fd = os.dup(stderr_fd)
        r_fd, w_fd = os.pipe()
        os.dup2(w_fd, stderr_fd)
        os.close(w_fd)
        try:
            sess = ort.InferenceSession(model_path, providers=providers)
        except Exception as exc:
            sess = None
            log.warning("benchmark: provider %s failed to load (%s)", providers, exc)
        finally:
            os.dup2(saved_fd, stderr_fd)
            os.close(saved_fd)
        os.set_blocking(r_fd, False)
        try:
            captured = os.read(r_fd, 65536).decode(errors="replace")
        except BlockingIOError:
            captured = ""
        os.close(r_fd)
        if sess is not None and "is not available" in captured:
            log.warning("benchmark: %s reported a device as unavailable: %s",
                        providers, captured.strip().splitlines()[-1] if captured else "")
            return None
        return sess

    def _time_provider(providers, expect_provider: str | None) -> float | None:
        sess = _session_with_stderr_check(providers)
        if sess is None:
            return None
        # belt-and-braces: also confirm the provider we asked for is the one actually active,
        # in case a future onnxruntime build silently substitutes without logging at all.
        active = sess.get_providers()
        if expect_provider and (not active or active[0] != expect_provider):
            log.warning("benchmark: requested %s but onnxruntime silently fell back to %s",
                        expect_provider, active)
            return None
        inp = sess.get_inputs()[0].name
        try:
            for _ in range(warmup):
                sess.run(None, {inp: x})
            t0 = _time.perf_counter()
            for _ in range(runs):
                sess.run(None, {inp: x})
            return (_time.perf_counter() - t0) * 1000 / runs
        except Exception as exc:
            log.warning("benchmark: provider %s failed during inference (%s)", providers, exc)
            return None

    cpu_ms = _time_provider(["CPUExecutionProvider"], "CPUExecutionProvider")
    if cpu_ms is None:
        return {"cpu_ms": 0.0, "gpu_ms": None, "winner": "cpu",
                "note": "CPU benchmark itself failed — falling back to CPU anyway"}

    provider = _VENDOR_PROVIDER.get(vendor)
    if not provider or not _provider_available(vendor):
        return {"cpu_ms": round(cpu_ms, 2), "gpu_ms": None, "winner": "cpu",
                "note": f"no usable GPU provider for '{vendor}' to benchmark against"}

    # OpenVINOExecutionProvider defaults to ITS OWN CPU plugin (a different, legitimately
    # faster CPU backend) unless explicitly told to target the GPU device — without this it
    # would "win" the benchmark for being a faster CPU backend, not for using the GPU at all.
    gpu_providers = ([(provider, {"device_type": "GPU"}), "CPUExecutionProvider"]
                      if vendor == "intel" else [provider, "CPUExecutionProvider"])
    gpu_ms = _time_provider(gpu_providers, provider)
    if gpu_ms is None:
        return {"cpu_ms": round(cpu_ms, 2), "gpu_ms": None, "winner": "cpu",
                "note": f"{provider} present but failed to actually run — using CPU"}

    winner = vendor if gpu_ms < cpu_ms else "cpu"
    return {
        "cpu_ms": round(cpu_ms, 2), "gpu_ms": round(gpu_ms, 2), "winner": winner,
        "note": f"{vendor} {'faster' if winner == vendor else 'slower'} than CPU on this machine "
                f"({round(gpu_ms, 1)}ms vs {round(cpu_ms, 1)}ms per face)",
    }


def resolve_effective_vendor(hw: dict, requested: str, model_root: str, model_name: str) -> tuple[str, str]:
    """Resolves the vendor that will ACTUALLY be requested from onnxruntime, handling the
    'hybrid' mode: benchmarks the auto-detected candidate GPU against CPU on the real
    recognition model and keeps whichever measured faster. Returns (vendor, note) — vendor is
    'none' or a _VENDOR_PROVIDER key; note explains the decision (benchmark numbers for
    hybrid, or empty for the other modes which don't measure anything)."""
    if requested != "hybrid":
        return resolve_gpu_vendor(hw, requested), ""
    candidate = resolve_gpu_vendor(hw, "auto")
    if candidate == "none":
        return "none", "hybrid: no usable GPU provider detected — using CPU"
    result = benchmark_vendor(candidate, model_root, model_name)
    return result["winner"], f"hybrid: {result['note']}"


def _gpu_available_to_ort(config) -> bool:
    """Back-compat shim (old NVIDIA-only check) — kept because pick_profile() below still
    takes a plain use_gpu bool; superseded by resolve_gpu_vendor for the new multi-vendor path."""
    return _provider_available("nvidia")


def pick_profile(hw: dict, colocated: bool, forced: str, gpu_vendor: str = "none") -> tuple[str, dict]:
    """gpu_vendor: resolved by resolve_gpu_vendor() — 'none' or one of _VENDOR_PROVIDER."""
    cpu = hw["cpu_count"]
    ram = hw["ram_gb"]
    # co-located: Odoo + Postgres need headroom, so budget on half the cores.
    eff_cores = max(1, cpu // 2) if colocated else cpu

    if forced == "gpu" or (forced == "auto" and gpu_vendor in _VENDOR_PROVIDER):
        provider = _VENDOR_PROVIDER.get(gpu_vendor, "CUDAExecutionProvider")
        return f"gpu-{gpu_vendor}" if gpu_vendor in _VENDOR_PROVIDER else "gpu", dict(
            providers=[provider, "CPUExecutionProvider"],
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


def ensure_first_run_prompt(config_path: str | os.PathLike) -> None:
    """On first run (config.yaml has no `optimize:` section yet), interactively ask two
    questions — co-located with Odoo? and which machine tier? — then persist the answer into
    config.yaml so it's asked once, not every start. Silently skipped when not a TTY
    (systemd/non-interactive), where 'auto' detection alone is used instead."""
    import yaml

    path = Path(config_path)
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except OSError:
        return
    if "optimize" in data:
        return  # already answered (or explicitly configured) — don't ask again
    if not sys.stdin.isatty():
        log.info("first run, non-interactive shell — using auto-detected optimization")
        return

    hw = detect_hardware()
    print("\n== Face Attendance — first-run performance setup ==")
    print(f"Detected: {hw['cpu_count']} CPU cores, {hw['ram_gb']} GB RAM, "
          f"GPU: {hw['gpu_name'] or 'none detected'}")
    colocated = _ask_yes_no(
        "Does this machine ALSO run Odoo + PostgreSQL (same server)?", default=False)
    print("Machine tiers: [1] Laptop  [2] Desktop PC  [3] Dedicated server  [4] Auto-detect (recommended)")
    tier_choice = input("Choose 1-4 [4]: ").strip() or "4"
    profile = {"1": "laptop", "2": "pc", "3": "server", "4": "auto"}.get(tier_choice, "auto")

    _offer_gpu_driver_install(hw)

    data["optimize"] = {
        "auto": True, "profile": profile, "preset": "balanced",
        "use_gpu": True, "colocated": "yes" if colocated else "no",
    }
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    print(f"Saved to {path} — change anytime under 'optimize:' or Odoo Settings "
          f"(GPU vendor default is 'Hybrid' — it benchmarks CPU vs GPU itself, so it's safe "
          f"to leave alone even if you skipped driver install below).\n")


#: vendor -> (pip package, apt/system driver command or None if pip alone is enough)
_DRIVER_INSTALL = {
    "nvidia": ("onnxruntime-gpu", None),  # needs CUDA/cuDNN — too environment-specific to
                                           # script safely; point to NVIDIA's own installer docs
    "intel": ("onnxruntime-openvino", "sudo apt-get install -y intel-opencl-icd"),
    "amd": ("onnxruntime-rocm", None),    # ROCm install is a multi-step OS-specific process
}


def _offer_gpu_driver_install(hw: dict) -> None:
    """First-run only: if a GPU is physically present but its onnxruntime package isn't
    installed yet, ask whether to install it now. Only ever runs `pip install` (safe,
    reversible, no elevated privileges) — the SYSTEM driver (e.g. intel-opencl-icd) needs sudo
    and a password this script doesn't have, so that command is printed for the user to run
    themselves, never auto-executed. Defaults to skip, exactly as asked: install now, or skip
    for safety and decide later from Settings/OPTIMIZATION.md."""
    present = []
    if hw.get("has_gpu") and not _provider_available("nvidia"):
        present.append(("nvidia", hw.get("gpu_name") or "NVIDIA GPU"))
    if hw.get("intel_gpu") and not _provider_available("intel"):
        present.append(("intel", hw.get("intel_gpu_name") or "Intel GPU"))
    if hw.get("amd_gpu") and not _provider_available("amd"):
        present.append(("amd", hw.get("amd_gpu_name") or "AMD GPU"))
    if not present:
        return  # nothing detected, or already installed — nothing to ask

    for vendor, name in present:
        pkg, driver_cmd = _DRIVER_INSTALL[vendor]
        print(f"\nDetected {vendor.upper()} GPU: {name}")
        print(f"  Not yet usable — needs the '{pkg}' Python package"
              + (f" AND the system driver ({driver_cmd})" if driver_cmd else " (plus that "
                 "vendor's own driver/toolkit — see OPTIMIZATION.md)") + ".")
        install = _ask_yes_no(f"Install '{pkg}' now (pip install, no sudo needed)?", default=False)
        if install:
            log.info("installing %s ...", pkg)
            rc = subprocess.run([sys.executable, "-m", "pip", "install", pkg]).returncode
            if rc == 0:
                print(f"  Installed {pkg}.")
            else:
                print(f"  pip install {pkg} failed (exit {rc}) — see output above.")
        else:
            print("  Skipped for now — install anytime with: "
                  f"pip install {pkg}")
        if driver_cmd:
            print(f"  System driver still required (needs sudo, run this yourself):\n"
                  f"    {driver_cmd}")
        print("  GPU vendor is 'Hybrid' by default in Settings — it only uses the GPU once it "
              "measures it's actually faster, so leaving it on Hybrid is safe either way.")


def _ask_yes_no(question: str, default: bool) -> bool:
    hint = "Y/n" if default else "y/N"
    ans = input(f"{question} [{hint}]: ").strip().lower()
    if not ans:
        return default
    return ans in ("y", "yes")


def autotune(config) -> str:
    """Detect hardware and (if enabled) tune config.recognition in place. Returns a summary.
    Runs ONCE at startup — gpu_vendor/cpu_threads are also settable live from Odoo (Settings),
    but only take full effect on the NEXT restart (see apply_cpu_threads/resolve_gpu_vendor
    docstrings for why: they're baked into the ONNX session at load time)."""
    opt = getattr(config, "optimize", None)
    rc = config.recognition
    hw = detect_hardware()
    requested = getattr(rc, "gpu_vendor", "hybrid")
    gpu_vendor, bench_note = resolve_effective_vendor(hw, requested, rc.model_root, rc.model_name)
    threads = apply_cpu_threads(rc, getattr(rc, "cpu_threads", "auto"),
                                colocated=_is_colocated(config))

    if opt is None or not opt.auto:
        rc.providers = ([_VENDOR_PROVIDER[gpu_vendor], "CPUExecutionProvider"]
                        if gpu_vendor in _VENDOR_PROVIDER else ["CPUExecutionProvider"])
        summary = (f"auto-optimize OFF — {hw['cpu_count']} cores, {hw['ram_gb']}GB RAM, "
                   f"GPU={_gpu_summary(hw, gpu_vendor)}, threads={threads}")
        if bench_note:
            summary += f" · {bench_note}"
        if opt is not None:
            opt.summary = summary
        log.info(summary)
        return summary

    colocated = _is_colocated(config)
    tier, prof = pick_profile(hw, colocated, opt.profile, gpu_vendor)
    _apply_preset(prof, getattr(config.optimize, "preset", "balanced"))

    for key, val in prof.items():
        setattr(rc, key, val)

    summary = (f"tier={tier}{'+colocated' if colocated else ''} · "
               f"{hw['cpu_count']} cores / {hw['ram_gb']}GB / GPU={_gpu_summary(hw, gpu_vendor)} → "
               f"det_size={rc.det_size}, target_fps={rc.target_fps}, detect_every={rc.detect_every}, "
               f"providers={gpu_vendor if gpu_vendor != 'none' else 'CPU'}, threads={threads}")
    if bench_note:
        summary += f" · {bench_note}"
    opt.summary = summary
    opt.tier = tier
    opt.colocated = "yes" if colocated else "no"
    log.info("auto-optimize: %s", summary)
    return summary


def _gpu_summary(hw: dict, resolved_vendor: str) -> str:
    if resolved_vendor != "none":
        return resolved_vendor
    present = []
    if hw.get("has_gpu"):
        present.append(f"nvidia:{hw['gpu_name']} (not usable — install onnxruntime-gpu)")
    if hw.get("intel_gpu"):
        present.append(f"intel:{hw['intel_gpu_name']} (not usable — install onnxruntime-openvino)")
    if hw.get("amd_gpu"):
        present.append(f"amd:{hw['amd_gpu_name']} (not usable — install onnxruntime-rocm)")
    return "; ".join(present) if present else "none"


# ---- live settings from Odoo (Settings -> Performance & Hardware) ---------------------
# Unlike autotune() above (runs once at startup), these apply to an ALREADY-RUNNING
# RecognitionConfig from supervisor.sync_settings — but only the subset that can actually
# take effect without reloading the ONNX session: target_fps and detect_every. det_size and
# the execution providers (CPU vs GPU) are still updated on the config object (so they're
# correct on the NEXT start), but the currently-loaded backend keeps using whatever it was
# built with until the process restarts — that's an ONNX limitation, not a bug.
_LIVE_PRESET_FPS = {"eco": 2.0, "balanced": 3.0, "accurate": 5.0}
_LIVE_PRESET_SKIP = {"eco": 4, "balanced": 3, "accurate": 2}


def apply_live_preset(rc, preset: str) -> None:
    if preset in _LIVE_PRESET_FPS:
        rc.target_fps = _LIVE_PRESET_FPS[preset]
        rc.detect_every = _LIVE_PRESET_SKIP[preset]


def apply_gpu_vendor(rc, requested_vendor: str) -> bool:
    """Resolve + apply a GPU vendor choice ('hybrid'/'auto'/'none'/'nvidia'/'intel'/'amd') to
    rc. 'hybrid' re-runs the CPU-vs-GPU benchmark right away (not just at the next restart) so
    the Optimization summary reflects the new choice immediately, even though the loaded ONNX
    session itself still needs a restart to actually switch providers.
    Returns True if the resolved provider list actually changed from what's currently set —
    i.e. a restart is now needed for it to take effect (baked into the ONNX session)."""
    hw = detect_hardware()
    vendor, note = resolve_effective_vendor(hw, requested_vendor, rc.model_root, rc.model_name)
    if note:
        log.info(note)
    wanted = ([_VENDOR_PROVIDER[vendor], "CPUExecutionProvider"]
             if vendor in _VENDOR_PROVIDER else ["CPUExecutionProvider"])
    rc.gpu_vendor = requested_vendor
    if rc.providers == wanted:
        return False
    rc.providers = wanted
    return True


def apply_cpu_threads(rc, mode: str, colocated: bool = False) -> int:
    """Resolve + apply a thread-count MODE ('auto'/'multi'/'single') to rc.intra_threads (the
    actual number onnxruntime will be told to use — see app/onnx_threads.py for why this can't
    go through insightface's public API). Returns the resolved thread count.

    'single' = 1 (right choice once camera-level parallelism alone saturates the machine —
    e.g. many cameras already running concurrently, where per-inference multi-threading would
    just have them fight each other for the same cores instead of helping).
    'multi' = use (most of) the machine's cores — best for few cameras / one at a time.
    'auto' = a middle ground, halved again when co-located with Odoo+Postgres."""
    cores = os.cpu_count() or 2
    rc.cpu_threads = mode
    if mode == "single":
        threads = 1
    elif mode == "multi":
        threads = max(1, cores - (1 if colocated else 0))
    else:  # auto
        threads = max(1, cores // (4 if colocated else 2))
    rc.intra_threads = threads
    rc.inter_threads = 1
    os.environ["OMP_NUM_THREADS"] = str(threads)  # best-effort; not all builds honor it
    return threads

# Performance, RAM/CPU & GPU — tuning guide

The camera server does the heavy work (decode + detect + recognize). Here's how to make it
use resources well, and how to move to GPU.

## How the cost breaks down (per camera)
1. **RTSP decode** (ffmpeg) — proportional to resolution. 1080p main stream ≫ 480p substream.
2. **JPEG decode** in the recognition thread (once per processed frame).
3. **Face detection** (SCRFD) — bounded by `det_size` (default 640), not input resolution.
4. **Embedding + match** (ArcFace) — per detected face.
5. **Annotation encode** — only when a viewer watches `?boxes=1`.

## Built-in optimizations (already on)
- **Motion-gated detection** (`recognition.motion_gated: true`) — when the scene is static,
  detection is skipped entirely (near-zero CPU). A keep-alive still runs every
  `idle_detect_every_s` (5s) so a person who stopped moving stays recognized.
- **Recognition downscale** (`recog_max_width: 960`) — frames are shrunk before detection, so
  a High/1080p camera doesn't cost more to *detect* than a substream. The plain live feed
  (boxes off) stays full quality.
- **Skip match when nobody enrolled** — no cosine search until the gallery has entries.
- **Per-viewer preview quality** — `/live/<cam>?q=low|medium` downscales for that viewer only;
  never affects recognition or other viewers.
- **Decode-once** — one ffmpeg per camera feeds both the live feed and recognition.

## Tuning knobs (`server/config.yaml` → `recognition:`)
| Knob | Effect | Lower CPU |
|------|--------|-----------|
| `target_fps` (3) | recognition frames/sec per camera | ↓ to 1–2 |
| `detect_every` (3) | run detection every Nth frame | ↑ to 5 |
| `det_size` (640) | detector input size | ↓ to 320 (less accurate on small faces) |
| `recog_max_width` (960) | downscale before detect | ↓ to 640 |
| `idle_detect_every_s` (5) | keep-alive when idle | ↑ to 10 |
| camera `video_quality` | use **Medium** (substream) for cameras you only need recognition on | — |

**Rules of thumb (CPU):** modern quad-core handles ~3–5 cameras on substream with motion-gating.
Each camera on **High (1080p)** roughly doubles its decode cost — reserve High for cameras you
actually watch, keep the rest on Medium/Auto.

## RAM
- Base + buffalo_l model ≈ **600–700 MB** RSS regardless of camera count (model loaded once).
- Each camera adds a modest buffer. If RAM-constrained, fewer High cameras is the main lever.

## GPU (NVIDIA / Intel / AMD) — set from Odoo Settings → Performance & Hardware

This is a **live Odoo setting** (`gpu_vendor`), not something you hand-edit in `config.yaml`
day-to-day — Odoo pushes it down to the server on the next sync, and changing it restarts the
server process to load the new onnxruntime provider (systemd `Restart=always` recommended so
it comes back up on its own; on a dev box without systemd, relaunch `python run.py` manually).

**Modes:**
- **Hybrid (recommended, default)** — at startup the server times a REAL inference pass on
  CPU and on whatever GPU it detects, using the actual face-embedding model this app runs
  (not a synthetic benchmark), and keeps whichever measured faster. Small 112×112
  face-embedding models don't reliably win on a GPU once you count data-transfer overhead —
  this measures it instead of assuming a GPU is always the better choice. The result (with the
  actual ms/face numbers) is logged and shown in the server's Optimization summary field.
- **Auto-detect** — prefers a present + installed GPU with no speed check (the old behavior).
- **CPU only** — always disables GPU use.
- **NVIDIA / Intel / AMD** — pin one vendor explicitly, skipping detection.

These are mutually exclusive — one execution mode runs at a time. The CPU provider itself can
never be fully "disabled": onnxruntime always keeps it as the automatic fallback if the chosen
GPU provider fails to load. That's a safety net, not a separate toggle.

### Each vendor needs its OWN onnxruntime package (mutually exclusive, same `onnxruntime`
### Python import — installing more than one leaves whichever installed LAST in control)

**NVIDIA** — needs CUDA + cuDNN installed system-wide first:
```bash
pip uninstall onnxruntime
pip install onnxruntime-gpu
```
Integrated/AMD GPUs are not supported by `onnxruntime-gpu` — an NVIDIA discrete/laptop GPU only.

**Intel (integrated graphics or Arc), via OpenVINO** — needs the system compute driver too,
not just the Python package, or it silently falls back to CPU:
```bash
sudo apt-get install -y intel-opencl-icd   # the actual GPU driver — REQUIRED, not optional
pip install onnxruntime-openvino
```
Verified on real hardware (Intel UHD Graphics 620 iGPU, laptop): before installing
`intel-opencl-icd`, OpenVINO printed `Device GPU is not available` and silently ran on its own
CPU plugin instead — looked like it worked (no Python exception) but never touched the GPU.
After installing the driver, the same iGPU measured ~2.2x faster than CPU for the real
recognition model (~110ms vs ~250ms per face). Confirms this benchmark step is necessary, not
cosmetic — presence of an iGPU alone doesn't mean it's usable.

**AMD**, via ROCm (Linux only):
```bash
pip install onnxruntime-rocm
```
ROCm's supported-GPU list is narrow — mostly datacenter/workstation Radeon cards. Ryzen
integrated graphics is generally **not** on it; an APU-only machine will likely still end up
on CPU even with this installed (the app logs this plainly rather than pretending it worked).

### First-run driver prompt
On first interactive start (no `optimize:` section in `config.yaml` yet, real TTY), the app
detects any GPU present and, if its matching onnxruntime package isn't installed, asks whether
to install it now (`pip install` only — safe/reversible, no sudo). It does **not** attempt to
auto-run the system driver command (e.g. the `apt-get` line above) since that needs sudo and a
password — it prints the exact command for you to run yourself. Default answer is **skip**, so
a non-interactive/systemd start never blocks or changes anything without you asking it to.

Verify on startup: the log prints `InsightFace ready (buffalo_l, GPU, det_size=640)` when a GPU
provider actually loaded, or the CPU line otherwise. With a working GPU you can raise
`target_fps`, `det_size`, and run many more cameras.

## Accuracy (aim for 98–99%)
buffalo_l is ArcFace-R50 (~99.8% on LFW), but *real-world* accuracy is set by how you enroll
and threshold — not just the model:
- **Raise `known_threshold`** from 0.35 → **0.5** (stricter; fewer false matches). A match at
  0.36 is barely above 0.35 and risky. 0.5–0.6 is a good production range.
- **Enroll good photos**: frontal, well-lit, one face, reasonably high-res. Bad reference =
  bad matching regardless of model.
- **Multiple angles per person** (roadmap: multi-image enrollment) averages embeddings and
  lifts accuracy for people seen at odd angles.
- **Camera placement**: faces should be ≥ ~80 px wide in frame; raise `det_size` if faces are small.
- Night/IR and extreme angles reduce accuracy — place cameras at face height near entry points.

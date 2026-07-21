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

## GPU (NVIDIA) — big speedup for many cameras / higher fps
1. Install CUDA + cuDNN, then swap onnxruntime:
   ```bash
   pip uninstall onnxruntime
   pip install onnxruntime-gpu
   ```
2. In `config.yaml`:
   ```yaml
   recognition:
     providers: ["CUDAExecutionProvider", "CPUExecutionProvider"]
   ```
   (The backend auto-uses `ctx_id=0` when a CUDA provider is present.)
3. Verify on startup: the log prints `InsightFace ready (buffalo_l, GPU, det_size=640)`.
4. With a GPU you can raise `target_fps`, `det_size`, and run many more cameras.

**Laptop/PC with a GPU:** same steps. If it's an NVIDIA laptop GPU, it works; integrated/AMD
GPUs aren't supported by onnxruntime-gpu (stay on CPU, use motion-gating + Medium quality).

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

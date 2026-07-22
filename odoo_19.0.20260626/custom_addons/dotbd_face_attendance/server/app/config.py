"""Config loading: YAML for structure, environment variables for all secrets."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class CameraConfig:
    id: str
    name: str
    role: str = "area"
    decision_mode: str = "presence_timeout"
    host: str = ""
    port: int = 554
    username: str = "admin"
    password_env: str = ""
    password_direct: str = ""       # password supplied directly (e.g. pulled from Odoo)
    channel: int = 1
    subtype: int = 1
    path_template: str = "/cam/realmonitor?channel={channel}&subtype={subtype}"
    line_config: str = ""
    enabled: bool = True
    quality: str = "auto"           # auto | high | medium | low | custom
    jpeg_quality: int | None = None  # ffmpeg -q:v, only used when quality == 'custom'

    @classmethod
    def from_dict(cls, d: dict) -> "CameraConfig":
        """Build from an Odoo /cameras payload (password comes in directly)."""
        return cls(
            id=d["id"], name=d.get("name", d["id"]),
            role=d.get("role", "area"),
            decision_mode=d.get("decision_mode", "presence_timeout"),
            host=d.get("host", ""), port=int(d.get("port", 554)),
            username=d.get("username", "admin"),
            password_direct=d.get("password", ""),
            channel=int(d.get("channel", 1)), subtype=int(d.get("subtype", 1)),
            path_template=d.get("path_template", cls.path_template),
            line_config=d.get("line_config", ""),
            enabled=bool(d.get("enabled", True)),
            quality=d.get("quality", "auto"),
            jpeg_quality=d.get("jpeg_quality"),
        )

    @property
    def password(self) -> str:
        if self.password_direct:
            return self.password_direct
        return os.environ.get(self.password_env, "") if self.password_env else ""

    def signature(self) -> tuple:
        """Identity of the connection — used to detect changes on re-sync."""
        return (self.host, self.port, self.username, self.password, self.channel,
                self.subtype, self.path_template, self.enabled, self.quality,
                self.jpeg_quality)

    @property
    def rtsp_url(self) -> str:
        return self.rtsp_url_for(self.subtype)

    def rtsp_url_for(self, subtype: int) -> str:
        """Build the RTSP URL for a specific subtype (0=main, 1=sub) — used by quality presets."""
        path = self.path_template.format(channel=self.channel, subtype=subtype)
        cred = f"{self.username}:{self.password}@" if self.username else ""
        return f"rtsp://{cred}{self.host}:{self.port}{path}"

    def safe_url_for(self, subtype: int) -> str:
        """Password-masked URL for the given subtype — safe for logs."""
        path = self.path_template.format(channel=self.channel, subtype=subtype)
        cred = f"{self.username}:***@" if self.username else ""
        return f"rtsp://{cred}{self.host}:{self.port}{path}"

    def safe_url(self) -> str:
        """RTSP URL with the password masked — safe for logs."""
        path = self.path_template.format(channel=self.channel, subtype=self.subtype)
        cred = f"{self.username}:***@" if self.username else ""
        return f"rtsp://{cred}{self.host}:{self.port}{path}"


@dataclass
class OdooConfig:
    base_url: str = "http://localhost:8069"
    db: str = ""
    api_key_env: str = "FACE_API_KEY"
    heartbeat_interval: int = 30
    request_timeout: int = 8

    @property
    def api_key(self) -> str:
        return os.environ.get(self.api_key_env, "")


@dataclass
class ServerConfig:
    name: str = "face-server-1"
    host: str = "0.0.0.0"
    port: int = 8899
    live_fps: int = 12
    camera_sync_interval_s: int = 60   # how often to pull the camera list from Odoo


@dataclass
class RecognitionConfig:
    enabled: bool = False
    model_root: str = "./models"
    model_name: str = "buffalo_l"
    det_size: int = 640
    known_threshold: float = 0.5    # cosine; 0.5–0.6 = production (0.35 was too loose)
    detect_every: int = 3
    target_fps: float = 3.0
    recog_max_width: int = 960      # downscale frames to this width before detection
    exit_timeout_s: float = 600.0
    unknown_cooldown_s: float = 30.0
    gallery_sync_interval_s: int = 300
    person_detection: bool = True   # draw person boxes (OpenCV HOG, no extra download)
    object_detection: bool = False  # YOLOv8n COCO objects (needs models/yolo/yolov8n.onnx)
    object_conf: float = 0.35
    object_classes: list = field(
        default_factory=lambda: ["person", "bicycle", "car", "motorcycle", "bus", "truck",
                                 "cat", "dog"]
    )
    plate_recognition: bool = False  # ANPR: OpenCV Haar cascade + Tesseract OCR (see plate.py)
    plate_conf: float = 0.4          # min OCR confidence proxy (post-filter, see plate.py)
    plate_cooldown_s: float = 20.0   # min seconds between plate reads of the same camera
    # --- performance ---
    motion_gated: bool = True       # only run detection on motion (+ idle keep-alive)
    idle_detect_every_s: float = 5.0
    providers: list = field(default_factory=lambda: ["CPUExecutionProvider"])
    # For GPU: set providers to ["CUDAExecutionProvider","CPUExecutionProvider"] and install
    # onnxruntime-gpu. det_size can be dropped (e.g. 320) to cut CPU cost further.
    # NOTE: det_size/providers only take effect on the NEXT process start (they're baked into
    # the loaded ONNX session) — Settings applies them live to this config object, but the
    # active backend needs a Restart (or Restart/Shutdown button) to actually pick them up.

    # --- hardware acceleration + threading (see app/autotune.py) ---
    # gpu_vendor picks WHICH onnxruntime execution provider to request:
    #   hybrid | auto | none | nvidia (CUDA) | intel (OpenVINO — CPU+iGPU+Arc) | amd (ROCm —
    #   Linux, limited to specific supported discrete GPUs; Ryzen iGPUs are generally NOT
    #   supported by ROCm). 'hybrid' benchmarks a real inference pass on CPU vs the detected
    #   GPU at startup and keeps whichever is actually faster (small face models don't always
    #   win on a GPU); 'auto' just prefers a present+installed GPU with no speed check. These
    #   are mutually exclusive selections — exactly one execution mode runs at a time; the CPU
    #   provider itself can never be fully "disabled" since onnxruntime always keeps it as the
    #   automatic fallback if a GPU provider fails to load (a safety net, not a togglable mode).
    #   Each vendor needs its OWN onnxruntime PyPI build installed (onnxruntime-gpu /
    #   onnxruntime-openvino / onnxruntime-rocm) — they are separate, mutually-exclusive
    #   packages (all provide the same `onnxruntime` import), so a machine only ever has ONE
    #   actually usable. If the requested vendor's provider isn't actually available, this
    #   falls back to CPU and logs what to install.
    gpu_vendor: str = "hybrid"
    # cpu_threads: auto | multi | single. Only meaningful for the CPU provider (also applies
    # to a GPU provider's CPU fallback ops). 'multi' can speed up a single camera's inference,
    # but with several cameras already running in parallel it can instead SLOW things down by
    # oversubscribing the same cores; 'single' is the right choice once you have enough
    # cameras that camera-level parallelism already saturates the machine.
    cpu_threads: str = "auto"
    # resolved by autotune.apply_cpu_threads() from cpu_threads; what actually gets applied to
    # onnxruntime sessions at startup (see app/onnx_threads.py) since insightface's model
    # loader does not forward `sess_options`, so this can't be set through its public API.
    intra_threads: int = 0   # 0 = onnxruntime default (usually = physical cores)
    inter_threads: int = 1

    # --- background auto-learning ---
    # When a face matches an enrolled identity with HIGH confidence (well above
    # known_threshold, to avoid reinforcing a borderline/wrong match), that sighting is
    # automatically added as a new reference photo for that identity — the gallery keeps
    # improving from real sightings without anyone having to manually resolve an Unknown.
    # This runs ALONGSIDE (not instead of) the manual learn-on-resolve flow.
    auto_learn: bool = True
    auto_learn_min_score: float = 0.62   # stricter than known_threshold on purpose
    auto_learn_cooldown_s: float = 3600.0  # min gap between auto-learned photos per identity
    auto_learn_max_photos: int = 20        # oldest auto-learned photo pruned beyond this


@dataclass
class RecordingConfig:
    """Event video recording. A short clip is captured around each event (attendance,
    unknown face, or motion) from the camera's in-memory frame history."""
    enabled: bool = True
    seconds: int = 10               # clip length after the trigger
    pre_seconds: int = 3            # pre-roll included from before the trigger
    max_seconds: int = 120          # hard cap (user-configurable up to 1-2 min)
    cooldown_s: float = 12.0        # min gap between clips on one camera (debounces motion)
    motion_trigger: bool = True     # also record on motion (not just recognised events)
    max_upload_mb: float = 20.0     # skip uploading a clip larger than this to Odoo

    def clamp(self) -> None:
        self.seconds = max(2, min(int(self.seconds), int(self.max_seconds)))
        self.pre_seconds = max(0, min(int(self.pre_seconds), 30))

    @property
    def history_s(self) -> float:
        # size the in-memory pre-roll buffer to the CURRENT clip length (not the cap), so
        # memory tracks what's actually configured. Re-applied live when settings change.
        return self.pre_seconds + self.seconds + 2 if self.enabled else 0.0


@dataclass
class MediaConfig:
    """Where event photos/clips end up.
    upload_enabled=False (default) = "link mode": files stay on THIS server, Odoo gets a
      signed download URL — saves Odoo/Odoo.sh filestore space and upload bandwidth. Best for
      Odoo.sh or a low-power on-prem Odoo. Requires this server to be reachable by the
      browsers viewing Odoo (same requirement the live camera view already has).
    upload_enabled=True = old behaviour: the file's bytes are embedded in the event payload
      and Odoo stores them as a normal attachment. Use this if the server ISN'T reachable by
      end-user browsers (e.g. it only talks to Odoo over a private link)."""
    upload_enabled: bool = False
    snapshot_dir: str = "./data/snapshots"


@dataclass
class OptimizeConfig:
    """Auto-optimization: detect this machine's hardware and tune `recognition` to fit it.
    See `app/autotune.py`. Runs once at startup, before recognition/recording start."""
    auto: bool = True
    profile: str = "auto"       # auto | laptop | pc | server | gpu  (manual override)
    preset: str = "balanced"    # eco | balanced | accurate
    use_gpu: bool = True        # try GPU if present + onnxruntime-gpu is installed
    colocated: str = "auto"     # auto | yes | no — is Odoo on this same machine?
    # populated by autotune() at runtime, reported on heartbeat for the Odoo setup guide:
    summary: str = ""
    tier: str = ""


@dataclass
class AppConfig:
    server: ServerConfig
    odoo: OdooConfig
    cameras: list[CameraConfig]
    recognition: RecognitionConfig = field(default_factory=RecognitionConfig)
    recording: RecordingConfig = field(default_factory=RecordingConfig)
    optimize: OptimizeConfig = field(default_factory=OptimizeConfig)
    media: MediaConfig = field(default_factory=MediaConfig)
    storage: dict = field(default_factory=dict)

    @property
    def enabled_cameras(self) -> list[CameraConfig]:
        return [c for c in self.cameras if c.enabled]


def _load_dotenv(env_path: Path) -> None:
    """Minimal .env loader (no external dependency)."""
    if not env_path.exists():
        return
    for raw in env_path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip())


def load_config(config_path: str | os.PathLike, env_path: str | os.PathLike | None = None) -> AppConfig:
    base = Path(config_path).resolve().parent
    _load_dotenv(Path(env_path) if env_path else base / ".env")

    data = yaml.safe_load(Path(config_path).read_text()) or {}
    server = ServerConfig(**(data.get("server") or {}))
    odoo = OdooConfig(**(data.get("odoo") or {}))
    cameras = [CameraConfig(**c) for c in (data.get("cameras") or [])]
    recognition = RecognitionConfig(**(data.get("recognition") or {}))
    recording = RecordingConfig(**(data.get("recording") or {}))
    recording.clamp()
    optimize = OptimizeConfig(**(data.get("optimize") or {}))
    media = MediaConfig(**(data.get("media") or {}))
    return AppConfig(server=server, odoo=odoo, cameras=cameras, recognition=recognition,
                     recording=recording, optimize=optimize, media=media,
                     storage=data.get("storage") or {})

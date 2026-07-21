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
    # --- performance ---
    motion_gated: bool = True       # only run detection on motion (+ idle keep-alive)
    idle_detect_every_s: float = 5.0
    providers: list = field(default_factory=lambda: ["CPUExecutionProvider"])
    # For GPU: set providers to ["CUDAExecutionProvider","CPUExecutionProvider"] and install
    # onnxruntime-gpu. det_size can be dropped (e.g. 320) to cut CPU cost further.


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
class AppConfig:
    server: ServerConfig
    odoo: OdooConfig
    cameras: list[CameraConfig]
    recognition: RecognitionConfig = field(default_factory=RecognitionConfig)
    recording: RecordingConfig = field(default_factory=RecordingConfig)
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
    return AppConfig(server=server, odoo=odoo, cameras=cameras, recognition=recognition,
                     recording=recording, storage=data.get("storage") or {})

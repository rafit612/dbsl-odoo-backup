# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    def action_run_auto_learn_scan(self):
        """Full Master Scan: re-scans ALL history (no time limit) across every source of
        identity-linked photos in the module — face.recognition.event (score-based matches)
        AND resolved face.unknown.visitor sightings — and pulls every qualifying one into the
        gallery as a training photo, uncapped (no per-identity photo limit). See
        face.identity.run_auto_learn_scan for the full mechanics and the trade-off note on why
        uncapped is fine at normal scale but worth revisiting if a gallery grows huge.
        To run this automatically on a schedule instead, activate/edit the 'Face Attendance:
        auto-learn scan' entry under Settings → Technical → Scheduled Actions (off by default;
        this button always works regardless of that)."""
        self.ensure_one()
        result = self.env["face.identity"].run_auto_learn_scan()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": (f"Full Master Scan: scanned {result['scanned']} sighting(s) "
                           f"across all history, added {result['created']} new training "
                           f"photo(s) (uncapped)."),
            },
        }

    def action_fetch_gemini_models(self):
        """Pulls the real list of models this API key can use from Gemini's models.list
        endpoint, keeps only the ones that support generateContent (image+text input — every
        current Gemini model does this; embedding-only models are filtered out), and picks a
        recommendation: the newest 'flash' model if one is available (fastest/cheapest per
        call, plenty accurate for a same-person yes/no check), else the newest 'pro' model.
        Verified against the live Gemini API REST docs (ai.google.dev/api/models) before
        building this — GET .../v1beta/models?key=..., response shape
        {"models": [{"name": "models/gemini-2.0-flash", "supportedGenerationMethods": [...]}]}."""
        self.ensure_one()
        api_key = self.gemini_api_key or self.env["ir.config_parameter"].sudo().get_param(
            "face_attendance.gemini_api_key")
        if not api_key:
            raise UserError("Set a Gemini API Key first (from aistudio.google.com/apikey).")
        from .face_identity import gemini_list_models
        try:
            models_, recommended = gemini_list_models(api_key)
        except Exception as exc:
            raise UserError(f"Could not fetch Gemini models: {exc}") from None
        if not models_:
            raise UserError("No usable (generateContent-capable) models returned for this key.")
        listing = "\n".join(
            f"{'⭐ ' if m == recommended else '   '}{m}" for m in models_
        )
        self.gemini_models_available = listing
        if recommended:
            self.gemini_model = recommended
        self.env["ir.config_parameter"].sudo().set_param(
            "face_attendance.gemini_models_available", listing)
        if recommended:
            self.env["ir.config_parameter"].sudo().set_param(
                "face_attendance.gemini_model", recommended)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": (f"Found {len(models_)} usable model(s). Recommended: "
                           f"{recommended or '(none found)'}. Full list saved below."),
                "sticky": True,
            },
        }

    def action_start_ai_assisted_learning(self):
        """Runs the Gemini-verified learning pass — see
        face.identity.run_ai_assisted_learn_scan for the full mechanics (it targets the
        BORDERLINE score range that plain auto-learn intentionally skips, since that's
        exactly where a second opinion is useful)."""
        self.ensure_one()
        if not (self.gemini_api_key or self.env["ir.config_parameter"].sudo().get_param(
                "face_attendance.gemini_api_key")):
            raise UserError("Set a Gemini API Key first (from aistudio.google.com/apikey).")
        result = self.env["face.identity"].run_ai_assisted_learn_scan()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success" if not result.get("errors") else "warning",
                "message": (f"AI-assisted learning: checked {result['scanned']} borderline "
                           f"sighting(s) with Gemini — {result['confirmed']} confirmed same "
                           f"person (added as training photos), {result['rejected']} "
                           f"rejected, {result['errors']} error(s)."),
                "sticky": True,
            },
        }

    # Feature toggles — stored as system parameters. The camera server reads these (via the
    # settings endpoint) and enables the matching pipeline stage. Toggles whose model/deps
    # aren't installed on the server are shown but flagged as "needs server model".
    face_recognition_enabled = fields.Boolean(
        string="Face recognition & attendance",
        config_parameter="face_attendance.recognition_enabled", default=True,
    )
    person_detection_enabled = fields.Boolean(
        string="Person detection (boxes)",
        config_parameter="face_attendance.person_detection", default=False,
    )
    object_detection_enabled = fields.Boolean(
        string="Object detection (vehicles / animals / etc.)",
        config_parameter="face_attendance.object_detection", default=False,
    )
    plate_recognition_enabled = fields.Boolean(
        string="Vehicle number-plate (ANPR)",
        config_parameter="face_attendance.plate_recognition", default=False,
        help="Reads plates inside detected vehicle boxes (OpenCV cascade + Tesseract OCR) and "
             "logs them under Operations → Plate Events. Needs object detection ON (for "
             "vehicle boxes) and 'apt install tesseract-ocr' + 'pip install pytesseract' on "
             "the server, then recognition.plate_recognition: true in its config.yaml.",
    )
    fight_detection_enabled = fields.Boolean(
        string="Fight / violence detection",
        config_parameter="face_attendance.fight_detection", default=False,
    )
    gpu_vendor = fields.Selection(
        [
            ("hybrid", "Hybrid (benchmark, use whichever is actually faster) — recommended"),
            ("auto", "Auto-detect (use GPU if present, no speed check)"),
            ("none", "CPU only"),
            ("nvidia", "NVIDIA (CUDA)"),
            ("intel", "Intel (integrated or Arc — OpenVINO)"),
            ("amd", "AMD (Ryzen iGPU or discrete — ROCm)"),
        ],
        string="GPU vendor",
        config_parameter="face_attendance.gpu_vendor", default="hybrid",
        help="One execution mode runs recognition at a time — these are mutually exclusive, "
             "not combinable. 'Hybrid' is the recommended default: at startup the server "
             "times a real inference pass on CPU and on the detected GPU and keeps whichever "
             "is actually faster on THIS machine (small face models don't always win on a "
             "GPU — see the benchmark result in the Optimization summary below). 'Auto-detect' "
             "instead just prefers a GPU if one is present and its provider is installed, with "
             "no speed check. 'CPU only' always disables GPU use. The CPU execution provider "
             "itself can never be fully disabled — onnxruntime always keeps it as the "
             "built-in fallback if the chosen GPU provider fails to load, which is a safety "
             "net, not a separate toggle. Each GPU vendor needs its OWN onnxruntime package "
             "installed on the SERVER machine (separate, mutually-exclusive builds): NVIDIA → "
             "onnxruntime-gpu, Intel → onnxruntime-openvino, AMD → onnxruntime-rocm. If the "
             "matching package isn't installed, the server falls back to CPU and logs which "
             "one to install — see the Setup Guide. Note: ROCm's supported-GPU list is narrow "
             "and generally does NOT include Ryzen integrated graphics — an AMD APU-only "
             "machine will likely still end up on CPU even with onnxruntime-rocm installed. "
             "Changing this RESTARTS the server process to load the new provider (needs "
             "systemd Restart=always to come back up on its own).",
    )
    cpu_threads = fields.Selection(
        [("auto", "Auto"), ("multi", "Multi-thread"), ("single", "Single-thread")],
        string="CPU threading",
        config_parameter="face_attendance.cpu_threads", default="auto",
        help="Multi-thread can speed up inference on a machine with few cameras. Single-"
             "thread is the better choice once you have enough cameras running in parallel "
             "that per-inference multi-threading would just have them compete for the same "
             "cores instead of helping. Changing this RESTARTS the server process (thread "
             "count is fixed when the model loads).",
    )
    perf_preset = fields.Selection(
        [("eco", "Eco — lowest CPU"), ("balanced", "Balanced"), ("accurate", "Accurate")],
        string="Performance preset",
        config_parameter="face_attendance.perf_preset", default="balanced",
        help="Eco/Accurate apply live (detection frame-rate & frame-skip). The face-detector "
             "resolution part of the preset needs a Restart to fully take effect.",
    )
    object_classes = fields.Char(
        string="Object classes to detect",
        config_parameter="face_attendance.object_classes",
        default="person,bicycle,car,motorcycle,bus,truck,cat,dog",
        help="Comma-separated COCO class names for the object detector.",
    )

    # ---- event video recording ----
    event_recording_enabled = fields.Boolean(
        string="Record event video clips",
        config_parameter="face_attendance.recording_enabled", default=True,
        help="Record a short video clip around each event (attendance, unknown face, motion). "
             "The clip is attached to the record's chatter.",
    )
    motion_recording_enabled = fields.Boolean(
        string="Also record on motion",
        config_parameter="face_attendance.motion_recording", default=True,
        help="Record a clip whenever motion starts, not only on recognised events.",
    )
    event_recording_seconds = fields.Integer(
        string="Clip length (seconds)",
        config_parameter="face_attendance.recording_seconds", default=10,
        help="Length of each event clip. Includes a few seconds of pre-roll from before "
             "the trigger. Max 120s (1–2 minutes).",
    )

    # ---- background auto-learn ----
    auto_learn_enabled = fields.Boolean(
        string="Auto-learn from confident matches",
        config_parameter="face_attendance.auto_learn_enabled", default=True,
        help="ON by default. When someone already enrolled is matched with HIGH confidence, "
             "that sighting is automatically added as a new reference photo for them — this "
             "is what keeps matching working as a person's face changes slightly (angle, "
             "lighting, glasses, etc.) without anyone needing to manually resolve an Unknown. "
             "Runs alongside, not instead of, learning via Unknown Visitor → Resolve.",
    )

    # ---- AI-assisted learning (Gemini vision, second opinion on borderline matches) ----
    gemini_api_key = fields.Char(
        string="Gemini API Key",
        config_parameter="face_attendance.gemini_api_key",
        help="From Google AI Studio (aistudio.google.com/apikey). Used ONLY for the AI-"
             "assisted learning feature below — sends a face photo pair to Gemini's vision "
             "model to double-check a borderline match before it's added as a training "
             "photo. Never sent anywhere else, never logged in plaintext.",
    )
    gemini_model = fields.Char(
        string="Gemini Model",
        config_parameter="face_attendance.gemini_model", default="models/gemini-2.0-flash",
        help="Which Gemini model answers the same-person check. Click 'Fetch Available "
             "Models' to pull the current list from your account and auto-pick a "
             "recommended one (a fast multimodal 'flash' model — cheapest/quickest choice "
             "that still handles image input well; a 'pro' model is more thorough but "
             "slower/costlier per check).",
    )
    gemini_models_available = fields.Char(
        string="Available Gemini Models", readonly=True,
        config_parameter="face_attendance.gemini_models_available",
        help="Populated by 'Fetch Available Models' — every model your API key can use that "
             "supports image input, so you can see the full field before picking a "
             "different one than the recommendation. (res.config.settings only allows "
             "boolean/integer/float/char/selection/many2one/datetime for config_parameter "
             "fields — Text isn't supported, hence Char despite the multi-line content.)",
    )

    # ---- media storage: link (default) vs upload ----
    media_upload_enabled = fields.Boolean(
        string="Upload event photos & video into Odoo",
        config_parameter="face_attendance.media_upload_enabled", default=False,
        help="OFF by default: event photos/clips stay on the camera server and chatter gets "
             "a download LINK instead — saves Odoo/Odoo.sh filestore space and is lighter on "
             "low-power on-prem installs. Turn this ON to store the files as normal Odoo "
             "attachments instead (needed if end-user browsers can't reach the camera server "
             "directly — the same requirement the live camera view already has).",
    )

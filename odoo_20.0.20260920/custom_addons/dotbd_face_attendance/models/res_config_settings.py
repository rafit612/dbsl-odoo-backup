# -*- coding: utf-8 -*-
import secrets

from odoo import api, fields, models
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    def action_run_auto_learn_scan(self):
        """Full Master Scan: re-scans ALL history across every source this module knows how
        to learn from, in one click:
        1. Free, local, no API calls — face.identity.run_auto_learn_scan: every high-
           confidence recognition event (score-based) and every human-resolved Unknown
           Visitor, uncapped (no per-identity photo limit, no time cutoff).
        2. If a Gemini API Key is configured — the same two AI-assisted passes as "Start
           Learning with AI" (borderline sightings + Unknown Visitor auto-resolution against
           every enrolled person), but UNCAPPED (limit=None) to match "full"/"resolve all" —
           every borderline sighting and every not-yet-reviewed Unknown Visitor in one run,
           not just a small batch. Safe to run uncapped: the sequential model-fallback
           (_gemini_call_with_fallback) stops gracefully once every candidate model is quota-
           exhausted rather than hanging, and both scans commit progress every 10 items so an
           interrupted run doesn't lose everything. Skipped (not an error) if no API key is
           set, since Full Master Scan should still work without AI.
        To run the free local pass automatically on a schedule instead, activate/edit the
        'Face Attendance: auto-learn scan' entry under Settings → Technical → Scheduled
        Actions (off by default; this button always works regardless of that)."""
        self.ensure_one()
        Identity = self.env["face.identity"]
        local = Identity.run_auto_learn_scan()
        message = (f"Full Master Scan — local: scanned {local['scanned']} sighting(s) "
                   f"across all history, added {local['created']} new training photo(s) "
                   f"(uncapped).")

        api_key = self.gemini_api_key or self.env["ir.config_parameter"].sudo().get_str(
            "face_attendance.gemini_api_key", False)
        total_errors = 0
        dead_models: list[str] = []
        if api_key:
            borderline = Identity.run_ai_assisted_learn_scan(limit=None)
            unknown = Identity.run_ai_unknown_resolve_scan(limit=None)
            total_errors = borderline.get("errors", 0) + unknown.get("errors", 0)
            dead_models = sorted(set(borderline.get("dead_models", [])
                                      + unknown.get("dead_models", [])))
            message += (
                f"\nAI-assisted — borderline: checked {borderline['scanned']}, "
                f"{borderline['confirmed']} confirmed. Unknown visitors: checked "
                f"{unknown['scanned']}, {unknown['resolved']} auto-resolved, "
                f"{unknown['no_match']} no match. {total_errors} error(s)."
            )
            if dead_models:
                message += f" Quota exhausted on: {', '.join(dead_models)} (auto-switched model)."
        else:
            message += "\nAI-assisted passes skipped (no Gemini API Key configured)."

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success" if not total_errors else "warning",
                "message": message,
                "sticky": True,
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
        api_key = self.gemini_api_key or self.env["ir.config_parameter"].sudo().get_str(
            "face_attendance.gemini_api_key", False)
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
        self.env["ir.config_parameter"].sudo().set_str(
            "face_attendance.gemini_models_available", listing)
        if recommended:
            self.env["ir.config_parameter"].sudo().set_str(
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
        """Runs two Gemini-verified passes in one click:
        1. face.identity.run_ai_assisted_learn_scan — BORDERLINE recognition events (already
           matched to someone, but at a confidence plain auto-learn intentionally skips).
        2. face.identity.run_ai_unknown_resolve_scan — Unknown Visitors, compared against
           EVERY enrolled employee/contact/resident/guest photo, auto-resolved on a confident
           match (same effect as a human clicking "Resolve", just automatic).
        Both share the same sequential model-fallback: if the configured Gemini model hits
        its rate limit (429), the scan automatically switches to the next candidate model and
        keeps going, one item at a time, until the batch finishes or every model is
        exhausted — see face_identity._gemini_call_with_fallback."""
        self.ensure_one()
        if not (self.gemini_api_key or self.env["ir.config_parameter"].sudo().get_str(
                "face_attendance.gemini_api_key", False)):
            raise UserError("Set a Gemini API Key first (from aistudio.google.com/apikey).")
        Identity = self.env["face.identity"]
        borderline = Identity.run_ai_assisted_learn_scan()
        unknown = Identity.run_ai_unknown_resolve_scan()
        total_errors = borderline.get("errors", 0) + unknown.get("errors", 0)
        dead_models = sorted(set(borderline.get("dead_models", []) + unknown.get("dead_models", [])))
        message = (
            f"AI-assisted learning:\n"
            f"• Borderline sightings: checked {borderline['scanned']}, "
            f"{borderline['confirmed']} confirmed as training photos, "
            f"{borderline['rejected']} rejected.\n"
            f"• Unknown visitors: checked {unknown['scanned']}, "
            f"{unknown['resolved']} auto-resolved (added as training photos), "
            f"{unknown['no_match']} no match found.\n"
            f"{total_errors} error(s)."
        )
        if dead_models:
            message += f" Quota exhausted on: {', '.join(dead_models)} (auto-switched model)."
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success" if not total_errors else "warning",
                "message": message,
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
    interaction_tracking_enabled = fields.Boolean(
        string="Interaction / conversation tracking",
        config_parameter="face_attendance.interaction_tracking_enabled", default=False,
        help="Tracks how long 2+ people spend near each other in camera view (proximity-based "
             "co-presence, not verified conversation — there's no audio). Off by default: this "
             "is workplace-monitoring-adjacent, enable deliberately. Shows a pink box + live "
             "timer around the group in Live View / Camera Wall while active, and logs "
             "sessions under Operations → Interactions (managers only). If the camera angle "
             "can't show faces (shot from behind, steep overhead), it automatically falls "
             "back to counting bodies instead of names — logged as 'Unidentified' sessions.",
    )
    zone_tracking_enabled = fields.Boolean(
        string="Zone (desk/chair) work-time tracking",
        config_parameter="face_attendance.zone_tracking_enabled", default=False,
        help="Track working hours in zones (desks/chairs/areas) drawn on a camera's Live View, "
             "by employee ID — continuously, across whichever camera currently sees them. "
             "Shows an orange box + live elapsed time in Live View while active, and logs "
             "'Not Working' events (left zone / idle / on phone / gossiping, each with a "
             "snapshot) once a non-working streak exceeds the idle threshold below. This is "
             "the most individually-identifying, performance-monitoring-adjacent feature this "
             "module offers — off by default, managers-only access on the Not Working report, "
             "enable deliberately. No sleep detection (not reliably derivable from the "
             "installed models).",
    )
    zone_idle_threshold_s = fields.Integer(
        string="Not-working threshold (seconds)",
        config_parameter="face_attendance.zone_idle_threshold_s", default=60,
        help="How long a non-'working' streak (idle / phone / gossiping / left the zone) must "
             "persist before a 'Not Working' event is logged. Default 60s.",
    )
    unauthorized_access_enabled = fields.Boolean(
        string="Restricted zone enforcement",
        config_parameter="face_attendance.unauthorized_access_enabled", default=False,
        help="Enforce Restricted-zone allow-lists and time restrictions (see Zones). Anyone "
             "detected in a Restricted zone who isn't on its allow-list, or in ANY "
             "time-restricted zone outside its allowed hours, is logged under Operations → "
             "Unauthorized Access (managers only) and raises an alarm (see below). Off by "
             "default — needs zone_tracking_enabled ON as well, since enforcement rides the "
             "same zone-detection pipeline.",
    )
    alarm_sound_enabled = fields.Boolean(
        string="Play alarm sound on unauthorized access",
        config_parameter="face_attendance.alarm_sound_enabled", default=False,
        help="Camera Wall / Dashboard already show a banner for every new Unauthorized "
             "Access event (for any logged-in viewer with a page open) — this separately "
             "gates whether a sound also plays, since that's the part people most often "
             "want muted (e.g. in an open office). Software-only: no physical siren/relay.",
    )
    break_tracking_enabled = fields.Boolean(
        string="Lunch/break tracking",
        config_parameter="face_attendance.break_tracking_enabled", default=False,
        help="Flags an employee who leaves camera view during the configured break window "
             "and doesn't return by the expected time (Operations → Missed Breaks). Built on "
             "face.presence — Odoo's own hr_attendance has no dedicated break concept.",
    )
    break_start = fields.Float(
        string="Break window start", config_parameter="face_attendance.break_start", default=13.0,
        help="24h float, e.g. 13.0 = 1:00pm.",
    )
    break_end = fields.Float(
        string="Break window end", config_parameter="face_attendance.break_end", default=13.5,
        help="24h float, e.g. 13.5 = 1:30pm.",
    )
    break_grace_minutes = fields.Integer(
        string="Break grace period (minutes)",
        config_parameter="face_attendance.break_grace_minutes", default=15,
        help="Extra minutes after the break window ends before someone still out is flagged "
             "'missing' rather than just 'on break'.",
    )
    enhanced_reanalysis_enabled = fields.Boolean(
        string="Enhanced re-analysis for unclear faces",
        config_parameter="face_attendance.enhanced_reanalysis_enabled", default=False,
        help="When a face scores close to (but just below) the recognition threshold, apply "
             "a contrast/sharpness enhancement (OpenCV CLAHE + unsharp mask, no new ML model) "
             "and try matching again before giving up and logging it as unknown. Off by "
             "default — a small extra cost paid only on already-borderline faces.",
    )
    appearance_bridge_enabled = fields.Boolean(
        string="Appearance bridge for unclear faces",
        config_parameter="face_attendance.appearance_bridge_enabled", default=False,
        help="When someone's face was just confidently recognized, remember a rough clothing-"
             "color + height signature for them. If their face then briefly fails to match "
             "(turned away, bad angle) the live label shows 'Name (unconfirmed)' instead of a "
             "fresh 'Visitor #N', using that signature as a soft secondary hint — NEVER used "
             "for attendance, zone tracking, or restricted-zone enforcement, which always "
             "require a real face match. Off by default; two people in similar clothing can "
             "occasionally confuse it, so this only smooths the live label, nothing else.",
    )
    appearance_bridge_ttl_hours = fields.Float(
        string="Appearance signature valid for (hours)",
        config_parameter="face_attendance.appearance_bridge_ttl_hours", default=18.0,
        help="How long a confirmed clothing/height signature stays usable before it's "
             "discarded — keep this well under a day or two since people change clothes.",
    )
    person_reid_enabled = fields.Boolean(
        string="Person re-identification (whole-body, beta)",
        config_parameter="face_attendance.person_reid_enabled", default=False,
        help="Uses a real neural network to recognize someone by their whole-body "
             "appearance — works across DIFFERENT cameras and even when their face isn't "
             "visible at all (turned away, mask, sunglasses). Heavier than the appearance "
             "bridge above (needs 'Detect people/objects' enabled first, and costs extra "
             "processing per person in frame — turn this off on lower-powered hardware "
             "with no GPU). Still never used for attendance, zone tracking, or restricted-"
             "zone decisions — those always require a real face match; this only shows a "
             "soft '(unconfirmed)' label on the live view.",
    )
    person_reid_quality = fields.Selection(
        [("fast", "Fast (lighter, recommended for CPU-only)"),
         ("accurate", "Accurate (heavier, best with a GPU)")],
        string="Person re-identification quality",
        config_parameter="face_attendance.person_reid_quality", default="fast",
        help="'Fast' costs less per person in frame — pick this if you don't have a GPU "
             "or are running many cameras. 'Accurate' is a larger model with better "
             "matching, at a higher processing cost per person.",
    )
    unknown_dedup_enabled = fields.Boolean(
        string="Automatic unknown-visitor de-duplication",
        config_parameter="face_attendance.unknown_dedup_enabled", default=True,
        help="Uses the same face-recognition AI to notice when the 'unknown visitor' count "
             "includes the same repeat stranger seen more than once (walked past a different "
             "camera, or came back after a few minutes), and folds those duplicate sightings "
             "together so the reported count reflects distinct people, not distinct sightings. "
             "Also re-checks each unknown sighting against the current list of enrolled "
             "people, in case someone was enrolled shortly after being logged as unknown. On "
             "by default — unlike other AI options, this only ever makes an existing count "
             "more accurate, it never adds new tracking of anyone.",
    )
    unknown_dedup_interval_minutes = fields.Integer(
        string="Unknown-visitor re-scan every (minutes)",
        config_parameter="face_attendance.unknown_dedup_interval_minutes", default=5,
        help="How often the AI re-checks recent unknown-visitor sightings for duplicates "
             "and gallery matches.",
    )
    exit_timeout_minutes = fields.Integer(
        string="Auto check-out after (minutes)",
        config_parameter="face_attendance.exit_timeout_minutes", default=30,
        help="How long an identity can go unseen on EVERY camera before being auto-checked-"
             "out (presence_timeout decision mode). Was hardcoded low (10 min) — in a "
             "multi-camera office this fires falsely whenever someone spends a few minutes "
             "in a hallway/blind-spot/meeting room with no camera coverage, producing a "
             "check-out immediately followed by a check-in a few minutes later. Set this "
             "comfortably above your worst normal gap between camera sightings.",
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

    # ---- public kiosk link (Camera Wall, no Odoo login required) ----
    kiosk_enabled = fields.Boolean(
        string="Enable public kiosk link",
        config_parameter="face_attendance.kiosk_enabled", default=False,
        help="OFF by default. When ON, the secret link below opens a read-only Camera Wall "
             "(live feeds + recent detections, including names of recognized people) to "
             "anyone who has it — no Odoo login needed. Meant for sharing to a lobby/kiosk "
             "display. Turn OFF (or Regenerate) any time to instantly kill a shared link. "
             "Remember to Save for this toggle to take effect.",
    )
    kiosk_token = fields.Char(
        string="Kiosk Token", config_parameter="face_attendance.kiosk_token",
        default=lambda self: self._default_kiosk_token(), readonly=True,
    )
    kiosk_url = fields.Char(string="Kiosk Link", compute="_compute_kiosk_url")

    def _default_kiosk_token(self):
        """Generated + persisted immediately (bypassing the usual config_parameter/Save
        dance) so the link shown is valid right away, not only after the whole form is
        saved — same reasoning as face.server.api_key being generated eagerly."""
        icp = self.env["ir.config_parameter"].sudo()
        token = icp.get_str("face_attendance.kiosk_token", False)
        if not token:
            token = secrets.token_urlsafe(24)
            icp.set_str("face_attendance.kiosk_token", token)
        return token

    @api.depends("kiosk_token")
    def _compute_kiosk_url(self):
        base = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
        for rec in self:
            rec.kiosk_url = (f"{base.rstrip('/')}/face_attendance/kiosk/{rec.kiosk_token}"
                              if rec.kiosk_token else "")

    def action_regenerate_kiosk_token(self):
        """Instantly invalidates any previously shared link (writes straight to
        ir.config_parameter, not just this transient record, so it takes effect immediately
        without needing Save — the same "revoke a leaked link NOW" reasoning as
        face.server.action_regenerate_api_key)."""
        self.env["ir.config_parameter"].sudo().set_str(
            "face_attendance.kiosk_token", secrets.token_urlsafe(24))
        return {"type": "ir.actions.client", "tag": "reload"}

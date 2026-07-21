# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    def action_run_auto_learn_scan(self):
        """Manual bulk pass: re-scans EXISTING recognition history for high-confidence
        sightings and pulls them into the gallery — see face.identity.run_auto_learn_scan.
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
                "message": (f"Scanned {result['scanned']} sighting(s), added "
                           f"{result['created']} new training photo(s)."),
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
    use_gpu = fields.Boolean(
        string="Use GPU (if available)",
        config_parameter="face_attendance.use_gpu", default=False,
        help="Only has an effect if the server machine actually has an NVIDIA GPU with "
             "onnxruntime-gpu installed. This changes which ONNX execution provider loads, "
             "which is baked in at startup — click Restart on the Server record (or restart "
             "the process) after changing this for it to take effect.",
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

# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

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
    )
    fight_detection_enabled = fields.Boolean(
        string="Fight / violence detection",
        config_parameter="face_attendance.fight_detection", default=False,
    )
    use_gpu = fields.Boolean(
        string="Use GPU (if available)",
        config_parameter="face_attendance.use_gpu", default=False,
    )
    perf_preset = fields.Selection(
        [("eco", "Eco — lowest CPU"), ("balanced", "Balanced"), ("accurate", "Accurate")],
        string="Performance preset",
        config_parameter="face_attendance.perf_preset", default="balanced",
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

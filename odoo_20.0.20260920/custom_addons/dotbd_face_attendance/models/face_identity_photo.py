# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FaceIdentityPhoto(models.Model):
    """Additional reference photos for an identity, beyond the one primary `image`. The
    gallery on the server embeds ALL of these (primary + every row here) and matches a face
    against whichever is closest — a standard "multi-template" gallery. Rows are added
    automatically whenever an Unknown Visitor is resolved to this identity (see
    face.unknown.visitor.action_resolve), so the match set keeps growing/improving from real
    field captures instead of staying pinned to one posed enrollment photo."""
    _name = "face.identity.photo"
    _description = "Face Identity Reference Photo"
    _order = "create_date desc"

    identity_id = fields.Many2one("face.identity", required=True, ondelete="cascade")
    image = fields.Image(string="Photo", max_width=1024, max_height=1024, required=True)
    source = fields.Selection(
        [
            ("manual", "Manually added"),
            ("resolved_unknown", "Learned from a resolved Unknown Visitor"),
            ("auto_learned", "Auto-learned (high-confidence match)"),
            ("ai_verified", "AI-verified (Gemini, borderline match)"),
        ],
        default="manual", required=True,
    )
    unknown_visitor_id = fields.Many2one(
        "face.unknown.visitor", string="Source Sighting", ondelete="set null",
        help="The unknown-visitor record this photo was learned from, if any.",
    )
    angle = fields.Selection(
        [("center", "Center"), ("left", "Left"), ("right", "Right"),
         ("up", "Upper"), ("down", "Lower"), ("other", "Other")],
        default="other",
        help="Which pose this reference photo captures — set when manually adding a "
             "multi-angle enrollment set (center/left/right/up/down) for better matching "
             "accuracy across camera angles. Auto-learned/resolved photos are always 'other' "
             "since the pose wasn't deliberately posed.",
    )
    match_score = fields.Float(
        string="Match Score", digits=(4, 3),
        help="For auto-learned photos: the confidence score of the sighting that triggered it.",
    )
    event_uid = fields.Char(string="Event UID", index=True, copy=False)

    _event_uid_uniq = models.Constraint(
        "unique(event_uid)", "Identity photo UID must be unique."
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.identity_id._notify_gallery()
        return records

    def unlink(self):
        identities = self.identity_id
        res = super().unlink()
        identities._notify_gallery()
        return res

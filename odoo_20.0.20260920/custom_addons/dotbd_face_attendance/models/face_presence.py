# -*- coding: utf-8 -*-
from odoo import fields, models


class FacePresence(models.Model):
    _name = "face.presence"
    _description = "Face Presence State"
    _order = "last_seen desc"

    identity_id = fields.Many2one("face.identity", string="Identity", required=True, ondelete="cascade")
    state = fields.Selection(
        [("inside", "Inside"), ("outside", "Outside")], default="outside", required=True,
    )
    last_seen = fields.Datetime(index=True)
    last_camera_id = fields.Many2one("face.camera", string="Last Camera", ondelete="set null")
    last_distance_ratio = fields.Float(
        help="Face bbox height / frame height at the last sighting — a rough monocular "
             "distance proxy, used only to place the floor-map live dot along that camera's "
             "drawn coverage cone instead of always at the camera icon.",
    )

    _identity_uniq = models.Constraint(
        "unique(identity_id)", "One presence row per identity."
    )

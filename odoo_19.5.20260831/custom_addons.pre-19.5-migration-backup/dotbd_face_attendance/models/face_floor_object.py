# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class FaceFloorObject(models.Model):
    """One placed item on a face.floor — a wall segment, a piece of furniture, or a camera
    icon. Position/size mirror Odoo's own restaurant.table (position_x/y top-left corner,
    width/height, px) — see face_floor.py's docstring for why that precedent was chosen.

    `rotation` has NO Odoo precedent (restaurant tables never rotate) — added here for two
    reasons: furniture orientation, and — the actual reason this model exists — a camera
    icon's rotation is its real-world facing direction, drawn as a small direction indicator
    so a floor-map viewer can tell at a glance which way each camera points.
    """
    _name = "face.floor.object"
    _description = "Face Attendance Floor Map Object (wall/furniture/camera)"
    _order = "floor_id, sequence, id"

    floor_id = fields.Many2one("face.floor", required=True, ondelete="cascade", index=True)
    kind = fields.Selection(
        [("wall", "Wall"), ("glass_wall", "Glass Wall"), ("table", "Table"),
         ("chair", "Chair"), ("camera", "Camera"), ("door", "Door"), ("lift", "Lift"),
         ("walkway", "Walkway"), ("other", "Other")],
        required=True, default="table",
    )
    name = fields.Char()
    camera_id = fields.Many2one(
        "face.camera", ondelete="set null",
        help="Set only for kind=Camera — links this icon to the real camera record so its "
             "live feed, channel number, and cam_key are reachable from the floor map.",
    )
    position_x = fields.Float(required=True, default=50.0, help="Top-left corner, px.")
    position_y = fields.Float(required=True, default=50.0, help="Top-left corner, px.")
    width = fields.Float(required=True, default=60.0)
    height = fields.Float(required=True, default=60.0)
    rotation = fields.Float(
        default=0.0, help="Degrees, 0-360. Furniture orientation, or a camera's real-world "
                           "facing direction (drawn as a small direction indicator).",
    )
    shape = fields.Selection([("rect", "Rectangle"), ("round", "Round")], default="rect")
    color = fields.Char(default="#6b7280", help="CSS color for the floor-map icon.")
    sequence = fields.Integer(
        default=10,
        help="Placement order — used as the displayed camera number badge for standalone/"
             "mesh IP cameras with no shared NVR channel order (NVR-fed cameras already have "
             "a real channel number on face.camera and use that instead).",
    )
    active = fields.Boolean(default=True)
    zone_id = fields.Many2one(
        "face.zone", string="Tracking Zone", ondelete="set null",
        help="Link this icon to the real per-camera zone (drawn in that camera's Live View, "
             "or from this floor map's own Draw Zone tool) that actually tracks who's there. "
             "Purely a convenience link — this floor.object stays a visual marker either way "
             "— but once set, presence dots on the read-only floor map use THIS object's "
             "exact position instead of just the camera's icon, so floor-map tracking reads "
             "as accurate down to the desk/chair, not just 'somewhere on that camera'.",
    )
    coverage_points = fields.Text(
        help="Camera objects only (optional): JSON list of [x,y] vertices (3+) in floor-map "
             "pixel space, drawn point-by-point with the same click-to-add-point tool the "
             "zone canvas uses — a rough field-of-view cone, for visual reference only. Not "
             "auto-recomputed when the camera icon is rotated; redraw it if you move/rotate "
             "the camera. Independent of face.zone (camera-frame coordinates) — this lives "
             "entirely in the floor map's own top-down coordinate space.",
    )

    def _get_coverage_points(self):
        self.ensure_one()
        try:
            pts = json.loads(self.coverage_points or "[]")
        except (TypeError, ValueError):
            return []
        if not isinstance(pts, list):
            return []
        try:
            return [[float(p[0]), float(p[1])] for p in pts]
        except (TypeError, ValueError, IndexError):
            return []

    @api.constrains("kind", "camera_id")
    def _check_camera_kind(self):
        for rec in self:
            if rec.kind == "camera" and not rec.camera_id:
                raise ValidationError("A Camera object must be linked to a real camera.")
            if rec.kind != "camera" and rec.camera_id:
                raise ValidationError("Only Camera objects may be linked to a camera.")

    def to_sync_dict(self):
        self.ensure_one()
        return {
            "id": self.id, "kind": self.kind, "name": self.name or "",
            "camera_id": self.camera_id.id or None,
            "x": self.position_x, "y": self.position_y,
            "width": self.width, "height": self.height,
            "rotation": self.rotation, "shape": self.shape, "color": self.color,
            "sequence": self.sequence,
            "coverage_points": self._get_coverage_points(),
            "zone_id": self.zone_id.id or None,
        }

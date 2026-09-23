# -*- coding: utf-8 -*-
import json

import requests

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .face_identity import _gemini_call_with_fallback, _gemini_model_priority


def _gemini_enhance_floor_shape(api_key: str, model: str, rough_points: list, context_objects: list) -> dict:
    """Text-only Gemini call (no image — a floor map is an abstract top-down schematic, not
    a camera photo) to clean up a hand-drawn zone polygon: straighten near-straight edges,
    snap corners closer to right angles where that's clearly the intent, and nudge points to
    align with nearby walls/furniture already placed on the floor map. Returns the SAME kind
    of point list the caller sent in, same coordinate space — Gemini only reasons about the
    numbers, no vision involved (see face.zone.action_ai_enhance_floor_shape)."""
    from .face_identity import _GEMINI_BASE
    prompt = (
        "You are cleaning up a hand-drawn zone boundary on a 2D top-down floor-map "
        "schematic (pixel coordinates, x right, y down). The user drew this rough polygon "
        "by clicking points with a mouse — it is likely meant to be a simple room/desk/area "
        "boundary but is wobbly and imprecise. Return a cleaned-up version of the SAME "
        "polygon: straighten nearly-straight edges, snap corners closer to right angles "
        "where that's clearly the intent, and nudge points to align with nearby walls/"
        "furniture if given — WITHOUT changing the overall shape, size, or position "
        "significantly; it must still cover essentially the same area. Return between 3 and "
        "12 points, in the same order (do not reorder or reverse the polygon)."
        f" Rough polygon points: {json.dumps(rough_points)}."
    )
    if context_objects:
        prompt += (" Nearby objects already on this floor map, for alignment reference "
                    f"only: {json.dumps(context_objects)}.")
    url = f"{_GEMINI_BASE}/models/{model.removeprefix('models/')}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "response_mime_type": "application/json",
            "response_schema": {
                "type": "OBJECT",
                "properties": {
                    "points": {
                        "type": "ARRAY",
                        "items": {"type": "ARRAY", "items": {"type": "NUMBER"}, "description": "[x, y]"},
                    },
                },
                "required": ["points"],
            },
        },
    }
    resp = requests.post(url, params={"key": api_key}, json=body, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


class FaceZone(models.Model):
    """A freeform polygon drawn on a camera's Live View page (desk/chair/work area), in REAL
    camera-frame pixel space — not the viewer's displayed size, which varies with window/
    browser (see views/camera_live_templates.xml's zone-drawing canvas, which converts
    through img.naturalWidth/Height before saving here). Not restricted to a rectangle: an
    L-shaped desk nook, an irregular seating area, or "everything except that doorway" are all
    valid — the canvas tool is click-to-add-point, closed by clicking near the first point.

    Optionally assigned to an identity (the desk's owner) — an unassigned zone accepts any
    recognized identity (a general work area, not a specific person's desk). Synced down to
    the camera server the same way face.camera.line_config already is (see to_sync_dict()),
    piggybacking on the existing round-trip channel — no new plumbing.
    """
    _name = "face.zone"
    _description = "Face Attendance Zone (desk/chair/work area)"
    _order = "camera_id, name"

    name = fields.Char(required=True)
    camera_id = fields.Many2one("face.camera", string="Camera", required=True, ondelete="cascade")
    identity_id = fields.Many2one(
        "face.identity", string="Assigned To", ondelete="set null",
        help="Leave empty for a general area zone that accepts any recognized identity. Set "
             "to make this zone a specific person's desk/chair — only their recognized face "
             "counts as occupying it.",
    )
    kind = fields.Selection(
        [("desk", "Desk"), ("chair", "Chair"), ("area", "Area"),
         ("furniture", "Furniture (visual only)"),
         ("restricted", "Restricted (allow-list only)"), ("visitor", "Visitor Zone")],
        default="desk", required=True,
        help="'Furniture (visual only)' shapes (drawn or AI-detected in Live View's "
             "Furniture mode) are never sent to the server's work-time zone tracker — see "
             "face.camera.to_sync_dict()'s zones query, which excludes this kind. "
             "'Restricted' zones use identity_ids as an allow-list — anyone else recognized "
             "there raises a face.unauthorized.access event. 'Visitor Zone' is the same "
             "mechanism used the other way round (a labeling/reporting convenience).",
    )
    identity_ids = fields.Many2many(
        "face.identity", string="Allowed Identities",
        help="Restricted/Visitor zones only — who IS allowed here. Anyone else recognized in "
             "this zone raises an unauthorized-access event. Leave empty on a Restricted zone "
             "to mean 'nobody is allowed' (e.g. an off-hours-only area with no allow-list).",
    )
    time_restricted = fields.Boolean(
        help="When set, this zone is restricted only during restricted_from-restricted_to "
             "each day (e.g. 20:00-06:00) — usable on ANY zone kind, independent of the "
             "allow-list, for a simple 'after hours' rule with no per-person list.",
    )
    restricted_from = fields.Float(
        string="Restricted From", default=20.0,
        help="24h float, e.g. 20.5 = 20:30.",
    )
    restricted_to = fields.Float(
        string="Restricted To", default=6.0,
        help="24h float. May be less than restricted_from — that means the window wraps "
             "past midnight (e.g. 20:00 to 06:00).",
    )
    active = fields.Boolean(default=True)
    points = fields.Text(
        required=True,
        help="JSON list of [x, y] vertices (3+) in real camera-frame pixel space, e.g. "
             '[[120,80],[300,80],[340,220],[100,240]]. A freeform polygon drawn point-by-point '
             "directly on the camera's Live View page (Draw Zone tool) — not meant to be "
             "hand-edited here.",
    )
    floor_id = fields.Many2one(
        "face.floor", string="Floor Map", ondelete="set null",
        help="Optional — lets this zone's rough shape be drawn/viewed on a floor-map "
             "schematic (see floor_points). A zone can exist without ever being placed on a "
             "floor map; this is purely a visualization/assignment convenience.",
    )
    floor_points = fields.Text(
        string="Floor Map Points (JSON)",
        help="[[x,y], ...] polygon in the floor map's OWN pixel space — for schematic "
             "visualization only. Unrelated to the 'points' field above, which is what "
             "actually drives detection in that specific camera's frame.",
    )

    @api.constrains("points")
    def _check_points(self):
        for rec in self:
            if len(rec._get_points()) < 3:
                raise ValidationError("A zone needs at least 3 points to form an area.")

    def _get_points(self):
        self.ensure_one()
        try:
            pts = json.loads(self.points or "[]")
        except (TypeError, ValueError):
            return []
        if not isinstance(pts, list):
            return []
        try:
            return [[int(p[0]), int(p[1])] for p in pts]
        except (TypeError, ValueError, IndexError):
            return []

    def to_sync_dict(self):
        self.ensure_one()
        return {
            "id": self.id,
            "identity_id": self.identity_id.id or None,
            "points": self._get_points(),
            "kind": self.kind,
            "allowed_ids": self.identity_ids.ids,
            "time_restricted": self.time_restricted,
            "restricted_from": self.restricted_from,
            "restricted_to": self.restricted_to,
        }

    def _get_floor_points(self):
        self.ensure_one()
        try:
            pts = json.loads(self.floor_points or "[]")
        except (TypeError, ValueError):
            return []
        if not isinstance(pts, list):
            return []
        try:
            return [[float(p[0]), float(p[1])] for p in pts]
        except (TypeError, ValueError, IndexError):
            return []

    def to_floor_dict(self):
        """The subset of a zone shown on the Floor Map schematic — deliberately NOT the same
        shape as to_sync_dict() (that one is for the recognition server and uses camera-frame
        `points`; this one is for the Odoo-side floor editor/Camera Wall embed and uses
        floor_points)."""
        self.ensure_one()
        return {
            "id": self.id, "name": self.name, "kind": self.kind,
            "camera_id": self.camera_id.id,
            "identity_id": self.identity_id.id or None,
            "allowed_ids": self.identity_ids.ids,
            "time_restricted": self.time_restricted,
            "restricted_from": self.restricted_from,
            "restricted_to": self.restricted_to,
            "floor_points": self._get_floor_points(),
        }

    def action_ai_enhance_floor_shape(self, floor_id, rough_points):
        """Clean up a hand-drawn floor-map zone polygon via Gemini — text-only (no photo:
        the floor map is an abstract schematic, not a camera image), using nearby wall/
        furniture placements on that floor as soft alignment context. Called from the Floor
        Map editor's 'AI Enhance Shape' button, before the shape is saved. See
        _gemini_enhance_floor_shape for the actual prompt/call."""
        params = self.env["ir.config_parameter"].sudo()
        api_key = params.get_str("face_attendance.gemini_api_key", False)
        if not api_key:
            return {"ok": False, "error": "Set a Gemini API Key in Settings first."}
        floor = self.env["face.floor"].browse(int(floor_id))
        if not floor.exists():
            return {"ok": False, "error": "floor not found"}
        objects = self.env["face.floor.object"].sudo().search(
            [("floor_id", "=", floor.id), ("kind", "!=", "camera")])
        context_objects = [{
            "kind": o.kind, "x": o.position_x, "y": o.position_y,
            "width": o.width, "height": o.height, "rotation": o.rotation,
        } for o in objects]

        models_priority = _gemini_model_priority(api_key, params.get_str("face_attendance.gemini_model", False))
        if not models_priority:
            return {"ok": False, "error": "No usable Gemini models found for this API key."}

        dead_models = set()
        try:
            result, used = _gemini_call_with_fallback(
                models_priority, dead_models,
                lambda m: _gemini_enhance_floor_shape(api_key, m, rough_points, context_objects))
        except Exception as exc:  # pragma: no cover - surfaced to the JS toast
            return {"ok": False, "error": str(exc)}
        if result is None:
            return {"ok": False, "error": "All Gemini models exhausted (quota) — try again later."}

        points = result.get("points") or []
        if len(points) < 3:
            return {"ok": False, "error": "AI returned an invalid shape"}
        return {"ok": True, "points": points, "model": used}

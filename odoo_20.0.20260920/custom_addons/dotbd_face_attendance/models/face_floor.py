# -*- coding: utf-8 -*-
import json

import requests

from odoo import fields, models


def _gemini_fix_floor_layout(api_key: str, model: str, objects: list,
                              canvas_width: int, canvas_height: int) -> dict:
    """Text-only Gemini call (no photo — a floor map is an abstract schematic) that
    straightens/aligns a WHOLE floor's layout in one shot: axis-align wall-like objects,
    close up gaps between collinear wall segments, and tidy furniture into an even grid —
    without moving objects to a different part of the map. See
    face.floor.action_ai_fix_layout, which never sends camera-kind objects here (their
    position must stay exactly as placed — they represent real physical cameras)."""
    from .face_identity import _GEMINI_BASE
    prompt = (
        "You are cleaning up an office floor-plan schematic (2D top-down, pixel "
        f"coordinates, x right, y down, canvas size {canvas_width}x{canvas_height}). Below "
        "is a JSON list of placed objects — walls, glass walls, doors, lifts, walkways, "
        "tables, chairs — each with an id, kind, name, position (x,y = top-left corner "
        "before rotation), width, height, and rotation (degrees). The current layout is "
        "messy: walls are inconsistently rotated instead of axis-aligned, furniture isn't "
        "in a tidy grid, and things don't line up with each other. Return a corrected "
        "version of the SAME objects (same ids, same count — do not add or remove any):\n"
        "1) Walls/glass walls/doors/lifts/walkways: snap rotation to the nearest "
        "axis-aligned angle (0, 90, 180, or 270) unless it's clearly meant to be diagonal. "
        "Align collinear/adjacent wall segments so they share the same x or y coordinate "
        "and form clean straight boundaries with no gaps or overlaps — infer the room's "
        "intended rectangular perimeter from the wall pieces given, adjusting width/height "
        "as needed to close gaps.\n"
        "2) Tables and chairs: keep each chair paired with its nearest table (by name/"
        "proximity), but arrange table+chair groups into a tidy, evenly-spaced grid or row, "
        "with consistent spacing between groups, not overlapping walls/doors.\n"
        "3) Preserve each object's role and its rough original area of the floor (this is a "
        "cleanup, not a redesign — don't move things to a totally different part of the "
        "map).\n"
        "4) Keep every object fully within the canvas bounds.\n"
        f"Objects: {json.dumps(objects)}."
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "response_mime_type": "application/json",
            "response_schema": {
                "type": "OBJECT",
                "properties": {
                    "objects": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "id": {"type": "INTEGER"},
                                "x": {"type": "NUMBER"}, "y": {"type": "NUMBER"},
                                "width": {"type": "NUMBER"}, "height": {"type": "NUMBER"},
                                "rotation": {"type": "NUMBER"},
                            },
                            "required": ["id", "x", "y", "width", "height", "rotation"],
                        },
                    },
                },
                "required": ["objects"],
            },
        },
    }
    url = f"{_GEMINI_BASE}/models/{model.removeprefix('models/')}:generateContent"
    resp = requests.post(url, params={"key": api_key}, json=body, timeout=90)
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


class FaceFloor(models.Model):
    """One floor of a floor-map layout (single-floor sites just have one row). A flat list,
    not a nested "building" hierarchy — matches Odoo's own restaurant.floor precedent, which
    is also just a flat, sequence-ordered tab list.

    Holds walls/tables/chairs/cameras as face.floor.object children, drag-and-drop-positioned
    on a plain HTML canvas-sized area (canvas_width/height) via views/face_floor_templates.xml —
    vanilla JS (mousedown/mousemove/mouseup delta math), matching this module's existing
    no-OWL, no-build-tooling convention (see the zone-drawing canvas in camera_live_templates.xml)."""
    _name = "face.floor"
    _description = "Face Attendance Floor Map"
    _order = "sequence, name"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    background_image = fields.Image(
        string="Background (blueprint/photo)", max_width=2048, max_height=2048,
        help="Optional real floor-plan image shown behind the placed objects, for visual reference.",
    )
    canvas_width = fields.Integer(default=1000, required=True, help="Drawable area width, px.")
    canvas_height = fields.Integer(default=700, required=True, help="Drawable area height, px.")
    active = fields.Boolean(default=True)
    object_ids = fields.One2many("face.floor.object", "floor_id", string="Objects")
    object_count = fields.Integer(compute="_compute_object_count")

    def _compute_object_count(self):
        for rec in self:
            rec.object_count = len(rec.object_ids)

    def action_open_editor(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/face_attendance/floor/{self.id}/edit",
            "target": "new",
        }

    def to_sync_dict(self):
        self.ensure_one()
        zones = self.env["face.zone"].search([("floor_id", "=", self.id), ("active", "=", True)])
        return {
            "id": self.id, "name": self.name,
            "canvas_width": self.canvas_width, "canvas_height": self.canvas_height,
            "objects": [o.to_sync_dict() for o in self.object_ids if o.active],
            "zones": [z.to_floor_dict() for z in zones],
        }

    def action_ai_fix_layout(self):
        """One-click AI cleanup for the WHOLE floor layout: straighten misaligned walls
        (snap rotation to axis-aligned angles, align collinear segments), tidy furniture
        into a neat grid, close up gaps — all in one Gemini call (see
        _gemini_fix_floor_layout). Camera-kind objects are deliberately excluded and never
        touched: they represent real physical camera placements, and their coverage cones
        are stored relative to them (see face.floor.object.coverage_points), so leaving them
        alone keeps everything else geometrically consistent."""
        self.ensure_one()
        params = self.env["ir.config_parameter"].sudo()
        api_key = params.get_str("face_attendance.gemini_api_key", False)
        if not api_key:
            return {"ok": False, "error": "Set a Gemini API Key in Settings first."}
        objects = self.object_ids.filtered(lambda o: o.active and o.kind != "camera")
        if not objects:
            return {"ok": False, "error": "Nothing to align on this floor yet."}
        payload = [{
            "id": o.id, "kind": o.kind, "name": o.name or "",
            "x": o.position_x, "y": o.position_y,
            "width": o.width, "height": o.height, "rotation": o.rotation,
        } for o in objects]

        from .face_identity import _gemini_call_with_fallback, _gemini_model_priority
        models_priority = _gemini_model_priority(api_key, params.get_str("face_attendance.gemini_model", False))
        if not models_priority:
            return {"ok": False, "error": "No usable Gemini models found for this API key."}

        dead_models = set()
        try:
            result, used = _gemini_call_with_fallback(
                models_priority, dead_models,
                lambda m: _gemini_fix_floor_layout(
                    api_key, m, payload, self.canvas_width, self.canvas_height))
        except Exception as exc:  # pragma: no cover - surfaced to the JS toast
            return {"ok": False, "error": str(exc)}
        if result is None:
            return {"ok": False, "error": "All Gemini models exhausted (quota) — try again later."}

        by_id = {o.id: o for o in objects}
        updated = 0
        for item in (result.get("objects") or []):
            obj = by_id.get(item.get("id"))
            if not obj:
                continue
            try:
                x = max(0.0, min(float(item["x"]), self.canvas_width))
                y = max(0.0, min(float(item["y"]), self.canvas_height))
                vals = {
                    "position_x": x, "position_y": y,
                    "width": float(item["width"]), "height": float(item["height"]),
                    "rotation": float(item["rotation"]) % 360,
                }
            except (KeyError, TypeError, ValueError):
                continue
            obj.write(vals)
            updated += 1
        return {"ok": True, "updated": updated, "model": used}

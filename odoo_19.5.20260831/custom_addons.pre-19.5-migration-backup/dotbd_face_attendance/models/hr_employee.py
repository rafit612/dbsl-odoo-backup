# -*- coding: utf-8 -*-
from odoo import fields, models


class HrEmployee(models.Model):
    """Adds a "Face Photos" smart button to the employee form — NOT 5 new Image fields
    directly on hr.employee. All face reference photos stay in face.identity.photo (the one
    place the recognition system already reads from); this is just a quick-access door into
    that data so multi-angle enrollment still feels like "a field in the employee panel"."""
    _inherit = "hr.employee"

    face_identity_id = fields.Many2one(
        "face.identity", compute="_compute_face_identity_id",
        help="This employee's face.identity record, if enrolled for face recognition.",
    )
    face_photo_count = fields.Integer(compute="_compute_face_identity_id")

    def _compute_face_identity_id(self):
        Identity = self.env["face.identity"].sudo()
        for emp in self:
            ident = Identity.search([("employee_id", "=", emp.id)], limit=1)
            emp.face_identity_id = ident.id or False
            emp.face_photo_count = len(ident.photo_ids) if ident else 0

    def action_open_face_photos(self):
        self.ensure_one()
        if not self.face_identity_id:
            return {
                "type": "ir.actions.act_window",
                "res_model": "face.identity", "view_mode": "form", "target": "new",
                "context": {"default_kind": "employee", "default_employee_id": self.id},
            }
        return {
            "type": "ir.actions.act_window",
            "name": "Face Reference Photos",
            "res_model": "face.identity.photo",
            "view_mode": "list,form",
            "domain": [("identity_id", "=", self.face_identity_id.id)],
            "context": {"default_identity_id": self.face_identity_id.id},
        }

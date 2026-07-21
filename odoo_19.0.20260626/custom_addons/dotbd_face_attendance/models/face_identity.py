# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class FaceIdentity(models.Model):
    _name = "face.identity"
    _description = "Enrolled Face Identity"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(compute="_compute_name", store=True)
    kind = fields.Selection(
        [
            ("employee", "Employee"),
            ("contact", "Contact"),
            ("resident", "Resident"),
            ("guest", "Guest"),
        ],
        required=True, default="employee", tracking=True,
    )
    employee_id = fields.Many2one("hr.employee", string="Employee", ondelete="cascade")
    partner_id = fields.Many2one("res.partner", string="Contact", ondelete="cascade")

    image = fields.Image(string="Reference Photo", max_width=1024, max_height=1024)
    embedding_version = fields.Integer(
        default=0, readonly=True,
        help="Bumped by the server each time it (re)builds this identity's embedding.",
    )
    active = fields.Boolean(default=True)

    _employee_or_partner = models.Constraint(
        "CHECK (employee_id IS NOT NULL OR partner_id IS NOT NULL)",
        "An identity must link to either an employee or a contact.",
    )

    @api.depends("employee_id", "partner_id", "kind")
    def _compute_name(self):
        for rec in self:
            if rec.employee_id:
                rec.name = rec.employee_id.name
            elif rec.partner_id:
                rec.name = rec.partner_id.name
            else:
                rec.name = "New Identity"

    @api.constrains("kind", "employee_id")
    def _check_employee_kind(self):
        for rec in self:
            if rec.kind == "employee" and not rec.employee_id:
                raise ValidationError("Employee identities must have an employee set.")

    # ---- keep the server gallery in sync when enrollment changes ----
    _GALLERY_FIELDS = {"image", "active", "employee_id", "partner_id"}

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._notify_gallery()
        return records

    def write(self, vals):
        res = super().write(vals)
        if self._GALLERY_FIELDS & set(vals):
            self._notify_gallery()
        return res

    def unlink(self):
        servers = self.env["face.server"].sudo()
        res = super().unlink()
        servers.notify_gallery_changed()   # rebuild drops the deleted identity server-side
        return res

    def _notify_gallery(self):
        self.env["face.server"].sudo().notify_gallery_changed()

    def _resolve_image_source(self):
        """Fall back to the employee/partner photo when no explicit reference is set."""
        self.ensure_one()
        if self.image:
            return self.image
        if self.employee_id:
            return self.employee_id.image_1920
        if self.partner_id:
            return self.partner_id.image_1920
        return False

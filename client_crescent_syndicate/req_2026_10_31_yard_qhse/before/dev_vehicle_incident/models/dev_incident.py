# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields, api
from odoo.exceptions import ValidationError


class Incident(models.Model):
    _name = "dev.incident"
    _description = "Incident Management"
    _order = "incident_date desc"
    _rec_name = "incident_no"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    incident_no = fields.Char(
        string="Incident #",
        readonly=True,
        copy=False,
        default="NEW",
        tracking=True,
        index=True
    )
    vehicle_id = fields.Many2one(
        "fleet.vehicle",
        string="Vehicle",
        required=True,
        tracking=True,
        index=True
    )
    location = fields.Many2one('dev.location',
        string="Location",
        required=True,
        tracking=True
    )
    category_id = fields.Many2one(
        "dev.incident.category",
        string="Incident Category",
        required=True,
        tracking=True
    )

    investigation_by = fields.Many2one(
        "res.users",
        string="Investigation By",
        required=True,
        tracking=True
    )

    reporting_date = fields.Datetime(
        string="Reporting Date / Time",
        required=True,
        tracking=True
    )
    incident_date = fields.Datetime(
        string="Incident Date / Time",
        required=True,
        tracking=True,
        index=True
    )

    segment = fields.Selection(
        [
            ("containerized_movement", "Containerized Movement"),
            ("local_movement", "Local Movement"),
            ("material_movement", "Material Movement"),
            ("na", "N/A"),
            ("rig_movement", "Rig Movement"),
            ("workshop", "Workshop"),
        ],
        string="Segment",
        required=True,
        tracking=True
    )

    type_id = fields.Many2one(
        "dev.incident.type",
        string="Incident Type",
        required=True,
        tracking=True,
    domain="[('category_id', '=', category_id)]"                                                                                                                                                                            

    
    )

    # template_id = fields.Many2one(
    #     "dev.incident.checklist.category",
    #     string="Incident Template",
    #     required=True,
    #     tracking=True,
       
    # )
    template_id = fields.Many2many(
        "dev.incident.checklist.category",
        string="Incident Template",
        required=True,
        tracking=True,
       
    )

    status = fields.Selection(
        [
            ("active", "Active"),
            ("complete", "Complete"),
        ],                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          
        string="Status",
        default="active",
        tracking=True
    )

    detail_investigation = fields.Boolean(
        string="Detail Investigation",
        tracking=True
    )

    incident_description = fields.Text(
        string="Incident Description",
        required=True,
        tracking=True
    )
    immediate_action = fields.Text(
        string="Immediate Action Taken",
        tracking=True
    )

    attachment_ids = fields.Many2many(
        "ir.attachment",
        string="Attachments",
        help="Attach related documents, photos, or files"
    )
    involved_emp_ids = fields.One2many(
        'dev.involved.emp',
        'incident_id',
        string="Involved Employees"
    )
    loss_detail_ids = fields.One2many(
        'dev.loss.detail',
        'incident_id',
        string="Loss Details"
    )
    immediate_cause_ids = fields.One2many(
        'immediate.cause',
        'incident_id',
        string="Immediate Causes"
    )
    recommendation_ids = fields.One2many(
        'dev.recommendation',
        'incident_id',
        string="Recommendations"
    )
    statement_ids = fields.One2many(
        'dev.incident.statement',
        'incident_id',
        string="Incident Statements"
    )
    checklist_ids = fields.One2many(
        'dev.incident.checklist.line',
        'incident_id',
        string="Incident Checklist"
    )
    insurance_claim_ids = fields.One2many(
        'insurance.claim',
        'incident_id',
        string="Insurance Claims"
    )
    insurance_settlement_ids = fields.One2many(
        'insurance.settlement',
        'incident_id',
        string="Insurance Settlements"
    )

    def active_state(self):
        self.status = 'active'
    
    def complete_state(self):
        self.status = 'complete'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("incident_no") or vals["incident_no"] == "New":
                vals["incident_no"] = self.env["ir.sequence"].next_by_code("dev.incident") or "New"
        return super().create(vals_list)


    document_count = fields.Integer(string="Documents Count", compute="_compute_document_count")

    @api.depends('attachment_ids')
    def _compute_document_count(self):
        for rec in self:
            rec.document_count = len(rec.attachment_ids)

    def action_view_documents(self):
        for rec in self:
            attachments = rec.attachment_ids
            if attachments:
                return {
                    'name': 'Documents',
                    'type': 'ir.actions.act_window',
                    'res_model': 'ir.attachment',
                    'domain': [('id', 'in', attachments.ids)],
                    'views': [
                        (self.env.ref('mail.view_document_file_kanban').id, 'kanban'),
                        (self.env.ref('base.view_attachment_form').id, 'form')
                    ],
                    'context': dict(self.env.context),
                }
            return {'type': 'ir.actions.act_window_close'}

    def action_load_checklist(self):
        for rec in self:
            if not rec.template_id:
                raise ValidationError(_("Please select a Template first."))

            # Clear existing checklist lines
            rec.checklist_ids = [(5, 0, 0)]

            new_lines = []
            # Use the checklist lines from the selected template (category) only
            for tmpl_line in rec.template_id.checklist_ids:
                new_lines.append((0, 0, {
                    # map fields from template line to incident checklist line
                    'category_id': tmpl_line.category_id.id or rec.template_id.id,
                    'incident_id': rec.id,
                    'question': tmpl_line.question,
                    'required': tmpl_line.required,
                    'code': tmpl_line.code,
                    'value': tmpl_line.value,
                    'remarks': tmpl_line.remarks,
                }))

            # assign new lines
            rec.checklist_ids = new_lines

class IncidentCategory(models.Model):
    _name = "dev.incident.category"
    _description = "Incident Category"

    name = fields.Char(string="Category", required=True)
    description = fields.Text(string="Description")
    type_ids = fields.One2many("dev.incident.type", "category_id", string="Incident Types")

class IncidentType(models.Model):
    _name = "dev.incident.type"
    _description = "Incident Type"

    name = fields.Char(string="Incident Type", required=True)
    category_id = fields.Many2one("dev.incident.category", string="Category", required=True)
    checklist_ids = fields.One2many("dev.incident.checklist", "type_id", string="Checklist Templates")

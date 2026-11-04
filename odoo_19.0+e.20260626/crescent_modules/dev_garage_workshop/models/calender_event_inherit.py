# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields, api, Command

class CalendarMeeting(models.Model):
    _inherit = 'calendar.event'

    category = fields.Selection([
        ('analysis', 'Analysis & Investigations'),
        ('communication', 'Communication'),
        ('leadership', 'Leadership & Administration'),
        ('meeting', 'Meeting'),
        ('review', 'Review & Issue of Procedures'),
    ], string="Category",tracking=True)
    location_id = fields.Many2one("dev.location", string='Location ID')
    agenda = fields.Text(string="Agenda")
    department_id = fields.Many2one('dev.department', 'Meeting Department')
    minutes_of_meeting = fields.Text(string="Minutes of Meeting")
    status = fields.Selection([
        ('done', 'Done'),
        ('due', 'Due')
    ], string="Status", default="done",tracking=True)
    action_item_ids = fields.One2many(
        'calendar.event.action.item',
        'event_id',
        string="Action Items"
    )
    external_participant_ids = fields.One2many(
        'calendar.event.external.participant',
        'event_id',
        string="External Participants"
    )
    attachment_ids = fields.One2many(
        'ir.attachment', 'res_id',
        domain="[('res_model', '=', 'calendar.event'), ('type', '=', 'binary')]",
        string="Event Attachments"
    )
    critical_point_ids = fields.One2many(
        'meeting.critical.point',
        'event_id',
        string='Meeting Critical Points',
        
    )
    

    employee_ids = fields.Many2many('hr.employee', string="Staffs")
    employee_code = fields.Char(string="Employee Code")

    def _sync_staff_attendees(self, previous=None):
        """Staff selected on a meeting are its attendees, so they appear on the
        meeting email and receive it. ``previous`` maps event id -> staff before
        the change; staff taken off the meeting are removed as attendees."""
        for event in self:
            removed = (previous or {}).get(event.id, self.env['hr.employee']) - event.employee_ids
            commands = [Command.link(p.id) for p in event.employee_ids.sudo().work_contact_id - event.partner_ids]
            commands += [Command.unlink(p.id) for p in removed.sudo().work_contact_id & event.partner_ids
                         if p != event.partner_id]
            if commands:
                event.write({'partner_ids': commands})

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        events._sync_staff_attendees()
        return events

    def write(self, vals):
        previous = {event.id: event.employee_ids for event in self} if 'employee_ids' in vals else None
        res = super().write(vals)
        if previous is not None:
            self._sync_staff_attendees(previous)
        return res

    @api.onchange('employee_ids')
    def _onchange_employee_ids(self):
        for record in self:
            if record.employee_ids:
                record.employee_code = ",".join(
                    emp.barcode for emp in record.employee_ids if emp.barcode
                )
            else:
                record.employee_code = False


class CalendarEventActionItem(models.Model):
    _name = 'calendar.event.action.item'
    _description = 'Calendar Event Action Item'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    event_id = fields.Many2one('calendar.event', string="Meeting", ondelete="cascade")
    name = fields.Char(string="Action Item",tracking=True)
    sequence_no = fields.Char(string="Sequence", readonly=True, copy=False, default='New', tracking=True)
    assign_to = fields.Many2one('res.users', string="Assign To",tracking=True)
    remarks = fields.Html(string="Remarks",tracking=True)
    followup_by = fields.Many2one('res.users', string="Followup By",tracking=True)
    target_date = fields.Date(string="Target Date",tracking=True)
    close_date = fields.Date(string="Close Date",tracking=True)
    action_analysis_date = fields.Date(string="Action Analysis Date",tracking=True)
    status = fields.Selection([
        ('in_progress', 'In Process'),
        ('completed', 'Completed'),
        ('pending', 'Pending'),
    ], string="Status", default="in_progress",tracking=True)

    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         if vals.get('sequence_no', 'New') == 'New':
    #             vals['sequence_no'] = self.env['ir.sequence'].next_by_code('calendar.event.action.item') or 'New'

    #     return super(CalendarEventActionItem, self).create(vals_list)
    @api.model_create_multi
    def create(self, vals_list):
        res = super(CalendarEventActionItem, self).create(vals_list)
        for res_id in res:
            sequence_no = self.env['ir.sequence'].next_by_code('calendar.event.action.item') or 'New'
            res_id.sequence_no = sequence_no
        return res


class CalendarEventExternalParticipant(models.Model):
    _name = 'calendar.event.external.participant'
    _description = 'External Participant'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    event_id = fields.Many2one('calendar.event', string="Meeting", ondelete="cascade")
    name = fields.Char(string="Name", required=True)
    father_name = fields.Char(string="Father Name")
    cnic = fields.Char(string="CNIC")
    company_name = fields.Char(string="Company Name")
    meeting_reason = fields.Text(string="Meeting Reason")
    remark_trainer = fields.Text(string="Remark Trainer")
    remark_reevaluation = fields.Text(string="Remark Re-Evaluation")
    meeting_need = fields.Text(string="Meeting Need")
    
    
class MeetingCriticalPoint(models.Model):
    _name = 'meeting.critical.point'
    _description = 'Meeting Critical Point'
    _order = 'id asc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    event_id = fields.Many2one(
        'calendar.event',
        string='Event',
        ondelete='cascade',
        index=True,
    )
    description = fields.Text(
        string='Description',
        required=True,
        help='Short description of the critical point for the meeting.',
    )
    is_checked = fields.Boolean(string="Checked", default=False)


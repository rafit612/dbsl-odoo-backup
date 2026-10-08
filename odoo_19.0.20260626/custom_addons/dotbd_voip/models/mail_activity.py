# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class MailActivity(models.Model):
    _inherit = 'mail.activity'

    # Odoo 19 core has no phone on activities: expose it to the chatter.
    dotbd_voip_phone = fields.Char(string='Phone To Call', compute='_compute_dotbd_voip_phone')

    def _compute_dotbd_voip_phone(self):
        for activity in self:
            number = False
            if activity.activity_category == 'phonecall':
                try:
                    number, _partner = activity._dotbd_voip_phone()
                except AccessError:
                    number = False
            activity.dotbd_voip_phone = number

    def _to_store_defaults(self, target):
        return super()._to_store_defaults(target) + ['dotbd_voip_phone']

    def _dotbd_voip_phone(self):
        """Number to call for this activity: the record's own phone field,
        else its partner's phone."""
        self.ensure_one()
        if not self.res_model or self.res_model not in self.env or not self.res_id:
            return False, self.env['res.partner']
        record = self.env[self.res_model].browse(self.res_id).exists()
        if not record:
            return False, self.env['res.partner']
        partner = record if self.res_model == 'res.partner' else self.env['res.partner']
        if not partner and 'partner_id' in record._fields and record._fields['partner_id'].comodel_name == 'res.partner':
            partner = record.partner_id
        for field_name in record._phone_get_number_fields():
            if record[field_name]:
                return record[field_name], partner
        return partner.phone or False, partner

    @api.model
    def dotbd_voip_get_call_activities(self):
        """Today's and overdue phone-call activities of the current user."""
        activities = self.search([
            ('user_id', '=', self.env.uid),
            ('activity_type_id.category', '=', 'phonecall'),
            ('date_deadline', '<=', fields.Date.context_today(self)),
        ], order='date_deadline, id', limit=100)
        result = []
        for activity in activities:
            if activity.res_model and not self.env[activity.res_model].has_access('read'):
                continue
            number, partner = activity._dotbd_voip_phone()
            result.append({
                'id': activity.id,
                'summary': activity.summary or activity.activity_type_id.name,
                'note': activity.note and str(activity.note) or '',
                'res_model': activity.res_model,
                'res_id': activity.res_id,
                'res_name': activity.res_name,
                'date_deadline': fields.Date.to_string(activity.date_deadline),
                'overdue': activity.date_deadline < fields.Date.context_today(self),
                'phone': number or False,
                'partner_id': partner.id or False,
                'partner_name': partner.name or False,
            })
        return result

    def dotbd_voip_mark_done(self, feedback=False):
        self.action_feedback(feedback=feedback or _('Call done from the softphone.'))
        return True

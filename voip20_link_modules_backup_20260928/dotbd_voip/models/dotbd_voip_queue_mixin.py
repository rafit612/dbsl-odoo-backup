# -*- coding: utf-8 -*-
from odoo import _, fields, models


class DotbdVoipQueueMixin(models.AbstractModel):
    """"Add to Call Queue" for any record with a phone: contacts, leads,
    tickets... Queued records show in the softphone under Next Activities."""
    _name = 'dotbd.voip.queue.mixin'
    _description = 'Call Queue Mixin'

    dotbd_voip_in_call_queue = fields.Boolean(
        string='In My Call Queue', compute='_compute_dotbd_voip_in_call_queue')

    def _dotbd_voip_queue_domain(self):
        return [
            ('res_model', '=', self._name), ('res_id', 'in', self.ids),
            ('activity_type_id', '=', self.env.ref('mail.mail_activity_data_call').id),
            ('user_id', '=', self.env.uid),
        ]

    def _compute_dotbd_voip_in_call_queue(self):
        queued = set(self.env['mail.activity'].search(self._dotbd_voip_queue_domain()).mapped('res_id'))
        for partner in self:
            partner.dotbd_voip_in_call_queue = partner.id in queued

    def action_dotbd_voip_remove_from_call_queue(self):
        activities = self.env['mail.activity'].search(self._dotbd_voip_queue_domain())
        removed = len(set(activities.mapped('res_id')))
        activities.unlink()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': _('Call queue'), 'type': 'info',
                       'message': _('%(count)s record(s) removed from your call queue.',
                                    count=removed),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def _dotbd_voip_queue_phone(self):
        """The number the queued call will dial."""
        self.ensure_one()
        for field in self._phone_get_number_fields() or ['phone']:
            if field in self._fields and self[field]:
                return self[field]
        partner = self._mail_get_partners().get(self.id, self.env['res.partner'])[:1]
        return partner.phone if partner else False

    def action_dotbd_voip_add_to_call_queue(self):
        """Give each selected record a Call activity due today, so it shows
        in the current user's softphone under Next Activities."""
        call_type = self.env.ref('mail.mail_activity_data_call')
        today = fields.Date.context_today(self)
        already = self.env['mail.activity'].search(self._dotbd_voip_queue_domain()).mapped('res_id')
        to_queue = self.filtered(lambda r: r._dotbd_voip_queue_phone() and r.id not in already)
        for partner in to_queue:
            partner.activity_schedule(activity_type_id=call_type.id, date_deadline=today,
                                      user_id=self.env.uid)
        skipped = len(self) - len(to_queue)
        message = _('%(count)s record(s) added to your call queue.', count=len(to_queue))
        if skipped:
            message += ' ' + _('%(count)s skipped: no phone number, or already queued.', count=skipped)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': _('Call queue'), 'message': message,
                       'type': 'success' if to_queue else 'warning',
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }


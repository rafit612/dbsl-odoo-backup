# -*- coding: utf-8 -*-
from markupsafe import Markup, escape

from odoo import api, fields, models, _
from odoo.fields import Domain

from .utils import digits_only, number_tail

FINAL_STATES = ('terminated', 'missed', 'rejected', 'aborted')


class DotbdVoipCallTag(models.Model):
    _name = 'dotbd.voip.call.tag'
    _description = 'Call Outcome'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer()
    active = fields.Boolean(default=True)

    _name_unique = models.Constraint('UNIQUE(name)', 'This outcome already exists.')


class DotbdVoipCall(models.Model):
    _inherit = 'dotbd.voip.call'

    tag_ids = fields.Many2many('dotbd.voip.call.tag', string='Outcome')
    recording_attachment_id = fields.Many2one('ir.attachment', string='Recording', readonly=True,
                                              copy=False, ondelete='set null')
    logged = fields.Boolean(readonly=True, copy=False,
                            help='The call summary was posted in the related chatter.')
    related_html = fields.Html(string='Linked Records', compute='_compute_related_html',
                               sanitize=False)

    # ------------------------------------------------------------------
    # Sources: the apps a call can be linked to
    # ------------------------------------------------------------------

    @api.model
    def _dotbd_voip_sources(self):
        """Models the phone links calls to, in display order. App links
        (CRM, Helpdesk, ...) extend this list. Keys:
          model, label, icon, phone_fields, partner_field (m2o to res.partner,
          or 'id' for res.partner itself), create (label + default context
          keys, or False), order.
        """
        # Apps that are not installed are skipped by _dotbd_voip_available_sources.
        return [{
            'model': 'res.partner', 'label': _('Contacts'), 'icon': 'fa-user',
            'phone_fields': ['phone'], 'partner_field': 'id', 'create': False, 'order': 'id desc',
        }, {
            'model': 'crm.lead', 'label': _('Leads & Opportunities'), 'icon': 'fa-star',
            'phone_fields': ['phone'], 'partner_field': 'partner_id', 'order': 'id desc',
            'create': {'label': _('Opportunity'), 'context': {
                'default_partner_id': 'partner', 'default_phone': 'phone', 'default_type': 'opportunity'}},
        }, {
            'model': 'helpdesk.ticket', 'label': _('Tickets'), 'icon': 'fa-life-ring',
            'phone_fields': ['partner_phone'], 'partner_field': 'partner_id', 'order': 'id desc',
            'create': {'label': _('Ticket'), 'context': {
                'default_partner_id': 'partner', 'default_partner_phone': 'phone'}},
        }, {
            'model': 'sale.order', 'label': _('Sales'), 'icon': 'fa-shopping-cart',
            'phone_fields': [], 'partner_field': 'partner_id', 'order': 'date_order desc, id desc',
            'create': {'label': _('Quotation'), 'context': {'default_partner_id': 'partner'}},
        }, {
            'model': 'project.task', 'label': _('Tasks'), 'icon': 'fa-tasks',
            'phone_fields': ['partner_phone'], 'partner_field': 'partner_id', 'order': 'id desc',
            'create': {'label': _('Task'), 'context': {'default_partner_id': 'partner'}},
        }, {
            'model': 'hr.applicant', 'label': _('Applicants'), 'icon': 'fa-id-card-o',
            'phone_fields': ['partner_phone'], 'partner_field': 'partner_id', 'order': 'id desc',
            'create': {'label': _('Applicant'), 'context': {
                'default_partner_id': 'partner', 'default_partner_phone': 'phone'}},
        }, {
            'model': 'hr.employee', 'label': _('Employees'), 'icon': 'fa-id-badge',
            'phone_fields': ['work_phone', 'mobile_phone'], 'partner_field': 'work_contact_id',
            'create': False, 'order': 'name',
        }]

    @api.model
    def _dotbd_voip_available_sources(self):
        return [source for source in self._dotbd_voip_sources()
                if source['model'] in self.env and self.env[source['model']].has_access('read')]

    @api.model
    def _dotbd_voip_source_domain(self, source, number, partner):
        Model = self.env[source['model']]
        domain = Domain.FALSE
        if partner:
            commercial = partner.commercial_partner_id
            if source['partner_field'] == 'id':
                domain |= Domain('id', 'child_of', commercial.id)
            elif source['partner_field'] in Model._fields:
                domain |= Domain(source['partner_field'], 'child_of', commercial.id)
        tail = number_tail(number)
        if len(tail) >= 6:
            if 'phone_sanitized' in Model._fields:
                domain |= Domain('phone_sanitized', '=like', f'%{tail}')
            for field in source['phone_fields']:
                if field in Model._fields:
                    # Stored numbers may carry spaces or dashes; the last 4
                    # digits narrow the search, the tail check confirms it.
                    domain |= Domain(field, 'ilike', tail[-4:])
        return domain

    @api.model
    def _dotbd_voip_find_related(self, number, partner, limit=20):
        """Records of every source that belong to this number or contact:
        [(source, records)]."""
        tail = number_tail(number)
        result = []
        for source in self._dotbd_voip_available_sources():
            Model = self.env[source['model']]
            domain = self._dotbd_voip_source_domain(source, number, partner)
            if domain.is_false():
                continue
            records = Model.search(domain, limit=limit * 3, order=source.get('order', 'id desc'))
            partner_ids = set(partner.commercial_partner_id.child_ids.ids) | set(
                partner.commercial_partner_id.ids) if partner else set()

            def belongs(record):
                if source['partner_field'] == 'id' and record.id in partner_ids:
                    return True
                if source['partner_field'] != 'id' and source['partner_field'] in record._fields \
                        and record[source['partner_field']].id in partner_ids:
                    return True
                return bool(tail) and any(
                    field in record._fields and number_tail(record[field] or '') == tail
                    for field in source['phone_fields'] + ['phone_sanitized'])

            records = records.filtered(belongs)[:limit]
            if records:
                result.append((source, records))
        return result

    @api.depends('phone_number', 'partner_id')
    def _compute_related_html(self):
        for call in self:
            groups = self._dotbd_voip_find_related(call.phone_number, call.partner_id, limit=8)
            if not groups:
                call.related_html = Markup('<p class="text-muted">%s</p>') % _(
                    'Nothing else in Odoo uses this number yet.')
                continue
            parts = []
            for source, records in groups:
                links = Markup(', ').join(
                    Markup('<a href="/odoo/%s/%s">%s</a>') % (source['model'], record.id, record.display_name)
                    for record in records)
                parts.append(Markup('<p><i class="fa %s me-1"></i><strong>%s</strong>: %s</p>') % (
                    source['icon'], source['label'], links))
            call.related_html = Markup('').join(parts)

    # ------------------------------------------------------------------
    # Contact card menus (Create / Go to / History)
    # ------------------------------------------------------------------

    @api.model
    def get_card_actions(self, phone_number='', partner_id=False):
        partner = self.env['res.partner'].browse(partner_id).exists() if partner_id else \
            self._find_partner(phone_number)
        goto = []
        for source, records in self._dotbd_voip_find_related(phone_number, partner):
            if source['model'] == 'res.partner':
                continue
            goto.append({'model': source['model'], 'label': source['label'], 'icon': source['icon'],
                         'count': len(records), 'ids': records.ids})
        create = []
        for source in self._dotbd_voip_available_sources():
            spec = source.get('create')
            if not spec or not self.env[source['model']].has_access('create'):
                continue
            context = {}
            for key, value in spec['context'].items():
                if value == 'partner':
                    context[key] = partner.id or False
                elif value == 'phone':
                    context[key] = phone_number or False
                elif value == 'name':
                    context[key] = partner.name or phone_number or False
                else:
                    context[key] = value
            create.append({'model': source['model'], 'label': spec['label'], 'icon': source['icon'],
                           'context': context})
        history_domain = self._dotbd_voip_history_domain(phone_number, partner)
        return {
            'partner_id': partner.id or False,
            'goto': goto,
            'create': create,
            'tools': self._dotbd_voip_card_tools(phone_number, partner),
            'history_count': self.search_count(history_domain),
        }

    @api.model
    def _dotbd_voip_card_tools(self, phone_number, partner):
        """Extra buttons on the contact card: [{key, label, icon}]. App links
        add theirs (Send SMS) and handle them in _dotbd_voip_run_card_tool."""
        return []

    @api.model
    def run_card_tool(self, key, phone_number='', partner_id=False):
        partner = self.env['res.partner'].browse(partner_id).exists() if partner_id else \
            self._find_partner(phone_number)
        return self._dotbd_voip_run_card_tool(key, phone_number, partner)

    @api.model
    def _dotbd_voip_run_card_tool(self, key, phone_number, partner):
        return False

    @api.model
    def _dotbd_voip_history_domain(self, phone_number, partner):
        domain = Domain.FALSE
        if partner:
            domain |= Domain('partner_id', 'child_of', partner.commercial_partner_id.id)
        tail = number_tail(phone_number)
        if tail:
            domain |= Domain('phone_number', 'like', tail[-4:])
        return domain

    @api.model
    def action_open_history(self, phone_number='', partner_id=False):
        partner = self.env['res.partner'].browse(partner_id).exists() if partner_id else \
            self._find_partner(phone_number)
        tail = number_tail(phone_number)
        calls = self.search(self._dotbd_voip_history_domain(phone_number, partner)).filtered(
            lambda c: (partner and c.partner_id.commercial_partner_id == partner.commercial_partner_id)
            or (tail and number_tail(c.phone_number) == tail))
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_voip.action_dotbd_voip_call')
        action['domain'] = [('id', 'in', calls.ids)]
        action['context'] = {'create': False}
        action['name'] = _('Call history: %s', partner.name or phone_number)
        return action

    # ------------------------------------------------------------------
    # Posting the call in the related chatter
    # ------------------------------------------------------------------

    def _dotbd_voip_log_target(self):
        self.ensure_one()
        if self.res_model and self.res_id and self.res_model in self.env:
            record = self.env[self.res_model].browse(self.res_id).exists()
            if record and hasattr(record, 'message_post'):
                return record
        return self.partner_id

    def _dotbd_voip_summary_body(self):
        self.ensure_one()
        states = dict(self._fields['state']._description_selection(self.env))
        direction = _('Incoming call') if self.direction == 'incoming' else _('Outgoing call')
        minutes, seconds = divmod(int(round(self.duration * 60)), 60)
        lines = [Markup('<strong>%s</strong> %s · %s') % (direction, self.phone_number, states.get(self.state))]
        if self.state == 'terminated':
            lines.append(escape(_('Duration: %(min)s min %(sec)s s', min=minutes, sec=seconds)))
        if self.user_id:
            lines.append(escape(_('By %s', self.user_id.name)))
        if self.tag_ids:
            lines.append(escape(_('Outcome: %s', ', '.join(self.tag_ids.mapped('name')))))
        if self.note:
            lines.append(escape(self.note))
        return Markup('<br/>').join(lines)

    def _dotbd_voip_post_summary(self, target=None):
        for call in self:
            if not target and not call.company_id.dotbd_voip_log_calls:
                continue
            record = target or call._dotbd_voip_log_target()
            if not record:
                continue
            record.sudo().message_post(
                body=call._dotbd_voip_summary_body(),
                message_type='comment',
                subtype_xmlid='mail.mt_note',
                author_id=call.user_id.partner_id.id or self.env.user.partner_id.id,
            )
            call.sudo().logged = True

    def write(self, vals):
        before = {call.id: call.state for call in self} if 'state' in vals else {}
        result = super().write(vals)
        if vals.get('state') == 'ongoing':
            self.user_id._dotbd_voip_set_on_call(True)
        elif vals.get('state') in FINAL_STATES:
            for user in self.user_id:
                if not self.search_count([('user_id', '=', user.id), ('state', '=', 'ongoing')]):
                    user._dotbd_voip_set_on_call(False)
        if 'state' in vals and vals['state'] in FINAL_STATES:
            self.filtered(lambda c: not c.logged and before.get(c.id) not in FINAL_STATES)._dotbd_voip_post_summary()
        elif self.filtered('logged') and ('note' in vals or 'tag_ids' in vals):
            # The note or outcome is usually written just after the call ended.
            for call in self.filtered('logged'):
                target = call._dotbd_voip_log_target()
                if target and (vals.get('note') or call.tag_ids):
                    parts = []
                    if call.tag_ids:
                        parts.append(escape(_('Outcome: %s', ', '.join(call.tag_ids.mapped('name')))))
                    if vals.get('note'):
                        parts.append(escape(vals['note']))
                    target.sudo().message_post(
                        body=Markup('<strong>%s</strong><br/>') % _('Call note')
                        + Markup('<br/>').join(parts),
                        message_type='comment', subtype_xmlid='mail.mt_note',
                        author_id=call.user_id.partner_id.id or self.env.user.partner_id.id)
        return result

    @api.model
    def get_log_targets(self, call_id):
        """Records the user can log this call on (the "Log on" menu)."""
        call = self.browse(call_id).exists()
        if not call:
            return []
        call._check_own()
        targets = []
        for source, records in self._dotbd_voip_find_related(call.phone_number, call.partner_id, limit=5):
            for record in records:
                if hasattr(record, 'message_post') and record.has_access('write'):
                    targets.append({'model': source['model'], 'id': record.id, 'icon': source['icon'],
                                    'name': f"{source['label']}: {record.display_name}"})
        return targets

    def action_log_on(self, res_model, res_id):
        self.ensure_one()
        self._check_own()
        if res_model not in self.env:
            return False
        record = self.env[res_model].browse(res_id).exists()
        record.check_access('write')
        self.sudo().write({'res_model': res_model, 'res_id': res_id})
        self._dotbd_voip_post_summary(target=record)
        return True

    @api.model
    def get_tags(self):
        return [{'id': tag.id, 'name': tag.name, 'color': tag.color} for tag in self.env['dotbd.voip.call.tag'].search([])]

    def _format(self):
        result = super()._format()
        result['tag_ids'] = self.tag_ids.ids
        result['has_recording'] = bool(self.recording_attachment_id)
        return result

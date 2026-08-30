# -*- coding: utf-8 -*-
"""
Fetch-then-create wizard for the Maryland API integration.

Investment Record has required fields (partner_id/project_id/amount) that
block saving a blank record, so the header button on investment.record
can only ever work on an ALREADY-saved draft. For the common "brand new
investment" case, this wizard runs the lookup FIRST (or matches an
already-synced contact locally, no API call needed) and only then opens a
new Investment Record form with everything pre-filled — so the form is
never invalid when it appears.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MarylandCustomerFetchWizard(models.TransientModel):
    _name = 'maryland.customer.fetch.wizard'
    _description = 'Fetch Customer From Maryland API (New Investment)'

    search_value = fields.Char(
        string='Customer ID / Mobile / Name', required=True,
        help='Checked first against your existing Contacts (by Maryland Customer ID, '
             'mobile, or name) — no API call needed if already synced. If nothing '
             'matches, this is sent to the Maryland API as a Customer ID.',
    )

    def action_fetch(self):
        self.ensure_one()
        Partner = self.env['res.partner']
        Project = self.env['project.project']
        value = (self.search_value or '').strip()
        if not value:
            raise UserError(_('Enter a Customer ID, mobile number, or name.'))

        partner = Partner.search([
            '|', '|',
            ('maryland_customer_id', '=', value),
            ('phone', '=', value),
            ('name', '=ilike', value),
        ], limit=1)

        data = False
        if not partner:
            data = Partner._maryland_fetch_customer_payload(value)
            partner = Partner._maryland_upsert_from_payload(data)

        context = {'default_partner_id': partner.id}
        project = Project.browse()
        if data:
            project = Project._maryland_find_or_create_project(data.get('project'))
            if project:
                context['default_project_id'] = project.id

            amount = data.get('investment_amount')
            if amount:
                try:
                    context['default_amount'] = float(amount)
                except (TypeError, ValueError):
                    pass
            tenure = data.get('investment_tenure')
            if tenure:
                try:
                    context['default_duration_years'] = int(float(tenure))
                except (TypeError, ValueError):
                    pass
            royalty = data.get('royalty_percentage')
            if royalty:
                try:
                    context['default_royalty_type'] = 'percent'
                    context['default_royalty_percentage'] = float(royalty)
                except (TypeError, ValueError):
                    pass
            date_val = data.get('date')
            if date_val:
                context['default_start_date'] = date_val
            investment_ref = data.get('investment_id')
            description = data.get('investment_description')
            if investment_ref or description:
                context['default_maryland_product_name'] = ' - '.join(filter(None, [investment_ref, description]))
            context['default_maryland_customer_id'] = data.get('customer_id')
        elif partner.maryland_customer_id:
            context['default_maryland_customer_id'] = partner.maryland_customer_id

        return {
            'type': 'ir.actions.act_window',
            'name': _('New Investment'),
            'res_model': 'investment.record',
            'view_mode': 'form',
            'target': 'current',
            'context': context,
        }

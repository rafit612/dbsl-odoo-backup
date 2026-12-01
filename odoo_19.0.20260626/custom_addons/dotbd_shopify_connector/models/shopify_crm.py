# -*- coding: utf-8 -*-
"""Abandoned checkouts → CRM leads.

A checkout the customer left without paying becomes a lead (customer, the
items and amount, the recovery link Shopify gives), so sales can follow it
up. When the checkout is completed later, or the customer places an order,
the lead is marked Won.
"""
from markupsafe import Markup, escape

from odoo import _, api, fields, models

CHECKOUT_FIELDS = """id name createdAt updatedAt completedAt abandonedCheckoutUrl
  customer { id defaultEmailAddress { emailAddress } }
  totalPriceSet { shopMoney { amount currencyCode } }
  lineItems(first: 50) { nodes { title variantTitle quantity variant { id } } }"""
CHECKOUTS_QUERY = """query($first: Int!, $after: String, $query: String) {
  abandonedCheckouts(first: $first, after: $after, query: $query, sortKey: CREATED_AT, reverse: true) {
    pageInfo { hasNextPage endCursor } nodes { %s } } }""" % CHECKOUT_FIELDS


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    checkout_leads = fields.Boolean(string='Abandoned Checkouts as Leads', default=True)
    checkout_team_id = fields.Many2one('crm.team', string='Sales Team for Checkouts')
    checkout_user_id = fields.Many2one('res.users', string='Salesperson for Checkouts')

    def action_import_checkouts(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('other', self._import_checkouts)
        return self._log_notice(log, _('Abandoned checkouts'))

    @api.model
    def _cron_import_checkouts(self):
        for store in self.search([('state', '=', 'connected'), ('checkout_leads', '=', True)]):
            store = store.with_company(store.company_id)
            store._run('other', store._import_checkouts, since=store.checkouts_from_date)
            store.checkouts_from_date = fields.Datetime.now()

    checkouts_from_date = fields.Datetime(string='Checkouts Read Until', copy=False)

    def _auto_sync_crons(self):
        return super()._auto_sync_crons() | self.env.ref('dotbd_shopify_connector.ir_cron_shopify_checkouts')

    def _import_checkouts(self, since=None, limit=250):
        counters = {'record_count': 0, 'created_count': 0, 'updated_count': 0, 'skipped_count': 0}
        query = self._search_filter(since)
        for node in self._client().paginate(CHECKOUTS_QUERY, ['abandonedCheckouts'], {'query': query}, limit=limit):
            counters['record_count'] += 1
            counters['%s_count' % self._import_checkout(node)] += 1
        return counters

    def _import_checkout(self, node):
        Binding = self.env['dotbd.shopify.binding']
        Lead = self.env['crm.lead']
        lead = Binding.find(self, 'crm.lead', node['id'])
        if lead:
            if node.get('completedAt') and lead.active and lead.probability < 100:
                lead.action_set_won()
                lead.message_post(body=_('Checkout completed on Shopify.'))
            return 'updated'
        if node.get('completedAt'):
            return 'skipped'
        partner = self.env['res.partner']
        customer = node.get('customer') or {}
        if customer.get('id'):
            partner = Binding.find(self, 'res.partner', customer['id'])
            if not partner:
                self._import_customers(ids=[customer['id']])
                partner = Binding.find(self, 'res.partner', customer['id'])
        email = (customer.get('defaultEmailAddress') or {}).get('emailAddress')
        total = node.get('totalPriceSet') or {}
        lines = Markup('').join(Markup('<li>%s × %s</li>') % (item['quantity'], escape(
            item['title'] + (' — %s' % item['variantTitle'] if item.get('variantTitle') else '')))
            for item in (node.get('lineItems') or {}).get('nodes') or [])
        description = Markup('<p>%s</p><ul>%s</ul>') % (_('Items left in the checkout:'), lines)
        if node.get('abandonedCheckoutUrl'):
            description += Markup('<p><a href="%s">%s</a></p>') % (node['abandonedCheckoutUrl'],
                                                                   _('Recovery link (send it to the customer)'))
        tag = self.env['crm.tag'].search([('name', '=', 'Shopify abandoned checkout')], limit=1) \
            or self.env['crm.tag'].create({'name': 'Shopify abandoned checkout'})
        lead = Lead.create({
            'name': _('Abandoned checkout %(name)s — %(who)s', name=node.get('name') or '',
                      who=partner.name or email or _('guest')),
            'type': 'opportunity', 'partner_id': partner.id or False, 'email_from': email or partner.email,
            'expected_revenue': float((total.get('shopMoney') or {}).get('amount') or 0),
            'description': description, 'tag_ids': [(4, tag.id)], 'company_id': self.company_id.id,
            'team_id': self.checkout_team_id.id or False, 'user_id': self.checkout_user_id.id or False})
        Binding.bind(self, lead, node['id'], ref=node.get('name'),
                     updated_at=self._parse_datetime(node.get('updatedAt')))
        return 'created'

    def _order_created(self, order, node):
        """The customer ordered: their open checkout leads are won."""
        super()._order_created(order, node)
        Binding = self.env['dotbd.shopify.binding']
        lead_ids = Binding.search([('store_id', '=', self.id), ('model_name', '=', 'crm.lead')]).mapped('res_id')
        partner = order.partner_id.commercial_partner_id
        leads = self.env['crm.lead'].search([('id', 'in', lead_ids), ('probability', '<', 100),
                                             '|', ('partner_id', 'child_of', partner.id),
                                             ('email_from', '=ilike', order.partner_id.email or '-')])
        for lead in leads:
            lead.action_set_won()
            lead.message_post(body=_('The customer ordered on Shopify: %s.', order.client_order_ref))

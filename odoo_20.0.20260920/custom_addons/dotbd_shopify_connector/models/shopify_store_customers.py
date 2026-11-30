# -*- coding: utf-8 -*-
"""Customers Shopify → Odoo.

A Shopify customer is matched to an existing Odoo contact first (its
binding, then e-mail, then phone, per the store option), so a customer who
already buys from you is not duplicated. The default address becomes the
contact's address; a company name on it becomes a company contact with the
customer under it.

Checked against the 2026-10 schema: a customer's e-mail and phone are
``defaultEmailAddress.emailAddress`` / ``defaultPhoneNumber.phoneNumber``.
"""
from odoo import _, models

ADDRESS_FIELDS = 'firstName lastName company address1 address2 city zip provinceCode countryCodeV2 phone'
CUSTOMER_FIELDS = """
  id legacyResourceId firstName lastName displayName note tags updatedAt taxExempt
  defaultEmailAddress { emailAddress } defaultPhoneNumber { phoneNumber }
  defaultAddress { %s }
  metafields(first: 30) { nodes { namespace key type value } }
""" % ADDRESS_FIELDS
CUSTOMERS_QUERY = """query($first: Int!, $after: String, $query: String) {
  customers(first: $first, after: $after, query: $query) {
    pageInfo { hasNextPage endCursor } nodes { %s } } }""" % CUSTOMER_FIELDS
CUSTOMER_QUERY = """query($id: ID!) { customer(id: $id) { %s } }""" % CUSTOMER_FIELDS


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    def action_import_customers(self):
        self.ensure_one()
        store = self.with_company(self.company_id)
        return self._log_notice(store._run('customer', store._import_customers), _('Customers imported'))

    def _import_customers(self, since=None, ids=None, query=None):
        client = self._client()
        counters = {'record_count': 0, 'created_count': 0, 'updated_count': 0, 'skipped_count': 0}
        if ids:
            nodes = (client.query(CUSTOMER_QUERY, {'id': cid})['customer'] for cid in ids)
        else:
            nodes = client.paginate(CUSTOMERS_QUERY, ['customers'], {'query': query or self._search_filter(since)})
        for node in nodes:
            if not node:
                continue
            counters['record_count'] += 1
            outcome = self._import_safely(self._import_customer_record, node) or 'skipped'
            counters['%s_count' % outcome] += 1
        return counters

    def _job_import_customer(self, customer_gid):
        return self._import_customers(ids=[customer_gid])

    def _import_customer_record(self, node):
        Binding = self.env['dotbd.shopify.binding']
        partner = Binding.with_context(active_test=False).find(self, 'res.partner', node['id'])
        email = (node.get('defaultEmailAddress') or {}).get('emailAddress')
        phone = (node.get('defaultPhoneNumber') or {}).get('phoneNumber')
        outcome = 'updated'
        if not partner:
            partner = self._match_partner(email, phone)
            outcome = 'updated' if partner else 'created'
        values = self._customer_values(node, email, phone)
        if partner:
            partner.write(values)
        else:
            partner = self.env['res.partner'].create(values)
        self._customer_company(partner, node.get('defaultAddress') or {})
        Binding.bind(self, partner, node['id'], ref=email or node.get('displayName'),
                     updated_at=self._parse_datetime(node.get('updatedAt')))
        return outcome

    def _match_partner(self, email, phone):
        Partner = self.env['res.partner'].with_context(active_test=False)
        company_domain = ['|', ('company_id', '=', False), ('company_id', '=', self.company_id.id)]
        if email:
            partner = Partner.search([('email', '=ilike', email)] + company_domain, limit=1)
            if partner:
                return partner
        if phone and self.customer_match == 'email_phone':
            return Partner.search(['|', ('phone', '=', phone), ('phone', '=', phone.replace(' ', ''))]
                                  + company_domain, limit=1)
        return Partner.browse()

    def _customer_values(self, node, email, phone):
        name = ' '.join(p for p in (node.get('firstName'), node.get('lastName')) if p) \
            or node.get('displayName') or email or _('Shopify customer')
        values = {'name': name, 'email': email or False, 'customer_rank': 1}
        if phone:
            values['phone'] = phone
        values.update(self._address_values(node.get('defaultAddress') or {}))
        return values

    def _address_values(self, address):
        if not address:
            return {}
        country = self.env['res.country'].search([('code', '=', address.get('countryCodeV2'))], limit=1) \
            if address.get('countryCodeV2') else self.env['res.country']
        state = self.env['res.country.state'].search(
            [('country_id', '=', country.id), ('code', '=', address.get('provinceCode'))], limit=1) \
            if country and address.get('provinceCode') else self.env['res.country.state']
        values = {'street': address.get('address1') or False, 'street2': address.get('address2') or False,
                  'city': address.get('city') or False, 'zip': address.get('zip') or False,
                  'country_id': country.id or False, 'state_id': state.id or False}
        if address.get('phone'):
            values['phone'] = address['phone']
        return values

    def _customer_company(self, partner, address):
        """A company name on the address: the customer goes under a company
        contact of that name (found or created)."""
        company_name = (address or {}).get('company')
        if not company_name or partner.is_company:
            return
        if partner.parent_id and partner.parent_id.name.lower() == company_name.lower():
            return
        Partner = self.env['res.partner']
        company = Partner.search([('is_company', '=', True), ('name', '=ilike', company_name)], limit=1)
        if not company:
            values = {'name': company_name, 'customer_rank': 1}
            values.update(self._address_values(address))
            values.pop('phone', None)
            if not Partner._fields['is_company'].compute:
                values['is_company'] = True
            company = Partner.create(values)
        partner.parent_id = company

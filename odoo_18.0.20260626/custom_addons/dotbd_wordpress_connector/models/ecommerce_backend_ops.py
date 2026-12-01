# -*- coding: utf-8 -*-
"""Shop-level options on top of the core sync:

* **Run Automatic Setup** — one button: test the connection, load what the
  shop already knows (taxes, payment gateways, shipping methods — each
  installed bridge adds its own step), register the webhooks and turn the
  automatic sync on.
* **Which orders** — import only the order statuses chosen here.
* **Order updates** — follow items added/removed on the shop (upsells,
  post-checkout offers, an admin editing the order) and a changed shipping
  address, as long as nothing has shipped yet.
* **Customers** — how a shop customer is matched to an existing contact
  (email, phone, name and city), companies as company contacts with the
  person under them, and the VAT / tax ID read from a configurable meta key.
* **Mismatches** — an order whose total differs from the shop's gets an
  activity for the shop's responsible person, not only a chatter line.
"""
import logging

from markupsafe import Markup

from odoo import _, api, fields, models

from .ecommerce_backend import in_shop_company

_logger = logging.getLogger(__name__)

WOO_ORDER_STATUSES = [
    ('pending', 'Pending payment'),
    ('processing', 'Processing'),
    ('on-hold', 'On hold'),
    ('completed', 'Completed'),
    ('cancelled', 'Cancelled'),
    ('refunded', 'Refunded'),
    ('failed', 'Failed'),
]


class EcommerceOrderStatus(models.Model):
    _name = 'dotbd.ecommerce.order.status'
    _description = 'WooCommerce Order Status'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)

    _sql_constraints = [
        ('code_uniq', 'unique(code)',
         'This order status already exists.'),
    ]


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    responsible_user_id = fields.Many2one(
        'res.users', string='Responsible',
        default=lambda self: self.env.user,
        help="Gets an activity when something needs a person: an order whose "
             "total does not match the shop's, a sync job that keeps failing.")
    order_status_ids = fields.Many2many(
        'dotbd.ecommerce.order.status', string='Import Orders With Status',
        help="Only new shop orders in these statuses are imported. Empty "
             "imports every status. An order already in Odoo always follows "
             "the shop, whatever its status becomes.")
    order_update_lines = fields.Boolean(
        string='Follow Item Changes on the Shop', default=True,
        help="Items added, removed or changed on the shop order after it was "
             "imported (an upsell, a post-checkout offer, an admin edit) are "
             "applied to the Odoo order — until its first delivery is done.")
    order_update_shipping = fields.Boolean(
        string='Follow Shipping Address Changes', default=True,
        help="A shipping address changed on the shop order is applied to the "
             "Odoo order and its open deliveries — until the first delivery is done.")
    customer_match = fields.Selection([
        ('email', 'Email'),
        ('email_phone', 'Email, then phone'),
        ('email_phone_name', 'Email, then phone, then name and city'),
    ], string='Match Customers By', default='email_phone', required=True,
        help="How a shop customer (or a guest checkout) is matched to an "
             "existing Odoo contact before a new one is created.")
    customer_company_contacts = fields.Boolean(
        string='Companies as Company Contacts', default=True,
        help="A customer who gave a company name becomes a person under a "
             "company contact (the invoice goes to the company). Off: one "
             "contact per customer.")
    vat_meta_key = fields.Char(
        string='VAT / Tax ID Meta Key',
        help="Meta key holding the customer's VAT or tax ID on the shop "
             "(written by a checkout-field plugin), e.g. _billing_vat. Read "
             "from the order and the customer; fills the contact's Tax ID.")

    # ------------------------------------------------------- automatic setup --
    def _auto_setup_steps(self):
        """[(label, callable)] run by Run Automatic Setup after the connection
        test. Bridge modules add their loaders with super()."""
        steps = []
        if self.webhook_base_url:
            steps.append((_('Register webhooks'), self.action_register_webhooks))
        steps.append((_('Turn on automatic sync'), self.action_enable_auto_sync))
        return steps

    @in_shop_company
    def action_auto_setup(self):
        """Test the connection, then every setup step; a step that fails is
        reported and the rest still run."""
        self.ensure_one()
        self.action_test_connection()
        if self.state != 'connected':
            return self._auto_setup_notice(_('Connection failed — check the URL and keys.'), 'danger')
        done, failed = [], []
        for label, step in self._auto_setup_steps():
            try:
                with self.env.cr.savepoint():
                    step()
                done.append(label)
            except Exception as exc:  # noqa: BLE001 - report it, run the rest
                _logger.warning('Automatic setup of %s: %s failed: %s', self.name, label, exc)
                failed.append('%s (%s)' % (label, exc))
        lines = ['✔ %s' % label for label in [_('Connection tested')] + done] + ['✘ %s' % f for f in failed]
        self.message_post(body=Markup('%s<br/>%s') % (_('Automatic setup:'), Markup('<br/>').join(lines)))
        return self._auto_setup_notice('\n'.join(lines), 'warning' if failed else 'success')

    def _auto_setup_notice(self, message, kind):
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': _('Automatic setup'), 'message': message, 'type': kind,
                       'sticky': kind != 'success',
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    # ----------------------------------------------------------- order hooks --
    def _woo_order_status_allowed(self, remote):
        codes = self.order_status_ids.mapped('code')
        return not codes or remote.get('status') in codes

    def _woo_import_order_record(self, remote):
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(self, 'sale.order', remote['id'])
        if not order and not self._woo_order_status_allowed(remote):
            return 'skipped'
        return super()._woo_import_order_record(remote)

    def _woo_order_created(self, order, remote):
        """Called once, right after an order is imported."""
        self._woo_order_vat(order.partner_id, remote)

    def _woo_order_updated(self, order, remote):
        """Called on every later import of an order already in Odoo."""
        if order.state == 'cancel' or order.locked:
            return
        shipped = order.picking_ids.filtered(lambda p: p.state == 'done') if 'picking_ids' in order._fields else []
        if shipped:
            return
        if self.order_update_shipping:
            self._woo_update_order_shipping(order, remote)
        if self.order_update_lines:
            self._woo_update_order_lines(order, remote)

    def _woo_update_order_shipping(self, order, remote):
        address = self._woo_delivery_address(order.partner_id, remote.get('shipping') or {})
        if address and address != order.partner_shipping_id:
            order.partner_shipping_id = address
            text = ', '.join(filter(None, [address.street, address.street2, address.city,
                                           address.zip, address.country_id.name]))
            order.message_post(body=_('Shipping address changed on the shop: %s.', text))

    def _woo_update_order_lines(self, order, remote):
        """Make the order's product lines match the shop order's items, line
        by line (each line remembers its shop line id)."""
        lines = order.order_line.filtered('ecommerce_line_id')
        if not lines:
            return      # imported before lines carried their shop id
        by_id = {line.ecommerce_line_id: line for line in lines}
        changes, commands = [], []
        seen = set()
        for item in remote.get('line_items') or []:
            key = str(item.get('id'))
            seen.add(key)
            qty = self._to_float(item.get('quantity')) or 0.0
            price = self._line_unit_price(item)
            line = by_id.get(key)
            if line:
                if line.product_uom_qty != qty or abs(line.price_unit - price) > 0.0001:
                    commands.append((1, line.id, {'product_uom_qty': qty, 'price_unit': price}))
                    changes.append(_('%(product)s: %(old)s → %(new)s', product=line.product_id.display_name,
                                     old=line.product_uom_qty, new=qty))
                continue
            product = self._woo_line_product(item)
            if not product:
                continue
            commands.append((0, 0, self._woo_product_order_line_values(item, product)))
            changes.append(_('added %(qty)s × %(product)s', qty=qty, product=product.display_name))
        for key, line in by_id.items():
            if key in seen or not line.product_uom_qty:
                continue
            # A confirmed order's line cannot be deleted: it goes to zero.
            if order.state == 'sale':
                commands.append((1, line.id, {'product_uom_qty': 0.0}))
            else:
                commands.append((2, line.id))
            changes.append(_('removed %s', line.product_id.display_name))
        if commands:
            order.write({'order_line': commands})
            order.message_post(body=_('Items changed on the shop: %s.', '; '.join(changes)))

    def _woo_product_order_line_values(self, line, product):
        values = super()._woo_product_order_line_values(line, product)
        if line.get('id'):
            values['ecommerce_line_id'] = str(line['id'])
        return values

    def _woo_check_order_total(self, order, remote):
        was = order.ecommerce_total_mismatch
        super()._woo_check_order_total(order, remote)
        if order.ecommerce_total_mismatch and not was:
            order.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=(self.responsible_user_id or self.env.user).id,
                summary=_('Shop total does not match'),
                note=_('The total of shop order %(ref)s differs from the Odoo order. Check '
                       'its shipping, fees, coupons and taxes.', ref=remote.get('number') or remote.get('id')))

    # -------------------------------------------------------------- customers --
    def _woo_meta(self, remote, key):
        for item in remote.get('meta_data') or []:
            if item.get('key') == key:
                return item.get('value')
        return None

    def _woo_order_vat(self, partner, remote):
        if not self.vat_meta_key or not partner:
            return
        vat = self._woo_meta(remote, self.vat_meta_key)
        target = partner.commercial_partner_id
        if vat and not target.vat:
            try:
                with self.env.cr.savepoint():
                    target.vat = str(vat).strip()
            except Exception as exc:  # noqa: BLE001 - a malformed VAT must not block the order
                _logger.info('VAT %s from the shop rejected for %s: %s', vat, target.name, exc)

    def _woo_find_partner(self, email=None, phone=None, country=None, name=None, city=None):
        """An existing contact for a shop customer, by the shop's matching rule."""
        Partner = self.env['res.partner']
        if email:
            partner = Partner.search([('email', '=ilike', email)], limit=1)
            if partner:
                return partner
        if self.customer_match in ('email_phone', 'email_phone_name') and phone:
            sanitized = Partner._phone_format(number=phone, country=country or False, raise_exception=False)
            if sanitized:
                partner = Partner.search([('phone_sanitized', '=', sanitized)], limit=1)
                if partner:
                    return partner
        if self.customer_match == 'email_phone_name' and name and city:
            partner = Partner.search([('name', '=ilike', name), ('city', '=ilike', city),
                                      ('is_company', '=', False)], limit=1)
            if partner:
                return partner
        return Partner.browse()

    def _woo_company_parent(self, company_name):
        Partner = self.env['res.partner']
        company = Partner.search([('name', '=ilike', company_name), ('parent_id', '=', False),
                                  ('child_ids', '!=', False)], limit=1) \
            or Partner.search([('name', '=ilike', company_name), ('is_company', '=', True)], limit=1)
        if company:
            return company
        values = {'name': company_name, 'customer_rank': 1}
        if not Partner._fields['is_company'].compute:   # Odoo 20 computes it (no parent + a VAT)
            values['is_company'] = True
        return Partner.create(values)

    def _woo_customer_values(self, remote):
        values = super()._woo_customer_values(remote)
        company_name = ((remote.get('billing') or {}).get('company') or '').strip()
        if self.customer_company_contacts:
            # The person stays a person; the company becomes its parent.
            values.pop('company_type', None)
            if not self.env['res.partner']._fields['is_company'].compute:
                values['is_company'] = False
            if company_name and values.get('name') != company_name:
                values['parent_id'] = self._woo_company_parent(company_name).id
        return values

    def _woo_import_customer_record(self, remote):
        binding = self.env['dotbd.ecommerce.binding'].find_odoo_record(self, 'res.partner', remote['id'])
        if not binding:
            billing = remote.get('billing') or {}
            name = ' '.join(filter(None, [remote.get('first_name'), remote.get('last_name')])).strip()
            partner = self._woo_find_partner(
                email=remote.get('email') or billing.get('email'), phone=billing.get('phone'),
                country=self._find_country(billing.get('country')), name=name, city=billing.get('city'))
            if partner:
                # Bind the contact that already exists (a guest order, an
                # earlier import) instead of creating a duplicate.
                self.env['dotbd.ecommerce.binding'].bind(self, partner, remote['id'],
                                                         external_ref=remote.get('email'))
        outcome = super()._woo_import_customer_record(remote)
        partner = self.env['dotbd.ecommerce.binding'].find_odoo_record(self, 'res.partner', remote['id'])
        self._woo_order_vat(partner, remote)
        return outcome

    def _woo_order_partner_lookup(self, remote):
        billing = remote.get('billing') or {}
        name = ' '.join(filter(None, [billing.get('first_name'), billing.get('last_name')])).strip()
        return self._woo_find_partner(
            email=billing.get('email'), phone=billing.get('phone'),
            country=self._find_country(billing.get('country')), name=name, city=billing.get('city'))

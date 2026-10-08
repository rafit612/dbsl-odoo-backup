# -*- coding: utf-8 -*-
"""Readable quotation lifecycle audit notes in the order chatter."""

from markupsafe import Markup, escape

from odoo import api, models, _


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dotbd_voip_post_lifecycle_note(self, title):
        for order in self:
            rows = []
            for line in order.order_line.filtered(lambda item: not item.display_type):
                rows.append(Markup('<li>%s × %s — %s</li>') % (
                    escape(f'{line.product_uom_qty:g} {line.product_uom_id.name}'),
                    escape(line.product_id.display_name),
                    escape(order.currency_id.format(line.price_total)),
                ))
            details = Markup('<ul>%s</ul>') % Markup('').join(rows) if rows else Markup('')
            body = Markup('<p><strong>%s</strong> — %s</p>%s<p>%s: %s</p>') % (
                escape(_('Sales document')), escape(title), details,
                escape(_('Total')), escape(order.currency_id.format(order.amount_total)),
            )
            # ASVS V1.2: escape every record-derived value before composing chatter HTML.
            order.message_post(body=body, message_type='comment', subtype_xmlid='mail.mt_note')

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._dotbd_voip_post_lifecycle_note(_('Quotation created'))
        return orders

    def action_confirm(self):
        orders = self.filtered(lambda order: order.state in ('draft', 'sent'))
        result = super().action_confirm()
        orders._dotbd_voip_post_lifecycle_note(_('Quotation confirmed as a sales order'))
        return result

    def action_cancel(self):
        orders = self.filtered(lambda order: order.state != 'cancel')
        result = super().action_cancel()
        orders._dotbd_voip_post_lifecycle_note(_('Sales document cancelled'))
        return result

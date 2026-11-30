# -*- coding: utf-8 -*-
"""Returns both ways.

* Shopify → Odoo: an open (approved) return on Shopify becomes a return of
  the order's delivery in Odoo, ready to receive, once.
* Odoo → Shopify: a return of a Shopify order's delivery validated in Odoo
  creates the return on Shopify (fulfilled items, quantities), queued.
"""

from odoo import _, fields, models

FULFILLMENT_LINES = """query($id: ID!) { order(id: $id) { fulfillments(first: 20) {
  fulfillmentLineItems(first: 100) { nodes { id quantity lineItem { id } } } } } }"""
REASONS = """query($handles: [String!]) { returnReasonDefinitions(first: 5, handles: $handles) { nodes { id handle } } }"""
# 2026-10: returnCreate takes an @idempotent key (the key is the Odoo return),
# and every line needs a return reason definition (checked live).
RETURN_CREATE_IDEMPOTENT = """mutation($input: ReturnInput!, $key: String!) { returnCreate(returnInput: $input) @idempotent(key: $key) {
  return { id name status } userErrors { field message } } }"""


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    import_returns = fields.Boolean(string='Shopify Returns → Odoo Returns', default=True)
    export_returns = fields.Boolean(string='Odoo Returns → Shopify', default=True)
    return_reason_handle = fields.Char(string='Return Reason on Shopify', default='other-reason',
                                       help="Shopify return reason for returns made in Odoo (its handle, e.g. "
                                            "other-reason, damaged-or-defective, changed-my-mind).")

    def _order_updated(self, order, node):
        super()._order_updated(order, node)
        if self.import_returns:
            self._import_returns(order, node)

    def _import_returns(self, order, node):
        Binding = self.env['dotbd.shopify.binding']
        delivered = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state == 'done')
        if not delivered:
            return
        for ret in (node.get('returns') or {}).get('nodes') or []:
            if ret.get('status') not in ('OPEN', 'CLOSED') or Binding.find(self, 'stock.picking', ret['id']):
                continue
            quantities = {}
            for item in (ret.get('returnLineItems') or {}).get('nodes') or []:
                line_gid = ((item.get('fulfillmentLineItem') or {}).get('lineItem') or {}).get('id')
                if line_gid:
                    quantities[line_gid] = quantities.get(line_gid, 0) + item.get('quantity', 0)
            picking = delivered[-1]
            by_move = {move: quantities.get(move.sale_line_id.shopify_line_gid, 0) for move in picking.move_ids}
            if not any(by_move.values()):
                continue
            returned = self.with_context(shopify_from_store=True)._make_return(picking, by_move)
            Binding.bind(self, returned, ret['id'], ref=ret.get('name'))
            order.message_post(body=_('Return %(name)s on Shopify: %(picking)s to receive.', name=ret.get('name'),
                                      picking=returned.name))

    def _make_return(self, picking, quantities):
        """Return ``quantities`` {delivered move: quantity} of a done
        delivery. Odoo 19 has the return wizard; Odoo 20 dropped it for
        stock.picking._create_return() (then the quantities are set on the
        return's moves)."""
        if 'stock.return.picking' in self.env:
            wizard = self.env['stock.return.picking'].with_context(
                active_id=picking.id, active_ids=picking.ids, active_model='stock.picking').create({})
            for line in wizard.product_return_moves:
                line.quantity = quantities.get(line.move_id, 0)
            return self.env['stock.picking'].browse(wizard.action_create_returns()['res_id'])
        returned = picking._create_return()
        for move in returned.move_ids:
            move.product_uom_qty = quantities.get(move.origin_returned_move_id, 0)
        returned.move_ids.filtered(lambda m: not m.product_uom_qty).unlink()
        returned.action_confirm()
        returned.action_assign()
        return returned

    def _get_job_handlers(self):
        handlers = super()._get_job_handlers()
        handlers['return_export'] = self._job_export_return
        return handlers

    def _job_export_return(self, picking_id):
        picking = self.env['stock.picking'].browse(int(picking_id)).exists()
        Binding = self.env['dotbd.shopify.binding']
        order = picking.sale_id if picking else None
        order_binding = Binding.for_record(self, order) if order else None
        if not order_binding or Binding.for_record(self, picking):
            return None
        client = self._client()
        fulfilled = {}
        for fulfillment in client.query(FULFILLMENT_LINES, {'id': order_binding.shopify_gid})['order']['fulfillments']:
            for item in fulfillment['fulfillmentLineItems']['nodes']:
                fulfilled.setdefault(item['lineItem']['id'], []).append(item)
        reasons = client.query(REASONS, {'handles': [self.return_reason_handle or 'other-reason']})
        reason = ((reasons.get('returnReasonDefinitions') or {}).get('nodes') or [{}])[0].get('id')
        lines = []
        for move in picking.move_ids.filtered(lambda m: m.state == 'done'):
            gid_ = move.origin_returned_move_id.sale_line_id.shopify_line_gid or move.sale_line_id.shopify_line_gid
            remaining = int(move.quantity)
            for item in fulfilled.get(gid_, []):
                take = min(remaining, item['quantity'])
                if take:
                    line = {'fulfillmentLineItemId': item['id'], 'quantity': take,
                            'returnReasonNote': picking.origin or picking.name}
                    if reason:
                        line['returnReasonDefinitionId'] = reason
                    lines.append(line)
                    remaining -= take
        if not lines:
            return None
        variables = {'input': {'orderId': order_binding.shopify_gid, 'returnLineItems': lines},
                     'key': 'odoo-return-%s-%s' % (self.env.cr.dbname, picking.id)}
        result = client.mutate(RETURN_CREATE_IDEMPOTENT, variables, 'returnCreate')
        Binding.bind(self, picking, result['return']['id'], ref=result['return']['name'], direction='export')
        order.message_post(body=_('Return %s created on Shopify.', result['return']['name']))
        return result


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        result = super()._action_done()
        if not self.env.context.get('shopify_from_store'):
            Binding = self.env['dotbd.shopify.binding'].sudo()
            for picking in self.filtered(lambda p: p.picking_type_code == 'incoming' and p.state == 'done'
                                         and p.sale_id.shopify_store_id.export_returns):
                store = picking.sale_id.shopify_store_id
                if not Binding.for_record(store, picking):
                    store._enqueue_outbound('return_export', picking.id, 'returns/create')
        return result


class ShopifyQueueLine(models.Model):
    _inherit = 'dotbd.shopify.queue.line'

    resource = fields.Selection(selection_add=[('return_export', 'Return → Shopify')],
                                ondelete={'return_export': 'cascade'})


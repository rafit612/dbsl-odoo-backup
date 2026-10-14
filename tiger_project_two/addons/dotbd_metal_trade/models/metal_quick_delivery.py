import base64
from datetime import timedelta

import pytz
from collections import defaultdict

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext

from .metal_access import require_feature
from .product import _fmt
from .stock_move import round_count


class MetalQuickDelivery(models.AbstractModel):
    """Data for the Quick Inventory Delivery screen (client 2026-10-13).

    After the seller's quotation is confirmed, the store person finds the delivery by customer, mobile, order or
    delivery number, sees who it is for, chooses where each product leaves from, says what really went out
    (backorder or not) and validates; the invoice of what left is posted for the seller. Returns are as short.

    Stock steps run with the user's own inventory rights. Only the invoice is made with sudo, behind this
    screen's right, like Quick Invoice, because store staff rarely hold accounting rights."""
    _name = 'metal.quick.delivery'
    _description = 'Quick Inventory Delivery'

    def _check(self):
        require_feature(self.env, 'group_quick_delivery', self.env._('Quick Inventory Delivery'))

    # each extra step needs its own right (client 2026-10-13: "if they have the right, they can do it")
    def _can_invoice(self):
        user = self.env.user
        return self.env.su or user.has_group('dotbd_metal_trade.group_quick_invoice') \
            or user.has_group('account.group_account_invoice')

    def _can_see_due(self):
        """The store does not need the customer's due: only a salesperson with the Customer Due right, or an
        administrator, sees it here (client 2026-10-13)."""
        user = self.env.user
        return self.env.su or user.has_group('base.group_system') or (
            user.has_group('dotbd_metal_trade.group_customer_due') and user.has_group('sales_team.group_sale_salesman'))

    def _can_other_warehouse(self):
        return self.env.su or self.env.user.has_group('dotbd_metal_trade.group_source_stock')

    def _company(self):
        return self.env.company

    @api.model
    def bootstrap(self):
        self._check()
        company = self._company()
        return {
            'company': company.display_name,
            'today': str(fields.Date.context_today(self)),
            'warehouses': [{'id': w.id, 'name': w.name, 'code': w.code}
                           for w in self.env['stock.warehouse'].search([('company_id', '=', company.id)])],
            'can_invoice': self._can_invoice(),
            'can_other_warehouse': self._can_other_warehouse(),
        }

    # ------------------------------------------------------------------ the list

    def _state_label(self, picking):
        if picking.state == 'assigned':
            return self.env._('Ready')
        if picking.state == 'done':
            return self.env._('Done')
        return self.env._('Waiting for stock')

    def _card(self, picking):
        # a seller with "own documents only" opens a colleague's delivery too: the order's number and seller
        # are shown under this screen's right
        order = picking.sudo().sale_id
        partner = picking.partner_id.commercial_partner_id
        moves = picking.move_ids.filtered(lambda m: m.state != 'cancel')
        return {
            'id': picking.id, 'name': picking.name, 'state': picking.state, 'state_label': self._state_label(picking),
            'order': order.name or picking.origin or '', 'salesperson': order.user_id.name or '',
            'partner': partner.display_name or '', 'phone': partner.phone or '',
            'warehouse': picking.picking_type_id.warehouse_id.name or '',
            'date': str(fields.Datetime.context_timestamp(self, picking.date_done or picking.scheduled_date).date())
            if (picking.date_done or picking.scheduled_date) else '',
            'kg': _fmt(sum(moves.mapped('product_qty'))),
            'items': picking.mt_count_summary or '',
            'backorder': bool(picking.backorder_id),
        }

    STATUS_FILTERS = ('all', 'ready', 'waiting', 'late', 'today')

    def _day_start_end(self):
        """Today in the user's time zone, as UTC datetimes."""
        start = fields.Datetime.context_timestamp(self, fields.Datetime.now()).replace(
            hour=0, minute=0, second=0, microsecond=0)
        start = start.astimezone(pytz.utc).replace(tzinfo=None)
        return start, start + timedelta(days=1)

    def _status_domain(self, status):
        start, end = self._day_start_end()
        return {
            'ready': [('state', '=', 'assigned')],
            'waiting': [('state', 'in', ('confirmed', 'waiting'))],
            'late': [('scheduled_date', '<', start)],
            'today': [('scheduled_date', '>=', start), ('scheduled_date', '<', end)],
        }.get(status, [])

    @api.model
    def delivery_counts(self, term='', warehouse_id=False):
        """How many deliveries each filter chip holds."""
        self._check()
        base = self._search_domain(term, 'deliver', warehouse_id)
        Picking = self.env['stock.picking']
        return {status: Picking.search_count(base + self._status_domain(status)) for status in self.STATUS_FILTERS}

    def _search_domain(self, term, mode, warehouse_id):
        company = self._company()
        domain = [('company_id', '=', company.id), ('picking_type_code', '=', 'outgoing')]
        if mode == 'return':
            domain.append(('state', '=', 'done'))
        else:
            domain.append(('state', 'in', ('confirmed', 'waiting', 'assigned')))
        if warehouse_id:
            domain.append(('picking_type_id.warehouse_id', '=', int(warehouse_id)))
        term = str(term or '').strip()[:100]
        if term:
            domain += ['|', '|', '|', '|', ('name', 'ilike', term), ('origin', 'ilike', term),
                       ('partner_id.name', 'ilike', term), ('partner_id.phone', 'ilike', term),
                       ('partner_id.commercial_partner_id.name', 'ilike', term)]
        return domain

    @api.model
    def search_deliveries(self, term='', mode='deliver', warehouse_id=False, status='all'):
        """Open deliveries to make — ready to go first, then those waiting for stock, oldest first in each —
        or done deliveries to take goods back from."""
        self._check()
        domain = self._search_domain(term, mode, warehouse_id)
        Picking = self.env['stock.picking']
        if mode == 'return':
            return [self._card(p) for p in Picking.search(domain, order='date_done desc, id desc', limit=60)]
        domain += self._status_domain(status)
        ready = Picking.search(domain + [('state', '=', 'assigned')], order='scheduled_date, id', limit=60)
        waiting = Picking.search(domain + [('state', '!=', 'assigned')], order='scheduled_date, id',
                                 limit=max(60 - len(ready), 0)) if len(ready) < 60 else Picking
        return [self._card(p) for p in ready | waiting]

    # ------------------------------------------------------------------ one delivery

    def _picking(self, picking_id, state=None):
        picking = self.env['stock.picking'].browse(int(picking_id or 0)).exists()
        if not picking or picking.company_id != self._company() or picking.picking_type_code != 'outgoing':
            raise UserError(self.env._('This delivery is not available.'))
        if state == 'open' and picking.state in ('done', 'cancel', 'draft'):
            raise UserError(self.env._('%s is already %s.', picking.name, self._state_label(picking).lower()))
        if state == 'done' and picking.state != 'done':
            raise UserError(self.env._('Only a done delivery can be returned.'))
        return picking

    def _customer(self, picking):
        partner = picking.partner_id
        company = self._company()
        due = advance = 0.0
        if self._can_see_due():
            amounts = partner.commercial_partner_id.sudo()._mt_receivable_amounts(company, [])
            due, advance = amounts['due'], amounts['advance']
        order = picking.sudo().sale_id
        return {
            'name': partner.commercial_partner_id.display_name or '', 'contact': partner.name or '',
            'phone': partner.phone or partner.commercial_partner_id.phone or '',
            'address': ', '.join(p for p in (partner.street, partner.street2, partner.city) if p),
            'due_text': company.currency_id.format(due) if due else '',
            'advance_text': company.currency_id.format(advance) if advance else '',
            'order': order.name or picking.origin or '', 'order_id': order.id or False,
            'customer_ref': order.client_order_ref or '', 'salesperson': order.user_id.name or '',
            'order_note': html2plaintext(order.note or '')[:300] if order.note else '',
        }

    def _locations(self, move):
        """Where this product can leave from: stores of this warehouse with free kg (what this move already holds
        there counts as free for it), then other warehouses."""
        own = move.picking_id.picking_type_id.warehouse_id
        held = defaultdict(float)
        for line in move.move_line_ids:
            held[line.location_id] += line.quantity_product_uom
        rows = move.product_id._mt_stock_by_location(move.company_id)
        result, seen = [], set()
        for row in rows:
            location = row['location']
            free = row['free'] + held.get(location, 0.0)
            if move.product_id.uom_id.compare(free, 0) <= 0 and location not in held:
                continue
            warehouse = location.warehouse_id
            seen.add(location.id)
            result.append({'id': location.id, 'name': location.complete_name, 'warehouse': warehouse.name or '',
                           'other': bool(warehouse and warehouse != own), 'free': free, 'free_text': _fmt(free),
                           'counts': self._counts_text(row)})
        for location, qty in held.items():
            if location.id not in seen:
                result.append({'id': location.id, 'name': location.complete_name, 'warehouse': own.name or '',
                               'other': False, 'free': qty, 'free_text': _fmt(qty), 'counts': ''})
        if not self._can_other_warehouse():
            result = [r for r in result if not r['other']]
        result.sort(key=lambda r: (r['other'], -r['free']))
        return result

    def _forms(self, move):
        """Every form the store may send it in: the product's own forms (with their weight), the form on the
        order, then the other forms the company uses (a coil can leave as pieces)."""
        own = move.product_id.product_tmpl_id.mt_form_ids
        uoms = own.count_uom_id | move.mt_count_uom_id
        for (uom,) in self.env['metal.product.form'].sudo()._read_group([], ['count_uom_id']):
            uoms |= uom
        return [{'id': uom.id, 'name': uom.name,
                 'weight': own.filtered(lambda f, u=uom: f.count_uom_id == u)[:1].weight or 0.0} for uom in uoms]

    def _lot_options(self, move):
        """Lots of the product with free kg (what this move holds counts), per store, most stock first."""
        held = defaultdict(float)
        for line in move.move_line_ids.filtered('lot_id'):
            held[(line.lot_id.id, line.location_id.id)] += line.quantity_product_uom
        rows = self.env['stock.quant'].sudo()._read_group(
            [('product_id', '=', move.product_id.id), ('company_id', '=', move.company_id.id),
             ('location_id.usage', '=', 'internal'), ('lot_id', '!=', False)],
            ['lot_id', 'location_id'], ['quantity:sum', 'reserved_quantity:sum'])
        options = {}
        for lot, location, quantity, reserved in rows:
            free = (quantity or 0.0) - (reserved or 0.0) + held.get((lot.id, location.id), 0.0)
            if move.product_id.uom_id.compare(free, 0) <= 0:
                continue
            option = options.setdefault(lot.id, {'id': lot.id, 'name': lot.name, 'free': 0.0, 'places': []})
            option['free'] += free
            option['places'].append(location.complete_name)
        result = sorted(options.values(), key=lambda o: -o['free'])[:60]
        for option in result:
            option['free_text'] = _fmt(option['free'])
            option['places'] = ', '.join(option['places'][:3])
        return result

    def _counts_text(self, row):
        counts = row.get('free_counts') or row.get('counts') or {}
        return ', '.join('%s %s' % (_fmt(qty), uom.name) for uom, qty in counts.items() if uom and qty)

    @api.model
    def delivery_detail(self, picking_id):
        self._check()
        picking = self._picking(picking_id, 'open')
        lines = []
        for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            reserved_at = move.move_line_ids.location_id
            forms = move.product_id.product_tmpl_id.mt_form_ids
            lines.append({
                'move_id': move.id, 'product': move.product_id.with_context(display_default_code=False).display_name,
                'code': move.product_id.default_code or '', 'uom': move.product_id.uom_id.name,
                'size': move.mt_size or move.sudo().sale_line_id.mt_size or '',
                'ordered': move.product_qty, 'ordered_text': _fmt(move.product_qty),
                'reserved': move.quantity, 'count': move.mt_count_qty,
                'form_id': move.mt_count_uom_id.id or False, 'form': move.mt_count_uom_id.name or '',
                'forms': self._forms(move),
                'lots': ', '.join(move.move_line_ids.lot_id.mapped('name')),
                # the lot: asked here when the seller did not choose one; required when the stock has none
                'tracked': move.product_id.tracking != 'none',
                'seller_lots': ', '.join(move.sudo().sale_line_id.mt_lot_ids.mapped('name')),
                'lot_missing': move.product_id.tracking != 'none' and bool(
                    move._mt_lines_without_lot() or not move.move_line_ids),
                'no_lot_kg': move._mt_unlabelled_stock() if move.product_id.tracking != 'none' else 0.0,
                'lot_options': self._lot_options(move) if move.product_id.tracking != 'none' else [],
                'location_id': reserved_at.id if len(reserved_at) == 1 else False,
                'locations': self._locations(move),
            })
        order = picking.sudo().sale_id
        can_charge = bool(order) and order.state == 'sale' and (
            self.env.su or self.env.user.has_group('dotbd_metal_trade.group_delivery_charges'))
        return {'card': self._card(picking), 'customer': self._customer(picking), 'lines': lines,
                # charges (labour, transport...) go on the sales order; the invoice is the salesperson's job
                'can_charge': can_charge,
                'charges_on_order': [{'name': line.name, 'amount_text': order.currency_id.format(line.price_subtotal)}
                                     for line in order._mt_charge_lines()] if order else [],
                'currency': {'symbol': picking.company_id.currency_id.symbol,
                             'position': picking.company_id.currency_id.position}}

    # ------------------------------------------------------------------ validate

    def _spread_count(self, move, total):
        """The count the store typed, spread over the move's lines by weight (coils and pieces stay whole)."""
        lines = move.move_line_ids.filtered(lambda l: not l.product_uom_id.is_zero(l.quantity))
        done = sum(lines.mapped('quantity_product_uom'))
        remaining = total
        for index, line in enumerate(lines):
            if index == len(lines) - 1:
                share = max(remaining, 0.0)
            else:
                share = min(round_count(total * line.quantity_product_uom / done, total), max(remaining, 0.0)) if done else 0.0
                remaining -= share
            line.write({'mt_count_qty': share, 'mt_count_uom_id': move.mt_count_uom_id.id or line.mt_count_uom_id.id})

    def _take(self, move, location, qty, count, form_id, size=None, lot=None):
        """Reserve this move at the chosen place and set what really leaves."""
        if form_id and form_id != move.mt_count_uom_id.id:
            move.mt_count_uom_id = form_id
            move.move_line_ids.mt_count_uom_id = form_id
        if size is not None and (size or False) != (move.mt_size or False):
            move.mt_size = size or False
        if location and set(move.move_line_ids.location_id.ids) != {location.id}:
            move._do_unreserve()
            move.location_id = location
            move._action_assign()
        uom = move.product_id.uom_id
        if lot:
            # this lot goes out; stock without a lot gets it when the lot itself does not hold enough
            move._mt_supply_lots(lot)
        move.quantity = uom._compute_quantity(qty, move.product_uom, round=False)
        if lot:
            move._mt_lines_without_lot().lot_id = lot
        move.picked = True
        if count:
            self._spread_count(move, count)

    def _press_validate(self, pickings, backorder):
        """Validate like the store does, answering Odoo's questions with what was chosen on the screen."""
        result = pickings.with_context(mt_lot_asked=True).button_validate()
        for _step in range(4):
            if not isinstance(result, dict) or not result.get('res_model'):
                break
            model, context = result['res_model'], dict(result.get('context') or {}, mt_lot_asked=True)
            if model == 'stock.backorder.confirmation':
                wizard = self.env[model].with_context(**context).create({})
                result = wizard.process() if backorder else wizard.process_cancel_backorder()
            elif model == 'confirm.stock.sms':
                wizard = self.env[model].with_context(**context).create({'pick_ids': [Command.set(pickings.ids)]})
                result = wizard.send_sms()
            elif model == 'metal.lot.choice':
                result = self.env[model].with_context(**context).create({}).action_skip()
            else:
                raise UserError(self.env._('Odoo asks something this screen cannot answer (%s). '
                                           'Open the delivery and validate it there.', result.get('name') or model))

    def _line_lot(self, move, line):
        """The lot chosen or typed for this line on the screen (none: Odoo's own reservation stays)."""
        if move.product_id.tracking == 'none':
            return None
        lot = self.env['stock.lot'].browse(int(line.get('lot_id') or 0)).exists()
        if lot and lot.product_id != move.product_id:
            raise UserError(self.env._('Lot %(lot)s is not a lot of %(product)s.', lot=lot.name,
                                       product=move.product_id.display_name))
        name = str(line.get('lot_name') or '').strip()[:64]
        if not lot and name:
            lot = self.env['stock.lot']._mt_find_or_create(name, move.product_id, move.company_id)
        return lot or None

    def _changes(self, wanted):
        """What the store changed against the order: kg, form, count, size — one row per product. The size and
        the form also go back on the order line, so the invoice carries what really left."""
        rows = []
        for move, w in wanted.items():
            if move.product_id.uom_id.compare(w['qty'], 0) <= 0:
                continue
            parts = []
            if move.product_id.uom_id.compare(w['qty'], move.product_qty) != 0:
                parts.append(self.env._('kg %(old)s → %(new)s', old=_fmt(move.product_qty), new=_fmt(w['qty'])))
            form = self.env['uom.uom'].browse(w['form_id']) if w['form_id'] else move.mt_count_uom_id
            if w['form_id'] and form != move.mt_count_uom_id:
                parts.append(self.env._('form %(old)s → %(new)s', old=move.mt_count_uom_id.name or '—', new=form.name))
            if w['count'] and round(w['count'], 4) != round(move.mt_count_qty, 4):
                parts.append(self.env._('count %(old)s → %(new)s', old=_fmt(move.mt_count_qty), new=_fmt(w['count'])))
            sale_line = move.sudo().sale_line_id
            old_size = move.mt_size or sale_line.mt_size or ''
            if w['size'] is not None and (w['size'] or '') != old_size:
                parts.append(self.env._('size "%(old)s" → "%(new)s"', old=old_size or '—', new=w['size'] or '—'))
                if sale_line:
                    sale_line.mt_size = w['size'] or False
            if w['form_id'] and form != move.mt_count_uom_id and sale_line:
                sale_line.mt_count_uom_id = form
            if w.get('lot') and move.move_line_ids.lot_id != w['lot']:
                parts.append(self.env._('lot %(old)s → %(new)s',
                                        old=', '.join(move.move_line_ids.lot_id.mapped('name')) or '—', new=w['lot'].name))
            if parts:
                rows.append((move.product_id.display_name, parts))
        return rows

    def _post_changes(self, pickings, order, changes):
        items = Markup('').join(Markup('<li><b>%s</b>: %s</li>') % (name, ', '.join(parts)) for name, parts in changes)
        body = Markup('<p>%s</p><ul>%s</ul>') % (
            self.env._('Changed at delivery on the Quick Inventory Delivery screen by %s:', self.env.user.name), items)
        for picking in pickings:
            picking.message_post(body=body)
        if order:
            order.sudo().message_post(body=Markup('%s %s') % (body, Markup('<p>(%s)</p>') % ', '.join(pickings.mapped('name'))))

    @api.model
    def validate_delivery(self, picking_id, lines, backorder=True, make_invoice=False, charges=None):
        """lines: [{move_id, location_id, qty, count_qty, form_id}] — what leaves, from where.

        A line taken from another warehouse leaves on its own delivery of that warehouse (the module's
        "ship directly from the other warehouse"); the rest of the order stays on this one."""
        self._check()
        picking = self._picking(picking_id, 'open')
        order = picking.sale_id
        wanted = {}
        for line in lines or []:
            move = picking.move_ids.filtered(lambda m, mid=int(line.get('move_id') or 0): m.id == mid)
            if not move or move.state in ('done', 'cancel'):
                continue
            qty = max(float(line.get('qty') or 0.0), 0.0)
            location = self.env['stock.location'].browse(int(line.get('location_id') or 0)).exists()
            if location and (location.usage != 'internal' or location.company_id != picking.company_id):
                raise UserError(self.env._('%s is not a store of this company.', location.display_name))
            wanted[move] = {'qty': qty, 'location': location, 'count': max(float(line.get('count_qty') or 0.0), 0.0),
                            'form_id': int(line.get('form_id') or 0) or False,
                            'size': str(line.get('size') or '').strip()[:60] if 'size' in line else None,
                            'lot': self._line_lot(move, line)}
        if not any(move.product_id.uom_id.compare(w['qty'], 0) > 0 for move, w in wanted.items()):
            raise UserError(self.env._('Type how much leaves on at least one line.'))

        changes = self._changes(wanted)
        own = picking.picking_type_id.warehouse_id
        done = self.env['stock.picking']
        # lines that leave from another warehouse: their own delivery there, validated right away
        elsewhere = defaultdict(list)
        for move, w in wanted.items():
            warehouse = w['location'].warehouse_id
            if w['qty'] > 0 and warehouse and warehouse != own:
                elsewhere[warehouse].append(move)
        if elsewhere:
            require_feature(self.env, 'group_source_stock', self.env._('Stock from Other Warehouse'))
        for warehouse, moves in elsewhere.items():
            wizard = self.env['metal.source.wizard'].with_context(default_picking_id=picking.id).create({
                'picking_id': picking.id, 'mode': 'direct', 'line_ids': [Command.clear()] + [Command.create({
                    'move_id': move.id, 'source_warehouse_id': warehouse.id, 'qty': min(wanted[move]['qty'], move.product_qty),
                    'count_qty': wanted[move]['count']}) for move in moves]})
            split = wizard._create_direct(warehouse, wizard.line_ids)
            for new_move in split.move_ids:
                w = wanted[next(m for m in moves if m.sale_line_id == new_move.sale_line_id and m.product_id == new_move.product_id)]
                self._take(new_move, w['location'], w['qty'], w['count'], w['form_id'], w['size'], w['lot'])
            split._mt_missing_lot_error()
            self._press_validate(split, backorder=False)
            split.message_post(body=self.env._('Delivered from %(warehouse)s on the Quick Inventory Delivery screen by %(user)s.',
                                               warehouse=warehouse.name, user=self.env.user.name))
            picking.message_post(body=Markup('%s <a href="#" data-oe-model="stock.picking" data-oe-id="%s">%s</a>') % (
                self.env._('Part of this delivery left from %s:', warehouse.name), split.id, split.name))
            done |= split
            for move in moves:
                wanted.pop(move, None)

        # the rest leaves from this warehouse
        remaining = picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        if any(move.product_id.uom_id.compare(w['qty'], 0) > 0 for move, w in wanted.items() if move in remaining):
            for move in remaining:
                w = wanted.get(move)
                if w and move.product_id.uom_id.compare(w['qty'], 0) > 0:
                    self._take(move, w['location'], w['qty'], w['count'], w['form_id'], w['size'], w['lot'])
                else:
                    move.quantity = 0.0
                    move.picked = False
            picking._mt_missing_lot_error()
            self._press_validate(picking, backorder)
            picking.message_post(body=self.env._('Validated on the Quick Inventory Delivery screen by %(user)s (%(choice)s).',
                                                 user=self.env.user.name,
                                                 choice=self.env._('rest kept as a backorder') if backorder
                                                 else self.env._('no backorder for the rest')))
            done |= picking
        elif not backorder and remaining and picking.state not in ('done', 'cancel'):
            # everything left from other warehouses and the customer takes nothing more
            picking.action_cancel()
            picking.message_post(body=self.env._('Rest cancelled on the Quick Inventory Delivery screen by %s.', self.env.user.name))

        if changes:
            self._post_changes(picking | done, order, changes)
        result_charges = []
        if charges and order and any(float(c.get('amount') or 0.0) > 0 for c in charges):
            require_feature(self.env, 'group_delivery_charges', self.env._('Delivery Charges'))
            added = order._mt_add_charges(charges, done[:1] or picking)
            result_charges = [{'name': line.name, 'amount_text': order.currency_id.format(line.price_subtotal)}
                              for line in added]
        result = {'charges': result_charges,
                  'pickings': [{'id': p.id, 'name': p.name} for p in done if p.state == 'done'],
                  'backorders': [{'id': b.id, 'name': b.name} for b in done.backorder_ids], 'invoice': False,
                  'invoice_error': ''}
        if make_invoice and order and not self._can_invoice():
            result['invoice_error'] = self.env._(
                'You do not have the invoice right; the salesperson or accounts invoice it from Quick Invoice.')
        elif make_invoice and order:
            try:
                with self.env.cr.savepoint():
                    invoice = self.env['metal.quick.invoice'].sudo()._invoice_order(
                        order.sudo(), 'delivered', self.env._('Quick Inventory Delivery'))
                result['invoice'] = {'id': invoice.id, 'name': invoice.name,
                                     'amount_text': invoice.currency_id.format(invoice.amount_total)}
                for p in done:
                    p.message_post(body=self.env._('Invoice %s posted for what left.', invoice.name))
            except UserError as error:
                result['invoice_error'] = str(error.args[0] if error.args else error)
        return result

    # ------------------------------------------------------------------ returns

    @api.model
    def return_detail(self, picking_id):
        self._check()
        picking = self._picking(picking_id, 'done')
        returned = defaultdict(float)
        for ret in picking.return_ids.filtered(lambda r: r.state != 'cancel'):
            for move in ret.move_ids.filtered(lambda m: m.state != 'cancel'):
                returned[move.origin_returned_move_id.id] += move.product_qty
        lines = []
        for move in picking.move_ids.filtered(lambda m: m.state == 'done'):
            back = returned.get(move.id, 0.0)
            lines.append({
                'move_id': move.id, 'product': move.product_id.with_context(display_default_code=False).display_name,
                'code': move.product_id.default_code or '', 'size': move.mt_size or '',
                'delivered': move.product_qty, 'delivered_text': _fmt(move.product_qty),
                'returned_text': _fmt(back), 'returnable': max(move.product_qty - back, 0.0),
                'count': move.mt_count_qty, 'form': move.mt_count_uom_id.name or '',
                'lots': ', '.join(move.move_line_ids.lot_id.mapped('name')),
            })
        return {'card': self._card(picking), 'customer': self._customer(picking), 'lines': lines}

    @api.model
    def validate_return(self, picking_id, lines):
        """lines: [{move_id, qty, count_qty}] — what the customer brought back, received at once."""
        self._check()
        picking = self._picking(picking_id, 'done')
        wanted = {int(l.get('move_id') or 0): (max(float(l.get('qty') or 0.0), 0.0), max(float(l.get('count_qty') or 0.0), 0.0))
                  for l in lines or []}
        if not any(qty > 0 for qty, _count in wanted.values()):
            raise UserError(self.env._('Type the kg that came back on at least one line.'))
        wizard = self.env['stock.return.picking'].with_context(
            active_id=picking.id, active_ids=picking.ids, active_model='stock.picking').create({})
        for line in wizard.product_return_moves:
            qty, _count = wanted.get(line.move_id.id, (0.0, 0.0))
            if line.move_id.product_id.uom_id.compare(qty, line.move_id.product_qty) > 0:
                raise UserError(self.env._('More than was delivered cannot come back (%s).', line.product_id.display_name))
            line.quantity = qty
        returned = self.env['stock.picking'].browse(wizard.action_create_returns()['res_id'])
        for move in returned.move_ids:
            qty, count = wanted.get(move.origin_returned_move_id.id, (0.0, 0.0))
            if move.product_id.uom_id.compare(qty, 0) <= 0:
                continue
            if not move.move_line_ids:
                move._action_assign()
            move.quantity = move.product_id.uom_id._compute_quantity(qty, move.product_uom, round=False)
            move.picked = True
            if count:
                move.mt_count_uom_id = move.mt_count_uom_id or move.origin_returned_move_id.mt_count_uom_id
                self._spread_count(move, count)
        self._press_validate(returned, backorder=False)
        returned.message_post(body=self.env._('Received on the Quick Inventory Delivery screen by %s.', self.env.user.name))
        return {'id': returned.id, 'name': returned.name, 'order_id': picking.sale_id.id or False,
                'order': picking.sudo().sale_id.name or '',
                'can_adjust': bool(picking.sale_id) and self.env.user.has_group('dotbd_metal_trade.group_return_adjust')}

    # ------------------------------------------------------------------ documents

    @api.model
    def document_action(self, kind, record_id):
        """Print the delivery slip or the invoice, or open the delivery, the order or the return decision."""
        self._check()
        record_id = int(record_id or 0)
        if kind == 'print_delivery':
            return self.env.ref('stock.action_report_delivery').report_action(self.env['stock.picking'].browse(record_id))
        if kind == 'print_invoice':
            if not self._can_invoice():
                raise AccessError(self.env._('Printing invoices needs the Quick Invoice or the Invoicing right.'))
            # store staff seldom read invoices: the PDF is made here and handed over as a file
            invoice = self.env['account.move'].sudo().browse(record_id).exists()
            if not invoice or invoice.company_id != self._company() or invoice.move_type != 'out_invoice':
                raise UserError(self.env._('This invoice is not available.'))
            pdf, _kind = self.env['ir.actions.report'].sudo()._render_qweb_pdf('account.account_invoices', invoice.ids)
            attachment = self.env['ir.attachment'].sudo().create({
                'name': '%s.pdf' % invoice.name.replace('/', '_'), 'type': 'binary', 'datas': base64.b64encode(pdf),
                'mimetype': 'application/pdf', 'public': False,  # no record: only its maker (and the token) opens it
            })
            return {'type': 'ir.actions.act_url', 'target': 'new',
                    'url': '/web/content/%s?download=true&access_token=%s' % (attachment.id, attachment.generate_access_token()[0])}
        if kind == 'open_picking':
            return {'type': 'ir.actions.act_window', 'res_model': 'stock.picking', 'res_id': record_id,
                    'views': [(False, 'form')], 'target': 'current'}
        if kind == 'adjust_return':
            return self.env['sale.order'].browse(record_id).action_mt_adjust_returns()
        raise UserError(self.env._('Unknown action.'))

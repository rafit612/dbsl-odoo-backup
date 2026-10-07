from collections import defaultdict

from odoo import models
from odoo.exceptions import UserError


def _mt_label_lines(packings):
    return packings.line_ids.sorted(lambda l: (l.packing_id.date, l.packing_id.id, l.sequence, l.id))


def _mt_print_labels(packings):
    """The stickers of every coil and crate of these shipping lists, six to an A4 page."""
    lines = _mt_label_lines(packings)
    if not lines:
        raise UserError(packings.env._("Enter the coils and crates of the shipping list first."))
    return packings.env.ref('dotbd_metal_trade.action_report_metal_coil_labels').report_action(lines)


class MetalLcShipment(models.Model):
    _inherit = 'metal.lc.shipment'

    def action_mt_print_labels(self):
        return _mt_print_labels(self.env['metal.packing.list'].search([('shipment_id', 'in', self.ids)]))


class MetalPackingList(models.Model):
    _inherit = 'metal.packing.list'

    def _mt_print_number(self, value, digits=3, blank_zero=False):
        """Format a report quantity with grouping separators."""
        if blank_zero and not value:
            return ''
        return ('{:,.%df}' % digits).format(value or 0.0)

    def _mt_print_product_attributes(self, product):
        """Return the metal attributes selected on a product variant."""
        result = {'grade': '', 'finish': '', 'size': ''}
        if not product:
            return result
        for value in product.product_template_attribute_value_ids:
            attribute = (value.attribute_id.name or '').strip().lower()
            text = (value.name or '').strip()
            if not text:
                continue
            if 'grade' in attribute:
                result['grade'] = text
            elif 'finish' in attribute or 'surface' in attribute:
                result['finish'] = text
            elif 'size' in attribute or 'thickness' in attribute:
                result['size'] = text
        return result

    def _mt_print_product_label(self, product):
        """Put the short code before the product name."""
        if not product:
            return ''
        name = product.with_context(display_default_code=False).display_name or ''
        return '%s - %s' % (product.default_code, name) if product.default_code else name

    def _mt_print_container_count(self):
        """Count distinct non-empty containers on the list."""
        self.ensure_one()
        return len({(line.container or '').strip() for line in self.line_ids if (line.container or '').strip()})

    def _mt_print_commercial_invoice(self):
        """Build commercial-invoice rows and order-part subtotals."""
        self.ensure_one()
        goods_rows = []
        categories = []
        multiple_orders = len(self.goods_ids.purchase_id) > 1
        number = 0
        grouped = defaultdict(list)
        for goods in self.goods_ids.sorted(lambda row: (
                row.purchase_id.name or '', row.letter or '', row.sequence, row.id)):
            grouped[(goods.purchase_id, goods.letter or '')].append(goods)

        total_kg = 0.0
        total_amount = 0.0
        for (order, letter), part_goods in grouped.items():
            part_kg = 0.0
            part_amount = 0.0
            for goods in part_goods:
                number += 1
                product = goods.product_id
                attributes = self._mt_print_product_attributes(product)
                coils = self.line_ids.filtered(lambda line: line.purchase_line_id == goods.purchase_line_id)
                sizes = {(line.size or '').strip() for line in coils if (line.size or '').strip()}
                quantity_kg = sum(coils.mapped('net_weight')) if coils else goods.sent_qty
                unit_price_mt = goods.purchase_line_id.price_unit * 1000.0
                amount = quantity_kg * goods.purchase_line_id.price_unit
                grade_surface = ' / '.join(filter(None, (attributes['grade'], attributes['finish'])))
                category = product.categ_id.name or ''
                if category and category not in categories:
                    categories.append(category)
                goods_rows.append({
                    'kind': 'goods',
                    'number': number,
                    'grade_surface': grade_surface or self._mt_print_product_label(product),
                    'size': next(iter(sizes)) if len(sizes) == 1 else attributes['size'],
                    'quantity_mt': quantity_kg / 1000.0,
                    'quantity_text': self._mt_print_number(quantity_kg / 1000.0),
                    'unit_price_mt': unit_price_mt,
                    'amount': amount,
                })
                part_kg += quantity_kg
                part_amount += amount
            total_kg += part_kg
            total_amount += part_amount
            if multiple_orders:
                goods_rows.append({
                    'kind': 'subtotal',
                    'label': '%s%s' % (order.name or '', letter),
                    'quantity_mt': part_kg / 1000.0,
                    'quantity_text': self._mt_print_number(part_kg / 1000.0),
                    'amount': part_amount,
                })

        average_price_mt = total_amount / (total_kg / 1000.0) if total_kg else 0.0
        currency_label = self.currency_id.name or self.currency_id.symbol or ''
        return {
            'commodity': ', '.join(categories) or 'Goods',
            'rows': goods_rows,
            'total_mt': total_kg / 1000.0,
            'total_text': self._mt_print_number(total_kg / 1000.0),
            'total_amount': total_amount,
            'container_count': self._mt_print_container_count(),
            'net_weight_text': self._mt_print_number(sum(self.line_ids.mapped('net_weight')), 2),
            'gross_weight_text': self._mt_print_number(sum(self.line_ids.mapped('gross_weight')), 2),
            'coil_count': len(self.line_ids),
            'lc_price_label': 'LC PAYMENT %s %s*MT' % (currency_label, self._mt_print_number(average_price_mt, 2)),
        }

    def _mt_print_payments(self):
        """Payment rows: amount in the list's currency, the rate it was paid at, and the company-currency amount."""
        self.ensure_one()
        lc_company = self.lc_paid_fc * self.lc_rate
        tt_company = self.tt_paid_fc * self.tt_rate
        return [
            {'label': 'LC PAYMENT', 'amount': self.lc_paid_fc, 'rate': self.lc_rate, 'company': lc_company},
            {'label': 'TT BALANCE', 'amount': self.tt_balance_fc, 'rate': 0.0, 'company': 0.0},
            {'label': 'TT PAID', 'amount': self.tt_paid_fc, 'rate': self.tt_rate, 'company': tt_company},
            {'label': 'STILL DUE', 'amount': self.due_fc, 'rate': 0.0, 'company': 0.0},
            {'label': 'TOTAL PAID', 'amount': self.lc_paid_fc + self.tt_paid_fc, 'rate': self.blended_rate,
             'company': self.paid_amount, 'total': True},
        ]

    def action_mt_print_labels(self):
        return _mt_print_labels(self)

    def _mt_print_packing_list(self):
        """Build coil rows grouped and subtotalled by container."""
        self.ensure_one()
        groups = []
        lines_by_container = defaultdict(list)
        for line in self.line_ids.sorted(lambda row: (row.sequence, row.id)):
            lines_by_container[(line.container or '').strip()].append(line)

        totals = defaultdict(float)
        total_count = 0
        for index, (container, lines) in enumerate(lines_by_container.items(), start=1):
            rows = []
            subtotal = defaultdict(float)
            previous_product = False
            for line in lines:
                if line.product_id != previous_product:
                    rows.append({'kind': 'product', 'label': self._mt_print_product_label(line.product_id)})
                    previous_product = line.product_id
                values = {
                    'net_weight': line.net_weight,
                    'gross_weight': line.gross_weight,
                    'approx_kg': line.approx_kg,
                    'bl_net_weight': line.bl_net_weight,
                    'bl_gross_weight': line.bl_gross_weight,
                }
                rows.append({
                    'kind': 'coil',
                    'number': line.number,
                    'surface': line.surface or self._mt_print_product_label(line.product_id),
                    'size': line.size or '',
                    'net_weight_text': self._mt_print_number(line.net_weight, 2, True),
                    'gross_weight_text': self._mt_print_number(line.gross_weight, 2, True),
                    'thickness_width': line.thickness_width or '',
                    'approx_kg_text': self._mt_print_number(line.approx_kg, 2, True),
                    'label_no': line.label_no or '',
                    'bl_net_weight_text': self._mt_print_number(line.bl_net_weight, 2, True),
                    'bl_gross_weight_text': self._mt_print_number(line.bl_gross_weight, 2, True),
                })
                total_count += 1
                for key, value in values.items():
                    subtotal[key] += value
                    totals[key] += value
            groups.append({
                'index': index,
                'container': container,
                'rows': rows,
                'count': len(lines),
                'subtotal': {key + '_text': self._mt_print_number(value, 2, True)
                             for key, value in subtotal.items()},
            })
        return {
            'groups': groups,
            'container_count': self._mt_print_container_count(),
            'total_count': total_count,
            'totals': {
                key + '_text': self._mt_print_number(totals[key], 2, True)
                for key in ('net_weight', 'gross_weight', 'approx_kg', 'bl_net_weight', 'bl_gross_weight')
            },
        }


class MetalLc(models.Model):
    _inherit = 'metal.lc'

    def _mt_print_shipping_lists(self, report):
        """Print one document for every shipping list under the LC."""
        self.ensure_one()
        packings = self.env['metal.packing.list'].search([('lc_id', '=', self.id)], order='date, id')
        if not packings:
            raise UserError(self.env._("No shipping list is under this LC yet."))
        return self.env.ref(report).report_action(packings)

    def action_mt_print_packing_lists(self):
        return self._mt_print_shipping_lists('dotbd_metal_trade.action_report_metal_packing_list')

    def action_mt_print_commercial_invoices(self):
        return self._mt_print_shipping_lists('dotbd_metal_trade.action_report_metal_commercial_invoice')

    def action_mt_print_labels(self):
        return _mt_print_labels(self.env['metal.packing.list'].search([('lc_id', 'in', self.ids)]))

    def _mt_print_tracking_sheet(self):
        """Build the LC order-tracking matrix and shipping-list summary."""
        self.ensure_one()
        Packing = self.env['metal.packing.list']
        packings = Packing.search([('lc_id', '=', self.id)], order='date, id')
        goods = self._mt_goods()
        legacy_orders = self._mt_legacy_orders().filtered(lambda order: order.state in ('purchase', 'done'))
        purchase_lines = goods.purchase_line_id | legacy_orders.order_line.filtered(
            lambda line: line.product_id and not line.display_type)
        purchase_lines = purchase_lines.sorted(lambda line: (
            line.product_id.categ_id.complete_name or '', line.order_id.name or '', line.sequence, line.id))

        columns = []
        for packing in packings:
            vessel = packing.shipment_id.vessel or ''
            bl_number = packing.bl_number or packing.shipment_id.bl_number or ''
            detail = ' / '.join(filter(None, (vessel, bl_number)))
            containers = packing._mt_print_container_count()
            columns.append({
                'packing': packing,
                'name': packing.name or '',
                'fcl': '%sFCL' % containers if containers else '',
                'detail': detail,
            })

        category_groups = []
        current_category = None
        current_rows = []
        totals_by_packing = defaultdict(float)
        total_ordered = 0.0
        total_shipped = 0.0
        for line in purchase_lines:
            category = line.product_id.categ_id.name or 'Goods'
            if current_category is not None and category != current_category:
                category_groups.append({'category': current_category, 'rows': current_rows})
                current_rows = []
            current_category = category
            attributes = Packing._mt_print_product_attributes(line.product_id)
            grade = attributes['grade'] or Packing._mt_print_product_label(line.product_id)
            ordered_kg = line.product_uom_id._compute_quantity(
                line.product_qty, line.product_id.uom_id, round=False)
            shipped_values = []
            shipped_kg = 0.0
            for packing in packings:
                sent_kg = sum(goods.filtered(
                    lambda row: row.packing_id == packing and row.purchase_line_id == line).mapped('sent_qty'))
                shipped_values.append({
                    'quantity_mt': sent_kg / 1000.0,
                    'text': Packing._mt_print_number(sent_kg / 1000.0, 3, True),
                })
                totals_by_packing[packing.id] += sent_kg
                shipped_kg += sent_kg
            current_rows.append({
                'grade': grade,
                'finish': attributes['finish'],
                'size': attributes['size'],
                'ordered_mt': ordered_kg / 1000.0,
                'ordered_text': Packing._mt_print_number(ordered_kg / 1000.0),
                'shipped': shipped_values,
                'total_shipped_mt': shipped_kg / 1000.0,
                'total_shipped_text': Packing._mt_print_number(shipped_kg / 1000.0),
                'balance_mt': (ordered_kg - shipped_kg) / 1000.0,
                'balance_text': Packing._mt_print_number((ordered_kg - shipped_kg) / 1000.0),
            })
            total_ordered += ordered_kg
            total_shipped += shipped_kg
        if current_category is not None:
            category_groups.append({'category': current_category, 'rows': current_rows})

        state_labels = dict(Packing._fields['state'].selection)
        shipping_rows = []
        for packing in packings:
            shipping_rows.append({
                'name': packing.name or '',
                'date': packing.date,
                'state': state_labels.get(packing.state, packing.state or ''),
                'net_weight_text': Packing._mt_print_number(packing.net_weight / 1000.0),
                'invoice_amount': packing.invoice_amount,
                'lc_paid': packing.lc_paid_fc,
                'tt_balance': packing.tt_balance_fc,
                'due': packing.due_fc,
                'currency': packing.currency_id,
            })
        return {
            'columns': columns,
            'commodity_colspan': 6 + len(columns),
            'category_groups': category_groups,
            'total_ordered_text': Packing._mt_print_number(total_ordered / 1000.0),
            'packing_totals': [Packing._mt_print_number(totals_by_packing[column['packing'].id] / 1000.0, 3, True)
                               for column in columns],
            'total_shipped_text': Packing._mt_print_number(total_shipped / 1000.0),
            'balance_text': Packing._mt_print_number((total_ordered - total_shipped) / 1000.0),
            'shipping_rows': shipping_rows,
            'purchase_names': ', '.join(self.all_purchase_ids.sorted('name').mapped('name')),
        }


class MetalPackingListLine(models.Model):
    _inherit = 'metal.packing.list.line'

    def _mt_label_data(self):
        """What is printed on the sticker of one coil or crate, and the text its QR code carries."""
        self.ensure_one()
        packing = self.packing_id
        lot = self.lot_id
        lc = packing.lc_id
        fmt = packing._mt_print_number
        product = packing._mt_print_product_label(self.product_id)
        on_hand = lot.product_qty if lot else 0.0
        cost = lot.avg_cost if lot else 0.0
        currency = lot.company_currency_id or packing.company_currency_id
        values = [
            ('Coil No.', self.label_no or lot.name or ''),
            ('Item', self.item_ref or ''),
            ('Product', product),
            ('N.W (kg)', fmt(self.net_weight, 2)),
            ('G.W (kg)', fmt(self.gross_weight, 2, True)),
            ('Supplier', packing.partner_id.name or ''),
            ('LC', lc.name or ''),
            ('LC Bank Ref.', lc.bank_reference or ''),
            ('Purchase', self.purchase_order_id.name or ''),
            ('Shipment', packing.shipment_id.name or ''),
            ('Shipping List', packing.name or ''),
            ('B/L', self.bl_number or packing.bl_number or ''),
            ('Container', self.container or ''),
            ('On Hand (kg)', fmt(on_hand, 2) if lot else ''),
            ('Cost / kg', '%s %s' % (fmt(cost, 2), currency.name or '') if lot else ''),
        ]
        # the QR stays short (a phone camera reads big squares, and less text gives bigger squares)
        kg = lambda value: ('%.2f' % value).rstrip('0').rstrip('.')  # noqa: E731
        qr = [
            self.label_no or lot.name or '',
            product,
            'NW %s GW %s kg' % (kg(self.net_weight), kg(self.gross_weight)),
            packing.partner_id.name or '',
            ' | '.join(filter(None, ('LC ' + lc.name if lc else '', 'PO ' + (self.purchase_order_id.name or '')))),
            ' | '.join(filter(None, (packing.shipment_id.name, packing.name))),
            ' | '.join(filter(None, (self.bl_number or packing.bl_number, self.container))),
        ]
        if lot:
            qr.append('On hand %s kg | %s %s/kg' % (kg(on_hand), kg(cost), currency.name or ''))
        return {
            'rows': [(label, value) for label, value in values if value],
            'qr': '\n'.join(line for line in qr if line.strip(' |')),
        }

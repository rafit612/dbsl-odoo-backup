"""Packing plan, cartons and the export packing list.

Client blueprint *Detail Garments Development Project*, points 48, 49 and 50. Packing is where a
shipment becomes a customs document: every carton is numbered, weighed and measured, and the packing
list that customs, the freight forwarder and the buyer read is printed from the same numbers.
"""
import base64
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class GarmentPackingPlan(models.Model):
    _name = 'garment.packing.plan'
    _description = 'Packing Plan'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.packing.plan'
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_packing_list'
    _garment_editable_states = ('draft',)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('packed', 'Packed'),
        ('shipped', 'Shipped'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    carton_type_id = fields.Many2one('garment.carton.type', 'Default Carton', tracking=True)
    packing_date = fields.Date('Packing Date', default=fields.Date.context_today)
    shipment_date = fields.Date('Shipment Date')
    export_country_id = fields.Many2one(related='sale_order_id.export_country_id', string='Destination')
    export_reference = fields.Char(related='sale_order_id.export_reference', string='PO #')
    picking_id = fields.Many2one('stock.picking', 'Delivery', copy=False,
                                 domain="[('garment_plan_id', '=', plan_id)]",
                                 help="Delivery this packing list belongs to (point 50).")
    carton_ids = fields.One2many('garment.packing.carton', 'packing_plan_id', 'Cartons', copy=True)
    carton_count = fields.Integer('Number of Cartons', compute='_compute_totals', store=True)
    qty_packed = fields.Float('Pieces Packed', compute='_compute_totals', store=True, digits=(12, 2))
    qty_ordered = fields.Float('Pieces Ordered', compute='_compute_order_quantities', digits=(12, 2))
    qty_balance = fields.Float('To Pack', compute='_compute_order_quantities', digits=(12, 2))
    qty_ready = fields.Float(
        'Ready to Pack', compute='_compute_order_quantities', digits=(12, 2),
        help="Export-ready garments: produced, in the store and in no carton yet.")
    net_kg = fields.Float('Net Weight', compute='_compute_totals', store=True, digits=(12, 3))
    has_cartons_to_weigh = fields.Boolean(compute='_compute_totals', store=True)
    gross_kg = fields.Float('Gross Weight', compute='_compute_totals', store=True, digits=(12, 3))
    cbm = fields.Float('Total CBM', compute='_compute_totals', store=True, digits=(12, 4))
    piece_weight_kg = fields.Float(
        'Weight per Garment (kg)', digits=(12, 3),
        help="Used by Estimate Weights when the garment itself carries no weight. Odoo keeps the weight on "
             "each product variant (colour/size), so one number here is quicker for a whole order.")
    note = fields.Char('Remarks')
    # client, 21 October: assorted cartons by a size and colour ratio, and one weight for every carton
    packing_method = fields.Selection([
        ('solid', 'One colour and size per carton'),
        ('ratio', 'Assorted by ratio'),
    ], 'Packing Method', default='solid', required=True, tracking=True,
        help="Assorted by ratio: every carton holds the mix of the Carton Ratio tab (for example Black S 20, "
             "M 20, L 10, XL 10 and White S 20, M 10, L 20, XL 10). Pieces the ratio cannot fill a whole "
             "carton with are packed one colour and size per carton.")
    # client, 27 October: a 24-piece carton holds one colour's ratio (Black S 4, M 8, L 8, XL 4), the
    # White ratio fills the next carton - not both colours in one 48-piece carton
    ratio_mix = fields.Selection([
        ('colour', 'One colour per carton'),
        ('mixed', 'All colours in one carton'),
    ], 'Ratio Cartons Hold', default='colour', required=True, tracking=True,
        help="One colour per carton: each colour (of each article) is a carton of its own, holding that "
             "colour's sizes in the ratio. All colours in one carton: every carton holds the whole ratio.")
    ratio_line_ids = fields.One2many('garment.packing.ratio', 'packing_plan_id', 'Carton Ratio', copy=True)
    ratio_summary = fields.Char('Ratio Cartons', compute='_compute_ratio')
    ratio_pieces = fields.Float('Pieces per Ratio Carton', compute='_compute_ratio', digits=(12, 2))
    ratio_carton_count = fields.Integer(
        'Ratio Cartons', compute='_compute_ratio',
        help="How many whole cartons the order fills with this ratio. The pieces left over are packed one "
             "colour and size per carton.")
    carton_net_kg = fields.Float(
        'Net Weight per Carton', digits=(12, 3), tracking=True,
        help="Net weight of one full carton. Typed once, it goes to every carton; a carton holding fewer pieces "
             "gets its share by pieces. A carton weighed or changed by hand keeps its own weight.")

    @api.depends('ratio_line_ids.qty_pieces', 'ratio_line_ids.plan_line_id.qty_pcs', 'ratio_mix')
    def _compute_ratio(self):
        for plan in self:
            groups = plan._garment_ratio_groups()
            plan.ratio_carton_count = sum(
                min((int(round(l.plan_line_id.qty_pcs, 6) // l.qty_pieces) for l in lines), default=0)
                for lines in groups.values())
            totals = [sum(lines.mapped('qty_pieces')) for lines in groups.values()]
            # pieces of one ratio carton; cartons of different sizes show the largest
            plan.ratio_pieces = max(totals, default=0.0)
            plan.ratio_summary = "; ".join(
                _("%(group)s: %(pcs)s pcs", group=label, pcs="%g" % total)
                for label, total in zip(groups.keys(), totals)) if plan.ratio_mix == 'colour' else False

    def _garment_ratio_groups(self):
        """The ratio rows of each kind of ratio carton: one group per article and colour, or all of them."""
        self.ensure_one()
        lines = self.ratio_line_ids.filtered(lambda l: l.qty_pieces > 0)
        if self.ratio_mix == 'mixed':
            return {_("All colours"): lines} if lines else {}
        groups = {}
        for line in lines:
            label = "%s %s" % (line.product_tmpl_id.name or '', line.colour_value_id.name or '')
            groups.setdefault(label.strip(), self.env['garment.packing.ratio'])
            groups[label.strip()] |= line
        return groups

    @api.constrains('carton_net_kg')
    def _check_carton_net_kg(self):
        if any(plan.carton_net_kg < 0 for plan in self):
            raise ValidationError(_("The net weight per carton cannot be negative."))

    def _garment_full_pieces(self):
        self.ensure_one()
        if self.packing_method == 'ratio' and self.ratio_pieces:
            if self.ratio_mix == 'colour' and self.carton_type_id.max_pieces:
                return self.carton_type_id.max_pieces
            return self.ratio_pieces
        return self.carton_type_id.max_pieces or 0.0

    def _garment_carton_net(self, pieces, per_carton=None):
        """The common net weight for a carton of `pieces`: a full carton's weight, by pieces for a part carton."""
        self.ensure_one()
        per_carton = self.carton_net_kg if per_carton is None else per_carton
        full = self._garment_full_pieces()
        if not per_carton:
            return 0.0
        return round(per_carton * pieces / full, 3) if full and pieces and pieces < full else per_carton

    def write(self, vals):
        before = {}
        if 'carton_net_kg' in vals:
            before = {plan: {c: plan._garment_carton_net(c.qty_pieces) for c in plan.carton_ids} for plan in self}
        res = super().write(vals)
        for plan, old in before.items():
            # cartons nobody weighed yet, or still on the old common weight, take the new one
            for carton, old_net in old.items():
                if not carton.net_kg or carton._garment_net_kg_is(old_net):
                    carton.net_kg = plan._garment_carton_net(carton.qty_pieces)
        return res

    def _garment_ratio_report(self):
        """Rows of the size and colour ratio packing list: consecutive cartons with the same contents and
        weights make one range (0001 - 0030), one row per article and colour, one column per size."""
        self.ensure_one()
        cartons = self.carton_ids.sorted(lambda c: (c.carton_no or '').zfill(12))
        sizes = cartons.line_ids.size_value_id.sorted(lambda v: (v.sequence, v.id))
        ranges = []
        for carton in cartons:
            key = (tuple(sorted((l.plan_line_id.id, round(l.qty_pieces, 2)) for l in carton.line_ids)),
                   round(carton.net_kg, 3), round(carton.gross_kg, 3), round(carton.cbm, 4))
            if ranges and ranges[-1]['key'] == key:
                ranges[-1]['cartons'] |= carton
            else:
                ranges.append({'key': key, 'cartons': carton})
        result = []
        for group in ranges:
            first, count = group['cartons'][0], len(group['cartons'])
            rows = {}
            for line in first.line_ids:
                row = rows.setdefault((line.product_id.product_tmpl_id, line.colour_value_id), {})
                row[line.size_value_id] = row.get(line.size_value_id, 0.0) + line.qty_pieces
            result.append({
                'from': group['cartons'][0].carton_no, 'to': group['cartons'][-1].carton_no, 'count': count,
                'pcs_per_carton': first.qty_pieces, 'pcs': first.qty_pieces * count,
                'net': first.net_kg, 'gross': first.gross_kg, 'cbm': first.cbm * count,
                'rows': [{'article': article.name, 'colour': colour.name or '', 'sizes': qty,
                          'total': sum(qty.values())}
                         for (article, colour), qty in rows.items()],
            })
        summary = {}
        for line in cartons.line_ids:
            row = summary.setdefault((line.product_id.product_tmpl_id.name, line.colour_value_id.name or ''), {})
            row[line.size_value_id] = row.get(line.size_value_id, 0.0) + line.qty_pieces
        return {'sizes': sizes, 'ranges': result,
                'summary': [{'article': a, 'colour': c, 'sizes': q, 'total': sum(q.values())}
                            for (a, c), q in summary.items()]}

    def _garment_carton_report(self):
        """Rows of the carton-wise packing list (client, 21 October): every carton on its own, with one row
        per article and colour it holds, the sizes as columns."""
        self.ensure_one()
        cartons = self.carton_ids.sorted(lambda c: (c.carton_no or '').zfill(12))
        sizes = cartons.line_ids.size_value_id.sorted(lambda v: (v.sequence, v.id))
        result = []
        for carton in cartons:
            rows = {}
            for line in carton.line_ids:
                row = rows.setdefault((line.product_id.product_tmpl_id, line.colour_value_id), {})
                row[line.size_value_id] = row.get(line.size_value_id, 0.0) + line.qty_pieces
            result.append({
                'carton': carton,
                'rows': [{'article': article.name or '', 'colour': colour.name or '', 'sizes': qty,
                          'total': sum(qty.values())} for (article, colour), qty in rows.items()]
                        or [{'article': '', 'colour': '', 'sizes': {}, 'total': 0.0}],
            })
        return {'sizes': sizes, 'cartons': result}

    def action_print_carton_pdf(self):
        self.ensure_one()
        return self.env.ref('dotbd_garment_planning.action_report_garment_packing_cartons').report_action(self)

    def action_export_excel(self):
        """The three packing reports in one Excel file, one sheet each (client, 22 October): quantities and
        weights are numbers and the totals are formulas, so a small change made in Excel adds up."""
        self.ensure_one()
        import xlsxwriter  # noqa: PLC0415 - an Odoo requirement, imported where it is used like Odoo does
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        title = book.add_format({'bold': True, 'font_size': 14})
        head = book.add_format({'bold': True, 'bg_color': '#E8EEF4', 'border': 1, 'text_wrap': True, 'valign': 'vcenter'})
        cell = book.add_format({'border': 1, 'valign': 'vcenter'})
        num0 = book.add_format({'border': 1, 'num_format': '#,##0', 'valign': 'vcenter'})
        num3 = book.add_format({'border': 1, 'num_format': '#,##0.000', 'valign': 'vcenter'})
        num4 = book.add_format({'border': 1, 'num_format': '0.0000', 'valign': 'vcenter'})
        bold0 = book.add_format({'border': 1, 'bold': True, 'num_format': '#,##0'})
        bold3 = book.add_format({'border': 1, 'bold': True, 'num_format': '#,##0.000'})
        bold4 = book.add_format({'border': 1, 'bold': True, 'num_format': '0.0000'})
        boldt = book.add_format({'border': 1, 'bold': True})

        def col(n):
            return xlsxwriter.utility.xl_col_to_name(n)

        def header_block(sheet, name):
            sheet.write(0, 0, name, title)
            info = [(_("Buyer"), self.partner_id.name or ''), (_("Sales Order"), self.sale_order_id.name or ''),
                    (_("Garment Plan"), self.plan_id.name or ''), (_("PO #"), self.export_reference or ''),
                    (_("Packing List"), self.name or ''), (_("Destination"), self.export_country_id.name or ''),
                    (_("Packing Date"), str(self.packing_date or '')), (_("Shipment Date"), str(self.shipment_date or ''))]
            for i, (label, value) in enumerate(info):
                sheet.write(2 + i % 4, (i // 4) * 3, label, boldt)
                sheet.write(2 + i % 4, (i // 4) * 3 + 1, value)
            return 7

        def merged(sheet, first, last, column, value, fmt):
            if last > first:
                sheet.merge_range(first, column, last, column, value, fmt)
            else:
                sheet.write(first, column, value, fmt)

        cartons = self.carton_ids.sorted(lambda c: (c.carton_no or '').zfill(12))

        # 1. Packing List
        sheet = book.add_worksheet(_("Packing List")[:31])
        row = header_block(sheet, _("PACKING LIST"))
        heads = [_("Carton No."), _("Shipping Mark"), _("Contents (colour / size x pcs)"), _("Pieces"), _("Net KG"),
                 _("Gross KG"), _("L x W x H (cm)"), _("CBM")]
        sheet.write_row(row, 0, heads, head)
        first = row + 1
        for carton in cartons:
            row += 1
            contents = "\n".join("%s%s x %g" % (l.colour_value_id.name or '',
                                                 (" / " + l.size_value_id.name) if l.size_value_id else '', l.qty_pieces)
                                  for l in carton.line_ids)
            sheet.write(row, 0, carton.carton_no or '', cell)
            sheet.write(row, 1, carton.shipping_mark or '', cell)
            sheet.write(row, 2, contents, cell)
            sheet.write_number(row, 3, carton.qty_pieces, num0)
            sheet.write_number(row, 4, carton.net_kg, num3)
            sheet.write_number(row, 5, carton.gross_kg, num3)
            sheet.write(row, 6, "%g x %g x %g" % (carton.length_cm, carton.width_cm, carton.height_cm), cell)
            sheet.write_number(row, 7, carton.cbm, num4)
        row += 1
        sheet.write(row, 0, _("Total - %s cartons", len(cartons)), boldt)
        for c, fmt in ((3, bold0), (4, bold3), (5, bold3), (7, bold4)):
            sheet.write_formula(row, c, "=SUM(%s%d:%s%d)" % (col(c), first + 1, col(c), row), fmt)
        sheet.set_column(0, 1, 14)
        sheet.set_column(2, 2, 34)
        sheet.set_column(3, 7, 13)

        # 2. Size & Colour Ratio
        data = self._garment_ratio_report()
        sizes = data['sizes']
        n = len(sizes)
        sheet = book.add_worksheet(_("Size & Colour Ratio")[:31])
        row = header_block(sheet, _("PACKING LIST - SIZE & COLOUR RATIO"))
        heads = [_("Carton No."), _("Cartons"), _("Article"), _("Colour")] + [s.name for s in sizes] + [
            _("Pcs / Ctn"), _("Total Pcs"), _("N.W. / Ctn"), _("G.W. / Ctn"), _("Total N.W."), _("Total G.W."), _("CBM")]
        sheet.write_row(row, 0, heads, head)
        first = row + 1
        c_pcs = 4 + n
        for rng in data['ranges']:
            start = row + 1
            for item in rng['rows']:
                row += 1
                sheet.write(row, 2, item['article'], cell)
                sheet.write(row, 3, item['colour'], cell)
                for i, size in enumerate(sizes):
                    qty = item['sizes'].get(size)
                    sheet.write(row, 4 + i, qty if qty else '', num0)
            end = row
            label = rng['from'] if rng['count'] == 1 else "%s - %s" % (rng['from'], rng['to'])
            merged(sheet, start, end, 0, label, cell)
            merged(sheet, start, end, 1, rng['count'], num0)
            merged(sheet, start, end, c_pcs, rng['pcs_per_carton'], num0)
            merged(sheet, start, end, c_pcs + 1, rng['pcs'], num0)
            merged(sheet, start, end, c_pcs + 2, rng['net'], num3)
            merged(sheet, start, end, c_pcs + 3, rng['gross'], num3)
            merged(sheet, start, end, c_pcs + 4, rng['net'] * rng['count'], num3)
            merged(sheet, start, end, c_pcs + 5, rng['gross'] * rng['count'], num3)
            merged(sheet, start, end, c_pcs + 6, rng['cbm'], num4)
        row += 1
        sheet.write(row, 0, _("Total"), boldt)
        for c, fmt in ((1, bold0), (c_pcs + 1, bold0), (c_pcs + 4, bold3), (c_pcs + 5, bold3), (c_pcs + 6, bold4)):
            sheet.write_formula(row, c, "=SUM(%s%d:%s%d)" % (col(c), first + 1, col(c), row), fmt)
        row += 2
        sheet.write(row, 0, _("Summary by article, colour and size (pieces)"), boldt)
        row += 1
        sheet.write_row(row, 0, [_("Article"), _("Colour")] + [s.name for s in sizes] + [_("Total")], head)
        sfirst = row + 1
        for item in data['summary']:
            row += 1
            sheet.write(row, 0, item['article'], cell)
            sheet.write(row, 1, item['colour'], cell)
            for i, size in enumerate(sizes):
                sheet.write_number(row, 2 + i, item['sizes'].get(size, 0.0), num0)
            sheet.write_formula(row, 2 + n, "=SUM(%s%d:%s%d)" % (col(2), row + 1, col(1 + n), row + 1), bold0)
        row += 1
        sheet.write(row, 0, _("Total"), boldt)
        for i in range(n + 1):
            sheet.write_formula(row, 2 + i, "=SUM(%s%d:%s%d)" % (col(2 + i), sfirst + 1, col(2 + i), row), bold0)
        sheet.set_column(0, 0, 14)
        sheet.set_column(2, 2, 26)
        sheet.set_column(3, 3, 12)
        sheet.set_column(4, 4 + n + 7, 10)

        # 3. Carton-wise
        data = self._garment_carton_report()
        sizes = data['sizes']
        n = len(sizes)
        sheet = book.add_worksheet(_("Carton-wise")[:31])
        row = header_block(sheet, _("PACKING LIST - CARTON-WISE"))
        heads = [_("Carton No."), _("Article"), _("Colour")] + [s.name for s in sizes] + [
            _("Total Pcs"), _("Net KG"), _("Gross KG"), _("CBM")]
        sheet.write_row(row, 0, heads, head)
        first = row + 1
        c_tot = 3 + n
        for entry in data['cartons']:
            carton = entry['carton']
            start = row + 1
            for item in entry['rows']:
                row += 1
                sheet.write(row, 1, item['article'], cell)
                sheet.write(row, 2, item['colour'], cell)
                for i, size in enumerate(sizes):
                    qty = item['sizes'].get(size)
                    sheet.write(row, 3 + i, qty if qty else '', num0)
            end = row
            merged(sheet, start, end, 0, carton.carton_no or '', cell)
            merged(sheet, start, end, c_tot, carton.qty_pieces, num0)
            merged(sheet, start, end, c_tot + 1, carton.net_kg, num3)
            merged(sheet, start, end, c_tot + 2, carton.gross_kg, num3)
            merged(sheet, start, end, c_tot + 3, carton.cbm, num4)
        row += 1
        sheet.write(row, 0, _("Total"), boldt)
        sheet.write(row, 1, _("%s cartons", len(cartons)), boldt)
        for i in range(n):
            sheet.write_formula(row, 3 + i, "=SUM(%s%d:%s%d)" % (col(3 + i), first + 1, col(3 + i), row), bold0)
        for c, fmt in ((c_tot, bold0), (c_tot + 1, bold3), (c_tot + 2, bold3), (c_tot + 3, bold4)):
            sheet.write_formula(row, c, "=SUM(%s%d:%s%d)" % (col(c), first + 1, col(c), row), fmt)
        sheet.set_column(0, 0, 12)
        sheet.set_column(1, 1, 26)
        sheet.set_column(2, 2, 12)
        sheet.set_column(3, 3 + n + 4, 10)

        book.close()
        filename = "%s.xlsx" % (_("Packing List %s", self.name or '')).replace('/', '-')
        attachment = self.env['ir.attachment'].create({
            'name': filename, 'type': 'binary', 'datas': base64.b64encode(output.getvalue()),
            'res_model': self._name, 'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id,
                'target': 'self'}

    def action_print_ratio_pdf(self):
        self.ensure_one()
        return self.env.ref('dotbd_garment_planning.action_report_garment_packing_ratio').report_action(self)

    def action_load_ratio_lines(self):
        """One ratio row per colour and size of the order, to type the pieces of each in one carton."""
        self.ensure_one()
        self._garment_check_unlocked()
        existing = self.ratio_line_ids.plan_line_id
        self.ratio_line_ids = [fields.Command.create({'plan_line_id': line.id, 'qty_pieces': 0.0})
                               for line in self.plan_id.line_ids - existing]
        return True

    def _garment_ratio_commands(self, lines=None):
        lines = self.ratio_line_ids if lines is None else lines
        return [fields.Command.create({'plan_line_id': r.plan_line_id.id, 'qty_pieces': r.qty_pieces})
                for r in lines if r.qty_pieces > 0]

    def _garment_carton_ratio_lines(self, carton):
        """The ratio rows a ratio carton was made from: its colour's rows, or the whole ratio."""
        groups = self._garment_ratio_groups()
        if self.ratio_mix == 'mixed':
            return next(iter(groups.values()), self.env['garment.packing.ratio'])
        keys = {(l.product_id.product_tmpl_id, l.colour_value_id) for l in carton.line_ids}
        for lines in groups.values():
            if {(l.product_tmpl_id, l.colour_value_id) for l in lines} & keys:
                return lines
        return self.env['garment.packing.ratio']

    def action_apply_ratio(self):
        """Put the current ratio back into every ratio carton that was not changed by hand."""
        self.ensure_one()
        if self.state not in ('draft', 'approved'):
            raise UserError(_("%s is packed already.", self.name))
        cartons = self.carton_ids.filtered(lambda c: c.from_ratio and not c.ratio_edited)
        for carton in cartons:
            old_net = self._garment_carton_net(carton.qty_pieces)
            lines = self._garment_carton_ratio_lines(carton)
            if not lines:
                continue
            carton.line_ids.sudo().with_context(garment_ratio_apply=True).unlink()
            carton.with_context(garment_ratio_apply=True).line_ids = self._garment_ratio_commands(lines)
            if not carton.net_kg or carton._garment_net_kg_is(old_net):
                carton.net_kg = self._garment_carton_net(carton.qty_pieces)
        return self._garment_notify(_("Ratio applied"), _(
            "%(count)s cartons now hold the ratio. Cartons changed by hand kept their own contents.",
            count=len(cartons)), 'success')

    @api.depends('carton_ids.qty_pieces', 'carton_ids.net_kg', 'carton_ids.gross_kg', 'carton_ids.cbm')
    def _compute_totals(self):
        """Stored shipment totals; what is only shown on screen is computed separately (Odoo warns when
        one method feeds both stored and unstored fields)."""
        for plan in self:
            cartons = plan.carton_ids
            plan.carton_count = len(cartons)
            plan.qty_packed = sum(cartons.mapped('qty_pieces'))
            plan.net_kg = sum(cartons.mapped('net_kg'))
            plan.has_cartons_to_weigh = bool(cartons.filtered(lambda c: not c.net_kg))
            plan.gross_kg = sum(cartons.mapped('gross_kg'))
            plan.cbm = sum(cartons.mapped('cbm'))

    @api.depends('plan_id.line_ids.qty_pcs', 'qty_packed')
    def _compute_order_quantities(self):
        for plan in self:
            plan.qty_ordered = sum(plan.plan_id.line_ids.mapped('qty_pcs'))
            plan.qty_balance = max(plan.qty_ordered - plan.qty_packed, 0.0)
            plan.qty_ready = sum(plan.plan_id.line_ids.mapped('qty_ready'))

    def action_generate_cartons(self):
        """Number the cartons the order needs, filled colour by colour and size by size (point 48)."""
        self.ensure_one()
        self._garment_check_unlocked()
        carton_type = self.carton_type_id
        if not carton_type or not carton_type.max_pieces:
            raise UserError(_(
                "Choose a carton with a number of pieces per carton first "
                "(Garments → Configuration → Carton Types)."))
        Carton = self.env['garment.packing.carton']
        ready_before = self.qty_ready
        taken = set(self.carton_ids.mapped('carton_no'))
        number = len(taken)
        created = Carton
        if self.packing_method == 'ratio':
            if not self.ratio_pieces:
                raise UserError(_("Type the pieces of each colour and size in one carton on the Carton Ratio tab."))
            groups = self._garment_ratio_groups()
            too_full = [(label, sum(lines.mapped('qty_pieces'))) for label, lines in groups.items()
                        if sum(lines.mapped('qty_pieces')) > carton_type.max_pieces]
            if too_full:
                raise UserError(_(
                    "%(carton)s holds %(max)s pieces, but the ratio puts %(pcs)s pieces in one carton (%(group)s). "
                    "Make the ratio of each carton add up to %(max)s pieces, or choose One colour per carton.",
                    carton=carton_type.name, max="%g" % carton_type.max_pieces, pcs="%g" % too_full[0][1],
                    group=too_full[0][0]))
            packed = {line: sum(self.carton_ids.line_ids.filtered(lambda c: c.plan_line_id == line).mapped('qty_pieces'))
                      for line in self.ratio_line_ids.plan_line_id}
            for ratio in groups.values():
                count = min((int(round(r.plan_line_id.qty_pcs - packed.get(r.plan_line_id, 0.0), 6) // r.qty_pieces)
                             for r in ratio), default=0)
                pieces = sum(ratio.mapped('qty_pieces'))
                for _i in range(count):
                    number += 1
                    while str(number).zfill(4) in taken:
                        number += 1
                    created |= Carton.with_context(garment_ratio_apply=True).create({
                        'packing_plan_id': self.id,
                        'carton_no': str(number).zfill(4),
                        'carton_type_id': carton_type.id,
                        'from_ratio': True,
                        'net_kg': self._garment_carton_net(pieces),
                        'line_ids': self._garment_ratio_commands(ratio),
                    })
        for line in self.plan_id.line_ids:
            remaining = line.qty_pcs - sum(self.carton_ids.line_ids.filtered(
                lambda c: c.plan_line_id == line).mapped('qty_pieces'))
            while remaining > 0:
                number += 1
                carton_no = str(number).zfill(4)
                if carton_no in taken:
                    continue
                pieces = min(carton_type.max_pieces, remaining)
                created |= Carton.with_context(garment_ratio_apply=True).create({
                    'packing_plan_id': self.id,
                    'carton_no': carton_no,
                    'carton_type_id': carton_type.id,
                    'net_kg': self._garment_carton_net(pieces),
                    'line_ids': [fields.Command.create({
                        'plan_line_id': line.id,
                        'qty_pieces': pieces,
                    })],
                })
                remaining -= pieces
        if not created:
            return self._garment_notify(_("Nothing to pack"), _(
                "Every piece of the order is already in a carton."), 'info')
        message = _("%(count)s cartons of %(type)s. Weigh them on the Cartons tab, then print the packing list "
                    "with the PDF button.", count=len(created), type=carton_type.name)
        packed_now = sum(created.mapped('qty_pieces'))
        if packed_now > ready_before:
            return self._garment_notify(_("Cartons numbered - not all garments are ready"), message + " " + _(
                "Only %(ready)s garments are produced and in the store; these cartons hold %(packed)s.",
                ready="%g" % ready_before, packed="%g" % packed_now), 'warning')
        return self._garment_notify(_("Cartons numbered"), message)

    def action_estimate_weights(self):
        """Fill the net weight of each carton from the garment's own weight, for the cartons not yet weighed.

        The store weighs cartons one by one; this is the first pass so the packing list is complete, and any
        carton can be corrected by hand afterwards.
        """
        self.ensure_one()
        without_weight = self.env['product.product']
        filled = self.env['garment.packing.carton']
        for carton in self.carton_ids.filtered(lambda c: not c.net_kg):
            net = 0.0
            for line in carton.line_ids:
                product = line.product_id
                weight = product.weight or self.piece_weight_kg
                if not weight:
                    without_weight |= product
                net += line.qty_pieces * weight
            if net:
                carton.net_kg = round(net, 3)
                filled |= carton
        if not filled:
            return self._garment_notify(_("Nothing to estimate"), _(
                "Either every carton is weighed already, or the garments have no weight. Type the "
                "Weight per Garment (kg) above, or set it on each product variant "
                "(Inventory → Products → the garment → Variants → tab Inventory → Weight)."),
                'info')
        message = _("%(count)s cartons weighed from the garment weight. Correct any carton by hand — the store's "
                    "scale wins.", count=len(filled))
        if without_weight:
            message += _(" No weight on: %s.", ", ".join(without_weight.mapped('display_name')[:3]))
        return self._garment_notify(_("Weights estimated"), message)

    def action_approve(self):
        self._garment_require_manager()
        for plan in self.filtered(lambda p: p.state == 'draft'):
            if not plan.carton_ids:
                raise UserError(_("Add the cartons of %s first.", plan.name))
            plan.state = 'approved'
        return True

    def action_packed(self):
        for plan in self.filtered(lambda p: p.state in ('draft', 'approved')):
            missing = plan.carton_ids.filtered(lambda c: not c.net_kg)
            if missing:
                raise UserError(_(
                    "Weigh every carton first; carton %s has no net weight.", missing[0].carton_no))
            plan.state = 'packed'
        return True

    def action_shipped(self):
        self.filtered(lambda p: p.state == 'packed').write({'state': 'shipped'})
        return True

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda p: p.state in ('approved', 'packed')).write({'state': 'draft'})

    def action_cancel(self):
        self.write({'state': 'cancel'})


class GarmentPackingCarton(models.Model):
    _name = 'garment.packing.carton'
    _description = 'Packing Carton'
    _order = 'packing_plan_id, carton_no, id'

    name = fields.Char(compute='_compute_name', store=True)
    packing_plan_id = fields.Many2one('garment.packing.plan', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='packing_plan_id.plan_id', store=True)
    company_id = fields.Many2one(related='packing_plan_id.company_id', store=True)
    state = fields.Selection(related='packing_plan_id.state')
    carton_no = fields.Char('Carton No.', required=True)
    carton_type_id = fields.Many2one('garment.carton.type', 'Carton Type')
    line_ids = fields.One2many('garment.packing.carton.line', 'carton_id', 'Contents', copy=True)
    qty_pieces = fields.Float('Pieces', compute='_compute_quantities', store=True, digits=(12, 2))
    net_kg = fields.Float('Net KG', digits=(12, 3))
    tare_kg = fields.Float('Carton Weight', compute='_compute_quantities', store=True, readonly=False, digits=(12, 3))
    gross_kg = fields.Float('Gross KG', compute='_compute_quantities', store=True, readonly=False, digits=(12, 3))
    length_cm = fields.Float('Length', compute='_compute_dimensions', store=True, readonly=False)
    width_cm = fields.Float('Width', compute='_compute_dimensions', store=True, readonly=False)
    height_cm = fields.Float('Height', compute='_compute_dimensions', store=True, readonly=False)
    cbm = fields.Float('CBM', compute='_compute_dimensions', store=True, digits=(12, 4))
    shipping_mark = fields.Char('Shipping Mark')
    note = fields.Char('Remarks')
    from_ratio = fields.Boolean('Ratio Carton', readonly=True, copy=False)
    ratio_edited = fields.Boolean(
        'Changed by Hand', readonly=True, copy=False,
        help="The contents of this carton were changed by hand, so Apply Ratio to Cartons leaves it alone.")

    def action_open_contents(self):
        """This carton on its own, to see or change what is in it."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'garment.packing.carton', 'res_id': self.id,
            'view_mode': 'form', 'target': 'new', 'name': self.name,
            'views': [(self.env.ref('dotbd_garment_planning.garment_packing_carton_view_form').id, 'form')],
        }

    def _garment_net_kg_is(self, value):
        """Whether the carton still carries `value` as its net weight (three decimals, the weight's precision)."""
        self.ensure_one()
        return round(self.net_kg - (value or 0.0), 3) == 0

    _carton_uniq = models.Constraint('UNIQUE(packing_plan_id, carton_no)',
                                     'This carton number already exists on this packing plan.')

    @api.depends('carton_no', 'packing_plan_id')
    def _compute_name(self):
        for carton in self:
            carton.name = _("Carton %s", carton.carton_no or '')

    @api.depends('line_ids.qty_pieces', 'net_kg', 'carton_type_id.tare_weight_kg')
    def _compute_quantities(self):
        for carton in self:
            carton.qty_pieces = sum(carton.line_ids.mapped('qty_pieces'))
            carton.tare_kg = carton.carton_type_id.tare_weight_kg
            carton.gross_kg = carton.net_kg + carton.tare_kg

    @api.depends('carton_type_id.length_cm', 'carton_type_id.width_cm', 'carton_type_id.height_cm',
                 'length_cm', 'width_cm', 'height_cm')
    def _compute_dimensions(self):
        for carton in self:
            carton_type = carton.carton_type_id
            length = carton.length_cm or carton_type.length_cm
            width = carton.width_cm or carton_type.width_cm
            height = carton.height_cm or carton_type.height_cm
            carton.length_cm, carton.width_cm, carton.height_cm = length, width, height
            carton.cbm = length * width * height / 1000000.0

    @api.constrains('net_kg', 'gross_kg')
    def _check_weights(self):
        for carton in self:
            if carton.net_kg < 0 or carton.gross_kg < 0:
                raise ValidationError(_("Carton weights cannot be negative."))
            if carton.gross_kg and carton.gross_kg < carton.net_kg:
                raise ValidationError(_(
                    "Gross weight cannot be below net weight on carton %s.", carton.carton_no))


class GarmentPackingCartonLine(models.Model):
    _name = 'garment.packing.carton.line'
    _description = 'Carton Content'
    _order = 'carton_id, id'

    carton_id = fields.Many2one('garment.packing.carton', required=True, ondelete='cascade', index=True)
    packing_plan_id = fields.Many2one(related='carton_id.packing_plan_id', store=True)
    plan_id = fields.Many2one(related='carton_id.plan_id', store=True)
    company_id = fields.Many2one(related='carton_id.company_id', store=True)
    plan_line_id = fields.Many2one('garment.plan.line', 'Order Line', required=True, ondelete='cascade')
    product_id = fields.Many2one(related='plan_line_id.product_id', store=True, string='Variant')
    colour_value_id = fields.Many2one(related='plan_line_id.colour_value_id', store=True, string='Colour')
    size_value_id = fields.Many2one(related='plan_line_id.size_value_id', store=True, string='Size')
    qty_ready = fields.Float(related='plan_line_id.qty_ready', string='Ready to Pack')
    qty_pieces = fields.Float('Pieces', digits=(12, 2))

    @api.constrains('qty_pieces')
    def _check_qty(self):
        for line in self:
            if line.qty_pieces <= 0:
                raise ValidationError(_("A carton line must hold at least one piece."))

    def _garment_mark_edited(self, cartons):
        if not self.env.context.get('garment_ratio_apply'):
            cartons.filtered(lambda c: c.from_ratio and not c.ratio_edited).write({'ratio_edited': True})

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        self._garment_mark_edited(lines.carton_id)
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {'qty_pieces', 'plan_line_id'} & set(vals):
            self._garment_mark_edited(self.carton_id)
        return res

    def unlink(self):
        cartons = self.carton_id
        res = super().unlink()
        self._garment_mark_edited(cartons.exists())
        return res


class GarmentPackingRatio(models.Model):
    """Pieces of one colour and size in one assorted carton (client, 21 October)."""
    _name = 'garment.packing.ratio'
    _description = 'Carton Ratio'
    _order = 'packing_plan_id, product_tmpl_id, colour_value_id, size_seq, id'

    packing_plan_id = fields.Many2one('garment.packing.plan', required=True, ondelete='cascade', index=True)
    plan_line_id = fields.Many2one('garment.plan.line', 'Order Line', required=True, ondelete='cascade',
                                   domain="[('plan_id', '=', parent.plan_id)]")
    product_tmpl_id = fields.Many2one(related='plan_line_id.product_id.product_tmpl_id', store=True, string='Article')
    colour_value_id = fields.Many2one(related='plan_line_id.colour_value_id', store=True, string='Colour')
    size_value_id = fields.Many2one(related='plan_line_id.size_value_id', store=True, string='Size')
    size_seq = fields.Integer(related='plan_line_id.size_value_id.sequence', store=True)
    qty_ordered = fields.Float(related='plan_line_id.qty_pcs', string='Ordered')
    qty_ready = fields.Float(related='plan_line_id.qty_ready', string='Ready to Pack')
    qty_pieces = fields.Float('Pieces per Carton', digits=(12, 2))

    _ratio_uniq = models.Constraint('UNIQUE(packing_plan_id, plan_line_id)',
                                    'Each colour and size appears once in the carton ratio.')

    @api.constrains('qty_pieces')
    def _check_qty(self):
        if any(line.qty_pieces < 0 for line in self):
            raise ValidationError(_("Pieces per carton cannot be negative."))

import base64
import io

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import date_utils


class MetalDemandExport(models.TransientModel):
    """Take the demand report to Excel, so purchasing can work on it outside Odoo (client 2026-09-21)."""
    _name = 'metal.demand.export'
    _description = 'Export the Demand Report'

    date_from = fields.Date('From', required=True,
                            default=lambda self: date_utils.start_of(fields.Date.context_today(self), 'month'))
    date_to = fields.Date('To', required=True, default=lambda self: fields.Date.context_today(self))
    group_by = fields.Selection([
        ('product', 'Product'), ('categ', 'Product Category'), ('partner', 'Customer'), ('source', 'Reason'),
    ], 'Group By', default='product', required=True)
    file_name = fields.Char(readonly=True)
    file_data = fields.Binary('File', readonly=True)

    def action_export(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(self.env._("The start date is after the end date."))
        group_field = {'product': 'product_id', 'categ': 'categ_id',
                       'partner': 'partner_id', 'source': 'source'}[self.group_by]
        domain = [('date', '>=', self.date_from), ('date', '<=', fields.Datetime.to_string(
            date_utils.end_of(fields.Datetime.to_datetime(self.date_to), 'day')))]
        rows = self.env['metal.demand.shortage']._read_group(
            domain, [group_field], ['asked_qty:sum', 'served_qty:sum', 'short_qty:sum', '__count'])
        if not rows:
            raise UserError(self.env._("Nothing was missed in this period — there is nothing to export."))

        import xlsxwriter  # bundled with Odoo, no extra dependency
        stream = io.BytesIO()
        book = xlsxwriter.Workbook(stream, {'in_memory': True})
        sheet = book.add_worksheet(self.env._('Demand Not Served'))
        title = book.add_format({'bold': True, 'font_size': 14})
        head = book.add_format({'bold': True, 'bg_color': '#D9E1F2', 'border': 1})
        number = book.add_format({'num_format': '#,##0.00', 'border': 1})
        plain = book.add_format({'border': 1})
        sheet.write(0, 0, self.env._('Demand we could not serve'), title)
        sheet.write(1, 0, self.env._('%(start)s to %(end)s', start=self.date_from, end=self.date_to))
        headers = [dict(self._fields['group_by'].selection)[self.group_by], self.env._('Short Code'),
                   self.env._('Asked'), self.env._('Served'), self.env._('Short'), self.env._('Times')]
        for column, label in enumerate(headers):
            sheet.write(3, column, label, head)
        sheet.set_column(0, 0, 42)
        sheet.set_column(1, 5, 14)

        line = 4
        total_short = 0.0
        for key, asked, served, short, count in rows:
            label = key if isinstance(key, str) else (key.display_name if key else self.env._('Not set'))
            code = key.default_code if group_field == 'product_id' and key else ''
            sheet.write(line, 0, label, plain)
            sheet.write(line, 1, code or '', plain)
            sheet.write_number(line, 2, asked or 0.0, number)
            sheet.write_number(line, 3, served or 0.0, number)
            sheet.write_number(line, 4, short or 0.0, number)
            sheet.write_number(line, 5, count, plain)
            total_short += short or 0.0
            line += 1
        sheet.write(line, 0, self.env._('Total'), head)
        sheet.write_number(line, 4, total_short, head)
        book.close()

        self.write({
            'file_data': base64.b64encode(stream.getvalue()),
            'file_name': 'demand_not_served_%s_%s.xlsx' % (self.date_from, self.date_to),
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/metal.demand.export/%s/file_data/%s?download=true' % (self.id, self.file_name),
            'target': 'self',
        }

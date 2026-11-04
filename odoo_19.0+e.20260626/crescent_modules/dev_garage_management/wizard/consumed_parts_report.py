# -*- coding: utf-8 -*-
import base64
from io import BytesIO

import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ConsumedPartsReport(models.TransientModel):
    _name = 'consumed.parts.report'
    _description = 'Consumed Parts Report'

    date_from = fields.Date(string='From Date', required=True,
                            default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(string='To Date', required=True, default=fields.Date.context_today)
    group_by = fields.Selection([('job_card', 'Job Card'), ('vehicle', 'Vehicle')],
                                string='Report By', default='job_card', required=True)
    vehicle_ids = fields.Many2many('fleet.vehicle', string='Vehicles')
    job_card_ids = fields.Many2many('dev.repair.request', string='Job Cards')
    file_data = fields.Binary(string='File', readonly=True)

    def _job_cards(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_('From Date must be on or before To Date.'))
        domain = [('state', '!=', 'cancel'), ('request_date', '>=', self.date_from),
                  ('request_date', '<=', self.date_to), ('product_lines', '!=', False)]
        if self.vehicle_ids:
            domain.append(('vehicle_id', 'in', self.vehicle_ids.ids))
        if self.job_card_ids:
            domain.append(('id', 'in', self.job_card_ids.ids))
        cards = self.env['dev.repair.request'].search(domain, order='request_date, name')
        if not cards:
            raise UserError(_('No consumed parts found for the selected filters.'))
        return cards

    @api.model
    def _card_values(self, card):
        states = dict(card._fields['state']._description_selection(self.env))
        return {
            'name': card.name,
            'date': card.request_date,
            'status': states.get(card.state, ''),
            'vehicle': card.vehicle_id.display_name or card.machine_name or '',
            'plate': card.vehicle_number or '',
            'description': card.desc or '',
            'lines': [{
                'code': line.product_id.default_code or '',
                'product': line.product_id.name or '',
                'description': line.name or '',
                'quantity': line.quantity,
                'uom': line.uom_id.name or '',
            } for line in card.product_lines],
            'total_qty': sum(card.product_lines.mapped('quantity')),
        }

    def _get_groups(self):
        """Job Card: a card with its parts. Vehicle: a vehicle with its job card
        history, each card with its parts."""
        cards = self._job_cards()
        if self.group_by == 'job_card':
            return [{'title': card.name, 'cards': [self._card_values(card)]} for card in cards]
        groups = []
        for vehicle in cards.mapped('vehicle_id').sorted('display_name'):
            groups.append({'title': vehicle.display_name,
                           'cards': [self._card_values(c) for c in cards.filtered(lambda c: c.vehicle_id == vehicle)]})
        no_vehicle = cards.filtered(lambda c: not c.vehicle_id)
        if no_vehicle:
            groups.append({'title': _('No Vehicle'), 'cards': [self._card_values(c) for c in no_vehicle]})
        return groups

    def action_print_pdf(self):
        self._job_cards()
        return self.env.ref('dev_garage_management.action_consumed_parts_report').report_action(self)

    def action_print_excel(self):
        groups = self._get_groups()
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet(_('Consumed Parts'))
        title = workbook.add_format({'bold': True, 'font_size': 15})
        head = workbook.add_format({'bold': True, 'bg_color': '#1F4E79', 'font_color': 'white', 'border': 1})
        cell = workbook.add_format({'border': 1})
        date = workbook.add_format({'border': 1, 'num_format': 'dd-mm-yyyy'})
        sheet.write(0, 0, _('Consumed Parts by %s', dict(self._fields['group_by']._description_selection(self.env))[self.group_by]), title)
        sheet.write(1, 0, _('Period: %(start)s to %(end)s', start=self.date_from, end=self.date_to))
        headers = [_('Vehicle'), _('Number Plate'), _('Job Card'), _('Date'), _('Status'),
                   _('Part Code'), _('Part'), _('Description'), _('Quantity'), _('UOM')]
        for col, text in enumerate(headers):
            sheet.write(3, col, text, head)
        row = 4
        for group in groups:
            for card in group['cards']:
                for line in card['lines']:
                    sheet.write(row, 0, card['vehicle'], cell)
                    sheet.write(row, 1, card['plate'], cell)
                    sheet.write(row, 2, card['name'], cell)
                    sheet.write_datetime(row, 3, fields.Datetime.to_datetime(card['date']), date)
                    sheet.write(row, 4, card['status'], cell)
                    sheet.write(row, 5, line['code'], cell)
                    sheet.write(row, 6, line['product'], cell)
                    sheet.write(row, 7, line['description'], cell)
                    sheet.write(row, 8, line['quantity'], cell)
                    sheet.write(row, 9, line['uom'], cell)
                    row += 1
        sheet.autofilter(3, 0, row - 1, len(headers) - 1)
        sheet.freeze_panes(4, 0)
        for col, width in enumerate((28, 16, 13, 12, 11, 13, 32, 36, 10, 9)):
            sheet.set_column(col, col, width)
        workbook.close()
        self.file_data = base64.b64encode(output.getvalue())
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/consumed.parts.report/{self.id}/file_data/Consumed_Parts.xlsx?download=true',
            'target': 'self',
        }


class ConsumedPartsReportDocument(models.AbstractModel):
    _name = 'report.dev_garage_management.consumed_parts_report_template'
    _description = 'Consumed Parts Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['consumed.parts.report'].browse(docids)
        return {'doc_ids': docids, 'doc_model': 'consumed.parts.report', 'docs': docs,
                'groups': docs._get_groups()}

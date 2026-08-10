from odoo import models

class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_view_invoice_report(self):
        self.ensure_one()  # Ensure only one record is processed
        report_external_id = 'account.report_invoice'  # Default invoice report ID
        return {
            'type': 'ir.actions.act_url',
            'url': f'/report/pdf/{report_external_id}/{self.id}',
            'target': 'new',  # Open the report in a new tab
        }

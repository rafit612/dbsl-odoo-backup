from odoo import api, models


class GarmentManagementReport(models.AbstractModel):
    _name = 'report.dotbd_garment_planning.report_management_overview'
    _description = 'Garments Management Overview'

    @api.model
    def _get_report_values(self, docids, data=None):
        dashboard = self.env['garment.plan'].get_management_dashboard((data or {}).get('filters', {}))
        return {'doc_ids': docids, 'doc_model': 'garment.plan',
                'docs': self.env['garment.plan'].browse(docids), 'overview': dashboard}

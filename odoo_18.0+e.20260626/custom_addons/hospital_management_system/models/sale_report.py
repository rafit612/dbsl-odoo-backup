from odoo import models, fields

class SaleReport(models.Model):
    _inherit = "sale.report"

    hospital_department = fields.Selection([
        ('aesthetic', 'Aesthetic'),
        ('face_aesthetic', 'Face Aesthetic'),
        ('skin_aesthetic', 'Skin Aesthetic'),
        ('hair_transplant', 'Hair Transplant'),
        ('other', 'Other')
    ], string="Department", readonly=True)
    
    branch_id = fields.Selection([
        ('chittagong', 'Chittagong'),
        ('dhaka', 'Dhaka'),
        ('other', 'Other')
    ], string="Branch", readonly=True)

    service_provider_id = fields.Many2one('hr.employee', string="Provider/Consultant", readonly=True)
    hospital_patient_id = fields.Many2one('hospital.patient', string="Hospital Patient", readonly=True)

    def _select_additional_fields(self):
        res = super()._select_additional_fields()
        res['hospital_department'] = "s.hospital_department"
        res['branch_id'] = "s.branch_id"
        res['service_provider_id'] = "s.service_provider_id"
        res['hospital_patient_id'] = "s.hospital_patient_id"
        return res

    def _group_by_sale(self):
        res = super()._group_by_sale()
        res += """,
            s.hospital_department,
            s.branch_id,
            s.service_provider_id,
            s.hospital_patient_id"""
        return res

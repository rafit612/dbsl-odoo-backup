from odoo import fields, models


class FraudCheckCourierLine(models.Model):
    _name = 'fraud.check.courier.line'
    _description = "Fraud Check Courier Breakdown"
    _order = 'total_parcel desc'

    fraud_check_id = fields.Many2one(
        'fraud.check.record', string="Fraud Check", required=True, ondelete='cascade',
    )
    courier_name = fields.Char(string="Courier", required=True)
    total_parcel = fields.Integer(string="Total Parcels")
    success_parcel = fields.Integer(string="Delivered")
    cancelled_parcel = fields.Integer(string="Cancelled")
    success_ratio = fields.Float(string="Success Ratio (%)")

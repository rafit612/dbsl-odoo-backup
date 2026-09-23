from odoo import models, fields, api, _


class PathaoLogStage(models.Model):
    _name = 'pathao.log.stage'
    _description = 'Pathao Log Consignment Stages'
    _order = 'sequence, name'

    name = fields.Char(string='Stage Name', required=True, translate=True)
    description = fields.Text(string='Description')
    sequence = fields.Integer(string='Sequence', default=10)
    color = fields.Integer(string='Color', default=0)

    # Status mapping
    status_mapping = fields.Selection([
        ('pending', 'Pending'),
        ('pickup_cancelled', 'Pickup Cancelled'),
        ('at_sorting_hub', 'At Sorting Hub'),
        ('in_transit', 'In Transit'),
        ('received_at_last_mile', 'Received at Last Mile Hub'),
        ('assigned_for_delivery', 'Assigned for Delivery'),
        ('delivered', 'Delivered'),
        ('partial_delivery', 'Partial Delivery'),
        ('returned', 'Return'),
        ('delivery_failed', 'Delivery Failed'),
        ('unknown', 'Unknown')
    ], string='Maps to Status')

    # Stage properties
    fold = fields.Boolean(string='Folded in Kanban',
                         help='This stage is folded in the kanban view when there are no records in that stage to display.')

    active = fields.Boolean(string='Active', default=True)

    # Company
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company)
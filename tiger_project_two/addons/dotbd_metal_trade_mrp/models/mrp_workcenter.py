from odoo import api, fields, models


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    mt_cost_ids = fields.One2many('metal.workcenter.cost', 'workcenter_id', 'Running Costs', copy=True,
                                  help="What an hour of this work centre costs, line by line (labour, machine, "
                                       "electricity, fuel...). Their per-hour total is the Cost per hour.")
    mt_cost_per_kg = fields.Float('Cost per kg', compute='_compute_mt_cost_per_kg', digits='Product Price')

    @api.depends('mt_cost_ids.amount', 'mt_cost_ids.basis')
    def _compute_mt_cost_per_kg(self):
        for centre in self:
            centre.mt_cost_per_kg = sum(centre.mt_cost_ids.filtered(lambda c: c.basis == 'kg').mapped('amount'))

    def _mt_sync_costs_hour(self):
        """The standard "Cost per hour" is the sum of the per-hour lines, so Odoo's own costing uses them."""
        for centre in self.filtered('mt_cost_ids'):
            total = sum(centre.mt_cost_ids.filtered(lambda c: c.basis == 'hour').mapped('amount'))
            if centre.costs_hour != total:
                centre.costs_hour = total


class MetalWorkcenterCost(models.Model):
    """One running cost of a work centre: per hour it works, or per kg it cuts."""
    _name = 'metal.workcenter.cost'
    _description = 'Work Centre Running Cost'
    _order = 'sequence, id'

    workcenter_id = fields.Many2one('mrp.workcenter', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char('Cost', required=True, translate=True)
    basis = fields.Selection([('hour', 'per hour'), ('kg', 'per kg cut')], 'Counted', default='hour', required=True)
    amount = fields.Float(digits='Product Price')
    currency_id = fields.Many2one(related='workcenter_id.company_id.currency_id')

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.workcenter_id._mt_sync_costs_hour()
        return lines

    def write(self, vals):
        result = super().write(vals)
        self.workcenter_id._mt_sync_costs_hour()
        return result

    def unlink(self):
        centres = self.workcenter_id
        result = super().unlink()
        centres._mt_sync_costs_hour()
        return result

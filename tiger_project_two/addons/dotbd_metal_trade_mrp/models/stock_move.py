from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _action_done(self, cancel_backorder=False):
        """Output moves of a cutting order get their lines from the outputs table at the last moment, after
        Manufacturing has set its own single line: one line per row, so coils and pieces of one product stay
        apart, each with the lot of the input coil."""
        for move in self.filtered(lambda m: m.production_id.mt_is_cutting and m.state not in ('done', 'cancel')):
            rows = move.production_id._mt_output_line_vals(move)
            if not rows:
                continue
            move.move_line_ids.unlink()
            self.env['stock.move.line'].create(rows)
            move.picked = True
        return super()._action_done(cancel_backorder=cancel_backorder)

    def _get_value_from_production(self, quantity, at_date=None):
        """Valued at the unrounded cost per unit, so the outputs add up to what was consumed."""
        self.ensure_one()
        if not (self.production_id.mt_is_cutting and self.mt_process_unit_cost and self._is_in()):
            return super()._get_value_from_production(quantity, at_date)
        value = quantity * self.mt_process_unit_cost
        return {
            'value': value,
            'quantity': quantity,
            'description': self.env._(
                '%(value)s for %(quantity)s %(unit)s from cutting order %(order)s',
                value=self.company_currency_id.format(value), quantity=quantity,
                unit=self.product_id.uom_id.name, order=self.production_id.name),
        }

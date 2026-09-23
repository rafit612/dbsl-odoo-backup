from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.metal_access import require_feature
from ..models.product import _fmt


class MetalLcClose(models.TransientModel):
    """Close an LC after checking what is still open (client testing guide, step 6)."""
    _name = 'metal.lc.close'
    _description = 'Close the Letter of Credit'

    lc_id = fields.Many2one('metal.lc', required=True, readonly=True)
    company_currency_id = fields.Many2one(related='lc_id.company_currency_id')
    blocking = fields.Text('Must Be Fixed First', compute='_compute_checks')
    warnings = fields.Text('Please Note', compute='_compute_checks')
    force = fields.Boolean('Close anyway', help="Close although the points under \"Please Note\" are still open. "
                                                  "Your name is written in the history.")

    @api.depends('lc_id')
    def _compute_checks(self):
        for wizard in self:
            lc = wizard.lc_id
            blocking, warnings = [], []
            not_costed = lc.shipment_ids.filtered(lambda s: s.state not in ('costed', 'closed'))
            if not_costed:
                blocking.append(self.env._('Shipments not costed yet: %s', ', '.join(not_costed.mapped('name'))))
            if lc.cost_pending:
                blocking.append(self.env._('Import costs entered but not yet in the goods: %s',
                                           lc.company_currency_id.format(lc.cost_pending)))
            if lc.deposit_total and lc.refund_state == 'not_checked':
                warnings.append(self.env._('The margin refund (%s due) has not been checked against the bank.',
                                           lc.company_currency_id.format(lc.refund_amount)))
            if lc.refund_state == 'verified' and lc.company_currency_id.compare_amounts(
                    lc.refund_received, lc.refund_amount) != 0:
                warnings.append(self.env._('Refund received %(received)s differs from refund due %(due)s.',
                                           received=lc.company_currency_id.format(lc.refund_received),
                                           due=lc.company_currency_id.format(lc.refund_amount)))
            if lc.remaining_qty:
                warnings.append(self.env._('%s kg of this LC is still in stock; its profit keeps counting after closing.',
                                           _fmt(lc.remaining_qty)))
            wizard.blocking = '\n'.join(blocking) or False
            wizard.warnings = '\n'.join(warnings) or False

    def action_close(self):
        self.ensure_one()
        require_feature(self.env, 'group_lc_manager', self.env._('Letters of Credit / Administrator'))
        if self.blocking:
            raise UserError(self.env._("This LC cannot be closed yet:\n%s", self.blocking))
        if self.warnings and not self.force:
            raise UserError(self.env._("Tick \"Close anyway\" to close with these points open:\n%s", self.warnings))
        lc = self.lc_id
        lc.action_close()
        lc.message_post(body=self.env._(
            'LC closed. Revenue %(revenue)s, cost of goods sold %(cogs)s, gross profit %(profit)s.%(forced)s',
            revenue=lc.company_currency_id.format(lc.revenue), cogs=lc.company_currency_id.format(lc.cogs),
            profit=lc.company_currency_id.format(lc.gross_profit),
            forced=self.env._(' Closed with open points: %s', self.warnings) if self.warnings else ''))
        return self.env.ref('dotbd_metal_trade.action_report_metal_lc_reconciliation').report_action(lc)

from odoo import api, models


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    @api.model_create_multi
    def create(self, vals_list):
        """The last payment of a shipping list's bill puts what was paid into the cost of the goods."""
        partials = super().create(vals_list)
        packings = (partials.debit_move_id.move_id | partials.credit_move_id.move_id).mt_packing_id
        if packings:
            partials.flush_model()
            packings._mt_try_auto_cost()
        return partials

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
            # the lists count what each reconciliation used: read them again, not from the cache
            (partials.debit_move_id | partials.credit_move_id).invalidate_recordset(['matched_debit_ids', 'matched_credit_ids'])
            packings.invalidate_recordset()
            packings._mt_try_auto_cost()
        return partials

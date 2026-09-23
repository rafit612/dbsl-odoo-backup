from odoo import models


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    def action_view_delivery_methods(self):
        """Override to handle Steadfast module specifically"""
        self.ensure_one()

        # Handle our specific module
        if self.name == 'dbsl_steadfast_courier':
            action = self.env.ref('delivery.action_delivery_carrier_form').read()[0]
            action['context'] = {'search_default_delivery_type': 'steadfast'}
            return action

        # Fallback to original method for other modules
        return super().action_view_delivery_methods()
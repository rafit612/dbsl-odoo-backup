from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    openclaw_disabled = fields.Boolean(
        string='Switch Off OpenClaw', config_parameter='dotbd_openclaw_connector.disabled',
        help="Emergency stop: refuses every OpenClaw call.")
    openclaw_audit_days = fields.Integer(
        string='Keep Audit Log (days)', config_parameter='dotbd_openclaw_connector.audit_days', default=90)

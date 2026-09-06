import json
import logging

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class FraudCheckRecord(models.Model):
    _name = 'fraud.check.record'
    _description = "Fraud Check Record"
    _order = 'create_date desc'
    _rec_name = 'name'

    name = fields.Char(string="Reference", required=True, default=lambda self: _('New'), readonly=True, copy=False)
    phone = fields.Char(string="Phone Checked", required=True)
    partner_id = fields.Many2one('res.partner', string="Customer")
    sale_order_id = fields.Many2one('sale.order', string="Sales Order", ondelete='cascade')
    company_id = fields.Many2one(
        'res.company', string="Company", required=True, default=lambda self: self.env.company,
    )
    website_id = fields.Many2one('website', string="Website")

    provider = fields.Selection(
        [('fraudchecker', "FraudChecker.link"), ('bdcourier', "BD Courier")],
        string="Provider Used",
        help="Blank means no provider was configured at the time of this check "
             "(see the error message).",
    )
    triggered_by = fields.Selection(
        [('auto', "Automatic (COD confirmation)"), ('manual', "Manual")],
        string="Triggered By", required=True, default='manual',
    )

    state = fields.Selection(
        [('done', "Done"), ('error', "Error")],
        string="Status", required=True, default='done',
    )
    error_type = fields.Selection(
        [
            ('auth', "Invalid API Key"),
            ('quota', "Plan Limit Exceeded"),
            ('request', "Invalid Request"),
            ('connection', "Connection Error"),
            ('config', "Not Configured"),
            ('api', "Provider Error"),
            ('unknown', "Unknown Error"),
        ],
        string="Error Type",
    )
    error_message = fields.Text(string="Error Message")

    total_parcels = fields.Integer(string="Total Parcels")
    total_delivered = fields.Integer(string="Total Delivered")
    total_cancelled = fields.Integer(string="Total Cancelled")
    success_ratio = fields.Float(string="Success Ratio (%)")

    risk_level = fields.Selection(
        [('unknown', "No History"), ('low', "Low Risk"), ('medium', "Medium Risk"), ('high', "High Risk")],
        string="Risk Level", default='unknown',
    )
    provider_verdict_label = fields.Char(string="Provider's Own Verdict")
    provider_verdict_action = fields.Char(string="Provider's Recommended Action")
    provider_verdict_reasons = fields.Text(string="Provider's Reasons")
    has_fraud_reports = fields.Boolean(string="Has Fraud Reports")
    fraud_reports_text = fields.Text(string="Fraud Reports")

    courier_line_ids = fields.One2many('fraud.check.courier.line', 'fraud_check_id', string="Courier Breakdown")
    raw_response = fields.Text(string="Raw Response")
    check_date = fields.Datetime(string="Checked On", default=fields.Datetime.now, required=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('fraud.check.record') or _('New')
        return super().create(vals_list)

    @api.model
    def _compute_risk_level(self, total_parcels, success_ratio, has_fraud_reports, verdict_level=None):
        """Prefer the provider's own verdict (e.g. BD Courier's risk_verdict) when it gives
        one; fall back to our own success-ratio heuristic otherwise (e.g. FraudChecker.link,
        which doesn't return a verdict).
        """
        if has_fraud_reports:
            return 'high'
        if verdict_level:
            level = verdict_level.lower()
            if level in ('safe', 'low', 'ok', 'good'):
                return 'low'
            if level in ('warning', 'medium', 'moderate'):
                return 'medium'
            if level in ('risky', 'risk', 'high', 'high_risk', 'danger', 'fraud', 'unsafe'):
                return 'high'
        if not total_parcels:
            return 'unknown'
        if success_ratio >= 80:
            return 'low'
        if success_ratio >= 50:
            return 'medium'
        return 'high'

    @api.model
    def run_check(self, phone, partner_id=None, sale_order_id=None, company=None, website=None,
                  triggered_by='manual'):
        """Run a fraud check for `phone` and create a `fraud.check.record`.

        The provider/API key are resolved from `website` if given, otherwise from
        `company` (defaulting to the current company). Returns the created record.
        """
        company = company or self.env.company
        config = website._get_fraud_check_config() if website else company._get_fraud_check_config()

        if not phone:
            result = {'success': False, 'error_type': 'request', 'error_message': _("No phone number to check.")}
        elif not config.get('enabled'):
            result = {'success': False, 'error_type': 'config', 'error_message': _("Fraud check is disabled.")}
        else:
            result = self.env['fraud.check.service'].check_phone(config.get('provider'), config.get('api_key'), phone)

        vals = {
            'phone': phone,
            'partner_id': partner_id,
            'sale_order_id': sale_order_id,
            'company_id': company.id,
            'website_id': website.id if website else False,
            'provider': config.get('provider'),
            'triggered_by': triggered_by,
            'check_date': fields.Datetime.now(),
        }

        if result.get('success'):
            has_reports = bool(result.get('fraud_reports'))
            verdict = result.get('risk_verdict') or {}
            vals.update({
                'state': 'done',
                'total_parcels': result.get('total_parcels') or 0,
                'total_delivered': result.get('total_delivered') or 0,
                'total_cancelled': result.get('total_cancelled') or 0,
                'success_ratio': result.get('success_ratio') or 0.0,
                'has_fraud_reports': has_reports,
                'fraud_reports_text': json.dumps(result.get('fraud_reports'), indent=2) if has_reports else False,
                'provider_verdict_label': verdict.get('label'),
                'provider_verdict_action': verdict.get('action'),
                'provider_verdict_reasons': '\n'.join(verdict.get('reasons') or []) or False,
                'risk_level': self._compute_risk_level(
                    result.get('total_parcels') or 0, result.get('success_ratio') or 0.0, has_reports,
                    verdict_level=verdict.get('level'),
                ),
                'raw_response': json.dumps(result.get('raw'), indent=2, default=str),
                'courier_line_ids': [(0, 0, line) for line in result.get('lines') or []],
            })
        else:
            vals.update({
                'state': 'error',
                'error_type': result.get('error_type') or 'unknown',
                'error_message': result.get('error_message'),
                'risk_level': 'unknown',
            })

        record = self.create(vals)
        _logger.info("Fraud check %s for phone %s: %s", record.name, phone, vals.get('state'))
        return record

    def name_get(self):
        result = []
        for record in self:
            label = f"{record.name} - {record.phone}"
            result.append((record.id, label))
        return result

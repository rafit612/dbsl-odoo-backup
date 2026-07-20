import logging

from markupsafe import Markup

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    fraud_check_ids = fields.One2many('fraud.check.record', 'sale_order_id', string="Fraud Checks")
    fraud_check_count = fields.Integer(compute='_compute_fraud_check_count')
    fraud_risk_level = fields.Selection(
        [('unknown', "No History"), ('low', "Low Risk"), ('medium', "Medium Risk"), ('high', "High Risk")],
        string="Fraud Risk", compute='_compute_fraud_risk_level', store=True,
    )

    @api.depends('fraud_check_ids')
    def _compute_fraud_check_count(self):
        for order in self:
            order.fraud_check_count = len(order.fraud_check_ids)

    @api.depends('fraud_check_ids.risk_level', 'fraud_check_ids.state', 'fraud_check_ids.check_date')
    def _compute_fraud_risk_level(self):
        for order in self:
            done_checks = order.fraud_check_ids.filtered(lambda c: c.state == 'done').sorted(
                'check_date', reverse=True,
            )
            order.fraud_risk_level = done_checks[:1].risk_level or 'unknown'

    # ------------------------------------------------------------------
    # Configuration helpers
    # ------------------------------------------------------------------

    def _get_fraud_check_config_owner(self):
        """Return the record (website or company) whose fraud check config applies."""
        self.ensure_one()
        if 'website_id' in self._fields and self.website_id:
            return self.website_id
        return self.company_id

    def _get_fraud_check_phone(self):
        """Delivery contact's mobile/phone, falling back to the main customer's."""
        self.ensure_one()
        partner = self.partner_shipping_id or self.partner_id
        phone = partner.mobile or partner.phone
        if not phone and partner != self.partner_id:
            phone = self.partner_id.mobile or self.partner_id.phone
        return phone, partner

    def _is_cod_order(self):
        """Whether this order was (or is being) paid via a Cash on Delivery method.

        An order with no completed online transaction at confirmation time is also
        treated as COD-like, since no online payment was actually captured. A
        successfully completed *non-COD* payment always wins, even if the order also
        has an earlier abandoned/pending Cash on Delivery attempt (e.g. the customer
        switched payment methods partway through checkout) - real money having been
        captured online means this was, in the end, not a Cash on Delivery order.
        """
        self.ensure_one()
        if 'transaction_ids' not in self._fields:
            return True
        txs = self.transaction_ids
        if not txs:
            return True
        non_cod_success = txs.filtered(
            lambda tx: not tx.provider_id.is_cash_on_delivery and tx.state in ('done', 'authorized')
        )
        return not non_cod_success

    # ------------------------------------------------------------------
    # Fraud check actions
    # ------------------------------------------------------------------

    def _run_fraud_check(self, triggered_by='manual'):
        self.ensure_one()
        owner = self._get_fraud_check_config_owner()
        config = owner._get_fraud_check_config()

        if not config.get('enabled'):
            return None, _("Fraud check is disabled for this company/website.")

        phone, partner = self._get_fraud_check_phone()
        if not phone:
            return None, _("No phone number found on the delivery contact or customer to check.")

        company = owner if owner._name == 'res.company' else owner.company_id
        website = owner if owner._name == 'website' else None

        record = self.env['fraud.check.record'].run_check(
            phone, partner_id=partner.id, sale_order_id=self.id,
            company=company, website=website, triggered_by=triggered_by,
        )
        self._post_fraud_check_message(record)
        return record, None

    def _post_fraud_check_message(self, record):
        self.ensure_one()
        provider_label = dict(record._fields['provider'].selection).get(record.provider) or _("no provider configured")
        if record.state == 'done':
            risk_label = dict(record._fields['risk_level'].selection).get(record.risk_level)
            lines = [
                _("Fraud check (%(provider)s) for %(phone)s: %(risk)s",
                  provider=provider_label, phone=record.phone, risk=risk_label),
                _("Total parcels: %(total)s, Delivered: %(delivered)s, Cancelled: %(cancelled)s "
                  "(%(ratio).1f%% success)",
                  total=record.total_parcels, delivered=record.total_delivered,
                  cancelled=record.total_cancelled, ratio=record.success_ratio),
            ]
            if record.provider_verdict_label:
                lines.append(_("Provider's verdict: %(label)s (%(action)s)",
                                label=record.provider_verdict_label,
                                action=record.provider_verdict_action or ''))
            if record.has_fraud_reports:
                lines.append(_("⚠ This number has explicit fraud reports on file with the provider."))
            body = Markup("<br/>").join(lines)
        else:
            error_label = dict(record._fields['error_type'].selection).get(record.error_type)
            body = _(
                "Fraud check (%(provider)s) for %(phone)s failed: %(error_type)s — %(message)s",
                provider=provider_label, phone=record.phone, error_type=error_label,
                message=record.error_message or '',
            )
        self.message_post(body=body)

    def action_check_fraud_status(self):
        self.ensure_one()
        record, error = self._run_fraud_check(triggered_by='manual')
        if error:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {'title': _('Fraud Check'), 'message': error, 'type': 'warning', 'sticky': False},
            }
        if record.state == 'error':
            error_label = dict(record._fields['error_type'].selection).get(record.error_type)
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Fraud Check Failed (%s)') % error_label,
                    'message': record.error_message,
                    'type': 'danger',
                    'sticky': True,
                },
            }
        risk_label = dict(record._fields['risk_level'].selection).get(record.risk_level)
        notif_type = 'success' if record.risk_level == 'low' else (
            'warning' if record.risk_level == 'medium' else 'danger'
        )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Fraud Check: %s') % risk_label,
                'message': _("%(delivered)s/%(total)s parcels delivered (%(ratio).1f%% success rate).") % {
                    'delivered': record.total_delivered, 'total': record.total_parcels,
                    'ratio': record.success_ratio,
                },
                'type': notif_type,
                'sticky': record.risk_level in ('medium', 'high'),
            },
        }

    def action_view_fraud_checks(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('fraud_check_bd.action_fraud_check_record')
        if len(self.fraud_check_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.fraud_check_ids.id
            action['views'] = []
        else:
            action['domain'] = [('id', 'in', self.fraud_check_ids.ids)]
        return action

    def action_confirm(self):
        res = super().action_confirm()
        for order in self:
            if order.fraud_check_ids:
                continue  # already checked earlier (e.g. when the COD transaction was placed)
            try:
                owner = order._get_fraud_check_config_owner()
                config = owner._get_fraud_check_config()
                if config.get('enabled') and order._is_cod_order():
                    order._run_fraud_check(triggered_by='auto')
            except Exception:
                # Never block order confirmation because of a fraud-check problem.
                _logger.exception("Automatic fraud check failed for order %s", order.name)
        return res

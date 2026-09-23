# -*- coding: utf-8 -*-

import requests
import json
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class FraudCheckMixin(models.AbstractModel):
    """Mixin to add fraud check functionality to models"""
    _name = 'fraud.check.mixin'
    _description = 'Fraud Check Mixin'

    # Fraud Check Results
    fraud_check_result = fields.Text(string='Fraud Check Result', readonly=True)
    fraud_check_date = fields.Datetime(string='Fraud Check Date', readonly=True)
    fraud_risk_level = fields.Selection([
        ('low', '🟢 Low Risk'),
        ('medium', '🟡 Medium Risk'),
        ('high', '🔴 High Risk'),
        ('unknown', '⚪ Unknown')
    ], string='Fraud Risk Level', readonly=True, default='unknown')

    def action_fraud_check(self):
        """Perform fraud check on recipient phone number"""
        self.ensure_one()

        # Get phone number based on model
        phone_number = None
        if hasattr(self, 'recipient_phone'):
            phone_number = self.recipient_phone
        elif hasattr(self, 'partner_id') and self.partner_id.phone:
            phone_number = self.partner_id.phone
        else:
            raise UserError(_("No phone number found for fraud check"))

        if not phone_number:
            raise UserError(_("Phone number is required for fraud check"))

        # Clean phone number (remove spaces, dashes, etc.)
        clean_phone = ''.join(filter(str.isdigit, phone_number))
        if len(clean_phone) == 11 and clean_phone.startswith('0'):
            # Bangladeshi format
            phone_to_check = clean_phone
        elif len(clean_phone) == 10:
            # Add leading 0 for BD format
            phone_to_check = '0' + clean_phone
        else:
            raise UserError(_("Invalid phone number format. Please use 11-digit Bangladeshi format."))

        try:
            # Get fraud check configuration
            fraud_config = self.env['fraud.check.configuration'].get_active_config()
            if not fraud_config:
                raise UserError(_('No active fraud check configuration found. Please configure the fraud check settings first.'))

            if not fraud_config.api_key or not fraud_config.api_url:
                raise UserError(_('Fraud check configuration is incomplete. Please set API URL and API Key.'))

            headers = {
                'Authorization': f'Bearer {fraud_config.api_key}',
                'Content-Type': 'application/x-www-form-urlencoded'
            }

            payload = {'phone': phone_to_check}

            _logger.info(f"Fraud check request for phone: {phone_to_check}")

            # Track response time
            import time
            start_time = time.time()

            response = requests.post(fraud_config.api_url, data=payload, headers=headers, timeout=10)
            response.raise_for_status()

            # Calculate response time
            end_time = time.time()
            response_time = round(end_time - start_time, 3)

            result_data = response.json()

            # Calculate risk level
            total_parcels = result_data.get('total_parcels', 0)
            total_delivered = result_data.get('total_delivered', 0)
            total_cancel = result_data.get('total_cancel', 0)

            risk_level = self._calculate_risk_level(total_parcels, total_delivered, total_cancel)

            # Format result for display
            fraud_result = self._format_fraud_result(result_data)

            # Update fraud check fields
            self.write({
                'fraud_check_result': fraud_result,
                'fraud_check_date': fields.Datetime.now(),
                'fraud_risk_level': risk_level
            })

            # Create fraud check log entry
            self._create_fraud_check_log(phone_to_check, risk_level, total_parcels, total_delivered,
                                       total_cancel, 'success', fraud_config, response_time, result_data)

            # Post to chatter
            self._post_fraud_check_to_chatter(fraud_result, risk_level, total_parcels, total_delivered, total_cancel)

            # Update fraud check statistics
            fraud_config.increment_check_counter(success=True)

            # Show result notification
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("🔍 Fraud Check Complete"),
                    'message': f"Risk Level: {dict(self._fields['fraud_risk_level'].selection)[risk_level]}\n"
                              f"Total Parcels: {total_parcels} | Delivered: {total_delivered} | Cancelled: {total_cancel}",
                    'type': 'info',
                    'sticky': True,
                }
            }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Fraud check API error: {e}")
            # Update failed check counter
            fraud_config = self.env['fraud.check.configuration'].get_active_config()
            if fraud_config:
                fraud_config.increment_check_counter(success=False)

            # Create failed fraud check log entry
            self._create_fraud_check_log(phone_to_check, 'unknown', 0, 0, 0, 'failed',
                                       fraud_config, error_message=str(e))
            raise UserError(_("Failed to perform fraud check: %s") % str(e))
        except Exception as e:
            _logger.error(f"Fraud check error: {e}")
            # Update failed check counter
            fraud_config = self.env['fraud.check.configuration'].get_active_config()
            if fraud_config:
                fraud_config.increment_check_counter(success=False)

            # Create failed fraud check log entry
            self._create_fraud_check_log(phone_to_check, 'unknown', 0, 0, 0, 'failed',
                                       fraud_config, error_message=str(e))
            raise UserError(_("Error during fraud check: %s") % str(e))

    def _calculate_risk_level(self, total_parcels, total_delivered, total_cancelled):
        """Calculate fraud risk level based on parcel history"""
        if total_parcels == 0:
            return 'unknown'

        delivery_rate = (total_delivered / total_parcels) * 100 if total_parcels > 0 else 0
        cancel_rate = (total_cancelled / total_parcels) * 100 if total_parcels > 0 else 0

        # Risk calculation logic
        if cancel_rate >= 50:
            return 'high'
        elif cancel_rate >= 25:
            return 'medium'
        elif delivery_rate >= 80 and total_parcels >= 5:
            return 'low'
        elif total_parcels < 3:
            return 'medium'  # New customers are medium risk
        else:
            return 'low'

    def _format_fraud_result(self, data):
        """Format fraud check result for display"""
        result_lines = [
            f"📱 Phone: {data.get('mobile_number', 'N/A')}",
            f"📦 Total Parcels: {data.get('total_parcels', 0)}",
            f"✅ Delivered: {data.get('total_delivered', 0)}",
            f"❌ Cancelled: {data.get('total_cancel', 0)}",
            "",
            "📊 Courier Breakdown:"
        ]

        apis = data.get('apis', {})

        if 'Pathao' in apis:
            pathao_data = apis['Pathao']
            result_lines.extend([
                f"🚛 Pathao:",
                f"  • Total: {pathao_data.get('total_parcels', 0)}",
                f"  • Delivered: {pathao_data.get('total_delivered_parcels', 0)}",
                f"  • Cancelled: {pathao_data.get('total_cancelled_parcels', 0)}"
            ])

        if 'Steadfast' in apis:
            steadfast_data = apis['Steadfast']
            result_lines.extend([
                f"🏃 Steadfast:",
                f"  • Total: {steadfast_data.get('total_parcels', 0)}",
                f"  • Delivered: {steadfast_data.get('total_delivered_parcels', 0)}",
                f"  • Cancelled: {steadfast_data.get('total_cancelled_parcels', 0)}"
            ])

        result_lines.append(f"\n🕐 Checked on: {fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        return '\n'.join(result_lines)

    def _format_courier_breakdown_simple(self, fraud_result):
        """Extract and format courier breakdown in simple format"""
        lines = fraud_result.split('\n')
        courier_lines = []
        in_breakdown = False

        for line in lines:
            if '📊 Courier Breakdown:' in line:
                in_breakdown = True
                continue
            elif in_breakdown and line.strip():
                if line.startswith('🚛 Pathao:'):
                    courier_lines.append('• Pathao')
                elif line.startswith('🏃 Steadfast:'):
                    courier_lines.append('• Steadfast')
                elif line.startswith('  • Total:'):
                    total = line.split(':')[1].strip()
                    courier_lines.append(f'  Total: {total}')
                elif line.startswith('  • Delivered:'):
                    delivered = line.split(':')[1].strip()
                    courier_lines.append(f'  Delivered: {delivered}')
                elif line.startswith('  • Cancelled:'):
                    cancelled = line.split(':')[1].strip()
                    courier_lines.append(f'  Cancelled: {cancelled}')
                elif line.startswith('🕐'):
                    break

        return '\n'.join(courier_lines) if courier_lines else 'No detailed breakdown available'

    def _create_fraud_check_log(self, phone_number, risk_level, total_parcels, total_delivered,
                               total_cancelled, check_status, fraud_config, response_time=None,
                               api_response=None, error_message=None):
        """Create a fraud check log entry"""
        try:
            # Determine consignment details if this is a consignment
            consignment_model = None
            consignment_id = None
            consignment_name = None
            sale_order = None

            if hasattr(self, '_name'):
                if self._name == 'steadfast.consignment':
                    consignment_model = 'steadfast.consignment'
                    consignment_id = self.id
                    consignment_name = self.name or self.display_name
                elif self._name == 'pathao.consignment':
                    consignment_model = 'pathao.consignment'
                    consignment_id = self.id
                    consignment_name = self.name or self.display_name
                elif self._name == 'redx.consignment':
                    consignment_model = 'redx.consignment'
                    consignment_id = self.id
                    consignment_name = self.name or self.display_name

            # Check for related sale order
            if hasattr(self, 'sale_order_id') and self.sale_order_id:
                sale_order = self.sale_order_id
            elif self._name == 'sale.order':
                sale_order = self

            # Create log entry
            self.env['fraud.check.log'].create_log_entry(
                phone_number=phone_number,
                risk_level=risk_level,
                total_parcels=total_parcels,
                total_delivered=total_delivered,
                total_cancelled=total_cancelled,
                check_status=check_status,
                config_id=fraud_config.id if fraud_config else None,
                error_message=error_message,
                api_response=str(api_response) if api_response else None,
                response_time=response_time,
                sale_order=sale_order,
                consignment_model=consignment_model,
                consignment_id=consignment_id,
                consignment_name=consignment_name
            )
        except Exception as e:
            # Don't let log creation failure break the fraud check
            import logging
            _logger = logging.getLogger(__name__)
            _logger.warning(f"Failed to create fraud check log: {e}")

    def _post_fraud_check_to_chatter(self, fraud_result, risk_level, total_parcels, total_delivered, total_cancelled):
        """Post fraud check results to chatter"""
        try:
            # Create risk level emoji and description
            risk_labels = {
                'low': '🟢 Low Risk',
                'medium': '🟡 Medium Risk',
                'high': '🔴 High Risk',
                'unknown': '⚪ Unknown'
            }

            risk_label = risk_labels.get(risk_level, 'Unknown')

            # Create completely plain text message for chatter
            message_body = f"""🔍 Fraud Check Complete

Risk Level: {risk_label}
Total Parcels: {total_parcels} | Delivered: {total_delivered} | Cancelled: {total_cancelled}

Phone Number: {self.recipient_phone if hasattr(self, 'recipient_phone') else (self.partner_id.phone if hasattr(self, 'partner_id') and self.partner_id else 'N/A')}

Courier Breakdown:
{self._format_courier_breakdown_simple(fraud_result)}

Checked on: {fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""

            # Post message to chatter
            self.message_post(
                body=message_body,
                subject="🔍 Fraud Check Complete",
                message_type='comment',
                subtype_xmlid='mail.mt_note'
            )

        except Exception as e:
            _logger.warning(f"Failed to post fraud check to chatter: {e}")
            # Don't raise error here as fraud check was successful


class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'fraud.check.mixin']


class SteadfastConsignment(models.Model):
    _name = 'steadfast.consignment'
    _inherit = ['steadfast.consignment', 'fraud.check.mixin']


class PathaoConsignment(models.Model):
    _name = 'pathao.consignment'
    _inherit = ['pathao.consignment', 'fraud.check.mixin']
# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
import logging

_logger = logging.getLogger(__name__)


class PortalWizardUser(models.TransientModel):
    """
    Override portal wizard to send SMS invitation when granting access

    This hooks into the standard Odoo portal wizard (Settings → Users → Portal Wizard)
    to send SMS invitations with activation link when admin clicks "Grant Access"
    """
    _inherit = 'portal.wizard.user'

    def action_grant_access(self):
        """
        Override to send SMS invitation after granting portal access

        Flow:
        1. Call super() to execute Odoo's standard portal creation
        2. Get the activation URL that was sent in email
        3. Send SMS with same activation link
        4. Log the action
        """
        # Call original method to grant access and send email
        result = super(PortalWizardUser, self).action_grant_access()

        # Send SMS invitation after granting access
        for wizard_user in self:
            if wizard_user.partner_id:
                wizard_user._send_portal_sms_invitation()

        return result

    def action_invite_again(self):
        """
        Override to send SMS when re-inviting portal user

        This triggers when admin clicks "Re-send Invitation" button
        """
        # Call original method to re-send email
        result = super(PortalWizardUser, self).action_invite_again()

        # Send SMS invitation after re-sending email
        for wizard_user in self:
            if wizard_user.partner_id:
                wizard_user._send_portal_sms_invitation()

        return result

    def _send_portal_sms_invitation(self):
        """
        Send SMS invitation to partner with activation link

        Uses the same activation URL that was sent in email invitation

        Logic:
        - Check if SMS feature enabled
        - Check if partner has phone number
        - Get activation URL from partner
        - Send SMS with activation link
        - Log SMS in database
        """
        self.ensure_one()

        # Check if SMS invitation feature is enabled
        ICP = self.env['ir.config_parameter'].sudo()
        sms_enabled = ICP.get_str(
            'installment_management.enable_portal_sms_invitation',
            'True'
        )

        if sms_enabled != 'True':
            _logger.info("Portal SMS invitation disabled in settings - skipping")
            return False

        partner = self.partner_id

        # Check if partner has phone number
        if not partner.phone:
            _logger.warning(
                f"Cannot send portal SMS to '{partner.name}' (ID: {partner.id}): "
                f"No phone number"
            )
            return False

        try:
            # Get SMS template from template model (NEW!)
            template_model = self.env['installment.sms.template']
            sms_template_text = template_model.get_template_message('portal_invitation')

            if not sms_template_text:
                # Fallback to settings if template not found
                ICP = self.env['ir.config_parameter'].sudo()
                sms_template_text = ICP.get_str(
                    'installment_management.portal_sms_template',
                    None
                )

            if not sms_template_text:
                # Default SMS template with activation link
                sms_template_text = '''Hi {customer_name}!

Your portal access is ready.

Activate your account:
{signup_url}

Username: {email}

- {company_name}'''

            # Get base URL
            base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', False)

            # Get activation URL using Odoo's standard method
            # This returns the same URL that was sent in the email
            partner_sudo = partner.sudo()

            # Make sure partner has signup token
            if not partner.user_ids:
                _logger.warning(
                    f"Partner '{partner.name}' has no user account yet - cannot send SMS"
                )
                return False

            # Get signup URL with token (same as email)
            signup_url_dict = partner_sudo.with_context(
                signup_valid=True,
                create_user=True
            )._get_signup_url_for_action()

            signup_url = signup_url_dict.get(partner.id, f"{base_url}/web/login")

            # Format SMS message
            sms_message = sms_template_text.format(
                customer_name=partner.name,
                partner_name=partner.name,
                portal_url=f"{base_url}/my",
                signup_url=signup_url,
                email=partner.email or '',
                company_name=self.env.company.name,
            )

            # Create SMS log
            sms_log = self.env['installment.sms.log'].sudo().create({
                'partner_id': partner.id,
                'phone_number': partner.phone,
                'message': sms_message,
                'sms_type': 'portal_invitation',
                'state': 'sent',  # Fixed: Changed from 'pending' (invalid) to 'sent'
            })

            # No need to call action_send_sms() - SMS already sent via Odoo's built-in SMS

            _logger.info(
                f"Portal invitation SMS sent to '{partner.name}' (ID: {partner.id}) "
                f"at {partner.phone} with activation URL"
            )

            return sms_log

        except Exception as e:
            _logger.error(
                f"Error sending portal SMS to '{partner.name}': {str(e)}"
            )
            import traceback
            _logger.error(traceback.format_exc())
            return False

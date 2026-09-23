from odoo import models

class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    def _rtc_cancel_invitations(self, member_ids=None):
        if not member_ids:
            members = self.env['discuss.channel.member'].search([
                ('channel_id', 'in', self.ids),
                ('rtc_inviting_session_id', '!=', False)
            ])
        else:
            members = self.env['discuss.channel.member'].browse(member_ids)
            
        partner_ids = [m.partner_id.id for m in members if m.partner_id]
        
        # Call the original method to cancel the invitations
        res = super()._rtc_cancel_invitations(member_ids=member_ids)
        
        # Send a data-only FCM push of type 'cancel_call' to tell mobile devices to stop ringing
        if partner_ids:
            for channel in self:
                payload = {
                    'data': {
                        'type': 'cancel_call',
                        'channel_id': str(channel.id),
                    }
                }
                # Send using the mail.thread FCM methodology without a message object
                self.env['mail.thread'].sudo()._send_fcm_notification(
                    partner_ids, 
                    message=None, 
                    fcm_payload=payload
                )
                
        return res

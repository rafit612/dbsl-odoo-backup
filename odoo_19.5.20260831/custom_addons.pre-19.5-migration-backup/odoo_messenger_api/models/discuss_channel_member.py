from odoo import models

class DiscussChannelMember(models.Model):
    _inherit = 'discuss.channel.member'

    def _rtc_invite_members(self, member_ids=None):
        # Call the original method to process the invite
        new_members = super()._rtc_invite_members(member_ids=member_ids)
        
        # Send a data-only FCM push of type 'call' to tell mobile devices to start ringing
        for member in self:
            if not new_members:
                continue
                
            partner_ids = [m.partner_id.id for m in new_members if m.partner_id]
            if not partner_ids:
                continue
                
            channel = member.channel_id
            
            # Extract caller info
            caller_name = member.partner_id.name if member.partner_id else "Incoming Call"
            
            # Get video flag from the inviting session if available
            is_video = False
            try:
                if member.rtc_session_ids:
                    is_video = any(s.is_camera_on for s in member.rtc_session_ids)
            except Exception:
                pass

            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
            avatar_url = f"{base_url}/web/image/res.partner/{member.partner_id.id}/avatar_128" if member.partner_id else ""
                
            payload = {
                'data': {
                    'type': 'call',
                    'channel_id': str(channel.id),
                    'session_id': str(member.rtc_session_ids.id) if member.rtc_session_ids else '0',
                    'caller_name': caller_name,
                    'is_video': '1' if is_video else '0',
                    'avatar_url': avatar_url,
                }
            }
            
            # Send using the mail.thread FCM methodology without a message object
            self.env['mail.thread'].sudo()._send_fcm_notification(
                partner_ids, 
                message=None, 
                fcm_payload=payload
            )
            
        return new_members

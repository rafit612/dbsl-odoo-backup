import html2text

from odoo import models, fields, api
import requests
import json
import logging
import uuid
import random
import string

_logger = logging.getLogger(__name__)


class MessengerSender(models.Model):
    _name = 'messenger.sender'
    _description = 'Messenger Sender'
    _inherit = ['mail.thread']  # Inherit mail.thread for notifications
    _sql_constraints = [
        ('unique_sender', 'unique(sender)', 'The Sender ID must be unique.')
    ]

    name = fields.Char(string="Sender Name")
    full_name = fields.Char(string="Full Name")
    profile_pic = fields.Char(string="Profile Pic")
    page_id = fields.Char(string="Page ID")
    page_name = fields.Char(string="Page Name")
    new_count = fields.Integer(string="New Message")
    total_count = fields.Integer(string="Total Message")
    email = fields.Char(string="Email")
    mobile = fields.Char(string="Mobile")
    sender = fields.Char(string="Sender ID", required=True)
    message_line_ids = fields.One2many('messenger.message', 'sender_id', string="Messages")

    # Platform detection (Facebook Messenger or Instagram)
    platform = fields.Selection([
        ('facebook', 'Facebook Messenger'),
        ('instagram', 'Instagram Direct'),
    ], string='Platform', default='facebook', required=True, index=True,
       help='Platform where this conversation originated')

    # Instagram Setup (for multiple Instagram setups)
    instagram_setup_id = fields.Many2one(
        'instagram.setup',
        string='Instagram Setup',
        help='Instagram setup used for this conversation (for multi-setup support)'
    )

    # New fields for discuss integration
    livechat_visitor_id = fields.Many2one('website.visitor', string='Livechat Visitor')
    discuss_channel_id = fields.Many2one('mail.channel', string='Discuss Channel')

    def get_lead_info(self):
        # Existing function remains the same
        setup = self.env['messenger.setup'].search([], limit=1)
        graph_url = ""
        access_token = ''
        if setup:
            for stp in setup:
                graph_url = stp.graph_url
                access_token = stp.accesstoken

            # Ensure graph_url ends with a slash
            if not graph_url.endswith('/'):
                graph_url = graph_url + '/'

            url = graph_url + self.sender

            params = {
                'fields': 'first_name,middle_name,last_name,profile_pic',
                'access_token': access_token
            }

            resp = requests.get(url, params=params)
            result = resp.json()
            if resp.status_code == 200:
                self.write({
                    'name': result.get('first_name', '') + " " + result.get('middle_name', '') + " " + result.get(
                        'last_name', ''),
                    'profile_pic': result.get('profile_pic', '')
                })

    def generate_custom_uuid(self, length=10):
        """Generate a random alphanumeric string as UUID"""
        return ''.join(random.choices(string.ascii_letters + string.digits, k=length))

    def open_discuss_chat(self):
        """Open or create a discuss chat channel for this sender"""
        self.ensure_one()

        # If we already have a discuss channel, just open it
        if self.discuss_channel_id:
            # Reset the unread message counter
            self.write({'new_count': 0})

            # Send a notification to open this channel directly in discuss
            self.env['bus.bus']._sendone(
                self.env.user.partner_id,
                'messenger.open_channel', {
                    'channel_id': self.discuss_channel_id.id,
                    'force_open': True
                }
            )

            # Also return an action to navigate to discuss with this channel
            return {
                'type': 'ir.actions.client',
                'tag': 'mail.widgets.discuss',
                'params': {
                    'default_active_id': self.discuss_channel_id.id,
                    'active_id': self.discuss_channel_id.id
                }
            }

        # No discuss channel yet, so create one
        try:
            # The user explicitly wants this exact format for the guest and channel name:
            # E.g. "[dedaark w-IG] Visitor #INS SID-758882903628394"
            platform_prefix = "INS" if self.platform == 'instagram' else "FB"
            page_prefix = f"[{self.page_name}] " if self.page_name else ""

            formatted_name = f"{page_prefix}Visitor #{platform_prefix} SID-{self.sender}"

            # Check if the website.visitor already exists
            if not self.livechat_visitor_id:
                _logger.info(f"Creating new website visitor for {formatted_name}")

                # Generate a unique access token for the visitor
                access_token = uuid.uuid4().hex

                # Create a new website visitor
                new_visitor = self.env['website.visitor'].sudo().create({
                    'access_token': access_token,
                    'country_id': 19,  # Bangladesh
                    'lang_id': self.env.ref('base.lang_en').id,
                    'timezone': 'Asia/Dhaka',
                })

                # Update the visitor name
                try:
                    new_visitor.write({
                        'display_name': formatted_name
                    })
                except Exception as e:
                    _logger.warning(f"Could not update visitor name: {e}")
                    # Try another field
                    try:
                        new_visitor.write({
                            'name': formatted_name
                        })
                    except Exception as e:
                        _logger.warning(f"Could not update visitor name (second attempt): {e}")

                self.livechat_visitor_id = new_visitor
                _logger.info(f"New visitor created with ID: {new_visitor.id}")

                # Update the sequence for discuss_channel to match
                try:
                    visitor_id = new_visitor.id
                    self.env.cr.execute(f"SELECT setval('mail_channel_id_seq', {visitor_id - 1}, true)")
                    _logger.info(f"Set discuss_channel sequence to create next ID as {visitor_id}")
                except Exception as e:
                    _logger.warning(f"Could not update sequence: {e}")
            else:
                # Update existing visitor to ensure it uses the correct formatted name
                try:
                    self.livechat_visitor_id.write({'display_name': formatted_name})
                except Exception:
                    try:
                        self.livechat_visitor_id.write({'name': formatted_name})
                    except Exception:
                        pass

            # Get the visitor
            visitor = self.livechat_visitor_id
            
            # The display_name is how the channel itself is named in discuss (left sidebar)
            display_name = formatted_name
            _logger.info(f"Using exact format for channel: {display_name}")

            # The anonymous_name is how the messages appear in chat if the user is a guest.
            anonymous_name = formatted_name

            # Use the exact format for the guest name as well so the chat header shows it correctly
            guest_name = formatted_name

            # Check if the guest already exists
            guest = self.env['mail.guest'].sudo().search([('name', '=', guest_name)], limit=1)
            if not guest:
                _logger.info(f"Creating new guest with name: {guest_name}")
                guest = self.env['mail.guest'].sudo().create({
                    'name': guest_name,
                    'timezone': 'Asia/Dhaka',
                    'country_id': 19,
                    'lang': 'en_US',
                })

            # Find messenger livechat channel
            messenger_channel = self.env['im_livechat.channel'].sudo().search([('name', '=', 'messenger')], limit=1)
            if not messenger_channel:
                _logger.info("Creating new messenger livechat channel")
                messenger_channel = self.env['im_livechat.channel'].sudo().create({
                    'name': 'messenger',
                    'button_text': 'Chat with Facebook Messenger',
                    'user_ids': [(6, 0, [self.env.ref('base.user_admin').id])],
                })

            # Create a discuss channel for this visitor
            
            # Prepare members: operator and guest
            members_to_add = [
                (0, 0, {
                    'partner_id': self.env.user.partner_id.id,
                    'is_pinned': True,
                    'is_minimized': False,
                    'fold_state': 'open',
                }),
                (0, 0, {
                    'guest_id': guest.id,
                    'is_pinned': True,
                })
            ]
            
            discuss_channel = self.env['mail.channel'].sudo().create({
                'name': display_name,  # This will now be "Avante Full Name" or "Avante sender_id"
                'channel_last_seen_partner_ids': members_to_add,
                'livechat_visitor_id': visitor.id,
                'livechat_operator_id': self.env.user.id,
                'channel_type': 'livechat',
                'uuid': self.generate_custom_uuid(),
                'country_id': 19,
                'active': True,
                'last_interest_dt': fields.Datetime.now(),
                'livechat_channel_id': messenger_channel.id,
                'anonymous_name': anonymous_name,
                'livechat_active': True,
                'rating_last_value': 0,
            })
            
            # Explicitly set the custom_channel_name on members to override frontend computation (for Odoo 18/19)
            for member in discuss_channel.channel_last_seen_partner_ids:
                if 'custom_channel_name' in member._fields:
                    try:
                        member.sudo().write({
                            'custom_channel_name': guest_name,
                            'unpin_dt': False
                        })
                    except Exception as e:
                        _logger.warning(f"Failed to set custom_channel_name on member: {e}")

            # Connect this sender to the discuss channel
            self.discuss_channel_id = discuss_channel

            # Reset unread count
            self.write({'new_count': 0})

            # Get the last 10 messages from this sender to populate the chat
            messages = self.env['messenger.message'].search([
                ('sender_id', '=', self.id),
                ('message_text', '!=', False)
            ], order='received_at desc', limit=10)

            # Reverse the order to show oldest messages first
            messages = messages.sorted(key=lambda r: r.received_at)

            # Add each message to the discuss channel
            for message in messages:
                if message.message_text:
                    message_body = f"<p>{message.message_text}</p>"

                    # Create mail.message for the discuss channel
                    mail_message = self.env['mail.message'].sudo().create({
                        'body': message_body,
                        'model': 'mail.channel',
                        'res_id': discuss_channel.id,
                        'record_name': discuss_channel.name,
                        'message_type': 'comment',
                        'subtype_id': self.env.ref('mail.mt_comment').id,
                        'author_id': False,  # Set to False for anonymous visitor
                        'author_guest_id': guest.id,
                        'is_internal': False,
                        'record_company_id': self.env.company.id,
                        'email_add_signature': True,
                    })

                    # Add message to the channel
                    discuss_channel.sudo().write({
                        'message_ids': [(4, mail_message.id)],
                    })

                    # Link this messenger message to the mail message
                    message.write({
                        'mail_message_id': mail_message.id
                    })

            # Send notification to open this channel
            self.env['bus.bus']._sendone(
                self.env.user.partner_id,
                'messenger.open_channel', {
                    'channel_id': discuss_channel.id,
                    'force_open': True
                }
            )

            # Open the discuss channel
            return {
                'type': 'ir.actions.client',
                'tag': 'mail.widgets.discuss',
                'params': {
                    'default_active_id': discuss_channel.id,
                    'active_id': discuss_channel.id
                }
            }
        except Exception as e:
            _logger.error(f"Failed to create discuss channel: {e}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': f'Error creating chat: {e}',
                    'type': 'danger',
                    'sticky': False,
                }
            }

    def mark_as_read(self):
        """Mark all messages from this sender as read"""
        self.ensure_one()
        self.write({'new_count': 0})
        return True

    def _message_post_after_hook(self, message, msg_vals):
        """Hook method to send messages to Facebook when posted in the discuss channel"""
        super(MessengerSender, self)._message_post_after_hook(message, msg_vals)

        # Only process outgoing messages (from Odoo users to the messenger contact)
        if message.author_id and not message.author_guest_id and self.discuss_channel_id and self.discuss_channel_id.id == message.res_id:
            _logger.info(f"Outgoing message detected in channel {self.discuss_channel_id.id}: {message.body}")

            # Check if this message already has a corresponding messenger message
            existing_msg = self.env['messenger.message'].search([
                ('mail_message_id', '=', message.id)
            ], limit=1)

            if existing_msg:
                _logger.info(f"Message {message.id} already has a messenger message ({existing_msg.id}), skipping")
                return

            # Extract text from the HTML body
            text = html2text.html2text(message.body) if message.body else ""
            text = text.strip()

            if text:
                # Create a messenger message and send it
                messenger_message = self.env['messenger.message'].create({
                    'sender_id': self.id,
                    'my_message_text': text,
                    'mail_message_id': message.id
                })

                # Send the message
                _logger.info(f"Sending message to Facebook: {text}")
                messenger_message.send_message_to_messenger()
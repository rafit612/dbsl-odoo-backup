from odoo import models, fields, api

class MessengerSetup(models.Model):
        _name = 'messenger.setup'
        _description = 'Facebook Messenger Setup'
        _inherit = ['mail.thread', 'mail.activity.mixin']

        name = fields.Char(string="Setup Name", default="Facebook Messenger Configuration", required=True)

        app_id = fields.Char(string="Facebook App ID", required=True, tracking=True,
                            help="Your Facebook App ID")
        app_secret = fields.Char(string="App Secret", required=True, tracking=True,
                                 help="Your Facebook App Secret")
        redirect_uri = fields.Char("Redirect URI", required=True, tracking=True,
                                   help="OAuth redirect URI (e.g., https://yourdomain.com/meta_callback)")
        fb_auth_url = fields.Text(string="FB Auth URL", default="https://www.facebook.com/v21.0/",
                                 required=True, tracking=True,
                                 help="Facebook OAuth base URL")
        graph_url = fields.Text(string="Graph API URL", default="https://graph.facebook.com/v21.0/",
                               required=True, tracking=True,
                               help="Facebook Graph API base URL")
        accesstoken = fields.Char(string="Access Token", required=True, tracking=True,
                                 help="Long-lived page access token (hidden for security)")
        verify_token = fields.Char(string="Webhook Verify Token", default="Akashnil",
                                  required=True, tracking=True,
                                  help="Webhook verification token (must match the token in your Meta App webhook settings)")

        # Queue settings for high-volume message handling
        use_queue = fields.Boolean(
            string="Use Message Queue",
            default=False,
            tracking=True,
            help="Enable asynchronous message processing using queue system. "
                 "Recommended for high-volume scenarios (e.g., when running Facebook ads)."
        )
        queue_threshold = fields.Integer(
            string="Queue Threshold (messages/hour)",
            default=100,
            help="When message volume exceeds this threshold, automatically switch to queue mode"
        )

        # Smart button fields
        page_count = fields.Integer(string="Pages", compute='_compute_page_count')
        sender_count = fields.Integer(string="Contacts", compute='_compute_sender_count')
        message_count = fields.Integer(string="Message Logs", compute='_compute_message_count')
        queue_count = fields.Integer(string="Queued Messages", compute='_compute_queue_count')

        @api.depends()
        def _compute_queue_count(self):
            for record in self:
                record.queue_count = self.env['messenger.queue'].search_count([
                    ('state', 'in', ['pending', 'retry'])
                ])

        @api.depends()
        def _compute_page_count(self):
            for record in self:
                record.page_count = self.env['messenger.page'].search_count([])

        @api.depends()
        def _compute_sender_count(self):
            for record in self:
                record.sender_count = self.env['messenger.sender'].search_count([])

        @api.depends()
        def _compute_message_count(self):
            for record in self:
                record.message_count = self.env['messenger.message'].search_count([])

        def action_view_pages(self):
            """Smart button action to view Facebook pages"""
            self.ensure_one()
            return {
                'type': 'ir.actions.act_window',
                'name': 'Facebook Pages',
                'res_model': 'messenger.page',
                'view_mode': 'list,form',
                'target': 'current',
                'domain': [],
            }

        def action_view_senders(self):
            """Smart button action to view messenger contacts"""
            self.ensure_one()
            return {
                'type': 'ir.actions.act_window',
                'name': 'Messenger Contacts',
                'res_model': 'messenger.sender',
                'view_mode': 'list,form',
                'target': 'current',
                'domain': [],
            }

        def action_view_messages(self):
            """Smart button action to view message logs"""
            self.ensure_one()
            return {
                'type': 'ir.actions.act_window',
                'name': 'Message Logs',
                'res_model': 'messenger.message',
                'view_mode': 'list,form',
                'target': 'current',
                'domain': [],
            }

        def action_view_queue(self):
            """Smart button action to view message queue"""
            self.ensure_one()
            return {
                'type': 'ir.actions.act_window',
                'name': 'Message Queue',
                'res_model': 'messenger.queue',
                'view_mode': 'list,form',
                'target': 'current',
                'domain': [('state', 'in', ['pending', 'retry'])],
            }
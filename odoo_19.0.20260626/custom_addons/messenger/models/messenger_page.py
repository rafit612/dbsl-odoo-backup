from odoo import models, fields, api
import requests
import json


class MessengerPage(models.Model):
    _name = 'messenger.page'
    _description = 'Messenger Page'

    name = fields.Char(string="Page Id", required=True)
    page_name = fields.Char(string="Page Name", required=True)
    access_token = fields.Char(string="Access Token", required=True,
                               help="Page-specific access token (hidden for security)")

    # Multi-page support
    active = fields.Boolean(string="Active", default=True, help="Uncheck to disable this page")

    # User assignment
    assigned_user_ids = fields.Many2many(
        'res.users',
        'messenger_page_user_rel',
        'page_id',
        'user_id',
        string="Assigned Users",
        help="Users who can handle messages from this page"
    )

    # Auto-assignment settings
    auto_assign = fields.Boolean(
        string="Auto Assign",
        default=True,
        help="Automatically assign new conversations to available users"
    )
    assignment_method = fields.Selection([
        ('least_busy', 'Least busy (fewest open chats)'),
        ('round_robin', 'Round robin'),
        ('random', 'Random')
    ], string="Assignment Method", default='least_busy',
       help="How to choose among the agents who are available right now.")

    # Statistics
    total_conversations = fields.Integer(
        string="Total Conversations",
        compute='_compute_statistics',
        store=False
    )
    active_conversations = fields.Integer(
        string="Active Conversations",
        compute='_compute_statistics',
        store=False
    )

    # Instagram integration
    instagram_account_id = fields.Many2one(
        'messenger.instagram.account',
        string='Instagram Account',
        help='Instagram Business Account connected to this page'
    )
    has_instagram = fields.Boolean(
        string='Has Instagram',
        compute='_compute_has_instagram',
        store=True
    )

    # sender_line_ids = fields.One2many('messenger.sender', 'page_id', string="Pages")

    _page_id_unique = models.Constraint(
        'unique(name)',
        'Page ID must be unique!',
    )

    @api.depends('instagram_account_id')
    def _compute_has_instagram(self):
        for page in self:
            page.has_instagram = bool(page.instagram_account_id)

    @api.depends('name')
    def _compute_statistics(self):
        """Compute page statistics"""
        for page in self:
            # Find messenger livechat channel
            messenger_livechat = self.env['im_livechat.channel'].sudo().search([
                ('name', '=', 'messenger')
            ], limit=1)

            if messenger_livechat:
                # Count all conversations for this page
                # Note: We'll need to enhance discuss_channel to track page_id
                page.total_conversations = self.env['discuss.channel'].sudo().search_count([
                    ('livechat_channel_id', '=', messenger_livechat.id)
                ])
                page.active_conversations = self.env['discuss.channel'].sudo().search_count([
                    ('livechat_channel_id', '=', messenger_livechat.id),
                    ('channel_type', '=', 'livechat')
                ])
            else:
                page.total_conversations = 0
                page.active_conversations = 0

    def get_next_assigned_user(self):
        """Get next user to assign conversation based on assignment method"""
        self.ensure_one()

        if not self.assigned_user_ids:
            # Return default admin if no users assigned
            return self.env.ref('base.user_admin')

        if self.assignment_method == 'round_robin':
            # Simple round-robin: cycle through assigned users
            # Get last assigned user and pick next one
            last_channel = self.env['discuss.channel'].sudo().search([
                ('livechat_channel_id.name', '=', 'messenger')
            ], order='create_date desc', limit=1)

            if last_channel and last_channel.livechat_operator_id:
                last_user = last_channel.livechat_operator_id.user_ids[0] if last_channel.livechat_operator_id.user_ids else False
                if last_user and last_user in self.assigned_user_ids:
                    user_list = list(self.assigned_user_ids)
                    current_index = user_list.index(last_user)
                    next_index = (current_index + 1) % len(user_list)
                    return user_list[next_index]

            # Return first user if no previous assignment
            return self.assigned_user_ids[0]

        elif self.assignment_method == 'least_busy':
            # Find user with least active conversations
            user_loads = {}
            for user in self.assigned_user_ids:
                count = self.env['discuss.channel'].sudo().search_count([
                    ('livechat_channel_id.name', '=', 'messenger'),
                    ('livechat_operator_id', '=', user.partner_id.id),
                    ('channel_type', '=', 'livechat')
                ])
                user_loads[user] = count

            # Return user with minimum load
            return min(user_loads, key=user_loads.get)

        else:  # random
            import random
            return random.choice(self.assigned_user_ids)

    def meta_login(self):
        setup = self.env["messenger.setup"].search([], limit=1)
        app_id = ""
        fb_auth_url = ""
        redirect_uri = ""
        if setup:
            for stp in setup:
                app_id = stp.app_id
                fb_auth_url = stp.fb_auth_url
                redirect_uri = stp.redirect_uri

        scope = 'pages_manage_metadata,pages_messaging,pages_read_engagement'  # Add additional scopes if needed
        facebook_auth_url = (
            f"{fb_auth_url}dialog/oauth?"
            f"client_id={app_id}&"
            f"redirect_uri={redirect_uri}&"
            f"scope={scope}"
        )

        # Redirect the user to Facebook's login page
        return {
            'type': 'ir.actions.act_url',
            'url': facebook_auth_url,
            'target': 'self',
        }
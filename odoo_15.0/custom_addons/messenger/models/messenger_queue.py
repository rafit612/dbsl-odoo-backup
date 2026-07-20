# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging
import json
from datetime import datetime, timedelta

_logger = logging.getLogger(__name__)


class MessengerQueue(models.Model):
    """Queue for processing incoming Facebook messages asynchronously"""
    _name = 'messenger.queue'
    _description = 'Messenger Message Queue'
    _order = 'priority desc, create_date asc'

    name = fields.Char('Reference', compute='_compute_name', store=True)

    # Message data
    sender_id = fields.Char('Facebook Sender ID', required=True, index=True)
    page_id = fields.Char('Facebook Page ID', required=True, index=True)
    message_text = fields.Text('Message Text')
    message_data = fields.Text('Full Message Data (JSON)', help='Complete Facebook webhook payload')

    # Processing state
    state = fields.Selection([
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('retry', 'Retry')
    ], string='Status', default='pending', required=True, index=True)

    priority = fields.Integer('Priority', default=10, help='Higher priority messages processed first')

    # Retry logic
    retry_count = fields.Integer('Retry Count', default=0)
    max_retries = fields.Integer('Max Retries', default=3)
    next_retry_time = fields.Datetime('Next Retry Time')

    # Error tracking
    error_message = fields.Text('Error Message')
    last_error_date = fields.Datetime('Last Error Date')

    # Processing timestamps
    processed_date = fields.Datetime('Processed Date')
    processing_time = fields.Float('Processing Time (seconds)')

    # Related records
    channel_id = fields.Many2one('mail.channel', 'Created Channel', readonly=True)
    messenger_message_id = fields.Many2one('messenger.message', 'Created Message', readonly=True)

    @api.depends('sender_id', 'create_date')
    def _compute_name(self):
        for record in self:
            record.name = f"MSG-{record.sender_id[:8]}-{record.id or 'NEW'}"

    def process_queue_item(self):
        """Process a single queue item"""
        self.ensure_one()

        # Check if already processed
        if self.state == 'done':
            _logger.warning(f"Queue item {self.id} already processed, skipping")
            return True

        # Check retry limit
        if self.retry_count >= self.max_retries:
            self.write({
                'state': 'failed',
                'error_message': f'Max retries ({self.max_retries}) exceeded'
            })
            return False

        # Mark as processing
        self.write({'state': 'processing'})

        start_time = datetime.now()

        try:
            # Parse message data
            message_data = json.loads(self.message_data) if self.message_data else {}

            # Get the page
            page = self.env['messenger.page'].sudo().search([
                ('name', '=', self.page_id),
                ('active', '=', True)
            ], limit=1)

            if not page:
                raise UserError(f"No active page found for Page ID: {self.page_id}")

            # Process message using webhook logic
            # Import here to avoid circular dependency
            from odoo.addons.messenger.controllers.webhook import MessengerWebhook
            webhook = MessengerWebhook()

            # Create request context
            import odoo
            from odoo.http import request

            # Process the message
            result = self._process_facebook_message(
                sender_id=self.sender_id,
                message_text=self.message_text,
                page_id=self.page_id,
                message_data=message_data,
                page=page
            )

            # Calculate processing time
            processing_time = (datetime.now() - start_time).total_seconds()

            # Mark as done
            self.write({
                'state': 'done',
                'processed_date': fields.Datetime.now(),
                'processing_time': processing_time,
                'channel_id': result.get('channel_id'),
                'messenger_message_id': result.get('message_id'),
                'error_message': False
            })

            _logger.info(f"Successfully processed queue item {self.id} in {processing_time:.2f}s")
            return True

        except Exception as e:
            _logger.error(f"Error processing queue item {self.id}: {str(e)}", exc_info=True)

            # Calculate next retry time (exponential backoff)
            retry_delay = 2 ** self.retry_count  # 1, 2, 4, 8 minutes
            next_retry = datetime.now() + timedelta(minutes=retry_delay)

            self.write({
                'state': 'retry',
                'retry_count': self.retry_count + 1,
                'error_message': str(e),
                'last_error_date': fields.Datetime.now(),
                'next_retry_time': next_retry
            })

            return False

    def _process_facebook_message(self, sender_id, message_text, page_id, message_data, page):
        """Process a Facebook message (extracted from webhook logic)"""
        # This method contains the core message processing logic
        # It should be called from both the webhook (for real-time) and queue (for async)

        _logger.info(f"Processing queued message from sender {sender_id}")

        # Get or create guest (Odoo 18 compatible)
        guest_name = f"Visitor #FB SID-{sender_id}"
        guest = self.env['mail.guest'].sudo().search([('name', '=', guest_name)], limit=1)
        if not guest:
            guest = self.env['mail.guest'].sudo().create({
                'name': guest_name,
                'country_id': 19,  # Bangladesh
                'timezone': 'Asia/Dhaka',
            })

        # Find or create messenger livechat channel
        messenger_channel = self.env['im_livechat.channel'].sudo().search([
            ('name', '=', 'messenger')
        ], limit=1)

        if not messenger_channel:
            messenger_channel = self.env['im_livechat.channel'].sudo().create({
                'name': 'messenger',
                'button_text': 'Chat with Facebook Messenger',
                'user_ids': [(6, 0, [self.env.ref('base.user_admin').id])],
            })

        # Get operator based on page assignment
        country = self.env['res.country'].sudo().browse(19)  # Bangladesh

        # Use page's assigned user if available
        if page.auto_assign and page.assigned_user_ids:
            assigned_user = page.get_next_assigned_user()
            operator_partner = assigned_user.partner_id
        else:
            # Odoo 15/16: _get_operator_info() does not exist — use the random
            # operator picker, falling back to admin when nobody is online.
            operator_user = None
            if hasattr(messenger_channel, '_get_random_operator'):
                operator_user = messenger_channel._get_random_operator()
            if not operator_user:
                operator_user = self.env.ref('base.user_admin')
            operator_partner = operator_user.partner_id

        # Find existing channel for this sender
        existing_sender = self.env['messenger.sender'].sudo().search([
            ('sender', '=', sender_id)
        ], limit=1)

        discuss_channel = existing_sender.discuss_channel_id if existing_sender else None

        # Create new channel if needed
        if not discuss_channel:
            # Add guest to context
            messenger_channel = messenger_channel.with_context(guest=guest)

            # Odoo 15/16: build the livechat channel vals directly — the
            # _get_livechat_discuss_channel_vals() helper (17+) does not exist
            # and _get_livechat_mail_channel_vals() has a different signature.
            channel_vals = {
                'channel_last_seen_partner_ids': [
                    (0, 0, {'partner_id': operator_partner.id}),
                    (0, 0, {'guest_id': guest.id}),
                ],
                'livechat_active': True,
                'livechat_operator_id': operator_partner.id,
                'livechat_channel_id': messenger_channel.id,
                'anonymous_name': guest_name,
                'channel_type': 'livechat',
                'name': guest_name,
                'country_id': country.id,
                'messenger_page_id': page.id,  # Track which page this belongs to
            }

            # Create channel
            discuss_channel = self.env['mail.channel'].sudo().create(channel_vals)

            # Pin channel
            for member in discuss_channel.channel_last_seen_partner_ids:
                member.sudo().write({'is_pinned': True})

            # Create sender record
            sender_record = self.env['messenger.sender'].sudo().create({
                'sender': sender_id,
                'discuss_channel_id': discuss_channel.id,
            })
        else:
            sender_record = existing_sender

        # Create message
        messenger_message = self.env['messenger.message'].sudo().create({
            'sender_id': sender_record.id,
            'message_text': message_text,
            'facebook_message_id': message_data.get('mid', f"{sender_id}_{int(datetime.now().timestamp())}"),
            'channel_id': discuss_channel.id,
            'is_outgoing': False,
        })

        # Post to discuss channel
        discuss_channel.sudo().message_post(
            body=message_text,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
            author_guest_id=guest.id,
        )

        # Notify via bus
        self.env['bus.bus']._sendone(
            discuss_channel,
            'messenger.new_message',
            {
                'sender_id': sender_id,
                'message': message_text,
                'channel_id': discuss_channel.id,
            }
        )

        return {
            'channel_id': discuss_channel.id,
            'message_id': messenger_message.id,
            'sender_id': sender_record.id,
        }

    @api.model
    def process_pending_queue(self, limit=100):
        """Process pending queue items (called by cron)"""
        _logger.info("Processing pending message queue...")

        # Get pending items
        pending = self.search([
            ('state', '=', 'pending')
        ], limit=limit, order='priority desc, create_date asc')

        # Get retry items
        retry = self.search([
            ('state', '=', 'retry'),
            ('next_retry_time', '<=', fields.Datetime.now())
        ], limit=limit)

        items = pending | retry
        _logger.info(f"Found {len(items)} items to process ({len(pending)} pending, {len(retry)} retry)")

        success_count = 0
        failed_count = 0

        for item in items:
            if item.process_queue_item():
                success_count += 1
            else:
                failed_count += 1

        _logger.info(f"Queue processing complete: {success_count} success, {failed_count} failed")

        return {
            'processed': len(items),
            'success': success_count,
            'failed': failed_count
        }

    @api.model
    def cleanup_old_queue(self, days=30):
        """Clean up old processed queue items"""
        cutoff_date = fields.Datetime.now() - timedelta(days=days)

        old_items = self.search([
            ('state', '=', 'done'),
            ('processed_date', '<', cutoff_date)
        ])

        count = len(old_items)
        old_items.unlink()

        _logger.info(f"Cleaned up {count} old queue items")
        return count

# -*- coding: utf-8 -*-
"""Conversation routing for Meta Connect.

Who gets a new conversation, what happens when nobody is free, when a waiting
customer is handed to someone else, and when a quiet conversation is closed.
Availability follows Odoo's own live chat rules: an agent counts as available
when their presence is "online", they are not on a call (if the live chat
channel blocks that) and they are under the page's open-chat cap.
"""
import logging
import random
from datetime import timedelta

import psycopg2

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# a page echo this soon after the customer wrote is an automated reply (Meta
# instant reply / away message), not a person answering
AUTO_REPLY_SECONDS = 10


class MessengerPage(models.Model):
    _inherit = 'messenger.page'

    @api.depends('page_name', 'name')
    def _compute_display_name(self):
        # `name` holds the numeric page ID; people know the page by its name
        for page in self:
            page.display_name = page.page_name or page.name

    only_online_agents = fields.Boolean(
        string="Only online agents", default=True,
        help="Give new conversations only to agents who are online in Odoo. When nobody is, "
             "the conversation waits in the Unassigned pool and is handed out as soon as an agent is free.",
    )
    max_open_chats = fields.Integer(
        string="Max open chats per agent", default=0,
        help="An agent at this many open conversations gets no new ones. 0 means no limit.",
    )
    sticky_agent = fields.Boolean(
        string="Keep returning customers with their agent", default=True,
        help="A customer who writes again goes back to the agent who handled them, if that agent is available.",
    )
    reassign_after_minutes = fields.Integer(
        string="Reassign after (minutes)", default=15,
        help="If a customer has been waiting this long without a reply, hand the conversation to another "
             "available agent and notify the supervisors. 0 disables reassignment.",
    )
    close_after_hours = fields.Integer(
        string="Close after (hours)", default=24,
        help="Close a conversation that has had no messages for this long after the team replied. "
             "It reopens by itself when the customer writes again. 0 never closes.",
    )
    supervisor_ids = fields.Many2many(
        'res.users', 'messenger_page_supervisor_rel', 'page_id', 'user_id',
        string="Supervisors", domain=[('share', '=', False)],
        help="Notified when a waiting conversation is reassigned or no agent is available.",
    )
    notify_agent_by_email = fields.Boolean(
        string="Email the agent on assignment",
        help="Also send an email to the agent each time a conversation is assigned to them.",
    )

    # -------------------------------------------------------------- selection

    @api.model
    def _messenger_open_chat_counts(self, users):
        """Open Meta conversations per agent, across all pages."""
        if not users:
            return {}
        groups = self.env['discuss.channel'].sudo()._read_group(
            [('messenger_page_id', '!=', False), ('livechat_end_dt', '=', False),
             ('livechat_operator_id', 'in', users.partner_id.ids)],
            groupby=['livechat_operator_id'], aggregates=['__count'])
        by_partner = {partner.id: count for partner, count in groups}
        return {user.id: by_partner.get(user.partner_id.id, 0) for user in users}

    def _messenger_available_agents(self, exclude=None):
        self.ensure_one()
        users = self.assigned_user_ids.filtered(lambda u: u.active and not u.share)
        if exclude:
            users -= exclude
        if self.only_online_agents:
            # sudo: res.users - presence is restricted to admins, same as im_livechat
            users = users.filtered(lambda u: u.sudo().presence_ids.status == 'online')
            livechat = self.env['im_livechat.channel'].sudo().search([('name', '=', 'messenger')], limit=1)
            if livechat.block_assignment_during_call:
                users = users.filtered(lambda u: not u.sudo().is_in_call)
        if self.max_open_chats > 0 and users:
            counts = self._messenger_open_chat_counts(users)
            users = users.filtered(lambda u: counts[u.id] < self.max_open_chats)
        return users

    def _messenger_pick_operator(self, previous_user=None, exclude=None):
        """The agent who should get a conversation now, or an empty recordset when
        nobody is available (the conversation then waits in the Unassigned pool).

        Only the routing job calls this for new conversations: it assigns one at a
        time and commits in between, so a burst of customers is spread by the real
        current load. Choosing inside each webhook request would race: parallel
        requests all see the same loads and pick the same agent.
        """
        self.ensure_one()
        page = self.sudo()
        if not page.assigned_user_ids:
            # nobody configured: keep the historical behaviour instead of pooling forever
            return self.env.ref('base.user_admin')
        candidates = page._messenger_available_agents(exclude=exclude)
        if not candidates:
            return self.env['res.users']
        if previous_user and page.sticky_agent and previous_user in candidates:
            chosen = previous_user
        elif page.assignment_method == 'round_robin':
            ordered = page.assigned_user_ids.sorted('id')
            last = self.env['discuss.channel'].sudo().search(
                [('messenger_page_id', '=', page.id), ('messenger_assigned_at', '!=', False),
                 ('livechat_operator_id', 'not in', [False, self._messenger_pool_partner().id])],
                order='messenger_assigned_at desc, id desc', limit=1).livechat_operator_id.user_ids[:1]
            start = (list(ordered).index(last) + 1) if last in ordered else 0
            rotation = list(ordered)[start:] + list(ordered)[:start]
            chosen = next(u for u in rotation if u in candidates)
        elif page.assignment_method == 'random':
            chosen = random.choice(candidates)
        else:
            counts = self._messenger_open_chat_counts(candidates)
            last_assigned = dict(self.env['discuss.channel'].sudo()._read_group(
                [('messenger_page_id', '!=', False),
                 ('livechat_operator_id', 'in', candidates.partner_id.ids)],
                groupby=['livechat_operator_id'], aggregates=['messenger_assigned_at:max']))
            epoch = fields.Datetime.to_datetime('1970-01-01 00:00:00')
            chosen = min(candidates, key=lambda u: (
                counts[u.id], last_assigned.get(u.partner_id) or epoch, u.id))
        return chosen

    def get_next_assigned_user(self):
        """Kept for callers of the old API: the agent to assign now, falling back to
        the first assigned user when nobody is available."""
        self.ensure_one()
        return self._messenger_pick_operator() or self.assigned_user_ids[:1] or self.env.ref('base.user_admin')

    @api.model
    def _messenger_pool_partner(self):
        return self.env.ref('messenger.partner_messenger_pool').sudo()

    @api.model
    def _messenger_trigger_routing(self):
        """Wake the routing job now instead of at its next minute."""
        cron = self.env.ref('messenger.ir_cron_messenger_routing', raise_if_not_found=False)
        if cron:
            # _trigger() stores the request in this transaction and wakes the job after
            # commit, so the job always sees this transaction's conversation
            cron.sudo()._trigger()

    def _messenger_commit_step(self, label, step):
        """Run one routing step in its own transaction. A conversation being written by a
        webhook at the same moment is skipped this round instead of failing the whole run."""
        try:
            step()
            self.env.cr.commit()
        except psycopg2.errors.SerializationFailure:
            self.env.cr.rollback()
            self.env.invalidate_all()
            _logger.info("Meta Connect routing: %s busy, retrying next run", label)
            self._messenger_trigger_routing()
            self.env.cr.commit()

    # ------------------------------------------------------------------- cron

    @api.model
    def _cron_messenger_routing(self):
        Channel = self.env['discuss.channel'].sudo()
        pool = self._messenger_pool_partner()
        now = fields.Datetime.now()
        open_chats = [('messenger_page_id', '!=', False), ('livechat_end_dt', '=', False)]

        # 1. hand out the Unassigned pool, oldest first
        for channel in Channel.search(open_chats + [('livechat_operator_id', 'in', [False, pool.id])],
                                      order='messenger_waiting_since asc, id asc', limit=200):
            def assign(channel=channel):
                previous = channel._messenger_previous_agent()
                agent = channel.messenger_page_id._messenger_pick_operator(previous_user=previous)
                if agent:
                    was_assigned = channel.messenger_reassign_count or previous
                    channel._messenger_set_operator(agent, reason='pool' if was_assigned else 'new')
            self._messenger_commit_step('conversation %s' % channel.id, assign)

        # 2. reassign customers left waiting
        for page in self.search([('reassign_after_minutes', '>', 0)]):
            limit = now - timedelta(minutes=page.reassign_after_minutes)
            for channel in Channel.search(open_chats + [
                    ('messenger_page_id', '=', page.id), ('livechat_operator_id', 'not in', [False, pool.id]),
                    ('messenger_waiting_since', '<=', limit), ('messenger_assigned_at', '<=', limit)]):
                if channel.messenger_escalated:
                    continue

                def reassign(channel=channel, page=page):
                    current = channel.livechat_operator_id.user_ids[:1]
                    agent = not channel.messenger_timeout_reassigned and page._messenger_pick_operator(exclude=current)
                    if agent:
                        channel._messenger_set_operator(agent, reason='timeout')
                        channel.messenger_timeout_reassigned = True
                    else:
                        channel._messenger_notify_supervisors(
                            "has been waiting over %s minutes for %s%s." % (
                                page.reassign_after_minutes, channel.livechat_operator_id.name,
                                " after one reassignment" if channel.messenger_timeout_reassigned
                                else "; no other agent is available"))
                        channel.messenger_escalated = True
                self._messenger_commit_step('conversation %s' % channel.id, reassign)

        # 3. close conversations that went quiet after the team replied
        for page in self.search([('close_after_hours', '>', 0)]):
            limit = now - timedelta(hours=page.close_after_hours)
            quiet = Channel.search(open_chats + [
                ('messenger_page_id', '=', page.id), ('messenger_waiting_since', '=', False),
                ('last_interest_dt', '<=', limit)])
            for channel in quiet:
                self._messenger_commit_step('conversation %s' % channel.id,
                                            lambda channel=channel: channel.write({'livechat_end_dt': now}))


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    messenger_assigned_at = fields.Datetime("Assigned at", readonly=True, copy=False)
    messenger_waiting_since = fields.Datetime(
        "Customer waiting since", readonly=True, copy=False,
        help="Set when the customer writes and cleared when the team replies.")
    messenger_reassign_count = fields.Integer("Reassignments", readonly=True, copy=False)
    messenger_escalated = fields.Boolean(readonly=True, copy=False)
    messenger_timeout_reassigned = fields.Boolean(
        readonly=True, copy=False,
        help="Already reassigned once for the current wait: a second timeout escalates to the supervisors "
             "instead of bouncing the customer between agents.")
    messenger_state = fields.Selection(
        [('unassigned', 'Unassigned'), ('waiting', 'Waiting for us'),
         ('replied', 'Replied'), ('closed', 'Closed')],
        string="Conversation status", compute='_compute_messenger_state', store=True, index=True)
    messenger_platform = fields.Selection(
        [('facebook', 'Facebook'), ('instagram', 'Instagram')], string="Platform", readonly=True,
        help="Set when the Meta contact is linked to the conversation.")

    @api.depends('messenger_page_id', 'livechat_end_dt', 'livechat_operator_id', 'messenger_waiting_since')
    def _compute_messenger_state(self):
        for channel in self:
            if not channel.messenger_page_id:
                channel.messenger_state = False
            elif channel.livechat_end_dt:
                channel.messenger_state = 'closed'
            elif channel._messenger_is_pooled():
                channel.messenger_state = 'unassigned'
            elif channel.messenger_waiting_since:
                channel.messenger_state = 'waiting'
            else:
                channel.messenger_state = 'replied'

    def _messenger_is_pooled(self):
        self.ensure_one()
        return self.livechat_operator_id in (
            self.env['res.partner'], self.env['messenger.page']._messenger_pool_partner())

    def _messenger_agent_partner(self):
        """The operator when it is a real agent, else an empty recordset."""
        self.ensure_one()
        return self.env['res.partner'] if self._messenger_is_pooled() else self.livechat_operator_id

    def _messenger_sender(self):
        return self.env['messenger.sender'].sudo().search([('discuss_channel_id', '=', self.id)], limit=1)

    def _messenger_previous_agent(self):
        """The last agent who worked this conversation (the pool keeps it for sticky routing)."""
        self.ensure_one()
        if not self._messenger_is_pooled():
            return self.livechat_operator_id.user_ids[:1]
        partners = self.sudo().channel_member_ids.partner_id | self.sudo().livechat_agent_partner_ids
        return partners.user_ids.filtered(lambda u: not u.share)[:1]

    # ------------------------------------------------------------- operators

    def _messenger_set_operator(self, user, reason='manual'):
        """Make ``user`` the operator (an empty recordset puts it back in the pool).
        Posts an internal note only: this never reaches the customer."""
        self.ensure_one()
        channel = self.sudo()
        old_partner = channel._messenger_agent_partner()
        new_partner = user.partner_id if user else self.env['res.partner']
        if old_partner == new_partner:
            return
        if old_partner:
            channel.channel_member_ids.filtered(lambda m: m.partner_id == old_partner).unlink()
        if new_partner and new_partner not in channel.channel_member_ids.partner_id:
            self.env['discuss.channel.member'].sudo().create({
                'channel_id': channel.id, 'partner_id': new_partner.id, 'unpin_dt': False,
                'last_interest_dt': fields.Datetime.now(),
            })
        channel.write({
            'livechat_operator_id': new_partner.id or self.env['messenger.page']._messenger_pool_partner().id,
            'messenger_assigned_at': fields.Datetime.now() if new_partner else False,
            'messenger_reassign_count': channel.messenger_reassign_count + (1 if old_partner and new_partner else 0),
            'messenger_escalated': False,
        })
        labels = {
            'new': "Assigned to %s.",
            'pool': "Assigned to %s (was waiting for a free agent).",
            'timeout': "Reassigned to %s: the customer waited without a reply.",
            'reopen': "Conversation reopened; kept with %s.",
            'manual': "Assigned to %s by " + self.env.user.name + ".",
        }
        if new_partner:
            note = labels.get(reason, labels['manual']) % new_partner.name
        else:
            note = ("Moved to the Unassigned pool by %s." % self.env.user.name if reason == 'manual'
                    else "Waiting for a free agent.")
        self.env['mail.message'].sudo().create({
            'model': 'discuss.channel', 'res_id': channel.id, 'message_type': 'notification',
            'subtype_id': self.env.ref('mail.mt_note').id, 'body': Markup('<p>%s</p>') % note,
        })
        if new_partner:
            channel._broadcast([new_partner.id])
            if channel.messenger_page_id.notify_agent_by_email:
                channel._messenger_email_agent(user)
        if reason == 'timeout':
            channel._messenger_notify_supervisors(
                "waited more than %s minutes; reassigned from %s to %s." % (
                    channel.messenger_page_id.reassign_after_minutes, old_partner.name, new_partner.name))

    def _messenger_email_agent(self, user):
        if not user.email:
            return
        link = "%s/odoo/action-mail.action_discuss?active_id=discuss.channel_%s" % (self.get_base_url(), self.id)
        self.env['mail.mail'].sudo().create({
            'subject': "New conversation: %s" % self.name,
            'email_to': user.email,
            'body_html': Markup('<p>A %s conversation from <b>%s</b> (%s) was assigned to you.</p>'
                                '<p><a href="%s">Open it in Odoo</a></p>') % (
                dict(self._fields['messenger_platform'].selection).get(self.messenger_platform, 'Meta'),
                self.name, self.messenger_page_id.page_name, link),
            'auto_delete': True,
        })

    def _messenger_notify_supervisors(self, what):
        supervisors = self.messenger_page_id.supervisor_ids
        sender = self._messenger_sender()
        if not supervisors or not sender:
            return
        sender.message_post(
            body=Markup('<p>Conversation <b>%s</b> %s</p>') % (self.name, escape(what)),
            partner_ids=supervisors.partner_id.ids,
            message_type='comment', subtype_xmlid='mail.mt_note',
        )

    # ------------------------------------------------------ message tracking

    def _messenger_track(self, message):
        """Keep the waiting timer, reopening and pool routing in step with the chat."""
        self.ensure_one()
        channel = self.sudo()
        now = fields.Datetime.now()
        if message.author_guest_id:
            vals = {'messenger_waiting_since': channel.messenger_waiting_since or now}
            reopened = bool(channel.livechat_end_dt)
            if reopened:
                vals['livechat_end_dt'] = False
            channel.write(vals)
            page = channel.messenger_page_id
            if reopened and not channel._messenger_is_pooled() and page.auto_assign and page.assigned_user_ids:
                # returning customer: keep their agent if available, else let the routing job choose
                current = channel.livechat_operator_id.user_ids[:1]
                if page.sticky_agent and current in page._messenger_available_agents():
                    self.env['mail.message'].sudo().create({
                        'model': 'discuss.channel', 'res_id': channel.id, 'message_type': 'notification',
                        'subtype_id': self.env.ref('mail.mt_note').id,
                        'body': Markup('<p>%s</p>') % ("Conversation reopened; kept with %s." % current.partner_id.name),
                    })
                    channel._broadcast([current.partner_id.id])
                else:
                    channel._messenger_set_operator(self.env['res.users'], reason='pool')
            if channel._messenger_is_pooled():
                page._messenger_trigger_routing()
            return
        if not channel.messenger_waiting_since:
            return
        # replies typed in Odoo run as the agent; echoes from Meta arrive as the public user
        from_odoo = not self.env.user.share
        if from_odoo or (now - channel.messenger_waiting_since).total_seconds() >= AUTO_REPLY_SECONDS:
            channel.write({'messenger_waiting_since': False, 'messenger_escalated': False,
                           'messenger_timeout_reassigned': False})

    # ----------------------------------------------------------- manager UI

    def action_messenger_take(self):
        self._messenger_check_manager(self.filtered(lambda c: not c._messenger_is_pooled()))
        for channel in self:
            channel._messenger_reopen_if_closed()
            channel._messenger_set_operator(self.env.user, reason='manual')
        return self.action_messenger_open()

    def action_messenger_unassign(self):
        self._messenger_check_manager(self)
        for channel in self:
            channel._messenger_set_operator(self.env['res.users'])
        self.env['messenger.page']._messenger_trigger_routing()
        return True

    def action_messenger_close(self):
        self._messenger_check_manager(self.filtered(
            lambda c: c.livechat_operator_id != self.env.user.partner_id))
        self.sudo().filtered(lambda c: not c.livechat_end_dt).write({'livechat_end_dt': fields.Datetime.now()})
        self.env['messenger.page']._messenger_trigger_routing()  # freed capacity goes to the pool now
        return True

    def action_messenger_open(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'mail.action_discuss',
            'params': {'active_id': 'discuss.channel_%s' % self.id},
        }

    def _messenger_reopen_if_closed(self):
        if self.livechat_end_dt:
            self.sudo().livechat_end_dt = False

    def _messenger_check_manager(self, others_chats):
        """Agents may take unassigned chats and close their own; touching other
        agents' chats is for live chat managers."""
        if others_chats and not self.env.user.has_group('im_livechat.im_livechat_group_manager'):
            raise UserError("Only Live Chat managers can reassign or close another agent's conversation.")


class MessengerAssignWizard(models.TransientModel):
    _name = 'messenger.assign.wizard'
    _description = 'Assign Meta conversations'

    channel_ids = fields.Many2many('discuss.channel', string="Conversations")
    user_id = fields.Many2one('res.users', string="Assign to", required=True, domain=[('share', '=', False)])
    open_chats = fields.Integer(compute='_compute_open_chats')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get('active_model') == 'discuss.channel':
            res['channel_ids'] = [(6, 0, self.env.context.get('active_ids', []))]
        return res

    @api.depends('user_id')
    def _compute_open_chats(self):
        for wizard in self:
            wizard.open_chats = self.env['messenger.page']._messenger_open_chat_counts(
                wizard.user_id).get(wizard.user_id.id, 0) if wizard.user_id else 0

    def action_assign(self):
        channels = self.channel_ids.filtered('messenger_page_id')
        channels._messenger_check_manager(channels)
        for channel in channels:
            channel._messenger_reopen_if_closed()
            channel._messenger_set_operator(self.user_id, reason='manual')
        return {'type': 'ir.actions.act_window_close'}


class MessengerSender(models.Model):
    _inherit = 'messenger.sender'

    @api.model_create_multi
    def create(self, vals_list):
        senders = super().create(vals_list)
        senders.filtered('discuss_channel_id')._messenger_sync_channel_platform()
        return senders

    def write(self, vals):
        res = super().write(vals)
        if 'discuss_channel_id' in vals or 'platform' in vals:
            self.filtered('discuss_channel_id')._messenger_sync_channel_platform()
        return res

    def _messenger_sync_channel_platform(self):
        for sender in self:
            channel = sender.discuss_channel_id.sudo()
            if channel.messenger_platform != (sender.platform or 'facebook'):
                channel.messenger_platform = sender.platform or 'facebook'

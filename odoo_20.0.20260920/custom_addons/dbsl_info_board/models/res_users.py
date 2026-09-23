from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    menu_bookmark_ids = fields.One2many('menu.bookmark', 'user_id', 'Bookmarks')

    # Browser notification permission is per browser, not per user, so the
    # browser's own answer cannot be read back on another device.  What we
    # store here is only whether we have already ASKED, so that a user who
    # declined is never nagged again -- on any device.
    dbsl_notif_prompt_state = fields.Selection([
        ('pending', 'Not asked yet'),
        ('granted', 'Allowed'),
        ('denied', 'Declined'),
    ], string='Notification Prompt', default='pending', copy=False,
        help="Whether this user has been asked for browser notification "
             "permission. Set back to 'Not asked yet' to ask again.")

    @api.model
    def set_notification_prompt_state(self, state):
        """Called by the browser once the permission dialog is resolved."""
        if state not in ('pending', 'granted', 'denied'):
            return False
        # sudo: a user is always allowed to record their own answer, even
        # though res.users is otherwise not writable by an employee.
        self.env.user.sudo().dbsl_notif_prompt_state = state
        return True

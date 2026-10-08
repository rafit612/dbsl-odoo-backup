# -*- coding: utf-8 -*-
"""Read-only windows for portal managers on Odoo apps they have no rights in.

A portal user has no ACL on hr.expense or approval.request, so reading for
them is done with sudo — which makes the scope below the only thing standing
between a manager and every record in the company. It is therefore the one
place that decides it: an active manager grant with the feature's view switch
on, narrowed to the grant's data scope. Nothing here ever writes.
"""


def portal_read_scope(env, feature, user=None):
    """Employees (sudo) whose [feature] records this portal user (default:
    the env's) may read, or None when they may read none. Internal users
    always get None: they go through Odoo's own rights instead."""
    user = user or env.user
    if not user.share:
        return None
    grant = env['kormi.access.grant'].sudo()._resolve_for_user(user.id)
    if not grant or not grant.is_manager or feature not in grant._fields or not grant[feature]:
        return None
    return env['hr.employee'].sudo().browse(grant._scoped_employee_ids())


def attachment_url(attachment):
    """A download link the reader can open: portal users have no right on the
    record the file hangs from, so theirs carries the attachment's token."""
    url = '/web/content/%d' % attachment.id
    if attachment.env.user.share:
        token = attachment.sudo().generate_access_token()[0]
        url += '?access_token=%s' % token
    return url

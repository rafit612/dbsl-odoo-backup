# -*- coding: utf-8 -*-

from odoo import http
from odoo.http import request


class InstallmentHelpController(http.Controller):
    """Render the Help & Setup page from inside Odoo.

    Visible only to administrators or members of group_installment_manager.
    Non-privileged users get a 403.
    """

    @http.route('/installment/help', type='http', auth='user', website=False)
    def installment_help(self, **kw):
        user = request.env.user
        if not (user.has_group('base.group_system')
                or user.has_group('installment_management.group_installment_manager')
                or user.has_group('installment_management.group_investment_manager')):
            return request.not_found()
        return request.render('installment_management.installment_help_setup_page')

# -*- coding: utf-8 -*-

from odoo import http
from odoo.exceptions import AccessError, MissingError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class InvestorPortal(CustomerPortal):

    def _investment_domain(self):
        # Standard portal scoping: the investor sees contracts of their whole
        # commercial entity (company + child contacts), like invoices/orders.
        partner = request.env.user.partner_id
        return [('partner_id', 'child_of', partner.commercial_partner_id.id)]

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'investment_count' in counters:
            values['investment_count'] = request.env['investment.record'].sudo().search_count(
                self._investment_domain(),
            )
        return values

    @http.route(['/my/investments', '/my/investments/page/<int:page>'], type='http', auth='user', website=True)
    def portal_my_investments(self, page=1, **kw):
        Investment = request.env['investment.record'].sudo()
        records = Investment.search(self._investment_domain(), order='create_date desc')
        values = {
            'investments': records,
            'page_name': 'investments',
            'default_url': '/my/investments',
        }
        return request.render('installment_management.portal_investments_list', values)

    @http.route(['/my/investments/<int:investment_id>'], type='http', auth='user', website=True)
    def portal_investment_detail(self, investment_id, **kw):
        try:
            investment = request.env['investment.record'].sudo().browse(investment_id)
            # sudo() bypasses ACLs/rules, so this manual ownership check is the
            # real access control: same commercial entity, or internal manager.
            partner = request.env.user.partner_id
            is_owner = (
                investment.exists()
                and investment.partner_id.commercial_partner_id == partner.commercial_partner_id
            )
            if not is_owner and not request.env.user.has_group(
                    'installment_management.group_installment_manager'):
                raise AccessError("Forbidden")
        except (AccessError, MissingError):
            return request.redirect('/my')
        values = {
            'investment': investment,
            'visible_transfers': investment.transfer_ids.filtered('visible_to_investor'),
            'page_name': 'investment_detail',
        }
        return request.render('installment_management.portal_investment_detail', values)

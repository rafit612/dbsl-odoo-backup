# -*- coding: utf-8 -*-
"""
List-view KPI banners.

Odoo 19 dropped the `banner_route` list-view attribute. We use a small JS
patch (see static/src/js/list_banner/) that fetches HTML from one of the
endpoints below and injects it above the list. Each endpoint returns a JSON
payload `{ "html": "<...>" }` rendered as Bootstrap-style KPI tiles.
"""

from odoo import http
from odoo.http import request


def _money(amount):
    if amount is None:
        return '0'
    try:
        return f'{int(amount):,}'
    except Exception:  # noqa: BLE001
        return str(amount)


def _render_tiles(tiles):
    parts = ['<div class="dbsl-list-banner">']
    for t in tiles:
        parts.append(
            f'<div class="dbsl-list-banner-tile dbsl-tile-{t["color"]}">'
            f'  <div class="dbsl-list-banner-icon"><i class="fa {t["icon"]}"></i></div>'
            f'  <div class="dbsl-list-banner-body">'
            f'    <div class="dbsl-list-banner-value">{t["value"]}</div>'
            f'    <div class="dbsl-list-banner-label">{t["label"]}</div>'
            f'  </div>'
            f'</div>'
        )
    parts.append('</div>')
    return ''.join(parts)


class InstallmentBanners(http.Controller):

    @http.route('/installment/banner/plans', type='jsonrpc', auth='user')
    def banner_plans(self):
        Plan = request.env['installment.plan']
        company = request.env.company
        domain = [('company_id', '=', company.id)]

        active_plans = Plan.search(domain + [('state', 'in', ('confirmed', 'in_progress'))])
        completed_plans = Plan.search_count(domain + [('state', '=', 'completed')])
        total_sales = sum(active_plans.mapped('total_amount'))
        avg_ticket = (total_sales / len(active_plans)) if active_plans else 0
        Schedule = request.env['installment.schedule']
        overdue = Schedule.search_count([
            ('plan_id.company_id', '=', company.id),
            ('state', '=', 'overdue'),
        ])

        return {'html': _render_tiles([
            {'label': 'Active Plans',     'value': len(active_plans),    'icon': 'fa-list',                 'color': 'info'},
            {'label': 'Completed',        'value': completed_plans,      'icon': 'fa-check-circle',         'color': 'success'},
            {'label': 'Active Volume',    'value': _money(total_sales),  'icon': 'fa-line-chart',           'color': 'primary'},
            {'label': 'Avg. Ticket',      'value': _money(avg_ticket),   'icon': 'fa-tag',                  'color': 'purple'},
            {'label': 'Overdue Schedules','value': overdue,              'icon': 'fa-exclamation-triangle', 'color': 'warning'},
        ])}

    @http.route('/installment/banner/customers', type='jsonrpc', auth='user')
    def banner_customers(self):
        Partner = request.env['res.partner']
        total = Partner.search_count([('customer_rank', '>', 0)])
        with_plans = Partner.search_count([('customer_rank', '>', 0), ('installment_plan_ids', '!=', False)])
        defaulters = 0
        good_standing = 0
        if 'payment_classification' in Partner._fields:
            defaulters = Partner.search_count([
                ('payment_classification', 'in', ('defaulter', 'partial_defaulter', 'non_payer'))
            ])
            good_standing = Partner.search_count([
                ('payment_classification', 'in', ('fully_paid_on_time', 'paying_on_time', 'repeat_customer'))
            ])

        return {'html': _render_tiles([
            {'label': 'Total Customers', 'value': total,         'icon': 'fa-id-card-o',           'color': 'info'},
            {'label': 'With Plans',      'value': with_plans,    'icon': 'fa-handshake-o',         'color': 'primary'},
            {'label': 'Good Standing',   'value': good_standing, 'icon': 'fa-check-circle',        'color': 'success'},
            {'label': 'Defaulters',      'value': defaulters,    'icon': 'fa-exclamation-triangle','color': 'warning'},
        ])}

    @http.route('/installment/banner/investors', type='jsonrpc', auth='user')
    def banner_investors(self):
        Investment = request.env['investment.record']
        company = request.env.company
        active = Investment.search([
            ('company_id', '=', company.id),
            ('state', 'in', ('confirmed', 'active', 'matured')),
        ])
        capital = sum(active.mapped('amount'))
        royalty_paid = sum(active.mapped('total_royalty_paid'))
        royalty_pending = sum(active.mapped('total_royalty_pending'))
        unique_investors = len(active.mapped('partner_id'))

        return {'html': _render_tiles([
            {'label': 'Active Investments','value': len(active),          'icon': 'fa-handshake-o', 'color': 'info'},
            {'label': 'Investors',         'value': unique_investors,     'icon': 'fa-users',       'color': 'primary'},
            {'label': 'Capital Raised',    'value': _money(capital),      'icon': 'fa-line-chart',  'color': 'success'},
            {'label': 'Royalty Paid',      'value': _money(royalty_paid), 'icon': 'fa-money',       'color': 'success'},
            {'label': 'Royalty Pending',   'value': _money(royalty_pending),'icon': 'fa-clock-o',  'color': 'warning'},
        ])}

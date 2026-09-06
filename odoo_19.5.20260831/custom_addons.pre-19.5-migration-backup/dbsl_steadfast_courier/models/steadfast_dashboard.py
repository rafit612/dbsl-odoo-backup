from odoo import models, fields, api, _
from datetime import datetime, timedelta
import json


class SteadfastDashboard(models.TransientModel):
    _name = 'steadfast.dashboard'
    _description = 'Steadfast Dashboard Analytics'

    # Summary Statistics
    total_consignments = fields.Integer(string='Total Consignments', compute='_compute_dashboard_stats')
    pending_consignments = fields.Integer(string='Pending Consignments', compute='_compute_dashboard_stats')
    in_transit_consignments = fields.Integer(string='In Transit', compute='_compute_dashboard_stats')
    delivered_consignments = fields.Integer(string='Delivered', compute='_compute_dashboard_stats')
    cancelled_consignments = fields.Integer(string='Cancelled', compute='_compute_dashboard_stats')

    # Financial Stats
    total_cod_amount = fields.Float(string='Total COD Amount', compute='_compute_financial_stats')
    pending_cod_amount = fields.Float(string='Pending COD Amount', compute='_compute_financial_stats')
    delivered_cod_amount = fields.Float(string='Delivered COD Amount', compute='_compute_financial_stats')
    current_balance = fields.Float(string='Current Balance', compute='_compute_financial_stats')

    # Performance Metrics
    delivery_success_rate = fields.Float(string='Delivery Success Rate (%)', compute='_compute_performance_stats')
    average_delivery_time = fields.Float(string='Average Delivery Time (days)', compute='_compute_performance_stats')
    return_request_count = fields.Integer(string='Return Requests', compute='_compute_performance_stats')

    # Date filters
    date_from = fields.Date(string='From Date', default=lambda self: fields.Date.today() - timedelta(days=30))
    date_to = fields.Date(string='To Date', default=fields.Date.today)

    # Charts data (JSON fields for frontend)
    delivery_status_chart = fields.Text(string='Delivery Status Chart Data', compute='_compute_chart_data')
    daily_consignments_chart = fields.Text(string='Daily Consignments Chart Data', compute='_compute_chart_data')
    cod_analytics_chart = fields.Text(string='COD Analytics Chart Data', compute='_compute_chart_data')

    @api.depends('date_from', 'date_to')
    def _compute_dashboard_stats(self):
        for record in self:
            domain = record._get_date_domain()

            # Get consignment counts by state
            consignments = self.env['steadfast.consignment'].read_group(
                domain,
                ['state'],
                ['state']
            )

            # Initialize counters
            record.total_consignments = 0
            record.pending_consignments = 0
            record.in_transit_consignments = 0
            record.delivered_consignments = 0
            record.cancelled_consignments = 0

            for group in consignments:
                count = group['state_count']
                state = group['state']

                record.total_consignments += count

                if state == 'draft':
                    record.pending_consignments += count
                elif state in ['sent', 'in_transit']:
                    record.in_transit_consignments += count
                elif state == 'delivered':
                    record.delivered_consignments += count
                elif state == 'cancelled':
                    record.cancelled_consignments += count

    @api.depends('date_from', 'date_to')
    def _compute_financial_stats(self):
        for record in self:
            domain = record._get_date_domain()

            # Total COD amounts
            consignments = self.env['steadfast.consignment'].search(domain)
            record.total_cod_amount = sum(consignments.mapped('cod_amount'))

            # Pending COD (not delivered)
            pending_consignments = consignments.filtered(lambda c: c.state != 'delivered')
            record.pending_cod_amount = sum(pending_consignments.mapped('cod_amount'))

            # Delivered COD
            delivered_consignments = consignments.filtered(lambda c: c.state == 'delivered')
            record.delivered_cod_amount = sum(delivered_consignments.mapped('cod_amount'))

            # Current balance from configuration
            config = self.env['steadfast.configuration'].search([('active', '=', True)], limit=1)
            record.current_balance = config.current_balance if config else 0.0

    @api.depends('date_from', 'date_to')
    def _compute_performance_stats(self):
        for record in self:
            domain = record._get_date_domain()

            consignments = self.env['steadfast.consignment'].search(domain)

            if consignments:
                # Delivery success rate
                delivered = consignments.filtered(lambda c: c.delivery_status in ['delivered', 'partial_delivered'])
                record.delivery_success_rate = (len(delivered) / len(consignments)) * 100

                # Average delivery time
                delivered_with_dates = delivered.filtered(lambda c: c.created_at and c.delivered_date)
                if delivered_with_dates:
                    total_days = sum([
                        (c.delivered_date - c.created_at).days
                        for c in delivered_with_dates
                    ])
                    record.average_delivery_time = total_days / len(delivered_with_dates)
                else:
                    record.average_delivery_time = 0.0
            else:
                record.delivery_success_rate = 0.0
                record.average_delivery_time = 0.0

            # Return requests
            return_domain = [
                ('request_date', '>=', record.date_from),
                ('request_date', '<=', record.date_to)
            ]
            record.return_request_count = self.env['steadfast.return.request'].search_count(return_domain)

    @api.depends('date_from', 'date_to')
    def _compute_chart_data(self):
        for record in self:
            # Delivery Status Chart (Pie Chart)
            status_data = record._get_delivery_status_chart_data()
            record.delivery_status_chart = json.dumps(status_data)

            # Daily Consignments Chart (Line Chart)
            daily_data = record._get_daily_consignments_chart_data()
            record.daily_consignments_chart = json.dumps(daily_data)

            # COD Analytics Chart (Bar Chart)
            cod_data = record._get_cod_analytics_chart_data()
            record.cod_analytics_chart = json.dumps(cod_data)

    def _get_date_domain(self):
        """Get domain for date filtering"""
        domain = []
        if self.date_from:
            domain.append(('create_date', '>=', self.date_from))
        if self.date_to:
            domain.append(('create_date', '<=', self.date_to))
        return domain

    def _get_delivery_status_chart_data(self):
        """Get data for delivery status pie chart"""
        domain = self._get_date_domain()

        status_groups = self.env['steadfast.consignment'].read_group(
            domain,
            ['delivery_status'],
            ['delivery_status']
        )

        data = {
            'labels': [],
            'datasets': [{
                'data': [],
                'backgroundColor': [
                    '#4CAF50',  # delivered - green
                    '#FF9800',  # pending - orange
                    '#2196F3',  # in_transit - blue
                    '#F44336',  # cancelled - red
                    '#9C27B0',  # others - purple
                ]
            }]
        }

        for group in status_groups:
            status = group['delivery_status']
            count = group['delivery_status_count']

            # Format status name
            status_name = status.replace('_', ' ').title() if status else 'Unknown'
            data['labels'].append(status_name)
            data['datasets'][0]['data'].append(count)

        return data

    def _get_daily_consignments_chart_data(self):
        """Get data for daily consignments line chart"""
        domain = self._get_date_domain()

        # Get daily counts
        daily_groups = self.env['steadfast.consignment'].read_group(
            domain,
            ['create_date:day'],
            ['create_date:day'],
            orderby='create_date:day'
        )

        data = {
            'labels': [],
            'datasets': [{
                'label': 'Consignments Created',
                'data': [],
                'borderColor': '#2196F3',
                'backgroundColor': 'rgba(33, 150, 243, 0.1)',
                'tension': 0.1
            }]
        }

        for group in daily_groups:
            date = group['create_date:day']
            count = group['create_date_count']

            data['labels'].append(date)
            data['datasets'][0]['data'].append(count)

        return data

    def _get_cod_analytics_chart_data(self):
        """Get data for COD analytics bar chart"""
        domain = self._get_date_domain()

        # Group by delivery status and sum COD amounts
        cod_groups = self.env['steadfast.consignment'].read_group(
            domain + [('cod_amount', '>', 0)],
            ['delivery_status', 'cod_amount'],
            ['delivery_status']
        )

        data = {
            'labels': [],
            'datasets': [{
                'label': 'COD Amount',
                'data': [],
                'backgroundColor': '#4CAF50'
            }]
        }

        for group in cod_groups:
            status = group['delivery_status']
            amount = group['cod_amount']

            status_name = status.replace('_', ' ').title() if status else 'Unknown'
            data['labels'].append(status_name)
            data['datasets'][0]['data'].append(amount)

        return data

    def refresh_dashboard(self):
        """Refresh dashboard data"""
        self._compute_dashboard_stats()
        self._compute_financial_stats()
        self._compute_performance_stats()
        self._compute_chart_data()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Dashboard Refreshed'),
                'message': _('Dashboard data has been refreshed successfully.'),
                'type': 'success'
            }
        }

    def action_view_pending_consignments(self):
        """View pending consignments"""
        action = self.env.ref('dbsl_steadfast_courier.action_steadfast_consignment').read()[0]
        action['domain'] = [('state', '=', 'draft')] + self._get_date_domain()
        action['context'] = {'search_default_draft': 1}
        return action

    def action_view_in_transit_consignments(self):
        """View in-transit consignments"""
        action = self.env.ref('dbsl_steadfast_courier.action_steadfast_consignment').read()[0]
        action['domain'] = [('state', 'in', ['sent', 'in_transit'])] + self._get_date_domain()
        action['context'] = {'search_default_in_transit': 1}
        return action

    def action_view_delivered_consignments(self):
        """View delivered consignments"""
        action = self.env.ref('dbsl_steadfast_courier.action_steadfast_consignment').read()[0]
        action['domain'] = [('state', '=', 'delivered')] + self._get_date_domain()
        action['context'] = {'search_default_delivered': 1}
        return action

    def action_sync_all_statuses(self):
        """Sync all active consignment statuses"""
        consignments = self.env['steadfast.consignment'].search([
            ('state', 'in', ['sent', 'in_transit']),
            ('consignment_id', '!=', False)
        ])

        success_count = 0
        for consignment in consignments:
            try:
                consignment.sync_status()
                success_count += 1
            except Exception:
                continue

        self.refresh_dashboard()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Status Sync Complete'),
                'message': _('%d consignments synchronized successfully.') % success_count,
                'type': 'success'
            }
        }
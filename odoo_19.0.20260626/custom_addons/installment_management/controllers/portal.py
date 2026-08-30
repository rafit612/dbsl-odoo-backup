# -*- coding: utf-8 -*-

from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager
from odoo.exceptions import AccessError, MissingError, ValidationError
from collections import OrderedDict
import logging

_logger = logging.getLogger(__name__)

# Public lookups run as sudo, so user input must never reach the ORM as a raw
# LIKE pattern ('%' would match every record) and must be long enough that the
# identifier cannot be brute-forced one character at a time.
MIN_PUBLIC_SEARCH_LEN = 4


def _escape_like(value):
    """Escape SQL LIKE wildcards in user-supplied search values."""
    return (value or '').replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def _find_employee_public(env, search_value, exact=True):
    """Resolve an employee from a public identifier (employee ID / mobile).

    v19.0.2.1.37: exact match is now the default for EVERY caller, not just
    state-changing ones — a partial/substring `ilike` match on a 4+ char
    value let anyone enumerate the employee list (many real numbers share
    any given 4-digit substring). Read-only lookups need the caller to
    already know the FULL identifier, exactly like the withdrawal request
    already required; there is no `exact=False` caller left, but the
    parameter stays so a future caller has to opt out consciously rather
    than default back into the vulnerable behavior.
    """
    value = (search_value or '').strip()
    if len(value) < MIN_PUBLIC_SEARCH_LEN:
        return env['hr.employee'].sudo().browse()
    esc = _escape_like(value)
    mobile_operator = '=ilike' if exact else 'ilike'
    return env['hr.employee'].sudo().search([
        '|',
        ('identification_id', '=ilike', esc),
        ('mobile_phone', mobile_operator, esc),
    ], limit=1)


def _find_partner_public(env, search_value):
    """Resolve a customer from a public mobile-number lookup.

    v19.0.2.1.37: switched from `ilike` (substring) to `=ilike` (exact,
    case-insensitive) for the same enumeration reason as
    `_find_employee_public` above — the caller must already know the
    customer's full phone number, not just four digits of it.
    """
    value = (search_value or '').strip()
    if len(value) < MIN_PUBLIC_SEARCH_LEN:
        return env['res.partner'].sudo().browse()
    return env['res.partner'].sudo().search([
        ('phone', '=ilike', _escape_like(value))
    ], limit=1)


class InstallmentPublicLookup(http.Controller):
    """Public lookup for installment status without login"""

    @http.route(['/installment/check'], type='http', auth='public', website=True)
    def installment_public_check(self, **kwargs):
        """Public page for checking installment status"""
        return request.render('installment_management.public_check_status', {})

    @http.route(['/installment/lookup'], type='http', auth='public', website=True, methods=['POST'])
    def installment_lookup(self, search_type='', search_value='', **kwargs):
        """Lookup installment by mobile or plan number"""
        search_value = (search_value or '').strip()
        if len(search_value) < MIN_PUBLIC_SEARCH_LEN:
            return request.render('installment_management.public_check_status', {
                'error': 'Please enter at least %d characters to search.' % MIN_PUBLIC_SEARCH_LEN
            })

        results = []
        plans = False  # Initialize plans variable
        escaped_value = _escape_like(search_value)

        if search_type == 'mobile':
            # Exact match only (v19.0.2.1.37) — a substring `ilike` match let
            # anyone enumerate customers with a 4-digit guess.
            partners = request.env['res.partner'].sudo().search([
                ('phone', '=ilike', escaped_value)
            ])
            plans = request.env['installment.plan'].sudo().search([
                ('partner_id', 'in', partners.ids),
                ('state', 'in', ['confirmed', 'in_progress', 'completed'])
            ])
        elif search_type == 'plan_id':
            # Search by plan number
            plans = request.env['installment.plan'].sudo().search([
                ('name', '=ilike', escaped_value),
                ('state', 'in', ['confirmed', 'in_progress', 'completed'])
            ])
        elif search_type == 'employee_id':
            # Search employee commission by employee ID OR mobile number
            employees = _find_employee_public(request.env, search_value)

            # If no employee found, show error
            if not employees:
                return request.render('installment_management.public_check_status', {
                    'error': 'No employee found with the provided Employee ID or Mobile Number. Please check and try again.',
                    'search_type': search_type,
                    'search_value': search_value,
                })

            if employees:
                employee = employees[0]

                # Get all commission records for this employee
                commission_records = request.env['commission.record'].sudo().search([
                    ('employee_id', '=', employee.id)
                ], order='create_date desc')

                # Get recent 20 for display
                recent_commission_records = commission_records[:20]

                # Calculate commission statistics
                forecast_commission = sum(commission_records.filtered(lambda c: c.state == 'forecast').mapped('commission_amount'))
                new_commission = sum(commission_records.filtered(lambda c: c.state == 'new').mapped('commission_amount'))
                pending_commission = sum(commission_records.filtered(lambda c: c.state == 'pending').mapped('commission_amount'))
                approved_commission = sum(commission_records.filtered(lambda c: c.state == 'approved').mapped('commission_amount'))
                paid_commission = sum(commission_records.filtered(lambda c: c.state == 'paid').mapped('commission_amount'))

                # Get all sales by this employee
                sales_plans = request.env['installment.plan'].sudo().search([
                    ('employee_id', '=', employee.id),
                    ('state', 'in', ['confirmed', 'in_progress', 'completed'])
                ])

                # Calculate sales statistics
                total_sales_amount = sum(sales_plans.mapped('total_amount'))
                total_customers = len(sales_plans.mapped('partner_id'))
                total_plans = len(sales_plans)

                # Calculate installments statistics
                all_schedules = request.env['installment.schedule'].sudo().search([
                    ('plan_id', 'in', sales_plans.ids)
                ])
                paid_installments = len(all_schedules.filtered(lambda s: s.state == 'paid'))
                pending_installments = len(all_schedules.filtered(lambda s: s.state in ['pending', 'overdue']))
                total_installments = len(all_schedules)

                # Get products sold
                product_lines = request.env['installment.plan.line'].sudo().search([
                    ('plan_id', 'in', sales_plans.ids)
                ])

                # Group products by product_id
                products_sold = {}
                for line in product_lines:
                    product_id = line.product_id.id
                    if product_id not in products_sold:
                        products_sold[product_id] = {
                            'product': line.product_id,
                            'quantity': 0,
                            'total_amount': 0,
                        }
                    products_sold[product_id]['quantity'] += line.quantity
                    products_sold[product_id]['total_amount'] += line.price_subtotal

                return request.render('installment_management.public_employee_lookup', {
                    'employee': employee,
                    'commission_records': recent_commission_records,
                    'total_commission_records': len(commission_records),
                    # Commission statistics
                    'balance': employee.commission_balance,
                    'pending_commission': pending_commission,
                    'approved_commission': approved_commission,
                    'total_earned': employee.total_commission_earned,
                    'total_withdrawn': employee.total_commission_withdrawn,
                    # Sales statistics
                    'total_sales_amount': total_sales_amount,
                    'total_customers': total_customers,
                    'total_plans': total_plans,
                    # Installments statistics
                    'paid_installments': paid_installments,
                    'pending_installments': pending_installments,
                    'total_installments': total_installments,
                    # Products sold
                    'products_sold': list(products_sold.values()),
                })

        # Check if plans were found (for mobile/plan_id searches)
        if not plans:
            error_messages = {
                'mobile': 'No installment plans found for the provided mobile number. Please check and try again.',
                'plan_id': 'No installment plan found with the provided Plan ID. Please check and try again.',
            }
            return request.render('installment_management.public_check_status', {
                'error': error_messages.get(search_type, 'No results found. Please try again.'),
                'search_type': search_type,
                'search_value': search_value,
            })

        # Get plan details
        for plan in plans:
            schedules = request.env['installment.schedule'].sudo().search([
                ('plan_id', '=', plan.id)
            ])
            paid_schedules = schedules.filtered(lambda s: s.state == 'paid')
            due_schedules = schedules.filtered(lambda s: s.state in ['pending', 'overdue'])

            # Get payment structure (booking, down payment, construction payments, etc.)
            payment_structure = request.env['installment.payment.structure'].sudo().search([
                ('plan_id', '=', plan.id)
            ])
            paid_structure = payment_structure.filtered(
                lambda p: p.invoice_id and p.invoice_id._installment_is_operationally_paid()
            )
            pending_structure = payment_structure - paid_structure

            # Calculate totals
            structure_paid_amount = sum(paid_structure.mapped('amount'))
            structure_pending_amount = sum(pending_structure.mapped('amount'))
            installment_paid_amount = sum(paid_schedules.mapped('amount'))
            installment_due_amount = sum(due_schedules.mapped('amount'))

            # Total paid = payment structure paid + installments paid
            total_paid = structure_paid_amount + installment_paid_amount
            # Total remaining = payment structure pending + installments due
            total_remaining = structure_pending_amount + installment_due_amount

            results.append({
                'plan': plan,
                'total_schedules': len(schedules),
                'paid_count': len(paid_schedules),
                'due_count': len(due_schedules),
                'paid_amount': installment_paid_amount,
                'due_amount': installment_due_amount,
                'next_due': due_schedules[0] if due_schedules else None,
                # Payment structure data
                'payment_structure': payment_structure,
                'paid_structure': paid_structure,
                'pending_structure': pending_structure,
                'structure_paid_amount': structure_paid_amount,
                'structure_pending_amount': structure_pending_amount,
                # Total paid (structure + installments)
                'total_paid': total_paid,
                'total_remaining': total_remaining,
                # Product and employee info
                'products': plan.product_line_ids,
                'employee': plan.employee_id,
            })

        return request.render('installment_management.public_lookup_results', {
            'results': results,
            'search_type': search_type,
            'search_value': search_value,
        })


class InstallmentPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        """Add installment counts to portal home"""
        values = super()._prepare_home_portal_values(counters)

        if 'installment_count' in counters:
            partner = request.env.user.partner_id
            values['installment_count'] = request.env['installment.plan'].search_count([
                ('partner_id', '=', partner.id),
                ('state', 'in', ['confirmed', 'in_progress'])
            ]) if partner else 0

        return values

    # ========== EMPLOYEE PORTAL (PUBLIC ACCESS) ==========

    @http.route(['/my/commission'], type='http', auth='public', website=True, methods=['GET', 'POST'])
    def portal_my_commission(self, employee_search='', **kwargs):
        """Employee commission portal home - PUBLIC ACCESS"""
        employee = None

        # Check if employee search value is provided
        if employee_search:
            # Search by Employee ID or Mobile Number
            employee = _find_employee_public(request.env, employee_search)

        # If no search or employee not found, show search form
        if not employee:
            return request.render('installment_management.portal_employee_search', {
                'error': 'Employee not found. Please enter your Employee ID or Mobile Number.' if employee_search else None
            })

        # Get commission data
        commission_records = request.env['commission.record'].sudo().search([
            ('employee_id', '=', employee.id)
        ], order='create_date desc', limit=50)

        # Calculate totals
        balance = employee.commission_balance
        total_earned = employee.total_commission_earned
        total_withdrawn = employee.total_commission_withdrawn
        pending = sum(request.env['commission.record'].sudo().search([
            ('employee_id', '=', employee.id),
            ('state', 'in', ('forecast', 'new', 'pending'))
        ]).mapped('commission_amount'))

        # Calculate pending withdrawal requests (submitted but not yet approved/paid)
        pending_withdrawals = request.env['commission.withdrawal'].sudo().search([
            ('employee_id', '=', employee.id),
            ('state', 'in', ['draft', 'submitted'])
        ])
        pending_withdrawal_amount = sum(pending_withdrawals.mapped('withdrawal_amount'))

        # Calculate ACTUAL available balance (excluding pending withdrawals)
        actual_available_balance = balance - pending_withdrawal_amount

        # Get sales data
        plans = request.env['installment.plan'].sudo().search([
            ('employee_id', '=', employee.id),
            ('state', 'in', ['confirmed', 'in_progress', 'completed'])
        ])

        # Get products sold
        dashboard = request.env['commission.dashboard'].sudo()
        products_sold = dashboard.get_products_sold_by_employee(employee.id, period='month')

        # Get commission config for minimum withdrawal amount
        config = request.env['commission.config'].sudo().get_active_config()

        values = {
            'employee': employee,
            'commission_records': commission_records,
            'balance': balance,
            'total_earned': total_earned,
            'total_withdrawn': total_withdrawn,
            'pending': pending,
            'pending_withdrawal_amount': pending_withdrawal_amount,  # Amount in pending withdrawal requests
            'actual_available_balance': actual_available_balance,  # Balance minus pending withdrawals
            'plans': plans,
            'products_sold': products_sold,
            'page_name': 'my_commission',
            'employee_search': employee_search,  # Pass search value for subsequent requests
            'min_withdrawal_amount': config.min_withdrawal_amount,  # Pass minimum amount to template
        }

        return request.render('installment_management.portal_my_commission', values)

    @http.route(['/my/commission/records'], type='http', auth='public', website=True)
    def portal_my_commission_records(self, page=1, sortby=None, employee_search='', **kwargs):
        """Employee commission records list - PUBLIC ACCESS"""
        # Search employee by ID or mobile
        employee = _find_employee_public(request.env, employee_search)

        if not employee:
            return request.redirect('/my/commission')

        # Paging
        records_per_page = 20
        commission_obj = request.env['commission.record'].sudo()

        domain = [('employee_id', '=', employee.id)]
        total_records = commission_obj.search_count(domain)

        pager = portal_pager(
            url='/my/commission/records',
            total=total_records,
            page=page,
            step=records_per_page
        )

        # Sorting
        sortby_options = {
            'date': {'label': _('Date'), 'order': 'create_date desc'},
            'amount': {'label': _('Amount'), 'order': 'commission_amount desc'},
        }

        if not sortby:
            sortby = 'date'

        order = sortby_options[sortby]['order']

        records = commission_obj.search(
            domain,
            order=order,
            limit=records_per_page,
            offset=pager['offset']
        )

        values = {
            'employee': employee,
            'records': records,
            'pager': pager,
            'sortby': sortby,
            'sortby_options': sortby_options,
            'page_name': 'commission_records',
        }

        return request.render('installment_management.portal_commission_records', values)

    @http.route(['/my/commission/withdrawal/request'], type='http', auth='public', website=True, methods=['POST'])
    def portal_commission_withdrawal_request(self, amount=0, employee_search='', **kwargs):
        """Request commission withdrawal - PUBLIC ACCESS"""
        # State-changing request: require an exact identifier match so a
        # partial/guessed value can never create a withdrawal for someone else.
        employee = _find_employee_public(request.env, employee_search, exact=True)

        if not employee:
            return request.redirect('/my/commission?error=no_employee')

        try:
            amount = float(amount)
            if amount <= 0:
                return request.redirect(f'/my/commission?employee_search={employee_search}&error=invalid_amount')

            # Calculate ACTUAL available balance (excluding pending withdrawals)
            pending_withdrawals = request.env['commission.withdrawal'].sudo().search([
                ('employee_id', '=', employee.id),
                ('state', 'in', ['draft', 'submitted'])  # Pending withdrawals
            ])
            pending_withdrawal_amount = sum(pending_withdrawals.mapped('withdrawal_amount'))

            # Available balance = commission balance - pending withdrawals
            actual_available_balance = employee.commission_balance - pending_withdrawal_amount

            if amount > actual_available_balance:
                return request.redirect(
                    f'/my/commission?employee_search={employee_search}&error=insufficient_balance'
                    f'&pending_withdrawals={pending_withdrawal_amount:.2f}'
                )

            # Create withdrawal request
            withdrawal = request.env['commission.withdrawal'].sudo().create({
                'employee_id': employee.id,
                'withdrawal_amount': amount,  # Fixed: use correct field name
                'state': 'submitted',
            })

            return request.redirect(f'/my/commission?employee_search={employee_search}&success=withdrawal_requested')

        except ValidationError as e:
            # Log validation errors for debugging
            error_message = str(e)
            _logger.error(f'Withdrawal validation error for employee {employee.name}: {error_message}')

            # Check if it's a minimum amount error
            if 'must be at least' in error_message or 'Minimum withdrawal amount' in error_message:
                # Extract minimum amount from error message
                config = request.env['commission.config'].sudo().get_active_config()
                min_amount = config.min_withdrawal_amount
                return request.redirect(f'/my/commission?employee_search={employee_search}&error=min_amount_error&min_amount={min_amount}')
            elif 'cannot exceed available balance' in error_message:
                return request.redirect(f'/my/commission?employee_search={employee_search}&error=insufficient_balance')
            else:
                return request.redirect(f'/my/commission?employee_search={employee_search}&error=validation_error&error_msg={error_message}')
        except Exception as e:
            # Log all other errors for debugging
            _logger.error(f'Withdrawal creation error for employee {employee.name}: {str(e)}')
            return request.redirect(f'/my/commission?employee_search={employee_search}&error=system_error')

    @http.route(['/my/sales'], type='http', auth='public', website=True)
    def portal_my_sales(self, page=1, employee_search='', **kwargs):
        """Employee sales list - PUBLIC ACCESS"""
        # Search employee by ID or mobile
        employee = _find_employee_public(request.env, employee_search)

        if not employee:
            return request.redirect('/my/commission')

        # Paging
        records_per_page = 20
        plan_obj = request.env['installment.plan'].sudo()

        domain = [
            ('employee_id', '=', employee.id),
            ('state', 'in', ['confirmed', 'in_progress', 'completed'])
        ]
        total_plans = plan_obj.search_count(domain)

        pager = portal_pager(
            url='/my/sales',
            total=total_plans,
            page=page,
            step=records_per_page
        )

        plans = plan_obj.search(
            domain,
            order='create_date desc',
            limit=records_per_page,
            offset=pager['offset']
        )

        values = {
            'employee': employee,
            'plans': plans,
            'pager': pager,
            'page_name': 'my_sales',
        }

        return request.render('installment_management.portal_my_sales', values)

    @http.route(['/my/customers'], type='http', auth='public', website=True)
    def portal_my_customers(self, employee_search='', **kwargs):
        """Employee customers list - PUBLIC ACCESS"""
        # Search employee by ID or mobile
        employee = _find_employee_public(request.env, employee_search)

        if not employee:
            return request.redirect('/my/commission')

        # Get unique customers from installment plans
        plans = request.env['installment.plan'].sudo().search([
            ('employee_id', '=', employee.id),
            ('state', 'in', ['confirmed', 'in_progress', 'completed'])
        ])

        # Group by customer
        customers_data = {}
        for plan in plans:
            partner = plan.partner_id
            if partner.id not in customers_data:
                customers_data[partner.id] = {
                    'partner': partner,
                    'total_plans': 0,
                    'total_amount': 0,
                    'paid_installments': 0,
                    'due_installments': 0,
                }

            customers_data[partner.id]['total_plans'] += 1
            customers_data[partner.id]['total_amount'] += plan.total_amount

            # Count installments
            schedules = request.env['installment.schedule'].sudo().search([
                ('plan_id', '=', plan.id)
            ])
            customers_data[partner.id]['paid_installments'] += len(schedules.filtered(lambda s: s.state == 'paid'))
            customers_data[partner.id]['due_installments'] += len(schedules.filtered(lambda s: s.state == 'pending'))

        values = {
            'employee': employee,
            'customers': list(customers_data.values()),
            'page_name': 'my_customers',
        }

        return request.render('installment_management.portal_my_customers', values)

    # ========== CUSTOMER PORTAL (PUBLIC ACCESS) ==========

    @http.route(['/my/installments'], type='http', auth='public', website=True, methods=['GET', 'POST'])
    def portal_my_installments(self, page=1, customer_search='', **kwargs):
        """Customer installment plans list - PUBLIC ACCESS"""
        partner = None

        # Check if customer search value is provided
        if customer_search:
            # Search by Mobile Number
            partner = _find_partner_public(request.env, customer_search)

        # If no search or partner not found, show search form
        if not partner:
            return request.render('installment_management.portal_customer_search', {
                'error': 'Customer not found. Please enter your registered mobile number.' if customer_search else None
            })

        # Paging
        records_per_page = 10
        plan_obj = request.env['installment.plan'].sudo()

        domain = [
            ('partner_id', '=', partner.id),
            ('state', 'in', ['confirmed', 'in_progress', 'completed'])
        ]
        total_plans = plan_obj.search_count(domain)

        pager = portal_pager(
            url='/my/installments',
            total=total_plans,
            page=page,
            step=records_per_page
        )

        plans = plan_obj.search(
            domain,
            order='create_date desc',
            limit=records_per_page,
            offset=pager['offset']
        )

        values = {
            'plans': plans,
            'pager': pager,
            'page_name': 'my_installments',
            'customer_search': customer_search,  # Pass search value
            'partner': partner,
        }

        return request.render('installment_management.portal_my_installments', values)

    @http.route(['/my/installment/<int:plan_id>'], type='http', auth='public', website=True)
    def portal_installment_detail(self, plan_id, customer_search='', **kwargs):
        """Customer installment plan detail - PUBLIC ACCESS"""
        # Search customer by mobile
        partner = _find_partner_public(request.env, customer_search)

        if not partner:
            return request.redirect('/my/installments')

        plan = request.env['installment.plan'].sudo().search([
            ('id', '=', plan_id),
            ('partner_id', '=', partner.id)
        ], limit=1)

        if not plan:
            return request.redirect(f'/my/installments?customer_search={customer_search}&error=not_found')

        # Get payment schedule
        schedules = request.env['installment.schedule'].sudo().search([
            ('plan_id', '=', plan.id)
        ], order='due_date')

        # Calculate statistics
        total_paid = sum(schedules.filtered(lambda s: s.state == 'paid').mapped('amount'))
        total_due = sum(schedules.filtered(lambda s: s.state == 'pending').mapped('amount'))
        paid_count = len(schedules.filtered(lambda s: s.state == 'paid'))
        due_count = len(schedules.filtered(lambda s: s.state == 'pending'))

        values = {
            'plan': plan,
            'schedules': schedules,
            'total_paid': total_paid,
            'total_due': total_due,
            'paid_count': paid_count,
            'due_count': due_count,
            'page_name': 'installment_detail',
            'customer_search': customer_search,  # Pass search value
        }

        return request.render('installment_management.portal_installment_detail', values)

    @http.route(['/my/installment/<int:plan_id>/print'], type='http', auth='public', website=True)
    def portal_installment_print(self, plan_id, customer_search='', **kwargs):
        """Download installment plan report - PUBLIC ACCESS"""
        # Search customer by mobile
        partner = _find_partner_public(request.env, customer_search)

        if not partner:
            return request.redirect('/my/installments')

        plan = request.env['installment.plan'].sudo().search([
            ('id', '=', plan_id),
            ('partner_id', '=', partner.id)
        ], limit=1)

        if not plan:
            return request.redirect(f'/my/installments?customer_search={customer_search}&error=not_found')

        # Generate PDF report
        # Odoo 19: _render_qweb_pdf requires report_ref as first argument
        report_action = request.env.ref('installment_management.action_report_installment_comprehensive').sudo()
        pdf = report_action._render_qweb_pdf(report_action.report_name, [plan.id])[0]

        pdfhttpheaders = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf)),
            ('Content-Disposition', f'attachment; filename="Installment_Plan_{plan.name}.pdf"')
        ]

        return request.make_response(pdf, headers=pdfhttpheaders)

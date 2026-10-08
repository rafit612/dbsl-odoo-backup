# -*- coding: utf-8 -*-
"""Expenses for internal users (hr_expense is optional).

The app follows the Odoo 20 way on every version: one expense is written,
receipt attached, then submitted on its own; approvers approve or refuse each
expense. Everything runs with the caller's OWN Odoo rights (Team Approver /
All Approver / Administrator groups and Odoo's record rules). Nothing here
uses sudo — except the read-only window for portal managers whose grant has
"View Scoped Expenses": they read (never write) the expenses of the people in
their grant's scope, see _portal_read.

Version differences handled here, not in the app:
  * Odoo 19 and 20 approve expenses one by one (`approval_state`).
  * Odoo 18 approves expense *reports* (`hr.expense.sheet`). Submitting from
    the app makes a one-expense report and submits it, so the phone keeps the
    Odoo 20 flow; approve / refuse / reset act on the expense's report.
  * Odoo 20 adds a reimbursement limit per job position
    (`is_expense_exceeding_job_position_limit`); approvers may cap it.
  * Enterprise reads receipts itself (hr_expense_extract): posting the receipt
    in the chatter makes it the main attachment, which sends it for scanning.
"""
import base64
import binascii

from odoo import fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request
from odoo.tools import html2plaintext

from ._compat import JSON, ok, err
from ._portal_read import attachment_url, portal_read_scope
from ._search import AND, SearchSpec, month_range

PAGE = 40
MAX_RECEIPT_BYTES = 10 * 1024 * 1024
GROUP_TEAM = 'hr_expense.group_hr_expense_team_approver'
GROUP_ALL = 'hr_expense.group_hr_expense_user'
GROUP_ADMIN = 'hr_expense.group_hr_expense_manager'
# The app's states, the same on every version.
STATES_18 = {'draft': 'draft', 'reported': 'draft', 'submitted': 'submitted',
             'approved': 'approved', 'done': 'paid', 'refused': 'refused'}
USER_ERRORS = (AccessError, MissingError, UserError, ValidationError)


def expense_access(user):
    """Which expense screens this INTERNAL user gets (Odoo still checks every
    read and write)."""
    env = user.env
    if 'hr.expense' not in env or user.share:
        # Portal managers may only read, within their grant's scope.
        readable = 'hr.expense' in env and portal_read_scope(env, 'can_view_expenses', user) is not None
        return {'can_use_expenses': False, 'can_approve_expenses': False,
                'can_see_all_expenses': readable, 'expenses_read_only': readable}

    def group(xmlid):
        return bool(env.ref(xmlid, raise_if_not_found=False)) and user.has_group(xmlid)

    approver = group(GROUP_TEAM) or group(GROUP_ALL) or group(GROUP_ADMIN)
    # Someone named as an employee's Expense approver may approve that person
    # even without the group.
    if not approver and 'expense_manager_id' in env['hr.employee']._fields:
        approver = bool(env['hr.employee'].sudo().search_count(
            [('expense_manager_id', '=', user.id)], limit=1))
    return {
        'can_use_expenses': bool(user.employee_id),
        'can_approve_expenses': approver,
        # Every employee's expenses (company KPIs on the dashboard).
        'can_see_all_expenses': group(GROUP_ALL) or group(GROUP_ADMIN),
        'expenses_read_only': False,
        # Expense administrators may add a category from the phone.
        'can_create_category': group(GROUP_ADMIN) or user.has_group('base.group_system'),
    }


def _flow(env):
    return 'report' if 'hr.expense.sheet' in env else 'single'


def _ref(record):
    return {'id': record.id, 'name': record.display_name} if record else None


def _has(record, field):
    return field in record._fields


def expense_search_spec(env):
    """Odoo's expense search view (hr_expense_views.xml), per version."""
    Expense = env['hr.expense']
    report = _flow(env) == 'report'                  # Odoo 18 states differ
    has_dept = 'department_id' in Expense._fields    # not on 18
    draft = ['draft', 'reported'] if report else ['draft']
    paid = ['done'] if report else ['in_payment', 'paid']
    everyone = ('all', 'to_approve')

    def month(offset):
        def dom(_env):
            start, nxt = month_range(offset)
            return [('date', '>=', start), ('date', '<', nxt)]
        return dom

    def year(_env):
        today = fields.Date.context_today(Expense)
        return [('date', '>=', today.replace(month=1, day=1))]

    filters = [
        ('my_expenses', 'My Expenses', 'who', lambda e: [('employee_id.user_id', '=', e.uid)], everyone),
        ('my_team', 'My Team', 'who', lambda e: [('employee_id.parent_id.user_id', '=', e.uid)], everyone),
        ('action_required', 'Action Required', 'action',
         [('state', 'not in', paid + ['paid', 'refused'])], None),
        ('by_company', 'Paid by Company', 'payment', [('payment_mode', '=', 'company_account')], None),
        ('by_employee', 'Paid by Employee', 'payment', [('payment_mode', '=', 'own_account')], None),
        ('draft', 'To Submit', 'state', [('state', 'in', draft)], ('mine', 'all')),
        ('submitted', 'Waiting Approval', 'state', [('state', '=', 'submitted')], ('mine', 'all')),
        ('approved', 'To Post', 'state', [('state', '=', 'approved')], ('mine', 'all')),
        ('to_pay', 'Waiting Reimbursement', 'state',
         [('state', '=', 'approved'), ('payment_mode', '=', 'own_account')], ('mine', 'all')),
        ('refused', 'Refused', 'state', [('state', '=', 'refused')], ('mine', 'all')),
        ('this_month', 'This month', 'date', month(0), None),
        ('last_month', 'Last month', 'date', month(-1), None),
        ('this_year', 'This year', 'date', year, None),
        ('all_to_post', 'All to Post', 'all', [('state', '=', 'approved')], ('all',)),
        ('all_to_pay', 'All to Pay', 'all',
         [('state', '=', 'approved' if report else 'posted'), ('payment_mode', '=', 'own_account')],
         ('all',)),
        ('all_paid', 'All Paid', 'all',
         [('state', 'in', paid), ('payment_mode', '=', 'own_account')], ('all',)),
        ('my_activities', 'My Activities', 'activity', lambda e: [('activity_user_id', '=', e.uid)], None),
        ('late_activities', 'Late Activities', 'activity',
         lambda e: [('my_activity_date_deadline', '<', fields.Date.context_today(Expense))], None),
    ]
    group_bys = [
        ('employee', 'Employee', 'employee_id'),
        ('category', 'Category', 'product_id'),
        ('status', 'Status', 'state'),
        ('reimbursement', 'Reimbursement', 'payment_mode'),
        ('month', 'Expense Date', 'date:month'),
        ('company', 'Company', 'company_id'),
    ]
    if has_dept:
        group_bys.append(('department', 'Department', 'department_id'))
    return SearchSpec(
        fields=[
            ('name', 'Expense', 'name'),
            ('employee', 'Employee', 'employee_id.name'),
            ('department', 'Department',
             'department_id.name' if has_dept else 'employee_id.department_id.name'),
            ('company', 'Company', 'company_id.name'),
        ],
        filters=filters, group_bys=group_bys)


class KormiExpenseController(http.Controller):

    # ── guards ──────────────────────────────────────────────────────────────
    def _denied(self, approve=False):
        env = request.env
        if 'hr.expense' not in env:
            return err('not_installed', 'Expenses is not installed on this Odoo.')
        if env.user.share:
            return err('internal_only', 'Expenses are available to internal users only.')
        access = expense_access(env.user)
        if approve and not access['can_approve_expenses']:
            return err('access_denied', 'You cannot approve expenses.')
        if not approve and not (access['can_use_expenses'] or access['can_approve_expenses']):
            return err('no_employee', 'Your user is not linked to an employee.')
        return None

    def _expense(self, expense_id):
        try:
            expense = request.env['hr.expense'].browse(int(expense_id or 0)).exists()
        except (TypeError, ValueError):
            return None
        if expense:
            expense.check_access('read')
        return expense

    # ── portal managers: read only ──────────────────────────────────────────
    def _portal_scope(self):
        """Employees a portal manager may read expenses of, or None (internal
        users, and portal users without the grant switch)."""
        if 'hr.expense' not in request.env:
            return None
        return portal_read_scope(request.env, 'can_view_expenses')

    @staticmethod
    def _read_only(row):
        for key in list(row):
            if key.startswith('can_'):
                row[key] = False
        row['own'] = False
        return row

    # ── payload ─────────────────────────────────────────────────────────────
    def _state(self, expense):
        if _flow(request.env) == 'report':
            return STATES_18.get(expense.state, expense.state)
        return expense.state

    def _approver_rights(self, expense):
        """can_approve / can_reset live on the expense (19, 20) or on its
        report (18)."""
        if _flow(request.env) == 'report':
            sheet = expense.sheet_id
            return (bool(sheet and sheet.can_approve), bool(sheet and sheet.can_reset))
        return bool(expense.can_approve), bool(expense.can_reset)

    def _row(self, expense):
        e = expense
        env = request.env
        state = self._state(e)
        can_approve, can_reset = self._approver_rights(e)
        own = e.employee_id.user_id == env.user
        editable = bool(e.is_editable) and state == 'draft'
        row = {
            'id': e.id,
            'name': e.name or '',
            'employee': _ref(e.employee_id),
            'own': own,
            'category': _ref(e.product_id),
            'date': str(e.date) if e.date else None,
            'total': e.total_amount_currency,
            'currency': {'id': e.currency_id.id, 'name': e.currency_id.name,
                         'symbol': e.currency_id.symbol},
            'total_company': e.total_amount,
            'company_currency': e.company_currency_id.name if _has(e, 'company_currency_id') else None,
            'quantity': e.quantity,
            'unit_price': e.price_unit,
            'fixed_cost': bool(e.product_has_cost),
            'payment_mode': e.payment_mode,
            'state': state,
            'description': e.description or '' if _has(e, 'description') else '',
            'receipts': e.nb_attachment if _has(e, 'nb_attachment') else 0,
            'manager': _ref(e.manager_id) if _has(e, 'manager_id') else None,
            'manager_user_id': e.manager_id.id if _has(e, 'manager_id') and e.manager_id else None,
            'vendor': _ref(e.vendor_id) if _has(e, 'vendor_id') else None,
            'taxes': [{'id': t.id, 'name': t.display_name} for t in e.tax_ids] if _has(e, 'tax_ids') else [],
            'report': _ref(e.sheet_id) if _has(e, 'sheet_id') else None,
            'duplicates': len(e.duplicate_expense_ids) if _has(e, 'duplicate_expense_ids') else 0,
            'can_edit': editable,
            'can_submit': editable and (own or can_approve),
            'can_delete': editable,
            'can_approve': can_approve and state == 'submitted',
            'can_refuse': can_approve and state in ('submitted', 'approved'),
            'can_reset': can_reset and state in ('submitted', 'approved', 'refused'),
        }
        if _has(e, 'is_expense_exceeding_job_position_limit'):           # Odoo 20
            row['over_limit'] = bool(e.is_expense_exceeding_job_position_limit)
            row['limit'] = e.expense_job_position_limit_amount_currency or None
            row['can_cap'] = bool(row['over_limit'] and row['can_approve'])
        return row

    def _refusal(self, expense):
        """The reason Odoo logged when it refused this expense, if any."""
        if self._state(expense) != 'refused':
            return None
        holder = expense.sheet_id if _has(expense, 'sheet_id') and expense.sheet_id else expense
        # Odoo posts the reason from a template with the Discussions subtype.
        comment = request.env.ref('mail.mt_comment')
        message = holder.message_ids.filtered(lambda m: m.subtype_id == comment)[:1]
        if not message:
            return None
        return html2plaintext(message.body or '').strip() or None

    # ── read ────────────────────────────────────────────────────────────────
    @http.route('/kormi/api/v1/expenses/meta', type=JSON, auth='user')
    def meta(self, **kw):
        env = request.env
        if self._portal_scope() is not None:
            company = env.company.sudo()
            return ok({
                'flow': _flow(env), 'employee': None, 'read_only': True,
                'currency': company.currency_id.name,
                'currencies': [{'id': company.currency_id.id, 'name': company.currency_id.name,
                                'symbol': company.currency_id.symbol}],
                'categories': [], 'payment_modes': [], 'default_payment_mode': None,
                'receipt_scan': False, 'job_limits': False,
                'form': {'choose_employee': False, 'manager': False, 'vendor': False,
                         'taxes': []},
                'search': expense_search_spec(env).describe(),
                **expense_access(env.user),
            })
        denied = self._denied()
        if denied:
            return denied
        Product = env['product.product']
        # Odoo web's own domain for the expense category field.
        categories = Product.search([('can_be_expensed', '=', True),
                                     ('company_id', 'in', [env.company.id, False])],
                                    order='name')
        company = env.company
        currencies = company.currency_id
        if env.user.has_group('base.group_multi_currency'):
            currencies |= env['res.currency'].search([('active', '=', True)])
        Expense = env['hr.expense']
        return ok({
            'flow': _flow(env),
            'employee': _ref(env.user.employee_id),
            'currency': company.currency_id.name,
            'currencies': [{'id': c.id, 'name': c.name, 'symbol': c.symbol} for c in currencies],
            'categories': [{
                'id': p.id, 'name': p.display_name,
                'fixed_cost': bool(p.standard_price),
                'unit_price': p.standard_price,
                'uom': p.uom_id.name if p.uom_id else None,
                'description': p.description_purchase or '' if _has(p, 'description_purchase') else '',
            } for p in categories],
            'payment_modes': [{'id': key, 'name': label} for key, label in
                              Expense._fields['payment_mode']._description_selection(env)],
            'default_payment_mode': Expense.default_get(['payment_mode']).get('payment_mode', 'own_account'),
            # Enterprise reads the receipt (amount, date, vendor) by itself.
            'receipt_scan': 'extract_state' in Expense._fields,
            'suggested_categories': [n for n in self.SUGGESTED_CATEGORIES
                                     if n.lower() not in {p.name.lower() for p in categories}],
            'job_limits': 'is_expense_exceeding_job_position_limit' in Expense._fields,
            # Odoo's form: who may file for others, pick the manager, taxes.
            'form': {
                'choose_employee': len(self._choices('employee', limit=2)) > 1,
                'manager': 'manager_id' in Expense._fields,
                'vendor': 'vendor_id' in Expense._fields,
                'taxes': [{'id': t.id, 'name': t.display_name} for t in self._taxes()],
            },
            # Odoo's own search view: search fields, filters, group by.
            'search': expense_search_spec(env).describe(),
            **expense_access(env.user),
        })

    @http.route('/kormi/api/v1/expenses/list', type=JSON, auth='user')
    def list(self, scope='mine', state=None, offset=0, limit=PAGE, search=None,
             search_in=None, filters=None, group_by=None, group_value=None, **kw):
        """One scope (mine / to_approve / all) narrowed like Odoo's search view:
        `search` in `search_in`, `filters` keys, `group_by` (groups only) or
        `group_by` + `group_value` (the rows of one group)."""
        env = request.env
        portal = self._portal_scope()
        if portal is None:
            denied = self._denied(approve=scope in ('to_approve', 'all'))
            if denied:
                return denied
            Expense = env['hr.expense']
            if scope == 'all' and not expense_access(env.user)['can_see_all_expenses']:
                return err('access_denied', 'Only All Approvers and Administrators see every expense.')
            base = []
        else:
            # Read only: everything of the people in the grant's scope.
            Expense = env['hr.expense'].sudo()
            scope = 'all'
            base = [('employee_id', 'in', portal.ids)]
        employees = env.user.employee_ids
        if scope == 'to_approve':
            domain = [('state', '=', 'submitted'), ('employee_id', 'not in', employees.ids)]
        else:
            domain = [] if scope == 'all' else [('employee_id', 'in', employees.ids)]
            if state == 'draft':
                domain.append(('state', 'in', ['draft', 'reported']
                               if _flow(env) == 'report' else ['draft']))
            elif state == 'open':
                domain.append(('state', 'in', ['submitted', 'approved', 'posted', 'in_payment']))
            elif state == 'submitted':
                domain.append(('state', '=', 'submitted'))
            elif state == 'to_pay':
                # Approved but not paid yet — the dashboard's "Approved, unpaid".
                domain.append(('state', 'in', ['approved', 'posted', 'in_payment']))
            elif state == 'done':
                domain.append(('state', 'in', ['paid', 'done', 'refused']))
        spec = expense_search_spec(env)
        domain = AND([base, domain, spec.domain(env, search, search_in, filters)])
        if group_by and group_value is None:
            groups = spec.groups(Expense, domain, group_by, ['total_amount:sum'])
            if groups is None:
                return err('bad_request', 'Unknown group by.')
            return ok({'groups': groups, 'count': sum(g['count'] for g in groups),
                       'currency': env.company.currency_id.symbol})
        if group_by:
            domain = AND([domain, spec.group_domain(Expense, group_by, group_value)])
        expenses = Expense.search(domain, order='date desc, id desc',
                                  offset=int(offset or 0), limit=min(int(limit or PAGE), 200))
        rows = [self._row(e) for e in expenses]
        if portal is not None:
            rows = [self._read_only(r) for r in rows]
        if scope == 'to_approve':
            rows = [r for r in rows if r['can_approve'] or r['can_refuse']]
        totals = {}
        if scope == 'mine':
            for state_key, amount in Expense._read_group(
                    [('employee_id', 'in', employees.ids)], ['state'], ['total_amount:sum']):
                key = STATES_18.get(state_key, state_key) if _flow(env) == 'report' else state_key
                totals[key] = totals.get(key, 0) + (amount or 0)
        return ok({'expenses': rows, 'totals': totals,
                   'count': Expense.search_count(domain)})

    @http.route('/kormi/api/v1/expenses/summary', type=JSON, auth='user')
    def summary(self, **kw):
        """Dashboard numbers: mine, waiting for my approval and, for
        All Approvers / Administrators, the company's month so far. Counted
        with the caller's own rights, so each person sees only their share.
        Portal managers: their scope's numbers, read only."""
        portal = self._portal_scope()
        if portal is not None:
            return ok(self._portal_summary(portal))
        denied = self._denied()
        if denied and not expense_access(request.env.user)['can_approve_expenses']:
            return denied
        env = request.env
        Expense = env['hr.expense']
        report = _flow(env) == 'report'
        employees = env.user.employee_ids

        def bucket(domain):
            [(count, amount)] = Expense._read_group(domain, [], ['__count', 'total_amount:sum'])
            return {'count': count, 'amount': amount or 0.0}

        draft = ['draft', 'reported'] if report else ['draft']
        data = {
            'currency': env.company.currency_id.name,
            'symbol': env.company.currency_id.symbol,
            'mine': {
                'draft': bucket([('employee_id', 'in', employees.ids), ('state', 'in', draft)]),
                'submitted': bucket([('employee_id', 'in', employees.ids), ('state', '=', 'submitted')]),
                'to_pay': bucket([('employee_id', 'in', employees.ids), ('state', 'in',
                                  ['approved', 'posted', 'in_payment']),
                                  ('payment_mode', '=', 'own_account')]),
            },
        }
        if expense_access(env.user)['can_approve_expenses']:
            queue = Expense.search([('state', '=', 'submitted'),
                                    ('employee_id', 'not in', employees.ids)])
            queue = queue.filtered(lambda e: self._approver_rights(e)[0])
            data['to_approve'] = {'count': len(queue),
                                  'amount': sum(queue.mapped('total_amount'))}
        if expense_access(env.user)['can_see_all_expenses']:
            month_start = fields.Date.context_today(Expense).replace(day=1)
            data['company'] = {
                'this_month': bucket([('date', '>=', month_start),
                                      ('state', 'not in', draft + ['refused'])]),
                'approved_unpaid': bucket([('state', 'in', ['approved', 'posted', 'in_payment'])]),
                'refused_month': bucket([('date', '>=', month_start), ('state', '=', 'refused')]),
            }
        return ok(data)

    def _portal_summary(self, portal):
        env = request.env
        Expense = env['hr.expense'].sudo()
        draft = ['draft', 'reported'] if _flow(env) == 'report' else ['draft']
        base = [('employee_id', 'in', portal.ids)]

        def bucket(domain):
            [(count, amount)] = Expense._read_group(base + domain, [],
                                                    ['__count', 'total_amount:sum'])
            return {'count': count, 'amount': amount or 0.0}

        month_start = fields.Date.context_today(Expense).replace(day=1)
        company = env.company.sudo()
        return {
            'currency': company.currency_id.name, 'symbol': company.currency_id.symbol,
            'read_only': True,
            'company': {
                'this_month': bucket([('date', '>=', month_start),
                                      ('state', 'not in', draft + ['refused'])]),
                'approved_unpaid': bucket([('state', 'in', ['approved', 'posted', 'in_payment'])]),
                'refused_month': bucket([('date', '>=', month_start), ('state', '=', 'refused')]),
                'waiting': bucket([('state', '=', 'submitted')]),
            },
        }

    @http.route('/kormi/api/v1/expenses/get', type=JSON, auth='user')
    def get(self, expense_id=None, **kw):
        portal = self._portal_scope()
        if portal is not None:
            try:
                expense = request.env['hr.expense'].sudo().browse(int(expense_id or 0)).exists()
            except (TypeError, ValueError):
                expense = None
            if not expense or expense.employee_id not in portal:
                return err('not_found', 'Expense not found.')
        else:
            denied = self._denied()
            if denied and not expense_access(request.env.user)['can_approve_expenses']:
                return denied
            try:
                expense = self._expense(expense_id)
            except AccessError:
                return err('access_denied', 'You cannot open this expense.')
            if not expense:
                return err('not_found', 'Expense not found.')
        row = self._row(expense)
        row['refused_reason'] = self._refusal(expense)
        Attachment = request.env['ir.attachment']
        if portal is not None:
            Attachment = Attachment.sudo()
        row['attachments'] = [{
            'id': a.id, 'name': a.name, 'mimetype': a.mimetype,
            'url': attachment_url(a),
        } for a in Attachment.search(
            [('res_model', '=', 'hr.expense'), ('res_id', '=', expense.id)], order='id')]
        if row['duplicates']:
            duplicates = expense.duplicate_expense_ids[:10]
            if portal is not None:
                duplicates = duplicates.filtered(lambda d: d.employee_id in portal)
            row['duplicate_list'] = [self._row(d) for d in duplicates]
        if portal is not None:
            row = self._read_only(row)
            row['duplicate_list'] = [self._read_only(d) for d in row.get('duplicate_list', [])]
        return ok(row)

    # ── write ───────────────────────────────────────────────────────────────
    def _values(self, data, expense=None):
        env = request.env
        vals = {}
        for key in ('name', 'description'):
            if key in data and key in env['hr.expense']._fields:
                vals[key] = (data.get(key) or '').strip()
        if data.get('date'):
            vals['date'] = fields.Date.to_date(data['date'])
        if data.get('category_id'):
            vals['product_id'] = int(data['category_id'])
        if data.get('currency_id'):
            vals['currency_id'] = int(data['currency_id'])
        if data.get('payment_mode'):
            vals['payment_mode'] = data['payment_mode']
        product = env['product.product'].browse(vals.get('product_id')) if vals.get('product_id') \
            else (expense.product_id if expense else env['product.product'])
        if product and product.standard_price:
            # Fixed-cost category (mileage…): the person enters a quantity.
            if data.get('quantity') is not None:
                vals['quantity'] = float(data['quantity'])
        elif data.get('amount') is not None:
            vals['total_amount_currency'] = float(data['amount'])
        # The rest of Odoo's expense form. Each choice is re-checked against
        # what Odoo's own form offers this person (see /expenses/choices).
        if data.get('employee_id'):
            employee_id = int(data['employee_id'])
            if employee_id not in self._choices('employee', ids=[employee_id]):
                raise AccessError('You cannot file an expense for this employee.')
            vals['employee_id'] = employee_id
        if 'manager_id' in data and _has(env['hr.expense'], 'manager_id'):
            manager_id = int(data['manager_id'] or 0)
            if manager_id and manager_id not in self._choices('manager', ids=[manager_id]):
                raise AccessError('This person cannot approve expenses.')
            vals['manager_id'] = manager_id or False
        if 'vendor_id' in data and _has(env['hr.expense'], 'vendor_id'):
            vals['vendor_id'] = int(data['vendor_id'] or 0) or False
        if 'tax_ids' in data:
            allowed = set(self._taxes().ids)
            vals['tax_ids'] = [(6, 0, [int(t) for t in data['tax_ids'] or [] if int(t) in allowed])]
        return vals

    # ── choices for the form's pickers ──────────────────────────────────────
    def _choices(self, kind, search=None, ids=None, limit=20):
        """{id: name} Odoo's form would offer this person for `kind`."""
        env = request.env
        domain = []
        if kind == 'employee':
            # Odoo's own rule: yourself, your team as an approver, everyone
            # as an officer (hr.employee.filter_for_expense).
            Model = env['hr.employee']
            domain = [('filter_for_expense', '=', True), ('company_id', 'in', env.companies.ids)]
        elif kind == 'manager':
            Model = env['res.users']
            team = env.ref('hr_expense.group_hr_expense_team_approver')
            gfield = 'all_group_ids' if 'all_group_ids' in Model._fields else 'groups_id'
            domain = [('share', '=', False), '|',
                      ('employee_id.expense_manager_id', 'in', env.uid),
                      (gfield, 'in', team.ids)]
        elif kind == 'vendor':
            Model = env['res.partner']
        else:
            return {}
        if ids is not None:
            domain = domain + [('id', 'in', ids)]
        if search:
            domain = domain + [('name', 'ilike', search)]
        records = Model.search(domain, limit=limit, order='name')
        return {r.id: r.display_name for r in records}

    def _taxes(self):
        env = request.env
        if 'account.tax' not in env:
            return env['res.partner'].browse()
        return env['account.tax'].search([
            ('type_tax_use', '=', 'purchase'),
            ('company_id', 'in', env.company.ids + env.company.parent_ids.ids)])

    # Common expense categories offered when a company has none (or few).
    SUGGESTED_CATEGORIES = ('Transport', 'Fuel', 'Meals', 'Mobile & Internet',
                            'Office Supplies', 'Repairs & Maintenance', 'Travel & Accommodation',
                            'Courier & Delivery', 'Other')

    @http.route('/kormi/api/v1/expenses/category/create', type=JSON, auth='user')
    def category_create(self, name=None, unit_price=0.0, **kw):
        """An expense category (a product that can be expensed), made by an
        expense administrator from the phone."""
        denied = self._denied()
        if denied:
            return denied
        env = request.env
        if not expense_access(env.user)['can_create_category']:
            return err('access_denied', 'Only expense administrators can add categories.')
        name = (name or '').strip()
        if not name:
            return err('bad_request', 'A category needs a name.')
        Product = env['product.product']
        existing = Product.search([('can_be_expensed', '=', True), ('name', '=ilike', name),
                                   ('company_id', 'in', [env.company.id, False])], limit=1)
        if existing:
            return ok({'id': existing.id, 'name': existing.display_name, 'existing': True})
        vals = {'name': name, 'can_be_expensed': True, 'purchase_ok': True, 'sale_ok': False,
                'standard_price': float(unit_price or 0)}
        vals['type'] = 'service'
        try:
            # Only after the Expense Administrator check above: Odoo 19/20
            # give that group no product rights, so this one narrow record (a
            # service marked "Can be expensed") is made on their behalf.
            product = env['product.template'].sudo().create(vals).product_variant_id
        except USER_ERRORS as exc:
            return err('refused', str(exc.args[0] if exc.args else exc)[:300])
        return ok({'id': product.id, 'name': product.display_name, 'existing': False,
                   'fixed_cost': bool(product.standard_price),
                   'unit_price': product.standard_price})

    @http.route('/kormi/api/v1/expenses/choices', type=JSON, auth='user')
    def choices(self, kind=None, search=None, **kw):
        """Pickers on the form: kind = employee | manager | vendor."""
        denied = self._denied()
        if denied:
            return denied
        found = self._choices(kind, search=(search or '').strip() or None)
        return ok({'choices': [{'id': i, 'name': n} for i, n in found.items()]})

    def _attach(self, expense, receipt):
        """Attach a receipt through the chatter, so it becomes the main
        attachment (Enterprise then scans it)."""
        name = (receipt.get('name') or 'receipt.jpg')[:120]
        try:
            raw = base64.b64decode(receipt.get('data') or '', validate=True)
        except (binascii.Error, ValueError):
            raise UserError('The receipt could not be read.')
        if not raw:
            return
        if len(raw) > MAX_RECEIPT_BYTES:
            raise UserError('The receipt is larger than 10 MB.')
        attachment = request.env['ir.attachment'].create({
            'name': name, 'raw': raw, 'res_model': 'hr.expense', 'res_id': expense.id,
            'mimetype': receipt.get('mimetype') or None,
        })
        expense.message_post(body='Receipt added from Kormi HR.', attachment_ids=attachment.ids)

    @http.route('/kormi/api/v1/expenses/save', type=JSON, auth='user')
    def save(self, expense_id=None, data=None, receipts=None, submit=False, **kw):
        """Create or edit a draft expense, attach receipts, optionally submit."""
        denied = self._denied()
        if denied:
            return denied
        env = request.env
        data = data or {}
        try:
            if expense_id:
                expense = self._expense(expense_id)
                if not expense:
                    return err('not_found', 'Expense not found.')
                if not self._row(expense)['can_edit']:
                    return err('locked', 'This expense can no longer be changed.')
                vals = self._values(data, expense)
                if vals:
                    expense.write(vals)
            else:
                if not env.user.employee_id:
                    return err('no_employee', 'Your user is not linked to an employee.')
                vals = self._values(data)
                if not vals.get('product_id'):
                    return err('missing_category', 'Choose a category.')
                vals.setdefault('name', vals.get('description') or
                                env['product.product'].browse(vals['product_id']).name)
                vals.setdefault('employee_id', env.user.employee_id.id)
                expense = env['hr.expense'].create(vals)
            for receipt in receipts or []:
                self._attach(expense, receipt)
            if submit:
                self._submit(expense)
        except USER_ERRORS as exc:
            request.env.cr.rollback()
            return err('refused', str(exc.args[0] if exc.args else exc))
        except (TypeError, ValueError):
            request.env.cr.rollback()
            return err('bad_request', 'Some values could not be read.')
        return ok(self._row(expense))

    def _submit(self, expense):
        if _flow(request.env) == 'report':                                 # Odoo 18
            sheet = expense.sheet_id
            if not sheet:
                sheet = expense._create_sheets_from_expense()
            sheet.action_submit_sheet()
        else:                                                              # 19, 20
            expense.action_submit()

    @http.route('/kormi/api/v1/expenses/submit', type=JSON, auth='user')
    def submit(self, expense_id=None, **kw):
        return self._act(expense_id, 'submit')

    @http.route('/kormi/api/v1/expenses/delete', type=JSON, auth='user')
    def delete(self, expense_id=None, **kw):
        return self._act(expense_id, 'delete')

    @http.route('/kormi/api/v1/expenses/approve', type=JSON, auth='user')
    def approve(self, expense_id=None, confirm_duplicates=False, **kw):
        return self._act(expense_id, 'approve', confirm_duplicates=confirm_duplicates)

    @http.route('/kormi/api/v1/expenses/refuse', type=JSON, auth='user')
    def refuse(self, expense_id=None, reason=None, **kw):
        return self._act(expense_id, 'refuse', reason=reason)

    @http.route('/kormi/api/v1/expenses/reset', type=JSON, auth='user')
    def reset(self, expense_id=None, **kw):
        return self._act(expense_id, 'reset')

    @http.route('/kormi/api/v1/expenses/cap', type=JSON, auth='user')
    def cap(self, expense_id=None, **kw):
        return self._act(expense_id, 'cap')

    def _act(self, expense_id, action, **options):
        denied = self._denied(approve=action in ('approve', 'refuse', 'cap'))
        if denied and action == 'reset' and expense_access(request.env.user)['can_approve_expenses']:
            denied = None
        if denied:
            return denied
        try:
            expense = self._expense(expense_id)
        except AccessError:
            return err('access_denied', 'You cannot open this expense.')
        if not expense:
            return err('not_found', 'Expense not found.')
        row = self._row(expense)
        allowed = {'submit': 'can_submit', 'delete': 'can_delete', 'approve': 'can_approve',
                   'refuse': 'can_refuse', 'reset': 'can_reset', 'cap': 'can_cap'}[action]
        if not row.get(allowed):
            return err('not_allowed', 'You cannot do that with this expense now.')
        report = _flow(request.env) == 'report'
        try:
            if action == 'submit':
                self._submit(expense)
            elif action == 'delete':
                expense.unlink()
                return ok({'id': int(expense_id), 'deleted': True})
            elif action == 'approve':
                if report:
                    result = expense.sheet_id.action_approve_expense_sheets()
                else:
                    result = expense.action_approve()
                if isinstance(result, dict) and result.get('res_model') == 'hr.expense.approve.duplicate':
                    # Odoo asks the approver to confirm a possible duplicate.
                    if not options.get('confirm_duplicates'):
                        return err('duplicates', 'This looks like an expense that was already '
                                   'submitted. Approve anyway?',
                                   duplicates=[self._row(d) for d in expense.duplicate_expense_ids[:10]])
                    wizard_vals = {'expense_ids': [(6, 0, expense.ids)]}
                    if report:
                        wizard_vals['sheet_ids'] = [(6, 0, expense.sheet_id.ids)]
                    request.env['hr.expense.approve.duplicate'].create(wizard_vals).action_approve()
            elif action == 'refuse':
                reason = (options.get('reason') or '').strip()
                if not reason:
                    return err('reason_required', 'Say why the expense is refused.')
                if report:
                    expense.sheet_id._check_can_refuse()
                    request.env['hr.expense.refuse.wizard'].create({
                        'reason': reason, 'sheet_ids': [(6, 0, expense.sheet_id.ids)],
                    }).action_refuse()
                else:
                    expense.action_refuse()          # raises when not allowed
                    request.env['hr.expense.refuse.wizard'].create({
                        'reason': reason, 'expense_ids': [(6, 0, expense.ids)],
                    }).action_refuse()
            elif action == 'reset':
                if report:
                    expense.sheet_id.action_reset_expense_sheets()
                else:
                    expense.action_reset()
            elif action == 'cap':
                expense.action_cap_reimbursement_to_policy()
        except USER_ERRORS as exc:
            request.env.cr.rollback()
            return err('refused', str(exc.args[0] if exc.args else exc))
        expense.invalidate_recordset()
        return ok(self._row(expense))

# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class InvestmentInchargePool(models.Model):
    """Frozen in-charge amount reserved when no employee is assigned at sale.

    The pool is an auditable liability, not an automatic company earning. It
    can later be allocated partially or fully to employees, the company, or
    the agency. Every posted allocation has its own accounting reclassification.
    """

    _name = 'investment.incharge.pool'
    _description = 'Unallocated Investment In-charge Pool'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'

    name = fields.Char(default=lambda self: _('New'), readonly=True, copy=False)
    record_id = fields.Many2one(
        'investment.record', string='Investment', required=True,
        ondelete='restrict', index=True, tracking=True,
    )

    # Invoice traceability: every money record that hangs off an investment
    # carries the A2Z voucher, so anything derived from a collection —
    # royalty, commission, journal entry, company/agency/administration split,
    # deduction — can be traced back to the invoice it came from.
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='record_id.maryland_voucher',
        store=True, index=True, readonly=True)
    partner_id = fields.Many2one(related='record_id.partner_id', store=True)
    project_id = fields.Many2one(related='record_id.project_id', store=True)
    product_id = fields.Many2one(related='record_id.product_id', store=True)
    pool_base = fields.Monetary(string='Frozen Pool Base', required=True, readonly=True)
    first_year_rate = fields.Float(string='First Year In-charge %', digits='Commission Rate', readonly=True)
    next_year_rate = fields.Float(string='Next Year In-charge %', digits='Commission Rate', readonly=True)
    original_amount = fields.Monetary(
        string='Original Unallocated Pool', required=True, readonly=True,
        help='Frozen first-year in-charge pool reserved when the investment was confirmed.',
    )
    allocated_amount = fields.Monetary(compute='_compute_totals', store=True)
    remaining_amount = fields.Monetary(compute='_compute_totals', store=True)
    allocation_ids = fields.One2many('investment.incharge.pool.allocation', 'pool_id')
    allocation_count = fields.Integer(compute='_compute_allocation_count')
    state = fields.Selection([
        ('open', 'Open'),
        ('partially_allocated', 'Partially Allocated'),
        ('allocated', 'Fully Allocated'),
        ('closed', 'Closed'),
    ], compute='_compute_totals', store=True, tracking=True)
    active = fields.Boolean(default=True)
    liability_move_id = fields.Many2one(
        'account.move', related='record_id.receipt_move_id', readonly=True,
        help='Funding entry that credited the Unallocated In-charge Payable account.',
    )
    company_id = fields.Many2one(related='record_id.company_id', store=True)
    currency_id = fields.Many2one(related='record_id.currency_id', store=True)
    note = fields.Text()

    _record_unique = models.Constraint(
        'UNIQUE(record_id)',
        'Only one unallocated in-charge pool can exist for an investment.',
    )

    def _compute_allocation_count(self):
        for pool in self:
            pool.allocation_count = len(pool.allocation_ids)

    @api.depends('allocation_ids.state', 'allocation_ids.amount', 'original_amount')
    def _compute_totals(self):
        for pool in self:
            allocated = sum(pool.allocation_ids.filtered(
                lambda line: line.state == 'posted'
            ).mapped('amount'))
            allocated = pool.currency_id.round(allocated) if pool.currency_id else allocated
            remaining = max((pool.original_amount or 0.0) - allocated, 0.0)
            remaining = pool.currency_id.round(remaining) if pool.currency_id else remaining
            pool.allocated_amount = allocated
            pool.remaining_amount = remaining
            if not pool.active:
                pool.state = 'closed'
            elif not allocated:
                pool.state = 'open'
            elif remaining > (pool.currency_id.rounding if pool.currency_id else 0.0001):
                pool.state = 'partially_allocated'
            else:
                pool.state = 'allocated'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'investment.incharge.pool'
                ) or _('New')
        return super().create(vals_list)

    def unlink(self):
        blocked = self.filtered(lambda pool:
            pool.liability_move_id
            or pool.allocation_ids.filtered(lambda allocation: allocation.state != 'draft')
        )
        if blocked:
            raise UserError(_(
                'Unallocated in-charge pools with funding or allocation history cannot be deleted. '
                'Archive them instead.'
            ))
        self.mapped('allocation_ids').unlink()
        return super().unlink()

    def write(self, vals):
        if vals.get('active') is False:
            blocked = self.filtered(lambda pool:
                pool.currency_id.compare_amounts(pool.remaining_amount, 0.0) > 0
            )
            if blocked:
                raise UserError(_(
                    'An unallocated in-charge pool cannot be archived while it still '
                    'has a remaining liability. Allocate or reverse the remaining balance first.'
                ))
        return super().write(vals)

    def action_view_allocations(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('In-charge Pool Allocations'),
            'res_model': 'investment.incharge.pool.allocation',
            'view_mode': 'list,form',
            'domain': [('pool_id', '=', self.id)],
            'context': {'default_pool_id': self.id},
        }

    def _auto_route_default(self):
        """Auto-create and post a FULL allocation to the configured default
        destination frozen on the investment (Company or Agency, copied from
        its project at confirmation) for pools that still
        have their whole balance unallocated.

        Called right after funding posts (funding must be posted before any
        allocation can post — same rule as manual allocation). Company needs
        no partner (posts to the Agency Retention Income account, same as
        a manual Company allocation). Agency uses the project partner frozen
        on the investment at confirmation — this is intentionally minimal plumbing, NOT the
        parked full "Agency entity" feature (PLAN.md #15): just enough to let
        this automatic routing post a valid, partner-tagged accounting entry.
        """
        Allocation = self.env['investment.incharge.pool.allocation'].sudo()
        for pool in self:
            if pool.currency_id.is_zero(pool.remaining_amount):
                continue
            destination, agency_partner = pool.record_id._get_frozen_unsettled_routing()
            vals = {
                'pool_id': pool.id,
                'allocation_method': 'amount',
                'amount': pool.remaining_amount,
                'recipient_type': destination if destination in ('company', 'agency') else 'company',
            }
            if vals['recipient_type'] == 'agency':
                if not agency_partner:
                    raise UserError(_(
                        'Investment %s has an unassigned In-charge pool routed to '
                        'Agency, but its frozen Unsettled Agency Partner is empty.'
                    ) % pool.record_id.display_name)
                vals['agency_partner_id'] = agency_partner.id
            allocation = Allocation.create(vals)
            allocation._post_allocation()


class InvestmentInchargePoolAllocation(models.Model):
    _name = 'investment.incharge.pool.allocation'
    _description = 'Investment In-charge Pool Allocation'
    _inherit = ['mail.thread']
    _order = 'allocation_date desc, id desc'

    name = fields.Char(default=lambda self: _('New'), readonly=True, copy=False)
    pool_id = fields.Many2one(
        'investment.incharge.pool', required=True, ondelete='restrict', index=True,
    )
    record_id = fields.Many2one(related='pool_id.record_id', store=True)
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='pool_id.record_id.maryland_voucher',
        store=True, index=True, readonly=True)
    recipient_type = fields.Selection([
        ('employee', 'Employee'),
        ('company', 'Company'),
        ('agency', 'Agency'),
    ], required=True, default='employee', tracking=True)
    employee_id = fields.Many2one('hr.employee', string='Employee')
    agency_partner_id = fields.Many2one('res.partner', string='Agency', tracking=True)
    allocation_method = fields.Selection([
        ('percent', 'Percentage of Original Pool'),
        ('amount', 'Fixed Amount'),
    ], required=True, default='percent')
    share_percent = fields.Float(string='Pool Share %', digits='Commission Rate')
    amount = fields.Monetary(required=True, currency_field='currency_id', tracking=True)
    allocation_date = fields.Date(default=fields.Date.context_today, required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('posted', 'Posted'),
        ('reversed', 'Reversed'),
    ], default='draft', required=True, tracking=True)
    move_id = fields.Many2one('account.move', readonly=True, copy=False)
    reversal_move_id = fields.Many2one('account.move', readonly=True, copy=False)
    commission_record_id = fields.Many2one('commission.record', readonly=True, copy=False)
    posted_by = fields.Many2one('res.users', readonly=True)
    posted_at = fields.Datetime(readonly=True)
    reversed_by = fields.Many2one('res.users', readonly=True)
    reversed_at = fields.Datetime(readonly=True)
    company_id = fields.Many2one(related='pool_id.company_id', store=True)
    currency_id = fields.Many2one(related='pool_id.currency_id', store=True)
    note = fields.Text()

    @api.onchange('allocation_method', 'share_percent', 'pool_id')
    def _onchange_allocation_amount(self):
        if self.allocation_method == 'percent' and self.pool_id:
            self.amount = self.pool_id.currency_id.round(
                self.pool_id.original_amount * (self.share_percent or 0.0) / 100.0
            )

    @api.constrains('recipient_type', 'employee_id', 'agency_partner_id', 'share_percent', 'amount')
    def _check_values(self):
        for line in self:
            if line.recipient_type == 'employee' and not line.employee_id:
                raise ValidationError(_('Select an employee for an employee allocation.'))
            if line.recipient_type != 'employee' and line.employee_id:
                raise ValidationError(_('Employee must be empty for Company or Agency allocations.'))
            if line.recipient_type == 'agency' and not line.agency_partner_id:
                raise ValidationError(_('Select an agency for an Agency allocation.'))
            if line.recipient_type != 'agency' and line.agency_partner_id:
                raise ValidationError(_('Agency must be empty unless Recipient Type is Agency.'))
            if line.amount <= 0:
                raise ValidationError(_('Allocation amount must be greater than zero.'))
            if line.allocation_method == 'percent' and not (0 < line.share_percent <= 100):
                raise ValidationError(_('Pool Share %% must be between 0 and 100.'))

    @api.model_create_multi
    def create(self, vals_list):
        Pool = self.env['investment.incharge.pool']
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'investment.incharge.pool.allocation'
                ) or _('New')
            if vals.get('allocation_method', 'percent') == 'percent' and vals.get('pool_id'):
                pool = Pool.browse(vals['pool_id'])
                vals['amount'] = pool.currency_id.round(
                    pool.original_amount * (vals.get('share_percent') or 0.0) / 100.0
                )
        return super().create(vals_list)

    def write(self, vals):
        protected = {'pool_id', 'recipient_type', 'employee_id', 'agency_partner_id',
                     'allocation_method', 'share_percent', 'amount', 'allocation_date'}
        if protected.intersection(vals) and self.filtered(lambda rec: rec.state != 'draft'):
            raise UserError(_('Posted or reversed allocations cannot be edited. Reverse and create a new allocation.'))
        if len(self) == 1:
            method = vals.get('allocation_method', self.allocation_method)
            pool = self.env['investment.incharge.pool'].browse(vals.get('pool_id')) if vals.get('pool_id') else self.pool_id
            if method == 'percent' and pool and ({'share_percent', 'allocation_method', 'pool_id'} & set(vals)):
                share = vals.get('share_percent', self.share_percent)
                vals['amount'] = pool.currency_id.round(pool.original_amount * (share or 0.0) / 100.0)
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda rec: rec.state != 'draft'):
            raise UserError(_('Posted or reversed allocations are part of the audit trail and cannot be deleted.'))
        return super().unlink()

    def _get_account(self, key, label):
        value = self.env['ir.config_parameter'].sudo().get_param(key)
        try:
            account = self.env['account.account'].browse(int(value)).exists() if value else False
        except (TypeError, ValueError):
            account = False
        if not account:
            raise UserError(_('Configure %s in Installment Management settings first.') % label)
        return account

    def _prepare_reclassification_move(self):
        self.ensure_one()
        pool = self.pool_id
        journal = pool.record_id._get_investment_receipt_journal()
        source = self._get_account(
            'installment_management.unallocated_incharge_payable_account_id',
            _('Unallocated In-charge Payable Account'),
        )
        if self.recipient_type == 'employee':
            target = self._get_account(
                'installment_management.employee_commission_payable_account_id',
                _('Employee Commission Payable Account'),
            )
            partner = self.employee_id.work_contact_id or self.employee_id.user_id.partner_id
        elif self.recipient_type == 'agency':
            target = self._get_account(
                'installment_management.agency_payable_account_id',
                _('Agency Payable Account'),
            )
            partner = self.agency_partner_id
        else:
            target = self._get_account(
                'installment_management.commission_retention_income_account_id',
                _('Agency Retention Income Account'),
            )
            partner = False
        ref = _('%(investment)s - In-charge Pool Allocation %(allocation)s') % {
            'investment': pool.record_id.name,
            'allocation': self.name,
        }
        move = self.env['account.move'].sudo().create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': self.allocation_date,
            'ref': ref,
            'company_id': pool.company_id.id,
            'investment_record_id': pool.record_id.id,
            'line_ids': [
                (0, 0, {
                    'name': ref,
                    'account_id': source.id,
                    'debit': self.amount,
                    'credit': 0.0,
                    'partner_id': partner.id if partner else False,
                }),
                (0, 0, {
                    'name': ref,
                    'account_id': target.id,
                    'debit': 0.0,
                    'credit': self.amount,
                    'partner_id': partner.id if partner else False,
                }),
            ],
        })
        move.action_post()
        return move

    def action_post(self):
        """Manual posting by an admin — permission-gated."""
        if not self.env.user.has_group('installment_management.group_investment_manager'):
            raise UserError(_('Only an Investment Manager can allocate an unassigned in-charge pool.'))
        return self._post_allocation()

    def _post_allocation(self):
        """Core posting logic (accounting move + optional commission record),
        with NO permission check. Called by the manager-gated `action_post`
        AND by the automated default-destination routing at funding time
        (`investment.incharge.pool._auto_route_default`) — the latter is a
        system side-effect, not a manual admin decision, so it must not be
        blocked by the manager-only guard."""
        Commission = self.env['commission.record'].sudo()
        for line in self:
            if line.state == 'posted':
                continue
            if line.state != 'draft':
                raise UserError(_('Only draft allocations can be posted.'))
            pool = line.pool_id
            if pool.record_id.funding_status != 'posted':
                raise UserError(_('Post the investment funding before allocating the reserved in-charge pool.'))
            # Lock the pool row to make the remaining-balance check concurrency safe.
            self.env.cr.execute('SELECT id FROM investment_incharge_pool WHERE id = %s FOR UPDATE', (pool.id,))
            pool.invalidate_recordset(['allocated_amount', 'remaining_amount'])
            if pool.currency_id.compare_amounts(line.amount, pool.remaining_amount) > 0:
                raise ValidationError(_(
                    'Allocation %(amount).2f exceeds the remaining unallocated balance %(remaining).2f.'
                ) % {'amount': line.amount, 'remaining': pool.remaining_amount})
            move = line._prepare_reclassification_move()
            commission = False
            if line.recipient_type == 'employee':
                commission = Commission.create({
                    'employee_id': line.employee_id.id,
                    'partner_id': pool.partner_id.id,
                    'investment_record_id': pool.record_id.id,
                    'project_id': pool.project_id.id,
                    'commission_amount': line.amount,
                    'commission_type': 'incharge',
                    'commission_rate': line.share_percent if line.allocation_method == 'percent' else 0.0,
                    'base_amount': pool.original_amount,
                    'stream_type': 'incharge',
                    'designation_level': line.employee_id.job_id.id,
                    'company_id': pool.company_id.id,
                    'currency_id': pool.currency_id.id,
                    'deduction_percent': 0.0,
                    'deduction_amount': 0.0,
                    'net_amount': line.amount,
                    'state': 'approved',
                    'funding_source': 'unallocated_incharge',
                    'incharge_pool_allocation_id': line.id,
                    'notes': _('Allocated later from frozen unassigned in-charge pool %s.') % pool.name,
                })
            line.write({
                'state': 'posted',
                'move_id': move.id,
                'commission_record_id': commission.id if commission else False,
                'posted_by': self.env.user.id,
                'posted_at': fields.Datetime.now(),
            })
            pool.message_post(body=_(
                'Allocated %(amount).2f to %(recipient)s through %(allocation)s.'
            ) % {
                'amount': line.amount,
                'recipient': line.employee_id.name if line.employee_id else dict(
                    line._fields['recipient_type'].selection
                ).get(line.recipient_type),
                'allocation': line.name,
            })
        return True

    def action_reverse(self):
        if not self.env.user.has_group('installment_management.group_investment_manager'):
            raise UserError(_('Only an Investment Manager can reverse an in-charge pool allocation.'))
        for line in self:
            if line.state != 'posted':
                raise UserError(_('Only posted allocations can be reversed.'))
            if line.commission_record_id and (
                line.commission_record_id.withdrawal_id
                or line.commission_record_id.balance_adjustment_id
                or line.commission_record_id.state == 'paid'
            ):
                raise UserError(_(
                    'This allocation is already included in a withdrawal, recovered through '
                    'an adjustment, or paid. Reverse the downstream accounting workflow first.'
                ))
            move = line.move_id
            if not move or move.state != 'posted':
                raise UserError(_('The allocation accounting entry is not posted.'))
            ref = _('Reversal of %s') % (move.name or line.name)
            reversal = self.env['account.move'].sudo().create({
                'move_type': 'entry',
                'journal_id': move.journal_id.id,
                'date': fields.Date.context_today(line),
                'ref': ref,
                'company_id': line.company_id.id,
                'investment_record_id': line.record_id.id,
                'line_ids': [(0, 0, {
                    'name': ref,
                    'account_id': aml.account_id.id,
                    'debit': aml.credit,
                    'credit': aml.debit,
                    'partner_id': aml.partner_id.id,
                }) for aml in move.line_ids if aml.account_id],
            })
            reversal.action_post()
            if line.commission_record_id:
                line.commission_record_id.write({'state': 'cancelled'})
            line.write({
                'state': 'reversed',
                'reversal_move_id': reversal.id,
                'reversed_by': self.env.user.id,
                'reversed_at': fields.Datetime.now(),
            })
        return True

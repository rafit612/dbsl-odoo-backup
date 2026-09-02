# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.tools import SQL
import logging

_logger = logging.getLogger(__name__)


class ResPartnerClassification(models.Model):
    _inherit = 'res.partner'

    # ========================================================================
    # PAYMENT CLASSIFICATION FIELDS
    # ========================================================================

    payment_classification = fields.Selection([
        ('fully_paid_on_time', 'Fully Paid On Time'),
        ('paying_on_time', 'Currently Paying On Time'),
        ('defaulter', 'Defaulter'),
        ('partial_defaulter', 'Partial Defaulter'),
        ('non_payer', 'Non-Payer'),
        ('late_payer', 'Late Payer'),
        ('chronic_late', 'Chronic Late Payer'),
        ('repeat_customer', 'Repeat Customer (Good Standing)'),
    ], string='Payment Classification', store=True, index=True,
        compute='_compute_payment_classification', compute_sudo=True,
        help='Automatic classification based on payment behavior')

    payment_score = fields.Float(
        string='Payment Score',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True,
        help='Payment score 0-100 (on-time payments / total relevant * 100)')

    classification_last_updated = fields.Datetime(
        string='Classification Updated',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True)

    total_plans_count = fields.Integer(
        string='Total Plans',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True)

    active_plans_count = fields.Integer(
        string='Active Plans',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True)

    completed_plans_count = fields.Integer(
        string='Completed Plans',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True)

    total_overdue_count = fields.Integer(
        string='Overdue Installments',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True)

    total_paid_on_time_count = fields.Integer(
        string='Paid On Time',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True)

    total_paid_late_count = fields.Integer(
        string='Paid Late',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True)

    # Financial Fields (Changed to non-stored to fix display without upgrade)
    total_installment_amount = fields.Monetary(
        string='Total Amount',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        currency_field='currency_id',
        help='Total value of all installment plans (including upfront)')

    total_paid_amount = fields.Monetary(
        string='Total Paid Amount',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        currency_field='currency_id',
        help='Total amount paid across all plans')

    is_repeat_customer = fields.Boolean(
        string='Repeat Customer',
        store=True,
        compute='_compute_payment_classification', compute_sudo=True)

    # Enhanced Analytics Fields (Non-stored)
    total_upfront_amount = fields.Monetary(
        string='Upfront Amount',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        currency_field='currency_id',
        help='Total amount paid upfront (Down Payment + Booking Money)')

    total_remaining_amount = fields.Monetary(
        string='Remaining Amount',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        currency_field='currency_id',
        help='Total amount remaining to be paid')
        
    total_emis_count = fields.Integer(
        string='Total EMIs',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        help='Total number of installment schedules')

    left_emis_count = fields.Integer(
        string='Left EMIs',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        help='Number of unpaid installment schedules')

    due_emis_count = fields.Integer(
        string='Due EMIs',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        help='Number of overdue installment schedules')

    # Plan Details (Latest Active Plan)
    plan_start_date = fields.Date(
        string='Start Date',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        help='First installment date of the latest active plan')

    plan_end_date = fields.Date(
        string='End Date',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        help='Last installment date of the latest active plan')

    plan_employee_id = fields.Many2one(
        'hr.employee',
        string='Plan Salesperson',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        help='Employee responsible for the latest active plan')

    plan_user_id = fields.Many2one(
        'res.users',
        string='Plan User',
        store=False,
        compute='_compute_payment_analytics', compute_sudo=True,
        help='User responsible for the latest active plan')

    # ========================================================================
    # COMPUTE METHOD - SQL-BASED BATCH COMPUTATION
    # ========================================================================

    # Shared dependency list for both compute methods below.
    _PAYMENT_DEPENDS = (
        'installment_plan_ids.state',
        'installment_plan_ids.installment_schedule_ids.state',
        'installment_plan_ids.installment_schedule_ids.paid_date',
        'installment_plan_ids.installment_schedule_ids.due_date',
        'installment_plan_ids.installment_schedule_ids.paid_amount',
        'installment_plan_ids.payment_structure_ids.amount',
        'installment_plan_ids.payment_structure_ids.is_paid',
    )

    def _payment_stats_sql(self):
        """Run the batch SQL aggregation once and return {partner_id: row}.

        Shared by the stored classification compute and the non-stored
        analytics compute so the heavy query runs once per group, and so a
        single compute method never mixes stored and non-stored fields.
        """
        partners_with_plans = self.filtered(lambda p: p.installment_plan_ids)
        if not partners_with_plans:
            return {}

        partner_ids = partners_with_plans.ids
        company_id = self.env.company.id

        # Single SQL query for all aggregations
        query = """
            WITH schedule_data AS (
                SELECT
                    ip.partner_id,
                    -- Overdue is read from the DUE DATE, not from the state.
                    --
                    -- This counted s.state = 'overdue'. The cron that writes
                    -- that state (_cron_update_overdue_status) had never been
                    -- registered, so on this database NO row carried it when
                    -- the classification was last computed: every customer
                    -- came out with overdue_count = 0 and was stored as
                    -- 'paying_on_time'. 2,785 customers were labelled that way
                    -- while 2,655 of them had installments past due and 1,147
                    -- had never paid a taka, and the Defaulters KPI therefore
                    -- read zero on a book with 2,587,452,900 overdue.
                    --
                    -- A partly-paid installment that is late is also overdue
                    -- and never carries the state either, so the date is the
                    -- only honest test.
                    COUNT(s.id) FILTER (
                        WHERE s.state NOT IN ('paid', 'cancelled')
                          AND s.due_date IS NOT NULL
                          AND s.due_date < CURRENT_DATE) AS overdue_count,
                    COUNT(s.id) FILTER (WHERE s.state = 'paid' AND s.paid_date IS NOT NULL AND s.due_date IS NOT NULL AND s.paid_date <= s.due_date) AS paid_on_time_count,
                    COUNT(s.id) FILTER (WHERE s.state = 'paid' AND s.paid_date IS NOT NULL AND s.due_date IS NOT NULL AND s.paid_date > s.due_date) AS paid_late_count,
                    COUNT(s.id) FILTER (WHERE s.state = 'paid') AS total_paid_count,
                    COUNT(s.id) FILTER (WHERE s.state NOT IN ('paid', 'cancelled')) AS left_emis_count,
                    COALESCE(SUM(s.amount), 0) AS total_schedule_amount,
                    COALESCE(SUM(s.paid_amount), 0) AS total_schedule_paid,
                    COUNT(s.id) AS total_schedules
                FROM installment_plan ip
                LEFT JOIN installment_schedule s ON s.plan_id = ip.id
                WHERE ip.partner_id = ANY(%s)
                  AND ip.company_id = %s
                  AND ip.state IN ('confirmed', 'in_progress', 'completed')
                GROUP BY ip.partner_id
            ),
            structure_data AS (
                SELECT
                    ip.partner_id,
                    COALESCE(SUM(ips.amount), 0) AS total_structure_amount,
                    COALESCE(SUM(ips.amount) FILTER (WHERE ips.is_paid = TRUE), 0) AS total_structure_paid
                FROM installment_plan ip
                LEFT JOIN installment_payment_structure ips ON ips.plan_id = ip.id
                WHERE ip.partner_id = ANY(%s)
                  AND ip.company_id = %s
                  AND ip.state IN ('confirmed', 'in_progress', 'completed')
                GROUP BY ip.partner_id
            )
            SELECT
                ip.partner_id,
                -- Plan counts
                COUNT(DISTINCT ip.id) AS total_plans,
                COUNT(DISTINCT ip.id) FILTER (WHERE ip.state IN ('confirmed', 'in_progress')) AS active_plans,
                COUNT(DISTINCT ip.id) FILTER (WHERE ip.state = 'completed') AS completed_plans,
                -- Merged Data
                COALESCE(sd.overdue_count, 0) AS overdue_count,
                COALESCE(sd.paid_on_time_count, 0) AS paid_on_time_count,
                COALESCE(sd.paid_late_count, 0) AS paid_late_count,
                COALESCE(sd.total_paid_count, 0) AS total_paid_count,
                COALESCE(sd.total_schedules, 0) AS total_schedules,
                COALESCE(sd.left_emis_count, 0) AS left_emis_count,
                -- Amounts (Schedule + Structure + Standard Down Payment)
                -- Total Amount = Schedules + (Structure OR Standard Down Payment)
                COALESCE(sd.total_schedule_amount, 0) + 
                CASE 
                    WHEN COUNT(ip.id) > 0 THEN SUM(CASE WHEN ip.use_payment_structure THEN COALESCE(std.total_structure_amount, 0) ELSE ip.down_payment END)
                    ELSE 0 
                END AS total_amount,
                
                -- Total Paid = Schedule Paid + (Structure Paid OR (Standard Down Payment * (Hypothetical Paid Ratio?)))
                -- For standard down payment, we can't easily check invoice state in this aggregation without potential perf hit or complex joins.
                -- For now, we rely on structure paid.
                COALESCE(sd.total_schedule_paid, 0) + 
                CASE 
                    WHEN COUNT(ip.id) > 0 THEN SUM(CASE WHEN ip.use_payment_structure THEN COALESCE(std.total_structure_paid, 0) ELSE 0 END)
                    ELSE 0 
                END AS total_paid,

                -- Total Upfront
                CASE 
                    WHEN COUNT(ip.id) > 0 THEN SUM(CASE WHEN ip.use_payment_structure THEN COALESCE(std.total_structure_amount, 0) ELSE ip.down_payment END)
                    ELSE 0 
                END AS total_upfront_amount

            FROM installment_plan ip
            LEFT JOIN schedule_data sd ON sd.partner_id = ip.partner_id
            LEFT JOIN structure_data std ON std.partner_id = ip.partner_id
            WHERE ip.partner_id = ANY(%s)
              AND ip.company_id = %s
              AND ip.state IN ('confirmed', 'in_progress', 'completed')
            GROUP BY ip.partner_id, sd.overdue_count, sd.paid_on_time_count, sd.paid_late_count, 
                     sd.total_paid_count, sd.total_schedules, sd.left_emis_count, 
                     sd.total_schedule_amount, sd.total_schedule_paid
        """

        self.env.cr.execute(query, (partner_ids, company_id, partner_ids, company_id, partner_ids, company_id))
        return {row['partner_id']: row for row in self.env.cr.dictfetchall()}

    @api.depends(*_PAYMENT_DEPENDS)
    def _compute_payment_classification(self):
        """Stored payment-behaviour fields: classification, score and counts."""
        results = self._payment_stats_sql()
        ICP = self.env['ir.config_parameter'].sudo()
        defaulter_threshold = int(ICP.get_param(
            'installment_management.defaulter_overdue_threshold', '3'))
        now = fields.Datetime.now()

        for partner in self:
            data = results.get(partner.id)
            if not data:
                partner.payment_classification = False
                partner.payment_score = 0.0
                partner.classification_last_updated = now if partner.installment_plan_ids else False
                partner.total_plans_count = 0
                partner.active_plans_count = 0
                partner.completed_plans_count = 0
                partner.total_overdue_count = 0
                partner.total_paid_on_time_count = 0
                partner.total_paid_late_count = 0
                partner.is_repeat_customer = False
                continue

            total_plans = data['total_plans']
            active_plans = data['active_plans']
            completed_plans = data['completed_plans']
            overdue_count = data['overdue_count']
            paid_on_time = data['paid_on_time_count']
            paid_late = data['paid_late_count']
            total_paid_count = data['total_paid_count']

            relevant = paid_on_time + paid_late + overdue_count
            score = (paid_on_time / relevant * 100) if relevant > 0 else 0.0

            classification = self._classify_partner(
                total_plans=total_plans,
                active_plans=active_plans,
                completed_plans=completed_plans,
                overdue_count=overdue_count,
                paid_on_time=paid_on_time,
                paid_late=paid_late,
                total_paid_count=total_paid_count,
                defaulter_threshold=defaulter_threshold,
            )

            is_repeat = (
                total_plans >= 2
                and classification in (
                    'fully_paid_on_time', 'paying_on_time')
            )
            if is_repeat:
                classification = 'repeat_customer'

            partner.payment_classification = classification
            partner.payment_score = round(score, 1)
            partner.classification_last_updated = now
            partner.total_plans_count = total_plans
            partner.active_plans_count = active_plans
            partner.completed_plans_count = completed_plans
            partner.total_overdue_count = overdue_count
            partner.total_paid_on_time_count = paid_on_time
            partner.total_paid_late_count = paid_late
            partner.is_repeat_customer = is_repeat

    @api.depends(*_PAYMENT_DEPENDS)
    def _compute_payment_analytics(self):
        """Non-stored analytics: amounts, EMI counts and latest-plan details."""
        results = self._payment_stats_sql()

        for partner in self:
            data = results.get(partner.id)
            if not data:
                partner.total_installment_amount = 0.0
                partner.total_paid_amount = 0.0
                partner.total_upfront_amount = 0.0
                partner.total_remaining_amount = 0.0
                partner.total_emis_count = 0
                partner.left_emis_count = 0
                partner.due_emis_count = 0
                partner.plan_start_date = False
                partner.plan_end_date = False
                partner.plan_employee_id = False
                partner.plan_user_id = False
                continue

            total_amount = data['total_amount']
            total_paid = data['total_paid']
            partner.total_installment_amount = total_amount
            partner.total_paid_amount = total_paid
            partner.total_upfront_amount = data['total_upfront_amount']
            partner.total_remaining_amount = total_amount - total_paid
            partner.total_emis_count = data['total_schedules']
            partner.left_emis_count = data['left_emis_count']
            partner.due_emis_count = data['overdue_count']

            # Latest active plan details
            latest_plan = partner.installment_plan_ids.filtered(
                lambda p: p.company_id == self.env.company and p.state in ['confirmed', 'in_progress', 'completed']
            ).sorted(key=lambda p: p.create_date, reverse=True)[:1]

            if latest_plan:
                partner.plan_start_date = latest_plan.first_installment_date
                last_schedule = latest_plan.installment_schedule_ids.sorted(key=lambda s: s.due_date, reverse=True)[:1]
                partner.plan_end_date = last_schedule.due_date if last_schedule else False
                partner.plan_employee_id = latest_plan.employee_id
                partner.plan_user_id = latest_plan.user_id
            else:
                partner.plan_start_date = False
                partner.plan_end_date = False
                partner.plan_employee_id = False
                partner.plan_user_id = False

    @staticmethod
    def _classify_partner(total_plans, active_plans, completed_plans,
                          overdue_count, paid_on_time, paid_late,
                          total_paid_count, defaulter_threshold):
        """
        Classify partner based on payment data.
        Priority: non_payer > defaulter > partial_defaulter > chronic_late
                  > late_payer > fully_paid_on_time > paying_on_time
        """
        # Non-Payer: has overdue + zero payments ever made
        if overdue_count > 0 and total_paid_count == 0:
            return 'non_payer'

        # Defaulter: overdue >= threshold
        if overdue_count >= defaulter_threshold:
            return 'defaulter'

        # Partial Defaulter: has overdue but below threshold
        if overdue_count > 0:
            return 'partial_defaulter'

        # Chronic Late: ALL paid installments were late, zero on-time
        if total_paid_count > 0 and paid_on_time == 0 and paid_late > 0:
            return 'chronic_late'

        # Late Payer: has some late payments but no overdue
        if paid_late > 0 and overdue_count == 0:
            return 'late_payer'

        # Fully Paid On Time: all plans completed, all paid by due_date
        if completed_plans > 0 and active_plans == 0 and overdue_count == 0:
            if paid_late == 0:
                return 'fully_paid_on_time'

        # Currently Paying On Time: active plans, zero overdue, zero late
        if active_plans > 0 and overdue_count == 0 and paid_late == 0:
            return 'paying_on_time'

        # Fallback for edge cases (completed with some late but no overdue)
        if paid_late > 0 and overdue_count == 0:
            return 'late_payer'

        return False

    # ========================================================================
    # CRON METHOD - DAILY REFRESH
    # ========================================================================

    @api.model
    def _cron_refresh_payment_classification(self):
        """
        Daily cron to refresh payment classifications.
        Processes in batches of 100 with commits.
        Needed because overdue status changes daily even without writes.
        """
        _logger.info("Starting payment classification refresh cron...")

        # Check if cron is enabled
        ICP = self.env['ir.config_parameter'].sudo()
        enabled = ICP.get_param(
            'installment_management.enable_customer_analytics_cron', 'True')
        if enabled != 'True':
            _logger.info("Customer analytics cron is disabled, skipping.")
            return

        # Find all partners with installment plans. No company filter here:
        # crons always run in the first company's context, so filtering by
        # env.company would permanently skip partners of other companies.
        partners = self.search([
            ('installment_plan_ids', '!=', False),
        ])

        total = len(partners)
        batch_size = 100
        processed = 0

        _logger.info(f"Found {total} partners to refresh classifications.")

        for i in range(0, total, batch_size):
            batch = partners[i:i + batch_size]
            try:
                batch._compute_payment_classification()
                processed += len(batch)
                self.env.cr.commit()
                _logger.info(
                    f"Processed {processed}/{total} partner classifications.")
            except Exception as e:
                _logger.error(
                    f"Error processing batch {i}-{i+batch_size}: {str(e)}")
                self.env.cr.rollback()

        _logger.info(
            f"Payment classification refresh complete. "
            f"Processed: {processed}/{total}")

    # ========================================================================
    # MANUAL REFRESH ACTION
    # ========================================================================

    def action_refresh_classification(self):
        """Manual refresh button for payment classification"""
        self._compute_payment_classification()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Classification Refreshed'),
                'message': _('Payment classification has been updated for %d customer(s).') % len(self),
                'type': 'success',
                'sticky': False,
            }
        }

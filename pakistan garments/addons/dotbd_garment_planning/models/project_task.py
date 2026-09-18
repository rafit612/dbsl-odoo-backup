from datetime import datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from . import garment_calc

TNA_QTY_SOURCES = [
    ('order_pcs', 'Order Pieces'),
    ('order_dozen', 'Order Dozens'),
    ('dyed_kg', 'Dyed Fabric (kg)'),
    ('grey_kg', 'Grey Fabric (kg)'),
    ('yarn_kg', 'Yarn (kg)'),
    ('manual', 'Manual'),
]


class ProjectTask(models.Model):
    _inherit = 'project.task'

    garment_plan_id = fields.Many2one(
        'garment.plan', related='project_id.garment_plan_id', store=True, index='btree_not_null')
    garment_sale_order_id = fields.Many2one(
        'sale.order', related='garment_plan_id.sale_order_id', store=True, string='Garment Sales Order')
    garment_partner_id = fields.Many2one(
        'res.partner', related='garment_plan_id.partner_id', store=True, string='Garment Customer')
    is_tna_activity = fields.Boolean('T&A Activity', copy=True)
    department_id = fields.Many2one('hr.department', 'Department', copy=True)
    tna_qty_source = fields.Selection(TNA_QTY_SOURCES, 'Quantity Source', default='manual', copy=True)
    tna_offset_days = fields.Integer(
        'Start after (working days)', copy=True,
        help="Working days after the order start date when this activity starts.")
    tna_duration_days = fields.Integer(
        'Duration (working days)', default=1, copy=True,
        help="Used when no daily plan is set.")
    # no group totals: one order's activities mix kg (yarn, fabric) and pieces (cutting to dispatch)
    tna_plan_per_day = fields.Float('Plan per Day', copy=True, digits=(12, 2), aggregator=None)
    tna_required_qty = fields.Float('Required Qty', digits=(12, 2), aggregator=None)
    tna_actual_qty = fields.Float('Actual Qty', digits=(12, 2), aggregator=None)
    tna_planned_start = fields.Date('Will Start')
    tna_planned_end = fields.Date(
        'Will End', compute='_compute_tna_planned_end', store=True, readonly=False, precompute=False)
    tna_actual_start = fields.Date('Actual Start')
    tna_actual_end = fields.Date('Actual End')
    tna_status = fields.Selection([
        ('not_started', 'Not Started'),
        ('in_progress', 'In Progress'),
        ('done', 'Completed'),
        ('delayed', 'Delayed'),
    ], 'T&A Status', compute='_compute_tna_status')
    tna_delay_days = fields.Integer('Delay (days)', compute='_compute_tna_status')
    # Client spec point 57: the eight statuses the client lists, and the quantity still to do
    tna_stage_status = fields.Selection([
        ('new', 'New'),
        ('planning', 'Planning'),
        ('in_progress', 'In Progress'),
        ('waiting', 'Waiting'),
        ('blocked', 'Blocked'),
        ('quality_hold', 'Quality Hold'),
        ('done', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], 'Activity Status', default='new', copy=False, tracking=True,
        help="Status of this activity as the client's own flow names it (client spec point 57).")
    tna_hold_reason = fields.Char('Hold / Block Reason', copy=False)
    tna_balance_qty = fields.Float('Balance Qty', compute='_compute_tna_balance', digits=(12, 2), aggregator=None)

    @api.depends('tna_required_qty', 'tna_actual_qty')
    def _compute_tna_balance(self):
        for task in self:
            task.tna_balance_qty = max(task.tna_required_qty - task.tna_actual_qty, 0.0)

    def write(self, vals):
        """Keep the client's activity status in step with the standard task state."""
        if vals.get('state') and 'tna_stage_status' not in vals:
            mapping = {'1_done': 'done', '1_canceled': 'cancelled', '01_in_progress': 'in_progress',
                       '04_waiting_normal': 'waiting'}
            status = mapping.get(vals['state'])
            if status:
                vals = dict(vals, tna_stage_status=status)
        return super().write(vals)

    @api.constrains('tna_plan_per_day', 'tna_duration_days', 'tna_offset_days')
    def _check_tna_numbers(self):
        for task in self:
            if task.tna_plan_per_day < 0 or task.tna_duration_days < 0 or task.tna_offset_days < 0:
                raise ValidationError(_("Plan per day, duration and offset cannot be negative."))

    @api.constrains('tna_actual_start', 'tna_actual_end')
    def _check_tna_actual_dates(self):
        for task in self:
            if task.tna_actual_start and task.tna_actual_end and task.tna_actual_end < task.tna_actual_start:
                raise ValidationError(_("Actual end cannot be before actual start."))

    def _garment_calendar(self):
        self.ensure_one()
        company = self.company_id or self.project_id.company_id or self.env.company
        return company.resource_calendar_id

    @api.model
    def _garment_working_day(self, calendar, start_date, days):
        """Date of the `days`-th working day counting `start_date` as day 1 when it is a working day
        (TNA-04). Holidays in the calendar's global leaves are skipped."""
        if not calendar or days <= 0:
            return start_date
        tz = pytz.timezone(calendar.tz or 'UTC')
        start_dt = tz.localize(datetime.combine(start_date, time.min))
        end_dt = calendar.plan_days(days, start_dt, compute_leaves=True)
        return end_dt.astimezone(tz).date() if end_dt else start_date

    @api.depends('tna_planned_start', 'tna_required_qty', 'tna_plan_per_day', 'tna_duration_days')
    def _compute_tna_planned_end(self):
        for task in self:
            if not task.tna_planned_start:
                task.tna_planned_end = task.tna_planned_end
                continue
            if task.tna_plan_per_day > 0:
                days = garment_calc.tna_days(task.tna_required_qty, task.tna_plan_per_day) or 1
            else:
                days = task.tna_duration_days or 1
            task.tna_planned_end = self._garment_working_day(task._garment_calendar(), task.tna_planned_start, days)

    @api.depends('tna_planned_start', 'tna_planned_end', 'tna_actual_start', 'tna_actual_end', 'state')
    @api.depends_context('uid')
    def _compute_tna_status(self):
        today = fields.Date.context_today(self)
        for task in self:
            finished = task.tna_actual_end or (task.state == '1_done' and task.date_end and task.date_end.date())
            open_task = not finished and task.state not in ('1_done', '1_canceled')
            task.tna_delay_days = garment_calc.delay_days(
                task.tna_planned_end, finished or None, today if open_task else None)
            if finished or task.state == '1_done':
                task.tna_status = 'done'
            elif task.tna_delay_days > 0:
                task.tna_status = 'delayed'
            elif task.tna_actual_start:
                task.tna_status = 'in_progress'
            else:
                task.tna_status = 'not_started'

    def write(self, vals):
        gantt_move = (
            not self.env.context.get('garment_gantt_sync')
            and {'planned_date_begin', 'date_deadline'} & set(vals)
            and not {'tna_planned_start', 'tna_planned_end'} & set(vals)
        )
        res = super().write(vals)
        if gantt_move:
            self._garment_sync_from_gantt()
        elif {'tna_planned_start', 'tna_planned_end', 'tna_required_qty', 'tna_plan_per_day'} & set(vals):
            self._garment_sync_gantt_dates()
        if vals.get('tna_actual_end') and 'state' not in vals:
            self.filtered(lambda t: t.is_tna_activity and t.state not in ('1_done', '1_canceled')).state = '1_done'
        return res

    def _garment_sync_from_gantt(self):
        """Dragging an activity in the Gantt moves its T&A dates too."""
        for task in self.filtered(lambda t: t.is_tna_activity and t.planned_date_begin and t.date_deadline):
            super(ProjectTask, task.with_context(garment_gantt_sync=True)).write({
                'tna_planned_start': task.planned_date_begin.date(),
                'tna_planned_end': task.date_deadline.date(),
            })

    def _garment_sync_gantt_dates(self):
        """Planned T&A dates drive the standard Enterprise task Gantt (planned_date_begin / date_deadline)."""
        for task in self.filtered(lambda t: t.tna_planned_start and t.tna_planned_end):
            begin = datetime.combine(task.tna_planned_start, time(8, 0))
            end = datetime.combine(task.tna_planned_end, time(17, 0))
            if task.planned_date_begin != begin or task.date_deadline != end:
                super(ProjectTask, task.with_context(garment_gantt_sync=True)).write(
                    {'planned_date_begin': begin, 'date_deadline': end})

    def _garment_required_qty(self, plan, quantities):
        self.ensure_one()
        source = self.tna_qty_source
        if source == 'manual':
            return self.tna_required_qty
        return quantities.get(source, 0.0)

    def _garment_schedule_tna(self, plan):
        """Required quantities and planned dates (TNA-03/04).

        forward:  activities start from the order date plus their offset.
        backward: the whole plan is shifted so the last activity ends on the delivery date (G-10);
                  if that start is already past, the plan keeps the order date and a note says so.
        """
        activities = self.filtered('is_tna_activity')
        if not activities:
            return
        quantities = plan._garment_tna_quantities()
        order_start = (plan.sale_order_id.date_order or fields.Datetime.now()).date()
        activities._garment_schedule_from(plan, order_start, quantities)
        company = plan.company_id
        if company.garment_tna_schedule_mode != 'backward' or not plan.commitment_date:
            return
        target = plan.commitment_date.date()
        start = order_start
        for _attempt in range(12):
            last_end = max(activities.mapped('tna_planned_end'))
            gap = (target - last_end).days
            if gap == 0 or (0 < gap < 3 and start != order_start):
                break          # weekends: the last end may not land exactly on the target
            start += timedelta(days=gap)
            activities._garment_schedule_from(plan, start, quantities)
        while max(activities.mapped('tna_planned_end')) > target:
            start -= timedelta(days=1)
            activities._garment_schedule_from(plan, start, quantities)
        today = fields.Date.context_today(self)
        if start < today:
            late = (today - start).days
            activities._garment_schedule_from(plan, max(order_start, today), quantities)
            plan.message_post(body=_(
                "Backward T&A: to deliver on %(date)s the first activity had to start %(days)s day(s) ago. "
                "The plan starts today instead; the delivery date is at risk.", date=target, days=late))

    def _garment_schedule_from(self, plan, start, quantities):
        for task in self.sorted(lambda t: (t.sequence, t.id)):
            calendar = task._garment_calendar()
            task.write({
                'tna_required_qty': task._garment_required_qty(plan, quantities),
                'tna_planned_start': self._garment_working_day(calendar, start, task.tna_offset_days + 1),
            })

    @api.model
    def _cron_garment_tna_delays(self):
        """Daily: one 'T&A delay' activity per overdue activity of a running plan."""
        activity_type = self.env.ref('dotbd_garment_planning.mail_activity_type_tna_delay', raise_if_not_found=False)
        if not activity_type:
            return
        today = fields.Date.context_today(self)
        tasks = self.search([
            ('is_tna_activity', '=', True),
            ('garment_plan_id.state', '=', 'running'),
            ('tna_planned_end', '<', today),
            ('tna_actual_end', '=', False),
            ('state', 'not in', ['1_done', '1_canceled']),
        ])
        for task in tasks:
            if task.activity_ids.filtered(lambda a: a.activity_type_id == activity_type):
                continue
            user = task.user_ids[:1] or task.project_id.user_id or self.env.ref('base.user_admin')
            task.activity_schedule(
                activity_type_id=activity_type.id,
                user_id=user.id,
                summary=_("%(task)s is %(days)s day(s) late", task=task.name, days=task.tna_delay_days),
            )

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HotelHousekeepingTask(models.Model):
    """A room to be cleaned and restocked.

    The task exists so that "room ready" is a fact somebody recorded rather than
    an assumption. An attendant works the kit checklist, ticks what was put in,
    and the room becomes ready; the front desk sees the change without asking
    anyone. A supervisor can still force a room ready, because in a real hotel
    they will, and the override is logged instead of hidden.
    """

    _name = 'hotel.housekeeping.task'
    _description = 'Housekeeping Task'
    _inherit = ['mail.thread']
    _order = 'priority desc, create_date desc, id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
    )
    room_id = fields.Many2one(
        'hotel.room', required=True, index=True, ondelete='cascade',
        tracking=True,
    )
    property_id = fields.Many2one(
        related='room_id.property_id', store=True, index=True,
    )
    company_id = fields.Many2one(
        related='room_id.company_id', store=True, index=True,
    )
    floor_id = fields.Many2one(related='room_id.floor_id', store=True)
    booking_id = fields.Many2one(
        'hotel.booking', string='After Booking', index=True,
        help="The stay that just ended, for traceability when something is "
             "found missing.",
    )
    task_type = fields.Selection(
        [
            ('checkout_clean', 'Clean after checkout'),
            ('daily', 'Daily service'),
            ('deep', 'Deep clean'),
            ('inspection', 'Inspection'),
            ('turndown', 'Turndown service'),
        ],
        default='checkout_clean', required=True, tracking=True,
    )
    priority = fields.Selection(
        [('0', 'Normal'), ('1', 'Urgent')], default='0',
        help="Urgent tasks are the rooms an arriving guest is waiting for.",
    )
    assigned_to = fields.Many2one(
        'res.users', string='Attendant', tracking=True,
        domain=lambda self: [
            ('group_ids', 'in', self.env.ref(
                'dotbd_hotel_management.group_hotel_housekeeping'
            ).ids)
        ],
    )
    state = fields.Selection(
        [
            ('draft', 'To do'),
            ('in_progress', 'In progress'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        default='draft', required=True, tracking=True, index=True,
    )
    checklist_ids = fields.One2many(
        'hotel.housekeeping.checklist', 'task_id', string='Checklist',
    )
    checklist_progress = fields.Float(
        compute='_compute_progress', store=True, string='Progress %',
    )
    mandatory_done = fields.Boolean(compute='_compute_progress', store=True)

    started_at = fields.Datetime(readonly=True, copy=False)
    done_at = fields.Datetime(readonly=True, copy=False)
    duration_minutes = fields.Float(compute='_compute_duration', store=True)

    issue_found = fields.Boolean(
        tracking=True,
        help="Tick when the room needs maintenance rather than just cleaning.",
    )
    issue_note = fields.Text()
    note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.housekeeping.task'
                ) or 'New'
        tasks = super().create(vals_list)
        tasks._build_checklist()
        for task in tasks:
            if task.room_id.status in ('occupied', 'available', 'ready'):
                continue
            task.room_id.status = 'dirty'
        return tasks

    def _build_checklist(self):
        """Copy the room type's kit into a per-task checklist."""
        Checklist = self.env['hotel.housekeeping.checklist']
        vals_list = []
        for task in self:
            if task.checklist_ids:
                continue
            kit = task.room_id.kit_id
            for item in kit.item_ids:
                vals_list.append({
                    'task_id': task.id,
                    'kit_item_id': item.id,
                    'name': item.name,
                    'product_id': item.product_id.id,
                    'item_type': item.item_type,
                    'quantity_required': item.quantity,
                    'is_mandatory': item.is_mandatory,
                    'sequence': item.sequence,
                })
        return Checklist.create(vals_list) if vals_list else Checklist

    def _target_guest_count(self):
        """Who the room is actually being stocked for.

        The guest currently in the room if there is one (daily service),
        otherwise whoever the room's nearest confirmed upcoming stay is for
        (prepping ahead of arrival) — that is the only guest count this task
        can know without a formal "prep for booking X" link, which the
        checkout-clean flow that creates these tasks does not carry.
        """
        self.ensure_one()
        room = self.room_id
        booking = room.current_booking_id
        if not booking:
            line = self.env['hotel.booking.line'].search([
                ('room_id', '=', room.id),
                ('booking_state', 'in', ('confirmed', 'pending_payment')),
                ('date_to', '>=', fields.Date.context_today(self)),
            ], order='date_from', limit=1)
            booking = line.booking_id
        if booking:
            return (booking.adults or 0) + (booking.children or 0)
        return room.room_type_id.base_adults or 1

    @api.depends('checklist_ids.is_done', 'checklist_ids.is_mandatory')
    def _compute_progress(self):
        for task in self:
            items = task.checklist_ids
            if not items:
                task.checklist_progress = 0.0
                task.mandatory_done = True
                continue
            done = items.filtered('is_done')
            task.checklist_progress = 100.0 * len(done) / len(items)
            mandatory = items.filtered('is_mandatory')
            task.mandatory_done = all(mandatory.mapped('is_done'))

    @api.depends('started_at', 'done_at')
    def _compute_duration(self):
        for task in self:
            if task.started_at and task.done_at:
                delta = task.done_at - task.started_at
                task.duration_minutes = delta.total_seconds() / 60.0
            else:
                task.duration_minutes = 0.0

    @api.constrains('room_id', 'state')
    def _check_not_occupied_for_checkout_clean(self):
        for task in self:
            if task.task_type == 'checkout_clean' \
                    and task.state in ('draft', 'in_progress') \
                    and task.room_id.status == 'occupied':
                raise ValidationError(self.env._(
                    "Room %(room)s is still occupied, so it cannot be queued "
                    "for a checkout clean.", room=task.room_id.name,
                ))

    # --- workflow ---------------------------------------------------------
    def action_start(self):
        for task in self:
            if task.state != 'draft':
                raise UserError(self.env._(
                    "%(name)s is not waiting to be started.", name=task.name,
                ))
        self.write({
            'state': 'in_progress',
            'started_at': fields.Datetime.now(),
        })
        for task in self:
            task.room_id.status = 'cleaning'
            if not task.assigned_to:
                task.assigned_to = self.env.user
        return True

    def action_tick_all(self):
        """Tick every item at once, for a room that needed nothing replaced."""
        self.checklist_ids.write({'is_done': True})
        return True

    def action_done(self):
        """Finish the task and release the room.

        Refuses while a mandatory item is untouched: the whole point of the
        checklist is that a room cannot be declared ready with no towels in it.
        A supervisor who disagrees can still use the room's own manual override,
        which is recorded under their name.
        """
        for task in self:
            if task.state not in ('draft', 'in_progress'):
                raise UserError(self.env._(
                    "%(name)s is already %(state)s.",
                    name=task.name, state=task.state,
                ))
            if not task.mandatory_done:
                missing = task.checklist_ids.filtered(
                    lambda c: c.is_mandatory and not c.is_done
                )
                raise UserError(self.env._(
                    "These required items are not ticked yet: %(items)s.",
                    items=", ".join(missing.mapped('name')),
                ))
        self.write({'state': 'done', 'done_at': fields.Datetime.now()})
        for task in self:
            if task.issue_found:
                # A room with a fault is not ready, whatever the checklist says.
                task.room_id.status = 'out_of_order'
                task.room_id.message_post(body=self.env._(
                    "Housekeeping reported a fault on %(task)s: %(note)s",
                    task=task.name, note=task.issue_note or '-',
                ))
            else:
                task.room_id.status = 'ready'
            task._record_consumption()
        return True

    def _record_consumption(self):
        """Charge the previous guest for kit taken beyond the allowance."""
        self.ensure_one()
        booking = self.booking_id
        if not booking:
            return
        chargeable = self.checklist_ids.filtered(
            lambda c: c.kit_item_id.charge_if_extra
            and c.quantity_consumed > c.quantity_required
        )
        if not chargeable:
            return
        folio = booking._ensure_folio()
        self.env['hotel.folio.line'].create([
            {
                'folio_id': folio.id,
                'booking_id': booking.id,
                'room_id': self.room_id.id,
                'product_id': item.product_id.id,
                'name': self.env._(
                    "%(item)s consumed beyond the allowance in room %(room)s",
                    item=item.name, room=self.room_id.name,
                ),
                'quantity': item.quantity_consumed - item.quantity_required,
                'price_unit': item.product_id.lst_price,
                'tax_ids': [(6, 0, item.product_id.taxes_id.ids)],
                'charge_type': 'minibar',
                'charge_date': fields.Date.context_today(self),
                'source_model': self._name,
                'source_id': self.id,
            }
            for item in chargeable
        ])

    def action_cancel(self):
        self.write({'state': 'cancelled'})
        return True

    def action_report_issue(self):
        self.ensure_one()
        self.issue_found = True
        return True


class HotelHousekeepingChecklist(models.Model):
    """One line an attendant ticks."""

    _name = 'hotel.housekeeping.checklist'
    _description = 'Housekeeping Checklist Item'
    _order = 'task_id, sequence, id'

    task_id = fields.Many2one(
        'hotel.housekeeping.task', required=True, index=True,
        ondelete='cascade',
    )
    company_id = fields.Many2one(related='task_id.company_id', store=True)
    sequence = fields.Integer(default=10)
    kit_item_id = fields.Many2one('hotel.kit.item', readonly=True)
    name = fields.Char(required=True)
    product_id = fields.Many2one('product.product')
    item_type = fields.Selection(
        [('consumable', 'Consumable'), ('reusable', 'Reusable / Durable')],
        default='consumable',
        help="Consumable: restock and count what was used. Reusable: check "
             "it is present and in order — nothing to restock or bill.",
    )
    quantity_required = fields.Float(default=1.0)
    quantity_placed = fields.Float(
        help="What the attendant actually put in the room.",
    )
    quantity_consumed = fields.Float(
        help="What the previous guest used. Anything over the allowance is "
             "charged if the kit item says so.",
    )
    is_mandatory = fields.Boolean(default=True)
    is_done = fields.Boolean(string='Done')
    note = fields.Char()

    @api.onchange('is_done')
    def _onchange_is_done(self):
        """Ticking an item implies the required quantity was placed.

        Scaled up for a full room when the property opts in: a kit written
        for two guests should not quietly hand a party of four the same two
        water bottles. Reusable items (towels, kettle) are never scaled —
        one kettle is one kettle regardless of headcount.
        """
        for item in self:
            if not (item.is_done and not item.quantity_placed):
                continue
            qty = item.quantity_required
            task = item.task_id
            if item.item_type == 'consumable' and task.property_id.kit_scale_with_guests:
                base = task.room_id.room_type_id.base_adults or 1
                guests = task._target_guest_count()
                if guests > base:
                    qty = item.quantity_required * guests / base
            item.quantity_placed = qty

"""Cutting sessions: the cutting floor records what it cut each day (client, 17 October).

The cutter opens a session on a cutting plan, picks the garment, makes the marker and records what was
cut, rejected and kept that day, per colour and size, then closes the session. The next day is a new
session with its own number. Closing a session adds its pieces to the cutting plan's colour x size lines,
so posting to production, reconciliation and the reports keep working on the plan's totals.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class GarmentCuttingSession(models.Model):
    _name = 'garment.cutting.session'
    _description = 'Cutting Session'
    _inherit = ['mail.thread']
    _order = 'session_date desc, id desc'

    name = fields.Char('Session No.', required=True, readonly=True, copy=False, default=lambda self: _('New'))
    cutting_plan_id = fields.Many2one('garment.cutting.plan', 'Cutting Plan', required=True, ondelete='cascade',
                                      index=True, readonly=True)
    plan_id = fields.Many2one(related='cutting_plan_id.plan_id', store=True, string='Garment Plan')
    company_id = fields.Many2one(related='cutting_plan_id.company_id', store=True)
    session_date = fields.Date('Cutting Date', required=True, default=fields.Date.context_today, tracking=True)
    cutter_id = fields.Many2one('res.users', 'Cutter', default=lambda self: self.env.user, tracking=True)
    garment_tmpl_ids = fields.Many2many('product.template', compute='_compute_garment_tmpl_ids')
    product_tmpl_id = fields.Many2one(
        'product.template', 'Garment', domain="[('id', 'in', garment_tmpl_ids)]", tracking=True,
        help="The garment cut in this session. Leave empty to record every garment of the cutting plan.")
    state = fields.Selection([('open', 'Open'), ('closed', 'Closed')], default='open', required=True,
                             tracking=True, copy=False)
    opened_at = fields.Datetime('Opened', default=fields.Datetime.now, readonly=True, copy=False)
    closed_at = fields.Datetime('Closed', readonly=True, copy=False)
    line_ids = fields.One2many('garment.cutting.session.line', 'session_id', 'Colour x Size')
    marker_ids = fields.One2many('garment.cutting.marker', 'session_id', 'Markers')
    cut_piece_ids = fields.One2many('garment.cut.piece', 'session_id', 'Cut Pieces')
    total_cut = fields.Float('Cut Pcs', compute='_compute_totals')
    total_rejected = fields.Float('Rejected Pcs', compute='_compute_totals')
    total_good = fields.Float('Good Pcs', compute='_compute_totals')
    note = fields.Text('Remarks')

    _one_open_session = models.UniqueIndex(
        '(cutting_plan_id) WHERE state = \'open\'',
        "This cutting plan already has an open session. Close it before opening a new one.")

    @api.depends('cutting_plan_id.line_ids.product_id')
    def _compute_garment_tmpl_ids(self):
        for session in self:
            session.garment_tmpl_ids = session.cutting_plan_id.line_ids.product_id.product_tmpl_id

    @api.depends('line_ids.actual_cut_qty', 'line_ids.rejected_qty')
    def _compute_totals(self):
        for session in self:
            session.total_cut = sum(session.line_ids.mapped('actual_cut_qty'))
            session.total_rejected = sum(session.line_ids.mapped('rejected_qty'))
            session.total_good = sum(session.line_ids.mapped('good_qty'))

    def _garment_line_values(self, cutting_plan, product_tmpl):
        lines = cutting_plan.line_ids
        if product_tmpl:
            lines = lines.filtered(lambda l: l.product_id.product_tmpl_id == product_tmpl)
        return [fields.Command.create({'cutting_line_id': line.id}) for line in lines]

    @api.onchange('product_tmpl_id')
    def _onchange_product_tmpl_id(self):
        """Pick the garment and its colours and sizes appear, ready to type the day's cutting."""
        if self.state == 'open' and not any(self.line_ids.mapped('actual_cut_qty')):
            self.line_ids = [fields.Command.clear()] + self._garment_line_values(
                self.cutting_plan_id, self.product_tmpl_id)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            plan = self.env['garment.cutting.plan'].browse(vals.get('cutting_plan_id'))
            if plan.state not in ('approved', 'started'):
                raise UserError(_("Approve cutting plan %s before cutting on it.", plan.name))
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('garment.cutting.session') or _('New')
            if not vals.get('line_ids'):
                vals['line_ids'] = self._garment_line_values(
                    plan, self.env['product.template'].browse(vals.get('product_tmpl_id')))
        sessions = super().create(vals_list)
        for session in sessions:
            session.cutting_plan_id.message_post(body=_(
                "Cutting session %(session)s opened for %(date)s.", session=session._get_html_link(),
                date=session.session_date))
        return sessions

    def write(self, vals):
        if self.filtered(lambda s: s.state == 'closed') and set(vals) - {'note', 'state', 'closed_at'} \
                and not self.env.context.get('garment_session_reopen'):
            raise UserError(_("A closed session cannot be changed. A Garment Planning Manager can reopen it."))
        return super().write(vals)

    def action_close(self):
        """Close the day: its pieces are added to the cutting plan's colour x size lines."""
        for session in self:
            if session.state != 'open':
                continue
            lines = session.line_ids.filtered(lambda l: l.actual_cut_qty or l.rejected_qty)
            if not lines:
                raise UserError(_("Type the pieces cut today on %s before closing it.", session.name))
            posted = lines.cutting_line_id.filtered('posted')
            if posted:
                raise UserError(_("These colours and sizes are already posted to production: %s",
                                  ", ".join(posted.product_id.mapped('display_name'))))
            for line in lines:
                target = line.cutting_line_id
                target.write({'actual_cut_qty': target.actual_cut_qty + line.actual_cut_qty,
                              'rejected_qty': target.rejected_qty + line.rejected_qty})
            session.write({'state': 'closed', 'closed_at': fields.Datetime.now()})
            session.cutting_plan_id.message_post(body=_(
                "Cutting session %(session)s of %(date)s closed: %(cut)s pieces cut, %(rejected)s rejected, "
                "%(good)s good.", session=session._get_html_link(), date=session.session_date,
                cut=session.total_cut, rejected=session.total_rejected, good=session.total_good))
        return self.env['garment.fabric.plan']._garment_notify(
            _("Session closed"), _("The pieces are added to the cutting plan. Open a new session for the next cutting."))

    def action_reopen(self):
        """Undo a close (a wrong figure): the session's pieces are taken off the cutting plan again."""
        self.cutting_plan_id._garment_require_manager()
        for session in self.filtered(lambda s: s.state == 'closed'):
            if session.line_ids.cutting_line_id.filtered('posted'):
                raise UserError(_("%s is already posted to production and cannot be reopened.", session.name))
            for line in session.line_ids.filtered(lambda l: l.actual_cut_qty or l.rejected_qty):
                target = line.cutting_line_id
                target.write({'actual_cut_qty': max(target.actual_cut_qty - line.actual_cut_qty, 0.0),
                              'rejected_qty': max(target.rejected_qty - line.rejected_qty, 0.0)})
            session.with_context(garment_session_reopen=True).write({'state': 'open', 'closed_at': False})
        return True

    def action_generate_cut_pieces(self):
        """Bundles for the good pieces of this session, numbered with the session so each day is traceable."""
        self.ensure_one()
        location = self.env['stock.location'].search([
            ('garment_stage_code', '=', 'cutting'), ('company_id', 'in', (self.company_id.id, False))], limit=1)
        bundle_size = 20.0
        taken = set(self.cutting_plan_id.cut_piece_ids.mapped('bundle_no'))
        prefix = self.name.split('/')[-1]
        created = self.env['garment.cut.piece']
        for line in self.line_ids.filtered(lambda l: l.good_qty > 0):
            remaining, number = line.good_qty, 0
            while remaining > 0:
                number += 1
                bundle_no = "%s-%s-%s-%s" % (prefix, line.colour_value_id.name or '', line.size_value_id.name or '',
                                             str(number).zfill(2))
                if bundle_no not in taken:
                    created |= created.create({
                        'cutting_plan_id': self.cutting_plan_id.id, 'session_id': self.id,
                        'cutting_line_id': line.cutting_line_id.id, 'bundle_no': bundle_no,
                        'colour_value_id': line.colour_value_id.id, 'size_value_id': line.size_value_id.id,
                        'qty_pieces': min(bundle_size, remaining),
                        'location_id': location.id if location else False,
                    })
                remaining -= bundle_size
        if not created:
            return self.env['garment.fabric.plan']._garment_notify(
                _("Nothing to bundle"), _("Type the good pieces first, or the bundles already exist."), 'info')
        return self.env['garment.fabric.plan']._garment_notify(_("Cut pieces registered"), _(
            "%(count)s bundles of session %(session)s.", count=len(created), session=self.name))


class GarmentCuttingSessionLine(models.Model):
    _name = 'garment.cutting.session.line'
    _description = 'Cutting Session Line'
    _order = 'session_id, colour_value_id, size_value_id, id'

    session_id = fields.Many2one('garment.cutting.session', required=True, ondelete='cascade', index=True)
    state = fields.Selection(related='session_id.state')
    cutting_line_id = fields.Many2one('garment.cutting.plan.line', 'Colour x Size', required=True,
                                      ondelete='cascade')
    product_id = fields.Many2one(related='cutting_line_id.product_id', store=True, string='Variant')
    colour_value_id = fields.Many2one(related='cutting_line_id.colour_value_id', store=True, string='Colour')
    size_value_id = fields.Many2one(related='cutting_line_id.size_value_id', store=True, string='Size')
    required_qty = fields.Float(related='cutting_line_id.so_qty', string='Required')
    good_before_qty = fields.Float('Cut Before', compute='_compute_before', digits=(12, 2),
                                   help="Good pieces of this colour and size cut in earlier, closed sessions.")
    to_cut_qty = fields.Float('To Cut at Start', compute='_compute_before', digits=(12, 2),
                              help="What earlier sessions left to cut, before this session.")
    actual_cut_qty = fields.Float('Cut Today', digits=(12, 2))
    rejected_qty = fields.Float('Rejected', digits=(12, 2))
    good_qty = fields.Float('Good', compute='_compute_split', digits=(12, 2))
    excess_qty = fields.Float('Excess', compute='_compute_split', digits=(12, 2))
    short_qty = fields.Float('Short', compute='_compute_split', digits=(12, 2))
    # client, 27 October: Required, Cut Today, Total Cut and Still to Cut = Required - Total Cut
    total_cut_qty = fields.Float(
        'Total Cut', compute='_compute_split', digits=(12, 2),
        help="Good pieces cut in all sessions, this one included. Rejected pieces are cut again, so they do not count.")
    balance_qty = fields.Float('Still to Cut', compute='_compute_split', digits=(12, 2),
                               help="Required less Total Cut.")
    limit_qty = fields.Float(related='cutting_line_id.planned_cut_qty', string='Planned Cut')

    @api.depends('cutting_line_id', 'session_id.state')
    def _compute_before(self):
        for line in self:
            earlier = self.search([
                ('cutting_line_id', '=', line.cutting_line_id.id), ('session_id.state', '=', 'closed'),
                ('id', '!=', line._origin.id or 0)]) if line.cutting_line_id else self.browse()
            if line.session_id.state == 'closed':
                # a closed session counts only what was closed before it
                earlier = earlier.filtered(lambda e: (e.session_id.closed_at or e.session_id.create_date)
                                           < (line.session_id.closed_at or line.session_id.create_date))
            line.good_before_qty = sum(earlier.mapped('good_qty'))
            line.to_cut_qty = max(line.required_qty - line.good_before_qty, 0.0)

    @api.depends('actual_cut_qty', 'rejected_qty', 'to_cut_qty', 'good_before_qty', 'required_qty')
    def _compute_split(self):
        for line in self:
            good = max(line.actual_cut_qty - line.rejected_qty, 0.0)
            line.good_qty = good
            to_cut = line.to_cut_qty
            line.excess_qty = max(good - to_cut, 0.0)
            line.short_qty = max(to_cut - good, 0.0)
            line.total_cut_qty = line.good_before_qty + good
            line.balance_qty = line.required_qty - line.total_cut_qty

    @api.constrains('actual_cut_qty', 'rejected_qty')
    def _check_not_above_required(self):
        """Cutting more than required (and the planned cutting allowance) needs a Garment Planning Manager."""
        if self.env.user.has_group('dotbd_garment_planning.group_garment_manager') \
                or self.env.context.get('garment_session_reopen'):
            return
        for line in self:
            limit = max(line.required_qty, line.limit_qty)
            if line.total_cut_qty - limit > 0.001:
                raise ValidationError(_(
                    "%(colour)s %(size)s: %(total)s pieces cut in total, but %(limit)s are required. "
                    "Only a Garment Planning Manager can cut more than required.",
                    colour=line.colour_value_id.name or '', size=line.size_value_id.name or '',
                    total="%g" % line.total_cut_qty, limit="%g" % limit))

    def write(self, vals):
        if self.filtered(lambda l: l.session_id.state == 'closed') and not self.env.context.get('garment_session_reopen'):
            raise UserError(_("A closed session cannot be changed. A Garment Planning Manager can reopen it."))
        return super().write(vals)

    @api.constrains('actual_cut_qty', 'rejected_qty')
    def _check_quantities(self):
        for line in self:
            if line.actual_cut_qty < 0 or line.rejected_qty < 0:
                raise ValidationError(_("Cutting quantities cannot be negative."))
            if line.rejected_qty > line.actual_cut_qty:
                raise ValidationError(_("Rejected pieces cannot exceed the pieces cut."))

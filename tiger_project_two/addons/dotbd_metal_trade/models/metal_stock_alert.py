from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .metal_access import require_feature
from .product import _fmt


class MetalStockAlert(models.Model):
    """A minimum for one store or the factory: warn the right people when free stock drops below it.

    One rule = what (a product or a whole category, optionally one form such as mother coil) + where (a warehouse,
    or one location inside it such as the factory floor) + the minimum in kg and/or in coils/pieces. The check runs
    from a scheduled action; people are told once when stock crosses below the minimum, not on every run, and again
    only after it was refilled.
    """
    _name = 'metal.stock.alert'
    _description = 'Low Stock Alert'
    _inherit = ['mail.thread']
    _order = 'state desc, sequence, id'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True, readonly=False)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    product_id = fields.Many2one('product.product', check_company=True, domain="[('is_storable', '=', True)]",
                                 tracking=True)
    categ_id = fields.Many2one('product.category', 'Product Category', tracking=True,
                               help="Watch the total of every product in this category instead of one product.")
    count_uom_id = fields.Many2one('uom.uom', 'Form',
                                   help="Only this form, e.g. mother coils. Empty = every form together.")
    warehouse_id = fields.Many2one('stock.warehouse', 'Warehouse', check_company=True, tracking=True,
                                   help="Empty = the whole company.")
    location_id = fields.Many2one('stock.location', 'Store / Factory', check_company=True, tracking=True,
                                  domain="[('usage', '=', 'internal'), ('company_id', 'in', (company_id, False))]",
                                  help="One location (and what is inside it), e.g. the factory floor or one godown. "
                                       "Empty = the whole warehouse.")
    min_weight = fields.Float('Minimum Weight', digits='Product Unit', tracking=True)
    min_count = fields.Float('Minimum Coils/Pieces', digits='Product Unit', tracking=True)
    user_ids = fields.Many2many('res.users', string='Tell', domain="[('share', '=', False)]",
                                default=lambda self: self.env.user,
                                help="Store keepers for a store rule, the factory manager for a factory rule.")
    free_weight = fields.Float('Free Weight', digits='Product Unit', compute='_compute_free', store=True)
    free_count = fields.Float('Free Coils/Pieces', digits='Product Unit', compute='_compute_free', store=True)
    state = fields.Selection([('ok', 'Enough'), ('low', 'Low')], default='ok', readonly=True, tracking=True)
    last_alert = fields.Datetime('Last Warned', readonly=True)
    rule_text = fields.Char('The Rule', compute='_compute_texts',
                            help="The rule in one sentence, as it is set on this form.")
    status_text = fields.Char('Status', compute='_compute_texts')

    _check_minimum = models.Constraint('CHECK(min_weight >= 0 AND min_count >= 0)',
                                       'A minimum cannot be negative.')

    @api.constrains('product_id', 'categ_id', 'min_weight', 'min_count')
    def _check_rule(self):
        for alert in self:
            if not alert.product_id and not alert.categ_id:
                raise ValidationError(self.env._("Choose a product or a product category to watch."))
            if not alert.min_weight and not alert.min_count:
                raise ValidationError(self.env._("Set a minimum weight or a minimum number of coils/pieces."))

    @api.onchange('location_id')
    def _onchange_location_id(self):
        if self.location_id.warehouse_id:
            self.warehouse_id = self.location_id.warehouse_id

    @api.depends('product_id', 'categ_id', 'count_uom_id', 'warehouse_id', 'location_id')
    def _compute_name(self):
        for alert in self:
            what = alert.product_id.display_name or alert.categ_id.display_name or ''
            if alert.count_uom_id:
                what = '%s (%s)' % (what, alert.count_uom_id.name)
            where = alert.location_id.display_name or alert.warehouse_id.name or alert.company_id.name or ''
            alert.name = '%s @ %s' % (what, where) if what else where

    @api.depends('product_id', 'categ_id', 'count_uom_id', 'warehouse_id', 'location_id', 'min_weight',
                 'min_count', 'user_ids', 'free_weight', 'free_count', 'state', 'last_alert')
    def _compute_texts(self):
        for alert in self:
            what = alert.product_id.display_name or (
                alert.categ_id and self.env._('every product of %s', alert.categ_id.display_name))
            minimums = []
            if alert.min_weight:
                minimums.append(self.env._('%s kg', _fmt(alert.min_weight)))
            if alert.min_count:
                minimums.append(self.env._('%(count)s %(form)s', count=_fmt(alert.min_count),
                                           form=alert.count_uom_id.name or self.env._('coils/pieces')))
            if not what or not minimums:
                alert.rule_text = self.env._('Choose what to watch (step 1) and set a minimum (step 3).')
                alert.status_text = False
                continue
            if alert.count_uom_id:
                what = '%s (%s)' % (what, alert.count_uom_id.name)
            where = alert.location_id.display_name or alert.warehouse_id.name or self.env._('the whole company')
            people = ', '.join(alert.user_ids.mapped('name')) or self.env._('nobody yet')
            alert.rule_text = self.env._(
                'Tell %(people)s when free %(what)s at %(where)s drops below %(minimum)s.',
                people=people, what=what, where=where, minimum=self.env._(' or ').join(minimums))
            figures = self.env._('%(weight)s kg and %(count)s coils/pieces free',
                                 weight=_fmt(alert.free_weight), count=_fmt(alert.free_count))
            if alert.state == 'low':
                alert.status_text = self.env._('Low: only %s.', figures)
            else:
                alert.status_text = self.env._('Enough: %s.', figures)

    def _domain(self):
        self.ensure_one()
        domain = [('company_id', '=', self.company_id.id)]
        if self.product_id:
            domain.append(('product_id', '=', self.product_id.id))
        else:
            domain.append(('categ_id', 'child_of', self.categ_id.id))
        if self.count_uom_id:
            domain.append(('count_uom_id', '=', self.count_uom_id.id))
        if self.location_id:
            domain.append(('location_id', 'child_of', self.location_id.id))
        elif self.warehouse_id:
            domain.append(('warehouse_id', '=', self.warehouse_id.id))
        else:
            domain.append(('warehouse_id', '!=', False))
        return domain

    def _mt_free(self):
        """(free kg, free coils/pieces) = on hand minus what open deliveries already reserved there."""
        self.ensure_one()
        report = self.env['metal.stock.count.report'].sudo()
        (weight, count), = report._read_group(self._domain(), [], ['weight_qty:sum', 'count_qty:sum'])
        weight, count = weight or 0.0, count or 0.0
        move_domain = [('state', 'in', ('assigned', 'partially_available')), ('company_id', '=', self.company_id.id),
                       ('location_dest_id.usage', '!=', 'internal')]
        move_domain += [('product_id', '=', self.product_id.id)] if self.product_id else \
            [('product_id.categ_id', 'child_of', self.categ_id.id)]
        if self.count_uom_id:
            move_domain.append(('mt_count_uom_id', '=', self.count_uom_id.id))
        if self.location_id:
            move_domain.append(('location_id', 'child_of', self.location_id.id))
        elif self.warehouse_id:
            move_domain.append(('location_id.warehouse_id', '=', self.warehouse_id.id))
        for move in self.env['stock.move'].sudo().search(move_domain):
            share = move.quantity / move.product_uom_qty if move.product_uom_qty else 0.0
            weight -= move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id)
            count -= (move.mt_count_qty or 0.0) * share
        return weight, count

    @api.depends('product_id', 'categ_id', 'count_uom_id', 'warehouse_id', 'location_id')
    def _compute_free(self):
        for alert in self:
            if alert.product_id or alert.categ_id:
                alert.free_weight, alert.free_count = alert._mt_free()
            else:
                alert.free_weight = alert.free_count = 0.0

    def _mt_is_low(self):
        self.ensure_one()
        return (self.min_weight and self.free_weight < self.min_weight) or \
            (self.min_count and self.free_count < self.min_count)

    def _mt_check(self):
        """Refresh the figures; tell people only on the way down (ok → low)."""
        warned = self.browse()
        for alert in self:
            alert.free_weight, alert.free_count = alert._mt_free()
            low = alert._mt_is_low()
            if low and alert.state == 'ok':
                alert._mt_warn()
                warned |= alert
            alert.state = 'low' if low else 'ok'
        return warned

    def _mt_warn(self):
        self.ensure_one()
        wanted = []
        if self.min_weight:
            wanted.append(self.env._('%(free)s kg free, minimum %(min)s kg',
                                     free=_fmt(self.free_weight), min=_fmt(self.min_weight)))
        if self.min_count:
            wanted.append(self.env._('%(free)s coils/pieces free, minimum %(min)s',
                                     free=_fmt(self.free_count), min=_fmt(self.min_count)))
        self.message_post(
            body=self.env._('Low stock: %(name)s. %(figures)s.', name=self.name, figures='; '.join(wanted)),
            subject=self.env._('Low stock: %s', self.name),
            partner_ids=self.user_ids.partner_id.ids,
            message_type='comment', subtype_xmlid='mail.mt_comment')
        self.last_alert = fields.Datetime.now()

    @api.model
    def _cron_check(self):
        for company in self.env['res.company'].search([]):
            self.with_company(company).search([('company_id', '=', company.id)])._mt_check()

    def action_check(self):
        require_feature(self.env, 'group_stock_alert', self.env._('Low Stock Alerts'))
        warned = self._mt_check()
        low = self.filtered(lambda a: a.state == 'low')
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'warning' if low else 'success',
            'message': self.env._('%(low)s of %(all)s rules are low; %(warned)s new warnings sent.',
                                  low=len(low), all=len(self), warned=len(warned)),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
        }}

    @api.model_create_multi
    def create(self, vals_list):
        require_feature(self.env, 'group_stock_alert', self.env._('Low Stock Alerts'))
        return super().create(vals_list)

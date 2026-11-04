"""One value for many yarn bags or fabric rolls at once (client, 27 October).

Registering 123 bags that all weigh 25.000 kg should not mean typing 25.000 a hundred and twenty-three
times: pick the bags (all of them, or only some), type the value once and apply it. Each bag or roll can
still be corrected on its own afterwards.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError

BULK_FIELDS = {
    'bag': [('actual_kg', 'Actual KG')],
    'roll': [('net_kg', 'Net KG'), ('gsm', 'GSM'), ('width_inch', 'Width (inch)'),
             ('shrinkage_pct', 'Shrinkage (%)'), ('length_m', 'Length (m)')],
}
MODELS = {'bag': 'garment.yarn.bag', 'roll': 'garment.fabric.roll'}


class GarmentBulkValue(models.TransientModel):
    _name = 'garment.bulk.value'
    _description = 'Set One Value on Many Bags or Rolls'

    target = fields.Selection([('bag', 'Yarn Bags'), ('roll', 'Fabric Rolls')], required=True, readonly=True)
    field_name = fields.Selection(
        [item for items in BULK_FIELDS.values() for item in items], 'Value to Set', required=True)
    value = fields.Float('Value', digits=(12, 3))
    line_ids = fields.One2many('garment.bulk.value.line', 'wizard_id', 'Bags / Rolls')
    selected_count = fields.Integer('Selected', compute='_compute_selected_count')

    @api.depends('line_ids.selected')
    def _compute_selected_count(self):
        for wizard in self:
            wizard.selected_count = len(wizard.line_ids.filtered('selected'))

    @api.model
    def _garment_open(self, records, target):
        """The dialog for `records` (bags or rolls), every one of them ticked."""
        if not records:
            raise UserError(_("There is nothing to set: no bags or rolls yet."))
        wizard = self.create({
            'target': target,
            'field_name': BULK_FIELDS[target][0][0],
            'line_ids': [fields.Command.create({'res_id': record.id, 'selected': True}) for record in records],
        })
        return wizard._garment_reopen()

    def _garment_reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
            'view_mode': 'form', 'target': 'new',
            'name': _("Set Values on Yarn Bags") if self.target == 'bag' else _("Set Values on Fabric Rolls"),
        }

    def action_select_all(self):
        self.line_ids.selected = True
        return self._garment_reopen()

    def action_clear(self):
        self.line_ids.selected = False
        return self._garment_reopen()

    def _garment_selected_rolls(self):
        self.ensure_one()
        if self.target != 'roll':
            raise UserError(_("Only fabric rolls are inspected here."))
        rolls = self.env['garment.fabric.roll'].browse(self.line_ids.filtered('selected').mapped('res_id')).exists()
        if not rolls:
            raise UserError(_("Tick the rolls to inspect, or press Select All."))
        return rolls

    def action_approve_selected(self):
        """Client, 27 October: inspect 30 to 100 rolls in one go instead of one by one."""
        rolls = self._garment_selected_rolls()
        rolls.action_pass()
        return self.env['garment.fabric.plan']._garment_notify(_("Rolls approved"), _(
            "%s rolls approved. Any roll can still be rejected or put on hold on its own.", len(rolls)))

    def action_reject_selected(self):
        rolls = self._garment_selected_rolls()
        rolls.action_fail()
        return self.env['garment.fabric.plan']._garment_notify(_("Rolls rejected"), _(
            "%s rolls rejected. Record what happens to them on Garments > Quality > Rejected Goods.", len(rolls)),
            'warning')

    def action_apply(self):
        self.ensure_one()
        if self.field_name not in dict(BULK_FIELDS[self.target]):
            raise UserError(_("Choose a value that belongs to %s.", dict(self._fields['target'].selection)[self.target]))
        if self.value < 0:
            raise UserError(_("The value cannot be negative."))
        records = self.env[MODELS[self.target]].browse(self.line_ids.filtered('selected').mapped('res_id')).exists()
        if not records:
            raise UserError(_("Tick the bags or rolls to set, or press Select All."))
        records.write({self.field_name: self.value})
        label = dict(self._fields['field_name']._description_selection(self.env))[self.field_name]
        return self.env['garment.fabric.plan']._garment_notify(_("Values set"), _(
            "%(label)s %(value)s set on %(count)s %(what)s. Any of them can still be changed one by one.",
            label=label, value="%g" % self.value, count=len(records),
            what=_("bags") if self.target == 'bag' else _("rolls")))


class GarmentBulkValueLine(models.TransientModel):
    _name = 'garment.bulk.value.line'
    _description = 'Bag or Roll to Set'
    _order = 'id'

    wizard_id = fields.Many2one('garment.bulk.value', required=True, ondelete='cascade')
    res_id = fields.Integer(required=True)
    selected = fields.Boolean('Select')
    name = fields.Char('Bag / Roll', compute='_compute_info')
    product = fields.Char('Item', compute='_compute_info')
    current = fields.Char('Now', compute='_compute_info')
    result = fields.Char('Result', compute='_compute_info')

    @api.depends('res_id', 'wizard_id.field_name')
    def _compute_info(self):
        for line in self:
            wizard = line.wizard_id
            record = self.env[MODELS[wizard.target]].browse(line.res_id).exists() if wizard.target else False
            if not record:
                line.name = line.product = line.current = line.result = False
                continue
            line.result = dict(record._fields['result']._description_selection(self.env)).get(record.result) \
                if wizard.target == 'roll' else False
            line.name = record.bag_no if wizard.target == 'bag' else record.roll_no
            line.product = record.product_id.display_name
            value = record[wizard.field_name] if wizard.field_name in record._fields else 0.0
            line.current = "%g" % value


class GarmentFabricPlanBulk(models.Model):
    _inherit = 'garment.fabric.plan'

    def action_bulk_bags(self):
        self.ensure_one()
        return self.env['garment.bulk.value']._garment_open(self.bag_ids, 'bag')

    def action_bulk_rolls(self):
        self.ensure_one()
        return self.env['garment.bulk.value']._garment_open(self.roll_ids, 'roll')


class GarmentYarnBagBulk(models.Model):
    _inherit = 'garment.yarn.bag'

    def action_bulk_values(self):
        """From the Yarn Bag Register list: the ticked bags."""
        return self.env['garment.bulk.value']._garment_open(self, 'bag')


class GarmentFabricRollBulk(models.Model):
    _inherit = 'garment.fabric.roll'

    def action_bulk_values(self):
        """From the roll register list: the ticked rolls."""
        return self.env['garment.bulk.value']._garment_open(self, 'roll')


class GarmentDyeingPlanBulk(models.Model):
    _inherit = 'garment.dyeing.plan'

    def action_bulk_rolls(self):
        self.ensure_one()
        return self.env['garment.bulk.value']._garment_open(self.roll_ids, 'roll')

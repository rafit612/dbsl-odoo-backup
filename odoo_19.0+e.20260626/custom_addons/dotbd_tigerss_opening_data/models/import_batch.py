from odoo import api, fields, models, _
from odoo.exceptions import UserError
from ..source_data import digest


class TigerssImportBatch(models.Model):
    _name = 'tigerss.opening.import.batch'
    _description = 'Tiger SS Import History'
    _order = 'id desc'

    name = fields.Char(required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda s: s.env.company)
    state = fields.Selection([('done', 'Imported'), ('undone', 'Undone')], default='done', required=True)
    source_hash = fields.Char(readonly=True)
    item_ids = fields.One2many('tigerss.opening.import.item', 'batch_id', readonly=True)
    move_ids = fields.Many2many('account.move', readonly=True)
    stock_move_ids = fields.Many2many('stock.move', readonly=True)
    reversal_ids = fields.Many2many('account.move', 'tigerss_batch_reversal_rel', readonly=True)
    log = fields.Text(readonly=True)

    def _check_manager(self):
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(_('Only Accounting administrators may import or undo.'))
        if self.company_id != self.env.company:
            raise UserError(_('Switch to the company that owns this import.'))

    def action_undo(self):
        self.ensure_one()
        self._check_manager()
        self.env.cr.execute('SELECT pg_advisory_xact_lock(%s, %s)', [190906, self.company_id.id])
        if self.state != 'done':
            raise UserError(_('This import has already been undone.'))
        later = self.env['tigerss.opening.import.item'].search([
            ('company_id', '=', self.company_id.id), ('batch_id.state', '=', 'done'), ('batch_id', '>', self.id)])
        owned = {(i.model_name, i.res_id) for i in self.item_ids.filtered('created')}
        if any((i.model_name, i.res_id) in owned for i in later):
            raise UserError(_('Undo later imports that reference these records first.'))
        created = self.item_ids.filtered('created')
        products = self.env['product.template'].browse(created.filtered(lambda i: i.kind == 'product').mapped('res_id')).exists()
        partners = self.env['res.partner'].browse(created.filtered(lambda i: i.kind in ('customer', 'vendor', 'contact')).mapped('res_id')).exists()
        variants = products.product_variant_ids
        # Detect edits and usage before any reversal. Undo is intentionally all-or-nothing.
        for item in created:
            record = self.env[item.model_name].browse(item.res_id).exists()
            if not record or item._current_fingerprint() != item.record_fingerprint:
                raise UserError(_('Cannot undo: %s was edited or deleted after import.') % item.source_name)
        if self.env['stock.move'].search_count([
            ('product_id', 'in', variants.ids), ('id', 'not in', self.stock_move_ids.ids), ('state', '!=', 'cancel')]):
            raise UserError(_('Cannot undo: an imported product has subsequent stock operations.'))
        quants = self.env['stock.quant'].search([('product_id', 'in', variants.ids), ('location_id.usage', '=', 'internal')])
        if any(quants.mapped('inventory_quantity_set')):
            raise UserError(_('Cannot undo inventory with pending count changes.'))
        if any(quants.mapped('reserved_quantity')):
            raise UserError(_('Cannot undo reserved inventory.'))
        if self.env['account.move.line'].search_count([
            ('move_id', 'not in', self.move_ids.ids), '|', ('partner_id', 'in', partners.ids), ('product_id', 'in', variants.ids)]):
            raise UserError(_('Cannot undo: imported contacts or products have other accounting entries.'))
        for model, domain in [
            ('sale.order', [('partner_id', 'in', partners.ids), ('state', '!=', 'cancel')]),
            ('purchase.order', [('partner_id', 'in', partners.ids), ('state', '!=', 'cancel')]),
            ('sale.order.line', [('product_id', 'in', variants.ids), ('state', '!=', 'cancel')]),
            ('purchase.order.line', [('product_id', 'in', variants.ids), ('state', '!=', 'cancel')]),
        ]:
            if model in self.env and self.env[model].search_count(domain):
                raise UserError(_('Cannot undo: records from this import are used in sales or purchases.'))
        lines = self.move_ids.line_ids
        if lines.filtered(lambda l: l.matched_debit_ids or l.matched_credit_ids):
            raise UserError(_('Cannot undo reconciled opening balances.'))
        if any(m.state != 'posted' for m in self.move_ids):
            raise UserError(_('Opening entries were changed. Review them before undoing.'))
        banks = self.env['res.partner.bank'].browse(created.filtered(lambda i: i.kind == 'bank').mapped('res_id'))
        if banks and self.env['account.journal'].search_count([('bank_account_id', 'in', banks.ids)]):
            raise UserError(_('Cannot undo: an imported bank account is now used by a journal.'))
        with self.env.cr.savepoint():
            reversals = self.move_ids._reverse_moves(
                [{'date': fields.Date.context_today(self), 'ref': 'Undo %s' % self.name} for m in self.move_ids], cancel=True)
            for quant in quants:
                quant.with_context(inventory_mode=True).inventory_quantity = 0
            quants.action_apply_inventory()
            products.action_archive()
            partners.action_archive()
            banks.unlink()
            self.sudo().write({'state': 'undone', 'reversal_ids': [(6, 0, reversals.ids)],
                        'log': (self.log or '') + '\nUNDONE: stock cleared, opening entries reversed; newly created products/contacts archived. Existing records and shared categories/configuration retained.'})
        return True


class TigerssImportItem(models.Model):
    _name = 'tigerss.opening.import.item'
    _description = 'Tiger SS Source Record Mapping'

    batch_id = fields.Many2one('tigerss.opening.import.batch', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='batch_id.company_id', store=True, index=True)
    kind = fields.Selection([(k, k.title()) for k in ('customer', 'vendor', 'contact', 'product', 'bank', 'receivable', 'payable', 'bank_balance')], required=True)
    source_key = fields.Char(required=True, index=True)
    source_name = fields.Char()
    identity = fields.Char(index=True)
    model_name = fields.Char(required=True)
    res_id = fields.Integer(required=True)
    created = fields.Boolean()
    write_stamp = fields.Char()
    source_data = fields.Json()

    record_fingerprint = fields.Char()

    def _current_fingerprint(self):
        self.ensure_one()
        record = self.env[self.model_name].with_context(active_test=False).browse(self.res_id).exists()
        fields_by_model = {
            'res.partner': ['name', 'phone', 'street', 'street2', 'city', 'email', 'vat', 'active', 'parent_id'],
            'product.template': ['name', 'list_price', 'standard_price', 'categ_id', 'uom_id', 'tracking', 'is_storable', 'active'],
            'res.partner.bank': ['acc_number', 'acc_holder_name', 'bank_id', 'partner_id', 'active'],
        }
        return digest(record.read(fields_by_model.get(self.model_name, ['write_date']), load=None))

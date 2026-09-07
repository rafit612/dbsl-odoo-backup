import hashlib
import json
import re
import secrets
from pathlib import Path

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from ..source_data import read_sources, digest


class TigerssOpeningImportWizard(models.TransientModel):
    _name = 'tigerss.opening.import.wizard'
    _description = 'Tiger SS Customers, Vendors and Inventory Import'

    state = fields.Selection([('draft', 'Draft'), ('previewed', 'Fetched'), ('done', 'Imported')], default='draft')
    company_id = fields.Many2one('res.company', required=True, default=lambda s: s.env.company)
    warehouse_id = fields.Many2one('stock.warehouse', required=True,
        default=lambda s: s.env['stock.warehouse'].search([('company_id', '=', s.env.company.id)], limit=1))
    opening_date = fields.Date(required=True, default='2026-09-01')
    do_customers = fields.Boolean('Customers', default=True)
    do_vendors = fields.Boolean('Vendors', default=True)
    do_inventory = fields.Boolean('Inventory Products & Stock', default=True)
    do_opening_balances = fields.Boolean('Customer Receivables / Vendor Payables', default=True)
    do_banks = fields.Boolean('Bank Accounts & Opening Balances', default=True)
    accept_source_warnings = fields.Boolean('I reviewed the source warnings')
    log = fields.Text(readonly=True)
    source_snapshot = fields.Json(readonly=True)
    snapshot_hash = fields.Char(readonly=True)
    selection_hash = fields.Char(readonly=True)
    batch_id = fields.Many2one('tigerss.opening.import.batch', readonly=True)
    undo_batch_id = fields.Many2one('tigerss.opening.import.batch', string='Previous Import to Undo',
        domain="[('company_id', '=', company_id), ('state', '=', 'done')]")
    preview_line_ids = fields.One2many('tigerss.opening.import.preview.line', 'wizard_id', readonly=True)
    preview_count = fields.Integer(compute='_compute_preview_count')

    @api.depends('preview_line_ids')
    def _compute_preview_count(self):
        for w in self:
            w.preview_count = len(w.preview_line_ids)

    def _check_manager(self):
        self.ensure_one()
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(_('Only Accounting administrators may import.'))
        if self.company_id != self.env.company:
            raise UserError(_('Switch to the selected company before fetching or importing.'))

    def _options_hash(self):
        return digest([self.company_id.id, self.warehouse_id.id, str(self.opening_date), self.do_customers,
                       self.do_vendors, self.do_inventory, self.do_opening_balances, self.do_banks])

    def _source(self):
        root = Path(__file__).resolve().parents[1]
        try:
            # Re-read revised sources on every Fetch; the JSON is the shipped, reviewable baseline.
            data = read_sources(root)
            baseline = json.loads((root / 'data/opening_data.json').read_text())
            if baseline['sources'] != data['sources']:
                data['warnings'].append('Client files changed since the bundled data file was generated; this fetch uses the current workbooks.')
            if baseline['sources']['Tiger Bank Details.docx'] != data['sources']['Tiger Bank Details.docx'] and self.do_banks:
                raise ValueError('Bank DOCX changed: re-review its images and update the transcribed account details before import.')
            return data
        except (ValueError, KeyError, OSError) as exc:
            raise UserError(_('Cannot read the client data: %s') % exc) from exc

    def _mapping(self, kind, key, identity=None):
        Item = self.env['tigerss.opening.import.item']
        domain = [('company_id', '=', self.company_id.id), ('kind', '=', kind), ('batch_id.state', '=', 'done')]
        found = Item.search(domain + [('source_key', '=', key)], order='id', limit=1)
        if not found and identity:
            found = Item.search(domain + [('identity', '=', identity)], order='id', limit=1)
        return found

    def _resolve(self, kind, row):
        model = 'product.template' if kind == 'product' else 'res.partner'
        item = self._mapping(kind, row['key'], row.get('identity'))
        if item:
            hit = self.env[model].with_context(active_test=False).browse(item.res_id).exists()
            if not hit:
                raise UserError(_('Previously imported %s was deleted; review import history.') % row['name'])
            return hit
        # A product name change can retain its source batch identifiers.
        domain = [('name', '=', row['name'])]
        if kind != 'product':
            domain += [('parent_id', '=', False), ('company_id', 'in', [False, self.company_id.id])]
        else:
            domain += [('company_id', 'in', [False, self.company_id.id])]
        hits = self.env[model].search(domain, limit=2)
        if len(hits) > 1:
            raise UserError(_('Multiple existing records match %s; resolve this before importing.') % row['name'])
        return hits

    def _record(self, batch, kind, row, record, created=False):
        return self.env['tigerss.opening.import.item'].sudo().create({
            'batch_id': batch.id, 'kind': kind, 'source_key': row['key'], 'source_name': row['name'],
            'identity': row.get('identity'), 'model_name': record._name, 'res_id': record.id,
            'created': created, 'source_data': row})

    def _phone_key(self, number):
        digits = re.sub(r'\D', '', number or '')
        if digits.startswith('00880'):
            digits = digits[4:]
        elif digits.startswith('880'):
            digits = digits[3:]
        return '0' + digits if len(digits) == 10 and digits.startswith('1') else digits

    def _used_phones(self):
        return {self._phone_key(n) for n in self.env['res.partner'].with_context(active_test=False).search([]).mapped('phone') if n}

    def _fake_mobile(self, used):
        while True:
            phone = '01%s%08d' % (secrets.choice('3456789'), secrets.randbelow(100000000))
            if phone not in used:
                used.add(phone)
                return phone

    def _preflight(self):
        problems = []
        if self.do_inventory and self.warehouse_id.company_id != self.company_id:
            problems.append('Choose a warehouse in the selected company.')
        if (self.do_opening_balances or self.do_inventory or self.do_banks) and self.company_id.currency_id.name != 'BDT':
            problems.append('The workbook values are BDT; use a BDT company.')
        if self.do_opening_balances:
            partner = self.company_id.partner_id
            if not partner.property_account_payable_id:
                problems.append('Configure the company chart of accounts before importing payables.')
        if self.do_inventory and not self.env.ref('uom.product_uom_kgm', raise_if_not_found=False):
            problems.append('The kg unit is missing.')
        return problems

    def action_reset(self):
        self._check_manager()
        self.preview_line_ids.unlink()
        self.write({'state': 'draft', 'source_snapshot': False, 'snapshot_hash': False,
                    'selection_hash': False, 'log': False, 'accept_source_warnings': False, 'batch_id': False})
        return self._reload()

    def action_preview(self):
        return self.action_fetch()

    def action_fetch(self):
        self._check_manager()
        data = self._source()
        used = self._used_phones()
        lines = []
        def add(stage, kind, name, detail, op):
            lines.append({'wizard_id': self.id, 'sequence': len(lines), 'stage': stage,
                          'model_label': kind, 'name': name, 'detail': detail, 'operation': op})
        for warning in data['warnings']:
            add('Source review', 'Source', 'Review workbook', warning, 'warn')
        for problem in self._preflight():
            add('Readiness', 'Configuration', 'Blocked', problem, 'warn')
        for kind, plural, enabled in [('customer', 'customers', self.do_customers), ('vendor', 'vendors', self.do_vendors)]:
            if not enabled:
                continue
            for row in data[plural]:
                hit = self._resolve(kind, row)
                row['phone'] = '' if hit else self._fake_mobile(used)
                add(plural.title(), kind.title(), row['name'],
                    'Existing record preserved (including edited phone/name).' if hit else 'New contact; placeholder phone %s.' % row['phone'], 'skip' if hit else 'create')
        if self.do_inventory:
            for row in data['products']:
                hit = self._resolve('product', row)
                add('Inventory', 'Product', row['name'],
                    'Existing product, category and stock preserved.' if hit else '%s | %.2f kg | %s batches | cost %.4f BDT/kg' % (
                        ' / '.join(row['categories']), row['quantity'], len(row['batches']), row['cost']), 'skip' if hit else 'create')
        if self.do_banks:
            for bank in data['banks']:
                hit = self._find_bank(bank['number'])
                add('Banks', 'Bank Account', bank['name'], '%s; holder %s.' % (bank['number'], bank['holder']),
                    'update' if self._bank_was_undone(hit) else 'skip' if hit else 'create')
                key = bank['number'].replace(' ', '')
                item = self._mapping('bank_balance', key)
                add('Banks', 'Bank Balance', bank['name'],
                    'Existing opening balance preserved; workbook now %.2f BDT.' % bank['balance'] if item
                    else '%.2f BDT into %s; opening date %s.' % (bank['balance'], self._BANK_ACCOUNTS[bank['number']][0], self.opening_date),
                    'skip' if item else 'create')
        if self.do_opening_balances:
            for kind, plural, enabled in [('receivable', 'customers', self.do_customers), ('payable', 'vendors', self.do_vendors)]:
                if not enabled:
                    continue
                for row in data[plural]:
                    if not row['balance']:
                        continue
                    item = self._mapping(kind, row['key'])
                    add('Opening AR/AP', kind.title(), row['name'],
                        'Existing opening balance preserved; workbook now %.2f BDT.' % row['balance'] if item else '%.2f BDT; opening date %s.' % (row['balance'], self.opening_date), 'skip' if item else 'create')
        self.preview_line_ids.unlink()
        self.env['tigerss.opening.import.preview.line'].create(lines)
        self.write({'source_snapshot': data, 'snapshot_hash': digest(data), 'selection_hash': self._options_hash(),
                    'state': 'previewed', 'accept_source_warnings': False,
                    'log': json.dumps(data['totals'], indent=2) + '\n\n' + '\n'.join(data['warnings'])})
        return self._reload()

    def _find_bank(self, number):
        return self.env['res.partner.bank'].with_context(active_test=False).search([
            ('partner_id', '=', self.company_id.partner_id.id),
            ('sanitized_acc_number', '=', number.replace(' ', ''))], limit=1)

    def _bank_was_undone(self, record):
        return record and not record.active and bool(self.env['tigerss.opening.import.item'].search_count([
            ('company_id', '=', self.company_id.id), ('kind', '=', 'bank'), ('res_id', '=', record.id),
            ('created', '=', True), ('batch_id.state', '=', 'undone')]))

    # Fixed Chart of Accounts codes for the opening-balance entries.
    # 100201 (Receivable) was the one code explicitly specified for this import,
    # and matches the real l10n_bd chart template's own "Account Receivable"
    # (asset_receivable) exactly - confirmed by loading it and inspecting the
    # actual codes rather than guessing. That same inspection showed 100101-100109
    # are ALL already used by l10n_bd's standard Bank/Cash block (Liquidity
    # Transfer, Bank Suspense, a single generic "Bank" at 100105, etc.) - so the
    # three named bank accounts below use 100110-100112, the next free codes in
    # that same Bank/Cash block, immediately before 100201 (Receivable).
    _AR_ACCOUNT = ('100201', 'Accounts Receivable', 'asset_receivable')
    _EQUITY_ACCOUNT = ('999901', 'Tiger SS Opening Balance Equity', 'equity')
    _BANK_ACCOUNTS = {
        '1012006620658': ('100110', 'National Bank'),
        '4009 11100012256': ('100111', 'Shahjalal Islami Bank'),
        '0252112000000816': ('100112', 'UCB Bank'),
    }

    def _get_or_create_account(self, code, name, account_type):
        Account = self.env['account.account']
        account = Account.search([('code', '=', code), ('company_ids', 'in', self.company_id.ids)], limit=1)
        if account and account.account_type != account_type:
            raise UserError(_('Account %s already exists as %s, not %s; resolve this before importing.')
                             % (code, account.account_type, account_type))
        if not account:
            account = Account.create({'name': name, 'code': code, 'account_type': account_type,
                                       'company_ids': [(6, 0, self.company_id.ids)]})
        return account

    def _bank_account(self, number):
        code, label = self._BANK_ACCOUNTS[number]
        return self._get_or_create_account(code, label, 'asset_cash')

    def _category(self, names):
        parent = self.env['product.category']
        for name in names:
            parent = self.env['product.category'].search([('name', '=', name), ('parent_id', '=', parent.id or False)], limit=1) or self.env['product.category'].create({'name': name, 'parent_id': parent.id or False})
        return parent

    def _opening_entry(self, batch, kind, rows):
        fresh = [(row, partner) for row, partner in rows if row['balance'] and not self._mapping(kind, row['key'])]
        if not fresh:
            return
        # Old releases posted a combined AR/AP/bank move without per-row mappings.
        legacy = self.env['account.move'].search([('company_id', '=', self.company_id.id), ('ref', '=', 'Tiger SS - Opening Balances'), ('state', '!=', 'cancel')], limit=1)
        if legacy:
            raise UserError(_('An opening entry from the old importer exists. Review/reverse it before importing new AR/AP; automatic overwrite is disabled.'))
        Journal = self.env['account.journal']
        journal = Journal.search([('company_id', '=', self.company_id.id), ('type', '=', 'general')], limit=1) or Journal.create({'name': 'Opening Balances', 'code': 'OPEN', 'type': 'general', 'company_id': self.company_id.id})
        equity = self._get_or_create_account(*self._EQUITY_ACCOUNT)
        # All customer receivables share one fixed control account (100201) per
        # explicit instruction, rather than each partner's own property account.
        # Vendor payables still use each partner's own property_account_payable_id
        # since no fixed payable code was specified.
        shared_ar = self._get_or_create_account(*self._AR_ACCOUNT) if kind == 'receivable' else None
        entries = []
        for row, partner in fresh:
            if row['currency'] != 'BDT':
                raise UserError(_('Non-BDT vendor opening balance requires review: %s') % row['name'])
            amount = self.company_id.currency_id.round(row['balance']) * (1 if kind == 'receivable' else -1)
            account = shared_ar if kind == 'receivable' else partner.property_account_payable_id
            if not account:
                raise UserError(_('Missing account for %s') % row['name'])
            entries.append({'name': 'Opening %s - %s' % (kind, row['name']), 'partner_id': partner.id,
                            'account_id': account.id, 'debit': max(amount, 0), 'credit': max(-amount, 0), 'date_maturity': self.opening_date})
        net = sum(line['debit']-line['credit'] for line in entries)
        entries.append({'name': 'Opening balance offset', 'account_id': equity.id, 'debit': max(-net, 0), 'credit': max(net, 0)})
        move = self.env['account.move'].create({'company_id': self.company_id.id, 'journal_id': journal.id,
            'date': self.opening_date, 'ref': '%s - %s' % (batch.name, kind), 'move_type': 'entry',
            'line_ids': [(0, 0, vals) for vals in entries]})
        move.action_post()
        batch.move_ids = [(4, move.id)]
        for row, partner in fresh:
            self._record(batch, kind, row, move)

    def _bank_balance_entry(self, batch, banks):
        fresh = [row for row in banks if row['balance'] and not self._mapping('bank_balance', row['key'])]
        if not fresh:
            return
        Journal = self.env['account.journal']
        journal = Journal.search([('company_id', '=', self.company_id.id), ('type', '=', 'general')], limit=1) \
            or Journal.create({'name': 'Opening Balances', 'code': 'OPEN', 'type': 'general', 'company_id': self.company_id.id})
        equity = self._get_or_create_account(*self._EQUITY_ACCOUNT)
        entries = []
        for row in fresh:
            amount = self.company_id.currency_id.round(row['balance'])
            account = self._bank_account(row['number'])
            entries.append({'name': 'Opening balance - %s' % row['name'], 'account_id': account.id,
                            'debit': max(amount, 0), 'credit': max(-amount, 0)})
        net = sum(line['debit'] - line['credit'] for line in entries)
        entries.append({'name': 'Opening balance offset', 'account_id': equity.id, 'debit': max(-net, 0), 'credit': max(net, 0)})
        move = self.env['account.move'].create({'company_id': self.company_id.id, 'journal_id': journal.id,
            'date': self.opening_date, 'ref': '%s - bank_balance' % batch.name, 'move_type': 'entry',
            'line_ids': [(0, 0, vals) for vals in entries]})
        move.action_post()
        batch.move_ids = [(4, move.id)]
        for row in fresh:
            self._record(batch, 'bank_balance', row, move)

    def action_import(self):
        self._check_manager()
        self.env.cr.execute('SELECT pg_advisory_xact_lock(%s, %s)', [190906, self.company_id.id])
        if self.state != 'previewed' or not self.source_snapshot:
            raise UserError(_('Fetch and review the data first.'))
        if self.selection_hash != self._options_hash() or digest(self.source_snapshot) != self.snapshot_hash:
            raise UserError(_('Options or fetched data changed; fetch again.'))
        current = self._source()
        if current['sources'] != self.source_snapshot['sources']:
            raise UserError(_('Source files changed after fetching. Fetch again before importing.'))
        blockers = self._preflight()
        if blockers:
            raise UserError('\n'.join(blockers))
        if self.source_snapshot['warnings'] and not self.accept_source_warnings:
            raise UserError(_('Review the source warnings and tick the acknowledgement before importing.'))
        with self.env.cr.savepoint():
            batch = self.env['tigerss.opening.import.batch'].sudo().create({'name': 'Tiger SS %s' % fields.Datetime.now(),
                'company_id': self.company_id.id, 'source_hash': self.snapshot_hash})
            data = self.source_snapshot
            used = self._used_phones()
            counts = {'customers': 0, 'vendors': 0, 'products': 0, 'lots': 0, 'banks': 0, 'skipped': 0}
            for kind, plural, enabled, balance_kind in [('customer', 'customers', self.do_customers, 'receivable'), ('vendor', 'vendors', self.do_vendors, 'payable')]:
                if not enabled:
                    continue
                balances = []
                for row in data[plural]:
                    partner = self._resolve(kind, row)
                    created = not partner
                    if created:
                        phone = row['phone']
                        if self._phone_key(phone) in used:
                            raise UserError(_('A preview phone number is now used; fetch again.'))
                        used.add(phone)
                        partner = self.env['res.partner'].create({
                            'name': row['name'], 'phone': phone, 'street': row['street'], 'city': row['city'],
                            'email': row['email'], 'vat': row['vat'], 'company_type': 'company',
                            'country_id': self.env.ref('base.bd').id,
                            'customer_rank': 1 if kind == 'customer' else 0, 'supplier_rank': 1 if kind == 'vendor' else 0})
                        counts[plural] += 1
                        if row['contact']:
                            contact = self.env['res.partner'].create({'name': row['contact'], 'parent_id': partner.id,
                                'phone': self._fake_mobile(used), 'type': 'contact'})
                            self._record(batch, 'contact', dict(row, key=kind+row['key']+'-contact', name=row['contact']), contact, True)
                    else:
                        counts['skipped'] += 1
                    self._record(batch, kind, row, partner, created)
                    balances.append((row, partner))
                if self.do_opening_balances:
                    self._opening_entry(batch, balance_kind, balances)
            if self.do_inventory:
                locations = {}
                for name in ('Store', 'Field'):
                    locations[name] = self.env['stock.location'].search([('name', '=', name), ('location_id', '=', self.warehouse_id.lot_stock_id.id)], limit=1) or self.env['stock.location'].create({'name': name, 'location_id': self.warehouse_id.lot_stock_id.id, 'usage': 'internal', 'company_id': self.company_id.id})
                uom = self.env.ref('uom.product_uom_kgm')
                for row in data['products']:
                    product = self._resolve('product', row)
                    if product:
                        self._record(batch, 'product', row, product)
                        counts['skipped'] += 1
                        continue
                    product = self.env['product.template'].create({'name': row['name'], 'categ_id': self._category(row['categories']).id,
                        'uom_id': uom.id, 'type': 'consu', 'is_storable': True, 'tracking': 'lot',
                        'list_price': row['price'], 'standard_price': row['cost']})
                    self._record(batch, 'product', row, product, True)
                    counts['products'] += 1
                    quants = self.env['stock.quant']
                    for index, lot_data in enumerate(row['batches'], 1):
                        lot = self.env['stock.lot'].create({'name': '%s / %s / %s' % (lot_data['lc'], lot_data['location'], index),
                            'product_id': product.product_variant_id.id, 'company_id': self.company_id.id})
                        quants |= self.env['stock.quant'].with_context(inventory_mode=True).create({
                            'product_id': product.product_variant_id.id, 'lot_id': lot.id,
                            'location_id': locations[lot_data['location']].id, 'inventory_quantity': lot_data['quantity']})
                        counts['lots'] += 1
                    expected_quantities = {q.id: q.inventory_quantity for q in quants}
                    quants.action_apply_inventory()
                    if any(abs(expected_quantities[q.id] - q.quantity) > .01 for q in quants):
                        raise UserError(_('Inventory adjustment did not apply for %s') % row['name'])
                    stock_moves = self.env['stock.move'].search([('product_id', '=', product.product_variant_id.id)])
                    batch.stock_move_ids = [(4, m.id) for m in stock_moves]
            if self.do_banks:
                for bank in data['banks']:
                    row = dict(bank, key=bank['number'].replace(' ', ''), name=bank['name'])
                    record = self._find_bank(row['key'])
                    restored = self._bank_was_undone(record)
                    created = not record or restored
                    if restored:
                        record.action_unarchive()
                        counts['banks'] += 1
                    elif not record:
                        definition = self.env['res.bank'].search([('name', '=', bank['name'])], limit=1) or self.env['res.bank'].create({'name': bank['name']})
                        record = self.env['res.partner.bank'].create({'acc_number': bank['number'], 'acc_holder_name': bank['holder'],
                            'bank_id': definition.id, 'partner_id': self.company_id.partner_id.id})
                        counts['banks'] += 1
                    self._record(batch, 'bank', row, record, created)
                bank_rows = [dict(bank, key=bank['number'].replace(' ', ''), name=bank['name']) for bank in data['banks']]
                self._bank_balance_entry(batch, bank_rows)
            self.env.flush_all()
            for item in batch.item_ids.filtered('created'):
                item.write_stamp = str(self.env[item.model_name].browse(item.res_id).write_date)
                item.record_fingerprint = item._current_fingerprint()
            batch.log = json.dumps(counts, indent=2) + '\nAR/AP/bank entries: %s.' % len(batch.move_ids)
            self.write({'batch_id': batch.id, 'undo_batch_id': batch.id, 'state': 'done', 'log': batch.log})
        return self._reload()

    def action_undo(self):
        self._check_manager()
        if not self.undo_batch_id:
            raise UserError(_('Select a tracked import to undo. Older untracked imports require manual review.'))
        self.undo_batch_id.action_undo()
        self.action_reset()
        self.log = self.undo_batch_id.log
        return self._reload()

    def _reload(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'view_mode': 'form', 'res_id': self.id, 'target': 'new'}


class TigerssOpeningImportPreviewLine(models.TransientModel):
    _name = 'tigerss.opening.import.preview.line'
    _description = 'Tiger SS Import Preview'
    _order = 'sequence, id'
    wizard_id = fields.Many2one('tigerss.opening.import.wizard', required=True, ondelete='cascade')
    sequence = fields.Integer()
    stage = fields.Char(readonly=True)
    model_label = fields.Char('Record Type', readonly=True)
    name = fields.Char('Record', readonly=True)
    detail = fields.Char('Details', readonly=True)
    operation = fields.Selection([('create', 'Create'), ('update', 'Update'), ('skip', 'Unchanged'), ('warn', 'Review')], readonly=True)

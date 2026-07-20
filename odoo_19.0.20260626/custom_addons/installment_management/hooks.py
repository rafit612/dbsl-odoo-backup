# -*- coding: utf-8 -*-

from odoo import api, SUPERUSER_ID
import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """
    Post-initialization hook to setup accounting journals if they don't exist.
    This ensures the module works out-of-the-box even if accounting is not configured.
    """
    _logger.info("Running post_init_hook for installment_management module...")
    _run_setup(env)


def _run_setup(env):
    """
    Common setup function called by post_init_hook and the versioned
    migration scripts (Odoo has no manifest-level upgrade hook).

    Per-company setup runs for every active company so multi-company deployments
    get receivables/payables, journals, payment methods, product accounts and
    commission accounts initialised. Global one-shot data fixes run once.
    """
    try:
        for company in env['res.company'].search([]):
            company_env = env(context=dict(env.context, allowed_company_ids=[company.id]))
            try:
                _setup_receivable_payable_accounts(company_env)
                _setup_accounting_journals(company_env)
                _setup_payment_methods(company_env)
                _setup_product_accounts(company_env)
                _setup_commission_expense_account(company_env)
                _setup_commission_retention_income_account(company_env)
                _setup_balance_adjustment_accounting(company_env)
                _setup_investor_royalty_payable(company_env)
                _setup_investment_accounting_defaults(company_env)
            except Exception as e:
                _logger.error(f"Per-company setup failed for {company.name}: {e}")
        _sync_existing_withdrawals(env)
        # Phase 9: Data migration helpers
        _link_schedules_to_payment_terms(env)
        _link_receipts_to_payments(env)
        _fix_dashboard_statistics(env)
        _ensure_payment_sync_cron(env)
        # Land UoM setup (runs only if uom module is installed)
        _setup_land_uom(env)
        # Make the Installment Dashboard the landing page for Installment users
        # by default (controlled by the "Open Dashboard on Login" setting).
        try:
            if env['ir.config_parameter'].sudo().get_param(
                    'installment_management.dashboard_on_login', 'True') == 'True':
                env['res.config.settings']._apply_installment_home_action(True)
        except Exception as e:
            _logger.warning(f"Could not set dashboard home action: {e}")
        _logger.info("Setup completed successfully!")
    except Exception as e:
        _logger.error(f"Error during setup: {e}")


def _setup_land_uom(env):
    """Create land/RE UoM units using Odoo 19 hierarchical structure (no uom.category)."""
    if 'uom.uom' not in env.registry:
        _logger.warning("uom module not installed — skipping land UoM setup.")
        return

    Uom = env['uom.uom'].sudo()

    def _get_or_create(name, relative_uom=None, relative_factor=1.0):
        existing = Uom.search([('name', '=', name)], limit=1)
        if existing:
            return existing
        vals = {'name': name, 'relative_factor': relative_factor}
        if relative_uom:
            vals['relative_uom_id'] = relative_uom.id
        return Uom.create(vals)

    # ── Real Estate Area tree (root: Sq Ft) ──────────────────────
    sqft = _get_or_create('Sq Ft')
    _get_or_create('Sq Inch',  sqft,  1 / 144)
    _get_or_create('Sq Meter', sqft,  10.7639)
    _get_or_create('Katha',    sqft,  720.0)
    _get_or_create('Decimal',  sqft,  435.6)
    _get_or_create('Bigha',    sqft,  14400.0)
    _get_or_create('Acre',     sqft,  43560.0)

    # ── Real Estate Length tree (root: Feet) ──────────────────────
    feet = _get_or_create('Feet')
    _get_or_create('Inch',  feet,  1 / 12)
    _get_or_create('Cm',    feet,  1 / 30.48)
    _get_or_create('Meter', feet,  3.28084)
    _get_or_create('Km',    feet,  3280.84)

    _logger.info("Land/RE UoM units created/verified.")


def _ensure_payment_sync_cron(env):
    """Keep the backup payment-sync cron aligned with the default setting.

    The XML record is noupdate=1, so existing databases will not pick up
    changes to its active flag on module upgrade unless we nudge it here.
    """
    cron = env.ref('installment_management.ir_cron_sync_payment_status', raise_if_not_found=False)
    if not cron:
        return
    ICP = env['ir.config_parameter'].sudo()
    enabled = ICP.get_param('installment_management.enable_payment_sync_cron', 'True') == 'True'
    cron.sudo().active = enabled


def _setup_receivable_payable_accounts(env):
    """
    Create receivable and payable accounts if they don't exist.
    These are CRITICAL for invoice creation - payment_term lines require receivable/payable accounts.
    """
    _logger.info("Checking receivable and payable accounts...")

    Account = env['account.account']
    company = env.company

    # Check if receivable account exists
    receivable_account = Account.search([
        ('account_type', '=', 'asset_receivable'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
    ], limit=1)

    # Check if payable account exists
    payable_account = Account.search([
        ('account_type', '=', 'liability_payable'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
    ], limit=1)

    accounts_to_create = []

    if not receivable_account:
        _logger.info("Creating Accounts Receivable account...")
        accounts_to_create.append({
            'name': 'Account Receivable',
            'code': '1100',
            'account_type': 'asset_receivable',
            'reconcile': True,
            'company_ids': [(4, company.id)],
        })
    else:
        _logger.info(f"Receivable account exists: {receivable_account.display_name}")

    if not payable_account:
        _logger.info("Creating Accounts Payable account...")
        accounts_to_create.append({
            'name': 'Account Payable',
            'code': '2100',
            'account_type': 'liability_payable',
            'reconcile': True,
            'company_ids': [(4, company.id)],
        })
    else:
        _logger.info(f"Payable account exists: {payable_account.display_name}")

    # Create accounts if needed
    if accounts_to_create:
        created_accounts = Account.create(accounts_to_create)
        _logger.info(f"Created {len(created_accounts)} receivable/payable accounts")

        # Refresh references
        if not receivable_account:
            receivable_account = created_accounts.filtered(lambda a: a.account_type == 'asset_receivable')
        if not payable_account:
            payable_account = created_accounts.filtered(lambda a: a.account_type == 'liability_payable')

    # Keep setup conservative: do not rewrite every partner in the database.
    # Partner accounting properties should be controlled by the accounting
    # configuration/chart setup, not silently assigned by this feature module.
    if receivable_account and payable_account:
        _logger.info("Setting default receivable/payable accounts on company partner only...")
        _set_partner_default_accounts(env, receivable_account, payable_account)
    else:
        _logger.warning("Could not create receivable/payable accounts!")


def _set_partner_default_accounts(env, receivable_account, payable_account):
    """
    Set default receivable and payable accounts for the company partner only.
    In Odoo 19, these are stored as JSONB properties directly in res.partner table.
    """
    company = env.company

    company_partner = company.partner_id
    if company_partner:
        vals = {}
        if not company_partner.property_account_receivable_id:
            vals['property_account_receivable_id'] = receivable_account.id
        if not company_partner.property_account_payable_id:
            vals['property_account_payable_id'] = payable_account.id

        if vals:
            company_partner.write(vals)
            _logger.info(f"✓ Set default accounts on company partner: {company_partner.name}")
        else:
            _logger.info("Company partner already has receivable/payable accounts configured")


def _setup_accounting_journals(env):
    """Create necessary accounting journals if they don't exist"""
    Journal = env['account.journal']
    Account = env['account.account']

    # Get the main company
    company = env.company

    _logger.info(f"Checking accounting journals for company: {company.name}")

    # Note: do NOT bail out early when a sale journal already exists. We still
    # need to create any missing utility journals (Cash, Bank, MFS) and the
    # supporting accounts they reference.

    # Create basic accounts if they don't exist
    accounts_to_create = []

    # Check for cash account
    cash_account = Account.search([
        ('account_type', '=', 'asset_cash'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
    ], limit=1)

    if not cash_account:
        _logger.info("Creating Cash account...")
        accounts_to_create.append({
            'name': 'Cash',
            'code': '101001',
            'account_type': 'asset_cash',
            'reconcile': False,
            'company_ids': [(4, company.id)],
        })

    # Check for income account
    income_account = Account.search([
        ('account_type', '=', 'income'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
    ], limit=1)

    if not income_account:
        _logger.info("Creating Income account...")
        accounts_to_create.append({
            'name': 'Product Sales',
            'code': '400001',
            'account_type': 'income',
            'reconcile': False,
            'company_ids': [(4, company.id)],
        })

    # Check for expense account
    expense_account = Account.search([
        ('account_type', '=', 'expense'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
    ], limit=1)

    if not expense_account:
        _logger.info("Creating Expense account...")
        accounts_to_create.append({
            'name': 'Cost of Goods Sold',
            'code': '600001',
            'account_type': 'expense',
            'reconcile': False,
            'company_ids': [(4, company.id)],
        })

    # Create accounts
    if accounts_to_create:
        created_accounts = Account.create(accounts_to_create)
        _logger.info(f"Created {len(created_accounts)} accounts")

        # Refresh account references
        if not cash_account:
            cash_account = created_accounts.filtered(lambda a: a.account_type == 'asset_cash')
        if not income_account:
            income_account = created_accounts.filtered(lambda a: a.account_type == 'income')
        if not expense_account:
            expense_account = created_accounts.filtered(lambda a: a.account_type == 'expense')

    # Create journals
    journals_to_create = []

    # Customer Invoices (Sale)
    if not Journal.search([('code', '=', 'INV'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'Customer Invoices',
            'code': 'INV',
            'type': 'sale',
            'company_id': company.id,
            'default_account_id': income_account.id if income_account else False,
        })

    # Vendor Bills (Purchase)
    if not Journal.search([('code', '=', 'BILL'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'Vendor Bills',
            'code': 'BILL',
            'type': 'purchase',
            'company_id': company.id,
            'default_account_id': expense_account.id if expense_account else False,
        })

    # Cash Journal
    if not Journal.search([('code', '=', 'CASH'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'Cash',
            'code': 'CASH',
            'type': 'cash',
            'company_id': company.id,
            'default_account_id': cash_account.id if cash_account else False,
        })

    # Bank Journal
    if not Journal.search([('code', '=', 'BANK'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'Bank',
            'code': 'BANK',
            'type': 'bank',
            'company_id': company.id,
            'default_account_id': cash_account.id if cash_account else False,
        })

    # Mobile Financial Services (MFS) Journals - Bangladesh specific
    # bKash - Most popular MFS in Bangladesh
    if not Journal.search([('code', '=', 'BKASH'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'bKash',
            'code': 'BKASH',  # 5 chars max
            'type': 'cash',  # MFS treated as cash for faster transactions
            'company_id': company.id,
            'default_account_id': cash_account.id if cash_account else False,
        })
        _logger.info("Adding bKash MFS journal")

    # Nagad - Government-backed MFS
    if not Journal.search([('code', '=', 'NAGAD'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'Nagad',
            'code': 'NAGAD',  # 5 chars max
            'type': 'cash',
            'company_id': company.id,
            'default_account_id': cash_account.id if cash_account else False,
        })
        _logger.info("Adding Nagad MFS journal")

    # Rocket - Dutch-Bangla Bank MFS
    if not Journal.search([('code', '=', 'ROCKT'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'Rocket',
            'code': 'ROCKT',  # 5 chars max (shortened from ROCKET)
            'type': 'cash',
            'company_id': company.id,
            'default_account_id': cash_account.id if cash_account else False,
        })
        _logger.info("Adding Rocket MFS journal")

    # Upay - UCB Fintech MFS
    if not Journal.search([('code', '=', 'UPAY'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'Upay',
            'code': 'UPAY',  # 4 chars, fits within 5 chars limit
            'type': 'cash',
            'company_id': company.id,
            'default_account_id': cash_account.id if cash_account else False,
        })
        _logger.info("Adding Upay MFS journal")

    if journals_to_create:
        created_journals = Journal.create(journals_to_create)
        _logger.info(f"Created {len(created_journals)} journals:")
        for journal in created_journals:
            _logger.info(f"  - {journal.name} ({journal.code}) - Type: {journal.type}")
    else:
        _logger.info("All journals already exist")

    # Final verification
    final_sale_journal = Journal.search([('type', '=', 'sale'), ('company_id', '=', company.id)], limit=1)
    if final_sale_journal:
        _logger.info(f"✓ Sale journal verified: {final_sale_journal.name}")
    else:
        _logger.warning("✗ Sale journal still not found after creation attempt!")


def _setup_payment_methods(env):
    """Create payment methods and link them to journals"""
    _logger.info("Setting up payment methods and journal payment method lines...")

    PaymentMethod = env['account.payment.method']
    Journal = env['account.journal']
    company = env.company

    # First, ensure standard Odoo payment methods exist (manual is the basic one)
    manual_inbound = PaymentMethod.search([
        ('code', '=', 'manual'),
        ('payment_type', '=', 'inbound')
    ], limit=1)

    if not manual_inbound:
        _logger.info("Creating standard 'manual' payment method...")
        manual_inbound = PaymentMethod.create({
            'name': 'Manual',
            'code': 'manual',
            'payment_type': 'inbound',
        })

    # Now link payment methods to journals
    # Get all cash and bank journals
    journals_to_setup = [
        ('CASH', 'Manual'),
        ('BANK', 'Manual'),
        ('BKASH', 'Manual'),
        ('NAGAD', 'Manual'),
        ('ROCKT', 'Manual'),
        ('UPAY', 'Manual'),
    ]

    payment_method_lines_created = 0

    for journal_code, method_name in journals_to_setup:
        journal = Journal.search([
            ('code', '=', journal_code),
            ('company_id', '=', company.id)
        ], limit=1)

        if journal:
            # Check if this journal already has the manual inbound payment method line
            existing_line = env['account.payment.method.line'].search([
                ('journal_id', '=', journal.id),
                ('payment_method_id', '=', manual_inbound.id)
            ], limit=1)

            if not existing_line:
                try:
                    env['account.payment.method.line'].create({
                        'name': f'{method_name} - {journal.name}',
                        'payment_method_id': manual_inbound.id,
                        'journal_id': journal.id,
                    })
                    payment_method_lines_created += 1
                    _logger.info(f"  ✓ Linked payment method to journal: {journal.name}")
                except Exception as e:
                    _logger.warning(f"  ✗ Could not link payment method to {journal.name}: {e}")
            else:
                _logger.info(f"  ✓ Payment method already linked to: {journal.name}")
        else:
            _logger.warning(f"  ✗ Journal {journal_code} not found")

    if payment_method_lines_created > 0:
        _logger.info(f"✓ Created {payment_method_lines_created} payment method lines")

    _logger.info("Payment methods setup complete")


def _setup_product_accounts(env):
    """Set default income/expense accounts on product categories.

    Odoo 19 removed `ir.property._set_multi` / `_set_default`. Income/expense
    accounts on product categories are now company-dependent fields written
    directly on the record via `with_company(...)` context.
    """
    _logger.info("Setting up default accounts on product categories...")
    ICP = env['ir.config_parameter'].sudo()
    if ICP.get_param('installment_management.auto_configure_product_accounts', 'False') != 'True':
        _logger.info("Automatic product category account setup is disabled; skipping.")
        return

    Account = env['account.account']
    ProductCategory = env['product.category']
    company = env.company

    income_account = Account.search([
        ('account_type', '=', 'income'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
    ], limit=1)

    expense_account = Account.search([
        ('account_type', '=', 'expense'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
    ], limit=1)

    if not income_account or not expense_account:
        _logger.warning("Income or expense account not found. Skipping product category setup.")
        return

    _logger.info(f"Income account: {income_account.display_name}")
    _logger.info(f"Expense account: {expense_account.display_name}")

    categories = ProductCategory.with_company(company).search([])
    if not categories:
        _logger.info("No product categories found.")
        return

    fields_to_set = ('property_account_income_categ_id', 'property_account_expense_categ_id')
    available = {f for f in fields_to_set if f in ProductCategory._fields}
    if not available:
        _logger.info("Product category accounting fields not available (account module not extended); skipping.")
        return

    updated = 0
    for category in categories:
        cat = category.with_company(company)
        vals = {}
        if 'property_account_income_categ_id' in available and not cat.property_account_income_categ_id:
            vals['property_account_income_categ_id'] = income_account.id
        if 'property_account_expense_categ_id' in available and not cat.property_account_expense_categ_id:
            vals['property_account_expense_categ_id'] = expense_account.id
        if vals:
            cat.write(vals)
            updated += 1

    _logger.info(f"✓ Product category account setup complete — {updated} categor(ies) updated for {company.name}")


def _setup_commission_expense_account(env):
    """
    Create a dedicated Commission Expense account for commission withdrawals.
    This ensures commission payments are properly tracked separately from other expenses.

    TWO SETUP OPTIONS:

    Option 1: SEPARATE ACCOUNTS PER COMPANY (Default - for multiple legal entities)
    - Each company gets its own Commission Expense account
    - Proper for companies with separate financial reporting
    - Example: Company A (NY) and Company B (CA) have separate legal entities

    Option 2: SHARED ACCOUNT FOR ALL COMPANIES (for branches of same entity)
    - One Commission Expense account shared across all companies/branches
    - Proper for multiple branches of the same legal entity
    - To enable: Set CREATE_SHARED_COMMISSION_ACCOUNT = True below

    The account search logic supports both:
    - Finds shared accounts (company_ids empty) OR
    - Finds company-specific accounts (company_ids contains current company)
    """
    _logger.info("Setting up Commission Expense account...")

    # CONFIGURATION: Set to True to create ONE shared account for all companies
    # Set to False (default) to create separate accounts per company
    CREATE_SHARED_COMMISSION_ACCOUNT = False

    Account = env['account.account']
    company = env.company

    # Check if commission expense account already exists (shared or company-specific)
    commission_account = Account.search([
        ('account_type', '=', 'expense'),
        ('code', 'ilike', 'commission'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
    ], limit=1)

    if commission_account:
        if not commission_account.company_ids:
            _logger.info(f"✓ Shared commission account exists (available to all companies): {commission_account.display_name}")
        else:
            _logger.info(f"✓ Commission account exists for company '{company.name}': {commission_account.display_name}")
        return

    # Find a suitable account code (62xxx range for administrative expenses)
    # Try to find the next available code in the 62000 series
    base_code = 62010
    while True:
        code_exists = Account.search([
            ('code', '=', str(base_code)),
            '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])
        ], limit=1)
        if not code_exists:
            break
        base_code += 10
        if base_code > 62999:  # Safety limit
            base_code = 62010  # Fallback to original
            break

    # Create the commission expense account
    if CREATE_SHARED_COMMISSION_ACCOUNT:
        _logger.info(f"Creating SHARED Commission Expense account (available to all companies) with code {base_code}...")
        # In Odoo 19, company_ids is required, so add ALL companies for shared account
        all_companies = env['res.company'].search([])
        company_ids_value = [(6, 0, all_companies.ids)]  # Link to all companies
        note_text = 'Shared expense account for employee commission withdrawals across all companies/branches. ' \
                   'Automatically created by Installment Management module.'
    else:
        _logger.info(f"Creating Commission Expense account for company '{company.name}' with code {base_code}...")
        company_ids_value = [(6, 0, [company.id])]  # Assign to specific company only
        note_text = f'Expense account for employee commission withdrawals (Company: {company.name}). ' \
                   'Automatically created by Installment Management module.'

    try:
        commission_account = Account.create({
            'name': 'Commission Expense',
            'code': str(base_code),
            'account_type': 'expense',
            'reconcile': False,
            'company_ids': company_ids_value,
            'note': note_text
        })

        if CREATE_SHARED_COMMISSION_ACCOUNT:
            _logger.info(f"✓ Created SHARED Commission Expense account (all companies): {commission_account.display_name} ({commission_account.code})")
        else:
            _logger.info(f"✓ Created Commission Expense account for '{company.name}': {commission_account.display_name} ({commission_account.code})")
    except Exception as e:
        _logger.error(f"✗ Failed to create Commission Expense account: {e}")
        _logger.warning("Commission withdrawals will use the default expense account.")

    # Skip multi-company account creation if we created a shared account
    if CREATE_SHARED_COMMISSION_ACCOUNT:
        _logger.info("✓ Shared account created - skipping individual company accounts")
        _logger.info("✓ Commission Expense account setup complete")
        return

    # Create separate accounts for other companies if there are multiple companies
    all_companies = env['res.company'].search([])
    if len(all_companies) > 1:
        _logger.info(f"Found {len(all_companies)} companies. Creating separate commission accounts for each...")
        for comp in all_companies:
            if comp.id == company.id:
                continue  # Already created for main company

            # Check if this company already has a commission account
            comp_comm_account = Account.search([
                ('account_type', '=', 'expense'),
                ('code', 'ilike', 'commission'),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [comp.id])
            ], limit=1)

            if comp_comm_account:
                _logger.info(f"  ✓ Company '{comp.name}' already has commission account: {comp_comm_account.code}")
                continue

            # Find next available code for this company
            comp_base_code = 62010
            while True:
                code_exists = Account.search([
                    ('code', '=', str(comp_base_code)),
                    '|', ('company_ids', '=', False), ('company_ids', 'in', [comp.id])
                ], limit=1)
                if not code_exists:
                    break
                comp_base_code += 10
                if comp_base_code > 62999:
                    comp_base_code = 62010
                    break

            try:
                comp_comm_account = Account.with_company(comp).create({
                    'name': 'Commission Expense',
                    'code': str(comp_base_code),
                    'account_type': 'expense',
                    'reconcile': False,
                    'company_ids': [(6, 0, [comp.id])],
                    'note': f'Expense account for employee commission withdrawals and payments (Company: {comp.name}).'
                })
                _logger.info(f"  ✓ Created commission account for '{comp.name}': {comp_comm_account.code}")
            except Exception as e:
                _logger.warning(f"  ✗ Could not create commission account for '{comp.name}': {e}")

    _logger.info("✓ Commission Expense account setup complete")


def _setup_commission_retention_income_account(env):
    """Auto-fill the Commission Retention Income account setting.

    This account is credited with the percentage the company retains from
    every commission before payout (see commission.record.deduction_amount).
    Only writes the config parameter when empty/deleted, so a user-selected
    account is never overwritten on later upgrades.
    """
    ICP = env['ir.config_parameter'].sudo()
    Account = env['account.account']
    company = env.company

    key = 'installment_management.commission_retention_income_account_id'
    existing_id = ICP.get_param(key)
    if existing_id:
        try:
            if Account.browse(int(existing_id)).exists():
                _logger.info("Commission Retention Income account already configured; keeping existing value.")
                return
        except (TypeError, ValueError):
            pass

    account = Account.search([
        ('active', '=', True),
        ('account_type', '=', 'income'),
        ('name', 'ilike', 'Commission Retention'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
    ], limit=1)

    if not account:
        base_code = 41010
        while True:
            code_exists = Account.search([
                ('code', '=', str(base_code)),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
            ], limit=1)
            if not code_exists:
                break
            base_code += 10
            if base_code > 41990:
                base_code = 41010
                break
        try:
            account = Account.create({
                'name': 'Commission Retention Income',
                'code': str(base_code),
                'account_type': 'income',
                'reconcile': False,
                'company_ids': [(6, 0, [company.id])],
                'note': f'Income account for the company commission deduction (Company: {company.name}). '
                        'Automatically created by Installment Management module.',
            })
            _logger.info(f"✓ Created Commission Retention Income account: {account.display_name}")
        except Exception as e:
            _logger.warning(f"Could not create Commission Retention Income account: {e}")
            return

    ICP.set_param(key, str(account.id))


def _setup_balance_adjustment_accounting(env):
    """Auto-provision the journal + accounts for employee balance adjustments
    (loans/advances, purchases on the employee's behalf, bonuses, penalties).

    - Balance Adjustment Journal (general/miscellaneous, code EBADJ)
    - Employee Adjustment Expense (expense) — debited for credit adjustments
    - Employee Advances (asset_current) — credited when a loan/purchase claim
      is recovered from commissions
    - Employee Balance Clearing (liability_current) — bridge between a granted
      bonus and the withdrawal that pays it out

    Only fills config parameters that are empty or point at deleted records, so
    user-selected values survive upgrades. Users can change any of them in
    Settings > Installment Management.
    """
    ICP = env['ir.config_parameter'].sudo()
    Journal = env['account.journal']
    Account = env['account.account']
    company = env.company

    def _param_ok(key, model):
        existing = ICP.get_param(key)
        if existing:
            try:
                if model.browse(int(existing)).exists():
                    return True
            except (TypeError, ValueError):
                pass
        return False

    # Journal
    key = 'installment_management.commission_adjustment_journal_id'
    if not _param_ok(key, Journal):
        journal = Journal.search([
            ('type', '=', 'general'), ('code', '=', 'EBADJ'),
            ('company_id', '=', company.id),
        ], limit=1)
        if not journal:
            try:
                journal = Journal.create({
                    'name': 'Employee Balance Adjustments',
                    'code': 'EBADJ',
                    'type': 'general',
                    'company_id': company.id,
                })
                _logger.info(f"✓ Created Employee Balance Adjustments journal for {company.name}")
            except Exception as e:
                _logger.warning(f"Could not create balance adjustment journal: {e}")
                journal = Journal.search([
                    ('type', '=', 'general'), ('company_id', '=', company.id),
                ], limit=1)
        if journal:
            ICP.set_param(key, str(journal.id))

    def _ensure_account(key, name, account_type, base_code, max_code):
        if _param_ok(key, Account):
            return
        account = Account.search([
            ('active', '=', True), ('account_type', '=', account_type),
            ('name', '=', name),
            '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
        ], limit=1)
        if not account:
            code = base_code
            while Account.search([
                ('code', '=', str(code)),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
            ], limit=1) and code <= max_code:
                code += 10
            try:
                account = Account.create({
                    'name': name,
                    'code': str(code),
                    'account_type': account_type,
                    'reconcile': False,
                    'company_ids': [(6, 0, [company.id])],
                    'note': f'{name} for employee commission balance adjustments '
                            f'(Company: {company.name}). Auto-created by Installment Management.',
                })
                _logger.info(f"✓ Created account {account.display_name}")
            except Exception as e:
                _logger.warning(f"Could not create account {name}: {e}")
                return
        ICP.set_param(key, str(account.id))

    _ensure_account('installment_management.commission_adjustment_expense_account_id',
                    'Employee Adjustment Expense', 'expense', 62060, 62990)
    _ensure_account('installment_management.employee_advance_account_id',
                    'Employee Advances', 'asset_current', 12610, 12990)
    _ensure_account('installment_management.employee_balance_clearing_account_id',
                    'Employee Balance Clearing', 'liability_current', 23110, 23990)


def _setup_investor_royalty_payable(env):
    """Auto-provision the Investor Royalty Payable account (liability_current).

    Posting a royalty payment credits this account per investor instead of
    paying cash immediately; the Royalty Withdraw page later debits it when
    the investor actually collects. Only fills the parameter when empty or
    pointing at a deleted record, so a user-selected account survives
    upgrades.
    """
    ICP = env['ir.config_parameter'].sudo()
    Account = env['account.account']
    company = env.company
    key = 'installment_management.investor_royalty_payable_account_id'
    existing = ICP.get_param(key)
    if existing:
        try:
            if Account.browse(int(existing)).exists():
                return
        except (TypeError, ValueError):
            pass
    account = Account.search([
        ('active', '=', True), ('account_type', '=', 'liability_current'),
        ('name', '=', 'Investor Royalty Payable'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
    ], limit=1)
    if not account:
        code = 23210
        while Account.search([
            ('code', '=', str(code)),
            '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
        ], limit=1) and code <= 23990:
            code += 10
        try:
            account = Account.create({
                'name': 'Investor Royalty Payable',
                'code': str(code),
                'account_type': 'liability_current',
                'reconcile': False,
                'company_ids': [(6, 0, [company.id])],
                'note': f'Royalty owed to investors, accrued when royalty payments post '
                        f'and cleared by Royalty Withdrawals (Company: {company.name}). '
                        f'Auto-created by Installment Management.',
            })
            _logger.info(f"✓ Created account {account.display_name}")
        except Exception as e:
            _logger.warning(f"Could not create Investor Royalty Payable account: {e}")
            return
    ICP.set_param(key, str(account.id))


def _setup_investment_accounting_defaults(env):
    """Auto-fill investment funding and royalty accounting settings.

    The settings remain editable. This setup only writes a config parameter when
    it is empty or points to a deleted record, so user-selected accounts/journals
    are not overwritten on later upgrades.
    """
    _logger.info("Setting up investment and royalty accounting defaults...")

    ICP = env['ir.config_parameter'].sudo()
    Journal = env['account.journal']
    Account = env['account.account']
    company = env.company

    def _configured_record(key, model_name):
        value = ICP.get_param(key)
        if not value:
            return env[model_name].browse()
        try:
            return env[model_name].browse(int(value)).exists()
        except (TypeError, ValueError):
            return env[model_name].browse()

    def _company_account_domain():
        return ['|', ('company_ids', '=', False), ('company_ids', 'in', [company.id])]

    def _next_account_code(start, stop):
        code = start
        while code <= stop:
            existing = Account.search([
                ('code', '=', str(code)),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
            ], limit=1)
            if not existing:
                return str(code)
            code += 10
        return str(start)

    def _set_default_record(key, record, label):
        if _configured_record(key, record._name):
            _logger.info("%s already configured; keeping existing value.", label)
            return
        if record:
            ICP.set_param(key, str(record.id))
            _logger.info("%s auto-set to %s.", label, record.display_name)
        else:
            _logger.warning("%s could not be auto-set; no suitable record found.", label)

    bank_journal = Journal.search([
        ('code', '=', 'BANK'),
        ('type', '=', 'bank'),
        ('company_id', '=', company.id),
    ], limit=1)
    cash_journal = Journal.search([
        ('code', '=', 'CASH'),
        ('type', '=', 'cash'),
        ('company_id', '=', company.id),
    ], limit=1)
    fallback_journal = Journal.search([
        ('type', 'in', ('bank', 'cash')),
        ('company_id', '=', company.id),
    ], limit=1)
    receipt_journal = bank_journal or cash_journal or fallback_journal

    investment_account = Account.search([
        ('active', '=', True),
        ('name', 'ilike', 'Investment Liability'),
        ('account_type', 'in', ('liability_current', 'liability_non_current', 'equity', 'income')),
    ] + _company_account_domain(), limit=1)
    if not investment_account:
        try:
            investment_account = Account.create({
                'name': 'Investment Liability',
                'code': _next_account_code(23010, 23990),
                'account_type': 'liability_current',
                'reconcile': False,
                'company_ids': [(6, 0, [company.id])],
                'note': 'Auto-created for investor funding receipts by Installment Management.',
            })
            _logger.info("Created Investment Liability account: %s", investment_account.display_name)
        except Exception as e:
            _logger.warning("Could not create Investment Liability account: %s", e)
            investment_account = Account.search([
                ('active', '=', True),
                ('account_type', 'in', ('liability_current', 'liability_non_current', 'equity', 'income')),
            ] + _company_account_domain(), limit=1)

    royalty_expense_account = Account.search([
        ('active', '=', True),
        ('name', 'ilike', 'Royalty Expense'),
        ('account_type', '=', 'expense'),
    ] + _company_account_domain(), limit=1)
    if not royalty_expense_account:
        try:
            royalty_expense_account = Account.create({
                'name': 'Royalty Expense',
                'code': _next_account_code(62030, 62990),
                'account_type': 'expense',
                'reconcile': False,
                'company_ids': [(6, 0, [company.id])],
                'note': 'Auto-created for investor royalty payments by Installment Management.',
            })
            _logger.info("Created Royalty Expense account: %s", royalty_expense_account.display_name)
        except Exception as e:
            _logger.warning("Could not create Royalty Expense account: %s", e)
            royalty_expense_account = Account.search([
                ('active', '=', True),
                ('account_type', '=', 'expense'),
            ] + _company_account_domain(), limit=1)

    def _get_or_create_liability(name, code_start, code_stop, account_type='liability_current'):
        account = Account.search([
            ('active', '=', True),
            ('name', 'ilike', name),
            ('account_type', 'in', ('liability_payable', 'liability_current')),
        ] + _company_account_domain(), limit=1)
        if account:
            return account
        try:
            return Account.create({
                'name': name,
                'code': _next_account_code(code_start, code_stop),
                'account_type': account_type,
                'reconcile': account_type == 'liability_payable',
                'company_ids': [(6, 0, [company.id])],
                'note': 'Auto-created by Installment Management for reserved in-charge allocation accounting.',
            })
        except Exception as exc:
            _logger.warning('Could not create %s account: %s', name, exc)
            return Account.search([
                ('active', '=', True),
                ('account_type', 'in', ('liability_payable', 'liability_current')),
            ] + _company_account_domain(), limit=1)

    unallocated_incharge_account = _get_or_create_liability(
        'Unallocated In-charge Payable', 23210, 23290, 'liability_current')
    employee_commission_payable = _get_or_create_liability(
        'Employee Commission Payable', 23310, 23390, 'liability_payable')
    agency_payable = _get_or_create_liability(
        'Agency Payable', 23410, 23490, 'liability_payable')

    _set_default_record(
        'installment_management.investment_receipt_journal_id',
        receipt_journal,
        'Investment Receipt Journal',
    )
    _set_default_record(
        'installment_management.royalty_payment_journal_id',
        receipt_journal,
        'Royalty Payment Journal',
    )
    _set_default_record(
        'installment_management.investment_liability_account_id',
        investment_account,
        'Investment Liability / Income Account',
    )
    _set_default_record(
        'installment_management.royalty_expense_account_id',
        royalty_expense_account,
        'Royalty Expense Account',
    )
    _set_default_record(
        'installment_management.unallocated_incharge_payable_account_id',
        unallocated_incharge_account,
        'Unallocated In-charge Payable Account',
    )
    _set_default_record(
        'installment_management.employee_commission_payable_account_id',
        employee_commission_payable,
        'Employee Commission Payable Account',
    )
    _set_default_record(
        'installment_management.agency_payable_account_id',
        agency_payable,
        'Agency Payable Account',
    )

    _logger.info("Investment and royalty accounting default setup complete.")


def _sync_existing_withdrawals(env):
    """
    Sync all existing commission withdrawals with their invoice payment states.
    This is called during module upgrade to fix any out-of-sync records.
    """
    _logger.info("Syncing existing commission withdrawals with invoices...")

    CommissionWithdrawal = env['commission.withdrawal']

    # Find all withdrawals that have invoices
    withdrawals_with_invoice = CommissionWithdrawal.search([
        ('invoice_id', '!=', False),
        ('state', 'in', ['approved', 'in_payment', 'paid'])
    ])

    if not withdrawals_with_invoice:
        _logger.info("  No withdrawals to sync")
        return

    _logger.info(f"  Found {len(withdrawals_with_invoice)} withdrawal(s) with invoices")

    synced_count = 0
    for withdrawal in withdrawals_with_invoice:
        old_state = withdrawal.state
        try:
            withdrawal._sync_state_with_invoice()
            new_state = withdrawal.state
            if old_state != new_state:
                _logger.info(f"  ✓ {withdrawal.name}: {old_state} → {new_state} (Invoice: {withdrawal.invoice_id.name}, Payment: {withdrawal.invoice_id.payment_state})")
                synced_count += 1
        except Exception as e:
            _logger.warning(f"  ✗ Failed to sync {withdrawal.name}: {e}")

    if synced_count > 0:
        _logger.info(f"✓ Synced {synced_count} withdrawal(s) successfully")
    else:
        _logger.info("✓ All withdrawals are already in sync")

    return synced_count


def _link_schedules_to_payment_terms(env):
    """
    Phase 9: Find schedules with invoices but no payment_term_id on the plan,
    and attempt to link them to Odoo payment terms.
    """
    _logger.info("Linking schedules to payment terms...")

    Plan = env['installment.plan']
    plans_without_terms = Plan.search([
        ('state', 'in', ['confirmed', 'in_progress', 'completed']),
    ])

    linked = 0
    for plan in plans_without_terms:
        # Check if plan already has a payment term via the schedule integration
        if hasattr(plan, 'payment_term_id') and plan.payment_term_id:
            continue

        # Check if there are invoices linked
        invoices = env['account.move'].search([
            ('installment_plan_id', '=', plan.id),
            ('state', '=', 'posted'),
        ], limit=1)

        if invoices and invoices.invoice_payment_term_id:
            try:
                if hasattr(plan, 'payment_term_id'):
                    plan.payment_term_id = invoices.invoice_payment_term_id.id
                    linked += 1
            except Exception as e:
                _logger.warning(f"  Could not link payment term for plan {plan.name}: {e}")

    _logger.info(f"✓ Linked {linked} plan(s) to payment terms")


def _link_receipts_to_payments(env):
    """
    Phase 9: Find legacy receipts without payment_id and attempt to match
    them to account.payment records by schedule and amount.
    """
    _logger.info("Linking legacy receipts to payments...")

    Receipt = env['installment.payment.receipt']
    Payment = env['account.payment']

    # Only process receipts that have no payment link
    if not hasattr(Receipt, 'payment_id'):
        _logger.info("  Receipt model has no payment_id field - skipping")
        return

    orphan_receipts = Receipt.search([
        ('payment_id', '=', False),
    ])

    if not orphan_receipts:
        _logger.info("  No orphan receipts found")
        return

    linked = 0
    for receipt in orphan_receipts:
        try:
            # Try to find a matching payment by amount, date, and partner
            payments = Payment.search([
                ('amount', '=', receipt.amount),
                ('partner_id', '=', receipt.partner_id.id),
                ('state', '=', 'posted'),
            ], limit=1)

            if payments:
                receipt.payment_id = payments.id
                linked += 1
        except Exception as e:
            _logger.warning(f"  Could not link receipt {receipt.name}: {e}")

    _logger.info(f"✓ Linked {linked} receipt(s) to payments")


def _fix_dashboard_statistics(env):
    """
    Phase 9: Ensure no orphaned records that could affect dashboard stats.
    """
    _logger.info("Checking dashboard data integrity...")

    # Check for commission records with deleted plans
    CommissionRecord = env['commission.record']
    orphan_commissions = CommissionRecord.search([
        ('installment_plan_id', '!=', False),
    ])

    orphan_count = 0
    for comm in orphan_commissions:
        if not comm.installment_plan_id.exists():
            orphan_count += 1
            _logger.warning(f"  Orphan commission record: {comm.name} (plan deleted)")

    if orphan_count:
        _logger.warning(f"  Found {orphan_count} orphan commission record(s)")
    else:
        _logger.info("✓ No orphaned records found")

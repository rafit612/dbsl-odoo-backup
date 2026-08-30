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
                _setup_accounting_defaults_for_company(company_env)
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


def _setup_accounting_defaults_for_company(env):
    """Create and configure all accounting defaults for ``env.company``.

    The routine is intentionally idempotent:
    - missing journals/accounts are created;
    - empty or broken settings are repaired;
    - valid administrator-selected settings are preserved on upgrade.

    It is used by installation, versioned upgrades, and the manual
    "Create / Repair Accounting Defaults" button in Settings.
    """
    _setup_receivable_payable_accounts(env)
    _setup_accounting_journals(env)
    _setup_product_accounts(env)
    commission_account = _setup_commission_expense_account(env)
    _setup_commission_withdrawal_journal(env, commission_account)
    _setup_commission_retention_income_account(env)
    _setup_administration_retention_income_account(env)
    _setup_balance_adjustment_accounting(env)
    _setup_investor_royalty_payable(env)
    _setup_investment_accounting_defaults(env)
    # Run after the investment/royalty journals are created so they also get
    # standard inbound/outbound manual payment-method lines.
    _setup_payment_methods(env)

    ICP = env['ir.config_parameter'].sudo()
    if ICP.get_param('installment_management.unsettled_amount_destination') is None:
        ICP.set_param('installment_management.unsettled_amount_destination', 'company')
    if ICP.get_param('installment_management.commission_deduction_percent') is None:
        ICP.set_param('installment_management.commission_deduction_percent', '12.5')
    if ICP.get_param('installment_management.administration_deduction_percent') is None:
        ICP.set_param('installment_management.administration_deduction_percent', '0.0')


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


def _setup_bank_institutions(env):
    """Pre-create res.bank records (the institution itself — name only, no
    account number or BIC) for the Bangladesh banks/MFS providers this
    module sets up journals for. Without this, an admin doing "Bank Setup"
    on a fresh journal hits Odoo's "Create Bank" popup because the
    institution doesn't exist yet in the Bank directory. Account numbers
    are deliberately NOT set here — those are real client banking data
    that must come from the client, never guessed."""
    Bank = env['res.bank']
    names = [
        'Sonali Bank Limited', 'Islami Bank Bangladesh Limited', 'Dutch-Bangla Bank Limited',
        'BRAC Bank Limited', 'Eastern Bank Limited', 'City Bank Limited',
        'Standard Chartered Bank Bangladesh', 'Prime Bank Limited', 'Mutual Trust Bank Limited',
        'Trust Bank Limited', 'Pubali Bank Limited', 'Agrani Bank Limited', 'Janata Bank Limited',
        'Rupali Bank Limited', 'National Bank Limited', 'United Commercial Bank Limited',
        'bKash', 'Nagad', 'Rocket', 'Upay', 'Bangla QR',
    ]
    bd = env['res.country'].search([('code', '=', 'BD')], limit=1)
    for name in names:
        if not Bank.search([('name', '=', name)], limit=1):
            Bank.create({'name': name, 'country': bd.id if bd else False})
            _logger.info(f"Adding bank institution: {name}")


def _setup_accounting_journals(env):
    """Create necessary accounting journals if they don't exist"""
    Journal = env['account.journal']
    Account = env['account.account']

    # Get the main company
    company = env.company

    _logger.info(f"Checking accounting journals for company: {company.name}")
    _setup_bank_institutions(env)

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

    # Mobile Financial Services (MFS) Journals - Bangladesh specific.
    # type='bank' (not 'cash') so each gets the same "Bank Setup" wizard
    # (wallet/merchant number + institution) as a real bank journal —
    # owner wants MFS reconciled the same way as a bank account.
    mfs_providers = [
        ('bKash', 'BKASH'),
        ('Nagad', 'NAGAD'),
        ('Rocket', 'ROCKT'),
        ('Upay', 'UPAY'),
        ('Bangla QR', 'BQR'),
    ]
    for mfs_name, code in mfs_providers:
        existing = Journal.search([('code', '=', code), ('company_id', '=', company.id)], limit=1)
        if not existing:
            journals_to_create.append({
                'name': mfs_name,
                'code': code,
                'type': 'bank',
                'is_mfs': True,
                'company_id': company.id,
                'default_account_id': cash_account.id if cash_account else False,
            })
            _logger.info(f"Adding {mfs_name} MFS journal")
        else:
            # Upgrade an already-existing MFS journal: type='bank' so it gets
            # the same "Bank Setup" wizard as a real bank journal, and is_mfs
            # so funding screens ask for Transaction ID / Sender Number
            # instead of Account Number / Branch / Account Holder.
            vals = {}
            if existing.type != 'bank':
                vals['type'] = 'bank'
            if not existing.is_mfs:
                vals['is_mfs'] = True
            if vals:
                existing.write(vals)
                _logger.info(f"Updated {mfs_name} MFS journal: {vals}")

    # Dedicated home for the investor funding-receipt SETTLEMENT entries.
    # Without this they land in "Miscellaneous Operations" (the first
    # general journal) and bury the client's real miscellaneous entries
    # under one technical entry per funded investment.
    if not Journal.search([('code', '=', 'IFR'), ('company_id', '=', company.id)], limit=1):
        journals_to_create.append({
            'name': 'Investor Funding Receipts',
            'code': 'IFR',
            'type': 'general',
            'company_id': company.id,
        })
        _logger.info("Adding Investor Funding Receipts settlement journal")

    # Top Bangladesh banks — each gets its OWN ledger account (unlike the
    # MFS journals above, which all share the single generic Cash account)
    # so each real bank account can be reconciled independently against its
    # own bank statement, matching normal multi-bank accounting practice.
    top_banks = [
        ('Sonali Bank Limited', 'SONB', '101002'),
        ('Islami Bank Bangladesh Limited', 'ISLB', '101003'),
        ('Dutch-Bangla Bank Limited', 'DBBL', '101004'),
        ('BRAC Bank Limited', 'BRAC', '101005'),
        ('Eastern Bank Limited', 'EBL', '101006'),
        ('City Bank Limited', 'CITY', '101007'),
        ('Standard Chartered Bank Bangladesh', 'SCB', '101008'),
        ('Prime Bank Limited', 'PRIM', '101009'),
        ('Mutual Trust Bank Limited', 'MTBL', '101010'),
        ('Trust Bank Limited', 'TRST', '101011'),
        ('Pubali Bank Limited', 'PUBL', '101012'),
        ('Agrani Bank Limited', 'AGRN', '101013'),
        ('Janata Bank Limited', 'JANT', '101014'),
        ('Rupali Bank Limited', 'RUPL', '101015'),
        ('National Bank Limited', 'NBL', '101016'),
        ('United Commercial Bank Limited', 'UCB', '101017'),
    ]
    for bank_name, code, account_code in top_banks:
        if Journal.search([('code', '=', code), ('company_id', '=', company.id)], limit=1):
            continue
        bank_account = Account.search([
            ('code', '=', account_code),
            '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
        ], limit=1)
        if not bank_account:
            bank_account = Account.create({
                'name': f'Bank - {bank_name}',
                'code': account_code,
                'account_type': 'asset_cash',
                'reconcile': True,
                'company_ids': [(4, company.id)],
            })
        journals_to_create.append({
            'name': bank_name,
            'code': code,
            'type': 'bank',
            'company_id': company.id,
            'default_account_id': bank_account.id,
        })
        _logger.info(f"Adding {bank_name} journal ({code})")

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
    """Ensure standard manual inbound/outbound methods on liquidity journals."""
    _logger.info("Setting up payment methods and journal payment method lines...")

    PaymentMethod = env['account.payment.method']
    MethodLine = env['account.payment.method.line']
    Journal = env['account.journal']
    company = env.company

    methods = {}
    for payment_type in ('inbound', 'outbound'):
        method = PaymentMethod.search([
            ('code', '=', 'manual'),
            ('payment_type', '=', payment_type),
        ], limit=1)
        if not method:
            try:
                method = PaymentMethod.create({
                    'name': 'Manual',
                    'code': 'manual',
                    'payment_type': payment_type,
                })
            except Exception as exc:
                _logger.warning('Could not create manual %s payment method: %s',
                                payment_type, exc)
        methods[payment_type] = method

    journal_codes = (
        'CASH', 'BANK', 'BKASH', 'NAGAD', 'ROCKT', 'UPAY',
        'INVRC', 'ROYAL',
    )
    journals = Journal.search([
        ('code', 'in', journal_codes),
        ('type', 'in', ('bank', 'cash')),
        ('company_id', '=', company.id),
    ])

    created = 0
    for journal in journals:
        for payment_type, method in methods.items():
            if not method:
                continue
            existing = MethodLine.search([
                ('journal_id', '=', journal.id),
                ('payment_method_id', '=', method.id),
            ], limit=1)
            if existing:
                continue
            try:
                MethodLine.create({
                    'name': f'Manual {payment_type.title()} - {journal.name}',
                    'payment_method_id': method.id,
                    'journal_id': journal.id,
                })
                created += 1
            except Exception as exc:
                _logger.warning(
                    'Could not link manual %s payment method to %s: %s',
                    payment_type, journal.display_name, exc)

    _logger.info("Payment methods setup complete; %d line(s) created.", created)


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
    """Create the per-company Commission Expense account and configure it.

    A valid manually selected setting is never overwritten.  The local
    company account is still ensured so every company is installation-ready.
    """
    _logger.info("Setting up Commission Expense account...")
    ICP = env['ir.config_parameter'].sudo()
    Account = env['account.account']
    company = env.company
    key = 'installment_management.commission_expense_account_id'

    configured = Account.browse()
    configured_id = ICP.get_param(key)
    if configured_id:
        try:
            configured = Account.browse(int(configured_id)).exists()
        except (TypeError, ValueError):
            configured = Account.browse()

    commission_account = Account.search([
        ('active', '=', True),
        ('account_type', '=', 'expense'),
        ('name', '=', 'Commission Expense'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
    ], limit=1)

    if not commission_account:
        base_code = 62010
        while base_code <= 62990 and Account.search([
            ('code', '=', str(base_code)),
            '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
        ], limit=1):
            base_code += 10
        try:
            commission_account = Account.create({
                'name': 'Commission Expense',
                'code': str(base_code if base_code <= 62990 else 62010),
                'account_type': 'expense',
                'reconcile': False,
                'company_ids': [(6, 0, [company.id])],
                'note': f'Expense account for employee commission withdrawals '
                        f'(Company: {company.name}). Auto-created by Installment Management.',
            })
            _logger.info("Created Commission Expense account for %s: %s",
                         company.name, commission_account.display_name)
        except Exception as exc:
            _logger.warning("Could not create Commission Expense account for %s: %s",
                            company.name, exc)
            commission_account = Account.search([
                ('active', '=', True), ('account_type', '=', 'expense'),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
            ], limit=1)

    if not configured and commission_account:
        ICP.set_param(key, str(commission_account.id))
        _logger.info("Commission Expense Account setting auto-filled with %s.",
                     commission_account.display_name)
    elif configured:
        _logger.info("Commission Expense Account already configured; keeping %s.",
                     configured.display_name)

    return commission_account


def _setup_commission_withdrawal_journal(env, commission_account=None):
    """Create/configure a dedicated purchase journal for commission payouts."""
    ICP = env['ir.config_parameter'].sudo()
    Journal = env['account.journal']
    company = env.company
    key = 'installment_management.commission_journal_id'

    configured = Journal.browse()
    configured_id = ICP.get_param(key)
    if configured_id:
        try:
            configured = Journal.browse(int(configured_id)).exists()
        except (TypeError, ValueError):
            configured = Journal.browse()

    journal = Journal.search([
        ('type', '=', 'purchase'),
        ('company_id', '=', company.id),
        '|', ('code', '=', 'COMW'), ('name', '=', 'Commission Withdrawals'),
    ], limit=1)

    if not journal:
        code = 'COMW'
        if Journal.search([('code', '=', code), ('company_id', '=', company.id)], limit=1):
            for index in range(1, 10):
                candidate = f'CMW{index}'
                if not Journal.search([
                    ('code', '=', candidate), ('company_id', '=', company.id)
                ], limit=1):
                    code = candidate
                    break
        vals = {
            'name': 'Commission Withdrawals',
            'code': code,
            'type': 'purchase',
            'company_id': company.id,
        }
        if commission_account:
            vals['default_account_id'] = commission_account.id
        try:
            journal = Journal.create(vals)
            _logger.info("Created Commission Withdrawals journal for %s: %s",
                         company.name, journal.display_name)
        except Exception as exc:
            _logger.warning("Could not create Commission Withdrawals journal for %s: %s",
                            company.name, exc)
            journal = Journal.search([
                ('type', '=', 'purchase'), ('company_id', '=', company.id)
            ], limit=1)

    if journal and commission_account and not journal.default_account_id:
        journal.default_account_id = commission_account.id

    if not configured and journal:
        ICP.set_param(key, str(journal.id))
        _logger.info("Commission Purchase Journal setting auto-filled with %s.",
                     journal.display_name)
    elif configured:
        _logger.info("Commission Purchase Journal already configured; keeping %s.",
                     configured.display_name)

    return journal


def _setup_commission_retention_income_account(env):
    """Auto-fill the Agency Retention Income account setting.

    This account is credited with the percentage retained from every
    commission before payout (see commission.record.deduction_amount).
    Only writes the config parameter when empty/deleted, so a user-selected
    account is never overwritten on later upgrades. Matches either the
    current 'Agency Retention Income' name or the legacy 'Commission
    Retention Income' name (pre-v19.0.2.1.16 installations are renamed by
    that version's migration, but this search stays defensive either way).
    """
    ICP = env['ir.config_parameter'].sudo()
    Account = env['account.account']
    company = env.company

    key = 'installment_management.commission_retention_income_account_id'
    existing_id = ICP.get_param(key)
    if existing_id:
        try:
            if Account.browse(int(existing_id)).exists():
                _logger.info("Agency Retention Income account already configured; keeping existing value.")
                return
        except (TypeError, ValueError):
            pass

    account = Account.search([
        ('active', '=', True),
        ('account_type', '=', 'income'),
        '|', ('name', 'ilike', 'Agency Retention'), ('name', 'ilike', 'Commission Retention'),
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
                'name': 'Agency Retention Income',
                'code': str(base_code),
                'account_type': 'income',
                'reconcile': False,
                'company_ids': [(6, 0, [company.id])],
                'note': f'Income account for the agency commission deduction (Company: {company.name}). '
                        'Automatically created by Installment Management module.',
            })
            _logger.info(f"✓ Created Agency Retention Income account: {account.display_name}")
        except Exception as e:
            _logger.warning(f"Could not create Agency Retention Income account: {e}")
            return

    ICP.set_param(key, str(account.id))


def _setup_administration_retention_income_account(env):
    """Auto-fill the Administration Retention Income account setting.

    This account is credited with the percentage retained for Administration
    from every commission before payout (see
    commission.record.administration_deduction_amount) — same mechanism as
    the Agency Retention Income account above, kept as a separate
    account so Administration's share is visible on its own ledger line.
    Only writes the config parameter when empty/deleted, so a user-selected
    account is never overwritten on later upgrades.
    """
    ICP = env['ir.config_parameter'].sudo()
    Account = env['account.account']
    company = env.company

    key = 'installment_management.administration_retention_income_account_id'
    existing_id = ICP.get_param(key)
    if existing_id:
        try:
            if Account.browse(int(existing_id)).exists():
                _logger.info("Administration Retention Income account already configured; keeping existing value.")
                return
        except (TypeError, ValueError):
            pass

    account = Account.search([
        ('active', '=', True),
        ('account_type', '=', 'income'),
        ('name', 'ilike', 'Administration Retention'),
        '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
    ], limit=1)

    if not account:
        base_code = 41110
        while True:
            code_exists = Account.search([
                ('code', '=', str(base_code)),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [company.id]),
            ], limit=1)
            if not code_exists:
                break
            base_code += 10
            if base_code > 41190:
                base_code = 41110
                break
        try:
            account = Account.create({
                'name': 'Administration Retention Income',
                'code': str(base_code),
                'account_type': 'income',
                'reconcile': False,
                'company_ids': [(6, 0, [company.id])],
                'note': f'Income account for the Administration commission deduction (Company: {company.name}). '
                        'Automatically created by Installment Management module.',
            })
            _logger.info(f"✓ Created Administration Retention Income account: {account.display_name}")
        except Exception as e:
            _logger.warning(f"Could not create Administration Retention Income account: {e}")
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
    # Pass-through account for the investor funding RECEIPT document. The
    # receipt invoice and its settlement entry both hit this account, so it
    # always nets to zero — the real cash is recognised once, on the funding
    # journal entry. Kept separate from every other account so an accounts
    # officer can prove that netting at a glance.
    _ensure_account('installment_management.investment_receipt_clearing_account_id',
                    'Investor Funding Receipt Clearing', 'liability_current', 23610, 23990)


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
    fallback_journal = bank_journal or cash_journal or fallback_journal
    liquidity_account = Account.search([
        ('active', '=', True),
        ('account_type', '=', 'asset_cash'),
    ] + _company_account_domain(), limit=1)

    def _get_or_create_liquidity_journal(name, code):
        journal = Journal.search([
            ('company_id', '=', company.id),
            ('type', 'in', ('bank', 'cash')),
            '|', ('code', '=', code), ('name', '=', name),
        ], limit=1)
        if journal:
            return journal
        vals = {
            'name': name,
            'code': code,
            'type': 'cash',
            'company_id': company.id,
        }
        if liquidity_account:
            vals['default_account_id'] = liquidity_account.id
        try:
            journal = Journal.create(vals)
            _logger.info('Created %s journal for %s: %s', name, company.name, journal.display_name)
            return journal
        except Exception as exc:
            _logger.warning('Could not create %s journal for %s: %s', name, company.name, exc)
            return fallback_journal

    configured_receipt = _configured_record(
        'installment_management.investment_receipt_journal_id', 'account.journal')
    configured_royalty = _configured_record(
        'installment_management.royalty_payment_journal_id', 'account.journal')
    receipt_journal = configured_receipt or _get_or_create_liquidity_journal(
        'Investment Receipts', 'INVRC')
    royalty_journal = configured_royalty or _get_or_create_liquidity_journal(
        'Royalty Payments', 'ROYAL')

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
    administration_payable = _get_or_create_liability(
        'Administration Payable', 23510, 23590, 'liability_payable')

    _set_default_record(
        'installment_management.investment_receipt_journal_id',
        receipt_journal,
        'Investment Receipt Journal',
    )
    _set_default_record(
        'installment_management.royalty_payment_journal_id',
        royalty_journal,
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
    _set_default_record(
        'installment_management.administration_payable_account_id',
        administration_payable,
        'Administration Payable Account',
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

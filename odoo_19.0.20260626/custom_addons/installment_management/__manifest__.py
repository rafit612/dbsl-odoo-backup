# -*- coding: utf-8 -*-
{
    'name': 'Installment EMI Management',
    'version': '19.0.2.1.97',
    'category': 'Sales',
    'summary': 'Installment Plans | EMI | Payment Schedules | Commission | Defaulter Tracking | Analytics Dashboard',
    'description': """
        Installment Management - Complete Payment Plan & Commission Solution
        ====================================================================
        All-in-one installment sales management with customer payment analytics,
        multi-level commission system, automated SMS/email reminders, and
        real-time dashboard.

        KEY FEATURES:
        * Flexible installment plans (3/6/12/24/36 months or custom)
        * Interest rate management (flat/reducing)
        * Customer payment classification & defaulter tracking
        * Mass communication wizard (SMS/email/PDF reports)
        * Multi-level hierarchical commission system
        * Target-based tiered commission rates
        * Admin withdrawal wizard with auto-invoicing
        * Automated payment reminders (SMS + Email)
        * Real-time dashboard with 18+ KPIs
        * Customer & employee self-service portals
        * Digital signature & document management
        * Hybrid payment recording (installment + accounting sync)
        * Penalty management for overdue payments
        * PDF reports (customer analytics, salesperson performance)

        PERFECT FOR:
        - Real Estate & Land Developers
        - Housing & Construction Companies
        - Electronics & Appliance Stores
        - Furniture & Home Decor Shops
        - Vehicle & Auto Dealerships
        - Finance & Lending Companies
        - Jewelry Stores
        - Solar Panel & Energy Companies
        - Education & Training Institutes
        - Medical Equipment Suppliers

        SEARCH KEYWORDS:
        installment, EMI, payment plan, hire purchase, lay-by, layaway,
        buy now pay later, BNPL, payment schedule, recurring payment,
        installment sales, credit sales, deferred payment, split payment,
        down payment, booking money, payment reminder, overdue management,
        defaulter tracking, customer analytics, payment classification,
        sales commission, multi-level commission, commission management,
        commission withdrawal, payment receipt, payment refund,
        SMS reminder, email notification, customer portal,
        real estate installment, land installment, property payment,
        vehicle installment, electronics installment, furniture installment
    """,
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'depends': [
        'base',
        # res.config.settings.company_id lives in base_setup; the new
        # per-company accounting settings are related fields through it,
        # so depend on it directly rather than via account (v19.0.2.1.94).
        'base_setup',
        'contacts',
        'sale_management',
        'stock',
        'hr',
        'account',
        'sms',
        'portal',
        'project',
        'uom',
    ],
    'data': [
        # Security
        'security/installment_security.xml',
        'security/installment_feature_groups.xml',
        'security/installment_multicompany.xml',
        'security/ir.model.access.csv',
        'data/notification_templates.xml',
        'data/customer_code_sequence.xml',

        # Data
        'data/decimal_precision_data.xml',
        'data/installment_sequence.xml',
        'data/installment_receipt_sequence.xml',
        'data/commission_sequence.xml',
        'data/installment_email_template.xml',
        'data/installment_sms_template.xml',
        'data/installment_default_terms.xml',
        'data/installment_payment_types.xml',
        'data/installment_sms_template_data.xml',
        'data/installment_cron.xml',
        'data/commission_target_cron.xml',
        'data/commission_withdrawal_cron.xml',
        'data/customer_analytics_cron.xml',
        # Phase A/B/C/D/E: Investment + MLM + promotion data and crons
        'data/investment_data.xml',
        'data/investment_incharge_pool_sequence.xml',
        # Land/RE UoM units (Odoo 19 hierarchical — no uom.category)
        'data/land_uom_data.xml',

        # Wizard (load BEFORE views that reference them)
        'wizard/installment_payment_wizard_views.xml',
        'wizard/payment_structure_payment_wizard_views.xml',
        'wizard/installment_refund_wizard_views.xml',
        'wizard/installment_plan_change_wizard_views.xml',
        'wizard/installment_forgive_penalty_wizard_views.xml',
        'wizard/installment_reschedule_wizard_views.xml',
        'wizard/sale_make_invoice_advance_inherit_views.xml',
        'wizard/commission_withdrawal_wizard_views.xml',
        'wizard/customer_mass_communication_wizard_views.xml',
        'wizard/installment_demo_wizard_views.xml',
        'wizard/installment_resale_wizard_views.xml',
        'wizard/installment_transfer_wizard_views.xml',
        'wizard/investment_split_report_wizard_views.xml',
        'wizard/maryland_customer_fetch_wizard_views.xml',
        'wizard/maryland_invoice_fetch_wizard_views.xml',
        'wizard/investment_funding_detail_wizard_views.xml',
        'wizard/commission_withdrawal_payment_wizard_views.xml',
        'wizard/commission_records_export_wizard_views.xml',
        'wizard/investment_records_export_wizard_views.xml',

        # Reports referenced by view buttons must load BEFORE those views.
        'report/investment_record_report.xml',
        'report/commission_withdrawal_report.xml',
        'report/investment_internal_report.xml',
        'report/investment_royalty_withdrawal_report.xml',
        'report/commission_records_list_report.xml',
        'report/investment_records_list_report.xml',

        # Views
        'views/installment_interest_rate_views.xml',
        'views/installment_payment_type_views.xml',
        'views/installment_plan_views.xml',
        'views/installment_schedule_views.xml',
        'views/installment_payment_receipt_views.xml',
        'views/installment_payment_refund_views.xml',
        'views/installment_payment_structure_views.xml',
        'views/installment_penalty_config_views.xml',
        'views/installment_sms_log_views.xml',
        'views/installment_sms_template_views.xml',
        'views/commission_views.xml',
        'views/commission_withdrawal_views.xml',
        'views/commission_target_views.xml',
        'views/commission_dashboard_views.xml',
        'views/hr_job_views.xml',
        'views/hr_employee_commission_views.xml',
        'views/hr_employee_views.xml',
        'views/res_partner_views.xml',
        'views/sale_order_inherit_views.xml',
        'views/account_move_inherit_views.xml',
        'views/customer_analytics_views.xml',
        # Phase A/B/C/D: Investment + MLM views
        'views/project_project_views.xml',
        'views/product_template_views.xml',
        # History & Tracking views
        'views/re_history_views.xml',
        'views/investment_royalty_rate_views.xml',
        'views/investment_views.xml',
        'views/investment_incharge_pool_views.xml',
        'views/designation_sb_rule_views.xml',
        # Settings view must load AFTER investment_views.xml and
        # designation_sb_rule_views.xml because it references
        # action_designation_rule / action_designation_sb_rule.
        'views/res_config_settings_views.xml',

        # Load menus LAST (reference actions defined above)
        'views/installment_menu.xml',
        'views/commission_menu.xml',
        'views/estate_map_views.xml',
        'views/dashboard_assets.xml',
        'views/installment_help_views.xml',
        'views/investment_menu.xml',
        'views/investment_amount_split_views.xml',
        'views/incharge_views.xml',
        'views/sb_views.xml',
        'views/commission_balance_adjustment_views.xml',
        'views/investment_royalty_withdrawal_views.xml',
        'views/investment_dashboards.xml',

        # Portal Views
        'views/portal/employee_portal_templates.xml',
        'views/portal/customer_portal_templates.xml',
        'views/portal/public_lookup_templates.xml',
        'views/portal/investor_portal_templates.xml',

        # Reports
        'report/installment_plan_report.xml',
        'report/installment_plan_report_template.xml',
        'report/investment_record_report_template.xml',
        'report/installment_schedule_report.xml',
        'report/installment_schedule_report_template.xml',
        'report/installment_comprehensive_report.xml',
        'reports/commission_dashboard_report.xml',
        'report/customer_analytics_report.xml',
        'report/customer_analytics_report_template.xml',
        'report/investment_amount_split_report.xml',
        'report/investment_amount_split_report_template.xml',
        'report/commission_withdrawal_report_template.xml',
        'report/commission_balance_adjustment_report_template.xml',
        'report/commission_balance_adjustment_report.xml',
        'report/incharge_commission_report.xml',
        'report/incharge_commission_report_template.xml',
        'report/sb_commission_report.xml',
        'report/sb_commission_report_template.xml',
    ],
    'demo': [],
    'assets': {
        'web.assets_backend': [
            'installment_management/static/src/css/installment.css',
            'installment_management/static/src/css/dashboard.css',
            'installment_management/static/src/scss/dashboard.scss',
            'installment_management/static/src/scss/dashboard_modern.scss',
            'installment_management/static/src/js/installment.js',
            'installment_management/static/src/js/maryland_customer_fetch/maryland_customer_fetch_field.js',
            'installment_management/static/src/js/maryland_customer_fetch/maryland_customer_fetch_field.xml',
            'installment_management/static/src/js/maryland_invoice_fetch/maryland_invoice_fetch_field.js',
            'installment_management/static/src/js/maryland_invoice_fetch/maryland_invoice_fetch_field.xml',
            'installment_management/static/src/js/command_palette/command_palette.js',
            'installment_management/static/src/js/command_palette/command_palette.xml',
            'installment_management/static/src/js/list_banner/list_banner.js',
            'installment_management/static/src/js/dashboard/primitives.js',
            'installment_management/static/src/js/dashboard/primitives.xml',
            'installment_management/static/src/js/dashboard/commission_dashboard.js',
            'installment_management/static/src/js/dashboard/org_chart_component.js',
            'installment_management/static/src/js/dashboard/org_chart_page.js',
            'installment_management/static/src/js/dashboard/chart_component.js',
            'installment_management/static/src/xml/dashboard_templates.xml',
            'installment_management/static/src/scss/estate_map.scss',
            'installment_management/static/src/js/estate_map/estate_map_page.js',
            'installment_management/static/src/js/estate_map/estate_map_page.xml',
            'installment_management/static/src/js/estate_map/estate_map_soon.js',
            'installment_management/static/src/js/estate_map/estate_map_soon.xml',
        ],
        # Odoo 19 webclient loads backend client actions from web.assets_web in some builds.
        # Keep the original web.assets_backend bundle above, and also expose the
        # dashboard client-action assets here so ir.actions.client tags are
        # registered before menu actions execute.
        'web.assets_web': [
            'installment_management/static/src/css/dashboard.css',
            'installment_management/static/src/scss/dashboard.scss',
            'installment_management/static/src/scss/dashboard_modern.scss',
            'installment_management/static/src/js/dashboard/primitives.js',
            'installment_management/static/src/js/dashboard/primitives.xml',
            'installment_management/static/src/js/dashboard/chart_component.js',
            'installment_management/static/src/js/dashboard/commission_dashboard.js',
            'installment_management/static/src/js/dashboard/org_chart_component.js',
            'installment_management/static/src/js/dashboard/org_chart_page.js',
            'installment_management/static/src/xml/dashboard_templates.xml',
            'installment_management/static/src/scss/estate_map.scss',
            'installment_management/static/src/js/estate_map/estate_map_page.js',
            'installment_management/static/src/js/estate_map/estate_map_page.xml',
            'installment_management/static/src/js/estate_map/estate_map_soon.js',
            'installment_management/static/src/js/estate_map/estate_map_soon.xml',
        ],
        'web.assets_frontend': [
            'installment_management/static/src/scss/primary_variables.scss',
            'installment_management/static/src/scss/bootstrap_overrides.scss',
            'installment_management/static/src/scss/portal_custom.scss',
            'installment_management/static/src/scss/odoo_theme_enhancements.scss',
            'installment_management/static/src/css/dashboard.css',
        ],
        # Loaded only when Odoo 19 Enterprise dark color scheme is active.
        # Overrides every hard-coded light surface in our module so the UI
        # blends with the rest of the dark webclient.
        'web.assets_web_dark': [
            'installment_management/static/src/scss/dashboard_dark.scss',
        ],
    },
    'images': ['static/description/banner.png'],
    'tags': [
        # Primary Keywords (highest search volume)
        'installment', 'installment management', 'installment payment',
        'payment installment', 'installment plan', 'EMI', 'EMI payment',
        'payment plan', 'installment in odoo', 'odoo installment module',

        # Sale & Invoice Installment
        'sale installment', 'invoice installment', 'installment sales',
        'installment invoice', 'credit sales', 'deferred payment',
        'split payment', 'partial payment', 'installment wise payment',

        # Payment Management
        'payment schedule', 'payment tracking', 'payment receipt',
        'payment refund', 'down payment', 'booking money',
        'advance payment', 'upfront payment', 'recurring payment',

        # Buy Now Pay Later / Hire Purchase
        'buy now pay later', 'BNPL', 'hire purchase', 'lay-by',
        'layaway', 'layaway payment', 'pay later',

        # Interest & Duration
        'installment interest rate', 'flat interest', 'reducing interest',
        'flexible installment duration', '3 month installment',
        '6 month installment', '12 month installment',
        '24 month installment', '36 month installment',

        # Defaulter & Analytics (unique - zero competitors)
        'payment defaulter', 'defaulter tracking', 'defaulter management',
        'customer analytics', 'customer classification', 'payment analytics',
        'payment score', 'customer payment analytics', 'non payer',
        'overdue management', 'overdue tracking', 'overdue payment',

        # Commission System
        'sales commission', 'commission management', 'commission target',
        'multi-level commission', 'hierarchical commission',
        'commission withdrawal', 'commission dashboard',
        'employee commission', 'sales team commission',

        # Reminders & Communication
        'payment reminder', 'SMS payment reminder', 'email payment reminder',
        'automated reminder', 'installment reminder', 'overdue reminder',
        'mass communication', 'mass SMS', 'mass email',

        # Penalty
        'late payment penalty', 'installment penalty', 'penalty management',
        'overdue penalty', 'late fee',

        # Portal & Dashboard
        'customer portal', 'employee portal', 'installment portal',
        'installment dashboard', 'payment dashboard', 'analytics dashboard',
        'real-time dashboard', 'KPI dashboard',

        # Reports
        'installment report', 'payment report', 'installment PDF report',
        'customer analytics report', 'salesperson performance report',

        # Industry Keywords
        'real estate installment', 'land installment', 'property payment',
        'housing installment', 'flat sale installment',
        'vehicle installment', 'car installment', 'auto dealership',
        'electronics installment', 'appliance installment',
        'furniture installment', 'jewelry installment',
        'solar panel installment', 'education fee installment',

        # Integration
        'odoo accounting sync', 'hybrid payment', 'sales order integration',
        'digital signature', 'document management',
    ],
    'price': 69.00,
    'currency': 'USD',
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
    # Odoo only supports pre_init_hook / post_init_hook / uninstall_hook.
    # Upgrade-time setup is handled by versioned scripts under migrations/.
    'post_init_hook': 'post_init_hook',
}

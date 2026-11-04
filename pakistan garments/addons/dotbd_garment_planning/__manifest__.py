{
    'name': 'Garment Manufacturing ERP: Yarn, Knitting, Dyeing, Cutting & Export Planning',
    'version': '19.0.3.70.0',
    'category': 'Manufacturing/Manufacturing',
    'summary': 'Garment and apparel manufacturing ERP for knitwear exporters: yarn requirement, knitting and dyeing subcontracting, Time & Action calendar, cutting reconciliation, costing, packing list and export documents',
    'description': """
Garment manufacturing ERP for knitwear and apparel exporters, built on standard Odoo documents.

Search terms: garment manufacturing, apparel production, textile ERP, knitwear, knitting,
dyeing, yarn requirement, fabric planning, cutting plan, Time and Action calendar, T&A,
BOM costing, subcontracting, dye mill, knitter, sampling, lab dip, fabric roll, GSM,
export packing list, carton, CBM, letter of credit, buyer order, colour and size matrix,
merchandiser, production planning, RMG, sewing, embroidery, printing, wastage.

A confirmed sales order for a garment style (colour x size variants) creates a Garment Plan,
an order project from the Time & Action template, and draft manufacturing orders per variant.
Eight planning stages then create and follow standard documents:

* Yarn & grey fabric: yarn requirement by count and yield, bag rounding, stock check, RFQs,
  fabric BOM, knitting in-house or subcontracted to a knitter
* Time & Action: project tasks with working-day dates, actuals and delay days, Gantt
* Dyeing: approved lab dips, dye-mill subcontracting per colour, shortage, rejection, wastage
* Cutting: colour x size cutting, size-wise consumption, reconciliation, posting to production
* Final BOM: fabric per variant, eight accessory calculation methods, multi-level costing
* Embroidery / printing: optional vendor stage with pieces sent, received and rejected
* Production: standard manufacturing orders, work orders and quality checks
* Packing & export: carton numbering, net and gross weight, CBM, export packing list

Material accountability: yarn bag register against the spinner's standard weight, yarn
allocation to a knitter with expected yield, yarn returns, fabric roll register with GSM,
width and shrinkage tolerance, rejected-goods decisions, nine quality checkpoints.

Management dashboard with an order status board, six charts, sidebar navigation and a
summary PDF. Thirteen roles. Seventeen PDF layouts. International: no country, currency
or tax is hard-coded.

Installing the module installs every required app, switches on the needed settings,
creates starting data and gives users role-based access.
""",
    'author': 'Dot BD Solutions Limited, Rafiur Rahman Rafit',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': [
        # Sales
        'sale_management', 'sale_product_matrix', 'sale_mrp', 'sale_project', 'sale_margin',
        # Purchase
        'purchase_stock', 'purchase_mrp', 'purchase_product_matrix', 'account_3way_match',
        # Inventory & costs
        'stock_landed_costs', 'mrp_landed_costs',
        # Manufacturing & subcontracting
        'mrp_subcontracting_purchase', 'mrp_subcontracting_account', 'mrp_subcontracting_landed_costs',
        'mrp_account_enterprise',
        # Project hub & Time & Action
        'project_enterprise', 'project_mrp_account', 'project_purchase', 'project_stock_account',
        # Quality
        'quality_mrp', 'mrp_subcontracting_quality',
        # Accounting
        'accountant', 'account_reports', 'currency_rate_live',
        # People, contacts, dashboards
        'hr', 'contacts',
        'spreadsheet_dashboard_mrp_account', 'spreadsheet_dashboard_stock',
        'spreadsheet_dashboard_purchase_stock',
    ],
    'data': [
        'security/garment_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/mail_data.xml',
        'data/product_data.xml',
        'data/mrp_workcenter_data.xml',
        'data/project_template_data.xml',
        'data/garment_config_data.xml',
        'data/ir_cron_data.xml',
        'views/garment_masters_views.xml',
        'views/garment_config_views.xml',
        'views/product_views.xml',
        'views/garment_plan_views.xml',
        'views/garment_yarn_views.xml',
        'views/garment_roll_views.xml',
        'views/garment_embroidery_plan_views.xml',
        # before the views that also extend stock.picking: this file defines the garment fields
        # on it, and an upgrade revalidates the whole inherited tree as each file loads
        'views/standard_document_views.xml',
        'views/garment_packing_plan_views.xml',
        'views/garment_rejection_views.xml',
        'views/garment_quality_views.xml',
        'views/garment_bulk_value_views.xml',
        'views/garment_analysis_views.xml',
        'views/garment_yarn_purchase_wizard_views.xml',
        'views/garment_fabric_plan_views.xml',
        'views/garment_dyeing_plan_views.xml',
        'views/garment_cutting_session_views.xml',
        'views/garment_cutting_plan_views.xml',
        'views/garment_final_bom_views.xml',
        'views/project_task_views.xml',
        'views/sale_order_views.xml',
        'views/garment_demo_views.xml',
        'views/res_config_settings_views.xml',
        'report/garment_report_views.xml',
        'report/garment_plan_report.xml',
        'report/sale_order_gsm_report.xml',
        'report/garment_reports.xml',
        'report/garment_yarn_reports.xml',
        'report/garment_roll_reports.xml',
        'report/garment_embroidery_reports.xml',
        'report/garment_packing_reports.xml',
        'report/garment_quality_report.xml',
        'report/garment_analysis_reports_pdf.xml',
        'report/garment_report_line_bindings.xml',
        'report/garment_dashboard_report.xml',
        'views/garment_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dotbd_garment_planning/static/src/dashboard/dashboard.js',
            'dotbd_garment_planning/static/src/dashboard/dashboard.xml',
            'dotbd_garment_planning/static/src/dashboard/dashboard.scss',
        ],
        # the light bundle lists its files one by one, so the dark tokens are simply never in it
        'web.assets_web_dark': [
            'dotbd_garment_planning/static/src/dashboard/dashboard.dark.scss',
        ],
        'web.report_assets_common': ['dotbd_garment_planning/static/src/dashboard/reports.scss'],
    },
    'images': ['static/description/banner.png'],
    'price': 699.00,
    'currency': 'USD',
    'support': 'rafit@dotbdsolutions.com',
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': True,
    'license': 'OPL-1',
}

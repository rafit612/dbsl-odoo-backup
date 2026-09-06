# -*- coding: utf-8 -*-
###############################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited <https://www.dotbdsolutions.com>
#    Author: Rafiur Rahman Rafit <https://rafit.dmanfashion.com>
#    License: OPL-1
#
###############################################################################
{
    'name': 'Global Pharma Regulatory Command Center',
    'version': '19.0.3.0.0',
    'category': 'Manufacturing/Healthcare',
    'summary': 'Global Pharmaceutical Regulatory Workflows — 60+ Countries, Multi-Company, eCTD, SLA',
    'description': """
Global Pharmaceutical Product Proposal Management System — Regulatory Command Center
======================================================================================

Manage complex multi-stage regulatory approval workflows for pharmaceutical products
across 60+ countries and regional blocs. Built for global pharmaceutical manufacturers,
CROs, and regulatory affairs teams.

KEY FEATURES
------------
✅ 60+ Countries & Regional Blocs (FDA, EMA, PMDA, MHRA, TGA, ANVISA, CDSCO, SFDA...)
✅ Multi-Company & Multi-Currency support
✅ Dynamic Workflow Engine with universal 5-gate eCTD pathway
✅ Priority & SLA Tracking (Normal / Important / Urgent / Critical)
✅ Automated Email Notifications on stage transitions
✅ Daily SLA deadline cron with overdue alerts
✅ Stage Approver Validation (only authorized users can advance)
✅ Role-Based Access Control (Admin / Manager / User)
✅ eCTD Module Awareness (Module 1-5 per stage)
✅ Interactive Dashboard (the Regulatory Command Center)
✅ Audit Trail with complete approval history
✅ Advanced Search: 15 filters + 9 Group-By options
✅ Kanban, List, Graph, Pivot views with color-coded SLA status
✅ Demo Data Manager (generate realistic test proposals in one click)

REGULATORY PATHWAYS SUPPORTED
-------------------------------
• Tier 1: US FDA, EU EMA, PMDA, MHRA, Health Canada, TGA, Swissmedic, MFDS...
• Tier 2: CDSCO, ANVISA, NMPA, COFEPRIS, SFDA, SAHPRA, DRAP, DGDA, BPOM...
• Tier 3: ASEAN Joint, GCC, EAC, ECOWAS, SADC, EAEU, Pan-African AMA...
• Tier 4: WHO Reliance pathway for 25+ additional markets

Dot BD Solutions Limited
Website: https://www.dotbdsolutions.com
LinkedIn: https://www.linkedin.com/company/dot-bd-solutions-limited

Developer Credit: Rafiur Rahman Rafit (Technical & Functional Consultant)
Portfolio: https://rafit.dmanfashion.com/
    """,
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'depends': ['base', 'mail', 'hr', 'stock', 'purchase', 'uom'],
    'data': [
        # Security (must be first)
        'security/pharma_proposal_groups.xml',
        'security/pharma_proposal_security.xml',
        'security/ir.model.access.csv',
        # Sequences & Static Data
        'data/ir_sequence_data.xml',
        'data/default_workflows_data.xml',
        'data/country_tier_data.xml',
        'data/mail_templates.xml',
        'data/pharma_cron.xml',
        # Views
        'views/pharma_country_standard_views.xml',
        'views/pharma_workflow_views.xml',
        'views/pharma_stage_views.xml',
        'views/pharma_proposal_views.xml',
        'views/proposal_order_views.xml',
        'views/hr_employee_views.xml',
        'views/hr_department_views.xml',
        'views/purchase_order_views.xml',
        'views/stock_picking_views.xml',
        'views/pharma_proposal_actions.xml',
        'views/pharma_demo_wizard_views.xml',
        'views/pharma_dashboard_action.xml',
        'views/pharma_proposal_menu.xml',
        # Reports
        'report/pharma_proposal_templates.xml',
        'report/pharma_proposal_report.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dbsl_pharma_product_proposal/static/src/css/pharma_backend.css',
            'dbsl_pharma_product_proposal/static/src/css/pharma_dashboard.css',
            'dbsl_pharma_product_proposal/static/src/js/pharma_dashboard.js',
            'dbsl_pharma_product_proposal/static/src/xml/pharma_dashboard.xml',
        ],
    },
    'images': ['static/description/banner.png', 'static/description/icon.png'],

    # Tags for Odoo Apps Store and Custom Clients
    'tags': [
        'pharma', 'pharmaceutical', 'product proposal', 'regulatory affairs',
        'eCTD', 'SLA tracking', 'regulatory workflow', 'FDA', 'EMA', 'PMDA', 
        'MHRA', 'TGA', 'ANVISA', 'CDSCO', 'SFDA', 'multi-company', 'CRO',
        'healthcare', 'medicine', 'regulatory command center', 
        'approval workflow', 'pharmaceutical manufacturing', 'drug approval', 
        'product management', 'quality assurance', 'compliance', 
        'medical', 'odoo', 'management', 'dotbd', 'rafit', 'bangladesh',
        'global regulatory', 'pharmaceutical regulatory', 'workflow engine',
        'dashboard', 'reports', 'audit trail', 'dynamic workflow', 'stage approval',
        'product registration', 'drug registration', 'pharmaceutical workflow',
        'dossier management', 'health canada', 'swissmedic', 'saHPRA', 'NMPA',
        'clinical trials approval', 'medicine launch', 'product lifecycle management',
        'pharma dashboard', 'multi-currency', 'SLA alerts', 'overdue alerts',
        'drug timeline', 'pharmacy proposal', 'product pipeline', 'R&D',
        'research and development', 'drug dossier', 'CTD', 'eCTD format',
        'WHO reliance', 'ASEAN joint', 'EAC', 'ECOWAS', 'SADC', 'EAEU', 'AMA',
        'medication', 'pill', 'syrup', 'capsule', 'injection', 'biologicals', 'vaccines',
        'pharma CRM', 'pharma project management', 'pharma ERP', 'healthcare ERP',
        'odoo pharma', 'odoo 18 pharma', 'odoo healthcare', 'odoo 18 healthcare',
        'product development', 'proposal system', 'global pharma', 'international regulatory',
        'regional blocs', 'COFEPRIS', 'DRAP', 'DGDA', 'BPOM', 'MFDS', 'pharmaceutical software',
        'regulatory submission', 'life sciences', 'biotech', 'clinical research',
        'dossier submission', 'regulatory clearance', 'drug safety', 'pharmacovigilance',
        'regulatory timeline', 'approval gates', 'gate review', 'pharmaceutical industry',
        'medical device', 'medical technology', 'SLA deadline', 'overdue tracking',
        'role-based access control', 'email notifications', 'cron jobs', 'pharmacy management suite',
        'pharmaceutical apps', 'pharmacy database', 'drug launch', 'product release'
    ],

    'license': 'OPL-1',
    'price': 9.99,
    'currency': 'USD',
    'installable': True,
    'auto_install': False,
    'application': True,
}

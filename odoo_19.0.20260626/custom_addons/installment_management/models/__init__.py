# -*- coding: utf-8 -*-

from . import res_company  # per-company accounting configuration (v19.0.2.1.94)
from . import res_config_settings
from . import estate_map  # interactive plot / flat map (v19.0.2.1.95)
from . import project_type  # Project category dictionary
from . import project_project  # Phase A: Project pivot
from . import product_template  # Investment / royalty tab on product
from . import product_selling_price_history
from . import company_earning  # Company earning log per product sale
from . import installment_interest_rate
from . import installment_payment_type
from . import installment_payment_type_share
from . import installment_payment_min_max_rule
from . import installment_plan
from . import installment_plan_line
from . import commission_structure_snapshot  # Frozen commission cascade per plan
from . import installment_schedule
from . import installment_payment_hybrid  # Phase 3: Hybrid payment integration
from . import installment_payment_term  # Phase 4: Payment terms integration
from . import installment_schedule_reminder  # Phase 4: Payment reminders
from . import portal_wizard  # Phase 4: Portal wizard SMS integration
from . import sale_order
from . import account_journal  # is_mfs flag (bKash/Nagad/Rocket/Upay/Bangla QR)
from . import account_move
from . import installment_payment_receipt
from . import installment_payment_refund
from . import installment_penalty_config
from . import res_partner
from . import maryland_api_sync  # On-demand mother-software API lookup (contact + project)
from . import maryland_collection_sync  # Invoice/voucher-keyed lookup (investment creation)
from . import installment_sms_log
from . import installment_sms_template
from . import commission_config
from . import commission_rate
from . import commission_record
from . import commission_withdrawal
from . import commission_dashboard
from . import hr_job
from . import hr_employee
from . import hr_employee_hierarchy_level
from . import commission_target
from . import customer_classification
# Phase B: Multi-stream MLM commission
from . import designation_commission_rule
from . import designation_commission_line
from . import designation_sb_rule  # Special Bonus rate per (designation x project)
from . import mlm_commission_engine
# Phase C: Promotion engine
from . import promotion_rule
from . import promotion_log
# Phase D: Investment core
from . import investment_tier
from . import investment_royalty_rate
from . import investment_record
from . import royalty_config
from . import investment_royalty_line
from . import investment_royalty_withdrawal
from . import investment_transfer
from . import investment_amount_split  # Company/Agency/Commission split per funded investment
from . import investment_incharge_pool  # Frozen unallocated in-charge liability + later allocation audit
from . import investment_commission_structure  # Frozen commission cascade per investment
from . import investment_renewal_line  # Yearly renewal-commission schedule per investment
from . import designation_commission_year_rate  # Legacy per-year rates (upgrade compatibility)
from . import incharge_line  # In-charge year rates + per-record in-charge lines
from . import sb_line  # Special Bonus eligible candidates (frozen) + per-record recipients
from . import commission_balance_adjustment  # Employee commission balance adjustments (loans/bonuses/etc.)
# Phase Next: Resale / transfer audit
from . import installment_plan_transfer
from . import notification_engine
from . import ir_actions_report

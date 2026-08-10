# Base Configuration & Extensions
from . import res_config_settings
from . import bangladesh_location
from . import res_partner_extension
from . import res_user
from . import product_template_extension

# Core Hospital Models
from . import patient
from . import medical_service_package  # RENAMED from service_package
from . import appointment
from . import appointment_fee
from . import appointment_monitor

# Medical & Treatment
from . import hospital_treatment
from . import hospital_medical_history
from . import hospital_doctor_note
from . import hospital_medication_plan
from . import medication_plan_line
from . import hospital_medical_line
from . import hospital_doctor_medicine
from . import hospital_medicine_master
from . import medicine_master_simple
from . import medicinemaster
from . import indication_master
from . import doctor_medicine_database
from . import pharma_medicine_database

# Vital Signs & Skin/Hair
from . import hospital_vital_sign
from . import vital_images
from . import skin_concern
from . import skin_vital
from . import hair_transplant_vital
from . import ht_medical_line
from . import ht_medical_prescription
from . import ht_treatment_line
from . import hospital_Test_Type

# ICU & Surgery
from . import icu_bed
from . import icu_booking
from . import icu_medication_plan
from . import hospital_icu_booking_line
from . import surgery_schedule

# Billing & Sales
from . import medicalbill
from . import medicalbill_line
from . import sale_order_extension
from . import sale_advance_payment_inv_extension
from . import commission_product_sale
from . import commission_product_analytics
from . import discount_system
from . import payment_cancellation_tracking
from . import sale_report

# Marketing & SMS
from . import marketing_campaign
from . import marketing_csv_import
from . import mutho_sms_service
from . import whatsapp_service
from . import crm_lead_extension
from . import crm_sms_integration
from . import sms_send_wizard

# Wizards
from . import cancel_payment_wizard
from . import account_move_extension
from . import commission_partial_return_wizard
from . import commission_refund_wizard
from . import medicine_import_wizard
from . import medicine_batch_import_wizard
from . import medicine_simple_batch_import
from . import product_return_wizard

# Security & Access
from . import ip_access_restriction
from . import cs_login_audit
from . import cs_res_users
from . import menu_visibility
from . import user_activity_log

# Portals & Dashboards
from . import reception_dashboard
from . import hospital_admin_dashboard
from . import kiosk_display
from . import doctor_login
from . import reception_login
from . import medical_billing_login
from . import icu_bed_login

# Extensions
from . import stock_picking_extension
from . import hospital_export_settings

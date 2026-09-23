# -*- coding: utf-8 -*-
# FILE: models/__init__.py

# Core Models - Load First
from . import res_user
from . import res_partner
from . import res_partner_extension
from . import cs_res_users

# Patient and Basic Records
from . import patient
# Bangladesh location model removed - module is now international
# from . import bangladesh_location
from . import hospital_Test_Type
from . import skin_concern

# Appointments
from . import appointment
from . import appointment_fee
from . import appointment_monitor

# Vitals and Medical Records
from . import hospital_vital_sign
from . import skin_vital
from . import hair_transplant_vital
from . import vital_images
from . import hospital_medical_history

# Treatments and Prescriptions
from . import hospital_treatment
from . import hospital_doctor_note
from . import ht_medical_prescription

# Medicine Management
from . import hospital_medicine_master
from . import hospital_medical_line
from . import ht_medical_line
from . import ht_treatment_line
from . import hospital_doctor_medicine
from . import doctor_medicine_database
from . import medicine_master_simple
from . import indication_master
from . import medicine_import_wizard
from . import medicine_batch_import_wizard
from . import medicine_simple_batch_import
from . import pharma_medicine_database

# ICU Management
from . import icu_bed
from . import icu_booking
from . import icu_bed_login
from . import hospital_icu_booking_line
from . import hospital_medication_plan
from . import icu_medication_plan
from . import medication_plan_line

# Billing
from . import medicalbill
from . import medicinemaster
from . import medicalbill_line
from . import medical_billing_login

# Service Packages and Bookings
from . import service_package
from . import discount_system

# User Activity and Security
from . import user_activity_log
from . import cs_login_audit
from . import ip_access_restriction

# Dashboard and UI
from . import reception_dashboard
from . import kiosk_display
from . import ir_ui_menu
from . import menu_visibility

# Communication Services
from . import whatsapp_service
from . import mutho_sms_service
from . import sms_send_wizard

# Marketing and CRM
from . import marketing_campaign
from . import marketing_csv_import
from . import crm_sms_integration
from . import crm_lead_extension

# Payment and Cancellation
from . import cancel_payment_wizard
from . import payment_cancellation_tracking

# Commission Management
from . import commission_product_sale
from . import product_template_extension
from . import commission_refund_wizard
from . import commission_partial_return_wizard
from . import commission_product_analytics
from . import product_return_wizard

# Login Management
from . import doctor_login
from . import reception_login

# Surgery Schedule
from . import surgery_schedule

# Export Settings - Temporarily disabled
# from . import hospital_export_settings

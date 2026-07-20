# -*- coding: utf-8 -*-
# models/user_activity_log.py - User Activity Tracking System

from odoo import models, fields, api, tools
from datetime import datetime


class UserActivityLog(models.Model):
    _name = 'hospital.user.activity.log'
    _description = 'User Activity Log'
    _order = 'create_date desc'
    _rec_name = 'display_name'

    # Basic Info
    user_id = fields.Many2one('res.users', string='User', required=True, index=True)
    activity_type = fields.Selection([
        ('registration', 'Patient Registration'),
        ('appointment', 'Appointment Creation'),
        ('appointment_fee', 'Appointment Fee'),
        ('service_booking', 'Service Booking'),
        ('session_payment', 'Session Payment'),
        ('prescription', 'Medical Prescription'),
        ('prescription_update', 'Prescription Update'),
        ('prescription_delete', 'Prescription Delete'),
        ('skin_vital', 'Skin Vital Assessment'),
        ('skin_vital_update', 'Skin Vital Update'),
        ('hair_vital', 'Hair Transplant Vital'),
        ('hair_vital_update', 'Hair Vital Update'),
        ('vital_assessment', 'General Vital Assessment'),
        ('sms_sent', 'SMS Sent'),
        ('whatsapp_sent', 'WhatsApp Sent'),
        ('login', 'User Login'),
        ('opportunity', 'CRM Opportunity'),
        ('contact_update', 'Contact Update'),
        ('other', 'Other Activity')
    ], string='Activity Type', required=True, index=True)
    
    # Related Records
    patient_id = fields.Many2one('hospital.patient', string='Patient')
    appointment_id = fields.Many2one('hospital.appointment', string='Appointment')
    appointment_fee_id = fields.Many2one('hospital.appointment.fee', string='Appointment Fee')
    service_booking_id = fields.Many2one('hospital.service.booking', string='Service Booking')
    session_payment_id = fields.Many2one('hospital.service.session.payment', string='Session Payment')
    prescription_id = fields.Many2one('hospital.medical.history', string='Prescription')
    skin_vital_id = fields.Many2one('hospital.skin.vital', string='Skin Vital')
    hair_vital_id = fields.Many2one('hospital.hair.transplant.vital', string='Hair Transplant Vital')
    opportunity_id = fields.Many2one('crm.lead', string='Opportunity')
    
    # Activity Details
    description = fields.Text(string='Description')
    amount = fields.Float(string='Amount', help='For financial activities')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='completed')
    
    # Computed Fields
    display_name = fields.Char(string='Activity', compute='_compute_display_name', store=True)
    patient_name = fields.Char(string='Patient Name', related='patient_id.name', store=True)
    user_name = fields.Char(string='User Name', related='user_id.name', store=True)
    
    # Date Fields
    activity_date = fields.Date(string='Activity Date', default=fields.Date.today, index=True)
    activity_time = fields.Datetime(string='Activity Time', default=fields.Datetime.now, index=True)
    
    # Enhanced Login/Audit Tracking (Integrated from cs_login_audit_log)
    ip_address = fields.Char(string='IP Address')
    user_agent = fields.Text(string='User Agent')
    location_info = fields.Char(string='Location Info')
    session_id = fields.Char(string='Session ID')
    
    # Advanced Audit Fields
    login_email = fields.Char(string='Login Email')
    company_name = fields.Char(string='Company Name')
    db_name = fields.Char(string='Database Name')
    lang = fields.Char(string='Language')
    tz = fields.Char(string='Timezone')
    is_admin = fields.Boolean(string='Is Admin')
    device_type = fields.Char(string='Device Type')
    browser = fields.Char(string='Browser')
    os = fields.Char(string='Operating System')
    browser_version = fields.Char(string='Browser Version')
    os_version = fields.Char(string='OS Version')

    @api.depends('activity_type', 'patient_id', 'amount', 'user_id')
    def _compute_display_name(self):
        for record in self:
            activity_name = dict(record._fields['activity_type'].selection)[record.activity_type]
            if record.patient_id:
                if record.amount:
                    record.display_name = f"{activity_name} - {record.patient_id.name} ({record.currency_id.symbol}{record.amount:,.2f})"
                else:
                    record.display_name = f"{activity_name} - {record.patient_id.name}"
            else:
                record.display_name = f"{activity_name} by {record.user_id.name}"

    @api.model
    def log_activity(self, user_id, activity_type, patient_id=None, amount=0.0, description=None, **kwargs):
        """
        Central method to log user activities
        """
        values = {
            'user_id': user_id,
            'activity_type': activity_type,
            'patient_id': patient_id,
            'amount': amount,
            'description': description,
        }
        
        # Add related record IDs if provided
        allowed_fields = [
            'appointment_id', 'appointment_fee_id', 'service_booking_id', 'session_payment_id', 
            'prescription_id', 'skin_vital_id', 'hair_vital_id', 'opportunity_id',
            'ip_address', 'user_agent', 'location_info', 'session_id',
            'login_email', 'company_name', 'db_name', 'lang', 'tz', 'is_admin',
            'device_type', 'browser', 'os', 'browser_version', 'os_version'
        ]
        
        for key, value in kwargs.items():
            if key in allowed_fields and value:
                values[key] = value
        
        return self.create(values)

    @api.model
    def log_login(self, user_id, ip_address=None, user_agent=None, location_info=None, session_id=None, 
                  device_type=None, browser=None, os=None, browser_version=None, os_version=None, 
                  login_email=None, company_name=None, db_name=None, lang=None, tz=None, is_admin=False):
        """
        Enhanced login logging with comprehensive audit trail
        Integrated features from cs_login_audit_log module
        """
        return self.log_activity(
            user_id=user_id,
            activity_type='login',
            description=f"User logged into the system from {location_info or ip_address or 'Unknown location'} using {device_type or 'Unknown device'}",
            ip_address=ip_address,
            user_agent=user_agent,
            location_info=location_info,
            session_id=session_id,
            login_email=login_email,
            company_name=company_name,
            db_name=db_name,
            lang=lang,
            tz=tz,
            is_admin=is_admin,
            device_type=device_type,
            browser=browser,
            os=os,
            browser_version=browser_version,
            os_version=os_version
        )


class UserActivitySummary(models.Model):
    _name = 'hospital.user.activity.summary'
    _description = 'User Activity Summary'
    _auto = False  # This is a view, not a table

    user_id = fields.Many2one('res.users', string='User')
    user_name = fields.Char(string='User Name')
    activity_type = fields.Selection([
        ('registration', 'Patient Registration'),
        ('appointment', 'Appointment Creation'),
        ('appointment_fee', 'Appointment Fee'),
        ('service_booking', 'Service Booking'),
        ('session_payment', 'Session Payment'),
        ('prescription', 'Medical Prescription'),
        ('prescription_update', 'Prescription Update'),
        ('prescription_delete', 'Prescription Delete'),
        ('skin_vital', 'Skin Vital Assessment'),
        ('skin_vital_update', 'Skin Vital Update'),
        ('hair_vital', 'Hair Transplant Vital'),
        ('hair_vital_update', 'Hair Vital Update'),
        ('vital_assessment', 'General Vital Assessment'),
        ('sms_sent', 'SMS Sent'),
        ('whatsapp_sent', 'WhatsApp Sent'),
        ('login', 'User Login'),
        ('opportunity', 'CRM Opportunity'),
        ('contact_update', 'Contact Update'),
        ('other', 'Other Activity')
    ], string='Activity Type')
    
    activity_date = fields.Date(string='Date')
    activity_count = fields.Integer(string='Count')
    total_amount = fields.Float(string='Total Amount')
    avg_amount = fields.Float(string='Average Amount')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute('''
            CREATE OR REPLACE VIEW %s AS (
                SELECT 
                    ROW_NUMBER() OVER (ORDER BY user_id, activity_date, activity_type) AS id,
                    user_id,
                    (SELECT p.name FROM res_users u LEFT JOIN res_partner p ON u.partner_id = p.id WHERE u.id = log.user_id) AS user_name,
                    activity_type,
                    activity_date,
                    COUNT(*) AS activity_count,
                    SUM(amount) AS total_amount,
                    AVG(amount) AS avg_amount
                FROM hospital_user_activity_log log
                GROUP BY user_id, activity_type, activity_date
                ORDER BY activity_date DESC, user_id
            )
        ''' % self._table)
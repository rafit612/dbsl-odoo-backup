# -*- coding: utf-8 -*-
from odoo import api, SUPERUSER_ID
from datetime import datetime, timedelta

def post_init_hook(env):
    """Create cron job for employee birthday notification"""
    cron_jobs = [
        {
            'name': 'Employees: Birthday Wishes Notification (12 AM)',
            'model': 'hr.employee',
            'method': 'send_birthday_notification',
            'interval': 1,
            'type': 'days',
            'nextcall_hour': 0,
        },
        {
            'name': 'Contacts: Birthday Wishes Notification (12 AM)',
            'model': 'res.partner',
            'method': 'send_birthday_notification',
            'interval': 1,
            'type': 'days',
            'nextcall_hour': 0,
        },
        {
            'name': 'Admins: Birthday Alert Notification (10 AM)',
            'model': 'hr.employee',
            'method': 'send_admin_birthday_alerts',
            'interval': 1,
            'type': 'days',
            'nextcall_hour': 10,
        }
    ]

    for job in cron_jobs:
        model = env['ir.model'].search([('model', '=', job['model'])], limit=1)
        if not model:
            continue
            
        # Check if cron already exists
        existing_cron = env['ir.cron'].search([
            ('name', '=', job['name']),
            ('model_id', '=', model.id)
        ], limit=1)
        
        if not existing_cron:
            nextcall = (datetime.now() + timedelta(days=1)).replace(hour=job['nextcall_hour'], minute=0, second=0, microsecond=0)
            env['ir.cron'].create({
                'name': job['name'],
                'model_id': model.id,
                'state': 'code',
                'code': f"model.{job['method']}()",
                'interval_number': job['interval'],
                'interval_type': job['type'],
                'nextcall': nextcall,
            })

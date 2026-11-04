# # -*- coding: utf-8 -*-
# ##############################################################################
# #
# #    OpenERP, Open Source Management Solution
# #    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
# #
# #    For Module Support : devintelle@gmail.com  or Skype : devintelle
# #
# ##############################################################################




# from odoo.addons.portal.controllers.portal import CustomerPortal

from odoo.exceptions import AccessError, MissingError
from odoo.http import request
from odoo import fields, http, _
# from odoo.addons.portal.controllers.mail import _message_post_helper
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager, get_records_pager
# from odoo.osv import expression
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
from datetime import timedelta
from odoo.tools import groupby as groupbyelem,get_lang
from operator import itemgetter
# from odoo.osv.expression import OR
from collections import OrderedDict
import werkzeug
import pytz
from odoo.tools.safe_eval import safe_eval
from pytz import timezone, UTC
import logging
from odoo import http
from odoo.http import request
from odoo.fields import Domain


_logger = logging.getLogger(__name__)


class AttendancePortals(CustomerPortal):
    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        hr_attend = request.env['hr.attendance'].sudo()
        
        partnre_id = request.env.user.partner_id.id
        employee = self.env['hr.employee'].sudo().search([('work_contact_id', '=', partnre_id)], limit=1) 
        
        
        atten_count = hr_attend.search_count([
            ('employee_id', '=', employee.id)]
        )
        values['attendance'] = 1
        return values
    
    
    @http.route(
        ['/my/services/attendance',
        '/my/services/attendance/page/<int:page>'],
        type='http', auth="user", website=True
    )
    def portal_attendance_home(self, page=1, filterby='all',
                            groupby='none', **kw):
        partnre_id = request.env.user.partner_id.id
        employee = self.env['hr.employee'].sudo().search([('work_contact_id', '=', partnre_id)], limit=1) 

        if not employee:
            return request.redirect('/my')

        attendance_obj = request.env['hr.attendance'].sudo()

        print("=================employee==================",employee)
        attendance_domain = [
            ('employee_id', '=', employee.id)
        ]

        today = fields.Date.today()

        searchbar_filters = {
            'all': {'label': _('All'), 'domain': []},
            'today': {
                'label': _('Today'),
                'domain': [
                    ('check_in', '>=', f'{today} 00:00:00'),
                    ('check_in', '<=', f'{today} 23:59:59')
                ]
            },
            'month': {
                'label': _('This Month'),
                'domain': [
                    ('check_in', '>=', today.replace(day=1)),
                ]
            },
        }

        # Apply filter
        filterby = filterby or 'all'
        attendance_domain += searchbar_filters[filterby]['domain']

        # Pagination
        attendance_per_page = 10

        attendance_count = attendance_obj.search_count(attendance_domain)

        pager = portal_pager(
            url="/my/services/attendance",
            url_args={'filterby': filterby},
            total=attendance_count,
            page=page,
            step=attendance_per_page,
        )

        attendance_records = attendance_obj.search(
            attendance_domain,
            limit=attendance_per_page,
            offset=pager['offset'],
            order='check_in desc'
        )

        _logger.info("Attendance Records: %s", attendance_records)

        user_tz = pytz.timezone(request.env.user.tz or 'UTC')

        def convert_to_user_tz(dt, user_tz):
            if dt:
                if dt.tzinfo is None:
                    dt = UTC.localize(dt)  # make it timezone-aware
                return dt.astimezone(user_tz).strftime('%d %B %Y %H:%M:%S')
            return ''
        
        attendance_data = []

        for record in attendance_records:
            attendance_data.append({
                'record': record,
                'check_in': convert_to_user_tz(record.check_in, user_tz),
                'check_out': convert_to_user_tz(record.check_out, user_tz),
            })

        values = {
            'attendance_ids': attendance_records,
            'attendance_data':attendance_data,
            'pager': pager,
            'searchbar_filters': searchbar_filters,
            'filterby': filterby,
            'attendance_list': True,
            'default_url': '/my/services/attendance',
        }

        # Ensure the template ID is correct
        return request.render(
            "dev_bi_attendance_portal.attendance_template_id",  # Replace with the correct template ID if needed
            values
        )

    @http.route('/my/services/attendance/<int:attendance_id>/view', type='http', auth='user', website=True)
    def portal_attendance_detail(self, attendance_id, **kwargs):
        attendance = request.env['hr.attendance'].sudo().browse(attendance_id)

        if not attendance.exists():
            return request.not_found()

        values={
            'attendance': attendance, 
            'attendance_form':True
        }
        return request.render('dev_bi_attendance_portal.attendance_template_id',values)

    @http.route(['/my/services/attendance/create'], type='http', auth='user', website=True)
    def portal_attendance_create(self):
        values = {
            'create_attendance_form': True,
        }
        return request.render("dev_employees_self_services.portal_my_services", values)

	
    @http.route(['/my/services/attendance/create/submit'], type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def portal_attendance_create_submit(self, **post):
        
        partnre_id = request.env.user.partner_id.id
        employee = self.env['hr.employee'].sudo().search([('work_contact_id', '=', partnre_id)], limit=1)

        request.env['hr.attendance'].sudo().create({
            'employee_id':employee.id,
            'check_in': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            
        })
        return request.redirect('/my/services/attendance')
    
    @http.route('/my/attendance/check_out/<int:attendance_id>', type='http', auth="user", website=True)
    def check_out_attendance(self, attendance_id, **kwargs):
        
        
        partnre_id = request.env.user.partner_id.id
        employee = self.env['hr.employee'].sudo().search([('work_contact_id', '=', partnre_id)], limit=1)
        
        
        # Get the attendance record
        attendance = request.env['hr.attendance'].sudo().search([
            ('id', '=', attendance_id),
            # ('employee_id.user_id', '=', request.env.user.id),
            ('employee_id','=',employee.id),
            ('check_out', '=', False)  # Ensure check_out is False (not checked out yet)
        ])

        
        if attendance:  # Only proceed if an active attendance record is found
            # tz = pytz.timezone(attendance.employee_id.tz or 'UTC')
            check_out_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            attendance.write({
                'check_out': check_out_time
            })
            
            # Recompute worked hours (if needed)
            attendance._compute_worked_hours()
        
        return request.redirect('/my/services/attendance')

# -*- coding: utf-8 -*-





















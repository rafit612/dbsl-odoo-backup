# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import fields, models, api, _
from odoo.exceptions import ValidationError
from datetime import datetime

class PurchaseRequest(models.Model):
    _name = 'purchase.request'
    _inherit = ['mail.thread']
    _description = 'Purchase Request of an Employee'

    def _get_default_employee(self):
        return self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1) or False

    def _get_default_manager(self):
        return self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1).department_id.manager_id or False

    def _get_default_company(self):
        return self.env.user.company_id or False

    @api.model
    def create(self, vals_list):
        # Loop through each dict in vals_list
        for vals in vals_list:
            vals['name'] = self.env['ir.sequence'].next_by_code('purchase.request') or 'New'
        return super(PurchaseRequest, self).create(vals_list)


    @api.onchange('manager_id', 'employee_id')
    def onchange_manager_id(self):
        if not self.employee_id:
            raise ValidationError(_('''Please Select Employee'''))
        if self.manager_id:
            if self.employee_id and self.employee_id.department_id:
            
                if self.employee_id.department_id.manager_id:
                    if self.manager_id.id != self.employee_id.department_id.manager_id.id:
                        raise ValidationError(_(''''%s' is not Manager of '%s\'s' Department''') %
                                              (self.manager_id.name,
                                               self.employee_id.name))
                else:
                    raise ValidationError(_('''Department of '%s' has no Manager''') %
                                          (self.employee_id.name))
            else:
                raise ValidationError(_(''''%s' has no Department''') % (self.employee_id.name))

    def view_purchase_orders(self):
        orders = []
        for line in self.product_ids:
            if line.purchase_id:
                orders.append(line.purchase_id.id)
        if orders:
            tree_id = self.env.ref('purchase.purchase_order_tree').id
            form_id = self.env.ref('purchase.purchase_order_form').id
            if len(orders) == 1:
                return {'name': 'Request for Quotation',
                        'type': 'ir.actions.act_window',
                        'view_type': 'form',
                        'view_mode': 'form',
                        'res_model': 'purchase.order',
                        'views': [(form_id, 'form')],
                        'target': 'current',
                        'res_id': int(orders[0])
                        }
            if len(orders) > 1:
                return {'name': 'Requests for Quotation',
                        'type': 'ir.actions.act_window',
                        'view_type': 'form',
                        'view_mode': 'list, form',
                        'res_model': 'purchase.order',
                        'views': [(tree_id, 'list'), (form_id, 'form')],
                        'target': 'current',
                        'domain': [('id', 'in', orders)]
                        }
        else:
            raise ValidationError(_('''There are no Purchase Orders from this Request'''))

    def _make_url(self, record_id, model_name, menu_id, action_id):
        ir_param = self.env['ir.config_parameter']
        base_url = ir_param.sudo().get_param('web.base.url')
        if base_url:
            base_url += \
                '/web?#id=%s&view_type=form&model=%s&menu_id=%s&action=%s' \
                % (record_id, model_name, menu_id, action_id)
        return base_url

    def send_requesting_email(self, request_user, approve_manager):
        print ("caca==========",self)
        print ("request_user==aaaaaaaa=======",request_user , approve_manager )
        if request_user and approve_manager:
            print ("request_user=====ii=====",request_user , approve_manager )
            request_user_email = ''
            approve_manager_email = ''
            if request_user.partner_id and request_user.partner_id.email:
                request_user_email = request_user.partner_id.email
            if approve_manager.partner_id and approve_manager.partner_id.email:
                approve_manager_email = approve_manager.partner_id.email
            
            if request_user_email and approve_manager_email:
                menu_id = self.env.ref('dev_garage_management.sub_menu_purchase_request')
                action_id = self.env.ref('dev_employee_purchase_request.action_purchase_request')
                url = self._make_url(self.id, self._name, menu_id.id, action_id.id)
                email_body = ''' <span style='font-style: 16px;font-weight: \
                bold;'>Dear, %s</span>''' % (approve_manager.name) + ''' <br/><br/>''' \
                             + ''' <span style='font-style: 14px;'>Purchase \
                             Request <span style='font-weight: bold;'>%s</span>\
                              from <span style='font-weight: bold;'>%s</span> \
                              is waiting for your approval\
                              </span>''' % (self.name, request_user.name) + \
                             ''' <br/>''' + '''<span style='font-style: 14px;'>\
                             Please, access it from the below button </span> \
                             <div style="margin-top:40px;"> <a href="''' \
                             + url + '''" style="background-color:\
                             #1abc9c; padding: 20px; text-decoration: none;\
                              color: #fff; border-radius: 5px; font-size: 16px;\
                              "class="o_default_snippet_text">View Request</a>\
                              </div><br/><br/>'''
                subject = 'Purchase Request ' + self.name + ' is waiting for your approval'
                email_id = self.env['mail.mail'].create(
                    {'subject': subject,
                     'email_from': request_user_email,
                     'email_to': approve_manager_email,
                     'message_type': 'email',
                     'body_html': email_body,
                     })
                email_id.send()

    def send_request_approved_email(self, request_user, approve_manager):
        if request_user and approve_manager:
            request_user_email = ''
            approve_manager_email = ''
            if request_user.partner_id and request_user.partner_id.email:
                request_user_email = request_user.partner_id.email
            if approve_manager.partner_id and approve_manager.partner_id.email:
                approve_manager_email = approve_manager.partner_id.email
            if request_user_email and approve_manager_email:
                menu_id = self.env.ref('dev_employee_purchase_request.sub_menu_purchase_request')
                action_id = self.env.ref('dev_employee_purchase_request.action_purchase_request')
                url = self._make_url(self.id, self._name, menu_id.id, action_id.id)
                email_body = ''' <span style='font-style: 16px;font-weight: \
                bold;'>Dear, %s</span>''' % (request_user.name) + ''' <br/><br/>''' \
                             + ''' <span style='font-style: 14px;'>Your \
                             Purchase Request <span style='font-weight: bold;'>%s</span>\
                              is approved by <span style='font-weight: bold;'>%s</span> \
                              </span>''' % (self.name, approve_manager.name) + \
                             ''' <br/>''' + '''<span style='font-style: 14px;'>\
                             You can access it from the below button </span> \
                             <div style="margin-top:40px;"> <a href="''' \
                             + url + '''" style="background-color:\
                             #1abc9c; padding: 20px; text-decoration: none;\
                              color: #fff; border-radius: 5px; font-size: 16px;\
                              "class="o_default_snippet_text">View Request</a>\
                              </div><br/><br/>'''
                subject = 'Purchase Request ' + self.name + ' is Approved'
                email_id = self.env['mail.mail'].create(
                    {'subject': subject,
                     'email_from': approve_manager_email,
                     'email_to': request_user_email,
                     'message_type': 'email',
                     'body_html': email_body,
                     })
                email_id.send()

    def submit_request(self):
        request_user = False
        approve_manager = False
        if not self.manager_id:
            raise ValidationError(_('''Please Select Manager'''))
        # if not self.user_id:
        #     raise ValidationError(_('''Please Select Responsible'''))
        if not self.deadline:
            raise ValidationError(_('''Please Select Deadline'''))
        if self.employee_id and self.employee_id.user_id:
            request_user = self.employee_id.user_id
        if self.manager_id.user_id and self.manager_id.user_id:
            approve_manager = self.manager_id.user_id
        self.send_requesting_email(request_user, approve_manager)
        self.state = 'department_approval'

    def department_manager_approves_request(self):
        request_user = False
        approve_manager = False
        
        self.state = 'approved'
        self.department_approval_user_id = self.env.user
        now = datetime.strptime(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                    "%Y-%m-%d %H:%M:%S")
        self.department_approval_on = now
        
        
#        if self.employee_id and self.employee_id.user_id:
#            request_user = self.employee_id.user_id
#        if self.env.user:
#            approve_manager = self.env.user
#        self.send_request_approved_email(request_user, approve_manager)
#        group_id = self.env.ref('hr.group_hr_manager')
#        if group_id.user_ids:
#            for user in group_id.user_ids:
#                if user.partner_id:
#                    self.send_requesting_email(request_user, user)
#        self.state = 'hr_approval'
#        if self.state == 'hr_approval':
#            self.department_approval_user_id = self.env.user
#            now = datetime.strptime(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
#                                    "%Y-%m-%d %H:%M:%S")
#            self.department_approval_on = now

    def hr_manager_approves_request(self):
        request_user = False
        approve_manager = False
        if self.employee_id and self.employee_id.user_id:
            request_user = self.employee_id.user_id
        if self.env.user:
            approve_manager = self.env.user
        self.send_request_approved_email(request_user, approve_manager)
        self.state = 'approved'
        if self.state == 'approved':
            self.hr_approval_user_id = self.env.user
            now = datetime.strptime(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                    "%Y-%m-%d %H:%M:%S")
            self.hr_approval_on = now

    def create_purchase_order(self):
        if not self.product_ids:
            raise ValidationError(_('''Please add some products'''))
        product_lines = []
        # for product in self.product_ids:
        #     product_lines.append(product..id)
        # if not product_lines:
        #     raise ValidationError(_('''Request for Quotation already exists for all the Products'''))
#        form_id = self.env.ref('dev_employee_purchase_request.form_create_purchase').id
        wiz_id = self.env['po.create.wizard'].create({})
        return {'name': 'Create Request for Quotation',
                'type': 'ir.actions.act_window',
                'view_type': 'form',
                'view_mode': 'form',
                'res_model': 'po.create.wizard',
                'res_id': wiz_id.id,
                'target': 'new'}

    def department_manager_status(self):
        for record in self:
            if record.employee_id and record.employee_id.department_id and record.employee_id.department_id.manager_id and record.employee_id.department_id.manager_id.user_id:
                if record.env.user == record.employee_id.department_id.manager_id.user_id:
                    record.is_department_manager = True
                else:
                    record.is_department_manager = False
            else:
                record.is_department_manager = False

    def hr_manager_status(self):
        for record in self:
            if record.env.user.has_group('hr.group_hr_manager'):
                record.is_hr_manager = True
            else:
                record.is_hr_manager = False

    name = fields.Char(string='Sequence', required=True, readonly=True, copy=False, default='New')
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True,
                                  default=_get_default_employee, tracking=True)
    user_id = fields.Many2one('res.users', string='Responsible', tracking=True)
    manager_id = fields.Many2one('hr.employee', string='Department Manager',
                                  tracking=True, default=_get_default_manager,)
    company_id = fields.Many2one('res.company', string='Company', default=_get_default_company,
                                 tracking=True)
    date = fields.Date(string='Date', required=True, tracking=True)
    deadline = fields.Date(string='Deadline', tracking=True)
    product_ids = fields.One2many('purchase.request.products', 'purchase_request_id', string='Products')
    notes = fields.Text(string='Notes')
    state = fields.Selection(selection=[('draft', 'Draft'),
                                        ('department_approval', 'To Department Approval'),
                                        ('hr_approval', 'To HR Approval'),
                                        ('approved', 'Approved'),
                                        ('purchase_created', 'Purchase Created')],
                             string='State', default='draft', tracking=True)
    department_approval_user_id = fields.Many2one('res.users', string='Department Approval By', readonly=True, copy=False)
    department_approval_on = fields.Datetime(string='Department Approval On', readonly=True, copy=False)
    hr_approval_user_id = fields.Many2one('res.users', string='HR Approval By', readonly=True, copy=False)
    hr_approval_on = fields.Datetime(string='HR Approval On', readonly=True, copy=False)
    is_department_manager = fields.Boolean(string='Is Department Manager', compute='department_manager_status', copy=False)
    is_hr_manager = fields.Boolean(string='Is HR Manager', compute='hr_manager_status', copy=False)
    task_id = fields.Many2one('project.task', string='Task')
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle')
    

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:

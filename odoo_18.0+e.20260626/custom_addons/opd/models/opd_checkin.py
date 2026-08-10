from odoo import api, fields, models, _
from datetime import datetime
import pytz
from odoo.exceptions import ValidationError
from psycopg2 import IntegrityError


class OpdCheckin(models.Model):
    _name = "opd.checkin"
    _description = "OPD Checkin"

    name = fields.Char("Ticket No", default=lambda self: _('New'), copy=False, readonly=True)
    client_id = fields.Many2one("res.partner",string="Client Name")
    consultant_id = fields.Many2one("hr.employee",string="Consultant")
    checkin_slot_id = fields.Many2one("opd.checkin.slot",string="Time Slot")
    checkin_date = fields.Date("Checkin Date", default=datetime.today())
    
    checkin_time = fields.Char('Checkin Time')
    states = fields.Selection([
        ('checkin', 'Checkin'),
        ('inprogress', 'In Progress'),
        ('completed', 'Completed'),
        ('canceled', 'Cancelled'),
    ], required=True, default='checkin')
    refid = fields.Integer('Ref ID')

    _sql_constraints = [
        ('unique_consultant_id_checkin_slot_id_checkin_date', 'unique(consultant_id, checkin_slot_id, checkin_date)',
         'Already an appointent set!')
    ]

    @api.constrains('consultant_id', 'checkin_slot_id','checkin_date')
    def _check_name_mobile_unique(self):
       for record in self:
           if self.search_count([('consultant_id', '=', record.consultant_id.id), 
                                 ('checkin_slot_id', '=', record.checkin_slot_id.id), 
                                 ('checkin_date', '=', record.checkin_date), 
                                 ('id', '!=', record.id)]) > 0:
               raise ValidationError('Already an appointent set, Please change time slot!')
       

    
    @api.model_create_multi
    def create(self, vals_list):
        
            for record in self:
                if self.search_count([('consultant_id', '=', record.consultant_id.id), 
                    ('checkin_slot_id', '=', record.checkin_slot_id.id), 
                    ('checkin_date', '=', record.checkin_date), 
                    ('id', '!=', record.id)]) > 0:
                    raise ValidationError('Already an appointent set, Please change time slot!')
            for vals in vals_list:
                if vals.get('name', _('New')) == _('New'):
                    vals['name'] = (self.env['ir.sequence'].next_by_code('opd.checkin'))            
                    tz = pytz.timezone('Asia/Dhaka')
                    now = datetime.now(tz)
                    vals['checkin_time'] = now.strftime('%H:%M:%S')
            return super().create(vals_list)
        

    
    # @api.model
    # def default_get(self, fields):
    #     res = super(OpdCheckin, self).default_get(fields)
    #     res['refid'] = self.env.context.get('active_id')
        
    #     clientdt = self.env['opd.clients'].search_read([('id', '=', self.env.context.get('active_id'))],[])
        
    #     if clientdt:
    #         #res['doctor_id'] = clientdt[0]['doct_id']
    #         res['client_id'] = clientdt[0]['client_id']
            
    #     return res 
    
    def create_appointment(self):       
        ctx = {'default_checkinid': self.env.context.get('active_id')}
        return {           
            'res_model': 'opd.appointment',
            'type': 'ir.actions.act_window',
            'name': 'opd.opd_appointment_view_form',
            'view_mode': 'form',
            'context':ctx
            
        }
    

class OpdCheckinSlot(models.Model):
    _name = "opd.checkin.slot"
    _description = "Check in time slot"

    name = fields.Char("Time Slot")
    checkin_slot_ids = fields.One2many("opd.checkin","checkin_slot_id",string="Chick In List")
    
from odoo import api, fields, models, _
from datetime import datetime
import pytz
import requests

class OpdAppointment(models.Model):
    _name = "opd.appointment"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "OPD Appointment"

    name = fields.Char("Appontment No", default=lambda self: _('New'), copy=False, readonly=True)
    client_id = fields.Many2one("res.partner",string="Client Name")
    consultant_id = fields.Many2one("hr.employee",string="Consultant")
    #clientreg_id = fields.Many2one("opd.clients",string="Client Registration ID")
    checkin_date = fields.Date("Appointment Date")
    checkin_time = fields.Char("Appointment Time")
    start_time = fields.Char('Start Time')
    end_time = fields.Char('End Time')
    follwupdate = fields.Date('Followup Date')
    nextscheduledate = fields.Date('Next Schedule Date')
    history = fields.Text('History')
    advice = fields.Text('Advice')
    checkinid = fields.Integer('Checkin ID')
    prescription_line_ids = fields.One2many('opd.prescription.line', 'appointment_id',
                                            string="Prescription Lines")
    states = fields.Selection([
        ('checkin', 'Started'),
        ('inprogress', 'In Progress'),
        ('completed', 'Completed'),
    ], required=True, default='checkin', tracking=True)

    # timer_start = fields.Datetime(string="Timer Start", readonly=True)
    # timer_stop = fields.Datetime(string="Timer Stop", readonly=True)
    # elapsed_time = fields.Float(string="Elapsed Time (Seconds)", compute="_compute_elapsed_time", store=True)


    def action_progress(self):
        for rec in self:
            rec.states = 'inprogress'
            tz = pytz.timezone('Asia/Dhaka')
            now = datetime.now(tz)
            rec.start_time = now.strftime('%H:%M:%S')
    
    def action_completed(self):
        for rec in self:
            rec.states = 'completed'
            tz = pytz.timezone('Asia/Dhaka')
            now = datetime.now(tz)
            rec.end_time = now.strftime('%H:%M:%S')
            if(rec.checkinid):
                self.env['opd.checkin'].browse(rec.checkinid).write({'states':'completed'})

    # def start_timer(self):
    #     for record in self:
    #         record.write({'timer_start': fields.Datetime.now(), 'timer_stop': False})

    # def stop_timer(self):
    #     for record in self:
    #         record.write({'timer_stop': fields.Datetime.now()})

    # @api.depends('timer_start', 'timer_stop')
    # def _compute_elapsed_time(self):
    #     for record in self:
    #         if record.timer_start and record.timer_stop:
    #             delta = record.timer_stop - record.timer_start
    #             record.elapsed_time = delta.total_seconds()
    #         else:
    #             record.elapsed_time = 0
    # def format_elapsed_time(seconds):
    #     return str(timedelta(seconds=seconds))  # Converts seconds to HH:MM:SS
    
    # _sql_constraints = [
    #     ('uniq_clientmobile', 'unique(clientmobile)', "A mobile no already exists with another client!"),
    # ]

    def send_sms(self):
       response = requests.get("https://muthosms.com/muthoapi/smsapi/sendsms?token=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJtZXJjaGFudCI6Im5pcmJoYWJvbmEiLCJ1c2VyaWQiOiI2MzAxY2VkZTM5NWU2OWMwNzlhOGQwMDUiLCJpZCI6Imw3Mnh5N2xpIiwiaWF0IjoxNjYxMDYyODc4LCJleHAiOjI2OTc4NjI4Nzh9.fxOugRH-cd4dD5CdrL_PBrGlz6JtMI-vedSdo2ND6Fs&tono=8801841923270&smsbody=Test&ismask=no")
       print(response)

    def sendactivity_reminder(self):
        rcptids = self.env['res.partner'].search_read([('id', '=', self.client_id.id)],[],limit=1)
        for partner in rcptids:            
            mail_values = {
                'email_from':'info@oloinvoicer.com',
                'subject':'Test',
                'email_to':partner['email'],
                'body_html':'Hell test email'
            }
            mail = self.env['mail.mail'].sudo().create(mail_values)
            result = mail.send()
            print(result)
            

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = (self.env['ir.sequence'].next_by_code('opd.appointment'))
        return super().create(vals_list)
    
    
    @api.model 
    def default_get(self, fields):
        res = super(OpdAppointment, self).default_get(fields)
        res['checkinid'] = self.env.context.get('active_id')
        actid = self.env.context.get('active_id')                
        checkindt = self.env['opd.checkin'].search_read([('id', '=', self.env.context.get('active_id'))],[]) #[('id', '=', self.env.context.get('active_id'))]
        
        if checkindt:
            res['consultant_id']=checkindt[0]['consultant_id']
            res['client_id']=checkindt[0]['client_id']
            res['checkin_date']=checkindt[0]['checkin_date']
            res['checkin_time']=checkindt[0]['checkin_time']
            res['checkinid'] = actid
        

        self.env['opd.checkin'].browse(actid).write({'states':'inprogress'})

        return res 


    
class OpdPrescriptionLine(models.Model):
    _name = "opd.prescription.line"
    _description = "Prescription Item Detail"

    #name = fields.Char(string="Medicine", required=True)
    doses = fields.Char(string="Doses", default = "1+0+1")
    qty = fields.Integer(string="Quantity", default=1)
    appointment_id = fields.Many2one('opd.appointment', string="OPD Appointment")
    product_id = fields.Many2one('product.product', string='Product', domain="[('categ_id.name','=','Medicine')]")




# class ActivityReminder(models.Model):
#     _name = "activity.reminder"
#     _description = "Activity Reminder"



from odoo import api, fields, models, _

class OpdPrescription(models.Model):
    _name = "opd.prescription"
    _description = "OPD Prescriptions"

    name = fields.Char("Prescription No", default=lambda self: _('New'), copy=False, readonly=True)
    client_id = fields.Many2one("opd.clients",string="Client Name")
    consultant_id = fields.Many2one("hr.employee",string="Assign Consultant")
    checkin_date = fields.Date("Date")
    checkin_time = fields.Char("Time")
    follwupdate = fields.Date('Followup Date')
    nextscheduledate = fields.Date('Followup Date')
    age = fields.Char('Age')
    # _sql_constraints = [
    #     ('uniq_clientmobile', 'unique(clientmobile)', "A mobile no already exists with another client!"),
    # ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = (self.env['ir.sequence'].next_by_code('opd.prescription'))
        return super().create(vals_list)
    
    
    # @api.model
    # def default_get(self, fields):
    #     res = super(OpdPrescription, self).default_get(fields)
    #     res['checkinid'] = self.env.context.get('active_id')
    #     actid = self.env.context.get('active_id')                
    #     checkindt = self.env['opd.checkin'].search_read([('id', '=', actid)],[]) #[('id', '=', self.env.context.get('active_id'))]
    #     res['doctor_id']=checkindt[0]['doctor_id']
    #     res['client_id']=checkindt[0]['client_id']
    #     res['checkin_date']=checkindt[0]['checkin_date']
    #     res['checkin_time']=checkindt[0]['checkin_time']
        

    #     #self.env['opd.checkin'].browse(actid).write({'states':'inprogress'})

    #     return res 
    
    


from odoo import api, fields, models, _
from datetime import datetime
import base64


class OpdDiagnosisReq(models.Model):
    _name = "opd.diagnosis.req"
    _description = "OPD Diagnosis Request"

    name = fields.Char("Diagnosis No", default=lambda self: _('New'), copy=False, readonly=True)
    client_id = fields.Many2one("res.partner",string="Client Name")
    consultant_id = fields.Many2one("hr.employee",string="Consultant")
    dignosis_date = fields.Date("Date", default=datetime.today())
    deldate = fields.Date('Delivery Date')
    age = fields.Char('Age')
    
    product_line_ids = fields.One2many('opd.diagnosis.line', 'diagnosis_id',
                                            string="Prescription Lines")
    
    
    def print_report_req(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/report/pdf/opd.opd_diagnosis_req_rpt/{self.id}?download=true',
            'target': 'new',  # Open in a new tab
        }
    
    @api.onchange('client_id')
    def _onchange_client_id(self):
        """Set the discount field based on the product's custom discount."""
        for line in self:
            self.age = self['client_id']['contact_age']

    # doc_total = fields.Float(string="Total", compute="_compute_total_amount")

    # @api.depends('product_line_ids.price')
    # def _compute_total_amount(self):
    #     for order in self:
    #         order.doc_total = sum(line.price for line in order.product_line_ids)


    # _sql_constraints = [
    #     ('uniq_clientmobile', 'unique(clientmobile)', "A mobile no already exists with another client!"),
    # ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = (self.env['ir.sequence'].next_by_code('opd.diagnosis'))
        return super().create(vals_list)
    
    
    @api.model
    def default_get(self, fields):
        res = super(OpdDiagnosisReq, self).default_get(fields)
        
        actid = self.env.context.get('active_id')                
        # checkindt = self.env['opd.checkin'].search_read([('id', '=', actid)],[]) #[('id', '=', self.env.context.get('active_id'))]
        # res['doctor_id']=checkindt[0]['doctor_id']
        # res['client_id']=checkindt[0]['client_id']
        
        return res 
    
    
    
class OpdDiagnosisLine(models.Model):
    _name = "opd.diagnosis.line"
    _description = "Diagnosis Item Detail"

    note = fields.Char(string="note")
    price = fields.Integer(string="Price")
    diagnosis_id = fields.Many2one('opd.diagnosis.req', string="Diagnosis ID")
    product_id = fields.Many2one('product.product', string='Test Description', domain="[('categ_id.name','=','Diagnosis')]") 
    #line_total = fields.Float(string='Total', compute='_compute_total') 
    # @api.onchange('product_id')
    # def _onchange_product_id(self):
    #     """Set the discount field based on the product's custom discount."""
    #     for line in self:
    #         self.price = line.product_id.list_price


    # def _compute_total(self):
    #     """Set the discount field based on the product's custom discount."""
    #     for line in self:
    #         self.line_total = line.product_id.list_price
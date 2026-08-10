from odoo import api, fields, models, _
from datetime import datetime

class OpdClients(models.Model):
    _name = "opd.clients"
    _description = "OPD Clients"
    _rec_name = "client_id"

    name = fields.Char("Client ID", default=lambda self: _('New'), copy=False, readonly=True)
    client_id = fields.Many2one("res.partner",string="Client Name")
    doct_id = fields.Many2one("opd.doctors",string="Assigned Consultant")
    image = fields.Binary(string="Client Image")
    clientmobile = fields.Char("Mobile No.")
    clientref = fields.Char("Client Ref.")
    dateofbirth = fields.Date(string="Date Of Birth", default=datetime.today())
    age = fields.Integer(string='Age')
    gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
    ], required=True, default='male')

    leadsource_count = fields.Char("Lead Count", compute="_compute_total")


    def _compute_total(self):
        for record in self:
            record.leadsource_count = "50"
    # user_id = fields.Many2one(
    #     comodel_name='res.users',
    #     string="User",        
    #     store=True, readonly=False, precompute=True, index=True,
    #     default=lambda self: self.env.user,
    #     )
    
    company_id = fields.Many2one(
        comodel_name='res.company',
        required=True, index=True,
        default=lambda self: self.env.company)

    clientaddr = fields.Text("Address")
    nationality = fields.Char("Nationality")
    passportno = fields.Char("Passport No")
    email = fields.Char("Email")
    nid = fields.Char("NID")
    bloodgroup = fields.Char("Blood Group")
    maritalstatus = fields.Selection([
        ('maried', 'Maried'),
        ('unmaried', 'Unmaried'),
        ('other', 'Other'),
    ], required=True, default='maried')
    spousename = fields.Char("Spouse Name")
    spousemobile = fields.Char("Spouse Mobile")

    link_url = fields.Char("Link URL", compute="_compute_link_url")

    appointment_ids = fields.One2many("opd.appointment","name", string="Appointments")

    appointment_count = fields.Integer(string="Appointments", compute="_compute_appointment_count")

    @api.depends('appointment_ids')
    def _compute_appointment_count(self):
        for record in self:
            record.appointment_count = len(record.appointment_ids)

    def print_client(self):
        if self.id:
            return {
                'type': 'ir.actions.act_url',
                'url': '/report/pdf/opd.report_client_card/%s' % (self.id),
                'target': 'new',
            }

    # _sql_constraints = [
    #     ('uniq_clientmobile', 'unique(clientmobile)', "A mobile no already exists with another client!"),
    # ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = (self.env['ir.sequence'].next_by_code('opd.clients'))
        return super().create(vals_list)
    
    @api.onchange('client_id')
    def onchange_patient_id(self):
        if self.client_id:
            if self.client_id.email:
                self.email = self.client_id.email
            if self.client_id.mobile:
                self.clientmobile = self.client_id.mobile
        else:
            self.email = ''
            self.clientmobile = ''

    # def _get_invoiceable_lines(self, final=False):
    #     """Return the invoiceable lines for order `self`."""
    #     #down_payment_line_ids = []
    #     invoiceable_line_ids = []
    #     pending_section = None
    #     #precision = self.env['decimal.precision'].precision_get('Product Unit of Measure')

    #     for line in self.pro:
    #         if line.display_type == 'line_section':
    #             # Only invoice the section if one of its lines is invoiceable
    #             pending_section = line
    #             continue
    #         if line.display_type != 'line_note' and float_is_zero(line.qty_to_invoice, precision_digits=precision):
    #             continue
    #         if line.qty_to_invoice > 0 or (line.qty_to_invoice < 0 and final) or line.display_type == 'line_note':
    #             if line.is_downpayment:
    #                 # Keep down payment lines separately, to put them together
    #                 # at the end of the invoice, in a specific dedicated section.
    #                 down_payment_line_ids.append(line.id)
    #                 continue
    #             if pending_section:
    #                 invoiceable_line_ids.append(pending_section.id)
    #                 pending_section = None
    #             invoiceable_line_ids.append(line.id)

    #     return self.env['sale.order.line'].browse(invoiceable_line_ids + down_payment_line_ids)


    def create_invoice(self):
        product = self.env['product.product'].search_read([('name', '=', 'Advance Payment')],[], limit=1)
        if product:            
            values = {
                'ref': self.name or '',
                'move_type': 'out_invoice',
                'narration': 'Advance Payment',            
                'partner_id': self.client_id.id,
                'invoice_date': datetime.today(),
                'invoice_origin': self.name,
                'invoice_user_id': self.env.user.id,
                'company_id': self.env.company.id,
                'invoice_line_ids': [(0, 0, {'product_id': product[0]['id'], 'price_unit': 500.0})],
                'user_id': self.env.user.id,
            }
            
            invoice = self.env['account.move'].create(values)
            # invoice.action_post()
            # self.invoice_id = invoice.id

            # Return an action to view the invoice in form view
            return {
            	'name': 'View Invoice',
            	'view_mode': 'form',
            	'res_model': 'account.move',
            	'res_id': invoice.id,
            	'type': 'ir.actions.act_window',
            	'target': 'current',  # Use 'new' for popup, 'current' for main window
            }

    

    def create_checkin(self):       
        checkin = self.env['opd.checkin'].create({
            'doctor_id':self.doct_id.id,
            'client_id':self.client_id.id,
            'checkin_date':datetime.today(),
            
            
        })
        return {
            'name': 'View Checkin',
            'view_mode': 'form',
            'res_model': 'opd.checkin',
            'res_id': checkin.id,
            'type': 'ir.actions.act_window',
            'target': 'current',  # Use 'new' for popup, 'current' for main window
        }

        # if checkin.id:
        #     return {
        #         'type': 'ir.actions.client',
        #         'tag': 'display_notification',
        #         'params': {
        #             'title': _("Success"),
        #             'type': 'success',
        #             'message': _("Saved successfully"),
        #             'sticky': False,
        #         },
        #     }
        # else:
        #     return {
        #         'type': 'ir.actions.client',
        #         'tag': 'display_notification',
        #         'params': {
        #             'title': _("Warning head"),
        #             'type': 'warning',
        #             'message': _("Failed to save"),
        #             'sticky': False,
        #         },
        #     }
        


    # @api.model
    # def default_get(self, fields):
    #     res = super(OpdClients, self).default_get(fields)
    #     res['doct_id']=self.env.context.get('active_id')
    #     return res


    def send_towhatsapp(self):
        appurl = "https://api.whatsapp.com/send?phone=8801726425775&text=Hello"
        return{
            'type':'ir.actions.act_url',
            'target': 'new',
            'url': appurl
        }
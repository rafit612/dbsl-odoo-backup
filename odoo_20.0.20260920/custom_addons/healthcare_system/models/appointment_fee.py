from odoo import models, fields, api
from datetime import datetime


class AppointmentFee(models.Model):
    _name = 'hospital.appointment.fee'
    _description = 'Appointment Fee Management'
    _order = 'payment_date desc'

    # Basic Information
    appointment_id = fields.Many2one('hospital.appointment', string="Appointment", required=True, ondelete='cascade')
    patient_id = fields.Many2one(related='appointment_id.patient_id', string="Patient", readonly=True, store=True)
    patient_name = fields.Char(related='patient_id.name', string="Patient Name", readonly=True, store=True)
    patient_mobile = fields.Char(related='patient_id.contact_number', string="Mobile", readonly=True, store=True)
    doctor_id = fields.Many2one(related='appointment_id.doctor_id', string="Doctor", readonly=True, store=True)
    appointment_date = fields.Datetime(related='appointment_id.appointment_date', string="Appointment Date", readonly=True, store=True)

    # Currency
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    # Fee Details
    consultation_fee = fields.Monetary(string="Consultation Fee", currency_field='currency_id', default=0.0)
    service_fee = fields.Monetary(string="Service Fee", currency_field='currency_id', default=0.0)
    additional_charges = fields.Monetary(string="Additional Charges", currency_field='currency_id', default=0.0)
    discount = fields.Monetary(string="Discount", currency_field='currency_id', default=0.0)
    total_fee = fields.Monetary(string="Total Fee", currency_field='currency_id', compute='_compute_total_fee', store=True)

    # Payment Information
    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('card', 'Card'),
        ('mobile', 'Mobile Banking'),
        ('bank', 'Bank Transfer'),
        ('check', 'Cheque'),
        ('due', 'Due/Unpaid')
    ], string="Payment Method", default='cash')

    payment_status = fields.Selection([
        ('unpaid', 'Unpaid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Fully Paid'),
        ('refund', 'Refunded')
    ], string="Payment Status", default='unpaid')

    amount_paid = fields.Monetary(string="Amount Paid", currency_field='currency_id', default=0.0)
    amount_due = fields.Monetary(string="Amount Due", currency_field='currency_id', compute='_compute_amount_due', store=True)
    payment_date = fields.Datetime(string="Payment Date", default=fields.Datetime.now)
    
    # Receipt Information
    receipt_number = fields.Char(string="Receipt Number", readonly=True, copy=False)
    payment_reference = fields.Char(string="Payment Reference")
    notes = fields.Text(string="Notes")
    
    # System Fields
    created_by = fields.Many2one('res.users', string="Created By", default=lambda self: self.env.user, readonly=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, readonly=True)
    
    @api.depends('consultation_fee', 'service_fee', 'additional_charges', 'discount')
    def _compute_total_fee(self):
        """Calculate total fee"""
        for record in self:
            record.total_fee = record.consultation_fee + record.service_fee + record.additional_charges - record.discount
    
    @api.depends('total_fee', 'amount_paid')
    def _compute_amount_due(self):
        """Calculate amount due"""
        for record in self:
            record.amount_due = record.total_fee - record.amount_paid
            # Update payment status based on amount due
            if record.amount_due <= 0:
                record.payment_status = 'paid'
            elif record.amount_paid > 0:
                record.payment_status = 'partial'
            else:
                record.payment_status = 'unpaid'
    
    @api.model_create_multi
    def create(self, vals_list):
        """Generate receipt number on creation"""
        for vals in vals_list:
            if not vals.get('receipt_number'):
                vals['receipt_number'] = self.env['ir.sequence'].next_by_code('hospital.appointment.fee') or 'FEE/001'
        
        fees = super().create(vals_list)
        
        for fee in fees:
            # Log appointment fee creation activity
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='appointment_fee',
                patient_id=fee.patient_id.id,
                appointment_id=fee.appointment_id.id,
                appointment_fee_id=fee.id,
                amount=fee.total_fee,
                description=f"Appointment fee created: {fee.currency_id.symbol}{fee.total_fee} for {fee.patient_id.name}"
            )
        
        return fees
    
    def action_mark_paid(self):
        """Mark fee as fully paid"""
        for record in self:
            record.amount_paid = record.total_fee
            record.payment_status = 'paid'
            record.payment_date = fields.Datetime.now()
    
    def action_print_receipt(self):
        """Print fee receipt"""
        return self.env.ref('healthcare_system.action_report_appointment_fee_receipt').report_action(self)
    
    def name_get(self):
        """Custom display name"""
        result = []
        for record in self:
            name = f"Receipt {record.receipt_number} - {record.patient_name}"
            result.append((record.id, name))
        return result


class AppointmentFeeSequence(models.Model):
    _name = 'ir.sequence'
    _inherit = 'ir.sequence'
    
    @api.model
    def _setup_complete(self):
        """Create sequence for appointment fee receipts"""
        super()._setup_complete()
        sequence = self.search([('code', '=', 'hospital.appointment.fee')])
        if not sequence:
            self.create({
                'name': 'Appointment Fee Receipt',
                'code': 'hospital.appointment.fee',
                'prefix': 'FEE/',
                'padding': 4,
                'number_next': 1,
                'company_id': self.env.company.id,
            })
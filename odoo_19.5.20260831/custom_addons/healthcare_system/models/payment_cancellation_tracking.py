# models/payment_cancellation_tracking.py - Payment Cancellation Audit Trail
from odoo import models, fields, api, tools
from odoo.exceptions import UserError


class PaymentCancellationTracking(models.Model):
    _name = 'hospital.payment.cancellation'
    _description = 'Payment Cancellation Tracking'
    _order = 'cancellation_date desc, id desc'
    _rec_name = 'display_name'

    # Basic Information
    name = fields.Char(string="Cancellation Reference", required=True, copy=False, readonly=True, default='New')
    display_name = fields.Char(string="Display Name", compute='_compute_display_name', store=True)
    
    # Original Payment Information
    original_payment_name = fields.Char(string="Original Payment Reference", required=True, readonly=True)
    original_payment_amount = fields.Float(string="Cancelled Payment Amount", required=True, readonly=True)
    original_payment_type = fields.Selection([
        ('booking_fee', 'Booking Fee'),
        ('advance', 'Advance Payment'),
        ('partial', 'Partial Payment'),
        ('full', 'Full Package Payment')
    ], string="Payment Type", required=True, readonly=True)
    original_payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('rocket', 'Rocket'),
        ('online', 'Online Payment'),
        ('others', 'Others')
    ], string="Payment Method", readonly=True)
    original_payment_date = fields.Datetime(string="Original Payment Date", readonly=True)
    
    # Booking Information
    booking_id = fields.Many2one('hospital.service.booking', string="Service Booking", required=True, readonly=True)
    patient_id = fields.Many2one(related='booking_id.patient_id', string="Customer", readonly=True, store=True)
    patient_name = fields.Char(related='booking_id.patient_name', string="Customer Name", readonly=True, store=True)
    patient_mobile = fields.Char(related='booking_id.patient_mobile', string="Mobile", readonly=True, store=True)
    service_name = fields.Char(related='booking_id.service_name', string="Service", readonly=True, store=True)
    
    # Cancellation Details
    cancellation_date = fields.Datetime(string="Cancellation Date", default=fields.Datetime.now, required=True, readonly=True)
    cancelled_by = fields.Many2one('res.users', string="Cancelled By", default=lambda self: self.env.user, required=True, readonly=True)
    cancellation_reason = fields.Text(string="Cancellation Reason", required=True, readonly=True)
    
    # Impact Information
    sessions_affected = fields.Integer(string="Sessions Affected", readonly=True, help="Number of sessions reverted to unpaid")
    booking_reverted_to_draft = fields.Boolean(string="Booking Reverted to Draft", readonly=True)
    
    # Financial Information
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id, readonly=True)
    
    # Status
    status = fields.Selection([
        ('cancelled', 'Payment Cancelled')
    ], string="Status", default='cancelled', required=True, readonly=True)
    
    @api.depends('name', 'patient_name', 'original_payment_amount', 'original_payment_type')
    def _compute_display_name(self):
        for record in self:
            if record.name and record.name != 'New':
                record.display_name = f"{record.name} - {record.patient_name} - {record.currency_id.symbol}{record.original_payment_amount}"
            else:
                record.display_name = f"Payment Cancellation - {record.patient_name} - {record.currency_id.symbol}{record.original_payment_amount}"
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.payment.cancellation') or 'CAN-001'
        
        return super().create(vals_list)
    
    def action_view_service_booking(self):
        """Navigate to the related service booking"""
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.booking_id.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {'from_cancellation_tracking': True}
        }
    
    @api.model
    def create_cancellation_record(self, payment_record, reason, sessions_affected=0, booking_reverted=False):
        """Create cancellation tracking record"""
        return self.create({
            'original_payment_name': payment_record.name,
            'original_payment_amount': payment_record.amount,
            'original_payment_type': payment_record.payment_type,
            'original_payment_method': payment_record.payment_method,
            'original_payment_date': payment_record.payment_date,
            'booking_id': payment_record.booking_id.id,
            'cancellation_reason': reason,
            'sessions_affected': sessions_affected,
            'booking_reverted_to_draft': booking_reverted,
        })


class PaymentCancellationAnalytics(models.Model):
    _name = 'hospital.payment.cancellation.analytics'
    _description = 'Payment Cancellation Analytics'
    _auto = False
    _rec_name = 'month'

    # Time Grouping
    month = fields.Char(string="Month", readonly=True)
    year = fields.Integer(string="Year", readonly=True)
    
    # Counts
    total_cancellations = fields.Integer(string="Total Cancellations", readonly=True)
    booking_fee_cancellations = fields.Integer(string="Booking Fee Cancellations", readonly=True)
    full_package_cancellations = fields.Integer(string="Full Package Cancellations", readonly=True)
    
    # Amounts
    total_cancelled_amount = fields.Float(string="Total Cancelled Amount", readonly=True)
    avg_cancellation_amount = fields.Float(string="Average Cancellation Amount", readonly=True)
    
    # Impact
    total_sessions_affected = fields.Integer(string="Total Sessions Affected", readonly=True)
    bookings_reverted = fields.Integer(string="Bookings Reverted to Draft", readonly=True)
    
    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    ROW_NUMBER() OVER () AS id,
                    TO_CHAR(cancellation_date, 'YYYY-MM') AS month,
                    EXTRACT(YEAR FROM cancellation_date) AS year,
                    COUNT(*) AS total_cancellations,
                    COUNT(CASE WHEN original_payment_type = 'booking_fee' THEN 1 END) AS booking_fee_cancellations,
                    COUNT(CASE WHEN original_payment_type = 'full' THEN 1 END) AS full_package_cancellations,
                    SUM(original_payment_amount) AS total_cancelled_amount,
                    AVG(original_payment_amount) AS avg_cancellation_amount,
                    SUM(sessions_affected) AS total_sessions_affected,
                    COUNT(CASE WHEN booking_reverted_to_draft = true THEN 1 END) AS bookings_reverted
                FROM hospital_payment_cancellation
                GROUP BY TO_CHAR(cancellation_date, 'YYYY-MM'), EXTRACT(YEAR FROM cancellation_date)
                ORDER BY year DESC, month DESC
            )
        """ % self._table)
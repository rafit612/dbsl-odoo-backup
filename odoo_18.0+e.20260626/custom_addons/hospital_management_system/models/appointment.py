# models/appointment.py - MINIMAL CHANGE ONLY
from odoo import models, fields, api
from odoo.exceptions import UserError


class Appointment(models.Model):
    _name = 'hospital.appointment'
    _description = 'Patient Appointment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = "appointment_date desc, id desc"

    patient_id = fields.Many2one('hospital.patient', string="Patient", required=True, tracking=True)
    patient_id_auto = fields.Char(string="Patient ID", related='patient_id.patient_id', readonly=True)
    patient_mobile = fields.Char(string="Mobile/Phone", related='patient_id.contact_number', readonly=True)
    patient_category = fields.Char(string="Patient Category", related='patient_id.patient_category.name', readonly=True)

    # ONLY CHANGE: Doctor field now uses res.partner with domain filter
    doctor_id = fields.Many2one(
        'res.partner',
        string="Doctor",
        required=True,
        domain="['&', ('is_company', '=', False), '|', ('category_id.name', 'ilike', 'doctor'), ('category_id.name', 'ilike', 'consultant')]",
        tracking=True
    )

    appointment_date = fields.Datetime(string="Appointment Date", required=True, tracking=True)
    reason = fields.Text(string="Reason for Visit", tracking=True)
    fee = fields.Float(string='Appointment Fee', tracking=True)
    
    # Fee Management
    fee_ids = fields.One2many('hospital.appointment.fee', 'appointment_id', string="Fee Records")
    total_fee_paid = fields.Float(string="Total Fee Paid", compute='_compute_fee_totals')
    total_fee_due = fields.Float(string="Total Fee Due", compute='_compute_fee_totals')
    fee_status = fields.Selection([
        ('no_fee', 'No Fee'),
        ('unpaid', 'Unpaid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Fully Paid')
    ], string="Fee Status", compute='_compute_fee_status', store=True)
    
    # Payment Date Logic
    payment_date = fields.Date(string="Payment Date", compute='_compute_payment_date', store=True)

    @api.depends('invoice_ids.invoice_date', 'fee_ids.payment_date')
    def _compute_payment_date(self):
        for rec in self:
            p_date = False
            # Priority 1: Invoice Date (User Request)
            if rec.invoice_ids:
                # Get latest invoice date
                valid_invoices = rec.invoice_ids.filtered(lambda i: i.invoice_date)
                if valid_invoices:
                    # Sort by date desc
                    p_date = sorted(valid_invoices, key=lambda i: i.invoice_date, reverse=True)[0].invoice_date
            
            # Priority 2: Fee Records (Legacy) - Only if considered Paid/Partial
            if not p_date and rec.fee_ids and rec.payment_state != 'not_paid':
                valid_fees = rec.fee_ids.filtered(lambda f: f.payment_date)
                if valid_fees:
                    p_date = sorted(valid_fees, key=lambda f: f.payment_date, reverse=True)[0].payment_date.date()
            
            rec.payment_date = p_date

    # Service Booking Integration
    service_booking_count = fields.Integer(compute='_compute_service_booking_count')
    
    # SMS Integration
    sms_count = fields.Integer(string="SMS Count", compute='_compute_sms_count')

    # Rest of the fields remain the same
    booked_by = fields.Many2one('res.users', string="Booked By (Employee)", default=lambda self: self.env.user)
    service_type = fields.Selection([
        ('skin', 'Skin'),
        ('ht', 'HT (Hair Transplant)'),
        ('Consult', 'Consultation'),
        ('other', 'Others')
    ], string="Service Type", tracking=True)

    service_name = fields.Selection([
        ('hair_transplant', 'Hair Transplant'),
        ('laser_hair_removal', 'Laser Hair Removal'),
        ('skin_treatment', 'Skin Treatment'),
        ('botox', 'Botox'),
        ('filler', 'Filler'),
        ('prp', 'PRP'),
        ('mesotherapy', 'Mesotherapy'),
        ('chemical_peel', 'Chemical Peel'),
        ('microneedling', 'Microneedling'),
        ('body_contouring', 'Body Contouring'),
        ('consultation', 'Consultation'),
        ('follow_up', 'Follow Up'),
        ('others', 'Others')
    ], string="Service Name", tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('ongoing', 'Ongoing'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], string="Status", default='draft', tracking=True)

    appointment_type = fields.Selection([
        ('checkup', 'General Checkup'),
        ('surgery ht', 'Surgery HT'),
        ('treatment skin', 'Treatment Skin'),
        ('consultation', 'Consultation'),
        ('followup', 'Follow-up'),
        ('emergency', 'Emergency'),
    ], string="Appointment Type", tracking=True)

    duration = fields.Float(string="Duration (hrs)", tracking=True)
    notes = fields.Html(string="Doctor's Notes", tracking=True)
    is_first_visit = fields.Boolean(string="First Visit", tracking=True)

    @api.onchange('service_type', 'service_name', 'appointment_type')
    def _onchange_service_fee(self):
        """Auto-set fee based on service type"""
        if self.service_type == 'skin' or self.service_name in ['skin_treatment', 'botox', 'filler']:
            self.fee = 1000.0
        elif self.service_type == 'ht' or self.service_name == 'hair_transplant':
            self.fee = 1000.0
        elif self.appointment_type == 'surgery ht':
            self.fee = 5000.0
        else:
            self.fee = 500.0

    @api.depends('fee_ids.amount_paid', 'fee_ids.total_fee')
    def _compute_fee_totals(self):
        """Compute total fee paid and due"""
        for record in self:
            record.total_fee_paid = sum(record.fee_ids.mapped('amount_paid'))
            record.total_fee_due = sum(record.fee_ids.mapped('amount_due'))


    
    @api.depends('fee_ids.payment_status')
    def _compute_fee_status(self):
        """Compute overall fee status"""
        for record in self:
            if not record.fee_ids:
                record.fee_status = 'no_fee'
            elif all(fee.payment_status == 'paid' for fee in record.fee_ids):
                record.fee_status = 'paid'
            elif any(fee.payment_status in ['partial', 'paid'] for fee in record.fee_ids):
                record.fee_status = 'partial'
            else:
                record.fee_status = 'unpaid'
    
    def _compute_service_booking_count(self):
        """Compute service booking count for this patient"""
        for record in self:
            if record.patient_id:
                record.service_booking_count = self.env['hospital.service.booking'].search_count([
                    ('patient_id', '=', record.patient_id.id)
                ])
            else:
                record.service_booking_count = 0
    
    def _compute_sms_count(self):
        """Compute SMS count sent for this appointment"""
        for record in self:
            record.sms_count = self.env['hospital.sms.log'].search_count([
                ('appointment_id', '=', record.id)
            ])
    
    # Fee Management - Integration with Account Move (Invoices)
    invoice_ids = fields.Many2many('account.move', string="Invoices")
    invoice_count = fields.Integer(string="Invoice Count", compute='_compute_invoice_count')
    payment_state = fields.Selection(selection=[
        ('not_paid', 'Not Paid'),
        ('in_payment', 'In Payment'),
        ('paid', 'Paid'),
        ('partial', 'Partially Paid'),
        ('reversed', 'Reversed'),
        ('invoicing_legacy', 'Invoicing App Legacy')],
        string="Payment Status", compute='_compute_payment_state', store=True)

    @api.depends('invoice_ids')
    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.invoice_ids)

    @api.depends('invoice_ids.payment_state')
    def _compute_payment_state(self):
        for rec in self:
            if not rec.invoice_ids:
                rec.payment_state = 'not_paid'
            else:
                # If any invoice is paid, consider it paid (or partial logic)
                # Simple logic: precise sync with latest invoice or aggregate
                states = rec.invoice_ids.mapped('payment_state')
                if 'paid' in states:
                    rec.payment_state = 'paid'
                elif 'partial' in states:
                    rec.payment_state = 'partial'
                elif 'in_payment' in states:
                    rec.payment_state = 'in_payment'
                else:
                    rec.payment_state = 'not_paid'

    def action_create_invoice(self):
        """Create a draft invoice for the appointment"""
        self.ensure_one()
        if not self.patient_id.partner_id:
            # Auto-link or create contact if missing
            partner = self.env['res.partner'].search([
                ('phone', '=', self.patient_id.contact_number)
            ], limit=1)
            
            if not partner:
                vals = {
                    'name': self.patient_id.name,
                    'phone': self.patient_id.contact_number,
                    'is_company': False,
                    'type': 'contact',
                    'customer_rank': 1,
                }
                # Add address if available
                if hasattr(self.patient_id, 'address'):
                    vals['street'] = self.patient_id.address
                    
                partner = self.env['res.partner'].create(vals)
            
            # Link the partner to the patient
            self.patient_id.write({'partner_id': partner.id})

        # Determine Product
        # Priority: Generic "Appointment Fee" > Service Specifics
        product = self.env['product.product'].search([('name', '=', 'Appointment Fee')], limit=1)
        
        # Fallback to Service Product logic if generic fee not found (Legacy behavior support)
        if not product:
            product_name_patterns = []
            if self.service_type == 'skin' or self.service_name in ['skin_treatment', 'chemical_peel', 'microneedling', 'botox', 'filler']:
                 product_name_patterns = ['Comprehensive Skin Consultation', 'Skin Consultation', 'Consultation']
            elif self.service_type == 'ht' or self.service_name == 'hair_transplant':
                 product_name_patterns = ['Hair Consultation', 'Hair Transplant Consultation', 'Consultation']
            else:
                product_name_patterns = ['General Consultation', 'Consultation', 'Health Consultation']
                
            for pattern in product_name_patterns:
                product = self.env['product.product'].search([('name', 'ilike', pattern)], limit=1)
                if product:
                    break

        if not product:
             raise UserError("No suitable 'Appointment Fee' or service product found to create invoice line.")

        invoice_vals = {
            'move_type': 'out_invoice',
            'partner_id': self.patient_id.partner_id.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [
                (0, 0, {
                    'product_id': product.id,
                    'quantity': 1,
                    'price_unit': self.fee,
                    'name': f"Appointment Fee: {self.service_type or 'General'} - {self.service_name or 'Consultation'} | {self.appointment_date} | {self.doctor_id.name}"
                })
            ]
        }
        
        invoice = self.env['account.move'].create(invoice_vals)
        self.invoice_ids = [(4, invoice.id)]
        
        return {
            'name': 'Draft Invoice',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_invoices(self):
        """View invoices related to this appointment"""
        self.ensure_one()
        return {
            'name': 'Invoices',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
            'context': {'default_partner_id': self.patient_id.partner_id.id, 'move_type': 'out_invoice'},
        }

    
    def action_view_fees(self):
        """View all fee records for this appointment"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Appointment Fees',
            'res_model': 'hospital.appointment.fee',
            'view_mode': 'list,form',
            'domain': [('appointment_id', '=', self.id)],
            'context': {'default_appointment_id': self.id}
        }
    
    def action_view_service_bookings(self):
        """View patient's service bookings"""
        return {
            'name': f'{self.patient_id.name} - Service Bookings',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form,kanban',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }
    
    def action_print_payment_receipt(self):
        """Print the Payment Receipt for this appointment"""
        self.ensure_one()
        if not self.fee_ids:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'No Payments',
                    'message': 'No payment records found for this appointment.',
                    'type': 'warning',
                    'sticky': False,
                }
            }
        
        return self.env.ref('hospital_management_system.action_report_appointment_fee_receipt').report_action(self.fee_ids)

    def action_create_service_booking(self):
        """Create a new service booking for this patient"""
        return {
            'name': f'New Service Booking - {self.patient_id.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'form',
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_appointment_id': self.id,
            },
            'target': 'current',
        }
    
    def action_view_sms_logs(self):
        """View SMS logs for this appointment"""
        return {
            'name': f'SMS Logs - {self.patient_id.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.sms.log',
            'view_mode': 'list,form',
            'domain': [('appointment_id', '=', self.id)],
            'context': {'default_appointment_id': self.id},
            'target': 'current',
        }

    # SMS Notification Methods
    def _send_appointment_sms(self, sms_type='confirmation'):
        """Send SMS notification for appointment"""
        if not self.patient_id.contact_number:
            return False
        
        # Get SMS service
        sms_service = self.env['hospital.mutho.sms'].get_active_service()
        if not sms_service or not sms_service.is_active:
            return False
        
        # Get SMS template based on type
        template = self.env['hospital.sms.template'].search([
            ('template_type', '=', 'appointment_confirmation'),
            ('is_active', '=', True)
        ], limit=1)
        
        if not template:
            return False
        
        # Format appointment datetime to 12-hour format for Bangladesh
        appointment_datetime = fields.Datetime.context_timestamp(self, self.appointment_date)
        formatted_date = appointment_datetime.strftime('%d %B %Y')  # 25 December 2023
        formatted_time = appointment_datetime.strftime('%I:%M %p')  # 07:30 PM
        
        # Get company/hospital address
        company = self.env.company
        hospital_address = f"{company.street or ''}, {company.city or ''}"
        if company.state_id:
            hospital_address += f", {company.state_id.name}"
        
        # Prepare SMS variables
        sms_variables = {
            'patient_name': self.patient_id.name or '',
            'patient_id': self.patient_id.patient_id or '',
            'appointment_date': formatted_date,
            'appointment_time': formatted_time,
            'appointment_datetime': f"{formatted_date} at {formatted_time}",
            'doctor_name': self.doctor_id.name or '',
            'doctor_title': getattr(self.doctor_id, 'function', '') or 'Dr.',
            'appointment_fee': f"৳{self.fee}" if self.fee else 'As per consultation',
            'company_name': company.name or 'Hospital',
            'hospital_name': company.name or 'Hospital',
            'hospital_address': hospital_address.strip(', '),
            'hospital_phone': company.phone or '',
            'service_type': self.service_type or '',
            'service_name': self.service_name or '',
            'appointment_type': self.appointment_type or '',
            'current_date': fields.Date.today().strftime('%d %B %Y'),
            'current_time': fields.Datetime.now().strftime('%I:%M %p')
        }
        
        # Format message using template
        message = template.format_message(**sms_variables)
        
        # Send SMS
        result = sms_service.send_sms(self.patient_id.contact_number, message)
        
        # Log SMS in appointment (optional)
        if result.get('success') and result.get('sms_id'):
            # Find and update the SMS log record with appointment_id
            sms_log = self.env['hospital.sms.log'].search([
                ('sms_id', '=', result.get('sms_id'))
            ], limit=1)
            if sms_log:
                sms_log.sudo().write({
                    'appointment_id': self.id
                })
        
        return result

    # Override create and write methods for SMS notifications
    @api.model_create_multi
    def create(self, vals_list):
        """Override create to send SMS when appointment is created as confirmed"""
        appointments = super().create(vals_list)
        
        for appointment in appointments:
            # Send SMS if appointment is created directly as confirmed
            if appointment.state == 'confirmed' and appointment.patient_id.contact_number:
                appointment._send_appointment_sms('confirmation')
            
            # Log appointment creation activity
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='appointment',
                patient_id=appointment.patient_id.id,
                appointment_id=appointment.id,
                amount=appointment.fee or 0.0,
                description=f"Appointment created for {appointment.patient_id.name} on {appointment.appointment_date}"
            )
            
        return appointments
    
    def write(self, vals):
        """Override write to send SMS when appointment status changes to confirmed"""
        # Store previous states
        previous_states = {rec.id: rec.state for rec in self}
        
        # Call parent write
        result = super().write(vals)
        
        # Check if state changed to confirmed and send SMS
        if 'state' in vals:
            for rec in self:
                if (previous_states.get(rec.id) != 'confirmed' and 
                    rec.state == 'confirmed' and 
                    rec.patient_id.contact_number):
                    rec._send_appointment_sms('confirmation')
        
        return result
    
    def action_send_appointment_sms(self):
        """Manual action to send appointment SMS"""
        # Check if appointment is confirmed
        if self.state not in ['confirmed', 'ongoing', 'done']:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '⚠️ SMS Cannot be Sent!',
                    'message': 'Appointment must be confirmed before sending SMS notification.',
                    'type': 'warning',
                    'sticky': True
                }
            }
        
        if not self.patient_id.contact_number:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ SMS Failed!',
                    'message': 'Patient mobile number is not available.',
                    'type': 'warning',
                    'sticky': True
                }
            }
        
        result = self._send_appointment_sms('confirmation')
        
        if result and result.get('success'):
            # Check if this is a resend (appointment already confirmed)
            is_resend = self.state == 'confirmed'
            title = '✅ SMS Resent!' if is_resend else '✅ SMS Sent!'
            message = f'Appointment confirmation SMS {"resent" if is_resend else "sent"} successfully to {self.patient_id.contact_number}'
            if result.get('balance'):
                message += f' | Balance: ৳{result.get("balance")}'
                
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': title,
                    'message': message,
                    'type': 'success',
                    'sticky': False
                }
            }
        else:
            error_msg = result.get('error', 'SMS service is not configured or inactive') if result else 'SMS service unavailable'
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ SMS Failed!',
                    'message': f'Failed to send SMS: {error_msg}',
                    'type': 'danger',
                    'sticky': True
                }
            }

    # Existing methods remain the same
    def action_confirm(self):
        for rec in self:
            rec.state = 'confirmed'
            # SMS is automatically sent via write() method - no need to call here

    def action_ongoing(self):
        for rec in self:
            rec.state = 'ongoing'

    def action_done(self):
        for rec in self:
            rec.state = 'done'

    def action_cancel(self):
        for rec in self:
            rec.state = 'cancelled'

    # Backward movement methods
    def action_back_to_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_back_to_confirmed(self):
        for rec in self:
            rec.state = 'confirmed'

    def action_back_to_ongoing(self):
        for rec in self:
            rec.state = 'ongoing'

    def action_reactivate(self):
        """Reactivate cancelled appointment back to draft"""
        for rec in self:
            rec.state = 'draft'

    def action_save_appointment(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Appointments',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_go_back(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Appointments',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'target': 'current',
        }

    # Removed extra print methods - default print button works fine







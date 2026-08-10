
from odoo import models, fields, api
import json
import logging
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import pytz

_logger = logging.getLogger(__name__)

class HospitalAdminDashboardLine(models.TransientModel):
    _name = 'hospital.admin.dashboard.line'
    _description = 'Dashboard Report Line'
    _order = 'date desc'

    dashboard_id = fields.Many2one('hospital.admin.dashboard', string="Dashboard")
    
    date = fields.Date(string="Date")
    patient_id = fields.Many2one('hospital.patient', string="Patient")
    name = fields.Char(string="Patient Name")
    mobile = fields.Char(string="Mobile")
    department = fields.Char(string="Department")
    procedure = fields.Char(string="Procedure/Service")
    consultant = fields.Char(string="Consultant")
    executive = fields.Char(string="Executive/Sales Rep")
    referral = fields.Char(string="Referral")
    amount = fields.Float(string="Total Amount")
    paid_today = fields.Float(string="Paid Today")
    total_paid_amount = fields.Float(string="Total Paid Amount")
    due_amount = fields.Float(string="Due Amount")
    discount = fields.Float(string="Discount") # Added discount field
    
    # Session Info
    sessions_total = fields.Integer(string="Total Sessions")
    sessions_completed = fields.Integer(string="Completed")
    sessions_remaining = fields.Integer(string="Remaining")
    
    type = fields.Selection([
        ('appointment', 'Appointment'),
        ('booking', 'Service Booking'),
        ('session', 'Session Payment')
    ], string="Type")
    state = fields.Char(string="Status/Mode")
    source_ref = fields.Char(string="Source Reference")

class HospitalAdminDashboard(models.TransientModel):
    _name = 'hospital.admin.dashboard'
    _description = 'Hospital Admin Dashboard'

    name = fields.Char(string="Name", default="Admin Dashboard")
    
    # Filter Fields
    filter_type = fields.Selection([
        ('today', 'Today'),
        ('month', 'This Month'),
        ('last_month', 'Previous Month'),
        ('year', 'This Year'),
        ('custom', 'Custom')
    ], string="Filter By", default='today', required=True)
    
    start_date = fields.Date(string="Start Date", required=True, default=fields.Date.context_today)
    end_date = fields.Date(string="End Date", required=True, default=fields.Date.context_today)
    
    # Computed JSON Data for Charts
    dashboard_data = fields.Text(compute='_compute_dashboard_data')
    
    # KPI Fields
    total_revenue_today = fields.Float(compute='_compute_kpi_data', string="Collections")
    total_sales_today = fields.Float(compute='_compute_kpi_data', string="Total Sales")
    total_due_today = fields.Float(compute='_compute_kpi_data', string="Due Amount")
    
    # Financial KPIs (Explicit)
    total_paid_upto_today = fields.Float(compute='_compute_kpi_data', string="Total Paid Amount")
    total_due_amount = fields.Float(compute='_compute_kpi_data', string="Total Unpaid Amount")
    
    # Session KPIs
    session_count = fields.Integer(compute='_compute_kpi_data', string="Total Sessions")
    session_completed = fields.Integer(compute='_compute_kpi_data', string="Sessions Completed")
    session_remaining = fields.Integer(compute='_compute_kpi_data', string="Sessions Remaining")
    
    # Invoice KPIs
    inv_total_count = fields.Integer(compute='_compute_kpi_data', string="Total Invoices")
    inv_paid_count = fields.Integer(compute='_compute_kpi_data', string="Total Paid Invoices") # Paid + In Payment
    inv_partial_count = fields.Integer(compute='_compute_kpi_data', string="Partially Paid")
    inv_completed_count = fields.Integer(compute='_compute_kpi_data', string="Fully Paid")
    inv_unpaid_count = fields.Integer(compute='_compute_kpi_data', string="Unpaid")
    
    total_appointments_today = fields.Integer(compute='_compute_kpi_data', string="Appointments")
    new_patients_today = fields.Integer(compute='_compute_kpi_data', string="New Patients")
    doctor_count = fields.Integer(compute='_compute_kpi_data', string="Active Doctors")
    
    # Recent Patients List
    recent_patient_ids = fields.Many2many('hospital.patient', string="Recent Patients", compute='_compute_recent_patients')
    
    # Report Data Lines
    report_line_ids = fields.One2many('hospital.admin.dashboard.line', 'dashboard_id', string="Report Lines", compute='_compute_report_lines', store=True, readonly=False)
    
    def _get_global_analytics_lines(self):
        """Fetch all data for global analytics (Charts/Maps), ignoring date filter."""
        lines = []
        # 1. All Bookings
        bookings = self.env['hospital.service.booking'].search([])
        for b in bookings:
            lines.append({
                'patient_id': b.patient_id,
                'total_paid_amount': b.total_paid_amount,
                'department': (dict(b.sale_order_id._fields['hospital_department'].selection).get(b.sale_order_id.hospital_department, b.sale_order_id.hospital_department) if b.sale_order_id.hospital_department else 'SERVICE').upper(),
                'procedure': b.service_name,
                'consultant': b.service_provider_id.name,
                'executive': b.sales_representative_id.name if b.sales_representative_id else '',
                'name': b.patient_id.name,
                'type': 'booking',
                'source_ref': b.name,
                'gender': b.patient_id.gender
            })
            
        # 2. All Appointments
        appointments = self.env['hospital.appointment'].search([])
        for a in appointments:
             # Calculate paid amount for appointment (simple)
            paid_val = 0.0
            if a.payment_state != 'not_paid':
                if a.invoice_ids:
                     paid_val = sum(inv.amount_total - inv.amount_residual for inv in a.invoice_ids)
                elif a.fee_ids:
                     paid_val = sum(f.amount_paid for f in a.fee_ids)
            
                lines.append({
                'patient_id': a.patient_id,
                'total_paid_amount': paid_val,
                'department': (a.service_type or 'General').upper(),
                'procedure': a.appointment_type or 'Consultation',
                'consultant': a.doctor_id.name,
                'executive': a.booked_by.name if hasattr(a, 'booked_by') and a.booked_by else '',
                'name': a.patient_id.name,
                'type': 'appointment',
                'source_ref': a.display_name,
                'gender': a.patient_id.gender
            })
            
        # Return as a list of objects for compatibility
        # We use a simple class or namedtuple to mimic record access
        class DataLine:
            def __init__(self, **entries):
                self.__dict__.update(entries)
                
        return [DataLine(**l) for l in lines]

    # @api.onchange('filter_type') - Removed auto-trigger as per user request
    def _update_dates_from_filter(self):
        """Update start/end dates based on filter_type"""
        today = fields.Date.today()
        if self.filter_type == 'today':
            self.start_date = today
            self.end_date = today
        elif self.filter_type == 'month':
            self.start_date = today.replace(day=1)
            # Last day of current month
            next_month = today.replace(day=28) + timedelta(days=4)
            self.end_date = next_month - timedelta(days=next_month.day)
        elif self.filter_type == 'last_month':
            # Previous month logic
            last_month_date = today - relativedelta(months=1)
            self.start_date = last_month_date.replace(day=1)
            # Last day of previous month
            self.end_date = today.replace(day=1) - timedelta(days=1)
        elif self.filter_type == 'year':
            self.start_date = today.replace(month=1, day=1)
            self.end_date = today.replace(month=12, day=31)

    # @api.onchange('filter_type')
    # def _onchange_filter_type(self):
    #     self._update_dates_from_filter()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            record._update_dates_from_filter()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'filter_type' in vals:
            for record in self:
                record._update_dates_from_filter()
        return res

    @api.depends('start_date', 'end_date')
    def _compute_report_lines(self):
        for record in self:
            if not record.start_date or not record.end_date:
                record.report_line_ids = False
                continue
                
            lines = []
            date_from = record.start_date
            date_to = record.end_date
            
            # 1. Appointments
            appointments = self.env['hospital.appointment'].search([
                ('appointment_date', '>=', datetime.combine(date_from, datetime.min.time())),
                ('appointment_date', '<=', datetime.combine(date_to, datetime.max.time()))
            ])
            
            for appt in appointments:
                # Calculate Paid Today logic (Simplified for dashboard)
                paid_val = 0.0
                if appt.payment_state != 'not_paid':
                    if appt.invoice_ids:
                         paid_val = sum(inv.amount_total - inv.amount_residual for inv in appt.invoice_ids)
                    elif appt.fee_ids:
                         paid_val = sum(f.amount_paid for f in appt.fee_ids)
                
                # Determine executive and referral for appointment
                executive_name = appt.booked_by.name if hasattr(appt, 'booked_by') and appt.booked_by else ''
                # Assuming no direct referral link on appointment model unless extended
                referral_name = '' 
                # Assuming discount is not directly on appointment fee, or 0 if not found
                discount_amount = 0.0 

                lines.append({
                    'dashboard_id': record.id,
                    'date': appt.appointment_date.date(),
                    'type': 'appointment',
                    'patient_id': appt.patient_id.id,
                    'name': appt.patient_id.name,
                    'mobile': appt.patient_id.contact_number,
                    'department': (appt.service_type or 'General').upper(),
                    'procedure': appt.appointment_type or 'Consultation',
                    'consultant': appt.doctor_id.name,
                    'executive': executive_name,
                    'referral': referral_name,
                    'amount': appt.fee,
                    'paid_today': paid_val, # Approx
                    'total_paid_amount': paid_val, # For appointments, paid usually equals fee if paid
                    'due_amount': appt.fee - paid_val,
                    'discount': discount_amount,
                    'state': appt.fee_status,
                    'sessions_total': 1,
                    'sessions_completed': 1 if appt.state == 'done' else 0,
                    'sessions_remaining': 0 if appt.state == 'done' else 1,
                    'source_ref': appt.display_name,
                })

            # 2. Service Bookings (New Sales)
            bookings = self.env['hospital.service.booking'].search([
                ('booking_date', '>=', date_from),
                ('booking_date', '<=', date_to)
            ])
            for booking in bookings:
                # Calculate payments made within date range
                paid_today_val = sum(p.amount for p in booking.booking_payment_ids if p.payment_date and date_from <= p.payment_date.date() <= date_to)
                
                # Determine executive, referral, and discount for service booking
                executive_name = booking.sales_representative_id.name if booking.sales_representative_id else ''
                referral_name = booking.referral_code_id.referrer_name if booking.referral_code_id else ''
                # Assuming discount is stored in a field like 'discount_amount' on the booking
                discount_amount = booking.discount_amount if hasattr(booking, 'discount_amount') else 0.0

                lines.append({
                    'dashboard_id': record.id,
                    'date': fields.Date.to_date(booking.booking_date),
                    'type': 'booking',
                    'patient_id': booking.patient_id.id,
                    'name': booking.patient_id.name,
                    'mobile': booking.patient_id.contact_number,
                    'department': (dict(booking.sale_order_id._fields['hospital_department'].selection).get(booking.sale_order_id.hospital_department, booking.sale_order_id.hospital_department) if booking.sale_order_id.hospital_department else 'SERVICE').upper(),
                    'procedure': booking.service_name,
                    'consultant': booking.service_provider_id.name,
                    'executive': executive_name,
                    'referral': referral_name,
                    'amount': booking.final_price,
                    'paid_today': paid_today_val,
                    'total_paid_amount': booking.total_paid_amount,
                    'due_amount': booking.remaining_amount,
                    'discount': discount_amount,
                    'state': booking.booking_payment_method,
                    'sessions_total': booking.sessions_included,
                    'sessions_completed': booking.sessions_completed,
                    'sessions_remaining': booking.sessions_remaining,
                    'source_ref': booking.name,
                })

            # 3. Session Payments (Installments)
            payments = self.env['hospital.service.session.payment'].search([
                ('payment_date', '>=', date_from),
                ('payment_date', '<=', date_to),
                ('paid_status', '=', True)
            ])
            for payment in payments:
                booking = payment.booking_id
                dept_code = booking.sale_order_id.hospital_department
                dept_label = dict(booking.sale_order_id._fields['hospital_department'].selection).get(dept_code, dept_code) if dept_code else 'SERVICE'
                
                # Determine executive, referral, and discount for session payment
                executive_name = payment.sales_representative_id.name if hasattr(payment, 'sales_representative_id') and payment.sales_representative_id else ''
                referral_name = booking.referral_code_id.referrer_name if booking and booking.referral_code_id else ''
                # Session payments are usually for a specific amount, discount applied at booking level
                discount_amount = 0.0 

                lines.append({
                    'dashboard_id': record.id,
                    'date': fields.Date.to_date(payment.payment_date),
                    'type': 'session',
                    'patient_id': payment.patient_id.id,
                    'name': payment.patient_id.name,
                    'mobile': payment.patient_mobile,
                    'department': dept_label.upper(),
                    'procedure': f"{payment.service_name} (S-{payment.session_number})",
                    'consultant': payment.provider_id.name,
                    'executive': executive_name,
                    'referral': referral_name,
                    'amount': payment.final_price,
                    'paid_today': payment.final_price, # Session payment is fully paid by definition if listed here? Context says paid_status=True
                    'total_paid_amount': booking.total_paid_amount if booking else payment.final_price,
                    'due_amount': 0.0,
                    'discount': discount_amount,
                    'state': payment.payment_method,
                    'sessions_total': booking.sessions_included if booking else 0,
                    'sessions_completed': booking.sessions_completed if booking else 0,
                    'sessions_remaining': booking.sessions_remaining if booking else 0,
                    'source_ref': booking.name if booking else payment.name,
                })

            # Create lines
            # Use 'new' to simulate creation if this method is called in onchange context, 
            # ideally write to transient if it exists.
            # But compute method on transient model with One2many might be tricky if not stored.
            # Transient One2many logic usually works if we assign iterables.
            
            # Sort by date
            lines.sort(key=lambda x: x['date'], reverse=True)
            
            # Using command format for One2many assignment
            record.report_line_ids = [(5, 0, 0)] + [(0, 0, val) for val in lines]

    @api.depends('start_date', 'end_date')
    def _compute_recent_patients(self):
        for record in self:
            if not record.start_date or not record.end_date:
                record.recent_patient_ids = False
                continue
                
            # Fetch patients created in range, limit to 10
            domain = [
                ('create_date', '>=', datetime.combine(record.start_date, datetime.min.time())),
                ('create_date', '<=', datetime.combine(record.end_date, datetime.max.time()))
            ]
            record.recent_patient_ids = self.env['hospital.patient'].search(domain, limit=10, order='create_date desc')

    @api.depends('name', 'start_date', 'end_date', 'report_line_ids')
    def _compute_kpi_data(self):
        for record in self:
            # Use Report Lines for consistency with the list view
            # This ensures "Total Paid Amount" matches the sum of "Paid Today" column
            if record.report_line_ids:
                record.total_paid_upto_today = sum(record.report_line_ids.mapped('paid_today'))
                record.total_revenue_today = record.total_paid_upto_today # Alias
                record.total_due_amount = sum(record.report_line_ids.mapped('due_amount'))
                record.total_sales_today = sum(record.report_line_ids.mapped('amount')) # Total Billed
            else:
                 record.total_paid_upto_today = 0.0
                 record.total_revenue_today = 0.0
                 record.total_due_amount = 0.0
                 record.total_sales_today = 0.0

            # Session KPIs (from Bookings in range) -> Can also use report lines if type='booking'
            # But retaining some specific search logic if safe, or switch to report lines for global consistency.
            # Let's stick to report lines for consistency where possible.
            bookings = record.report_line_ids.filtered(lambda l: l.type == 'booking')
            record.session_count = sum(bookings.mapped('sessions_total'))
            record.session_completed = sum(bookings.mapped('sessions_completed'))
            record.session_remaining = sum(bookings.mapped('sessions_remaining'))
            
            # Invoice Counts (Keep separate search as invoices might not map 1:1 to report lines which are appt/booking based)
            # ... (Keep existing invoice logic or improve) ...
            invoices = self.env['account.move'].search([
                ('invoice_date', '>=', record.start_date),
                ('invoice_date', '<=', record.end_date),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted')
            ])
            record.inv_total_count = len(invoices)
            record.inv_completed_count = len(invoices.filtered(lambda i: i.payment_state in ('paid', 'in_payment')))
            record.inv_paid_count = record.inv_completed_count
            record.inv_partial_count = len(invoices.filtered(lambda i: i.payment_state == 'partial'))
            record.inv_unpaid_count = len(invoices.filtered(lambda i: i.payment_state == 'not_paid'))

             # Appointments/Patients
            start_dt = datetime.combine(record.start_date, datetime.min.time())
            end_dt = datetime.combine(record.end_date, datetime.max.time())
            
            record.total_appointments_today = self.env['hospital.appointment'].search_count([
                ('appointment_date', '>=', start_dt), ('appointment_date', '<=', end_dt)
            ])
            record.new_patients_today = self.env['hospital.patient'].search_count([
                ('registration_date', '>=', start_dt), ('registration_date', '<=', end_dt)
            ])
            record.doctor_count = self.env['res.partner'].search_count([
                ('is_company', '=', False),
                 '|', ('category_id.name', 'ilike', 'doctor'), ('category_id.name', 'ilike', 'consultant')
            ])

            
            # New Patients in range
            record.new_patients_today = self.env['hospital.patient'].search_count([
                ('registration_date', '>=', start_dt),
                ('registration_date', '<=', end_dt)
            ])
            
            # Active Doctors (Static, not date dependent usually, or maybe available slots?)
            # Keeping it static for now as "Total Active Doctors"
            record.doctor_count = self.env['res.partner'].search_count([
                ('is_company', '=', False),
                '|',
                ('category_id.name', 'ilike', 'doctor'),
                ('category_id.name', 'ilike', 'consultant')
            ])

    @api.depends('start_date', 'end_date', 'report_line_ids')
    def _compute_dashboard_data(self):
        for record in self:
            # Pass dates to sub-methods if needed, using record.start_date/end_date
            data = {
                'service_distribution': self._get_service_distribution(),
                'revenue_trend': self._get_revenue_trend(),
                'top_treatments': self._get_top_treatments(),
                'patient_demographics': self._get_patient_demographics(),
                'top_consultants': self._get_top_consultants(),
                'revenue_source': self._get_revenue_source_split(),
                'city_mapping': self._get_city_mapping_data(),
                'top_customers': self._get_top_customers(),
                'department_summary': self._get_summary_by_field('department'),
                'procedure_summary': self._get_summary_by_field('procedure'),
                'executive_summary': self._get_summary_by_field('executive'), # Executive field usually 'sales_rep' or similar
                'provider_summary': self._get_summary_by_field('provider'),
                'grand_summary': self._get_grand_summary(),
                'manual_discount_summary': self._get_discount_summary('manual'),
                'referral_discount_summary': self._get_discount_summary('referral'),
                # For Quotations and Service Bookings, we might need direct DB queries or simpler aggregations
                'sale_quotation_summary': self._get_sale_quotation_summary(),
                'service_booking_summary': self._get_service_booking_summary(),
                'payment_status_summary': self._get_payment_status_summary(),
                'payment_status_summary': self._get_payment_status_summary(),
                'session_status_summary': self._get_session_status_summary(),
                'district_summary': self._get_district_summary(), # Now specific chart
                'division_summary': self._get_division_summary(),
                'thana_summary': self._get_thana_summary(),
                'invoice_status_summary': self._get_invoice_status_summary(),
            }
            record.dashboard_data = json.dumps(data)

    def _get_service_distribution(self):
        """Pie Chart: Distribution of Service Types"""
        # Note: Chart data filtering by date is complex in _compute chain; 
        # for MVP we might keep charts global or update them to respect self.start_date/end_date
        domain = []
        if self.start_date and self.end_date:
            domain = [
                ('appointment_date', '>=', datetime.combine(self.start_date, datetime.min.time())),
                ('appointment_date', '<=', datetime.combine(self.end_date, datetime.max.time()))
            ]
            
        data = self.env['hospital.appointment'].read_group(
            domain=domain, 
            fields=['service_type'], 
            groupby=['service_type']
        )
        
        labels = []
        counts = []
        service_type_map = dict(self.env['hospital.appointment'].fields_get(allfields=['service_type'])['service_type']['selection'])
        
        for group in data:
            s_type = group.get('service_type')
            if s_type:
                labels.append(service_type_map.get(s_type, s_type))
                counts.append(group.get('service_type_count', 0))
                
        if not counts:
             labels = ['No Data']
             counts = [0]

        return {
            'labels': labels,
            'datasets': [{
                'data': counts,
                'backgroundColor': ['#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0', '#9966FF']
            }]
        }

    def _get_revenue_trend(self):
        """Line Chart: Revenue Trend"""
        # If filter is 'today', show hours? If 'month', show days.
        # For simplicity, let's show last 7 days ending at end_date
        end_d = self.end_date or fields.Date.today()
        dates = []
        revenues = []
        
        for i in range(6, -1, -1):
            date_val = end_d - timedelta(days=i)
            dates.append(date_val.strftime('%d %b'))
            
            # Payments on that specific day
            daily_payments = self.env['account.payment'].search([
                ('date', '=', date_val),
                ('state', '=', 'posted')
            ])
            revenues.append(sum(daily_payments.mapped('amount')))
            
        return {
            'labels': dates,
            'datasets': [{
                'label': 'Revenue',
                'data': revenues,
                'borderColor': '#36A2EB',
                'fill': False
            }]
        }

    def _get_top_treatments(self):
        """Bar Chart: Top Treatments/Procedures"""
        # Filtered Data
        lines = self.report_line_ids
        if not lines:
            return {}
            
        counts = {}
        for line in self.report_line_ids:
            # Use procedure name
            proc = line.procedure or 'Unknown'
            counts[proc] = counts.get(proc, 0) + 1
            
        # Top 5
        sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:5]
        
        return {
            'labels': [x[0] for x in sorted_items],
            'datasets': [{
                'label': 'Count',
                'data': [x[1] for x in sorted_items],
                'backgroundColor': 'rgba(75, 192, 192, 0.2)',
                'borderColor': 'rgba(75, 192, 192, 1)',
                'borderWidth': 1
            }]
        }

    def _get_patient_demographics(self):
        """Pie Chart: Patient Gender Distribution (Active in Period)"""
        # Filtered Data
        lines = self.report_line_ids
        if not lines:
            return {}
            
        # Unique patients in this period
        patients = [line.patient_id for line in lines if line.patient_id]
        
        gender_counts = {'male': 0, 'female': 0, 'others': 0}
        for patient in patients:
            if patient.gender in gender_counts:
                gender_counts[patient.gender] += 1
            else:
                 # Default or unknown
                 pass
                 
        return {
            'labels': ['Male', 'Female', 'Others'],
            'datasets': [{
                'data': [gender_counts['male'], gender_counts['female'], gender_counts['others']],
                'backgroundColor': ['#36A2EB', '#FF6384', '#FFCE56']
            }]
        }

    def _get_top_consultants(self):
        """Horizontal Bar: Top Consultants by Revenue"""
        # Filtered Data
        lines = self.report_line_ids
        if not lines:
            return {}
            
        # Aggregate data from report lines
        consultants = {}
        consultants = {}
        consultants = {}
        for line in lines:
            # Filter for Sales (Appointments + Bookings) to avoid double counting sessions
            if line.type not in ('appointment', 'booking'):
                continue
            if not line.consultant:
                continue
            if line.consultant not in consultants:
                consultants[line.consultant] = 0.0
            consultants[line.consultant] += line.total_paid_amount
            
        # Sort and take top 5
        sorted_consultants = sorted(consultants.items(), key=lambda x: x[1], reverse=True)[:5]
        
        labels = [item[0] for item in sorted_consultants]
        data = [item[1] for item in sorted_consultants]
        
        return {
            'labels': labels,
            'datasets': [{
                'label': 'Sales Generated',
                'data': data,
                'backgroundColor': '#36A2EB',
            }]
        }

    def _get_revenue_source_split(self):
        """Pie Chart: Revenue by Source (Appt vs Booking vs Session)"""
        # Filtered Data
        lines = self.report_line_ids
        if not lines:
            return {}
            
        sources = {'appointment': 0.0, 'booking': 0.0, 'session': 0.0}
        for line in lines:
            if line.type in sources:
                # Use Amount for Sales Split
                sources[line.type] += line.total_paid_amount
                
        return {
            'labels': ['Appointments', 'Service Bookings', 'Session Installments'],
            'datasets': [{
                'data': [sources['appointment'], sources['booking'], sources['session']],
                'backgroundColor': ['#FF6384', '#36A2EB', '#FFCE56']
            }]
        }

    def _get_geo_analytics(self):
        """
        Aggregate Key Metrics by Geography (Division, District, Thana)
        Returns data for Charts, Lists, and Maps.
        """
        # Filtered Data
        lines = self.report_line_ids
        if not lines:
            return {}

        # 1. Fetch Coordinates (Bulk)
        # We need coordinates to create maps.
        # Fetch all districts and thanas with lat/long
        districts = self.env['bangladesh.district'].search([('latitude', '!=', 0)])
        thanas = self.env['bangladesh.thana'].search([('latitude', '!=', 0)])
        
        # Coords Maps: {normalized_name: {'lat': x, 'lng': y}}
        # Note: We rely on name matching. Ideally used IDs but charts use names.
        dist_coords = {d.name: {'lat': d.latitude, 'lng': d.longitude} for d in districts}
        thana_coords = {t.name: {'lat': t.latitude, 'lng': t.longitude} for t in thanas}

        # 2. Aggregation Containers
        # Structure: {name: {'revenue': 0.0, 'count': 0, 'dept': set(), 'proc': set()}}
        div_agg = {}   
        dist_agg = {}  
        thana_agg = {} 
        
        # 3. CRM City Mapping for Normalization (Map Consistency)
        all_mappings = self.env['crm.city.mapping'].search([])
        mapping_dict = {m.input_city.lower(): m.district_id for m in all_mappings}

        # 4. Iterate & Aggregate
        processed_refs = set()
        for line in lines:
            if line.source_ref and line.source_ref in processed_refs:
                continue
            if line.source_ref:
                processed_refs.add(line.source_ref)

            patient = line.patient_id
            paid = line.total_paid_amount
            
            if not patient: continue
            
            # Extract Metrics helpers
            # Fix: The report line model uses Char fields, NOT Many2one relations for these aggregated lines
            dept_name = line.department 
            # Note: The model does NOT have product_id, it has 'procedure' as Char
            proc_name = line.procedure 
            
            # Aggregation Helper
            def update_agg(agg, key, line_paid, line_dept, line_proc):
                if key not in agg: 
                    agg[key] = {
                        'revenue': 0.0, 'count': 0, 
                        'depts': set(), 'procs': set(), 'products': set()
                    }
                agg[key]['revenue'] += line_paid
                agg[key]['count'] += 1
                if line_dept: agg[key]['depts'].add(line_dept)
                
                # We use 'procedure' field as proxy for product/service diversity
                if line_proc: 
                    agg[key]['products'].add(line_proc)
                    agg[key]['procs'].add(line_proc) 

            # Division
            if patient.division_id:
                update_agg(div_agg, patient.division_id.name, paid, dept_name, proc_name)
            
            # District (With Mapping Normalization)
            if patient.district_id:
                raw_dist = patient.district_id.name
                final_dist = mapping_dict.get(raw_dist.lower(), raw_dist)
                update_agg(dist_agg, final_dist, paid, dept_name, proc_name)
                
            # Thana
            if patient.thana_id:
                update_agg(thana_agg, patient.thana_id.name, paid, dept_name, proc_name)

        # 5. Format for JSON (Convert sets to counts)
        def format_map_data(agg_dict, coord_dict):
            stats = []
            for k, v in agg_dict.items():
                # Add coordinates if available
                coords = coord_dict.get(k)
                
                stats.append({
                    'id': k,
                    'value': v['revenue'],
                    'count': v['count'],
                    'dept_count': len(v['depts']), # Unique Departments
                    'prod_count': len(v['products']), # Unique Products
                    # Coordinates (Explicitly passed)
                    'lat': coords['lat'] if coords else None,
                    'lng': coords['lng'] if coords else None
                })
            return stats

        def format_list(agg_dict, limit=None):
            items = sorted([
                {'name': k, 'revenue': v['revenue'], 'patient_count': v['count']} 
                for k, v in agg_dict.items()
            ], key=lambda x: x['revenue'], reverse=True)
            return items[:limit] if limit else items
            
        def format_chart(agg_dict, label, metric='revenue'):
            # Chart only supports single metric for now
            sorted_items = sorted(agg_dict.items(), key=lambda x: x[1][metric], reverse=True)[:20]
            labels = [k for k, v in sorted_items]
            values = [v[metric] for k, v in sorted_items]
            return {
                'labels': labels,
                'datasets': [{
                    'label': label,
                    'data': values,
                    'backgroundColor': '#0097e6' if metric == 'revenue' else '#e1b12c'
                }]
            }

        geo_maps = {
            'district_stats': format_map_data(dist_agg, dist_coords),
            'thana_stats': format_map_data(thana_agg, thana_coords)
        }

        return {
            'charts': {
                'division_revenue': format_chart(div_agg, "Revenue by Division", 'revenue'),
                'district_revenue': format_chart(dist_agg, "Revenue by District", 'revenue'),
                'thana_revenue': format_chart(thana_agg, "Revenue by Thana", 'revenue'),
            },
            'lists': {
                'division': format_list(div_agg),
                'district': format_list(dist_agg), 
                'thana': format_list(thana_agg, 50),
            },
            'maps': geo_maps
        }

    def _compute_dashboard_data(self):
        """Compute JSON data for the dashboard"""
        for record in self:
            # ... (Existing Logic) ...
            
            # Geo Analytics
            geo_data = record._get_geo_analytics()
            
            data = {
                # ... (Existing Summaries) ...
                'service_distribution': record._get_service_distribution(),
                'department_summary': record._get_department_summary(),
                'procedure_summary': record._get_procedure_summary(),
                'top_treatments': record._get_top_treatments(),
                'session_status_summary': record._get_session_status_summary(),
                
                # Updated Geo Data
                'geo_charts': geo_data.get('charts', {}),
                'geo_lists': geo_data.get('lists', {}),
                'geo_maps': geo_data.get('maps', {}),
                
                # ... (Performance/Fin) ...
                'executive_summary': record._get_executive_summary(),
                'provider_summary': record._get_provider_summary(),
                'top_consultants': record._get_top_consultants(),
                'invoice_status_summary': record._get_invoice_status_summary(),
                'revenue_source': record._get_revenue_source_summary(),
                'top_customers': record._get_top_customers(),
                'sale_quotation_summary': record._get_sale_quotation_summary(),
                'service_booking_summary': record._get_service_booking_summary(),
                'referral_discount_summary': record._get_referral_discount_summary(),
                'payment_status_summary': record._get_payment_status_summary(),
            }
            record.dashboard_data = json.dumps(data, default=str)

    def _format_bar_chart(self, data_map, label):
        sorted_items = sorted(data_map.items(), key=lambda x: x[1], reverse=True)
        return self._format_chart_data(sorted_items, label)

    def _format_chart_data(self, sorted_items, label):
        return {
            'labels': [x[0] for x in sorted_items],
            'datasets': [{'label': label, 'data': [x[1] for x in sorted_items], 'backgroundColor': '#36A2EB'}]
        }

    def _get_top_customers(self):
        """Bar Chart: Top 10 Customers by Paid Amount"""
        # Filtered Data
        lines = self.report_line_ids
        if not lines:
            return {}
            
        customers = {}
        customers = {}
        for line in lines:
            # Focus on Sales
            if line.type not in ('appointment', 'booking'):
                continue
            customers[line.name] = customers.get(line.name, 0.0) + line.total_paid_amount
            
        sorted_cust = sorted(customers.items(), key=lambda x: x[1], reverse=True)[:10]
        return {
            'labels': [x[0] for x in sorted_cust],
            'datasets': [{'label': 'Revenue (Paid)', 'data': [x[1] for x in sorted_cust], 'backgroundColor': '#36A2EB'}]
        }

    def _get_invoice_status_summary(self):
        """Pie Chart: Invoice Status Distribution"""
        # Use computed fields or search again if needed
        # We can use the counts computed in KPI for consistency
        data = [self.inv_completed_count, self.inv_partial_count, self.inv_unpaid_count]
        labels = ['Fully Paid', 'Partially Paid', 'Unpaid']
        
        # If all 0, return empty? Or display 0s?
        if sum(data) == 0:
             return {}
             
        return {
            'labels': labels,
            'datasets': [{
                'data': data,
                'backgroundColor': ['#28a745', '#17a2b8', '#dc3545'] # Green, Indo, Red
            }]
        }

    def _get_summary_by_field(self, field_type):
        """Generic summary for Department, Procedure, etc."""
        # Filtered Data
        lines = self.report_line_ids
        if not lines:
            return {}
            
        counts = {}
        mapping = {
            'department': 'department',
            'procedure': 'procedure',
            'provider': 'consultant',
            'executive': 'executive' 
        }
        
        attr = mapping.get(field_type)
        if not attr: return {}
        
        processed_refs = set()
        for line in lines:
            if line.source_ref and line.source_ref in processed_refs:
                continue
            if line.source_ref:
                processed_refs.add(line.source_ref)

            # Focus on Sales/Revenue
            val = getattr(line, attr, 'Undefined') or 'Undefined'
            counts[val] = counts.get(val, 0.0) + line.total_paid_amount # Revenue = Total Paid Amount
            
        sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:10]
        return {
            'labels': [x[0] for x in sorted_items],
            'datasets': [{'label': 'Revenue', 'data': [x[1] for x in sorted_items], 'backgroundColor': '#4BC0C0'}]
        }

    # Wrapper methods to restore backward compatibility and fix AttributeErrors
    def _get_department_summary(self):
        return self._get_summary_by_field('department')

    def _get_procedure_summary(self):
        return self._get_summary_by_field('procedure')

    def _get_provider_summary(self):
        return self._get_summary_by_field('provider')

    def _get_executive_summary(self):
        return self._get_summary_by_field('executive')

    def _get_session_status_summary(self):
        # Counts from logic
        return {
            'labels': ['Completed', 'Remaining'],
            'datasets': [{
                'data': [self.session_completed, self.session_remaining],
                'backgroundColor': ['#28a745', '#ffc107']
            }]
        }
        
    def _get_revenue_source_summary(self):
        return self._get_revenue_source_split()
        
    def _get_referral_discount_summary(self):
         return self._get_discount_summary('referral')
         
    def _get_payment_status_summary(self):
        return self._get_invoice_status_summary()

    def _get_grand_summary(self):
        """Pie Chart: Grand Summary (Revenue Share)"""
        # Similar to Revenue Source split but maybe cleaner?
        return self._get_revenue_source_split()

    def _get_discount_summary(self, discount_type):
        """Chart: Discounts Given (Manual vs Referral)"""
        # Since we don't have discount amounts on lines easily, we count occurrences or sum amounts if available.
        # Let's use report lines 'referral' field for Referral Summary.
        # For Manual, we assume it's implicit in price difference, hard to track without field.
        # Let's implement Referral Summary strictly based on 'referral' field presence.
        
        if discount_type == 'referral':
            # Filtered Data
            lines = self.report_line_ids
            if not lines: return {}
            
            counts = {}
            for line in lines:
                if hasattr(line, 'referral') and line.referral:
                    # Referral Commission usually based on Sales Amount
                    # Using total_paid_amount as 'Revenue' proxy or original amount?
                    # User asked for 'Revenue = Total Paid Amount'
                    if hasattr(line, 'amount'):
                         val = line.amount
                    else:
                         val = line.total_paid_amount
                    
                    counts[line.referral] = counts.get(line.referral, 0.0) + val
            
            # Top 10 Referrers
            sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:10]
            if not sorted_items: return {}
            
            return {
                'labels': [x[0] for x in sorted_items],
                'datasets': [{'label': 'Referral Revenue', 'data': [x[1] for x in sorted_items], 'backgroundColor': '#FF9F40'}]
            }
        
        # Manual: Placeholder or if we had a field 'is_manual_discount'
        return {}

    def _get_sale_quotation_summary(self):
         """Pie Chart: Quotations by State"""
         # Filtered Domain
         domain = [('date_order', '>=', self.start_date), ('date_order', '<=', self.end_date)]
         data = self.env['sale.order'].read_group(domain, ['state'], ['state'])
         
         labels = []
         counts = []
         state_map = dict(self.env['sale.order'].fields_get(allfields=['state'])['state']['selection'])
         
         for group in data:
             state = group.get('state')
             labels.append(state_map.get(state, state))
             counts.append(group.get('state_count'))
             
         return {
            'labels': labels,
            'datasets': [{'data': counts, 'backgroundColor': ['#C9CBCF', '#36A2EB', '#4BC0C0']}]
         }

    def _get_service_booking_summary(self):
         """Pie Chart: Service Bookings by Status (Revenue)"""
         # Filtered Data
         lines = self.report_line_ids
         if not lines: return {}
         
         counts = {}
         processed_refs = set()
         
         for line in lines:
             if line.type != 'booking': continue
             
             # Deduplicate
             if line.source_ref and line.source_ref in processed_refs:
                 continue
             if line.source_ref:
                 processed_refs.add(line.source_ref)

             # Use 'manual_state' if available? Or payment method 'state'?
             # Line model has 'state' which maps to 'booking_payment_method' in _compute_report_lines
             val = line.state or 'Undefined'
             # Sum Revenue (Total Paid) as requested
             counts[val] = counts.get(val, 0) + line.total_paid_amount
                 
         return {
            'labels': list(counts.keys()),
            'datasets': [{'data': list(counts.values()), 'backgroundColor': ['#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0']}]
         }

    def _get_payment_status_summary(self):
        """Pie/Doughnut Chart: Paid vs Unpaid Amount"""
        lines = self.report_line_ids
        if not lines: return {}
        
        # Deduplication for accuracy
        total_paid = 0.0
        total_due = 0.0
        processed_refs = set()
        
        for l in lines:
             if l.source_ref and l.source_ref in processed_refs:
                 continue
             if l.source_ref:
                 processed_refs.add(l.source_ref)
                 
             total_paid += l.total_paid_amount
             
             # Due Amount handling (if available on object, 'due_amount' needs to be in DataLine)
             # _get_global_analytics_lines currently does NOT populate 'due_amount' explicitly except via full object access?
             # Wait, DataLine uses **l dict. I need to ensure 'due_amount' is in the dict in _get_global_analytics_lines
             # Use safe fallback
             if hasattr(l, 'due_amount'):
                 total_due += l.due_amount
             elif hasattr(l, 'amount') and hasattr(l, 'total_paid_amount'):
                 total_due += (l.amount - l.total_paid_amount)
        
        return {
            'labels': ['Paid Amount', 'Due Amount'],
            'datasets': [{
                'data': [total_paid, total_due],
                'backgroundColor': ['#36A2EB', '#FF6384']
            }]
        }

    def _get_session_status_summary(self):
        """Pie/Doughnut Chart: Completed vs Remaining Sessions"""
        lines = self.report_line_ids
        if not lines: return {}
        
        completed = sum(l.sessions_completed for l in lines)
        remaining = sum(l.sessions_remaining for l in lines)
        
        return {
            'labels': ['Completed Sessions', 'Remaining Sessions'],
            'datasets': [{
                'data': [completed, remaining],
                'backgroundColor': ['#4BC0C0', '#FFCE56']
            }]
        }

    def _get_district_summary(self):
        """Bar Chart: Top 10 Districts by Patient Count"""
        lines = self.report_line_ids
        if not lines: return {}
        
        counts = {}
        for line in lines:
            patient = line.patient_id
            if patient and patient.district_id:
                city = patient.district_id.name
                counts[city] = counts.get(city, 0) + 1
        
        sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:10]
        
        return {
            'labels': [x[0] for x in sorted_items],
            'datasets': [{
                'label': 'Patient Count',
                'data': [x[1] for x in sorted_items],
                'backgroundColor': '#9966FF'
            }]
        }

    def action_refresh_dashboard(self):
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
    
    def action_generate_report_pdf(self):
        self.ensure_one()
        # Prepare context for the report
        data = {
            'form': {
                'start_date': self.start_date,
                'end_date': self.end_date,
                'report_type': 'daily' if self.filter_type == 'today' else 'monthly' # Simple mapping
            }
        }
        # Use existing report action (check offering_report.py for what it expects)
        # Actually, offering_report_wizard usually calls the report. 
        # We can call the report action directly if we pass the right docids.
        # But offering report might expect specific wizard data.
        # Let's trigger the wizard action but pre-fill it? 
        # Or better, just call the report action passing 'self' if the report accepts it, 
        # OR create a wizard record and return its report action.
        
        # Simpler: Create a wizard and execute its print method
        wizard = self.env['hospital.offering.report.wizard'].create({
            'start_date': self.start_date,
            'end_date': self.end_date,
            'report_type': 'daily' if self.filter_type == 'today' else 'monthly'
        })
        return wizard.action_print_report_pdf()

    def action_generate_report_excel(self):
        self.ensure_one()
        wizard = self.env['hospital.offering.report.wizard'].create({
            'start_date': self.start_date,
            'end_date': self.end_date,
            'report_type': 'daily' if self.filter_type == 'today' else 'monthly'
        })
        return wizard.action_print_report_excel()

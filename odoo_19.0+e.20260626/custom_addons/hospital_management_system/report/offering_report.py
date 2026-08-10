from odoo import models, api, fields
import pytz

class HospitalOfferingReport(models.AbstractModel):
    _name = 'report.hospital_management_system.report_offering_document'
    _description = 'Daily Sales & Appointment Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        # Ensure date_from/to are Date objects for strict comparison
        date_from = fields.Date.to_date(data.get('date_from'))
        date_to = fields.Date.to_date(data.get('date_to'))
        
        report_scope = data.get('report_scope', 'combined')
        group_by = data.get('group_by', 'none') # New Parameter
        
        report_data = []
        
        # 1. Fetch APPOINTMENTS
        if report_scope in ['appointment', 'combined']:
            domain = [
                ('appointment_date', '>=', date_from),
                ('appointment_date', '<=', date_to)
            ]
            appointments = self.env['hospital.appointment'].search(domain)
            for appt in appointments:
                dept = appt.service_type if appt.service_type else 'General'
                
                paid_total_val = 0.0
                paid_today_val = 0.0
                
                if appt.invoice_ids:
                    # Logic 1: Trust Invoices
                    for inv in appt.invoice_ids:
                        paid_amt = inv.amount_total - inv.amount_residual
                        paid_total_val += paid_amt
                    
                    # Strict Logic: "Paid Today" means "Paid ON Appointment Date" (Timezone Aware)
                    # Convert Appointment UTC -> User TZ
                    user_tz = pytz.timezone(self.env.context.get('tz') or self.env.user.tz or 'UTC')
                    appt_utc = pytz.utc.localize(appt.appointment_date)
                    appt_local_date = appt_utc.astimezone(user_tz).date()

                    if appt.payment_date and appt.payment_date == appt_local_date:
                        paid_today_val = paid_total_val

                else:
                    # Logic 2: Trust Fee Records
                    fees = appt.fee_ids
                    paid_total_val = sum(f.amount_paid for f in fees)
                    for f in fees:
                        if f.payment_date:
                            p_date = f.payment_date.date()
                            if date_from <= p_date <= date_to:
                                paid_today_val += f.amount_paid
                
                # Fix: If Status is 'Not Paid' (whether invoice exists or not), force Paid to 0.
                mode_val = appt.fee_status
                if appt.payment_state == 'not_paid':
                    paid_total_val = 0.0
                    paid_today_val = 0.0
                    mode_val = 'not_paid'

                report_data.append({
                    'type': 'appointment',
                    'date': appt.appointment_date,
                    'department': dept.upper() if dept else '',
                    'name': appt.patient_id.name,
                    'age': appt.patient_id.age,
                    'contact': appt.patient_id.contact_number,
                    'city': appt.patient_id.district_id.name or '',
                    'procedure': appt.appointment_type or 'Consultation',
                    'case': 'NEW' if appt.is_first_visit else 'OLD',
                    'amount': appt.fee,
                    'paid_total': paid_total_val,
                    'paid_today': paid_today_val, 
                    'due_amount': appt.fee - paid_total_val,
                    'mode': mode_val, # Updated to use calculated mode
                    'consultant': appt.doctor_id.name,
                    'executive': appt.booked_by.name,
                    'provider': appt.doctor_id.name,
                    'referred': '',
                    'sess_total': '-', 
                    'sess_done': '-',
                    'sess_rem': '-',
                    'raw_date': appt.appointment_date
                })

        # 2. Fetch NEW SERVICE SALES
        if report_scope in ['service', 'combined']:
            domain = [
                ('booking_date', '>=', date_from),
                ('booking_date', '<=', date_to)
            ]
            bookings = self.env['hospital.service.booking'].search(domain)
            for booking in bookings:
                dept = booking.sale_order_id.hospital_department if booking.sale_order_id else 'Service'
                
                paid_today_val = 0.0
                for payment in booking.booking_payment_ids:
                    if payment.payment_date:
                        p_date = payment.payment_date.date()
                        if date_from <= p_date <= date_to:
                            paid_today_val += payment.amount

                report_data.append({
                    'type': 'booking',
                    'date': booking.booking_date,
                    'department': dict(booking.sale_order_id._fields['hospital_department'].selection).get(dept, dept).upper() if dept else 'SERVICE',
                    'name': booking.patient_id.name,
                    'contact': booking.patient_id.contact_number,
                    'procedure': booking.service_name,
                    'amount': booking.final_price, 
                    'paid_total': booking.total_paid_amount, 
                    'paid_today': paid_today_val,
                    'due_amount': booking.remaining_amount,
                    'mode': booking.booking_payment_method,
                    'consultant': booking.service_provider_id.name,
                    'executive': booking.sales_representative_id.name,
                    'provider': booking.service_provider_id.name,
                    'referred': booking.referral_code_id.referrer_name,
                    'sess_total': booking.sessions_included,
                    'sess_done': booking.sessions_completed,
                    'sess_rem': booking.sessions_remaining,
                    'raw_date': booking.booking_date
                })

        # 3. Fetch SESSION PAYMENTS
        if report_scope in ['service', 'combined']:
            domain = [
                ('payment_date', '>=', date_from),
                ('payment_date', '<=', date_to),
                ('paid_status', '=', True)
            ]
            payments = self.env['hospital.service.session.payment'].search(domain)
            
            for payment in payments:
                booking = payment.booking_id
                dept = booking.sale_order_id.hospital_department if booking.sale_order_id else 'Service'

                report_data.append({
                    'type': 'session',
                    'date': payment.payment_date,
                    'department': dict(booking.sale_order_id._fields['hospital_department'].selection).get(dept, dept).upper() if dept else 'SERVICE',
                    'name': payment.patient_id.name,
                    'contact': payment.patient_mobile,
                    'procedure': f"{payment.service_name} (S-{payment.session_number})",
                    'amount': payment.final_price, 
                    'paid_total': payment.final_price, 
                    'paid_today': payment.final_price, 
                    'due_amount': 0.0, 
                    'mode': payment.payment_method,
                    'consultant': payment.provider_id.name,
                    'executive': payment.sales_representative_id.name,
                    'provider': payment.provider_id.name,
                    'referred': booking.referral_code_id.referrer_name,
                    'sess_total': booking.sessions_included,
                    'sess_done': booking.sessions_completed,
                    'sess_rem': booking.sessions_remaining,
                    'raw_date': payment.payment_date
                })

        # Sort by Date (Default sort)
        report_data.sort(key=lambda x: x['raw_date'], reverse=False)
        
        # Calculate Grand Totals
        # Calculate Grand Totals
        total_amount = sum(item['amount'] for item in report_data)
        total_paid_total = sum(item['paid_total'] for item in report_data)
        total_paid_today = sum(item['paid_today'] for item in report_data)
        total_due = sum(item['due_amount'] for item in report_data)

        # POST-PROCESSING: GROUP DATA
        grouped_data = {}
        if group_by != 'none' and group_by:
            # Sort by group key first for cleaner reporting if we were streaming, 
            # but dictionary grouping doesn't strictly need it.
            
            for item in report_data:
                key = ''
                if group_by == 'department':
                    key = item.get('department') or 'Undefined'
                elif group_by == 'consultant':
                    key = item.get('consultant') or 'Undefined'
                elif group_by == 'executive':
                    key = item.get('executive') or 'Undefined'
                elif group_by == 'provider':
                    key = item.get('provider') or 'Undefined'
                
                if key not in grouped_data:
                    grouped_data[key] = {
                        'lines': [], 
                        'total_amount': 0.0, 
                        'total_paid_total': 0.0, 
                        'total_paid_today': 0.0, 
                        'total_due': 0.0
                    }
                
                grouped_data[key]['lines'].append(item)
                grouped_data[key]['total_amount'] += item['amount']
                grouped_data[key]['total_paid_total'] += item['paid_total']
                grouped_data[key]['total_paid_today'] += item['paid_today']
                grouped_data[key]['total_due'] += item['due_amount']
        
        # SUMMARY CALCULATIONS
        summary_keys = ['department', 'procedure', 'consultant', 'executive', 'provider']
        summaries = {k: {} for k in summary_keys}
        
        grand_summary = {
            'appointment': {'count': 0, 'amount': 0.0, 'paid_total': 0.0, 'paid_today': 0.0, 'due': 0.0},
            'service': {'count': 0, 'amount': 0.0, 'paid_total': 0.0, 'paid_today': 0.0, 'due': 0.0}
        }

        for item in report_data:
            # Grand Summary Split
            g_key = 'appointment' if item['type'] == 'appointment' else 'service'
            grand_summary[g_key]['count'] += 1
            grand_summary[g_key]['amount'] += item['amount']
            grand_summary[g_key]['paid_total'] += item['paid_total']
            grand_summary[g_key]['paid_today'] += item['paid_today']
            grand_summary[g_key]['due'] += item['due_amount']

            # Detailed Summaries
            for key in summary_keys:
                val = item.get(key) or 'Undefined'
                if val not in summaries[key]:
                    summaries[key][val] = {
                        'count': 0, 'amount': 0.0, 
                        'paid_total': 0.0, 'paid_today': 0.0, 'due': 0.0,
                        'sess_total': 0, 'sess_done': 0, 'sess_rem': 0
                    }
                
                s_data = summaries[key][val]
                s_data['count'] += 1
                s_data['amount'] += item['amount']
                s_data['paid_total'] += item['paid_total']
                s_data['paid_today'] += item['paid_today']
                s_data['due'] += item['due_amount']
                
                # Session info (handle '-' which means N/A)
                if item['sess_total'] != '-': s_data['sess_total'] += int(item['sess_total'])
                if item['sess_done'] != '-': s_data['sess_done'] += int(item['sess_done'])
                if item['sess_rem'] != '-': s_data['sess_rem'] += int(item['sess_rem'])

        return {
            'doc_ids': docids,
            'doc_model': 'hospital.offering.report.wizard',
            'data': data,
            'date_from': date_from,
            'date_to': date_to,
            'report_scope': report_scope,
            'group_by': group_by,
            'report_type': data.get('report_type', 'daily'), # Pass to Template
            'report_data': report_data,    # Flat list (for non-grouped view)
            'grouped_data': grouped_data,  # Dictionary (for grouped view)
            'summaries': summaries,        # NEW: Detailed summaries
            'grand_summary': grand_summary,# NEW: Appointment vs Service split
            'total_amount': total_amount,
            'total_paid_total': total_paid_total,
            'total_paid_today': total_paid_today,
            'total_due': total_due,
        }

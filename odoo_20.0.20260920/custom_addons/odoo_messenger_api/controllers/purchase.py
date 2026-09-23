# -*- coding: utf-8 -*-
import json
import base64
from odoo import http, fields, _
from odoo.http import request

from datetime import datetime, timedelta

class PurchaseController(http.Controller):

    def _get_purchase_access_domain(self, user):
        """Returns the base domain for purchases the user can see."""
        if user.has_group('purchase.group_purchase_manager') or user.has_group('base.group_system') or user.is_admin:
            return []
        if user.has_group('purchase.group_purchase_user'):
            return ['|', ('user_id', '=', user.id), ('message_partner_ids', 'in', [user.partner_id.id])]
        return [('id', '=', -1)] # No access

    @http.route('/messenger/api/v1/purchase/dashboard', type='http', auth='user', methods=['GET'], csrf=False)
    
    def get_purchase_dashboard(self, **kwargs):
        user = request.env.user
        domain = self._get_purchase_access_domain(user)
        if domain == [('id', '=', -1)]:
            return request.make_json_response({'error': 'Access Denied'}, status=403)

        Purchase = request.env['purchase.order'].sudo()
        
        # Base stats for "Last 7 Days"
        seven_days_ago = fields.Datetime.now() - timedelta(days=7)
        recent_domain = domain + [('date_order', '>=', seven_days_ago)]
        recent_orders = Purchase.search(recent_domain)
        
        purchased_last_7 = sum(recent_orders.filtered(lambda o: o.state in ['purchase', 'done']).mapped('amount_total'))
        rfqs_sent_last_7 = len(recent_orders.filtered(lambda o: o.state == 'sent'))
        
        all_orders = Purchase.search(domain)
        confirmed_orders = all_orders.filtered(lambda o: o.state in ['purchase', 'done'])
        avg_order_value = sum(confirmed_orders.mapped('amount_total')) / len(confirmed_orders) if confirmed_orders else 0.0

        # Lead time approximation (Difference between date_order and earliest receipt)
        # For simplicity, we can fetch the company's default lead time or calculate an average
        lead_time = request.env.company.po_lead if hasattr(request.env.company, 'po_lead') else 0

        # Counts grouped by status
        # To Send (draft)
        to_send = Purchase.search_count(domain + [('state', '=', 'draft')])
        # Waiting (sent)
        waiting = Purchase.search_count(domain + [('state', '=', 'sent')])
        # Late (purchase orders where receipt date is past)
        late = Purchase.search_count(domain + [('state', 'in', ['purchase', 'done']), ('date_planned', '<', fields.Datetime.now())])

        # My RFQs vs All filtering
        my_domain = domain + [('user_id', '=', user.id)]
        my_to_send = Purchase.search_count(my_domain + [('state', '=', 'draft')])
        my_waiting = Purchase.search_count(my_domain + [('state', '=', 'sent')])
        my_late = Purchase.search_count(my_domain + [('state', 'in', ['purchase', 'done']), ('date_planned', '<', fields.Datetime.now())])

        return request.make_json_response({
            'avg_order_value': avg_order_value,
            'purchased_last_7_days': purchased_last_7,
            'lead_time_days': lead_time,
            'rfqs_sent_last_7_days': rfqs_sent_last_7,
            'counts': {
                'all': {'to_send': to_send, 'waiting': waiting, 'late': late},
                'my': {'to_send': my_to_send, 'waiting': my_waiting, 'late': my_late}
            }
        })

    @http.route('/messenger/api/v1/purchase/rfqs', type='jsonrpc', auth='user', methods=['POST'], csrf=False)
    
    def get_rfqs(self, **kwargs):
        payload = request.get_json_data()
        user = request.env.user
        
        domain = self._get_purchase_access_domain(user)
        if domain == [('id', '=', -1)]:
             return {'error': 'Access Denied'}
             
        # Filters
        filter_type = payload.get('filter', 'all')
        if filter_type == 'my':
            domain.append(('user_id', '=', user.id))
        elif filter_type == 'draft':
            domain.append(('state', '=', 'draft'))
        elif filter_type == 'sent':
            domain.append(('state', '=', 'sent'))
        elif filter_type == 'purchase':
            domain.append(('state', 'in', ['purchase', 'done']))
            
        status_filter = payload.get('status')
        if status_filter == 'to_send':
             domain.append(('state', '=', 'draft'))
        elif status_filter == 'waiting':
             domain.append(('state', '=', 'sent'))
        elif status_filter == 'late':
             domain.extend([('state', 'in', ['purchase', 'done']), ('date_planned', '<', fields.Datetime.now())])
             
        # Search
        search_query = payload.get('search', '').strip()
        if search_query:
            domain.append('|', '|', '|', '|',
                          ('name', 'ilike', search_query),
                          ('partner_id.name', 'ilike', search_query),
                          ('partner_id.phone', 'ilike', search_query),
                          ('partner_id.mobile', 'ilike', search_query),
                          ('user_id.name', 'ilike', search_query))
                          
        limit = payload.get('limit', 50)
        offset = payload.get('offset', 0)
        
        Purchase = request.env['purchase.order'].sudo()
        orders = Purchase.search(domain, limit=limit, offset=offset, order='date_order desc, id desc')
        
        result = []
        for o in orders:
            result.append({
                'id': o.id,
                'name': o.name,
                'vendor_id': o.partner_id.id if o.partner_id else False,
                'vendor_name': o.partner_id.name if o.partner_id else '',
                'user_id': o.user_id.id if o.user_id else False,
                'user_name': o.user_id.name if o.user_id else '',
                'date_planned': o.date_planned.strftime('%Y-%m-%d %H:%M:%S') if o.date_planned else False,
                'amount_total': o.amount_total,
                'state': o.state,
                'currency_id': o.currency_id.id if o.currency_id else False,
                'currency_symbol': o.currency_id.symbol if o.currency_id else '',
                'activity_ids': o.activity_ids.ids if hasattr(o, 'activity_ids') else []
            })
            
        return {'status': 200, 'data': result, 'count': Purchase.search_count(domain)}

    @http.route('/messenger/api/v1/purchase/<int:order_id>', type='http', auth='user', methods=['GET'], csrf=False)
    
    def get_purchase_detail(self, order_id, **kwargs):
        user = request.env.user
        domain = self._get_purchase_access_domain(user)
        domain.append(('id', '=', order_id))
        
        order = request.env['purchase.order'].sudo().search(domain, limit=1)
        if not order:
            return request.make_json_response({'error': 'Order not found or access denied'}, status=404)
            
        lines = []
        for line in order.order_line:
            lines.append({
                'id': line.id,
                'product_id': line.product_id.id,
                'product_name': line.product_id.display_name,
                'name': line.name,
                'product_qty': line.product_qty,
                'qty_received': line.qty_received if hasattr(line, 'qty_received') else 0,
                'qty_invoiced': line.qty_invoiced if hasattr(line, 'qty_invoiced') else 0,
                'price_unit': line.price_unit,
                'price_subtotal': line.price_subtotal,
                'taxes_id': line.taxes_id.ids,
                'product_uom': line.product_uom.name if line.product_uom else ''
            })
            
        pickings = []
        if hasattr(order, 'picking_ids'):
            for pick in order.picking_ids:
                pickings.append({
                    'id': pick.id,
                    'name': pick.name,
                    'state': pick.state
                })
                
        invoices = []
        if hasattr(order, 'invoice_ids'):
            for inv in order.invoice_ids:
                invoices.append({
                    'id': inv.id,
                    'name': inv.name,
                    'state': inv.state,
                    'amount_total': inv.amount_total
                })
                
        data = {
            'id': order.id,
            'name': order.name,
            'partner_id': order.partner_id.id if order.partner_id else False,
            'partner_name': order.partner_id.name if order.partner_id else '',
            'partner_ref': order.partner_ref or '',
            'state': order.state,
            'date_order': order.date_order.strftime('%Y-%m-%d %H:%M:%S') if order.date_order else False,
            'date_approve': order.date_approve.strftime('%Y-%m-%d %H:%M:%S') if order.date_approve else False,
            'date_planned': order.date_planned.strftime('%Y-%m-%d %H:%M:%S') if order.date_planned else False,
            'user_id': order.user_id.id if order.user_id else False,
            'user_name': order.user_id.name if order.user_id else '',
            'company_id': order.company_id.id if order.company_id else False,
            'currency_id': order.currency_id.id,
            'currency_symbol': order.currency_id.symbol,
            'amount_untaxed': order.amount_untaxed,
            'amount_tax': order.amount_tax,
            'amount_total': order.amount_total,
            'notes': order.notes,
            'lines': lines,
            'pickings': pickings,
            'invoices': invoices,
            'incoterm_id': order.incoterm_id.id if hasattr(order, 'incoterm_id') and order.incoterm_id else False,
            'incoterm_name': order.incoterm_id.name if hasattr(order, 'incoterm_id') and order.incoterm_id else '',
            'receipt_status': order.receipt_status if hasattr(order, 'receipt_status') else '',
            'invoice_status': order.invoice_status if hasattr(order, 'invoice_status') else '',
        }
        
        return request.make_json_response(data)

    @http.route('/messenger/api/v1/purchase/create', type='jsonrpc', auth='user', methods=['POST'], csrf=False)
    
    def create_purchase(self, **kwargs):
        payload = request.get_json_data()
        user = request.env.user
        
        if not (user.has_group('purchase.group_purchase_user') or user.has_group('base.group_system') or user.is_admin):
            return {'error': 'Access Denied'}
            
        vals = {
            'partner_id': payload.get('partner_id'),
            'partner_ref': payload.get('partner_ref'),
            'date_order': payload.get('date_order') or fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'date_planned': payload.get('date_planned'),
            'user_id': payload.get('user_id') or user.id,
            'notes': payload.get('notes')
        }
        
        order_lines = payload.get('lines', [])
        lines_data = []
        for line in order_lines:
            line_val = {
                'product_id': line.get('product_id'),
                'name': line.get('name', ''),
                'product_qty': line.get('product_qty', 1.0),
                'price_unit': line.get('price_unit', 0.0),
            }
            if line.get('taxes_id'):
                line_val['taxes_id'] = [(6, 0, line.get('taxes_id'))]
            lines_data.append((0, 0, line_val))
            
        if lines_data:
            vals['order_line'] = lines_data
            
        order = request.env['purchase.order'].sudo().create(vals)
        return {'status': 200, 'id': order.id, 'name': order.name}

    @http.route('/messenger/api/v1/purchase/<int:order_id>/action', type='jsonrpc', auth='user', methods=['POST'], csrf=False)
    
    def purchase_action(self, order_id, **kwargs):
        payload = request.get_json_data()
        user = request.env.user
        action = payload.get('action')
        
        domain = self._get_purchase_access_domain(user)
        domain.append(('id', '=', order_id))
        order = request.env['purchase.order'].sudo().search(domain, limit=1)
        
        if not order:
            return {'error': 'Not found or access denied'}
            
        try:
            if action == 'confirm':
                order.button_confirm()
            elif action == 'cancel':
                order.button_cancel()
            elif action == 'lock':
                order.button_done()
            elif action == 'draft':
                order.button_draft()
            elif action == 'create_bill':
                action_res = order.action_create_invoice()
                if 'res_id' in action_res:
                    return {'status': 200, 'message': 'Bill Created', 'invoice_id': action_res['res_id']}
            else:
                return {'error': 'Unknown action'}
            return {'status': 200, 'message': 'Success', 'state': order.state}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/purchase/<int:order_id>/print', type='http', auth='user', methods=['GET'], csrf=False)
    
    def print_purchase(self, order_id, **kwargs):
        user = request.env.user
        domain = self._get_purchase_access_domain(user)
        domain.append(('id', '=', order_id))
        order = request.env['purchase.order'].sudo().search(domain, limit=1)
        
        if not order:
            return request.make_json_response({'error': 'Order not found'}, status=404)
            
        report = request.env.ref('purchase.action_report_purchase_order')
        pdf_content, _ = report._render_qweb_pdf(order.ids)
        pdf_base64 = base64.b64encode(pdf_content).decode('utf-8')
        
        return request.make_json_response({
            'status': 200,
            'pdf_base64': pdf_base64,
            'filename': f"{order.name}.pdf"
        })

    @http.route('/messenger/api/v1/purchase/<int:order_id>/email_composer', type='http', auth='user', methods=['GET'], csrf=False)
    
    def get_purchase_email(self, order_id, **kwargs):
        user = request.env.user
        domain = self._get_purchase_access_domain(user)
        domain.append(('id', '=', order_id))
        order = request.env['purchase.order'].sudo().search(domain, limit=1)
        
        if not order:
            return request.make_json_response({'error': 'Not found'}, status=404)
            
        template = request.env.ref('purchase.email_template_edi_purchase', raise_if_not_found=False)
        if not template:
             template = request.env.ref('purchase.email_template_edi_purchase_done', raise_if_not_found=False)
        
        subject = ''
        body = ''
        if template:
            subject = template._render_field('subject', order.ids)[order.id]
            body = template._render_field('body_html', order.ids)[order.id]
            
        report = request.env.ref('purchase.action_report_purchase_order')
        pdf_content, _ = report._render_qweb_pdf(order.ids)
        pdf_base64 = base64.b64encode(pdf_content).decode('utf-8')
        
        return request.make_json_response({
            'to': order.partner_id.email if order.partner_id else '',
            'subject': subject,
            'body': body,
            'pdf_base64': pdf_base64,
            'filename': f"{order.name}.pdf"
        })

    @http.route('/messenger/api/v1/purchase/<int:order_id>/email_send', type='jsonrpc', auth='user', methods=['POST'], csrf=False)
    
    def send_purchase_email(self, order_id, **kwargs):
        payload = request.get_json_data()
        user = request.env.user
        domain = self._get_purchase_access_domain(user)
        domain.append(('id', '=', order_id))
        order = request.env['purchase.order'].sudo().search(domain, limit=1)
        
        if not order:
            return {'error': 'Not found'}
            
        to_email = payload.get('to')
        subject = payload.get('subject', order.name)
        body = payload.get('body', '')
        
        pdf_base64 = payload.get('pdf_base64')
        attachment_ids = []
        if pdf_base64:
            attachment = request.env['ir.attachment'].sudo().create({
                'name': payload.get('filename', f'{order.name}.pdf'),
                'type': 'binary',
                'raw': base64.b64decode(pdf_base64),
                'res_model': 'purchase.order',
                'res_id': order.id,
                'mimetype': 'application/pdf'
            })
            attachment_ids.append(attachment.id)

        mail_values = {
            'subject': subject,
            'body_html': body,
            'email_to': to_email,
            'email_from': order.user_id.email_formatted or user.email_formatted,
            'model': 'purchase.order',
            'res_id': order.id,
            'attachment_ids': [(6, 0, attachment_ids)],
        }
        mail = request.env['mail.mail'].sudo().create(mail_values)
        mail.send()
        
        if order.state == 'draft':
            order.write({'state': 'sent'})
            
        return {'status': 200, 'message': 'Sent successfully'}

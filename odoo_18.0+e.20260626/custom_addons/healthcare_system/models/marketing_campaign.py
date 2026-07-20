# models/marketing_campaign.py - Marketing Campaign with SMS Integration
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import logging
from datetime import datetime, timedelta
import time

_logger = logging.getLogger(__name__)


class MarketingCampaign(models.Model):
    _name = 'hospital.marketing.campaign'
    _description = 'Marketing Campaign Management'
    _rec_name = 'campaign_name'
    _order = 'create_date desc'

    campaign_name = fields.Char(string="Campaign Name", required=True)
    campaign_description = fields.Text(string="Campaign Description")
    
    # Campaign Type
    campaign_type = fields.Selection([
        ('patient', 'Registered Patients'),
        ('opportunity', 'Opportunity Contacts'),
        ('mixed', 'Both Patients & Opportunities'),
        ('custom', 'Custom Import (CSV)')
    ], string="Campaign Type", required=True, default='patient')
    
    # SMS Configuration
    sms_message = fields.Text(
        string="SMS Message", 
        required=True, 
        help="Write your SMS message. Available variables: {name}, {phone}, {service_type}, {hospital_name}"
    )
    
    # Campaign Status
    state = fields.Selection([
        ('draft', 'Draft'),
        ('ready', 'Ready to Send'),
        ('scheduled', 'Scheduled'),
        ('sending', 'Sending'),
        ('sent', 'Sent'),
        ('cancelled', 'Cancelled')
    ], string="Status", default='draft', required=True)
    
    # Target Filters
    target_service_type = fields.Selection([
        ('all', 'All Services'),
        ('ht', 'HT'),
        ('aesthetic', 'Aesthetic')
    ], string="Target Service Type", default='all')
    
    target_service_name = fields.Selection([
        ('all', 'All Service Names'),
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
        ('others', 'Others')
    ], string="Target Service Name", default='all')
    
    target_gender = fields.Selection([
        ('all', 'All Genders'),
        ('male', 'Male'),
        ('female', 'Female'),
        ('others', 'Others')
    ], string="Target Gender", default='all')
    
    # Date Range Filters
    registration_date_from = fields.Date(string="Registration From", help="Filter patients registered after this date")
    registration_date_to = fields.Date(string="Registration To", help="Filter patients registered before this date")
    
    # Campaign Statistics
    total_targets = fields.Integer(string="Total Targets", compute="_compute_campaign_stats", store=True)
    sms_sent = fields.Integer(string="SMS Sent", default=0, readonly=True)
    sms_failed = fields.Integer(string="SMS Failed", default=0, readonly=True)
    sms_progress = fields.Char(string="SMS Progress", compute="_compute_sms_progress", help="Current SMS sending progress")
    
    # Campaign Recipients
    campaign_recipient_ids = fields.One2many('hospital.marketing.recipient', 'campaign_id', string="Campaign Recipients")
    
    # Scheduling
    scheduled_date = fields.Datetime(string="Scheduled Send Time", help="Leave empty to send immediately")
    is_scheduled = fields.Boolean(string="Is Scheduled", compute="_compute_is_scheduled")
    
    # Campaign Creator
    created_by = fields.Many2one('res.users', string="Created By", default=lambda self: self.env.user, readonly=True)
    
    # SMS Message Length & Cost Counter
    sms_message_length = fields.Integer(string="Message Length", compute="_compute_sms_message_length")
    sms_message_status = fields.Char(string="Message Status", compute="_compute_sms_message_length")
    estimated_sms_count = fields.Integer(string="Estimated SMS Count", compute="_compute_sms_message_length", help="Number of SMS units this message will cost")
    sms_encoding_type = fields.Char(string="SMS Encoding", compute="_compute_sms_message_length", help="GSM-7 (English) or Unicode (Bangla)")
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    estimated_cost_per_sms = fields.Monetary(string="Cost per SMS", currency_field='currency_id', compute="_compute_sms_message_length")
    estimated_total_cost = fields.Monetary(string="Estimated Total Cost", currency_field='currency_id', compute="_compute_campaign_cost")
    actual_total_cost = fields.Monetary(string="Actual Total Cost", currency_field='currency_id', default=0.0, readonly=True, help="Actual cost after sending")
    sms_method = fields.Char(string="SMS Method", compute="_compute_sms_method", help="Bulk SMS or Single SMS method")
    sms_method_warning = fields.Char(string="SMS Method Warning", compute="_compute_sms_method")
    sms_limits_info = fields.Char(string="SMS Limits", compute="_compute_sms_method")
    
    @api.depends('scheduled_date')
    def _compute_is_scheduled(self):
        for campaign in self:
            campaign.is_scheduled = bool(campaign.scheduled_date and campaign.scheduled_date > fields.Datetime.now())
    
    @api.depends('sms_message')
    def _compute_sms_message_length(self):
        for campaign in self:
            message_length = len(campaign.sms_message or '')
            campaign.sms_message_length = message_length
            
            if message_length == 0:
                campaign.sms_message_status = "No message"
                campaign.estimated_sms_count = 0
                campaign.sms_encoding_type = "N/A"
                campaign.estimated_cost_per_sms = 0.0
            else:
                # Get SMS service for cost calculation
                sms_service = self.env['hospital.mutho.sms'].get_active_service()
                if sms_service:
                    # Use SMS service cost calculation
                    cost_info = sms_service.calculate_sms_cost(campaign.sms_message)
                    
                    campaign.estimated_sms_count = cost_info['segments']
                    campaign.sms_encoding_type = f"{cost_info['encoding'].upper()} ({cost_info['chars_per_segment']} chars/segment)"
                    campaign.estimated_cost_per_sms = cost_info['cost']
                    
                    # Update status message with encoding info
                    if cost_info['segments'] == 1:
                        remaining = cost_info['chars_per_segment'] - message_length
                        campaign.sms_message_status = f"{message_length}/{cost_info['chars_per_segment']} chars ({remaining} left) - 1 SMS - {cost_info['encoding'].upper()}"
                    else:
                        campaign.sms_message_status = f"{message_length} chars - {cost_info['segments']} SMS units - {cost_info['encoding'].upper()}"
                else:
                    # Fallback to basic calculation
                    sms_count = (message_length + 159) // 160
                    campaign.estimated_sms_count = sms_count
                    campaign.sms_encoding_type = "Unknown"
                    campaign.estimated_cost_per_sms = 0.40
                    campaign.sms_message_status = f"{message_length} chars - {sms_count} SMS units"

    @api.depends('estimated_cost_per_sms', 'total_targets')
    def _compute_campaign_cost(self):
        for campaign in self:
            campaign.estimated_total_cost = campaign.estimated_cost_per_sms * campaign.total_targets
    
    @api.depends('sms_sent', 'sms_failed', 'total_targets', 'state')
    def _compute_sms_progress(self):
        for campaign in self:
            if campaign.state == 'draft':
                campaign.sms_progress = "Not started"
            elif campaign.state == 'ready':
                campaign.sms_progress = f"Ready to send to {campaign.total_targets} recipients"
            elif campaign.state == 'scheduled':
                campaign.sms_progress = f"Scheduled for {campaign.scheduled_date} - {campaign.total_targets} recipients"
            elif campaign.state == 'sending':
                total_processed = campaign.sms_sent + campaign.sms_failed
                if campaign.total_targets > 0:
                    progress_percent = int(total_processed / campaign.total_targets * 100)
                    campaign.sms_progress = f"Sending... {total_processed}/{campaign.total_targets} ({progress_percent}%)"
                else:
                    campaign.sms_progress = "Sending..."
            elif campaign.state == 'sent':
                total_sent = campaign.sms_sent + campaign.sms_failed
                campaign.sms_progress = f"Completed: {campaign.sms_sent} sent, {campaign.sms_failed} failed"
            else:
                campaign.sms_progress = "Unknown status"
    
    @api.depends('campaign_type', 'target_service_type', 'target_gender', 'registration_date_from', 'registration_date_to')
    def _compute_campaign_stats(self):
        for campaign in self:
            targets = campaign._get_campaign_targets()
            campaign.total_targets = len(targets)
    
    def _get_campaign_targets(self):
        """Get list of targets based on campaign filters"""
        targets = []
        
        # For custom campaigns, use existing imported recipients
        if self.campaign_type == 'custom':
            imported_recipients = self.campaign_recipient_ids.filtered(lambda r: r.target_type == 'imported')
            for recipient in imported_recipients:
                targets.append({
                    'type': 'imported',
                    'record_id': 0,
                    'name': recipient.recipient_name,
                    'phone': recipient.phone_number,
                    'service_type': recipient.service_type,
                    'gender': recipient.gender or '',
                    'registration_date': False
                })
            return targets
        
        if self.campaign_type in ['patient', 'mixed']:
            # Get registered patients
            patient_domain = []
            
            # Filter by service type
            if self.target_service_type != 'all':
                patient_domain.append(('primary_service_type', '=', self.target_service_type))
            
            # Filter by service name
            if self.target_service_name != 'all':
                patient_domain.append(('service_name', '=', self.target_service_name))
            
            # Filter by gender
            if self.target_gender != 'all':
                patient_domain.append(('gender', '=', self.target_gender))
            
            # Filter by registration date
            if self.registration_date_from:
                patient_domain.append(('registration_date', '>=', self.registration_date_from))
            if self.registration_date_to:
                patient_domain.append(('registration_date', '<=', self.registration_date_to))
            
            # Only include patients with valid phone numbers
            patient_domain.append(('contact_number', '!=', False))
            patient_domain.append(('contact_number', '!=', ''))
            patient_domain.append(('contact_number', '!=', '00000000000'))
            
            patients = self.env['hospital.patient'].search(patient_domain)
            for patient in patients:
                targets.append({
                    'type': 'patient',
                    'record_id': patient.id,
                    'name': patient.name,
                    'phone': patient.contact_number,
                    'service_type': patient.service_name or patient.primary_service_type or '',
                    'gender': patient.gender,
                    'registration_date': patient.registration_date
                })
        
        if self.campaign_type in ['opportunity', 'mixed']:
            # Get opportunity contacts
            opportunity_domain = [
                ('stage_id.name', 'not in', ['Won', 'Lost']),  # Active opportunities
                ('phone', '!=', False),
                ('phone', '!=', ''),
            ]
            
            # Filter by service type
            if self.target_service_type != 'all':
                opportunity_domain.append(('service_type', '=', self.target_service_type))
            
            # Filter by service name (check if opportunity has service_name field)
            if self.target_service_name != 'all':
                opportunity_domain.append(('service_name', '=', self.target_service_name))
            
            # Filter by gender
            if self.target_gender != 'all':
                opportunity_domain.append(('patient_gender', '=', self.target_gender))
            
            # Filter by creation date (equivalent to registration date)
            if self.registration_date_from:
                opportunity_domain.append(('create_date', '>=', self.registration_date_from))
            if self.registration_date_to:
                opportunity_domain.append(('create_date', '<=', self.registration_date_to))
            
            opportunities = self.env['crm.lead'].search(opportunity_domain)
            for opp in opportunities:
                targets.append({
                    'type': 'opportunity',
                    'record_id': opp.id,
                    'name': opp.partner_name or opp.contact_name or 'Unknown',
                    'phone': opp.phone or opp.mobile,
                    'service_type': opp.service_type,
                    'gender': opp.patient_gender,
                    'registration_date': opp.create_date
                })
        
        return targets
    
    def action_prepare_campaign(self):
        """Prepare campaign by creating recipient records"""
        if self.state != 'draft':
            raise UserError("Only draft campaigns can be prepared!")
        
        if not self.sms_message.strip():
            raise UserError("SMS message cannot be empty!")
        
        # Validate SMS service is configured (removed length restrictions)
        if self.sms_message:
            sms_service = self.env['hospital.mutho.sms'].sudo().search([], limit=1)
            if not sms_service:
                raise UserError("SMS service not configured. Please configure SMS settings first.")
        
        # For custom campaigns, recipients are already imported - just validate they exist
        if self.campaign_type == 'custom':
            existing_recipients = self.campaign_recipient_ids.filtered(lambda r: r.target_type == 'imported')
            if not existing_recipients:
                raise UserError("No imported contacts found! Please import contacts from CSV first.")
        else:
            # Clear existing recipients for non-custom campaigns
            self.campaign_recipient_ids.unlink()
            
            # Get targets and create recipients
            targets = self._get_campaign_targets()
            
            if not targets:
                raise UserError("No targets found with the current filters! Please adjust your campaign criteria.")
            
            recipient_vals = []
            for target in targets:
                recipient_vals.append({
                    'campaign_id': self.id,
                    'target_type': target['type'],
                    'target_record_id': target['record_id'],
                    'recipient_name': target['name'],
                    'phone_number': target['phone'],
                    'service_type': target['service_type'],
                    'gender': target['gender'],
                    'status': 'pending'
                })
            
            self.env['hospital.marketing.recipient'].create(recipient_vals)
        self.state = 'ready'
        
        # Reload the page
        return {
            'type': 'ir.actions.client',
            'tag': 'reload'
        }
    
    def action_send_campaign(self):
        """Send SMS campaign to all recipients immediately (ignores schedule)"""
        if self.state != 'ready':
            raise UserError("Campaign must be in 'Ready' status to send!")
        
        # Send Now button always sends immediately, regardless of scheduled_date
        # If you want to respect schedule, use automatic scheduler instead
        
        self.state = 'sending'
        
        # Get SMS service
        sms_service = self.env['hospital.mutho.sms'].get_active_service()
        if not sms_service:
            raise UserError("SMS service is not active! Please activate SMS service in Settings > SMS Configuration to send campaigns.")
        
        # Process recipients with progress tracking
        pending_recipients = self.campaign_recipient_ids.filtered(lambda r: r.status == 'pending')
        total_recipients = len(pending_recipients)
        
        if total_recipients == 0:
            raise UserError("No pending recipients found to send SMS!")
        
        sent_count = 0
        failed_count = 0
        
        # Choose sending method based on bulk SMS settings and message length
        use_bulk_sms = self._should_use_bulk_sms(sms_service, total_recipients)
        
        if use_bulk_sms:
            # Use bulk SMS API
            _logger.info(f"Using Bulk SMS API for {total_recipients} recipients")
            sent_count, failed_count = self._send_bulk_sms_campaign(sms_service, pending_recipients)
        else:
            # Use single SMS API with loop (original method)
            _logger.info(f"Using Single SMS API for {total_recipients} recipients")
            sent_count, failed_count = self._send_single_sms_campaign(sms_service, pending_recipients)
        
        # Calculate actual cost from sent SMS
        actual_cost = 0.0
        if sent_count > 0:
            # Get cost from SMS service
            sms_service = self.env['hospital.mutho.sms'].get_active_service()
            if sms_service:
                cost_info = sms_service.calculate_sms_cost(self.sms_message)
                actual_cost = cost_info['cost'] * sent_count

        # Final update campaign statistics
        self.write({
            'sms_sent': sent_count,
            'sms_failed': failed_count,
            'actual_total_cost': actual_cost,
            'state': 'sent'
        })
        
        # Final commit
        self.env.cr.commit()
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '📱 Campaign Sent!',
                'message': f'SMS Campaign completed!\n✅ Sent: {sent_count}\n❌ Failed: {failed_count}\n📊 Total: {total_recipients}',
                'type': 'success',
                'sticky': True
            }
        }
    
    def _send_bulk_sms_campaign(self, sms_service, pending_recipients):
        """Send campaign using bulk SMS API in batches"""
        sent_count = 0
        failed_count = 0
        total_recipients = len(pending_recipients)
        batch_size = sms_service.bulk_batch_size or 100
        
        # Group recipients by message content (in case of personalized messages)
        message_groups = {}
        for recipient in pending_recipients:
            formatted_message = self._format_sms_message(recipient)
            if formatted_message not in message_groups:
                message_groups[formatted_message] = []
            message_groups[formatted_message].append(recipient)
        
        # Send each message group in batches
        for message_content, recipients_group in message_groups.items():
            # Process in batches
            for i in range(0, len(recipients_group), batch_size):
                batch = recipients_group[i:i + batch_size]
                batch_numbers = [r.phone_number for r in batch]
                
                progress_percent = int((i + len(batch)) / total_recipients * 100)
                _logger.info(f"Bulk SMS Campaign Progress: {i + len(batch)}/{total_recipients} ({progress_percent}%) - Sending batch of {len(batch)} SMS")
                
                # Send bulk SMS with campaign reference
                result = sms_service.send_bulk_sms(batch_numbers, message_content, self.id)
                
                if result['success']:
                    # Mark all in batch as sent
                    for recipient in batch:
                        recipient.write({
                            'status': 'sent',
                            'sent_date': fields.Datetime.now(),
                            'sms_response': result.get('message', 'Bulk SMS sent successfully')
                        })
                        sent_count += 1
                else:
                    # Mark all in batch as failed
                    error_msg = result.get('error', 'Bulk SMS failed')
                    for recipient in batch:
                        recipient.write({
                            'status': 'failed',
                            'sms_response': error_msg
                        })
                        failed_count += 1
                
                # Commit after each batch
                self.env.cr.commit()
                
                # Small delay between batches to avoid overwhelming the API
                time.sleep(1)
        
        return sent_count, failed_count
    
    def _should_use_bulk_sms(self, sms_service, total_recipients):
        """
        Determine if bulk SMS should be used based on settings and message length limits
        """
        # Check if bulk SMS is enabled and we have multiple recipients
        if not sms_service.bulk_sms_enabled or total_recipients <= 1:
            return False
        
        # Check message length against bulk API limits
        if self.sms_message:
            message_length = len(self.sms_message)
            cost_info = sms_service.calculate_sms_cost(self.sms_message)
            encoding = cost_info['encoding']
            
            # Bulk API limits from Mutho SMS
            if encoding == 'unicode':
                # Bangla/Unicode: 350 characters max for bulk
                if message_length > 350:
                    _logger.warning(f"Message too long for bulk SMS ({message_length} chars, Bangla limit: 350). Falling back to single SMS.")
                    return False
            else:
                # English/GSM-7: 800 characters max for bulk  
                if message_length > 800:
                    _logger.warning(f"Message too long for bulk SMS ({message_length} chars, English limit: 800). Falling back to single SMS.")
                    return False
        
        return True
    
    @api.depends('sms_message', 'total_targets')
    def _compute_sms_method(self):
        """Compute which SMS method will be used and show warnings"""
        for campaign in self:
            sms_service = self.env['hospital.mutho.sms'].sudo().search([], limit=1)
            if not sms_service:
                campaign.sms_method = "SMS Service Not Configured"
                campaign.sms_method_warning = ""
                campaign.sms_limits_info = "SMS service not configured"
                continue
            
            if not sms_service.bulk_sms_enabled:
                campaign.sms_method = "Single SMS (Bulk Disabled)"
                campaign.sms_method_warning = ""
                campaign.sms_limits_info = "Bulk SMS disabled in configuration"
                continue
                
            if campaign.total_targets <= 1:
                campaign.sms_method = "Single SMS (1 Recipient)"
                campaign.sms_method_warning = ""
                campaign.sms_limits_info = "Single recipient - will use Single SMS"
                continue
                
            # Check message length limits
            if campaign.sms_message:
                message_length = len(campaign.sms_message)
                cost_info = sms_service.calculate_sms_cost(campaign.sms_message)
                encoding = cost_info['encoding']
                
                if encoding == 'unicode' and message_length > 350:
                    campaign.sms_method = "Single SMS (Fallback)"
                    campaign.sms_method_warning = f"⚠️ Message too long for Bulk SMS ({message_length} chars > 350 limit for Bangla). Will use Single SMS method."
                    campaign.sms_limits_info = "Bulk Limits: Bangla 350 chars, English 800 chars"
                elif encoding == 'gsm7' and message_length > 800:
                    campaign.sms_method = "Single SMS (Fallback)"
                    campaign.sms_method_warning = f"⚠️ Message too long for Bulk SMS ({message_length} chars > 800 limit for English). Will use Single SMS method."
                    campaign.sms_limits_info = "Bulk Limits: Bangla 350 chars, English 800 chars"
                else:
                    campaign.sms_method = "Bulk SMS"
                    campaign.sms_method_warning = ""
                    if encoding == 'unicode':
                        campaign.sms_limits_info = f"Bulk Limit: {350 - message_length} chars remaining (Bangla)"
                    else:
                        campaign.sms_limits_info = f"Bulk Limit: {800 - message_length} chars remaining (English)"
            else:
                campaign.sms_method = "Bulk SMS"
                campaign.sms_limits_info = "Bulk Limits: Bangla 350 chars, English 800 chars"
                campaign.sms_method_warning = ""
    
    def _send_single_sms_campaign(self, sms_service, pending_recipients):
        """Send campaign using single SMS API (original method)"""
        sent_count = 0
        failed_count = 0
        total_recipients = len(pending_recipients)
        
        # Send SMS with 1-second delay and progress tracking
        for index, recipient in enumerate(pending_recipients, 1):
            try:
                # Update progress in real-time
                progress_percent = int((index - 1) / total_recipients * 100)
                _logger.info(f"SMS Campaign Progress: {index}/{total_recipients} ({progress_percent}%) - Sending to {recipient.phone_number}")
                
                # Format message with variables
                formatted_message = self._format_sms_message(recipient)
                
                # Send SMS
                result = sms_service.send_sms(recipient.phone_number, formatted_message)
                
                if result['success']:
                    # Store individual SMS response data
                    recipient.write({
                        'status': 'sent',
                        'sent_date': fields.Datetime.now(),
                        'sms_response': result.get('response', 'SMS sent successfully'),
                        'sms_id': result.get('sms_id'),
                        'api_balance': result.get('balance'),
                        'sms_count': result.get('sms_count', 1)
                    })
                    sent_count += 1
                else:
                    # Handle failed SMS
                    recipient.write({
                        'status': 'failed',
                        'sms_response': result.get('error', 'SMS sending failed')
                    })
                    failed_count += 1
                
                # Commit after each SMS to ensure real-time updates
                self.env.cr.commit()
                
                # Wait 1 second before next SMS (except for last one)
                if index < total_recipients:
                    time.sleep(1)
                    
            except Exception as e:
                _logger.error(f"Error sending SMS to {recipient.phone_number}: {str(e)}")
                recipient.write({
                    'status': 'failed',
                    'sms_response': f'System error: {str(e)}'
                })
                failed_count += 1
                self.env.cr.commit()
                
                # Still wait 1 second even on error
                if index < total_recipients:
                    time.sleep(1)
        
        return sent_count, failed_count
    
    def action_import_excel(self):
        """Open CSV import wizard"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Import from CSV',
            'res_model': 'hospital.marketing.csv.import',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_campaign_id': self.id}
        }
    
    def action_schedule_campaign(self):
        """Schedule campaign to send at the specified scheduled_date"""
        if self.state != 'ready':
            raise UserError("Campaign must be in 'Ready' status to schedule!")
        
        if not self.scheduled_date:
            raise UserError("Please set a scheduled send time first!")
        
        if self.scheduled_date <= fields.Datetime.now():
            raise UserError("Scheduled time must be in the future!")
        
        # Mark campaign as scheduled
        self.state = 'scheduled'
        
        _logger.info(f"Campaign '{self.campaign_name}' scheduled for {self.scheduled_date}")
        
        # Reload the page
        return {
            'type': 'ir.actions.client',
            'tag': 'reload'
        }
    
    def _send_scheduled_campaign(self):
        """Internal method to send scheduled campaign (called by cron)"""
        # This is the same logic as action_send_campaign but without user interaction
        self.state = 'sending'
        
        # Get SMS service
        sms_service = self.env['hospital.mutho.sms'].get_active_service()
        if not sms_service:
            _logger.info(f"SMS service is not active, skipping scheduled campaign {self.campaign_name}")
            self.state = 'ready'  # Reset to ready if service not available
            return
        
        # Process recipients with progress tracking
        pending_recipients = self.campaign_recipient_ids.filtered(lambda r: r.status == 'pending')
        total_recipients = len(pending_recipients)
        
        if total_recipients == 0:
            _logger.warning(f"No pending recipients found for scheduled campaign {self.campaign_name}")
            self.state = 'sent'
            return
        
        sent_count = 0
        failed_count = 0
        
        # Send SMS with 1-second delay and progress tracking
        for index, recipient in enumerate(pending_recipients, 1):
            try:
                # Update progress in real-time
                progress_percent = int((index - 1) / total_recipients * 100)
                _logger.info(f"Scheduled SMS Campaign Progress: {index}/{total_recipients} ({progress_percent}%) - Sending to {recipient.phone_number}")
                
                # Format message with variables
                formatted_message = self._format_sms_message(recipient)
                
                # Send SMS
                result = sms_service.send_sms(recipient.phone_number, formatted_message)
                
                if result['success']:
                    # Store individual SMS response data
                    recipient.write({
                        'status': 'sent',
                        'sent_date': fields.Datetime.now(),
                        'sms_response': result.get('response', 'SMS sent successfully'),
                        'sms_id': result.get('sms_id'),
                        'api_balance': result.get('balance'),
                        'sms_count': result.get('sms_count', 1)
                    })
                    sent_count += 1
                    
                    # Log individual SMS with complete response data
                    self.env['hospital.sms.log'].sudo().create({
                        'mobile_number': result.get('mobile', recipient.phone_number),
                        'message_body': formatted_message,
                        'status': 'sent',
                        'response_data': result.get('response', ''),
                        'api_service': 'mutho_sms',
                        'sms_id': result.get('sms_id'),
                        'api_balance': result.get('balance'),
                        'sms_count': result.get('sms_count', 1),
                        'create_uid': self.env.user.id
                    })
                    
                    _logger.info(f"✅ Scheduled SMS sent to {recipient.phone_number} - SMS ID: {result.get('sms_id', 'N/A')} - Balance: {self.currency_id.symbol}{result.get('balance', 'N/A')}")
                else:
                    # Store individual error response
                    recipient.write({
                        'status': 'failed',
                        'sms_response': result.get('error', 'Unknown error')
                    })
                    failed_count += 1
                    
                    # Log failed SMS with error details
                    self.env['hospital.sms.log'].sudo().create({
                        'mobile_number': recipient.phone_number,
                        'message_body': formatted_message,
                        'status': 'failed',
                        'response_data': result.get('error', 'Unknown error'),
                        'api_service': 'mutho_sms',
                        'create_uid': self.env.user.id
                    })
                    
                    _logger.warning(f"❌ Scheduled SMS failed to {recipient.phone_number}: {result.get('error', 'Unknown error')}")
                
                # Commit after each SMS to ensure real-time updates
                self.env.cr.commit()
                
                # Wait 1 second before next SMS (except for last one)
                if index < total_recipients:
                    time.sleep(1)
                    
            except Exception as e:
                _logger.error(f"Error sending scheduled SMS to {recipient.phone_number}: {str(e)}")
                recipient.write({
                    'status': 'failed',
                    'sms_response': f'System error: {str(e)}'
                })
                failed_count += 1
                self.env.cr.commit()
                
                # Still wait 1 second even on error
                if index < total_recipients:
                    time.sleep(1)
        
        # Calculate actual cost from sent SMS
        actual_cost = 0.0
        if sent_count > 0:
            # Get cost from SMS service
            sms_service = self.env['hospital.mutho.sms'].get_active_service()
            if sms_service:
                cost_info = sms_service.calculate_sms_cost(self.sms_message)
                actual_cost = cost_info['cost'] * sent_count

        # Final update campaign statistics
        self.write({
            'sms_sent': sent_count,
            'sms_failed': failed_count,
            'actual_total_cost': actual_cost,
            'state': 'sent'
        })
        
        # Final commit
        self.env.cr.commit()
        
        _logger.info(f"📱 Scheduled Campaign Completed! Total: {total_recipients}, Success: {sent_count}, Failed: {failed_count}")
    
    @api.model
    def process_scheduled_campaigns(self):
        """Cron method to process scheduled campaigns that are due"""
        current_time = fields.Datetime.now()
        
        # Find campaigns that are scheduled and due to be sent
        scheduled_campaigns = self.search([
            ('state', '=', 'scheduled'),
            ('scheduled_date', '<=', current_time)
        ])
        
        _logger.info(f"Found {len(scheduled_campaigns)} scheduled campaigns due for sending")
        
        for campaign in scheduled_campaigns:
            try:
                _logger.info(f"Processing scheduled campaign: {campaign.campaign_name} (scheduled for {campaign.scheduled_date})")
                campaign._send_scheduled_campaign()
            except Exception as e:
                _logger.error(f"Error processing scheduled campaign {campaign.campaign_name}: {str(e)}")
                # Don't break other campaigns if one fails
                continue
    
    def _format_sms_message(self, recipient):
        """Format SMS message with recipient variables"""
        message = self.sms_message
        
        # Replace variables
        replacements = {
            '{name}': recipient.recipient_name or 'Valued Customer',
            '{phone}': recipient.phone_number or '',
            '{service_type}': recipient.service_type or '',
            '{hospital_name}': self.env.company.name or 'Our Hospital',
            '{campaign_name}': self.campaign_name or '',
        }
        
        for placeholder, value in replacements.items():
            message = message.replace(placeholder, str(value))
        
        return message
    
    def action_preview_message(self):
        """Preview formatted message with sample data"""
        sample_recipient = self.campaign_recipient_ids[:1]
        
        if not sample_recipient:
            # Create sample data
            formatted_message = self.sms_message.replace('{name}', 'John Doe')
            formatted_message = formatted_message.replace('{phone}', '01700000000')
            formatted_message = formatted_message.replace('{service_type}', 'Hair Transplant')
            formatted_message = formatted_message.replace('{hospital_name}', self.env.company.name)
            formatted_message = formatted_message.replace('{campaign_name}', self.campaign_name)
        else:
            formatted_message = self._format_sms_message(sample_recipient)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '📱 Message Preview',
                'message': f'Sample SMS:\n\n{formatted_message}',
                'type': 'info',
                'sticky': True
            }
        }
    
    def action_reset_campaign(self):
        """Reset campaign to draft status"""
        if self.state not in ['ready', 'sent', 'cancelled']:
            raise UserError("Cannot reset campaign in current status!")
        
        self.campaign_recipient_ids.unlink()
        self.write({
            'state': 'draft',
            'sms_sent': 0,
            'sms_failed': 0
        })
        
        # Reload the page
        return {
            'type': 'ir.actions.client',
            'tag': 'reload'
        }


class MarketingCampaignRecipient(models.Model):
    _name = 'hospital.marketing.recipient'
    _description = 'Marketing Campaign Recipients'
    _rec_name = 'recipient_name'
    _order = 'create_date desc'
    
    campaign_id = fields.Many2one('hospital.marketing.campaign', string="Campaign", required=True, ondelete='cascade')
    
    # Recipient Information
    target_type = fields.Selection([
        ('patient', 'Registered Patient'),
        ('opportunity', 'Opportunity Contact'),
        ('imported', 'Imported Contact')
    ], string="Target Type", required=True)
    
    target_record_id = fields.Integer(string="Record ID")
    recipient_name = fields.Char(string="Recipient Name", required=True)
    phone_number = fields.Char(string="Phone Number", required=True)
    service_type = fields.Char(string="Service Type")
    gender = fields.Char(string="Gender")
    
    # SMS Status
    status = fields.Selection([
        ('pending', 'Pending'),
        ('sent', 'SMS Sent'),
        ('failed', 'Failed')
    ], string="Status", default='pending', required=True)
    
    sent_date = fields.Datetime(string="Sent Date")
    sms_response = fields.Text(string="SMS Response")
    
    # Individual SMS Response Data
    sms_id = fields.Char(string="SMS ID", help="Unique SMS ID from API response")
    api_balance = fields.Float(string="API Balance After SMS", help="Remaining balance after this SMS")
    sms_count = fields.Integer(string="SMS Units Used", default=1, help="Number of SMS units consumed for this message")
    
    def action_view_record(self):
        """View the original record (patient or opportunity)"""
        if self.target_type == 'patient':
            return {
                'name': 'Patient Record',
                'type': 'ir.actions.act_window',
                'res_model': 'hospital.patient',
                'res_id': self.target_record_id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            return {
                'name': 'Opportunity Record',
                'type': 'ir.actions.act_window',
                'res_model': 'crm.lead',
                'res_id': self.target_record_id,
                'view_mode': 'form',
                'target': 'current',
            }
    
    def action_resend_sms(self):
        """Resend SMS to this specific recipient"""
        if self.status == 'sent':
            raise UserError("SMS already sent successfully to this recipient!")
        
        # Get SMS service
        sms_service = self.env['hospital.mutho.sms'].get_active_service()
        if not sms_service:
            raise UserError("SMS service is not active! Please activate SMS service in Settings > SMS Configuration.")
        
        # Format and send message
        formatted_message = self.campaign_id._format_sms_message(self)
        result = sms_service.send_sms(self.phone_number, formatted_message)
        
        if result['success']:
            self.write({
                'status': 'sent',
                'sent_date': fields.Datetime.now(),
                'sms_response': result.get('message', 'SMS sent successfully')
            })
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '✅ SMS Resent!',
                    'message': f'SMS successfully resent to {self.recipient_name}',
                    'type': 'success',
                    'sticky': False
                }
            }
        else:
            self.write({
                'status': 'failed',
                'sms_response': result.get('error', 'Unknown error')
            })
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ SMS Failed!',
                    'message': f'Failed to resend SMS: {result.get("error", "Unknown error")}',
                    'type': 'danger',
                    'sticky': True
                }
            }
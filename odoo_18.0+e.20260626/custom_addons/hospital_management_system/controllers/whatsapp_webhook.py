# -*- coding: utf-8 -*-
import json
import logging
import hmac
import hashlib
from odoo import http, _
from odoo.http import request

_logger = logging.getLogger(__name__)


class WhatsAppWebhook(http.Controller):
    """
    WhatsApp Webhook Controller for handling message status updates
    and webhook verification
    """

    @http.route('/whatsapp/webhook', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def whatsapp_webhook(self, **kwargs):
        """
        Main webhook endpoint for WhatsApp Business API
        
        GET: Used for webhook verification (Facebook requirement)
        POST: Receives webhook notifications for message status updates
        """
        
        if request.httprequest.method == 'GET':
            return self._verify_webhook(**kwargs)
        elif request.httprequest.method == 'POST':
            return self._handle_webhook_notification(**kwargs)
        
        return request.make_response("Method not allowed", headers=[('Content-Type', 'text/plain')], status=405)

    def _verify_webhook(self, **kwargs):
        """
        Webhook verification for Facebook/Meta WhatsApp API
        
        When you configure your webhook in Facebook Developer Console,
        Facebook will send a GET request to verify your webhook endpoint.
        """
        
        # Get parameters from the request
        verify_token = kwargs.get('hub.verify_token')
        challenge = kwargs.get('hub.challenge')
        mode = kwargs.get('hub.mode')
        
        _logger.info(f"WhatsApp webhook verification request: mode={mode}, token={verify_token}")
        
        # Get the configured verify token from WhatsApp service
        try:
            whatsapp_service = request.env['hospital.whatsapp.service'].sudo().search([
                ('active', '=', True)
            ], limit=1)
            
            if not whatsapp_service:
                _logger.error("No active WhatsApp service found for webhook verification")
                return request.make_response("No active WhatsApp service configured", headers=[('Content-Type', 'text/plain')], status=404)
            
            expected_token = whatsapp_service.webhook_verify_token
            
            # Verify the token and mode
            if mode == 'subscribe' and verify_token == expected_token:
                _logger.info("WhatsApp webhook verification successful")
                return challenge  # Return the challenge sent by Facebook
            else:
                _logger.error(f"WhatsApp webhook verification failed: mode={mode}, token mismatch")
                return request.make_response("Verification failed", headers=[('Content-Type', 'text/plain')], status=403)
                
        except Exception as e:
            _logger.error(f"Error during webhook verification: {str(e)}")
            return request.make_response("Internal server error", headers=[('Content-Type', 'text/plain')], status=500)

    def _handle_webhook_notification(self, **kwargs):
        """
        Handle incoming webhook notifications from WhatsApp
        
        This receives status updates for sent messages:
        - sent: Message sent to WhatsApp
        - delivered: Message delivered to recipient's phone
        - read: Message read by recipient
        - failed: Message delivery failed
        """
        
        try:
            # Verify webhook signature for security
            if not self._verify_webhook_signature(request.httprequest):
                _logger.error("WhatsApp webhook signature verification failed")
                return request.make_response("Unauthorized", headers=[('Content-Type', 'text/plain')], status=401)
            
            # Parse the webhook payload
            try:
                webhook_data = json.loads(request.httprequest.get_data(as_text=True))
            except json.JSONDecodeError as e:
                _logger.error(f"Invalid JSON in webhook payload: {str(e)}")
                return request.make_response("Invalid JSON", headers=[('Content-Type', 'text/plain')], status=400)
            
            _logger.info(f"WhatsApp webhook notification received: {json.dumps(webhook_data, indent=2)}")
            
            # Process webhook entries
            if 'entry' in webhook_data:
                for entry in webhook_data['entry']:
                    self._process_webhook_entry(entry)
            
            return request.make_response("OK", headers=[('Content-Type', 'text/plain')], status=200)
            
        except Exception as e:
            _logger.error(f"Error processing WhatsApp webhook: {str(e)}")
            return request.make_response("Internal server error", headers=[('Content-Type', 'text/plain')], status=500)

    def _verify_webhook_signature(self, request_obj):
        """
        Verify webhook signature for security
        
        Facebook/Meta signs all webhook requests with a signature
        that you can verify using your app secret
        """
        
        try:
            # Get the signature from headers
            signature = request_obj.headers.get('X-Hub-Signature-256')
            if not signature:
                _logger.warning("No signature found in webhook headers")
                return False
            
            # Get WhatsApp service configuration
            whatsapp_service = request.env['hospital.whatsapp.service'].sudo().search([
                ('active', '=', True)
            ], limit=1)
            
            if not whatsapp_service or not whatsapp_service.webhook_secret:
                _logger.warning("No webhook secret configured for signature verification")
                return True  # Skip verification if no secret is configured
            
            # Calculate expected signature
            payload = request_obj.get_data()
            expected_signature = 'sha256=' + hmac.new(
                whatsapp_service.webhook_secret.encode('utf-8'),
                payload,
                hashlib.sha256
            ).hexdigest()
            
            # Compare signatures
            if hmac.compare_digest(signature, expected_signature):
                return True
            else:
                _logger.error(f"Signature mismatch: expected={expected_signature}, received={signature}")
                return False
                
        except Exception as e:
            _logger.error(f"Error verifying webhook signature: {str(e)}")
            return False

    def _process_webhook_entry(self, entry):
        """
        Process a single webhook entry
        
        Each entry can contain multiple changes (status updates, messages, etc.)
        """
        
        try:
            changes = entry.get('changes', [])
            
            for change in changes:
                field = change.get('field')
                value = change.get('value', {})
                
                if field == 'messages':
                    # Handle message status updates
                    if 'statuses' in value:
                        for status in value['statuses']:
                            self._update_message_status(status)
                    
                    # Handle incoming messages (if needed for future features)
                    if 'messages' in value:
                        for message in value['messages']:
                            self._handle_incoming_message(message)
                            
        except Exception as e:
            _logger.error(f"Error processing webhook entry: {str(e)}")

    def _update_message_status(self, status_data):
        """
        Update message status in our database based on webhook notification
        """
        
        try:
            message_id = status_data.get('id')  # WhatsApp message ID
            status = status_data.get('status')  # sent, delivered, read, failed
            timestamp = status_data.get('timestamp')
            recipient_id = status_data.get('recipient_id')
            
            if not message_id or not status:
                _logger.warning(f"Incomplete status data: {status_data}")
                return
            
            # Find the message log record
            message_log = request.env['hospital.whatsapp.message.log'].sudo().search([
                ('whatsapp_message_id', '=', message_id)
            ], limit=1)
            
            if message_log:
                # Update the status
                old_status = message_log.status
                message_log.sudo().write({
                    'status': status,
                })
                
                _logger.info(f"Updated message {message_id} status from {old_status} to {status}")
                
                # Log error details if message failed
                if status == 'failed' and 'errors' in status_data:
                    error_details = status_data['errors']
                    error_message = f"WhatsApp delivery failed: {json.dumps(error_details)}"
                    message_log.sudo().write({
                        'error_message': error_message
                    })
                    
                    _logger.error(f"Message {message_id} failed: {error_message}")
                    
            else:
                _logger.warning(f"Message log not found for WhatsApp message ID: {message_id}")
                
        except Exception as e:
            _logger.error(f"Error updating message status: {str(e)}")

    def _handle_incoming_message(self, message_data):
        """
        Handle incoming messages from patients (for future features)
        
        This could be used to implement:
        - Automatic replies
        - Patient support chatbot
        - Appointment booking via WhatsApp
        """
        
        try:
            message_id = message_data.get('id')
            from_number = message_data.get('from')
            message_type = message_data.get('type')
            timestamp = message_data.get('timestamp')
            
            # Log the incoming message for now
            _logger.info(f"Incoming WhatsApp message from {from_number}: {message_data}")
            
            # TODO: Implement automatic responses or patient lookup
            # For now, just log the message
            
        except Exception as e:
            _logger.error(f"Error handling incoming message: {str(e)}")

    @http.route('/whatsapp/webhook/test', type='http', auth='user', methods=['GET'])
    def test_webhook(self, **kwargs):
        """
        Test endpoint to verify webhook configuration
        """
        
        try:
            whatsapp_service = request.env['hospital.whatsapp.service'].search([
                ('active', '=', True)
            ], limit=1)
            
            if not whatsapp_service:
                return "No active WhatsApp service found"
            
            webhook_url = request.httprequest.url_root.rstrip('/') + '/whatsapp/webhook'
            
            # Detect environment
            is_localhost = 'localhost' in webhook_url or '127.0.0.1' in webhook_url
            environment = "🏠 Local Development" if is_localhost else "🌐 Production"
            
            return f"""
            <!DOCTYPE html>
            <html>
            <head>
                <title>WhatsApp Webhook Configuration</title>
                <style>
                    body {{ font-family: Arial, sans-serif; margin: 40px; background-color: #f8f9fa; }}
                    .container {{ max-width: 800px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
                    .webhook-url {{ background: #e8f5e8; padding: 15px; border-radius: 5px; border-left: 4px solid #28a745; margin: 15px 0; }}
                    .verify-token {{ background: #fff3cd; padding: 15px; border-radius: 5px; border-left: 4px solid #ffc107; margin: 15px 0; }}
                    .copy-button {{ background: #007bff; color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer; margin-left: 10px; }}
                    .copy-button:hover {{ background: #0056b3; }}
                    .status {{ padding: 10px; border-radius: 5px; margin: 10px 0; }}
                    .status.active {{ background: #d4edda; color: #155724; border: 1px solid #c3e6cb; }}
                    .status.inactive {{ background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }}
                    code {{ background: #f8f9fa; padding: 2px 5px; border-radius: 3px; font-family: monospace; }}
                    .step {{ margin: 10px 0; padding: 10px; background: #f8f9fa; border-radius: 5px; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <h1>🔗 WhatsApp Webhook Configuration</h1>
                    
                    <div class="status {'active' if whatsapp_service.active else 'inactive'}">
                        <strong>Service Status:</strong> {'✅ Active' if whatsapp_service.active else '❌ Inactive - Enable in Odoo'}
                    </div>
                    
                    <div class="status active" style="background: #e7f3ff; color: #0056b3; border: 1px solid #bee5eb;">
                        <strong>Environment:</strong> {environment}
                    </div>
                    
                    <h2>📋 Copy These Values for Facebook Developer Console:</h2>
                    
                    <div class="webhook-url">
                        <strong>🔗 Callback URL:</strong><br>
                        <code id="webhook-url">{webhook_url}</code>
                        <button class="copy-button" onclick="copyToClipboard('webhook-url')">📋 Copy URL</button>
                    </div>
                    
                    <div class="verify-token">
                        <strong>🔐 Verify Token:</strong><br>
                        <code id="verify-token">{whatsapp_service.webhook_verify_token or 'NOT_CONFIGURED - Set this in Odoo first!'}</code>
                        {f'<button class="copy-button" onclick="copyToClipboard(\'verify-token\')">📋 Copy Token</button>' if whatsapp_service.webhook_verify_token else ''}
                    </div>
                    
                    <div class="webhook-url">
                        <strong>📱 Access Token (for API calls):</strong><br>
                        <code id="access-token">{whatsapp_service.api_token if whatsapp_service.api_token != 'YOUR_WHATSAPP_API_TOKEN_HERE' else 'NOT_CONFIGURED - Set this in Odoo first!'}</code>
                        {f'<button class="copy-button" onclick="copyToClipboard(\'access-token\')">📋 Copy Token</button>' if whatsapp_service.api_token and whatsapp_service.api_token != 'YOUR_WHATSAPP_API_TOKEN_HERE' else ''}
                    </div>
                    
                    <h2>📋 Facebook Developer Console Setup Steps:</h2>
                    <div class="step">
                        <strong>Step 1:</strong> Go to <a href="https://developers.facebook.com/" target="_blank">Facebook Developer Console</a>
                    </div>
                    <div class="step">
                        <strong>Step 2:</strong> Navigate to your WhatsApp Business API app
                    </div>
                    <div class="step">
                        <strong>Step 3:</strong> Go to <strong>WhatsApp → Configuration</strong>
                    </div>
                    <div class="step">
                        <strong>Step 4:</strong> In the <strong>Webhooks</strong> section, click <strong>"Configure webhooks"</strong>
                    </div>
                    <div class="step">
                        <strong>Step 5:</strong> Paste the <strong>Callback URL</strong> from above
                    </div>
                    <div class="step">
                        <strong>Step 6:</strong> Paste the <strong>Verify Token</strong> from above
                    </div>
                    <div class="step">
                        <strong>Step 7:</strong> Subscribe to: <code>messages</code>
                    </div>
                    <div class="step">
                        <strong>Step 8:</strong> Click <strong>"Verify and Save"</strong>
                    </div>
                    
                    <div style="margin-top: 30px; padding: 20px; background: #e7f3ff; border-radius: 5px;">
                        <h3>✅ What happens after setup:</h3>
                        <ul>
                            <li>Real-time message delivery status updates</li>
                            <li>Automatic status changes: sent → delivered → read</li>
                            <li>Immediate notification of failed messages</li>
                            <li>Better analytics and reporting</li>
                        </ul>
                    </div>
                </div>
                
                <script>
                    function copyToClipboard(elementId) {{
                        const element = document.getElementById(elementId);
                        const text = element.textContent;
                        
                        navigator.clipboard.writeText(text).then(function() {{
                            alert('Copied to clipboard: ' + text);
                        }}, function(err) {{
                            // Fallback for older browsers
                            const textArea = document.createElement('textarea');
                            textArea.value = text;
                            document.body.appendChild(textArea);
                            textArea.select();
                            document.execCommand('copy');
                            document.body.removeChild(textArea);
                            alert('Copied to clipboard: ' + text);
                        }});
                    }}
                </script>
            </body>
            </html>
            """
            
        except Exception as e:
            return f"Error: {str(e)}"
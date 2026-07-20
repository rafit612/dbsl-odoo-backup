import base64

from odoo import http, fields
from odoo.http import request
import requests
import json
import logging
import uuid
import random
import string

# Set up logging
_logger = logging.getLogger(__name__)


class MessengerWebhook(http.Controller):

    @http.route('/webhook/meta_messenger', auth="public", methods=['GET'], csrf=False, type='http')
    def verify_token(self, **kwargs):
        _logger.info("Webhook verification requested")

        # Get verify_token from messenger setup
        setup = request.env['messenger.setup'].sudo().search([], limit=1)
        verify_token = setup.verify_token if setup else "Akashnil"  # Fallback to default

        _logger.info(f"Comparing tokens: received={kwargs.get('hub.verify_token')}, expected={verify_token}")
        if kwargs.get('hub.mode') == 'subscribe' and kwargs.get('hub.verify_token') == verify_token:
            _logger.info("Webhook verification successful")
            return kwargs.get('hub.challenge')
        _logger.warning("Webhook verification failed")
        return "Verification failed"

    @http.route('/webhook/meta_messenger', auth="public", methods=['POST'], csrf=False, type='http')
    def handle_event(self, **kwargs):
        _logger.info("Received POST request to webhook")
        try:
            data = json.loads(request.httprequest.data.decode('utf-8'))
            _logger.info(f"Received webhook data: {data}")
        except Exception as e:
            _logger.error(f"Failed to decode webhook data: {e}")
            return 'EVENT_RECEIVED_BUT_ERROR'

        # Process the incoming message event
        if 'entry' in data:
            _logger.info(f"Processing {len(data['entry'])} entries")
            for entry in data['entry']:
                page_id = str(entry.get('id', ''))
                _logger.info(f"Processing entry for page_id: {page_id}")
                if 'messaging' in entry:
                    _logger.info(f"Processing {len(entry.get('messaging', []))} messaging events")
                    for event in entry.get('messaging', []):
                        sender_id = event['sender']['id']
                        recipient_id = event.get('recipient', {}).get('id', '')
                        _logger.info(f"Processing message from sender_id: {sender_id}, recipient_id: {recipient_id}")

                        if 'message' in event:
                            message = event['message']

                            # Get message details
                            is_echo = message.get('is_echo', False)
                            facebook_msg_id = message.get('mid')
                            message_text = message.get('text')
                            attachments = message.get('attachments', [])

                            _logger.info(
                                f"Message details - is_echo: {is_echo}, sender_id: {sender_id}, page_id: {page_id}, text: {message_text}, attachments: {len(attachments)}")

                            # Check if this is a message FROM the page (admin/partner message)
                            is_from_page = sender_id == page_id

                            # **HANDLE ADMIN/PARTNER MESSAGES FROM PAGE**
                            # FIXED: Also process attachments without text
                            if is_from_page and is_echo and (message_text or attachments):
                                _logger.info(f"*** MESSAGE FROM PAGE ADMIN DETECTED ***")
                                _logger.info(f"Text: {message_text}, Attachments: {len(attachments)}")
                                _logger.info(
                                    f"This is a message sent from Facebook Page interface to user {recipient_id}")

                                # Check for duplicates
                                if facebook_msg_id:
                                    existing_message = request.env['messenger.message'].sudo().search([
                                        ('facebook_message_id', '=', facebook_msg_id)
                                    ], limit=1)

                                    if existing_message:
                                        _logger.info(
                                            f"Page admin message {facebook_msg_id} already processed. Skipping.")
                                        continue

                                # Process as outgoing message to the recipient
                                try:
                                    _process_outgoing_page_message(page_id, recipient_id, message_text, attachments,
                                                                   facebook_msg_id)
                                    _logger.info("Page admin message processing completed successfully")
                                except Exception as e:
                                    _logger.error(f"Error processing page admin message: {e}", exc_info=True)
                                continue

                            # **Skip other echo messages (from users)**
                            if is_echo and not is_from_page:
                                _logger.info(f"Ignoring echo message from user: {message_text}")
                                continue

                            # **HANDLE REGULAR INCOMING MESSAGES FROM USERS**
                            if not is_from_page and not is_echo:
                                # Check Facebook message ID to prevent duplicates
                                if facebook_msg_id:
                                    existing_message = request.env['messenger.message'].sudo().search([
                                        ('facebook_message_id', '=', facebook_msg_id)
                                    ], limit=1)

                                    if existing_message:
                                        _logger.info(
                                            f"Message with Facebook ID {facebook_msg_id} already processed. Skipping.")
                                        continue

                                _logger.info(f"Processing incoming user message: {message_text}")

                                try:
                                    # Check if we should queue this message or process it immediately
                                    setup = request.env['messenger.setup'].sudo().search([], limit=1)
                                    use_queue = setup.use_queue if setup else False

                                    if use_queue:
                                        _logger.info("Queue mode enabled - queuing message for async processing")
                                        _queue_message(page_id, sender_id, message_text, attachments, facebook_msg_id, event)
                                    else:
                                        _logger.info("Processing message immediately (synchronous mode)")
                                        _process_incoming_message(page_id, sender_id, message_text, attachments,
                                                                  facebook_msg_id)
                                    _logger.info("Incoming user message processing completed successfully")
                                except Exception as e:
                                    _logger.error(f"Error processing incoming user message: {e}", exc_info=True)
                        else:
                            _logger.info("Event does not contain a message")

        return 'EVENT_RECEIVED'

    @http.route('/meta_callback', type='http', auth='public', methods=['GET'], csrf=False)
    def meta_callback(self, **kwargs):
        _logger.info("Received meta_callback request")
        # Handle the callback from Facebook after user authorization.
        try:
            action = request.env.ref('messenger.messenger_setup_action')  # Replace with your action's XML ID
            action_id = action.id
            actionur = f"/odoo/action-{action_id}"
            _logger.info(f"Action URL: {actionur}")
        except Exception as e:
            _logger.error(f"Failed to get action reference: {e}")
            return request.not_found("Action reference error")

        try:
            setup = request.env['messenger.setup'].sudo().search([], limit=1)
            _logger.info(f"Found setup record: {setup}")
            app_id = ""
            graph_url = ""
            sceret = ""
            redirect_uri = ""
            if setup:
                for stp in setup:
                    app_id = stp.app_id
                    graph_url = stp.graph_url
                    sceret = stp.app_secret
                    redirect_uri = stp.redirect_uri
                _logger.info(f"Setup details: app_id={app_id}, graph_url={graph_url}, redirect_uri={redirect_uri}")
            else:
                _logger.warning("No messenger.setup record found")
        except Exception as e:
            _logger.error(f"Failed to get setup details: {e}")
            return "Setup configuration error"

        # Step 1: Extract the authorization code from the callback URL
        authorization_code = kwargs.get('code')
        state = kwargs.get('state', actionur)
        _logger.info(
            f"Authorization code: {authorization_code[:5] if authorization_code else 'None'}... (truncated), state: {state}")
        if not authorization_code:
            _logger.warning("No authorization code found in callback")
            return request.not_found("Authorization code not found.")

        # Step 2: Exchange the authorization code for a User Access Token
        token_url = f"{graph_url}oauth/access_token"
        params = {
            "client_id": app_id,
            "client_secret": sceret,
            "redirect_uri": redirect_uri,
            "code": authorization_code
        }
        _logger.info(f"Requesting access token from: {token_url}")
        try:
            response = requests.get(token_url, params=params)
            _logger.info(f"Token response status: {response.status_code}")
            data = response.json()
            _logger.info("Successfully retrieved token response")
        except Exception as e:
            _logger.error(f"Failed to exchange authorization code: {e}")
            return "Failed to exchange authorization code for token"

        # Step 3: Extract the User Access Token
        if "access_token" in data:
            user_access_token = data["access_token"]
            _logger.info(
                f"Received user access token: {user_access_token[:5] if user_access_token else 'None'}... (truncated)")

            pagedt_url = f"{graph_url}me/accounts"
            pagedtreqparam = {
                "access_token": user_access_token,
            }
            _logger.info(f"Requesting page details from: {pagedt_url}")
            try:
                pagedtresponse = requests.get(pagedt_url, params=pagedtreqparam)
                _logger.info(f"Page details response status: {pagedtresponse.status_code}")
                pagedata = pagedtresponse.json()
                _logger.info(f"Found {len(pagedata.get('data', []))} pages")
            except Exception as e:
                _logger.error(f"Failed to get page details: {e}")
                return "Failed to retrieve page details"

            if pagedtresponse.status_code == 200:
                if pagedata.get('data'):
                    if pagedata['data'][0]:
                        _logger.info("Converting short-lived token to long-lived token")
                        longtermtoken_url = f"{graph_url}oauth/access_token"
                        ltparams = {
                            "grant_type": "fb_exchange_token",
                            "client_secret": sceret,
                            "client_id": app_id,
                            "fb_exchange_token": pagedata['data'][0]["access_token"]
                        }

                        try:
                            pagedtresponse = requests.get(longtermtoken_url, params=ltparams)
                            _logger.info(f"Long-lived token response status: {pagedtresponse.status_code}")
                            pr = pagedtresponse.json()
                            _logger.info("Successfully retrieved long-lived token")
                        except Exception as e:
                            _logger.error(f"Failed to get long-lived token: {e}")
                            # Continue without long-lived token

                        if pagedtresponse.status_code == 200 and "access_token" in pr:
                            try:
                                setup.sudo().write({
                                    'accesstoken': pr["access_token"]
                                })
                                _logger.info("Updated setup record with long-lived token")
                            except Exception as e:
                                _logger.error(f"Failed to update setup record: {e}")

                    _logger.info("Processing page data")
                    for pdata in pagedata["data"]:
                        _logger.info(f"Processing page: {pdata['name']} (ID: {pdata['id']})")
                        try:
                            pageids = request.env['messenger.page'].sudo().search([('name', '=', pdata["id"])], limit=1)
                            _logger.info(f"Page search result: {pageids}")

                            if not pageids:
                                _logger.info(f"Creating new page record for: {pdata['name']}")
                                new_page = request.env['messenger.page'].sudo().create({
                                    'name': pdata["id"],
                                    'page_name': pdata["name"],
                                    'access_token': pdata["access_token"],
                                })
                                _logger.info(f"Created page with ID: {new_page.id}")
                            else:
                                _logger.info(f"Updating existing page: {pageids[0].id}")
                                pageids.sudo().write({
                                    'access_token': pdata["access_token"],
                                })
                                _logger.info("Page updated successfully")
                        except Exception as e:
                            _logger.error(f"Error processing page {pdata.get('id')}: {e}")
                else:
                    _logger.warning("No pages found in response")
            else:
                _logger.warning(f"Failed to get page data: {pagedtresponse.status_code}")

            _logger.info(f"Redirecting to: {state}")
            return request.redirect(state)
        else:
            _logger.error("No access token in response")
            return "Failed to retrieve User Access Token."

    @http.route('/messenger/channels/get_unread', type='json', auth='user')
    def get_unread_channels(self, **kw):
        """Return unread messenger channels for auto-popup"""
        try:
            # Find senders with unread messages
            senders = request.env['messenger.sender'].sudo().search([
                ('new_count', '>', 0),
                ('discuss_channel_id', '!=', False)
            ], order='write_date desc', limit=1)

            # Return channel IDs
            channel_ids = [sender.discuss_channel_id.id for sender in senders if sender.discuss_channel_id]
            return channel_ids
        except Exception as e:
            _logger.error(f"Error getting unread channels: {e}")
            return []


    # Add to MessengerWebhook controller
    @http.route('/web/messenger/check_channels', type='json', auth='user')
    def check_messenger_channels(self):
        # This mimics how livechat system checks for channels
        channels_to_open = request.env['messenger.sender'].sudo().search([
            ('new_count', '>', 0),
            ('discuss_channel_id', '!=', False)
        ]).mapped('discuss_channel_id')

        if channels_to_open:
            return {
                'action': 'discuss.mail.discuss',
                'channel_id': channels_to_open[0].id,
                'options': {'fold_state': 'open', 'auto_open': True}
            }
        return False

    # Instagram-specific webhook endpoints
    @http.route('/webhook/instagram', auth="public", methods=['GET'], csrf=False, type='http')
    def verify_instagram_token(self, **kwargs):
        """Verify Instagram webhook token"""
        _logger.info("Instagram webhook verification requested")

        # Get verify_token from Instagram setup
        setup = request.env['instagram.setup'].sudo().search([('active', '=', True)], limit=1)
        verify_token = setup.verify_token if setup else "InstagramWebhook2024"  # Fallback to default

        _logger.info(f"Comparing Instagram tokens: received={kwargs.get('hub.verify_token')}, expected={verify_token}")
        if kwargs.get('hub.mode') == 'subscribe' and kwargs.get('hub.verify_token') == verify_token:
            _logger.info("Instagram webhook verification successful")
            return kwargs.get('hub.challenge')
        _logger.warning("Instagram webhook verification failed")
        return "Verification failed"

    @http.route('/webhook/instagram', auth="public", methods=['POST'], csrf=False, type='http')
    def handle_instagram_event(self, **kwargs):
        """Handle Instagram webhook events"""
        _logger.info("Received POST request to Instagram webhook")
        try:
            data = json.loads(request.httprequest.data.decode('utf-8'))
            _logger.info(f"Received Instagram webhook data: {data}")
        except Exception as e:
            _logger.error(f"Failed to decode Instagram webhook data: {e}")
            return 'EVENT_RECEIVED_BUT_ERROR'

        # Process Instagram messaging events (same structure as Facebook)
        # Instagram uses the same webhook structure as Facebook Messenger
        if 'entry' in data:
            _logger.info(f"Processing {len(data['entry'])} Instagram entries")
            for entry in data['entry']:
                page_id = entry.get('id', '')
                _logger.info(f"Processing Instagram entry for page_id: {page_id}")
                if 'messaging' in entry:
                    _logger.info(f"Processing {len(entry.get('messaging', []))} Instagram messaging events")
                    for event in entry.get('messaging', []):
                        sender_id = event['sender']['id']
                        recipient_id = event.get('recipient', {}).get('id', '')
                        _logger.info(f"Processing Instagram message from sender_id: {sender_id}, recipient_id: {recipient_id}")

                        if 'message' in event:
                            message = event['message']
                            is_echo = message.get('is_echo', False)
                            facebook_msg_id = message.get('mid')
                            message_text = message.get('text')
                            attachments = message.get('attachments', [])

                            _logger.info(
                                f"Instagram message details - is_echo: {is_echo}, sender_id: {sender_id}, page_id: {page_id}, text: {message_text}, attachments: {len(attachments)}")

                            # Check if this is a message FROM the Instagram page
                            is_from_page = sender_id == page_id

                            # Handle admin messages from Instagram page
                            if is_from_page and is_echo and (message_text or attachments):
                                _logger.info(f"*** INSTAGRAM MESSAGE FROM PAGE ADMIN DETECTED ***")
                                if facebook_msg_id:
                                    existing_message = request.env['messenger.message'].sudo().search([
                                        ('facebook_message_id', '=', facebook_msg_id)
                                    ], limit=1)
                                    if existing_message:
                                        _logger.info(
                                            f"Instagram page admin message {facebook_msg_id} already processed. Skipping.")
                                        continue

                                try:
                                    _process_outgoing_page_message(page_id, recipient_id, message_text, attachments,
                                                                   facebook_msg_id)
                                    _logger.info("Instagram page admin message processing completed successfully")
                                except Exception as e:
                                    _logger.error(f"Error processing Instagram page admin message: {e}", exc_info=True)
                                continue

                            # Skip other echo messages
                            if is_echo and not is_from_page:
                                _logger.info(f"Skipping Instagram echo message (not from page)")
                                continue

                            # Process incoming Instagram message from user
                            # Force platform to 'instagram' since we know it's from Instagram webhook
                            try:
                                _logger.info("Processing incoming Instagram message from user")
                                _process_incoming_message(
                                    page_id=page_id,
                                    sender_id=sender_id,
                                    message_text=message_text,
                                    attachments=attachments,
                                    facebook_msg_id=facebook_msg_id,
                                    platform='instagram'  # Force Instagram platform
                                )
                            except Exception as e:
                                _logger.error(f"Error processing Instagram message: {e}", exc_info=True)

        _logger.info("Instagram webhook processing completed")
        return 'EVENT_RECEIVED'

    @http.route('/instagram_callback', type='http', auth='public', methods=['GET'], csrf=False)
    def instagram_callback(self, **kwargs):
        """Handle Instagram OAuth callback"""
        _logger.info("Received instagram_callback request")
        _logger.info(f"Callback parameters: {kwargs}")

        code = kwargs.get('code')
        error = kwargs.get('error')
        error_description = kwargs.get('error_description')

        if error:
            _logger.error(f"Instagram OAuth error: {error} - {error_description}")
            return request.render('messenger.oauth_error', {
                'error_message': f"{error}: {error_description}"
            })

        if not code:
            _logger.error("No authorization code received")
            return request.render('messenger.oauth_error', {
                'error_message': "No authorization code received from Instagram"
            })

        # Get Instagram setup
        setup = request.env['instagram.setup'].sudo().search([('active', '=', True)], limit=1)
        if not setup:
            _logger.error("No active Instagram setup found")
            return request.render('messenger.oauth_error', {
                'error_message': "No active Instagram setup configuration found"
            })

        # Exchange code for access token
        try:
            token_url = "https://graph.facebook.com/v21.0/oauth/access_token"
            params = {
                'client_id': setup.app_id,
                'client_secret': setup.app_secret,
                'code': code,
                'redirect_uri': setup.redirect_uri
            }

            response = requests.get(token_url, params=params)
            response.raise_for_status()
            token_data = response.json()

            access_token = token_data.get('access_token')
            if access_token:
                _logger.info("Successfully retrieved Instagram access token")

                # You can update the setup with the new token if needed
                # setup.write({'access_token': access_token})

                return request.render('messenger.oauth_success', {
                    'message': "Successfully connected to Instagram! You can now close this window and return to Odoo.",
                    'access_token': access_token[:20] + '...'  # Show partial token
                })
            else:
                _logger.error("No access token in Instagram response")
                return request.render('messenger.oauth_error', {
                    'error_message': "Failed to retrieve Instagram access token"
                })

        except Exception as e:
            _logger.error(f"Error during Instagram OAuth: {e}")
            return request.render('messenger.oauth_error', {
                'error_message': f"OAuth error: {str(e)}"
            })


def _detect_platform(sender_id, page_id=None):
    """
    Detect if message is from Facebook Messenger or Instagram Direct

    Instagram user IDs are typically different from Facebook user IDs.
    We can try to detect by:
    1. Checking if sender_id matches page_id (Instagram uses Instagram-scoped IDs)
    2. Querying Graph API for user info (if username field exists, it's Instagram)
    3. Checking existing sender records

    Returns: 'facebook' or 'instagram'
    """
    _logger.info(f"Detecting platform for sender {sender_id}, page {page_id}")

    # First check if we already know this sender
    existing_sender = request.env['messenger.sender'].sudo().search([
        ('sender', '=', sender_id)
    ], limit=1)

    if existing_sender:
        _logger.info(f"Found existing sender with platform: {existing_sender.platform}")
        return existing_sender.platform

    # Try to detect from user info via Graph API
    setup = request.env['messenger.setup'].sudo().search([], limit=1)
    if setup and setup.accesstoken:
        try:
            # Try to get user info
            url = f"{setup.graph_url}{sender_id}"
            params = {
                'fields': 'id,username,first_name',  # username only exists for Instagram
                'access_token': setup.accesstoken
            }

            response = requests.get(url, params=params, timeout=5)
            if response.status_code == 200:
                data = response.json()
                # If 'username' field exists, it's an Instagram user
                if 'username' in data:
                    _logger.info(f"Detected Instagram user: @{data['username']}")
                    return 'instagram'
                elif 'first_name' in data:
                    _logger.info(f"Detected Facebook user: {data.get('first_name', '')}")
                    return 'facebook'
        except Exception as e:
            _logger.warning(f"Could not detect platform via API: {e}")

    # Default to Facebook Messenger
    _logger.info(f"Platform detection finished: Defaulting to Facebook Messenger for sender {sender_id}")
    return 'facebook'


def _get_platform_specific_user_info(sender_id, platform, access_token, graph_url):
    """
    Get user information specific to the platform

    For Facebook: Try to get first_name, middle_name, last_name
    For Instagram: Only get username (privacy restrictions)

    Returns: (full_name, has_real_name)
    """
    try:
        if platform == 'instagram':
            # Instagram: Only username available
            url = f"{graph_url}{sender_id}"
            params = {
                'fields': 'id,username',
                'access_token': access_token
            }

            response = requests.get(url, params=params, timeout=5)
            if response.status_code == 200:
                data = response.json()
                username = data.get('username', '')
                if username:
                    _logger.info(f"Got Instagram username: @{username}")
                    return f"@{username}", True

            # Fallback for Instagram
            return "Instagram Visitor", False

        else:  # Facebook
            # Facebook: Try to get full name
            url = f"{graph_url}{sender_id}"
            params = {
                'fields': 'first_name,middle_name,last_name',
                'access_token': access_token
            }

            response = requests.get(url, params=params, timeout=5)
            if response.status_code == 200:
                data = response.json()
                first_name = data.get('first_name', '')
                middle_name = data.get('middle_name', '')
                last_name = data.get('last_name', '')

                name_parts = [part for part in [first_name, middle_name, last_name] if part.strip()]
                if name_parts:
                    full_name = ' '.join(name_parts)
                    _logger.info(f"Got Facebook name: {full_name}")
                    return full_name, True

            # Fallback for Facebook
            return "Facebook Visitor", False

    except Exception as e:
        _logger.error(f"Error getting platform-specific user info: {e}")
        return f"{'Instagram' if platform == 'instagram' else 'Facebook'} Visitor", False


def _queue_message(page_id, sender_id, message_text, attachments=None, facebook_msg_id=None, full_event=None):
    """Queue a message for asynchronous processing"""
    _logger.info(f"Queuing message from sender {sender_id} for page {page_id}")

    try:
        # Create queue item
        queue_item = request.env['messenger.queue'].sudo().create({
            'sender_id': sender_id,
            'page_id': page_id,
            'message_text': message_text or '',
            'message_data': json.dumps(full_event) if full_event else json.dumps({
                'text': message_text,
                'mid': facebook_msg_id,
                'attachments': attachments or []
            }),
            'state': 'pending',
            'priority': 10,  # Normal priority
        })

        _logger.info(f"Message queued successfully with ID: {queue_item.id}")
        return queue_item

    except Exception as e:
        _logger.error(f"Failed to queue message: {e}", exc_info=True)
        # Fallback to immediate processing if queuing fails
        _logger.warning("Falling back to immediate processing due to queue error")
        return _process_incoming_message(page_id, sender_id, message_text, attachments, facebook_msg_id)


def _process_incoming_message(page_id, sender_id, message_text, attachments=None, facebook_msg_id=None, platform=None, instagram_setup_id=None):
    """Process incoming message (Facebook/Instagram) and create discuss chat entry"""
    _logger.info(f"START: Processing message from {sender_id}: {message_text}")

    # Get Instagram setup if provided or find active one for this page
    instagram_setup = None
    instagram_setup_name = None
    if instagram_setup_id:
        instagram_setup = request.env['instagram.setup'].sudo().browse(instagram_setup_id)
        instagram_setup_name = instagram_setup.name if instagram_setup else None
    elif platform == 'instagram':
        # Find active Instagram setup (first active one if multiple exist)
        instagram_setup = request.env['instagram.setup'].sudo().search([('active', '=', True)], limit=1)
        instagram_setup_name = instagram_setup.name if instagram_setup else None
        instagram_setup_id = instagram_setup.id if instagram_setup else None

    # Get or create sender record
    _logger.info("Looking up sender record")
    sendername = "New Lead"
    try:
        sender = request.env['messenger.sender'].sudo().search([('sender', '=', sender_id)], limit=1)
        _logger.info(f"Sender search result: {sender}")
        if sender and not sender.discuss_channel_id:
            _logger.warning(f"Sender {sender_id} exists but has no discuss channel")
    except Exception as e:
        _logger.error(f"Error searching for sender: {e}")
        raise

    _logger.info("Looking up page record")
    try:
        page = request.env['messenger.page'].sudo().search([('name', '=', page_id)], limit=1)
        _logger.info(f"Page search result: {page}")
        pagename = ""
        if page:
            for pg in page:
                pagename = pg.page_name
            _logger.info(f"Page name: {pagename}")
    except Exception as e:
        _logger.error(f"Error searching for page: {e}")
        raise

    # Fetch sender information from Facebook FIRST (before creating sender)
    _logger.info("Fetching setup for API access token")
    try:
        setup = request.env['messenger.setup'].sudo().search([], limit=1)
        _logger.info(f"Setup search result: {setup}")
        access_token = ""
        if setup:
            access_token = setup.accesstoken
            _logger.info(f"Found access token: {access_token[:5] if access_token else 'None'}... (truncated)")
        else:
            _logger.warning("No setup record found, cannot fetch sender details from Facebook")
    except Exception as e:
        _logger.error(f"Error getting setup: {e}")
        # Continue without access token

    # Detect platform (Facebook Messenger or Instagram Direct)
    # Use forced platform if provided (e.g., from Instagram webhook), otherwise detect
    if not platform:
        platform = _detect_platform(sender_id, page_id)
        _logger.info(f"Detected platform: {platform}")
    else:
        _logger.info(f"Using forced platform: {platform}")

    # Get platform-specific user information
    full_name = sendername
    has_real_name = False
    if access_token and setup:
        _logger.info(f"Fetching sender details for {platform} user {sender_id}")
        full_name, has_real_name = _get_platform_specific_user_info(
            sender_id, platform, access_token, setup.graph_url
        )
        sendername = full_name
        _logger.info(f"Got user name: {full_name} (has_real_name: {has_real_name})")

    if not sender:
        _logger.info(f"Creating new sender record for {sender_id}")
        try:
            # Create a new sender with the fetched name
            sender_vals = {
                'page_id': page_id,
                'page_name': pagename,
                'sender': sender_id,
                'name': sendername,  # Use the actual name
                'full_name': full_name,  # Store full name separately
                'platform': platform,  # Facebook or Instagram
                'new_count': 1
            }
            # Add Instagram setup if applicable
            if platform == 'instagram' and instagram_setup_id:
                sender_vals['instagram_setup_id'] = instagram_setup_id

            sender = request.env['messenger.sender'].sudo().create(sender_vals)
            _logger.info(f"Created new sender with ID: {sender.id}, name: {sendername}, platform: {platform}, instagram_setup: {instagram_setup_name}")
        except Exception as e:
            _logger.error(f"Failed to create sender: {e}")
            raise
    else:
        _logger.info("Updating existing sender")
        try:
            lastval = sender.new_count + 1
            # Update both name and full_name for existing senders
            update_vals = {
                'new_count': lastval,
                'full_name': full_name
            }
            # Only update name if it's currently "New Lead" or similar generic name
            if sender.name in ['New Lead', 'Unknown User', ''] or sender.name.startswith('User '):
                update_vals['name'] = sendername
            sender.sudo().write(update_vals)
            _logger.info(f"Updated message count to {lastval}, name: {sendername}")
            # Update has_real_name flag for existing senders
            if sender.full_name and sender.full_name not in ['New Lead', 'Unknown User',
                                                             ''] and not sender.full_name.startswith('User '):
                has_real_name = True
        except Exception as e:
            _logger.error(f"Failed to update sender: {e}")
            raise

    # Process attachments first - create ir.attachment records
    _logger.info(f"Processing {len(attachments) if attachments else 0} attachments")
    attachment_ids = []
    attachment_data = []

    if attachments:
        for idx, attachment in enumerate(attachments):
            attachment_type = attachment.get('type')
            payload = attachment.get('payload', {})
            _logger.info(f"Processing attachment {idx + 1}: type={attachment_type}")

            # ADDED: Detect voice messages
            attachment_url = payload.get('url', '')
            is_voice_message = (
                    attachment_type == 'audio' and
                    ('audioclip' in attachment_url or '.mp4' in attachment_url.lower())
            )
            _logger.info(f"Is voice message: {is_voice_message}")

            if attachment_type in ['image', 'audio', 'video', 'file']:
                url = payload.get('url')
                if url:
                    try:
                        # Download the attachment
                        _logger.info(f"Downloading attachment from: {url}")
                        response = requests.get(url, timeout=30)

                        if response.status_code == 200:
                            # Determine filename and mimetype
                            if is_voice_message:
                                # Special handling for voice messages
                                # FIX: Use .m4a extension so Odoo recognizes it as audio
                                file_extension = 'm4a'
                                filename = f"voice_message_{facebook_msg_id}_{idx + 1}.{file_extension}"
                                mimetype = 'audio/mp4'
                            else:
                                file_extension = _get_file_extension(attachment_type)
                                filename = f"{attachment_type}_{facebook_msg_id}_{idx + 1}.{file_extension}"
                                mimetype = _get_mimetype(attachment_type)

                            # Create ir.attachment
                            attachment_record = request.env['ir.attachment'].sudo().create({
                                'name': filename,
                                'type': 'binary',
                                'datas': base64.b64encode(response.content).decode('utf-8'),
                                'res_model': 'messenger.sender',
                                'res_id': sender.id,
                                'mimetype': mimetype,
                            })

                            attachment_ids.append(attachment_record.id)
                            attachment_data.append({
                                'type': attachment_type,
                                'url': url,
                                'attachment_id': attachment_record.id,
                                'size': len(response.content),
                                'is_voice_message': is_voice_message  # ADDED: Include voice message flag
                            })

                            _logger.info(f"Created attachment record: {attachment_record.id}")
                            if is_voice_message:
                                _logger.info(f"Detected and processed voice message: {filename}")
                        else:
                            _logger.error(f"Failed to download attachment: {response.status_code}")
                    except Exception as e:
                        _logger.error(f"Error processing attachment: {e}")

    # Save the message in messenger.message
    _logger.info("Creating messenger.message record")
    try:
        messenger_message_data = {
            'sender_id': sender.id,
            'is_outgoing': False,  # This is an incoming message
            'facebook_message_id': facebook_msg_id,
        }

        # Add text message if present
        if message_text:
            messenger_message_data['message_text'] = message_text

        # Add attachment data if present
        if attachment_data:
            messenger_message_data['attachment_data'] = json.dumps(attachment_data)

            # ADDED: Check if any attachment is a voice message
            is_voice_message = any(att.get('is_voice_message', False) for att in attachment_data)
            messenger_message_data['is_voice_message'] = is_voice_message

        messenger_message = request.env['messenger.message'].sudo().create(messenger_message_data)
        _logger.info(f"Created message record with ID: {messenger_message.id}")
    except Exception as e:
        _logger.error(f"Failed to create message record: {e}")
        raise

    # DISCUSS INTEGRATION
    # Check for existing discuss channel
    _logger.info("Checking for existing discuss channel")
    try:
        existing_channel = sender.discuss_channel_id
        if existing_channel:
            _logger.info(f"Existing discuss channel: {existing_channel.id} with name: {existing_channel.name}")
        else:
            # Check if there's an orphaned channel for this sender
            orphaned_channels = request.env['discuss.channel'].sudo().search([
                ('channel_type', '=', 'livechat'),
                ('livechat_channel_id.name', '=', 'messenger'),
                '|',
                ('name', 'ilike', f"{full_name}%"),
                ('name', 'ilike', f"{sendername}%")
            ], limit=1)

            if orphaned_channels:
                _logger.info(f"Found orphaned channel {orphaned_channels[0].id}, linking to sender")
                sender.sudo().write({'discuss_channel_id': orphaned_channels[0].id})
                existing_channel = orphaned_channels[0]
    except Exception as e:
        _logger.error(f"Error checking for discuss channel: {e}")
        raise

    if not existing_channel:
        _logger.info("No discuss channel exists, creating new one")
        try:
            # Create or get guest for visitor (following Odoo pattern)
            # Guest name format: "[Instagram Setup Name] Visitor #INS SID-{sender_id} (Bangladesh)"
            # or "[Page Name] Visitor #FB SID-{sender_id} (Bangladesh)" for Facebook
            if platform == 'instagram' and instagram_setup_name:
                page_prefix = f"[{instagram_setup_name}] "
            elif pagename:
                page_prefix = f"[{pagename}] "
            else:
                page_prefix = ""

            platform_prefix = "INS" if platform == 'instagram' else "FB"
            # FIX: Remove hardcoded (Bangladesh) to prevent duplication
            # Odoo automatically adds country if country_id is set on the guest
            guest_name = f"{page_prefix}Visitor #{platform_prefix} SID-{sender_id}"
            _logger.info(f"Creating/getting guest with name: {guest_name}")

            try:
                # Odoo 18: Create or find guest manually (no _get_or_create_guest in Odoo 18)
                guest = request.env['mail.guest'].sudo().search([('name', '=', guest_name)], limit=1)
                if not guest:
                    guest = request.env['mail.guest'].sudo().create({
                        'name': guest_name,
                        'timezone': 'Asia/Dhaka',
                    })
                _logger.info(f"Guest ID: {guest.id}, Name: {guest.name}")
            except Exception as e:
                _logger.error(f"Error creating/getting guest: {e}")
                raise

            # Find or create messenger livechat channel
            _logger.info("Looking for 'messenger' livechat channel")
            try:
                messenger_channel = request.env['im_livechat.channel'].sudo().search([('name', '=', 'messenger')],
                                                                                     limit=1)
                if not messenger_channel:
                    _logger.info("Creating new 'messenger' livechat channel")
                    messenger_channel = request.env['im_livechat.channel'].sudo().create({
                        'name': 'messenger',
                        'button_text': 'Chat with Facebook Messenger',
                        'user_ids': [(6, 0, [request.env.ref('base.user_admin').id])],
                    })
                    _logger.info(f"Created livechat channel with ID: {messenger_channel.id}")
                else:
                    _logger.info(f"Using existing livechat channel with ID: {messenger_channel.id}")
            except Exception as e:
                _logger.error(f"Error handling livechat channel: {e}")
                raise

            # Create discuss channel using Odoo's standard pattern
            _logger.info("Creating new discuss.channel using Odoo pattern")
            try:
                # Get operator info - use page's assigned user if available
                country_id = False

                # Odoo 18: _get_livechat_discuss_channel_vals() signature changed
                # It now takes: anonymous_name, previous_operator_id, chatbot_script, user_id, country_id, lang
                # And internally calls _get_operator() to find available operator

                previous_operator_id = None
                # Check if page has assigned users
                if page and page.auto_assign and page.assigned_user_ids:
                    _logger.info(f"Using page's assigned user (auto-assign enabled)")
                    assigned_user = page.get_next_assigned_user()
                    previous_operator_id = assigned_user.partner_id.id
                    _logger.info(f"Assigned user: {assigned_user.name} (Partner ID: {previous_operator_id})")

                # Add guest to context (Odoo pattern)
                messenger_channel = messenger_channel.with_context(guest=guest)
                request.update_context(guest=guest)

                # Get channel vals using Odoo 18's method signature
                # The method will automatically find an operator using _get_operator()
                channel_vals = messenger_channel._get_livechat_discuss_channel_vals(
                    anonymous_name=guest_name,
                    previous_operator_id=previous_operator_id,
                    country_id=country_id,
                    lang='en_US'
                )

                if not channel_vals:
                    # Fallback: Force create channel with admin user or assigned user if no operator is online
                    _logger.warning("No online operator found, forcing creation with available user")
                    
                    operator_partner_id = previous_operator_id
                    if not operator_partner_id:
                        # Default to admin if no assigned user
                        operator_partner_id = request.env.ref('base.user_admin').partner_id.id
                        
                    channel_vals = {
                        'channel_member_ids': [
                            (0, 0, {'partner_id': operator_partner_id}),
                            (0, 0, {'guest_id': guest.id})
                        ],
                        'livechat_active': True,
                        'livechat_operator_id': operator_partner_id,
                        'livechat_channel_id': messenger_channel.id,
                        'anonymous_name': guest_name,
                        'anonymous_name': guest_name,
                        'country_id': country_id,
                        'channel_type': 'livechat',
                        'channel_type': 'livechat',
                        'name': guest_name,
                    }

                channel_vals.update({
                    'messenger_page_id': page.id if page else False,  # Track which page this belongs to
                })

                # Create channel
                discuss_channel = request.env['discuss.channel'].sudo().create(channel_vals)
                _logger.info(f"Created discuss channel with ID: {discuss_channel.id} and name: {discuss_channel.name}")

                # Odoo 18: Set custom_channel_name on all members to override frontend computed displayName
                # The frontend JavaScript checks if custom_channel_name is set and uses it instead
                # of computing "[operator_name] ([country])" from the correspondent
                discuss_channel.sudo().write({'name': guest_name})
                for member in discuss_channel.channel_member_ids:
                    member.sudo().write({
                        'custom_channel_name': guest_name,
                        'fold_state': 'open'  # Pin channel (opens chat window)
                    })
                _logger.info(f"Set custom channel name to: {guest_name} for all members")

                # Connect this sender to the discuss channel
                sender.sudo().write({'discuss_channel_id': discuss_channel.id})
                _logger.info(f"Linked sender to discuss channel ID: {discuss_channel.id}")
                existing_channel = discuss_channel

            except Exception as e:
                _logger.error(f"Error creating discuss channel: {e}")
                raise

        except Exception as e:
            _logger.error(f"Failed to create discuss channel: {e}", exc_info=True)
            # Continue without the discuss channel

    # Post message to the channel (new or existing)
    if existing_channel:
        _logger.info(f"Posting message to discuss channel: {existing_channel.id}")
        try:
            channel = existing_channel
            _logger.info(f"Channel ID: {channel.id}, Name: {channel.name}")

            # Get or create guest for the channel
            guest_name = full_name
            guest = request.env['mail.guest'].sudo().search([('name', '=', guest_name)], limit=1)

            if not guest:
                _logger.info(f"Creating new mail.guest for {guest_name}")
                guest = request.env['mail.guest'].sudo().create({
                    'name': guest_name,
                    'timezone': 'Asia/Dhaka',
                    'lang': 'en_US',
                })
                _logger.info(f"Created guest with ID: {guest.id}")

            # Create message body
            message_body = ""
            if message_text:
                message_body = f"<p>{message_text}</p>"

            # Add attachment indicators to body
            if attachment_data:
                for att in attachment_data:
                    if att['type'] == 'image':
                        message_body += f"<p>📷 Image</p>"
                    elif att['type'] == 'audio':
                        # IMPROVED: Check if it's a voice message specifically
                        if att.get('is_voice_message', False):
                            message_body += f"<p>🎵 Voice message</p>"
                        else:
                            message_body += f"<p>🎵 Audio</p>"
                    elif att['type'] == 'video':
                        message_body += f"<p>🎥 Video</p>"
                    else:
                        message_body += f"<p>📎 File</p>"

            if not message_body:
                message_body = "<p>Attachment</p>"

            _logger.info(f"Message body: {message_body}")

            # Prepare mail.message data
            mail_message_vals = {
                'body': message_body,
                'model': 'discuss.channel',
                'res_id': channel.id,
                'record_name': channel.name,
                'message_type': 'comment',
                'subtype_id': request.env.ref('mail.mt_comment').id,
                'author_id': False,  # Set to False for anonymous visitor
                'author_guest_id': guest.id,
                'is_internal': False,
                'record_company_id': request.env.company.id,
                'email_add_signature': True,
            }

            # Add attachments to the message
            if attachment_ids:
                mail_message_vals['attachment_ids'] = [(6, 0, attachment_ids)]
                _logger.info(f"Adding {len(attachment_ids)} attachments to message")

            # Create mail.message for the discuss channel
            _logger.info("Creating mail.message record")
            mail_message = request.env['mail.message'].sudo().create(mail_message_vals)
            _logger.info(f"Created mail.message with ID: {mail_message.id}")

            # Add message to the channel
            _logger.info("Adding message to channel message_ids")
            channel.sudo().write({
                'message_ids': [(4, mail_message.id)],
            })
            _logger.info("Successfully added message to channel")

            # Send proper notifications for Odoo 18 real-time updates
            _logger.info("Sending bus notification")
            try:
                # Send notification to all channel members
                for member in channel.channel_member_ids:
                    partner = member.partner_id

                    # Send a notification about the new message
                    request.env['bus.bus']._sendone(
                        f"{request.env.cr.dbname},res.partner,{partner.id}",
                        'mail.message/new',
                        {
                            'id': mail_message.id,
                            'model': 'mail.message',
                            'res_id': channel.id,
                            'channel_id': channel.id,
                        }
                    )

                # Use the channel's built-in notification
                try:
                    channel._notify_thread(mail_message)
                except Exception as e:
                    _logger.warning(f"Channel _notify_thread failed: {e}")

                _logger.info("Successfully sent bus notifications")
            except Exception as e:
                _logger.warning(f"Could not send bus notification: {e}")

            # Link the messenger message to the mail message
            _logger.info("Linking messenger message to mail message")
            messenger_message.sudo().write({
                'mail_message_id': mail_message.id
            })
            _logger.info("Successfully linked messages")

            _logger.info(f"Posted message to discuss channel {channel.id}")

        except Exception as e:
            _logger.error(f"Error posting message to channel: {e}")
            raise

    # Trigger the chat window to open with simplified notifications
    try:
        if sender.discuss_channel_id:
            channel = sender.discuss_channel_id
            _logger.info(f"Sending direct chat window open request for channel: {channel.id}")

            # Only notify the members of the channel
            # Filter out the guest/public users (where partner_id is False or they are not internal)
            channel_members = channel.channel_member_ids.filtered(
                lambda m: m.partner_id and m.partner_id.user_ids and not m.partner_id.user_ids[0].share
            )
            admin_partners = channel_members.mapped('partner_id')

            for partner in admin_partners:
                # Check if member already exists
                existing_member = request.env['discuss.channel.member'].sudo().search([
                    ('channel_id', '=', channel.id),
                    ('partner_id', '=', partner.id)
                ], limit=1)

                if not existing_member:
                    # Create new member if doesn't exist
                    new_member = request.env['discuss.channel.member'].sudo().create({
                        'channel_id': channel.id,
                        'partner_id': partner.id,
                    })
                    # Pin channel after creation
                    new_member.sudo().write({
                        'fold_state': 'open',
                    })
                else:
                    # Pin channel for existing member
                    existing_member.sudo().write({
                        'fold_state': 'open',
                    })

                # Send notifications to trigger popup and refresh
                request.env['bus.bus']._sendone(
                    f"{request.env.cr.dbname},res.partner,{partner.id}",
                    'discuss.channel/unread_counter_changed',
                    {
                        'id': channel.id,
                        'unread_counter': sender.new_count,
                    }
                )

                # Send a custom notification for our JS to handle
                request.env['bus.bus']._sendone(
                    f"{request.env.cr.dbname},res.partner,{partner.id}",
                    'messenger.open_channel',
                    {
                        'channel_id': channel.id,
                        'force_open': True,
                    }
                )

            _logger.info("Sent direct chat window notifications to all admin users")
    except Exception as e:
        _logger.error(f"Failed to trigger discuss popup: {e}")

    _logger.info("FINISHED: Processing Facebook message")
    return True
def _create_attachment_from_url(url, attachment_type, sender_id, facebook_msg_id):
        """Download Facebook attachment and create ir.attachment"""
        try:
            response = requests.get(url, timeout=30)
            if response.status_code == 200:
                # Determine filename
                filename = f"{attachment_type}_{facebook_msg_id}.{_get_file_extension(attachment_type)}"

                # Create ir.attachment - Odoo will handle the file properly
                attachment = request.env['ir.attachment'].sudo().create({
                    'name': filename,
                    'type': 'binary',
                    'datas': base64.b64encode(response.content).decode('utf-8'),  # FIX: Decode to string
                    'res_model': 'messenger.sender',
                    'res_id': sender_id,
                    'mimetype': _get_mimetype(attachment_type),
                })
                return attachment.id
        except Exception as e:
            _logger.error(f"Error creating attachment: {e}")
        return None

def _get_file_extension(attachment_type):
        """Get appropriate file extension based on attachment type"""
        extensions = {
            'image': 'jpg',
            'audio': 'm4a',
            'video': 'mp4',
            'file': 'bin'
        }
        return extensions.get(attachment_type, 'bin')


def _process_outgoing_page_message(page_id, recipient_id, message_text, attachments=None, facebook_msg_id=None):
    """Process message sent from Facebook Page interface by admin/partner"""
    _logger.info(f"START: Processing page admin message to {recipient_id}: {message_text}")

    # Find the sender record for the recipient
    sender = request.env['messenger.sender'].sudo().search([('sender', '=', recipient_id)], limit=1)

    if not sender:
        _logger.warning(f"No sender record found for recipient {recipient_id}")
        # Try to create a basic sender record if not exists
        try:
            sender = request.env['messenger.sender'].sudo().create({
                'page_id': page_id,
                'sender': recipient_id,
                'name': f"FB {recipient_id}",
                'new_count': 0
            })
            _logger.info(f"Created new sender record for {recipient_id}")
        except Exception as e:
            _logger.error(f"Failed to create sender record: {e}")
            return False

    _logger.info(f"Found sender record: {sender.id} - {sender.name}")

    # Process attachments if any
    attachment_ids = []
    attachment_data = []

    if attachments:
        for idx, attachment in enumerate(attachments):
            attachment_type = attachment.get('type')
            payload = attachment.get('payload', {})
            url = payload.get('url')

            if url and attachment_type in ['image', 'audio', 'video', 'file']:
                try:
                    # Download the attachment
                    response = requests.get(url, timeout=30)

                    if response.status_code == 200:
                        file_extension = _get_file_extension(attachment_type)
                        filename = f"page_{attachment_type}_{facebook_msg_id}_{idx + 1}.{file_extension}"
                        mimetype = _get_mimetype(attachment_type)

                        # Create ir.attachment
                        attachment_record = request.env['ir.attachment'].sudo().create({
                            'name': filename,
                            'type': 'binary',
                            'datas': base64.b64encode(response.content).decode('utf-8'),
                            'res_model': 'messenger.sender',
                            'res_id': sender.id,
                            'mimetype': mimetype,
                        })

                        attachment_ids.append(attachment_record.id)
                        attachment_data.append({
                            'type': attachment_type,
                            'url': url,
                            'attachment_id': attachment_record.id,
                            'size': len(response.content)
                        })

                        _logger.info(f"Created attachment record: {attachment_record.id}")
                except Exception as e:
                    _logger.error(f"Error processing attachment: {e}")

    # Create messenger message record for the outgoing message from page
    messenger_message_data = {
        'sender_id': sender.id,
        'is_outgoing': True,  # This is an outgoing message from page
        'facebook_message_id': facebook_msg_id,
        'sent_to_facebook': True,  # Already sent, came from Facebook
        'my_message_text': message_text,  # Use my_message_text for outgoing
        'received_at': fields.Datetime.now(),
    }

    # Add attachment data if present
    if attachment_data:
        messenger_message_data['attachment_data'] = json.dumps(attachment_data)
        messenger_message_data['attachment_ids'] = [(6, 0, attachment_ids)]

    messenger_message = request.env['messenger.message'].sudo().create(messenger_message_data)
    _logger.info(f"Created outgoing message record with ID: {messenger_message.id}")

    # If there's a discuss channel, post the message there too
    if sender.discuss_channel_id:
        channel = sender.discuss_channel_id
        _logger.info(f"Posting outgoing page message to discuss channel: {channel.id}")

        try:
            # Create message body
            message_body = ""
            if message_text:
                message_body = f"<p>{message_text}</p>"

            # Add attachment indicators
            if attachment_data:
                for att in attachment_data:
                    if att['type'] == 'image':
                        message_body += f"<p>📷 Image sent</p>"
                    elif att['type'] == 'audio':
                        message_body += f"<p>🎵 Audio sent</p>"
                    elif att['type'] == 'video':
                        message_body += f"<p>🎥 Video sent</p>"
                    else:
                        message_body += f"<p>📎 File sent</p>"

            if not message_body:
                message_body = "<p>Message sent from Facebook Page</p>"

            # Use the channel's livechat operator as the message author
            # This ensures the echo message shows the correct operator name
            admin_partner_id = channel.livechat_operator_id.id
            _logger.info(f"Using channel operator as author: {channel.livechat_operator_id.name} (ID: {admin_partner_id})")

            # Create mail.message for the discuss channel with sudo()
            mail_message_vals = {
                'body': message_body,
                'model': 'discuss.channel',
                'res_id': channel.id,
                'record_name': channel.name,
                'message_type': 'comment',
                'subtype_id': request.env.ref('mail.mt_comment').id,
                'author_id': admin_partner_id,  # Use the admin partner ID
                'author_guest_id': False,
                'is_internal': False,
                'record_company_id': request.env.company.id,
                'email_add_signature': True,
                'date': fields.Datetime.now(),
            }

            # Add attachments to the message
            if attachment_ids:
                mail_message_vals['attachment_ids'] = [(6, 0, attachment_ids)]

            # Create mail.message for the discuss channel with sudo()
            mail_message = request.env['mail.message'].sudo().create(mail_message_vals)
            _logger.info(f"Created outgoing mail.message with ID: {mail_message.id}")

            # Add message to the channel with sudo()
            channel.sudo().write({
                'message_ids': [(4, mail_message.id)],
            })

            # Link the messenger message to the mail message
            messenger_message.sudo().write({
                'mail_message_id': mail_message.id
            })

            # Send notifications to refresh the channel
            try:
                # Send notification to all channel members
                for member in channel.channel_member_ids:
                    partner = member.partner_id
                    request.env['bus.bus']._sendone(
                        f"{request.env.cr.dbname},res.partner,{partner.id}",
                        'mail.message/new',
                        {
                            'id': mail_message.id,
                            'model': 'mail.message',
                            'res_id': channel.id,
                            'channel_id': channel.id,
                        }
                    )

                # Also try the channel's built-in notification
                try:
                    channel._notify_thread(mail_message)
                except Exception as e:
                    _logger.warning(f"Channel _notify_thread failed: {e}")

                _logger.info("Successfully sent notifications for page admin message")
            except Exception as e:
                _logger.warning(f"Could not send notification: {e}")

        except Exception as e:
            _logger.error(f"Error posting page admin message to channel: {e}")
            # Even if posting to discuss fails, we still created the messenger message
            # So this is not a complete failure

    _logger.info("FINISHED: Processing page admin message")
    return True

def _get_mimetype(attachment_type):
        """Get MIME type based on attachment type"""
        mimetypes = {
            'image': 'image/jpeg',
            'audio': 'audio/mp4',
            'video': 'video/mp4',
            'file': 'application/octet-stream'
        }
        return mimetypes.get(attachment_type, 'application/octet-stream')
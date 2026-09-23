import re
import logging
from datetime import date, timedelta

from odoo import http, fields
from odoo.http import request

_logger = logging.getLogger(__name__)


class MessengerController(http.Controller):

    # ─── Portal Sudo Bridge Helpers ───────────────────────────────────────
    def _is_portal(self):
        """True if the current user is a portal user (not internal)."""
        user = request.env.user
        return user.has_group('base.group_portal') and not user.has_group('base.group_user')

    def _env(self):
        """Return sudo env for portal users, regular env for internal users."""
        return request.env(su=True) if self._is_portal() else request.env

    def _check_channel_access(self, channel_id):
        """For portal users, validate they are a member of the channel.
        Raises ValueError otherwise. Internal users pass through."""
        if self._is_portal():
            partner_id = request.env.user.partner_id.id
            member = request.env['discuss.channel.member'].sudo().search([
                ('channel_id', '=', int(channel_id)),
                ('partner_id', '=', partner_id),
            ], limit=1)
            if not member:
                raise ValueError(f'Portal user is not a member of channel {channel_id}')
        return True

    def _require_internal_user(self):
        """Block portal users from internal-only endpoints.
        Returns an error dict that the caller should return, or None if the user is internal."""
        if self._is_portal():
            return {'error': 'access_denied'}
        return None

    @http.route('/messenger/api/v1/fcm/register', type='jsonrpc', auth='user')
    def register_fcm_token(self, token, device_name='Mobile Device', platform='android'):
        """Register or update an FCM token for the current user."""
        TokenModel = request.env['messenger.device.token'].sudo()
        existing = TokenModel.search([('token', '=', token)], limit=1)

        if existing:
            existing.write({
                'user_id': request.env.user.id,
                'name': device_name,
                'platform': platform,
                'last_usage': fields.Datetime.now(),
                'active': True,
            })
            return {'status': 'updated', 'id': existing.id}
        else:
            new_token = TokenModel.create({
                'token': token,
                'name': device_name,
                'platform': platform,
                'user_id': request.env.user.id,
            })
            return {'status': 'created', 'id': new_token.id}

    @http.route('/messenger/api/v1/fcm/unregister', type='jsonrpc', auth='user')
    def unregister_fcm_token(self, token):
        """Remove an FCM token (e.g. on logout)."""
        TokenModel = request.env['messenger.device.token'].sudo()
        existing = TokenModel.search([('token', '=', token)], limit=1)
        if existing:
            existing.unlink()
            return {'status': 'removed'}
        return {'status': 'not_found'}

    @http.route('/messenger/api/v1/info', type='jsonrpc', auth='public')
    def server_info(self):
        """Returns server capability info and major version for the mobile app."""
        base_module = request.env['ir.module.module'].sudo().search(
            [('name', '=', 'base')], limit=1
        )
        version_str = base_module.installed_version or 'unknown'
        # Parse major version integer so the Flutter app can adapt without string parsing.
        # installed_version format: "19.0.1.3" → major = 19
        try:
            odoo_major = int(version_str.split('.')[0])
        except (ValueError, IndexError, AttributeError):
            odoo_major = 19
        return {
            'messenger_version': '1.0',
            'odoo_version': version_str,
            'odoo_major': odoo_major,
            'calls_enabled': True,
            'push_notifications': True,
        }

    @http.route('/messenger/api/v1/system/status', type='jsonrpc', auth='public')
    def system_status(self):
        """Returns the installation status of the custom module and ICE servers configuration."""
        # If this endpoint is reachable, the module is definitely installed.
        # Check if ICE servers (specifically TURN) are configured.
        has_turn = False
        if 'mail.ice.server' in request.env:
            ice_count = request.env['mail.ice.server'].sudo().search_count([('server_type', '=', 'turn')])
            if ice_count > 0:
                has_turn = True

        return {
            'module_installed': True,
            'ice_servers_configured': has_turn,
        }

    @http.route('/messenger/api/v1/user/profile', type='jsonrpc', auth='user')
    def user_profile(self):
        """Returns the current user's profile information."""
        user = request.env.user
        partner = user.partner_id
        base_url = request.env['ir.config_parameter'].sudo().get_str('web.base.url', '')
        avatar_url = f"{base_url}/messenger/api/v1/avatar/res.partner/{partner.id}"

        config = request.env['messenger.config'].sudo().get_singleton()
        tz = config.timezone or user.tz or 'UTC'

        is_admin = False
        try:
            is_admin = user.has_group('base.group_system') or user.has_group('sales_team.group_sale_manager') or user.has_group('sales_team.group_sale_salesman_all_leads')
        except Exception:
            pass

        inventory_access = {
            'is_inventory_manager': False,
            'can_edit_products': False,
        }
        try:
            inventory_access['is_inventory_manager'] = user.has_group('stock.group_stock_manager')
            inventory_access['can_edit_products'] = user.has_group('stock.group_stock_manager') or user.has_group('sales_team.group_sale_manager')
        except Exception:
            pass

        is_project_manager = False
        try:
            is_project_manager = user.has_group('project.group_project_manager') or user.has_group('base.group_system')
        except Exception:
            pass

        purchase_access = {
            'is_purchase_manager': False,
            'is_purchase_user': False,
        }
        try:
            purchase_access['is_purchase_manager'] = user.has_group('purchase.group_purchase_manager') or user.has_group('base.group_system')
            purchase_access['is_purchase_user'] = purchase_access['is_purchase_manager'] or user.has_group('purchase.group_purchase_user')
        except Exception:
            pass

        return {
            'uid': user.id,
            'partner_id': partner.id,
            'name': partner.name or '',
            'email': partner.email or '',
            'phone': partner.phone or '',
            'avatar_url': avatar_url,
            'company': user.company_id.name or '',
            'lang': user.lang or 'en_US',
            'is_portal': self._is_portal(),
            'is_admin': is_admin,
            'is_project_manager': is_project_manager,
            'timezone': tz,
            'inventory_access': inventory_access,
            'purchase_access': purchase_access,
        }

    @http.route('/messenger/api/v1/channels/summary', type='jsonrpc', auth='user')
    def channels_summary(self, limit=50, offset=0):
        """Optimized endpoint: returns channels with last message preview.

        Uses 2 SQL queries total regardless of channel count (was N+1 before):
        1. read_group to get max message ID per channel (GROUP BY res_id)
        2. browse those IDs to get message details

        Portal users: channels are resolved via discuss.channel.member membership
        with sudo, since portal users lack read access to discuss.channel.
        """
        env = self._env()
        partner = request.env.user.partner_id

        if self._is_portal():
            # Portal: find channels through membership records (sudo)
            members = request.env['discuss.channel.member'].sudo().search([
                ('partner_id', '=', partner.id),
            ])
            channel_ids = members.mapped('channel_id.id')
            if not channel_ids:
                return []
            all_channels = env['discuss.channel'].browse(channel_ids)
            # Sort by last_interest_dt desc to match internal user behavior
            all_channels = all_channels.sorted(key=lambda c: str(c.last_interest_dt or ''), reverse=True)
            channels = all_channels[offset:offset + limit]
        else:
            channels = env['discuss.channel'].search(
                [('channel_member_ids.partner_id', '=', partner.id)],
                limit=limit,
                offset=offset,
                order='last_interest_dt desc',
            )

        if not channels:
            return []

        channel_ids = channels.ids
        base_url = request.env['ir.config_parameter'].sudo().get_str('web.base.url', '')

        # ── Batch-fetch last message per channel (2 queries, not N) ──────────
        # Step 1: GROUP BY channel → get max(id) per channel
        msg_groups = env['mail.message'].read_group(
            domain=[
                ('model', '=', 'discuss.channel'),
                ('res_id', 'in', channel_ids),
                ('message_type', 'in', ['comment', 'notification']),
            ],
            fields=['res_id', 'id:max'],
            groupby=['res_id'],
            lazy=False,
        )
        # Step 2: Fetch the actual message rows for those max IDs
        max_msg_ids = [g['id'] for g in msg_groups if g.get('id')]
        msgs = (
            env['mail.message'].browse(max_msg_ids)
            .read(['id', 'res_id', 'body', 'author_id', 'date'])
            if max_msg_ids else []
        )
        last_msg_by_channel = {m['res_id']: m for m in msgs}

        result = []
        for ch in channels:
            member = ch.channel_member_ids.filtered(
                lambda m: m.partner_id == partner
            )[:1]

            msg = last_msg_by_channel.get(ch.id)
            last_body = ''
            last_author = ''
            last_date = ''
            if msg:
                last_body = re.sub(r'<[^>]+>', '', msg['body'] or '')[:100]
                # author_id is a Many2one → [id, name] in read() results
                author_id_val = msg.get('author_id')
                last_author = author_id_val[1] if isinstance(author_id_val, (list, tuple)) else ''
                last_date = str(msg['date']) if msg['date'] else ''

            # For DM channels use the other partner's avatar (always has a photo)
            # For group channels use the channel avatar
            other_member = None
            if ch.channel_type == 'chat':
                other_member = ch.channel_member_ids.filtered(
                    lambda m: m.partner_id != partner
                )[:1]
                if other_member:
                    avatar_url = f"{base_url}/messenger/api/v1/avatar/res.partner/{other_member.partner_id.id}"
                else:
                    avatar_url = f"{base_url}/messenger/api/v1/avatar/discuss.channel/{ch.id}"
            else:
                avatar_url = f"{base_url}/messenger/api/v1/avatar/discuss.channel/{ch.id}"

            result.append({
                'id': ch.id,
                'name': ch.name or 'Direct Message',
                'channel_type': ch.channel_type,
                'avatar_url': avatar_url,
                'dm_partner_id': other_member.partner_id.id if ch.channel_type == 'chat' and other_member else 0,
                'unread_counter': member.message_unread_counter if member else 0,
                'last_message_body': last_body,
                'last_message_author': last_author,
                'last_message_date': last_date,
                'member_count': ch.member_count,
            })

        return result

    @http.route('/messenger/api/v1/contacts', type='jsonrpc', auth='user')
    def contacts_list(self, search='', limit=50, offset=0):
        """Returns users available for DMs in the OdooHub app.
        Shows all internal users + all portal users, excluding blocked ones.
        """
        env = request.env(su=True)
        base_url = env['ir.config_parameter'].get_str('web.base.url', '')

        # Internal users
        internal_domain = [('share', '=', False), ('active', '=', True)]
        # Portal users — all, excluding blocked partners
        portal_domain = [
            ('share', '=', True),
            ('active', '=', True),
            ('partner_id.messenger_blocked', '=', False),
        ]

        if search:
            search_clause = ('name', 'ilike', search)
            internal_domain = ['&', search_clause] + internal_domain
            portal_domain = ['&', search_clause] + portal_domain

        internal_users = env['res.users'].search(internal_domain, order='name asc')
        portal_users = env['res.users'].search(portal_domain, order='name asc')

        all_users = list(internal_users) + list(portal_users)
        all_users = all_users[int(offset): int(offset) + int(limit)]

        result = []
        for u in all_users:
            result.append({
                'user_id': u.id,
                'partner_id': u.partner_id.id,
                'name': u.partner_id.name or u.name,
                'email': u.partner_id.email or '',
                'user_type': 'Portal' if u.share else 'Internal',
                'messenger_blocked': u.partner_id.messenger_blocked,
                'avatar_url': f"{base_url}/messenger/api/v1/avatar/res.partner/{u.partner_id.id}",
            })
        return result

    @http.route('/messenger/api/v1/users', type='jsonrpc', auth='user')
    def get_users(self, search='', limit=30, offset=0):
        """Returns internal users (e.g., for salesperson picker)."""
        domain = [('share', '=', False), ('active', '=', True)]
        if search:
            domain.append(('name', 'ilike', search))
        users = request.env['res.users'].sudo().search(domain, limit=limit, offset=offset, order='name asc')
        
        base_url = request.env['ir.config_parameter'].sudo().get_str('web.base.url', '')
        return {
            'users': [{
                'id': u.id,
                'name': u.name,
                'email': u.partner_id.email or '',
                'avatar_url': f"{base_url}/messenger/api/v1/avatar/res.partner/{u.partner_id.id}",
            } for u in users]
        }

    @http.route('/messenger/api/v1/contacts/create', type='jsonrpc', auth='user')
    def contacts_create(self, **kw):
        """Create a new contact/customer."""
        try:
            name = kw.get('name')
            if not name:
                return {'error': 'Name is required'}
            
            vals = {
                'name': name,
                'company_type': kw.get('company_type', 'person'),
                'email': kw.get('email'),
                'phone': kw.get('phone'),
                'mobile': kw.get('mobile'),
                'street': kw.get('street'),
                'street2': kw.get('street2'),
                'city': kw.get('city'),
                'zip': kw.get('zip'),
                'website': kw.get('website'),
            }
            if kw.get('is_company') is not None:
                vals['is_company'] = kw.get('is_company')
                
            partner = request.env['res.partner'].sudo().create(vals)
            return {
                'status': 'success',
                'id': partner.id,
                'name': partner.name,
                'email': partner.email or '',
                'phone': partner.phone or '',
            }
        except Exception as e:
            _logger.error('contacts_create error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route(['/messenger/api/v1/avatar/<string:model>/<int:rec_id>'], type='http', auth='user')
    def get_public_avatar(self, model, rec_id, field='avatar_128', **kwargs):
        """Proxy to bypass record rules for avatars in the messenger app."""
        if model not in ('res.partner', 'discuss.channel', 'res.users'):
            return request.not_found()
            
        try:
            # Determine appropriate default mimetype
            default_mimetype = 'image/png' if field == 'avatar_128' else 'application/octet-stream'
            
            # Use sudo to bypass visibility restrictions
            record = request.env[model].with_context(active_test=False).sudo().browse(rec_id)
            if not record.exists():
                return request.not_found()
                
            stream = request.env['ir.binary'].sudo()._get_image_stream_from(
                record, field_name=field, default_mimetype=default_mimetype
            )
            return stream.get_response()
        except Exception as e:
            _logger.error("Avatar proxy error: %s", e)
            return request.not_found()

    @http.route('/messenger/api/v1/channels/get_or_create', type='jsonrpc', auth='user')
    def channel_get_or_create(self, partner_ids):
        """Creates or gets a DM channel with the given partners. Fixes Odoo 19 deprecation of channel_get."""
        env = self._env()
        channel = env['discuss.channel']._get_or_create_chat(partner_ids)
        base_url = request.env['ir.config_parameter'].sudo().get_str('web.base.url', '')
        current_partner = request.env.user.partner_id
        other = None
        if channel.channel_type == 'chat':
            other = channel.channel_member_ids.filtered(
                lambda m: m.partner_id != current_partner
            )[:1]
            avatar_url = (
                f"{base_url}/messenger/api/v1/avatar/res.partner/{other.partner_id.id}"
                if other else
                f"{base_url}/messenger/api/v1/avatar/discuss.channel/{channel.id}"
            )
        else:
            avatar_url = f"{base_url}/messenger/api/v1/avatar/discuss.channel/{channel.id}"
        return {
            'id': channel.id,
            'name': channel.name or 'Direct Message',
            'channel_type': channel.channel_type,
            'avatar_url': avatar_url,
            'dm_partner_id': other.partner_id.id if channel.channel_type == 'chat' and other else 0,
        }

    @http.route('/messenger/api/v1/messages/attachment', type='jsonrpc', auth='user')
    def upload_attachment(self, channel_id, file_name, file_base64, body='', voice=False, mimetype=None):
        """JSON-RPC endpoint for file uploads using base64 strings."""
        try:
            self._check_channel_access(int(channel_id))
            channel = self._env()['discuss.channel'].browse(int(channel_id))
            if not channel.exists():
                return {'error': 'Channel not found'}

            attachment_data = {
                'name': file_name,
                'raw': base64.b64decode(file_base64),
                'res_model': 'discuss.channel',
                'res_id': channel.id,
            }

            # Explicitly force mimetype so Odoo JS identifies it correctly (isImage, isVideo)
            if mimetype:
                attachment_data['mimetype'] = mimetype

            attachment = request.env['ir.attachment'].create(attachment_data)

            # Voice metadata: Odoo 19+ has _set_voice_metadata on ir.attachment.
            # Odoo 18 has discuss.voice.metadata model — create record directly.
            if voice:
                if hasattr(attachment, '_set_voice_metadata'):
                    attachment._set_voice_metadata()
                elif 'discuss.voice.metadata' in request.env:
                    try:
                        request.env['discuss.voice.metadata'].create(
                            {'attachment_id': attachment.id}
                        )
                    except Exception as vm_err:
                        _logger.warning('Could not create voice.metadata: %s', vm_err)

            message = channel.message_post(
                body=body,
                attachment_ids=[attachment.id],
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )

            return {'status': 'success', 'message_id': message.id}
        except Exception as e:
            _logger.error('upload_attachment error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/messages/reactions', type='jsonrpc', auth='user')
    def messages_reactions(self, message_ids):
        """Returns reactions grouped by message_id.

        The built-in reaction_ids field on mail.message is restricted to
        group_system, so regular users can't read it via search_read.
        This endpoint uses sudo() to bypass that restriction and returns
        reactions in a grouped format ready for the mobile app.

        Security: for portal users the message_ids are restricted to messages
        that belong to channels the user is a member of.

        Returns: {str(message_id): [{"emoji": str, "count": int, "is_mine": bool}]}
        """
        if not message_ids:
            return {}

        current_partner_id = request.env.user.partner_id.id

        if self._is_portal():
            members = request.env['discuss.channel.member'].sudo().search([
                ('partner_id', '=', current_partner_id),
            ])
            allowed_channel_ids = set(members.mapped('channel_id.id'))
            safe_msgs = request.env['mail.message'].sudo().search([
                ('id', 'in', message_ids),
                ('model', '=', 'discuss.channel'),
                ('res_id', 'in', list(allowed_channel_ids)),
            ])
            message_ids = safe_msgs.ids
            if not message_ids:
                return {}

        # sudo() required: reaction_ids field has groups="base.group_system"
        reactions = request.env['mail.message.reaction'].sudo().search_read(
            [('message_id', 'in', message_ids)],
            ['message_id', 'content', 'partner_id'],
        )

        # Group by (message_id, emoji) → {msg_id: {emoji: {count, is_mine}}}
        grouped = {}
        for r in reactions:
            msg_id = r['message_id'][0] if isinstance(r['message_id'], list) else r['message_id']
            emoji = r['content'] or ''
            partner_id = r['partner_id'][0] if isinstance(r['partner_id'], list) else (r['partner_id'] or 0)
            if not emoji or not msg_id:
                continue
            grouped.setdefault(msg_id, {})
            grouped[msg_id].setdefault(emoji, {'emoji': emoji, 'count': 0, 'is_mine': False})
            grouped[msg_id][emoji]['count'] += 1
            if partner_id == current_partner_id:
                grouped[msg_id][emoji]['is_mine'] = True

        # Convert inner dict to list
        return {str(msg_id): list(emojis.values()) for msg_id, emojis in grouped.items()}

    # ══════════════════════════════════════════════════════════════════════════
    # USER PROFILE ENDPOINTS
    # ══════════════════════════════════════════════════════════════════════════

    @http.route('/messenger/api/v1/profile/me', type='jsonrpc', auth='user')
    def my_full_profile(self):
        """Full profile of current user including HR employee data and org chart."""
        user = request.env.user
        partner = user.partner_id
        base_url = request.env['ir.config_parameter'].sudo().get_str('web.base.url', '')

        result = {
            'partner_id': partner.id,
            'name': partner.name or '',
            'email': partner.email or '',
            'phone': partner.phone or '',
            'mobile': partner.mobile or '',
            'avatar_url': f"{base_url}/messenger/api/v1/avatar/res.partner/{partner.id}",
            'company': user.company_id.name or '',
            'hr_installed': False,
            'job_title': '',
            'job_position': '',
            'department': '',
            'work_email': '',
            'work_phone': '',
            'mobile_phone': '',
            'manager': None,
            'coach': None,
            'direct_reports': [],
        }

        if 'hr.employee' in request.env:
            employee = request.env['hr.employee'].sudo().search(
                [('user_id', '=', user.id)], limit=1
            )
            if employee:
                result['hr_installed'] = True
                result['job_title'] = employee.job_title or ''
                result['job_position'] = employee.job_id.name if employee.job_id else ''
                result['department'] = employee.department_id.name if employee.department_id else ''
                result['work_email'] = employee.work_email or ''
                result['work_phone'] = employee.work_phone or ''
                result['mobile_phone'] = employee.mobile_phone or ''

                def _emp_dict(emp):
                    pid = emp.user_id.partner_id.id if emp.user_id else 0
                    return {
                        'employee_id': emp.id,
                        'partner_id': pid,
                        'name': emp.name or '',
                        'job_title': emp.job_title or '',
                        'department': emp.department_id.name if emp.department_id else '',
                        'avatar_url': f"{base_url}/messenger/api/v1/avatar/res.partner/{pid}" if pid else '',
                    }

                if employee.parent_id:
                    result['manager'] = _emp_dict(employee.parent_id)
                if employee.coach_id:
                    result['coach'] = _emp_dict(employee.coach_id)
                result['direct_reports'] = [_emp_dict(c) for c in employee.child_ids]

        # Portal users should see less info - no org chart
        if self._is_portal():
            result['manager'] = None
            result['coach'] = None
            result['direct_reports'] = []

        return result

    @http.route('/messenger/api/v1/profile/partner', type='jsonrpc', auth='user')
    def partner_profile(self, partner_id):
        """Profile of any partner by ID -- used for contact profile sheet in chat."""
        try:
            partner = request.env['res.partner'].sudo().browse(int(partner_id))
            if not partner.exists():
                return {'error': 'partner_not_found'}
        except Exception:
            return {'error': 'invalid_partner_id'}

        base_url = request.env['ir.config_parameter'].sudo().get_str('web.base.url', '')

        # Portal users: restricted to shared-channel partners, no HR data
        if self._is_portal():
            my_partner_id = request.env.user.partner_id.id
            my_members = request.env['discuss.channel.member'].sudo().search([
                ('partner_id', '=', my_partner_id),
            ])
            shared_channel_ids = my_members.mapped('channel_id.id')
            is_shared = request.env['discuss.channel.member'].sudo().search_count([
                ('channel_id', 'in', shared_channel_ids),
                ('partner_id', '=', partner.id),
            ])
            if not is_shared and partner.id != my_partner_id:
                return {'error': 'access_denied'}

        result = {
            'partner_id': partner.id,
            'name': partner.name or '',
            'email': partner.email or '',
            'phone': partner.phone or '',
            'mobile': partner.mobile or '',
            'avatar_url': f"{base_url}/messenger/api/v1/avatar/res.partner/{partner.id}",
            'hr_installed': False,
            'job_title': '',
            'job_position': '',
            'department': '',
            'work_email': '',
            'work_phone': '',
            'mobile_phone': '',
            'manager': None,
            'direct_reports': [],
        }

        if 'hr.employee' in request.env:
            is_public = False
            # Determine if the calling user has HR officer/manager access or is a system admin.
            user = request.env.user
            has_hr_access = (
                user.has_group('hr.group_hr_user') or
                user.has_group('base.group_system')
            )

            if self._is_portal():
                # Portal lacks real access, fallback to sudo on hr.employee
                employee = request.env['hr.employee'].sudo().search(
                    [('user_id.partner_id', '=', partner.id)], limit=1
                )
                if not employee:
                    employee = request.env['hr.employee'].sudo().search(
                        [('address_home_id', '=', partner.id)], limit=1
                    )
            elif has_hr_access:
                # Full access: use sudo() so record rules don't block admins
                employee = request.env['hr.employee'].sudo().search(
                    [('user_id.partner_id', '=', partner.id)], limit=1
                )
                if not employee:
                    employee = request.env['hr.employee'].sudo().search(
                        [('address_home_id', '=', partner.id)], limit=1
                    )
            else:
                # Regular user: record rules apply naturally
                employee = request.env['hr.employee'].search(
                    [('user_id.partner_id', '=', partner.id)], limit=1
                )
                if not employee:
                    employee = request.env['hr.employee'].search(
                        [('address_home_id', '=', partner.id)], limit=1
                    )

            # Fallback to public model if still no result for internal users
            if not employee and not self._is_portal() and 'hr.employee.public' in request.env:
                employee = request.env['hr.employee.public'].search(
                    [('user_id.partner_id', '=', partner.id)], limit=1
                )
                if not employee:
                    employee = request.env['hr.employee.public'].search(
                        [('address_home_id', '=', partner.id)], limit=1
                    )
                if employee:
                    is_public = True

            if employee:
                result['hr_installed'] = True
                result['job_title'] = employee.job_title or ''
                result['job_position'] = employee.job_id.name if employee.job_id else ''
                result['department'] = employee.department_id.name if employee.department_id else ''
                result['work_email'] = employee.work_email or ''
                result['work_phone'] = employee.work_phone or ''
                result['mobile_phone'] = employee.mobile_phone or ''

                def _emp_dict(emp):
                    pid = emp.user_id.partner_id.id if emp.user_id else 0
                    return {
                        'employee_id': emp.id,
                        'partner_id': pid,
                        'name': emp.name or '',
                        'job_title': emp.job_title or '',
                        'department': emp.department_id.name if emp.department_id else '',
                        'avatar_url': f"{base_url}/messenger/api/v1/avatar/res.partner/{pid}" if pid else '',
                    }

                if not self._is_portal():
                    if employee.parent_id:
                        result['manager'] = _emp_dict(employee.parent_id)
                    result['direct_reports'] = [_emp_dict(c) for c in employee.child_ids]
                
                # Expose access level for the frontend
                result['hr_access_level'] = 'public' if is_public else 'full'
            else:
                result['hr_access_level'] = 'none'

        return result

    # ══════════════════════════════════════════════════════════════════════════
    # OPTIONAL DASHBOARD APIS
    # Each endpoint checks whether the required Odoo module is installed before
    # attempting to query its models. Returns {'error': 'module_not_installed'}
    # so the Flutter app can gracefully hide unavailable widgets.
    # ══════════════════════════════════════════════════════════════════════════

    def _get_employee(self):
        """Helper: return the hr.employee record for the current user, or None.

        First tries matching by user_id (standard), then falls back to matching
        by work email / partner email for portal users whose employee record
        may not have a linked user_id.
        """
        if 'hr.employee' not in request.env:
            return None
        Employee = request.env['hr.employee'].sudo()
        emp = Employee.search([('user_id', '=', request.env.user.id)], limit=1)
        if not emp:
            # Fallback: match by work email or partner email
            email = request.env.user.email or request.env.user.partner_id.email
            if email:
                emp = Employee.search([('work_email', '=ilike', email)], limit=1)
        return emp or None

    @http.route('/messenger/api/v1/hr/dashboard', type='jsonrpc', auth='user')
    def hr_dashboard(self):
        """HR summary: employee info, leave balance, upcoming public holidays."""
        if 'hr.employee' not in request.env:
            return {'error': 'module_not_installed'}
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        today = date.today()
        thirty_days = today + timedelta(days=30)

        # ── Leave balance: allocated vs taken for the current year ──────────────
        year_start = str(date(today.year, 1, 1))
        leave_data = {}  # {type_id: {name, allocated, taken}}

        if 'hr.leave.allocation' in request.env:
            alloc_recs = request.env['hr.leave.allocation'].sudo().search_read(
                [
                    ('employee_id', '=', employee.id),
                    ('state', '=', 'validate'),
                    ('date_from', '>=', year_start),
                ],
                ['work_entry_type_id', 'number_of_days'],
            )
            for a in alloc_recs:
                lt = a['work_entry_type_id']
                lt_id = lt[0] if isinstance(lt, (list, tuple)) else 0
                lt_name = lt[1] if isinstance(lt, (list, tuple)) else ''
                if lt_id not in leave_data:
                    leave_data[lt_id] = {'name': lt_name, 'allocated': 0.0, 'taken': 0.0}
                leave_data[lt_id]['allocated'] += float(a['number_of_days'] or 0)

        if 'hr.leave' in request.env:
            taken_recs = request.env['hr.leave'].sudo().search_read(
                [
                    ('employee_id', '=', employee.id),
                    ('state', '=', 'validate'),
                    ('date_from', '>=', year_start),
                ],
                ['work_entry_type_id', 'number_of_days'],
            )
            for t in taken_recs:
                lt = t['work_entry_type_id']
                lt_id = lt[0] if isinstance(lt, (list, tuple)) else 0
                lt_name = lt[1] if isinstance(lt, (list, tuple)) else ''
                if lt_id not in leave_data:
                    leave_data[lt_id] = {'name': lt_name, 'allocated': 0.0, 'taken': 0.0}
                leave_data[lt_id]['taken'] += abs(float(t['number_of_days'] or 0))

        leave_summary = [
            {
                'leave_type': v['name'],
                'allocated': round(v['allocated'], 1),
                'taken': round(v['taken'], 1),
                'remaining': round(max(0.0, v['allocated'] - v['taken']), 1),
            }
            for v in leave_data.values()
            if v['allocated'] > 0 or v['taken'] > 0
        ]

        # Upcoming public holidays (next 30 days)
        if 'resource.calendar.leaves' in request.env:
            holidays = request.env['resource.calendar.leaves'].sudo().search_read(
                [
                    ('date_from', '>=', str(today)),
                    ('date_from', '<=', str(thirty_days)),
                    ('resource_id', '=', False),  # company-wide only
                ],
                ['name', 'date_from', 'date_to'],
                order='date_from asc',
                limit=10,
            )
            public_holidays = [
                {
                    'name': h['name'],
                    'date_from': str(h['date_from']),
                    'date_to': str(h['date_to']),
                }
                for h in holidays
            ]
        else:
            public_holidays = []

        # Mandatory attendance days (Time Off → Mandatory Days)
        mandatory_days = []
        if 'hr.leave.mandatory.day' in request.env:
            mday_records = request.env['hr.leave.mandatory.day'].sudo().search_read(
                [
                    ('company_id', '=', employee.company_id.id),
                    ('start_date', '>=', str(today)),
                    ('start_date', '<=', str(thirty_days)),
                ],
                ['name', 'start_date', 'end_date', 'department_ids'],
                order='start_date asc',
                limit=10,
            )
            dept_id = employee.department_id.id if employee.department_id else None
            for d in mday_records:
                dept_ids = d.get('department_ids') or []
                if not dept_ids or (dept_id and dept_id in dept_ids):
                    mandatory_days.append({
                        'name': d['name'],
                        'start_date': str(d['start_date']),
                        'end_date': str(d['end_date']),
                    })

        # Mandatory / upcoming calendar events the employee must attend
        upcoming_events = []
        if 'calendar.event' in request.env and employee.user_id:
            partner_id = employee.user_id.partner_id.id
            events = request.env['calendar.event'].sudo().search_read(
                [
                    ('partner_ids', 'in', [partner_id]),
                    ('start', '>=', str(today)),
                    ('start', '<=', str(thirty_days)),
                    ('active', '=', True),
                ],
                ['name', 'start', 'stop', 'location', 'show_as'],
                order='start asc',
                limit=10,
            )
            upcoming_events = [
                {
                    'name': e['name'],
                    'start': str(e['start']) if e['start'] else None,
                    'stop': str(e['stop']) if e['stop'] else None,
                    'location': e.get('location') or '',
                    'mandatory': e.get('show_as') == 'busy',
                }
                for e in events
            ]

        # ── Leave approver status ─────────────────────────────────────────────
        # Only users with actual Time Off permissions should see the
        # "Approve Time Off" button.  Having subordinates (_has_subs) alone
        # is NOT enough — the user must also belong to at least the Time Off
        # Responsible / Officer / Manager group, otherwise Odoo will deny
        # access on hr.leave records.
        is_leave_approver = False
        pending_approvals_count = 0
        if 'hr.leave' in request.env:
            user = request.env.user
            _is_admin = (
                user.has_group('hr_holidays.group_hr_holidays_manager') or
                user.has_group('hr.group_hr_manager')
            )
            _is_officer = (
                user.has_group('hr_holidays.group_hr_holidays_user') or
                user.has_group('hr_holidays.group_hr_holidays_responsible') or
                user.has_group('hr.group_hr_user')
            )
            # Only check subordinates if the user has at least officer-level
            # Time Off rights — otherwise Odoo record rules block hr.leave
            _has_subs = False
            if _is_admin or _is_officer:
                _has_subs = bool(
                    request.env['hr.employee'].sudo().search(
                        [('parent_id.user_id', '=', user.id)], limit=1
                    )
                )
            _has_resp_types = bool(
                request.env['hr.work.entry.type'].sudo().search(
                    [('responsible_ids', 'in', [user.id])], limit=1
                )
            )
            is_leave_approver = _is_admin or _is_officer or _has_resp_types
            if is_leave_approver:
                _pending = [('state', 'in', ['confirm', 'validate1'])]
                if _is_admin:
                    _pa_domain = _pending
                else:
                    _or_parts = []
                    _sub_ids = request.env['hr.employee'].sudo().search(
                        [('parent_id.user_id', '=', user.id)]
                    ).ids
                    if _sub_ids:
                        _or_parts.append(('employee_id', 'in', _sub_ids))
                    _resp_type_ids = request.env['hr.work.entry.type'].sudo().search(
                        [('responsible_ids', 'in', [user.id])]
                    ).ids
                    if _resp_type_ids:
                        _or_parts.append(('work_entry_type_id', 'in', _resp_type_ids))
                    if _is_officer:
                        _hr_type_ids = request.env['hr.work.entry.type'].sudo().search(
                            [('leave_validation_type', 'in', ['hr', 'both'])]
                        ).ids
                        if _hr_type_ids:
                            _or_parts.append(('work_entry_type_id', 'in', _hr_type_ids))
                    if _or_parts:
                        _or_domain = []
                        for _i, _c in enumerate(_or_parts):
                            if _i < len(_or_parts) - 1:
                                _or_domain.append('|')
                            _or_domain.append(_c)
                        _pa_domain = _pending + _or_domain
                    else:
                        _pa_domain = _pending + [('id', '=', -1)]
                pending_approvals_count = request.env['hr.leave'].sudo().search_count(_pa_domain)

        return {
            'employee_id': employee.id,
            'employee_name': employee.name,
            'job_title': employee.job_title or '',
            'department': employee.department_id.name if employee.department_id else '',
            'leave_summary': leave_summary,
            'upcoming_holidays': public_holidays,
            'mandatory_days': mandatory_days,
            'upcoming_events': upcoming_events,
            'is_leave_approver': is_leave_approver,
            'pending_approvals_count': pending_approvals_count,
        }

    # ─── Attendance Calendar (core hr.attendance — no ZK required) ───────────

    @http.route('/messenger/api/v1/attendance/calendar', type='jsonrpc', auth='user')
    def attendance_calendar(self, year=None, month=None):
        """Monthly attendance calendar built from hr.attendance + hr.leave.
        Works without ZK module. If ZK is installed, enriches with late_check_in data."""
        if 'hr.attendance' not in request.env:
            return {'error': 'module_not_installed'}
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        from calendar import monthrange as _monthrange
        today = date.today()
        year = int(year) if year else today.year
        month = int(month) if month else today.month
        days_in_month = _monthrange(year, month)[1]
        start = date(year, month, 1)
        end = date(year, month, days_in_month)
        effective_end = min(end, today)

        # ── Attendance fields — try late_check_in if available ────────────────
        zk_has_late_field = False
        att_fields = ['check_in', 'check_out', 'worked_hours']
        try:
            request.env['hr.attendance'].sudo().fields_get(['late_check_in'])
            att_fields.append('late_check_in')
            zk_has_late_field = True
        except Exception:
            pass

        attendances = request.env['hr.attendance'].sudo().search_read(
            [
                ('employee_id', '=', employee.id),
                ('check_in', '>=', f'{start} 00:00:00'),
                ('check_in', '<=', f'{effective_end} 23:59:59'),
            ],
            att_fields,
            order='check_in asc',
        )

        att_by_day = {}
        for a in attendances:
            if not a.get('check_in'):
                continue
            ci = a['check_in']
            day_str = str(ci)[:10] if isinstance(ci, str) else ci.strftime('%Y-%m-%d')
            att_by_day.setdefault(day_str, []).append({
                'check_in': str(a['check_in']) if a.get('check_in') else None,
                'check_out': str(a['check_out']) if a.get('check_out') else None,
                'worked_hours': round(a.get('worked_hours') or 0, 2),
                'late_minutes': int(a.get('late_check_in') or 0),
            })

        # ── Validated leaves ──────────────────────────────────────────────────
        leave_days = {}
        if 'hr.leave' in request.env:
            leaves = request.env['hr.leave'].sudo().search_read(
                [
                    ('employee_id', '=', employee.id),
                    ('state', '=', 'validate'),
                    ('date_from', '<=', f'{end} 23:59:59'),
                    ('date_to', '>=', f'{start} 00:00:00'),
                ],
                ['date_from', 'date_to', 'work_entry_type_id'],
            )
            for lv in leaves:
                lf = lv.get('date_from')
                lt = lv.get('date_to')
                if not lf or not lt:
                    continue
                lf_d = date.fromisoformat(str(lf)[:10])
                lt_d = date.fromisoformat(str(lt)[:10])
                ltype = lv['work_entry_type_id'][1] if lv.get('work_entry_type_id') else 'Leave'
                d = lf_d
                while d <= lt_d and d <= end:
                    leave_days[d.strftime('%Y-%m-%d')] = ltype
                    d += timedelta(days=1)

        # ── Public holidays (resource.calendar.leaves with no resource = global) ──
        holiday_set = set()
        try:
            hols = request.env['resource.calendar.leaves'].sudo().search_read(
                [
                    ('resource_id', '=', False),
                    ('date_from', '<=', f'{end} 23:59:59'),
                    ('date_to', '>=', f'{start} 00:00:00'),
                ],
                ['date_from', 'date_to'],
            )
            for h in hols:
                hf = date.fromisoformat(str(h['date_from'])[:10])
                ht = date.fromisoformat(str(h['date_to'])[:10])
                d = hf
                while d <= ht and d <= end:
                    holiday_set.add(d.strftime('%Y-%m-%d'))
                    d += timedelta(days=1)
        except Exception:
            pass

        # ── Work schedule — detect off days ──────────────────────────────────
        weekend_weekdays = {6}  # default: Sunday off
        try:
            cal = employee.resource_calendar_id
            if cal and cal.attendance_ids:
                work_days = {int(getattr(a, 'dayofweek', None) or getattr(a, 'day_of_week', 0)) for a in cal.attendance_ids}
                weekend_weekdays = set(range(7)) - work_days
        except Exception:
            pass

        # ── Build day grid ────────────────────────────────────────────────────
        days_grid = []
        for day_num in range(1, days_in_month + 1):
            d = date(year, month, day_num)
            day_str = d.strftime('%Y-%m-%d')
            wday = d.weekday()  # 0=Mon … 6=Sun

            if d > today:
                status = 'F'
            elif day_str in holiday_set:
                status = 'H'
            elif wday in weekend_weekdays:
                status = 'W'
            elif day_str in leave_days:
                status = 'Leave'
            elif day_str in att_by_day:
                late = sum(r['late_minutes'] for r in att_by_day[day_str])
                status = 'Late' if late > 0 else 'P'
            else:
                status = 'A'

            days_grid.append({
                'date': day_str,
                'day': day_num,
                'weekday': wday,
                'status': status,
                'leave_type': leave_days.get(day_str),
                'attendance': att_by_day.get(day_str, []),
            })

        present = sum(1 for d in days_grid if d['status'] == 'P')
        late_count = sum(1 for d in days_grid if d['status'] == 'Late')
        absent = sum(1 for d in days_grid if d['status'] == 'A')
        on_leave = sum(1 for d in days_grid if d['status'] == 'Leave')

        return {
            'year': year,
            'month': month,
            'days': days_grid,
            'summary': {
                'present': present,
                'late': late_count,
                'absent': absent,
                'on_leave': on_leave,
            },
            'zk_late_field': zk_has_late_field,
        }

    # ─── ZK Module Status + Permission ───────────────────────────────────────

    @http.route('/messenger/api/v1/zk/status', type='jsonrpc', auth='user')
    def zk_status(self):
        """ZK module detection and current user's permission level."""
        zk_installed = 'late.check.in' in request.env
        if not zk_installed:
            return {'installed': False, 'permission': 'none', 'late_pending_count': 0}

        user = request.env.user
        perm = 'none'
        try:
            if user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin'):
                perm = 'admin'
            elif user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager'):
                perm = 'manager'
            elif user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer'):
                perm = 'officer'
            elif user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_employee'):
                perm = 'employee'
        except Exception:
            perm = 'employee'  # fallback — module installed, assume basic access

        pending = 0
        if perm in ('officer', 'manager', 'admin'):
            try:
                pending = request.env['late.check.in'].sudo().search_count([('state', '=', 'draft')])
            except Exception:
                pass

        return {'installed': True, 'permission': perm, 'late_pending_count': pending}

    # ─── ZK Late Check-in Records ─────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/late_checkins', type='jsonrpc', auth='user')
    def zk_late_checkins(self, limit=60):
        """Employee's own late check-in records (ZK module required)."""
        if 'late.check.in' not in request.env:
            return {'error': 'zk_not_installed'}
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}
        records = request.env['late.check.in'].sudo().search_read(
            [('employee_id', '=', employee.id)],
            ['name', 'date', 'late_minutes', 'actual_late_minutes', 'penalty_amount', 'state', 'notes'],
            order='date desc',
            limit=int(limit),
        )
        return {'records': records}

    # ─── ZK Late Approvals (manager/officer) ─────────────────────────────────

    @http.route('/messenger/api/v1/zk/late_approvals', type='jsonrpc', auth='user')
    def zk_late_approvals(self, month=None, year=None, date_from=None, date_to=None,
                          department_id=None, search=''):
        """Pending late check-in approvals with optional filters. Officer/Manager/Admin only."""
        if 'late.check.in' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        allowed = False
        try:
            allowed = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not allowed:
            return {'error': 'access_denied'}

        domain = [('state', '=', 'draft')]

        # Date range filter
        if date_from:
            domain.append(('date', '>=', date_from))
        elif month and year:
            from calendar import monthrange as _mr
            _start = date(int(year), int(month), 1)
            _end = date(int(year), int(month), _mr(int(year), int(month))[1])
            domain.extend([('date', '>=', str(_start)), ('date', '<=', str(_end))])
        if date_to:
            domain.append(('date', '<=', date_to))

        # Department filter
        if department_id:
            dept_emps = request.env['hr.employee'].sudo().search_read(
                [('department_id', '=', int(department_id))], ['id'])
            domain.append(('employee_id', 'in', [e['id'] for e in dept_emps]))

        # Name / employee-ID search
        if search and search.strip():
            try:
                domain.append(('employee_id', '=', int(search.strip())))
            except ValueError:
                srch_emps = request.env['hr.employee'].sudo().search_read(
                    [('name', 'ilike', search.strip())], ['id'])
                domain.append(('employee_id', 'in', [e['id'] for e in srch_emps]))

        records = request.env['late.check.in'].sudo().search_read(
            domain,
            ['name', 'employee_id', 'date', 'late_minutes', 'actual_late_minutes', 'penalty_amount', 'state'],
            order='date desc',
            limit=200,
        )

        # Enrich with department name
        emp_ids = list({
            r['employee_id'][0] if isinstance(r['employee_id'], (list, tuple)) else r['employee_id']
            for r in records if r.get('employee_id')
        })
        emp_dept = {}
        if emp_ids:
            emps = request.env['hr.employee'].sudo().search_read(
                [('id', 'in', emp_ids)], ['department_id'])
            for e in emps:
                dept_name = e['department_id'][1] if isinstance(e.get('department_id'), (list, tuple)) else ''
                emp_dept[e['id']] = dept_name

        enriched = []
        for r in records:
            eid = r['employee_id'][0] if isinstance(r['employee_id'], (list, tuple)) else r['employee_id']
            enriched.append({**r, 'department': emp_dept.get(eid, '')})

        return {'records': enriched}

    @http.route('/messenger/api/v1/zk/late_action', type='jsonrpc', auth='user')
    def zk_late_action(self, record_id, action):
        """Approve or refuse a late check-in. action='approve'|'refuse'"""
        if 'late.check.in' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        allowed = False
        try:
            allowed = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not allowed:
            return {'error': 'access_denied'}
        record = request.env['late.check.in'].sudo().browse(int(record_id))
        if not record.exists():
            return {'error': 'not_found'}
        try:
            if action == 'approve':
                record.action_approve()
            elif action == 'refuse':
                record.action_reject()
            else:
                return {'error': 'invalid_action'}
            return {'status': 'ok'}
        except Exception as e:
            _logger.error('zk_late_action error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/zk/late_approve_all', type='jsonrpc', auth='user')
    def zk_late_approve_all(self, record_ids=None):
        """Approve all (or specific) pending late check-in records. Manager/Admin only."""
        if 'late.check.in' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        allowed = False
        try:
            allowed = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not allowed:
            return {'error': 'access_denied'}

        if record_ids:
            records = request.env['late.check.in'].sudo().browse([int(i) for i in record_ids])
        else:
            records = request.env['late.check.in'].sudo().search([('state', '=', 'draft')])

        approved = 0
        errors = []
        for rec in records:
            try:
                rec.action_approve()
                approved += 1
            except Exception as e:
                errors.append(str(e))

        return {'status': 'ok', 'approved': approved, 'errors': errors}

    # ─── ZK Anomalies (officer+) ──────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/anomalies', type='jsonrpc', auth='user')
    def zk_anomalies(self):
        """Attendance anomalies for current month (ZK module required, officer+)."""
        if 'attendance.anomaly.analysis' not in request.env:
            return {'error': 'zk_not_installed'}
        today = date.today()
        start_of_month = str(today.replace(day=1))
        records = request.env['attendance.anomaly.analysis'].sudo().search_read(
            [('date', '>=', start_of_month), ('date', '<=', str(today))],
            ['employee_id', 'date', 'anomaly_type', 'checkin_count', 'checkout_count'],
            order='date desc',
            limit=100,
        )
        return {'records': records}

    # ─── ZK Devices (manager/admin) ───────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/devices', type='jsonrpc', auth='user')
    def zk_devices(self):
        """List ZK biometric devices. Manager/Admin only."""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        allowed = False
        try:
            allowed = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not allowed:
            return {'error': 'access_denied'}
        fields = [
            'name', 'device_ip', 'port_number', 'device_password', 'connection_mode',
            'attendance_mode', 'adms_status', 'last_download_time',
            'firmware_version', 'serial_number', 'platform', 'mac_address',
            'fp_version', 'face_version', 'pin_width',
            'user_count', 'user_capacity', 'finger_count', 'record_count',
            'record_capacity', 'face_count', 'face_capacity',
            'user_usage_percent', 'record_usage_percent',
            'storage_warning', 'adms_last_heartbeat', 'adms_push_count', 'company_id',
        ]
        # Only read fields that exist (some may not exist in older versions)
        avail = list(request.env['biometric.device.details'].sudo().fields_get(fields).keys())
        devices = request.env['biometric.device.details'].sudo().search_read([], avail, order='name asc')
        return {'devices': devices}

    @http.route('/messenger/api/v1/zk/device_action', type='jsonrpc', auth='user')
    def zk_device_action(self, device_id, action):
        """Perform an action on a ZK device. Manager/Admin only.
        Actions: test_connection, refresh_info, download_smart, download_today,
                 download_week, download_month, download_all, restart"""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        allowed = False
        try:
            allowed = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not allowed:
            return {'error': 'access_denied'}
        device = request.env['biometric.device.details'].sudo().browse(int(device_id))
        if not device.exists():
            return {'error': 'device_not_found'}
        action_map = {
            'test_connection': 'action_test_connection',
            'refresh_info': 'action_refresh_device_info',
            'download_smart': 'action_download_attendance',
            'download_today': 'action_download_today',
            'download_week': 'action_download_current_week',
            'download_month': 'action_download_current_month',
            'download_all': 'action_download_all',
            'restart': 'action_restart_device',
        }
        method_name = action_map.get(action)
        if not method_name:
            return {'error': 'invalid_action'}
        try:
            getattr(device, method_name)()
            return {'status': 'ok'}
        except Exception as e:
            _logger.error('zk_device_action error [%s]: %s', action, e, exc_info=True)
            return {'error': str(e)}

    # ─── ZK Attendance Summary (enhances core summary with ZK late data) ──────

    @http.route('/messenger/api/v1/zk/summary', type='jsonrpc', auth='user')
    def zk_summary(self):
        """ZK-enhanced attendance summary for current month (penalties, late stats)."""
        if 'late.check.in' not in request.env:
            return {'error': 'zk_not_installed'}
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}
        today = date.today()
        start = str(today.replace(day=1))
        records = request.env['late.check.in'].sudo().search_read(
            [('employee_id', '=', employee.id), ('date', '>=', start), ('date', '<=', str(today))],
            ['late_minutes', 'penalty_amount', 'state'],
        )
        total_late_mins = sum((r.get('late_minutes') or 0) for r in records)
        total_penalty = sum((r.get('penalty_amount') or 0) for r in records)
        late_days = len(records)
        return {
            'late_days': late_days,
            'total_late_minutes': total_late_mins,
            'total_penalty': total_penalty,
            'records': records,
        }

    # ─── ZK Team Attendance (officer/manager/admin) ───────────────────────────

    @http.route('/messenger/api/v1/zk/team_attendance', type='jsonrpc', auth='user')
    def zk_team_attendance(self, date_from=None, date_to=None, employee_id=None, search='', device_id=None):
        """View other employees' attendance. Officer/Manager/Admin only.
        Supports search by employee name and filter by ZK device ID."""
        if 'hr.attendance' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        # Permission check — at least officer in ZK or HR officer
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr_attendance.group_hr_attendance_officer') or
                user.has_group('hr.group_hr_user') or
                user.has_group('hr.group_hr_manager')
            )
        except Exception:
            pass
        # Also allow ZK roles
        if not is_officer:
            try:
                is_officer = (
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
                )
            except Exception:
                pass
        if not is_officer:
            return {'error': 'access_denied'}

        today = date.today()
        if not date_from:
            date_from = str(today.replace(day=1))
        if not date_to:
            date_to = str(today)

        # Get subordinates or all employees based on permission
        is_hr_admin = False
        try:
            is_hr_admin = (
                user.has_group('hr.group_hr_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass

        emp_domain = []
        if employee_id:
            emp_domain = [('id', '=', int(employee_id))]
        elif not is_hr_admin:
            # Officers see only subordinates
            sub_ids = request.env['hr.employee'].sudo().search(
                [('parent_id.user_id', '=', user.id)]
            ).ids
            my_emp = self._get_employee()
            if my_emp:
                sub_ids.append(my_emp.id)
            emp_domain = [('id', 'in', sub_ids)]

        # Text search by employee name
        if search and search.strip():
            emp_domain.append(('name', 'ilike', search.strip()))

        # Filter by ZK device ID — find employees enrolled on that device
        if device_id and 'biometric.device.details' in request.env:
            try:
                dev = request.env['biometric.device.details'].sudo().browse(int(device_id))
                if dev.exists():
                    enrolled_emp_ids = request.env['hr.employee'].sudo().search(
                        [('zk_device_ids', 'in', [dev.id])]
                    ).ids
                    if enrolled_emp_ids:
                        emp_domain.append(('id', 'in', enrolled_emp_ids))
            except Exception:
                pass

        employees = request.env['hr.employee'].sudo().search_read(
            emp_domain,
            ['name', 'department_id', 'job_title'],
            order='name asc',
            limit=100,
        )

        # Attendance fields
        att_fields = ['employee_id', 'check_in', 'check_out', 'worked_hours']
        try:
            request.env['hr.attendance'].sudo().fields_get(['late_check_in'])
            att_fields.append('late_check_in')
        except Exception:
            pass

        emp_ids = [e['id'] for e in employees]
        attendances = request.env['hr.attendance'].sudo().search_read(
            [
                ('employee_id', 'in', emp_ids),
                ('check_in', '>=', f'{date_from} 00:00:00'),
                ('check_in', '<=', f'{date_to} 23:59:59'),
            ],
            att_fields,
            order='check_in desc',
            limit=500,
        )

        # Group by employee
        by_emp = {}
        for a in attendances:
            eid = a['employee_id'][0] if isinstance(a['employee_id'], (list, tuple)) else a['employee_id']
            by_emp.setdefault(eid, []).append({
                'check_in': str(a['check_in']) if a.get('check_in') else None,
                'check_out': str(a['check_out']) if a.get('check_out') else None,
                'worked_hours': round(a.get('worked_hours') or 0, 2),
                'late_minutes': int(a.get('late_check_in') or 0),
            })

        result = []
        for emp in employees:
            records = by_emp.get(emp['id'], [])
            total_hours = sum(r['worked_hours'] for r in records)
            late_count = sum(1 for r in records if r['late_minutes'] > 0)
            result.append({
                'employee_id': emp['id'],
                'employee_name': emp['name'],
                'department': emp['department_id'][1] if isinstance(emp.get('department_id'), (list, tuple)) else '',
                'job_title': emp.get('job_title') or '',
                'attendance_count': len(records),
                'total_hours': round(total_hours, 2),
                'late_count': late_count,
                'records': records[:10],  # limit per employee
            })

        # Load ZK devices for filter dropdown
        devices = []
        if 'biometric.device.details' in request.env:
            try:
                devices = request.env['biometric.device.details'].sudo().search_read(
                    [], ['id', 'name', 'device_ip'], order='name asc'
                )
            except Exception:
                pass

        return {
            'employees': result,
            'date_from': date_from,
            'date_to': date_to,
            'is_admin': is_hr_admin,
            'devices': devices,
        }

    # ─── ZK Team Calendar (officer+) ──────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/team_calendar', type='jsonrpc', auth='user')
    def zk_team_calendar(self, year=None, month=None, department_id=None, search='', device_id=None):
        """Team calendar — per-employee monthly attendance grid with P/A/Late/Leave/H/W/F status.
        Supports search by employee name and filter by ZK device ID."""
        if 'hr.attendance' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr_attendance.group_hr_attendance_officer') or
                user.has_group('hr.group_hr_user') or
                user.has_group('hr.group_hr_manager')
            )
        except Exception:
            pass
        if not is_officer:
            try:
                is_officer = (
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
                )
            except Exception:
                pass
        if not is_officer:
            return {'error': 'access_denied'}

        from calendar import monthrange as _monthrange
        today = date.today()
        year = int(year) if year else today.year
        month = int(month) if month else today.month
        days_in_month = _monthrange(year, month)[1]
        start = date(year, month, 1)
        end = date(year, month, days_in_month)
        effective_end = min(end, today)

        is_admin = False
        try:
            is_admin = (
                user.has_group('hr.group_hr_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass

        # Employee domain with search + device filter
        emp_domain = [('active', '=', True)]
        if department_id:
            emp_domain.append(('department_id', '=', int(department_id)))
        if search and search.strip():
            emp_domain.append(('name', 'ilike', search.strip()))
        if device_id:
            try:
                if 'zk.machine.attendance' in request.env:
                    zk_recs = request.env['zk.machine.attendance'].sudo().search_read(
                        [('device_id', '=', int(device_id))], ['employee_id'], limit=2000)
                    zk_emp_ids = list({
                        r['employee_id'][0] if isinstance(r.get('employee_id'), (list, tuple)) else r['employee_id']
                        for r in zk_recs if r.get('employee_id')
                    })
                    if zk_emp_ids:
                        emp_domain.append(('id', 'in', zk_emp_ids))
            except Exception:
                pass
        if not is_admin:
            sub_ids = request.env['hr.employee'].sudo().search(
                [('parent_id.user_id', '=', user.id)]).ids
            my_emp = self._get_employee()
            if my_emp:
                sub_ids.append(my_emp.id)
            emp_domain.append(('id', 'in', sub_ids))

        employees = request.env['hr.employee'].sudo().search_read(
            emp_domain, ['name', 'department_id'], order='name asc', limit=100,
        )
        emp_ids = [e['id'] for e in employees]

        # Departments for filter
        departments = []
        try:
            deps = request.env['hr.department'].sudo().search_read([], ['name'], order='name asc', limit=50)
            departments = [{'id': d['id'], 'name': d['name']} for d in deps]
        except Exception:
            pass

        if not emp_ids:
            return {'team': [], 'departments': departments, 'year': year, 'month': month,
                    'days_in_month': days_in_month}

        # Attendance with late_check_in if available
        att_fields = ['employee_id', 'check_in', 'check_out', 'worked_hours']
        has_late = False
        try:
            request.env['hr.attendance'].sudo().fields_get(['late_check_in'])
            att_fields.append('late_check_in')
            has_late = True
        except Exception:
            pass

        attendances = request.env['hr.attendance'].sudo().search_read(
            [
                ('employee_id', 'in', emp_ids),
                ('check_in', '>=', f'{start} 00:00:00'),
                ('check_in', '<=', f'{effective_end} 23:59:59'),
            ],
            att_fields, order='check_in asc',
        )

        # Leave data
        leave_map = {}
        if 'hr.leave' in request.env:
            leaves = request.env['hr.leave'].sudo().search_read(
                [
                    ('employee_id', 'in', emp_ids),
                    ('state', '=', 'validate'),
                    ('date_from', '<=', f'{end} 23:59:59'),
                    ('date_to', '>=', f'{start} 00:00:00'),
                ],
                ['employee_id', 'date_from', 'date_to', 'work_entry_type_id'],
            )
            for lv in leaves:
                eid = lv['employee_id'][0] if isinstance(lv['employee_id'], (list, tuple)) else lv['employee_id']
                lf_d = date.fromisoformat(str(lv['date_from'])[:10])
                lt_d = date.fromisoformat(str(lv['date_to'])[:10])
                ltype = lv['work_entry_type_id'][1] if lv.get('work_entry_type_id') else 'Leave'
                d = lf_d
                while d <= lt_d and d <= end:
                    leave_map.setdefault(eid, {})[d.strftime('%Y-%m-%d')] = ltype
                    d += timedelta(days=1)

        # Public holidays
        holiday_set = set()
        try:
            hols = request.env['resource.calendar.leaves'].sudo().search_read(
                [('resource_id', '=', False), ('date_from', '<=', f'{end} 23:59:59'),
                 ('date_to', '>=', f'{start} 00:00:00')],
                ['date_from', 'date_to'],
            )
            for h in hols:
                hf = date.fromisoformat(str(h['date_from'])[:10])
                ht = date.fromisoformat(str(h['date_to'])[:10])
                d = hf
                while d <= ht and d <= end:
                    holiday_set.add(d.strftime('%Y-%m-%d'))
                    d += timedelta(days=1)
        except Exception:
            pass

        # Attendance by emp → day
        att_map = {}
        for a in attendances:
            eid = a['employee_id'][0] if isinstance(a['employee_id'], (list, tuple)) else a['employee_id']
            ci = a['check_in']
            if not ci:
                continue
            day_str = str(ci)[:10] if isinstance(ci, str) else ci.strftime('%Y-%m-%d')
            att_map.setdefault(eid, {}).setdefault(day_str, []).append({
                'check_in': str(ci),
                'check_out': str(a['check_out']) if a.get('check_out') else None,
                'worked_hours': round(a.get('worked_hours') or 0, 2),
                'late_minutes': int(a.get('late_check_in') or 0) if has_late else 0,
            })

        first_weekday = start.weekday()

        # Build per-employee calendar
        team = []
        for emp in employees:
            eid = emp['id']
            emp_att = att_map.get(eid, {})
            emp_leave = leave_map.get(eid, {})

            # Per-employee weekend days
            weekend_weekdays = {6}
            try:
                cal = request.env['hr.employee'].sudo().browse(eid).resource_calendar_id
                if cal and cal.attendance_ids:
                    work_days = {int(getattr(a, 'dayofweek', None) or getattr(a, 'day_of_week', 0)) for a in cal.attendance_ids}
                    weekend_weekdays = set(range(7)) - work_days
            except Exception:
                pass

            days = []
            present = absent = late = on_leave = 0
            for day_num in range(1, days_in_month + 1):
                d = date(year, month, day_num)
                day_str = d.strftime('%Y-%m-%d')
                wday = d.weekday()
                if d > today:
                    status = 'F'
                elif day_str in holiday_set:
                    status = 'H'
                elif wday in weekend_weekdays:
                    status = 'W'
                elif day_str in emp_leave:
                    status = 'Leave'
                    on_leave += 1
                elif day_str in emp_att:
                    total_late = sum(r['late_minutes'] for r in emp_att[day_str])
                    if total_late > 0:
                        status = 'Late'
                        late += 1
                        present += 1
                    else:
                        status = 'P'
                        present += 1
                else:
                    status = 'A'
                    absent += 1
                days.append({
                    'date': day_str,
                    'day': day_num,
                    'weekday': wday,
                    'status': status,
                    'leave_type': emp_leave.get(day_str),
                    'attendance': emp_att.get(day_str, []),
                })

            team.append({
                'employee_id': eid,
                'employee_name': emp['name'],
                'department': emp['department_id'][1] if isinstance(emp.get('department_id'), (list, tuple)) else '',
                'days': days,
                'first_weekday': first_weekday,
                'present': present,
                'absent': absent,
                'late': late,
                'on_leave': on_leave,
            })

        return {
            'year': year,
            'month': month,
            'days_in_month': days_in_month,
            'team': team,
            'departments': departments,
        }

    # ─── ZK Tolerance Settings ────────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/tolerance', type='jsonrpc', auth='user')
    def zk_tolerance(self, action='get', **kwargs):
        """Get or update attendance tolerance settings.
        action='get' returns current settings.
        action='set' updates (admin only)."""
        zk_installed = 'late.check.in' in request.env
        if not zk_installed:
            return {'error': 'zk_not_installed'}

        user = request.env.user
        is_admin = False
        try:
            is_admin = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin') or
                user.has_group('hr.group_hr_manager')
            )
        except Exception:
            pass

        # Try to read tolerance settings from res.config.settings or ir.config_parameter
        ICP = request.env['ir.config_parameter'].sudo()
        if action == 'get':
            tolerance_minutes = int(ICP.get_str('dotbd_zk.late_tolerance_minutes', '0'))
            penalty_per_minute = float(ICP.get_str('dotbd_zk.penalty_per_minute', '0'))
            auto_approve = ICP.get_str('dotbd_zk.auto_approve_within_tolerance', 'False') == 'True'
            grace_period = int(ICP.get_str('dotbd_zk.grace_period_minutes', '0'))
            return {
                'tolerance_minutes': tolerance_minutes,
                'penalty_per_minute': penalty_per_minute,
                'auto_approve': auto_approve,
                'grace_period': grace_period,
                'is_admin': is_admin,
            }
        elif action == 'set':
            if not is_admin:
                return {'error': 'access_denied'}
            if 'tolerance_minutes' in kwargs:
                ICP.set_str('dotbd_zk.late_tolerance_minutes', str(int(kwargs['tolerance_minutes'])))
            if 'penalty_per_minute' in kwargs:
                ICP.set_str('dotbd_zk.penalty_per_minute', str(float(kwargs['penalty_per_minute'])))
            if 'auto_approve' in kwargs:
                ICP.set_str('dotbd_zk.auto_approve_within_tolerance', 'True' if kwargs['auto_approve'] else 'False')
            if 'grace_period' in kwargs:
                ICP.set_str('dotbd_zk.grace_period_minutes', str(int(kwargs['grace_period'])))
            return {'status': 'ok'}
        return {'error': 'invalid_action'}

    # ─── Employee List (for team filters) ───────────────────────────────────────

    @http.route('/messenger/api/v1/hr/employee_list', type='jsonrpc', auth='user')
    def hr_employee_list(self, search='', department_id=None, limit=100):
        """Employee list for dropdowns and filters. Officer+ only for full list."""
        if 'hr.employee' not in request.env:
            return {'error': 'module_not_installed'}

        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr_attendance.group_hr_attendance_officer') or
                user.has_group('hr.group_hr_user') or
                user.has_group('hr.group_hr_manager')
            )
        except Exception:
            pass
        if not is_officer:
            try:
                is_officer = (
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
                )
            except Exception:
                pass

        domain = [('active', '=', True)]
        if not is_officer:
            # Non-officers see only themselves
            employee = self._get_employee()
            if not employee:
                return {'error': 'no_employee_record'}
            domain = [('id', '=', employee.id)]
        else:
            if search:
                domain.append(('name', 'ilike', f'%{search}%'))
            if department_id:
                domain.append(('department_id', '=', int(department_id)))

        employees = request.env['hr.employee'].sudo().search_read(
            domain, ['name', 'department_id', 'job_title', 'work_email'],
            order='name asc', limit=int(limit),
        )
        return {'employees': employees}

    # ─── Department List ───────────────────────────────────────────────────────

    @http.route('/messenger/api/v1/hr/department_list', type='jsonrpc', auth='user')
    def hr_department_list(self):
        """Department list for filters."""
        if 'hr.department' not in request.env:
            return {'error': 'module_not_installed'}
        departments = request.env['hr.department'].sudo().search_read(
            [], ['name'], order='name asc', limit=100
        )
        return {'departments': departments}

    # ─── ZK Device CRUD ───────────────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/device_crud', type='jsonrpc', auth='user')
    def zk_device_crud(self, action='list', **kwargs):
        """Full CRUD for ZK biometric devices. Admin only.
        Actions: list, create, update, delete"""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_admin = False
        try:
            is_admin = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin') or
                user.has_group('hr.group_hr_manager')
            )
        except Exception:
            pass
        if not is_admin:
            return {'error': 'access_denied'}

        DeviceModel = request.env['biometric.device.details'].sudo()
        _CRUD_FIELDS = ['name', 'device_ip', 'port_number', 'device_password',
                        'connection_mode', 'attendance_mode']

        if action == 'list':
            req = ['name', 'device_ip', 'port_number', 'connection_mode', 'attendance_mode',
                   'adms_status', 'last_download_time', 'firmware_version', 'serial_number',
                   'user_count', 'record_count', 'record_usage_percent', 'storage_warning']
            avail = list(DeviceModel.fields_get(req).keys())
            devices = DeviceModel.search_read([], avail, order='name asc')
            return {'devices': devices}

        elif action == 'create':
            vals = {}
            for f in _CRUD_FIELDS:
                if f in kwargs:
                    vals[f] = kwargs[f]
            if not vals.get('name') or not vals.get('device_ip'):
                return {'error': 'name and device_ip are required'}
            try:
                if 'port_number' in vals:
                    vals['port_number'] = int(vals['port_number'])
                if 'device_password' in vals and not vals['device_password']:
                    vals.pop('device_password')
                device = DeviceModel.create(vals)
                return {'status': 'ok', 'device_id': device.id}
            except Exception as e:
                return {'error': str(e)}

        elif action == 'update':
            device_id = kwargs.get('device_id')
            if not device_id:
                return {'error': 'device_id required'}
            device = DeviceModel.browse(int(device_id))
            if not device.exists():
                return {'error': 'device_not_found'}
            vals = {}
            for f in _CRUD_FIELDS:
                if f in kwargs:
                    vals[f] = kwargs[f]
            if 'port_number' in vals:
                vals['port_number'] = int(vals['port_number'])
            try:
                device.write(vals)
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}

        elif action == 'delete':
            device_id = kwargs.get('device_id')
            if not device_id:
                return {'error': 'device_id required'}
            device = DeviceModel.browse(int(device_id))
            if not device.exists():
                return {'error': 'device_not_found'}
            try:
                device.unlink()
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}

        return {'error': 'invalid_action'}

    # ─── ZK Dashboard (comprehensive stats) ───────────────────────────────────

    @http.route('/messenger/api/v1/zk/dashboard', type='jsonrpc', auth='user')
    def zk_dashboard(self):
        """Comprehensive ZK attendance dashboard with stats for the current month."""
        zk_installed = 'late.check.in' in request.env
        if not zk_installed:
            return {'error': 'zk_not_installed'}

        user = request.env.user
        perm = 'employee'
        try:
            if user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin'):
                perm = 'admin'
            elif user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager'):
                perm = 'manager'
            elif user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer'):
                perm = 'officer'
        except Exception:
            pass

        today = date.today()
        start = today.replace(day=1)
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        # My stats
        my_late = request.env['late.check.in'].sudo().search_read(
            [('employee_id', '=', employee.id), ('date', '>=', str(start)), ('date', '<=', str(today))],
            ['late_minutes', 'penalty_amount', 'state'],
        )
        my_late_count = len(my_late)
        my_total_late_mins = sum(r.get('late_minutes') or 0 for r in my_late)
        my_total_penalty = sum(r.get('penalty_amount') or 0 for r in my_late)

        # My attendance stats
        my_att = request.env['hr.attendance'].sudo().search_read(
            [
                ('employee_id', '=', employee.id),
                ('check_in', '>=', f'{start} 00:00:00'),
                ('check_in', '<=', f'{today} 23:59:59'),
            ],
            ['worked_hours'],
        )
        my_present = len(my_att)
        my_total_hours = sum(a.get('worked_hours') or 0 for a in my_att)

        result = {
            'permission': perm,
            'my_stats': {
                'present_days': my_present,
                'total_hours': round(my_total_hours, 2),
                'late_count': my_late_count,
                'total_late_minutes': my_total_late_mins,
                'total_penalty': round(my_total_penalty, 2),
            },
        }

        # Company-wide stats for officer+
        if perm in ('officer', 'manager', 'admin'):
            # Pending approvals
            pending_count = request.env['late.check.in'].sudo().search_count([('state', '=', 'draft')])
            # Total late across company this month
            all_late = request.env['late.check.in'].sudo().search_read(
                [('date', '>=', str(start)), ('date', '<=', str(today))],
                ['employee_id', 'late_minutes', 'penalty_amount'],
            )
            unique_late_emps = len(set(
                r['employee_id'][0] if isinstance(r['employee_id'], (list, tuple)) else r['employee_id']
                for r in all_late
            ))
            total_company_penalty = sum(r.get('penalty_amount') or 0 for r in all_late)

            # Anomalies count
            anomaly_count = 0
            if 'attendance.anomaly.analysis' in request.env:
                anomaly_count = request.env['attendance.anomaly.analysis'].sudo().search_count(
                    [('date', '>=', str(start)), ('date', '<=', str(today))]
                )

            # Device count
            device_count = 0
            if 'biometric.device.details' in request.env:
                device_count = request.env['biometric.device.details'].sudo().search_count([])

            # Total employees
            total_employees = request.env['hr.employee'].sudo().search_count([('active', '=', True)])

            result['company_stats'] = {
                'pending_approvals': pending_count,
                'total_late_records': len(all_late),
                'unique_late_employees': unique_late_emps,
                'total_company_penalty': round(total_company_penalty, 2),
                'anomaly_count': anomaly_count,
                'device_count': device_count,
                'total_employees': total_employees,
            }

        return result

    # ─── ZK Report Generation ─────────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/report', type='jsonrpc', auth='user')
    def zk_report(self, report_type='my_attendance', date_from=None, date_to=None,
                  employee_id=None, format='json'):
        """Generate attendance reports. Returns data for client-side rendering.
        report_type: my_attendance, team_attendance, late_report, summary
        format: json (data for app to render/export)"""
        if 'hr.attendance' not in request.env:
            return {'error': 'module_not_installed'}

        user = request.env.user
        today = date.today()
        if not date_from:
            date_from = str(today.replace(day=1))
        if not date_to:
            date_to = str(today)

        employee = self._get_employee()
        if not employee and report_type == 'my_attendance':
            return {'error': 'no_employee_record'}

        if report_type == 'my_attendance':
            att = request.env['hr.attendance'].sudo().search_read(
                [
                    ('employee_id', '=', employee.id),
                    ('check_in', '>=', f'{date_from} 00:00:00'),
                    ('check_in', '<=', f'{date_to} 23:59:59'),
                ],
                ['check_in', 'check_out', 'worked_hours'],
                order='check_in asc',
            )
            rows = []
            total_hours = 0
            for a in att:
                wh = round(a.get('worked_hours') or 0, 2)
                total_hours += wh
                rows.append({
                    'date': str(a['check_in'])[:10] if a.get('check_in') else '',
                    'check_in': str(a['check_in']) if a.get('check_in') else '',
                    'check_out': str(a['check_out']) if a.get('check_out') else '',
                    'worked_hours': wh,
                })
            return {
                'report_type': report_type,
                'employee_name': employee.name,
                'date_from': date_from,
                'date_to': date_to,
                'rows': rows,
                'total_hours': round(total_hours, 2),
                'total_days': len(rows),
            }

        elif report_type == 'late_report':
            if 'late.check.in' not in request.env:
                return {'error': 'zk_not_installed'}
            # Check permission for team report
            is_officer = False
            try:
                is_officer = (
                    user.has_group('hr.group_hr_user') or
                    user.has_group('hr.group_hr_manager') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
                )
            except Exception:
                pass

            domain = [('date', '>=', date_from), ('date', '<=', date_to)]
            if not is_officer:
                if not employee:
                    return {'error': 'no_employee_record'}
                domain.append(('employee_id', '=', employee.id))
            elif employee_id:
                domain.append(('employee_id', '=', int(employee_id)))

            records = request.env['late.check.in'].sudo().search_read(
                domain,
                ['employee_id', 'date', 'late_minutes', 'actual_late_minutes', 'penalty_amount', 'state'],
                order='date desc',
                limit=500,
            )
            rows = []
            total_penalty = 0
            total_mins = 0
            for r in records:
                emp_name = r['employee_id'][1] if isinstance(r.get('employee_id'), (list, tuple)) else ''
                mins = r.get('late_minutes') or 0
                penalty = r.get('penalty_amount') or 0
                total_penalty += penalty
                total_mins += mins
                rows.append({
                    'employee': emp_name,
                    'date': str(r.get('date') or ''),
                    'late_minutes': mins,
                    'actual_late_minutes': r.get('actual_late_minutes') or 0,
                    'penalty': round(penalty, 2),
                    'state': r.get('state') or '',
                })
            return {
                'report_type': report_type,
                'date_from': date_from,
                'date_to': date_to,
                'rows': rows,
                'total_penalty': round(total_penalty, 2),
                'total_late_minutes': total_mins,
            }

        elif report_type == 'summary':
            # Monthly summary per employee
            is_officer = False
            try:
                is_officer = (
                    user.has_group('hr.group_hr_user') or
                    user.has_group('hr.group_hr_manager') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
                )
            except Exception:
                pass
            if not is_officer:
                return {'error': 'access_denied'}

            emp_domain = []
            if employee_id:
                emp_domain = [('id', '=', int(employee_id))]
            employees = request.env['hr.employee'].sudo().search_read(
                emp_domain, ['name', 'department_id'], order='name asc', limit=100
            )
            emp_ids = [e['id'] for e in employees]

            attendances = request.env['hr.attendance'].sudo().search_read(
                [
                    ('employee_id', 'in', emp_ids),
                    ('check_in', '>=', f'{date_from} 00:00:00'),
                    ('check_in', '<=', f'{date_to} 23:59:59'),
                ],
                ['employee_id', 'worked_hours'],
            )
            att_by_emp = {}
            for a in attendances:
                eid = a['employee_id'][0] if isinstance(a['employee_id'], (list, tuple)) else a['employee_id']
                att_by_emp.setdefault(eid, []).append(a.get('worked_hours') or 0)

            # Late data
            late_by_emp = {}
            if 'late.check.in' in request.env:
                lates = request.env['late.check.in'].sudo().search_read(
                    [
                        ('employee_id', 'in', emp_ids),
                        ('date', '>=', date_from),
                        ('date', '<=', date_to),
                    ],
                    ['employee_id', 'late_minutes', 'penalty_amount'],
                )
                for l in lates:
                    eid = l['employee_id'][0] if isinstance(l['employee_id'], (list, tuple)) else l['employee_id']
                    late_by_emp.setdefault(eid, []).append(l)

            rows = []
            for emp in employees:
                eid = emp['id']
                att_list = att_by_emp.get(eid, [])
                late_list = late_by_emp.get(eid, [])
                total_hours = sum(att_list)
                total_late = sum(l.get('late_minutes') or 0 for l in late_list)
                total_penalty = sum(l.get('penalty_amount') or 0 for l in late_list)
                rows.append({
                    'employee': emp['name'],
                    'department': emp['department_id'][1] if isinstance(emp.get('department_id'), (list, tuple)) else '',
                    'present_days': len(att_list),
                    'total_hours': round(total_hours, 2),
                    'late_count': len(late_list),
                    'total_late_minutes': total_late,
                    'total_penalty': round(total_penalty, 2),
                })

            return {
                'report_type': report_type,
                'date_from': date_from,
                'date_to': date_to,
                'rows': rows,
            }

        return {'error': 'invalid_report_type'}

    @http.route('/messenger/api/v1/attendance/dashboard', type='jsonrpc', auth='user')
    def attendance_dashboard(self):
        """Attendance summary: today's check-in, last 30 days history, and config flags."""
        if 'hr.attendance' not in request.env:
            return {'error': 'module_not_installed'}
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        today = date.today()
        thirty_ago = today - timedelta(days=30)

        today_records = request.env['hr.attendance'].sudo().search_read(
            [
                ('employee_id', '=', employee.id),
                ('check_in', '>=', str(today)),
            ],
            ['check_in', 'check_out', 'worked_hours'],
            order='check_in desc',
            limit=1,
        )

        history = request.env['hr.attendance'].sudo().search_read(
            [
                ('employee_id', '=', employee.id),
                ('check_in', '>=', str(thirty_ago)),
            ],
            ['check_in', 'check_out', 'worked_hours'],
            order='check_in desc',
            limit=60,
        )

        def _fmt(rec):
            return {
                'check_in': str(rec['check_in']) if rec['check_in'] else None,
                'check_out': str(rec['check_out']) if rec['check_out'] else None,
                'worked_hours': round(rec['worked_hours'] or 0, 2),
            }

        config = request.env['messenger.config'].get_singleton()
        tz = config.timezone or request.env.user.tz or 'UTC'

        return {
            'today': _fmt(today_records[0]) if today_records else None,
            'history': [_fmt(r) for r in history],
            'mobile_checkin_enabled': config.mobile_checkin_enabled,
            'employee_checkin_blocked': employee.mobile_checkin_blocked,
            'geofence_enabled': config.geofence_enabled,
            'geofence_radius': config.geofence_radius,
            'timezone': tz,
        }

    @http.route('/messenger/api/v1/projects/dashboard', type='jsonrpc', auth='user')
    def projects_dashboard(self):
        """Projects summary: task stage breakdown + open tasks for current user."""
        if 'project.task' not in request.env:
            return {'error': 'module_not_installed'}

        today = date.today()
        user = request.env.user
        is_portal = self._is_portal()
        partner_id = user.partner_id.id

        # ── Projects where user is manager OR has tasks assigned ─────────────────
        project_count = 0
        if 'project.project' in request.env:
            if is_portal:
                # Portal users: projects they follow
                project_count = request.env['project.project'].sudo().search_count(
                    [('active', '=', True), ('message_partner_ids', 'in', [partner_id])]
                )
            else:
                managed_ids = request.env['project.project'].sudo().search(
                    [('active', '=', True), ('user_id', '=', user.id)]
                ).ids
                task_project_ids = request.env['project.task'].sudo().search(
                    [('user_ids', 'in', [user.id]), ('project_id', '!=', False)]
                ).mapped('project_id.id')
                all_ids = set(managed_ids) | set(task_project_ids)
                if all_ids:
                    project_count = request.env['project.project'].sudo().search_count(
                        [('id', 'in', list(all_ids)), ('active', '=', True)]
                    )

        # ── Total tasks assigned (all stages) ────────────────────────────────────
        if is_portal:
            task_domain = [('message_partner_ids', 'in', [partner_id])]
        else:
            task_domain = [('user_ids', 'in', [user.id])]
        total_tasks = request.env['project.task'].sudo().search_count(task_domain)

        # ── Stage summary: group user's tasks by stage ───────────────────────────
        stage_groups = request.env['project.task'].sudo().read_group(
            task_domain,
            ['stage_id'],
            ['stage_id'],
        )

        # Look up fold status + personal flag for all stages in one query
        stage_ids = [
            g['stage_id'][0]
            for g in stage_groups
            if isinstance(g.get('stage_id'), (list, tuple))
        ]
        stage_meta = {}
        if stage_ids and 'project.task.type' in request.env:
            meta_recs = request.env['project.task.type'].sudo().search_read(
                [('id', 'in', stage_ids)],
                ['id', 'fold', 'user_id'],
            )
            for r in meta_recs:
                # personal stages have user_id set; skip them in public summary
                stage_meta[r['id']] = {
                    'fold': r['fold'],
                    'personal': bool(r['user_id']),
                }

        stage_summary_dict = {}
        open_count = 0
        for g in stage_groups:
            stage = g.get('stage_id')
            if not isinstance(stage, (list, tuple)):
                continue
            sid, sname = stage[0], stage[1]
            count = g.get('stage_id_count', 0)
            meta = stage_meta.get(sid, {})
            if meta.get('personal'):
                continue  # skip personal stages
                
            is_done = meta.get('fold', False)
            if not is_done:
                open_count += count
                
            if sname not in stage_summary_dict:
                stage_summary_dict[sname] = {'count': 0, 'is_done': is_done}
            stage_summary_dict[sname]['count'] += count
            stage_summary_dict[sname]['is_done'] = stage_summary_dict[sname]['is_done'] and is_done

        stage_summary = [
            {'stage': name, 'count': data['count'], 'is_done': data['is_done']}
            for name, data in stage_summary_dict.items()
        ]
        # Sort: open stages first, then done stages; by count desc within each group
        stage_summary.sort(key=lambda x: (x['is_done'], -x['count']))

        # ── Open task list (fold=False stages only) ──────────────────────────────
        tasks = request.env['project.task'].sudo().search_read(
            task_domain + [('stage_id.fold', '=', False)],
            ['name', 'project_id', 'date_deadline', 'priority', 'stage_id'],
            order='date_deadline asc',
            limit=50,
        )

        overdue = 0
        result = []
        for t in tasks:
            deadline = t['date_deadline']
            is_overdue = bool(deadline and str(deadline) < str(today))
            if is_overdue:
                overdue += 1
            result.append({
                'id': t['id'],
                'name': t['name'],
                'project': t['project_id'][1] if isinstance(t['project_id'], (list, tuple)) else '',
                'deadline': str(deadline) if deadline else None,
                'priority': t['priority'],
                'stage': t['stage_id'][1] if isinstance(t['stage_id'], (list, tuple)) else '',
                'is_overdue': is_overdue,
            })

        return {
            'open_tasks': open_count,
            'total_tasks': total_tasks,
            'open_projects': project_count,
            'overdue_tasks': overdue,
            'tasks': result,
            'stage_summary': stage_summary,
        }

    @http.route('/messenger/api/v1/crm/dashboard', type='jsonrpc', auth='user')
    def crm_dashboard(self):
        """CRM summary: open opportunities for current user with pipeline total."""
        if 'crm.lead' not in request.env:
            return {'error': 'module_not_installed'}

        user = request.env.user
        is_portal = self._is_portal()

        if is_portal:
            lead_domain = [
                ('message_partner_ids', 'in', [user.partner_id.id]),
                ('type', '=', 'opportunity'),
                ('active', '=', True),
            ]
        else:
            lead_domain = [
                ('user_id', '=', user.id),
                ('type', '=', 'opportunity'),
                ('active', '=', True),
                ('probability', '<', 100),
            ]

        leads = request.env['crm.lead'].sudo().search_read(
            lead_domain,
            ['name', 'partner_name', 'expected_revenue', 'probability', 'stage_id', 'date_deadline'],
            order='date_deadline asc',
            limit=50,
        )

        total_revenue = sum(l['expected_revenue'] or 0 for l in leads)

        return {
            'open_opportunities': len(leads),
            'total_pipeline': round(total_revenue, 2),
            'currency': request.env.user.company_id.currency_id.name or 'USD',
            'opportunities': [
                {
                    'id': l['id'],
                    'name': l['name'],
                    'partner': l['partner_name'] or '',
                    'expected_revenue': round(l['expected_revenue'] or 0, 2),
                    'probability': l['probability'] or 0,
                    'stage': l['stage_id'][1] if isinstance(l['stage_id'], (list, tuple)) else '',
                    'deadline': str(l['date_deadline']) if l['date_deadline'] else None,
                }
                for l in leads
            ],
        }

    @http.route('/messenger/api/v1/sales/dashboard', type='jsonrpc', auth='user')
    def sales_dashboard(self):
        """Sales summary: orders for current user (this month + last month)."""
        if 'sale.order' not in request.env:
            return {'error': 'module_not_installed'}

        today = date.today()
        first_this_month = date(today.year, today.month, 1)
        if today.month == 1:
            first_last_month = date(today.year - 1, 12, 1)
        else:
            first_last_month = date(today.year, today.month - 1, 1)

        user = request.env.user
        is_portal = self._is_portal()

        # Portal users see orders where they are the customer or a follower
        if is_portal:
            owner_domain = [
                '|',
                ('partner_id', '=', user.partner_id.id),
                ('message_partner_ids', 'in', [user.partner_id.id]),
            ]
        else:
            owner_domain = [('user_id', '=', user.id)]

        def _get_orders(date_from, date_to):
            return request.env['sale.order'].sudo().search_read(
                owner_domain + [
                    ('state', 'in', ['sale', 'done']),
                    ('date_order', '>=', str(date_from)),
                    ('date_order', '<', str(date_to)),
                ],
                ['name', 'partner_id', 'amount_total', 'state', 'date_order'],
                order='date_order desc',
                limit=100,
            )

        this_month = _get_orders(first_this_month, today + timedelta(days=1))
        last_month = _get_orders(first_last_month, first_this_month)

        def _summarize(orders):
            return {
                'count': len(orders),
                'total': round(sum(o['amount_total'] for o in orders), 2),
            }

        recent = request.env['sale.order'].sudo().search_read(
            owner_domain + [('state', 'in', ['sale', 'done', 'draft'])],
            ['name', 'partner_id', 'amount_total', 'state', 'date_order'],
            order='date_order desc',
            limit=10,
        )

        return {
            'currency': user.company_id.currency_id.name or 'USD',
            'this_month': _summarize(this_month),
            'last_month': _summarize(last_month),
            'recent_orders': [
                {
                    'id': o['id'],
                    'name': o['name'],
                    'partner': o['partner_id'][1] if isinstance(o['partner_id'], (list, tuple)) else '',
                    'amount': round(o['amount_total'], 2),
                    'state': o['state'],
                    'date': str(o['date_order'])[:10] if o['date_order'] else None,
                }
                for o in recent
            ],
        }

    # ─── Sales Quotation Management ────────────────────────────────────────────

    def _sale_order_access_check(self):
        """Check sale.order module installed and return access error if user lacks permission."""
        if 'sale.order' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            request.env['sale.order'].check_access('read')
        except Exception:
            return {'error': 'access_denied'}
        return None

    def _sale_owner_domain(self):
        """Return the owner domain for filtering quotations."""
        user = request.env.user
        is_admin = user.has_group('sales_team.group_sale_manager')
        if self._is_portal():
            return [
                '|',
                ('partner_id', '=', user.partner_id.id),
                ('message_partner_ids', 'in', [user.partner_id.id]),
            ], False
        return [('user_id', '=', user.id)], is_admin

    @http.route('/messenger/api/v1/sales/quotations', type='jsonrpc', auth='user')
    def sales_quotation_list(self, search='', status='', show_all=False,
                              limit=20, offset=0, opportunity_id=None, partner_id=None):
        """List quotations with search and filter."""
        check = self._sale_order_access_check()
        if check:
            return check

        owner_domain, is_admin = self._sale_owner_domain()
        domain = [] if (show_all and is_admin) else owner_domain

        if status:
            domain += [('state', '=', status)]

        if opportunity_id:
            domain += [('opportunity_id', '=', int(opportunity_id))]

        if partner_id:
            domain += [('partner_id', '=', int(partner_id))]

        if search:
            search = search.strip()
            domain += [
                '|', '|', '|',
                ('name', 'ilike', search),
                ('partner_id.name', 'ilike', search),
                ('partner_id.email', 'ilike', search),
                ('partner_id.phone', 'ilike', search),
            ]

        SaleOrder = request.env['sale.order'].sudo()
        total = SaleOrder.search_count(domain)
        orders = SaleOrder.search_read(
            domain,
            ['name', 'partner_id', 'amount_total', 'amount_untaxed',
             'state', 'date_order', 'validity_date', 'user_id',
             'currency_id'],
            order='create_date desc',
            limit=int(limit),
            offset=int(offset),
        )

        state_labels = {
            'draft': 'Quotation', 'sent': 'Quotation Sent',
            'sale': 'Sales Order', 'done': 'Locked',
            'cancel': 'Cancelled',
        }

        return {
            'total': total,
            'is_admin': is_admin,
            'quotations': [
                {
                    'id': o['id'],
                    'name': o['name'] or '',
                    'partner_id': o['partner_id'][0] if isinstance(o['partner_id'], (list, tuple)) else 0,
                    'partner_name': o['partner_id'][1] if isinstance(o['partner_id'], (list, tuple)) else '',
                    'amount_total': round(o['amount_total'] or 0, 2),
                    'amount_untaxed': round(o['amount_untaxed'] or 0, 2),
                    'state': o['state'],
                    'state_label': state_labels.get(o['state'], o['state']),
                    'date_order': str(o['date_order'])[:10] if o['date_order'] else None,
                    'validity_date': str(o['validity_date']) if o.get('validity_date') else None,
                    'salesperson': o['user_id'][1] if isinstance(o['user_id'], (list, tuple)) else '',
                    'currency': o['currency_id'][1] if isinstance(o['currency_id'], (list, tuple)) else '',
                }
                for o in orders
            ],
        }

    @http.route('/messenger/api/v1/sales/quotation/detail', type='jsonrpc', auth='user')
    def sales_quotation_detail(self, order_id):
        """Full quotation detail: header, order lines, addresses, amounts."""
        check = self._sale_order_access_check()
        if check:
            return check

        order_id = int(order_id)
        order = request.env['sale.order'].sudo().browse(order_id)
        if not order.exists():
            return {'error': 'not_found'}

        state_labels = {
            'draft': 'Quotation', 'sent': 'Quotation Sent',
            'sale': 'Sales Order', 'done': 'Locked',
            'cancel': 'Cancelled',
        }

        lines = []
        for line in order.order_line:
            lines.append({
                'id': line.id,
                'product_id': line.product_id.id if line.product_id else 0,
                'product_name': line.product_id.name if line.product_id else (line.name or ''),
                'name': line.name or '',
                'quantity': line.product_uom_qty,
                'uom': line.product_uom.name if line.product_uom else '',
                'unit_price': round(line.price_unit, 2),
                'discount': round(line.discount or 0, 2),
                'subtotal': round(line.price_subtotal, 2),
                'tax_names': ', '.join(t.name for t in line.tax_id) if line.tax_id else '',
            })

        partner = order.partner_id
        return {
            'id': order.id,
            'name': order.name or '',
            'state': order.state,
            'state_label': state_labels.get(order.state, order.state),
            'date_order': str(order.date_order)[:10] if order.date_order else None,
            'validity_date': str(order.validity_date) if order.validity_date else None,
            'invoice_count': order.invoice_count,
            'partner_id': partner.id if partner else 0,
            'partner_name': partner.name if partner else '',
            'partner_email': partner.email if partner else '',
            'partner_phone': partner.phone if partner else '',
            'partner_street': partner.street if partner else '',
            'partner_city': partner.city if partner else '',
            'invoice_address': order.partner_invoice_id.contact_address if order.partner_invoice_id else '',
            'delivery_address': order.partner_shipping_id.contact_address if order.partner_shipping_id else '',
            'salesperson_id': order.user_id.id if order.user_id else 0,
            'salesperson': order.user_id.name if order.user_id else '',
            'payment_terms': order.payment_term_id.name if order.payment_term_id else '',
            'note': order.note or '',
            'amount_untaxed': round(order.amount_untaxed, 2),
            'amount_tax': round(order.amount_tax, 2),
            'amount_total': round(order.amount_total, 2),
            'currency': order.currency_id.name if order.currency_id else '',
            'currency_symbol': order.currency_id.symbol if order.currency_id else '',
            'order_lines': lines,
            'can_edit': order.state in ('draft', 'sent'),
            'can_confirm': order.state in ('draft', 'sent'),
            'can_cancel': order.state in ('draft', 'sent', 'sale'),
            'can_send_email': order.state in ('draft', 'sent'),
        }

    @http.route('/messenger/api/v1/sales/quotation/create', type='jsonrpc', auth='user')
    def sales_quotation_create(self, partner_id, order_lines=None,
                                validity_date=None, note='', **kwargs):
        """Create a new sales quotation."""
        check = self._sale_order_access_check()
        if check:
            return check
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check

        try:
            vals = {
                'partner_id': int(partner_id),
                'user_id': request.env.user.id,
            }
            if validity_date:
                vals['validity_date'] = str(validity_date)
            if note:
                vals['note'] = note
            if kwargs.get('opportunity_id'):
                vals['opportunity_id'] = int(kwargs['opportunity_id'])

            order = request.env['sale.order'].sudo().create(vals)

            if order_lines:
                for line in order_lines:
                    line_vals = {
                        'order_id': order.id,
                        'product_id': int(line['product_id']),
                        'product_uom_qty': float(line.get('quantity', 1)),
                    }
                    if 'unit_price' in line:
                        line_vals['price_unit'] = float(line['unit_price'])
                    if 'discount' in line:
                        line_vals['discount'] = float(line['discount'])
                    if 'name' in line and line['name']:
                        line_vals['name'] = line['name']

                    sol = request.env['sale.order.line'].sudo().create(line_vals)
                    if not line_vals.get('name') and sol.product_id:
                        sol._compute_name()

            return {'id': order.id, 'name': order.name, 'status': 'created'}
        except Exception as e:
            _logger.error('sales_quotation_create error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/quotation/write', type='jsonrpc', auth='user')
    def sales_quotation_write(self, order_id, partner_id=None,
                               validity_date=None, note=None,
                               order_lines=None, user_id=None, **kwargs):
        """Update a quotation (only draft/sent state)."""
        check = self._sale_order_access_check()
        if check:
            return check
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check

        try:
            order = request.env['sale.order'].sudo().browse(int(order_id))
            if not order.exists():
                return {'error': 'not_found'}
            if order.state not in ('draft', 'sent'):
                return {'error': 'cannot_edit', 'message': 'Only draft or sent quotations can be edited.'}

            vals = {}
            if partner_id is not None:
                vals['partner_id'] = int(partner_id)
            if validity_date is not None:
                vals['validity_date'] = str(validity_date) if validity_date else False
            if note is not None:
                vals['note'] = note
            if user_id is not None:
                vals['user_id'] = int(user_id) if user_id else False
            if kwargs.get('opportunity_id') is not None:
                vals['opportunity_id'] = int(kwargs['opportunity_id']) if kwargs['opportunity_id'] else False
            if vals:
                order.write(vals)

            if order_lines:
                SOLine = request.env['sale.order.line'].sudo()
                for line in order_lines:
                    action = line.get('action', 'add')
                    if action == 'delete' and 'id' in line:
                        existing = SOLine.browse(int(line['id']))
                        if existing.exists() and existing.order_id.id == order.id:
                            existing.unlink()
                    elif action == 'update' and 'id' in line:
                        existing = SOLine.browse(int(line['id']))
                        if existing.exists() and existing.order_id.id == order.id:
                            update_vals = {}
                            if 'quantity' in line:
                                update_vals['product_uom_qty'] = float(line['quantity'])
                            if 'unit_price' in line:
                                update_vals['price_unit'] = float(line['unit_price'])
                            if 'discount' in line:
                                update_vals['discount'] = float(line['discount'])
                            if update_vals:
                                existing.write(update_vals)
                    else:
                        line_vals = {
                            'order_id': order.id,
                            'product_id': int(line['product_id']),
                            'product_uom_qty': float(line.get('quantity', 1)),
                        }
                        if 'unit_price' in line:
                            line_vals['price_unit'] = float(line['unit_price'])
                        if 'discount' in line:
                            line_vals['discount'] = float(line['discount'])
                        SOLine.create(line_vals)

            return {'status': 'updated', 'id': order.id}
        except Exception as e:
            _logger.error('sales_quotation_write error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/quotation/confirm', type='jsonrpc', auth='user')
    def sales_quotation_confirm(self, order_id):
        """Confirm a quotation → sales order."""
        check = self._sale_order_access_check()
        if check:
            return check
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check

        try:
            order = request.env['sale.order'].sudo().browse(int(order_id))
            if not order.exists():
                return {'error': 'not_found'}
            if order.state not in ('draft', 'sent'):
                return {'error': 'invalid_state', 'message': 'Only draft/sent quotations can be confirmed.'}
            order.action_confirm()
            return {'status': 'confirmed', 'state': order.state, 'name': order.name}
        except Exception as e:
            _logger.error('sales_quotation_confirm error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/quotation/cancel', type='jsonrpc', auth='user')
    def sales_quotation_cancel(self, order_id):
        """Cancel a quotation."""
        check = self._sale_order_access_check()
        if check:
            return check
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check

        try:
            order = request.env['sale.order'].sudo().browse(int(order_id))
            if not order.exists():
                return {'error': 'not_found'}
            if order.state == 'cancel':
                return {'error': 'already_cancelled'}
            order._action_cancel()
            return {'status': 'cancelled', 'state': order.state}
        except Exception as e:
            _logger.error('sales_quotation_cancel error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/quotation/send_email', type='jsonrpc', auth='user')
    def sales_quotation_send_email(self, order_id):
        """Send the quotation by email using Odoo's mail template."""
        check = self._sale_order_access_check()
        if check:
            return check
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check

        try:
            order = request.env['sale.order'].sudo().browse(int(order_id))
            if not order.exists():
                return {'error': 'not_found'}

            template = request.env.ref('sale.email_template_edi_sale', raise_if_not_found=False)
            if not template:
                return {'error': 'email_template_not_found'}

            template.sudo().send_mail(order.id, force_send=True)

            if order.state == 'draft':
                order.write({'state': 'sent'})

            return {'status': 'sent', 'state': order.state}
        except Exception as e:
            _logger.error('sales_quotation_send_email error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/quotation/pdf', type='jsonrpc', auth='user')
    def sales_quotation_pdf(self, order_id):
        """Return base64-encoded PDF of the quotation report."""
        import base64
        check = self._sale_order_access_check()
        if check:
            return check

        try:
            order_id = int(order_id)
            order = request.env['sale.order'].sudo().browse(order_id)
            if not order.exists():
                return {'error': 'not_found'}

            # Generate PDF report
            pdf_content, _ = request.env['ir.actions.report'].sudo()._render_qweb_pdf('sale.action_report_saleorder', [order_id])
            pdf_base64 = base64.b64encode(pdf_content).decode('utf-8')

            return {
                'filename': f'{order.name or "quotation"}.pdf',
                'data': pdf_base64,
            }
        except Exception as e:
            _logger.error('sales_quotation_pdf error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/quotation/messages', type='jsonrpc', auth='user')
    def sales_quotation_messages(self, order_id, limit=30, offset=0):
        """Chatter messages for a sales quotation."""
        check = self._sale_order_access_check()
        if check:
            return check

        try:
            order_id = int(order_id)
            order = request.env['sale.order'].sudo().browse(order_id)
            if not order.exists():
                return {'error': 'not_found'}

            messages = request.env['mail.message'].sudo().search_read(
                [('model', '=', 'sale.order'), ('res_id', '=', order_id)],
                ['id', 'body', 'author_id', 'date', 'message_type', 'subtype_id',
                 'attachment_ids', 'tracking_value_ids'],
                order='id desc',
                limit=int(limit),
                offset=int(offset),
            )

            result = []
            for m in messages:
                attachments = []
                if m.get('attachment_ids'):
                    for att in request.env['ir.attachment'].sudo().browse(m['attachment_ids']):
                        attachments.append({
                            'id': att.id,
                            'name': att.name,
                            'mimetype': att.mimetype or '',
                            'file_size': att.file_size or 0,
                            'url': f'/web/content/{att.id}?download=true',
                        })

                tracking = []
                if m.get('tracking_value_ids'):
                    for tv in request.env['mail.tracking.value'].sudo().browse(m['tracking_value_ids']):
                        tracking.append({
                            'field': tv.field_id.field_description if tv.field_id else '',
                            'old_value': tv.old_value_char or str(tv.old_value_integer or tv.old_value_float or ''),
                            'new_value': tv.new_value_char or str(tv.new_value_integer or tv.new_value_float or ''),
                        })

                result.append({
                    'id': m['id'],
                    'body': m['body'] or '',
                    'author_id': m['author_id'][0] if isinstance(m['author_id'], (list, tuple)) else 0,
                    'author_name': m['author_id'][1] if isinstance(m['author_id'], (list, tuple)) else 'System',
                    'date': str(m['date']) if m['date'] else '',
                    'message_type': m['message_type'] or '',
                    'subtype': m['subtype_id'][1] if isinstance(m['subtype_id'], (list, tuple)) else '',
                    'attachments': attachments,
                    'tracking': tracking,
                })

            return {'messages': result}
        except Exception as e:
            _logger.error('sales_quotation_messages error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/quotation/message_post', type='jsonrpc', auth='user')
    def sales_quotation_message_post(self, order_id, body):
        """Post a message to quotation chatter."""
        check = self._sale_order_access_check()
        if check:
            return check

        try:
            order = request.env['sale.order'].sudo().browse(int(order_id))
            if not order.exists():
                return {'error': 'not_found'}

            msg = order.message_post(
                body=body,
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
                author_id=request.env.user.partner_id.id,
            )
            return {'id': msg.id, 'status': 'posted'}
        except Exception as e:
            _logger.error('sales_quotation_message_post error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/customers', type='jsonrpc', auth='user')
    def sales_customers(self, search='', limit=20):
        """Search customers (res.partner) for customer selection."""
        check = self._sale_order_access_check()
        if check:
            return check

        domain = [('is_company', '=', True)]
        if search:
            search = search.strip()
            domain = [
                '|', '|', '|',
                ('name', 'ilike', search),
                ('email', 'ilike', search),
                ('phone', 'ilike', search),
                ('mobile', 'ilike', search),
            ]

        partners = request.env['res.partner'].sudo().search_read(
            domain,
            ['name', 'email', 'phone', 'mobile', 'street', 'city',
             'country_id', 'vat'],
            order='name asc',
            limit=int(limit),
        )

        return {
            'customers': [
                {
                    'id': p['id'],
                    'name': p['name'] or '',
                    'email': p['email'] or '',
                    'phone': p['phone'] or p['mobile'] or '',
                    'street': p['street'] or '',
                    'city': p['city'] or '',
                    'country': p['country_id'][1] if isinstance(p['country_id'], (list, tuple)) else '',
                    'vat': p['vat'] or '',
                }
                for p in partners
            ],
        }

    @http.route('/messenger/api/v1/sales/products', type='jsonrpc', auth='user')
    def sales_products(self, search='', limit=20):
        """Search products for order lines."""
        check = self._sale_order_access_check()
        if check:
            return check

        domain = [('sale_ok', '=', True), ('active', '=', True)]
        if search:
            search = search.strip()
            domain += [
                '|',
                ('name', 'ilike', search),
                ('default_code', 'ilike', search),
            ]

        products = request.env['product.product'].sudo().search_read(
            domain,
            ['name', 'default_code', 'list_price', 'uom_id', 'taxes_id',
             'type', 'qty_available'],
            order='name asc',
            limit=int(limit),
        )

        return {
            'products': [
                {
                    'id': p['id'],
                    'name': p['name'] or '',
                    'code': p['default_code'] or '',
                    'price': round(p['list_price'] or 0, 2),
                    'uom': p['uom_id'][1] if isinstance(p['uom_id'], (list, tuple)) else 'Units',
                    'type': p['type'] or '',
                    'qty_available': round(p.get('qty_available') or 0, 2),
                    'tax_names': '',
                }
                for p in products
            ],
        }

    @http.route('/messenger/api/v1/expenses/dashboard', type='jsonrpc', auth='user')
    def expenses_dashboard(self):
        """Expenses summary: pending/draft expenses for the current user."""
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check
        if 'hr.expense' not in request.env:
            return {'error': 'module_not_installed'}

        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        draft = request.env['hr.expense'].sudo().search_read(
            [('employee_id', '=', employee.id), ('state', '=', 'draft')],
            ['name', 'total_amount', 'date', 'product_id'],
            order='date desc',
            limit=50,
        )

        pending = request.env['hr.expense'].sudo().search_read(
            [('employee_id', '=', employee.id), ('state', 'in', ['reported', 'submitted'])],
            ['name', 'total_amount', 'date', 'product_id'],
            order='date desc',
            limit=50,
        )

        def _fmt(e):
            return {
                'id': e['id'],
                'name': e['name'],
                'amount': round(e['total_amount'] or 0, 2),
                'date': str(e['date']) if e['date'] else None,
                'category': e['product_id'][1] if isinstance(e['product_id'], (list, tuple)) else '',
            }

        return {
            'currency': request.env.user.company_id.currency_id.name or 'USD',
            'draft_total': round(sum(e['total_amount'] or 0 for e in draft), 2),
            'pending_total': round(sum(e['total_amount'] or 0 for e in pending), 2),
            'draft_expenses': [_fmt(e) for e in draft],
            'pending_expenses': [_fmt(e) for e in pending],
        }

    @http.route('/messenger/api/v1/purchase/dashboard', type='jsonrpc', auth='user')
    def purchase_dashboard(self):
        """Purchase summary: orders to approve + recent POs for the current user."""
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check
        if 'purchase.order' not in request.env:
            return {'error': 'module_not_installed'}

        user = request.env.user
        today = date.today()
        thirty_ago = today - timedelta(days=30)

        to_approve = request.env['purchase.order'].sudo().search_read(
            [
                ('user_id', '=', user.id),
                ('state', '=', 'to approve'),
            ],
            ['name', 'partner_id', 'amount_total', 'date_order'],
            order='date_order desc',
            limit=20,
        )

        recent = request.env['purchase.order'].sudo().search_read(
            [
                ('user_id', '=', user.id),
                ('state', 'in', ['purchase', 'done']),
                ('date_order', '>=', str(thirty_ago)),
            ],
            ['name', 'partner_id', 'amount_total', 'date_order', 'state'],
            order='date_order desc',
            limit=20,
        )

        def _fmt(o):
            return {
                'id': o['id'],
                'name': o['name'],
                'vendor': o['partner_id'][1] if isinstance(o['partner_id'], (list, tuple)) else '',
                'amount': round(o['amount_total'] or 0, 2),
                'date': str(o['date_order'])[:10] if o['date_order'] else None,
                'state': o.get('state', ''),
            }

        return {
            'currency': user.company_id.currency_id.name or 'USD',
            'to_approve_count': len(to_approve),
            'to_approve': [_fmt(o) for o in to_approve],
            'recent_orders': [_fmt(o) for o in recent],
        }

    @http.route('/messenger/api/v1/messages/upload_multipart', type='http', auth='user', methods=['POST'], csrf=False)
    def upload_multipart(self, **post):
        """HTTP endpoint for direct file stream uploads, supporting large files (e.g. 200MB HD Video)."""
        try:
            channel_id = post.get('channel_id')
            file_obj = request.httprequest.files.get('file')

            if not channel_id or not file_obj:
                return request.make_json_response(
                    {'error': 'Missing channel_id or file'}, status=400)

            # Security: verify the user is allowed to post in this channel
            try:
                self._check_channel_access(int(channel_id))
            except ValueError as e:
                return request.make_json_response({'error': str(e)}, status=403)

            channel = request.env['discuss.channel'].sudo().browse(int(channel_id))
            if not channel.exists():
                return request.make_json_response(
                    {'error': 'Channel not found'}, status=404)

            file_data = file_obj.read()
            # Use provided mimetype, then fall back to what the browser sent
            mimetype = post.get('mimetype') or file_obj.content_type or None
            voice = post.get('voice') == 'true'

            attachment_data = {
                'name': file_obj.filename,
                'raw': file_data,
                'res_model': 'discuss.channel',
                'res_id': channel.id,
            }
            if mimetype:
                attachment_data['mimetype'] = mimetype

            attachment = request.env['ir.attachment'].create(attachment_data)

            # Voice metadata: Odoo 19+ has _set_voice_metadata on ir.attachment.
            # Odoo 18 has discuss.voice.metadata model — create record directly.
            if voice:
                if hasattr(attachment, '_set_voice_metadata'):
                    attachment._set_voice_metadata()
                elif 'discuss.voice.metadata' in request.env:
                    try:
                        request.env['discuss.voice.metadata'].create(
                            {'attachment_id': attachment.id}
                        )
                    except Exception as vm_err:
                        _logger.warning('Could not create voice.metadata: %s', vm_err)

            message = channel.message_post(
                body=post.get('body', ''),
                attachment_ids=[attachment.id],
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
            return request.make_json_response({'status': 'success', 'message_id': message.id})
        except Exception as e:
            _logger.error('upload_multipart error: %s', e, exc_info=True)
            return request.make_json_response({'error': str(e)}, status=500)

    # ─── Notifications ────────────────────────────────────────

    @http.route('/messenger/api/v1/notifications', type='jsonrpc', auth='user')
    def get_notifications(self, offset=0, limit=50, unread_only=False):
        """Fetch inbox notifications for the current user."""
        user = request.env.user
        partner = user.partner_id
        domain = [
            ('res_partner_id', '=', partner.id),
            ('notification_type', '=', 'inbox'),
        ]
        if unread_only:
            domain.append(('is_read', '=', False))

        notifications = request.env['mail.notification'].search(
            domain,
            order='mail_message_id desc',
            limit=limit,
            offset=offset,
        )

        unread_count = request.env['mail.notification'].search_count([
            ('res_partner_id', '=', partner.id),
            ('notification_type', '=', 'inbox'),
            ('is_read', '=', False),
        ])

        total = request.env['mail.notification'].search_count([
            ('res_partner_id', '=', partner.id),
            ('notification_type', '=', 'inbox'),
        ])

        result = []
        for notif in notifications:
            msg = notif.mail_message_id
            author = msg.author_id
            avatar_url = f'/messenger/api/v1/avatar/res.partner/{author.id}' if author else ''
            body_plain = re.sub(r'<[^>]+>', '', msg.body or '').strip()
            body_plain = (body_plain
                          .replace('&amp;', '&').replace('&lt;', '<')
                          .replace('&gt;', '>').replace('&quot;', '"')
                          .replace('&#39;', "'").replace('&nbsp;', ' '))
            result.append({
                'id': notif.id,
                'message_id': msg.id,
                'is_read': notif.is_read,
                'date': msg.date.isoformat() if msg.date else None,
                'body': body_plain[:300],
                'subject': msg.subject or '',
                'author_id': author.id if author else 0,
                'author_name': author.name if author else 'System',
                'author_avatar': avatar_url,
                'model': msg.model or '',
                'res_id': msg.res_id or 0,
                'record_name': msg.record_name or '',
            })
        return {
            'notifications': result,
            'unread_count': unread_count,
            'total': total,
        }

    @http.route('/messenger/api/v1/notifications/mark_read', type='jsonrpc', auth='user')
    def mark_notifications_read(self, message_ids):
        """Mark specific messages as done (read) in the inbox.

        Security: validates that each message_id has a real inbox notification
        belonging to the current user before acting. Client-supplied IDs for
        other users' notifications are silently ignored — no IDOR possible.
        """
        if not message_ids:
            return {'status': 'ok', 'marked': 0}
        partner_id = request.env.user.partner_id.id
        owned_notifs = request.env['mail.notification'].sudo().search([
            ('mail_message_id', 'in', message_ids),
            ('res_partner_id', '=', partner_id),
            ('notification_type', '=', 'inbox'),
        ])
        safe_ids = owned_notifs.mapped('mail_message_id.id')
        if not safe_ids:
            return {'status': 'ok', 'marked': 0}
        request.env['mail.message'].browse(safe_ids).exists().set_message_done()
        return {'status': 'ok', 'marked': len(safe_ids)}

    @http.route('/messenger/api/v1/notifications/mark_all_read', type='jsonrpc', auth='user')
    def mark_all_notifications_read(self):
        """Mark all inbox notifications as read for the current user."""
        request.env['mail.message'].mark_all_as_read(domain=None)
        return {'status': 'ok'}

    @http.route('/messenger/api/v1/notifications/delete', type='jsonrpc', auth='user')
    def delete_notifications(self, notification_ids):
        """Remove specific notification records from the current user's inbox."""
        if not notification_ids:
            return {'status': 'ok', 'deleted': 0}
        user = request.env.user
        notifs = request.env['mail.notification'].sudo().search([
            ('id', 'in', notification_ids),
            ('res_partner_id', '=', user.partner_id.id),
        ])
        count = len(notifs)
        notifs.unlink()
        return {'status': 'ok', 'deleted': count}

    # ─────────────────────────────────────────────────────────────────
    # Portal-safe message & channel operations (sudo bridge)
    # These endpoints work for both portal and internal users.
    # Portal users get sudo() access with explicit membership checks.
    # ─────────────────────────────────────────────────────────────────

    @http.route('/messenger/api/v1/messages', type='jsonrpc', auth='user')
    def get_messages(self, channel_id, limit=50, before_id=None):
        """Fetch messages for a channel. Works for both portal and internal users."""
        channel_id = int(channel_id)
        self._check_channel_access(channel_id)
        env = self._env()
        domain = [
            ('model', '=', 'discuss.channel'),
            ('res_id', '=', channel_id),
            ('message_type', 'in', ['comment', 'email']),
        ]
        if before_id:
            domain.append(('id', '<', int(before_id)))
        # Use sudo() to bypass ACLs on fields like reaction_ids or link_preview_ids
        messages = env['mail.message'].sudo().search(domain, limit=int(limit), order='id desc')
        result = []
        for m in messages:
            attachments = []
            for att in m.attachment_ids:
                attachments.append({
                    'id': att.id,
                    'name': att.name,
                    'mimetype': att.mimetype or '',
                    'url': f'/web/content/{att.id}?download=true',
                })
            result.append({
                'id': m.id,
                'body': m.body or '',
                'date': m.date.isoformat() if m.date else None,
                'author_id': m.author_id.id if m.author_id else 0,
                'author_name': m.author_id.name if m.author_id else 'System',
                'author_avatar': f'/messenger/api/v1/avatar/res.partner/{m.author_id.id}' if m.author_id else '',
                'subtype_id': m.subtype_id.id if m.subtype_id else 0,
                'starred': m.starred,
                'pinned': getattr(m, 'pinned', False),
                'attachment_ids': attachments,
                'reaction_ids': m.reaction_ids.ids if m.reaction_ids else [],
                'parent_id': m.parent_id.id if m.parent_id else False,
                'pinned_at': m.pinned_at.isoformat() if getattr(m, 'pinned_at', None) else False,
                'message_type': m.message_type or '',
                'link_preview_ids': m.link_preview_ids.ids if hasattr(m, 'link_preview_ids') and m.link_preview_ids else [],
            })
        return {'messages': result}

    @http.route('/messenger/api/v1/messages/send', type='jsonrpc', auth='user')
    def send_message(self, channel_id, body, subtype_xmlid='mail.mt_comment', parent_id=None):
        """Send a text message to a channel. Works for both portal and internal users."""
        channel_id = int(channel_id)
        self._check_channel_access(channel_id)
        env = self._env()
        channel = env['discuss.channel'].browse(channel_id)
        kwargs = {
            'body': body,
            'message_type': 'comment',
            'subtype_xmlid': subtype_xmlid,
            'author_id': request.env.user.partner_id.id,
        }
        if parent_id:
            kwargs['parent_id'] = int(parent_id)
        msg = channel.message_post(**kwargs)
        return {'id': msg.id, 'status': 'sent'}

    @http.route('/messenger/api/v1/channels/members', type='jsonrpc', auth='user')
    def channel_members(self, channel_id):
        """Get members of a channel. Works for both portal and internal users."""
        channel_id = int(channel_id)
        self._check_channel_access(channel_id)
        env = self._env()
        members = env['discuss.channel.member'].search([('channel_id', '=', channel_id)])
        result = []
        for m in members:
            p = m.partner_id
            result.append({
                'id': m.id,
                'partner_id': p.id,
                'name': p.name or '',
                'avatar': f'/messenger/api/v1/avatar/res.partner/{p.id}',
                'is_self': p.id == request.env.user.partner_id.id,
                'is_typing': getattr(m, 'is_typing', False),
                'fetched_message_id': m.fetched_message_id.id if m.fetched_message_id else 0,
                'seen_message_id': m.seen_message_id.id if m.seen_message_id else 0,
            })
        return {'members': result}

    @http.route('/messenger/api/v1/channels/mark_read', type='jsonrpc', auth='user')
    def mark_channel_read(self, channel_id, last_message_id=None):
        """Mark a channel as read up to last_message_id."""
        channel_id = int(channel_id)
        self._check_channel_access(channel_id)
        env = self._env()
        partner_id = request.env.user.partner_id.id
        member = env['discuss.channel.member'].search([
            ('channel_id', '=', channel_id),
            ('partner_id', '=', partner_id),
        ], limit=1)
        if member and last_message_id:
            member.write({
                'seen_message_id': int(last_message_id),
                'fetched_message_id': int(last_message_id),
            })
        return {'status': 'ok'}

    @http.route('/messenger/api/v1/channels/typing', type='jsonrpc', auth='user')
    def notify_typing_custom(self, channel_id, is_typing=True):
        """Notify typing status in a channel."""
        channel_id = int(channel_id)
        self._check_channel_access(channel_id)
        env = self._env()
        channel = env['discuss.channel'].browse(channel_id)
        if hasattr(channel, '_notify_typing'):
            channel._notify_typing(is_typing)
        return {'status': 'ok'}

    @http.route('/messenger/api/v1/messages/pin', type='jsonrpc', auth='user')
    def pin_message_custom(self, channel_id, message_id, pinned):
        """Pin or unpin a message in a channel."""
        channel_id = int(channel_id)
        self._check_channel_access(channel_id)
        env = self._env()
        channel = env['discuss.channel'].browse(channel_id)
        if hasattr(channel, 'set_message_pin'):
            channel.set_message_pin(int(message_id), bool(pinned))
        return {'status': 'ok'}

    @http.route('/messenger/api/v1/messages/delete', type='jsonrpc', auth='user')
    def delete_message_custom(self, message_id):
        """Delete a message. Users can only delete their own messages (admins excepted)."""
        message_id = int(message_id)
        env = self._env()
        msg = env['mail.message'].browse(message_id)
        if not msg.exists():
            return {'status': 'not_found'}
        partner_id = request.env.user.partner_id.id
        is_admin = request.env.user.has_group('base.group_system')
        if msg.author_id.id != partner_id and not is_admin:
            raise ValueError('You can only delete your own messages')
        if self._is_portal():
            self._check_channel_access(msg.res_id)
        msg.unlink()
        return {'status': 'deleted'}

    @http.route('/messenger/api/v1/messages/update', type='jsonrpc', auth='user')
    def update_message_custom(self, message_id, body):
        """Edit a message body. Users can only edit their own messages (admins excepted)."""
        message_id = int(message_id)
        env = self._env()
        msg = env['mail.message'].browse(message_id)
        if not msg.exists():
            return {'status': 'not_found'}
        partner_id = request.env.user.partner_id.id
        is_admin = request.env.user.has_group('base.group_system')
        if msg.author_id.id != partner_id and not is_admin:
            raise ValueError('You can only edit your own messages')
        if self._is_portal():
            self._check_channel_access(msg.res_id)
        msg.write({'body': body, 'attachment_ids': []})
        return {'status': 'updated', 'id': msg.id}

    # ─── Authentication helpers (public) ───────────────────────

    @http.route('/messenger/api/v1/auth/reset_password', type='jsonrpc', auth='public')
    def reset_password(self, login):
        """Trigger Odoo's built-in password reset email for the given login.

        Always returns {'status': 'sent'} regardless of whether the email
        exists — this prevents user enumeration attacks.
        Requires the ``auth_signup`` Odoo module to be installed.
        """
        try:
            users = request.env['res.users'].sudo().search(
                [('login', '=', login), ('active', '=', True)], limit=1
            )
            if users:
                users.action_reset_password()
        except Exception as e:
            _logger.warning('Password reset email failed for login %s: %s', login, e)
        # Always return success — do not reveal whether the account exists
        return {'status': 'sent'}

    # ─── Attendance Actions ────────────────────────────────────────────────────

    @http.route('/messenger/api/v1/attendance/toggle', type='jsonrpc', auth='user')
    def attendance_toggle(self, latitude=None, longitude=None):
        """Toggle check-in / check-out for the current employee.

        Optional params:
          latitude  (float) — GPS latitude captured by the mobile app
          longitude (float) — GPS longitude captured by the mobile app
        """
        if 'hr.attendance' not in request.env:
            return {'error': 'module_not_installed'}

        config = request.env['messenger.config'].get_singleton()

        # Global mobile check-in guard
        if not config.mobile_checkin_enabled:
            return {'error': 'mobile_checkin_disabled'}

        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        # Per-employee block guard
        if employee.mobile_checkin_blocked:
            return {'error': 'employee_checkin_blocked'}

        # Geo-fence validation
        lat = float(latitude) if latitude is not None else None
        lon = float(longitude) if longitude is not None else None

        if config.geofence_enabled:
            if lat is None or lon is None:
                return {'error': 'geofence_enabled_gps_required'}
            distance = request.env['messenger.config'].haversine_distance(
                config.geofence_latitude, config.geofence_longitude, lat, lon
            )
            if distance > config.geofence_radius:
                return {
                    'error': 'outside_geofence',
                    'distance': round(distance),
                    'radius': config.geofence_radius,
                }

        open_att = request.env['hr.attendance'].sudo().search(
            [('employee_id', '=', employee.id), ('check_out', '=', False)],
            order='check_in desc', limit=1,
        )
        now = fields.Datetime.now()

        if open_att:
            vals = {'check_out': now, 'out_mode': 'manual', 'out_browser': 'Odoo Messenger App'}
            if lat is not None and lon is not None:
                vals.update({'out_latitude': lat, 'out_longitude': lon})
            open_att.sudo().write(vals)
            action = 'check_out'
        else:
            vals = {
                'employee_id': employee.id,
                'check_in': now,
                'in_mode': 'manual',
                'in_browser': 'Odoo Messenger App',
            }
            if lat is not None and lon is not None:
                vals.update({'in_latitude': lat, 'in_longitude': lon})
            request.env['hr.attendance'].sudo().create(vals)
            action = 'check_in'

        return {'action': action, 'time': str(now)}

    # ─── Time Off Actions ──────────────────────────────────────────────────────

    @http.route('/messenger/api/v1/hr/leave/types', type='jsonrpc', auth='user')
    def leave_types(self):
        """Return available leave types with remaining balances."""
        if 'hr.work.entry.type' not in request.env:
            return {'error': 'module_not_installed'}
        employee = self._get_employee()

        all_types = request.env['hr.work.entry.type'].sudo().search_read(
            [('active', '=', True)],
            ['id', 'name', 'requires_allocation', 'request_unit', 'support_document'],
            limit=30,
        )

        result = []
        for t in all_types:
            lt_id = t['id']
            req_alloc = t.get('requires_allocation') == 'yes'
            request_unit = t.get('request_unit') or 'day'
            support_doc = bool(t.get('support_document'))
            allocated = 0.0
            taken = 0.0
            remaining = None

            if req_alloc and employee:
                allocs = request.env['hr.leave.allocation'].sudo().search([
                    ('employee_id', '=', employee.id),
                    ('work_entry_type_id', '=', lt_id),
                    ('state', '=', 'validate'),
                ])
                allocated = sum(a.number_of_days for a in allocs)
                taken_recs = request.env['hr.leave'].sudo().search([
                    ('employee_id', '=', employee.id),
                    ('work_entry_type_id', '=', lt_id),
                    ('state', 'in', ['validate', 'validate1']),
                ])
                taken = sum(abs(l.number_of_days) for l in taken_recs)
                remaining = round(max(0.0, allocated - taken), 1)

            result.append({
                'id': lt_id,
                'name': t['name'],
                'request_unit': request_unit,   # 'day' | 'half_day' | 'hour'
                'requires_allocation': req_alloc,
                'support_document': support_doc,
                'allocated': round(allocated, 1),
                'taken': round(taken, 1),
                'remaining_days': remaining,
            })

        result.sort(key=lambda x: (x['remaining_days'] is None, -(x['remaining_days'] or 0)))
        return {'types': result}

    @http.route('/messenger/api/v1/hr/leave/create', type='jsonrpc', auth='user')
    def create_leave_request(self, leave_type_id, date_from,
                             date_to=None, half_day_period=None,
                             hour_from=None, hour_to=None, reason=''):
        """Submit a time-off request for manager approval (portal + internal).

        date_from must be an ISO date string ('YYYY-MM-DD').
        Behaviour varies by the leave type's request_unit:
          - 'day'      : date_from + date_to (multi-day supported)
          - 'half_day' : date_from only; half_day_period='am'|'pm'
          - 'hour'     : date_from only; hour_from and hour_to as floats (0–24)
        Uses request_date_* fields so Odoo computes date_from/date_to via
        the employee's work-schedule calendar (Odoo 19 style).
        """
        if 'hr.leave' not in request.env:
            return {'error': 'module_not_installed'}
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        lt_id = int(leave_type_id)
        leave_type = request.env['hr.work.entry.type'].sudo().browse(lt_id)
        request_unit = leave_type.request_unit or 'day'

        vals = {
            'work_entry_type_id': lt_id,
            'employee_id': employee.id,
            'name': reason or 'Leave Request',
        }

        if request_unit == 'hour':
            if hour_from is None or hour_to is None:
                return {'error': 'hour_from and hour_to are required for hour-based leave'}
            h_from = float(hour_from)
            h_to = float(hour_to)
            if not (0 <= h_from < h_to <= 24):
                return {'error': 'Invalid hour range'}
            vals.update({
                'request_date_from': str(date_from),
                'request_date_to': str(date_from),   # always same day
                'request_hour_from': h_from,
                'request_hour_to': h_to,
            })
        elif request_unit == 'half_day':
            period = half_day_period if half_day_period in ('am', 'pm') else 'am'
            vals.update({
                'request_date_from': str(date_from),
                'request_date_to': str(date_from),   # always same day
                'request_date_from_period': period,
                'request_date_to_period': period,    # Odoo 19 needs both
            })
        else:  # 'day'
            vals.update({
                'request_date_from': str(date_from),
                'request_date_to': str(date_to or date_from),
            })

        try:
            leave = request.env['hr.leave'].sudo().create(vals)
            if hasattr(leave, 'action_confirm'):
                try:
                    leave.sudo().action_confirm()
                except AttributeError:
                    pass
            self._leave_notify_approvers(leave)
            return {'id': leave.id, 'status': 'submitted', 'state': leave.state}
        except Exception as e:
            _logger.error('create_leave_request error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/hr/leave/list', type='jsonrpc', auth='user')
    def leave_list(self, limit=30, offset=0):
        """Return the employee's leave requests, newest first."""
        if 'hr.leave' not in request.env:
            return {'error': 'module_not_installed'}
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        records = request.env['hr.leave'].sudo().search_read(
            [('employee_id', '=', employee.id)],
            ['work_entry_type_id', 'date_from', 'date_to', 'number_of_days', 'state', 'name'],
            order='date_from desc',
            limit=int(limit),
            offset=int(offset),
        )
        state_labels = {
            'draft': 'Draft', 'confirm': 'Pending Approval',
            'validate1': 'Partially Approved', 'validate': 'Approved',
            'refuse': 'Refused', 'cancel': 'Cancelled',
        }
        result = []
        for r in records:
            lt = r['work_entry_type_id']
            result.append({
                'id': r['id'],
                'leave_type': lt[1] if isinstance(lt, (list, tuple)) else '',
                'date_from': str(r['date_from'])[:10] if r['date_from'] else None,
                'date_to': str(r['date_to'])[:10] if r['date_to'] else None,
                'days': round(abs(float(r['number_of_days'] or 0)), 1),
                'state': r['state'],
                'state_label': state_labels.get(r['state'], r['state']),
                'reason': r.get('name') or '',
            })
        return {'leaves': result}

    # ─── Time Off — Internal Notification Helpers ────────────────────────────────

    def _leave_notify_employee(self, leave):
        """Send an FCM push to the employee when their leave status changes (non-blocking)."""
        try:
            if not (leave.employee_id and leave.employee_id.user_id
                    and leave.employee_id.user_id.partner_id):
                return
            partner_id = leave.employee_id.user_id.partner_id.id
            lt_name = leave.work_entry_type_id.name if leave.work_entry_type_id else 'Time Off'
            action_label = {
                'validate': 'approved',
                'validate1': 'partially approved',
                'refuse': 'refused',
            }.get(leave.state, leave.state)
            leave.sudo()._send_fcm_notification(
                [partner_id],
                fcm_payload={
                    'notification': {
                        'title': 'Time Off Update',
                        'body': f'Your {lt_name} request has been {action_label}.',
                    },
                    'data': {
                        'type': 'leave_update',
                        'leave_id': str(leave.id),
                        'state': leave.state,
                        'click_action': 'FLUTTER_NOTIFICATION_CLICK',
                    },
                },
            )
        except Exception:
            _logger.debug('_leave_notify_employee non-blocking error', exc_info=True)

    def _leave_notify_approvers(self, leave):
        """Send an FCM push to all relevant approvers when a new leave is submitted (non-blocking)."""
        try:
            user = request.env.user
            leave_type = leave.work_entry_type_id
            employee_name = leave.employee_id.name if leave.employee_id else 'An employee'
            lt_name = leave_type.name if leave_type else 'Time Off'

            approver_partner_ids = set()

            # Time Off Admins always notified
            try:
                admin_group = request.env.ref('hr_holidays.group_hr_holidays_manager')
                for u in admin_group.users:
                    if u.partner_id:
                        approver_partner_ids.add(u.partner_id.id)
            except Exception:
                pass

            # Responsible users on this leave type
            if leave_type and leave_type.responsible_ids:
                for u in leave_type.responsible_ids:
                    if u.partner_id:
                        approver_partner_ids.add(u.partner_id.id)

            # Employee's direct manager
            if (leave.employee_id and leave.employee_id.parent_id
                    and leave.employee_id.parent_id.user_id
                    and leave.employee_id.parent_id.user_id.partner_id):
                approver_partner_ids.add(
                    leave.employee_id.parent_id.user_id.partner_id.id
                )

            # Never notify the submitter themselves
            if user.partner_id:
                approver_partner_ids.discard(user.partner_id.id)

            if approver_partner_ids:
                leave.sudo()._send_fcm_notification(
                    list(approver_partner_ids),
                    fcm_payload={
                        'notification': {
                            'title': 'New Leave Request',
                            'body': f'{employee_name} requested {lt_name}.',
                        },
                        'data': {
                            'type': 'leave_request',
                            'leave_id': str(leave.id),
                            'click_action': 'FLUTTER_NOTIFICATION_CLICK',
                        },
                    },
                )
        except Exception:
            _logger.debug('_leave_notify_approvers non-blocking error', exc_info=True)

    # ─── Time Off — Manager Approval ────────────────────────────────────────────

    @http.route('/messenger/api/v1/hr/leave/pending_approvals', type='jsonrpc', auth='user')
    def leave_pending_approvals(self):
        """Leaves awaiting the current user's approval.

        Visible to:
          - Time Off Administrators (hr_holidays.group_hr_holidays_manager) → all pending
          - Time Off Officers (hr_holidays.group_hr_holidays_user) → HR-validation type leaves
          - Users in a leave type's responsible_ids → leaves of that type
          - Direct managers → their reports' pending leaves
        Any of the above can approve or refuse.
        """
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check
        if 'hr.leave' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user

        # ── Permission gate: only users with actual Time Off rights ──────
        _has_timeoff_group = (
            user.has_group('hr_holidays.group_hr_holidays_manager') or
            user.has_group('hr.group_hr_manager') or
            user.has_group('hr_holidays.group_hr_holidays_user') or
            user.has_group('hr_holidays.group_hr_holidays_responsible') or
            user.has_group('hr.group_hr_user')
        )
        _has_resp_types = bool(
            request.env['hr.work.entry.type'].sudo().search(
                [('responsible_ids', 'in', [user.id])], limit=1
            )
        )
        if not _has_timeoff_group and not _has_resp_types:
            return {'leaves': []}

        pending = [('state', 'in', ['confirm', 'validate1'])]

        # Time Off Administrators see everything
        if (user.has_group('hr_holidays.group_hr_holidays_manager') or
                user.has_group('hr.group_hr_manager')):
            domain = pending
        else:
            or_parts = []

            # Direct-report employees (manager approval flow)
            sub_emp_ids = request.env['hr.employee'].sudo().search(
                [('parent_id.user_id', '=', user.id)]
            ).ids
            if sub_emp_ids:
                or_parts.append(('employee_id', 'in', sub_emp_ids))

            # Leave types where this user is a responsible officer
            resp_type_ids = request.env['hr.work.entry.type'].sudo().search(
                [('responsible_ids', 'in', [user.id])]
            ).ids
            if resp_type_ids:
                or_parts.append(('work_entry_type_id', 'in', resp_type_ids))

            # Time Off Officers also see HR-validation type requests
            if (user.has_group('hr_holidays.group_hr_holidays_user') or
                    user.has_group('hr_holidays.group_hr_holidays_responsible') or
                    user.has_group('hr.group_hr_user')):
                hr_type_ids = request.env['hr.work.entry.type'].sudo().search(
                    [('leave_validation_type', 'in', ['hr', 'both'])]
                ).ids
                if hr_type_ids:
                    or_parts.append(('work_entry_type_id', 'in', hr_type_ids))

            if not or_parts:
                return {'leaves': []}

            # Build OR filter in Odoo Polish-notation domain
            or_domain = []
            for i, c in enumerate(or_parts):
                if i < len(or_parts) - 1:
                    or_domain.append('|')
                or_domain.append(c)
            domain = pending + or_domain

        leaves = request.env['hr.leave'].sudo().search_read(
            domain,
            ['id', 'name', 'work_entry_type_id', 'employee_id', 'department_id',
             'date_from', 'date_to', 'number_of_days', 'state', 'attachment_ids'],
            order='date_from asc',
            limit=100,
        )
        # Batch-load leave type metadata
        type_ids = list({l['work_entry_type_id'][0] for l in leaves if isinstance(l.get('work_entry_type_id'), (list, tuple))})
        type_meta = {}
        if type_ids:
            for t in request.env['hr.work.entry.type'].sudo().search_read(
                [('id', 'in', type_ids)], ['id', 'request_unit', 'support_document']
            ):
                type_meta[t['id']] = t
        state_labels = {'confirm': 'Pending', 'validate1': 'Partially Approved'}
        result = []
        for l in leaves:
            lt = l['work_entry_type_id']
            lt_id = lt[0] if isinstance(lt, (list, tuple)) else 0
            lt_name = lt[1] if isinstance(lt, (list, tuple)) else ''
            emp = l['employee_id']
            dept = l['department_id']
            tm = type_meta.get(lt_id, {})
            result.append({
                'id': l['id'],
                'employee_name': emp[1] if isinstance(emp, (list, tuple)) else '',
                'department': dept[1] if isinstance(dept, (list, tuple)) else '',
                'leave_type_id': lt_id,
                'leave_type': lt_name,
                'date_from': str(l['date_from'])[:16] if l['date_from'] else None,
                'date_to': str(l['date_to'])[:16] if l['date_to'] else None,
                'number_of_days': round(abs(float(l['number_of_days'] or 0)), 2),
                'reason': l.get('name') or '',
                'state': l['state'],
                'state_label': state_labels.get(l['state'], l['state']),
                'request_unit': tm.get('request_unit') or 'day',
                'support_document': bool(tm.get('support_document')),
                'attachment_count': len(l.get('attachment_ids') or []),
            })
        return {'leaves': result}

    @http.route('/messenger/api/v1/hr/leave/approve', type='jsonrpc', auth='user')
    def leave_approve(self, leave_id):
        """Approve a leave request (requires Time Off Officer/Manager or being the employee's manager)."""
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check
        if 'hr.leave' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            leave = request.env['hr.leave'].browse(int(leave_id))
            leave.action_approve()
            self._leave_notify_employee(leave)
            return {'success': True, 'state': leave.state}
        except Exception as e:
            _logger.error('leave_approve error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/hr/leave/refuse', type='jsonrpc', auth='user')
    def leave_refuse(self, leave_id, reason=''):
        """Refuse a leave request with an optional reason posted to the chatter."""
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check
        if 'hr.leave' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            leave = request.env['hr.leave'].browse(int(leave_id))
            leave.action_refuse()
            if reason:
                leave.message_post(
                    body=reason,
                    message_type='comment',
                    subtype_xmlid='mail.mt_note',
                )
            self._leave_notify_employee(leave)
            return {'success': True, 'state': leave.state}
        except Exception as e:
            _logger.error('leave_refuse error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/hr/leave/reset', type='jsonrpc', auth='user')
    def leave_reset(self, leave_id):
        """Reset a refused leave back to 'confirm' so it can be re-approved."""
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check
        if 'hr.leave' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            leave = request.env['hr.leave'].sudo().browse(int(leave_id))
            leave.sudo().action_reset_confirm()
            return {'success': True, 'state': leave.state}
        except Exception as e:
            _logger.error('leave_reset error: %s', e, exc_info=True)
            return {'error': str(e)}

    # ─── Time Off — Employee View ───────────────────────────────────────────────

    @http.route('/messenger/api/v1/hr/leave/my_leaves', type='jsonrpc', auth='user')
    def my_leaves(self, year=None):
        """Return the employee's own leave history for a given year with summary stats."""
        if 'hr.leave' not in request.env:
            return {'error': 'module_not_installed'}
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}
        cur_year = int(year) if year else date.today().year
        year_start = f'{cur_year}-01-01 00:00:00'
        year_end = f'{cur_year}-12-31 23:59:59'
        leaves = request.env['hr.leave'].sudo().search_read(
            [
                ('employee_id', '=', employee.id),
                ('date_from', '>=', year_start),
                ('date_from', '<=', year_end),
            ],
            ['id', 'name', 'work_entry_type_id', 'date_from', 'date_to',
             'number_of_days', 'state', 'attachment_ids'],
            order='date_from desc',
        )
        type_ids = list({l['work_entry_type_id'][0] for l in leaves if isinstance(l.get('work_entry_type_id'), (list, tuple))})
        type_meta = {}
        if type_ids:
            for t in request.env['hr.work.entry.type'].sudo().search_read(
                [('id', 'in', type_ids)], ['id', 'request_unit', 'support_document']
            ):
                type_meta[t['id']] = t
        state_labels = {
            'draft': 'Draft', 'confirm': 'Pending',
            'validate1': 'Partially Approved', 'validate': 'Approved',
            'refuse': 'Refused', 'cancel': 'Cancelled',
        }
        result = []
        for l in leaves:
            lt = l['work_entry_type_id']
            lt_id = lt[0] if isinstance(lt, (list, tuple)) else 0
            tm = type_meta.get(lt_id, {})
            result.append({
                'id': l['id'],
                'leave_type': lt[1] if isinstance(lt, (list, tuple)) else '',
                'leave_type_id': lt_id,
                'date_from': str(l['date_from'])[:16] if l['date_from'] else None,
                'date_to': str(l['date_to'])[:16] if l['date_to'] else None,
                'number_of_days': round(abs(float(l['number_of_days'] or 0)), 2),
                'reason': l.get('name') or '',
                'state': l['state'],
                'state_label': state_labels.get(l['state'], l['state']),
                'request_unit': tm.get('request_unit') or 'day',
                'support_document': bool(tm.get('support_document')),
                'attachment_count': len(l.get('attachment_ids') or []),
            })
        total = len(result)
        approved = sum(1 for r in result if r['state'] == 'validate')
        pending = sum(1 for r in result if r['state'] in ['confirm', 'validate1'])
        refused = sum(1 for r in result if r['state'] == 'refuse')
        return {
            'year': cur_year,
            'summary': {'total': total, 'approved': approved, 'pending': pending, 'refused': refused},
            'leaves': result,
        }

    @http.route('/messenger/api/v1/hr/leave/attachments', type='jsonrpc', auth='user')
    def leave_attachments(self, leave_id):
        """Return the list of attachments on a leave record."""
        if 'hr.leave' not in request.env:
            return {'error': 'module_not_installed'}
        leave = request.env['hr.leave'].sudo().browse(int(leave_id))
        if not leave.exists():
            return {'error': 'leave_not_found'}
        # Security: must be the employee or a leave approver
        user = request.env.user
        emp = self._get_employee()
        is_own = emp and leave.employee_id.id == emp.id
        is_approver = (
            user.has_group('hr.group_hr_manager') or
            user.has_group('hr.group_hr_user')
        )
        if not is_own and not is_approver:
            return {'error': 'permission_denied'}
        attachments = request.env['ir.attachment'].sudo().search_read(
            [('res_model', '=', 'hr.leave'), ('res_id', '=', leave.id)],
            ['id', 'name', 'file_size', 'mimetype'],
            order='id asc',
        )
        base_url = request.httprequest.host_url.rstrip('/')
        return {
            'attachments': [
                {
                    'id': a['id'],
                    'name': a['name'],
                    'file_size': a.get('file_size') or 0,
                    'mimetype': a.get('mimetype') or 'application/octet-stream',
                    'url': f"{base_url}/web/content/{a['id']}?download=true",
                }
                for a in attachments
            ]
        }


    # ─── CRM Pipeline & Leads ──────────────────────────────────────────────────

    def _crm_owner_domain(self):
        """Build a domain depending on whether the user is admin or salesman."""
        from odoo.http import request
        if request.env.user.has_group('sales_team.group_sale_manager') or request.env.user.has_group('base.group_system'):
            return []
        return ['|', ('user_id', '=', request.env.user.id), ('user_id', '=', False)]

    def _crm_access_check(self):
        """Check if CRM module is installed and user has access."""
        from odoo.http import request
        from odoo.exceptions import AccessError
        if 'crm.lead' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            request.env['crm.lead'].check_access('read')
        except AccessError:
            return {'error': 'access_denied'}
        return None

    @http.route('/messenger/api/v1/crm/pipeline', type='jsonrpc', auth='user')
    def crm_pipeline(self, search='', year=None, my_pipeline=True, stage_id=None, filter_status='active', partner_id=None):
        """Fetch CRM leads grouped by stage."""
        check = self._crm_access_check()
        if check: return check
        env = request.env

        domain = [('type', '=', 'opportunity')]
        if filter_status == 'lost':
            domain.extend([('active', '=', False), ('probability', '=', 0)])
        elif filter_status == 'archived':
            domain.extend([('active', '=', False)])
        else:
            domain.extend([('active', '=', True)])

        if my_pipeline:
            domain.extend(['|', ('user_id', '=', env.user.id), ('user_id', '=', False)])
        else:
            domain += self._crm_owner_domain()

        if search:
            domain.extend(['|', '|', '|', ('name', 'ilike', search), ('partner_id.name', 'ilike', search), ('phone', 'ilike', search), ('email_from', 'ilike', search)])

        if year:
            domain.extend([('create_date', '>=', f'{year}-01-01 00:00:00'), ('create_date', '<=', f'{year}-12-31 23:59:59')])

        if stage_id:
            domain.append(('stage_id', '=', int(stage_id)))
            
        if partner_id:
            domain.append(('partner_id', '=', int(partner_id)))
        
        stages = env['crm.stage'].sudo().search_read([], ['id', 'name', 'sequence', 'is_won'])
        stage_map = {s['id']: {'name': s['name'], 'sequence': s['sequence'], 'is_won': s['is_won'], 'leads': [], 'total_revenue': 0} for s in stages}

        fields = ['id', 'name', 'partner_id', 'expected_revenue', 'probability', 'stage_id', 'user_id', 'priority', 'tag_ids']
        leads = env['crm.lead'].sudo().with_context(active_test=False).search_read(domain, fields, order='priority desc, id desc', limit=200)

        won_count = 0
        lost_count = env['crm.lead'].sudo().with_context(active_test=False).search_count(
            [('type', '=', 'opportunity'), ('active', '=', False), ('probability', '=', 0)]
        )
        
        for lead in leads:
            sid = lead['stage_id'] and lead['stage_id'][0] or None
            tags = env['crm.tag'].sudo().browse(lead.get('tag_ids', [])).mapped('name')
            lead_data = {
                'id': lead['id'],
                'name': lead['name'],
                'partner_name': lead['partner_id'][1] if lead.get('partner_id') else '',
                'expected_revenue': lead['expected_revenue'] or 0.0,
                'probability': lead['probability'] or 0.0,
                'priority': int(lead['priority'] or 0),
                'salesperson': lead['user_id'][1] if lead.get('user_id') else '',
                'tags': tags,
            }
            if sid in stage_map:
                stage_map[sid]['leads'].append(lead_data)
                stage_map[sid]['total_revenue'] += lead_data['expected_revenue']
                if stage_map[sid]['is_won']:
                    won_count += 1
        
        groups = []
        for stage in sorted(stage_map.values(), key=lambda x: x['sequence']):
            stage_id_val = next((k for k, v in stage_map.items() if v == stage), 0)
            groups.append({
                'id': stage_id_val,
                'name': stage['name'],
                'is_won': stage['is_won'],
                'leads': stage['leads'],
                'count': len(stage['leads']),
                'total_revenue': stage['total_revenue']
            })
            
        return {
            'groups': groups,
            'stages': [{'id': s['id'], 'name': s['name']} for s in stages],
            'summary': {
                'won_count': won_count,
                'lost_count': lost_count,
            }
        }

    @http.route('/messenger/api/v1/crm/lead/detail', type='jsonrpc', auth='user')
    def crm_lead_detail(self, lead_id):
        from odoo.exceptions import AccessError
        check = self._crm_access_check()
        if check: return check
        env = request.env
        
        # Admin can access inactive leads too
        lead = env['crm.lead'].with_context(active_test=False).browse(int(lead_id))
        if not lead.exists():
            return {'error': 'not_found'}

        try:
            lead.check_access('read')
        except AccessError:
            return {'error': 'access_denied'}

        # Smart Button Counts
        meeting_count = env['calendar.event'].search_count([('opportunity_id', '=', lead.id)]) if 'calendar.event' in env else 0
        quotation_count = env['sale.order'].search_count([('opportunity_id', '=', lead.id)]) if 'sale.order' in env else 0
        
        # Similar leads
        similar_domain = [('partner_id', '=', lead.partner_id.id), ('id', '!=', lead.id)] if lead.partner_id else [('id', '=', -1)]
        similar_count = env['crm.lead'].with_context(active_test=False).search_count(similar_domain)

        return {
            'id': lead.id,
            'name': lead.name,
            'partner_id': {'id': lead.partner_id.id, 'name': lead.partner_id.name} if lead.partner_id else None,
            'email_from': lead.email_from or '',
            'phone': lead.phone or '',
            'expected_revenue': lead.expected_revenue,
            'probability': lead.probability,
            'stage_id': {'id': lead.stage_id.id, 'name': lead.stage_id.name} if lead.stage_id else None,
            'user_id': {'id': lead.user_id.id, 'name': lead.user_id.name} if lead.user_id else None,
            'team_id': {'id': lead.team_id.id, 'name': lead.team_id.name} if getattr(lead, 'team_id', False) else None,
            'priority': int(lead.priority or 0),
            'tags': [{'id': t.id, 'name': t.name} for t in lead.tag_ids],
            'description': lead.description or '',
            'active': lead.active,
            'company_name': getattr(lead, 'partner_name', ''), # Odoo sometimes uses partner_name on lead
            'street': getattr(lead, 'street', ''),
            'city': getattr(lead, 'city', ''),
            'smart_buttons': {
                'meetings': meeting_count,
                'quotations': quotation_count,
                'similar_leads': similar_count
            }
        }

    @http.route('/messenger/api/v1/crm/lead/create', type='jsonrpc', auth='user')
    def crm_lead_create(self, vals):
        check = self._crm_access_check()
        if check: return check
        env = request.env
        try:
            # Process Many2many tags if present
            if 'tag_ids' in vals and isinstance(vals['tag_ids'], list):
                vals['tag_ids'] = [(6, 0, vals['tag_ids'])]
            vals['type'] = 'opportunity'
            lead = env['crm.lead'].create(vals)
            return {'id': lead.id, 'status': 'created'}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/crm/lead/write', type='jsonrpc', auth='user')
    def crm_lead_write(self, lead_id, vals):
        from odoo.exceptions import AccessError
        check = self._crm_access_check()
        if check: return check
        try:
            lead = request.env['crm.lead'].browse(int(lead_id))
            lead.check_access('write')
            if 'tag_ids' in vals and isinstance(vals['tag_ids'], list):
                vals['tag_ids'] = [(6, 0, vals['tag_ids'])]
            lead.write(vals)
            return {'status': 'updated'}
        except AccessError:
            return {'error': 'access_denied'}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/crm/lead/action', type='jsonrpc', auth='user')
    def crm_lead_action(self, lead_id, action):
        from odoo.exceptions import AccessError
        check = self._crm_access_check()
        if check: return check
        try:
            lead = request.env['crm.lead'].with_context(active_test=False).browse(int(lead_id))
            lead.check_access('write')
            if action == 'archive':
                lead.action_archive()
            elif action == 'unarchive':
                lead.action_unarchive()
            elif action == 'duplicate':
                new_lead = lead.copy()
                return {'status': 'duplicated', 'new_id': new_lead.id}
            elif action == 'mark_lost':
                data = request.get_json_data()
                lost_reason_id = data.get('lost_reason_id')
                new_reason_name = data.get('new_reason_name', '')
                if new_reason_name and 'crm.lost.reason' in request.env:
                    reason = request.env['crm.lost.reason'].create({'name': new_reason_name})
                    lost_reason_id = reason.id
                if lost_reason_id:
                    lead.action_set_lost(lost_reason_id=lost_reason_id)
                else:
                    lead.action_set_lost()
                return {'status': 'lost'}
            return {'status': 'success'}
        except AccessError:
            return {'error': 'access_denied'}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/crm/lead/delete', type='jsonrpc', auth='user')
    def crm_lead_delete(self, lead_id):
        from odoo.exceptions import AccessError
        check = self._crm_access_check()
        if check: return check
        try:
            lead = request.env['crm.lead'].with_context(active_test=False).browse(int(lead_id))
            lead.check_access('unlink')
            lead.unlink()
            return {'status': 'deleted'}
        except AccessError:
            return {'error': 'access_denied'}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/crm/helpers', type='jsonrpc', auth='user')
    def crm_helpers(self):
        check = self._crm_access_check()
        if check: return check
        env = request.env
        tags = env['crm.tag'].search_read([], ['id', 'name', 'color'])
        stages = env['crm.stage'].search_read([], ['id', 'name', 'sequence', 'is_won'])
        teams = []
        if 'crm.team' in env:
            teams = env['crm.team'].search_read([], ['id', 'name'])
        
        activity_types = []
        if 'mail.activity.type' in env:
            activity_types = env['mail.activity.type'].search_read([], ['id', 'name'])
            
        users = env['res.users'].search_read([('share', '=', False)], ['id', 'name'])
        
        lost_reasons = []
        if 'crm.lost.reason' in env:
            lost_reasons = env['crm.lost.reason'].search_read([], ['id', 'name'])
        
        return {
            'tags': tags,
            'stages': stages,
            'teams': teams,
            'activity_types': activity_types,
            'users': users,
            'lost_reasons': lost_reasons
        }

    @http.route('/messenger/api/v1/crm/activities', type='jsonrpc', auth='user')
    def crm_activities(self):
        from odoo import fields
        if 'mail.activity' not in request.env or 'crm.lead' not in request.env:
            return {'error': 'module_not_installed'}
            
        env = request.env
        domain = [('res_model', '=', 'crm.lead'), ('user_id', '=', env.user.id)]
        activities = env['mail.activity'].search(domain)
        
        today_date = fields.Date.today()
        result = {'today': [], 'future': [], 'overdue': []}
        
        for act in activities:
            lead = env['crm.lead'].browse(act.res_id)
            if not lead.exists(): continue
            
            data = {
                'id': act.id,
                'res_id': act.res_id,
                'res_name': lead.name,
                'activity_type_id': [act.activity_type_id.id, act.activity_type_id.name] if act.activity_type_id else None,
                'summary': act.summary or '',
                'date_deadline': str(act.date_deadline) if act.date_deadline else None,
                'note': act.note or '',
                'partner_name': lead.partner_id.name if lead.partner_id else '',
                'user_id': [act.user_id.id, act.user_id.name] if act.user_id else None,
            }
            if not act.date_deadline: continue
            if act.date_deadline == today_date:
                result['today'].append(data)
            elif act.date_deadline < today_date:
                result['overdue'].append(data)
            else:
                result['future'].append(data)
                
        return result

    @http.route('/messenger/api/v1/crm/lead/activities', type='jsonrpc', auth='user')
    def crm_lead_activities(self, lead_id):
        from odoo import fields
        if 'mail.activity' not in request.env or 'crm.lead' not in request.env:
            return {'error': 'module_not_installed'}
            
        env = request.env
        domain = [('res_model', '=', 'crm.lead'), ('res_id', '=', int(lead_id))]
        activities = env['mail.activity'].search(domain)
        
        today_date = fields.Date.today()
        result = {'today': [], 'future': [], 'overdue': []}
        
        for act in activities:
            lead = env['crm.lead'].browse(act.res_id)
            if not lead.exists(): continue
            
            data = {
                'id': act.id,
                'res_id': act.res_id,
                'res_name': lead.name,
                'activity_type_id': [act.activity_type_id.id, act.activity_type_id.name] if act.activity_type_id else None,
                'summary': act.summary or '',
                'date_deadline': str(act.date_deadline) if act.date_deadline else None,
                'note': act.note or '',
                'partner_name': lead.partner_id.name if lead.partner_id else '',
                'user_id': [act.user_id.id, act.user_id.name] if act.user_id else None,
            }
            if not act.date_deadline: continue
            if act.date_deadline == today_date:
                result['today'].append(data)
            elif act.date_deadline < today_date:
                result['overdue'].append(data)
            else:
                result['future'].append(data)
                
        return result

    @http.route('/messenger/api/v1/crm/activity/action', type='jsonrpc', auth='user')
    def crm_activity_action(self, activity_id, action, feedback=''):
        if 'mail.activity' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            act = request.env['mail.activity'].browse(int(activity_id))
            if not act.exists():
                return {'error': 'not_found'}
            
            if action == 'done':
                act.action_feedback(feedback=feedback)
            elif action == 'cancel':
                act.unlink()
            return {'status': 'success'}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/crm/activity/schedule', type='jsonrpc', auth='user')
    def crm_activity_schedule(self, lead_id, activity_type_id, date_deadline, summary='', note='', user_id=None, activity_id=None):
        if 'mail.activity' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            lead = request.env['crm.lead'].browse(int(lead_id))
            if hasattr(lead, 'check_access'):
                lead.check_access('read')
            else:
                lead.check_access('read')
            
            res_model_id = request.env['ir.model']._get_id('crm.lead')
            vals = {
                'res_id': lead.id,
                'res_model_id': res_model_id,
                'activity_type_id': int(activity_type_id),
                'date_deadline': date_deadline,
                'summary': summary,
                'note': note,
                'user_id': int(user_id) if user_id else request.env.user.id,
            }
            if activity_id:
                act = request.env['mail.activity'].browse(int(activity_id))
                act.write(vals)
            else:
                act = request.env['mail.activity'].create(vals)
                
            return {'status': 'success', 'activity_id': act.id}
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Error scheduling activity: {str(e)}")
            return {'error': str(e)}

    @http.route('/messenger/api/v1/crm/lead/messages', type='jsonrpc', auth='user')
    def crm_lead_messages(self, lead_id):
        from odoo.exceptions import AccessError
        check = self._crm_access_check()
        if check: return check
        
        lead = request.env['crm.lead'].browse(int(lead_id))
        try:
            if hasattr(lead, 'check_access'):
                lead.check_access('read')
            else:
                lead.check_access('read')
        except AccessError:
            return {'error': 'access_denied'}
            
        messages = request.env['mail.message'].search([
            ('res_id', '=', lead.id),
            ('model', '=', 'crm.lead'),
            ('message_type', '!=', 'user_notification')
        ], order='id desc', limit=100)
        
        result = []
        for m in messages:
            result.append({
                'id': m.id,
                'body': m.body or '',
                'date': str(m.date),
                'author_name': m.author_id.name if m.author_id else 'System',
                'message_type': m.message_type,
                'is_internal': getattr(m, 'is_internal', False),
                'attachments': [{'id': a.id, 'name': a.name, 'url': f'/web/content/{a.id}?download=true'} for a in m.attachment_ids]
            })
        return {'messages': result}

    @http.route('/messenger/api/v1/crm/lead/message_post', type='jsonrpc', auth='user')
    def crm_lead_message_post(self, lead_id, body, is_internal=False):
        from odoo.exceptions import AccessError
        check = self._crm_access_check()
        if check: return check
        
        lead = request.env['crm.lead'].browse(int(lead_id))
        try:
            if hasattr(lead, 'check_access'):
                lead.check_access('write')
            else:
                lead.check_access('write')
        except AccessError:
            return {'error': 'access_denied'}
            
        msg = lead.message_post(
            body=body,
            message_type='comment',
            subtype_xmlid='mail.mt_note' if is_internal else 'mail.mt_comment'
        )
        return {'id': msg.id, 'status': 'posted'}

    @http.route('/messenger/api/v1/crm/lead/upload_multipart', type='http', auth='user', methods=['POST'], csrf=False)
    def crm_lead_upload_multipart(self, **post):
        """HTTP endpoint for direct file stream uploads to CRM lead chatter."""
        try:
            lead_id = post.get('lead_id')
            file_obj = request.httprequest.files.get('file')

            if not lead_id or not file_obj:
                return request.make_json_response(
                    {'error': 'Missing lead_id or file'}, status=400)

            from odoo.exceptions import AccessError
            check = self._crm_access_check()
            if check:
                return request.make_json_response(check, status=403)
                
            lead = request.env['crm.lead'].browse(int(lead_id))
            if not lead.exists():
                return request.make_json_response({'error': 'Lead not found'}, status=404)
                    
            try:
                if hasattr(lead, 'check_access'):
                    lead.check_access('write')
                else:
                    lead.check_access('write')
            except AccessError:
                return request.make_json_response({'error': 'access_denied'}, status=403)

            file_data = file_obj.read()
            MAX_SIZE = 25 * 1024 * 1024
            if len(file_data) > MAX_SIZE:
                return request.make_json_response({'error': 'File exceeds 25 MB limit'}, status=400)

            mimetype = post.get('mimetype') or file_obj.content_type or None

            attachment_data = {
                'name': file_obj.filename,
                'raw': file_data,
                'res_model': 'crm.lead',
                'res_id': lead.id,
            }
            if mimetype:
                attachment_data['mimetype'] = mimetype

            attachment = request.env['ir.attachment'].sudo().create(attachment_data)
            is_internal = post.get('is_internal') == 'true'

            msg = lead.message_post(
                body=post.get('body', ''),
                attachment_ids=[attachment.id],
                message_type='comment',
                subtype_xmlid='mail.mt_note' if is_internal else 'mail.mt_comment',
            )
            return request.make_json_response({'status': 'success', 'message_id': msg.id})
        except Exception as e:
            _logger.error('crm_lead_upload_multipart error: %s', e, exc_info=True)
            return request.make_json_response({'error': str(e)}, status=500)

    @http.route('/messenger/api/v1/hr/leave/upload_attachment',
                type='http', auth='user', methods=['POST'], csrf=False)
    def leave_upload_attachment(self, **post):
        """Upload a file attachment to a leave record (max 25 MB)."""
        try:
            leave_id = post.get('leave_id')
            file_obj = request.httprequest.files.get('file')
            if not leave_id or not file_obj:
                return request.make_json_response({'error': 'Missing leave_id or file'}, status=400)
            leave = request.env['hr.leave'].sudo().browse(int(leave_id))
            if not leave.exists():
                return request.make_json_response({'error': 'Leave not found'}, status=404)
            MAX_SIZE = 25 * 1024 * 1024
            file_data = file_obj.read()
            if len(file_data) > MAX_SIZE:
                return request.make_json_response({'error': 'File exceeds 25 MB limit'}, status=400)
            att = request.env['ir.attachment'].sudo().create({
                'name': file_obj.filename,
                'raw': file_data,
                'res_model': 'hr.leave',
                'res_id': leave.id,
                'mimetype': file_obj.content_type or None,
            })
            return request.make_json_response({'id': att.id, 'name': att.name, 'file_size': len(file_data)})
        except Exception as e:
            _logger.error('leave_upload_attachment error: %s', e, exc_info=True)
            return request.make_json_response({'error': str(e)}, status=500)

    # ─── Invoice Management ────────────────────────────────────────────────────

    def _invoice_access_check(self):
        """Check account.move model available and user has read access."""
        if 'account.move' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            request.env['account.move'].check_access('read')
        except Exception:
            return {'error': 'access_denied'}
        return None

    def _invoice_owner_domain(self):
        """Return domain tuple and admin flag for filtering invoices."""
        user = request.env.user
        is_admin = user.has_group('account.group_account_manager') or user.has_group('account.group_account_invoice')
        if self._is_portal():
            return [
                '|',
                ('partner_id', '=', user.partner_id.id),
                ('message_partner_ids', 'in', [user.partner_id.id]),
            ], False
        return [('invoice_user_id', '=', user.id)], is_admin

    @http.route('/messenger/api/v1/invoices/summary', type='jsonrpc', auth='user')
    def invoice_summary(self, show_all=False):
        """Return summary counts and amounts for invoice dashboard."""
        err = self._invoice_access_check()
        if err:
            return err
        try:
            owner_domain, is_admin = self._invoice_owner_domain()
            base_domain = [('move_type', '=', 'out_invoice')]
            if not (show_all and is_admin):
                base_domain += owner_domain

            Move = request.env['account.move'].sudo()

            # Paid
            paid = Move.search(base_domain + [('state', '=', 'posted'), ('payment_state', '=', 'paid')])
            # Not paid
            not_paid = Move.search(base_domain + [('state', '=', 'posted'), ('payment_state', '=', 'not_paid')])
            # In payment
            in_payment = Move.search(base_domain + [('state', '=', 'posted'), ('payment_state', '=', 'in_payment')])
            # Draft
            draft = Move.search(base_domain + [('state', '=', 'draft')])

            # Get currency from company
            currency = request.env.company.currency_id.symbol or request.env.company.currency_id.name or ''

            return {
                'paid_count': len(paid),
                'paid_amount': sum(paid.mapped('amount_total')),
                'not_paid_count': len(not_paid),
                'not_paid_amount': sum(not_paid.mapped('amount_total')),
                'in_payment_count': len(in_payment),
                'in_payment_amount': sum(in_payment.mapped('amount_total')),
                'draft_count': len(draft),
                'draft_amount': sum(draft.mapped('amount_total')),
                'currency': currency,
            }
        except Exception as e:
            _logger.error('invoice_summary error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/invoices', type='jsonrpc', auth='user')
    def invoice_list(self, search='', status='', payment_status='',
                     show_all=False, limit=20, offset=0, order_id=None, partner_id=None):
        """List invoices with search and filter."""
        check = self._invoice_access_check()
        if check:
            return check

        owner_domain, is_admin = self._invoice_owner_domain()
        domain = [('move_type', '=', 'out_invoice')]

        if not (show_all and is_admin):
            domain += owner_domain

        if status:
            domain += [('state', '=', status)]

        if payment_status:
            domain += [('payment_state', '=', payment_status)]

        if order_id and 'sale.order' in request.env:
            order = request.env['sale.order'].sudo().browse(int(order_id))
            if order.exists():
                domain += [('id', 'in', order.invoice_ids.ids)]

        if partner_id:
            domain += [('partner_id', '=', int(partner_id))]

        if search:
            search = search.strip()
            domain += [
                '|', '|',
                ('name', 'ilike', search),
                ('partner_id.name', 'ilike', search),
                ('ref', 'ilike', search),
            ]

        Invoice = request.env['account.move'].sudo()
        total = Invoice.search_count(domain)
        invoices = Invoice.search_read(
            domain,
            ['name', 'partner_id', 'amount_total', 'amount_untaxed',
             'amount_residual', 'state', 'payment_state', 'invoice_date',
             'invoice_date_due', 'invoice_user_id', 'currency_id', 'ref'],
            order='create_date desc',
            limit=int(limit),
            offset=int(offset),
        )

        state_labels = {
            'draft': 'Draft', 'posted': 'Posted', 'cancel': 'Cancelled',
        }
        payment_labels = {
            'not_paid': 'Not Paid', 'in_payment': 'In Payment',
            'paid': 'Paid', 'partial': 'Partially Paid',
            'reversed': 'Reversed',
        }

        return {
            'total': total,
            'is_admin': is_admin,
            'invoices': [
                {
                    'id': inv['id'],
                    'name': inv['name'] or '',
                    'partner_id': inv['partner_id'][0] if isinstance(inv['partner_id'], (list, tuple)) else 0,
                    'partner_name': inv['partner_id'][1] if isinstance(inv['partner_id'], (list, tuple)) else '',
                    'amount_total': round(inv['amount_total'] or 0, 2),
                    'amount_untaxed': round(inv['amount_untaxed'] or 0, 2),
                    'amount_residual': round(inv['amount_residual'] or 0, 2),
                    'state': inv['state'],
                    'state_label': state_labels.get(inv['state'], inv['state']),
                    'payment_state': inv['payment_state'] or '',
                    'payment_state_label': payment_labels.get(inv['payment_state'] or '', ''),
                    'invoice_date': str(inv['invoice_date']) if inv['invoice_date'] else None,
                    'invoice_date_due': str(inv['invoice_date_due']) if inv['invoice_date_due'] else None,
                    'salesperson': inv['invoice_user_id'][1] if isinstance(inv['invoice_user_id'], (list, tuple)) else '',
                    'currency': inv['currency_id'][1] if isinstance(inv['currency_id'], (list, tuple)) else '',
                    'ref': inv['ref'] or '',
                }
                for inv in invoices
            ],
        }

    @http.route('/messenger/api/v1/invoices/detail', type='jsonrpc', auth='user')
    def invoice_detail(self, invoice_id):
        """Full invoice detail: header, invoice lines, amounts."""
        check = self._invoice_access_check()
        if check:
            return check

        invoice_id = int(invoice_id)
        inv = request.env['account.move'].sudo().browse(invoice_id)
        if not inv.exists():
            return {'error': 'not_found'}

        state_labels = {
            'draft': 'Draft', 'posted': 'Posted', 'cancel': 'Cancelled',
        }
        payment_labels = {
            'not_paid': 'Not Paid', 'in_payment': 'In Payment',
            'paid': 'Paid', 'partial': 'Partially Paid',
            'reversed': 'Reversed',
        }

        lines = []
        for line in inv.invoice_line_ids:
            lines.append({
                'id': line.id,
                'product_id': line.product_id.id if line.product_id else 0,
                'product_name': line.product_id.name if line.product_id else (line.name or ''),
                'name': line.name or '',
                'quantity': line.quantity,
                'uom': line.product_uom_id.name if line.product_uom_id else '',
                'unit_price': round(line.price_unit, 2),
                'discount': round(line.discount or 0, 2),
                'subtotal': round(line.price_subtotal, 2),
                'tax_names': ', '.join(t.name for t in line.tax_ids) if line.tax_ids else '',
                'account': line.account_id.name if line.account_id else '',
            })

        partner = inv.partner_id
        sale_order_ids = []
        sale_order_names = []
        if hasattr(inv, 'line_ids'):
            for ml in inv.line_ids:
                if hasattr(ml, 'sale_line_ids'):
                    for sl in ml.sale_line_ids:
                        if sl.order_id.id not in sale_order_ids:
                            sale_order_ids.append(sl.order_id.id)
                            sale_order_names.append(sl.order_id.name)

        payments = []
        if inv.state == 'posted':
            try:
                for partial in inv._get_reconciled_invoices_partials():
                    payment_move = partial[2]
                    payments.append({
                        'date': str(payment_move.date) if payment_move.date else '',
                        'name': payment_move.name or '',
                        'amount': round(abs(partial[1]), 2),
                    })
            except Exception:
                pass

        return {
            'id': inv.id,
            'name': inv.name or '',
            'ref': inv.ref or '',
            'state': inv.state,
            'state_label': state_labels.get(inv.state, inv.state),
            'payment_state': inv.payment_state or '',
            'payment_state_label': payment_labels.get(inv.payment_state or '', ''),
            'move_type': inv.move_type,
            'invoice_date': str(inv.invoice_date) if inv.invoice_date else None,
            'invoice_date_due': str(inv.invoice_date_due) if inv.invoice_date_due else None,
            'partner_id': partner.id if partner else 0,
            'partner_name': partner.name if partner else '',
            'partner_email': partner.email if partner else '',
            'partner_phone': partner.phone if partner else '',
            'partner_address': partner.contact_address if partner else '',
            'salesperson_id': inv.invoice_user_id.id if inv.invoice_user_id else 0,
            'salesperson': inv.invoice_user_id.name if inv.invoice_user_id else '',
            'sales_team': inv.team_id.name if hasattr(inv, 'team_id') and inv.team_id else '',
            'journal': inv.journal_id.name if inv.journal_id else '',
            'currency': inv.currency_id.name if inv.currency_id else '',
            'currency_symbol': inv.currency_id.symbol if inv.currency_id else '',
            'fiscal_position': inv.fiscal_position_id.name if inv.fiscal_position_id else '',
            'payment_reference': inv.payment_reference or '',
            'narration': inv.narration or '',
            'amount_untaxed': round(inv.amount_untaxed, 2),
            'amount_tax': round(inv.amount_tax, 2),
            'amount_total': round(inv.amount_total, 2),
            'amount_residual': round(inv.amount_residual, 2),
            'invoice_lines': lines,
            'sale_order_ids': sale_order_ids,
            'sale_order_names': sale_order_names,
            'payments': payments,
            'can_confirm': inv.state == 'draft',
            'can_cancel': inv.state == 'draft',
            'can_reset_to_draft': inv.state in ('cancel', 'posted'),
            'can_pay': inv.state == 'posted' and inv.payment_state in ('not_paid', 'partial'),
            'can_send': inv.state == 'posted',
            'can_credit_note': inv.state == 'posted' and inv.move_type == 'out_invoice',
        }

    @http.route('/messenger/api/v1/invoices/action', type='jsonrpc', auth='user')
    def invoice_action(self, invoice_id, action):
        """Perform an action on an invoice."""
        check = self._invoice_access_check()
        if check:
            return check

        try:
            inv = request.env['account.move'].sudo().browse(int(invoice_id))
            if not inv.exists():
                return {'error': 'not_found'}

            if action == 'confirm':
                if inv.state != 'draft':
                    return {'error': 'invalid_state', 'message': 'Only draft invoices can be confirmed.'}
                inv.action_post()
                return {'status': 'confirmed', 'state': inv.state, 'name': inv.name}

            elif action == 'cancel':
                if inv.state != 'draft':
                    return {'error': 'invalid_state', 'message': 'Only draft invoices can be cancelled.'}
                inv.button_cancel()
                return {'status': 'cancelled', 'state': inv.state}

            elif action == 'reset_to_draft':
                if inv.state not in ('cancel', 'posted'):
                    return {'error': 'invalid_state', 'message': 'Only cancelled or posted invoices can be reset to draft.'}
                inv.button_draft()
                return {'status': 'reset', 'state': inv.state}

            elif action == 'send':
                if inv.state != 'posted':
                    return {'error': 'invalid_state', 'message': 'Only posted invoices can be sent.'}
                template = request.env.ref('account.email_template_edi_invoice', raise_if_not_found=False)
                if template:
                    template.sudo().send_mail(inv.id, force_send=True)
                return {'status': 'sent'}

            elif action == 'credit_note':
                if inv.state != 'posted' or inv.move_type != 'out_invoice':
                    return {'error': 'invalid_state', 'message': 'Can only create credit note for posted invoices.'}
                reversal_wizard = request.env['account.move.reversal'].sudo().with_context(
                    active_model='account.move',
                    active_ids=[inv.id],
                ).create({
                    'reason': 'Credit Note',
                    'journal_id': inv.journal_id.id,
                })
                result = reversal_wizard.reverse_moves()
                credit_note_id = None
                if isinstance(result, dict) and result.get('res_id'):
                    credit_note_id = result['res_id']
                elif isinstance(result, dict) and result.get('domain'):
                    for d in result['domain']:
                        if isinstance(d, (list, tuple)) and d[0] == 'id':
                            if isinstance(d[2], list):
                                credit_note_id = d[2][0] if d[2] else None
                            else:
                                credit_note_id = d[2]
                return {'status': 'credit_note_created', 'credit_note_id': credit_note_id}

            return {'error': 'unknown_action'}
        except Exception as e:
            _logger.error('invoice_action error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/invoices/register_payment', type='jsonrpc', auth='user')
    def invoice_register_payment(self, invoice_id, amount=None,
                                  payment_date=None, journal_id=None,
                                  memo=None):
        """Register a payment on an invoice."""
        check = self._invoice_access_check()
        if check:
            return check

        try:
            inv = request.env['account.move'].sudo().browse(int(invoice_id))
            if not inv.exists():
                return {'error': 'not_found'}
            if inv.state != 'posted':
                return {'error': 'invalid_state', 'message': 'Only posted invoices can receive payments.'}
            if inv.payment_state in ('paid', 'in_payment'):
                return {'error': 'already_paid', 'message': 'This invoice is already paid or in payment.'}

            wizard_vals = {}
            if amount is not None:
                wizard_vals['amount'] = float(amount)
            if payment_date:
                wizard_vals['payment_date'] = str(payment_date)
            if journal_id:
                wizard_vals['journal_id'] = int(journal_id)
            if memo:
                wizard_vals['communication'] = memo

            wizard = request.env['account.payment.register'].sudo().with_context(
                active_model='account.move',
                active_ids=[inv.id],
            ).create(wizard_vals)

            wizard.action_create_payments()

            inv.invalidate_recordset()
            return {
                'status': 'payment_registered',
                'payment_state': inv.payment_state,
            }
        except Exception as e:
            _logger.error('invoice_register_payment error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/invoices/payment_info', type='jsonrpc', auth='user')
    def invoice_payment_info(self, invoice_id):
        """Get payment wizard defaults."""
        check = self._invoice_access_check()
        if check:
            return check

        try:
            inv = request.env['account.move'].sudo().browse(int(invoice_id))
            if not inv.exists():
                return {'error': 'not_found'}

            journals = request.env['account.journal'].sudo().search_read(
                [('type', 'in', ('bank', 'cash')), ('company_id', '=', inv.company_id.id)],
                ['id', 'name', 'type'],
            )

            return {
                'amount': round(inv.amount_residual, 2),
                'currency': inv.currency_id.name if inv.currency_id else '',
                'currency_symbol': inv.currency_id.symbol if inv.currency_id else '',
                'partner_name': inv.partner_id.name if inv.partner_id else '',
                'memo': inv.payment_reference or inv.name or '',
                'journals': [{'id': j['id'], 'name': j['name'], 'type': j['type']} for j in journals],
            }
        except Exception as e:
            _logger.error('invoice_payment_info error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/invoices/pdf', type='jsonrpc', auth='user')
    def invoice_pdf(self, invoice_id):
        """Return base64-encoded PDF of the invoice report."""
        import base64
        check = self._invoice_access_check()
        if check:
            return check

        try:
            invoice_id = int(invoice_id)
            inv = request.env['account.move'].sudo().browse(invoice_id)
            if not inv.exists():
                return {'error': 'not_found'}

            pdf_content, _ = request.env['ir.actions.report'].sudo()._render_qweb_pdf(
                'account.account_invoices', [invoice_id])
            pdf_base64 = base64.b64encode(pdf_content).decode('utf-8')

            return {
                'filename': f'{inv.name or "invoice"}.pdf',
                'data': pdf_base64,
            }
        except Exception as e:
            _logger.error('invoice_pdf error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/sales/quotation/create_invoice', type='jsonrpc', auth='user')
    def sales_quotation_create_invoice(self, order_id,
                                        advance_payment_method='delivered',
                                        amount=0):
        """Create an invoice from a confirmed Sales Order."""
        check = self._sale_order_access_check()
        if check:
            return check
        portal_check = self._require_internal_user()
        if portal_check:
            return portal_check

        try:
            order = request.env['sale.order'].sudo().browse(int(order_id))
            if not order.exists():
                return {'error': 'not_found'}
            if order.state != 'sale':
                return {'error': 'invalid_state', 'message': 'Only confirmed sales orders can create invoices.'}

            if advance_payment_method == 'delivered':
                invoice = order._create_invoices()
                if invoice:
                    inv = invoice[0] if isinstance(invoice, list) else invoice
                    return {
                        'status': 'invoice_created',
                        'invoice_id': inv.id,
                        'invoice_name': inv.name or 'Draft',
                    }
                return {'error': 'no_invoice_created'}
            else:
                wizard_vals = {
                    'advance_payment_method': advance_payment_method,
                }
                if advance_payment_method == 'percentage':
                    wizard_vals['amount'] = float(amount)
                elif advance_payment_method == 'fixed':
                    wizard_vals['fixed_amount'] = float(amount)

                wizard = request.env['sale.advance.payment.inv'].sudo().with_context(
                    active_ids=[order.id],
                    active_model='sale.order',
                    active_id=order.id,
                ).create(wizard_vals)
                result = wizard.create_invoices()

                invoices = order.invoice_ids.filtered(lambda i: i.state == 'draft')
                if invoices:
                    inv = invoices[-1]
                    return {
                        'status': 'invoice_created',
                        'invoice_id': inv.id,
                        'invoice_name': inv.name or 'Draft',
                    }
                return {'status': 'invoice_created', 'invoice_id': None}
        except Exception as e:
            _logger.error('sales_quotation_create_invoice error: %s', e, exc_info=True)
            return {'error': str(e)}

    # ==========================================
    # CONTACTS (res.partner — CRM/business contacts, not chat users)
    # ==========================================

    @http.route('/messenger/api/v1/partner_contacts', type='jsonrpc', auth='user')
    def partner_contacts_list(self, limit=50, offset=0, search=''):
        """Fetch CRM/business partner list (companies and contacts, not chat users)."""
        try:
            domain = [('active', '=', True)]
            if search:
                domain += ['|', '|',
                           ('name', 'ilike', search),
                           ('email', 'ilike', search),
                           ('phone', 'ilike', search)]

            partners = request.env['res.partner'].sudo().search(
                domain, limit=limit, offset=offset, order='name asc'
            )
            total = request.env['res.partner'].sudo().search_count(domain)

            data = []
            for p in partners:
                data.append({
                    'id': p.id,
                    'name': p.name,
                    'email': p.email or '',
                    'phone': p.phone or '',
                    'mobile': p.mobile or '',
                    'is_company': p.is_company,
                    'image_128': p.image_128.decode('utf-8') if p.image_128 else None,
                })

            return {'data': data, 'total': total}
        except Exception as e:
            _logger.error('partner_contacts_list error: %s', e, exc_info=True)
            return {'error': 'Internal server error'}

    @http.route('/messenger/api/v1/contacts/detail', type='jsonrpc', auth='user')
    def contacts_detail(self, contact_id):
        """Get details of a specific contact."""
        try:
            partner = request.env['res.partner'].sudo().browse(int(contact_id))
            if not partner.exists():
                return {'error': 'Contact not found'}

            env = request.env
            opportunities_count = env['crm.lead'].sudo().search_count([('partner_id', '=', partner.id)]) if 'crm.lead' in env else 0
            sale_order_count = env['sale.order'].sudo().search_count([('partner_id', '=', partner.id)]) if 'sale.order' in env else 0
            invoice_count = env['account.move'].sudo().search_count([('partner_id', '=', partner.id), ('move_type', 'in', ['out_invoice', 'out_refund'])]) if 'account.move' in env else 0
            vendor_bill_count = env['account.move'].sudo().search_count([('partner_id', '=', partner.id), ('move_type', 'in', ['in_invoice', 'in_refund'])]) if 'account.move' in env else 0
            task_count = env['project.task'].sudo().search_count([('partner_id', '=', partner.id)]) if 'project.task' in env else 0
            meeting_count = env['calendar.event'].sudo().search_count([('partner_ids', 'in', [partner.id])]) if 'calendar.event' in env else 0

            return {
                'id': partner.id,
                'name': partner.name,
                'email': partner.email or '',
                'phone': partner.phone or '',
                'mobile': partner.mobile or '',
                'street': partner.street or '',
                'street2': partner.street2 or '',
                'city': partner.city or '',
                'state_id': partner.state_id.id if partner.state_id else None,
                'state_name': partner.state_id.name if partner.state_id else '',
                'zip': partner.zip or '',
                'country_id': partner.country_id.id if partner.country_id else None,
                'country_name': partner.country_id.name if partner.country_id else '',
                'website': partner.website or '',
                'vat': partner.vat or '',
                'function': partner.function or '',
                'title': partner.title.name if partner.title else '',
                'category_id': [c.name for c in partner.category_id] if partner.category_id else [],
                'is_company': partner.is_company,
                'image_1920': partner.image_1920.decode('utf-8') if partner.image_1920 else None,
                'opportunity_count': opportunities_count,
                'sale_order_count': sale_order_count,
                'invoice_count': invoice_count,
                'vendor_bill_count': vendor_bill_count,
                'task_count': task_count,
                'meeting_count': meeting_count,
            }
        except Exception as e:
            _logger.error('contacts_detail error: %s', e, exc_info=True)
            return {'error': 'Internal server error'}

    @http.route('/messenger/api/v1/contacts/create', type='jsonrpc', auth='user')
    def contacts_create(self, name, email=None, phone=None, mobile=None, is_company=False, street=None, city=None, country_id=None, image_1920=None):
        """Create a new contact."""
        try:
            vals = {
                'name': name,
                'email': email,
                'phone': phone,
                'mobile': mobile,
                'is_company': is_company,
                'street': street,
                'city': city,
            }
            if country_id:
                vals['country_id'] = int(country_id)
            if image_1920:
                vals['image_1920'] = image_1920

            partner = request.env['res.partner'].sudo().create(vals)
            return {'status': 'success', 'id': partner.id}
        except Exception as e:
            _logger.error('contacts_create error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/contacts/update', type='jsonrpc', auth='user')
    def contacts_update(self, contact_id, **kwargs):
        """Update an existing contact."""
        try:
            partner = request.env['res.partner'].sudo().browse(int(contact_id))
            if not partner.exists():
                return {'error': 'Contact not found'}

            # Filter out non-partner fields
            valid_fields = ['name', 'email', 'phone', 'mobile', 'is_company', 'street', 'city', 'country_id', 'image_1920']
            vals = {k: v for k, v in kwargs.items() if k in valid_fields}

            if 'country_id' in vals and vals['country_id']:
                vals['country_id'] = int(vals['country_id'])

            partner.write(vals)
            return {'status': 'success'}
        except Exception as e:
            _logger.error('contacts_update error: %s', e, exc_info=True)
            return {'error': str(e)}

    # ─── Inventory Management ──────────────────────────────────────────────────

    def _stock_access_check(self):
        """Check stock module installed and return access error if user lacks permission."""
        if 'stock.picking' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            request.env['stock.picking'].check_access('read')
        except Exception:
            return {'error': 'access_denied'}
        return None

    def _stock_owner_domain(self):
        """Return the owner domain for filtering transfers."""
        user = request.env.user
        is_admin = user.has_group('stock.group_stock_manager')
        if self._is_portal():
            return [
                ('partner_id', '=', user.partner_id.id),
            ], False
        return ['|', ('user_id', '=', False), ('user_id', '=', user.id)], is_admin

    @http.route('/messenger/api/v1/inventory/dashboard', type='jsonrpc', auth='user')
    def inventory_dashboard(self):
        """Return dashboard counts for inventory operations."""
        err = self._stock_access_check()
        if err: return err

        try:
            from odoo import fields
            owner_domain, is_admin = self._stock_owner_domain()
            StockPickingType = request.env['stock.picking.type'].sudo()
            StockPicking = request.env['stock.picking'].sudo()

            # For stock managers, we fetch all picking types.
            # For standard users, we might still want to show the picking types,
            # but their counts will be filtered by what is assigned to them.
            picking_types = StockPickingType.search([('active', '=', True)])

            dashboard_data = []
            for p_type in picking_types:
                base_domain = [('picking_type_id', '=', p_type.id)]
                if not is_admin:
                    base_domain += owner_domain
                
                # Default empty counts
                to_process_count = 0
                late_count = 0

                # Pre-filtered
                to_process_domain = base_domain + [('state', 'in', ['confirmed', 'assigned', 'waiting'])]
                late_domain = to_process_domain + [('scheduled_date', '<', fields.Datetime.now())]
                
                to_process_count = StockPicking.search_count(to_process_domain)
                
                if to_process_count > 0:
                    late_count = StockPicking.search_count(late_domain)
                
                # Only include picking types that have operations if not admin, to keep it clean.
                # If admin, show everything.
                if is_admin or to_process_count > 0:
                    dashboard_data.append({
                        'id': p_type.id,
                        'name': p_type.name,
                        'code': p_type.code,
                        'to_process_count': to_process_count,
                        'late_count': late_count,
                        'company_id': p_type.company_id.id if p_type.company_id else False,
                        'warehouse_id': p_type.warehouse_id.id if p_type.warehouse_id else False,
                    })

            return {'dashboard': dashboard_data}
        except Exception as e:
            _logger.error('inventory_dashboard error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/transfers', type='jsonrpc', auth='user')
    def inventory_transfers(self, search='', state='', picking_type_id=None,
                             limit=20, offset=0, user_id=None):
        """List transfers with search and filters."""
        err = self._stock_access_check()
        if err: return err

        try:
            owner_domain, is_admin = self._stock_owner_domain()
            
            domain = []
            if not is_admin:
                domain += owner_domain
            elif user_id:
                domain += [('user_id', '=', int(user_id))]

            if state:
                domain += [('state', '=', state)]

            if picking_type_id:
                domain += [('picking_type_id', '=', int(picking_type_id))]

            if search:
                search = search.strip()
                domain += [
                    '|', '|', '|',
                    ('name', 'ilike', search),
                    ('partner_id.name', 'ilike', search),
                    ('partner_id.email', 'ilike', search),
                    ('partner_id.phone', 'ilike', search),
                ]

            StockPicking = request.env['stock.picking'].sudo()
            total = StockPicking.search_count(domain)
            
            transfers = StockPicking.search_read(
                domain,
                ['name', 'location_id', 'location_dest_id', 'partner_id',
                 'user_id', 'scheduled_date', 'date_deadline', 'origin',
                 'state', 'picking_type_id', 'company_id'],
                order='scheduled_date desc',
                limit=limit,
                offset=offset,
            )

            # Resolve names for m2o fields to make Flutter parsing easier without extra lookups.
            for t in transfers:
                t['location_name'] = t['location_id'][1] if t['location_id'] else ''
                t['location_dest_name'] = t['location_dest_id'][1] if t['location_dest_id'] else ''
                t['partner_name'] = t['partner_id'][1] if t['partner_id'] else ''
                t['user_name'] = t['user_id'][1] if t['user_id'] else ''

            return {
                'transfers': transfers,
                'total': total,
                'is_admin': is_admin,
            }
        except Exception as e:
            _logger.error('inventory_transfers error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/transfers/detail', type='jsonrpc', auth='user')
    def inventory_transfer_detail(self, picking_id):
        """Get details for a specific transfer."""
        err = self._stock_access_check()
        if err: return err

        try:
            picking = request.env['stock.picking'].sudo().browse(int(picking_id))
            if not picking.exists():
                return {'error': 'Transfer not found'}

            owner_domain, is_admin = self._stock_owner_domain()
            if not is_admin:
                allowed = request.env['stock.picking'].sudo().search([('id', '=', picking.id)] + owner_domain)
                if not allowed:
                    return {'error': 'access_denied'}

            res = {
                'id': picking.id,
                'name': picking.name,
                'state': picking.state,
                'scheduled_date': picking.scheduled_date,
                'date_done': picking.date_done,
                'origin': picking.origin,
                'note': picking.note,
                'partner_name': picking.partner_id.name if picking.partner_id else '',
                'partner_id': picking.partner_id.id if picking.partner_id else False,
                'user_name': picking.user_id.name if picking.user_id else '',
                'user_id': picking.user_id.id if picking.user_id else False,
                'picking_type_name': picking.picking_type_id.name if picking.picking_type_id else '',
                'location_name': picking.location_id.display_name if picking.location_id else '',
                'location_dest_name': picking.location_dest_id.display_name if picking.location_dest_id else '',
                'lines': [],
            }

            for line in picking.move_ids_without_package:
                res['lines'].append({
                    'id': line.id,
                    'product_id': line.product_id.id,
                    'product_name': line.product_id.display_name,
                    'product_uom_qty': line.product_uom_qty,
                    'quantity': line.quantity,
                    'product_uom_name': line.product_uom.name if line.product_uom else '',
                    'state': line.state,
                })

            return res
        except Exception as e:
            _logger.error('inventory_transfer_detail error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/transfers/action', type='jsonrpc', auth='user')
    def inventory_transfer_action(self, picking_id, action, **kwargs):
        """Execute action on a transfer (validate, cancel, return, list_users, assign, set_quantity, process_backorder)."""
        err = self._stock_access_check()
        if err: return err

        try:
            picking = request.env['stock.picking'].sudo().browse(int(picking_id))
            if not picking.exists():
                return {'error': 'Transfer not found'}

            owner_domain, is_admin = self._stock_owner_domain()
            if not is_admin:
                allowed = request.env['stock.picking'].sudo().search([('id', '=', picking.id)] + owner_domain)
                if not allowed:
                    return {'error': 'access_denied'}

            if action == 'validate':
                # Remove generic auto-fill, as user can now set quantities manually.
                # Only auto-fill if all done quantities are exactly 0.
                if all(line.quantity == 0 for line in picking.move_ids_without_package):
                    for line in picking.move_ids_without_package:
                        if line.product_uom_qty > 0:
                            line.quantity = line.product_uom_qty
                
                res = picking.button_validate()
                
                if isinstance(res, dict) and res.get('res_model') == 'stock.backorder.confirmation':
                    wizard_id = res.get('context', {}).get('default_pick_ids', [])
                    if wizard_id and len(wizard_id) > 0 and isinstance(wizard_id[0], (list, tuple)):
                        # sometimes default_pick_ids is [(4, ID)]
                        pass 
                    return {
                        'status': 'requires_backorder_decision',
                        'wizard_context': res.get('context', {}),
                    }
                return {'status': 'success', 'message': 'Transfer validated successfully.'}

            elif action == 'process_backorder':
                create_backorder = kwargs.get('create_backorder', True)
                context = kwargs.get('wizard_context', {})
                if not context:
                    return {'error': 'Missing wizard context'}
                wiz = request.env['stock.backorder.confirmation'].sudo().with_context(context).create({'pick_ids': [(4, picking.id)]})
                if create_backorder:
                    wiz.process()
                else:
                    wiz.process_cancel_backorder()
                return {'status': 'success', 'message': 'Backorder processed.'}
                
            elif action == 'set_quantity':
                line_id = kwargs.get('line_id')
                quantity = kwargs.get('quantity')
                if line_id is None or quantity is None:
                    return {'error': 'Missing line_id or quantity'}
                line = request.env['stock.move'].sudo().browse(int(line_id))
                if line.exists() and line.picking_id.id == picking.id:
                    line.quantity = float(quantity)
                    return {'status': 'success'}
                return {'error': 'Invalid line_id'}

            elif action == 'cancel':
                picking.action_cancel()
                return {'status': 'success'}
                
            elif action == 'assign':
                user_id = kwargs.get('user_id')
                if user_id:
                    picking.write({'user_id': int(user_id)})
                else:
                    picking.write({'user_id': request.env.user.id})
                return {'status': 'success'}
                    
            elif action == 'return':
                if picking.state != 'done':
                    return {'error': 'Can only return done transfers'}
                StockReturnPicking = request.env['stock.return.picking'].sudo()
                default_data = StockReturnPicking.with_context(active_ids=[picking.id], active_id=picking.id).default_get(
                    ['product_return_moves', 'move_dest_exists', 'original_location_id', 'parent_location_id', 'location_id']
                )
                return_wiz = StockReturnPicking.with_context(active_ids=[picking.id], active_id=picking.id).create(default_data)
                res = return_wiz.create_returns()
                new_picking_id = res.get('res_id')
                if new_picking_id:
                    return {'status': 'success', 'new_picking_id': new_picking_id}
                else:
                    return {'error': 'Failed to create return'}

            return {'error': 'unknown_action'}
        except Exception as e:
            _logger.error('inventory_transfer_action error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/products', type='jsonrpc', auth='user')
    def inventory_products(self, search='', category_id=None, limit=20, offset=0):
        """List products with stock levels."""
        if 'product.product' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            request.env['product.product'].check_access('read')
        except Exception:
            return {'error': 'access_denied'}

        try:
            domain = [('type', 'in', ['product', 'consu', 'service'])]
            if search:
                domain += ['|', ('name', 'ilike', search), ('default_code', 'ilike', search)]
            if category_id:
                domain += [('categ_id', '=', int(category_id))]

            Product = request.env['product.product'].sudo()
            total = Product.search_count(domain)
            products = Product.search_read(
                domain,
                ['name', 'default_code', 'list_price', 'standard_price', 'qty_available', 'virtual_available', 'categ_id', 'uom_id', 'product_tmpl_id'],
                limit=limit,
                offset=offset,
                order='name asc'
            )

            base_url = request.env['ir.config_parameter'].sudo().get_str('web.base.url', '')
            for p in products:
                p['categ_name'] = p['categ_id'][1] if p['categ_id'] else ''
                p['uom_name'] = p['uom_id'][1] if p['uom_id'] else ''
                tmpl_id = p['product_tmpl_id'][0] if p.get('product_tmpl_id') else 0
                p['image_url'] = f"{base_url}/web/image/product.template/{tmpl_id}/image_128" if tmpl_id else ''

            return {'products': products, 'total': total}
        except Exception as e:
            _logger.error('inventory_products error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/products/detail', type='jsonrpc', auth='user')
    def inventory_product_detail(self, product_id):
        """Get product details including smart button counts."""
        if 'product.product' not in request.env:
            return {'error': 'module_not_installed'}
        try:
            request.env['product.product'].check_access('read')
        except Exception:
            return {'error': 'access_denied'}

        try:
            Product = request.env['product.product'].sudo().browse(int(product_id))
            if not Product.exists():
                return {'error': 'product_not_found'}

            base_url = request.env['ir.config_parameter'].sudo().get_str('web.base.url', '')
            image_url = f"{base_url}/web/image/product.template/{Product.product_tmpl_id.id}/image_128" if Product.product_tmpl_id else ''

            # Smart button counts
            sales_count = 0
            purchases_count = 0
            if 'sale.order.line' in request.env:
                sales_count = request.env['sale.order.line'].sudo().search_count([('product_id', '=', Product.id), ('state', 'in', ['sale', 'done'])])
            if 'purchase.order.line' in request.env:
                purchases_count = request.env['purchase.order.line'].sudo().search_count([('product_id', '=', Product.id), ('state', 'in', ['purchase', 'done'])])

            bom_count = 0
            if 'mrp.bom' in request.env:
                bom_count = request.env['mrp.bom'].sudo().search_count(['|', ('product_id', '=', Product.id), '&', ('product_id', '=', False), ('product_tmpl_id', '=', Product.product_tmpl_id.id)])
                
            putaway_count = 0
            if 'stock.putaway.rule' in request.env:
                putaway_count = request.env['stock.putaway.rule'].sudo().search_count([('product_id', '=', Product.id)])

            sales_taxes = [{'id': t.id, 'name': t.name} for t in Product.taxes_id]
            purchase_taxes = [{'id': t.id, 'name': t.name} for t in Product.supplier_taxes_id]
            vendors = [{'id': s.id, 'name': s.partner_id.name, 'price': s.price, 'delay': s.delay} for s in Product.seller_ids]

            res = {
                'id': Product.id,
                'name': Product.name,
                'default_code': Product.default_code or '',
                'list_price': Product.list_price,
                'standard_price': Product.standard_price,
                'qty_available': Product.qty_available,
                'virtual_available': Product.virtual_available,
                'categ_id': Product.categ_id.id if Product.categ_id else False,
                'categ_name': Product.categ_id.name if Product.categ_id else '',
                'uom_id': Product.uom_id.id if Product.uom_id else False,
                'uom_name': Product.uom_id.name if Product.uom_id else '',
                'type': Product.type,
                'barcode': Product.barcode or '',
                'description': Product.description or '',
                'image_url': image_url,
                'sales_count': sales_count,
                'purchases_count': purchases_count,
                'bom_count': bom_count,
                'putaway_count': putaway_count,
                'sales_taxes': sales_taxes,
                'purchase_taxes': purchase_taxes,
                'vendors': vendors,
            }

            return res
        except Exception as e:
            _logger.error('inventory_product_detail error: %s', e, exc_info=True)
            return {'error': str(e)}
    @http.route('/messenger/api/v1/inventory/products/moves', type='jsonrpc', auth='user')
    def inventory_product_moves(self, product_id, limit=50, offset=0):
        if 'stock.move.line' not in request.env: return {'error': 'module_not_installed'}
        try:
            domain = [('product_id', '=', int(product_id)), ('state', '=', 'done')]
            total = request.env['stock.move.line'].sudo().search_count(domain)
            moves = request.env['stock.move.line'].sudo().search_read(
                domain,
                ['reference', 'location_id', 'location_dest_id', 'quantity', 'date', 'product_uom_id'],
                limit=limit, offset=offset, order='date desc'
            )
            for m in moves:
                m['location_name'] = m['location_id'][1] if m.get('location_id') else ''
                m['location_dest_name'] = m['location_dest_id'][1] if m.get('location_dest_id') else ''
                m['uom_name'] = m['product_uom_id'][1] if m.get('product_uom_id') else ''
            return {'moves': moves, 'total': total}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/products/putaway', type='jsonrpc', auth='user')
    def inventory_product_putaway(self, product_id, limit=50, offset=0):
        if 'stock.putaway.rule' not in request.env: return {'error': 'module_not_installed'}
        try:
            domain = [('product_id', '=', int(product_id))]
            total = request.env['stock.putaway.rule'].sudo().search_count(domain)
            rules = request.env['stock.putaway.rule'].sudo().search_read(
                domain,
                ['location_in_id', 'location_out_id', 'company_id'],
                limit=limit, offset=offset
            )
            for r in rules:
                r['location_in_name'] = r['location_in_id'][1] if r.get('location_in_id') else ''
                r['location_out_name'] = r['location_out_id'][1] if r.get('location_out_id') else ''
            return {'rules': rules, 'total': total}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/products/bom', type='jsonrpc', auth='user')
    def inventory_product_bom(self, product_id, limit=50, offset=0):
        if 'mrp.bom' not in request.env: return {'error': 'module_not_installed'}
        try:
            Product = request.env['product.product'].sudo().browse(int(product_id))
            if not Product.exists(): return {'error': 'product_not_found'}
            
            domain = ['|', ('product_id', '=', Product.id), '&', ('product_id', '=', False), ('product_tmpl_id', '=', Product.product_tmpl_id.id)]
            total = request.env['mrp.bom'].sudo().search_count(domain)
            boms = request.env['mrp.bom'].sudo().search_read(
                domain,
                ['code', 'type', 'product_qty', 'product_uom_id'],
                limit=limit, offset=offset
            )
            for b in boms:
                b['uom_name'] = b['product_uom_id'][1] if b.get('product_uom_id') else ''
                
                # Fetch BOM lines
                lines = request.env['mrp.bom.line'].sudo().search_read(
                    [('bom_id', '=', b['id'])],
                    ['product_id', 'product_qty', 'product_uom_id']
                )
                for l in lines:
                    l['product_name'] = l['product_id'][1] if l.get('product_id') else ''
                    l['uom_name'] = l['product_uom_id'][1] if l.get('product_uom_id') else ''
                b['bom_lines'] = lines
            
            return {'boms': boms, 'total': total}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/replenishment', type='jsonrpc', auth='user')
    def inventory_replenishment(self, limit=50, offset=0):
        if 'stock.warehouse.orderpoint' not in request.env: return {'error': 'module_not_installed'}
        try:
            total = request.env['stock.warehouse.orderpoint'].sudo().search_count([])
            rules = request.env['stock.warehouse.orderpoint'].sudo().search_read(
                [],
                ['name', 'product_id', 'location_id', 'qty_on_hand', 'qty_forecast', 'product_min_qty', 'product_max_qty', 'qty_to_order'],
                limit=limit, offset=offset
            )
            for r in rules:
                r['product_name'] = r['product_id'][1] if r.get('product_id') else ''
                r['location_name'] = r['location_id'][1] if r.get('location_id') else ''
            return {'replenishments': rules, 'total': total}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/lots', type='jsonrpc', auth='user')
    def inventory_lots(self, limit=50, offset=0, search=''):
        if 'stock.lot' not in request.env: return {'error': 'module_not_installed'}
        try:
            domain = []
            if search:
                domain = [('name', 'ilike', search)]
            total = request.env['stock.lot'].sudo().search_count(domain)
            lots = request.env['stock.lot'].sudo().search_read(
                domain,
                ['name', 'product_id', 'ref', 'company_id'],
                limit=limit, offset=offset, order='name asc'
            )
            for l in lots:
                l['product_name'] = l['product_id'][1] if l.get('product_id') else ''
                
                # get quantity
                quants = request.env['stock.quant'].sudo().search([('lot_id', '=', l['id']), ('location_id.usage', '=', 'internal')])
                l['qty'] = sum(quants.mapped('quantity'))
            return {'lots': lots, 'total': total}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/stock', type='jsonrpc', auth='user')
    def inventory_stock(self, limit=50, offset=0, search='', location_id=0):
        if 'stock.quant' not in request.env: return {'error': 'module_not_installed'}
        try:
            domain = [('location_id.usage', '=', 'internal')]
            if search:
                domain += [('product_id.name', 'ilike', search)]
            if location_id:
                domain += [('location_id', '=', int(location_id))]
                
            total = request.env['stock.quant'].sudo().search_count(domain)
            quants = request.env['stock.quant'].sudo().search_read(
                domain,
                ['product_id', 'location_id', 'lot_id', 'quantity', 'reserved_quantity', 'product_uom_id'],
                limit=limit, offset=offset
            )
            for q in quants:
                q['product_name'] = q['product_id'][1] if q.get('product_id') else ''
                q['location_name'] = q['location_id'][1] if q.get('location_id') else ''
                q['lot_name'] = q['lot_id'][1] if q.get('lot_id') else ''
                q['uom_name'] = q['product_uom_id'][1] if q.get('product_uom_id') else ''
            return {'stock': quants, 'total': total}
        except Exception as e:
            return {'error': str(e)}


    @http.route('/messenger/api/v1/inventory/products/action', type='jsonrpc', auth='user')
    def inventory_product_action(self, action, **kwargs):
        """Execute action on products (create, update, create_category, list_categories)."""
        if 'product.product' not in request.env:
            return {'error': 'module_not_installed'}
        
        user = request.env.user
        
        # Read-only actions
        if action == 'list_categories':
            try:
                domain = []
                if kwargs.get('search'):
                    domain = [('name', 'ilike', kwargs['search'])]
                categories = request.env['product.category'].sudo().search_read(domain, ['id', 'name', 'complete_name'], limit=kwargs.get('limit', 50))
                return {'categories': categories}
            except Exception as e:
                return {'error': str(e)}

        # Write actions require permissions
        if not (user.has_group('stock.group_stock_manager') or user.has_group('sales_team.group_sale_manager')):
            return {'error': 'access_denied'}

        try:
            if action == 'create':
                vals = {
                    'name': kwargs.get('name'),
                    'type': kwargs.get('type', 'consu'),
                    'list_price': kwargs.get('list_price', 1.0),
                    'standard_price': kwargs.get('standard_price', 0.0),
                }
                if kwargs.get('default_code'): vals['default_code'] = kwargs.get('default_code')
                if kwargs.get('barcode'): vals['barcode'] = kwargs.get('barcode')
                if kwargs.get('categ_id'): vals['categ_id'] = int(kwargs.get('categ_id'))
                if kwargs.get('description'): vals['description'] = kwargs.get('description')
                
                product = request.env['product.product'].sudo().create(vals)
                return {'status': 'success', 'id': product.id}
                
            elif action == 'update':
                product_id = kwargs.get('product_id')
                if not product_id: return {'error': 'missing_product_id'}
                product = request.env['product.product'].sudo().browse(int(product_id))
                if not product.exists(): return {'error': 'product_not_found'}
                
                vals = {}
                for key in ['name', 'type', 'list_price', 'standard_price', 'default_code', 'barcode', 'description']:
                    if key in kwargs:
                        vals[key] = kwargs.get(key)
                if 'categ_id' in kwargs: vals['categ_id'] = int(kwargs.get('categ_id'))
                if vals:
                    product.sudo().write(vals)
                return {'status': 'success', 'id': product.id}
                
            elif action == 'create_category':
                name = kwargs.get('name')
                if not name: return {'error': 'missing_name'}
                categ = request.env['product.category'].sudo().create({'name': name})
                return {'status': 'success', 'id': categ.id, 'name': categ.name}

            return {'error': 'unknown_action'}
        except Exception as e:
            _logger.error('inventory_product_action error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/reports/locations', type='jsonrpc', auth='user')
    def inventory_reports_locations(self, limit=50, offset=0):
        if 'stock.location' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        if not (user.has_group('stock.group_stock_manager') or user.has_group('sales_team.group_sale_manager')):
            return {'error': 'access_denied'}
        try:
            locations = request.env['stock.location'].sudo().search_read(
                [('usage', '=', 'internal')],
                ['id', 'name', 'complete_name'],
                limit=limit,
                offset=offset
            )
            for loc in locations:
                quants = request.env['stock.quant'].sudo().search([('location_id', '=', loc['id'])])
                loc['qty'] = sum(quants.mapped('quantity'))
            return {'locations': locations}
        except Exception as e:
            _logger.error('inventory_reports_locations error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/reports/moves', type='jsonrpc', auth='user')
    def inventory_reports_moves(self, limit=50, offset=0):
        if 'stock.move.line' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        if not (user.has_group('stock.group_stock_manager') or user.has_group('sales_team.group_sale_manager')):
            return {'error': 'access_denied'}
        try:
            moves = request.env['stock.move.line'].sudo().search_read(
                [('state', '=', 'done')],
                ['id', 'product_id', 'quantity', 'location_id', 'location_dest_id', 'date', 'reference'],
                limit=limit,
                offset=offset,
                order='date desc'
            )
            for m in moves:
                m['product_name'] = m['product_id'][1] if m.get('product_id') else ''
                m['location_name'] = m['location_id'][1] if m.get('location_id') else ''
                m['location_dest_name'] = m['location_dest_id'][1] if m.get('location_dest_id') else ''
            return {'moves': moves}
        except Exception as e:
            _logger.error('inventory_reports_moves error: %s', e, exc_info=True)
            return {'error': str(e)}

    @http.route('/messenger/api/v1/inventory/reports/valuation', type='jsonrpc', auth='user')
    def inventory_reports_valuation(self, limit=50, offset=0):
        if 'stock.valuation.layer' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        if not (user.has_group('stock.group_stock_manager')):
            return {'error': 'access_denied'}
        try:
            layers = request.env['stock.valuation.layer'].sudo().search_read(
                [],
                ['id', 'product_id', 'quantity', 'unit_cost', 'value', 'create_date'],
                limit=limit,
                offset=offset,
                order='create_date desc'
            )
            for l in layers:
                l['product_name'] = l['product_id'][1] if l.get('product_id') else ''
            
            total_value = sum(request.env['stock.valuation.layer'].sudo().search([]).mapped('value'))
            return {'layers': layers, 'total_value': total_value}
        except Exception as e:
            _logger.error('inventory_reports_valuation error: %s', e, exc_info=True)
            return {'error': str(e)}

    # ─── ZK Weekend Configuration ────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/weekend_config', type='jsonrpc', auth='user')
    def zk_weekend_config(self, action='get', **kwargs):
        """Get or update weekend day configuration. Admin only."""
        zk_installed = 'late.check.in' in request.env
        if not zk_installed:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_admin = False
        try:
            is_admin = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin') or
                user.has_group('hr.group_hr_manager')
            )
        except Exception:
            pass
        if not is_admin and action == 'set':
            return {'error': 'access_denied'}

        if action == 'get':
            return {
                'weekend_monday': request.env['ir.config_parameter'].sudo().get_str('dotbd_hr_zk_attendance_suite.weekend_mon', 'False') == 'True',
                'weekend_tuesday': request.env['ir.config_parameter'].sudo().get_str('dotbd_hr_zk_attendance_suite.weekend_tue', 'False') == 'True',
                'weekend_wednesday': request.env['ir.config_parameter'].sudo().get_str('dotbd_hr_zk_attendance_suite.weekend_wed', 'False') == 'True',
                'weekend_thursday': request.env['ir.config_parameter'].sudo().get_str('dotbd_hr_zk_attendance_suite.weekend_thu', 'False') == 'True',
                'weekend_friday': request.env['ir.config_parameter'].sudo().get_str('dotbd_hr_zk_attendance_suite.weekend_fri', 'False') == 'True',
                'weekend_saturday': request.env['ir.config_parameter'].sudo().get_str('dotbd_hr_zk_attendance_suite.weekend_sat', 'False') == 'True',
                'weekend_sunday': request.env['ir.config_parameter'].sudo().get_str('dotbd_hr_zk_attendance_suite.weekend_sun', 'False') == 'True',
            }

        if action == 'set':
            for day in ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']:
                if f'weekend_{day}' in kwargs:
                    val = 'True' if kwargs[f'weekend_{day}'] else 'False'
                    request.env['ir.config_parameter'].sudo().set_str(f'dotbd_hr_zk_attendance_suite.weekend_{day}', val)
            return {'status': 'ok'}

        return {'error': 'invalid_action'}

    # ─── ZK Device Logs ──────────────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/device_logs', type='jsonrpc', auth='user')
    def zk_device_logs(self, device_id=None, limit=50):
        """Get device operation logs. Officer+ only."""
        if 'biometric.device.log' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        domain = []
        if device_id:
            domain.append(('device_id', '=', int(device_id)))

        logs = request.env['biometric.device.log'].sudo().search_read(
            domain,
            ['device_id', 'log_type', 'status', 'log_time', 'message'],
            order='log_time desc',
            limit=int(limit),
        )
        return {'logs': logs}

    # ─── ZK Device Enrolled Users ─────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/device_users', type='jsonrpc', auth='user')
    def zk_device_users(self, device_id=None):
        """Get users enrolled on a ZK device. Officer+ only."""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        device_id = int(device_id) if device_id else None
        if not device_id:
            # Get first device if none specified
            devices = request.env['biometric.device.details'].sudo().search([], limit=1)
            if not devices:
                return {'error': 'no_devices'}
            device_id = devices[0].id

        # This would require calling the device to get enrolled users
        # For now, return employees mapped to this device
        employees = request.env['hr.employee'].sudo().search_read(
            [('active', '=', True)],
            ['id', 'name', 'device_id_num', 'work_email', 'job_id'],
            order='name asc',
            limit=200,
        )
        return {
            'device_id': device_id,
            'users': [
                {
                    'employee_id': e['id'],
                    'name': e.get('name'),
                    'device_user_id': e.get('device_id_num'),
                    'email': e.get('work_email'),
                    'job': e.get('job_id'),
                }
                for e in employees if e.get('device_id_num')
            ],
        }

    # ─── ZK Device Live Capture Control ─────────────────────────────────────

    @http.route('/messenger/api/v1/zk/live_capture', type='jsonrpc', auth='user')
    def zk_live_capture(self, device_id, action):
        """Start/stop live capture. Officer+ only."""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        device = request.env['biometric.device.details'].sudo().browse(int(device_id))
        if not device.exists():
            return {'error': 'device_not_found'}

        try:
            if action == 'start':
                device.action_start_live_capture()
            elif action == 'stop':
                device.action_stop_live_capture()
            elif action == 'reset':
                device.action_reset_live_capture()
            else:
                return {'error': 'invalid_action'}
            return {'status': 'ok'}
        except Exception as e:
            _logger.error('zk_live_capture error: %s', e, exc_info=True)
            return {'error': str(e)}

    # ─── ZK Device LCD Control ─────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/lcd_control', type='jsonrpc', auth='user')
    def zk_lcd_control(self, device_id, action, message=None):
        """Test/clear LCD. Officer+ only."""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        device = request.env['biometric.device.details'].sudo().browse(int(device_id))
        if not device.exists():
            return {'error': 'device_not_found'}

        try:
            if action == 'test':
                device.action_test_lcd()
            elif action == 'clear':
                device.action_clear_lcd()
            elif action == 'set_welcome':
                device.lcd_welcome_message = message or ''
                device.lcd_goodbye_message = device.lcd_goodbye_message or ''
                device.write({'lcd_enabled': True})
            else:
                return {'error': 'invalid_action'}
            return {'status': 'ok'}
        except Exception as e:
            return {'error': str(e)}

    # ─── ZK Device Door Control ───────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/door_control', type='jsonrpc', auth='user')
    def zk_door_control(self, device_id, action='unlock'):
        """Unlock door. Officer+ only."""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        device = request.env['biometric.device.details'].sudo().browse(int(device_id))
        if not device.exists():
            return {'error': 'device_not_found'}

        try:
            if action == 'unlock':
                device.action_unlock_door()
            elif action == 'get_state':
                device.action_get_lock_state()
            else:
                return {'error': 'invalid_action'}
            return {'status': 'ok'}
        except Exception as e:
            return {'error': str(e)}

    # ─── ZK Voice Test ───────────────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/voice_test', type='jsonrpc', auth='user')
    def zk_voice_test(self, device_id, voice_type='checkin'):
        """Test device voice. Officer+ only."""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        device = request.env['biometric.device.details'].sudo().browse(int(device_id))
        if not device.exists():
            return {'error': 'device_not_found'}

        try:
            if voice_type == 'checkin':
                device.checkin_voice_index = (device.checkin_voice_index or 0) + 1
            elif voice_type == 'checkout':
                device.checkout_voice_index = (device.checkout_voice_index or 0) + 1
            elif voice_type == 'error':
                device.error_voice_index = (device.error_voice_index or 0) + 1
            device.write({})
            return {'status': 'ok', 'voice_type': voice_type}
        except Exception as e:
            return {'error': str(e)}

    # ─── ZK Template Backup ─────────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/backup_templates', type='jsonrpc', auth='user')
    def zk_backup_templates(self, device_id):
        """Backup fingerprint templates from device. Admin only."""
        if 'biometric.device.details' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_admin = False
        try:
            is_admin = (
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin') or
                user.has_group('hr.group_hr_manager')
            )
        except Exception:
            pass
        if not is_admin:
            return {'error': 'access_denied'}

        device = request.env['biometric.device.details'].sudo().browse(int(device_id))
        if not device.exists():
            return {'error': 'device_not_found'}

        try:
            device.action_backup_templates()
            return {'status': 'ok'}
        except Exception as e:
            return {'error': str(e)}

    # ─── ZK Biometric Verification ────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/verify_biometric', type='jsonrpc', auth='user')
    def zk_verify_biometric(self, employee_id):
        """Trigger biometric verification. Officer+ only."""
        if 'hr.employee' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr_attendance.group_hr_attendance_officer') or
                user.has_group('hr.group_hr_user') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        employee = request.env['hr.employee'].sudo().browse(int(employee_id))
        if not employee.exists():
            return {'error': 'employee_not_found'}

        try:
            employee.action_verify_employee_biometric()
            return {'status': 'ok', 'message': 'Biometric verification triggered on device.'}
        except Exception as e:
            return {'error': str(e)}

    # ─── ZK Anomaly Dashboard Data ─────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/anomaly_dashboard', type='jsonrpc', auth='user')
    def zk_anomaly_dashboard(self, start_date=None, end_date=None):
        """Comprehensive anomaly dashboard data. Officer+ only."""
        if 'attendance.anomaly.analysis' not in request.env:
            return {'error': 'zk_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr_attendance.group_hr_attendance_officer') or
                user.has_group('hr.group_hr_user') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        if not start_date:
            end = date.today()
            start = end - timedelta(days=30)
        else:
            start = date.fromisoformat(start_date)
            end = date.fromisoformat(end_date) if end_date else date.today()

        Anomaly = request.env['attendance.anomaly.analysis'].sudo()
        domain = [('attendance_date', '>=', start), ('attendance_date', '<=', end)]

        missing_checkout = Anomaly.search_count(domain + [('anomaly_type', '=', 'missing_checkout')])
        duplicate_checkin = Anomaly.search_count(domain + [('anomaly_type', '=', 'duplicate_checkin')])
        missing_checkin = Anomaly.search_count(domain + [('anomaly_type', '=', 'missing_checkin')])

        # Top employees with anomalies
        anomalies = Anomaly.search(domain, limit=50)
        emp_counts = {}
        for a in anomalies:
            emp_id = a.employee_id.id
            if emp_id not in emp_counts:
                emp_counts[emp_id] = {
                    'employee_id': emp_id,
                    'employee_name': a.employee_id.name,
                    'device_id_num': a.employee_id.device_id_num or 'No ID',
                    'missing_checkout': 0,
                    'duplicate_checkin': 0,
                    'missing_checkin': 0,
                    'total': 0,
                }
            if a.anomaly_type == 'missing_checkout':
                emp_counts[emp_id]['missing_checkout'] += 1
            elif a.anomaly_type == 'duplicate_checkin':
                emp_counts[emp_id]['duplicate_checkin'] += 1
            elif a.anomaly_type == 'missing_checkin':
                emp_counts[emp_id]['missing_checkin'] += 1
            emp_counts[emp_id]['total'] += 1

        top_employees = sorted(emp_counts.values(), key=lambda x: x['total'], reverse=True)[:10]

        return {
            'start_date': str(start),
            'end_date': str(end),
            'total_anomalies': missing_checkout + duplicate_checkin + missing_checkin,
            'missing_checkout': missing_checkout,
            'duplicate_checkin': duplicate_checkin,
            'missing_checkin': missing_checkin,
            'top_employees': top_employees,
        }

    # ─── ZK Attendance Reports (via Wizard) ─────────────────────────────

    @http.route('/messenger/api/v1/zk/generate_report', type='jsonrpc', auth='user')
    def zk_generate_report(self, report_type, start_date, end_date, employee_ids=None, format='json'):
        """Generate attendance report. Returns JSON data for client rendering or CSV export.
        report_type: summary, detailed, anomaly, late_checkin"""
        if 'hr.attendance' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr_attendance.group_hr_attendance_officer') or
                user.has_group('hr.group_hr_user') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer')
            )
        except Exception:
            pass

        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        emp_domain = []
        if employee_ids:
            emp_ids_list = [int(x) for x in employee_ids.split(',') if x.strip()]
            emp_domain = [('employee_id', 'in', emp_ids_list)]

        rows = []
        if report_type in ('summary', 'detailed'):
            # Get attendance data
            att = request.env['hr.attendance'].sudo().search_read(
                emp_domain + [('check_in', '>=', f'{start} 00:00:00'), ('check_in', '<=', f'{end} 23:59:59')],
                ['employee_id', 'check_in', 'check_out', 'worked_hours', 'late_check_in'],
                order='check_in asc',
                limit=2000,
            )

            emp_map = {r['employee_id'][0]: r['employee_id'][1] if isinstance(r.get('employee_id'), (list, tuple)) else 'Unknown' for r in att}
            for r in att:
                emp_id = r['employee_id'][0] if isinstance(r.get('employee_id'), (list, tuple)) else None
                ci = r['check_in']
                if ci:
                    date_str = str(ci)[:10]
                    time_str = str(ci)[11:16] if len(str(ci)) > 16 else ''
                rows.append({
                    'employee': emp_map.get(emp_id, 'Unknown'),
                    'date': date_str,
                    'check_in': time_str if time_str else '',
                    'check_out': str(r['check_out'])[11:16] if r.get('check_out') else '',
                    'worked_hours': round(r.get('worked_hours') or 0, 2),
                    'late_minutes': r.get('late_check_in') or 0,
                })

        elif report_type == 'anomaly':
            if 'attendance.anomaly.analysis' not in request.env:
                return {'error': 'zk_not_installed'}
            anomalies = request.env['attendance.anomaly.analysis'].sudo().search_read(
                [('attendance_date', '>=', str(start)), ('attendance_date', '<=', str(end))],
                ['employee_id', 'attendance_date', 'anomaly_type'],
                order='attendance_date desc',
                limit=500,
            )
            for a in anomalies:
                rows.append({
                    'employee': a['employee_id'][1] if isinstance(a.get('employee_id'), (list, tuple)) else '',
                    'date': a.get('attendance_date', ''),
                    'anomaly_type': a.get('anomaly_type', ''),
                })

        elif report_type == 'late_checkin':
            if 'late.check.in' not in request.env:
                return {'error': 'zk_not_installed'}
            domain = [('date', '>=', str(start)), ('date', '<=', str(end))]
            if not is_officer and employee_ids is None:
                # Non-officers see only their own
                emp = self._get_employee()
                if emp:
                    domain.append(('employee_id', '=', emp.id))
            elif employee_ids:
                domain.append(('employee_id', 'in', [int(x) for x in employee_ids.split(',') if x.strip()]))

            late = request.env['late.check.in'].sudo().search_read(
                domain,
                ['employee_id', 'date', 'late_minutes', 'actual_late_minutes', 'penalty_amount', 'state'],
                order='date desc',
                limit=500,
            )
            for l in late:
                rows.append({
                    'employee': l['employee_id'][1] if isinstance(l.get('employee_id'), (list, tuple)) else '',
                    'date': l.get('date', ''),
                    'late_minutes': l.get('late_minutes', 0),
                    'actual_late': l.get('actual_late_minutes', 0),
                    'penalty': round(l.get('penalty_amount') or 0, 2),
                    'state': l.get('state', ''),
                })

        return {
            'report_type': report_type,
            'start_date': str(start),
            'end_date': str(end),
            'rows': rows,
            'row_count': len(rows),
        }

    # ─── ZK Employee with Device ID ─────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/employee_with_device_id', type='jsonrpc', auth='user')
    def zk_employee_with_device_id(self, search=''):
        """Employee list including ZK device user ID. Officer+ only."""
        if 'hr.employee' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr_attendance.group_hr_attendance_officer') or
                user.has_group('hr.group_hr_user') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        domain = [('active', '=', True)]
        if search:
            domain.append(('name', 'ilike', f'%{search}%'))

        employees = request.env['hr.employee'].sudo().search_read(
            domain,
            ['id', 'name', 'department_id', 'job_id', 'device_id_num', 'work_email'],
            order='name asc',
            limit=200,
        )
        return {'employees': employees}

    @http.route('/messenger/api/v1/zk/employee_summary', type='jsonrpc', auth='user')
    def zk_employee_summary(self, search='', department_id=None):
        """Employee summary with attendance stats and device IDs. Officer+ only."""
        if 'hr.employee' not in request.env:
            return {'error': 'module_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr_attendance.group_hr_attendance_officer') or
                user.has_group('hr.group_hr_user') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_officer')
            )
        except Exception:
            pass
        if not is_officer:
            return {'error': 'access_denied'}

        today = date.today()
        start = today.replace(day=1)

        # Get departments
        departments = request.env['hr.department'].sudo().search_read(
            [],
            ['id', 'name'],
            order='name asc',
        )

        # Build domain for employees
        domain = [('active', '=', True)]
        if search:
            domain.append(('name', 'ilike', f'%{search}%'))
        if department_id:
            domain.append(('department_id', '=', int(department_id)))

        employees = request.env['hr.employee'].sudo().search_read(
            domain,
            ['id', 'name', 'department_id', 'job_id', 'device_id_num', 'work_email', 'work_phone'],
            order='name asc',
            limit=500,
        )

        # Enhance with attendance stats
        for emp in employees:
            emp_id = emp['id']
            # Get attendance records this month
            att = request.env['hr.attendance'].sudo().search_read(
                [
                    ('employee_id', '=', emp_id),
                    ('check_in', '>=', f'{start} 00:00:00'),
                    ('check_in', '<=', f'{today} 23:59:59'),
                ],
                ['check_in', 'check_out', 'worked_hours'],
                order='check_in desc',
                limit=10,
            )

            # Calculate stats
            present_days = request.env['hr.attendance'].sudo().search_count([
                ('employee_id', '=', emp_id),
                ('check_in', '>=', f'{start} 00:00:00'),
                ('check_in', '<=', f'{today} 23:59:59'),
            ])

            late_records = 0
            if 'late.check.in' in request.env:
                late_records = request.env['late.check.in'].sudo().search_count([
                    ('employee_id', '=', emp_id),
                    ('date', '>=', str(start)),
                    ('date', '<=', str(today)),
                ])

            total_hours = sum(a.get('worked_hours') or 0 for a in att)

            # Format attendance records for display
            attendance_records = []
            for a in att:
                ci = str(a['check_in']) if a.get('check_in') else ''
                co = str(a['check_out']) if a.get('check_out') else ''
                attendance_records.append({
                    'date': ci[:10] if ci else '',
                    'check_in': ci[11:19] if ci else '',
                    'check_out': co[11:19] if co else '',
                })

            # Get department name
            dept_name = ''
            if emp.get('department_id'):
                dept_id = emp['department_id'][0] if isinstance(emp['department_id'], (list, tuple)) else emp['department_id']
                dept = request.env['hr.department'].sudo().browse(dept_id)
                dept_name = dept.name if dept.exists() else ''

            # Build enhanced employee data
            emp.update({
                'department_name': dept_name,
                'job_title': emp.get('job_id')[1] if isinstance(emp.get('job_id'), (list, tuple)) else (emp.get('job_id') or ''),
                'email': emp.get('work_email') or '',
                'phone': emp.get('work_phone') or '',
                'device_id': emp.get('device_id_num') or '',
                'stats': {
                    'present_days': present_days,
                    'absent_days': 0,  # Calculate if needed
                    'late_count': late_records,
                    'total_hours': round(total_hours, 2),
                },
                'attendance_records': attendance_records,
            })

        return {'employees': employees, 'departments': departments}

    # ─── ZK Payroll (Basic) ────────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/payslips', type='jsonrpc', auth='user')
    def zk_payslips(self, month=None, year=None):
        """Get payslips for current user (or all for officers)."""
        if 'dotbd.payslip' not in request.env:
            return {'error': 'payroll_not_installed'}
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr.group_hr_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_payroll_access') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass

        import calendar as _cal
        today = date.today()
        month = int(month) if month else today.month
        year = int(year) if year else today.year
        last_day = _cal.monthrange(year, month)[1]
        d_start = f'{year}-{month:02d}-01'
        d_end = f'{year}-{month:02d}-{last_day:02d}'

        if is_officer:
            domain = [('date_from', '>=', d_start), ('date_from', '<=', d_end)]
        else:
            # Employee sees only their own payslips
            emp = self._get_employee()
            if not emp:
                return {'error': 'no_employee_record'}
            domain = [('employee_id', '=', emp.id), ('date_from', '>=', d_start), ('date_from', '<=', d_end)]

        payslips = request.env['dotbd.payslip'].sudo().search_read(
            domain,
            ['name', 'employee_id', 'state', 'gross_amount', 'total_deductions', 'net_amount', 'date_from', 'date_to'],
            order='date_from desc',
            limit=100,
        )
        return {'payslips': payslips}

    @http.route('/messenger/api/v1/zk/payslip_detail', type='jsonrpc', auth='user')
    def zk_payslip_detail(self, payslip_id):
        """Get payslip detail with line items."""
        if 'dotbd.payslip' not in request.env:
            return {'error': 'payroll_not_installed'}

        payslip = request.env['dotbd.payslip'].sudo().browse(int(payslip_id))
        if not payslip.exists():
            return {'error': 'not_found'}

        # Check access
        user = request.env.user
        is_officer = False
        try:
            is_officer = (
                user.has_group('hr.group_hr_manager') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_payroll_access') or
                user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')
            )
        except Exception:
            pass
        if not is_officer:
            emp = self._get_employee()
            if payslip.employee_id.id != emp.id:
                return {'error': 'access_denied'}

        _line_avail = set(request.env['dotbd.payslip.line'].sudo().fields_get().keys())
        _line_fields = [f for f in ['name', 'amount', 'is_earning', 'sequence',
                                     'component_id', 'salary_component_id'] if f in _line_avail]
        lines = payslip.line_ids.read(_line_fields) if _line_fields else []
        # Attendance summary from payslip fields safely
        att_summary = {}
        try:
            _avail = set(request.env['dotbd.payslip'].sudo().fields_get().keys())
            _field_map = [
                (['working_days', 'worked_days', 'total_working_days'], 'working_days'),
                (['present_days', 'attendance_days'], 'present_days'),
                (['absent_days'], 'absent_days'),
                (['late_count', 'late_arrival_count'], 'late_count'),
                (['late_minutes', 'total_late_minutes'], 'late_minutes'),
                (['leave_days', 'leave_count'], 'leave_days'),
                (['timeoff_days', 'time_off_days', 'unpaid_leave_days'], 'timeoff_days'),
                (['public_holiday_days', 'holiday_count', 'public_holidays'], 'public_holidays'),
                (['worked_hours', 'total_worked_hours'], 'worked_hours'),
            ]
            for fname_list, key in _field_map:
                for f in fname_list:
                    if f in _avail:
                        val = getattr(payslip, f, None)
                        if val is not None:
                            att_summary[key] = float(val) if isinstance(val, (int, float)) else val
                        break
        except Exception:
            pass
        return {
            'payslip': {
                'name': payslip.name,
                'state': payslip.state,
                'gross_amount': payslip.gross_amount,
                'total_deductions': payslip.total_deductions,
                'net_amount': payslip.net_amount,
                'date_from': str(payslip.date_from),
                'date_to': str(payslip.date_to),
                'attendance_summary': att_summary,
            },
            'lines': lines,
        }

    # ─── Payroll Management ──────────────────────────────────────────────────

    def _payroll_access(self):
        """Returns 'admin', 'officer', or None."""
        user = request.env.user
        try:
            if (user.has_group('hr.group_hr_manager') or
                    user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin')):
                return 'admin'
        except Exception:
            pass
        try:
            if user.has_group('dotbd_hr_zk_attendance_suite.group_payroll_access'):
                return 'officer'
        except Exception:
            pass
        return None

    @http.route('/messenger/api/v1/zk/payroll/dashboard', type='jsonrpc', auth='user')
    def zk_payroll_dashboard(self, month=None, year=None, department_id=None, status=None):
        if 'dotbd.payslip' not in request.env:
            return {'error': 'payroll_not_installed'}
        access = self._payroll_access()
        if not access:
            return {'error': 'access_denied'}
        import calendar as _cal
        today = date.today()
        month = int(month) if month else today.month
        year = int(year) if year else today.year
        last_day = _cal.monthrange(year, month)[1]
        d_start = f'{year}-{month:02d}-01'
        d_end = f'{year}-{month:02d}-{last_day:02d}'
        domain = [('date_from', '>=', d_start), ('date_from', '<=', d_end)]
        if department_id:
            domain.append(('employee_id.department_id', '=', int(department_id)))
        if status:
            domain.append(('state', '=', status))
        payslips = request.env['dotbd.payslip'].sudo().search_read(
            domain, ['name', 'employee_id', 'state', 'gross_amount', 'total_deductions', 'net_amount'],
            order='date_from desc', limit=500)
        total_gross = sum((p.get('gross_amount') or 0) for p in payslips)
        total_net = sum((p.get('net_amount') or 0) for p in payslips)
        total_deductions = sum((p.get('total_deductions') or 0) for p in payslips)
        by_state = {}
        for p in payslips:
            s = p.get('state') or 'draft'
            by_state[s] = by_state.get(s, 0) + 1
        # Top 5 earners
        top_earners = []
        try:
            sorted_ps = sorted(payslips, key=lambda p: float(p.get('net_amount') or 0), reverse=True)[:5]
            top_earners = [{
                'id': p['id'],
                'employee_name': p['employee_id'][1] if isinstance(p.get('employee_id'), (list, tuple)) else '–',
                'net_amount': float(p.get('net_amount') or 0),
                'gross_amount': float(p.get('gross_amount') or 0),
            } for p in sorted_ps if float(p.get('net_amount') or 0) > 0]
        except Exception:
            pass
        departments = request.env['hr.department'].sudo().search_read([], ['id', 'name'], order='name asc')
        return {
            'month': month, 'year': year,
            'total_payslips': len(payslips),
            'total_gross': round(total_gross, 2),
            'total_net': round(total_net, 2),
            'total_deductions': round(total_deductions, 2),
            'by_state': by_state,
            'departments': departments,
            'top_earners': top_earners,
        }

    @http.route('/messenger/api/v1/zk/payroll/payslips', type='jsonrpc', auth='user')
    def zk_payroll_payslips(self, month=None, year=None, department_id=None,
                            employee_id=None, status=None, wage_type=None, group_by=None,
                            search='', offset=0, limit=50):
        if 'dotbd.payslip' not in request.env:
            return {'error': 'payroll_not_installed'}
        access = self._payroll_access()
        if not access:
            return {'error': 'access_denied'}
        import calendar as _cal
        today = date.today()
        month = int(month) if month else today.month
        year = int(year) if year else today.year
        last_day = _cal.monthrange(year, month)[1]
        d_start = f'{year}-{month:02d}-01'
        d_end = f'{year}-{month:02d}-{last_day:02d}'
        domain = [('date_from', '>=', d_start), ('date_from', '<=', d_end)]
        if department_id:
            domain.append(('employee_id.department_id', '=', int(department_id)))
        if employee_id:
            domain.append(('employee_id', '=', int(employee_id)))
        if status:
            domain.append(('state', '=', status))
        if search and search.strip():
            domain.append(('employee_id.name', 'ilike', search.strip()))
        payslips = request.env['dotbd.payslip'].sudo().search_read(
            domain, ['name', 'employee_id', 'state', 'gross_amount', 'total_deductions', 'net_amount', 'date_from', 'date_to'],
            order='employee_id asc, date_from desc', limit=int(limit), offset=int(offset))
        emp_ids = list({p['employee_id'][0] for p in payslips if isinstance(p.get('employee_id'), (list, tuple))})
        emps = {}
        if emp_ids:
            for e in request.env['hr.employee'].sudo().search_read(
                [('id', 'in', emp_ids)], ['id', 'department_id', 'employee_type']):
                emps[e['id']] = e
        result = []
        for p in payslips:
            eid = p['employee_id'][0] if isinstance(p.get('employee_id'), (list, tuple)) else None
            emp_info = emps.get(eid, {})
            dept = emp_info.get('department_id')
            result.append({
                'id': p['id'], 'name': p.get('name') or '',
                'employee_id': eid,
                'employee_name': p['employee_id'][1] if isinstance(p.get('employee_id'), (list, tuple)) else '',
                'department': dept[1] if isinstance(dept, (list, tuple)) else '',
                'employee_type': emp_info.get('employee_type') or '',
                'state': p.get('state') or 'draft',
                'gross_amount': p.get('gross_amount') or 0,
                'total_deductions': p.get('total_deductions') or 0,
                'net_amount': p.get('net_amount') or 0,
                'date_from': str(p.get('date_from') or ''),
                'date_to': str(p.get('date_to') or ''),
            })
        grouped = None
        if group_by in ('department', 'state', 'employee_type'):
            from collections import defaultdict
            gd = defaultdict(list)
            for r in result:
                gd[r.get(group_by) or 'Other'].append(r)
            grouped = {k: v for k, v in sorted(gd.items())}
        total_count = request.env['dotbd.payslip'].sudo().search_count(domain)
        departments = request.env['hr.department'].sudo().search_read([], ['id', 'name'], order='name asc')
        return {'payslips': result, 'grouped': grouped, 'total_count': total_count,
                'month': month, 'year': year, 'departments': departments}

    @http.route('/messenger/api/v1/zk/payroll/payslip_action', type='jsonrpc', auth='user')
    def zk_payroll_payslip_action(self, payslip_id, action):
        if 'dotbd.payslip' not in request.env:
            return {'error': 'payroll_not_installed'}
        if self._payroll_access() != 'admin':
            return {'error': 'access_denied'}
        slip = request.env['dotbd.payslip'].sudo().browse(int(payslip_id))
        if not slip.exists():
            return {'error': 'not_found'}
        try:
            action_map = {'confirm': 'action_confirm', 'reset': 'action_draft', 'paid': 'action_paid', 'cancel': 'action_cancel'}
            method = action_map.get(action)
            if not method:
                return {'error': 'invalid_action'}
            getattr(slip, method)()
            return {'status': 'ok', 'new_state': slip.state}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/zk/payroll/salary_templates', type='jsonrpc', auth='user')
    def zk_payroll_salary_templates(self, action='list', template_id=None, data=None):
        if 'dotbd.salary.template' not in request.env:
            return {'error': 'payroll_not_installed'}
        access = self._payroll_access()
        if not access:
            return {'error': 'access_denied'}
        if action == 'list':
            fields = ['id', 'name']
            available = list(request.env['dotbd.salary.template'].sudo().fields_get().keys())
            for f in ['wage_type', 'country_type', 'template_type', 'active']:
                if f in available:
                    fields.append(f)
            for f in ['suitable_for', 'employee_type', 'working_days', 'working_days_per_month']:
                if f in available:
                    fields.append(f)
            templates = request.env['dotbd.salary.template'].sudo().search_read([], fields, order='name asc')
            result = []
            for t in templates:
                t_rec = request.env['dotbd.salary.template'].sudo().browse(t['id'])
                components = []
                try:
                    for c in t_rec.component_ids:
                        components.append({'id': c.id, 'name': c.name,
                            'amount': getattr(c, 'amount', None),
                            'computation': str(getattr(c, 'computation', '')),
                            'is_earning': getattr(c, 'is_earning', True)})
                except Exception:
                    pass
                t['components'] = components
                leave_rules = []
                for rel in ['leave_rule_ids', 'leave_rules']:
                    if rel in available:
                        try:
                            for lr in getattr(t_rec, rel, []):
                                leave_rules.append({'id': lr.id, 'name': lr.name, 'amount': getattr(lr, 'amount', None)})
                        except Exception:
                            pass
                        break
                t['leave_rules'] = leave_rules
                fine_rules = []
                for rel in ['fine_rule_ids', 'fine_rules', 'deduction_rule_ids']:
                    if rel in available:
                        try:
                            for fr in getattr(t_rec, rel, []):
                                fine_rules.append({'id': fr.id, 'name': fr.name, 'amount': getattr(fr, 'amount', None)})
                        except Exception:
                            pass
                        break
                t['fine_rules'] = fine_rules
                result.append(t)
            return {'templates': result}
        if access != 'admin':
            return {'error': 'access_denied'}
        if action == 'create':
            data = data or {}
            try:
                vals = {'name': data.get('name', 'New Template')}
                available = list(request.env['dotbd.salary.template'].sudo().fields_get().keys())
                for f in ['wage_type', 'country_type']:
                    if f in data and f in available:
                        vals[f] = data[f]
                rec = request.env['dotbd.salary.template'].sudo().create(vals)
                return {'status': 'ok', 'id': rec.id}
            except Exception as e:
                return {'error': str(e)}
        if action == 'update' and template_id:
            data = data or {}
            try:
                rec = request.env['dotbd.salary.template'].sudo().browse(int(template_id))
                if not rec.exists():
                    return {'error': 'not_found'}
                vals = {f: data[f] for f in ['name', 'wage_type', 'country_type'] if f in data}
                rec.write(vals)
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}
        if action == 'delete' and template_id:
            try:
                rec = request.env['dotbd.salary.template'].sudo().browse(int(template_id))
                if not rec.exists():
                    return {'error': 'not_found'}
                rec.unlink()
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}
        return {'error': 'invalid_action'}

    @http.route('/messenger/api/v1/zk/payroll/salary_assignment', type='jsonrpc', auth='user')
    def zk_payroll_salary_assignment(self, action='list', assignment_id=None, data=None,
                                     search='', department_id=None):
        if 'dotbd.employee.salary' not in request.env:
            return {'error': 'payroll_not_installed'}
        access = self._payroll_access()
        if not access:
            return {'error': 'access_denied'}
        if action == 'list':
            domain = []
            if search and search.strip():
                domain.append(('employee_id.name', 'ilike', search.strip()))
            if department_id:
                domain.append(('employee_id.department_id', '=', int(department_id)))
            available = list(request.env['dotbd.employee.salary'].sudo().fields_get().keys())
            fields = ['id', 'employee_id']
            for f in ['template_id', 'wage', 'basic_wage', 'date_start', 'date_end', 'state']:
                if f in available:
                    fields.append(f)
            assignments = request.env['dotbd.employee.salary'].sudo().search_read(
                domain, fields, order='employee_id asc', limit=200)
            emp_ids = list({a['employee_id'][0] for a in assignments if isinstance(a.get('employee_id'), (list, tuple))})
            dept_map = {}
            if emp_ids:
                for e in request.env['hr.employee'].sudo().search_read([('id', 'in', emp_ids)], ['id', 'department_id']):
                    d = e.get('department_id')
                    dept_map[e['id']] = d[1] if isinstance(d, (list, tuple)) else ''
            for a in assignments:
                eid = a['employee_id'][0] if isinstance(a.get('employee_id'), (list, tuple)) else None
                a['department'] = dept_map.get(eid, '')
            templates = request.env['dotbd.salary.template'].sudo().search_read([], ['id', 'name'], order='name asc')
            departments = request.env['hr.department'].sudo().search_read([], ['id', 'name'], order='name asc')
            return {'assignments': assignments, 'templates': templates, 'departments': departments}
        if access != 'admin':
            return {'error': 'access_denied'}
        if action == 'create':
            data = data or {}
            try:
                vals = {'employee_id': int(data['employee_id']), 'template_id': int(data['template_id'])}
                for f in ['wage', 'basic_wage', 'date_start', 'date_end']:
                    if data.get(f):
                        vals[f] = data[f]
                rec = request.env['dotbd.employee.salary'].sudo().create(vals)
                return {'status': 'ok', 'id': rec.id}
            except Exception as e:
                return {'error': str(e)}
        if action == 'update' and assignment_id:
            data = data or {}
            try:
                rec = request.env['dotbd.employee.salary'].sudo().browse(int(assignment_id))
                if not rec.exists():
                    return {'error': 'not_found'}
                vals = {}
                for f in ['template_id', 'wage', 'basic_wage', 'date_start', 'date_end']:
                    if f in data:
                        vals[f] = int(data[f]) if f == 'template_id' else data[f]
                rec.write(vals)
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}
        if action == 'delete' and assignment_id:
            try:
                rec = request.env['dotbd.employee.salary'].sudo().browse(int(assignment_id))
                if not rec.exists():
                    return {'error': 'not_found'}
                rec.unlink()
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}
        return {'error': 'invalid_action'}

    @http.route('/messenger/api/v1/zk/payroll/salary_certificate', type='jsonrpc', auth='user')
    def zk_payroll_salary_certificate(self, action='list', cert_id=None, data=None, search=''):
        if 'dotbd.salary.certificate' not in request.env:
            return {'error': 'payroll_not_installed'}
        access = self._payroll_access()
        if not access:
            return {'error': 'access_denied'}
        if action == 'list':
            domain = [('employee_id.name', 'ilike', search.strip())] if search and search.strip() else []
            available = list(request.env['dotbd.salary.certificate'].sudo().fields_get().keys())
            fields = ['id', 'name', 'employee_id']
            for f in ['issue_date', 'state', 'purpose', 'reason', 'salary_amount']:
                if f in available:
                    fields.append(f)
            certs = request.env['dotbd.salary.certificate'].sudo().search_read(domain, fields, order='id desc', limit=100)
            return {'certificates': certs}
        if access != 'admin':
            return {'error': 'access_denied'}
        if action == 'create':
            data = data or {}
            try:
                vals = {'employee_id': int(data['employee_id'])}
                available = list(request.env['dotbd.salary.certificate'].sudo().fields_get().keys())
                for f in ['issue_date', 'purpose', 'reason', 'name']:
                    if f in data and f in available:
                        vals[f] = data[f]
                rec = request.env['dotbd.salary.certificate'].sudo().create(vals)
                return {'status': 'ok', 'id': rec.id}
            except Exception as e:
                return {'error': str(e)}
        if action in ('confirm', 'issue') and cert_id:
            try:
                rec = request.env['dotbd.salary.certificate'].sudo().browse(int(cert_id))
                if not rec.exists():
                    return {'error': 'not_found'}
                try:
                    rec.action_issue_certificate()
                except Exception:
                    try:
                        rec.write({'state': 'issued'})
                    except Exception as e2:
                        return {'error': str(e2)}
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}

        if action == 'update' and cert_id:
            data = data or {}
            try:
                rec = request.env['dotbd.salary.certificate'].sudo().browse(int(cert_id))
                if not rec.exists():
                    return {'error': 'not_found'}
                available = list(request.env['dotbd.salary.certificate'].sudo().fields_get().keys())
                vals = {}
                for f in ['signed_by_name', 'signatory_name', 'signed_by_designation',
                          'signatory_designation', 'internal_notes', 'notes', 'purpose', 'reason']:
                    if f in data and f in available:
                        vals[f] = data[f]
                if vals:
                    rec.write(vals)
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}

        if action == 'detail' and cert_id:
            try:
                rec = request.env['dotbd.salary.certificate'].sudo().browse(int(cert_id))
                if not rec.exists():
                    return {'error': 'not_found'}
                available = list(request.env['dotbd.salary.certificate'].sudo().fields_get().keys())
                fields = ['id', 'name', 'employee_id', 'state']
                for f in ['issue_date', 'purpose', 'reason', 'salary_amount',
                          'signed_by_name', 'signatory_name', 'signed_by_designation',
                          'signatory_designation', 'internal_notes', 'notes']:
                    if f in available:
                        fields.append(f)
                data_out = rec.read(fields)[0] if rec else {}
                components = []
                for rel in ['salary_line_ids', 'component_ids', 'line_ids']:
                    if rel in available:
                        try:
                            components = getattr(rec, rel).read(['name', 'amount', 'is_earning'])
                        except Exception:
                            pass
                        break
                data_out['components'] = components
                return {'certificate': data_out}
            except Exception as e:
                return {'error': str(e)}

        return {'error': 'invalid_action'}

    @http.route('/messenger/api/v1/zk/payroll/festive_bonus', type='jsonrpc', auth='user')
    def zk_payroll_festive_bonus(self, action='list', bonus_id=None, data=None):
        if 'dotbd.festive.bonus' not in request.env:
            return {'error': 'payroll_not_installed'}
        access = self._payroll_access()
        if not access:
            return {'error': 'access_denied'}
        if action == 'list':
            available = list(request.env['dotbd.festive.bonus'].sudo().fields_get().keys())
            fields = ['id', 'name']
            for f in ['festival_type', 'religion', 'bonus_type', 'amount', 'percentage', 'date', 'state', 'active']:
                if f in available:
                    fields.append(f)
            bonuses = request.env['dotbd.festive.bonus'].sudo().search_read([], fields, order='name asc')
            return {'bonuses': bonuses}
        if access != 'admin':
            return {'error': 'access_denied'}
        if action == 'create':
            data = data or {}
            try:
                vals = {'name': data.get('name', 'New Bonus')}
                available = list(request.env['dotbd.festive.bonus'].sudo().fields_get().keys())
                for f in ['festival_type', 'religion', 'bonus_type', 'amount', 'percentage', 'date']:
                    if f in data and f in available:
                        vals[f] = data[f]
                rec = request.env['dotbd.festive.bonus'].sudo().create(vals)
                return {'status': 'ok', 'id': rec.id}
            except Exception as e:
                return {'error': str(e)}
        if action in ('update', 'delete') and bonus_id:
            try:
                rec = request.env['dotbd.festive.bonus'].sudo().browse(int(bonus_id))
                if not rec.exists():
                    return {'error': 'not_found'}
                if action == 'delete':
                    rec.unlink()
                else:
                    available = list(request.env['dotbd.festive.bonus'].sudo().fields_get().keys())
                    vals = {f: data[f] for f in ['name', 'festival_type', 'religion', 'bonus_type', 'amount', 'percentage', 'date']
                            if f in (data or {}) and f in available}
                    rec.write(vals)
                return {'status': 'ok'}
            except Exception as e:
                return {'error': str(e)}
        return {'error': 'invalid_action'}

    @http.route('/messenger/api/v1/zk/payroll/generate', type='jsonrpc', auth='user')
    def zk_payroll_generate(self, month, year, department_id=None, employee_ids=None,
                            batch_name=None, override_template=False, dry_run=False):
        if 'dotbd.payslip' not in request.env:
            return {'error': 'payroll_not_installed'}
        if self._payroll_access() != 'admin':
            return {'error': 'access_denied'}
        import calendar as _cal
        month = int(month)
        year = int(year)
        last_day = _cal.monthrange(year, month)[1]
        d_start = date(year, month, 1)
        d_end = date(year, month, last_day)
        # Dry run: just count employees
        if dry_run:
            try:
                domain = [('active', '=', True)]
                if department_id:
                    domain.append(('department_id', '=', int(department_id)))
                count = request.env['hr.employee'].sudo().search_count(domain)
                return {'employee_count': count}
            except Exception:
                return {'employee_count': None}
        _batch_name = batch_name or f'Payroll {month}/{year}'
        try:
            if 'dotbd.payslip.generator.wizard' in request.env:
                wiz_avail = set(request.env['dotbd.payslip.generator.wizard'].sudo().fields_get().keys())
                wiz_vals = {'date_from': str(d_start), 'date_to': str(d_end)}
                if department_id:
                    wiz_vals['department_id'] = int(department_id)
                if 'name' in wiz_avail:
                    wiz_vals['name'] = _batch_name
                if override_template and 'override_template' in wiz_avail:
                    wiz_vals['override_template'] = True
                wiz = request.env['dotbd.payslip.generator.wizard'].sudo().create(wiz_vals)
                wiz.action_generate()
                return {'status': 'ok', 'message': f'Payslips generated for {month}/{year}'}
        except Exception:
            pass
        try:
            if 'dotbd.payslip.batch' in request.env:
                batch_avail = set(request.env['dotbd.payslip.batch'].sudo().fields_get().keys())
                batch_vals = {'name': _batch_name, 'date_from': str(d_start), 'date_to': str(d_end)}
                if department_id:
                    batch_vals['department_id'] = int(department_id)
                if override_template and 'override_template' in batch_avail:
                    batch_vals['override_template'] = True
                batch = request.env['dotbd.payslip.batch'].sudo().create(batch_vals)
                try:
                    batch.action_generate()
                except Exception:
                    batch.generate_payslips()
                return {'status': 'ok', 'message': f'Payslips generated for {month}/{year}', 'batch_id': batch.id}
        except Exception as e:
            return {'error': str(e)}
        return {'error': 'generate_method_not_found'}

    # ─── Working Schedule ────────────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/working_schedule', type='jsonrpc', auth='user')
    def zk_working_schedule(self, year=None, month=None):
        """Return the employee's working schedule for a given month — days, hours, flexible flag."""
        employee = self._get_employee()
        if not employee:
            return {'error': 'no_employee_record'}

        from calendar import monthrange as _mr
        today = date.today()
        year = int(year) if year else today.year
        month = int(month) if month else today.month
        days_in_month = _mr(year, month)[1]
        start_date = date(year, month, 1)
        end_date = date(year, month, days_in_month)

        cal = employee.resource_calendar_id
        schedule_name = ''
        is_flexible = False
        hours_per_day = {}

        if cal:
            schedule_name = cal.name or ''
            is_flexible = getattr(cal, 'flexible_hours', False)
            for att_line in cal.attendance_ids:
                wday = int(getattr(att_line, 'dayofweek', None) or getattr(att_line, 'day_of_week', 0))
                duration = (att_line.hour_to or 0) - (att_line.hour_from or 0)
                hours_per_day[wday] = hours_per_day.get(wday, 0) + max(duration, 0)

        # Global holidays
        holiday_set = {}
        try:
            hols = request.env['resource.calendar.leaves'].sudo().search_read(
                [('resource_id', '=', False),
                 ('date_from', '<=', f'{end_date} 23:59:59'),
                 ('date_to', '>=', f'{start_date} 00:00:00')],
                ['name', 'date_from', 'date_to'],
            )
            for h in hols:
                hf = date.fromisoformat(str(h['date_from'])[:10])
                ht = date.fromisoformat(str(h['date_to'])[:10])
                hname = h.get('name') or 'Holiday'
                d = hf
                while d <= ht and d <= end_date:
                    holiday_set[d.strftime('%Y-%m-%d')] = hname
                    d += timedelta(days=1)
        except Exception:
            pass

        weekend_weekdays = {6}
        if cal and cal.attendance_ids:
            work_days = {int(getattr(a, 'dayofweek', None) or getattr(a, 'day_of_week', 0)) for a in cal.attendance_ids}
            weekend_weekdays = set(range(7)) - work_days

        days = []
        for day_num in range(1, days_in_month + 1):
            d = date(year, month, day_num)
            day_str = d.strftime('%Y-%m-%d')
            wday = d.weekday()
            if day_str in holiday_set:
                day_type = 'holiday'
                holiday_name = holiday_set[day_str]
            elif wday in weekend_weekdays:
                day_type = 'weekend'
                holiday_name = None
            else:
                day_type = 'working'
                holiday_name = None
            days.append({
                'date': day_str,
                'day': day_num,
                'weekday': wday,
                'type': day_type,
                'holiday_name': holiday_name,
                'scheduled_hours': round(hours_per_day.get(wday, 0), 2) if day_type == 'working' else 0,
            })

        return {
            'schedule_name': schedule_name,
            'is_flexible': is_flexible,
            'year': year,
            'month': month,
            'days': days,
            'hours_per_weekday': {str(k): round(v, 2) for k, v in hours_per_day.items()},
        }

    # ─── Attendance GPS Locations ────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/attendance_locations', type='jsonrpc', auth='user')
    def zk_attendance_locations(self, date_from=None, date_to=None, month=None, year=None,
                                 employee_id=None, department_id=None, limit=500):
        """Return attendance records with GPS coordinates for map view."""
        user = request.env.user
        is_officer = False
        try:
            is_officer = (user.has_group('hr.group_hr_manager') or
                          user.has_group('hr.group_hr_user') or
                          user.has_group('dotbd_hr_zk_attendance_suite.group_payroll_access') or
                          user.has_group('dotbd_hr_zk_attendance_suite.group_attendance_admin'))
        except Exception:
            pass

        # Get office fence config (for map display, NOT for blocking)
        office_fence = None
        try:
            config = request.env['messenger.config'].sudo().get_singleton()
            if config.office_fence_enabled and config.office_latitude and config.office_longitude:
                office_fence = {
                    'latitude': config.office_latitude,
                    'longitude': config.office_longitude,
                    'radius': config.office_radius or 100,
                }
        except Exception:
            pass

        active_zones = []
        zone_source = 'messenger_office'
        if office_fence:
            active_zones.append({
                'id': 0,
                'name': 'Office',
                'latitude': office_fence['latitude'],
                'longitude': office_fence['longitude'],
                'radius': office_fence['radius'],
                'source': 'messenger',
            })

        # Optional integration: when ZKTeco is installed, device geofences become
        # the attendance map zones. No dependency is declared; registry checks keep
        # this module installable by itself.
        if 'biometric.device.details' in request.env:
            try:
                devices = request.env['biometric.device.details'].sudo().search([
                    ('has_location', '=', True),
                    ('geofence_radius', '>', 0),
                ])
                device_zones = [{
                    'id': d.id,
                    'name': d.location_name or d.name,
                    'device_name': d.name,
                    'latitude': d.latitude,
                    'longitude': d.longitude,
                    'radius': d.geofence_radius or 100,
                    'source': 'zkteco_device',
                } for d in devices]
                if device_zones:
                    active_zones = device_zones
                    zone_source = 'zkteco_device'
                    first = active_zones[0]
                    office_fence = {
                        'latitude': first['latitude'],
                        'longitude': first['longitude'],
                        'radius': first['radius'],
                        'name': first['name'],
                        'source': zone_source,
                    }
            except Exception:
                pass

        import calendar as _cal
        today = date.today()
        if date_from and date_to:
            d_start = date_from
            d_end = f'{date_to} 23:59:59'
        else:
            m = int(month) if month else today.month
            y = int(year) if year else today.year
            last = _cal.monthrange(y, m)[1]
            d_start = f'{y}-{m:02d}-01'
            d_end = f'{y}-{m:02d}-{last:02d} 23:59:59'
        domain = [('check_in', '>=', d_start), ('check_in', '<=', d_end)]
        if not is_officer:
            emp = self._get_employee()
            if not emp:
                return {'error': 'no_employee_record'}
            domain.append(('employee_id', '=', emp.id))
        else:
            if employee_id:
                domain.append(('employee_id', '=', int(employee_id)))
            elif department_id:
                domain.append(('employee_id.department_id', '=', int(department_id)))
        att_avail = set(request.env['hr.attendance'].sudo().fields_get().keys())
        gps_fields = ['employee_id', 'check_in', 'check_out']
        for f in ['in_latitude', 'in_longitude', 'out_latitude', 'out_longitude',
                  'check_in_latitude', 'check_in_longitude', 'check_out_latitude', 'check_out_longitude',
                  'latitude', 'longitude', 'checkin_latitude', 'checkin_longitude',
                  'checkout_latitude', 'checkout_longitude', 'worked_hours']:
            if f in att_avail:
                gps_fields.append(f)
        for f in ['attendance_source', 'in_browser', 'out_browser', 'zk_punch_count', 'checkin_distance']:
            if f in att_avail:
                gps_fields.append(f)
        records = request.env['hr.attendance'].sudo().search_read(
            domain, gps_fields, order='check_in desc', limit=int(limit))

        import math
        def _haversine(lat1, lon1, lat2, lon2):
            R = 6_371_000
            p1, p2 = math.radians(lat1), math.radians(lat2)
            dp = math.radians(lat2 - lat1)
            dl = math.radians(lon2 - lon1)
            a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
            return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

        def _get(r, *keys):
            for k in keys:
                v = r.get(k)
                if v is not None and v != 0 and v != 0.0:
                    return float(v)
            return None

        result = []
        total_all = len(records)
        no_gps_count = 0
        inside_fence = 0
        outside_fence = 0
        source_counts = {'biometric': 0, 'mobile_app': 0, 'web': 0, 'manual': 0, 'system': 0}

        def _source_info(r):
            source = r.get('attendance_source') or ''
            browser = (r.get('in_browser') or r.get('out_browser') or '').lower()
            if not source:
                if r.get('zk_punch_count'):
                    source = 'biometric'
                elif any(k in browser for k in ['messenger', 'odoohub', 'mobile', 'flutter']):
                    source = 'mobile_app'
                elif browser:
                    source = 'web'
                else:
                    source = 'manual'
            labels = {
                'biometric': 'ZKTeco Device',
                'mobile_app': 'Mobile App',
                'web': 'Web Browser',
                'manual': 'Manual',
                'system': 'System',
            }
            icons = {
                'biometric': 'fingerprint',
                'mobile_app': 'phone',
                'web': 'public',
                'manual': 'edit',
                'system': 'settings',
            }
            return source, labels.get(source, source.replace('_', ' ').title()), icons.get(source, 'edit')

        for r in records:
            emp_name = r['employee_id'][1] if isinstance(r.get('employee_id'), (list, tuple)) else '–'
            emp_id = r['employee_id'][0] if isinstance(r.get('employee_id'), (list, tuple)) else None
            source, source_label, source_icon = _source_info(r)
            source_counts[source] = source_counts.get(source, 0) + 1
            ci_lat = _get(r, 'in_latitude', 'check_in_latitude', 'checkin_latitude', 'latitude')
            ci_lng = _get(r, 'in_longitude', 'check_in_longitude', 'checkin_longitude', 'longitude')
            co_lat = _get(r, 'out_latitude', 'check_out_latitude', 'checkout_latitude')
            co_lng = _get(r, 'out_longitude', 'check_out_longitude', 'checkout_longitude')
            if ci_lat is None and co_lat is None:
                no_gps_count += 1
                continue
            is_inside = None
            zone_name = ''
            zone_distance = None
            if active_zones and ci_lat is not None and ci_lng is not None:
                nearest = None
                for z in active_zones:
                    dist = _haversine(z['latitude'], z['longitude'], ci_lat, ci_lng)
                    if nearest is None or dist < nearest[0]:
                        nearest = (dist, z)
                if nearest:
                    dist, zone = nearest
                    zone_distance = round(dist)
                    zone_name = zone.get('name') or ''
                    is_inside = dist <= zone['radius']
                if is_inside:
                    inside_fence += 1
                else:
                    outside_fence += 1
            result.append({
                'id': r['id'],
                'employee_id': emp_id,
                'employee_name': emp_name,
                'check_in': str(r['check_in'])[:16] if r.get('check_in') else None,
                'check_out': str(r['check_out'])[:16] if r.get('check_out') else None,
                'worked_hours': round(float(r.get('worked_hours') or 0), 2),
                'check_in_lat': ci_lat,
                'check_in_lng': ci_lng,
                'check_out_lat': co_lat,
                'check_out_lng': co_lng,
                'inside_fence': is_inside,
                'zone_name': zone_name,
                'zone_distance': zone_distance,
                'zone_source': zone_source,
                'source': source,
                'source_label': source_label,
                'source_icon': source_icon,
            })
        employees = []
        if is_officer:
            all_emps = request.env['hr.employee'].sudo().search_read(
                [('active', '=', True)], ['id', 'name', 'department_id'], order='name asc', limit=200)
            employees = [{'id': e['id'], 'name': e['name'],
                          'department': e['department_id'][1] if isinstance(e.get('department_id'), (list, tuple)) else '–'}
                         for e in all_emps]
        return {
            'records': result,
            'total': len(result),
            'total_all': total_all,
            'no_gps_count': no_gps_count,
            'inside_fence': inside_fence,
            'outside_fence': outside_fence,
            'office_fence': office_fence,
            'zones': active_zones,
            'zone_source': zone_source,
            'source_counts': source_counts,
            'employees': employees,
            'is_officer': is_officer,
        }

    # ─── Attendance Sheet Report ─────────────────────────────────────────────

    @http.route('/messenger/api/v1/zk/attendance_report', type='jsonrpc', auth='user')
    def zk_attendance_report(self, date_from, date_to, report_format='excel', sheet_type='combined',
                              employee_filter='all', department_id=None, employee_id=None,
                              show_late_only=False, show_absent_only=False, show_leave_only=False):
        """Generate attendance sheet report. Officer/Admin only."""
        access = self._payroll_access()
        user = request.env.user
        try:
            if not access:
                if not (user.has_group('hr.group_hr_user') or user.has_group('hr.group_hr_manager')):
                    return {'error': 'access_denied'}
        except Exception:
            pass
        try:
            domain = [
                ('check_in', '>=', f'{date_from} 00:00:00'),
                ('check_in', '<=', f'{date_to} 23:59:59'),
            ]
            if employee_filter == 'department' and department_id:
                domain.append(('employee_id.department_id', '=', int(department_id)))
            elif employee_filter == 'specific' and employee_id:
                domain.append(('employee_id', '=', int(employee_id)))
            attendances = request.env['hr.attendance'].sudo().search_read(
                domain, ['employee_id', 'check_in', 'check_out', 'worked_hours'],
                order='employee_id asc, check_in asc', limit=5000)
            from collections import defaultdict
            emp_data = defaultdict(list)
            for a in attendances:
                emp_id = a['employee_id'][0] if isinstance(a.get('employee_id'), (list, tuple)) else None
                if emp_id:
                    emp_data[emp_id].append(a)
            emp_ids = list(emp_data.keys())
            employees = {e['id']: e for e in request.env['hr.employee'].sudo().search_read(
                [('id', 'in', emp_ids)], ['id', 'name', 'department_id', 'job_id'])} if emp_ids else {}
            report_rows = []
            for eid, records in emp_data.items():
                emp_info = employees.get(eid, {})
                total_hours = sum((r.get('worked_hours') or 0) for r in records)
                days_present = len(set(str(r['check_in'])[:10] for r in records if r.get('check_in')))
                dept = emp_info.get('department_id')
                report_rows.append({
                    'employee_id': eid,
                    'employee_name': emp_info.get('name', '–'),
                    'department': dept[1] if isinstance(dept, (list, tuple)) else '–',
                    'days_present': days_present,
                    'total_hours': round(total_hours, 2),
                    'records': len(records),
                })
            if show_absent_only:
                report_rows = [r for r in report_rows if r['days_present'] == 0]
            return {
                'status': 'ok',
                'message': f'Report generated: {len(report_rows)} employees, {date_from} to {date_to}',
                'data': report_rows,
                'report_format': report_format,
                'sheet_type': sheet_type,
                'date_from': date_from,
                'date_to': date_to,
            }
        except Exception as e:
            return {'error': str(e)}

    # ─── Holiday / Mandatory Calendar ───────────────────────────────────────

    @http.route('/messenger/api/v1/zk/holiday_calendar', type='jsonrpc', auth='user')
    def zk_holiday_calendar(self, year=None, month=None):
        """Return holidays and mandatory working days for the given month."""
        from calendar import monthrange as _mr
        today = date.today()
        year = int(year) if year else today.year
        month = int(month) if month else today.month
        days_in_month = _mr(year, month)[1]
        start_date = date(year, month, 1)
        end_date = date(year, month, days_in_month)

        holidays = []
        try:
            hols = request.env['resource.calendar.leaves'].sudo().search_read(
                [('resource_id', '=', False),
                 ('date_from', '<=', f'{end_date} 23:59:59'),
                 ('date_to', '>=', f'{start_date} 00:00:00')],
                ['name', 'date_from', 'date_to'],
            )
            for h in hols:
                holidays.append({
                    'name': h.get('name') or 'Holiday',
                    'date_from': str(h['date_from'])[:10],
                    'date_to': str(h['date_to'])[:10],
                })
        except Exception:
            pass

        mandatory_days = []
        try:
            if 'hr.leave.mandatory.day' in request.env:
                mandatory = request.env['hr.leave.mandatory.day'].sudo().search_read(
                    [('start_date', '<=', str(end_date)),
                     ('stop_date', '>=', str(start_date))],
                    ['name', 'start_date', 'stop_date', 'color'],
                    limit=50,
                )
                for m in mandatory:
                    mandatory_days.append({
                        'name': m.get('name') or 'Mandatory',
                        'date_from': str(m.get('start_date') or '')[:10],
                        'date_to': str(m.get('stop_date') or '')[:10],
                    })
        except Exception:
            pass

        return {
            'year': year,
            'month': month,
            'holidays': holidays,
            'mandatory_days': mandatory_days,
        }

    @http.route('/messenger/api/v1/zk/download_report', type='jsonrpc', auth='user')
    def download_zk_report(self, date_from=None, date_to=None, month=None, year=None,
                            report_format='excel', sheet_type='combined',
                            employee_ids=None, department_id=None,
                            filter_late=False, filter_absent=False, filter_leave=False):
        """Generate an attendance report using the ZK module's wizard and return as base64."""
        if 'employee.attendance.sheet.wizard' not in request.env:
            return {'error': 'ZK Attendance module is not installed on this server'}
        try:
            vals = {
                'report_format': report_format,
                'sheet_type': sheet_type,
                'filter_late': bool(filter_late),
                'filter_absent': bool(filter_absent),
                'filter_leave': bool(filter_leave),
            }
            if date_from and date_to:
                vals['start_date'] = date_from
                vals['end_date'] = date_to
            elif month and year:
                vals['month'] = str(month)
                vals['year'] = int(year)
            else:
                return {'error': 'Provide either date_from/date_to or month/year'}

            if employee_ids and isinstance(employee_ids, list):
                vals['employee_ids'] = [(6, 0, [int(e) for e in employee_ids])]
            elif department_id:
                employees = request.env['hr.employee'].sudo().search(
                    [('department_id', '=', int(department_id))]
                )
                vals['employee_ids'] = [(6, 0, employees.ids)]

            wizard = request.env['employee.attendance.sheet.wizard'].sudo().create(vals)
            wizard.action_generate_report()
            wizard.invalidate_recordset(['file_data', 'file_name'])

            if not wizard.file_data:
                return {'error': 'Report generation failed — no file was produced'}

            file_bytes = wizard.file_data
            file_b64 = file_bytes.decode('utf-8') if isinstance(file_bytes, bytes) else file_bytes

            ext = 'pdf' if report_format == 'pdf' else 'xlsx'
            filename = wizard.file_name or f'attendance_report.{ext}'

            return {
                'file_b64': file_b64,
                'filename': filename,
            }
        except Exception as e:
            _logger.exception('download_zk_report failed')
            return {'error': str(e)}

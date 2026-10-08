# -*- coding: utf-8 -*-
"""Authentication, enrolment and capability discovery."""
import logging
import time

from odoo import http, release
from odoo.http import request

from ._compat import (
    JSON, authenticate_session, finalize_session, ok, err, session_is_logged_in,
)
from .leave_stats import internal_leave_stats_scope, portal_may_view_leave_stats
from .recruitment import recruitment_access as _recruitment_access
from .expenses import expense_access as _expense_access
from .approvals import approvals_access as _approvals_access

_logger = logging.getLogger(__name__)

# Suites are detected at runtime; the module never declares them as
# dependencies, so it installs and runs with none of them present.
# Our other apps the phone app works with; missing ones are shown as locked
# ("Not installed"), with how to get them.
KORMI_ADDONS = (
    'dotbd_kormi_chat',
    'dotbd_kormi_ai',
)


def _odoo_features(env):
    """Newer Odoo features the app can use, each present only where this
    database has it (Odoo 20 added all four; 18 and 19 have none)."""
    Att = env['hr.attendance'] if 'hr.attendance' in env else None
    company = env.company.sudo()
    member = env['discuss.channel.member'] if 'discuss.channel.member' in env else None
    wet = env['hr.work.entry.type'] if 'hr.work.entry.type' in env else None
    return {
        # A photo with each check-in, when the company asks for one
        # (Attendances ‣ Settings ‣ "Take Pictures on Check-In").
        'checkin_photo': bool(Att is not None and 'in_image' in Att._fields
                              and getattr(company, 'attendance_capture_check_in', False)),
        'polls': 'mail.poll' in env,
        'favorite_channels': bool(member is not None and 'is_favorite' in member._fields),
        # Time off counted in calendar or working days, per type.
        'leave_count_days_as': bool(wet is not None and 'count_days_as' in wet._fields),
    }


SUITE_PREFIXES = (
    'dotbd_hr_zkteco_hikvision',           # combined supersedes the singles
    'dotbd_hr_zk_attendance_suite',
    'dotbd_hr_hikvision_attendance_suite',
)

# Very small in-process throttle for the one anonymous endpoint. Not a
# substitute for a reverse proxy rate limit, but it turns a trivially
# scriptable credential oracle into an inconvenient one.
_ATTEMPTS = {}
_WINDOW_SECONDS = 60
_MAX_ATTEMPTS = 10


def _throttled(ip):
    now = time.time()
    hits = [t for t in _ATTEMPTS.get(ip, []) if now - t < _WINDOW_SECONDS]
    hits.append(now)
    _ATTEMPTS[ip] = hits
    if len(_ATTEMPTS) > 5000:                      # crude bound on memory
        for key in list(_ATTEMPTS)[:1000]:
            _ATTEMPTS.pop(key, None)
    return len(hits) > _MAX_ATTEMPTS


def _remote_ip():
    try:
        return request.httprequest.remote_addr
    except Exception:
        return None


def _internal_access(user, has_suite_group, grant=None):
    """What an INTERNAL user may see, derived from their own Odoo groups.

    Internal users have no grant. Before this, the app treated every internal
    user alike: HR Officers got every manager tab (Approvals even without
    Time Off rights) and an Attendance Officer or Time Off Officer got the
    plain employee app with no way to reach their team.

    Same keys as the portal grant, so the app runs one permission model. This
    only decides which screens to draw; Odoo's ACLs and record rules still
    decide every read and write.
    """
    env = user.env

    def group(xmlid):
        # Group sets differ across 18.0 / 19.0 / 19.5; a missing one is False.
        return (bool(env.ref(xmlid, raise_if_not_found=False))
                and user.has_group(xmlid))

    hr_user = group('hr.group_hr_user')
    team_attendance = (
        any(group('hr_attendance.' + g) for g in (
            'group_hr_attendance_officer', 'group_hr_attendance_user',
            'group_hr_attendance_manager'))
        or has_suite_group('group_attendance_officer')
        or has_suite_group('group_attendance_manager'))
    has_leave = 'hr.leave' in env
    # Responsible = set as someone's Time Off approver (Odoo adds the group).
    approve_leave = has_leave and any(group('hr_holidays.' + g) for g in (
        'group_hr_holidays_responsible', 'group_hr_holidays_user',
        'group_hr_holidays_manager'))
    delegated = bool(grant and grant.can_view_team and grant.can_view_attendance)
    return {
        'can_view_attendance': True,
        'can_checkin_mobile': True,
        'can_request_leave': has_leave,
        # HR can also delegate a team to an internal user with a Kormi grant
        # (workforce.employee_scope honours it); show them the team board.
        'can_view_team_attendance': team_attendance or delegated,
        'can_edit_attendance': team_attendance,
        'can_approve_leave': approve_leave,
        # Time-off statistics on Approvals: Officers see the company, a
        # Responsible the employees they approve for (leave_stats.py).
        'can_view_leave_stats': bool(internal_leave_stats_scope(env)),
        # The directory reads hr.employee, which Odoo opens to HR Officers only.
        'can_view_team': hr_user,
        'can_manage_employees': hr_user,
        'can_view_payroll': has_suite_group('group_dotbd_payroll_visible'),
        # Recruitment (optional app): Interviewer / Officer / Manager groups.
        **_recruitment_access(user),
        # Expenses (optional app): own expenses, and approving others' with
        # the Team Approver / All Approver / Administrator groups.
        **_expense_access(user),
        # Odoo Approvals (Enterprise app): requests and reviewing them.
        **_approvals_access(user),
        'is_manager': hr_user or team_attendance or approve_leave or delegated,
    }



def _payroll_access(env, cfg, user, grant):
    backend = cfg._payroll_backend()
    model = {'native': 'hr.payslip', 'dotbd': 'dotbd.payslip'}.get(backend)
    if not model or model not in env:
        return False
    if user._is_internal():
        return env[model].has_access('read')
    return bool(grant and grant.can_view_payroll)

class KormiAuthController(http.Controller):

    # ── Public: version / reachability probe ────────────────────────────────

    @http.route('/kormi/api/v1/info', type=JSON, auth='public')
    def info(self):
        return ok({
            'service': 'kormiDotHRM',
            'vendor': 'Dot BD Solutions Limited',
            'api_version': 1,
            'odoo_version': release.version,
            'odoo_major': release.version_info[0],
        })

    # ── Public: the ONLY anonymous route in this module ─────────────────────

    @http.route('/kormi/api/v1/auth/session', type=JSON, auth='public', csrf=False,
                methods=['POST'])
    def token_session(self, api_key=None, login=None, **kw):
        """Exchange a mobile token for a session cookie.

        Odoo refuses API keys at /web/session/authenticate: _check_credentials
        only consults res.users.apikeys inside `if not interactive:`, and
        Session.authenticate hardcodes interactive=True. Keys do work on
        /jsonrpc and /xmlrpc, but those return no cookie and cannot reach
        http.route controllers. So we verify the key ourselves.

        This deliberately bypasses the interactive password check, which is why
        it is throttled, logged, and the only auth='public' route here.

        `login` is the user's email. The token alone already identifies the
        account, so this is not needed to resolve the user — it is required
        because a token is a bearer secret that can be copied off a device or
        out of a screenshot, and demanding the matching address turns a stolen
        token on its own into a dead end. A mismatch is logged as an attack,
        not as a typo, and answers with the same generic error as a bad token
        so it cannot be used to enumerate which addresses exist.
        """
        ip = _remote_ip()
        if _throttled(ip):
            _logger.warning('kormi: throttling token exchange from %s', ip)
            return err('rate_limited', 'Too many attempts. Try again shortly.')

        if not api_key:
            return err('api_key_required')

        cfg = request.env['kormi.config'].sudo().get_singleton()
        if cfg.require_login_with_token and not login:
            return err('login_required',
                       'Enter the email address this token was issued to.')

        uid = request.env['res.users.apikeys'].sudo()._check_credentials(
            scope='rpc', key=api_key)
        if not uid:
            _logger.info('kormi: invalid token presented from %s', ip)
            return err('invalid_token')

        user = request.env['res.users'].sudo().browse(uid)
        if not user.exists() or not user.active:
            return err('inactive_user')

        if login:
            supplied = str(login).strip().lower()
            known = {(user.login or '').strip().lower(),
                     (user.email or '').strip().lower()} - {''}
            if supplied not in known:
                _logger.warning(
                    'kormi: token/login mismatch from %s — token belongs to '
                    'uid %s, caller claimed %r', ip, uid, supplied)
                request.env['kormi.audit.log'].sudo().with_user(uid)._record(
                    'auth.login_mismatch', outcome='refused',
                    note='claimed %s' % supplied[:80], ip=ip)
                return err('invalid_token')

        # finalize() skips MFA. That is right for a key and wrong for a human
        # password, so refuse an internal user who has 2FA armed rather than
        # quietly handing out a session that sidesteps it.
        if user._is_internal() and getattr(user, 'totp_enabled', False):
            _logger.warning(
                'kormi: refusing token session for 2FA-enabled internal user %s', uid)
            return err('totp_user_must_use_password')

        device = request.env['kormi.device']._find_by_key_index(api_key)
        if device and device.user_id.id != uid:
            _logger.error('kormi: device %s maps to uid %s but key is uid %s',
                          device.id, device.user_id.id, uid)
            return err('device_mismatch')

        env = request.env(user=uid, su=False)
        request.session['pre_login'] = user.login
        request.session['pre_uid'] = uid
        finalize_session(request.session, env)
        request.env = env
        request.update_context(**request.session.context)

        if device:
            device.touch(ip=ip)

        _logger.info('kormi: token session established for uid %s from %s', uid, ip)
        return ok({
            'uid': uid,
            'login': user.login,
            'name': user.name,
            'is_internal': user._is_internal(),
            'device_id': device.id if device else None,
            'auth_method': 'apikey',
            # None on a lifetime token (the default) — the app has nothing to
            # act on. Only non-null when this admin opted into an expiry.
            'token_expires_on': str(device.expires_on) if device and device.expires_on else None,
            'token_needs_refresh': bool(device and device.needs_refresh()),
        })

    # ── Public: password sign-in, token handled internally ──────────────────

    @http.route('/kormi/api/v1/auth/login', type=JSON, auth='public', csrf=False,
                methods=['POST'])
    def password_login(self, login=None, password=None, label=None,
                       platform=None, app_version=None, **kw):
        """Sign in with email + password. The device token never reaches the user.

        Why this exists even though /auth/session already works: asking an
        employee to copy a 40-character token out of an email and into a phone
        is a support ticket waiting to happen, and it makes HR the manual
        distributor of a secret. Portal users have real passwords in Odoo —
        `_check_credentials` accepts a password for them exactly as it does for
        an internal user — so they can just sign in, and the token becomes an
        implementation detail of *staying* signed in.

        What the app does with the response: store `token` in the OS keystore
        and use /auth/session on every later launch. The user types their
        password once per device, not once per day, and never sees a token.

        Both this and /auth/session share the same throttle, because they are
        both credential oracles and rate-limiting only one of them would just
        move the attack.
        """
        ip = _remote_ip()
        if _throttled(ip):
            _logger.warning('kormi: throttling password login from %s', ip)
            return err('rate_limited', 'Too many attempts. Try again shortly.')

        if not login or not password:
            return err('credentials_required',
                       'Enter your email address and password.')

        credential = {'login': login, 'password': password, 'type': 'password'}
        try:
            authenticate_session(request.session, request.env, credential)
        except Exception as exc:
            # Odoo raises AccessDenied for a bad password, but also for a
            # disabled account and several other cases. Do not relay which:
            # distinguishing them is an account-enumeration oracle.
            _logger.info('kormi: failed password login for %r from %s (%s)',
                         login, ip, type(exc).__name__)
            return err('invalid_credentials',
                       'That email address and password do not match.')

        uid = request.session.get('uid') or request.session.get('pre_uid')
        if not uid:
            return err('invalid_credentials',
                       'That email address and password do not match.')

        # MFA: authenticate() deliberately stops at a *pre*-session when a
        # second factor is armed. Minting a token here would hand out a
        # credential that skips it forever, so refuse and say why.
        if not session_is_logged_in(request.session, uid):
            _logger.warning(
                'kormi: refusing token for uid %s — MFA not satisfied', uid)
            return err('mfa_required',
                       'This account uses two-factor authentication. Sign in '
                       'on the web to use the mobile app.')

        user = request.env['res.users'].sudo().browse(uid)
        request.update_env(user=uid)

        device, key = request.env['kormi.device'].sudo()._enrol(
            user,
            label=label or 'Unknown device',
            platform=platform or 'other',
            app_version=app_version,
            ip=ip,
        )
        request.env['kormi.audit.log'].sudo()._record(
            'auth.password_login', outcome='applied', record=device,
            note=device.label, ip=ip, device=device)

        _logger.info('kormi: password login for uid %s from %s, device %s',
                     uid, ip, device.id)
        return ok({
            'uid': uid,
            'login': user.login,
            'name': user.name,
            'is_internal': user._is_internal(),
            # Returned once so the app can stop using the password. It is the
            # app's job to put this in the keystore, not the user's job to know
            # it exists.
            'token': key,
            'device_id': device.id,
            'expires_on': str(device.expires_on) if device.expires_on else None,
            'auth_method': 'password',
        })

    # ── Authenticated: enrol this device, issue a token ─────────────────────

    @http.route('/kormi/api/v1/auth/enroll', type=JSON, auth='user', methods=['POST'])
    def enroll(self, label=None, platform=None, app_version=None, **kw):
        """Issue a token for the *already authenticated* caller.

        The app calls this once, right after a password login, then stores the
        token and uses /auth/session from then on. Requiring an authenticated
        session here means this endpoint is not itself a credential oracle.
        """
        user = request.env.user
        device, key = request.env['kormi.device']._enrol(
            user,
            label=label or 'Unknown device',
            platform=platform or 'other',
            app_version=app_version,
            ip=_remote_ip(),
        )
        request.env['kormi.audit.log']._record(
            'device.enroll', outcome='applied', record=device,
            note=device.label, ip=_remote_ip(), device=device)
        return ok({
            'token': key,                       # returned once, never again
            'device_id': device.id,
            'expires_on': str(device.expires_on) if device.expires_on else None,
        })

    @http.route('/kormi/api/v1/auth/refresh', type=JSON, auth='user', methods=['POST'])
    def refresh(self, device_id=None, **kw):
        """Rotate this device's token in place, same device row.

        Tokens are lifetime by default (kormi.config.token_lifetime_days = 0);
        access is withdrawn by revoking, not by letting a token expire. This
        endpoint exists for the customers who DO set an expiry and want the
        app to renew silently before it, and as a manual re-key path after a
        suspected leak — call it any time, it is not gated on nearing expiry.
        """
        if not device_id:
            return err('device_id_required')
        device = request.env['kormi.device'].sudo().browse(int(device_id))
        if not device.exists() or device.user_id.id != request.env.uid:
            return err('not_found')
        if device.revoked:
            return err('device_revoked')

        try:
            new_key = device._rotate(ip=_remote_ip())
        except Exception as exc:
            _logger.exception('kormi: refresh failed for device %s', device.id)
            return err('refresh_failed', str(exc)[:200])

        request.env['kormi.audit.log']._record(
            'device.refresh', outcome='applied', record=device,
            note=device.label, ip=_remote_ip(), device=device)
        return ok({
            'token': new_key,
            'device_id': device.id,
            'expires_on': str(device.expires_on) if device.expires_on else None,
        })

    @http.route('/kormi/api/v1/auth/revoke', type=JSON, auth='user', methods=['POST'])
    def revoke(self, device_id=None, all_devices=False, **kw):
        Device = request.env['kormi.device'].sudo()
        domain = [('user_id', '=', request.env.uid), ('revoked', '=', False)]
        if not all_devices:
            if not device_id:
                return err('device_id_required')
            domain.append(('id', '=', int(device_id)))
        devices = Device.search(domain)
        count = len(devices)
        devices._revoke(reason='revoked by user')
        request.env['kormi.audit.log']._record(
            'device.revoke', outcome='applied',
            note='%s device(s)' % count, ip=_remote_ip())
        return ok({'revoked': count})

    # ── Authenticated: what can this backend actually do? ───────────────────

    @http.route('/kormi/api/v1/capabilities', type=JSON, auth='user')
    def capabilities(self):
        """The app builds its entire UI from this. A feature the backend cannot
        serve is never drawn, so there are no dead buttons and no failing calls.
        """
        env = request.env
        models_present = {
            'zk_punches': 'zk.machine.attendance' in env,
            'hikvision_punches': 'hikvision.machine.attendance' in env,
            'devices': 'biometric.device.details' in env,
            'late_checkin': 'late.check.in' in env,
            'leave': 'hr.leave' in env,
            'recruitment': 'hr.applicant' in env,
            'expenses': 'hr.expense' in env,
            # Odoo 18 approves expense reports, 19 and 20 single expenses.
            'expense_reports': 'hr.expense.sheet' in env,
            'approvals': 'approval.request' in env,
        }

        suite = None
        if models_present['zk_punches'] and models_present['hikvision_punches']:
            suite = 'combined'
        elif models_present['zk_punches']:
            suite = 'zkteco'
        elif models_present['hikvision_punches']:
            suite = 'hikvision'

        # All three suites ship identical group XML IDs under different module
        # prefixes, so resolve against whichever is installed.
        def has_suite_group(name):
            for prefix in SUITE_PREFIXES:
                xmlid = '%s.%s' % (prefix, name)
                group = env.ref(xmlid, raise_if_not_found=False)
                if group:
                    return env.user.has_group(xmlid)
            return False

        user = env.user
        grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
        cfg = env['kormi.config'].get_singleton()

        plane = 'internal' if user._is_internal() else 'portal'

        # The About screen reports installation, not inferred model presence:
        # two standalone suites can expose both punch models too.
        installed_names = set(env['ir.module.module'].sudo().search([
            ('name', 'in', list(SUITE_PREFIXES) + list(KORMI_ADDONS) + ['web_enterprise']),
            ('state', '=', 'installed'),
        ]).mapped('name'))
        company = (grant.employee_id.company_id if grant else None) if plane == 'portal' else env.company
        company_info = None
        if company:
            company = company.sudo()
            company_info = {
                'name': company.name or '',
                'address': ', '.join(part for part in [
                    company.street, company.street2, company.city,
                    company.state_id.name, company.zip, company.country_id.name,
                ] if part),
                'email': company.email or '',
                'phone': company.phone or '',
                'website': company.website or '',
            }

        return ok({
            'plane': plane,
            'user': {
                'uid': user.id,
                'name': user.name,
                'is_internal': user._is_internal(),
                'is_portal': user.has_group('base.group_portal'),
            },
            'suite': suite,
            'installed_modules': {name: name in installed_names
                                  for name in SUITE_PREFIXES + KORMI_ADDONS},
            # Which Odoo this is, and which of its newer features it has: the
            # app draws a feature only where the server really offers it
            # (detected from the models, not guessed from the version).
            'platform': {
                'version': release.version_info[0],
                'edition': 'enterprise' if 'web_enterprise' in installed_names else 'community',
            },
            'odoo_features': _odoo_features(env),
            'company': company_info,
            'models': models_present,
            'groups': {
                'hr_user': user.has_group('hr.group_hr_user'),
                'hr_manager': user.has_group('hr.group_hr_manager'),
                'attendance_officer': has_suite_group('group_attendance_officer'),
                'attendance_manager': has_suite_group('group_attendance_manager'),
                'payroll_visible': has_suite_group('group_dotbd_payroll_visible'),
            },
            'grant': {
                'present': bool(grant),
                # The app shapes its navigation from this: an employee gets a
                # single screen, a manager additionally gets their team.
                'role': grant.role if grant else None,
                'is_manager': bool(grant and grant.is_manager),
                'scope_type': grant.scope_type if grant else None,
                'employee_id': grant.employee_id.id if grant else None,
                'can_view_attendance': bool(grant and grant.can_view_attendance),
                'can_edit_attendance': bool(grant and grant.can_edit_attendance),
                'can_checkin_mobile': bool(grant and grant.can_checkin_mobile),
                'can_view_team': bool(grant and grant.can_view_team),
                'can_request_leave': bool(grant and grant.can_request_leave),
                'can_approve_leave': bool(grant and grant.can_approve_leave),
                'can_view_leave_stats': bool(models_present['leave']
                                             and portal_may_view_leave_stats(grant)),
                'can_view_payroll': bool(grant and grant.can_view_payroll),
                # The team's time off, read only (the manager Time off page).
                'can_view_leave': bool(grant and grant.is_manager and grant.can_view_leave
                                       and models_present['leave']),
                # Read-only windows (never create, submit or approve).
                'can_view_expenses': bool(grant and grant.is_manager and grant.can_view_expenses
                                          and 'hr.expense' in env),
                'can_view_approvals': bool(grant and grant.is_manager and grant.can_view_approvals
                                           and 'approval.request' in env),
            } if plane == 'portal' else None,
            # Internal users: what their own Odoo groups allow (see
            # _internal_access). None on the portal plane, where the grant rules.
            'access': (_internal_access(user, has_suite_group, grant)
                       if plane == 'internal' else None),
            # What the app may draw beyond attendance: which payroll (if any)
            # this database has, timesheets, and the time-off balance cards.
            'features': {
                'payroll': cfg._payroll_backend(),
                # Whether this person may open it: their own Odoo rights on the
                # payslip model, or a grant with payroll access.
                'payroll_access': _payroll_access(env, cfg, user, grant),
                'timesheets': cfg._timesheets_enabled(),
                'leave_balance': bool(cfg.show_leave_balance and models_present['leave']),
            },
            'config': {
                'mobile_checkin_enabled': cfg.mobile_checkin_enabled,
                'geofence_enforced': cfg.geofence_enabled,
                'show_sites_on_map': cfg.office_fence_enabled,
                'portal_edit_requires_approval': cfg.portal_edit_requires_approval,
            },
        })

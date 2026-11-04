import hashlib
import hmac
import ipaddress
import logging
import re
import secrets
import socket
import time
from datetime import timedelta

from odoo import _, api, fields, models, tools
from odoo.exceptions import ValidationError

from ..services.compat import get_param

_logger = logging.getLogger(__name__)

TOKEN_PREFIX = 'oc'
LOCK_AFTER_FAILURES = 10
LOCK_MINUTES = 15
DNS_CACHE_SECONDS = 300
HOSTNAME_RE = re.compile(r'^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$')
_dns_cache = {}  # domain -> (expires, frozenset of IPs), per worker


def resolve_domain(domain):
    """IP addresses (A and AAAA) of a domain, cached for a few minutes."""
    now = time.monotonic()
    cached = _dns_cache.get(domain)
    if cached and cached[0] > now:
        return cached[1]
    try:
        ips = frozenset(str(ipaddress.ip_address(info[4][0].split('%')[0]))
                        for info in socket.getaddrinfo(domain, None))
    except (OSError, ValueError):
        _logger.warning("OpenClaw: could not resolve allowed domain %s", domain)
        ips = frozenset()
    _dns_cache[domain] = (now + (DNS_CACHE_SECONDS if ips else 30), ips)
    return ips
HARD_MAX_RECORDS = 1000


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


class OpenclawConnection(models.Model):
    _name = 'openclaw.connection'
    _description = 'OpenClaw Connection'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    user_id = fields.Many2one(
        'res.users', string='Run as User', required=True, tracking=True,
        domain=[('share', '=', False)],
        help="Every call from OpenClaw runs as this user. OpenClaw can never do more "
             "than this user can do in Odoo. Use a dedicated user, not the administrator.")
    company_ids = fields.Many2many(
        'res.company', string='Companies',
        help="Companies OpenClaw may work in. Empty: the user's default company only.")
    responsible_id = fields.Many2one(
        'res.users', string='Responsible', default=lambda self: self.env.user,
        help="Gets the approval requests and security alerts of this connection.")

    # --- access token -------------------------------------------------------
    token_hash = fields.Char(copy=False, groups='base.group_system')
    token_prefix = fields.Char(string='Token Starts With', copy=False, readonly=True, index=True)
    token_expiry = fields.Datetime(string='Token Expires', copy=False, readonly=True, tracking=True)
    token_state = fields.Selection([
        ('none', 'No Token'),
        ('active', 'Active'),
        ('expired', 'Expired'),
        ('locked', 'Locked'),
    ], compute='_compute_token_state')
    bind_first_client = fields.Boolean(
        string='One Client Only', default=True,
        help="The token is locked to the first IP address that uses it. A call from any "
             "other address is refused until you generate a new token.")
    bound_ip = fields.Char(string='Locked to IP', copy=False, readonly=True)
    bound_client = fields.Char(string='Client', copy=False, readonly=True)
    ip_allowlist = fields.Char(
        string='Allowed IPs',
        help="Comma separated IP addresses or networks (e.g. 10.0.0.5, 100.64.0.0/10). "
             "With Allowed Domains also empty: any address.")
    allowed_domains = fields.Char(
        string='Allowed Domains',
        help="Comma separated domain names of the OpenClaw server, e.g. claw.example.com. "
             "Odoo looks up their current IP addresses (DNS) and accepts calls from them. "
             "The domain must point straight at the server, not through a proxy such as "
             "Cloudflare's orange cloud.")
    failed_count = fields.Integer(copy=False, readonly=True)
    locked_until = fields.Datetime(copy=False, readonly=True)
    last_used = fields.Datetime(copy=False, readonly=True)
    last_ip = fields.Char(copy=False, readonly=True)

    # --- what OpenClaw may do ----------------------------------------------
    mode = fields.Selection([
        ('read', 'Read Only'),
        ('write', 'Read and Write'),
        ('full', 'Full (incl. delete)'),
    ], default='read', required=True, tracking=True)
    model_policy = fields.Selection([
        ('all', 'All models the user can access'),
        ('listed', 'Only the models listed below'),
    ], default='all', required=True, tracking=True)
    custom_module_access = fields.Selection([
        ('none', 'No Access'),
        ('read', 'Read Only'),
        ('write', 'Read and Write'),
        ('full', 'Full (incl. delete)'),
    ], string='Custom Modules', default='read', required=True, tracking=True,
        help="One access level for the data of every custom (non-Odoo) module installed now or later. "
             "A model rule for a specific custom model narrows it further.")
    custom_module_names = fields.Text(string='Custom Modules Found', compute='_compute_custom_module_names')
    model_rule_ids = fields.One2many('openclaw.model.rule', 'connection_id', string='Model Rules')
    max_records = fields.Integer(
        default=200, help="Most records one search or read may return (hard limit 1000).")
    rate_limit = fields.Integer(string='Calls per Minute', default=60)
    approval_on_unlink = fields.Boolean(string='Approve Deletes', default=True)
    approval_bulk_threshold = fields.Integer(
        string='Approve Changes Above', default=20,
        help="A write or delete touching more records than this needs approval. 0: never.")
    approval_on_action = fields.Boolean(
        string='Approve Buttons', default=False,
        help="Every button (action) call needs approval, unless the model rule says otherwise.")
    post_chatter_note = fields.Boolean(
        string='Note in Chatter', default=True,
        help="Post a note on records created or changed through OpenClaw.")


    audit_count = fields.Integer(compute='_compute_counts')
    approval_count = fields.Integer(compute='_compute_counts')
    mcp_url = fields.Char(string='API URL', compute='_compute_mcp_url')

    @api.depends('token_prefix', 'token_expiry', 'locked_until')
    def _compute_token_state(self):
        now = fields.Datetime.now()
        for conn in self:
            if not conn.token_prefix:
                conn.token_state = 'none'
            elif conn.locked_until and conn.locked_until > now:
                conn.token_state = 'locked'
            elif conn.token_expiry and conn.token_expiry <= now:
                conn.token_state = 'expired'
            else:
                conn.token_state = 'active'

    def _compute_counts(self):
        for conn in self:
            conn.audit_count = self.env['openclaw.audit'].search_count([('connection_id', '=', conn.id)])
            conn.approval_count = self.env['openclaw.approval'].search_count(
                [('connection_id', '=', conn.id), ('state', '=', 'pending')])

    def _compute_custom_module_names(self):
        names = ', '.join(sorted(self._custom_modules())) or _("None installed")
        for conn in self:
            conn.custom_module_names = names

    @api.model
    def _custom_modules(self):
        """Installed modules not made by Odoo S.A."""
        self.env.cr.execute("""
            SELECT name FROM ir_module_module
             WHERE state = 'installed' AND COALESCE(author, '') NOT ILIKE '%%Odoo S.A.%%'
        """)
        return {row[0] for row in self.env.cr.fetchall()}

    @api.model
    @tools.ormcache()
    def _custom_model_names(self):
        """Models that come only from custom modules (or were created by hand, x_*).

        A standard model that a custom module extends stays standard: its custom fields
        follow the rules of that standard model. Cleared with the registry, so a newly
        installed module is picked up automatically."""
        custom = self._custom_modules()
        self.env.cr.execute("""
            SELECT m.model, array_agg(DISTINCT d.module)
              FROM ir_model m
              LEFT JOIN ir_model_data d ON d.model = 'ir.model' AND d.res_id = m.id
             GROUP BY m.model
        """)
        names = set()
        for model, modules in self.env.cr.fetchall():
            modules = {m for m in (modules or []) if m}
            if model.startswith('x_') or (modules and modules <= custom):
                names.add(model)
        return frozenset(names)

    def _compute_mcp_url(self):
        base = get_param(self.env, 'web.base.url', '')
        for conn in self:
            conn.mcp_url = f"{base.rstrip('/')}/openclaw/mcp"

    def _server_name(self):
        """MCP server name suggested for the OpenClaw config, e.g. odoo_mycompany."""
        self.ensure_one()
        return 'odoo_' + re.sub(r'[^a-z0-9]+', '_', self.env.cr.dbname.lower()).strip('_')

    @api.constrains('user_id')
    def _check_user(self):
        for conn in self:
            if conn.user_id.share:
                raise ValidationError(_("The run-as user must be an internal user."))
            if conn.user_id._is_superuser():
                raise ValidationError(_("OpenClaw cannot run as the superuser (OdooBot)."))

    @api.constrains('ip_allowlist')
    def _check_ip_allowlist(self):
        for conn in self:
            for item in conn._ip_networks_raw():
                try:
                    ipaddress.ip_network(item, strict=False)
                except ValueError:
                    raise ValidationError(_("'%s' is not a valid IP address or network.", item))

    @api.constrains('allowed_domains')
    def _check_allowed_domains(self):
        for conn in self:
            for domain in conn._domains_raw():
                if not HOSTNAME_RE.match(domain):
                    raise ValidationError(_("'%s' is not a valid domain name.", domain))

    @api.constrains('max_records', 'rate_limit', 'approval_bulk_threshold')
    def _check_limits(self):
        for conn in self:
            if conn.max_records < 1 or conn.max_records > HARD_MAX_RECORDS:
                raise ValidationError(_("Max records must be between 1 and %s.", HARD_MAX_RECORDS))
            if conn.rate_limit < 1:
                raise ValidationError(_("Calls per minute must be at least 1."))
            if conn.approval_bulk_threshold < 0:
                raise ValidationError(_("The approval threshold cannot be negative."))

    def _ip_networks_raw(self):
        self.ensure_one()
        return [x.strip() for x in (self.ip_allowlist or '').split(',') if x.strip()]

    def _domains_raw(self):
        self.ensure_one()
        return [x.strip().lower().rstrip('.') for x in (self.allowed_domains or '').split(',') if x.strip()]

    def _source_allowed(self, ip):
        """True when no IP/domain restriction is set, or ip matches one of them."""
        self.ensure_one()
        networks, domains = self._ip_networks_raw(), self._domains_raw()
        if not networks and not domains:
            return True
        if networks and self._ip_in(ip, networks):
            return True
        try:
            ip = str(ipaddress.ip_address(ip))
        except ValueError:
            return False
        return any(ip in resolve_domain(domain) for domain in domains)

    # --- token --------------------------------------------------------------
    def _issue_token(self, days):
        """Create a new token, store only its hash, return the clear token once."""
        self.ensure_one()
        prefix = secrets.token_hex(4)
        token = f"{TOKEN_PREFIX}_{prefix}_{secrets.token_urlsafe(32)}"
        self.sudo().write({
            'token_hash': hash_token(token),
            'token_prefix': prefix,
            'token_expiry': fields.Datetime.now() + timedelta(days=days),
            'bound_ip': False,
            'bound_client': False,
            'failed_count': 0,
            'locked_until': False,
        })
        self.message_post(body=_("New access token generated, valid for %s day(s). "
                                 "Any previous token stops working.", days))
        return token

    def action_generate_token(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Generate Access Token'),
            'res_model': 'openclaw.token.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_connection_id': self.id},
        }

    def action_revoke_token(self):
        for conn in self:
            conn.sudo().write({'token_hash': False, 'token_prefix': False, 'token_expiry': False,
                               'bound_ip': False, 'bound_client': False})
            conn.message_post(body=_("Access token revoked."))

    def action_unlock(self):
        self.sudo().write({'failed_count': 0, 'locked_until': False})

    def action_reset_binding(self):
        for conn in self:
            conn.sudo().write({'bound_ip': False, 'bound_client': False})
            conn.message_post(body=_("Client lock cleared: the next client to connect takes it."))

    @api.model
    def _authenticate(self, token, ip):
        """Return (connection, error). Never raises for a bad token."""
        if not token or not token.startswith(TOKEN_PREFIX + '_') or token.count('_') < 2:
            return None, 'invalid token'
        prefix = token.split('_')[1]
        conn = self.sudo().search([('token_prefix', '=', prefix)], limit=1)
        if not conn:
            return None, 'invalid token'
        now = fields.Datetime.now()
        if not conn.active:
            return None, 'connection archived'
        if conn.locked_until and conn.locked_until > now:
            return None, 'connection locked after failed attempts'
        if not hmac.compare_digest(conn.token_hash or '', hash_token(token)):
            conn._register_failure(ip)
            return None, 'invalid token'
        if conn.token_expiry and conn.token_expiry <= now:
            return None, 'token expired'
        if not conn._source_allowed(ip):
            conn._security_alert(_("Call refused from %s: not in the allowed IPs or domains.", ip))
            return None, 'ip not allowed'
        if conn.bind_first_client:
            if not conn.bound_ip:
                conn.write({'bound_ip': ip})
                conn.message_post(body=_("Token locked to client %s.", ip))
            elif conn.bound_ip != ip:
                conn._security_alert(_("Call refused from %(ip)s: token is locked to %(bound)s.",
                                       ip=ip, bound=conn.bound_ip))
                return None, 'token is locked to another client'
        if not conn.user_id.active:
            return None, 'run-as user archived'
        vals = {'last_used': now, 'last_ip': ip}
        if conn.failed_count:
            vals['failed_count'] = 0
        conn.write(vals)
        return conn, None

    @staticmethod
    def _ip_in(ip, networks):
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return False
        return any(addr in ipaddress.ip_network(n, strict=False) for n in networks)

    def _register_failure(self, ip):
        self.ensure_one()
        count = self.failed_count + 1
        vals = {'failed_count': count}
        if count >= LOCK_AFTER_FAILURES:
            vals['locked_until'] = fields.Datetime.now() + timedelta(minutes=LOCK_MINUTES)
        # commit the counter even though the request itself is refused
        with self.env.registry.cursor() as cr:
            self.with_env(self.env(cr=cr)).sudo().write(vals)
        if count >= LOCK_AFTER_FAILURES:
            self._security_alert(_("%(n)s wrong tokens in a row (last from %(ip)s): "
                                   "connection locked for %(m)s minutes.",
                                   n=count, ip=ip, m=LOCK_MINUTES))

    def _security_alert(self, text):
        """Note in chatter + activity for the responsible user, in its own transaction."""
        self.ensure_one()
        try:
            with self.env.registry.cursor() as cr:
                conn = self.with_env(self.env(cr=cr)).sudo()
                conn.message_post(body=text)
                if conn.responsible_id:
                    conn.activity_schedule(
                        'mail.mail_activity_data_todo', summary=_("OpenClaw security alert"),
                        note=text, user_id=conn.responsible_id.id)
        except Exception:
            _logger.exception("OpenClaw: could not record security alert")

    # --- runtime helpers ----------------------------------------------------
    def _run_env(self):
        """Environment of the run-as user, limited to the allowed companies."""
        self.ensure_one()
        user = self.user_id
        companies = (self.company_ids & user.company_ids) or user.company_id
        main = user.company_id if user.company_id in companies else companies[:1]
        ctx = {
            'allowed_company_ids': [main.id] + (companies - main).ids,
            'lang': user.lang or 'en_US',
            'tz': user.tz,
            'openclaw_connection_id': self.id,
        }
        return self.env(user=user.id, su=False, context=ctx)

    def _check_rate(self):
        self.ensure_one()
        since = fields.Datetime.now() - timedelta(minutes=1)
        used = self.env['openclaw.audit'].sudo().search_count(
            [('connection_id', '=', self.id), ('create_date', '>=', since)])
        return used < self.rate_limit

    def _rule_for(self, model_name):
        self.ensure_one()
        return self.model_rule_ids.filtered(lambda r: r.model == model_name)[:1]

    def action_view_audit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Audit Log'),
            'res_model': 'openclaw.audit', 'view_mode': 'list,form',
            'domain': [('connection_id', '=', self.id)],
        }

    def action_view_approvals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Approvals'),
            'res_model': 'openclaw.approval', 'view_mode': 'list,form',
            'domain': [('connection_id', '=', self.id)],
            'context': {'search_default_pending': 1},
        }

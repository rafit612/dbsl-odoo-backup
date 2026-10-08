#!/usr/bin/python3
"""Self-hosted, tenant-isolated configuration/audio cache for dotbd_voip."""
import base64, csv, fcntl, hashlib, hmac, ipaddress, json, os, re, secrets, shutil, signal, smtplib, socket, ssl, subprocess, sys, threading, time, urllib.parse, urllib.request
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from flask import Flask, abort, flash, g, get_flashed_messages, has_request_context, jsonify, redirect, render_template_string, request, session, url_for
import psycopg2
from psycopg2.extras import RealDictCursor

CONF = Path(os.getenv('MIDDLEWARE_CONF_DIR','/etc/dotbd-voip-middleware/tenants'))
DATA = Path(os.getenv('MIDDLEWARE_DATA_DIR','/var/lib/dotbd-voip-middleware/tenants'))
KEY = Path(os.getenv('MIDDLEWARE_KEY_FILE','/etc/dotbd-voip-middleware/secret.key'))
DB = dict(dbname=os.getenv('DB_NAME','dotbd_voip_middleware'), user=os.getenv('DB_USER','dotbd-middleware'),
          host=os.getenv('DB_HOST','/var/run/postgresql'), port=int(os.getenv('DB_PORT','5432')))
PBX_HOST = os.getenv('PBX_HOST','pbx.example.com')
MIDDLEWARE_URL = os.getenv('MIDDLEWARE_PUBLIC_URL',f'https://{PBX_HOST}')
PUBLIC_IP = os.getenv('PBX_PUBLIC_IP','not detected')
SYNC_MINUTES = int(os.getenv('SYNC_MINUTES','5'))
ASTERISK_MODULE_DIR = os.getenv('ASTERISK_MODULE_DIR','/usr/lib/asterisk/modules')
ASTERISK_DOC_DIR = os.getenv('ASTERISK_DOC_DIR','/usr/share/asterisk/documentation')
LOCAL_MODE = os.getenv('MIDDLEWARE_LOCAL_MODE','0') == '1'
ASTERISK_BIN = os.getenv('ASTERISK_BIN','/usr/sbin/asterisk')
PORTS = {'sip':int(os.getenv('SIP_PORT_BASE','5070')),'ami':int(os.getenv('AMI_PORT_BASE','5038')),
         'http':int(os.getenv('HTTP_PORT_BASE','8088')),'wss':int(os.getenv('WSS_PORT_BASE','8089')),
         'ws_bind':int(os.getenv('WS_BIND_PORT_BASE','5060')),'rtp':int(os.getenv('RTP_PORT_BASE','10000')),
         'ai':int(os.getenv('AI_SOCKET_PORT_BASE','9100')),
         'directory':int(os.getenv('DIRECTORY_PORT_BASE','9200'))}
app = Flask(__name__, static_folder='static')
app.secret_key = os.environ['MIDDLEWARE_SESSION_KEY']
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=not LOCAL_MODE,
                  MAX_CONTENT_LENGTH=2*1024*1024)
_BLOCKED_IP_CACHE = {'expires': 0.0, 'addresses': set()}
_BLOCKED_IP_LOCK = threading.Lock()
_EVENT_RETENTION_LOCK = threading.Lock()
_LAST_EVENT_PURGE = 0.0
_LAST_GATEWAY_PURGE = 0.0
_RDAP_CACHE = {}
_RDAP_CACHE_LOCK = threading.Lock()

SHELL = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>Dot BD VoIP Middleware</title><link rel="stylesheet" href="{{url_for('static',filename='middleware.css',v='1.3.11')}}"></head>
<body><header class="topbar"><a class="brand" href="{{url_for('dashboard') if user else url_for('login')}}"><span class="brand-mark">DB</span><span>Dot BD <b>VoIP</b><small>Middleware operations</small></span></a>{% if user %}<nav class="topnav"><a href="{{url_for('dashboard')}}">Overview</a><a href="{{url_for('security_page')}}">Security monitor</a><a href="{{url_for('gateway_companies_page')}}">Gateway companies</a><a href="{{url_for('audit_page')}}">Audit log</a><a href="{{url_for('mail_settings')}}">Email &amp; security</a></nav><div class="account"><span>{{user}}</span><a class="signout" href="{{url_for('logout')}}">Sign out</a></div>{% endif %}</header><main>{% for m in messages %}<div class="flash" role="status">{{m}}</div>{% endfor %}{{body|safe}}</main><footer>Dot BD Solutions · Middleware control plane</footer></body></html>'''
DASH = '''<div class="page-heading"><div><div class="eyebrow">OPERATIONS</div><h1>VoIP Middleware</h1><p class="muted">A private PBX bridge for each connected Odoo company.</p></div></div><div class="grid"><section class="card"><b>PBX host</b><p>{{host}}</p><span class="muted">Allow this server IP in Odoo: {{ip}}</span></section><section class="card"><b>Configuration sync</b><p>Per company</p><span class="muted">Set each interval in the Odoo PBX provider.</span></section><section class="card"><b>Connected companies</b><p class="stat-value">{{tenants|length}}</p></section></div>
<section class="card"><h2>Connect Odoo automatically</h2><p>Create a short-lived, single-use pairing token here, then paste the middleware URL and token into the Odoo PBX provider and press <b>Connect Middleware</b>. Odoo will send its protected Configuration Link and receive its PBX connection values automatically. Set the refresh interval in the provider’s Middleware Pairing tab in Odoo.</p><form method="post" action="{{url_for('create_pairing')}}"><input type="hidden" name="csrf" value="{{csrf}}"><div class="grid"><div><label>Company / PBX label</label><input name="label" maxlength="120" required></div><div><label>Organization (group multiple PBXs)</label><input name="organization_name" maxlength="120" placeholder="Dot BD Solutions Limited"></div><div><label>Token expires in</label><select name="ttl"><option value="3600">1 hour</option><option value="86400" selected>24 hours</option><option value="604800">7 days</option></select></div></div><button>Create one-time pairing token</button></form>{% if pairing %}<div class="flash"><b>Copy this token now. It is shown only once.</b><p>{{pairing.organization_name}} / {{pairing.label}} · expires {{pairing.expires}}</p><input readonly value="{{pairing.token}}"><p class="muted">Middleware URL: {{middleware_url}}</p></div>{% endif %}</section>
<section class="card"><h2>Add a company manually</h2><form method="post" action="{{url_for('add_tenant')}}"><input type="hidden" name="csrf" value="{{csrf}}"><div class="grid"><div><label>PBX / site label</label><input name="name" maxlength="120" required></div><div><label>Organization (group multiple PBXs)</label><input name="organization_name" maxlength="120" placeholder="Dot BD Solutions Limited"></div><div><label>Odoo server IP/CIDR (AMI access allow-list)</label><input name="odoo_ip" placeholder="203.0.113.10" required></div></div><label>Odoo managed PBX Configuration Link (ending in /pjsip)</label><input name="config_url" type="url" placeholder="https://odoo.example.com/dotbd_voip/asterisk/TOKEN/pjsip?db=DATABASE" required><p class="muted">The link contains a secret. Middleware encrypts it at rest. Allow {{ip}} in the Odoo provider's Asterisk source IP list.</p><button>Add tenant and isolated PBX</button></form></section>
<section class="card"><h2>Companies</h2><div class="table-wrap"><table><thead><tr><th>Tenant</th><th>Status</th><th>Sync</th><th>Refresh</th><th>Last error</th><th>Ports</th><th>Actions</th></tr></thead><tbody>{% for t in tenants %}{% set p=ports(t.slot) %}<tr><td><b>{{t.name}}</b><div class="muted">{{t.organization_name or t.name}} · {{t.slug}}</div><a href="{{url_for('tenant_detail',slug=t.slug)}}">Storage, SIP &amp; files →</a></td><td><span class="pill {{'off' if not t.active else ''}}">{{'Active' if t.active else 'Inactive'}}</span></td><td>{{t.sync_status}}<div class="muted">{{t.synced_at or 'Not synced'}}</div></td><td>{{t.sync_minutes}} min</td><td>{{t.sync_error or '—'}}</td><td><code>WSS/HTTP {{p.wss if not local else p.http}} · SIP {{p.sip}} · AMI {{p.ami}}</code><br><span class="muted">RTP {{p.rtp_start}}–{{p.rtp_end}}</span></td><td><form class="inline" method="post" action="{{url_for('sync_tenant_route',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button>Sync now</button></form><form class="inline" method="post" action="{{url_for('restart_tenant',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">Restart PBX</button></form><form class="inline" method="post" action="{{url_for('toggle',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">{{'Suspend' if t.active else 'Activate'}}</button></form></td></tr>{% else %}<tr><td colspan="7">No tenants yet.</td></tr>{% endfor %}</tbody></table></div></section>
<section class="card"><h2>Odoo provider connection</h2><p>Use <code>wss://{{host}}:PORT/ws</code> and SIP domain <code>{{host}}</code>. Set the provider's AMI host to {{host}} and use its assigned AMI port/user/password. Restrict AMI to the Odoo server IP. Only the listed WSS/SIP/RTP ports need carrier/user firewall access.</p></section>'''

def db(): return psycopg2.connect(**DB, cursor_factory=RealDictCursor)

def init_db():
    with db() as c, c.cursor() as q:
        q.execute('''CREATE TABLE IF NOT EXISTS admins(
          username text primary key,password_hash text not null,email text not null default '')''')
        q.execute("ALTER TABLE admins ADD COLUMN IF NOT EXISTS email text NOT NULL DEFAULT ''")
        q.execute('''CREATE TABLE IF NOT EXISTS middleware_settings(
          singleton boolean primary key default true check(singleton),admin_email text not null default '',
          smtp_host text not null default '',smtp_port integer not null default 587,
          smtp_security text not null default 'starttls',smtp_username text not null default '',
          smtp_password_enc text not null default '',smtp_from_email text not null default '',
          smtp_from_name text not null default 'Dot BD VoIP Middleware',otp_required boolean not null default false,
          updated_at timestamptz not null default now())''')
        q.execute('INSERT INTO middleware_settings(singleton) VALUES(true) ON CONFLICT(singleton) DO NOTHING')
        q.execute('''CREATE TABLE IF NOT EXISTS admin_otp_challenges(
          id text primary key,username text not null,email text not null,purpose text not null,
          code_hash text not null,attempts integer not null default 0,expires_at timestamptz not null,
          used_at timestamptz,created_at timestamptz not null default now())''')
        q.execute('''CREATE TABLE IF NOT EXISTS auth_attempts(
          id bigserial primary key,subject_hash text not null,created_at timestamptz not null default now())''')
        q.execute('CREATE INDEX IF NOT EXISTS auth_attempts_recent_idx ON auth_attempts(subject_hash,created_at)')
        q.execute('''CREATE TABLE IF NOT EXISTS mail_alert_state(
          event_key text primary key,last_sent timestamptz not null default now())''')
        q.execute('''CREATE TABLE IF NOT EXISTS tenants(id bigserial primary key,slug text unique not null,name text not null,
          active boolean not null default true,config_url_enc text not null,odoo_ip text not null,slot integer unique not null,
          synced_at timestamptz,sync_status text not null default 'pending',sync_error text not null default '',sync_minutes integer not null default 5,
          ami_password_enc text not null,created_at timestamptz not null default now())''')
        q.execute('ALTER TABLE tenants ADD COLUMN IF NOT EXISTS sync_minutes integer NOT NULL DEFAULT 5')
        q.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS organization_name text NOT NULL DEFAULT ''")
        q.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS sync_token_hash text NOT NULL DEFAULT ''")
        q.execute('''CREATE TABLE IF NOT EXISTS audit_log(id bigserial primary key,tenant_slug text not null default '',
          action text not null,detail text not null default '',created_at timestamptz not null default now())''')
        q.execute('ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS source_ip inet')
        q.execute("ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS actor_username text NOT NULL DEFAULT ''")
        q.execute('''CREATE TABLE IF NOT EXISTS security_events(
          id bigserial primary key,created_at timestamptz not null default now(),tenant_slug text not null default '',
          source_ip inet,event_type text not null,severity text not null default 'low',actor_username text not null default '',
          method text not null default '',endpoint text not null default '',status_code integer not null default 0,
          user_agent text not null default '',detail text not null default '')''')
        q.execute("ALTER TABLE security_events ADD COLUMN IF NOT EXISTS country_code varchar(2)")
        q.execute('CREATE INDEX IF NOT EXISTS security_events_time_idx ON security_events(created_at DESC)')
        q.execute('CREATE INDEX IF NOT EXISTS security_events_ip_time_idx ON security_events(source_ip,created_at DESC)')
        q.execute('CREATE INDEX IF NOT EXISTS security_events_type_time_idx ON security_events(event_type,created_at DESC)')
        q.execute('''CREATE TABLE IF NOT EXISTS blocked_ips(
          address inet primary key,reason text not null default '',added_by text not null default '',
          created_at timestamptz not null default now())''')
        q.execute('''CREATE TABLE IF NOT EXISTS metric_samples(
          id bigserial primary key,tenant_slug text not null default '',sampled_at timestamptz not null default now(),
          load_1m real not null default 0,ram_pct real not null default 0,disk_pct real not null default 0,
          tenant_bytes bigint not null default 0,active_calls integer not null default 0,
          network_rx_bytes bigint,network_tx_bytes bigint)''')
        q.execute('ALTER TABLE metric_samples ADD COLUMN IF NOT EXISTS network_rx_bytes bigint')
        q.execute('ALTER TABLE metric_samples ADD COLUMN IF NOT EXISTS network_tx_bytes bigint')
        q.execute('CREATE INDEX IF NOT EXISTS metric_samples_tenant_time_idx ON metric_samples(tenant_slug,sampled_at DESC)')
        q.execute('CREATE INDEX IF NOT EXISTS metric_samples_time_idx ON metric_samples(sampled_at)')
        q.execute('''CREATE TABLE IF NOT EXISTS pairing_tokens(token_hash text primary key,label text not null,
          expires_at timestamptz not null,used_at timestamptz,used_tenant_slug text,token_enc text,
          created_at timestamptz not null default now())''')
        q.execute('ALTER TABLE pairing_tokens ADD COLUMN IF NOT EXISTS token_enc text')
        q.execute("ALTER TABLE pairing_tokens ADD COLUMN IF NOT EXISTS organization_name text NOT NULL DEFAULT ''")
        q.execute('''CREATE TABLE IF NOT EXISTS gateway_companies(
          id bigserial primary key,slug text unique not null,name text not null,
          active boolean not null default true,token_hash text not null,token_enc text,
          allowed_networks text[] not null default '{}',requests_per_minute integer not null default 60,
          request_total bigint not null default 0,bytes_in bigint not null default 0,bytes_out bigint not null default 0,
          last_seen timestamptz,created_at timestamptz not null default now())''')
        q.execute('''CREATE TABLE IF NOT EXISTS gateway_events(
          id bigserial primary key,company_slug text not null references gateway_companies(slug) ON DELETE CASCADE,
          created_at timestamptz not null default now(),source_ip inet,event_type text not null,
          severity text not null default 'low',method text not null default '',route text not null default '',
          status_code integer not null default 0,bytes_in bigint not null default 0,bytes_out bigint not null default 0,
          detail text not null default '')''')
        q.execute("ALTER TABLE gateway_events ADD COLUMN IF NOT EXISTS country_code varchar(2)")
        q.execute('CREATE INDEX IF NOT EXISTS gateway_events_time_idx ON gateway_events(created_at DESC)')
        q.execute('CREATE INDEX IF NOT EXISTS gateway_events_company_time_idx ON gateway_events(company_slug,created_at DESC)')
        q.execute('CREATE INDEX IF NOT EXISTS gateway_events_ip_time_idx ON gateway_events(source_ip,created_at DESC)')
        q.execute('select count(*) n from admins')
        if not q.fetchone()['n']:
            q.execute('insert into admins(username,password_hash,email) values(%s,%s,%s)',
                      (os.environ['BOOTSTRAP_USER'],os.environ['BOOTSTRAP_PASSWORD_HASH'],
                       os.getenv('BOOTSTRAP_ADMIN_EMAIL','').strip().lower()))

def hash_password(password):
    salt=secrets.token_bytes(16); digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,310000)
    return base64.urlsafe_b64encode(salt+digest).decode()

def check_password(password,encoded):
    raw=base64.urlsafe_b64decode(encoded); return hmac.compare_digest(raw[16:],hashlib.pbkdf2_hmac('sha256',password.encode(),raw[:16],310000))

def seal(value):
    nonce=secrets.token_bytes(12); return base64.urlsafe_b64encode(nonce+AESGCM(KEY.read_bytes()).encrypt(nonce,value.encode(),b'dotbd-tenant-v1')).decode()

def unseal(value):
    raw=base64.urlsafe_b64decode(value); return AESGCM(KEY.read_bytes()).decrypt(raw[:12],raw[12:],b'dotbd-tenant-v1').decode()

def admin_settings():
    with db() as c,c.cursor() as q:
        q.execute('select * from middleware_settings where singleton=true'); row=q.fetchone()
    return row

def smtp_send(recipient, subject, body):
    settings=admin_settings()
    if not settings or not settings['smtp_host'] or not settings['smtp_from_email']:
        raise RuntimeError('Configure an SMTP host and sender address first.')
    message=EmailMessage()
    message['Subject']=subject
    message['From']=formataddr((settings['smtp_from_name'],settings['smtp_from_email']))
    message['To']=recipient
    message.set_content(body)
    password=unseal(settings['smtp_password_enc']) if settings['smtp_password_enc'] else ''
    timeout=12
    if settings['smtp_security']=='ssl':
        with smtplib.SMTP_SSL(settings['smtp_host'],settings['smtp_port'],timeout=timeout,
                              context=ssl.create_default_context()) as client:
            if settings['smtp_username']: client.login(settings['smtp_username'],password)
            client.send_message(message)
    elif settings['smtp_security']=='starttls':
        with smtplib.SMTP(settings['smtp_host'],settings['smtp_port'],timeout=timeout) as client:
            client.ehlo(); client.starttls(context=ssl.create_default_context()); client.ehlo()
            if settings['smtp_username']: client.login(settings['smtp_username'],password)
            client.send_message(message)
    else:
        raise RuntimeError('SMTP encryption must use SSL or STARTTLS.')

def issue_otp(username, email, purpose):
    code=f'{secrets.randbelow(1_000_000):06d}'
    challenge_id=secrets.token_urlsafe(24)
    digest=hmac.new(KEY.read_bytes(),f'{challenge_id}:{purpose}:{username}:{code}'.encode(),hashlib.sha256).hexdigest()
    with db() as c,c.cursor() as q:
        q.execute("select count(*) n from admin_otp_challenges where username=%s and purpose=%s and created_at>now()-interval '15 minutes'",(username,purpose))
        if q.fetchone()['n']>=5:raise RuntimeError('Too many verification codes were requested. Wait 15 minutes and try again.')
        q.execute('update admin_otp_challenges set used_at=now() where username=%s and purpose=%s and used_at is null',(username,purpose))
        q.execute('''INSERT INTO admin_otp_challenges(id,username,email,purpose,code_hash,expires_at)
                     VALUES(%s,%s,%s,%s,%s,now()+interval '10 minutes')''',
                  (challenge_id,username,email,purpose,digest))
    label='sign-in' if purpose=='login' else 'password reset'
    try:
        smtp_send(email,f'Dot BD Middleware {label} code',
                  f'Your {label} verification code is {code}. It expires in 10 minutes. If you did not request it, ignore this email.')
    except Exception:
        with db() as c,c.cursor() as q:q.execute('delete from admin_otp_challenges where id=%s',(challenge_id,))
        raise
    return challenge_id

def verify_otp(challenge_id, email, code, purpose):
    with db() as c,c.cursor() as q:
        q.execute('''SELECT * FROM admin_otp_challenges WHERE id=%s AND email=%s AND purpose=%s
                     AND used_at IS NULL AND expires_at>now() AND attempts<5 FOR UPDATE''',
                  (challenge_id,email,purpose)); row=q.fetchone()
        if not row:return False
        digest=hmac.new(KEY.read_bytes(),f'{challenge_id}:{purpose}:{row["username"]}:{code}'.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(digest,row['code_hash']):
            q.execute('update admin_otp_challenges set attempts=attempts+1 where id=%s',(challenge_id,))
            return False
        q.execute('update admin_otp_challenges set used_at=now() where id=%s',(challenge_id,))
        return row['username']

def auth_subject_hash(username):
    return hashlib.sha256(f'{username.strip().lower()}|{request_source_ip()}'.encode()).hexdigest()

def auth_is_limited(username):
    with db() as c,c.cursor() as q:
        q.execute("select count(*) n from auth_attempts where subject_hash=%s and created_at>now()-interval '15 minutes'",
                  (auth_subject_hash(username),)); return q.fetchone()['n']>=8

def record_auth_failure(username):
    with db() as c,c.cursor() as q:
        q.execute('insert into auth_attempts(subject_hash) values(%s)',(auth_subject_hash(username),))
        q.execute("delete from auth_attempts where created_at<now()-interval '1 day'")

def send_admin_alert(event_key,subject,body):
    settings=admin_settings()
    if not settings or not settings['admin_email'] or not settings['smtp_host'] or not settings['smtp_from_email']:
        return False
    with db() as c,c.cursor() as q:
        q.execute('''INSERT INTO mail_alert_state(event_key,last_sent) VALUES(%s,now())
                     ON CONFLICT(event_key) DO UPDATE SET last_sent=now()
                     WHERE mail_alert_state.last_sent<now()-interval '30 minutes' RETURNING event_key''',(event_key,))
        allowed=bool(q.fetchone())
    if not allowed:return False
    try:smtp_send(settings['admin_email'],subject,body);return True
    except Exception:
        with db() as c,c.cursor() as q:q.execute("update mail_alert_state set last_sent=now()-interval '31 minutes' where event_key=%s",(event_key,))
        return False

def signed(fn):
    from functools import wraps
    @wraps(fn)
    def wrap(*a,**kw):
        if not session.get('user'): return redirect(url_for('login',next=request.path))
        return fn(*a,**kw)
    return wrap

def csrf_valid(key='csrf'):
    """Both tokens must exist: two empty strings compare equal, which let a
    cross-site POST through the sign-in and recovery forms before a session."""
    sent,expected=str(request.form.get('csrf','')),str(session.get(key,''))
    return bool(sent) and bool(expected) and hmac.compare_digest(sent,expected)

def check_csrf():
    if not csrf_valid('csrf'): abort(400)

def html(body,user=None): return render_template_string(SHELL,body=body,user=user or session.get('user',''),messages=get_flashed_messages())

def rdap_url_allowed(url):
    parsed=urllib.parse.urlsplit(url)
    host=parsed.hostname or ''
    domains=('arin.net','ripe.net','apnic.net','lacnic.net','afrinic.net')
    return parsed.scheme=='https' and (host=='rdap.org' or any(host==domain or host.endswith('.'+domain) for domain in domains))

class _SafeRdapRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not rdap_url_allowed(newurl):return None
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch_rdap_record(address,refresh=False):
    """Fetch a registry record for a validated public IP, caching it in process memory."""
    key=address.compressed
    now=time.monotonic()
    with _RDAP_CACHE_LOCK:
        cached=_RDAP_CACHE.get(key)
        if cached and not refresh and now-cached['cached_at']<6*60*60:
            return cached['record'],cached['fetched_at'],None
    url=f'https://rdap.org/ip/{urllib.parse.quote(key,safe=".:")}'
    req=urllib.request.Request(url,headers={'Accept':'application/rdap+json, application/json',
                                           'User-Agent':'DotBDVoIPMiddleware/1.3.11'})
    try:
        with urllib.request.build_opener(_SafeRdapRedirects()).open(req,timeout=8) as response:
            if not rdap_url_allowed(response.geturl()):
                raise ValueError('RDAP redirected to an untrusted registry host')
            raw=response.read(1_500_001)
        if len(raw)>1_500_000:
            raise ValueError('RDAP response is too large')
        record=json.loads(raw.decode('utf-8'))
        if not isinstance(record,dict):
            raise ValueError('RDAP returned an unexpected response')
    except (OSError,ValueError,UnicodeError,json.JSONDecodeError) as exc:
        return None,None,str(exc)[:180]
    fetched_at=time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime())
    with _RDAP_CACHE_LOCK:
        if len(_RDAP_CACHE)>=256:
            oldest=min(_RDAP_CACHE,key=lambda item:_RDAP_CACHE[item]['cached_at'])
            _RDAP_CACHE.pop(oldest,None)
        _RDAP_CACHE[key]={'record':record,'cached_at':time.monotonic(),'fetched_at':fetched_at}
    return record,fetched_at,None

def rdap_summary(record):
    """Extract useful public allocation details without rendering the raw JSON by default."""
    def text(value):
        if isinstance(value,str):return value[:300]
        if isinstance(value,(int,float)):return str(value)
        return ''
    def vcard(entity):
        card=entity.get('vcardArray')
        return card[1] if isinstance(card,list) and len(card)>1 and isinstance(card[1],list) else []
    organizations=[];abuse_contacts=[]
    for entity in record.get('entities',[]) if isinstance(record.get('entities'),list) else []:
        if not isinstance(entity,dict):continue
        roles=entity.get('roles') if isinstance(entity.get('roles'),list) else []
        name='';email='';address=''
        for prop in vcard(entity):
            if not isinstance(prop,list) or len(prop)<4:continue
            field=str(prop[0]).lower();value=prop[3]
            if field in ('fn','org'):
                if isinstance(value,list):value=' '.join(str(part) for part in value if part)
                name=name or text(value)
            elif field=='email':email=text(value)
            elif field=='adr':
                label=prop[1].get('label') if isinstance(prop[1],dict) else ''
                address=text(label or value if not isinstance(value,list) else label or ', '.join(str(part) for part in value if part))
        if ('org' in roles or 'registrant' in roles) and name:organizations.append(name)
        if 'abuse' in roles and email:
            abuse_contacts.append({'name':name or 'Abuse contact','email':email,'address':address})
    events=[]
    for item in record.get('events',[]) if isinstance(record.get('events'),list) else []:
        if isinstance(item,dict) and text(item.get('eventAction')):
            events.append({'action':text(item.get('eventAction')).replace('_',' ').title(),
                           'date':text(item.get('eventDate'))})
    remarks=[]
    for item in record.get('remarks',[]) if isinstance(record.get('remarks'),list) else []:
        if isinstance(item,dict):
            remarks.extend(text(line) for line in item.get('description',[]) if text(line))
    cidrs=[]
    for item in record.get('cidr0_cidrs',[]) if isinstance(record.get('cidr0_cidrs'),list) else []:
        if isinstance(item,dict):
            prefix=text(item.get('v4prefix') or item.get('v6prefix'));length=text(item.get('length'))
            if prefix and length:cidrs.append(f'{prefix}/{length}')
    registry='Not identified'
    registry_names={'arin.net':'ARIN','ripe.net':'RIPE NCC','apnic.net':'APNIC','lacnic.net':'LACNIC','afrinic.net':'AFRINIC'}
    for link in record.get('links',[]) if isinstance(record.get('links'),list) else []:
        if not isinstance(link,dict) or link.get('rel')!='self':continue
        host=urllib.parse.urlsplit(text(link.get('href'))).hostname or ''
        registry=next((name for domain,name in registry_names.items() if host==domain or host.endswith('.'+domain)),registry)
        if registry!='Not identified':break
    return {'network_name':text(record.get('name')) or 'Unlisted network',
            'handle':text(record.get('handle')) or '—','type':text(record.get('type')) or '—',
            'start':text(record.get('startAddress')) or '—','end':text(record.get('endAddress')) or '—',
            'cidrs':cidrs,'country':text(record.get('country')),'parent':text(record.get('parentHandle')) or '—',
            'status':', '.join(text(s) for s in record.get('status',[]) if text(s)) or '—',
            'organization':', '.join(dict.fromkeys(organizations)) or 'Not stated by registry',
            'registry':registry,'abuse_contacts':abuse_contacts,'events':events,'remarks':remarks,
            'asn':text(record.get('asn')) or 'Not supplied by this registry response'}

@app.after_request
def security_headers(response):
    response.headers.setdefault('X-Content-Type-Options','nosniff')
    response.headers.setdefault('X-Frame-Options','DENY')
    response.headers.setdefault('Referrer-Policy','same-origin')
    response.headers.setdefault('Permissions-Policy','camera=(), geolocation=(), microphone=()')
    response.headers.setdefault('Content-Security-Policy',"default-src 'self'; style-src 'self'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'self'")
    if session.get('user') or request.path.startswith(('/login','/forgot-password','/reset-password')):
        response.headers.setdefault('Cache-Control','no-store')
    if not LOCAL_MODE:response.headers.setdefault('Strict-Transport-Security','max-age=31536000; includeSubDomains')
    record_http_event(response)
    return response

def request_source_ip():
    # Gunicorn listens only on loopback behind our Nginx vhost. Trust its
    # overwritten X-Real-IP header only when the TCP peer is that local proxy.
    peer=(request.remote_addr or '').strip()
    try:
        peer_ip=ipaddress.ip_address(peer)
        if peer_ip.is_loopback:
            forwarded=(request.headers.get('X-Real-IP') or '').strip()
            if forwarded:
                try:return ipaddress.ip_address(forwarded).compressed
                except ValueError:pass
        return peer_ip.compressed
    except ValueError:
        return ''

def request_country_code():
    """Return Cloudflare's country hint for display only; never use it for access control."""
    code=(request.headers.get('CF-IPCountry') or '').strip().upper()
    return code if re.fullmatch(r'[A-Z]{2}',code) else ''

def classify_user_agent(value):
    """Summarize a stored user-agent without adding a parser dependency."""
    agent=(value or '').casefold()
    if not agent:return 'Unknown device','Unknown browser','Unknown OS'
    device='Bot / automated client' if re.search(r'(bot|crawler|spider|curl/|wget/|python-requests|go-http-client|httpx)',agent) else (
        'Tablet' if 'ipad' in agent or 'tablet' in agent else
        'Mobile' if re.search(r'(mobile|iphone|android)',agent) else 'Desktop / other')
    browser=('Microsoft Edge' if 'edg/' in agent else 'Opera' if 'opr/' in agent or 'opera' in agent else
             'Firefox' if 'firefox/' in agent else 'Chrome' if 'chrome/' in agent or 'crios/' in agent else
             'Safari' if 'safari/' in agent else 'curl / command line' if 'curl/' in agent else
             'wget / command line' if 'wget/' in agent else 'Unknown browser')
    os_name=('Android' if 'android' in agent else 'iOS / iPadOS' if 'iphone' in agent or 'ipad' in agent else
             'Windows' if 'windows' in agent else 'macOS' if 'mac os' in agent or 'macintosh' in agent else
             'Linux' if 'linux' in agent else 'Unknown OS')
    return device,browser,os_name

def blocked_ip_addresses():
    now=time.monotonic()
    if now < _BLOCKED_IP_CACHE['expires']:
        return _BLOCKED_IP_CACHE['addresses']
    with _BLOCKED_IP_LOCK:
        now=time.monotonic()
        if now >= _BLOCKED_IP_CACHE['expires']:
            with db() as c,c.cursor() as q:
                q.execute('select host(address) address from blocked_ips')
                _BLOCKED_IP_CACHE['addresses']={row['address'] for row in q.fetchall()}
            _BLOCKED_IP_CACHE['expires']=now+2.0
    return _BLOCKED_IP_CACHE['addresses']

@app.before_request
def enforce_blocked_ip():
    source_ip=request_source_ip()
    if source_ip and source_ip in blocked_ip_addresses():
        g.security_event_type='blocked_request'
        g.security_event_detail='Request rejected by the middleware HTTP IP block list.'
        return 'Access denied',403

def record_http_event(response):
    """Store request metadata only; never capture bodies, credentials, cookies, or query strings."""
    global _LAST_EVENT_PURGE
    endpoint=request.endpoint or 'unmatched_route'
    if endpoint in ('static','health','api_metrics','api_security_metrics','gateway_activity'):
        return
    source_ip=request_source_ip()
    country_code=request_country_code()
    user_agent=(request.headers.get('User-Agent') or '')[:300]
    agent=user_agent.casefold()
    scanner=bool(re.search(r'(sqlmap|nikto|nmap|masscan|zgrab|dirbuster|gobuster|wpscan|acunetix)',agent))
    crawler=bool(re.search(r'(bot|crawler|spider|scraper|archive|curl/|wget/|python-requests|go-http-client|httpx)',agent))
    path=request.path.casefold()
    probe_patterns=(('/.env','environment-file probe'),('/.git','git metadata probe'),
                    ('wp-admin','wordpress probe'),('wp-login','wordpress login probe'),
                    ('phpmyadmin','phpmyadmin probe'),('actuator','actuator probe'),
                    ('/etc/passwd','system-file probe'),('../','path traversal probe'),
                    ('xmlrpc.php','xml-rpc probe'))
    probe=next((label for marker,label in probe_patterns if marker in path),False)
    status=int(response.status_code or 0)
    if hasattr(g,'security_event_type'):
        event_type=g.security_event_type
        detail=getattr(g,'security_event_detail','')
        severity='high' if event_type in ('blocked_request','auth_failure','scanner_probe') else 'medium'
    elif endpoint in ('login','verify_login') and request.method=='POST':
        event_type='auth_success' if status==302 else 'auth_failure'
        detail='Administrator sign-in completed.' if status==302 else 'Administrator sign-in failed or was rate-limited.'
        severity='low' if status==302 else 'high'
    elif probe or scanner:
        event_type='scanner_probe'
        detail=probe or 'Automated security scanner user-agent detected.'
        severity='high'
    elif status in (401,403,429) or status>=500:
        event_type='http_security_error'
        detail=f'HTTP {status} response.'
        severity='medium' if status<500 else 'high'
    elif crawler:
        event_type='crawler_traffic'
        detail='Automated crawler or command-line client user-agent detected.'
        severity='low'
    elif endpoint.startswith('api_') or endpoint in ('enroll','sync_tenant_api'):
        event_type='api_activity'
        detail='Middleware API request.'
        severity='low'
    elif session.get('user'):
        event_type='admin_activity'
        detail='Authenticated control-panel request.'
        severity='low'
    else:
        event_type='public_request'
        detail='Unauthenticated public HTTP request.'
        severity='low'
    if status==404 and event_type=='public_request':
        event_type='unmatched_route'
        detail='Request did not match a middleware endpoint.'
        severity='medium'
    actor=session.get('user','')[:120]
    tenant_slug=(request.view_args or {}).get('slug','')[:80]
    route_template=(request.url_rule.rule if request.url_rule else 'unmatched_route')[:120]
    try:
        with db() as c,c.cursor() as q:
            q.execute('''INSERT INTO security_events
                (tenant_slug,source_ip,event_type,severity,actor_username,method,endpoint,status_code,user_agent,detail,country_code)
                VALUES(%s,CAST(NULLIF(%s,'') AS inet),%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                (tenant_slug,source_ip,event_type,severity,actor,request.method[:12],route_template,status,
                 user_agent,detail[:300],country_code or None))
            now=time.monotonic()
            if now-_LAST_EVENT_PURGE>3600:
                with _EVENT_RETENTION_LOCK:
                    if now-_LAST_EVENT_PURGE>3600:
                        q.execute("delete from security_events where created_at < now()-interval '30 days'")
                        _LAST_EVENT_PURGE=now
        if event_type=='scanner_probe':
            threading.Thread(target=send_admin_alert,
                args=(f'security-scanner:{source_ip}', 'Middleware security scanner signal',
                      f'A scanner or common probe pattern was detected from {source_ip or "unknown"}.\n'
                      f'Endpoint: {endpoint}; HTTP status: {status}; signal: {detail[:160]}.\n'
                      'Review the Security monitor trail before blocking the address.'), daemon=True).start()
        elif event_type=='auth_failure' and source_ip:
            with db() as c,c.cursor() as q:
                q.execute("select count(*) n from security_events where source_ip=%s and event_type='auth_failure' and created_at>now()-interval '15 minutes'",(source_ip,))
                failures=q.fetchone()['n']
            if failures>=5:
                threading.Thread(target=send_admin_alert,
                    args=(f'security-auth-failure:{source_ip}', 'Repeated middleware sign-in failures',
                          f'{failures} administrator sign-in failures were recorded from {source_ip} in the last 15 minutes. Review the Security monitor and block the HTTP source if appropriate.'), daemon=True).start()
    except Exception:
        app.logger.warning('Could not store middleware security event metadata.')

def invalidate_blocked_ip_cache():
    _BLOCKED_IP_CACHE['expires']=0.0

def tenant_ports(slot):
    rtp_start=PORTS['rtp']+slot*1000
    return {'sip':PORTS['sip']+slot,'ami':PORTS['ami']+slot,'http':PORTS['http']+slot,
            'wss':PORTS['wss']+slot,'ws_bind':PORTS['ws_bind']+slot,
            'rtp_start':rtp_start,'rtp_end':rtp_start+999,'ai':PORTS['ai']+slot,
            'directory':PORTS['directory']+slot}

def tenant_connection(t,ami_password=None):
    ports=tenant_ports(t['slot']);secret=ami_password or unseal(t['ami_password_enc'])
    try: public_ip=str(ipaddress.ip_address(PUBLIC_IP))
    except ValueError: public_ip='127.0.0.1' if PBX_HOST.lower() in ('localhost','127.0.0.1','::1') else PUBLIC_IP
    if LOCAL_MODE and PBX_HOST.lower() in ('localhost','127.0.0.1','::1'):
        websocket_url=f'ws://127.0.0.1:{ports["http"]}/ws'; public_ip='127.0.0.1,::1'
    else:
        websocket_url=f'wss://{PBX_HOST}:{ports["wss"]}/ws'
    return {'slug':t['slug'],'websocket_url':websocket_url,'sip_domain':PBX_HOST,
            'ami_host':PBX_HOST,'ami_port':ports['ami'],'ami_username':'odoo','ami_password':secret,
            'config_allowed_ips':public_ip}

def _first_sync(slug):
    try: sync(slug)
    except Exception as exc: record_sync_error(slug,exc)

def audit(slug,action,detail=''):
    source_ip=request_source_ip() if has_request_context() else ''
    actor=session.get('user','')[:120] if has_request_context() else ''
    with db() as c,c.cursor() as q:
        q.execute('''insert into audit_log(tenant_slug,action,detail,source_ip,actor_username)
                     values(%s,%s,%s,CAST(NULLIF(%s,'') AS inet),%s)''',
                  (slug,action,detail[:800],source_ip,actor))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Odoo returned a redirect; use the final HTTPS Configuration Link.')

NO_REDIRECT = urllib.request.build_opener(NoRedirect)

def fetch(url,limit=2*1024*1024,allowed_host=None):
    p=urllib.parse.urlparse(url)
    host=(p.hostname or '').lower().rstrip('.')
    local_http=p.scheme=='http' and host in ('localhost','127.0.0.1','::1')
    if (p.scheme!='https' and not local_http) or not host or p.username or p.password: raise ValueError('Odoo Configuration Link must use HTTPS (HTTP is allowed for localhost testing).')
    if allowed_host and host!=allowed_host: raise ValueError('Odoo audio/config URLs must stay on the configured Odoo host.')
    try:
        addresses={ipaddress.ip_address(item[4][0].split('%')[0]) for item in socket.getaddrinfo(host,p.port or 443,type=socket.SOCK_STREAM)}
    except (OSError,ValueError) as exc: raise ValueError('Could not resolve the Odoo host.') from exc
    if not addresses or (any(not address.is_global for address in addresses) and not local_http): raise ValueError('Odoo host must resolve only to public IP addresses.')
    with NO_REDIRECT.open(urllib.request.Request(url,headers={'User-Agent':'DotBD-VoIP-Middleware/1.0'}),timeout=20) as r:
        data=r.read(limit+1)
    if len(data)>limit: raise ValueError('Odoo response is larger than permitted.')
    return data

def dirs(slug):
    conf,data=CONF/slug,DATA/slug
    writable={data,data/'db',data/'agi-bin',data/'log',data/'log'/'cdr-csv',data/'run',data/'spool',data/'spool'/'monitor',data/'keys'}
    for p in (conf,data,data/'db',data/'agi-bin',data/'sounds'/'dotbd_voip',data/'moh',data/'log',data/'log'/'cdr-csv',data/'run',data/'spool',data/'spool'/'monitor',data/'keys'):
        p.mkdir(parents=True,exist_ok=True); os.chmod(p,0o2770 if p in writable else 0o750)
    return conf,data

UNIT_CONTROL='/usr/lib/dotbd-voip-middleware/dotbd-unit-control'

def systemd(action,unit):
    if not re.fullmatch(r'dotbd-(asterisk|ai)@[a-z0-9-]+\.service',unit): raise ValueError('Bad unit name')
    if action not in ('start','stop','restart','enable','disable','reload'): raise ValueError('Bad service action')
    if LOCAL_MODE:
        kind,slug=unit.removeprefix('dotbd-').split('@',1)
        return local_service(action,kind,slug.removesuffix('.service'))
    return subprocess.run(['/usr/bin/sudo','-n',UNIT_CONTROL,action,unit],capture_output=True,text=True,timeout=20)

def is_active(unit):
    if LOCAL_MODE:
        kind,slug=unit.removeprefix('dotbd-').split('@',1)
        return bool(_local_pid(slug.removesuffix('.service'),kind))
    return subprocess.run(['/usr/bin/systemctl','is-active','--quiet',unit]).returncode==0

def _local_pid(slug,kind):
    path=DATA/slug/'run'/f'local-{kind}.pid'
    try:
        pid=int(path.read_text().strip());os.kill(pid,0)
        cmd=Path(f'/proc/{pid}/cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
        expected=str(CONF/slug/'asterisk.conf') if kind=='asterisk' else 'odoo-ai-agent.py'
        return pid if expected in cmd else None
    except (OSError,ValueError): return None

def _local_ami_reload(slug):
    """Reload a local PBX through AMI when its CLI control socket is unavailable."""
    with db() as connection, connection.cursor() as cursor:
        cursor.execute('select slot,ami_password_enc from tenants where slug=%s', (slug,))
        tenant=cursor.fetchone()
    if not tenant:
        raise RuntimeError('Local PBX tenant was not found.')

    def action(stream, headers):
        payload=''.join(f'{key}: {value}\r\n' for key,value in headers.items())+'\r\n'
        stream.write(payload.encode('utf-8'))
        response={}
        while True:
            line=stream.readline()
            if not line:
                raise RuntimeError('Local Asterisk closed the AMI connection.')
            if line in (b'\r\n',b'\n'):
                if response:
                    return response
                continue
            key,separator,value=line.decode('utf-8',errors='replace').partition(':')
            if separator:
                response[key.strip()]=value.strip()

    with socket.create_connection(('127.0.0.1',tenant_ports(tenant['slot'])['ami']),timeout=8) as sock:
        sock.settimeout(8)
        with sock.makefile('rwb',buffering=0) as stream:
            stream.readline()  # AMI greeting
            login=action(stream,{'Action':'Login','Username':'odoo',
                                 'Secret':unseal(tenant['ami_password_enc']),'Events':'off'})
            if login.get('Response')!='Success':
                raise RuntimeError('Local Asterisk rejected the AMI login.')
            reload_response=action(stream,{'Action':'Reload'})
            if reload_response.get('Response')!='Success':
                raise RuntimeError('Local Asterisk did not reload its configuration.')

def local_service(action,kind,slug):
    done=lambda code=0,out='',err='':subprocess.CompletedProcess([],code,out,err)
    if action in ('enable','disable'): return done()
    pid=_local_pid(slug,kind);pidfile=DATA/slug/'run'/f'local-{kind}.pid'
    if action=='reload' and kind=='asterisk' and pid:
        try:
            _local_ami_reload(slug)
            return done()
        except (OSError,RuntimeError,ValueError) as exc:
            return done(1,'',str(exc))
    if action in ('stop','restart') and pid:
        try: os.kill(pid,signal.SIGTERM)
        except ProcessLookupError: pass
        for _ in range(40):
            try: os.kill(pid,0)
            except ProcessLookupError: break
            time.sleep(.1)
        else:
            try: os.kill(pid,signal.SIGKILL)
            except ProcessLookupError: pass
        pidfile.unlink(missing_ok=True)
    elif action=='stop':
        pidfile.unlink(missing_ok=True);return done()
    if action=='reload': return done(1,'','Service is not running.')
    if action=='start' and pid: return done()
    if action not in ('start','restart'): return done(1,'',f'Unsupported local action: {action}')
    conf,data=dirs(slug)
    if kind=='asterisk':
        command=[ASTERISK_BIN,'-f','-C',str(conf/'asterisk.conf')];logfile=data/'log'/'local-asterisk-console.log'
    else:
        settings=dict(line.split('=',1) for line in (conf/'tenant.env').read_text().splitlines() if '=' in line)
        command=[sys.executable,str(Path(__file__).parent/'assets'/'odoo-ai-agent.py'),'--port',settings['AI_PORT'],
                 '--link',str(conf/'odoo-link.conf'),'--hold-audio',str(data/'moh'/'odoo-hold.wav'),
                 '--contacts-file',str(data/'contacts.json'),'--directory-port',settings['DIRECTORY_PORT'],
                 '--log',str(data/'log'/'ai-agent.log')];logfile=data/'log'/'ai-agent-console.log'
    with logfile.open('ab') as output:
        child=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,
                               start_new_session=True,env=os.environ.copy())
    pidfile.write_text(f'{child.pid}\n');time.sleep(.5)
    if child.poll() is not None:
        pidfile.unlink(missing_ok=True)
        try: detail=logfile.read_text(errors='replace')[-1000:]
        except OSError: detail='Process exited during startup.'
        return done(child.returncode,'',detail)
    return done(out=f'Started {kind} process {child.pid}.')

def nat_transport_lines():
    """PJSIP transport lines for a PBX behind NAT (cloud 1:1 NAT, office router).

    Without them Asterisk advertises its private address for the audio, and the
    carrier's voice never comes back: the caller hears us, we hear nothing.
    """
    candidate=os.getenv('PBX_MEDIA_IP','').strip() or PUBLIC_IP
    try: public=ipaddress.ip_address(candidate)
    except ValueError: return ''
    if public.version!=4 or public.is_loopback or public.is_unspecified: return ''
    try:
        out=subprocess.run(['ip','-4','-o','addr','show','scope','global'],capture_output=True,text=True,timeout=5).stdout
    except (OSError,subprocess.SubprocessError): return ''
    nets=[]
    for line in out.splitlines():
        parts=line.split()
        if 'inet' not in parts: continue
        try: nets.append(ipaddress.ip_interface(parts[parts.index('inet')+1]))
        except (ValueError,IndexError): continue
    if not nets or any(net.ip==public for net in nets): return ''
    lines=[f'external_media_address={public}',f'external_signaling_address={public}']
    lines+=[f'local_net={net.network}' for net in nets]+['local_net=127.0.0.0/8']
    return '\n'.join(lines)+'\n'

def create_instance(t,link,ami_password=None):
    conf,data=dirs(t['slug']); n=t['slot']; ports=tenant_ports(n); ai_port=ports['ai']
    ami_password=ami_password or unseal(t['ami_password_enc'])
    net=ipaddress.ip_network(t['odoo_ip'],strict=False)
    documentation=data/'documentation'
    if not documentation.exists() and Path(ASTERISK_DOC_DIR,'core-en_US.xml').is_file():
        documentation.symlink_to(ASTERISK_DOC_DIR,target_is_directory=True)
    (conf/'odoo-link.conf').write_text(link+'\n'); os.chmod(conf/'odoo-link.conf',0o640)
    (conf/'tenant.env').write_text(f'AI_PORT={ai_port}\nDIRECTORY_PORT={ports["directory"]}\n')
    run_user=os.getenv('ASTERISK_RUNUSER','' if LOCAL_MODE else 'asterisk')
    run_group=os.getenv('ASTERISK_RUNGROUP','' if LOCAL_MODE else 'dotbd-voip')
    (conf/'asterisk.conf').write_text(f'''[directories]\nastetcdir => {conf}\nastmoddir => {ASTERISK_MODULE_DIR}\nastvarlibdir => {data}\nastdbdir => {data}/db\nastkeydir => {data}/keys\nastdatadir => {data}\nastagidir => {data}/agi-bin\nastspooldir => {data}/spool\nastrundir => {data}/run\nastlogdir => {data}/log\nastsbindir => {ASTERISK_BIN.rsplit('/',1)[0]}\n[options]\nrunuser={run_user}\nrungroup={run_group}\nexecincludes=yes\nverbose=2\n''')
    try:
        ws_bind_ip = str(ipaddress.ip_address(PUBLIC_IP)) if not LOCAL_MODE else '127.0.0.1'
    except ValueError:
        ws_bind_ip = '0.0.0.0'
    (conf/'pjsip.conf').write_text(f'''[global]\ntype=global\nkeep_alive_interval=25\n[transport-ws]\ntype=transport\nprotocol=ws\nbind={ws_bind_ip}:{ports['ws_bind']}\n[transport-udp]\ntype=transport\nprotocol=udp\nbind=0.0.0.0:{ports['sip']}\n{nat_transport_lines()}#include "{conf}/pjsip.generated.conf"\n''')
    (conf/'extensions.conf').write_text(f'#include "{conf}/extensions.generated.conf"\n')
    if LOCAL_MODE:
        http_conf=f'[general]\nenabled=yes\nbindaddr=127.0.0.1\nbindport={ports["http"]}\ntlsenable=no\n'
    else:
        http_conf=f'[general]\nenabled=yes\nbindaddr=127.0.0.1\nbindport={ports["http"]}\ntlsenable=yes\ntlsbindaddr=0.0.0.0:{ports["wss"]}\ntlscertfile=/etc/letsencrypt/live/{PBX_HOST}/fullchain.pem\ntlsprivatekey=/etc/letsencrypt/live/{PBX_HOST}/privkey.pem\n'
    (conf/'http.conf').write_text(http_conf)
    start=ports['rtp_start']
    (conf/'rtp.conf').write_text(f'[general]\nrtpstart={start}\nrtpend={start+999}\n')
    (conf/'manager.conf').write_text(f'''[general]\nenabled=yes\nport={ports['ami']}\nbindaddr=0.0.0.0\n[odoo]\nsecret={ami_password}\nread=system,call,log,verbose,command,agent,user,config\nwrite=system,call,command,agent,user,originate\npermit={net.network_address}/{net.netmask}\n''')
    (conf/'modules.conf').write_text('[modules]\nautoload=yes\nnoload => chan_sip.so\nnoload => chan_alsa.so\nnoload => chan_console.so\nnoload => chan_oss.so\nnoload => cdr_custom.so\nnoload => cel_custom.so\n')
    (conf/'logger.conf').write_text('[general]\n[logfiles]\nmessages => notice,warning,error,verbose\nconsole => notice,warning,error\n')
    (conf/'cdr.conf').write_text('[general]\nenable=yes\nunanswered=yes\ncongestion=yes\n')
    (conf/'cdr_csv.conf').write_text('[general]\nusegmtime=yes\nloguniqueid=yes\nloguserfield=yes\naccountlogs=yes\n')
    (conf/'musiconhold.conf').write_text(f'[default]\nmode=files\ndirectory={data}/moh\nrandom=yes\n')
    (conf/'queues.conf').write_text('[general]\n[dotbd-support]\nstrategy=rrmemory\n')
    (conf/'ports.txt').write_text(f'WSS={ports["wss"]}\nHTTP={ports["http"]}\nSIP_UDP={ports["sip"]}\nAMI={ports["ami"]}\nRTP={start}-{ports["rtp_end"]}\nAI_AUDIOSOCKET={ai_port}\nDIRECTORY_LOOKUP={ports["directory"]}\n')
    (conf/'pjsip.generated.conf').touch(exist_ok=True)
    (conf/'extensions.generated.conf').touch(exist_ok=True)
    for p in conf.iterdir():
        if p.is_file(): os.chmod(p,0o640)
    return ports

def sync(slug):
    _,data=dirs(slug)
    with open(data/'.sync.lock','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return _sync_locked(slug)

def _sync_locked(slug):
    with db() as c,c.cursor() as q: q.execute('select * from tenants where slug=%s',(slug,)); t=q.fetchone()
    if not t or not t['active']: raise ValueError('Tenant is missing or inactive.')
    link=unseal(t['config_url_enc']); parsed=urllib.parse.urlparse(link)
    if not parsed.path.endswith('/pjsip'): raise ValueError('Configuration Link must end in /pjsip.')
    odoo_host=(parsed.hostname or '').lower().rstrip('.')
    ext_url=urllib.parse.urlunparse(parsed._replace(path=parsed.path[:-5]+'extensions'))
    pjsip=fetch(link,allowed_host=odoo_host).decode(); extensions=fetch(ext_url,allowed_host=odoo_host).decode()
    # Odoo may retain an old ``web.base.url`` with an http scheme even when
    # the public reverse proxy serves the same host over HTTPS. The protected
    # config link above is already required to use HTTPS, so normalize only
    # URLs for that exact host before fetching cached audio or publishing the
    # generated dialplan. Never upgrade arbitrary third-party URLs here.
    # Local Odoo testing is explicitly allowed over loopback HTTP by fetch().
    # Do not rewrite these generated URLs to HTTPS: that would both break the
    # local listener and make the private-IP guard reject an otherwise safe URL.
    if odoo_host not in ('localhost','127.0.0.1','::1'):
        extensions=re.sub(
            r'(?i)http://' + re.escape(odoo_host) + r'(?=[:/])',
            'https://' + odoo_host,
            extensions,
        )
    conf,data=dirs(slug)
    sync_match=re.search(r'(?m)^; DOTBD-SYNC-MINUTES\|(\d+)\s*$',pjsip)
    sync_minutes=int(sync_match.group(1)) if sync_match else t['sync_minutes']
    if not 1<=sync_minutes<=1440:raise ValueError('Odoo supplied an invalid middleware sync interval.')
    ports=create_instance(t,link); extensions=extensions.replace('127.0.0.1:9092',f'127.0.0.1:{ports["ai"]}')
    extensions=extensions.replace('127.0.0.1:9200',f'127.0.0.1:{ports["directory"]}')
    extensions=extensions.replace('/var/spool/asterisk/monitor',str(data/'spool'/'monitor'))
    # The dialplan names the hold-music class the administrator chose in Odoo;
    # define every class it uses, or Asterisk plays silence and logs
    # "Music on Hold class not found".
    moh_classes=['default']+sorted(set(re.findall(
        r'(?:MusicOnHold\(|[,(]m\()([A-Za-z0-9_-]{1,40})',extensions))-{'default'})
    (conf/'musiconhold.conf').write_text(''.join(
        f'[{name}]\nmode=files\ndirectory={data}/moh\nrandom=yes\n' for name in moh_classes))
    extensions=re.sub(r'(?m)^; DOTBD-AI-AGENT\|\d+\s*$',f'; DOTBD-AI-AGENT|{ports["ai"]}',extensions)
    extensions=re.sub(r'(?m)^; DOTBD-DIRECTORY-AGENT\|\d+\s*$',
                      f'; DOTBD-DIRECTORY-AGENT|{ports["directory"]}',extensions)
    sound=data/'sounds'/'dotbd_voip'; moh=data/'moh'; expected=set(); hold_expected=False
    markers=[]
    markers.extend(('AUDIO',mid,slot,url) for mid,slot,url in re.findall(r'(?m)^; DOTBD-AUDIO\|([^|]+)\|([^|]+)\|(.+)$',extensions))
    markers.extend(('OUTBOUND',mid,'outbound',url) for mid,url in re.findall(r'(?m)^; DOTBD-OUTBOUND\|([^|]+)\|(.+)$',extensions))
    markers.extend(('CAMPAIGN',mid,'campaign',url) for mid,url in re.findall(r'(?m)^; DOTBD-CAMPAIGN\|([^|]+)\|(.+)$',extensions))
    contact_match=re.search(r'(?m)^; DOTBD-CONTACTS\|(.+)$',extensions)
    contacts={}
    if contact_match:
        contacts_url=contact_match.group(1).strip()
        if (urllib.parse.urlparse(contacts_url).hostname or '').lower().rstrip('.')!=odoo_host:
            raise ValueError('Contact directory host differs from the configured Odoo host.')
        directory_payload=json.loads(fetch(contacts_url,8*1024*1024,allowed_host=odoo_host))
        rows=directory_payload.get('contacts') if isinstance(directory_payload,dict) else None
        if not isinstance(rows,list) or len(rows)>10000:
            raise ValueError('Odoo returned an invalid or oversized caller directory.')
        for row in rows:
            if not isinstance(row,dict): continue
            tail=str(row.get('tail') or '')
            name=' '.join(str(row.get('name') or '').split())[:120]
            if re.fullmatch(r'\d{8}',tail) and name:
                contacts.setdefault(tail,name)
    contacts_file=data/'contacts.json'; contacts_tmp=contacts_file.with_suffix('.json.new')
    contacts_tmp.write_text(json.dumps({'contacts':contacts},ensure_ascii=False,separators=(',',':')))
    os.chmod(contacts_tmp,0o640); contacts_tmp.replace(contacts_file)
    for typ,mid,slot,audio_url in markers:
        if not mid.isdigit(): continue
        audio_host=(urllib.parse.urlparse(audio_url).hostname or '').lower().rstrip('.')
        if audio_host!=odoo_host: raise ValueError('Audio URL host differs from the configured Odoo host.')
        is_hold=typ=='AUDIO' and slot=='hold'; hold_expected |= is_hold
        fname=('odoo-hold.wav' if is_hold else f'prompt_{mid}.wav' if typ=='AUDIO'
               else f'campaign_{mid}.wav' if typ=='CAMPAIGN' else f'outbound_{mid}.wav')
        target=(moh if is_hold else sound)/fname
        raw=fetch(audio_url,32*1024*1024,allowed_host=odoo_host)
        if not raw.startswith(b'RIFF'): raise ValueError(f'Audio {mid} is not a WAV file.')
        src=target.with_suffix('.source.wav'); tmp=target.with_suffix('.wav.new'); src.write_bytes(raw)
        proc=subprocess.run(['/usr/bin/ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-i',str(src),'-ac','1','-ar','8000','-c:a','pcm_s16le','-f','wav',str(tmp)],capture_output=True,timeout=40)
        src.unlink(missing_ok=True)
        if proc.returncode: tmp.unlink(missing_ok=True); raise ValueError(f'Audio {mid} conversion failed.')
        if target.exists() and target.read_bytes()==tmp.read_bytes(): tmp.unlink()
        else: tmp.replace(target)
        expected.add(str(target))
    # Publish only after every referenced prompt was fetched and converted.
    pjsip_file=conf/'pjsip.generated.conf'; extensions_file=conf/'extensions.generated.conf'
    config_changed=(not pjsip_file.exists() or pjsip_file.read_text()!=pjsip or
                    not extensions_file.exists() or extensions_file.read_text()!=extensions)
    if not pjsip_file.exists() or pjsip_file.read_text()!=pjsip: pjsip_file.write_text(pjsip)
    if not extensions_file.exists() or extensions_file.read_text()!=extensions: extensions_file.write_text(extensions)
    for folder in (sound,moh):
        for wav in folder.glob('*.wav'):
            if wav.name=='odoo-hold.wav' and folder==moh and not hold_expected: wav.unlink(missing_ok=True)
            elif wav.name.startswith(('prompt_','outbound_','campaign_')) and str(wav) not in expected: wav.unlink(missing_ok=True)
    with db() as c,c.cursor() as q: q.execute("update tenants set synced_at=now(),sync_status='ok',sync_error='',sync_minutes=%s where slug=%s",(sync_minutes,slug))
    audit(slug,'sync','Odoo PBX configuration and WAV cache refreshed')
    asterisk_unit=f'dotbd-asterisk@{slug}.service'
    if not is_active(asterisk_unit):
        result=systemd('start',asterisk_unit)
    elif config_changed:
        result=systemd('reload',asterisk_unit)
    else:
        result=None
    if result is not None and result.returncode: raise RuntimeError((result.stderr or result.stdout or 'Asterisk reload failed')[:500])
    ai_on='; DOTBD-AI-AGENT|' in extensions
    ai_unit=f'dotbd-ai@{slug}.service'
    if ai_on:
        systemd('enable',ai_unit)
        if not is_active(ai_unit): systemd('start',ai_unit)
    else:
        systemd('stop',ai_unit)
        systemd('disable',ai_unit)
    return ports

def record_sync_error(slug,error):
    safe=re.sub(r'(/dotbd_voip/asterisk/)[^/\s]+',r'\1[redacted]',str(error))
    with db() as c,c.cursor() as q:q.execute("update tenants set sync_status='error',sync_error=%s where slug=%s",(safe[:1000],slug))
    audit(slug,'sync-error',safe[:800])
    send_admin_alert(f'sync-error:{slug}','PBX configuration sync failed',
                     f'Tenant: {slug}\nThe middleware could not refresh its Odoo configuration/audio cache.\nDetails: {safe[:500]}')

def tenant_usage(slug):
    data=DATA/slug
    total=sum(p.stat().st_size for p in data.rglob('*') if p.is_file()) if data.exists() else 0
    cdr_dir=data/'log'/'cdr-csv'
    calls=0
    if cdr_dir.exists():
        for file in cdr_dir.glob('*.csv'):
            try:
                with file.open(newline='',encoding='utf-8',errors='replace') as stream:
                    calls+=sum(1 for _ in csv.reader(stream))
            except OSError:pass
    active=0;rss=0;cpu_seconds=0;rx=0;tx=0;network_measured=False
    config=CONF/slug/'asterisk.conf'
    unit=f'dotbd-asterisk@{slug}.service'
    if config.exists() and is_active(unit):
        try:
            result=subprocess.run([ASTERISK_BIN,'-C',str(config),'-rx','core show channels count'],capture_output=True,text=True,timeout=2)
            match=re.search(r'(\d+) active channel',result.stdout)
            if match:active=int(match.group(1))
        except (OSError,subprocess.TimeoutExpired):pass
    for kind in ('asterisk','ai'):
        pid=_local_pid(slug,kind) if LOCAL_MODE else None
        service=f'dotbd-{kind}@{slug}.service'
        if not LOCAL_MODE:
            try:
                result=subprocess.run(['/usr/bin/systemctl','show',service,'--property=MainPID','--value'],
                                      capture_output=True,text=True,timeout=2)
                pid=int(result.stdout.strip() or '0') or None
            except (OSError,ValueError,subprocess.TimeoutExpired):pid=None
        if pid:
            metrics=process_metrics(pid);rss+=metrics['rss'];cpu_seconds+=metrics['cpu_seconds']
        if not LOCAL_MODE:
            try:
                result=subprocess.run(['/usr/bin/systemctl','show',service,'--property=IPIngressBytes',
                                       '--property=IPEgressBytes','--value'],capture_output=True,text=True,timeout=2)
                values=[int(value) for value in result.stdout.splitlines() if value.strip().isdigit()]
                if len(values)==2:rx+=values[0];tx+=values[1];network_measured=True
            except (OSError,ValueError,subprocess.TimeoutExpired):pass
    return {'bytes':total,'calls':calls,'active':active,'rss':rss,'cpu_seconds':cpu_seconds,
            'network_rx':rx if network_measured else None,'network_tx':tx if network_measured else None}

def process_metrics(pid):
    result={'rss':0,'cpu_seconds':0}
    try:
        status=Path(f'/proc/{pid}/status').read_text()
        match=re.search(r'(?m)^VmRSS:\s+(\d+)\s+kB$',status)
        if match:result['rss']=int(match.group(1))*1024
        stat=Path(f'/proc/{pid}/stat').read_text();fields=stat[stat.rfind(')')+2:].split()
        result['cpu_seconds']=(int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK')
    except (OSError,ValueError,IndexError):pass
    return result

def host_usage():
    mem={}
    try:
        for line in Path('/proc/meminfo').read_text().splitlines():
            key,value=line.split(':',1);mem[key]=int(value.strip().split()[0])*1024
        load=Path('/proc/loadavg').read_text().split()[:3]
    except (OSError,ValueError):load=['?','?','?']
    # Use the configured tenant data mount so local development and production
    # installations report the filesystem that actually holds tenant data.
    disk=shutil.disk_usage(DATA)
    used=mem.get('MemTotal',0)-mem.get('MemAvailable',0)
    network=network_counters()
    return {'load':' / '.join(load),'cpu_count':os.cpu_count() or 1,'ram_used':used,'ram_total':mem.get('MemTotal',0),
            'ram_used_pct':round(100*used/mem['MemTotal']) if mem.get('MemTotal') else 0,
            'disk_used':disk.used,'disk_total':disk.total,'disk_used_pct':round(100*disk.used/disk.total) if disk.total else 0,
            'network_rx_bytes':network[0] if network else None,'network_tx_bytes':network[1] if network else None}

def network_counters():
    """Read cumulative host network bytes from Linux interface counters (excluding loopback)."""
    try:
        totals=[0,0]
        for line in Path('/proc/net/dev').read_text().splitlines()[2:]:
            interface,values=line.split(':',1)
            if interface.strip()=='lo':continue
            counters=[int(value) for value in values.split()]
            if len(counters)>=9:
                totals[0]+=counters[0]
                totals[1]+=counters[8]
        return tuple(totals) if totals != [0,0] else None
    except (OSError,ValueError,IndexError):
        return None

def check_operational_alerts():
    usage=host_usage()
    if usage['disk_used_pct']>=85:
        send_admin_alert('host-disk-high','Middleware host storage is above 85%',
                         f"Tenant data filesystem usage is {usage['disk_used_pct']}% ({fmt_size(usage['disk_used'])} of {fmt_size(usage['disk_total'])}). Review recordings and cache retention.")
    if usage['ram_used_pct']>=90:
        send_admin_alert('host-ram-high','Middleware host memory is above 90%',
                         f"Host memory usage is {usage['ram_used_pct']}%. Load average: {usage['load']} on {usage['cpu_count']} CPUs.")

def fmt_size(value):
    value=float(value)
    for unit in ('B','KB','MB','GB','TB'):
        if value<1024 or unit=='TB':return f'{value:.1f} {unit}'
        value/=1024

def tenant_files(slug):
    """List tenant-owned regular files without following links out of its storage root."""
    rows=[]
    for label,root in (('PBX configuration',CONF/slug),('Company cache & data',DATA/slug)):
        if not root.exists():continue
        for path in root.rglob('*'):
            try:
                if path.is_symlink() or not path.is_file():continue
                stat=path.stat(); rel=path.relative_to(root)
                rows.append({'area':label,'name':str(rel),'size':stat.st_size,
                             'modified':time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(stat.st_mtime)),
                             'audio':label=='Company cache & data' and path.suffix.lower() in ('.wav','.wav49','.gsm'),
                             'cache':label=='Company cache & data' and (path.parent.name in ('moh','dotbd_voip') or path.parent.name=='monitor')})
            except OSError:continue
    return sorted(rows,key=lambda row:(row['area'],row['name'].lower()))[:1000]

def tenant_dir_bytes(slug):
    root=DATA/slug; total=0
    if root.exists():
        for path in root.rglob('*'):
            try:
                if not path.is_symlink() and path.is_file():total+=path.stat().st_size
            except OSError:pass
    return total

def tenant_storage_breakdown(slug):
    buckets={'Audio cache':0,'Temporary call recordings':0,'Logs':0,'PBX database':0,'Other tenant data':0}
    root=DATA/slug
    if root.exists():
        for path in root.rglob('*'):
            try:
                if path.is_symlink() or not path.is_file():continue
                parts=path.relative_to(root).parts
                if parts[0] in ('sounds','moh'):key='Audio cache'
                elif parts[0]=='spool' and len(parts)>1 and parts[1]=='monitor':key='Temporary call recordings'
                elif parts[0]=='log':key='Logs'
                elif parts[0]=='db':key='PBX database'
                else:key='Other tenant data'
                buckets[key]+=path.stat().st_size
            except OSError:pass
    return buckets

def safe_tenant_file(slug,relative):
    # ASVS 8.2 / 1.2: bind file access to the authenticated tenant and resolve
    # paths before serving, so traversal and symlink escapes are rejected.
    base=(DATA/slug).resolve(); path=DATA/slug/relative
    try:resolved=path.resolve(strict=True)
    except (OSError,RuntimeError):abort(404)
    if path.is_symlink() or not resolved.is_relative_to(base) or not resolved.is_file():abort(404)
    allowed={(DATA/slug/'sounds'/'dotbd_voip').resolve(),(DATA/slug/'moh').resolve(),(DATA/slug/'spool'/'monitor').resolve()}
    if resolved.parent not in allowed or resolved.suffix.lower() not in ('.wav','.wav49','.gsm'):abort(404)
    return resolved

def sip_endpoint_rows(slug):
    path=CONF/slug/'pjsip.generated.conf'
    if not path.is_file():return []
    blocks=[]; current=None
    try:lines=path.read_text(errors='replace').splitlines()
    except OSError:return []
    for line in lines:
        match=re.match(r'^\[([^]]+)\]\s*$',line)
        if match:
            if current:blocks.append(current)
            current={'name':match.group(1),'values':{}}
        elif current and '=' in line and not line.lstrip().startswith((';','#')):
            key,value=line.split('=',1); current['values'][key.strip().lower()]=value.strip()
    if current:blocks.append(current)
    auths={b['name']:b['values'] for b in blocks if b['values'].get('type')=='auth'}
    rows=[]
    for block in blocks:
        v=block['values']
        if v.get('type')!='endpoint':continue
        auth=auths.get(v.get('auth') or v.get('outbound_auth') or '',{})
        rows.append({'name':block['name'],'context':v.get('context','—'),'callerid':v.get('callerid','—'),
                     'sip_user':auth.get('username',v.get('from_user','—')),'transport':v.get('transport','—'),
                     'aor':v.get('aors','—'),'codecs':v.get('allow','—'),'dtmf':v.get('dtmf_mode','—'),
                     'webrtc':'Yes' if v.get('webrtc','no').lower() in ('yes','true','1') else 'No',
                     'auth':'Configured' if auth or v.get('auth') or v.get('outbound_auth') else 'Not required'})
    return rows

def latest_chart_sample(slug):
    with db() as c,c.cursor() as q:
        q.execute('select sampled_at from metric_samples where tenant_slug=%s order by sampled_at desc limit 1',(slug,))
        row=q.fetchone()
    return row['sampled_at'] if row else None

def take_chart_sample(slug=''):
    last=latest_chart_sample(slug)
    if last and (time.time()-last.timestamp())<(55 if slug else 9):return
    host=host_usage(); load=0.0
    try:load=float(host['load'].split('/')[0].strip())
    except (ValueError,IndexError):pass
    used=tenant_dir_bytes(slug) if slug else 0; active=0
    if slug and is_active(f'dotbd-asterisk@{slug}.service'):
        try:
            result=subprocess.run([ASTERISK_BIN,'-C',str(CONF/slug/'asterisk.conf'),'-rx','core show channels count'],capture_output=True,text=True,timeout=2)
            match=re.search(r'(\d+) active channel',result.stdout)
            if match:active=int(match.group(1))
        except (OSError,subprocess.TimeoutExpired):pass
    with db() as c,c.cursor() as q:
        q.execute('''INSERT INTO metric_samples(tenant_slug,load_1m,ram_pct,disk_pct,tenant_bytes,active_calls,
                     network_rx_bytes,network_tx_bytes) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)''',
                  (slug,load,host['ram_used_pct'],host['disk_used_pct'],used,active,
                   host['network_rx_bytes'],host['network_tx_bytes']))
        q.execute("delete from metric_samples where sampled_at<now()-interval '24 hours'")

@app.get('/healthz')
def health():
    try:
        with db() as c,c.cursor() as q:q.execute('select 1')
        return {'ok':True,'service':'dotbd-voip-middleware'}
    except Exception:return {'ok':False},503

@app.post('/api/v1/enroll')
def api_enroll():
    """Claim a one-time middleware token from an authenticated Odoo provider."""
    authorization=request.headers.get('Authorization','')
    if not authorization.startswith('Bearer '): return jsonify(error='Pairing token required'),401
    raw_token=authorization[7:].strip(); payload=request.get_json(silent=True) or {}
    try:
        source_ip=request_source_ip(); ipaddress.ip_address(source_ip)
        name=str(payload.get('company_name','')).strip()[:120]
        try:sync_minutes=int(payload.get('sync_interval_minutes',SYNC_MINUTES))
        except (TypeError,ValueError):raise ValueError('Sync interval must be between 1 and 1440 minutes.')
        if not 1<=sync_minutes<=1440:raise ValueError('Sync interval must be between 1 and 1440 minutes.')
        link=str(payload.get('config_url','')).strip()
        sync_token=str(payload.get('sync_token','')).strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]{40,128}',sync_token):
            raise ValueError('Odoo sync credential must be a high-entropy URL-safe token.')
        sync_token_hash=hashlib.sha256(sync_token.encode()).hexdigest()
        parsed=urllib.parse.urlparse(link)
        local_odoo=(parsed.hostname or '').lower() in ('localhost','127.0.0.1','::1')
        if not name or (parsed.scheme!='https' and not (parsed.scheme=='http' and local_odoo)) or not parsed.hostname or not parsed.path.endswith('/pjsip'):
            raise ValueError('Company name and Odoo Configuration Link ending in /pjsip are required (HTTPS, except localhost testing).')
        local_host=PBX_HOST.lower() in ('localhost','127.0.0.1','::1')
        try: public_ip=str(ipaddress.ip_address(PUBLIC_IP))
        except ValueError:
            if not local_host: raise ValueError('Middleware public IP is not configured; set it in service.env and restart.')
            public_ip='127.0.0.1'
        if not ipaddress.ip_address(public_ip).is_global and not local_host:
            raise ValueError('Middleware public IP must be globally reachable.')
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest()
        with db() as c,c.cursor() as q:
            q.execute('select * from pairing_tokens where token_hash=%s for update',(token_hash,)); pairing=q.fetchone()
            if not pairing: return jsonify(error='Pairing token is invalid or already used'),401
            if pairing['expires_at'].timestamp()<time.time(): return jsonify(error='Pairing token expired'),410
            if pairing['used_tenant_slug']:
                q.execute('select * from tenants where slug=%s',(pairing['used_tenant_slug'],)); existing=q.fetchone()
                if existing and unseal(existing['config_url_enc'])==link:
                    q.execute('update tenants set sync_minutes=%s,name=%s,sync_token_hash=%s,organization_name=%s where slug=%s',
                              (sync_minutes,name,sync_token_hash,pairing['organization_name'] or name,existing['slug']))
                    q.execute('select * from tenants where slug=%s',(existing['slug'],));existing=q.fetchone()
                    create_instance(existing,link)
                    for action in ('enable','start'):
                        systemd(action,f"dotbd-asterisk@{existing['slug']}.service")
                    result=tenant_connection(existing)
                    return jsonify(**result,already_connected=True)
                return jsonify(error='Pairing token is already used'),409
            if pairing['label'].strip().lower()!=name.strip().lower():
                raise ValueError('Company name does not match the label on this pairing token.')
            q.execute('select * from tenants order by id')
            existing=next((tenant for tenant in q.fetchall()
                           if unseal(tenant['config_url_enc'])==link),None)
            if existing:
                if not existing['active']:
                    raise ValueError('This Odoo provider already has a suspended middleware tenant. Activate that tenant before reconnecting.')
                q.execute('''update tenants set sync_minutes=%s,name=%s,sync_token_hash=%s,organization_name=%s
                              where slug=%s''',(sync_minutes,name,sync_token_hash,pairing['organization_name'] or name,existing['slug']))
                q.execute('update pairing_tokens set used_at=now(),used_tenant_slug=%s where token_hash=%s',
                          (existing['slug'],token_hash))
                q.execute('select * from tenants where slug=%s',(existing['slug'],)); existing=q.fetchone()
                create_instance(existing,link)
                for action in ('enable','start'):
                    result=systemd(action,f"dotbd-asterisk@{existing['slug']}.service")
                    if result.returncode: raise RuntimeError((result.stderr or result.stdout)[:500])
                audit(existing['slug'],'paired','Existing tenant refreshed through one-time Odoo pairing')
                return jsonify(**tenant_connection(existing),already_connected=True)
            q.execute('select coalesce(max(slot),-1)+1 slot from tenants'); slot=q.fetchone()['slot']
            if slot>=50: raise ValueError('Middleware tenant limit reached (50).')
            slug=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:30]+'-'+secrets.token_hex(3)
            ami=secrets.token_urlsafe(32)
            organization=(pairing['organization_name'] or name).strip()[:120]
            q.execute('''insert into tenants(slug,name,config_url_enc,odoo_ip,slot,ami_password_enc,sync_minutes,sync_token_hash,organization_name)
                         values(%s,%s,%s,%s,%s,%s,%s,%s,%s) returning *''',
                      (slug,name,seal(link),source_ip,slot,seal(ami),sync_minutes,sync_token_hash,organization))
            tenant=q.fetchone()
            q.execute('update pairing_tokens set used_at=now(),used_tenant_slug=%s where token_hash=%s',(slug,token_hash))
        create_instance(tenant,link,ami)
        for action in ('enable','start'):
            result=systemd(action,f'dotbd-asterisk@{slug}.service')
            if result.returncode: raise RuntimeError((result.stderr or result.stdout)[:500])
        audit(slug,'paired','Odoo provider completed one-time access-token pairing')
        threading.Timer(5.0,_first_sync,args=(slug,)).start()
        return jsonify(**tenant_connection(tenant,ami),already_connected=False),201
    except Exception as exc:
        return jsonify(error=str(exc)[:500]),400

@app.post('/pairing/new')
def create_pairing():
    if not session.get('user'):return redirect(url_for('login'))
    if not csrf_valid('csrf'):abort(400)
    label=request.form.get('label','').strip()[:120]
    organization=request.form.get('organization_name','').strip()[:120] or label
    try: ttl=min(max(int(request.form.get('ttl','86400')),3600),604800)
    except ValueError: ttl=86400
    if not label: flash('Enter the company label.');return redirect(url_for('dashboard'))
    token=secrets.token_urlsafe(32)
    token_hash=hashlib.sha256(token.encode()).hexdigest()
    with db() as c,c.cursor() as q:
        q.execute("insert into pairing_tokens(token_hash,label,organization_name,expires_at,token_enc) values(%s,%s,%s,now()+(%s * interval '1 second'),%s)",
                  (token_hash,label,organization,ttl,seal(token)))
    session['new_pairing_hash']=token_hash
    audit('', 'pairing-token-created', label)
    return redirect(url_for('dashboard'))

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        username=request.form.get('username','').strip()
        if not csrf_valid('login_csrf'):abort(400)
        if auth_is_limited(username):
            flash('Too many sign-in attempts. Wait 15 minutes and try again.')
        else:
            with db() as c,c.cursor() as q:
                q.execute('select username,password_hash,email from admins where username=%s',(username,)); r=q.fetchone()
            if r and check_password(request.form.get('password',''),r['password_hash']):
                settings=admin_settings()
                if settings['otp_required']:
                    if not r['email'] or not settings['smtp_host']:
                        flash('Email verification is enabled but email delivery is not configured. Contact the middleware administrator.')
                    else:
                        try:
                            challenge=issue_otp(r['username'],r['email'],'login')
                            session.clear();session['pending_login']=challenge;session['pending_email']=r['email'];session['csrf']=secrets.token_urlsafe(32)
                            g.security_event_type='auth_challenge'
                            g.security_event_detail='First sign-in factor accepted; email verification is pending.'
                            return redirect(url_for('verify_login'))
                        except Exception:
                            app.logger.exception('Could not send administrator sign-in code')
                            flash('Email verification could not be sent. Check the SMTP settings or contact the host administrator.')
                else:
                    session.clear();session['user']=r['username'];session['csrf']=secrets.token_urlsafe(32);return redirect(url_for('dashboard'))
            else:
                record_auth_failure(username)
                flash('Sign-in failed. Check your credentials or try again later.')
    csrf=session.setdefault('login_csrf',secrets.token_urlsafe(32))
    body=f'''<section class="auth-card"><div class="eyebrow">SECURE ADMIN ACCESS</div><h1>Sign in</h1><p class="muted">Manage company PBX connections and middleware health.</p><form method="post"><input type="hidden" name="csrf" value="{csrf}"><label>Username</label><input name="username" autocomplete="username" required><label>Password</label><input name="password" type="password" autocomplete="current-password" required><button class="primary">Sign in</button></form><a class="subtle-link" href="{url_for('forgot_password')}">Forgot password?</a></section>'''
    return html(body,'')

@app.route('/login/verify',methods=['GET','POST'])
def verify_login():
    challenge=session.get('pending_login'); email=session.get('pending_email')
    if not challenge or not email:return redirect(url_for('login'))
    if request.method=='POST':
        check_csrf()
        username=verify_otp(challenge,email,re.sub(r'\D','',request.form.get('code','')),'login')
        if username:
            session.clear();session['user']=username;session['csrf']=secrets.token_urlsafe(32)
            audit('', 'admin-login','Email OTP verification succeeded')
            return redirect(url_for('dashboard'))
        record_auth_failure(email)
        flash('The code is invalid, expired, or has reached its attempt limit.')
    body=render_template_string('''<section class="auth-card"><div class="eyebrow">EMAIL VERIFICATION</div><h1>Check your email</h1><p class="muted">Enter the 6-digit code sent to <b>{{email}}</b>. The code expires in 10 minutes.</p><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Verification code</label><input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required autofocus><button class="primary">Verify and continue</button></form><a class="subtle-link" href="{{url_for('login')}}">Return to sign in</a></section>''',email=email,csrf=session['csrf'])
    return html(body,'')

@app.route('/forgot-password',methods=['GET','POST'])
def forgot_password():
    if request.method=='POST':
        # The page hands out login_csrf (no signed-in session exists yet).
        if not csrf_valid('login_csrf'): abort(400)
        email=request.form.get('email','').strip().lower()
        if not auth_is_limited(email):
            with db() as c,c.cursor() as q:q.execute('select username,email from admins where lower(email)=%s',(email,)); admin=q.fetchone()
            if admin and admin['email']:
                try:session['reset_challenge']=issue_otp(admin['username'],admin['email'],'reset')
                except Exception:app.logger.exception('Could not send administrator password reset code')
        record_auth_failure(email)
        flash('If that address belongs to an administrator, a reset code has been sent.')
        return redirect(url_for('reset_password'))
    csrf=session.setdefault('login_csrf',secrets.token_urlsafe(32))
    body=f'''<section class="auth-card"><div class="eyebrow">ACCOUNT RECOVERY</div><h1>Reset password</h1><p class="muted">We will send a one-time code to the configured administrator email.</p><form method="post"><input type="hidden" name="csrf" value="{csrf}"><label>Administrator email</label><input type="email" name="email" autocomplete="email" required><button class="primary">Send reset code</button></form><a class="subtle-link" href="{url_for('login')}">Return to sign in</a></section>'''
    return html(body,'')

@app.route('/reset-password',methods=['GET','POST'])
def reset_password():
    if request.method=='POST':
        if not csrf_valid('login_csrf'):abort(400)
        challenge=session.get('reset_challenge'); email=request.form.get('email','').strip().lower()
        password=request.form.get('password',''); confirm=request.form.get('confirm','')
        if len(password)<14 or password!=confirm:
            flash('Use a matching password with at least 14 characters.')
        elif challenge and not auth_is_limited(email):
            username=verify_otp(challenge,email,re.sub(r'\D','',request.form.get('code','')),'reset')
            if username:
                with db() as c,c.cursor() as q:q.execute('update admins set password_hash=%s where username=%s',(hash_password(password),username))
                with db() as c,c.cursor() as q:q.execute('delete from admin_otp_challenges where username=%s',(username,))
                audit('', 'admin-password-reset','Administrator password was reset through email OTP')
                session.clear();flash('Password reset. Sign in with your new password.');return redirect(url_for('login'))
            record_auth_failure(email);flash('The code is invalid, expired, or has reached its attempt limit.')
        else:flash('The code is invalid, expired, or has reached its attempt limit.')
    csrf=session.setdefault('login_csrf',secrets.token_urlsafe(32))
    body=f'''<section class="auth-card"><div class="eyebrow">ACCOUNT RECOVERY</div><h1>Choose a new password</h1><p class="muted">Enter the email address and one-time reset code. Codes expire after 10 minutes.</p><form method="post"><input type="hidden" name="csrf" value="{csrf}"><label>Administrator email</label><input type="email" name="email" autocomplete="email" required><label>Reset code</label><input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{{6}}" maxlength="6" required><label>New password</label><input type="password" name="password" autocomplete="new-password" minlength="14" required><label>Confirm password</label><input type="password" name="confirm" autocomplete="new-password" minlength="14" required><button class="primary">Update password</button></form><a class="subtle-link" href="{url_for('login')}">Return to sign in</a></section>'''
    return html(body,'')

@app.route('/settings/email',methods=['GET','POST'])
@signed
def mail_settings():
    if request.method=='POST':
        check_csrf()
        email=request.form.get('admin_email','').strip().lower()
        host=request.form.get('smtp_host','').strip()
        from_email=request.form.get('smtp_from_email','').strip().lower()
        from_name=request.form.get('smtp_from_name','Dot BD VoIP Middleware').strip()[:120]
        username=request.form.get('smtp_username','').strip()
        password=request.form.get('smtp_password','')
        security=request.form.get('smtp_security','starttls')
        try:port=int(request.form.get('smtp_port','587'))
        except ValueError:port=0
        otp_required=request.form.get('otp_required')=='on'
        email_ok=re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email or '')
        sender_ok=re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",from_email or '')
        if not email_ok or not sender_ok or not host or not 1<=port<=65535 or security not in ('ssl','starttls'):
            flash('Enter valid administrator and sender emails, SMTP host, port, and encrypted transport.')
        else:
            current=admin_settings()
            enc=seal(password) if password else current['smtp_password_enc']
            if otp_required and not enc and username:
                flash('Enter the SMTP password before enabling email OTP.')
            else:
                with db() as c,c.cursor() as q:
                    q.execute('''UPDATE middleware_settings SET admin_email=%s,smtp_host=%s,smtp_port=%s,
                      smtp_security=%s,smtp_username=%s,smtp_password_enc=%s,smtp_from_email=%s,
                      smtp_from_name=%s,otp_required=%s,updated_at=now() WHERE singleton=true''',
                      (email,host,port,security,username,enc,from_email,from_name,otp_required))
                    q.execute('UPDATE admins SET email=%s WHERE username=%s',(email,session['user']))
                audit('', 'mail-settings-updated',f'Admin email and SMTP settings saved; email OTP {"enabled" if otp_required else "disabled"}')
                flash('Email settings saved. Use “Send test email” to confirm delivery.')
        return redirect(url_for('mail_settings'))
    settings=admin_settings();csrf=session['csrf']
    body=render_template_string('''<div class="page-heading"><div><div class="eyebrow">ADMINISTRATOR SETTINGS</div><h1>Email &amp; sign-in security</h1><p class="muted">SMTP is used for administrator OTP, password recovery, and middleware warnings.</p></div></div>
      <section class="card"><h2>Mail delivery</h2><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><div class="form-grid">
      <div><label>Administrator email</label><input type="email" name="admin_email" value="{{s.admin_email}}" autocomplete="email" required></div>
      <div><label>SMTP host</label><input name="smtp_host" value="{{s.smtp_host}}" autocomplete="url" required></div>
      <div><label>SMTP port</label><input type="number" min="1" max="65535" name="smtp_port" value="{{s.smtp_port}}" required></div>
      <div><label>Encrypted connection</label><select name="smtp_security"><option value="starttls" {{'selected' if s.smtp_security=='starttls'}}>STARTTLS</option><option value="ssl" {{'selected' if s.smtp_security=='ssl'}}>TLS/SSL</option></select></div>
      <div><label>SMTP username</label><input name="smtp_username" value="{{s.smtp_username}}" autocomplete="username"></div>
      <div><label>SMTP password</label><input type="password" name="smtp_password" autocomplete="new-password" placeholder="{{'Saved; leave blank to keep it' if has_password else 'Enter SMTP password'}}"></div>
      <div><label>From email</label><input type="email" name="smtp_from_email" value="{{s.smtp_from_email}}" required></div>
      <div><label>Sender name</label><input name="smtp_from_name" value="{{s.smtp_from_name}}" maxlength="120" required></div></div>
      <label class="check-row"><input type="checkbox" name="otp_required" {{'checked' if s.otp_required}}> Require email code after password sign-in</label>
      <p class="muted">Codes expire in 10 minutes and allow at most five attempts. Use an SMTP relay that accepts mail for your sender address. SMTP credentials are encrypted at rest.</p><button class="primary">Save email settings</button></form>
      <form method="post" action="{{url_for('send_test_email')}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">Send test email to administrator</button></form></section>
      <section class="card"><h2>Recovery</h2><p>Password reset uses a short-lived code sent to the administrator email above. If email delivery is unavailable, the server administrator can reset the password using the host console.</p></section>''',s=settings,csrf=csrf,has_password=bool(settings['smtp_password_enc']))
    return html(body)

@app.post('/settings/email/test')
@signed
def send_test_email():
    check_csrf();settings=admin_settings()
    try:
        if not settings['admin_email']:raise RuntimeError('Set the administrator email first.')
        smtp_send(settings['admin_email'],'Dot BD middleware email test','SMTP is configured and the middleware can deliver email notifications.')
        audit('', 'mail-test-sent','SMTP test message delivered');flash('Test email sent to the configured administrator address.')
    except Exception as exc:
        app.logger.warning('SMTP test failed: %s',str(exc)[:250]);flash(f'SMTP test failed: {str(exc)[:250]}')
    return redirect(url_for('mail_settings'))

@app.get('/security/network')
@signed
def security_ip_details():
    raw_ip=request.args.get('ip','').strip()
    try:address=ipaddress.ip_address(raw_ip)
    except ValueError:abort(400)
    if not address.is_global:abort(400)
    tenant_filter=request.args.get('tenant','').strip()
    with db() as c,c.cursor() as q:
        q.execute('select slug,name from tenants union all select slug,name from gateway_companies')
        connectors=q.fetchall()
        connector_names={row['slug']:row['name'] for row in connectors}
        if tenant_filter and tenant_filter not in connector_names:abort(404)
        tenant_clause=' AND company_slug=%s' if tenant_filter else ''
        params=[address.compressed]
        if tenant_filter:params.append(tenant_filter)
        q.execute(f'''WITH activity AS (
                       SELECT e.created_at,e.tenant_slug company_slug,
                              coalesce(t.name,e.tenant_slug,'Platform') company,
                              'Odoo'::text connector_kind,host(e.source_ip) address,e.event_type,e.severity,
                              e.actor_username actor,e.method,e.endpoint request_path,e.status_code,e.user_agent,e.detail,e.country_code
                         FROM security_events e LEFT JOIN tenants t ON t.slug=e.tenant_slug
                        WHERE e.source_ip IS NOT NULL
                       UNION ALL
                       SELECT e.created_at,e.company_slug,coalesce(g.name,e.company_slug,'Gateway connector'),
                              'Gateway',host(e.source_ip),e.event_type,e.severity,''::text,e.method,e.route,
                              e.status_code,''::text,e.detail,e.country_code
                         FROM gateway_events e LEFT JOIN gateway_companies g ON g.slug=e.company_slug
                        WHERE e.source_ip IS NOT NULL
                     )
                     SELECT count(*) FILTER (WHERE created_at>now()-interval '7 days') requests_7d,
                            count(*) FILTER (WHERE created_at>now()-interval '7 days' AND severity='high') high_risk_7d,
                            max(created_at) last_seen,
                            (array_agg(country_code ORDER BY created_at DESC) FILTER (WHERE country_code IS NOT NULL))[1] observed_country,
                            string_agg(DISTINCT company,', ' ORDER BY company) connectors
                       FROM activity WHERE address=%s {tenant_clause}''',params)
        overview=q.fetchone()
        event_clause=' AND company_slug=%s' if tenant_filter else ''
        event_params=[address.compressed]
        if tenant_filter:event_params.append(tenant_filter)
        q.execute(f'''WITH activity AS (
                       SELECT e.id,e.created_at,e.tenant_slug company_slug,
                              coalesce(t.name,e.tenant_slug,'Platform') company,
                              'Odoo'::text connector_kind,host(e.source_ip) address,e.event_type,e.severity,
                              e.actor_username actor,e.method,e.endpoint request_path,e.status_code,e.user_agent,e.detail,e.country_code
                         FROM security_events e LEFT JOIN tenants t ON t.slug=e.tenant_slug
                        WHERE e.source_ip IS NOT NULL
                       UNION ALL
                       SELECT e.id,e.created_at,e.company_slug,coalesce(g.name,e.company_slug,'Gateway connector'),
                              'Gateway',host(e.source_ip),e.event_type,e.severity,''::text,e.method,e.route,
                              e.status_code,''::text,e.detail,e.country_code
                         FROM gateway_events e LEFT JOIN gateway_companies g ON g.slug=e.company_slug
                        WHERE e.source_ip IS NOT NULL
                     )
                     SELECT * FROM activity WHERE address=%s {event_clause}
                      ORDER BY created_at DESC,id DESC LIMIT 100''',event_params)
        events=q.fetchall()
        for event in events:
            event['device'],event['browser'],event['os_name']=classify_user_agent(event['user_agent'])
    record,fetched_at,rdap_error=fetch_rdap_record(address,request.args.get('refresh')=='1')
    network=rdap_summary(record) if record else None
    source_url=f'https://rdap.org/ip/{urllib.parse.quote(address.compressed,safe=".:")}'
    body=render_template_string('''
      <div class="page-heading ip-detail-heading"><div><div class="eyebrow">SECURITY &amp; NETWORK INTELLIGENCE</div><h1><code>{{ip}}</code></h1><p class="muted">Public IP registration and observed middleware activity in one view.</p></div><div class="ip-detail-actions"><a class="button-link secondary-link" href="{{back_url}}">← Back to security monitor</a><a class="button-link" href="{{refresh_url}}">Refresh registry data</a></div></div>
      <div class="grid ip-detail-kpis">
        <section class="card"><span class="muted">Requests · 7 days</span><strong class="stat-value">{{overview.requests_7d or 0}}</strong></section>
        <section class="card"><span class="muted">High-risk events · 7 days</span><strong class="stat-value {{'risk-value' if overview.high_risk_7d else ''}}">{{overview.high_risk_7d or 0}}</strong></section>
        <section class="card"><span class="muted">Last observed</span><strong class="ip-detail-date">{{overview.last_seen.strftime('%d %b %Y, %H:%M UTC') if overview.last_seen else 'No activity recorded'}}</strong></section>
        <section class="card"><span class="muted">Connected company / connector</span><strong class="ip-detail-date">{{overview.connectors or 'Unknown'}}</strong></section>
      </div>
      <section class="card"><div class="section-heading"><div><div class="eyebrow">REGISTRY RECORD</div><h2>{{network.network_name if network else 'Registration data unavailable'}}</h2><p class="muted">Registration records identify the network allocation owner. They do not prove the physical location or identity of the person using this address.</p></div>{% if network and network.country %}<span class="country-badge" data-country-code="{{network.country}}">{{network.country}}</span>{% endif %}</div>
        {% if rdap_error %}<div class="flash">The registry did not respond: {{rdap_error}}. Activity details are still available below.</div>{% endif %}
        {% if network %}<div class="network-facts">
          <div><span>Registered organization</span><strong>{{network.organization}}</strong></div>
          <div><span>Registry authority</span><strong>{{network.registry}}</strong></div>
          <div><span>Network range</span><strong>{{network.start}} – {{network.end}}</strong></div>
          <div><span>CIDR</span><strong>{{network.cidrs|join(', ') if network.cidrs else 'Not provided'}}</strong></div>
          <div><span>Allocation type</span><strong>{{network.type}}</strong></div>
          <div><span>Registry country</span><strong><span data-country-code="{{network.country}}">{{network.country or 'Not provided'}}</span></strong><small>Registration country; observed country below comes from the edge request header.</small></div>
          <div><span>Country observed by Cloudflare</span><strong><span data-country-code="{{overview.observed_country or ''}}">{{overview.observed_country or 'Unavailable'}}</span></strong><small>Only available when Cloudflare IP Geolocation is enabled and the request passes through Cloudflare.</small></div>
          <div><span>Parent allocation</span><strong>{{network.parent}}</strong></div>
          <div><span>Registry status</span><strong>{{network.status}}</strong></div>
          <div><span>ASN</span><strong>{{network.asn}}</strong></div>
          <div><span>Registration ID</span><strong>{{network.handle}}</strong></div>
        </div>
        {% if network.events %}<div class="registry-events"><h3>Registry dates</h3><div class="registry-event-list">{% for item in network.events %}<div><span>{{item.action}}</span><strong>{{item.date}}</strong></div>{% endfor %}</div></div>{% endif %}
        {% if network.abuse_contacts %}<div class="registry-events"><h3>Abuse reporting contacts</h3><div class="registry-contact-list">{% for contact in network.abuse_contacts %}<div><strong>{{contact.name}}</strong><a href="mailto:{{contact.email}}">{{contact.email}}</a>{% if contact.address %}<span>{{contact.address}}</span>{% endif %}</div>{% endfor %}</div></div>{% endif %}
        {% if network.remarks %}<div class="registry-events"><h3>Registry notes</h3><ul>{% for remark in network.remarks %}<li>{{remark}}</li>{% endfor %}</ul></div>{% endif %}
        <p class="muted registry-source">Fetched {{fetched_at}} · <a href="{{source_url}}" target="_blank" rel="noopener noreferrer">Open source RDAP record</a></p>
        {% else %}<p class="muted">No allocation or organization details were returned for this address.</p>{% endif %}
      </section>
      <section class="card"><div class="section-heading"><div><div class="eyebrow">REQUEST HISTORY</div><h2>Recent activity</h2><p class="muted">Up to 100 latest events. Request payloads, credentials, cookies, and call audio are not included.</p></div>{% if tenant_filter %}<span class="pill">Filtered: {{connector_names.get(tenant_filter,tenant_filter)}}</span>{% endif %}</div>
        <div class="table-wrap"><table><thead><tr><th>Time</th><th>Company / connector</th><th>Event</th><th>Risk</th><th>Actor</th><th>Request</th><th>HTTP</th><th>Client</th><th>Details</th></tr></thead><tbody>{% for event in events %}<tr><td>{{event.created_at.strftime('%d %b %Y, %H:%M:%S UTC')}}</td><td>{{event.company}}<div class="muted">{{event.connector_kind}}</div></td><td>{{event.event_type.replace('_',' ')}}</td><td><span class="risk-pill {{event.severity}}">{{event.severity}}</span></td><td>{{event.actor or '—'}}</td><td><code>{{event.method}} {{event.request_path}}</code></td><td>{{event.status_code}}</td><td>{{event.device}}<div class="muted">{{event.browser}} · {{event.os_name}}</div></td><td>{{event.detail or '—'}}</td></tr>{% else %}<tr><td colspan="9">No middleware events were recorded for this IP.</td></tr>{% endfor %}</tbody></table></div>
      </section><script src="{{url_for('static',filename='security-monitor.js',v='1.3.11')}}" defer></script>
    ''',ip=address.compressed,overview=overview,network=network,rdap_error=rdap_error,fetched_at=fetched_at,
       source_url=source_url,events=events,tenant_filter=tenant_filter,connector_names=connector_names,
       back_url=url_for('security_page',ip=address.compressed,tenant=tenant_filter),
       refresh_url=url_for('security_ip_details',ip=address.compressed,tenant=tenant_filter,refresh=1))
    response=app.make_response(html(body));response.headers['Cache-Control']='no-store'
    return response

@app.get('/security')
@signed
def security_page():
    address_filter=request.args.get('ip','').strip()
    tenant_filter=request.args.get('tenant','').strip()
    if address_filter:
        try:address_filter=ipaddress.ip_address(address_filter).compressed
        except ValueError:abort(400)
    with db() as c,c.cursor() as q:
        q.execute('select slug,name from tenants order by name')
        tenant_options=q.fetchall()
        q.execute('select slug,name from gateway_companies order by name')
        gateway_options=q.fetchall()
        connector_options=tenant_options+gateway_options
        if tenant_filter and tenant_filter not in {row['slug'] for row in connector_options}:abort(404)
        q.execute('''SELECT count(*) FILTER (WHERE event_type='auth_failure') auth_failures,
                            count(*) FILTER (WHERE event_type='scanner_probe') probes,
                            count(*) FILTER (WHERE event_type='crawler_traffic') crawlers,
                            count(*) FILTER (WHERE event_type='blocked_request') blocked,
                            count(DISTINCT source_ip) FILTER (WHERE source_ip IS NOT NULL) distinct_ips,
                            count(*) FILTER (WHERE event_type='admin_activity') admin_activity
                     FROM security_events WHERE created_at>now()-interval '24 hours' ''')
        summary=q.fetchone()
        q.execute('''WITH activity AS (
                       SELECT host(e.source_ip) address,e.created_at,e.severity,e.country_code,e.user_agent,
                              coalesce(t.name,e.tenant_slug,'Platform') company
                         FROM security_events e LEFT JOIN tenants t ON t.slug=e.tenant_slug
                        WHERE e.source_ip IS NOT NULL AND e.created_at>now()-interval '7 days'
                       UNION ALL
                       SELECT host(e.source_ip),e.created_at,e.severity,e.country_code,''::text,
                              coalesce(g.name,e.company_slug,'Gateway connector')
                         FROM gateway_events e LEFT JOIN gateway_companies g ON g.slug=e.company_slug
                        WHERE e.source_ip IS NOT NULL AND e.created_at>now()-interval '7 days'
                     )
                     SELECT address,count(*) hits,max(created_at) last_seen,
                            count(*) FILTER (WHERE severity='high') high_risk,
                            (array_agg(country_code ORDER BY created_at DESC) FILTER (WHERE country_code IS NOT NULL))[1] country_code,
                            (array_agg(user_agent ORDER BY created_at DESC) FILTER (WHERE user_agent<>''))[1] user_agent,
                            string_agg(DISTINCT company,', ' ORDER BY company) connectors
                       FROM activity GROUP BY address ORDER BY high_risk DESC,hits DESC,last_seen DESC LIMIT 30''')
        top_ips=q.fetchall()
        q.execute('''SELECT t.slug,t.name,count(e.id) requests,
                            count(e.id) FILTER (WHERE e.severity='high') high_risk,
                            count(DISTINCT e.source_ip) FILTER (WHERE e.source_ip IS NOT NULL) source_ips,
                            max(e.created_at) last_seen
                     FROM tenants t LEFT JOIN security_events e
                       ON e.tenant_slug=t.slug AND e.created_at>now()-interval '24 hours'
                     GROUP BY t.slug,t.name ORDER BY requests DESC,t.name LIMIT 50''')
        company_activity=q.fetchall()
        conditions=[];params=[]
        if address_filter:conditions.append('e.address=%s');params.append(address_filter)
        if tenant_filter:conditions.append('e.tenant_slug=%s');params.append(tenant_filter)
        where=('WHERE '+ ' AND '.join(conditions)) if conditions else ''
        query=f'''WITH activity AS (
                    SELECT e.id,e.created_at,e.tenant_slug,coalesce(t.name,e.tenant_slug,'Platform') company,
                           'odoo'::text connector_kind,host(e.source_ip) address,e.event_type,e.severity,
                           e.actor_username,e.method,e.endpoint,e.status_code,e.user_agent,e.detail,e.country_code
                      FROM security_events e LEFT JOIN tenants t ON t.slug=e.tenant_slug
                    UNION ALL
                    SELECT e.id,e.created_at,e.company_slug,coalesce(g.name,e.company_slug,'Gateway connector'),
                           'gateway'::text,host(e.source_ip),e.event_type,e.severity,''::text,e.method,e.route,
                           e.status_code,''::text,e.detail,e.country_code
                      FROM gateway_events e LEFT JOIN gateway_companies g ON g.slug=e.company_slug
                  )
                  SELECT * FROM activity e {where} ORDER BY e.created_at DESC,e.id DESC LIMIT 250'''
        q.execute(query,params)
        events=q.fetchall()
        for row in events:
            row['device'],row['browser'],row['os_name']=classify_user_agent(row['user_agent'])
        for row in top_ips:
            row['device'],row['browser'],row['os_name']=classify_user_agent(row['user_agent'])
        q.execute('select host(address) address,reason,added_by,created_at from blocked_ips order by created_at desc limit 200')
        blocked=q.fetchall()
        blocked_set={row['address'] for row in blocked}
    body=render_template_string('''
      <div class="page-heading"><div><div class="eyebrow">SECURITY &amp; NETWORK OPERATIONS</div><h1>Security monitor</h1><p class="muted">Source IPs, administrator/API activity, failed sign-ins, crawler and scanner signals, and HTTP errors. Metadata only: request bodies, passwords, tokens, cookies and query strings are never stored.</p></div><a class="button-link" href="{{url_for('security_page')}}">Refresh</a></div>
      <div class="grid security-kpis">
        <section class="card"><b>Unique source IPs</b><p class="stat-value">{{summary.distinct_ips or 0}}</p><span class="muted">Last 24 hours</span></section>
        <section class="card"><b>Failed sign-ins</b><p class="stat-value risk-value">{{summary.auth_failures or 0}}</p><span class="muted">Last 24 hours</span></section>
        <section class="card"><b>Scanner / probe signals</b><p class="stat-value risk-value">{{summary.probes or 0}}</p><span class="muted">Last 24 hours</span></section>
        <section class="card"><b>Crawler / bot requests</b><p class="stat-value">{{summary.crawlers or 0}}</p><span class="muted">Last 24 hours</span></section>
        <section class="card"><b>Blocked requests</b><p class="stat-value">{{summary.blocked or 0}}</p><span class="muted">Last 24 hours</span></section>
        <section class="card"><b>Admin activity</b><p class="stat-value">{{summary.admin_activity or 0}}</p><span class="muted">Last 24 hours</span></section>
      </div>
      <section class="card"><h2>Security and traffic trends</h2><p class="muted">Hourly activity for the last 24 hours. Refreshes once a minute.</p><div class="chart-grid"><div class="chart-card"><h3>HTTP requests and crawler traffic</h3><canvas class="security-chart" data-chart="traffic" aria-label="HTTP and crawler request trend"></canvas></div><div class="chart-card"><h3>Authentication failures and scan probes</h3><canvas class="security-chart" data-chart="threats" aria-label="Security events trend"></canvas></div></div></section>
      <section class="card"><h2>Company activity · last 24 hours</h2><div class="table-wrap"><table><thead><tr><th>Company</th><th>HTTP/API events</th><th>High risk</th><th>Source IPs</th><th>Last activity</th></tr></thead><tbody>{% for row in company_activity %}<tr><td>{{row.name}} <span class="muted">({{row.slug}})</span></td><td>{{row.requests}}</td><td>{{row.high_risk}}</td><td>{{row.source_ips}}</td><td>{{row.last_seen.strftime('%Y-%m-%d %H:%M:%S %Z') if row.last_seen else '—'}}</td></tr>{% else %}<tr><td colspan="5">No connected companies.</td></tr>{% endfor %}</tbody></table></div></section>
      <section class="card"><h2>Most active source IPs</h2><p class="muted">Includes Odoo and gateway connector activity. Country is an edge-reported estimate when Cloudflare IP Geolocation is enabled. Device and browser are inferred from the user-agent and can be spoofed. Registration and ASN details open only when you choose RDAP.</p><div class="table-wrap"><table><thead><tr><th>Source IP</th><th>Country</th><th>Device / client</th><th>Connector(s)</th><th>Requests (7d)</th><th>High risk</th><th>Last seen</th><th>Trail / network</th><th>Action</th></tr></thead><tbody>{% for row in top_ips %}<tr><td><code>{{row.address}}</code></td><td><span data-country-code="{{row.country_code or ''}}">{{row.country_code or 'Unknown'}}</span></td><td>{{row.device}}<div class="muted">{{row.browser}} · {{row.os_name}}</div></td><td>{{row.connectors}}</td><td>{{row.hits}}</td><td>{{row.high_risk}}</td><td>{{row.last_seen.strftime('%Y-%m-%d %H:%M:%S %Z')}}</td><td><a href="{{url_for('security_ip_details',ip=row.address,tenant=tenant_filter)}}">View trail</a>{% if is_global(row.address) %}<br><a href="{{url_for('security_ip_details',ip=row.address)}}">IP registration details</a>{% endif %}</td><td>{% if row.address in blocked_set %}<span class="pill off">Blocked</span>{% elif is_global(row.address) and row.address != current_ip %}<form method="post" action="{{url_for('block_ip')}}"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="ip" value="{{row.address}}"><input type="hidden" name="reason" value="Blocked from Security Monitor after reviewing traffic"><button class="danger-button">Block HTTP</button></form>{% else %}<span class="muted">Local / current IP</span>{% endif %}</td></tr>{% else %}<tr><td colspan="9">No source IP activity recorded yet.</td></tr>{% endfor %}</tbody></table></div><p class="muted">HTTP block stops this source from reaching the middleware portal and HTTP API. It does not modify SIP, AMI, RTP, host firewall, or Cloudflare rules.</p></section>
      <section class="card"><h2>Blocked public IPs</h2><div class="table-wrap"><table><thead><tr><th>Address</th><th>Reason</th><th>Added by</th><th>Since</th><th>Action</th></tr></thead><tbody>{% for row in blocked %}<tr><td><code>{{row.address}}</code></td><td>{{row.reason}}</td><td>{{row.added_by}}</td><td>{{row.created_at.strftime('%Y-%m-%d %H:%M:%S %Z')}}</td><td><form method="post" action="{{url_for('unblock_ip')}}"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="ip" value="{{row.address}}"><button class="secondary">Unblock</button></form></td></tr>{% else %}<tr><td colspan="5">No manual HTTP IP blocks.</td></tr>{% endfor %}</tbody></table></div></section>
      <section class="card"><div class="section-heading"><div><h2>Activity trail{% if address_filter %}: <code>{{address_filter}}</code>{% endif %}</h2><p class="muted">Latest 250 events{% if address_filter or tenant_filter %} matching your filters{% endif %}. Odoo and gateway routes show the endpoint and response status; bodies, query strings, credentials, cookies and call audio are excluded.</p></div><form method="get" action="{{url_for('security_page')}}" class="ip-filter"><label for="security-ip">Source IP</label><input id="security-ip" name="ip" value="{{address_filter}}" placeholder="203.0.113.10"><label for="security-tenant">Company / connector</label><select id="security-tenant" name="tenant"><option value="">All companies</option>{% for item in connector_options %}<option value="{{item.slug}}" {{'selected' if item.slug==tenant_filter else ''}}>{{item.name}}</option>{% endfor %}</select><button class="secondary">Filter</button></form></div><div class="table-wrap"><table><thead><tr><th>Time</th><th>Source IP</th><th>Country</th><th>Device / client</th><th>Company / connector</th><th>Event</th><th>Level</th><th>Actor</th><th>Request</th><th>Status</th><th>Detail</th></tr></thead><tbody>{% for row in events %}<tr class="severity-{{row.severity}}"><td>{{row.created_at.strftime('%Y-%m-%d %H:%M:%S %Z')}}</td><td><code>{{row.address or '—'}}</code>{% if row.address and is_global(row.address) %}<div><a href="{{url_for('security_ip_details',ip=row.address)}}">Network details</a></div>{% endif %}</td><td><span data-country-code="{{row.country_code or ''}}">{{row.country_code or 'Unknown'}}</span></td><td>{{row.device}}<div class="muted">{{row.browser}} · {{row.os_name}}</div></td><td>{% if row.tenant_slug %}{% if row.connector_kind=='gateway' %}<a href="{{url_for('gateway_company_detail',slug=row.tenant_slug)}}">{{row.company or row.tenant_slug}}</a>{% else %}<a href="{{url_for('tenant_detail',slug=row.tenant_slug)}}">{{row.company or row.tenant_slug}}</a>{% endif %}<div class="muted">{{row.tenant_slug}}</div>{% else %}{{row.company or 'Platform'}}{% endif %}</td><td>{{row.event_type.replace('_',' ')}}</td><td><span class="risk-pill {{row.severity}}">{{row.severity}}</span></td><td>{{row.actor_username or '—'}}</td><td>{{row.method}} · {{row.endpoint}}</td><td>{{row.status_code}}</td><td class="ua-cell">{{row.detail}}<details><summary>User-agent</summary>{{row.user_agent or '—'}}</details></td></tr>{% else %}<tr><td colspan="11">No matching events.</td></tr>{% endfor %}</tbody></table></div></section>
      <p class="muted security-scope">Detection is heuristic. Crawler labels rely on user-agent strings; scanner labels rely on common scan signatures. Review an IP's trail before blocking it because shared VPN, NAT and carrier addresses can represent legitimate users.</p>
      <script src="{{url_for('static',filename='security-monitor.js',v='1.3.11')}}" defer></script>
    ''',summary=summary,top_ips=top_ips,company_activity=company_activity,tenant_options=tenant_options,
       tenant_filter=tenant_filter,connector_options=connector_options,blocked=blocked,blocked_set=blocked_set,events=events,
       address_filter=address_filter,current_ip=request_source_ip(),csrf=session['csrf'],
       is_global=lambda value:ipaddress.ip_address(value).is_global)
    response=app.make_response(html(body));response.headers['Cache-Control']='no-store'
    return response

@app.post('/security/block')
@signed
def block_ip():
    if not csrf_valid('csrf'):abort(400)
    try:address=ipaddress.ip_address(request.form.get('ip','').strip())
    except ValueError:abort(400)
    if not address.is_global or address.compressed==request_source_ip():
        flash('Only a different public source IP can be blocked.')
        return redirect(url_for('security_page'))
    reason=request.form.get('reason','').strip()[:250] or 'Manually blocked after security review'
    actor=session.get('user','')[:120]
    with db() as c,c.cursor() as q:
        q.execute('''INSERT INTO blocked_ips(address,reason,added_by) VALUES(%s,%s,%s)
                     ON CONFLICT(address) DO UPDATE SET reason=EXCLUDED.reason,added_by=EXCLUDED.added_by''',
                  (address.compressed,reason,actor))
    invalidate_blocked_ip_cache()
    audit('', 'http-ip-blocked',f'{address.compressed}: {reason}')
    flash(f'HTTP access blocked for {address.compressed}. SIP and server firewall rules were not changed.')
    return redirect(url_for('security_page'))

@app.post('/security/unblock')
@signed
def unblock_ip():
    if not csrf_valid('csrf'):abort(400)
    try:address=ipaddress.ip_address(request.form.get('ip','').strip()).compressed
    except ValueError:abort(400)
    with db() as c,c.cursor() as q:q.execute('delete from blocked_ips where address=%s',(address,))
    invalidate_blocked_ip_cache()
    audit('', 'http-ip-unblocked',address)
    flash(f'HTTP access unblocked for {address}.')
    return redirect(url_for('security_page'))

@app.get('/api/security/metrics')
@signed
def api_security_metrics():
    with db() as c,c.cursor() as q:
        q.execute('''SELECT date_trunc('hour',created_at) bucket,count(*) requests,
                            count(*) FILTER (WHERE event_type='crawler_traffic') crawlers,
                            count(*) FILTER (WHERE event_type='auth_failure') auth_failures,
                            count(*) FILTER (WHERE event_type='scanner_probe') probes,
                            count(*) FILTER (WHERE event_type='blocked_request') blocked
                     FROM security_events WHERE created_at>now()-interval '24 hours'
                     GROUP BY bucket ORDER BY bucket''')
        rows=q.fetchall()
    return jsonify([{'time':row['bucket'].isoformat(),'requests':row['requests'],'crawlers':row['crawlers'],
                     'auth_failures':row['auth_failures'],'probes':row['probes'],'blocked':row['blocked']}
                    for row in rows])

def parse_network_list(value):
    networks=[]
    for item in re.split(r'[\s,;]+',value.strip()):
        if not item:continue
        network=ipaddress.ip_network(item,strict=False)
        if network not in networks:networks.append(network)
    if not networks:raise ValueError('Enter at least one allowed IP address or CIDR network.')
    if len(networks)>100:raise ValueError('A company can have at most 100 source networks.')
    return [network.with_prefixlen for network in networks]

def write_gateway_event(slug,source_ip,event_type,severity,method,status,bytes_in=0,bytes_out=0,detail=''):
    global _LAST_GATEWAY_PURGE
    try:ipaddress.ip_address(source_ip)
    except ValueError:source_ip=''
    route=(request.url_rule.rule if request.url_rule else 'unmatched_route')[:160]
    with db() as c,c.cursor() as q:
        q.execute('''INSERT INTO gateway_events(company_slug,source_ip,event_type,severity,method,route,status_code,bytes_in,bytes_out,detail,country_code)
                     VALUES(%s,CAST(NULLIF(%s,'') AS inet),%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                  (slug,source_ip,event_type,severity,method[:12],route,status,max(0,int(bytes_in)),max(0,int(bytes_out)),detail[:240],request_country_code() or None))
        now=time.monotonic()
        if now-_LAST_GATEWAY_PURGE>3600:
            with _EVENT_RETENTION_LOCK:
                if now-_LAST_GATEWAY_PURGE>3600:
                    q.execute("delete from gateway_events where created_at<now()-interval '30 days'")
                    _LAST_GATEWAY_PURGE=now

def gateway_alert(slug,source_ip,reason):
    try:
        with db() as c,c.cursor() as q:q.execute('select name from gateway_companies where slug=%s',(slug,));row=q.fetchone()
        company=row['name'] if row else slug
        threading.Thread(target=send_admin_alert,
            args=(f'gateway-security:{slug}:{source_ip}',f'Gateway security activity · {company}',
                  f'Gateway activity was flagged for {company} ({slug}).\nSource IP: {source_ip or "unknown"}.\nSignal: {reason}.\nReview Gateway companies and Security monitor before blocking or changing access.'),daemon=True).start()
    except Exception:app.logger.warning('Could not schedule gateway security alert.')

@app.route('/gateway',methods=['GET','POST'])
@signed
def gateway_companies_page():
    if request.method=='POST':
        check_csrf()
        name=request.form.get('name','').strip()[:120]
        try:
            networks=parse_network_list(request.form.get('allowed_networks',''))
            limit=int(request.form.get('requests_per_minute','60'))
            if not name:raise ValueError('Enter a company name.')
            if not 1<=limit<=10000:raise ValueError('The request limit must be between 1 and 10000 per minute.')
            slug=re.sub(r'[^a-z0-9]+','-',name.casefold()).strip('-')[:32]+'-'+secrets.token_hex(3)
            token=secrets.token_urlsafe(40)
            with db() as c,c.cursor() as q:
                q.execute('''INSERT INTO gateway_companies(slug,name,token_hash,token_enc,allowed_networks,requests_per_minute)
                             VALUES(%s,%s,%s,%s,%s,%s)''',
                          (slug,name,hashlib.sha256(token.encode()).hexdigest(),seal(token),networks,limit))
            session['new_gateway_slug']=slug
            audit(f'gateway:{slug}','gateway-company-created',f'Allowed networks: {len(networks)}; limit: {limit}/minute')
            return redirect(url_for('gateway_companies_page'))
        except Exception as exc:
            flash(f'Gateway company was not added: {str(exc)[:240]}')
    reveal=None;new_slug=session.pop('new_gateway_slug',None)
    with db() as c,c.cursor() as q:
        if new_slug:
            q.execute('select slug,name,token_enc from gateway_companies where slug=%s',(new_slug,));new_row=q.fetchone()
            if new_row and new_row['token_enc']:
                reveal={'slug':new_row['slug'],'name':new_row['name'],'token':unseal(new_row['token_enc'])}
                q.execute('update gateway_companies set token_enc=null where slug=%s',(new_slug,))
        q.execute('''SELECT g.slug,g.name,g.active,g.allowed_networks,g.requests_per_minute,g.request_total,
                            g.bytes_in,g.bytes_out,g.created_at,g.last_seen,
                            count(e.id) FILTER (WHERE e.created_at>now()-interval '24 hours') requests_24h,
                            count(e.id) FILTER (WHERE e.severity IN ('medium','high') AND e.created_at>now()-interval '24 hours') alerts_24h,
                            count(DISTINCT e.source_ip) FILTER (WHERE e.created_at>now()-interval '24 hours') source_ips_24h
                     FROM gateway_companies g LEFT JOIN gateway_events e ON e.company_slug=g.slug
                     GROUP BY g.id ORDER BY g.created_at DESC''')
        companies=q.fetchall()
    body=render_template_string('''<div class="page-heading"><div><div class="eyebrow">EXTERNAL SOFTWARE CONNECTORS</div><h1>Gateway companies</h1><p class="muted">Non-Odoo customers connect using a one-time shown bearer token. The gateway stores connection metadata and usage counters only; submitted event bodies are validated in memory and discarded.</p></div><a class="button-link" href="{{url_for('security_page')}}">Security monitor</a></div>
      {% if reveal %}<section class="card flash"><b>Copy this gateway token now. It will not be shown again.</b><p>{{reveal.name}} · <code>{{reveal.slug}}</code></p><label>HTTPS activity endpoint</label><input readonly value="{{url_for('gateway_activity',slug=reveal.slug,_external=True)}}"><label>Bearer token</label><input readonly value="{{reveal.token}}"><p class="muted">Keep the token private. Rotate it if it is lost. This API records metadata only; it does not proxy arbitrary business payloads.</p></section>{% endif %}
      <section class="card"><h2>Add non-Odoo company</h2><p class="muted">The API accepts only activity type, status, direction, and byte counts. It does not save customer names, numbers, message contents, call audio, or request bodies.</p><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><div class="form-grid"><div><label>Company name</label><input name="name" maxlength="120" required></div><div><label>Request ceiling per minute</label><input name="requests_per_minute" type="number" min="1" max="10000" value="60" required></div></div><label>Allowed source IPs / CIDRs (comma or newline separated)</label><textarea name="allowed_networks" rows="3" placeholder="203.0.113.10&#10;198.51.100.0/24" required></textarea><button>Create gateway company and one-time token</button></form></section>
      <section class="card"><h2>Connected companies</h2><div class="table-wrap"><table><thead><tr><th>Company</th><th>Status</th><th>Sources</th><th>Requests · 24h</th><th>Signals · 24h</th><th>Usage total</th><th>Last activity</th><th>Actions</th></tr></thead><tbody>{% for g in companies %}<tr><td><b>{{g.name}}</b><div class="muted"><code>{{g.slug}}</code></div></td><td><span class="pill {{'off' if not g.active else ''}}">{{'Active' if g.active else 'Blocked'}}</span></td><td>{{g.allowed_networks|join(', ')}}</td><td>{{g.requests_24h or 0}} <span class="muted">/ {{g.requests_per_minute}} per min</span></td><td>{{g.alerts_24h or 0}} <span class="muted">· {{g.source_ips_24h or 0}} IPs</span></td><td>{{size(g.bytes_in)}} in / {{size(g.bytes_out)}} out</td><td>{{g.last_seen.strftime('%Y-%m-%d %H:%M:%S %Z') if g.last_seen else 'Never'}}</td><td><a href="{{url_for('gateway_company_detail',slug=g.slug)}}">Activity &amp; graphs</a><form class="inline" method="post" action="{{url_for('gateway_toggle',slug=g.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">{{'Block' if g.active else 'Enable'}}</button></form><form class="inline" method="post" action="{{url_for('gateway_rotate_token',slug=g.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">Rotate token</button></form></td></tr>{% else %}<tr><td colspan="8">No external software companies registered.</td></tr>{% endfor %}</tbody></table></div></section>
      <section class="card"><h2>Client integration</h2><p>POST activity metadata to <code>https://{{host}}/api/v1/gateway/COMPANY_SLUG/activity</code> with <code>Authorization: Bearer TOKEN</code> and JSON fields <code>event_type</code>, optional <code>status_code</code> and <code>direction</code>. Do not send customer content. Source IP must match the company allowlist. A request over the configured rate ceiling receives HTTP 429 and raises a throttled admin email alert.</p></section>
      <script src="{{url_for('static',filename='gateway-monitor.js',v='1.3.11')}}" defer></script>''',
        companies=companies,reveal=reveal,csrf=session['csrf'],host=PBX_HOST,size=fmt_size)
    response=app.make_response(html(body));response.headers['Cache-Control']='no-store';return response

@app.post('/gateway/<slug>/toggle')
@signed
def gateway_toggle(slug):
    check_csrf()
    with db() as c,c.cursor() as q:
        q.execute('update gateway_companies set active=not active where slug=%s returning active',(slug,));row=q.fetchone()
    if not row:abort(404)
    audit(f'gateway:{slug}','gateway-company-status-changed','Enabled' if row['active'] else 'Blocked')
    flash('Gateway company '+('enabled.' if row['active'] else 'blocked.'))
    return redirect(url_for('gateway_companies_page'))

@app.post('/gateway/<slug>/rotate-token')
@signed
def gateway_rotate_token(slug):
    check_csrf();token=secrets.token_urlsafe(40)
    with db() as c,c.cursor() as q:
        q.execute('update gateway_companies set token_hash=%s,token_enc=%s where slug=%s returning slug',
                  (hashlib.sha256(token.encode()).hexdigest(),seal(token),slug));row=q.fetchone()
    if not row:abort(404)
    session['new_gateway_slug']=slug
    audit(f'gateway:{slug}','gateway-token-rotated','Previous connector credential revoked; new token shown once')
    return redirect(url_for('gateway_companies_page'))

@app.post('/api/v1/gateway/<slug>/activity')
def gateway_activity(slug):
    source_ip=request_source_ip();authorization=request.headers.get('Authorization','');scheme,_,raw=authorization.partition(' ')
    try:
        with db() as c,c.cursor() as q:q.execute('select * from gateway_companies where slug=%s',(slug,));company=q.fetchone()
    except Exception:
        return jsonify(error='Gateway temporarily unavailable'),503
    if not company:return jsonify(error='Gateway company not found'),404
    if request.content_length and request.content_length>16384:
        write_gateway_event(slug,source_ip,'request_too_large','medium','POST',413,request.content_length,0,'Gateway metadata request exceeded 16 KB.')
        return jsonify(error='Gateway metadata request must be 16 KB or smaller'),413
    try:allowed=any(ipaddress.ip_address(source_ip) in ipaddress.ip_network(net,strict=False) for net in company['allowed_networks'])
    except ValueError:allowed=False
    if not company['active']:
        write_gateway_event(slug,source_ip,'blocked_company','high','POST',403,request.content_length or 0,0,'Company gateway is disabled.')
        return jsonify(error='Gateway company is disabled'),403
    if scheme.casefold()!='bearer' or not hmac.compare_digest(hashlib.sha256(raw.encode()).hexdigest(),company['token_hash']):
        write_gateway_event(slug,source_ip,'auth_failure','high','POST',401,request.content_length or 0,0,'Invalid connector credential.')
        gateway_alert(slug,source_ip,'invalid connector credential')
        return jsonify(error='Invalid gateway credentials'),401
    if not allowed:
        write_gateway_event(slug,source_ip,'ip_not_allowed','high','POST',403,request.content_length or 0,0,'Source IP is outside the configured company allowlist.')
        gateway_alert(slug,source_ip,'connection from an unapproved source IP')
        return jsonify(error='Source IP is not allowed'),403
    with db() as c,c.cursor() as q:
        q.execute("select count(*) n from gateway_events where company_slug=%s and created_at>now()-interval '1 minute' and severity='low'",(slug,));recent=q.fetchone()['n']
    if recent>=company['requests_per_minute']:
        write_gateway_event(slug,source_ip,'rate_limit','medium','POST',429,request.content_length or 0,0,'Configured per-minute request ceiling exceeded.')
        gateway_alert(slug,source_ip,'request rate exceeded the company limit')
        return jsonify(error='Gateway request rate limit exceeded'),429
    raw_body=request.get_data(cache=False)
    if len(raw_body)>16384:
        write_gateway_event(slug,source_ip,'request_too_large','medium','POST',413,len(raw_body),0,'Gateway metadata request exceeded 16 KB.')
        return jsonify(error='Gateway metadata request must be 16 KB or smaller'),413
    try:payload=json.loads(raw_body.decode('utf-8')) if raw_body else {}
    except (UnicodeDecodeError,json.JSONDecodeError):payload={}
    if not isinstance(payload,dict):payload={}
    event_type=str(payload.get('event_type','activity')).strip().casefold()
    if not re.fullmatch(r'[a-z][a-z0-9_.-]{0,39}',event_type):event_type='invalid_event_type'
    direction=str(payload.get('direction','')).strip().casefold()
    detail=f'direction={direction}' if direction in ('inbound','outbound','internal') else ''
    try:status=int(payload.get('status_code',200));status=status if 100<=status<=599 else 200
    except (TypeError,ValueError):status=200
    size_in=len(raw_body)
    response=jsonify(accepted=True,company=slug,stored='metadata only')
    response_size=len(response.get_data())
    write_gateway_event(slug,source_ip,event_type,'low','POST',status,size_in,response_size,detail)
    with db() as c,c.cursor() as q:
        q.execute('update gateway_companies set request_total=request_total+1,bytes_in=bytes_in+%s,bytes_out=bytes_out+%s,last_seen=now() where slug=%s',
                  (size_in,response_size,slug))
    return response,202

@app.post('/gateway/<slug>/settings')
@signed
def gateway_settings(slug):
    check_csrf()
    try:
        networks=parse_network_list(request.form.get('allowed_networks',''))
        limit=int(request.form.get('requests_per_minute','60'))
        if not 1<=limit<=10000:raise ValueError('The request limit must be between 1 and 10000 per minute.')
        with db() as c,c.cursor() as q:
            q.execute('update gateway_companies set allowed_networks=%s,requests_per_minute=%s where slug=%s returning name',
                      (networks,limit,slug));row=q.fetchone()
        if not row:abort(404)
        audit(f'gateway:{slug}','gateway-company-settings-updated',f'Allowed networks: {len(networks)}; limit: {limit}/minute')
        flash('Gateway allowlist and request ceiling updated.')
    except (ValueError,TypeError) as exc:
        flash(f'Gateway settings were not updated: {str(exc)[:240]}')
    return redirect(url_for('gateway_company_detail',slug=slug))

@app.get('/gateway/<slug>')
@signed
def gateway_company_detail(slug):
    with db() as c,c.cursor() as q:
        q.execute('select * from gateway_companies where slug=%s',(slug,));company=q.fetchone()
        if not company:abort(404)
        q.execute('''SELECT id,created_at,host(source_ip) source_ip,event_type,severity,method,route,status_code,bytes_in,bytes_out,detail
                     FROM gateway_events WHERE company_slug=%s ORDER BY id DESC LIMIT 250''',(slug,));events=q.fetchall()
    body=render_template_string('''<div class="page-heading"><div><div class="eyebrow">EXTERNAL GATEWAY</div><h1>{{company.name}}</h1><p class="muted">{{company.slug}} · {{'Active' if company.active else 'Blocked'}} · no request payloads are retained.</p></div><a class="button-link" href="{{url_for('gateway_companies_page')}}">All gateways</a></div>
      <div class="grid security-kpis"><section class="card"><b>Total requests</b><p class="stat-value">{{company.request_total}}</p></section><section class="card"><b>Bytes received</b><p class="stat-value">{{size(company.bytes_in)}}</p></section><section class="card"><b>Bytes sent</b><p class="stat-value">{{size(company.bytes_out)}}</p></section><section class="card"><b>Rate limit</b><p class="stat-value">{{company.requests_per_minute}}/min</p></section></div>
      <section class="card"><h2>Gateway activity trends</h2><p class="muted">Hourly requests and security signals, last 24 hours. No business payload is graphed or retained.</p><div class="chart-grid"><div class="chart-card"><h3>Requests per hour</h3><canvas class="gateway-chart" data-kind="usage" aria-label="Gateway requests chart"></canvas></div><div class="chart-card"><h3>Transferred data per hour</h3><canvas class="gateway-chart" data-kind="bandwidth" aria-label="Gateway bandwidth chart"></canvas></div><div class="chart-card"><h3>Unusual activity</h3><canvas class="gateway-chart" data-kind="risk" aria-label="Gateway security alerts chart"></canvas></div></div></section>
      <section class="card"><h2>Allowed source networks</h2><p class="muted">Use multiple IPv4/IPv6 addresses or CIDR ranges, separated by commas or new lines. Unlisted addresses are rejected and generate an alert.</p><form method="post" action="{{url_for('gateway_settings',slug=company.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><label>Allowed source IPs / CIDRs</label><textarea name="allowed_networks" rows="4" required>{{company.allowed_networks|join('\n')}}</textarea><label>Request ceiling per minute</label><input name="requests_per_minute" type="number" min="1" max="10000" value="{{company.requests_per_minute}}" required><button>Save gateway limits</button></form><p class="muted">Bandwidth totals use request content length and actual HTTP response body size; no request content is retained.</p></section>
      <section class="card"><h2>Recent connection trail</h2><div class="table-wrap"><table><thead><tr><th>Time</th><th>Source IP</th><th>Event</th><th>Risk</th><th>Method / route</th><th>Status</th><th>Bytes in/out</th></tr></thead><tbody>{% for e in events %}<tr class="severity-{{e.severity}}"><td>{{e.created_at.strftime('%Y-%m-%d %H:%M:%S %Z')}}</td><td><code>{{e.source_ip or '—'}}</code>{% if e.source_ip and is_global(e.source_ip) and e.source_ip!=current_ip %}<form method="post" action="{{url_for('block_ip')}}"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="ip" value="{{e.source_ip}}"><input type="hidden" name="reason" value="Blocked after gateway activity review"><button class="danger-button">Block HTTP</button></form>{% endif %}</td><td>{{e.event_type}}<div class="muted">{{e.detail}}</div></td><td>{{e.severity}}</td><td>{{e.method}} {{e.route}}</td><td>{{e.status_code}}</td><td>{{size(e.bytes_in)}} / {{size(e.bytes_out)}}</td></tr>{% else %}<tr><td colspan="7">No activity has been received.</td></tr>{% endfor %}</tbody></table></div></section><script>window.gatewaySlug={{company.slug|tojson}};</script><script src="{{url_for('static',filename='gateway-monitor.js')}}" defer></script>''',company=company,events=events,size=fmt_size,current_ip=request_source_ip(),csrf=session['csrf'],is_global=lambda value:ipaddress.ip_address(value).is_global)
    response=app.make_response(html(body));response.headers['Cache-Control']='no-store';return response

@app.get('/api/gateway/<slug>/metrics')
@signed
def api_gateway_metrics(slug):
    with db() as c,c.cursor() as q:
        q.execute('select 1 from gateway_companies where slug=%s',(slug,))
        if not q.fetchone():abort(404)
        q.execute('''SELECT date_trunc('hour',created_at) bucket,count(*) requests,
                            count(*) FILTER (WHERE severity IN ('medium','high')) suspicious,
                            sum(bytes_in) bytes_in,sum(bytes_out) bytes_out
                     FROM gateway_events WHERE company_slug=%s AND created_at>now()-interval '24 hours'
                     GROUP BY bucket ORDER BY bucket''',(slug,));rows=q.fetchall()
    return jsonify([{'time':r['bucket'].isoformat(),'requests':r['requests'],'suspicious':r['suspicious'],
                     'bytes_in':r['bytes_in'] or 0,'bytes_out':r['bytes_out'] or 0} for r in rows])

@app.get('/audit')
@signed
def audit_page():
    with db() as c,c.cursor() as q:
        q.execute('''SELECT a.created_at,a.tenant_slug,a.action,a.detail,a.source_ip::text source_ip,
                            a.actor_username,coalesce(t.name,a.tenant_slug,'Platform') company
                     FROM audit_log a LEFT JOIN tenants t ON t.slug=a.tenant_slug
                     ORDER BY a.id DESC LIMIT 250''')
        entries=q.fetchall()
    body=render_template_string('''<div class="page-heading"><div><div class="eyebrow">SECURITY &amp; OPERATIONS</div><h1>Audit log</h1><p class="muted">Latest 250 middleware administration, pairing, synchronization and service actions.</p></div></div><section class="card"><div class="table-wrap"><table><thead><tr><th>Time</th><th>Actor</th><th>Source IP</th><th>Company</th><th>Action</th><th>Details</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{row.created_at.strftime('%Y-%m-%d %H:%M:%S %Z')}}</td><td>{{row.actor_username or 'System'}}</td><td><code>{{row.source_ip or '—'}}</code></td><td>{{row.company or 'Platform'}}</td><td>{{row.action}}</td><td>{{row.detail or '—'}}</td></tr>{% else %}<tr><td colspan="6">No audit events have been recorded.</td></tr>{% endfor %}</tbody></table></div></section>''',rows=entries)
    return html(body)

@app.get('/logout')
def logout():session.clear();return redirect(url_for('login'))

@app.get('/')
def dashboard():
    if not session.get('user'):return redirect(url_for('login'))
    with db() as c,c.cursor() as q:q.execute('select * from tenants order by id');tenants=q.fetchall()
    pairing=None
    token_hash=session.pop('new_pairing_hash',None)
    if token_hash:
        with db() as c,c.cursor() as q:
            q.execute('select label,organization_name,expires_at,token_enc from pairing_tokens where token_hash=%s',(token_hash,)); row=q.fetchone()
            if row and row['token_enc']:
                pairing={'label':row['label'],'organization_name':row['organization_name'],'token':unseal(row['token_enc']),'expires':row['expires_at']}
                q.execute('update pairing_tokens set token_enc=null where token_hash=%s',(token_hash,))
    body=render_template_string(DASH,tenants=tenants,host=PBX_HOST,ip=PUBLIC_IP,interval=SYNC_MINUTES,csrf=session['csrf'],pairing=pairing,middleware_url=MIDDLEWARE_URL,ports=tenant_ports,local=LOCAL_MODE)
    usage={t['slug']:tenant_usage(t['slug']) for t in tenants}
    host=host_usage()
    body += render_template_string('''<section class="card"><h2>Host health</h2><div class="stats"><div class="stat"><div class="stat-label">CPU cores</div><div class="stat-value">{{host.cpu_count}}</div><span class="muted">Load {{host.load}}</span></div><div class="stat"><div class="stat-label">Memory</div><div class="stat-value">{{host.ram_used_pct}}%</div><span class="muted">{{size(host.ram_used)}} / {{size(host.ram_total)}}</span></div><div class="stat"><div class="stat-label">Data disk</div><div class="stat-value">{{host.disk_used_pct}}%</div><span class="muted">{{size(host.disk_used)}} / {{size(host.disk_total)}}</span></div></div></section><section class="card"><h2>Per-company usage</h2><div class="table-wrap"><table><thead><tr><th>Company</th><th>Data / cache</th><th>CDR rows</th><th>Active calls</th><th>PBX &amp; AI memory</th><th>CPU time</th><th>Network in / out</th></tr></thead><tbody>{% for t in tenants %}{% set u=usage[t.slug] %}<tr><td>{{t.name}}<div class="muted">{{t.slug}}</div></td><td>{{size(u.bytes)}}</td><td>{{u.calls}}</td><td>{{u.active}}</td><td>{{size(u.rss)}}</td><td>{{'%.1f'|format(u.cpu_seconds)}} s</td><td>{% if u.network_rx is not none %}{{size(u.network_rx)}} / {{size(u.network_tx)}}{% else %}<span class="muted">Not available in local mode</span>{% endif %}</td></tr>{% else %}<tr><td colspan="7">No tenant usage yet.</td></tr>{% endfor %}</tbody></table></div><p class="muted">Network totals are collected per systemd tenant service when IP accounting is supported.</p></section>''',tenants=tenants,usage=usage,host=host,size=fmt_size)
    body += render_template_string('''<section class="card"><h2>Live usage and network</h2><p class="muted">Refreshes every 10 seconds while this page is open. History is retained for 24 hours. Network rates are estimated from Linux interface counters and exclude loopback traffic.</p><div class="chart-grid"><div class="chart-card"><h3>Host memory</h3><canvas class="live-chart" data-metric="ram_pct" aria-label="Host memory use chart"></canvas></div><div class="chart-card"><h3>Host disk</h3><canvas class="live-chart" data-metric="disk_pct" aria-label="Host disk use chart"></canvas></div><div class="chart-card"><h3>Network received</h3><canvas class="live-chart" data-metric="network_rx_rate" aria-label="Network receive rate chart"></canvas></div><div class="chart-card"><h3>Network sent</h3><canvas class="live-chart" data-metric="network_tx_rate" aria-label="Network send rate chart"></canvas></div><div class="chart-card"><h3>Company data storage</h3><canvas class="live-chart" data-metric="tenant_bytes" data-slug="{{first_slug}}" aria-label="Company data storage chart"></canvas><select class="chart-tenant" aria-label="Company for cache chart">{% for t in tenants %}<option value="{{t.slug}}">{{t.name}}</option>{% endfor %}</select></div></div></section>''',first_slug=tenants[0]['slug'] if tenants else '')
    body += render_template_string('''<section class="card"><h2>Odoo setup values</h2>{% for t in tenants %}<p>{{t.name}} · <a href="{{url_for('tenant_detail',slug=t.slug)}}">Company storage, cached files, SIP users &amp; PBX settings</a> · <form class="inline" method="post" action="{{url_for('tenant_setup',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">View connection values</button></form></p>{% else %}<p>Add a tenant first.</p>{% endfor %}</section><script src="{{url_for('static',filename='middleware-dashboard.js',v='1.3.11')}}" defer></script>''',tenants=tenants,csrf=session['csrf'])
    response=app.make_response(html(body)); response.headers['Cache-Control']='no-store'
    return response

@app.post('/tenant/add')
def add_tenant():
    if not session.get('user'):return redirect(url_for('login'))
    if not csrf_valid('csrf'):abort(400)
    try:
        name=request.form.get('name','').strip()[:120]; organization=request.form.get('organization_name','').strip()[:120] or name
        link=request.form.get('config_url','').strip(); net=ipaddress.ip_network(request.form.get('odoo_ip',''),strict=False)
        parsed=urllib.parse.urlparse(link)
        if not name or net.version!=4 or parsed.scheme!='https' or not parsed.path.endswith('/pjsip'):raise ValueError('Enter a company name, Odoo IPv4 address, and HTTPS provider Configuration Link ending in /pjsip.')
        with db() as c,c.cursor() as q:
            q.execute('select coalesce(max(slot),-1)+1 slot from tenants');slot=q.fetchone()['slot']
            if slot>=50:raise ValueError('Tenant port allocation limit reached (50 isolated RTP ranges).')
            slug=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:30]+'-'+secrets.token_hex(3)
            ami=secrets.token_urlsafe(32)
            q.execute('''insert into tenants(slug,name,config_url_enc,odoo_ip,slot,ami_password_enc,sync_minutes,organization_name)
                         values(%s,%s,%s,%s,%s,%s,%s,%s) returning *''',(slug,name,seal(link),str(net),slot,seal(ami),SYNC_MINUTES,organization));t=q.fetchone()
        create_instance(t,link,ami)
        res=systemd('enable',f'dotbd-asterisk@{slug}.service')
        if res.returncode:raise RuntimeError(res.stderr[:500])
        systemd('start',f'dotbd-asterisk@{slug}.service');audit(slug,'created','Isolated tenant Asterisk instance provisioned')
        flash('Tenant PBX provisioned. Sync it after confirming Odoo permits the server IP.')
    except Exception as e:flash(f'Tenant was not added: {str(e)[:500]}')
    return redirect(url_for('dashboard'))

@app.get('/tenant/<slug>/sync')
def sync_tenant_link(slug):
    """Keep a direct browser visit informative without performing a mutation."""
    if not session.get('user'):
        return redirect(url_for('login'))
    flash('Sync runs through the protected Sync now button. Open the dashboard to use it.')
    return redirect(url_for('dashboard'))

@app.post('/api/v1/tenant/<slug>/sync')
def api_sync_tenant(slug):
    """Allow the paired Odoo provider to refresh its protected config URL and sync."""
    authorization=request.headers.get('Authorization','')
    scheme,_,raw_token=authorization.partition(' ')
    if scheme.lower()!='bearer' or not raw_token.strip():
        return jsonify(error='Tenant sync credential required'),401
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',slug):
        return jsonify(error='Invalid tenant identifier'),404
    payload=request.get_json(silent=True) or {}
    with db() as c,c.cursor() as q:
        q.execute('select active,sync_token_hash,config_url_enc from tenants where slug=%s',(slug,))
        tenant=q.fetchone()
    if not tenant or not tenant['active']:
        return jsonify(error='Tenant is missing or inactive'),404
    supplied_hash=hashlib.sha256(raw_token.strip().encode()).hexdigest()
    if not tenant['sync_token_hash'] or not hmac.compare_digest(supplied_hash,tenant['sync_token_hash']):
        return jsonify(error='Tenant sync credential is invalid; reconnect this provider from Odoo'),401
    try:
        new_link=payload.get('config_url')
        if new_link:
            if not isinstance(new_link,str) or len(new_link)>2048:
                raise ValueError('Odoo Configuration Link is invalid.')
            parsed=urllib.parse.urlparse(new_link)
            host=(parsed.hostname or '').lower().rstrip('.')
            old_host=(urllib.parse.urlparse(unseal(tenant['config_url_enc'])).hostname or '').lower().rstrip('.')
            local_http=parsed.scheme=='http' and host in ('localhost','127.0.0.1','::1')
            if ((parsed.scheme!='https' and not local_http) or not host or parsed.username or parsed.password
                    or parsed.fragment or not parsed.path.endswith('/pjsip') or host!=old_host):
                raise ValueError('Updated Odoo Configuration Link must use HTTPS and the same Odoo host.')
            with db() as c,c.cursor() as q:
                q.execute('update tenants set config_url_enc=%s where slug=%s',(seal(new_link),slug))
        sync(slug)
    except Exception as exc:
        record_sync_error(slug,exc)
        return jsonify(error='PBX synchronization failed; see the middleware audit log for details.'),502
    return jsonify(ok=True)

@app.post('/tenant/<slug>/sync')
def sync_tenant_route(slug):
    if not session.get('user'):return redirect(url_for('login'))
    if not csrf_valid('csrf'):abort(400)
    try:
        p=sync(slug);flash(f'Sync complete. WSS {p["wss"]}, SIP {p["sip"]}, AMI {p["ami"]}.')
    except Exception as e:
        record_sync_error(slug,e);flash(f'Sync failed: {str(e)[:500]}')
    return redirect(url_for('dashboard'))

@app.post('/tenant/<slug>/restart')
def restart_tenant(slug):
    if not session.get('user'):return redirect(url_for('login'))
    if not csrf_valid('csrf'):abort(400)
    with db() as c,c.cursor() as q:q.execute('select active from tenants where slug=%s',(slug,));tenant=q.fetchone()
    if not tenant:abort(404)
    if not tenant['active']:
        flash('Activate this company before restarting its PBX.')
        return redirect(url_for('dashboard'))
    try:
        result=systemd('restart',f'dotbd-asterisk@{slug}.service')
        if result.returncode:raise RuntimeError((result.stderr or result.stdout or 'PBX restart failed')[:300])
        audit(slug,'pbx-restarted','Administrator restarted the isolated tenant PBX')
        flash('PBX restarted.')
    except Exception as exc:
        flash(f'PBX restart failed: {str(exc)[:300]}')
    return redirect(url_for('dashboard'))

@app.post('/tenant/<slug>/toggle')
def toggle(slug):
    if not session.get('user'):return redirect(url_for('login'))
    if not csrf_valid('csrf'):abort(400)
    with db() as c,c.cursor() as q:q.execute('select active from tenants where slug=%s',(slug,));r=q.fetchone()
    if not r:abort(404)
    active=not r['active']
    with db() as c,c.cursor() as q:q.execute('update tenants set active=%s where slug=%s',(active,slug))
    action='start' if active else 'stop'
    for unit in (f'dotbd-asterisk@{slug}.service',f'dotbd-ai@{slug}.service'):
        if active: systemd('enable',unit)
        result=systemd(action,unit)
        if not active: systemd('disable',unit)
        if result.returncode: flash(f'Could not {action} {unit}: {(result.stderr or result.stdout)[:300]}')
    audit(slug,'activated' if active else 'suspended');flash(f'Tenant {"activated" if active else "suspended"}.');return redirect(url_for('dashboard'))

@app.post('/tenant/<slug>/setup')
def tenant_setup(slug):
    if not session.get('user'):return redirect(url_for('login'))
    if not csrf_valid('csrf'):abort(400)
    with db() as c,c.cursor() as q:q.execute('select * from tenants where slug=%s',(slug,));t=q.fetchone()
    if not t:abort(404)
    ports=tenant_ports(t['slot']);secret=unseal(t['ami_password_enc']);audit(slug,'setup-viewed','AMI password shown to signed-in admin')
    scheme='ws' if LOCAL_MODE else 'wss'
    wsport=ports['http'] if LOCAL_MODE else ports['wss']
    body=render_template_string('''<h1>Odoo PBX settings · {{t.name}}</h1><section class="card"><p>Copy these values into this company's managed PBX provider in Odoo.</p><table><tr><th>WebSocket URL</th><td><code>{{scheme}}://{{host}}:{{wsport}}/ws</code></td></tr><tr><th>SIP domain</th><td>{{host}}</td></tr><tr><th>AMI host and port</th><td>{{host}} : {{ports.ami}}</td></tr><tr><th>AMI user and password</th><td><code>odoo</code> / <code>{{secret}}</code></td></tr><tr><th>Allowed Asterisk source IP</th><td>{{ip}}</td></tr><tr><th>SIP / RTP</th><td>UDP {{ports.sip}} / {{ports.rtp_start}}–{{ports.rtp_end}}</td></tr><tr><th>Odoo IP permitted for AMI</th><td>{{t.odoo_ip}}</td></tr></table><p class="muted">The password is encrypted at rest. Restrict the AMI firewall port to the Odoo server IP.</p><a href="{{url_for('dashboard')}}">Back to dashboard</a></section>''',t=t,host=PBX_HOST,ports=ports,scheme=scheme,wsport=wsport,secret=secret,ip=PUBLIC_IP)
    response=app.make_response(html(body));response.headers['Cache-Control']='no-store';return response

@app.get('/tenant/<slug>')
@signed
def tenant_detail(slug):
    with db() as c,c.cursor() as q:q.execute('select * from tenants where slug=%s',(slug,));tenant=q.fetchone()
    if not tenant:abort(404)
    files=tenant_files(slug); breakdown=tenant_storage_breakdown(slug); total=sum(breakdown.values())
    ports=tenant_ports(tenant['slot']); endpoints=sip_endpoint_rows(slug)
    local_ws=LOCAL_MODE and PBX_HOST.lower() in ('localhost','127.0.0.1','::1')
    ws_url=f'ws://127.0.0.1:{ports["http"]}/ws' if local_ws else f'wss://{PBX_HOST}:{ports["wss"]}/ws'
    body=render_template_string('''<div class="page-heading"><div><div class="eyebrow">TENANT DETAILS</div><h1>{{t.name}}</h1><p class="muted">{{t.slug}} · {{'Active' if t.active else 'Inactive'}} · Odoo is the source of configuration.</p></div><a href="{{url_for('dashboard')}}">← Overview</a></div>
    <div class="grid"><section class="card"><span class="stat-label">Company cache and spool</span><div class="stat-value">{{size(total)}}</div><span class="muted">{{files|length}} files indexed</span></section><section class="card"><span class="stat-label">PBX service</span><div class="stat-value">{{'Running' if active else 'Stopped'}}</div><span class="muted">Sync {{t.sync_status}} · {{t.synced_at or 'Never'}}</span></section><section class="card"><span class="stat-label">SIP endpoints</span><div class="stat-value">{{endpoints|length}}</div><span class="muted">Passwords remain masked</span></section><section class="card"><span class="stat-label">Refresh</span><div class="stat-value">Every {{t.sync_minutes}} min</div><span class="muted">Set in Odoo provider</span></section></div>
    <section class="card"><h2>Live company trends</h2><p class="muted">Host samples update every 10 seconds; tenant storage is rescanned once per minute to limit disk I/O.</p><div class="chart-grid"><div class="chart-card"><h3>Company data storage</h3><canvas class="live-chart" data-metric="tenant_bytes" data-slug="{{t.slug}}" aria-label="Tenant storage chart"></canvas></div><div class="chart-card"><h3>Active calls</h3><canvas class="live-chart" data-metric="active_calls" data-slug="{{t.slug}}" aria-label="Active calls chart"></canvas></div><div class="chart-card"><h3>Host memory</h3><canvas class="live-chart" data-metric="ram_pct" aria-label="Host memory chart"></canvas></div><div class="chart-card"><h3>Host disk</h3><canvas class="live-chart" data-metric="disk_pct" aria-label="Host disk chart"></canvas></div></div></section>
    <section class="card"><h2>PBX settings</h2><table><tbody><tr><th>PBX / SIP domain</th><td>{{host}}</td></tr><tr><th>WebSocket URL</th><td><code>{{ws}}</code></td></tr><tr><th>SIP / AMI ports</th><td>UDP {{ports.sip}} · TCP {{ports.ami}}</td></tr><tr><th>HTTP / WSS / RTP</th><td>{{ports.http}} / {{ports.wss}} / UDP {{ports.rtp_start}}–{{ports.rtp_end}}</td></tr><tr><th>AI socket</th><td>TCP {{ports.ai}}</td></tr><tr><th>Odoo AMI allowlist</th><td>{{t.odoo_ip}}</td></tr><tr><th>Sync status/error</th><td>{{t.sync_status}} · {{t.sync_error or '—'}}</td></tr><tr><th>Business/AI settings</th><td>Sales, CRM, policies and AI provider keys remain in Odoo; middleware only caches generated PBX routes/config and audio, and does not copy credentials.</td></tr></tbody></table></section>
    <section class="card"><h2>Synced SIP endpoints and users</h2><p class="muted">Edit SIP credentials in Odoo and use Sync now. Passwords are never shown in this table.</p><div class="table-wrap"><table><thead><tr><th>Endpoint</th><th>SIP user</th><th>Caller ID</th><th>Context</th><th>Transport</th><th>AOR</th><th>Codecs</th><th>DTMF</th><th>WebRTC</th><th>Auth</th></tr></thead><tbody>{% for e in endpoints %}<tr><td>{{e.name}}</td><td>{{e.sip_user}}</td><td>{{e.callerid}}</td><td>{{e.context}}</td><td>{{e.transport}}</td><td>{{e.aor}}</td><td>{{e.codecs}}</td><td>{{e.dtmf}}</td><td>{{e.webrtc}}</td><td>{{e.auth}}</td></tr>{% else %}<tr><td colspan="10">No generated PJSIP endpoints yet.</td></tr>{% endfor %}</tbody></table></div></section>
    <section class="card"><h2>Files and cache</h2><p class="muted">Configuration contents and secrets are protected. Audio files can be downloaded. Odoo-managed prompts return on next sync.</p><div class="table-wrap"><table><thead><tr><th>Area</th><th>File</th><th>Size</th><th>Modified</th><th>Audio</th></tr></thead><tbody>{% for f in files %}<tr><td>{{f.area}}</td><td>{{f.name}}</td><td>{{size(f.size)}}</td><td>{{f.modified}}</td><td>{% if f.audio %}<a href="{{url_for('tenant_audio',slug=t.slug,relative=f.name)}}">Download</a>{% else %}<span class="muted">Protected</span>{% endif %}</td></tr>{% else %}<tr><td colspan="5">No files present.</td></tr>{% endfor %}</tbody></table></div><p class="muted">Up to 1,000 files shown. <code>{{confroot}}</code> · <code>{{dataroot}}</code></p></section>
    <section class="card danger-card"><h2>Clean tenant storage</h2><p>Choose dates and file types. PBX configuration, database, logs and secrets are protected. Spool recordings here are temporary copies; Odoo remains the canonical recording store.</p><form method="post" action="{{url_for('tenant_cleanup',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><div class="form-grid"><div><label>Modified from</label><input type="date" name="date_from" required></div><div><label>Modified through</label><input type="date" name="date_to" required></div></div><label class="check-row"><input type="checkbox" name="clear_cache"> Cached greetings and hold music</label><label class="check-row"><input type="checkbox" name="clear_recordings"> Temporary PBX recording copies</label><label>Type <code>{{t.slug}}</code> to confirm deletion</label><input name="confirm_slug" required autocomplete="off"><button class="danger-button">Delete selected files</button></form></section><script src="{{url_for('static',filename='middleware-dashboard.js',v='1.3.11')}}" defer></script>''',t=tenant,files=files,total=total,size=fmt_size,ports=ports,endpoints=endpoints,host=PBX_HOST,ws=ws_url,active=is_active(f'dotbd-asterisk@{slug}.service'),csrf=session['csrf'],confroot=str(CONF/slug),dataroot=str(DATA/slug))
    body=body.replace('Company cache and spool','Company data storage')
    breakdown_html=render_template_string('''<section class="card"><h2>Storage by category</h2><div class="storage-grid">{% for name,bytes in buckets.items() %}<div><span>{{name}}</span><b>{{size(bytes)}}</b></div>{% endfor %}</div></section>''',buckets=breakdown,size=fmt_size)
    body=body.replace('<section class="card"><h2>PBX settings</h2>',breakdown_html+'<section class="card"><h2>PBX settings</h2>',1)
    response=app.make_response(html(body));response.headers['Cache-Control']='no-store';return response

@app.get('/tenant/<slug>/audio/<path:relative>')
@signed
def tenant_audio(slug,relative):
    with db() as c,c.cursor() as q:q.execute('select 1 from tenants where slug=%s',(slug,));exists=q.fetchone()
    if not exists:abort(404)
    path=safe_tenant_file(slug,relative)
    from flask import send_file
    response=send_file(path,as_attachment=True,download_name=path.name,conditional=True);response.headers['Cache-Control']='no-store';return response

@app.post('/tenant/<slug>/cleanup')
@signed
def tenant_cleanup(slug):
    # ASVS 8.2 / 16.3: require tenant-bound authorization, CSRF, typed
    # confirmation, and audit every destructive operation.
    check_csrf()
    with db() as c,c.cursor() as q:q.execute('select 1 from tenants where slug=%s',(slug,));exists=q.fetchone()
    if not exists:abort(404)
    if request.form.get('confirm_slug')!=slug:flash('Confirmation did not match; nothing deleted.');return redirect(url_for('tenant_detail',slug=slug))
    if not (request.form.get('clear_cache')=='on' or request.form.get('clear_recordings')=='on'):
        flash('Select a file category; nothing deleted.');return redirect(url_for('tenant_detail',slug=slug))
    try:
        start=time.strptime(request.form['date_from'],'%Y-%m-%d');end=time.strptime(request.form['date_to'],'%Y-%m-%d')
        if start>end:raise ValueError()
        lo=time.mktime(start);hi=time.mktime(end)+86399
    except (KeyError,ValueError,OverflowError):flash('Invalid date range; nothing deleted.');return redirect(url_for('tenant_detail',slug=slug))
    targets=[]
    if request.form.get('clear_cache')=='on':targets += [DATA/slug/'sounds'/'dotbd_voip',DATA/slug/'moh']
    if request.form.get('clear_recordings')=='on':targets.append(DATA/slug/'spool'/'monitor')
    root=(DATA/slug).resolve();count=freed=0
    with open(DATA/slug/'.sync.lock','w') as sync_lock:
        fcntl.flock(sync_lock,fcntl.LOCK_EX)
        for folder in targets:
            for path in folder.glob('*') if folder.exists() else ():
                try:
                    resolved=path.resolve(strict=True);stat=path.stat()
                    if path.is_symlink() or not resolved.is_relative_to(root) or not resolved.is_file():continue
                    if path.suffix.lower() not in ('.wav','.wav49','.gsm') or not lo<=stat.st_mtime<=hi:continue
                    path.unlink();count+=1;freed+=stat.st_size
                except OSError:continue
    dates=f'{request.form["date_from"]} through {request.form["date_to"]}'
    audit(slug,'storage-cleanup',f'Deleted {count} selected audio files ({fmt_size(freed)}), {dates}')
    flash(f'Deleted {count} selected file(s), freeing {fmt_size(freed)}. Odoo remains the canonical recording store.')
    return redirect(url_for('tenant_detail',slug=slug))

@app.get('/api/metrics')
@signed
def api_metrics():
    slug=request.args.get('tenant','').strip()
    if slug:
        with db() as c,c.cursor() as q:q.execute('select 1 from tenants where slug=%s',(slug,));exists=q.fetchone()
        if not exists:abort(404)
    take_chart_sample('')
    if slug:take_chart_sample(slug)
    with db() as c,c.cursor() as q:
        q.execute("select sampled_at,load_1m,ram_pct,disk_pct,network_rx_bytes,network_tx_bytes from metric_samples where tenant_slug='' and sampled_at>now()-interval '24 hours' order by sampled_at desc limit 60");host=list(reversed(q.fetchall()))
        company=[]
        if slug:
            q.execute("select sampled_at,tenant_bytes,active_calls from metric_samples where tenant_slug=%s and sampled_at>now()-interval '24 hours' order by sampled_at desc limit 60",(slug,));company=list(reversed(q.fetchall()))
    return jsonify({'host':[{'time':r['sampled_at'].isoformat(),'load_1m':r['load_1m'],'ram_pct':r['ram_pct'],'disk_pct':r['disk_pct'],
                             'network_rx_bytes':r['network_rx_bytes'],'network_tx_bytes':r['network_tx_bytes']} for r in host],
                    'tenant':[{'time':r['sampled_at'].isoformat(),'tenant_bytes':r['tenant_bytes'],'active_calls':r['active_calls']} for r in company]})

@app.errorhandler(413)
def too_large(_):return 'Request too large',413

if __name__=='__main__':
    init_db();app.run(host='127.0.0.1',port=8787)

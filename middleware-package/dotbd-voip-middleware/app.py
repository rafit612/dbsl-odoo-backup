#!/usr/bin/python3
"""Self-hosted, tenant-isolated configuration/audio cache for dotbd_voip."""
import base64, csv, fcntl, hashlib, hmac, ipaddress, os, re, secrets, shutil, signal, smtplib, socket, ssl, subprocess, sys, threading, time, urllib.parse, urllib.request
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from flask import Flask, abort, flash, get_flashed_messages, jsonify, redirect, render_template_string, request, session, url_for
import psycopg2
from psycopg2.extras import RealDictCursor

CONF = Path(os.getenv('MIDDLEWARE_CONF_DIR','/etc/dotbd-voip-middleware/tenants'))
DATA = Path(os.getenv('MIDDLEWARE_DATA_DIR','/var/lib/dotbd-voip-middleware/tenants'))
KEY = Path(os.getenv('MIDDLEWARE_KEY_FILE','/etc/dotbd-voip-middleware/secret.key'))
DB = dict(dbname=os.getenv('DB_NAME','dotbd_voip_middleware'), user=os.getenv('DB_USER','dotbd-middleware'),
          host=os.getenv('DB_HOST','/var/run/postgresql'), port=int(os.getenv('DB_PORT','5432')))
PBX_HOST = os.getenv('PBX_HOST','pbx.example.com')
PBX_SIGNAL_HOST = os.getenv('PBX_SIGNAL_HOST',PBX_HOST)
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
         'ai':int(os.getenv('AI_SOCKET_PORT_BASE','9100'))}
app = Flask(__name__, static_folder='static')
app.secret_key = os.environ['MIDDLEWARE_SESSION_KEY']
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=not LOCAL_MODE,
                  MAX_CONTENT_LENGTH=2*1024*1024)

SHELL = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>Dot BD VoIP Middleware</title><link rel="stylesheet" href="{{url_for('static',filename='middleware.css')}}"></head>
<body><header class="topbar"><a class="brand" href="{{url_for('dashboard') if user else url_for('login')}}"><span class="brand-mark">DB</span><span>Dot BD <b>VoIP</b><small>Middleware operations</small></span></a>{% if user %}<nav class="topnav"><a href="{{url_for('dashboard')}}">Overview</a><a href="{{url_for('audit_page')}}">Audit log</a><a href="{{url_for('mail_settings')}}">Email &amp; security</a></nav><div class="account"><span>{{user}}</span><a class="signout" href="{{url_for('logout')}}">Sign out</a></div>{% endif %}</header><main>{% for m in messages %}<div class="flash" role="status">{{m}}</div>{% endfor %}{{body|safe}}</main><footer>Dot BD Solutions · Middleware control plane</footer></body></html>'''
DASH = '''<div class="page-heading"><div><div class="eyebrow">OPERATIONS</div><h1>VoIP Middleware</h1><p class="muted">A private PBX bridge for each connected Odoo company.</p></div></div><div class="grid"><section class="card"><b>PBX host</b><p>{{host}}</p><span class="muted">Allow this server IP in Odoo: {{ip}}</span></section><section class="card"><b>Configuration sync</b><p>Per company</p><span class="muted">Set each interval in the Odoo PBX provider.</span></section><section class="card"><b>Connected companies</b><p class="stat-value">{{tenants|length}}</p></section></div>
<section class="card"><h2>Connect Odoo automatically</h2><p>Create a short-lived, single-use pairing token here, then paste the middleware URL and token into the Odoo PBX provider and press <b>Connect Middleware</b>. Odoo will send its protected Configuration Link and receive its PBX connection values automatically. Set the refresh interval in the provider’s Middleware Pairing tab in Odoo.</p><form method="post" action="{{url_for('create_pairing')}}"><input type="hidden" name="csrf" value="{{csrf}}"><div class="grid"><div><label>Company label</label><input name="label" maxlength="120" required></div><div><label>Token expires in</label><select name="ttl"><option value="3600">1 hour</option><option value="86400" selected>24 hours</option><option value="604800">7 days</option></select></div></div><button>Create one-time pairing token</button></form>{% if pairing %}<div class="flash"><b>Copy this token now. It is shown only once.</b><p>{{pairing.label}} · expires {{pairing.expires}}</p><input readonly value="{{pairing.token}}"><p class="muted">Middleware URL: {{middleware_url}}</p></div>{% endif %}</section>
<section class="card"><h2>Add a company manually</h2><form method="post" action="{{url_for('add_tenant')}}"><input type="hidden" name="csrf" value="{{csrf}}"><div class="grid"><div><label>Company name</label><input name="name" maxlength="120" required></div><div><label>Odoo server IP/CIDR (AMI access allow-list)</label><input name="odoo_ip" placeholder="203.0.113.10" required></div></div><label>Odoo managed PBX Configuration Link (ending in /pjsip)</label><input name="config_url" type="url" placeholder="https://odoo.example.com/dotbd_voip/asterisk/TOKEN/pjsip?db=DATABASE" required><p class="muted">The link contains a secret. Middleware encrypts it at rest. Allow {{ip}} in the Odoo provider's Asterisk source IP list.</p><button>Add tenant and isolated PBX</button></form></section>
<section class="card"><h2>Companies</h2><div class="table-wrap"><table><thead><tr><th>Tenant</th><th>Status</th><th>Sync</th><th>Refresh</th><th>Last error</th><th>Ports</th><th>Actions</th></tr></thead><tbody>{% for t in tenants %}{% set p=ports(t.slot) %}<tr><td><b>{{t.name}}</b><div class="muted">{{t.slug}}</div><a href="{{url_for('tenant_detail',slug=t.slug)}}">Storage, SIP &amp; files →</a></td><td><span class="pill {{'off' if not t.active else ''}}">{{'Active' if t.active else 'Inactive'}}</span></td><td>{{t.sync_status}}<div class="muted">{{t.synced_at or 'Not synced'}}</div></td><td>{{t.sync_minutes}} min</td><td>{{t.sync_error or '—'}}</td><td><code>WSS/HTTP {{p.wss if not local else p.http}} · SIP {{p.sip}} · AMI {{p.ami}}</code><br><span class="muted">RTP {{p.rtp_start}}–{{p.rtp_end}}</span></td><td><form class="inline" method="post" action="{{url_for('sync_tenant_route',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button>Sync now</button></form><form class="inline" method="post" action="{{url_for('restart_tenant',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">Restart PBX</button></form><form class="inline" method="post" action="{{url_for('toggle',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">{{'Suspend' if t.active else 'Activate'}}</button></form></td></tr>{% else %}<tr><td colspan="7">No tenants yet.</td></tr>{% endfor %}</tbody></table></div></section>
<section class="card"><h2>Odoo provider connection</h2><p>Use the HTTPS pairing URL on <code>{{host}}</code>. Each company receives WSS, SIP and AMI settings on the direct signaling hostname <code>{{signal_host}}</code>. Keep that hostname DNS-only if the portal hostname is proxied through Cloudflare; Cloudflare does not proxy these assigned WSS, SIP/UDP, AMI or RTP ports.</p></section>'''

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
        q.execute('''CREATE TABLE IF NOT EXISTS audit_log(id bigserial primary key,tenant_slug text not null default '',
          action text not null,detail text not null default '',created_at timestamptz not null default now())''')
        q.execute('''CREATE TABLE IF NOT EXISTS metric_samples(
          id bigserial primary key,tenant_slug text not null default '',sampled_at timestamptz not null default now(),
          load_1m real not null default 0,ram_pct real not null default 0,disk_pct real not null default 0,
          tenant_bytes bigint not null default 0,active_calls integer not null default 0)''')
        q.execute('CREATE INDEX IF NOT EXISTS metric_samples_tenant_time_idx ON metric_samples(tenant_slug,sampled_at DESC)')
        q.execute('CREATE INDEX IF NOT EXISTS metric_samples_time_idx ON metric_samples(sampled_at)')
        q.execute('''CREATE TABLE IF NOT EXISTS pairing_tokens(token_hash text primary key,label text not null,
          expires_at timestamptz not null,used_at timestamptz,used_tenant_slug text,token_enc text,
          created_at timestamptz not null default now())''')
        q.execute('ALTER TABLE pairing_tokens ADD COLUMN IF NOT EXISTS token_enc text')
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
    return hashlib.sha256(f'{username.strip().lower()}|{request.remote_addr or ""}'.encode()).hexdigest()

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

def check_csrf():
    if not hmac.compare_digest(str(request.form.get('csrf','')),str(session.get('csrf',''))): abort(400)

def html(body,user=None): return render_template_string(SHELL,body=body,user=user or session.get('user',''),messages=get_flashed_messages())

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
    return response

def request_source_ip():
    value=request.headers.get('X-Real-IP') or request.remote_addr or ''
    return str(ipaddress.ip_address(value.strip()))

def tenant_ports(slot):
    rtp_start=PORTS['rtp']+slot*1000
    return {'sip':PORTS['sip']+slot,'ami':PORTS['ami']+slot,'http':PORTS['http']+slot,
            'wss':PORTS['wss']+slot,'ws_bind':PORTS['ws_bind']+slot,
            'rtp_start':rtp_start,'rtp_end':rtp_start+999,'ai':PORTS['ai']+slot}

def tenant_connection(t,ami_password=None):
    ports=tenant_ports(t['slot']);secret=ami_password or unseal(t['ami_password_enc'])
    try: public_ip=str(ipaddress.ip_address(PUBLIC_IP))
    except ValueError: public_ip='127.0.0.1' if PBX_HOST.lower() in ('localhost','127.0.0.1','::1') else PUBLIC_IP
    if LOCAL_MODE and PBX_HOST.lower() in ('localhost','127.0.0.1','::1'):
        websocket_url=f'ws://127.0.0.1:{ports["http"]}/ws'; public_ip='127.0.0.1,::1'
    else:
        websocket_url=f'wss://{PBX_SIGNAL_HOST}:{ports["wss"]}/ws'
    return {'slug':t['slug'],'websocket_url':websocket_url,'sip_domain':PBX_SIGNAL_HOST,
            'ami_host':PBX_SIGNAL_HOST,'ami_port':ports['ami'],'ami_username':'odoo','ami_password':secret,
            'config_allowed_ips':public_ip}

def _first_sync(slug):
    try: sync(slug)
    except Exception as exc: record_sync_error(slug,exc)

def audit(slug,action,detail=''):
    with db() as c,c.cursor() as q: q.execute('insert into audit_log(tenant_slug,action,detail) values(%s,%s,%s)',(slug,action,detail[:800]))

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

def systemd(action,unit):
    if not re.fullmatch(r'dotbd-(asterisk|ai)@[a-z0-9-]+\.service',unit): raise ValueError('Bad unit name')
    if action not in ('start','stop','restart','enable','disable','reload'): raise ValueError('Bad service action')
    if LOCAL_MODE:
        kind,slug=unit.removeprefix('dotbd-').split('@',1)
        return local_service(action,kind,slug.removesuffix('.service'))
    return subprocess.run(['/usr/bin/sudo','-n','/usr/bin/systemctl',action,unit],capture_output=True,text=True,timeout=20)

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

def local_service(action,kind,slug):
    done=lambda code=0,out='',err='':subprocess.CompletedProcess([],code,out,err)
    if action in ('enable','disable'): return done()
    pid=_local_pid(slug,kind);pidfile=DATA/slug/'run'/f'local-{kind}.pid'
    if action=='reload' and kind=='asterisk' and pid:
        return subprocess.run([ASTERISK_BIN,'-C',str(CONF/slug/'asterisk.conf'),'-rx','core reload'],capture_output=True,text=True,timeout=20)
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

def create_instance(t,link,ami_password=None):
    conf,data=dirs(t['slug']); n=t['slot']; ports=tenant_ports(n); ai_port=ports['ai']
    ami_password=ami_password or unseal(t['ami_password_enc'])
    net=ipaddress.ip_network(t['odoo_ip'],strict=False)
    documentation=data/'documentation'
    if not documentation.exists() and Path(ASTERISK_DOC_DIR,'core-en_US.xml').is_file():
        documentation.symlink_to(ASTERISK_DOC_DIR,target_is_directory=True)
    (conf/'odoo-link.conf').write_text(link+'\n'); os.chmod(conf/'odoo-link.conf',0o640)
    (conf/'tenant.env').write_text(f'AI_PORT={ai_port}\n')
    run_user=os.getenv('ASTERISK_RUNUSER','' if LOCAL_MODE else 'asterisk')
    run_group=os.getenv('ASTERISK_RUNGROUP','' if LOCAL_MODE else 'dotbd-voip')
    (conf/'asterisk.conf').write_text(f'''[directories]\nastetcdir => {conf}\nastmoddir => {ASTERISK_MODULE_DIR}\nastvarlibdir => {data}\nastdbdir => {data}/db\nastkeydir => {data}/keys\nastdatadir => {data}\nastagidir => {data}/agi-bin\nastspooldir => {data}/spool\nastrundir => {data}/run\nastlogdir => {data}/log\nastsbindir => {ASTERISK_BIN.rsplit('/',1)[0]}\n[options]\nrunuser={run_user}\nrungroup={run_group}\nexecincludes=yes\nverbose=2\n''')
    (conf/'pjsip.conf').write_text(f'''[global]\ntype=global\nkeep_alive_interval=25\n[transport-ws]\ntype=transport\nprotocol=ws\nbind=127.0.0.1:{ports['ws_bind']}\n[transport-udp]\ntype=transport\nprotocol=udp\nbind=0.0.0.0:{ports['sip']}\n#include "{conf}/pjsip.generated.conf"\n''')
    (conf/'extensions.conf').write_text(f'#include "{conf}/extensions.generated.conf"\n')
    if LOCAL_MODE:
        http_conf=f'[general]\nenabled=yes\nbindaddr=127.0.0.1\nbindport={ports["http"]}\ntlsenable=no\n'
    else:
        http_conf=f'[general]\nenabled=yes\nbindaddr=127.0.0.1\nbindport={ports["http"]}\ntlsenable=yes\ntlsbindaddr=0.0.0.0:{ports["wss"]}\ntlscertfile=/etc/letsencrypt/live/{PBX_HOST}/fullchain.pem\ntlsprivatekey=/etc/letsencrypt/live/{PBX_HOST}/privkey.pem\n'
    (conf/'http.conf').write_text(http_conf)
    start=ports['rtp_start']
    (conf/'rtp.conf').write_text(f'[general]\nrtpstart={start}\nrtpend={start+999}\n')
    (conf/'manager.conf').write_text(f'''[general]\nenabled=yes\nport={ports['ami']}\nbindaddr=0.0.0.0\n[odoo]\nsecret={ami_password}\nread=system,call,log,verbose,command,agent,user,config\nwrite=system,call,command,agent,user\npermit={net.network_address}/{net.netmask}\n''')
    (conf/'modules.conf').write_text('[modules]\nautoload=yes\nnoload => chan_sip.so\nnoload => chan_alsa.so\nnoload => chan_console.so\nnoload => chan_oss.so\nnoload => cdr_custom.so\nnoload => cel_custom.so\n')
    (conf/'logger.conf').write_text('[general]\n[logfiles]\nmessages => notice,warning,error,verbose\nconsole => notice,warning,error\n')
    (conf/'cdr.conf').write_text('[general]\nenable=yes\nunanswered=yes\ncongestion=yes\n')
    (conf/'cdr_csv.conf').write_text('[general]\nusegmtime=yes\nloguniqueid=yes\nloguserfield=yes\naccountlogs=yes\n')
    (conf/'musiconhold.conf').write_text(f'[default]\nmode=files\ndirectory={data}/moh\nrandom=yes\n')
    (conf/'queues.conf').write_text('[general]\n[dotbd-support]\nstrategy=rrmemory\n')
    (conf/'ports.txt').write_text(f'WSS={ports["wss"]}\nHTTP={ports["http"]}\nSIP_UDP={ports["sip"]}\nAMI={ports["ami"]}\nRTP={start}-{ports["rtp_end"]}\nAI_AUDIOSOCKET={ai_port}\n')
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
    pjsip=fetch(link,allowed_host=odoo_host).decode(); extensions=fetch(ext_url,allowed_host=odoo_host).decode(); conf,data=dirs(slug)
    sync_match=re.search(r'(?m)^; DOTBD-SYNC-MINUTES\|(\d+)\s*$',pjsip)
    sync_minutes=int(sync_match.group(1)) if sync_match else t['sync_minutes']
    if not 1<=sync_minutes<=1440:raise ValueError('Odoo supplied an invalid middleware sync interval.')
    ports=create_instance(t,link); extensions=extensions.replace('127.0.0.1:9092',f'127.0.0.1:{ports["ai"]}')
    extensions=extensions.replace('/var/spool/asterisk/monitor',str(data/'spool'/'monitor'))
    extensions=re.sub(r'(?m)^; DOTBD-AI-AGENT\|\d+\s*$',f'; DOTBD-AI-AGENT|{ports["ai"]}',extensions)
    sound=data/'sounds'/'dotbd_voip'; moh=data/'moh'; expected=set(); hold_expected=False
    markers=[]
    markers.extend(('AUDIO',mid,slot,url) for mid,slot,url in re.findall(r'(?m)^; DOTBD-AUDIO\|([^|]+)\|([^|]+)\|(.+)$',extensions))
    markers.extend(('OUTBOUND',mid,'outbound',url) for mid,url in re.findall(r'(?m)^; DOTBD-OUTBOUND\|([^|]+)\|(.+)$',extensions))
    for typ,mid,slot,audio_url in markers:
        if not mid.isdigit(): continue
        audio_host=(urllib.parse.urlparse(audio_url).hostname or '').lower().rstrip('.')
        if audio_host!=odoo_host: raise ValueError('Audio URL host differs from the configured Odoo host.')
        is_hold=typ=='AUDIO' and slot=='hold'; hold_expected |= is_hold
        fname='odoo-hold.wav' if is_hold else (f'prompt_{mid}.wav' if typ=='AUDIO' else f'outbound_{mid}.wav')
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
            elif wav.name.startswith(('prompt_','outbound_')) and str(wav) not in expected: wav.unlink(missing_ok=True)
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
    return {'load':' / '.join(load),'cpu_count':os.cpu_count() or 1,'ram_used':used,'ram_total':mem.get('MemTotal',0),
            'ram_used_pct':round(100*used/mem['MemTotal']) if mem.get('MemTotal') else 0,
            'disk_used':disk.used,'disk_total':disk.total,'disk_used_pct':round(100*disk.used/disk.total) if disk.total else 0}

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
    now=time.time(); last=latest_chart_sample(slug)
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
        q.execute('''INSERT INTO metric_samples(tenant_slug,load_1m,ram_pct,disk_pct,tenant_bytes,active_calls)
                     VALUES(%s,%s,%s,%s,%s,%s)''',(slug,load,host['ram_used_pct'],host['disk_used_pct'],used,active))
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
                    q.execute('update tenants set sync_minutes=%s,name=%s where slug=%s',(sync_minutes,name,existing['slug']))
                    q.execute('select * from tenants where slug=%s',(existing['slug'],));existing=q.fetchone()
                    create_instance(existing,link)
                    for action in ('enable','start'):
                        systemd(action,f"dotbd-asterisk@{existing['slug']}.service")
                    result=tenant_connection(existing)
                    return jsonify(**result,already_connected=True)
                return jsonify(error='Pairing token is already used'),409
            if pairing['label'].strip().lower()!=name.strip().lower():
                raise ValueError('Company name does not match the label on this pairing token.')
            q.execute('select coalesce(max(slot),-1)+1 slot from tenants'); slot=q.fetchone()['slot']
            if slot>=50: raise ValueError('Middleware tenant limit reached (50).')
            slug=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:30]+'-'+secrets.token_hex(3)
            ami=secrets.token_urlsafe(32)
            q.execute('''insert into tenants(slug,name,config_url_enc,odoo_ip,slot,ami_password_enc,sync_minutes)
                         values(%s,%s,%s,%s,%s,%s,%s) returning *''',(slug,name,seal(link),source_ip,slot,seal(ami),sync_minutes))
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
    if not hmac.compare_digest(request.form.get('csrf',''),session.get('csrf','')):abort(400)
    label=request.form.get('label','').strip()[:120]
    try: ttl=min(max(int(request.form.get('ttl','86400')),3600),604800)
    except ValueError: ttl=86400
    if not label: flash('Enter the company label.');return redirect(url_for('dashboard'))
    token=secrets.token_urlsafe(32)
    token_hash=hashlib.sha256(token.encode()).hexdigest()
    with db() as c,c.cursor() as q:
        q.execute("insert into pairing_tokens(token_hash,label,expires_at,token_enc) values(%s,%s,now()+(%s * interval '1 second'),%s)",
                  (token_hash,label,ttl,seal(token)))
    session['new_pairing_hash']=token_hash
    audit('', 'pairing-token-created', label)
    return redirect(url_for('dashboard'))

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        username=request.form.get('username','').strip()
        if not hmac.compare_digest(request.form.get('csrf',''),session.get('login_csrf','')):abort(400)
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
        check_csrf()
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
        if not hmac.compare_digest(str(request.form.get('csrf','')),str(session.get('login_csrf',''))):abort(400)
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

@app.get('/audit')
@signed
def audit_page():
    with db() as c,c.cursor() as q:
        q.execute('''SELECT a.created_at,a.tenant_slug,a.action,a.detail,coalesce(t.name,a.tenant_slug,'Platform') company
                     FROM audit_log a LEFT JOIN tenants t ON t.slug=a.tenant_slug
                     ORDER BY a.id DESC LIMIT 250''')
        entries=q.fetchall()
    body=render_template_string('''<div class="page-heading"><div><div class="eyebrow">SECURITY &amp; OPERATIONS</div><h1>Audit log</h1><p class="muted">Latest 250 middleware administration, pairing, synchronization and service actions.</p></div></div><section class="card"><div class="table-wrap"><table><thead><tr><th>Time</th><th>Company</th><th>Action</th><th>Details</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{row.created_at.strftime('%Y-%m-%d %H:%M:%S %Z')}}</td><td>{{row.company or 'Platform'}}</td><td>{{row.action}}</td><td>{{row.detail or '—'}}</td></tr>{% else %}<tr><td colspan="4">No audit events have been recorded.</td></tr>{% endfor %}</tbody></table></div></section>''',rows=entries)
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
            q.execute('select label,expires_at,token_enc from pairing_tokens where token_hash=%s',(token_hash,)); row=q.fetchone()
            if row and row['token_enc']:
                pairing={'label':row['label'],'token':unseal(row['token_enc']),'expires':row['expires_at']}
                q.execute('update pairing_tokens set token_enc=null where token_hash=%s',(token_hash,))
    body=render_template_string(DASH,tenants=tenants,host=PBX_HOST,signal_host=PBX_SIGNAL_HOST,ip=PUBLIC_IP,interval=SYNC_MINUTES,csrf=session['csrf'],pairing=pairing,middleware_url=MIDDLEWARE_URL,ports=tenant_ports,local=LOCAL_MODE)
    usage={t['slug']:tenant_usage(t['slug']) for t in tenants}
    host=host_usage()
    body += render_template_string('''<section class="card"><h2>Host health</h2><div class="stats"><div class="stat"><div class="stat-label">CPU cores</div><div class="stat-value">{{host.cpu_count}}</div><span class="muted">Load {{host.load}}</span></div><div class="stat"><div class="stat-label">Memory</div><div class="stat-value">{{host.ram_used_pct}}%</div><span class="muted">{{size(host.ram_used)}} / {{size(host.ram_total)}}</span></div><div class="stat"><div class="stat-label">Data disk</div><div class="stat-value">{{host.disk_used_pct}}%</div><span class="muted">{{size(host.disk_used)}} / {{size(host.disk_total)}}</span></div></div></section><section class="card"><h2>Per-company usage</h2><div class="table-wrap"><table><thead><tr><th>Company</th><th>Data / cache</th><th>CDR rows</th><th>Active calls</th><th>PBX &amp; AI memory</th><th>CPU time</th><th>Network in / out</th></tr></thead><tbody>{% for t in tenants %}{% set u=usage[t.slug] %}<tr><td>{{t.name}}<div class="muted">{{t.slug}}</div></td><td>{{size(u.bytes)}}</td><td>{{u.calls}}</td><td>{{u.active}}</td><td>{{size(u.rss)}}</td><td>{{'%.1f'|format(u.cpu_seconds)}} s</td><td>{% if u.network_rx is not none %}{{size(u.network_rx)}} / {{size(u.network_tx)}}{% else %}<span class="muted">Not available in local mode</span>{% endif %}</td></tr>{% else %}<tr><td colspan="7">No tenant usage yet.</td></tr>{% endfor %}</tbody></table></div><p class="muted">Network totals are collected per systemd tenant service when IP accounting is supported.</p></section>''',tenants=tenants,usage=usage,host=host,size=fmt_size)
    body += render_template_string('''<section class="card"><h2>Live usage</h2><p class="muted">Refreshes every 10 seconds while this page is open. History is retained for 24 hours.</p><div class="chart-grid"><div class="chart-card"><h3>Host memory</h3><canvas class="live-chart" data-metric="ram_pct" aria-label="Host memory use chart"></canvas></div><div class="chart-card"><h3>Host disk</h3><canvas class="live-chart" data-metric="disk_pct" aria-label="Host disk use chart"></canvas></div><div class="chart-card"><h3>Company data storage</h3><canvas class="live-chart" data-metric="tenant_bytes" data-slug="{{first_slug}}" aria-label="Company data storage chart"></canvas><select class="chart-tenant" aria-label="Company for cache chart">{% for t in tenants %}<option value="{{t.slug}}">{{t.name}}</option>{% endfor %}</select></div></div></section>''',first_slug=tenants[0]['slug'] if tenants else '')
    body += render_template_string('''<section class="card"><h2>Odoo setup values</h2>{% for t in tenants %}<p>{{t.name}} · <a href="{{url_for('tenant_detail',slug=t.slug)}}">Company storage, cached files, SIP users &amp; PBX settings</a> · <form class="inline" method="post" action="{{url_for('tenant_setup',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="secondary">View connection values</button></form></p>{% else %}<p>Add a tenant first.</p>{% endfor %}</section><script src="{{url_for('static',filename='middleware-dashboard.js')}}" defer></script>''',tenants=tenants,csrf=session['csrf'])
    response=app.make_response(html(body)); response.headers['Cache-Control']='no-store'
    return response

@app.post('/tenant/add')
def add_tenant():
    if not session.get('user'):return redirect(url_for('login'))
    if not hmac.compare_digest(request.form.get('csrf',''),session.get('csrf','')):abort(400)
    try:
        name=request.form.get('name','').strip()[:120]; link=request.form.get('config_url','').strip(); net=ipaddress.ip_network(request.form.get('odoo_ip',''),strict=False)
        parsed=urllib.parse.urlparse(link)
        if not name or net.version!=4 or parsed.scheme!='https' or not parsed.path.endswith('/pjsip'):raise ValueError('Enter a company name, Odoo IPv4 address, and HTTPS provider Configuration Link ending in /pjsip.')
        with db() as c,c.cursor() as q:
            q.execute('select coalesce(max(slot),-1)+1 slot from tenants');slot=q.fetchone()['slot']
            if slot>=50:raise ValueError('Tenant port allocation limit reached (50 isolated RTP ranges).')
            slug=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:30]+'-'+secrets.token_hex(3)
            ami=secrets.token_urlsafe(32)
            q.execute('''insert into tenants(slug,name,config_url_enc,odoo_ip,slot,ami_password_enc,sync_minutes)
                         values(%s,%s,%s,%s,%s,%s,%s) returning *''',(slug,name,seal(link),str(net),slot,seal(ami),SYNC_MINUTES));t=q.fetchone()
        create_instance(t,link,ami)
        res=systemd('enable',f'dotbd-asterisk@{slug}.service')
        if res.returncode:raise RuntimeError(res.stderr[:500])
        systemd('start',f'dotbd-asterisk@{slug}.service');audit(slug,'created','Isolated tenant Asterisk instance provisioned')
        flash('Tenant PBX provisioned. Sync it after confirming Odoo permits the server IP.')
    except Exception as e:flash(f'Tenant was not added: {str(e)[:500]}')
    return redirect(url_for('dashboard'))

@app.post('/tenant/<slug>/sync')
def sync_tenant_route(slug):
    if not session.get('user'):return redirect(url_for('login'))
    if not hmac.compare_digest(request.form.get('csrf',''),session.get('csrf','')):abort(400)
    try:
        p=sync(slug);flash(f'Sync complete. WSS {p["wss"]}, SIP {p["sip"]}, AMI {p["ami"]}.')
    except Exception as e:
        record_sync_error(slug,e);flash(f'Sync failed: {str(e)[:500]}')
    return redirect(url_for('dashboard'))

@app.post('/tenant/<slug>/restart')
def restart_tenant(slug):
    if not session.get('user'):return redirect(url_for('login'))
    if not hmac.compare_digest(request.form.get('csrf',''),session.get('csrf','')):abort(400)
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
    if not hmac.compare_digest(request.form.get('csrf',''),session.get('csrf','')):abort(400)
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
    if not hmac.compare_digest(request.form.get('csrf',''),session.get('csrf','')):abort(400)
    with db() as c,c.cursor() as q:q.execute('select * from tenants where slug=%s',(slug,));t=q.fetchone()
    if not t:abort(404)
    ports=tenant_ports(t['slot']);secret=unseal(t['ami_password_enc']);audit(slug,'setup-viewed','AMI password shown to signed-in admin')
    scheme='ws' if LOCAL_MODE else 'wss'
    wsport=ports['http'] if LOCAL_MODE else ports['wss']
    body=render_template_string('''<h1>Odoo PBX settings · {{t.name}}</h1><section class="card"><p>Copy these values into this company's managed PBX provider in Odoo.</p><table><tr><th>WebSocket URL</th><td><code>{{scheme}}://{{signal_host}}:{{wsport}}/ws</code></td></tr><tr><th>SIP domain</th><td>{{signal_host}}</td></tr><tr><th>AMI host and port</th><td>{{signal_host}} : {{ports.ami}}</td></tr><tr><th>AMI user and password</th><td><code>odoo</code> / <code>{{secret}}</code></td></tr><tr><th>Allowed Asterisk source IP</th><td>{{ip}}</td></tr><tr><th>SIP / RTP</th><td>UDP {{ports.sip}} / {{ports.rtp_start}}–{{ports.rtp_end}}</td></tr><tr><th>Odoo IP permitted for AMI</th><td>{{t.odoo_ip}}</td></tr></table><p class="muted">The signaling hostname must resolve directly to this server (DNS-only in Cloudflare). The password is encrypted at rest. Restrict the AMI firewall port to the Odoo server IP.</p><a href="{{url_for('dashboard')}}">Back to dashboard</a></section>''',t=t,host=PBX_HOST,signal_host=PBX_SIGNAL_HOST,ports=ports,scheme=scheme,wsport=wsport,secret=secret,ip=PUBLIC_IP)
    response=app.make_response(html(body));response.headers['Cache-Control']='no-store';return response

@app.get('/tenant/<slug>')
@signed
def tenant_detail(slug):
    with db() as c,c.cursor() as q:q.execute('select * from tenants where slug=%s',(slug,));tenant=q.fetchone()
    if not tenant:abort(404)
    files=tenant_files(slug); breakdown=tenant_storage_breakdown(slug); total=sum(breakdown.values())
    ports=tenant_ports(tenant['slot']); endpoints=sip_endpoint_rows(slug)
    local_ws=LOCAL_MODE and PBX_HOST.lower() in ('localhost','127.0.0.1','::1')
    ws_url=f'ws://127.0.0.1:{ports["http"]}/ws' if local_ws else f'wss://{PBX_SIGNAL_HOST}:{ports["wss"]}/ws'
    body=render_template_string('''<div class="page-heading"><div><div class="eyebrow">TENANT DETAILS</div><h1>{{t.name}}</h1><p class="muted">{{t.slug}} · {{'Active' if t.active else 'Inactive'}} · Odoo is the source of configuration.</p></div><a href="{{url_for('dashboard')}}">← Overview</a></div>
    <div class="grid"><section class="card"><span class="stat-label">Company cache and spool</span><div class="stat-value">{{size(total)}}</div><span class="muted">{{files|length}} files indexed</span></section><section class="card"><span class="stat-label">PBX service</span><div class="stat-value">{{'Running' if active else 'Stopped'}}</div><span class="muted">Sync {{t.sync_status}} · {{t.synced_at or 'Never'}}</span></section><section class="card"><span class="stat-label">SIP endpoints</span><div class="stat-value">{{endpoints|length}}</div><span class="muted">Passwords remain masked</span></section><section class="card"><span class="stat-label">Refresh</span><div class="stat-value">Every {{t.sync_minutes}} min</div><span class="muted">Set in Odoo provider</span></section></div>
    <section class="card"><h2>Live company trends</h2><p class="muted">Host samples update every 10 seconds; tenant storage is rescanned once per minute to limit disk I/O.</p><div class="chart-grid"><div class="chart-card"><h3>Company data storage</h3><canvas class="live-chart" data-metric="tenant_bytes" data-slug="{{t.slug}}" aria-label="Tenant storage chart"></canvas></div><div class="chart-card"><h3>Active calls</h3><canvas class="live-chart" data-metric="active_calls" data-slug="{{t.slug}}" aria-label="Active calls chart"></canvas></div><div class="chart-card"><h3>Host memory</h3><canvas class="live-chart" data-metric="ram_pct" aria-label="Host memory chart"></canvas></div><div class="chart-card"><h3>Host disk</h3><canvas class="live-chart" data-metric="disk_pct" aria-label="Host disk chart"></canvas></div></div></section>
    <section class="card"><h2>PBX settings</h2><table><tbody><tr><th>Portal domain</th><td>{{host}}</td></tr><tr><th>PBX / SIP signaling domain</th><td>{{signal_host}}</td></tr><tr><th>WebSocket URL</th><td><code>{{ws}}</code></td></tr><tr><th>SIP / AMI ports</th><td>UDP {{ports.sip}} · TCP {{ports.ami}}</td></tr><tr><th>HTTP / WSS / RTP</th><td>{{ports.http}} / {{ports.wss}} / UDP {{ports.rtp_start}}–{{ports.rtp_end}}</td></tr><tr><th>AI socket</th><td>TCP {{ports.ai}}</td></tr><tr><th>Odoo AMI allowlist</th><td>{{t.odoo_ip}}</td></tr><tr><th>Sync status/error</th><td>{{t.sync_status}} · {{t.sync_error or '—'}}</td></tr><tr><th>Business/AI settings</th><td>Sales, CRM, policies and AI provider keys remain in Odoo; middleware only caches generated PBX routes/config and audio, and does not copy credentials.</td></tr></tbody></table></section>
    <section class="card"><h2>Synced SIP endpoints and users</h2><p class="muted">Edit SIP credentials in Odoo and use Sync now. Passwords are never shown in this table.</p><div class="table-wrap"><table><thead><tr><th>Endpoint</th><th>SIP user</th><th>Caller ID</th><th>Context</th><th>Transport</th><th>AOR</th><th>Codecs</th><th>DTMF</th><th>WebRTC</th><th>Auth</th></tr></thead><tbody>{% for e in endpoints %}<tr><td>{{e.name}}</td><td>{{e.sip_user}}</td><td>{{e.callerid}}</td><td>{{e.context}}</td><td>{{e.transport}}</td><td>{{e.aor}}</td><td>{{e.codecs}}</td><td>{{e.dtmf}}</td><td>{{e.webrtc}}</td><td>{{e.auth}}</td></tr>{% else %}<tr><td colspan="10">No generated PJSIP endpoints yet.</td></tr>{% endfor %}</tbody></table></div></section>
    <section class="card"><h2>Files and cache</h2><p class="muted">Configuration contents and secrets are protected. Audio files can be downloaded. Odoo-managed prompts return on next sync.</p><div class="table-wrap"><table><thead><tr><th>Area</th><th>File</th><th>Size</th><th>Modified</th><th>Audio</th></tr></thead><tbody>{% for f in files %}<tr><td>{{f.area}}</td><td>{{f.name}}</td><td>{{size(f.size)}}</td><td>{{f.modified}}</td><td>{% if f.audio %}<a href="{{url_for('tenant_audio',slug=t.slug,relative=f.name)}}">Download</a>{% else %}<span class="muted">Protected</span>{% endif %}</td></tr>{% else %}<tr><td colspan="5">No files present.</td></tr>{% endfor %}</tbody></table></div><p class="muted">Up to 1,000 files shown. <code>{{confroot}}</code> · <code>{{dataroot}}</code></p></section>
    <section class="card danger-card"><h2>Clean tenant storage</h2><p>Choose dates and file types. PBX configuration, database, logs and secrets are protected. Spool recordings here are temporary copies; Odoo remains the canonical recording store.</p><form method="post" action="{{url_for('tenant_cleanup',slug=t.slug)}}"><input type="hidden" name="csrf" value="{{csrf}}"><div class="form-grid"><div><label>Modified from</label><input type="date" name="date_from" required></div><div><label>Modified through</label><input type="date" name="date_to" required></div></div><label class="check-row"><input type="checkbox" name="clear_cache"> Cached greetings and hold music</label><label class="check-row"><input type="checkbox" name="clear_recordings"> Temporary PBX recording copies</label><label>Type <code>{{t.slug}}</code> to confirm deletion</label><input name="confirm_slug" required autocomplete="off"><button class="danger-button">Delete selected files</button></form></section><script src="{{url_for('static',filename='middleware-dashboard.js')}}" defer></script>''',t=tenant,files=files,total=total,size=fmt_size,ports=ports,endpoints=endpoints,host=PBX_HOST,signal_host=PBX_SIGNAL_HOST,ws=ws_url,active=is_active(f'dotbd-asterisk@{slug}.service'),csrf=session['csrf'],confroot=str(CONF/slug),dataroot=str(DATA/slug))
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
        q.execute("select sampled_at,load_1m,ram_pct,disk_pct from metric_samples where tenant_slug='' and sampled_at>now()-interval '24 hours' order by sampled_at desc limit 60");host=list(reversed(q.fetchall()))
        company=[]
        if slug:
            q.execute("select sampled_at,tenant_bytes,active_calls from metric_samples where tenant_slug=%s and sampled_at>now()-interval '24 hours' order by sampled_at desc limit 60",(slug,));company=list(reversed(q.fetchall()))
    return jsonify({'host':[{'time':r['sampled_at'].isoformat(),'load_1m':r['load_1m'],'ram_pct':r['ram_pct'],'disk_pct':r['disk_pct']} for r in host],
                    'tenant':[{'time':r['sampled_at'].isoformat(),'tenant_bytes':r['tenant_bytes'],'active_calls':r['active_calls']} for r in company]})

@app.errorhandler(413)
def too_large(_):return 'Request too large',413

if __name__=='__main__':
    init_db();app.run(host='127.0.0.1',port=8787)

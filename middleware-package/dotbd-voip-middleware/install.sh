#!/usr/bin/env bash
set -euo pipefail

DOMAIN=""
EMAIL=""
SIGNAL_HOST=""
ODOO_IP="167.99.73.66"
while (($#)); do
  case "$1" in
    --domain) DOMAIN="${2:-}"; shift 2 ;;
    --email) EMAIL="${2:-}"; shift 2 ;;
    --signal-host) SIGNAL_HOST="${2:-}"; shift 2 ;;
    --odoo-ip) ODOO_IP="${2:-}"; shift 2 ;;
    -h|--help) echo 'Usage: sudo ./install.sh --domain pbx.example.com --signal-host sip.pbx.example.com --odoo-ip 203.0.113.10 --email admin@example.com'; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done
SIGNAL_HOST=${SIGNAL_HOST:-sip.$DOMAIN}
if [[ $EUID -ne 0 ]]; then echo 'Run with sudo: ./install.sh --domain pbx.example.com --email admin@example.com' >&2; exit 1; fi
if [[ ! $DOMAIN =~ ^[A-Za-z0-9][A-Za-z0-9.-]*[A-Za-z0-9]$ || ! $EMAIL =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]]; then
  echo 'A valid public DNS name and email address are required for TLS.' >&2; exit 2
fi
if [[ ! $SIGNAL_HOST =~ ^[A-Za-z0-9][A-Za-z0-9.-]*[A-Za-z0-9]$ ]] || ! python3 -c 'import ipaddress,sys; ipaddress.ip_address(sys.argv[1])' "$ODOO_IP" 2>/dev/null; then
  echo 'A valid direct signaling hostname and Odoo server IP are required.' >&2; exit 2
fi
if [[ ! -f app.py || ! -f sync_worker.py || ! -f reset-admin-password.py || ! -f assets/odoo-ai-agent.py || ! -f static/middleware.css || ! -f static/middleware-dashboard.js ]]; then
  echo 'Run this script from the extracted dotbd-voip-middleware package directory.' >&2; exit 2
fi
if systemctl is-active --quiet asterisk 2>/dev/null; then
  echo 'A system Asterisk is already running. Use a dedicated PBX host or stop/migrate it before installation.' >&2; exit 1
fi
NGINX_WAS_ACTIVE=0
if systemctl is-active --quiet nginx 2>/dev/null; then NGINX_WAS_ACTIVE=1; fi
reload_nginx() { if systemctl is-active --quiet nginx 2>/dev/null; then systemctl reload nginx; else systemctl enable --now nginx; fi; }
if [[ ! -r /etc/os-release ]]; then echo 'Unsupported Linux distribution.' >&2; exit 2; fi
. /etc/os-release
if [[ ${ID:-} != debian && ${ID:-} != ubuntu ]]; then echo 'Supported hosts: Debian or Ubuntu.' >&2; exit 2; fi

echo '[1/8] Installing Asterisk, PostgreSQL, Python service and TLS dependencies...'
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y asterisk asterisk-modules ffmpeg postgresql nginx certbot python3 python3-flask \
  python3-cryptography python3-psycopg2 gunicorn sudo curl ca-certificates

echo '[2/8] Creating isolated service users and directories...'
getent group dotbd-voip >/dev/null || groupadd --system dotbd-voip
id asterisk >/dev/null 2>&1 || useradd --system --home /var/lib/asterisk --shell /usr/sbin/nologin asterisk
usermod -a -G dotbd-voip asterisk
id dotbd-middleware >/dev/null 2>&1 || useradd --system --home /var/lib/dotbd-voip-middleware --create-home --shell /usr/sbin/nologin dotbd-middleware
usermod -a -G dotbd-voip dotbd-middleware
install -d -o root -g dotbd-voip -m 0750 /usr/lib/dotbd-voip-middleware
install -d -o dotbd-middleware -g dotbd-voip -m 0750 /etc/dotbd-voip-middleware/tenants
install -d -o dotbd-middleware -g dotbd-voip -m 0750 /var/lib/dotbd-voip-middleware/tenants
install -d -o root -g root -m 0700 /etc/dotbd-voip-middleware
chown root:dotbd-voip /etc/dotbd-voip-middleware
chmod 0750 /etc/dotbd-voip-middleware
install -o root -g dotbd-voip -m 0640 app.py sync_worker.py /usr/lib/dotbd-voip-middleware/
install -o root -g dotbd-voip -m 0640 reset-admin-password.py /usr/lib/dotbd-voip-middleware/reset-admin-password.py
install -d -o root -g dotbd-voip -m 0750 /usr/lib/dotbd-voip-middleware/assets
install -o root -g dotbd-voip -m 0640 assets/odoo-ai-agent.py /usr/lib/dotbd-voip-middleware/assets/odoo-ai-agent.py
install -d -o root -g dotbd-voip -m 0750 /usr/lib/dotbd-voip-middleware/static
install -o root -g dotbd-voip -m 0640 static/middleware.css /usr/lib/dotbd-voip-middleware/static/middleware.css
install -o root -g dotbd-voip -m 0640 static/middleware-dashboard.js /usr/lib/dotbd-voip-middleware/static/middleware-dashboard.js
if [[ ! -s /etc/dotbd-voip-middleware/secret.key ]]; then
  install -o root -g root -m 0600 /dev/null /etc/dotbd-voip-middleware/secret.key
  openssl rand -out /etc/dotbd-voip-middleware/secret.key 32
fi
chown root:dotbd-middleware /etc/dotbd-voip-middleware/secret.key
chmod 0640 /etc/dotbd-voip-middleware/secret.key
usermod -a -G ssl-cert asterisk || true

echo '[3/8] Obtaining TLS certificate using the existing Nginx service...'
install -d -m 0755 /var/www/letsencrypt/.well-known/acme-challenge
if getent ahostsv4 "$SIGNAL_HOST" >/dev/null; then
  cat > /etc/nginx/sites-available/dotbd-voip-acme <<EOF
server { listen 80; listen [::]:80; server_name $DOMAIN $SIGNAL_HOST; location /.well-known/acme-challenge/ { root /var/www/letsencrypt; } location / { return 404; } }
EOF
  ln -sfn /etc/nginx/sites-available/dotbd-voip-acme /etc/nginx/sites-enabled/dotbd-voip-acme
  nginx -t
  reload_nginx
  certbot certonly --webroot --webroot-path /var/www/letsencrypt --non-interactive --agree-tos --email "$EMAIL" -d "$DOMAIN" -d "$SIGNAL_HOST"
else
  cat > /etc/nginx/sites-available/dotbd-voip-acme <<EOF
server { listen 80; listen [::]:80; server_name $DOMAIN; location /.well-known/acme-challenge/ { root /var/www/letsencrypt; } location / { return 404; } }
EOF
  ln -sfn /etc/nginx/sites-available/dotbd-voip-acme /etc/nginx/sites-enabled/dotbd-voip-acme
  nginx -t
  reload_nginx
  certbot certonly --webroot --webroot-path /var/www/letsencrypt --non-interactive --agree-tos --email "$EMAIL" -d "$DOMAIN"
  echo "WARNING: $SIGNAL_HOST has no DNS record yet; WSS/phone calls will need its DNS-only A record and an expanded certificate before testing."
fi
rm -f /etc/nginx/sites-enabled/dotbd-voip-acme /etc/nginx/sites-available/dotbd-voip-acme
nginx -t
reload_nginx

echo '[4/8] Preparing administrator and PostgreSQL...'
read -r -p 'Middleware administrator username [admin]: ' ADMIN_USER
ADMIN_USER=${ADMIN_USER:-admin}
if [[ ! $ADMIN_USER =~ ^[A-Za-z0-9_.-]{3,48}$ ]]; then echo 'Invalid administrator username.' >&2; exit 2; fi
read -r -s -p 'Set middleware administrator password (minimum 14 characters): ' ADMIN_PASSWORD; echo
if ((${#ADMIN_PASSWORD}<14)); then echo 'Password is too short.' >&2; exit 2; fi
ADMIN_HASH=$(printf '%s' "$ADMIN_PASSWORD" | python3 -c 'import base64,hashlib,secrets,sys; p=sys.stdin.buffer.read(); s=secrets.token_bytes(16); print(base64.urlsafe_b64encode(s+hashlib.pbkdf2_hmac("sha256",p,s,310000)).decode())')
unset ADMIN_PASSWORD
SESSION_KEY=$(openssl rand -hex 32)
PUBLIC_IP=$(curl -fsS --max-time 6 https://api.ipify.org 2>/dev/null || true)
if [[ ! $PUBLIC_IP =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then PUBLIC_IP='set-this-to-the-Bangladesh-server-public-IP'; fi
cat > /etc/dotbd-voip-middleware/service.env <<EOF
PBX_HOST=$DOMAIN
PBX_SIGNAL_HOST=$SIGNAL_HOST
MIDDLEWARE_PUBLIC_URL=https://$DOMAIN
PBX_PUBLIC_IP=$PUBLIC_IP
MIDDLEWARE_SESSION_KEY=$SESSION_KEY
BOOTSTRAP_USER=$ADMIN_USER
BOOTSTRAP_PASSWORD_HASH=$ADMIN_HASH
BOOTSTRAP_ADMIN_EMAIL=$EMAIL
SYNC_MINUTES=5
EOF
chmod 0640 /etc/dotbd-voip-middleware/service.env
chown root:dotbd-middleware /etc/dotbd-voip-middleware/service.env
unset ADMIN_HASH SESSION_KEY
systemctl enable --now postgresql
runuser -u postgres -- createuser --login --no-createrole --no-createdb --no-superuser dotbd-middleware 2>/dev/null || true
runuser -u postgres -- createdb --owner=dotbd-middleware dotbd_voip_middleware 2>/dev/null || true

echo '[5/8] Installing isolated PBX service templates...'
systemctl disable --now asterisk 2>/dev/null || true
MODULE_DIR=$(find /usr/lib -type d -path '*/asterisk/modules' -print -quit)
if [[ -z $MODULE_DIR ]]; then echo 'Could not locate Asterisk modules.' >&2; exit 1; fi
echo "ASTERISK_MODULE_DIR=$MODULE_DIR" >> /etc/dotbd-voip-middleware/service.env
DOC_DIR=/usr/share/asterisk/documentation
if [[ ! -f $DOC_DIR/core-en_US.xml ]]; then
  echo 'The Asterisk core documentation file is missing; Stasis requires the package documentation. Reinstall/verify Asterisk docs.' >&2; exit 1
fi
echo "ASTERISK_DOC_DIR=$DOC_DIR" >> /etc/dotbd-voip-middleware/service.env
for module in chan_pjsip.so res_pjsip_transport_websocket.so res_http_websocket.so app_audiosocket.so app_mixmonitor.so app_queue.so cdr_csv.so; do
  if [[ ! -f $MODULE_DIR/$module ]]; then echo "Required Asterisk module is missing: $module" >&2; exit 1; fi
done
cat > /etc/systemd/system/dotbd-asterisk@.service <<'EOF'
[Unit]
Description=Dot BD VoIP isolated Asterisk tenant %i
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
User=asterisk
Group=dotbd-voip
SupplementaryGroups=ssl-cert
IPAccounting=yes
UMask=0007
ExecStart=/usr/sbin/asterisk -f -C /etc/dotbd-voip-middleware/tenants/%i/asterisk.conf
ExecReload=/usr/sbin/asterisk -C /etc/dotbd-voip-middleware/tenants/%i/asterisk.conf -rx 'core reload'
Restart=on-failure
RestartSec=3
LimitNOFILE=65536
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/etc/dotbd-voip-middleware/tenants/%i /var/lib/dotbd-voip-middleware/tenants/%i
[Install]
WantedBy=multi-user.target
EOF
cat > /etc/systemd/system/dotbd-ai@.service <<'EOF'
[Unit]
Description=Dot BD VoIP AI AudioSocket agent for tenant %i
After=network-online.target dotbd-asterisk@%i.service
[Service]
Type=simple
User=dotbd-middleware
Group=dotbd-voip
SupplementaryGroups=dotbd-middleware
IPAccounting=yes
EnvironmentFile=/etc/dotbd-voip-middleware/tenants/%i/tenant.env
ExecStart=/usr/bin/python3 /usr/lib/dotbd-voip-middleware/assets/odoo-ai-agent.py --port ${AI_PORT} --link /etc/dotbd-voip-middleware/tenants/%i/odoo-link.conf --hold-audio /var/lib/dotbd-voip-middleware/tenants/%i/moh/odoo-hold.wav --log /var/lib/dotbd-voip-middleware/tenants/%i/log/ai-agent.log
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
EOF
cat > /etc/sudoers.d/dotbd-middleware <<'EOF'
dotbd-middleware ALL=(root) NOPASSWD: /usr/bin/systemctl start dotbd-asterisk@*.service, /usr/bin/systemctl stop dotbd-asterisk@*.service, /usr/bin/systemctl restart dotbd-asterisk@*.service, /usr/bin/systemctl reload dotbd-asterisk@*.service, /usr/bin/systemctl enable dotbd-asterisk@*.service, /usr/bin/systemctl disable dotbd-asterisk@*.service, /usr/bin/systemctl start dotbd-ai@*.service, /usr/bin/systemctl stop dotbd-ai@*.service, /usr/bin/systemctl restart dotbd-ai@*.service, /usr/bin/systemctl enable dotbd-ai@*.service, /usr/bin/systemctl disable dotbd-ai@*.service
EOF
chmod 0440 /etc/sudoers.d/dotbd-middleware
visudo -cf /etc/sudoers.d/dotbd-middleware
systemctl daemon-reload

echo '[6/8] Creating application database and starting middleware...'
cat > /etc/systemd/system/dotbd-middleware.service <<'EOF'
[Unit]
Description=Dot BD VoIP Middleware portal
After=network-online.target postgresql.service
Requires=postgresql.service
[Service]
Type=simple
User=dotbd-middleware
Group=dotbd-voip
SupplementaryGroups=dotbd-middleware
WorkingDirectory=/usr/lib/dotbd-voip-middleware
EnvironmentFile=/etc/dotbd-voip-middleware/service.env
Environment=PYTHONPATH=/usr/lib/dotbd-voip-middleware
ExecStartPre=/usr/bin/python3 -c 'import app; app.init_db()'
ExecStart=/usr/bin/gunicorn --workers 2 --bind 127.0.0.1:8787 --access-logfile - --error-logfile - app:app
Restart=on-failure
RestartSec=3
UMask=0007
ProtectSystem=strict
ReadWritePaths=/etc/dotbd-voip-middleware/tenants /var/lib/dotbd-voip-middleware
ProtectHome=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now dotbd-middleware

echo '[7/8] Enabling periodic Odoo config/audio cache refresh and HTTPS dashboard...'
cat > /etc/systemd/system/dotbd-middleware-sync.service <<'EOF'
[Unit]
Description=Refresh tenant PBX configuration and audio from Odoo
After=dotbd-middleware.service
[Service]
Type=oneshot
User=dotbd-middleware
Group=dotbd-voip
WorkingDirectory=/usr/lib/dotbd-voip-middleware
EnvironmentFile=/etc/dotbd-voip-middleware/service.env
Environment=PYTHONPATH=/usr/lib/dotbd-voip-middleware
ExecStart=/usr/bin/python3 /usr/lib/dotbd-voip-middleware/sync_worker.py
UMask=0007
ProtectSystem=strict
ReadWritePaths=/etc/dotbd-voip-middleware/tenants /var/lib/dotbd-voip-middleware
ProtectHome=true
PrivateTmp=true
EOF
cat > /etc/systemd/system/dotbd-middleware-sync.timer <<'EOF'
[Unit]
Description=Periodic tenant configuration and audio refresh
[Timer]
OnBootSec=2min
OnUnitActiveSec=1min
Persistent=true
[Install]
WantedBy=timers.target
EOF
cat > /etc/nginx/sites-available/dotbd-voip-middleware <<EOF
server {
    listen 443 ssl http2;
    server_name $DOMAIN;
    ssl_certificate /etc/letsencrypt/live/$DOMAIN/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$DOMAIN/privkey.pem;
    client_max_body_size 2m;
    location / {
        proxy_pass http://127.0.0.1:8787;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Real-IP \$remote_addr;
    }
}
server {
    listen 80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/letsencrypt; }
    # Cloudflare Flexible terminates browser HTTPS at its edge and connects
    # to this origin over HTTP. Proxying here avoids an HTTPS redirect loop.
    location / {
        proxy_pass http://127.0.0.1:8787;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Real-IP \$remote_addr;
    }
}
EOF
ln -sfn /etc/nginx/sites-available/dotbd-voip-middleware /etc/nginx/sites-enabled/dotbd-voip-middleware
if ((!NGINX_WAS_ACTIVE)); then rm -f /etc/nginx/sites-enabled/default; fi
nginx -t
install -d -o root -g root -m 0755 /etc/letsencrypt/renewal-hooks/deploy
cat > /etc/letsencrypt/renewal-hooks/deploy/dotbd-asterisk-cert-refresh <<'EOF'
#!/bin/sh
for cfg in /etc/dotbd-voip-middleware/tenants/*/asterisk.conf; do
  [ -f "$cfg" ] || continue
  slug=${cfg#/etc/dotbd-voip-middleware/tenants/}
  slug=${slug%/asterisk.conf}
  systemctl is-active --quiet "dotbd-asterisk@$slug.service" && systemctl restart "dotbd-asterisk@$slug.service"
done
EOF
chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/dotbd-asterisk-cert-refresh
systemctl daemon-reload
systemctl enable --now dotbd-middleware-sync.timer
if ((NGINX_WAS_ACTIVE)); then systemctl reload nginx; else systemctl enable --now nginx; fi

echo '[Firewall] Opening middleware call ports; AMI is limited to the configured Odoo server IP...'
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q '^Status: active'; then
  ufw allow 8089:8138/tcp comment 'Dot BD VoIP WSS'
  ufw allow 5070:5119/udp comment 'Dot BD VoIP SIP'
  ufw allow 10000:59999/udp comment 'Dot BD VoIP RTP media'
  ufw allow from "$ODOO_IP" to any port 5038:5087 proto tcp comment 'Dot BD VoIP AMI from Odoo'
else
  echo 'UFW is not active; no firewall rules were changed.'
fi

echo '[8/8] Middleware is ready.'
echo "Dashboard: https://$DOMAIN/"
echo "PBX public IP: $PUBLIC_IP (allow this in each Odoo provider)"
echo 'Asterisk version:'
/usr/sbin/asterisk -V || true
echo 'Firewall ports per tenant are shown in the portal. Restrict each AMI port to that tenant Odoo server IP.'

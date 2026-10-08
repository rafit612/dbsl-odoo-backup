#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
STATE="$HERE/.local"
VENV="$HERE/.venv"
ASTERISK_HOME="/home/odoo-dbsl/dbsl_asterisk"

if [[ ! -x "$ASTERISK_HOME/root/usr/sbin/asterisk" || ! -d "$ASTERISK_HOME/root/usr/lib/x86_64-linux-gnu/asterisk/modules" ]]; then
  echo "The existing local Asterisk build was not found at $ASTERISK_HOME." >&2
  exit 1
fi
for port in 15070 15038 18088 16060 20001 19100 8787; do
  if ss -H -lntu 2>/dev/null | awk '{print $5}' | grep -Eq "(:|\\.)${port}$"; then
    echo "Port $port is already in use; free it or choose another local port range." >&2
    exit 1
  fi
done

mkdir -p "$STATE/conf" "$STATE/data"
if [[ ! -s "$STATE/secret.key" ]]; then openssl rand -out "$STATE/secret.key" 32; chmod 0600 "$STATE/secret.key"; fi
if ! psql -h /tmp -p 5433 -U odoo -d dotbd_voip_middleware_local -Atc 'select 1' >/dev/null 2>&1; then
  createdb -h /tmp -p 5433 -U odoo dotbd_voip_middleware_local
fi
if [[ ! -x "$VENV/bin/python" ]]; then python3 -m venv "$VENV"; fi
"$VENV/bin/pip" install --disable-pip-version-check Flask cryptography psycopg2-binary

read -r -p 'Middleware administrator username [admin]: ' ADMIN_USER
ADMIN_USER=${ADMIN_USER:-admin}
read -r -s -p 'Set middleware administrator password (minimum 14 characters): ' ADMIN_PASSWORD; echo
if ((${#ADMIN_PASSWORD}<14)); then echo 'Password is too short.' >&2; exit 2; fi
ADMIN_HASH=$(printf '%s' "$ADMIN_PASSWORD" | "$VENV/bin/python" -c 'import base64,hashlib,secrets,sys; p=sys.stdin.buffer.read(); s=secrets.token_bytes(16); print(base64.urlsafe_b64encode(s+hashlib.pbkdf2_hmac("sha256",p,s,310000)).decode())')
unset ADMIN_PASSWORD

export MIDDLEWARE_CONF_DIR="$STATE/conf"
export MIDDLEWARE_DATA_DIR="$STATE/data"
export MIDDLEWARE_KEY_FILE="$STATE/secret.key"
export DB_NAME=dotbd_voip_middleware_local DB_USER=odoo DB_HOST=/tmp DB_PORT=5433
export PBX_HOST=127.0.0.1 PBX_PUBLIC_IP=127.0.0.1 MIDDLEWARE_PUBLIC_URL=http://127.0.0.1:8787
export MIDDLEWARE_SESSION_KEY="$(openssl rand -hex 32)" MIDDLEWARE_LOCAL_MODE=1
export BOOTSTRAP_USER="$ADMIN_USER" BOOTSTRAP_PASSWORD_HASH="$ADMIN_HASH"
export ASTERISK_BIN="$ASTERISK_HOME/root/usr/sbin/asterisk"
export ASTERISK_MODULE_DIR="$ASTERISK_HOME/root/usr/lib/x86_64-linux-gnu/asterisk/modules"
export ASTERISK_DOC_DIR="$ASTERISK_HOME/root/usr/share/asterisk/documentation"
export LD_LIBRARY_PATH="$ASTERISK_HOME/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export SIP_PORT_BASE=15070 AMI_PORT_BASE=15038 HTTP_PORT_BASE=18088 WSS_PORT_BASE=18089
export WS_BIND_PORT_BASE=16060 RTP_PORT_BASE=20001 AI_SOCKET_PORT_BASE=19100
unset ADMIN_HASH

echo 'Local middleware: http://127.0.0.1:8787'
echo 'The current Asterisk remains running; the paired test tenant uses alternate ports.'
exec "$VENV/bin/python" "$HERE/app.py"

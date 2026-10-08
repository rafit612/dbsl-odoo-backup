#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
STATE="$HERE/.local"
ASTERISK_HOME="/home/odoo-dbsl/dbsl_asterisk"
export MIDDLEWARE_CONF_DIR="$STATE/conf" MIDDLEWARE_DATA_DIR="$STATE/data" MIDDLEWARE_KEY_FILE="$STATE/secret.key"
export DB_NAME=dotbd_voip_middleware_local DB_USER=odoo DB_HOST=/tmp DB_PORT=5433
export PBX_HOST=127.0.0.1 PBX_PUBLIC_IP=127.0.0.1 MIDDLEWARE_PUBLIC_URL=http://127.0.0.1:8787
# Behind a home/office router the carrier must be told the public address for
# the audio, or the customer's voice never reaches the PBX.
PBX_MEDIA_IP="${PBX_MEDIA_IP:-$(curl -fsS --max-time 6 https://api.ipify.org 2>/dev/null | tr -d '[:space:]' || true)}"
export PBX_MEDIA_IP
export MIDDLEWARE_SESSION_KEY="$(openssl rand -hex 32)" MIDDLEWARE_LOCAL_MODE=1
export ASTERISK_BIN="$ASTERISK_HOME/root/usr/sbin/asterisk"
export ASTERISK_MODULE_DIR="$ASTERISK_HOME/root/usr/lib/x86_64-linux-gnu/asterisk/modules"
export ASTERISK_DOC_DIR="$ASTERISK_HOME/root/usr/share/asterisk/documentation"
export LD_LIBRARY_PATH="$ASTERISK_HOME/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export SIP_PORT_BASE=15070 AMI_PORT_BASE=15038 HTTP_PORT_BASE=18088 WSS_PORT_BASE=18089
export WS_BIND_PORT_BASE=16060 RTP_PORT_BASE=20001 AI_SOCKET_PORT_BASE=19100
exec "$HERE/.venv/bin/python" "$HERE/app.py"

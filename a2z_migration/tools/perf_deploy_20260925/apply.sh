#!/usr/bin/env bash
# Run ON the Maryland server as adminuser:  sudo bash apply.sh
# Needs eia2z_patch.tgz and admin.a2zbusinesssolution.org.new in the same folder.
set -euo pipefail
cd "$(dirname "$0")"
TS=$(date +%Y%m%d-%H%M); B=/var/backups/perf-$TS; M=/opt/odoo19/custom_addons/employee_information_a2z
NG=/etc/nginx/sites-available/admin.a2zbusinesssolution.org
mkdir -p $B
tar -C /opt/odoo19/custom_addons -czf $B/employee_information_a2z.tgz employee_information_a2z
cp -p $NG $B/nginx_site.conf
sudo -u postgres pg_dump -Fc maryland_live > $B/maryland_live.dump   # root writes the file
echo "backups in $B"

# 1. Dashboard fix (employee_information_a2z 19.0.1.11.0)
OWN=$(stat -c %U:%G $M)
systemctl stop odoo19
tar -xzf eia2z_patch.tgz -C $M && chown -R $OWN $M
sudo -u odoo19 /opt/odoo19/venv/bin/python3 /opt/odoo-src/odoo-bin -c /etc/odoo19.conf \
  -d maryland_live -u employee_information_a2z --stop-after-init --no-http --logfile=$B/upgrade.log
echo "upgrade errors: $(grep -cE ' (ERROR|CRITICAL) ' $B/upgrade.log || true)"
systemctl start odoo19; sleep 12; systemctl is-active odoo19

# 2. nginx keepalive + HTTP/2 (rolled back automatically if the test fails)
cp admin.a2zbusinesssolution.org.new $NG
if nginx -t; then systemctl reload nginx; echo "nginx reloaded"; else cp $B/nginx_site.conf $NG; echo "nginx test FAILED - restored old config"; fi

curl -s -o /dev/null -w "local login %{http_code}\n" http://127.0.0.1:8069/web/login
curl -sk -o /dev/null -w "public login %{http_code} via HTTP/%{http_version}\n" --http2 https://admin.a2zbusinesssolution.org/web/login
sudo -u postgres psql -d maryland_live -Atc "SELECT latest_version FROM ir_module_module WHERE name='employee_information_a2z'"

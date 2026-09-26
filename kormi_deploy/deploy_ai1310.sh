#!/bin/bash
# Run ON the server next to kormi_ai_20.0.1.3.10.tgz: backs up, then installs/updates dotbd_kormi_ai.
set -e
cd ~
TS=$(date +%Y%m%d_%H%M%S)
mkdir -p ~/kormi_backups
sudo -u postgres pg_dump -Fc dbsl_odoo2 > ~/kormi_backups/dbsl_odoo2_before_ai1310_$TS.dump
[ -d /opt/odoo20/custom_addons/dotbd_kormi_ai ] && sudo tar czf ~/kormi_backups/kormi_ai_before_ai1310_$TS.tgz -C /opt/odoo20/custom_addons dotbd_kormi_ai || true
sudo systemctl stop odoo20
rm -rf /tmp/ka && mkdir /tmp/ka && tar xzf kormi_ai_20.0.1.3.10.tgz -C /tmp/ka
sudo rsync -a --delete /tmp/ka/dotbd_kormi_ai/ /opt/odoo20/custom_addons/dotbd_kormi_ai/
sudo chown -R odoo20:odoo20 /opt/odoo20/custom_addons/dotbd_kormi_ai
MODE=-u; sudo -u postgres psql -d dbsl_odoo2 -Atc "select state from ir_module_module where name='dotbd_kormi_ai'" | grep -q installed || MODE=-i
sudo -u odoo20 /opt/odoo20/venv/bin/python3 /opt/odoo20/odoo/odoo-bin -c /etc/odoo20.conf \
  -d dbsl_odoo2 $MODE dotbd_kormi_ai --stop-after-init --no-http --logfile=/tmp/kormi_ai_update.log || true
sudo systemctl start odoo20
grep -E "Modules loaded|ERROR|CRITICAL" /tmp/kormi_ai_update.log | tail -3
sleep 8; systemctl is-active odoo20
ls -la ~/kormi_backups | grep "_ai1310_$TS"
sudo -u postgres psql -d dbsl_odoo2 -Atc "select name, state, latest_version from ir_module_module where name='dotbd_kormi_ai'"

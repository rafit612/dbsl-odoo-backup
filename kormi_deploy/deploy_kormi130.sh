#!/bin/bash
# Run ON the server next to kormi_all_20.0.1.3.0.tgz: backs up, then updates the three Kormi modules.
set -e
cd ~
TS=$(date +%Y%m%d_%H%M%S)
mkdir -p ~/kormi_backups
sudo -u postgres pg_dump -Fc dbsl_odoo2 > ~/kormi_backups/dbsl_odoo2_before_kormi130_$TS.dump
sudo tar czf ~/kormi_backups/kormi_modules_before_kormi130_$TS.tgz -C /opt/odoo20/custom_addons dotbd_kormi_hr dotbd_kormi_ai dotbd_kormi_chat
sudo systemctl stop odoo20
rm -rf /tmp/ka && mkdir /tmp/ka && tar xzf kormi_all_20.0.1.3.0.tgz -C /tmp/ka
for m in dotbd_kormi_hr dotbd_kormi_ai dotbd_kormi_chat; do
  sudo rsync -a --delete /tmp/ka/$m/ /opt/odoo20/custom_addons/$m/
  sudo chown -R odoo20:odoo20 /opt/odoo20/custom_addons/$m
done
sudo -u odoo20 /opt/odoo20/venv/bin/python3 /opt/odoo20/odoo/odoo-bin -c /etc/odoo20.conf \
  -d dbsl_odoo2 -u dotbd_kormi_hr,dotbd_kormi_ai,dotbd_kormi_chat --stop-after-init --no-http --logfile=/tmp/kormi130_update.log || true
sudo systemctl start odoo20
grep -E "Modules loaded|ERROR|CRITICAL" /tmp/kormi130_update.log | tail -5
sleep 8; systemctl is-active odoo20
ls -la ~/kormi_backups | grep "_kormi130_$TS"
sudo -u postgres psql -d dbsl_odoo2 -Atc "select name, state, latest_version from ir_module_module where name like 'dotbd_kormi%' order by name"

#!/bin/bash
# Run ON the server next to kormi_hr_chat_20260925b.tgz: backs up, then updates dotbd_kormi_hr + dotbd_kormi_chat.
set -e
cd ~
TS=$(date +%Y%m%d_%H%M%S)
mkdir -p ~/kormi_backups
sudo -u postgres pg_dump -Fc dbsl_odoo2 > ~/kormi_backups/dbsl_odoo2_before_kormi_b_$TS.dump
sudo tar czf ~/kormi_backups/kormi_hr_chat_before_b_$TS.tgz -C /opt/odoo20/custom_addons dotbd_kormi_hr dotbd_kormi_chat
sudo systemctl stop odoo20
rm -rf /tmp/kb && mkdir /tmp/kb && tar xzf kormi_hr_chat_20260925b.tgz -C /tmp/kb
for m in dotbd_kormi_hr dotbd_kormi_chat; do sudo rsync -a --delete /tmp/kb/$m/ /opt/odoo20/custom_addons/$m/; sudo chown -R odoo20:odoo20 /opt/odoo20/custom_addons/$m; done
sudo -u odoo20 /opt/odoo20/venv/bin/python3 /opt/odoo20/odoo/odoo-bin -c /etc/odoo20.conf \
  -d dbsl_odoo2 -u dotbd_kormi_hr,dotbd_kormi_chat --stop-after-init --no-http --logfile=/tmp/kormi_update.log || true
sudo systemctl start odoo20
grep -E "Modules loaded|ERROR|CRITICAL" /tmp/kormi_update.log | tail -3
sleep 8; systemctl is-active odoo20
ls -la ~/kormi_backups | grep "_b_$TS"
for m in dotbd_kormi_hr dotbd_kormi_chat; do grep -m1 "'version'" /opt/odoo20/custom_addons/$m/__manifest__.py; done
